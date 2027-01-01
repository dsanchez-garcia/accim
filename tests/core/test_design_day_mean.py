"""Tests of the mean outdoor temperature with which EnergyPlus sizes the HVAC systems
(:mod:`accim.sim.ems.design_day_mean`), and of the ventilation setpoint of the comfort mode 1, for the findings of the
review of 2026-12-29 (``notes/code-review-2026-12-22.md``): the EMS variables of the oldest versions of EnergyPlus, and
the models that the development of accim 1.2.0 wrote before both, which get the programs of this version.
"""
import lzma
import re
import warnings
from pathlib import Path

import pytest

from accim.sim.ems import design_day_mean as ddm
from accim.sim.ems import outdoor_metric as om
from accim.sim.ems import program_lines as pl
from accim.sim.ems import programs as pr
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.utils import get_setpoint_ems_programs

from .test_imac_r import EPW, SAMPLE_IDF, _output_idf, _programs, needs_idd

GOLDEN = Path(__file__).parent / 'golden_master' / 'golden'
ZONES = ['Block1_Zone1', 'Block1_Zone2']


def _modify(idf, **arguments):
    """modify_accis, and its warnings."""
    from accim.sim.accis import modify_accis

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, **arguments)
    return [str(warning.message) for warning in caught]


def test_the_programs_read_no_variable_that_energyplus_9_1_does_not_have():
    # TimeStepNum is a variable of the EMS since EnergyPlus 9.4. In 9.1 to 9.3, a condition with it is never true while
    # EnergyPlus sizes the systems (they had no setpoints), and stops it in the first timestep of the run period
    files = sorted(GOLDEN.glob('*.txt.xz'))
    assert len(files) > 30
    assert not [path.name for path in files if 'TIMESTEPNUM' in lzma.decompress(path.read_bytes()).decode().upper()]
    assert ddm.program_lines()[3] == 'if (Hour == 0) && (Minute < ((60*ZoneTimeStep)+0.5))'
    assert ddm.program_lines()[3] in om.building_program_lines(30)


@pytest.mark.parametrize('steps', [1, 4, 6, 60])
def test_the_first_timestep_of_the_day_with_any_timestep(steps):
    erl = ErlProgramSet({'Count': ['set Found = 0', f'if {ddm.FIRST_TIMESTEP}', 'set Found = 1', 'endif']},
                        global_variables=['Found'])
    erl.set('ZoneTimeStep', 1 / steps)
    found = []
    for hour in (0, 1, 23):
        for step in range(1, steps + 1):
            erl.set('Hour', hour)
            erl.set('Minute', 60 * step / steps)
            erl.run('Count')
            found.append(erl.get('Found'))
    assert found == [1] + [0] * (3 * steps - 1)


@needs_idd
def test_only_the_vrf_systems_with_the_temperature_difference_are_sized_with_the_design_days():
    # The air flow of the others is the load divided by the difference between the setpoint and the supply air
    # temperature, and the setpoint of the design day is one of the highest of the year (decided by the author)
    from accim.sim.accis import add_accis_to_idf, load_idf
    from accim.sim.ems.outdoor_metric import set_outdoor_metric_code

    def programs(idf, script_type, supply_air):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            add_accis_to_idf(idf, script_type=script_type, supply_air_temp_input_method=supply_air,
                             output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                             setpoint_type='temperature', verbose=False)
        return _programs(idf)[ddm.PROGRAM]

    of_the_design_days, others = ddm.program_lines(), ddm.program_lines(False)
    assert 'set RMOT = DesignDayMean' in of_the_design_days and others == [
        'if SizingDone == 1', 'set SizingDone = 1', 'else', 'set DesignDayMean = 0', 'endif']
    for script_type in ('vrf_ac', 'vrf_mm'):
        assert programs(load_idf(SAMPLE_IDF), script_type, 'supply air temperature') == others
        idf = load_idf(SAMPLE_IDF)
        assert programs(idf, script_type, 'temperature difference') == of_the_design_days
        assert ddm.sized_with_the_design_days(idf)
        # Other VRF systems in the same model: the program follows them, also with the programs of an outdoor metric
        assert programs(idf, script_type, 'supply air temperature') == others
        assert not ddm.sized_with_the_design_days(idf)
        set_outdoor_metric_code(idf, True)
        assert _programs(idf)[ddm.PROGRAM] == others
        assert programs(idf, script_type, 'temperature difference') == of_the_design_days
    # The existing HVAC systems, also if their Sizing:Zone objects have a temperature difference
    for unit in idf.idfobjects['AirConditioner:VariableRefrigerantFlow']:
        unit.Heat_Pump_Name = f'Own {unit.Heat_Pump_Name}'
    assert not ddm.sized_with_the_design_days(idf) and idf.idfobjects['Sizing:Zone']
    ddm.add_design_day_mean(idf)
    assert _programs(idf)[ddm.PROGRAM] == others


