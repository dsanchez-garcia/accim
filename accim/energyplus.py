# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The EnergyPlus installations: their folders, IDD files, versions of IDF files and names of output files."""

import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
import warnings
from pathlib import Path
from typing import Iterable, List, Optional, Union

from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS

__all__ = [
    'ENERGYPLUS_DIR_VARIABLE',
    'FileNamesWarning',
    'default_energyplus_folder',
    'expand_objects',
    'file_names_message',
    'find_energyplus',
    'idd_path',
    'read_idf_version',
    'unsupported_version_message',
]

#: Environment variable with the folder of an EnergyPlus installation, which takes precedence over the
#: default folders when its version is the one needed.
ENERGYPLUS_DIR_VARIABLE = 'ACCIM_ENERGYPLUS_DIR'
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


class FileNamesWarning(UserWarning):
    """Simulations whose output files EnergyPlus does not write as it should, for the characters that are not ASCII in
    the names of their files or in the path of their folder (:func:`file_names_message`)."""


def _changes(name: str, old: bool) -> bool:
    """Whether the name with which EnergyPlus writes a file on Windows is not the one asked for. EnergyPlus gives it in
    UTF-8 (in the code page of Windows if ``old``), and Windows reads it in its code page."""
    try:
        return name.encode('mbcs') != name.encode('mbcs' if old else 'utf-8')
    except UnicodeEncodeError:
        return True


def file_names_message(names: Iterable[str], folder: Union[str, os.PathLike] = '', version: str = '25.1',
                       prefixes: bool = False) -> str:
    """The warning for the characters that are not ASCII (an accent, for instance) in the names of the files of some
    simulations and in the path of the folder where EnergyPlus runs, with which it does not write their output files as
    it should and says nothing; '' if there are none (since accim 1.2.0).

    What happens was measured on Windows, and the text is always '' on other systems, where it was not:

    - EnergyPlus 25.1, 25.2, 26.1 and 26.2 change the names of all the output files of a simulation if their prefix has
      such a character ('Cádiz' becomes 'CÃ¡diz'), and there are no CSV files of the outputs and of the meters, which
      ReadVarsESO makes. In a folder whose path has one, the names are right, but these CSV files are missing too. The
      versions from 22.1 to 24.2, which were not measured, are taken as these.
    - EnergyPlus 9.4 and 9.6 write the names with the characters of the code page of Windows as they are, and the CSV
      files too; with others, they change the names ('Łódź' becomes 'Lódz') or stop. They also stop if the path of
      the folder of the IDF has a character that is not ASCII.

    :param names: The names of the IDF and EPW files, which make those of the output files of
        :func:`accim.run.run_ep`.
    :param folder: The folder where EnergyPlus runs.
    :param version: The EnergyPlus version of the IDFs.
    :param prefixes: True if ``names`` are the prefixes of the output files, and not files.
    """
    if platform.system() != 'Windows':
        return ''
    old = int(_major_minor(version)[0]) < 22
    changed = [name for name in dict.fromkeys(names) if _changes(name, old)]
    parts = []
    if changed:
        shown = ', '.join(changed[:5]) + (f' and {len(changed) - 5} more' if len(changed) > 5 else '')
        which = 'the code page of Windows does not have' if old else 'are not ASCII (an accent, for instance)'
        parts.append(f'The {"prefixes of these output files" if prefixes else "names of these files"} have characters '
                     f'that {which}: {shown}. EnergyPlus gives other names to the output files of their simulations'
                     f'{", or stops" if old else " and writes no CSV file of their outputs"}: '
                     f'{"use others" if prefixes else "rename them"} before running the simulations.')
    if _changes(str(folder), old=False):
        parts.append(f'The path of the folder where EnergyPlus runs, {folder}, has characters that are not ASCII (an '
                     f'accent, for instance): EnergyPlus {"stops" if old else "writes no CSV file of the outputs"} '
                     f'there. Run the simulations in another folder.')
    return ' '.join(parts)


def folder_of_runs(output_directory: Union[str, os.PathLike]) -> str:
    """The folder where accim makes those of the simulations that do not run in that of their results: the one of the
    temporary files, or, if its path has characters that are not ASCII (the name of the user, for instance), with which
    ReadVarsESO opens no file, the one of the results."""
    temporary = tempfile.gettempdir()
    return temporary if temporary.isascii() else os.path.abspath(output_directory)


def remove_files_in_use(paths: Iterable[Union[str, os.PathLike]], seconds: float = 3.0) -> List[str]:
    """Remove files and folders, trying for some seconds if a process that is ending still has them open.

    :return: Those that could not be removed.
    """
    left = [os.fspath(path) for path in paths]
    limit = time.monotonic() + seconds
    while True:
        for path in left:
            try:
                shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
            except OSError:
                pass
        left = [path for path in left if os.path.lexists(path)]
        if not left or time.monotonic() > limit:
            return left
        time.sleep(0.1)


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
) -> Path:
    """Expand the HVACTemplate objects of an IDF file into the HVAC objects they stand for (thermostats, zone
    equipment, air and plant loops...), with the program ExpandObjects of EnergyPlus, as EnergyPlus does when it runs
    with ``--expandobjects`` (and :func:`accim.run.run_ep`).

    accim needs the expanded models to change the thermostats and the HVAC objects of the existing HVAC systems:
    :class:`accim.sim.accis.AddAccis` expands its input IDFs if they have HVACTemplate objects.

    :param path: The IDF file.
    :param output: The expanded IDF file; by default, '<name>_expanded.idf' in the folder of the IDF file.
    :param version: The EnergyPlus version whose ExpandObjects expands the file; by default, that of the file.
    :return: The path of the expanded IDF file.
    :raises FileNotFoundError: If that EnergyPlus version is not installed.
    :raises RuntimeError: If ExpandObjects writes no expanded file.
    """
    path = Path(path)
    version = version or read_idf_version(path)
    folder = find_energyplus(version)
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
                          f'{errors}', stacklevel=2)
        shutil.copyfile(expanded, output)
    return output
