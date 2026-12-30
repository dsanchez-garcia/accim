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

`ValueError: eppy is already using the IDD C:/EnergyPlusV25-1-0/Energy+.idd in this Python session, and it cannot read model.idf, a model of EnergyPlus 26.2 (...)`

(With several IDFs, a warning of `AddAccis`, which leaves that one out.) accim reads the models with eppy, which reads all the models of a Python session with the IDD of the first one. Run the models of each EnergyPlus version in their own Python session (in a Jupyter notebook, restart the kernel), or update all of them to the same version, as explained above.

---

`EnergyPlus Terminated--Error(s) Detected`, without an `.err` file

EnergyPlus stops in this way when the path of one of its output files reaches 260 characters, the limit of Windows. The names of the files generated by accim are long, so run the simulations in a folder with a short path (for instance, `C:\sims`), and keep the argument `out_dir` of the parametric simulations short.

---

EnergyPlus closes without an error (exit code -1073741819, an access violation, and an empty `.err` file) with an output IDF of `ex_ac` or `ex_mm` whose input model simulates

EnergyPlus crashed in this way with operative temperature thermostats, which accim adds with `existing_hvac_operative_temperature_control=True`, in three cases found with the example files of EnergyPlus: with EnergyPlus 25.1, at random (3 of 5 runs of the same file), when the radiative fraction of the thermostat comes from a schedule (`HeatPumpVSAS`), which EnergyPlus 25.2 does not do; and with EnergyPlus 25.1 and 25.2, always, with a Kiva foundation and the adaptive convection algorithm (`ZoneCoupledKivaConvection` and `ZoneCoupledKivaConvectionAdaptiveSmallOffice`). Update the model to a later version of EnergyPlus, or use `existing_hvac_operative_temperature_control=False`, with which the thermostats control the air temperature. Many simulations at the same time can also crash EnergyPlus in this way, when the computer runs out of memory: run fewer at a time (the argument `processes` of `run_ep`).

---

`DualSetPointWithDeadBand: Effective heating set-point higher than effective cooling set-point - increase deadband if using unmixed air model`

EnergyPlus stops with this error in the `.err` file when the heating setpoint of a zone is above its cooling setpoint. With the setpoints of accim, it most often comes from a minimum or a maximum of the setpoints: a `heating_setpoint_minimum` above the cooling setpoint of the comfort standard in cold weather, or a `cooling_setpoint_maximum` below its heating setpoint in hot weather. It can happen while EnergyPlus sizes the HVAC systems, although the run period has no such weather: since accim 1.2.0, the setpoints are then those of the mean outdoor temperature of each design day in the models with the VRF systems of accim of a temperature difference, and those of 0 °C in the others ({ref}`section 4.2 <sizing-mean>`). `AddAccis` and `modify_accis` warn of it, and also of the run period if they get the weather file (`epw`). Change the limit, or the comfort standard (section {ref}`setpoint-limits`).

---

`ValueError: The model has EMS objects of its own with the names of those of accim: the sensor OutT (used in My_Program). (...)`

(A warning of `AddAccis`, which leaves that input IDF out.) The model has EMS sensors, actuators, variables, programs or outputs with names that the EMS code of accim has too: EnergyPlus does not take two with the same name, and sharing them would change the results of the model or those of accim. Give those of the model other names (`My_OutT`, for instance) in its EMS objects and in the lines of its EMS programs, and call accim again. Section 4.1.6 says which names cannot be shared.

---

`UserWarning: The model has EMS actuators of its own on what accim controls: (...)`

The EMS programs of the model and those of accim give values to the same windows, ventilation objects or setpoints, and EnergyPlus only takes those of one of them: the warning says which. Remove the actuators that it names from the model, or the lines of the EMS programs that set them, for accim to control the zones alone; section 4.1.6 explains it.

---

`ValueError: The model has no People objects or People:Instance objects (EnergyPlus 26.2 and later). (...)`

(With several IDFs, a warning of `AddAccis`, which leaves that one out.) accim gives the setpoints to the occupied zones, those of the `People` objects of the model, so it needs at least one. Add a `People` object for each zone that must have the setpoints. If the file is there for something else, take it out of the folder, or give the others in the argument `idfs`.

---

`UserWarning: 1 of 2 simulations ended without errors but wrote no CSV file of their outputs: Cádiz[Seville. (...)`

The name of the IDF or of the EPW, or the path of the working folder, has an accent or another character that is not ASCII. On Windows, EnergyPlus 25.1 and later write the other files with other names in the first case (`CÃ¡diz[Seville.eso`), and its program ReadVarsESO, which makes the CSV files, does not find them in any of the two. Rename the files, or use another folder, and run the simulations again. Since 2026-12-29, `run_ep()` warns of it before running them (section 4.6).

---

## 5.2 General recommendations

When you install Python on Windows, tick the option ‘Add python.exe to PATH’ (‘Add Python to PATH’ in older installers). Otherwise, the terminal won’t be able to find python and pip, and you won’t be able to use accim from it.

![Troubleshooting_Path](images/accim_troubleshooting_01_path.jpg)

*Troubleshooting_Path*

Also, once you have installed Python, you should also disable the path length limit:

![Troubleshooting_Disable_length_limit](images/accim_troubleshooting_04_disable_length.jpg)

*Troubleshooting_Disable_length_limit*
