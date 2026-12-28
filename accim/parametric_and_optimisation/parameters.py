# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2025 Daniel Sánchez-García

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

"""Utilities for defining ACCIM/BESOS parametric inputs.

This module exposes factory helpers and OO wrappers to build parameter
specifications and to apply parameter values directly to IDF objects.

Usage
-----
Typical workflows are:
1. Build BESOS parameters with :func:`accis_parameter`.
2. Inspect available parameter names with ``get_available_*`` helpers.
3. Apply one parameter directly to an IDF with wrapper classes.

Examples
--------
p = accis_parameter("comfort_standard", [1, 2, 3])
p.name
'comfort_standard'
ComfStand().modify(idf, 1)
"""

from accim._deprecation import deprecated_alias
from accim.parametric_and_optimisation.funcs_for_besos import param_accis, param_apmv, param_hooks, param_set
import accim.parametric_and_optimisation.params_dicts as params_dicts
from accim.parametric_and_optimisation.utils import descriptor_has_options


def accis_parameter(parameter_name, values):
    """Build one BESOS parameter descriptor from an ACCIM parameter name.

    Parameters
    ----------
    parameter_name : str
        Name of the parameter to map. Matching is case-insensitive and must
        exist in ``params_dicts.all_params``, or be a coefficient of a regime
        of the custom model, ``custom_regime_<regime>_<field>`` (see
        :func:`custom_regime_parameters`).
    values : sequence
        Parameter domain definition. If it has categorical options,
        ``CategoryParameter`` is used; otherwise, ``RangeParameter`` is used
        with ``values[0]`` and ``values[1]``.

    Returns
    -------
    besos.parameters.Parameter
        Configured BESOS parameter object ready to be passed to an
        ``EPProblem`` input list.

    Usage
    -----
    Use this helper when defining parametric or optimisation problems through
    BESOS.

    Examples
    --------
    p = accis_parameter("comfort_standard", [1, 2, 3])
    p.name
    'comfort_standard'
    q = accis_parameter("custom_slope", (0.0, 0.7))
    q.name
    'custom_slope'
    """
    desc_has_options = descriptor_has_options(values)

    name = params_dicts.resolve_parameter_name(parameter_name)
    regime = params_dicts.custom_regime_parameter(name)
    if regime is not None:
        # A coefficient of a regime of the custom model (custom_regime_<regime>_<field>)
        name = f'custom_regime_{regime[0]}_{regime[1]}'
        modifier = params_dicts.custom_regime_modifier(name)
    elif name not in params_dicts.all_params:
        raise KeyError(f'The parameter {parameter_name!r} does not exist. '
                       f'You need to choose one of the following list: {list(params_dicts.all_params)}')
    else:
        modifier = params_dicts.all_params[name]

    from besos.parameters import Parameter, GenericSelector, CategoryParameter, RangeParameter
    import accim.parametric_and_optimisation.funcs_for_besos.param_accis as bf
    import numpy as np

    if desc_has_options:
        parameter = Parameter(
            # NOTE: 'name' is intentionally NOT passed here: it's already set on
            # the value_descriptors below. Passing it in both places triggers a
            # spurious "This parameter's descriptor is already named ..." UserWarning
            # from besos (harmless, since both names are identical, but noisy).
            # selector=GenericSelector(set=change_adaptive_coeff),
            selector=GenericSelector(set=modifier),
            # value_descriptors=RangeParameter(name='custom_slope', min_val=0, max_val=0.7),
            value_descriptors=CategoryParameter(
                name=name,
                options=values
            ),
        ),
    else:
        parameter = Parameter(
            # NOTE: see comment above; 'name' is set via value_descriptors only.
            # selector=GenericSelector(set=change_adaptive_coeff),
            selector=GenericSelector(set=modifier),
            # value_descriptors=RangeParameter(name='custom_slope', min_val=0, max_val=0.7),
            value_descriptors=RangeParameter(
                name=name,
                min_val=values[0],
                max_val=values[1],
            ),
        ),

    return parameter[0]

def get_available_params_accim_predef_models():
    """List available ACCIM predefined-model parameter names.

    Returns
    -------
    list[str]
        Parameter names available for predefined ACCIM models.

    Usage
    -----
    Call this helper to validate user input before creating descriptors with
    :func:`accis_parameter`.

    Examples
    --------
    >>> names = get_available_params_accim_predef_models()
    >>> 'comfort_standard' in names
    True
    """
    param_dict = [k for k in params_dicts.accim_predef_model_params.keys()]
    return param_dict


def get_available_params_accim_custom_models():
    """List available ACCIM custom-model parameter names.

    Returns
    -------
    list[str]
        Parameter names available for custom ACCIM models.

    Usage
    -----
    Use this list to restrict UI/API inputs to valid custom-model parameters.

    Examples
    --------
    >>> names = get_available_params_accim_custom_models()
    >>> 'custom_slope' in names
    True
    """
    param_dict = [k for k in params_dicts.accim_custom_model_params.keys()]
    return param_dict


def get_available_params_apmv_setpoints():
    """List available APMV setpoint parameter names.

    Returns
    -------
    list[str]
        Parameter names that control APMV setpoints: also the inputs of the PMV of the occupants and, since 2026-12-24,
        the mixed mode of the setpoints based on the PMV (``params_dicts.pmv_mixed_mode_params``: ``pmv_mixed_mode``,
        ``pmv_max_wind_speed``, ``pmv_changeover_temp_diff``...).

    Usage
    -----
    Use this helper before building APMV-oriented parameter sweeps.

    Examples
    --------
    >>> names = get_available_params_apmv_setpoints()
    >>> 'pmv_setpoint' in names
    True
    """
    param_dict = [k for k in params_dicts.apmv_setpoints_params.keys()]
    return param_dict


def get_available_params_epmv_setpoints():
    """List available ePMV setpoint parameter names.

    Returns
    -------
    list[str]
        Parameter names that control the ePMV setpoints (the parameters type ``'epmv setpoints'``): also the inputs of
        the PMV of the occupants and, since 2026-12-24, the mixed mode of the setpoints based on the PMV
        (``params_dicts.pmv_mixed_mode_params``: ``pmv_mixed_mode``, ``pmv_max_wind_speed``,
        ``pmv_changeover_temp_diff``...).

    Usage
    -----
    Use this helper before building ePMV-oriented parameter sweeps.

    Examples
    --------
    >>> names = get_available_params_epmv_setpoints()
    >>> 'expectancy_factor' in names
    True
    """
    param_dict = [k for k in params_dicts.epmv_setpoints_params.keys()]
    return param_dict


def get_available_params_set_setpoints():
    """List available parameter names of the setpoints of the SET.

    Returns
    -------
    list[str]
        Parameter names of the setpoints of the standard effective temperature (the parameters type
        ``'set setpoints'``, accim 1.2.0): the setpoints of the SET (by themselves, or by their midpoint and the
        width of their band), the metabolic rate, clothing insulation and air speeds of their occupants (the
        numbers that the models keep, or the schedules of the People objects, ``params_dicts.people_inputs_params``),
        the relaxation and the slope of the fallback of the EMS,
        and the parameters of the ACCIS that act on the setpoints of a hook (``params_dicts.hook_accis_params``).

    Usage
    -----
    Use this helper before building parameter sweeps of the setpoints of the SET.

    Examples
    --------
    >>> names = get_available_params_set_setpoints()
    >>> 'set_cooling_setpoint' in names
    True
    """
    param_dict = [k for k in params_dicts.set_setpoints_params.keys()]
    return param_dict


def get_available_params_sun2026_setpoints():
    """List available parameter names of the setpoints of comfort standard 24, INT Sun2026 SET.

    Returns
    -------
    list[str]
        Parameter names of the setpoints of the causal SET model of Sun, Brager & Schiavon (2026) (the parameters type
        ``'sun2026 setpoints'``, accim 1.2.0): the half-width of the band of TSV, the offset from the neutral SET, the
        air speed of the heating setpoint, the relaxation and the slope of the fallback of the EMS, the schedules of
        the People objects, from which its hook reads the occupants (``params_dicts.people_inputs_params``), and the
        parameters of the ACCIS that act on the setpoints of a hook (``params_dicts.hook_accis_params``).

    Usage
    -----
    Use this helper before building parameter sweeps of comfort standard 24.

    Examples
    --------
    >>> names = get_available_params_sun2026_setpoints()
    >>> 'tsv_limit' in names
    True
    """
    param_dict = [k for k in params_dicts.sun2026_setpoints_params.keys()]
    return param_dict


def get_available_params_athb_setpoints():
    """List available parameter names of the setpoints of the ATHB.

    Returns
    -------
    list[str]
        Parameter names of the setpoints of the adaptive thermal heat balance (the parameters type
        ``'athb setpoints'``, accim 1.2.0): the setpoints of the ATHB_PMV, the metabolic rate, relative air speed and
        clothing insulation of their occupants (the numbers that the models keep, or the activity level and air
        velocity schedules of the People objects, those of ``params_dicts.people_inputs_params`` that are not of the
        clothing insulation), and the parameters of the ACCIS that act on the setpoints of a hook
        (``params_dicts.hook_accis_params``).

    Usage
    -----
    Use this helper before building parameter sweeps of the setpoints of the ATHB.

    Examples
    --------
    >>> names = get_available_params_athb_setpoints()
    >>> 'athb_cooling_setpoint' in names
    True
    """
    param_dict = [k for k in params_dicts.athb_setpoints_params.keys()]
    return param_dict


def get_available_params_pmv_hook_setpoints():
    """List available parameter names of the setpoints of the PMV of the hook.

    Returns
    -------
    list[str]
        Parameter names of the PMV of Fanger as temperature setpoints (the parameters type ``'pmv hook setpoints'``,
        accim 1.2.0): the setpoints of the PMV, the metabolic rate, clothing insulation and air speed of their
        occupants (the numbers that the models keep, or the schedules of the People objects,
        ``params_dicts.people_inputs_params``), and the parameters of the ACCIS that act on the setpoints of a hook
        (``params_dicts.hook_accis_params``). Those of the Fanger thermostats are the parameters of
        ``'apmv setpoints'`` and ``'epmv setpoints'``.

    Usage
    -----
    Use this helper before building parameter sweeps of the setpoints of the PMV of the hook.

    Examples
    --------
    >>> names = get_available_params_pmv_hook_setpoints()
    >>> 'pmv_hook_cooling_setpoint' in names
    True
    """
    param_dict = [k for k in params_dicts.pmv_hook_setpoints_params.keys()]
    return param_dict


