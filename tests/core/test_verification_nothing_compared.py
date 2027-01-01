"""Tests for what :func:`accim.utils.verification.verify_accim_simulation` says when its checks compare nothing: it
does not say that they passed."""
import warnings
from types import SimpleNamespace

import numpy as np
import pytest

from accim.utils import verification

from .test_verification import _frame, _timestamps


@pytest.fixture
def verify(monkeypatch):
    """verify_accim_simulation of a model without the programs of the ACCIS, with an output of a day, and the lines of
    the summary of the checks given by their functions: its result and its warnings."""
    timestamps = _timestamps(begin='07/01', days=1, timesteps_per_hour=1)
    frame = _frame(timestamps, {('Environment', 'Site Outdoor Air Drybulb Temperature', 'C'): np.zeros(24)})
    monkeypatch.setattr(verification, 'read_eso_using_readvarseso',
                        lambda **keywords: {'data': {'Hourly': frame}, 'metadata': {}})
    monkeypatch.setattr('accim.sim.accis.load_idf',
                        lambda path: SimpleNamespace(idfobjects={'EnergyManagementSystem:Program': []}))

    def run(lines=(), **arguments):
        for name in ('_setpoints_not_met', '_window_mismatches', '_hvac_off_mismatches', '_pmv_window_mismatches',
                     '_pmv_index_mismatches', '_setpoint_mismatches', '_setpoint_limit_mismatches',
                     '_long_term_mismatches'):
            monkeypatch.setattr(verification, name, lambda *a, name=name: ([], list(dict(lines).get(name, ()))))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            result = verification.verify_accim_simulation('run.eso', 'model.idf', **arguments)
        return result, [str(item.message) for item in caught]

    return run


def test_nothing_compared_is_not_passed(verify, capsys):
    result, [message] = verify()
    output = capsys.readouterr().out
    assert result.empty and result.attrs['compared'] is False
    assert 'All checks passed' not in output and message in output
    assert message.startswith('Nothing was compared') and 'no programs of the ACCIS' in message
    assert 'Check 4 (the setpoints) needs the weather file' in message
    # The reasons of the checks
    result, [message] = verify({'_window_mismatches': ['  Not checked: it needs the outputs at timestep frequency.'],
                                '_setpoint_mismatches': ["  'Z1' Check4_ACST (x): 0 mismatch(es) in 0 timesteps",
                                                         "  'Z2': not checked (why)."]}, epw='Seville.epw')
    assert not result.attrs['compared'] and 'All checks passed' not in capsys.readouterr().out
    assert 'it needs the outputs at timestep frequency' in message and "'Z2': not checked (why)" in message
    assert 'needs the weather file' not in message


def test_what_is_not_checked_is_not_passed(verify, capsys):
    compared = "  'Z1' Check4_ACST (x): 0 mismatch(es) in 24 timesteps"
    result, messages = verify({'_setpoints_not_met': ['  Not checked: no operative temperature of the zones.'],
                               '_setpoint_mismatches': [compared, "  'Z2': not checked, without its outputs."]},
                              epw='Seville.epw')
    output = capsys.readouterr().out
    assert result.empty and result.attrs['compared'] is True and messages == []
    assert result.attrs['not_checked'] == ['Not checked: no operative temperature of the zones.',
                                           "'Z2': not checked, without its outputs."]
    assert 'All checks passed' not in output
    assert 'but not everything was checked: 2 line(s) of the summary above say what and why' in output


@pytest.mark.parametrize('line', [
    "  'Z1' Check4_ACST (x): 0 mismatch(es) in 24 timesteps",
    "  'W1' Check2_OpeningFactor (x): 0 mismatch(es) in 143 timesteps; open in 3",
    "  'Z1' Check1_Cooling (cooled and above its cooling setpoint by more than 0.1 °C): 0 of 24 hours",
])
def test_the_checks_that_compare_something_pass(verify, capsys, line):
    result, messages = verify({'_window_mismatches': [line]})
    assert result.empty and result.attrs['compared'] is True and messages == []
    assert result.attrs['not_checked'] == []
    assert 'All checks passed. No mismatches detected.' in capsys.readouterr().out


@pytest.mark.parametrize('lines, last', [
    (["  'W1' Check2_OpeningFactor (x): 0 mismatch(es) in 143 timesteps; open in 3"],
     '0 mismatch(es) of the operation of the windows.'),
    (["  'W1' Check2_OpeningFactor (x): 0 mismatch(es) in 143 timesteps; open in 3",
      "  'W2': not checked, without its outputs.", '  Not checked: it needs the outputs at timestep frequency.'],
     '0 mismatch(es) of the operation of the windows in what was checked: 2 line(s) above say what was not, and why.'),
])
def test_the_summary_of_the_verifier_says_what_it_did_not_check(verify, lines, last):
    verify({'_window_mismatches': lines})  # (it gives their functions those lines)
    assert verification.AccimSimulationVerifier('run.eso', 'model.idf').summary.splitlines()[-1] == last
