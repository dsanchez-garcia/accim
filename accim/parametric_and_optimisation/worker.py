"""The simulation of one row of a parametric study in a process, and the readers that it is sent.

The functions are imported from :mod:`accim.parametric_and_optimisation.main`, which is where
``run_parametric_simulation`` and ``set_evaluator`` look them up.
"""

import copy
import io
import os
import pickle
import importlib
import types
from typing import Optional, Any
import warnings
import functools
import pandas as pd
from besos.evaluator import EvaluatorEP
from besos.problem import EPProblem
from besos.objectives import VariableReader, MeterReader
from besos.IO_Objects import Objective
from accim._stack_level import find_stack_level
from accim.parametric_and_optimisation.patches import (
    _ensure_run_building_writes_all_digits, _register_comfort_standards,
)
from accim.parametric_and_optimisation.file_cleanup import prune_simulation_output_files
import accim.parametric_and_optimisation.params_dicts as params_dicts


def _is_empty_func(func_spec: Any) -> bool:
    """Whether a cell of the column ``func`` of a table of outputs is empty: None, a missing value (those of a column
    that the user filled in some rows, or of a table read from a file) or a blank text."""
    if isinstance(func_spec, str):
        return not func_spec.strip()
    return pd.api.types.is_scalar(func_spec) and bool(pd.isna(func_spec))


def _serialize_output_func(func_spec: Any):
    """Serialize output reducer functions so they can be safely sent to workers.
    
    Parameters
    ----------
    func_spec : Any
        Function of an output reader, a text 'module:name', or None; a function that its name does not give back (one
        of a notebook, a method of an object or a ``lambda``) is returned as it is.
    
    Usage
    -----
    Use `_serialize_output_func` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = _serialize_output_func(func_spec=...)
    """
    if _is_empty_func(func_spec):
        return None
    if isinstance(func_spec, str):
        return func_spec
    if not callable(func_spec):
        return func_spec

    module_name = getattr(func_spec, '__module__', None)
    qualname = getattr(func_spec, '__qualname__', None)
    if module_name and qualname and '<locals>' not in qualname and module_name != '__main__':
        name = f"{module_name}:{qualname}"
        try:
            if _resolve_output_func(name) == func_spec:
                return name
        except (ImportError, AttributeError, TypeError):
            pass
    # The name of a method of an object, or of a function without a name of its own (lambda), is not that of it
    return func_spec


def _resolve_output_func(func_spec: Any):
    """Resolve reducer specs to callables; supports 'module.submodule:callable_name'.
    
    Parameters
    ----------
    func_spec : Any
        Text 'module:name' of a function; a function or None is returned as it is.
    
    Usage
    -----
    Use `_resolve_output_func` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = _resolve_output_func(func_spec=...)
    """
    if _is_empty_func(func_spec):
        return None
    if callable(func_spec):
        return func_spec
    if not isinstance(func_spec, str):
        return func_spec
    if ':' not in func_spec:
        raise ValueError(
            "Invalid function spec for output reducer. Use 'module.submodule:callable_name'."
        )

    (module_name, attr_path) = func_spec.split(':', 1)
    module = importlib.import_module(module_name)
    resolved = module
    for attr in attr_path.split('.'):
        resolved = getattr(resolved, attr)
    if not callable(resolved):
        raise TypeError(f"Resolved output reducer '{func_spec}' is not callable.")
    return resolved


class _ReaderThatMayBeEmpty(Objective):
    """The reader of an output in the simulations that may not have it: NaN if they do not, instead of the error of
    besos, which leaves the simulation without the rest of its outputs.

    :param reader: the reader of the output.
    :param of_other_idfs: whether the rows of its table only name other IDFs of the study.
    """

    def __init__(self, reader: Any, of_other_idfs: bool = False):
        super().__init__(name=reader.name)
        self.reader = reader
        self.of_other_idfs = of_other_idfs

    def setup(self, building: Any) -> None:
        self.reader.setup(building)

    def __call__(self, results: Any) -> Any:
        try:
            return self.reader(results)
        except (KeyError, ValueError) as exc:
            (name, frequency) = (self.reader.results_name(), self.reader.frequency)
            (key, _, variable) = name.upper().rpartition(',')
            # The same output with another frequency too, or with another key if the reader has that of all of them
            there = [(output, of) for (output, of) in results if output.upper() == name.upper()
                     or key == '*' and output.upper().endswith(f',{variable}')]
            if (name.upper(), frequency) in {(output.upper(), of) for (output, of) in there} or there and not frequency:
                raise  # The simulation has the output: an error of the function of the reader
            if there and not self.of_other_idfs:
                # The options of the simulation are not what leaves it empty
                raise KeyError(f'{(name, frequency)} is not among the results of the simulation, which has {there}: '
                               f'the key and the frequency of an output are written as there') from exc
            return float('nan')