class Parameter:
    """Legacy OO wrapper that resolves one ACCIS parameter by name.

    The class stores the canonical parameter name and exposes ``modify`` to
    apply a value to an IDF.

    Usage
    -----
    Instantiate with a supported parameter name and call :meth:`modify`.

    Examples
    --------
    p = Parameter('comfort_standard')
    p.modify(idf, 1)
    """

    def __init__(self, parameter):
        """Initialize the parameter wrapper.

        Parameters
        ----------
        parameter : str
            Requested parameter name (case-insensitive): one of the parameters of the accim predefined and custom
            models, or its name in accim 0.x (``ComfStand``...), with a DeprecationWarning.

        Returns
        -------
        None
            Stores the canonical name in ``self.name``.

        Usage
        -----
        Construct once and reuse across multiple IDFs if needed.

        Examples
        --------
        p = Parameter('Comfort_Standard')
        p.name
        'comfort_standard'
        """
        parameters_accis = {**params_dicts.accim_predef_model_params, **params_dicts.accim_custom_model_params}
        name = params_dicts.resolve_parameter_name(parameter)
        if name not in parameters_accis:
            raise KeyError(f'The parameter {parameter!r} does not exist. '
                           f'You need to choose one of the following list: {list(parameters_accis)}')
        self.name = name

    def modify(self, idf, value):
        """Apply the configured parameter value into an IDF.

        Parameters
        ----------
        idf : besos.IDF_class
            Target eppy/BESOS IDF instance.
        value : Any
            Value to be passed to ACCIS modifier functions.

        Returns
        -------
        None
            Modifies the ``idf`` object in place.

        Usage
        -----
        Use this legacy wrapper when a parameter is selected dynamically as a
        string.

        Examples
        --------
        p = Parameter('comfort_standard')
        p.modify(idf, 1)
        """
        params_dicts.all_params[self.name](idf, value)


# Add class/method docstrings for every ACCIS wrapper class below
# (ComfStand ... MultiplierVOF), each including:
# - class purpose + usage + example
# - __init__ usage + example
# - modify argument docs (idf, value) + usage + example
# Keep behavior unchanged.

class ComfStand:
    """OO wrapper for the ACCIS parameter ``comfort_standard`` (``ComfStand`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ComfStand()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ComfStand().name
        'comfort_standard'
        """
        self.name = 'comfort_standard'

    def modify(self, idf, value):
        """Apply parameter ``comfort_standard`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_ComfStand``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ComfStand().modify(idf, 1)
        """
        param_accis.modify_ComfStand(idf, value)

class CustAST_ACSTaul:
    """OO wrapper for the ACCIS parameter ``custom_cooling_upper_limit`` (``CustAST_ACSTaul`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_ACSTaul()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_ACSTaul().name
        'custom_cooling_upper_limit'
        """
        self.name = 'custom_cooling_upper_limit'

    def modify(self, idf, value):
        """Apply parameter ``custom_cooling_upper_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_ACSTaul``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_ACSTaul().modify(idf, 1)
        """
        param_accis.modify_CustAST_ACSTaul(idf, value)

class CustAST_ACSTall:
    """OO wrapper for the ACCIS parameter ``custom_cooling_lower_limit`` (``CustAST_ACSTall`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_ACSTall()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_ACSTall().name
        'custom_cooling_lower_limit'
        """
        self.name = 'custom_cooling_lower_limit'

    def modify(self, idf, value):
        """Apply parameter ``custom_cooling_lower_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_ACSTall``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_ACSTall().modify(idf, 1)
        """
        param_accis.modify_CustAST_ACSTall(idf, value)

class CustAST_AHSTaul:
    """OO wrapper for the ACCIS parameter ``custom_heating_upper_limit`` (``CustAST_AHSTaul`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_AHSTaul()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_AHSTaul().name
        'custom_heating_upper_limit'
        """
        self.name = 'custom_heating_upper_limit'

    def modify(self, idf, value):
        """Apply parameter ``custom_heating_upper_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_AHSTaul``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_AHSTaul().modify(idf, 1)
        """
        param_accis.modify_CustAST_AHSTaul(idf, value)

class CustAST_AHSTall:
    """OO wrapper for the ACCIS parameter ``custom_heating_lower_limit`` (``CustAST_AHSTall`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_AHSTall()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_AHSTall().name
        'custom_heating_lower_limit'
        """
        self.name = 'custom_heating_lower_limit'

    def modify(self, idf, value):
        """Apply parameter ``custom_heating_lower_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_AHSTall``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_AHSTall().modify(idf, 1)
        """
        param_accis.modify_CustAST_AHSTall(idf, value)

class CustAST_ASTaul:
    """OO wrapper for the ACCIS parameter ``custom_upper_limit`` (``CustAST_ASTaul`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_ASTaul()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_ASTaul().name
        'custom_upper_limit'
        """
        self.name = 'custom_upper_limit'

    def modify(self, idf, value):
        """Apply parameter ``custom_upper_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_ASTaul``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_ASTaul().modify(idf, 1)
        """
        param_accis.modify_CustAST_ASTaul(idf, value)

class CustAST_ASTall:
    """OO wrapper for the ACCIS parameter ``custom_lower_limit`` (``CustAST_ASTall`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_ASTall()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_ASTall().name
        'custom_lower_limit'
        """
        self.name = 'custom_lower_limit'

    def modify(self, idf, value):
        """Apply parameter ``custom_lower_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_ASTall``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_ASTall().modify(idf, 1)
        """
        param_accis.modify_CustAST_ASTall(idf, value)

class CustAST_m:
    """OO wrapper for the ACCIS parameter ``custom_slope`` (``CustAST_m`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_m()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_m().name
        'custom_slope'
        """
        self.name = 'custom_slope'

    def modify(self, idf, value):
        """Apply parameter ``custom_slope`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_m``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_m().modify(idf, 1)
        """
        param_accis.modify_CustAST_m(idf, value)

class CustAST_n:
    """OO wrapper for the ACCIS parameter ``custom_intercept`` (``CustAST_n`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_n()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_n().name
        'custom_intercept'
        """
        self.name = 'custom_intercept'

    def modify(self, idf, value):
        """Apply parameter ``custom_intercept`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_n``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_n().modify(idf, 1)
        """
        param_accis.modify_CustAST_n(idf, value)

class CustAST_ACSToffset:
    """OO wrapper for the ACCIS parameter ``custom_cooling_offset`` (``CustAST_ACSToffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_ACSToffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_ACSToffset().name
        'custom_cooling_offset'
        """
        self.name = 'custom_cooling_offset'

    def modify(self, idf, value):
        """Apply parameter ``custom_cooling_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_ACSToffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_ACSToffset().modify(idf, 1)
        """
        param_accis.modify_CustAST_ACSToffset(idf, value)

class CustAST_AHSToffset:
    """OO wrapper for the ACCIS parameter ``custom_heating_offset`` (``CustAST_AHSToffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_AHSToffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_AHSToffset().name
        'custom_heating_offset'
        """
        self.name = 'custom_heating_offset'

    def modify(self, idf, value):
        """Apply parameter ``custom_heating_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_AHSToffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_AHSToffset().modify(idf, 1)
        """
        param_accis.modify_CustAST_AHSToffset(idf, value)

class CustAST_ASToffset:
    """OO wrapper for the ACCIS parameter ``custom_offset`` (``CustAST_ASToffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_ASToffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_ASToffset().name
        'custom_offset'
        """
        self.name = 'custom_offset'

    def modify(self, idf, value):
        """Apply parameter ``custom_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CustAST_ASToffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_ASToffset().modify(idf, 1)
        """
        param_accis.modify_CustAST_ASToffset(idf, value)

class CAT:
    """OO wrapper for the ACCIS parameter ``category`` (``CAT`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CAT()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CAT().name
        'category'
        """
        self.name = 'category'

    def modify(self, idf, value):
        """Apply parameter ``category`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CAT``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CAT().modify(idf, 1)
        """
        param_accis.modify_CAT(idf, value)

class CATcoolOffset:
    """OO wrapper for the ACCIS parameter ``category_cooling_offset`` (``CATcoolOffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CATcoolOffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CATcoolOffset().name
        'category_cooling_offset'
        """
        self.name = 'category_cooling_offset'

    def modify(self, idf, value):
        """Apply parameter ``category_cooling_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CATcoolOffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CATcoolOffset().modify(idf, 1)
        """
        param_accis.modify_CATcoolOffset(idf, value)

class CATheatOffset:
    """OO wrapper for the ACCIS parameter ``category_heating_offset`` (``CATheatOffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CATheatOffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CATheatOffset().name
        'category_heating_offset'
        """
        self.name = 'category_heating_offset'

    def modify(self, idf, value):
        """Apply parameter ``category_heating_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CATheatOffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CATheatOffset().modify(idf, 1)
        """
        param_accis.modify_CATheatOffset(idf, value)

class ComfMod:
    """OO wrapper for the ACCIS parameter ``comfort_mode`` (``ComfMod`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ComfMod()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ComfMod().name
        'comfort_mode'
        """
        self.name = 'comfort_mode'

    def modify(self, idf, value):
        """Apply parameter ``comfort_mode`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_ComfMod``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ComfMod().modify(idf, 1)
        """
        param_accis.modify_ComfMod(idf, value)

class HVACmode:
    """OO wrapper for the ACCIS parameter ``hvac_mode`` (``HVACmode`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = HVACmode()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        HVACmode().name
        'hvac_mode'
        """
        self.name = 'hvac_mode'

    def modify(self, idf, value):
        """Apply parameter ``hvac_mode`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_HVACmode``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        HVACmode().modify(idf, 1)
        """
        param_accis.modify_HVACmode(idf, value)

class VentCtrl:
    """OO wrapper for the ACCIS parameter ``ventilation_control`` (``VentCtrl`` in accim 0.x): 0 to 4, with 4 for the
    automatic opening of the windows (:mod:`accim.sim.ems.auto_opening`), which needs ``mixed_mode_control`` 0 or 1.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = VentCtrl()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        VentCtrl().name
        'ventilation_control'
        """
        self.name = 'ventilation_control'

    def modify(self, idf, value):
        """Apply parameter ``ventilation_control`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_VentCtrl``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        VentCtrl().modify(idf, 1)
        """
        param_accis.modify_VentCtrl(idf, value)

class VSToffset:
    """OO wrapper for the ACCIS parameter ``ventilation_setpoint_offset`` (``VSToffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = VSToffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        VSToffset().name
        'ventilation_setpoint_offset'
        """
        self.name = 'ventilation_setpoint_offset'

    def modify(self, idf, value):
        """Apply parameter ``ventilation_setpoint_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_VSToffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        VSToffset().modify(idf, 1)
        """
        param_accis.modify_VSToffset(idf, value)

class MinOToffset:
    """OO wrapper for the ACCIS parameter ``min_outdoor_temp_offset`` (``MinOToffset`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MinOToffset()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MinOToffset().name
        'min_outdoor_temp_offset'
        """
        self.name = 'min_outdoor_temp_offset'

    def modify(self, idf, value):
        """Apply parameter ``min_outdoor_temp_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_MinOToffset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MinOToffset().modify(idf, 1)
        """
        param_accis.modify_MinOToffset(idf, value)

class MaxWindSpeed:
    """OO wrapper for the ACCIS parameter ``max_wind_speed`` (``MaxWindSpeed`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MaxWindSpeed()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MaxWindSpeed().name
        'max_wind_speed'
        """
        self.name = 'max_wind_speed'

    def modify(self, idf, value):
        """Apply parameter ``max_wind_speed`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_MaxWindSpeed``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MaxWindSpeed().modify(idf, 1)
        """
        param_accis.modify_MaxWindSpeed(idf, value)

class ASTtol:
    """OO wrapper for the ACCIS parameter ``setpoint_tolerance`` (``ASTtol`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ASTtol()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ASTtol().name
        'setpoint_tolerance'
        """
        self.name = 'setpoint_tolerance'

    def modify(self, idf, value):
        """Apply parameter ``setpoint_tolerance`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_ASTtol``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ASTtol().modify(idf, 1)
        """
        param_accis.modify_ASTtol(idf, value)

