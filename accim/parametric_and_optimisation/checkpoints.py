"""The checkpoints of the parametric and optimisation runs, and the signatures that identify them.

The signature of the problem of an optimisation and the mixin with the methods that write, read and compare the
checkpoints, a base of :class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import os
import json
import hashlib
from typing import Union, Optional, Any
import warnings
import numpy as np
import pandas as pd
import accim.parametric_and_optimisation.sampling_plans as sampling_plans
from accim.parametric_and_optimisation.worker import _serialize_output_func, _readers_with_model_state

#: The attributes of a reader of besos (and of WorstPeriodDeviation and SetComfort) in the signature of a checkpoint of
#: an optimisation
_READER_SIGNATURE_FIELDS = ('name', 'key_name', 'key_value', 'variable_name', 'frequency', 'zone', 'output', 'period',
                            'level', 'metric')


def _reader_signature(reader: Any) -> Any:
    """What tells a reader of besos apart in the signature of a checkpoint of an optimisation: its name, what it reads,
    its reducer (module and name) and, for WorstPeriodDeviation, its zone, output, period and level (for SetComfort,
    its zone and metric); a text for the objects that are not readers. Only plain values, so that the signature is the
    same in every run."""
    if not hasattr(reader, 'name'):
        return str(reader)
    signature = {field: str(getattr(reader, field)) for field in _READER_SIGNATURE_FIELDS
                 if getattr(reader, field, None) is not None}
    process = getattr(reader, '_process', None)
    if process is not None:
        signature['func'] = (f"{getattr(process, '__module__', '')}:"
                             f"{getattr(process, '__qualname__', type(process).__name__)}")
    return signature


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

    parameters = []
    for parameter in (getattr(problem, 'parameters', None) or []):
        for descriptor in (getattr(parameter, 'value_descriptors', None) or []):
            parameters.append({'name': str(getattr(descriptor, 'name', '')),
                               'min': getattr(descriptor, 'min', None), 'max': getattr(descriptor, 'max', None),
                               'options': [str(option) for option in (getattr(descriptor, 'options', None) or [])]})
    return {'problem': {
        'inputs': part_names('inputs'),
        'parameters': parameters,
        'outputs': readers('outputs', 'outputs'),
        'minimize_outputs': [str(value) for value in (getattr(problem, 'minimize_outputs', None) or [])],
        'constraints': readers('constraints', 'constraints'),
        'constraint_bounds': [str(bound) for bound in (getattr(problem, 'constraint_bounds', None) or [])],
        'add_outputs': readers('add_outputs', None) or [],
    }}


class CheckpointsMixin:
    """The checkpoints of the runs (a base of ``SimulationBase``)."""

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
        if isinstance(sim_outputs, list) and isinstance(problem_outputs, list) \
                and len(problem_outputs) == len(output_names) != len(sim_outputs):
            # Some outputs of the simulation are only shown (set_problem): they are among the add_outputs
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
            Serialized reader descriptors with kind, identifiers and reducer.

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
        saved again (the IDF backup of each run, for instance) gives the same digest.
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
            objects = []
            for block in text.split(';'):
                fields = [field.strip() for field in block.split(',')]
                if any(fields):
                    objects.append(','.join(fields))
            data = ';'.join(objects).encode('latin-1')
        return hashlib.sha256(data).hexdigest()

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
        ``run_parametric_simulation`` also have the ``content`` of the task: the digests of the IDF and the EPW
        (see ``_content_digest``) and the names of the outputs. Without it, a resumed run would reuse the results
        of a model, an EPW or outputs that changed under the same names.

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
    def _load_parametric_checkpoint_state(checkpoint_path: str) -> dict:
        """Load parametric checkpoint in either legacy-DataFrame format or the
        new state-dict format.
        
        Parameters
        ----------
        checkpoint_path : Any
            Path-like value used by this routine.
        
        Usage
        -----
        Use `SimulationBase._load_parametric_checkpoint_state` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._load_parametric_checkpoint_state(checkpoint_path=...)
        """
        payload = pd.read_pickle(checkpoint_path)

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
            )
            return plan

        def _sampling(table):
            sampling = sampling_plans.sampling_of(table) or {}
            return {name: value for name, value in sampling.items() if name != 'seed'}
        drawn_again = _sampling(plan).get('method') in ('lhs', 'sobol', 'morris') \
            and _sampling(plan) == _sampling(checkpoint_plan)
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
            )
            return checkpoint_plan

        common = self._rows_of_plan_in(plan, checkpoint_plan)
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
        )
        return plan

    def _checkpoint_path_of_run(
        self,
        checkpoint_path: str,
        plan: pd.DataFrame,
        task_signatures: set,
        resume_requested: bool,
    ) -> str:
        """Where a run that did not ask for a new checkpoint writes its own: ``checkpoint_path``, or another file
        beside it if that one has the results of another study, which would be lost.

        :param plan: the plan of the run.
        :param task_signatures: the signatures of all its tasks.
        :param resume_requested: whether the run resumes the checkpoint of that path (then it is only kept if it has
            results that are not of this run).
        """
        if not os.path.exists(checkpoint_path):
            return checkpoint_path
        try:
            state = self._load_parametric_checkpoint_state(checkpoint_path=checkpoint_path)
        except Exception:  # noqa: BLE001 (any error of a file that is not a checkpoint of this version)
            if resume_requested:
                return checkpoint_path  # The resume has already said that it cannot be read, and starts again
            state = None
        if state is not None:
            has_other_results = bool(state['completed_signatures'] - task_signatures)
            same_plan = self._parametric_plans_match(plan, state['input_plan'])
            keep = has_other_results and not same_plan if resume_requested else has_other_results or not same_plan
            if not keep:
                return checkpoint_path
        import datetime
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        folder = os.path.dirname(checkpoint_path)
        return os.path.join(folder, f'outputs_param_simulation_checkpoint_{timestamp}.pkl')

    @staticmethod
    def _merge_parametric_batch_pickles(batch_pickles: list) -> pd.DataFrame:
        """Merge persisted parametric batch pickle files into a single DataFrame.
        
        Parameters
        ----------
        batch_pickles : Any
            Paths of the pickle files of the batches; those that do not exist are left out with a warning.
        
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
                )
                continue
            chunk_df = pd.read_pickle(path)
            if isinstance(chunk_df, pd.DataFrame) and len(chunk_df) > 0:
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
        payload = pd.read_pickle(checkpoint_path)
        if not isinstance(payload, dict):
            raise ValueError(
                'Optimisation checkpoint must contain a dictionary payload.'
            )

        cases = payload.get('cases', payload)
        if not isinstance(cases, dict):
            raise ValueError(
                "Optimisation checkpoint payload key 'cases' must be a dictionary."
            )

        return {
            'saved_at': payload.get('saved_at'),
            'checkpoint_path': payload.get('checkpoint_path', checkpoint_path),
            'total_cases': payload.get('total_cases'),
            'completed_cases': payload.get('completed_cases'),
            'case_count': payload.get('case_count', len(cases)),
            'resume_signature': payload.get('resume_signature'),
            'cases': cases,
        }
