# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The setpoints of the standard effective temperature (SET) in the parametric module (since accim 1.2.0): the
parameters types ``'set setpoints'`` (:func:`accim.sim.comfort_hooks.apply_set_setpoints`) and ``'sun2026 setpoints'``
(comfort standard 24, INT Sun2026 SET, :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`) of
:class:`accim.parametric_and_optimisation.main.ParametricSimulation` and ``OptimisationSimulation``; and those of the
other hooks of :mod:`accim.sim.comfort_hooks`, whose models keep their arguments too: ``'athb setpoints'`` (the
adaptive thermal heat balance, :func:`accim.sim.comfort_hooks.apply_athb_setpoints`) and ``'pmv hook setpoints'`` (the
PMV of Fanger as temperature setpoints, :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).

These setpoints are not those of the EMS programs of the model: a hook of the backend of the Python API of EnergyPlus
gives them to the ACCIS in each timestep (:mod:`accim.sim.comfort_hooks`). The parametric module simulates each model
of a study from a file that BESOS writes, so:

- the model keeps the arguments of its hook (:mod:`accim.sim.ems.hook_arguments`), which the functions that prepare it
  write and the modifiers of the parameters change
  (:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_set` and, for the ATHB and the PMV,
  :mod:`accim.parametric_and_optimisation.funcs_for_besos.param_hooks`);
- each simulation makes the hook from the file of its model and runs with the backend of the API, in its own process
  (:func:`accim.sim.energyplus_api.run_kept_hook_simulation`, which the patch of BESOS
  ``_ensure_run_energyplus_runs_setpoint_hooks`` of :mod:`accim.parametric_and_optimisation.patches` calls). The EMS
  programs of the model run in Python there, so a simulation takes longer than with EnergyPlus alone: some 9 s more
  for each simulation with the table of ``'set setpoints'`` and some 15 s with the bisection of comfort standard 24,
  and more time for each simulated day (about 1.6 times and 3 times in the sample model; the times measured on
  2026-12-10 are in :mod:`accim.sim.energyplus_api.model_hooks`);
- the models prepared with the fallback of the EMS (``ems_fallback=True``: those of comfort standard 24 and, since
  2026-12-10, those of ``'set setpoints'`` whose hook reads the occupants from the People objects) need no hook: BESOS
  simulates them with EnergyPlus as the other models, with the setpoints of the feedback
  (:mod:`accim.sim.ems.set_feedback`), which the modifiers write again. No hook is made for them, so the patch of
  BESOS checks what the hook would: that the heating setpoint of the SET that the model keeps is lower than the cooling
  one (``_check_feedback_setpoints`` of :mod:`accim.parametric_and_optimisation.patches`).

