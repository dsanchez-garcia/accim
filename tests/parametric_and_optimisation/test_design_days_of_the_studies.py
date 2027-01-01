"""The warning of the design days that are much milder than the weather files (accim.sim.design_days) in the functions
of the parametric module that simulate: once for each call, before its simulations, with the weather files of each
model. tests/core/test_design_days.py has those of the warning, of run_ep and of AddAccis."""
import copy
import warnings
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation.main import OptimisationSimulation
from accim.sim import design_days

from ..core.test_design_days import MODEL, _epw
from .test_normalisation_multi_idf import _DummyProblem, _fake_building, _fake_worker, _new_parametric
from .test_optimisation_checkpoint_resume import (
    _fake_build_full_outputs_df, _fake_set_evaluator, _make_fake_nsgaii, _make_lightweight_optimisation)
from .test_study_integrity import _robustness_session


@pytest.fixture
def epws(tmp_path, monkeypatch):
    monkeypatch.setattr(design_days, '_TOLD', set())
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    return [str(_epw(tmp_path, name, hot)) for name, hot in (('hot.epw', 40), ('hotter.epw', 44), ('mild.epw', 36))]


@pytest.fixture
def told():
    """The lines of the models in each warning, which shows the line of the user."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')

        def lines():
            found = [w for w in caught if w.category is design_days.DesignDaysWarning]
            assert all(w.filename == __file__ for w in found)
            return [[line for line in str(w.message).split('\n') if line.startswith('- ')] for w in found]

        yield lines


def _with_design_days(building, hottest):
    """Give a made-up model the objects of MODEL, each one with the list of its fields, as eppy has them."""
    for kind, objects in building.idfobjects.items():
        for item in objects:
            item.obj = [kind]
    for text in MODEL.replace('35, 14', f'{hottest}, 14').split(';')[:-1]:
        fields = [field.strip() for field in text.split(',')]
        building.idfobjects.setdefault(fields[0].upper(), []).append(SimpleNamespace(obj=fields))
    building.read = lambda: pytest.fail('the IDF objects of eppy read their file again, and lose their changes')
    return building


OF_A = '- office_a, whose hottest design day has 35.0 °C: '


@pytest.mark.parametrize('plan, expected', [
    ({'x': [1, 2]}, [[OF_A + 'hotter.epw (44.0 °C), hot.epw (40.0 °C)']]),
    # Each model with the weather files of its rows
    ({'x': [1, 2, 3], 'idf': ['office_a', 'office_b', 'office_a'], 'epw': ['hot.epw', 'hotter.epw', 'mild.epw']},
     [[OF_A + 'hot.epw (40.0 °C)']]),
])
def test_the_parametric_studies(tmp_path, monkeypatch, epws, told, plan, expected):
    when = []
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker',
                        lambda *args, **kwargs: when.append(told()) or _fake_worker(*args, **kwargs))
    sim = _new_parametric()
    sim.buildings = [_with_design_days(_fake_building('office_a.idf'), 35),
                     _with_design_days(_fake_building('office_b.idf'), 42)]
    sim.building, sim.problem = sim.buildings[0], _DummyProblem(['x'], ['Heating:Electricity'])
    plan = pd.DataFrame({name: [str(tmp_path / value) for value in values] if name == 'epw' else values
                         for name, values in plan.items()})
    sim.run_parametric_simulation(df=plan, epws=epws, out_dir=str(tmp_path / 'results'), processes=1)
    assert when == [expected] * (3 if 'epw' in plan else 12) and told() == expected


def test_the_optimisations_and_the_robustness_analyses(tmp_path, monkeypatch, epws, told):
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)
    algorithm, when = _make_fake_nsgaii([]), []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII',
                        lambda *args, **kwargs: when.append(told()) or algorithm(*args, **kwargs))
    sim = _make_lightweight_optimisation(epws=['hot.epw'])
    _with_design_days(sim.building, 35)
    sim.run_optimisation(epws=epws[::2], out_dir=str(tmp_path / 'optimisation'), evaluations=2, population_size=2)
    of_the_optimisation = [OF_A.replace('office_a', 'dummy') + 'hot.epw (40.0 °C)']
    assert when == [[of_the_optimisation]] * 2

    sim = _robustness_session(monkeypatch)
    monkeypatch.setattr(copy, 'deepcopy', lambda building: building)
    for building, hottest in zip(sim.buildings, (35, 42)):
        _with_design_days(building, hottest)
    solutions = pd.DataFrame({'x': [1.0, 1.0], 'idf': ['office_a', 'office_b']})
    sim.run_robustness_analysis(solutions, epws, out_dir=str(tmp_path))
    assert told() == [of_the_optimisation, [OF_A + 'hotter.epw (44.0 °C), hot.epw (40.0 °C)']]
