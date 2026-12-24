"""Mixed mode: the rule with which the ACCIS switches between the windows and the air conditioning, and some candidates
to replace it, simulated with the same setpoints and compared. A study for the author of accim to choose a rule from:
it changes nothing in the package (the candidates are written in the EMS programs of the models of the study only)::

    PYTHONPATH=. python tools/mixed_mode_rules.py OUT_DIR --idf MODEL.idf --epw Seville.epw
        [--begin 1/1] [--end 12/31] [--cases iii_model,ii_en16798] [--rules all|stock,present,off] [--processes 4]
        [--ventilation-control 2] [--min-outdoor-temp-offset 50] [--only-indicators] [--list]

The present rule (HVAC mode 2 of the script types of mixed mode, ``accim.sim.ems.program_lines``): in each timestep,
the windows of an occupied zone are open if its HVAC system neither heated nor cooled in the previous timestep, its
operative temperature is above the ventilation setpoint and below the cooling setpoint, and the outdoor air is cooler
than the zone (and above the minimum outdoor temperature, with the wind below its maximum). While they are open, the
thermostat of the zone keeps the setpoints of the last timestep in which they were closed. So:

- the windows cannot open while the cooling coil has load, although the outdoor air is cooler than the zone (in a hot
  spell, the cooling stays on at night);
- with setpoints that change within the day (those of a hook) or between days, the thermostat of a zone with its
  windows open has setpoints that are not those of the rule, and the coil can cool with the windows open;
- at night, the windows cool the zone below the ventilation setpoint in a timestep or two, close, and open again when
  it recovers.

The candidates change one of three things, or several:

- ``thermostat``: what the thermostat of a zone does while its windows are open: ``keep`` (the present rule),
  ``refresh`` (it takes the setpoints of the rule in every timestep), ``off`` (no heating nor cooling while the
  windows are open) or ``no_cooling`` (no cooling; the heating setpoint is kept, as in the present rule);
- ``changeover``: the windows open although the coil cooled in the previous timestep, if the outdoor air is cooler
  than the zone by this difference (K) or more; the cooling stops (so ``thermostat`` is ``off``, the rules ``chg``,
  or ``no_cooling``, the rules ``ncchg``, which are the changeover that accim has). The zone is then
  allowed ``eps`` K above the cooling setpoint for ``grace`` timesteps; if the windows cannot keep it below the cooling
  setpoint after them, they close, the cooling comes back and no changeover is tried for ``lock`` timesteps;
- ``hysteresis``: the open windows close when the operative temperature is this difference (K) below the ventilation
  setpoint, not at the ventilation setpoint (they still open above it);
- ``ach``, with a changeover: it is tried only if this number of air changes per hour of outdoor air could take the
  load that the coil had in the previous timestep (the load, by the heat that the air of the zone takes for the
  difference between the temperatures: what the windows have to give to replace the coil).

``stock`` is the model as accim writes it, and ``present`` is the present rule written again by this script, as the
candidates are: their results must be the same, which is the check of the script. The rules ``accim_chg2``,
``accim_chg2_lock18`` and ``accim_chg2_ach10`` are not of the script: they are the changeover that accim has since
2026-12-23 (``accim.sim.ems.changeover``; ``modify_accis(model, changeover_temp_diff=2)``...), whose results must be
those of ``ncchg2``, ``ncchg2_lock18`` and ``ncchg2_ach10`` at six timesteps per hour: in the zones with it, accim
stops the cooling while the windows are open, and leaves the heating as it is. ``accim_off`` and ``accim_off_chg2``
are neither: they are the option of accim of 2026-12-24 with neither heating nor cooling while the windows are open
(``accim.sim.ems.hvac_off``; ``modify_accis(model, hvac_off_with_windows_open=True)``), alone and with that changeover,
whose results must be those of ``off`` and ``chg2``. (With the windows that an opening factor of 0 shuts, those of
ventilation controls 2 and 3 with a minimum opening factor of 0 when the outdoor air is much cooler than the zone,
accim tries no changeover and the zone has the setpoints that these options take away while the windows are open, which
the rules of this script do not do: its models have a minimum opening factor of 0.25.)

The models are those of the cases of ``tools/indoor_adaptation_study.py`` (the validation study of block F), in mixed
mode with the VRF systems of accim, HVAC mode 2 and ventilation control 2 (``--ventilation-control``), without a
minimum outdoor temperature for the windows that matters (``--min-outdoor-temp-offset``: with the thermostat off
while the windows are open, cold outdoor air takes a zone below its heating setpoint before they close, which the
present rule pays with heating). The script writes ``indicators.csv``, a row
for each case and rule: the electricity of the HVAC system, the energy of the coils, the hours with the windows open,
with cooling and with both, the hours with cooling in which the outdoor air was 2 K cooler than the zone or more, the
times that the windows open and the coil starts, the longest run of cooling, the hours of the occupants above the
cooling limit of the rule and below its heating limit (the setpoints without their tolerance; by more than 0.05 K,
and by 0.5 K or more) with their degree hours, and, with a hook, the hours within its band (the causal band, or a
PMV between -0.5 and 0.5). All from the outputs at timestep frequency, which the script adds to the models
(``runs/<case>__<rule>/run.csv``); a zone is at each timestep as its outputs say, so a timestep with the windows
open and cooling is one in which the coil had load while they were open.
"""
import argparse
import importlib.util
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
#: The rules: name -> what changes from the present one (None: the model as accim writes it)
RULES = {
    'stock': None,
    'present': {},
    'refresh': {'thermostat': 'refresh'},
    'off': {'thermostat': 'off'},
    'off_hyst05': {'thermostat': 'off', 'hysteresis': 0.5},
    'off_hyst10': {'thermostat': 'off', 'hysteresis': 1.0},
    'chg05': {'thermostat': 'off', 'changeover': 0.5},
    'chg1': {'thermostat': 'off', 'changeover': 1.0},
    'chg2': {'thermostat': 'off', 'changeover': 2.0},
    'chg3': {'thermostat': 'off', 'changeover': 3.0},
    'chg2_lock18': {'thermostat': 'off', 'changeover': 2.0, 'lock': 18},
    'chg2_hyst05': {'thermostat': 'off', 'changeover': 2.0, 'hysteresis': 0.5},
    'chg2_hyst10': {'thermostat': 'off', 'changeover': 2.0, 'hysteresis': 1.0},
    'chg2_ach10': {'thermostat': 'off', 'changeover': 2.0, 'ach': 10.0},
    'chg2_ach20': {'thermostat': 'off', 'changeover': 2.0, 'ach': 20.0},
    'chg1_ach10': {'thermostat': 'off', 'changeover': 1.0, 'ach': 10.0},
    # The same, with the heating as in the present rule while the windows are open (no cooling only): the changeover
    # of accim
    'nocool': {'thermostat': 'no_cooling'},
    'ncchg05': {'thermostat': 'no_cooling', 'changeover': 0.5},
    'ncchg1': {'thermostat': 'no_cooling', 'changeover': 1.0},
    'ncchg2': {'thermostat': 'no_cooling', 'changeover': 2.0},
    'ncchg3': {'thermostat': 'no_cooling', 'changeover': 3.0},
    'ncchg2_lock18': {'thermostat': 'no_cooling', 'changeover': 2.0, 'lock': 18},
    'ncchg2_hyst10': {'thermostat': 'no_cooling', 'changeover': 2.0, 'hysteresis': 1.0},
    'ncchg2_ach10': {'thermostat': 'no_cooling', 'changeover': 2.0, 'ach': 10.0},
    # The changeover of the package (accim.sim.ems.changeover, since 2026-12-23), which modify_accis writes: with its
    # defaults it is ncchg2, with a lock of 180 minutes ncchg2_lock18, and with 10 air changes per hour ncchg2_ach10
    'accim_chg2': {'package': {'changeover_temp_diff': 2.0}},
    'accim_chg2_lock18': {'package': {'changeover_temp_diff': 2.0, 'changeover_lock_time': 180}},
    'accim_chg2_ach10': {'package': {'changeover_temp_diff': 2.0, 'changeover_max_air_changes': 10.0}},
    # Neither heating nor cooling while the windows are open, the other option of the package (accim.sim.ems.hvac_off,
    # since 2026-12-24): alone it is off, and with the changeover, chg2
    'accim_off': {'package': {'hvac_off_with_windows_open': True}},
    'accim_off_chg2': {'package': {'hvac_off_with_windows_open': True, 'changeover_temp_diff': 2.0}},
}
#: The defaults of a rule
DEFAULTS = {'thermostat': 'keep', 'changeover': None, 'eps': 0.5, 'grace': 2, 'lock': 6, 'hysteresis': 0.0,
            'ach': None}
