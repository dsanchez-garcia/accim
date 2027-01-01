# 5. Troubleshooting

## 5.1 Errors you might get

Below you can see a few errors you might get when using accim:

---

`ModuleNotFoundError: No module named 'geopy'`

`rename_epw_files` (module `accim.data.preprocessing`) uses the package `geopy`, which is installed with accim since version 0.8.0. If you use an earlier version, or `geopy` was removed, open cmd and enter:

`pip install geopy`

If the missing module is another one, reinstall accim, so that its dependencies are installed: `pip install --upgrade accim`.

---

`ModuleNotFoundError: No module named 'pulp.apis.cplex_api'`

`accim.parametric_and_optimisation` uses `besos`, which needs `pyehub`, and `pyehub` imports modules of PuLP that PuLP 4 renamed. accim requires `pulp<4` since version 0.8.1. If you use accim 0.8.0, or PuLP 4 was installed later, open cmd and enter:

`pip install "pulp<4"`

---

`UnicodeEncodeError: 'latin-1' codec can't encode character '\u0144' in position  123174: ordinal not in range(256)`

This error means that there are some unconventional characters within the model. Since accim 1.2.0, the models keep the characters of their files, and only those with letters that eppy cannot read (such as ‘Å’, or a name that ends in ‘à’, in a file in UTF-8) stop, with a `ValueError` that lists their lines (`... has 1 line(s) that eppy, with which accim reads the models, does not read as they are: ...`). To amend this problem, try the following:

-   Open the IDF with a text editor and Check there are no accents or other unconventional characters such as ‘ñ’. For example, you can try replacing all instances of ‘á’ with ‘a’.
-   If it doesn’t work and you are using Designbuilder to model the building, then you can try opening a new file, then importing the building geometry to the new file, exporting only libraries used from the old model (it is recommended to carefully check that all inherent data, from schedules to profiles, constructions and materials within these libraries are in English), and finally importing these to the new model and assigning them to the relevant objects as needed.

---

```
this node -WINDOWPROPERTY:SHADINGCONTROL-is not present in base dictionary
this node -WINDOWPROPERTY:SHADINGCONTROL-is not present in base dictionary
1 <class 'int'> None <class 'NoneType'>
Traceback (most recent call last):
  File "<stdin>", line 1, in <module>
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\accim\sim\accis.py", line 138, in addAccis
    z = accim_Main.accimJob(filename_temp=file, ScriptType=ScriptType, EnergyPl
us_version=EnergyPlus_version, verboseMode=verboseMode)
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\accim\sim\accim_Main.py", line 66, in __init__
    self.idf0 = IDF(fname1)
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\eppy\modeleditor.py", line 548, in __init__
    self.read()
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\eppy\modeleditor.py", line 672, in read
    readout = idfreader1(
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\eppy\idfreader.py", line 307, in idfreader1
    bunchdt = makebunches_alter(data, commdct, theidf, block)
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\eppy\idfreader.py", line 109, in makebunches_alter
    bobj = makeabunch(commdct, obj, obj_i, block=block)
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\eppy\idfreader.py", line 68, in makeabunch
    extlst = extension_of_extensible(commdct[obj_i], block[obj_i], n)
  File "C:\Users\<user>\AppData\Local\Programs\Python\Python39\lib\site-packages
\eppy\idfreader.py", line 332, in extension_of_extensible
    n = n // ext
TypeError: unsupported operand type(s) for //: 'int' and 'NoneType'
```

If you get an error similar to the one above (that of accim 0.x), you are probably trying to run `AddAccis()` with an IDF whose EnergyPlus version is 8.9 or older. Since accim 1.0.0, the error says so: `EnergyPlus 8.9 is not supported. accim only works with the versions between EnergyPlus 9.1 (enter 9.1) and EnergyPlus 26.2 (enter 26.2).` (With several IDFs, it is a warning of `AddAccis`, which leaves that one out.) To solve this problem, you need to update the IDF’s EnergyPlus version to 9.1 or later; it is recommended to update it to the latest version supported by accim (26.2). To do so, you need to run EP-Launch, go to the Utilities tab, look for and select IDFversionUpdater; run IDFVersionUpdater; then choose the file to update, select the new version and finally update file.

![Troubleshooting_IDFversion_01](images/accim_troubleshooting_02_idf_version.png)

*Troubleshooting_IDFversion_01*

