"""Test of the mean outdoor temperature with which EnergyPlus sizes the zones: that of the design day
(accim.sim.ems.design_day_mean), whatever the comfort standard reads. The running means of EnergyPlus, RMOT and PMOT,
are 0 in its zone sizing calculations, so the systems were sized with the setpoints of 0 degC outdoors until 2026-12-29.
They run before BeginNewEnvironment, so the daily means of the outdoor metrics that the EMS calculates had no value:
the zones were sized without setpoints (finding RES-14 of the review of 2026-12-22)."""
import os
import shutil
import subprocess
import warnings
from pathlib import Path

import pytest

from accim.energyplus import idd_path
from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis, units_from_table
from accim.sim.ems import design_day_mean as ddm
from accim.sim.ems import outdoor_metric as om
from accim.sim.ems.custom_regimes import CustomRegime
from accim.sim.ems.erl import ErlProgramSet
from accim.sim.ems.setpoint_limits import _design_days

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
ENERGYPLUS = Path(idd_path('25.1')).parent
CUSTOM = dict(comfort_standard=99, category=80, comfort_mode=3, custom_slope=0.31, custom_intercept=17.8,
              custom_cooling_offset=3.5, custom_heating_offset=-3.5, custom_cooling_upper_limit=33.5,
              custom_cooling_lower_limit=10, custom_heating_upper_limit=33.5, custom_heating_lower_limit=10)

pytestmark = pytest.mark.skipif(not (ENERGYPLUS.exists() and SAMPLE_IDF.exists() and EPW.exists()),
                                reason='needs EnergyPlus 25.1 and the sample files of the repository')


