"""The samples of the parameters of a parametric study.

The mixin with the ``sampling_*`` methods and the filter of the pairs of slope and intercept (``set_mn_filter``), a
base of :class:`accim.parametric_and_optimisation.main.SimulationBase`. How each plan is written in the results is in
:mod:`accim.parametric_and_optimisation.sampling_plans`.
"""

from typing import List, Union, Optional, Any
import warnings
import itertools
import numpy as np
import pandas as pd
from besos import sampling
from besos.parameters import RangeParameter, CategoryParameter
from accim._stack_level import find_stack_level
import accim.parametric_and_optimisation.funcs_for_besos.param_accis as bf_accim
from accim.parametric_and_optimisation.mn_filter import MNFilter, MNFilterMapping
import accim.parametric_and_optimisation.params_dicts as params_dicts
import accim.parametric_and_optimisation.sampling_plans as sampling_plans
from accim.parametric_and_optimisation.utils import names_of_the_values


def _full_factorial_plan(problem: Any, level: int) -> pd.DataFrame:
    """All the combinations of the levels of the parameters of a problem; the first parameter varies fastest.

    The levels of a range are evenly spaced from its minimum to its maximum, both included (the full factorial
    sampler of BESOS leaves the maximum out); those of a categorical parameter are its options, once each.

    Parameters
    ----------
    problem : besos.problem.Problem
        Problem whose inputs are ranges or categorical parameters.
    level : int
        Number of levels of each range, 2 or more.

    Returns
    -------
    pd.DataFrame
        One column per input of the problem and one row per combination.

    Usage
    -----
    Called by ``SimulationBase.sampling_full_factorial``.

    Examples
    --------
    plan = _full_factorial_plan(problem, level=3)
    """
    if isinstance(level, bool) or not isinstance(level, (int, np.integer)) or level < 2:
        raise ValueError(f'level must be an integer of 2 or more (the minimum and the maximum of each range are '
                         f'levels), not {level!r}.')
    levels = []
    for descriptor in problem.value_descriptors:
        if isinstance(descriptor, CategoryParameter):
            levels.append(list(descriptor.options))
        else:
            levels.append(np.linspace(descriptor.min, descriptor.max, int(level)).tolist())
    rows = [combination[::-1] for combination in itertools.product(*reversed(levels))]
    return pd.DataFrame(rows, columns=problem.names('inputs'))


