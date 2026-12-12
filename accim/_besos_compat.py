# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Patches for the versions of besos, dask, platypus and Python that besos does not support yet.

They are applied by :mod:`accim.parametric_and_optimisation`, the module that uses besos to run
parametric simulations and optimisations. Each patch is applied once.
"""

import functools
import os
import re
import sys
import types
import warnings
from typing import Any, Optional

__all__ = ['apply_besos_patches', 'patch_besos_read_eso', 'provide_imp_module', 'unread_eso_message']

_applied = set()

#: How many ESO files besos could not read in this process (:func:`patch_besos_read_eso`), and the path and the error
#: of the last one
_unread_eso = {'count': 0, 'path': None, 'error': None}

#: The end of the line of an output with a schedule in the data dictionary of an ESO file: its frequency, the items
#: of the daily, monthly and run period outputs ('[Value,Min,Hour,Minute,Max,Hour,Minute]'), and the name of the
#: schedule
_SCHEDULE_OF_ESO_LINE = re.compile(r'!\w+(?: +\[[^\]]*\])?,(?P<schedule>[^\[\]!]+)$')


def _once(function):
    def wrapper():
        if function.__name__ not in _applied:
            _applied.add(function.__name__)
            function()
    wrapper.__name__ = function.__name__
    wrapper.__doc__ = function.__doc__
    return wrapper


@_once
def provide_imp_module() -> None:
    """Python 3.12 removed the module imp, which pyDOE2 (used by besos for the sampling) imports."""
    if sys.version_info >= (3, 12) and 'imp' not in sys.modules:
        sys.modules['imp'] = types.ModuleType('imp')


@_once
def _patch_dask_tokenizer() -> None:
    """dask 2024 and later tokenize the callables given to DataFrame.apply, and besos' EvaluatorEP cannot be
    tokenized (it holds IDF objects); its id is a stable token during a Python process."""
    try:
        from besos.evaluator import EvaluatorEP
        from dask.tokenize import normalize_token
    except (ImportError, AttributeError):
        return

    @normalize_token.register(EvaluatorEP)
    def _tokenize_evaluator_ep(obj):
        return str(id(obj))


@_once
def _patch_platypus_operators() -> None:
    """platypus 1.4 made PlatypusConfig.default_variator a method, which besos.optimizer.get_operator indexes."""
    try:
        import besos.optimizer
        import platypus
    except (ImportError, AttributeError):
        return
    if not callable(platypus.config.PlatypusConfig.default_variator):
        return

    def get_operator(problem, mutation=False):
        if mutation:
            operators = [platypus.config.PlatypusConfig.default_mutator(t.__class__) for t in problem.types]
            return platypus.CompoundMutation(*operators)
        operators = [platypus.config.PlatypusConfig.default_variator(t.__class__) for t in problem.types]
        return platypus.CompoundOperator(*operators)

    besos.optimizer.get_operator = get_operator
    # The algorithms of besos capture get_operator when they are wrapped
    for name in ('GeneticAlgorithm', 'EvolutionaryStrategy', 'NSGAII', 'EpsMOEA', 'GDE3', 'SPEA2', 'MOEAD', 'NSGAIII',
                 'ParticleSwarm', 'OMOPSO', 'SMPSO', 'CMAES', 'IBEA', 'PAES', 'PESA2', 'EpsNSGAII'):
        if hasattr(platypus, name) and hasattr(besos.optimizer, name):
            setattr(besos.optimizer, name, besos.optimizer._alg_t(getattr(platypus, name)))


@_once
def _patch_freeze() -> None:
    """platypus 1.4 passes the variables of the solutions as FixedLengthArray objects, which
    besos.evaluator._freeze does not take as iterables when it hashes them for its cache."""
    try:
        import besos.evaluator
    except (ImportError, AttributeError):
        return
    original = besos.evaluator._freeze

    def freeze(value):
        if type(value).__name__ == 'FixedLengthArray':
            return tuple(freeze(value[i]) for i in range(len(value)))
        return original(value)

    besos.evaluator._freeze = freeze


def _schedule_hint(error: Optional[str]) -> str:
    """What to change in the model when the line of the ESO file that besos could not read (that of its error,
    ``could not match: <line>``) ends with the name of a schedule, or '' if it does not.

    EnergyPlus writes the name of the schedule of an ``Output:Variable`` object (its field Schedule Name) at the end
    of the line of the output in the data dictionary of the ESO file, and besos does not read the lines of the daily,
    monthly and run period outputs with it, nor those of a schedule whose name has spaces."""
    match = _SCHEDULE_OF_ESO_LINE.search(error or '')
    if match is None:
        return ''
    return (f"That line of the data dictionary of the file ends with the name of a schedule "
            f"('{match.group('schedule')}'): an Output:Variable object of the model has that schedule in its field "
            f"Schedule Name, and besos does not read the line of such an output. Blank the field Schedule Name of "
            f"the Output:Variable objects of the model, or remove those objects.")


def unread_eso_message() -> str:
    """Why besos could not read the last ESO file that it could not read in this process
    (:func:`patch_besos_read_eso`): the path of the file, the error of besos and, when the line of the error ends with
    the name of a schedule, what to change in the model.

    For the errors of the simulations whose results are needed and are not there:
    :class:`accim.utils.outputs.print_available_outputs_mod`, and the evaluations of the studies."""
    if _unread_eso['path'] is None:
        return 'besos could not read the ESO file of the simulation.'
    message = f"besos could not read the ESO file of the simulation ('{_unread_eso['path']}'): {_unread_eso['error']}."
    hint = _schedule_hint(_unread_eso['error'])
    return f'{message} {hint}' if hint else message


@_once
def patch_besos_read_eso() -> None:
    """besos cannot read some ESO files (those of the outputs with a schedule of their own, repeated variables...).
    With this patch, it warns and returns None instead of raising an error, so that the simulation goes on;
    :func:`unread_eso_message` says why for the errors of the simulations whose results are needed."""
    try:
        import besos.objectives
    except ImportError:
        return
    original = besos.objectives.read_eso

    def read_eso(out_dir: str, file_name: str = 'eplusout.eso') -> Optional[Any]:
        try:
            return original(out_dir, file_name)
        except Exception as error:  # noqa: BLE001 (any error of the parser)
            # Only the text of the error is kept: the error itself holds the lines of the file
            reason = str(error).strip()
            _unread_eso.update(count=_unread_eso['count'] + 1, path=os.path.join(out_dir, file_name), error=reason)
            hint = _schedule_hint(reason)
            warnings.warn(f"BESOS failed to read the results file '{file_name}' due to error: {reason}. The simulation "
                          f"completed, but results could not be parsed by BESOS. Execution continues without output "
                          f"data.{' ' + hint if hint else ''}")
            return None

    besos.objectives.read_eso = read_eso


@_once
def _patch_eval_single() -> None:
    """An evaluation of besos (``EvaluatorEP.eval_single``) that fails after besos could not read the ESO file of its
    simulation raises an error that says so (:func:`unread_eso_message`), from the error of the reader that looked
    for its results in None (``TypeError: 'NoneType' object is not subscriptable``). The evaluations that read no
    results of such a simulation go on, as before."""
    try:
        from besos.evaluator import EvaluatorEP
    except (ImportError, AttributeError):
        return
    original = EvaluatorEP.eval_single

    @functools.wraps(original)
    def eval_single(self, values, *args, **kwargs):
        unread = _unread_eso['count']
        try:
            return original(self, values, *args, **kwargs)
        except Exception as error:  # noqa: BLE001 (that of any reader of the results)
            if _unread_eso['count'] == unread:
                raise
            raise RuntimeError(f'The results of the simulation cannot be read: {unread_eso_message()}') from error

    EvaluatorEP.eval_single = eval_single


def apply_besos_patches() -> None:
    """Apply all the patches."""
    provide_imp_module()
    _patch_dask_tokenizer()
    _patch_platypus_operators()
    _patch_freeze()
    patch_besos_read_eso()
    _patch_eval_single()
