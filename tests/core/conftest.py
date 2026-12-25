"""Shared options and fixtures of tests/core."""
import os
from pathlib import Path

import pytest

#: A model of EnergyPlus 25.1 of the package, the version of most of the models that these tests read
_MODEL_25_1 = (Path(__file__).resolve().parents[2] / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
               / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')


def pytest_addoption(parser):
    parser.addoption('--update-golden', action='store_true', default=False,
                     help='Write the golden files of tests/core again instead of comparing with them.')


@pytest.fixture(scope='session')
def update_golden(request):
    """Whether the tests write their golden files again (``--update-golden`` or ``ACCIM_UPDATE_GOLDEN=1``)."""
    from_env = os.environ.get('ACCIM_UPDATE_GOLDEN', '').strip().lower() not in ('', '0', 'false', 'no')
    return bool(request.config.getoption('--update-golden', default=False)) or from_env


@pytest.fixture(scope='session', autouse=True)
def idd_of_the_session():
    """Read a model of EnergyPlus 25.1 before the first test of tests/core, where that version is installed.

    eppy reads all the models of a Python session with one IDD, that of the first one, and ``load_idf`` and
    ``AddAccis`` refuse a model of another EnergyPlus version than that of the IDD of the session. Most of these tests
    read models of 25.1 with them; a few read the sample model of 25.2 with ``read_model`` of ``_optional.py``, which
    takes the IDD that there is. So the tests passed or failed by which model their process read first: with the
    files in their alphabetical order in one process, one of 25.1 (``test_addaccis_*.py``); in a process that began
    with ``test_apmv_defaults.py``, the model of 25.2, and the 104 tests after it that read a model of 25.1 failed
    ("eppy is already using the IDD...", found on 2026-12-23 in a run of the suite in four processes). With this
    fixture the IDD of the session is that of 25.1 whatever the order of the files and their split in processes
    (pytest-xdist, or a run of some files).
    """
    from eppy.modeleditor import IDF

    from accim.energyplus import idd_path

    if IDF.getiddname() is None and _MODEL_25_1.exists() and Path(idd_path('25.1')).exists():
        from accim.sim.accis import load_idf

        load_idf(_MODEL_25_1)
