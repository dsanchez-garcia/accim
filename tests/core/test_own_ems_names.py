"""Tests of the names that the EMS objects of a model cannot share with those of accim
(:mod:`accim.sim.ems.own_names`, since 2026-12-29): a model that has them is refused before it changes, with a message
that names them, and the others are not (nor those that accim made, on which its functions can be called again).

The first tests need no EnergyPlus (stand-in models with the EMS objects that the module reads), so they also run in the
workflow of GitHub; the next ones compare the models with what accim writes in them, which needs the IDD, and the last
ones simulate what the docstring of the module says."""
import collections
import csv
import re
import subprocess
import types
import warnings

import pytest

from accim.sim.ems import own_names as on

from ._golden import decompress
from ._mixed_mode import REPO
from .golden_master import runner
from .test_comfort_hooks import EPW, IDD_25_1, SAMPLE_IDF, needs_idd
from .test_previous_accis import LEFT_OUT, _add

SENSOR = 'EnergyManagementSystem:Sensor'
ACTUATOR = 'EnergyManagementSystem:Actuator'
INTERNAL = 'EnergyManagementSystem:InternalVariable'
GLOBAL = 'EnergyManagementSystem:GlobalVariable'
PROGRAM = 'EnergyManagementSystem:Program'
SUBROUTINE = 'EnergyManagementSystem:Subroutine'
MANAGER = 'EnergyManagementSystem:ProgramCallingManager'
OUTPUT = 'EnergyManagementSystem:OutputVariable'
OUTPUT_FIELDS = ('Name', 'EMS_Variable_Name', 'Type_of_Data_in_Variable', 'Update_Frequency',
                 'EMS_Program_or_Subroutine_Name', 'Units')
CALLING_POINT = 'BeginTimestepBeforePredictor'
#: The weather, by the names of its EMS sensors in the tests
WET_BULB = ('Environment', 'Site Outdoor Air Wetbulb Temperature')
DRY_BULB = ('Environment', 'Site Outdoor Air Drybulb Temperature')
WIND = ('Environment', 'Site Wind Speed')
OPENING = ('AirFlow Network Window/Door Opening', 'Venting Opening Factor')
MESSAGE = 'The model has EMS objects of its own with the names of those of accim: '


def _mine(*lines, name='Mine'):
    """An EMS program of the model and its calling manager."""
    return [(PROGRAM, name, *lines), (MANAGER, 'My manager', CALLING_POINT, name)]


# ----------------------------------------------------------------------------------------------------------
# Without a model of eppy
# ----------------------------------------------------------------------------------------------------------

def _ems(*objects):
    """The EMS objects of a stand-in model, ``(type, field, field...)``."""
    found = collections.defaultdict(list)
    for object_type, *fields in objects:
        obj = types.SimpleNamespace(fieldvalues=[object_type, *fields])
        if object_type == OUTPUT:
            vars(obj).update({**dict.fromkeys(OUTPUT_FIELDS, ''), **dict(zip(OUTPUT_FIELDS, fields))})
        found[object_type].append(obj)
    return on._EmsObjects.of(types.SimpleNamespace(idfobjects=found))


@pytest.mark.parametrize('lines, kept', [
    (['set n = n + 1'], True),
    (['if CurrentTime <= ZoneTimeStep', 'set n = 0', 'endif', 'set n = n + 1'], True),
    (['set n = 1', 'set x = n'], False),
    (['if Hour > 1', 'set n = 0', 'else', 'set n = 1', 'endif', 'set x = n'], False),
    (['if Hour > 1', 'set n = 0', 'elseif Hour > 0', 'return', 'else', 'set n = 1', 'endif', 'set x = n'], False),
    (['if Hour > 1', 'set n = 0', 'elseif Hour > 0', 'set x = 1', 'else', 'set n = 1', 'endif', 'set x = n'], True),
    (['set x = 0', 'while x < 3', 'set x = x + 1', 'set n = x', 'endwhile', 'set x = n'], True),
    (['set n = 0', 'while n < 3', 'set n = n + 1', 'endwhile', 'set x = n'], False),
    # Another program of the model sets it too
    (['set n = 1', 'run Other', 'set x = n'], True),
    (['run Other', 'set n = 1', 'set x = n'], False),
    (['set n = 1', 'run Another', 'set x = n'], False),
])
def test_the_variables_that_a_program_reads_before_it_sets_them(lines, kept):
    flow = on._Flow(_ems((PROGRAM, 'Mine', *lines), (PROGRAM, 'Other', 'set n = 2'),
                         (SUBROUTINE, 'Another', 'set z = 2')).programs)
    assert ('N' in flow.kept('MINE')) is kept


