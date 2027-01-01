# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Simulations of the models that keep the arguments of their hooks (since accim 1.2.0: those of the setpoints of the
SET, of comfort standard 24, of the ATHB and of the PMV, :mod:`accim.sim.ems.hook_arguments`), with the backend of the
Python API of EnergyPlus:
:func:`run_kept_hook_simulation` makes the hook of a model from its IDF file
(:func:`accim.sim.comfort_hooks.hook_from_file`) and runs it before the EMS programs of its simulation, by default in a
new process.

The functions that simulate the models of other tools take a file and cannot take a hook: the parametric module
(:mod:`accim.parametric_and_optimisation`) simulates each model with BESOS, which writes it to a temporary file and
calls EnergyPlus; its models with the setpoints of a hook are simulated with this function instead
(:func:`accim.parametric_and_optimisation.patches._ensure_run_energyplus_runs_setpoint_hooks`). Each simulation has
its own process because:

- a process loads the library of the API of one EnergyPlus version, and eppy the IDD of one version
  (:func:`accim.sim.energyplus_api.run_simulation`);
- an error of EnergyPlus inside the library can end the process, and that of the simulation is not that of the study;
- the processes of a pool cannot start processes with ``multiprocessing`` on every platform, and the scripts of the
  users are not always guarded by ``if __name__ == '__main__'``: the new process is started with ``subprocess``, with
  the interpreter and the paths of the modules (``sys.path``) of the current one, and imports no script.

