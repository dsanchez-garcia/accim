Overview of parametric simulation and optimisation
==================================================

The module :mod:`accim.parametric_and_optimisation` simulates the same building many times with
different values of the parameters of its control, and analyses the results. It works with the
three kinds of control that accim adds to an EnergyPlus model: the adaptive setpoint temperatures
of the predefined comfort models, the adaptive setpoint temperatures of a custom comfort model,
and the aPMV setpoints. Since accim 1.2.0, it also works with the ePMV setpoints and with the
setpoints that a hook of the Python API of EnergyPlus calculates: those of the standard effective
temperature (SET; see `The setpoints of the SET`_), and those of the adaptive thermal heat balance
(ATHB) and of the PMV of Fanger as temperature setpoints (see `The setpoints of the ATHB and of the
PMV of a hook`_). It answers two kinds of questions:

- **How do the results respond to the parameters?** A *parametric simulation*
  (:class:`~accim.parametric_and_optimisation.main.ParametricSimulation`) simulates a plan of
  parameter combinations chosen by you, and returns one row of results per simulation.
- **Which parameter values give the best trade-offs?** In an *optimisation*
  (:class:`~accim.parametric_and_optimisation.main.OptimisationSimulation`), a genetic algorithm
  (NSGA-II by default) chooses the combinations to minimise or maximise two or more objectives,
  for example the HVAC electricity and the indoor operative temperature. The result is the set of
  non-dominated solutions (the Pareto front), from which compromise solutions can be chosen.

Both classes are set up in the same way and share the methods that read, analyse and plot the
results. The simulations are run with `besos <https://besos.uvic.ca/>`_, which also provides the
sampling methods and, through Platypus, the optimisation algorithms. The sensitivity analysis uses
SALib.

This page explains the concepts and the steps of a study. The notebooks of
:doc:`jupyter_notebooks/parametric_and_optimisation_examples/index` apply them to the sample models
of accim, and the :doc:`API reference <api/accim.parametric_and_optimisation>` documents every
argument. The dates of this page (such as *since 2026-12-29*) are those of the changes in the code of
accim. accim 1.1.0 was released on 2026-11-08: what has a later date is new in accim 1.2.0.

The steps of a study
--------------------

#. **Load and prepare the model**: read the IDF and, for exploratory runs, make the simulations
   lighter.
#. **Create the simulation object**: it adds the control of accim to the model.
#. **Choose the outputs**: what EnergyPlus writes, and how each simulation is summarised in the
   table of results.
#. **Define the parameters** and their values or ranges.
#. **Draw the plan** of a parametric simulation, or **set the objectives** of an optimisation.
#. **Run the simulations**.
#. **Analyse the results**: tables, plots, hourly indicators, sensitivity analysis and compromise
   solutions.

The sections below follow these steps with short code examples. The examples use the
custom adaptive model; the other kinds of parameters change only steps 1, 2 and 4.

1. Load and prepare the model
-----------------------------

The model is read with besos as an IDF object. accim and the parameters modify this object in
memory: the IDF file is never modified. A parametric study also takes the models that
``accim.sim.accis.load_idf()`` reads (IDF objects of eppy), but an optimisation does not (since 2026-12-26 a
``TypeError`` says it): save such a model with ``saveas()`` and read its file with ``get_building()``.

.. code-block:: python

    from besos import eppy_funcs as ef
    from accim.utils import reduce_runtime

    building = ef.get_building('my_model.idf')

    # Optional, for exploratory runs: 2 timesteps per hour and minimal shadowing, whole year
    reduce_runtime(
        idf_object=building,
        minimal_shadowing=True,
        timesteps=2,
        runperiod_begin_month=1,
        runperiod_begin_day_of_month=1,
        runperiod_end_month=12,
        runperiod_end_day_of_month=31,
    )
    # Keep the design days out of the annual results
    building.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'No'

- :func:`~accim.utils.reduce_runtime` shortens each simulation. By default it also shortens the
  run period to 1 January, so give it the run period of the whole year if you want annual
  results. A period whose end date comes before its begin date ends in the next year (from 30
  December to 2 January, 4 days). Fewer timesteps change the annual energy slightly: remove the
  call for final results.
- If the model simulates its design days (``Run Simulation for Sizing Periods = Yes``), they are
  simulated as additional environments, and the annual results read after each simulation include
  them (8,928 hours instead of 8,760 in the sample models). With ``'No'``, the design days are
  still used to size the HVAC system.
- The VRF systems that accim adds are autosized, so the model needs sizing periods (design days, or
  ``SizingPeriod:WeatherFileDays`` objects). accim enables the sizing calculations of the model, and
  warns if it has no sizing periods, since EnergyPlus would stop.

**aPMV setpoints.** For the aPMV setpoints, add an HVAC system with thermal comfort thermostats and
the aPMV control to the model before creating the simulation object, and check the inputs of the
People objects that the PMV depends on:

.. code-block:: python

    from accim.sim.apmv import (add_vrf_system, apply_apmv_setpoints,
                                set_pmv_input_parameters)

    add_vrf_system(building)
    apply_apmv_setpoints(
        building,
        output_frequencies=['hourly'],
        adaptive_coefficient_cooling=0.293,
        adaptive_coefficient_heating=-0.293,
        pmv_cooling_setpoint=0.5,
        pmv_heating_setpoint=-0.5,
        cooling_season_start='01/04',   # dd/mm, northern hemisphere
        cooling_season_end='01/10',
    )
    set_pmv_input_parameters(building, air_velocity=0.1, work_efficiency=0.0)

The cooling season is given by dates, so swap them for a location in the southern hemisphere.
:doc:`jupyter_notebooks/parametric_and_optimisation_examples/wf3_parametricsimulation_apmv_setpoints`
explains each of these settings.

2. Create the simulation object
-------------------------------

.. code-block:: python

    from accim.parametric_and_optimisation.main import ParametricSimulation

    sim = ParametricSimulation(
        buildings=[building],
        epws=['Seville.epw', 'Sydney.epw'],
        parameters_type='accim custom model',
        output_frequencies=['hourly'],
        script_type='vrf_ac',
    )

For an optimisation, use :class:`~accim.parametric_and_optimisation.main.OptimisationSimulation`
with the same arguments. ``parameters_type`` sets the kind of parameters of the study, and what
the object does to each model when it is created:

.. list-table::
   :header-rows: 1
   :widths: 22 30 48

   * - ``parameters_type``
     - When the object is created
     - Parameters that can be varied
   * - ``'accim predefined model'``
     - Adds accim to each model (:func:`~accim.sim.accis.add_accis_to_idf`)
     - ``comfort_standard``, ``category``, ``comfort_mode``, ``hvac_mode``, ``ventilation_control``,
       ``setpoint_tolerance`` and the other arguments of :func:`~accim.sim.accis.modify_accis`, with
       their names (see :doc:`4_detailed use`); since accim 1.2.0, also ``heating_setpoint_minimum`` and
       ``cooling_setpoint_maximum`` (the minimum heating setpoint and the maximum of the cooling
       setpoint of all the zones), and the limiter of the drift of the setpoints: ``drift_mode`` (the codes
       0, none; 1, ``'rate'``, the recommended mode; 2, ``'window'``, an experimental one that keeps both
       setpoints around the recent temperature of the zone, with much more energy: section 4.2.7 of
       :doc:`4_detailed use`; as options), ``max_drift_rate``, ``alpha_indoor``,
       ``delta_cool``, ``delta_heat`` and ``initial_T_rm_in``; and, in mixed mode, what decides when the
       windows open, ``mixed_mode_control`` (0, ``'default'``; 1, ``'rule'``: section 4.2.8 of
       :doc:`4_detailed use`; as options); ``ventilation_control`` 4 (the automatic opening of the windows,
       the default of mixed mode: section 4.2.8.2); and ``hvac_off_with_windows_open`` (1, neither heating nor cooling in a zone while
       its windows are open; 0, without it: section 4.2.9; as options). Since 2026-12-26, ``mixed_mode_control`` and
       ``hvac_off_with_windows_open`` with a value other than 0 are a ``ValueError``, when the parameters are
       set, for a model whose zones have thermal comfort (Fanger) thermostats, which do not follow the
       setpoint temperatures of the ACCIS through which both act (section 4.2.9)
   * - ``'accim custom model'``
     - Adds accim to each model, with the custom adaptive model
     - ``custom_slope`` (slope of the comfort temperature), ``custom_intercept`` (intercept),
       ``custom_offset`` (offset of the setpoints from the comfort temperature) and
       ``custom_lower_limit``/``custom_upper_limit`` (applicability limits of the running mean
       outdoor temperature); the offsets and limits can also be set separately for cooling and
       heating (``custom_cooling_offset``, ``custom_heating_offset``, ``custom_cooling_lower_limit``...);
       since accim 1.2.0, also ``heating_setpoint_minimum`` and ``cooling_setpoint_maximum``, the parameters of
       the limiter of the drift of the setpoints (``drift_mode``...), and the outdoor
       metric of the custom model: ``custom_outdoor_metric`` (the codes of the metrics, 0 to 7, as options),
       ``custom_alpha`` and ``custom_days`` (rounded to whole days); and the coefficients of the regimes of the
       custom model, ``custom_regime_<regime>_<field>`` (such as ``custom_regime_1_slope``), once the model has
       them
   * - ``'apmv setpoints'``
     - Applies the aPMV setpoints with the default values of ``apply_apmv_setpoints``, unless
       ``bypass_add_accis=True``
     - ``adaptive_coefficient_cooling``, ``adaptive_coefficient_heating``,
       ``pmv_cooling_setpoint``, ``pmv_heating_setpoint``, and ``adaptive_coefficient`` and
       ``pmv_setpoint`` to vary both seasons, or both setpoints (-s and +s), together; since accim 1.2.0,
       also the inputs of the PMV of the occupants: ``clothing_insulation`` (clo), ``activity_level``
       (W/person) and ``air_velocity`` (m/s); and the mixed mode of these setpoints (see below):
       ``pmv_mixed_mode`` (1, the EMS opens and closes the windows; 0, it keeps them closed; as options),
       ``pmv_mixed_mode_control`` (what decides when they open: 0, ``'default'``; 1, ``'rule'``; as options),
       ``pmv_ventilation_control`` (how much they open: 4, the automatic opening, the default; 2, by the
       difference between the temperatures; as options),
       ``pmv_ventilation_setpoint_offset`` (on the aPMV scale), ``pmv_min_outdoor_temp`` (°C),
       ``pmv_max_wind_speed`` (m/s), ``pmv_opening_factor_max_temp_diff`` and
       ``pmv_opening_factor_min_temp_diff`` (K) and ``pmv_min_opening_factor`` (0 to 1)
   * - ``'epmv setpoints'``
     - Applies the ePMV setpoints with the default values of ``apply_epmv_setpoints``, unless
       ``bypass_add_accis=True`` (since accim 1.2.0)
     - ``expectancy_factor`` (between 0.5 and 1), ``pmv_cooling_setpoint``, ``pmv_heating_setpoint`` and
       ``pmv_setpoint`` (both setpoints together), on the ePMV scale, ``clothing_insulation``,
       ``activity_level`` and ``air_velocity``, and the same parameters of the mixed mode (``pmv_mixed_mode``,
       ``pmv_mixed_mode_control``, ``pmv_max_wind_speed``...; the offset of the ventilation setpoint, on the
       ePMV scale)
   * - ``'set setpoints'``
     - Adds accim to each model, and then the setpoints of the SET
       (:func:`~accim.sim.comfort_hooks.apply_set_setpoints`) with the arguments of
       ``setpoints_arguments`` (since accim 1.2.0; see `The setpoints of the SET`_)
     - ``set_cooling_setpoint`` and ``set_heating_setpoint`` (°C of SET), or ``set_midpoint`` and
       ``set_band`` (their midpoint, °C of SET, and the width of their band, K), with which they cannot
       cross each other; ``set_met``, ``set_clo`` and
       ``set_air_speed`` (the occupants of the SET, in the models prepared with numbers of them) and
       ``set_air_speed_heating``; ``ems_relaxation`` and ``ems_slope`` (in the models with the fallback of
       the EMS, since 2026-12-10); ``clothing_insulation``, ``activity_level`` and ``air_velocity``, and
       those of each season, such as ``clothing_insulation_cooling_season`` (the schedules of the People
       objects, in the models whose hook reads the occupants from them: see `The occupants of the People
       objects as parameters`_); and the arguments of the ACCIS that act on the setpoints of a hook:
       ``setpoint_tolerance``, ``setpoint_accuracy``, ``heating_setpoint_minimum``,
       ``cooling_setpoint_maximum``, ``hvac_mode``, ``ventilation_control`` and the other arguments of
       mixed mode, and the limiter of the drift of the setpoints (``drift_mode``...)
   * - ``'sun2026 setpoints'``
     - Adds accim to each model, and then the causal SET band of comfort standard 24
       (:func:`~accim.sim.comfort_hooks.apply_sun2026_setpoints`) with the arguments of
       ``setpoints_arguments`` (since accim 1.2.0)
     - ``tsv_limit`` (0.5, 0.7 or 1.0, as options), ``set_offset`` (K of SET, in comfort mode 2),
       ``set_air_speed_heating``, ``ems_relaxation`` and ``ems_slope`` (in the models with the fallback
       of the EMS), the same parameters of the schedules of the People objects (its hook always reads
       the occupants from them), and the same arguments of the ACCIS
   * - ``'athb setpoints'``
     - Adds accim to each model, and then the setpoints of the adaptive thermal heat balance
       (:func:`~accim.sim.comfort_hooks.apply_athb_setpoints`) with the arguments of
       ``setpoints_arguments`` (since accim 1.2.0; see `The setpoints of the ATHB and of the PMV of a
       hook`_)
     - ``athb_cooling_setpoint`` and ``athb_heating_setpoint`` (of the ATHB_PMV), ``athb_met`` and
       ``athb_air_speed`` (the occupants of the ATHB, in the models prepared with numbers of them),
       ``athb_clo`` (a clothing insulation, instead of that of the behavioural adaptation),
       ``activity_level`` and ``air_velocity`` and those of each season (in the models whose hook reads
       the metabolic rate or the air speed from the People objects), and the same arguments of the ACCIS
   * - ``'pmv hook setpoints'``
     - Adds accim to each model, and then the PMV of Fanger as temperature setpoints
       (:func:`~accim.sim.comfort_hooks.apply_pmv_hook_setpoints`) with the arguments of
       ``setpoints_arguments`` (since accim 1.2.0)
     - ``pmv_hook_cooling_setpoint`` and ``pmv_hook_heating_setpoint`` (of the PMV), ``pmv_hook_met``,
       ``pmv_hook_clo`` and ``pmv_hook_air_speed`` (the occupants of the PMV, in the models prepared
       with numbers of them), the parameters of the schedules of the People objects of
       ``'set setpoints'`` (in the models whose hook reads the occupants from them, as it does by
       default), and the same arguments of the ACCIS

