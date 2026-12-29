"""Tests for modify_accis (modifyAccis in accim 0.x), which sets the arguments of the ACCIS of an IDF object.

- accim.sim.accis_single_idf_funcs.modifyAccis (used by AccimPredefModelsParamSim) trimmed SetAST
  to len(obj) > 3, that is, to its first line, so it deleted 'set m' and 'set n' and left
  'run SetAST_Master' in line 2, where the parametric setter of m then wrote over it.
- The method modifyAccis of accim.sim.accis_single_idf.addAccis trimmed SetAST to 16 lines,
  so a second call kept lines of the comfort model of the first one.

Since accim 1.0.0, each zone has all its arguments (also SetpointAcc, m and n, which were in SetAST) in its
program SetInputData_<zone>, and SetAST only runs SetAST_Master, which runs the subprograms of the comfort standard
and comfort mode of the zone, so the parametric setters that change them later work. The models of earlier versions
keep their programs (one SetInputData for all the zones), which modify_accis still sets.
"""
import shutil
from pathlib import Path

import pytest

from accim.energyplus import idd_path
from accim.sim import accis, accis_single_idf, accis_single_idf_funcs
from accim.sim.ems.inputs import input_programs, input_values, read_inputs, set_inputs
from accim.sim.ems.setast import get_setpoint_lines, subprograms
from accim.sim.ems.programs import indent_lines, set_program_lines

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
              / 'OSM_TestResidentialUnit_v01_onlygeometry_SchNatVent_v2520.idf')
# An output IDF of accim 0.x (before SetAST_Master), with one program SetInputData for all the zones
LEGACY_IDF = next((REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'runEp').glob('TestModel_V2510*.idf'), None)
IDD_25_2 = Path(idd_path('25.2'))

ADD_ACCIS_ARGS = dict(
    script_type='vrf_mm',
    supply_air_temp_input_method='temperature difference',
    output_type='simplified',
    output_frequencies=['hourly'],
    keep_existing_outputs=True,
    setpoint_type='temperature',
    verbose=False,
)
# The names of accim 0.x, which the deprecated functions accept
LEGACY_ADD_ACCIS_ARGS = dict(
    ScriptType='vrf_mm',
    SupplyAirTempInputMethod='temperature difference',
    Output_type='simplified',
    Output_freqs=['hourly'],
    Output_keep_existing=True,
    TempCtrl='temperature',
    verboseMode=False,
)

pytestmark = pytest.mark.skipif(not (IDD_25_2.exists() and SAMPLE_IDF.exists()),
                                reason='needs EnergyPlus 25.2 and the sample IDF of the repository')


@pytest.fixture
def building(tmp_path):
    from ._optional import read_model

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    return read_model(str(tmp_path / 'model.idf'))


def _program_lines(building, name):
    program = [p for p in building.idfobjects['EnergyManagementSystem:Program'] if p.Name == name][0]
    return list(program.obj[2:])


def _setast_lines(building):
    return _program_lines(building, 'SetAST')


def _zone_inputs(building):
    """The inputs of each zone, {zone: {EMS variable: value}}."""
    return {zone: read_inputs(program) for zone, program in input_programs(building).items()}


def _param_accis():
    """The setters of the parametric module, which needs besos: the test is skipped without it."""
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis

    return param_accis