def test_the_global_variables_that_the_programs_of_a_manager_read_before_they_set_them():
    flow = on._Flow(_ems((PROGRAM, 'First', 'set a = 1', 'run Inner', 'set x = b'), (SUBROUTINE, 'Inner', 'set b = a'),
                         (PROGRAM, 'Second', 'set y = a + b', 'set z = c', 'set c = 1')).programs)
    assert flow.kept_in_chain(['FIRST', 'SECOND']) == {'C'}
    assert flow.kept_in_chain(['SECOND', 'FIRST']) == {'A', 'B', 'C'}
    # A RETURN ends its program, not the chain: what is set after it can have no value of the same run
    flow = on._Flow(_ems((PROGRAM, 'First', 'set a = 1', 'if a > Hour', 'return', 'endif', 'set b = 1'),
                         (PROGRAM, 'Second', 'set x = a', 'set y = b')).programs)
    assert flow.kept_in_chain(['FIRST', 'SECOND']) == {'HOUR', 'B'}
    # Any expression of EnergyPlus is read, also with the functions that the compiler of accim does not have
    flow = on._Flow(_ems((PROGRAM, 'Air', 'SET rho = (@RhoAirFnPbTdbW p 20.0 1E-3)', 'Set d1 = @Max rho -1.5E2',
                          'WHILE @Abs(rho - d1)>limit', 'RETURN Null', 'EndWhile')).programs)
    assert flow.sets['AIR'] == {'RHO', 'D1'} and flow.reads['AIR'] == {'P', 'RHO', 'D1', 'LIMIT', 'NULL'}
    assert flow.kept('AIR') == flow.kept_in_chain(['AIR']) == {'P', 'LIMIT', 'NULL'}


#: A stand-in for the EMS objects that accim writes
ACCIM = [
    (SENSOR, 'OutT', *DRY_BULB),
    (ACTUATOR, 'Z_Window', 'Window', *OPENING),
    *((GLOBAL, name) for name in ('ACST', 'm', 'n', 'Hours', 'ACSToffset')),
    (PROGRAM, 'SetAST', 'set n = 0.31', 'set m = OutT * n', 'set ACST = m + DayOfYear'),
    (PROGRAM, 'SetWindowOperation_Z', 'set slope = ACST / 10', 'set Z_Window = slope', 'set Hours = Hours + 1'),
    (PROGRAM, 'ReadHVACSensors', 'set HVAC = OutT'),
    (MANAGER, 'SetAST', CALLING_POINT, 'SetAST'),
    (MANAGER, 'SetWindowOperation_Z', CALLING_POINT, 'SetWindowOperation_Z'),
    (OUTPUT, 'Comfort Temperature', 'ACST', 'Averaged', 'ZoneTimestep', '', 'C'),
    (OUTPUT, 'Z_test_m', 'm', 'Averaged', 'ZoneTimestep'),
]
COUNTER = ['if CurrentTime <= ZoneTimeStep', 'set {n} = 0', 'endif', 'set {n} = {n} + 1']


def _counter(name):
    return _mine(*(line.format(n=name) for line in COUNTER))


@pytest.mark.parametrize('objects, found', [
    # The sensors, actuators and internal variables: another definition, or another kind
    ([(SENSOR, 'OUTT', *WET_BULB)], ['the sensor OUTT']),
    ([(SENSOR, 'outt', 'Zone 1', DRY_BULB[1])], ['the sensor outt']),
    ([(SENSOR, 'OutT', '*', DRY_BULB[1].upper())], []),
    ([(SENSOR, 'OutT', '', DRY_BULB[1])], []),
    ([(ACTUATOR, 'Z_Window', 'WINDOW', *OPENING)], []),
    ([(ACTUATOR, 'z_window', 'Other window', *OPENING)], ['the actuator z_window']),
    ([(GLOBAL, 'OutT')], ['the global variable OutT, which is a sensor of accim']),
    ([(SENSOR, 'm', *WIND), *_mine('set x = m')], ['the sensor m (used in Mine), which is a global variable of accim']),
    ([(INTERNAL, 'Z_Window', 'Zone 1', 'Zone Floor Area')],
     ['the internal variable Z_Window, which is an actuator of accim']),
    # The global variables: what the programs of the model keep in them, or set in one that those of accim keep
    ([(GLOBAL, 'x', 'n')], []),
    ([(GLOBAL, 'n'), *_mine('set n = 1', 'set x = n')], []),
    ([(GLOBAL, 'x', 'n'), *_counter('n')], ['the global variable n (used in Mine)']),
    ([(GLOBAL, 'n'), (OUTPUT, 'My output', 'n')], ['the global variable n']),
    ([(GLOBAL, 'Hours'), *_mine('set Hours = 0')], ['the global variable Hours (used in Mine)']),
    # (one that accim declares and does not use)
    ([(GLOBAL, 'ACSToffset'), *_counter('ACSToffset')], []),
    # The same with those that they do not declare
    (_mine('set m = 1', 'set n = m'), []),
    (_counter('n'), ['the variable n that Mine uses without declaring it, which is a global variable of accim']),
    (_mine('set OutT = 20', 'set x = OutT'),
     ['the variable OutT that Mine uses without declaring it, which is a sensor of accim']),
    (_mine('set Hours = 0'),
     ['the variable Hours that Mine uses without declaring it, which is a global variable of accim']),
    (_counter('ACSToffset'), []),
    (_mine('set x = OutT + ACST'), []),
    # The variables that the programs of accim do not declare
    ([(INTERNAL, 'slope', 'Zone 1', 'Zone Floor Area'), *_mine('set x = slope')],
     ['the internal variable slope (used in Mine), which the programs of accim set']),
    ([(ACTUATOR, 'slope', 'Schedule 1', 'Schedule:Constant', 'Schedule Value')],
     ['the actuator slope, which the programs of accim set']),
    ([(GLOBAL, 'slope'), *_counter('slope')],
     ['the global variable slope (used in Mine), which the programs of accim set']),
    ([(GLOBAL, 'slope'), *_mine('set slope = 1', 'set x = slope')], []),
    ([(SENSOR, 'slope', *WIND), *_mine('set x = slope')], []),
    ([(SENSOR, 'slope', *WIND), (OUTPUT, 'My output', 'slope')],
     ['the sensor slope, which the programs of accim set']),
    # The variables of EnergyPlus
    ([(SENSOR, 'DayOfYear', *WIND)],
     ['the sensor DayOfYear, which hides a variable of EnergyPlus that the programs of accim read']),
    ([(SENSOR, 'Minute', *WIND)], []),
    # The programs, their calling managers and the outputs
    (_mine('set x = 1', name='SETAST'), ['the program SETAST']),
    ([(PROGRAM, 'SetAST', 'SET N = 0.31', 'set m = OutT * n', 'set ACST = m  + DayOfYear')], []),
    ([(SUBROUTINE, 'SetAST', 'set x = 1')], ['the subroutine SetAST']),
    ([(PROGRAM, 'Mine', 'set x = 1'), (MANAGER, 'setast', CALLING_POINT, 'Mine')],
     ['the program calling manager setast']),
    ([(GLOBAL, 'mine'), (OUTPUT, 'COMFORT TEMPERATURE', 'mine')], ['the EMS output variable COMFORT TEMPERATURE']),
    # (accim.sim.outputs completes this program of the model)
    (_mine('set x = 1', name='ReadHVACSensors'), []),
])
def test_what_the_objects_of_a_model_and_those_of_accim_cannot_share(objects, found):
    own = _ems(*objects)
    assert on._clashes(own, _ems(*ACCIM), set(own.variables)) == found


