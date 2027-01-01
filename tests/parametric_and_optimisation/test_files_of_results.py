"""The files with the results of a study: what they say of their columns, and the files that are not theirs.

A CSV file does not say which of its columns are the parameters. The hourly tables of the results loaded from one left
them out without a message, and the tables of months of an optimisation added them up as if they were hourly values. And
the checkpoints and the summaries, which are beside the results, stopped the loads and the comparisons with errors such
as "'dict' object has no attribute 'attrs'"; a parametric run that had to resume one of the other files wrote its
checkpoint over it.
"""
import json
import os
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation.comparison import (
    compare_latest_pickles_in_folders, compare_multiple_pickles_with_reference, compare_simulation_instances,
)
from accim.parametric_and_optimisation.main import (
    OptimisationSimulation, ParametricSimulation, SimulationComparisonSession,
)

from .test_failed_simulations import _optimisation
from .test_parametric_batch_checkpoint import _fake_worker, _make_lightweight_parametric
from .test_review_2026_12_29_hourly_frequencies import _stamps, _write

TEMPERATURE = 'BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)'
KINDS = ('parametric', 'optimisation')


@pytest.fixture(autouse=True)
def _without_excel_nor_energyplus(monkeypatch):
    monkeypatch.setattr(pd.DataFrame, 'to_excel', lambda self, *args, **kwargs: None, raising=False)
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', _fake_worker)


def _load(kind, session=None, **arguments):
    """A session that only loaded some results."""
    session = session or (ParametricSimulation if kind == 'parametric' else OptimisationSimulation)(
        buildings=None, epws=None, parameters_type=None)
    getattr(session, f'load_outputs_{kind}')(**arguments)
    return session


@pytest.fixture
def results(tmp_path):
    """Two simulations of two days of the same climate, whose temperatures are 0 to 47 and 100 to 147 °C, with the
    parameter of accim ``comfort_standard`` and another one, ``thickness``."""
    table = pd.DataFrame({'comfort_standard': [1, 2], 'thickness': [0.1, 0.2], 'epw': 'Seville',
                          'heating': [1.5, 2.5], 'pareto-optimal': True})
    table['output_dir'] = [str(_write(tmp_path / name, {
        'Date/Time': _stamps(['01/01', '01/02']), TEMPERATURE: start + np.arange(48.0)}))
        for (name, start) in (('a', 0.0), ('b', 100.0))]
    table.to_csv(tmp_path / 'results.csv', index=False)
    return table


def _tables(kind, session):
    """The hourly table and that of each month."""
    if kind == 'parametric':
        return (session.get_hourly_df_parametric(skip_confirmation=True), session.get_output_df(frequency='monthly'))
    return (session.get_hourly_df_optimisation(skip_confirmation=True),
            session.get_output_df_optimisation(frequency='monthly'))


# ------------------------------------------------------------------------------------ the names of the parameters

def test_the_tables_of_parametric_results_without_names_have_the_parameters_of_accim_and_a_warning(tmp_path, results):
    session = _load('parametric', csv_path=str(tmp_path / 'results.csv'))

    with pytest.warns(UserWarning, match='parameters_names') as caught:
        hourly = session.get_hourly_df_parametric(skip_confirmation=True)
    said = str(caught[0].message)
    assert "['comfort_standard']" in said and "['thickness', 'heating']" in said and len(caught) == 1

    assert 'comfort_standard' in hourly.columns and 'thickness' not in hourly.columns
    monthly = session.get_output_df(frequency='monthly')
    assert monthly.set_index('comfort_standard')[TEMPERATURE].to_dict() == pytest.approx({1: 23.5, 2: 123.5})


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('names', [{}, {'outputs_names': ['heating']}])
def test_the_names_of_the_parameters_are_enough_for_the_tables(tmp_path, results, kind, names):
    """They were only taken together with those of the outputs."""
    session = _load(kind, csv_path=str(tmp_path / 'results.csv'), parameters_names=['comfort_standard', 'thickness'],
                    **names)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        (hourly, monthly) = _tables(kind, session)

    assert hourly.groupby(['comfort_standard', 'thickness']).size().to_dict() == {(1, 0.1): 48, (2, 0.2): 48}
    assert monthly['thickness'].tolist() == [0.1, 0.2] and monthly[TEMPERATURE].tolist() == [23.5, 123.5]