![Troubleshooting_IDFversion_02](images/accim_troubleshooting_03_idf_version.png)

*Troubleshooting_IDFversion_02*

You can also update the IDF from Python with `accim.utils.update_idf_version()`, which runs the transition programs of EnergyPlus one version after another. The target version of EnergyPlus must be installed in its default folder, or in that of the environment variable `ACCIM_ENERGYPLUS_DIR` ({doc}`1_requirements`). Give `output_idf_name`; otherwise, the input file is overwritten:

```python
from accim.utils import update_idf_version
update_idf_version(
    input_idf_path='old_model.idf',
    ep_version_target='26.2',
    output_idf_name='model_v{version}.idf',
)
```

---

`ValueError: '8.9' is not a valid energyplus_version.`

`AddAccis()` accepts `energyplus_version` values from ‘9.1’ to ‘26.2’, or ‘auto’, which reads the version of each IDF. For an IDF of another version, update it as explained above.

---

`UserWarning: EnergyPlus 9.4 does not calculate the running mean outdoor temperature of CEN 15251 (RMOT) as the standard says (...)`

The running mean of CEN 15251 and of EN 16798-1 gives a weight of 0.2 to the mean temperature of the previous day and one of 0.8 to the running mean of that day. EnergyPlus 9.5 and before have the two weights the other way round, so their running mean is nearly the mean temperature of the previous day; EnergyPlus 9.6 corrected it. The setpoints of these comfort standards follow it: INT EN16798 (1), JPN Rijal and JPN Aqilah2025 (3 and 23, if the weather file is not given in `epw`), and the custom model with `custom_outdoor_metric='rmot'`. The means of the other comfort standards are right in all the versions. accim gives this warning since 1.2.0, but it was so in all its versions.

In a year of the sample model with EnergyPlus 9.4 and EN 16798-1 (category II), the comfort temperature is 0.4 K from that of the standard on average, in Seville and in London, and 1.7 K at most. The energy changes much less, since the warmer and the cooler days make up for each other: the electricity of the HVAC system is 8,688 kWh instead of 8,706 in full air-conditioning and 5,762 instead of 5,734 in mixed mode in Seville, and 5,700 instead of 5,705 and 2,913 instead of 2,962 in London.

To have the setpoints of the standard, do one of these:

-   Update the model to EnergyPlus 9.6 or later with `accim.utils.update_idf_version()`, as explained above, and make its output IDFs again (recommended).
-   Keep the version of the model, and have the EMS calculate the running mean. For JPN Rijal and JPN Aqilah2025, give the weather file of the simulation in `epw`. For EN 16798-1, use the custom model with its coefficients, with `custom_outdoor_metric='rmot_alpha'` and with `epw`. These are those of category II (the offsets are 2 and -3 in category I, and 4 and -5 in category III):

    ```python
    from accim.sim.accis import AddAccis
    AddAccis(
        script_type='vrf_mm',
        comfort_standard=[99], category=[80], comfort_mode=[3],
        custom_slope=0.33, custom_intercept=18.8,
        custom_cooling_offset=3, custom_heating_offset=-4,
        custom_cooling_lower_limit=10, custom_cooling_upper_limit=30,
        custom_heating_lower_limit=10, custom_heating_upper_limit=30,
        custom_outdoor_metric='rmot_alpha', epw='Seville.epw',
        # and the other arguments
    )
    ```

The column of EnergyPlus with the running mean of CEN 15251 in the results, which the figures have in their x axis, is the wrong one with those versions in any case: with the custom model, use `Tout_metric (°C)`.

---

`ValueError: eppy is already using the IDD C:/EnergyPlusV25-1-0/Energy+.idd in this Python session, and it cannot read model.idf, a model of EnergyPlus 26.2 (...)`

(With several IDFs, a warning of `AddAccis`, which leaves that one out.) accim reads the models with eppy, which reads all the models of a Python session with the IDD of the first one. Run the models of each EnergyPlus version in their own Python session (in a Jupyter notebook, restart the kernel), or update all of them to the same version, as explained above.

---

`EnergyPlus Terminated--Error(s) Detected`, without an `.err` file

EnergyPlus stops in this way when the path of one of its output files reaches 260 characters, the limit of Windows. Since accim 1.2.0, `run_ep()` simulates these models in another folder and gives their files their names (section 4.6). The parametric module does not: it warns when the argument `out_dir` is too long, so keep it short. Out of accim, and with its earlier versions, run the simulations in a folder with a short path (for instance, `C:\sims`), since the names of the files that accim generates are long.