The functions of this module are those of the constructor of the simulations (the arguments and the models), of
``set_parameters`` (the parameters) and of ``run_parametric_simulation`` (the plan).
"""

import copy
import importlib.util
import inspect
import warnings
from typing import Any, Dict, List, Mapping, Optional, Sequence

from accim._stack_level import find_stack_level

__all__ = [
    'SET_PARAMETERS_TYPES',
    'apply_setpoints',
    'check_buildings',
    'check_hook_backend',
    'check_parameters',
    'check_plan',
    'check_setpoints_arguments',
    'needs_hook_backend',
]

#: The parameters types of the setpoints of a hook (those of the SET and, with their arguments kept in the models
#: too, those of the ATHB and of the PMV): parameters type -> (the function of accim.sim.comfort_hooks that prepares
#: the models, the kind of its hook in the arguments that the models keep)
SET_PARAMETERS_TYPES = {
    'set setpoints': ('apply_set_setpoints', 1),
    'sun2026 setpoints': ('apply_sun2026_setpoints', 2),
    'athb setpoints': ('apply_athb_setpoints', 3),
    'pmv hook setpoints': ('apply_pmv_hook_setpoints', 4),
}
#: What the messages call the setpoints of each parameters type, and the function of accim.sim.comfort_hooks that
#: changes the arguments that its models keep
_SETPOINTS_OF = {'set setpoints': 'the SET', 'sun2026 setpoints': 'the SET', 'athb setpoints': 'the ATHB',
                 'pmv hook setpoints': 'the PMV'}
_MODIFY_FUNCTIONS = {'set setpoints': 'modify_set_setpoints', 'sun2026 setpoints': 'modify_set_setpoints',
                     'athb setpoints': 'modify_athb_setpoints', 'pmv hook setpoints': 'modify_pmv_hook_setpoints'}
#: The arguments of those functions that are not given in ``setpoints_arguments``: the model, and the frequencies of
#: the outputs (those of the simulation, ``output_frequencies``)
_NOT_SETPOINTS_ARGUMENTS = ('building', 'output_frequencies')
#: The setpoints of the SET of 'set setpoints', which have no defaults
_SET_SETPOINTS = ('set_heating_setpoint', 'set_cooling_setpoint')
#: The pairs of setpoints of a study whose heating one must be lower than the cooling one: the parameters (heating,
#: cooling), the arguments of those setpoints that the models keep (those of the PMV of the hook have other names
#: than its parameters, which are not those of 'apmv setpoints'), and their parameters type
_SETPOINT_PAIRS = (
    (_SET_SETPOINTS, _SET_SETPOINTS, 'set setpoints'),
    (('athb_heating_setpoint', 'athb_cooling_setpoint'), ('athb_heating_setpoint', 'athb_cooling_setpoint'),
     'athb setpoints'),
    (('pmv_hook_heating_setpoint', 'pmv_hook_cooling_setpoint'), ('pmv_heating_setpoint', 'pmv_cooling_setpoint'),
     'pmv hook setpoints'),
)
#: The parameters that give those setpoints by their midpoint and the width of their band, which cannot cross each other
_SET_MIDPOINT_AND_BAND = ('set_midpoint', 'set_band')
#: The parameters that take some values only, which a study gives as a list of options and not as a range (the samples
#: of a range between them cannot be simulated): the half-width of the band of TSV of comfort standard 24
_OPTIONS_ONLY = ('tsv_limit',)
#: The inputs of the occupants in the schedules of the People objects, whose parameter of the whole year writes the
#: value of both seasons: a study takes it or those of its seasons (``<input>_heating_season`` and
#: ``<input>_cooling_season``), not both
_PEOPLE_INPUTS = ('clothing_insulation', 'activity_level', 'air_velocity')


def _apply_function(parameters_type: str):
    from accim.sim import comfort_hooks

    return getattr(comfort_hooks, SET_PARAMETERS_TYPES[parameters_type][0])


def _model_name(building, number: int) -> str:
    name = getattr(building, 'idfname', None)
    return f'model {number}' if not name else f'model {number} ({name})'


def check_setpoints_arguments(parameters_type: Optional[str], setpoints_arguments: Optional[Mapping]) -> Dict[str, Any]:
    """Check the argument ``setpoints_arguments`` of the simulations: the arguments of the function that prepares the
    models of the parameters type (``apply_set_setpoints``, ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` or
    ``apply_pmv_hook_setpoints``), but for the model and ``output_frequencies``.

    :param parameters_type: The parameters type of the simulation.
    :param setpoints_arguments: The arguments, or None.
    :return: The arguments, as a new dictionary (empty with None).
    :raises ValueError: If the parameters type is not one of the setpoints of a hook and there are arguments, or an
        argument is not one of the function.
    :raises TypeError: If the arguments are not a dictionary.
    """
    if parameters_type not in SET_PARAMETERS_TYPES:
        if setpoints_arguments is not None:
            raise ValueError(f'setpoints_arguments are the arguments of the setpoints of the parameters types '
                             f'{list(SET_PARAMETERS_TYPES)}, not of {parameters_type!r}.')
        return {}
    if setpoints_arguments is None:
        return {}
    if not isinstance(setpoints_arguments, Mapping):
        raise TypeError(f'setpoints_arguments must be a dictionary with the arguments of '
                        f'{SET_PARAMETERS_TYPES[parameters_type][0]}, not {setpoints_arguments!r}.')
    function = _apply_function(parameters_type)
    allowed = [name for name in inspect.signature(function).parameters if name not in _NOT_SETPOINTS_ARGUMENTS]
    if 'output_frequencies' in setpoints_arguments:
        raise ValueError(f'The outputs of the setpoints of {_SETPOINTS_OF[parameters_type]} have the frequencies of '
                         f'the simulation: give them in output_frequencies, not in setpoints_arguments.')
    unknown = [name for name in setpoints_arguments if name not in allowed]
    if unknown:
        raise ValueError(f'{", ".join(str(name) for name in unknown)} in setpoints_arguments: with the parameters type '
                         f'{parameters_type!r}, they are the arguments of {function.__name__}: {", ".join(allowed)}.')
    return dict(setpoints_arguments)


def check_buildings(buildings: Sequence, parameters_type: str, setpoints_arguments: Mapping,
                    bypass_add_accis: bool) -> None:
    """Check the models of a simulation of the setpoints of a hook (those of the SET, of the ATHB or of the PMV) before
    they are prepared.

    Without ``bypass_add_accis``, the simulation adds the ACCIS and the setpoints: the models must not have the
    setpoints of a hook already. With it, the models have the ACCIS: those that keep the arguments of the hook of the
    parameters type are used as they are (``setpoints_arguments`` must be None then), and the others get the setpoints
    (:func:`apply_setpoints`).

    :raises ValueError: If a model is not valid for the simulation, or the setpoints of the SET of ``'set setpoints'``
        are missing for a model that needs them.
    """
    from accim.sim.ems.hook_arguments import hook_arguments
    from accim.sim.ems.hook_setpoints import hook_zones

    function_name, kind = SET_PARAMETERS_TYPES[parameters_type]
    for number, building in enumerate(buildings, start=1):
        kept = hook_arguments(building)
        if kept is None and hook_zones(building):
            raise ValueError(f'The {_model_name(building, number)} already has the setpoints of a hook whose arguments '
                             f'it does not keep (a model prepared for a hook before accim kept them, or without its '
                             f'EMS program HookArguments): the parameters type {parameters_type!r} takes the models '
                             f'without them, or those that {function_name} of accim 1.2.0 or later prepared.')
        if kept is not None:
            if not bypass_add_accis:
                raise ValueError(f'The {_model_name(building, number)} already has the setpoints of a hook: give '
                                 f'bypass_add_accis=True to simulate it as it is, or a model without them.')
            if kept.get('kind') != kind:
                raise ValueError(f'The {_model_name(building, number)} has the setpoints of another hook (kind '
                                 f'{kept.get("kind")!r} of accim.sim.ems.hook_arguments), not those of '
                                 f'{function_name}, which the parameters type {parameters_type!r} takes.')
            if setpoints_arguments:
                raise ValueError(f'The {_model_name(building, number)} already has the setpoints of {function_name}: '
                                 f'give setpoints_arguments=None to simulate it as it is (change its arguments with '
                                 f'accim.sim.comfort_hooks.{_MODIFY_FUNCTIONS[parameters_type]}), or a model without '
                                 f'them.')
        elif parameters_type == 'set setpoints':
            missing = [name for name in _SET_SETPOINTS if setpoints_arguments.get(name) is None]
            if missing:
                raise ValueError(f"The setpoints of the SET have no defaults: give {' and '.join(missing)} in "
                                 f"setpoints_arguments (for instance, setpoints_arguments={{'set_cooling_setpoint': "
                                 f"27, 'set_heating_setpoint': 21, 'met': 1.1, 'clo': 0.5, 'air_speed': 0.1}}), the "
                                 f'values of the models that the parameters of the study do not change.')


def apply_setpoints(buildings: Sequence, parameters_type: str, setpoints_arguments: Mapping,
                    output_frequencies: Optional[Sequence[str]]) -> None:
    """Prepare the models of a simulation for the setpoints of its parameters type: those that do not keep the
    arguments of a hook get them (``apply_set_setpoints``, ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` or
    ``apply_pmv_hook_setpoints`` with ``setpoints_arguments`` and the frequencies of the outputs of the simulation);
    the others are left as they are (see
    :func:`check_buildings`, which is called before).

    :raises ValueError: Those of the function that prepares the models (a model without the ACCIS, without the People
        objects whose inputs the hook reads, arguments that are not valid...).
    """
    from accim.sim.ems.hook_arguments import hook_arguments

    function = _apply_function(parameters_type)
    if isinstance(output_frequencies, str):
        output_frequencies = [output_frequencies]
    frequencies = None if output_frequencies is None else list(output_frequencies)
    for building in buildings:
        if hook_arguments(building) is None:
            function(building, output_frequencies=frequencies, **setpoints_arguments)


def needs_hook_backend(building) -> bool:
    """Whether the simulations of a model need the hook of its setpoints, and so the backend of the Python API of
    EnergyPlus: True if it has zones prepared for a hook without the fallback of the EMS of the setpoints of the SET
    (:mod:`accim.sim.ems.set_feedback`)."""
    from accim.sim.ems.hook_setpoints import hook_zones
    from accim.sim.ems.set_feedback import feedback_zones, zones_needing_a_hook

    return bool(zones_needing_a_hook(hook_zones(building), feedback_zones(building)))


def _energyplus_version(building) -> Optional[str]:
    versions = building.idfobjects['VERSION'] if hasattr(building, 'idfobjects') else []
    return str(versions[0].Version_Identifier) if versions else None


def check_hook_backend(buildings: Sequence, parameters_type: Optional[str] = None) -> List[int]:
    """Check, before the simulations, what those of the models that need the hook of their setpoints need
    (:func:`needs_hook_backend`): pythermalcomfort, with which the hook calculates the SET (or the PMV), and a model
    of EnergyPlus 24.2 or later, whose Python API runs the hook.

    :param buildings: The models of the simulation.
    :param parameters_type: The parameters type of the simulation, for the messages (None for those of the SET).
    :return: The numbers (from 1) of the models that need the hook.
    :raises ImportError: If pythermalcomfort is not installed.
    :raises ValueError: If a model is of an EnergyPlus version before 24.2.
    """
    from accim.sim.energyplus_api.runtime import MINIMUM_API_VERSION

    with_hook = [number for number, building in enumerate(buildings, start=1) if needs_hook_backend(building)]
    if not with_hook:
        return []
    of = _SETPOINTS_OF.get(parameters_type, 'the SET')
    if importlib.util.find_spec('pythermalcomfort') is None:
        raise ImportError(f'The setpoints of {of} are calculated with pythermalcomfort, which is not installed: '
                          f'install it with "pip install accim[comfort]" (Python 3.11 or later).')
    for number in with_hook:
        version = _energyplus_version(buildings[number - 1])
        try:
            major, minor = (int(part) for part in str(version).split('.')[:2])
        except (TypeError, ValueError):
            continue
        if (major, minor) < MINIMUM_API_VERSION:
            needed = '.'.join(str(part) for part in MINIMUM_API_VERSION)
            other = (f", or use the fallback of the EMS, which EnergyPlus runs alone (setpoints_arguments with "
                     f"'ems_fallback': True: with the parameters type 'sun2026 setpoints', or with 'set setpoints' "
                     f"and the hook that reads the occupants from the People objects, 'method': 'bisection' and "
                     f"'tr_mode': 'zone')."
                     if of == 'the SET' else '.')
            raise ValueError(f'The {_model_name(buildings[number - 1], number)} is of EnergyPlus {version}, and the '
                             f'hook of the setpoints of {of} runs with the Python API of EnergyPlus {needed} or '
                             f'later: update the model (accim.utils.update_idf_version){other}')
    return with_hook


def _values_to_check(values) -> List[Any]:
    """The values of a parameter with which its modifier is tried: its options (a list), or the limits of its range (a
    tuple)."""
    if isinstance(values, tuple):
        return list(values[:2])
    return list(values)


def check_parameters(buildings: Sequence, parameters: Mapping[str, Any]) -> None:
    """Try the parameters of the setpoints of a hook of a study (those of
    :mod:`accim.parametric_and_optimisation.funcs_for_besos.param_set`, of the SET, and of ``param_hooks``, of the
    ATHB and of the PMV) in a copy of each model, with each of their
    options or with the limits of their ranges, so that the parameters that a model cannot take (``set_met`` in a
    model whose hook reads the metabolic rate from the People objects, ``set_offset`` in comfort mode 1, the
    parameters of the fallback of the EMS in a model without it, a ``tsv_limit`` that is not 0.5, 0.7 or 1.0...) are
    found when they are set, and not in the first simulation. The models are not changed.

    The parameters of the schedules of the People objects (``params_dicts.people_inputs_params``: ``activity_level``,
    ``clothing_insulation_cooling_season``...) are tried too: a model takes them when its hook reads that input of the
    occupants from the People objects, and those of a season when the schedule of its People objects has a value for
    the year or for each season (:func:`accim.sim.apmv.set_pmv_input_parameters`). A study takes the parameter of the
    whole year of an input or those of its seasons, not both (the first would write over the others, or not, by the
    order of the parameters).

    When only one of the setpoints of a pair (those of the SET, of the ATHB or of the PMV) is a parameter, its values
    must not cross the other one, which the model
    keeps. When both are and their ranges overlap, it warns: the samples with a heating setpoint that is not lower than
    the cooling one cannot be simulated (``sampling_full_set`` leaves them out of the full sets, and
    ``run_parametric_simulation`` checks its plan, :func:`check_plan`). The setpoints given by their midpoint and the
    width of their band (``set_midpoint`` and ``set_band``) cannot cross each other, so they suit the samplings and
    the optimisations; a study takes the setpoints or their midpoint and band, not both (the setpoints of each
    simulation would depend on the order of the parameters).

    The parameters that take some values only (``tsv_limit``: 0.5, 0.7 and 1.0) are lists of options, not ranges: the
    plans of the samplings that take ranges (the full factorial, the Latin hypercube, and Sobol and Morris, those of
    the sensitivity analysis) and the optimisations would have values between them, whose simulations would fail.

    :param buildings: The models of the simulation.
    :param parameters: The parameters of accim of the study, ``{name: options or range}``.
    :raises ValueError: If a model cannot take a parameter or one of its values, the study has the setpoints of the
        SET and their midpoint or band, or an input of the People objects for the whole year and for a season, or a
        parameter that takes some values only is a range.
    """
    from accim.parametric_and_optimisation import params_dicts
    from accim.parametric_and_optimisation.funcs_for_besos import param_hooks, param_set
    from accim.sim import comfort_hooks
    from accim.sim.comfort_hooks import SUN2026_EXTRAPOLATED_TSV_LIMITS, SUN2026_TSV_LIMIT

    modifiers = {name: modifier
                 for name, modifier in {**params_dicts.set_setpoints_params,
                                        **params_dicts.sun2026_setpoints_params,
                                        **params_dicts.athb_setpoints_params,
                                        **params_dicts.pmv_hook_setpoints_params}.items()
                 if getattr(modifier, '__module__', None) in (param_set.__name__, param_hooks.__name__)
                 or name in params_dicts.people_inputs_params}
    names = [name for name in parameters if name in modifiers]
    if not names:
        return
    for people_input in _PEOPLE_INPUTS:
        seasons = [name for name in names if name.startswith(f'{people_input}_')]
        if people_input in names and seasons:
            raise ValueError(f'The parameter {people_input} sets its value in the whole year, and '
                             f'{" and ".join(seasons)} that of a season: a study takes the parameter of the whole '
                             f'year or those of the seasons, not both (the values of each simulation would depend on '
                             f'the order of the parameters).')
    ranges = [name for name in names if name in _OPTIONS_ONLY and isinstance(parameters[name], tuple)]
    if ranges:
        options = [SUN2026_TSV_LIMIT, *SUN2026_EXTRAPOLATED_TSV_LIMITS]
        raise ValueError(f'{" and ".join(ranges)} takes some values only ({", ".join(str(v) for v in options[:-1])} '
                         f'and {options[-1]}): give them as a list of options, not as a range '
                         f'({parameters[ranges[0]]}), '
                         f'whose samples between those values cannot be simulated. The samplings that take ranges '
                         f'(sampling_full_factorial, sampling_lhs, sampling_sobol, sampling_morris) and the '
                         f'sensitivity analysis do not take it: use sampling_full_set or sampling_custom for it.')
    setpoints = [name for name in _SET_SETPOINTS if name in names]
    by_midpoint = [name for name in _SET_MIDPOINT_AND_BAND if name in names]
    if setpoints and by_midpoint:
        raise ValueError(f'The parameters of a study give the setpoints of the SET by themselves '
                         f'({" and ".join(_SET_SETPOINTS)}) or by their midpoint and the width of their band '
                         f'({" and ".join(_SET_MIDPOINT_AND_BAND)}), not by both '
                         f'({", ".join(setpoints + by_midpoint)}): the setpoints of each simulation would depend on the '
                         f'order of the parameters.')
    # The only setpoint of its pair in the study is tried against the other one, which the model keeps: the parameter
    # -> (the function of accim.sim.comfort_hooks that changes the kept arguments, the argument of the setpoint)
    alone = {}
    for pair, kept_names, parameters_type in _SETPOINT_PAIRS:
        in_study = [name for name in pair if name in names]
        if len(in_study) == 1:
            alone[in_study[0]] = (getattr(comfort_hooks, _MODIFY_FUNCTIONS[parameters_type]),
                                  kept_names[pair.index(in_study[0])])
    for number, building in enumerate(buildings, start=1):
        trial = copy.deepcopy(building)
        for name in names:
            for value in _values_to_check(parameters[name]):
                item = getattr(value, 'item', None)
                value = item() if callable(item) else value
                try:
                    if name in alone:
                        modify, argument = alone[name]
                        modify(trial, check=True, **{argument: value})
                    else:
                        modifiers[name](trial, value)
                except ValueError as error:
                    raise ValueError(f'The parameter {name} cannot take the value {value!r} in the '
                                     f'{_model_name(building, number)}: {error}') from error
    for (heating_name, cooling_name), _, parameters_type in _SETPOINT_PAIRS:
        if heating_name not in names or cooling_name not in names:
            continue
        heating = _values_to_check(parameters[heating_name])
        cooling = _values_to_check(parameters[cooling_name])
        if heating and cooling and max(heating) >= min(cooling):
            warnings.warn(f'The values of {heating_name} (up to {max(heating)}) and of {cooling_name} '
                          f'(from {min(cooling)}) overlap: the heating setpoint of {_SETPOINTS_OF[parameters_type]} '
                          f'must be lower than the '
                          f'cooling one in each simulation. sampling_full_set() leaves the other combinations out; '
                          f'with the other samplings, run_parametric_simulation() stops before simulating a plan that '
                          f'has them, and an optimisation fails when it evaluates one.', UserWarning,
                          stacklevel=find_stack_level())


def check_plan(df, buildings: Sequence) -> None:
    """Check the plan of a parametric simulation of the setpoints of a hook (``'set setpoints'``, ``'athb
    setpoints'`` or ``'pmv hook setpoints'``) before its
    simulations: the heating setpoint of each row must be lower than the cooling one (those of the columns
    ``set_heating_setpoint`` and ``set_cooling_setpoint``, or those of the ATHB or of the PMV of the hook; the one
    that is not a column is that which the models
    keep), since the hook of the others cannot be made and their simulations would fail, after those before them.

    :param df: The plan (a DataFrame with a row for each simulation).
    :param buildings: The models of the simulation.
    :raises ValueError: If the plan has rows whose setpoints cross each other.
    """
    from accim.sim.ems.hook_arguments import hook_arguments

    if len(df) == 0:
        return
    for pair, kept_names, parameters_type in _SETPOINT_PAIRS:
        columns = [name for name in pair if name in getattr(df, 'columns', ())]
        if not columns:
            continue
        kept = [values for values in (hook_arguments(building) for building in buildings) if values]

        def limit(name, kept_name, of):
            if name in columns:
                return df[name].astype(float)
            values = [float(item[kept_name]) for item in kept if item.get(kept_name) is not None]
            return of(values) if values else None

        # The highest heating setpoint and the lowest cooling setpoint that the models keep, when they are not columns
        heating, cooling = limit(pair[0], kept_names[0], max), limit(pair[1], kept_names[1], min)
        if heating is None or cooling is None:
            continue
        crossed = df[heating >= cooling]
        if len(crossed) > 0:
            shown = crossed[columns].head(5).to_dict('records')
            raise ValueError(f'{len(crossed)} of the {len(df)} rows of the plan have a heating setpoint of '
                             f'{_SETPOINTS_OF[parameters_type]} that is '
                             f'not lower than the cooling one ({pair[0]} and {pair[1]}'
                             + ('' if len(columns) == 2 else '; the one that is not a column is that of the models')
                             + f'), for instance {shown}: their simulations would fail. Remove them from the plan '
                               f'(parameters_values_df), as sampling_full_set() does with the full sets.')
