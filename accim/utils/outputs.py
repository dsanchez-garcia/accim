# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The outputs of the simulations: the outputs available in a model, and the ESO files and their CSV files."""

import os
import platform
import re
import shutil
import subprocess
import tempfile
import warnings
from collections import Counter
from contextlib import contextmanager
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from accim._besos_compat import patch_besos_read_eso, unread_eso_message
from accim._stack_level import find_stack_level
from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS
from accim.energyplus import find_energyplus
from accim.utils.editing import reduce_runtime
from accim.utils.people import get_idf_hierarchy_with_people

__all__ = [
    'identify_variable_key_pattern',
    'print_available_outputs_mod',
    'read_csv_outputs',
    'read_eso_using_readvarseso',
]


@contextmanager
def _outputs_without_schedule(building: Any) -> Iterator[None]:
    """The ``Output:Variable`` objects of a model without their schedule (their field Schedule Name) within the
    context, and with it again after it.

    EnergyPlus writes the name of the schedule of an output at the end of its line of the data dictionary of the ESO
    file, which besos does not read (``could not match``, or a frequency such as 'Hourly,ON'). A test simulation that
    only reads the names of the outputs runs without the schedules: the copy of the model that besos writes within
    the context has none, and the model has its own again after it.

    :param building: The model, an IDF of eppy (as besos reads it); another one (the dictionary of an epJSON file)
        is left as it is.
    """
    outputs = building.idfobjects['Output:Variable'] if hasattr(building, 'idfobjects') else []
    scheduled = [(output, output.Schedule_Name) for output in outputs if output.Schedule_Name]
    for output, _ in scheduled:
        output.Schedule_Name = ''
    try:
        yield
    finally:
        for output, schedule in scheduled:
            output.Schedule_Name = schedule


@contextmanager
def _paths_from_another_folder(building: Any) -> Iterator[None]:
    """A model with the paths of its files with which EnergyPlus finds them for the copy that besos simulates in another
    folder (:func:`accim.sim.schedule_files.absolute_schedule_files`) within the context, and with its own ones after
    it."""
    from accim.sim.schedule_files import FILE_FIELDS, _objects, absolute_schedule_files

    paths_of_plugins = 'PythonPlugin:SearchPaths'
    before = [(item, list(item.obj)) for object_type in (*FILE_FIELDS, paths_of_plugins)
              for item in _objects(building, object_type)]
    number = len(_objects(building, paths_of_plugins))
    try:
        absolute_schedule_files(building, run_folder=os.getcwd())
        yield
    finally:
        for item, fields in before:
            item.obj[:] = fields
        for item in _objects(building, paths_of_plugins)[number:]:
            building.removeidfobject(item)