---

EnergyPlus closes without an error (exit code -1073741819, an access violation, and an empty `.err` file) with an output IDF of `ex_ac` or `ex_mm` whose input model simulates

EnergyPlus crashed in this way with operative temperature thermostats, which accim adds with `existing_hvac_operative_temperature_control=True`, in three cases found with the example files of EnergyPlus: with EnergyPlus 25.1, at random (3 of 5 runs of the same file), when the radiative fraction of the thermostat comes from a schedule (`HeatPumpVSAS`), which EnergyPlus 25.2 does not do; and with EnergyPlus 25.1 and 25.2, always, with a Kiva foundation and the adaptive convection algorithm (`ZoneCoupledKivaConvection` and `ZoneCoupledKivaConvectionAdaptiveSmallOffice`). Update the model to a later version of EnergyPlus, or use `existing_hvac_operative_temperature_control=False`, with which the thermostats control the air temperature. Many simulations at the same time can also crash EnergyPlus in this way, when the computer runs out of memory: run fewer at a time (the argument `processes` of `run_ep`).

---

`DualSetPointWithDeadBand: Effective heating set-point higher than effective cooling set-point - increase deadband if using unmixed air model`

EnergyPlus stops with this error in the `.err` file when the heating setpoint of a zone is above its cooling setpoint. With the setpoints of accim, it most often comes from a minimum or a maximum of the setpoints: a `heating_setpoint_minimum` above the cooling setpoint of the comfort standard in cold weather, or a `cooling_setpoint_maximum` below its heating setpoint in hot weather. With a custom model (`comfort_standard=[99]`), it also comes from a `custom_heating_offset` above 0 or a `custom_cooling_offset` below 0: the offset of the heating setpoint is negative. It can happen while EnergyPlus sizes the HVAC systems, although the run period has no such weather: since accim 1.2.0, the setpoints are then those of the mean outdoor temperature of each design day in the models with the VRF systems of accim of a temperature difference, and those of 0 °C in the others ({ref}`section 4.2 <sizing-mean>`). It can also happen in the design days that the model simulates (`Run Simulation for Sizing Periods` of its `SimulationControl`) and in the warm-up days of the run period, in which the mean outdoor temperature that the EMS reads is 0 °C, in summer too. `AddAccis` and `modify_accis` warn of all of them, and also of the rest of the run period if they get the weather file (`epw`), but not in the zones with the limiter of the drift, whose setpoints depend on the indoor temperature ({ref}`drift-limiter`): with `drift_mode='window'`, a minimum above its window or a maximum below it crosses them too. Change the limit, or the comfort standard (section {ref}`setpoint-limits`).

---

`ValueError: The model has EMS objects of its own with the names of those of accim: the sensor OutT (used in My_Program). (...)`

(A warning of `AddAccis`, which leaves that input IDF out.) The model has EMS sensors, actuators, variables, programs or outputs with names that the EMS code of accim has too: EnergyPlus does not take two with the same name, and sharing them would change the results of the model or those of accim. Give those of the model other names (`My_OutT`, for instance) in its EMS objects and in the lines of its EMS programs, and call accim again. Section 4.1.6 says which names cannot be shared.

---

`UserWarning: The model has EMS actuators of its own on what accim controls: (...)`

The EMS programs of the model and those of accim give values to the same windows, ventilation objects or setpoints, and EnergyPlus only takes those of one of them: the warning says which. Remove the actuators that it names from the model, or the lines of the EMS programs that set them, for accim to control the zones alone; section 4.1.6 explains it.

---

`UserWarning: The automatic opening of the windows (ventilation_control 4) does not settle with the openings 'Window 1' (AirflowNetwork:MultiZone:Component:DetailedOpening): they open too much and too little by turns, or open and close (...)`

The automatic opening counts on windows whose area is in proportion to their opening factor, and that of these openings is far from it. It happens, for instance, in a model of DesignBuilder whose windows open 5 % of their height, if only the height factor of the window open in full is changed to 1 (the field `Height Factor for Opening Factor 2`), and that of the closed one (`Height Factor for Opening Factor 1`) stays at 0.05. The simulation ends, but the zones go above and below their ventilation setpoint. Give the objects that the warning names the same height factor and the same discharge coefficient at the opening factors 0 and 1, and a width factor of 0 at the first one; or use another ventilation control. In the fields of these objects, the opening factor 0 is that of `Opening Factor 1`, and the opening factor 1 that of the last one, which is `Opening Factor 2` in the models of DesignBuilder. The limits of the automatic opening, in section 4.2.8.2, tell how far from the proportion they can be.

