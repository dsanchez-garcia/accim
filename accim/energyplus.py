# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The EnergyPlus installations: their folders, IDD files, versions of IDF files and names of output files."""

import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path
from typing import Iterable, List, Optional, Union

from accim._stack_level import find_stack_level
from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS

__all__ = [
    'ENERGYPLUS_DIR_VARIABLE',
    'default_energyplus_folder',
    'expand_objects',
    'find_energyplus',
    'idd_path',
    'read_idf_version',
    'unsupported_version_message',
]

#: Environment variable with the folder of an EnergyPlus installation, which takes precedence over the
#: default folders when its version is the one needed.
ENERGYPLUS_DIR_VARIABLE = 'ACCIM_ENERGYPLUS_DIR'
#: The prefix of the output files of a simulation that EnergyPlus cannot write with the one asked for
#: (:func:`cannot_write`)
RUN_PREFIX = 'simulation'
#: On Windows, the longest path of a file that EnergyPlus and ReadVarsESO open, also if Windows has its long paths
#: enabled (measured with EnergyPlus 9.4 and 25.1)
_LONGEST_PATH = 259
#: The longest ending of the name of an output file (that of EnergyPlus 26.2)
_LONGEST_ENDING = '_ghedesigner_input.json'
#: The characters that a simulation adds, at most, to the path of the folder of :func:`folder_of_runs`, as in
#: 'accim_run_ep_12345678/idf_9999/epw_999/results/eplus_ghedesigner_outputs/TimeDependentValues.csv'
_LONGEST_RUN = 100
#: The characters that a path cannot have in a field of an IDF file: the first two end it, and the last one begins a
#: comment
NOT_IN_A_FIELD = ',;!'
#: The output files that EnergyPlus deletes at the end of a simulation without values for them, also if they are those
#: of a simulation of before (measured with EnergyPlus 8.9, 9.4, 9.6, 25.1, 25.2, 26.1 and 26.2)
_WITHOUT_VALUES = ('.eso', '.mtr', '.dbg')
#: The files that ExpandObjects leaves in the folder where it runs for the objects of the ground (GroundHeatTransfer).
#: They are not results, and they have the names of those that a user writes for the programs Slab and Basement
_OF_EXPANDOBJECTS = ('GHTIn.idf', 'BasementGHTIn.idf')
_VERSION_OBJECT = re.compile(r'^\s*version\s*,\s*([0-9][0-9.\-]*)\s*[;,]', re.IGNORECASE | re.MULTILINE)


def unsupported_version_message(version: str) -> str:
    """The message of the error for an EnergyPlus version that accim does not support."""
    first, last = SUPPORTED_ENERGYPLUS_VERSIONS[0], SUPPORTED_ENERGYPLUS_VERSIONS[-1]
    return (f'EnergyPlus {version} is not supported. accim only works with the versions between EnergyPlus '
            f'{first} (enter {first}) and EnergyPlus {last} (enter {last}).')


def _major_minor(version: str) -> tuple:
    parts = str(version).replace('-', '.').split('.')
    if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f'{version!r} is not an EnergyPlus version (for instance, 25.1).')
    return parts[0], parts[1]


def default_energyplus_folder(version: str) -> Path:
    """The folder where the EnergyPlus installer puts a version (for instance C:/EnergyPlusV25-1-0)."""
    major, minor = _major_minor(version)
    system = platform.system()
    if system == 'Windows':
        return Path(f'C:/EnergyPlusV{major}-{minor}-0')
    if system == 'Darwin':
        return Path(f'/Applications/EnergyPlus-{major}-{minor}-0')
    return Path(f'/usr/local/EnergyPlus-{major}-{minor}-0')