class print_available_outputs_mod:
    def __init__(
            self,
            building,
            version=None,
            name=None,
            frequency=None,
            out_dir: str = 'available_outputs',
            keep_out_dir: bool = False,
            idf_writer: str = 'eppy_units_table',
    ):
        """
        A modified version of besos' print_available_outputs function.

        Since accim 1.2.0, the copy of the model of its test simulation has the ``Output:Variable`` objects without
        their schedule (their field Schedule Name), whose lines of the ESO file besos does not read: the outputs are
        listed with their frequency, and the model keeps its schedules. If besos cannot read the ESO file of the test
        simulation, a ``RuntimeError`` says why (until then, ``AttributeError: 'NoneType' object has no attribute
        'keys'``), and the files of the test simulation stay in ``out_dir``. That copy has the absolute paths of the
        files that the objects of the model read from relative ones, in the current folder or in that of the model
        (:func:`accim.sim.schedule_files.absolute_schedule_files`; before, EnergyPlus only found those of the current
        folder).

        :param building: The besos or eppy idf class instance.
        :param version: Deprecated.
        :param name:
        :param frequency:
        :param out_dir: The folder of the test simulation. It is removed afterwards if the call made it; of a folder
            that was there before, only what the test simulation wrote in it is removed (since accim 1.2.0; before,
            the whole folder).
        :param keep_out_dir: True to keep the files of the test simulation.
        :param idf_writer: How eppy writes the copy of the model that besos simulates (since accim 1.2.0):
            'eppy_units_table' (the default), with the units of the fields read from a table, which with eppy 0.6
            writes the same file in a fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy',
            eppy as it is.
        """
        # backwards compatibility
        if version:
            warnings.warn(
                "the version argument is deprecated for print_available_outputs,"
                " and will be removed in the future",
                FutureWarning,
                stacklevel=find_stack_level(),
            )
            from besos.eplus_funcs import get_idf_version
            assert version == get_idf_version(building), "Incorrect version"

        if name is not None:
            name = name.lower()
        if frequency is not None:
            frequency = frequency.lower()
        from besos.eplus_funcs import run_building

        from accim.sim.accis import units_from_table
        patch_besos_read_eso()
        # What the folder had before the test simulation, which is not removed afterwards
        existed = os.path.isdir(out_dir)
        before = set(os.listdir(out_dir)) if existed else set()
        # besos writes the model with eppy before simulating it: its copy, without the schedules of the outputs
        with units_from_table(idf_writer), _outputs_without_schedule(building), _paths_from_another_folder(building):
            results = run_building(building, stdout_mode="Verbose", out_dir=out_dir)
        if results is None:
            raise RuntimeError(f'The test simulation of the outputs of the model ended, but its outputs cannot be '
                               f'listed: {unread_eso_message()}')
        outputlist = []
        for key in results.keys():
            if name is not None:
                if name not in key[0].lower():
                    continue
                if frequency is not None and key[1].lower() != frequency:
                    continue
            elif frequency is not None:
                if key[1].lower() != frequency:
                    continue
            # print(list(key))
            outputlist.append(list(key))

        self.variablereaderlist = []
        self.meterreaderlist = []
        for i in range(len(outputlist)):
            if ',' in outputlist[i][0]:
                outputlist[i] = [
                    outputlist[i][0].split(',')[0],
                    outputlist[i][0].split(',')[1],
                    outputlist[i][1]
                ]
                self.variablereaderlist.append(outputlist[i])
            else:
                self.meterreaderlist.append(outputlist[i])

        # Cleanup by default to avoid leaving transient discovery folders: the folder, if the test simulation made
        # it, or else only what it wrote in it
        if not keep_out_dir:
            if not existed:
                shutil.rmtree(out_dir, ignore_errors=True)
            elif os.path.isdir(out_dir):
                for name in set(os.listdir(out_dir)) - before:
                    path = os.path.join(out_dir, name)
                    if os.path.isdir(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        try:
                            os.remove(path)
                        except OSError:
                            pass


#: The date and time of a row of the CSV files of ReadVarsESO, ' 07/15  00:10:00': the end of each timestep or hour
#: (the outputs of the days, months and run periods are in the row of the last timestep of the period)
_CSV_STAMP = re.compile(r'^\s*(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2}):\d{2}\s*$')
#: The first day of each month (0 for 1 January) in a leap year, so that 29 February has a day of its own
_LEAP_MONTH_STARTS = (0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335)
_FEBRUARY_28, _MARCH_1 = 58, 60
_MINUTES_PER_DAY = 24 * 60


def _follows(previous: Tuple[int, int], current: Tuple[int, int]) -> bool:
    """Whether a row of the outputs (its day of the year, in a leap year, and its minutes since midnight) follows the
    row before it in the same environment: a later time of the same day (or the same one, as in the CSV files with
    several frequencies), or the first hour of the next day after the end of its day (24:00); 28 February is
    followed by 29 February or 1 March, and 31 December by 1 January."""
    (day, minutes), (next_day, next_minutes) = previous, current
    if next_day == day:
        return next_minutes >= minutes
    following = (next_day - day) % 366 == 1 or (day == _FEBRUARY_28 and next_day == _MARCH_1)
    return following and minutes == _MINUTES_PER_DAY and next_minutes <= 60


def _csv_environment_starts(stamps: Iterable[Any]) -> List[int]:
    """The positions of the rows of the outputs of EnergyPlus that begin an environment (a sizing period, or a run
    period) from their dates and times (' 07/15  00:10:00', as in the CSV files of ReadVarsESO): those whose date and
    time do not follow those of the row with a date and time before it, as the timesteps or hours of a period follow
    each other (see :func:`_follows`); the first row with a date and time is one. The rows without them are skipped.

    A sizing period whose last day is the day before the first day of the next environment is not told apart from
    it by the dates: :func:`read_eso_using_readvarseso` takes the first date and time of the run period from the ESO
    file.

    :param stamps: The dates and times of the rows, in their order.
    :return: The positions of the first rows of the environments, in their order.
    """
    starts: List[int] = []
    previous: Optional[Tuple[int, int]] = None
    for position, stamp in enumerate(stamps):
        match = _CSV_STAMP.match(str(stamp))
        if not match or not 1 <= int(match.group(1)) <= 12:
            continue
        month, day, hour, minute = (int(match.group(number)) for number in (1, 2, 3, 4))
        current = (_LEAP_MONTH_STARTS[month - 1] + day - 1, hour * 60 + minute)
        if previous is None or not _follows(previous, current):
            starts.append(position)
        previous = current
    return starts


def _run_period_start(stamps: Sequence[Any], first_stamp: Optional[str] = None) -> int:
    """The position of the first row of the run period (the last environment) of the rows of the outputs: the
    first row of the last environment of :func:`_csv_environment_starts`, or, with ``first_stamp`` (the date and time of
    the first row of the run period, from the ESO file), the first row from it on with that date and time (if it is
    another one, the environment before the run period ends the day before it begins)."""
    starts = _csv_environment_starts(stamps)
    start = starts[-1] if starts else 0
    if first_stamp is not None:
        wanted = first_stamp.strip()
        for position in range(start, len(stamps)):
            if str(stamps[position]).strip() == wanted:
                return position
    return start


def _eso_run_period_start(eso_path: str) -> Optional[str]:
    """The date and time of the first timestep (or hour) of the last environment of an ESO file (the run period, after
    the sizing periods), as ReadVarsESO writes it in its CSV file (' 01/01  00:10:00'), or None without it: from the
    first time record (2) after its last environment record (1), ``2,<day of simulation>,<month>,<day of month>,<DST
    indicator>,<hour>,<start minute>,<end minute>,<day type>`` (the hour that ends at the end minute, so the end
    minute 60 is the hour itself)."""
    found, waiting, in_data = None, False, False
    with open(eso_path, 'r', encoding='latin-1') as eso:
        for line in eso:
            if not in_data:
                in_data = line.startswith('End of Data Dictionary')
            elif line.startswith('1,'):
                waiting = True
            elif waiting and line.startswith('2,'):
                fields = line.split(',')
                try:
                    month, day, hour = int(fields[2]), int(fields[3]), int(fields[5])
                    end = int(round(float(fields[7])))
                except (IndexError, ValueError):
                    return None
                hour, end = (hour, 0) if end == 60 else (hour - 1, end)
                found, waiting = f' {month:02d}/{day:02d}  {hour:02d}:{end:02d}:00', False
    return found


def _eso_run_period_rows(eso_path: str) -> Optional[int]:
    """The rows of the last environment of an ESO file (the run period) in the CSV file of ReadVarsESO, for a file with
    the outputs of days, months or run periods only, whose rows do not say it (' 07/01', 'July'): a row for each record
    of its shortest frequency (``3,<day>...``, ``4,<day>,<month>``, ``5,<day>``) after its last environment record (1).
    None for a file with outputs of hours or timesteps, whose first date says it (:func:`_eso_run_period_start`)."""
    rows, in_data = Counter(), False
    with open(eso_path, 'r', encoding='latin-1') as eso:
        for line in eso:
            if not in_data:
                in_data = line.startswith('End of Data Dictionary')
            elif line.startswith('1,'):
                rows.clear()
            elif line[:2] in ('2,', '3,', '4,', '5,', '6,'):
                rows[line[:2]] += 1
    shortest = min(rows, default='2,')
    return None if shortest == '2,' else rows[shortest]


#: The frequency of an output with a schedule of its own and the name of the schedule, at the end of its column in the
#: CSV files of ReadVarsESO, after the units: 'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly:ON)'
_CSV_SCHEDULE = re.compile(r'(?<=\])\((Hourly|Daily|Monthly|RunPeriod|Annual|TimeStep|Each Call):(.*)\)$',
                           re.IGNORECASE)


def _csv_column_and_schedule(column: str) -> Tuple[str, str]:
    """The name of a column of a CSV file of ReadVarsESO as that of the same output without a schedule of its own, and
    the name of its schedule ('' without one): ``'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly:ON)'`` gives
    ``('BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly)', 'ON')``.

    EnergyPlus writes the name of the schedule of an ``Output:Variable`` object (its field Schedule Name), in
    capitals, after the frequency of the output in the data dictionary of the ESO file, and ReadVarsESO writes it
    after the frequency of the column of the output, with a ':'.
    """
    match = _CSV_SCHEDULE.search(column)
    if match is None:
        return column, ''
    return f'{column[:match.start()]}({match.group(1)})', match.group(2).strip()


def _rows_of_the_run_period(table: pd.DataFrame, csv_path: str, first_stamp: Optional[str] = None,
                            rows: Optional[int] = None) -> pd.DataFrame:
    """The rows of the last run period of the table of a CSV file of the outputs of a simulation, in the order of
    their dates, without the values of the months and of the run periods that are not of it.

    Both kinds of file are read (:mod:`accim.data.postprocessing.simulation_csv`): that of ReadVarsESO, with one
    environment after the other, and that which EnergyPlus writes itself, with the rows in the order of their dates
    and the design days among the days of the run period. The eio file of the simulation, beside the CSV file, says
    which environments were simulated and when; without it, they are told from the rows.

    :param table: The table of the file, with its column 'Date/Time'.
    :param csv_path: The CSV file.
    :param first_stamp: The date and time of the first row of the run period, if it is known: the rows before it
        are left out (those of a sizing period that ends the day before the run period begins, which the dates do
        not tell apart without the eio file).
    :param rows: The number of rows of the run period, if it is known (:func:`_eso_run_period_rows`): the last ones of
        the file, of ReadVarsESO.
    """
    from accim.data.postprocessing import simulation_csv

    eio = os.path.splitext(os.fspath(csv_path))[0] + '.eio'
    environments = simulation_csv.read_environments(eio) if os.path.isfile(eio) else []
    with_run_period = not environments or not all(environment.sizing for environment in environments)
    if rows is not None and with_run_period:
        return table.iloc[-rows:].reset_index(drop=True)
    kept = simulation_csv.run_period_rows(table['Date/Time'], environments, last_only=True,
                                          left_out=simulation_csv.have_schedules(table.columns))
    if kept.attrs['notes'] and first_stamp is None:
        warnings.warn(f"The CSV file '{csv_path}' was read, but {'; '.join(kept.attrs['notes'])}.", UserWarning,
                      stacklevel=find_stack_level())
    if first_stamp is not None:
        stamps = table['Date/Time'].astype(str).str.strip().to_numpy()[kept.index.to_numpy()]
        first = np.flatnonzero(stamps == first_stamp.strip())
        if len(first):
            kept = kept.iloc[first[0]:]
    table = table.iloc[kept.index.to_numpy()].reset_index(drop=True)
    # In the files of EnergyPlus, a design day on a day of the run period leaves the values of its "month" and of
    # its "run period" in the row of its last timestep
    for token, ends in (('monthly', kept['ends_month']), ('runperiod', kept['ends_run_period']),
                        ('annual', kept['ends_run_period'])):
        columns = [column for column in table.columns
                   if re.search(rf'\({token}(:[^()]*)?\)\s*$', str(column), re.IGNORECASE)]
        if columns and not ends.all():
            table.loc[~ends.to_numpy(), columns] = np.nan
    return table


def read_csv_outputs(csv_path: str, only_run_period: bool = True, run_period_start: Optional[str] = None,
                     run_period_rows: Optional[int] = None) -> Dict[str, Dict[str, pd.DataFrame]]:
    """The outputs of a CSV file of ReadVarsESO (as that which EnergyPlus leaves next to its ESO file), as
    :func:`read_eso_using_readvarseso` returns them, which reads its CSV file with this function.

    The columns of the DataFrame of each frequency are (key, variable, units): the key is the text before the last
    ':' of each name, so the keys with ':' are whole (the zones ``Block1:Zone1``); its index is the date and time of
    each row.

    With ``only_run_period``, the rows are those of the last run period, in the order of their dates, when the model
    simulates its sizing periods too (``Run Simulation for Sizing Periods`` of its ``SimulationControl``). In a file of
    ReadVarsESO they are before it, one environment after the other; in the file that EnergyPlus 9.4 or later writes
    itself (that which :func:`accim.run.run_ep` leaves for the models of AddAccis) the rows are in the order of their
    dates, with the design days among the days of the run period (:func:`_rows_of_the_run_period`; before accim
    1.2.0, and in its first versions, the last rows that followed each other were taken, which in such a file can be
    those of a design day). The eio file of the simulation, beside the CSV file, says which environments were
    simulated; without it, they are told from the rows. Before accim 1.2.0, a jump back of the
    month told them apart, so the rows of a sizing period of the same month as the first day of the run period were
    taken as part of it, and, without such a jump, the rows of an output file of more than 8800 rows were cut to the
    last 8760 (those of an hourly year), so the outputs at timestep frequency of a run period of more than about 61
    days lost their first days.

    An output with a schedule of its own (the field Schedule Name of its ``Output:Variable`` object, which a model
    generated by DesignBuilder may have) is read as the same output without it, in the DataFrame of its frequency:
    ReadVarsESO writes the name of the schedule, in capitals, after the frequency of its column
    (``'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly:ON)'``). EnergyPlus reports such an output only while its
    schedule is on, so its rows of the other times have no value (NaN). When the file has the same output more than
    once (the same key, variable, units and frequency, without a schedule or with other schedules), each of those
    with a schedule has the name of its schedule after the variable (``'Zone Mean Air Temperature (ON)'``), and the
    one without a schedule has its name. The metadata of a file with such outputs have a fourth column,
    ``Schedule``, with the name of the schedule of each output ('' without one). Before accim 1.2.0, those outputs
    were under the frequency 'Other', with the end of the name of the schedule as the variable (``'ON)'``).

    :param csv_path: The CSV file.
    :type csv_path: str
    :param only_run_period: True to keep the rows of the last run period only (without the sizing periods).
    :type only_run_period: bool
    :param run_period_start: The date and time of the first row of the run period, as the CSV file writes it
        (``' 01/01  00:10:00'``), if it is known (:func:`read_eso_using_readvarseso` takes it from the ESO file): the
        first row of the run period is then the first one with it from the last environment of the dates on, which
        tells apart a sizing period whose last day is the day before the run period begins.
    :type run_period_start: str, optional
    :param run_period_rows: The number of rows of the run period, the last ones of a CSV file of ReadVarsESO, if it is
        known: :func:`read_eso_using_readvarseso` takes it from the ESO file if this has no outputs of hours or
        timesteps, since the rows of the months ('July') do not say of which environment they are.
    :type run_period_rows: int, optional
    :return: ``{'data': {frequency: DataFrame}, 'metadata': {frequency: DataFrame}}``, with the frequencies of the
        file ('Timestep', 'Hourly', 'Daily', 'Monthly', 'Runperiod'...). The metadata of each frequency have the
        columns ``Report Type`` (the variable), ``Area`` (the key) and ``Units``, and ``Schedule`` if the file has
        outputs with a schedule of their own.
    :rtype: dict
    """
    from accim.data.postprocessing import simulation_csv

    try:
        # utf-8-sig para evitar problemas con BOM
        df_all = simulation_csv.read_energyplus_csv(csv_path, encoding='utf-8-sig')
        df_all.columns = df_all.columns.str.strip()  # Limpiar espacios en headers
    except Exception as e:
        raise RuntimeError(f"Fallo al leer el CSV generado: {e}")

    # --- 5. FILTRAR DÍAS DE DISEÑO ---
    date_col = 'Date/Time'
    if only_run_period and date_col in df_all.columns:
        df_all = _rows_of_the_run_period(df_all, csv_path, run_period_start, run_period_rows)

    # --- 6. SEPARAR POR FRECUENCIA Y CREAR METADATA ---
    data_dict = {}
    metadata_dict = {}

    freq_pattern = re.compile(r'\((Hourly|Daily|Monthly|RunPeriod|Annual|TimeStep)\)$', re.IGNORECASE)
    cols_by_freq = {}
    # An output with a schedule of its own is read as the same output without it: the name of each column without
    # the schedule, and the schedule. The outputs that the file has more than once differ in the schedule only
    plain_names = {col: _csv_column_and_schedule(col) for col in df_all.columns if col != date_col}
    times_in_file = Counter(name for name, _ in plain_names.values())
    with_schedules = any(schedule for _, schedule in plain_names.values())

    for col in df_all.columns:
        if col == date_col: continue
        match = freq_pattern.search(plain_names[col][0])
        if match:
            raw_freq = match.group(1).capitalize()
            if raw_freq == "Timestep": raw_freq = "Timestep"
            if raw_freq not in cols_by_freq: cols_by_freq[raw_freq] = []
            cols_by_freq[raw_freq].append(col)
        else:
            if 'Other' not in cols_by_freq: cols_by_freq['Other'] = []
            cols_by_freq['Other'].append(col)

    # --- FUNCIÓN DE PARSEO CORREGIDA ---
    def parse_column_metadata(raw_col_name: str) -> Tuple[str, str, str]:
        """
        Parsea 'Object:Variable [Units](Freq)' usando rsplit para manejar
        nombres de objetos que contienen dos puntos.
        """
        # 1. Quitar sufijo de frecuencia
        clean_col = re.sub(r'\([a-zA-Z]+\)$', '', raw_col_name).strip()

        # 2. Extraer Unidades (the last brackets: the key can have others, 'OFFICE [A]:Zone Mean Air Temperature [C]')
        units = "-"
        pairs = list(re.finditer(r'\s*\[([^\[\]]*)\]', clean_col))
        if pairs:
            units = pairs[-1].group(1)
            clean_col = (clean_col[:pairs[-1].start()] + clean_col[pairs[-1].end():]).strip()

        # 3. Extraer Area y Variable
        # CORRECCIÓN AQUÍ: Usar rsplit en lugar de split
        if ':' in clean_col:
            # Divide por el ÚLTIMO dos puntos encontrado
            parts = clean_col.rsplit(':', 1)
            area = parts[0].strip()
            variable = parts[1].strip()
        else:
            area = "Environment"  # O EMS, dependiendo del caso, pero Environment es el default seguro
            variable = clean_col.strip()

        return area, variable, units

    # Procesar dataframes
    for freq, cols in cols_by_freq.items():
        extract_cols = [date_col] + cols if date_col in df_all.columns else cols
        df_subset = df_all[extract_cols].copy()
        df_subset = df_subset.dropna(how='all', subset=cols)

        if date_col in df_subset.columns:
            df_subset = df_subset.set_index(date_col)

        new_columns = []
        schedules = []
        for col in cols:
            name, schedule = plain_names[col]
            area, variable, units = parse_column_metadata(name)
            if schedule and times_in_file[name] > 1:
                # The same output without a schedule, or with another one, is in the file too
                variable = f'{variable} ({schedule})'
            new_columns.append((area, variable, units))
            schedules.append(schedule)

        if not df_subset.empty:
            df_subset.columns = pd.MultiIndex.from_tuples(
                new_columns,
                names=['Area', 'Variable', 'Units']
            )

        data_dict[freq] = df_subset

        meta_df = pd.DataFrame(new_columns, columns=['Area', 'Report Type', 'Units'])
        if with_schedules:
            meta_df['Schedule'] = schedules
        meta_df = meta_df[['Report Type', 'Area', 'Units'] + list(meta_df.columns[3:])]
        meta_df = meta_df.sort_values(by=['Report Type', 'Area'])
        metadata_dict[freq] = meta_df.reset_index(drop=True)

    return {'data': data_dict, 'metadata': metadata_dict}


def read_eso_using_readvarseso(
        eso_file_path: str = 'eplusout.eso',
        eplus_install_dir: Optional[str] = None,
        only_run_period: bool = True,
        cleanup: bool = True
) -> Dict[str, Dict[str, pd.DataFrame]]:
    """
    Lee el archivo .eso usando ReadVarsESO y parsea correctamente los nombres de objetos
    que contienen dos puntos (ej: Nombres de Zonas o Equipos VRF).

    With ``only_run_period`` (the default), the outputs are those of the run period, the last environment of the
    ESO file, without the sizing periods before it: see :func:`read_csv_outputs`, which takes the first date and
    time of the run period from the ESO file.

    The outputs with a schedule of their own (the field Schedule Name of their ``Output:Variable`` objects) are in
    the DataFrame of their frequency, with their names (since accim 1.2.0; until then, under the frequency 'Other'):
    see :func:`read_csv_outputs`.

    ReadVarsESO runs in a temporary folder, and no file that exists is changed.

    :param eso_file_path: The path of the ESO file.
    :param eplus_install_dir: The folder of EnergyPlus whose ReadVarsESO is used; None for that of the EnergyPlus
        version of the ESO file, or that of the newest version installed.
    :param only_run_period: True for the outputs of the run period only.
    :param cleanup: False to keep the CSV file of ReadVarsESO next to the ESO file, with its name and ``.csv``, unless
        there is one already (that of the simulation, for instance).
    :return: ``{'data': {frequency: outputs}, 'metadata': {frequency: names of the outputs}}``.
    :raises FileNotFoundError: Without the ESO file, or without ReadVarsESO.
    """

    eso_path = os.path.abspath(eso_file_path)
    if not os.path.exists(eso_path):
        raise FileNotFoundError(f"The ESO file does not exist: {eso_path}")
    readvars_path = _find_readvarseso(eso_path, eplus_install_dir)
    with tempfile.TemporaryDirectory(prefix='accim_readvars_') as work_dir:
        # ReadVarsESO reads the paths of its RVI file in the encoding of the system, up to 255 characters
        requested = eso_path
        if not (eso_path.isascii() and len(eso_path) <= 250):
            requested = 'eplusout.eso'
            _link_or_copy(eso_path, os.path.join(work_dir, requested))
        with open(os.path.join(work_dir, 'readvars.rvi'), 'w') as f:
            f.write(f"{requested}\noutputs.csv\n")
        # Without 'unlimited', ReadVarsESO writes the first 255 outputs only
        process = subprocess.run([readvars_path, 'readvars.rvi', 'unlimited'], cwd=work_dir, capture_output=True, text=True,
                                 errors='replace')
        csv_path = os.path.join(work_dir, 'outputs.csv')
        if process.returncode != 0:
            raise RuntimeError(f"ReadVarsESO failed.\nError: {process.stderr or process.stdout}")
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"ReadVarsESO wrote no CSV file: {process.stdout.strip()}")
        # The eio file of the simulation says if the model only simulates its sizing periods
        eio_path = os.path.splitext(eso_path)[0] + '.eio'
        if only_run_period and os.path.isfile(eio_path):
            _link_or_copy(eio_path, os.path.join(work_dir, 'outputs.eio'))
        # The first date and time of the run period or, without outputs of hours, its number of rows, from the ESO file
        # (see read_csv_outputs)
        run_period_start = _eso_run_period_start(eso_path) if only_run_period else None
        run_period_rows = _eso_run_period_rows(eso_path) if only_run_period and run_period_start is None else None
        result = read_csv_outputs(csv_path, only_run_period=only_run_period, run_period_start=run_period_start,
                                  run_period_rows=run_period_rows)
        kept_path = os.path.splitext(eso_path)[0] + '.csv'
        if not cleanup and not os.path.exists(kept_path):
            shutil.copyfile(csv_path, kept_path)
    return result


