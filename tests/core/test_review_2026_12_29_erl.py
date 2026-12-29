"""The interpreter of Erl of accim (:mod:`accim.sim.ems.erl`) against EnergyPlus (review of 2026-12-29).

:func:`accim.sim.preview.compute_setpoints`, the backend of the Python API and many tests run the EMS programs with the
interpreter. This test gives the same programs to EnergyPlus 25.1, in a model without zones, and compares the numbers.
In the review, 3,300 random expressions and 600 random programs were equal in both, but for ``@Round`` of the numbers
that an integer of 32 bits does not hold (one of the expressions)."""
import subprocess

import pandas as pd
import pytest

from accim.sim.ems.erl import UNINITIALISED_NUMBER, ErlProgramSet

from .test_outdoor_metric import EPW, _energyplus_with_api, needs_energyplus

VARIABLES = ['set Va = 1', 'set Vb = 0-2.5', 'set Vc = 0.1', 'set Vd = 3', 'set Ve = 0', 'set Vf = 26.123456789012345',
             'set Vnull = NULL']
EXPRESSIONS = [
    # The order of the operators: / * - + == <> <= >= < > ^ && ||, each one from left to right
    '1 + 2 * 3', '10 - 2 - 3', '8 / 2 * 2', '8 * 2 / 4', '1 - 2 + 3', '2 + 1 ^ 2', '2 ^ 3 ^ 2', '7 - 3 == 4',
    '1 < 2 == 1', '3 > 2 < 1', '1 || 0 && 0', '2 * 3 > 5 && 1', '6 / 3 / 2', '2 - 1 * 3 ^ 2', 'Vf * 2 - Vd / 4 + Vc',
    # The minus sign
    '-2 ^ 2', '5 - -2', '3 * (0-2)', '-Vb', '-Va - Vd', '(-Vd) ^ 2', '2 > -1', '6 / (0-3) + 1',
    # The comparisons of real numbers, and && and || with numbers that are not 0 or 1
    '0.1 + 0.2 == 0.3', '0.3 == 0.1 * 3', 'Vc * 3 <= 0.3', '7 == 7.0', '2 && 1', '2 || 0', '1 && 1', '0.5 || 0.5',
    # The constants and Null, whose operations are 0
    'TRUE + 1', 'FALSE', 'On', 'Off', 'PI', 'Vnull == NULL', 'Va == NULL', '(Vnull + 5)', '3 * Vnull + 1',
    # The numbers with exponent
    '1e2', '2.5E-2', '.5 + 4.',
    # The functions, whose arguments are one operand each
    '@Round 2.5', '@Round (0-2.5)', '@Round 0.49999999999999994', '@Round (Vf * 10000) / 10000', '@Round 3 * 2.4',
    '@Round 2147483647.4', '@Round 2147483647.5', '@Round (0-3e9)', '@Mod 7 3', '@Mod Vb 2', '@Max Vb Vc', '@Min Vb Vc',
    '@Abs Vb', '@Exp 1', '@Ln 10', '@Sin 1 + 1', '@Cos Vd', '@ArcSin 0.5', '@ArcCos 0.5', '@DegToRad 90', '@RadToDeg 1',
    '(@Max (@Min 5 Vd) 2) + (@Abs (0-4))',
]
#: Programs whose variables X and Y are the results: blocks one inside another, ELSEIF, WHILE, RUN and RETURN
PROGRAMS = {
    'IfNumber': ['set X = 0', 'if Vb', 'set X = X + 1', 'endif', 'if Ve', 'set X = X + 2', 'else', 'set X = X + 4',
                 'endif', 'if 0.5', 'set X = X + 8', 'endif', 'if Vnull', 'set X = X + 16', 'endif', 'set Y = X'],
    'ElseIf': ['set X = 0', 'if Va > 1', 'set X = 1', 'elseif Va == 1', 'set X = 2', 'elseif Va < 5', 'set X = 3',
               'else', 'set X = 4', 'endif', 'set Y = 0', 'if Va > 1', 'set Y = 1', 'elseif Va > 2', 'set Y = 2',
               'endif'],
    'Nested': ['set X = 0', 'set Y = 0', *[f'if Va == {value}' for value in (1, 1, 1, 1, 2)], 'set X = 1', 'else',
               'set Y = 5', *['endif'] * 5],
    'While': ['set X = 0', 'set Y = 0', 'while X < 10', 'set X = X + 1', 'if @Mod X 2 == 0', 'set Y = Y + X', 'endif',
              'endwhile'],
    'Return': ['set X = 0', 'set Y = 0', 'run SubReturn', 'set X = X + 1'],
    'SubReturn': ['set Y = 1', 'if Va == 1', 'set X = 10', 'return', 'endif', 'set Y = 2'],
}

