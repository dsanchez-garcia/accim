"""The front of the optimisations of several sessions (``merge``), when their constraints are the same ones, when they
are not and when their results do not say them; and the sessions that load the results of two studies."""
import json
import pickle

import pandas as pd
import pytest

from accim.parametric_and_optimisation._pareto import non_dominated_mask
from accim.parametric_and_optimisation.main import MockProblem, OptimisationSimulation, ParametricSimulation

# After accim, which makes besos importable in the recent versions of Python
from besos.parameters import Parameter, RangeParameter
from besos.problem import Problem

STILL = "'pareto-optimal' is still that of each session"


def _session(tmp_path, name, candidates, bound=None, file='pkl', says_constraints=True, **names):
    """A session that loads the results of some candidates: the objectives x ** 2 and (x - 1) ** 2 and, with a bound,
    the constraint c1, which is x."""
    table = pd.DataFrame({'x': candidates, 'f1': [x ** 2 for x in candidates],
                          'f2': [(x - 1) ** 2 for x in candidates]})
    constraints = [] if bound is None else ['c1']
    if constraints:
        table['c1'] = candidates
    problem = MockProblem(['x'], ['f1', 'f2'], [True, True], constraints, [bound] if constraints else [])
    table['pareto-optimal'] = non_dominated_mask(problem, table[['f1', 'f2']],
                                                 table[constraints] if constraints else None)
    table['epw'], table['idf'] = 'Seville', 'model'
    said = {'parameters_names': ['x'], 'outputs_names': ['f1', 'f2'], 'minimize_outputs': [True, True]}
    path = tmp_path / f'{name}.{file}'
    session = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    if file == 'csv':
        table.to_csv(path, index=False)
        session.load_outputs_optimisation(csv_path=str(path), **said)
    else:
        table.attrs.update(said, **({'constraints_names': constraints, 'constraint_bounds': problem.constraint_bounds}
                                    if says_constraints else {}))
        table.to_pickle(path)
        session.load_outputs_optimisation(pickle_path=str(path))
    return session


def _optimal(session):
    table = session.outputs_optimisation
    return table.loc[table['pareto-optimal'], 'x'].tolist()


FIRST, SECOND = [-1.0, 0.1, 0.3, 0.6], [0.0, 0.2, 0.8, 1.0, 2.0]


@pytest.mark.parametrize('bounds', [('<=0.5', None), (None, '<=0.5'), ('<=0.5', '<=0.9')])
def test_the_status_of_each_session_stays_if_their_constraints_are_not_the_same_ones(tmp_path, bounds):
    """The candidates without the constraint of the other session were never optimal in the merge, without a message."""
    sessions = [_session(tmp_path, name, candidates, bound)
                for (name, candidates, bound) in zip('ab', (FIRST, SECOND), bounds)]
    own = [_optimal(session) for session in sessions]
    assert all(own)
    with pytest.warns(UserWarning, match=f'{STILL}.*their constraints are not the same ones'):
        merged = sessions[0].merge(sessions[1])
    assert _optimal(merged) == own[0] + own[1]


@pytest.mark.parametrize('file', [None, 'pkl', 'json'])
def test_the_status_of_each_session_stays_when_a_third_one_comes(tmp_path, file):
    """The front was computed with the constraints of the first session among the evaluations of the three, those of the
    session that has others too, against what the warning of the first merge says."""
    (first, second, third) = [_session(tmp_path, name, candidates, bound) for (name, candidates, bound) in (
        ('a', FIRST, '<=0.5'), ('b', SECOND, None), ('c', [0.4, 0.45], '<=0.5'))]
    own = [_optimal(session) for session in (first, second, third)]
    with pytest.warns(UserWarning, match=f'{STILL}.*their constraints are not the same ones'):
        merged = first.merge(second)
    if file is not None:  # Saved and loaded in another session
        path = tmp_path / f'merged.{file}'
        table = merged.outputs_optimisation
        if file == 'pkl':
            table.to_pickle(path)
        else:
            path.write_text(json.dumps({'attrs': table.attrs, 'data': table.to_dict(orient='list')}), encoding='utf-8')
        merged = OptimisationSimulation(buildings=None, epws=None, parameters_type=None, bypass_add_accis=True)
        merged.load_outputs_optimisation(**{'pickle_path' if file == 'pkl' else 'json_path': str(path)})
    for (one, other, optimal) in ((merged, third, own[0] + own[1] + own[2]), (third, merged, own[2] + own[0] + own[1])):
        with pytest.warns(UserWarning, match=f'{STILL}.*one of them is the merge of sessions that keep their own'):
            assert _optimal(one.merge(other)) == optimal


