import os
import json
import hashlib
import re
import warnings

import pandas as pd

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation.main import OptimisationSimulation


class _DummyBuilding:
    def __init__(self, idfname: str):
        self.idfname = idfname
        self.idfobjects = {}

    def savecopy(self, backup_path: str):
        os.makedirs(os.path.dirname(backup_path), exist_ok=True)
        with open(backup_path, 'w', encoding='utf-8') as handle:
            handle.write('Version,9.6;\n')


class _DummyProblem:
    def __init__(self):
        self.minimize_outputs = [True]
        self.add_outputs = []

    def names(self, typ):
        if typ == 'inputs':
            return ['x']
        if typ == 'outputs':
            return ['obj']
        if typ == 'constraints':
            return []
        raise KeyError(typ)


class _DummyEvaluator:
    def __init__(self, epw: str, out_dir: str):
        self.epw = epw
        self.out_dir = out_dir
        self.problem = _DummyProblem()
        self._building = type('BldProxy', (), {'idfobjects': {}})()


def _make_lightweight_optimisation(epws):
    sim = OptimisationSimulation(
        buildings=None,
        epws=epws,
        parameters_type=None,
        bypass_add_accis=True,
    )
    sim.buildings = [_DummyBuilding('dummy.idf')]
    sim.building = sim.buildings[0]
    sim.problem = _DummyProblem()
    return sim


def _fake_set_evaluator(self, epw, out_dir, building=None):
    return _DummyEvaluator(epw=epw, out_dir=out_dir)


def _fake_build_full_outputs_df(self, evaluator, epwname):
    objective = float(getattr(evaluator, '_fake_objective', 1.0))
    sim_dir = os.path.join(evaluator.out_dir, f'sim_{epwname}')
    return pd.DataFrame(
        [
            {
                'x': objective,
                'obj': objective,
                'simulation_directory': sim_dir,
                'simulation_output_csv_path': os.path.join(sim_dir, 'eplusout.csv'),
                'epw': epwname,
            }
        ]
    )


def _make_fake_nsgaii(call_log):
    def _fake_nsgaii(evaluator, evaluations, population_size, **kwargs):
        objective = float(len(call_log) + 1)
        evaluator._fake_objective = objective
        call_log.append(
            {
                'epw': evaluator.epw,
                'evaluations': evaluations,
                'population_size': population_size,
                'store_in_memory': bool(getattr(evaluator, '_store_optimisation_records_in_memory', True)),
            }
        )
        return pd.DataFrame([{'x': objective, 'obj': objective}])

    return _fake_nsgaii


def _build_resume_signature(evaluations: int, population_size: int = 2, constraints=(), bounds=()) -> str:
    payload = {
        'algorithm': 'NSGAII',
        'evaluations': int(evaluations),
        'population_size': int(population_size),
        'algorithm_options': {},
        # The problem of the optimisation (since the review of 2026-11-18): that of _DummyProblem
        'problem': {'inputs': ['x'], 'parameters': [], 'outputs': ['obj'], 'minimize_outputs': ['True'],
                    'constraints': list(constraints), 'constraint_bounds': list(bounds), 'add_outputs': []},
    }
    return hashlib.sha1(
        json.dumps(payload, sort_keys=True, ensure_ascii=True, default=str).encode('utf-8')
    ).hexdigest()


def test_optimisation_checkpoint_resume_reuses_completed_cases(tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)

    first_calls = []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(first_calls))

    out_dir = tmp_path / 'optim_checkpoint'
    sim = _make_lightweight_optimisation(epws=['A.epw', 'B.epw'])
    first_results = sim.run_optimisation(
        out_dir=str(out_dir),
        algorithm='NSGAII',
        evaluations=2,
        population_size=2,
        processes=1,
        checkpoint_every_case=True,
    )

    assert len(first_calls) == 2
    assert len(first_results) == 2

    checkpoint_path = out_dir / 'outputs_optimisation_checkpoint_latest.pkl'
    assert checkpoint_path.exists()

    second_calls = []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(second_calls))

    sim_resume = _make_lightweight_optimisation(epws=['A.epw', 'B.epw'])
    resumed_results = sim_resume.run_optimisation(
        out_dir=str(out_dir),
        algorithm='NSGAII',
        evaluations=2,
        population_size=2,
        processes=1,
        resume_from_checkpoint=True,
    )

    assert len(second_calls) == 0
    assert len(resumed_results) == 2
    assert resumed_results.attrs.get('checkpoint_path') == os.path.abspath(str(checkpoint_path))