def test_the_programs_of_the_outdoor_metric_run_by_themselves():
    # Those of get_setpoint_ems_programs, with the Erl interpreter: InitOutdoorMetric tells that the systems have been
    # sized, so that SetOutdoorMetric_<zone> does not take the mean of the design day, which no program calculates here
    programs = {name.replace('<zone>', 'Z'): [line.replace('<zone>', 'Z') for line in lines]
                for name, lines in get_setpoint_ems_programs(9, 80, 3).items()}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    for name, value in (('RMOT', 15), ('PMOT', 20), ('OutT', 18), ('Hour', 0), ('Minute', 10), ('ZoneTimeStep', 1 / 6),
                        ('DayOfYear', 1), ('Month', 1), ('WarmupFlag', 0), ('CurrentTime', 1 / 6)):
        erl.set(name, value)
    for name in ('InitOutdoorMetric', 'SetOutdoorMetric', 'SetInputData_Z', 'SetOutdoorMetric_Z'):
        erl.run(name)
    assert erl.get('Tout_metric') == 20


# The models of the development of accim 1.2.0 until 2026-12-29 --------------------------------------------------------

def _of_the_development(idf):
    """A model as the development of accim 1.2.0 wrote it until 2026-12-29: without the mean of the design day (which
    was in the programs of the outdoor metric, with other variables) nor the hours of SetVST."""
    program = {str(own.Name): own for own in idf.idfobjects['EnergyManagementSystem:Program']}
    init = program['InitASTvariables']
    pr.set_program_lines(init, [line for line in pr.get_program_lines(init) if line != ddm.INIT_LINE])
    if 'SetVST' in program and pl.VST_WITHOUT_COOLING in pr.get_program_lines(program['SetVST']):
        pr.set_program_lines(program['SetVST'], pl.without_hours_without_cooling(
            pr.get_program_lines(program['SetVST'])))
    if om.PROGRAM in program:
        lines = ['if OutdoorStarted == 1', 'set OutdoorStarted = 1', 'else', 'set OutdoorDesignDay = OutT', 'endif']
        pr.set_program_lines(program[om.PROGRAM], lines + pr.get_program_lines(program[om.PROGRAM]))
    idf.removeidfobject(program[ddm.PROGRAM])
    [manager] = [own for own in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
                 if own.Name == ddm.PROGRAM]
    idf.removeidfobject(manager)
    for own in list(idf.idfobjects['EnergyManagementSystem:GlobalVariable']):
        for number, name in enumerate(own.fieldvalues[1:], start=1):
            if name in ddm.VARIABLES:
                own[f'Erl_Variable_{number}_Name'] = f'Former_{name}'
    return idf


def _not_global(idf):
    """The variables that several EMS programs of a model have and no object declares: each program has its own."""
    declared = set()
    for object_type in ('Sensor', 'Actuator', 'InternalVariable'):
        declared |= {str(own.Name).upper() for own in idf.idfobjects[f'EnergyManagementSystem:{object_type}']}
    for own in idf.idfobjects['EnergyManagementSystem:GlobalVariable']:
        declared |= {str(name).upper() for name in own.fieldvalues[1:]}
    names = [name.upper() for own in variables_in_programs(_programs(idf)).values() for name in set(own)]
    return {name for name in names if names.count(name) > 1} - declared


