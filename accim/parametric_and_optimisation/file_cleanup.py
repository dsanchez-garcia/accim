"""Utilities to normalize and apply simulation output cleanup policies.

This module centralizes extension-policy validation used by parametric and
optimisation workflows to prune temporary simulation files safely. It also
finds the folders of the simulations of some results that are now in another
place (``find_moved_simulations``).

Usage
-----
Use ``normalize_sim_file_cleanup_options`` when validating user arguments and
``prune_simulation_output_files`` to apply the cleanup at the end of a run.

Examples
--------
extensions, policy = normalize_sim_file_cleanup_options(['csv', '.err'], 'keep')
stats = prune_simulation_output_files('path/to/sim', extensions, policy)
"""

import os
import re
import shutil
from typing import Any, Iterable, Literal, Optional, Sequence, Union

SimFilePolicy = Literal['keep', 'delete']

#: The columns of the results with the folder of each simulation, or with a file of it
SIMULATION_PATH_COLUMNS = ('output_dir', 'simulation_directory', 'simulation_output_csv_path')
#: A path of a simulation: the folder of the results, the names that besos gives to that of the simulation inside it
#: (which are not repeated in another one), and the rest. With the separators of any operating system
_PATH_OF_A_SIMULATION = re.compile(r'(.*[\\/])?(BESOS_Output[^\\/]*[\\/]+[^\\/]+)(.*)', flags=re.DOTALL)
#: The path of another file: its folder and its name
_PATH_OF_A_FILE = re.compile(r'(.*[\\/])?([^\\/]+)()', flags=re.DOTALL)


def epw_label(epw: str) -> str:
    """The name of a weather file in the results: its path without the extension .epw.

    Parameters
    ----------
    epw : str
        Name or path of the weather file.

    Returns
    -------
    str
        The same text without '.epw' at its end.

    Usage
    -----
    Names the weather file of each simulation. Until 2026-12-31, the name ended at the first '.epw' of the path, so all
    the files of a folder such as 'my.epws' had the same one.

    Examples
    --------
    epw_label('Seville.epw')  # 'Seville'
    """
    return epw[:-len('.epw')] if epw.endswith('.epw') else epw


def _normalise_extension_token(token: str, argument_name: str) -> str:
    """Normalize one extension token to a lowercase ``.ext`` format.

    Parameters
    ----------
    token : str
        Raw extension token provided by the caller (for example ``csv`` or
        ``*.err``).
    argument_name : str
        Argument name used to build precise validation error messages.

    Returns
    -------
    str
        Normalized extension in lowercase dot-prefixed format.

    Usage
    -----
    Called by higher-level validators before comparing extension sets.

    Examples
    --------
    ext = _normalise_extension_token('*.ERR', argument_name='sim_files_extensions')
    """
    value = str(token).strip().lower()
    if len(value) == 0:
        raise ValueError(f"Argument '{argument_name}' contains an empty extension value.")
    if value in ('*', '.*', '*.*'):
        # No file has it: 'keep' would delete them all
        raise ValueError(f"Argument '{argument_name}' needs extensions, such as 'csv'. Got: {token!r}, which is every "
                         "file: leave it out to keep them all, or do not keep the folders of the simulations.")

    if value.startswith('*.'):
        value = value[1:]

    if value.startswith('*') and len(value) > 1:
        value = value[1:]

    if not value.startswith('.'):
        value = f'.{value}'

    if value == '.':
        raise ValueError(f"Argument '{argument_name}' contains an invalid extension value: {token!r}")

    return value


