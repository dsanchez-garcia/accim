"""The simulation of one row of a parametric study in a process, and the readers that it is sent.

The functions are imported from :mod:`accim.parametric_and_optimisation.main`, which is where
``run_parametric_simulation`` and ``set_evaluator`` look them up.
"""

import os
import importlib
from typing import Optional, Any
import warnings
import functools
import pandas as pd
from besos.evaluator import EvaluatorEP
from besos.problem import EPProblem
from besos.objectives import VariableReader, MeterReader
from accim.parametric_and_optimisation.patches import (
    _ensure_run_building_writes_all_digits, _register_comfort_standards,
)
from accim.parametric_and_optimisation.file_cleanup import prune_simulation_output_files
import accim.parametric_and_optimisation.params_dicts as params_dicts


def _serialize_output_func(func_spec: Any):
    """Serialize output reducer functions so they can be safely sent to workers.
    
    Parameters
    ----------
    func_spec : Any
        Function of an output reader, a text 'module:name', or None; a function that cannot be imported by its name is
        returned as it is.
    
    Usage
    -----
    Use `_serialize_output_func` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = _serialize_output_func(func_spec=...)
    """
    if func_spec is None:
        return None
    if isinstance(func_spec, str):
        return func_spec
    if not callable(func_spec):
        return func_spec

    module_name = getattr(func_spec, '__module__', None)
    qualname = getattr(func_spec, '__qualname__', None)
    if module_name and qualname and '<locals>' not in qualname and module_name != '__main__':
        return f"{module_name}:{qualname}"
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
    if func_spec is None or callable(func_spec):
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


def _readers_with_model_state(readers: Any) -> list:
    """The readers of a list (of a besos problem) that keep the state of the model with which they are set up: those of
    :class:`accim.parametric_and_optimisation.objectives.RunPeriodReader` (``WorstPeriodDeviation`` and, since
    2026-12-12, ``SetComfort``)."""
    from accim.parametric_and_optimisation.objectives import RunPeriodReader

    return [reader for reader in (readers if isinstance(readers, list) else [])
            if isinstance(reader, RunPeriodReader)]


def _problem_for_evaluator(problem: Any) -> Any:
    """The problem of a besos evaluator: the problem itself, or, if it has readers that keep the state of the model with
    which they are set up (``_readers_with_model_state``), a shallow copy of it with copies of those readers, so that
    the evaluators of the models of a simulation do not share their state (each one sets them up with its model)."""
    import copy

    attributes = ('outputs', 'constraints', 'add_outputs')
    if not any(_readers_with_model_state(getattr(problem, name, None)) for name in attributes):
        return problem
    copied = copy.copy(problem)
    for name in attributes:
        readers = getattr(problem, name, None)
        stateful = _readers_with_model_state(readers)
        if stateful:
            setattr(copied, name, [copy.copy(reader) if any(reader is other for other in stateful) else reader
                                   for reader in readers])
    return copied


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
    from besos.objectives import MeterReader, VariableReader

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
        outputs_objs = []
        for spec in output_specs:
            kind = str(spec.get('kind', '')).lower()
            output_name = spec.get('output_name')
            output_func = spec.get('func')
            if output_func is not None:
                output_func = _resolve_output_func(output_func)
            if kind == 'meter':
                kwargs = {
                    'key_name': spec.get('key_name'),
                    'frequency': spec.get('frequency'),
                    'name': output_name,
                }
                if output_func is not None:
                    kwargs['func'] = output_func
                outputs_objs.append(MeterReader(**kwargs))
            elif kind == 'variable':
                kwargs = {
                    'key_value': spec.get('key_value'),
                    'variable_name': spec.get('variable_name'),
                    'frequency': spec.get('frequency'),
                    'name': output_name,
                }
                if output_func is not None:
                    kwargs['func'] = output_func
                outputs_objs.append(VariableReader(**kwargs))
            else:
                # Fallback for unexpected entries
                outputs_objs.append(spec.get('output_name'))
        add_outputs_objs = []
        for spec in (add_output_specs or []):
            kind = str(spec.get('kind', '')).lower()
            output_name = spec.get('output_name')
            output_func = spec.get('func')
            if output_func is not None:
                output_func = _resolve_output_func(output_func)
            if kind == 'meter':
                kwargs = {
                    'key_name': spec.get('key_name'),
                    'frequency': spec.get('frequency'),
                    'name': output_name,
                }
                if output_func is not None:
                    kwargs['func'] = output_func
                add_outputs_objs.append(MeterReader(**kwargs))
            elif kind == 'variable':
                kwargs = {
                    'key_value': spec.get('key_value'),
                    'variable_name': spec.get('variable_name'),
                    'frequency': spec.get('frequency'),
                    'name': output_name,
                }
                if output_func is not None:
                    kwargs['func'] = output_func
                add_outputs_objs.append(VariableReader(**kwargs))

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