def _managers(idf):
    return [str(own.Name) for own in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']]


@needs_idd
@pytest.mark.parametrize('hvac', ['vrf_ac', 'vrf_mm'])
def test_the_accis_again_on_a_model_of_the_development(tmp_path, monkeypatch, hvac):
    # InitASTvariables stayed without its line, so EnergyPlus stopped in the first timestep of the run period
    from accim.sim.accis import add_accis_to_idf, load_idf

    mixed = dict(hvac_mode=[2], ventilation_control=[0]) if hvac == 'vrf_mm' else dict(hvac_mode=[0])
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        idf = load_idf(_output_idf(tmp_path / 'model', monkeypatch, (4, 17), (4, 21), 'timestep', script_type=hvac,
                                   comfort_standard=[2], category=[80], comfort_mode=[3], **mixed))
        expected, not_global = _programs(idf), _not_global(idf)
        _of_the_development(idf)
        assert ddm.INIT_LINE not in _programs(idf)['InitASTvariables']
        add_accis_to_idf(idf, script_type=hvac, supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    programs = _programs(idf)
    assert programs['InitASTvariables'][0] == ddm.INIT_LINE
    assert programs[ddm.PROGRAM] == expected[ddm.PROGRAM] and _managers(idf)[0] == ddm.PROGRAM
    assert _not_global(idf) == not_global
    # A second call changes nothing
    before = [len(_managers(idf)), programs]
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type=hvac, supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    assert [len(_managers(idf)), _programs(idf)] == before


@needs_idd
def test_another_category_in_a_model_of_the_development_with_an_outdoor_metric(tmp_path, monkeypatch):
    # The programs of the outdoor metric stayed, with variables that were not global any more
    from accim.sim.accis import load_idf

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        idf = load_idf(_output_idf(tmp_path / 'model', monkeypatch, (4, 17), (4, 21), 'timestep', comfort_standard=[9],
                                   category=[80], comfort_mode=[3], epw=EPW))
    kept, not_global = _programs(idf)[om.PROGRAM], _not_global(idf)
    assert not _modify(idf, category=90) and _programs(idf)[om.PROGRAM] == kept
    _of_the_development(idf)
    [message] = _modify(idf, category=80)
    assert 'begins with the running mean of ASHRAE 55 that EnergyPlus calculates' in message
    assert _programs(idf)[om.PROGRAM] == om.building_program_lines(30)
    assert _not_global(idf) <= not_global and _managers(idf)[0] == ddm.PROGRAM
    # With the weather file, its values again
    _modify(_of_the_development(idf), category=80, epw=EPW)
    assert _programs(idf)[om.PROGRAM] == kept and _not_global(idf) == not_global


@needs_idd
def test_the_ventilation_setpoint_of_a_model_of_the_development(tmp_path, monkeypatch):
    # SetVST stayed as it was: without the branch of the outdoor metric of the custom model, for instance, so that it
    # compared PMOT with the limits of a zone that reads RMOT
    from accim.sim.accis import load_idf

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        idf = load_idf(_output_idf(tmp_path / 'model', monkeypatch, (4, 17), (4, 21), 'timestep', script_type='vrf_mm',
                                   hvac_mode=[2], ventilation_control=[0], comfort_standard=[2], category=[80],
                                   comfort_mode=[1]))
    expected = _programs(idf)['SetVST']
    assert pl.VST_WITHOUT_COOLING in expected
    _of_the_development(idf)
    assert pl.VST_WITHOUT_COOLING not in _programs(idf)['SetVST']
    assert pr.standards_with_other_ventilation_setpoint(idf, {1: [1], 2: [1, 3], 7: [1]}) == {1, 2}
    assert pr.standards_with_other_ventilation_setpoint(idf, {1: [0, 2, 3], 2: [3], 7: [1]}) == set()
    # The code of another comfort standard: that of the other zone too, whose windows open at other hours
    [message] = _modify(idf, zone_arguments={'Block1:Zone2': {'comfort_standard': 1, 'category': 2, 'comfort_mode': 3}})
    assert 'The ventilation setpoint of the zones of INT ASHRAE55 (2) is not the same either' in message
    assert re.search(r'with the comfort mode 1 out of the limits, 22.5 °C from 7 to 15 h', message)
    assert _programs(idf)['SetVST'] == expected
    assert pr.standards_with_other_ventilation_setpoint(idf, {1: [1], 2: [1, 3]}) == set()


def _of_accim_1_1(idf):
    """A model of mixed mode with the ventilation setpoint and the hour counters of accim 1.0 and 1.1."""
    for own in idf.idfobjects['EnergyManagementSystem:Program']:
        lines = None
        if own.Name == 'SetVST':
            lines = pl.SET_VST_OF_EARLIER_VERSIONS
        elif str(own.Name).startswith('CountHours_'):
            # IND IMAC R 30DRM (10) read RMOT there, as INT EN16798 (1)
            lines = pl.format_lines(['if (ComfStand == 1) || (ComfStand == 10)', *pl.COUNT_HOURS[1:]],
                                    zone=own.Name[len('CountHours_'):])
        if lines is not None:
            pr.set_program_lines(own, list(lines))
    return idf


def _ventilation_setpoint(lines, rmot, pmot):
    """That of the custom model of the test, with its outdoor metric, RMOT, within the limits of 10 and 33.5 degC."""
    erl = ErlProgramSet({'SetVST': lines},
                        global_variables=set().union(*variables_in_programs({'SetVST': lines}).values()))
    for name, value in (('ComfStand', 99), ('ComfMod', 3), ('VentCtrl', 0), ('RMOT', rmot), ('PMOT', pmot),
                        ('Tout_metric', rmot), ('AHSTall', 10), ('ACSTaul', 33.5), ('ComfTemp', 0.31 * rmot + 17.8),
                        ('roundedACST', 28), ('roundedAHST', 20), ('VSToffset', 0), ('CurrentTime', 12),
                        ('MinOToffset', 50)):
        erl.set(name, value)
    erl.run('SetVST')
    return erl.get('VST')


@needs_idd
@pytest.mark.parametrize('version', ['the development', 'accim 1.1', 'this version'])
def test_the_outdoor_metric_of_the_custom_model_in_a_model_of_an_earlier_version(version):
    # In the models with the code of all the comfort standards (those of add_accis_to_idf), the code of the outdoor
    # metric did not reach the programs of the earlier versions: SetVST compared PMOT with the limits of the custom
    # model, and so did the hour counters of those of accim 1.0 and 1.1
    from accim.sim.accis import add_accis_to_idf, load_idf

    custom = dict(comfort_standard=99, category=80, comfort_mode=3, custom_slope=0.31, custom_intercept=17.8,
                  custom_cooling_offset=3.5, custom_heating_offset=-3.5, custom_cooling_upper_limit=33.5,
                  custom_cooling_lower_limit=10, custom_heating_upper_limit=33.5, custom_heating_lower_limit=10)
    idf = load_idf(SAMPLE_IDF)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    if version != 'this version':
        {'the development': _of_the_development, 'accim 1.1': _of_accim_1_1}[version](idf)
    before = _programs(idf)
    assert _ventilation_setpoint(before['SetVST'], 28, 5) == 24
    _modify(idf, ventilation_control=0, custom_outdoor_metric='rmot', **custom)
    programs = _programs(idf)
    assert _ventilation_setpoint(programs['SetVST'], 28, 5) == pytest.approx(26.48)
    assert _ventilation_setpoint(programs['SetVST'], 5, 28) == 24
    changed = ['SetVST'] + [f'CountHours_{zone}' for zone in ZONES]
    for name in changed:
        # Only a branch more: the other comfort standards keep what the version of the model does
        start = programs[name].index('elseif ComfStand == 99')
        more = len(programs[name]) - len(before[name])
        assert programs[name][start + 1] == 'if (Tout_metric >= AHSTall) && (Tout_metric <= ACSTaul)', name
        assert programs[name][:start] + programs[name][start + more:] == before[name], name
    # And back
    _modify(idf, custom_outdoor_metric='pmot')
    assert {name: _programs(idf)[name] for name in changed} == {name: before[name] for name in changed}


@needs_idd
def test_the_runs_of_a_study_on_a_model_of_the_development_are_sized_alike(tmp_path, monkeypatch):
    # In a parametric study on a model without the mean of the design day (as those of accim 1.0 and 1.1 are), the runs
    # whose outdoor mean the EMS calculates got its program with the code of their mean, and the others did not: the
    # systems of comfort standard 9 were sized with the design day, and those of 2, of the same study, with 0 degC
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis
    from accim.sim.accis import load_idf

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        path = _output_idf(tmp_path / 'model', monkeypatch, (4, 17), (4, 21), 'timestep', comfort_standard=[2],
                           category=[80], comfort_mode=[3])

    def run(function, value, idf):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            function(idf, value)
        programs = _programs(idf)
        assert programs[ddm.PROGRAM] == ddm.program_lines() and programs['InitASTvariables'][0] == ddm.INIT_LINE
        assert _managers(idf)[0] == ddm.PROGRAM and _managers(idf).count(ddm.PROGRAM) == 1
        return sum('EnergyPlus sizes the HVAC systems of the runs of this parameter' in str(warning.message)
                   for warning in caught)

    runs = [(param_accis.modify_ComfStand, 2), (param_accis.modify_ComfStand, 1), (param_accis.modify_ComfStand, 9),
            (param_accis.modify_CustAST_metric, 'pmot'), (param_accis.modify_CustAST_metric, 'rmot')]
    for function, value in runs:
        assert run(function, value, _of_the_development(load_idf(path))) == 1
        # A model of this version has it, so there is nothing to say
        assert run(function, value, load_idf(path)) == 0