def _find_readvarseso(eso_path: str, eplus_install_dir: Optional[str]) -> str:
    """The path of ReadVarsESO: in the folder given; or else in the installation of the EnergyPlus version of the ESO
    file, in that of the newest version, as :func:`accim.energyplus.find_energyplus` finds them, or in the PATH.

    :raises FileNotFoundError: If it is in none of them.
    """
    name = 'ReadVarsESO.exe' if platform.system() == 'Windows' else 'ReadVarsESO'
    if eplus_install_dir:
        for path in (eplus_install_dir, os.path.join(eplus_install_dir, name),
                     os.path.join(eplus_install_dir, 'PostProcess', name)):
            if os.path.isfile(path) and path.endswith(name):
                return path
    versions = list(reversed(SUPPORTED_ENERGYPLUS_VERSIONS))
    with open(eso_path, 'r', encoding='latin-1') as eso:
        match = re.search(r'Version (\d+)\.(\d+)', eso.readline())
    if match and f'{match.group(1)}.{match.group(2)}' in versions:
        versions.insert(0, f'{match.group(1)}.{match.group(2)}')
    for version in versions:
        folder = find_energyplus(version, required=False)
        for path in (folder / 'PostProcess' / name, folder / name) if folder is not None else ():
            if path.is_file():
                return str(path)
    found = shutil.which(name)
    if found is None:
        raise FileNotFoundError(f"{name} was not found. Give the folder of EnergyPlus in eplus_install_dir.")
    return found