MODEL = """
Version, 25.1;
SimulationControl, No, No, No, No, Yes;
Building, Erl, 0, Suburbs, 0.04, 0.4, FullExterior, 25, 6;
Timestep, 1;
GlobalGeometryRules, UpperLeftCorner, Counterclockwise, Relative;
RunPeriod, Day, 1, 1, , 1, 1, , Tuesday, Yes, Yes, No, Yes, Yes;
"""


@needs_energyplus
def test_the_interpreter_gives_the_numbers_of_energyplus(tmp_path):
    outputs = {f'E{number}': expression for number, expression in enumerate(EXPRESSIONS)}
    programs = {'Expressions': VARIABLES + [f'set {name} = {expression}' for name, expression in outputs.items()]}
    for name, lines in PROGRAMS.items():
        programs[name] = lines
        if not name.startswith('Sub'):
            programs[f'Keep{name}'] = [f'set {name}_X = X', f'set {name}_Y = Y']
            outputs.update({f'{name}_X': name, f'{name}_Y': name})
    order = [name for name in programs if not name.startswith('Sub')]
    names = ['Va', 'Vb', 'Vc', 'Vd', 'Ve', 'Vf', 'Vnull', 'X', 'Y', *outputs]

    interpreted = ErlProgramSet(programs, global_variables=names)
    for name in order:
        interpreted.run(name)

    objects = [f'EnergyManagementSystem:GlobalVariable, {", ".join(names)};']
    objects += [f'EnergyManagementSystem:Program, {name}, {", ".join(lines)};' for name, lines in programs.items()]
    objects.append('EnergyManagementSystem:ProgramCallingManager, All, BeginTimestepBeforePredictor, '
                   f'{", ".join(order)};')
    for name in outputs:
        objects += [f'EnergyManagementSystem:OutputVariable, Out {name}, {name}, Averaged, ZoneTimestep;',
                    f'Output:Variable, *, Out {name}, Timestep;']
    model = tmp_path / 'model.idf'
    model.write_text(MODEL + '\n'.join(objects) + '\n', encoding='utf-8')
    energyplus = _energyplus_with_api() / 'energyplus.exe'
    result = subprocess.run([str(energyplus), '-d', str(tmp_path / 'out'), '-p', 'run', '-s', 'C', '-r', '-w', str(EPW),
                             str(model)], capture_output=True, text=True)
    errors = (tmp_path / 'out' / 'runout.err').read_text(encoding='latin-1') if result.returncode else ''
    assert result.returncode == 0, errors[-3000:] or result.stdout[-3000:]
    table = pd.read_csv(tmp_path / 'out' / 'run.csv')

    different = {}
    for name, text in outputs.items():
        [column] = [column for column in table.columns if column.strip().startswith(f'EMS:Out {name} [')]
        values = sorted(set(table[column]))
        value = interpreted.value(name)
        # An operation with Null gives a number that is not set, which EnergyPlus reports as 0
        number = 0.0 if value is UNINITIALISED_NUMBER else value
        if values != pytest.approx([number], rel=1e-12, abs=1e-12):
            different[text] = values, value
    assert not different
