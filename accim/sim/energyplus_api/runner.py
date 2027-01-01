# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Run simulations with the Python API of EnergyPlus, which runs the EMS programs of the models in Python."""

import contextlib
import multiprocessing
import os
import signal
import tempfile
import threading
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Tuple, Union

from accim._stack_level import find_stack_level
from accim.energyplus import (RUN_PREFIX, cannot_write, csv_output_names, file_to_open, folder_of_runs, path_from,
                              put_output_files, read_idf_version, remove_files_in_use, remove_results)
from accim.sim.energyplus_api.controller import ErlController, Hook
from accim.sim.energyplus_api.idf import prepare_for_api
from accim.sim.energyplus_api.runtime import load_energyplus_api

__all__ = ['SimulationResult', 'check_main_guard', 'finish_hooks', 'kept_hooks', 'keeps_a_hook', 'prepare_hooks',
           'run_simulation', 'run_simulations']

PathLike = Union[str, os.PathLike]
#: What to do when the processes of the simulations cannot import the script that starts them
_MAIN_GUARD = ("Each simulation runs in a new Python process, which imports the script that starts it: put the call "
               "under \"if __name__ == '__main__':\", or run the simulations one after the other in the current process "
               "with processes=0.")
#: In the process of a simulation of :func:`run_simulations`, or of ``run_kept_hook_simulation``
#: (:mod:`accim.sim.energyplus_api.model_hooks`), the folder where it runs, which the process that waits for it makes
#: and removes: if the simulation ends its process, its files are not lost, and the folder does not stay
_GIVEN_RUN_FOLDER: Optional[str] = None
#: How often, in seconds, :func:`run_simulations` looks for an interruption while it waits for its simulations, and
#: their processes look for the end of the process that waits for them: before the window that is closed ends them
#: (``STOP_SIMULATIONS_AFTER`` of :mod:`accim.gui.app`)
_WAIT = 1.0
#: While the files of a simulation are put in their folder, its process does not end because it is asked to
_PUTTING_FILES = threading.Lock()


def check_main_guard() -> None:
    """Raise an error in a process of ``multiprocessing`` that is importing the script that started it: a script that
    runs simulations at its top level would run them again in each process.

    :raises RuntimeError: In such a process, while it imports the script.
    """
    # The attribute with which multiprocessing refuses to start other processes there
    if getattr(multiprocessing.current_process(), '_inheriting', False):
        raise RuntimeError(f'The simulations cannot be run while a new process imports the script. {_MAIN_GUARD}')


def finish_hooks(hooks: Sequence[Hook]) -> None:
    """Call the method ``finish()`` of the hooks that have one, as :func:`run_simulation` does after each simulation
    (the hook of the ATHB of :mod:`accim.sim.comfort_hooks` warns there of its setpoints at the limits of their
    range)."""
    for hook in hooks:
        finish = getattr(hook, 'finish', None)
        if callable(finish):
            finish()


def prepare_hooks(hooks: Sequence[Hook]) -> None:
    """Call the method ``prepare()`` of the hooks that have one, as :func:`run_simulation` does in the process of the
    simulation before it loads the library of the API of EnergyPlus: for instance, the hook of the SET of
    :mod:`accim.sim.comfort_hooks` with ``method='bisection'`` calls pythermalcomfort, whose first call imports it and
    compiles its functions (numba), which can take seconds. Until 2026-12-31, that first call stopped the process with
    an access violation when it was made after loading that library with a Python other than 3.12
    (:func:`accim.sim.energyplus_api.load_energyplus_api` avoids it since then)."""
    for hook in hooks:
        prepare = getattr(hook, 'prepare', None)
        if callable(prepare):
            prepare()