def test_names_that_are_not_columns_of_the_results_are_said(tmp_path, results):
    with pytest.warns(UserWarning, match=r"not columns of the loaded results: \['thicknes'\]. Their columns are"):
        _load('parametric', csv_path=str(tmp_path / 'results.csv'), parameters_names=['comfort_standard', 'thicknes'])


def test_the_months_of_an_optimisation_without_names_do_not_add_up_its_parameters(tmp_path, results):
    """The comfort standard of a simulation of 48 h was 48, and its annual heating 48 times larger."""
    session = _load('optimisation', csv_path=str(tmp_path / 'results.csv'))
    (_, monthly) = _tables('optimisation', session)
    assert monthly['comfort_standard'].tolist() == [1, 2] and monthly['heating'].tolist() == [1.5, 2.5]
    assert monthly[TEMPERATURE].tolist() == [23.5, 123.5]


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('extension', ['pkl', 'json'])
def test_the_files_that_say_the_names_need_no_others(tmp_path, results, kind, extension):
    results.attrs['parameters_names'] = ['comfort_standard', 'thickness']
    path = tmp_path / f'results.{extension}'
    if extension == 'pkl':
        results.to_pickle(path)
    else:
        path.write_text(json.dumps({'attrs': results.attrs, 'data': results.to_dict('records')}), encoding='utf-8')
    session = _load(kind, **{'pickle_path' if extension == 'pkl' else 'json_path': str(path)})
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        (_, monthly) = _tables(kind, session)
    assert monthly['thickness'].tolist() == [0.1, 0.2] and monthly[TEMPERATURE].tolist() == [23.5, 123.5]


def test_the_results_of_another_study_have_the_names_that_they_say(tmp_path, results):
    """The names were those of the study of the session, which the loaded results do not have."""
    results.attrs['parameters_names'] = ['comfort_standard', 'thickness']
    results.to_pickle(tmp_path / 'results.pkl')
    session = _load('parametric', _make_lightweight_parametric(), pickle_path=str(tmp_path / 'results.pkl'))
    assert session._get_problem_input_names() == ['x']
    (_, monthly) = _tables('parametric', session)
    assert monthly['thickness'].tolist() == [0.1, 0.2] and monthly[TEMPERATURE].tolist() == [23.5, 123.5]


@pytest.mark.parametrize('method, argument', [
    ('plot_parallel_coordinates', 'parameters_names'), ('plot_pairwise_scatter_matrix', 'parameters_names'),
    ('get_best_compromise_solution', 'outputs_names'), ('plot_best_compromise_solutions', 'outputs_names'),
])
def test_the_figures_and_the_analyses_that_need_the_names_ask_for_them(tmp_path, results, method, argument):
    """"AttributeError: 'OptimisationSimulation' object has no attribute 'problem'"."""
    session = _load('optimisation', csv_path=str(tmp_path / 'results.csv'))
    arguments = {} if method == 'get_best_compromise_solution' else {'out_dir': str(tmp_path)}
    with pytest.raises(ValueError, match=rf'{method}\(\) needs to know .*{argument}='):
        getattr(session, method)(**arguments)
    with pytest.raises(ValueError, match='this session only has loaded results: give it the outputs, the parameters'):
        session.run_robustness_analysis(results, ['Seville.epw'], out_dir=str(tmp_path))