``sim.get_available_parameters()`` lists the names. The parameters have the names of the arguments
of :mod:`accim.sim` since accim 1.0.0; their names of accim 0.x (``ComfStand``, ``CustAST_m``,
``'PMV setpoint'``...) still work, with a ``DeprecationWarning``, and the results of accim 0.x get
the new names when they are loaded (see :doc:`9_migration_guide`). The parameters of the accim models set the
arguments of all the occupied zones (each zone has them in its EMS program ``SetInputData_<zone>``).
``clothing_insulation``, ``activity_level`` and ``air_velocity`` set the schedules of all the People objects
with :func:`~accim.sim.apmv.set_pmv_input_parameters`, and warn outside the ranges in which ISO 7730:2025
(section 4) uses the PMV: 0 to 2 clo (and above 1.5 clo, with which ASHRAE 55-2020 does not use it), 0.8 to 4 met
(82.8 to 417.6 W/person, with a body surface area of 1.8 m², as in EnergyPlus) and 0 to 1 m/s
(:data:`accim.constants.PMV_INPUT_RANGES`). With the ePMV setpoints with ``metabolic_correction=True``,
``activity_level`` is not a parameter: the EMS programs of the correction read the activity level of the People
objects from their schedules and set it in each timestep, so
:func:`~accim.sim.apmv.set_pmv_input_parameters` raises a ``ValueError`` (set the activity level before applying
the setpoints, in the model of the study). The metrics of ``custom_outdoor_metric`` that the EMS calculates begin
with the running mean of ASHRAE 55 of EnergyPlus, unless the model was given the weather file with
``modify_accis(..., custom_outdoor_metric=..., epw=...)`` before the study (``'monthly_mean'`` needs it).
The parameter ``comfort_standard`` cannot give comfort standard 24 (INT Sun2026 SET) to a model: its setpoints
are those of a hook, whose objects the model needs (a ``ValueError``; the parameters type
``'sun2026 setpoints'``, below, prepares the models with them). In a model whose zones have it (an output IDF
of ``AddAccis`` with comfort standard 24, since 2026-12-10), ``category`` and ``comfort_mode`` cannot change
those of its zones, which are those of its hook (a ``ValueError`` too).
``accim.parametric_and_optimisation.parameters`` also has a class for each of them, which applies it to a model
(``Clo``, ``Met``, ``AirVelocity``, ``ExpectancyFactor``, ``AdaptiveCoefficientCooling``,
``AdaptiveCoefficientHeating``, ``CustAST_metric``, ``CustAST_alpha``, ``CustAST_days``, ``HeatingSetpointMinimum``
and ``CoolingSetpointMaximum``, besides those of the other parameters).
The regimes of the custom model (``custom_regimes``, section 4.2.4 of :doc:`4_detailed use`) depend on the model, so
their coefficients are parameters once the model has them: give them with
``modify_accis(sim.building, comfort_standard=99, comfort_mode=3, custom_regimes=[...])`` before
``set_parameters``, whose dictionary can then have ``custom_regime_<regime>_<field>``, where the field is
``slope``, ``intercept``, ``cooling_offset``, ``heating_offset``, ``cooling_lower_limit``, ``cooling_upper_limit``,
``heating_lower_limit`` or ``heating_upper_limit`` of :class:`~accim.sim.arguments.CustomRegime`; each one sets that
coefficient of the regime in all the zones, which keeps its condition. ``custom_regime_parameters(n)`` gives the
classes of the coefficients of the first ``n`` regimes (``CustAST_m_1``, ``CustAST_n_1``, ``CustAST_ACSToffset_1``,
``CustAST_AHSToffset_1``, ``CustAST_ACSTall_1``, ``CustAST_ACSTaul_1``, ``CustAST_AHSTall_1``, ``CustAST_AHSTaul_1``,
``CustAST_m_2``...).
The comfort standards defined by their data (section 4.2.5 of :doc:`4_detailed use`) are options of
``comfort_standard`` once they are registered (before sampling the plan): the plans keep their categories and comfort
modes only, the models get their EMS code, the zones get their outdoor metric (which the EMS begins with the running
mean of ASHRAE 55 of EnergyPlus, if it calculates it) and the parallel simulations, which run in other processes, get
the comfort standards of the registry.
For the aPMV and ePMV setpoints, apply them yourself
with explicit values, as in step 1 (for the ePMV, with ``apply_epmv_setpoints()``, section 4.8 of
:doc:`4_detailed use`), and pass ``bypass_add_accis=True``: the parameters of the study
then replace only the values they vary, and the object does not apply the setpoints again.

The parameters of the mixed mode of the setpoints based on the PMV (since 2026-12-24; ``mixed_mode=True`` in
:func:`~accim.sim.apmv.apply_apmv_setpoints` and :func:`~accim.sim.apmv.apply_epmv_setpoints`, with which the EMS
opens and closes the windows of the occupied zones, whose thermostats have no setpoints while their windows are open)
are its arguments with the prefix ``pmv_``: ``pmv_max_wind_speed`` sets ``max_wind_speed`` in all the zones in mixed
mode, and so on (their classes are ``PmvMixedMode``, ``PmvMixedModeControl``, ``PmvMaxWindSpeed``...). The prefix
tells them from the parameters of the accim models (``mixed_mode_control``, ``max_wind_speed``...), which are not
parameters of these setpoints. A model without the mixed mode gets it from any of them, with the defaults of its
arguments, before the value is set, so the simulations of a study are the same ones whether its model has the mixed
mode or not. ``pmv_mixed_mode`` takes 1 and 0: with 0, the EMS keeps the windows closed and the zones are
air-conditioned only (as with ``hvac_mode`` 0 of the accim models), in a model that is still prepared for the mixed
mode; it is not the model without the mixed mode (``mixed_mode=False``), whose windows keep the control of the model.
The parameters of a simulation are applied one after the other, and these can come in any order in the dictionary of
``set_parameters``.
``pmv_opening_factor_max_temp_diff`` and ``pmv_opening_factor_min_temp_diff`` (6 and 1 K by default) are not checked
against each other: with the first one below the second one, the opening factor is a step at the first one (the
windows open fully below it, and by ``pmv_min_opening_factor`` from it). These three are those of ventilation control
2. With the automatic opening, the default, they change nothing, so the simulations that differ only in them have the
same results: vary them with ``pmv_ventilation_control`` 2 (a parameter with one option), or in a model whose setpoints
were applied with ``ventilation_control=2``. ``set_parameters`` warns if no simulation of the study has it.
To choose the outputs of the mixed mode in step 3 (``Ventilation Hours_<zone>``, ``Window Opening Factor_<zone>``...),
apply the setpoints with ``mixed_mode=True`` to the model of the study, which then has them; those that are removed from
it do not come back with these parameters (``pmv_mixed_mode_control`` requests those of the rule, such as
``Window Decision_<zone>``, in the zones that get the rule from it, and ``pmv_ventilation_control`` those of the
automatic opening).

The arguments of the ACCIS that a study does not vary keep the values that the models have. In those that the
object prepares, they are comfort standard 1, category 1, comfort mode 2 and HVAC mode 2 (with the custom model, comfort
standard 99, category 80 and comfort mode 3), and the default values of ``AddAccis`` for the others: the automatic
opening of the windows, with which they open only as much as each zone needs (``ventilation_control`` 4, section 4.2.8.2
of :doc:`4_detailed use`), a tolerance of the setpoints of 0.1 K, a minimum outdoor temperature offset of 50 K, a maximum
wind speed of 50 m/s... Until accim 1.1.0, these four were those of :func:`~accim.sim.accis.add_accis_to_idf`:
ventilation control 0, which opens the windows in full, 0.25 K, and 7 K and 6 m/s, with which they stay closed in cold or
windy weather. (The models of ``AccimPredefModelsParamSim`` already had the other three as now: only their ventilation
control was 0, so ``ventilation_control=0`` alone gives the former one.) In a year in Seville, the HVAC system of the sample model of two zones in mixed mode uses 7,405 kWh of
electricity with the present ones and 10,167 kWh with those; and 10,211 kWh with ventilation control 0 and the other three
as now, since the windows then cool the zones too much in cold weather: its coils give them 1,964 kWh of heat, instead of
2 kWh with the present ones and 143 with those (EnergyPlus 25.1). For other values, set them before the simulations, or
give each one as a parameter with one option (the custom model has no parameters for these four):

.. code-block:: python

    from accim.sim.accis import modify_accis

    for building in sim.buildings:
        modify_accis(building, ventilation_control=0, setpoint_tolerance=0.25, min_outdoor_temp_offset=7,
                     max_wind_speed=6)

Natural ventilation (``hvac_mode`` 1) does not have the automatic opening: its simulations have ventilation control 0,
unless the study or the model has 1. The arguments of the opening factor (``opening_factor_max_temp_diff``,
``opening_factor_min_temp_diff`` and ``min_opening_factor``) are for natural ventilation and for the ventilation controls
2 and 3 of mixed mode: ``set_parameters`` warns if a study varies them and no simulation has any of these.

A model that already has the ACCIS when the object is created (from :func:`~accim.sim.accis.add_accis_to_idf` and
:func:`~accim.sim.accis.modify_accis`, or an output IDF of ``AddAccis``) keeps its arguments, with
``bypass_add_accis=True`` and without it. If ``hvac_mode`` is a parameter of the study, the zones that get another HVAC
mode in a simulation also get the arguments of its natural ventilation that ``modify_accis(building, hvac_mode=...)``
gives them (since 2027-01-01):

- The output IDFs in full air-conditioning have a minimum outdoor temperature offset of 7 K and a maximum wind speed of
  6 m/s, which they do not use. In natural ventilation and in mixed mode, their zones get the defaults of ``AddAccis``,
  50 K and 50 m/s, unless the user gave them other values. Before, those of a study kept 7 K and 6 m/s, with which the
  windows stay closed in cold or windy weather.
- The zones with ventilation control 0, the default of full air-conditioning and of natural ventilation, get that of
  mixed mode with ``hvac_mode`` 2: the automatic opening of the windows, 4. ``set_parameters`` warns of it. Before, they
  kept 0, with which their windows open in full: give ``ventilation_control=[0]`` as a parameter too to keep it.

In a year of the sample model of two zones in Seville (ASHRAE 55, EnergyPlus 25.1), the HVAC system of the simulations in
mixed mode uses 6,463 kWh of electricity. Before, it used 8,389 kWh in a study of the output IDF in full
air-conditioning, and 7,707 kWh in one of the output IDF in natural ventilation. The simulation in natural ventilation of
the first study has some window open for 6,511 hours, and for 6,211 before.

A model that is already in mixed mode with ventilation control 0, such as that of
:func:`~accim.sim.accis.add_accis_to_idf`, keeps it in such a study, with another warning.

The other arguments are passed to :func:`~accim.sim.accis.add_accis_to_idf`, which has the same
names (those of accim 0.x, such as ``ScriptType`` or ``output_freqs``, still work, with a
``DeprecationWarning``). ``script_type`` is ``'vrf_ac'`` (VRF system, fully air-conditioned), ``'vrf_mm'`` (VRF
system with mixed-mode operation) or ``'ex_ac'`` (the existing HVAC system of the model, fully
air-conditioned). With ``'ex_ac'``, the arguments ``existing_hvac_operative_temperature_control``,
``existing_hvac_radiant_setpoints``, ``existing_hvac_availability_schedule``,
``existing_hvac_widen_outdoor_temperature_limits`` and ``existing_hvac_ideal_loads_backup`` adapt the existing HVAC
system so that it keeps the operative temperature between
the setpoints (section 4.1.1 of :doc:`4_detailed use`). Mixed-mode operation needs a model with natural ventilation: calculated
(AirflowNetwork), or given by ``ZoneVentilation:WindandStackOpenArea`` or
``ZoneVentilation:DesignFlowRate`` objects, whose opening accim controls; see :doc:`4_detailed use`.
With ``'vrf_ac'`` and ``'ex_ac'``, accim does not change the natural ventilation of the model, so
the windows that are open in it stay open, except on the design days, when they are closed so that
EnergyPlus sizes the HVAC systems with them closed (section 4.1.3 of :doc:`4_detailed use`): to
simulate such a model fully air-conditioned with its windows closed on all the days, use ``'vrf_mm'``
and ``hvac_mode`` 0 (as WF1 and WF4 do), or close them in the model (as the aPMV examples do). The custom
model has no parameter ``hvac_mode``: give it to the models with ``modify_accis(building, hvac_mode=0)``, as above.

Several models can be simulated in the same study (``buildings=[building_a, building_b]``): each one
is identified by its file name, and the plan gets an ``idf`` column.

The setpoints of the SET
^^^^^^^^^^^^^^^^^^^^^^^^

Since accim 1.2.0, the setpoints of a study can be those of the standard effective temperature (SET):
with ``'set setpoints'``, the operative temperatures whose SET is a heating and a cooling setpoint of
the SET (section 4.9.2 of :doc:`4_detailed use`); with ``'sun2026 setpoints'``, those of the causal SET
band of Sun, Brager and Schiavon (2026), comfort standard 24 (section 4.9.3). EnergyPlus has no
thermostat of the SET: a hook of the Python API of EnergyPlus calculates the setpoints with
pythermalcomfort and gives them to the ACCIS in each timestep, so these studies need
``pip install "accim[comfort]"`` (Python 3.11 or later) and models of EnergyPlus 24.2 or later.

.. code-block:: python

    sim = ParametricSimulation(
        buildings=[building],
        epws=['Seville.epw'],
        parameters_type='set setpoints',
        output_frequencies=['hourly'],
        script_type='vrf_ac',
        # The values that the parameters of the study do not change
        setpoints_arguments={'set_cooling_setpoint': 27, 'set_heating_setpoint': 21,
                             'met': 1.1, 'clo': 0.5, 'air_speed': 0.1},
    )
    # ... the outputs and the readers, as in step 3
    sim.set_parameters(accis_params_dict={'set_cooling_setpoint': [25, 26, 27, 28],
                                          'set_clo': [0.5, 0.7]})
    sim.set_problem()
    sim.sampling_full_set()
    results = sim.run_parametric_simulation(out_dir='set_results', processes=4)

- ``setpoints_arguments`` is a dictionary with the arguments of the function that prepares the models
  (:func:`~accim.sim.comfort_hooks.apply_set_setpoints` or
  :func:`~accim.sim.comfort_hooks.apply_sun2026_setpoints`, but for the model and
  ``output_frequencies``, which is that of the study): the values of the models that the parameters of
  the study do not change. The setpoints of the SET of ``'set setpoints'`` have no defaults, so both
  are needed. ``'sun2026 setpoints'`` needs none: by default, the band of TSV ±0.5, with the metabolic
  rate, the clothing insulation and the air speed of the People objects of each zone.
- The object first adds accim to each model, as with the accim models and with the same arguments
  (``script_type``, ``report_long_term_discomfort``...), and then the setpoints. With
  ``bypass_add_accis=True``, the models already have the ACCIS (for instance, with other arguments of
  ``modify_accis``): those that also have the setpoints, prepared with one of those functions, are
  simulated as they are (leave ``setpoints_arguments`` as ``None``), and the others get them.
- The model keeps the arguments of its hook (section 4.9.2 of :doc:`4_detailed use`), which the
  parameters change: ``set_cooling_setpoint`` and ``set_heating_setpoint`` are the setpoints of the SET
  (``set_midpoint`` and ``set_band`` change both, see below);
  ``set_met``, ``set_clo`` and ``set_air_speed`` are the arguments ``met``, ``clo`` and ``air_speed`` of
  the occupants, in the models prepared with numbers of them (with ``None``, the hook reads them from
  the schedules of the People objects, whose parameters are ``activity_level``,
  ``clothing_insulation`` and ``air_velocity``: see `The occupants of the People objects as
  parameters`_); ``set_air_speed_heating`` is
  ``air_speed_heating``, for the fans that the occupants control. ``tsv_limit`` and ``set_offset`` are
  those of comfort standard 24 (the half-width of the band of TSV, and the offset from the neutral SET
  of 23.6 °C in comfort mode 2), and ``ems_relaxation`` and ``ems_slope`` those of the fallback of the
  EMS, with either parameters type (below). ``set_parameters`` tries each parameter, with its options
  or the limits of its range, in a copy
  of each model, and raises a ``ValueError`` for those that a model cannot take.
