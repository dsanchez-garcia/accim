"""Tests for the interruption (Ctrl+C) of the simulations of the backend of the API of EnergyPlus
(:mod:`accim.sim.energyplus_api.runner`), without EnergyPlus: a small one runs C code between the callbacks, as its
library does, so that Python handles a signal that arrives meanwhile when the next callback begins, whose exceptions
``ctypes`` ignores. A test of ``test_run_unattended.py`` interrupts EnergyPlus itself.
"""
import _thread
import ctypes
import functools
import multiprocessing
import os
import signal
import tempfile
import threading
import time
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from types import SimpleNamespace

import pytest

import accim.energyplus
from accim.sim import accis
from accim.sim.energyplus_api import runner
from accim.sim.energyplus_api.idf import EmsDefinition

_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p)
_TIME_STEP = 'callback_begin_zone_timestep_before_init_heat_balance'
#: What a simulation does: the sizing, and an environment of four time steps
_MOMENTS = {'sizing': 'callback_end_zone_sizing', 'environment': 'callback_begin_new_environment',
            **dict.fromkeys(range(1, 5), _TIME_STEP)}
#: The model with EMS programs has them at the time steps
_PROGRAMS = {'programs': {'PROGRAM': ['set Value = 1']},
             'calling_managers': [('Manager', 'BEGINZONETIMESTEPBEFOREINITHEATBALANCE', ['PROGRAM'])]}


class _EnergyPlus:
    """The runtime of the API of an EnergyPlus whose first simulation gets a Ctrl+C at a moment, just before its
    callback, if there is one there."""

    def __init__(self, interrupted_at=None):
        self.interrupted_at = interrupted_at
        self.callbacks, self.calls, self.runs = {}, [], []

    def __getattr__(self, name):
        if not name.startswith('callback_'):
            raise AttributeError(name)
        return lambda state, function: self.callbacks.__setitem__(name, _CALLBACK(function))

    def stop_simulation(self, state):
        self.calls.clear()

    def run_energyplus(self, state, arguments):
        done = []
        for moment, name in _MOMENTS.items():
            if moment == self.interrupted_at and not self.runs:
                self.calls.append(functools.partial(_thread.interrupt_main))
            self.calls.append(functools.partial(done.append, moment))
            if name in self.callbacks:
                self.calls.append(functools.partial(self.callbacks[name], None))
        self.runs.append(done)
        # Without any code of Python but that of the callbacks. When they stop the simulation, the list ends
        list(map(functools.partial.__call__, self.calls))
        self.calls.clear()
        self.callbacks.clear()
        prefix = arguments[arguments.index('-p') + 1]
        for ending in ('.csv', '.err', '.eso'):
            Path(prefix + ending).write_text('new')
        return 0


@pytest.fixture
def simulate(tmp_path, monkeypatch):
    """Run the simulations of two models in the current process, with an ``_EnergyPlus``, in a folder with the files of
    those of before."""
    folder, temporary = tmp_path / 'run', tmp_path / 'temporary'
    for path in (folder, temporary):
        path.mkdir()
    for name in ('a', 'b'):
        (folder / f'{name}.idf').write_text('Version, 25.1;\n')
        for ending in ('.csv', '.err', '.eso'):
            (folder / f'{name}{ending}').write_text('of before')
    monkeypatch.chdir(folder)
    monkeypatch.setattr(tempfile, 'tempdir', str(temporary))
    model = SimpleNamespace(idfobjects={}, saveas=lambda path: Path(path).write_text(''))
    monkeypatch.setattr(accis, 'load_idf', lambda path, version=None: model)
    functions = SimpleNamespace(zoneTimeStep=lambda state: 1 / 6, numTimeStepsInHour=lambda state: 6)

    def run(energyplus, ems=(), **arguments):
        manager = SimpleNamespace(new_state=lambda: 1, delete_state=lambda state: None)
        api = SimpleNamespace(runtime=energyplus, exchange=SimpleNamespace(api=functions), state_manager=manager)
        monkeypatch.setattr(runner, 'load_energyplus_api', lambda version: api)
        monkeypatch.setattr(runner, 'prepare_for_api', lambda model: EmsDefinition(**dict(ems)))
        try:
            return runner.run_simulations([('a.idf', None), ('b.idf', None)], processes=0, **arguments)
        finally:
            assert Path.cwd() == folder and not os.listdir(temporary)

    return run


def _files():
    return {path.name: path.read_text() for path in Path.cwd().iterdir() if path.suffix != '.idf'}


_OF_BEFORE = {f'{name}{ending}': 'of before' for name in 'ab' for ending in ('.csv', '.err', '.eso')}


