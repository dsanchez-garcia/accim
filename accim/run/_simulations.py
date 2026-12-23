# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The simulations of :func:`accim.run.run_ep` with the EMS of EnergyPlus: EnergyPlus runs as a subprocess for each
one, and threads of this process start the subprocesses and wait for them. No other Python process is started, so the
scripts that call run_ep need no ``if __name__ == '__main__':``."""

import os
import platform
import re
import tempfile
import warnings
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Mapping, Optional, Sequence, Tuple

from eppy.runner.run_functions import EnergyPlusRunError

from accim.energyplus import remove_files_in_use
from accim.run._process_tree import ProcessTrees

__all__ = ['MissingCsvWarning', 'Simulation', 'SimulationsFailed', 'energyplus_command', 'missing_csv_message',
           'number_of_processes', 'run_all']

#: The last characters of the .err file (or of the output of EnergyPlus) of a simulation in the error of run_ep, and
#: those from its first severe error
ERROR_TAIL = 1500
_SEVERE = re.compile(r'\*\*\s*(?:Severe|Fatal)\s*\*\*')
#: The simulations whose .err file is shown in the error of run_ep; the others are only named
ERRORS_SHOWN = 5
#: The seconds between two looks at the simulations that run. A wait without an end cannot be interrupted with Ctrl+C
#: on Windows
_WAIT = 1.0


class SimulationsFailed(EnergyPlusRunError, RuntimeError):
    """Simulations that failed. It is also the error of eppy for a simulation that fails, for the code that catches
    that one."""


class MissingCsvWarning(UserWarning):
    """Simulations that ended without errors and without the CSV file of their outputs."""


@dataclass
class Simulation:
    """A simulation ready to run.

    :ivar name: The name of the simulation, that of its output files.
    :ivar command: The command line of EnergyPlus.
    :ivar folder: The folder where EnergyPlus runs, of this simulation only: ExpandObjects and ReadVarsESO write
        files with fixed names there.
    :ivar err_file: The .err file that EnergyPlus writes.
    :ivar error: The error that prevents the simulation (its model could not be prepared), if any.
    :ivar csv_file: The CSV file of the outputs that ReadVarsESO writes, if it is asked for.
    :ivar wrote_csv: Once it has run, whether that file was written; None if it is not known.
    :ivar csv_files: The CSV files that it can write, which are removed if it fails.
    """

    name: str
    command: Sequence[str] = ()
    folder: str = ''
    err_file: str = ''
    error: Optional[str] = None
    csv_file: str = ''
    wrote_csv: Optional[bool] = None
    csv_files: Sequence[str] = ()


def energyplus_command(folder: Path, idf: str, epw: str, options: Mapping) -> List[str]:
    """The command line of EnergyPlus.

    :param folder: The folder of the EnergyPlus installation.
    :param idf: The path of the IDF file to simulate.
    :param epw: The path of the EPW file.
    :param options: Those of :func:`accim.run.run.make_eplaunch_options`.
    """
    program = Path(folder) / ('energyplus.exe' if platform.system() == 'Windows' else 'energyplus')
    command = [str(program), '--weather', os.path.abspath(epw),
               '--output-directory', os.path.abspath(options['output_directory']),
               '--output-prefix', options['output_prefix'], '--output-suffix', options['output_suffix']]
    if options.get('expandobjects'):
        command.append('--expandobjects')
    if options.get('readvars'):
        command.append('--readvars')
    return command + [os.path.abspath(idf)]


def number_of_processes(processes: int) -> int:
    """The simulations that run at the same time: ``processes``, or, if it is negative, the number of CPUs less that
    number (at least one)."""
    return processes if processes >= 0 else max(1, (os.cpu_count() or 1) + processes)


def missing_csv_message(names: Sequence[str], total: int) -> str:
    """The warning for the simulations that ended without errors and without the CSV file of their outputs, which
    EnergyPlus does not report.

    :param names: Their names.
    :param total: The number of simulations that ran.
    """
    shown = ', '.join(names[:ERRORS_SHOWN])
    if len(names) > ERRORS_SHOWN:
        shown += f' and {len(names) - ERRORS_SHOWN} more'
    return (f'{len(names)} of {total} simulations ended without errors but wrote no CSV file of their outputs: '
            f'{shown}. EnergyPlus leaves the CSV file to its program ReadVarsESO, which writes none when the model has '
            f'no outputs, and which cannot open files whose path has characters that are not ASCII (an accent, for '
            f'instance): run the simulations in a working folder without them, and with names of the IDF and EPW files '
            f'without them.')


def _state(path: str) -> Optional[Tuple[int, int]]:
    """What tells whether a file has been written again; None without it."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_mtime_ns, status.st_size