#: The heat that a cubic metre of air takes for each kelvin (J/m3 K), for the air changes that a load needs
AIR_HEAT_CAPACITY = 1206.0
#: The outputs at timestep frequency of the indicators: (key, name); {zone} is the name of the zone in the EMS
TIMESTEP_OUTPUTS = (
    ('*', 'Zone Operative Temperature'), ('*', 'Zone Mean Air Temperature'),
    ('Environment', 'Site Outdoor Air Drybulb Temperature'),
    ('*', 'Adaptive Cooling Setpoint Temperature_{zone}'), ('*', 'Adaptive Heating Setpoint Temperature_{zone}'),
    ('*', 'Adaptive Cooling Setpoint Temperature_No Tolerance_{zone}'),
    ('*', 'Adaptive Heating Setpoint Temperature_No Tolerance_{zone}'),
    ('*', 'Ventilation Setpoint Temperature_{zone}'), ('*', 'Ventilation Hours_{zone}'),
    ('*', 'People Occupant Count_{zone}'),
    ('ACST_Sch_{zone}', 'Schedule Value'), ('AHST_Sch_{zone}', 'Schedule Value'),
    ('*', 'Cooling Coil Total Cooling Rate'), ('*', 'Heating Coil Heating Rate'),
    ('*', 'AFN Surface Venting Window or Door Opening Factor'), ('*', 'AFN Zone Ventilation Air Change Rate'),
    ('*', 'Facility Total HVAC Electricity Demand Rate'),
)
#: Those of the hooks, in the models that have them
HOOK_OUTPUTS = ('SET_{zone}', 'HoursInCausalBand_{zone}', 'SET Heating Setpoint_{zone}', 'SET Cooling Setpoint_{zone}',
                'HookPMV_{zone}')
