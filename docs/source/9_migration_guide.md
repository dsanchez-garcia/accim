# 9. Migrating from earlier versions of accim

This page says what changes in the scripts and in the results from one version to the next: from accim 0.x to accim
1.0.0 (sections 9.1 to 9.3), in accim 1.1.0 (section 9.4) and from accim 1.1.0 to accim 1.2.0 (section 9.5).

accim 1.0.0 is a refactoring of the package: the code follows the conventions of Python (PEP 8), it is split
into smaller modules, it is faster, and it can run the simulations through the Python API of EnergyPlus
({ref}`python-api-backend`). The usage does not change, apart from the names of some classes, functions and
arguments, which did not follow the naming conventions of Python.

**The scripts written for accim 0.x still work**: the old names are kept as deprecated aliases, which show a
`DeprecationWarning` with the new name. Python hides these warnings by default, except in Jupyter notebooks and
in the code of the script that you run; to see all of them, run Python with `-W default::DeprecationWarning`.
The old names will be removed in a future version, so it is recommended to use the new ones.

The usage of `accim.parametric_and_optimisation` (`ParametricSimulation`, `OptimisationSimulation`, the
predefined models...) does not change, apart from the names of the parameters and of the arguments of its classes,
which are now those of `AddAccis` and `modify_accis` (see section 9.2; the old names keep working). Its results only
change for the models whose natural ventilation
is given by `ZoneVentilation` objects, which accim 0.x did not control in this module, for the optimisations
with OMOPSO, SMPSO, CMAES, GeneticAlgorithm and EvolutionaryStrategy (whose generations now have
`population_size` solutions), and in the post-processing (the daily and monthly tables, and the year of the
hourly tables without `start_date`), and the full-set plans of the predefined models no longer keep some
invalid combinations (see section 9.3). Some settings that always failed now run (`comfort_standard` 0 and 22 with
any `comfort_mode`, the baseline of `AccimPredefModelsParamSim`, PAES), and others stop with a clear error before the
optimisation starts, or instead of giving wrong values per m2 (see 9.3).

## 9.1 Classes, functions and modules

| accim 0.x | accim 1.0.0 |
| :--- | :--- |
| `accim.sim.accis.addAccis(...)` (class) | `accim.sim.accis.AddAccis(...)` |
| `accim.sim.accis_single_idf_funcs.addAccis(idf, ...)` | `accim.sim.accis.add_accis_to_idf(idf, ...)` |
| `accim.sim.accis_single_idf_funcs.modifyAccis(idf, ...)` | `accim.sim.accis.modify_accis(idf, ...)` |
| `accim.sim.accis_single_idf_funcs.gen_outputs_df(idf, ...)` | `accim.sim.accis.gen_outputs_df(idf, ...)` |
| `accim.sim.accis_single_idf.addAccis(idf, ...)` and its method `modifyAccis(...)` | `accim.sim.accis.add_accis_to_idf(idf, ...)` and `accim.sim.accis.modify_accis(idf, ...)` |
| `accim.sim.apmv_setpoints` | `accim.sim.apmv` (same functions) |
| `accim.run.run.runEp(...)` | `accim.run.run_ep(...)` |
| `accim.run.run.removefiles()` | `accim.run.remove_files()` |
| `accim.data.postprocessing.utils.genCSVconcatenated(...)` | `accim.data.postprocessing.utils.gen_csv_concatenated(...)` |
| `accim.data.postprocessing.utils.preview_Table_cols(...)` | `accim.data.postprocessing.utils.preview_table_cols(...)` |
| `accim.lists.fullEPversionsList`, `accim.lists.epvers_space_objs` | `accim.constants.SUPPORTED_ENERGYPLUS_VERSIONS`, `accim.constants.ENERGYPLUS_VERSIONS_WITH_SPACES` |

`accim.utils` is now a package with several modules (`people`, `editing`, `accim_args`, `versions`, `outputs`,
`verification` and `workspace`), but all its functions can still be imported from `accim.utils`, as before
(for instance, `from accim.utils import reduce_runtime`).

The class `Table` and `rename_epw_files` keep their names. `rename_epw_files` was a class whose constructor renamed
the files; since accim 1.2.0 it is a function (see section 9.5).

The internal modules of `accim.sim` (`accim_Main`, `accim_Base`, `accim_Base_EMS`, `accim_VRFsystem`,
`accim_VRFsystem_EMS`, `accim_ExistingHVAC`, `accim_ExistingHVAC_EMS`, `accim_IDFgeneration`, `setAST_models`,
`dicts`, `lists` and `utils`) have been replaced by new modules (`arguments`, `model`, `build`, `generation`,
`outputs`, `people`, `targets`, `ems`, `hvac`...), which are not meant to be used directly.

## 9.2 Arguments

The arguments of accim 1.0.0 have descriptive names in lower case with underscores (PEP 8), and each one has the
same name in the whole package: in `AddAccis`, `add_accis_to_idf` and `modify_accis`, in the aPMV functions, in
`run_ep`, and in the classes and the parameters of `accim.parametric_and_optimisation`. The old names keep working,
with a `DeprecationWarning`. The EMS variables of the output IDFs (`ComfStand`, `CAT`, `ComfMod`, `HVACmode`,
`adap_coeff_cooling_<target>`...), the tags of the names of the output IDFs (`[CS_`, `[CA_`, `[CM_`...) and the
columns of `Table` keep their names.

The arguments of `AddAccis`, `add_accis_to_idf` and `modify_accis`:

| accim 0.x | accim 1.0.0 |
| :--- | :--- |
| `ScriptType` | `script_type` |
| `SupplyAirTempInputMethod` | `supply_air_temp_input_method` |
| `Output_type` | `output_type` |
| `Output_freqs` | `output_frequencies` |
| `Output_keep_existing` | `keep_existing_outputs` |
| `Output_gen_dataframe` | `make_outputs_dataframe` |
| `Output_take_dataframe` | `outputs_dataframe` |
| `EnergyPlus_version` | `energyplus_version` |
| `TempCtrl` | `setpoint_type` |
| `VRFschedule` | `vrf_availability_schedule` |
| `eer`, `cop` | `vrf_eer`, `vrf_cop` |
| `make_averages` | `add_building_averages` |
| `debugging` | `debug_ems` |
| `ComfStand` | `comfort_standard` |
| `CAT` | `category` |
| `CATcoolOffset`, `CATheatOffset` | `category_cooling_offset`, `category_heating_offset` |
| `ComfMod` | `comfort_mode` |
| `SetpointAcc` | `setpoint_accuracy` |
| `CustAST_ACSTaul`, `CustAST_ACSTall`, `CustAST_AHSTaul`, `CustAST_AHSTall` | `custom_cooling_upper_limit`, `custom_cooling_lower_limit`, `custom_heating_upper_limit`, `custom_heating_lower_limit` |
| `CustAST_m`, `CustAST_n` | `custom_slope`, `custom_intercept` |
| `CustAST_ACSToffset`, `CustAST_AHSToffset` | `custom_cooling_offset`, `custom_heating_offset` |
| `CoolSeasonStart`, `CoolSeasonEnd` | `cooling_season_start`, `cooling_season_end` |
| `HVACmode` | `hvac_mode` |
| `VentCtrl` | `ventilation_control` |
| `MaxTempDiffVOF`, `MinTempDiffVOF`, `MultiplierVOF` | `opening_factor_max_temp_diff`, `opening_factor_min_temp_diff`, `min_opening_factor` |
| `VSToffset` | `ventilation_setpoint_offset` |
| `MinOToffset` | `min_outdoor_temp_offset` |
| `MaxWindSpeed` | `max_wind_speed` |
| `ASTtol_start`, `ASTtol_end_input`, `ASTtol_steps` | `setpoint_tolerance_start`, `setpoint_tolerance_end`, `setpoint_tolerance_step` |
| `ASTtol` (`modifyAccis`) | `setpoint_tolerance` |
| `NameSuffix` | `name_suffix` |
| `verboseMode` | `verbose` |
| `confirmGen` | `confirm` |

The keys of the attribute `arguments` of `AddAccis` have the new names (the old ones still work).

Other arguments:

| Function | accim 0.x | accim 1.0.0 |
| :--- | :--- | :--- |
| `run_ep` (`runEp`, with the old names) | `runOnlyAccim`, `confirmRun`, `num_CPUs`, `EnergyPlus_version` | `only_accim_idfs`, `confirm`, `processes`, `energyplus_version` |
| `apply_apmv_setpoints` | `outputs_freq`, `other_PMV_related_outputs`, `verbose_mode` | `output_frequencies`, `other_pmv_related_outputs`, `verbose` |
| `apply_apmv_setpoints` and `generate_df_from_args` | `adap_coeff_cooling`, `adap_coeff_heating` | `adaptive_coefficient_cooling`, `adaptive_coefficient_heating` |
| | `pmv_cooling_sp`, `pmv_heating_sp` | `pmv_cooling_setpoint`, `pmv_heating_setpoint` |
| | `tolerance_cooling_sp_cooling_season`, `tolerance_cooling_sp_heating_season`, `tolerance_heating_sp_cooling_season`, `tolerance_heating_sp_heating_season` | `cooling_setpoint_tolerance_cooling_season`, `cooling_setpoint_tolerance_heating_season`, `heating_setpoint_tolerance_cooling_season`, `heating_setpoint_tolerance_heating_season` |
| | `dflt_for_<argument>` (for instance, `dflt_for_adap_coeff_cooling`) | `default_<argument>` (for instance, `default_adaptive_coefficient_cooling`) |
| `add_vrf_system` (aPMV) | `SupplyAirTempInputMethod`, `eer`, `cop`, `VRFschedule`, `verbose_mode` | `supply_air_temp_input_method`, `vrf_eer`, `vrf_cop`, `vrf_availability_schedule`, `verbose` |
| `set_zones_always_occupied`, `add_ems_debug_output`, `set_pmv_input_parameters` | `verbose_mode` | `verbose` |
| `Table` | `name_export_rows_with_NaN` | `name_export_rows_with_nan` |
| `get_idd_path_from_ep_version` | `EnergyPlus_version` | `energyplus_version` |

The columns of the DataFrame of `generate_df_from_args` have the new names of the arguments, and
`change_adaptive_coeff` also takes a DataFrame with the old ones (`adap_coeff_cooling`, `adap_coeff_heating`).

The prompts of `AddAccis` still show the old names (for instance, "Enter the ScriptType").

The arguments of the classes of `accim.parametric_and_optimisation` (`ParametricSimulation`,
`OptimisationSimulation` and `AccimPredefModelsParamSim`) have the names of those of `AddAccis`:

| accim 0.x | accim 1.0.0 |
| :--- | :--- |
| `ScriptType` | `script_type` |
| `SupplyAirTempInputMethod` | `supply_air_temp_input_method` |
| `output_freqs` | `output_frequencies` |
| `output_keep_existing` | `keep_existing_outputs` |
| `Output_take_dataframe` | `outputs_dataframe` |
| `EnergyPlus_version` | `energyplus_version` |
| `VRFschedule` | `vrf_availability_schedule` |
| `eer`, `cop` | `vrf_eer`, `vrf_cop` |
| `make_averages` | `add_building_averages` |
| `debugging` | `debug_ems` |
| `verbosemode` | `verbose` |
| `bypass_addAccis` | `bypass_add_accis` |
| `use_dflt_values` (`set_parameters`) | `use_default_values` |

Their attributes `ScriptType`, `temp_ctrl`, `SupplyAirTempInputMethod`, `output_keep_existing`, `make_averages`,
`output_freqs` and `bypass_addAccis` are now `script_type`, `setpoint_type`, `supply_air_temp_input_method`,
`keep_existing_outputs`, `add_building_averages`, `output_frequencies` and `bypass_add_accis` (the old names are
deprecated aliases).

The parameters (the keys of `accis_params_dict` in `set_parameters`, and the columns of the plans and of the
results) have the names of the arguments of `modify_accis` and `apply_apmv_setpoints`:

| accim 0.x | accim 1.0.0 |
| :--- | :--- |
| `ComfStand`, `CAT`, `ComfMod` | `comfort_standard`, `category`, `comfort_mode` |
| `CATcoolOffset`, `CATheatOffset` | `category_cooling_offset`, `category_heating_offset` |
| `SetpointAcc` | `setpoint_accuracy` |
| `CoolSeasonStart`, `CoolSeasonEnd` | `cooling_season_start`, `cooling_season_end` |
| `HVACmode`, `VentCtrl` | `hvac_mode`, `ventilation_control` |
| `MaxTempDiffVOF`, `MinTempDiffVOF`, `MultiplierVOF` | `opening_factor_max_temp_diff`, `opening_factor_min_temp_diff`, `min_opening_factor` |
| `VSToffset`, `MinOToffset`, `MaxWindSpeed` | `ventilation_setpoint_offset`, `min_outdoor_temp_offset`, `max_wind_speed` |
| `ASTtol` | `setpoint_tolerance` |
| `CustAST_m`, `CustAST_n` | `custom_slope`, `custom_intercept` |
| `CustAST_ACSToffset`, `CustAST_AHSToffset`, `CustAST_ASToffset` | `custom_cooling_offset`, `custom_heating_offset`, `custom_offset` |
| `CustAST_ACSTaul`, `CustAST_ACSTall`, `CustAST_AHSTaul`, `CustAST_AHSTall` | `custom_cooling_upper_limit`, `custom_cooling_lower_limit`, `custom_heating_upper_limit`, `custom_heating_lower_limit` |
| `CustAST_ASTaul`, `CustAST_ASTall` | `custom_upper_limit`, `custom_lower_limit` |
| `Adaptive coefficient`, `Adaptive cooling coefficient`, `Adaptive heating coefficient` | `adaptive_coefficient`, `adaptive_coefficient_cooling`, `adaptive_coefficient_heating` |
| `PMV setpoint`, `PMV cooling setpoint`, `PMV heating setpoint` | `pmv_setpoint`, `pmv_cooling_setpoint`, `pmv_heating_setpoint` |

The old names of the parameters keep working, with a `DeprecationWarning`, in `set_parameters`,
`accis_parameter`, `sampling_custom`, `run_parametric_simulation(df=...)` and the argument `parameters_names` of
`load_outputs_parametric` and `load_outputs_optimisation`; and these two methods give the new names to the
columns of the results saved by accim 0.x, with a warning. The functions that set the parameters in the models
(`param_accis.modify_ComfStand`...) and the wrapper classes of `accim.parametric_and_optimisation.parameters`
(`ComfStand`...) keep their names, which are those of the EMS variables that they set; the attribute `name` of
these classes is the new name of the parameter. `param_accis.get_custom_model_arguments` returns the coefficients
of the custom model by the names of their parameters (`custom_slope`...).

The argument `hvac_zone_map` of `AddAccis` and `add_accis_to_idf` (and of the classes of
`accim.parametric_and_optimisation`) is deprecated and has no effect: it gave the zones of the HVAC objects that `ex_mm`
could not find, and `ex_mm` no longer needs them (see 9.3). Giving it raises a `DeprecationWarning`.

Five new arguments of `AddAccis` and `add_accis_to_idf` (and of the classes of `accim.parametric_and_optimisation`)
adapt the existing HVAC systems (`ex_ac`, `ex_mm`) so that they keep the operative temperature between the setpoints
(see section 4.1.1): `existing_hvac_operative_temperature_control` (`True` by default: the thermostats of the occupied
zones control the operative temperature; `False` keeps the thermostats as accim 0.x did, see 9.3),
`existing_hvac_radiant_setpoints` (`True` by default: the radiant systems, ventilated slabs and cooling panels of the
occupied zones follow the setpoints; `False` keeps them as accim 0.x did, see 9.3),
`existing_hvac_availability_schedule` (`None` by default), `existing_hvac_widen_outdoor_temperature_limits` and
`existing_hvac_ideal_loads_backup` (`False` by default). With their values other than the default, accim 0.x had no
equivalent.

## 9.3 Changes in the output IDFs and in the behaviour

The output IDFs of accim 1.0.0 have the same objects as those of accim 0.x, except for the EMS programs that hold
the arguments of the zones (the first item below) and the corrections below.
The new version was checked against accim 0.x with the output IDFs of 29 configurations (all script types,
temperature and PMV control, all the comfort standards, aPMV setpoints, `add_accis_to_idf` and `modify_accis`),
which are identical apart from these corrections (the golden master of the repository, `tests/core/golden_master`,
repeats this comparison), and with short parametric and optimisation studies (the IDFs
of each class of `accim.parametric_and_optimisation` and their results):

- **Each occupied zone can have its own arguments** (comfort standard, category, comfort mode, HVAC mode,
  ventilation control, tolerance, custom model...), with the new argument `zone_arguments` of `AddAccis` and
  `modify_accis` (see section 4.2). In the EMS, each zone has all its arguments in a program
  `SetInputData_<zone>`: those that were in `SetInputData` and also those that were in `SetVOFinputData`,
  `ApplyCAT` (`CATcoolOffset`, `CATheatOffset` and the offsets of the custom model, now `CustAST_ACSToffset` and
  `CustAST_AHSToffset`), `SetAppLimits` (the applicability limits of the custom model, now `CustAST_ACSTaul`...)
  and `SetAST` (`SetpointAcc`, `m` and `n`); `SetInputData` and `SetVOFinputData` no longer exist, and `SetAST`
  only runs `SetAST_Master` (the output IDFs of `AddAccis` no longer append the lines of their comfort model to
  it). A program `RunACCIS_<zone>` runs, for each zone, its `SetInputData_<zone>` and then the programs that
  calculate and apply its setpoints, in the order in which they ran in accim 0.x for all the zones at once
  (except `CountHours_<zone>`, which now runs after the setpoints, see the next item); only
  `RunACCIS_<zone>`, `SetGeoVar<zone>` and `InitASTvariables` have calling managers (accim 1.2.0 adds that of
  `SetDesignDayMean`, the first one, and, in the models that need them, others such as those of `SetOutdoorMetric`
  and `CloseWindowsOnDesignDays`). Each zone keeps its own
  setpoints from one timestep to the next (`ACST_<zone>`...), and they are also new outputs
  of each zone (`Comfort Temperature_<zone>`, `Adaptive Cooling Setpoint Temperature_<zone>`...); the outputs of
  the whole model with the same names (`Comfort Temperature`...) keep their names and have the values of the
  last zone, the same as every zone when all the zones have the same arguments. With the same arguments in all
  the zones, the results do not change: the simulations of up to four output IDFs of each of the 29
  configurations (three short run periods and the sizing periods) give the same values as before in all their
  outputs (except the hour counters, corrected as the next item explains).
  `accim.utils.get_accim_args()` returns the arguments of each program `SetInputData_<zone>` (before, the items
  `SetInputData`, `SetVOFinputData`, `SetAST` and `CustAST`), and the attributes `SetInputData` and
  `SetVOFinputData` of the deprecated class `accim.sim.accis_single_idf.addAccis` are `None` (the programs of the
  zones are in its attribute `zone_input_programs`). `modify_accis` and the functions of
  `accim.parametric_and_optimisation` still set the arguments of the models of earlier versions of accim, in all
  their zones.
- **The hour counters of the zones are corrected.** In accim 0.x, `Occupied Comfortable Hours_No
  Applicability_<zone>` kept the value of the previous timestep when the operative temperature was out of the
  setpoints, so after an occupied timestep within them, the following timesteps out of them (occupied or not) also
  counted as occupied and comfortable: it could exceed `Occupied Hours_<zone>` (107 % of them in a week of the
  sample model with natural ventilation), and with EnergyPlus 26.2, `add_building_averages=True` (`make_averages` in
  accim 0.x) stopped EnergyPlus when
  the first timestep was out of the setpoints. Below the heating setpoint within the applicability limits,
  `CountHours_<zone>` set no counter, so `Discomfortable Applicable Cold Hours_<zone>` was never counted and
  `Comfortable Hours_Applicability_<zone>` and the other counters kept the values of the previous timestep; and it
  compared the operative temperature with the setpoints of the previous timestep (0 in the first timestep of
  each environment). It now runs after `SetASTnoTol`, as `CountHoursNoApp_<zone>`. In each timestep, one of the
  five counters with applicability (`Comfortable Hours_Applicability`, `Discomfortable Applicable Hot Hours`,
  `Discomfortable Applicable Cold Hours`, `Discomfortable Non Applicable Hot Hours` and `Discomfortable Non
  Applicable Cold Hours`) is the length of the timestep, and the occupied comfortable and discomfortable hours
  add up to the occupied hours. In mixed mode with `hvac_mode` 0, the ventilation hours are 0: before, they were
  not set, and `add_building_averages=True` stopped EnergyPlus. The setpoints and the other results do not change. The
  models of earlier versions of accim keep their counters (`modify_accis` does not change them): add the ACCIS
  to the input models again. Section 4.7.1 explains how to get the percentage of the occupied hours within the
  setpoints.