class CoolSeasonStart:
    """OO wrapper for the ACCIS parameter ``cooling_season_start`` (``CoolSeasonStart`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CoolSeasonStart()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CoolSeasonStart().name
        'cooling_season_start'
        """
        self.name = 'cooling_season_start'

    def modify(self, idf, value):
        """Apply parameter ``cooling_season_start`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CoolSeasonStart``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CoolSeasonStart().modify(idf, 1)
        """
        param_accis.modify_CoolSeasonStart(idf, value)

class CoolSeasonEnd:
    """OO wrapper for the ACCIS parameter ``cooling_season_end`` (``CoolSeasonEnd`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CoolSeasonEnd()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CoolSeasonEnd().name
        'cooling_season_end'
        """
        self.name = 'cooling_season_end'

    def modify(self, idf, value):
        """Apply parameter ``cooling_season_end`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_CoolSeasonEnd``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CoolSeasonEnd().modify(idf, 1)
        """
        param_accis.modify_CoolSeasonEnd(idf, value)

class SetpointAcc:
    """OO wrapper for the ACCIS parameter ``setpoint_accuracy`` (``SetpointAcc`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetpointAcc()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetpointAcc().name
        'setpoint_accuracy'
        """
        self.name = 'setpoint_accuracy'

    def modify(self, idf, value):
        """Apply parameter ``setpoint_accuracy`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_SetpointAcc``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetpointAcc().modify(idf, 1)
        """
        param_accis.modify_SetpointAcc(idf, value)

class MaxTempDiffVOF:
    """OO wrapper for the ACCIS parameter ``opening_factor_max_temp_diff`` (``MaxTempDiffVOF`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MaxTempDiffVOF()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MaxTempDiffVOF().name
        'opening_factor_max_temp_diff'
        """
        self.name = 'opening_factor_max_temp_diff'

    def modify(self, idf, value):
        """Apply parameter ``opening_factor_max_temp_diff`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_MaxTempDiffVOF``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MaxTempDiffVOF().modify(idf, 1)
        """
        param_accis.modify_MaxTempDiffVOF(idf, value)

class MinTempDiffVOF:
    """OO wrapper for the ACCIS parameter ``opening_factor_min_temp_diff`` (``MinTempDiffVOF`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MinTempDiffVOF()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MinTempDiffVOF().name
        'opening_factor_min_temp_diff'
        """
        self.name = 'opening_factor_min_temp_diff'

    def modify(self, idf, value):
        """Apply parameter ``opening_factor_min_temp_diff`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_MinTempDiffVOF``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MinTempDiffVOF().modify(idf, 1)
        """
        param_accis.modify_MinTempDiffVOF(idf, value)

class MultiplierVOF:
    """OO wrapper for the ACCIS parameter ``min_opening_factor`` (``MultiplierVOF`` in accim 0.x).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MultiplierVOF()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MultiplierVOF().name
        'min_opening_factor'
        """
        self.name = 'min_opening_factor'

    def modify(self, idf, value):
        """Apply parameter ``min_opening_factor`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : Any
            Value written by ``param_accis.modify_MultiplierVOF``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MultiplierVOF().modify(idf, 1)
        """
        param_accis.modify_MultiplierVOF(idf, value)


class HeatingSetpointMinimum:
    """OO wrapper for the ACCIS parameter ``heating_setpoint_minimum`` (the input ``AHSTmin``, accim 1.2.0): the
    heating setpoint of all the zones is not lower than the value (°C), whatever the comfort standard and the comfort
    mode are (EN 16798-1:2019 applies in winter the minimums of its Table B.2, ``accim.constants.EN16798_TABLE_B2``).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = HeatingSetpointMinimum()
    p.modify(idf, 20)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        HeatingSetpointMinimum().name
        'heating_setpoint_minimum'
        """
        self.name = 'heating_setpoint_minimum'

    def modify(self, idf, value):
        """Apply parameter ``heating_setpoint_minimum`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The minimum heating setpoint (°C), written by ``param_accis.modify_AHSTmin``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        HeatingSetpointMinimum().modify(idf, 20)
        """
        param_accis.modify_AHSTmin(idf, value)


class CoolingSetpointMaximum:
    """OO wrapper for the ACCIS parameter ``cooling_setpoint_maximum`` (the input ``ACSTmax``, accim 1.2.0): the
    cooling setpoint of all the zones is not higher than the value (°C), whatever the comfort standard and the comfort
    mode are (the maximums of Table B.2 of EN 16798-1:2019, ``accim.constants.EN16798_TABLE_B2``).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CoolingSetpointMaximum()
    p.modify(idf, 26)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CoolingSetpointMaximum().name
        'cooling_setpoint_maximum'
        """
        self.name = 'cooling_setpoint_maximum'

    def modify(self, idf, value):
        """Apply parameter ``cooling_setpoint_maximum`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The maximum cooling setpoint (°C), written by ``param_accis.modify_ACSTmax``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CoolingSetpointMaximum().modify(idf, 26)
        """
        param_accis.modify_ACSTmax(idf, value)


# The names of the development of accim 1.2.0, renamed before its release (decision 8 of block F)
HeatingSetpointFloor = deprecated_alias(HeatingSetpointMinimum, 'parameters.HeatingSetpointFloor',
                                        'parameters.HeatingSetpointMinimum', version='1.2.0')
CoolingSetpointCeiling = deprecated_alias(CoolingSetpointMaximum, 'parameters.CoolingSetpointCeiling',
                                          'parameters.CoolingSetpointMaximum', version='1.2.0')


class StaticHeatingSetpoint:
    """OO wrapper for the ACCIS parameter ``static_heating_setpoint`` (the input ``StaticAHST``, accim 1.2.0): the
    static heating setpoint (°C) of JPN Aqilah 2025 (comfort standard 23) in all the zones, in comfort mode 0 and out
    of the applicability limits in comfort mode 1 (its paper gives no static setpoints: decision D2 of the brief of
    1.2.0, 20 °C by default). It is also that of the zones of INT Sun2026 SET (24, in the output IDFs of AddAccis with
    it) in the timesteps without the setpoints of its hook or of the feedback of the EMS. The other comfort standards
    ignore it (:mod:`accim.sim.ems.static_setpoints`).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = StaticHeatingSetpoint()
    p.modify(idf, 19)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        StaticHeatingSetpoint().name
        'static_heating_setpoint'
        """
        self.name = 'static_heating_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``static_heating_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The static heating setpoint (°C), written by ``param_accis.modify_StaticAHST``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        StaticHeatingSetpoint().modify(idf, 19)
        """
        param_accis.modify_StaticAHST(idf, value)


class StaticCoolingSetpoint:
    """OO wrapper for the ACCIS parameter ``static_cooling_setpoint`` (the input ``StaticACST``, accim 1.2.0): the
    static cooling setpoint (°C) of JPN Aqilah 2025 (comfort standard 23) in all the zones, 28 °C by default, as
    :class:`StaticHeatingSetpoint`.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = StaticCoolingSetpoint()
    p.modify(idf, 27)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        StaticCoolingSetpoint().name
        'static_cooling_setpoint'
        """
        self.name = 'static_cooling_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``static_cooling_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The static cooling setpoint (°C), written by ``param_accis.modify_StaticACST``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        StaticCoolingSetpoint().modify(idf, 27)
        """
        param_accis.modify_StaticACST(idf, value)


# The limiter of the drift of the setpoints (task F2 of block F of accim 1.2.0)

class DriftMode:
    """OO wrapper for the ACCIS parameter ``drift_mode``: the limiter of the drift of the setpoints by the indoor
    thermal history (the input ``DriftMode``, task F2 of block F of accim 1.2.0, :mod:`accim.sim.ems.drift_limiter`) of
    all the zones: 1 ('rate'), 2 ('window') or 0 (none).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = DriftMode()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        DriftMode().name
        'drift_mode'
        """
        self.name = 'drift_mode'

    def modify(self, idf, value):
        """Apply parameter ``drift_mode`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : int
            The code of the mode (or its name), written by ``param_accis.modify_DriftMode``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        DriftMode().modify(idf, 1)
        """
        param_accis.modify_DriftMode(idf, value)


class MaxDriftRate:
    """OO wrapper for the ACCIS parameter ``max_drift_rate``: the largest change of the setpoints from one day to the
    next of the limiter of the drift in the mode 'rate' (the input ``MaxDriftRate``, K/day, greater than 0; 0.5 by
    default) of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MaxDriftRate()
    p.modify(idf, 0.25)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MaxDriftRate().name
        'max_drift_rate'
        """
        self.name = 'max_drift_rate'

    def modify(self, idf, value):
        """Apply parameter ``max_drift_rate`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The rate (K/day), written by ``param_accis.modify_MaxDriftRate``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MaxDriftRate().modify(idf, 0.25)
        """
        param_accis.modify_MaxDriftRate(idf, value)


class AlphaIndoor:
    """OO wrapper for the ACCIS parameter ``alpha_indoor``: the weight of the running mean of the day before of the
    limiter of the drift in the mode 'window' (the input ``AlphaIndoor``, from 0 to 1, 1 excluded; 0.8 by default) of
    all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AlphaIndoor()
    p.modify(idf, 0.9)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AlphaIndoor().name
        'alpha_indoor'
        """
        self.name = 'alpha_indoor'

    def modify(self, idf, value):
        """Apply parameter ``alpha_indoor`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The alpha, written by ``param_accis.modify_AlphaIndoor``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AlphaIndoor().modify(idf, 0.9)
        """
        param_accis.modify_AlphaIndoor(idf, value)


class DeltaCool:
    """OO wrapper for the ACCIS parameter ``delta_cool``: the largest distance of the setpoints above the running mean
    of the operative temperature of the occupied hours of the limiter of the drift in the mode 'window' (the input
    ``DeltaCool``, K, 0 or more; 1.0 by default) of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = DeltaCool()
    p.modify(idf, 1.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        DeltaCool().name
        'delta_cool'
        """
        self.name = 'delta_cool'

    def modify(self, idf, value):
        """Apply parameter ``delta_cool`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The distance (K), written by ``param_accis.modify_DeltaCool``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        DeltaCool().modify(idf, 1.5)
        """
        param_accis.modify_DeltaCool(idf, value)


class DeltaHeat:
    """OO wrapper for the ACCIS parameter ``delta_heat``: the largest distance of the setpoints below the running mean
    of the operative temperature of the occupied hours of the limiter of the drift in the mode 'window' (the input
    ``DeltaHeat``, K, 0 or more; 1.0 by default) of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = DeltaHeat()
    p.modify(idf, 1.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        DeltaHeat().name
        'delta_heat'
        """
        self.name = 'delta_heat'

    def modify(self, idf, value):
        """Apply parameter ``delta_heat`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The distance (K), written by ``param_accis.modify_DeltaHeat``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        DeltaHeat().modify(idf, 1.5)
        """
        param_accis.modify_DeltaHeat(idf, value)


class InitialTRmIn:
    """OO wrapper for the ACCIS parameter ``initial_T_rm_in``: the first running mean of the limiter of the drift in the
    mode 'window' (the input ``InitTrmIn``, °C), with which it is active from the first day, in all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = InitialTRmIn()
    p.modify(idf, 24)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        InitialTRmIn().name
        'initial_T_rm_in'
        """
        self.name = 'initial_T_rm_in'

    def modify(self, idf, value):
        """Apply parameter ``initial_T_rm_in`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of accim 1.0.0 or later.
        value : float
            The running mean (°C), written by ``param_accis.modify_InitTrmIn``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        InitialTRmIn().modify(idf, 24)
        """
        param_accis.modify_InitTrmIn(idf, value)


