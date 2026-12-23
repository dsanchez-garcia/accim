"""Tests for the SET of the hooks as accim calculates it since 2026-12-10 (the task "A faster hook of comfort standard
24" of ``TODO.md``).

Until then, :func:`accim.sim.comfort_hooks.standard_effective_temperature` called ``set_tmp`` of pythermalcomfort for
each SET, and the bisection of the hooks did its arithmetic with arrays of numpy of two values. Measured that day in a
simulation of three days of the sample model with the hook of comfort standard 24, nine tenths of the time of the hook
were neither the two-node model nor the bisection: ``set_tmp`` validates its inputs twice and makes a
``numpy.vectorize`` of the function of the model in each call. Now accim calls that function itself
(``_gagge_two_nodes_optimized`` of ``pythermalcomfort.models.two_nodes_gagge``, which numba compiles), once the first
SET of the process has compared it with ``set_tmp``, and the bisection uses the numbers of Python.

The tests check that nothing else has changed: the SET is that of ``set_tmp``, bit by bit; the first SET of a process
chooses ``set_tmp`` itself when that function is not the one that accim knows, or with the environment variable
``ACCIM_SET_TMP``; the bisection gives the temperatures of that with arrays; the hooks give the setpoints that they
gave; and a simulation with EnergyPlus 25.1 has the same results, digit by digit.
"""
import inspect
import os
import subprocess
import sys
import types
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch

from ._optional import pythermalcomfort_models
from .test_comfort_hooks import EPW, REPO, ZONES, needs_energyplus
from .test_sun2026_add_accis import _add_accis


def _set_tmp(air, radiant, speed, humidity, met, clo, position='standing'):
    """The SET of ``set_tmp`` of pythermalcomfort, as accim asks for it."""
    set_tmp = pythermalcomfort_models().set_tmp
    # The versions with the limits of the inputs by default (limit_inputs=True); it is deprecated in the later ones
    parameter = inspect.signature(set_tmp).parameters.get('limit_inputs')
    limits = {'limit_inputs': False} if parameter is not None and parameter.default is True else {}
    return set_tmp(tdb=air, tr=radiant, v=speed, rh=humidity, met=met, clo=clo, position=position, round_output=False,
                   **limits).set


def test_limit_inputs_is_given_only_to_the_versions_that_limit_the_inputs(monkeypatch):
    calls = []

    def result(**arguments):
        calls.append(arguments)
        return types.SimpleNamespace(set=24.0)

    def set_tmp_4_8(tdb, tr, v, rh, met, clo, position='standing', limit_inputs=True, round_output=True):
        return result(limit_inputs=limit_inputs, round_output=round_output)

    def set_tmp_4_9(tdb, tr, v, rh, met, clo, position='standing', limit_inputs=None, round_output=True):
        return result(limit_inputs=limit_inputs, round_output=round_output)

    def set_tmp_5(tdb, tr, v, rh, met, clo, position='standing', round_output=True):
        return result(round_output=round_output)

    for function in (set_tmp_4_8, set_tmp_4_9, set_tmp_5):
        monkeypatch.setattr(ch, '_set_tmp', lambda function=function: function)
        assert ch._set_tmp_set(45.0, 45.0, 0.1, 50.0, 1.1, 0.5, 'sitting') == 24.0
    assert calls == [{'limit_inputs': False, 'round_output': False}, {'limit_inputs': None, 'round_output': False},
                     {'round_output': False}]


def _bisect_with_arrays(index, targets, temperature_range, tolerance, max_iterations):
    """The bisection of the hooks until 2026-12-10, with arrays of numpy of two values."""
    targets = np.asarray(targets, dtype=float)
    low = np.full(2, temperature_range[0])
    high = np.full(2, temperature_range[1])
    below_range = index(low) >= targets
    above_range = index(high) <= targets
    for _ in range(max_iterations):
        if float(np.max(high - low)) <= tolerance:
            break
        middle = (low + high) / 2
        higher = index(middle) < targets
        low = np.where(higher, middle, low)
        high = np.where(higher, high, middle)
    result = np.where(below_range, temperature_range[0], np.where(above_range, temperature_range[1], (low + high) / 2))
    return float(result[0]), float(result[1])