@pytest.mark.parametrize('kind', KINDS)
def test_the_dates_of_an_hourly_table_loaded_from_a_csv_file_are_dates(tmp_path, results, kind):
    """They were texts: the table of each month was "'str' object has no attribute 'normalize'"."""
    hours = pd.date_range('2023-01-31 01:00', periods=48, freq='h')
    pd.concat([pd.DataFrame({'comfort_standard': standard, 'epw': 'Seville', 'hour': range(1, 49), 'datetime': hours,
                             TEMPERATURE: float(standard)}) for standard in (1, 2)]
              ).to_csv(tmp_path / 'hourly.csv', index=False)
    session = _load(kind, csv_path=str(tmp_path / 'results.csv'), hourly_csv_path=str(tmp_path / 'hourly.csv'),
                    parameters_names=['comfort_standard'])

    table = getattr(session, f"outputs_{'param_simulation' if kind == 'parametric' else 'optimisation'}_hourly")
    assert table['datetime'].tolist() == 2 * hours.tolist()
    monthly = (session.get_output_df if kind == 'parametric' else session.get_output_df_optimisation)(
        frequency='monthly')
    assert monthly['month'].astype(str).tolist() == ['2023-01', '2023-02'] * 2
    assert monthly[TEMPERATURE].tolist() == [1, 1, 2, 2]


# ------------------------------------------------------------------------- the files that are not of results

def _study(folder, values, **arguments):
    session = _make_lightweight_parametric()
    session.parameters_values_df = pd.DataFrame({'x': values})
    session.run_parametric_simulation(out_dir=str(folder), processes=1, keep_dirs=False, **arguments)
    return session


@pytest.fixture
def files(tmp_path):
    """The files of a parametric study with checkpoints, and the checkpoint of an optimisation, by what they are."""
    folder = tmp_path / 'study'
    session = _study(folder, [1, 2], batch_size=1, checkpoint_every_batch=True, export_summary_json=True)
    of_optimisation = tmp_path / 'optimisation' / 'outputs_optimisation_checkpoint_latest.pkl'
    of_optimisation.parent.mkdir()
    session._save_optimisation_checkpoint({'a|b': {'outputs_full': pd.DataFrame({'x': [1]})}}, str(of_optimisation),
                                          2, 1, 'study')
    (tmp_path / 'text.pkl').write_text('a,b\n1,2\n')
    return {
        'results': next(path for path in folder.glob('outputs_param_simulation_*.pkl')
                        if 'checkpoint' not in path.name),
        'the checkpoint of a parametric study': folder / 'outputs_param_simulation_checkpoint_latest.pkl',
        'the summary of the checkpoint of a parametric study':
            folder / 'outputs_param_simulation_checkpoint_latest.pkl.meta.json',
        'the summary of some results': next(folder.glob('simulation_summary_*.json')),
        'the checkpoint of an optimisation': of_optimisation,
        'the summary of the checkpoint of an optimisation':
            of_optimisation.with_name(f'{of_optimisation.name}.meta.json'),
        'could not be read as a pickle file': tmp_path / 'text.pkl',
    }


@pytest.mark.parametrize('kind', KINDS)
def test_the_loads_say_what_a_file_that_is_not_theirs_is(tmp_path, files, results, kind):
    session = _load(kind, csv_path=str(tmp_path / 'results.csv'))
    table = session.outputs_param_simulation if kind == 'parametric' else session.outputs_optimisation
    for (what, path) in files.items():
        if what == 'results':
            continue
        argument = 'json_path' if path.suffix == '.json' else 'pickle_path'
        with pytest.raises(ValueError, match=what) as raised:
            _load(kind, session, **{argument: str(path)})
        assert str(path) in str(raised.value)
        if 'checkpoint' in what:
            method = 'run_parametric_simulation()' if 'parametric' in what else 'run_optimisation()'
            assert method in str(raised.value) and 'resume_from_checkpoint=True' in str(raised.value)
        elif argument == 'pickle_path':
            continue
        # An hourly table neither
        with pytest.raises(ValueError, match=what):
            _load(kind, session, csv_path=str(tmp_path / 'results.csv'), hourly_pickle_path=str(path))
    # The session stays as it was
    assert (session.outputs_param_simulation if kind == 'parametric' else session.outputs_optimisation) is table


