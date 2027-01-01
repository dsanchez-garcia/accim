"""What the tests of mixed mode share (``test_window_rule.py``, ``test_auto_opening.py``, ``test_hvac_off.py``,
``test_mixed_mode_control.py``, ``test_pmv_mixed_mode.py``...): the Erl interpreter of accim with the programs of a
zone, a timestep of the programs of accim, and what the programs of a model are."""
import importlib.util
from pathlib import Path

from accim.sim.ems import program_lines as pl

REPO = Path(__file__).resolve().parents[2]
#: The setpoints of the zone of the programs: the windows of the programs of accim are open between VST and ACST
VST, ACST, AHST = 25.0, 28.0, 21.0
OUTPUTS = ('ACST_Act_Z', 'AHST_Act_Z', 'VentHours_Z', 'Z_Win_VentOpenFact')
#: The timestep, in hours
STEP = 1 / 6


def erl_of(programs):
    """The interpreter of some programs (``{name: lines}``), which stops with a variable that nothing has set."""
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    return erl


def zone_programs(existing_hvac=False, opening_factor=False, cooling=True):
    """The programs of accim of a zone 'Z' ('Zone') and of its window 'Z_Win' ('Window') in mixed mode. With
    ``opening_factor``, also the program SetMyVOF_<window> ('MyVOF'), which :func:`run_timestep` runs with
    ``narrowest_difference``. With ``cooling`` False, those of a zone that its existing HVAC system cannot cool."""
    zone = pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE
    window = pl.SET_WINDOW_OPERATION_EXISTING_HVAC if existing_hvac else pl.SET_WINDOW_OPERATION
    if not cooling:
        zone, window = pl.APPLY_AST_MIXED_MODE_WITHOUT_COOLING, pl.SET_WINDOW_OPERATION_WITHOUT_COOLING
    programs = {'Zone': pl.format_lines(zone, zone='Z'), 'Window': pl.format_lines(window, window='Z_Win')}
    if opening_factor:
        programs['MyVOF'] = pl.format_lines(pl.SET_MY_VOF, window='Z_Win')
    return programs


def run_timestep(erl, operative, outdoor, cooling=0.0, heating=0.0, occupants=2.0, wind=3.0, control=2.0, mode=2.0,
                 design_day=0.0, step=STEP, minimum_factor=0.25, widest_difference=6.0, narrowest_difference=None,
                 middle=VST, high=ACST, programs=('Zone', 'Window')):
    """Run the programs of a zone and of its window (:func:`zone_programs`) for a timestep; the thermostat had 55 and
    -55 °C. The cooling and the heating are those of the coils of the VRF system, and the load to the setpoints of the
    thermostat of the existing HVAC system. The opening factor of the window by the difference between the temperatures
    (ventilation controls 2 and 3) is 0.4, or, with ``narrowest_difference`` (MinTempDiffVOF), that of the program
    SetMyVOF_<window> for the timestep.

    :return: What the programs gave to :data:`OUTPUTS`.
    """
    values = dict(Z_OpT=operative, Z_OutT=outdoor, Z_WindSpeed=wind, Z_CoolCoil=cooling, Z_HeatCoil=heating,
                  Z_LoadToSetpoint=heating - cooling, Occ_count_Z=occupants, Z_Win_OpT=operative, Z_Win_OutT=outdoor,
                  Z_Win_WindSpeed=wind, Z_Win_CoolCoil=cooling, Z_Win_HeatCoil=heating,
                  Z_Win_LoadToSetpoint=heating - cooling, Z_Win_Occ_count=occupants, Z_Win_MyVOF=0.4,
                  roundedACST=high, roundedAHST=AHST, ACSTnoTol=ACST + 0.1, VST=middle, MinOutTemp=10.0,
                  MaxWindSpeed=10.0, VentCtrl=control, HVACmode=mode, DesignDay=design_day, ZoneTimeStep=step,
                  MultiplierVOF=minimum_factor, MaxTempDiffVOF=widest_difference,
                  ACST_Act_Z=55.0, AHST_Act_Z=-55.0, VentHours_Z=9.0, Z_Win_VentOpenFact=9.0)
    for name, value in values.items():
        erl.set(name, value)
    if narrowest_difference is not None:
        erl.set('MinTempDiffVOF', narrowest_difference)
        erl.run('MyVOF')
    for program in programs:
        erl.run(program)
    return tuple(erl.get(name) for name in OUTPUTS)


def programs_of(idf):
    """The lines of the EMS programs of a model, by name."""
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in idf.idfobjects['EnergyManagementSystem:Program']}


def rules_study():
    """The module of tools/mixed_mode_rules.py."""
    spec = importlib.util.spec_from_file_location('mixed_mode_rules', REPO / 'tools' / 'mixed_mode_rules.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