def test_the_programs_of_accim_are_known():
    """``ACCIM_PROGRAMS`` has the names of the programs of all the output models of the golden files, and those of the
    constants of the modules (``..._PROGRAM`` and ``..._PROGRAM_PREFIX``), so a program that accim gets has to be added
    to it: otherwise, a second call on the models that have it takes it for one of the model."""
    constant = re.compile(r"(?m)^((?:\w*_)?PROGRAM(?:_PREFIX)?) = '(\w+)'")
    of_modules = {f'{path.name}: {name}': value + ('Zone' if value.endswith('_') else '')
                  for path in sorted((REPO / 'accim' / 'sim').rglob('*.py'))
                  for name, value in constant.findall(path.read_text(encoding='utf-8'))}
    assert len(of_modules) > 20
    assert not {where: name for where, name in of_modules.items() if not on.ACCIM_PROGRAMS.fullmatch(name)}

    names, programs = set(), re.compile(r'(?mi)^ENERGYMANAGEMENTSYSTEM:(?:PROGRAM|SUBROUTINE),\n\s*([^,;\n]+)')
    for path in sorted(runner.GOLDEN.glob('*.txt.xz')):
        text = decompress(path, path.read_bytes()).decode('utf-8')
        names.update(name.strip() for name in programs.findall(text))
    assert len(names) > 100
    # Those of the lights of a sample model
    zones = ('Core_ZN', *(f'Perimeter_ZN_{number}' for number in range(1, 5)))
    assert {name for name in names if not on.ACCIM_PROGRAMS.fullmatch(name)} \
        == {f'SET_{zone}_Light_EMS_Program' for zone in zones}


# ----------------------------------------------------------------------------------------------------------
# What accim writes in a model (with the IDD)
# ----------------------------------------------------------------------------------------------------------

ADD_ACCIS = dict(script_type='vrf_mm', supply_air_temp_input_method='supply air temperature', output_type='standard',
                 output_frequencies=['hourly'], energyplus_version='auto', setpoint_type='temperature', verbose=False)
ZONE = 'Block1_Zone1'
#: Arguments of modify_accis whose EMS code the model gets with them
OPTIONS = {
    'mixed_mode_control': dict(hvac_mode=2, ventilation_control=2, mixed_mode_control='rule'),
    'automatic opening': dict(hvac_mode=2, ventilation_control=4),
    'drift_mode': dict(drift_mode='rate'),
    'custom_outdoor_metric': dict(comfort_standard=99, comfort_mode=3, custom_slope=0.31, custom_intercept=17.8,
                                  custom_cooling_offset=3.5, custom_heating_offset=-3.5, custom_cooling_upper_limit=30,
                                  custom_cooling_lower_limit=10, custom_heating_upper_limit=30,
                                  custom_heating_lower_limit=10, custom_outdoor_metric='rmot_alpha'),
}


@pytest.fixture(scope='module')
def sample():
    """The sample model of two zones, which no test changes."""
    from accim.sim.accis import load_idf

    return load_idf(SAMPLE_IDF)


@pytest.fixture(scope='module')
def accis(sample):
    """The sample model with the ACCIS, which no test changes."""
    return _add_accis(_with(sample))


def _with(model, *objects):
    """A copy of a model with some EMS objects of its own."""
    copied = on._copy_without(model, on._EmsObjects(), ())
    del copied._accim_names_trial, copied._accim_taken_names
    for object_type, *fields in objects:
        obj = copied.newidfobject(object_type)
        for name, value in zip(obj.fieldnames[1:], fields):
            obj[name] = value
    return copied


def _fields_of(idf):
    return [list(obj.fieldvalues) for objects in idf.idfobjects.values() for obj in objects]


def _quietly(function, *args, **given):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return function(*args, **given)


def _add_accis(idf, **given):
    from accim.sim.accis import add_accis_to_idf

    _quietly(add_accis_to_idf, idf, **{**ADD_ACCIS, **given})
    return idf


def _modify(idf, **given):
    from accim.sim.accis import modify_accis

    _quietly(modify_accis, idf, **given)
    return idf