class ChangeoverTempDiff:
    """OO wrapper for the ACCIS parameter ``changeover_temp_diff``: how much cooler than the ventilation setpoint of a
    zone the outdoor air must be for a changeover from the cooling to the windows to be tried (K, 0 or more; 2 by
    default), of ``mixed_mode_control`` 2, the trial and lock (the input ``ChangeoverTempDiff``), of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ChangeoverTempDiff()
    p.modify(idf, 2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ChangeoverTempDiff().name
        'changeover_temp_diff'
        """
        self.name = 'changeover_temp_diff'

    def modify(self, idf, value):
        """Apply parameter ``changeover_temp_diff`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : float
            The difference (K), written by ``param_accis.modify_ChangeoverTempDiff``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ChangeoverTempDiff().modify(idf, 2)
        """
        param_accis.modify_ChangeoverTempDiff(idf, value)


class ChangeoverLockTime:
    """OO wrapper for the ACCIS parameter ``changeover_lock_time``: the time without another changeover after the
    windows fail to keep a zone cool, or its coil to lower it to its ventilation setpoint (minutes; 0 for none; 60 by
    default), of ``mixed_mode_control`` 2, the trial and lock (the input ``ChangeoverLockTime``), of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ChangeoverLockTime()
    p.modify(idf, 30)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ChangeoverLockTime().name
        'changeover_lock_time'
        """
        self.name = 'changeover_lock_time'

    def modify(self, idf, value):
        """Apply parameter ``changeover_lock_time`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : float
            The time (minutes), written by ``param_accis.modify_ChangeoverLockTime``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ChangeoverLockTime().modify(idf, 30)
        """
        param_accis.modify_ChangeoverLockTime(idf, value)


class ChangeoverTrialTime:
    """OO wrapper for the ACCIS parameter ``changeover_trial_time``: the time of the trial of a changeover, in which
    the windows stay open with the zone up to the tolerance above or below its ventilation setpoint (minutes; 20 by
    default), of ``mixed_mode_control`` 2, the trial and lock (the input ``ChangeoverTrialTime``), of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ChangeoverTrialTime()
    p.modify(idf, 30)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ChangeoverTrialTime().name
        'changeover_trial_time'
        """
        self.name = 'changeover_trial_time'

    def modify(self, idf, value):
        """Apply parameter ``changeover_trial_time`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : float
            The time (minutes), written by ``param_accis.modify_ChangeoverTrialTime``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ChangeoverTrialTime().modify(idf, 30)
        """
        param_accis.modify_ChangeoverTrialTime(idf, value)


class ChangeoverTrialTolerance:
    """OO wrapper for the ACCIS parameter ``changeover_trial_tolerance``: how far above or below its ventilation
    setpoint a zone can be during the trial of a changeover (K; 0.5 by default), of ``mixed_mode_control`` 2, the
    trial and lock (the input ``ChangeoverTrialTol``), of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ChangeoverTrialTolerance()
    p.modify(idf, 0.3)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ChangeoverTrialTolerance().name
        'changeover_trial_tolerance'
        """
        self.name = 'changeover_trial_tolerance'

    def modify(self, idf, value):
        """Apply parameter ``changeover_trial_tolerance`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : float
            The tolerance (K), written by ``param_accis.modify_ChangeoverTrialTol``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ChangeoverTrialTolerance().modify(idf, 0.3)
        """
        param_accis.modify_ChangeoverTrialTol(idf, value)


class ChangeoverMaxAirChanges:
    """OO wrapper for the ACCIS parameter ``changeover_max_air_changes``: the air changes per hour of outdoor air that
    must be able to take the load of the coil for a changeover to be tried (0, the default, for no condition), of
    ``mixed_mode_control`` 2, the trial and lock (the input ``ChangeoverMaxACH``), of all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ChangeoverMaxAirChanges()
    p.modify(idf, 10)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ChangeoverMaxAirChanges().name
        'changeover_max_air_changes'
        """
        self.name = 'changeover_max_air_changes'

    def modify(self, idf, value):
        """Apply parameter ``changeover_max_air_changes`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : float
            The air changes per hour, written by ``param_accis.modify_ChangeoverMaxACH``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ChangeoverMaxAirChanges().modify(idf, 10)
        """
        param_accis.modify_ChangeoverMaxACH(idf, value)


class MixedModeControl:
    """OO wrapper for the ACCIS parameter ``mixed_mode_control``: what decides when the windows of a zone take over from
    its HVAC system in mixed mode (the input ``MixedModeCtrl``, :mod:`accim.sim.ems.mixed_mode_control`) of all the
    zones: 0, the programs of always ('default'); 1, the rule ('rule'); 2, the trial and lock ('trial_and_lock'), the
    only one with the parameters ``changeover_...``.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MixedModeControl()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MixedModeControl().name
        'mixed_mode_control'
        """
        self.name = 'mixed_mode_control'

    def modify(self, idf, value):
        """Apply parameter ``mixed_mode_control`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : int
            0, 1 or 2 (or its name), written by ``param_accis.modify_MixedModeCtrl``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MixedModeControl().modify(idf, 1)
        """
        param_accis.modify_MixedModeCtrl(idf, value)


class HVACOffWithWindowsOpen:
    """OO wrapper for the ACCIS parameter ``hvac_off_with_windows_open``: whether the HVAC system of a zone is off,
    with neither heating nor cooling, while its windows are open in mixed mode (1 or 0; the input ``HVACoffVent``) of
    all the zones.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = HVACOffWithWindowsOpen()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        HVACOffWithWindowsOpen().name
        'hvac_off_with_windows_open'
        """
        self.name = 'hvac_off_with_windows_open'

    def modify(self, idf, value):
        """Apply parameter ``hvac_off_with_windows_open`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS of this version of accim, in mixed mode.
        value : int
            1 or 0, written by ``param_accis.modify_HVACoffVent``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        HVACOffWithWindowsOpen().modify(idf, 1)
        """
        param_accis.modify_HVACoffVent(idf, value)


class Clo:
    """OO wrapper for the parameter ``clothing_insulation``: the clothing insulation of all the People objects (clo),
    with :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Clo_<people>``); it warns outside 0 to 2
    clo (ISO 7730:2025, section 4) and above 1.5 clo (ASHRAE 55-2020). A parameter of the parameters types
    ``'apmv setpoints'`` and ``'epmv setpoints'`` (accim 1.2.0), and of those of the setpoints of a hook whose models
    read the clothing insulation from the People objects (``'set setpoints'``, ``'sun2026 setpoints'`` and
    ``'pmv hook setpoints'``).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = Clo()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        Clo().name
        'clothing_insulation'
        """
        self.name = 'clothing_insulation'

    def modify(self, idf, value):
        """Apply parameter ``clothing_insulation`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The clothing insulation (clo). Written by ``param_apmv.change_clothing_insulation_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        Clo().modify(idf, 0.5)
        """
        param_apmv.change_clothing_insulation_all_zones(idf, value)


class Met:
    """OO wrapper for the parameter ``activity_level``: the activity level of all the People objects (W/person, as in
    EnergyPlus), with :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Act_<people>``); it warns
    outside 82.8 to 417.6 W/person, the 0.8 to 4 met (46 to 232 W/m²) of ISO 7730:2025 (section 4) with a body surface
    area of 1.8 m². A parameter of the parameters types ``'apmv setpoints'`` and ``'epmv setpoints'`` (accim 1.2.0),
    and of those of the setpoints of a hook whose models read the metabolic rate from the People objects
    (``'set setpoints'``, ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = Met()
    p.modify(idf, 126)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        Met().name
        'activity_level'
        """
        self.name = 'activity_level'

    def modify(self, idf, value):
        """Apply parameter ``activity_level`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The activity level (W/person). Written by ``param_apmv.change_activity_level_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        Met().modify(idf, 126)
        """
        param_apmv.change_activity_level_all_zones(idf, value)


class AirVelocity:
    """OO wrapper for the parameter ``air_velocity``: the air velocity of all the People objects (m/s), with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Vel_<people>``); it warns outside 0 to 1 m/s
    (ISO 7730:2025, section 4). A parameter of the parameters types ``'apmv setpoints'`` and ``'epmv setpoints'`` (accim
    1.2.0), and of those of the setpoints of a hook whose models read the air speed from the People objects
    (``'set setpoints'``, ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AirVelocity()
    p.modify(idf, 0.2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AirVelocity().name
        'air_velocity'
        """
        self.name = 'air_velocity'

    def modify(self, idf, value):
        """Apply parameter ``air_velocity`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The air velocity (m/s). Written by ``param_apmv.change_air_velocity_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AirVelocity().modify(idf, 0.2)
        """
        param_apmv.change_air_velocity_all_zones(idf, value)


class CloHeatingSeason:
    """OO wrapper for the parameter ``clothing_insulation_heating_season``: the clothing insulation (clo) of the
    heating season of all the People objects, which keeps that of the cooling season, with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Clo_<people>``) and the cooling season of the
    ACCIS of each zone. A parameter of the parameters types of the setpoints of a hook (``'set setpoints'``,
    ``'sun2026 setpoints'`` and ``'pmv hook setpoints'``), for the models whose hook reads the clothing insulation
    from the People objects (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CloHeatingSeason()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CloHeatingSeason().name
        'clothing_insulation_heating_season'
        """
        self.name = 'clothing_insulation_heating_season'

    def modify(self, idf, value):
        """Apply parameter ``clothing_insulation_heating_season`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS and clothing insulation schedules of
            :func:`accim.sim.apmv.set_pmv_input_parameters` (one value for the year, or one for each season).
        value : float
            The clothing insulation of the heating season (clo). Written by
            ``param_apmv.change_clothing_insulation_heating_season_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CloHeatingSeason().modify(idf, 0.5)
        """
        param_apmv.change_clothing_insulation_heating_season_all_zones(idf, value)

class CloCoolingSeason:
    """OO wrapper for the parameter ``clothing_insulation_cooling_season``: the clothing insulation (clo) of the
    cooling season of all the People objects, which keeps that of the heating season, with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Clo_<people>``) and the cooling season of the
    ACCIS of each zone. A parameter of the parameters types of the setpoints of a hook (``'set setpoints'``,
    ``'sun2026 setpoints'`` and ``'pmv hook setpoints'``), for the models whose hook reads the clothing insulation
    from the People objects (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CloCoolingSeason()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CloCoolingSeason().name
        'clothing_insulation_cooling_season'
        """
        self.name = 'clothing_insulation_cooling_season'

    def modify(self, idf, value):
        """Apply parameter ``clothing_insulation_cooling_season`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS and clothing insulation schedules of
            :func:`accim.sim.apmv.set_pmv_input_parameters` (one value for the year, or one for each season).
        value : float
            The clothing insulation of the cooling season (clo). Written by
            ``param_apmv.change_clothing_insulation_cooling_season_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CloCoolingSeason().modify(idf, 0.5)
        """
        param_apmv.change_clothing_insulation_cooling_season_all_zones(idf, value)