@dataclass
class SimulationResult:
    """The result of a simulation.

    :ivar idf: The path of the IDF.
    :ivar epw: The path of the EPW (None for design days only).
    :ivar output_directory: The folder of the output files.
    :ivar output_prefix: The prefix of the output files.
    :ivar exit_code: The exit code of EnergyPlus (0 if the simulation ended without fatal errors).
    :ivar environments: The number of environments (sizing periods and run periods) simulated.
    :ivar error: The error that stopped the simulation, as text, if any.
    :ivar wrote_csv: Whether a simulation without errors wrote the CSV file of its outputs; None if it is not known,
        or if the file is not asked for.
    :ivar files_left_in: The folder with the output files that could not be put in ``output_directory`` (one of a
        simulation of before is open in another program, for instance), which ``error`` names; None if all were.
    """

    idf: str
    epw: Optional[str]
    output_directory: str
    output_prefix: str
    exit_code: int
    environments: int = 0
    error: Optional[str] = None
    output_suffix: str = 'C'
    wrote_csv: Optional[bool] = None
    files_left_in: Optional[str] = None

    @property
    def success(self) -> bool:
        return self.exit_code == 0 and self.error is None

    @property
    def err_file(self) -> str:
        """The path of the .err file of EnergyPlus."""
        name = {'L': f'{self.output_prefix}out.err', 'D': f'{self.output_prefix}-out.err'}.get(
            self.output_suffix.upper(), f'{self.output_prefix}.err')
        return os.path.join(self.output_directory, name)