@pytest.fixture
def first_set(monkeypatch):
    """The next SET is the first one of the process: it chooses its function again (and the one that the process had
    comes back after the test). Without the environment variable."""
    monkeypatch.setattr(ch, '_SET_FUNCTION', None)
    monkeypatch.delenv(ch.SET_TMP_VARIABLE, raising=False)


def _the_function_of_the_two_node_model():
    """Whether the process calculates the SET with the function of the two-node model of pythermalcomfort."""
    return getattr(ch._SET_FUNCTION, 'func', None) is ch._two_node_set


def test_the_set_is_that_of_set_tmp_bit_by_bit(first_set):
    pythermalcomfort_models()
    # With the pythermalcomfort of the environment of the tests (4.8.1), the first SET chooses the function of the
    # two-node model, without a warning: with another one in which this fails, see _two_node_functions and
    # _TWO_NODE_ARGUMENTS of accim.sim.comfort_hooks
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert ch.standard_effective_temperature(25.0, 25.0, 0.1, 50.0, 1.1, 0.5) == float(
            _set_tmp(25.0, 25.0, 0.1, 50.0, 1.1, 0.5))
    assert _the_function_of_the_two_node_model()
    # Numbers, and arrays of two values (those of the bisection of the hooks) and of seven: of the air temperature
    # alone, with the mean radiant temperature equal to it or an array of its own, with an array of air speeds, and
    # of every input; standing and sitting; from -15 to 60 °C, 0.6 to 4.5 met, 0 to 2.2 clo and 0 to 2.5 m/s
    rng = np.random.default_rng(20261210)
    compared = 0
    for trial in range(1500):
        shape = [(), (), (2,), (2,), (2,), (7,)][int(rng.integers(6))]
        kind = trial % 5
        air = rng.uniform(-15.0, 60.0, shape)
        radiant = air if kind == 0 else rng.uniform(0.0, 50.0, shape if kind >= 3 else ())
        speed = rng.uniform(0.0, 2.5, shape if kind in (2, 4) else ())
        humidity, met, clo = (rng.uniform(low, high, shape if kind == 4 else ())
                              for low, high in ((0.5, 100.0), (0.6, 4.5), (0.0, 2.2)))
        inputs = [value if np.ndim(value) else float(value) for value in (air, radiant, speed, humidity, met, clo)]
        position = 'standing' if trial % 3 else 'sitting'
        expected = np.asarray(_set_tmp(*inputs, position), dtype=float)
        found = ch.standard_effective_temperature(*inputs, position)
        if shape:
            assert isinstance(found, np.ndarray) and found.shape == shape and found.dtype == float
        else:
            assert type(found) is float
        assert np.array_equal(found, expected, equal_nan=True), (inputs, position)
        compared += int(np.isfinite(found).sum())
    assert compared > 3000
    # Integers and lists (the tests of the SET give them), and inputs that are not finite
    for inputs in ((25, 25, 0.1, 50, 1.1, 0.5), (22, 24, 0.3, 40, 1.2, 1.0), ([24, 26], 25, 0.1, 50, 1.1, 0.5),
                   (np.array([24, 26]), np.array([25, 27]), 0.1, 50, 1, 1)):
        assert np.array_equal(ch.standard_effective_temperature(*inputs), _set_tmp(*inputs))
    # Whole numbers: numba runs for set_tmp a function compiled for them, and accim gives them to that of the other
    # numbers (the air and mean radiant temperatures, and the metabolic rate and the clothing insulation too)
    for trial in range(200):
        air, radiant = (int(value) for value in rng.integers(5, 40, 2))
        met, clo = (int(rng.integers(1, 4)), int(rng.integers(0, 3))) if trial % 2 else (1.1, 0.5)
        inputs = (np.array([air, air + 3]) if trial % 4 > 1 else air, radiant, float(rng.uniform(0.0, 1.5)),
                  int(rng.integers(5, 100)), met, clo, 'sitting' if trial % 3 else 'standing')
        assert np.array_equal(ch.standard_effective_temperature(*inputs), _set_tmp(*inputs)), inputs
    assert np.isnan(ch.standard_effective_temperature(float('nan'), 25.0, 0.1, 50.0, 1.1, 0.5))
    with np.errstate(invalid='ignore'), warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning)
        inputs = (np.array([24.0, float('inf')]), 25.0, 0.1, 50.0, 1.1, 0.5)
        assert np.array_equal(ch.standard_effective_temperature(*inputs), _set_tmp(*inputs), equal_nan=True)
    assert _the_function_of_the_two_node_model()