@pytest.mark.parametrize('ems', [{}, _PROGRAMS], ids=['without programs', 'with programs'])
@pytest.mark.parametrize('moment', ['sizing', 'environment', 2])
def test_ctrl_c_stops_the_simulation_in_course(simulate, moment, ems):
    # It was lost, and both simulations went on to their end; or, in a time step of a model without EMS programs, it
    # was raised when the first one ended
    energyplus = _EnergyPlus(moment)
    with pytest.raises(KeyboardInterrupt):
        simulate(energyplus, ems)
    moments = list(_MOMENTS)
    assert energyplus.runs == [moments[:moments.index(moment) + 1]]
    assert _files() == _OF_BEFORE
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_ctrl_c_in_a_hook_is_raised_in_it(simulate):
    seen = []

    def hook(controller, calling_point):
        try:
            signal.raise_signal(signal.SIGINT)
        except KeyboardInterrupt:
            seen.append(signal.getsignal(signal.SIGINT))
            raise

    energyplus = _EnergyPlus()
    with pytest.raises(KeyboardInterrupt):
        simulate(energyplus, after_programs=[hook])
    # The handler of the next one is that of Python
    assert seen == [signal.default_int_handler] and energyplus.runs == [['sizing', 'environment']]
    assert _files() == _OF_BEFORE


def test_the_handler_of_the_program_stays(simulate):
    # It is called when EnergyPlus returns, and what it raises is raised: a callback at each time step, which this model
    # has for the other handler, would lose it
    def handler(number, frame):
        raise SystemExit('of the program')

    energyplus, before = _EnergyPlus(2), signal.signal(signal.SIGINT, handler)
    try:
        with pytest.raises(SystemExit, match='of the program'):
            simulate(energyplus)
        assert signal.getsignal(signal.SIGINT) is handler
    finally:
        signal.signal(signal.SIGINT, before)
    assert energyplus.runs == [list(_MOMENTS)]
    assert _files() == _OF_BEFORE


def test_ctrl_c_while_the_files_are_put_in_their_folder(simulate, monkeypatch):
    # Some of them were those of this simulation, and the others those of one of before
    replace = accim.energyplus._replace_file

    def interrupted(path, final, seconds):
        if path.endswith('.err'):
            signal.raise_signal(signal.SIGINT)
        replace(path, final, seconds)

    monkeypatch.setattr(accim.energyplus, '_replace_file', interrupted)
    energyplus = _EnergyPlus()
    with pytest.raises(KeyboardInterrupt):
        simulate(energyplus)
    assert len(energyplus.runs) == 1
    assert _files() == {**_OF_BEFORE, 'a.csv': 'new', 'a.err': 'new', 'a.eso': 'new'}


def test_a_simulation_in_another_thread(simulate):
    # Only the main thread can handle the signals
    results = []
    thread = threading.Thread(target=lambda: results.extend(simulate(_EnergyPlus())))
    thread.start()
    thread.join()
    assert [result.success for result in results] == [True, True]


def _put_files(folder):
    """What the process of a simulation does when EnergyPlus ends, which takes a while here."""
    with runner._PUTTING_FILES:
        (Path(folder) / 'putting').touch()
        time.sleep(2 * runner._WAIT)
        (Path(folder) / 'put').touch()
    time.sleep(60)


def test_the_process_of_a_simulation_ends_when_it_is_asked_to(tmp_path):
    with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn'),
                             initializer=runner._start_process, initargs=(str(tmp_path),)) as executor:
        running = executor.submit(_put_files, str(tmp_path))
        while not (tmp_path / 'putting').exists() and not running.done():
            time.sleep(0.05)
        (tmp_path / 'stopped').touch()
        with pytest.raises(BrokenProcessPool):
            running.result(30)
    # Not before the files are in their folder
    assert (tmp_path / 'put').exists()


def test_an_interruption_asks_the_processes_of_the_simulations_to_end(tmp_path, monkeypatch):
    # That of a notebook only reaches the process of its kernel: run_simulations waited for the end of the simulations
    asked = []

    class Pool:
        def __init__(self, initargs, **kwargs):
            [self.folder] = initargs

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def submit(self, function, job):
            future = Future()

            def process():
                (Path(self.folder) / 'started').touch()
                time.sleep(0.2)
                _thread.interrupt_main()
                limit = time.monotonic() + 10
                while not (Path(self.folder) / 'stopped').exists() and time.monotonic() < limit:
                    time.sleep(0.01)
                asked.append((Path(self.folder) / 'stopped').exists())
                future.set_exception(BrokenProcessPool('It ended.'))

            threading.Thread(target=process, daemon=True).start()
            return future

    (tmp_path / 'a.idf').write_text('Version, 25.1;\n')
    monkeypatch.setattr(runner, 'ProcessPoolExecutor', Pool)
    monkeypatch.setattr(runner, '_WAIT', 0.05)
    with pytest.raises(KeyboardInterrupt):
        runner.run_simulations([(tmp_path / 'a.idf', None)], processes=1)
    assert asked == [True]