class MetHeatingSeason:
    """OO wrapper for the parameter ``activity_level_heating_season``: the activity level (W/person) of the heating
    season of all the People objects, which keeps that of the cooling season, with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Act_<people>``) and the cooling season of the
    ACCIS of each zone. A parameter of the parameters types of the setpoints of a hook (``'set setpoints'``,
    ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``), for the models whose hook reads the
    metabolic rate from the People objects (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MetHeatingSeason()
    p.modify(idf, 126)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MetHeatingSeason().name
        'activity_level_heating_season'
        """
        self.name = 'activity_level_heating_season'

    def modify(self, idf, value):
        """Apply parameter ``activity_level_heating_season`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS and activity level schedules of
            :func:`accim.sim.apmv.set_pmv_input_parameters` (one value for the year, or one for each season).
        value : float
            The activity level of the heating season (W/person). Written by
            ``param_apmv.change_activity_level_heating_season_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MetHeatingSeason().modify(idf, 126)
        """
        param_apmv.change_activity_level_heating_season_all_zones(idf, value)

class MetCoolingSeason:
    """OO wrapper for the parameter ``activity_level_cooling_season``: the activity level (W/person) of the cooling
    season of all the People objects, which keeps that of the heating season, with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Act_<people>``) and the cooling season of the
    ACCIS of each zone. A parameter of the parameters types of the setpoints of a hook (``'set setpoints'``,
    ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``), for the models whose hook reads the
    metabolic rate from the People objects (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = MetCoolingSeason()
    p.modify(idf, 126)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        MetCoolingSeason().name
        'activity_level_cooling_season'
        """
        self.name = 'activity_level_cooling_season'

    def modify(self, idf, value):
        """Apply parameter ``activity_level_cooling_season`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS and activity level schedules of
            :func:`accim.sim.apmv.set_pmv_input_parameters` (one value for the year, or one for each season).
        value : float
            The activity level of the cooling season (W/person). Written by
            ``param_apmv.change_activity_level_cooling_season_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        MetCoolingSeason().modify(idf, 126)
        """
        param_apmv.change_activity_level_cooling_season_all_zones(idf, value)

class AirVelocityHeatingSeason:
    """OO wrapper for the parameter ``air_velocity_heating_season``: the air velocity (m/s) of the heating season of
    all the People objects, which keeps that of the cooling season, with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Vel_<people>``) and the cooling season of the
    ACCIS of each zone. A parameter of the parameters types of the setpoints of a hook (``'set setpoints'``,
    ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``), for the models whose hook reads the
    air speed from the People objects (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AirVelocityHeatingSeason()
    p.modify(idf, 0.2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AirVelocityHeatingSeason().name
        'air_velocity_heating_season'
        """
        self.name = 'air_velocity_heating_season'

    def modify(self, idf, value):
        """Apply parameter ``air_velocity_heating_season`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS and air velocity schedules of
            :func:`accim.sim.apmv.set_pmv_input_parameters` (one value for the year, or one for each season).
        value : float
            The air velocity of the heating season (m/s). Written by
            ``param_apmv.change_air_velocity_heating_season_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AirVelocityHeatingSeason().modify(idf, 0.2)
        """
        param_apmv.change_air_velocity_heating_season_all_zones(idf, value)

class AirVelocityCoolingSeason:
    """OO wrapper for the parameter ``air_velocity_cooling_season``: the air velocity (m/s) of the cooling season of
    all the People objects, which keeps that of the heating season, with
    :func:`accim.sim.apmv.set_pmv_input_parameters` (the schedules ``Sch_Vel_<people>``) and the cooling season of the
    ACCIS of each zone. A parameter of the parameters types of the setpoints of a hook (``'set setpoints'``,
    ``'sun2026 setpoints'``, ``'athb setpoints'`` and ``'pmv hook setpoints'``), for the models whose hook reads the
    air speed from the People objects (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AirVelocityCoolingSeason()
    p.modify(idf, 0.2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AirVelocityCoolingSeason().name
        'air_velocity_cooling_season'
        """
        self.name = 'air_velocity_cooling_season'

    def modify(self, idf, value):
        """Apply parameter ``air_velocity_cooling_season`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the ACCIS and air velocity schedules of
            :func:`accim.sim.apmv.set_pmv_input_parameters` (one value for the year, or one for each season).
        value : float
            The air velocity of the cooling season (m/s). Written by
            ``param_apmv.change_air_velocity_cooling_season_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AirVelocityCoolingSeason().modify(idf, 0.2)
        """
        param_apmv.change_air_velocity_cooling_season_all_zones(idf, value)

class ExpectancyFactor:
    """OO wrapper for the parameter ``expectancy_factor``: the expectancy factor of the ePMV setpoints of all the zones
    (:func:`accim.sim.apmv.apply_epmv_setpoints`), between 0.5 and 1 (Fanger and Toftum, 2002). A parameter of the
    parameters type ``'epmv setpoints'``.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = ExpectancyFactor()
    p.modify(idf, 0.7)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        ExpectancyFactor().name
        'expectancy_factor'
        """
        self.name = 'expectancy_factor'

    def modify(self, idf, value):
        """Apply parameter ``expectancy_factor`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The expectancy factor. Written by ``param_apmv.change_expectancy_factor_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        ExpectancyFactor().modify(idf, 0.7)
        """
        param_apmv.change_expectancy_factor_all_zones(idf, value)


class AdaptiveCoefficientCooling:
    """OO wrapper for the parameter ``adaptive_coefficient_cooling``: the adaptive coefficient of the aPMV setpoints of
    all the zones in the cooling season (or with PMV >= 0, with ``adaptive_coefficient_by='pmv_sign'``). A parameter of
    the parameters type ``'apmv setpoints'``.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AdaptiveCoefficientCooling()
    p.modify(idf, 0.293)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AdaptiveCoefficientCooling().name
        'adaptive_coefficient_cooling'
        """
        self.name = 'adaptive_coefficient_cooling'

    def modify(self, idf, value):
        """Apply parameter ``adaptive_coefficient_cooling`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The adaptive coefficient. Written by ``param_apmv.change_adaptive_coeff_cooling_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AdaptiveCoefficientCooling().modify(idf, 0.293)
        """
        param_apmv.change_adaptive_coeff_cooling_all_zones(idf, value)


class AdaptiveCoefficientHeating:
    """OO wrapper for the parameter ``adaptive_coefficient_heating``: the adaptive coefficient of the aPMV setpoints of
    all the zones in the heating season (or with PMV < 0, with ``adaptive_coefficient_by='pmv_sign'``). A parameter of
    the parameters type ``'apmv setpoints'``.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AdaptiveCoefficientHeating()
    p.modify(idf, -0.125)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AdaptiveCoefficientHeating().name
        'adaptive_coefficient_heating'
        """
        self.name = 'adaptive_coefficient_heating'

    def modify(self, idf, value):
        """Apply parameter ``adaptive_coefficient_heating`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The adaptive coefficient. Written by ``param_apmv.change_adaptive_coeff_heating_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AdaptiveCoefficientHeating().modify(idf, -0.125)
        """
        param_apmv.change_adaptive_coeff_heating_all_zones(idf, value)


class PmvMixedMode:
    """OO wrapper for the parameter ``pmv_mixed_mode``: whether the zones are in mixed mode with the setpoints based on
    the PMV (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``mixed_mode_<zone>``): with 1, the EMS opens and closes the
    windows of the occupied zones, whose thermostats have no setpoints while their windows are open; with 0, it keeps
    them closed, so the zones are air-conditioned only, as with HVAC mode 0 of the ACCIS (the model is still prepared
    for the mixed mode: it is not the model without it, whose windows keep the control of the model). A parameter of the
    parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with
    the defaults of its arguments, also with 0.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvMixedMode()
    p.modify(idf, 1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvMixedMode().name
        'pmv_mixed_mode'
        """
        self.name = 'pmv_mixed_mode'

    def modify(self, idf, value):
        """Apply parameter ``pmv_mixed_mode`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : int
            1 or 0, written by ``param_apmv.change_pmv_mixed_mode_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvMixedMode().modify(idf, 1)
        """
        param_apmv.change_pmv_mixed_mode_all_zones(idf, value)


class PmvVentilationSetpointOffset:
    """OO wrapper for the parameter ``pmv_ventilation_setpoint_offset``: what is added to the middle of the heating and
    cooling setpoints of the index for the ventilation setpoint, above which the windows open (on the scale of the
    index, not K as that of the ACCIS; of any sign; 0 by default), of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``vent_sp_offset_<zone>``) of all the zones in mixed mode. A parameter
    of the parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first,
    with the defaults of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvVentilationSetpointOffset()
    p.modify(idf, 0.1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvVentilationSetpointOffset().name
        'pmv_ventilation_setpoint_offset'
        """
        self.name = 'pmv_ventilation_setpoint_offset'

    def modify(self, idf, value):
        """Apply parameter ``pmv_ventilation_setpoint_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The offset (on the scale of the index), written by
            ``param_apmv.change_pmv_ventilation_setpoint_offset_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvVentilationSetpointOffset().modify(idf, 0.1)
        """
        param_apmv.change_pmv_ventilation_setpoint_offset_all_zones(idf, value)


class PmvMinOutdoorTemp:
    """OO wrapper for the parameter ``pmv_min_outdoor_temp``: the outdoor air temperature at or below which the windows
    stay closed (°C; -50 by default, which is no limit), of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``min_outdoor_temp_<zone>``) of all the zones in mixed mode. A
    parameter of the parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets
    it first, with the defaults of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvMinOutdoorTemp()
    p.modify(idf, 12)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvMinOutdoorTemp().name
        'pmv_min_outdoor_temp'
        """
        self.name = 'pmv_min_outdoor_temp'

    def modify(self, idf, value):
        """Apply parameter ``pmv_min_outdoor_temp`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The temperature (°C), written by ``param_apmv.change_pmv_min_outdoor_temp_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvMinOutdoorTemp().modify(idf, 12)
        """
        param_apmv.change_pmv_min_outdoor_temp_all_zones(idf, value)


class PmvMaxWindSpeed:
    """OO wrapper for the parameter ``pmv_max_wind_speed``: the wind speed above which the windows stay closed (m/s, 0
    or more; 50 by default, which is no limit), of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``max_wind_speed_<zone>``) of all the zones in mixed mode. A parameter
    of the parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first,
    with the defaults of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvMaxWindSpeed()
    p.modify(idf, 6)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvMaxWindSpeed().name
        'pmv_max_wind_speed'
        """
        self.name = 'pmv_max_wind_speed'

    def modify(self, idf, value):
        """Apply parameter ``pmv_max_wind_speed`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The wind speed (m/s), written by ``param_apmv.change_pmv_max_wind_speed_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvMaxWindSpeed().modify(idf, 6)
        """
        param_apmv.change_pmv_max_wind_speed_all_zones(idf, value)


class PmvOpeningFactorMaxTempDiff:
    """OO wrapper for the parameter ``pmv_opening_factor_max_temp_diff``: the difference between the temperatures of a
    zone and of the outdoor air from which its windows open by the minimum opening factor (K, 0 or more; 6 by default;
    it is not checked against ``opening_factor_min_temp_diff`` of the zones: below it, the opening factor is a step at
    this difference), of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`; the inputs
    ``vof_max_temp_diff_<zone>``) of all the zones in mixed mode. A parameter of the parameters types ``'apmv
    setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with the defaults of its
    arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvOpeningFactorMaxTempDiff()
    p.modify(idf, 8)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvOpeningFactorMaxTempDiff().name
        'pmv_opening_factor_max_temp_diff'
        """
        self.name = 'pmv_opening_factor_max_temp_diff'

    def modify(self, idf, value):
        """Apply parameter ``pmv_opening_factor_max_temp_diff`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The difference (K), written by ``param_apmv.change_pmv_opening_factor_max_temp_diff_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvOpeningFactorMaxTempDiff().modify(idf, 8)
        """
        param_apmv.change_pmv_opening_factor_max_temp_diff_all_zones(idf, value)