def _pmv(idf, function='apply_apmv_setpoints', **given):
    """Give a model the setpoints based on the PMV, or the VRF systems for them (add_vrf_system)."""
    from accim.sim import apmv

    _quietly(getattr(apmv, function), building=idf, verbose=False, **given)
    return idf


def _refused(function, idf, *named):
    """Check that a call refuses a model, with the names of its objects, before it changes it. Return the message."""
    before = _fields_of(idf)
    with pytest.raises(ValueError) as raised:
        _quietly(function, idf)
    message = str(raised.value)
    assert message.startswith(MESSAGE) and message.endswith(' The model has not changed.')
    for text in named:
        assert text in message
    assert _fields_of(idf) == before
    return message


def _ems_of(idf):
    """The EMS objects of a model, as the module compares them."""
    ems = idf if isinstance(idf, on._EmsObjects) else on._EmsObjects.of(idf)
    return ems.variables, ems.programs, ems.managers, ems.outputs


def _new_variables(before, after, kind):
    """The names of the EMS variables of a kind that the second model has, and that the first one does not declare nor
    use in its programs."""
    old, new = (on._EmsObjects.of(model) for model in (before, after))
    known = {*old.variables, *on._Flow(old.programs).all_used()}
    return [variable.name for key, variable in new.variables.items() if key not in known and variable.kind == kind]


#: Models that accim refuses: their EMS objects, and what the message says
REFUSED = {
    'a sensor': ([(SENSOR, 'DESIGNDAY', *WIND)], 'the sensor DESIGNDAY'),
    'a sensor of a zone': ([(SENSOR, 'block1_zone1_OpT', 'Block1:Zone1', 'Zone Mean Air Temperature')],
                           'the sensor block1_zone1_OpT'),
    'an actuator': ([(ACTUATOR, f'ACST_Act_{ZONE}', 'On', 'Schedule:Compact', 'Schedule Value')],
                    f'the actuator ACST_Act_{ZONE}'),
    'another kind': ([(GLOBAL, 'OutT')], 'the global variable OutT, which is a sensor of accim'),
    'a counter': (_counter('n'),
                  'the variable n that Mine uses without declaring it, which is a global variable of accim'),
    'a global counter': ([(GLOBAL, 'm'), *_counter('m')], 'the global variable m (used in Mine)'),
    'a value in a sensor of accim': (_mine('set OutT = 20'), 'the variable OutT that Mine uses without declaring it'),
    'a built-in variable': ([(SENSOR, 'DayOfYear', *WIND)],
                            'the sensor DayOfYear, which hides a variable of EnergyPlus'),
    'a local variable of accim': ([(GLOBAL, 'NoH_NoC_reqs'), *_counter('NoH_NoC_reqs')],
                                  'the global variable NoH_NoC_reqs (used in Mine), which the programs of accim set'),
    'a program': (_mine('set x = 1', name='SetAST'), 'the program SetAST'),
    'a subroutine': ([(SUBROUTINE, 'APPLYCAT', 'set x = 1')], 'the subroutine APPLYCAT'),
    'a manager': ([(PROGRAM, 'Mine', 'set x = 1'), (MANAGER, f'RunACCIS_{ZONE}', CALLING_POINT, 'Mine')],
                  f'the program calling manager RunACCIS_{ZONE}'),
    'an output': ([(GLOBAL, 'mine'), (OUTPUT, 'Comfort Temperature', 'mine', 'Averaged', 'ZoneTimestep')],
                  'the EMS output variable Comfort Temperature'),
}
#: Models that have names of accim, or not, and give the results that they gave and those of accim
SHARED = {
    'its own names': [(SENSOR, 'MySensor', *WET_BULB), (GLOBAL, 'mine'), *_mine('set mine = MySensor + 1'),
                      (OUTPUT, 'My output', 'mine', 'Averaged', 'ZoneTimestep')],
    'the same sensor': [(SENSOR, 'OutT', *DRY_BULB), *_mine('set x = OutT')],
    'm and n': _mine('set m = 1', 'set n = m + 1', 'set x = m * n'),
    'global variables that it does not use': [(GLOBAL, 'm', 'ACST')],
}


@needs_idd
@pytest.mark.parametrize('case', list(REFUSED))
def test_a_model_with_names_of_accim_is_refused_before_it_changes(case, sample):
    objects, named = REFUSED[case]
    _refused(_add_accis, _with(sample, *objects), named)


@needs_idd
@pytest.mark.parametrize('case', list(SHARED))
def test_the_other_models_get_the_accis(case, sample, accis):
    own = _with(sample, *SHARED[case])
    for of_model, of_accim, of_its_own in zip(_ems_of(_add_accis(_with(own))), _ems_of(accis), _ems_of(own)):
        assert set(of_model) == {*of_accim, *of_its_own}
        assert all(of_model[name] == value for name, value in of_its_own.items())
        assert all(of_model[name] == value for name, value in of_accim.items() if name not in of_its_own)


@needs_idd
def test_the_message_names_the_first_objects(sample):
    objects = [(SENSOR, name, *WIND) for name in ('OutT', 'RMOT', 'DesignDay')]
    message = _refused(_add_accis, _with(sample, *objects, *_counter('n')), f'{MESSAGE}the sensor OutT',
                       '; the sensor RMOT; the sensor DesignDay; the variable n that Mine uses')
    assert ' more' not in message
    of_zones = [(SENSOR, f'Block1_Zone{number}_{name}', *WIND) for number in (1, 2)
                for name in ('OpT', 'OutT', 'WindSpeed', 'CoolCoil', 'HeatCoil')]
    _refused(_add_accis, _with(sample, *objects, *of_zones), '; and 1 more. ')


