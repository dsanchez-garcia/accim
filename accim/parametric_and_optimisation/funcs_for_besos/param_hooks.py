# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García

# accim is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# any later version.

# accim is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Helpers to modify the arguments of the setpoints of the hooks of the ATHB and of the PMV.

The setpoints of the adaptive thermal heat balance (ATHB, :func:`accim.sim.comfort_hooks.apply_athb_setpoints`) and
those of the PMV of Fanger as temperature setpoints (:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`) are set
by a hook of the backend of the Python API of EnergyPlus, whose arguments the model keeps (since accim 1.2.0,
:mod:`accim.sim.ems.hook_arguments`), as those of the setpoints of the SET
(:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_set`). These functions change one of those arguments in
the model, with :func:`accim.sim.comfort_hooks.modify_athb_setpoints` and
:func:`accim.sim.comfort_hooks.modify_pmv_hook_setpoints`, so that the hook that is made from the model for its
simulation has it (:func:`accim.sim.energyplus_api.run_kept_hook_simulation`).

They change one argument at a time, so they do not check that the heating setpoint is lower than the cooling one (the
values of two parameters can cross each other on the way): the hook checks it when it is made, before the simulation.

The names of the parameters of the PMV of the hook begin with ``pmv_hook_``: ``pmv_cooling_setpoint`` and
``pmv_heating_setpoint`` are the parameters of the Fanger thermostats of the parameters types ``'apmv setpoints'`` and
``'epmv setpoints'`` (:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_apmv`), which are other setpoints
(the PMV that EnergyPlus calculates, not temperatures).

Usage
-----
Use these helpers as BESOS parameter modifiers when building parametric or
optimisation problems with the parameters types ``'athb setpoints'`` and
``'pmv hook setpoints'``.

Examples
--------
modify_athb_cooling_setpoint(idf, 0.5)
modify_athb_clo(idf, 0.7)
modify_pmv_hook_heating_setpoint(idf, -0.5)
modify_pmv_hook_met(idf, 1.2)
"""

import besos

__all__ = [
    'modify_athb_air_speed',
    'modify_athb_clo',
    'modify_athb_cooling_setpoint',
    'modify_athb_heating_setpoint',
    'modify_athb_met',
    'modify_pmv_hook_air_speed',
    'modify_pmv_hook_clo',
    'modify_pmv_hook_cooling_setpoint',
    'modify_pmv_hook_heating_setpoint',
    'modify_pmv_hook_met',
]


def _number(value):
    """A value of a plan as a number of Python (those of numpy, as the plans of the simulations have them)."""
    item = getattr(value, 'item', None)
    return item() if callable(item) else value


def _modify_athb(idf, argument: str, value) -> None:
    """Change an argument of the setpoints of the ATHB that the model keeps."""
    from accim.sim.comfort_hooks import modify_athb_setpoints

    modify_athb_setpoints(idf, check=False, **{argument: _number(value)})


def _modify_pmv_hook(idf, argument: str, value) -> None:
    """Change an argument of the setpoints of the PMV of the hook that the model keeps."""
    from accim.sim.comfort_hooks import modify_pmv_hook_setpoints

    modify_pmv_hook_setpoints(idf, check=False, **{argument: _number(value)})


def modify_athb_cooling_setpoint(idf: besos.IDF_class, value: float):
    """Set the cooling setpoint of the ATHB (``athb_cooling_setpoint`` of
    :func:`accim.sim.comfort_hooks.apply_athb_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the ATHB (``'athb setpoints'``).
    value : float
        The cooling setpoint of the ATHB_PMV, higher than the heating one when the model is simulated.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``athb_cooling_setpoint`` of the parameters type ``'athb setpoints'``.

    Examples
    --------
    modify_athb_cooling_setpoint(idf, 0.5)
    """
    _modify_athb(idf, 'athb_cooling_setpoint', value)


def modify_athb_heating_setpoint(idf: besos.IDF_class, value: float):
    """Set the heating setpoint of the ATHB (``athb_heating_setpoint`` of
    :func:`accim.sim.comfort_hooks.apply_athb_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the ATHB (``'athb setpoints'``).
    value : float
        The heating setpoint of the ATHB_PMV, lower than the cooling one when the model is simulated.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``athb_heating_setpoint`` of the parameters type ``'athb setpoints'``.

    Examples
    --------
    modify_athb_heating_setpoint(idf, -0.5)
    """
    _modify_athb(idf, 'athb_heating_setpoint', value)


def modify_athb_met(idf: besos.IDF_class, value: float):
    """Set the metabolic rate of the occupants of the setpoints of the ATHB (``met`` of
    :func:`accim.sim.comfort_hooks.apply_athb_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the ATHB (``'athb setpoints'``), prepared with a metabolic rate (not with
        that of the People objects, ``met=None``: change their activity level schedules then).
    value : float
        The metabolic rate (met), without the adaptation, greater than 0.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``athb_met`` of the parameters type ``'athb setpoints'``.

    Examples
    --------
    modify_athb_met(idf, 1.2)
    """
    _modify_athb(idf, 'met', value)


def modify_athb_air_speed(idf: besos.IDF_class, value: float):
    """Set the relative air speed of the setpoints of the ATHB (``air_speed`` of
    :func:`accim.sim.comfort_hooks.apply_athb_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the ATHB (``'athb setpoints'``), prepared with an air speed (not with that of
        the People objects, ``air_speed=None``: change their air velocity schedules then).
    value : float
        The relative air speed (m/s; see :class:`accim.sim.comfort_hooks.AthbSetpointHook`).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``athb_air_speed`` of the parameters type ``'athb setpoints'``.

    Examples
    --------
    modify_athb_air_speed(idf, 0.3)
    """
    _modify_athb(idf, 'air_speed', value)


def modify_athb_clo(idf: besos.IDF_class, value):
    """Set the clothing insulation of the setpoints of the ATHB (``clo`` of
    :func:`accim.sim.comfort_hooks.apply_athb_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the ATHB (``'athb setpoints'``).
    value : float or str
        The clothing insulation (clo), without the behavioural adaptation of the ATHB. The values of the parameter
        ``athb_clo`` of a study are numbers (``set_parameters`` makes numbers of the values of all the parameters);
        ``'adaptive'``, the clothing insulation of that adaptation, can only be given when this function is called by
        itself (to compare it with a clothing insulation in a study, simulate a model prepared with ``'adaptive'``,
        the default, in a study without this parameter).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``athb_clo`` of the parameters type ``'athb setpoints'``.

    Examples
    --------
    modify_athb_clo(idf, 0.7)
    """
    _modify_athb(idf, 'clo', value)


def modify_pmv_hook_cooling_setpoint(idf: besos.IDF_class, value: float):
    """Set the cooling setpoint of the PMV of the hook (``pmv_cooling_setpoint`` of
    :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the PMV of the hook (``'pmv hook setpoints'``).
    value : float
        The cooling setpoint of the PMV, higher than the heating one when the model is simulated.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``pmv_hook_cooling_setpoint`` of the parameters type
    ``'pmv hook setpoints'``.

    Examples
    --------
    modify_pmv_hook_cooling_setpoint(idf, 0.5)
    """
    _modify_pmv_hook(idf, 'pmv_cooling_setpoint', value)


def modify_pmv_hook_heating_setpoint(idf: besos.IDF_class, value: float):
    """Set the heating setpoint of the PMV of the hook (``pmv_heating_setpoint`` of
    :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the PMV of the hook (``'pmv hook setpoints'``).
    value : float
        The heating setpoint of the PMV, lower than the cooling one when the model is simulated.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``pmv_hook_heating_setpoint`` of the parameters type
    ``'pmv hook setpoints'``.

    Examples
    --------
    modify_pmv_hook_heating_setpoint(idf, -0.5)
    """
    _modify_pmv_hook(idf, 'pmv_heating_setpoint', value)


def modify_pmv_hook_met(idf: besos.IDF_class, value: float):
    """Set the metabolic rate of the occupants of the setpoints of the PMV of the hook (``met`` of
    :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the PMV of the hook (``'pmv hook setpoints'``), prepared with a metabolic rate
        (not with that of the People objects, ``met=None``, the default: change their activity level schedules then).
    value : float
        The metabolic rate (met).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``pmv_hook_met`` of the parameters type ``'pmv hook setpoints'``.

    Examples
    --------
    modify_pmv_hook_met(idf, 1.2)
    """
    _modify_pmv_hook(idf, 'met', value)


def modify_pmv_hook_clo(idf: besos.IDF_class, value: float):
    """Set the clothing insulation of the occupants of the setpoints of the PMV of the hook (``clo`` of
    :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the PMV of the hook (``'pmv hook setpoints'``), prepared with a clothing
        insulation (not with that of the People objects, ``clo=None``, the default: change their clothing insulation
        schedules then).
    value : float
        The clothing insulation (clo).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``pmv_hook_clo`` of the parameters type ``'pmv hook setpoints'``.

    Examples
    --------
    modify_pmv_hook_clo(idf, 0.7)
    """
    _modify_pmv_hook(idf, 'clo', value)


def modify_pmv_hook_air_speed(idf: besos.IDF_class, value: float):
    """Set the air speed of the setpoints of the PMV of the hook (``air_speed`` of
    :func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the PMV of the hook (``'pmv hook setpoints'``), prepared with an air speed
        (not with that of the People objects, ``air_speed=None``, the default: change their air velocity schedules
        then).
    value : float
        The air speed of the zone (m/s): the hook adds that of the activity, unless the model was prepared with
        ``relative_air_speed=False``.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``pmv_hook_air_speed`` of the parameters type ``'pmv hook setpoints'``.

    Examples
    --------
    modify_pmv_hook_air_speed(idf, 0.3)
    """
    _modify_pmv_hook(idf, 'air_speed', value)
