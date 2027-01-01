"""Tests for accim.data.epw_names: the plan of the names of the EPW files, and the copies with these names.

The geocoders are fake functions, so nothing is sent to OpenStreetMap.
"""
import dataclasses
import os
import shutil

import pytest

import accim.data.epw_names as epw_names
from accim.data.epw_names import apply_epw_names, plan_epw_names
from accim.data.postprocessing.simulation_csv import split_epw_name

LONDON = 'LOCATION,LONDON/GATWICK,-,GBR,IWEC Data,037760,51.15,-0.18,0.0,62.0'
SEVILLE = 'LOCATION,SEVILLA,-,ESP,IWEC Data,083910,37.42,-5.90,1.0,31.0'
#: The LOCATION line of the files of some generators of weather data, without the country
PONTA_GROSSA = 'LOCATION,GC03_Ponta Grossa,-,-,MN8,999,-25.095,-50.162,-3,963'
NOWHERE = 'LOCATION,-,-,-,-,-,0,0,0,0'


@pytest.fixture
def make(tmp_path):
    """Write EPW files with a LOCATION line and their name as the second line."""
    def write(**files):
        for name, header in files.items():
            (tmp_path / f'{name}.epw').write_text(f'{header}\n{name}\n', encoding='utf-8')
        return tmp_path
    return write


def _one(folder, name, **arguments):
    [entry] = plan_epw_names([f'{name}.epw'], path=folder, **arguments)
    return entry


def _answer(display_name, **address):
    return lambda latitude, longitude: {'address': address, 'display_name': display_name}


# The scenario and the year -------------------------------------------------------------------------------------------

@pytest.mark.parametrize('name, scenario, year, new_name', [
    ('Seville', 'Present', 'Present', 'Spain_Sevilla_Present'),
    ('Current_Seville', 'Present', 'Present', 'Spain_Sevilla_Present'),
    ('Seville_Presente_2050', 'Present', 'Present', 'Spain_Sevilla_Present'),
    ('RCP852100_Seville', 'RCP85', '2100', 'Spain_Sevilla_RCP85-2100'),
    ('Seville_rcp8.5-2050', 'RCP85', '2050', 'Spain_Sevilla_RCP85-2050'),
    ('Seville_RCP2.5_2050', 'RCP26', '2050', 'Spain_Sevilla_RCP26-2050'),
    ('Seville_ssp245_2050', 'SSP245', '2050', 'Spain_Sevilla_SSP245-2050'),
    ('Seville_SSP5-8.5_2080', 'SSP585', '2080', 'Spain_Sevilla_SSP585-2080'),
    ('Seville_Present_ssp245_2050', 'SSP245', '2050', 'Spain_Sevilla_SSP245-2050'),
    # A year that is not a decade, and a number of a station that has one in it
    ('Seville_ssp245_2045', 'SSP245', '2045', 'Spain_Sevilla_SSP245-2045'),
    ('Seville.720800_ssp245_2050', 'SSP245', '2050', 'Spain_Sevilla_SSP245-2050'),
    # A scenario without a year
    ('Seville_RCP85', 'RCP85', 'Present', 'Spain_Sevilla_RCP85'),
])
def test_the_scenario_and_the_year_of_the_file_name(make, name, scenario, year, new_name):
    entry = _one(make(**{name: SEVILLE}), name)

    assert (entry.scenario, entry.year, entry.new_name) == (scenario, year, new_name)
    assert entry.missing == () and entry.ambiguous == ()
    assert (entry.country_source, entry.city_source) == ('LOCATION line', 'LOCATION line')


def test_what_the_file_name_does_not_say_is_in_the_notes(make):
    folder = make(Seville=SEVILLE, Seville_RCP85=SEVILLE, Seville_RCP45_RCP85_2050_2100=SEVILLE)

    assert _one(folder, 'Seville').notes == ('the file name has no scenario: Present is taken',)
    assert _one(folder, 'Seville').scenario_source == 'default'
    assert _one(folder, 'Seville_RCP85').notes == (
        'the file name has no year for the scenario RCP85: the new name has none',)
    several = _one(folder, 'Seville_RCP45_RCP85_2050_2100')
    assert several.new_name == 'Spain_Sevilla_RCP85-2100'
    assert several.ambiguous == ('scenario: the file name has RCP45, RCP85; RCP85 is taken',
                                 'year: the file name has 2050, 2100; 2100 is taken')


