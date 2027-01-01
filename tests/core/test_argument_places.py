"""The arguments of accim 1.1.0 keep their places in the functions, methods and classes of now.

A script may give them by position, and an argument added between them takes the value of the next one without an error:
the argument ``show``, before ``set_facecolor`` in the figures of Table during the development of accim 1.2.0, took the
colour of the background. The new arguments go after those of accim 1.1.0 (or after a ``*``).

``golden/argument_places_1_1_0.json`` has the positional arguments, in order, of the public functions, methods and
classes of the modules that the guides and the notebooks use, with two or more of them, as ``inspect`` gives them for
the released accim 1.1.0. It does not change with accim.
"""
import importlib
import inspect
import json
from pathlib import Path

import pytest

PLACES = json.loads((Path(__file__).parent / 'golden' / 'argument_places_1_1_0.json').read_text(encoding='utf-8'))
#: The arguments with another name in the same place, whose old name works with a warning (section 9.5 of the guide)
RENAMED = {'accim.data.preprocessing.rename_epw_files': {'filelist': 'epw_files'}}


def _places(module, name):
    """The arguments that can be given by position, in order, without the ``self`` of the methods."""
    value = importlib.import_module(module)
    for part in name.split('.'):
        value = getattr(value, part)
    places = [argument.name for argument in inspect.signature(value).parameters.values()
              if argument.kind in (argument.POSITIONAL_ONLY, argument.POSITIONAL_OR_KEYWORD)]
    return places[1:] if places[:1] == ['self'] else places


@pytest.mark.parametrize('module', sorted(PLACES))
def test_the_arguments_of_accim_1_1_0_keep_their_places(module):
    moved = {}
    for name, arguments in PLACES[module].items():
        renamed = RENAMED.get(f'{module}.{name}', {})
        before = [renamed.get(argument, argument) for argument in arguments.split()]
        now = _places(module, name)
        if now[:len(before)] != before:
            moved[name] = [(old, new) for old, new in zip(before, now + [None] * len(before)) if old != new]
    assert not moved, f'(argument of accim 1.1.0, argument of now in its place): {moved}'
