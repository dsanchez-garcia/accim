# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The tasks of the graphical user interface of accim: they run accim with the arguments of the forms
(:mod:`accim.gui.forms`), in the working folder (the current directory, which the window sets for each task).

This module does not use tkinter, and imports the modules of accim (and besos, pandas, matplotlib...) only when a task
runs, so that the window opens quickly.
"""

import contextlib
import ctypes
import functools
import os
import signal
import subprocess
import sys
import threading
import time
import warnings
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple

__all__ = ['SESSION_FORMS', 'TaskProcesses', 'TaskStopped', 'apmv_target_keys', 'apply_apmv',
           'apply_hook_setpoints', 'file_names_warning', 'load_comfort_standards', 'make_figure', 'make_table',
           'occupied_zones', 'occupied_zones_text', 'open_session', 'open_table', 'parametric_study', 'rename_epws',
           'results_size', 'run_simulations', 'save_session', 'save_table', 'setpoint_ems_code', 'stop_thread',
           'table_format']

#: The beginning of the names of the programs that the tasks launch: EnergyPlus and its programs, and the Python
#: processes of the simulations
_TASK_PROGRAMS = ('energyplus', 'expandobjects', 'readvarseso', 'python')
#: The shells with which they can launch them
_SHELLS = ('cmd', 'sh', 'bash')
#: The name of the values of the forms (the working folder and the fields of each tab) among the objects of the session
#: files of the interface; the others are the results of the tabs that have them: ``table`` (a Table),
#: ``hours_within_setpoints`` (the table of the hours, with the minimum and the zones) and ``parametric_results``.
SESSION_FORMS = 'gui_forms'


class TaskStopped(BaseException):
    """The user closes the window while a task runs. As KeyboardInterrupt, it is not an Exception, so that the code
    that goes on after the error of a simulation does not take it for one."""


def stop_thread(thread: threading.Thread) -> None:
    """Raise :class:`TaskStopped` in the thread of a task, as Ctrl+C does in the main thread: when its current call
    outside Python (a wait, the reading of a file) returns."""
    if thread.ident is not None:
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread.ident), ctypes.py_object(TaskStopped))


class _Process(NamedTuple):
    """A process of the system: its number, that of its parent, the name of its program, and when it was created (in
    seconds, None if it cannot be read)."""

    pid: int
    parent: int
    name: str
    created: Optional[float]


@functools.lru_cache(maxsize=None)
def _windows_api():
    """The functions of Windows for the processes, and the structure of an entry of their list."""
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD),
                    ('cntThreads', wintypes.DWORD), ('th32ParentProcessID', wintypes.DWORD),
                    ('pcPriClassBase', wintypes.LONG), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', wintypes.WCHAR * 260)]

    kernel32 = ctypes.WinDLL('kernel32')
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for function in (kernel32.Process32FirstW, kernel32.Process32NextW):
        function.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_ulonglong)] * 4
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32, ProcessEntry


def _windows_times(handle) -> Tuple[Optional[float], bool]:
    """When a process was created (as time.time()), and whether it has ended."""
    kernel32, _ = _windows_api()
    created, ended, system, user = (ctypes.c_ulonglong() for _ in range(4))
    if not kernel32.GetProcessTimes(handle, *(ctypes.byref(item) for item in (created, ended, system, user))):
        return None, False
    # From units of 100 ns since 1601
    return created.value / 1e7 - 11644473600, bool(ended.value)


def _windows_processes() -> List[_Process]:
    kernel32, ProcessEntry = _windows_api()
    snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    taken = time.time()
    entry = ProcessEntry(dwSize=ctypes.sizeof(ProcessEntry))
    processes = []
    try:
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            created, ended = None, False
            handle = kernel32.OpenProcess(0x1000, False, entry.th32ProcessID)  # PROCESS_QUERY_LIMITED_INFORMATION
            if handle:
                created, ended = _windows_times(handle)
                kernel32.CloseHandle(handle)
            # Created after the list: the number is already that of another process
            if not ended and (created is None or created <= taken):
                processes.append(_Process(entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile, created))
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return processes


def _linux_process(pid: int) -> Optional[_Process]:
    """A process of /proc (its creation, in ticks of the clock since the system began), None if it has ended."""
    try:
        with open(f'/proc/{pid}/stat', encoding='utf-8', errors='replace') as file:
            head, _, tail = file.read().rpartition(')')
    except OSError:
        return None
    fields = tail.split()
    if len(fields) < 20 or fields[0] == 'Z':
        return None
    return _Process(pid, int(fields[1]), head.partition('(')[2], float(fields[19]))


def _ps_processes() -> List[_Process]:
    """The processes that ps lists (on macOS, for instance), whose creation it gives in whole seconds."""
    try:
        lines = subprocess.run(['ps', '-A', '-o', 'pid=,ppid=,stat=,lstart=,comm='], capture_output=True, text=True,
                               errors='replace', env=dict(os.environ, LC_ALL='C')).stdout.splitlines()
    except OSError:
        return []
    processes = []
    for line in lines:
        fields = line.split(None, 8)
        if len(fields) < 9 or fields[2].startswith('Z'):
            continue
        created = None
        for order in ('%a %b %d %H:%M:%S %Y', '%a %d %b %H:%M:%S %Y'):
            with contextlib.suppress(ValueError):
                created = time.mktime(time.strptime(' '.join(fields[3:8]), order))
        processes.append(_Process(int(fields[0]), int(fields[1]), os.path.basename(fields[8]), created))
    return processes


def _processes() -> List[_Process]:
    """The processes of the system that have not ended."""
    if sys.platform == 'win32':
        return _windows_processes()
    if os.path.exists('/proc/self/stat'):
        found = (_linux_process(int(name)) for name in os.listdir('/proc') if name.isdigit())
        return [process for process in found if process is not None]
    return _ps_processes()


def _end_process(process: _Process) -> None:
    """End a process, unless it has ended and its number is now that of another one."""
    if sys.platform == 'win32':
        kernel32, _ = _windows_api()
        # PROCESS_TERMINATE and PROCESS_QUERY_LIMITED_INFORMATION: the number is of this process while it is open
        handle = kernel32.OpenProcess(0x1001, False, process.pid)
        if handle:
            if _windows_times(handle) == (process.created, False):
                kernel32.TerminateProcess(handle, 1)
            kernel32.CloseHandle(handle)
        return
    if os.path.exists('/proc/self/stat'):
        present = _linux_process(process.pid)
        if present is None or present.created != process.created:
            return
    # It can have ended on its own
    with contextlib.suppress(OSError):
        os.kill(process.pid, signal.SIGKILL)


class TaskProcesses:
    """The processes that a task launches, to end them when the window is closed. It is made just before the task
    begins.

    They are the new children of this process that run a program of the tasks (:data:`_TASK_PROGRAMS`, or a shell that
    has launched one, as besos launches EnergyPlus on Windows), with all their descendants, whatever their programs
    are: EnergyPlus launches ReadVarsESO with cmd.exe. Those that there were before the task, with their descendants,
    and the other programs, such as that with which the window opens a figure, are not among them. Windows keeps the
    number of the parent of a process after the parent ends, and can give it to another process: a process is taken
    for a child only if it was created after its parent, and one whose creation cannot be read is never taken.

    What it cannot find: a process whose parent ended before :meth:`find` saw the parent, or that was launched after
    the last time that it saw the parent, which then ended on its own; and, except on Windows, any process whose
    parent has ended, since the system gives it another parent.
    """

    def __init__(self):
        self._before = {(process.pid, process.created) for process in _processes() if process.parent == os.getpid()}
        #: The processes found, with the last time when they were known to run
        self._found: Dict[Tuple[int, Optional[float]], Tuple[_Process, float]] = {}

    def _keep(self, processes: Iterable[_Process], now: float) -> None:
        self._found.update(((process.pid, process.created), (process, now)) for process in processes)

    def find(self) -> List[_Process]:
        """The processes of the task that run now, each parent before its children."""
        now = time.time()
        processes = {process.pid: process for process in _processes()}
        children: Dict[int, List[_Process]] = {}
        for process in processes.values():
            if process.pid != os.getpid() and process.created is not None:
                children.setdefault(process.parent, []).append(process)

        def children_of(parent: Optional[_Process]) -> List[_Process]:
            if parent is None or parent.created is None:
                return []
            return [child for child in children.get(parent.pid, []) if child.created >= parent.created]

        def tree(process: _Process) -> List[_Process]:
            members = {process.pid: process}
            pending = [process]
            while pending:
                for child in children_of(pending.pop(0)):
                    if child.pid not in members:
                        members[child.pid] = child
                        pending.append(child)
            return list(members.values())

        found: Dict[int, _Process] = {}
        for child in children_of(processes.get(os.getpid())):
            if (child.pid, child.created) in self._before:
                continue
            members = tree(child)
            shell = os.path.splitext(child.name.lower())[0] in _SHELLS
            if any(member.name.lower().startswith(_TASK_PROGRAMS) for member in (members if shell else [child])):
                found.update((member.pid, member) for member in members)
        # On Windows, a process keeps the number of its parent when the parent ends
        for parent, last in list(self._found.values()):
            present = processes.get(parent.pid)
            if present is None or present.created != parent.created:
                for child in children_of(parent):
                    if child.created <= last:
                        found.update((member.pid, member) for member in tree(child))
        self._keep(found.values(), now)
        return list(found.values())

    def end_once(self) -> int:
        """End the processes of the task that run now, which are all found before the first one is ended.

        :return: How many there were.
        """
        processes = self.find()
        for process in processes:
            _end_process(process)
        self._keep(processes, time.time())
        return len(processes)

    def end(self, seconds: float = 5.0) -> bool:
        """End the processes of the task, looking again until two looks in a row find none: a process can launch
        another one after a look and before it is ended.

        :param seconds: The limit, for the processes that cannot be ended.
        :return: Whether none was left.
        """
        limit = time.monotonic() + seconds
        quiet = 0
        while time.monotonic() < limit:
            quiet = 0 if self.end_once() else quiet + 1
            if quiet == 2:
                return True
            time.sleep(0.05)
        return False


def occupied_zones(idf: str, energyplus_version: str = 'auto') -> List[str]:
    """The occupied zones of an IDF (those with People objects), in order: the names that ``zone_arguments`` takes.

    :param idf: The path of the IDF.
    :param energyplus_version: 'auto' or the EnergyPlus version of the IDF.
    """
    from accim.sim.accis import load_idf
    from accim.sim.targets import resolve_targets

    building = load_idf(idf, energyplus_version)
    return list(dict.fromkeys(target.zone_name for target in resolve_targets(building)))


def occupied_zones_text(idf: str, zones: Sequence[str]) -> str:
    """What the window says of the occupied zones of an IDF, those that :func:`occupied_zones` gives."""
    if not zones:
        return f'{idf} has no occupied zones (those of People objects), so accim cannot add setpoints to it.'
    return f'The occupied zones of {idf} are: {", ".join(zones)}'


def setpoint_ems_code(calls) -> str:
    """The EMS code of the setpoints of some comfort standards, categories and comfort modes
    (:func:`accim.utils.get_setpoint_ems_code`), one after the other under a title; a combination that gives no
    setpoints gets the reason instead.

    :param calls: The title and the keyword arguments of each call (:func:`accim.gui.forms.setpoint_ems_code_calls`).
    """
    from accim.utils.ems_code import get_setpoint_ems_code

    parts = []
    for title, kwargs in calls:
        try:
            code = get_setpoint_ems_code(**kwargs)
        except ValueError as error:
            code = f'! No EMS code: {error}'
        parts.append(f'! {"=" * 100}\n! {title}\n! {"=" * 100}\n{code}')
    return '\n\n'.join(parts) + '\n'


def load_comfort_standards(paths) -> List[str]:
    """Register the comfort standards defined by their data of some YAML files
    (:func:`accim.sim.standards.load_comfort_standards`, replacing those with the same numbers), for the rest of the
    session.

    :param paths: The YAML files (or folders).
    :return: The titles of the comfort standards.
    :raises ValueError: If a file is not valid (nothing of that file is registered).
    """
    from accim.sim.standards import load_comfort_standards as load

    titles = []
    for path in paths:
        titles += [definition.standard.title for definition in load(path, replace=True)]
    return titles


def file_names_warning(folder: str, pairs: Sequence[Tuple[str, str]], backend: str) -> str:
    """The warning of :func:`accim.run.run_ep` for the names of the files and the folder with which EnergyPlus does not
    write the results of some simulations as it should (:func:`accim.energyplus.file_names_message`), for the question
    of the window before they run; '' if there is nothing to tell.

    :param folder: The folder of the simulations.
    :param pairs: The names of their IDF and EPW files (:func:`accim.gui.forms.simulations`).
    :param backend: That of run_ep.
    """
    from accim.energyplus import file_names_message, folder_of_runs, read_idf_version

    names = [name for pair in pairs for name in pair]
    if backend == 'api':
        return file_names_message(names, folder_of_runs(folder))
    try:
        version = read_idf_version(os.path.join(folder, pairs[0][0]))
    except (OSError, ValueError):
        # run_ep tells what the IDF has
        return ''
    return file_names_message(names, os.path.abspath(folder), version)


def run_simulations(arguments: Mapping[str, Any]) -> List[str]:
    """Run the simulations of the folder with :func:`accim.run.run_ep` (the arguments of
    :func:`accim.gui.forms.run_ep_arguments`).

    :return: The warnings, which say what the simulations lack although run_ep raises no error: those that wrote no
        CSV file and, with the backend of the API, those that failed. They are also printed. The warning that run_ep
        gives before them, for the names of their files, is only printed: the window tells it before running them
        (:func:`file_names_warning`).
    :raises RuntimeError: With the EMS backend, if a simulation fails, once all of them have run.
    """
    from accim.energyplus import FileNamesWarning
    from accim.run import run_ep

    messages: List[str] = []
    show = warnings.showwarning

    def showwarning(message, category, *args, **kwargs):
        if (issubclass(category, (UserWarning, RuntimeWarning)) and not issubclass(category, FileNamesWarning)
                and str(message) not in messages):
            messages.append(str(message))
        show(message, category, *args, **kwargs)

    warnings.showwarning = showwarning
    try:
        run_ep(**arguments)
    finally:
        warnings.showwarning = show
    return messages


def results_size(arguments: Mapping[str, Any]) -> Tuple[Any, str]:
    """Estimate the size of the results of the simulations of the folder with
    :func:`accim.run.estimate_results_size` (the arguments of :func:`accim.gui.forms.results_size_arguments`).

    :return: Its table, and the size of all the results, in a sentence.
    """
    from accim.run import estimate_results_size
    from accim.sim.results_size import format_size

    table = estimate_results_size(**arguments)
    total, kept = (float(table[column].sum()) * 1e6 for column in ('total_mb', 'total_kept_mb'))
    epws = int(table['simulations'].max()) if len(table) else 0
    how = 'measured in a simulation' if arguments.get('simulate') else 'estimated from their outputs'
    return table, (f'The results of the {len(table)} IDFs with the {epws} EPWs of the folder ({how}): '
                   f'{format_size(total)}, {format_size(kept)} after "Remove the simulation files".')


def apmv_target_keys(building, values_by_name: Mapping[str, Mapping[str, Any]], idf: str = 'the IDF'):
    """The setpoints of some zones of :func:`accim.sim.apmv.apply_apmv_setpoints` by the keys of their zones in the
    model (that of the target of each occupied zone, :attr:`accim.sim.targets.Target.df_key`: the name of the zone,
    or '<space> <people>' in the models with spaces), from the names of the zones (or those keys), in any case.

    :param values_by_name: The values of each setpoint, ``{argument: {zone: value}}``.
    :raises ValueError: If a zone is not an occupied zone of the model.
    """
    from accim.sim.targets import resolve_targets

    targets = resolve_targets(building)
    keys = {}
    for target in targets:
        keys[target.zone_name.upper()] = target.df_key
        keys[target.df_key.upper()] = target.df_key
    result = {}
    for name, values in values_by_name.items():
        result[name] = {}
        for zone, value in values.items():
            key = keys.get(str(zone).strip().upper())
            if key is None:
                raise ValueError(f'{zone} is not an occupied zone of {idf}: they are '
                                 f'{", ".join(target.zone_name for target in targets)}.')
            result[name][key] = value
    return result


def apply_apmv(arguments: Mapping[str, Any]) -> str:
    """Apply the PMV-based setpoints of an index (aPMV, ePMV or PMV) to an IDF and save it with another name (the
    arguments of :func:`accim.gui.forms.apmv_arguments`); the setpoints of some zones get the keys of these zones in the
    model (:func:`apmv_target_keys`). The inputs of the PMV are set before the setpoints, since the metabolic correction
    of the ePMV reads the activity level of the occupants.

    :return: The name of the IDF written.
    """
    from accim.gui.forms import PMV_INDEX_FUNCTIONS, PMV_INDEX_NAMES
    from accim.sim import apmv
    from accim.sim.accis import load_idf, numbers_with_all_digits, units_from_table

    index = arguments.get('index', 'apmv')
    building = load_idf(arguments['idf'], arguments['energyplus_version'])
    if arguments['always_occupied']:
        apmv.set_zones_always_occupied(building)
    if arguments['add_vrf_system']:
        apmv.add_vrf_system(building, supply_air_temp_input_method=arguments['supply_air_temp_input_method'])
    if arguments['pmv_inputs']:
        apmv.set_pmv_input_parameters(building, **arguments['pmv_inputs'])
    setpoints = dict(arguments['apmv'])
    by_zone = {name: value for name, value in setpoints.items() if isinstance(value, Mapping)}
    if by_zone:
        setpoints.update(apmv_target_keys(building, by_zone, arguments['idf']))
    getattr(apmv, PMV_INDEX_FUNCTIONS[index])(building, **setpoints)
    # With all the digits of the numbers of the model (eppy writes those wider than 18 characters with 7), and with the
    # units of the fields read from a table (eppy 0.6 writes the same file in a fraction of the time)
    with numbers_with_all_digits(), units_from_table():
        building.saveas(arguments['output_idf'])
    print(f'\nThe IDF with the {PMV_INDEX_NAMES[index]} setpoints has been saved as {arguments["output_idf"]}')
    return arguments['output_idf']


def apply_hook_setpoints(arguments: Mapping[str, Any]) -> str:
    """Prepare an IDF with the ACCIS for the setpoints of a hook of the backend of the Python API of EnergyPlus (the
    ATHB, the SET, comfort standard 24 or the PMV of Fanger as temperature setpoints) and save it with another name
    (the arguments of :func:`accim.gui.forms.hook_setpoints_arguments`). The model keeps the arguments of its hook,
    with which :func:`accim.run.run_ep` makes it again in each simulation of the model with the backend of the API.

    :return: The name of the IDF written.
    """
    from accim.gui.forms import HOOK_SETPOINT_FUNCTIONS
    from accim.sim import comfort_hooks
    from accim.sim.accis import load_idf, numbers_with_all_digits, units_from_table

    function = HOOK_SETPOINT_FUNCTIONS[arguments['setpoints']]
    building = load_idf(arguments['idf'], arguments['energyplus_version'])
    getattr(comfort_hooks, function)(building, **arguments['hook'])
    if arguments.get('occupant_outputs'):
        # The outputs of the inputs of the occupants (the schedules of the People objects...), at the frequencies of
        # those of the hook
        comfort_hooks.add_people_input_outputs(building, arguments['hook'].get('output_frequencies'))
    # As the IDFs of the other tasks: with all the digits of the numbers, and the units of the fields from a table
    with numbers_with_all_digits(), units_from_table():
        building.saveas(arguments['output_idf'])
    print(f'\nThe IDF with the setpoints of the hook ({function}) has been saved as {arguments["output_idf"]}. '
          f"Simulate it with the backend 'api', which makes its hook from the arguments that the model keeps.")
    return arguments['output_idf']


def rename_epws(arguments: Mapping[str, Any]) -> List[str]:
    """Rename the EPWs of the folder with :func:`accim.data.preprocessing.rename_epw_files` (the arguments of
    :func:`accim.gui.forms.rename_epws_arguments`, with which it asks no questions).

    :return: The EPW files of the folder afterwards.
    """
    from accim.data.preprocessing import rename_epw_files

    rename_epw_files(**arguments)
    return sorted(name for name in os.listdir('.') if name.lower().endswith('.epw'))


def _non_interactive_figures() -> None:
    """Make matplotlib draw the figures in files, without windows: the tasks do not run in the thread of the
    window."""
    import matplotlib

    matplotlib.use('Agg')


def make_table(arguments: Mapping[str, Any]):
    """The :class:`accim.data.postprocessing.main.Table` of the CSV files of the folder (the arguments of
    :func:`accim.gui.forms.table_arguments`), with the columns of its type of table."""
    _non_interactive_figures()
    from accim.data.postprocessing.main import Table

    table = Table(**arguments['table'])
    table.format_table(type_of_table=arguments['type_of_table'])
    return table


def table_format(table) -> Dict[str, Any]:
    """The arguments of :meth:`Table.format_table` that gave the columns of a table (those of its last call, or all the
    columns if it was not formatted), to make it again from the whole table: before each figure, whose data filter the
    rows of the table, and after opening a table saved in Python."""
    type_of_table = getattr(table, 'type_of_table', 'all')
    if type_of_table == 'custom':
        return dict(type_of_table='custom', custom_cols=list(getattr(table, 'custom_cols', None) or []))
    return dict(type_of_table=type_of_table)


def save_table(table, path: str) -> Tuple[str, str]:
    """Save a table with :meth:`Table.save`: a pickle file, which :func:`open_table` reads, and a JSON file to read it.

    :return: The paths of the two files.
    """
    return table.save(path)


def open_table(path: str):
    """A table saved with :meth:`Table.save` (in Python or by the interface), with the columns that it had."""
    from accim.data.postprocessing.main import Table

    table = Table.load(path)
    table.format_table(**table_format(table))
    return table


def save_session(path: str, objects: Mapping[str, Any]) -> Tuple[str, str]:
    """Save a session of the interface (the values of the forms, :data:`SESSION_FORMS`, and the results of the tabs)
    with :func:`accim.utils.save_session`: a pickle file, which :func:`open_session` reads, and a JSON file to read it.

    :return: The paths of the two files.
    """
    from accim.utils.session import save_session as save

    return save(path, **objects)


def open_session(path: str) -> Dict[str, Any]:
    """The objects of a session saved by the interface (:func:`save_session`).

    :raises ValueError: If the file is not a session of the interface.
    """
    from accim.utils.session import load_session

    session = load_session(path)
    if SESSION_FORMS not in session:
        raise ValueError(f'{path} is a session saved in Python, with {", ".join(session)}, not by the interface. The '
                         f'tables saved with Table.save open with "Open a table..." in the tab "7. Table and '
                         f'figures".')
    return session


def make_figure(table, arguments: Mapping[str, Any]) -> str:
    """Save a figure of a Table (the arguments of :func:`accim.gui.forms.figure_arguments`) in the folder.

    :return: The path of the PNG file.
    """
    _non_interactive_figures()
    import matplotlib.pyplot as plt

    before = set(plt.get_fignums())
    try:
        if arguments['figure_type'] == 'scatter':
            table.scatter_plot(**arguments['kwargs'])
        else:
            table.time_plot(**arguments['kwargs'])
    finally:
        # The figure of this task, also if it stops with an error after making it; matplotlib keeps it otherwise
        for number in set(plt.get_fignums()) - before:
            plt.close(number)
    path = os.path.abspath(arguments['kwargs']['figname'] + '.png')
    print(f'\nThe figure has been saved as {path}')
    return path


def parametric_study(arguments: Mapping[str, Any]):
    """Run a basic parametric study with :class:`accim.parametric_and_optimisation.main.ParametricSimulation` (the
    arguments of :func:`accim.gui.forms.parametric_arguments`): the outputs are the meters of the form, the plan is
    the full set of the options or a Latin hypercube sample of the ranges, and the coefficients of the custom model
    that are not parameters take the default values. With the parameters types of the setpoints of a hook (since
    2026-12-12), the simulation prepares the model with the arguments of the form (``setpoints_arguments``), and each
    simulation of the study runs with the hook that its model keeps, with the Python API of EnergyPlus in its own
    process (or with EnergyPlus alone, with the fallback of the EMS).

    :return: The results (a pandas DataFrame, also saved in ``out_dir``).
    """
    from accim.parametric_and_optimisation.main import ParametricSimulation
    from accim.sim.accis import load_idf

    building = load_idf(arguments['idf'], 'auto')
    # The arguments of the setpoints of a hook, only with their parameters types
    setpoints = ({'setpoints_arguments': dict(arguments['setpoints_arguments'])}
                 if arguments.get('setpoints_arguments') is not None else {})
    simulation = ParametricSimulation(buildings=[building], epws=list(arguments['epws']),
                                      parameters_type=arguments['parameters_type'],
                                      output_frequencies=['hourly'], script_type=arguments['script_type'],
                                      **dict(arguments.get('existing_hvac') or {}), **setpoints)
    if setpoints:
        # The values of the parameters that the model cannot take (a setpoint that crosses the other one of its pair,
        # a parameter of the occupants that the hook does not read...) are found here, with the check of
        # set_parameters, and not after the test simulation of the outputs
        from accim.parametric_and_optimisation import set_setpoints

        set_setpoints.check_parameters(simulation.buildings, arguments['accis_params_dict'])
    # ... and so are hvac_off_with_windows_open and mixed_mode_control for a model whose zones have thermal comfort
    # thermostats, which set_parameters refuses (2026-12-26)
    from accim.sim.ems.thermal_comfort_zones import check_parameters as check_options_of_fanger_zones

    models = getattr(simulation, 'buildings', None)
    check_options_of_fanger_zones(models if isinstance(models, (list, tuple)) else [], arguments['accis_params_dict'])
    simulation.discover_available_outputs(reduce_sim_time=True, prefer='testsimeplus')
    selection = simulation.select_outputs(meters=list(arguments['meters']), match='case_insensitive',
                                          on_missing='raise', suggest=True)
    simulation.apply_outputs_preflight(df_meters_sel=selection['meters'], df_vars_sel=None, clean_mode='all',
                                       validate_before_apply=False, validate_after_apply=True, on_missing='raise')
    simulation.set_output_readers(df_output_meter=selection['meters'])
    simulation.set_parameters(accis_params_dict=dict(arguments['accis_params_dict']), use_default_values=True)
    simulation.set_problem()
    if arguments['sampling'] == 'full set':
        simulation.sampling_full_set()
    else:
        simulation.sampling_lhs(num_samples=arguments['samples'])
    print(f'\nThe plan has {len(simulation.parameters_values_df)} rows for each EPW.')
    return simulation.run_parametric_simulation(out_dir=arguments['out_dir'], df=simulation.parameters_values_df,
                                                processes=arguments['processes'], keep_input=True,
                                                keep_dirs=False)