@needs_idd
def test_the_models_without_ems_objects_of_their_own_are_not_copied(sample, monkeypatch):
    with_accis, with_pmv = _with(sample), _with(sample)
    monkeypatch.setattr(on, '_copy_without', lambda *args: pytest.fail('a copy of a model without EMS objects'))
    # Nor those that only have the EMS objects of accim
    _add_accis(_add_accis(with_accis))
    for given in OPTIONS.values():
        _modify(with_accis, **given)
    _pmv(_pmv(with_pmv, 'add_vrf_system'), mixed_mode=True)
    _pmv(with_pmv, mixed_mode=True)


@needs_idd
@pytest.mark.parametrize('given', [
    dict(script_type='vrf_ac'), dict(script_type='vrf_mm', debug_ems=True),
    dict(script_type='vrf_mm', add_building_averages=True, output_type='detailed'),
    dict(script_type='vrf_ac', setpoint_type='pmv'), dict(script_type='ex_mm', report_long_term_discomfort=True),
])
def test_the_names_of_accim_are_those_of_the_call(given, sample, monkeypatch, capsys):
    """What is compared is what accim writes in the model with those arguments, not a list."""
    tried, clashes = [], on._clashes
    monkeypatch.setattr(on, '_clashes', lambda own, accim, declared: tried.append(accim) or clashes(
        own, accim, declared))
    own = _with(sample, *SHARED['its own names'])
    model = _add_accis(_with(own), **given)
    [accim] = tried
    for written, of_model, of_its_own in zip(_ems_of(accim), _ems_of(model), _ems_of(own)):
        assert written == {name: value for name, value in of_model.items() if name not in of_its_own}
    # (and nothing is printed for the copy)
    assert not capsys.readouterr().out
    _known(model)


def _known(idf, own=('Mine',)):
    """Check that ``ACCIM_PROGRAMS`` has the names of the programs that accim wrote in a model."""
    programs = [program.name for program in on._EmsObjects.of(idf).programs.values()]
    assert programs and not [name for name in programs if name not in own and not on.ACCIM_PROGRAMS.fullmatch(name)]


@needs_idd
@pytest.mark.parametrize('option', list(OPTIONS))
def test_the_names_of_the_options_of_modify_accis(option, accis):
    changed = _modify(_with(accis), **OPTIONS[option])
    _known(changed)
    [name, *_] = _new_variables(accis, changed, 'global variable')
    # The user of accim adds an EMS object to a model with the ACCIS, and then asks for an option with its name
    idf = _with(accis, (SENSOR, name, *WIND), *_mine(f'set x = {name}'))
    _refused(lambda model: _modify(model, **OPTIONS[option]), idf,
             f'the sensor {name} (used in Mine), which is a global variable of accim')
    # The other options do not have it
    _modify(idf, max_wind_speed=5)
    _add_accis(idf)


@needs_idd
def test_the_functions_of_accim_are_called_again_on_their_models(sample, accis):
    # A program of the user can read and set the variables of accim, and have local variables of its own
    user = [*_mine('set x = ACST + OutT + DesignDay', 'set MaxWindSpeed = 5', 'set count = count + 1'),
            (OUTPUT, 'My output', 'ACST', 'Averaged', 'ZoneTimestep')]
    idf = _with(accis, *user)
    for given in OPTIONS.values():
        _add_accis(_modify(idf, **given))
    # With the setpoints based on the PMV
    source = _pmv(_with(sample), 'add_vrf_system')
    for function in ('apply_apmv_setpoints', 'apply_epmv_setpoints', 'apply_pmv_setpoints'):
        model = _pmv(_with(source), function, mixed_mode=True)
        _known(model)
        [name, *_] = _new_variables(source, model, 'sensor')
        _pmv(_with(model, *_mine(f'set x = {name}', 'set count = count + 1')), function, mixed_mode=True)


def test_the_accis_of_earlier_versions_is_of_accim():
    earlier = _ems((PROGRAM, 'SetInputData', 'set ComfStand = 1'), (PROGRAM, 'SetAST', 'set n = ComfStand'),
                   (PROGRAM, 'ApplyAST_Z', 'set x = n'), (GLOBAL, 'ComfStand', 'n'),
                   (MANAGER, 'SetInputData', CALLING_POINT, 'SetInputData'))
    assert not on._own_objects(earlier)
    # The same names in a model without the program of the inputs are those of the model
    assert on._own_objects(_ems((PROGRAM, 'SetAST', 'set n = 1'))).programs


@needs_idd
@pytest.mark.parametrize('function, given', [
    ('apply_apmv_setpoints', {}), ('apply_apmv_setpoints', dict(mixed_mode=True)),
    ('apply_epmv_setpoints', dict(metabolic_correction=True, report_ppd_weighted_hours=True)),
    ('apply_pmv_setpoints', dict(mixed_mode=True, mixed_mode_control='rule')),
])
def test_the_setpoints_based_on_the_pmv(function, given, sample):
    source = _pmv(_with(sample), 'add_vrf_system')
    changed = _pmv(_with(source), function, **given)
    _known(changed)
    # (with mixed_mode, the last one is of the mixed mode)
    name = _new_variables(source, changed, 'global variable')[-1]
    _refused(lambda model: _pmv(model, function, **given),
             _with(source, (INTERNAL, name, 'Block1:Zone1', 'Zone Floor Area')),
             f'the internal variable {name}, which is a global variable of accim')
    # Other names of the model
    _pmv(_with(source, *SHARED['its own names']), function, **given)