def _options_of_output(reader: Any) -> str:
    """The options that a simulation needs to have the output of a reader, for the messages, or an empty text if they
    all have it. They are those of some outputs of the EMS of accim: with ``hvac_mode=[1, 2]``, for example, the models
    of natural ventilation do not have those of the automatic opening of the windows (``ventilation_control=4``)."""
    from accim.sim.ems.drift_limiter import OUTPUTS as DRIFT_OUTPUTS
    from accim.sim.ems.outdoor_metric import OUTPUT_PREFIX as METRIC_PREFIX
    from accim.sim.outputs import only_at_timestep

    if not isinstance(reader, VariableReader):
        return ''
    output = str(reader.variable_name).upper()
    if only_at_timestep(output):
        return ('in mixed mode, the automatic opening of the windows (ventilation_control, or pmv_ventilation_control, '
                "4) or the rule (mixed_mode_control, or pmv_mixed_mode_control, 'rule' or 1), each one with its own "
                'outputs')
    if output.startswith(tuple(f'{name}_'.upper() for name in DRIFT_OUTPUTS)):
        return "the limiter of the drift of the setpoints (drift_mode 'rate' or 'window', 1 or 2)"
    if f'{output}_'.startswith(METRIC_PREFIX.upper()):  # That of the building has no zone
        return ('an outdoor temperature that the EMS calculates (that of some values of comfort_standard and '
                'custom_outdoor_metric)')
    return ''


def _reader_for_idf(reader: Any, idf: Optional[str]) -> Any:
    """The reader of an output for the simulations of an IDF: the same one, unless some of them may not have it, because
    the rows of its table only name other IDFs of the study (``set_output_readers`` keeps their names in the reader) or
    because it depends on the options of each simulation (:func:`_options_of_output`)."""
    idfs = getattr(reader, '_accim_idfs', None)
    of_other_idfs = idfs is not None and idf not in idfs
    return _ReaderThatMayBeEmpty(reader, of_other_idfs) if of_other_idfs or _options_of_output(reader) else reader


def _is_reader_of_the_user(reader: Any) -> bool:
    """Whether a reader of an output is of a class of the user, which can read its output in its own way: neither one of
    besos nor one of accim."""
    return isinstance(reader, Objective) and type(reader) not in (Objective, MeterReader, VariableReader)


def _reader_from_spec(spec: dict, idf: Optional[str] = None) -> Any:
    """The reader of an output for the simulations of an IDF, from its description (``_serialize_output_readers``), or
    None if it is not that of a meter, of a variable or of a class of the user."""
    if spec.get('kind') == 'of the user':
        # A copy: with one process, all the simulations have the same object
        return _reader_for_idf(copy.copy(spec['reader']), idf)
    (reader_class, fields) = {'meter': (MeterReader, ('key_name',)),
                              'variable': (VariableReader, ('key_value', 'variable_name'))
                              }.get(str(spec.get('kind', '')).lower(), (None, ()))
    if reader_class is None:
        return None
    arguments = {field: spec.get(field) for field in (*fields, 'frequency')}
    func = _resolve_output_func(spec.get('func'))
    if func is not None:
        arguments['func'] = func
    reader = reader_class(name=spec.get('output_name'), **arguments)
    reader._accim_idfs = spec.get('idfs')
    return _reader_for_idf(reader, idf)


def _readers_with_model_state(readers: Any) -> list:
    """The readers of a list (of a besos problem) that keep the state of the model with which they are set up: those of
    :class:`accim.parametric_and_optimisation.objectives.RunPeriodReader` (``WorstPeriodDeviation`` and, since
    2026-12-12, ``SetComfort``)."""
    from accim.parametric_and_optimisation.objectives import RunPeriodReader

    return [reader for reader in (readers if isinstance(readers, list) else [])
            if isinstance(reader, RunPeriodReader)]


