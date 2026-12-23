"""The markers shared by all the tests.

``energyplus`` marks the tests that are skipped without an EnergyPlus installation (their ``skipif`` says so): they
read models with its IDD or simulate, and take most of the time of a run. Leave them out with::

    python -m pytest -m "not energyplus"
"""
import pytest

ENERGYPLUS = 'energyplus'


def pytest_configure(config):
    config.addinivalue_line('markers', f'{ENERGYPLUS}: the test needs an EnergyPlus installation (its IDD, or to '
                                       f'simulate); deselect with -m "not {ENERGYPLUS}"')


def pytest_collection_modifyitems(config, items):
    for item in items:
        reasons = ' '.join(str(marker.kwargs.get('reason', '')) for marker in item.iter_markers(name='skipif'))
        if 'energyplus' in reasons.lower():
            item.add_marker(getattr(pytest.mark, ENERGYPLUS))