def test_the_other_inputs_get_the_set_of_set_tmp(first_set, monkeypatch):
    # set_tmp checks its inputs in each call (the posture is one of its own; the types) and takes more than the hooks
    # give it (lists, postures in an array): the function of the two-node model gets the numbers and the arrays of
    # numbers with the postures 'sitting' and 'standing', and set_tmp itself, every other input, among them the
    # numbers that it refuses (those of 16 bits of numpy, and the whole numbers of Python that do not fit in 64 bits)
    pythermalcomfort_models()
    ch.standard_effective_temperature(25.0, 25.0, 0.1, 50.0, 1.1, 0.5)
    assert _the_function_of_the_two_node_model()
    with_set_tmp = []
    set_tmp_set = ch._set_tmp_set
    monkeypatch.setattr(ch, '_set_tmp_set', lambda *inputs: with_set_tmp.append(inputs) or set_tmp_set(*inputs))

    def before(*inputs):
        """The SET of accim until 2026-12-10: that of set_tmp, as a number of Python if it is one."""
        result = _set_tmp(*inputs)
        try:
            return float(result)
        except TypeError:
            return result

    def outcome(function, inputs):
        """What a function of the SET gives for some inputs: the SET, with its type and its shape, or the error."""
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            try:
                value = function(*inputs)
            except Exception as error:  # noqa: BLE001 (whatever set_tmp raises)
                return type(error), str(error)[:40]
        return type(value), np.shape(value), np.asarray(value, dtype=float).tolist()

    def cases(changes):
        for name, index, value in changes:
            inputs = [25.0, 26.0, 0.1, 50.0, 1.1, 0.5, 'standing']
            inputs[index] = value
            yield name, inputs

    two_nodes = dict(cases((
        ('numbers', 0, 24.5), ('a number of numpy', 1, np.float64(26.5)), ('one of 32 bits', 0, np.float32(24.5)),
        ('an array of them', 0, np.array([24.5, 26.25], dtype=np.float32)), ('sitting', 6, 'sitting'),
        ('an array without dimensions', 0, np.array(24.5)), ('an array of one number', 0, np.array([24.5])),
        ('an array of two dimensions', 0, np.array([[20.0, 22.0, 24.0], [26.0, 28.0, 30.0]])),
        ('air speeds in a column', 2, np.array([[0.1], [0.8]])),
        ('relative humidities of whole numbers', 3, np.array([40, 60])),
    )))
    two_nodes['arrays that are broadcast'] = [np.array([20.0, 24.0, 28.0]), 26.0, np.array([[0.1], [0.8]]), 50.0, 1.1,
                                              0.5, 'sitting']
    two_nodes['whole temperatures'] = [np.array([24, 26]), np.int64(25), 0.1, 50, 1.1, 0.5, 'sitting']
    for name, inputs in two_nodes.items():
        assert outcome(ch.standard_effective_temperature, inputs) == outcome(before, inputs), name
        assert outcome(before, inputs)[0] in (float, np.ndarray), name
    assert with_set_tmp == []
    others = dict(cases((
        ('a posture that set_tmp refuses', 6, 'lying'), ('a posture in capital letters', 6, 'SITTING'),
        ('the third posture of set_tmp', 6, 'standing, forced convection'),
        ('an array of postures', 6, np.array(['sitting', 'standing'])), ('a list', 0, [24.0, 26.0]),
        ('a tuple', 0, (24.0, 26.0)), ('an array of objects', 0, np.array([24.0, 26.0], dtype=object)),
        ('an empty array', 0, np.array([])), ('None', 0, None), ('a string', 3, '50'),
        ('numbers of 16 bits', 0, np.array([24.5, 26.25], dtype=np.float16)), ('one of 16 bits', 1, np.float16(26.5)),
        ('a whole number beyond 64 bits', 0, 10 ** 30),
    )))
    found = {}
    for count, (name, inputs) in enumerate(others.items(), 1):
        found[name] = outcome(before, inputs)
        assert outcome(ch.standard_effective_temperature, inputs) == found[name], name
        assert len(with_set_tmp) == count, name
    # Seven of them are errors of set_tmp, of numpy or of numba, as before (those of numba for the numbers that it
    # refuses depend on what the process has compiled, so their type is not fixed here); the others, the SET of set_tmp
    errors = {name: result[0] for name, result in found.items() if result[0] not in (float, np.ndarray)}
    assert set(errors) == {'a posture that set_tmp refuses', 'an empty array', 'None', 'a string', 'numbers of 16 bits',
                           'one of 16 bits', 'a whole number beyond 64 bits'}
    assert errors['a posture that set_tmp refuses'] is ValueError and errors['an empty array'] is ValueError
    # What the function of the two-node model gets
    assert ch._are_numbers(25.0, 25, np.float32(0.1), np.int64(50), np.array([1.1, 1.2]),
                           np.array([[1], [2]], dtype=np.uint8), np.array(25.0, dtype=np.float32), 2 ** 64 - 1,
                           -2 ** 63, np.uint64(25))
    for value in (True, np.True_, None, '25', [25.0], (25.0,), np.array([]), np.array([25.0], dtype=object),
                  np.array([True]), np.array(['25']), np.array([25 + 0j]), 25 + 0j, np.float16(25.0),
                  np.array([25.0], dtype=np.float16), 2 ** 64, -2 ** 63 - 1):
        assert not ch._are_numbers(25.0, value), value
        assert not ch._are_numbers(value, np.array([25.0])), value
    assert ch._TWO_NODE_POSITIONS == ('sitting', 'standing')