def _normalise_extensions_list(
    sim_files_extensions: Union[str, Sequence[str]],
    argument_name: str,
) -> tuple[str, ...]:
    """Normalize and deduplicate extension collections.

    Parameters
    ----------
    sim_files_extensions : Union[str, Sequence[str]]
        One extension token or a sequence of extension tokens.
    argument_name : str
        Argument name used for error reporting.

    Returns
    -------
    tuple[str, ...]
        Sorted tuple of unique normalized extensions.

    Usage
    -----
    Used by cleanup-option parsing before policy logic is evaluated.

    Examples
    --------
    exts = _normalise_extensions_list(['csv', '.err', '*.csv'], 'sim_files_extensions')
    """
    if isinstance(sim_files_extensions, str):
        raw_values = [sim_files_extensions]
    elif isinstance(sim_files_extensions, Sequence):
        raw_values = list(sim_files_extensions)
    else:
        raise TypeError(
            f"Argument '{argument_name}' must be a string or a sequence of strings. "
            f"Got: {type(sim_files_extensions).__name__}."
        )

    if len(raw_values) == 0:
        raise ValueError(f"Argument '{argument_name}' cannot be an empty sequence.")

    normalised = []
    seen = set()
    for value in raw_values:
        if not isinstance(value, str):
            raise TypeError(
                f"Argument '{argument_name}' must contain only strings. "
                f"Found: {type(value).__name__}."
            )
        extension = _normalise_extension_token(value, argument_name=argument_name)
        if extension not in seen:
            seen.add(extension)
            normalised.append(extension)

    if len(normalised) == 0:
        raise ValueError(f"Argument '{argument_name}' does not contain valid extension values.")

    return tuple(sorted(normalised))


def _normalise_policy(sim_files_policy: str, argument_name: str = 'sim_files_policy') -> SimFilePolicy:
    """Validate and normalize the file cleanup policy token.

    Parameters
    ----------
    sim_files_policy : str
        Requested cleanup policy. Valid values are ``'keep'`` and ``'delete'``.
    argument_name : str
        Argument name used in validation errors.

    Returns
    -------
    SimFilePolicy
        Normalized cleanup policy.

    Usage
    -----
    Called before cleanup evaluation to guarantee policy consistency.

    Examples
    --------
    policy = _normalise_policy('KEEP')
    """
    policy = str(sim_files_policy).strip().lower()
    if policy not in {'keep', 'delete'}:
        raise ValueError(
            f"Invalid {argument_name}={sim_files_policy!r}. Valid values are: ['delete', 'keep']."
        )
    return policy  # type: ignore[return-value]


def normalize_sim_file_cleanup_options(
    sim_files_extensions: Optional[Union[str, Sequence[str]]] = None,
    sim_files_policy: str = 'keep',
) -> tuple[Optional[tuple[str, ...]], SimFilePolicy]:
    """Validate and normalize simulation file cleanup options.

    Parameters
    ----------
    sim_files_extensions : Optional[Union[str, Sequence[str]]]
        Extensions used by cleanup logic. If ``None``, cleanup is disabled.
    sim_files_policy : str
        Cleanup policy. ``'keep'`` means keep listed extensions and delete the
        rest; ``'delete'`` means delete only listed extensions.

    Returns
    -------
    tuple[Optional[tuple[str, ...]], SimFilePolicy]
        Pair ``(extensions, policy)`` where ``extensions`` is ``None`` when no
        cleanup should be applied.

    Usage
    -----
    Call this function once after reading user options and pass the normalized
    output to cleanup utilities.

    Examples
    --------
    extensions, policy = normalize_sim_file_cleanup_options(['csv', '.err'], 'delete')
    """
    policy = _normalise_policy(sim_files_policy)
    if sim_files_extensions is None:
        return None, policy

    extensions = _normalise_extensions_list(
        sim_files_extensions=sim_files_extensions,
        argument_name='sim_files_extensions',
    )
    return extensions, policy


