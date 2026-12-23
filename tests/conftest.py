"""The markers shared by all the tests, and the tests that need an EnergyPlus version that is not installed.

``energyplus`` marks the tests that are skipped without an EnergyPlus installation (their ``skipif`` says so): they
read models with its IDD or simulate, and take most of the time of a run. Leave them out with::

    python -m pytest -m "not energyplus"

Other tests read a model with eppy, which needs the IDD of the EnergyPlus version of the model, without a ``skipif``
that says it: where that version is not installed they stop with the ``FileNotFoundError`` of
``accim.energyplus.find_energyplus``, and are reported as skipped, with that message, instead of as failed (the first
run of the tests on GitHub, on 2026-12-23, failed with 20 of them).
"""
import re

import pytest

ENERGYPLUS = 'energyplus'
#: The error of accim.energyplus.find_energyplus for a version that is not installed
_NOT_INSTALLED = re.compile(r'EnergyPlus \d+\.\d+ was not found in ')


def pytest_configure(config):
    config.addinivalue_line('markers', f'{ENERGYPLUS}: the test needs an EnergyPlus installation (its IDD, or to '
                                       f'simulate); deselect with -m "not {ENERGYPLUS}"')


def pytest_collection_modifyitems(config, items):
    for item in items:
        reasons = ' '.join(str(marker.kwargs.get('reason', '')) for marker in item.iter_markers(name='skipif'))
        if 'energyplus' in reasons.lower():
            item.add_marker(getattr(pytest.mark, ENERGYPLUS))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    error = call.excinfo
    if (report.failed and error is not None and error.errisinstance(FileNotFoundError)
            and _NOT_INSTALLED.search(str(error.value))):
        # In the test or in one of its fixtures: the test needs an installation that this computer does not have
        report.outcome = 'skipped'
        report.longrepr = (item.location[0], item.location[1], f'Skipped: {error.value}')
