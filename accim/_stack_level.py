# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The line that the warnings of accim show: that of the user that called it.

``warnings.warn`` shows the line of one of the calls that are running, which its argument ``stacklevel`` gives as a
number: 1 for the call that warns, 2 for the one that called it... The calls of accim between the line of the user and
the warning are not always the same number: a decorator (:func:`accim._deprecation.accepts_legacy_kwargs`), another
function of accim that calls this one and, until Python 3.11, a comprehension are one more each. So the number is
counted when the warning is given::

    warnings.warn('...', UserWarning, stacklevel=find_stack_level())

The exceptions are the warnings of a deprecated name (of a function, a class, an argument or an attribute), which show
the line that has the name (:mod:`accim._deprecation`): when that line is of accim, Python hides the warning, which the
user could do nothing about.

This module imports nothing of accim, so that all of it can use this one.
"""

import sys

__all__ = ['find_stack_level']

#: The packages, and the modules of Python, whose lines are not of the user when they are between accim and the user:
#: accim calls them, and they call accim back (besos, dask and platypus in the evaluations of a study, pyenergyplus in
#: a simulation, pandas and seaborn with a function given to them, contextlib in a ``with``...)
_CALL_BACK = frozenset({'accim', 'besos', 'contextlib', 'dask', 'dataclasses', 'eppy', 'functools', 'geomeppy',
                        'importlib', 'matplotlib', 'numpy', 'pandas', 'platypus', 'pyenergyplus', 'seaborn'})
#: What runs the first call of a thread, of a new process or of an event of a window: there is no line of the user
_FIRST_CALLERS = frozenset({'concurrent', 'multiprocessing', 'threading', 'tkinter'})


def find_stack_level() -> int:
    """The ``stacklevel`` with which a ``warnings.warn`` of the function that calls this one shows the line of the user:
    the nearest one that is not of accim, nor of a package that accim has called and that has called accim back.

    When the code of the user is between two calls of accim (a hook, a class that inherits one of accim), it is that
    line. In a thread or a process that accim starts there is no line of the user, and it is 1: the line that warns.

    Examples
    --------
    warnings.warn('The model has no zones.', UserWarning, stacklevel=find_stack_level())
    """
    level, frame = 0, sys._getframe(1)
    while frame is not None:
        file = frame.f_code.co_filename
        # Python does not count its own calls that import a module
        if not ('importlib' in file and '_bootstrap' in file):
            level += 1
            package = (frame.f_globals.get('__name__') or '').partition('.')[0]
            if package in _FIRST_CALLERS:
                break
            if package not in _CALL_BACK:
                return level
        frame = frame.f_back
    return 1