def sim_file_policy_will_remove_extension(
    sim_files_extensions: Optional[Union[str, Sequence[str]]],
    sim_files_policy: str,
    extension: str,
) -> bool:
    """Check whether a cleanup configuration removes a specific extension.

    Parameters
    ----------
    sim_files_extensions : Optional[Union[str, Sequence[str]]]
        Extension configuration passed by the caller.
    sim_files_policy : str
        Cleanup policy token (``'keep'`` or ``'delete'``).
    extension : str
        Extension to test against the configured policy.

    Returns
    -------
    bool
        ``True`` when files with ``extension`` would be removed.

    Usage
    -----
    Use this helper to decide whether specific file products are expected to be
    deleted before running cleanup.

    Examples
    --------
    remove_err = sim_file_policy_will_remove_extension(['csv'], 'keep', '.err')
    """
    extensions, policy = normalize_sim_file_cleanup_options(
        sim_files_extensions=sim_files_extensions,
        sim_files_policy=sim_files_policy,
    )
    if extensions is None:
        return False

    normalised_extension = _normalise_extension_token(extension, argument_name='extension')
    if policy == 'keep':
        return normalised_extension not in set(extensions)
    return normalised_extension in set(extensions)


def prune_simulation_output_files(
    sim_dir: Union[str, os.PathLike],
    sim_files_extensions: Optional[Union[str, Sequence[str]]],
    sim_files_policy: str = 'keep',
) -> dict:
    """Remove files in ``sim_dir`` according to an extension policy.

    Parameters
    ----------
    sim_dir : Union[str, os.PathLike]
        Root simulation directory to scan recursively.
    sim_files_extensions : Optional[Union[str, Sequence[str]]]
        Extension list used by policy logic. If ``None``, no cleanup is applied.
    sim_files_policy : str
        Cleanup policy. ``'keep'`` keeps listed extensions and removes others;
        ``'delete'`` removes only listed extensions.

    Returns
    -------
    dict
        Cleanup statistics with keys ``processed``, ``scanned_files``,
        ``removed_files``, ``remove_errors``, and ``removed_empty_dirs``.

    Usage
    -----
    Call this function after simulations finish to remove transient files and
    then persist the returned stats for logging.

    Examples
    --------
    stats = prune_simulation_output_files('sim/run_01', ['csv', '.err'], 'delete')
    """
    result = {
        'processed': False,
        'scanned_files': 0,
        'removed_files': 0,
        'remove_errors': 0,
        'removed_empty_dirs': 0,
    }

    extensions, policy = normalize_sim_file_cleanup_options(
        sim_files_extensions=sim_files_extensions,
        sim_files_policy=sim_files_policy,
    )
    if extensions is None:
        return result

    dir_path = os.path.abspath(os.fspath(sim_dir))
    if not os.path.isdir(dir_path):
        return result

    result['processed'] = True

    for root, _, files in os.walk(dir_path):
        for filename in files:
            result['scanned_files'] += 1
            # (the extensions can have several parts, such as '.tar.gz')
            if filename.lower().endswith(extensions) == (policy == 'keep'):
                continue

            file_path = os.path.join(root, filename)
            try:
                os.remove(file_path)
                result['removed_files'] += 1
            except OSError:
                result['remove_errors'] += 1

    for root, dirs, _ in os.walk(dir_path, topdown=False):
        for dirname in dirs:
            subdir_path = os.path.join(root, dirname)
            try:
                if len(os.listdir(subdir_path)) == 0:
                    os.rmdir(subdir_path)
                    result['removed_empty_dirs'] += 1
            except OSError:
                continue

    return result


def paths_beside(paths: Iterable, folder: Union[str, os.PathLike]) -> list:
    """The paths that some results say, with those of now if their folder was moved or comes from another computer.

    The results have the whole path of the folder of each simulation and of the backups of the IDFs. Where there is
    nothing there, the same simulation or backup is looked for, by its name, in the folder where the results are now.

    Parameters
    ----------
    paths : Iterable
        Folders of simulations, files of them or backups of IDFs. The other values, such as the missing ones, stay.
    folder : str or os.PathLike
        The folder of the results now.

    Returns
    -------
    list
        The same values, but the path in ``folder`` of those that are there and not in their path.

    Usage
    -----
    Called when results or checkpoints are read (``find_moved_simulations``).

    Examples
    --------
    paths_beside(['D:/study/BESOS_Output/X1'], 'E:/copy')  # ['E:/copy/BESOS_Output/X1'], if it is only there
    """
    (found, folders) = ([], {})
    for path in paths:
        text = os.fspath(path) if isinstance(path, (str, os.PathLike)) else ''
        match = _PATH_OF_A_SIMULATION.fullmatch(text) or _PATH_OF_A_FILE.fullmatch(text)
        if match is not None:
            (old_folder, name, rest) = match.groups('')
            # (once for each folder: that of a server that is not available takes long to answer)
            if old_folder not in folders:
                folders[old_folder] = os.path.isdir(old_folder or os.curdir)
            if not (folders[old_folder] and os.path.exists(old_folder + name)):
                (here, *inside) = (os.path.join(folder, *re.split(r'[\\/]+', name)), *re.split(r'[\\/]+', rest)[1:])
                if os.path.exists(here):
                    path = type(path)(os.path.join(here, *inside))
        found.append(path)
    return found