class PmvOpeningFactorMinTempDiff:
    """OO wrapper for the parameter ``pmv_opening_factor_min_temp_diff``: the difference between the temperatures of a
    zone and of the outdoor air up to which its windows open fully (K, 0 or more; 1 by default; it is not checked
    against ``opening_factor_max_temp_diff`` of the zones: above it, the opening factor is a step at that difference),
    of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`; the inputs
    ``vof_min_temp_diff_<zone>``) of all the zones in mixed mode. A parameter of the parameters types ``'apmv
    setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with the defaults of its
    arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvOpeningFactorMinTempDiff()
    p.modify(idf, 2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvOpeningFactorMinTempDiff().name
        'pmv_opening_factor_min_temp_diff'
        """
        self.name = 'pmv_opening_factor_min_temp_diff'

    def modify(self, idf, value):
        """Apply parameter ``pmv_opening_factor_min_temp_diff`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The difference (K), written by ``param_apmv.change_pmv_opening_factor_min_temp_diff_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvOpeningFactorMinTempDiff().modify(idf, 2)
        """
        param_apmv.change_pmv_opening_factor_min_temp_diff_all_zones(idf, value)


class PmvMinOpeningFactor:
    """OO wrapper for the parameter ``pmv_min_opening_factor``: the opening factor of the windows from the difference
    ``opening_factor_max_temp_diff`` between the temperatures of their zone and of the outdoor air (between 0 and 1;
    0.25 by default), of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`; the inputs
    ``vof_min_<zone>``) of all the zones in mixed mode. A parameter of the parameters types ``'apmv setpoints'`` and
    ``'epmv setpoints'``; a model without the mixed mode gets it first, with the defaults of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvMinOpeningFactor()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvMinOpeningFactor().name
        'pmv_min_opening_factor'
        """
        self.name = 'pmv_min_opening_factor'

    def modify(self, idf, value):
        """Apply parameter ``pmv_min_opening_factor`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The opening factor, written by ``param_apmv.change_pmv_min_opening_factor_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvMinOpeningFactor().modify(idf, 0.5)
        """
        param_apmv.change_pmv_min_opening_factor_all_zones(idf, value)


class PmvChangeoverTempDiff:
    """OO wrapper for the parameter ``pmv_changeover_temp_diff``: the difference between the temperatures of a zone and
    of the outdoor air from which its windows take over from its cooling coil (K, 0 or more), which gives the changeover
    to the zones without it (with the other parameters of the changeover that wait in them), of the changeover from the
    cooling to the windows of the mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`; the
    inputs ``changeover_temp_diff_<zone>``) of all the zones in mixed mode. A parameter of the parameters types ``'apmv
    setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with the defaults of its
    arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvChangeoverTempDiff()
    p.modify(idf, 2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvChangeoverTempDiff().name
        'pmv_changeover_temp_diff'
        """
        self.name = 'pmv_changeover_temp_diff'

    def modify(self, idf, value):
        """Apply parameter ``pmv_changeover_temp_diff`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The difference (K), written by ``param_apmv.change_pmv_changeover_temp_diff_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvChangeoverTempDiff().modify(idf, 2)
        """
        param_apmv.change_pmv_changeover_temp_diff_all_zones(idf, value)


class PmvChangeoverLockTime:
    """OO wrapper for the parameter ``pmv_changeover_lock_time``: the time without another changeover after the open
    windows of a zone close because its index reaches its cooling setpoint (minutes; 0 for none; 60 by default), of the
    changeover from the cooling to the windows of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``changeover_lock_time_<zone>``) of all the zones in mixed mode; in the
    zones without the changeover, it waits for the parameter ``pmv_changeover_temp_diff``. A parameter of the parameters
    types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with the defaults
    of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvChangeoverLockTime()
    p.modify(idf, 30)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvChangeoverLockTime().name
        'pmv_changeover_lock_time'
        """
        self.name = 'pmv_changeover_lock_time'

    def modify(self, idf, value):
        """Apply parameter ``pmv_changeover_lock_time`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The time (minutes), written by ``param_apmv.change_pmv_changeover_lock_time_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvChangeoverLockTime().modify(idf, 30)
        """
        param_apmv.change_pmv_changeover_lock_time_all_zones(idf, value)


class PmvChangeoverTrialTime:
    """OO wrapper for the parameter ``pmv_changeover_trial_time``: the time after a changeover in which the windows of a
    zone stay open with its index up to the tolerance of the trial above its cooling setpoint (minutes; 20 by default),
    of the changeover from the cooling to the windows of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``changeover_trial_time_<zone>``) of all the zones in mixed mode; in
    the zones without the changeover, it waits for the parameter ``pmv_changeover_temp_diff``. A parameter of the
    parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with
    the defaults of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvChangeoverTrialTime()
    p.modify(idf, 30)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvChangeoverTrialTime().name
        'pmv_changeover_trial_time'
        """
        self.name = 'pmv_changeover_trial_time'

    def modify(self, idf, value):
        """Apply parameter ``pmv_changeover_trial_time`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The time (minutes), written by ``param_apmv.change_pmv_changeover_trial_time_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvChangeoverTrialTime().modify(idf, 30)
        """
        param_apmv.change_pmv_changeover_trial_time_all_zones(idf, value)


class PmvChangeoverTrialTolerance:
    """OO wrapper for the parameter ``pmv_changeover_trial_tolerance``: how far above its cooling setpoint the index of
    a zone can be for a changeover to be tried, and during its trial (on the scale of the index, not K as that of the
    ACCIS; 0.1 by default), of the changeover from the cooling to the windows of the mixed mode of the setpoints based
    on the PMV (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``changeover_trial_tol_<zone>``) of all the zones in mixed
    mode; in the zones without the changeover, it waits for the parameter ``pmv_changeover_temp_diff``. A parameter of
    the parameters types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first,
    with the defaults of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvChangeoverTrialTolerance()
    p.modify(idf, 0.05)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvChangeoverTrialTolerance().name
        'pmv_changeover_trial_tolerance'
        """
        self.name = 'pmv_changeover_trial_tolerance'

    def modify(self, idf, value):
        """Apply parameter ``pmv_changeover_trial_tolerance`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The tolerance (on the scale of the index), written by
            ``param_apmv.change_pmv_changeover_trial_tolerance_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvChangeoverTrialTolerance().modify(idf, 0.05)
        """
        param_apmv.change_pmv_changeover_trial_tolerance_all_zones(idf, value)


class PmvChangeoverMaxAirChanges:
    """OO wrapper for the parameter ``pmv_changeover_max_air_changes``: the air changes per hour of outdoor air that
    must be able to take the load of the coil of a zone for a changeover to be tried (0, the default, for no condition),
    of the changeover from the cooling to the windows of the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`; the inputs ``changeover_max_ach_<zone>``) of all the zones in mixed mode; in the
    zones without the changeover, it waits for the parameter ``pmv_changeover_temp_diff``. A parameter of the parameters
    types ``'apmv setpoints'`` and ``'epmv setpoints'``; a model without the mixed mode gets it first, with the defaults
    of its arguments.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvChangeoverMaxAirChanges()
    p.modify(idf, 10)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvChangeoverMaxAirChanges().name
        'pmv_changeover_max_air_changes'
        """
        self.name = 'pmv_changeover_max_air_changes'

    def modify(self, idf, value):
        """Apply parameter ``pmv_changeover_max_air_changes`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of an index derived from the PMV.
        value : float
            The air changes per hour, written by ``param_apmv.change_pmv_changeover_max_air_changes_all_zones``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvChangeoverMaxAirChanges().modify(idf, 10)
        """
        param_apmv.change_pmv_changeover_max_air_changes_all_zones(idf, value)


class CustAST_metric:
    """OO wrapper for the parameter ``custom_outdoor_metric``: the outdoor metric of the custom model of all the zones
    (the input ``CustAST_metric``): its name or its code (:data:`accim.sim.ems.outdoor_metric.OUTDOOR_METRICS`, 0 to 7;
    the options of the parametric module are numbers). A parameter of the parameters type ``'accim custom model'``
    (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_metric()
    p.modify(idf, 2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_metric().name
        'custom_outdoor_metric'
        """
        self.name = 'custom_outdoor_metric'

    def modify(self, idf, value):
        """Apply parameter ``custom_outdoor_metric`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : int or str
            The code or the name of the metric. Written by ``param_accis.modify_CustAST_metric``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_metric().modify(idf, 2)
        """
        param_accis.modify_CustAST_metric(idf, value)


class CustAST_alpha:
    """OO wrapper for the parameter ``custom_alpha``: the alpha of the outdoor metric 'rmot_alpha' of the custom model
    of all the zones (the input ``CustAST_alpha``); it warns outside 0.6 to 0.9 with 'rmot_alpha' (ASHRAE 55-2020,
    5.4.2.1). A parameter of the parameters type ``'accim custom model'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_alpha()
    p.modify(idf, 0.8)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_alpha().name
        'custom_alpha'
        """
        self.name = 'custom_alpha'

    def modify(self, idf, value):
        """Apply parameter ``custom_alpha`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The alpha, between 0 and 1. Written by ``param_accis.modify_CustAST_alpha``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_alpha().modify(idf, 0.8)
        """
        param_accis.modify_CustAST_alpha(idf, value)


class CustAST_days:
    """OO wrapper for the parameter ``custom_days``: the days of the outdoor metric 'ndrm' of the custom model of all
    the zones (the input ``CustAST_days``), rounded to the nearest integer; it warns outside 7 to 30 days with 'ndrm'
    (ASHRAE 55-2020, 5.4.2.1). A parameter of the parameters type ``'accim custom model'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = CustAST_days()
    p.modify(idf, 7)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustAST_days().name
        'custom_days'
        """
        self.name = 'custom_days'

    def modify(self, idf, value):
        """Apply parameter ``custom_days`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit.
        value : float
            The number of days. Written by ``param_accis.modify_CustAST_days``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustAST_days().modify(idf, 7)
        """
        param_accis.modify_CustAST_days(idf, value)


#: The class names of the coefficients of each regime of the custom model (``CustAST_<name>_<regime>``, as the
#: parameters of the scalar custom model in accim 0.x) -> the field of :class:`accim.sim.arguments.CustomRegime`
CUSTOM_REGIME_CLASS_NAMES = {
    'm': 'slope',
    'n': 'intercept',
    'ACSToffset': 'cooling_offset',
    'AHSToffset': 'heating_offset',
    'ACSTall': 'cooling_lower_limit',
    'ACSTaul': 'cooling_upper_limit',
    'AHSTall': 'heating_lower_limit',
    'AHSTaul': 'heating_upper_limit',
}