def _design_loads(folder, months=None, winter_first=False, supply_air='temperature difference', **arguments):
    """The design loads (W) of the zone sizing of the sample model, {(zone, 'Cooling' or 'Heating'): load}; with the
    design days of some months only, or with all of them, and with that of winter the first one or the last one."""
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    idf = load_idf(folder / 'model.idf')
    for design_day in list(idf.idfobjects['SizingPeriod:DesignDay']):
        if months is not None and int(design_day.Month) not in months:
            idf.removeidfobject(design_day)
    design_days = idf.idfobjects['SizingPeriod:DesignDay']
    if winter_first:
        design_days.insert(0, design_days.pop(next(n for n, day in enumerate(design_days) if int(day.Month) == 1)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method=supply_air,
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
        modify_accis(idf, hvac_mode=0, **arguments)
    run_period = idf.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 15
    with units_from_table():
        idf.saveas(str(folder / 'accis.idf'))
    program = ENERGYPLUS / ('energyplus.exe' if os.name == 'nt' else 'energyplus')
    result = subprocess.run([str(program), '-d', str(folder / 'out'), '-w', str(EPW), str(folder / 'accis.idf')],
                            capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert result.returncode == 0, result.stdout[-3000:]
    loads = {}
    for line in (folder / 'out' / 'eplusout.eio').read_text(errors='replace').splitlines():
        if line.strip().startswith('Zone Sizing Information'):
            _, zone, kind, load = [value.strip() for value in line.split(',')][:4]
            loads[zone, kind] = float(load)
    assert len(loads) == 4
    return loads


@pytest.mark.parametrize('arguments', [
    {}, dict(custom_outdoor_metric='rmot'), dict(custom_outdoor_metric='rmot_alpha'),
    dict(custom_outdoor_metric='ndrm'), dict(comfort_standard=2),
    dict(custom_regimes=[CustomRegime(
        slope=0.31, intercept=17.8, cooling_offset=3.5, heating_offset=-3.5, cooling_lower_limit=10,
        cooling_upper_limit=33.5, heating_lower_limit=10, heating_upper_limit=33.5, outdoor_metric='ndrm')])])
def test_the_zones_are_sized_with_the_mean_of_the_design_day(tmp_path, arguments):
    # Every daily mean of a design day is that of the design day. The same loads as with the constant setpoints of that
    # mean: those of the design day of July for the cooling, and those of the winter one for the heating (below the
    # lower limit of 10 degC). The largest load of each kind is that of any design day, so only these two are kept
    days = _design_days(load_idf(SAMPLE_IDF))
    winter = min(days, key=lambda day: day[3])
    months, means = (winter[1], 7), {'Cooling': [day[3] for day in days if day[1] == 7], 'Heating': [winter[3]]}
    expected = {}
    for kind, [mean] in means.items():
        constant = {**CUSTOM, 'custom_slope': 0, 'custom_intercept': 0.31 * max(mean, 10) + 17.8,
                    'custom_cooling_lower_limit': -90, 'custom_cooling_upper_limit': 90,
                    'custom_heating_lower_limit': -90, 'custom_heating_upper_limit': 90}
        found = _design_loads(tmp_path / f'constant_{kind}', months, **constant)
        expected.update({key: load for key, load in found.items() if key[1] == kind})
    assert len(expected) == 4 and all(load > 500 for load in expected.values())
    # The mean of the first day of the warm-up of each design day is the temperature of its first timestep, whose effect
    # on the building does not end before EnergyPlus takes the warm-up for converged: 0.8 % less cooling (with 0 degC
    # outdoors, 40 % more)
    assert _design_loads(tmp_path / 'metric', months, **{**CUSTOM, **arguments}) == pytest.approx(expected, rel=0.01)


@pytest.mark.parametrize('arguments', [{}, dict(custom_outdoor_metric='ndrm'), dict(comfort_standard=2)])
def test_the_systems_with_a_supply_air_temperature_are_sized_with_0_degrees(tmp_path, arguments):
    # Their air flow is the load divided by the difference between the setpoint and the supply air temperature: with the
    # setpoints of the design day, it is not enough for those of the milder days. All the comfort standards alike, also
    # those whose outdoor metric the EMS calculates: the same loads as with the constant setpoints of the lower limit
    constant = {**CUSTOM, 'custom_slope': 0, 'custom_intercept': 0.31 * 10 + 17.8, 'custom_cooling_lower_limit': -90,
                'custom_cooling_upper_limit': 90, 'custom_heating_lower_limit': -90, 'custom_heating_upper_limit': 90}
    own = {**CUSTOM, **arguments}
    expected = _design_loads(tmp_path / 'constant', (1, 7), supply_air='supply air temperature', **constant)
    assert _design_loads(tmp_path / 'own', (1, 7), supply_air='supply air temperature',
                         **own) == pytest.approx(expected, rel=0.001 if arguments != dict(comfort_standard=2) else 0.05)


def test_the_order_of_the_design_days_does_not_change_the_size_of_the_systems(tmp_path):
    # The mean of a design day is not the one of the design day before it
    arguments = dict(months=(1, 7), comfort_standard=2, category=80, comfort_mode=3)
    assert _design_loads(tmp_path / 'first', winter_first=True, **arguments) == _design_loads(tmp_path / 'last',
                                                                                              **arguments)


def test_the_zones_of_imac_r_7drm_are_sized_with_setpoints(tmp_path):
    loads = _design_loads(tmp_path / 'imac', comfort_standard=9, category=80, comfort_mode=3, epw=EPW)
    assert all(load > 500 for load in loads.values())
    # 7782 W without the setpoints, and 4478 W with those of 0 degC outdoors
    assert loads['BLOCK1:ZONE2', 'Cooling'] == pytest.approx(3237, rel=0.05)


def test_the_monthly_means_keep_their_values_while_sizing():
    lines = om.zone_program_lines('Zone1', 30)
    condition = lines.index('elseif (CustAST_metric > 1) && (CustAST_metric <> 6)')
    assert lines[condition - 2:condition] == ['if SizingDone == 1', 'set SizingDone = 1']
    assert lines[condition + 1] == 'set Tout_metric = DesignDayMean'


def _running_means(erl, temperatures, environment, steps=2):
    """RMOT and PMOT in the timesteps of a day of a design day, with those of EnergyPlus in its sizing (0)."""
    found = []
    for step in range(24 * steps):
        hour, number = step // steps, step % steps + 1
        for name, value in (('RMOT', 0), ('PMOT', 0), ('Hour', hour), ('ZoneTimeStep', 1 / steps),
                            ('Minute', 60 * number / steps), ('CurrentEnvironment', environment),
                            ('OutT', temperatures[hour])):
            erl.set(name, value)
        erl.run(ddm.PROGRAM)
        found.append((erl.get('RMOT'), erl.get('PMOT')))
    return set(found)


def test_the_program_gives_the_mean_of_the_design_day_until_the_first_environment():
    erl = ErlProgramSet({ddm.PROGRAM: ddm.program_lines()}, global_variables=[*ddm.VARIABLES, 'RMOT', 'PMOT', 'OutT'])
    erl.strict = False  # A variable without a value is not an error while EnergyPlus sizes the zones
    winter, summer = [float(n % 4) for n in range(24)], [20.0 + n % 12 for n in range(24)]
    assert _running_means(erl, winter, 1) == {(0.0, 0.0)}  # The first timestep of the first day
    assert _running_means(erl, winter, 1) == {(1.5, 1.5)}
    assert _running_means(erl, summer, 2) == {(20.0, 20.0)}
    assert _running_means(erl, summer, 2) == {(25.5, 25.5)}
    # Several days of the weather file: the mean of the previous one
    assert _running_means(erl, [30.0] * 24, 2) == {(25.5, 25.5)}
    assert _running_means(erl, [30.0] * 24, 2) == {(30.0, 30.0)}
    # From the first environment on, those of EnergyPlus
    erl.set(ddm.SIZING_DONE, 1)
    assert _running_means(erl, summer, 1) == {(0.0, 0.0)}


def test_the_objects_are_the_first_ones_of_the_timestep_and_are_added_once():
    from accim.sim.ems.programs import get_program_lines

    idf = load_idf(SAMPLE_IDF)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
        modify_accis(idf, comfort_standard=9, category=80, comfort_mode=3)
    managers = [m.Name for m in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
                if m.EnergyPlus_Model_Calling_Point == 'BeginTimestepBeforePredictor']
    assert managers[:2] == [ddm.PROGRAM, om.PROGRAM]
    init = idf.getobject('EnergyManagementSystem:Program', 'InitASTvariables')
    assert get_program_lines(init)[0] == ddm.INIT_LINE

    def objects():
        return [[list(o.fieldvalues) for o in idf.idfobjects[f'EnergyManagementSystem:{kind}']]
                for kind in ('Program', 'ProgramCallingManager', 'GlobalVariable')]

    before = objects()
    ddm.add_design_day_mean(idf)
    assert objects() == before
    # A model of accim 1.0 or 1.1, which has none of them
    program = idf.getobject('EnergyManagementSystem:Program', ddm.PROGRAM)
    idf.removeidfobject(program)
    idf.removeidfobject(idf.getobject('EnergyManagementSystem:ProgramCallingManager', ddm.PROGRAM))
    del init.fieldvalues[2]
    ddm.add_design_day_mean(idf)
    assert get_program_lines(init)[0] == ddm.INIT_LINE
    assert get_program_lines(idf.getobject('EnergyManagementSystem:Program', ddm.PROGRAM)) == ddm.program_lines()
    assert [m.Name for m in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']][0] == ddm.PROGRAM
