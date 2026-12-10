# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The arguments of the setpoints of a hook that a model keeps, with which the hook can be made again from the model
(the entry "A4 and A6: the setpoints of the ATHB and of the SET in the model" of ``TODO.md``; since accim 1.2.0, for
the setpoints of the SET, of comfort standard 24, of the ATHB and of the PMV of :mod:`accim.sim.comfort_hooks`).

The hooks of :mod:`accim.sim.comfort_hooks` are Python objects: until now, their arguments (the setpoints of the SET,
the metabolic rate, the clothing insulation, the air speed...) were only in the object that the function that prepared
the model returned, so a model could not be simulated again without it, and nothing that works with the files of the
models (the workers of the parametric module, which read each model from its file in another process, for instance)
could make it. The model now keeps them as the lines of an EMS program, ``HookArguments``, that no program calling
manager and no other program runs: one line ``set HookArg_<argument> = <number>`` for each argument (:data:`PROGRAM`,
:data:`PREFIX`). EnergyPlus reads the program and never runs it, so its variables, local to it, are never set, and the
results of the model do not change; so the backend of the Python API of EnergyPlus
(:mod:`accim.sim.energyplus_api`), which runs the programs of the calling managers only. The lines are those of the
programs ``SetInputData_<zone>`` of the ACCIS (:mod:`accim.sim.ems.inputs`), so the arguments are read and changed as
the inputs of the ACCIS are.

This module keeps and reads numbers by their names: what each one means (the kind of the hook, the codes of the
arguments that are not numbers, and the arguments that are not kept because the model itself gives them, such as the
zones and the People objects) is in :mod:`accim.sim.comfort_hooks` (``hook_from_model``, ``modify_set_setpoints``,
``modify_athb_setpoints``, ``modify_pmv_hook_setpoints``).
The arguments whose value is None are not kept: an argument without its line is None.
"""

import os
import re
from typing import Any, Dict, List, Mapping, Optional, Union

__all__ = ['PREFIX', 'PROGRAM', 'hook_arguments', 'hook_arguments_of_file', 'program_lines', 'set_hook_arguments']

#: The EMS program with the arguments of the hook of a model, which nothing runs
PROGRAM = 'HookArguments'
#: The variable of each argument in the lines of the program is this prefix and the name of the argument
PREFIX = 'HookArg_'


def _number(value: Any) -> str:
    """A number in an Erl line, as accim writes the numbers of the EMS programs
    (:func:`accim.sim.ems.erl.format_number`: the shortest digits that give the same float, so that the number read is
    the number kept)."""
    from accim.sim.ems.erl import format_number

    if isinstance(value, bool):
        value = int(value)
    try:
        return format_number(value)
    except (TypeError, ValueError):
        raise ValueError(f'The arguments that a model keeps are finite numbers, not {value!r}.') from None


def program_lines(values: Mapping[str, Any]) -> List[str]:
    """The lines of the program HookArguments for some arguments: ``set HookArg_<argument> = <number>`` for each one
    that is not None, in their order.

    :param values: The arguments, by name (letters, digits and underscores, as the variables of Erl).
    :raises ValueError: If a name is not valid for a variable of Erl, or a value is not a finite number.
    """
    lines = []
    for name, value in values.items():
        if not re.fullmatch(r'[A-Za-z0-9_]+', str(name)):
            raise ValueError(f'{name!r} is not a valid name for an argument that a model keeps (letters, digits and '
                             f'underscores).')
        if value is not None:
            lines.append(f'set {PREFIX}{name} = {_number(value)}')
    return lines


def set_hook_arguments(idf, values: Mapping[str, Any]) -> None:
    """Keep in a model the arguments of the setpoints of its hook, in place of those that it keeps (see the module):
    the program HookArguments, with one line for each argument that is not None.

    :param idf: The model (eppy), changed in place.
    :param values: The arguments (numbers, or None for those that are not kept), by name.
    :raises ValueError: If a name is not valid, a value is not a finite number, or all the values are None.
    """
    from accim.sim.ems.programs import add_program, set_program_lines

    lines = program_lines(values)
    if not lines:
        raise ValueError('There are no arguments to keep in the model.')
    existing = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    if existing is None:
        add_program(idf, PROGRAM, lines)
    else:
        set_program_lines(existing, lines)


def _values(lines) -> Dict[str, Any]:
    """The arguments of the lines ``set HookArg_<argument> = <number>`` of a program, by name."""
    from accim.sim.ems.inputs import _SET_LINE, _value

    prefix = PREFIX.upper()
    values: Dict[str, Any] = {}
    for line in lines:
        match = _SET_LINE.match(str(line))
        if match and match.group(1).upper().startswith(prefix):
            value = _value(match.group(2))
            if isinstance(value, (int, float)):
                values[match.group(1)[len(PREFIX):]] = value
    return values


def hook_arguments(idf) -> Optional[Dict[str, Any]]:
    """The arguments of the setpoints of the hook that a model keeps (see the module), by name; None if it keeps none
    (a model without the setpoints of a hook, or prepared by a function or a version of accim that did not keep
    them).

    :param idf: The model (eppy).
    """
    program = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    if program is None:
        return None
    return _values(program.fieldvalues[2:])


#: The comments of an IDF file, and the program HookArguments in its text without them (the fields after its name)
_COMMENT = re.compile(r'!.*')
_PROGRAM_IN_FILE = re.compile(rf'(?:\A|;)\s*EnergyManagementSystem:Program\s*,\s*{re.escape(PROGRAM)}\s*,([^;]*);',
                              re.IGNORECASE)


def hook_arguments_of_file(path: Union[str, os.PathLike]) -> Optional[Dict[str, Any]]:
    """The arguments of the setpoints of the hook that the model of an IDF file keeps, as :func:`hook_arguments`, read
    from the text of the file, without eppy, so whatever its EnergyPlus version is (as
    :func:`accim.sim.ems.hook_setpoints.hook_zones_of_file`); None if it keeps none or the file cannot be read.

    :param path: The path of the IDF file.
    """
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as file:
            text = file.read()
    except OSError:
        return None
    match = _PROGRAM_IN_FILE.search(_COMMENT.sub('', text))
    if match is None:
        return None
    return _values(line.strip() for line in match.group(1).split(','))