def test_the_front_of_two_sessions_with_the_same_constraints(tmp_path, recwarn):
    sessions = [_session(tmp_path, name, candidates, bound)
                for (name, candidates, bound) in (('a', FIRST, '<=0.5'), ('b', SECOND, '<= 0.5'))]
    merged = sessions[0].merge(sessions[1])
    assert _optimal(merged) == [0.1, 0.3, 0.0, 0.2]
    assert merged.outputs_optimisation.attrs['constraints_names'] == ['c1']
    assert not [w for w in recwarn if STILL in str(w.message)]


def test_a_session_without_any_candidate_that_meets_the_constraints(tmp_path):
    """Its least bad one, which is optimal in its session, stayed as optimal beside those that meet them."""
    first = _session(tmp_path, 'a', [0.7, 0.9], '<=0.5')
    assert _optimal(first) == [0.7]
    assert _optimal(first.merge(_session(tmp_path, 'b', SECOND, '<=0.5'))) == [0.0, 0.2]


def test_the_results_that_do_not_say_their_constraints(tmp_path):
    """Those of a CSV file, or of accim 1.1: the candidates that are optimal in their session are compared, by their
    objectives."""
    for file, more in (('csv', {}), ('pkl', {'says_constraints': False})):
        sessions = [_session(tmp_path, name, candidates, '<=0.5', file, **more)
                    for (name, candidates) in (('a', FIRST), ('b', SECOND))]
        assert sessions[0].problem.names('constraints') is None
        assert _optimal(sessions[0].merge(sessions[1])) == [0.1, 0.3, 0.0, 0.2]
    # With those of a session that says them, if they have their columns
    says = _session(tmp_path, 'c', [0.4, 0.45], '<=0.5')
    assert _optimal(says.merge(sessions[1])) == [0.4, 0.45, 0.0, 0.2]
    assert _optimal(sessions[1].merge(says)) == [0.0, 0.2, 0.4, 0.45]
    without = _session(tmp_path, 'd', SECOND, None, 'csv')
    with pytest.warns(UserWarning, match=f'{STILL}.*do not have the constraints of the other'):
        assert _optimal(says.merge(without)) == [0.4, 0.45] + _optimal(without)


@pytest.mark.parametrize('kind', ['optimisation', 'parametric'])
def test_the_second_results_that_a_session_loads_have_their_own_names(tmp_path, kind):
    """Those of an optimisation took the objectives of the first ones, and whether each one is minimised."""
    cls = {'optimisation': OptimisationSimulation, 'parametric': ParametricSimulation}[kind]
    session = cls(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    for (names, directions, constraints) in ((['f1', 'f2'], [True, True], ['c1']), (['g1', 'g2'], [True, False], [])):
        table = pd.DataFrame({'x': [0.0, 1.0], names[0]: [0.0, 1.0], names[1]: [1.0, 0.0], 'epw': 'Seville',
                              'idf': 'model'})
        table.attrs.update(parameters_names=['x'], outputs_names=names)
        if kind == 'optimisation':
            table['pareto-optimal'] = True
            table.attrs.update(minimize_outputs=directions, constraints_names=constraints,
                               constraint_bounds=['<=1'] * len(constraints))
        table.to_pickle(tmp_path / 'results.pkl')
        getattr(session, {'optimisation': 'load_outputs_optimisation', 'parametric': 'load_outputs_parametric'}[kind])(
            pickle_path=str(tmp_path / 'results.pkl'))
        results = session.outputs_optimisation if kind == 'optimisation' else session.outputs_param_simulation
        assert session.problem.names('outputs') == session.outputs_names == results.attrs['outputs_names'] == names
        if kind == 'optimisation':
            assert session.problem.minimize_outputs == results.attrs['minimize_outputs'] == directions
            assert session.problem.names('constraints') == results.attrs['constraints_names'] == constraints
    # What a session loads can be sent to other processes (its class was inside the method)
    assert pickle.loads(pickle.dumps(session.problem)).names('inputs') == ['x']


def test_the_results_of_another_study_keep_their_names_in_a_session_with_a_problem(tmp_path):
    other = _session(tmp_path, 'a', FIRST)
    other.problem = Problem([Parameter(value_descriptors=RangeParameter(0.0, 1.0, name='y'))], ['g'],
                            minimize_outputs=[False])
    other.load_outputs_optimisation(pickle_path=str(tmp_path / 'a.pkl'))
    assert other.outputs_optimisation.attrs['outputs_names'] == ['f1', 'f2']
    assert other.outputs_optimisation.attrs['minimize_outputs'] == [True, True]
    assert other.problem.names('outputs') == ['g']  # That of the session is still there