#: The limits of the PMV of the hook of the PMV of the study (category II of EN 16798-1)
PMV_LIMIT = 0.5


def study():
    """The module of the validation study, next to this script: its cases and the function that makes their models."""
    path = HERE / 'indoor_adaptation_study.py'
    specification = importlib.util.spec_from_file_location('indoor_adaptation_study', path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


# ----------------------------------------------------------------------------------------------------------------
# The rules, as lines of the EMS programs of mixed mode
# ----------------------------------------------------------------------------------------------------------------

def zone_lines(zone, thermostat='keep', changeover=None, eps=0.5, grace=2, lock=6, hysteresis=0.0, ach=None):
    """The lines of ApplyAST_<zone> of a rule, for HVAC mode 2 and the VRF systems of accim (see the module). With the
    defaults, the present rule: what ``accim.sim.ems.program_lines.APPLY_AST_MIXED_MODE`` does in HVAC mode 2."""
    if thermostat not in ('keep', 'refresh', 'off', 'no_cooling'):
        raise ValueError(f'unknown thermostat: {thermostat!r}')
    if changeover is not None and thermostat not in ('off', 'no_cooling'):
        raise ValueError('with a changeover, the zone is not cooled while the windows are open')
    if ach is not None and not (changeover and changeover > 0):
        raise ValueError('the air changes are those of a changeover with a difference above 0')
    lines = [
        f'set mmOpT = {zone}_OpT', f'set mmOutT = {zone}_OutT', f'set mmCool = {zone}_CoolCoil',
        f'set mmHeat = {zone}_HeatCoil',
        # Whether the HVAC system neither heated nor cooled in the previous timestep
        'if (mmCool == 0) && (mmHeat == 0)', 'set NoH_NoC_reqs = 1', 'else', 'set NoH_NoC_reqs = 0', 'endif',
        # The operative temperatures between which the windows are open
        'set mmHigh = roundedACST', 'set mmLow = VST',
    ]
    if hysteresis:
        lines += [f'if MMopen_{zone} == 1', f'set mmLow = VST - {float(hysteresis)}', 'endif']
    if changeover is not None:
        lines += [f'if MMtrial_{zone} > 0', f'set mmHigh = roundedACST + {float(eps)}',
                  f'set MMtrial_{zone} = MMtrial_{zone} - 1', 'endif',
                  f'if MMlock_{zone} > 0', f'set MMlock_{zone} = MMlock_{zone} - 1', 'endif']
    lines += [
        # The outdoor air: cooler than the zone, above its minimum, and the wind below its maximum
        f'if ({zone}_WindSpeed <= MaxWindSpeed) && (mmOutT > MinOutTemp) && (mmOutT < mmOpT)',
        'set mmOut = 1', 'else', 'set mmOut = 0', 'endif',
        'if (mmOut == 1) && (mmOpT < mmHigh)', 'set meets_base_reqs = 1', 'else', 'set meets_base_reqs = 0', 'endif',
        'if (NoH_NoC_reqs == 1) && (meets_base_reqs == 1) && (mmOpT > mmLow)', 'set mmVent = 1', 'else',
        'set mmVent = 0', 'endif',
    ]
    if changeover is not None:
        lines += [
            # From the cooling to the windows: the coil cooled, and the outdoor air is cooler by the difference
            'set mmCoolerBy = mmOpT - mmOutT',
            'set mmLimit = roundedACST + ' + str(float(eps)),
            'if (mmVent == 0) && (mmCool > 0) && (mmHeat == 0)',
            f'if (MMlock_{zone} == 0) && (mmOut == 1) && (mmCoolerBy >= {float(changeover)})',
            # The air changes of outdoor air that would take the load of the coil of the previous timestep (the
            # coil cooled then, so the volume of the zone is known, and the difference is above 0)
            *([] if ach is None else
              [f'set mmNeeded = mmCool * 3600 / ({AIR_HEAT_CAPACITY} * mmCoolerBy * ZoneAirVolume_{zone})']),
            'if (mmOpT > mmLow) && (mmOpT < mmLimit)' + ('' if ach is None else f' && (mmNeeded <= {float(ach)})'),
            'set mmVent = 1', f'set MMtrial_{zone} = {int(grace)}',
            'endif', 'endif', 'endif',
            # The windows could not keep the zone below the cooling setpoint: no changeover for a while
            f'if (MMopen_{zone} == 1) && (mmVent == 0) && (mmOpT >= mmHigh)', f'set MMlock_{zone} = {int(lock)}',
            'endif',
        ]
    lines += [f'if Occ_count_{zone} == 0', f'set ACST_Act_{zone} = 100', f'set AHST_Act_{zone} = -100',
              f'set VentHours_{zone} = 0', 'set mmVent = 0', 'else', 'if mmVent == 1',
              f'set VentHours_{zone} = 1*ZoneTimeStep']
    if thermostat == 'refresh':
        lines += [f'set ACST_Act_{zone} = roundedACST', f'set AHST_Act_{zone} = roundedAHST']
    elif thermostat == 'off':
        lines += [f'set ACST_Act_{zone} = 100', f'set AHST_Act_{zone} = -100']
    elif thermostat == 'no_cooling':
        lines += [f'set ACST_Act_{zone} = 100']
    lines += ['else', f'set VentHours_{zone} = 0', f'set ACST_Act_{zone} = roundedACST',
              f'set AHST_Act_{zone} = roundedAHST', 'endif', 'endif',
              # The design days, as the ACCIS: air-conditioned, with the windows closed
              'if DesignDay == 1', f'set VentHours_{zone} = 0', f'set ACST_Act_{zone} = roundedACST',
              f'set AHST_Act_{zone} = roundedAHST', 'set mmVent = 0', 'endif',
              f'set Ventilates_HVACmode2_{zone} = mmVent', f'set MMvent_{zone} = mmVent', f'set MMopen_{zone} = mmVent']
    return lines


def window_lines(window, zone):
    """The lines of SetWindowOperation_<window>: the window follows its zone (MMvent_<zone>), with the opening factor
    of the ventilation control of the ACCIS."""
    return [f'if (MMvent_{zone} == 1) && ({window}_Occ_count > 0)',
            'if (VentCtrl==0) || (VentCtrl==1)', f'set {window}_VentOpenFact = 1',
            'elseif (VentCtrl==2) || (VentCtrl==3)', f'set {window}_VentOpenFact = {window}_MyVOF', 'endif',
            'else', f'set {window}_VentOpenFact = 0', 'endif',
            'if DesignDay == 1', f'set {window}_VentOpenFact = 0', 'endif']


def mixed_mode_zones(model):
    """The zones of a model in mixed mode with the VRF systems of accim (by their names in the EMS) and the windows of
    each one."""
    programs = {str(program.Name): program for program in model.idfobjects['EnergyManagementSystem:Program']}
    sensors = {str(sensor.Name).upper(): str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name).upper()
               for sensor in model.idfobjects['EnergyManagementSystem:Sensor']}
    zones = {name[len('ApplyAST_'):]: [] for name in programs if name.startswith('ApplyAST_')}
    for zone in zones:
        if f'{zone}_CoolCoil'.upper() not in sensors or not any(
                name.startswith(f'SetWindowOperation_{zone}') for name in programs):
            raise ValueError(f'{zone} is not a zone in mixed mode with the VRF systems of accim')
    for name in programs:
        if name.startswith('SetWindowOperation_'):
            window = name[len('SetWindowOperation_'):]
            key = sensors[f'{window}_OpT'.upper()]
            [zone] = [zone for zone in zones if sensors[f'{zone}_OpT'.upper()] == key]
            zones[zone].append(window)
    return zones