class CustomRegimeParameter:
    """OO wrapper for a coefficient of a regime of the custom model (``custom_regimes``, proposal B2 of accim 1.2.0):
    the parameter ``custom_regime_<regime>_<field>`` of the parameters type ``'accim custom model'``, which sets the
    field of the regime in all the zones that have the regimes (``param_accis.modify_custom_regime``). The model must
    have the regimes already (``custom_regimes`` of :func:`accim.sim.accis.modify_accis`).

    Usage
    -----
    Instantiate the class with the regime and the field (or use the classes of :func:`custom_regime_parameters`) and
    call :meth:`modify` with ``idf`` and ``value``; :func:`accis_parameter` builds the BESOS parameter of its
    ``name``.

    Examples
    --------
    p = CustomRegimeParameter(1, 'slope')
    p.name
    'custom_regime_1_slope'
    p.modify(idf, 0.33)
    """

    def __init__(self, regime, field):
        """Initialize the wrapper and expose the canonical parameter name.

        Parameters
        ----------
        regime : int
            The number of the regime, from 1 (in the order of priority of the regimes).
        field : str
            The coefficient: 'slope', 'intercept', 'cooling_offset', 'heating_offset', 'cooling_lower_limit',
            'cooling_upper_limit', 'heating_lower_limit' or 'heating_upper_limit'.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        CustomRegimeParameter(2, 'intercept').name
        'custom_regime_2_intercept'
        """
        name = f'custom_regime_{regime}_{field}'
        if (isinstance(regime, bool) or not isinstance(regime, int)
                or params_dicts.custom_regime_parameter(name) is None):
            raise ValueError(f'The regime must be a number from 1, and the field one of '
                             f'{list(params_dicts.CUSTOM_REGIME_FIELDS)}, not {regime!r} and {field!r}.')
        self.regime = regime
        self.field = field
        self.name = name

    def modify(self, idf, value):
        """Apply parameter ``custom_regime_<regime>_<field>`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the regimes of the custom model.
        value : float
            The value of the coefficient. Written by ``param_accis.modify_custom_regime``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        CustomRegimeParameter(1, 'slope').modify(idf, 0.33)
        """
        param_accis.modify_custom_regime(idf, value, self.regime, self.field)


def custom_regime_parameters(n_regimes):
    """The wrapper classes of the coefficients of the first ``n_regimes`` regimes of the custom model (the factory of
    the proposal B2 of accim 1.2.0): ``CustAST_m_1``, ``CustAST_n_1``, ``CustAST_ACSToffset_1``,
    ``CustAST_AHSToffset_1``, ``CustAST_ACSTall_1``, ``CustAST_ACSTaul_1``, ``CustAST_AHSTall_1``,
    ``CustAST_AHSTaul_1``, ``CustAST_m_2``... (:data:`CUSTOM_REGIME_CLASS_NAMES`), subclasses of
    :class:`CustomRegimeParameter` that take no arguments, as the other wrapper classes. Their ``name`` is the
    parameter that :func:`accis_parameter` and ``set_parameters`` of the parametric module take for the parameters
    type ``'accim custom model'``, such as ``custom_regime_1_slope``.

    Parameters
    ----------
    n_regimes : int
        The number of regimes (at least 1).

    Returns
    -------
    dict
        The classes, by name, in the order of the regimes and of their coefficients.

    Usage
    -----
    Build the classes for the regimes of a model, and use them as the other wrapper classes.

    Examples
    --------
    classes = custom_regime_parameters(2)
    classes['CustAST_m_2']().name
    'custom_regime_2_slope'
    classes['CustAST_n_1']().modify(idf, 17.8)
    """
    if isinstance(n_regimes, bool) or not isinstance(n_regimes, int) or n_regimes < 1:
        raise ValueError(f'n_regimes must be a number of regimes of at least 1, not {n_regimes!r}.')
    classes = {}
    for regime in range(1, n_regimes + 1):
        for short, field in CUSTOM_REGIME_CLASS_NAMES.items():
            class_name = f'CustAST_{short}_{regime}'

            def __init__(self, _regime=regime, _field=field):
                CustomRegimeParameter.__init__(self, _regime, _field)

            classes[class_name] = type(class_name, (CustomRegimeParameter,), {
                '__init__': __init__,
                '__module__': __name__,
                '__doc__': f'OO wrapper for the parameter ``custom_regime_{regime}_{field}``: the {field} of the '
                           f'regime {regime} of the custom model (see :class:`CustomRegimeParameter`).',
            })
    return classes

# The setpoints of the SET and of comfort standard 24 (accim 1.2.0) ---------------------------------------------------