def run_simulation(
    idf: PathLike,
    epw: Optional[PathLike] = None,
    output_directory: Optional[PathLike] = None,
    output_prefix: Optional[str] = None,
    output_suffix: str = 'C',
    readvars: bool = True,
    expand_objects: bool = True,
    annual: bool = False,
    design_day: bool = False,
    before_programs: Sequence[Hook] = (),
    after_programs: Sequence[Hook] = (),
    verbose: bool = False,
    raise_errors: bool = True,
    idf_writer: str = 'eppy_units_table',
    kept_hook: bool = False,
) -> SimulationResult:
    """Run a simulation with the Python API of EnergyPlus, which runs the EMS programs of the model in Python.

    The model is run without its EMS programs, program calling managers and actuators: the programs run
    in the callbacks of the API, with the rules of the EMS of EnergyPlus, so the results are those of the
    EMS. The other objects of the model (and the IDF file) do not change, but for the relative paths of the files that
    they read, such as those of a Schedule:File or of a Table:Lookup: the copy of the model that EnergyPlus simulates,
    in a temporary folder, gets the absolute paths of those files, in the current folder or in that of the IDF, where
    EnergyPlus looks for them (:func:`accim.sim.schedule_files.absolute_schedule_files`; since accim 1.2.0: EnergyPlus
    did not find them from the temporary folder). The copy has the text of the numbers of the IDF
    (:func:`accim.sim.accis.numbers_as_text`, since accim 1.2.0), so its results are those of the EMS of EnergyPlus with
    the IDF itself, digit by digit. The EnergyPlus version is that of the model, which must be 24.2 or later
    (:data:`~accim.sim.energyplus_api.runtime.MINIMUM_API_VERSION`).
    eppy reads the model with the IDD of its version (see :func:`accim.sim.accis.load_idf`), so in a Python session
    this function can only run the models of one EnergyPlus version (:func:`run_simulations` runs each simulation in
    its own process).

    :param idf: The path of the IDF.
    :param epw: The path of the EPW (None to simulate the design days only).
    :param output_directory: The folder of the output files (by default, that of the IDF).
    :param output_prefix: The prefix of the output files (by default, the name of the IDF), with any character (since
        accim 1.2.0). On Windows, EnergyPlus gives other names to the output files if it has characters that are not
        ASCII, and writes no CSV file of the outputs: it writes them then with another prefix, and they get this one in
        the folder of the output files (:func:`accim.energyplus.cannot_write`).
    :param output_suffix: The style of the names of the output files: 'C' (prefix.csv, prefixMeter.csv...),
        'L' (prefixout.csv...) or 'D' (prefix-out.csv...).
    :param readvars: True to write the CSV files of the outputs.
    :param expand_objects: True to expand the HVACTemplate objects (ExpandObjects).
    :param annual: True to simulate the whole weather file.
    :param design_day: True to simulate the design days only.
    :param before_programs: Functions called at each calling point before the EMS programs, as
        ``hook(controller, calling_point)``; :class:`~accim.sim.energyplus_api.controller.ErlController`
        gives access to the variables of the programs. A model prepared for the setpoints of a hook (those of
        :mod:`accim.sim.comfort_hooks`, with the programs ``ApplyHookSetpoints_<zone>``) that gets none here is
        simulated with the setpoints of the comfort standard of its zones, with a warning
        (:func:`warn_without_setpoint_hook`), but for its zones with the fallback of the EMS of the setpoints of
        the SET (:mod:`accim.sim.ems.set_feedback`), whose setpoints are those of the fallback. ``kept_hook`` gives the
        model the hook that it keeps.
    :param after_programs: Functions called at each calling point after the EMS programs, before the
        actuators are set. The hooks (before or after the programs) with a method ``prepare()`` get it called once, in
        the process of the simulation, before the library of the API of EnergyPlus is loaded (:func:`prepare_hooks`:
        the hook of the SET of :mod:`accim.sim.comfort_hooks` with ``method='bisection'`` calls pythermalcomfort there),
        and those with a method ``finish()`` get it called after the simulation (:func:`finish_hooks`).
    :param verbose: True to print the messages of EnergyPlus.
    :param raise_errors: True to raise an error if the EMS programs fail or EnergyPlus ends with a fatal
        error; False to return it in the result.
        The CSV files of a simulation that fails, which can be incomplete, are not written in the output folder, and those
        that a simulation of before left there with the same names are removed; its other files (.err, .eso...) are
        written.
    :param idf_writer: How eppy writes the copy of the model that EnergyPlus simulates (since accim 1.2.0):
        'eppy_units_table' (the default), with the units of the fields read from a table, which with eppy 0.6 writes
        the same file in a fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is.
    :param kept_hook: True to run, before the EMS programs and before the hooks of ``before_programs``, the hook of the
        setpoints that the model keeps (since accim 1.2.0): that which :func:`accim.sim.comfort_hooks.hook_from_file`
        makes from the arguments kept in the IDF file by ``apply_set_setpoints``, ``apply_sun2026_setpoints``,
        ``apply_athb_setpoints`` or ``apply_pmv_hook_setpoints`` (:mod:`accim.sim.ems.hook_arguments`), with which
        :func:`accim.run.run_ep` simulates each model of a folder. A model that keeps none is simulated as without
        this argument. The hook is made before the library of the API of EnergyPlus is loaded in the process (it can
        call pythermalcomfort, see :func:`prepare_hooks`).
    :raises RuntimeError: If the simulation fails, or one of its output files cannot be put in the output folder
        (``files_left_in`` of :class:`SimulationResult`), and ``raise_errors`` is True.
    :raises KeyboardInterrupt: If it is interrupted (Ctrl+C, or the interruption of a notebook), once EnergyPlus has
        stopped: at the next time step or, while it sizes the systems, at the end of the sizing. Its files, which are
        not complete, are not put in the output folder. Only for a simulation in the main thread, in which Python
        handles the signals, and if the program has not given the signal another handler (since accim 1.2.0; before,
        the interruption could be lost, and the simulation went on).
    :raises ValueError: If ``idf_writer`` is not one of those two, or the arguments that the model keeps are not
        those of a hook (:func:`accim.sim.comfort_hooks.hook_from_model`).
    :raises ImportError: With ``kept_hook``, if the hook of the model needs pythermalcomfort and it is not installed.
    """
    from accim.sim.accis import check_idf_writer, load_idf, numbers_as_text, units_from_table
    from accim.sim.schedule_files import absolute_schedule_files, missing_files_message

    check_idf_writer(idf_writer)
    idf = Path(idf).resolve()
    version = read_idf_version(idf)
    if kept_hook:
        # Before the library of the API of EnergyPlus is loaded in the process: the hook of the table of the SET
        # calls pythermalcomfort when it is made
        before_programs = [*kept_hooks(idf), *before_programs]
    warn_without_setpoint_hook([idf], before_programs)
    # Before the library of the API of EnergyPlus is loaded in the process (see prepare_hooks)
    prepare_hooks([*before_programs, *after_programs])
    api = load_energyplus_api(version)
    # The copy that EnergyPlus simulates has the text of the numbers of the file
    with numbers_as_text():
        model = load_idf(idf, version)
    ems = prepare_for_api(model)
    controller = ErlController(ems, before_programs=before_programs, after_programs=after_programs)
    output_directory = Path(output_directory).resolve() if output_directory is not None else idf.parent
    output_directory.mkdir(parents=True, exist_ok=True)
    output_prefix = output_prefix if output_prefix is not None else idf.stem

    folder = _GIVEN_RUN_FOLDER or _new_run_folder(output_directory)
    working_directory, left = os.getcwd(), ''
    try:
        # Each simulation runs in its own folder (ExpandObjects and ReadVarsESO write files with fixed names
        # there), and then its output files are moved to the output directory
        model_file, run_folder = Path(folder) / 'model' / 'in.idf', Path(folder) / 'output'
        for path in (model_file.parent, run_folder):
            path.mkdir()
        # EnergyPlus would not find there the files of the relative paths of the model: they are those that it finds for
        # the IDF file
        folders = (working_directory, idf.parent)
        missing_files = missing_files_message(model, folders)
        absolute_schedule_files(model, folders, copies=model_file.parent, run_folder=run_folder)
        with units_from_table(idf_writer):
            model.saveas(str(model_file))
        run_prefix = _run_prefix(run_folder, output_prefix)
        args = ['-d', path_from(run_folder, run_folder), '-p', run_prefix, '-s', output_suffix]
        if readvars:
            args.append('-r')
        if expand_objects:
            args.append('-x')
        if annual:
            args.append('-a')
        if design_day:
            args.append('-D')
        if epw is not None:
            weather_file = file_to_open(Path(epw).resolve(), model_file.with_name('weather.epw'))
            args += ['-w', path_from(weather_file, run_folder)]
        args.append(path_from(model_file, run_folder))
        with _ctrl_c_stops(controller) as interruptible:
            state = api.state_manager.new_state()
            try:
                if not verbose and hasattr(api.runtime, 'set_console_output_status'):
                    api.runtime.set_console_output_status(state, False)
                controller.register(api, state, each_time_step=interruptible)
                # Some programs of EnergyPlus also write files with fixed names in the working directory, from which it
                # gets the paths that it does not open otherwise
                os.chdir(run_folder)
                exit_code = api.runtime.run_energyplus(state, args)
            finally:
                os.chdir(working_directory)
                api.state_manager.delete_state(state)
            error = controller.error
            if error is not None and not isinstance(error, (Exception, SystemExit)):
                # Interrupted (Ctrl+C, the window that is closed): its files are not complete, and those of a simulation
                # of before stay as they are
                raise error
            failed = error is not None or exit_code != 0
            [csv_file, *_] = csv_output_names(run_prefix, output_suffix)
            wrote_csv = (run_folder / csv_file).is_file() if readvars and not failed else None
            with _PUTTING_FILES:
                left = _move_outputs(run_folder, output_directory, output_prefix, output_suffix, failed)
        if controller.error is not error:
            # Interrupted while its files were put in their folder, where all of them are now, but for those that are
            # told here
            raise KeyboardInterrupt(left)
    finally:
        if _GIVEN_RUN_FOLDER is None and not left:
            remove_files_in_use([folder])
    finish_hooks([*before_programs, *after_programs])

    result = SimulationResult(str(idf), None if epw is None else str(Path(epw).resolve()), str(output_directory),
                              output_prefix, exit_code, controller.environments, output_suffix=output_suffix,
                              wrote_csv=wrote_csv, files_left_in=os.path.realpath(run_folder) if left else None)
    if wrote_csv is False:
        from accim.run._simulations import MissingCsvWarning, missing_csv_message

        warnings.warn(missing_csv_message([output_prefix], 1), MissingCsvWarning, stacklevel=find_stack_level())
    if error is not None:
        result.error = f'{type(error).__name__}: {error}' + (f'\n{left}' if left else '')
        if raise_errors:
            raise RuntimeError(f'The EMS programs of {idf.name} failed in the Python API backend: '
                               f'{result.error}') from error
    elif exit_code != 0:
        result.error = (f'EnergyPlus ended with exit code {exit_code}; see {result.err_file}'
                        + (f'. {missing_files}' if missing_files else '') + (f'\n{left}' if left else ''))
        if raise_errors:
            raise RuntimeError(f'The simulation of {idf.name} failed: {result.error}')
    elif left:
        result.error = left
        if raise_errors:
            raise RuntimeError(f'The simulation of {idf.name} ended, but {left[0].lower()}{left[1:]}')
    return result


