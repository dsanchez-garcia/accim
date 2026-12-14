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

"""Helpers to modify the arguments of the setpoints of the standard effective temperature (SET).

The setpoints of the SET (:func:`accim.sim.comfort_hooks.apply_set_setpoints`) and those of comfort standard 24, INT
Sun2026 SET (:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`), are set by a hook of the backend of the Python
API of EnergyPlus, whose arguments the model keeps (since accim 1.2.0, :mod:`accim.sim.ems.hook_arguments`). These
functions change one of those arguments in the model, with :func:`accim.sim.comfort_hooks.modify_set_setpoints`, so
that the hook that is made from the model for its simulation has it
(:func:`accim.sim.energyplus_api.run_kept_hook_simulation`). In the models with the fallback of the EMS (those of
either function prepared with ``ems_fallback=True``), they also write again the programs of the feedback, which
EnergyPlus runs.

They change one argument at a time, so they do not check that the heating setpoint of the SET is lower than the
cooling one (the values of two parameters can cross each other on the way): the hook checks it when it is made, before
the simulation. The setpoints given by their midpoint and the width of their band (``modify_set_midpoint`` and
``modify_set_band``) cannot cross each other, whatever the values of both are.

Usage
-----
Use these helpers as BESOS parameter modifiers when building parametric or
optimisation problems with the parameters types ``'set setpoints'`` and
``'sun2026 setpoints'``.

Examples
--------
modify_set_cooling_setpoint(idf, 27)
modify_set_midpoint(idf, 24)
modify_set_band(idf, 6)
modify_set_clo(idf, 0.7)
modify_tsv_limit(idf, 0.7)
"""

import besos

__all__ = [
    'modify_ems_relaxation',
    'modify_ems_slope',
    'modify_set_air_speed',
    'modify_set_air_speed_heating',
    'modify_set_band',
    'modify_set_clo',
    'modify_set_cooling_setpoint',
    'modify_set_heating_setpoint',
    'modify_set_met',
    'modify_set_midpoint',
    'modify_set_offset',
    'modify_tsv_limit',
]


def _modify(idf, argument: str, value) -> None:
    """Change an argument of the setpoints of the SET that the model keeps (a number: those of numpy, as the plans of
    the simulations have them, are made numbers of Python)."""
    from accim.sim.comfort_hooks import modify_set_setpoints

    item = getattr(value, 'item', None)
    if callable(item):
        value = item()
    modify_set_setpoints(idf, check=False, **{argument: value})


def modify_set_cooling_setpoint(idf: besos.IDF_class, value: float):
    """Set the cooling setpoint of the SET (``set_cooling_setpoint`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``).
    value : float
        The cooling setpoint of the SET (°C), higher than the heating one when the model is simulated.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_cooling_setpoint`` of the parameters type ``'set setpoints'``.

    Examples
    --------
    modify_set_cooling_setpoint(idf, 27)
    """
    _modify(idf, 'set_cooling_setpoint', value)


def modify_set_heating_setpoint(idf: besos.IDF_class, value: float):
    """Set the heating setpoint of the SET (``set_heating_setpoint`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``).
    value : float
        The heating setpoint of the SET (°C), lower than the cooling one when the model is simulated.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_heating_setpoint`` of the parameters type ``'set setpoints'``.

    Examples
    --------
    modify_set_heating_setpoint(idf, 21)
    """
    _modify(idf, 'set_heating_setpoint', value)


def modify_set_midpoint(idf: besos.IDF_class, value: float):
    """Set the midpoint of the setpoints of the SET (``set_midpoint`` of
    :func:`accim.sim.comfort_hooks.modify_set_setpoints`): the heating setpoint of the SET is then the midpoint minus
    half the width of their band, and the cooling one the midpoint plus it.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``).
    value : float
        The midpoint of the setpoints of the SET (°C of SET). The width of the band is that of ``set_band``, or that
        of the setpoints of the model if it was not given.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_midpoint`` of the parameters type ``'set setpoints'``, with
    ``set_band`` or alone, instead of ``set_cooling_setpoint`` and ``set_heating_setpoint``: the setpoints cannot
    cross each other.

    Examples
    --------
    modify_set_midpoint(idf, 24)
    """
    _modify(idf, 'set_midpoint', value)


def modify_set_band(idf: besos.IDF_class, value: float):
    """Set the width of the band of the setpoints of the SET (``set_band`` of
    :func:`accim.sim.comfort_hooks.modify_set_setpoints`): the heating setpoint of the SET is then their midpoint
    minus half the width, and the cooling one the midpoint plus it.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``).
    value : float
        The width of the band (K of SET, greater than 0). The midpoint is that of ``set_midpoint``, or that of the
        setpoints of the model if it was not given.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_band`` of the parameters type ``'set setpoints'``, with
    ``set_midpoint`` or alone, instead of ``set_cooling_setpoint`` and ``set_heating_setpoint``: the setpoints cannot
    cross each other.

    Examples
    --------
    modify_set_band(idf, 6)
    """
    _modify(idf, 'set_band', value)