def csv_output_names(prefix: str, suffix: str = 'C') -> List[str]:
    """The names of the CSV files that EnergyPlus and ReadVarsESO can write for a simulation.

    :param prefix: The prefix of the output files.
    :param suffix: The style of their names: 'C' (prefix.csv, prefixTable.csv...), 'L' (prefixout.csv, prefixtbl.csv...)
        or 'D' (prefix-out.csv, prefix-table.csv...).
    """
    endings = {
        'L': ('out', 'mtr', 'tbl', 'zsz', 'ssz', 'spsz', 'map', 'screen'),
        'D': ('-out', '-meter', '-table', '-zsz', '-ssz', '-spsz', '-map', '-screen'),
    }.get(suffix.upper(), ('', 'Meter', 'Table', 'Zsz', 'Ssz', 'Spsz', 'Map', 'Screen'))
    return [f'{prefix}{ending}.csv' for ending in endings]


def opens(path: Union[str, os.PathLike], field: bool = False) -> bool:
    """Whether EnergyPlus and ReadVarsESO open an absolute path as it is. On Windows, one in ASCII, of 259 characters at
    most: EnergyPlus gives any other character (an accent, for instance) to Windows in UTF-8, which takes it for others
    of its code page, unless that is UTF-8 too. Nor does ReadVarsESO open one with '!', which begins a comment in the
    file with the paths that it gets. On other systems, where it was not measured, any one.

    :param field: True for a path that is in a field of an IDF file, where it cannot have some characters on any system
        (:data:`NOT_IN_A_FIELD`).
    """
    path = os.fspath(path)
    if field and any(character in path for character in NOT_IN_A_FIELD):
        return False
    if platform.system() != 'Windows':
        return True
    try:
        return (len(path) <= _LONGEST_PATH and '!' not in path
                and (path.isascii() or path.encode('mbcs') == path.encode('utf-8')))
    except UnicodeEncodeError:
        return False


def cannot_write(output: str) -> bool:
    """Whether EnergyPlus would not write all the output files of a simulation with the names asked for, since it does
    not open their paths (:func:`opens`). The runners of accim simulate it then with other names (:data:`RUN_PREFIX`) in
    a folder of its own (:func:`folder_of_runs`), with the paths from the folder where it runs (:func:`path_from`), and
    give its files their names when it ends (:func:`put_output_files`).

    What happens was measured on Windows:

    - EnergyPlus 25.1, 25.2, 26.1 and 26.2 change the names of all the output files of a simulation if their prefix has
      a character that is not ASCII ('Cádiz' becomes 'CÃ¡diz'), and there are no CSV files of the outputs and of the
      meters, which ReadVarsESO makes. In a folder whose path has one, the names are right, but these CSV files are
      missing too.
    - EnergyPlus 9.4 and 9.6 write the names with the characters of the code page of Windows as they are, and the CSV
      files too, but they stop if the model has an Output:SQLite object; with others, they change the names ('Łódź'
      becomes 'Lódz') or stop. They also stop if the path of the folder has a character that is not ASCII.
    - EnergyPlus 9.4 and 25.1 stop if the path of one of the files has 260 characters or more, also if Windows has its
      long paths enabled.
    - With a '!' in a name or in the path of the folder, the CSV files are missing (EnergyPlus 25.1).

    :param output: The absolute path of the output files without their endings: the folder and the prefix.
    """
    return not opens(output + _LONGEST_ENDING)


def path_from(path: Union[str, os.PathLike], folder: Union[str, os.PathLike, None], field: bool = False) -> str:
    """The path of a file, or of a folder, for EnergyPlus when it runs in a folder: the absolute one or, if EnergyPlus
    does not open it (:func:`opens`), the one from that folder, without the names of the folders above both.

    With paths from the folder where they run, all of them in ASCII, EnergyPlus and ReadVarsESO open and write all the
    files whatever the path of that folder is: 9.4, 9.6, 25.1, 25.2, 26.1 and 26.2 wrote the same files in 'José García'
    and in 'Łódź 北京' as in a folder in ASCII."""
    path = os.path.abspath(path)
    return path if opens(path, field) else os.path.relpath(path, folder)


