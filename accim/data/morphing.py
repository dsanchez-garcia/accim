# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2025 Daniel Sánchez-García

# accim is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# any later version.

# accim is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Future weather files: the EPW files of the climate change scenarios of the global Future Weather Generator
(https://future-weather-generator.adai.pt/, Rodrigues et al.), a Java tool, from present EPW files (:func:`morph_epws`).

:func:`morph_epws` runs the tool for each EPW file and keeps an EPW file for each scenario and timeframe
(:data:`SCENARIOS`), named after the original one: ``<EPW>_<scenario>.epw`` (``Granada_ssp126_2050.epw``...). It runs
the tool with Java from the command line (``engine='java'``, the default, as before accim 1.2.0), or through pyfwg
(``engine='pyfwg'``, since accim 1.2.0, proposal E4), the Python package that runs the tool and checks its parameters
(``pyfwg.morph_epw_global``, which supports the versions 3, 4 and 5 of the global tool). pyfwg is optional: install
it with ``pip install accim[weather]``, which also installs pyweatherfiles, a package that generates typical
meteorological years (``pyweatherfiles.TMYGenerator``) and writes EPW files from hourly weather data
(``pyweatherfiles.hourly_epw_converter.HourlyEPWConverter``); with ``engine='pyfwg'``, ``epw_filepaths`` takes the paths
of EPW files of any folder, such as those, as with ``engine='java'``.

The tool works on copies of the EPW files in a temporary folder, which is always removed: the original EPW files and the
other files and folders next to them are neither moved nor deleted.

The command line of the tool has changed with its versions, and ``engine='java'`` has two of them (checked with the
jar of the version 5.3.0 on 2026-11-17, the only one at hand): that of the FWG Engine, the global tool since its
version 5 (``java -jar <jar> -g -epw=... -models=...``, as pyfwg builds it: the reference, decided by the author on
2026-11-10), for the jars whose manifest has the version of the engine (:func:`fwg_jar_info`); and, for the other jars,
the 8 positional arguments of the versions that accim used before (``java -cp <jar> futureweathergenerator.Morph``),
which the version 5.3.0 does not take. The versions 3 and 4 have other command lines (12 positional arguments, and
keys and values, in pyfwg), which ``engine='java'`` does not build and could not be checked: use ``engine='pyfwg'``
for them. The classes of the version 5.3.0 need Java 17 or later: :func:`morph_epws` checks the Java of the PATH
against the jar before it runs the tool.
"""
import os
import re
import shutil
import struct
import subprocess
import tempfile
import warnings
import zipfile
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

from accim._stack_level import find_stack_level
from accim.data.epw_names import _path_key, _without_repetitions

__all__ = ['DEFAULT_GCMS', 'ENGINES', 'ENGINE_INTERPOLATION_METHODS', 'SCENARIOS', 'fwg_jar_info', 'morph_epws']

#: The scenarios and timeframes of the future EPW files that :func:`morph_epws` keeps (those of the global Future
#: Weather Generator, also ``pyfwg.GLOBAL_SCENARIOS`` and ``pyfwg.ALL_POSSIBLE_YEARS``), named
#: ``<EPW>_<scenario>.epw``
SCENARIOS = ('ssp126_2050', 'ssp126_2080', 'ssp245_2050', 'ssp245_2080', 'ssp370_2050', 'ssp370_2080',
             'ssp585_2050', 'ssp585_2080')
#: The global climate models of :func:`morph_epws` by default (``fwg_options_gcms=None``)
DEFAULT_GCMS = ('BCC_CSM2_MR', 'CanESM5', 'CanESM5_1', 'CanESM5_CanOE', 'CAS_ESM2_0', 'CMCC_ESM2', 'CNRM_CM6_1_HR',
                'CNRM_ESM2_1', 'EC_Earth3', 'EC_Earth3_Veg', 'FGOALS_g3', 'GISS_E2_1_G', 'GISS_E2_1_H', 'GISS_E2_2_G',
                'IPSL_CM6A_LR', 'MIROC_ES2H', 'MIROC_ES2L', 'MIROC6', 'MRI_ESM2_0', 'UKESM1_0_LL')
#: The ways of :func:`morph_epws` to run the Future Weather Generator: 'java', the command line of Java; 'pyfwg', the
#: Python package pyfwg
ENGINES = ('java', 'pyfwg')
#: The arguments of ``pyfwg.morph_epw_global`` that :func:`morph_epws` sets itself, which ``pyfwg_arguments`` cannot
#: give
_PYFWG_MANAGED = ('epw_paths', 'fwg_jar_path', 'output_dir', 'temp_base_dir', 'delete_temp_files')
#: The interpolation methods of the FWG Engine (the global tool since its version 5) by the identifiers of
#: ``fwg_options_interpolation_method_id``, those of pyfwg (``pyfwg.constants.ENGINE_INTERPOLATION_METHODS``): the
#: geodesic inverse distance weighting of the four nearest points, the rectilinear bilinear interpolation, the mean of
#: the four nearest points, the nearest point, and three interpolations of structured grids
ENGINE_INTERPOLATION_METHODS = {0: 'IDW', 1: 'BI', 2: 'AVG4P', 3: 'NP', 4: 'SCI', 5: 'SGBI', 6: 'STBI'}
#: The key of the manifest of the jars of the FWG Engine with its version, and those of the version of the tool
_ENGINE_VERSION_KEY = 'FWG-Engine-Version'
_TOOL_VERSION_KEYS = ('FWG-Distribution-Version', 'Specification-Version')
#: The Java of a class file is its major version minus 44 (52, Java 8; 61, Java 17)
_CLASS_FILE_JAVA = 44
#: The class that the command line of the versions before the FWG Engine runs
_MORPH_CLASS = 'futureweathergenerator.Morph'
#: The folder of the output folder where the FWG Engine writes the weather files (its output layout ORGANIZED)
_ENGINE_WEATHER_FOLDER = 'weather'


def fwg_jar_info(fwg_path: Any) -> Dict[str, Any]:
    """What the jar file of the Future Weather Generator says about the tool, without running it (no Java needed).

    :param fwg_path: The path of the jar file.
    :return: ``{'version': ..., 'engine': ..., 'java': ...}``: the version of the tool (``'5.3.0'``) and that of its
        FWG Engine (``'1.2.0'``), from the manifest of the jar (None in the jars before the FWG Engine, those of
        the global tool before its version 5, which do not say them), and the Java that its classes need (17 for
        the version 5.3.0: the class file version of its main class, 61, minus 44). All None if the file is not a
        jar that can be read.
    """
    info: Dict[str, Any] = {'version': None, 'engine': None, 'java': None}
    try:
        with zipfile.ZipFile(str(fwg_path)) as jar:
            manifest: Dict[str, str] = {}
            try:
                text = jar.read('META-INF/MANIFEST.MF').decode('utf-8', 'replace')
            except KeyError:
                text = ''
            for line in text.splitlines():
                key, separator, value = line.partition(':')
                if separator and key.strip() and not line.startswith(' '):
                    manifest[key.strip()] = value.strip()
            info['engine'] = manifest.get(_ENGINE_VERSION_KEY) or None
            if info['engine']:
                info['version'] = next((manifest[key] for key in _TOOL_VERSION_KEYS if manifest.get(key)), None)
            names = set(jar.namelist())
            for main_class in (manifest.get('Main-Class'), _MORPH_CLASS):
                name = f"{main_class.replace('.', '/')}.class" if main_class else ''
                if name in names:
                    with jar.open(name) as class_file:
                        header = class_file.read(8)
                    if len(header) == 8 and header[:4] == b'\xca\xfe\xba\xbe':
                        info['java'] = struct.unpack('>H', header[6:8])[0] - _CLASS_FILE_JAVA
                    break
    except (OSError, zipfile.BadZipFile, ValueError):
        pass
    return info


def _java_version() -> Optional[Tuple[int, str]]:
    """The version of the Java of the PATH: its number (8 for 1.8.0_481, 17 for 17.0.4) and its text, or None if Java
    cannot be run or does not say it."""
    try:
        result = subprocess.run(['java', '-version'], capture_output=True, text=True)
    except OSError:
        return None
    output = f"{getattr(result, 'stderr', '') or ''}\n{getattr(result, 'stdout', '') or ''}"
    match = re.search(r'version "([^"]+)"', output)
    if not match:
        return None
    numbers = re.findall(r'\d+', match.group(1))
    if not numbers:
        return None
    # 1.8.0_481 is Java 8; since Java 9, the first number is the version
    number = int(numbers[1]) if numbers[0] == '1' and len(numbers) > 1 else int(numbers[0])
    return number, match.group(1)


def _check_java(info: Dict[str, Any]) -> None:
    """Stop if the Java of the PATH is older than the one that the classes of the jar need: the tool would fail
    with an UnsupportedClassVersionError for each EPW file.

    :raises RuntimeError: If it is older.
    """
    needed = info.get('java')
    if needed is None:
        return
    installed = _java_version()
    if installed is None or installed[0] >= needed:
        return
    tool = f" {info['version']}" if info.get('version') else ''
    raise RuntimeError(f'The Future Weather Generator{tool} of fwg_path needs Java {needed} or later (the class file '
                       f'version of its classes is {needed + _CLASS_FILE_JAVA}), and the Java of the PATH is '
                       f'{installed[1]}. Install it, or put the folder of its java first in the PATH (in Python, '
                       f"os.environ['PATH'] = folder + os.pathsep + os.environ['PATH']). No EPW file was moved.")


def _engine_interpolation(method: Any) -> str:
    """The interpolation method of the FWG Engine of an identifier (0, '0') or of its name ('IDW').

    :raises ValueError: If it is neither.
    """
    name = str(method).strip().upper()
    if name in ENGINE_INTERPOLATION_METHODS.values():
        return name
    try:
        return ENGINE_INTERPOLATION_METHODS[int(name)]
    except (KeyError, ValueError):
        raise ValueError(f'fwg_options_interpolation_method_id must be one of {ENGINE_INTERPOLATION_METHODS} with '
                         f'the FWG Engine (the Future Weather Generator since its version 5), not '
                         f'{method!r}.') from None


def _engine_command(fwg_path: Any, epw_path: str, folder_path: str, gcms: str, ensemble: Any,
                    month_transition_hours: Any, multithread: Any, interpolation: str,
                    limit_variables: Any) -> List[str]:
    """The command line of the FWG Engine (the global Future Weather Generator since its version 5) with the options
    of :func:`morph_epws`: that which pyfwg 0.4.0 builds with them (``_build_command_engine`` of
    ``pyfwg/workflow.py``, the reference), with the weather files in the folder ``weather`` of the output folder
    and the shifts of the temperature of the tool at their defaults."""
    def flag(value: Any) -> str:
        return 'true' if value else 'false'

    return ['java', '-jar', str(fwg_path), '-g', f'-epw={epw_path}', f'-output_folder={folder_path}{os.sep}',
            '-output_layout=ORGANIZED', f'-models={gcms}', f'-ensemble={flag(int(ensemble))}',
            '-temp_shift_winter=0.0', '-temp_shift_summer=0.0',
            f'-smooth_hours={int(float(month_transition_hours))}', f'-multithread={flag(multithread)}',
            f'-grid_interpolation_method={interpolation}', f'-epw_dictionary_limits={flag(limit_variables)}',
            '-output_type=EPW']


@dataclass(frozen=True)
class _Job:
    """An EPW file to morph, with its folders.

    :ivar epw_path: The original EPW file.
    :ivar name: Its name without the extension, that of the future EPW files.
    :ivar copy_path: Its copy, in the temporary folder.
    :ivar work_folder: The folder of the temporary folder where the tool writes.
    :ivar output_folder: The folder of the future EPW files.
    """
    epw_path: str
    name: str
    copy_path: str
    work_folder: str
    output_folder: str

    @property
    def file_name(self) -> str:
        """The name of the EPW file."""
        return os.path.basename(self.epw_path)

    @property
    def kept_folder(self) -> str:
        """The folder with the other files of the tool, if they are kept."""
        return os.path.join(self.output_folder, self.name)

    @property
    def future_paths(self) -> List[str]:
        """The paths of its future EPW files."""
        return [os.path.join(self.output_folder, f'{self.name}_{scenario}.epw') for scenario in SCENARIOS]


def morph_epws(
        fwg_path: str,
        epw_filepaths: Union[str, os.PathLike, Iterable[Union[str, os.PathLike]]] = 'all',
        delete_morphing_files: bool = True,
        verbose: bool = False,
        fwg_options_gcms: str = None,
        fwg_options_ensemble: int = 1,
        fwg_options_month_transition_hours: int = 72,
        fwg_options_do_multithread_computation: bool = True,
        fwg_options_interpolation_method_id: int = 0,
        fwg_options_do_limit_variables: bool = True,
        engine: str = 'java',
        pyfwg_arguments: Optional[Dict[str, Any]] = None,
        output_dir: Optional[Union[str, os.PathLike]] = None,
) -> List[str]:
    """
    Make the future EPW files of some present ones with the Future Weather Generator
    (https://future-weather-generator.adai.pt/), developed by Eugénio Rodrigues et al.

    The future EPW files get the name of the original one with the scenario and the timeframe: those of Granada.epw
    are Granada_ssp126_2050.epw, Granada_ssp126_2080.epw, etc. (:data:`SCENARIOS`). They replace the files with these
    names, those of an earlier morphing. The tool works on a copy of each EPW file in a temporary folder, which is
    removed at the end, also after an error; the original EPW files are not moved.

    With ``engine='java'`` (the default), the command line is that of the tool of the jar (see the module): that of
    the FWG Engine for the jars of the global tool since its version 5 (checked with the version 5.3.0), and the 8
    positional arguments of the versions that accim used before for the other jars (not those of the versions 3 and 4:
    use ``engine='pyfwg'`` for them). Before running it, the Java of the PATH is checked against the one that the
    classes of the jar need (17 or later for the version 5.3.0; :func:`fwg_jar_info`).

    With ``engine='pyfwg'``, the tool is run through pyfwg (``pyfwg.morph_epw_global``, installed with
    ``pip install accim[weather]``), which checks the parameters and supports the versions 3, 4 and 5 of the global
    tool. The arguments ``fwg_options_*`` are given to pyfwg as ``fwg_gcms`` (a list), ``fwg_create_ensemble``,
    ``fwg_month_transition_hours``, ``fwg_use_multithreading``, ``fwg_interpolation_method_id`` and
    ``fwg_limit_variables``, and the output of the tool is shown, as with Java; the urban heat island is not added
    (``fwg_add_uhi=False``: pyfwg adds it by default with the versions 3 and 4 of the tool, from the local climate zone
    14 to 1, and the command line of Java of accim does not, so both engines give the same future EPWs); the other
    parameters of the tool take the defaults of pyfwg, unless ``pyfwg_arguments`` gives them (also ``fwg_add_uhi``).

    With ``fwg_options_ensemble=0``, the tool writes an EPW for each climate model and scenario, which morph_epws
    renames to the same name, ``<EPW>_<scenario>.epw``, so only the last one is kept: a warning tells so.

    :param fwg_path: The path to the FutureWeatherGenerator tool.
    :param epw_filepaths: The EPW files to morph (names in the working folder, or paths), or 'all' for all those of the
        working folder.
    :param delete_morphing_files: False to keep the other files that the tool writes, in a folder with the name of
        each EPW file (without its extension) in the folder of its future EPW files. That folder cannot exist before.
    :param verbose: True to print on screen the performed actions.
    :param fwg_options_gcms: The GCMs separated by a comma (without white space); None for those of
        :data:`DEFAULT_GCMS`, the 20 models of the versions of the tool that accim used before (the version 5.3.0
        has 23: also ``CNRM_CM6_1``, ``EC_Earth3_Veg_LR`` and ``GFDL_ESM4``, which are not in the ensemble unless
        they are given here).
    :param fwg_options_ensemble: Option to create an ensemble from the selected models: 0 is no, 1 is yes. With 0,
        the EPW of each scenario that is kept is that of one of the models (a warning).
    :param fwg_options_month_transition_hours: the number of hours to smooth the transition between months: 0 to
        336 hours.
    :param fwg_options_do_multithread_computation: True to do the computations in multithread.
    :param fwg_options_interpolation_method_id: Selects the grid method, by the identifier of the version of the
        tool. With the FWG Engine (the version 5 and later; :data:`ENGINE_INTERPOLATION_METHODS`, also by name) and,
        in pyfwg, with the versions 3 and 4: 0 – inverse distance weighting of the four nearest points (the default
        of the tool), 1 – bilinear interpolation, 2 – an average of the four nearest points, 3 – nearest point (and,
        with the FWG Engine, 4 to 6, interpolations of structured grids). With the versions that accim used
        before: 0 – bilinear interpolation, 1 – an average of the four nearest points; 2 – nearest point.
    :param fwg_options_do_limit_variables: True to bound each generated variable to its physical limits
    :param engine: 'java' (the default) to run the tool with Java from the command line, or 'pyfwg' to run it through
        pyfwg (:data:`ENGINES`).
    :param pyfwg_arguments: With ``engine='pyfwg'``, other keyword arguments of ``pyfwg.morph_epw_global`` (such as
        ``fwg_version`` or ``fwg_add_uhi``, False unless given here), which replace those that this function gives;
        not those of the files (``epw_paths``, ``fwg_jar_path``, ``output_dir``, ``temp_base_dir`` and
        ``delete_temp_files``), which it sets.
    :param output_dir: The folder of the future EPW files, which is made if it does not exist; None (the default) to
        write them next to each original EPW file.
    :return: The paths of the future EPW files written.
    :raises RuntimeError: If the Java of the PATH is older than the one that the jar needs; if Java cannot be run or
        the tool fails with an EPW file (after morphing the others, whose future EPW files are kept); with
        ``engine='pyfwg'``, if the tool writes no future EPW for an EPW (pyfwg reports the errors of the tool in its
        log: ``pyfwg.enable_console_logging()`` shows it).
    :raises ValueError: If ``engine`` is not one of :data:`ENGINES`; if the future files of two EPW files would have
        the same names, or replace one of the EPW files to morph; with ``engine='java'`` and the FWG Engine, if
        ``fwg_options_interpolation_method_id`` is not one of its methods; with ``engine='pyfwg'``, if the tool is not the global
        Future Weather Generator, ``pyfwg_arguments`` has arguments that ``pyfwg.morph_epw_global`` does not take or
        that this function sets, or pyfwg finds the parameters not valid.
    :raises FileNotFoundError: If an EPW file does not exist.
    :raises FileExistsError: With ``delete_morphing_files=False``, if the folder of the other files of the tool exists.
    :raises ImportError: With ``engine='pyfwg'``, if pyfwg is not installed.
    """
    if engine not in ENGINES:
        raise ValueError(f'engine must be one of {list(ENGINES)}, not {engine!r}.')
    if pyfwg_arguments and engine != 'pyfwg':
        raise ValueError("pyfwg_arguments needs engine='pyfwg'.")
    try:
        without_ensemble = int(fwg_options_ensemble) == 0
    except (TypeError, ValueError):
        without_ensemble = False
    if without_ensemble:
        warnings.warn('With fwg_options_ensemble=0, the Future Weather Generator writes an EPW for each climate model '
                      'and scenario, which morph_epws renames to the same <EPW>_<scenario>.epw, so only one of them '
                      'is kept for each scenario: use fwg_options_ensemble=1 (the ensemble of the models), or run '
                      'pyfwg directly to keep the EPW of each model.', stacklevel=find_stack_level())
    if fwg_options_gcms is None:
        fwg_options_gcms = ','.join(DEFAULT_GCMS)
    epw_paths = _epw_paths(epw_filepaths)

    # What the jar says: the Java that its classes need, and whether it is the FWG Engine, whose command line is
    # another one
    tool = fwg_jar_info(fwg_path)
    _check_java(tool)

    if engine == 'pyfwg':
        run = _pyfwg_runner(fwg_path, delete_morphing_files, pyfwg_arguments,
                            fwg_gcms=[gcm for gcm in fwg_options_gcms.split(',') if gcm],
                            fwg_create_ensemble=bool(int(fwg_options_ensemble)),
                            fwg_month_transition_hours=int(fwg_options_month_transition_hours),
                            fwg_use_multithreading=bool(fwg_options_do_multithread_computation),
                            fwg_interpolation_method_id=fwg_options_interpolation_method_id,
                            fwg_limit_variables=bool(fwg_options_do_limit_variables))
        # The files of the tool are in its output folder
        weather_folder = ''
        advice = (' with pyfwg. Check that Java is installed and that fwg_path is the path of the jar file of the '
                  'global FutureWeatherGenerator; pyfwg.enable_console_logging() shows the errors of the tool (with '
                  'delete_morphing_files=False, the files that the tool wrote are kept).')
    else:
        engine_tool = tool['engine'] is not None
        run = _java_runner(fwg_path, engine_tool, fwg_options_gcms, fwg_options_ensemble,
                           fwg_options_month_transition_hours, fwg_options_do_multithread_computation,
                           fwg_options_interpolation_method_id, fwg_options_do_limit_variables)
        # The FWG Engine writes the weather files in a folder of the output folder
        weather_folder = _ENGINE_WEATHER_FOLDER if engine_tool else ''
        advice = ('. The original EPW files have not been changed. Check that Java is installed and that fwg_path is '
                  'the path of the jar file of FutureWeatherGenerator (with delete_morphing_files=False, the files '
                  'that the tool wrote are kept).')
        if not engine_tool:
            # The command line of the jars before the FWG Engine is that of the versions that accim used before
            advice += " With the versions 3 and 4 of the tool, whose command lines are others, use engine='pyfwg'."

    written: List[str] = []
    # The EPWs whose morphing failed, with the reason, and those of which the tool said nothing and wrote nothing
    failed = []
    without_files = []
    workspace = os.path.realpath(tempfile.mkdtemp(prefix='accim_morph_epws_'))
    try:
        for job in _jobs(epw_paths, workspace, output_dir, delete_morphing_files):
            if verbose:
                print(f'Morphing {job.epw_path}')
            try:
                os.makedirs(os.path.dirname(job.copy_path))
                os.makedirs(job.work_folder)
                os.makedirs(job.output_folder, exist_ok=True)
                shutil.copy(job.epw_path, job.copy_path)
                error = run(job)
                future = _move_scenario_epws(job.name, os.path.join(job.work_folder, weather_folder),
                                             job.output_folder, verbose)
                if error:
                    failed.append(f'{job.file_name} ({error})')
                elif not future:
                    without_files.append(job.file_name)
                written += future
            finally:
                if not delete_morphing_files and os.path.isdir(job.work_folder):
                    shutil.move(job.work_folder, job.kept_folder)
                    if verbose:
                        print(f'The other files of the tool are in {job.kept_folder}')
    finally:
        shutil.rmtree(workspace, ignore_errors=True)

    if without_files:
        warnings.warn(f'FutureWeatherGenerator ended without an error, but it wrote no EPW file of a scenario for '
                      f'{", ".join(without_files)}: look at what it printed.', UserWarning,
                      stacklevel=find_stack_level())
    if failed:
        raise RuntimeError('FutureWeatherGenerator could not morph ' + '; '.join(failed) + advice)
    return written


def _epw_paths(epw_filepaths: Any) -> List[str]:
    """The absolute paths of the EPW files of ``epw_filepaths`` of :func:`morph_epws`, each one once.

    :raises FileNotFoundError: If one does not exist.
    """
    if isinstance(epw_filepaths, str) and epw_filepaths == 'all':
        epw_filepaths = [name for name in sorted(os.listdir()) if name.lower().endswith('.epw')]
    elif isinstance(epw_filepaths, (str, os.PathLike)):
        epw_filepaths = [epw_filepaths]
    paths = _without_repetitions(os.path.abspath(path) for path in epw_filepaths)
    missing = [path for path in paths if not os.path.isfile(path)]
    if missing:
        raise FileNotFoundError(f'These EPW files of epw_filepaths do not exist: {missing}.')
    return paths


def _jobs(epw_paths: List[str], workspace: str, output_dir: Any, delete_morphing_files: bool) -> List[_Job]:
    """The folders of each EPW file, checked before running the tool.

    :raises ValueError: If the future files of two EPW files would have the same names, or replace an EPW file to morph.
    :raises FileExistsError: If the files of the tool are kept, and the folder for them exists.
    """
    jobs: List[_Job] = []
    for number, epw_path in enumerate(epw_paths):
        name = os.path.splitext(os.path.basename(epw_path))[0]
        folder = os.path.join(workspace, str(number))
        # The copy is not in the folder where the tool writes, whose EPW files are those of the scenarios
        jobs.append(_Job(epw_path=epw_path, name=name,
                         copy_path=os.path.join(folder, 'input', os.path.basename(epw_path)),
                         work_folder=os.path.join(folder, 'output'),
                         output_folder=os.path.dirname(epw_path) if output_dir is None else os.path.abspath(output_dir)))
    by_output: Dict[Any, List[str]] = {}
    for job in jobs:
        by_output.setdefault(_path_key(job.kept_folder), []).append(job.epw_path)
    repeated = [paths for paths in by_output.values() if len(paths) > 1]
    if repeated:
        raise ValueError(f'The future EPW files of these EPW files would have the same names in the same folder: '
                         f'{repeated}. Morph them with different output_dir.')
    originals = {_path_key(path) for path in epw_paths}
    replaced = [path for job in jobs for path in job.future_paths if _path_key(path) in originals]
    if replaced:
        raise ValueError(f'These EPW files to morph would be replaced by the future EPW files of others: {replaced}. '
                         f'Leave them out of epw_filepaths, or use another output_dir.')
    existing = [job.kept_folder for job in jobs if os.path.exists(job.kept_folder)]
    if existing and not delete_morphing_files:
        raise FileExistsError(f'With delete_morphing_files=False, the files of the tool are kept in {existing}, which '
                              f'already exist: move or delete them, or use another output_dir.')
    return jobs


def _java_runner(fwg_path: Any, engine_tool: bool, gcms: str, ensemble: Any, month_transition_hours: Any,
                 multithread: Any, interpolation_method: Any, limit_variables: Any) -> Callable[[_Job], str]:
    """The function that morphs an EPW file with the command line of Java, and returns why it failed ('' if it did not).

    :param engine_tool: Whether the jar is of the FWG Engine.
    :raises ValueError: If the interpolation method is not one of those of the FWG Engine.
    """
    interpolation = _engine_interpolation(interpolation_method) if engine_tool else ''

    def run(job: _Job) -> str:
        # A list of arguments, so that the paths with blanks need no quotes, in any operating system
        if engine_tool:
            command = _engine_command(fwg_path, job.copy_path, job.work_folder, gcms, ensemble, month_transition_hours,
                                      multithread, interpolation, limit_variables)
        else:
            command = ['java', '-cp', str(fwg_path), _MORPH_CLASS, job.copy_path, gcms, str(ensemble),
                       str(month_transition_hours), job.work_folder + '/', str(multithread),
                       str(interpolation_method), str(limit_variables)]
        try:
            returncode = subprocess.run(command).returncode
        except OSError as error:
            # Java is not installed, or not in the PATH
            return f'Java could not be run: {error}'
        return f'exit code {returncode}' if returncode != 0 else ''

    return run


def _move_scenario_epws(name: str, folder: str, output_folder: str, verbose: bool) -> List[str]:
    """Move the EPW files of the scenarios (:data:`SCENARIOS`) that the tool wrote in a folder to another one, named
    after the original EPW file (``<name>_<scenario>.epw``).

    :return: Their paths, without repetitions.
    """
    written: List[str] = []
    if not os.path.isdir(folder):
        return written
    for file_name in sorted(os.listdir(folder)):
        # The name of the original EPW file, which can have a scenario, comes before that of the scenario
        scenario = max(SCENARIOS, key=file_name.rfind)
        if not file_name.endswith('.epw') or scenario not in file_name:
            continue
        path = os.path.join(output_folder, f'{name}_{scenario}.epw')
        shutil.move(os.path.join(folder, file_name), path)
        if path not in written:
            written.append(path)
        if verbose:
            print(f'Written {path}')
    return written


def _pyfwg_arguments(function, arguments: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Check ``pyfwg_arguments``: keyword arguments of ``pyfwg.morph_epw_global`` that morph_epws does not set.

    :raises ValueError: If they are not valid.
    """
    import inspect

    arguments = dict(arguments or {})
    accepted = [name for name, parameter in inspect.signature(function).parameters.items()
                if parameter.kind in (parameter.KEYWORD_ONLY, parameter.POSITIONAL_OR_KEYWORD)]
    managed = [name for name in arguments if name in _PYFWG_MANAGED]
    if managed:
        raise ValueError(f'pyfwg_arguments cannot give {managed}: morph_epws sets them (the EPW files, fwg_path, the '
                         f'folders and delete_morphing_files).')
    unknown = [name for name in arguments if name not in accepted]
    if unknown:
        raise ValueError(f'pyfwg_arguments has arguments that pyfwg.morph_epw_global does not take: {unknown}. It '
                         f'takes {[name for name in accepted if name not in _PYFWG_MANAGED]}.')
    return arguments


def _pyfwg_runner(fwg_path: Any, delete_morphing_files: bool, pyfwg_arguments: Optional[Dict[str, Any]],
                  **options: Any) -> Callable[[_Job], str]:
    """The function that morphs an EPW file with pyfwg (``pyfwg.morph_epw_global``), and returns why it failed ('' if it
    did not).

    :param options: The arguments ``fwg_*`` of ``pyfwg.morph_epw_global`` from those of morph_epws.
    :raises ImportError: If pyfwg is not installed.
    :raises ValueError: If the tool is not the global one, or ``pyfwg_arguments`` is not valid.
    """
    try:
        import pyfwg
    except ImportError as error:
        raise ImportError("engine='pyfwg' needs pyfwg: install it with pip install accim[weather] (or pip install "
                          "pyfwg).") from error

    distribution = pyfwg.detect_fwg_tool(str(fwg_path))
    if distribution not in (None, 'global'):
        raise ValueError(f"fwg_path is the {distribution} Future Weather Generator; morph_epws runs the global one "
                         f"(use pyfwg directly for the others).")
    # Without the urban heat island, as the command line of Java
    arguments = dict(options, fwg_show_tool_output=True, fwg_add_uhi=False)
    arguments.update(_pyfwg_arguments(pyfwg.morph_epw_global, pyfwg_arguments))

    def run(job: _Job) -> str:
        try:
            created = pyfwg.morph_epw_global(epw_paths=[job.copy_path], fwg_jar_path=str(fwg_path),
                                             output_dir=job.work_folder,
                                             temp_base_dir=os.path.join(job.work_folder, 'pyfwg_temp'),
                                             delete_temp_files=delete_morphing_files, **arguments)
        except OSError as error:
            # Java is not installed, or not in the PATH
            return f'Java could not be run: {error}'
        return '' if any(str(path).lower().endswith('.epw') for path in created) else 'no future EPW was written'

    return run
