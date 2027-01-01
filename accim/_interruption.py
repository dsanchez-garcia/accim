# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The programs and the processes of a study, which end when the user interrupts it (the button of a notebook, or
Ctrl+C).

Python looks at an interruption between two steps of its code. On Windows, it does not look while it waits without a
time limit for a program, for a thread or for another process, and the kernel of a notebook only tells Python
(``_thread.interrupt_main``): the interruption waited for the simulation in course, and that of a study in several
processes, for all the simulations of the batch, which is the whole study by default (until 2027-01-01). Here, no wait
is longer than :data:`STEP`.

Only the process of the study is interrupted so: it tells those of its pool (:class:`SimulationPool`), and each one ends
the program that it waits for (:func:`run`).

This module imports nothing of accim, so that all of it can use this one.
"""

import concurrent.futures
import contextlib
import functools
import multiprocessing
import queue
import subprocess
import time
from typing import Callable, Iterable, Iterator, Optional, Sequence

__all__ = ['STEP', 'SimulationPool', 'as_completed', 'raise_if_ended', 'run']

#: The longest wait without looking at the interruptions (s)
STEP = 0.5
#: How long to wait for a program that has been killed to let its files go (s)
_KILLED = 10

#: In a process of a :class:`SimulationPool`: the number shared with that of the study, which is not 0 once the pool has
#: to end
_ENDED = None


def _begin_process(ended) -> None:
    """Keep the number that says that the pool has to end, when one of its processes begins."""
    global _ENDED
    _ENDED = ended


def raise_if_ended() -> None:
    """In a process of a pool that has to end, raise a KeyboardInterrupt, as in the process that was interrupted: it is
    not an error of the simulation, which the studies would note in its row."""
    if _ENDED is not None and _ENDED.value:
        raise KeyboardInterrupt('The study has been interrupted.')


class _Program(subprocess.Popen):
    """A program that is never waited for with a negative time: on Windows, Python 3.9 and 3.10 would wait for ever, and
    that is what they do with an interruption that comes when the time of a wait has just ended."""

    def _remaining_time(self, endtime):
        remaining = super()._remaining_time(endtime)
        return None if remaining is None else max(0, remaining)


def run(command: Sequence, timeout: Optional[float] = None, check: bool = False,
        **options) -> subprocess.CompletedProcess:
    """Run a program and wait for it, as :func:`subprocess.run`. An interruption, or the end of the pool of this
    process, ends the program before it is raised.

    :param command: The program and its arguments, in a list. Not for a shell: the end of the shell would leave the
        program running.
    :param timeout: The seconds that the program can take; None for no limit.
    :param check: True for an error if the exit code of the program is not 0.
    :param options: Those of :class:`subprocess.Popen`.
    :raises subprocess.TimeoutExpired: If the program takes more than ``timeout``. It is ended.
    :raises subprocess.CalledProcessError: With ``check``.
    """
    raise_if_ended()
    last = None if timeout is None else time.monotonic() + timeout
    with _Program(command, **options) as process:
        try:
            while True:
                try:
                    output, errors = process.communicate(
                        timeout=STEP if last is None else min(STEP, max(0, last - time.monotonic())))
                    break
                except subprocess.TimeoutExpired:
                    raise_if_ended()
                    if last is not None and time.monotonic() >= last:
                        raise subprocess.TimeoutExpired(command, timeout) from None
        except BaseException:
            process.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                # Until it lets go of its files, which the caller may remove, and of the pipes of its output
                process.communicate(timeout=_KILLED)
            raise
    if check and process.returncode:
        raise subprocess.CalledProcessError(process.returncode, command, output=output, stderr=errors)
    return subprocess.CompletedProcess(command, process.returncode, output, errors)


def as_completed(futures: Iterable[concurrent.futures.Future]) -> Iterator[concurrent.futures.Future]:
    """The futures, each one when it ends, as :func:`concurrent.futures.as_completed`, whose wait has no time limit."""
    ended: queue.SimpleQueue = queue.SimpleQueue()
    futures = list(futures)
    for future in futures:
        future.add_done_callback(ended.put)
    for _ in futures:
        while True:
            try:
                future = ended.get(timeout=STEP)
                break
            except queue.Empty:
                continue
        yield future


def _run_unless_ended(function: Callable, *args, **kwargs):
    raise_if_ended()
    return function(*args, **kwargs)


class SimulationPool:
    """The processes that run the simulations of a study (:class:`concurrent.futures.ProcessPoolExecutor`).

    When the study ends, :meth:`end` (or the end of the ``with``) leaves no simulation: those that wait do not begin,
    and the processes of those in course end the program that they wait for. So an interruption, or the error of a
    simulation with ``stop_at_first_failure``, does not wait for the others, and does not leave them running.

    :param processes: The number of processes.
    :raises ValueError: If there are too many of them (Windows takes 61).

    Examples
    --------
    with SimulationPool(4) as pool:
        futures = [pool.submit(simulate, model) for model in models]
        for future in as_completed(futures):
            print(future.result())
    """

    def __init__(self, processes: int):
        # A number without a lock: a process that dies with the lock would leave the others waiting for it
        self._ended = multiprocessing.RawValue('b', 0)
        self._executor = concurrent.futures.ProcessPoolExecutor(
            max_workers=processes, initializer=_begin_process, initargs=(self._ended,))

    def submit(self, function: Callable, *args, **kwargs) -> concurrent.futures.Future:
        """Run a function in one of the processes, when one is free."""
        return self._executor.submit(functools.partial(_run_unless_ended, function), *args, **kwargs)

    def end(self) -> None:
        """End the simulations that are left, and the processes."""
        self._ended.value = 1
        # In one call: a second one undoes the cancellation that the first one asks for
        self._executor.shutdown(wait=True, cancel_futures=True)

    def __enter__(self) -> 'SimulationPool':
        return self

    def __exit__(self, *exc_info) -> None:
        self.end()
