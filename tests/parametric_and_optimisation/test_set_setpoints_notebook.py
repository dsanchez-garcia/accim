"""Tests for the notebook of the setpoints of the SET of the examples of the parametric module, tutorial 11
(accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples), and for its page of the documentation
(accim 1.2.0; the last of the extensions of the setpoints of the SET that the author asked for on 2026-12-09, done on
2026-12-12).

The notebook runs a parametric simulation of the setpoints of the SET with their hook ('set setpoints') and an
optimisation of the causal SET band with the fallback of the EMS ('sun2026 setpoints'), whose objective and
constraints of the comfort are readers SetComfort. Its page of the documentation is a copy that was run beforehand
(docs/prepare_parametric_notebooks.py): Read the Docs does not run the notebooks. The last test runs the code of the
notebook, as it is but for a run period of two days, in a process of its own.

Since 2026-12-22 (asked by the author), the parametric simulation is in mixed mode, and the notebook draws two
figures of the hourly results of two rows of its plan (the temperatures, the electricity for heating and cooling
and the air changes of the natural ventilation of a week); the optimisation stays in full air-conditioning.
"""
import ast
import importlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
NAME = '11_set_setpoints_parametric_and_optimization'
EXAMPLES = REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
NOTEBOOK = EXAMPLES / f'{NAME}.ipynb'
PAGES = REPO / 'docs' / 'source' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
PAGE = PAGES / f'{NAME}.ipynb'
EXPORT_SCRIPT = REPO / 'docs' / 'prepare_parametric_notebooks.py'

needs_notebook = pytest.mark.skipif(not NOTEBOOK.exists(), reason='needs the sample files of the repository')
needs_page = pytest.mark.skipif(not (NOTEBOOK.exists() and PAGE.exists()),
                                reason='needs the sample files and the documentation of the repository')

#: The code that runs the cells of the notebook in a process of its own, in its working folder. The cells run in the
#: main module of a script, whose guard keeps the processes of the simulations from running them again; the values of
#: OVERRIDES replace those of the notebook after the cell that sets each one, and the results are saved at the end.
RUNNER = '''
import json
import sys

if __name__ == '__main__':
    notebook, overrides = sys.argv[1], json.loads(sys.argv[2])
    cells = json.load(open(notebook, encoding='utf-8'))['cells']
    namespace = {'__name__': '__main__'}
    for number, cell in enumerate(cells):
        if cell['cell_type'] != 'code':
            continue
        exec(compile(cell['source'], f'<cell {number}>', 'exec'), namespace)
        for name in [name for name in overrides if name in namespace]:
            namespace[name] = overrides.pop(name)
    assert not overrides, sorted(overrides)
    namespace['outputs'].to_csv('test_parametric.csv', index=False)
    namespace['summary'].to_csv('test_summary.csv', index=False)
    namespace['outputs_optim'].to_csv('test_optimisation.csv', index=False)
    namespace['pareto'].to_csv('test_pareto.csv', index=False)
    namespace['hourly'].to_csv('test_hourly.csv', index=False)
    names = {key: namespace[key].name for key in ('discomfort', 'in_band', 'at_limit')}
    names['readers_set'] = list(namespace['readers_set']['name'])
    names['figures'] = {key: [axis.get_title(loc='left') for axis in namespace[key].axes]
                        for key in ('figure_winter', 'figure_spring')}
    json.dump(names, open('test_names.json', 'w', encoding='utf-8'))
'''


def _cells(path):
    notebook = json.loads(path.read_text(encoding='utf-8'))
    sources = [cell['source'] if isinstance(cell['source'], str) else ''.join(cell['source'])
               for cell in notebook['cells']]
    return notebook, [(cell['cell_type'], source) for cell, source in zip(notebook['cells'], sources)]