def find_moved_simulations(table: Any, folder: Union[str, os.PathLike]) -> int:
    """Write in a table of results where the folders of its simulations are now (``paths_beside``).

    Parameters
    ----------
    table : pd.DataFrame
        Results of simulations, with a row for each one. It is changed.
    folder : str or os.PathLike
        The folder of the file of the results, or of the checkpoint.

    Returns
    -------
    int
        How many simulations were not in the path that the table said.

    Usage
    -----
    Called when results or checkpoints are read.

    Examples
    --------
    find_moved_simulations(results, 'E:/copy')
    """
    moved_simulations = 0
    for column in SIMULATION_PATH_COLUMNS:
        if column in table.columns:
            paths = table[column].dropna().unique()
            moved = {old: new for (old, new) in zip(paths, paths_beside(paths, folder)) if new != old}
            if moved:
                new_paths = table[column].map(moved)
                table[column] = new_paths.where(new_paths.notna(), table[column])
                moved_simulations = max(moved_simulations, len(moved))
    return moved_simulations


def paths_in(*folders: Union[str, os.PathLike]) -> set:
    """Folders that exist and what is directly inside them, to know later what a call added (``created_since``).

    Parameters
    ----------
    *folders : str or os.PathLike
        Folders to list; those that do not exist are left out.

    Returns
    -------
    set
        Absolute paths of the folders and of their files and subfolders.

    Usage
    -----
    Call it before a simulation that writes to folders that may exist.

    Examples
    --------
    existing = paths_in('available_outputs')
    """
    paths = set()
    for folder in folders:
        folder = os.path.abspath(os.fspath(folder))
        if os.path.isdir(folder):
            paths.add(folder)
            paths.update(os.path.join(folder, name) for name in os.listdir(folder))
    return paths


def created_since(existing: set, *folders: Union[str, os.PathLike]) -> list:
    """What a call added to some folders: the folders that did not exist, or the new files and subfolders of the
    others.

    Parameters
    ----------
    existing : set
        What ``paths_in`` returned before the call.
    *folders : str or os.PathLike
        The folders in which the call writes.

    Returns
    -------
    list
        Absolute paths, without those inside another path of the list.

    Usage
    -----
    Give its result to ``remove_paths`` to delete only what a call created.

    Examples
    --------
    remove_paths(created_since(existing, 'available_outputs'))
    """
    created = []
    for folder in dict.fromkeys(os.path.abspath(os.fspath(folder)) for folder in folders):
        if not os.path.isdir(folder):
            continue
        if folder not in existing:
            created.append(folder)
        else:
            created.extend(sorted(paths_in(folder) - existing))
    return created


def remove_paths(paths: Sequence[Union[str, os.PathLike]]) -> None:
    """Delete files and folders; those that cannot be deleted (open in another program) are left.

    Parameters
    ----------
    paths : Sequence
        Files and folders to delete.

    Returns
    -------
    None

    Usage
    -----
    Used with ``created_since`` at the end of the calls that make temporary simulation folders.

    Examples
    --------
    remove_paths(['results/BESOS_Output_1234'])
    """
    for path in paths:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass
