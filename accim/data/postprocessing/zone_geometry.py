# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The floor area and the air volume of the zones of a simulation.

EnergyPlus writes them in the table ``Zone Information`` of its ``eio`` file, which :func:`read_zone_information`
reads. The ACCIS reports them too, as the EMS outputs ``Zone Floor Area_<zone>`` and ``Zone Air Volume_<zone>`` of
the CSV file of the simulation, which :class:`accim.data.postprocessing.main.Table` divides the energy by.

The models generated with accim 0.5.0 to 1.1.0 report half the area and half the volume: their EMS programs
``SetGeoVar<zone>`` divide the internal variables of EnergyPlus by 2. :func:`check_geometry_outputs` finds whether
the CSV file of a simulation holds those halves from the files beside it: the ``eio`` file of the simulation, which
has the areas and volumes of EnergyPlus, or else its IDF, which has the text of those programs. And
:func:`correct_concatenated_geometry` finds it for each simulation of a concatenated CSV file, which has the halves if
accim 1.1.0 or earlier wrote it.
"""

import math
import os
import re
from dataclasses import dataclass, replace
from typing import Callable, Dict, Iterable, List, Mapping, NamedTuple, Optional, Set, Tuple, Union

import pandas as pd

from accim.data.postprocessing import simulation_csv

__all__ = [
    'FLOOR_AREA',
    'AIR_VOLUME',
    'GeometryCheck',
    'IdfGeometry',
    'accis_geometry_of_idf',
    'add_missing_geometry',
    'check_geometry_outputs',
    'correct_concatenated_geometry',
    'correct_geometry_outputs',
    'file_beside',
    'geometry_columns',
    'geometry_warning',
    'read_zone_information',
]

#: The EMS output of the floor area of each zone (``Zone Floor Area_<zone>``), in m2.
FLOOR_AREA = 'Zone Floor Area'
#: The EMS output of the air volume of each zone (``Zone Air Volume_<zone>``), in m3.
AIR_VOLUME = 'Zone Air Volume'
#: The column of the table ``Zone Information`` of the eio file with each of them.
_EIO_COLUMNS = {FLOOR_AREA: 'Floor Area {m2}', AIR_VOLUME: 'Volume {m3}'}
# 'EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly)': the output and the suffix of the EMS objects of the zone
_COLUMN = re.compile(r'^\s*EMS:(Zone Floor Area|Zone Air Volume)_(.+?)\s*\[[^\]]*\]\s*\(.*\)\s*$', re.IGNORECASE)
_OUTPUTS = {FLOOR_AREA.upper(): FLOOR_AREA, AIR_VOLUME.upper(): AIR_VOLUME}
# 'set ZoneFloorArea_<zone> = ZFA_<zone>/2', a line of the programs SetGeoVar<zone> of accim 0.5.0 to 1.1.0
_HALVED_LINE = re.compile(r'^set\s+Zone(?:FloorArea|AirVolume)_\w+\s*=\s*Z(?:FA|AV)_\w+\s*/\s*2(?:\.0*)?$',
                          re.IGNORECASE)
_GEOMETRY_LINE = re.compile(r'^set\s+Zone(?:FloorArea|AirVolume)_\w+\s*=', re.IGNORECASE)

PathLike = Union[str, os.PathLike]


@dataclass(frozen=True)
class GeometryCheck:
    """What was found about the floor areas and air volumes of the CSV file of a simulation.

    :ivar csv: The CSV file.
    :ivar factor: The number to multiply its EMS outputs of the floor area and the air volume by: 2.0 if they
        are half those of EnergyPlus, and 1.0 otherwise.
    :ivar evidence: Where that comes from: 'eio' (the eio file of the simulation), 'idf' (the programs of its
        IDF), 'model' (the floor areas of the zones of the model, for the simulations of a concatenated CSV file),
        'argument' (the caller said so) or 'none' (no file beside the CSV file says it, so nothing was
        checked: see ``not_checked``; or the CSV file has none of these outputs).
    :ivar differences: The outputs that are neither those of the eio file nor half of them, as
        ``{column: (value of the CSV file, value of the eio file)}``; they are left as they are.
    :ivar from_eio: The outputs that the CSV file does not have and that were taken from the eio file
        (:func:`add_missing_geometry`), by the names that the ACCIS would give them; the others are those of the CSV
        file. If the CSV file has none, ``evidence`` is 'eio' too.
    :ivar not_checked: Why the outputs of the CSV file could not be checked, or '' if they were or if it has none.
    """
    csv: str
    factor: float
    evidence: str
    differences: Tuple[Tuple[str, float, float], ...] = ()
    from_eio: Tuple[str, ...] = ()
    not_checked: str = ''

    @property
    def halved(self) -> bool:
        """Whether the CSV file holds half the floor areas and air volumes."""
        return self.factor != 1.0


def read_zone_information(eio_path: PathLike) -> pd.DataFrame:
    """The table ``Zone Information`` of an eio file of EnergyPlus: a row for each zone, with the columns of the
    table (``Floor Area {m2}``, ``Volume {m3}``, ``Zone Multiplier``, ``Ceiling Height {m}``...), as numbers
    where they are numbers.

    EnergyPlus writes the areas and the volumes with two decimals. The floor area of a zone is the one of its
    ``Zone`` object if it has one, and otherwise the sum of its floors; neither it nor the volume includes the
    multipliers of the zone.

    :param eio_path: The eio file (``eplusout.eio``, or ``<IDF>[<EPW>.eio`` for the simulations of
        :func:`accim.run.run_ep`).
    :return: A DataFrame whose index is the name of each zone in capitals, as EnergyPlus writes it; empty if the
        file has no such table (a simulation that stopped before writing it).
    """
    header: Optional[List[str]] = None
    rows: List[List[str]] = []
    with open(eio_path, 'r', encoding='latin-1') as eio:
        for line in eio:
            if line.startswith('! <Zone Information>'):
                header = [field.strip() for field in line.split(',')[1:]]
            elif line.startswith(' Zone Information,') or line.startswith('Zone Information,'):
                rows.append([field.strip() for field in line.rstrip('\n').split(',')[1:]])
    if header is None or not rows:
        return pd.DataFrame()
    width = len(header)
    table = pd.DataFrame([row[:width] + [''] * (width - len(row)) for row in rows], columns=header)
    table.index = pd.Index(table.pop(header[0]).str.upper(), name=header[0])
    for column in table.columns:
        numbers = pd.to_numeric(table[column], errors='coerce')
        if numbers.notna().all():
            table[column] = numbers
    return table


def _idf_objects(text: str) -> Iterable[List[str]]:
    """The objects of the text of an IDF, each as the list of its fields (the first is its type), without the
    comments."""
    lines = (line.split('!', 1)[0] for line in text.splitlines())
    for item in ' '.join(lines).split(';'):
        fields = [field.strip() for field in item.split(',')]
        if fields and fields[0]:
            yield fields


def _objects_of_idf(idf_path: PathLike) -> Iterable[List[str]]:
    """The objects of an IDF (:func:`_idf_objects`), read as text in UTF-8, or in Latin-1 if it is not (eppy is not
    needed)."""
    with open(idf_path, 'rb') as idf:
        data = idf.read()
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        text = data.decode('latin-1')
    return _idf_objects(text)


class IdfGeometry(NamedTuple):
    """What an IDF says about the EMS outputs of the floor area and the air volume of its zones.

    :ivar halved: Whether its programs ``SetGeoVar<zone>`` divide the area and the volume by 2 (the models of accim
        0.3.0 to 1.1.0), or None if it has no such programs.
    :ivar zones: ``{suffix: zone}``, the name of the zone of each suffix of the EMS objects of the ACCIS, both in
        capitals (from its internal variables ``ZFA_<suffix>``).
    :ivar data_type: The type of data of those outputs, in capitals: 'AVERAGED' (accim 0.5.0 and later), 'SUMMED'
        (the earlier ones, whose values are the sums of the timesteps of each period), or None if it does not
        declare them.
    """
    halved: Optional[bool]
    zones: Dict[str, str]
    data_type: Optional[str]


def accis_geometry_of_idf(idf_path: PathLike) -> IdfGeometry:
    """What an IDF says about the EMS outputs of the floor area and the air volume of its zones, from its text
    (eppy is not needed).

    :param idf_path: The IDF.
    :return: The :class:`IdfGeometry`.
    """
    halved: Optional[bool] = None
    zones: Dict[str, str] = {}
    data_types = set()
    for fields in _objects_of_idf(idf_path):
        kind = fields[0].upper()
        if kind == 'ENERGYMANAGEMENTSYSTEM:PROGRAM':
            lines = [line for line in fields[2:] if _GEOMETRY_LINE.match(line)]
            if lines:
                halved = bool(halved) or any(_HALVED_LINE.match(line) for line in lines)
        elif kind == 'ENERGYMANAGEMENTSYSTEM:INTERNALVARIABLE' and len(fields) >= 4:
            name, zone, data_type = fields[1].upper(), fields[2].upper(), fields[3].upper()
            if data_type == FLOOR_AREA.upper() and name.startswith('ZFA_'):
                zones[name[len('ZFA_'):]] = zone
        elif kind == 'ENERGYMANAGEMENTSYSTEM:OUTPUTVARIABLE' and len(fields) >= 4:
            if fields[1].upper().startswith((FLOOR_AREA.upper() + '_', AIR_VOLUME.upper() + '_')):
                data_types.add(fields[3].upper())
    # One output that is not averaged is enough not to know the others
    data_type = next((name for name in sorted(data_types) if name != 'AVERAGED'), 'AVERAGED') if data_types else None
    return IdfGeometry(halved, zones, data_type)


def geometry_columns(columns: Iterable[str]) -> Dict[str, Tuple[str, str]]:
    """The columns of a CSV file of EnergyPlus that are the EMS outputs of the floor area and the air volume of
    the zones.

    :param columns: The names of the columns ('EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly)').
    :return: ``{column: (output, suffix)}``: :data:`FLOOR_AREA` or :data:`AIR_VOLUME`, and the suffix of the EMS
        objects of the zone in capitals ('BLOCK1_ZONE1').
    """
    found = {}
    for column in columns:
        match = _COLUMN.match(str(column))
        if match:
            found[column] = (_OUTPUTS[match.group(1).upper()], match.group(2).strip().upper())
    return found


def file_beside(csv_path: PathLike, extension: str) -> Optional[str]:
    """The file with another extension of the simulation of a CSV file, in its folder: that with its name
    ('<IDF>[<EPW>.eio'), or, for the IDF, also that with the name before its last '[' ('<IDF>.idf')."""
    folder, name = os.path.split(os.fspath(csv_path))
    stem = name[:-len('.csv')] if name.lower().endswith('.csv') else name
    stems = [stem]
    if extension == '.idf' and '[' in stem:
        stems.append(stem.rsplit('[', 1)[0])
    for candidate in stems:
        path = os.path.join(folder, candidate + extension)
        if os.path.isfile(path):
            return path
    return None


def _sanitized(name: str) -> str:
    # As accim.sim.targets.sanitize_ems_name, which names the EMS objects of the zones
    return re.sub(r'[^a-zA-Z0-9_]', '_', name).upper()


def _modified_after(path: PathLike, other: PathLike) -> bool:
    """Whether a file was modified after another one; False if one of them does not exist."""
    try:
        return os.path.getmtime(path) > os.path.getmtime(other)
    except OSError:
        return False


def _number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def check_geometry_outputs(csv_path: PathLike, values: Mapping[str, float],
                           halved: Optional[bool] = None) -> GeometryCheck:
    """Find whether the EMS outputs of the floor area and the air volume of the CSV file of a simulation are those
    of EnergyPlus or half of them (the models of accim 0.5.0 to 1.1.0).

    The eio file of the simulation, beside the CSV file and with its name, is looked at first: an output is right
    if it is the value of the eio file, and halved if it is half of it (within the two decimals of the eio file).
    The zone of each output is that of its suffix in the IDF, or else the zone whose name gives that suffix. Without
    an eio file, or if none of the outputs is of a zone of it, the IDF of the simulation decides: beside the CSV
    file, named like it or like the part of its name before its last '[' (:func:`accim.run.run_ep` names the
    output files '<IDF>[<EPW>').

    The IDF is no evidence if it was modified after the CSV file was written (it is not the model that was
    simulated, or it may not be), nor if its outputs are not averaged: those of the models of accim 0.3.0 to 0.4.1
    add up the timesteps, so that the hourly outputs of a simulation with 2 timesteps per hour are the whole area
    although the programs divide it by 2. Then nothing is corrected, and ``not_checked`` says why.

    :param csv_path: The CSV file of the simulation.
    :param values: ``{column: value}``, a value of each of its columns of :func:`geometry_columns`.
    :param halved: True or False to say whether the outputs are halved without looking at the files; None to find
        out.
    :return: The :class:`GeometryCheck` of the file.
    """
    csv = os.fspath(csv_path)
    if halved is not None:
        return GeometryCheck(csv, 2.0 if halved else 1.0, 'argument')
    columns = geometry_columns(values)
    if not columns:
        return GeometryCheck(csv, 1.0, 'none')

    idf = file_beside(csv, '.idf')
    model = accis_geometry_of_idf(idf) if idf else IdfGeometry(None, {}, None)
    zone_of_suffix = model.zones
    eio = file_beside(csv, '.eio')
    if eio:
        information = read_zone_information(eio)
        by_suffix = {_sanitized(zone): zone for zone in information.index}
        same, halves, others = 0, [], []
        for column, (output, suffix) in columns.items():
            zone = zone_of_suffix.get(suffix, by_suffix.get(suffix))
            value = _number(values[column])
            if zone not in information.index or _EIO_COLUMNS[output] not in information.columns \
                    or not math.isfinite(value):
                continue
            true = _number(information.loc[zone, _EIO_COLUMNS[output]])
            if not math.isfinite(true):
                continue
            tolerance = 0.006 + 1e-4 * abs(true)
            if abs(true - value) <= tolerance:
                same += 1
            elif abs(true - 2 * value) <= tolerance:
                halves.append((str(column).strip(), value, true))
            else:
                others.append((str(column).strip(), value, true))
        if halves and not same and not others:
            return GeometryCheck(csv, 2.0, 'eio')
        if same and not halves and not others:
            return GeometryCheck(csv, 1.0, 'eio')
        if same or halves or others:
            # Some halved and some not, or other values: the eio file may be that of another simulation
            return GeometryCheck(csv, 1.0, 'eio', tuple(others + halves))
    missing = 'the eio file beside it has none of its zones' if eio else 'there is no eio file beside it'
    if idf is None:
        reason = 'nor an IDF'
    elif _modified_after(idf, csv):
        # The model was made again, or changed, after the simulation
        reason = 'and the IDF beside it was modified after it was written, so it may not be the model simulated'
    elif model.halved is None or model.data_type is None:
        reason = 'and the IDF beside it does not have the EMS programs and outputs of the floor areas'
    elif model.data_type != 'AVERAGED':
        # accim 0.3.0 to 0.4.1: the sum of the timesteps of each hour of a half, the whole with 2 timesteps per hour
        reason = ('and the outputs of the IDF beside it add up the timesteps, so their values depend on the timesteps '
                  'per hour')
    else:
        return GeometryCheck(csv, 2.0 if model.halved else 1.0, 'idf')
    return GeometryCheck(csv, 1.0, 'none', not_checked=f'{missing}, {reason}')


def correct_geometry_outputs(df: pd.DataFrame, csv_path: PathLike,
                             halved: Optional[bool] = None) -> Tuple[pd.DataFrame, GeometryCheck]:
    """Check the EMS outputs of the floor area and the air volume of the table of a CSV file
    (:func:`check_geometry_outputs`, with the first value of each one), and multiply them by 2 if they are halved.

    :param df: The table read from the CSV file, with its columns as they are in the file.
    :param csv_path: The CSV file, whose eio file and IDF are looked for beside it.
    :param halved: True or False to say whether the outputs are halved; None to find out.
    :return: The table, with those columns corrected if they were halved, and the :class:`GeometryCheck`.
    """
    columns = geometry_columns(df.columns)
    values = {}
    for column in columns:
        numbers = pd.to_numeric(df[column], errors='coerce').dropna()
        if len(numbers):
            values[column] = float(numbers.iloc[0])
    check = check_geometry_outputs(csv_path, values, halved)
    if check.factor != 1.0 and columns:
        df = df.copy()
        for column in columns:
            df[column] = pd.to_numeric(df[column], errors='coerce') * check.factor
    return df, check


def _factor_of_areas(values: Mapping[str, float], areas: Mapping[str, float]) -> Optional[float]:
    """The number to multiply some EMS outputs of the floor area by to have the areas of the zones: 1.0 if they are
    them and 2.0 if they are half of them (within 1 %), or None if they are neither, or if there is none to compare.

    :param values: ``{column: value}``.
    :param areas: ``{suffix of the EMS objects in capitals: floor area of the zone}``.
    """
    ratios = [_number(values[column]) / areas[suffix] for column, (output, suffix) in geometry_columns(values).items()
              if output == FLOOR_AREA and areas.get(suffix, 0.0) > 0]
    return next((factor for factor in (1.0, 2.0)
                 if ratios and all(abs(ratio * factor - 1.0) <= 0.01 for ratio in ratios)), None)


def _model_name(path: PathLike) -> str:
    """The name of the model of a simulation or of an IDF, in capitals: that of its file up to the first '[', after
    which accim writes the arguments of the ACCIS and the EPW ('MODEL' for 'Model[CS_INT EN16798[...[Seville.csv' and
    'Model.idf')."""
    return os.path.splitext(os.path.basename(os.fspath(path)))[0].split('[')[0].strip().upper()


def correct_concatenated_geometry(df: pd.DataFrame, csv_path: PathLike,
                                  areas_of_model: Callable[[], Mapping[str, float]],
                                  halved: Optional[bool] = None, idf_path: Optional[PathLike] = None,
                                  ) -> Tuple[pd.DataFrame, List[GeometryCheck]]:
    """Check the EMS outputs of the floor area and the air volume of each simulation of a concatenated CSV file (the
    file of the arguments ``concatenated_csv_name`` and ``source_concatenated_csv_filepath`` of
    :class:`accim.data.postprocessing.main.Table`), and multiply by 2 those of the simulations that have them halved.

    accim 1.1.0 and earlier wrote in it the outputs as the CSV files of the simulations had them, and this version
    writes them corrected (:func:`correct_geometry_outputs`), so the IDFs beside the file do not say which it has: the
    values do. Those of each simulation (the column ``Source``) are compared with its eio file, if it is beside the
    concatenated file, or else with the floor areas of the zones of the model. Another building may have the same names
    of zones, and one twice or half as large: what the model says of the simulations with another name of model counts
    only if it is the same as what was found for some of the others, since one version wrote the whole file.

    :param df: The table read from the file, with its columns as they are in it.
    :param csv_path: The concatenated CSV file.
    :param areas_of_model: The function that gives ``{suffix of the EMS objects in capitals: floor area}`` for the
        occupied zones of the model; it is called only if some simulation has no eio file.
    :param halved: True or False to say whether the outputs of all the simulations are halved; None to find out.
    :param idf_path: The IDF of that model, whose name says which simulations are of it; None if all of them are.
    :return: The table, with the outputs of those simulations corrected, and the :class:`GeometryCheck` of each one
        (``csv`` is its CSV file), or one for the whole file with ``halved`` or if it has none of these outputs. In a
        file of this version, the simulations that cannot be checked have no ``not_checked``: they were checked, or told
        by a warning, when it was written.
    """
    csv = os.fspath(csv_path)
    columns = list(geometry_columns(df.columns))
    if halved is not None or not columns or 'Source' not in df.columns:
        df, check = correct_geometry_outputs(df, csv, halved)
        return df, [check]

    names = [str(column).strip() for column in df.columns]
    # This version writes the column Source after that of the number of rows (accim 1.1.0 wrote it before the others)
    of_this_version = 'count' in names and names.index('Source') == names.index('count') + 1
    numbers = df[columns].apply(pd.to_numeric, errors='coerce')
    sources = df['Source'].astype(str)
    areas: Optional[Mapping[str, float]] = None
    checks: Dict[str, GeometryCheck] = {}
    of_other_models = []
    for source, row in numbers.groupby(sources, sort=False).first().iterrows():
        values = row.dropna().to_dict()
        file = os.path.join(os.path.dirname(csv), source)
        check = check_geometry_outputs(file, values) if file_beside(file, '.eio') else None
        if check is None or check.evidence != 'eio':
            areas = areas_of_model() if areas is None else areas
            factor = _factor_of_areas(values, areas)
            check = GeometryCheck(file, 1.0, 'none', not_checked=(
                '' if of_this_version or not values else
                'there is no eio file with its zones beside it, and its floor areas are neither those of the zones of '
                'the model of idf_path nor half of them')) if factor is None else GeometryCheck(file, factor, 'model')
            if factor is not None and idf_path is not None and _model_name(source) != _model_name(idf_path):
                of_other_models.append(source)
        checks[source] = check
    known = {check.factor for source, check in checks.items()
             if check.evidence != 'none' and source not in of_other_models}
    for source in of_other_models:
        if known and checks[source].factor not in known:
            # Another building, twice or half as large as that of the model
            checks[source] = GeometryCheck(checks[source].csv, 1.0, 'none', not_checked=(
                '' if of_this_version else
                'there is no eio file with its zones beside it, and the model of idf_path is of another building'))
    if any(check.halved for check in checks.values()):
        df = df.copy()
        factors = sources.map({source: check.factor for source, check in checks.items()})
        for column in columns:
            df[column] = numbers[column] * factors
    return df, list(checks.values())


def _zones_with_outputs(columns: Iterable[str], suffixes: Mapping[str, str], all_zones: Iterable[str]) -> Set[str]:
    """The suffixes of the zones that have some output among the columns of a CSV file: the EMS outputs end with the
    suffix, and the others contain the name of the zone (the longest one, so that the outputs of Block1:Zone10 are
    not taken for those of Block1:Zone1).

    :param suffixes: ``{suffix of the EMS objects: name of the zone}``, in capitals.
    :param all_zones: The names of all the zones of the simulation, in capitals.
    """
    names = sorted(all_zones, key=len, reverse=True)
    by_length = sorted(suffixes, key=len, reverse=True)
    found, zones = set(), set()
    for column in columns:
        head = simulation_csv.split_units(column)[0].strip().upper()
        zones.add(next((name for name in names if name in head), None))
        if head.startswith('EMS:'):
            found.add(next((suffix for suffix in by_length if head.endswith('_' + suffix)), None))
    found.discard(None)
    return found | {suffix for suffix, zone in suffixes.items() if zone in zones}


def add_missing_geometry(df: pd.DataFrame, check: GeometryCheck, frequency_token: str,
                         zones_of_model: Callable[[], Mapping[str, str]],
                         wanted: Optional[Callable[[List[str]], Iterable[str]]] = None,
                         ) -> Tuple[pd.DataFrame, GeometryCheck]:
    """Give the rows of a simulation the floor area and the air volume of its occupied zones that its CSV file does
    not have, from its eio file.

    The simulations of the setpoints based on the PMV, and those of the models of AddAccis with
    ``output_type='simplified'``, do not report the EMS outputs ``Zone Floor Area_<zone>`` and
    ``Zone Air Volume_<zone>``. The columns added have the names of those outputs, so that they are used as if
    the simulation had reported them. The occupied zones, and the suffixes of their EMS objects, are those of the
    IDF beside the CSV file if it has the internal variables of the ACCIS, and otherwise those of the model; only
    the zones that have some output in ``df`` get the columns. An output that the CSV file has for some zone is left as
    the simulation reported it.

    :param df: The rows, with their columns named as in the CSV file; all of them of one frequency.
    :param check: The check of the CSV file (:func:`check_geometry_outputs`), whose eio file is looked for beside it.
    :param frequency_token: The frequency of the rows as EnergyPlus writes it ('Hourly').
    :param zones_of_model: The function that gives ``{suffix of the EMS objects: name of the zone}`` for the occupied
        zones of the model; it is called only if the IDF beside the CSV file does not say them.
    :param wanted: The function that chooses, from the names of the columns to add, those to add; None for all.
    :return: The table with the columns added, and the check with their names in ``from_eio``. Without an eio file, or
        without the zones, both are returned as they are.
    """
    reported = {output for output, _ in geometry_columns(df.columns).values()}
    missing = [output for output in _EIO_COLUMNS if output not in reported]
    eio = file_beside(check.csv, '.eio')
    if not missing or eio is None:
        return df, check
    idf = file_beside(check.csv, '.idf')
    suffixes = (accis_geometry_of_idf(idf).zones if idf else {}) or zones_of_model()
    information = read_zone_information(eio)
    with_outputs = _zones_with_outputs(df.columns, {suffix.upper(): zone.strip().upper()
                                                    for suffix, zone in suffixes.items()}, information.index)
    new = {}
    for output in missing:
        units = 'm2' if output == FLOOR_AREA else 'm3'
        for suffix, zone in suffixes.items():
            zone = zone.strip().upper()
            if suffix.upper() not in with_outputs or zone not in information.index \
                    or _EIO_COLUMNS[output] not in information.columns:
                continue
            value = _number(information.loc[zone, _EIO_COLUMNS[output]])
            if math.isfinite(value) and value > 0:
                new[f'EMS:{output}_{suffix} [{units}]({frequency_token})'] = value
    if wanted is not None:
        chosen = set(wanted(list(new)))
        new = {column: value for column, value in new.items() if column in chosen}
    if not new:
        return df, check
    df = pd.concat([df, pd.DataFrame(new, index=df.index)], axis=1)
    evidence = check.evidence if reported or check.evidence == 'argument' else 'eio'
    return df, replace(check, evidence=evidence, from_eio=tuple(new))


def geometry_warning(checks: Iterable[GeometryCheck], concatenated: Optional[PathLike] = None) -> Optional[str]:
    """The message about the checks of the CSV files of a table, or None if there is nothing to tell.

    :param checks: The checks of :func:`check_geometry_outputs`, or those of the simulations of a concatenated CSV file
        (:func:`correct_concatenated_geometry`).
    :param concatenated: That concatenated CSV file; None for the CSV files of the simulations.
    :return: The text for a warning: the files whose floor areas and air volumes were found halved (and are
        multiplied by 2), those that differ from their eio files otherwise (and are left as they are), and those
        that could not be checked (left as they are too).
    """
    checks = list(checks)
    file = None if concatenated is None else repr(os.path.basename(os.fspath(concatenated)))
    halved = [check for check in checks if check.halved and check.evidence != 'argument']
    different = [check for check in checks if check.differences]
    parts = []
    if halved:
        names = ', '.join(repr(os.path.basename(check.csv)) for check in halved[:3])
        more = f' and {len(halved) - 3} more' if len(halved) > 3 else ''
        parts.append(
            f'The CSV files of {len(halved)} simulation(s) hold half the floor area and half the air volume of '
            f'their zones, because their models were generated with accim 0.5.0 to 1.1.0 (found in their eio or '
            f'IDF files): {names}{more}. They are multiplied by 2 here, so that the energy per floor area is '
            f'right. Generate the models again with this version of accim to get them right in the CSV files.'
            if file is None else
            f'The concatenated CSV file {file} has half the floor area and half the air volume of the zones of '
            f'{len(halved)} simulation(s), because accim 1.1.0 or earlier wrote it (found in the eio files of the '
            f'simulations, or in the floor areas of the zones of the model of idf_path): {names}{more}. They are '
            f'multiplied by 2 here, so that the energy per floor area is right. Write the file again from the CSV '
            f'files of the simulations with this version of accim (concatenated_csv_name) to get them right in it.')
    if different:
        names = ', '.join(repr(os.path.basename(check.csv)) for check in different[:3])
        more = f' and {len(different) - 3} more' if len(different) > 3 else ''
        parts.append(
            f'The floor areas or air volumes of the CSV files of {len(different)} simulation(s) are neither those '
            f'of the eio files beside them nor half of them, and are left as they are: {names}{more}. Check that '
            f'each eio file is that of the simulation of its CSV file.')
    reasons: Dict[str, List[str]] = {}
    for check in checks:
        if check.not_checked:
            reasons.setdefault(check.not_checked, []).append(os.path.basename(check.csv))
    if reasons:
        files = '; '.join(', '.join(map(repr, names[:3])) + (f' and {len(names) - 3} more' if len(names) > 3 else '')
                          + f' ({reason})' for reason, names in reasons.items())
        of = '' if file is None else f' in the concatenated CSV file {file}'
        written = '' if file is None else ' in the files that accim 1.1.0 or earlier wrote'
        beside = 'its CSV file' if file is None else 'the concatenated file, with the name of its CSV file'
        parts.append(
            f'The floor areas and air volumes of the CSV files of {sum(map(len, reasons.values()))} simulation(s){of} '
            f'could not be checked, and are left as they are: {files}. Those of the models generated with accim 0.5.0 '
            f'to 1.1.0 are half the real ones{written}, which makes the energy per floor area twice the real one. Put '
            f'the eio file of each simulation beside {beside}, or say which they are with halved_floor_areas=True '
            f'(they are multiplied by 2) or halved_floor_areas=False (they are right).')
    return ' '.join(parts) or None
