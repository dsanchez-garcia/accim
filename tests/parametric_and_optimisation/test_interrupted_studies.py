"""Tests for the studies that the user interrupts: their simulations end with them, and they do not wait for them
(:mod:`accim._interruption`).

The interruption is that of the kernel of a notebook on Windows, ``_thread.interrupt_main()``, which Python does not see
while it waits without a time limit. EnergyPlus is a small program that writes in a file of the folder of its results
for a minute, and besos runs it, with the patches of accim.
"""
import _thread
import multiprocessing
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation import patches
from accim.parametric_and_optimisation.optimisation_progress import current_evaluation

# After accim, which makes besos importable in the recent versions of Python
import besos.eplus_funcs as eplus_funcs
from besos.evaluator import AbstractEvaluator

from .test_failed_simulations import _optimisation, _session, _without_excel  # noqa: F401 (a fixture of every test)

#: The path of the program in the place of EnergyPlus, which takes its arguments: the sixth one is the folder of the
#: results
PROGRAM = 'ACCIM_TEST_ENERGYPLUS'
CODE = {'nt': '@echo off\nfor /L %%n in (1,1,60) do (echo x>>"%~6\\beat" & ping -n 2 127.0.0.1 >nul)\n',
        'posix': '#!/bin/sh\nfor n in $(seq 60); do echo x >> "$6/beat"; sleep 1; done\n'}
#: Whether the first simulation fails, once another one runs
FAILS = 'ACCIM_TEST_FIRST_FAILS'
#: More than an interruption takes, also in a computer that is busy, and less than the program (s)
SOON = 30


def _running(folder):
    """What the programs of the simulations of a study have written."""
    return {path: path.stat().st_size for path in Path(folder).glob('x*/beat')}


def _wait_for(folder, simulations):
    limit = time.monotonic() + 120
    while len(_running(folder)) < simulations:
        assert time.monotonic() < limit, 'the simulations did not start'
        time.sleep(0.05)


def _simulate(folder, x):
    """A simulation of besos in the process of the study, or in one of its own, whose EnergyPlus is that program."""
    if multiprocessing.parent_process() is not None:
        eplus_funcs.get_ep_path = _program
    if x == 0 and os.environ.get(FAILS):
        _wait_for(folder, 1)
        raise ValueError('EnergyPlus stopped with x=0')
    patches._ensure_run_energyplus_copies_in_idf()
    out_dir = Path(folder, f'x{x}')
    out_dir.mkdir()
    (out_dir / 'model.idf').write_text('Version,25.1;\n')
    eplus_funcs.run_energyplus(out_dir / 'model.idf', out_dir=out_dir, epw='site.epw')


def _program(version, ep_path=None):
    return os.environ[PROGRAM], os.path.dirname(os.environ[PROGRAM])


def _worker(*args, **kwargs):
    _simulate(args[4], args[10]['x'])


class _Evaluator(AbstractEvaluator):
    def __init__(self, problem, out_dir):
        super().__init__(problem)
        self.out_dir, self.folder = os.path.join(out_dir, 'BESOS_Output'), out_dir
        self._building = None

    def eval_single(self, values, keep_dirs=False, **kwargs):
        _simulate(self.folder, current_evaluation())


def _run_parametric(monkeypatch, folder, processes, **kwargs):
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _worker)
    _session(list(range(5))).run_parametric_simulation(out_dir=folder, processes=processes, **kwargs)


def _run_optimisation(monkeypatch, folder, processes, **kwargs):
    study = _optimisation(monkeypatch, {'A.epw': 2.0})
    monkeypatch.setattr(main_module.OptimisationSimulation, 'set_evaluator',
                        lambda self, epw, out_dir, building=None: _Evaluator(self.problem, out_dir))
    study.run_optimisation(out_dir=folder, evaluations=5, population_size=5, processes=processes, **kwargs)


@pytest.fixture
def energyplus(tmp_path, monkeypatch):
    path = tmp_path / ('energyplus.bat' if os.name == 'nt' else 'energyplus.sh')
    path.write_text(CODE[os.name])
    path.chmod(0o755)
    monkeypatch.setenv(PROGRAM, str(path))
    monkeypatch.setattr(eplus_funcs, 'get_ep_path', _program)


def _assert_ended(folder, most):
    """No program writes more, and there is one for each simulation that had begun."""
    time.sleep(1.5)
    running = _running(folder)
    time.sleep(2.5)
    assert _running(folder) == running and 0 < len(running) <= most


@pytest.mark.parametrize('processes', [1, 2])
@pytest.mark.parametrize('run', [_run_parametric, _run_optimisation])
def test_an_interruption_ends_the_simulations_of_a_study(tmp_path, monkeypatch, energyplus, run, processes):
    # Until 2027-01-01, the study waited for the simulation in course; with several processes, for all those of the
    # batch (the whole study, by default) or those in course of the generation
    interrupted = []

    def interrupt():
        _wait_for(tmp_path, processes)
        interrupted.append(time.monotonic())
        _thread.interrupt_main()

    threading.Thread(target=interrupt, daemon=True).start()
    with pytest.raises(KeyboardInterrupt):
        run(monkeypatch, str(tmp_path), processes)
    assert time.monotonic() - interrupted[0] < SOON
    _assert_ended(tmp_path, processes)


@pytest.mark.parametrize('run', [_run_parametric, _run_optimisation])
def test_the_first_failure_ends_the_simulations_of_a_study(tmp_path, monkeypatch, energyplus, run):
    # Until 2027-01-01, a parametric simulation raised the error and simulated all the others in the background, and an
    # optimisation waited for those in course
    monkeypatch.setenv(FAILS, 'yes')
    start = time.monotonic()
    with pytest.raises(ValueError, match='EnergyPlus stopped with x=0'):
        run(monkeypatch, str(tmp_path), 2, stop_at_first_failure=True)
    assert time.monotonic() - start < 120 + SOON
    # The process of the one that fails begins another one before it knows that the study ends
    _assert_ended(tmp_path, 2)


def test_besos_runs_energyplus_with_the_command_and_the_output_of_before(tmp_path, monkeypatch, energyplus):
    calls = []
    monkeypatch.setattr('accim._interruption.run', lambda command, **options: calls.append((command, options)))
    (tmp_path / 'model.idf').write_text('Version,25.1;\n')
    for mode in ('Silent', 'Verbose'):
        eplus_funcs.run_energyplus(tmp_path / 'model.idf', out_dir=tmp_path / 'out', epw='site.epw', stdout_mode=mode)

    program = os.environ[PROGRAM]
    for (command, options), output in zip(calls, ({'stdout': subprocess.DEVNULL}, {})):
        assert list(map(str, command)) == [
            program, '--idd', str(tmp_path / 'Energy+.idd'), '--weather', 'site.epw',
            '--output-directory', str(tmp_path / 'out'), str(tmp_path / 'model.idf')]
        if os.name == 'nt':
            # Without the shell, whose end leaves EnergyPlus running, and with the window hidden, as the shell hides it
            shown = options.pop('startupinfo')
            assert (shown.dwFlags, shown.wShowWindow) == (subprocess.STARTF_USESHOWWINDOW, subprocess.SW_HIDE)
        assert options == {'check': True, **output}
    assert len(calls) == 2
    # The rest is that of the module of Python
    assert eplus_funcs.subprocess.Popen is subprocess.Popen and eplus_funcs.subprocess.PIPE is subprocess.PIPE
