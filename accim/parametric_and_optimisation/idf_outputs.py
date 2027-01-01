"""The outputs of the IDFs of a study: those available, those selected and those written in the IDFs.

The functions that read the RDD, MDD and MTD files, and the mixin with ``discover_available_outputs``,
``select_outputs``, ``apply_outputs_preflight``, ``set_output_readers`` and the methods that go with them, a base of
:class:`accim.parametric_and_optimisation.main.SimulationBase`.
"""

import copy
import os
import re
from collections.abc import Hashable
from typing import List, Literal, Sequence, Union, Optional, Any
import warnings
import difflib
import pandas as pd
from besos.objectives import VariableReader, MeterReader
from besos.IO_Objects import Objective
from accim._stack_level import find_stack_level
from accim.utils import reduce_runtime
import accim.sim.accis as accis
from accim.parametric_and_optimisation.patches import _without_setpoint_hooks
from accim.parametric_and_optimisation.file_cleanup import created_since, paths_in, remove_paths
from accim.parametric_and_optimisation.worker import _resolve_output_func


def get_rdd_file_as_df(out_dir: str = 'available_outputs'):
    """Returns the .rdd file from the test simulation as a pandas DataFrame
    
    :return: a pandas DataFrame containing the .rdd file from the test simulation
    
    Parameters
    ----------
    out_dir : Any
        Path-like value used by this routine.
    
    Usage
    -----
    Use `get_rdd_file_as_df` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = get_rdd_file_as_df(out_dir=...)
    """
    rdd_df = pd.read_csv(filepath_or_buffer=os.path.join(out_dir, 'eplusout.rdd'), sep=',|;', skiprows=2, names=['object', 'key_value', 'variable_name', 'frequency', 'units'], engine='python')
    return rdd_df


def parse_mtd_file(out_dir: str = 'available_outputs') -> list[Union[dict[str, Union[str, None, list[str]]], dict[str, Union[str, None, list[str]]]]]:
    """Returns a list of the objects in the .mtd file from the test simulation.
    
    :return: a list of the objects in the .mtd file from the test simulation
    
    Parameters
    ----------
    out_dir : Any
        Path-like value used by this routine.
    
    Usage
    -----
    Use `parse_mtd_file` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = parse_mtd_file(out_dir=...)
    """
    meter_list = []
    with open(os.path.join(out_dir, 'eplusout.mtd'), 'r') as file:
        lines = file.readlines()
    (meter_id, description) = (None, None)
    on_meters = []
    for line in lines:
        line = line.strip()
        if line.startswith('Meters for'):
            if meter_id is not None:
                meter_list.append({'meter_id': meter_id, 'description': description, 'on_meters': on_meters})
            match = re.match('Meters for (\\d+),(.+)', line)
            if match:
                meter_id = match.group(1)
                description = match.group(2)
                on_meters = []
        elif line.startswith('OnMeter'):
            on_meters.append(line.split('=')[1].strip())
    if meter_id is not None:
        meter_list.append({'meter_id': meter_id, 'description': description, 'on_meters': on_meters})
    return meter_list


def get_mdd_file_as_df(out_dir: str = 'available_outputs'):
    """Returns the .mdd file from the test simulation as a pandas DataFrame
    
    :return: a pandas DataFrame containing the .mdd file from the test simulation
    
    Parameters
    ----------
    out_dir : Any
        Path-like value used by this routine.
    
    Usage
    -----
    Use `get_mdd_file_as_df` within ACCIM parametric and optimisation workflows.
    
    Examples
    --------
    result = get_mdd_file_as_df(out_dir=...)
    """
    mdd_df = pd.read_csv(filepath_or_buffer=os.path.join(out_dir, 'eplusout.mdd'), sep=',|;', skiprows=2, names=['object', 'meter_name', 'frequency', 'units'], engine='python')
    return mdd_df


#: The frequencies of the outputs that besos reads, as the ESO file of a simulation has them, by their names without
#: capitals in the models and in the arguments of accim (``Environment`` is another name of ``RunPeriod``)
_FREQUENCIES_OF_ESO = {
    **{name.lower(): name for name in ('TimeStep', 'Hourly', 'Daily', 'Monthly', 'RunPeriod', 'Annual')},
    'environment': 'RunPeriod'}


def _frequency_of_eso(frequency: Any, output: str) -> Optional[str]:
    """The frequency of an output as the ESO file of the simulations has it, which is the only one that besos finds:
    ``'Hourly'`` for ``'hourly'`` (as in the argument ``output_frequencies``), ``'TimeStep'`` for ``'Timestep'`` (as in
    the models).

    :param frequency: the frequency that the user gives. An empty one is that of the first output with the name.
    :param output: the name of the output, for the error.
    :raises ValueError: if besos does not read outputs with that frequency.
    """
    if pd.isna(frequency) or not str(frequency).strip():
        return None
    # The ESO file has the name of the schedule of an output after its frequency ('Hourly,ON')
    (name, *schedule) = str(frequency).strip().split(',', 1)
    if name.strip().lower() not in _FREQUENCIES_OF_ESO:
        raise ValueError(f"The frequency of the output '{output}' is {frequency!r}, and those that can be read are "
                         f"{', '.join(dict.fromkeys(_FREQUENCIES_OF_ESO.values()))}.")
    return ','.join([_FREQUENCIES_OF_ESO[name.strip().lower()], *schedule])


def _readers_of_eso(readers: Any) -> Any:
    """The readers of besos of a list, or one reader, with their frequencies as the ESO file has them
    (:func:`_frequency_of_eso`): a copy of each one that has it in another way, so that the object of the user stays as
    it is. The readers that look for the results in a way of their own (those of accim, or of a class of the user) are
    left as they are.

    :raises ValueError: if a reader would not find its output in any simulation.
    """
    if not isinstance(readers, (list, tuple)):
        return None if readers is None else _readers_of_eso([readers])[0]
    of_eso = []
    for reader in readers:
        if type(reader).__call__ in (MeterReader.__call__, VariableReader.__call__):
            frequency = _frequency_of_eso(reader.frequency, reader.name)
            if frequency and getattr(reader, 'key_value', None) == '*':
                raise ValueError(f"The output '{reader.name}' has the key '*', which asks a model for those of all its "
                                 f'zones or objects, and a reader finds one of them. Give a row, or a reader, for each '
                                 f'one, with its key as in the tables of select_outputs(): the name of the zone, or '
                                 f"'EMS' for the outputs of the EMS.")
            if frequency != reader.frequency:
                reader = copy.copy(reader)
                reader.frequency = frequency
        of_eso.append(reader)
    return of_eso


def _names_of_readers(table: pd.DataFrame, output: str, key: Optional[str] = None) -> pd.Series:
    """The names of the readers of a table: its column ``name``, or the name of the output where that is empty.

    An output without a name that is read from several zones (their names are in the column ``key``) has that of its
    zone after its own, as the outputs of the EMS of accim. besos would number them (``X``, ``X_1``), but not those of
    the ``add_outputs``: in the results of an optimisation, the last one would replace the others.
    """
    names = table[output].astype(object)
    without_name = pd.Series(True, index=table.index)
    if 'name' in table.columns:
        without_name = table['name'].isna() | (table['name'].astype(str).str.strip() == '')
        names = names.where(without_name, table['name'])
    if key is not None:
        keys = table[key].astype(str).str.strip()
        several_zones = keys.str.upper().groupby(names, sort=False).transform('nunique') > 1
        names = names.where(~(without_name & several_zones), names.astype(str) + '_' + keys)
    return names


def _rows_of_each_reader(table: pd.DataFrame, output: str, key: Optional[str] = None) -> List[list]:
    """The labels of the rows of a table that are the same reader: those with the same name (``output_name``, that of
    :func:`_names_of_readers`), output, zone (``key``), frequency and function.

    In a study of several IDFs, the tables of ``select_outputs`` have a row for each IDF that has the output. The
    simulations of all the IDFs read all the outputs, so each of those rows would be read in all of them.
    """
    def function(value: Any) -> Any:
        value = _resolve_output_func(value)
        return value if isinstance(value, Hashable) else id(value)

    functions = map(function, table['func']) if 'func' in table.columns else [None] * len(table)
    keys = [None] * len(table) if key is None else table[key].astype(str).str.strip().str.upper()
    rows = {}
    for (label, *reader) in zip(table.index, table['output_name'], table[output], keys, table['frequency'], functions):
        rows.setdefault(tuple(reader), []).append(label)
    return list(rows.values())


def _idfs_of_rows(rows: pd.DataFrame, models: List[str]) -> Optional[tuple]:
    """The IDFs of a study (``models``) that some rows of a table of outputs name (``idf``), or None if they are all of
    them: the rows without an IDF are of all of them, as in ``set_output_meters_to_idf``."""
    if 'idf' not in rows.columns:
        return None
    named = set(rows['idf'].astype(object).where(rows['idf'].notna(), '').astype(str))
    idfs = tuple(model for model in models if model in named)
    return idfs if idfs and '' not in named and len(idfs) < len(models) else None


def _first_ones(names: Sequence[str], most: int = 8) -> str:
    """Some names for a message, and how many others there are."""
    return ', '.join(names[:most]) + (f' and {len(names) - most} more' if len(names) > most else '')


