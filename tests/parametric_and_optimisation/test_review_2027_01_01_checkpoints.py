"""A study that goes on from a checkpoint made with another plan."""
import pytest

from .test_parametric_batch_checkpoint import _run_plan, _study


def test_the_rows_of_two_plans_whose_values_differ_little(tmp_path, monkeypatch):
    """The sample 0.5002 is not the 0.5001 of the checkpoint."""
    sim, calls = _study(monkeypatch)
    _run_plan(sim, [0.5001, 0.6], tmp_path, checkpoint_every_batch=True)
    calls.clear()
    with pytest.raises(ValueError, match='another plan: none of the 2 rows'):
        _run_plan(sim, [0.5002, 0.7], tmp_path, resume_from_checkpoint=True)
    results, said = _run_plan(sim, [0.5002, 0.6], tmp_path, resume_from_checkpoint=True)
    assert '1 of its 2 rows are in it' in said
    assert results['x'].tolist() == [0.5002, 0.6] and calls == [0.5002]