def hvac_modes(model):
    """The HVAC modes of the zones of a model (SetInputData_<zone>)."""
    found = set()
    for program in model.idfobjects['EnergyManagementSystem:Program']:
        if str(program.Name).startswith('SetInputData_'):
            for line in program.fieldvalues[2:]:
                parts = str(line).split()
                if len(parts) == 4 and parts[:3] == ['set', 'HVACmode', '=']:
                    found.add(int(float(parts[3])))
    return found


def apply_rule(model, **rule):
    """Write a rule in the EMS programs of mixed mode of a model, with its EMS variables and their outputs."""
    from accim.sim.ems.programs import add_program, set_program_lines

    arguments = dict(DEFAULTS, **rule)
    if hvac_modes(model) != {2}:
        raise ValueError(f'the rules are those of HVAC mode 2; the model has {sorted(hvac_modes(model))}')
    zones = mixed_mode_zones(model)
    programs = {str(program.Name): program for program in model.idfobjects['EnergyManagementSystem:Program']}
    state = []
    for zone, windows in zones.items():
        set_program_lines(programs[f'ApplyAST_{zone}'], zone_lines(zone, **arguments))
        for window in windows:
            set_program_lines(programs[f'SetWindowOperation_{window}'], window_lines(window, zone))
        state += [f'MMvent_{zone}', f'MMopen_{zone}', f'MMlock_{zone}', f'MMtrial_{zone}']
    for start in range(0, len(state), 10):
        names = {f'Erl_Variable_{n}_Name': name for n, name in enumerate(state[start:start + 10], start=1)}
        model.newidfobject('EnergyManagementSystem:GlobalVariable', **names)
    add_program(model, 'InitMixedModeRule', [f'set {name} = 0' for name in state])
    model.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name='InitMixedModeRule',
                       EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1='InitMixedModeRule')
    for zone in zones:
        for output, variable in (('MM Windows Open', 'MMvent'), ('MM Changeover Lock', 'MMlock')):
            model.newidfobject('EnergyManagementSystem:OutputVariable', Name=f'{output}_{zone}',
                               EMS_Variable_Name=f'{variable}_{zone}', Type_of_Data_in_Variable='Averaged',
                               Update_Frequency='ZoneTimestep')
            model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=f'{output}_{zone}',
                               Reporting_Frequency='Timestep')
    return zones


