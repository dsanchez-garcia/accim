"""The markers and the writer of the models shared by all the tests, and the tests that need an EnergyPlus version that
is not installed.

``energyplus`` marks the tests that are skipped without an EnergyPlus installation (their ``skipif`` says so): they
read models with its IDD or simulate, and take most of the time of a run. Leave them out with::

    python -m pytest -m "not energyplus"

Other tests read a model with eppy, which needs the IDD of the EnergyPlus version of the model, without a ``skipif``
that says it: where that version is not installed they stop with the ``FileNotFoundError`` of
``accim.energyplus.find_energyplus``, or with that of besos (``get_building``), and are reported as skipped, with that
message, instead of as failed (the first run of the tests on GitHub, on 2026-12-23, failed with 20 of them, and that of
2027-01-01 with the four that read their model with besos).
"""
import re
from pathlib import Path

import pytest

ENERGYPLUS = 'energyplus'
#: The folders whose tests read models of EnergyPlus 25.1, but for the numbered files, whose models are of 9.6
_FOLDERS_OF_25_1 = ('core', 'parametric_and_optimisation')
_MODEL_25_1 = (Path(__file__).resolve().parents[1] / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
               / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
#: The errors of accim.energyplus.find_energyplus and of besos for a version that is not installed, by their classes
_NOT_INSTALLED = {'FileNotFoundError': re.compile(r'EnergyPlus \d+\.\d+ was not found in '),
                  'InstallationError': re.compile(r'Could not locate EnergyPlus V\d')}
#: The tests of the writer of the models, which compare that of eppy with that of accim
_WRITER_TESTS = ('test_idf_writer', 'test_parametric_idf_writer')


def pytest_configure(config):
    config.addinivalue_line('markers', f'{ENERGYPLUS}: the test needs an EnergyPlus installation (its IDD, or to '
                                       f'simulate); deselect with -m "not {ENERGYPLUS}"')


def pytest_collection_modifyitems(config, items):
    for item in items:
        reasons = ' '.join(str(marker.kwargs.get('reason', '')) for marker in item.iter_markers(name='skipif'))
        if 'energyplus' in reasons.lower():
            item.add_marker(getattr(pytest.mark, ENERGYPLUS))


@pytest.fixture(scope='session', autouse=True)
def idd_of_the_session(request):
    """Read a model of EnergyPlus 25.1 before the first test, where that version is installed.

    eppy reads all the models of a Python session with one IDD, that of the first one, and ``load_idf`` and
    ``AddAccis`` refuse a model of another EnergyPlus version than that of the IDD of the session. Most of the tests
    read models of 25.1 with them; a few read the sample model of 25.2 with ``read_model`` of ``core/_optional.py``,
    which takes the IDD that there is. So the tests passed or failed by which model their process read first: with the
    files in their alphabetical order in one process, one of 25.1 (``test_addaccis_*.py``); in a process that began
    with ``test_apmv_defaults.py``, the model of 25.2, and the 104 tests after it that read a model of 25.1 failed
    ("eppy is already using the IDD...", found on 2026-12-23 in a run of the suite in four processes). The tests of
    the parametric module did not have this fixture until 2026-12-31, and 13 of them failed after that model. With it
    the IDD of the session is that of 25.1 whatever the order of the files and their split in processes (pytest-xdist,
    or a run of some files).
    """
    if any(item.path.parent.name not in _FOLDERS_OF_25_1 or item.path.name[0].isdigit()
           for item in request.session.items):
        return
    try:
        from eppy.modeleditor import IDF

        from accim.energyplus import idd_path
    except ImportError:  # Without eppy no test reads a model
        return
    if IDF.getiddname() is None and _MODEL_25_1.exists() and Path(idd_path('25.1')).exists():
        from accim.sim.accis import load_idf

        load_idf(_MODEL_25_1)


@pytest.fixture(scope='module', autouse=True)
def idf_writer_of_accim(request):
    """Write the models of the tests (``saveas`` and ``idfstr`` of eppy) as accim writes its own, in the context
    :func:`accim.sim.accis.units_from_table`: the same text, in a fraction of the time of eppy 0.6 (0.2 s instead of
    24 s for the sample model of two zones, measured on 2026-12-26; many tests write several). The tests of the writer
    itself (``_WRITER_TESTS``), which check that the text is the same, keep that of eppy."""
    if request.module.__name__.rsplit('.', 1)[-1] in _WRITER_TESTS:
        yield
        return
    try:
        from accim.sim.accis import units_from_table
    except ImportError:  # Without eppy or besos no test writes a model
        yield
        return
    with units_from_table():
        yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    error = call.excinfo
    if (report.failed and error is not None and error.typename in _NOT_INSTALLED
            and _NOT_INSTALLED[error.typename].search(str(error.value))):
        # In the test or in one of its fixtures: the test needs an installation that this computer does not have
        report.outcome = 'skipped'
        report.longrepr = (item.location[0], item.location[1], f'Skipped: {error.value}')