def test_optimisation_disables_in_memory_records_when_keep_sim_files_all(tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)

    calls = []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(calls))

    sim = _make_lightweight_optimisation(epws=['A.epw'])
    sim.run_optimisation(
        out_dir=str(tmp_path / 'optim_memory_mode'),
        algorithm='NSGAII',
        evaluations=2,
        population_size=2,
        processes=1,
        keep_sim_files='all',
    )

    assert len(calls) == 1
    assert calls[0]['store_in_memory'] is False


def test_optimisation_log_name_is_a_valid_file_name_with_epw_paths(tmp_path, monkeypatch):
    # With EPWs given as paths, their drive and folders (``C:\\...``) must not reach the name of the log of the
    # evaluations, which Windows rejected (OSError: [Errno 22] Invalid argument)
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)

    log_bases = []

    def _fake_nsgaii(evaluator, evaluations, population_size, **kwargs):
        log_bases.append(evaluator._optimisation_log_base)
        return pd.DataFrame([{'x': 1.0, 'obj': 1.0}])

    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _fake_nsgaii)

    out_dir = str(tmp_path / 'optim_epw_path')
    sim = _make_lightweight_optimisation(epws=[str(tmp_path / 'weather' / 'Seville.epw')])
    sim.run_optimisation(out_dir=out_dir, algorithm='NSGAII', evaluations=2, population_size=2, processes=1)

    assert len(log_bases) == 1
    assert os.path.dirname(log_bases[0]) == out_dir
    assert re.fullmatch(r'optim_eval_log_[A-Za-z0-9_.-]+', os.path.basename(log_bases[0]))


def test_optimisation_resume_ignores_incompatible_checkpoint_signature(tmp_path, monkeypatch):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)

    first_calls = []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(first_calls))

    out_dir = tmp_path / 'optim_signature_check'
    sim = _make_lightweight_optimisation(epws=['A.epw'])
    sim.run_optimisation(
        out_dir=str(out_dir),
        algorithm='NSGAII',
        evaluations=2,
        population_size=2,
        processes=1,
        checkpoint_every_case=True,
    )
    assert len(first_calls) == 1

    checkpoint_payload = pd.read_pickle(out_dir / 'outputs_optimisation_checkpoint_latest.pkl')
    checkpoint_signature = checkpoint_payload.get('resume_signature')
    assert checkpoint_signature == _build_resume_signature(evaluations=2, population_size=2)
    assert checkpoint_signature != _build_resume_signature(evaluations=4, population_size=2)

    second_calls = []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(second_calls))

    sim_changed = _make_lightweight_optimisation(epws=['A.epw'])
    sim_changed.run_optimisation(
        out_dir=str(out_dir),
        algorithm='NSGAII',
        evaluations=4,
        population_size=2,
        processes=1,
        resume_from_checkpoint=True,
    )

    assert len(second_calls) == 1




def test_a_resume_optimises_again_the_cases_with_another_model_or_weather_file(tmp_path, monkeypatch):
    # With the same names (review of 2026-12-31): the cases of the checkpoint were reused by their names, so the results
    # of two models could be in one table. The comments and the spaces of the IDF are not of the model
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)
    monkeypatch.chdir(tmp_path)
    model = {'text': 'Version,9.6;\n'}
    monkeypatch.setattr(_DummyBuilding, 'savecopy', lambda self, path: open(path, 'w').write(model['text']))
    epws = ['A.epw', 'B.epw']
    for epw in epws:
        (tmp_path / epw).write_text(f'LOCATION,{epw}')
    checkpoint = tmp_path / 'optim' / 'outputs_optimisation_checkpoint_latest.pkl'

    def optimised(**kwargs):
        calls = []
        monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(calls))
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            results = _make_lightweight_optimisation(epws=epws).run_optimisation(
                out_dir=str(tmp_path / 'optim'), algorithm='NSGAII', evaluations=2, population_size=2, processes=1,
                **kwargs)
        assert sorted(results['epw']) == ['A', 'B']
        return [call['epw'] for call in calls], [str(w.message) for w in caught if 'optimised again' in str(w.message)]

    assert optimised(checkpoint_every_case=True) == (epws, [])
    model['text'] = '! saved again\nVersion,\n  9.6;  !- Version Identifier\n'
    assert optimised(resume_from_checkpoint=True) == ([], [])
    (tmp_path / 'B.epw').write_text('LOCATION,another')
    (calls, messages) = optimised(resume_from_checkpoint=True)
    assert calls == ['B.epw'] and len(messages) == 1 and '1 case(s) of the checkpoint (dummy::B)' in messages[0]
    model['text'] = 'Version,9.6;\nTimestep,6;\n'
    (calls, messages) = optimised(resume_from_checkpoint=True)
    assert calls == epws and '2 case(s) of the checkpoint (dummy::A, dummy::B)' in messages[0]
    assert optimised(resume_from_checkpoint=True) == ([], [])
    # The checkpoints of earlier versions of accim do not say it
    payload = pd.read_pickle(checkpoint)
    for case in payload['cases'].values():
        del case['content']
    pd.to_pickle(payload, checkpoint)
    (calls, messages) = optimised(resume_from_checkpoint=True)
    assert calls == epws and 'an earlier version of accim' in messages[0]