class SamplingMixin:
    """The sampling methods and the filter of their samples (a base of ``SimulationBase``)."""

    def set_mn_filter(
            self,
            data: pd.DataFrame = None,
            offset: Union[str, float, tuple] = 'farthest',
            add_models=None,
            drop_models=None,
            enabled: bool = True,
            verbose: bool = True,
    ):
        """Restricts the custom adaptive model (custom_slope, custom_intercept) to the band of published models.

        Independent ranges for the slope m and the intercept n of the comfort temperature
        (``T_comf = m * T_out + n``) include many combinations that do not correspond to any
        published adaptive model. This filter regresses the slope m of a set of published linear
        adaptive models on their intercept n (``m = slope * n + intercept``) and bounds the band of
        plausible (m, n) pairs with two lines parallel to the regression line. By default, the
        models are those collected by Yao et al. (2022) (see
        ``accim.parametric_and_optimisation.mn_filter.review_models``), and the lines pass through
        the models farthest above and below the regression line. Models can be left out
        (``drop_models``) or added (``add_models``) without changing the list of the review.

        Once set:

        - Parametric simulation: ``sampling_lhs`` draws custom_slope and custom_intercept inside the band,
          uniformly over its area, so every sample is kept (with ``mn_filter_mode='exclude'``, it
          draws them within their ranges and drops the pairs outside). ``sampling_full_set``,
          ``sampling_full_factorial`` and ``sampling_custom`` drop the combinations outside the
          band from ``parameters_values_df`` (they are kept in ``mn_filter_excluded_df``), and
          ``run_parametric_simulation`` never simulates them. Sobol and Morris samples are not
          filtered, because the sensitivity analysis needs the complete sample:
          ``run_parametric_simulation`` simulates their plans whole (since accim 1.2.0, in which
          the plan says its sampling; before, their rows outside the band were dropped there).
          A plan that does not say its sampling (one read from a CSV file, for instance) is
          filtered as any other, also when its rows are those of a plan of Sobol or of Morris.
        - Optimisation: ``run_optimisation`` maps the custom_intercept proposed by the algorithm linearly
          from its range onto the interval of n inside the band for the proposed custom_slope, so
          every evaluated combination lies inside the band. The results show the simulated n.

        :param data: a pandas DataFrame with the columns m and n of the models that define the band;
            by default, the linear models collected by Yao et al. (2022).
        :param offset: 'farthest' (default), to draw the bounds through the models farthest above and
            below the regression line; a number, for a symmetric distance in m (e.g. 0.17); or a tuple
            (lower, upper) with the distances below and above the line.
        :param add_models: models added to ``data``: a DataFrame with the columns m and n (author,
            year and mode are optional), a dict, or a list of dicts or of tuples, either (m, n) or
            (author, year, mode, m, n). They get the ids that follow the last id of ``data`` (56,
            57... for the review).
        :param drop_models: models of ``data`` left out of the band: row ids (the index of
            ``review_models()``, 0 to 55) and/or author labels (e.g. 'Li et al. [61]', which leaves
            out every model with that label). Models are dropped first and added afterwards.
        :param enabled: if False, removes a previously set filter.
        :param verbose: if True, prints the band and the models removed and added.
        :return: the MNFilter instance (None if disabled). ``self.mn_filter.models_table()`` lists
            the models with their residual from the regression line.

        Usage
        -----
        Call after ``set_parameters`` (with custom_slope and custom_intercept among the parameters) and
        before sampling or running the optimisation. ``plot_mn_filter`` plots the band.

        Examples
        --------
        ::

            self.set_mn_filter()
            self.set_mn_filter(offset=0.17)
            self.set_mn_filter(drop_models=[17, 'Kumar et al. [84]'],
                               add_models=[{'author': 'New model', 'year': 2024, 'mode': 'MM', 'm': 0.33, 'n': 18.8}])
        """
        if not enabled:
            self.mn_filter = None
            self.mn_filter_excluded_df = None
            return None
        parameters_list = getattr(self, 'parameters_list', None) or []
        if len(parameters_list) > 0:
            names = names_of_the_values(parameters_list)
            missing = [p for p in ('custom_slope', 'custom_intercept') if p not in names]
            if missing:
                raise ValueError(
                    f'set_mn_filter: custom_slope and custom_intercept must be among the parameters (missing: {missing}). '
                    'Call set_parameters with both, using parameters_type="accim custom model".'
                )
        self.mn_filter = MNFilter.from_data(data=data, offset=offset, add_models=add_models, drop_models=drop_models)
        self.mn_filter_excluded_df = None
        if verbose:
            print(self.mn_filter.describe())
        if isinstance(getattr(self, 'parameters_values_df', None), pd.DataFrame) and not self.parameters_values_df.empty:
            self._apply_mn_filter_to_samples('set_mn_filter')
        return self.mn_filter

    def _filter_plan_by_mn_filter(self, df: pd.DataFrame, context: str, store_excluded: bool = False) -> pd.DataFrame:
        """Drops the rows of a simulation plan whose (custom_slope, custom_intercept) lie outside the m-n band.

        Parameters
        ----------
        df : pd.DataFrame
            Simulation plan.
        context : str
            Label used in messages.
        store_excluded : bool
            If True, the excluded rows are stored in ``mn_filter_excluded_df``.

        Returns
        -------
        pd.DataFrame
            The rows inside the band (df unchanged if no filter is set).

        Usage
        -----
        Internal helper used by the sampling methods and ``run_parametric_simulation``.

        Examples
        --------
        df = self._filter_plan_by_mn_filter(df, context='sampling_lhs')
        """
        mn_filter = getattr(self, 'mn_filter', None)
        if mn_filter is None or not isinstance(df, pd.DataFrame) or df.empty:
            return df
        df = self._drop_sampling_of_other_rows(df, context=context)
        if sampling_plans.is_sensitivity_plan(df):
            # A plan of sampling_sobol or of sampling_morris (it says so since accim 1.2.0) is simulated whole, as
            # those methods warn: the sensitivity analysis needs every row of it
            warnings.warn(
                f'{context}: the m-n filter is not applied to the plan of '
                f'sampling_{sampling_plans.sampling_of(df)["method"]}, because the sensitivity analysis needs the '
                'complete sample.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
            if store_excluded:
                # None of its rows is excluded: those of the plan before are not of this one
                self.mn_filter_excluded_df = None
            return df
        if 'custom_slope' not in df.columns or 'custom_intercept' not in df.columns:
            warnings.warn(
                f'{context}: the m-n filter is set, but the plan has no custom_slope and custom_intercept columns; '
                'it is not applied.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
            return df
        inside = np.asarray(
            mn_filter.contains(df['custom_slope'].astype(float).to_numpy(), df['custom_intercept'].astype(float).to_numpy()),
            dtype=bool,
        )
        kept = df.loc[inside].reset_index(drop=True)
        excluded = df.loc[~inside].reset_index(drop=True)
        if store_excluded:
            self.mn_filter_excluded_df = excluded
        if len(excluded) > 0 or store_excluded:
            pairs_total = len(df[['custom_slope', 'custom_intercept']].drop_duplicates())
            pairs_excluded = len(excluded[['custom_slope', 'custom_intercept']].drop_duplicates()) if len(excluded) > 0 else 0
            print(
                f'[m-n filter] {context}: {pairs_excluded} of {pairs_total} (custom_slope, custom_intercept) combinations '
                f'are outside the band and are not simulated; {len(kept)} rows remain.'
            )
        if kept.empty:
            raise ValueError(f'{context}: all (custom_slope, custom_intercept) combinations are outside the m-n band.')
        return kept

    def _domain_of_plan(self, mn_filter_mode: Optional[str] = None) -> dict:
        """The ranges of the parameters of the problem and the m-n filter of the session: what a random sampling draws a
        plan in. A resumed run takes the plan of its checkpoint for one that the same sampling draws again, if this is
        the same (``_plan_of_resume``).

        Parameters
        ----------
        mn_filter_mode : str, optional
            That of ``sampling_lhs``.

        Returns
        -------
        dict
            ``ranges`` ({name: (minimum, maximum)}) and ``mn_filter`` (None without it).

        Usage
        -----
        Internal helper of the random samplings and of the resumed runs.

        Examples
        --------
        domain = self._domain_of_plan()
        """
        from accim.parametric_and_optimisation.checkpoints import _value_signature

        ranges = {}
        for descriptor in getattr(getattr(self, 'problem', None), 'value_descriptors', None) or []:
            if hasattr(descriptor, 'min') and hasattr(descriptor, 'max'):
                ranges[str(descriptor.name)] = (float(descriptor.min), float(descriptor.max))
        mn_filter = getattr(self, 'mn_filter', None)
        return {'ranges': ranges,
                'mn_filter': None if mn_filter is None else [mn_filter_mode, _value_signature(mn_filter)]}

    def _drop_sampling_of_other_rows(self, df: pd.DataFrame, context: str) -> pd.DataFrame:
        """Takes from a plan the sampling that it says, when its rows are not those of the plan of that sampling.

        pandas keeps the attrs of a table in the tables made from it, so the rows chosen from a plan of
        ``sampling_sobol`` or of ``sampling_morris`` still say that sampling: the m-n filter would not be applied to
        them, and their results would be analysed as those of the plan. Such a plan is taken as one that does not
        say its sampling, with a warning (since accim 1.2.0).

        Parameters
        ----------
        df : pd.DataFrame
            Simulation plan.
        context : str
            Label used in the warning.

        Returns
        -------
        pd.DataFrame
            df, or a copy of it without ``attrs['sampling']`` if it has not as many rows as the plan of that
            sampling for each building and weather file (``sampling_plans.has_the_rows_of_its_plan``).

        Usage
        -----
        Internal helper used by ``sampling_custom``, the m-n filter and ``run_parametric_simulation``.

        Examples
        --------
        df = self._drop_sampling_of_other_rows(df, context='sampling_custom')
        """
        # The parameters of the plan: the inputs of the problem, but for the building (that of a session loaded from
        # the results of several buildings has it among them)
        num_vars = sampling_plans.number_of_parameters(self._get_problem_input_names())
        if not isinstance(df, pd.DataFrame) or num_vars == 0:
            return df
        if sampling_plans.has_the_rows_of_its_plan(df, num_vars):
            return df
        sampling = sampling_plans.sampling_of(df)
        found = ', '.join(str(rows) for rows in sorted(set(sampling_plans.rows_of_each_group(df))))
        warnings.warn(
            f'{context}: the plan says that sampling_{sampling["method"]}(num_samples={sampling["num_samples"]}) '
            f'drew it, but it has {found} rows for each building and weather file, not the '
            f'{sampling_plans.plan_rows(sampling, num_vars)} of that plan (rows were removed or added). It is taken '
            'as a plan that does not say its sampling: the m-n filter, if one is set, is applied to it, and its '
            'results do not say a sampling.',
            UserWarning,
            stacklevel=find_stack_level(),
        )
        df = df.copy()
        del df.attrs[sampling_plans.ATTR]
        return df

    def _apply_mn_filter_to_samples(self, context: str) -> None:
        """Applies the m-n filter to ``parameters_values_df`` after sampling.

        Parameters
        ----------
        context : str
            Name of the sampling method, used in messages.

        Usage
        -----
        Internal helper called at the end of the sampling methods.

        Examples
        --------
        self._apply_mn_filter_to_samples('sampling_lhs')
        """
        if getattr(self, 'mn_filter', None) is None:
            return
        df = getattr(self, 'parameters_values_df', None)
        if not isinstance(df, pd.DataFrame) or df.empty:
            return
        self.parameters_values_df = self._filter_plan_by_mn_filter(df, context=context, store_excluded=True)

    def _sample_mn_inside_band(self, df: pd.DataFrame, context: str) -> pd.DataFrame:
        """Moves the custom_slope and custom_intercept values of a Latin hypercube sample into the m-n band.

        Each value is turned back into its position in [0, 1] within its range, and the pair of
        positions is mapped onto the band with ``MNFilter.sample_inside`` (uniformly over the band
        area). The other parameters are not changed.

        Parameters
        ----------
        df : pd.DataFrame
            Sample drawn within the parameter ranges.
        context : str
            Label used in messages.

        Returns
        -------
        pd.DataFrame
            The sample with custom_slope and custom_intercept inside the band (df unchanged if no filter is set).

        Usage
        -----
        Internal helper called by ``sampling_lhs``.

        Examples
        --------
        df = self._sample_mn_inside_band(df, context='sampling_lhs')
        """
        mn_filter = getattr(self, 'mn_filter', None)
        if mn_filter is None or not isinstance(df, pd.DataFrame) or df.empty:
            return df
        descriptors = {d.name: d for d in self.problem.value_descriptors}
        ranges = {}
        for name in ('custom_slope', 'custom_intercept'):
            descriptor = descriptors.get(name)
            if not isinstance(descriptor, RangeParameter) or name not in df.columns:
                warnings.warn(
                    f'{context}: custom_slope and custom_intercept must be ranges (min, max) to be drawn inside the '
                    'm-n band; the pairs outside the band are dropped instead.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
                return df
            ranges[name] = (float(descriptor.min), float(descriptor.max))

        def _position(values, low, high):
            values = values.astype(float).to_numpy()
            return np.full(len(values), 0.5) if high <= low else (values - low) / (high - low)

        (m_min, m_max), (n_min, n_max) = ranges['custom_slope'], ranges['custom_intercept']
        m, n = mn_filter.sample_inside(
            _position(df['custom_slope'], m_min, m_max), _position(df['custom_intercept'], n_min, n_max),
            m_min, m_max, n_min, n_max,
        )
        out = df.copy()
        out['custom_slope'] = m
        out['custom_intercept'] = n
        print(
            f'[m-n filter] {context}: the {len(out)} (custom_slope, custom_intercept) pairs are drawn inside the band, '
            'uniformly over its area.'
        )
        return out

    def _warn_mn_filter_not_applied(self, context: str) -> None:
        """Warns that the m-n filter is not applied to sensitivity-analysis samples.

        Parameters
        ----------
        context : str
            Name of the sampling method.

        Usage
        -----
        Internal helper called by ``sampling_sobol`` and ``sampling_morris``.

        Examples
        --------
        self._warn_mn_filter_not_applied('sampling_sobol')
        """
        if getattr(self, 'mn_filter', None) is not None:
            warnings.warn(
                f'{context}: the m-n filter is not applied, because the sensitivity analysis needs the '
                'complete sample.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
            # None of the rows of this plan is excluded: those of the plan before are not of this one
            self.mn_filter_excluded_df = None

    def _build_mn_filter_mapping(self):
        """Builds the mapping of custom_intercept into the m-n band used by ``run_optimisation``.

        Returns
        -------
        MNFilterMapping or None
            None if no m-n filter is set.

        Usage
        -----
        Internal helper called by ``run_optimisation``; it checks that custom_slope and custom_intercept are
        range parameters and that the band includes some n for every m in the custom_slope range.

        Examples
        --------
        mapping = self._build_mn_filter_mapping()
        """
        mn_filter = getattr(self, 'mn_filter', None)
        if mn_filter is None:
            return None
        names = list(self.problem.names('inputs'))
        missing = [p for p in ('custom_slope', 'custom_intercept') if p not in names]
        if missing:
            raise ValueError(f'The m-n filter needs custom_slope and custom_intercept among the optimisation parameters (missing: {missing}).')
        bounds = {}
        for name in ('custom_slope', 'custom_intercept'):
            descriptor = self.problem.value_descriptors[names.index(name)]
            if not isinstance(descriptor, RangeParameter):
                raise ValueError(f'The m-n filter in optimisation needs {name} as a range (min, max).')
            bounds[name] = (float(descriptor.min), float(descriptor.max))
        mn_filter.check_ranges(*bounds['custom_slope'], *bounds['custom_intercept'])
        print(
            f'[m-n filter] run_optimisation: custom_intercept is mapped onto the band for each custom_slope '
            f'({mn_filter.equation()}; {mn_filter.offset_lower:.4f} below, {mn_filter.offset_upper:.4f} above).'
        )
        return MNFilterMapping(
            band=mn_filter.to_dict(),
            m_index=names.index('custom_slope'),
            n_index=names.index('custom_intercept'),
            n_min=bounds['custom_intercept'][0],
            n_max=bounds['custom_intercept'][1],
        )

    def sampling_full_set(self):
        """Combines all values from all parameters and saves it into a pandas DataFrame, stored in an internal variable
        named parameters_values_df.
        
        Usage
        -----
        Use `SimulationBase.sampling_full_set` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.sampling_full_set()
        """
        from accim.parametric_and_optimisation.utils import make_all_combinations
        
        has_params = hasattr(self, 'parameters_list') and len(self.parameters_list) > 0
        if has_params and not getattr(self, 'descriptors_has_options', False):
            raise KeyError('sampling_full_set method can only be used with option (i.e. category) descriptors.')
            
        parameters_values = {}
        if has_params:
            for p in self.parameters_list:
                parameters_values.update({descriptor.name: descriptor.options for descriptor in p.value_descriptors})
                
        if hasattr(self, 'buildings') and len(self.buildings) > 0:
            idf_names = [self._get_idf_identifier(b, i) for i, b in enumerate(self.buildings)]
            parameters_values['idf'] = idf_names
            
        if hasattr(self, 'epws') and len(self.epws) > 0:
            parameters_values['epw'] = self.epws
            
        if not parameters_values:
            parameters_values_df = pd.DataFrame()
        else:
            parameters_values_df = make_all_combinations(parameters_values)
            if (self.is_accim_predef_model or self.is_accim_custom_model
                    or getattr(self, 'is_hook_setpoints', False)):
                # The combinations that are not valid (also a minimum heating setpoint that is not lower than the
                # maximum cooling setpoint, since accim 1.2.0; and, with the setpoints of a hook, a heating setpoint
                # of the SET, of the ATHB or of the PMV that is not lower than the cooling one)
                parameters_values_df = bf_accim.drop_invalid_param_combinations(parameters_values_df)
        self.parameters_values_df = parameters_values_df
        self._apply_mn_filter_to_samples('sampling_full_set')
        sampling_plans.record_sampling(self.parameters_values_df, 'full_set')

    def sampling_custom(self, custom_plan: Union[List[dict], dict, pd.DataFrame]):
        """Sets a custom simulation plan.

        :param custom_plan: A pandas DataFrame, a list of dictionaries, or a dictionary mapping IDFs to EPWs.
            Example list: [{'idf': 'Building_A', 'epw': 'seville.epw'}, {'idf': 'Building_B', 'epw': 'madrid.epw'}]
            Example dict: {'Building_A': 'seville.epw', 'Building_B': ['madrid_2024.epw', 'madrid_2025.epw']}

        A plan given as a DataFrame keeps its attrs, so one drawn by another sampling method (of this object or of
        another one) still says its sampling (``custom_plan.attrs['sampling']``, since accim 1.2.0), which
        ``run_sensitivity_analysis`` reads from the results; the sampling of the other plans is not known. The rows
        chosen from a plan of ``sampling_sobol`` or of ``sampling_morris`` say its sampling too (pandas keeps the
        attrs), and are not that plan: a table that has not as many rows as the plan that it says, for each building
        and weather file, is taken as a plan that does not say its sampling, with a warning.
        
        Usage
        -----
        Use `SimulationBase.sampling_custom` within ACCIM parametric and optimisation workflows.
        """
        import pandas as pd
        if isinstance(custom_plan, pd.DataFrame):
            self.parameters_values_df = custom_plan.copy()
        elif isinstance(custom_plan, list):
            self.parameters_values_df = pd.DataFrame(custom_plan)
        elif isinstance(custom_plan, dict):
            rows = []
            for idf, epws in custom_plan.items():
                if isinstance(epws, str):
                    epws = [epws]
                for epw in epws:
                    rows.append({'idf': idf, 'epw': epw})
            self.parameters_values_df = pd.DataFrame(rows)
        else:
            raise TypeError('custom_plan must be a pandas DataFrame, a list of dicts, or a dict.')
        # A plan with the parameter names of accim 0.x keeps working, with a DeprecationWarning
        self.parameters_values_df = params_dicts.rename_legacy_parameter_columns(
            self.parameters_values_df, 'custom_plan')
        self.parameters_values_df = self._drop_sampling_of_other_rows(self.parameters_values_df, 'sampling_custom')
        self._apply_mn_filter_to_samples('sampling_custom')

    def _expand_samples_with_buildings_and_epws(self, df: pd.DataFrame) -> pd.DataFrame:
        """Expands a parameter samples DataFrame with cartesian products for IDFs and EPWs.
        
        Parameters
        ----------
        df : Any
            Input dataframe used by this routine.
        
        Usage
        -----
        Use `SimulationBase._expand_samples_with_buildings_and_epws` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._expand_samples_with_buildings_and_epws(df=...)
        """
        if df is None or df.empty:
            return df
            
        dfs_to_concat = []
        idf_names = [self._get_idf_identifier(b, i) for i, b in enumerate(self.buildings)] if hasattr(self, 'buildings') and self.buildings else [None]
        epw_names = self.epws if hasattr(self, 'epws') and self.epws else [None]
        
        for idf_name in idf_names:
            for epw_name in epw_names:
                temp_df = df.copy()
                if idf_name is not None and len(self.buildings) > 1:
                    temp_df['idf'] = idf_name
                if epw_name is not None and len(self.epws) > 0:
                    temp_df['epw'] = epw_name
                dfs_to_concat.append(temp_df)
                
        if dfs_to_concat:
            return pd.concat(dfs_to_concat, ignore_index=True)
        return df

    def sampling_full_factorial(self, level: int):
        """Combines a number of levels of every parameter (the argument level), evenly spaced from the minimum to the
        maximum of its range, both included, and saves it into a pandas DataFrame, stored in an internal variable
        named parameters_values_df. The plan has ``level ** number of parameters`` rows (for each building and
        weather file).
        
        :param level: an integer, 2 or more; represents the number of values of each parameter: for instance, 3 gives
            the minimum, the middle and the maximum of each range
        :raises ValueError: if level is not an integer of 2 or more
        
        Usage
        -----
        Use `SimulationBase.sampling_full_factorial` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.sampling_full_factorial(level=...)
        """
        self._check_ranges('sampling_full_factorial')
        parameters_values_df = _full_factorial_plan(self.problem, level)
        self.parameters_values_df = self._expand_samples_with_buildings_and_epws(parameters_values_df)
        self._apply_mn_filter_to_samples('sampling_full_factorial')
        sampling_plans.record_sampling(self.parameters_values_df, 'full_factorial', level=level)

    def sampling_lhs(self, num_samples: int, mn_filter_mode: str = 'inside'):
        """Uses Latin Hypercube Sampling to make samples, where the total number is specified in the num_samples argument,
        and saves it into a pandas DataFrame, stored in an internal variable named parameters_values_df.
        For more information, see besos.sampling.dist_sampler and besos.sampling.lhs
        
        :param num_samples: an integer; represents the total number of samples
        :param mn_filter_mode: only used if an m-n filter is set (``set_mn_filter``). 'inside' (default):
            custom_slope and custom_intercept are drawn inside the band, uniformly over its area, so all
            ``num_samples`` samples are kept; the Latin hypercube is drawn on the unit square and mapped
            onto the band (``MNFilter.sample_inside``). 'exclude': they are drawn within their ranges, and
            the pairs outside the band are dropped (kept in ``mn_filter_excluded_df``).
        
        Usage
        -----
        Use `SimulationBase.sampling_lhs` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.sampling_lhs(num_samples=...)
        """
        if mn_filter_mode not in ('inside', 'exclude'):
            raise ValueError("sampling_lhs: mn_filter_mode must be 'inside' or 'exclude'.")
        self._check_ranges('sampling_lhs')
        parameters_values_df = sampling.dist_sampler(sampling.lhs, self.problem, num_samples=num_samples)
        if mn_filter_mode == 'inside':
            parameters_values_df = self._sample_mn_inside_band(parameters_values_df, context='sampling_lhs')
        self.parameters_values_df = self._expand_samples_with_buildings_and_epws(parameters_values_df)
        self._apply_mn_filter_to_samples('sampling_lhs')
        sampling_plans.record_sampling(self.parameters_values_df, 'lhs', num_samples=num_samples)
        self.parameters_values_df.attrs[sampling_plans.DOMAIN_ATTR] = self._domain_of_plan(mn_filter_mode)

    def _descriptors_of_the_problem(self) -> list:
        """The descriptors of the parameters of the problem of the session, that of ``set_problem``.

        :raises ValueError: if the session lacks that problem; its message says how to give it to the session
        """
        try:
            return self.problem.value_descriptors
        except AttributeError:
            # No problem of besos in the session: at most, the stand-in of load_outputs_parametric, with the names alone
            raise ValueError(
                'The samplings and the sensitivity analysis of Sobol and of Morris need the ranges of the parameters, '
                'and this session lacks the problem that holds them: set_problem() makes it from the parameters of '
                'set_parameters() and the outputs of set_output_readers(), and a session that only loads results '
                '(load_outputs_parametric()) has, at most, the names of their parameters and of their outputs. Set '
                'the parameters of the study with their ranges, its outputs and its problem in this session with '
                'those three methods, as before the simulations, and call the method again: the results that the '
                'session loaded stay.') from None

    def _check_ranges(self, method: str) -> None:
        """Raise the error of a method that draws its values within the ranges of the parameters, if it cannot.

        :param method: The name of the method, for the message.
        :raises KeyError: if the parameters of the session are not ranges
        :raises ValueError: if the session lacks the problem that holds them, or its problem has other parameters
        """
        if getattr(self, 'descriptors_has_range', None) is False:
            raise KeyError(f'{method} method can only be used with range descriptors.')
        self._descriptors_of_the_problem()
        self._check_problem_is_that_of_the_session(method, outputs=False)

    def _get_salib_problem(self) -> dict:
        """Internal method to build the SALib problem dictionary based on besos parameters.

        Its bounds are the ranges of the parameters of the problem of the session, that of ``set_problem``. A session
        without that problem (one that only loaded results has, at most, the stand-in of ``load_outputs_parametric``,
        with the names of the parameters and of the outputs alone) gets a ``ValueError`` that says what it lacks
        (since accim 1.2.0; before, an ``AttributeError`` that did not).
        
        Usage
        -----
        Use `SimulationBase._get_salib_problem` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self._get_salib_problem()
        """
        descriptors = self._descriptors_of_the_problem()
        names = self.problem.names('inputs')
        bounds = []
        from besos.parameters import RangeParameter
        for desc in descriptors:
            if not isinstance(desc, RangeParameter):
                raise ValueError(f'Parameter {desc.name} must be a RangeParameter for Sensitivity Analysis.')
            bounds.append([desc.min, desc.max])
        problem = {'num_vars': len(names), 'names': names, 'bounds': bounds}
        return problem

    def sampling_sobol(self, num_samples: int=128, seed: Optional[int]=None):
        """Uses Saltelli's extension of the Sobol sequence to generate samples for Sensitivity Analysis.
        The samples are saved into a pandas DataFrame, stored in an internal variable named parameters_values_df.
        Requires SALib to be installed.

        Since accim 1.2.0, the plan is drawn with ``SALib.sample.sobol`` (``SALib.sample.saltelli``, which accim used
        before, is deprecated in SALib): its Sobol sequence is scrambled, so the plan is another one in each call
        unless a ``seed`` is given, and it is not that of accim 1.1.0 for the same ``num_samples``. The plan says its
        sampling (``parameters_values_df.attrs['sampling']``), which ``run_parametric_simulation`` copies to its
        results and ``run_sensitivity_analysis`` reads there.
        
        :param num_samples: an integer; represents the number of samples to generate.
            The total number of samples generated will be num_samples * (2 * num_vars + 2).
            For Sobol, num_samples should preferably be a power of 2 (e.g. 64, 128, 256, 512, 1024).
        :param seed: an integer, with which the plan is the same in every call; None (default) for another plan in
            each call.
        
        Usage
        -----
        Use `SimulationBase.sampling_sobol` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.sampling_sobol(num_samples=..., seed=...)
        """
        self._check_ranges('sampling_sobol')
        try:
            from SALib.sample import sobol as sobol_sampler
        except ImportError:
            raise ImportError('SALib (with its module SALib.sample.sobol) is required for Sensitivity Analysis. '
                              'Install or update it with: pip install --upgrade SALib')
        problem = self._get_salib_problem()
        samples = sobol_sampler.sample(problem, num_samples, calc_second_order=True, seed=seed)
        parameters_values_df = pd.DataFrame(samples, columns=problem['names'])
        self.parameters_values_df = self._expand_samples_with_buildings_and_epws(parameters_values_df)
        sampling_plans.record_sampling(self.parameters_values_df, 'sobol', num_samples=num_samples,
                                       calc_second_order=True, seed=sampling_plans.seed_of_record(seed))
        self.parameters_values_df.attrs[sampling_plans.DOMAIN_ATTR] = self._domain_of_plan()
        self._warn_mn_filter_not_applied('sampling_sobol')

    def sampling_morris(self, num_samples: int=100, num_levels: int=4, seed: Optional[int]=None):
        """Uses Morris' method to generate samples for Sensitivity Analysis.
        The samples are saved into a pandas DataFrame, stored in an internal variable named parameters_values_df.
        Requires SALib to be installed.

        The trajectories are random: the plan is another one in each call unless a ``seed`` is given (since accim
        1.2.0). The plan says its sampling and its number of levels (``parameters_values_df.attrs['sampling']``), which
        ``run_parametric_simulation`` copies to its results and ``run_sensitivity_analysis`` reads there.
        
        :param num_samples: an integer; represents the number of trajectories (N).
            The total number of samples generated will be num_samples * (num_vars + 1).
        :param num_levels: number of grid levels.
        :param seed: an integer, with which the plan is the same in every call; None (default) for another plan in
            each call.
        
        Usage
        -----
        Use `SimulationBase.sampling_morris` within ACCIM parametric and optimisation workflows.
        
        Examples
        --------
        result = self.sampling_morris(num_samples=..., num_levels=..., seed=...)
        """
        self._check_ranges('sampling_morris')
        try:
            from SALib.sample import morris as morris_sampler
        except ImportError:
            raise ImportError('SALib is required for Sensitivity Analysis. Install it with: pip install SALib')
        problem = self._get_salib_problem()
        seed = sampling_plans.seed_of_call(seed)
        samples = morris_sampler.sample(problem, N=num_samples, num_levels=num_levels, seed=seed)
        parameters_values_df = pd.DataFrame(samples, columns=problem['names'])
        self.parameters_values_df = self._expand_samples_with_buildings_and_epws(parameters_values_df)
        sampling_plans.record_sampling(self.parameters_values_df, 'morris', num_samples=num_samples,
                                       num_levels=num_levels, seed=sampling_plans.seed_of_record(seed))
        self.parameters_values_df.attrs[sampling_plans.DOMAIN_ATTR] = self._domain_of_plan()
        self._warn_mn_filter_not_applied('sampling_morris')
