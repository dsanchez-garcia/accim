# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Subprocesses that end with all the processes that they start (EnergyPlus runs ExpandObjects and ReadVarsESO), when
they are asked to and when this process ends, even if it is killed or its console is closed.

On Windows, they belong to a job object, which the system ends when its last handle is closed, that of this process. On
the other systems, each one is the leader of a session, and a shell that waits for the end of this process ends it.
"""

import os
import subprocess
import sys
import threading
from typing import Sequence

if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes

    _KILL_ON_JOB_CLOSE = 0x2000
    _EXTENDED_LIMIT_INFORMATION = 9

    class _BasicLimits(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', wintypes.LARGE_INTEGER), ('PerJobUserTimeLimit', wintypes.LARGE_INTEGER),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD),
                    ('SchedulingClass', wintypes.DWORD)]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [('BasicLimitInformation', _BasicLimits), ('IoInfo', ctypes.c_ulonglong * 6),
                    ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                    ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
else:
    import signal

    #: The shell gets the end of its standard input when this process ends, however it does
    _WATCHER = 'read line; kill -KILL "-$1"'

__all__ = ['ProcessTrees']


class ProcessTrees:
    """The trees of the subprocesses of a call. Its methods can be called from several threads."""

    def __init__(self):
        self._lock = threading.Lock()
        self._running = {}
        self._ended = False
        self._job = None
        if sys.platform == 'win32':
            job = _kernel32.CreateJobObjectW(None, None)
            limits = _ExtendedLimits()
            limits.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
            if not job or not _kernel32.SetInformationJobObject(job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits),
                                                                ctypes.sizeof(limits)):
                error = ctypes.WinError(ctypes.get_last_error())
                if job:
                    _kernel32.CloseHandle(job)
                raise error
            self._job = job

    @property
    def ended(self) -> bool:
        """Whether :meth:`end` has been called: a program that ends then with an error may not have ended by itself."""
        return self._ended

    def run(self, command: Sequence[str], folder: str, output) -> int:
        """Run a program, wait for it and return its exit code.

        :param command: The command line.
        :param folder: The folder where it runs.
        :param output: The file for its standard output and its errors. It is not a pipe, which a process that the
            program leaves running would keep open.
        :raises OSError: If the program cannot be run.
        :raises InterruptedError: If :meth:`end` has been called before.
        """
        options = ({'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32'
                   else {'start_new_session': True})
        with self._lock:
            if self._ended:
                raise InterruptedError('The simulations have been interrupted.')
            process = subprocess.Popen(list(command), cwd=folder, stdin=subprocess.DEVNULL, stdout=output,
                                       stderr=subprocess.STDOUT, **options)
            watcher = None
            try:
                if sys.platform == 'win32':
                    # A program that has ended already cannot be assigned
                    if (not _kernel32.AssignProcessToJobObject(self._job, int(process._handle))
                            and process.poll() is None):
                        raise ctypes.WinError(ctypes.get_last_error())
                else:
                    watcher = subprocess.Popen(['/bin/sh', '-c', _WATCHER, 'sh', str(process.pid)],
                                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                               stderr=subprocess.DEVNULL, start_new_session=True)
            except BaseException:
                process.kill()
                process.wait()
                raise
            self._running[process] = watcher
        try:
            return process.wait()
        finally:
            with self._lock:
                self._running.pop(process, None)
            if watcher is not None:
                watcher.kill()
                watcher.wait()
                watcher.stdin.close()

    def end(self) -> None:
        """End the subprocesses with the processes that they have started, and start no more."""
        with self._lock:
            self._ended = True
            if sys.platform == 'win32':
                if self._job is not None:
                    _kernel32.TerminateJobObject(self._job, 1)
                return
            for process in self._running:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def close(self) -> None:
        """End what is left, and free the job object."""
        self.end()
        with self._lock:
            job, self._job = self._job, None
            if job is not None:
                _kernel32.CloseHandle(job)