def _link_or_copy(source: str, target: str) -> None:
    """Another name of a file, without copying its data if the folders are in the same volume."""
    try:
        os.link(source, target)
    except OSError:
        shutil.copyfile(source, target)


def identify_variable_key_pattern(
        idf_path: str,
        variable_name: str,
        epw_path: str,
        eplus_install_dir: Optional[str] = None,
        idf_writer: str = 'eppy_units_table',
) -> str:
    """
    Identifies the naming pattern (Key Index) used by EnergyPlus for a specific Report Variable.

    This function performs a quick simulation to generate the .eso output file, extracts the
    actual 'Key Value' (Area) generated by EnergyPlus, and compares it against the IDF objects
    to determine the naming convention.

    Since accim 1.2.0, the copy of the model of that simulation has the ``Output:Variable`` objects without their
    schedule (their field Schedule Name): the variable that the model reports with a schedule is found too (until
    then, ``"Error: Variable '...' was not found in the simulation output."``). The file of the model is not changed.

    It uses a two-level search strategy:

    1. **Direct Object Match:** Checks the first field of every object in the IDF (obj.obj[1])
       to see if it matches the ESO Key. This handles systems like VRF, Boilers, Chillers, etc.
    2. **Hierarchy Match:** If no direct object is found, it analyzes the Zone/Space/People
       hierarchy to detect composite patterns (e.g., '[Space Name] [People Name]').

    :param idf_path: Path to the input .idf file.
    :param variable_name: The name of the Output:Variable to analyze (e.g., 'VRF Heat Pump Cooling Electricity Energy').
    :param epw_path: Path to the weather file (.epw) required for simulation.
    :param eplus_install_dir: (Optional) Path to the EnergyPlus installation directory.
    :param idf_writer: How eppy writes the copy of the model that besos simulates (since accim 1.2.0):
        'eppy_units_table' (the default), with the units of the fields read from a table, which with eppy 0.6 writes
        the same file in a fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is.
    :return: A string representing the pattern with placeholders (e.g., '[AirConditioner:VariableRefrigerantFlow Name]').
    """

    # --- 1. SETUP AND PREPARATION ---
    # Load the building model using BESOS/Eppy
    from besos.eplus_funcs import run_building
    from besos.eppy_funcs import get_building

    from accim.sim.accis import units_from_table
    from accim.sim.schedule_files import absolute_schedule_files
    patch_besos_read_eso()
    building = get_building(idf_path)
    # besos simulates a copy of the model in another folder, where EnergyPlus would not find the files of its relative
    # paths
    absolute_schedule_files(building, run_folder=os.getcwd())

    # Check if the requested Output:Variable exists in the IDF.
    # We check for Key_Value='*' to ensure we capture all instances.
    exists = any(
        v.Variable_Name.lower() == variable_name.lower() and v.Key_Value == '*'
        for v in building.idfobjects['Output:Variable']
    )

    # If it doesn't exist, add it to the model to ensure it appears in the output.
    if not exists:
        building.newidfobject(
            'Output:Variable',
            Key_Value='*',
            Variable_Name=variable_name,
            Reporting_Frequency='Hourly'
        )

    # Apply settings to drastically reduce simulation runtime.
    # We only need 1 day of simulation to generate the headers in the ESO file.
    reduce_runtime(
        idf_object=building,
        minimal_shadowing=True,
        shading_calculation_update_frequency=20,
        timesteps=2,
        runperiod_begin_month=1,
        runperiod_begin_day_of_month=1,
        runperiod_end_month=1,
        runperiod_end_day_of_month=1
    )

    # Create a temporary directory for simulation outputs to avoid cluttering the workspace.
    temp_dir = tempfile.mkdtemp()
    out_dir = os.path.join(temp_dir, 'output')

    try:
        print(f"Running quick simulation to trace variable: '{variable_name}'...")

        # --- RUN SIMULATION (Robust Mode) ---
        # BESOS run_building tries to parse the ESO file automatically and fails on some lines.
        # We wrap it in try/except to ignore BESOS parsing errors, as we use our own parser later.
        try:
            # besos writes the model with eppy before simulating it: its copy, without the schedules of the outputs
            # (besos does not read the lines of some of them in the ESO file and would warn about it, and the file is
            # read below with ReadVarsESO, for the names of the outputs only)
            with units_from_table(idf_writer), _outputs_without_schedule(building):
                run_building(building, out_dir=out_dir, epw=epw_path, stdout_mode='Verbose')
        except ValueError as e:
            # If BESOS complains about "could not match", it means E+ finished but BESOS parser failed.
            # We can safely ignore this if the .eso file exists.
            if "could not match" in str(e):
                print("Warning: BESOS internal parser failed (ignored). Proceeding with custom parser.")
            else:
                # If it's another ValueError, re-raise it just in case.
                raise e
        except Exception as e:
            print(f"Warning: Simulation execution raised an exception: {e}")

        # Check if the ESO file was actually generated
        eso_path = os.path.join(out_dir, 'eplusout.eso')
        if not os.path.exists(eso_path):
            return "Error: eplusout.eso was not generated. Simulation failed."

        # --- 2. READ ESO AND EXTRACT TARGET KEY ---
        # Parse the ESO file to get metadata using the modified read_eso_using_readvarseso
        eso_data = read_eso_using_readvarseso(
            eso_file_path=eso_path,
            eplus_install_dir=eplus_install_dir,
            cleanup=False
        )

        # Try to get metadata from 'Hourly' frequency, or fallback to the first available one.
        metadata = None
        for freq in eso_data['metadata']:
            metadata = eso_data['metadata'][freq]
            break

        if metadata is None:
            return "Error: No metadata found in ESO file."

        # Filter rows matching the requested variable name.
        target_rows = metadata[metadata['Report Type'].str.lower() == variable_name.lower()]

        if target_rows.empty:
            return f"Error: Variable '{variable_name}' was not found in the simulation output."

        # Extract the 'Area' (Key Index) generated by EnergyPlus.
        # This is the string we need to match against the IDF (e.g., "VRF SYSTEM 1").
        eso_key_raw = str(target_rows.iloc[0]['Area'])

        # Crucial cleaning: remove leading/trailing spaces and convert to uppercase for comparison.
        eso_key_clean = eso_key_raw.strip().upper()

        # Handle global variables (Environment)
        if eso_key_clean == 'ENVIRONMENT':
            return "[Environment]"

        print(f"Target Key Index found in ESO: '{eso_key_raw}'")

        # --- 3. LEVEL 1 SEARCH: DIRECT OBJECT MATCH (obj.obj[1]) ---
        # This step checks if the Key Index corresponds exactly to the name of an object in the IDF.

        # List of object types to exclude to optimize performance (irrelevant for output keys).
        exclude_objs = [
            'VERSION', 'SIMULATIONCONTROL', 'BUILDING', 'GLOBALGEOMETRYRULES',
            'SITE:LOCATION', 'DESIGNDAY', 'RUNPERIOD', 'OUTPUT:VARIABLE',
            'SCHEDULE:COMPACT', 'SCHEDULE:YEAR', 'MATERIAL', 'CONSTRUCTION',
            'OUTPUT:TABLE:SUMMARYREPORTS', 'OUTPUTCONTROL:TABLE:STYLE'
        ]

        found_obj_key = None

        # Iterate over all object types present in the IDF
        for obj_type in building.idfobjects:
            if obj_type in exclude_objs:
                continue

            # Iterate over each instance of the object type
            for obj in building.idfobjects[obj_type]:
                try:
                    # In Eppy, obj.obj is the raw list of fields from the IDF line.
                    # obj.obj[0] is the Object Type (Key).
                    # obj.obj[1] is the First Field (usually Name, Heat_Pump_Name, Zone_Name, etc.).

                    # Skip if the object doesn't have at least one field after the key
                    if len(obj.obj) < 2:
                        continue

                        # Access the raw value of the first field directly.
                    # We do not rely on .Name because the field name varies in the IDD.
                    obj_name_val = str(obj.obj[1])

                    # Clean and compare
                    if obj_name_val.strip().upper() == eso_key_clean:
                        found_obj_key = obj.key  # This holds the object type (e.g., AirConditioner:VariableRefrigerantFlow)
                        break

                except Exception:
                    continue

            if found_obj_key: break

        if found_obj_key:
            # Return the formatted placeholder string using the Object Type found.
            # Example: [AirConditioner:VariableRefrigerantFlow Name]
            return f"[{found_obj_key} Name]"

        # --- 4. LEVEL 2 SEARCH: COMPOSITE HIERARCHY ---
        # If no direct object match is found, the Key Index might be a composite name
        # generated by EnergyPlus (e.g., Space Name + People Name).

        print("Direct object match not found. Analyzing Zone/Space/People hierarchy...")

        # Get the hierarchy structure (Zones -> Spaces -> People)
        hierarchy = get_idf_hierarchy_with_people(building)

        for zone_name, zone_data in hierarchy['zones'].items():

            # Check Zone Name (Fallback, though usually caught in Level 1)
            if str(zone_name).strip().upper() == eso_key_clean:
                return "[Zone Name]"

            for space in zone_data['spaces']:
                s_name = str(space['name']).strip()
                p_name = space['people']

                # 1. Check Space Name
                if s_name.upper() == eso_key_clean:
                    return "[Space Name]"

                if p_name:
                    p_name_clean = str(p_name).strip()

                    # 2. Check People Name
                    if p_name_clean.upper() == eso_key_clean:
                        return "[People Name]"

                    # 3. Check Composite: Zone Name + People Name (before the space: the default
                    # space of a zone without Space objects is named like the zone)
                    if f"{str(zone_name).strip()} {p_name_clean}".upper() == eso_key_clean:
                        return "[Zone Name] [People Name]"

                    # 4. Check Composite: Space Name + People Name
                    if f"{s_name} {p_name_clean}".upper() == eso_key_clean:
                        return "[Space Name] [People Name]"

        return f"Pattern not identified automatically for key: '{eso_key_raw}'"

    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"Error: {str(e)}"

    finally:
        # Cleanup temporary directory
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)