@contextlib.contextmanager
def _ctrl_c_stops(controller: ErlController) -> Iterator[bool]:
    """While EnergyPlus runs in the main thread, and while its files are put in their folder, the first Ctrl+C (SIGINT)
    stops the simulation (:meth:`ErlController.interrupt`), and :func:`run_simulation` raises the ``KeyboardInterrupt``
    afterwards. With the handler of Python, it would be raised when a callback of EnergyPlus begins, where ``ctypes``
    ignores it. The next ones have that handler again.

    Only for a signal that has the handler of Python: another one (that of the program that runs accim, or that of a
    cell of a notebook with ``await``) stays as it is.

    :return: Whether Ctrl+C stops the simulation.
    """
    def handler(number, frame):
        signal.signal(number, signal.default_int_handler)
        controller.interrupt()

    handled = signal.getsignal(signal.SIGINT) is signal.default_int_handler
    if handled:
        try:
            signal.signal(signal.SIGINT, handler)
        except ValueError:
            # Not in the main thread, which is the one that handles the signals
            handled = False
    try:
        yield handled
    finally:
        if handled and signal.getsignal(signal.SIGINT) is handler:
            signal.signal(signal.SIGINT, signal.default_int_handler)


def _new_run_folder(output_directory: Path) -> str:
    """A new folder where a simulation runs, in that of the temporary files or, if it cannot run there, in that of its
    results (:func:`accim.energyplus.folder_of_runs`)."""
    return tempfile.mkdtemp(prefix='accim_api_', dir=folder_of_runs([tempfile.gettempdir(), output_directory]))


