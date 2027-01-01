# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The sampling of a plan of simulations of the parametric module, which the plan and the results of its simulations
say (since accim 1.2.0).

SALib analyses the results of a plan with the estimators of the sampling that drew it, and with its arguments: those
of Sobol read the rows of a plan of Saltelli (which has more of them with the second-order indices), and those of
Morris, the trajectories of a plan of Morris, with its number of levels. SALib cannot tell one plan from another:
when the number of rows fits, it analyses the results of a plan of Morris as those of one of Sobol, and the other way
round, and those of a plan of Morris with another number of levels, without an error, and the indices mean nothing.

So the sampling methods of :class:`accim.parametric_and_optimisation.main.ParametricSimulation` write which of them
drew the plan, and with which arguments, in the attrs of its DataFrame (``plan.attrs['sampling']``);
``run_parametric_simulation`` copies it to the attrs of its results, which their Pickle and JSON files keep; and
``run_sensitivity_analysis`` reads it there: it takes the method, the number of levels and the second-order indices
from it, and stops if the call asks for others. A table that does not say its sampling (a plan made by the user, the
results of a CSV file or those of accim before 1.2.0) is analysed with the arguments of the call, as before.

pandas keeps the attrs of a table in the tables made from it (a selection of its rows, for instance), so a table can
say a sampling whose plan it no longer is. The record of a plan of Sobol or of Morris tells how many rows the plan
has for each building and weather file (:func:`plan_rows`), and accim checks that number where it reads the record:
a plan with other rows is taken as one that does not say its sampling, with a warning (``sampling_custom``,
``set_mn_filter`` and ``run_parametric_simulation``), and ``run_sensitivity_analysis`` refuses the results with other
rows. Neither the order of the rows nor their values are checked. Some rows of the results of a plan that SALib can
analyse on their own (the first trajectories of a plan of Morris, for instance) are analysed with the arguments of the
call once ``attrs['sampling']`` is deleted from them.

A script can read the sampling of a plan, or of some results, with :func:`sampling_of`::

    sim.sampling_morris(num_samples=10, seed=1)
    sampling_of(sim.parameters_values_df)    # {'method': 'morris', 'num_samples': 10, 'num_levels': 4, 'seed': 1}
