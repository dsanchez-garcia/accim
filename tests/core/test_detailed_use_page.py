"""Tests that keep the user guide (docs/source/4_detailed use.md) and the code together.

The tables and lists of the page repeat what the signatures and constants of the code have, and what is added to the
code does not get into them by itself: the arguments of the limiter of the drift of the setpoints (``drift_mode``...)
were neither in the table of the arguments of ``AddAccis`` nor in the list of those of ``zone_arguments``.
"""
import ast
import inspect
import re
from pathlib import Path

import pytest

from accim.constants import EN16798_TABLE_B2, EN16798_TABLE_B5
from accim.sim import accis
from accim.sim.arguments import LEGACY_ARGUMENT_NAMES
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.sim.ems.inputs import INPUT_VARIABLES, ZONE_ARGUMENTS
from accim.sim.ems.setpoint_lines import ROUNDING
from accim.sim.ems.standard_lines import BUILT_IN_METRICS, WEATHER_FILE_METRICS
from accim.sim.generation import generates_output_idf
from accim.sim.standards import COMFORT_STANDARDS

PAGE = Path(__file__).resolve().parents[2] / 'docs' / 'source' / '4_detailed use.md'
ARGUMENTS_TABLE = '| Argument | Name in accim 0.x |'
CATEGORIES = ['I', 'II', 'III', 'IV']

pytestmark = pytest.mark.skipif(not PAGE.exists(), reason='needs the documentation of the repository')


def _lines():
    return PAGE.read_text(encoding='utf-8').splitlines()


def _table(header):
    """The rows of the table of the page whose header begins so, each one as the list of its cells."""
    lines = _lines()
    first = next(index for index, line in enumerate(lines) if line.startswith(header))
    rows = []
    for line in lines[first + 2:]:
        if not line.startswith('|'):
            break
        rows.append([cell.strip() for cell in line.strip()[1:-1].split('|')])
    return rows


def _section(anchor):
    """The text of the section of the page that has this anchor, up to the next heading."""
    lines = _lines()
    first = lines.index(f'({anchor})=') + 2
    # The comments of the examples begin with one #
    last = next(index for index, line in enumerate(lines) if index >= first and re.match('##+ ', line))
    return '\n'.join(lines[first:last])


def _names(cell):
    return re.findall(r'`(\w+)`', cell)


def _decimals(value):
    return [float(number) for number in re.findall(r'\d+\.\d+', str(value))]


def _arguments(function):
    """The arguments of a function and their defaults, the tuples as the lists that the page has."""
    return {name: list(parameter.default) if isinstance(parameter.default, tuple) else parameter.default
            for name, parameter in inspect.signature(function).parameters.items() if name != 'self'}


def _defaults(cell, number):
    """The defaults that a cell of the table gives to its arguments: None if they are asked, or one for all of them."""
    if cell.startswith(('asked', 'all the IDFs')):
        return [None] * number
    values = [ast.literal_eval(value.strip('`')) for value in re.sub(r' \([^)]*\)', '', cell).split(', ')]
    return values * number if len(values) == 1 else values


def test_the_table_of_the_arguments_has_those_of_add_accis_with_their_defaults():
    found = {}
    for cells in _table(ARGUMENTS_TABLE):
        names = _names(cells[0])
        defaults = _defaults(cells[-1], len(names))
        assert len(defaults) == len(names), cells
        found.update(zip(names, defaults))

    assert found == _arguments(accis.AddAccis.__init__)


def test_the_table_of_the_arguments_has_their_names_of_accim_0_and_of_the_ems():
    for cells in _table(ARGUMENTS_TABLE):
        for name in _names(cells[0]):
            if 'in the EMS' in cells[1]:
                others = {item.variable for item in INPUT_VARIABLES if item.argument == name}
                assert others, f'{name} is not an input of the EMS'
            else:
                others = {old for old, new in LEGACY_ARGUMENT_NAMES.items() if new == name}
            assert others <= set(_names(cells[1])), name


def test_the_section_of_zone_arguments_has_the_arguments_of_a_zone():
    text = _section('zone-arguments')
    # It names those of the custom model by the first ones ('custom_slope, custom_intercept...')
    names = [name for name in ZONE_ARGUMENTS if not name.startswith('custom_')]

    assert not [name for name in names if f'`{name}`' not in text]