def add_timestep_outputs(model):
    """Request the outputs of the indicators at timestep frequency (those that the model can give)."""
    zones = mixed_mode_zones(model)
    ems = {str(output.Name).upper() for output in model.idfobjects['EnergyManagementSystem:OutputVariable']}
    requested = {(str(o.Key_Value).upper(), str(o.Variable_Name).upper()) for o in model.idfobjects['Output:Variable']
                 if str(o.Reporting_Frequency).upper() == 'TIMESTEP'}

    def add(key, name):
        if (key.upper(), name.upper()) not in requested:
            requested.add((key.upper(), name.upper()))
            model.newidfobject('Output:Variable', Key_Value=key, Variable_Name=name, Reporting_Frequency='Timestep')

    for key, name in TIMESTEP_OUTPUTS:
        for zone in (zones if '{zone}' in key + name else ['']):
            add(key.format(zone=zone), name.format(zone=zone))
    for name in HOOK_OUTPUTS:
        for zone in zones:
            if name.format(zone=zone).upper() in ems:
                add('*', name.format(zone=zone))


# ----------------------------------------------------------------------------------------------------------------
# The indicators
# ----------------------------------------------------------------------------------------------------------------

def _runs(mask):
    """The lengths of the runs of True of a boolean array."""
    padded = np.concatenate(([False], mask, [False])).astype(int)
    changes = np.flatnonzero(np.diff(padded))
    return changes[1::2] - changes[::2]