def test_modify_accis_sets_m_and_n_in_the_inputs_of_each_zone(building):
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)

    accis.modify_accis(building, comfort_standard=99, comfort_mode=3, category=80, hvac_mode=2, ventilation_control=0, custom_slope=0.3,
                       custom_intercept=18)
    assert _setast_lines(building) == ['run SetAST_Master']
    inputs = _zone_inputs(building)
    assert len(inputs) == 2
    assert {(i['SetpointAcc'], i['m'], i['n']) for i in inputs.values()} == {(10000, 0.3, 18)}

    # The parametric setters of m and n set them in all the zones
    param_accis = _param_accis()
    param_accis.modify_CustAST_m(building, 0.25)
    param_accis.modify_CustAST_n(building, 17.5)
    assert {(i['m'], i['n']) for i in _zone_inputs(building).values()} == {(0.25, 17.5)}
    assert _setast_lines(building) == ['run SetAST_Master']
    # With an accuracy of 0, EnergyPlus stops: the EMS divides by it (refused since 2026-12-29)
    param_accis.modify_SetpointAcc(building, 2)
    for value, message in ((0, 'greater than 0, not 0'), ('high', "not 'high'")):
        with pytest.raises(ValueError, match=f'setpoint_accuracy must be a number.*{message}'):
            param_accis.modify_SetpointAcc(building, value)
    assert {i['SetpointAcc'] for i in _zone_inputs(building).values()} == {2}


def test_modify_accis_sets_the_input_data_and_none_keeps_it(building):
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)

    accis.modify_accis(building, comfort_standard=2, category=80, comfort_mode=3, hvac_mode=2, ventilation_control=1,
                       cooling_season_start='01/06', cooling_season_end=250, setpoint_tolerance=0.2)
    for zone in input_programs(building):
        assert _program_lines(building, f'SetInputData_{zone}') == [
            'set ComfStand = 2', 'set CAT = 80', 'set ComfMod = 3', 'set HVACmode = 2', 'set VentCtrl = 1',
            'set VSToffset = 0', 'set MinOToffset = 50', 'set MaxWindSpeed = 50', 'set ACSTtol = -0.2',
            'set AHSTtol = 0.2', 'set CoolSeasonStart = 152', 'set CoolSeasonEnd = 250', 'set CATcoolOffset = 0',
            'set CATheatOffset = 0', 'set SetpointAcc = 10000', 'set m = 0', 'set n = 0', 'set CustAST_ACSToffset = 0',
            'set CustAST_AHSToffset = 0', 'set CustAST_ACSTaul = 0', 'set CustAST_ACSTall = 0',
            'set CustAST_AHSTaul = 0', 'set CustAST_AHSTall = 0',
            # The static setpoints of JPN Aqilah 2025, which every zone of a model with its EMS code has (finding A24
            # of the self-audit of 2026-11-11); the other comfort standards ignore them
            'set StaticAHST = 20.0', 'set StaticACST = 28.0', 'set MaxTempDiffVOF = 6',
            'set MinTempDiffVOF = 1', 'set MultiplierVOF = 0.25']

    accis.modify_accis(building, comfort_standard=1, category=2)
    for zone in input_programs(building):
        assert _program_lines(building, f'SetInputData_{zone}')[:5] == [
            'set ComfStand = 1', 'set CAT = 2', 'set ComfMod = 3', 'set HVACmode = 2', 'set VentCtrl = 1']


def test_modify_accis_keeps_all_the_arguments_that_are_not_given(building):
    # Finding ROB-15 of the review of 2026-12-22: the arguments not given went back to their defaults in every call
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)
    given = dict(comfort_standard=99, category=80, comfort_mode=3, hvac_mode=2, ventilation_control=0,
                 category_cooling_offset=0.5, category_heating_offset=-0.4, setpoint_accuracy=2, custom_slope=0.31,
                 custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.4,
                 custom_cooling_upper_limit=33, custom_cooling_lower_limit=11, custom_heating_upper_limit=32,
                 custom_heating_lower_limit=12, cooling_season_start=100, cooling_season_end=200,
                 opening_factor_max_temp_diff=8, opening_factor_min_temp_diff=2, min_opening_factor=0.4,
                 ventilation_setpoint_offset=1, min_outdoor_temp_offset=20, max_wind_speed=9, setpoint_tolerance=0.3)
    accis.modify_accis(building, **given)
    before = _zone_inputs(building)
    assert {values['MaxWindSpeed'] for values in before.values()} == {9}

    accis.modify_accis(building)
    assert _zone_inputs(building) == before
    accis.modify_accis(building, max_wind_speed=5)
    assert _zone_inputs(building) == {zone: {**values, 'MaxWindSpeed': 5} for zone, values in before.items()}