@needs_idd
def test_the_program_of_the_design_days(sample):
    # The sensor and the actuators of accim.sim.ems.design_days get other names if the model has them
    [actuator, *_] = _new_variables(sample, _pmv(_with(sample), 'add_vrf_system'), 'actuator')
    idf = _pmv(_with(sample, (SENSOR, 'DesignDay', *WIND), (SENSOR, actuator, *WIND)), 'add_vrf_system')
    assert {'DESIGNDAY', 'DESIGNDAY_2', f'{actuator}_2'.upper()} <= set(on._EmsObjects.of(idf).variables)
    program = 'CloseWindowsOnDesignDays'
    _refused(lambda model: _pmv(model, 'add_vrf_system'), _with(sample, *_mine('set x = 1', name=program)),
             f'the program {program}')


HOOKS = {
    'apply_athb_setpoints': {},
    'apply_set_setpoints': dict(set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1),
    'apply_sun2026_setpoints': {},
    'apply_pmv_hook_setpoints': {},
}


@needs_idd
@pytest.mark.parametrize('function', list(HOOKS))
def test_the_setpoints_of_the_hooks(function, accis):
    from accim.sim import comfort_hooks

    def apply(model):
        _quietly(getattr(comfort_hooks, function), model, **HOOKS[function])

    changed = _with(accis)
    apply(changed)
    _known(changed)
    [name, *_] = _new_variables(accis, changed, 'global variable')
    _refused(apply, _with(accis, (SENSOR, name, *WIND), *_mine(f'set x = {name}')), f'the sensor {name} (used in Mine)')
    apply(_with(accis, *SHARED['its own names']))


@needs_idd
def test_the_parameters_of_a_study(accis):
    from accim.parametric_and_optimisation.main import ParametricSimulation

    option = OPTIONS['mixed_mode_control']
    [name, *_] = _new_variables(accis, _modify(_with(accis), **option), 'global variable')
    for objects, named in (([(SENSOR, name, *WIND), *_mine(f'set x = {name}')], f'the sensor {name} (used in Mine)'),
                           (SHARED['its own names'], None)):
        model = _with(_modify(_with(accis), hvac_mode=2, ventilation_control=2), *objects)
        simulation = ParametricSimulation(buildings=[model], epws=[str(EPW)], parameters_type='accim custom model',
                                          bypass_add_accis=True)
        [model] = simulation.buildings
        _quietly(simulation.set_parameters, {'custom_slope': (0.1, 0.5)})
        if named is None:
            _quietly(simulation.set_parameters, {'mixed_mode_control': [0, 1]})
        else:
            _refused(lambda _: simulation.set_parameters({'mixed_mode_control': [0, 1]}), model, named)


@needs_idd
def test_the_copy_writes_no_files(sample, tmp_path):
    from accim.sim.schedule_files import write_schedule_file

    model = _with(sample)
    copied = on._copy_without(sample, on._EmsObjects(), ())
    assert on.is_trial(copied) and not on.is_trial(model)
    for idf in (copied, model):
        idf.idfname = str(tmp_path / 'model.idf')
        write_schedule_file(idf, 'Mine', [1.0] * 8760, 'mine.csv')
        assert [obj.Name for obj in idf.idfobjects['Schedule:File']] == ['Mine']
        assert (tmp_path / 'mine.csv').exists() is (idf is model)


# ----------------------------------------------------------------------------------------------------------
# AddAccis
# ----------------------------------------------------------------------------------------------------------

def _idf_text(*objects):
    return ''.join(f'\n{object_type},\n    ' + ',\n    '.join(fields) + ';\n' for object_type, *fields in objects)


def _file(path, *objects):
    """The sample model with EMS objects of its own, as a file."""
    path.write_text(SAMPLE_IDF.read_text(encoding='latin-1') + _idf_text(*objects), encoding='latin-1')
    return path


@needs_idd
def test_add_accis_leaves_out_the_models_with_names_of_the_accis(tmp_path, monkeypatch):
    source = _file(tmp_path / 'mine.idf', (SENSOR, 'OutT', *WET_BULB))
    outputs, messages = _add(tmp_path / 'work', monkeypatch, source, SAMPLE_IDF)
    assert not outputs['model'] and len(outputs['model_2']) == 1
    [message] = [message for message in messages if message.startswith('model: ')]
    assert message.startswith(f'model: {MESSAGE}the sensor OutT. EnergyPlus') and message.endswith(LEFT_OUT)
    assert (tmp_path / 'work' / 'model.idf').read_bytes() == source.read_bytes()


