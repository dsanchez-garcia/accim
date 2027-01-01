"""Tests for the executed notebooks that the documentation shows (docs/source/jupyter_notebooks).

Read the Docs does not run the notebooks: it shows the outputs saved in these copies, which
docs/prepare_howto_notebooks.py and docs/prepare_parametric_notebooks.py export. The export drops
the state of the widgets (metadata.widgets), without which nbsphinx shows their views as empty
outputs: the page of tutorial 10 showed two empty outputs, the progress bars of tqdm of its
robustness analysis. And it gives the file of a cell, which the warnings of accim show since they
point to the line of the user, the same name in every run.
"""
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PAGES = sorted((REPO / 'docs' / 'source' / 'jupyter_notebooks').rglob('*.ipynb'))
EXPORT_SCRIPT = REPO / 'docs' / 'prepare_parametric_notebooks.py'
HOWTO_EXPORT_SCRIPT = REPO / 'docs' / 'prepare_howto_notebooks.py'
WIDGET_VIEW = 'application/vnd.jupyter.widget-view+json'


def _outputs(page):
    notebook = json.loads(page.read_text(encoding='utf-8'))
    return [
        (index, output)
        for (index, cell) in enumerate(notebook['cells']) if cell['cell_type'] == 'code'
        for output in cell.get('outputs', [])
    ]


def _export_module(script=EXPORT_SCRIPT):
    pytest.importorskip('numpy')
    spec = importlib.util.spec_from_file_location(script.stem, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.skipif(not PAGES, reason='needs the documentation of the repository')
@pytest.mark.parametrize('page', PAGES, ids=[p.relative_to(REPO / 'docs' / 'source').as_posix() for p in PAGES])
def test_the_pages_show_every_output(page):
    outputs = _outputs(page)
    widgets = [index for (index, output) in outputs if WIDGET_VIEW in output.get('data', {})]
    errors = [index for (index, output) in outputs if output.get('output_type') == 'error']
    empty = [
        index for (index, output) in outputs
        if output.get('output_type') == 'stream'
        and not (output['text'] if isinstance(output['text'], str) else ''.join(output['text'])).strip()
    ]
    temporary = [index for (index, output) in outputs if 'ipykernel_' in json.dumps(output)]

    assert not widgets, f'cells with views of widgets, shown as empty outputs: {widgets}'
    assert not errors, f'cells with errors: {errors}'
    assert not empty, f'cells with empty streams: {empty}'
    assert not temporary, f'cells with the temporary file of a cell, whose name changes in every run: {temporary}'


@pytest.mark.skipif(not EXPORT_SCRIPT.exists(), reason='needs the scripts of the documentation')
def test_the_export_drops_the_views_of_widgets():
    export = _export_module()
    progress_bar = {
        'output_type': 'display_data', 'metadata': {},
        'data': {WIDGET_VIEW: {'model_id': 'a', 'version_major': 2, 'version_minor': 0},
                 'text/plain': 'Executing:   0%|          | 0/1 [00:00<?, ?row/s]'},
    }
    other_widget = {
        'output_type': 'display_data', 'metadata': {},
        'data': {WIDGET_VIEW: {'model_id': 'b', 'version_major': 2, 'version_minor': 0},
                 'text/html': '<b>Done</b>', 'text/plain': 'Done'},
    }
    log = {'output_type': 'stream', 'name': 'stdout', 'text': 'Running EnergyPlus...\n'}

    cleaned = export._clean_outputs([log, progress_bar, other_widget], replacements=[], max_width=1400)

    assert cleaned[0] == log
    assert len(cleaned) == 2
    assert cleaned[1]['data'] == {'text/html': '<b>Done</b>', 'text/plain': 'Done'}


@pytest.mark.skipif(not EXPORT_SCRIPT.exists(), reason='needs the scripts of the documentation')
@pytest.mark.parametrize('path', [
    'C:\\Users\\Jo Doe\\AppData\\Local\\Temp\\ipykernel_18724\\2817364512.py',
    '/tmp/ipykernel_4021/2817364512.py',
    '/var/folders/x1/T/ipykernel_33/90.py',
])
def test_the_export_gives_the_file_of_a_cell_the_same_name_in_every_run(path):
    export = _export_module()
    home = path.partition('ipykernel_')[0]
    text = (f'{path}:3: UserWarning: The model has no zones.\n  z = AddAccis(\n'
            f'{home}model.idf was read; see {path}:12: UserWarning: Other.\n')
    warning = {'output_type': 'stream', 'name': 'stderr', 'text': text}

    [cleaned] = export._clean_outputs([warning], replacements=[(home, '~/')], max_width=1400)

    assert cleaned['text'] == ('<cell>:3: UserWarning: The model has no zones.\n  z = AddAccis(\n'
                               '~/model.idf was read; see <cell>:12: UserWarning: Other.\n')


@pytest.mark.skipif(not HOWTO_EXPORT_SCRIPT.exists(), reason='needs the scripts of the documentation')
def test_the_warnings_of_a_cell_with_answers_show_its_lines_in_the_notebook():
    # The cell is run after a few lines that answer the questions of AddAccis(), which are not in the notebook
    export = _export_module(HOWTO_EXPORT_SCRIPT)
    added = len(export._INPUT_PREFIX.format(answers='["y"]').splitlines())
    outputs = [{'output_type': 'stream', 'name': 'stderr',
                'text': f'C:\\Temp\\ipykernel_1\\23.py:{added + 2}: UserWarning: A model:12: b\n  AddAccis()\n'},
               {'output_type': 'display_data', 'metadata': {}, 'data': {'text/plain': '12'}}]

    export._without_prefix_lines(outputs)

    assert outputs[0]['text'] == 'C:\\Temp\\ipykernel_1\\23.py:2: UserWarning: A model:12: b\n  AddAccis()\n'
    assert outputs[1]['data'] == {'text/plain': '12'}


@pytest.mark.skipif(not HOWTO_EXPORT_SCRIPT.exists(), reason='needs the scripts of the documentation')
def test_the_export_does_not_shorten_the_outputs_that_it_joins():
    # Joined, these two outputs have 100 lines: the export of the How-to Guides joined them and then shortened them,
    # which hid the size of the results and the confirmation of AddAccis() in the page of using_addAccis
    export = _export_module(HOWTO_EXPORT_SCRIPT)
    log = {'output_type': 'stream', 'name': 'stdout', 'text': ''.join(f'output IDF {i}\n' for i in range(60))}
    question = {'output_type': 'stream', 'name': 'stdout', 'text': ''.join(f'question {i}: y\n' for i in range(40))}

    joined = export._merge_streams([log, question])

    assert ''.join(output['text'] for output in joined) == log['text'] + question['text']
    assert not [output for output in joined
                if 'not shown in the documentation' in export.parametric._clean_stream(output['text'])]