def test_modify_accis_keeps_the_values_given_that_are_those_of_a_new_model(building):
    from accim.sim.ems.inputs import INPUT_VARIABLES
    from accim.sim.generation import NO_VENTILATION

    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)
    # On purpose, the values that the inputs have after add_accis_to_idf
    optional = ('static_heating_setpoint', 'static_cooling_setpoint', 'custom_outdoor_metric', 'custom_alpha',
                'custom_days')
    given = {item.argument: abs(item.default) if item.argument == 'setpoint_tolerance' else item.default
             for item in INPUT_VARIABLES if item.default is not None and item.argument not in optional}
    accis.modify_accis(building, **given)
    before = _zone_inputs(building)
    accis.modify_accis(building, category=2)
    assert _zone_inputs(building) == {zone: {**values, 'CAT': 2} for zone, values in before.items()}
    assert {(values['AHSTtol'], values['MinOToffset'], values['m']) for values in before.values()} == {(0.25, 7, 0.31)}

    # And those of the ventilation of the output IDFs without it
    accis.modify_accis(building, hvac_mode=0, setpoint_tolerance=0.2, **NO_VENTILATION)
    accis.modify_accis(building, hvac_mode=2)
    assert {(values['MinOToffset'], values['MaxWindSpeed']) for values in _zone_inputs(building).values()} == {(7, 6)}


def test_only_the_zones_that_need_it_get_the_mark_of_their_values(building):
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)
    accis.modify_accis(building, comfort_standard=2, category=80, comfort_mode=3, setpoint_tolerance=0.25)
    accis.modify_accis(building, hvac_mode=0)
    assert not [values for values in _zone_inputs(building).values() if 'InputsGiven' in values]


def test_modify_accis_checks_the_combination_that_results(building):
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)
    accis.modify_accis(building, comfort_standard=2, category=80, comfort_mode=3, hvac_mode=2, ventilation_control=2)
    before = _zone_inputs(building)
    with pytest.raises(ValueError, match=r'category 80 is not a category of comfort_standard 1 .*It keeps category=80, '
                                         r'comfort_mode=3'):
        accis.modify_accis(building, comfort_standard=1)
    with pytest.raises(ValueError, match=r'category 2 is not a category of comfort_standard 2 \(valid: \[80, 90\]\)'):
        accis.modify_accis(building, category=2)
    with pytest.raises(ValueError, match='has no setpoints with comfort_mode 7'):
        accis.modify_accis(building, comfort_mode=7)
    with pytest.raises(ValueError, match='ventilation_control 2 is not valid with hvac_mode 1'):
        accis.modify_accis(building, hvac_mode=1)
    with pytest.raises(ValueError, match='The zone Floor_2_Residential_Living_Occupants would have'):
        accis.modify_accis(building, zone_arguments={'Floor_2_Zone': {'comfort_standard': 1}})
    assert _zone_inputs(building) == before
    # Category 0 of EN 16798-1, which no program has a branch for: accim took it, and EnergyPlus stopped (2026-12-29)
    with pytest.raises(ValueError, match=r'category 0 is not a category of comfort_standard 1 \(valid: \[1, 2, 3\]\)'):
        accis.modify_accis(building, comfort_standard=1, category=0, hvac_mode=2)
    # Limits of the outdoor air with which no window would open
    with pytest.raises(ValueError, match=r"max_wind_speed must be 0 or more \(zone '.*'\), not -1"):
        accis.modify_accis(building, max_wind_speed=-1)
    assert _zone_inputs(building) == before