def _run_prefix(run_folder: Path, prefix: str) -> str:
    """The prefix with which EnergyPlus writes the output files of a simulation in the folder where it runs: the one
    asked for, if it can (:func:`accim.energyplus.cannot_write`)."""
    return RUN_PREFIX if cannot_write(os.path.join(run_folder, prefix)) else prefix


def _move_outputs(run_folder: Path, output_directory: Path, prefix: str, suffix: str, failed: bool) -> str:
    """Move the output files of a simulation to its output folder, with the prefix asked for. If it failed, its CSV
    files, which can be incomplete, are not moved, and those of a simulation of before are removed: they would be read
    as its results.

    :return: The files that could not be moved, and where they are; '' if there are none
        (:func:`accim.energyplus.put_output_files`).
    """
    not_moved = put_output_files(run_folder, _run_prefix(run_folder, prefix), output_directory, prefix, failed,
                                 suffix=suffix)
    if failed:
        left = remove_results(output_directory / name for name in csv_output_names(prefix, suffix))
        if left:
            warnings.warn(f'The simulation {prefix} failed, and these CSV files, which are not its results, could not '
                          f'be removed: {", ".join(left)}', RuntimeWarning, stacklevel=find_stack_level())
    return not_moved


def kept_hooks(idf: PathLike) -> List[Hook]:
    """The hook of the setpoints that the model of an IDF file keeps (since accim 1.2.0,
    :func:`accim.sim.comfort_hooks.hook_from_file`), in a list; an empty one for a model that keeps none. The file is
    read as text first (:func:`keeps_a_hook`), so the modules of the hooks are only imported for the models that keep
    one.

    :param idf: The path of the IDF file.
    """
    if not keeps_a_hook(idf):
        return []
    from accim.sim.comfort_hooks import hook_from_file

    hook = hook_from_file(idf)
    return [] if hook is None else [hook]


def keeps_a_hook(idf: PathLike) -> bool:
    """True if the model of an IDF file keeps the arguments of the hook of its setpoints
    (:func:`accim.sim.ems.hook_arguments.hook_arguments_of_file`: the text of the file, without eppy)."""
    from accim.sim.ems.hook_arguments import hook_arguments_of_file

    return bool(hook_arguments_of_file(idf))