# The country and the city --------------------------------------------------------------------------------------------

def test_the_order_of_the_sources_of_the_location(make):
    name = 'GBR_London.Gatwick.037760_IWEC'
    folder = make(**{name: LONDON})
    geocoder = _answer('London Gatwick Airport, Charlwood, Surrey, England, United Kingdom', village='Charlwood',
                       country='United Kingdom', country_code='gb')

    given = _one(folder, name, geocode=True, geocoder=geocoder, locations={name: {'city': 'greater London'}})
    assert (given.city, given.city_source, given.country, given.country_source) == (
        'greater-London', 'given', 'United-Kingdom', 'coordinates')
    asked = _one(folder, name, geocode=True, geocoder=geocoder)
    assert (asked.city, asked.city_source) == ('London-Gatwick', 'coordinates')
    assert asked.address.startswith('London Gatwick Airport')
    assert _one(folder, name).city_source == 'LOCATION line'
    nowhere = make(**{name: NOWHERE})
    entry = _one(nowhere, name)
    assert (entry.new_name, entry.country_source, entry.city_source) == (
        'United-Kingdom_London-Gatwick_Present', 'file name', 'file name')


@pytest.mark.parametrize('name, header, answer, city', [
    # The words of the file name in the address, without accents and in any case
    ('RCP26_2100_GC03_ponta_grossa', PONTA_GROSSA, _answer('Ponta Grossa, Paraná, Brasil', country_code='br'),
     'Ponta-Grossa'),
    ('Current_Chapeco', NOWHERE, _answer('Chapecó, Santa Catarina, Brasil', country_code='br'), 'Chapeco'),
    # Without any, those of the LOCATION line, and then the city of the address
    ('weather', SEVILLE, _answer('Sevilla, Andalucía, España', city='Otra', country_code='es'), 'Sevilla'),
    ('weather', NOWHERE, _answer('Calle, Sevilla la Nueva, España', town='Sevilla la Nueva', country_code='es'),
     'Sevilla-La-Nueva'),
    # The transliteration of other alphabets is not the name of the city
    ('weather', 'LOCATION,TOKYO,-,JPN,-,-,35.7,139.7,9,5', _answer('東京都, 日本', city='東京都', country_code='jp'),
     'Tokyo'),
])
def test_the_city_of_the_coordinates(make, name, header, answer, city):
    entry = _one(make(**{name: header}), name, geocode=True, geocoder=answer)

    assert entry.city == city and entry.missing == ()


def test_the_country_of_a_renamed_file_is_not_part_of_its_city(make):
    name = 'Spain_Sevilla_Present'
    answer = _answer('Sevilla, Andalucía, Spain', city='Sevilla', country_code='es')

    assert _one(make(**{name: SEVILLE}), name, geocode=True, geocoder=answer).new_name == name
    assert _one(make(Luxembourg_Present=NOWHERE), 'Luxembourg_Present').city == 'Luxembourg'


def test_a_country_of_the_coordinates_that_is_not_that_of_the_header_is_ambiguous(make):
    entry = _one(make(Seville=SEVILLE), 'Seville', geocode=True, geocoder=_answer('Lagos', country_code='pt'))

    assert entry.country == 'Portugal'
    assert entry.ambiguous == ('country: the coordinates are of Portugal and the LOCATION line says Spain; Portugal '
                               'is taken',)


def test_what_is_not_found_is_missing(make):
    folder = make(Seville=NOWHERE)
    (folder / 'empty.epw').write_bytes(b'')

    entry = _one(folder, 'Seville')
    assert entry.missing == ('country',) and entry.new_name is None and entry.city == 'Seville'
    assert dataclasses.replace(entry, country='Spain').new_name == 'Spain_Seville_Present'
    assert 'does not begin with a LOCATION line' in _one(folder, 'empty').notes[-1]