@needs_idd
def test_add_accis_looks_at_the_names_of_the_options(tmp_path, monkeypatch, capsys):
    from accim.sim.ems import drift_limiter, window_rule

    # The EMS code of the output IDFs with the options has these programs, and that of the others has not
    names = [window_rule.INIT_PROGRAM, drift_limiter.INIT_PROGRAM, f'CountHoursBelow_{ZONE}',
             f'CountLongTermDiscomfort_{ZONE}']
    source = _file(tmp_path / 'mine.idf', *((SUBROUTINE, name, 'set x = 1') for name in names))
    outputs, messages = _add(tmp_path / 'without', monkeypatch, source)
    assert len(outputs['model']) == 1 and not [message for message in messages if MESSAGE in message]
    # A folder with this model only
    outputs, messages = _add(tmp_path / 'alone', monkeypatch, source, drift_mode='rate')
    assert not outputs['model'] and len([message for message in messages if MESSAGE in message]) == 1
    capsys.readouterr()
    for number, (options, given) in enumerate((
            (dict(mixed_mode_control='rule'), names[:1]), (dict(drift_mode='rate'), names[1:2]),
            (dict(report_hours_below=[18], report_long_term_discomfort=True), names[2:]))):
        outputs, messages = _add(tmp_path / f'with_{number}', monkeypatch, source, SAMPLE_IDF, **options)
        assert not outputs['model'] and len(outputs['model_2']) == 1
        [message] = [message for message in messages if MESSAGE in message]
        assert message.startswith('model: ') and message.endswith(LEFT_OUT)
        assert [name for name in names if f'the subroutine {name}' in message] == given
        # The size of the results is that of the other model
        printed = capsys.readouterr().out
        assert 'model_2 (1 output IDF)' in printed and 'model (1 output IDF)' not in printed


# ----------------------------------------------------------------------------------------------------------
# What EnergyPlus does with the names (EnergyPlus 25.1)
# ----------------------------------------------------------------------------------------------------------

EXAMPLE = IDD_25_1.parent / 'ExampleFiles' / '1ZoneUncontrolled.idf'
needs_example = pytest.mark.skipif(not EXAMPLE.exists(), reason='needs EnergyPlus 25.1 and its example files')
SCHEDULES = [('Schedule:Constant', f'Schedule {value}', '', str(value)) for value in (5, 11, 22)]


def _simulate(folder):
    """Run EnergyPlus with the model of a folder (in.idf): its results, ``{column: values}``, and its severe and fatal
    errors."""
    executable = next(path for path in (IDD_25_1.parent / 'energyplus.exe', IDD_25_1.parent / 'energyplus')
                      if path.exists())
    subprocess.run([str(executable), '-w', str(EPW), '-d', str(folder), '-r', str(folder / 'in.idf')],
                   capture_output=True, timeout=600, check=False)
    errors = [line.strip() for line in (folder / 'eplusout.err').read_text(encoding='latin-1').splitlines()
              if re.search(r'\*\* Severe|\*\*  Fatal', line)]
    if not (folder / 'eplusout.csv').exists():
        return {}, errors
    with open(folder / 'eplusout.csv', newline='', encoding='latin-1') as file:
        names, *rows = csv.reader(file)
    # (the outputs of each hour have no value in the other timesteps)
    return {name.strip(): [float(row[column]) for row in rows if row[column:] and row[column].strip()]
            for column, name in enumerate(names) if column}, errors


def _report(name, variable):
    """An EMS output of a variable, and the object that asks for it in each timestep."""
    return [(OUTPUT, name, variable, 'Averaged', 'ZoneTimestep'), ('Output:Variable', '*', name, 'Timestep')]


def _run_example(folder, *objects):
    """The results of the EMS outputs of a day of January of the example of a zone, with some EMS objects, by the name
    of the output, and the errors."""
    text = EXAMPLE.read_text(encoding='latin-1')
    text = re.sub(r'(?m)!.*$', '', text)
    kept = [block for block in text.split(';') if not re.match(r'\s*(Output|RunPeriod,|SimulationControl,)', block)]
    text = ';'.join(kept) + _idf_text(
        ('SimulationControl', 'No', 'No', 'No', 'No', 'Yes'), *SCHEDULES, *objects,
        ('RunPeriod', 'Day', '1', '1', '', '1', '1', '', 'Tuesday', 'No', 'No', 'No', 'Yes', 'Yes'))
    folder.mkdir()
    (folder / 'in.idf').write_text(text, encoding='latin-1')
    results, errors = _simulate(folder)
    return {name[len('EMS:'):].split(' [')[0].upper(): values for name, values in results.items()
            if name.startswith('EMS:')}, errors


def _schedule_value(name, value):
    return SENSOR, name, f'Schedule {value}', 'Schedule Value'


@needs_example
@pytest.mark.parametrize('first, second, stops', [
    (_schedule_value('OutT', 11), _schedule_value('OUTT', 22), True),
    (_schedule_value('OutT', 11), (GLOBAL, 'outt'), True),
    ((GLOBAL, 'n'), (GLOBAL, 'N'), True),
    ((ACTUATOR, 'n', 'Schedule 5', 'Schedule:Constant', 'Schedule Value'), (GLOBAL, 'n'), True),
    ((INTERNAL, 'OutT', 'ZONE ONE', 'Zone Floor Area'), _schedule_value('OutT', 11), True),
    ((PROGRAM, 'SetAST', 'set y = 1'), (SUBROUTINE, 'SETAST', 'set y = 2'), True),
    # A program with the name of a variable is another thing
    ((PROGRAM, 'n', 'set y = 1'), (GLOBAL, 'n'), False),
])
def test_energyplus_does_not_take_two_objects_with_the_same_name(first, second, stops, tmp_path):
    results, errors = _run_example(tmp_path / 'run', first, second, (GLOBAL, 'result'), *_mine('set result = 1'),
                                   *_report('Result', 'result'))
    assert bool(errors) is stops
    assert (set(results.get('RESULT', [])) == {1}) is not stops