def folder_of_runs(folders: Iterable[Union[str, os.PathLike]]) -> str:
    """The first of some folders where a simulation can run in a folder of its own, or the first one if none can. On
    Windows, its path has to leave room for those of the files of the simulation, and it cannot be that of a network
    folder ('\\\\server\\...'): EnergyPlus launches ReadVarsESO and ExpandObjects with the command prompt, which cannot
    have it as its current folder."""
    folders = [os.path.abspath(folder) for folder in folders]
    if platform.system() != 'Windows':
        return folders[0]
    return next((folder for folder in folders
                 if len(folder) + _LONGEST_RUN <= _LONGEST_PATH and not folder.startswith('\\\\')), folders[0])


def file_to_open(path: Union[str, os.PathLike], copy: Union[str, os.PathLike], field: bool = False) -> str:
    """The absolute path of a file that EnergyPlus reads (a weather file, for instance), or that of a copy of it if
    EnergyPlus does not open the file (:func:`opens`). The .stat file that is beside a weather file, which EnergyPlus
    also reads (the climate of some tables), is copied with it.

    :param path: The file.
    :param copy: The path of the copy, in the folder of the simulation (:func:`path_from`).
    :param field: True for a path that is in a field of an IDF file (:func:`opens`).
    """
    path = os.path.abspath(path)
    if opens(path, field):
        return path
    copy = os.path.abspath(copy)
    shutil.copyfile(_extended(path), copy)
    statistics = os.path.splitext(path)[0] + '.stat'
    if os.path.isfile(_extended(statistics)):
        shutil.copyfile(_extended(statistics), os.path.splitext(copy)[0] + '.stat')
    return copy


def _extended(path: str) -> str:
    """An absolute path as Windows opens it if it has 260 characters or more, also if it has not its long paths
    enabled, which is the default."""
    if sys.platform != 'win32' or len(path) < 240 or path.startswith('\\\\?\\'):
        return path
    return f'\\\\?\\UNC{path[1:]}' if path.startswith('\\\\') else f'\\\\?\\{path}'


def put_output_files(run_folder: Union[str, os.PathLike], run_prefix: str, folder: Union[str, os.PathLike],
                     prefix: str, failed: bool, seconds: float = 3.0, suffix: str = 'C') -> str:
    """Put the output files of a simulation that has ended, which EnergyPlus wrote in a folder of its own, in the folder
    of its results, with their names; also those in the folders that EnergyPlus makes there ('eplus_ghedesigner_outputs'
    of 26.2, with the design of a borefield).

    Each file is copied there with a name of its own, and then it takes the place of the one of a simulation of before,
    if there is one: the files of the folder are always complete. No other file changes, but those of a simulation of
    before that EnergyPlus deletes itself when it writes in their folder (:data:`_WITHOUT_VALUES`). The copies have the
    permissions of the folder, as the files that EnergyPlus writes in it.

    :param run_folder: The folder where EnergyPlus wrote them.
    :param run_prefix: The prefix with which it wrote them.
    :param folder: The folder of the results.
    :param prefix: The prefix of their names there.
    :param failed: True for a simulation that failed: its CSV files, which can be incomplete, are removed.
    :param seconds: The time to wait for each file of before that is open in another program. After the first one that
        is still open then, the others are only tried once.
    :param suffix: The style of their names (:func:`csv_output_names`).
    :return: The files that could not be put there, with the reason and the folder where they are, with their names; ''
        if there are none.
    """
    run_folder, folder = os.path.abspath(run_folder), os.path.abspath(folder)
    left, new = [], set()
    for parent, _, names in os.walk(run_folder):
        for name in sorted(names):
            path = os.path.join(parent, name)
            final = os.path.relpath(path, run_folder)
            if parent == run_folder:
                if name in _OF_EXPANDOBJECTS:
                    continue
                if failed and name.lower().endswith('.csv'):
                    remove_files_in_use([path])
                    continue
                if name.startswith(run_prefix):
                    final = prefix + name[len(run_prefix):]
            new.add(final)
            try:
                os.makedirs(_extended(os.path.dirname(os.path.join(folder, final))), exist_ok=True)
                _replace_file(path, os.path.join(folder, final), seconds)
            except OSError as error:
                seconds = 0
                left.append(f'{final} ({error.strerror or error})')
                try:
                    os.replace(path, _extended(os.path.join(run_folder, final)))
                except OSError:
                    pass
    if not failed:
        out = {'L': 'out', 'D': '-out'}.get(suffix.upper(), '')
        without_values = [f'{prefix}{out}{ending}' for ending in _WITHOUT_VALUES]
        of_before = remove_results(os.path.join(folder, name) for name in without_values if name not in new)
        if of_before:
            warnings.warn(f'These files are of a simulation of before, and could not be deleted: '
                          f'{", ".join(of_before)}. The new simulation, which has no values for them, writes none.',
                          RuntimeWarning, stacklevel=find_stack_level())
    if not left:
        return ''
    return (f'These output files could not be put in {folder} (a file of before may be open in another program): '
            f'{", ".join(left)}. They are in {os.path.realpath(run_folder)}.')