def warn_without_setpoint_hook(idfs: Iterable[PathLike], before_programs: Sequence[Hook]) -> None:
    """Warn (:class:`accim.sim.ems.hook_setpoints.MissingHookWarning`) of the models prepared for the setpoints of a
    hook (those of :func:`accim.sim.comfort_hooks.apply_athb_setpoints`, ``apply_pmv_hook_setpoints``,
    ``apply_set_setpoints`` and ``apply_sun2026_setpoints``, with the programs ``ApplyHookSetpoints_<zone>``) that are
    simulated without a hook before their EMS programs: they run with the setpoints of the comfort standard of their
    zones, and the outputs of the hook are 0 (finding A4 of the self-audit of 2026-11-11, decided on 2026-11-12). The
    zones with the fallback of the EMS of the setpoints of the SET (:mod:`accim.sim.ems.set_feedback`) need no hook: a
    model all of whose prepared zones have it is not named.

    :param idfs: The paths of the IDF files.
    :param before_programs: The hooks that run before the EMS programs of their simulations.
    """
    if before_programs:
        return
    from accim.sim.ems.hook_setpoints import MissingHookWarning, hook_zones_of_file, missing_hook_message
    from accim.sim.ems.set_feedback import feedback_zones_of_file, zones_needing_a_hook

    # The zones with the fallback of the EMS of the setpoints of the SET do not need the hook
    # (accim.sim.ems.set_feedback)
    prepared = [Path(idf).name for idf in idfs
                if zones_needing_a_hook(hook_zones_of_file(idf), feedback_zones_of_file(idf))]
    if prepared:
        warnings.warn(missing_hook_message(prepared, 'api'), MissingHookWarning, stacklevel=find_stack_level())


def _output_files(job: Tuple[str, Optional[str], Mapping]) -> Tuple[str, str]:
    """The prefix and the folder of the output files of a simulation of :func:`run_simulations`."""
    idf, _, kwargs = job
    return str(kwargs.get('output_prefix') or Path(idf).stem), str(kwargs.get('output_directory') or Path(idf).parent)


def _run_job(job: Tuple[str, Optional[str], Mapping]) -> SimulationResult:
    from accim.run._simulations import MissingCsvWarning
    from accim.sim.ems.hook_setpoints import MissingHookWarning

    idf, epw, kwargs = job
    try:
        with warnings.catch_warnings():
            # run_simulations warns of the models without their hook, and of the simulations without their CSV files,
            # once for all of them
            warnings.simplefilter('ignore', MissingHookWarning)
            warnings.simplefilter('ignore', MissingCsvWarning)
            return run_simulation(idf, epw, raise_errors=False, **kwargs)
    except Exception as error:  # noqa: BLE001 (the error is returned with the result)
        prefix, directory = _output_files(job)
        suffix = str(kwargs.get('output_suffix') or 'C')
        # As in _move_outputs: those of a simulation of before are not the results of this one
        remove_results(os.path.join(directory, name) for name in csv_output_names(prefix, suffix))
        return SimulationResult(str(idf), epw, directory, prefix, -1, error=f'{type(error).__name__}: {error}',
                                output_suffix=suffix)


def _start_process(folder: str) -> None:
    """Prepare the process of a simulation: it runs in the folder given, where an empty file tells the process that
    waits for it that it has begun. It ends if that process asks it to, with another file, or if it is killed (a
    notebook whose kernel is restarted, for instance), as those of the EMS backend do
    (:mod:`accim.run._process_tree`): it would wait for ever."""
    global _GIVEN_RUN_FOLDER
    _GIVEN_RUN_FOLDER = folder
    (Path(folder) / 'started').touch()
    threading.Thread(target=_end_with_parent, args=(Path(folder) / 'stopped',), daemon=True).start()


def _end_with_parent(asked: Path) -> None:
    """End this process when its parent ends or makes a file, but not while the files of the simulation are put in
    their folder: some of them would be of this simulation, and the others of one of before."""
    parent = multiprocessing.parent_process()
    if parent is not None:
        while parent.is_alive() and not asked.exists():
            parent.join(_WAIT)
        with _PUTTING_FILES:
            os._exit(1)