def modify_set_met(idf: besos.IDF_class, value: float):
    """Set the metabolic rate of the occupants of the setpoints of the SET (``met`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``), prepared with a metabolic rate (not with that
        of the People objects, ``met=None``: change their activity level schedules then).
    value : float
        The metabolic rate (met). The posture that was not given (``position=None``) is that of the new value:
        sitting with 1.2 met or less, and standing above it.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_met`` of the parameters type ``'set setpoints'``.

    Examples
    --------
    modify_set_met(idf, 1.2)
    """
    _modify(idf, 'met', value)


def modify_set_clo(idf: besos.IDF_class, value: float):
    """Set the clothing insulation of the occupants of the setpoints of the SET (``clo`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``), prepared with a clothing insulation (not with
        that of the People objects, ``clo=None``: change their clothing insulation schedules then).
    value : float
        The clothing insulation (clo).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_clo`` of the parameters type ``'set setpoints'``.

    Examples
    --------
    modify_set_clo(idf, 0.7)
    """
    _modify(idf, 'clo', value)


def modify_set_air_speed(idf: besos.IDF_class, value: float):
    """Set the air speed of the setpoints of the SET (``air_speed`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``), prepared with an air speed (not with that of
        the People objects, ``air_speed=None``: change their air velocity schedules then).
    value : float
        The air speed (m/s). The SET of pythermalcomfort takes it as at least 0.1 m/s, and the setpoints do not change
        below about 0.16 m/s at 1.1 met (see :class:`accim.sim.comfort_hooks.SetSetpointHook`).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_air_speed`` of the parameters type ``'set setpoints'``.

    Examples
    --------
    modify_set_air_speed(idf, 0.6)
    """
    _modify(idf, 'air_speed', value)


def modify_set_air_speed_heating(idf: besos.IDF_class, value: float):
    """Set the air speed of the heating setpoint of the SET (``air_speed_heating`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints` and ``apply_sun2026_setpoints``), for the fans that the
    occupants control.

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``) or of comfort standard 24 (``'sun2026
        setpoints'``), without the fallback of the EMS, which cannot take it.
    value : float
        The air speed of the heating setpoint (m/s; 0.1 for still air). The air speed of the cooling setpoint is then
        that of the fans, which the occupants have only when they need it.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_air_speed_heating`` of the parameters types ``'set setpoints'`` and
    ``'sun2026 setpoints'``.

    Examples
    --------
    modify_set_air_speed_heating(idf, 0.1)
    """
    _modify(idf, 'air_speed_heating', value)


def modify_tsv_limit(idf: besos.IDF_class, value: float):
    """Set the half-width of the band of TSV of comfort standard 24 (``tsv_limit`` of
    :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of comfort standard 24 (``'sun2026 setpoints'``).
    value : float
        0.5 (the band of Sun, Brager & Schiavon, 2026), or 0.7 or 1.0 (a linear extrapolation of their model, with a
        warning). With comfort mode 1, the setpoints of the SET are the limits of the band; with comfort mode 2, the
        band is that of the hours within it only.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``tsv_limit`` of the parameters type ``'sun2026 setpoints'``.

    Examples
    --------
    modify_tsv_limit(idf, 0.7)
    """
    _modify(idf, 'tsv_limit', value)


def modify_set_offset(idf: besos.IDF_class, value: float):
    """Set the offset of the setpoints of the SET from the neutral SET of comfort standard 24 (``set_offset`` of
    :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of comfort standard 24 (``'sun2026 setpoints'``) in comfort mode 2 ('SET neutral
        +/- offset').
    value : float
        The offset (K of SET, greater than 0): the setpoints of the SET are 23.6 °C minus and plus it.

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``set_offset`` of the parameters type ``'sun2026 setpoints'``.

    Examples
    --------
    modify_set_offset(idf, 3)
    """
    _modify(idf, 'set_offset', value)


def modify_ems_relaxation(idf: besos.IDF_class, value: float):
    """Set the relaxation of the fallback of the EMS of the setpoints of the SET (``ems_relaxation`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints` and ``apply_sun2026_setpoints``).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``) or of comfort standard 24 (``'sun2026
        setpoints'``) and the fallback of the EMS (``ems_fallback=True``).
    value : float
        The fraction of the way to its estimate that each setpoint goes in each timestep (greater than 0, and 1 at
        most).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``ems_relaxation`` of the parameters types ``'set setpoints'`` and
    ``'sun2026 setpoints'``.

    Examples
    --------
    modify_ems_relaxation(idf, 0.5)
    """
    _modify(idf, 'ems_relaxation', value)


def modify_ems_slope(idf: besos.IDF_class, value: float):
    """Set the slope of the fallback of the EMS of the setpoints of the SET (``ems_slope`` of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints` and ``apply_sun2026_setpoints``).

    Parameters
    ----------
    idf : besos.IDF_class
        IDF object with the setpoints of the SET (``'set setpoints'``) or of comfort standard 24 (``'sun2026
        setpoints'``) and the fallback of the EMS (``ems_fallback=True``).
    value : float
        The growth of the SET per K of operative temperature with which the setpoints are estimated (K/K, greater than
        0).

    Returns
    -------
    None
        The IDF is modified in place.

    Usage
    -----
    Use as the modifier of the parameter ``ems_slope`` of the parameters types ``'set setpoints'`` and
    ``'sun2026 setpoints'``.

    Examples
    --------
    modify_ems_slope(idf, 1.0)
    """
    _modify(idf, 'ems_slope', value)