def _problem_for_evaluator(problem: Any, idf: Optional[str] = None, may_be_empty: tuple = ()) -> Any:
    """The problem of a besos evaluator: the problem itself, or, if some of its readers are not the same in the
    evaluators of all the models of a simulation, a shallow copy of it with those of this one:

    - copies of the readers that keep the state of the model with which they are set up (``_readers_with_model_state``),
      and of those of a class of the user, which may do it, so that the evaluators do not share it (each one sets them
      up with its model) and those of the problem stay as they were: a resume compares them;
    - in the lists of ``may_be_empty`` (those of the outputs that are not objectives), the readers of the outputs that
      only other IDFs may have (:func:`_reader_for_idf`)."""
    copied = copy.copy(problem)
    changed = False
    for name in ('outputs', 'constraints', 'add_outputs'):
        readers = getattr(problem, name, None)
        if not isinstance(readers, list):
            continue
        of_model = [copy.copy(reader) if _is_reader_of_the_user(reader) else reader for reader in readers]
        if name in may_be_empty:
            of_model = [_reader_for_idf(reader, idf) for reader in of_model]
        if any(new is not reader for (new, reader) in zip(of_model, readers)):
            setattr(copied, name, of_model)
            changed = True
    return copied if changed else problem


def _set_up_add_outputs(problem: Any, building: Any) -> None:
    """Set up the readers of the outputs of a problem that are only shown (``add_outputs``) with the model of an
    evaluator. besos does it with the objectives and the constraints: it adds to the model the outputs that it lacks,
    and the readers that read something of their model keep it. Without it, all the simulations failed if the model had
    not one of these outputs (until 2027-01-01).

    :param problem: The problem of the evaluator.
    :param building: Its model.
    """
    add_outputs = getattr(problem, 'add_outputs', None)
    for reader in add_outputs if isinstance(add_outputs, (list, tuple)) else []:
        if callable(getattr(reader, 'setup', None)):
            reader.setup(building)


def _check_readers_can_be_sent(specs: list) -> None:
    """Raise a ``ValueError`` if a function or a reader of the outputs cannot be sent to other processes: all their
    simulations would fail.

    :param specs: The descriptions of the readers (``_serialize_output_readers``).
    """
    for spec in specs:
        for (part, what) in (('func', 'function'), ('reader', 'reader')):
            if spec.get(part) is None or isinstance(spec[part], str):
                continue
            try:
                pickle.dumps(spec[part])
            except Exception as exc:  # noqa: BLE001 (what pickle raises depends on the object)
                raise ValueError(
                    f"The {what} of the output {spec.get('output_name')!r} cannot be sent to parallel processes "
                    f'({type(exc).__name__}: {exc}): define it at the top level of a module of your own, with a name '
                    f'(def or class, not lambda), or run with processes=1.') from exc


def _check_parameters_can_be_sent(parameters: list) -> None:
    """Raise a ``ValueError`` if the parameters that are not of accim cannot be sent to other processes, as
    :func:`_check_readers_can_be_sent` does with the outputs.

    :param parameters: The parameters of besos (``_get_additional_problem_parameters``).
    """
    try:
        pickle.dumps(parameters)
    except Exception as exc:
        raise ValueError(
            'The additional parameters of the problem cannot be sent to parallel processes '
            f'({type(exc).__name__}: {exc}). Define the functions of their selectors at module '
            'level, or run with processes=1.'
        ) from exc


def _tell_what_is_of_the_session(specs: list) -> str:
    """Warn if the outputs need functions or classes of ``__main__`` (a notebook, a console or the script that runs):
    pickle only writes their names, and the other processes do not find those of a notebook.

    :param specs: The descriptions of the readers (``_serialize_output_readers``), which can be sent.
    :return: The text of the warning, for the errors of the other processes; empty if they need none.
    """
    names = []

    class _Names(pickle.Pickler):
        def persistent_id(self, value: Any) -> None:
            """Called with each object that is pickled."""
            if isinstance(value, (type, types.FunctionType)) and value.__module__ == '__main__':
                names.append(value.__qualname__)

    for spec in specs:
        _Names(io.BytesIO()).dump((spec.get('func'), spec.get('reader')))
    if not names:
        return ''
    text = (f"The functions or classes of some outputs ({', '.join(dict.fromkeys(names))}) are defined in a notebook, "
            f'in a console or in the script that runs, where the other processes may not find them: put them in a '
            f'module of their own, or use processes=1.')
    warnings.warn(text, UserWarning, stacklevel=find_stack_level())
    return f'{text} '