@pytest.mark.parametrize('name, header, geocoder, source', [
    ('Ankara', 'LOCATION,ANKARA,-,TUR,-,-,40.12,32.98,2,949', None, 'LOCATION line'),
    ('TUR_Ankara', NOWHERE, None, 'file name'),
    ('Turkiye_Ankara', NOWHERE, None, 'file name'),
    ('Ankara', NOWHERE, _answer('Ankara, Türkiye', country_code='tr'), 'coordinates'),
    ('Ankara', NOWHERE, _answer('Ankara, Türkiye', country='Türkiye'), 'coordinates'),
])
def test_the_country_that_is_found_is_ascii(make, name, header, geocoder, source):
    # EnergyPlus without accim writes no CSV file for the simulations whose names are not ASCII
    entry = _one(make(**{name: header}), name, geocode=geocoder is not None, geocoder=geocoder)

    assert (entry.new_name, entry.country_source) == ('Turkiye_Ankara_Present', source)
    assert not any('ASCII' in note for note in entry.notes)


def test_a_given_country_that_is_not_ascii_is_kept_with_a_note(make):
    entry = _one(make(Ankara=NOWHERE), 'Ankara', locations={'Ankara': {'country': 'Türkiye'}})

    assert entry.new_name == 'Türkiye_Ankara_Present'
    assert 'the new name is not ASCII: accim.run.run_ep() takes it, but EnergyPlus without accim' in entry.notes[-1]


def test_a_header_that_is_not_utf_8(tmp_path):
    (tmp_path / 'a.epw').write_bytes('LOCATION,MÁLAGA,-,ESP,-,-,36.7,-4.4,1,7\n'.encode('latin-1'))

    assert _one(tmp_path, 'a').new_name == 'Spain_Malaga_Present'


# The geocoder --------------------------------------------------------------------------------------------------------

@pytest.fixture
def clock(monkeypatch):
    """A clock that only moves when the module sleeps; the pauses."""
    pauses, now = [], [100.0]

    def sleep(seconds):
        pauses.append(seconds)
        now[0] += seconds

    monkeypatch.setattr(epw_names.time, 'monotonic', lambda: now[0])
    monkeypatch.setattr(epw_names.time, 'sleep', sleep)
    monkeypatch.setattr(epw_names, '_last_request', None)
    return pauses


def test_the_geocoder_is_called_once_for_each_place_and_once_a_second(make, clock):
    folder = make(Seville=SEVILLE, Seville_ssp245_2050=SEVILLE.replace('37.42', '37.42004'), London=LONDON)
    calls = []

    def geocoder(latitude, longitude):
        calls.append((latitude, longitude))
        return {'address': {'country_code': 'gb' if latitude > 50 else 'es'}, 'display_name': 'London, Sevilla'}

    plan = plan_epw_names(path=folder, geocode=True, geocoder=geocoder)

    assert sorted(calls) == [(37.42, -5.9), (51.15, -0.18)] and clock == [1.0]
    assert [entry.new_name for entry in plan] == ['United-Kingdom_London_Present', 'Spain_Sevilla_Present',
                                                  'Spain_Sevilla_SSP245-2050']
    # The files whose country and city are given are not asked for
    plan_epw_names(['London.epw'], path=folder, geocode=True, geocoder=lambda *coordinates: pytest.fail('asked'),
                   locations={'London': {'country': 'United Kingdom', 'city': 'London'}})


def test_the_errors_of_the_geocoder_are_notes_of_the_plan(make, clock):
    folder = make(a=SEVILLE, b=LONDON, c=PONTA_GROSSA)
    calls = []

    def geocoder(latitude, longitude):
        calls.append(latitude)
        raise ConnectionError('no network')

    plan = plan_epw_names(path=folder, geocode=True, geocoder=geocoder)

    # It goes on with the LOCATION line, and does not wait for a geocoder that is not there for every file
    assert len(calls) == 2
    assert [entry.city for entry in plan] == ['Sevilla', 'London-Gatwick', 'Ponta-Grossa']
    assert 'ConnectionError: no network' in plan[0].notes[-1] and 'was not asked' in plan[2].notes[-1]
    assert plan[2].missing == ('country',)


# The arguments -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('locations, message', [
    ({'Paris': {'city': 'Paris'}}, "locations has 'Paris', which is not one of the EPW files"),
    ({'Seville': 'Sevilla'}, 'must be a dictionary with any of the keys'),
    ({'Seville': {'town': 'Sevilla'}}, 'must be a dictionary with any of the keys'),
    ({'Seville': {'city': 'a/b'}}, "The city given for Seville.epw is 'a/b'"),
    ({'Seville': {'country': ' '}}, 'The country given for Seville.epw'),
    ({'Seville': {'scenario': 'high emissions'}}, "The scenario given for Seville.epw is 'high emissions'"),
    ({'Seville': {'scenario': 'RCP85', 'year': 'soon'}}, "The year given for Seville.epw is 'soon'"),
    ({'Seville': {'year': 2050}}, 'give also its scenario'),
])
def test_the_values_given_are_checked(make, locations, message):
    with pytest.raises(ValueError, match=message):
        plan_epw_names(path=make(Seville=SEVILLE), locations=locations)


def test_the_files_given(make, monkeypatch):
    folder = make(Seville=SEVILLE, London=LONDON)
    given = _one(folder, 'Seville', locations={'Seville.epw': {'scenario': 'rcp8.5', 'year': 2100}})
    assert given.new_name == 'Spain_Sevilla_RCP85-2100'
    assert plan_epw_names(folder / 'London.epw') == plan_epw_names(['London.epw'], path=folder)
    assert plan_epw_names([], path=folder) == []
    with pytest.raises(FileNotFoundError, match='Paris.epw'):
        plan_epw_names(['Paris.epw'], path=folder)
    monkeypatch.chdir(folder)
    assert [entry.file_name for entry in plan_epw_names()] == ['London.epw', 'Seville.epw']


# The copies ----------------------------------------------------------------------------------------------------------

def _names(folder):
    return sorted(path.name for path in folder.iterdir())


def test_the_files_are_copied_with_their_new_names(make, tmp_path):
    folder = make(Seville=SEVILLE, Seville_ssp245_2050=SEVILLE)
    plan = plan_epw_names(path=folder)
    assert _names(folder) == ['Seville.epw', 'Seville_ssp245_2050.epw']

    written = apply_epw_names(plan, output_dir=tmp_path / 'new' / 'names')

    assert written == [str(tmp_path / 'new' / 'names' / name)
                       for name in ('Spain_Sevilla_Present.epw', 'Spain_Sevilla_SSP245-2050.epw')]
    with open(written[1], encoding='utf-8') as file:
        assert file.read().endswith('\nSeville_ssp245_2050\n')
    assert _names(folder) == ['Seville.epw', 'Seville_ssp245_2050.epw', 'new']
    apply_epw_names(plan, delete_originals=True)
    assert _names(folder) == ['Spain_Sevilla_Present.epw', 'Spain_Sevilla_SSP245-2050.epw', 'new']


def test_nothing_is_written_if_a_name_is_not_valid(make):
    folder = make(Seville=SEVILLE, Seville_IWEC=SEVILLE, weather=NOWHERE)
    with pytest.raises(ValueError, match=r'weather\.epw: the country could not be found; Seville\.epw, '
                                         r'Seville_IWEC\.epw: they get the same name, Spain_Sevilla_Present'):
        apply_epw_names(plan_epw_names(path=folder), delete_originals=True)
    assert _names(folder) == ['Seville.epw', 'Seville_IWEC.epw', 'weather.epw']


def test_a_file_is_replaced_only_with_overwrite(make):
    folder = make(London=LONDON, Seville=SEVILLE)
    target = folder / 'Spain_Sevilla_Present.epw'
    target.write_text('other', encoding='utf-8')
    plan = plan_epw_names(['London.epw', 'Seville.epw'], path=folder)

    with pytest.raises(FileExistsError, match='already exist.*Spain_Sevilla_Present.epw.*overwrite=True'):
        apply_epw_names(plan)
    assert _names(folder) == ['London.epw', 'Seville.epw', target.name] and target.read_text() == 'other'
    apply_epw_names(plan, overwrite=True)
    assert target.read_text(encoding='utf-8') == f'{SEVILLE}\nSeville\n'


def test_a_file_that_has_its_new_name_is_left_as_it_is(make):
    folder = make(Spain_Sevilla_Present=SEVILLE)

    assert apply_epw_names(plan_epw_names(path=folder), delete_originals=True) == []
    assert _names(folder) == ['Spain_Sevilla_Present.epw']


def test_two_files_can_swap_their_names(make):
    folder = make(Spain_A_Present=SEVILLE, Spain_B_Present=SEVILLE)
    plan = plan_epw_names(path=folder, locations={'Spain_A_Present': {'city': 'B'}, 'Spain_B_Present': {'city': 'A'}})

    apply_epw_names(plan, overwrite=True, delete_originals=True)

    assert _names(folder) == ['Spain_A_Present.epw', 'Spain_B_Present.epw']
    assert (folder / 'Spain_A_Present.epw').read_text(encoding='utf-8').endswith('\nSpain_B_Present\n')


@pytest.fixture
def linked(make, tmp_path):
    """Make a second path of the folder of the EPW files (a junction in Windows, a symbolic link elsewhere)."""
    link = tmp_path.parent / f'{tmp_path.name}_link'

    def write(**files):
        folder = make(**files)
        if os.name == 'nt':
            import _winapi

            _winapi.CreateJunction(str(folder), str(link))
        else:
            link.symlink_to(folder, target_is_directory=True)
        return folder, link

    yield write
    if os.path.lexists(link):
        os.rmdir(link) if os.name == 'nt' else link.unlink()


def test_a_copy_is_not_deleted_if_the_output_folder_is_that_of_the_originals(linked):
    folder, link = linked(a=SEVILLE, Spain_Seville_Present=SEVILLE)
    plan = plan_epw_names(path=folder, locations={'a': {'city': 'Seville'}, 'Spain_Seville_Present': {'city': 'Madrid'}})

    # The new name of a.epw is that of the other file, by any path of the folder
    with pytest.raises(FileExistsError, match='already exist'):
        apply_epw_names(plan, output_dir=link)
    written = apply_epw_names(plan, output_dir=link, overwrite=True, delete_originals=True)

    assert all(os.path.isfile(path) for path in written)
    assert _names(folder) == ['Spain_Madrid_Present.epw', 'Spain_Seville_Present.epw']
    assert (folder / 'Spain_Seville_Present.epw').read_text(encoding='utf-8').endswith('\na\n')
    assert (folder / 'Spain_Madrid_Present.epw').read_text(encoding='utf-8').endswith('\nSpain_Seville_Present\n')


def test_two_paths_of_a_folder_are_the_same_folder(linked):
    folder, link = linked(a=SEVILLE, b=SEVILLE)

    assert len(plan_epw_names([folder / 'a.epw', link / 'a.epw'])) == 1
    with pytest.raises(ValueError, match=r'a\.epw, b\.epw: they get the same name, Spain_Sevilla_Present'):
        apply_epw_names(plan_epw_names([folder / 'a.epw', link / 'b.epw']), overwrite=True)
    assert _names(folder) == ['a.epw', 'b.epw']


def test_an_error_while_copying_leaves_the_folder_as_it_was(make, monkeypatch):
    folder = make(London=LONDON, Seville=SEVILLE)
    plan = plan_epw_names(path=folder)
    copy = shutil.copy

    def full_disk(source, target):
        if os.path.basename(source) == 'Seville.epw':
            raise OSError('No space left on device')
        return copy(source, target)

    monkeypatch.setattr(shutil, 'copy', full_disk)
    with pytest.raises(OSError, match='No space left'):
        apply_epw_names(plan, delete_originals=True)
    assert _names(folder) == ['London.epw', 'Seville.epw']


@pytest.mark.parametrize('name', ['Seville', 'Seville_RCP85', 'Seville_ssp245_2050', 'Seville_RCP2.6_2100'])
@pytest.mark.parametrize('city', ['Sevilla', 'Sevilla la_Nueva'])
def test_the_new_names_are_read_back_by_the_table(make, name, city):
    [entry] = plan = plan_epw_names(path=make(**{name: SEVILLE}), locations={name: {'city': city}})
    [written] = apply_epw_names(plan)

    read = split_epw_name(os.path.splitext(os.path.basename(written))[0])

    assert (read['EPW_Country_name'], read['EPW_City_or_subcountry'], read['EPW_Scenario'], read['EPW_Year']) == (
        entry.country, entry.city, entry.scenario, entry.year)