@pytest.mark.parametrize('kind', KINDS)
def test_the_loads_read_a_file_by_its_extension(tmp_path, files, results, kind):
    """A CSV file in ``pickle_path`` was "UnpicklingError: invalid load key"."""
    for argument in ('pickle_path', 'json_path'):
        session = _load(kind, **{argument: str(tmp_path / 'results.csv')})
        loaded = session.outputs_param_simulation if kind == 'parametric' else session.outputs_optimisation
        assert loaded['heating'].tolist() == [1.5, 2.5]


def test_the_comparisons_leave_out_the_files_that_are_not_of_results(tmp_path, files, capsys):
    """"'dict' object has no attribute 'attrs'" in every folder with a checkpoint."""
    _study(tmp_path / 'other', [1, 3], batch_size=1, checkpoint_every_batch=True)
    _study(tmp_path / 'study', [1, 2])

    reports = compare_multiple_pickles_with_reference(directory=tmp_path / 'study')
    assert reports is not None
    # (the newest files of the first folder are its checkpoint and its batches)
    later = os.path.getmtime(files['results']) + 60
    os.utime(files['the checkpoint of a parametric study'], (later, later))
    assert compare_latest_pickles_in_folders(tmp_path / 'study', tmp_path / 'other') is not None
    for (left, right) in (('results', 'the checkpoint of a parametric study'),
                          ('the summary of the checkpoint of a parametric study', 'results')):
        what = right if left == 'results' else left
        with pytest.raises(ValueError, match=what):
            compare_simulation_instances(str(files[left]), str(files[right]))
        with pytest.raises(ValueError, match=what):
            SimulationComparisonSession().compare_selected_outputs(
                outputs=['energy'], left=str(files[left]), right=str(files[right]))


@pytest.mark.parametrize('what, said', [
    ('results', 'is a table, not the checkpoint of a parametric study'),
    ('the checkpoint of an optimisation', 'is the checkpoint of an optimisation, not the checkpoint of a parametric'),
    ('the summary of the checkpoint of a parametric study', 'is the summary of the checkpoint of a parametric study'),
    ('could not be read as a pickle file', 'could not be read as a pickle file'),
])
def test_a_parametric_run_does_not_write_its_checkpoint_over_another_file(tmp_path, files, monkeypatch, what, said):
    """It wrote it over the results, over a CSV file (with a warning that it could not be read) and over the checkpoint
    of an optimisation."""
    path = tmp_path / f'copy{files[what].suffix}'
    shutil.copy(files[what], path)
    before = path.read_bytes()
    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', None)
    with pytest.raises(ValueError, match=said):
        _study(tmp_path / 'again', [1, 2], resume_from_checkpoint=str(path))
    assert path.read_bytes() == before


@pytest.mark.parametrize('what, said', [
    ('results', 'is a table, not the checkpoint of an optimisation'),
    ('the checkpoint of a parametric study', 'is the checkpoint of a parametric study, not the checkpoint of an opt'),
])
def test_an_optimisation_does_not_resume_another_file(tmp_path, files, monkeypatch, what, said):
    path = tmp_path / 'copy.pkl'
    shutil.copy(files[what], path)
    before = path.read_bytes()
    session = _optimisation(monkeypatch, {'A.epw': 2.0})
    with pytest.raises(ValueError, match=said):
        session.run_optimisation(algorithm='NSGAII', evaluations=10, population_size=10,
                                 out_dir=str(tmp_path / 'again'), resume_from_checkpoint=str(path))
    assert path.read_bytes() == before


def test_a_study_still_resumes_its_checkpoint(tmp_path, files):
    checkpoint = files['the checkpoint of a parametric study']
    session = _study(tmp_path / 'study', [1, 2, 3], resume_from_checkpoint=str(checkpoint),
                     resume_plan_source='current')
    assert session.outputs_param_simulation['x'].tolist() == [1, 2, 3]