def test_the_first_set_of_a_process_chooses_its_function(first_set, monkeypatch):
    import importlib

    pythermalcomfort_models()
    inputs = (np.array([21.0, 27.0]), 24.0, 0.15, 55.0, 1.2, 0.6, 'sitting')
    expected = _set_tmp(*inputs)
    functions = ch._two_node_functions()
    module = importlib.import_module('pythermalcomfort.models.two_nodes_gagge')
    assert functions[0] is module._gagge_two_nodes_optimized

    def first(match=None):
        """The first SET of a process: with the function of the two-node model (and no warning), or with set_tmp and
        the warning that says why."""
        monkeypatch.setattr(ch, '_SET_FUNCTION', None)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            found = ch.standard_effective_temperature(*inputs)
        # The SET is that of set_tmp in every case
        assert np.array_equal(found, expected)
        messages = [str(warning.message) for warning in caught if warning.category is UserWarning]
        if match is None:
            assert messages == [] and _the_function_of_the_two_node_model()
        else:
            assert ch._SET_FUNCTION is ch._set_tmp_set
            [message] = messages
            assert message.startswith('accim calculates the SET with set_tmp of pythermalcomfort ')
            assert match in message and message.endswith(
                'The setpoints and the results are the same; the hooks that calculate the SET by bisection in each '
                'timestep take longer.')
        # The function is chosen once
        chosen = ch._SET_FUNCTION
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            assert np.array_equal(ch.standard_effective_temperature(*inputs), expected)
        assert ch._SET_FUNCTION is chosen

    first()
    # A pythermalcomfort without that function where 4.8.1 has it, and one without that module
    for found in (types.SimpleNamespace(p_sat_torr=functions[1]), ImportError('No module named that')):
        class Importlib:
            @staticmethod
            def import_module(name, found=found):
                assert name in ('pythermalcomfort.models.two_nodes_gagge', 'pythermalcomfort.psychrometrics')
                if isinstance(found, Exception):
                    raise found
                return found

        with monkeypatch.context() as patch:
            patch.setattr(ch, 'importlib', Importlib)
            assert ch._two_node_functions() is None
            first('this pythermalcomfort does not have it where pythermalcomfort 4.8.1 does')
    assert ch._two_node_functions() == functions
    # One whose function takes other arguments
    with monkeypatch.context() as patch:
        patch.setattr(ch, '_two_node_functions', lambda: (lambda tdb, tr: (tdb,), functions[1]))
        first('it failed with the arguments of that of pythermalcomfort 4.8.1 (TypeError: ')
    # One whose function gives another SET, by as little as its last bit
    with monkeypatch.context() as patch:
        patch.setattr(ch, '_two_node_functions',
                      lambda: (lambda *args: (np.nextafter(functions[0](*args)[0], np.inf),), functions[1]))
        first('its SET was not that of set_tmp with the inputs with which accim compares them')
    # And one that calculates the vapour pressure of the air otherwise
    with monkeypatch.context() as patch:
        patch.setattr(ch, '_two_node_functions', lambda: (functions[0], lambda tdb: functions[1](tdb) * (1 + 1e-12)))
        first('its SET was not that of set_tmp with the inputs with which accim compares them')
    # The environment variable: set_tmp itself, without the comparison and without a warning; not with '' or '0'
    for value, with_set_tmp in (('1', True), ('yes', True), ('0', False), ('', False)):
        monkeypatch.setenv(ch.SET_TMP_VARIABLE, value)
        monkeypatch.setattr(ch, '_SET_FUNCTION', None)
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            assert np.array_equal(ch.standard_effective_temperature(*inputs), expected)
        assert (ch._SET_FUNCTION is ch._set_tmp_set) == with_set_tmp
        assert _the_function_of_the_two_node_model() != with_set_tmp
    assert ch.SET_TMP_VARIABLE == 'ACCIM_SET_TMP'