def _restores_warning_filters(func):
    """Decorate a function so that the warning filters that it sets end with its call (in the process of the user,
    with one process, they would silence every later warning of the session)."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with warnings.catch_warnings():
            return func(*args, **kwargs)
    return wrapper


@_restores_warning_filters
def _run_single_evaluation_worker(
    idf_path: str,
    epw: str,
    epwname: str,
    idf_basename: str,
    out_dir: str,
    problem_names_inputs: list,
    problem_names_outputs: list,
    output_specs: Optional[list],
    add_output_specs: Optional[list],
    add_output_names: list,
    row_dict: dict,
    keep_dirs: bool,
    keep_input: bool,
    sim_files_extensions: Optional[tuple[str, ...]],
    sim_files_policy: str,
    additional_params: Optional[list] = None,
    comfort_standards: Optional[list] = None,
    idf_writer: str = 'eppy_units_table',
) -> dict:
    """Run one evaluation in a worker process and return output values.

    Parameters
    ----------
    idf_path : str
        Path to the IDF file loaded by the worker.
    epw : str
        EPW path passed to BESOS evaluator.
    epwname : str
        EPW label stored in returned metadata.
    idf_basename : str
        Base IDF name stored in returned metadata.
    out_dir : str
        Output directory used for simulation artifacts.
    problem_names_inputs : list
        Ordered list of input variable names.
    problem_names_outputs : list
        Ordered list of primary output names.
    output_specs : Optional[list]
        Serialized output reader specifications for primary outputs.
    add_output_specs : Optional[list]
        Serialized output reader specifications for additional outputs.
    add_output_names : list
        Names of additional outputs expected in the result tuple.
    row_dict : dict
        Input values to write into the worker IDF before simulation.
    keep_dirs : bool
        Whether BESOS simulation directories should be preserved.
    keep_input : bool
        Whether input values should be copied into the output dictionary.
    sim_files_extensions : Optional[tuple[str, ...]]
        Optional simulation-file extension policy for post-run cleanup.
    sim_files_policy : str
        File cleanup strategy used when pruning worker output folders.
    additional_params : Optional[list]
        BESOS ``Parameter`` objects of the problem that are not accim parameters (for
        example a ``FieldSelector`` on a material); the BESOS evaluator applies them.
    comfort_standards : Optional[list]
        The comfort standards defined by their data of the main process
        (``accim.sim.standards.ComfortStandardDefinition``), which a new process does not
        have: they are registered before the parameters are written.
    idf_writer : str
        How eppy writes the model that BESOS simulates (``accim.sim.accis.units_from_table``):
        'eppy_units_table' (the default) or 'eppy'. That of the simulation
        (``SimulationBase.idf_writer``), which a new process does not have.

    Returns
    -------
    dict
        Dictionary with requested outputs and worker metadata (`epw`, `idf`,
        optional `output_dir`, and optional input columns).

    Usage
    -----
    Internal helper invoked by multiprocessing evaluation paths.

    Examples
    --------
    result = _run_single_evaluation_worker(...)
    """
    # Looked up in main at each call: the tests replace them there
    from accim.parametric_and_optimisation.main import _ensure_run_energyplus_copies_in_idf
    import warnings
    warnings.filterwarnings('ignore')
    from besos import config as besos_config
    from besos.evaluator import EvaluatorEP
    from besos.problem import EPProblem
    from besos.parameters import Parameter

    # It also makes BESOS simulate the models whose setpoints are those of a hook with it (since accim 1.2.0)
    _ensure_run_energyplus_copies_in_idf()
    _ensure_run_building_writes_all_digits()

    print(f"[WORKER] Loading IDF: {idf_path}")
    from accim.sim.accis import numbers_as_text
    from accim.utils import get_building
    try:
        # The numbers that eppy would write with fewer digits in the copy that besos simulates keep their text, such
        # as the coefficients of the curves of the VRF systems of accim (since accim 1.2.0)
        with numbers_as_text(only_wide=True):
            b = get_building(idf_path)
    except Exception as e:
        print(f"[WORKER] Crash while loading {idf_path}: {e}")
        import traceback
        traceback.print_exc()
        raise

    # Ensure each sampled value is really written into the IDF/EMS before the run.
    # In multiprocessing mode we reconstruct a lightweight EPProblem in the worker;
    # applying setters here guarantees custom ACCIS parameters are not lost.
    _register_comfort_standards(comfort_standards)
    available_setters = {name.lower(): params_dicts.study_modifier(name) for name in params_dicts.all_params}
    for (param_name, param_value) in row_dict.items():
        setter = available_setters.get(str(param_name).lower())
        if setter is not None:
            setter(b, param_value)

    # The other BESOS parameters of the problem (for example a FieldSelector on a material) are
    # applied by the evaluator, as in run_optimisation; the accim ones, written above, get a
    # placeholder without selector.
    additional_by_first_name = {}
    for parameter in (additional_params or []):
        descriptor_names = [descriptor.name for descriptor in parameter.value_descriptors]
        if descriptor_names:
            additional_by_first_name[descriptor_names[0]] = (parameter, descriptor_names[1:])
    problem_inputs = []
    covered_names = set()
    for n in problem_names_inputs:
        if n in covered_names:
            continue
        if n in additional_by_first_name:
            (parameter, other_names) = additional_by_first_name[n]
            problem_inputs.append(parameter)
            covered_names.update(other_names)
        else:
            problem_inputs.append(Parameter(name=n))
    if output_specs or add_output_specs:
        # Fallback for unexpected entries: their names (among the add_outputs, they are left out)
        outputs_objs = [_reader_from_spec(spec, idf_basename) or spec.get('output_name') for spec in output_specs]
        add_outputs_objs = [reader for reader in (_reader_from_spec(spec, idf_basename)
                                                  for spec in (add_output_specs or [])) if reader is not None]

        prob = EPProblem(
            inputs=problem_inputs,
            outputs=outputs_objs if output_specs else problem_names_outputs,
            add_outputs=add_outputs_objs if len(add_outputs_objs) > 0 else None,
        )
    else:
        prob = EPProblem(inputs=problem_inputs, outputs=problem_names_outputs)

    # Without keep_dirs, no output folder is given, so BESOS runs EnergyPlus in a temporary
    # folder of its own: with out_dir, every simulation would write to the same
    # <out_dir>/BESOS_Output folder, and parallel simulations would overwrite each other.
    evaluator_out_dir = out_dir if keep_dirs else None
    if evaluator_out_dir is not None:
        # EvaluatorEP creates <out_dir>/BESOS_Output when it does not exist; workers starting
        # at the same time may try to create it together, so it is created here first.
        os.makedirs(os.path.join(str(evaluator_out_dir), besos_config.out_wrapper), exist_ok=True)
    evaluator = EvaluatorEP(problem=prob, building=b, epw=epw, out_dir=evaluator_out_dir)
    if getattr(prob, 'add_outputs', None):
        _set_up_add_outputs(prob, b)
        # BESOS only records the add_outputs of an evaluation once this list exists.
        prob.pre_optimisation()
    row_values = [row_dict[n] for n in problem_names_inputs]

    from accim.sim.accis import units_from_table

    # BESOS writes the model with eppy before simulating it: as the idf_writer of the simulation says
    with units_from_table(idf_writer):
        result = evaluator(row_values, keep_dirs=keep_dirs)
    if not isinstance(result, (list, tuple)):
        result = (result,)

    result_dict = {
        problem_names_outputs[idx]: result[idx]
        for idx in range(len(problem_names_outputs))
    }

    # BESOS returns the objectives (followed by the simulation folder with keep_dirs) and keeps
    # the add_outputs apart, as [inputs..., add_outputs...] rows of problem.add_outputs_list.
    add_output_records = getattr(prob, 'add_outputs_list', None) or []
    add_output_values = list(add_output_records[-1])[len(row_values):] if add_output_records else []
    for idx, add_output_name in enumerate(add_output_names):
        result_dict[add_output_name] = add_output_values[idx] if idx < len(add_output_values) else pd.NA

    if keep_dirs and len(result) > len(problem_names_outputs):
        sim_dir = result[-1]
        result_dict['output_dir'] = sim_dir
        if sim_files_extensions is not None and sim_dir not in (None, ''):
            try:
                prune_simulation_output_files(
                    sim_dir=sim_dir,
                    sim_files_extensions=sim_files_extensions,
                    sim_files_policy=sim_files_policy,
                )
            except OSError:
                # Never fail a simulation because post-run file cleanup failed.
                pass
        
    if keep_input:
        result_dict.update(row_dict)
        
    result_dict['epw'] = epwname
    result_dict['idf'] = idf_basename
    
    return result_dict