- **`ex_mm` works with any existing HVAC system.** In accim 0.x, it looked for one heating and one cooling object of
  each zone (through the zone equipment, the air loops or the names of the objects, or `hvac_zone_map`) and read
  their coils, so `AddAccis` rejected the models with several kinds of coils (the sample OSM office), and the
  models with zones without cooling or heating equipment (the sample model with electric radiators) and some others
  (the in-memory functions with the OSM office) stopped EnergyPlus ("used in expression has not been
  initialized"). Now it reads, for each zone and window, the load to the setpoints that the thermostat of the zone
  asks for (sensors `<zone>_LoadToSetpoint` and `<window>_LoadToSetpoint` of the output `Zone Predicted Sensible
  Load to Setpoint Heat Transfer Rate`, instead of `<zone>_CoolCoil` and `<zone>_HeatCoil`, and without the program
  `InitExisHVACCoils`): the HVAC system is off when it is 0. With the sample model with PTACs, the results are the
    same; with the cooled beams, whose coils were read before, the windows open fewer times while the thermostat asks
    for cooling (only in the timestep in which it starts asking, as with the coils of the other systems); and the
    models with radiators and the OSM office now simulate. `vrf_mm` does not change.
- **The thermostats of the existing HVAC systems control the operative temperature.** In accim 0.x, with `ex_ac`
  and `ex_mm`, the thermostats of the model kept controlling the air temperature, while the adaptive setpoints are
  setpoints of the operative temperature (the VRF systems of accim always controlled it), and only the setpoint object
  of the first control of each thermostat got the setpoints of accim. So the operative temperature could be out of
  the setpoints in many hours (in a year in Seville, 23 to 47 % of the occupied hours of the sample OSM office), and
  with the thermostats of the example files of EnergyPlus (a single cooling, a single heating and a dual setpoint
  object shared by all the zones, with a control type schedule), the zones kept the setpoints of the model in most of
  the year and EnergyPlus stopped (the heating setpoint schedules that the EMS actuates were missing). Now, with
  temperature setpoints, the thermostat of each occupied zone has a dual setpoint object of its own with the setpoint
  schedules of the zone, a control type schedule that always selects it, and a
  `ZoneControl:Thermostat:OperativeTemperature` object, as those of the VRF systems (section 4.1.1). The output IDFs
  of the models whose thermostats already worked so (those of DesignBuilder, as the sample models with PTACs,
  radiators and cooled beams) do not change; those of the others do, and the operative temperature stays between
  the setpoints in more hours (86 to 93 % of the occupied hours of the OSM office, the rest because its HVAC system
  is off while it is occupied, which the new argument `existing_hvac_availability_schedule` changes).
  `existing_hvac_operative_temperature_control=False` keeps the thermostats as accim 0.x did. With the existing HVAC
  systems, accim also warns if their availability or their outdoor temperature limits can switch them off (see
  section 4.1.1).
- With the existing HVAC systems and temperature setpoints, the radiant systems (`ZoneHVAC:LowTemperatureRadiant:*`,
  `ZoneHVAC:HighTemperatureRadiant`), ventilated slabs and cooling panels of the occupied zones follow the setpoints
  of accim, with the operative temperature (section 4.1.1). In accim 0.x they kept the setpoint schedules of the
  model, since they do not follow the thermostats of the zones, so these zones kept the setpoints of the model (in a
  year in Seville, 65 to 82 % of the occupied hours of the example file `RadLoHydrHeatCoolAuto` of EnergyPlus within
  the setpoints of accim, and 99.5 to 100 % now). The output IDFs of the models with these objects change;
  `existing_hvac_radiant_setpoints=False` keeps them as accim 0.x did, and warns about them.
- The output IDFs are the same in every run: the zones, and the objects of each zone, are always in the same
  order. Before, the order of the zones could change from one run to another. Since EnergyPlus adds up some
  results (the meters, for instance) in the order of the objects, the results of a model whose objects are in a
  different order than with accim 0.x may differ in their last digits (rounding).
- In mixed mode, `add_accis_to_idf`, and so `accim.parametric_and_optimisation`, controls the natural ventilation
  of the models without AirflowNetwork through their `ZoneVentilation:WindandStackOpenArea` and
  `ZoneVentilation:DesignFlowRate` objects, as `AddAccis` has done since accim 0.7.8: a schedule
  `Vent_Sch_<zone>`, actuated by the EMS programs of the windows, opens them. In accim 0.x, the in-memory
  functions left these objects with the schedules of the input model (always open in the sample models) and
  added no programs for them, so the ventilation controls and the arguments of the opening factor
  (`opening_factor_max_temp_diff`, `opening_factor_min_temp_diff`, `min_opening_factor`),
  `ventilation_setpoint_offset`, `min_outdoor_temp_offset` and `max_wind_speed` had no effect on these models, and their parametric and optimisation studies give different results now.
- With the VRF systems (`script_type` 'vrf_ac' and 'vrf_mm'), `add_accis_to_idf`, and so
  `accim.parametric_and_optimisation`, enables the zone, system and plant sizing calculations of the model, as
  `AddAccis` does, and so does `accim.sim.apmv.add_vrf_system`. The VRF systems of accim are autosized, so
  EnergyPlus stopped with the models whose zone sizing calculation was off ("a zone sizing run must be done"); the
  models that already ran do not change their results. With the existing HVAC systems, the sizing calculations do
  not change. EnergyPlus also needs sizing periods: when a model has none, accim now warns (with `AddAccis` too)
  that EnergyPlus will stop, and recommends adding the design days of the location or
  `SizingPeriod:WeatherFileDays` objects.
- With the VRF systems, accim removes the `ZoneHVAC:IdealLoadsAirSystem` objects of the input model (`AddAccis`,
  `add_accis_to_idf`, and so `accim.parametric_and_optimisation`, and `accim.sim.apmv.add_vrf_system`). The VRF
  systems replace the zone equipment lists and connections of the model, so in accim 0.x these objects were left
  unconnected (with their availability schedules set to 'On'), and EnergyPlus reported a severe error for each of
  them ("Orphaned ZoneHVAC object found"). The results do not change.
- The subprograms of ESP CTE and INT ISO7730 (`SetAST_CS0_0` and `SetAST_CS22_0`), whose setpoints do not depend
  on the comfort mode, set them whatever `ComfMod` is. In accim 0.x they only did so with `ComfMod` 0, which the
  output IDFs of `AddAccis` have, but not the models of `accim.parametric_and_optimisation`, whose baseline has
  `ComfMod` 3, so a plan with `comfort_standard` 0 or 22 stopped EnergyPlus ("Variable = 'ACST' used in expression
  has not been initialized!") unless it also set `comfort_mode` 0. The text of these two subprograms changes in all the
  output IDFs, not their results, and `modify_accis` updates them in the models of earlier versions of accim.
- The heating setpoints of CHN Yang (`comfort_standard` 6) with `comfort_mode` 2, when the prevailing mean outdoor
  temperature is within the applicability limits, are `PMOT*0.32+14.88` (category 80) and `PMOT*0.31+17.14`
  (category 90), plus the tolerance, as in the source of the standard and in `comfort_mode` 3. In accim 0.x they
  were the cooling setpoints (`PMOT*0.30+25.9` and `PMOT*0.30+23.6`), so the heating setpoint was the cooling one
  (except for the tolerances) and the HVAC systems kept the zones at that temperature. The text of the subprogram `SetAST_CS6_0` changes in
  all the output IDFs (they have the subprograms of all the comfort standards), and the results only with comfort
  standard 6 and comfort mode 2.
- The plans of `sampling_full_set` with the predefined models (`drop_invalid_param_combinations`) are checked rule
  by rule: before, a column missing from the plan (`category`, for instance) or a comfort standard without a table
  of valid categories and comfort modes (99) skipped all the remaining rules of the row, so these plans could keep
  invalid comfort modes, or `ventilation_control`, `ventilation_setpoint_offset`, `min_outdoor_temp_offset` and
  `max_wind_speed` with `hvac_mode` 0. The setpoints of ESP CTE (`comfort_standard` 0) depend neither on the
  category nor on the comfort mode, and those of INT ISO7730 (22) not on the comfort mode, so their rows are kept
  only with the first value of these columns in the plan, one row for each combination of the other parameters.
  Before, the rows of ESP CTE were dropped when the plan had `category` or `comfort_mode`, so a plan with these
  columns could not compare ESP CTE with the other comfort standards, and those of INT ISO7730 were kept only with
  `comfort_mode` 0.
- The baseline of `AccimPredefModelsParamSim` (the custom comfort model: `comfort_standard` 99, `category` 80,
  `comfort_mode` 3) has the default coefficients that `ParametricSimulation(parameters_type='accim custom model')`
  applies (those of ASHRAE 55 with 80 % acceptability: `custom_slope` 0.31, `custom_intercept` 17.8, offsets
  ±3.5, applicability limits 10 and 33.5). In
  accim 0.x it had no coefficients, so its heating setpoint was above the cooling one and EnergyPlus stopped in
  the test simulations of `discover_available_outputs()` and `set_output_*_to_idf(validate=True)`, and in the
  plans without `comfort_standard`; the rows of the plans with another `comfort_standard` do not change.
- `run_optimisation()` runs PAES, which evolves one solution, without `population_size` (platypus rejected it),
  and PAES and EvolutionaryStrategy, which evolve each solution from one parent, with a mutation as their variator
  (with the crossover that besos gives every algorithm, EvolutionaryStrategy stopped after the initial
  population). With OMOPSO, SMPSO, CMAES, GeneticAlgorithm and EvolutionaryStrategy,
  `population_size` is also the size of each generation (`swarm_size` or `offspring_size`, unless
  `algorithm_options` gives them): platypus ignored it for them, or took it only as the initial population, so
  they evaluated 100 solutions in each generation, and their results change. `run_optimisation()` checks the
  settings of the algorithm before it starts, and stops with a clear error with `'ParticleSwarm'` (the abstract
  base class of the particle swarms of platypus, which never ran: use `'OMOPSO'` or `'SMPSO'`), with the epsilon
  algorithms (`'EpsMOEA'`, `'OMOPSO'`, `'EpsNSGAII'`) without `algorithm_options={'epsilons': [...]}`, with
  `'NSGAIII'` without `divisions_outer` or with maximised objectives, with `'SPEA2'` and a `population_size`
  below 3, with `'OMOPSO'`, `'SMPSO'` and `'CMAES'` and categorical parameters, and with the single-objective
  algorithms and several objectives. Before, these settings failed once the first case had started (section 9.5 has
  the changes of the algorithms in accim 1.2.0).
- With constraints, the `pareto-optimal` column of `run_optimisation()` and `keep_sim_files='non-dominated'`
  compare the evaluations as platypus does: an evaluation that meets the constraints dominates any that does not.
  In accim 0.x they only compared the objectives, so an evaluation that did not meet the constraints could be
  marked pareto-optimal, and could make the folder of the best one that met them be removed. Without constraints,
  the front is the same, except that the evaluations whose objectives are not finite numbers are no longer
  pareto-optimal.
- A parametric run resumed from a checkpoint (`resume_from_checkpoint`) reuses the simulations whose model (its
  objects and the files that they name), weather file and outputs (what they read and the code of their functions
  too) are the same, besides their names and parameters, so the simulations of a checkpoint written by accim 0.x
  are run again.
- The post-processing of `accim.parametric_and_optimisation` follows the calendar of EnergyPlus, which labels
  each hourly or timestep value with the end of its interval: the daily and monthly tables add the value of
  24:00 to its own day and month (before, to the next ones, so a 3-day run gave 4 daily rows). Without
  `start_date`, the first hour of the hourly tables is of 2023, or of the year (2022, 2021 or 2024) with which only
  the years with a 29 February in the simulation are leap years (before, always of 2024, so a standard year got a
  29 February and every value from 1 March was labelled one day early); an explicit `start_date` keeps its year. The
  files whose dates have the year (`OutputControl:Timestamp`, EnergyPlus 25.1 or later) give the tables with it.
- The values per m2 (`normalize_outputs()`, `normalize_per_m2=True`, also in the plots) convert only the columns
  in J and the meters and objectives without unit (before, every column whose name contained Heating, Cooling,
  Energy..., such as the adaptive setpoint temperatures, in °C), are divided once (the daily, monthly and
  run-period tables of an hourly table already in kWh/m2 were divided again), and stop with a `ValueError` when
  an IDF of the results has no floor area or a table without `idf` column has several (before, their rows were
  divided by 1 m2 or by the area of the first IDF). The IDF files with an upper-case `.IDF` extension get their
  area. The hourly methods explain which simulation files are missing and which storage options removed them,
  and warn when they leave some simulations out. In the daily, monthly and run-period tables, the sums of the
  outputs that a simulation does not report (the zones or meters of another IDF) are empty instead of 0, and the
  simulations without category (with `apply_category_mapping()`) are kept; the groups of `split_by` are
  normalised with their table.
- The combinations of comfort standard and comfort mode that have no setpoints (comfort standards 4, 5 and 99
  with the comfort modes 0, 1 and 2; 6 with 0 and 1; 11 with 0) are skipped with a warning. Before, accim wrote
  output IDFs for them, which stopped EnergyPlus (a setpoint used before it is set).
- With natural ventilation only (`hvac_mode` 1), the ventilation controls 2 and 3, which only apply to mixed
  mode, are skipped.
- The tolerances from `setpoint_tolerance_start` to `setpoint_tolerance_end` do not depend on the rounding of the
  floats: before,
  0.1 to 0.3 in steps of 0.1 also gave 0.4.
- The output IDFs are written directly, without the intermediate files `*_pymod.idf`, and much faster.
- The People objects are changed in place: before, accim created them again, and their empty fields took the
  defaults of the IDD (the cold and heat stress temperature thresholds, 15.56 and 30 °C).
- With `ThermostatSetpoint:SingleCooling` objects (script types `ex_ac` and `ex_mm`), accim 0.x added the
  cooling setpoint schedule of a single zone, so EnergyPlus stopped; now it adds one for each zone.
- `add_building_averages=True` no longer adds the building averages of the AirflowNetwork outputs to models
  without
  AirflowNetwork (which stopped EnergyPlus), an empty average of the ventilation hours, or averages of the
  operative temperature that included the sensors of the windows; and it reuses the sensors of the zones whose
  names differ only in upper and lower case, which EnergyPlus took as duplicates.
- accim no longer adds program calling managers to the EMS programs that the input model already had.
- The repeated `Output:Variable` objects are removed.
- `modify_accis` keeps the current values of the arguments that are `None` (in each zone), and works with the
  models without inputs of the venting opening factor (fully air-conditioned).
- The prompts of the second stage keep `name_suffix`, `verbose` and `confirm` of the call.
- `output_idfs` maps the name of each output IDF to its own IDF object (read when it is used).
- `run_ep` names the output files after the whole name of the EPW: before, it cut the name at its first dot
  (`model[USA_CO_Golden-NREL` for `USA_CO_Golden-NREL.724666_TMY3.epw`), so the EPWs whose names differ after a
  dot overwrote each other's results.
- Importing accim no longer imports besos, dask and platypus or changes them; the patches that besos needs are
  applied by `accim.parametric_and_optimisation`. `accim.sim` does not import besos either, so it is imported
  much faster.
- The block and building totals of `Table` add up only the outputs of the zones: before, those of `Comfortable
  Hours_No Applicability` also added up the occupied comfortable and discomfortable hours of the zones (whose
  names contain it), and those of the outputs that `add_building_averages` averages (the operative temperature,
  the
  hours...) also added up their building averages.

## 9.4 Changes in accim 1.1.0

accim 1.1.0 reads, changes and writes the models with eppy, whose methods replace code of accim, so that the code
of `accim.sim` is easier to understand, and its output IDFs are easier to read. The usage does not change, except
for the comfort standard of the output IDFs (see below). What you may notice:

- **Only the EMS code of the comfort standards of each output IDF**: the output IDFs of `AddAccis` only have the
  code of the comfort standards of their zones in the EMS programs that depend on it (`SetComfTemp`,
  `SetAppLimits`, `ApplyCAT`, `CountHours_<zone>`, `SetAST_Master` and the subprograms `SetAST_CS<n>_<chunk>`),
  instead of that of the 24 comfort standards, and give the same results (an output IDF of the sample model with two
  zones goes from 645 to 357 KB). To change the comfort standard of an output IDF, use `modify_accis()`, which adds
  the code of the comfort standards that it sets: if you change it by hand in the programs `SetInputData_<zone>`,
  EnergyPlus stops, because the setpoints of a comfort standard without its code are not set. The category, the
  comfort mode and the other arguments can still be changed by hand (since accim 1.2.0, not the ventilation control of
  a zone with the automatic opening of the windows, which is the default of mixed mode: section 9.5). The models of
  `add_accis_to_idf()`, and those of the parametric module, keep the code of all the comfort standards (with an output
  IDF of `AddAccis` and `bypass_add_accis=True`, the parametric module adds the code of the comfort standards of its
  samples).
- **Indented EMS programs**: the lines of the EMS programs are indented inside the blocks `IF` and `WHILE`, so
  that it can be seen where each block begins and ends. EnergyPlus ignores these spaces.
- **The estimated size of the results**: before asking whether to write the output IDFs, `AddAccis` prints the
  estimated size of the results of their simulations (each simulation, and all the output IDFs with one EPW), which
  depends on their outputs, and keeps it in its attribute `results_size`; `accim.run.estimate_results_size()` gives it
  for the IDFs and EPWs of a folder, also measured in a simulation (section 4.6 of the detailed use).

- **The models are IDF objects of eppy, not besos**: `load_idf()`, also with `energyplus_version='auto'`, reads the
  models with eppy and the IDD of their EnergyPlus version, and so do `AddAccis` (`input_idfs` and `output_idfs`),
  `Table`, the Python API backend and the functions of `accim.utils` that read an IDF file. The methods that besos
  adds to its IDF objects (`view_model()`...) are not available on them; read the model with besos
  (`besos.eppy_funcs.get_building()`) if you need them. The functions that receive an IDF object
  (`add_accis_to_idf()`, `modify_accis()`, `apply_apmv_setpoints()`...) accept those of eppy and besos.
- **One EnergyPlus version in each Python session**: eppy reads all the models of a Python session with one IDD,
  so reading a model of another EnergyPlus version stops with a `ValueError` (eppy is already using the IDD...).
  Use a new Python session (in a notebook, restart the kernel) for the models of each version, or update them to
  the same version. Before, with `'auto'`, besos read the model with the IDD that it already had, and only warned.
- **Numbers written as eppy writes them**: in the output IDFs of `AddAccis`, some numbers of the input model are
  written in another way (`2.0` as `2`, `0.00000001` as `1e-08`), with the same values: the simulations give the
  same results.
- **Slower generation of the output IDFs**: eppy saves each output IDF whole (the 140 output IDFs of the sample
  model of `test_generation.py` take about 16 s instead of 5 s).
- Removed internal helpers: `accim.sim.idf_tools` (the methods of eppy replace them; `add_program()` and
  `set_program_lines()` are in `accim.sim.ems.programs`), `accim.sim.generation.IdfWriter` (replaced by
  `set_combination()` and eppy's `IDF.savecopy()`) and `parse_idf`, `read_idf`, `render_idf`, `objects_for_api` and
  `IdfObject` of `accim.sim.energyplus_api` (replaced by `read_ems()` and `prepare_for_api()`, which take IDF objects
  of eppy).

Tests of the existing HVAC systems (`ex_ac` and `ex_mm`) with 618 example files of EnergyPlus 25.1 found problems
that 1.1.0 fixes; some change the output IDFs or the results:

- **The windows of mixed mode** (`vrf_mm` and `ex_mm`, section 4.1.2 of the detailed use): accim finds the windows of
  any AirflowNetwork, not only those named as in DesignBuilder (the doors between zones are no longer opened by the
  EMS); the `ZoneVentilation:DesignFlowRate` objects of the types `Exhaust`, `Intake` and `Balanced` (fans) are no
  longer taken as windows; the `ZoneVentilation` objects of ZoneLists and SpaceLists are split for each zone, and
  their own limits (indoor and outdoor temperatures, delta temperature, wind speed) are removed, so the windows
  ventilate whenever the EMS opens them (the first window of the OSM residential model never ventilated before);
  the occupant ventilation controls of the windows and the hybrid ventilation managers are removed when accim
  controls windows (except the managers of an AirflowNetwork that simulates the air distribution system together
  with the windows). With an
  AirflowNetwork whose `AirflowNetwork Control` is `MultizoneWithDistributionOnlyDuringFanOperation`, the windows
  are its `ZoneVentilation` objects, which EnergyPlus simulates, not its AirflowNetwork openings.
- **Mixed mode (`vrf_mm` and `ex_mm`) on the design days**: the zones are air-conditioned with the windows closed,
  whether they are occupied or not (the sensor `DesignDay` and the schedule `ACCIS Design Days` in the output IDFs),
  so the autosized HVAC systems are sized for the setpoints: they were sized for no load on the design days without
  occupants, and without the timesteps with the windows open. So the sizes of the HVAC systems, and the results, can
  change: with `vrf_mm`, the VRF systems of the sample model are about 6 % smaller.
- **The thermostats of ZoneLists** are split into one thermostat per zone instead of stopping accim with a
  `ValueError`. With `existing_hvac_operative_temperature_control=True`, the thermal comfort thermostats (PMV of
  Fanger) of the occupied zones are removed, and their staged thermostats get the setpoint schedules of the zones.
- **The models with `HVACTemplate` objects**: `AddAccis` expands them (ExpandObjects), so its output IDFs have the
  HVAC objects of the templates instead; `add_accis_to_idf()` stops with a `ValueError` for them with the existing
  HVAC systems (expand the file first with `accim.energyplus.expand_objects()`).
- **The EMS of the models works**: accim keeps their EMS global and internal variables (it replaced them, and
  EnergyPlus stopped).
- **`existing_hvac_operative_temperature_control=False`**: all the occupied zones get their setpoint schedules, so
  EnergyPlus no longer stops with the zones without a thermostat or with a single setpoint.
- **The backup ideal loads air systems** (`existing_hvac_ideal_loads_backup=True`) have NodeLists of their own for
  the inlet and exhaust nodes of the zones, and are not added to the models whose AirflowNetwork simulates the air
  distribution system, nor to the zones of the RoomAir model AirflowNetwork.

## 9.5 From accim 1.1.0 to accim 1.2.0

**Most scripts written for accim 1.1.0 run without changes, and many of their results are other ones.** These are the
changes with the largest effect, each with its entry below. The electricity is that of the HVAC system in a year of the
sample model of two zones, with the scripts of accim 1.1.0 in both versions (EnergyPlus 25.1; Seville with the
`Seville.epw` of the examples of the parametric module):

1. **The windows on the design days in full air-conditioning** (`vrf_ac`, `ex_ac`, `add_vrf_system()`), if the model
   opens them then: 265,430 kWh before and 6,651 now in Seville, 265,184 and 3,840 in Aberdeen (EN 16798-1, category
   II).
2. **The energy per floor area of `Table`** (kWh/m2): half, since accim 1.1.0 gave twice the real one.
3. **The windows of mixed mode where `ventilation_control` is not given**, in the scripts with `modify_accis()` and in
   the parametric studies: they open only as much as each zone needs, with 21 % less in Seville, 26 % less in Chicago
   and 56 % less in Aberdeen (ASHRAE 55).
4. **The comfort standards after their papers** (3 to 6, 9, 10, 13 to 16, 18, 20 and 21): from 30 % less (CHN Yang in
   Chicago) to 45 % more (CHN GBT50785 Cold, category I, in Seville), with the size of the systems (6).
5. **Comfort mode 1 of EN 16798-1 and ASHRAE 55** in mixed mode: 39 % less in Seville; 16 to 20 % less in Aberdeen, with
   more heating.
6. **The size of the VRF systems of accim**, with the setpoints that depend on the outdoor temperature: 9 to 24 % less.
   The design days of the IDF have to be those of the place of the weather file: with those of a milder place, the
   former systems could hold the setpoints, and those of now may not. accim warns of it before the simulations
   ({ref}`section 4.2 <design-days-warning>`).
7. **The static setpoints** (comfort mode 0) in mixed mode in cool climates: 13 % less in Aberdeen.

With the existing HVAC systems of the model (packaged units, comfort mode 3), the results of mixed mode (`ex_mm`) are
the same, and those of full air-conditioning (`ex_ac`) change by (1): 15 and 25 % less in Seville, 33 and 50 % less in
Aberdeen.

The functions that prepare the files, run the simulations and read their results no longer ask questions, so they run
unattended; `AddAccis` still asks for the arguments that it does not get. In a script written for accim 1.1.0, change:

- **The answers to the questions**, which are now arguments or errors. A script that scripted these answers (by
  replacing `input()`, or in the standard input) must give the arguments instead, since its answers go to the questions
  that are left: `run_ep` takes the EnergyPlus version for its answer to whether to proceed, and ends without simulating
  and without an error.

  | Function | Question of accim 1.1.0 | accim 1.2.0 |
  | :--- | :--- | :--- |
  | `rename_epw_files` | The files to amend, and their cities | `amendments={'<file>': '<city>'}` |
  | | The files to exclude | `exclusions=['<file>']` |
  | | Whether to rename the files and to delete the original ones | `confirm_renaming` and `confirm_deletion` (it still asks if they are not given) |
  | `run_ep` | The EnergyPlus version | `energyplus_version='auto'` if it is not given |
  | `run_ep`, `estimate_results_size` | Whether to run only the output IDFs of accim | `only_accim_idfs=True` if it is not given |
  | `run_ep` | Whether to proceed | `confirm=True` (it still asks if it is not given) |
  | `Table` | The zones to exclude | `level_excluded_zones` (none if it is not given) |
  | | The blocks and their zones | `block_zone_hierarchy` (an error without it, if the names of the zones do not give their blocks) |
  | The figures of `Table` | New names for the rows and columns of subplots | `rows_renaming_dict` and `cols_renaming_dict` (they keep their names if they are not given) |
  | | Whether to proceed | None: `confirm_graph` is no longer used |
  | `wrangled_table` and the figures of `Table` | Another variable, category or baseline, if one was not valid | A `ValueError` with the valid ones |
  | `wrangled_table(check_index_and_cols=True)` | Which variables to keep | `vars_to_keep` (it prints the variables and their values, and asks nothing) |

- **`rename_epw_files`** is a function, which returns the paths of the files written, instead of a class. Its argument
  `filelist` is now `epw_files` (the old name works, with a warning), and an empty list means no files, not all those of
  the folder. It no longer overwrites files, unless `overwrite=True`. `give_address_ssl` and `give_address_openssl` are
  deprecated names of `give_address`. Some of the new files get other names: with `rename_city_dict` and without
  `country_to_city_dict`, they have the city, which accim 1.1.0 left empty (`Spain__Present.epw`); and the country is
  written in ASCII (`Turkiye_Ankara_Present.epw`, not `Türkiye_`).
- **The models of EnergyPlus 9.1 to 9.5** with INT EN16798, JPN Rijal or JPN Aqilah2025 (1, 3 and 23), or with the custom
  model and the outdoor metric `'rmot'`, give a warning. Their results do not change, but they were never exactly those
  of the comfort standards, because of an error in the running mean outdoor temperature of those versions of EnergyPlus:
  up to 1.7 K in the comfort temperature in Seville and in London, and less than 2 % in the electricity of a year
  ({doc}`5_troubleshooting` says how to have the right ones).
- **The errors of the frequencies of `Table`**: a `source_frequency` or `frequency` that is not valid is a `ValueError`
  (before, a `KeyError`).
- **The energy per floor area of `Table`** (kWh/m2, Wh/m2) obtained with accim 0.5.0 to 1.1.0 is twice the real one:
  halve it, or make the tables again with accim 1.2.0 from the same CSV files (section 4.7). `Table` corrects them,
  with a warning, if it finds beside each CSV file its `.eio` file, which `remove_files()` deleted, or its output IDF,
  with a date that is not later. It leaves the others as they are, with another warning: `halved_floor_areas=True` or
  `False` says which they are. The energy in kWh or Wh, and the results of `accim.parametric_and_optimisation`, are not
  affected.
- **The tables and the concatenated CSV files that accim 1.1.0 wrote** can be read. A table or a session that it saved
  (`Table.load()`, `load_session()`, the sessions of the window) keeps its values, so its energy per floor area is still
  twice the real one: a warning names those tables. In a concatenated CSV file (`source_concatenated_csv_filepath`),
  `Table` corrects the floor areas, with a warning, but not the other values of this list that change: write it again
  from the CSV files of the simulations (`concatenated_csv_name`).
- **The windows of mixed mode, in two cases**: with comfort standards 4, 5 and 6 out of their applicability limits, the
  ventilation setpoint is the middle of the setpoints plus `ventilation_setpoint_offset`, instead of 0 °C, with which the
  windows cooled the zones down to their heating setpoint; and with ventilation controls 2 and 3 and the outdoor air at
  0 °C or below, the opening factor is that of the difference between the indoor and outdoor temperatures, instead of
  their sum. The new modes of the windows (`mixed_mode_control`, section 4.2.8, and ventilation control 4) are options: the
  other models with adaptive setpoints only change their results with the changes below.
- **The zones that the existing HVAC systems cannot cool, in mixed mode** (`ex_mm`; those with radiators, baseboards or
  unit heaters only, or without equipment): their windows also open above the cooling setpoint while the outdoor air is
  cooler than the zone, instead of staying closed for a cooling that nothing gives (section 4.2.8.3). In a year in
  Seville of the sample model with electric radiators, the occupied hours more than 1 K above the cooling setpoint go
  down from 2,791 and 2,820 to 2,065 and 2,005, of 3,120. Generate the output IDFs again to have it.
- **The ventilation setpoint of the static setpoints** (comfort mode 0, and 0.1 to 0.5 of comfort standards 13 and 14)
  with ventilation controls 0, 2 and 4 is the middle of the two setpoints plus `ventilation_setpoint_offset`, also within
  the applicability limits of the comfort standard. It was the comfort temperature of the adaptive model there: in warm
  weather often above the static cooling setpoint, and then no window opened, and in cool weather below that middle, so
  the windows opened sooner and the zones needed more heating (section 4.1.2). It changes the results of comfort mode 0
  in mixed mode, and in natural ventilation with ventilation control 0: in a year of the sample model with ASHRAE 55,
  the electricity of the HVAC system changes by 0.2 % in Seville, and in Aberdeen it goes from 8,576 to 7,497 kWh, with
  792 hours with the windows open instead of 1,402.
- **The ventilation setpoint of comfort mode 1 of EN 16798-1 and ASHRAE 55 (1 and 2) out of the applicability limits**,
  from 7 to 15 h, with ventilation controls 0, 2 and 4, is 22.5 °C plus `ventilation_setpoint_offset`. It was 35 °C, the
  middle of its setpoints of those hours (20 and 50 °C: it does not cool then), and the windows of a warm zone stayed
  closed (section 4.1.2). It changes the results of this comfort mode in mixed mode, and in natural ventilation with
  ventilation control 0, in the climates whose running mean leaves the limits. The windows cool the zones then, and with
  ventilation control 0, which opens them in full, the zones need more heating: in a year of the sample model with
  ASHRAE 55 in Aberdeen, 5,421 kWh instead of 2,092 (3,509 with the size that the VRF systems have now, below).
- **The ventilation setpoint of ESP CTE (0) in the last timestep of each day**, with ventilation controls 0, 2 and 4, is
  its own, 22 °C plus `ventilation_setpoint_offset`. It had none, and the zone took that of the zone whose programs ran
  before its own. It only changes the results of the models whose zones have different comfort standards or ventilation
  arguments, if their windows can open at midnight: by 0.4 % at most in a year in Seville of the sample model always
  occupied, with ESP CTE in a zone and ASHRAE 55 in the other one (section 4.1.2). The models of accim 1.0 and 1.1 keep
  theirs in `modify_accis`, unless a zone gets a comfort standard whose code they do not have.
- **The windows of the model on the design days**: in full air-conditioning (`vrf_ac`, `ex_ac` and `add_vrf_system()`)
  they are closed on them, as in mixed mode, and so are, with `ex_mm`, those of the conditioned zones without occupants
  (section 4.1.3). Where the model opened them on its design days, the autosized systems, and with them the energy,
  change, and the change can be the largest of this list. The windows of the sample model open on its winter design day:
  its VRF systems were sized for heating loads of 303 and 357 kW, 1.5 and 1.7 kW now, and in a year in Seville they use
  7,756 kWh instead of 265,430 (`vrf_ac`, EN 16798-1, category II), and 6,651 with the size of the next entry. Generate
  the output IDFs again and simulate them.
- **The size of the VRF systems of accim with `supply_air_temp_input_method='temperature difference'`, with every
  comfort standard**: EnergyPlus sizes them with the setpoints of the mean outdoor temperature of each design day,
  instead of those of 0 °C. They are smaller for the cooling (those of the zones whose setpoints do not depend on the
  outdoor temperature do not change), and the energy changes: in the sample model with ASHRAE 55 in five climates, they
  are 17 to 25 % smaller, with 10 to 17 % less electricity (24 % less with JPN Rijal and 22 % with IND IMAC R 30DRM in
  mixed mode in Seville). What they use without a load goes down too, by 14 % in natural ventilation. With comfort mode
  1 of EN 16798-1 and ASHRAE 55 (1 and 2), whose size was that of their setpoints of the winter, they are 54 to 65 %
  smaller, with 39 % less electricity in a year in Seville. With the other comfort standards there, they are 3 to 38 %
  smaller, but 2 to 6 % larger with comfort modes 1 and 2 of MEX Oropeza DryTropic (18). The other systems, the VRF
  systems of accim with `'supply air temperature'` and the existing HVAC systems, keep the sizes of accim 1.1.0
  ({ref}`section 4.2 <sizing-mean>`).
  - The sizes are those of the design days of the IDF: give the model those of the place of each weather file. The five
    zones of an office with the design days of Honolulu (32.2 °C), simulated in Ahmedabad (IND IMAC C NV, mixed mode),
    are more than 0.5 K above the cooling setpoint in 544 of their 22,100 occupied hours, instead of 17. With design
    days of Ahmedabad (42.4 °C) they are 50, and the office uses 10 % less electricity than with accim 1.1.0. The
    functions that simulate warn (`DesignDaysWarning`, since 2027-01-01) of the IDFs whose design days are much milder
    than a weather file ({ref}`section 4.2 <design-days-warning>`).
  - The models of accim 1.0 and 1.1 keep their sizes in `modify_accis`, unless a zone gets an outdoor mean that the EMS
    calculates. In the parametric module, the parameters `comfort_standard` and those of the outdoor metric of the
    custom model give all the runs of a model with those VRF systems the size of this version, with a warning.
- **The comfort standards that did not have the mean outdoor temperature, the limits or the hours of their papers**
  (section 4.2 of the detailed use, with how much their setpoints change in three climates). Their setpoints change, so
  simulate again the models that you compare with the new ones:
  - JPN Rijal, CHN GBT50785, CHN Yang, AUS Williamson, AUS DeDear, BRA Rupp and CHL Perez-Fargallo (3 to 6, 13 to 16 and
    21) read the mean of their comfort models, of about a week, instead of PMOT, the mean of the 30 previous days; and
    IND IMAC R 7DRM and 30DRM (9 and 10), those of 7 and 30 days, which were swapped. The EMS calculates the means that
    EnergyPlus does not have: give the weather file of the simulations (`epw` of `AddAccis` and `modify_accis`) so that
    they begin with its values, or you get a warning. So do the models with several run periods, since only the first
    one begins with those values: use a model for each. `Table` has them in the column `Tout_metric (°C)`: in the figures
    that draw the setpoints of these comfort standards against the outdoor temperature, use it for the x axis instead of
    the running means of EN 16798-1 and ASHRAE 55.
  - The setpoints of CHN GBT50785 Cold and HotMild (4 and 5) stay within the indoor temperatures of the standard, 18 to
    28 °C (category I) and 16 to 30 °C (II), at any outdoor temperature. Before, those temperatures were the
    applicability limits, of the outdoor temperature, and in Seville the cooling setpoint of comfort standard 4 went from
    26 to 34 °C in category I.
  - The adaptive model of CHL Perez-Fargallo (21) applies up to 12 °C, not 20 °C: in warm weather its setpoints are 5.4 K
    lower. That of the summer of MEX Oropeza DryTropic (18) applies from 22 °C, not 23, and that of MEX Oropeza
    HumTropic (20), up to 40 °C, not 45.
  - IND Dhaka (11) has the static setpoints of comfort mode 0, so `AddAccis` writes one more output IDF for each of its
    categories: before, a warning said that it had none. And comfort mode 1 of IND IMAC R 7DRM (9) runs with the VRF
    systems of accim: EnergyPlus stopped when it sized them.
  - The static heating setpoint of AUS Williamson and DeDear (13 and 14) is that of the day until midnight, not until
    noon. And the static setpoints of comfort mode 2 of IND IMAC C NV and MM (7 and 8) with category 85 are between those
    of 80 and 90: 24.5 and 19.5 °C below the applicability limits and 26.5 and 22.5 °C above them, instead of 25.72 and
    20.77, and 27.89 and 24.26 °C.
  - The models of accim 1.0 and 1.1 keep the setpoints of their version in `modify_accis`, unless a zone gets a comfort
    standard whose code they do not have (section 4.2.1). In the parametric module, the parameter `comfort_standard`
    gives all the runs those of this version. Both warn of the comfort standards whose setpoints change.
- **The static setpoints of BRA Rupp NV and AC (15 and 16)**: comfort mode 0 has those of the category and the season
  (23.5 and 21 °C in winter and 25.5 and 22.5 °C in summer with category 80; 23 and 21.5, and 25 and 23 °C with 90), as
  until accim 0.7.7, instead of 25 and 20 °C; and category 90 with comfort mode 1 has 21.5 °C for heating below its
  applicability limits, instead of 23 °C, the cooling setpoint, with which EnergyPlus stopped when it sized the VRF
  systems (section 4.2).
- **The VRF systems on a model with its own HVAC systems** (`vrf_ac`, `vrf_mm` and `add_vrf_system()`): the equipment of
  its zones is removed whole, with its fans and coils, and a model whose zones are served by loops of air or of water is
  refused, a `ValueError` (a warning of `AddAccis`, which goes on with the other IDFs), instead of a model with which
  EnergyPlus stopped (section 4.1.5).
- **A model whose own EMS objects have names of those of accim** (`OutT`, `DesignDay`, a counter `n`...) is a `ValueError`
  (a warning of `AddAccis`, which goes on with the other IDFs) if its results, or those of accim, would change: they
  shared them without a message. Give those of the model other names (section 4.1.6). There is a warning, and the call
  goes on, if the model has EMS actuators of its own on the windows, the ventilation objects or the setpoints that accim
  controls, or declares global variables with names of those of accim that only a Python script can use.
- **The IDFs that accim cannot take do not stop `AddAccis`** if there are others: those without occupants, of an EnergyPlus
  version that is not supported, not installed or not that of the others, with zones or windows whose names the EMS does not
  take, or that eppy does not read, are left out with a warning (section 4.1), and `AddAccis` stops, with their reasons,
  if none is left. A script that relied on the error has to look at the warnings, or at which IDFs are in `output_idfs`.
- **The output IDFs of accim 1.0 and 1.1 are not input IDFs**: `AddAccis` leaves those that are renamed without their
  `[` out, with a warning, and ends without an error if there are no others; `add_accis_to_idf()` and the classes of
  `accim.parametric_and_optimisation` raise a `ValueError`. Before, they went on with the ACCIS that the model had. Give
  them the model without it, or, in a study, `bypass_add_accis=True`, with which it keeps it (`AccimPredefModelsParamSim`
  does not have this argument). `modify_accis()`, and the functions that run the simulations and read their results, take
  these IDFs as before.
- **The estimated size of the results of `AddAccis`** counts the outputs that only some output IDFs have, such as those of the
  outdoor metric of some comfort standards or of the limiter of the drift (3 and 10 % more with the standard outputs of the
  sample model). So `results_size` can have several rows for an input IDF, one for its output IDFs with results of the same
  size, and the new column `from_idf` has the name of the first of them. In mixed mode, `output_type='detailed'` has more
  outputs: what the EMS reads of the outdoor air and of the HVAC system of each zone.
- **The default of `ventilation_control`**: without it, the windows of mixed mode (`hvac_mode` 2) open only as much as
  each zone needs (4, the automatic opening: section 4.2.8.2 of the detailed use), and natural ventilation (1) has 0.
  `AddAccis` asked for it before, so the scripts that give it do not change. `modify_accis()` gives it to the zones in
  its first call after `add_accis_to_idf()`, and when a call gives a zone another `hvac_mode` and it has the default of
  the one that it had (with a warning if it goes from 0 to 4): before, they kept 0, with which the windows open in
  full, also in cold weather. So the results of a script with `add_accis_to_idf()` and `modify_accis(idf, hvac_mode=2)`,
  without `ventilation_control`, change, without a message, since it is the first call: the zones need less heating and
  less cooling. In a year of the sample model with ASHRAE 55, its
  HVAC system uses 21 % less electricity in Seville, 26 % less in Chicago and 56 % less in Aberdeen (7,177 kWh instead
  of 9,071, 5,215 instead of 7,061, and 2,506 instead of 5,646). For the former ones, give `ventilation_control=0`. The
  names of the output IDFs have the value (`VC_4`). To change it in an output IDF, use `modify_accis()`, as for the
  comfort standard (section 9.4), and not the programs `SetInputData_<zone>`: 4 has EMS programs of its own, so from 4
  to 0 by hand nothing changes, without a message, and from 0 to 4 EnergyPlus stops (the limits of the automatic opening,
  section 4.2.8.2).
- **The arguments of the opening factor** (`opening_factor_max_temp_diff`, `opening_factor_min_temp_diff` and
  `min_opening_factor`) are for natural ventilation and for the ventilation controls 2 and 3 of mixed mode. `AddAccis`,
  `modify_accis()` and the parametric studies warn if they are given and no window uses them.
- **An HVAC mode or a ventilation control that does not exist** (`hvac_mode=[3]`, `ventilation_control=[7]`) is a
  `ValueError` of `AddAccis`: before, it wrote the output IDFs. EnergyPlus stopped with such a control, and simulated
  such a mode with the setpoints of 20 and 24 °C of the schedules, without a message. The new control, 4, opens the
  windows of mixed mode as much as each zone needs (section 4.2.8.2 of the detailed use).
- **The warnings of accim show the line of your script or of your notebook** that called it, instead of one of accim.
  Python shows a warning once for each line, so you may see more of them: in a script, one for each line that calls
  accim, and in a notebook, one each time that you run the cell (before, one in the whole session). A filter by module
  (`warnings.filterwarnings('ignore', module='accim')`) no longer finds them: give it the beginning of their text
  (`message`), or put the call inside `with warnings.catch_warnings():`, after `warnings.simplefilter('ignore')`.
- **The number of occupants of each zone** (the EMS output `People Occupant Count_<zone>`) is the mean of each hour,
  day, month or run period, as the outputs of EnergyPlus (*Zone People Occupant Count*). It was the sum of the
  timesteps: with 6 an hour, 24.1 instead of 4.0 people in the hours with most of them of a zone of the sample model,
  and 217 instead of 1.5 in a day. Its values at timestep frequency were right, and the hour counters do not change. The
  CSV files of the models of earlier versions keep the sum, and nothing in them says it, but their IDFs do: `Table`,
  which has this output with `standard_outputs=False`, divides it by the timesteps of each row if the IDF of the
  simulation is beside the CSV file, with a warning. Without the IDF, it leaves it as it is and names the file in
  another warning (section 4.7): put the IDF there, or divide it by the timesteps of each hour, day...
- **The other values of `Table` that change**: the energy of the tables made from CSV files that are not hourly, the
  tables of the models that simulate their sizing periods (`sizing_periods=True` keeps their rows), the outputs with
  intensive units, such as the air changes per hour, those without units, such as the opening factors of the windows and
  the number of occupants (with `standard_outputs=False`), and the values of the schedules, which are averaged over time
  and not added up, and the electricity of the whole building per floor area without `'building'` in `level`. The
  standard outputs have the schedules of the setpoints too (`<zone>_AHST_Sch` and `<zone>_ACST_Sch`), and the columns of
  the tables of days, months and run periods are in the order of those of the hourly tables: a script that takes them by
  their places has to take them by their names. The months of the tables made from monthly outputs are their numbers
  (`'01'`) instead of their names. With `wrangled_table(reshaping='pivot')`, the combinations that were not simulated,
  or that lack an output or a month, have no value (NaN) nor comparisons, as with `'unstack'`, instead of 0 and a saving
  of 100 %; and the totals of simulations with other months are not compared. Nor are, with any `reshaping`, the
  categories that do not have the same simulations as the baseline, or the same number of hours: with `vars_to_keep`, a
  category that was not simulated with one of two cities had a saving of 50 %. Their comparison columns have no value
  (NaN), and a warning says what is missing (section 4.7). The simulations that only the suffix of their names tells
  apart (`NS_X` and `NS_new`) were added up too: they are in rows of their own. The columns `Source` and `Model` no
  longer have the folder of the files given with it in `datasets`. And with `'unstack'`, a category whose name is within
  that of another (`CM_1` and `CM_1.1`) is compared with its own values: it had those of the other one. An output
  without any value in a day, a month or a run period has none in its rows: it was 0.
- **The energy of the blocks and of the building in `Table`** (section 4.7). The means (`(mean)`) of `Total Energy
  Demand` and `Total Energy Consumption` are those of the zones: they were those of the columns of the cooling and of the
  heating, half of the right ones in the models with both. Their sums do not change, but with the other outputs of the
  coils in the table: with `output_type='detailed'` and `standard_outputs=False`, the demand was double. `Cooling Energy
  Consumption` and `Heating Energy Consumption` were in J, under kWh, if the names of the VRF outdoor units are not those
  that accim gives them (3,600 times too high). In the models with SpaceLists, the other values of the building
  (temperatures, hours...) are those of the occupied zones, as those of the blocks; they had those of the zones without
  occupants too.
- **The names of two kinds of columns of `Table`**: the energy that is not divided by any floor area (that of the
  equipment of no zone, and that of the zones without occupants) says `(kWh)` and not `(kWh/m2)`, and a zone with two coils
  of a kind, such as that of a heat pump and its supplementary one, has one column with the energy of both, and not two
  with the same name. A script that takes the first ones by their names needs the new ones.
- **The zones whose names look like units, or are in the names of the outputs, in `Table`**: `[J]` and `[W]`, also as a
  part (`Office [W]`), were taken for the units of the columns, without a message. With zones called `[J]` and `[W]`, the
  electricity of the VRF outdoor unit of one was added to that of the other, so the consumption of the building was
  double, and the temperatures of `[W]` were divided by 1,000, under a name with kWh. And the zones with short names, with
  `block_zone_hierarchy`, were found in the names of the outputs (`NE` in `Zone`): `Table` stopped with a `KeyError` (`N`
  and `S`, `NE` and `SE`), did not give the means of the temperatures (`NE` and `NW`), or gave a consumption 3,600 times
  too high (`J` and `W`). With blocks and zones of one letter (`A:B` and `B:N`), the floor area of a zone could be given
  to another one, and the energy per m2 was wrong. Make the tables of such models again; their simulations do not change.
- **The tables of the CSV files with the outputs of each timestep, or of several frequencies**. With
  `source_frequency='timestep'`, each hour has the timesteps that end within it: before, it had its last one and the
  others of the next hour, and a table of five days had 125 rows. And with `standard_outputs=False`, the table only has
  the outputs of `source_frequency`: before, it had those of the other frequencies too, added up in the totals, so with
  hourly outputs and those of each timestep the demand of the zones and of the building was twice the real one.
- **Three more errors of `Table`, without a message**: in the simulations that do not report the floor areas of their
  zones (`output_type='simplified'`, and the setpoints based on the PMV), the kWh/m2 of each zone were its kWh, and
  those of the blocks and the building were infinite. The areas come now from the eio file beside the CSV file; without
  it, the totals have no value. With a block whose name is the end of that of another (`B1` and `AB1`), the totals of
  `AB1` had the name of `B1`, and were divided twice by a floor area. And with `split_epw_names=True`,
  `Seville_ssp245_2050` was the country `Seville` and the city `ssp245`. Make those tables again.
- **The arguments of `Table`**: a `level`, `level_agg_func`, `type_of_table`, `reshaping`, `comparison_mode` or
  `comparison_cols` that does not exist, and a text other than `'true'` or `'false'` where `True` or `False` goes, are a
  `ValueError` with the valid ones. Before, the table came without what was asked for.
- **The figures of `Table`**: a subplot no longer has the data of the categories whose names contain its name (that of
  `Seville` also had those of `Seville_2050`), and the missing values are not drawn as zeros, which also stayed in the
  table. Without `supxlabel`, the x axis has the name of its column, or of the baseline (`supxlabel=''` for no label).
  `time_plot()` took the month of each date for its day: 1 to 5 July were drawn from 7 to 11 January, and a period with
  days after the 12th stopped it. The best fit lines of degree 2 or more joined the points in the order of the rows, and
  now follow the x axis.
- **`morph_epws`** returns the paths of the future EPW files and does not move the original ones. With
  `delete_morphing_files=False`, it stops if the folder for the other files of the tool already exists.
- **`run_ep`** runs all the simulations even if some fail, and then raises a `RuntimeError` that names those that
  failed. With `backend='api'`, the call must be under `if __name__ == '__main__':`, or have `processes=0` (section
  4.9), which runs the simulations one after another with both backends: with `'ems'`, it took all the processors. It no
  longer creates the folder `multi_runs`, and `remove_files()` keeps the `.eio` files. An `energyplus_version` that is
  not that of the models is a `ValueError`: before, they were read as models of that version and simulated with their
  own. The names of the IDF and EPW files, and the path of the folder, can have accents or other characters that are not
  ASCII: before, on Windows, their simulations had no CSV files, and the other files had other names (section 4.6).
- **The last digits of the results**: the output IDFs, `run_ep()` and the parametric module keep all the digits of the
  numbers of the model. Eppy wrote those with more than 18 characters with 7 significant digits, so the results of a
  model can differ in their last digits (up to 9.5 J in 1e9 J in a study of the sample model).
- **`verify_accim_simulation`**: an empty table means that all the checks passed only if its `attrs['compared']` is
  `True`. The timesteps in which a zone is beyond its setpoint while its HVAC system is on (check 1) are no longer in
  the table, but in its `attrs['setpoints_not_met']`; and the identifiers `Check1_TooHot`, `Check1_TooCold` and
  `Check2_Cond<number>_<condition>` of `AccimSimulationVerifier` are gone: it has those of the function (section 4.6.1).
  Before, it only read the first 255 columns of the ESO file: without the outputs of a check, it skipped it, with a
  warning, and said that all the checks had passed.
- **`read_eso_using_readvarseso()`** reads all the outputs of the file, only takes the days of the run period, and does
  not touch the CSV file beside it. Before, it read 255 columns at most (251 of the 418 outputs of a model with four
  frequencies), could take a design day for one of the run period (120 hours in a run period of four days), and deleted
  that CSV file.
- **`AddAccis`** raises a `ValueError` if its arguments give no output IDF (before, it ended without an error), and with
  `setpoint_type='pmv'` and `script_type` `'ex_ac'` or `'ex_mm'`.
- **`load_idf(path, energyplus_version)`** raises a `ValueError` if the version is not that of the file.
- **The lists of `accim.lists`** give a `DeprecationWarning`, as the other names of accim 0.x: use `accim.constants`
  (section 9.1).
- **Category 0 of EN 16798-1 and ISO 7730, and negative values of `min_outdoor_temp_offset` and `max_wind_speed`**, are a
  `ValueError`: before, EnergyPlus stopped with the first, and no window opened, or only with an outdoor temperature above
  the heating setpoint, with the others. In a list of `AddAccis` with other categories, category 0 is left out without a
  message, as every category that a comfort standard does not have. In a parametric study, the simulations with these
  negative values fail. A `setpoint_accuracy` above 10000000, with which the EMS could not round the setpoints, and a
  `name_suffix` with characters that a file name cannot have (with `:`, the output IDF was hidden behind a file of 0
  bytes) are also a `ValueError`.
- **A lower limit of the custom model above the upper one of the same setpoint** (`custom_cooling_lower_limit` and
  `custom_cooling_upper_limit`, those of the heating setpoint, or those of a regime) is a `ValueError` of `AddAccis` and of
  `modify_accis`, unless the slope is 0. Before, the setpoint only had the values of the two limits, whatever the outdoor
  temperature was, without a message: with those of ASHRAE 55 the other way round, 31.7 °C for cooling and 24.7 °C for
  heating from May to mid July in Seville, instead of 26.0 to 29.2 °C and 19.0 to 22.2 °C. Simulate such models again. A
  limit that is not given is 0, so a call with only the lower one gets the error too, and one with neither, a warning. A call
  of `modify_accis` that gives only one of the two gets a warning if the other one, that of the zone, does not agree with it.
- **`modify_accis`** keeps every argument that is not given (before, only the comfort standard, the category, the comfort
  mode, the HVAC mode and the ventilation control; the others went back to their defaults in every call). A script that
  relied on a second call to reset them must now give them. The combination of comfort standard, category and comfort mode
  that a zone would have is checked: one without setpoints is a `ValueError` (section 4.2.1).
- **The heating was sized to little or nothing with the setpoints based on the PMV** (`apply_apmv_setpoints()` and
  those of the PMV and the ePMV) in the models without occupants on their winter design day, most of them: the zones
  have their setpoints on the design days whether they are occupied or not, and in full air-conditioning the windows of
  the model are closed then. The results change with the HVAC systems of the model whose size follows the heating load
  of the zones, such as hot water coils (section 4.8 of the detailed use). The VRF systems of `add_vrf_system()`, whose
  size follows the larger of their two airflows, most often that of the cooling, change with the entry of the windows
  of the model on the design days: in a year in Seville of the sample model, always occupied and with the setpoints of
  the aPMV, they use 31,405 kWh instead of 446,978. But the hours of a zone below its heating limit go from 537 to
  2,680: the windows of the model also open on the other days, above 24 °C, and the systems of now, which are not
  oversized, cannot heat the zones then. Close them in the model, or use `mixed_mode=True`.
- **`change_adaptive_coeff()`** changed the coefficients of another zone if the name of a zone was the beginning of that of
  another (`Block1_Zone1` and `Block1_Zone10`), without a message: simulate those models again.
- **The setpoint temperatures of the zones with several groups of occupants with the setpoints based on the PMV**: with
  EnergyPlus 22.2 or later, those of all of these zones but the first were wrong, or EnergyPlus stopped (section 4.8).
  Two zones whose thermal comfort thermostats, those of the model, shared a setpoint object both had the setpoints of
  the last one. And the models whose thermostats have an operative temperature control, with which EnergyPlus stopped,
  run now.
- **A second call of `set_pmv_input_parameters()`** on the same model gives it the new values. Before, it kept those of
  the first call, without a message: simulate again the cases of a script that calls it more than once on a model.
- **The VRF systems on a model with thermal comfort thermostats** (PMV; of the model, or of an earlier call of
  `add_vrf_system()`): they replace them, with a warning. Before, those kept the control of the zones from the setpoint
  temperatures of the ACCIS, or EnergyPlus stopped with two in a zone.
- **The thermostats of the models with their own HVAC systems** (`ex_ac` and `ex_mm`, section 4.1.4): a zone whose only
  thermostat was one of thermal comfort gets one of temperature, with the setpoints of accim. Before, it was left without
  any, and nothing asked its HVAC system for heating or cooling: simulate those models again. A zone with HVAC equipment
  and without a thermostat (an extractor fan, for instance) gets one that controls nothing, if the model has operative
  temperature controls: the results do not change, and EnergyPlus 25.1 does not stop at random.
- **`existing_hvac_availability_schedule`** (`ex_ac` and `ex_mm`, section 4.1.1) is also the availability schedule of
  the terminal units of the VRF systems of the model, of their heating coils, and of the heating and the cooling of the
  ideal loads air systems. Before, with `'On 24/7'`, these kept their own schedules, and were off at the hours in which
  those are 0: simulate again the models with such systems whose schedules are not always 1. In two weeks of July of an
  example of EnergyPlus whose terminal units were on from 8:00 to 18:00, 867 kWh instead of 577, and 39 hours of a zone
  above its cooling setpoint instead of 94.
- **A `DemandManager:Thermostats` object that names a thermostat that accim replaces** is a `ValueError` (a warning of
  `AddAccis`, if there are other IDFs): EnergyPlus stopped with it. The VRF systems replace those without the name
  `<zone> Thermostat`, and the setpoints based on the PMV, all of them; `ex_ac` and `ex_mm` keep them.
- **The zone and window names that the EMS cannot use** are a `ValueError` (a warning of `AddAccis`, if there are other
  IDFs): an occupied zone whose name begins with a digit, or two that differ only in characters that are not letters or
  digits. Rename them in the model.
- **`Table` and the zones with multipliers**: the block and building values count each zone as many times as its
  multiplier, and the energy of the HVAC system of such a zone is given for one zone (section 4.7), so their tables change.
- **`reduce_runtime()` in a model whose run period has years** sets its End Year to that of the end date. Before, it left
  it as it was: with the years 2002 and 2003, the first week of January was a simulation of 372 days, without a message.
- **The packages that `pip` installs with accim**: SALib 1.5.2 or later, which needs NumPy 2.0 or later (accim 1.1.0 took
  any SALib), and two more, `requests` and `pyyaml`. An environment that has to keep NumPy 1 can only have accim 1.1.0.

And in the scripts that use `accim.parametric_and_optimisation`:

- **The arguments that a study does not vary** are the defaults of `AddAccis` in the models to which the study adds the
  ACCIS: in mixed mode, the automatic opening of the windows (`ventilation_control` 4), a tolerance of the setpoints of
  0.1 K, a minimum outdoor temperature offset of 50 K and a maximum wind speed of 50 m/s. Before, they were those of
  `add_accis_to_idf()`: 0, with which the windows open in full, 0.25 K, 7 K and 6 m/s. So the results of the studies
  that do not vary them change: in a year in Seville, the HVAC system of the sample model of two zones in mixed mode
  uses 7,405 kWh (41 for heating and 5,824 for cooling), and 10,167 kWh (58 and 8,560) with the former ones. To have
  these, call
  `modify_accis(building, ventilation_control=0, setpoint_tolerance=0.25, min_outdoor_temp_offset=7, max_wind_speed=6)`
  for each building of `sim.buildings` before the simulations, or give each one as a parameter with one option (the
  custom model has no parameters for these four). With `AccimPredefModelsParamSim`, only the first one changes, since
  it already gave the other three the values of `AddAccis`: for the former results, `ventilation_control=0` alone.
  There, with ASHRAE 55, 7,177 kWh instead of 10,275 (9,071 with ventilation control 0 and the size of the VRF systems
  of this version). Those calls do not give back the size of the VRF systems of accim 1.1.0, and in a cool climate the
  effect is larger: with the coefficients of ASHRAE 55 as a custom model, 5,614 kWh in Aberdeen in accim 1.1.0, 4,902
  with the first call and 2,506 without it. A model that already has the ACCIS of this version keeps its arguments, as
  before; and now also with `AccimPredefModelsParamSim`, which gave it the comfort standard 99 and the modes of its
  baseline.
- **A study of `hvac_mode` on an output IDF of `AddAccis`** gives the zones that get another HVAC mode the arguments of its
  natural ventilation, as `modify_accis(building, hvac_mode=...)`: from full air-conditioning, a minimum outdoor temperature
  offset of 50 K and a maximum wind speed of 50 m/s, and, in mixed mode, also the automatic opening of the windows
  (`ventilation_control` 4), which the zones in natural ventilation get too. Before, they kept the 7 K, the 6 m/s and the
  ventilation control 0 of the output IDFs in full air-conditioning, so the results of these simulations change: in a year
  of the sample model in Seville with ASHRAE 55, those in mixed mode use 6,463 kWh instead of 8,389. For the former ones,
  give `min_outdoor_temp_offset=[7]`, `max_wind_speed=[6]` and `ventilation_control=[0]` as parameters of the study too
  (only the last one with an output IDF in natural ventilation).
- **The custom model of a model that already has it** (comfort standard 99, from `AddAccis` or `modify_accis()`) keeps
  its coefficients in a study with `parameters_type='accim custom model'`, in each zone that has it: those that the study
  does not vary were replaced with those of ASHRAE 55 with 80 % acceptability, with a message.
- **Three errors of the earlier studies, without a message**: the options of a parameter were rounded to 2 decimals
  (`custom_slope` 0.534 was simulated as 0.53); with several models, one whose name is the beginning of that of
  another before it in `buildings` (`office`, after `office_v2`) was simulated with the model of the other; and with
  models that have `HVACTemplate` objects and several processes (`run_parametric_simulation()` has 2 by default), a row
  could have the results of another one. Simulate those cases again. The models that `AddAccis` prepares do not have
  these objects.
- **An additional parameter (`additional_params`) with the name of one of accim** (`air_velocity`, `category`...) is a
  `ValueError`: the parametric simulations wrote the value of accim, and never that of the script. Give it another name.
- **`sampling_full_factorial(level)`** takes the levels of each range from its minimum to its maximum, both included, and
  `level` must be 2 or more. Before, the maximum was never simulated: 3 levels of a range from 0 to 1 were 0, 1/3 and 2/3,
  and now they are 0, 0.5 and 1. The plans change, and so do the results of the studies made with it.
- **The failed simulations** do not stop `run_parametric_simulation()` or `run_optimisation()`: their rows have empty outputs
  and the error in the column `simulation_error`, which the results only have if some simulation failed. Leave them out
  before the analysis (`results[results['simulation_error'].isna()]`), or use `stop_at_first_failure=True` to stop at the
  first one, as before. A `RuntimeError` is raised if all of them fail.
- **The simulations whose values do not agree with each other** fail before EnergyPlus runs, with a message that says which
  ones: a category that the comfort standard does not have, natural ventilation with a ventilation control of mixed mode, or
  a lower limit of the custom model above the upper one, among others (the page {doc}`parametric_and_optimisation` has the
  list, step 4). Before, EnergyPlus stopped with
  most of them, and those of the limits gave the results of a setpoint that did not follow the outdoor temperature. So a
  study whose ranges of `custom_lower_limit` and `custom_upper_limit` overlap has rows without results now, and
  `set_parameters` warns of it: change the ranges before a sensitivity analysis, which needs the results of all the rows.
- **`set_problem(minimize_outputs=[..., None])`**: in an optimisation, the outputs with `None` are reported and are not
  objectives (before, they were maximised).
- **The plans of the predefined models** (`sampling_full_set`, `drop_invalid_param_combinations`) drop the combinations of
  `hvac_mode` 1 (natural ventilation) with `ventilation_control` 2 or 3, which are of mixed mode: EnergyPlus stopped with
  them. And they keep one of the combinations that only differ in parameters that change nothing with the values of the
  others, which are the same model: with `hvac_mode` 0 (full air-conditioning), all those of the windows. Before, the
  combinations of `hvac_mode` 0 with a `ventilation_control`, a `ventilation_setpoint_offset`, a
  `min_outdoor_temp_offset` or a `max_wind_speed` other than 0 were dropped, so a plan without a 0 among their options
  had no row of `hvac_mode` 0. The page {doc}`parametric_and_optimisation` has the list (step 5).
- **The hourly results are added up or averaged by the units of the outputs** in `get_output_df()` and the other tables
  aggregated by day, month or run period. Before, words of their names decided, those of the zones included: a COP, a
  part load ratio or the runtime fraction of a coil were added up for words such as "Cooling" or "Load", and so was the
  relative humidity of a zone named "Loading dock". The outputs of EnergyPlus without a unit, such as the number of
  occupants of a zone or the speed level of a fan, are averaged too (they were added up, with a warning). Give `agg_funcs`
  for another aggregation.
- **The hourly tables without `start_date`** (`get_hourly_df()` and those made from it) have the dates of their simulations:
  before, those of a run period from 1 July began on 1 January.
- **The hourly tables of a run period that goes over the end of the year**, and the daily and monthly ones made from them, have
  the dates of their simulations. Before, October to December came after the days of January and February, with the dates that
  follow them: a run period of 30 October to 12 February went from 1 January to 16 April, without a message. What was made with
  those tables has to be made again; the totals of the run period were right. The same goes for the models with several run
  periods, for the run periods of more than a year or with a 29 February in their second year, for the studies with simulations
  of leap and ordinary years, and for the tables made from the hourly values in the cells of the results (`return_time_series`)
  of the models that simulate their design days. The other tables of one run period within a calendar year are the same as before.
- **The results of the simulations with only one output of the shortest frequency** (a single output, or a daily one before
  several monthly ones). EnergyPlus 9.6 or later writes the values of that output one column late in the rows where it is
  alone, and accim read them there: the table of a single hourly output began on 1 January, and a monthly output after a
  daily one had its values. Every reader of accim puts them back in their column, so what was made with those files has to be
  made again. The same goes for an hourly output and one of each step of the systems (`Each Call`), if they are the first two.
  If these are both of each step, one of the zones and one of the systems, the file does not say of which one a value alone
  is, and it stays in the column where it is: the ESO file says it.
- **The outputs with a schedule of their own that leaves values out** (the field Schedule Name of `Output:Variable`).
  EnergyPlus writes the others in the CSV file one after another from the first row, with dates that are not theirs, and
  accim read them so, without a message. Every reader of accim takes them now from the ESO file of the simulation, if it and
  the eio file are beside the CSV file with its name, so what was made with those outputs has to be made again. They stay as
  they are, with a warning, without those files, if they are of each step of the systems (`Each Call`), and if the dates are
  those of `OutputControl:Timestamp`: keep both files, or take the schedule away from the output.
  If every output has one, an ESO file has no values in the days in which they are all off. `read_eso_using_readvarseso()`,
  and so the hourly tables with `file_source='eso'`, then gave only the rows after the last of those days (30 of the 80 hours
  of a run period of ten days with a weekend), and `Table`, from a CSV file of ReadVarsESO, had the design days in the run
  period. Both give now all the rows of the run period, and no others.
- **The hourly indicators and series read from the files** (`compute_hourly_indicators()`, `get_hourly_series_by_epw()`) of the
  models that simulate their design days, or that have the outputs of each timestep, have the hours of the run periods only.
  Before, each row of the file was an hour, so the design days were added to the hours of the year. They have to be calculated
  again. The arrays given in `occupied` or `running_mean` have the hours of the run periods, in the order of the simulation.
- **The simulations without hourly outputs, or with those of each timestep**: `get_hourly_df()` refuses the first ones
  with a `ValueError`, and `get_output_df()` makes its tables from their outputs of days, months or run periods. Before,
  each of their rows was taken for an hour, so the table of four days was that of the first four hours of 1 January. So
  was each timestep: two days with 6 an hour were twelve days with a sixth of the energy. Their values are added up or
  averaged in each hour now, with a warning.
- **The averages of the monthly outputs in the table of the run period** (`get_output_df(frequency='runperiod')`) give each
  month the weight of the days that it has. Before, all the months of a file with hourly outputs counted the same, also one
  with two days: the mean operative temperature of a zone from 28 June to 10 August was 27.53 °C from its monthly output, and
  now it is 27.76 °C, as from its hourly output (24.93 and 24.94 °C in a year). The energy, the minima and the maxima are the
  same as before.
- **The same variable of several zones, read without a `name`** (`set_output_readers()`), has the name of each zone after its
  own in the results, `Zone Operative Temperature_BLOCK1:ZONE1`, instead of `Zone Operative Temperature`, `Zone Operative
  Temperature_1`... Give the former names in the column `name` to go on with a script, with results or with a checkpoint that
  have them: a run that resumes from a checkpoint with other names simulates its cases again. In an optimisation, the
  results had only the last zone of those that were not objectives.
- **The columns with a number of the studies of several IDFs** (`Heating:Electricity_1`, `Heating:Electricity_2`...) do not
  exist. The tables of `select_outputs()` have a row for each IDF that has the output, and `set_output_readers()` made a
  column of each row. They all had the same values, those of the simulations of all the IDFs: the number was not that of an
  IDF, whose rows are those with its name in the column `idf`. Now each output is read once, as `Heating:Electricity`, and
  a message names those that had several rows. In the cells of a script that use a column with a number, write the name
  without it. `minimize_outputs` of `set_problem()` needs one value for each output (a `ValueError` lists them), and a run
  that resumes from a checkpoint with the former names simulates its cases again.
- **The outputs that only some of the IDFs of a study have**, such as the gas of one of the models or a zone with another
  name, are empty (NaN) in the simulations of the others. Those simulations failed before, with a `KeyError`; they still do
  if the output is an objective or a constraint of an optimisation.
- **An output of `add_outputs` with the name of another column** of the results (a parameter, another output, a constraint of
  an optimisation, or `epw` and the others that accim adds) is a `ValueError` of `set_problem()`, unless it is the same
  reading. Before, its values took the place of those of that column, or the optimisation stopped at its end.
- **`set_output_readers()` or `set_parameters()` called again without `set_problem()`** is a `ValueError` in the runs, if
  the outputs or the parameters are others, and in the samplings, if the parameters are others. Before, a parametric run
  gave the values of the new outputs under the names of the old ones, and the plans were drawn in the old ranges.
- **`run_optimisation()`**: after `random.seed()`, the candidates are the same, in the same order, whatever
  `keep_sim_files` and `processes` are: those of accim 1.1.0 with `keep_sim_files='none'`. With one process and the
  folders of the simulations kept (the defaults), it gave others from the second generation on, because besos took the
  names of the folders from the same random numbers. Three algorithms search otherwise, because platypus or besos gave
  them what they cannot work with. `'GDE3'` has its differential evolution instead of the crossover of besos, if all the
  parameters are numeric ranges (in a problem of the literature, 500 evaluations give a better front than NSGA-II, and
  gave a worse one). `'MOEAD'` divides each objective by its range: with an energy in J and a number of hours, only the
  energy counted. `'CMAES'` moves each parameter in fractions of its range: its first steps were 0.5 in the units of the
  parameters, so it never ended with a range narrower than 0.02, and only looked at a part of the wide ones; its option
  `sigma` is now a fraction of the ranges. `algorithm_options` still replaces any of them
  (`{'variator': platypus.GAOperator(platypus.SBX(), platypus.PM())}` for the former `'GDE3'`). And what an algorithm
  cannot solve is a `ValueError` before the first simulation: `'MOEAD'` with maximised objectives, `'IBEA'` with
  constraints, and `'CMAES'` with one objective if it is maximised, whose minimum it looked for, or if there are
  constraints, which it did not look at.
- **`merge()` and `merge_all()`** calculate `pareto-optimal` again among the evaluations of all the sessions: before, each
  one kept that of its session, so solutions that those of another session dominate were optimal. Results in J with
  others in kWh/m2 (after `normalize_outputs()`) are a `ValueError`: convert all of them, or none.
- **`sampling_sobol()`** draws other plans than those of accim 1.1.0 for the same `num_samples`, and another one in each
  call unless it gets a `seed`. `run_sensitivity_analysis()` takes the method and the number of levels from the plan of
  the results, and a `ValueError` says if those given are others.
- **`resume_from_checkpoint`** simulates the plan of the call, with the rows of the checkpoint that are in it: before,
  the plan of the checkpoint replaced it, which it does now only if both were drawn with the same random sampling, or
  with `resume_plan_source='checkpoint'`. If they have no row in common, it is a `ValueError`. The simulations of the
  checkpoints of earlier versions, those of a parametric run and the finished cases of an optimisation, are made again,
  with a warning: they do not say which model and weather file they had, but their names, nor what their outputs read.
  So a study that earlier versions resumed has results of before, without a message, if the function of an output had
  changed or, in an optimisation, the ranges, the objectives, the constraints, the model or the weather file, with the
  same names. And a path that is not that of a checkpoint, such as a table of results, is a `ValueError` before the first
  simulation.
- **`run_clustering()`** returns the table with the column `Cluster_ID` and does not change the stored results: use the table
  that it returns. The rows without a value in what makes the clusters, which were an error of scikit-learn, are left out,
  with a warning. `get_best_compromise_solution()` does it with the solutions without a value in some objective: if a front
  had one of them, its best solution was the first one of the table, whatever it was.
- **More errors of the parametric module, without a message**: `run_robustness_analysis()` with several IDFs simulated
  every solution with the first model. The tables of days, months and run periods, and `get_output_df()`, ignored the
  filters of the call if an hourly table had been made before; they were made from that table also after another run, or
  after other results were loaded in the session; and the cases that a plan repeats were added up in one row. A second
  file of `load_outputs_optimisation()` took the objectives of the first one, and whether they are minimised. The
  figures, `normalize_outputs()` and the summary took for energy the parameters with words such as "heating" or
  "cooling" in their names (`adaptive_coefficient_cooling (kWh/m2)`), and `normalize_outputs()` also the setpoint
  temperatures, the rates and the numbers of hours: 20 °C were 1.1e-07 kWh/m2. And the weather files of a folder with
  `.epw` in its name had the same name in the results. Make again what was made with them.
- **Results loaded from a CSV file**, which does not say which of its columns are parameters: load the pickle or the JSON
  file, or give `parameters_names` and `outputs_names`. Without them, the tables of days, months and run periods of an
  optimisation added up its parameters and its annual objectives as hourly values (make them again), and `parameters_names`
  alone did nothing. Now those tables keep both as they are; the hourly tables of a parametric study have the parameters
  of accim, with a warning that says the columns that they leave out; and the figures and the analyses that need the names
  are a `ValueError` that asks for them.
- **`estimate_optimisation_sims()`** counts the simulations of all the models of the study (before, those of one), and
  does not change its weather files: before, the study kept those of `epws`.
- **The energy per m2 of several buildings whose results were joined with `merge()`**, or loaded in a session with the
  model of one of them: `set_building_floor_area()` found the floor area of that one only, and `normalize_outputs()` and
  the figures divided the energy of all of them by it, without a message. Now it finds the models of all the results.
  Calculate them again.
- **The figures and the hourly indicators of the parametric module**: draw again those made with earlier versions of the
  following. `compute_hourly_indicators()` gave the energy of the outputs in W 1000 times too high.
  `plot_comfort_screening()` multiplied by 100 the hours and the degree hours, as if they were shares (`y_as_percent`
  chooses now). `plot_categorical_boxplots()` divided every output by 3.6e6, as if it were an energy in J, and put the
  electricity and the gas of the heating in the same box. `attach_hourly_series_by_epw()` gave the hours of a part of the
  year the values of January, and `plot_hourly_heatmaps()` and `plot_hourly_period()` divided the energy of every building
  by the floor area of the first one. With several subplots, the colour of a group could be different in each of them, and
  other than that of the legend (`plot_hourly_scatter()`, `plot_hourly_lines()` and `plot_parametric_density_2d()`), and
  the columns of `plot_hourly_period()` had y axes of different scales without their numbers, with the label
  "Temperature (°C)" for every variable. With the same output of several zones in a list, that figure had only the line
  of the last one.
- **The figures of the results**: the subplots of `plot_parametric_heatmap()` and of `plot_parametric_contour()` share
  one colour scale (`share_color_scale=False` draws those of before, where a colour was another value in each subplot);
  `plot_parametric_radar()` leaves out the metrics without values, which it drew as zeros, and those with the same value
  in all the groups, which it drew at one half, and is a `ValueError` with fewer than three of the others; and the
  colours of `color_by` in `plot_pareto_front()` go from purple to yellow (viridis), not from red to green, and from the
  lowest to the highest value of the front, not of all the solutions. Its default file names have `_` instead of the `:`
  and the `/` of the columns, with which Windows left an empty file or gave an error. The subplots of hexagons of
  `plot_parametric_density_2d()` have the same hexagons and one colour scale too (`share_color_scale=False` draws those
  of before). `plot_parametric_contour()` draws the mean of the rows with the same x and y (it drew the first one), and
  `plot_parametric_lines(errorbar=None)` has no band (it drew that of 95 %).
- **The groups of the figures of the results** (`hue`) have other colours, which can be told apart with the common colour
  vision deficiencies, and a marker, a dash or a hatch each. Those that you choose come first: `style`, the colours of
  matplotlib (`axes.prop_cycle`) and the arguments for seaborn of the hourly figures. Until now, the second and the third
  colour were alike for a reader with protanopia. The figures of a single group or with a scale of numbers are the same.
- **The legend of the groups** is at the right of the subplots in `plot_parametric_distributions()` too (`legend_out=False`
  draws it inside the first one, as before), in `plot_parametric_density_2d(kind='kde')` and in `plot_parametric_radar()`:
  with names as long as those of the models, it hid the boxes, the densities and the names of the metrics. The densities
  draw as points the simulations of the groups that are too few for a density, which were not in the figure.
- **The figures of results that `normalize_outputs()` converted in another session** have to be drawn again: they divided
  the kWh/m2 by 3.6e6 once more, so 1 kWh/m2 was 2.8e-07. The unit is taken now from the names of the columns, such as
  `Heating:Electricity_kWh/m2`.
- **`normalize_outputs()`** also converts the energy columns without a unit whose names are in small letters, such as `HVAC
  energy`, which stayed in J, and not those that name another unit, such as `Heating_kWh`, which it divided by 3.6e6.
- **The outputs of the zones with brackets in their names**, such as `OFFICE [A]`: the letter was taken for the unit, so their
  energy stayed in J without a message, the temperatures of `OFFICE [J]` were divided by 3.6e6, and the hourly figures and
  indicators had that unit. Make again what was made with them.
- **The meters of water (m3) and of emissions (kg)**, such as `Water:Facility` and `CO2:Facility`, are not taken for
  energy: `normalize_outputs()` divided them by 3.6e6 and by the floor area and added `_kWh/m2` to their names, and the
  figures drew them in kWh. Calculate again what was made with those columns. Those of the other fuels, such as
  `ExteriorEquipment:Diesel`, are converted too.
- **`compare_with()` and `compare_simulation_instances()`** give `None` in `equal`, not `True`, when nothing differs but no
  output could be compared (two studies with other outputs, for example). `None` is not true in an `if`.
- **`set_building_floor_area()`** counts the multipliers of the zones and of the zone groups, so the kWh/m2 of the models
  with multipliers go down.