def test_every_set_needs_pythermalcomfort(first_set, monkeypatch):
    pythermalcomfort_models()
    # Once the process has its function of the SET too (the functions of pythermalcomfort that it keeps would work)
    ch.standard_effective_temperature(25.0, 25.0, 0.1, 50.0, 1.1, 0.5)
    chosen = ch._SET_FUNCTION
    assert chosen is not None
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, 'pythermalcomfort', None)
        patch.setitem(sys.modules, 'pythermalcomfort.models', None)
        for _ in range(2):
            with pytest.raises(ImportError, match=r'pip install accim\[comfort\]'):
                ch.standard_effective_temperature(25.0, 25.0, 0.1, 50.0, 1.1, 0.5)
        assert ch._SET_FUNCTION is chosen
        # And in the first SET of a process, which chooses nothing then
        patch.setattr(ch, '_SET_FUNCTION', None)
        with pytest.raises(ImportError, match=r'pip install accim\[comfort\]'):
            ch.standard_effective_temperature(25.0, 25.0, 0.1, 50.0, 1.1, 0.5)
        assert ch._SET_FUNCTION is None


def test_the_bisection_is_that_with_arrays_of_numpy():
    # Indices that grow with the temperature, each of the two with its own curve (as the SET with the air speed of
    # each setpoint): the targets within the range and out of it, several tolerances and numbers of iterations
    rng = np.random.default_rng(81210)
    at_a_limit = within = 0
    for trial in range(3000):
        slopes, offsets, curves = rng.uniform(0.2, 1.5, 2), rng.uniform(-5.0, 5.0, 2), rng.uniform(0.0, 3.0, 2)

        def index(temperatures, slopes=slopes, offsets=offsets, curves=curves):
            return slopes * temperatures + offsets + curves * np.tanh((temperatures - 20.0) / 10.0)

        low = float(rng.uniform(-20.0, 15.0))
        limits = (low, low + float(rng.uniform(5.0, 60.0)))
        heating = float(rng.uniform(-10.0, 45.0))
        targets = (heating, heating + float(rng.uniform(0.1, 30.0)))
        tolerance = [0.05, 0.1, 0.01, 1.0][trial % 4]
        iterations = [20, 20, 5, 1][int(rng.integers(4))]
        found = ch._bisect(index, targets, limits, tolerance, iterations)
        assert found == _bisect_with_arrays(index, targets, limits, tolerance, iterations), (targets, limits)
        assert all(type(value) is float for value in found)
        at_a_limit += sum(value in limits for value in found)
        within += sum(value not in limits for value in found)
    assert at_a_limit > 500 and within > 500
    # An index that is not a number for a target: its temperatures, as those with arrays
    for values in ([np.nan, 1.0], [1.0, np.nan], [np.nan, np.nan]):
        def index(temperatures, values=np.array(values)):
            return temperatures * values

        assert ch._bisect(index, (20.0, 26.0), (10.0, 40.0), 0.05, 20) == _bisect_with_arrays(
            index, (20.0, 26.0), (10.0, 40.0), 0.05, 20)
    # The index gets arrays of two temperatures, of numbers of 64 bits
    shapes = []

    def index(temperatures):
        shapes.append((type(temperatures), temperatures.shape, temperatures.dtype))
        return temperatures

    assert ch._bisect(index, (20, 26), (10, 40), 0.05, 20) == _bisect_with_arrays(index, (20, 26), (10.0, 40.0),
                                                                                  0.05, 20)
    assert set(shapes) == {(np.ndarray, (2,), np.dtype(float))}