def test_modify_accis_checks_the_numbers_before_anything_changes(building):
    """It wrote them as they were given, and EnergyPlus stopped."""
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)
    accis.modify_accis(building, comfort_standard=2, category=80, comfort_mode=3, hvac_mode=2,
                       opening_factor_max_temp_diff=5, opening_factor_min_temp_diff=2)
    before = _zone_inputs(building)
    zone = next(iter(before))
    for arguments, message in [
        (dict(max_wind_speed=[50]), r'max_wind_speed must be a number, not \[50\]\.'),
        (dict(custom_slope='steep'), "custom_slope must be a number, not 'steep'"),
        (dict(category=[80]), r'category must be a number, not \[80\]'),
        (dict(min_opening_factor=[0]), r'min_opening_factor must be a number, not \[0\]'),
        (dict(setpoint_accuracy=0), 'setpoint_accuracy must be a number greater than 0, not 0'),
        (dict(zone_arguments={zone: dict(min_opening_factor='wide')}),
         rf"min_opening_factor must be a number \(zone '{zone}'\), not 'wide'"),
        (dict(min_opening_factor=-0.1), r'min_opening_factor must be between 0 and 1 .*, not -0\.1'),
        # With the difference that the zones have for the other one
        (dict(opening_factor_max_temp_diff=2), r'\(2\) must be above opening_factor_min_temp_diff \(2\)'),
        (dict(zone_arguments={zone: dict(opening_factor_min_temp_diff=7)}),
         rf"\(5\) must be above opening_factor_min_temp_diff \(7\) \(zone '{zone}'\)"),
    ]:
        with pytest.raises(ValueError, match=message):
            accis.modify_accis(building, hvac_mode=1, ventilation_control=0, **arguments)
        assert _zone_inputs(building) == before
    accis.modify_accis(building, opening_factor_max_temp_diff=1, opening_factor_min_temp_diff=0, min_opening_factor=0)
    assert all((values['MaxTempDiffVOF'], values['MinTempDiffVOF'], values['MultiplierVOF']) == (1, 0, 0)
               for values in _zone_inputs(building).values())
    # The text of a number is the number: two of these were a TypeError
    accis.modify_accis(building, setpoint_accuracy='100', setpoint_tolerance='0.25', max_wind_speed='30',
                       zone_arguments={zone: dict(setpoint_tolerance='0.5')})
    for name, values in _zone_inputs(building).items():
        tolerance = 0.5 if name == zone else 0.25
        assert (values['SetpointAcc'], values['MaxWindSpeed'], values['AHSTtol'], values['ACSTtol']) == (
            100, 30, tolerance, -tolerance)


def test_modify_accis_gives_the_ventilation_arguments_to_a_zone_without_ventilation(building):
    from accim.sim.generation import NO_VENTILATION

    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)
    accis.modify_accis(building, comfort_standard=2, category=80, comfort_mode=3, hvac_mode=0, setpoint_tolerance=0.2)
    # As the output IDFs of AddAccis with HVACmode 0, whose values nobody has given
    for program in input_programs(building).values():
        set_inputs(program, input_values(NO_VENTILATION))
    accis.modify_accis(building, hvac_mode=2)
    for values in _zone_inputs(building).values():
        assert [values[name] for name in ('HVACmode', 'MinOToffset', 'MaxWindSpeed', 'AHSTtol')] == [2, 50, 50, 0.2]


def test_parametric_setters_set_the_inputs_of_all_the_zones(building):
    param_accis = _param_accis()
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)

    param_accis.modify_ComfStand(building, 2)
    param_accis.modify_CAT(building, 90)
    param_accis.modify_ASTtol(building, 0.3)
    param_accis.modify_CoolSeasonStart(building, '01/06')
    param_accis.modify_CustAST_ASToffset(building, 2.5)
    param_accis.modify_MultiplierVOF(building, 0.5)

    for inputs in _zone_inputs(building).values():
        assert (inputs['ComfStand'], inputs['CAT'], inputs['ACSTtol'], inputs['AHSTtol']) == (2, 90, -0.3, 0.3)
        assert (inputs['CoolSeasonStart'], inputs['CustAST_ACSToffset'], inputs['CustAST_AHSToffset']) == \
               (152, 2.5, -2.5)
        assert inputs['MultiplierVOF'] == 0.5
    assert param_accis.get_custom_model_arguments(building) == {
        'custom_slope': 0.31, 'custom_intercept': 17.8, 'custom_cooling_offset': 2.5, 'custom_heating_offset': -2.5,
        'custom_cooling_upper_limit': 33.5, 'custom_cooling_lower_limit': 10, 'custom_heating_upper_limit': 33.5,
        'custom_heating_lower_limit': 10}