Each simulation takes some 9 s more than with the EMS of EnergyPlus whatever its length (the new process, importing
accim and pythermalcomfort, reading the model with eppy and making the hook, and reading it again and writing the copy
that the backend simulates, :func:`accim.sim.energyplus_api.run_simulation`), and more time for each simulated day,
since the EMS programs run in Python. Measured on 2026-12-10 with EnergyPlus 25.1 and the sample model of two zones
(hourly outputs; Python 3.14 on Windows): with the hook of the SET and its table, 11 to 12 s for two days of July and
61 to 64 s for a year, against 2.2 s and 34 s with the EMS of EnergyPlus; with the hook of comfort standard 24, which
calculates the SET by bisection in each timestep, 17 s and about 2 min (some 15 s of them whatever the length of the
simulation: most of its bisections in a short simulation are those of the design days of the sizing and of the warm-up
days). Until that day, when accim began to calculate the SET with the function of the two-node model of
pythermalcomfort (:func:`accim.sim.comfort_hooks.standard_effective_temperature`), those of comfort standard 24 took
50 s and 7 min 30 s. Those are the times with eppy 0.5.69 and with eppy 0.6.7, which writes that copy with the units
of its fields read from a table (the argument ``idf_writer``, :func:`accim.sim.accis.units_from_table`); with eppy
0.6.7 as it is (``idf_writer='eppy'``), each simulation takes 34 s more, those of writing the copy.
"""

import json
import os
import subprocess
import sys
import traceback
import warnings
from pathlib import Path
from typing import List, Optional, Sequence, Union

from accim._interruption import run as run_program
from accim._stack_level import find_stack_level
from accim.energyplus import csv_output_names, remove_files_in_use, remove_results
from accim.sim.energyplus_api import runner
from accim.sim.energyplus_api.runner import SimulationResult

__all__ = ['run_kept_hook_simulation']

PathLike = Union[str, os.PathLike]

#: The beginning of the line of the standard output of the process of a simulation with its result, as JSON
_RESULT_MARK = 'ACCIM_SIMULATION_RESULT '
#: The code of the new process: the paths of the modules of the process that starts it (as ``multiprocessing`` gives
#: them to the processes that it spawns), and then the simulation
_BOOTSTRAP = ('import json, sys; sys.path[:] = json.loads(sys.argv[1]); '
              'from accim.sim.energyplus_api.model_hooks import main; sys.exit(main(sys.argv[2:]))')
#: The arguments of run_simulation that the new process takes
_RUN_ARGUMENTS = ('output_directory', 'output_prefix', 'output_suffix', 'readvars', 'expand_objects', 'annual',
                  'design_day', 'verbose', 'idf_writer')
#: The last characters of the standard error of the process that the errors show
_ERROR_TAIL = 2000


def _run(idf: PathLike, epw: Optional[PathLike], **kwargs) -> SimulationResult:
    """Run the simulation of a model with the hook that it keeps, in this process."""
    from accim.sim.comfort_hooks import hook_from_file
    from accim.sim.energyplus_api.runner import run_simulation

    # The hook first: it calls pythermalcomfort (the table of the hook of the SET) before run_simulation loads the
    # library of the API of EnergyPlus
    hook = hook_from_file(idf)
    return run_simulation(idf, epw, before_programs=[] if hook is None else [hook], **kwargs)


def _result_payload(result: SimulationResult, caught: Sequence[warnings.WarningMessage]) -> dict:
    return {'idf': result.idf, 'epw': result.epw, 'output_directory': result.output_directory,
            'output_prefix': result.output_prefix, 'exit_code': result.exit_code,
            'environments': result.environments, 'error': result.error, 'output_suffix': result.output_suffix,
            'wrote_csv': result.wrote_csv, 'files_left_in': result.files_left_in,
            'warnings': [[item.category.__name__, str(item.message)] for item in caught]}


def main(argv: Optional[Sequence[str]] = None) -> int:
    """The simulation of the new process of :func:`run_kept_hook_simulation`: it takes its arguments as JSON
    (``{'idf': ..., 'epw': ..., 'run_folder': ..., and those of run_simulation}``), and prints the result, with the
    warnings of the simulation, as a line of JSON after :data:`_RESULT_MARK`. The errors of the simulation are in the
    result; the exit code is 0 unless the arguments cannot be read.
    """
    arguments = json.loads((sys.argv[1:] if argv is None else list(argv))[0])
    idf, epw = arguments.pop('idf'), arguments.pop('epw', None)
    runner._GIVEN_RUN_FOLDER = arguments.pop('run_folder', None)
    try:
        # The warnings that Python would show (each one once for each place), for the process that waits
        with warnings.catch_warnings(record=True) as caught:
            result = _run(idf, epw, raise_errors=False, **arguments)
        payload = _result_payload(result, caught)
    except Exception as error:  # noqa: BLE001 (the error is returned with the result)
        payload = {'idf': str(idf), 'epw': epw, 'exit_code': -1, 'error': f'{type(error).__name__}: {error}',
                   'traceback': traceback.format_exc(), 'warnings': []}
    finally:
        runner._GIVEN_RUN_FOLDER = None
    print(f'\n{_RESULT_MARK}{json.dumps(payload)}', flush=True)
    return 0


def _warning_category(name: str):
    """The category of a warning of the new process, by its name (UserWarning for those that are not known here)."""
    from accim.run._simulations import MissingCsvWarning
    from accim.sim.ems.hook_setpoints import MissingHookWarning

    categories = {category.__name__: category for category in (
        UserWarning, RuntimeWarning, DeprecationWarning, FutureWarning, MissingCsvWarning, MissingHookWarning)}
    return categories.get(name, UserWarning)


def _module_paths() -> List[str]:
    """The paths of the modules of this process for a new one: ``sys.path``, with the current folder instead of the
    empty path (the new process can be started from another folder)."""
    return [os.getcwd() if path == '' else path for path in sys.path]


def run_kept_hook_simulation(idf: PathLike, epw: Optional[PathLike] = None, new_process: bool = True,
                             raise_errors: bool = True, timeout: Optional[float] = None,
                             energyplus_dir: Optional[PathLike] = None, **kwargs) -> SimulationResult:
    """Run the simulation of a model with the backend of the Python API of EnergyPlus and the hook that the model
    keeps (since accim 1.2.0): the hook of the setpoints of the SET, of comfort standard 24, of the ATHB or of the PMV
    that :func:`accim.sim.comfort_hooks.hook_from_file` makes from the arguments kept in the IDF file
    (:func:`accim.sim.comfort_hooks.apply_set_setpoints`, ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` and
    ``apply_pmv_hook_setpoints`` write them, and :func:`accim.sim.comfort_hooks.modify_set_setpoints`,
    ``modify_athb_setpoints`` and ``modify_pmv_hook_setpoints`` change them), which runs before the EMS programs. A
    model that keeps none is simulated without a hook, as :func:`accim.sim.energyplus_api.run_simulation` does (with
    its warning, if the model is prepared for a hook).

    By default, the simulation runs in a new process (see the module), which this function starts with the Python
    interpreter and the paths of the modules of the current one, and waits for; the warnings of the simulation (such as
    those of the hours with a setpoint at a limit of the range of the bisection) are raised again in this process. The
    parametric module simulates so the models whose setpoints are those of a hook.

    :param idf: The path of the IDF file.
    :param epw: The path of the EPW (None to simulate the design days only).
    :param new_process: True (the default) to run the simulation in a new process; False to run it in this one (in
        which the library of the API of EnergyPlus stays loaded: see :func:`accim.sim.energyplus_api.run_simulations`).
    :param raise_errors: True to raise an error if the simulation fails; False to return it in the result.
    :param timeout: With ``new_process``, the seconds after which the process is ended and the simulation fails; None
        (the default) to wait for it.
    :param energyplus_dir: With ``new_process``, the folder of the EnergyPlus installation, if it is not in the default
        folder of its installer (the environment variable ``ACCIM_ENERGYPLUS_DIR`` of the new process); None to find
        it as :func:`accim.energyplus.find_energyplus` does.
    :param kwargs: The other arguments of :func:`accim.sim.energyplus_api.run_simulation`: ``output_directory``,
        ``output_prefix``, ``output_suffix``, ``readvars``, ``expand_objects``, ``annual``, ``design_day``,
        ``verbose`` and ``idf_writer`` (how eppy writes the copy of the model that EnergyPlus simulates, also in the
        new process: :func:`accim.sim.accis.units_from_table`), not the hooks, which are those of the model.
    :return: The result of the simulation.
    :raises RuntimeError: If the simulation fails and ``raise_errors`` is True.
    :raises ValueError: If an argument is not one of those above.
    """
    unknown = [name for name in kwargs if name not in _RUN_ARGUMENTS]
    if unknown:
        raise ValueError(f'run_kept_hook_simulation takes the arguments {", ".join(_RUN_ARGUMENTS)} of run_simulation, '
                         f'not {", ".join(unknown)} (the hook is that of the model).')
    if 'idf_writer' in kwargs:
        # Here, before the new process is started
        from accim.sim.accis import check_idf_writer

        check_idf_writer(kwargs['idf_writer'])
    if not new_process:
        return _run(idf, epw, raise_errors=raise_errors, **kwargs)
    idf = Path(idf).resolve()
    arguments = dict(kwargs, idf=str(idf), epw=None if epw is None else str(Path(epw).resolve()))
    if arguments.get('output_directory') is not None:
        arguments['output_directory'] = str(Path(arguments['output_directory']).resolve())
    environment = dict(os.environ)
    if energyplus_dir is not None:
        from accim.energyplus import ENERGYPLUS_DIR_VARIABLE

        environment[ENERGYPLUS_DIR_VARIABLE] = os.fspath(energyplus_dir)
    output_directory = str(arguments.get('output_directory') or idf.parent)
    output_prefix = str(arguments.get('output_prefix') or idf.stem)
    output_suffix = str(arguments.get('output_suffix') or 'C')
    payload = None
    try:
        # This process makes and removes the folder where the simulation runs: a process that is ended would leave it
        Path(output_directory).mkdir(parents=True, exist_ok=True)
        arguments['run_folder'] = runner._new_run_folder(Path(output_directory))
    except OSError:
        # The process of the simulation gives the error with its result
        pass
    command = [sys.executable, '-c', _BOOTSTRAP, json.dumps(_module_paths()), json.dumps(arguments)]
    try:
        # (an interruption ends it: since 2027-01-01, also in the notebooks on Windows with every version of Python)
        completed = run_program(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding='utf-8', errors='replace', timeout=timeout, env=environment,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        error = f'The process of the simulation did not end in {timeout} s, and was ended.'
    else:
        lines = completed.stdout.splitlines()
        for number in range(len(lines) - 1, -1, -1):
            if lines[number].startswith(_RESULT_MARK):
                payload = json.loads(lines.pop(number)[len(_RESULT_MARK):])
                break
        if arguments.get('verbose') and any(line.strip() for line in lines):
            # The messages of EnergyPlus of the new process
            print('\n'.join(lines).strip())
        tail = completed.stderr.strip()[-_ERROR_TAIL:]
        error = (f'The process of the simulation ended with exit code {completed.returncode} and without a result'
                 + (f': {tail}' if tail else '.'))
    finally:
        if 'run_folder' in arguments and not (payload or {}).get('files_left_in'):
            remove_files_in_use([arguments['run_folder']])
    if 'output_prefix' not in (payload or {}):
        # As those of run_simulation that fail: the CSV files of a simulation of before are not the results of this one
        remove_results(os.path.join(output_directory, name) for name in csv_output_names(output_prefix, output_suffix))
    if payload is None:
        result = SimulationResult(str(idf), arguments['epw'], output_directory, output_prefix, -1, error=error,
                                  output_suffix=output_suffix)
    else:
        for category, message in payload.get('warnings', ()):
            warnings.warn(message, _warning_category(category), stacklevel=find_stack_level())
        result = SimulationResult(payload.get('idf', str(idf)), payload.get('epw'),
                                  payload.get('output_directory', output_directory),
                                  payload.get('output_prefix', output_prefix), payload.get('exit_code', -1),
                                  payload.get('environments', 0), payload.get('error'),
                                  payload.get('output_suffix', output_suffix),
                                  payload.get('wrote_csv'), payload.get('files_left_in'))
    if raise_errors and not result.success:
        raise RuntimeError(f'The simulation of {idf.name} with the hook of the model failed: {result.error}')
    return result


if __name__ == '__main__':
    sys.exit(main())
