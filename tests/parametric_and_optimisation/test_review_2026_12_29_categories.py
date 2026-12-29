"""Tests of the preview of the categories of a study (review of 2026-12-29)."""
import pytest

from accim.parametric_and_optimisation.categories import CategoriesMixin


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