def _replace_file(path: str, final: str, seconds: float) -> None:
    """Move a file to another folder, which can be on another drive, in place of the one that may be there.

    :param path: The file.
    :param final: Its new path.
    :param seconds: The time to try it if one of them is in use, without that of the copy, which can take longer.
    :raises OSError: If it cannot be done. The file is where it was then, and so is the one that was there.
    """
    part = _extended(os.path.join(os.path.dirname(final), f'accim_{os.urandom(4).hex()}.part'))
    copied, limit = False, None
    try:
        while True:
            try:
                if not copied:
                    # With the time of the file, and the permissions of the folder
                    shutil.copy2(path, part)
                    copied, limit = True, None
                os.replace(part, _extended(final))
                break
            except PermissionError:
                if limit is None:
                    limit = time.monotonic() + seconds
                if time.monotonic() >= limit:
                    raise
                time.sleep(0.1)
    except BaseException:
        remove_files_in_use([part])
        raise
    remove_files_in_use([path])


def remove_files_in_use(paths: Iterable[Union[str, os.PathLike]], seconds: float = 3.0) -> List[str]:
    """Remove files and folders, trying for some seconds if a process that is ending still has them open.

    :return: Those that could not be removed.
    """
    left = {os.fspath(path): _extended(os.path.abspath(path)) for path in paths}
    limit = time.monotonic() + seconds
    while True:
        for path in left.values():
            try:
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            except OSError:
                pass
        left = {name: path for name, path in left.items() if os.path.lexists(path)}
        if not left or time.monotonic() > limit:
            return list(left)
        time.sleep(0.1)


def remove_results(paths: Iterable[Union[str, os.PathLike]]) -> List[str]:
    """Remove files that would be read as the results of a simulation (:func:`remove_files_in_use`): those of a
    simulation of before, for instance. A folder with the name of one of them is of the user, and stays."""
    return remove_files_in_use(path for path in paths if not os.path.isdir(_extended(os.path.abspath(path))))


def _folder_version(folder: Path) -> Optional[str]:
    idd = folder / 'Energy+.idd'
    if not idd.is_file():
        return None
    with open(idd, encoding='latin-1') as file:
        first_line = file.readline()
    match = re.search(r'IDD_Version\s+(\d+)\.(\d+)', first_line)
    return f'{match.group(1)}.{match.group(2)}' if match else None


def find_energyplus(version: str, required: bool = True) -> Optional[Path]:
    """The folder of the installation of an EnergyPlus version.

    The folder in the environment variable ``ACCIM_ENERGYPLUS_DIR`` is used if it has that version;
    otherwise, the default folder of the installer.

    :param version: The EnergyPlus version, such as '25.1' (later numbers, such as '25.1.0', are ignored).
    :param required: If True, raise an error when the version is not installed; otherwise, return None.
    :raises FileNotFoundError: If the version is not installed and ``required`` is True.
    """
    major, minor = _major_minor(version)
    wanted = f'{major}.{minor}'
    candidates: List[Path] = []
    if os.environ.get(ENERGYPLUS_DIR_VARIABLE):
        candidates.append(Path(os.environ[ENERGYPLUS_DIR_VARIABLE]))
    candidates.append(default_energyplus_folder(wanted))
    for folder in candidates:
        if _folder_version(folder) == wanted:
            return folder
    if required:
        raise FileNotFoundError(
            f'EnergyPlus {wanted} was not found in {default_energyplus_folder(wanted)}. Install it there, or set the '
            f'environment variable {ENERGYPLUS_DIR_VARIABLE} to the folder where it is installed.'
        )
    return None


