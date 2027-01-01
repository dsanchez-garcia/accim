"""The checkpoints of the parametric and optimisation runs, and the signatures that identify them.

The signature of the problem of an optimisation and the mixin with the methods that write, read and compare the
checkpoints, a base of :class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import copy
import dis
import functools
import importlib.util
import logging
import ntpath
import os
import json
import hashlib
import re
import sys
import sysconfig
import types
from typing import Union, Optional, Any, Callable
import warnings
import numpy as np
import pandas as pd
from besos.parameters import DummySelector
from accim._stack_level import find_stack_level
from accim.sim.schedule_files import FILE_FIELDS, _objects, _paths_of_the_file
from accim.sim.standards import registered_comfort_standards
import accim.parametric_and_optimisation.sampling_plans as sampling_plans
from accim.parametric_and_optimisation.file_cleanup import find_moved_simulations
from accim.parametric_and_optimisation.worker import (
    _is_reader_of_the_user, _readers_with_model_state, _serialize_output_func,
)
from accim.utils.session import read_pickle_of_any_system
from accim.parametric_and_optimisation.results_files import check_checkpoint

#: The attributes of a reader of besos (and of WorstPeriodDeviation and SetComfort) in the signature of a checkpoint
_READER_SIGNATURE_FIELDS = ('name', 'key_name', 'key_value', 'variable_name', 'frequency', 'zone', 'output', 'period',
                            'level', 'metric')
#: The packages whose functions and classes a signature tells apart by their names alone, whatever their version
_PACKAGES_OF_KNOWN_CODE = ('accim', 'besos', 'platypus', 'numpy', 'pandas', 'builtins')
#: The folders of the modules of Python
_PYTHON_FOLDERS = tuple({os.path.normcase(sysconfig.get_path(name)) + os.sep for name in ('stdlib', 'platstdlib')})
#: The types of the objects that read files, in lower case
_TYPES_WITH_FILES = frozenset(object_type.lower() for object_type in FILE_FIELDS)
#: What a signature follows to its end; into the attributes and the items of the other values, it looks this deep
_CODE = (types.FunctionType, types.CodeType, type)
_SIGNATURE_DEPTH = 10


def _qualified_name(value: Any) -> str:
    """The module and the name of a function or a class."""
    return f"{getattr(value, '__module__', None) or ''}:{getattr(value, '__qualname__', type(value).__qualname__)}"


def _is_of_known_code(value: Any) -> bool:
    """Whether a function or a class is of a package whose code only changes with its version."""
    return (getattr(value, '__module__', None) or '').split('.')[0] in _PACKAGES_OF_KNOWN_CODE


def _signature_digest(signature: Any) -> str:
    """A short text that tells a signature (plain values only) apart."""
    return hashlib.sha1(json.dumps(signature, sort_keys=True, default=str).encode('utf-8')).hexdigest()


def _spec_of_module(name: Any) -> Any:
    """The ``__spec__`` of a module that is loaded; None for the notebook or the script that runs and for those that
    were made by hand."""
    return None if name == '__main__' else getattr(sys.modules.get(name), '__spec__', None)


def _is_installed(spec: Any) -> bool:
    """Whether a module, given by its ``__spec__``, is of accim and the packages that it uses, of Python or of any other
    installed package. The others are of the user: their code can be another one in the next session."""
    if spec is None:
        return False
    path = spec.origin if spec.has_location else next(iter(spec.submodule_search_locations or ()), None)
    if path is None or spec.name.split('.')[0] in _PACKAGES_OF_KNOWN_CODE:
        return True
    path = os.path.normcase(os.path.abspath(path))
    return path.startswith(_PYTHON_FOLDERS) or not {'site-packages', 'dist-packages'}.isdisjoint(path.split(os.sep))


@functools.lru_cache(maxsize=None)
def _installed_file_digest(path: str) -> Optional[str]:
    """The digest of the file of an installed module, which is read once."""
    return CheckpointsMixin._content_digest(path)


def _installed_code(value: Any, spec: Any) -> str:
    """What tells a function or a class of an installed module apart: its name and, if it is not of the packages of
    known code, the digest of the file of the module, which changes with its version."""
    name = _qualified_name(value)
    if not spec.has_location or spec.name.split('.')[0] in _PACKAGES_OF_KNOWN_CODE:
        return name
    return f'{name} {_installed_file_digest(spec.origin)}'


def _names_in_code(code: types.CodeType) -> tuple:
    """What the code of a function names, with that of the functions inside it: the global variables that it loads, the
    modules that it imports (with the points of the relative ones) and what it takes from each, and all its names, which
    also are those of the attributes: ``data`` in ``result.data`` is not the variable ``data`` of a notebook."""
    (loaded, imported, names) = (set(), set(), set(code.co_names))
    (level, parts) = (0, None)  # The two values that an import loads before the name of the module
    for instruction in dis.get_instructions(code):
        if instruction.opname in ('LOAD_GLOBAL', 'LOAD_NAME', 'LOAD_FROM_DICT_OR_GLOBALS'):
            loaded.add(instruction.argval)
        elif instruction.opname == 'IMPORT_NAME':
            imported.add(('.' * level + instruction.argval, parts or ()))
        if instruction.opname != 'EXTENDED_ARG':
            (level, parts) = (parts, instruction.argval)
    for constant in code.co_consts:
        if isinstance(constant, types.CodeType):
            for (found, inside) in zip((loaded, imported, names), _names_in_code(constant)):
                found.update(inside)
    return loaded, imported, names


def _closure_of(function: types.FunctionType) -> dict:
    """The values that a function takes from the one where it was made."""
    values = {}
    for (name, cell) in zip(function.__code__.co_freevars, function.__closure__ or ()):
        try:
            values[name] = cell.cell_contents
        except ValueError:
            pass  # The name has no value yet
    return values


def _taken_from_outside(function: types.FunctionType) -> dict:
    """The values that a function of the user takes from outside, by their names: its closure, the global variables
    that it loads and the modules of the user that it imports by itself. Of a module of the user and of the simulation
    itself, whose other parts can change, only what its code names: ``helpers.peak``, ``sim.building_floor_area``."""
    (loaded, imported, names) = _names_in_code(function.__code__)
    outside = {name: function.__globals__[name] for name in sorted(loaded) if name in function.__globals__}
    outside.update(_closure_of(function))
    for (name, parts) in sorted(imported):
        try:
            name = importlib.util.resolve_name(name, function.__globals__.get('__package__'))
            if not _is_installed(_spec_of_module(name) if name in sys.modules else importlib.util.find_spec(name)):
                # As the function will do (with the name of something to take, it gives a submodule, not its package)
                outside[f'import {name}'] = __import__(name, fromlist=parts or ('__name__',))
        except Exception:  # noqa: BLE001 (any error of a module of the user: the function will raise it when it runs)
            pass
    (pending, looked_into) = (list(outside.items()), [])
    while pending:
        (name, value) = pending.pop(0)
        of_the_simulation = isinstance(value, CheckpointsMixin)
        if any(value is other for other in looked_into) or not of_the_simulation and (
                not isinstance(value, types.ModuleType) or _is_installed(_spec_of_module(value.__name__))):
            continue
        looked_into.append(value)
        if of_the_simulation:
            outside[name] = type(value)
        parts = [(f'{name}.{part}', vars(value)[part]) for part in sorted(names)
                 if part in vars(value) and not part.startswith('__')]
        outside.update(parts)
        pending.extend(parts)
    return outside


def _attributes_of(value: Any) -> dict:
    """The attributes of an object, with those that its class has in ``__slots__``."""
    attributes = dict(getattr(value, '__dict__', {}))
    for of_class in type(value).__mro__:
        for (name, member) in (vars(of_class).items() if '__slots__' in vars(of_class) else ()):
            if isinstance(member, types.MemberDescriptorType) and hasattr(value, name):
                attributes[name] = getattr(value, name)
    return attributes


def _value_signature(value: Any, parents: tuple = (), done: Optional[dict] = None) -> Any:
    """What tells a value apart in the signature of a checkpoint, with plain values only, which are the same in every
    session.

    A function of the user is its name and a digest of its code, of its default values and of what it takes from outside
    (:func:`_taken_from_outside`): two functions without a name of a module (``lambda``), two uses of
    ``functools.partial`` or a function that has changed since the checkpoint are not the same one (until 2026-12-31,
    they were, and the results of the old one were reused). A class of the user is also its code. Those of accim and of
    the packages that it uses are their names; those of Python and of other installed packages, also the digest of the
    file of their module. An object is its class and its attributes, without its address in the memory, which changes in
    each session; one that cannot be looked into is its class, with a warning.

    :param value: The value.
    :param parents: The values that have this one inside, for those that have themselves.
    :param done: The signatures already made, by the ``id`` of their values, which are looked at once.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    done = {} if done is None else done
    if id(value) in done:
        return done[id(value)][1]
    signature = _qualified_name(value if isinstance(value, _CODE) else type(value))
    if any(value is parent for parent in parents) or len(parents) >= 10 * _SIGNATURE_DEPTH \
            or sum(not isinstance(parent, _CODE) for parent in parents) >= _SIGNATURE_DEPTH:
        return signature
    try:
        signature = _signature_of_parts(value, lambda other: _value_signature(other, (*parents, value), done))
    except Exception as error:  # noqa: BLE001 (any error of the code of an object, which must not stop the study)
        warnings.warn(f'accim cannot look into {signature} ({type(error).__name__}), which the study uses: a resume '
                      f'(resume_from_checkpoint) will not see a change in it.', UserWarning,
                      stacklevel=find_stack_level())
    done[id(value)] = (value, signature)  # (the value too, so that no other one gets its id)
    return signature


