"""The hourly tables, and those that ``get_output_df`` makes from them, when only some of the simulations have the outputs asked
for, and the lists of functions in ``agg_funcs`` for a single simulation."""
import warnings

import pandas as pd
import pytest

from accim.parametric_and_optimisation.main import ParametricSimulation

TEMPERATURE = 'Z1:Zone Operative Temperature [C](Hourly)'
OPENING = 'EMS:Automatic Opening Factor_Z1 [](Hourly)'
MONTHLY = {TEMPERATURE: 'Z1:Zone Operative Temperature [C](Monthly)', OPENING: 'EMS:Automatic Opening Factor_Z1 [](Monthly)'}


@pytest.fixture
def study(tmp_path):
    """The results of simulations of 1 and 2 July: 'mixed' has the automatic opening of the windows, 'natural' does not, and
    'gone' has no files."""
    def make(*names, monthly=False):
        for (name, columns) in (('mixed', [TEMPERATURE, OPENING]), ('natural', [TEMPERATURE])):
            folder = tmp_path / name
            folder.mkdir(exist_ok=True)
            hours = 1 if monthly else 48
            dates = ['July'] if monthly else [f' 07/{1 + h // 24:02d}  {h % 24 + 1:02d}:00:00' for h in range(hours)]
            table = {(MONTHLY[column] if monthly else column): [float(h % 24) for h in range(hours)] for column in columns}
            pd.DataFrame({'Date/Time': dates, **table}).to_csv(folder / 'eplusout.csv', index=False)
        sim = ParametricSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
        sim.outputs_param_simulation = pd.DataFrame({
            'epw': 'Seville', 'idf': list(names), 'simulation_directory': [str(tmp_path / name) for name in names]})
        sim.parameters_list = []
        return sim

    return make


def _tables(sim, **kwargs):
    kwargs = {'file_source': 'csv', **kwargs}
    return {'hourly': lambda: sim.get_hourly_df(**kwargs),
            **{frequency: lambda frequency=frequency: sim.get_output_df(frequency=frequency, **kwargs)
               for frequency in ('daily', 'monthly', 'runperiod')}}


@pytest.mark.parametrize('table', ['hourly', 'daily', 'monthly', 'runperiod'])
@pytest.mark.parametrize('names', [('mixed', 'natural'), ('natural', 'mixed')])
def test_the_simulations_without_the_outputs_are_left_out(study, table, names):
    with pytest.warns(UserWarning) as told:
        result = _tables(study(*names), output_columns=['Automatic Opening'])[table]()
    [text] = [str(warning.message) for warning in told if 'left out' in str(warning.message)]
    assert f'have none of the outputs asked for (1 of 2; rows: {names.index("natural")})' in text
    assert set(result['idf']) == {'mixed'} and len(result) == {'hourly': 48, 'daily': 2}.get(table, 1)
    # Those of a study with the same columns, without a message
    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        alone = _tables(study('mixed'), output_columns=['Automatic Opening'])[table]()
    pd.testing.assert_frame_equal(result.reset_index(drop=True), alone.reset_index(drop=True))


def test_with_one_of_the_outputs_asked_for_they_stay(study):
    with pytest.warns(UserWarning, match='Continuing with 1 matched columns'):
        result = study('mixed', 'natural').get_output_df(frequency='runperiod', file_source='csv',
                                                         output_columns=['Automatic Opening', TEMPERATURE])
    assert result['idf'].tolist() == ['mixed', 'natural']
    assert result[TEMPERATURE].tolist() == [11.5, 11.5] and result[OPENING].isna().tolist() == [False, True]


@pytest.mark.parametrize('table', ['hourly', 'monthly'])
def test_without_any_simulation_that_has_them_it_is_an_error(study, table):
    for names in (('natural',), ('natural', 'natural')):
        with pytest.raises(ValueError, match='Failed to resolve requested output_columns'):
            _tables(study(*names), output_columns=['Automatic Opening'])[table]()
    # Nor if the others have no files
    with pytest.raises(ValueError, match='Failed to resolve'), pytest.warns(UserWarning, match='cannot be read'):
        _tables(study('gone', 'natural'), output_columns=['Automatic Opening'])[table]()


def test_the_files_with_monthly_outputs_only(study):
    with pytest.warns(UserWarning, match=r'left out of the monthly table .* \(1 of 2; rows: 1\)'):
        result = study('mixed', 'natural', monthly=True).get_output_df(file_source='csv', output_columns=['Automatic Opening'])
    assert result['idf'].tolist() == ['mixed'] and MONTHLY[OPENING] in result.columns
    with pytest.raises(ValueError, match='Failed to resolve requested output_columns'):
        study('natural', monthly=True).get_output_df(file_source='csv', output_columns=['Automatic Opening'])


@pytest.mark.parametrize('frequency', ['daily', 'monthly', 'runperiod'])
def test_a_file_of_hundreds_of_outputs_without_warnings(tmp_path, study, frequency):
    """pandas 3 gave a PerformanceWarning in each table of files of more than 100 outputs."""
    sim = study('mixed')
    path = tmp_path / 'mixed' / 'eplusout.csv'
    outputs = {f'Z{number}:Zone Operative Temperature [C](Hourly)': [float(number)] * 48 for number in range(150)}
    pd.concat([pd.read_csv(path)[['Date/Time']], pd.DataFrame(outputs)], axis=1).to_csv(path, index=False)
    with warnings.catch_warnings():
        warnings.simplefilter('error', pd.errors.PerformanceWarning)
        result = sim.get_output_df(frequency=frequency, file_source='csv')
    for number in (0, 149):
        values = result[f'Z{number}:Zone Operative Temperature [C](Hourly)'].tolist()
        assert values == [float(number)] * {'daily': 2}.get(frequency, 1)


@pytest.mark.parametrize('summary', [True, False])
@pytest.mark.parametrize('names', [('mixed',), ('mixed', 'natural')])
def test_a_list_of_functions(study, names, summary):
    """Without the parameters in the table, one simulation was an error (``Must pass 2-d input``)."""
    def tables(sim):
        given = dict(file_source='csv', output_columns=[TEMPERATURE], include_summary_columns=summary)
        return (sim.get_output_df(frequency='runperiod', agg_funcs={TEMPERATURE: ['mean', 'max']}, **given),
                sim.get_output_df(frequency='runperiod', **given))

    (listed, one) = tables(study(*names))
    assert listed[(TEMPERATURE, 'mean')].tolist() == pytest.approx([11.5] * len(names))
    assert listed[(TEMPERATURE, 'max')].tolist() == [23.0] * len(names)
    assert one[TEMPERATURE].tolist() == pytest.approx([11.5] * len(names)) and len(one) == len(names)
    assert ('idf' in one.columns) is summary