class SetCoolingSetpoint:
    """OO wrapper for the parameter ``set_cooling_setpoint``: the cooling setpoint of the SET (°C) of the hook of the
    setpoints of the standard effective temperature, which the model keeps
    (:func:`accim.sim.comfort_hooks.modify_set_setpoints`). A parameter of the parameters type ``'set setpoints'``
    (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetCoolingSetpoint()
    p.modify(idf, 27)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetCoolingSetpoint().name
        'set_cooling_setpoint'
        """
        self.name = 'set_cooling_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``set_cooling_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The cooling setpoint of the SET (°C), higher than the heating one when the model is simulated. Written by
            ``param_set.modify_set_cooling_setpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetCoolingSetpoint().modify(idf, 27)
        """
        param_set.modify_set_cooling_setpoint(idf, value)


class SetHeatingSetpoint:
    """OO wrapper for the parameter ``set_heating_setpoint``: the heating setpoint of the SET (°C) of the hook of the
    setpoints of the standard effective temperature, which the model keeps
    (:func:`accim.sim.comfort_hooks.modify_set_setpoints`). A parameter of the parameters type ``'set setpoints'``
    (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetHeatingSetpoint()
    p.modify(idf, 21)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetHeatingSetpoint().name
        'set_heating_setpoint'
        """
        self.name = 'set_heating_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``set_heating_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The heating setpoint of the SET (°C), lower than the cooling one when the model is simulated. Written by
            ``param_set.modify_set_heating_setpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetHeatingSetpoint().modify(idf, 21)
        """
        param_set.modify_set_heating_setpoint(idf, value)


class SetMidpoint:
    """OO wrapper for the parameter ``set_midpoint``: the midpoint (°C of SET) of the setpoints of the SET of the hook
    of the setpoints of the standard effective temperature, which are then the midpoint minus and plus half the width
    of their band (``set_band``, or that of the setpoints of the model) and cannot cross each other
    (:func:`accim.sim.comfort_hooks.modify_set_setpoints`). A parameter of the parameters type ``'set setpoints'``
    (accim 1.2.0), instead of ``set_cooling_setpoint`` and ``set_heating_setpoint``.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetMidpoint()
    p.modify(idf, 24)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetMidpoint().name
        'set_midpoint'
        """
        self.name = 'set_midpoint'

    def modify(self, idf, value):
        """Apply parameter ``set_midpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The midpoint of the setpoints of the SET (°C of SET). Written by
            ``param_set.modify_set_midpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetMidpoint().modify(idf, 24)
        """
        param_set.modify_set_midpoint(idf, value)


class SetBand:
    """OO wrapper for the parameter ``set_band``: the width (K of SET) of the band of the setpoints of the SET of the
    hook of the setpoints of the standard effective temperature, which are then their midpoint (``set_midpoint``, or
    that of the setpoints of the model) minus and plus half the width and cannot cross each other
    (:func:`accim.sim.comfort_hooks.modify_set_setpoints`). A parameter of the parameters type ``'set setpoints'``
    (accim 1.2.0), instead of ``set_cooling_setpoint`` and ``set_heating_setpoint``.

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetBand()
    p.modify(idf, 6)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetBand().name
        'set_band'
        """
        self.name = 'set_band'

    def modify(self, idf, value):
        """Apply parameter ``set_band`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The width of the band of the setpoints of the SET (K of SET, greater than 0). Written by
            ``param_set.modify_set_band``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetBand().modify(idf, 6)
        """
        param_set.modify_set_band(idf, value)


class SetMet:
    """OO wrapper for the parameter ``set_met``: the metabolic rate (met) of the occupants of the setpoints of the SET
    (the argument ``met``), in the models prepared with a number of it (not with that of the People objects). A
    parameter of the parameters type ``'set setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetMet()
    p.modify(idf, 1.2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetMet().name
        'set_met'
        """
        self.name = 'set_met'

    def modify(self, idf, value):
        """Apply parameter ``set_met`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The metabolic rate (met). Written by ``param_set.modify_set_met``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetMet().modify(idf, 1.2)
        """
        param_set.modify_set_met(idf, value)


class SetClo:
    """OO wrapper for the parameter ``set_clo``: the clothing insulation (clo) of the occupants of the setpoints of the
    SET (the argument ``clo``), in the models prepared with a number of it (not with that of the People objects). A
    parameter of the parameters type ``'set setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetClo()
    p.modify(idf, 0.7)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetClo().name
        'set_clo'
        """
        self.name = 'set_clo'

    def modify(self, idf, value):
        """Apply parameter ``set_clo`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The clothing insulation (clo). Written by ``param_set.modify_set_clo``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetClo().modify(idf, 0.7)
        """
        param_set.modify_set_clo(idf, value)


class SetAirSpeed:
    """OO wrapper for the parameter ``set_air_speed``: the air speed (m/s) of the setpoints of the SET (the argument
    ``air_speed``), in the models prepared with a number of it (not with that of the People objects). A parameter of the
    parameters type ``'set setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetAirSpeed()
    p.modify(idf, 0.6)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetAirSpeed().name
        'set_air_speed'
        """
        self.name = 'set_air_speed'

    def modify(self, idf, value):
        """Apply parameter ``set_air_speed`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints`).
        value : float
            The air speed (m/s). Written by ``param_set.modify_set_air_speed``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetAirSpeed().modify(idf, 0.6)
        """
        param_set.modify_set_air_speed(idf, value)


class SetAirSpeedHeating:
    """OO wrapper for the parameter ``set_air_speed_heating``: the air speed of the heating setpoint (m/s) of the
    setpoints of the SET and of comfort standard 24 (the argument ``air_speed_heating``), for the fans that the
    occupants control (not with the fallback of the EMS). A parameter of the parameters types
    ``'set setpoints'`` and ``'sun2026 setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetAirSpeedHeating()
    p.modify(idf, 0.1)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetAirSpeedHeating().name
        'set_air_speed_heating'
        """
        self.name = 'set_air_speed_heating'

    def modify(self, idf, value):
        """Apply parameter ``set_air_speed_heating`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET or of comfort standard 24
            (:mod:`accim.sim.comfort_hooks`).
        value : float
            The air speed of the heating setpoint (m/s). Written by ``param_set.modify_set_air_speed_heating``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetAirSpeedHeating().modify(idf, 0.1)
        """
        param_set.modify_set_air_speed_heating(idf, value)


class TsvLimit:
    """OO wrapper for the parameter ``tsv_limit``: the half-width of the band of TSV of comfort standard 24, INT Sun2026
    SET: 0.5 (that of Sun, Brager & Schiavon, 2026), or 0.7 or 1.0 (a linear extrapolation, with a warning). A parameter
    of the parameters type ``'sun2026 setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = TsvLimit()
    p.modify(idf, 0.7)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        TsvLimit().name
        'tsv_limit'
        """
        self.name = 'tsv_limit'

    def modify(self, idf, value):
        """Apply parameter ``tsv_limit`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of comfort standard 24
            (:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`).
        value : float
            The half-width of the band of TSV (0.5, 0.7 or 1.0). Written by ``param_set.modify_tsv_limit``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        TsvLimit().modify(idf, 0.7)
        """
        param_set.modify_tsv_limit(idf, value)


class SetOffset:
    """OO wrapper for the parameter ``set_offset``: the offset of the setpoints of the SET from the neutral SET of 23.6
    °C (K of SET) of comfort standard 24 in comfort mode 2 ('SET neutral +/- offset'). A parameter of the parameters
    type ``'sun2026 setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = SetOffset()
    p.modify(idf, 3)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        SetOffset().name
        'set_offset'
        """
        self.name = 'set_offset'

    def modify(self, idf, value):
        """Apply parameter ``set_offset`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of comfort standard 24
            (:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`) in comfort mode 2.
        value : float
            The offset (K of SET, greater than 0). Written by ``param_set.modify_set_offset``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        SetOffset().modify(idf, 3)
        """
        param_set.modify_set_offset(idf, value)


class EmsRelaxation:
    """OO wrapper for the parameter ``ems_relaxation``: the fraction of the way to its estimate that each setpoint of
    the fallback of the EMS of the setpoints of the SET goes in each timestep (:mod:`accim.sim.ems.set_feedback`). A
    parameter of the parameters types ``'set setpoints'`` and ``'sun2026 setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = EmsRelaxation()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        EmsRelaxation().name
        'ems_relaxation'
        """
        self.name = 'ems_relaxation'

    def modify(self, idf, value):
        """Apply parameter ``ems_relaxation`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET or of comfort standard 24
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints` or ``apply_sun2026_setpoints``) and the fallback of
            the EMS (``ems_fallback=True``).
        value : float
            The relaxation (greater than 0, and 1 at most). Written by ``param_set.modify_ems_relaxation``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        EmsRelaxation().modify(idf, 0.5)
        """
        param_set.modify_ems_relaxation(idf, value)


class EmsSlope:
    """OO wrapper for the parameter ``ems_slope``: the growth of the SET per K of operative temperature (K/K) with which
    the fallback of the EMS of the setpoints of the SET estimates its setpoints (:mod:`accim.sim.ems.set_feedback`). A
    parameter of the parameters types ``'set setpoints'`` and ``'sun2026 setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = EmsSlope()
    p.modify(idf, 1.0)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        EmsSlope().name
        'ems_slope'
        """
        self.name = 'ems_slope'

    def modify(self, idf, value):
        """Apply parameter ``ems_slope`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the SET or of comfort standard 24
            (:func:`accim.sim.comfort_hooks.apply_set_setpoints` or ``apply_sun2026_setpoints``) and the fallback of
            the EMS (``ems_fallback=True``).
        value : float
            The slope (K/K, greater than 0). Written by ``param_set.modify_ems_slope``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        EmsSlope().modify(idf, 1.0)
        """
        param_set.modify_ems_slope(idf, value)


class AthbCoolingSetpoint:
    """OO wrapper for the parameter ``athb_cooling_setpoint``: the cooling setpoint of the ATHB_PMV of the hook of the
    setpoints of the adaptive thermal heat balance. A parameter of the parameters type ``'athb setpoints'`` (accim
    1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AthbCoolingSetpoint()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AthbCoolingSetpoint().name
        'athb_cooling_setpoint'
        """
        self.name = 'athb_cooling_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``athb_cooling_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the ATHB
            (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`).
        value : float
            The cooling setpoint of the ATHB_PMV, higher than the heating one when the model is simulated. Written by
            ``param_hooks.modify_athb_cooling_setpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AthbCoolingSetpoint().modify(idf, 0.5)
        """
        param_hooks.modify_athb_cooling_setpoint(idf, value)


class AthbHeatingSetpoint:
    """OO wrapper for the parameter ``athb_heating_setpoint``: the heating setpoint of the ATHB_PMV of the hook of the
    setpoints of the adaptive thermal heat balance. A parameter of the parameters type ``'athb setpoints'`` (accim
    1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AthbHeatingSetpoint()
    p.modify(idf, -0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AthbHeatingSetpoint().name
        'athb_heating_setpoint'
        """
        self.name = 'athb_heating_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``athb_heating_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the ATHB
            (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`).
        value : float
            The heating setpoint of the ATHB_PMV, lower than the cooling one when the model is simulated. Written by
            ``param_hooks.modify_athb_heating_setpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AthbHeatingSetpoint().modify(idf, -0.5)
        """
        param_hooks.modify_athb_heating_setpoint(idf, value)


class AthbMet:
    """OO wrapper for the parameter ``athb_met``: the metabolic rate (met), without the adaptation, of the occupants of
    the setpoints of the ATHB. A parameter of the parameters type ``'athb setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AthbMet()
    p.modify(idf, 1.2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AthbMet().name
        'athb_met'
        """
        self.name = 'athb_met'

    def modify(self, idf, value):
        """Apply parameter ``athb_met`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the ATHB
            (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`), prepared with a metabolic rate (not with that of the
            People objects, ``met=None``).
        value : float
            The metabolic rate (met), greater than 0. Written by ``param_hooks.modify_athb_met``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AthbMet().modify(idf, 1.2)
        """
        param_hooks.modify_athb_met(idf, value)


class AthbAirSpeed:
    """OO wrapper for the parameter ``athb_air_speed``: the relative air speed (m/s) of the setpoints of the ATHB. A
    parameter of the parameters type ``'athb setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AthbAirSpeed()
    p.modify(idf, 0.3)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AthbAirSpeed().name
        'athb_air_speed'
        """
        self.name = 'athb_air_speed'

    def modify(self, idf, value):
        """Apply parameter ``athb_air_speed`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the ATHB
            (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`), prepared with an air speed (not with that of the
            People objects, ``air_speed=None``).
        value : float
            The relative air speed (m/s). Written by ``param_hooks.modify_athb_air_speed``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AthbAirSpeed().modify(idf, 0.3)
        """
        param_hooks.modify_athb_air_speed(idf, value)


class AthbClo:
    """OO wrapper for the parameter ``athb_clo``: the clothing insulation (clo) of the setpoints of the ATHB, without
    its behavioural adaptation. A parameter of the parameters type ``'athb setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = AthbClo()
    p.modify(idf, 0.7)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        AthbClo().name
        'athb_clo'
        """
        self.name = 'athb_clo'

    def modify(self, idf, value):
        """Apply parameter ``athb_clo`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the ATHB
            (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`).
        value : float
            The clothing insulation (clo), or ``'adaptive'`` for that of the behavioural adaptation of the ATHB. Written
            by ``param_hooks.modify_athb_clo``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        AthbClo().modify(idf, 0.7)
        """
        param_hooks.modify_athb_clo(idf, value)


class PmvHookCoolingSetpoint:
    """OO wrapper for the parameter ``pmv_hook_cooling_setpoint``: the cooling setpoint of the PMV of the hook of the
    PMV of Fanger as temperature setpoints. A parameter of the parameters type ``'pmv hook setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvHookCoolingSetpoint()
    p.modify(idf, 0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvHookCoolingSetpoint().name
        'pmv_hook_cooling_setpoint'
        """
        self.name = 'pmv_hook_cooling_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``pmv_hook_cooling_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the PMV of the hook
            (:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).
        value : float
            The cooling setpoint of the PMV, higher than the heating one when the model is simulated. Written by
            ``param_hooks.modify_pmv_hook_cooling_setpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvHookCoolingSetpoint().modify(idf, 0.5)
        """
        param_hooks.modify_pmv_hook_cooling_setpoint(idf, value)


class PmvHookHeatingSetpoint:
    """OO wrapper for the parameter ``pmv_hook_heating_setpoint``: the heating setpoint of the PMV of the hook of the
    PMV of Fanger as temperature setpoints. A parameter of the parameters type ``'pmv hook setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvHookHeatingSetpoint()
    p.modify(idf, -0.5)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvHookHeatingSetpoint().name
        'pmv_hook_heating_setpoint'
        """
        self.name = 'pmv_hook_heating_setpoint'

    def modify(self, idf, value):
        """Apply parameter ``pmv_hook_heating_setpoint`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the PMV of the hook
            (:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`).
        value : float
            The heating setpoint of the PMV, lower than the cooling one when the model is simulated. Written by
            ``param_hooks.modify_pmv_hook_heating_setpoint``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvHookHeatingSetpoint().modify(idf, -0.5)
        """
        param_hooks.modify_pmv_hook_heating_setpoint(idf, value)


class PmvHookMet:
    """OO wrapper for the parameter ``pmv_hook_met``: the metabolic rate (met) of the occupants of the setpoints of the
    PMV of the hook. A parameter of the parameters type ``'pmv hook setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvHookMet()
    p.modify(idf, 1.2)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvHookMet().name
        'pmv_hook_met'
        """
        self.name = 'pmv_hook_met'

    def modify(self, idf, value):
        """Apply parameter ``pmv_hook_met`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the PMV of the hook
            (:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`), prepared with a metabolic rate (not with that of
            the People objects, ``met=None``, the default).
        value : float
            The metabolic rate (met). Written by ``param_hooks.modify_pmv_hook_met``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvHookMet().modify(idf, 1.2)
        """
        param_hooks.modify_pmv_hook_met(idf, value)


class PmvHookClo:
    """OO wrapper for the parameter ``pmv_hook_clo``: the clothing insulation (clo) of the occupants of the setpoints of
    the PMV of the hook. A parameter of the parameters type ``'pmv hook setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvHookClo()
    p.modify(idf, 0.7)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvHookClo().name
        'pmv_hook_clo'
        """
        self.name = 'pmv_hook_clo'

    def modify(self, idf, value):
        """Apply parameter ``pmv_hook_clo`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the PMV of the hook
            (:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`), prepared with a clothing insulation (not with
            that of the People objects, ``clo=None``, the default).
        value : float
            The clothing insulation (clo). Written by ``param_hooks.modify_pmv_hook_clo``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvHookClo().modify(idf, 0.7)
        """
        param_hooks.modify_pmv_hook_clo(idf, value)


class PmvHookAirSpeed:
    """OO wrapper for the parameter ``pmv_hook_air_speed``: the air speed (m/s) of the zones of the setpoints of the PMV
    of the hook. A parameter of the parameters type ``'pmv hook setpoints'`` (accim 1.2.0).

    Usage
    -----
    Instantiate the class and call :meth:`modify` with ``idf`` and ``value``.

    Examples
    --------
    p = PmvHookAirSpeed()
    p.modify(idf, 0.3)
    """

    def __init__(self):
        """Initialize the wrapper and expose the canonical parameter name.

        Usage
        -----
        Use the instance ``name`` attribute for logging or mapping checks.

        Examples
        --------
        PmvHookAirSpeed().name
        'pmv_hook_air_speed'
        """
        self.name = 'pmv_hook_air_speed'

    def modify(self, idf, value):
        """Apply parameter ``pmv_hook_air_speed`` to an IDF in place.

        Parameters
        ----------
        idf : besos.IDF_class
            Target building model to edit, with the setpoints of the PMV of the hook
            (:func:`accim.sim.comfort_hooks.apply_pmv_hook_setpoints`), prepared with an air speed (not with that of the
            People objects, ``air_speed=None``, the default).
        value : float
            The air speed of the zone (m/s). Written by ``param_hooks.modify_pmv_hook_air_speed``.

        Returns
        -------
        None
            The function edits ``idf`` in place.

        Usage
        -----
        Call this method before executing parametric or optimisation runs.

        Examples
        --------
        PmvHookAirSpeed().modify(idf, 0.3)
        """
        param_hooks.modify_pmv_hook_air_speed(idf, value)