---

`UserWarning: The schedule 'On 24/7' of the model (Schedule:Constant) takes the values 0 on the days of the run periods, and accim needs one with that name that is always 1. (...)`

The model has a schedule with the name of one of accim and other values, and EnergyPlus does not take two with the same name: the HVAC systems or thermostats that accim adds follow that of the model. Give that of the model another name, also in its objects that use it, and call accim again. Section 4.1.7 explains it.

---

`ValueError: The model has no People objects or People:Instance objects (EnergyPlus 26.2 and later). (...)`

(With several IDFs, a warning of `AddAccis`, which leaves that one out.) accim gives the setpoints to the occupied zones, those of the `People` objects of the model, so it needs at least one. Add a `People` object for each zone that must have the setpoints. If the file is there for something else, take it out of the folder, or give the others in the argument `idfs`.

---

`UserWarning: 1 of 2 simulations ended without errors but wrote no CSV file of their outputs: model[Seville. (...)`

The program ReadVarsESO of EnergyPlus makes the CSV files, and says nothing when it cannot. The causes are:

-   The model has no outputs: add `Output:Variable` or `Output:Meter` objects.
-   The CSV file of a simulation of before is open in another program, such as Excel: close it, and run the simulation again. The file that is there has the results of before.

Until accim 1.1.0, an exclamation mark, an accent or another character that is not ASCII in the name of the IDF or of the EPW, or in the path of the working folder, was a cause too, on Windows. Now they can have any character (section 4.6).

---

`ValueError: All the rows of the CSV file (...) at the frequency 'hourly' are of sizing periods: the model does not simulate its run periods (SimulationControl) (...)`

The CSV files only have the design days of the model, a day of winter and another one of summer. Its `SimulationControl` object has `No` in the field *Run Simulation for Weather File Run Periods*, as 297 of the 744 IDFs of the folder `ExampleFiles` of EnergyPlus 25.1. Change it in the input IDF:

```python
from accim.sim import accis

idf = accis.load_idf('MyOffice.idf')
idf.idfobjects['SimulationControl'][0].Run_Simulation_for_Weather_File_Run_Periods = 'Yes'
idf.save()
```

---

`RuntimeError: 1 of 2 simulations failed: (...) These output files could not be put in (...) (a file of before may be open in another program): (...)`

(Only with accents or other characters that are not ASCII, or an exclamation mark, in the names of the files or in the path of the folder, or with very long paths, and with `backend='api'`.) EnergyPlus wrote the files of this simulation in a folder of their own, and one of them could not take its place in the working folder, usually because another program, such as Excel, has the one of a simulation of before open. The error gives the folder where the new file is, with its name: close the program and move the file from there, or run the simulation again. Delete that folder afterwards.

---

`RuntimeWarning: The output files of these simulations have the same names, so only those of the last one that ends will stay: (...)`

The files of a simulation of `run_ep()` are named `IDF name[EPW name`, so those of `a.idf` with `b[c.epw` and of `a[b.idf` with `c.epw` are the same: rename one of the files. Those of `run_simulations()` have the name of the IDF: to simulate it with several EPWs, give each simulation its `output_prefix` or its `output_directory`.

---

`ValueError: A Schedule:File object cannot read (...): a path with a comma, a semicolon or an exclamation mark cannot be in an IDF file (...)`

The model reads hourly values from a CSV file, such as those of the outdoor metric `'te_ref_nl'` or of a function of the clothing insulation, and the path of its folder has one of those characters. Rename the folder, or work in another one (section {ref}`relative-schedule-files`).

---

## 5.2 General recommendations

When you install Python on Windows, tick the option ‘Add python.exe to PATH’ (‘Add Python to PATH’ in older installers). Otherwise, the terminal won’t be able to find python and pip, and you won’t be able to use accim from it.

![Troubleshooting_Path](images/accim_troubleshooting_01_path.jpg)

*Troubleshooting_Path*

Also, once you have installed Python, you should also disable the path length limit:

![Troubleshooting_Disable_length_limit](images/accim_troubleshooting_04_disable_length.jpg)

*Troubleshooting_Disable_length_limit*