def _errors(text: str) -> str:
    """The end of an .err file, with its first severe error, which can be the cause of the others."""
    text = text.strip()
    first = _SEVERE.search(text)
    start = first.start() if first else len(text)
    if len(text) - start <= 2 * ERROR_TAIL:
        return text[min(start, max(0, len(text) - ERROR_TAIL)):]
    return f'{text[start:start + ERROR_TAIL]}\n[...]\n{text[-ERROR_TAIL:]}'


def _run(simulation: Simulation, trees: ProcessTrees) -> Optional[str]:
    """Run a simulation, and return its error, or None if EnergyPlus ends without a fatal error."""
    if simulation.error is not None:
        return simulation.error
    before = _state(simulation.err_file)
    csv_before = _state(simulation.csv_file) if simulation.csv_file else None
    try:
        with tempfile.TemporaryFile(dir=simulation.folder) as output:
            code = trees.run(simulation.command, simulation.folder, output)
            output.seek(0)
            text, source = output.read().decode('utf-8', 'replace'), 'its output'
    except InterruptedError:
        raise
    except OSError as error:
        return f'EnergyPlus could not be run: {error}'
    if code == 0:
        if simulation.csv_file:
            simulation.wrote_csv = _state(simulation.csv_file) not in (None, csv_before)
        return None
    # An .err file of a simulation of before says nothing of this one
    if _state(simulation.err_file) not in (None, before):
        try:
            text = Path(simulation.err_file).read_text(encoding='utf-8', errors='replace')
            source = simulation.err_file
        except OSError:
            pass
    return f'EnergyPlus ended with exit code {code}. The end of {source}:\n{_errors(text)}'


def _run_and_clean(simulation: Simulation, trees: ProcessTrees) -> Optional[str]:
    """Run a simulation. If it fails, there are no CSV files with the names of its results: those of a simulation of
    before, or one that is not complete, would be read as its results."""
    try:
        error = _run(simulation, trees)
    except InterruptedError as interruption:
        return f'It was not run: {interruption}'
    if error is not None:
        left = remove_files_in_use(simulation.csv_files)
        if left:
            error += f'\nThese files are not results of this simulation, and could not be removed: {", ".join(left)}'
    return error


def run_all(simulations: Iterable[Simulation], total: int, processes: int) -> None:
    """Run simulations, printing a line when each one ends. A simulation that fails does not stop the others.

    :param simulations: The simulations. An iterator prepares each one, in this thread, while those before it run.
    :param total: Their number.
    :param processes: How many run at the same time (:func:`number_of_processes`); 0 for one after the other.
    :raises SimulationsFailed: When all have ended, if any failed: the names of those that failed, with the first
        severe error and the end of the .err file of the first ones.
    """
    failed: List[Tuple[str, str]] = []
    without_csv: List[str] = []
    ended = 0

    def finished(simulation: Simulation, error: Optional[str]) -> None:
        nonlocal ended
        ended += 1
        state = 'ended'
        if error is not None:
            failed.append((simulation.name, error))
            state = 'FAILED'
        elif simulation.wrote_csv is False:
            without_csv.append(simulation.name)
            state = 'ended WITHOUT A CSV FILE'
        print(f'Simulation {ended} of {total} {state}: {simulation.name}', flush=True)

    workers = max(1, number_of_processes(processes))
    trees = ProcessTrees()
    try:
        # The simulations run in other threads also one after the other, since the main one could not be interrupted
        # while it waits for a subprocess
        with ThreadPoolExecutor(max_workers=workers) as pool:
            running = {}

            def collect(timeout: float) -> None:
                done, _ = wait(running, timeout=timeout, return_when=FIRST_COMPLETED)
                for future in done:
                    finished(running.pop(future), future.result())

            try:
                for simulation in simulations:
                    running[pool.submit(_run_and_clean, simulation, trees)] = simulation
                    collect(0)
                    # The copies of the models are written a few ahead, not all of them
                    while len(running) >= 2 * workers:
                        collect(_WAIT)
                while running:
                    collect(_WAIT)
            except BaseException:
                # The pool waits for its threads: without the subprocesses, they end
                trees.end()
                pool.shutdown(wait=False, cancel_futures=True)
                raise
    finally:
        trees.close()
    if without_csv:
        warnings.warn(missing_csv_message(without_csv, total), MissingCsvWarning, stacklevel=3)
    if failed:
        lines = [f'{len(failed)} of {total} simulations failed:']
        lines += [f'\n{name}: {error}' for name, error in failed[:ERRORS_SHOWN]]
        if len(failed) > ERRORS_SHOWN:
            lines.append('\nand ' + ', '.join(name for name, _ in failed[ERRORS_SHOWN:]))
        raise SimulationsFailed('\n'.join(lines))
