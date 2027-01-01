"""The files with the results of a study: how they are read, and what the other files of their folder are.

``run_parametric_simulation`` and ``run_optimisation`` write, beside the results (CSV, pickle and JSON), files that are
not results: the checkpoints with which a study goes on (``resume_from_checkpoint``) and the summary of the results. The
loads and the comparisons refuse them with an error that says what the file is and what it is for.
"""

import json
import os
import pickle
import re
from typing import Any, Literal, Optional, Union

import pandas as pd

from accim.utils.session import read_pickle_of_any_system

PathType = Union[str, os.PathLike]

#: The format of a file, by the extension of its name
_FORMATS = {'.pkl': 'pickle', '.pickle': 'pickle', '.json': 'JSON', '.csv': 'CSV'}
#: What each kind of run is called, its method and the beginning of the names of its files
_RUNS = {'parametric': ('a parametric study', 'run_parametric_simulation', 'outputs_param_simulation'),
         'optimisation': ('an optimisation', 'run_optimisation', 'outputs_optimisation')}
#: The names of the files of a study that are not its results
_OTHER_FILES = re.compile(r'(outputs_(param_simulation|optimisation)_checkpoint|simulation_summary)_', re.IGNORECASE)
#: The folder with the results of each batch of a parametric study
_BATCHES = 'outputs_param_simulation_batches'


def _run_of_checkpoint(content: Any) -> Optional[str]:
    """'parametric' or 'optimisation', if the content of a file is that of one of their checkpoints, or of the
    ``.meta.json`` beside it."""
    if isinstance(content, dict) and 'checkpoint_path' in content:
        for (run, keys) in (('parametric', {'completed_signatures', 'completed_tasks'}),
                            ('optimisation', {'cases', 'completed_cases'})):
            if keys & set(content):
                return run
    return None


def _what_it_is(content: Any) -> tuple:
    """What the content of a file without a table of results is, and what to do with it, for an error."""
    run = _run_of_checkpoint(content)
    if run is not None:
        (study, method, files) = _RUNS[run]
        kept = {'completed_signatures', 'cases'} & set(content)
        return (f'the checkpoint of {study}' if kept else f'the summary of the checkpoint of {study}',
                f'To go on with that run, or to have the results of the simulations that it has done, call {method}() '
                f'with the same out_dir and resume_from_checkpoint=True. The results of each run are in the files '
                f'{files}_<date>_<time> (.pkl, .json and .csv) of that folder.')
    if isinstance(content, dict):
        if 'summary_json_path' in content:
            return ('the summary of some results (export_simulation_summary_json)',
                    'The results are in the files outputs_param_simulation_<date>_<time> or '
                    'outputs_optimisation_<date>_<time> (.pkl, .json and .csv).')
        if 'accim_session' in content:
            return 'a session saved with accim.utils.save_session()', 'Open it with accim.utils.load_session().'
        keys = list(content)
        return f"a dict with the keys {keys[:8]}{'...' if len(keys) > 8 else ''}", ''
    return f'an object of the type {type(content).__name__}', ''


def _content_of(path: PathType, kind: str) -> Any:
    """What a file has: a table, or the object of a pickle or JSON file.

    :raises ValueError: If it cannot be read as a file of that format, with the path and the format.
    """
    try:
        if kind == 'CSV':
            return pd.read_csv(path)
        if kind == 'JSON':
            with open(path, 'r', encoding='utf-8') as file:
                return json.load(file)
        return read_pickle_of_any_system(path)
    except (pickle.UnpicklingError, EOFError, ValueError) as error:
        raise ValueError(f'{path} could not be read as a {kind} file: {type(error).__name__}: {error}') from error


def read_results(path: PathType, kind: Optional[Literal['pickle', 'JSON', 'CSV']] = None,
                 what: str = 'a table of results', other_json: bool = False) -> pd.DataFrame:
    """The table of a file of results, with what a pickle or JSON file says of them in its ``attrs``.

    :param path: The file. Its format is that of the extension of its name (.pkl or .pickle, .json, .csv).
    :param kind: The format of a file with another extension.
    :param what: What the file should have, for the errors.
    :param other_json: Whether a JSON file that accim did not write is read with ``pandas.read_json``.
    :raises ValueError: If the file has no table, and then the error says what it is, or cannot be read.
    """
    extension = os.path.splitext(os.fspath(path))[1].lower()
    kind = _FORMATS.get(extension, kind)
    if kind is None:
        raise ValueError(f'{path} has the extension {extension!r}: the files of results are .pkl, .pickle, .json or '
                         '.csv.')
    content = _content_of(path, kind)
    if kind == 'JSON' and isinstance(content, dict) and 'data' in content:
        table = pd.DataFrame(content['data'])
        attrs = content.get('attrs')
        table.attrs.update(attrs if isinstance(attrs, dict) else {})
        if content.get('idf_backup_path'):
            table.attrs.setdefault('idf_backup_path', content['idf_backup_path'])
        return table
    if isinstance(content, pd.DataFrame):
        return content
    (is_, advice) = _what_it_is(content)
    if kind == 'JSON' and other_json and not advice:
        return pd.read_json(path)
    raise ValueError(f'{path} is {is_}, not {what}.{" " if advice else ""}{advice}')


def read_hourly_table(path: PathType, kind: Literal['pickle', 'CSV']) -> pd.DataFrame:
    """The hourly table of a file. A CSV file has its dates as texts, which are read as dates here: until 2027-01-01
    they stayed as texts, and the tables of days and months of a loaded CSV file could not be made."""
    table = read_results(path, kind, what='an hourly table')
    if 'datetime' in table.columns and not pd.api.types.is_datetime64_any_dtype(table['datetime']):
        try:
            table['datetime'] = pd.to_datetime(table['datetime'], format='ISO8601')
        except (TypeError, ValueError):
            pass  # Not the dates that accim writes: they stay as they are
    return table


def check_checkpoint(path: PathType, run: Literal['parametric', 'optimisation'], content: Any = None) -> None:
    """Raise a ``ValueError`` if the file that a run has to resume (``resume_from_checkpoint``) is not a checkpoint of
    that kind of run, which would write its own over it.

    :param content: What the file has, if it has been read already.
    """
    if content is None:
        content = _content_of(path, _FORMATS.get(os.path.splitext(os.fspath(path))[1].lower(), 'pickle'))
    if isinstance(content, pd.DataFrame):
        if run == 'parametric' and '_accim_task_signature' in content.columns:
            return  # The legacy format of the checkpoints
        is_ = 'a table'
    else:
        if _run_of_checkpoint(content) == run and {'completed_signatures', 'cases'} & set(content):
            return
        (is_, advice) = _what_it_is(content)
        if run == 'optimisation' and isinstance(content, dict) and not advice:
            return  # The legacy format of those of the optimisations, the cases alone
    (study, _, files) = _RUNS[run]
    raise ValueError(f'resume_from_checkpoint: {path} is {is_}, not the checkpoint of {study}, which is the file '
                     f'{files}_checkpoint_latest.pkl of its folder. Nothing has been simulated.')


def may_have_results(path: PathType) -> bool:
    """Whether a file found in a folder can be one of results, by its name: the checkpoints of the studies, the batches
    of the parametric ones and the summaries are not."""
    (folder, name) = os.path.split(os.path.abspath(os.fspath(path)))
    return not _OTHER_FILES.match(name) and os.path.basename(folder) != _BATCHES
