# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The names of the EPW files for the analysis of the results: 'Country_City_Scenario-Year' or 'Country_City_Present'.

:class:`accim.data.postprocessing.main.Table` splits these names into the country, the city, the scenario and the year
of each simulation. :func:`plan_epw_names` finds the name of each EPW file, and says where each part came from and what
is missing or ambiguous; it writes no files and asks no questions. :func:`apply_epw_names` copies the files with these
names. Between both, the plan can be read and corrected: either give the right values in ``locations`` and plan again,
or use :func:`dataclasses.replace` on an entry of the plan::

    plan = plan_epw_names(path='weather', geocode=True, locations={'GBR_London.Gatwick.epw': {'city': 'London'}})
    for entry in plan:
        print(entry.path, entry.new_name, entry.missing, entry.ambiguous, entry.notes)
    written = apply_epw_names(plan, output_dir='renamed')

:func:`accim.data.preprocessing.rename_epw_files` does both, for the console.
"""

import os
import re
import shutil
import tempfile
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from accim import __version__

__all__ = [
    'NOMINATIM_TIMEOUT',
    'NOMINATIM_USER_AGENT',
    'PRESENT',
    'SCENARIO_SPELLINGS',
    'SECONDS_BETWEEN_REQUESTS',
    'EpwName',
    'OsmAddress',
    'apply_epw_names',
    'capitalize_words',
    'give_address',
    'import_geopy',
    'nominatim_geocoder',
    'plan_epw_names',
]

PathLike = Union[str, os.PathLike]
#: A reverse geocoder: a function of the latitude and the longitude that returns the answer of Nominatim
#: (``{'address': {'city': ..., 'country_code': ...}, 'display_name': ...}``), or None if there is no address.
Geocoder = Callable[[float, float], Optional[Mapping[str, Any]]]

#: The User-Agent of the requests to Nominatim (OpenStreetMap), whose usage policy asks for one that identifies the
#: application.
NOMINATIM_USER_AGENT = f'accim/{__version__} (https://github.com/dsanchez-garcia/accim)'
#: The timeout of the requests to Nominatim, in seconds.
NOMINATIM_TIMEOUT = 10
#: The usage policy of Nominatim allows one request a second at most.
SECONDS_BETWEEN_REQUESTS = 1.0

#: The scenario of the EPW files of the present climate, and the year of the names without a year.
PRESENT = 'Present'
#: The texts of the names of the EPW files that say each scenario, in any case. If a name has several scenarios, the
#: last one of this list is taken.
SCENARIO_SPELLINGS = {
    PRESENT: ('Presente', 'Actual', 'Present', 'Current'),
    'RCP26': ('RCP2.6', 'RCP26', 'RCP2.5', 'RCP25'),
    'RCP45': ('RCP4.5', 'RCP45'),
    'RCP60': ('RCP6.0', 'RCP60'),
    'RCP85': ('RCP8.5', 'RCP85'),
    'SSP126': ('SSP126', 'SSP1-2.6'),
    'SSP245': ('SSP245', 'SSP2-4.5'),
    'SSP370': ('SSP370', 'SSP3-7.0'),
    'SSP585': ('SSP585', 'SSP5-8.5'),
}

#: Where each part of a name can come from.
GIVEN = 'given'
COORDINATES = 'coordinates'
LOCATION_LINE = 'LOCATION line'
FILE_NAME = 'file name'
DEFAULT = 'default'

_PARTS = ('country', 'city', 'scenario', 'year')
_YEAR = re.compile(r'(19|20|21)\d{2}')
# The words of the names of the EPW files that are the source or the type of the data, not a place
_NOT_PLACES = frozenset(['iwec', 'swec', 'cwec', 'tmy', 'tmyx', 'etmy', 'cswd', 'ishrae', 'igdg', 'inmet', 'epw',
                         'hour', 'hourly', 'ensemble'])
# The keys of an address of Nominatim with the name of the city, by preference
_CITY_KEYS = ('city', 'town', 'village', 'municipality', 'city_district', 'hamlet', 'county')
# The characters that a file name cannot have in Windows
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# After these consecutive failures of the geocoder, it is not asked again in the same plan
_MAX_FAILURES = 2
# time.monotonic() of the last request to the geocoder
_last_request: Optional[float] = None


@dataclass(frozen=True)
class EpwName:
    """The new name of an EPW file, with where it comes from (:func:`plan_epw_names`).

    :ivar path: The absolute path of the EPW file.
    :ivar country: The country, with hyphens instead of blanks; '' if it is not known.
    :ivar city: The city or subcountry, with hyphens instead of blanks; '' if it is not known.
    :ivar scenario: The scenario ('Present', 'RCP85', 'SSP245'...).
    :ivar year: The year of the scenario ('2050'), or 'Present' if there is none.
    :ivar country_source: Where the country comes from: 'given', 'coordinates', 'LOCATION line' or 'file name'; '' if
        it is missing. The same for ``city_source``.
    :ivar scenario_source: 'given', 'file name' or 'default' (the present). The same for ``year_source``.
    :ivar address: The address of the coordinates that the geocoder gave ('' without it).
    :ivar ambiguous: The parts that the file name or the EPW say in several ways, with the one that was taken.
    :ivar notes: What else should be known: the errors of the geocoder, a scenario without a year...
    """
    path: str
    country: str = ''
    city: str = ''
    scenario: str = PRESENT
    year: str = PRESENT
    country_source: str = ''
    city_source: str = ''
    scenario_source: str = DEFAULT
    year_source: str = DEFAULT
    address: str = ''
    ambiguous: Tuple[str, ...] = ()
    notes: Tuple[str, ...] = ()

    @property
    def file_name(self) -> str:
        """The present name of the EPW file, with its extension."""
        return os.path.basename(self.path)

    @property
    def missing(self) -> Tuple[str, ...]:
        """The parts of the name that are not known."""
        return tuple(part for part in _PARTS if not getattr(self, part))

    @property
    def new_name(self) -> Optional[str]:
        """The new name, without the extension; None if a part is missing."""
        if self.missing:
            return None
        without_year = self.scenario == PRESENT or self.year == PRESENT
        return f'{self.country}_{self.city}_{self.scenario}' + ('' if without_year else f'-{self.year}')


@dataclass(frozen=True)
class OsmAddress:
    """The answer of Nominatim for some coordinates (:func:`give_address`).

    :ivar address: The parts of the address ({'city': ..., 'country_code': ...}); empty if there is none.
    :ivar error: Why there is no address ('' if there is one).
    """
    address: Mapping[str, str]
    error: str = ''

    @property
    def full_address(self) -> str:
        """The parts of the address that are not empty, without the country code, separated by commas."""
        return ', '.join(str(value) for key, value in self.address.items() if value and key != 'country_code')


# Text ------------------------------------------------------------------------------------------------------------

def capitalize_words(text: str) -> str:
    """The words of a text with their first letter in upper case and the others in lower case, joined with hyphens
    ('ponta grossa' -> 'Ponta-Grossa')."""
    return '-'.join(word.capitalize() for word in text.split())


def _plain(text: Any) -> str:
    """A text in ASCII."""
    from unidecode import unidecode

    return unidecode(str(text))


def _words(text: Any) -> List[str]:
    """The words of a text in ASCII, without punctuation (the apostrophes are part of them)."""
    return [word for word in re.split(r"[^A-Za-z0-9']+", _plain(text)) if word.strip("'")]


def _place_words(text: Any) -> List[str]:
    """The words of a text that can be of the name of a place: without digits, and not the type of the data."""
    return [word for word in _words(text)
            if not any(character.isdigit() for character in word) and word.lower() not in _NOT_PLACES]


def _is_latin(text: str) -> bool:
    """Whether the letters of a text are of the Latin alphabet: the transliteration of the others is not the name of
    the city."""
    return all(unicodedata.name(character, '').startswith('LATIN') for character in text if character.isalpha())


def _given_place(value: Any, part: str, file_name: str, capitalize: bool = False) -> str:
    """A country or a city given by the caller, as it is written in the name.

    :raises ValueError: If it is empty or has characters that a file name cannot have.
    """
    text = str(value).replace('_', ' ')
    if not text.strip() or _FORBIDDEN.search(text):
        raise ValueError(f'The {part} given for {file_name} is {value!r}: it cannot be empty nor have any of the '
                         f'characters < > : " / \\ | ? *')
    return capitalize_words(text) if capitalize else '-'.join(text.split())


# The scenario and the year ---------------------------------------------------------------------------------------

def _known_scenario(text: str) -> Optional[str]:
    """The scenario of one of its spellings, in any case."""
    for scenario, spellings in SCENARIO_SPELLINGS.items():
        if text.lower() in [spelling.lower() for spelling in spellings]:
            return scenario
    return None


def _scenario_and_year(stem: str) -> Tuple[str, str, str, List[str]]:
    """The scenario and the year of the name of a file without its extension.

    The scenario is any of :data:`SCENARIO_SPELLINGS`, anywhere in the name. The year is a decade from 2000 to 2100:
    one that is not a part of a longer number if there is any, which leaves out the numbers of the weather stations;
    else, any other year from 2000 to 2100 on its own; else, a decade within a longer number.

    :return: The scenario ('' if the name has none), the year ('' if it has none), the rest of the name and what is
        ambiguous.
    """
    found, rest = [], stem
    for scenario, spellings in SCENARIO_SPELLINGS.items():
        pattern = '|'.join(re.escape(spelling) for spelling in sorted(spellings, key=len, reverse=True))
        rest, count = re.subn(pattern, '_', rest, flags=re.IGNORECASE)
        if count:
            found.append(scenario)
    scenario = found[-1] if found else ''
    ambiguous = []
    future = [name for name in found if name != PRESENT]
    if len(future) > 1:
        ambiguous.append(f'scenario: the file name has {", ".join(future)}; {scenario} is taken')

    decades = [str(year) for year in range(2000, 2101, 10)]
    numbers = re.findall(r'(?<!\d)\d{4}(?!\d)', rest)
    years = (sorted({number for number in numbers if number in decades})
             or sorted({number for number in numbers if 2000 <= int(number) <= 2100})
             or [year for year in decades if year in rest])
    year = years[-1] if years else ''
    if year:
        rest = rest.replace(year, '_')
    if future and len(years) > 1:
        ambiguous.append(f'year: the file name has {", ".join(years)}; {year} is taken')
    return scenario, year, rest, ambiguous


def _given_scenario(value: Any, file_name: str) -> str:
    """A scenario given by the caller, as it is written in the name.

    :raises ValueError: If it is not valid.
    """
    text = str(value).strip()
    scenario = _known_scenario(text) or text
    if not re.fullmatch(r'[A-Za-z0-9.]+', scenario):
        raise ValueError(f'The scenario given for {file_name} is {value!r}: it must be one of '
                         f'{list(SCENARIO_SPELLINGS)}, or another one with letters, digits and dots only.')
    return scenario


def _given_year(value: Any, file_name: str) -> str:
    """A year given by the caller.

    :raises ValueError: If it is not valid.
    """
    text = str(value).strip()
    if text.lower() == PRESENT.lower():
        return PRESENT
    if not _YEAR.fullmatch(text):
        raise ValueError(f'The year given for {file_name} is {value!r}: it must be a year from 1900 to 2199, or '
                         f'{PRESENT!r} for none.')
    return text


# The location ----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Header:
    """The LOCATION line of an EPW file."""
    city: str = ''
    country: str = ''
    coordinates: Optional[Tuple[float, float]] = None
    note: str = ''


def _read_header(path: str) -> _Header:
    """The city, the country and the coordinates (rounded to 3 decimals) of the LOCATION line of an EPW file."""
    with open(path, 'rb') as file:
        line = file.readline()
    try:
        text = line.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = line.decode('latin-1')
    fields = [field.strip() for field in text.split(',')]
    if fields[0].upper() != 'LOCATION' or len(fields) < 8:
        return _Header(note='the file does not begin with a LOCATION line with the coordinates')
    coordinates, note = None, ''
    try:
        latitude, longitude = float(fields[6]), float(fields[7])
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError
        coordinates = (round(latitude, 3), round(longitude, 3))
    except ValueError:
        note = f'the coordinates of the LOCATION line are not valid: {fields[6]!r}, {fields[7]!r}'
    return _Header(city=fields[1], country=fields[3], coordinates=coordinates, note=note)


def _country_name(code_or_name: str) -> str:
    """The country of an ISO 3166 code or of a name (with or without its accents), as it is written in the names of the
    EPW files, in ASCII, or ''."""
    import pycountry

    text = code_or_name.strip()
    try:
        name = pycountry.countries.lookup(text).name
    except LookupError:
        # The names of the renamed files have no accents ('Turkiye'), and those of pycountry do
        names = [country.name for country in pycountry.countries]
        name = next((name for name in names if _plain(name).lower() == _plain(text).lower()), '')
    return _plain(name).replace(' ', '-')


def _country_of_name(part: str) -> str:
    """The country that a part of the name of a file is: its name, or its code of three letters in upper case."""
    text = part.replace('-', ' ').strip()
    if len(text) > 3 or re.fullmatch(r'[A-Z]{3}', text):
        return _country_name(text)
    return ''


def _location_of_name(rest: str) -> Tuple[str, List[str]]:
    """The country ('' if there is none) and the words that can be the city in the name of a file without its scenario
    and year: 'GBR_London.Gatwick.037760_IWEC' -> ('United-Kingdom', ['London', 'Gatwick'])."""
    parts = [part for part in rest.split('_') if part.strip(' -.')]
    country = ''
    # A name with one part only is that of the city, also if it is that of a country ('Luxembourg')
    if len(parts) > 1:
        country = _country_of_name(parts[0].strip(' -.'))
        if country:
            parts = parts[1:]
    return country, _place_words(' '.join(parts))


def _location_of_address(answer: Mapping[str, Any], name_words: Sequence[str], header_city: str) -> Tuple[str, str]:
    """The country and the city ('' if they are not known) of an answer of the geocoder.

    The city is made of the words of the name of the file that are in the address; if there are none, of those of the
    city of the LOCATION line; else, it is the city of the address.
    """
    address = answer.get('address') or {}
    code = str(address.get('country_code') or '')
    country = _country_name(code) if code else ''
    if not country and address.get('country') and _is_latin(str(address['country'])):
        country = '-'.join(_words(address['country']))
    text = answer.get('display_name') or ' '.join(str(value) for value in address.values())
    words = {word.lower() for word in _words(text)}
    for candidates in (name_words, _place_words(header_city)):
        matches = [word for word in candidates if word.lower() in words]
        if matches:
            return country, capitalize_words(' '.join(matches))
    for key in _CITY_KEYS:
        if address.get(key) and _is_latin(str(address[key])):
            return country, capitalize_words(' '.join(_words(address[key])))
    return country, ''


# The geocoder ----------------------------------------------------------------------------------------------------

def import_geopy():
    """Import geopy, which is needed only to find the places of the coordinates.

    :return: The geopy module and its Nominatim geocoder class.
    :raises ImportError: If geopy is not installed.
    """
    try:
        import geopy
        import geopy.exc
        from geopy.geocoders import Nominatim
    except ImportError as err:
        raise ImportError(
            "accim needs the package 'geopy' to find the country and city of the EPW files from their coordinates. "
            "Please install it with: pip install geopy"
        ) from err
    return geopy, Nominatim


def _wait_turn(seconds: float) -> None:
    """Wait until ``seconds`` have passed since the last request to the geocoder."""
    global _last_request
    if _last_request is not None:
        remaining = _last_request + seconds - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
    _last_request = time.monotonic()


def give_address(latitude: Any, longitude: Any) -> OsmAddress:
    """The address of some coordinates in OpenStreetMap, asked to Nominatim with requests, without geopy.

    :param latitude: The latitude, in degrees.
    :param longitude: The longitude, in degrees.
    :raises requests.exceptions.RequestException: If Nominatim cannot be reached or refuses the request.
    """
    import requests

    url = f'https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat={latitude}&lon={longitude}'
    response = requests.get(url, headers={'User-Agent': NOMINATIM_USER_AGENT}, timeout=NOMINATIM_TIMEOUT)
    response.raise_for_status()
    answer = response.json()
    address = answer.get('address') or {}
    # Nominatim answers {'error': 'Unable to geocode'} for the coordinates without an address, as those in the sea
    return OsmAddress(address=address, error='' if address else str(answer.get('error', 'no address')))


def nominatim_geocoder(latitude: float, longitude: float) -> Optional[Mapping[str, Any]]:
    """The reverse geocoder of :func:`plan_epw_names` by default: Nominatim (OpenStreetMap) through geopy.

    If geopy cannot reach it, it is asked once more with requests (if it is installed), which verifies the certificates
    with those of certifi instead of those of the system; not if Nominatim has refused the request.

    :return: The answer of Nominatim, or None if the coordinates have no address.
    :raises ImportError: If geopy is not installed.
    :raises geopy.exc.GeocoderServiceError: If Nominatim cannot be reached or refuses the request.
    """
    geopy, nominatim = import_geopy()
    refused = (geopy.exc.GeocoderQuotaExceeded, geopy.exc.GeocoderInsufficientPrivileges,
               geopy.exc.GeocoderAuthenticationFailure)
    try:
        location = nominatim(user_agent=NOMINATIM_USER_AGENT, timeout=NOMINATIM_TIMEOUT).reverse(
            f'{latitude},{longitude}')
    except refused:
        raise
    except geopy.exc.GeocoderServiceError as error:
        try:
            import requests
        except ImportError:
            raise error from None
        _wait_turn(SECONDS_BETWEEN_REQUESTS)
        try:
            found = give_address(latitude, longitude)
        except (requests.exceptions.RequestException, ValueError):
            raise error from None
        return {'address': found.address, 'display_name': found.full_address} if found.address else None
    return None if location is None else location.raw


class _Places:
    """The answers of the geocoder for the coordinates of the EPW files, each one asked once."""

    def __init__(self, geocoder: Geocoder, seconds_between_requests: float):
        self._geocoder = geocoder
        self._seconds = seconds_between_requests
        self._answers: Dict[Tuple[float, float], Tuple[Optional[Mapping[str, Any]], str]] = {}
        self._failures = 0

    def ask(self, coordinates: Tuple[float, float]) -> Tuple[Optional[Mapping[str, Any]], str]:
        """The answer of the geocoder (None without an address), and a note with what went wrong ('' if nothing)."""
        if coordinates not in self._answers:
            self._answers[coordinates] = self._ask(coordinates)
        return self._answers[coordinates]

    def _ask(self, coordinates: Tuple[float, float]) -> Tuple[Optional[Mapping[str, Any]], str]:
        text = f'{coordinates[0]}, {coordinates[1]}'
        if self._failures >= _MAX_FAILURES:
            return None, (f'the geocoder was not asked for the coordinates {text}, since it failed {self._failures} '
                          f'times in a row')
        _wait_turn(self._seconds)
        try:
            answer = self._geocoder(*coordinates)
        except ImportError:
            raise
        except Exception as error:  # noqa: BLE001 (each geocoder has its errors, and the plan goes on without it)
            self._failures += 1
            return None, f'the geocoder failed for the coordinates {text}: {type(error).__name__}: {error}'
        self._failures = 0
        if not answer or not answer.get('address'):
            return None, f'the geocoder gives no address for the coordinates {text}'
        return answer, ''


# The paths -------------------------------------------------------------------------------------------------------

def _same_file(path: str, other: str) -> bool:
    """Whether two paths are of the same file, which exists."""
    return os.path.exists(path) and os.path.exists(other) and os.path.samefile(path, other)


def _path_key(path: str) -> Tuple[Any, str]:
    """What identifies the path of a file that may not exist: its folder, which can be written in several ways (a
    junction, a mapped drive and its network path...), and its name in lower case, since two names that differ only in
    their case are the same file in Windows and macOS."""
    folder, name = os.path.split(os.path.abspath(path))
    try:
        status = os.stat(folder)
    except OSError:
        status = None
    if status is None or not status.st_ino:
        # The folder does not exist, or its file system does not identify it
        return os.path.normcase(os.path.realpath(folder)), name.lower()
    return (status.st_dev, status.st_ino), name.lower()


def _without_repetitions(paths: Iterable[str]) -> List[str]:
    """The paths, in order, without those of a file that is already among them."""
    unique: Dict[Tuple[Any, str], str] = {}
    for path in paths:
        unique.setdefault(_path_key(path), path)
    return list(unique.values())


# The plan --------------------------------------------------------------------------------------------------------

def _find_epw_files(epw_files: Union[PathLike, Iterable[PathLike], None], path: Optional[PathLike]) -> List[str]:
    """The absolute paths of the EPW files to name, each one once.

    :raises FileNotFoundError: If one does not exist.
    """
    folder = os.path.abspath(os.fspath(path) if path is not None else os.getcwd())
    if epw_files is None:
        return [os.path.join(folder, name) for name in sorted(os.listdir(folder)) if name.lower().endswith('.epw')]
    if isinstance(epw_files, (str, os.PathLike)):
        epw_files = [epw_files]
    paths = _without_repetitions(os.path.normpath(os.path.join(folder, os.fspath(file))) for file in epw_files)
    missing = [file for file in paths if not os.path.isfile(file)]
    if missing:
        raise FileNotFoundError(f'These EPW files do not exist: {missing}.')
    return paths


def _locations_by_file(locations: Optional[Mapping[str, Mapping[str, Any]]], paths: Sequence[str]) -> Dict[str, Dict]:
    """The values given for each file, by its name.

    :raises ValueError: If a file is not among the EPW files, or a part does not exist.
    """
    names = {}
    for path in paths:
        name = os.path.basename(path)
        names[name] = names[os.path.splitext(name)[0]] = name
    given: Dict[str, Dict] = {}
    for key, values in (locations or {}).items():
        if key not in names:
            raise ValueError(f'locations has {key!r}, which is not one of the EPW files: '
                             f'{[os.path.basename(path) for path in paths]}.')
        if not isinstance(values, Mapping) or set(values) - set(_PARTS):
            raise ValueError(f'locations[{key!r}] is {values!r}: it must be a dictionary with any of the keys '
                             f'{list(_PARTS)}.')
        given.setdefault(names[key], {}).update({part: value for part, value in values.items() if value is not None})
    return given


def _plan_one(path: str, given: Mapping[str, Any], places: Optional[_Places]) -> EpwName:
    """The entry of the plan of an EPW file."""
    file_name = os.path.basename(path)
    scenario, year, rest, ambiguous = _scenario_and_year(os.path.splitext(file_name)[0])
    notes = []

    scenario_source, year_source = FILE_NAME if scenario else DEFAULT, FILE_NAME if year else DEFAULT
    if 'scenario' in given:
        scenario, scenario_source = _given_scenario(given['scenario'], file_name), GIVEN
        ambiguous = [text for text in ambiguous if not text.startswith('scenario:')]
    elif not scenario:
        scenario = PRESENT
        notes.append(f'the file name has no scenario: {PRESENT} is taken')
    if 'year' in given:
        year, year_source = _given_year(given['year'], file_name), GIVEN
        ambiguous = [text for text in ambiguous if not text.startswith('year:')]
        if scenario == PRESENT and year != PRESENT:
            raise ValueError(f'The year given for {file_name} is {given["year"]!r}, but its scenario is {PRESENT}, '
                             f'whose names have no year: give also its scenario.')
    elif scenario == PRESENT:
        year, year_source = PRESENT, DEFAULT
    elif not year:
        year = PRESENT
        notes.append(f'the file name has no year for the scenario {scenario}: the new name has none')

    # The country and the city, from the first source that has each one
    found = {part: (_given_place(given[part], part, file_name), GIVEN) for part in ('country', 'city')
             if part in given}
    header = _read_header(path)
    if header.note:
        notes.append(header.note)
    name_country, name_words = _location_of_name(rest)
    header_country = _country_name(header.country) if len(header.country) > 1 else ''
    if len(header.country) > 1 and not header_country:
        notes.append(f'the country of the LOCATION line is not known: {header.country!r}')
    address = ''
    if places is not None and header.coordinates is not None and len(found) < 2:
        answer, note = places.ask(header.coordinates)
        if note:
            notes.append(note)
        if answer is not None:
            address = _plain(answer.get('display_name') or '')
            country, city = _location_of_address(answer, name_words, header.city)
            for part, value in (('country', country), ('city', city)):
                if value:
                    found.setdefault(part, (value, COORDINATES))
            if country and header_country and country != header_country and found['country'][1] != GIVEN:
                ambiguous.append(f'country: the coordinates are of {country} and the LOCATION line says '
                                 f'{header_country}; {country} is taken')
    for part, value, source in (
            ('country', header_country, LOCATION_LINE),
            ('city', capitalize_words(' '.join(_place_words(header.city))), LOCATION_LINE),
            ('country', name_country, FILE_NAME),
            ('city', capitalize_words(' '.join(name_words)), FILE_NAME)):
        if value:
            found.setdefault(part, (value, source))

    country, country_source = found.get('country', ('', ''))
    city, city_source = found.get('city', ('', ''))
    if not f'{country}{city}'.isascii():
        notes.append('the new name is not ASCII: accim.run.run_ep() takes it, but EnergyPlus without accim writes no '
                     'CSV file for the simulations with such names on Windows')
    return EpwName(path=path, country=country, city=city, scenario=scenario, year=year,
                   country_source=country_source, city_source=city_source, scenario_source=scenario_source,
                   year_source=year_source, address=address, ambiguous=tuple(ambiguous), notes=tuple(notes))


def plan_epw_names(
        epw_files: Union[PathLike, Iterable[PathLike], None] = None,
        path: Optional[PathLike] = None,
        locations: Optional[Mapping[str, Mapping[str, Any]]] = None,
        geocode: bool = False,
        geocoder: Optional[Geocoder] = None,
        seconds_between_requests: float = SECONDS_BETWEEN_REQUESTS,
) -> List[EpwName]:
    """Find the names 'Country_City_Scenario-Year' or 'Country_City_Present' of some EPW files. It writes no files and
    asks no questions.

    The country and the city come from the first of these sources that has each one:

    1. ``locations``, the values given for the file;
    2. with ``geocode=True``, the address of the coordinates of the EPW file: the city is made of the words of the name
       of the file that are in the address ('GBR_London.Gatwick.037760_IWEC' -> 'London-Gatwick'), or else of those of
       the city of its LOCATION line, or else it is the city of the address;
    3. the LOCATION line, the first one of the EPW file;
    4. the name of the file.

    The scenario and the year come from ``locations`` or from the name of the file (:data:`SCENARIO_SPELLINGS`, and a
    year from 2000 to 2100). A name without a scenario is of the present, and the new name of a scenario without a year
    has no year ('United-Kingdom_Aberdeen_RCP85').

    :param epw_files: The EPW files (names in ``path``, or paths); None for all those of ``path``.
    :param path: The folder of the EPW files; None for the working folder.
    :param locations: The values given for some files, by the name of the file (with or without its extension): a
        dictionary with any of the keys 'country', 'city', 'scenario' and 'year'. The blanks and underscores of the
        countries and cities become hyphens. The letters that are not ASCII are kept, with a note in the plan, since
        EnergyPlus without accim (:func:`accim.run.run_ep`) writes no CSV file for the names that have them on Windows;
        the other sources give ASCII names only.
    :param geocode: True to find the places of the coordinates of the files whose country or city is not given. It needs
        an internet connection with the default geocoder. Without a connection, the plan goes on with the other
        sources, and its notes say so.
    :param geocoder: The reverse geocoder: a function of the latitude and the longitude that returns an answer as those
        of Nominatim (``{'address': {'city': ..., 'country_code': ...}, 'display_name': ...}``), or None. By default,
        :func:`nominatim_geocoder`. It is called once for each different pair of coordinates, rounded to 3 decimals.
    :param seconds_between_requests: The least time between two calls to the geocoder: one second, as the usage policy
        of Nominatim asks for.
    :return: An :class:`EpwName` for each EPW file, in the order given, or by name.
    :raises FileNotFoundError: If an EPW file does not exist.
    :raises ValueError: If ``locations`` has a file that is not among the EPW files, or a value that is not valid.
    :raises ImportError: If the default geocoder is needed and geopy is not installed.
    """
    paths = _find_epw_files(epw_files, path)
    given = _locations_by_file(locations, paths)
    places = _Places(geocoder or nominatim_geocoder, seconds_between_requests) if geocode else None
    return [_plan_one(file, given.get(os.path.basename(file), {}), places) for file in paths]


# The files -------------------------------------------------------------------------------------------------------

def _targets(plan: Sequence[EpwName], output_dir: Optional[PathLike], overwrite: bool) -> List[Tuple[EpwName, str]]:
    """The path of the copy of each EPW file of the plan.

    :raises ValueError: If a name is incomplete, or two files get the same one.
    :raises FileNotFoundError: If an EPW file does not exist.
    :raises FileExistsError: If a copy would replace a file and ``overwrite`` is False.
    """
    problems = [f'{entry.file_name}: the {" and the ".join(entry.missing)} could not be found'
                for entry in plan if entry.missing]
    targets, by_target = [], {}
    for entry in plan:
        if entry.missing:
            continue
        folder = os.path.abspath(os.fspath(output_dir)) if output_dir is not None else os.path.dirname(entry.path)
        target = os.path.join(folder, f'{entry.new_name}.epw')
        targets.append((entry, target))
        by_target.setdefault(_path_key(target), []).append(entry)
    problems += [f'{", ".join(entry.file_name for entry in entries)}: they get the same name, {entries[0].new_name}'
                 for entries in by_target.values() if len(entries) > 1]
    if problems:
        raise ValueError('No EPW file has been renamed. ' + '; '.join(problems) + '. Give the country, the city, the '
                         'scenario or the year of these files (locations of plan_epw_names, amendments of '
                         'rename_epw_files), or leave them out.')
    gone = [entry.path for entry in plan if not os.path.isfile(entry.path)]
    if gone:
        raise FileNotFoundError(f'No EPW file has been renamed. These EPW files do not exist: {gone}.')
    existing = [target for entry, target in targets if os.path.exists(target) and not _same_file(entry.path, target)
                and (not overwrite or os.path.isdir(target))]
    if existing:
        raise FileExistsError(f'No EPW file has been renamed. These files already exist: {existing}. Use another '
                              f'output_dir, or overwrite=True to replace them.')
    return targets


def apply_epw_names(plan: Iterable[EpwName], output_dir: Optional[PathLike] = None, overwrite: bool = False,
                    delete_originals: bool = False) -> List[str]:
    """Copy the EPW files of a plan with their new names. Everything is checked before any file is written.

    :param plan: The entries of :func:`plan_epw_names` (all or some of them).
    :param output_dir: The folder of the copies, which is made if it does not exist; None to copy each EPW file to its
        own folder.
    :param overwrite: True to replace the files that already have the new names.
    :param delete_originals: True to delete the original EPW files, once all of them have been copied.
    :return: The paths of the files written, in the order of the plan. A file that already has its new name is neither
        copied nor deleted, and it is not among them.
    :raises ValueError: If the name of a file is incomplete, or two files get the same name.
    :raises FileNotFoundError: If an EPW file does not exist.
    :raises FileExistsError: If a file has already one of the new names, and ``overwrite`` is False.
    """
    copies = [(entry.path, target) for entry, target in _targets(list(plan), output_dir, overwrite)
              if not _same_file(entry.path, target)]
    staged = []
    try:
        # All the copies are made with temporary names first, so that a file of the plan that has the new name of
        # another one is read before it is replaced, and that an error while copying leaves no new file
        for source, target in copies:
            folder = os.path.dirname(target)
            os.makedirs(folder, exist_ok=True)
            handle, temporary = tempfile.mkstemp(prefix='.accim_', suffix='.tmp', dir=folder)
            os.close(handle)
            staged.append(temporary)
            shutil.copy(source, temporary)
        for temporary, (_, target) in zip(staged, copies):
            os.replace(temporary, target)
    finally:
        for temporary in staged:
            if os.path.exists(temporary):
                os.remove(temporary)
    if delete_originals:
        # An original that was replaced by the copy of another one is no longer an original. The files are compared, not
        # their paths, since the output folder can be the folder of the originals written in another way
        originals = [source for source, _ in copies if not any(_same_file(source, target) for _, target in copies)]
        for source in originals:
            os.remove(source)
    return [target for _, target in copies]
