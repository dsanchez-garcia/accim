"""Tests for the programs and the processes of a study, which end when the user interrupts it
(:mod:`accim._interruption`).

The interruption is that of the kernel of a notebook on Windows, ``_thread.interrupt_main()``: Python does not see it
while it waits without a time limit for a program or for another process. EnergyPlus is a small Python program.
"""
import _thread
import concurrent.futures
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from accim import _interruption
from accim._interruption import SimulationPool, as_completed, raise_if_ended, run

#: A program that writes in a file until it is ended, for a minute
BEATS = "import sys, time\nfor n in range(600): open(sys.argv[1], 'a').write('x'); time.sleep(0.1)"
#: More than an interruption takes, also in a computer that is busy, and less than the program (s)
SOON = 30


def _beats(path):
    return path.stat().st_size if path.exists() else 0


def _wait_for(*paths):
    limit = time.monotonic() + 120
    while not all(_beats(path) for path in paths):
        assert time.monotonic() < limit, 'a program did not start'
        time.sleep(0.05)


def _have_ended(folder):
    """Whether the programs that write in a folder write no more."""
    time.sleep(1)
    beats = {path: _beats(path) for path in Path(folder).glob('beat*')}
    time.sleep(1.5)
    return beats == {path: _beats(path) for path in Path(folder).glob('beat*')}


def _interrupt_after(*paths):
    """Interrupt the main thread when the programs of these files run; return a list with the time of it."""
    times = []

    def interrupt():
        _wait_for(*paths)
        times.append(time.monotonic())
        _thread.interrupt_main()

    threading.Thread(target=interrupt, daemon=True).start()
    return times


def _python(code, *arguments, **options):
    return run([sys.executable, '-c', code, *map(str, arguments)], **options)


def test_a_program_runs_as_with_subprocess():
    pipes = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    done = _python("import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)", **pipes)
    assert (done.returncode, done.stdout, done.stderr) == (3, 'out\n', 'err\n')
    with pytest.raises(subprocess.CalledProcessError) as failed:
        _python("import sys; print('out'); sys.exit(3)", check=True, **pipes)
    assert (failed.value.returncode, failed.value.stdout, failed.value.cmd[0]) == (3, 'out\n', sys.executable)
    # Without pipes; and what it prints before and after a wait, and more than a pipe keeps
    done = _python('pass', check=True)
    assert (done.returncode, done.stdout) == (0, None)
    code = f"import time; print('a' * 10 ** 6, flush=True); time.sleep({2.2 * _interruption.STEP}); print('b')"
    assert _python(code, **pipes).stdout == 'a' * 10 ** 6 + '\nb\n'
    with pytest.raises(FileNotFoundError):
        run(['a program that does not exist'])


def test_a_program_that_takes_more_than_its_time_is_ended(tmp_path):
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired) as raised:
        _python(BEATS, tmp_path / 'beat', timeout=0.7 * _interruption.STEP)
    assert raised.value.timeout == 0.7 * _interruption.STEP and time.monotonic() - start < SOON
    with pytest.raises(subprocess.TimeoutExpired):
        _python(BEATS, tmp_path / 'beat', timeout=5, stdout=subprocess.PIPE)
    assert _have_ended(tmp_path)


@pytest.mark.parametrize('options', [{}, dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE)],
                         ids=['EnergyPlus', 'the process of a simulation with a hook'])
def test_an_interruption_ends_the_program(tmp_path, options):
    # Until 2027-01-01 it waited for the program, without pipes with every version of Python
    interrupted = _interrupt_after(tmp_path / 'beat')
    with pytest.raises(KeyboardInterrupt):
        _python(BEATS, tmp_path / 'beat', **options)
    assert time.monotonic() - interrupted[0] < SOON
    assert _have_ended(tmp_path)