@needs_notebook
def test_the_notebook_is_as_those_of_its_folder():
    notebook, cells = _cells(NOTEBOOK)
    other, _ = _cells(EXAMPLES / '07_basic_multiobjective_optimization.ipynb')

    # The format of the notebooks of the folder, which are distributed without their outputs
    assert (notebook['nbformat'], notebook['nbformat_minor']) == (other['nbformat'], other['nbformat_minor'])
    assert notebook['metadata'] == other['metadata']
    code = [cell for cell in notebook['cells'] if cell['cell_type'] == 'code']
    assert code and all(cell['outputs'] == [] and cell['execution_count'] is None for cell in code)
    # Its title, and an explanation before each code cell (the style of the series)
    assert cells[0][0] == 'markdown' and cells[0][1].startswith('# 11 - ')
    assert all(cells[number - 1][0] == 'markdown' for number, (kind, _) in enumerate(cells) if kind == 'code')
    for number, (kind, source) in enumerate(cells):
        if kind == 'code':
            compile(source, f'<cell {number}>', 'exec')
    # The two parts: the setpoints of the SET with their hook, and the causal SET band with the fallback of the EMS
    sources = '\n'.join(source for kind, source in cells if kind == 'code')
    assert 'parameters_type="set setpoints"' in sources and 'parameters_type="sun2026 setpoints"' in sources
    assert '"ems_fallback": True' in sources and 'SetComfort(' in sources and 'hours_at_setpoint_limit' in sources
    # The first one in mixed mode, with the figures of its hourly results; the second one, in full air-conditioning
    assert sources.count('script_type="vrf_mm"') == 1 and sources.count('script_type="vrf_ac"') == 1
    assert sources.index('script_type="vrf_mm"') < sources.index('script_type="vrf_ac"')
    assert sources.count('load_sample_model(full_air_conditioning=True)') == 1
    assert 'get_hourly_df_parametric(' in sources and 'def plot_hourly_week(hourly, ' in sources
    assert sources.count(' = plot_hourly_week(hourly, FIGURE_ROWS, first_day=') == 2
    # No call that would wait for a window to be closed where the code runs without a notebook (the last test)
    assert 'plt.show(' not in sources
    # The sample files that it reads are those of its folder
    tree = ast.parse(sources)
    names = {node.targets[0].id: node.value for node in ast.walk(tree)
             if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    assert (EXAMPLES / ast.literal_eval(names['idf_file'])).exists()
    assert all((EXAMPLES / epw).exists() for epw in ast.literal_eval(names['epw_list']))
    assert ast.literal_eval(names['RUN_PERIOD']) == {
        'runperiod_begin_month': 1, 'runperiod_begin_day_of_month': 1,
        'runperiod_end_month': 12, 'runperiod_end_day_of_month': 31}


@needs_notebook
def test_the_notebook_imports_names_that_accim_has():
    pytest.importorskip('besos')
    _, cells = _cells(NOTEBOOK)
    imports = [node for kind, source in cells if kind == 'code' for node in ast.parse(source).body
               if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert imports
    for node in imports:
        if isinstance(node, ast.Import):
            for alias in node.names:
                importlib.import_module(alias.name)
        else:
            module = importlib.import_module(node.module)
            for alias in node.names:
                if not hasattr(module, alias.name):
                    # A module of the package, which is an attribute of it once it is imported
                    importlib.import_module(f'{node.module}.{alias.name}')
    # The parameters and the metrics of its studies are those of the parametric module
    from accim.parametric_and_optimisation import params_dicts
    from accim.parametric_and_optimisation.objectives import SetComfort

    sources = '\n'.join(source for kind, source in cells if kind == 'code')
    tree = ast.parse(sources)
    names = {node.targets[0].id: node.value for node in ast.walk(tree)
             if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    assert set(ast.literal_eval(names['set_parameters'])) <= set(params_dicts.set_setpoints_params)
    assert set(ast.literal_eval(names['sun2026_parameters'])) <= set(params_dicts.sun2026_setpoints_params)
    metrics = [keyword.value.value for node in ast.walk(tree)
               if isinstance(node, ast.Call) and getattr(node.func, 'id', None) == 'SetComfort'
               for keyword in node.keywords if keyword.arg == 'metric']
    assert sorted(metrics) == ['hours at setpoint limit', 'mean absolute causal TSV', 'percentage in causal band']
    assert set(metrics) <= set(SetComfort.METRICS)


@needs_page
def test_the_page_of_the_documentation_is_the_notebook_with_its_outputs():
    _, cells = _cells(NOTEBOOK)
    page, shown = _cells(PAGE)

    # The same cells, run: the page has the code of the notebook, as the export of the documentation checks
    assert shown == cells
    outputs = {number: cell['outputs'] for number, cell in enumerate(page['cells']) if cell['cell_type'] == 'code'}
    assert not [number for number, cell_outputs in outputs.items()
                for output in cell_outputs if output.get('output_type') == 'error']
    text = {number: ''.join(output['text'] if isinstance(output.get('text'), str) else ''.join(output.get('text', []))
                            for output in cell_outputs if output.get('output_type') == 'stream')
            for number, cell_outputs in outputs.items()}
    run = {'parametric': next(number for number, (kind, source) in enumerate(cells)
                              if kind == 'code' and 'run_parametric_simulation(' in source),
           'optimisation': next(number for number, (kind, source) in enumerate(cells)
                                if kind == 'code' and 'run_optimisation(' in source)}
    # Its results: the eight rows of the plan, and the evaluations of the optimisation with their Pareto flags
    assert 'Rows: 8' in text[run['parametric']]
    assert 'Rows: 12' in text[run['optimisation']] and 'pareto-optimal' in text[run['optimisation']]
    summary = next(number for number, (kind, source) in enumerate(cells) if kind == 'code' and 'summary = ' in source)
    assert 'At limit (h)' in text[summary] and 'Cooling (kWh)' in text[summary]
    # The hourly results of two rows of the plan, a year of each one, and the two figures of a week of them
    figures = next(number for number, (kind, source) in enumerate(cells)
                   if kind == 'code' and 'plot_hourly_week(hourly, ' in source)
    assert run['parametric'] < summary < figures < run['optimisation']
    assert 'Hourly rows: 17520' in text[figures]
    assert len([output for output in outputs[figures] if 'image/png' in output.get('data', {})]) == 2
    pareto = next(number for number, (kind, source) in enumerate(cells) if kind == 'code' and 'pareto = ' in source)
    assert 'HVAC (kWh)' in text[pareto] and 'Mean |TSV|' in text[pareto] and 'In band (%)' in text[pareto]
    # No path of the computer that ran it
    assert not [marker for marker in ('\\Users\\', '/Users/', 'AppData') if marker in PAGE.read_text(encoding='utf-8')]

    # The pages that list it: the index of the examples and the topics of the page of the parametric module
    index = (PAGES / 'index.rst').read_text(encoding='utf-8')
    assert f'   {NAME}\n' in index.replace('\r\n', '\n')
    topics = (REPO / 'docs' / 'source' / 'parametric_and_optimisation.rst').read_text(encoding='utf-8')
    assert f'jupyter_notebooks/parametric_and_optimisation_examples/{NAME}' in topics
    # And the script that runs and exports the notebooks of the documentation takes it
    spec = importlib.util.spec_from_file_location(EXPORT_SCRIPT.stem, EXPORT_SCRIPT)
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    assert NOTEBOOK in export._notebooks() and export._notebooks(only=['11']) == [NOTEBOOK]


def _energyplus_of_the_notebook():
    """The folder of the EnergyPlus version of the sample models of the notebooks, with its Python API, or None."""
    from accim.energyplus import find_energyplus

    folder = find_energyplus('25.2', required=False)
    return folder if folder is not None and (folder / 'pyenergyplus').is_dir() else None


@needs_notebook
def test_the_notebook_runs_with_a_short_run_period(tmp_path):
    pytest.importorskip('besos')
    if _energyplus_of_the_notebook() is None:
        pytest.skip('needs EnergyPlus 25.2, the version of the sample models of the notebooks, with its Python API')
    try:
        importlib.import_module('pythermalcomfort.models')
    except ImportError as error:
        pytest.skip(f'needs pythermalcomfort.models: {error}')
    _, cells = _cells(NOTEBOOK)
    for path in EXAMPLES.iterdir():
        if path.suffix.lower() in ('.idf', '.epw'):
            (tmp_path / path.name).write_bytes(path.read_bytes())
    (tmp_path / 'runner.py').write_text(RUNNER, encoding='utf-8')
    # Two days of July in place of the year, and two simulations at a time
    overrides = {'RUN_PERIOD': {'runperiod_begin_month': 7, 'runperiod_begin_day_of_month': 15,
                                'runperiod_end_month': 7, 'runperiod_end_day_of_month': 16},
                 'PROCESSES': 2}
    # The figures of the notebook are drawn without a window (the backend of matplotlib for files)
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [str(REPO)] + [path for path in os.environ.get('PYTHONPATH', '').split(os.pathsep) if path]),
        PYTHONIOENCODING='utf-8', MPLBACKEND='Agg')

    run = subprocess.run([sys.executable, 'runner.py', str(NOTEBOOK), json.dumps(overrides)], cwd=tmp_path,
                         env=environment, capture_output=True, text=True, encoding='utf-8', errors='replace')

    assert run.returncode == 0, run.stdout[-3000:] + run.stderr[-6000:]
    names = json.loads((tmp_path / 'test_names.json').read_text(encoding='utf-8'))
    # Part 1: the eight rows of the plan of the setpoints of the SET, with their hook
    parametric = pd.read_csv(tmp_path / 'test_parametric.csv')
    summary = pd.read_csv(tmp_path / 'test_summary.csv')
    assert len(parametric) == len(summary) == 8
    assert sorted(map(tuple, parametric[['set_midpoint', 'set_band', 'set_clo']].to_numpy().tolist())) == sorted(
        (midpoint, band, clo) for midpoint in (23.0, 25.0) for band in (4.0, 6.0) for clo in (0.5, 1.0))
    assert len(names['readers_set']) == 2 and all(name.startswith('SETsaturated_') for name in names['readers_set'])
    assert (parametric[names['readers_set']] == 0).all().all() and (summary['At limit (h)'] == 0).all()
    assert list(summary['SET cooling (°C)'] - summary['SET heating (°C)']) == list(summary['set_band'])
    cooling = parametric.set_index(['set_midpoint', 'set_band', 'set_clo'])['Cooling:Electricity']
    assert (cooling > 0).all() and len(set(cooling)) == 8
    for band in (4.0, 6.0):
        for clo in (0.5, 1.0):
            # A higher band of the setpoints of the SET needs less cooling in July
            assert cooling[(25.0, band, clo)] < cooling[(23.0, band, clo)]
    for midpoint in (23.0, 25.0):
        for clo in (0.5, 1.0):
            # And so does a wider one
            assert cooling[(midpoint, 6.0, clo)] < cooling[(midpoint, 4.0, clo)]
        for band in (4.0, 6.0):
            # With more clothing, the same setpoints of the SET are lower operative temperatures
            assert cooling[(midpoint, band, 1.0)] > cooling[(midpoint, band, 0.5)]
    # The hourly results of the two rows of the figures (the 48 hours of each one), with the outputs that the figures
    # draw, one for each zone, and without the copies of the setpoints without their tolerance
    hourly = pd.read_csv(tmp_path / 'test_hourly.csv')
    assert len(hourly) == 2 * 48
    assert sorted(set(map(tuple, hourly[['set_midpoint', 'set_band', 'set_clo']].to_numpy().tolist()))) == [
        (23.0, 4.0, 0.5), (25.0, 6.0, 0.5)]
    for output in ('Zone Operative Temperature', 'Adaptive Cooling Setpoint Temperature_',
                   'Adaptive Heating Setpoint Temperature_', 'Ventilation Setpoint Temperature_',
                   'Zone Ventilation Current Density Air Change Rate'):
        columns = [column for column in hourly.columns if output in column]
        assert len(columns) == 2 and hourly[columns].notna().all().all(), output
    assert not [column for column in hourly.columns if 'No Tolerance' in column]
    for column in ('Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)', 'Cooling:Electricity [J](Hourly)',
                   'Heating:Electricity [J](Hourly)'):
        assert hourly[column].notna().all(), column
    # The setpoints of the thermostats are those of the hook: the heating one below the ventilation one, and this one
    # below the cooling one, in every hour of both zones
    for zone in ('Floor_1', 'Floor_2'):
        heating, ventilation, cooling = (
            hourly[next(column for column in hourly.columns if output in column and zone in column)]
            for output in ('Adaptive Heating Setpoint Temperature_', 'Ventilation Setpoint Temperature_',
                           'Adaptive Cooling Setpoint Temperature_'))
        assert (heating < ventilation).all() and (ventilation < cooling).all(), zone
    # The two figures: for each of the two rows, the temperatures, the electricity and the air changes (the run period
    # has neither of their weeks, so both draw its two days)
    assert set(names['figures']) == {'figure_winter', 'figure_spring'}
    for titles in names['figures'].values():
        assert len(titles) == 6 and titles[:2] == ['SET of 21 to 25 °C', 'SET of 22 to 28 °C']
        assert all(title.startswith('Cooling, ') and '; heating, ' in title for title in titles[2:4])
        assert all(title.startswith('Natural ventilation in ') for title in titles[4:])
    assert names['figures']['figure_winter'] == names['figures']['figure_spring']
    # Part 2: the evaluations of the optimisation of the causal SET band, with the fallback of the EMS, in two
    # processes
    optimisation = pd.read_csv(tmp_path / 'test_optimisation.csv')
    assert len(optimisation) == 12
    assert optimisation['set_offset'].between(1.0, 5.0).all()
    assert optimisation['air_velocity_cooling_season'].between(0.1, 0.8).all()
    objectives = ['Electricity:HVAC', names['discomfort']]
    assert names == {**names, 'discomfort': 'Mean absolute causal TSV_Building',
                     'in_band': 'Percentage in causal band_Building', 'at_limit': 'Hours at setpoint limit_Building'}
    assert (optimisation[objectives] > 0).all().all() and optimisation[objectives].notna().all().all()
    assert optimisation[names['in_band']].between(0, 100).all() and (optimisation[names['at_limit']] >= 0).all()
    assert len(set(optimisation['Electricity:HVAC'])) > 1
    # The non-dominated solutions: among the evaluations that meet the constraints (or, if none does, those that are
    # the closest to them), those that have no other one better in both objectives
    violation = ((90 - optimisation[names['in_band']]).clip(lower=0)
                 + optimisation[names['at_limit']].clip(lower=0))
    candidates = optimisation[violation == violation.min()]
    flagged = optimisation[optimisation['pareto-optimal'].astype(bool)]
    assert len(flagged) >= 1 and set(flagged.index) <= set(candidates.index)
    for index, row in candidates.iterrows():
        dominated = any((other[objectives] <= row[objectives]).all() and (other[objectives] < row[objectives]).any()
                        for _, other in candidates.iterrows())
        assert bool(row['pareto-optimal']) is not dominated, (index, dominated)
    # The folders of the results are those of the notebook, in its working folder
    assert (tmp_path / 'nb11_set_setpoints_parametric_results').is_dir()
    assert (tmp_path / 'nb11_set_setpoints_optimization_results').is_dir()