def test_the_hooks_give_the_setpoints_that_they_gave(first_set, monkeypatch):
    pythermalcomfort_models()

    def hooks():
        """The hooks of the SET whose setpoints depend on the SET in each timestep, and that of the table."""
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return {
                'bisection': ch.SetSetpointHook(['Z'], 27.0, 21.0, met=1.1, clo=0.5, air_speed=0.1,
                                                method='bisection'),
                'zone': ch.SetSetpointHook(['Z'], 27.0, 21.0, method='bisection', tr_mode='zone', tolerance_k=0.05),
                'fans': ch.SetSetpointHook(['Z'], 28.18, 19.09, met=1.1, clo=0.5, air_speed=0.9, method='bisection',
                                           tr_mode='zone', air_speed_heating=0.1),
                'sun2026': ch.Sun2026SetpointHook(['Z']),
                'sun2026 offset': ch.Sun2026SetpointHook(['Z'], comfort_mode=2, category=90, set_offset=2.5),
                'table': ch.SetSetpointHook(['Z'], 27.0, 21.0, met=1.2, clo=0.7, air_speed=0.2),
            }

    def setpoints(made):
        values = {}
        for name, hook in made.items():
            for humidity, radiant in ((20.0, 31.5), (47.0, 27.3), (55.0, 18.0), (93.0, 24.0), (60.0, 55.0),
                                      (35.0, 2.0)):
                occupants = (None, None, None) if hook.met is not None else (1.06, 0.74, 0.137)
                values[name, humidity, radiant] = (
                    hook.operative_temperatures(humidity, radiant, *occupants),
                    hook.zone_set(radiant - 1.5, radiant, humidity, *occupants))
        values['table'] = made['table'].table
        return values

    new = setpoints(hooks())
    assert _the_function_of_the_two_node_model()
    # As until 2026-12-10: every SET with set_tmp, and the bisection with arrays of numpy
    monkeypatch.setenv(ch.SET_TMP_VARIABLE, '1')
    monkeypatch.setattr(ch, '_SET_FUNCTION', None)
    monkeypatch.setattr(ch, '_bisect', _bisect_with_arrays)
    old = setpoints(hooks())
    assert ch._SET_FUNCTION is ch._set_tmp_set
    assert new == old
    # The setpoints of 36 cases (one of them at a limit of the range of the hook) with the SET of their zones, and a
    # table of 101 relative humidities
    assert len(new) == 37 and len(new['table']) == 101
    assert new['sun2026', 47.0, 27.3][0] == pytest.approx((17.01, 27.45), abs=0.03)
    assert new['sun2026', 60.0, 55.0][0] == (10.0, pytest.approx(22.12, abs=0.03))
    assert new['sun2026', 47.0, 27.3][1] == pytest.approx(27.30, abs=0.01)


