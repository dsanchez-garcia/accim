"""Tests of the preview of the categories of a study, and of those of the suffixes of the weather files (review of
2026-12-29)."""
import pandas as pd
import pytest

from accim.parametric_and_optimisation.categories import CategoriesMixin
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation


class _Session(CategoriesMixin):
    epws = ['weather/Seville_hist.epw', 'weather/Oslo.epw']
    buildings = ['house', 'office']

    @staticmethod
    def _get_idf_identifier(building, index):
        return building


@pytest.mark.parametrize('epw_rules, idf_rules, told', [
    ({'city': {'seville': 'sevi'}, 'scenario': {'historical': 'hist'}}, None,
     "EPW 'Oslo.epw' -> no match for: ['city', 'scenario']"),
    (None, {'typology': {'residential': ['house', 'flat']}}, "IDF 'office' -> no match for: ['typology']"),
])
def test_the_preview_tells_the_files_without_a_category(capsys, epw_rules, idf_rules, told):
    """With pandas 3, whose columns of texts have NaN and not None, it told none."""
    session = _Session()
    session.set_category_mapping(epw_mapping_rules=epw_rules, idf_mapping_rules=idf_rules)

    session.preview_category_mapping()

    printed = capsys.readouterr().out
    assert told in printed and printed.count('no match for') == 1


@pytest.mark.parametrize('kind', [ParametricSimulation, OptimisationSimulation])
@pytest.mark.parametrize('suffixes', [{'tmy': 'typical', 'met': 'measured'}, {'tmy.epw': 'typical', 'met': 'measured'}])
def test_the_suffix_of_the_weather_files_with_and_without_the_extension(kind, suffixes, tmp_path):
    """The names with the extension got the fallback, and so did they when the results were loaded."""
    epws = ['Seville_tmy', 'Seville_tmy.epw', 'Seville_met.EPW', 'my_weather/Seville_tmy.epw', 'my_tmy/Oslo.epw',
            'Oslo']
    expected = ['typical', 'typical', 'measured', 'typical', 'other', 'other']
    name = 'outputs_param_simulation' if kind is ParametricSimulation else 'outputs_optimisation'
    session = kind(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    setattr(session, name, pd.DataFrame({'epw': epws, 'Heating:Electricity': 1.0, 'pareto-optimal': True}))

    session.add_epw_suffix_category('weather_type', suffixes, fallback='other')

    results = getattr(session, name)
    assert results['weather_type'].tolist() == expected
    # The rule is in the file of the results, and is applied when they are loaded
    results.drop(columns='weather_type').to_pickle(tmp_path / 'results.pkl')
    loaded = kind(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    load = loaded.load_outputs_parametric if kind is ParametricSimulation else loaded.load_outputs_optimisation
    assert load(pickle_path=str(tmp_path / 'results.pkl'))['weather_type'].tolist() == expected
    assert loaded.epw_suffix_categories == {'weather_type': {'suffix_map': suffixes, 'fallback': 'other'}}
