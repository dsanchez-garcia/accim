"""Tests for the package accim.utils, which was a single module before accim 1.0.0.

Its functions are in submodules that are imported when a function is used, so that accim.sim does not
import besos (which takes long to import) to read the occupants of the models. All the functions can still
be imported from accim.utils.
"""
import subprocess
import sys
from pathlib import Path

import pytest

import accim
import accim.utils
from accim.energyplus import idd_path
from accim.utils import get_idd_path_from_ep_version

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('name', accim.utils.__all__)
def test_every_name_can_be_imported_from_accim_utils(name):
    value = getattr(accim.utils, name)

    module = sys.modules[f'accim.utils.{accim.utils._SUBMODULES[name]}']
    assert getattr(module, name) is value


def test_functions_of_besos_that_accim_0x_imported():
    pytest.importorskip('besos')
    from accim.utils import get_building

    assert get_building.__module__ == 'besos.eppy_funcs'


def test_unknown_names():
    with pytest.raises(AttributeError, match="has no attribute 'nothing'"):
        accim.utils.nothing
    with pytest.raises(ImportError):
        from accim.utils import nothing  # noqa: F401


def test_accim_sim_does_not_import_besos():
    script = ('import sys, accim.sim.accis, accim.utils.people; '
              'print(sorted(m for m in ("besos", "geomeppy", "matplotlib") if m in sys.modules))')
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, cwd=REPO, timeout=120)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == '[]'


def test_get_idd_path_from_ep_version_accepts_the_old_argument_name():
    # The IDD of the installation, or that of the default folder of the installer of each operating system
    assert get_idd_path_from_ep_version('25.1') == idd_path('25.1')
    assert get_idd_path_from_ep_version('25.1').endswith('/Energy+.idd')
    with pytest.warns(DeprecationWarning, match='EnergyPlus_version -> energyplus_version'):
        assert get_idd_path_from_ep_version(EnergyPlus_version='26.2') == idd_path('26.2')


def test_subpackages_are_attributes_of_accim():
    # ``import accim`` imports nothing else, and the subpackages are imported when they are first used
    script = ('import sys, accim; loaded = "accim.utils" in sys.modules; '
              'print(loaded, accim.utils.reduce_runtime.__module__)')
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, cwd=REPO, timeout=120)

    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['False', 'accim.utils.editing']
    with pytest.raises(AttributeError, match="has no attribute 'nothing'"):
        accim.nothing