- The arguments of the ACCIS that act on the setpoints of a hook are parameters too (the tolerance and
  the rounding of the setpoints, their minimum and maximum, the mixed mode and the limiter of their
  drift). The comfort standard, the category and the comfort mode of the zones are not: the setpoints
  of the hook replace theirs (only the comfort temperature and the applicability limits of the outputs
  stay those of the comfort standard of the zones).
- The heating setpoint of the SET must be lower than the cooling one in each simulation.
  ``sampling_full_set()`` leaves the other combinations out, ``run_parametric_simulation`` stops before
  simulating a plan that has them, and ``set_parameters`` warns when the values of both setpoints
  overlap. In an optimisation, give them ranges that do not overlap (an evaluation with crossed
  setpoints fails), or give the setpoints by their midpoint and the width of their band, as below.
- ``set_midpoint`` (°C of SET) and ``set_band`` (K of SET, greater than 0) are the same two setpoints
  with other coordinates: the heating setpoint of the SET is ``set_midpoint - set_band/2`` and the
  cooling one ``set_midpoint + set_band/2``, which cannot cross each other whatever both values are. So
  the ranges of an optimisation and the plans of the samplings that take ranges (the Latin hypercube,
  Sobol, Morris) need no care, and each parameter has a meaning of its own: where the band is, and how
  wide. With one of them alone, the other is that of the setpoints of the model (those of
  ``setpoints_arguments``). A study takes the setpoints or their midpoint and band, not both:
  ``set_parameters`` raises a ``ValueError`` otherwise, since the setpoints of each simulation would
  depend on the order of the parameters.

  .. code-block:: python

      optim.set_parameters(accis_params_dict={'set_midpoint': (22.0, 26.0),   # °C of SET
                                              'set_band': (2.0, 8.0)})        # K of SET
- The outputs of the hook are EMS outputs, which the readers and the objectives can take as the other
  variables: ``SETsaturated_<zone>`` (the hours with a setpoint at a limit of its range),
  ``SET_<zone>`` (the SET of each zone; with the table of ``'set setpoints'`` too, since 2026-12-23),
  ``SET Heating Setpoint_<zone>`` and ``SET Cooling Setpoint_<zone>`` (the setpoints of the SET of each
  simulation, °C of SET, since 2026-12-23: with them and ``SET_<zone>`` among the outputs of a study,
  the hourly results of a simulation show the SET of each zone within its band), the inputs of that SET
  as the hook used them (``SET Input Air Temperature_<zone>``, ``SET Input Mean Radiant
  Temperature_<zone>``, ``SET Input Air Speed_<zone>``, ``SET Input Relative Humidity_<zone>``, ``SET
  Input Metabolic Rate_<zone>``, ``SET Input Clothing Insulation_<zone>`` and ``SET Input
  Posture_<zone>``, since 2026-12-23: section 4.9.2 of :doc:`4_detailed use`) and, with
  comfort standard 24, ``TSV_causal_<zone>`` and ``HoursInCausalBand_<zone>`` (the occupied hours with
  the SET within the band). The reducers ``hours_in_causal_band``, ``mean_causal_tsv`` and
  ``hours_at_setpoint_limit`` read them, and the reader ``SetComfort`` makes the objectives and the
  constraints of an optimisation of them (*The comfort of the setpoints of the SET* in step 3, and step
  5). The short test simulation that lists the available outputs (step 3) runs with EnergyPlus alone,
  without the hook, since only the names of the outputs are read from it.

**The sensitivity analysis.** The parameters of the setpoints of the SET are ranges of
``sampling_sobol`` and ``sampling_morris`` as those of the other parameters types, and
``run_sensitivity_analysis`` and ``run_sensitivity_analysis_by_epw`` take their results (see *Sensitivity
analysis* below). Give the setpoints by ``set_midpoint`` and ``set_band``: every row of those plans can
then be simulated, whereas with the ranges of ``set_cooling_setpoint`` and ``set_heating_setpoint`` a plan
is valid only if the two ranges do not overlap (``run_parametric_simulation`` stops before simulating a
plan with crossed rows). With comfort standard 24, ``set_offset`` (comfort mode 2) is a range, and so are
``ems_relaxation`` and ``ems_slope`` with the fallback of the EMS of either parameters type; ``tsv_limit``
takes three values only (0.5,
0.7 and 1.0), so it is a list of options and not a parameter of these plans (``set_parameters`` raises a
``ValueError`` for a range of it, whose samples between those values could not be simulated).

.. code-block:: python

    sim.set_parameters(accis_params_dict={'set_midpoint': (22.0, 26.0),   # where the band is, °C of SET
                                          'set_band': (2.0, 8.0),         # how wide it is, K of SET
                                          'set_clo': (0.4, 1.0)})
    sim.set_problem()
    sim.sampling_morris(num_samples=10, seed=1)  # 10 x (3 + 1) = 40 simulations, the same in every run
    sim.run_parametric_simulation(out_dir='set_sensitivity', processes=4)
    indices = sim.run_sensitivity_analysis()     # the method and the levels of the plan (Morris, 4)
    indices['Cooling:Electricity']['mu_star']    # the mean absolute effect of each parameter

With a narrow band, or a high one, the heating setpoint of the SET is high too: with the sample model
(whose windows open above 24 °C; occupants of 1.1 met, 0.5 clo and 0.1 m/s), a midpoint from 23 to
26 °C of SET and a band from 2 to 6 K, the rows with a heating setpoint of 23 °C of SET or more needed
heating on 15 July in Seville (116 MJ with setpoints of 25 and 27 °C of SET, whose cooling energy was
144 MJ), and those with 20 or 21 °C did not. Read the heating and the cooling energy of such a study
together.

**The time of the simulations.** besos runs each simulation of a model whose setpoints are those of a
hook with the API backend of accim (section 4.9 of :doc:`4_detailed use`), in a process of its own,
with the hook made from the arguments that the model keeps. The EMS programs of the model run in
Python there, so each simulation takes longer than with EnergyPlus alone: some 9 s more whatever its
length with ``'set setpoints'`` (the new process, which imports pythermalcomfort, and the model read
and written again) and some 15 s with ``'sun2026 setpoints'``, whose hook calculates the SET by
bisection in each timestep, also in those of the design days of the sizing; and more time for each
simulated day. With the sample model of two zones in Seville (EnergyPlus 25.1, hourly outputs; measured
on 2026-12-10 with Python 3.14 on Windows), a year took 61 to 64 s with ``'set setpoints'`` (with its
default method, the table of the setpoints) and about 2 min with ``'sun2026 setpoints'``, against 34 s
with EnergyPlus alone; two days of July took 11 to 12 s and 17 s, against 2.2 s (since 2026-12-23,
the hook of ``'set setpoints'`` also calculates the SET of each zone in each timestep with its table,
and reports its inputs: some 7 s more in a year of a model with two zones and 6 timesteps per hour,
section 4.9.2 of :doc:`4_detailed use`). In a parametric simulation of
four rows, each row took 13 s for those two days and 61 s for the year with ``'set setpoints'``
(measured on 2026-12-09). Simulate one row first, and plan the size of the study with its time.

Before each simulation, besos writes its model with eppy, with every parameters type. eppy 0.6.1 and
later, the versions that ``pip`` installs today, write the units of each field in its comment, and
take half a minute to write a model as the sample one with the ACCIS (34 s with eppy 0.6.7; eppy 0.5.69
writes it without the units in 0.1 s). So accim writes the models of a study with the units of their
fields read from a table, with which eppy 0.6 writes the same files, byte by byte, in 0.4 s (section
4.9 of :doc:`4_detailed use`): the times above are the same with eppy 0.5.69 and with eppy 0.6.7. The
argument ``idf_writer`` of ``ParametricSimulation`` and ``OptimisationSimulation`` chooses it:
``'eppy_units_table'`` (the default) or ``'eppy'``, eppy as it is, with which each simulation takes
those 34 s more with eppy 0.6.7 (twice with a hook, whose process writes the model again).

With ``'sun2026 setpoints'`` and ``setpoints_arguments={'ems_fallback': True}``, the models need no
hook: their EMS code gives the setpoints from the SET of the Pierce model of EnergyPlus (section 4.9.3
of :doc:`4_detailed use`, which measures how they differ from those of the hook), EnergyPlus runs them
alone, and their simulations take as long as those of the other parameters types (37 s for that year,
and 44 to 46 s for each row of a parametric simulation of it, some seconds less since 2027-01-01, when
the copy of the model of each row became faster). It is the route for the large studies and the
optimisations of comfort standard 24:

.. code-block:: python

    optim = OptimisationSimulation(
        buildings=[building],
        epws=['Seville.epw'],
        parameters_type='sun2026 setpoints',
        output_frequencies=['hourly'],
        script_type='vrf_ac',
        setpoints_arguments={'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True},
    )
    # ... the outputs and the readers, as in step 3
    optim.set_parameters(accis_params_dict={'set_offset': (1.0, 4.0)})   # 23.6 °C of SET ± 1 to 4 K

Since 2026-12-10, ``'set setpoints'`` has the same fallback, for the models whose hook reads the occupants
from the People objects with the mean radiant temperature of each zone (section 4.9.2 of
:doc:`4_detailed use`, with what it needs and how its setpoints differ from those of the hook):

.. code-block:: python

    parametric = ParametricSimulation(
        buildings=[building],
        epws=['Seville.epw'],
        parameters_type='set setpoints',
        output_frequencies=['hourly'],
        script_type='vrf_ac',
        setpoints_arguments={'set_cooling_setpoint': 27, 'set_heating_setpoint': 21,
                             'method': 'bisection', 'tr_mode': 'zone', 'ems_fallback': True},
    )
    # ... the outputs and the readers, as in step 3
    parametric.set_parameters(accis_params_dict={'set_midpoint': (23.0, 25.0), 'set_band': (4.0, 8.0)})

Its parameters are the setpoints of the SET (``set_cooling_setpoint`` and ``set_heating_setpoint``, or
``set_midpoint`` and ``set_band``), ``ems_relaxation`` and ``ems_slope``, those of the schedules of the
People objects, from which both the hook and the Pierce model of EnergyPlus read the occupants (`The
occupants of the People objects as parameters`_), and those of the ACCIS; ``set_met``, ``set_clo``,
``set_air_speed`` and ``set_air_speed_heating`` are not, and ``set_parameters`` says so. The modifiers
write the programs of the feedback again in each model, with its setpoints of the SET, relaxation and
slope. No hook checks the setpoints of these models, so before EnergyPlus simulates one whose heating
setpoint of the SET is not lower than the cooling one, accim raises the ``ValueError`` that the hook would
have raised (in the optimisations, whose values are not known beforehand; the plans of
``run_parametric_simulation`` are checked before the simulations, as those of the other models). With
models of an EnergyPlus version before 24.2, whose Python API cannot run the hooks, the fallback of
either parameters type is the route that the error of the simulation object names.

:doc:`jupyter_notebooks/parametric_and_optimisation_examples/11_set_setpoints_parametric_and_optimization`
runs two of these studies on a sample model: a parametric simulation of ``'set setpoints'`` with the
hook, and an optimisation of ``'sun2026 setpoints'`` with the fallback of the EMS, whose objectives are
the energy and the mean absolute causal TSV of the occupied hours (``SetComfort``, step 5). The first
one is in mixed mode, with the automatic opening of the windows (``ventilation_control`` 4), and the
notebook draws two weeks of the hourly results of two of its simulations
(``get_hourly_df_parametric``): the operative temperature of the zones with their heating, cooling and
ventilation setpoints, the electricity for heating and cooling, and the air changes of the natural
ventilation. The second one is in full air-conditioning.

The setpoints of the ATHB and of the PMV of a hook
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Since accim 1.2.0, the setpoints of the two other hooks of accim are parameters types too:
``'athb setpoints'``, those of the adaptive thermal heat balance (ATHB, section 4.9.1 of
:doc:`4_detailed use`), and ``'pmv hook setpoints'``, the PMV of Fanger as temperature setpoints (section
4.9.4). Their studies are as those of the setpoints of the SET, above: the object adds accim to each
model, and then the setpoints (:func:`~accim.sim.comfort_hooks.apply_athb_setpoints` or
:func:`~accim.sim.comfort_hooks.apply_pmv_hook_setpoints`) with the arguments of
``setpoints_arguments``; the model keeps the arguments of its hook, which the parameters change; and
besos runs each simulation with the API backend of accim, in a process of its own, with the hook made
from the arguments that the model keeps. So they also need ``pip install "accim[comfort]"`` (Python
3.11 or later) and models of EnergyPlus 24.2 or later.

.. code-block:: python

    sim = ParametricSimulation(
        buildings=[building],
        epws=['Seville.epw'],
        parameters_type='pmv hook setpoints',
        output_frequencies=['hourly'],
        script_type='vrf_ac',
        # The occupants as numbers, whose parameters are pmv_hook_met, pmv_hook_clo and pmv_hook_air_speed
        # (by default, the hook reads those of the People objects, whose parameters are their schedules)
        setpoints_arguments={'met': 1.2, 'clo': 0.6, 'air_speed': 0.1},
    )
    # ... the outputs and the readers, as in step 3
    sim.set_parameters(accis_params_dict={'pmv_hook_cooling_setpoint': [0.2, 0.5, 0.7],
                                          'pmv_hook_clo': [0.5, 1.0]})
    sim.set_problem()
    sim.sampling_full_set()
    results = sim.run_parametric_simulation(out_dir='pmv_hook_results', processes=4)

- ``setpoints_arguments`` has the arguments of the function of the parameters type, but for the model
  and ``output_frequencies``. Both functions have defaults for all of them, so it can be ``None``:
  setpoints of −0.5 and 0.5; with the ATHB, 1.1 met, 0.1 m/s and the clothing insulation of its
  behavioural adaptation (``clo='adaptive'``); and with the PMV, the metabolic rate, the clothing
  insulation and the air speed of the People objects of each zone.
- ``athb_cooling_setpoint`` and ``athb_heating_setpoint`` are the setpoints of the ATHB_PMV, and
  ``athb_met``, ``athb_air_speed`` and ``athb_clo`` the arguments ``met``, ``air_speed`` and ``clo`` of
  its occupants. ``pmv_hook_cooling_setpoint`` and ``pmv_hook_heating_setpoint`` are the arguments
  ``pmv_cooling_setpoint`` and ``pmv_heating_setpoint`` of
  :func:`~accim.sim.comfort_hooks.apply_pmv_hook_setpoints`, and ``pmv_hook_met``, ``pmv_hook_clo`` and
  ``pmv_hook_air_speed`` its ``met``, ``clo`` and ``air_speed``. These names begin with ``pmv_hook_``
  because ``pmv_cooling_setpoint``, ``pmv_heating_setpoint`` and ``pmv_setpoint`` are the parameters of
  ``'apmv setpoints'`` and ``'epmv setpoints'``, which are other setpoints: those of the Fanger
  thermostats, the PMV that EnergyPlus calculates, without a hook.
- These parameters of the occupants are those of the models prepared with numbers of them. Those that
  the hook reads from the People objects (``met=None``...) are the schedules of the model, whose
  parameters are others (``activity_level``, ``clothing_insulation_cooling_season``...: see `The
  occupants of the People objects as parameters`_), and ``set_parameters`` raises a ``ValueError`` for
  ``pmv_hook_met`` and the like in those models. ``athb_clo`` is a clothing insulation that takes the
  place of that of the behavioural adaptation of the ATHB. The values of the parameters of a study are
  numbers, so ``'adaptive'`` cannot be an option of ``athb_clo``: to compare both, simulate the model
  prepared with ``'adaptive'`` in a study without that parameter.
- The heating setpoint must be lower than the cooling one in each simulation, as with those of the SET:
  ``sampling_full_set()`` leaves the other combinations out, ``run_parametric_simulation`` stops before
  simulating a plan that has them, and ``set_parameters`` warns when the values of both setpoints
  overlap. These setpoints have no midpoint and band parameters: in the samplings that take ranges, the
  sensitivity analysis and the optimisations, give them ranges that do not overlap, such as
  ``(-1.0, -0.2)`` and ``(0.2, 1.0)``.
- The arguments of the ACCIS that act on the setpoints of a hook are parameters too, as with the
  setpoints of the SET. The other arguments of the hooks (``tr_mode``, ``relative_air_speed``, and the
  tolerance, the iterations and the range of the bisection) are those of ``setpoints_arguments`` in all
  the simulations of the study.
- With ``bypass_add_accis=True``, the models that already have the setpoints of the parameters type,
  prepared with its function, are simulated as they are (leave ``setpoints_arguments`` as ``None``), and
  those with the ACCIS alone get them. A model with the setpoints of another hook is refused, as one
  prepared before accim kept the arguments of the hooks (prepare it again).
- The outputs of the hooks are EMS outputs, which the readers and the objectives can take as the other
  variables: ``ATHB_PMV_<zone>``, ``ATHB_clo_<zone>``, ``ATHB_met_<zone>`` and
  ``ATHB_saturated_<zone>`` (the hours with a setpoint at a limit of its range), and ``HookPMV_<zone>``
  and ``HookPMVsaturated_<zone>``. The reducer
  :func:`~accim.parametric_and_optimisation.objectives.hours_at_setpoint_limit` reads the hours with a
  setpoint at a limit of both hooks (step 3).

These hooks calculate their setpoints by bisection in each timestep (about ten ATHB_PMV or PMV for each
zone and timestep), so each simulation takes longer than with EnergyPlus alone. With the sample model
of two zones in Seville (EnergyPlus 25.1, hourly outputs; measured on 2026-12-10 with Python 3.14 on
Windows, as the times of the setpoints of the SET above), a year took 2 min 15 s with
``'athb setpoints'`` and 3 min 3 s to 3 min 13 s with ``'pmv hook setpoints'`` (with the occupants of
the People objects, and with numbers of them), against 34 s with EnergyPlus alone; two days of July
took 18 s and 22 to 23 s, against 2.2 s. A bisection of these hooks takes longer than that of the SET
since 2026-12-10 (0.57 and 0.99 ms, against 0.43 ms). Simulate one row first, and plan the size of the
study with its time.

Since 2026-12-12, the graphical user interface runs basic studies of these four parameters types (those
of the setpoints of the SET, above, and these two) in its tab of the parametric study: the full set of
the options of their parameters or a Latin hypercube sample of their ranges, with the arguments of
``setpoints_arguments`` in the fields of its form and the sums of some meters as the results
(:ref:`graphical-user-interface`).

The occupants of the People objects as parameters
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The hooks read from the People objects the inputs of the occupants of which they get no number: the
metabolic rate (their activity level schedule), the clothing insulation (their clothing insulation
schedule, or that of the dynamic clothing model of ASHRAE 55) and the air speed (their air velocity
schedule). The hook of comfort standard 24 always reads the three, and that of the PMV by default; that
of the SET reads those given as ``None`` (``met``, ``clo`` or ``air_speed``, with
``method='bisection'``), and that of the ATHB the metabolic rate and the air speed given as ``None``
(never the clothing insulation, which is a number or that of its behavioural adaptation). Since accim
1.2.0, those occupants are parameters too, through their schedules: the parameters of the inputs of
the PMV of ``'apmv setpoints'``, and those of each season.

.. list-table::
   :header-rows: 1
   :widths: 24 32 44

   * - Input of the hook
     - The whole year
     - A season
   * - Metabolic rate (``met``)
     - ``activity_level`` (W/person: 104.76 W/person is 1 met)
     - ``activity_level_heating_season`` and ``activity_level_cooling_season``
   * - Clothing insulation (``clo``)
     - ``clothing_insulation`` (clo)
     - ``clothing_insulation_heating_season`` and ``clothing_insulation_cooling_season``
   * - Air speed (``air_speed``)
     - ``air_velocity`` (m/s)
     - ``air_velocity_heating_season`` and ``air_velocity_cooling_season``

.. code-block:: python

    from accim.sim.apmv import set_pmv_input_parameters

    # The clothing insulation of both seasons, in the schedules that the parameters of a season read
    set_pmv_input_parameters(building,
                             clothing_insulation={'heating_season': 1.0, 'cooling_season': 0.5})
    sim = ParametricSimulation(
        buildings=[building],
        epws=['Seville.epw'],
        parameters_type='pmv hook setpoints',   # its hook reads the occupants from the People objects
        output_frequencies=['hourly'],
        script_type='vrf_ac',
    )
    # ... the outputs and the readers, as in step 3
    sim.set_parameters(accis_params_dict={'clothing_insulation_cooling_season': [0.4, 0.5, 0.6],
                                          'clothing_insulation_heating_season': [0.9, 1.0, 1.1],
                                          'air_velocity': [0.1, 0.3]})

- In each simulation, the parameter writes the schedules of all the People objects of its model
  (``Sch_Clo_<people>``, ``Sch_Act_<people>`` or ``Sch_Vel_<people>``) with
  :func:`~accim.sim.apmv.set_pmv_input_parameters`, and makes the sensors of the hook read them
  (:func:`~accim.sim.comfort_hooks.update_people_sensors`, section 4.9.2 of :doc:`4_detailed use`). The
  People objects also get the Fanger model, beside the thermal comfort models that they have.
- The parameters of a season take the cooling season of the ACCIS of each zone (its arguments
  ``cooling_season_start`` and ``cooling_season_end``: from 1 May to 30 September by default), and
  keep the value of the other season, which they read from the schedule of each People object. So that
  schedule must have one value for the whole year (a ``Schedule:Constant`` object, or a
  ``Schedule:Compact`` object with one value for all the days until the end of the year), or be one that
  :func:`~accim.sim.apmv.set_pmv_input_parameters` wrote with a value for each season and those days of
  the cooling season. With any other schedule (one whose values change on other days, or by the
  hours), ``set_parameters`` raises a ``ValueError``: set the values of both seasons in the model
  before the study, as in the example. In the sample model of two zones of accim, for instance, the
  activity level and the air velocity have one value for the year, and the clothing insulation changes
  on 2 April and 1 October, so its clothing insulation needs that.
- A study takes the parameter of the whole year of an input or those of its seasons, not both (the
  values of each simulation would depend on the order of the parameters).
- A model keeps a number of an input of the occupants or reads it from its People objects, so the
  parameters of the numbers (``set_met``, ``pmv_hook_clo``...) and those of the schedules are of
  different models: ``set_parameters`` tries them in a copy of each model, and raises a ``ValueError``
  that names the parameter of the model for those that would not change its setpoints.
- The values are those of all the People objects of the model. Each People object gets its own
  schedule, and the hooks read one schedule of each zone, so a model with several People objects in a
  zone does not take these parameters.
- The activity level is also the heat that the occupants give to their zone, as in EnergyPlus: its
  parameters change the internal gains besides the setpoints.
- With the fallback of the EMS (``'sun2026 setpoints'`` or ``'set setpoints'``), the parameters are the
  same: the Pierce model of EnergyPlus, whose SET the fallback follows, reads the same schedules.
- ``accim.parametric_and_optimisation.parameters`` has a class for each parameter of a season too
  (``CloHeatingSeason``, ``CloCoolingSeason``, ``MetHeatingSeason``, ``MetCoolingSeason``,
  ``AirVelocityHeatingSeason`` and ``AirVelocityCoolingSeason``), as ``Clo``, ``Met`` and
  ``AirVelocity`` for those of the whole year.

On 15 July of the sample model of two zones in Seville (EnergyPlus 25.1; the setpoints of the PMV of
−0.5 and 0.5, with the clothing insulation and the air velocity of the model, 0.5 clo and 0.137 m/s),
``activity_level_cooling_season`` of 110.7 and 140 W/person (1.06 and 1.34 met) gave cooling setpoints
of 27.1 to 27.7 °C and of 26.1 to 27.0 °C, and 140.9 and 154.0 MJ of electricity for cooling; the row
with the activity level of the model gives, digit by digit, the results of the model without the
parameter (measured on 2026-12-10, ``tests/parametric_and_optimisation/test_people_inputs_parameters.py``).

3. Choose the outputs
---------------------

Two different things are set here:

- **Output objects** (``Output:Variable`` and ``Output:Meter``) are what EnergyPlus writes. accim
  adds many of them; in a large study, keep only those you need, because hourly outputs make each
  simulation slower and its files larger.
- **Readers** turn the outputs of each simulation into the columns of the table of results, for
  example the annual sum of a meter or the annual mean of a temperature. In an optimisation, the
  readers are the objectives.

.. code-block:: python

    available = sim.discover_available_outputs()    # short test simulation; select_outputs runs it if needed
    selection = sim.select_outputs(
        meters=['Electricity:HVAC', 'Heating:Electricity', 'Cooling:Electricity'],
        variables=['Zone Operative Temperature'],
        on_missing='raise',
    )
    sim.apply_outputs_preflight(
        df_meters_sel=selection['meters'],
        df_vars_sel=selection['variables'],
        clean_mode='all',      # first remove the other output objects of the model
    )

    from accim.parametric_and_optimisation.objectives import sum_results, average_results

    readers_meters = selection['meters'].copy()
    readers_meters['func'] = [sum_results] * len(readers_meters)      # annual sum (J)
    readers_temp = selection['variables'].copy()
    readers_temp['func'] = [average_results] * len(readers_temp)      # annual mean (°C)
    readers_temp['name'] = 'Annual mean operative temperature ' + readers_temp['key_value']
    sim.set_output_readers(df_output_meter=readers_meters, df_output_variable=readers_temp)

- Without the ``func`` and ``name`` columns, the readers sum the hourly values and the columns take
  the names of the outputs. ``return_time_series`` keeps the whole series in each row instead of a
  single value. ``sum_results`` skips missing values; ``checked_sum_results`` stops with an error
  instead when a series is empty or has missing or infinite values, so that a failed simulation does
  not give a valid objective.
- Write the frequencies in any capitals: ``'hourly'``, as in ``output_frequencies``, or ``'Hourly'``.
  Until 2026-12-31, a study with another word than that of the ESO files (``TimeStep``, ``Hourly``,
  ``Daily``, ``Monthly``, ``RunPeriod``, ``Annual``) stopped after all its simulations. So did, until
  2027-01-01, one with other capitals in the name of an output (``'electricity:hvac'``), which
  EnergyPlus takes: now it is found, and its column has the name as you write it. A frequency that
  besos does not read, such as ``'Detailed'``, is a ``ValueError`` of ``set_output_readers``, and so is
  the key ``'*'`` of a variable: it asks a model for the outputs of all the zones, and each row reads
  that of one, as in the selection of ``select_outputs``.
- The same variable of several zones, without a ``name``, has the name of each zone after its own
  (``Zone Operative Temperature_BLOCK1:ZONE1``). Until 2026-12-29 besos numbered them (``Zone Operative
  Temperature``, ``Zone Operative Temperature_1``...), and the results of an optimisation kept only the
  last one of those that are not objectives: to go on with results or with a checkpoint that have
  those names, give them in the column ``name``. An output that is read twice in the same zone (with
  two functions, for example) needs a ``name`` in each row.
- In a study of several IDFs, the selection has a row for each IDF that has the output, and the
  simulations of all the IDFs read all the outputs. The rows with the same output, name, frequency and
  function are read once, and ``set_output_readers`` says so in a message: the results have one column
  for each output, and the column ``idf`` tells the simulations of each IDF apart. Until 2026-12-31,
  they had one for each row (``Heating:Electricity``, ``Heating:Electricity_1``...), with the same
  values in all of them.
- An output that only some of the IDFs have, such as the gas of one model or the temperature of a zone
  that the others do not have, is empty (NaN) in the simulations of the others (until 2026-12-31, they
  failed). ``set_output_readers`` names those outputs, with the IDFs of their rows. The objectives and
  the constraints of an optimisation cannot be empty: the evaluations of an IDF without one of them
  fail.
- Some outputs of the EMS only exist in the simulations with some options: those of the automatic opening
  of the windows and of the rule of mixed mode (``Automatic Opening Factor_<zone>``, ``Window
  Decision_<zone>``...), with ``ventilation_control=4`` or ``mixed_mode_control='rule'``; those of the
  limiter of the drift (``DriftLimitedHours_<zone>``...), with ``drift_mode``; and ``Tout_metric``, with
  the comfort models whose outdoor temperature the EMS calculates. In a study that varies those options,
  such as one with ``hvac_mode=[1, 2]`` or ``drift_mode=[0, 1]``, they are empty (NaN) in the other
  simulations, and a warning names them at the end of the run (until 2026-12-31, those simulations
  failed). The tables of step 7 that ask for them in ``output_columns`` leave out the simulations without
  them, with a warning.
- Meters are read in J; step 7 converts them to kWh/m².
- ``set_output_readers`` also takes readers of besos given as objects, ``readers=[...]`` (since accim
  1.2.0), which follow those of the data frames in the columns of the results: so the readers that read
  several outputs in each evaluation, such as ``SetComfort`` (step 5), can be objectives of an
  optimisation. A reader of a class of your own (a subclass of ``MeterReader``, ``VariableReader`` or
  ``Objective``) reads in its own way, also in the parametric runs since 2026-12-31. With several
  processes, define its class, and the functions of the outputs, in a module of your own and with a
  name: Python cannot send a ``lambda`` to another process.
- If you call ``set_output_readers`` or ``set_parameters`` again with other values, call ``set_problem``
  again: the problem still has those of before, so the runs stop with a ``ValueError``, and so do the
  samplings if the parameters are others (until 2026-12-31, a parametric run gave the values of the new
  outputs under the names of the old ones).
- To analyse hourly values afterwards (comfort screening, hourly plots), the variables must be
  written hourly (``output_frequencies=['hourly']``) and the files of the simulations must be kept
  (step 6).
- A model may come with outputs that have a schedule of their own (the field Schedule Name of its
  ``Output:Variable`` objects, which a model generated by DesignBuilder may have). EnergyPlus writes
  the name of the schedule at the end of the line of the output in the ESO file, and besos, which reads
  the results of each simulation, does not read the lines of the daily, monthly and run period outputs
  with it, nor those of a schedule whose name has spaces. Since accim 1.2.0, the test simulation of
  ``discover_available_outputs`` runs without those schedules in its copy of the model, which keeps
  them (before, it stopped with ``AttributeError: 'NoneType' object has no attribute 'keys'``), and
  ``clean_mode='all'`` or ``'meters_vars'`` removes those outputs with the others. If the model of a
  study keeps one, its first simulation stops with an error that has the line and the schedule (``The
  results of the simulation cannot be read``...): blank the field Schedule Name of those outputs, or
  remove them. The reader of accim of the ESO files (``read_eso_using_readvarseso`` of ``accim.utils``,
  with which ``verify_accim_simulation`` and the hourly methods with ``file_source='eso'`` read them)
  has each of those outputs in the table of its frequency, with its key and its variable (before, under
  the frequency ``'Other'``). When the file has the same output without a schedule too, as that of a
  model to which accim adds its outputs, the one with the schedule has the name of the schedule after
  the variable (``'Zone Operative Temperature (ON)'``). If the schedule leaves values out, EnergyPlus
  writes the others in its CSV file one after another from the first row, with dates that are not
  theirs. The methods that read that file take those outputs from the ESO file of the simulation, if
  it and the ``.eio`` file are beside it with its name (``eplusout.eso`` and ``eplusout.eio``), where the
  values left out are missing. Without them, they are as in the CSV file, with a warning; so are always
  the outputs of each step of the systems (``Each Call``), and those of a file with the dates of
  ``OutputControl:Timestamp``.

**Hours within the setpoints.** The percentage of the occupied hours in which each zone is within
its setpoints (without tolerance) shows whether the HVAC system or the natural ventilation keeps the
setpoints of each simulation, so that the simulations in which it does not can be left out
(:ref:`hours-within-setpoints`). Read the sums of the two hour counters of the zones, named after the
outputs, and compute the percentages after the run with
:func:`~accim.data.postprocessing.setpoint_hours.hours_within_setpoints`:

.. code-block:: python

    import pandas as pd

    hours = sim.select_outputs(variables=['Occupied Hours_', 'Occupied Comfortable Hours_No Applicability_'],
                               match='contains', on_missing='raise')['variables']
    # with the other outputs: apply_outputs_preflight(..., df_vars_sel=pd.concat([selection['variables'], hours]))
    readers_hours = hours.copy()
    readers_hours['func'] = [sum_results] * len(readers_hours)
    readers_hours['name'] = readers_hours['variable_name']      # Occupied Hours_<zone>...
    sim.set_output_readers(df_output_meter=readers_meters,
                           df_output_variable=pd.concat([readers_temp, readers_hours], ignore_index=True))

    # after run_parametric_simulation (step 6)
    from accim.data.postprocessing.setpoint_hours import filter_by_hours_within_setpoints, hours_within_setpoints

    sim.outputs_param_simulation = hours_within_setpoints(sim.outputs_param_simulation)
    kept = filter_by_hours_within_setpoints(sim.outputs_param_simulation, min_percentage=90)

The table gets the columns ``Occupied Hours Within Setpoints_<zone> [%]`` and
``Occupied Hours Within Setpoints_Building [%]``, which the plots of step 7 can also filter, with
``data_filter={'include': {'Occupied Hours Within Setpoints_Building [%]': {'ge': 90}}}``. In an
optimisation, the sum of ``Occupied Discomfortable Hours_No Applicability_<zone>`` can be a
constraint: the occupied hours of a model and weather file are the same in every evaluation, so a
maximum of hours out of the setpoints is a minimum percentage within them.

**Comfort objectives independent of the control.** The comfort hours that accim counts
(``Comfortable Hours_*``, for instance) follow the comfort model that accim controls, so a study that
changes that model (the coefficients of the custom model, or the aPMV setpoints) measures each
evaluation against a different model. EnergyPlus also reports, for each ``People`` object of the
models of accim, whether its zone is within the adaptive comfort range of CEN 15251
(``Zone Thermal Comfort CEN 15251 Adaptive Model Category II Status``, or categories I and III) and of
ASHRAE 55 (``Zone Thermal Comfort ASHRAE 55 Adaptive Model 80% Acceptability Status``, or 90 %),
which do not depend on the control: 1 inside, 0 outside, and -1 when the zone is empty or the running
mean outdoor temperature is out of the range of the model. ``hours_outside_comfort`` turns its hourly
values into the occupied hours outside the range, and ``fraction_outside_comfort`` into their fraction
of the occupied time. The models do not request these variables, so add them before choosing the
outputs:

.. code-block:: python

    from accim.parametric_and_optimisation.objectives import hours_outside_comfort, sum_results

    status = 'Zone Thermal Comfort CEN 15251 Adaptive Model Category II Status'
    sim.set_output_variables_to_idf(output_variables=[status], validate=False)
    sim.discover_available_outputs(refresh=True)
    selection = sim.select_outputs(meters=['Electricity:HVAC'], variables=[status], on_missing='raise')
    sim.apply_outputs_preflight(df_meters_sel=selection['meters'], df_vars_sel=selection['variables'],
                                clean_mode='all')

    readers_meters = selection['meters'].copy()
    readers_meters['func'] = [sum_results] * len(readers_meters)
    readers_comfort = selection['variables'].copy()      # one row for each People object
    readers_comfort['func'] = [hours_outside_comfort] * len(readers_comfort)
    readers_comfort['name'] = 'Hours outside CEN 15251 II ' + readers_comfort['key_value']
    sim.set_output_readers(df_output_meter=readers_meters, df_output_variable=readers_comfort)

Each row is a zone (its ``People`` object), so an optimisation gets an objective for each one: keep the
rows of the zones that matter. As with the other readers, the hours of the design days count too when
the model simulates its sizing periods.

**Long-term comfort objectives (CEN/TR 16798-2).** With ``report_long_term_discomfort=True`` (accim
predefined and custom models), the models report the long-term discomfort of the occupied hours that
CEN/TR 16798-2:2019 (Annex D) defines, with the range of the comfort model of accim (between the
setpoints without the tolerance, see :ref:`long-term-discomfort-outputs`): Method A, the occupied hours
above the cooling setpoint and below the heating setpoint (``Hours Above Upper Limit_<zone>`` and
``Hours Below Lower Limit_<zone>``), and Method B, their degree hours (``Degree Hours Above Upper
Limit_<zone>`` and ``Degree Hours Below Lower Limit_<zone>``), with the sums of the zones as
``..._Building``. ``long_term_range=('en16798', category)`` (or ``('en16798', category,
building_type)``) replaces the setpoints with the constant limits of EN 16798-1:2019, Table B.2, the
same for all the comfort standards of the plan, so that the evaluations with different comfort models
are compared with the same range. With ``'apmv setpoints'`` and ``'epmv setpoints'``,
``report_long_term_discomfort=True`` adds the PPD-weighted hours of each zone instead (Method C,
``PPD Weighted Hours_<zone>``, :ref:`ppd-weighted-hours`), which
:func:`~accim.parametric_and_optimisation.objectives.ppd_weighted_hours` reads (``long_term_range``
raises a ``ValueError`` with them). ``hours_outside_range`` and ``degree_hours`` sum them, and check that
the output is one of them:

.. code-block:: python

    from accim.parametric_and_optimisation.objectives import degree_hours, hours_outside_range, sum_results

    sim = ParametricSimulation(..., parameters_type='accim custom model', report_long_term_discomfort=True)
    selection = sim.select_outputs(meters=['Electricity:HVAC'],
                                   variables=['Hours Above Upper Limit_Building',
                                              'Degree Hours Above Upper Limit_Building'],
                                   on_missing='raise')
    sim.apply_outputs_preflight(df_meters_sel=selection['meters'], df_vars_sel=selection['variables'],
                                clean_mode='all')

    readers_meters = selection['meters'].copy()
    readers_meters['func'] = [sum_results] * len(readers_meters)
    readers_long_term = selection['variables'].copy()
    readers_long_term['func'] = [degree_hours if name.startswith('Degree') else hours_outside_range
                                 for name in readers_long_term['variable_name']]
    readers_long_term['name'] = readers_long_term['variable_name']
    sim.set_output_readers(df_output_meter=readers_meters, df_output_variable=readers_long_term)

Since these outputs follow the comfort model of accim, a study that changes it (the custom model, for
instance) measures each evaluation against its own range; the comfort status of EnergyPlus above does
not depend on it. Method C (the PPD-weighted hours) needs the PMV, which these models do not calculate.
The percentages of Method A are calculated after the simulations (``Table(long_term_indicators=True)``),
and so can the deviations of Annex E of each week, month or year
(:func:`~accim.data.postprocessing.long_term_discomfort.period_deviations`); in an optimisation, the
deviation of the worst week, month or year can be a constraint (step 5).

**The comfort of the setpoints of the SET.** With ``'sun2026 setpoints'`` (comfort standard 24, see
`The setpoints of the SET`_), each zone reports its occupied hours with the SET within the causal band
(``HoursInCausalBand_<zone>``: those with a causal TSV within ``tsv_limit`` of 0, ±0.5 by default) and
its causal TSV (``TSV_causal_<zone>``, 0.11·SET − 2.6); and, with either parameters type of the SET,
the hours with a setpoint at a limit of the temperature range of the hook (``SETsaturated_<zone>``), in
which the zone is not controlled with the SET of the study. Three reducers (since accim 1.2.0) read
them, and check that the output is one of theirs:
:func:`~accim.parametric_and_optimisation.objectives.hours_in_causal_band` and
:func:`~accim.parametric_and_optimisation.objectives.hours_at_setpoint_limit` sum the hours (the
latter, also those of the hooks of the ATHB and of the PMV, ``ATHB_saturated_<zone>`` and
``HookPMVsaturated_<zone>``), and :func:`~accim.parametric_and_optimisation.objectives.mean_causal_tsv`
gives the mean of the causal TSV of the simulated time, with and without occupants:

.. code-block:: python

    from accim.parametric_and_optimisation.objectives import (hours_at_setpoint_limit, hours_in_causal_band,
                                                              mean_causal_tsv, sum_results)

    sim = ParametricSimulation(..., parameters_type='sun2026 setpoints')
    comfort = sim.select_outputs(variables=['HoursInCausalBand_', 'TSV_causal_', 'SETsaturated_',
                                            'Occupied Hours_'],
                                 match='contains', on_missing='raise')['variables']
    # with the other outputs:
    # apply_outputs_preflight(..., df_vars_sel=pd.concat([selection['variables'], comfort]))
    reducers = {'HoursInCausalBand': hours_in_causal_band, 'TSV_causal': mean_causal_tsv,
                'SETsaturated': hours_at_setpoint_limit, 'Occupied Hours': sum_results}
    readers_set = comfort.copy()
    readers_set['func'] = [next(func for output, func in reducers.items() if name.startswith(output))
                           for name in readers_set['variable_name']]
    readers_set['name'] = readers_set['variable_name']      # HoursInCausalBand_<zone>...
    sim.set_output_readers(df_output_meter=readers_meters, df_output_variable=readers_set)

    # after run_parametric_simulation (step 6): the percentage of the occupied hours within the band
    results = sim.outputs_param_simulation
    for zone in ['Block1_Zone1', 'Block1_Zone2']:
        results[f'Hours In Causal Band_{zone} [%]'] = (100 * results[f'HoursInCausalBand_{zone}']
                                                      / results[f'Occupied Hours_{zone}'])

Each row of the readers is an output of a zone, and, as with the other readers, the rows of the design
days count too when the model simulates its sizing periods. The band is that of the ``tsv_limit`` of
each simulation, so a study whose parameter is ``tsv_limit`` measures each simulation against its own
band; the causal TSV does not depend on it. In comfort mode 1, the setpoints of the SET are the limits
of the band themselves, so a zone can be out of the band in the timesteps in which it arrives at a
setpoint and passes it: in a day of July of the sample model in Seville with the hook (EnergyPlus 25.1,
measured on 2026-12-12), 98.6 % of the occupied hours of the building were within the band of ±0.5, and
96.5 % within that of ±1.0. In an optimisation, the reader
:class:`~accim.parametric_and_optimisation.objectives.SetComfort` gives these hours for the run period
alone, for a zone or the building, with their percentages of the occupied hours of each evaluation and
the mean causal TSV of the occupied hours (step 5).

:doc:`jupyter_notebooks/parametric_and_optimisation_examples/04_outputs_preflight_and_output_control`
shows the other methods for output objects, for example to find and remove duplicates.

4. Define the parameters
------------------------

.. code-block:: python

    sim.set_parameters(
        accis_params_dict={
            'custom_slope': (0.0, 0.7),         # tuple: range (min, max)
            'custom_intercept': (5.0, 22.5),
            'custom_offset': (1.0, 5.0),
            'custom_upper_limit': (22.0, 40.0),
        },
        use_default_values=True,   # the parameters that are not varied take the defaults of accim
    )
    sim.set_problem()

- A **list** gives the options of a parameter (``'comfort_standard': [1, 2]``), and a **tuple** gives
  its range (``'custom_slope': (0.0, 0.7)``). Which one to use depends on the plan (step 5): options for
  all the combinations, ranges for sampling and optimisation. The options are numbers; those of
  ``cooling_season_start`` and ``cooling_season_end`` can also be dates (``'01/05'``, dd/mm), and those of
  ``mixed_mode_control``, ``drift_mode`` and ``custom_outdoor_metric``, their names (since 2026-12-29).
- The comfort standards have different categories and comfort modes, and the predefined models have comfort
  standard 1, category 1 and comfort mode 2. Give with ``comfort_standard`` the ``category`` and the
  ``comfort_mode`` that its options need: ``{'comfort_standard': [1, 2], 'category': [1, 2, 80, 90]}``, of
  which ``sampling_full_set`` keeps the combinations that are valid, those of
  :func:`~accim.parametric_and_optimisation.funcs_for_besos.param_accis.get_valid_param_combinations`. With a
  category or a comfort mode that the comfort standard does not have, EnergyPlus stops; since 2026-12-29,
  ``set_parameters`` says it before any simulation (``ValueError``) when the category or the comfort mode of
  the models is not one of those of the options.
- A plan of your own and an optimisation with these parameters can have combinations that are not valid. Since
  2027-01-01, ``run_parametric_simulation`` and ``run_optimisation`` warn of them before the first simulation,
  with what the comfort standards have (a ``ValueError`` if no simulation can be made), and their simulations
  fail before EnergyPlus runs, as those of the values below. EnergyPlus can simulate some of them, which go on
  with a warning: with some comfort standards, such as 1 and 2, the categories that they do not have in comfort
  mode 1, while the mean outdoor temperature is out of the applicability limits (it stops when it is within
  them); and the category 85 of the comfort standards 9 and 10 in comfort mode 0. In a model with the ACCIS of
  accim 0.x, comfort standard 11 has no setpoints in comfort mode 0 either: its simulations fail in the same way.
- The simulations apply the parameters one after the other, in the order in which they are given. A
  parameter that sets two values (``custom_offset``, ``custom_lower_limit``, ``custom_upper_limit``,
  ``adaptive_coefficient``, ``pmv_setpoint``, ``clothing_insulation``, ``activity_level``,
  ``air_velocity``) goes before one that sets one of them (``custom_cooling_offset``,
  ``pmv_heating_setpoint``...); in the other order it would replace its value, and since 2026-12-29 it is
  a ``ValueError``. So does ``comfort_standard`` before ``custom_outdoor_metric``, ``custom_alpha`` and
  ``custom_days``, which are those of the custom model.
- Some values have to agree with each other: see *The values that have to agree* below. The parameters of such a
  pair can come in any order, whatever the models have.
- With ``use_default_values=True``, the parameters of the custom model that are not varied take the
  values of the ASHRAE 55 adaptive model with 80 % acceptability (m = 0.31, n = 17.8 °C, offsets
  of ±3.5 K, applicability limits of 10 and 33.5 °C), and accim prints them. Since 2026-12-29, a model that
  already has the custom model (comfort standard 99, from ``AddAccis`` or
  :func:`~accim.sim.accis.modify_accis`) keeps its coefficients: only those that it does not have take these
  values (the slope and the intercept, both offsets, or both limits of a setpoint, if the two are 0). If only
  some of its zones have the custom model, these keep theirs, and the others take these values (since
  2027-01-01; before, all the zones took them).
- ``additional_params`` adds besos parameters that change any other field of the model, for
  example the thickness of the insulation (see
  :doc:`jupyter_notebooks/parametric_and_optimisation_examples/06_multi_idf_multi_epw_and_custom_plan`).
- :meth:`~accim.parametric_and_optimisation.main.SimulationBase.set_problem` registers the
  parameters and the readers as the inputs and outputs of the problem. In an optimisation, it also
  sets the objectives (step 5).

**The values that have to agree.** When the model of a simulation has all its parameters, accim looks at the
values of the table. If they do not agree in a zone, the simulation fails with a ``ValueError`` that says
them, and EnergyPlus does not run: in a parametric study, its row has no results and has the message in
``simulation_error`` (see *Failed simulations* in step 6), and in an optimisation the candidate has no
objectives. It is the same whether both values are parameters or one of them is that of the model, and
whatever the order of the parameters is. The setpoints are looked at since 2026-12-29, the comfort standard
with its category and its comfort mode since 2027-01-01, and the other values since 2026-12-31.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Values
     - What happens if they do not agree
   * - ``heating_setpoint_minimum`` and ``cooling_setpoint_maximum``, or ``static_heating_setpoint`` and
       ``static_cooling_setpoint``, with ``setpoint_tolerance``: the thermostats get the heating one plus it and the
       cooling one minus it (the static ones with it since 2027-01-01)
     - The heating setpoint is above the cooling one, and EnergyPlus stops
   * - ``comfort_standard``, ``category`` and ``comfort_mode``
     - The EMS has no setpoints, and EnergyPlus stops
   * - ``hvac_mode`` 1 (natural ventilation) and ``ventilation_control`` 2, 3 or 4, which are of mixed mode
     - EnergyPlus stops. If the parameters of the study do not include ``ventilation_control``, the zones with 4
       get 0 in natural ventilation, and the simulation runs
   * - ``opening_factor_max_temp_diff`` and ``opening_factor_min_temp_diff``
     - EnergyPlus stops if they are equal. If the maximum is below the minimum, the opening factor goes from 1
       to its minimum at once: only looked at where the windows use it, in natural ventilation and with
       ``ventilation_control`` 2 or 3
   * - ``delta_heat`` plus ``delta_cool``, which have to be at least twice ``setpoint_tolerance``, with
       ``drift_mode`` 2 (``'window'``)
     - The heating setpoint is above the cooling one, and EnergyPlus stops (not in natural ventilation)
   * - ``custom_lower_limit`` and ``custom_upper_limit``, those of one setpoint
       (``custom_cooling_lower_limit``...) or those of a regime (``custom_regime_1_cooling_lower_limit``...)
     - If the lower one is above the upper one, the setpoint does not follow the outdoor temperature: it only has
       the values of the two limits (not looked at with a slope of 0, with which the setpoint is constant anyway)

``sampling_full_set`` leaves out the combinations whose values do not agree, if the plan has all of them.
``set_parameters`` warns when two ranges overlap, such as ``'custom_lower_limit': (5.0, 25.0)`` with
``'custom_upper_limit': (20.0, 35.0)``, and when some value of a parameter does not agree with the other value
of the pair, which the models have. Change them before a sensitivity analysis, which needs the results of all
the rows of its plan. Since 2027-01-01, it also warns of:

- a ``heating_setpoint_minimum`` and a ``cooling_setpoint_maximum``, or two static setpoints, that are closer than
  twice the tolerance of the setpoints, which the full set does not leave out;
- the limits of the custom model that the models have, if the lower one is above the upper one and the study gives
  the slope (``custom_slope``) or the custom model (``comfort_standard`` 99), without which they change nothing;
- the values that a model with the ACCIS of an earlier version of accim cannot have, such as ``ventilation_control`` 4
  in one of accim 0.x;
- the windows with which the automatic opening does not settle (section 4.2.8.2 of :doc:`4_detailed use`), if the
  parameters can give it to their zones. The studies warn of them too when they add the ACCIS to the models.

A simulation also fails if a parameter gives it a negative ``max_wind_speed`` or ``min_outdoor_temp_offset``, which
``AddAccis`` refuses too: no window opens with the first one, and with the second one they only open with an outdoor
temperature above the heating setpoint.

**The m-n filter (custom model).** Independent ranges of the slope ``custom_slope`` and the
intercept ``custom_intercept`` include many pairs that no published adaptive model has, such as a high slope with a
high intercept.
:meth:`~accim.parametric_and_optimisation.sampling.SamplingMixin.set_mn_filter` restricts them to the
band of the 56 linear adaptive models collected by Yao et al. (2022): the slope of the models is
regressed on their intercept, and two lines parallel to the regression line bound the band. With
the filter set, ``sampling_lhs`` draws the pairs inside the band; the other plans drop the pairs
outside it, and an optimisation moves the intercept proposed by the algorithm into the band. Sobol
and Morris samples are not filtered, because the sensitivity analysis needs independent inputs and
every row of its plan: ``run_parametric_simulation`` simulates those plans whole (since accim 1.2.0,
in which each plan says its sampling; before, it dropped their rows outside the band, and so did
``set_mn_filter`` when it was called after the sampling). A plan that does not say its sampling (one
read from a CSV file, for instance) is filtered as any other, also when its rows are those of a plan
of Sobol or of Morris.
``sim.plot_mn_filter()`` draws the band and the pairs of the plan.

5. Draw the plan, or set the objectives
---------------------------------------

Parametric simulation: the plan
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The plan is a table with one column per parameter and one row per simulation, stored in
``sim.parameters_values_df``. The sampling methods repeat each sample for every weather file
(column ``epw``) and every model (column ``idf``, when there are several), so all of them are
compared with the same parameter values.

.. list-table::
   :header-rows: 1
   :widths: 30 14 26 30

   * - Method
     - Parameters
     - Rows per model and weather file
     - Use
   * - ``sampling_full_set()``
     - lists
     - all the combinations (those that are not valid are left out: with the accim models, the categories
       and comfort modes that a comfort standard does not have, and since accim 1.2.0 a minimum of the heating
       setpoint that is not lower than the maximum cooling setpoint, and a heating setpoint of the SET that
       is not lower than the cooling one; and one of those that would be the same model, below)
     - compare discrete alternatives, such as comfort models and categories
   * - ``sampling_full_factorial(level)``
     - ranges
     - ``level`` values of each range (2 or more), evenly spaced from its minimum to its maximum, both
       included; all combinations
     - regular grid of continuous parameters
   * - ``sampling_lhs(num_samples)``
     - ranges
     - ``num_samples``
     - explore a continuous space with few simulations (Latin hypercube)
   * - ``sampling_sobol(num_samples, seed)``
     - ranges
     - ``num_samples`` x (2 x parameters + 2)
     - Sobol sensitivity indices
   * - ``sampling_morris(num_samples, num_levels, seed)``
     - ranges
     - ``num_samples`` x (parameters + 1)
     - Morris screening of the parameters
   * - ``sampling_custom(custom_plan)``
     - any
     - your own table
     - chosen combinations, or a different weather file for each model

.. code-block:: python

    sim.sampling_lhs(num_samples=20)
    plan = sim.parameters_values_df
    plan.to_csv('sampling_plan.csv', index=False)    # the Latin hypercube has no seed
    print('Simulations:', len(plan))

Each row of the plan is one EnergyPlus simulation. Estimate the time before running: rows x time
of one simulation / number of parallel processes. Besides EnergyPlus, each simulation takes what besos
and accim need to copy, write and read its model and its results: 3.5 s of processor for each row of a
parametric simulation of the sample model with the ACCIS, and 1.6 s for each evaluation of an
optimisation (measured on 2027-01-01 with hourly outputs of three days, in a computer busy with other
work; 6 to 8 s until that day, when the copy of the model alone took 4.3 s).

Some parameters of the accim models change nothing with some values of others, so the combinations that only
differ in them are the same model. ``sampling_full_set`` keeps one of them, with the first of the options of
those parameters, and its message says how many it leaves out and why: ``with hvac_mode 0, mixed_mode_control
changes nothing, so they repeat a model (1)``. The full set of ``{'hvac_mode': [0, 2], 'mixed_mode_control':
[0, 1]}`` has three rows, and that of full air-conditioning (0) is the reference of the two of mixed mode. Since
2026-12-29, they are:

.. list-table::
   :header-rows: 1
   :widths: 38 62

   * - With
     - These change nothing
   * - ``comfort_standard`` 0 (ESP CTE)
     - ``category``, ``comfort_mode``, ``category_cooling_offset`` and ``category_heating_offset``
   * - ``comfort_standard`` 22 (INT ISO7730)
     - ``comfort_mode``, ``category_cooling_offset`` and ``category_heating_offset``
   * - ``comfort_standard`` 4, 5 or 6 (CHN GB/T 50785 and CHN Yang), or ``comfort_mode`` 0 (static setpoints, also
       0.1 to 0.5)
     - ``category_cooling_offset`` and ``category_heating_offset``
   * - ``comfort_standard`` 17, 18, 19, 20 or 23 (those of Mexico and JPN Aqilah 2025) with ``comfort_mode`` 0
     - ``category``
   * - ``comfort_standard`` 99 (the custom model)
     - ``category``
   * - ``comfort_standard`` other than 23 and 24, or 23 with ``comfort_mode`` 2 or 3
     - ``static_heating_setpoint`` and ``static_cooling_setpoint``
   * - ``hvac_mode`` 0 (full air-conditioning)
     - ``ventilation_control``, ``ventilation_setpoint_offset``, ``min_outdoor_temp_offset``,
       ``max_wind_speed``, ``opening_factor_max_temp_diff``, ``opening_factor_min_temp_diff``,
       ``min_opening_factor``, ``mixed_mode_control`` and ``hvac_off_with_windows_open``
   * - ``hvac_mode`` 1 (natural ventilation)
     - ``mixed_mode_control`` and ``hvac_off_with_windows_open``; and ``ventilation_setpoint_offset`` with
       ``ventilation_control`` 1
   * - ``hvac_mode`` 2 (mixed mode) with ``ventilation_control`` 0, 1 or 4
     - ``opening_factor_max_temp_diff``, ``opening_factor_min_temp_diff`` and ``min_opening_factor``
   * - ``mixed_mode_control`` 1 (``'rule'``)
     - ``hvac_off_with_windows_open``
   * - ``drift_mode`` 0 (none)
     - ``max_drift_rate``, ``alpha_indoor``, ``delta_cool``, ``delta_heat`` and ``initial_T_rm_in``
   * - ``drift_mode`` 1 (``'rate'``)
     - ``delta_cool`` and ``delta_heat``
   * - ``drift_mode`` 2 (``'window'``)
     - ``max_drift_rate``

They are looked at when the parameter on the left is in the plan too: if it is not, its value is that of the
models, which the plan does not know. The other plans (``sampling_custom``, those of ranges) are simulated as
they are, but for the rows whose values do not agree, which fail (step 4).

The plans of ``sampling_sobol`` and ``sampling_morris`` are random too, and take a ``seed`` (since
accim 1.2.0), with which a plan is the same in every run: ``sim.sampling_morris(num_samples=10,
seed=1)``. Since that version, each sampling method also writes in its plan which one drew it, and
with which arguments (``plan.attrs['sampling']``, for example ``{'method': 'morris', 'num_samples':
10, 'num_levels': 4, 'seed': 1}``), for the sensitivity analysis (see *Sensitivity analysis* in step
7). A copy or a Pickle file of the plan keeps it; a CSV file does not. pandas keeps it too in the
tables made from the plan, such as a selection of its rows, which are not that plan: a table that
has not as many rows as the plan of ``sampling_sobol`` or of ``sampling_morris`` that it says, for
each model and weather file, is taken as a plan that does not say its sampling, with a warning (so
the m-n filter, if it is set, is applied to it).

Optimisation: the objectives
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

In an optimisation, the parameters are usually ranges, and the readers of step 3 are the
objectives. :meth:`~accim.parametric_and_optimisation.main.SimulationBase.set_problem` says whether
each objective is minimised (``True``) or maximised (``False``), and which outputs are only
reported, those of ``add_outputs``:

.. code-block:: python

    from besos.objectives import MeterReader

    # two outputs in set_output_readers (step 3), such as Electricity:HVAC and a number of hours
    reported = [MeterReader(key_name=name, frequency='Hourly', func=sum_results, name=name)
                for name in ['Heating:Electricity', 'Cooling:Electricity']]
    optim.set_problem(minimize_outputs=[True, True], add_outputs=reported)

``None`` in ``minimize_outputs`` also makes an output of step 3 one that is only reported, and not an
objective (``minimize_outputs=[True, None]``); at least one of them must be an objective. It has one
value for each output of ``set_output_readers``, first those of the meters, then those of the variables
and then those of ``readers``. An output with a row for each IDF is one.

``constraints`` and ``constraint_bounds`` are passed to the besos ``EPProblem``. An evaluation that
meets the constraints dominates any that does not (as the algorithms of platypus compare them), so
the ``pareto-optimal`` column of the results and ``keep_sim_files='non-dominated'`` only keep, among
the evaluations with the smallest violation, those that are not dominated in the objectives.

The acceptable deviations of CEN/TR 16798-2:2019 (Annex E, Table E.1) can be the bound of a constraint
on the occupied hours outside the range of the long-term discomfort (``report_long_term_discomfort=True``,
above): at most 3 % or 6 % of the occupied hours of a year (the levels ``'3%'`` and ``'6%'``), 12 % or
25 % of those of a month, and 20 % or 50 % of those of a week.
:func:`~accim.parametric_and_optimisation.objectives.deviation_constraint_bound` gives the bound from
the occupied hours of the simulated period, which do not change from one evaluation to another with the
same model and weather file (the sum of ``Occupied Hours_<zone>`` of the zones in a first simulation):

.. code-block:: python

    from besos.objectives import VariableReader
    from accim.parametric_and_optimisation.objectives import deviation_constraint_bound, hours_outside_range

    occupied_hours = 2100   # the occupied hours of the building in a year (all its zones)
    warm_hours = VariableReader(key_value='EMS', variable_name='Hours Above Upper Limit_Building',
                                frequency='Hourly', func=hours_outside_range,
                                name='Hours Above Upper Limit_Building')
    optim.set_problem(minimize_outputs=[True], constraints=[warm_hours],
                      constraint_bounds=[deviation_constraint_bound(occupied_hours, 'yearly', '6%')])  # '<=126.0'

The weekly and monthly deviations compare the hours outside the range of each week or month with its
own occupied hours. :class:`~accim.parametric_and_optimisation.objectives.WorstPeriodDeviation` (since
accim 1.2.0) is a reader of besos for them: in each evaluation, it reads the daily (or monthly) hours
outside the range of a zone or of the building and its occupied hours (``Occupied Hours_<zone>``, so
no first simulation is needed), and returns the largest excess over the deviation of Table E.1 of the
calendar weeks, from Monday to Sunday (with the day type of EnergyPlus of each day, the output *Site
Day Type Index*), of the calendar months, or of the run period (``'yearly'``), in hours: 0 or negative
when every period is within the deviation, so its bound is ``'<=0'``, and the violation of an
evaluation is the hours beyond the deviation in its worst period. The evaluators of ``run_optimisation``
set it up with their models, also as an ``add_output`` (to report it without constraining it), each one
with its own copy: its setup adds the outputs that it reads to the model, and it takes the rows of the
run period after those of the sizing periods, which EnergyPlus simulates first (the model must have one
``RunPeriod``; the days 29 February that EnergyPlus skips, with the weather files without them, are not
counted). The weeks and months that the run period does not cover whole, at its beginning and its end,
are measured against their occupied hours in it, and ``run_parametric_simulation`` cannot read it (a
``ValueError``). For instance:

.. code-block:: python

    from accim.parametric_and_optimisation.objectives import WorstPeriodDeviation

    worst_week = WorstPeriodDeviation(zone='Building', output='Hours Above Upper Limit', period='weekly',
                                      level='6%')     # 50 % of the occupied hours of each week
    worst_month = WorstPeriodDeviation(zone='Building', period='monthly')    # 25 % of each month
    optim.set_problem(minimize_outputs=[True], constraints=[worst_week, worst_month],
                      constraint_bounds=['<=0', '<=0'])

After the simulations, :func:`~accim.data.postprocessing.long_term_discomfort.period_deviations` gives the
deviations of each period of some rows (the daily sums of the outputs, with the weeks of
:func:`~accim.data.postprocessing.long_term_discomfort.calendar_weeks`, for instance).

The comfort of the setpoints of the SET (``'sun2026 setpoints'``, step 3) can be an objective or a
constraint with :class:`~accim.parametric_and_optimisation.objectives.SetComfort` (since accim 1.2.0),
a reader of besos of the same kind: in each evaluation, it reads the outputs of a zone, or of all the
zones of the building, and their occupied hours (``Occupied Hours_<zone>``), takes the rows of the run
period, and returns one of its metrics:

- ``'hours in causal band'`` and ``'hours outside causal band'`` (the default): the occupied hours with
  the SET within the causal band, and out of it, in hours.
- ``'percentage in causal band'`` and ``'percentage outside causal band'``: those hours over the
  occupied hours of the evaluation, in %, so the bound of a constraint needs no first simulation.
- ``'mean causal TSV'`` and ``'mean absolute causal TSV'``: the mean of the causal TSV of the occupied
  hours (negative on the cool side and positive on the warm side), and that of its absolute value (how
  far from the neutral sensation the occupants are).
- ``'hours at setpoint limit'``: the hours, occupied or not, with a setpoint of the SET at a limit of
  the temperature range of the hook, also with ``'set setpoints'``; with the bound ``'<=0'``, it leaves
  out the evaluations whose setpoints the hook could not give.

For the building, the hours are the sums of those of its zones, and the percentages and the means are
those of the occupied hours of all of them. The argument ``readers`` of ``set_output_readers`` (since
accim 1.2.0) takes readers of besos given as objects, which follow those of the data frames in the
objectives: so ``SetComfort`` can be an objective, as well as a constraint or an ``add_output``:

.. code-block:: python

    from accim.parametric_and_optimisation.objectives import SetComfort

    optim = OptimisationSimulation(..., parameters_type='sun2026 setpoints',
                                   setpoints_arguments={'comfort_mode': 2, 'set_offset': 2})
    optim.set_parameters(accis_params_dict={'set_offset': (1.0, 5.0)})      # K of SET from the neutral SET
    outside_band = SetComfort(zone='Building', metric='hours outside causal band')
    optim.set_output_readers(df_output_meter=readers_meters, readers=[outside_band])
    optim.set_problem(
        minimize_outputs=[True, True],          # a meter (Electricity:HVAC) and the hours out of the band
        constraints=[SetComfort(metric='percentage in causal band'),
                     SetComfort(metric='hours at setpoint limit')],
        constraint_bounds=['>=90', '<=0'],
        add_outputs=[SetComfort(metric='mean causal TSV'), SetComfort('Block1_Zone1', 'mean causal TSV')],
    )

The band is that of the ``tsv_limit`` of each evaluation (±0.5 by default, also in comfort mode 2), so
the hours of the band compare the evaluations with one band unless ``tsv_limit`` is a parameter of the
study; the means of the causal TSV do not depend on it. The setup of the reader raises a ``ValueError``
if the model has not the outputs of its metric (those of the causal band, with ``'set setpoints'``) or
its zone, and the percentages and the means raise it if the zones have no occupied hours in the run
period. As ``WorstPeriodDeviation``, it takes the rows of the run period after those of the sizing
periods, of the hourly outputs that its setup adds to the model (or those of each timestep, with
``frequency='Timestep'``), and ``run_parametric_simulation`` cannot read it (a ``ValueError``): the
three reducers of step 3 are for its simulations. Notebook 11 has an optimisation with one of its metrics
as an objective and two as constraints, and a parametric simulation with one of those reducers.

6. Run the simulations
----------------------

.. code-block:: python

    results = sim.run_parametric_simulation(
        out_dir='param_results',
        df=sim.parameters_values_df,
        processes=4,                            # simulations in parallel
        keep_dirs=True,                         # keep the folder of each simulation
        sim_files_extensions=['.csv', '.err'],  # ... with only these files
        sim_files_policy='keep',
    )

.. code-block:: python

    optim.estimate_optimisation_sims(evaluations=60, population_size=20, epws=['Seville.epw'])
    results = optim.run_optimisation(
        out_dir='optim_results',
        algorithm='NSGAII',
        population_size=20,
        evaluations=60,               # budget of each weather file
        processes=4,                  # simulations of a generation in parallel
        keep_sim_files='non-dominated',
    )

**The table of results** has one row per simulation, with the parameters, ``idf``, ``epw``, the
columns of the readers and ``output_dir`` (the folder of the simulation). It is stored in
``sim.outputs_param_simulation`` or ``optim.outputs_optimisation``, and saved in ``out_dir`` as
``outputs_param_simulation_<date>_<time>`` or ``outputs_optimisation_<date>_<time>`` (CSV, Excel,
pickle and JSON). ``load_outputs_parametric`` and ``load_outputs_optimisation`` load it again in a new
session, so the results can be analysed without simulating again (their sensitivity analysis also
needs the parameters of the study in that session: see *Sensitivity analysis* below). If you move the
whole folder, or copy it to another computer, load the file from its new place: the simulations are
found beside it, also for the hourly tables. Load the pickle or the JSON file, which say which columns
are the parameters and which the outputs. A CSV file does not say it, so give ``parameters_names`` and
``outputs_names`` with it: without them, the hourly tables of a parametric study only have the
parameters with the names of those of accim, and a warning says which columns they leave out; and the
figures and the analyses that need the names are a ``ValueError`` that asks for them. The checkpoints and
the summaries of the same folder are not results: an error says what they are.

.. code-block:: python

    sim = ParametricSimulation()    # without arguments, only to analyse results
    sim.load_outputs_parametric(pickle_path='param_results/outputs_param_simulation_20270101_120000.pkl')

**Failed simulations.** A simulation that fails does not stop the study: its row has empty outputs and
the error in the column ``simulation_error``, which the results only have if some simulation failed,
and a warning at the end says how many failed. In an optimisation, the algorithm takes that candidate
for one much worse than the others. A ``RuntimeError`` is raised if all the simulations fail.
``stop_at_first_failure=True`` raises the error of the first one instead, and ends the simulations in
course if there are several processes (the simulations of its batch are lost). After correcting the cause,
the same call of ``run_parametric_simulation`` with ``resume_from_checkpoint=True`` simulates only those
that failed. To leave them out of the analysis:

.. code-block:: python

    if 'simulation_error' in results.columns:
        results = results[results['simulation_error'].isna()]

``run_sensitivity_analysis`` needs the outputs of all the rows of the plan, so it refuses the results
with failed simulations. It leaves out, with a warning, an output that is empty in some of them, such as
one that only some of the IDFs have (step 3): analyse those IDFs with ``run_sensitivity_analysis_by_epw``
and its ``data_filter``.

**Optimisation.** The algorithm runs separately for each weather file (and each model).
``evaluations`` stops it, but NSGA-II completes the current generation first, so it can simulate
more cases; ``estimate_optimisation_sims`` gives the number before running. The results include
all the evaluations (``keep_df='all'``), with a ``pareto-optimal`` column that marks the
non-dominated solutions of each weather file. WF4, WF5 and notebook 11 call ``random.seed(...)``
before the run to repeat the same optimisation. Since accim 1.2.0 the rows are in the order in which the
algorithm asked for the evaluations, also with several processes, so the same seed gives the same
table (before, they were in the order of the processes, which changed from one run to the next),
whatever ``processes`` and ``keep_sim_files`` are (before, they changed the candidates).

**Other algorithms.** ``algorithm`` takes those of platypus, and ``algorithm_options`` their options:
``'GDE3'`` has its differential evolution if all the parameters are ranges (and ``population_size`` is 4 or
more); ``'MOEAD'`` compares the objectives in fractions of their ranges, so an energy in J and a number
of hours count the same (its fronts are still a little worse than those of ``'NSGAII'``, the default), and
``'CMAES'`` moves each parameter in fractions of its range. An optimisation
that the algorithm cannot solve is an error before it starts: maximised objectives with ``'NSGAIII'``,
``'MOEAD'`` or ``'CMAES'`` with one objective, and constraints with ``'IBEA'`` or ``'CMAES'`` with one
objective. A simulation that fails counts as an objective of 1e30, which ``'IBEA'`` divides the others by:
it searches worse where simulations fail.

**Disk space.** Each simulation writes its own folder, and hourly CSV files are what make it heavy:

- ``keep_dirs=False`` (parametric) or ``keep_sim_files='none'`` (optimisation) keep only the table
  of results; ``keep_sim_files='non-dominated'`` keeps the folders of the non-dominated solutions;
- ``sim_files_extensions`` with ``sim_files_policy`` keeps (``'keep'``) or deletes (``'delete'``)
  the files with these extensions in each folder;
- :doc:`filter_output_csvs` writes copies of the CSV files with only some columns.

The hourly tables need the ``.csv`` and the ``.eio`` files, and the ``.eso`` ones too if some outputs have
a schedule of their own that leaves values out (step 3).

A light alternative, used in WF2 and WF4: run the study with annual results only, then simulate
again, with hourly outputs, only the cases you want to examine, by passing their rows as ``df`` to
``run_parametric_simulation`` (also available in ``OptimisationSimulation``).

**Stopping a study.** The button that interrupts a notebook (or ``Ctrl+C`` in a console) stops the
study in a few seconds: the simulations in course are ended, and those that wait do not begin. The results
of the batch in course are lost, and the batch is the whole study by default: with ``batch_size`` and
``checkpoint_every_batch``, those of the batches that had ended can be resumed. The folders of the
simulations stay in ``out_dir`` (with ``keep_dirs=True``), also those of the simulations that were ended,
whose files are not complete.

**Long runs.** ``batch_size``, ``checkpoint_every_batch`` and ``resume_from_checkpoint`` (parametric)
or ``checkpoint_every_case`` and ``resume_from_checkpoint`` (optimisation) save the progress and
continue an interrupted run. A resumed parametric run reuses the simulations of the checkpoint
whose model (its objects, after the setup of accim), weather file, parameters and outputs (their names,
what they read and their functions) are the same, and simulates the others again, so the model and the
outputs can change between the two runs. It also sees a change in:

- the content of the files that the objects of the model name (the CSV file of a ``Schedule:File`` or a
  ``Table:Lookup`` object, the module of a Python plugin...) and of those that a parameter has as a value;
- the code of your functions and classes, with the variables, the functions and the modules of yours that
  they name, as they are when the run starts.

It does not see what these do not name, such as the content of a file that a function opens or a module that
a plugin imports, and it can miss another version of the installed packages, accim among them: after such a
change, run the study from scratch. A function that keeps something of each simulation (a counter, a list) is
another one in the next run of the session, which simulates everything again, and so are your functions in
another version of Python.

A plan drawn again by the same random sampling
(``sampling_lhs``, ``sampling_sobol`` or ``sampling_morris``) is another one, so the run takes that of the
checkpoint, with a warning, if the ranges of the parameters and the m-n filter are the same; if they are
not, it is an error. If the checkpoint has none of the simulations of the run, it is that of another study:
it gets another name, which a warning tells, and can still be resumed with its path. A path of
``resume_from_checkpoint`` that is not that of a checkpoint, such as a table of results, is an error before
the first simulation. The simulations of a weather file or a model that the call does not have stay in the
checkpoint. A weather file is known by its name and its content, and so are the files that the objects of the
models name, so a study can go on in another folder or computer, where it was moved with them: the results
have the paths that the call gives. Only the files that a parameter has as a value need the same path, and the
models with Python plugins are simulated again. A resumed optimisation reuses its finished cases (a model with
a weather file) in the same way, if the problem and the settings of the algorithm are also the same; if they
are not, the checkpoint is that of another study.

``preflight_report_parametric`` and ``preflight_report_optimisation``
check the plan and estimate the number of simulations before running. On Windows, keep ``out_dir``
short: EnergyPlus fails when a path reaches 260 characters, and accim warns when ``out_dir`` is too
long.

7. Analyse the results
----------------------

Energy per floor area
^^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

    sim.set_building_floor_area(mode='all')     # or 'occupied', 'air-conditioned', 'list', 'custom'
    sim.normalize_outputs(df_types=['parametric'])

:meth:`~accim.parametric_and_optimisation.analysis.AnalysisMixin.normalize_outputs` converts the
energy columns from J to kWh/m², in place. They are those with the unit ``[J]`` and, among those
without a unit, the ones that name an energy, with capitals or without them (``Heating:Electricity``,
``HVAC energy``) and without another unit (``heating_kwh``). The brackets of the name of a zone
(``OFFICE [A]``) are not taken for a unit: that of a column is the last one of its name
(``OFFICE [A]:Zone Operative Temperature [C](Hourly)``). The meters of water (m³) and of emissions
(kg) keep their values (``Water:Facility``, ``CO2:Facility``). The plotting methods also accept
``normalize_per_m2=True``, which normalises only the plotted values: use one or the other. The floor
area counts the multipliers of the zones and of the zone groups, as the meters of EnergyPlus do. A mode
that finds no floor (``'air-conditioned'`` in a model without HVAC systems, for example) gives an area of
0, with a warning, and ``normalize_outputs`` refuses it.

The converted columns have the unit in their names (``Heating:Electricity_kWh/m2``,
``Heating:Electricity [kWh/m2](Hourly)``). Keep it there: it is how accim knows it when the results are
saved and loaded in another session. A total in kWh/m² that you add to them needs it too
(``Total energy [kWh/m2]``), since a column with a word of energy and without a unit is taken for J in the
loaded results.

Plots of the table of results
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Method
     - Shows
   * - ``plot_parametric_scatter``
     - an output against a parameter or another output, with trend lines
   * - ``plot_parametric_lines``
     - outputs against a swept parameter
   * - ``plot_parametric_heatmap``, ``plot_parametric_contour``
     - an output over the plane of two parameters
   * - ``plot_parametric_distributions``, ``plot_parametric_ecdf``, ``plot_categorical_boxplots``
     - distributions of outputs by group (violin, box, cumulative)
   * - ``plot_parametric_density_2d``
     - density of points (hexbin or KDE)
   * - ``plot_parametric_radar``
     - several metrics of a few groups
   * - ``plot_pareto_front``
     - optimisation results: the Pareto front in the plane of the electricity of heating and cooling
       (``Heating:Electricity`` and ``Cooling:Electricity``). For other objectives,
       ``plot_parametric_scatter(df_source='optimisation', x=..., y=..., hue='pareto-optimal')``
   * - ``plot_parallel_coordinates``, ``plot_pairwise_scatter_matrix``
     - optimisation results: parameters of the solutions
   * - ``plot_mn_filter``
     - the m-n band and the simulated pairs

The plotting methods share these arguments: ``df_source`` (``'parametric'``, ``'optimisation'``...),
groups (``hue``, ``col``, ``row``), ``data_filter`` (rows to include or exclude), ``out_dir`` and
``filename_template`` (where the PNG files are saved) and ``subplot_order_mode`` (order of the
panels). What each method returns (the figure, the paths of the files or a table) is given in the
API reference.

The panels of a heat map, of a contour plot or of hexagons share one colour scale, so the same colour is
the same value in all of them; ``share_color_scale=False`` gives each one its own, as until 2026-12-29
(the hexagons, until 2026-12-31). The radar leaves out the metrics that do not tell the groups apart, those
without values and those with the same value in all the groups, and says which they are; it needs three of
the others. Without ``metrics``, it takes up to six columns of energy or, with fewer than three, the first six
numeric ones, except that of the groups (``group_by``).

The colours of the first twelve groups (``hue``) can be told apart with the common colour vision
deficiencies, and each group also has a marker, a dash or a hatch, in the figure and in its legend (the
points of ``plot_hourly_scatter``, if their ``marker_size`` is 9 or more). Those that you choose come
first: ``style``, or the colours of matplotlib
(``plt.rcParams['axes.prop_cycle'] = plt.cycler(color=['black', 'tab:red'])``). In ``plot_hourly_scatter``
and ``plot_hourly_lines``, ``scatter_kws`` and ``line_kws`` take the arguments of seaborn, such as
``palette``.

A column of numbers in ``hue``, such as a parameter of the study, has a scale from light to dark instead,
without markers. To see its values as groups, make a column with them as texts:

.. code-block:: python

    results = sim.outputs_param_simulation
    results['offset'] = results['custom_offset'].astype(str) + ' K'
    sim.plot_parametric_scatter(x='custom_intercept', y='Electricity:HVAC', hue='offset')

In the methods of this table, the legend of the groups is at the right of the panels, and the image is as wide
as their names need; in ``plot_parametric_distributions``, ``legend_out=False`` draws it inside the first panel,
where it can hide some boxes. In ``plot_parametric_density_2d(kind='kde')``, a group with fewer than three
simulations in a panel, or with all of them in a line (the same heating energy, for example), has no density
there: its simulations are drawn as points, and a message names the group.

Compromise solutions
^^^^^^^^^^^^^^^^^^^^

.. code-block:: python

    knee = optim.get_best_compromise_solution(method='knee_point')
    topsis = optim.get_best_compromise_solution(method='topsis', weights=[0.7, 0.3])
    optim.plot_best_compromise_solutions(out_dir='plots')

Each Pareto front (by default, one per weather file) gives one compromise solution: the knee point
is the solution closest to the utopia point after a min-max normalisation of the objectives, and
TOPSIS ranks the solutions with weights for the objectives. The solutions without a value in some
objective are left out, with a warning. A front without others, such as that of a weather file whose
simulations all failed, has no compromise solution.

Hourly results
^^^^^^^^^^^^^^

When the CSV files of the simulations were kept, ``get_hourly_df_parametric`` and
``get_hourly_df_optimisation`` read their hourly values into a long table (select the simulations
and columns to keep it small), and ``get_output_df`` aggregates them by day, month or run period.
The unit of each output says how: the energy and the hours are added up, and the temperatures, the
powers, the flows, the ratios and the percentages are averaged, as are the outputs of EnergyPlus
without a unit (fractions, factors, statuses). For the outputs whose unit does not say it (the
volumes and the masses, and the outputs of the EMS without a unit), the words of their names do, and
those that accim does not recognise are added up, with a warning that names them. ``agg_funcs``
changes it (``{'<column>': 'mean'}``).
The hourly tables need the hourly outputs of the files. Those with the outputs of each timestep give
the values of each hour too (the energy and the hours are added up, and the others averaged), with a
warning; those with daily, monthly or run period outputs only cannot give them, and are refused; and
the design days, if the model simulates them, are left out. (Until 2026-12-29, each row of a file was
taken for an hour, whatever it was.) The daily, monthly and run period outputs of a file that has hourly
ones too have their values in the last hour of each day, month or run period, and none in the others.

Each hour has its date in the simulation, also with several run periods or with one that goes over the
end of the year. EnergyPlus writes the CSV file in the order of the dates, so keep its ``.eio`` file
beside it: it says which periods were simulated, and in which order. The CSV file only has the last time
that each date is simulated, so the hours of a run period of more than a year are only in the ESO file
(``file_source='eso'``).

The files have no years. The first hour is of 2023, or of the year (2022, 2021 or 2024) with which only
the years with a 29 February in the simulation are leap years. The years of the other run periods are
counted from that one as the model says them (``Begin Year`` of ``RunPeriod``, in the ``.eio`` file from
EnergyPlus 9.0 on). If it does not, a run period whose first day is before the last one of the period
before it is of the next year, unless both have some dates in common in the years that EnergyPlus gives
them (2017, or one in which each run period begins on its day of the week). The ESO file has all the
hours of two run periods with the same dates, for example one within the other: the tables of days and
months have a row for each run period, and that of the run period, one for the simulation. The files
whose dates have the year (the ISO 8601 format of the object ``OutputControl:Timestamp``, EnergyPlus 25.1
or later) give the tables with those years.

``get_output_df`` reads those files too: a study that only needs the days or the months can write its
outputs daily or monthly (``output_frequencies=['daily']``: the CSV files are about 20 times smaller).

.. code-block:: python

    daily = sim.get_output_df(frequency='daily')          # from the outputs of each hour, or of each day
    monthly = sim.get_output_df(frequency='monthly')      # from those of each hour, day or month
    annual = sim.get_output_df(frequency='runperiod')     # from any of them

The monthly outputs count in the averages of the run period as the days of each month in it, whether or
not the file has hourly outputs too (until 2026-12-31, all the months counted the same if it had them).
The other functions of ``agg_funcs`` take the values as they are: ``'max'`` of a monthly temperature is
that of the warmest month, and ``'mean'`` of a monthly energy, the mean energy of a month. Nothing is
split: with monthly outputs only, ``frequency='daily'`` is a ``ValueError``; and if a file has outputs
at several frequencies, the value of a longer one is in the row in which its period ends, as in the
files of EnergyPlus. In a CSV file without daily outputs, only its ``.eio`` file tells the design days
from the months of the run period: keep it too if the model simulates them.

:doc:`hourly_plotting` explains the hourly indicators of each evaluation (share of hours outside
an adaptive comfort band, peaks, operating hours), the comfort screening and the hourly plots.

Sensitivity analysis
^^^^^^^^^^^^^^^^^^^^

After a plan of ``sampling_sobol`` or ``sampling_morris`` has been simulated,
``run_sensitivity_analysis()`` computes the sensitivity indices of each output with SALib, and
``run_sensitivity_analysis_by_epw`` does it separately for each weather file. The parameters of those
plans are ranges, with every parameters type; for those of the setpoints of the SET, see *The setpoints
of the SET* above.

The analysis must be that of the sampling of the plan, and SALib cannot tell: it analyses the results
of a Morris plan whose number of rows is also that of a Sobol plan as such, and those of a Morris plan
with another number of levels, without an error, and those indices mean nothing. Since accim 1.2.0,
the results say the sampling of their plan (``outputs_param_simulation.attrs['sampling']``, which
``run_parametric_simulation`` copies from the plan; the Pickle and JSON files of the results keep it),
and the analysis is that of the plan:

- ``method`` and ``num_levels`` are not needed: they are those of the plan.
- A ``ValueError`` is raised if another method or another number of levels is asked for, if
  ``calc_second_order=False`` is asked for the results of a plan of ``sampling_sobol`` (which has the
  rows of the second-order indices), or if the plan was drawn with another sampling method
  (``sampling_lhs``, ``sampling_full_factorial`` or ``sampling_full_set``).
- A ``ValueError`` is raised too if the results have not as many rows as that plan for each model and
  weather file. The rows chosen from the results (the best ones, or those of a ``data_filter`` of
  ``run_sensitivity_analysis_by_epw`` that does not keep whole models or weather files) still say the
  sampling, and SALib would analyse them without an error. Neither the order of the rows nor their
  values are checked. To analyse some rows that SALib can analyse on their own (the first trajectories
  of a plan of Morris, in a study of its convergence), delete the record from them (``del
  results.attrs['sampling']``, as the error says): they are then analysed with the arguments of the
  call.
- The results that do not say their sampling (those of a plan made without those methods or read from
  a CSV file, the results read from a CSV file, and those of accim before 1.2.0) are analysed with the
  arguments of the call, as before, and nothing is checked: ``method`` (by default, ``'sobol'`` in
  ``run_sensitivity_analysis`` and ``'morris'`` in ``run_sensitivity_analysis_by_epw``) and
  ``num_levels`` (4 by default) must be those of the plan.
- The results of two sessions joined with ``merge`` say the method and the number of levels (or the
  rows of the second-order indices) of their plans, when both say the same, and are analysed with
  them; they do not say a number of samples, so their rows are not counted. If the two plans do not
  share them, the merged results say no sampling.

.. code-block:: python

    sim.sampling_morris(num_samples=10, num_levels=6, seed=1)
    sim.run_parametric_simulation(out_dir='sensitivity', processes=4)
    sim.outputs_param_simulation.attrs['sampling']
    # {'method': 'morris', 'num_samples': 10, 'num_levels': 6, 'seed': 1}
    indices = sim.run_sensitivity_analysis()         # Morris, with 6 levels
    sim.run_sensitivity_analysis(method='sobol')     # ValueError: the plan is one of sampling_morris()

The analysis needs the ranges of the parameters, which the files of the results do not keep: it takes
them from the problem of the session, that of ``set_problem``. A session that only loaded the results
with ``load_outputs_parametric`` has, at most, the names of their parameters, and a ``ValueError``
says so (since accim 1.2.0; before, an ``AttributeError`` that did not say what the session lacked).
To analyse loaded results, run the script of the study up to ``set_problem()`` (its parameters with
their ranges, and its outputs) and load the results in that session, or call ``set_parameters``,
``set_output_readers`` and ``set_problem`` after loading them.

Since accim 1.2.0, ``sampling_sobol`` draws its plan with ``SALib.sample.sobol``
(``SALib.sample.saltelli``, which accim used before, is deprecated in SALib). The plan has the same
number of rows, but its Sobol sequence is scrambled: without a ``seed`` it is another plan in each
call, and it is not the plan of accim 1.1.0 for the same ``num_samples`` (which should still be a
power of 2).

accim requires SALib 1.5.2 or later (``setup.py``), the oldest SALib that works with NumPy 2 and
pandas 3, which pip installs with accim: SALib 1.4.8 fails with NumPy 2, and SALib 1.5.0 and 1.5.1,
with pandas 3. (The functions of SALib take every argument that accim gives them since SALib 1.4.8:
``SALib.sample.sobol`` is of SALib 1.4.6, and the argument ``scaled`` of its analysis of Morris, of
SALib 1.4.8.) SALib 1.5.2 requires NumPy 2.0 or later. pip updates an older SALib when it installs
accim.

Decision support and sessions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

- ``run_clustering`` groups the solutions into families (KMeans) by parameters or by objectives, and
  returns them in a table with the column ``Cluster_ID``; the stored results do not change. With
  ``pareto_only=False``, the simulations that failed and the rows without a value in some of those
  objectives are left out, with a warning that says how many.
- ``run_robustness_analysis`` simulates chosen solutions again with other weather files. It needs a
  session with the model, outputs and parameters of the study.
- ``merge`` and ``merge_all`` join the results of several sessions. Those of two optimisations with the
  same objectives and constraints get one front, ``pareto-optimal`` among the evaluations of both; with
  other ones, each row keeps the status that it has in its session, and a warning says why. If the sessions
  are of other models, ``set_building_floor_area`` after the merge finds the floor area of each of them.
- ``compare_with`` checks whether two runs give the same results (the sampling and the constraints that
  the results say are not compared, unless its ``ignore_attr_keys`` leaves ``'sampling'``,
  ``'constraints_names'`` and ``'constraint_bounds'`` out). The ``equal`` of its report is ``None``, and not
  ``True``, when nothing differs but no output could be compared (two studies with other outputs, for
  example): the ``messages`` of the report say why.
- ``set_category_mapping`` adds columns derived from the names of the weather files and models (for
  example city and scenario) to group the results; ``preview_category_mapping`` shows them before any
  simulation, and ``add_epw_suffix_category`` makes one from the last part of the names of the weather
  files (``_tmy``, for example). ``build_simulation_summary`` summarises what was simulated.

Practical advice
----------------

- Count the simulations before running, and start with a small plan or budget.
- Remember that ``reduce_runtime`` shortens the run period to 1 January unless you give the whole
  year, and that the design days enter the annual results unless
  ``Run_Simulation_for_Sizing_Periods`` is ``'No'``.
- Hourly analysis needs hourly outputs and the CSV files of the simulations: plan it before
  running, or simulate the chosen cases again.
- Save the plan of a Latin hypercube if you need to repeat it.
- Give each model the design days of the place of its weather files: EnergyPlus sizes the HVAC systems with those of
  the IDF, whatever the weather file is, and the VRF systems of accim sized with those of a cooler place cannot keep
  the setpoints of a hotter one (section 4.2 of :doc:`4_detailed use`, *The design days have to be those of the place
  of the weather file*). A study with weather files of several climates, or of the present and the future, needs one
  model for each climate. ``run_parametric_simulation()``, ``run_optimisation()`` and ``run_robustness_analysis()`` warn
  of it (``DesignDaysWarning``) before the first simulation, if the design days of a model are more than 3 K milder than
  the hottest hours of a weather file, or 6 K milder than the coldest ones.
- Use the same weather files and models for all the cases you compare; the sampling methods do
  this for you.
- For aPMV setpoints, check the inputs of the People objects (activity, clothing, air velocity and
  work efficiency), and the dates of the cooling season for the hemisphere of the weather file.
- For the setpoints of the SET, time one simulation before the study: those that need the hook of the
  Python API take longer (in a year of the sample model, about 2 times with ``'set setpoints'`` and 3.5 times
  with comfort standard 24). The fallback of the EMS (``'ems_fallback': True``, with comfort standard 24
  and with the setpoints of the SET whose hook reads the occupants from the People objects) runs with
  EnergyPlus alone. The same goes for the setpoints of the ATHB and of the PMV of a hook (in that year,
  about 4 and 5.5 times), which have no fallback.

Where each topic is in the notebooks
------------------------------------

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Topic
     - Notebooks
   * - First run and check of the environment
     - 00
   * - Custom adaptive model: ranges, Latin hypercube, full factorial and custom plans, m-n filter
     - 01, WF1
   * - Predefined comfort models: all the combinations
     - 02, WF2
   * - aPMV setpoints
     - 03, WF3, WF5
   * - Output objects: discovery, selection, duplicates and preflight
     - 04
   * - Sobol and Morris sensitivity analysis
     - 05
   * - Several models and weather files, custom plan, besos parameters, time series outputs
     - 06
   * - Optimisation with NSGA-II
     - 07, WF4, WF5
   * - Other algorithms, feasible solutions and Pareto plots
     - 08
   * - Hourly and monthly results, normalisation and plots of saved results
     - 09, WF2
   * - Compromise solutions, clustering, robustness and merging sessions
     - 10, WF4
   * - Setpoints of the SET: a parametric simulation with their hook, and an optimisation of the causal
       SET band with the fallback of the EMS and the objectives of the comfort of the SET
     - 11
   * - Comfort screening with hourly indicators
     - WF1, WF4

:doc:`jupyter_notebooks/parametric_and_optimisation_examples/index` explains how to run them.
