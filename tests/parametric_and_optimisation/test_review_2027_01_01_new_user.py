"""What the parametric module says to a new user who asks it for something that it cannot do.

Review of 2027-01-01, with the documentation only; nothing is simulated.
"""
import matplotlib
import pytest

matplotlib.use('Agg')

from .test_review_2026_12_29_parametric_figures import COOL, HEAT, _front, _optimisation


@pytest.mark.parametrize('column', [HEAT, COOL])
def test_the_front_of_other_objectives_says_how_to_draw_it(column, tmp_path, capsys):
    """An optimisation of the electricity of the HVAC system and of the hours of discomfort: there was no figure, and
    the message only said that the columns of heating or cooling had not been found."""
    results = _front().rename(columns={column: 'Electricity:HVAC'})
    _optimisation(results, outputs=('Electricity:HVAC', 'hours')).plot_pareto_front(out_dir=str(tmp_path))

    said = capsys.readouterr().out
    assert 'no figure' in said and f'no column of {column}.' in said
    assert "plot_parametric_scatter(df_source='optimisation', x=..., y=..., hue='pareto-optimal')" in said
    assert not list(tmp_path.iterdir())


def test_the_figure_that_the_message_names_is_the_front(tmp_path):
    results = _front().rename(columns={HEAT: 'Electricity:HVAC'})
    grid = _optimisation(results, outputs=('Electricity:HVAC', 'hours')).plot_parametric_scatter(
        df_source='optimisation', x='Electricity:HVAC', y='hours', hue='pareto-optimal', out_dir=str(tmp_path))

    (axes,) = grid.axes.flat
    assert len(axes.collections[0].get_offsets()) == len(results)
    assert [path.suffix for path in tmp_path.iterdir()] == ['.png']