def test_the_table_of_the_comfort_standards_has_the_names_of_the_output_idfs():
    found = {int(cells[0]): cells[1].split(' (')[0] for cells in _table('| comfort_standard | Name |')}

    # Those of 100 or more are of the registry of the session
    assert found == {number: standard.label for number, standard in COMFORT_STANDARDS.items() if number < 100}


@pytest.mark.parametrize('header, constant', [
    ('| Category | Residential: minimum / maximum', EN16798_TABLE_B2),
    ('| Category | Residential (°C)', EN16798_TABLE_B2),
    ('| Category | Residential: heating season', EN16798_TABLE_B5),
])
def test_the_ranges_of_en_16798_1_are_those_of_the_constants(header, constant):
    found = {}
    for category, residential, office in _table(header):
        number = 1 + CATEGORIES.index(re.search('[IV]+', category).group())
        found['residential', number], found['office', number] = _decimals(residential), _decimals(office)

    assert found == {key: _decimals(value) for key, value in constant.items()}


def test_the_table_of_the_outdoor_means_has_those_that_the_ems_calculates():
    found = {}
    for standards, mean, metric, _ in _table('| ComfStand | Mean outdoor temperature |'):
        for number in (int(number) for number in standards.split(', ')):
            assert number not in found
            # The α of the exponential means, and the days of the arithmetic one
            alpha, days = re.search(r'α = (0\.\d+)', mean), re.search(r'(\d+) days', metric)
            found[number] = (*(_names(metric) or [metric.split(',')[0]])[-1:], alpha and float(alpha.group(1)),
                             days and int(days.group(1)))

    def expected(name, alpha, days):
        return name, alpha if name == 'rmot_alpha' else None, days if name == 'ndrm' else None

    assert set(found) == {number for number in COMFORT_STANDARDS if 0 < number < 22 or number == 23}
    for number, (name, alpha, days) in found.items():
        alpha = alpha if name == 'rmot_alpha' else None
        assert (name, alpha, days) == (
            expected(*BUILT_IN_METRICS[number]) if number in BUILT_IN_METRICS
            else expected(*WEATHER_FILE_METRICS[number]) if number in WEATHER_FILE_METRICS
            else ('RMOT' if number == 1 else 'PMOT', None, None)), number


def test_the_examples_of_the_accuracy_of_the_setpoints():
    [text] = [line for line in _lines() if line.startswith('-   setpoint_accuracy (SetpointAcc)')]
    programs = {'Rounding': list(ROUNDING)}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    # The limits of the comfort band, the tolerance and the accuracy of each example, and what the page says of it
    for cooling, heating, tolerance, accuracy, said in ((27.46, 20.46, 0.1, 1, '27 and 21'),
                                                        (26.0, 23.0, 0.1, 10, '25.8 and 23.1'),
                                                        (26.0, 23.0, 0.0, 1, '25 and 23')):
        for name, value in dict(ACST=cooling - tolerance, AHST=heating + tolerance, SetpointAcc=accuracy).items():
            erl.set(name, value)
        erl.run('Rounding')
        assert f"{erl.get('roundedACST'):g} and {erl.get('roundedAHST'):g}" == said and said in text


def test_every_comfort_standard_of_the_examples_gives_an_output_idf():
    pattern = r'comfort_standard=\[([\d, ]+)\],\s+category=\[([\d, ]+)\],\s+comfort_mode=\[([\d., ]+)\]'
    examples = [[ast.literal_eval(f'[{values}]') for values in example]
                for example in re.findall(pattern, '\n'.join(_lines()))]

    assert examples
    for standards, categories, modes in examples:
        for standard in (number for number in standards if number < 100):
            assert any(generates_output_idf(standard, category, mode) for category in categories for mode in modes), (
                f'comfort_standard={standards}, category={categories}, comfort_mode={modes}: none with {standard}')


def test_the_docstring_of_add_accis_has_every_argument():
    found = re.findall(r'^ *:param (\w+):', accis.AddAccis.__doc__, re.MULTILINE)

    assert sorted(found) == sorted(_arguments(accis.AddAccis.__init__))