#: A simulation with the hook that the model keeps, in a process of its own (the library of the API of EnergyPlus
#: stays loaded in the process that runs it); it prints the function with which the process has calculated the SET
_SIMULATION = """
import sys
from accim.sim import comfort_hooks as ch
from accim.sim.energyplus_api import run_simulation
result = run_simulation(sys.argv[1], sys.argv[2], output_directory=sys.argv[3], output_prefix='run', kept_hook=True)
assert result.success, result.error
print('The SET of this process:', getattr(ch._SET_FUNCTION, 'func', ch._SET_FUNCTION).__name__)
"""


@needs_energyplus
def test_a_simulation_with_the_hook_is_the_same_with_set_tmp(tmp_path, monkeypatch):
    # Measured on 2026-12-10 (EnergyPlus 25.1, pythermalcomfort 4.8.1; the output IDF of comfort standard 24 of the
    # sample model in Seville with full air-conditioning, 15 July, with the outputs at timestep frequency): the hook
    # that the model keeps calculates its setpoints in the timesteps of the day and of its six warm-up days, and in
    # those of the four design days of the sizing and of theirs; the simulation with the function of the two-node model
    # has the results of that with set_tmp, digit by digit
    from accim.sim.accis import load_idf

    pythermalcomfort_models()

    def one_day(path):
        idf = load_idf(path)
        run_period = idf.idfobjects['RunPeriod'][0]
        run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
        run_period.End_Month, run_period.End_Day_of_Month = 7, 15
        idf.save()

    [model] = _add_accis(tmp_path / 'model', monkeypatch, prepare=one_day, output_frequencies=['timestep']).values()
    environment = {name: value for name, value in os.environ.items() if name != ch.SET_TMP_VARIABLE}
    processes = {
        name: subprocess.Popen([sys.executable, '-c', _SIMULATION, str(model), str(EPW), str(tmp_path / name)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(REPO),
                               env=dict(environment, **variable))
        for name, variable in (('two_nodes', {}), ('set_tmp', {ch.SET_TMP_VARIABLE: '1'}))}
    for name, process in processes.items():
        output, errors = process.communicate(timeout=1800)
        assert process.returncode == 0, errors[-3000:]
        function = '_two_node_set' if name == 'two_nodes' else '_set_tmp_set'
        assert f'The SET of this process: {function}' in output, output[-500:]
    results = pd.read_csv(tmp_path / 'two_nodes' / 'run.csv')
    assert len(results) == 24 * 6
    pd.testing.assert_frame_equal(results, pd.read_csv(tmp_path / 'set_tmp' / 'run.csv'), check_exact=True)
    # Every number of the output files of EnergyPlus (their first line has the time of the simulation)
    for name in ('run.eso', 'run.mtr', 'runZsz.csv', 'runMeter.csv'):
        new, old = ((tmp_path / folder / name).read_text(errors='replace').split('\n')[1:]
                    for folder in ('two_nodes', 'set_tmp'))
        assert len(new) > 10 and new == old, name
    # The hook ran: the relative humidity that it read, the SET of the zones that it reports, and its setpoints
    for zone in ZONES:
        for output in (f'EMS:HookRH_{zone} [', f'EMS:SET_{zone} [',
                       f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} ['):
            assert (results[next(c for c in results.columns if c.startswith(output))].iloc[1:] > 0).all(), output