class _ConstrainedProblem(_DummyProblem):
    """A problem with a constraint 'g' and its bound."""

    def __init__(self, bound):
        super().__init__()
        self.constraint_bounds = [bound]

    def names(self, typ):
        return ['g'] if typ == 'constraints' else super().names(typ)


def test_optimisation_resume_starts_from_scratch_with_another_problem(tmp_path, monkeypatch):
    # The review of 2026-11-18: the signature of the checkpoint had not the problem, so a resume with other constraints
    # (or objectives, or parameters) reused the cases computed with the old ones
    import warnings

    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(OptimisationSimulation, 'set_evaluator', _fake_set_evaluator)
    monkeypatch.setattr(OptimisationSimulation, '_build_full_optimisation_outputs_df', _fake_build_full_outputs_df)

    first_calls = []
    monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(first_calls))
    out_dir = tmp_path / 'optim_problem_check'
    sim = _make_lightweight_optimisation(epws=['A.epw'])
    sim.problem = _ConstrainedProblem('<=0')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        sim.run_optimisation(out_dir=str(out_dir), algorithm='NSGAII', evaluations=2, population_size=2,
                             processes=1, checkpoint_every_case=True)
    assert len(first_calls) == 1
    checkpoint_payload = pd.read_pickle(out_dir / 'outputs_optimisation_checkpoint_latest.pkl')
    assert checkpoint_payload.get('resume_signature') == _build_resume_signature(
        evaluations=2, population_size=2, constraints=['g'], bounds=['<=0'])

    # The same problem resumes; another bound of the constraint starts from scratch, with the warning of the signature
    for bound, expected_calls in (('<=0', 0), ('<=5', 1)):
        calls = []
        monkeypatch.setattr(main_module.optimizer, 'NSGAII', _make_fake_nsgaii(calls))
        resumed = _make_lightweight_optimisation(epws=['A.epw'])
        resumed.problem = _ConstrainedProblem(bound)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            resumed.run_optimisation(out_dir=str(out_dir), algorithm='NSGAII', evaluations=2, population_size=2,
                                     processes=1, resume_from_checkpoint=True)
        assert len(calls) == expected_calls, bound
        assert any('optimisation settings do not match this run' in str(w.message) for w in caught) == bool(
            expected_calls), bound


def test_the_signature_of_a_problem_of_besos():
    # The same problem gives the same signature in every run (only plain values: names, what the readers read, the
    # module and name of their reducers, the ranges of the parameters), and another level, bound or range another one
    from besos.objectives import MeterReader
    from besos.parameters import Parameter, RangeParameter
    from besos.problem import EPProblem

    from accim.parametric_and_optimisation.objectives import WorstPeriodDeviation, sum_results

    def problem(level='6%', bound='<=0', maximum=0.6):
        return EPProblem(inputs=[Parameter(value_descriptors=RangeParameter(0.1, maximum, name='custom_slope'))],
                         outputs=[MeterReader('Electricity:HVAC', func=sum_results)],
                         constraints=[WorstPeriodDeviation(level=level)], constraint_bounds=[bound])

    def text(value):
        return json.dumps(main_module._problem_signature(value), sort_keys=True, ensure_ascii=True, default=str)

    signature = main_module._problem_signature(problem())['problem']
    assert signature['parameters'] == [{'name': 'custom_slope', 'min': 0.1, 'max': 0.6, 'options': []}]
    assert signature['outputs'] == [{'name': 'Electricity:HVAC', 'key_name': 'Electricity:HVAC',
                                     'func': 'accim.parametric_and_optimisation.objectives:sum_results'}]
    assert signature['constraints'][0]['level'] == '6%' and signature['constraint_bounds'] == ['<=0']
    assert text(problem()) == text(problem())
    for other in (problem(level='3%'), problem(bound='<=1'), problem(maximum=0.7)):
        assert text(other) != text(problem())
    assert main_module._problem_signature(None) == {}