@needs_example
def test_the_variables_of_the_programs_and_the_objects_with_their_names(tmp_path):
    """The variables that a program does not declare are local to it and keep their values, unless an object declares
    them."""
    counter = 'if CurrentTime <= ZoneTimeStep', 'set n = 0', 'endif', 'set n = n + 1'
    objects = [
        (GLOBAL, 'a', 'b', 'c', 'd', 'e', 'f'), (GLOBAL, 'g'),
        # Two programs with a counter, and one that runs another one that sets its variable
        (PROGRAM, 'First', *counter, 'set a = n'), (PROGRAM, 'Second', 'set n = 0.31', 'set b = n'),
        (PROGRAM, 'Caller', 'set k = 5', 'run Inner', 'set c = k'), (SUBROUTINE, 'Inner', 'set k = 1'),
        # One that sets its variables before it reads them
        (PROGRAM, 'Both', 'set m = 2', 'set n = m + 1', 'set d = m * n'),
        # The variable that a program does not declare, and the one of the model that another program reads
        (PROGRAM, 'Reader', 'set e = slope'), (PROGRAM, 'Setter', 'set slope = 0.31', 'set f = slope'),
        (PROGRAM, 'Late', 'set g = slope'),
        (MANAGER, 'My manager', CALLING_POINT, 'First', 'Second', 'Caller', 'Both', 'Reader', 'Setter', 'Late'),
        *(obj for name in 'abcdefg' for obj in _report(f'Result {name}', name)),
    ]
    slope = _schedule_value('slope', 11)
    own, errors = _run_example(tmp_path / 'own', slope, *objects)
    assert not errors
    steps = len(own['RESULT A'])
    assert steps == 96 and own['RESULT A'] == list(range(1, steps + 1))
    assert set(own['RESULT B']) == {0.31} and set(own['RESULT C']) == {5} and set(own['RESULT D']) == {6}
    # The value that a program sets in a sensor stays until EnergyPlus calls the EMS again
    assert set(own['RESULT E']) == {11} and set(own['RESULT F']) == set(own['RESULT G']) == {0.31}

    shared, errors = _run_example(tmp_path / 'shared', slope, (GLOBAL, 'm', 'n', 'k'), *objects)
    assert not errors
    # The counter goes on from the value of the last program that set n, and k is that of the subroutine
    assert shared['RESULT A'] == [1] + [4] * (steps - 1)
    assert set(shared['RESULT B']) == {0.31} and set(shared['RESULT C']) == {1} and set(shared['RESULT D']) == {6}


@needs_example
def test_a_sensor_hides_the_variable_of_energyplus_with_its_name(tmp_path):
    objects = [(GLOBAL, 'result'), *_mine('set result = DayOfYear'), *_report('Result', 'result')]
    for name, value in (('MySensor', 1), ('DAYOFYEAR', 22)):
        results, errors = _run_example(tmp_path / name, _schedule_value(name, 22), *objects)
        assert not errors and set(results['RESULT']) == {value}


#: Models whose names of accim change results, and one whose names do not: their EMS objects by the name, the name of
#: accim, another one, and the output that shows it
RESULTS = {
    # A schedule that is 1, as the schedule of the design days on them: the windows stay closed
    'DesignDay': (lambda name: [('Schedule:Constant', 'My schedule', '', '1'),
                                (SENSOR, name, 'My schedule', 'Schedule Value')],
                  'DesignDay', 'MyDay', 'Venting Window or Door Opening Factor'),
    'counter': (lambda name: [(GLOBAL, 'result'), *_mine(*(line.format(n=name) for line in COUNTER),
                                                         f'set result = {name}'), *_report('My result', 'result')],
                'n', 'my_n', 'EMS:My result'),
    'm and n': (lambda name: [(GLOBAL, 'result'), *_mine(f'set m{name} = Hour', f'set {name} = m{name} + 1',
                                                         f'set result = {name} * m{name}'),
                              *_report('My result', 'result')], 'n', 'my_n', None),
}


@needs_idd
@pytest.mark.parametrize('case', list(RESULTS))
def test_the_results_with_the_names_of_accim(case, sample, tmp_path):
    """The models that are refused gave other results, and those that are not give the same with other names."""
    objects, of_accim, other, changes = RESULTS[case]
    results = {}
    for name in (of_accim, other):
        model = _with(sample, *objects(name))
        if changes is None or name == other:
            _add_accis(model, keep_existing_outputs=True)
        else:
            _refused(_add_accis, model)
            with on.names_checked(model):
                _add_accis(model, keep_existing_outputs=True)
        period, *others = model.idfobjects['RunPeriod']
        for repeated in others:
            model.removeidfobject(repeated)
        period.Begin_Month = period.End_Month = 7
        period.Begin_Day_of_Month, period.End_Day_of_Month = 1, 3
        (tmp_path / name).mkdir()
        model.saveas(str(tmp_path / name / 'in.idf'))
        results[name], errors = _simulate(tmp_path / name)
        assert not errors
    shared, own = results[of_accim], results[other]
    assert set(shared) == set(own) and len(own) > 50
    different = [column for column in own if shared[column] != own[column]]
    if changes is None:
        assert not different
        return
    shown = [column for column in own if changes.upper() in column.upper()]
    assert shown and set(shown) & set(different)
    if case == 'DesignDay':
        assert not any(value for column in shown for value in shared[column])
        assert any(value for column in shown for value in own[column])
    else:
        assert different == shown == [column for column in own if column.startswith('EMS:My result')]