def _signature_of_parts(value: Any, of: Callable) -> Any:
    """The signature of a value that is not a plain one (:func:`_value_signature`), made with those of its parts
    (``of``). That of a function, a class or an object is a text, however much there is in it."""
    if isinstance(value, dict):
        return {_without_address(key): of(item) for (key, item) in value.items()}
    if isinstance(value, (list, tuple)):
        return [of(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return sorted((of(item) for item in value), key=str)
    if isinstance(value, (pd.DataFrame, pd.Series)):
        return of((value if isinstance(value, pd.DataFrame) else value.to_frame()).to_dict('split'))
    if isinstance(value, (np.ndarray, pd.Index)):
        return of(value.tolist())
    if isinstance(value, functools.partial):
        return {'partial': of(value.func), 'args': of(value.args), 'keywords': of(value.keywords)}
    if isinstance(value, types.MethodType):
        return {'method': of(value.__func__), 'of': of(value.__self__)}
    if isinstance(value, (staticmethod, classmethod)):
        return of(value.__func__)
    if isinstance(value, property):
        return [of(function) for function in (value.fget, value.fset, value.fdel)]
    if isinstance(value, types.CodeType):
        # (from Python 3.11 on, what a ``try`` has inside is not in the instructions)
        instructions = value.co_code + getattr(value, 'co_exceptiontable', b'')
        return [hashlib.sha1(instructions).hexdigest(), list(value.co_names), [of(item) for item in value.co_consts]]
    if isinstance(value, types.ModuleType):
        return value.__name__
    if isinstance(value, logging.Logger):
        return value.name  # (its attributes change when it is used)
    if isinstance(value, types.BuiltinFunctionType) and isinstance(value.__self__, (types.ModuleType, type(None))):
        return _qualified_name(value)

    if isinstance(value, types.FunctionType):
        # (that of its globals: functools.wraps gives a function the __module__ of another one)
        spec = _spec_of_module(value.__globals__.get('__name__'))
        if _is_installed(spec):
            closure = {} if spec.name.split('.')[0] in _PACKAGES_OF_KNOWN_CODE else _closure_of(value)
            name = _installed_code(value, spec)
            return f'{name} {_signature_digest(of(closure))}' if closure else name
        parts = [of(value.__code__), of(value.__defaults__), of(value.__kwdefaults__), of(vars(value)),
                 {name: of(item) for (name, item) in _taken_from_outside(value).items()}]
        return f'{_qualified_name(value)} {_signature_digest(parts)}'
    if isinstance(value, type):
        spec = _spec_of_module(value.__module__)
        if _is_installed(spec):
            return _installed_code(value, spec)
        # Its methods and its attributes, without those that Python writes, such as the number of its first line
        parts = [[of(base) for base in value.__bases__],
                 {name: of(item) for (name, item) in vars(value).items()
                  if not name.startswith('__') or callable(item) or isinstance(item, (staticmethod, classmethod))}]
        return f'{_qualified_name(value)} {_signature_digest(parts)}'

    if hasattr(value, 'idfobjects'):
        return of(type(value))  # The models have their own digest
    if hasattr(value, '__wrapped__') and _is_installed(_spec_of_module(type(value).__module__)):
        # A function that a package wraps (functools.lru_cache, numba.njit), without what is kept of its calls
        return [of(type(value)), of(value.__wrapped__)]
    parts = _attributes_of(value) or repr(value)
    if isinstance(parts, str) and ' at 0x' in parts:
        # Its text does not say what it has (np.maximum.reduce, a tree of scikit-learn): what pickle would save of it
        try:
            parts = value.__reduce_ex__(4)
        except Exception:  # noqa: BLE001 (an object that cannot be saved, such as a lock)
            parts = _without_address(parts)
    return f'{of(type(value))} {_signature_digest([_qualified_name(value), of(parts)])}'


def _without_address(value: Any) -> str:
    """The text of a value without its address in the memory."""
    return re.sub(r' at 0x[0-9A-Fa-f]+', '', str(value))


def _reader_signature(reader: Any, parents: tuple = ()) -> Any:
    """What tells a reader of besos apart in the signature of a checkpoint: its name, what it reads, its reducer
    (:func:`_value_signature`) and, for WorstPeriodDeviation, its zone, output, period and level (for SetComfort,
    its zone and metric); a text for the objects that are not readers. Only plain values, so that the signature is the
    same in every run. Of the ``parents``, it only has the class (:func:`_value_signature`)."""
    if not hasattr(reader, 'name'):
        return _value_signature(reader, parents)
    signature = {field: str(getattr(reader, field)) for field in _READER_SIGNATURE_FIELDS
                 if getattr(reader, field, None) is not None}
    process = getattr(reader, '_process', None)
    if process is not None:
        signature['func'] = _value_signature(process, parents)
    if not _is_of_known_code(type(reader)):
        # A reader of the user, which can read its output in its own way: its attributes and the code of its class
        signature['class'] = _value_signature(type(reader), parents)
        signature['attributes'] = _value_signature({
            name: value for (name, value) in _attributes_of(reader).items()
            if name not in _READER_SIGNATURE_FIELDS and name != '_process'}, parents)
    return signature


def _files_of_model(building: Any) -> list:
    """The paths of the files that the simulations of a model read, as its objects have them
    (:data:`accim.sim.schedule_files.FILE_FIELDS`) or, if eppy read other letters in them ('ñ'), as the files have them
    (``_paths_of_the_file``), with those of the modules of its Python plugins, looked for in the current folder, where
    the simulations run, and in those of the PythonPlugin:SearchPaths object."""
    paths = [str(getattr(item, field, '')).strip() for (object_type, field) in FILE_FIELDS.items()
             for item in _objects(building, object_type.upper())]
    paths = [next((other for (other, _) in _paths_of_the_file(path) if os.path.isfile(other)), path) for path in paths]
    folders = [os.getcwd()] + [str(value) for item in _objects(building, 'PYTHONPLUGIN:SEARCHPATHS')
                               for (name, value) in zip(item.fieldnames, item.fieldvalues)
                               if name.startswith('Search_Path') and value]
    for plugin in _objects(building, 'PYTHONPLUGIN:INSTANCE'):
        module = str(plugin.Python_Module_Name).strip().replace('.', '/') + '.py'
        paths.append(next(filter(os.path.isfile, (os.path.join(folder, module) for folder in folders)), module))
    return [path for path in dict.fromkeys(paths) if path]


def _moved_files(named: Any, present: Any) -> dict:
    """The files that a checkpoint names in another folder than a call, ``{path in the checkpoint: path in the call}``:
    those of a study that was moved with them. A file name that either of them has twice is left out.

    :param named: The paths that the checkpoint has.
    :param present: The paths that the call gives.
    """
    def by_name(paths):
        names = [ntpath.basename(path) for path in paths]
        return {name: path for (name, path) in zip(names, paths) if names.count(name) == 1}

    present = list(dict.fromkeys(map(str, present)))
    old = by_name([path for path in dict.fromkeys(map(str, named)) if path not in present])
    new = by_name(present)
    return {old[name]: new[name] for name in old if name in new}


def _parameters_signature(parameters: Any, parents: tuple = ()) -> list:
    """What tells the parameters of a study apart: the names, the ranges, the options (with the content of those that
    are files) and, in those that are not of accim, what they write in the model (with the ``parents`` of
    :func:`_value_signature`)."""
    signature = []
    for parameter in (parameters or []):
        for descriptor in (getattr(parameter, 'value_descriptors', None) or []):
            signature.append({'name': str(getattr(descriptor, 'name', '')),
                              'min': getattr(descriptor, 'min', None), 'max': getattr(descriptor, 'max', None),
                              'options': [str(option) for option in (getattr(descriptor, 'options', None) or [])]})
            files = CheckpointsMixin._files_digests(getattr(descriptor, 'options', None) or [])
            if files:
                signature[-1]['files'] = files
            if not isinstance(getattr(parameter, 'selector', None), (type(None), DummySelector)):
                signature[-1]['selector'] = _value_signature(parameter.selector, parents)
    return signature


def _reads_signature(problem: Any) -> dict:
    """What tells apart what a parametric study reads from its simulations, and what its parameters write in the
    models, in the signatures of its tasks: with the names alone, a resume reused the results of another function,
    another meter or another field with the same name (until 2026-12-31)."""
    signature = {'readers': [_reader_signature(reader) for part in ('outputs', 'add_outputs')
                             for reader in (getattr(problem, part, None) or [])]}
    signature['parameters'] = {
        str(getattr(descriptor, 'name', '')): _value_signature(parameter.selector)
        for parameter in (getattr(problem, 'parameters', None) or [])
        if getattr(parameter, 'selector', None) is not None
        for descriptor in (getattr(parameter, 'value_descriptors', None) or [])
    }
    if registered_comfort_standards():
        signature['comfort_standards'] = _value_signature(list(registered_comfort_standards().values()))
    return {part: value for (part, value) in signature.items() if value}


def _problem_signature(problem: Any) -> dict:
    """The problem of an optimisation in the signature of its checkpoints (``run_optimisation``), so that a resume with
    another problem (other parameters, objectives, directions, constraints, bounds or add_outputs) starts from scratch
    instead of reusing the cases computed with the old one (found by the review of 2026-11-18). Read defensively: the
    names of the parts of the problem (``problem.names``), and its readers and parameters where it has them."""
    if problem is None:
        return {}
    names = getattr(problem, 'names', None)

    def part_names(part: str) -> Optional[list]:
        try:
            return [str(name) for name in names(part)] if callable(names) else None
        except Exception:  # noqa: BLE001 (a problem without that part)
            return None

    def readers(attribute: str, part: Optional[str]) -> Optional[list]:
        values = getattr(problem, attribute, None)
        if isinstance(values, (list, tuple)):
            return [_reader_signature(value) for value in values]
        return part_names(part) if part else None

    return {'problem': {
        'inputs': part_names('inputs'),
        'parameters': _parameters_signature(getattr(problem, 'parameters', None)),
        'outputs': readers('outputs', 'outputs'),
        'minimize_outputs': [str(value) for value in (getattr(problem, 'minimize_outputs', None) or [])],
        'constraints': readers('constraints', 'constraints'),
        'constraint_bounds': [str(bound) for bound in (getattr(problem, 'constraint_bounds', None) or [])],
        'add_outputs': readers('add_outputs', None) or [],
    }}


class CheckpointsMixin:
    """The checkpoints of the runs (a base of ``SimulationBase``)."""

    def _parts_of_the_problem(self) -> dict:
        """The parameters of ``set_parameters()`` and the outputs of ``set_output_readers()`` that the session has now
        (:meth:`_check_problem_is_that_of_the_session`)."""
        parts = {'set_parameters()': getattr(self, 'parameters_list', None),
                 'set_output_readers()': getattr(self, 'sim_outputs', None)}
        return {method: list(part) if isinstance(part, (list, tuple)) else [] for (method, part) in parts.items()}

    def _copies_of_the_parts(self) -> dict:
        """Those of :meth:`_parts_of_the_problem`, each one with a copy of it as it is before the problem has it: besos
        numbers the names that several outputs share, and a reader of the user can change while it reads."""
        # Seconds for each model, if an object of the user has them
        not_copied = [self, getattr(self, 'building', None), *(getattr(self, 'buildings', None) or [])]

        def copied(part: Any) -> Any:
            for copy_of in (lambda value: copy.deepcopy(value, {id(one): one for one in not_copied}), copy.copy):
                try:
                    return copy_of(part)
                except Exception:  # noqa: BLE001 (what a class of the user raises when it cannot be copied)
                    continue
            return part

        return {method: [(part, copied(part)) for part in parts]
                for (method, parts) in self._parts_of_the_problem().items()}

    def _check_problem_is_that_of_the_session(self, context: str, outputs: bool = True) -> None:
        """Raise a ``ValueError`` if ``set_parameters()`` or ``set_output_readers()`` were called again after
        ``set_problem()``, with other parameters or other outputs: the problem goes on with those of before (until
        2026-12-31, a parametric study gave the values of the new outputs under the names of the old ones, and the
        samplings drew their plans in the old ranges).

        :param context: The method that is called.
        :param outputs: Whether it uses the outputs of the problem, besides its parameters.
        """
        (problem, before) = getattr(self, '_problem_made_from', None) or (None, None)
        if problem is None or problem is not getattr(self, 'problem', None):
            return  # Not a problem of set_problem()

        # The session itself, which a function of the user can use, is not looked into: it changes with the outputs and
        # with each run
        signatures = {'set_parameters()': lambda parameter: _parameters_signature([parameter], (self,)),
                      'set_output_readers()': lambda reader: _reader_signature(reader, (self,))}
        changed = []
        for (method, now) in self._parts_of_the_problem().items():
            if method == 'set_output_readers()' and not outputs:
                continue
            (then, signature) = (before[method], signatures[method])
            # The same objects, or others that say the same as they did (the cell of a notebook that is run again)
            if len(now) != len(then) or any(
                    one is not other and signature(one) not in (signature(before_it), signature(other))
                    for (one, (other, before_it)) in zip(now, then)):
                changed.append(method)
        if changed:
            raise ValueError(f"{context}: {' and '.join(changed)} {'was' if len(changed) == 1 else 'were'} called again "
                             f'after set_problem(), with other values, and the problem still has those of before. Call '
                             f'set_problem() again.')

    def _serialize_problem_outputs(self) -> list[dict]:
        """Serialize outputs/readers so worker processes can reconstruct MeterReader/
        VariableReader objects instead of losing type information.
        
        Usage
        -----
        Use `SimulationBase._serialize_problem_outputs` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._serialize_problem_outputs()
        """
        output_names = self.problem.names('outputs') if hasattr(self, 'problem') and hasattr(self.problem, 'names') else []
        sim_outputs = getattr(self, 'sim_outputs', None)
        problem_outputs = getattr(getattr(self, 'problem', None), 'outputs', None)
        (made, _) = getattr(self, '_problem_made_from', None) or (None, None)
        if isinstance(problem_outputs, list) and len(problem_outputs) == len(output_names) and (
                made is None or made is not self.problem  # A problem of the user, with readers of its own
                # Some outputs of the simulation are only shown (set_problem): they are among the add_outputs
                or isinstance(sim_outputs, list) and len(output_names) != len(sim_outputs)):
            sim_outputs = problem_outputs
        return self._serialize_output_readers(sim_outputs, output_names)

    def _serialize_problem_add_outputs(self) -> list[dict]:
        """Serialize `problem.add_outputs` readers for worker-safe transport.

        Parameters
        ----------
        None
            Uses `self.problem.add_outputs` and derived output names.

        Returns
        -------
        list[dict]
            Serialized add-output reader specifications.

        Usage
        -----
        Internal helper used by multiprocessing worker dispatch.

        Examples
        --------
        add_specs = self._serialize_problem_add_outputs()
        """
        add_outputs = getattr(getattr(self, 'problem', None), 'add_outputs', None)
        add_output_names = self._get_problem_add_output_names()
        return self._serialize_output_readers(add_outputs, add_output_names)

    def _get_problem_add_output_names(self) -> list:
        """List names defined for `problem.add_outputs` readers.

        Parameters
        ----------
        None
            Uses `self.problem.add_outputs`.

        Returns
        -------
        list
            Add-output names in current problem order.

        Usage
        -----
        Internal helper used by serialization and worker output mapping.

        Examples
        --------
        names = self._get_problem_add_output_names()
        """
        add_outputs = getattr(getattr(self, 'problem', None), 'add_outputs', None)
        if not isinstance(add_outputs, list):
            return []
        names = []
        for obj in add_outputs:
            names.append(getattr(obj, 'name', None))
        return names

    @staticmethod
    def _serialize_output_readers(readers: Any, output_names: Optional[list] = None) -> list[dict]:
        """Serialize output-reader objects into transportable dictionaries.

        Parameters
        ----------
        readers : Any
            Reader list (MeterReader/VariableReader) or compatible objects.
        output_names : Optional[list]
            Optional fallback names aligned with reader order.

        Returns
        -------
        list[dict]
            Serialized reader descriptors with kind, identifiers and reducer; that of a reader of a class of the user
            has the reader itself.

        Usage
        -----
        Used by worker-based execution to reconstruct reader objects remotely.

        Examples
        --------
        specs = SimulationBase._serialize_output_readers(readers, output_names)
        """
        specs: list[dict] = []
        if output_names is None:
            output_names = []
        if not isinstance(readers, list) or len(readers) == 0:
            return specs

        for idx, obj in enumerate(readers):
            if _readers_with_model_state([obj]):
                # Its worker would rebuild it as a plain VariableReader (the sum of the values of its first output)
                # without its setup
                raise ValueError(
                    f"{getattr(obj, 'name', obj)}: the simulations of run_parametric_simulation cannot read a "
                    f"{type(obj).__name__}, a reader that the evaluators of run_optimisation set up with their models "
                    f"(as an objective, a constraint or an add_output); {obj.PARAMETRIC_ALTERNATIVE}")
            output_name = output_names[idx] if idx < len(output_names) else getattr(obj, 'name', None)
            if _is_reader_of_the_user(obj):
                # It goes as it is: one of besos made from its output would not read it in its way
                specs.append({'kind': 'of the user', 'reader': obj, 'output_name': output_name})
                continue
            # BESOS EPReader stores the reducer in `_process` (not `func`).
            # Keep fallbacks for compatibility with any custom reader wrappers.
            func_attr = getattr(obj, '_process', None)
            if func_attr is None:
                func_attr = getattr(obj, 'func', None)
            if func_attr is None and hasattr(obj, '_func'):
                func_attr = getattr(obj, '_func')

            serialized_func = _serialize_output_func(func_attr)

            if hasattr(obj, 'key_name'):
                specs.append({
                    'kind': 'meter',
                    'key_name': getattr(obj, 'key_name', None),
                    'frequency': getattr(obj, 'frequency', None),
                    'output_name': output_name,
                    'func': serialized_func,
                })
            elif hasattr(obj, 'key_value') and hasattr(obj, 'variable_name'):
                specs.append({
                    'kind': 'variable',
                    'key_value': getattr(obj, 'key_value', None),
                    'variable_name': getattr(obj, 'variable_name', None),
                    'frequency': getattr(obj, 'frequency', None),
                    'output_name': output_name,
                    'func': serialized_func,
                })
            else:
                specs.append({
                    'kind': 'unknown',
                    'output_name': output_name,
                })
            if getattr(obj, '_accim_idfs', None) is not None:
                # The IDFs that its table names: the others may not have the output (_reader_for_idf)
                specs[-1]['idfs'] = list(obj._accim_idfs)
        return specs

    @staticmethod
    def _normalize_signature_value(value: Any) -> Any:
        """Normalize values so task signatures are stable across runs/processes.
        
        Parameters
        ----------
        value : Any
            Value of an input or of the content of a task: a scalar, a path, a list, a tuple or a dict.
        
        Usage
        -----
        Use `SimulationBase._normalize_signature_value` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._normalize_signature_value(value=...)
        """
        # Imported here because main imports this module
        from accim.parametric_and_optimisation.main import SimulationBase
        if isinstance(value, dict):
            return {
                str(k): SimulationBase._normalize_signature_value(v)
                for (k, v) in sorted(value.items(), key=lambda kv: str(kv[0]))
            }
        if isinstance(value, (list, tuple)):
            return [SimulationBase._normalize_signature_value(v) for v in value]
        if isinstance(value, os.PathLike):
            return os.fspath(value)
        if isinstance(value, np.generic):
            return value.item()
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            # The array that pd.isna gives for a list or an array has no truth value: it is not a missing value
            pass
        return value

    @staticmethod
    def _content_digest(path: Any, idf: bool = False) -> Optional[str]:
        """The SHA-256 of the content of a file, or None if it is not a file.

        With ``idf=True``, of the objects of the IDF only (without its comments and spaces), so that the same model
        saved again (the IDF backup of each run, for instance) gives the same digest. The path of a file that an object
        reads counts as its name and its content, since the folder of a study may be in another place when it is
        resumed.
        """
        try:
            if path is None or not os.path.isfile(path):
                return None
            with open(path, 'rb') as file:
                data = file.read()
        except (OSError, TypeError, ValueError):
            return None
        if idf:
            text = data.decode('latin-1').replace('\r\n', '\n')
            text = '\n'.join(line.split('!', 1)[0] for line in text.split('\n'))
            (objects, digests) = ([], {})
            for block in text.split(';'):
                fields = [field.strip() for field in block.split(',')]
                if fields[0].lower() in _TYPES_WITH_FILES:
                    fields = [f'{os.path.basename(field)} {CheckpointsMixin._content_digest_once(field, digests)}'
                              if os.path.isfile(field) else field for field in fields]
                if any(fields):
                    objects.append(','.join(fields))
            data = ';'.join(objects).encode('latin-1')
        return hashlib.sha256(data).hexdigest()

    @classmethod
    def _content_digest_once(cls, path: Any, digests: dict, idf: bool = False) -> Optional[str]:
        """:meth:`_content_digest`, which reads each file once for the same ``digests``, where it keeps them."""
        if (path, idf) not in digests:
            digests[(path, idf)] = cls._content_digest(path, idf=idf)
        return digests[(path, idf)]

    @classmethod
    def _schedule_files_digests(cls, building: Any, digests: Optional[dict] = None) -> dict:
        """The digests of the files that the objects of a model name (:func:`_files_of_model`), those of its schedules
        and of its tables among them, ``{'schedule_files': [(name, digest), ...]}``, or an empty dictionary without
        them: the simulations change with these files, and the IDF only has their paths.

        :param digests: The digests of the files already read (:meth:`_content_digest_once`).
        """
        digests = {} if digests is None else digests
        files = [(os.path.basename(path), cls._content_digest_once(path, digests))
                 for path in _files_of_model(building)]
        return {'schedule_files': files} if files else {}

    @classmethod
    def _files_digests(cls, values: Any, digests: Optional[dict] = None) -> dict:
        """The digests of the values that are the path of a file, ``{path: digest}``: a parameter can choose the file of
        a schedule, for instance, whose content can change.

        :param values: The values of the parameters in a row of a plan, or the options of a parameter.
        :param digests: The digests of the files already read (:meth:`_content_digest_once`).
        """
        digests = {} if digests is None else digests
        paths = [os.fspath(value) for value in values if isinstance(value, (str, os.PathLike))]
        files = {str(path): cls._content_digest_once(path, digests) for path in paths}
        return {path: digest for (path, digest) in files.items() if digest is not None}

    @staticmethod
    def _build_parametric_task_signature(
        idf_basename: str,
        epw: str,
        problem_names_inputs: list,
        row_dict: dict,
        content: Optional[dict] = None,
    ) -> str:
        """Build a deterministic signature for a parametric task row.

        A resumed run skips the tasks whose signatures are in its checkpoint, so the signatures of
        ``run_parametric_simulation`` also have the ``content`` of the task: the digests of the IDF, of the EPW and of
        the files that the model and the row name (see ``_content_digest``), the outputs and the parameters (see
        ``_reads_signature``). Without it, a resumed run would reuse the results of a model, a file or outputs that
        changed under the same names.

        Parameters
        ----------
        idf_basename : str
            The name of the IDF of the task.
        epw : str
            The EPW of the task.
        problem_names_inputs : list
            The names of the parameters of the problem.
        row_dict : dict
            The values of the parameters of the task.
        content : dict, optional
            What else identifies the task (for instance, ``{'idf': digest, 'epw': digest, 'outputs': [...]}``).

        Examples
        --------
        result = self._build_parametric_task_signature(idf_basename=..., epw=..., problem_names_inputs=..., ...)
        """
        # Imported here because main imports this module
        from accim.parametric_and_optimisation.main import SimulationBase
        payload_inputs = {
            str(name): SimulationBase._normalize_signature_value(row_dict.get(name))
            for name in problem_names_inputs
        }
        payload = {
            'idf': str(idf_basename),
            'epw': str(epw),
            'inputs': payload_inputs,
        }
        if content is not None:
            payload['content'] = SimulationBase._normalize_signature_value(content)
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=True, default=str)
        return hashlib.sha1(serialized.encode('utf-8')).hexdigest()

    @staticmethod
    def _default_parametric_checkpoint_path(out_dir: str) -> str:
        """Build the default parametric checkpoint path.

        Parameters
        ----------
        out_dir : str
            Base output directory of the parametric run.

        Returns
        -------
        str
            Absolute checkpoint path for latest parametric state.

        Usage
        -----
        Internal helper for resume/checkpoint workflows.

        Examples
        --------
        checkpoint = SimulationBase._default_parametric_checkpoint_path('param_results')
        """
        return os.path.abspath(
            os.path.join(out_dir, 'outputs_param_simulation_checkpoint_latest.pkl')
        )

    @staticmethod
    def _default_parametric_batches_dir(out_dir: str) -> str:
        """Build the default directory for parametric batch chunks.

        Parameters
        ----------
        out_dir : str
            Base output directory of the parametric run.

        Returns
        -------
        str
            Absolute path to the batch-chunk folder.

        Usage
        -----
        Internal helper for batch persistence during long runs.

        Examples
        --------
        batches_dir = SimulationBase._default_parametric_batches_dir('param_results')
        """
        return os.path.abspath(
            os.path.join(out_dir, 'outputs_param_simulation_batches')
        )

    @staticmethod
    def _save_parametric_batch_chunk(
        batch_results: Union[pd.DataFrame, list],
        batches_dir: str,
        batch_idx: int,
        file_prefix: str = 'outputs_param_simulation_batch',
    ) -> Optional[str]:
        """Persist a batch chunk to disk and return its absolute pickle path.
        
        Parameters
        ----------
        batch_results : Any
            Results of the batch: a table, or a list with a dict for each simulation. Without any, no file is written.
        batches_dir : Any
            Path-like value used by this routine.
        batch_idx : Any
            Number of the batch, written with five digits in the name of the file.
        file_prefix : Any
            Start of the name of the file ('outputs_param_simulation_batch' by default).
        
        Usage
        -----
        Use `SimulationBase._save_parametric_batch_chunk` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._save_parametric_batch_chunk(batch_results=..., batches_dir=..., batch_idx=..., ...)
        """
        if isinstance(batch_results, pd.DataFrame):
            batch_df = batch_results.copy()
        else:
            batch_df = pd.DataFrame(batch_results)

        if len(batch_df) == 0:
            return None

        if '_accim_task_signature' in batch_df.columns:
            batch_df['_accim_task_signature'] = batch_df['_accim_task_signature'].astype(str)
            batch_df = batch_df.drop_duplicates(
                subset=['_accim_task_signature'],
                keep='last',
            ).reset_index(drop=True)

        os.makedirs(batches_dir, exist_ok=True)
        import datetime

        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        chunk_name = f'{file_prefix}_{int(batch_idx):05d}_{timestamp}.pkl'
        chunk_path = os.path.abspath(os.path.join(batches_dir, chunk_name))
        chunk_tmp_path = f'{chunk_path}.tmp'
        batch_df.to_pickle(chunk_tmp_path)
        os.replace(chunk_tmp_path, chunk_path)
        return chunk_path

    @staticmethod
    def _load_parametric_checkpoint_state(checkpoint_path: str, epws: Any = ()) -> dict:
        """Load parametric checkpoint in either legacy-DataFrame format or the
        new state-dict format.
        
        Parameters
        ----------
        checkpoint_path : Any
            Path-like value used by this routine.
        epws : Any
            The weather files of the run: the plan of the checkpoint gets their paths in the place of those that it has
            in another folder.
        
        Usage
        -----
        Use `SimulationBase._load_parametric_checkpoint_state` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._load_parametric_checkpoint_state(checkpoint_path=...)
        """
        payload = read_pickle_of_any_system(checkpoint_path)

        if isinstance(payload, pd.DataFrame):
            legacy_df = payload.copy()
            if '_accim_task_signature' not in legacy_df.columns:
                return {
                    'completed_signatures': set(),
                    'batch_pickles': [],
                    'legacy_results_df': None,
                    'total_tasks': None,
                    'completed_tasks': None,
                    'input_plan': None,
                }

            legacy_df['_accim_task_signature'] = legacy_df['_accim_task_signature'].astype(str)
            legacy_df = legacy_df.drop_duplicates(
                subset=['_accim_task_signature'],
                keep='last',
            ).reset_index(drop=True)
            return {
                'completed_signatures': set(legacy_df['_accim_task_signature'].tolist()),
                'batch_pickles': [],
                'legacy_results_df': legacy_df,
                'total_tasks': None,
                'completed_tasks': int(len(legacy_df)),
                'input_plan': None,
            }

        if not isinstance(payload, dict):
            raise ValueError(
                'Parametric checkpoint must contain a DataFrame (legacy) or a dictionary payload.'
            )

        completed_signatures_raw = payload.get('completed_signatures', [])
        if isinstance(completed_signatures_raw, (set, tuple)):
            completed_signatures_raw = list(completed_signatures_raw)
        if not isinstance(completed_signatures_raw, list):
            completed_signatures_raw = []

        completed_signatures = {
            str(signature)
            for signature in completed_signatures_raw
            if signature is not None and str(signature).strip() != ''
        }

        batch_pickles_raw = payload.get('batch_pickles', [])
        if isinstance(batch_pickles_raw, (set, tuple)):
            batch_pickles_raw = list(batch_pickles_raw)
        if not isinstance(batch_pickles_raw, list):
            batch_pickles_raw = []

        batch_pickles = []
        for entry in batch_pickles_raw:
            if isinstance(entry, (str, os.PathLike)):
                batch_pickles.append(os.path.abspath(os.fspath(entry)))

        input_plan_raw = payload.get('input_plan')
        input_plan = input_plan_raw.copy() if isinstance(input_plan_raw, pd.DataFrame) else None
        if input_plan is not None and 'epw' in input_plan.columns:
            moved = _moved_files(input_plan['epw'].dropna(), epws)
            if moved:
                input_plan['epw'] = [moved.get(str(epw), epw) for epw in input_plan['epw']]

        return {
            'completed_signatures': completed_signatures,
            'batch_pickles': batch_pickles,
            'legacy_results_df': None,
            'total_tasks': payload.get('total_tasks'),
            'completed_tasks': payload.get('completed_tasks'),
            'input_plan': input_plan,
        }

    @staticmethod
    def _parametric_plans_match(
        provided_df: Optional[pd.DataFrame],
        checkpoint_df: Optional[pd.DataFrame],
    ) -> bool:
        """Best-effort comparison of two parametric sampling plans.

        Used to detect whether the ``df`` passed to
        :meth:`run_parametric_simulation` is the exact same sampling plan
        that was stored in a resume checkpoint. Non-deterministic samplers
        (for example :meth:`sampling_lhs`, which has no fixed random seed)
        produce different values on every call, so this comparison is what
        allows accim to detect that mismatch instead of silently failing to
        resume.

        Parameters
        ----------
        provided_df : Any
            The DataFrame passed by the caller (or resolved from
            ``self.parameters_values_df``).
        checkpoint_df : Any
            The sampling plan previously stored inside a checkpoint.

        Returns
        -------
        bool
            True when both plans have the same columns, shape and values
            (within floating-point tolerance). False otherwise, including
            when either input is not a DataFrame.

        Usage
        -----
        Internal helper for resume/checkpoint plan-reconciliation.
        """
        if not isinstance(provided_df, pd.DataFrame) or not isinstance(checkpoint_df, pd.DataFrame):
            return False
        if provided_df.shape != checkpoint_df.shape:
            return False
        try:
            left = provided_df.reset_index(drop=True)
            right = checkpoint_df.reset_index(drop=True)
            if sorted(map(str, left.columns)) != sorted(map(str, right.columns)):
                return False
            right = right[left.columns]
            pd.testing.assert_frame_equal(
                left,
                right,
                check_dtype=False,
                check_exact=False,
                rtol=1e-09,
                atol=1e-12,
            )
            return True
        except Exception:
            return False

    @staticmethod
    def _rows_of_plan_in(plan: pd.DataFrame, other: pd.DataFrame) -> int:
        """How many rows of a plan are in another one (in their common columns, with 12 significant digits)."""
        columns = [column for column in plan.columns if column in other.columns]
        if not columns:
            return 0

        def _keys(table):
            return [
                tuple(float(f'{value:.12g}') if isinstance(value, (int, float, np.number)) else str(value)
                      for value in row)
                for row in table[columns].itertuples(index=False, name=None)
            ]
        rows_of_other = set(_keys(other))
        return sum(key in rows_of_other for key in _keys(plan))

    def _plan_of_resume(
        self,
        plan: pd.DataFrame,
        checkpoint_plan: pd.DataFrame,
        checkpoint_path: str,
        resume_plan_source: str,
    ) -> pd.DataFrame:
        """The plan of a call that resumes a checkpoint made with another plan: that of the call or that of the
        checkpoint, with a warning that says which one.

        :raises ValueError: if the checkpoint is not of the same study: its parameters are not those of the call, or
            no row of the plan of the call is in its plan (unless both were drawn with the same random sampling, or
            ``resume_plan_source`` says which plan to use).
        """
        given = set(plan.columns)
        differences = (
            [name for name in self._get_problem_input_names() if name not in checkpoint_plan.columns]
            + [name for name in checkpoint_plan.columns if name not in given and name not in ('epw', 'idf')]
        )
        if differences:
            raise ValueError(
                f'The checkpoint at {checkpoint_path} is not of this study: its plan and this call do not have the '
                f'same parameters ({differences}). Run without resume_from_checkpoint, or give the checkpoint of this '
                'study.'
            )

        if resume_plan_source == 'provided':
            warnings.warn(
                "The provided 'df' does not match the sampling plan stored in the "
                f"checkpoint at {checkpoint_path} (e.g. a sampling method such as "
                "sampling_lhs() was called again and produced new random values). "
                "Because resume_plan_source='provided', the newly provided 'df' will "
                "be used, but task signatures likely will NOT match previously "
                "completed tasks, so resume may re-run everything. Use "
                "resume_plan_source='checkpoint' to reuse the "
                "original plan and make resume work reliably.",
                UserWarning,
                stacklevel=find_stack_level(),
            )
            return plan

        def _sampling(table):
            sampling = sampling_plans.sampling_of(table) or {}
            return {name: value for name, value in sampling.items() if name != 'seed'}
        drawn_again = _sampling(plan).get('method') in ('lhs', 'sobol', 'morris') \
            and _sampling(plan) == _sampling(checkpoint_plan) and self._is_drawn_as(plan, checkpoint_plan)
        if drawn_again or resume_plan_source == 'checkpoint':
            warnings.warn(
                "The provided 'df' does not match the sampling plan stored in the "
                f"checkpoint at {checkpoint_path} (e.g. a sampling method such as "
                "sampling_lhs() was called again and produced new random values). "
                "To make resume_from_checkpoint work correctly, accim is reusing the "
                "ORIGINAL sampling plan stored in the checkpoint instead of the newly "
                "provided 'df'. Pass resume_plan_source='provided' to force using the "
                "new 'df' instead (this will likely make resume re-run everything).",
                UserWarning,
                stacklevel=find_stack_level(),
            )
            return checkpoint_plan

        common = self._rows_of_plan_in(plan, checkpoint_plan)
        if common == 0 and _sampling(plan).get('method') in ('lhs', 'sobol', 'morris'):
            raise ValueError(
                f'The checkpoint at {checkpoint_path} is of another plan: none of the {len(plan)} rows of the plan of '
                'this call, which a random sampling drew, is in it, and the sampling is not the same one (its method, '
                'its arguments, the ranges of the parameters or the m-n filter). Run without resume_from_checkpoint, or '
                "in another out_dir; to go on with the plan of the checkpoint, use resume_plan_source='checkpoint'."
            )
        if common == 0:
            raise ValueError(
                f'The checkpoint at {checkpoint_path} is of another plan: none of the {len(plan)} rows of the plan of '
                f'this call is among its {len(checkpoint_plan)} rows. Run without resume_from_checkpoint, or in another '
                "out_dir; to go on with the plan of the checkpoint instead of that of the call, use "
                "resume_plan_source='checkpoint'."
            )
        warnings.warn(
            f'The plan of this call is not that of the checkpoint at {checkpoint_path}: {common} of its {len(plan)} '
            'rows are in it. The plan of the call is used, and only the results of its rows are taken from the '
            "checkpoint. To go on with the plan of the checkpoint, use resume_plan_source='checkpoint'.",
            UserWarning,
            stacklevel=find_stack_level(),
        )
        return plan

    def _is_drawn_as(self, plan: pd.DataFrame, other: pd.DataFrame) -> bool:
        """Whether two plans of the same random sampling were drawn in the same ranges and with the same m-n filter, so
        one can take the place of the other. A plan of an earlier version does not say them: then, whether its values
        are in the ranges of the parameters of now."""
        (domain, other_domain) = (sampling_plans.domain_of(plan), sampling_plans.domain_of(other))
        if domain is not None and other_domain is not None:
            return domain == other_domain
        for (name, (lowest, highest)) in self._domain_of_plan()['ranges'].items():
            if name in other.columns:
                values = pd.to_numeric(other[name], errors='coerce')
                margin = 1e-9 * max(abs(lowest), abs(highest), 1.0)
                if (values < lowest - margin).any() or (values > highest + margin).any():
                    return False
        return True

    def _checkpoint_path_of_run(
        self,
        checkpoint_path: str,
        plan: pd.DataFrame,
        task_signatures: set,
        resume_requested: bool,
        epws: Any = (),
    ) -> str:
        """Where a run that did not ask for a new checkpoint writes its own: ``checkpoint_path``, or another file
        beside it if that one has the results of another study, which would be lost.

        If the run resumes a checkpoint that has none of its simulations, that of the run takes its path and the other
        one gets another name, with a warning that says it (as in the optimisations): the next resume finds that of the
        run.

        :param plan: the plan of the run.
        :param task_signatures: the signatures of all its tasks.
        :param resume_requested: whether the run resumes the checkpoint of that path (then it is only kept if it has
            results that are not of this run).
        :param epws: the weather files of the run.
        """
        if not os.path.exists(checkpoint_path):
            return checkpoint_path
        try:
            state = self._load_parametric_checkpoint_state(checkpoint_path=checkpoint_path, epws=epws)
        except Exception:  # noqa: BLE001 (any error of a file that is not a checkpoint of this version)
            if resume_requested:
                return checkpoint_path  # The resume has already said that it cannot be read, and starts again
            state = None
        if state is not None:
            has_other_results = bool(state['completed_signatures'] - task_signatures)
            if resume_requested and has_other_results and not state['completed_signatures'] & task_signatures:
                kept_path = self._set_checkpoint_aside(checkpoint_path)
                warnings.warn(
                    'The checkpoint has none of the simulations of this run, which starts from scratch. The '
                    f'checkpoint that was there is now {kept_path}: to resume that study, give its path in '
                    'resume_from_checkpoint.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
                return checkpoint_path
            same_plan = self._parametric_plans_match(plan, state['input_plan'])
            keep = has_other_results and not same_plan if resume_requested else has_other_results or not same_plan
            if not keep:
                return checkpoint_path
        import datetime
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        folder = os.path.dirname(checkpoint_path)
        return os.path.join(folder, f'outputs_param_simulation_checkpoint_{timestamp}.pkl')

    @staticmethod
    def _weather_files_of_batches(batch_pickles: list) -> list:
        """The names of the weather files in the results of the batches of a checkpoint, that is, their paths without
        the extension .epw."""
        tables = map(read_pickle_of_any_system, batch_pickles)
        return list(dict.fromkeys(str(epw) for table in tables if 'epw' in getattr(table, 'columns', ())
                                  for epw in table['epw'].dropna().unique()))

    @staticmethod
    def _merge_parametric_batch_pickles(batch_pickles: list, signatures: Optional[set] = None) -> pd.DataFrame:
        """Merge persisted parametric batch pickle files into a single DataFrame.
        
        Parameters
        ----------
        batch_pickles : Any
            Paths of the pickle files of the batches; those that do not exist are left out with a warning.
        signatures : Any
            Signatures of the simulations of a run (None for all): the others of its checkpoint are left out, with the
            columns that only they have, such as the outputs that the run does not read.
        
        Usage
        -----
        Use `SimulationBase._merge_parametric_batch_pickles` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._merge_parametric_batch_pickles(batch_pickles=...)
        """
        if len(batch_pickles) == 0:
            return pd.DataFrame()

        frames = []
        for pickle_path in batch_pickles:
            if not isinstance(pickle_path, (str, os.PathLike)):
                continue
            path = os.path.abspath(os.fspath(pickle_path))
            if not os.path.exists(path):
                warnings.warn(
                    f'Batch pickle not found during merge: {path}',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
                continue
            chunk_df = read_pickle_of_any_system(path)
            if signatures is not None and '_accim_task_signature' in getattr(chunk_df, 'columns', ()):
                # (Series.isin() would read all the signatures of the run again for each batch)
                of_run = [signature in signatures for signature in chunk_df['_accim_task_signature'].astype(str)]
                chunk_df = chunk_df[np.array(of_run, dtype=bool)]
            if isinstance(chunk_df, pd.DataFrame) and len(chunk_df) > 0:
                # The folder of the results, where the one of the batches is, may have been moved
                chunk_df = chunk_df.copy()
                find_moved_simulations(chunk_df, os.path.dirname(os.path.dirname(path)))
                frames.append(chunk_df)

        if len(frames) == 0:
            return pd.DataFrame()

        merged_df = pd.concat(frames, ignore_index=True)
        if '_accim_task_signature' in merged_df.columns:
            merged_df['_accim_task_signature'] = merged_df['_accim_task_signature'].astype(str)
            merged_df = merged_df.drop_duplicates(
                subset=['_accim_task_signature'],
                keep='last',
            ).reset_index(drop=True)

        return merged_df

    @staticmethod
    def _save_parametric_checkpoint(
        all_results: list,
        checkpoint_path: str,
        total_tasks: int,
        completed_tasks: int,
        completed_signatures: Optional[set] = None,
        batch_pickles: Optional[list] = None,
        input_plan: Optional[pd.DataFrame] = None,
    ) -> int:
        """Persist current parametric results state for crash-safe resume.
        
        Parameters
        ----------
        all_results : Any
            Results of the simulations, saved in the checkpoint only if neither completed_signatures nor batch_pickles
            is given.
        checkpoint_path : Any
            Path-like value used by this routine.
        total_tasks : Any
            Number of simulations of the run.
        completed_tasks : Any
            Number of simulations already done.
        completed_signatures : Any
            Signatures of the simulations already done, by which a resume knows them.
        batch_pickles : Any
            Paths of the pickle files with the results of the batches already done.
        input_plan : Any
            Optional sampling plan (the ``df`` used for this run) persisted
            alongside the checkpoint so a later session can detect and
            recover from a non-deterministic re-sample (see
            `SimulationBase._parametric_plans_match`).
        
        Usage
        -----
        Use `SimulationBase._save_parametric_checkpoint` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._save_parametric_checkpoint(all_results=..., checkpoint_path=..., total_tasks=..., ...)
        """
        import datetime

        checkpoint_tmp_path = f'{checkpoint_path}.tmp'
        meta_rows = 0
        if completed_signatures is not None or batch_pickles is not None:
            signatures_list = sorted(
                {
                    str(signature)
                    for signature in (completed_signatures or set())
                    if signature is not None and str(signature).strip() != ''
                }
            )
            normalized_pickles = []
            for pickle_path in (batch_pickles or []):
                if isinstance(pickle_path, (str, os.PathLike)):
                    normalized_pickles.append(os.path.abspath(os.fspath(pickle_path)))
            payload = {
                'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
                'checkpoint_path': checkpoint_path,
                'checkpoint_format': 'state_v2',
                'completed_signatures': signatures_list,
                'batch_pickles': normalized_pickles,
                'completed_tasks': int(completed_tasks),
                'total_tasks': int(total_tasks),
                'input_plan': input_plan.copy() if isinstance(input_plan, pd.DataFrame) else None,
            }
            pd.to_pickle(payload, checkpoint_tmp_path)
            meta_rows = int(len(signatures_list))
        else:
            checkpoint_df = pd.DataFrame(all_results)
            if '_accim_task_signature' in checkpoint_df.columns:
                checkpoint_df = checkpoint_df.drop_duplicates(
                    subset=['_accim_task_signature'],
                    keep='last',
                ).reset_index(drop=True)
            checkpoint_df.to_pickle(checkpoint_tmp_path)
            meta_rows = int(len(checkpoint_df))

        os.replace(checkpoint_tmp_path, checkpoint_path)

        meta_payload = {
            'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
            'checkpoint_path': checkpoint_path,
            'rows_in_checkpoint': int(meta_rows),
            'completed_tasks': int(completed_tasks),
            'total_tasks': int(total_tasks),
        }
        meta_path = f'{checkpoint_path}.meta.json'
        meta_tmp_path = f'{meta_path}.tmp'
        with open(meta_tmp_path, 'w', encoding='utf-8') as meta_file:
            json.dump(meta_payload, meta_file, indent=2)
        os.replace(meta_tmp_path, meta_path)
        return int(meta_rows)

    @staticmethod
    def _cases_with_the_names_of(cases: dict, contents: dict) -> dict:
        """The cases of the checkpoint of an optimisation, those of the weather files that are in another folder now
        with the names that they have in this call: the cases with the same model, the same file name and the same
        content.

        :param cases: The cases of the checkpoint, by name (``'<idf>::<path of the epw without its extension>'``).
        :param contents: The content of each case of the call, by its name.
        """
        cases = dict(cases)
        for (case_id, content) in contents.items():
            (idf, epw) = case_id.rsplit('::', 1)
            if case_id in cases or not content['epw']:
                continue
            for other_id in [name for name in cases if name not in contents]:
                (other_idf, other_epw) = other_id.rsplit('::', 1)
                case = cases[other_id]
                if (other_idf, ntpath.basename(other_epw)) == (idf, ntpath.basename(epw)) and isinstance(case, dict) \
                        and case.get('content') == content:
                    del cases[other_id]
                    cases[case_id] = {name: value.assign(epw=epw) if isinstance(value, pd.DataFrame) else value
                                      for (name, value) in {**case, 'epw': epw}.items()}
                    break
        return cases

    @staticmethod
    def _default_optimisation_checkpoint_path(out_dir: str) -> str:
        """Build the default optimisation checkpoint path.

        Parameters
        ----------
        out_dir : str
            Base output directory of the optimisation run.

        Returns
        -------
        str
            Absolute checkpoint path for latest optimisation state.

        Usage
        -----
        Internal helper for optimisation resume support.

        Examples
        --------
        checkpoint = SimulationBase._default_optimisation_checkpoint_path('optim_results')
        """
        return os.path.abspath(
            os.path.join(out_dir, 'outputs_optimisation_checkpoint_latest.pkl')
        )

    @staticmethod
    def _set_checkpoint_aside(checkpoint_path: str) -> str:
        """Give another name to a checkpoint of another study, which the one of this run would replace.

        Parameters
        ----------
        checkpoint_path : str
            Path of the checkpoint.

        Returns
        -------
        str
            Its new path, beside the old one.

        Usage
        -----
        Internal helper of the resumes of the parametric runs and of the optimisations.

        Examples
        --------
        kept_path = SimulationBase._set_checkpoint_aside(checkpoint_path)
        """
        import datetime

        (root, extension) = os.path.splitext(checkpoint_path)
        kept_path = f"{root}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}{extension}"
        os.replace(checkpoint_path, kept_path)
        if os.path.exists(f'{checkpoint_path}.meta.json'):
            os.replace(f'{checkpoint_path}.meta.json', f'{kept_path}.meta.json')
        return kept_path

    @staticmethod
    def _save_optimisation_checkpoint(
        checkpoint_cases: dict,
        checkpoint_path: str,
        total_cases: int,
        completed_cases: int,
        resume_signature: Optional[str] = None,
    ) -> int:
        """Persist optimisation case-level checkpoint state atomically.
        
        Parameters
        ----------
        checkpoint_cases : Any
            Dict with what is saved of each case (a combination of IDF and EPW) already optimised.
        checkpoint_path : Any
            Path-like value used by this routine.
        total_cases : Any
            Number of cases of the optimisation.
        completed_cases : Any
            Number of cases already optimised.
        resume_signature : Any
            Signature of the optimisation, by which a resume knows that the checkpoint is its own.
        
        Usage
        -----
        Use `SimulationBase._save_optimisation_checkpoint` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._save_optimisation_checkpoint(checkpoint_cases=..., checkpoint_path=..., total_cases=..., ...)
        """
        import datetime

        payload = {
            'saved_at': datetime.datetime.now().isoformat(timespec='seconds'),
            'checkpoint_path': checkpoint_path,
            'total_cases': int(total_cases),
            'completed_cases': int(completed_cases),
            'case_count': int(len(checkpoint_cases)),
            'resume_signature': resume_signature,
            'cases': checkpoint_cases,
        }

        checkpoint_tmp_path = f'{checkpoint_path}.tmp'
        pd.to_pickle(payload, checkpoint_tmp_path)
        os.replace(checkpoint_tmp_path, checkpoint_path)

        meta_payload = {
            'saved_at': payload['saved_at'],
            'checkpoint_path': checkpoint_path,
            'total_cases': int(total_cases),
            'completed_cases': int(completed_cases),
            'case_count': int(len(checkpoint_cases)),
            'resume_signature': resume_signature,
        }
        meta_path = f'{checkpoint_path}.meta.json'
        meta_tmp_path = f'{meta_path}.tmp'
        with open(meta_tmp_path, 'w', encoding='utf-8') as meta_file:
            json.dump(meta_payload, meta_file, indent=2)
        os.replace(meta_tmp_path, meta_path)
        return int(len(checkpoint_cases))

    @staticmethod
    def _load_optimisation_checkpoint(checkpoint_path: str) -> dict:
        """Load optimisation checkpoint payload and normalize expected schema.
        
        Parameters
        ----------
        checkpoint_path : Any
            Path-like value used by this routine.
        
        Usage
        -----
        Use `SimulationBase._load_optimisation_checkpoint` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._load_optimisation_checkpoint(checkpoint_path=...)
        """
        payload = read_pickle_of_any_system(checkpoint_path)
        check_checkpoint(checkpoint_path, 'optimisation', content=payload)

        cases = payload.get('cases', payload)
        if not isinstance(cases, dict):
            raise ValueError(
                "Optimisation checkpoint payload key 'cases' must be a dictionary."
            )
        for case in cases.values():
            for table in (case.values() if isinstance(case, dict) else ()):
                if isinstance(table, pd.DataFrame):  # Its folder of results may have been moved
                    find_moved_simulations(table, os.path.dirname(os.path.abspath(checkpoint_path)))

        return {
            'saved_at': payload.get('saved_at'),
            'checkpoint_path': payload.get('checkpoint_path', checkpoint_path),
            'total_cases': payload.get('total_cases'),
            'completed_cases': payload.get('completed_cases'),
            'case_count': payload.get('case_count', len(cases)),
            'resume_signature': payload.get('resume_signature'),
            'cases': cases,
        }