def test_an_interruption_at_the_end_of_a_wait_ends_the_program(tmp_path, monkeypatch):
    # Python waits for an interrupted program what is left of the time of the wait, which was negative: on Windows,
    # Python 3.9 and 3.10 wait for ever with it, and the interruption waited for the whole simulation now and then
    wait, waits = subprocess.Popen._wait, []

    def interrupted(program, timeout):
        waits.append(timeout)
        if len(waits) == 1:
            time.sleep(timeout + 0.05)
            raise KeyboardInterrupt
        return wait(program, timeout)

    monkeypatch.setattr(subprocess.Popen, '_wait', interrupted)
    with pytest.raises(KeyboardInterrupt):
        _python(BEATS, tmp_path / 'beat')
    assert len(waits) > 1 and all(timeout is None or timeout >= 0 for timeout in waits)
    assert _have_ended(tmp_path)


# In the processes of a pool ------------------------------------------------------------------------------------------

def _simulate(folder, number, fails_after=None):
    """A simulation, which notes that it begins and that it ends by itself."""
    Path(folder, f'begun{number}').touch()
    if fails_after is not None:
        _wait_for(Path(folder, fails_after))
        raise ValueError(f'EnergyPlus stopped in the simulation {number}')
    _python(BEATS, Path(folder, f'beat{number}'))
    Path(folder, f'ended{number}').touch()


def test_an_interruption_ends_the_simulations_of_a_pool(tmp_path):
    # Until 2027-01-01 it waited for all of them, also for those that had not begun
    interrupted = _interrupt_after(tmp_path / 'beat0', tmp_path / 'beat1')
    with pytest.raises(KeyboardInterrupt):
        with SimulationPool(2) as pool:
            for future in as_completed([pool.submit(_simulate, str(tmp_path), n) for n in range(6)]):
                future.result()
    assert time.monotonic() - interrupted[0] < SOON
    assert _have_ended(tmp_path)
    assert sorted(path.name for path in tmp_path.iterdir()) == ['beat0', 'beat1', 'begun0', 'begun1']


def test_the_first_error_ends_the_simulations_of_a_pool(tmp_path):
    # With stop_at_first_failure. Until 2027-01-01, the others were simulated in the background, all of them
    start = time.monotonic()
    with pytest.raises(ValueError, match='EnergyPlus stopped in the simulation 0'):
        with SimulationPool(2) as pool:
            futures = [pool.submit(_simulate, str(tmp_path), n, fails_after=None if n else 'beat1') for n in range(8)]
            for future in as_completed(futures):
                future.result()
    assert time.monotonic() - start < 120 + SOON
    assert _have_ended(tmp_path)
    # The process that is free begins with the next one before it knows that the study ends
    assert {path.name for path in tmp_path.glob('begun*')} <= {'begun0', 'begun1', 'begun2'}
    assert not list(tmp_path.glob('ended*'))


def test_a_pool_gives_the_results_and_the_errors():
    with SimulationPool(2) as pool:
        futures = [pool.submit(divmod, 7, n) for n in (2, 0, 3)]
        assert set(as_completed(futures)) == set(futures)
    assert (futures[0].result(), futures[2].result()) == ((3, 1), (2, 1))
    with pytest.raises(ZeroDivisionError):
        futures[1].result()
    # Nothing begins once it has ended, and this process is not one of those of the pool
    with pytest.raises(RuntimeError):
        pool.submit(divmod, 7, 2)
    raise_if_ended()
    with pytest.raises(ValueError):
        SimulationPool(0)


def test_the_futures_as_they_end():
    futures = [concurrent.futures.Future() for _ in range(4)]
    futures[1].set_result('before')
    ended = as_completed(futures)
    assert next(ended) is futures[1]
    threading.Timer(1.5 * _interruption.STEP, futures[3].set_exception, [ValueError()]).start()
    assert next(ended) is futures[3]
    futures[0].set_result('after')
    futures[2].cancel()
    assert list(ended) == [futures[0], futures[2]]
    assert list(as_completed([])) == []


def test_an_interruption_while_the_simulations_are_waited_for():
    threading.Timer(0.5, _thread.interrupt_main).start()
    start = time.monotonic()
    with pytest.raises(KeyboardInterrupt):
        list(as_completed([concurrent.futures.Future()]))
    assert time.monotonic() - start < SOON


@pytest.mark.skipif(os.name != 'nt', reason='a limit of Windows')
def test_windows_does_not_take_more_than_61_processes():
    with pytest.raises(ValueError, match='61'):
        SimulationPool(62)