def timestep_frame(csv):
    """The rows of a CSV file of results and its columns at timestep frequency, without the suffix of the frequency."""
    frame = pd.read_csv(csv)
    columns = [column for column in frame.columns if column.endswith('(TimeStep)')]
    found = frame[columns].copy()
    found.columns = [column[:-len('(TimeStep)')].strip() for column in columns]
    found.insert(0, 'Date/Time', frame['Date/Time'].str.strip())
    return found


def zone_series(frame, zone, windows):
    """The series of a zone at timestep frequency, by short names."""
    upper = {column.upper(): column for column in frame.columns}

    def one(start, required=True):
        names = [name for key, name in upper.items() if key.startswith(start.upper())]
        if not names:
            if required:
                raise KeyError(start)
            return None
        return frame[names[0]].to_numpy(dtype=float)

    key = None
    for column in upper:
        if column.endswith(':ZONE OPERATIVE TEMPERATURE [C]'):
            candidate = column[:-len(':ZONE OPERATIVE TEMPERATURE [C]')]
            if candidate.replace(':', '_').replace(' ', '_') == zone.upper():
                key = candidate
    if key is None:
        raise KeyError(f'no operative temperature of {zone}')
    openings = [frame[name].to_numpy(dtype=float) for column, name in upper.items()
                if column.endswith(':AFN SURFACE VENTING WINDOW OR DOOR OPENING FACTOR []')
                and column.split(':AFN ')[0].replace(':', '_').replace(' ', '_') in [w.upper() for w in windows]]
    series = {
        'opt': one(f'{key}:Zone Operative Temperature ['),
        'out': one('Environment:Site Outdoor Air Drybulb Temperature ['),
        'acst': one(f'EMS:Adaptive Cooling Setpoint Temperature_{zone} ['),
        'ahst': one(f'EMS:Adaptive Heating Setpoint Temperature_{zone} ['),
        'cool_limit': one(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} ['),
        'heat_limit': one(f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} ['),
        'vst': one(f'EMS:Ventilation Setpoint Temperature_{zone} ['),
        'vent_hours': one(f'EMS:Ventilation Hours_{zone} ['),
        'occupants': one(f'EMS:People Occupant Count_{zone} ['),
        'thermostat_cooling': one(f'ACST_Sch_{zone}:Schedule Value ['),
        'thermostat_heating': one(f'AHST_Sch_{zone}:Schedule Value ['),
        'cool': one(f'{key} VRF Indoor Unit DX Cooling Coil:Cooling Coil Total Cooling Rate ['),
        'heat': one(f'{key} VRF Indoor Unit DX Heating Coil:Heating Coil Heating Rate ['),
        'ach': one(f'{key}:AFN Zone Ventilation Air Change Rate [', required=False),
        'set': one(f'EMS:SET_{zone} [', required=False),
        'in_band': one(f'EMS:HoursInCausalBand_{zone} [', required=False),
        'pmv': one(f'EMS:HookPMV_{zone} [', required=False),
        'opening': np.max(openings, axis=0) if openings else None,
    }
    return series


def indicators(csv, zones, timesteps_per_hour):
    """The indicators of a simulation (see the module), from its CSV file: the sums of its zones."""
    frame = timestep_frame(csv)
    step = 1.0 / timesteps_per_hour
    demand = [column for column in frame.columns if 'FACILITY TOTAL HVAC ELECTRICITY DEMAND RATE' in column.upper()]
    row = {'Rows': len(frame), 'HVAC electricity (kWh)': frame[demand[0]].sum() * step / 1000}
    totals = {}

    def add(name, value):
        totals[name] = totals.get(name, 0.0) + float(value)

    longest, most_above, most_below = 0.0, 0.0, 0.0
    for zone, windows in zones.items():
        s = zone_series(frame, zone, windows)
        cooling, heating = s['cool'] > 0, s['heat'] > 0
        opened = s['opening'] > 0 if s['opening'] is not None else s['vent_hours'] > 0
        occupied = s['occupants'] > 0
        add('Cooling coils (kWh)', s['cool'].sum() * step / 1000)
        add('Heating coils (kWh)', s['heat'].sum() * step / 1000)
        add('Cooling (h)', cooling.sum() * step)
        add('Heating (h)', heating.sum() * step)
        add('Windows open (h)', opened.sum() * step)
        add('Windows open and cooling (h)', (opened & cooling).sum() * step)
        add('Windows open and heating (h)', (opened & heating).sum() * step)
        add('Cooling, outdoors 2 K cooler or more (h)', (cooling & (s['out'] <= s['opt'] - 2)).sum() * step)
        add('Window openings', len(_runs(opened)))
        add('Cooling starts', len(_runs(cooling)))
        add('Occupied (h)', occupied.sum() * step)
        above = np.where(occupied, s['opt'] - s['cool_limit'], 0.0)
        below = np.where(occupied, s['heat_limit'] - s['opt'], 0.0)
        add('Above the cooling limit (h)', (above > 0.05).sum() * step)
        add('Above the cooling limit by 0.5 K or more (h)', (above >= 0.5).sum() * step)
        add('Above the cooling limit (Kh)', np.clip(above, 0, None).sum() * step)
        add('Below the heating limit (h)', (below > 0.05).sum() * step)
        add('Below the heating limit (Kh)', np.clip(below, 0, None).sum() * step)
        runs = _runs(cooling)
        longest = max(longest, runs.max() * step if len(runs) else 0.0)
        most_above, most_below = max(most_above, above.max()), max(most_below, below.max())
        if s['ach'] is not None:
            add('Air changes through the windows (ach x h)', s['ach'].sum() * step)
        if s['in_band'] is not None:
            add('Within the causal band (h)', s['in_band'].sum())
        if s['pmv'] is not None:
            add('Within the PMV band (h)', (occupied & (np.abs(s['pmv']) <= PMV_LIMIT)).sum() * step)
        if s['set'] is not None:
            add('SET x occupied (C h)', (s['set'] * occupied).sum() * step)
    row.update(totals)
    row['Longest run of cooling (h)'] = longest
    row['Most above the cooling limit (K)'] = most_above
    row['Most below the heating limit (K)'] = most_below
    if 'SET x occupied (C h)' in row:
        row['Mean SET of the occupied hours (C)'] = row.pop('SET x occupied (C h)') / row['Occupied (h)']
    return row


# ----------------------------------------------------------------------------------------------------------------
# The study
# ----------------------------------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('out', type=Path)
    parser.add_argument('--idf', type=Path, help='the model (the sample model of accim by default)')
    parser.add_argument('--epw', type=Path, help='the weather file')
    parser.add_argument('--begin', default='1/1', help='the first day of the run period (month/day)')
    parser.add_argument('--end', default='12/31', help='its last day (month/day)')
    parser.add_argument('--cases', default='iii_model,ii_en16798',
                        help='the cases of tools/indoor_adaptation_study.py, separated by commas')
    parser.add_argument('--rules', default='all', help="the rules, separated by commas, or 'all'")
    parser.add_argument('--processes', type=int, default=4, help='the simulations that run at the same time')
    parser.add_argument('--ventilation-control', type=int, default=2, choices=(0, 1, 2, 3),
                        help='the ventilation control of AddAccis (2 by default, as the validation study)')
    parser.add_argument('--min-outdoor-temp-offset', type=float, default=50,
                        help='the windows open with the outdoor temperature above the heating setpoint minus this '
                             'offset (K; 50 by default, as AddAccis: no limit that matters)')
    parser.add_argument('--only-indicators', action='store_true', help='read the results of a run made before')
    parser.add_argument('--list', action='store_true', help='list the rules and stop')
    arguments = parser.parse_args()
    if arguments.list:
        for name, rule in RULES.items():
            if rule is not None and 'package' in rule:
                print(f'{name}: modify_accis(model, **{rule["package"]})')
            else:
                print(f'{name}: {"the model as accim writes it" if rule is None else dict(DEFAULTS, **rule)}')
        return 0
    chosen = list(RULES) if arguments.rules == 'all' else [name.strip() for name in arguments.rules.split(',')]
    cases = [name.strip() for name in arguments.cases.split(',')]
    unknown = [name for name in chosen if name not in RULES]
    if unknown or not arguments.epw:
        parser.error(f'unknown rules {unknown}' if unknown else 'give a weather file (--epw)')

    from accim.sim.accis import load_idf, modify_accis, units_from_table
    from accim.sim.energyplus_api import keeps_a_hook, run_simulations
    from accim.sim.standards import definition_from_mapping, register_comfort_standard

    module = study()
    all_cases = module.cases()
    register_comfort_standard(definition_from_mapping(module.FIXED_SETPOINTS), replace=True)
    out = arguments.out.resolve()
    (out / 'models').mkdir(parents=True, exist_ok=True)
    begin, end = (tuple(int(part) for part in value.split('/')) for value in (arguments.begin, arguments.end))
    jobs, names, zones_of, steps = [], [], {}, {}
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        for case in cases:
            if not arguments.only_indicators:
                accis = module.accis_arguments('vrf_mm', 2, arguments.ventilation_control,
                                               min_outdoor_temp_offset=arguments.min_outdoor_temp_offset)
                base, _ = module.build(case, all_cases[case], out / 'models', arguments.idf or module.SAMPLE_IDF,
                                       begin, end, None, None, 0.1, accis)
            for rule in chosen:
                name = f'{case}__{rule}'
                path = out / 'models' / f'{name}.idf'
                if not arguments.only_indicators:
                    model = load_idf(base)
                    if RULES[rule] is not None and 'package' in RULES[rule]:
                        modify_accis(model, **RULES[rule]['package'])
                    elif RULES[rule] is not None:
                        apply_rule(model, **RULES[rule])
                    add_timestep_outputs(model)
                    with units_from_table():
                        model.saveas(str(path))
                else:
                    model = load_idf(path)
                zones_of[name] = mixed_mode_zones(model)
                steps[name] = int(model.idfobjects['Timestep'][0].Number_of_Timesteps_per_Hour)
                options = {'output_directory': str(out / 'runs' / name), 'output_prefix': 'run'}
                if keeps_a_hook(str(path)):
                    options['kept_hook'] = True
                jobs.append((str(path), str(arguments.epw.resolve()), options))
                names.append((case, rule, name))
        if not arguments.only_indicators:
            print(f'{len(jobs)} simulations ({len(cases)} cases, {len(chosen)} rules)...', flush=True)
            results = run_simulations(jobs, processes=arguments.processes)
            for (_, _, name), result in zip(names, results):
                if not result.success:
                    print(f'FAILED {name}: {result.error}')
    rows = []
    for case, rule, name in names:
        csv = out / 'runs' / name / 'run.csv'
        if csv.exists():
            rows.append({'Case': case, 'Rule': rule, **indicators(csv, zones_of[name], steps[name])})
    frame = pd.DataFrame(rows)
    frame.to_csv(out / 'indicators.csv', index=False)
    with pd.option_context('display.width', 250, 'display.max_columns', 40, 'display.float_format', '{:.1f}'.format):
        print(frame.T.to_string())
    return 0 if len(rows) == len(names) else 1


if __name__ == '__main__':
    sys.exit(main())
