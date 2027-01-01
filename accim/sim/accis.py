# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Add the Adaptive-Comfort-Control Implementation Script (ACCIS) to EnergyPlus models.

The ACCIS is an EnergyManagementSystem script that applies adaptive setpoint temperatures.

- :class:`AddAccis` adds it to the IDF files of the working folder (or those given) and writes an output
  IDF for each combination of the arguments (comfort standard, category, comfort mode, HVAC mode...).
- :func:`add_accis_to_idf` adds it to an IDF object of eppy or besos, and :func:`modify_accis` sets the
  arguments of that model.
"""

import codecs
import functools
import io
import math
import os
import re
import tempfile
import warnings
from contextlib import contextmanager
from io import StringIO
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple, Union

import pandas as pd

from accim import __version__
from accim._deprecation import accepts_legacy_kwargs, rename_legacy_kwargs, warn_deprecated
from accim._stack_level import find_stack_level
from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS
from accim.energyplus import (
    expand_objects,
    find_energyplus,
    idd_path,
    read_idf_version,
    unsupported_version_message,
)
from accim.sim import prompts
from accim.sim.arguments import (
    CROSSED_LIMITS_EFFECT,
    DEPRECATED_ARGUMENT_NAMES,
    LEGACY_ARGUMENT_NAMES,
    NUMBER_ARGUMENTS,
    OPENING_FACTOR_ARGUMENTS,
    OUTPUT_FREQUENCIES,
    OUTPUT_TYPES,
    SCRIPT_TYPES,
    SUPPLY_AIR_TEMP_INPUT_METHODS,
    CustomRegime,
    as_list,
    as_numbers,
    check_choice,
    check_custom_limits,
    check_custom_regimes,
    check_opening_factor,
    check_outdoor_limits,
    check_regime_limits,
    check_setpoint_accuracy,
    crossed_custom_limits,
    has_regime_always,
    is_mixed_mode,
    normalise_energyplus_version,
    normalise_setpoint_type,
    to_bool,
    to_day_of_year,
)
from accim.sim.build import add_accis_objects, add_outputs, check_pmv_setpoints
from accim.sim.design_days import warn_mild_design_days
from accim.sim.ems.auto_opening import (
    AUTOMATIC_OPENING,
    check_auto_opening_code,
    has_automatic_opening,
    openings_out_of_proportion,
    warn_openings_out_of_proportion,
)
from accim.sim.ems.custom_regimes import (
    custom_regimes_of,
    set_custom_regimes,
    set_standard_regimes,
    uses_hvac_conditions,
)
from accim.sim.ems.drift_limiter import ARGUMENTS as DRIFT_ARGUMENTS
from accim.sim.ems.drift_limiter import DEFAULTS as DRIFT_DEFAULTS
from accim.sim.ems.drift_limiter import INPUTS as DRIFT_INPUTS
from accim.sim.ems.drift_limiter import DRIFT_MODES, WINDOW_WARNING
from accim.sim.ems.drift_limiter import check_drift_arguments, check_window_width, drift_inputs, set_drift_limiter_code
from accim.sim.ems.hvac_off import ARGUMENT as HVAC_OFF_ARGUMENT
from accim.sim.ems.hvac_off import check_hvac_off, set_hvac_off_input
from accim.sim.ems.inputs import (
    INPUT_VARIABLES,
    check_zone_arguments,
    input_programs,
    input_values,
    read_inputs,
    remove_inputs,
    resolve_zone_arguments,
    set_inputs,
    zone_comfort_standards,
    zone_names,
)
from accim.sim.ems.long_term_discomfort import set_long_term_discomfort_code
from accim.sim.ems.mixed_mode_control import ARGUMENT as CONTROL_ARGUMENT
from accim.sim.ems.mixed_mode_control import INPUT as CONTROL_INPUT
from accim.sim.ems.mixed_mode_control import (
    check_arguments_of_zones,
    check_control,
    check_control_code,
    check_no_changeover,
    has_control_code,
    resulting_control,
    set_mixed_mode_control_code,
)
from accim.sim.ems.outdoor_metric import (
    INPUTS as OUTDOOR_METRIC_INPUTS,
    OUTDOOR_METRICS,
    begins_with_weather_file,
    check_outdoor_metric_arguments,
    initial_running_means,
    metric_code,
    outdoor_metric_needed,
    set_initial_running_means,
    set_outdoor_metric_code,
    standards_of_earlier_versions,
    weather_file_zones,
)
from accim.sim.ems.own_names import OwnEmsObjects, check_own_ems_names, names_checked, trial_copy
from accim.sim.ems.previous_accis import check_previous_accis, remove_options
from accim.sim.ems.program_lines import OUTDOOR_METRIC_VARIABLE
from accim.sim.ems.programs import (
    add_comfort_standard_code,
    add_program,
    changes_of_the_code,
    code_comfort_standards,
    indent_programs,
    set_comfort_standard_code,
    set_program_lines,
    standards_without_setpoints,
    zone_windows,
)
from accim.sim.ems.running_mean import reads_running_mean, warn_running_mean, warn_running_mean_of_model
from accim.sim.ems.setast import (
    CUSTOM_COMFORT_STANDARD,
    MODULAR_COMFORT_MODES,
    depends_on_comfort_mode,
    master_program_lines,
    subprogram_comfort_standards,
    subprograms,
)
from accim.sim.ems.setpoint_limits import (
    HOURS_BELOW_PREFIX,
    INPUTS as SETPOINT_LIMIT_INPUTS,
    check_hours_below,
    check_setpoint_limits,
    has_setpoint_limits,
    set_hours_below_code,
    set_setpoint_limits_code,
    warn_crossed_setpoint_limits,
)
from accim.sim.ems.standard_lines import (
    WEATHER_FILE_METRICS,
    left_metric_inputs,
    outdoor_metric_standards,
    own_metric_inputs,
)
from accim.sim.ems.static_setpoints import (
    ARGUMENTS as STATIC_SETPOINT_ARGUMENTS,
    DEFAULTS as STATIC_SETPOINT_DEFAULTS,
    INPUTS as STATIC_SETPOINT_INPUTS,
    check_static_setpoints,
    check_thermostat_setpoints,
    has_static_setpoints,
)
from accim.sim.ems.thermal_comfort_zones import (
    check_options as check_options_of_fanger_zones, gives_setpoints, warn_unused_setpoints)
from accim.sim.generation import (
    DEFAULT_VENTILATION_CONTROLS,
    NO_VENTILATION,
    GenerationArguments,
    OutputIdfs,
    check_combinations,
    check_name_suffix,
    check_static_setpoints_of_zones,
    combinations,
    generates_output_idf,
    hook_setpoints_arguments,
    hook_zone_arguments_errors,
    output_name,
    set_combination,
    uses_opening_factor,
    zone_arguments_errors,
    zone_input_arguments,
)
from accim.sim.model import AccimModel, hvac_template_types
from accim.sim.outputs import OUTPUT_DATAFRAME_COLUMNS, enable_sizing_calculations, output_variables_dataframe
from accim.sim.results_size import SIZE_COLUMNS, SimulationSize, estimate_simulation_size, format_size
from accim.sim.standards import COMFORT_STANDARDS, HOOK_COMFORT_STANDARDS, definition_of, hook_comfort_standard_error
from accim.sim.targets import resolve_targets

__all__ = ['AddAccis', 'IDF_ENCODING', 'IDF_WRITERS', 'active_idf_writer', 'add_accis_to_idf', 'addAccis',
           'check_idf_writer', 'check_that_eppy_reads', 'gen_outputs_df', 'lines_that_eppy_misreads', 'load_idf', 'modify_accis', 'numbers_as_text',
           'numbers_with_all_digits', 'save_models_with_their_bytes', 'units_from_table']

Number = Union[int, float]

BANNER = (
    '\n--------------------------------------------------------'
    f'\nAdaptive-Comfort-Control-Implemented Model (ACCIM) v{__version__}'
    '\n--------------------------------------------------------'
    '\n\nThis tool allows to apply adaptive setpoint temperatures. '
    '\nFor further information, please read the documentation: '
    '\nhttps://accim.readthedocs.io/en/master/'
    '\nFor a visual understanding of the tool, please visit the following jupyter notebooks:'
    '\n-    Using AddAccis() to apply adaptive setpoint temperatures'
    '\nhttps://accim.readthedocs.io/en/master/jupyter_notebooks/addAccis/using_addAccis.html'
    '\n-    Using rename_epw_files() to rename the EPWs for proper data analysis after simulation'
    '\nhttps://accim.readthedocs.io/en/master/jupyter_notebooks/rename_epw_files/using_rename_epw_files.html'
    '\n-    Using run_ep() to directly run simulations with EnergyPlus'
    '\nhttps://accim.readthedocs.io/en/master/jupyter_notebooks/runEp/using_runEp.html'
    '\n-    Using the class Table() for data analysis'
    '\nhttps://accim.readthedocs.io/en/master/jupyter_notebooks/Table/using_Table.html'
    '\n-    Full example'
    '\nhttps://accim.readthedocs.io/en/master/jupyter_notebooks/full_example_IBPSA/full_example_IBPSA.html'
    '\n'
    '\nStarting with the process.'
)
_START_MODEL = '\n=======================START OF GENERIC IDF FILE GENERATION PROCESS=======================\n'
_END_MODEL = '\n=======================END OF GENERIC IDF FILE GENERATION PROCESS=======================\n'
_START_OUTPUTS = '\n=======================START OF OUTPUT IDF FILES GENERATION PROCESS=======================\n'
_END_OUTPUTS = '\n=======================END OF OUTPUT IDF FILES GENERATION PROCESS=======================\n'


class _Arguments(dict):
    """The arguments of an ACCIS run. The names of accim 0.x also work, with a DeprecationWarning."""

    def _new_name(self, key) -> Optional[str]:
        new = LEGACY_ARGUMENT_NAMES.get(key)
        return new if new is not None and dict.__contains__(self, new) else None

    def __missing__(self, key):
        new = self._new_name(key)
        if new is None:
            raise KeyError(key)
        warn_deprecated(f'arguments[{key!r}]', f'arguments[{new!r}]')
        return dict.__getitem__(self, new)

    def __contains__(self, key) -> bool:
        return dict.__contains__(self, key) or self._new_name(key) is not None

    def get(self, key, default=None):
        if dict.__contains__(self, key):
            return dict.__getitem__(self, key)
        new = self._new_name(key)
        if new is None:
            return default
        warn_deprecated(f'arguments[{key!r}]', f'arguments[{new!r}]')
        return dict.__getitem__(self, new)


# ----------------------------------------------------------------------------------------------------------
# Models
# ----------------------------------------------------------------------------------------------------------

def _amend_designbuilder_version(path: Union[str, os.PathLike]) -> None:
    """Replace the version of the IDF files of DesignBuilder 7 ('9.4.0.002') with '9.4'."""
    with open(path, 'rb') as file:
        data = file.read()
    if b'Version, 9.4.0.002' in data:
        with open(path, 'wb') as file:
            file.write(data.replace(b'Version, 9.4.0.002', b'Version, 9.4'))


def lines_that_eppy_misreads(path: Union[str, os.PathLike]) -> List[str]:
    """The lines of an IDF file that eppy does not read as they are, each with its number.

    eppy reads the files as ISO-8859-2, cuts their text into lines and strips their fields with the methods of
    Python, for which two of the characters of that encoding are a line break (the byte 0x85) and a blank (0xA0). In a
    file in UTF-8 those bytes are parts of letters: 'Å' has the first one (as many Polish, Cyrillic and Chinese
    letters), and 'à' ends with the second one. A line with the first byte is cut in two wherever it is (in a comment
    too, whose end becomes text of the model), and a name that ends with the second one loses it: the model that eppy
    holds, and writes, is another one.

    :param path: The IDF file.
    :return: Those lines as 'line <number>: <text>'; an empty list if there are none.
    """
    with open(path, 'rb') as file:
        data = file.read()
    if b'\x85' not in data and b'\xa0' not in data:
        return []

    def text_of(line: bytes) -> str:
        try:
            return line.decode('utf-8').strip()
        except UnicodeDecodeError:
            return line.decode('cp1252', errors='replace').strip()

    def cut_by_strip(field: bytes) -> bool:
        # The last byte of a letter of UTF-8 at the end of a field
        field = field.strip(b' \t\r')
        if not field.endswith(b'\xa0'):
            return False
        try:
            field.decode('utf-8')
        except UnicodeDecodeError:
            return False
        return True

    found = []
    for number, line in enumerate(data.split(b'\n'), 1):
        if b'\x85' in line or (b'\xa0' in line and any(cut_by_strip(field) for field in
                                                      re.split(rb'[,;]', line.split(b'!', 1)[0]))):
            found.append(f'line {number}: {text_of(line)}')
    return found


def check_that_eppy_reads(path: Union[str, os.PathLike]) -> None:
    """Raise an error for an IDF file with lines that eppy does not read as they are
    (:func:`lines_that_eppy_misreads`), instead of working on another model than that of the file.

    :raises ValueError: With those lines.
    """
    lines = lines_that_eppy_misreads(path)
    if lines:
        more = f' and {len(lines) - 5} more' if len(lines) > 5 else ''
        raise ValueError(
            f'{os.path.basename(os.fspath(path))} has {len(lines)} line(s) that eppy, with which accim reads the '
            f'models, does not read as they are: {"; ".join(lines[:5])}{more}. They have the byte 0x85, which eppy '
            f'takes for a line break (it is part of letters such as Å, and of many Polish, Cyrillic and Chinese ones, in '
            f'a file in UTF-8, and the ellipsis in the code page of Windows), or a name that ends with the byte 0xA0, '
            f'which eppy takes for a blank (as à in UTF-8). Rename those objects, or take those characters out of the '
            f'comments, in the model.')


def load_idf(path: Union[str, os.PathLike], energyplus_version: str = 'auto'):
    """Read an IDF file with eppy, with the IDD of its EnergyPlus version.

    eppy reads all the models of a Python session with the IDD of the first one, so the models of other EnergyPlus
    versions need a new Python session.

    :param path: The path of the IDF file.
    :param energyplus_version: 'auto' to take the version of the Version object of the file, or an EnergyPlus version,
        such as '25.1'.
    :return: The IDF object of eppy.
    :raises ValueError: If eppy already reads the models of another EnergyPlus version in this Python session, if
        the version given is not that of the Version object of the file, or if the file has lines that eppy does not
        read as they are (:func:`check_that_eppy_reads`).
    :raises FileNotFoundError: If that EnergyPlus version is not installed (its IDD is needed).
    """
    from eppy.modeleditor import IDF

    _amend_designbuilder_version(path)
    check_that_eppy_reads(path)
    version = normalise_energyplus_version(energyplus_version)
    if version == 'auto':
        version = read_idf_version(path)
    else:
        try:
            of_file = read_idf_version(path)
        except ValueError:
            # A file without a Version object: the version given is taken
            of_file = None
        if of_file is not None and of_file != version:
            raise ValueError(
                f'energyplus_version={energyplus_version!r}, but the Version object of '
                f'{os.path.basename(os.fspath(path))} says EnergyPlus {of_file}: read with the IDD of another '
                f"version, the fields of its objects would be taken for others. Give energyplus_version='auto' (or "
                f'{of_file!r}), or update the file to EnergyPlus {version} with the IDFVersionUpdater of EnergyPlus.'
            )
    idd = idd_path(version)
    if IDF.getiddname() is None:
        find_energyplus(version)  # FileNotFoundError, with the folders where accim looks for it, if not installed
        IDF.setiddname(idd)
    elif Path(IDF.getiddname()).resolve() != Path(idd).resolve():
        raise ValueError(
            f'eppy is already using the IDD {IDF.getiddname()} in this Python session, and it cannot read '
            f'{os.path.basename(os.fspath(path))}, a model of EnergyPlus {version} (whose IDD is {idd}). Use a new '
            f'Python session for the models of other EnergyPlus versions.'
        )
    return IDF(str(path))


#: The encoding with which accim makes eppy save the models: that with which eppy reads them (ISO-8859-2, in its
#: ``EPlusInterfaceFunctions.eplusdata``), and latin-1, with which eppy saves by default, for the characters that the
#: first one does not have (:func:`save_models_with_their_bytes`).
IDF_ENCODING = 'accim-idf'
_READ_ENCODING, _EPPY_ENCODING = 'iso-8859-2', 'latin-1'


def _encode_idf(text: str, errors: str = 'strict') -> Tuple[bytes, int]:
    """The bytes of the text of a model: each character as eppy read it from its file (ISO-8859-2) or, if that
    encoding does not have it, as eppy would save it (latin-1); a character of neither is an error, as in eppy."""
    try:
        return text.encode(_READ_ENCODING), len(text)
    except UnicodeEncodeError:
        data = bytearray()
        for character in text:
            try:
                data += character.encode(_READ_ENCODING)
            except UnicodeEncodeError:
                data += character.encode(_EPPY_ENCODING, errors)
        return bytes(data), len(text)


def _decode_idf(data, errors: str = 'strict') -> Tuple[str, int]:
    return bytes(data).decode(_READ_ENCODING, errors), len(data)


def _find_idf_codec(name: str):
    if name.replace('-', '_') == IDF_ENCODING.replace('-', '_'):
        return codecs.CodecInfo(_encode_idf, _decode_idf, name=IDF_ENCODING)
    return None


def save_models_with_their_bytes() -> None:
    """Make eppy save the models so that the names that are not ASCII keep the bytes that they have in the file read.

    eppy reads every model as ISO-8859-2 and saves it as latin-1 by default. A name with a character that those two
    do not share stops the saving with ``UnicodeEncodeError``: any accent or 'ñ' of a model in UTF-8 (as OpenStudio
    writes them), and the 'ñ', among others, of a model in the code page of Windows (as DesignBuilder writes them).
    With :data:`IDF_ENCODING`, each character that was read from a file becomes the bytes that it was read from, so
    the file saved has the names of the model read, in its encoding, which is how EnergyPlus reads them; and a
    character that ISO-8859-2 does not have (the 'ñ' of a name given in Python, for instance) is saved in latin-1, as
    eppy does. It applies to every model that eppy saves in the session (those of besos too), unless another encoding
    is given. A model saved to a text file object (``io.StringIO``) gets its text as it is.

    The names of the objects in the model that eppy holds are those of that reading: an 'ñ' of a file in UTF-8 is
    there as two other letters ('Ă±'), and that of a file in the code page of Windows as 'ń'. The arguments that name
    objects of the model (the zones of ``zone_arguments``, a schedule) must give them as accim lists them, which is as
    eppy holds them, and not as they are typed.
    """
    from eppy.modeleditor import IDF

    codecs.register(_find_idf_codec)
    for name in ('save', 'saveas', 'savecopy'):
        method = getattr(IDF, name, None)
        defaults = getattr(method, '__defaults__', None)
        # Another version of eppy, with other defaults: its own saving
        if defaults and defaults[-1] == _EPPY_ENCODING:
            method.__defaults__ = defaults[:-1] + (IDF_ENCODING,)
    eppy_save = IDF.save
    if getattr(eppy_save, '__defaults__', None) and eppy_save.__defaults__[-1] == IDF_ENCODING \
            and not getattr(eppy_save, 'accim_text_files', False):

        @functools.wraps(eppy_save)
        def save(self, filename=None, lineendings='default', encoding=IDF_ENCODING):
            # To a text file (io.StringIO), eppy writes the text that it gets back from the bytes: with UTF-8 it is
            # the text of the model, whereas the bytes of a name given in Python would come back as other letters
            if encoding == IDF_ENCODING and isinstance(filename, io.TextIOBase):
                encoding = 'utf-8'
            return eppy_save(self, filename, lineendings, encoding)

        save.accim_text_files = True
        IDF.save = save


save_models_with_their_bytes()


@contextmanager
def numbers_as_text(only_wide: bool = False):
    """A context in which eppy reads the numbers of the fields of the models as the text of their files (strings,
    without its ``convertallfields``), so that it writes them back as they are (since accim 1.2.0).

    eppy converts the numbers of the fields to floats when it reads a model, and writes those whose text is wider than
    18 characters with 7 significant digits (in the format '%e', as ``eppy.bunch_subclass.EpBunch.__repr__`` does,
    since "E+ cannot read wide numbers"; EnergyPlus 9.4 to 25.2 read them): a copy that eppy writes of a model that it
    has read is then another model. Such are the coefficients of the curves of the indoor units of the VRF systems of
    accim (``-0.000010819418650677`` becomes ``-1.081942e-05``), which the models of ``add_accis_to_idf`` and of the
    setpoints based on the PMV have with all their digits. Nor does EnergyPlus read every number as the nearest float
    (measured on 2026-11-18 with EnergyPlus 9.4, 9.6, 25.1 and 25.2: ``1.01359395177008e-05`` is one bit above it), so
    even a number written back with all its digits in another text can be another number for EnergyPlus. The runners of
    accim read in this context the models whose copies they simulate (``run_ep``, with both backends, and
    :func:`accim.sim.energyplus_api.run_simulation`), so the copies have the text of the numbers of the files, and
    EnergyPlus simulates the same numbers as with the files themselves: before, the copies of those models gave
    results that differed in their last digits from those of the files (up to 5e-10 K in the zone temperatures and
    5e-3 J in the hourly energies, in two days of July of the sample model). ``AddAccis``, which writes each output IDF
    from the text of its model read again, and the workers of the parametric module, which read the copies of the
    models (decided by the author on 2026-11-18), read them with ``only_wide``.

    :param only_wide: True to keep as text only the numbers that eppy would write with fewer digits (those that it
        would write in the format '%e', and that are then other numbers), and to convert the others, as eppy does, so
        that the code that reads the fields of the model as numbers works as with eppy's own reading.
    """
    import eppy.idfreader as idfreader

    convert = getattr(idfreader, 'convertallfields', None)
    if convert is None:  # Another version of eppy: its own reading
        yield
        return
    idfreader.convertallfields = functools.partial(_convert_but_wide, convert) if only_wide else _keep_text
    try:
        yield
    finally:
        idfreader.convertallfields = convert


def _keep_text(*args, **kwargs) -> None:
    """``convertallfields`` of eppy that converts nothing, so the fields keep the text of the file."""


@contextmanager
def numbers_with_all_digits():
    """A context in which eppy writes the numbers of the models with all their digits (as Python writes them), instead
    of writing those wider than 18 characters in the format '%e', with 7 significant digits (since accim 1.2.0).

    The models that eppy has read from a file have their numbers as floats, so this is what keeps them when the text of
    the file is no longer at hand. accim writes in it the files of the models that it has read and changed (decided by
    the author on 2026-11-18): the output IDFs of ``AddAccis`` (whose models are read again with ``numbers_as_text``
    and ``only_wide``), the copies of the parametric module (their backups, and those that besos simulates), the IDFs
    of the setpoints based on the PMV of the graphical user interface, and those of the functions of
    ``accim.utils.editing`` and ``accim.sim.chile_funcs`` that save the models. A model saved with eppy outside this
    context has those numbers with 7 significant digits. EnergyPlus may read another text of a number as another float
    (see :func:`numbers_as_text`), so the copies that the runners simulate keep the text of the files instead.
    """
    import eppy.bunch_subclass as bunch_subclass

    write = getattr(bunch_subclass, 'scientificnotation', None)
    if write is None:  # Another version of eppy: its own writing
        yield
        return
    bunch_subclass.scientificnotation = _all_digits
    try:
        yield
    finally:
        bunch_subclass.scientificnotation = write


def _all_digits(value, width=None):
    """``scientificnotation`` of eppy that writes the numbers as they are."""
    return value


#: The ways in which accim writes the models with eppy, the values of the argument ``idf_writer`` of its functions and
#: classes that write them (since accim 1.2.0): 'eppy_units_table' (the default), eppy with the units of the fields
#: read from a table (:func:`units_from_table`), and 'eppy', eppy as it is
IDF_WRITERS = ('eppy_units_table', 'eppy')
#: The values of ``idf_writer`` of the contexts of :func:`units_from_table` that are open, the innermost one last
_ACTIVE_IDF_WRITERS: List[str] = []


def check_idf_writer(idf_writer: str) -> str:
    """Check the argument ``idf_writer`` of the functions and classes of accim that write models with eppy.

    :param idf_writer: One of :data:`IDF_WRITERS`.
    :return: ``idf_writer``.
    :raises ValueError: If it is not one of them.
    """
    if not isinstance(idf_writer, str) or idf_writer not in IDF_WRITERS:
        raise ValueError(f'{idf_writer!r} is not a valid idf_writer. Valid values: {list(IDF_WRITERS)}.')
    return idf_writer


def active_idf_writer() -> str:
    """The ``idf_writer`` of the innermost context of :func:`units_from_table` that is open in this process, or the
    default ('eppy_units_table') outside them (since accim 1.2.0): how the code that writes a model inside another
    tool writes it, such as the copies of the models that BESOS simulates for the parametric module
    (:mod:`accim.parametric_and_optimisation.patches`), and the process that such a simulation starts."""
    return _ACTIVE_IDF_WRITERS[-1] if _ACTIVE_IDF_WRITERS else IDF_WRITERS[0]


@contextmanager
def units_from_table(idf_writer: str = 'eppy_units_table'):
    """A context in which eppy reads the units of the fields that it writes from a table (since accim 1.2.0), so that
    eppy 0.6 writes the models in a fraction of its time, and the same files, byte by byte.

    eppy 0.6.1 and later write the units of each field in its comment (``!- Maximum Value {W}``; eppy 0.5.69 and
    earlier wrote the comments without them). To write an object, ``eppy.bunch_subclass.EpBunch.__repr__`` asks
    ``eppy.bunch_subclass.getunits`` for the units of every field of the IDD object of that object, not only of the
    fields that the object has, and each answer looks the field up in the list of the names of those fields
    (``list.index``): the time of an object grows with the square of the number of fields of its IDD object, and that
    of Schedule:Compact has 10,001 in the IDD of EnergyPlus 25.1. Measured on 2026-12-09 with eppy 0.6.7 (Python 3.14
    on Windows), ``saveas`` of the sample model of two zones with the ACCIS and the setpoints of the SET (561 objects,
    45 of them Schedule:Compact) takes 34 s, and 0.4 s in this context, with the same file (671,034 bytes); eppy
    0.5.69 takes 0.1 s (662,196 bytes, without the units).

    In this context, eppy asks a function that reads the units from a table of the fields of each IDD object, made
    the first time that eppy asks for one of them, from the names of the fields and the IDD that eppy itself keeps in
    the object (the units of the first field of each name, which is the one that ``list.index`` finds); what a table
    lacks is asked to eppy's own function. eppy still writes every model, with its own ``__repr__``, and its function
    comes back at the end of the context.

    It also writes the models with which eppy 0.6 stops ("list index out of range", without the name of the object):
    those with an object that has more values than fields in the IDD, such as a Table:Lookup of 2,700 values
    (``LookupTables.idf`` of the examples of EnergyPlus 25.1), unless eppy has read them twice in the process. The
    fields without an IDD have no units.

    accim writes its models in this context (decided by the author on 2026-12-09): the output IDFs of ``AddAccis``,
    the copies that the runners simulate (``run_ep`` with both backends, and
    :func:`accim.sim.energyplus_api.run_simulation`), the models of the parametric module (the copies that BESOS
    writes with eppy, and their backups), and the files that the functions of :mod:`accim.utils.editing`,
    :mod:`accim.sim.schedule_files`, :mod:`accim.sim.chile_funcs`, :mod:`accim.utils.outputs` and the graphical user
    interface save. Their argument ``idf_writer`` is that of this context. In your own code with eppy 0.6::

        from accim.sim.accis import units_from_table
        with units_from_table():
            idf.saveas('model.idf')

    :param idf_writer: 'eppy_units_table' (the default) for the table; 'eppy' for eppy as it is, also inside another
        context of this function. Nothing changes either with the versions of eppy that write no units (those without
        ``getunits``, such as eppy 0.5.69).
    :raises ValueError: If ``idf_writer`` is not one of :data:`IDF_WRITERS`.
    """
    check_idf_writer(idf_writer)
    import eppy.bunch_subclass as bunch_subclass

    asked = getattr(bunch_subclass, 'getunits', None)  # The function that eppy asks now
    _ACTIVE_IDF_WRITERS.append(idf_writer)
    try:
        if asked is None:  # Another version of eppy (0.5.69 and earlier): it writes no units
            yield
            return
        # eppy's own function, also inside another context of this function
        eppy_getunits = asked.eppy_getunits if isinstance(asked, _UnitsTable) else asked
        bunch_subclass.getunits = _UnitsTable(eppy_getunits) if idf_writer == 'eppy_units_table' else eppy_getunits
        try:
            yield
        finally:
            bunch_subclass.getunits = asked
    finally:
        _ACTIVE_IDF_WRITERS.pop()


@contextmanager
def _texts_kept(texts: Dict[Tuple[str, int], str]):
    """A context in which eppy writes again the text of the objects that it has already written with the same values
    (finding PERF-03 of the review of 2026-12-22): the output IDFs of a model of :class:`AddAccis` only differ in some
    EMS programs, and writing all its objects for each of them took most of the time. The files are the same, byte by
    byte.

    :param texts: The texts already written, by the values of the object (their ``repr``: 1, 1.0 and '1' are different
        texts) and its number of fields in the IDD; the context adds those that it writes. They must be written in the
        same contexts of :func:`numbers_with_all_digits` and :func:`units_from_table`, with the same IDD.
    """
    from eppy.bunch_subclass import EpBunch

    write = EpBunch.__repr__

    def text_of(obj) -> str:
        key = (repr(obj.obj), len(obj.objls))
        text = texts.get(key)
        if text is None:
            text = texts[key] = write(obj)
        return text

    EpBunch.__repr__ = text_of
    try:
        yield
    finally:
        EpBunch.__repr__ = write


class _UnitsTable:
    """``getunits`` of eppy 0.6 that reads the units of a field from a table of the fields of its IDD object, made
    the first time that a field of that IDD object is asked for (:func:`_units_of_fields`); eppy's own function
    answers what the table lacks."""

    def __init__(self, eppy_getunits):
        self.eppy_getunits = eppy_getunits
        #: id of the IDD of an object of eppy (the list ``objidd``, the same one for all the objects of an IDD object)
        #: -> (that list, which keeps its id from being that of another list, and {name of the field: its units})
        self.tables: Dict[int, Tuple[Any, Dict[str, Optional[str]]]] = {}

    def __call__(self, bunch, fieldname):
        idd = bunch['objidd']
        table = self.tables.get(id(idd))
        if table is None or table[0] is not idd:
            table = self.tables[id(idd)] = (idd, _units_of_fields(bunch['objls'], idd))
        try:
            return table[1][fieldname]
        except (KeyError, TypeError):  # A field that the IDD object has not (or a name that is not text)
            if len(bunch['objls']) > len(idd):
                # An object with more values than its IDD object has fields: eppy has given them names when it has read
                # them, and its function would stop ("list index out of range")
                return None
            return self.eppy_getunits(bunch, fieldname)


def _units_of_fields(fields: Sequence[str], idd: Sequence[Mapping]) -> Dict[str, Optional[str]]:
    """The units of the fields of an IDD object by the names of the fields, as ``eppy.bunch_subclass.getunits`` gives
    them: those of the first field of each name (eppy finds the field with ``list.index``), which are the first of
    the ``units`` of its IDD, or None if it has none.

    :param fields: The names of the fields of an object of eppy (``objls``).
    :param idd: The IDD of those fields (``objidd``).
    """
    units_of_fields: Dict[str, Optional[str]] = {}
    for name, field_idd in zip(fields, idd):
        if name not in units_of_fields:
            units = field_idd.get('units')
            units_of_fields[name] = units[0] if units else None
    return units_of_fields


#: The width of the text of a number above which eppy writes it in the format '%e', with 7 significant digits
#: (``eppy.bunch_subclass.EpBunch.__repr__``)
_EPPY_NUMBER_WIDTH = 18


def _eppy_text(number: float) -> str:
    """The text in which eppy writes a number that it has read (``EpBunch.__repr__``: the integers without decimals,
    and the numbers wider than 18 characters in the format '%e')."""
    value: Union[int, float] = number
    try:
        if int(number) == number:
            value = int(number)
    except (OverflowError, ValueError):
        pass
    text = f'{value}'
    return f'{value:e}' if len(text) > _EPPY_NUMBER_WIDTH else text


def _is_wide(text: str) -> bool:
    """True if ``text`` is a number that eppy would write, once read, as another number (with fewer digits)."""
    try:
        number = float(text)
    except ValueError:
        return False
    if not math.isfinite(number):
        return False
    return float(_eppy_text(number)) != number


def _convert_but_wide(convert, data, commdct, block=None) -> None:
    """``convertallfields`` of eppy (``convert``), but for the numbers that it would write with fewer digits, which
    keep the text of the file."""
    wide = [(key, index, position, value) for key, objects in data.dt.items() for index, fields in enumerate(objects)
            for position, value in enumerate(fields) if isinstance(value, str) and _is_wide(value)]
    convert(data, commdct, block)
    for key, index, position, value in wide:
        data.dt[key][index][position] = value


def _idf_version(idf) -> str:
    return '.'.join(str(i) for i in idf.idd_version[:2])


def _input_files(idfs: Optional[Iterable[Union[str, os.PathLike]]]) -> List[str]:
    """The input IDF files: those given, or those in the working folder, without the output IDFs."""
    if idfs is None:
        candidates = sorted(os.listdir())
    else:
        candidates = [os.fspath(f) for f in ([idfs] if isinstance(idfs, (str, os.PathLike)) else idfs)]
    files = [f for f in candidates if f.lower().endswith('.idf') and '[' not in os.path.basename(f)
             and '_pymod' not in os.path.basename(f)]
    left_out = [f for f in candidates if f not in files] if idfs is not None else []
    why = (f"{left_out} of idfs are left out: the input IDFs are the files with the extension .idf without '[' (that "
           f"of the names of the output IDFs) or '_pymod' in their names.") if left_out else ''
    if not files:
        raise FileNotFoundError('No idf files were found. There must be at least 1 idf file located at the path '
                                f'where this script is being run.{" " * bool(why)}{why}')
    if left_out:
        warnings.warn(why, UserWarning, stacklevel=find_stack_level())
    return files


# ----------------------------------------------------------------------------------------------------------
# Arguments
# ----------------------------------------------------------------------------------------------------------

def _check_model_arguments(script_type, supply_air_temp_input_method, output_type, output_frequencies,
                           setpoint_type) -> Tuple:
    """Check the arguments of the models; return output_type, output_frequencies and setpoint_type normalised."""
    check_choice('script_type', script_type, SCRIPT_TYPES)
    if script_type.startswith('vrf'):
        check_choice('supply_air_temp_input_method', supply_air_temp_input_method, SUPPLY_AIR_TEMP_INPUT_METHODS)
    check_choice('output_type', output_type.lower() if isinstance(output_type, str) else output_type, OUTPUT_TYPES)
    if output_frequencies is None:
        raise ValueError(f'output_frequencies is required: a list such as {list(OUTPUT_FREQUENCIES[:2])}.')
    output_frequencies = as_list(output_frequencies)
    invalid = [f for f in output_frequencies if not isinstance(f, str) or f.lower() not in OUTPUT_FREQUENCIES]
    if invalid:
        raise ValueError(f'{invalid} are not valid output_frequencies. Valid values: {list(OUTPUT_FREQUENCIES)}.')
    setpoint_type = normalise_setpoint_type(setpoint_type)
    if setpoint_type == 'pmv' and not script_type.startswith('vrf'):
        # The Fanger thermostats are those of the VRF systems that accim adds: the model would keep its temperature
        # thermostats, with the setpoints of the default inputs of the EMS, under the name of the PMV
        raise ValueError(
            f"setpoint_type='pmv' needs the VRF systems of accim (script_type 'vrf_ac' or 'vrf_mm'), not "
            f"{script_type!r}: with the existing HVAC systems, the thermostats of the model control the "
            f"temperature. For setpoints based on the PMV in a model with its own HVAC systems, see "
            f"accim.sim.apmv.apply_pmv_setpoints().")
    return output_type.lower(), output_frequencies, setpoint_type


def _print_model_arguments(script_type, supply_air_temp_input_method, output_type, output_frequencies,
                           energyplus_version, setpoint_type) -> None:
    print('Basic input data:')
    print(f'Script type is: {script_type}')
    if script_type.startswith('vrf'):
        print(f'Supply Air Temperature Input Method is: {supply_air_temp_input_method}')
    print(f'Output type is: {output_type}')
    print('Output frequencies are: ')
    print(output_frequencies)
    if energyplus_version != 'auto':
        print(f'EnergyPlus version is: {energyplus_version}')
    print(f'Temperature Control method is: {setpoint_type}')


def _check_version(version: str) -> None:
    if version not in SUPPORTED_ENERGYPLUS_VERSIONS:
        raise ValueError(unsupported_version_message(version))


def _to_confirmation(value: Any) -> bool:
    if value is None:
        return input('Do you still want to run ACCIS? [y/n]: ') == 'y'
    if isinstance(value, str):
        return value.lower() in ('y', 'yes', 'true')
    return bool(value)


#: The columns of ``AddAccis.results_size``: a row for each :class:`_SizeOfOutputIdfs`.
_RESULTS_SIZE_COLUMNS = ['idf', 'output_idfs'] + SIZE_COLUMNS + ['total_mb', 'total_kept_mb', 'from_idf']


class _SizeOfOutputIdfs(NamedTuple):
    """The output IDFs of an input IDF whose simulations write results of the same size: the name of the input IDF,
    theirs, and the estimated size of the results of a simulation of each one."""

    idf: str
    output_idfs: List[str]
    size: SimulationSize


def _asks_generation_arguments(script_type: str, arguments: Mapping[str, Any]) -> bool:
    """True if :class:`AddAccis` asks for all the arguments of the output IDFs, since one of those that they need is
    missing (not the ventilation control, which has a default since 2026-12-31)."""
    needed = ['comfort_standard', 'category', 'comfort_mode']
    if is_mixed_mode(script_type):
        needed += ['hvac_mode']
    return any(arguments[name] is None for name in needed)


def _plural(number: int, noun: str) -> str:
    return f'{number} {noun}{"" if number == 1 else "s"}'


def _estimate_results_size(idf, stem: str) -> Optional[SimulationSize]:
    """The estimated size of the results of a simulation of an output IDF of a model, or None (with a warning) if it
    cannot be estimated, which does not stop AddAccis."""
    try:
        return estimate_simulation_size(idf)
    except Exception as error:  # noqa: BLE001 (an estimate must not stop the generation of the output IDFs)
        warnings.warn(f'The size of the results of the output IDFs of {stem} could not be estimated: '
                      f'{type(error).__name__}: {error}', stacklevel=find_stack_level())
        return None


def _results_size_table(sizes: Sequence[_SizeOfOutputIdfs]) -> pd.DataFrame:
    """A row for each group of output IDFs: the estimated size of the results of a simulation of one of them, and of
    all of them with one EPW."""
    rows = []
    for stem, output_idfs, size in sizes:
        megabytes = size.megabytes()
        rows.append({'idf': stem, 'output_idfs': len(output_idfs), **megabytes,
                     'total_mb': megabytes['simulation_mb'] * len(output_idfs),
                     'total_kept_mb': megabytes['kept_mb'] * len(output_idfs), 'from_idf': output_idfs[0]})
    return pd.DataFrame(rows, columns=_RESULTS_SIZE_COLUMNS)


def _results_size_message(sizes: Sequence[_SizeOfOutputIdfs]) -> str:
    """The estimated size of the results of the output IDFs, to choose the outputs before writing them."""
    lines = ['The estimated size of the results of each simulation of the output IDFs, from their outputs (without '
             'simulating them):']
    groups = [stem for stem, _, _ in sizes]
    for stem, output_idfs, size in sizes:
        name = f'{stem} ({_plural(len(output_idfs), "output IDF")})'
        if groups.count(stem) > 1:
            # Its output IDFs have not all the same outputs: the name of the first one tells which they are
            others = f' and {_plural(len(output_idfs) - 1, "other output IDF")} with the same outputs'
            name = output_idfs[0] + (others if len(output_idfs) > 1 else '')
        series = size.describe_series()
        lines.append(f'    {name}: {size.describe()}{f"; {series}" if series else ""}')
    count = sum(len(output_idfs) for _, output_idfs, _ in sizes)
    total, kept = (sum(getattr(size, name) * len(output_idfs) for _, output_idfs, size in sizes)
                   for name in ('total', 'kept'))
    lines.append(f'With each EPW, {"the " if count > 1 else ""}{_plural(count, "output IDF")}: {format_size(total)} '
                 f'({format_size(kept)} after accim.run.remove_files(), which keeps the ESO and CSV files).')
    lines += dict.fromkeys(f'Note, {stem}: {note}.' for stem, _, size in sizes for note in size.notes)
    lines.append('The outputs decide it (output_type, output_frequencies, outputs_dataframe); '
                 'accim.run.estimate_results_size(simulate=True) measures it in a simulation of an output IDF.')
    return '\n'.join(lines)


def _check_existing_hvac_arguments(operative_temperature_control: Any, availability_schedule: Any,
                                   widen_outdoor_temperature_limits: Any, ideal_loads_backup: Any,
                                   radiant_setpoints: Any) -> Tuple[bool, ...]:
    """Check the arguments of the existing HVAC systems; return existing_hvac_operative_temperature_control,
    existing_hvac_widen_outdoor_temperature_limits, existing_hvac_ideal_loads_backup and
    existing_hvac_radiant_setpoints as booleans."""
    if availability_schedule is not None and (not isinstance(availability_schedule, str)
                                              or not availability_schedule.strip()):
        raise ValueError(f"existing_hvac_availability_schedule must be None or the name of a schedule (such as "
                         f"'On 24/7'), not {availability_schedule!r}.")
    return (to_bool(operative_temperature_control, 'existing_hvac_operative_temperature_control'),
            to_bool(widen_outdoor_temperature_limits, 'existing_hvac_widen_outdoor_temperature_limits'),
            to_bool(ideal_loads_backup, 'existing_hvac_ideal_loads_backup'),
            to_bool(radiant_setpoints, 'existing_hvac_radiant_setpoints'))


def _warn_hvac_zone_map(hvac_zone_map: Optional[Dict[str, str]]) -> None:
    """hvac_zone_map is no longer used: 'ex_mm' does not look for the HVAC equipment of each zone."""
    if hvac_zone_map is not None:
        warnings.warn(
            "hvac_zone_map is deprecated since accim 1.0.0 and has no effect: in mixed mode with the existing HVAC "
            "systems (script type 'ex_mm'), accim reads whether the HVAC system of each zone is on from the load "
            'that its thermostat asks for, whatever its equipment, so it no longer needs the zone of each HVAC '
            'object.',
            DeprecationWarning,
            stacklevel=find_stack_level(),
        )


#: The arguments of the outdoor metric of the custom model (accim.sim.ems.outdoor_metric)
_OUTDOOR_METRIC_ARGUMENTS = ('custom_outdoor_metric', 'custom_alpha', 'custom_days')
#: The arguments of the minimum and maximum of the setpoints (accim.sim.ems.setpoint_limits)
_SETPOINT_LIMIT_ARGUMENTS = ('heating_setpoint_minimum', 'cooling_setpoint_maximum')
#: The arguments of the output IDFs of comfort standard 24, INT Sun2026 SET (since 2026-12-10): those of
#: :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` that AddAccis takes, None by default
_SUN2026_ARGUMENTS = ('tsv_limit', 'set_offset', 'ems_relaxation', 'ems_slope')
#: The arguments of the output IDFs that the prompts do not ask, and their defaults
_NOT_ASKED_ARGUMENTS = (('custom_outdoor_metric', 'pmot'), ('custom_alpha', 0.8), ('custom_days', 30),
                        ('heating_setpoint_minimum', None), ('cooling_setpoint_maximum', None),
                        *zip(STATIC_SETPOINT_ARGUMENTS, STATIC_SETPOINT_DEFAULTS), *DRIFT_DEFAULTS.items(),
                        *((name, None) for name in _SUN2026_ARGUMENTS), (CONTROL_ARGUMENT, 'default'),
                        (HVAC_OFF_ARGUMENT, False))


#: The text of :func:`_warn_rmot_start` for the zones of JPN Rijal and JPN Aqilah 2025 that lose the running mean of the
#: weather file in a call of :func:`modify_accis` (finding A25 of the self-audit of 2026-11-11)
_RMOT_START_LOST = (', whose programs of the outdoor metric this call has written again without the weather file of '
                    'the simulation,')


def _warn_rmot_start(comfort_standards: Set[int], where: str = '') -> None:
    """Warn that JPN Rijal or JPN Aqilah 2025 read the RMOT of EnergyPlus, without the weather file of the simulation
    (finding B4-1 of the review of accim 1.2.0).

    :param comfort_standards: Those of :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS` that do.
    :param where: A text after their names ('' for none; :data:`_RMOT_START_LOST`).
    """
    names = ' and '.join(f'{COMFORT_STANDARDS[number].label} (comfort standard {number})'
                         for number in sorted(comfort_standards))
    warnings.warn(f'{names}{where} {"reads" if len(comfort_standards) == 1 else "read"} the running mean outdoor '
                  f'temperature of CEN 15251 that EnergyPlus calculates (RMOT), whose first value in a run period is '
                  f'the sum of the 7 previous days of equation 19.82 of the Engineering Reference, not divided by 1 - '
                  f'0.8**7 (about 21 % below the running mean of EN 16798-1), a difference that decays by 0.8 each '
                  f'day: give the weather file of the simulation (argument epw) so that the EMS calculates the running '
                  f'mean of EN 16798-1 with alpha 0.8 from its values.', stacklevel=find_stack_level())


def _warn_running_mean_of_energyplus(version: str, arguments: Mapping[str, Any],
                                     zone_arguments: Mapping[Any, Mapping[str, Any]], regimes: Sequence[CustomRegime],
                                     epw: Optional[str]) -> None:
    """Warn of the running mean of CEN 15251 of EnergyPlus 9.5 and before (:mod:`accim.sim.ems.running_mean`) if the
    output IDFs of a call of :class:`AddAccis` have comfort standards whose setpoints read it.

    :param version: The EnergyPlus version of the models.
    :param arguments: The arguments of the output IDFs.
    :param zone_arguments: Those of each zone.
    :param regimes: The regimes of the custom model.
    :param epw: The weather file of the simulation, or None.
    """
    found: Dict[int, str] = {}
    for given in ({}, *zone_arguments.values()):
        own = {**arguments, **given}
        for number in as_list(own.get('comfort_standard')):
            if any(reads_running_mean(number, mode, own.get('custom_outdoor_metric'), epw is not None)
                   for mode in as_list(own.get('comfort_mode'))) or (
                    number == CUSTOM_COMFORT_STANDARD and any(regime.outdoor_metric == 'rmot' for regime in regimes)):
                found[int(number)] = f'{COMFORT_STANDARDS[number].label} (comfort standard {int(number)})'
    if found:
        warn_running_mean(version, ' and '.join(found[number] for number in sorted(found)))


def _hook_comfort_standards(comfort_standard: Any) -> List[int]:
    """The comfort standards of the argument ``comfort_standard`` of :class:`AddAccis` whose setpoints a hook sets
    (24, INT Sun2026 SET: :data:`accim.sim.standards.HOOK_COMFORT_STANDARDS`); none if it is not given."""
    if comfort_standard is None:
        return []
    return [number for number in as_list(comfort_standard)
            if isinstance(number, (int, float)) and number in HOOK_COMFORT_STANDARDS]


def _check_sun2026_model(idf, stem: str) -> None:
    """Check that the model of an input IDF, with the ACCIS, can be that of the output IDFs of comfort standard 24, INT
    Sun2026 SET (:func:`accim.sim.comfort_hooks.check_sun2026_model`: the schedules of its People objects that the hook
    and the Pierce model of the feedback of the EMS need...), before any output IDF is written.

    :raises ValueError: If it cannot, with the reason.
    """
    from accim.sim.comfort_hooks import check_sun2026_model

    try:
        check_sun2026_model(idf)
    except ValueError as error:
        raise ValueError(f'The output IDFs of comfort standard 24 ({COMFORT_STANDARDS[24].title}) cannot be written '
                         f'for {stem}: {error}') from error


def _warn_unused_sun2026_arguments(given: Dict[str, Any], generation: GenerationArguments,
                                   setpoint_type: str) -> None:
    """Warn of the arguments of comfort standard 24, INT Sun2026 SET, that no output IDF uses: all of them without
    that comfort standard (or with the PMV-based setpoints), and ``set_offset`` without its comfort mode 2."""
    names = [name for name in _SUN2026_ARGUMENTS if given.get(name) is not None]
    if not names:
        return
    if setpoint_type != 'temperature' or not _hook_comfort_standards(generation.comfort_standard):
        warnings.warn(f'{", ".join(names)}: arguments of the output IDFs of comfort standard 24 '
                      f'({COMFORT_STANDARDS[24].title}), which is not among those of this call: they are not used.',
                      UserWarning, stacklevel=find_stack_level())
    elif 'set_offset' in names and 2 not in generation.comfort_mode:
        warnings.warn("set_offset is the offset of comfort mode 2 ('SET neutral +/- offset') of comfort standard 24 "
                      "(INT Sun2026 SET), which is not among the comfort modes of this call: it is not used.",
                      UserWarning, stacklevel=find_stack_level())


def _check_static_setpoint_arguments(heating: Any, cooling: Any, zone_arguments: Dict[Any, Dict[str, Any]]) -> None:
    """Check the static setpoints of JPN Aqilah 2025 and of INT Sun2026 SET (:mod:`accim.sim.ems.static_setpoints`), of
    all the zones and of those of ``zone_arguments``.

    :raises ValueError: If they are not valid.
    """
    check_static_setpoints(heating, cooling)
    for zone, arguments in zone_arguments.items():
        if any(name in arguments for name in STATIC_SETPOINT_ARGUMENTS):
            check_static_setpoints(arguments.get(STATIC_SETPOINT_ARGUMENTS[0], heating),
                                   arguments.get(STATIC_SETPOINT_ARGUMENTS[1], cooling), where=str(zone))


def _ems_output_frequencies(idf) -> List[str]:
    """The reporting frequencies of the Output:Variable objects of the EMS output variables of a model (those of the
    ACCIS), in their order (none if it has none)."""
    ems_outputs = {str(o.Name).strip().upper() for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
    frequencies: List[str] = []
    for output in idf.idfobjects['Output:Variable']:
        if str(output.Variable_Name).strip().upper() in ems_outputs:
            frequency = str(output.Reporting_Frequency).strip().capitalize()
            if frequency and frequency not in frequencies:
                frequencies.append(frequency)
    return frequencies


#: The slope and the limits of the outdoor temperature of the custom model, which say whether its setpoints follow it
#: (:func:`accim.sim.arguments.crossed_custom_limits`), and their variables in the EMS programs of the zones
_CUSTOM_LIMIT_VARIABLES = {item.argument: item.variable for item in INPUT_VARIABLES
                           if item.argument.startswith('custom_') and item.argument.endswith(('_slope', '_limit'))}

#: The offsets of the setpoints of the custom model from its comfort temperature, which the EMS adds up (those of the
#: custom model and those of the category), and their variables in the EMS programs of the zones
_CUSTOM_OFFSET_VARIABLES = {item.argument: item.variable for item in INPUT_VARIABLES
                            if item.argument in ('custom_cooling_offset', 'custom_heating_offset',
                                                 'category_cooling_offset', 'category_heating_offset')}


def _warn_custom_model_without_coefficients(custom_model: Mapping[Any, Mapping[str, Any]]) -> None:
    """Warn of the custom model (comfort standard 99) without coefficients (since 2026-12-29): with the default values
    of its slope and of its intercept, 0, its comfort temperature is 0 °C whatever the weather is, and its setpoints
    are about 0 °C. And without the limits of the outdoor temperature of a setpoint (since 2026-12-31): with their
    defaults, 0 and 0, the setpoint is always that of 0 °C (21.3 and 14.3 °C with the coefficients of ASHRAE 55). And
    of the offsets of its setpoints with the sign that is not usual, or not given (since 2027-01-01): a heating offset
    of 2.5 for one of -2.5 puts the heating setpoint on the cooling one, and EnergyPlus stops while it sizes the HVAC
    systems, and one of 2 leaves a comfort band of 0.5 K, without a word.

    :param custom_model: ``custom_slope``, ``custom_intercept``, the limits and the offsets (also those of the
        category) of the zones that have it, by zone (that of '' are those of the call, for all the others).
    """
    def in_zones(found: Sequence[Any]) -> str:
        return f' in the zones {list(found)}' if '' not in found else ''

    without = [zone for zone, own in custom_model.items() if not own['custom_slope'] and not own['custom_intercept']]
    if without:
        warnings.warn(f'The custom model (comfort standard {CUSTOM_COMFORT_STANDARD}) has no coefficients'
                      f'{in_zones(without)}: with custom_slope and '
                      f'custom_intercept 0, its comfort temperature is always 0 °C, and its setpoints are about 0 °C. '
                      f'Give custom_slope, custom_intercept, custom_cooling_offset, custom_heating_offset and the '
                      f'limits of the outdoor temperature.', UserWarning, stacklevel=find_stack_level())
    for setpoint in ('cooling', 'heating'):
        names = [f'custom_{setpoint}_{limit}_limit' for limit in ('lower', 'upper')]
        without = [zone for zone, own in custom_model.items()
                   if own['custom_slope'] and all(own[name] == 0 for name in names)]
        if without:
            warnings.warn(f'The custom model (comfort standard {CUSTOM_COMFORT_STANDARD}) has no limits of the outdoor '
                          f'temperature for its {setpoint} setpoint{in_zones(without)}: with {names[0]} and {names[1]} '
                          f'0, their value if they are not given, that setpoint does not follow the outdoor '
                          f'temperature, and is always that of 0 °C. Give both.', UserWarning,
                          stacklevel=find_stack_level())
    unusual: Dict[Tuple[Number, Number], List[Any]] = {}
    for zone, own in custom_model.items():
        values = [own.get(name) for name in _CUSTOM_OFFSET_VARIABLES]
        if None in values or not (own['custom_slope'] or own['custom_intercept']):
            continue
        cooling, heating = (own[f'category_{setpoint}_offset'] + own[f'custom_{setpoint}_offset']
                            for setpoint in ('cooling', 'heating'))
        if cooling < 0 or heating > 0 or cooling == heating:
            unusual.setdefault((cooling, heating), []).append(zone)
    for (cooling, heating), zones in unusual.items():
        warnings.warn(f'The custom model (comfort standard {CUSTOM_COMFORT_STANDARD}) has its cooling setpoint '
                      f'{cooling:+g} K and its heating setpoint {heating:+g} K from its comfort temperature'
                      f'{in_zones(zones)}: custom_cooling_offset is usually above 0, and custom_heating_offset below 0 '
                      f'(they are 0 if they are not given). EnergyPlus stops if the heating setpoint is above the '
                      f'cooling one.', UserWarning, stacklevel=find_stack_level())


#: What the messages of the limits of the custom model that cross each other say in :class:`AddAccis`
_NOT_GIVEN_LIMIT = 'A limit that is not given is 0.'


def _check_drift_arguments(arguments: Dict[str, Any], zone_arguments: Dict[Any, Dict[str, Any]]) -> bool:
    """Check the arguments of the limiter of the drift of the setpoints (:mod:`accim.sim.ems.drift_limiter`), of all
    the zones and of those of ``zone_arguments``; return True if a zone has ``drift_mode``.

    :param arguments: The arguments of the call (``drift_mode``, ``max_drift_rate``...; None is not given).
    :raises ValueError: If they are not valid.
    """
    check_drift_arguments(**arguments)
    found = arguments.get('drift_mode') is not None
    for zone, own in zone_arguments.items():
        given = {name: own[name] for name in DRIFT_ARGUMENTS if name in own}
        if given:
            check_drift_arguments(**given, where=str(zone))
            found = found or given.get('drift_mode') is not None
    return found


def _warn_unused_drift_arguments(arguments: Dict[str, Any], zone_arguments: Dict[Any, Dict[str, Any]]) -> None:
    """Warn if :class:`AddAccis` gets arguments of the limiter of the drift of the setpoints (other than their defaults,
    or in ``zone_arguments``) without ``drift_mode`` in any zone: they are not used, and the output IDFs have no
    limiter (finding A11 of the self-audit of 2026-11-11; ``modify_accis`` raises a ValueError instead, since it keeps
    the arguments of the zones)."""
    given = [name for name in DRIFT_ARGUMENTS[1:] if arguments.get(name) != DRIFT_DEFAULTS[name]]
    given += [f'{name} ({zone})' for zone, own in zone_arguments.items() for name in DRIFT_ARGUMENTS[1:]
              if name in own]
    if given:
        warnings.warn(f'The arguments of the limiter of the drift of the setpoints {given} are not used: no zone has '
                      f'drift_mode, so the output IDFs have no limiter.', UserWarning, stacklevel=find_stack_level())


def _check_hvac_off(value: Any, zone_arguments: Dict[Any, Dict[str, Any]]) -> bool:
    """Check ``hvac_off_with_windows_open`` (:mod:`accim.sim.ems.hvac_off`), that of all the zones (None is not given)
    and those of ``zone_arguments``; return True if one of them is True.

    :raises ValueError: If one is neither True nor False.
    """
    given = [] if value is None else [check_hvac_off(value)]
    given += [check_hvac_off(own[HVAC_OFF_ARGUMENT], where=str(zone)) for zone, own in zone_arguments.items()
              if HVAC_OFF_ARGUMENT in own]
    return any(given)


def _warn_unused_hvac_off(generation: GenerationArguments, zone_arguments: Dict[Any, Dict[str, Any]],
                          argument: str = HVAC_OFF_ARGUMENT) -> None:
    """Warn if :class:`AddAccis` gets ``hvac_off_with_windows_open`` (or ``mixed_mode_control``) and neither the output
    IDFs nor ``zone_arguments`` have HVAC mode 2, the only one in which it acts."""
    if 2 not in generation.hvac_mode and not any(own.get('hvac_mode') == 2 for own in zone_arguments.values()):
        warnings.warn(f'{argument} acts in HVAC mode 2 (mixed mode) only, and the output IDFs have '
                      f'hvac_mode={generation.hvac_mode}: it changes nothing in them.', UserWarning,
                      stacklevel=find_stack_level())


def _warn_unused_opening_factor(given: Mapping[str, Any], by_zone: Mapping[Any, Mapping[str, Any]],
                                used: Mapping[Any, bool]) -> None:
    """Warn of the arguments of the venting opening factor, other than their defaults, that no window uses
    (:func:`accim.sim.generation.uses_opening_factor`; since 2026-12-31, when the automatic opening, which does not use
    them, became the default of mixed mode): those of the call if no zone uses them, since one value for all the zones
    is for those that do, and those of a zone that does not.

    :param given: The arguments of the call (None for those that it does not give).
    :param by_zone: Those of ``zone_arguments``.
    :param used: Whether each zone uses them after the call.
    """
    def other(arguments: Mapping[str, Any]) -> List[str]:
        return [name for name in OPENING_FACTOR_ARGUMENTS
                if arguments.get(name) not in (None, getattr(GenerationArguments, name))]

    names = [] if any(used.values()) else other(given)
    names += [f'{name} ({zone})' for zone, own in by_zone.items() if not used.get(zone) for name in other(own)]
    if names:
        warnings.warn(f'The arguments of the venting opening factor {names} are not used: they are for the windows '
                      f'that open by the difference between the indoor and outdoor temperatures, those of natural '
                      f'ventilation (HVAC mode 1) and those of mixed mode (2) with the ventilation controls 2 and 3. '
                      f'In mixed mode, 0 and 1 open them in full, and {AUTOMATIC_OPENING}, the default, as much as '
                      f'each zone needs.',
                      UserWarning, stacklevel=find_stack_level())


def _zones_with_opening_factor(generation: GenerationArguments,
                               zone_arguments: Mapping[Any, Mapping[str, Any]]) -> Dict[Any, bool]:
    """Whether the windows open with the venting opening factor in some output IDF of :class:`AddAccis`: in the zones
    without arguments of their own (None) and in each of those of ``zone_arguments``."""
    def used(own: Mapping[str, Any]) -> bool:
        modes = generation.hvac_mode if own.get('hvac_mode') is None else [own['hvac_mode']]
        control = own.get('ventilation_control')
        # (natural ventilation has no output IDF with the ventilation controls 2 to 4 of the call)
        return any(uses_opening_factor(mode, value) for mode in modes
                   for value in (generation.ventilation_controls(mode) if control is None else [control])
                   if mode != 1 or value in (0, 1))

    return {None: used({}), **{zone: used(own) for zone, own in zone_arguments.items()}}


def _gets_automatic_opening(generation: GenerationArguments, own: Mapping[str, Any]) -> bool:
    """Whether a zone with some arguments of its own has the automatic opening of its windows in some output IDF of
    :class:`AddAccis`."""
    modes = generation.hvac_mode if own.get('hvac_mode') is None else [own['hvac_mode']]
    control = own.get('ventilation_control')
    return 2 in modes and AUTOMATIC_OPENING in (generation.ventilation_controls(2) if control is None else [control])


def _openings_out_of_proportion(idf, zones: Iterable[str]) -> Dict[str, List[str]]:
    """The openings of the windows of some zones (their names in the EMS objects) with which the automatic opening does
    not settle (:func:`accim.sim.ems.auto_opening.openings_out_of_proportion`), by the zones that have any."""
    zone_of = {f'{window}_VentOpenFact': zone for zone in zones for window in zone_windows(idf, zone)}
    openings: Dict[str, List[str]] = {}
    for actuator, opening in openings_out_of_proportion(idf, zone_of).items():
        openings.setdefault(zone_of[actuator], []).append(opening)
    return openings


def _warn_window_drift_mode(arguments: Dict[str, Any], zone_arguments: Dict[Any, Dict[str, Any]]) -> None:
    """Warn, once, if a zone gets ``drift_mode='window'`` in a call of :class:`AddAccis` or :func:`modify_accis`: an
    experimental mode of the limiter of the drift of the setpoints, which keeps both setpoints around the recent
    temperature of the zone itself (finding A8 of the self-audit of 2026-11-11, decided on 2026-11-12;
    :data:`accim.sim.ems.drift_limiter.WINDOW_WARNING`). ``'rate'`` is the recommended mode.

    :param arguments: The arguments of the limiter of the call (None is not given).
    :param zone_arguments: Those of the zones.
    """
    if arguments.get('drift_mode') == 'window' or any(own.get('drift_mode') == 'window'
                                                      for own in zone_arguments.values()):
        warnings.warn(WINDOW_WARNING, UserWarning, stacklevel=find_stack_level())


def _check_window_widths(arguments: Dict[str, Any], zone_arguments: Dict[Any, Dict[str, Any]],
                         tolerance: Any) -> None:
    """Check the width of the window of the limiter of the drift of the setpoints
    (:func:`accim.sim.ems.drift_limiter.check_window_width`) of all the zones and of those of ``zone_arguments``, with
    their tolerance of the setpoints (that of the zone, or ``tolerance``).

    :raises ValueError: If a window is narrower than twice the tolerance.
    """
    def check(own: Dict[str, Any], where: str = '') -> None:
        values = {**arguments, **{name: own[name] for name in DRIFT_ARGUMENTS if own.get(name) is not None}}
        if values.get('drift_mode') == 'window':
            check_window_width(values.get('delta_heat', DRIFT_DEFAULTS['delta_heat']),
                               values.get('delta_cool', DRIFT_DEFAULTS['delta_cool']),
                               own.get('setpoint_tolerance', tolerance), where=where)

    check({})
    for zone, own in zone_arguments.items():
        check(own, str(zone))


def _check_setpoint_limits(minimum: Any, maximum: Any, zone_arguments: Dict[Any, Dict[str, Any]],
                           tolerance: Optional[Number] = None) -> bool:
    """Check the minimum heating setpoint and the maximum cooling setpoint, of all the zones and of those
    of ``zone_arguments``; return True if a zone has one of them. With ``tolerance`` (the largest tolerance of the
    setpoints of the output IDFs), also that the maximum of each zone is at least twice its tolerance (that of the
    zone in ``zone_arguments``, or ``tolerance``) above its minimum: the thermostats get the minimum plus the tolerance
    and the maximum minus it (finding A19 of the self-audit of 2026-11-11,
    :func:`accim.sim.ems.setpoint_limits.check_setpoint_limits`).

    :raises ValueError: If they are not valid.
    """
    check_setpoint_limits(minimum, maximum, setpoint_tolerance=tolerance)
    found = minimum is not None or maximum is not None
    for zone, arguments in zone_arguments.items():
        own = any(name in arguments for name in _SETPOINT_LIMIT_ARGUMENTS)
        if own or (tolerance is not None and 'setpoint_tolerance' in arguments):
            check_setpoint_limits(
                arguments.get('heating_setpoint_minimum', minimum), arguments.get('cooling_setpoint_maximum', maximum),
                where=str(zone),
                setpoint_tolerance=None if tolerance is None else arguments.get('setpoint_tolerance', tolerance))
        found = found or own
    return found


def _add_hours_below_outputs(idf, frequencies: Iterable[str]) -> None:
    """The Output:Variable objects of the hours below some temperatures (report_hours_below), at the output
    frequencies, for the outputs that do not have them (output_type 'simplified')."""
    names = [o.Name for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']
             if str(o.Name).startswith(HOURS_BELOW_PREFIX)]
    _request_outputs(idf, names, frequencies)


def _request_outputs(idf, names: Iterable[str], frequencies: Iterable[str]) -> None:
    """Add the Output:Variable objects of some outputs at some frequencies that the model does not have."""
    names = list(names)
    requested = {(str(o.Variable_Name).upper(), str(o.Reporting_Frequency).upper())
                 for o in idf.idfobjects['Output:Variable']}
    for frequency in frequencies:
        for name in names:
            if (name.upper(), frequency.upper()) not in requested:
                idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name,
                                 Reporting_Frequency=frequency.capitalize(), Schedule_Name='')


def _check_long_term_discomfort(report_long_term_discomfort: Any, setpoint_type: str) -> bool:
    """Check ``report_long_term_discomfort``: a boolean, and only with ``setpoint_type`` 'temperature'.

    :raises ValueError: If it is not valid.
    """
    if not isinstance(report_long_term_discomfort, bool):
        raise ValueError(f'report_long_term_discomfort must be True or False, not {report_long_term_discomfort!r}.')
    if report_long_term_discomfort and setpoint_type == 'pmv':
        raise ValueError("report_long_term_discomfort needs setpoint_type 'temperature': with 'pmv', the Fanger "
                         "thermostats control the zones, and the range of the long-term discomfort (the setpoints of "
                         "the ACCIS) is not that of the control.")
    return report_long_term_discomfort


def _check_long_term_range(long_term_range: Any, report_long_term_discomfort: bool) -> Any:
    """Check ``long_term_range`` (:func:`accim.sim.ems.long_term_discomfort.long_term_limits`), which needs
    ``report_long_term_discomfort``.

    :raises ValueError: If it is not valid, or it is given without ``report_long_term_discomfort``.
    """
    from accim.sim.ems.long_term_discomfort import long_term_limits

    long_term_limits(long_term_range)
    if long_term_range is not None and not report_long_term_discomfort:
        raise ValueError('long_term_range is the range of the long-term discomfort: it needs '
                         'report_long_term_discomfort=True.')
    return None if long_term_range is None else tuple(long_term_range)


def _path_of_epw(epw: Any) -> str:
    """The absolute path of the weather file of the argument ``epw``.

    :raises ValueError: If it is not the path of a file that exists.
    """
    if not isinstance(epw, (str, os.PathLike)):
        raise ValueError(f'epw must be the path of a weather file (EPW), not {epw!r}.')
    if not os.path.isfile(epw):
        raise ValueError(f'epw must be the path of a weather file (EPW), and there is no file {os.fspath(epw)!r} (the '
                         f'working folder is {os.getcwd()}).')
    return os.path.abspath(epw)


def _check_outdoor_metric(metric: Any, alpha: Any, days: Any, zone_arguments: Dict[Any, Dict[str, Any]],
                          epw: Optional[Union[str, os.PathLike]]) -> Optional[str]:
    """Check the arguments of the outdoor metric of the custom model, of all the zones and of those of
    ``zone_arguments`` (with the warnings of decision D7), and the weather file; return its path.

    :raises ValueError: If an argument is not valid, ``epw`` is not a file, or 'monthly_mean' has no weather file
        (decision D3).
    """
    codes = {check_outdoor_metric_arguments(metric, alpha, days)}
    for zone, arguments in zone_arguments.items():
        if any(name in arguments for name in _OUTDOOR_METRIC_ARGUMENTS):
            codes.add(check_outdoor_metric_arguments(arguments.get('custom_outdoor_metric', metric),
                                                     arguments.get('custom_alpha', alpha),
                                                     arguments.get('custom_days', days), where=str(zone)))
    if epw is not None:
        epw = _path_of_epw(epw)
    elif OUTDOOR_METRICS['monthly_mean'] in codes:
        raise ValueError("custom_outdoor_metric 'monthly_mean' needs the weather file of the simulations (argument "
                         "epw), whose monthly means the EMS programs keep.")
    return epw


# ----------------------------------------------------------------------------------------------------------
# AddAccis: files
# ----------------------------------------------------------------------------------------------------------

class AddAccis:
    """Add the ACCIS to IDF files and write an output IDF for each combination of the arguments.

    The input IDFs are those given in ``idfs`` or, by default, all the IDF files in the working folder (in both cases,
    except those whose names contain '[', the output IDFs, or '_pymod'). The output IDFs are written next to them, with
    names that give their arguments, such as ``Model[CS_INT EN16798[CA_1[CM_3[HM_2[VC_0[VO_0.0[MT_50.0[MW_50.0[AT_0.1[NS_X.idf``.

    Each output IDF only has the EMS code of the comfort standards of its zones (its comfort standard, and those of
    ``zone_arguments``), so its comfort standard can only be changed with :func:`modify_accis`, which adds the code of
    the new one. The lines of the EMS programs are indented inside the blocks IF and WHILE.

    The missing arguments are asked: those of the models if ``script_type``, ``output_type``,
    ``output_frequencies``, ``keep_existing_outputs``, ``setpoint_type`` or (with VRF systems)
    ``supply_air_temp_input_method`` is None, and those of the output IDFs if ``comfort_standard``, ``category``,
    ``comfort_mode`` or (in mixed mode) ``hvac_mode`` is None (and ``ventilation_control`` with them, which has a
    default if it is the only one missing).

    An input IDF can be an output IDF of an earlier call (renamed without its '['), if it is of the same script type
    ('vrf_ac' and 'ex_ac' count as the same): since 2026-12-26 the output IDFs are those of the model without the
    ACCIS, with the arguments of this call only, as this call takes away first the options of the earlier one that
    have EMS code of their own (:func:`accim.sim.ems.previous_accis.remove_options`). What the earlier call changed in
    the HVAC systems stays: the outdoor units of the VRF systems, with a warning if ``vrf_eer``, ``vrf_cop`` or
    ``vrf_availability_schedule`` are others, and the changes of the ``existing_hvac_*`` arguments (``False`` in
    ``existing_hvac_operative_temperature_control`` or ``existing_hvac_radiant_setpoints`` does not undo them, with a
    warning). The IDFs with the ACCIS of another script type, of accim 0.x, 1.0.0 or 1.1.0, or with the setpoints of
    a hook (the SET, comfort standard 24 too, or the ATHB) are left out, with a warning that gives the reason; and so
    are, since 2026-12-29, those with EMS objects of their own whose names they cannot share with the EMS code of the
    output IDFs (:mod:`accim.sim.ems.own_names`), with a warning that names them.

    Since that day too, an input IDF that accim cannot read or work with does not stop the others: it is left out with
    such a warning, and AddAccis stops, with the reasons, only if no input IDF is left. It is one without occupants
    (People objects); with zones or windows whose names the EMS does not take; of an EnergyPlus version that accim does
    not support, that is not installed or that is not that of the other models (eppy reads those of one version in a
    Python session); with lines that eppy misreads or does not read; or whose HVACTemplate objects ExpandObjects does
    not expand. What an argument of the call asks and a model cannot have is an error for all of them, as the zones of
    ``zone_arguments`` that are in no model or a schedule of ``existing_hvac_availability_schedule`` that one has not.

    :param idfs: The IDF files. By default, those in the working folder.
    :param script_type: 'vrf_ac' (a new VRF system in each occupied zone, full air-conditioning), 'vrf_mm' (VRF
        system, mixed mode), 'ex_ac' (the existing HVAC systems, full air-conditioning) or 'ex_mm' (existing HVAC
        systems, mixed mode). In full air-conditioning, the windows keep the control of the model, but are closed on
        the design days (:mod:`accim.sim.ems.design_days`).
    :param supply_air_temp_input_method: 'supply air temperature' or 'temperature difference' (VRF systems only).
    :param output_type: 'standard', 'simplified', 'detailed' or 'custom' (which asks which outputs to keep).
    :param output_frequencies: The reporting frequencies of the outputs: a list of 'timestep', 'hourly', 'daily',
        'monthly' and 'runperiod'.
    :param keep_existing_outputs: True to keep the Output:Variable objects of the models.
    :param make_outputs_dataframe: True to keep a DataFrame with the Output:Variable objects in ``df_outputs``.
    :param outputs_dataframe: A DataFrame like ``df_outputs``, filtered to keep the outputs wanted, which
        replace those of the models.
    :param energyplus_version: '9.1' to '26.2', or 'auto' to read it from the models.
    :param setpoint_type: 'temperature' (or 'temp') for adaptive setpoint temperatures, or 'pmv' for setpoints based
        on the PMV of Fanger.
    :param vrf_availability_schedule: The availability schedule of the VRF systems: the name of a schedule of the
        model (of all of them, with several input IDFs), or 'On 24/7' (the default), which accim adds and is always 1.
        Another name is a ValueError since 2027-01-01 (until then it was written in the output IDFs, and EnergyPlus
        stopped with them).
    :param comfort_standard: The comfort standards (a list): 0 = ESP CTE; 1 = INT EN16798-1; 2 = INT ASHRAE55;
        3 = JPN Rijal; 4 = CHN GBT50785 Cold; 5 = CHN GBT50785 HotMild; 6 = CHN Yang; 7 = IND IMAC C NV;
        8 = IND IMAC C MM; 9 = IND IMAC R 7DRM; 10 = IND IMAC R 30DRM; 11 = IND Dhaka; 12 = ROU Udrea;
        13 = AUS Williamson; 14 = AUS DeDear; 15 = BRA Rupp NV; 16 = BRA Rupp AC; 17 = MEX Oropeza Arid;
        18 = MEX Oropeza DryTropic; 19 = MEX Oropeza Temperate; 20 = MEX Oropeza HumTropic;
        21 = CHL Perez-Fargallo; 22 = INT ISO7730; 23 = JPN Aqilah2025; 24 = INT Sun2026 SET; 99 = CUSTOM; and those
        of the comfort standards defined by their data of the registry (100 or more, :mod:`accim.sim.standards`). The
        setpoints of INT Sun2026 SET (the causal SET model of Sun, Brager & Schiavon, 2026; since 2026-12-10) are not
        those of an adaptive model: they are the operative temperatures whose standard effective temperature (SET) is
        that of its comfort mode, which a hook of the backend of the Python API of EnergyPlus calculates in each
        timestep with the conditions of each zone and the schedules of its People objects (``run_ep(backend='api')``
        makes it from the arguments that the output IDF keeps), or which a feedback of the EMS follows with the SET of
        the Pierce model of EnergyPlus (the EMS backend). Its output IDFs are the model with the ACCIS prepared by
        :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` with ``ems_fallback=True``, with ``tsv_limit``,
        ``set_offset``, ``ems_relaxation`` and ``ems_slope``, in all its zones (``zone_arguments`` cannot give them
        another comfort standard, category or comfort mode, nor give this comfort standard to the zones of the other
        output IDFs); the zones have neither a comfort temperature nor applicability limits, as those of the static
        setpoints, and their static setpoints (``static_heating_setpoint`` and ``static_cooling_setpoint``) in the
        timesteps in which neither the hook nor the feedback gives the setpoints (the first one of each environment,
        and those with an activity level of 0). The People objects of the input IDFs need the activity level, work
        efficiency, clothing insulation and air velocity schedules, which are checked before any output IDF is
        written. Only with ``setpoint_type`` 'temperature'; the prompts do not offer it. Each comfort standard reads the
        mean outdoor temperature of its standard or paper. 1, 3 and 23, the exponential running mean with α = 0.8 (the
        RMOT of EnergyPlus; 3 and 23, that of EN 16798-1 with ``epw``), which is not right in EnergyPlus 9.5 and before
        (:mod:`accim.sim.ems.running_mean`; a warning says it). 2, 7, 8, 10 and 12, the mean of the 30 previous
        days of EnergyPlus (PMOT), and so do 11 and 17 to 20, whose papers do not define a mean. And the others, one
        that the EMS calculates (their zones get the EMS code of the outdoor metric, which begins with the values of
        ``epw``, or with PMOT without it, with a warning): 4, 5, 6 and 21, the weighted mean of the 7 previous days of
        EN 16798-1 ('rmot_7day'); 9, the arithmetic mean of those days ('ndrm' with 7 days); 13, the running mean with
        α = 0.65; and 14, 15 and 16, with α = 0.6 ('rmot_alpha'). Before accim 1.2.0, 3 to 6, 9, 13 to 16 and 21 read
        PMOT, and the setpoints of 10 read RMOT: their results differ from those of accim 1.1.0.
    :param category: The categories (a list): 1, 2 or 3 (CAT I, II, III), or 80, 85 or 90 (% of acceptability). Those
        of INT Sun2026 SET (24), 80 and 90, both give the band of TSV of the paper, ±0.5 (``tsv_limit`` gives another).
    :param category_cooling_offset: An offset summed to the cooling setpoint offset of the category.
    :param category_heating_offset: An offset summed to the heating setpoint offset of the category.
    :param comfort_mode: The comfort modes (a list): 0 or 0.X = static; 1 or 1.X = adaptive when applicable,
        otherwise the local static model; 2 = adaptive when applicable, otherwise the international static
        model; 3 = adaptive when applicable, otherwise the adaptive setpoints extended horizontally. Those of INT
        Sun2026 SET (24) are others: 1 = 'SET band', the setpoints whose SET is that of the limits of the band of TSV
        (19.1 and 28.2 °C of SET with ±0.5); 2 = 'SET neutral +/- offset', those whose SET is the neutral SET (23.6 °C)
        ∓ ``set_offset``, without which comfort mode 2 gives no output IDF (a warning).
    :param setpoint_accuracy: The accuracy of the setpoints, greater than 0 and 10000000 at most: 2 rounds them to every
        half degree, 10 to the first decimal...
    :param custom_cooling_upper_limit: Custom model (comfort_standard 99): upper applicability limit of the cooling
        setpoint (of the running mean outdoor temperature). Not below the lower one (a ValueError since 2026-12-31, but
        with ``custom_slope`` 0, with which the limits do not change the setpoint). The setpoint follows the outdoor
        temperature from one limit to the other, so give both: with their defaults, 0 and 0, it is constant (a warning).
    :param custom_cooling_lower_limit: Custom model: lower applicability limit of the cooling setpoint.
    :param custom_heating_upper_limit: Custom model: upper applicability limit of the heating setpoint (as that of the
        cooling one).
    :param custom_heating_lower_limit: Custom model: lower applicability limit of the heating setpoint.
    :param custom_slope: Custom model: slope m of the comfort temperature (m * running mean outdoor temperature + n).
    :param custom_intercept: Custom model: intercept n of the comfort temperature.
    :param custom_cooling_offset: Custom model: offset of the cooling setpoint from the comfort temperature (positive).
    :param custom_heating_offset: Custom model: offset of the heating setpoint from the comfort temperature (negative).
    :param cooling_season_start: The start of the cooling season (a date 'dd/mm' or a day of the year), used by
        some static models and by the conditions 'cooling_season' and 'heating_season' of ``custom_regimes``.
    :param cooling_season_end: The end of the cooling season.
    :param hvac_mode: The HVAC modes (a list): 0 = fully air-conditioned; 1 = naturally ventilated; 2 = mixed mode.
    :param ventilation_control: The ventilation controls (a list). With HVAC mode 1: 0 = ventilates above the comfort
        temperature; 1 = above the upper comfort limit. With HVAC mode 2: 0 = above the comfort temperature,
        opening the windows fully; 1 = above the lower comfort limit, opening them fully; 2 and 3 = like 0 and 1,
        with the customised venting opening factor; 4 = like 0, with the automatic opening (since 2026-12-28,
        :mod:`accim.sim.ems.auto_opening`): in every timestep the EMS calculates, from the balance of the air of the
        zone, how much its windows have to open to hold it at the comfort temperature, so they do not cool it too much.
        It has no parameters, and works with both modes of ``mixed_mode_control``. It does not settle with the openings
        of the AirflowNetwork whose area is far from being in proportion to their opening factor
        (:func:`accim.sim.ems.auto_opening.openings_out_of_proportion`): a warning names them (since 2026-12-31). None
        (the default, since 2026-12-31; before, it was asked) for that of each HVAC mode: 0 with natural ventilation,
        and 4 in mixed mode.
    :param opening_factor_max_temp_diff: The maximum temperature difference (indoor minus outdoor) of the venting
        opening factor (greater than ``opening_factor_min_temp_diff``). This argument and the next two are for the
        windows that open by that difference: those of natural ventilation, and those of mixed mode with the ventilation
        controls 2 and 3. A warning says it if no window uses them (since 2026-12-31).
    :param opening_factor_min_temp_diff: The minimum temperature difference of the venting opening factor.
    :param min_opening_factor: The venting opening factor from the maximum temperature difference up (between 0 and
        1): in HVAC mode 1, and with the ventilation controls 2 and 3 in HVAC mode 2, the opening factor goes from 1,
        below the minimum temperature difference, to this value, above the maximum one.
    :param ventilation_setpoint_offset: The offsets of the ventilation setpoint temperature (a list).
    :param min_outdoor_temp_offset: The offsets of the minimum outdoor temperature for ventilation (a list).
    :param max_wind_speed: The maximum wind speeds for ventilation (a list).
    :param setpoint_tolerance_start: The first tolerance of the setpoints.
    :param setpoint_tolerance_end: The last tolerance of the setpoints.
    :param setpoint_tolerance_step: The step between tolerances.
    :param name_suffix: A suffix for the names of the output IDFs.
    :param verbose: True to print the process.
    :param confirm: True to write the output IDFs without asking; False to print their list and the estimated size of
        their results without writing them; None to ask.
    :param vrf_eer: The energy efficiency ratio of the VRF systems.
    :param vrf_cop: The coefficient of performance of the VRF systems.
    :param add_building_averages: True to add the building averages of the hours of each zone and of some outputs.
    :param debug_ems: True to make EnergyPlus write the EDD file of the EMS.
    :param hvac_zone_map: Deprecated since accim 1.0.0, without effect: 'ex_mm' reads whether the HVAC system of
        each zone is on from the load that its thermostat asks for, so it no longer needs the zone of each existing
        HVAC object.
    :param zone_arguments: The arguments of some zones, which are the same in all the output IDFs:
        ``{zone: {argument: value}}``, for instance ``{'Block1:Zone1': {'comfort_standard': 2, 'category': 80,
        'comfort_mode': 3}}``. The zones are the occupied zones, given by their names (or '<space> <people>', as in
        the dictionaries of :func:`accim.sim.apmv.apply_apmv_setpoints`); the arguments are those of
        :func:`modify_accis`, with one value each (the tolerance of the setpoints is ``setpoint_tolerance``). The other
        arguments of these zones, and the arguments of the other zones, are those of each output IDF, whose name
        does not change. Each zone needs a valid combination of comfort standard, category and comfort mode, and
        the HVAC mode and ventilation control of mixed mode only with 'vrf_mm' and 'ex_mm'. Only with temperature
        control (``setpoint_type`` 'temperature').
    :param existing_hvac_operative_temperature_control: With the existing HVAC systems ('ex_ac' and 'ex_mm') and
        ``setpoint_type`` 'temperature': True (the default) to make the thermostat of each occupied zone control the
        operative temperature of the zone between its setpoints at all times, as the thermostats of the VRF systems: it
        gets a ThermostatSetpoint:DualSetpoint object of its own with the setpoint schedules of the zone, a control
        type schedule that always selects it, and a ZoneControl:Thermostat:OperativeTemperature object (radiative
        fraction 0.5, and 0 on the design days, so that the sizing does not change) if it has none. False keeps the
        thermostats of the model, which control the air temperature, and gives the setpoints only to the setpoint
        object of the first control of each thermostat, as accim 0.x did.
    :param existing_hvac_availability_schedule: With the existing HVAC systems, the name of a schedule of the model,
        or 'On 24/7' (always 1, added if the model does not have it), that becomes the availability schedule of the
        HVAC objects that heat or cool the zones (zone equipment, air terminals, unitary systems, fans, coils...) and
        replaces the availability managers of their air and plant loops, so that, with 'On 24/7', they are always
        available. None (the default) keeps their availability, and warns if it can switch them off, since they
        cannot keep the zones between the setpoints while they are off.
    :param existing_hvac_widen_outdoor_temperature_limits: With the existing HVAC systems, True to widen the outdoor
        temperature limits of their HVAC objects (the outdoor temperatures outside which the compressors of their DX
        coils and VRF systems, or their supplemental heaters, do not work: the VRF systems do not cool above 43 °C
        and do not heat above 16 °C by default in EnergyPlus, for instance) to those of the VRF systems of accim, -20
        and 80 °C (or the bounds of the IDD, if they are narrower). False (the default) keeps them, and warns if they
        are narrower.
    :param existing_hvac_ideal_loads_backup: With the existing HVAC systems, True to add to each occupied zone a
        backup ideal loads air system ('<zone> ACCIS Backup Ideal Loads'), the last equipment of the zone, which
        supplies the load to the setpoints that the existing HVAC system does not meet, whatever its type and the
        reason (capacity, controls, operating limits, availability, no equipment that cools or heats...), so that the
        operative temperature stays between the setpoints. Its energy is reported apart, as district heating and
        cooling and in the outputs 'Zone Ideal Loads Zone Sensible Heating Rate' and 'Zone Ideal Loads Zone Sensible
        Cooling Rate'. In mixed mode, the windows of a zone with a backup close at its cooling setpoint also if its
        other equipment cannot cool it (see ``mixed_mode_control``). False (the default) adds nothing.
    :param existing_hvac_radiant_setpoints: With the existing HVAC systems and ``setpoint_type`` 'temperature': True
        (the default) to make their radiant systems (``ZoneHVAC:LowTemperatureRadiant:*``,
        ``ZoneHVAC:HighTemperatureRadiant``),
        ventilated slabs and cooling panels, which heat or cool with setpoint schedules of their own, not with the
        thermostats, follow the setpoints of their zones: they get the setpoint schedules of their zones in their
        heating and cooling setpoint fields (both the high and the low control temperatures of the constant flow
        radiant systems and the ventilated slabs, which then work at full output beyond the setpoints) and the
        operative temperature as their control temperature (the cooling panels in zones with a thermostat get the
        control type ZoneTotalLoad, so that they follow the thermostat); a design object that several zones share is
        copied for each zone. False keeps them as in the model, with a warning.
    :param custom_outdoor_metric: Custom model: the outdoor temperature of reference of its comfort temperature
        (m * metric + n), setpoints and applicability (:data:`accim.sim.ems.outdoor_metric.OUTDOOR_METRICS`): 'pmot'
        (the default, as before accim 1.2.0), the running mean of ASHRAE 55 that EnergyPlus calculates; 'rmot', that
        of CEN 15251 of EnergyPlus; 'rmot_alpha', the running mean of EN 16798-1:2019, formula (B.1), with
        ``custom_alpha``; 'rmot_7day', its approximate formula (B.2); 'daily_mean', the daily mean of the previous day;
        'ndrm', the arithmetic mean of the daily means of the ``custom_days`` previous days (ASHRAE 55-2020,
        5.4.2.1); 'monthly_mean', the monthly mean of the weather file ``epw``; 'te_ref_nl', the reference
        temperature of the Dutch ATG (van der Linden et al., 2006), whose T0, the mean of the maximum and minimum of
        the day itself, is that of the weather file ``epw`` (a Schedule:File object whose CSV file is written in the
        folder of the output IDFs), or that of the previous day without it. The EMS calculates them from the outdoor
        dry-bulb temperature (:mod:`accim.sim.ems.outdoor_metric`); with a metric other than 'pmot', the output IDFs
        of the custom model have these EMS programs, and the outputs ``Tout_metric`` and ``Tout_metric_<zone>``.
    :param custom_alpha: Custom model, 'rmot_alpha': the alpha of the running mean, between 0 and 1 (EN 16798-1
        recommends 0.8); outside 0.6 to 0.9 (ASHRAE 55-2020, 5.4.2.1) it warns.
    :param custom_days: Custom model, 'ndrm': the number of previous days (30 by default); outside 7 to 30 (ASHRAE
        55-2020, 5.4.2.1) it warns.
    :param epw: The weather file (EPW) of the simulations, with which the outdoor metrics of the custom model that the
        EMS calculates (and those of the comfort standards 4, 5, 6, 9, 13 to 16 and 21) begin on the first day of the
        first RunPeriod of the model (the running means of the previous days,
        as :func:`accim.sim.preview.outdoor_metrics` calculates them), and whose monthly means 'monthly_mean' needs.
        Without it, and in the run periods that begin on other days, they begin with the running mean of ASHRAE 55 of
        EnergyPlus, with a warning. With it, JPN Rijal and
        JPN Aqilah 2025 (comfort standards 3 and 23) use the running mean of EN 16798-1:2019 (B.1) with α = 0.8 that the
        EMS calculates from it ('rmot_alpha', as the comfort standard of the sample file
        ``accim/sample_files/comfort_standards/jpn_aqilah2025_fr.yaml``) instead of the RMOT of EnergyPlus, whose
        first value in a run period is lower (equation 19.82 of the Engineering Reference is not divided by 1 − α⁷,
        about 21 % below the running mean, a difference that decays by α each day); without it, they read the RMOT of
        EnergyPlus, with a warning (finding B4-1 of the review of accim 1.2.0). Since 2027-01-01, a warning
        (:class:`accim.sim.design_days.DesignDaysWarning`) names the models whose design days are much milder than this
        weather file, for which their HVAC systems may be too small.
    :param heating_setpoint_minimum: The minimum heating setpoint (°C), or None (the default) for none: in every
        comfort standard and comfort mode, the heating setpoint is not lower (the input ``AHSTmin`` of each zone,
        see :mod:`accim.sim.ems.setpoint_limits`); EN 16798-1:2019 (B.2.2) applies in winter the minimums of its Table
        B.2 (:data:`accim.constants.EN16798_TABLE_B2`). Also for each zone in ``zone_arguments``. Only with
        ``setpoint_type`` 'temperature' (the setpoints based on the PMV have none). It is a limit of the comfort band:
        the setpoints without the tolerance (those of the hour counters) are not lower than it (finding B5-1 of the
        review of accim 1.2.0), and the thermostats get it with the tolerance of the setpoints, the minimum plus the
        tolerance, as every other setpoint of the ACCIS (finding A19 of the self-audit of 2026-11-11). The setpoints
        are bounded before their rounding.
    :param cooling_setpoint_maximum: The maximum cooling setpoint (°C), or None (the default) for none: the
        cooling setpoint is not higher (the input ``ACSTmax``), as the maximums of Table B.2 of EN 16798-1: that
        without the tolerance is not higher than the maximum, and that of the thermostats, than the maximum minus the
        tolerance. A setpoint bounded by the maximum or the minimum is exactly that value (not one step of
        ``setpoint_accuracy`` beyond it, as the strict rounding would give: finding B5-2). In mixed mode, where the
        comfort temperature, above which the windows open, is not between the setpoints that the minimum or the maximum
        bound, they open above the middle of both (since 2027-01-01), or 2.5 °C above the heating setpoint in the hours
        without cooling of comfort mode 1 of INT EN16798 and INT ASHRAE55. The maximum must be higher than the minimum,
        by at least twice the largest tolerance of the setpoints of the output IDFs, and by more than that with decimals
        whose sums are not exact in binary, such as those of 20 and 20.2 °C with 0.1 K (otherwise the setpoints of the
        thermostats on both would cross: a ValueError). With the weather file of the simulations (``epw``), a warning
        tells of the zones whose minimum, as the thermostat gets it, is at or above the cooling setpoint of their
        comfort model, or whose maximum is at or below its heating setpoint, in some timestep of the run period
        of the model, since the heating setpoint is then at or above the cooling setpoint
        (:func:`accim.sim.ems.setpoint_limits.warn_crossed_setpoint_limits`, with the setpoints of
        :func:`accim.sim.preview.compute_setpoints`); with it or without it, the warning also tells of those that cross
        on the design days with which EnergyPlus sizes the HVAC systems or that it simulates, and in the warm-up days of
        the run period.
    :param report_hours_below: A list of temperatures (°C), such as ``[18, 17, 16]``, or None (or an empty list) for
        none: the output IDFs report the occupied hours of each zone with the operative temperature below each of
        them, ``HoursBelow_<T>_<zone>`` (``HoursBelow_18_<zone>``, and ``HoursBelow_17p5_<zone>`` for 17.5), with
        every ``output_type`` but 'custom', which keeps the outputs chosen.
    :param custom_regimes: Custom model: a list of regimes (:class:`accim.sim.arguments.CustomRegime`), each one with
        the coefficients of the custom model (slope, intercept, offsets and applicability limits) and the condition
        under which they apply: 'always' (only the last regime), 'cooling_season', 'heating_season', 'hvac_off' and
        'hvac_on' (these two, in mixed mode only), ``('metric_below', x)``, ``('metric_above', x)`` or
        ``('metric_between', (x1, x2))`` (the outdoor metric of the custom model). In each timestep, the first regime
        whose condition holds applies (the order of the list is the priority); if none holds, the scalar arguments
        (``custom_slope``...) apply. None (the default) for none: the custom model has the scalar arguments only, as
        before accim 1.2.0. The zones of the custom model get the program SelectCustomRegime_<zone> and the output
        ``CustomRegime_<zone>``, the number of the regime of each timestep (0 for the scalar arguments); see
        :mod:`accim.sim.ems.custom_regimes`. It needs ``comfort_standard`` 99 (in the output IDFs or in
        ``zone_arguments``) and ``setpoint_type`` 'temperature'. The zones of the comfort standards of the registry
        with regimes (the key ``regimes`` of their YAML files, :mod:`accim.sim.standards`) get those of their comfort
        standard, with the same program, whatever this argument.
    :param report_long_term_discomfort: True to report the long-term thermal discomfort of the occupied hours of each
        zone and of the building, Methods A and B of CEN/TR 16798-2:2019, Annex D, with the range between the setpoints
        without the tolerance of the ACCIS (:mod:`accim.sim.ems.long_term_discomfort`): the outputs ``Hours Above Upper
        Limit_<zone>``, ``Hours Below Lower Limit_<zone>`` (in hours), ``Degree Hours Above Upper Limit_<zone>`` and
        ``Degree Hours Below Lower Limit_<zone>`` (in degree hours, Kh), and their sums ``..._Building``, with every
        ``output_type`` but 'custom', which keeps the outputs chosen. The parametric and optimisation module reads them
        as objectives and constraints (:mod:`accim.parametric_and_optimisation.objectives`). False (the default) for
        none, as before accim 1.2.0. It needs ``setpoint_type`` 'temperature'.
    :param long_term_range: With ``report_long_term_discomfort``, the range of the long-term discomfort: None (the
        default) for the setpoints without the tolerance of the ACCIS (how well the control keeps its own band), or
        ``('en16798', category)`` (1 to 4) or ``('en16798', category, building_type)`` ('residential' or 'office',
        needed in categories III and IV) for the constant limits of EN 16798-1:2019, Table B.2, the minimum for heating
        and the maximum for cooling of the category (20.0 and 26.0 °C in category II), so that models with different
        comfort standards are compared with the same range (finding C2-1 of the review of accim 1.2.0;
        :func:`accim.sim.ems.long_term_discomfort.long_term_limits`). That constant range counts as comfortable the
        summer hours that are too cold and the winter hours that are too warm within it; ``('en16798_seasonal',
        category, building_type)`` (the building type is needed in categories I to III) takes instead the ranges of
        the heating and cooling seasons of its Table B.5 (20.0 to 24.0 and 23.0 to 26.0 °C in the offices of category
        II), by the running mean outdoor temperature of each timestep (below 10 °C, the heating season; above 15 °C,
        the cooling season; between them, the lower limit of the first one and the upper limit of the second one:
        finding A15 of the self-audit of 2026-11-11, :mod:`accim.sim.ems.long_term_discomfort`).
    :param static_heating_setpoint: The static heating setpoint (°C) of the comfort standards whose standard does not
        give it, in comfort mode 0 and out of the applicability limits in comfort mode 1: JPN Aqilah 2025 (comfort
        standard 23), whose paper gives no static setpoints (decision D2 of the brief of 1.2.0); 20.0 by default. Also
        that of the zones of INT Sun2026 SET (24) in the timesteps in which neither its hook nor the feedback of the
        EMS gives the setpoints (since 2026-12-10). The other comfort standards ignore it (they have the static
        setpoints of their standards). Their zones have it as the input ``StaticAHST``
        (:mod:`accim.sim.ems.static_setpoints`). Also for each zone in ``zone_arguments``.
    :param static_cooling_setpoint: The static cooling setpoint (°C) of the same comfort standards (the input
        ``StaticACST``); 28.0 by default. It must be above ``static_heating_setpoint`` by more than twice the largest
        tolerance of the setpoints of the output IDFs: otherwise the setpoints of the thermostats cross and EnergyPlus
        stops (a ValueError, since 2027-01-01;
        :func:`accim.sim.ems.static_setpoints.check_thermostat_setpoints`).
    :param drift_mode: The limiter of the drift of the setpoints by the indoor thermal history (task F2 of block F,
        after Parkinson, de Dear & Brager, 2020; see :mod:`accim.sim.ems.drift_limiter`): None (the default) for none,
        and the output IDFs are those without it; 'rate', the setpoints of each day within ``max_drift_rate`` of the
        mean of those applied in the occupied timesteps of the last day with occupants (the first occupied day without
        limit); 'window', the setpoints within
        [T_rm_in − ``delta_heat``, T_rm_in + ``delta_cool``], with T_rm_in the exponentially weighted daily running
        mean of the operative temperature of the zone in its occupied hours (``alpha_indoor``), inactive until one
        full occupied day unless ``initial_T_rm_in`` is given. It limits the setpoints of any comfort standard (and
        those of a hook of the API backend), before the minimum and maximum of the setpoints; the zones get the
        program ApplyDriftLimiter_<zone> and the outputs ``T_rm_in_<zone>``, ``DriftTargetAHST_<zone>``,
        ``DriftTargetACST_<zone>``, ``DriftAppliedAHST_<zone>``, ``DriftAppliedACST_<zone>`` and
        ``DriftLimitedHours_<zone>``; and in mixed mode ApplyLimitsVST_<zone>, with which their windows open above the
        middle of both setpoints where the comfort temperature is not between them, as in the zones with a minimum or a
        maximum (since 2027-01-01). Also for each zone in ``zone_arguments``. Only with ``setpoint_type``
        'temperature'. 'rate' is the recommended mode; 'window' is an experimental one, with a warning (finding A8 of
        the self-audit of 2026-11-11): it keeps both setpoints within ``delta_heat`` and ``delta_cool`` of the recent
        temperature of the zone itself, so the heating or the cooling run to keep the zone there, with much more
        energy than the comfort standard alone (:mod:`accim.sim.ems.drift_limiter`).
    :param max_drift_rate: 'rate': the largest change of the setpoints from one day to the next (K/day), greater than
        0; 0.5 by default.
    :param alpha_indoor: 'window': the weight of the running mean of the day before, from 0 to 1 (1 excluded); 0.8 by
        default, as the running mean of EN 16798-1.
    :param delta_cool: 'window': the largest distance of the setpoints above T_rm_in (K); 1.0 by default.
    :param delta_heat: 'window': the largest distance of the setpoints below T_rm_in (K); 1.0 by default.
    :param initial_T_rm_in: 'window': the first T_rm_in (°C), with which the limiter is active from the first day;
        None (the default) to start it with the mean of the first occupied day.
    :param idf_writer: How eppy writes the output IDFs (since accim 1.2.0): 'eppy_units_table' (the default), with
        the units of the fields read from a table, which with eppy 0.6 writes the same files in a fraction of the
        time (:func:`units_from_table`), or 'eppy', eppy as it is.
    :param tsv_limit: INT Sun2026 SET (comfort standard 24, since 2026-12-10): the half-width of its band of TSV, that
        of the setpoints of comfort mode 1 and of the hours within the band that both comfort modes report; None (the
        default) for that of the paper, 0.5; 0.7 and 1.0 are a linear extrapolation of the model, with a warning
        (:func:`accim.sim.comfort_hooks.sun2026_set_setpoints`). The other comfort standards do not use it, nor the
        three arguments that follow (a warning if none of the output IDFs does).
    :param set_offset: INT Sun2026 SET, comfort mode 2: the offset of the setpoints from the neutral SET of 23.6 °C (K
        of SET, greater than 0). It has no default: without it, comfort mode 2 gives no output IDF. The output IDFs of
        comfort mode 1 do not use it.
    :param ems_relaxation: INT Sun2026 SET: the fraction of the way to its estimate that each setpoint of the feedback
        of the EMS goes in each timestep, greater than 0 and not greater than 1; None (the default) for 0.5
        (:mod:`accim.sim.ems.set_feedback`).
    :param ems_slope: INT Sun2026 SET: the growth of the SET per K of operative temperature with which the feedback of
        the EMS estimates the setpoints (K/K), greater than 0; None (the default) for 1.0.
    :param mixed_mode_control: Mixed mode (HVAC mode 2 of the script types 'vrf_mm' and 'ex_mm'): what decides when the
        windows of a zone take over from its HVAC system (:mod:`accim.sim.ems.mixed_mode_control`). Also for each zone
        in ``zone_arguments``:

        - 'default': as always. The windows open only if the HVAC system neither heated nor cooled in the previous
          timestep, so they stay closed while the coil holds the zone at its cooling setpoint.
        - 'rule': the temperatures of the zone and of the outdoor air are compared in every timestep to know whether
          the zone would stay within its setpoints with the windows open (:mod:`accim.sim.ems.window_rule`). It has no
          parameters, and the HVAC system of a zone neither heats nor cools while its windows are open. It acts through
          the setpoint temperatures of the zone, so it is a ValueError with ``setpoint_type='pmv'`` and in the zones
          that keep a thermal comfort (Fanger) thermostat once the ACCIS is added, which does not follow them
          (:mod:`accim.sim.ems.thermal_comfort_zones`).

        In the zones that the existing HVAC systems ('ex_mm') cannot cool, with radiators only for instance
        (:func:`accim.sim.hvac.existing.zones_without_cooling`), the windows also open above the cooling setpoint while
        the outdoor air is cooler than the zone, in both modes, and only the heating counts as the HVAC system on.
    :param hvac_off_with_windows_open: Mixed mode (HVAC mode 2 of the script types 'vrf_mm' and 'ex_mm'): True for
        neither heating nor cooling in a zone while its windows are open (:mod:`accim.sim.ems.hvac_off`): in those
        timesteps its thermostat has the setpoints of a zone without occupants, 100 °C for cooling and -100 °C for
        heating. False (the default) for the output IDFs without it, whose thermostats keep, while the windows are open,
        the setpoints of the last timestep with them closed, so that a coil can heat or cool with the windows open (they
        close in the next timestep). It does not change when the windows open. It is of
        ``mixed_mode_control='default'``: 'rule' has it always. In cold weather a zone can go below its heating
        setpoint before its windows close, which the heating prevented in part: ``min_outdoor_temp_offset`` and
        ``min_opening_factor`` limit it. Also for each zone in ``zone_arguments``. As ``mixed_mode_control``, a
        ValueError with ``setpoint_type='pmv'`` and in the zones that keep a thermal comfort (Fanger) thermostat once
        the ACCIS is added.
    :ivar arguments: The arguments, after asking the missing ones (``ventilation_control`` is None if it was not given:
        the default of each HVAC mode, :data:`accim.sim.generation.DEFAULT_VENTILATION_CONTROLS`).
    :ivar input_idfs: The input IDFs, {'input IDF name': IDF object}.
    :ivar occupied_zones: The occupied zones of each input IDF, as in the EMS objects.
    :ivar occupied_zones_original_name: The occupied zones of each input IDF.
    :ivar windows_and_doors: The windows and doors that open in each input IDF, as in the EMS objects (mixed mode).
    :ivar windows_and_doors_original_name: The windows and doors that open in each input IDF (mixed mode).
    :ivar zone_arguments: The arguments of the zones of ``zone_arguments`` in each input IDF, by the names of the
        zones in the EMS objects: ``{input IDF name: {zone: {argument: value}}}``.
    :ivar output_idfs: The output IDFs, {'output IDF file name': IDF object} (each one is read when it is used;
        ``output_idfs.paths`` has their paths).
    :ivar df_outputs: The DataFrame of Output:Variable objects (argument ``make_outputs_dataframe``).
    :ivar results_size: The size of the results of the simulations of the output IDFs, estimated from their outputs
        without simulating them (:func:`accim.sim.results_size.estimate_simulation_size`), which AddAccis prints
        before writing the output IDFs, so that other outputs can be chosen: a row for the output IDFs of an input IDF
        whose results have the same size ('idf', the input IDF; 'output_idfs', their number; 'from_idf', the first of
        them), with the size of each file of a simulation of one of them in MB ('eso_mb', 'csv_mb', 'mtr_mb',
        'meter_csv_mb', 'sql_mb', 'other_mb'), that of the whole simulation ('simulation_mb'), that of the files that
        :func:`accim.run.remove_files` keeps ('kept_mb'), the memory to read the values of its CSV file
        ('csv_memory_mb') and the size of the simulations of all of them with one EPW ('total_mb', 'total_kept_mb').
        :func:`accim.run.estimate_results_size` estimates or measures the size of the results of the output IDFs and
        EPWs of a folder. Since 2026-12-29, the estimate counts the outputs that some output IDFs have besides those of
        the others, those of the outdoor metric of their comfort standard, the regimes, the limiter of the drift, the
        mixed mode controls and the hook of comfort standard 24 (INT Sun2026 SET), so an input IDF can have several
        rows.
    """

    # heating_setpoint_floor and cooling_setpoint_ceiling, the names of the development of 1.2.0
    @accepts_legacy_kwargs(DEPRECATED_ARGUMENT_NAMES, version='1.2.0')
    def __init__(
        self,
        idfs: Optional[Sequence[Union[str, os.PathLike]]] = None,
        script_type: Optional[str] = None,
        supply_air_temp_input_method: Optional[str] = None,
        output_type: Optional[str] = None,
        output_frequencies: Optional[Sequence[str]] = None,
        keep_existing_outputs: Optional[bool] = None,
        make_outputs_dataframe: Optional[bool] = None,
        outputs_dataframe: Optional[pd.DataFrame] = None,
        energyplus_version: str = 'auto',
        setpoint_type: Optional[str] = None,
        vrf_availability_schedule: str = 'On 24/7',
        comfort_standard: Optional[Sequence[int]] = None,
        category: Optional[Sequence[Number]] = None,
        category_cooling_offset: Number = 0,
        category_heating_offset: Number = 0,
        comfort_mode: Optional[Sequence[Number]] = None,
        setpoint_accuracy: Number = 10000,
        custom_cooling_upper_limit: Number = 0,
        custom_cooling_lower_limit: Number = 0,
        custom_heating_upper_limit: Number = 0,
        custom_heating_lower_limit: Number = 0,
        custom_slope: Number = 0,
        custom_intercept: Number = 0,
        custom_cooling_offset: Number = 0,
        custom_heating_offset: Number = 0,
        cooling_season_start: Union[int, str] = 121,
        cooling_season_end: Union[int, str] = 274,
        hvac_mode: Optional[Sequence[int]] = None,
        ventilation_control: Optional[Sequence[int]] = None,
        opening_factor_max_temp_diff: Number = 6,
        opening_factor_min_temp_diff: Number = 1,
        min_opening_factor: Number = 0.25,
        ventilation_setpoint_offset: Sequence[Number] = (0,),
        min_outdoor_temp_offset: Sequence[Number] = (50,),
        max_wind_speed: Sequence[Number] = (50,),
        setpoint_tolerance_start: Number = 0.1,
        setpoint_tolerance_end: Number = 0.1,
        setpoint_tolerance_step: Number = 0.1,
        name_suffix: str = '',
        verbose: bool = True,
        confirm: Optional[bool] = None,
        vrf_eer: Number = 2,
        vrf_cop: Number = 2.1,
        add_building_averages: bool = False,
        debug_ems: bool = False,
        hvac_zone_map: Optional[Dict[str, str]] = None,
        zone_arguments: Optional[Dict[str, Dict[str, Any]]] = None,
        existing_hvac_operative_temperature_control: bool = True,
        existing_hvac_availability_schedule: Optional[str] = None,
        existing_hvac_widen_outdoor_temperature_limits: bool = False,
        existing_hvac_ideal_loads_backup: bool = False,
        existing_hvac_radiant_setpoints: bool = True,
        custom_outdoor_metric: Union[str, int] = 'pmot',
        custom_alpha: Number = 0.8,
        custom_days: int = 30,
        epw: Optional[Union[str, os.PathLike]] = None,
        heating_setpoint_minimum: Optional[Number] = None,
        cooling_setpoint_maximum: Optional[Number] = None,
        report_hours_below: Optional[Sequence[Number]] = None,
        custom_regimes: Optional[Sequence[CustomRegime]] = None,
        report_long_term_discomfort: bool = False,
        long_term_range: Optional[Sequence[Any]] = None,
        static_heating_setpoint: Number = STATIC_SETPOINT_DEFAULTS[0],
        static_cooling_setpoint: Number = STATIC_SETPOINT_DEFAULTS[1],
        drift_mode: Optional[str] = DRIFT_DEFAULTS['drift_mode'],
        max_drift_rate: Number = DRIFT_DEFAULTS['max_drift_rate'],
        alpha_indoor: Number = DRIFT_DEFAULTS['alpha_indoor'],
        delta_cool: Number = DRIFT_DEFAULTS['delta_cool'],
        delta_heat: Number = DRIFT_DEFAULTS['delta_heat'],
        initial_T_rm_in: Optional[Number] = DRIFT_DEFAULTS['initial_T_rm_in'],  # noqa: N803
        idf_writer: str = 'eppy_units_table',
        tsv_limit: Optional[Number] = None,
        set_offset: Optional[Number] = None,
        ems_relaxation: Optional[Number] = None,
        ems_slope: Optional[Number] = None,
        mixed_mode_control: str = 'default',
        hvac_off_with_windows_open: bool = False,
    ):
        check_idf_writer(idf_writer)
        name_suffix = check_name_suffix(name_suffix)
        files = _input_files(idfs)
        print(BANNER)
        _warn_hvac_zone_map(hvac_zone_map)
        self.verbose = verbose
        checked_zone_arguments = check_zone_arguments(zone_arguments)
        epw = _check_outdoor_metric(custom_outdoor_metric, custom_alpha, custom_days, checked_zone_arguments, epw)
        has_limits = _check_setpoint_limits(heating_setpoint_minimum, cooling_setpoint_maximum, checked_zone_arguments)
        _check_static_setpoint_arguments(static_heating_setpoint, static_cooling_setpoint, checked_zone_arguments)
        # Those of the output IDFs of comfort standard 24, INT Sun2026 SET (since 2026-12-10)
        sun2026 = dict(tsv_limit=tsv_limit, set_offset=set_offset, ems_relaxation=ems_relaxation, ems_slope=ems_slope)
        from accim.sim.comfort_hooks import check_sun2026_arguments

        check_sun2026_arguments(**sun2026)
        drift = dict(drift_mode=drift_mode, max_drift_rate=max_drift_rate, alpha_indoor=alpha_indoor,
                     delta_cool=delta_cool, delta_heat=delta_heat, initial_T_rm_in=initial_T_rm_in)
        has_drift = _check_drift_arguments(drift, checked_zone_arguments)
        if not has_drift:
            _warn_unused_drift_arguments(drift, checked_zone_arguments)
        mixed_mode_control = check_control(mixed_mode_control)
        control = {CONTROL_ARGUMENT: mixed_mode_control}
        check_arguments_of_zones(control, checked_zone_arguments)
        with_control = {mixed_mode_control, *(resulting_control({**control, **own})
                                              for own in checked_zone_arguments.values())} != {'default'}
        with_hvac_off = _check_hvac_off(hvac_off_with_windows_open, checked_zone_arguments)
        hours_below = check_hours_below(report_hours_below)
        regimes = check_custom_regimes(custom_regimes)
        check_regime_limits(regimes)
        (existing_hvac_operative_temperature_control, existing_hvac_widen_outdoor_temperature_limits,
         existing_hvac_ideal_loads_backup, existing_hvac_radiant_setpoints) = _check_existing_hvac_arguments(
            existing_hvac_operative_temperature_control, existing_hvac_availability_schedule,
            existing_hvac_widen_outdoor_temperature_limits, existing_hvac_ideal_loads_backup,
            existing_hvac_radiant_setpoints)

        if (script_type is None or output_type is None or output_frequencies is None or keep_existing_outputs is None
                or setpoint_type is None
                or (supply_air_temp_input_method is None and script_type not in ('ex_mm', 'ex_ac'))):
            asked = prompts.ask_model_arguments()
            script_type = asked['script_type']
            supply_air_temp_input_method = asked['supply_air_temp_input_method']
            keep_existing_outputs = asked['keep_existing_outputs']
            output_type = asked['output_type']
            output_frequencies = asked['output_frequencies']
            make_outputs_dataframe = asked['make_outputs_dataframe']
            energyplus_version = asked['energyplus_version']
            setpoint_type = asked['setpoint_type']
        energyplus_version = normalise_energyplus_version(energyplus_version)
        output_type, output_frequencies, setpoint_type = _check_model_arguments(
            script_type, supply_air_temp_input_method, output_type, output_frequencies, setpoint_type)
        if script_type.startswith('vrf'):
            vrf_eer, vrf_cop = as_numbers(dict(vrf_eer=vrf_eer, vrf_cop=vrf_cop)).values()
        # The arguments of the output IDFs that are one number (those of the prompts are, and replace them)
        numbers = dict(
            category_cooling_offset=category_cooling_offset, category_heating_offset=category_heating_offset,
            setpoint_accuracy=setpoint_accuracy, custom_cooling_upper_limit=custom_cooling_upper_limit,
            custom_cooling_lower_limit=custom_cooling_lower_limit,
            custom_heating_upper_limit=custom_heating_upper_limit,
            custom_heating_lower_limit=custom_heating_lower_limit, custom_slope=custom_slope,
            custom_intercept=custom_intercept, custom_cooling_offset=custom_cooling_offset,
            custom_heating_offset=custom_heating_offset, opening_factor_max_temp_diff=opening_factor_max_temp_diff,
            opening_factor_min_temp_diff=opening_factor_min_temp_diff, min_opening_factor=min_opening_factor,
            setpoint_tolerance_start=setpoint_tolerance_start, setpoint_tolerance_end=setpoint_tolerance_end,
            setpoint_tolerance_step=setpoint_tolerance_step)
        uses_custom_limits = setpoint_type == 'temperature' and not has_regime_always(regimes)
        if not _asks_generation_arguments(script_type, dict(
                comfort_standard=comfort_standard, category=category, comfort_mode=comfort_mode, hvac_mode=hvac_mode,
                ventilation_control=ventilation_control)):
            # (full air-conditioning does not use those of the opening factor)
            numbers.update(as_numbers({name: value for name, value in numbers.items()
                                       if is_mixed_mode(script_type) or name not in OPENING_FACTOR_ARGUMENTS}))
            check_setpoint_accuracy(numbers['setpoint_accuracy'])
            if (uses_custom_limits and not checked_zone_arguments
                    and CUSTOM_COMFORT_STANDARD in as_list(comfort_standard)):
                # (with zone_arguments, below: every zone can have limits of its own, and those of the call none)
                check_custom_limits(numbers, hint=_NOT_GIVEN_LIMIT)
            if is_mixed_mode(script_type):
                check_opening_factor(numbers)
                for zone, own in checked_zone_arguments.items():
                    check_outdoor_limits(own, zone)
                    # (a zone can be given by two of its names, which are not known until the models are read: if
                    # another one has what this one lacks, both are checked then, together)
                    others = {name for key, given in checked_zone_arguments.items() if key != zone for name in given}
                    if not others.intersection(OPENING_FACTOR_ARGUMENTS).difference(own):
                        check_opening_factor({**numbers, **own}, zone)
        if checked_zone_arguments and setpoint_type == 'pmv':
            raise ValueError("zone_arguments needs setpoint_type 'temperature': with 'pmv', the Fanger thermostats "
                             "control the zones and the arguments of the ACCIS are not used.")
        if has_limits and setpoint_type == 'pmv':
            raise ValueError("heating_setpoint_minimum and cooling_setpoint_maximum need setpoint_type 'temperature': "
                             "the Fanger thermostats of 'pmv' have setpoints of the PMV, not of the temperature.")
        if regimes and setpoint_type == 'pmv':
            raise ValueError("custom_regimes needs setpoint_type 'temperature': with 'pmv', the Fanger thermostats "
                             "control the zones and the custom model is not used.")
        if has_drift and setpoint_type == 'pmv':
            raise ValueError("drift_mode needs setpoint_type 'temperature': the Fanger thermostats of 'pmv' have "
                             "setpoints of the PMV, not of the temperature.")
        if regimes and uses_hvac_conditions(regimes) and not is_mixed_mode(script_type):
            raise ValueError("The conditions 'hvac_off' and 'hvac_on' of custom_regimes need mixed mode (script_type "
                             f"'vrf_mm' or 'ex_mm'), not {script_type!r}.")
        if with_control and not is_mixed_mode(script_type):
            raise ValueError("mixed_mode_control 'rule' needs mixed mode (script_type 'vrf_mm' or 'ex_mm'), not "
                             f"{script_type!r}.")
        if with_control and setpoint_type == 'pmv':
            raise ValueError("mixed_mode_control 'rule' needs setpoint_type 'temperature': with 'pmv', the Fanger "
                             "thermostats control the zones and accim does not open their windows.")
        if with_hvac_off and not is_mixed_mode(script_type):
            raise ValueError(f"{HVAC_OFF_ARGUMENT} needs mixed mode (script_type 'vrf_mm' or 'ex_mm'), not "
                             f"{script_type!r}.")
        if with_hvac_off and setpoint_type == 'pmv':
            raise ValueError(f"{HVAC_OFF_ARGUMENT} needs setpoint_type 'temperature': with 'pmv', the Fanger "
                             "thermostats control the zones and accim does not open their windows.")
        if epw is None and any(regime.outdoor_metric == 'monthly_mean' for regime in regimes):
            raise ValueError("The outdoor metric 'monthly_mean' of a regime of custom_regimes needs the weather file "
                             "of the simulations (argument epw), whose monthly means the EMS programs keep.")
        report_long_term_discomfort = _check_long_term_discomfort(report_long_term_discomfort, setpoint_type)
        long_term_range = _check_long_term_range(long_term_range, report_long_term_discomfort)
        if verbose:
            _print_model_arguments(script_type, supply_air_temp_input_method, output_type, output_frequencies,
                                   energyplus_version, setpoint_type)
        keep_existing_outputs = to_bool(keep_existing_outputs, 'keep_existing_outputs')
        # The outputs chosen with 'custom' are not known before
        make_outputs_dataframe = False if output_type == 'custom' else bool(make_outputs_dataframe)

        self.arguments = _Arguments(
            script_type=script_type,
            supply_air_temp_input_method=supply_air_temp_input_method,
            output_type=output_type,
            output_frequencies=output_frequencies,
            keep_existing_outputs=keep_existing_outputs,
            make_outputs_dataframe=make_outputs_dataframe,
            outputs_dataframe=outputs_dataframe,
            energyplus_version=energyplus_version,
            setpoint_type=setpoint_type,
        )
        self.input_idfs: Dict[str, Any] = {}
        self.occupied_zones: Dict[str, List[str]] = {}
        self.occupied_zones_original_name: Dict[str, List[str]] = {}
        self.windows_and_doors: Dict[str, List[str]] = {}
        self.windows_and_doors_original_name: Dict[str, List[str]] = {}
        self.zone_arguments: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.results_size = pd.DataFrame(columns=_RESULTS_SIZE_COLUMNS)

        models = []
        not_working = []
        # Why each input IDF that is left out has no output IDFs, and those whose reason stops AddAccis if none is left
        reasons: Dict[str, str] = {}
        stopping: List[str] = []
        dataframes = []
        found_zones = set()
        # The zones of each input IDF with output IDFs: {their name in the EMS objects: their name in the model}
        zones_of_models: Dict[str, Dict[str, str]] = {}
        # The models with EMS objects of their own, for the names of the options of the output IDFs
        own_ems_objects: Dict[str, OwnEmsObjects] = {}
        # The openings of each zone with which the automatic opening does not settle
        out_of_proportion: Dict[str, Dict[str, List[str]]] = {}

        def write_in_copy(model):
            """What the loop below writes in a model, in the copy of one with EMS objects of its own (all the outputs
            with the output type 'custom', which asks for them)."""
            add_accis_to_idf(
                model, script_type=script_type, supply_air_temp_input_method=supply_air_temp_input_method,
                output_type='detailed' if output_type == 'custom' else output_type,
                output_frequencies=output_frequencies, keep_existing_outputs=keep_existing_outputs,
                outputs_dataframe=outputs_dataframe, energyplus_version=energyplus_version,
                setpoint_type=setpoint_type, vrf_availability_schedule=vrf_availability_schedule, verbose=False,
                vrf_eer=vrf_eer, vrf_cop=vrf_cop, add_building_averages=add_building_averages, debug_ems=debug_ems,
                hvac_zone_map=hvac_zone_map,
                existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
                existing_hvac_availability_schedule=existing_hvac_availability_schedule,
                existing_hvac_widen_outdoor_temperature_limits=existing_hvac_widen_outdoor_temperature_limits,
                existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
                existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints,
                report_long_term_discomfort=report_long_term_discomfort, long_term_range=long_term_range)
            set_hours_below_code(model, hours_below)

        def leave_out(stem: str, error: Exception, stops: bool = True) -> None:
            """Go on without an input IDF that accim cannot read or take, with a warning that says why. With ``stops``,
            AddAccis stops with the reasons if no input IDF is left. (What an argument of the call asks and a model
            cannot have is an error that stops the call, below.)"""
            reason = str(error).strip()
            if type(error) not in (ValueError, RuntimeError, FileNotFoundError):
                # Not one of the messages of accim
                reason = f'{type(error).__name__}: {reason}'
            reasons[stem] = reason if reason.endswith('.') else f'{reason}.'
            # (the line of the call of AddAccis, whose __init__ has a wrapper: accim._deprecation)
            warnings.warn(f'{stem}: {reasons[stem]} No output IDFs are generated from it.', UserWarning,
                          stacklevel=find_stack_level())
            not_working.append(stem)
            if stops:
                stopping.append(stem)

        # The comfort standards given whose setpoints a hook sets (24), for which each model is checked
        hook_standards = _hook_comfort_standards(comfort_standard) if setpoint_type == 'temperature' else []
        for file in files:
            stem = file[:-len('.idf')]
            self._log(_START_MODEL, 'Starting with file:', stem)
            try:
                # eppy reads the file twice: the input model, which does not change, and the model with the ACCIS
                self.input_idfs[stem] = load_idf(file, energyplus_version)
                version = _idf_version(self.input_idfs[stem])
                _check_version(version)
                templates = hvac_template_types(self.input_idfs[stem])
                if templates:
                    # The thermostats and HVAC objects of the HVACTemplate objects exist only once they are expanded
                    with tempfile.TemporaryDirectory() as folder:
                        expanded = expand_objects(file, os.path.join(folder, 'expanded.idf'), version=version)
                        idf = load_idf(expanded, energyplus_version)
                    self._log(f'The HVACTemplate objects of {stem} ({", ".join(templates)}) have been expanded with '
                              f'ExpandObjects: the output IDFs have the HVAC objects they stand for.')
                else:
                    idf = load_idf(file, energyplus_version)
            except Exception as error:  # noqa: BLE001 (eppy raises errors of any type with a file that is not right)
                if len(files) == 1 or not os.path.isfile(file):
                    raise
                leave_out(stem, error)
                continue
            self._log(f'IDD location is: {idf.iddname}')
            if self.arguments['energyplus_version'] == 'auto':
                self.arguments['energyplus_version'] = version
            try:
                if check_previous_accis(idf, script_type, new_arguments=True) is not None:
                    # An output IDF of AddAccis (renamed): this call writes the arguments of the ACCIS again, and the
                    # options of the earlier call go, with their EMS code (accim.sim.ems.previous_accis). Before the
                    # check of the setpoints based on the PMV, which refuses two of them with setpoint_type='pmv'
                    self._log(f'{stem} already has the ACCIS: its arguments are those of this call.',
                              *(f'{argument} has been taken away from it.' for argument in remove_options(idf)))
                check_pmv_setpoints(idf, script_type, setpoint_type)
                own_ems = OwnEmsObjects(idf, stem)
                own_ems.check(write_in_copy)
            except ValueError as error:
                # A model that the ACCIS cannot take because of what it has: the setpoints based on the PMV, as those
                # that the interface writes beside the input IDF, the ACCIS of another script type, or EMS objects of
                # its own with the names of those of the ACCIS. AddAccis goes on also if no input IDF is left
                leave_out(stem, error, stops=False)
                continue
            try:
                model = AccimModel(idf, script_type, setpoint_type, verbose=verbose,
                                   hvac_zone_map=hvac_zone_map, name=stem)
            except ValueError as error:
                # One without occupants, or with zones or windows that cannot name the EMS objects
                if len(files) == 1:
                    raise
                leave_out(stem, error)
                continue
            self.occupied_zones[stem] = model.occupied_zones
            self.occupied_zones_original_name[stem] = model.occupied_zones_orig
            if model.is_mixed_mode:
                self.windows_and_doors[stem] = model.windows
                self.windows_and_doors_original_name[stem] = model.windows_orig
            names = zone_names(model.targets)
            aliases = {str(alias).upper() for zone_aliases in names.values() for alias in zone_aliases}
            found_zones.update(key for key in checked_zone_arguments if str(key).upper() in aliases)
            self.zone_arguments[stem] = resolve_zone_arguments(checked_zone_arguments, names, strict=False)
            if self.zone_arguments[stem]:
                self._log('The zones with their own arguments are:',
                          *(f'{zone}: {arguments}' for zone, arguments in self.zone_arguments[stem].items()))
            if model.not_working:
                not_working.append(stem)
                continue
            add_accis_objects(model, supply_air_temp_input_method,
                              vrf_availability_schedule=vrf_availability_schedule, vrf_eer=vrf_eer, vrf_cop=vrf_cop,
                              add_building_averages=add_building_averages, debug_ems=debug_ems,
                              existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
                              existing_hvac_availability_schedule=existing_hvac_availability_schedule,
                              existing_hvac_widen_outdoor_temperature_limits=(
                                  existing_hvac_widen_outdoor_temperature_limits),
                              existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
                              existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints)
            if model.is_mixed_mode and setpoint_type == 'temperature':
                out_of_proportion[stem] = _openings_out_of_proportion(idf, model.ems_names)
            if with_control or with_hvac_off:
                # The two options act through the setpoint temperatures of the ACCIS: refused in the zones that get
                # them and keep a thermal comfort (Fanger) thermostat once the ACCIS is in the model, which removes
                # those of the occupied zones with the existing HVAC systems and
                # existing_hvac_operative_temperature_control (decided by the author on 2026-12-26,
                # accim.sim.ems.thermal_comfort_zones). Before any output IDF is written
                own = self.zone_arguments[stem]
                check_options_of_fanger_zones(idf, {
                    CONTROL_ARGUMENT: [zone for zone in model.ems_names
                                       if resulting_control({**control, **own.get(zone, {})}) != 'default'],
                    HVAC_OFF_ARGUMENT: [zone for zone in model.ems_names if own.get(zone, {}).get(
                        HVAC_OFF_ARGUMENT, hvac_off_with_windows_open)]},
                    where=stem, zone_of=dict(zip(model.ems_names, model.ems_zones)))
            if hook_standards:
                # Before any output IDF is written: the People objects that the hook and the Pierce model need
                _check_sun2026_model(idf, stem)
            # The occupied hours below some temperatures, before the outputs (the standard outputs have them)
            set_hours_below_code(idf, hours_below)
            long_term_outputs: List[str] = []
            if report_long_term_discomfort:
                try:
                    outputs_of_zones = set_long_term_discomfort_code(idf, long_term_range=long_term_range)
                except ValueError as error:
                    # The call asks it for all the models: an error, which names this one
                    raise ValueError(f'{stem}: {error}') from error
                long_term_outputs = sum(outputs_of_zones.values(), [])
            add_outputs(model, output_type, output_frequencies, keep_existing_outputs, outputs_dataframe, file=stem)
            if hours_below and output_type == 'simplified':
                _add_hours_below_outputs(idf, output_frequencies)
            if long_term_outputs and output_type == 'simplified':
                _request_outputs(idf, long_term_outputs, output_frequencies)
            if make_outputs_dataframe:
                dataframes.append(output_variables_dataframe(idf, file=stem))
            enable_sizing_calculations(model)
            # The text of the model (as eppy writes it) is kept instead of the model, which needs much more memory
            # With all the digits of the numbers of the model (since accim 1.2.0; eppy wrote those wider than 18
            # characters with 7 significant digits), and with the units of the fields read from a table (idf_writer)
            with numbers_with_all_digits(), units_from_table(idf_writer):
                models.append((stem, idf.idfstr()))
            if own_ems:
                own_ems_objects[stem] = own_ems
            zones_of_models[stem] = dict(zip(model.ems_names, model.ems_zones))
            self._log('Ending with file:', stem, _END_MODEL)

        if stopping and not models:
            raise ValueError('accim cannot take any of the input IDFs, so there are no output IDFs:\n'
                             + '\n'.join(f'{stem}: {reason}' for stem, reason in reasons.items()))
        missing_zones = [key for key in checked_zone_arguments if key not in found_zones]
        if missing_zones:
            left_out = f' (without those of {not_working}, which are left out)' if not_working else ''
            raise ValueError(f'The zones {missing_zones} of zone_arguments are not occupied zones of the input IDFs. '
                             f'Their occupied zones are {self.occupied_zones_original_name}{left_out}.')
        if make_outputs_dataframe:
            self.df_outputs = (pd.concat(dataframes) if dataframes
                               else pd.DataFrame(columns=['file'] + OUTPUT_DATAFRAME_COLUMNS))
        self._log('The following IDFs will not work, so no output IDFs will be generated from them:',
                  *(not_working or ['None']))
        self._log(_START_OUTPUTS)

        generation = self._generation_arguments(
            script_type, comfort_standard=comfort_standard, category=category, comfort_mode=comfort_mode,
            hvac_mode=hvac_mode, ventilation_control=ventilation_control, cooling_season_start=cooling_season_start,
            cooling_season_end=cooling_season_end, ventilation_setpoint_offset=ventilation_setpoint_offset,
            min_outdoor_temp_offset=min_outdoor_temp_offset, max_wind_speed=max_wind_speed, **numbers,
            name_suffix=name_suffix, custom_outdoor_metric=custom_outdoor_metric, custom_alpha=custom_alpha,
            custom_days=custom_days, heating_setpoint_minimum=heating_setpoint_minimum,
            cooling_setpoint_maximum=cooling_setpoint_maximum, static_heating_setpoint=static_heating_setpoint,
            static_cooling_setpoint=static_cooling_setpoint, **drift, **sun2026, **control,
            hvac_off_with_windows_open=hvac_off_with_windows_open)
        self.arguments.update({k: v for k, v in vars(generation).items()})
        _warn_unused_sun2026_arguments(sun2026, generation, setpoint_type)
        if is_mixed_mode(script_type) and setpoint_type == 'temperature':
            _warn_unused_opening_factor(vars(generation), checked_zone_arguments,
                                        _zones_with_opening_factor(generation, checked_zone_arguments))
            warn_openings_out_of_proportion(
                name if len(out_of_proportion) == 1 else f'{name} ({stem})'
                for stem, openings in out_of_proportion.items() for zone, names in openings.items()
                if _gets_automatic_opening(generation, self.zone_arguments[stem].get(zone, {})) for name in names)
        if with_hvac_off:
            _warn_unused_hvac_off(generation, checked_zone_arguments)
        if with_control:
            _warn_unused_hvac_off(generation, checked_zone_arguments, 'mixed_mode_control')
        if has_drift:
            # The window of the limiter with the largest tolerance of the output IDFs (finding A9 of the self-audit of
            # 2026-11-11)
            _check_window_widths(drift, checked_zone_arguments,
                                 max((abs(value) for value in generation.tolerances()), default=0.0))
            # The window is an experimental mode (finding A8 of the self-audit of 2026-11-11)
            _warn_window_drift_mode(drift, checked_zone_arguments)
        if has_limits:
            # The minimum and the maximum of each zone with the largest tolerance of the output IDFs: the thermostats
            # get them with the tolerance (finding A19 of the self-audit of 2026-11-11)
            _check_setpoint_limits(heating_setpoint_minimum, cooling_setpoint_maximum, checked_zone_arguments,
                                   tolerance=max((abs(value) for value in generation.tolerances()), default=0.0))
        self.arguments.update(verbose=verbose, confirm=confirm, zone_arguments=zone_arguments, epw=epw,
                              report_hours_below=hours_below or None, custom_regimes=list(regimes) or None,
                              report_long_term_discomfort=report_long_term_discomfort, long_term_range=long_term_range,
                              idf_writer=idf_writer)
        if regimes and CUSTOM_COMFORT_STANDARD not in generation.comfort_standard and not any(
                arguments.get('comfort_standard') == CUSTOM_COMFORT_STANDARD
                for arguments in checked_zone_arguments.values()):
            raise ValueError(f'custom_regimes needs the custom model: comfort_standard {CUSTOM_COMFORT_STANDARD} in '
                             f'the output IDFs or in zone_arguments.')
        # The arguments of the custom model of the zones that have it: those of the zone over those of the call ('' for
        # the zones without any of their own)
        custom_model: Dict[str, Dict[str, Any]] = {}
        for stem, zones in zones_of_models.items() if uses_custom_limits else ():
            for name, zone in zones.items():
                own = self.zone_arguments[stem].get(name, {})
                if CUSTOM_COMFORT_STANDARD in as_list(own.get('comfort_standard', generation.comfort_standard)):
                    zone = zone if own else ''
                    custom_model[zone] = {**vars(generation), **own}
                    check_custom_limits(custom_model[zone], zone, hint=_NOT_GIVEN_LIMIT)
        if not regimes:
            _warn_custom_model_without_coefficients(custom_model)
        # Without the weather file, JPN Rijal and JPN Aqilah 2025 read the RMOT of EnergyPlus (finding B4-1 of accim
        # 1.2.0)
        rmot_standards = {*generation.comfort_standard, *(arguments.get('comfort_standard')
                                                          for arguments in checked_zone_arguments.values())}
        rmot_standards &= set(WEATHER_FILE_METRICS)
        if epw is None and setpoint_type == 'temperature' and rmot_standards:
            _warn_rmot_start(rmot_standards)
        if setpoint_type == 'temperature':
            # The running mean of CEN 15251 of EnergyPlus 9.5 and before (2027-01-01, accim.sim.ems.running_mean)
            _warn_running_mean_of_energyplus(self.arguments['energyplus_version'], vars(generation),
                                             checked_zone_arguments, regimes, epw)

        paths = self._write_output_idfs(models, generation, setpoint_type, confirm, is_mixed_mode(script_type), epw,
                                        regimes, idf_writer, own_ems_objects)
        from eppy.modeleditor import IDF
        self.output_idfs = OutputIdfs(paths, IDF)
        self._log(_END_OUTPUTS)

    def _log(self, *lines) -> None:
        if self.verbose:
            print(*lines, sep='\n')

    @staticmethod
    def _generation_arguments(script_type: str, **kwargs) -> GenerationArguments:
        """The arguments of the output IDFs, asking them if some are missing."""
        name_suffix = kwargs.pop('name_suffix')
        # The prompts do not ask the outdoor metric of the custom model, nor the limits of the setpoints
        defaults = dict(_NOT_ASKED_ARGUMENTS)
        not_asked = {name: kwargs.pop(name, default) for name, default in defaults.items()}
        if _asks_generation_arguments(script_type, kwargs):
            kwargs = prompts.ask_generation_arguments(script_type, given=kwargs)
        if not is_mixed_mode(script_type):
            return GenerationArguments.air_conditioned(**kwargs, name_suffix=name_suffix, **not_asked)
        return GenerationArguments(**kwargs, name_suffix=name_suffix, **not_asked)

    def _check_zone_arguments(self, models, generation: GenerationArguments, combos, mixed_mode: bool) -> None:
        """Check that the zones of zone_arguments have setpoints in all the output IDFs, and an opening factor of their
        windows (here, where the arguments of a zone given by two of its names are together)."""
        errors = []
        for stem, _ in models:
            for zone, arguments in self.zone_arguments.get(stem, {}).items():
                if mixed_mode:
                    check_opening_factor({**vars(generation), **arguments}, zone)
                    check_outdoor_limits(arguments, zone)
                for combination in combos:
                    reasons = zone_arguments_errors(zone_input_arguments(generation, combination, arguments),
                                                    mixed_mode)
                    # The hook of comfort standard 24 sets the setpoints of all the zones of its output IDFs
                    reasons += hook_zone_arguments_errors(combination, arguments)
                    if reasons:
                        errors.append(f'zone {zone} of {stem}, in {output_name(stem, combination)}: '
                                      f'{"; ".join(reasons)}')
        if errors:
            raise ValueError('The arguments of some zones of zone_arguments are not valid (give the comfort '
                             'standard, category and comfort mode of each of these zones):\n' + '\n'.join(errors))

    def _write_output_idfs(self, models, generation: GenerationArguments, setpoint_type: str, confirm,
                           mixed_mode: bool, epw: Optional[str] = None, regimes: Sequence[CustomRegime] = (),
                           idf_writer: str = 'eppy_units_table',
                           own_ems_objects: Optional[Dict[str, OwnEmsObjects]] = None) -> Dict[str, str]:
        """Write the output IDFs: for each combination, eppy saves the model with the arguments of the combination
        and the EMS code of the comfort standards of its zones only (and that of the outdoor metric of the custom
        model, which begins with the values of ``epw``, if a zone needs it, and that of the regimes of the custom
        model in its zones). ``idf_writer`` is that of :func:`units_from_table`.

        ``own_ems_objects`` has the EMS objects of its own of the models that have them: a model whose names the EMS
        code of a combination has too gets no output IDFs, with a warning (:mod:`accim.sim.ems.own_names`).

        The output IDFs of comfort standard 24, INT Sun2026 SET (since 2026-12-10), also have the objects of its hook
        and of the feedback of the EMS (:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`, with the arguments of
        :func:`accim.sim.generation.hook_setpoints_arguments`), which are those of each of them only: each one is a
        model of its own, read from the text of the model with the ACCIS, and the other output IDFs are, as before,
        one model that eppy saves with the arguments of each combination."""
        from eppy.modeleditor import IDF

        def read_model(text):
            # The numbers that eppy would write with fewer digits keep their text, such as the coefficients of the
            # curves of the VRF systems of accim (since accim 1.2.0; numbers_as_text)
            with numbers_as_text(only_wide=True):
                model = IDF(StringIO(text))
            # eppy has removed the indentation of the program lines when it has read them
            indent_programs(model)
            return model

        def set_options(idf, stem, combination):
            """Give a model the arguments of a combination and the EMS code that they need."""
            set_combination(idf, generation, combination, self.zone_arguments.get(stem))
            set_setpoint_limits_code(idf)
            set_drift_limiter_code(idf, _ems_output_frequencies(idf))
            if has_control_code(idf):
                set_mixed_mode_control_code(idf, _ems_output_frequencies(idf))
            set_custom_regimes(idf, regimes)
            set_comfort_standard_code(idf, zone_comfort_standards(idf), epw)
            hook_arguments = hook_setpoints_arguments(generation, combination)
            if hook_arguments is not None:
                # After the minimum heating setpoints of the zones, which the hook reads for its warning
                from accim.sim.comfort_hooks import apply_sun2026_setpoints

                with names_checked(idf):
                    apply_sun2026_setpoints(idf, **hook_arguments)

        def estimate_sizes(stem, model) -> List[_SizeOfOutputIdfs]:
            """The output IDFs of an input IDF by the size of their results. What decides the outputs that an output
            IDF has besides those of the model with the ACCIS is its comfort standard (the outdoor metric, the regimes,
            the hook), its HVAC mode and its ventilation control: an output IDF of each kind is made in a copy of the
            model, which is thrown away.

            :raises ValueError: If the model cannot take the options of an output IDF, before any of them is written.
            """
            sizes: Dict[Tuple[Optional[int], ...], SimulationSize] = {}
            groups: List[_SizeOfOutputIdfs] = []
            shared = trial_copy(model)
            for combination in combos:
                kind = (combination.comfort_standard, combination.hvac_mode, combination.ventilation_control)
                if kind not in sizes:
                    with_hook = hook_setpoints_arguments(generation, combination) is not None
                    trial = trial_copy(model) if with_hook else shared
                    try:
                        with warnings.catch_warnings():
                            # Those that the options give when the output IDFs are written
                            warnings.simplefilter('ignore')
                            set_options(trial, stem, combination)
                    except ValueError as error:
                        raise ValueError(f'{stem}: {error}') from error
                    size = _estimate_results_size(trial, stem)
                    if size is None:
                        return []
                    sizes[kind] = size
                group = next((group for group in groups if group.size == sizes[kind]), None)
                if group is None:
                    group = _SizeOfOutputIdfs(stem, [], sizes[kind])
                    groups.append(group)
                group.output_idfs.append(output_name(stem, combination, generation.name_suffix))
            return groups

        combos = list(combinations(generation, setpoint_type))
        check_combinations(generation, combos, setpoint_type)
        self._check_zone_arguments(models, generation, combos, mixed_mode)
        for stem, _ in models:
            check_static_setpoints_of_zones(generation, combos, self.zone_arguments.get(stem))
        for stem, own_ems in (own_ems_objects or {}).items():
            # The names of the EMS code do not depend on the numbers of the combinations. The objects of a hook stay
            # in the model: each combination with one is a model of its own, as below
            try:
                for combination in {(c.comfort_standard, c.comfort_mode, c.hvac_mode, c.ventilation_control): c
                                    for c in combos}.values():
                    own_ems.check(lambda model: set_options(model, stem, combination),
                                  keep=hook_setpoints_arguments(generation, combination) is None)
            except ValueError as error:
                warnings.warn(f'{stem}: {error} No output IDFs are generated from it.', UserWarning,
                              stacklevel=find_stack_level())
                models = [(name, text) for name, text in models if name != stem]
        names = [output_name(stem, c, generation.name_suffix) for stem, _ in models for c in combos]
        self._log('The list of output IDFs is going to be:', *names,
                  f'And the total number of output IDFs is going to be {len(names)}')
        if epw is not None and {combination.hvac_mode for combination in combos} != {1}:
            warn_mild_design_days((stem, StringIO(text), [epw]) for stem, text in models)
        # Before the confirmation, so that other outputs can be chosen
        first_model = None
        sizes: List[_SizeOfOutputIdfs] = []
        for stem, text in models if combos else ():
            model = read_model(text)
            sizes += estimate_sizes(stem, model)
            if first_model is None:
                # The output IDFs of the first input IDF are written from it: eppy takes more than a second to read one
                first_model = model
        self.results_size = _results_size_table(sizes)
        if sizes:
            print(_results_size_message(sizes))
        paths: Dict[str, str] = {}
        if not _to_confirmation(confirm):
            self._log('IDF generation has been shut down')
            return paths
        self._log('Generating the following output IDF files:')
        for stem, text in models:
            shared, first_model = first_model, None
            texts: Dict[Tuple[str, int], str] = {}
            for combination in combos:
                path = output_name(stem, combination, generation.name_suffix)
                self._log(path)
                if hook_setpoints_arguments(generation, combination) is not None:
                    # Comfort standard 24: the objects of its hook are not those of the other output IDFs
                    idf = read_model(text)
                else:
                    if shared is None:
                        shared = read_model(text)
                    idf = shared
                set_options(idf, stem, combination)
                if has_setpoint_limits(idf):
                    warn_crossed_setpoint_limits(idf, epw)
                with numbers_with_all_digits(), units_from_table(idf_writer), _texts_kept(texts):
                    idf.savecopy(path)
                paths[os.path.basename(path)] = os.path.abspath(path)
        return paths


class addAccis(AddAccis):  # noqa: N801 (the name of accim 0.x)
    """Deprecated alias of :class:`AddAccis`, which also accepts the argument names of accim 0.x
    (``ScriptType``, ``Output_type``, ``ComfStand``...)."""

    def __init__(self, *args, **kwargs):
        warn_deprecated('accim.sim.accis.addAccis', 'accim.sim.accis.AddAccis')
        super().__init__(*args, **rename_legacy_kwargs(kwargs, LEGACY_ARGUMENT_NAMES, 'addAccis'))


# ----------------------------------------------------------------------------------------------------------
# IDF objects
# ----------------------------------------------------------------------------------------------------------

def add_accis_to_idf(
    idf,
    script_type: Optional[str] = None,
    supply_air_temp_input_method: Optional[str] = None,
    output_type: Optional[str] = None,
    output_frequencies: Optional[Sequence[str]] = None,
    keep_existing_outputs: Optional[bool] = None,
    outputs_dataframe: Optional[pd.DataFrame] = None,
    energyplus_version: Optional[str] = None,
    setpoint_type: Optional[str] = None,
    vrf_availability_schedule: str = 'On 24/7',
    verbose: bool = True,
    vrf_eer: Number = 2,
    vrf_cop: Number = 2.1,
    add_building_averages: bool = False,
    debug_ems: bool = False,
    hvac_zone_map: Optional[Dict[str, str]] = None,
    existing_hvac_operative_temperature_control: bool = True,
    existing_hvac_availability_schedule: Optional[str] = None,
    existing_hvac_widen_outdoor_temperature_limits: bool = False,
    existing_hvac_ideal_loads_backup: bool = False,
    existing_hvac_radiant_setpoints: bool = True,
    report_long_term_discomfort: bool = False,
    long_term_range: Optional[Sequence[Any]] = None,
) -> AccimModel:
    """Add the ACCIS to an IDF object of eppy or besos (in place).

    The arguments of the ACCIS (comfort standard, category, HVAC mode...) are those of :func:`modify_accis`
    (by default, ComfStand 1, CAT 1, ComfMod 2, HVACmode 2 and VentCtrl 0, in all the zones), which can change
    them later, also for each zone: the model has the EMS code of all the comfort standards. The first call of that
    function gives the zones the defaults of :class:`AddAccis` for the arguments that it does not get, such as the
    automatic opening of the windows in mixed mode (``ventilation_control=4``).

    The arguments of this function are those of :class:`AddAccis`. With the VRF systems (``script_type`` 'vrf_ac' and
    'vrf_mm'), which are autosized, the zone, system and plant sizing calculations of the model are enabled, as
    :class:`AddAccis` does; with the existing HVAC systems, the sizing calculations do not change.

    A model that already has the ACCIS of the same script type ('vrf_ac' and 'ex_ac' count as the same) keeps its
    arguments and its options, which :func:`modify_accis` changes; with that of another script type or of accim 0.x,
    1.0.0 or 1.1.0, whose EMS programs would be mixed with those of this call, a ValueError is raised (since
    2026-12-26).

    :param idf: The IDF object.
    :param energyplus_version: The EnergyPlus version of the model; None or 'auto' to take that of its IDD.
    :param report_long_term_discomfort: True to report the long-term thermal discomfort of the occupied hours of each
        zone and of the building (see :class:`AddAccis`); False (the default) for none.
    :param long_term_range: With ``report_long_term_discomfort``, its range: None (the default) for the setpoints
        without the tolerance, ``('en16798', category[, building_type])`` for the constant limits of EN 16798-1,
        Table B.2, or ``('en16798_seasonal', category, building_type)`` for the ranges of the heating and cooling
        seasons of its Table B.5 (see :class:`AddAccis`).
    :return: The model, whose attributes give its occupied zones and windows.
    :raises ValueError: If an argument is missing or not valid, if the model has the ACCIS of another script type, or
        if it has EMS objects of its own whose names it cannot share with those of the ACCIS
        (:mod:`accim.sim.ems.own_names`, since 2026-12-29).
    """
    call = dict(locals())
    if verbose:
        print(BANNER)
    _warn_hvac_zone_map(hvac_zone_map)
    (existing_hvac_operative_temperature_control, existing_hvac_widen_outdoor_temperature_limits,
     existing_hvac_ideal_loads_backup, existing_hvac_radiant_setpoints) = _check_existing_hvac_arguments(
        existing_hvac_operative_temperature_control, existing_hvac_availability_schedule,
        existing_hvac_widen_outdoor_temperature_limits, existing_hvac_ideal_loads_backup,
        existing_hvac_radiant_setpoints)
    if energyplus_version is None or str(energyplus_version).lower() == 'auto':
        energyplus_version = _idf_version(idf)
    output_type, output_frequencies, setpoint_type = _check_model_arguments(
        script_type, supply_air_temp_input_method, output_type, output_frequencies, setpoint_type)
    if script_type.startswith('vrf'):
        vrf_eer, vrf_cop = as_numbers(dict(vrf_eer=vrf_eer, vrf_cop=vrf_cop)).values()
    report_long_term_discomfort = _check_long_term_discomfort(report_long_term_discomfort, setpoint_type)
    long_term_range = _check_long_term_range(long_term_range, report_long_term_discomfort)
    if verbose:
        _print_model_arguments(script_type, supply_air_temp_input_method, output_type, output_frequencies,
                               energyplus_version, setpoint_type)
    check_choice('energyplus_version', energyplus_version, SUPPORTED_ENERGYPLUS_VERSIONS)
    keep_existing_outputs = bool(keep_existing_outputs) if not isinstance(keep_existing_outputs, str) \
        else to_bool(keep_existing_outputs, 'keep_existing_outputs')
    if verbose:
        print(_START_MODEL)
    check_pmv_setpoints(idf, script_type, setpoint_type)
    check_previous_accis(idf, script_type)
    # (all the outputs with the output type 'custom', which asks for them)
    call.update(output_type='detailed' if output_type == 'custom' else output_type,
                output_frequencies=output_frequencies, verbose=False)
    check_own_ems_names(idf, lambda model: add_accis_to_idf(**{**call, 'idf': model}))
    model = AccimModel(idf, script_type, setpoint_type, verbose=verbose, hvac_zone_map=hvac_zone_map)
    add_accis_objects(model, supply_air_temp_input_method, vrf_availability_schedule=vrf_availability_schedule,
                      vrf_eer=vrf_eer, vrf_cop=vrf_cop, add_building_averages=add_building_averages,
                      debug_ems=debug_ems,
                      existing_hvac_operative_temperature_control=existing_hvac_operative_temperature_control,
                      existing_hvac_availability_schedule=existing_hvac_availability_schedule,
                      existing_hvac_widen_outdoor_temperature_limits=existing_hvac_widen_outdoor_temperature_limits,
                      existing_hvac_ideal_loads_backup=existing_hvac_ideal_loads_backup,
                      existing_hvac_radiant_setpoints=existing_hvac_radiant_setpoints)
    long_term_outputs = (sum(set_long_term_discomfort_code(idf, long_term_range=long_term_range).values(), [])
                         if report_long_term_discomfort else [])
    add_outputs(model, output_type, output_frequencies, keep_existing_outputs, outputs_dataframe)
    if long_term_outputs and output_type == 'simplified':
        _request_outputs(idf, long_term_outputs, output_frequencies)
    if script_type.startswith('vrf'):
        # EnergyPlus cannot run the VRF systems without sizing them (they are autosized). The existing HVAC systems
        # are the user's, so their sizing does not change (in accim 0.x, this function did not change it either)
        enable_sizing_calculations(model)
    if verbose:
        print(_END_MODEL)
    return model


def gen_outputs_df(
    idf,
    script_type: Optional[str] = None,
    output_type: Optional[str] = None,
    output_frequencies: Optional[Sequence[str]] = None,
    keep_existing_outputs: Optional[bool] = None,
    setpoint_type: Optional[str] = None,
    add_building_averages: bool = False,
    verbose: bool = False,
) -> pd.DataFrame:
    """Add the ACCIS to an IDF object (in place, see :func:`add_accis_to_idf`) and return a DataFrame with its
    Output:Variable objects, which can be filtered and given as ``outputs_dataframe``."""
    add_accis_to_idf(idf, script_type=script_type, output_type=output_type, output_frequencies=output_frequencies,
                     keep_existing_outputs=keep_existing_outputs, setpoint_type=setpoint_type,
                     add_building_averages=add_building_averages,
                     supply_air_temp_input_method='temperature difference', verbose=verbose)
    return output_variables_dataframe(idf)


def _programs(idf) -> Dict[str, Any]:
    return {p.Name: p for p in idf.idfobjects['EnergyManagementSystem:Program']}


#: The values that :func:`modify_accis` gives to the arguments that its first call after :func:`add_accis_to_idf` does
#: not give (its defaults before accim 1.2.0, which every call gave)
INITIAL_ARGUMENTS = dict(
    category_cooling_offset=0, category_heating_offset=0, setpoint_accuracy=10000, custom_cooling_upper_limit=0,
    custom_cooling_lower_limit=0, custom_heating_upper_limit=0, custom_heating_lower_limit=0, custom_slope=0,
    custom_intercept=0, custom_cooling_offset=0, custom_heating_offset=0, cooling_season_start=121,
    cooling_season_end=274, opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1, min_opening_factor=0.25,
    ventilation_setpoint_offset=0, min_outdoor_temp_offset=50, max_wind_speed=50, setpoint_tolerance=0.1)


@accepts_legacy_kwargs(DEPRECATED_ARGUMENT_NAMES, version='1.2.0')
def modify_accis(
    idf,
    comfort_standard: Optional[int] = None,
    category: Optional[Number] = None,
    category_cooling_offset: Optional[Number] = None,
    category_heating_offset: Optional[Number] = None,
    comfort_mode: Optional[Number] = None,
    setpoint_accuracy: Optional[Number] = None,
    custom_cooling_upper_limit: Optional[Number] = None,
    custom_cooling_lower_limit: Optional[Number] = None,
    custom_heating_upper_limit: Optional[Number] = None,
    custom_heating_lower_limit: Optional[Number] = None,
    custom_slope: Optional[Number] = None,
    custom_intercept: Optional[Number] = None,
    custom_cooling_offset: Optional[Number] = None,
    custom_heating_offset: Optional[Number] = None,
    cooling_season_start: Optional[Union[int, str]] = None,
    cooling_season_end: Optional[Union[int, str]] = None,
    hvac_mode: Optional[int] = None,
    ventilation_control: Optional[int] = None,
    opening_factor_max_temp_diff: Optional[Number] = None,
    opening_factor_min_temp_diff: Optional[Number] = None,
    min_opening_factor: Optional[Number] = None,
    ventilation_setpoint_offset: Optional[Number] = None,
    min_outdoor_temp_offset: Optional[Number] = None,
    max_wind_speed: Optional[Number] = None,
    setpoint_tolerance: Optional[Number] = None,
    zone_arguments: Optional[Dict[str, Dict[str, Any]]] = None,
    custom_outdoor_metric: Optional[Union[str, int]] = None,
    custom_alpha: Optional[Number] = None,
    custom_days: Optional[int] = None,
    epw: Optional[Union[str, os.PathLike]] = None,
    heating_setpoint_minimum: Optional[Number] = None,
    cooling_setpoint_maximum: Optional[Number] = None,
    custom_regimes: Optional[Sequence[CustomRegime]] = None,
    static_heating_setpoint: Optional[Number] = None,
    static_cooling_setpoint: Optional[Number] = None,
    drift_mode: Optional[str] = None,
    max_drift_rate: Optional[Number] = None,
    alpha_indoor: Optional[Number] = None,
    delta_cool: Optional[Number] = None,
    delta_heat: Optional[Number] = None,
    initial_T_rm_in: Optional[Number] = None,  # noqa: N803
    mixed_mode_control: Optional[str] = None,
    hvac_off_with_windows_open: Optional[bool] = None,
) -> None:
    """Set the arguments of the ACCIS of an IDF object (one value of each argument of :class:`AddAccis`), in all
    its occupied zones or, with ``zone_arguments``, in some of them.

    Each zone has its arguments in the EMS program SetInputData_<zone>. The arguments that are not given (None) keep
    the values that each zone has: those of the last call, or those of the output IDF of :class:`AddAccis` (before accim
    1.2.0, most of them went back to their defaults in every call). Two sets of values are not kept, since nobody gave
    them: in the first call after :func:`add_accis_to_idf`, a zone whose inputs are still those of that function gets
    the initial values of the arguments not given (:data:`INITIAL_ARGUMENTS`: a tolerance of 0.1 K, a minimum outdoor
    temperature offset of 50 K, a custom model of zeros...), except the comfort standard, category, comfort mode and
    HVAC mode; and a zone of an output IDF without ventilation (HVAC mode 0) that gets ``hvac_mode`` 1 or 2 gets those
    of the ventilation.

    The ventilation control has a default for each HVAC mode: 0 with natural ventilation, and 4, the automatic opening
    of the windows, in mixed mode (since 2026-12-31). A zone gets it in that first call, and also when the call gives it
    another ``hvac_mode`` and it has the default of the one that it had, unless the call gives ``ventilation_control``.
    Nothing tells that default from the same value given in another call, so a warning names the zones that go from 0
    to 4 in this way. Another one names the openings with which the automatic opening does not settle, if the call gives
    it to their zones (:func:`accim.sim.ems.auto_opening.openings_out_of_proportion`).

    If the call gives a comfort standard, a category or a comfort mode, the three that each zone then has are checked
    as :class:`AddAccis` checks those of ``zone_arguments``, before anything changes: to change the comfort standard for
    one with other categories, give the category in the same call (the zones that keep a comfort standard defined by its
    data that is not registered in the session are not checked). So are the HVAC mode and the ventilation control in the
    models in mixed mode. The setpoints are set in each timestep by the subprograms of the comfort standard
    (SetAST_Master), so these arguments can also be changed later in the programs SetInputData_<zone>, except the
    comfort standard in the output IDFs of :class:`AddAccis`, which only have the EMS code of the comfort standards of
    their zones: this function adds that of the comfort standards that it sets (the models of :func:`add_accis_to_idf`
    have that of all of them), and those whose outdoor metric the EMS calculates (4, 5, 6, 9, 13 to 16 and 21), which
    also need its EMS code, which this function adds: in a model without it, a zone whose program is edited to
    ``set ComfStand = 9``, for instance, stops EnergyPlus (``Tout_metric`` is not initialised). Nor can
    ``ventilation_control`` be changed there in a zone that has the automatic opening (4) or is to have it, nor
    ``mixed_mode_control``: their programs, which this function writes from those inputs, do not read them, so another
    value written by hand in a zone that has them changes nothing, without a message, until the next call of this
    function. The lines of the EMS programs of the model are indented inside the blocks IF and WHILE.

    The outdoor metric of the custom model (``custom_outdoor_metric``, ``custom_alpha`` and ``custom_days``, see
    :class:`AddAccis`) keeps its value if it is None (the models without its EMS code have 'pmot'). If one of them (or
    ``epw``) is given, here or in ``zone_arguments``, the model gets the EMS code of the outdoor metric if it has the
    code of the custom model and a zone has a metric other than 'pmot' (and loses it otherwise), and its programs are
    written again: with ``epw``, they begin with the values of the weather file; without it, with the running mean of
    ASHRAE 55 of EnergyPlus (:func:`accim.sim.ems.outdoor_metric.set_outdoor_metric_code`). The zones of JPN Rijal and
    JPN Aqilah 2025 (comfort standards 3 and 23) use the running mean of EN 16798-1 with α = 0.8 that the EMS calculates
    if ``epw`` is given or the programs of the outdoor metric of the model begin with the values of a weather file, and
    the RMOT of EnergyPlus otherwise (with a warning if this call gives them one of these comfort standards; see
    :class:`AddAccis`). A call without ``epw`` that writes those programs again (one that gives an outdoor metric, here
    or in ``zone_arguments``, also to another zone) loses the values of the weather file with which they began: the
    zones of JPN Rijal and JPN Aqilah 2025 then read the RMOT of EnergyPlus again, with the same warning, and their
    outdoor metric is not one of those of the warning of the metrics that begin with PMOT (finding A25 of the self-audit
    of 2026-11-11); give ``epw`` in that call to keep the running mean of the weather file. The zones of the comfort
    standards whose outdoor metric EnergyPlus does not calculate (4, 5, 6, 9, 13 to 16 and 21; see :class:`AddAccis`)
    always have the EMS code of the outdoor metric, which begins with the values of ``epw`` or, without it, with the
    running mean of ASHRAE 55 of EnergyPlus, with the warning of the outdoor metrics that the EMS calculates.

    The models of earlier versions of accim, which have one program SetInputData for all the zones, can only have
    the same arguments in all the zones, and they get the subprograms of this version where they behave
    differently (those of ESP CTE and INT ISO7730 set the setpoints whatever the comfort mode is). Their custom model
    only has the outdoor metric 'pmot', their setpoints have neither minimum nor maximum, and their comfort standards
    read the mean outdoor temperatures of their version (PMOT in 3 to 6, 9, 13 to 16 and 21: they have no EMS code of
    the outdoor metric) and have its applicability limits.

    The models of accim 1.0 and 1.1, which have the programs of each zone, keep the EMS code of their comfort standards
    too, with the mean outdoor temperatures and the applicability limits of their version, so their results are still
    those of that version: ``epw`` changes nothing in the zones of 3 to 6, 9, 13 to 16 and 21 (with a warning). If a
    zone gets a comfort standard whose code the model does not have, the code of all of them is written again, and it
    is that of this version: the setpoints of the other zones can change (with a warning that names those of their
    comfort standards whose code is not the same: 3 to 10, 13 to 16, 18, 20 and 21, with some of their comfort modes).
    To have the setpoints of this version, add the ACCIS with it to the model without them.

    The minimum heating setpoint and the maximum cooling setpoint (``heating_setpoint_minimum`` and
    ``cooling_setpoint_maximum``, see :class:`AddAccis`) keep their values if they are None (the models without them
    have none): a number, here or in ``zone_arguments``, gives it to the zones, with the program
    ApplySetpointLimits_<zone> and, in mixed mode, ApplyLimitsVST_<zone>, which keeps the ventilation setpoint between
    the setpoints (:func:`accim.sim.ems.setpoint_limits.set_setpoint_limits_code`). They bound the
    setpoint temperatures of the ACCIS: those without the tolerance, with the minimum and the maximum, and those of the
    thermostats, with the minimum plus the tolerance of the setpoints and the maximum minus it (finding A19 of the
    self-audit of 2026-11-11), so the maximum of each zone must be at least twice its tolerance (``setpoint_tolerance``
    of this call, or the one that it has) above its minimum, also those that the zones keep; the zones controlled by
    the thermostats of the
    PMV (``setpoint_type`` 'pmv', or :mod:`accim.sim.pmv_index`) do not use them. A model with them, given ``epw``,
    warns of the zones whose minimum, as their thermostat gets it, is at or above the cooling setpoint of their comfort
    model, or whose maximum is at or below its heating setpoint, in some timestep of its run period
    (:func:`accim.sim.ems.setpoint_limits.warn_crossed_setpoint_limits`); with ``epw`` or without it, also of those that
    cross on the design days with which EnergyPlus sizes the HVAC systems or that it simulates, and in the warm-up days
    of the run period.

    The static setpoints of JPN Aqilah 2025 (``static_heating_setpoint`` and ``static_cooling_setpoint``, see
    :class:`AddAccis`) keep their values if they are None: a number, here or in ``zone_arguments``, gives it to the
    zones whose comfort standard is JPN Aqilah 2025 once the arguments are set (the zones that get that comfort
    standard without them have the defaults, 20 and 28 °C), and to those of INT Sun2026 SET (24), which have them in
    the timesteps without the setpoints of its hook or of the feedback of the EMS; the other comfort standards ignore
    them (:mod:`accim.sim.ems.static_setpoints`). Those of each zone must be more than twice its tolerance of the
    setpoints apart, also those that it keeps (since 2027-01-01).

    INT Sun2026 SET (comfort standard 24, since 2026-12-10 in the output IDFs of :class:`AddAccis`) cannot be given to
    a zone that does not have it: its setpoints are those of a hook of the backend of the Python API of EnergyPlus and
    of the feedback of the EMS that follows them, whose objects the model needs (:class:`AddAccis` with that comfort
    standard writes them, and :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` adds them to a model with
    another comfort standard). The category and the comfort mode of its zones are those of its hook, which
    :func:`accim.sim.comfort_hooks.modify_set_setpoints` changes (with ``tsv_limit``, ``set_offset``, ``ems_relaxation``
    and ``ems_slope``), not this function; the other arguments of its zones (the tolerance, the minimum and maximum of
    the setpoints, the HVAC mode, the ventilation...) are changed here as those of any zone. A zone that leaves it for
    another comfort standard keeps the objects of the hook, whose setpoints replace those of its new comfort standard,
    as in a model prepared with ``apply_sun2026_setpoints``.

    The limiter of the drift of the setpoints (``drift_mode``, ``max_drift_rate``, ``alpha_indoor``, ``delta_cool``,
    ``delta_heat`` and ``initial_T_rm_in``, see :class:`AddAccis` and :mod:`accim.sim.ems.drift_limiter`) keeps its
    arguments if they are None (the models without it have none): ``drift_mode``, here or in ``zone_arguments``, gives
    it to the zones (with the arguments given, those that they have, or the defaults), with the program
    ApplyDriftLimiter_<zone> and, in mixed mode, ApplyLimitsVST_<zone>, and the other arguments change those of the
    zones that have it (the other zones ignore them; a ValueError if no zone has it). It cannot be removed.

    ``mixed_mode_control``, here or in ``zone_arguments``, changes what decides when the windows of the zones take over
    from their HVAC systems in mixed mode ('default' or 'rule', see :class:`AddAccis` and
    :mod:`accim.sim.ems.mixed_mode_control`), and their programs with it; if it is None, each zone keeps its own. With
    'default' the zones have the programs of a model without the argument. A zone that the existing HVAC systems cannot
    cool ('ex_mm') gets those of such a zone if it has them since the ACCIS was added, whatever its equipment is now
    (:func:`accim.sim.ems.programs.programs_without_cooling`).

    ``ventilation_control=4``, the automatic opening of the windows (:mod:`accim.sim.ems.auto_opening`), has programs of
    its own too, which the zones get, and lose with another ventilation control.

    ``hvac_off_with_windows_open``, here or in ``zone_arguments``, takes the heating and the cooling of the zones away
    while their windows are open (True, only in mixed mode: the program ApplyHVACoff_<zone>, see :class:`AddAccis` and
    :mod:`accim.sim.ems.hvac_off`), or gives them back (False, with which the zones have the programs of before); if it
    is None, each zone stays as it is. It is of ``mixed_mode_control='default'``: the zones with 'rule' always have
    neither heating nor cooling with their windows open, whatever it says.

    Both ``mixed_mode_control`` (but 'default') and ``hvac_off_with_windows_open`` act through the setpoint temperatures
    of the ACCIS, which a zone that a thermal comfort (Fanger) thermostat controls does not follow (those of
    ``setpoint_type='pmv'``, or of the setpoints of :mod:`accim.sim.apmv`): a call that gives one of them to such a zone
    is a ValueError since 2026-12-26, before anything changes (:mod:`accim.sim.ems.thermal_comfort_zones`; until then
    this function wrote them there, where they do nothing). The zones without such a thermostat can get them with
    ``zone_arguments``, and a call that takes the option away, or that does not give it, is not refused. The other
    arguments of the setpoints are in the outputs of those zones and do not change their heating nor their cooling: a
    warning says it since 2027-01-01.

    The regimes of the custom model (``custom_regimes``, see :class:`AddAccis`) are kept if it is None: a list gives
    them to the zones whose comfort standard is the custom model (99) once the arguments are set, and removes them
    from the other zones (:func:`accim.sim.ems.custom_regimes.set_custom_regimes`); an empty list removes them from
    all the zones. The zones whose comfort standard changes keep their regimes otherwise, which only the custom model
    uses, unless a regime has its own outdoor metric, which would replace the outdoor metric of the zone (Tout_metric)
    that other comfort standards read: then they are removed. The zones of the comfort standards of the registry with
    regimes (:mod:`accim.sim.standards`) get those of their comfort standard, and lose them when they get another one
    (:func:`accim.sim.ems.custom_regimes.set_standard_regimes`).

    :param setpoint_tolerance: The tolerance of the setpoints, or None to keep that of each zone.
    :param zone_arguments: The arguments of some zones, which replace those of the call in these zones:
        ``{zone: {argument: value}}``, for instance
        ``{'Block1:Zone1': {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}}`` (see :class:`AddAccis`). An
        argument that is None in the call and is not given for a zone keeps its value in the zone.
    :param custom_outdoor_metric: The outdoor metric of the custom model (see :class:`AddAccis`), or None to keep it.
    :param custom_alpha: The alpha of 'rmot_alpha', or None to keep it.
    :param custom_days: The days of 'ndrm', or None to keep them.
    :param epw: The weather file with which the outdoor metric of the custom model, and those of the comfort standards
        that have one, begin (see :class:`AddAccis`).
    :param heating_setpoint_minimum: The minimum heating setpoint (°C), or None to keep it.
    :param cooling_setpoint_maximum: The maximum cooling setpoint (°C), or None to keep it.
    :param custom_regimes: The regimes of the custom model (see :class:`AddAccis`), or None to keep them; an empty
        list removes them.
    :param static_heating_setpoint: The static heating setpoint of JPN Aqilah 2025 and of INT Sun2026 SET (°C), or
        None to keep it.
    :param static_cooling_setpoint: The static cooling setpoint of JPN Aqilah 2025 and of INT Sun2026 SET (°C), or
        None to keep it.
    :param drift_mode: The limiter of the drift of the setpoints, 'rate' or 'window', or None to keep it ('window' is
        an experimental mode, with a warning when a zone gets it: see :class:`AddAccis`).
    :param max_drift_rate: 'rate': the largest change of the setpoints from one day to the next (K/day), or None to
        keep it.
    :param alpha_indoor: 'window': the weight of the running mean of the day before, or None to keep it.
    :param delta_cool: 'window': the largest distance of the setpoints above T_rm_in (K), or None to keep it.
    :param delta_heat: 'window': the largest distance of the setpoints below T_rm_in (K), or None to keep it.
    :param initial_T_rm_in: 'window': the first T_rm_in (°C), or None to keep it.
    :param mixed_mode_control: Mixed mode: 'default' or 'rule' (see :class:`AddAccis`), or None to keep that of each
        zone.
    :param hvac_off_with_windows_open: Mixed mode: True for neither heating nor cooling in a zone while its windows are
        open, False for the programs without it, or None to keep what each zone has.
    :raises ValueError: If the model has no ACCIS, one of the arguments that are one number is something else,
        setpoint_accuracy is not greater than 0 or is above 10000000, a zone would have a min_opening_factor that is not
        between 0 and 1 or an opening_factor_max_temp_diff that is not above its opening_factor_min_temp_diff,
        the call gives a zone with the custom model a lower limit of the outdoor temperature above its upper one (since
        2026-12-31; a warning if the zone has one of the two, which another call can change),
        zone_arguments is not valid
        (or is given for a model of an earlier version of accim), a zone would have a category or a comfort mode that
        its comfort standard does not have, an argument of the outdoor metric is not valid (or is
        not 'pmot' in a model of an earlier version of accim), 'monthly_mean' has no weather file, a minimum or a
        maximum is not valid (or is given for a model of an earlier version of accim), the static setpoints of a zone
        of JPN Aqilah 2025 or of INT Sun2026 SET are not valid, the regimes are not valid (or no zone has the custom
        model, or a condition 'hvac_off' or 'hvac_on' is given without mixed mode, or for a model of an earlier version
        of accim), the arguments of the limiter of the drift are not valid (or no zone has or gets it, or they are
        given for a model of an earlier version of accim), mixed_mode_control is not valid (or the model is not in
        mixed mode, or its programs of mixed mode are not those of this version of accim), hvac_off_with_windows_open is
        neither True nor False (or is True for a
        model that is not in mixed mode, or of an earlier version of accim), a zone with a thermal comfort (Fanger)
        thermostat would get mixed_mode_control or hvac_off_with_windows_open, a zone would get comfort standard 24
        (INT Sun2026 SET), or another category or comfort mode in a zone that has it, or the model has EMS objects of
        its own whose names it cannot share with those that this call adds (:mod:`accim.sim.ems.own_names`, since
        2026-12-29).
    """
    call = dict(locals())
    arguments = dict(
        comfort_standard=comfort_standard, category=category, category_cooling_offset=category_cooling_offset,
        category_heating_offset=category_heating_offset, comfort_mode=comfort_mode,
        setpoint_accuracy=setpoint_accuracy, custom_cooling_upper_limit=custom_cooling_upper_limit,
        custom_cooling_lower_limit=custom_cooling_lower_limit, custom_heating_upper_limit=custom_heating_upper_limit,
        custom_heating_lower_limit=custom_heating_lower_limit, custom_slope=custom_slope,
        custom_intercept=custom_intercept, custom_cooling_offset=custom_cooling_offset,
        custom_heating_offset=custom_heating_offset, cooling_season_start=cooling_season_start,
        cooling_season_end=cooling_season_end, hvac_mode=hvac_mode, ventilation_control=ventilation_control,
        opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff, min_opening_factor=min_opening_factor,
        ventilation_setpoint_offset=ventilation_setpoint_offset, min_outdoor_temp_offset=min_outdoor_temp_offset,
        max_wind_speed=max_wind_speed, setpoint_tolerance=setpoint_tolerance,
    )
    given_numbers = as_numbers({name: value for name, value in arguments.items() if value is not None
                                and name not in ('cooling_season_start', 'cooling_season_end')})
    # (the others, such as the category, are one of a list, with their own check)
    arguments.update({name: given_numbers[name] for name in NUMBER_ARGUMENTS if name in given_numbers})
    setpoint_tolerance = arguments['setpoint_tolerance']
    if 'setpoint_accuracy' in given_numbers:
        check_setpoint_accuracy(given_numbers['setpoint_accuracy'])
    programs = _programs(idf)
    zone_programs = input_programs(idf)
    outdoor_metric = {name: value for name, value in zip(_OUTDOOR_METRIC_ARGUMENTS,
                                                         (custom_outdoor_metric, custom_alpha, custom_days))
                      if value is not None}
    limits = {name: value for name, value in zip(_SETPOINT_LIMIT_ARGUMENTS,
                                                 (heating_setpoint_minimum, cooling_setpoint_maximum))
              if value is not None}
    statics = {name: value for name, value in zip(STATIC_SETPOINT_ARGUMENTS,
                                                  (static_heating_setpoint, static_cooling_setpoint))
               if value is not None}
    regimes = None if custom_regimes is None else check_custom_regimes(custom_regimes)
    check_regime_limits(regimes or ())
    drift = {name: value for name, value in zip(DRIFT_ARGUMENTS, (drift_mode, max_drift_rate, alpha_indoor, delta_cool,
                                                                  delta_heat, initial_T_rm_in))
             if value is not None}
    control = {} if mixed_mode_control is None else {CONTROL_ARGUMENT: check_control(mixed_mode_control)}
    hvac_off = {} if hvac_off_with_windows_open is None else {
        HVAC_OFF_ARGUMENT: check_hvac_off(hvac_off_with_windows_open)}
    if not zone_programs:
        if hvac_off.get(HVAC_OFF_ARGUMENT):
            raise ValueError(f'The model has the ACCIS of an earlier version of accim, which has no '
                             f'{HVAC_OFF_ARGUMENT}. Add the ACCIS with this version of accim to the model without it.')
        if resulting_control(control) != 'default':
            raise ValueError('The model has the ACCIS of an earlier version of accim, which has no '
                             'mixed_mode_control. Add the ACCIS with this version of accim to the model without it.')
        if ventilation_control == AUTOMATIC_OPENING:
            raise ValueError(f'The model has the ACCIS of an earlier version of accim, which has no automatic opening '
                             f'of the windows (ventilation_control {AUTOMATIC_OPENING}). Add the ACCIS with this '
                             f'version of accim to the model without it.')
        if drift:
            raise ValueError('The model has the ACCIS of an earlier version of accim, which has no limiter of the '
                             'drift of the setpoints. Add the ACCIS with this version of accim to the model without '
                             'it.')
        if zone_arguments and 'SetInputData' in programs:
            raise ValueError('The model has the ACCIS of an earlier version of accim, whose arguments are the same in '
                             'all the zones (program SetInputData). To give the arguments of each zone, add the ACCIS '
                             'with this version of accim to the model without it.')
        if custom_outdoor_metric is not None and metric_code(custom_outdoor_metric) != 0:
            raise ValueError('The model has the ACCIS of an earlier version of accim, whose custom model only has the '
                             "outdoor metric 'pmot'. To use another one, add the ACCIS with this version of accim to "
                             'the model without it.')
        if limits:
            raise ValueError('The model has the ACCIS of an earlier version of accim, whose setpoints have neither '
                             'minimum nor maximum. To give them, add the ACCIS with this version of accim to the model '
                             'without it.')
        if regimes:
            raise ValueError('The model has the ACCIS of an earlier version of accim, whose custom model has one '
                             'regime. To give several, add the ACCIS with this version of accim to the model without '
                             'it.')
        if comfort_standard is not None and hook_comfort_standard_error(comfort_standard) is not None:
            raise ValueError(f'modify_accis cannot give comfort standard {comfort_standard} to the zones of a model: '
                             f'{hook_comfort_standard_error(comfort_standard)}.')
        if comfort_standard is not None and definition_of(comfort_standard) is not None:
            raise ValueError(f'The model has the ACCIS of an earlier version of accim, which does not have the EMS '
                             f'code of the comfort standard {comfort_standard} (JPN Aqilah 2025, and those defined by '
                             f'their data, are new in accim 1.2.0). To use it, add the ACCIS with this version of '
                             f'accim to the model without it.')
        _modify_accis_of_earlier_versions(idf, programs, **arguments)
        indent_programs(idf)
        return
    missing = [n for n in ('SetAST', 'ApplyCAT', 'SetComfTemp', 'SetAppLimits') if n not in programs]
    if missing:
        raise ValueError(f'The model has no EMS programs {missing}. Add the ACCIS first with add_accis_to_idf().')
    zones = check_zone_arguments(zone_arguments)
    resolved: Dict[str, Dict[str, Any]] = {}
    if zones:
        resolved = resolve_zone_arguments(zones, zone_names(resolve_targets(idf), list(zone_programs)))
    _check_hook_standard_zones(zone_programs, comfort_standard, category, comfort_mode, resolved)
    mixed_mode = 'SetVST' in programs
    to_automatic_opening = []
    if mixed_mode:
        # The ventilation control that nobody has given, as if the call gave it to the zone
        for zone, program in zone_programs.items():
            current = read_inputs(program)
            control_of_mode = _default_ventilation_control(idf, zone, current,
                                                           {**arguments, **resolved.get(zone, {})})
            if control_of_mode is not None:
                resolved.setdefault(zone, {})['ventilation_control'] = control_of_mode
                if control_of_mode == AUTOMATIC_OPENING and not _has_the_inputs_of_the_start(current):
                    to_automatic_opening.append(zone)
    regimes_after = dict.fromkeys(zone_programs, regimes) if regimes is not None else custom_regimes_of(idf)
    for zone, program in zone_programs.items():
        given, current = {**arguments, **resolved.get(zone, {})}, read_inputs(program)
        _check_resulting_arguments(current, given, mixed_mode, zone)
        _check_resulting_opening_factor(current, given, zone)
        check_outdoor_limits(given, zone)
        if not has_regime_always(regimes_after.get(zone)):
            _check_given_custom_limits({**current, **{_CUSTOM_LIMIT_VARIABLES[name]: value for name, value in
                                                      _start_arguments(current, given).items()
                                                      if name in _CUSTOM_LIMIT_VARIABLES}}, given, zone)
    metric_given = (bool(outdoor_metric) or epw is not None
                    or any(name in own for own in resolved.values() for name in _OUTDOOR_METRIC_ARGUMENTS))
    if metric_given:
        epw = _check_zone_outdoor_metrics(zone_programs, outdoor_metric, resolved, epw)
    limits_given = bool(limits) or any(name in own for own in resolved.values() for name in _SETPOINT_LIMIT_ARGUMENTS)
    # Also the limits that the zones keep, with the tolerance of the setpoints that they get (finding A19 of the
    # self-audit of 2026-11-11: the thermostats get them with the tolerance)
    _check_zone_setpoint_limits(zone_programs, limits, resolved, setpoint_tolerance)
    _check_zone_static_setpoints(zone_programs, statics, arguments, resolved)
    if regimes:
        _check_zone_custom_regimes(idf, zone_programs, regimes, comfort_standard, resolved)
    drift_given = bool(drift) or any(name in own for own in resolved.values() for name in DRIFT_ARGUMENTS)
    if drift_given:
        _check_drift_arguments(drift, resolved)
        if not any('DriftMode' in read_inputs(program) or {**drift, **resolved.get(zone, {})}.get('drift_mode')
                   for zone, program in zone_programs.items()):
            raise ValueError('The arguments of the limiter of the drift of the setpoints need drift_mode: no zone has '
                             'the limiter, nor gets it in this call.')
    # What decides when the windows take over from the HVAC system in each zone after this call
    check_no_changeover(idf)
    check_arguments_of_zones(control, resolved)
    given_control = {zone: {name: value for name, value in {**control, **resolved.get(zone, {})}.items()
                            if name == CONTROL_ARGUMENT} for zone in zone_programs}
    control_given = any(given_control.values())
    own_inputs = {zone: read_inputs(program) for zone, program in zone_programs.items()}
    controls = {zone: resulting_control(own, own_inputs[zone]) for zone, own in given_control.items()}
    if control_given and not mixed_mode and set(controls.values()) - {'default'}:
        raise ValueError("mixed_mode_control 'rule' needs a model in mixed mode (the script types 'vrf_mm' and "
                         "'ex_mm').")
    # The zones with the automatic opening of the windows after this call (accim.sim.ems.auto_opening), whose programs
    # depend on what decides when they open
    given_controls = {zone: resolved.get(zone, {}).get('ventilation_control', ventilation_control)
                      for zone in zone_programs}
    automatic = [zone for zone, given in given_controls.items() if mixed_mode and AUTOMATIC_OPENING == (
        own_inputs[zone].get('VentCtrl') if given is None else given)]
    if control_given or automatic:
        # The programs of the zones that get one of them must be those of this version of accim: checked before
        # anything changes, so that a call that cannot write it leaves the model as it was
        check_control_code(idf, controls, automatic)
    hvac_off_given = bool(hvac_off) or any(HVAC_OFF_ARGUMENT in own for own in resolved.values())
    if _check_hvac_off(hvac_off.get(HVAC_OFF_ARGUMENT), resolved) and not mixed_mode:
        raise ValueError(f"{HVAC_OFF_ARGUMENT} needs a model in mixed mode (the script types 'vrf_mm' and 'ex_mm').")
    # Both act through the setpoint temperatures of the ACCIS, which a zone with a thermal comfort (Fanger) thermostat
    # does not follow: refused in the zones that get them in this call, before anything changes (decided by the author
    # on 2026-12-26, accim.sim.ems.thermal_comfort_zones; AddAccis refuses them with setpoint_type='pmv', and until
    # that day this function took them). A call that takes the option away, or does not give it, is not refused
    check_options_of_fanger_zones(idf, {
        CONTROL_ARGUMENT: [zone for zone, own in given_control.items() if own and controls[zone] != 'default'],
        HVAC_OFF_ARGUMENT: [zone for zone in zone_programs
                            if {**hvac_off, **resolved.get(zone, {})}.get(HVAC_OFF_ARGUMENT)]})
    # The other setpoints do not reach their heating and cooling either: said since 2027-01-01, and not refused, since
    # the outputs of the ACCIS read them
    setpoints = {**arguments, **limits, **statics, **drift, **outdoor_metric, 'custom_regimes': regimes}
    warn_unused_setpoints(idf, [zone for zone in zone_programs
                                if gives_setpoints({**setpoints, **resolved.get(zone, {})})])
    # The window of the limiter of each zone with it, after this call, against its tolerance of the setpoints (finding
    # A9 of the self-audit of 2026-11-11), before anything changes
    for zone, program in zone_programs.items():
        current = read_inputs(program)
        own = {**drift, **{name: value for name, value in resolved.get(zone, {}).items() if name in DRIFT_ARGUMENTS}}
        mode = own.get('drift_mode')
        if (mode == 'window') if mode is not None else current.get('DriftMode') == DRIFT_MODES['window']:
            check_window_width(own.get('delta_heat', current.get('DeltaHeat', DRIFT_DEFAULTS['delta_heat'])),
                               own.get('delta_cool', current.get('DeltaCool', DRIFT_DEFAULTS['delta_cool'])),
                               _zone_tolerance(resolved.get(zone, {}), setpoint_tolerance, current), where=zone)
    # The window is an experimental mode: a warning when the call gives it to a zone (finding A8 of the self-audit of
    # 2026-11-11), not for the zones that keep it
    _warn_window_drift_mode(drift, resolved)
    if to_automatic_opening:
        # Nothing tells a default from the same value given in another call (finding F2 of the review of 2026-12-31)
        warnings.warn(f'The zones {to_automatic_opening} had ventilation control 0, the default of the HVAC mode that '
                      f'they leave, and get that of mixed mode, {AUTOMATIC_OPENING} (the automatic opening of the '
                      f'windows). To keep 0, give ventilation_control=0 in the call that changes hvac_mode.',
                      UserWarning, stacklevel=find_stack_level())
    if mixed_mode:
        def after_the_call(zone, argument, variable):
            value = resolved.get(zone, {}).get(argument)
            value = arguments[argument] if value is None else value
            return own_inputs[zone].get(variable) if value is None else value

        _warn_unused_opening_factor(arguments, resolved, {
            zone: uses_opening_factor(after_the_call(zone, 'hvac_mode', 'HVACmode'),
                                      after_the_call(zone, 'ventilation_control', 'VentCtrl'))
            for zone in zone_programs})
        # (of the zones to which the call gives the automatic opening, not of those that keep it)
        given_it = [zone for zone in automatic if after_the_call(zone, 'hvac_mode', 'HVACmode') == 2
                    and (given_controls[zone] is not None or own_inputs[zone].get('HVACmode') != 2)]
        warn_openings_out_of_proportion(
            name for names in _openings_out_of_proportion(idf, given_it).values() for name in names)
    # Whether the programs of the outdoor metric begin with the values of a weather file before the changes (finding
    # A25 of the self-audit of 2026-11-11: the zones of JPN Rijal and JPN Aqilah 2025 read RMOT again if the call loses
    # them)
    began_with_weather_file = begins_with_weather_file(idf)
    # The comfort standard of each zone before the changes: the zones that leave a comfort standard with regimes lose
    # them (accim.sim.ems.custom_regimes.set_standard_regimes)
    previous = {zone: read_inputs(program).get('ComfStand') for zone, program in zone_programs.items()}
    left_built_in_metric = False
    # The comfort standards of the model whose EMS code is that of accim 1.0 or 1.1, and those whose code stays in this
    # call
    earlier_code = standards_of_earlier_versions(idf)

    def after(zone: str, program) -> Dict[str, Any]:
        # The comfort standard, the category and the comfort mode of a zone after the call
        own, inputs = resolved.get(zone, {}), read_inputs(program)
        return {name: next((value for value in (own.get(argument), given_value) if value is not None), inputs.get(name))
                for name, argument, given_value in (('ComfStand', 'comfort_standard', comfort_standard),
                                                    ('CAT', 'category', category),
                                                    ('ComfMod', 'comfort_mode', comfort_mode))}

    earlier = _earlier_code_that_stays(idf, earlier_code,
                                       [after(zone, program) for zone, program in zone_programs.items()], epw)
    # The EMS objects of its own that the model cannot share with the EMS code of this call, before anything changes
    check_own_ems_names(idf, lambda model: modify_accis(**{**call, 'idf': model}))
    # The values of the weather file with which the running means begin: those of the zones whose alpha changes are
    # calculated again
    began = initial_running_means(idf)
    for zone, program in zone_programs.items():
        current = read_inputs(program)
        given = {**{name: value for name, value in arguments.items() if value is not None}, **outdoor_metric, **limits,
                 **statics, **control, **hvac_off, **resolved.get(zone, {})}
        values = input_values({**_start_arguments(current, given), **given})
        # The limiter of the drift: its arguments given, or those of the zone (accim.sim.ems.drift_limiter)
        values = {name: value for name, value in values.items() if name not in DRIFT_INPUTS}
        values.update(drift_inputs({name: value for name, value in {**drift, **resolved.get(zone, {})}.items()
                                    if name in DRIFT_ARGUMENTS}, current))
        # (a zone with mixed_mode_control='default' does not have its input: accim.sim.ems.mixed_mode_control)
        if given_control[zone] and CONTROL_INPUT not in values:
            remove_inputs(program, [CONTROL_INPUT])
        # The zones that keep a comfort standard with its own outdoor metric keep it: those defined by their data
        # (accim.sim.standards), and the built-in ones of accim.sim.ems.standard_lines.BUILT_IN_METRICS
        own_metric = own_metric_inputs(current.get('ComfStand')) if 'ComfStand' not in values else None
        if int(values.get('ComfStand', previous[zone])) in earlier:
            # Its code reads PMOT: nothing would read the inputs of its outdoor metric
            values = {name: value for name, value in values.items() if name not in OUTDOOR_METRIC_INPUTS}
        elif own_metric is not None:
            values.update(own_metric)
        elif 'ComfStand' in values:
            # The zones that leave a comfort standard with its own outdoor metric (IND IMAC R 7DRM, 9, for instance) for
            # another one without it do not keep its outdoor metric, nor its alpha or its days (the custom model would
            # inherit them): those of 'pmot', unless the call gives them others
            left = left_metric_inputs(current.get('ComfStand'), values['ComfStand'], current)
            if left is not None:
                values.update({name: value for name, value in left.items() if name not in values})
                # (not JPN Rijal and JPN Aqilah 2025: the model keeps the programs that begin with the values of its
                # weather file, which their zones read again if they come back in a call without epw)
                left_built_in_metric |= int(current['ComfStand']) not in WEATHER_FILE_METRICS
        not_set = set_inputs(program, values)
        # The inputs of the outdoor metric of the models without its EMS code, and the minimum and maximum of the
        # setpoints of the zones without them
        new_lines = [f'set {name} = {values[name]}' for name in not_set
                     if name in OUTDOOR_METRIC_INPUTS or name in SETPOINT_LIMIT_INPUTS or name in DRIFT_INPUTS
                     or name == CONTROL_INPUT]
        # The static setpoints of the zones of JPN Aqilah 2025 (or of INT Sun2026 SET) without them: those given, or
        # the defaults
        if has_static_setpoints(values.get('ComfStand', current.get('ComfStand'))):
            new_lines += [f'set {name} = {values.get(name, default)}'
                          for name, default in zip(STATIC_SETPOINT_INPUTS, STATIC_SETPOINT_DEFAULTS)
                          if name not in current]
        # The call gives, on purpose, the values that this function takes for those that nobody gave: a mark, so that
        # the next calls keep them
        after = read_inputs(program)
        if any(name in given and value != given[name]
               for name, value in _start_arguments(after, {'hvac_mode': 2}).items()):
            new_lines.append(f'set {_GIVEN_MARK} = 1')
        if new_lines:
            set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:]] + new_lines)
        if HVAC_OFF_ARGUMENT in given:
            set_hvac_off_input(program, check_hvac_off(given[HVAC_OFF_ARGUMENT]))
    if limits_given:
        set_setpoint_limits_code(idf)
    if drift_given:
        set_drift_limiter_code(idf, _ems_output_frequencies(idf))
    if control_given or hvac_off_given or has_automatic_opening(idf):
        set_mixed_mode_control_code(idf, _ems_output_frequencies(idf))
    regimes_changed = False
    if regimes is not None:
        set_custom_regimes(idf, regimes)
    else:
        # The regimes of the comfort standards of the registry with regimes (task H5 of the review of accim 1.2.0)
        regimes_changed = set_standard_regimes(idf, previous)
    # The zones that this call gives the custom model without its coefficients (those of its regimes are in them)
    with_regimes = {zone.upper(): own for zone, own in custom_regimes_of(idf).items()}
    _warn_custom_model_without_coefficients({
        zone: {'custom_intercept': inputs.get('n'), **_custom_limits_of(inputs),
               **{name: inputs.get(variable) for name, variable in _CUSTOM_OFFSET_VARIABLES.items()}}
        for zone, inputs in ((zone, read_inputs(program)) for zone, program in zone_programs.items())
        if zone.upper() not in with_regimes and CUSTOM_COMFORT_STANDARD == resolved.get(zone, {}).get(
            'comfort_standard', comfort_standard)})
    _warn_crossed_custom_limits({
        zone: read_inputs(program) for zone, program in zone_programs.items()
        if not has_regime_always(with_regimes.get(zone.upper()))
        and _gives_custom_limits({**arguments, **resolved.get(zone, {})})})
    _warn_code_written_again(idf, previous)
    add_comfort_standard_code(idf, zone_comfort_standards(idf), epw)
    # The comfort standards whose outdoor metric the EMS calculates (or with regimes) need its EMS code, and the zones
    # of JPN Rijal and JPN Aqilah 2025 that of the outdoor metric of the weather file (finding B4-1 of accim 1.2.0)
    registered_metric = bool({int(n) for n in zone_comfort_standards(idf)} & outdoor_metric_standards())
    weather_zones = weather_file_zones(idf)
    # The regimes can have their own outdoor metric (task H5 of the review of accim 1.2.0); and the model loses the EMS
    # code of the outdoor metric if its last zone with a comfort standard that needs it left it
    if (metric_given or registered_metric or weather_zones or regimes is not None or regimes_changed
            or left_built_in_metric):
        enabled = outdoor_metric_needed(idf, code_comfort_standards(idf), epw)
        set_outdoor_metric_code(idf, enabled, epw, rewrite=metric_given)
    set_initial_running_means(idf, began)
    # (those of accim 1.0 and 1.1 whose code this call has written again begin to read RMOT too)
    given_standards = {comfort_standard, *(own.get('comfort_standard') for own in resolved.values()),
                       *((earlier_code - earlier) & {int(n) for n in zone_comfort_standards(idf)})}
    if weather_zones and not begins_with_weather_file(idf):
        if began_with_weather_file:
            # The call has written the programs of the outdoor metric again, without the weather file: the zones of
            # JPN Rijal and JPN Aqilah 2025, which read the running mean of the weather file, read RMOT again (finding
            # A25 of the self-audit of 2026-11-11: before, without this warning unless the call gave them the comfort
            # standard)
            _warn_rmot_start({int(n) for n in zone_comfort_standards(idf)} & set(WEATHER_FILE_METRICS),
                             _RMOT_START_LOST)
        elif given_standards & set(WEATHER_FILE_METRICS):
            _warn_rmot_start(given_standards & set(WEATHER_FILE_METRICS))
    if has_setpoint_limits(idf):
        warn_crossed_setpoint_limits(idf, epw)
    # The running mean of CEN 15251 of EnergyPlus 9.5 and before (accim.sim.ems.running_mean)
    warn_running_mean_of_model(idf)
    indent_programs(idf)


def _warn_code_written_again(idf, before: Mapping[str, Any]) -> None:
    """Warn that the setpoints of some zones can change in a call of :func:`modify_accis` that gives another zone a
    comfort standard whose EMS code the model does not have: the code of all its comfort standards is written again
    with this version of accim, and that of a model of an earlier version is not the same
    (:func:`accim.sim.ems.programs.standards_with_other_setpoints`).

    :param before: The comfort standard of each zone before the call.
    """
    if zone_comfort_standards(idf) <= subprogram_comfort_standards(idf) - standards_without_setpoints(idf):
        return
    comfort_modes: Dict[int, set] = {}
    ventilated: Dict[int, set] = {}
    with_setpoints = subprogram_comfort_standards(idf) - standards_without_setpoints(idf)
    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        number, mode = int(inputs['ComfStand']), inputs.get('ComfMod', 0)
        if number == int(before[zone]) and number in with_setpoints:
            comfort_modes.setdefault(number, set()).add(mode)
            if inputs.get('VentCtrl') in (0, 2, 4):
                ventilated.setdefault(number, set()).add(mode)
    changes = changes_of_the_code(idf, comfort_modes, ventilated)
    if changes:
        warnings.warn(f'The model has the ACCIS of an earlier version of accim, and a zone gets a comfort standard '
                      f'(or a category or comfort mode of it) whose EMS code the model does not have: the code of all '
                      f'its comfort standards is written again with this version of accim.{changes}',
                      stacklevel=find_stack_level())


def _earlier_code_that_stays(idf, earlier: Set[int], after: Sequence[Mapping[str, Any]], epw) -> Set[int]:
    """The comfort standards of a model with the programs of each zone whose EMS code is that of accim 1.0 or 1.1, which
    reads PMOT instead of the mean outdoor temperature of their comfort models
    (:func:`accim.sim.ems.outdoor_metric.standards_of_earlier_versions`), and stays in a call of :func:`modify_accis`:
    all of them, or none if a zone gets a comfort standard whose code the model does not have, since the code of all of
    them is then written again (:func:`_warn_code_written_again`). It warns that the weather file (``epw``) changes
    nothing in the zones whose code stays.

    :param earlier: The comfort standards of the model with that code.
    :param after: The comfort standard, the category and the comfort mode of each zone after the call (``ComfStand``,
        ``CAT`` and ``ComfMod``).
    """
    if not earlier or standards_without_setpoints(idf, after):
        return set()
    after = {int(inputs['ComfStand']) for inputs in after}
    if not after <= subprogram_comfort_standards(idf):
        return set()
    if epw is not None and earlier & after:
        names = ', '.join(f'{COMFORT_STANDARDS[number].label} ({number})' for number in sorted(earlier & after))
        warnings.warn(f'The weather file (epw) changes nothing in the zones of {names}: the model has the ACCIS of '
                      f'accim 1.0 or 1.1, whose code of these comfort standards reads the running mean of ASHRAE 55 of '
                      f'EnergyPlus (PMOT). To have the mean outdoor temperature of their comfort models, add the ACCIS '
                      f'with this version of accim to the model without it.', stacklevel=find_stack_level())
    return earlier


def _check_resulting_opening_factor(current: Mapping[str, Any], given: Mapping[str, Any], zone: str = '') -> None:
    """Check, before :func:`modify_accis` changes anything, the opening factor of the windows that a zone would have
    (:func:`accim.sim.arguments.check_opening_factor`), if one of its arguments is given: with the values that the zone
    has for the others. The models in full air-conditioning do not have these inputs, and nothing is checked.

    :param current: The inputs of the zone (or of the model, in those of an earlier version of accim).
    :param given: The arguments given for the zone, by name.
    :param zone: The zone, for the message.
    """
    variables = {item.argument: item.variable for item in INPUT_VARIABLES if item.argument in OPENING_FACTOR_ARGUMENTS}
    new = {name: given[name] for name in variables if given.get(name) is not None}
    kept = {name: current.get(variable) for name, variable in variables.items() if name not in new}
    if not new or not any(variable in current for variable in variables.values()):
        return
    # (somebody may have written an expression in the program instead of a number)
    if all(isinstance(value, (int, float)) for value in kept.values()):
        check_opening_factor({**kept, **new}, zone)


def _custom_limits_of(inputs: Mapping[str, Any]) -> Dict[str, Any]:
    """The slope and the limits of the custom model of a zone, by the names of their arguments (None without them)."""
    return {name: inputs.get(variable) for name, variable in _CUSTOM_LIMIT_VARIABLES.items()}


def _gives_custom_limits(given: Mapping[str, Any]) -> bool:
    """Whether a call gives a zone something that decides if the limits of its custom model cross each other: the
    comfort standard, the slope or a limit."""
    return any(given.get(name) is not None for name in ('comfort_standard', *_CUSTOM_LIMIT_VARIABLES))


def _check_given_custom_limits(current: Mapping[str, Any], given: Mapping[str, Any], zone: str = '') -> None:
    """Raise a ValueError, before :func:`modify_accis` changes anything, if a call gives a zone with the custom model
    both limits of a setpoint and they cross each other (:func:`accim.sim.arguments.check_custom_limits`). Not if it
    gives one of them, which can cross the one that the zone keeps until the next call gives the other one, as in a
    script that sets one argument after the other: :func:`_warn_crossed_custom_limits` tells it.

    :param current: The inputs of the zone (or of the model, in those of an earlier version of accim), for the comfort
        standard and the slope if the call does not give them.
    :param given: The arguments given for the zone, by name.
    :param zone: The zone, for the message.
    """
    comfort_standard, slope = (current.get(variable) if given.get(name) is None else given[name] for name, variable in (
        ('comfort_standard', 'ComfStand'), ('custom_slope', 'm')))
    if comfort_standard == CUSTOM_COMFORT_STANDARD:
        limits = {name: given.get(name) for name in _CUSTOM_LIMIT_VARIABLES}
        check_custom_limits({**limits, 'custom_slope': slope}, zone)


def _warn_crossed_custom_limits(inputs_of_zones: Mapping[str, Mapping[str, Any]]) -> None:
    """Warn of the zones whose custom model is left by a call of :func:`modify_accis` with limits that cross each other
    (:func:`accim.sim.arguments.crossed_custom_limits`): the call has given one of them, or none, and the zone keeps the
    other one.

    :param inputs_of_zones: The inputs of the zones after the call, by zone ('' for all of them).
    """
    zones_with: Dict[str, List[str]] = {}
    for zone, inputs in inputs_of_zones.items():
        if inputs.get('ComfStand') == CUSTOM_COMFORT_STANDARD:
            for lower, upper in crossed_custom_limits(_custom_limits_of(inputs)).values():
                zones_with.setdefault(f'{lower} is above {upper}', []).append(zone)
    for crossed, zones in zones_with.items():
        warnings.warn(f'In the custom model (comfort standard {CUSTOM_COMFORT_STANDARD})'
                      f'{"" if zones == [""] else f" of the zones {zones}"}, {crossed} after this call: '
                      f'{CROSSED_LIMITS_EFFECT}. Give the other limit too.', UserWarning, stacklevel=find_stack_level())


def _check_resulting_arguments(current: Mapping[str, Any], given: Mapping[str, Any], mixed_mode: bool,
                               zone: str = '') -> None:
    """Check, before :func:`modify_accis` changes anything, the combination of arguments that a zone would have: those
    given and, for those that are None, the ones that it has. The comfort standard, the category and the comfort mode
    are only checked if one of them is given, and so are the HVAC mode and the ventilation control (in the models in
    mixed mode: the others do not use them), so a model that already had another combination can still be changed.

    :param current: The inputs of the zone (:func:`accim.sim.ems.inputs.read_inputs`).
    :param given: The arguments given for the zone, by name.
    :param zone: The zone, for the message ('' for all the zones of a model of an earlier version of accim).
    :raises ValueError: If the combination gives no setpoints (:func:`accim.sim.generation.zone_arguments_errors`).
    """
    variables = {'comfort_standard': 'ComfStand', 'category': 'CAT', 'comfort_mode': 'ComfMod',
                 'hvac_mode': 'HVACmode', 'ventilation_control': 'VentCtrl'}
    new = {name: current.get(variable) if given.get(name) is None else given[name]
           for name, variable in variables.items()}
    checked = []
    # A comfort standard defined by its data that the zone keeps, and that is not registered in this session, is not
    # checked: accim does not know its categories and comfort modes, and the model has its EMS code already
    unknown = given.get('comfort_standard') is None and new['comfort_standard'] not in COMFORT_STANDARDS
    if not unknown and any(given.get(name) is not None for name in ('comfort_standard', 'category', 'comfort_mode')):
        checked += ['comfort_standard', 'category', 'comfort_mode']
    if mixed_mode and any(given.get(name) is not None for name in ('hvac_mode', 'ventilation_control')):
        checked += ['hvac_mode', 'ventilation_control']
    # The arguments that are not checked have values that are valid in all the models: ESP CTE, which has neither
    # categories nor comfort modes, and full air-conditioning
    not_checked = {'comfort_standard': 0, 'category': 1, 'comfort_mode': 0, 'hvac_mode': 0, 'ventilation_control': 0}
    arguments = {**not_checked, **{name: new[name] for name in checked}}
    errors = zone_arguments_errors(arguments, mixed_mode)
    if not errors:
        return
    kept = [f'{name}={new[name]!r}' for name in checked if given.get(name) is None]
    where = f'The zone {zone} would have' if zone else 'The model would have'
    keeps = f' It keeps {", ".join(kept)}, not given in the call: give them in the same call.' if kept else ''
    if 'comfort_standard' in checked and new['comfort_standard'] not in COMFORT_STANDARDS:
        keeps = (' If it is a comfort standard defined by its data, load it first in this session with '
                 'accim.sim.standards.load_comfort_standards.')
    raise ValueError(f'{where} arguments that are not valid: {"; ".join(errors)}.{keeps}')


#: The variable of the program SetInputData_<zone> (which nothing reads) of the zones to which :func:`modify_accis` has
#: given the values that the inputs have when nobody has given them (:func:`_start_arguments`); the other zones, and the
#: output IDFs of :class:`AddAccis`, do not have it
_GIVEN_MARK = 'InputsGiven'


def _start_arguments(current: Mapping[str, Any], given: Mapping[str, Any]) -> Dict[str, Any]:
    """The arguments of :data:`INITIAL_ARGUMENTS` that a zone gets in :func:`modify_accis` unless the call gives them,
    since its values are not those of any call: all of them if its inputs are still those of :func:`add_accis_to_idf`,
    those of the ventilation if it has those of the output IDFs without ventilation (HVACmode 0) and gets it, and none
    otherwise, also if a call gave it those same values (:data:`_GIVEN_MARK`).

    :param current: The inputs of the zone (:func:`accim.sim.ems.inputs.read_inputs`).
    :param given: The arguments that the call gives to the zone.
    """
    if _GIVEN_MARK in current:
        return {}
    if _has_the_inputs_of_the_start(current):
        return dict(INITIAL_ARGUMENTS)
    return _arguments_of_the_first_ventilation(current, given.get('hvac_mode'))


def _arguments_of_the_first_ventilation(current: Mapping[str, Any], mode: Any) -> Dict[str, Any]:
    """The arguments of the ventilation of :data:`INITIAL_ARGUMENTS` that a zone gets with another HVAC mode if it has
    those of the output IDFs without ventilation (HVACmode 0, :data:`accim.sim.generation.NO_VENTILATION`), which nobody
    has given (:data:`_GIVEN_MARK`); none otherwise.

    :param current: The inputs of the zone (:func:`accim.sim.ems.inputs.read_inputs`).
    :param mode: Its new HVAC mode.
    """
    variables = {item.argument: item.variable for item in INPUT_VARIABLES}
    if (_GIVEN_MARK not in current and current.get('HVACmode') == 0 and mode in (1, 2)
            and all(current.get(variables[name]) == value for name, value in NO_VENTILATION.items())):
        return {name: INITIAL_ARGUMENTS[name] for name in NO_VENTILATION if name in INITIAL_ARGUMENTS}
    return {}


def _has_the_inputs_of_the_start(current: Mapping[str, Any]) -> bool:
    """Whether the inputs of a zone are still those of :func:`add_accis_to_idf`."""
    defaults = {item.variable: item.default for item in INPUT_VARIABLES}
    return all(defaults.get(name) == value for name, value in current.items())


def _default_ventilation_control(idf, zone: str, current: Mapping[str, Any],
                                 given: Mapping[str, Any]) -> Optional[int]:
    """The ventilation control that a zone of a model in mixed mode gets in :func:`modify_accis` although the call does
    not give it: the default of its HVAC mode (:data:`accim.sim.generation.DEFAULT_VENTILATION_CONTROLS`), if its inputs
    are still those of :func:`add_accis_to_idf`, or if the call gives it another HVAC mode and it has the default of the
    one that it had. None if it keeps its own: also in the models of accim 1.0 and earlier, whose programs of mixed mode
    cannot have the automatic opening (those of accim 1.1 can).

    :param zone: The name of the zone in the EMS objects.
    :param current: Its inputs (:func:`accim.sim.ems.inputs.read_inputs`).
    :param given: The arguments that the call gives to the zone (None for those that it does not give).
    """
    if given.get('ventilation_control') is not None:
        return None
    before, control = current.get('HVACmode'), current.get('VentCtrl')
    mode = before if given.get('hvac_mode') is None else given['hvac_mode']
    if not _has_the_inputs_of_the_start(current) and (
            mode == before or control != DEFAULT_VENTILATION_CONTROLS.get(before)):
        return None
    default = DEFAULT_VENTILATION_CONTROLS.get(mode)
    if default == AUTOMATIC_OPENING:
        try:
            check_auto_opening_code(idf, [zone])
        except ValueError:
            return None
    return None if default == control else default


def _ventilation_of_another_mode(idf, zone: str, current: Mapping[str, Any], mode: Any) -> Dict[str, Any]:
    """The arguments of the ventilation that a zone of a model in mixed mode gets with another HVAC mode if nobody gives
    them, ``{argument: value}``: those of :func:`modify_accis`, for the parameter ``hvac_mode`` of the studies, which
    follows the same rule (:func:`accim.parametric_and_optimisation.funcs_for_besos.param_accis.modify_HVACmode`). None
    with full air conditioning (0), which has no ventilation.

    :param zone: The name of the zone in the EMS objects.
    :param current: Its inputs (:func:`accim.sim.ems.inputs.read_inputs`), with its present HVAC mode.
    :param mode: Its new HVAC mode.
    """
    if mode not in (1, 2) or mode == current.get('HVACmode'):
        return {}
    arguments = _arguments_of_the_first_ventilation(current, mode)
    control = _default_ventilation_control(idf, zone, current, {'hvac_mode': mode})
    return arguments if control is None else {**arguments, 'ventilation_control': control}


def _zone_tolerance(own: Mapping[str, Any], tolerance: Optional[Number], current: Mapping[str, Any]) -> Any:
    """The tolerance of the setpoints that a zone gets in :func:`modify_accis`: that of ``zone_arguments``, that of the
    call, or the one that it has (or starts with, :func:`_start_arguments`)."""
    if tolerance is None:
        tolerance = _start_arguments(current, {}).get('setpoint_tolerance', current.get('AHSTtol'))
    return own.get('setpoint_tolerance', tolerance)


def _check_hook_standard_zones(zone_programs: Dict[str, Any], comfort_standard: Optional[int],
                               category: Optional[Number], comfort_mode: Optional[Number],
                               zone_arguments: Dict[str, Dict[str, Any]]) -> None:
    """Check, before :func:`modify_accis` changes anything, that no zone gets a comfort standard whose setpoints a hook
    sets (24, INT Sun2026 SET: :data:`accim.sim.standards.HOOK_COMFORT_STANDARDS`), which needs the objects of the
    hook, and that the zones that have one keep their category and comfort mode, which are those of the hook
    (:func:`accim.sim.comfort_hooks.modify_set_setpoints` changes them).

    :raises ValueError: Otherwise.
    """
    given = {'comfort_standard': comfort_standard, 'category': category, 'comfort_mode': comfort_mode}
    for zone, program in zone_programs.items():
        current = read_inputs(program)
        new = {name: zone_arguments.get(zone, {}).get(name, value) for name, value in given.items()}
        standard, wanted = current.get('ComfStand'), new['comfort_standard']
        if wanted is not None and wanted != standard and hook_comfort_standard_error(wanted) is not None:
            raise ValueError(f'modify_accis cannot give comfort standard {wanted} to the zone {zone}: '
                             f'{hook_comfort_standard_error(wanted)}.')
        if standard in HOOK_COMFORT_STANDARDS and wanted in (None, standard):
            changed = [name for name, variable in (('category', 'CAT'), ('comfort_mode', 'ComfMod'))
                       if new[name] is not None and new[name] != current.get(variable)]
            if changed:
                those, them = ('are those', 'them') if len(changed) > 1 else ('is that', 'it')
                raise ValueError(f'The {" and the ".join(name.replace("_", " ") for name in changed)} of the zone '
                                 f'{zone}, of comfort standard {standard} ({COMFORT_STANDARDS[standard].title}), '
                                 f'{those} of its hook: change {them} with '
                                 f'accim.sim.comfort_hooks.modify_set_setpoints, which also sets {them} in the zone.')


def _check_zone_static_setpoints(zone_programs: Dict[str, Any], statics: Dict[str, Any], arguments: Dict[str, Any],
                                 zone_arguments: Dict[str, Dict[str, Any]]) -> None:
    """Check the static setpoints that each zone of JPN Aqilah 2025, or of INT Sun2026 SET, gets in
    :func:`modify_accis` (those of the call, those of ``zone_arguments``, those it has or the defaults), once the
    comfort standards are set, also with the tolerance of its setpoints
    (:func:`accim.sim.ems.static_setpoints.check_thermostat_setpoints`); the numbers given for the other zones are only
    checked to be numbers, since these zones ignore them.

    :param statics: The static setpoints of the call.
    :param arguments: The other arguments of the call (None for those that it does not give).
    """
    for name, value in statics.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f'{name} must be a number (°C), not {value!r}.')
    names = (*STATIC_SETPOINT_ARGUMENTS, 'comfort_standard', 'comfort_mode', 'hvac_mode', 'setpoint_tolerance',
             'setpoint_accuracy')
    for zone, program in zone_programs.items():
        current = read_inputs(program)
        given = {name: value for name, value in {**arguments, **statics, **zone_arguments.get(zone, {})}.items()
                 if name in names and value is not None}
        inputs = {**dict(zip(STATIC_SETPOINT_INPUTS, STATIC_SETPOINT_DEFAULTS)), **current,
                  **input_values({**_start_arguments(current, given), **given})}
        if has_static_setpoints(inputs.get('ComfStand')):
            check_static_setpoints(*(inputs[name] for name in STATIC_SETPOINT_INPUTS), where=zone)
            check_thermostat_setpoints(inputs, zone)


def _check_zone_custom_regimes(idf, zone_programs: Dict[str, Any], regimes: Sequence[CustomRegime],
                               comfort_standard: Optional[int], zone_arguments: Dict[str, Dict[str, Any]]) -> None:
    """Check that some zone has the custom model once :func:`modify_accis` has set the comfort standards (that of the
    call, those of ``zone_arguments`` or those that the zones have), and that the zones of the custom model are in
    mixed mode if a regime has the condition 'hvac_off' or 'hvac_on', before changing the model."""
    from accim.sim.ems.custom_regimes import hvac_off_lines

    custom = [zone for zone, program in zone_programs.items()
              if zone_arguments.get(zone, {}).get(
                  'comfort_standard', read_inputs(program).get('ComfStand') if comfort_standard is None
                  else comfort_standard) == CUSTOM_COMFORT_STANDARD]
    if not custom:
        raise ValueError(f'custom_regimes needs the custom model: no zone has comfort_standard '
                         f'{CUSTOM_COMFORT_STANDARD} (give it in the same call).')
    if uses_hvac_conditions(regimes) and any(hvac_off_lines(idf, zone) is None for zone in custom):
        raise ValueError("The conditions 'hvac_off' and 'hvac_on' of custom_regimes need mixed mode (script_type "
                         "'vrf_mm' or 'ex_mm').")


def _check_zone_setpoint_limits(zone_programs: Dict[str, Any], limits: Dict[str, Any],
                                zone_arguments: Dict[str, Dict[str, Any]], tolerance: Optional[Number] = None) -> None:
    """Check the minimum and maximum of the setpoints that each zone gets in :func:`modify_accis` (those of the call,
    those of ``zone_arguments`` or those it has), with the tolerance of the setpoints that it gets (that of
    ``zone_arguments``, ``tolerance``, that of the call, or the one it has): the maximum of a zone must be at least
    twice its tolerance
    above its minimum, since the thermostats get the minimum plus the tolerance and the maximum minus it (finding A19
    of the self-audit of 2026-11-11)."""
    for zone, program in zone_programs.items():
        current = read_inputs(program)
        own = zone_arguments.get(zone, {})
        values = [own.get(name, limits.get(name, current.get(variable)))
                  for name, variable in zip(_SETPOINT_LIMIT_ARGUMENTS, SETPOINT_LIMIT_INPUTS)]
        check_setpoint_limits(*values, where=zone, setpoint_tolerance=_zone_tolerance(own, tolerance, current))


def _check_zone_outdoor_metrics(zone_programs: Dict[str, Any], outdoor_metric: Dict[str, Any],
                                zone_arguments: Dict[str, Dict[str, Any]],
                                epw: Optional[Union[str, os.PathLike]]) -> Optional[str]:
    """Check the outdoor metric of the custom model that each zone gets in :func:`modify_accis` (that of the call,
    that of ``zone_arguments`` or the one it has), with the warnings of decision D7, and the weather file; return its
    path."""
    defaults = dict(zip(_OUTDOOR_METRIC_ARGUMENTS, (0, 0.8, 30)))
    checked = set()
    codes = set()
    for zone, program in zone_programs.items():
        current = read_inputs(program)
        own = zone_arguments.get(zone, {})
        values = [own.get(name, outdoor_metric.get(name, current.get(variable, defaults[name])))
                  for name, variable in zip(_OUTDOOR_METRIC_ARGUMENTS, OUTDOOR_METRIC_INPUTS)]
        where = zone if any(name in own for name in _OUTDOOR_METRIC_ARGUMENTS) else ''
        key = (*[str(value) for value in values], where)
        if key not in checked:
            checked.add(key)
            codes.add(check_outdoor_metric_arguments(*values, where=where))
    if epw is not None:
        return _path_of_epw(epw)
    if OUTDOOR_METRICS['monthly_mean'] in codes:
        raise ValueError("custom_outdoor_metric 'monthly_mean' needs the weather file of the simulations (argument "
                         "epw), whose monthly means the EMS programs keep.")
    return None


#: The first number of a line ``set <variable> = <number> + ...`` of the EMS programs of earlier versions of accim
_FIRST_NUMBER = re.compile(r'^\s*set\s+\w+\s*=\s*([-+]?[\d.]+(?:e[-+]?\d+)?)', re.IGNORECASE)


def _modify_accis_of_earlier_versions(
    idf, programs: Dict[str, Any], comfort_standard, category, category_cooling_offset, category_heating_offset,
    comfort_mode, setpoint_accuracy, custom_cooling_upper_limit, custom_cooling_lower_limit,
    custom_heating_upper_limit, custom_heating_lower_limit, custom_slope, custom_intercept, custom_cooling_offset,
    custom_heating_offset, cooling_season_start, cooling_season_end, hvac_mode, ventilation_control,
    opening_factor_max_temp_diff, opening_factor_min_temp_diff, min_opening_factor, ventilation_setpoint_offset,
    min_outdoor_temp_offset, max_wind_speed, setpoint_tolerance,
) -> None:
    """:func:`modify_accis` for the models of earlier versions of accim, which have one program SetInputData for all
    the zones, and the other arguments in SetAST, ApplyCAT, SetAppLimits and SetVOFinputData. The arguments that are
    None keep the values of the model."""
    missing = [n for n in ('SetInputData', 'SetAST', 'ApplyCAT', 'SetComfTemp', 'SetAppLimits') if n not in programs]
    if missing:
        raise ValueError(f'The model has no EMS programs {missing}. Add the ACCIS first with add_accis_to_idf().')
    _check_resulting_arguments(
        read_inputs(programs['SetInputData']),
        dict(comfort_standard=comfort_standard, category=category, comfort_mode=comfort_mode, hvac_mode=hvac_mode,
             ventilation_control=ventilation_control), 'SetVST' in programs)
    check_outdoor_limits(dict(min_outdoor_temp_offset=min_outdoor_temp_offset, max_wind_speed=max_wind_speed))
    if 'SetVOFinputData' in programs:
        _check_resulting_opening_factor(read_inputs(programs['SetVOFinputData']), dict(
            opening_factor_max_temp_diff=opening_factor_max_temp_diff,
            opening_factor_min_temp_diff=opening_factor_min_temp_diff, min_opening_factor=min_opening_factor))
    custom = dict(comfort_standard=comfort_standard, custom_slope=custom_slope,
                  custom_cooling_upper_limit=custom_cooling_upper_limit,
                  custom_cooling_lower_limit=custom_cooling_lower_limit,
                  custom_heating_upper_limit=custom_heating_upper_limit,
                  custom_heating_lower_limit=custom_heating_lower_limit)
    _check_given_custom_limits({**read_inputs(programs['SetInputData']), **read_inputs(programs['SetAST'])}, custom)
    start = None if cooling_season_start is None else to_day_of_year(cooling_season_start, 'cooling_season_start')
    end = None if cooling_season_end is None else to_day_of_year(cooling_season_end, 'cooling_season_end')

    input_data = [('ComfStand', comfort_standard), ('CAT', category), ('ComfMod', comfort_mode),
                  ('HVACmode', hvac_mode), ('VentCtrl', ventilation_control),
                  ('VSToffset', ventilation_setpoint_offset), ('MinOToffset', min_outdoor_temp_offset),
                  ('MaxWindSpeed', max_wind_speed),
                  ('ACSTtol', None if setpoint_tolerance is None else -setpoint_tolerance),
                  ('AHSTtol', setpoint_tolerance),
                  ('CoolSeasonStart', start), ('CoolSeasonEnd', end)]
    for number, (name, value) in enumerate(input_data, start=1):
        if value is not None:
            setattr(programs['SetInputData'], f'Program_Line_{number}', f'set {name} = {value}')

    # The arguments that are not given keep the values of the model, which are in the lines of these programs
    set_ast = read_inputs(programs['SetAST'])
    setpoint_accuracy = set_ast.get('SetpointAcc', 10000) if setpoint_accuracy is None else setpoint_accuracy
    if custom_slope is not None or custom_intercept is not None:
        custom_slope = set_ast.get('m', 0) if custom_slope is None else custom_slope
        custom_intercept = set_ast.get('n', 0) if custom_intercept is None else custom_intercept
        programs['SetComfTemp'].Program_Line_2 = f'set ComfTemp = PMOT*{custom_slope}+{custom_intercept}'
    else:
        custom_slope, custom_intercept = set_ast.get('m', 0), set_ast.get('n', 0)
    app_limits = [('ACSTaul', custom_cooling_upper_limit), ('ACSTall', custom_cooling_lower_limit),
                  ('AHSTaul', custom_heating_upper_limit), ('AHSTall', custom_heating_lower_limit)]
    for number, (name, value) in enumerate(app_limits, start=2):
        if value is not None:
            setattr(programs['SetAppLimits'], f'Program_Line_{number}', f'set {name} = {value}')
    set_program_lines(programs['SetAST'], [f'set SetpointAcc = {setpoint_accuracy}', f'set m = {custom_slope}',
                                           f'set n = {custom_intercept}', 'run SetAST_Master'])
    # The models of accim before 0.8 have no SetAST_Master. They have no EMS code of the outdoor metric either, so
    # their subprograms read PMOT, as their program SetComfTemp, instead of the means that the EMS calculates in the
    # models of this version (Tout_metric) and of the RMOT of JPN Rijal (3)
    if 'SetAST_Master' not in programs:
        add_program(idf, 'SetAST_Master', master_program_lines())
        for name, lines in subprograms().items():
            if name not in programs:
                newer = f'{OUTDOOR_METRIC_VARIABLE}|RMOT' if name.startswith('SetAST_CS3_') else OUTDOOR_METRIC_VARIABLE
                add_program(idf, name, [re.sub(rf'\b({newer})\b', 'PMOT', line) for line in lines])
    else:
        # The models of accim before 1.0 only set the setpoints of ESP CTE and INT ISO7730 if ComfMod is 0
        static = [cs for cs in MODULAR_COMFORT_MODES if not depends_on_comfort_mode(cs)]
        for name, lines in subprograms(static).items():
            if name in programs:
                set_program_lines(programs[name], lines)
    if 'SetVOFinputData' in programs:
        opening_factor = [('MaxTempDiffVOF', opening_factor_max_temp_diff),
                          ('MinTempDiffVOF', opening_factor_min_temp_diff), ('MultiplierVOF', min_opening_factor)]
        for number, (name, value) in enumerate(opening_factor, start=1):
            if value is not None:
                setattr(programs['SetVOFinputData'], f'Program_Line_{number}', f'set {name} = {value}')
    # The first lines of ApplyCAT: the offsets of the category (1 and 2), and the sums of those of the custom model and
    # those of the category (4 and 5)
    apply_cat = programs['ApplyCAT']
    offsets = [(1, 'CATcoolOffset', category_cooling_offset, 4, 'ACSToffset', custom_cooling_offset),
               (2, 'CATheatOffset', category_heating_offset, 5, 'AHSToffset', custom_heating_offset)]
    for line, name, category_offset, sum_line, sum_name, custom_offset in offsets:
        if category_offset is None and custom_offset is None:
            continue
        if category_offset is None:
            category_offset = read_inputs(apply_cat).get(name, 0)
        if custom_offset is None:
            match = _FIRST_NUMBER.match(str(getattr(apply_cat, f'Program_Line_{sum_line}')))
            custom_offset = match.group(1) if match else 0
        setattr(apply_cat, f'Program_Line_{line}', f'set {name} = {category_offset}')
        setattr(apply_cat, f'Program_Line_{sum_line}', f'set {sum_name} = {custom_offset} + {category_offset}')
    if _gives_custom_limits(custom):
        after = {**read_inputs(programs['SetInputData']), **read_inputs(programs['SetAST'])}
        # The limits of the custom model are those of the first lines: the next ones give the same variables those of
        # the other comfort standards
        for number, (name, _) in enumerate(app_limits, start=2):
            match = _FIRST_NUMBER.match(str(getattr(programs['SetAppLimits'], f'Program_Line_{number}')))
            after[f'CustAST_{name}'] = float(match.group(1)) if match else None
        _warn_crossed_custom_limits({'': after})
