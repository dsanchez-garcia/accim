"""Tests of what the review of 2027-01-01 found where the changes of that day to the parametric module meet: the names
of the outputs in other capitals, which the figures and the robustness analysis did not find, and the studies that are
moved with the files that their models read, whose simulations were made again.

The simulations have made-up results instead of EnergyPlus.
"""
import shutil
from pathlib import Path
from types import SimpleNamespace

import matplotlib
import numpy as np
import pandas as pd
import pytest

matplotlib.use('Agg')

import accim.parametric_and_optimisation.main as main_module
from accim.parametric_and_optimisation.main import ParametricSimulation, SimulationBase
from accim.parametric_and_optimisation.utils import first_column_with

from .test_parametric_batch_checkpoint import _fake_worker, _make_lightweight_parametric
from .test_review_2026_12_29_parametric_figures import (  # noqa: F401 (closed is a fixture)
    COOL, HEAT, KWH, _drawn_points, _front, _last_figure, _optimisation, _Session, closed)


# ------------------------------------------------------------------------- the names of the outputs in other capitals

OTHER_CAPITALS = pytest.mark.parametrize('written', [str.lower, str.upper])


@OTHER_CAPITALS
def test_the_figures_of_an_optimisation_find_the_heating_and_the_cooling(written, closed, tmp_path):  # noqa: F811
    """A study takes the names of its outputs in any capitals, and its columns keep them: the Pareto front was not
    drawn, and the matrix had no colours."""
    (heat, cool) = (written(HEAT), written(COOL))
    sim = _optimisation(_front().rename(columns={HEAT: heat, COOL: cool}), outputs=(cool, heat))

    sim.plot_pareto_front(out_dir=str(tmp_path))
    front = _last_figure().axes[0].collections[1]
    assert front.get_offsets().tolist() == [[1, 9], [2, 6], [3, 3]]
    sim.plot_pairwise_scatter_matrix(out_dir=str(tmp_path))
    assert any(ax.get_ylabel() == 'Total HVAC Energy (kWh)' for ax in _last_figure().axes)
    # The heating is in the horizontal axis, whatever the order of the objectives
    sim.plot_best_compromise_solutions(mcdm_configs=[{'method': 'topsis'}], out_dir=str(tmp_path))
    assert _last_figure().axes[0].get_xlabel() == f'{heat} (kWh)'


@OTHER_CAPITALS
def test_the_figures_without_y_vars_find_the_heating_and_the_cooling(written, closed, tmp_path):  # noqa: F811
    results = pd.DataFrame({'epw': ['A', 'B'] * 3, 'Zone Thermostat Heating Setpoint Temperature': 20.0,
                            written(HEAT): np.arange(1.0, 7.0) * KWH, written(COOL): np.arange(11.0, 17.0) * KWH})
    session = _Session(results)
    assert session._heating_and_cooling_columns(results) == [written(HEAT), written(COOL)]
    grid = session.plot_categorical_boxplots(out_dir=str(tmp_path))
    assert _drawn_points(grid.ax) == [1, 2, 3, 4, 5, 6, 11, 12, 13, 14, 15, 16]


@OTHER_CAPITALS
def test_the_robustness_analysis_has_the_energy(written, tmp_path, monkeypatch):
    """Its table had no total energy, and there was no figure, without a message."""
    (heat, cool) = (written(HEAT), written(COOL))

    class Evaluator:
        def df_apply(self, df, **_ignored):
            return df.assign(**{heat: KWH * df['x'], cool: 10 * KWH * df['x']})

    monkeypatch.setattr(ParametricSimulation, 'set_evaluator', lambda *_arguments, **_keywords: Evaluator())
    sim = ParametricSimulation(buildings=None, epws=['Seville.epw'], parameters_type=None, bypass_add_accis=True)
    sim.problem = _optimisation(None, inputs=('x',), outputs=(heat, cool)).problem
    sim.last_run_type = 'parametric'
    robustness = sim.run_robustness_analysis(pd.DataFrame({'x': [1.0, 2.0]}), ['Oslo.epw'], out_dir=str(tmp_path))
    assert robustness['Total_Energy_kWh'].tolist() == [11.0, 22.0]
    assert (tmp_path / 'plot_robustness_analysis.png').is_file()