def _run_job_in_new_process(job: Tuple[str, Optional[str], Mapping], stopped: threading.Event) -> SimulationResult:
    """Run a simulation in a process of its own, since a process can only load the API of one EnergyPlus version, and
    an error inside the library of EnergyPlus can end the process. The files that it has written then, but for the CSV
    files, are moved to the output folder.

    :param stopped: Set when the call of :func:`run_simulations` stops before its simulations end (Ctrl+C, the window
        that is closed): the process is asked to end. The files of a process that ends without a result after it are not
        moved: they are not complete, and those of a simulation of before stay as they are.
    :raises RuntimeError: If the process ends before it begins the simulation, as it does when it cannot import the
        script that started it.
    """
    idf, epw, kwargs = job
    prefix, directory = _output_files(job)
    output_directory, suffix = Path(directory).resolve(), str(kwargs.get('output_suffix') or 'C')
    result = SimulationResult(idf, epw, str(output_directory), prefix, -1, output_suffix=suffix)
    try:
        output_directory.mkdir(parents=True, exist_ok=True)
        folder = _new_run_folder(output_directory)
    except OSError as error:
        result.error = f'{type(error).__name__}: {error}'
        return result
    left = ''
    try:
        executor = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn'),
                                       initializer=_start_process, initargs=(folder,))
        with executor:
            try:
                running = executor.submit(_run_job, job)
                while not wait([running], timeout=_WAIT).done:
                    if stopped.is_set():
                        # The simulation would go on to its end (Ctrl+C in a notebook only reaches the process of its
                        # kernel)
                        (Path(folder) / 'stopped').touch()
                ended = running.result()
                left = ended.files_left_in or ''
                return ended
            except BrokenProcessPool as error:
                if not os.path.exists(os.path.join(folder, 'started')):
                    raise RuntimeError('The process of a simulation ended before the simulation, when it imported the '
                                       f'script (its error is above). {_MAIN_GUARD}') from error
        if stopped.is_set():
            result.error = 'The simulations have been interrupted.'
            return result
        run_folder = Path(folder) / 'output'
        left = _move_outputs(run_folder, output_directory, prefix, suffix, failed=True)
    finally:
        if not left:
            remove_files_in_use([folder])
    result.error = ('The process of the simulation ended without a result: EnergyPlus or a hook stopped it, or a hook '
                    'could not be imported in it (its error, if any, is above)')
    if os.path.isfile(result.err_file):
        result.error += f'; see {result.err_file}'
    if left:
        result.error, result.files_left_in = f'{result.error}\n{left}', os.path.realpath(run_folder)
    return result