class IdfOutputsMixin:
    """The outputs of the IDFs (a base of ``SimulationBase``)."""

    def get_output_variables_df_from_idf(self, idf_scope: Any = 'all') -> pd.DataFrame:
        """Gets a pandas DataFrame which contains the Output:Variable objects from the idf.
        Therefore, it may contain wildcards such as '*', which means the variable is requested
        for all zones.

        :param idf_scope: which IDFs to read. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to read fewer IDFs.
        :return: a pandas DataFrame which contains the Output:Variable objects from the idf

        Usage
        -----
        Use `SimulationBase.get_output_variables_df_from_idf` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.get_output_variables_df_from_idf(idf_scope=...)
        """
        scoped_buildings = self._resolve_idf_scope(idf_scope)
        output_dfs = []
        include_idf = len(scoped_buildings) > 1

        for idx, building in scoped_buildings:
            # Read current Output:Variable objects directly from the IDF.
            # This method must be side-effect free (no output regeneration).
            output_var_dict = {
                'key_value': [i.Key_Value for i in building.idfobjects['Output:Variable']],
                'variable_name': [i.Variable_Name for i in building.idfobjects['Output:Variable']],
                'frequency': [i.Reporting_Frequency for i in building.idfobjects['Output:Variable']],
                'schedule_name': [i.Schedule_Name for i in building.idfobjects['Output:Variable']],
            }
            output_variable_df = pd.DataFrame.from_dict(output_var_dict)
            if include_idf:
                output_variable_df.insert(0, 'idf', self._get_idf_identifier(building, idx))
            output_dfs.append(output_variable_df)

        if output_dfs:
            return pd.concat(output_dfs, ignore_index=True)
        return pd.DataFrame(columns=['key_value', 'variable_name', 'frequency', 'schedule_name'])

    @staticmethod
    def _idfobjects_get_case(building: Any, key: str) -> list:
        """Fetch IDF objects by key with tolerant case variants.

        Parameters
        ----------
        building : Any
            IDF object exposing an `idfobjects` mapping.
        key : str
            Object type key to retrieve.

        Returns
        -------
        list
            Matching IDF objects, or an empty list when absent.

        Usage
        -----
        Internal helper used by output-object scanning and deduplication.

        Examples
        --------
        vars_objs = SimulationBase._idfobjects_get_case(building, 'Output:Variable')
        """
        objs = list(getattr(building, 'idfobjects', {}).get(key, []))
        if len(objs) == 0:
            objs = list(getattr(building, 'idfobjects', {}).get(str(key).upper(), []))
        if len(objs) == 0:
            objs = list(getattr(building, 'idfobjects', {}).get(str(key).title(), []))
        return objs

    @classmethod
    def _ensure_output_control_files_for_building(cls, building: Any) -> None:
        """Ensure OutputControl:Files exists and enables CSV/MTR/ESO outputs. EnergyPlus 9.1 to 9.3 have no such object,
        and always write the ESO and MTR files."""
        output_control_files = cls._idfobjects_get_case(building, 'OutputControl:Files')
        if len(output_control_files) > 0:
            output_control_file = output_control_files[0]
        elif 'OUTPUTCONTROL:FILES' not in {str(key).upper() for key in getattr(building, 'idfobjects', {})}:
            return
        else:
            output_control_file = building.newidfobject(key='OUTPUTCONTROL:FILES')

        output_control_file.Output_CSV = 'Yes'
        output_control_file.Output_MTR = 'Yes'
        output_control_file.Output_ESO = 'Yes'

    @classmethod
    def _remove_tabular_outputs_for_building(cls, building: Any) -> None:
        """Remove monthly/annual tabular outputs that can trigger heavy output artifacts."""
        for obj_type in ('Output:Table:Monthly', 'Output:Table:Annual'):
            for obj in list(cls._idfobjects_get_case(building, obj_type)):
                building.removeidfobject(obj)

    @staticmethod
    def _norm_output_token(value: Any) -> str:
        """Normalize output-object tokens for deterministic comparisons.

        Parameters
        ----------
        value : Any
            Raw token value from IDF objects.

        Returns
        -------
        str
            Uppercase normalized token, or empty string for missing values.

        Usage
        -----
        Used to build duplicate-detection keys for outputs/meters.

        Examples
        --------
        token = SimulationBase._norm_output_token(' hourly ')
        """
        try:
            if pd.isna(value):
                return ''
        except (TypeError, ValueError):
            # The array that pd.isna gives for a list or an array has no truth value: it is not a missing value
            pass
        return str(value).strip().upper()

    def _variable_key_from_obj(self, obj: Any) -> tuple[str, str, str, str]:
        """Build a duplicate-detection key for an `Output:Variable` object.

        Parameters
        ----------
        obj : Any
            Output-variable IDF object.

        Returns
        -------
        tuple[str, str, str, str]
            Normalized key tuple `(key_value, variable_name, frequency, schedule_name)`.

        Usage
        -----
        Internal helper used by output deduplication routines.

        Examples
        --------
        key = self._variable_key_from_obj(obj)
        """
        return (
            self._norm_output_token(getattr(obj, 'Key_Value', '')),
            self._norm_output_token(getattr(obj, 'Variable_Name', '')),
            self._norm_output_token(getattr(obj, 'Reporting_Frequency', '')),
            self._norm_output_token(getattr(obj, 'Schedule_Name', '')),
        )

    def _meter_key_from_obj(self, obj: Any) -> tuple[str, str]:
        """Build a duplicate-detection key for an `Output:Meter` object.

        Parameters
        ----------
        obj : Any
            Output-meter IDF object.

        Returns
        -------
        tuple[str, str]
            Normalized key tuple `(key_name, frequency)`.

        Usage
        -----
        Internal helper used by output deduplication routines.

        Examples
        --------
        key = self._meter_key_from_obj(obj)
        """
        return (
            self._norm_output_token(getattr(obj, 'Key_Name', '')),
            self._norm_output_token(getattr(obj, 'Reporting_Frequency', '')),
        )

    def scan_output_objects(self, idf_scope: Any = 'all') -> dict:
        """Inspect current output objects and duplicate counts without modifying IDFs.
        
        Parameters
        ----------
        idf_scope : Any
            IDFs to use: 'all' (default), 'first', or the position (from 0) or the name of an IDF, or a list of them.
        
        Usage
        -----
        Use `SimulationBase.scan_output_objects` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.scan_output_objects(idf_scope=...)
        """
        df_vars = self.get_output_variables_df_from_idf(idf_scope=idf_scope)
        df_meters = self.get_output_meters_df_from_idf(idf_scope=idf_scope)

        vars_work = df_vars.copy()
        meters_work = df_meters.copy()

        for col in ['key_value', 'variable_name', 'frequency', 'schedule_name']:
            if col not in vars_work.columns:
                vars_work[col] = ''
            vars_work[col] = vars_work[col].map(self._norm_output_token)

        for col in ['key_name', 'frequency']:
            if col not in meters_work.columns:
                meters_work[col] = ''
            meters_work[col] = meters_work[col].map(self._norm_output_token)

        subset_vars = ['key_value', 'variable_name', 'frequency', 'schedule_name']
        subset_meters = ['key_name', 'frequency']
        if 'idf' in vars_work.columns:
            subset_vars = ['idf'] + subset_vars
        if 'idf' in meters_work.columns:
            subset_meters = ['idf'] + subset_meters

        dup_vars = vars_work[vars_work.duplicated(subset=subset_vars, keep=False)]
        dup_meters = meters_work[meters_work.duplicated(subset=subset_meters, keep=False)]

        return {
            'idf_scope': self._idf_scope_label(idf_scope),
            'variables_total': len(df_vars),
            'meters_total': len(df_meters),
            'variables_duplicate_rows': len(dup_vars),
            'meters_duplicate_rows': len(dup_meters),
            'variables': df_vars,
            'meters': df_meters,
            'duplicates_variables': dup_vars,
            'duplicates_meters': dup_meters,
        }

    def autocorrect_output_duplicates(self, idf_scope: Any = 'all', warn: bool = True) -> dict:
        """Remove duplicate Output:Variable/Output:Meter objects and optionally warn.
        
        Parameters
        ----------
        idf_scope : Any
            IDFs to use: 'all' (default), 'first', or the position (from 0) or the name of an IDF, or a list of them.
        
        Usage
        -----
        Use `SimulationBase.autocorrect_output_duplicates` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.autocorrect_output_duplicates(idf_scope=..., warn=...)
        """
        report = {
            'idf_scope': self._idf_scope_label(idf_scope),
            'buildings': {},
            'removed_variables': 0,
            'removed_meters': 0,
        }

        for idx, building in self._resolve_idf_scope(idf_scope):
            idf_id = self._get_idf_identifier(building, idx)
            removed_vars = 0
            removed_meters = 0

            seen_var_keys: set[tuple[str, str, str, str]] = set()
            for obj in self._idfobjects_get_case(building, 'Output:Variable'):
                key = self._variable_key_from_obj(obj)
                if key in seen_var_keys:
                    building.removeidfobject(obj)
                    removed_vars += 1
                else:
                    seen_var_keys.add(key)

            seen_meter_keys: set[tuple[str, str]] = set()
            for obj in self._idfobjects_get_case(building, 'Output:Meter'):
                key = self._meter_key_from_obj(obj)
                if key in seen_meter_keys:
                    building.removeidfobject(obj)
                    removed_meters += 1
                else:
                    seen_meter_keys.add(key)

            report['buildings'][idf_id] = {
                'removed_variables': removed_vars,
                'removed_meters': removed_meters,
            }
            report['removed_variables'] += removed_vars
            report['removed_meters'] += removed_meters

            if warn and (removed_vars > 0 or removed_meters > 0):
                warnings.warn(
                    f"Detected and removed duplicated output objects in IDF '{idf_id}': "
                    f"Output:Variable={removed_vars}, Output:Meter={removed_meters}", stacklevel=find_stack_level()
                )

        return report

    def get_output_meters_df_from_idf(self, idf_scope: Any = 'all') -> pd.DataFrame:
        """Gets a pandas DataFrame which contains the Output:Meter objects from the idf.

        :param idf_scope: which IDFs to read. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to read fewer IDFs.
        :return: a pandas DataFrame which contains the Output:Meter objects from the idf

        Usage
        -----
        Use `SimulationBase.get_output_meters_df_from_idf` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.get_output_meters_df_from_idf(idf_scope=...)
        """
        scoped_buildings = self._resolve_idf_scope(idf_scope)
        output_dfs = []
        include_idf = len(scoped_buildings) > 1

        for idx, building in scoped_buildings:
            output_meter_dict = {
                'key_name': [i.Key_Name for i in building.idfobjects['Output:Meter']],
                'frequency': [i.Reporting_Frequency for i in building.idfobjects['Output:Meter']],
            }
            output_meter_df = pd.DataFrame.from_dict(output_meter_dict)
            if include_idf:
                output_meter_df.insert(0, 'idf', self._get_idf_identifier(building, idx))
            output_dfs.append(output_meter_df)

        if output_dfs:
            return pd.concat(output_dfs, ignore_index=True)
        return pd.DataFrame(columns=['key_name', 'frequency'])

    def get_output_var_df_from_idf(self, idf_scope: Any = 'all') -> pd.DataFrame:
        """Deprecated alias. Use get_output_variables_df_from_idf instead.

        Parameters
        ----------
        idf_scope : Any
            Argument forwarded to `SimulationBase.get_output_variables_df_from_idf`.

        Usage
        -----
        Use `SimulationBase.get_output_variables_df_from_idf` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.get_output_variables_df_from_idf(idf_scope=...)
        """
        warnings.warn(
            "get_output_var_df_from_idf is deprecated and will be removed in a future version. "
            "Use get_output_variables_df_from_idf instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.get_output_variables_df_from_idf(idf_scope=idf_scope)

    def get_output_meter_df_from_idf(self, idf_scope: Any = 'all') -> pd.DataFrame:
        """Deprecated alias. Use get_output_meters_df_from_idf instead.

        Parameters
        ----------
        idf_scope : Any
            Argument forwarded to `SimulationBase.get_output_meters_df_from_idf`.

        Usage
        -----
        Use `SimulationBase.get_output_meters_df_from_idf` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.get_output_meters_df_from_idf(idf_scope=...)
        """
        warnings.warn(
            "get_output_meter_df_from_idf is deprecated and will be removed in a future version. "
            "Use get_output_meters_df_from_idf instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.get_output_meters_df_from_idf(idf_scope=idf_scope)

    def _get_available_outputs_for_validation(
        self,
        validation_scope: Any,
        reduce_sim_time: bool = True,
        keep_available_outputs: bool = False,
    ) -> dict:
        """Return available outputs for setter validation, reusing cached discovery.

        Unlike ``discover_available_outputs`` (which re-runs when the requested
        ``prefer`` differs from the cached one), validation only needs availability
        lists, so any cached discovery matching the IDF scope is accepted
        (e.g. a previous ``prefer='rdd_mdd'`` run).

        Usage
        -----
        Internal helper used by set_output_variables_to_idf / set_output_meters_to_idf.

        Examples
        --------
        discovered = self._get_available_outputs_for_validation(validation_scope)
        """
        cached = getattr(self, 'available_outputs_', None)
        if isinstance(cached, dict) and 'df_meters' in cached and 'df_vars' in cached and 'meta' in cached:
            cached_meta = dict(cached.get('meta', {}))
            if cached_meta.get('idf_scope') == self._idf_scope_label(validation_scope):
                return {
                    'meters': cached['df_meters'].copy(),
                    'variables': cached['df_vars'].copy(),
                    'meta': cached_meta,
                }
        return self.discover_available_outputs(
            reduce_sim_time=reduce_sim_time,
            prefer='testsimeplus',
            refresh=False,
            idf_scope=validation_scope,
            keep_available_outputs=keep_available_outputs,
        )

    def set_output_variables_to_idf(
            self,
            df_output_variable: Optional[pd.DataFrame] = None,
            output_variables: Optional[list[Union[str, tuple, dict]]] = None,
            idf_scope: Any = 'all',
            mode: Literal['append', 'replace'] = 'append',
            validate: bool = True,
            on_missing: Literal['warn', 'raise', 'ignore'] = 'warn',
            auto_filter: bool = True,
            reduce_sim_time: bool = True,
            validation_idf_scope: Any = None,
            keep_available_outputs: bool = False,
    ) -> dict:
        """Adds Output:Variable objects from DataFrame and/or list.

        - ``mode='append'`` (default): keep existing objects and add only missing ones.
        - ``mode='replace'``: remove all existing Output:Variable objects in every scoped
          IDF first, then add the requested rows. The removal happens even when the
          requested selection ends up empty after validation (a warning is emitted).

        Rows with an empty ``frequency`` are expanded using ``self.output_frequencies``.

        :param df_output_variable: DataFrame with columns key_value, variable_name,
            frequency and optionally schedule_name.
        :param output_variables: alternative list to define variables. Supports:

            - str: variable_name (with key_value='*' and frequencies from self.output_frequencies)
            - tuple/list of 2 elements: (key_value, variable_name)
            - dict: variable_name (+ optional key_value, frequency, schedule_name)
        :param validate: when True (default), validates requested variables against
            discovered outputs from a lightweight test simulation (cached in
            ``self.available_outputs_``) before modifying the IDFs.
        :param on_missing: behaviour when some requested variables are not available.
        :param auto_filter: when True and validate=True, skip missing variables instead
            of adding them to the IDF.
        :param reduce_sim_time: when validate=True, reduce runtime for the discovery test.
        :param idf_scope: IDFs to modify. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to modify fewer IDFs.
        :param validation_idf_scope: IDFs to use for discovery/validation. Defaults
            to idf_scope. Use 'first' to validate once while applying to all IDFs.
        :param keep_available_outputs: when validating, keep the temporary
            ``available_outputs`` folder if True.
        :param mode: 'append' or 'replace'.
        :return: report dict with per-IDF counts (`added`, `skipped_existing`,
            `removed_replace`, `missing`, `filtered_missing`) and aggregated totals.

        Usage
        -----
        Use `SimulationBase.set_output_variables_to_idf` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.set_output_variables_to_idf(df_output_variable=..., output_variables=..., idf_scope=..., ...)
        """
        if mode not in {'append', 'replace'}:
            raise ValueError("mode must be 'append' or 'replace'.")
        if on_missing not in {'warn', 'raise', 'ignore'}:
            raise ValueError("on_missing must be 'warn', 'raise', or 'ignore'.")

        report: dict = {
            'idf_scope': self._idf_scope_label(idf_scope),
            'mode': mode,
            'validated': False,
            'added': 0,
            'skipped_existing': 0,
            'removed_replace': 0,
            'missing': [],
            'filtered_missing': [],
            'buildings': {},
        }

        outputs_df = pd.DataFrame(columns=['key_value', 'variable_name', 'frequency', 'schedule_name'])
        if df_output_variable is not None and len(df_output_variable) > 0:
            outputs_df = pd.concat([outputs_df, df_output_variable.copy()], ignore_index=True)

        if output_variables is not None:
            variable_rows = []
            for item in output_variables:
                if isinstance(item, dict):
                    variable_name = item.get('variable_name', item.get('Variable_Name', ''))
                    key_value = item.get('key_value', item.get('Key_Value', '*'))
                    schedule_name = item.get('schedule_name', item.get('Schedule_Name', ''))
                    if 'frequency' in item:
                        freqs = [item.get('frequency')]
                    elif 'Reporting_Frequency' in item:
                        freqs = [item.get('Reporting_Frequency')]
                    else:
                        freqs = list(self.output_frequencies)
                elif isinstance(item, (tuple, list)) and len(item) == 2:
                    key_value, variable_name = item
                    schedule_name = ''
                    freqs = list(self.output_frequencies)
                else:
                    key_value = '*'
                    variable_name = item
                    schedule_name = ''
                    freqs = list(self.output_frequencies)

                for freq in freqs:
                    variable_rows.append({
                        'key_value': key_value,
                        'variable_name': variable_name,
                        'frequency': freq,
                        'schedule_name': schedule_name,
                    })

            if len(variable_rows) > 0:
                outputs_df = pd.concat([outputs_df, pd.DataFrame(variable_rows)], ignore_index=True)

        if len(outputs_df) == 0 and mode != 'replace':
            return report

        required_cols = {'key_value', 'variable_name', 'frequency'}
        missing_cols = [col for col in required_cols if col not in outputs_df.columns]
        if missing_cols:
            raise ValueError(f"outputs_df must contain columns: {sorted(required_cols)}. Missing: {missing_cols}")

        # Normalize once and expand empty frequencies using self.output_frequencies
        # (same rule applied by set_output_meters_to_idf).
        if 'schedule_name' not in outputs_df.columns:
            outputs_df['schedule_name'] = ''
        outputs_df = outputs_df.fillna('')
        expanded_rows = []
        for _, row in outputs_df.iterrows():
            freq_value = str(row.get('frequency', '')).strip()
            row_freqs = [freq_value] if freq_value != '' else [str(f) for f in self.output_frequencies]
            for row_freq in row_freqs:
                expanded_row = row.copy()
                expanded_row['frequency'] = row_freq
                expanded_rows.append(expanded_row)
        if len(expanded_rows) == 0:
            if mode != 'replace':
                return report
            # Nothing to add, but the outputs of the IDFs are removed, as the arguments say
            validate = False
        else:
            outputs_df = pd.DataFrame(expanded_rows).reset_index(drop=True)

        available_pairs_by_idx: dict[int, set[tuple[str, str]]] = {}
        available_names_by_idx: dict[int, set[str]] = {}
        fallback_available_pairs: set[tuple[str, str]] = set()
        fallback_available_names: set[str] = set()

        validation_scope = idf_scope if validation_idf_scope is None else validation_idf_scope
        if validate:
            discovered = self._get_available_outputs_for_validation(
                validation_scope,
                reduce_sim_time=reduce_sim_time,
                keep_available_outputs=keep_available_outputs,
            )
            validation_buildings = self._resolve_idf_scope(validation_scope)
            df_vars_available = discovered.get('variables', pd.DataFrame())

            if isinstance(df_vars_available, pd.DataFrame) and 'variable_name' in df_vars_available.columns:
                available_work = df_vars_available.copy().fillna('')
                if 'key_value' not in available_work.columns:
                    available_work['key_value'] = ''

                available_work['key_value'] = available_work['key_value'].map(self._norm_output_token)
                available_work['variable_name'] = available_work['variable_name'].map(self._norm_output_token)
                available_work = available_work[available_work['variable_name'] != '']

                if 'idf' in available_work.columns:
                    idx_by_idf = {
                        self._get_idf_identifier(building, idx): idx
                        for (idx, building) in validation_buildings
                    }
                    for idf_id, subset in available_work.groupby('idf', sort=False):
                        idx = idx_by_idf.get(str(idf_id))
                        if idx is None:
                            continue
                        pair_set = set(subset[['key_value', 'variable_name']].itertuples(index=False, name=None))
                        available_pairs_by_idx[idx] = pair_set
                        available_names_by_idx[idx] = {
                            str(v) for v in subset['variable_name'].tolist() if str(v).strip() != ''
                        }
                else:
                    pair_set = set(available_work[['key_value', 'variable_name']].itertuples(index=False, name=None))
                    name_set = {str(v) for v in available_work['variable_name'].tolist() if str(v).strip() != ''}
                    for val_idx, _ in validation_buildings:
                        available_pairs_by_idx[val_idx] = set(pair_set)
                        available_names_by_idx[val_idx] = set(name_set)

            if len(available_pairs_by_idx) == 1:
                fallback_available_pairs = next(iter(available_pairs_by_idx.values()))
                fallback_available_names = next(iter(available_names_by_idx.values()))
            elif len(available_pairs_by_idx) > 1:
                fallback_available_pairs = set.intersection(*available_pairs_by_idx.values())
                fallback_available_names = set.intersection(*available_names_by_idx.values())

            if len(available_pairs_by_idx) == 0:
                warnings.warn(
                    'Output validation was requested but no available Output:Variable outputs '
                    'could be discovered; requested variables will be added without validation.',
                    stacklevel=find_stack_level()
                )

        report['validated'] = validate and len(available_pairs_by_idx) > 0

        def _is_available_variable(row: pd.Series, available_pairs: set[tuple[str, str]], available_names: set[str]) -> bool:
            variable_name = self._norm_output_token(row.get('variable_name', ''))
            if variable_name == '':
                return False
            key_value = self._norm_output_token(row.get('key_value', ''))
            if key_value in {'', '*'}:
                return variable_name in available_names
            # RDD/MDD-based discovery reports pairs with '*' as key_value, so a
            # wildcard availability entry also validates specific-key requests.
            return (key_value, variable_name) in available_pairs or ('*', variable_name) in available_pairs

        scoped_buildings = self._resolve_idf_scope(idf_scope)
        for idx, b in scoped_buildings:
            idf_id = self._get_idf_identifier(b, idx)
            building_report = {
                'added': 0,
                'skipped_existing': 0,
                'removed_replace': 0,
                'missing': [],
                'filtered_missing': [],
            }
            report['buildings'][idf_id] = building_report

            outputs_for_building = outputs_df
            if 'idf' in outputs_df.columns:
                # The rows without IDF (those of the list, beside a table with that column) are of all of them
                of_building = outputs_df['idf'].astype(str).isin(['', idf_id])
                outputs_for_building = outputs_df[of_building].drop(columns=['idf'])

            outputs_for_building = outputs_for_building.copy()
            outputs_for_building['frequency'] = outputs_for_building['frequency'].astype(str)
            outputs_for_building = outputs_for_building.drop_duplicates(
                subset=['key_value', 'variable_name', 'frequency', 'schedule_name'],
                keep='first',
            )

            available_pairs = available_pairs_by_idx.get(idx, fallback_available_pairs)
            available_names = available_names_by_idx.get(idx, fallback_available_names)
            has_validation_result = validate and len(available_pairs_by_idx) > 0

            if has_validation_result and len(outputs_for_building) > 0:
                availability_mask = outputs_for_building.apply(
                    lambda row: _is_available_variable(row, available_pairs, available_names),
                    axis=1,
                )
                missing_rows = outputs_for_building.loc[~availability_mask, ['key_value', 'variable_name']].drop_duplicates()
                if len(missing_rows) > 0:
                    missing_specs = [
                        (str(r['key_value']), str(r['variable_name']))
                        for (_, r) in missing_rows.iterrows()
                    ]
                    building_report['missing'] = missing_specs
                    if auto_filter:
                        building_report['filtered_missing'] = missing_specs
                    msg = (
                        "Some requested Output:Variable (key_value, variable_name) values are not available in this model "
                        f"for IDF '{idf_id}' (and will be ignored={auto_filter}): {missing_specs}"
                    )
                    if on_missing == 'raise':
                        raise ValueError(msg)
                    if on_missing == 'warn':
                        warnings.warn(msg, stacklevel=find_stack_level())

                if auto_filter:
                    outputs_for_building = outputs_for_building.loc[availability_mask]

            if mode == 'replace':
                existing_variables = list(self._idfobjects_get_case(b, 'Output:Variable'))
                for existing in existing_variables:
                    b.removeidfobject(existing)
                building_report['removed_replace'] = len(existing_variables)
                if len(outputs_for_building) == 0:
                    warnings.warn(
                        f"mode='replace' removed all existing Output:Variable objects in IDF '{idf_id}' "
                        'but no requested variables remained to be added.', stacklevel=find_stack_level()
                    )

            if len(outputs_for_building) == 0:
                continue

            existing_keys = {
                self._variable_key_from_obj(existing)
                for existing in self._idfobjects_get_case(b, 'Output:Variable')
            }
            for _, row in outputs_for_building.iterrows():
                key = (
                    self._norm_output_token(row.get('key_value', '')),
                    self._norm_output_token(row.get('variable_name', '')),
                    self._norm_output_token(str(row.get('frequency', ''))),
                    self._norm_output_token(row.get('schedule_name', '')),
                )
                if key in existing_keys:
                    building_report['skipped_existing'] += 1
                    continue
                b.newidfobject(
                    'Output:Variable',
                    Key_Value=row.get('key_value', ''),
                    Variable_Name=row.get('variable_name', ''),
                    Reporting_Frequency=str(row.get('frequency', '')).capitalize(),
                    Schedule_Name=row.get('schedule_name', ''),
                )
                existing_keys.add(key)
                building_report['added'] += 1

        report['added'] = sum(br['added'] for br in report['buildings'].values())
        report['skipped_existing'] = sum(br['skipped_existing'] for br in report['buildings'].values())
        report['removed_replace'] = sum(br['removed_replace'] for br in report['buildings'].values())
        for aggregate_key in ('missing', 'filtered_missing'):
            aggregated_specs = []
            for br in report['buildings'].values():
                for spec in br[aggregate_key]:
                    if spec not in aggregated_specs:
                        aggregated_specs.append(spec)
            report[aggregate_key] = aggregated_specs
        return report

    def set_output_var_df_to_idf(
            self,
            outputs_df: pd.DataFrame = None,
            idf_scope: Any = 'all',
            mode: Literal['append', 'replace'] = 'append',
    ):
        """Legacy wrapper. Use set_output_variables_to_idf instead.
        
        Parameters
        ----------
        outputs_df : Any
            Table of the output variables, with the columns 'key_value', 'variable_name', 'frequency' and, optionally,
            'schedule_name'.
        idf_scope : Any
            IDFs to use: 'all' (default), 'first', or the position (from 0) or the name of an IDF, or a list of them.
        mode : Any
            'append' (default, added to those that are already in the IDF) or 'replace' (the Output:Variable objects
            of the IDF are removed first).
        
        Usage
        -----
        Use `SimulationBase.set_output_var_df_to_idf` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.set_output_var_df_to_idf(outputs_df=..., idf_scope=..., mode=...)
        """
        warnings.warn(
            "set_output_var_df_to_idf is deprecated and will be removed in a future version. "
            "Use set_output_variables_to_idf(df_output_variable=..., output_variables=..., ...) instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        # Legacy behaviour: this wrapper never validated against a test simulation.
        return self.set_output_variables_to_idf(
            df_output_variable=outputs_df,
            output_variables=None,
            idf_scope=idf_scope,
            mode=mode,
            validate=False,
        )

    def keep_only_outputs_in_idfs(
            self,
            df_output_variable: Optional[pd.DataFrame] = None,
            df_output_meter: Optional[pd.DataFrame] = None,
            output_variables: Optional[Union[list[str], list[tuple[str, str]], list[dict]]] = None,
            output_meters: Optional[list[Union[str, dict]]] = None,
            match: Literal['exact', 'case_insensitive', 'contains', 'regex'] = 'case_insensitive',
            idf_scope: Any = 'all',
            dry_run: bool = False,
    ) -> dict:
        """Remove Output:Meter and/or Output:Variable objects not matching the requested selection.
        
        This method edits existing IDF output objects only; it does not run EnergyPlus and it does
        not add missing outputs. ``None`` means "do not filter this output type"; an empty list or
        empty DataFrame means "remove all objects of this output type".
        
        :param df_output_variable: optional DataFrame with columns such as key_value,
            variable_name, frequency and schedule_name.
        :param df_output_meter: optional DataFrame with key_name and optionally frequency.
        :param output_variables: variable wishlist. Items can be variable names, (key_value,
            variable_name) tuples, or dictionaries with key_value, variable_name and frequency.
        :param output_meters: meter wishlist. Items can be key names or dictionaries with key_name
            and frequency.
        :param match: matching mode for text fields.
        :param idf_scope: IDFs to filter. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to filter fewer IDFs.
        :param dry_run: when True, return the report without modifying the IDFs.
        :return: report dict with kept/removed counts per IDF.
        
        Usage
        -----
        Use `SimulationBase.keep_only_outputs_in_idfs` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.keep_only_outputs_in_idfs(df_output_variable=..., df_output_meter=..., output_variables=..., ...)
        """
        filter_meters = df_output_meter is not None or output_meters is not None
        filter_variables = df_output_variable is not None or output_variables is not None

        if not filter_meters and not filter_variables:
            raise ValueError(
                'At least one output selection must be provided. '
                'Use an empty list/DataFrame to remove all objects of a type.'
            )

        def _clean(value: Any) -> str:
            try:
                if pd.isna(value):
                    return ''
            except (TypeError, ValueError):
                pass
            return str(value).strip()

        def _field_matches(actual: Any, expected: Any) -> bool:
            expected_clean = _clean(expected)
            if expected_clean == '':
                return True
            actual_clean = _clean(actual)
            if match == 'exact':
                return actual_clean == expected_clean
            if match == 'case_insensitive':
                return actual_clean.upper() == expected_clean.upper()
            if match == 'contains':
                return expected_clean.upper() in actual_clean.upper()
            if match == 'regex':
                return re.search(expected_clean, actual_clean) is not None
            raise ValueError(f"Unknown match mode: {match}")

        def _spec_matches(fields: dict[str, Any], specs: list[dict[str, Any]]) -> bool:
            if not specs:
                return False
            for spec in specs:
                if all(_field_matches(fields.get(key, ''), value) for key, value in spec.items()):
                    return True
            return False

        def _meter_specs(idf_id: Optional[str] = None) -> list[dict[str, Any]]:
            specs: list[dict[str, Any]] = []
            if df_output_meter is not None:
                if 'key_name' not in df_output_meter.columns and len(df_output_meter) > 0:
                    raise ValueError("df_output_meter must contain a 'key_name' column.")
                df_source = df_output_meter
                if idf_id is not None and 'idf' in df_output_meter.columns:
                    df_source = df_output_meter[df_output_meter['idf'].astype(str) == idf_id]
                for _, row in df_source.iterrows():
                    spec = {'key_name': row.get('key_name', '')}
                    if 'frequency' in df_output_meter.columns:
                        spec['frequency'] = row.get('frequency', '')
                    specs.append(spec)
            if output_meters is not None:
                for meter in output_meters:
                    if isinstance(meter, dict):
                        spec = {'key_name': meter.get('key_name', meter.get('Key_Name', ''))}
                        if 'frequency' in meter:
                            spec['frequency'] = meter.get('frequency', '')
                        elif 'Reporting_Frequency' in meter:
                            spec['frequency'] = meter.get('Reporting_Frequency', '')
                    else:
                        spec = {'key_name': meter}
                    specs.append(spec)
            return specs

        def _variable_specs(idf_id: Optional[str] = None) -> list[dict[str, Any]]:
            specs: list[dict[str, Any]] = []
            if df_output_variable is not None:
                if 'variable_name' not in df_output_variable.columns and len(df_output_variable) > 0:
                    raise ValueError("df_output_variable must contain a 'variable_name' column.")
                df_source = df_output_variable
                if idf_id is not None and 'idf' in df_output_variable.columns:
                    df_source = df_output_variable[df_output_variable['idf'].astype(str) == idf_id]
                for _, row in df_source.iterrows():
                    spec = {'variable_name': row.get('variable_name', '')}
                    if 'key_value' in df_output_variable.columns:
                        spec['key_value'] = row.get('key_value', '')
                    if 'frequency' in df_output_variable.columns:
                        spec['frequency'] = row.get('frequency', '')
                    if 'schedule_name' in df_output_variable.columns:
                        spec['schedule_name'] = row.get('schedule_name', '')
                    specs.append(spec)
            if output_variables is not None:
                for variable in output_variables:
                    if isinstance(variable, dict):
                        spec = {'variable_name': variable.get('variable_name', variable.get('Variable_Name', ''))}
                        if 'key_value' in variable:
                            spec['key_value'] = variable.get('key_value', '')
                        elif 'Key_Value' in variable:
                            spec['key_value'] = variable.get('Key_Value', '')
                        if 'frequency' in variable:
                            spec['frequency'] = variable.get('frequency', '')
                        elif 'Reporting_Frequency' in variable:
                            spec['frequency'] = variable.get('Reporting_Frequency', '')
                    elif isinstance(variable, (tuple, list)) and len(variable) == 2:
                        spec = {'key_value': variable[0], 'variable_name': variable[1]}
                    else:
                        spec = {'variable_name': variable}
                    specs.append(spec)
            return specs

        report: dict = {
            'idf_scope': self._idf_scope_label(idf_scope),
            'dry_run': dry_run,
            'buildings': {},
        }

        for idx, building in self._resolve_idf_scope(idf_scope):
            idf_id = self._get_idf_identifier(building, idx)
            building_report = {}
            meter_specs = _meter_specs(idf_id)
            variable_specs = _variable_specs(idf_id)

            if filter_meters:
                meter_objects = list(self._idfobjects_get_case(building, 'Output:Meter'))
                removed = 0
                kept = 0
                for obj in meter_objects:
                    fields = {
                        'key_name': getattr(obj, 'Key_Name', ''),
                        'frequency': getattr(obj, 'Reporting_Frequency', ''),
                    }
                    if _spec_matches(fields, meter_specs):
                        kept += 1
                    else:
                        removed += 1
                        if not dry_run:
                            building.removeidfobject(obj)
                building_report['meters'] = {'kept': kept, 'removed': removed}

            if filter_variables:
                variable_objects = list(self._idfobjects_get_case(building, 'Output:Variable'))
                removed = 0
                kept = 0
                for obj in variable_objects:
                    fields = {
                        'key_value': getattr(obj, 'Key_Value', ''),
                        'variable_name': getattr(obj, 'Variable_Name', ''),
                        'frequency': getattr(obj, 'Reporting_Frequency', ''),
                        'schedule_name': getattr(obj, 'Schedule_Name', ''),
                    }
                    if _spec_matches(fields, variable_specs):
                        kept += 1
                    else:
                        removed += 1
                        if not dry_run:
                            building.removeidfobject(obj)
                building_report['variables'] = {'kept': kept, 'removed': removed}

            report['buildings'][idf_id] = building_report

        return report

    def set_output_meters_to_idf(
            self,
            df_output_meter: Optional[pd.DataFrame] = None,
            output_meters: Optional[list[Union[str, dict]]] = None,
            idf_scope: Any = 'all',
            mode: Literal['append', 'replace'] = 'append',
            validate: bool = True,
            on_missing: Literal['warn', 'raise', 'ignore'] = 'warn',
            auto_filter: bool = True,
            reduce_sim_time: bool = True,
            validation_idf_scope: Any = None,
            keep_available_outputs: bool = False,
    ) -> dict:
        """Adds Output:Meter objects from DataFrame and/or list.

        - ``mode='append'`` (default): keep existing objects and add only missing ones.
        - ``mode='replace'``: remove all existing Output:Meter objects in every scoped
          IDF first, then add the requested rows. The removal happens even when the
          requested selection ends up empty after validation (a warning is emitted).

        Rows with an empty ``frequency`` are expanded using ``self.output_frequencies``.

        :param df_output_meter: optional DataFrame with a key_name column and optionally
            frequency. When frequency is missing/empty, self.output_frequencies is used.
        :param output_meters: optional meter list. Each item can be:

            - str: key_name (frequencies from self.output_frequencies)
            - dict: key_name (+ optional frequency or Reporting_Frequency)
        :param validate: when True (default), validates requested meters against
            discovered outputs from a lightweight test simulation (cached in
            ``self.available_outputs_``) before modifying the IDFs.
        :param on_missing: behaviour when some requested meters are not available.
        :param auto_filter: when True and validate=True, skip missing meters instead of adding
            them to the IDF (avoids EnergyPlus warnings like "invalid Key Name - not found").
        :param reduce_sim_time: when validate=True, reduce runtime for the availability test.
        :param idf_scope: IDFs to modify. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to modify fewer IDFs.
        :param validation_idf_scope: IDFs to use for discovery/validation. Defaults
            to idf_scope. Use 'first' to validate once while applying to all IDFs.
        :param keep_available_outputs: when validating, keep the temporary
            ``available_outputs`` folder if True.
        :param mode: 'append' or 'replace'.
        :return: report dict with per-IDF counts (`added`, `skipped_existing`,
            `removed_replace`, `missing`, `filtered_missing`) and aggregated totals.

        Usage
        -----
        Use `SimulationBase.set_output_meters_to_idf` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.set_output_meters_to_idf(df_output_meter=..., output_meters=..., idf_scope=..., ...)
        """
        if mode not in {'append', 'replace'}:
            raise ValueError("mode must be 'append' or 'replace'.")
        if on_missing not in {'warn', 'raise', 'ignore'}:
            raise ValueError("on_missing must be 'warn', 'raise', or 'ignore'.")

        report: dict = {
            'idf_scope': self._idf_scope_label(idf_scope),
            'mode': mode,
            'validated': False,
            'added': 0,
            'skipped_existing': 0,
            'removed_replace': 0,
            'missing': [],
            'filtered_missing': [],
            'buildings': {},
        }

        meter_input_df = pd.DataFrame(columns=['key_name', 'frequency'])
        if df_output_meter is not None and len(df_output_meter) > 0:
            meter_input_df = pd.concat([meter_input_df, df_output_meter.copy()], ignore_index=True)

        if output_meters is not None:
            meter_rows = []
            for item in output_meters:
                if isinstance(item, dict):
                    key_name = item.get('key_name', item.get('Key_Name', ''))
                    if 'frequency' in item:
                        freqs = [item.get('frequency')]
                    elif 'Reporting_Frequency' in item:
                        freqs = [item.get('Reporting_Frequency')]
                    else:
                        freqs = list(self.output_frequencies)
                else:
                    key_name = item
                    freqs = list(self.output_frequencies)

                for freq in freqs:
                    meter_rows.append({'key_name': key_name, 'frequency': freq})

            if len(meter_rows) > 0:
                meter_input_df = pd.concat([meter_input_df, pd.DataFrame(meter_rows)], ignore_index=True)

        if len(meter_input_df) == 0 and mode != 'replace':
            return report

        if 'key_name' not in meter_input_df.columns:
            raise ValueError("df_output_meter must contain a 'key_name' column.")

        def _norm_freq(value: Any) -> str:
            return '' if value is None else str(value).strip()

        meter_input_df = meter_input_df.copy().fillna('')
        if 'frequency' not in meter_input_df.columns:
            meter_input_df['frequency'] = ''
        meter_input_df['key_name'] = meter_input_df['key_name'].map(self._norm_output_token)
        meter_input_df['frequency'] = meter_input_df['frequency'].map(_norm_freq)
        meter_input_df = meter_input_df[meter_input_df['key_name'] != '']
        if 'idf' not in meter_input_df.columns:
            meter_input_df['idf'] = ''
        meter_input_df['idf'] = meter_input_df['idf'].astype(str)
        meter_input_df = meter_input_df.drop_duplicates(
            subset=['key_name', 'frequency', 'idf'], keep='first').reset_index(drop=True)
        if len(meter_input_df) == 0 and mode != 'replace':
            return report

        scoped_buildings = self._resolve_idf_scope(idf_scope)
        validation_scope = idf_scope if validation_idf_scope is None else validation_idf_scope
        validation_buildings = self._resolve_idf_scope(validation_scope)

        available_by_idx: dict[int, set[str]] = {}
        if validate and len(meter_input_df) > 0:
            discovered = self._get_available_outputs_for_validation(
                validation_scope,
                reduce_sim_time=reduce_sim_time,
                keep_available_outputs=keep_available_outputs,
            )
            df_meters_available = discovered.get('meters', pd.DataFrame())

            if isinstance(df_meters_available, pd.DataFrame) and 'key_name' in df_meters_available.columns:
                available_work = df_meters_available.copy().fillna('')
                available_work['key_name'] = available_work['key_name'].map(self._norm_output_token)
                available_work = available_work[available_work['key_name'] != '']

                if 'idf' in available_work.columns:
                    idx_by_idf = {
                        self._get_idf_identifier(building, idx): idx
                        for (idx, building) in validation_buildings
                    }
                    for idf_id, subset in available_work.groupby('idf', sort=False):
                        idx = idx_by_idf.get(str(idf_id))
                        if idx is None:
                            continue
                        available_by_idx[idx] = set(subset['key_name'].tolist())
                else:
                    meter_set = set(available_work['key_name'].tolist())
                    for val_idx, _ in validation_buildings:
                        available_by_idx[val_idx] = set(meter_set)

            if len(available_by_idx) == 0:
                warnings.warn(
                    'Output validation was requested but no available Output:Meter outputs '
                    'could be discovered; requested meters will be added without validation.',
                    stacklevel=find_stack_level()
                )

        report['validated'] = validate and len(available_by_idx) > 0

        fallback_available_set: set[str] = set()
        if len(available_by_idx) == 1:
            fallback_available_set = next(iter(available_by_idx.values()))
        elif len(available_by_idx) > 1:
            fallback_available_set = set.intersection(*available_by_idx.values())

        for idx, b in scoped_buildings:
            idf_id = self._get_idf_identifier(b, idx)
            building_report = {
                'added': 0,
                'skipped_existing': 0,
                'removed_replace': 0,
                'missing': [],
                'filtered_missing': [],
            }
            report['buildings'][idf_id] = building_report

            # The rows of a table with the column 'idf' (that of select_outputs) are those of each IDF, as for the
            # variables; those without IDF, of all of them
            meters_for_building = meter_input_df[meter_input_df['idf'].isin(['', idf_id])]
            requested = sorted(set(meters_for_building['key_name'].tolist()))
            requested_set = set(requested)

            available_set = available_by_idx.get(idx, fallback_available_set)
            has_validation_result = validate and len(requested_set) > 0 and len(available_by_idx) > 0
            if has_validation_result:
                missing = sorted(requested_set - available_set)
                if missing:
                    building_report['missing'] = missing
                    if auto_filter:
                        building_report['filtered_missing'] = missing
                    msg = (
                        "Some requested Output:Meter Key_Name values are not available in this model "
                        f"for IDF '{idf_id}' (and will be ignored={auto_filter}): {missing}"
                    )
                    if on_missing == 'raise':
                        raise ValueError(msg)
                    if on_missing == 'warn':
                        warnings.warn(msg, stacklevel=find_stack_level())

            meters_to_add = requested
            if has_validation_result and auto_filter:
                meters_to_add = [m for m in requested if m in available_set]

            meter_rows_for_building = meters_for_building[meters_for_building['key_name'].isin(meters_to_add)]

            def _freqs_for_meter(meter_name: str) -> list[str]:
                subset = meter_rows_for_building[meter_rows_for_building['key_name'] == meter_name]
                explicit = [str(v).strip() for v in subset['frequency'].tolist() if str(v).strip() != '']
                if len(explicit) > 0:
                    return explicit
                return [str(v) for v in self.output_frequencies]

            if mode == 'replace':
                existing_meters = list(self._idfobjects_get_case(b, 'Output:Meter'))
                for existing in existing_meters:
                    b.removeidfobject(existing)
                building_report['removed_replace'] = len(existing_meters)
                if len(meters_to_add) == 0:
                    warnings.warn(
                        f"mode='replace' removed all existing Output:Meter objects in IDF '{idf_id}' "
                        'but no requested meters remained to be added.', stacklevel=find_stack_level()
                    )

            existing_meter_keys = {
                self._meter_key_from_obj(existing)
                for existing in self._idfobjects_get_case(b, 'Output:Meter')
            }
            for meter in meters_to_add:
                for freq in _freqs_for_meter(meter):
                    key = (
                        self._norm_output_token(meter),
                        self._norm_output_token(freq),
                    )
                    if key in existing_meter_keys:
                        building_report['skipped_existing'] += 1
                        continue
                    b.newidfobject(key='OUTPUT:METER', Key_Name=meter, Reporting_Frequency=freq)
                    existing_meter_keys.add(key)
                    building_report['added'] += 1

        report['added'] = sum(br['added'] for br in report['buildings'].values())
        report['skipped_existing'] = sum(br['skipped_existing'] for br in report['buildings'].values())
        report['removed_replace'] = sum(br['removed_replace'] for br in report['buildings'].values())
        for aggregate_key in ('missing', 'filtered_missing'):
            aggregated_specs = []
            for br in report['buildings'].values():
                for spec in br[aggregate_key]:
                    if spec not in aggregated_specs:
                        aggregated_specs.append(spec)
            report[aggregate_key] = aggregated_specs
        return report

    def set_output_met_objects_to_idf(
            self,
            output_meters: list,
            validate: bool = True,
            on_missing: Literal['warn', 'raise', 'ignore'] = 'warn',
            auto_filter: bool = True,
            reduce_sim_time: bool = True,
            idf_scope: Any = 'all',
            validation_idf_scope: Any = None,
            keep_available_outputs: bool = False,
            mode: Literal['append', 'replace'] = 'append',
    ):
        """Legacy wrapper. Use set_output_meters_to_idf instead.
        
        Parameters
        ----------
        output_meters : Any
            Names of the meters, or dicts with 'key_name' and, optionally, 'frequency' (by default, those of
            output_frequencies).
        validate : Any
            If True (default), the meters are checked against those available in the model.
        on_missing : Any
            What to do with the outputs that the model does not have: 'warn' (default), 'raise' (a ValueError) or
            'ignore'.
        auto_filter : Any
            If True (default), the meters that the model does not have are not added.
        reduce_sim_time : Any
            If True (default), the test simulation that finds the available outputs uses a copy of the model with a
            reduced run time.
        idf_scope : Any
            IDFs to use: 'all' (default), 'first', or the position (from 0) or the name of an IDF, or a list of them.
        validation_idf_scope : Any
            IDFs whose available outputs are used to validate, as idf_scope; None (default) takes those of idf_scope.
        keep_available_outputs : Any
            Boolean or mode flag controlling behaviour.
        mode : Any
            'append' (default, added to those that are already in the IDF) or 'replace' (the Output:Meter objects of
            the IDF are removed first).
        
        Usage
        -----
        Use `SimulationBase.set_output_met_objects_to_idf` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.set_output_met_objects_to_idf(output_meters=..., validate=..., on_missing=..., ...)
        """
        warnings.warn(
            "set_output_met_objects_to_idf is deprecated and will be removed in a future version. "
            "Use set_output_meters_to_idf(df_output_meter=..., output_meters=..., ...) instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.set_output_meters_to_idf(
            df_output_meter=None,
            output_meters=output_meters,
            validate=validate,
            on_missing=on_missing,
            auto_filter=auto_filter,
            reduce_sim_time=reduce_sim_time,
            idf_scope=idf_scope,
            validation_idf_scope=validation_idf_scope,
            keep_available_outputs=keep_available_outputs,
            mode=mode,
        )

    def _prepare_reduced_testsim_building(
        self,
        selected_idx: int,
        selected_building: Any,
        reduce_sim_time: bool = True,
        temp_prefix: str = 'temp_reduced_runtime',
        force_temp_copy: bool = False,
    ) -> tuple[Any, Optional[str]]:
        """Prepare an IDF for short test simulations and return (building, temp_path).

        Parameters
        ----------
        selected_idx : int
            Index of the selected IDF in `self.buildings`.
        selected_building : Any
            Building object selected from the resolved IDF scope.
        reduce_sim_time : bool
            Whether to apply runtime-reduction edits before running EnergyPlus.
        temp_prefix : str
            Prefix used when creating temporary reduced IDF copies.
        force_temp_copy : bool
            Forces copy-loading to avoid mutating the original in-memory IDF.

        Returns
        -------
        tuple[Any, Optional[str]]
            Prepared building and temporary path (or ``None`` when no temp file is created).

        Usage
        -----
        Internal helper reused by output-discovery test-simulation paths.

        Examples
        --------
        building, temp_path = self._prepare_reduced_testsim_building(...)
        """
        building_for_testsim = selected_building
        temp_path = None

        if reduce_sim_time or force_temp_copy:
            from besos.eppy_funcs import get_building

            from accim.sim.accis import numbers_as_text, numbers_with_all_digits, units_from_table

            idf_id = self._get_idf_identifier(selected_building, selected_idx)
            safe_idf_id = re.sub(r'[^A-Za-z0-9_.-]+', '_', idf_id)
            temp_path = f'{temp_prefix}_{selected_idx}_{safe_idf_id}.idf'
            # The copy keeps all the digits of the numbers of the model (since accim 1.2.0)
            with numbers_with_all_digits(), units_from_table(self.idf_writer):
                selected_building.savecopy(temp_path)
            with numbers_as_text(only_wide=True):
                building_for_testsim = get_building(temp_path)

        if reduce_sim_time:
            reduce_runtime(
                idf_object=building_for_testsim,
                maximum_figures_in_shadow_overlap_calculations=200,
                timesteps=2,
            )
            # Ensure autosizing paths (e.g., VRF) have at least one weather-file sizing period.
            sizing_periods = building_for_testsim.idfobjects.get('SIZINGPERIOD:WEATHERFILEDAYS', [])
            if len(sizing_periods) == 0:
                runperiod = building_for_testsim.idfobjects['Runperiod'][0]
                building_for_testsim.newidfobject(
                    'SIZINGPERIOD:WEATHERFILEDAYS',
                    Name='SizingPeriod',
                    Begin_Month=int(runperiod.Begin_Month),
                    Begin_Day_of_Month=int(runperiod.Begin_Day_of_Month),
                    End_Month=int(runperiod.End_Month),
                    End_Day_of_Month=int(runperiod.End_Day_of_Month),
                    Day_of_Week_for_Start_Day='Sunday',
                    Use_Weather_File_Daylight_Saving_Period='Yes',
                    Use_Weather_File_Rain_and_Snow_Indicators='Yes',
                )

        return (building_for_testsim, temp_path)

    @classmethod
    def _ensure_output_variable_dictionary_for_building(
        cls,
        building: Any,
        key_field: str = 'IDF',
    ) -> None:
        """Ensure a parse-friendly Output:VariableDictionary object exists."""
        dictionaries = cls._idfobjects_get_case(building, 'Output:VariableDictionary')
        if len(dictionaries) == 0:
            building.newidfobject('OUTPUT:VARIABLEDICTIONARY', Key_Field=key_field)
            return
        dictionaries[0].Key_Field = key_field

    def get_outputs_df_from_testsim(
        self,
        reduce_sim_time: bool = True,
        idf_scope: Any = 'all',
        keep_available_outputs: bool = False,
    ) -> dict[str, pd.DataFrame]:
        """Deprecated. Use discover_available_outputs instead.

        Parameters
        ----------
        reduce_sim_time : bool
            Forwarded to the internal test-simulation discovery helper.
        idf_scope : Any
            Forwarded to the internal test-simulation discovery helper.
        keep_available_outputs : bool
            Forwarded to the internal test-simulation discovery helper.

        Usage
        -----
        Use `SimulationBase.discover_available_outputs` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.discover_available_outputs(reduce_sim_time=..., idf_scope=...)
        """
        warnings.warn(
            "get_outputs_df_from_testsim is deprecated and will be removed in a future version. "
            "Use discover_available_outputs(prefer='testsimeplus', ...) instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self._get_outputs_df_from_testsim(
            reduce_sim_time=reduce_sim_time,
            idf_scope=idf_scope,
            keep_available_outputs=keep_available_outputs,
        )

    def _get_outputs_df_from_testsim(
        self,
        reduce_sim_time: bool = True,
        idf_scope: Any = 'all',
        keep_available_outputs: bool = False,
    ) -> dict[str, pd.DataFrame]:
        """Gets two pandas DataFrames which contain the Output:Variable and Output:Meter objects from a test simulation.
        Therefore, it won't contain wildcards such as '*'.

        :param reduce_sim_time: True to reduce the simulation runtime
        :param idf_scope: IDFs to test. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to run fewer test simulations.

        :return: dictionary with ``meters`` and ``variables`` DataFrames.

        Parameters
        ----------
        keep_available_outputs : Any
            Boolean or mode flag controlling behaviour.

        Usage
        -----
        Internal discovery helper used by `discover_available_outputs`.

        Examples
        --------
        result = self._get_outputs_df_from_testsim(reduce_sim_time=..., idf_scope=..., keep_available_outputs=...)
        """
        # Looked up in main at each call: the tests replace them there
        from accim.parametric_and_optimisation.main import print_available_outputs_mod
        scoped_buildings = self._resolve_idf_scope(idf_scope)
        if len(scoped_buildings) > 1:
            meter_dfs = []
            variable_dfs = []
            for idx, building in scoped_buildings:
                scoped_outputs = self._get_outputs_df_from_testsim(
                    reduce_sim_time=reduce_sim_time,
                    idf_scope=idx,
                    keep_available_outputs=keep_available_outputs,
                )
                df_meters = scoped_outputs['meters']
                df_vars = scoped_outputs['variables']
                idf_id = self._get_idf_identifier(building, idx)
                df_meters.insert(0, 'idf', idf_id)
                df_vars.insert(0, 'idf', idf_id)
                meter_dfs.append(df_meters)
                variable_dfs.append(df_vars)
            return {
                'meters': pd.concat(meter_dfs, ignore_index=True) if meter_dfs else pd.DataFrame(columns=['key_name', 'frequency']),
                'variables': pd.concat(variable_dfs, ignore_index=True) if variable_dfs else pd.DataFrame(columns=['key_value', 'variable_name', 'frequency']),
            }

        if len(scoped_buildings) == 0:
            return {
                'meters': pd.DataFrame(columns=['key_name', 'frequency']),
                'variables': pd.DataFrame(columns=['key_value', 'variable_name', 'frequency']),
            }

        selected_idx, selected_building = scoped_buildings[0]
        building_for_testsim, temp_path = self._prepare_reduced_testsim_building(
            selected_idx=selected_idx,
            selected_building=selected_building,
            reduce_sim_time=reduce_sim_time,
            temp_prefix='temp_reduced_runtime',
        )
        # With a folder of that name (of the user, or of another call), only the new files are deleted
        existing_paths = paths_in('available_outputs')
        try:
            # Only the names of the outputs of this test simulation are read, which are the same without the hook of
            # the setpoints of the model (those of the SET): EnergyPlus alone runs it, several times faster. BESOS
            # writes its model with eppy as idf_writer says, without the schedules of the outputs of the model, whose
            # lines of the ESO file it does not read (print_available_outputs_mod; the model keeps them)
            with _without_setpoint_hooks():
                available_outputs = print_available_outputs_mod(
                    building_for_testsim,
                    out_dir='available_outputs',
                    keep_out_dir=keep_available_outputs or bool(existing_paths),
                    idf_writer=self.idf_writer,
                )
            if existing_paths and not keep_available_outputs:
                remove_paths(created_since(existing_paths, 'available_outputs'))
        finally:
            if temp_path is not None:
                try:
                    from os import remove
                    remove(temp_path)
                except OSError:
                    # Best-effort clean-up: a copy of the model stays in the temporary folder of the system
                    pass
        df_outputmeters = pd.DataFrame(available_outputs.meterreaderlist, columns=['key_name', 'frequency'])
        df_outputvariables = pd.DataFrame(available_outputs.variablereaderlist, columns=['key_value', 'variable_name', 'frequency'])

        # --------------------------------------------------------------
        # Add an "object" column to ease filtering/grouping.
        #
        # Rules:
        # - People-instance outputs: map instance key (e.g. "Floor_1 PeopleName")
        #   to the underlying Space (or Zone-derived Space) using the IDF hierarchy.
        # - EMS outputs: try to infer the related Zone/Space from variable_name.
        # - Everything else: default to key_value/key_name.
        # --------------------------------------------------------------
        def _norm_token(value: Any) -> str:
            s = '' if value is None else str(value)
            return s.upper().replace(':', '_').replace(' ', '_')

        # Build candidates from IDF names.
        # If the model defines Spaces, prefer Spaces only (avoid zone/ems substrings);
        # otherwise fall back to Zones.
        space_candidates: list[str] = []
        zone_candidates: list[str] = []
        for obj in building_for_testsim.idfobjects.get('SPACE', []):
            name = getattr(obj, 'Name', None)
            if name:
                space_candidates.append(str(name))
        for obj in building_for_testsim.idfobjects.get('ZONE', []):
            name = getattr(obj, 'Name', None)
            if name:
                zone_candidates.append(str(name))

        candidates: list[str] = space_candidates if len(space_candidates) > 0 else zone_candidates

        # Deduplicate while preserving order
        seen = set()
        candidates = [c for c in candidates if not (c.upper() in seen or seen.add(c.upper()))]
        candidates_norm = sorted({_norm_token(c) for c in candidates if c}, key=len, reverse=True)
        candidates_norm_to_original = { _norm_token(c): c for c in candidates if c }

        # Build mapping of People instance key_value -> Space name, with the names EnergyPlus gives the
        # instances ('<People Name>' for People assigned to a Space or to a Zone of one space)
        try:
            from accim.utils import get_people_hierarchy, get_people_instances
            people_hierarchy = get_people_hierarchy(building_for_testsim)
            instance_to_space: dict[str, str] = {
                _norm_token(instance['name']): str(instance['space'])
                for instance in get_people_instances(building_for_testsim)
            }
        except Exception:
            people_hierarchy = {}
            instance_to_space = {}

        # Output:Variable -> object
        if not df_outputvariables.empty:
            objects_out: list[str] = []
            for (_, r) in df_outputvariables.iterrows():
                key_value = r.get('key_value', None)
                var_name = r.get('variable_name', None)
                kv_norm = _norm_token(key_value)

                # People instance: map to Space
                if kv_norm in instance_to_space:
                    objects_out.append(instance_to_space[kv_norm])
                    continue

                # EMS: infer from variable_name if possible
                if kv_norm == 'EMS':
                    vn_norm = _norm_token(var_name)
                    matched = None
                    for cand_norm in candidates_norm:
                        if cand_norm and cand_norm in vn_norm:
                            matched = cand_norm
                            break
                    if matched is not None:
                        # Recover original casing if possible
                        original = candidates_norm_to_original.get(matched, str(key_value))
                        objects_out.append(original)
                    else:
                        objects_out.append(str(key_value))
                    continue

                # Other objects:
                # If the model defines Spaces, prefer returning ONLY Space names by
                # extracting a Space substring from key_value when present.
                # If no Spaces exist, do the same with Zones.
                if len(space_candidates) > 0:
                    matched = None
                    for cand_norm in candidates_norm:
                        if cand_norm and cand_norm in kv_norm:
                            matched = cand_norm
                            break
                    if matched is not None:
                        objects_out.append(candidates_norm_to_original.get(matched, str(key_value)))
                    else:
                        objects_out.append(str(key_value))
                else:
                    # No Spaces in the model → fallback to Zones (already in candidates)
                    matched = None
                    for cand_norm in candidates_norm:
                        if cand_norm and cand_norm in kv_norm:
                            matched = cand_norm
                            break
                    if matched is not None:
                        objects_out.append(candidates_norm_to_original.get(matched, str(key_value)))
                    else:
                        objects_out.append(str(key_value))

            df_outputvariables['object'] = objects_out

        # Output:Meter -> object
        if not df_outputmeters.empty:
            meter_objects: list[str] = []
            for (_, r) in df_outputmeters.iterrows():
                key_name = r.get('key_name', None)
                kn_norm = _norm_token(key_name)
                matched = None
                for cand_norm in candidates_norm:
                    if cand_norm and cand_norm in kn_norm:
                        matched = cand_norm
                        break
                if matched is not None:
                    original = next((c for c in candidates if _norm_token(c) == matched), str(key_name))
                    meter_objects.append(original)
                else:
                    meter_objects.append(str(key_name))
            df_outputmeters['object'] = meter_objects

        # Light validation: object should not be a People name nor a People instance key
        people_names_upper = {str(k).upper() for k in (people_hierarchy or {}).keys()}
        if not df_outputvariables.empty and people_names_upper:
            _obj_upper = df_outputvariables['object'].astype(str).str.upper()
            # Avoid false positives by only checking exact equality
            is_people = _obj_upper.isin(people_names_upper)
            if is_people.any():
                names = list(dict.fromkeys(df_outputvariables.loc[is_people, 'object'].astype(str)))
                warnings.warn(
                    f"The column 'object' of the output variables has the names of People objects ({names}), whose "
                    'space or zone was not found, instead of those of spaces or zones.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )

        return {
            'meters': df_outputmeters,
            'variables': df_outputvariables,
        }

    # ------------------------------------------------------------------
    # Outputs preflight (discover → select → clear → apply)
    # ------------------------------------------------------------------

    def discover_available_outputs(
        self,
        reduce_sim_time: bool = True,
        prefer: Literal['testsimeplus', 'rdd_mdd'] = 'testsimeplus',
        refresh: bool = False,
        idf_scope: Any = 'all',
        keep_available_outputs: bool = False,
    ) -> dict[str, Any]:
        """Discovers which outputs are actually available for this model.
        
        This is intended as a preflight step before choosing outputs.
        
        :param reduce_sim_time: when using EnergyPlus test-sim discovery, reduce runtime.
        :param prefer: 'testsimeplus' (default) uses a lightweight EnergyPlus run via
            a lightweight EnergyPlus test simulation; 'rdd_mdd' reads `available_outputs/eplusout.rdd`
            and `available_outputs/eplusout.mdd` when available, otherwise generates
            them with a reduced test simulation of the first IDF of ``idf_scope`` (with a warning if there
            are several) and parses them directly. Since accim 1.2.0, the copy of
            the model of the test simulation has the ``Output:Variable`` objects without their schedule
            (their field Schedule Name), whose lines of the ESO file besos does not read: the model keeps
            its schedules.
        :param refresh: when False, reuse cached results in ``self.available_outputs_``.
        :param idf_scope: IDFs to discover. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to run fewer test simulations.
        :param keep_available_outputs: when False (default), removes the temporary
            ``available_outputs`` directory once discovery is done.
        :return: dictionary with keys ``meters``, ``variables`` and ``meta``.
        
        Usage
        -----
        Use `SimulationBase.discover_available_outputs` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.discover_available_outputs(reduce_sim_time=..., prefer=..., refresh=..., ...)
        """
        # Looked up in main at each call: the tests replace them there
        from accim.parametric_and_optimisation.main import (
            _outputs_without_schedule, get_mdd_file_as_df, get_rdd_file_as_df)
        if prefer not in {'testsimeplus', 'rdd_mdd'}:
            raise ValueError(
                f"Invalid prefer value: {prefer!r}. Allowed values are: 'testsimeplus', 'rdd_mdd'."
            )
        requested_prefer = prefer
        scope_label = self._idf_scope_label(idf_scope)
        if not refresh and hasattr(self, 'available_outputs_') and isinstance(getattr(self, 'available_outputs_'), dict):
            cached = self.available_outputs_
            if 'df_meters' in cached and 'df_vars' in cached and 'meta' in cached:
                cached_meta = dict(cached['meta'])
                cached_prefer = cached_meta.get('requested_prefer', cached_meta.get('prefer'))
                if (
                    cached_meta.get('idf_scope') == scope_label
                    and cached_prefer == requested_prefer
                    and cached_meta.get('reduce_sim_time') == reduce_sim_time
                    and cached_meta.get('keep_available_outputs', False) == keep_available_outputs
                ):
                    return {
                        'meters': cached['df_meters'].copy(),
                        'variables': cached['df_vars'].copy(),
                        'meta': cached_meta,
                    }

        meta: dict = {
            'prefer': prefer,
            'requested_prefer': requested_prefer,
            'reduce_sim_time': reduce_sim_time,
            'idf_scope': scope_label,
            'keep_available_outputs': keep_available_outputs,
        }
        cleanup_generated_rdd_mdd_dir = False
        # What was there before (a folder of the user, or that of another call) is not deleted
        existing_paths = paths_in('available_outputs')

        if prefer == 'rdd_mdd':
            out_dir = 'available_outputs'
            rdd_path = os.path.join(out_dir, 'eplusout.rdd')
            mdd_path = os.path.join(out_dir, 'eplusout.mdd')
            files_exist = os.path.exists(rdd_path) and os.path.exists(mdd_path)

            if files_exist and not refresh:
                df_rdd = get_rdd_file_as_df(out_dir=out_dir)
                df_mdd = get_mdd_file_as_df(out_dir=out_dir)
                meta.update({'source': 'rdd_mdd', 'paths': {'rdd': rdd_path, 'mdd': mdd_path}})
            else:
                scoped_buildings = self._resolve_idf_scope(idf_scope)
                if len(scoped_buildings) == 0:
                    raise RuntimeError(
                        "Cannot generate RDD/MDD outputs because no IDFs are available in the requested idf_scope."
                    )
                if len(self.epws) == 0:
                    raise RuntimeError(
                        "Cannot generate RDD/MDD outputs because 'self.epws' is empty; provide at least one EPW file."
                    )

                if len(scoped_buildings) > 1:
                    warnings.warn(
                        f"prefer='rdd_mdd' simulates only the first of the {len(scoped_buildings)} IDFs, so the "
                        "outputs that only the others have are not in the list. The default prefer='testsimeplus' "
                        "simulates all of them; idf_scope chooses the IDF.", UserWarning, stacklevel=find_stack_level())
                selected_idx, selected_building = scoped_buildings[0]
                building_for_testsim, temp_path = self._prepare_reduced_testsim_building(
                    selected_idx=selected_idx,
                    selected_building=selected_building,
                    reduce_sim_time=reduce_sim_time,
                    temp_prefix='temp_reduced_runtime_rdd_mdd',
                    force_temp_copy=True,
                )
                try:
                    from besos.eplus_funcs import run_building

                    # Without the files of an earlier call, which would be read if this simulation fails
                    for stale_path in (rdd_path, mdd_path):
                        if os.path.isfile(stale_path):
                            os.remove(stale_path)

                    # IDF mode keeps RDD/MDD rows parseable by get_rdd_file_as_df/get_mdd_file_as_df.
                    self._ensure_output_variable_dictionary_for_building(
                        building=building_for_testsim,
                        key_field='IDF',
                    )

                    run_error = None
                    try:
                        # Only the RDD and MDD files of this test simulation are read, which are the same without
                        # the hook of the setpoints of the model (those of the SET). BESOS writes its model with
                        # eppy as idf_writer says, without the schedules of the outputs of the model, whose lines
                        # of the ESO file it does not read (it would warn about a file that is not used here)
                        with _without_setpoint_hooks(), accis.units_from_table(self.idf_writer), \
                                _outputs_without_schedule(building_for_testsim):
                            run_building(
                                building_for_testsim,
                                out_dir=out_dir,
                                epw=self.epws[0],
                                stdout_mode='Verbose',
                            )
                    except Exception as exc:
                        run_error = exc

                    if not (os.path.exists(rdd_path) and os.path.exists(mdd_path)):
                        message = (
                            "Failed to generate 'available_outputs/eplusout.rdd' and "
                            "'available_outputs/eplusout.mdd' with prefer='rdd_mdd'."
                        )
                        if run_error is not None:
                            raise RuntimeError(message) from run_error
                        raise RuntimeError(message)

                    try:
                        df_rdd = get_rdd_file_as_df(out_dir=out_dir)
                        df_mdd = get_mdd_file_as_df(out_dir=out_dir)
                    except Exception as exc:
                        raise RuntimeError(
                            "Failed to parse generated RDD/MDD files with prefer='rdd_mdd'."
                        ) from exc
                    cleanup_generated_rdd_mdd_dir = not keep_available_outputs
                finally:
                    if temp_path is not None:
                        try:
                            from os import remove
                            remove(temp_path)
                        except OSError:
                            # Best-effort clean-up: a copy of the model stays in the temporary folder of the system
                            pass

                meta.update({'source': 'rdd_mdd_testsim', 'paths': {'rdd': rdd_path, 'mdd': mdd_path}})

            df_vars = df_rdd.rename(
                columns={'key_value': 'key_value', 'variable_name': 'variable_name', 'frequency': 'frequency'}
            )[['key_value', 'variable_name', 'frequency']].copy()
            df_meters = df_mdd.rename(columns={'meter_name': 'key_name', 'frequency': 'frequency'})[
                ['key_name', 'frequency']
            ].copy()

        if prefer == 'testsimeplus':
            outputs_from_testsim = self._get_outputs_df_from_testsim(
                reduce_sim_time=reduce_sim_time,
                idf_scope=idf_scope,
                keep_available_outputs=keep_available_outputs,
            )
            df_meters = outputs_from_testsim['meters']
            df_vars = outputs_from_testsim['variables']
            meta.update({'source': 'testsimeplus', 'out_dir': 'available_outputs'})

        # Normalize column dtypes minimally
        for df, cols in ((df_meters, ['key_name', 'frequency']), (df_vars, ['key_value', 'variable_name', 'frequency'])):
            for c in cols:
                if c in df.columns:
                    df[c] = df[c].astype(str)

        self.available_outputs_ = {'df_meters': df_meters.copy(), 'df_vars': df_vars.copy(), 'meta': dict(meta)}
        if cleanup_generated_rdd_mdd_dir:
            remove_paths(created_since(existing_paths, 'available_outputs'))
        return {
            'meters': df_meters,
            'variables': df_vars,
            'meta': meta,
        }

    def select_outputs(
        self,
        meters: Optional[list[str]] = None,
        variables: Optional[Union[list[tuple[str, str]], list[str]]] = None,
        from_df_vars: Optional[pd.DataFrame] = None,
        from_df_meters: Optional[pd.DataFrame] = None,
        match: Literal['exact', 'case_insensitive', 'contains', 'regex'] = 'case_insensitive',
        on_missing: Literal['raise', 'warn', 'ignore'] = 'warn',
        suggest: bool = True,
        reduce_sim_time: bool = True,
        idf_scope: Any = 'all',
        keep_available_outputs: bool = False,
    ) -> dict[str, Any]:
        """Validates and builds output selection DataFrames from a simple wishlist and/or DataFrames.

        This method requires that available outputs are known. If not cached, it will
        run discovery (EnergyPlus test-sim by default).

        Returns DataFrames compatible with ``set_output_variables_to_idf`` and
        ``set_output_meters_to_idf`` (or ``apply_outputs_preflight``).
        
        :param idf_scope: IDFs used for discovery/validation. Defaults to 'all'. Use
            'first' when you know all IDFs expose the same outputs.
        
        Parameters
        ----------
        meters : Any
            Names of the meters to select, matched as match says.
        variables : Any
            Names of the output variables to select, or pairs (key value, variable name), whose key value '*' is any.
        from_df_vars : Any
            Table with a column 'variable_name' and, optionally, 'key_value', whose variables are selected too.
        from_df_meters : Any
            Table with a column 'key_name', whose meters are selected too.
        match : Any
            How the names are matched: 'exact', 'case_insensitive' (default), 'contains' (without regard to case) or
            'regex'.
        on_missing : Any
            What to do with the names that match no output: 'warn' (default), 'raise' (a ValueError) or 'ignore'.
        suggest : Any
            If True (default), the report has the most similar names for each one that was not found.
        reduce_sim_time : Any
            If True (default), the test simulation that finds the available outputs uses a copy of the model with a
            reduced run time.
        keep_available_outputs : Any
            Boolean or mode flag controlling behaviour.
        
        Usage
        -----
        Use `SimulationBase.select_outputs` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.select_outputs(meters=..., variables=..., from_df_vars=..., ...)
        """
        meters = [] if meters is None else [meters] if isinstance(meters, str) else list(meters)
        variables = [] if variables is None else [variables] if isinstance(variables, str) else list(variables)

        available_outputs = self.discover_available_outputs(
            reduce_sim_time=reduce_sim_time,
            prefer='testsimeplus',
            refresh=False,
            idf_scope=idf_scope,
            keep_available_outputs=keep_available_outputs,
        )
        df_meters_av = available_outputs['meters']
        df_vars_av = available_outputs['variables']
        meta = available_outputs['meta']

        report: dict = {
            'meta': meta,
            'missing': {'meters': [], 'variables': []},
            'suggestions': {'meters': {}, 'variables': {}},
            'selected_counts': {'meters': 0, 'variables': 0},
        }

        def _norm(s: Any) -> str:
            return ('' if s is None else str(s)).strip()

        def _norm_ci(s: Any) -> str:
            return _norm(s).upper()

        def _match_series(needle: str, series: pd.Series) -> pd.Series:
            # Receives the original-case series; each mode handles its own casing.
            n = _norm(needle)
            s = series.astype(str)
            if match == 'exact':
                return s == n
            if match == 'case_insensitive':
                return s.str.upper() == _norm_ci(n)
            if match == 'contains':
                return s.str.upper().str.contains(_norm_ci(n), regex=False, na=False)
            if match == 'regex':
                try:
                    return s.str.contains(n, regex=True, na=False)
                except re.error:
                    # Treat invalid regex as no match.
                    return s.isin([])
            raise ValueError(f"Unknown match mode: {match}")

        # ---------------------------
        # Select meters
        # ---------------------------
        meters_requested: list[str] = []
        meters_requested += [_norm(m) for m in meters if _norm(m)]
        if from_df_meters is not None and not from_df_meters.empty:
            if 'key_name' not in from_df_meters.columns:
                raise ValueError("from_df_meters must contain a 'key_name' column.")
            meters_requested += [_norm(v) for v in from_df_meters['key_name'].tolist() if _norm(v)]

        # Dedupe case-insensitively while preserving the original casing of each request.
        seen_meter_requests: set[str] = set()
        meters_requested_unique: list[str] = []
        for requested_meter in meters_requested:
            requested_meter_ci = _norm_ci(requested_meter)
            if requested_meter_ci and requested_meter_ci not in seen_meter_requests:
                seen_meter_requests.add(requested_meter_ci)
                meters_requested_unique.append(requested_meter)

        df_meters_sel = pd.DataFrame(columns=['key_name', 'frequency'])
        if len(meters_requested_unique) > 0 and not df_meters_av.empty:
            av_key = df_meters_av['key_name'].astype(str)
            selected_rows = []
            missing_m = []
            for req in meters_requested_unique:
                mask = _match_series(req, av_key)
                if mask.any():
                    selected_rows.append(df_meters_av.loc[mask].copy())
                else:
                    missing_m.append(req)
                    if suggest:
                        choices_by_upper = {c.upper(): c for c in sorted(set(av_key.tolist()))}
                        close_upper = difflib.get_close_matches(_norm_ci(req), list(choices_by_upper.keys()), n=5, cutoff=0.6)
                        report['suggestions']['meters'][req] = [choices_by_upper[c] for c in close_upper]

            if selected_rows:
                df_meters_sel = pd.concat(selected_rows, ignore_index=True)
                # The same meter of several IDFs is kept for each one (before, only for the first IDF)
                df_meters_sel = df_meters_sel.drop_duplicates(
                    subset=['key_name', 'frequency'] + (['idf'] if 'idf' in df_meters_sel.columns else [])
                ).reset_index(drop=True)

            report['missing']['meters'] = missing_m
            if missing_m:
                msg = f"Missing meters: {missing_m}"
                if on_missing == 'raise':
                    raise ValueError(msg)
                if on_missing == 'warn':
                    warnings.warn(msg, stacklevel=find_stack_level())

        # ---------------------------
        # Select variables
        # ---------------------------
        # Each variable can be:
        # - tuple[key_value, variable_name] (exact-ish)
        # - str meaning variable_name wishlist/patterns
        vars_requested_pairs: list[tuple[str, str]] = []
        vars_requested_names: list[str] = []

        for v in variables:
            if isinstance(v, (tuple, list)) and len(v) == 2:
                if _norm(v[1]):
                    vars_requested_pairs.append((_norm(v[0]), _norm(v[1])))
            elif isinstance(v, str):
                if _norm(v):
                    vars_requested_names.append(_norm(v))
            else:
                raise ValueError(f'Each of the variables must be a name or a pair (key value, variable name), not '
                                 f'{v!r}.')

        if from_df_vars is not None and not from_df_vars.empty:
            if 'variable_name' not in from_df_vars.columns:
                raise ValueError("from_df_vars must contain a 'variable_name' column.")
            if 'key_value' in from_df_vars.columns:
                vars_requested_pairs += [
                    (_norm(kv), _norm(vn))
                    for (kv, vn) in zip(from_df_vars['key_value'].tolist(), from_df_vars['variable_name'].tolist())
                    if _norm(vn)
                ]
            else:
                vars_requested_names += [_norm(vn) for vn in from_df_vars['variable_name'].tolist() if _norm(vn)]

        df_vars_sel = pd.DataFrame(columns=['key_value', 'variable_name', 'frequency', 'schedule_name'])

        if not df_vars_av.empty and (vars_requested_pairs or vars_requested_names):
            av_kv = df_vars_av['key_value'].astype(str)
            av_vn = df_vars_av['variable_name'].astype(str)
            selected_rows_v = []
            missing_v = []

            vn_choices_by_upper = {v.upper(): v for v in sorted(set(av_vn.tolist()))}

            def _suggest_variable_names(vn_req: str) -> list[str]:
                close_upper = difflib.get_close_matches(
                    _norm_ci(vn_req),
                    list(vn_choices_by_upper.keys()),
                    n=5,
                    cutoff=0.6,
                )
                return [vn_choices_by_upper[v] for v in close_upper]

            # Pair selection
            for (kv_req, vn_req) in vars_requested_pairs:
                vn_mask = _match_series(vn_req, av_vn)
                # The key '*' (or none) of an Output:Variable object is that of all of them
                mask = vn_mask if kv_req in ('', '*') else _match_series(kv_req, av_kv) & vn_mask
                if mask.any():
                    selected_rows_v.append(df_vars_av.loc[mask].copy())
                else:
                    missing_v.append((kv_req, vn_req))
                    if suggest:
                        report['suggestions']['variables'][f'{kv_req}|{vn_req}'] = _suggest_variable_names(vn_req)

            # Name-only selection (match variable_name)
            for vn_req in vars_requested_names:
                mask = _match_series(vn_req, av_vn)
                if mask.any():
                    selected_rows_v.append(df_vars_av.loc[mask].copy())
                else:
                    missing_v.append(('ANY', vn_req))
                    if suggest:
                        report['suggestions']['variables'][f'ANY|{vn_req}'] = _suggest_variable_names(vn_req)

            if selected_rows_v:
                df_vars_sel = pd.concat(selected_rows_v, ignore_index=True)
                df_vars_sel = df_vars_sel.drop_duplicates(
                    subset=['key_value', 'variable_name', 'frequency'] + (['idf'] if 'idf' in df_vars_sel.columns else [])
                ).reset_index(drop=True)

            report['missing']['variables'] = missing_v
            if missing_v:
                msg = f"Missing variables: {missing_v}"
                if on_missing == 'raise':
                    raise ValueError(msg)
                if on_missing == 'warn':
                    warnings.warn(msg, stacklevel=find_stack_level())

        # Ensure compatibility with set_output_variables_to_idf (non-ACCIM expects schedule_name)
        if 'schedule_name' not in df_vars_sel.columns:
            df_vars_sel['schedule_name'] = ''
        else:
            df_vars_sel['schedule_name'] = df_vars_sel['schedule_name'].fillna('').astype(str)

        report['selected_counts']['meters'] = len(df_meters_sel)
        report['selected_counts']['variables'] = len(df_vars_sel)
        return {
            'meters': df_meters_sel,
            'variables': df_vars_sel,
            'report': report,
        }

    def clear_outputs(
        self,
        mode: Literal['meters_vars', 'all'] = 'all',
        dry_run: bool = False,
        idf_scope: Any = 'all',
    ) -> dict:
        """Removes existing output-related objects from the IDF(s) prior to simulation.
        
        :param mode: 'meters_vars' removes only Output:Variable and Output:Meter; 'all' removes
            all object types starting with Output:* and OutputControl:* (and a few common diagnostics).
        :param dry_run: when True, do not modify the IDFs; only return what would be removed.
        :param idf_scope: IDFs to clean. Defaults to 'all'. Use 'first', an index,
            an IDF name, or a list of selectors to clean fewer IDFs.
        :return: report dict with counts by building and object type.
        
        Usage
        -----
        Use `SimulationBase.clear_outputs` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.clear_outputs(mode=..., dry_run=..., idf_scope=...)
        """
        if mode not in {'meters_vars', 'all'}:
            raise ValueError("mode must be 'meters_vars' or 'all'.")

        report: dict = {'mode': mode, 'dry_run': dry_run, 'idf_scope': self._idf_scope_label(idf_scope), 'buildings': {}}

        if mode == 'meters_vars':
            # Single removal engine: an empty selection in keep_only_outputs_in_idfs
            # removes every Output:Variable and Output:Meter object.
            keep_report = self.keep_only_outputs_in_idfs(
                output_variables=[],
                output_meters=[],
                idf_scope=idf_scope,
                dry_run=dry_run,
            )
            for idf_id, building_report in keep_report['buildings'].items():
                removed_counts = {
                    'Output:Variable': building_report.get('variables', {}).get('removed', 0),
                    'Output:Meter': building_report.get('meters', {}).get('removed', 0),
                }
                report['buildings'][idf_id] = {
                    'removed': removed_counts,
                    'keys': [k for (k, count) in removed_counts.items() if count > 0],
                }
            return report

        def _should_remove(obj_key: str) -> bool:
            k = str(obj_key).strip().upper()
            # OUTPUTCONTROL:FILES must never be removed (user requirement).
            if k == 'OUTPUTCONTROL:FILES':
                return False
            # mode == 'all'
            return k.startswith('OUTPUT:') or k.startswith('OUTPUTCONTROL:')

        for (idx, b) in self._resolve_idf_scope(idf_scope):
            idf_id = self._get_idf_identifier(b, idx)
            removed_counts: dict[str, int] = {}

            # eppy uses b.idfobjects dict keyed by object type (case-sensitive access supported)
            available_keys = list(getattr(b, 'idfobjects', {}).keys())
            keys_to_remove = [k for k in available_keys if _should_remove(k)]

            for k in keys_to_remove:
                objs = list(b.idfobjects.get(k, []))
                removed_counts[str(k)] = len(objs)
                if not dry_run and len(objs) > 0:
                    not_removed = 0
                    for obj in objs:
                        try:
                            b.removeidfobject(obj)
                        except (KeyError, ValueError):
                            # eppy does not find the object in the model; the others are still removed
                            not_removed += 1
                    if not_removed > 0:
                        removed_counts[str(k)] -= not_removed
                        warnings.warn(
                            f"{not_removed} of the {len(objs)} objects {k} of the IDF '{idf_id}' could not be removed, "
                            'so the simulations will still write those outputs.',
                            UserWarning,
                            stacklevel=find_stack_level(),
                        )

            report['buildings'][idf_id] = {'removed': removed_counts, 'keys': keys_to_remove}

        return report

    def apply_outputs_preflight(
        self,
        df_vars_sel: Optional[pd.DataFrame] = None,
        df_meters_sel: Optional[pd.DataFrame] = None,
        clean_mode: Literal['none', 'meters_vars', 'all'] = 'none',
        validate_before_apply: bool = True,
        validate_after_apply: bool = True,
        on_missing: Literal['raise', 'warn', 'ignore'] = 'warn',
        reduce_sim_time: bool = True,
        idf_scope: Any = 'all',
        validation_idf_scope: Any = None,
    ) -> dict:
        """Orchestrates a complete outputs preflight:

        - (optional) discover/validate available outputs
        - (optional) clear existing output objects in the IDF(s)
        - apply selected Output:Variable and Output:Meter
        - (optional) verify IDF state matches selection
        
        ``idf_scope`` controls which IDFs are cleaned/applied/verified. ``validation_idf_scope``
        controls which IDFs are used for EnergyPlus test-sim validation; set it to 'first'
        when all IDFs are known to expose the same outputs.
        
        Parameters
        ----------
        df_vars_sel : Any
            Input dataframe used by this routine.
        df_meters_sel : Any
            Input dataframe used by this routine.
        clean_mode : Any
            What to remove from the IDFs first: 'none' (default), 'meters_vars' (Output:Variable and Output:Meter) or
            'all' (every Output and OutputControl object except OutputControl:Files).
        validate_before_apply : Any
            If True (default), the outputs are checked against those available in the model.
        validate_after_apply : Any
            If True (default), the report says which of the outputs are missing from the IDFs, and which are not of
            the selection.
        on_missing : Any
            What to do with the outputs that the model does not have: 'warn' (default), 'raise' (a ValueError) or
            'ignore'.
        reduce_sim_time : Any
            If True (default), the test simulation that finds the available outputs uses a copy of the model with a
            reduced run time.
        
        Usage
        -----
        Use `SimulationBase.apply_outputs_preflight` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.apply_outputs_preflight(df_vars_sel=..., df_meters_sel=..., clean_mode=..., ...)
        """
        if clean_mode not in {'none', 'meters_vars', 'all'}:
            raise ValueError(f"clean_mode must be 'none', 'meters_vars' or 'all', not {clean_mode!r}.")
        validation_scope = idf_scope if validation_idf_scope is None else validation_idf_scope
        report: dict = {
            'clean_mode': clean_mode,
            'validate_before_apply': validate_before_apply,
            'validate_after_apply': validate_after_apply,
            'idf_scope': self._idf_scope_label(idf_scope),
            'validation_idf_scope': self._idf_scope_label(validation_scope),
            'cleared': None,
            'applied': {'variables': 0, 'meters': 0},
            'verification': {},
        }

        if validate_before_apply:
            self.discover_available_outputs(
                reduce_sim_time=reduce_sim_time,
                prefer='testsimeplus',
                refresh=False,
                idf_scope=validation_scope,
            )

        if clean_mode in {'meters_vars', 'all'}:
            report['cleared'] = self.clear_outputs(
                mode='all' if clean_mode == 'all' else 'meters_vars',
                dry_run=False,
                idf_scope=idf_scope,
            )

        report['setter_reports'] = {'variables': None, 'meters': None}

        # Apply variables
        if df_vars_sel is not None:
            df_vars_apply = df_vars_sel.copy()
            # Minimal normalization for downstream method
            if 'frequency' in df_vars_apply.columns:
                df_vars_apply['frequency'] = df_vars_apply['frequency'].astype(str)
            if 'schedule_name' not in df_vars_apply.columns:
                df_vars_apply['schedule_name'] = ''
            vars_setter_report = self.set_output_variables_to_idf(
                df_output_variable=df_vars_apply,
                validate=validate_before_apply,
                on_missing=on_missing,
                auto_filter=True,
                reduce_sim_time=reduce_sim_time,
                idf_scope=idf_scope,
                validation_idf_scope=validation_scope,
            )
            report['setter_reports']['variables'] = vars_setter_report
            # Rows effectively present in the IDF: newly added plus already existing.
            report['applied']['variables'] = (
                vars_setter_report.get('added', 0) + vars_setter_report.get('skipped_existing', 0)
            )

        # Apply meters (the selection DataFrame keeps its own frequencies)
        if df_meters_sel is not None:
            if 'key_name' not in df_meters_sel.columns:
                raise ValueError("df_meters_sel must contain a 'key_name' column.")
            meters_setter_report = self.set_output_meters_to_idf(
                df_output_meter=df_meters_sel,
                validate=validate_before_apply,
                on_missing=on_missing,
                auto_filter=True,
                reduce_sim_time=reduce_sim_time,
                idf_scope=idf_scope,
                validation_idf_scope=validation_scope,
            )
            report['setter_reports']['meters'] = meters_setter_report
            report['applied']['meters'] = (
                meters_setter_report.get('added', 0) + meters_setter_report.get('skipped_existing', 0)
            )

        if validate_after_apply:
            # Verify meters & variables present in IDF match selection (best-effort).
            df_vars_idf = self.get_output_variables_df_from_idf(idf_scope=idf_scope)
            df_meters_idf = self.get_output_meters_df_from_idf(idf_scope=idf_scope)

            def _keyify_vars(df: pd.DataFrame) -> set[tuple[str, str, str]]:
                cols = df.columns
                if not {'key_value', 'variable_name'}.issubset(set(cols)):
                    return set()
                freq_col = 'frequency' if 'frequency' in cols else ('reporting_frequency' if 'reporting_frequency' in cols else None)
                if freq_col is None:
                    return set()
                return {
                    (str(r['key_value']).strip().upper(), str(r['variable_name']).strip().upper(), str(r[freq_col]).strip().upper())
                    for (_, r) in df[['key_value', 'variable_name', freq_col]].dropna().iterrows()
                }

            def _keyify_meters(df: pd.DataFrame) -> set[tuple[str, str]]:
                cols = df.columns
                if not {'key_name', 'frequency'}.issubset(set(cols)):
                    return set()
                return {
                    (str(r['key_name']).strip().upper(), str(r['frequency']).strip().upper())
                    for (_, r) in df[['key_name', 'frequency']].dropna().iterrows()
                }

            vars_expected = _keyify_vars(df_vars_sel) if df_vars_sel is not None else set()
            meters_expected = _keyify_meters(df_meters_sel) if df_meters_sel is not None else set()

            # Items intentionally filtered out by auto_filter must not be reported
            # as missing during verification.
            vars_setter_report = report['setter_reports'].get('variables')
            if isinstance(vars_setter_report, dict):
                vars_filtered = {
                    (str(kv).strip().upper(), str(vn).strip().upper())
                    for (kv, vn) in vars_setter_report.get('filtered_missing', [])
                }
                if vars_filtered:
                    vars_expected = {
                        key for key in vars_expected if (key[0], key[1]) not in vars_filtered
                    }
            meters_setter_report = report['setter_reports'].get('meters')
            if isinstance(meters_setter_report, dict):
                meters_filtered = {
                    str(m).strip().upper()
                    for m in meters_setter_report.get('filtered_missing', [])
                }
                if meters_filtered:
                    meters_expected = {key for key in meters_expected if key[0] not in meters_filtered}

            vars_actual = _keyify_vars(df_vars_idf)
            meters_actual = _keyify_meters(df_meters_idf)

            def _by_idf(df: pd.DataFrame, expected_in_all: set, keyify_func, selection: Optional[pd.DataFrame]) -> dict:
                if 'idf' not in df.columns:
                    return {}
                out = {}
                for idf_id, subset in df.groupby('idf', sort=False):
                    actual = keyify_func(subset)
                    expected = expected_in_all
                    if selection is not None and 'idf' in selection.columns:
                        # Each IDF gets its rows of the selection, and those without IDF
                        rows = selection['idf'].astype(object).where(selection['idf'].notna(), '').astype(str)
                        expected = expected_in_all & keyify_func(selection[rows.isin(['', str(idf_id)])])
                    out[str(idf_id)] = {
                        'actual': len(actual),
                        'missing_in_idf': sorted(list(expected - actual))[:50],
                        'extra_in_idf': sorted(list(actual - expected))[:50],
                    }
                return out

            report['verification'] = {
                'vars': {
                    'expected': len(vars_expected),
                    'actual': len(vars_actual),
                    'missing_in_idf': sorted(list(vars_expected - vars_actual))[:50],
                    'extra_in_idf': sorted(list(vars_actual - vars_expected))[:50],
                    'by_idf': _by_idf(df_vars_idf, vars_expected, _keyify_vars, df_vars_sel),
                },
                'meters': {
                    'expected': len(meters_expected),
                    'actual': len(meters_actual),
                    'missing_in_idf': sorted(list(meters_expected - meters_actual))[:50],
                    'extra_in_idf': sorted(list(meters_actual - meters_expected))[:50],
                    'by_idf': _by_idf(df_meters_idf, meters_expected, _keyify_meters, df_meters_sel),
                },
            }

        return report

    def set_output_readers(self, df_output_variable: pd.DataFrame=None, df_output_meter: pd.DataFrame=None,
                           readers: list = None):
        """Registers the besos output readers (VariableReader/MeterReader) used to collect
        results during parametric or optimisation runs. This method does NOT modify the
        IDFs; use ``set_output_variables_to_idf``/``set_output_meters_to_idf`` for that.

        The input DataFrames can include columns for the output name
        and the aggregation function (see the 'func' argument of MeterReader and VariableReader classes in besos),
        respectively named 'name' and 'func'. If no 'name' and/or 'func' columns are provided,
        the names will be the variable and meter names, and the hourly values will be summed.
        The same variable of several zones (or of other objects) without a name has the name of each one after its
        own: ``Zone Operative Temperature_BLOCK1:ZONE1``. Until 2026-12-29 the second one was
        ``Zone Operative Temperature_1``, the name that besos gives to it: give the former names in the column
        'name' to go on with results or checkpoints that have them.
        The 'func' value can be either a callable or an import path string with format
        'module.submodule:callable_name'.

        The simulations of all the IDFs of a study read all the outputs. So the rows with the same output, name,
        frequency and function, such as those of each IDF in the tables of ``select_outputs``, are read once, with a
        message (until 2026-12-31, as many times, and the results had the columns ``Heating:Electricity`` and
        ``Heating:Electricity_1`` with the same values). An output whose rows only name some of the IDFs (their column
        'idf') is read in the simulations of the others too, and it is empty (NaN) in those that do not have it, such as
        the gas of a model without it (until 2026-12-31, they failed). An objective or a constraint of an optimisation
        cannot be empty: the evaluations of an IDF without it fail.

        The frequencies (``'timestep'``, ``'hourly'``, ``'daily'``, ``'monthly'``, ``'runperiod'`` or ``'annual'``) can
        have any capitals, as in ``output_frequencies`` and in the models. Until 2026-12-31, only the words of the ESO
        files were found (``'TimeStep'``, ``'Hourly'``, ``'RunPeriod'``...), and with any other all the simulations
        failed. So can the names of the outputs and their keys, which EnergyPlus takes so (``'electricity:hvac'``, since
        2027-01-01; before, all the simulations failed too); the columns of the results have the names as they are
        given. The reader of a variable is that of one zone or object: its key cannot be ``'*'``, which asks a model for
        those of all of them.

        :param df_output_variable: a pandas DataFrame containing the Output:Variable objects, similar to that one
            returned in key ``variables`` from method discover_available_outputs()
        :param df_output_meter: a pandas DataFrame containing the Output:Meter objects, similar to that one
            returned in key ``meters`` from method discover_available_outputs()
        :param readers: other readers of besos, as objects (since 2026-12-12), which follow those of the data frames
            in the outputs of the problem, in their order: the objectives of an optimisation that read several
            outputs in each evaluation, such as ``SetComfort`` and ``WorstPeriodDeviation`` of
            :mod:`accim.parametric_and_optimisation.objectives`, which the simulations of
            ``run_parametric_simulation`` cannot read (a ``ValueError``).
        :raises TypeError: If ``readers`` is not a list of readers of besos.
        :raises ValueError: If besos cannot read the frequency of an output (``'Detailed'``, for example), or its key is
            ``'*'`` (since 2026-12-31; before, all the simulations failed).

        Usage
        -----
        Use `SimulationBase.set_output_readers` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.set_output_readers(df_output_variable=..., df_output_meter=...)
        """
        if readers is None:
            readers = []
        elif not isinstance(readers, (list, tuple)) or not all(isinstance(reader, Objective) for reader in readers):
            raise TypeError('readers must be a list of readers of besos (MeterReader, VariableReader, or the readers '
                            'of accim.parametric_and_optimisation.objectives), given as objects.')
        models = [self._get_idf_identifier(building, number)
                  for (number, building) in enumerate(getattr(self, 'buildings', None) or [])]
        (from_tables, repeated, of_some_idfs) = ([], [], [])
        for (table, reader_class, output, key) in ((df_output_meter, MeterReader, 'key_name', None),
                                                   (df_output_variable, VariableReader, 'variable_name', 'key_value')):
            if table is None:
                continue
            # A copy, so that the table of the caller is never changed, with an index of its own: that of two tables put
            # together can have repeated labels, and the rows are read by them.
            table = table.reset_index(drop=True)
            table['frequency'] = pd.Series([_frequency_of_eso(frequency, name) for (frequency, name)
                                            in zip(table['frequency'], table[output])], index=table.index, dtype=object)
            table['output_name'] = _names_of_readers(table, output, key)
            for rows in _rows_of_each_reader(table, output, key):
                row = table.loc[rows[0]]
                arguments = {field: row[field] for field in (output, key) if field is not None}
                func = _resolve_output_func(row.get('func'))
                if func is not None:
                    arguments['func'] = func
                reader = reader_class(frequency=row['frequency'], name=row['output_name'], **arguments)
                from_tables.append(reader)
                if len(rows) > 1:
                    repeated.append(f'{reader.name}')
                idfs = _idfs_of_rows(table.loc[rows], models)
                if idfs is not None:
                    # Those that do not have it give NaN (_reader_for_idf)
                    reader._accim_idfs = idfs
                    of_some_idfs.append(f'{reader.name} ({_first_ones(idfs, 3)})')
        self.sim_outputs = _readers_of_eso([*from_tables, *readers])
        if repeated:
            print(f'[set_output_readers] The outputs with several rows in the tables, such as one for each IDF, are '
                  f'read once and have one column in the results: {_first_ones(repeated)}. Since accim 1.2.0 there are '
                  f"no columns with the same values and a number in the name, such as '{repeated[0]}_1'.")
        if of_some_idfs:
            print(f'[set_output_readers] The tables only have rows of some of the IDFs for '
                  f'{_first_ones(of_some_idfs)}. If the model of another IDF does not have the output, its simulations '
                  f'give an empty value (NaN), or fail if it is an objective of an optimisation.')

    def set_outputs_for_simulation(self, df_output_variable: pd.DataFrame=None, df_output_meter: pd.DataFrame=None):
        """Deprecated alias. Use set_output_readers instead.

        Parameters
        ----------
        df_output_variable : Any
            Forwarded to `SimulationBase.set_output_readers`.
        df_output_meter : Any
            Forwarded to `SimulationBase.set_output_readers`.

        Usage
        -----
        Use `SimulationBase.set_output_readers` within ACCIM parametric and optimisation workflows.

        Examples
        --------
        result = self.set_output_readers(df_output_variable=..., df_output_meter=...)
        """
        warnings.warn(
            "set_outputs_for_simulation is deprecated and will be removed in a future version. "
            "Use set_output_readers instead (same arguments).",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.set_output_readers(
            df_output_variable=df_output_variable,
            df_output_meter=df_output_meter,
        )