def test_parametric_setters_need_the_inputs_of_the_model(tmp_path):
    from ._optional import read_model

    param_accis = _param_accis()
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    building = read_model(str(tmp_path / 'model.idf'))
    accis.add_accis_to_idf(building, **dict(ADD_ACCIS_ARGS, script_type='vrf_ac'))

    # The models without natural ventilation have no inputs of the venting opening factor
    with pytest.raises(ValueError, match='no inputs'):
        param_accis.modify_MultiplierVOF(building, 0.5)


def test_modify_accis_needs_the_accis(building):
    with pytest.raises(ValueError, match='Add the ACCIS first'):
        accis.modify_accis(building, comfort_standard=1)


@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_modify_accis_updates_the_subprograms_of_esp_cte_and_int_iso7730_of_earlier_versions(tmp_path):
    # In the models of accim 0.x, these subprograms only set the setpoints if ComfMod is 0, so the parametric
    # models (ComfMod 3) with ComfStand 0 or 22 stopped EnergyPlus. The model of accim 0.x of the repository is
    # older than SetAST_Master, which modify_accis adds with the subprograms of this version, so they are
    # replaced with those of accim 0.8 first.
    from ._optional import read_model

    shutil.copy(LEGACY_IDF, tmp_path / 'legacy.idf')
    building = read_model(str(tmp_path / 'legacy.idf'))
    accis.modify_accis(building, comfort_standard=1, category=3, comfort_mode=3, hvac_mode=2, ventilation_control=0)
    programs = {p.Name: p for p in building.idfobjects['EnergyManagementSystem:Program']}
    for name, comfort_standard in [('SetAST_CS0_0', 0), ('SetAST_CS22_0', 22)]:
        set_program_lines(programs[name], [f'! {name}', 'if (ComfMod == 0)',
                                           *get_setpoint_lines(comfort_standard, 0), 'endif'])
    others = {name: _program_lines(building, name) for name in ['SetAST_Master', 'SetAST_CS1_0', 'SetAST_CS13_0']}

    with pytest.raises(ValueError, match='The model would have arguments that are not valid: category 3'):
        accis.modify_accis(building, comfort_standard=2)
    with pytest.raises(ValueError, match=r'min_opening_factor must be a number, not \[0\]'):
        accis.modify_accis(building, min_opening_factor=[0])
    with pytest.raises(ValueError, match=r'\(0\) must be above opening_factor_min_temp_diff'):
        accis.modify_accis(building, opening_factor_max_temp_diff=0)
    # The arguments that are not given keep their values (finding ROB-15 of the review of 2026-12-22)
    accis.modify_accis(building, custom_slope=0.3, custom_intercept=18, custom_cooling_offset=3.5,
                       custom_cooling_upper_limit=33, max_wind_speed=9, setpoint_accuracy=2, min_opening_factor=0.4)
    kept = ['SetComfTemp', 'SetAppLimits', 'ApplyCAT', 'SetAST', 'SetVOFinputData']
    before = {name: _program_lines(building, name) for name in kept}
    assert 'set ComfTemp = PMOT*0.3+18' in [line.strip() for line in before['SetComfTemp']]
    assert 'set ACSToffset = 3.5 + 0' in [line.strip() for line in before['ApplyCAT']]
    accis.modify_accis(building, category_cooling_offset=1)
    assert 'set ACSToffset = 3.5 + 1' in [line.strip() for line in _program_lines(building, 'ApplyCAT')]
    accis.modify_accis(building, category_cooling_offset=0)

    accis.modify_accis(building, comfort_standard=0, comfort_mode=3)
    assert {name: _program_lines(building, name) for name in kept} == before
    assert 'set MaxWindSpeed = 9' in _program_lines(building, 'SetInputData')

    for name, lines in subprograms([0, 22]).items():
        assert _program_lines(building, name) == indent_lines(lines)
        assert not any('ComfMod ==' in line for line in lines)
    assert {name: _program_lines(building, name) for name in others} == others
    assert _program_lines(building, 'SetInputData')[:3] == ['set ComfStand = 0', 'set CAT = 3', 'set ComfMod = 3']