def run_simulations(
    jobs: Iterable[Union[Tuple[PathLike, Optional[PathLike]], Tuple[PathLike, Optional[PathLike], Mapping]]],
    processes: int = 2,
    **kwargs,
) -> List[SimulationResult]:
    """Run simulations with the Python API of EnergyPlus, each one in its own process.

    Each process imports the script that calls this function, so the call must be under
    ``if __name__ == '__main__':``, unless ``processes`` is 0. A simulation whose process ends without a result does
    not stop the others. If the call is interrupted (Ctrl+C, or the interruption of a notebook), the simulations in
    course end, and their files are not put in their output folders, where those of a simulation of before stay as they
    are.

    :param jobs: (IDF, EPW) or (IDF, EPW, arguments of :func:`run_simulation`) of each simulation. The output files have
        the name of the IDF by default, so the simulations of one IDF with several EPWs need an ``output_prefix`` or an
        ``output_directory`` each: a warning names those with the same files, since only the last one would keep its
        results.
    :param processes: The number of simulations that run at the same time, each one in a new process; 0 runs them one
        after the other in the current process, without multiprocessing (for the environments that do not allow its
        pipes, for instance). In the current process, all the models must be of the same EnergyPlus version (a process
        loads the library of the API of one version, and eppy the IDD of one version), and the library of the API
        stays loaded: the hooks with a method ``prepare()`` (:func:`prepare_hooks`, such as the hook of the SET with
        ``method='bisection'``) must get it called before any library of the API is loaded in the process. Ctrl+C stops
        the simulation in course as :func:`run_simulation` says.
    :param kwargs: Arguments of :func:`run_simulation` for all the simulations (the hooks must be functions
        defined at the top level of a module, so that they can be sent to the processes; ``idf_writer`` is how their
        processes write the copies of the models; with ``kept_hook=True``, each model runs with the hook of the
        setpoints that it keeps, made in the process of its simulation). The models prepared for the setpoints of a
        hook that get none before their EMS programs (``before_programs``, or the hook that they keep with
        ``kept_hook``) are simulated without them, with one warning for all of them
        (:func:`warn_without_setpoint_hook`). In the current process (``processes=0``), the hooks that the models
        keep are all made before the first simulation, which loads the library of the API.
    :return: The results, in the order of the jobs. The simulations that fail have an ``error``.
    :raises ValueError: If ``processes`` is negative.
    :raises RuntimeError: If the processes cannot import the script that calls this function, which has the call
        without ``if __name__ == '__main__':``.
    """
    if isinstance(processes, bool) or not isinstance(processes, int) or processes < 0:
        raise ValueError(f'processes must be an integer: the number of simulations that run at the same time, or 0 to '
                         f'run them in the current process, not {processes!r}.')
    check_main_guard()
    prepared = []
    for job in jobs:
        idf, epw = str(job[0]), (None if job[1] is None else str(job[1]))
        arguments = dict(kwargs)
        if len(job) > 2:
            arguments.update(job[2])
        prepared.append((idf, epw, arguments))
    if not prepared:
        return []
    from accim.run._simulations import same_files_message

    same_files = []
    for job in prepared:
        prefix, directory = _output_files(job)
        same_files.append((os.path.join(os.path.abspath(directory), prefix), *job[:2]))
    message = same_files_message(same_files)
    if message:
        warnings.warn(message, RuntimeWarning, stacklevel=find_stack_level())
    # The models prepared for the setpoints of a hook that get none before their EMS programs (finding A4 of the
    # self-audit of 2026-11-11), neither given nor that which they keep: one warning for all of them
    warn_without_setpoint_hook([idf for idf, _, arguments in prepared if not arguments.get('before_programs')
                                and not (arguments.get('kept_hook') and keeps_a_hook(idf))], ())
    if processes == 0:
        # The hooks that the models keep, all of them before the first simulation loads the library of the API of
        # EnergyPlus in this process (see prepare_hooks): each one once for each IDF file
        made: Dict[str, Optional[List[Hook]]] = {}
        for idf, _, arguments in prepared:
            if not arguments.get('kept_hook'):
                continue
            if idf not in made:
                try:
                    made[idf] = kept_hooks(idf)
                except Exception:  # noqa: BLE001 (run_simulation raises it again: the error of that simulation)
                    made[idf] = None
            if made[idf] is not None:
                arguments['kept_hook'] = False
                arguments['before_programs'] = [*made[idf], *arguments.get('before_programs', ())]
        prepare_hooks([hook for hooks in made.values() for hook in hooks or ()])
        results = [_run_job(job) for job in prepared]
    else:
        # Each thread waits for the process of a simulation
        stopped = threading.Event()
        results = []
        with ThreadPoolExecutor(max_workers=processes) as threads:
            try:
                futures = [threads.submit(_run_job_in_new_process, job, stopped) for job in prepared]
                for future in futures:
                    # An interruption is only raised between two waits, not during one
                    while not wait([future], timeout=_WAIT).done:
                        pass
                    results.append(future.result())
            except BaseException:
                stopped.set()
                threads.shutdown(wait=False, cancel_futures=True)
                raise
    failed = [r for r in results if not r.success]
    if failed:
        warnings.warn(f'{len(failed)} of {len(results)} simulations failed: '
                      + '; '.join(f'{Path(r.idf).name}: {r.error}' for r in failed[:5]), RuntimeWarning,
                      stacklevel=find_stack_level())
    without_csv = [r.output_prefix for r in results if r.success and r.wrote_csv is False]
    if without_csv:
        from accim.run._simulations import MissingCsvWarning, missing_csv_message

        warnings.warn(missing_csv_message(without_csv, len(results)), MissingCsvWarning, stacklevel=find_stack_level())
    return results