def idd_path(version: str) -> str:
    """The path of the IDD file of an EnergyPlus version (that of the default folder if it is not installed).

    :raises ValueError: If accim does not support the version.
    """
    major, minor = _major_minor(version)
    if f'{major}.{minor}' not in SUPPORTED_ENERGYPLUS_VERSIONS:
        raise ValueError(unsupported_version_message(f'{major}.{minor}'))
    folder = find_energyplus(f'{major}.{minor}', required=False) or default_energyplus_folder(f'{major}.{minor}')
    return (folder / 'Energy+.idd').as_posix()


def read_idf_version(path: Union[str, os.PathLike]) -> str:
    """The EnergyPlus version of an IDF file, as 'major.minor' (for instance '25.1').

    :raises ValueError: If the file has no Version object.
    """
    with open(path, 'rb') as file:
        text = file.read().decode('latin-1')
    text = re.sub(r'!.*', '', text)
    match = _VERSION_OBJECT.search(text)
    if match is None:
        raise ValueError(f'The EnergyPlus version of {path} could not be read (the file has no Version object).')
    major, minor = _major_minor(match.group(1))
    return f'{major}.{minor}'


def expand_objects(
    path: Union[str, os.PathLike],
    output: Optional[Union[str, os.PathLike]] = None,
    version: Optional[str] = None,
    energyplus_dir: Optional[Union[str, os.PathLike]] = None,
) -> Path:
    """Expand the HVACTemplate objects of an IDF file into the HVAC objects they stand for (thermostats, zone
    equipment, air and plant loops...), with the program ExpandObjects of EnergyPlus, as EnergyPlus does when it runs
    with ``--expandobjects`` (and :func:`accim.run.run_ep`).

    accim needs the expanded models to change the thermostats and the HVAC objects of the existing HVAC systems:
    :class:`accim.sim.accis.AddAccis` expands its input IDFs if they have HVACTemplate objects.

    :param path: The IDF file.
    :param output: The expanded IDF file; by default, '<name>_expanded.idf' in the folder of the IDF file.
    :param version: The EnergyPlus version whose ExpandObjects expands the file; by default, that of the file.
    :param energyplus_dir: The folder of the installation of EnergyPlus, if it is not where accim looks for that version
        (:func:`find_energyplus`; since 2026-12-31).
    :return: The path of the expanded IDF file.
    :raises FileNotFoundError: If that EnergyPlus version is not installed.
    :raises RuntimeError: If ExpandObjects writes no expanded file.
    """
    path = Path(path)
    version = version or read_idf_version(path)
    folder = Path(energyplus_dir) if energyplus_dir is not None else find_energyplus(version)
    program = folder / ('ExpandObjects.exe' if platform.system() == 'Windows' else 'ExpandObjects')
    output = Path(output) if output is not None else path.with_name(f'{path.stem}_expanded.idf')
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        shutil.copyfile(path, work / 'in.idf')
        # ExpandObjects checks the fields with the IDD of its working folder
        shutil.copyfile(folder / 'Energy+.idd', work / 'Energy+.idd')
        result = subprocess.run([str(program)], cwd=work, capture_output=True, text=True, errors='replace')
        errors_file = work / 'expandedidf.err'
        errors = errors_file.read_text(errors='replace').strip() if errors_file.is_file() else ''
        expanded = work / 'expanded.idf'
        if not expanded.is_file():
            raise RuntimeError(f'ExpandObjects of EnergyPlus {version} could not expand {path}: '
                               f'{errors or result.stdout.strip()}')
        if errors:
            warnings.warn(f'ExpandObjects of EnergyPlus {version} reported these errors when it expanded {path}:\n'
                          f'{errors}', stacklevel=find_stack_level())
        shutil.copyfile(expanded, output)
    return output
