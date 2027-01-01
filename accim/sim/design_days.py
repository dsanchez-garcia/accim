# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The design days of the models and the weather files that simulate them.

EnergyPlus sizes the autosized HVAC systems of a model with its design days (``SizingPeriod:DesignDay``), whatever the
weather file of the simulation is. accim simulates a model with many weather files: those of other places, and those of
the same place in the future. If one is much hotter or colder than the design days, the systems may be too small for it,
and EnergyPlus does not say it (its ``.err`` file only tells that the places are not the same).

:func:`warn_mild_design_days` warns of it before the simulations. It compares the temperatures and not the places: a
weather file of the same place in the future can be as far from the design days as that of another climate, and the
design days of a near climate are good enough.

The margins, :data:`HOTTER` and :data:`COLDER`, come from simulations of the hottest four weeks of Ahmedabad and Seville
and of the coldest ones of Chicago and Aberdeen, with design days from 0 to 10 K milder than the weather file, or up to
30 K in the cold (EnergyPlus 25.1, 2027-01-01):

- With hot design days up to 3 K milder, the electricity of the HVAC systems was within 5 % of that with design days as
  hot as the weather file. At 4 K, the VRF systems of accim used 28 % less and were up to 8 K above the cooling setpoint
  in comfort mode 1 of EN 16798-1 in Ahmedabad: its setpoints are static beyond the applicability limits, and the mean
  of a milder design day is within them. Packaged units were above the setpoint in almost three times as many hours.
- With cold ones up to 6 K milder, the hours below the heating setpoint hardly changed (at most, from 58 to 63 of 480):
  EnergyPlus gives the heating 25 % more than the load of the design day, which has no sun and no internal gains. In
  Aberdeen, without internal gains either in the simulation, they were 8 to 11 of 480 at 10 K, and 71 to 81 at 13 K.

The weather files of typical years are within about 1 K of the design temperatures of their place, and those of hot
years can be 2 to 3 K hotter.

It does not see the daily range of the design days, which decides with their maximum whether their mean is within the
applicability limits, and so the size of the VRF systems in comfort modes 1 and 2 (section 4.2 of the detailed use).
"""

import functools
import math
import os
import re
import warnings
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple, Union

from accim._stack_level import find_stack_level

__all__ = ['COLDER', 'HOTTER', 'DesignDaysWarning', 'warn_mild_design_days']

PathLike = Union[str, os.PathLike]

#: How much hotter than the hottest design day of a model a weather file has to be to warn of it (K)
HOTTER = 3.0
#: How much colder than the coldest design day of a model a weather file has to be to warn of it (K)
COLDER = 6.0
#: The part of the hours of a weather file above its hot temperature, and below its cold one: that of the annual design
#: days of ASHRAE (the temperatures exceeded in 0.4 and in 99.6 % of the hours)
_PART_OF_THE_HOURS = 0.004
#: The dry-bulb temperature of the hours of a weather file that do not have it (°C)
_MISSING = 99.9
#: A weather file nearer than this to the place of a model is of the same place (km)
_SAME_PLACE = 50
#: How many models, and how many weather files of each one, a warning names
_SHOWN = 5
#: The HVAC mode of a zone in the programs of the ACCIS (1 is natural ventilation)
_HVAC_MODE = re.compile(r'^set\s+HVACmode\s*=\s*([\d.]+)$', re.IGNORECASE)
#: The beginning of the types of the objects with autosized fields that neither heat nor cool the zones
_NOT_HVAC = ('SIZING:', 'PLANTLOOP', 'PUMP:', 'WATERHEATER:')
#: What the types of the objects that heat the zones have
_HEATING = ('BASEBOARD', 'BOILER', 'COIL:HEATING', 'DISTRICTHEATING', 'HEATPUMP', 'IDEALLOADS', 'RADIANT', 'UNITHEATER')


class DesignDaysWarning(UserWarning):
    """Models whose design days, with which EnergyPlus sizes their HVAC systems, are much milder than the weather files
    that simulate them."""


class _Extremes(NamedTuple):
    """The hottest and the coldest temperature of the design days of a model, or of a weather file (°C), and the
    latitude and the longitude of its place, if they are known (degrees)."""

    hot: float
    cold: float
    place: Optional[Tuple[float, float]]


#: A model in a warning: its name, 'hottest' or 'coldest', and the temperature of that design day (°C)
_Case = Tuple[str, str, float]
#: The weather files of a model in a warning: the temperature of each one (°C), and whether it is of the same place
_Files = Dict[str, Tuple[float, bool]]
#: What this session has told: the name of a model and the temperature of its design day, a weather file and its own
_TOLD: Set[Tuple[str, float, str, float]] = set()


def warn_mild_design_days(models: Iterable[Tuple[str, Any, Iterable[PathLike]]]) -> None:
    """Warn of the models whose HVAC systems may be too small for the weather files that simulate them, since EnergyPlus
    sizes them with the design days of the model: 0.4 % of the hours of a weather file are more than :data:`HOTTER` K
    above the hottest design day, or more than :data:`COLDER` K below the coldest one.

    One warning (:class:`DesignDaysWarning`) tells all of them, without what another one of the same session has told.
    Each weather file is read once in a session, unless it changes.

    :param models: The name of each model; the model, as the path of its IDF, a text file with it (such as a StringIO)
        or its IDF object; and the paths of its weather files. The output IDFs that AddAccis makes of a model count as
        that model.
    """
    found: Dict[_Case, _Files] = {}
    idfs: Dict[_Case, Set[str]] = {}
    for file, model, epws in models:
        design = _design_of(model)
        if design is None:
            continue
        file = os.path.basename(str(file))
        name = re.sub(r'(\[.*|\.idf)$', '', file, flags=re.IGNORECASE)
        for path in map(os.path.abspath, epws):
            weather = _weather_of(path)
            if weather is None:
                continue
            for side, of_model, of_epw, excess in (
                    ('hottest', design.hot, weather.hot, weather.hot - design.hot - HOTTER),
                    ('coldest', design.cold, weather.cold, design.cold - weather.cold - COLDER)):
                if excess > 0 and (name, of_model, path, of_epw) not in _TOLD:
                    case = (name, side, of_model)
                    found.setdefault(case, {})[path] = (of_epw, _distance(design.place, weather.place) < _SAME_PLACE)
                    idfs.setdefault(case, set()).add(file)
    if found:
        _TOLD.update((name, of_model, path, of_epw) for (name, _, of_model), files in found.items()
                     for path, (of_epw, _) in files.items())
        warnings.warn(_message(found, idfs), DesignDaysWarning, stacklevel=find_stack_level())


def _message(found: Dict[_Case, _Files], idfs: Dict[_Case, Set[str]]) -> str:
    """The warning of some models, with the number of IDFs of each one."""
    lines: List[str] = []
    same_place: Dict[str, bool] = {}
    for case, files in found.items():
        name, side, of_model = case
        # The farthest from the design day first
        paths = sorted(files, key=lambda path: -abs(files[path][0] - of_model))
        same_place.update((os.path.basename(path), files[path][1]) for path in paths)
        number = f' ({len(idfs[case])} IDFs)' if len(idfs[case]) > 1 else ''
        shown = _first_ones([f'{os.path.basename(path)} ({files[path][0]:.1f} °C)' for path in paths])
        lines.append(f'- {name}{number}, whose {side} design day has {of_model:.1f} °C: {shown}')
    text = ('EnergyPlus sizes the HVAC systems of a model with its design days, whatever the weather file is, and some '
            'weather files are much hotter or colder than them:\n' + _first_ones(lines, '\n') + '\n'
            '0.4 % of the hours of a weather file are hotter, or colder, than the temperature given here. The systems '
            'may be too small for it: the zones may not reach their setpoints, and the energy is not that of systems '
            'sized for that weather.')
    if not all(same_place.values()):
        text += (' To size them for the place of each weather file, simulate it with an IDF that has the objects '
                 'SizingPeriod:DesignDay and Site:Location of its .ddy file, one IDF for each place.')
    near = [name for name, same in same_place.items() if same]
    if near:
        text += (f" {_first_ones(near)} {'is' if len(near) == 1 else 'are'} of the place of the design days, in "
                 f'another climate or year: give the design days of an IDF for it the temperature above (Maximum '
                 f'Dry-Bulb Temperature), or ignore this warning if the study is of the systems sized for the design '
                 f'days that the model has (its category is accim.sim.design_days.DesignDaysWarning).')
    return text


def _first_ones(texts: Sequence[str], separator: str = ', ') -> str:
    """The first :data:`_SHOWN` texts, and how many more there are."""
    more = [f'and {len(texts) - _SHOWN} more'] if len(texts) > _SHOWN else []
    return separator.join([*texts[:_SHOWN], *more])


def _design_of(model: Any) -> Optional[_Extremes]:
    """The extremes of the design days of a model, or None if its HVAC systems are not in danger: it has no design days,
    or it has sizing periods of the weather file too; it has no autosized HVAC objects (the ideal loads only take their
    size with a limit), or EnergyPlus does not size its zones; or it is an IDF whose zones are all in natural
    ventilation.

    The coldest temperature is that of no weather file if the only autosized heating is that of VRF systems, whose
    capacity is that of their cooling (``Rated Heating Capacity Sizing Ratio``)."""
    days: List[Tuple[float, float]] = []
    place, sized, autosized, heating, modes = None, False, False, False, set()
    try:
        for fields in _objects_of(model):
            kind = fields[0].upper()
            if kind == 'SIZINGPERIOD:DESIGNDAY':
                # Its maximum dry-bulb temperature, and its daily range
                days.append((float(fields[5]), float(fields[5]) - float(fields[6] or 0)))
            elif kind.startswith('SIZINGPERIOD:'):
                return None
            elif kind == 'SIMULATIONCONTROL':
                sized = fields[1].upper() == 'YES'
            elif kind == 'SITE:LOCATION':
                place = _place(fields[2:4])
            elif kind == 'ENERGYMANAGEMENTSYSTEM:PROGRAM':
                # (that of an IDF object can be a parameter of its study)
                modes.update(float(line.group(1)) for line in map(_HVAC_MODE.match, fields[2:])
                             if line and not hasattr(model, 'idfobjects'))
            elif not heating and not kind.startswith(_NOT_HVAC):
                values = {field.upper() for field in fields[1:]}
                if 'AUTOSIZE' in values and ('IDEALLOADS' not in kind or any(v.startswith('LIMIT') for v in values)):
                    autosized = True
                    heating = 'VARIABLEREFRIGERANTFLOW' not in kind and any(word in kind for word in _HEATING)
    except (OSError, IndexError, ValueError):
        # EnergyPlus says what the model has wrong
        return None
    if not (days and sized and autosized) or modes == {1}:
        return None
    return _Extremes(max(hot for hot, _ in days), min(cold for _, cold in days) if heating else -math.inf, place)


def _objects_of(model: Any) -> Iterable[Sequence[str]]:
    """The objects of a model (:func:`warn_mild_design_days`), each as the list of its fields, its type first; none if
    it is an IDF object without design days."""
    from accim.data.postprocessing.zone_geometry import _idf_objects, _objects_of_idf

    if isinstance(model, (str, os.PathLike)):
        return _objects_of_idf(model)
    objects = getattr(model, 'idfobjects', None)
    if objects is None:
        # (the IDF objects have a read() too, which forgets their changes and reads their file again)
        return _idf_objects(model.read()) if hasattr(model, 'read') else ()
    if not objects.get('SIZINGPERIOD:DESIGNDAY'):
        return ()
    return ([str(field) for field in item.obj] for items in objects.values() for item in items)


def _weather_of(path: str) -> Optional[_Extremes]:
    """The extremes of a weather file, or None if it cannot be read, as EnergyPlus will say."""
    try:
        state = os.stat(path)
        return _read_weather(path, state.st_mtime_ns, state.st_size)
    except (OSError, ValueError):
        return None


@functools.lru_cache(maxsize=None)
def _read_weather(path: str, modified: int, size: int) -> _Extremes:
    """The extremes of a weather file: the temperature that 0.4 % of its hours exceed and the one that 0.4 % of them do
    not reach. They are those of its hours and not those of its header (``DESIGN CONDITIONS``), which many files do not
    have, and which is that of the typical year in the files of a real year."""
    from accim.sim.preview import read_epw_dry_bulb

    temperatures = read_epw_dry_bulb(path)['dry_bulb'].to_numpy(dtype=float)
    temperatures = sorted(temperatures[temperatures < _MISSING])
    if not temperatures:
        raise ValueError(f'{path} has no dry-bulb temperatures.')
    out = round(_PART_OF_THE_HOURS * len(temperatures))
    with open(path, encoding='latin-1') as epw:
        place = _place(epw.readline().split(',')[6:8])
    return _Extremes(float(temperatures[-1 - out]), float(temperatures[out]), place)


def _place(fields: Sequence[str]) -> Optional[Tuple[float, float]]:
    """The latitude and the longitude of two fields, or None if they are not two numbers."""
    try:
        latitude, longitude = map(float, fields)
    except ValueError:
        return None
    return latitude, longitude


def _distance(one: Optional[Tuple[float, float]], other: Optional[Tuple[float, float]]) -> float:
    """The distance between two places on the Earth (km); infinite if one of them is not known."""
    if one is None or other is None:
        return math.inf
    latitude, longitude, latitude_2, longitude_2 = map(math.radians, (*one, *other))
    chord = (math.sin((latitude_2 - latitude) / 2) ** 2
             + math.cos(latitude) * math.cos(latitude_2) * math.sin((longitude_2 - longitude) / 2) ** 2)
    return 2 * 6371 * math.asin(min(1.0, math.sqrt(chord)))