def test_add_accis_to_idf_controls_the_scheduled_ventilation(building):
    # The model ventilates through ZoneVentilation objects, without AirflowNetwork. In mixed mode, the programs
    # of the windows actuate a schedule Vent_Sch_<zone> of each one, as AddAccis does (in accim 0.x, the
    # in-memory functions, which the parametric module uses, left the ventilation uncontrolled)
    accis.add_accis_to_idf(building, **ADD_ACCIS_ARGS)

    ventilation = building.idfobjects['ZoneVentilation:WindandStackOpenArea']
    assert ventilation
    schedules = {s.Name for s in building.idfobjects['Schedule:Constant']}
    actuated = {a.Actuated_Component_Unique_Name for a in building.idfobjects['EnergyManagementSystem:Actuator']}
    programs = {p.Name for p in building.idfobjects['EnergyManagementSystem:Program']}
    for vent in ventilation:
        zone = vent.Zone_or_Space_Name
        assert vent.Opening_Area_Fraction_Schedule_Name == f'Vent_Sch_{zone}'
        assert f'Vent_Sch_{zone}' in schedules
        assert f'Vent_Sch_{zone}' in actuated
        assert f'SetWindowOperation_{zone}_Win'.replace(':', '_') in programs


def test_deprecated_modifyaccis_sets_m_and_n(building):
    with pytest.warns(DeprecationWarning, match='addAccis is deprecated'):
        accis_single_idf_funcs.addAccis(idf=building, **LEGACY_ADD_ACCIS_ARGS)

    with pytest.warns(DeprecationWarning, match='modifyAccis is deprecated'):
        accis_single_idf_funcs.modifyAccis(idf=building, ComfStand=99, ComfMod=3, CAT=80, HVACmode=2, VentCtrl=0,
                                           CustAST_m=0.3, CustAST_n=18)
    assert _setast_lines(building) == ['run SetAST_Master']
    assert {(i['m'], i['n']) for i in _zone_inputs(building).values()} == {(0.3, 18)}


def test_deprecated_class_sets_the_arguments_of_all_the_zones(building):
    # In accim 0.x, the method modifyAccis of the deprecated class also appended the lines of the comfort model to
    # SetAST; now each zone runs SetAST with its own arguments
    with pytest.warns(DeprecationWarning, match='addAccis is deprecated'):
        job = accis_single_idf.addAccis(idf=building, **LEGACY_ADD_ACCIS_ARGS)

    job.modifyAccis(ComfStand=2, CAT=80, ComfMod=0, HVACmode=2, VentCtrl=0)
    job.modifyAccis(ComfStand=2, CAT=80, ComfMod=3, HVACmode=2, VentCtrl=0)

    assert _setast_lines(building) == ['run SetAST_Master']
    assert job.occupied_zones and job.windows_and_doors
    # The EMS programs, as attributes of the object
    assert list(job.SetAST.obj[2:]) == ['run SetAST_Master']
    assert job.SetInputData is None and job.SetVOFinputData is None
    assert len(job.zone_input_programs) == len(job.occupied_zones) == 2
    for program in job.zone_input_programs.values():
        assert program.Program_Line_1 == 'set ComfStand = 2' and program.Program_Line_3 == 'set ComfMod = 3'