"""

from typing import Any, Optional, Tuple

__all__ = ['ATTR', 'DOMAIN_ATTR', 'GROUP_COLUMNS', 'SENSITIVITY_METHODS', 'check_rows_of_results', 'domain_of',
           'has_the_rows_of_its_plan',
           'is_sensitivity_plan', 'merged_sampling', 'number_of_parameters', 'plan_rows', 'record_sampling',
           'rows_of_each_group', 'sampling_of', 'seed_of_call', 'seed_of_record', 'sensitivity_arguments']

#: The key of the attrs of the plan and of the results
ATTR = 'sampling'
#: The key of the attrs of a plan with the ranges and the m-n filter in which a random sampling drew it
DOMAIN_ATTR = 'sampling_domain'
#: The samplings whose plans SALib analyses, which are also the methods of the analysis
SENSITIVITY_METHODS = ('sobol', 'morris')
#: The columns of a plan and of its results that are not parameters: the building and the weather file
GROUP_COLUMNS = ('idf', 'epw')


def _plain(value: Any) -> Any:
    """A number of numpy as that of Python, which the JSON file of the results keeps as a number."""
    item = getattr(value, 'item', None)
    if callable(item) and getattr(value, 'shape', None) == ():
        return item()
    return value


def record_sampling(plan: Any, method: str, **arguments) -> Any:
    """Writes in the attrs of a plan the sampling method that drew it and its arguments.

    :param plan: the pandas DataFrame of the plan.
    :param method: the name of the sampling: that of its method without ``sampling_`` (``'morris'``, ``'lhs'``...).
    :param arguments: the arguments of the sampling that describe the plan.
    :return: the plan.
    """
    plan.attrs[ATTR] = {'method': method, **{name: _plain(value) for name, value in arguments.items()}}
    return plan


def sampling_of(table: Any) -> Optional[dict]:
    """The sampling of a plan, or of the results of its simulations.

    :param table: a pandas DataFrame: a plan, or the results of ``run_parametric_simulation``.
    :return: a copy of the dictionary that the sampling method wrote (its ``'method'`` and its arguments), or None if
        the table does not say it.
    """
    sampling = (getattr(table, 'attrs', None) or {}).get(ATTR)
    if isinstance(sampling, dict) and isinstance(sampling.get('method'), str):
        return dict(sampling)
    return None


def domain_of(table: Any) -> Optional[dict]:
    """The ranges of the parameters and the m-n filter in which a random sampling drew a plan, or None if the plan does
    not say them (that of a version before 2026-12-31, or of another sampling)."""
    domain = (getattr(table, 'attrs', None) or {}).get(DOMAIN_ATTR)
    return domain if isinstance(domain, dict) else None


def is_sensitivity_plan(table: Any) -> bool:
    """Whether a plan (or some results) says that ``sampling_sobol`` or ``sampling_morris`` drew it."""
    sampling = sampling_of(table)
    return sampling is not None and sampling['method'] in SENSITIVITY_METHODS


def seed_of_call(seed: Any) -> Any:
    """The seed of ``sampling_morris`` as the sampler of Morris of SALib takes it: an integer of numpy as that of
    Python (it refuses the first, which its sampler of Sobol takes), and any other seed as it is."""
    return _plain(seed)


def seed_of_record(seed: Any) -> Any:
    """The seed of a sampling as its record keeps it: the integer, None, or the text of another kind of seed (a
    generator of numpy, which SALib takes too)."""
    if seed is None or isinstance(seed, bool):
        return seed
    try:
        return int(seed)
    except (TypeError, ValueError):
        return repr(seed)


def number_of_parameters(names: Any) -> int:
    """The number of parameters of the plans of a session, from the names of the inputs of its problem: all but the
    building and the weather file (the problem of a session that ``load_outputs_parametric`` makes from the results of
    several buildings has ``idf`` among its inputs, and it is not a parameter of the plan)."""
    return len([name for name in names if name not in GROUP_COLUMNS])


def plan_rows(sampling: Optional[dict], num_vars: int) -> Optional[int]:
    """The number of rows of the plan of a sampling of Sobol or of Morris, for each building and weather file.

    :param sampling: the sampling of the plan (``sampling_of``).
    :param num_vars: the number of parameters of the plan.
    :return: ``num_samples`` x (2 x parameters + 2) for a plan of Sobol with the rows of the second-order indices
        (``num_samples`` x (parameters + 2) without them), and ``num_samples`` x (parameters + 1) for one of Morris;
        None if the record does not tell: that of another sampling, or one without its ``num_samples`` (as that of
        the merged results of two sessions).
    """
    if sampling is None or sampling.get('method') not in SENSITIVITY_METHODS:
        return None
    num_samples = sampling.get('num_samples')
    if isinstance(num_samples, bool) or not isinstance(num_samples, int):
        return None
    if sampling['method'] == 'morris':
        return num_samples * (num_vars + 1)
    return num_samples * ((2 if sampling.get('calc_second_order', True) else 1) * num_vars + 2)


def rows_of_each_group(table: Any) -> list:
    """The numbers of rows of a table for each building and weather file: those of each pair of values of its
    columns ``idf`` and ``epw`` (that of the whole table if it has neither)."""
    keys = [column for column in GROUP_COLUMNS if column in getattr(table, 'columns', ())]
    if not keys:
        return [len(table)]
    # observed: the values of a categorical column that the table has not count no rows, with any pandas
    return [int(rows) for rows in table.groupby(keys, sort=False, dropna=False, observed=True).size()]


def has_the_rows_of_its_plan(table: Any, num_vars: int) -> bool:
    """Whether a table that says the sampling of its plan (a plan, or some results) has the rows of that plan: as
    many as it for each building and weather file. pandas keeps the attrs of a table in a selection of its rows, so
    a table can say a sampling whose plan it no longer is.

    :param table: a pandas DataFrame: a plan, or the results of ``run_parametric_simulation``.
    :param num_vars: the number of parameters of the plan.
    :return: False if the record tells the number of rows of its plan (``plan_rows``) and those of the table, for
        some building and weather file, are not as many; True otherwise. The order of the rows is not checked.
    """
    rows = plan_rows(sampling_of(table), num_vars)
    return rows is None or all(found == rows for found in rows_of_each_group(table))


def check_rows_of_results(table: Any, num_vars: int) -> None:
    """Stops the sensitivity analysis of the results that say the sampling of their plan and have not its rows.

    :param table: the results of ``run_parametric_simulation`` (a pandas DataFrame).
    :param num_vars: the number of parameters of the plan.
    :raises ValueError: if the results have not the rows of the plan that they say (``has_the_rows_of_its_plan``).
    """
    if has_the_rows_of_its_plan(table, num_vars):
        return
    sampling = sampling_of(table)
    found = ', '.join(str(rows) for rows in sorted(set(rows_of_each_group(table))))
    raise ValueError(
        f'These results say that sampling_{sampling["method"]}(num_samples={sampling["num_samples"]}) drew their '
        f'plan, which has {plan_rows(sampling, num_vars)} rows for each building and weather file, but they have '
        f'{found}: rows were removed or added, and the sensitivity analysis needs the results of the whole plan. '
        'If SALib can analyse these rows on their own (the first trajectories of a plan of Morris, for instance), '
        "delete attrs['sampling'] from them: they are then analysed with the method and the other arguments of the "
        'call.'
    )


def _analysis_of(sampling: Optional[dict]) -> Optional[dict]:
    """What the analysis of the results of a plan needs of its sampling: the method, and the number of levels (Morris)
    or the rows of the second-order indices (Sobol)."""
    if sampling is None:
        return None
    method = sampling['method']
    if method == 'morris':
        return {'method': method, 'num_levels': sampling.get('num_levels')}
    if method == 'sobol':
        return {'method': method, 'calc_second_order': bool(sampling.get('calc_second_order', True))}
    return {'method': method}


def merged_sampling(table: Any, other: Any) -> Optional[dict]:
    """The sampling of the rows of two tables of results put together.

    :param table: the results of a session (a pandas DataFrame).
    :param other: those of another session, whose rows follow.
    :return: what the analysis of both needs (the method, and the number of levels or the rows of the second-order
        indices) if the two say it and it is the same, since their rows together are then those of plans of that
        method; None otherwise. It has the number of samples and the seed of neither: the rows are not those of one
        plan (two calls of a sampling without a seed draw two plans, and their records are the same).
    """
    (analysis, other_analysis) = (_analysis_of(sampling_of(table)), _analysis_of(sampling_of(other)))
    if analysis is None or analysis != other_analysis:
        return None
    return analysis


def sensitivity_arguments(
        sampling: Optional[dict],
        method: Optional[str] = None,
        num_levels: Optional[int] = None,
        calc_second_order: bool = True,
        default_method: str = 'sobol',
) -> Tuple[str, int, bool]:
    """The method, the number of levels (Morris) and the second-order indices (Sobol) of the sensitivity analysis of
    the results of a plan: those of its sampling when it is known, and those of the call otherwise.

    :param sampling: the sampling of the plan (``sampling_of``), or None if it is not known.
    :param method: the method of the call (``'sobol'`` or ``'morris'``), or None for that of the plan.
    :param num_levels: the number of levels of the call (Morris), or None for that of the plan.
    :param calc_second_order: whether the call asks for the second-order indices (Sobol).
    :param default_method: the method of a call without one, for a plan whose sampling is not known.
    :return: the method, the number of levels and whether the second-order indices are calculated.
    :raises ValueError: if the method is not one of SALib that accim runs; if the sampling of the plan is known and
        the call asks for another method, for another number of levels than that of its plan of Morris, or for the
        indices of a plan of Sobol without the rows of the second-order ones; or if the plan is not one of
        ``sampling_sobol`` or ``sampling_morris``.
    """
    if method is not None and method not in SENSITIVITY_METHODS:
        raise ValueError(f'Unknown sensitivity analysis method: {method}')
    if sampling is None:
        return (method or default_method, 4 if num_levels is None else num_levels, calc_second_order)
    drawn = sampling['method']
    if drawn not in SENSITIVITY_METHODS:
        raise ValueError(
            f'The plan of these results was drawn with sampling_{drawn}(): the sensitivity analysis needs the '
            'results of a plan of sampling_sobol() or of sampling_morris().'
        )
    if method is not None and method != drawn:
        raise ValueError(
            f"The plan of these results was drawn with sampling_{drawn}(): their sensitivity analysis is that of "
            f"method='{drawn}', not that of method='{method}' (SALib cannot tell the plans apart, and its indices "
            f'would mean nothing). For that analysis, draw the plan with sampling_{method}() and simulate it.'
        )
    if drawn == 'morris':
        drawn_levels = sampling.get('num_levels')
        if drawn_levels is None:
            drawn_levels = 4 if num_levels is None else num_levels
        elif num_levels is not None and num_levels != drawn_levels:
            raise ValueError(
                f'The plan of these results was drawn with sampling_morris(num_levels={drawn_levels}): their '
                f'analysis needs that number of levels, not num_levels={num_levels} (without the argument, it is '
                'that of the plan).'
            )
        return (drawn, drawn_levels, calc_second_order)
    drawn_second_order = sampling.get('calc_second_order', True)
    if bool(calc_second_order) != bool(drawn_second_order):
        rows = 'with' if drawn_second_order else 'without'
        raise ValueError(
            f'The plan of these results was drawn with sampling_sobol(), {rows} the rows of the second-order '
            f'indices: their analysis needs calc_second_order={bool(drawn_second_order)}.'
        )
    return (drawn, 4 if num_levels is None else num_levels, bool(drawn_second_order))
