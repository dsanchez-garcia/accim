# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The number of occupants of the zones in the CSV files of the models of earlier versions.

The ACCIS reports the occupants of each zone, the EMS output ``People Occupant Count_<zone>``. The models generated with
accim 1.1.0 or earlier (and with the development versions of accim 1.2.0 before 2026-12-29) declare it as ``Summed``:
EnergyPlus gives the sum of the timesteps of each hour, day, month or run period, instead of their mean. With 6
timesteps an hour, a zone with 4.018 occupants has 24.110 in its hourly rows. The rows of the timesteps are right.

Nothing in the CSV file says it, but the IDF of its simulation does: :func:`correct_occupant_counts` reads the IDF
beside the CSV file and divides the sums by the timesteps of each row.
:class:`accim.data.postprocessing.main.Table` calls it for each CSV file.
"""

import dataclasses
import os
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple, Union

import pandas as pd

from accim.data.postprocessing.simulation_csv import HOURS, SimulationRows
from accim.data.postprocessing.zone_geometry import _modified_after, _objects_of_idf, file_beside

__all__ = [
    'OCCUPANT_COUNT',
    'OccupantCheck',
    'correct_occupant_counts',
    'occupants_warning',
    'read_timesteps_per_hour',
]

#: The EMS output of the number of occupants of each zone (``People Occupant Count_<zone>``).
OCCUPANT_COUNT = 'People Occupant Count'
# 'EMS:People Occupant Count_Block1_Zone1 [](Hourly)': the name of the output
_COLUMN = re.compile(rf'^\s*EMS:({OCCUPANT_COUNT}_.+?)\s*\[[^\]]*\]\s*\(.*\)\s*$', re.IGNORECASE)

PathLike = Union[str, os.PathLike]


@dataclass(frozen=True)
class OccupantCheck:
    """What was found about the numbers of occupants of the CSV file of a simulation.

    :ivar csv: The CSV file.
    :ivar timesteps_per_hour: If they were the sums of the timesteps of each row, the timesteps of each hour of the
        simulation, by which (and by the hours of each row) they were divided; 0 if nothing was divided.
    :ivar not_checked: Why it is not known what they are, or why the sums could not be divided; '' if there is nothing
        to tell. They are left as they are.
    """
    csv: str
    timesteps_per_hour: int = 0
    not_checked: str = ''

    @property
    def summed(self) -> bool:
        """Whether the CSV file has the sums of the timesteps, which were divided."""
        return self.timesteps_per_hour > 0


def read_timesteps_per_hour(eio_path: PathLike) -> Optional[int]:
    """The timesteps of each hour of a simulation, from its eio file (``Timesteps per Hour,  6, 10``); None if the file
    does not have them. They are those that EnergyPlus used, which may not be those of the IDF."""
    with open(eio_path, 'r', encoding='latin-1') as eio:
        for line in eio:
            fields = [field.strip() for field in line.split(',')]
            if fields[0].lower() == 'timesteps per hour' and len(fields) > 1 and fields[1].isdigit():
                return int(fields[1]) or None
    return None


def _timesteps_of_objects(objects: Iterable[List[str]]) -> Optional[int]:
    """The timesteps of each hour of the simulation of an IDF, from its object ``Timestep``.

    None if EnergyPlus may use others: it uses 4 without the object, the nearest divisor of 60, 20 or more with the
    finite differences of the constructions, and 1 with the override modes of ``PerformancePrecisionTradeoffs``."""
    number = 0
    for fields in objects:
        kind = fields[0].upper()
        if kind == 'TIMESTEP' and len(fields) > 1 and fields[1].isdigit():
            number = int(fields[1])
        elif kind.startswith(('HEATBALANCEALGORITHM', 'SURFACEPROPERTY:HEATTRANSFERALGORITHM')):
            if any('FINITE' in field.upper() for field in fields):
                return None
        elif kind == 'PERFORMANCEPRECISIONTRADEOFFS' and len(fields) > 3 and fields[3].upper() not in ('', 'NORMAL'):
            return None
    return number if number and 60 % number == 0 else None


def correct_occupant_counts(simulation: SimulationRows, csv_path: PathLike) -> Tuple[SimulationRows, OccupantCheck]:
    """Give the rows of a simulation the number of occupants of each zone (``People Occupant Count_<zone>``) if its CSV
    file has the sums of the timesteps of each row.

    The IDF of the simulation says it: the outputs that it declares as ``Summed`` are divided by the timesteps of each
    row, its hours times the timesteps of each hour of the eio file of the simulation, or else of the IDF. The IDF is
    that beside the CSV file, named like it or like the part of its name before its last '['
    (:func:`accim.data.postprocessing.zone_geometry.file_beside`), unless it was modified after the CSV file was
    written: it may not be the model that was simulated.

    :param simulation: The rows of :func:`accim.data.postprocessing.simulation_csv.read_simulation_csv`.
    :param csv_path: The CSV file.
    :return: The rows, with those columns divided if they were sums, and what was found. The rows of the timesteps, and
        those without these outputs, have nothing to check.
    """
    csv = os.fspath(csv_path)
    names = {column: match.group(1).upper() for column in simulation.rows.columns
             for match in [_COLUMN.match(str(column))] if match}
    if not names or simulation.frequency == 'timestep':
        return simulation, OccupantCheck(csv)

    idf = file_beside(csv, '.idf')
    if idf is None:
        return simulation, OccupantCheck(csv, not_checked='there is no IDF beside it')
    if _modified_after(idf, csv):
        return simulation, OccupantCheck(csv, not_checked='the IDF beside it was modified after it was written, so it '
                                                          'may not be the model simulated')
    objects = list(_objects_of_idf(idf))
    declared = {fields[1].upper(): fields[3].upper() for fields in objects
                if fields[0].upper() == 'ENERGYMANAGEMENTSYSTEM:OUTPUTVARIABLE' and len(fields) > 3}
    if any(name not in declared for name in names.values()):
        return simulation, OccupantCheck(csv, not_checked='the IDF beside it does not declare these outputs')
    summed = [column for column, name in names.items() if declared[name] == 'SUMMED']
    if not summed:
        return simulation, OccupantCheck(csv)

    eio = file_beside(csv, '.eio')
    timesteps = (read_timesteps_per_hour(eio) if eio else None) or _timesteps_of_objects(objects)
    hours = simulation.rows[HOURS]
    if timesteps is None or hours.isna().any():
        what = 'the timesteps of each hour' if timesteps is None else 'the days of its run period'
        return simulation, OccupantCheck(csv, not_checked=(
            f'they are the sums of the timesteps, but {what} are not known without the eio file of the simulation '
            f'beside it'))
    rows = simulation.rows.copy()
    for column in summed:
        rows[column] = pd.to_numeric(rows[column], errors='coerce') / (hours * timesteps)
    return dataclasses.replace(simulation, rows=rows), OccupantCheck(csv, timesteps)


def _file_names(checks: List[OccupantCheck]) -> str:
    names = ', '.join(repr(os.path.basename(check.csv)) for check in checks[:3])
    return names + (f' and {len(checks) - 3} more' if len(checks) > 3 else '')


def occupants_warning(checks: Iterable[OccupantCheck]) -> Optional[str]:
    """The message about the numbers of occupants of the CSV files of a table, or None if there is nothing to tell.

    :param checks: The checks of :func:`correct_occupant_counts`.
    :return: The text for a warning: the files whose sums were divided, and those that could not be checked or divided,
        which are left as they are.
    """
    checks = list(checks)
    summed = [check for check in checks if check.summed]
    reasons: Dict[str, List[OccupantCheck]] = {}
    for check in checks:
        if check.not_checked:
            reasons.setdefault(check.not_checked, []).append(check)
    parts = []
    if summed:
        parts.append(
            f'The numbers of occupants ({OCCUPANT_COUNT}_<zone>) of the CSV files of {len(summed)} simulation(s) are '
            f'the sums of the timesteps of each row, because their models were generated with accim 1.1.0 or earlier '
            f'(found in their IDF files): {_file_names(summed)}. They are divided here by the timesteps of each row, '
            f'which gives the number of occupants. Generate the models again with this version of accim to get it in '
            f'the CSV files.')
    if reasons:
        files = '; '.join(f'{_file_names(group)} ({reason})' for reason, group in reasons.items())
        parts.append(
            f'The numbers of occupants ({OCCUPANT_COUNT}_<zone>) of the CSV files of {sum(map(len, reasons.values()))} '
            f'simulation(s) could not be checked, and are left as they are: {files}. Those of the models generated '
            f'with accim 1.1.0 or earlier are the sums of the timesteps of each hour, day, month or run period. Put '
            f'the IDF and the eio file of each simulation beside its CSV file to have them divided by those timesteps.')
    return ' '.join(parts) or None