def test_the_column_with_the_same_capitals_goes_first():
    columns = ['Cooling energy_HEATING ROOM', 'Heating:Electricity [J](Hourly)', 'heating:electricity']
    assert first_column_with(columns, 'Heating') == columns[1]
    assert first_column_with(columns, 'heating:E') == columns[1]
    assert first_column_with(columns[:1], 'Heating') == columns[0]
    assert first_column_with(columns, 'Gas') is None and first_column_with([], 'Heating') is None


# ------------------------------------------------------------------------- a study moved with the files of its models

class _ModelWithFiles:
    """A model whose schedules read files of its folder, by default with the absolute paths that a study gives them."""

    def __init__(self, folder, files, absolute=True):
        self.idfname = str(folder / 'm.idf')
        for (name, text) in files:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)
        paths = [str(folder / name) if absolute else name for (name, _) in files]
        self.idfobjects = {'SCHEDULE:FILE': [SimpleNamespace(File_Name=path) for path in paths]}
        self.text = 'Version,25.1;\n' + ''.join(
            f'Schedule:File,\n  Use {n},  !- Name\n  ,\n  {path},  !- File Name\n  1;\n'
            for (n, path) in enumerate(paths))

    def savecopy(self, path):
        Path(path).write_text(self.text, encoding='latin-1')


def test_a_study_moved_with_the_files_of_its_models_is_resumed(tmp_path, monkeypatch):
    """The study gives its models the absolute paths of those files. In another folder they were other models, so a
    resume simulated everything again, which the docstring says that it does not."""
    simulated = []

    def worker(*arguments, **_options):
        simulated.append(arguments[10]['x'])
        return _fake_worker(*arguments)

    def run(folder, text='0\n1\n'):
        simulated.clear()
        sim = _make_lightweight_parametric()
        sim.buildings = [_ModelWithFiles(folder, [('data/use.csv', text), ('more.csv', '1\n')])]
        sim.building = sim.buildings[0]
        (folder / 'Test.epw').write_text('LOCATION,Seville\n')
        monkeypatch.chdir(folder)
        results = sim.run_parametric_simulation(
            out_dir='out', df=pd.DataFrame({'x': [1, 2]}), processes=1, batch_size=1, checkpoint_every_batch=True,
            resume_from_checkpoint=True, keep_dirs=False)
        assert results['energy'].tolist() == [10.0, 20.0]
        return simulated

    monkeypatch.setattr(main_module, '_run_single_evaluation_worker', worker)
    (first, second) = (tmp_path / 'first', tmp_path / 'another place' / 'second')
    assert run(first) == [1, 2] and run(first) == []
    monkeypatch.chdir(tmp_path)
    second.parent.mkdir()
    shutil.move(str(first), str(second))
    assert run(second) == []
    # Another content of one of the files is still another model
    assert run(second, '1\n1\n') == [1, 2]


def test_the_files_of_a_model_are_their_names_and_contents(tmp_path, monkeypatch):
    def content(folder, *files, **options):
        model = _ModelWithFiles(tmp_path / folder, files, **options)
        model.savecopy(model.idfname)
        monkeypatch.chdir(tmp_path / folder)
        return {'idf': SimulationBase._content_digest(model.idfname, idf=True),
                **SimulationBase._schedule_files_digests(model)}

    (one, two, other) = (('a/use.csv', '0\n'), ('b/use.csv', '1\n'), ('a/use.csv', '2\n'))
    of_the_study = content('first', one, two, one)
    assert content('second', one, two, one) == of_the_study
    # A file of the current folder whose absolute path EnergyPlus may not open keeps its relative one
    assert content('Diseño', one, two, one, absolute=False) == of_the_study
    # Two files with the same name are told apart, and so is the one that each object reads
    assert content('third', one, two, two) != of_the_study != content('fourth', two, one, one)
    assert content('fifth', other, two, other) != of_the_study
