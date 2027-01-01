# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The Schedule:File objects of hourly values that accim writes from a weather file (task H2 of the review of accim
1.2.0: the mean of the maximum and minimum of each day, T0 of the outdoor metric 'te_ref_nl' of the custom model;
task H6: the clothing insulation as a function of the outdoor temperature).

EnergyPlus reads the values of a Schedule:File object from a text file with one value per hour of the year, from the
hour 1 of 1 January: 8760 hours, or 8784 with 29 February (Input Output Reference 25.2, 1.8.13; the fields Rows to Skip
at Top and Number of Hours of Data). accim writes a CSV file with a header row and one column, in the folder of the
model (that of its file, or the current folder for a model in memory, such as those of
:class:`accim.sim.accis.AddAccis`, which writes its output IDFs there), and the Schedule:File object gets the absolute
path of the file, as the Input Output Reference recommends ("The field should include a full path with file name, for
best results"; it also says that the field must have 100 characters or fewer, but EnergyPlus 25.1 read a path of 139
characters in the tests of accim), so the model can be saved in another folder while the CSV file stays where it is.
To move a model with its files, to another folder or computer, :func:`relative_schedule_files` gives the objects the
paths of their files relative to the folder of the model (since accim 1.2.0): EnergyPlus looks for the file of a
relative path in the current folder and then in the folder of the IDF file (measured with EnergyPlus 25.1 on
2026-11-18: a model moved with its file found it from another current folder, and a file with the same path in the
current folder was read instead of the one next to the IDF file). The runners of accim simulate copies of the models
in other folders (``run_ep``, with both backends, and the parametric module), where EnergyPlus does not find those
files, so they give the copies the absolute paths of the files (:func:`absolute_schedule_files`), also those of the
other types of objects that read a file (:data:`FILE_FIELDS`).
The schedules have no interpolation (Interpolate to Timestep No, 60 minutes per item), the schedule type limits
:data:`SCHEDULE_TYPE_LIMITS` (without it, EnergyPlus warns that the schedule is not validated) and, in the IDDs that
have the field (not those of EnergyPlus 9.4 and 9.6), Adjust Schedule for Daylight Savings No, so that their values
are those of the hours of the weather file (in standard time). With the IDDs of EnergyPlus 9.4 and 9.6, which have
not that field, EnergyPlus shifts the values of a Schedule:File object by one hour while the daylight saving time is
active (RunPeriodControl:DaylightSavingTime, or that of the weather file: ScheduleManager.cc of EnergyPlus 9.6.0 adds
the indicator of the daylight saving time to the hour), so in the models of those versions with daylight saving time
each hour of that period takes the value of the next hour of the weather file (T0 of 'te_ref_nl' in the last hour of
each day is that of the next day, and the clothing insulation of a function that of the next hour; findings A22 and
A26 of the self-audit of 2026-11-11; measured on 2026-11-18 with EnergyPlus 9.6 and its sample model in July, and
not in January nor with EnergyPlus 25.1). :func:`write_schedule_file` warns of it (:func:`daylight_saving_period`).
"""

import os
import re
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union

from accim._stack_level import find_stack_level
from accim.energyplus import NOT_IN_A_FIELD, file_to_open, opens, path_from
from accim.sim.ems.own_names import is_trial

__all__ = ['FILE_FIELDS', 'SCHEDULE_TYPE_LIMITS', 'absolute_schedule_files', 'daylight_saving_period',
           'missing_files_message', 'model_folder', 'relative_schedule_files', 'remove_schedule_file',
           'schedule_file_path', 'write_schedule_file']

#: The types of objects with a file that EnergyPlus reads, and the field with its path: those of the IDDs of EnergyPlus
#: 8.9 to 26.2. The last four types name the functional mock-up unit of another object by the text of its path
FILE_FIELDS = {
    'Schedule:File': 'File_Name',
    'Schedule:File:Shading': 'File_Name',
    'Construction:WindowDataFile': 'File_Name',
    'Table:Lookup': 'External_File_Name',
    'Table:IndependentVariable': 'External_File_Name',
    'Table:MultiVariableLookup': 'External_File_Name',
    'Table:TwoIndependentVariables': 'External_File_Name',
    'Chiller:Electric:ASHRAE205': 'Representation_File_Name',
    'Coil:DX:ASHRAE205:Performance': 'Representation_File_Name',
    'ExternalInterface:FunctionalMockupUnitImport': 'FMU_File_Name',
    'ExternalInterface:FunctionalMockupUnitImport:From:Variable': 'FMU_File_Name',
    'ExternalInterface:FunctionalMockupUnitImport:To:Schedule': 'FMU_File_Name',
    'ExternalInterface:FunctionalMockupUnitImport:To:Actuator': 'FMU_File_Name',
    'ExternalInterface:FunctionalMockupUnitImport:To:Variable': 'FMU_File_Name',
}
#: The file that EnergyPlus reads if the field is blank
_DEFAULT_FILES = {'Construction:WindowDataFile': 'Window5DataFile.dat'}
#: The fields of a PythonPlugin:SearchPaths object with which EnergyPlus does not look for the modules of the Python
#: plugins in the current folder, and in that of the IDF (No)
_SEARCHED_FOLDERS = ('Add_Current_Working_Directory_to_Search_Path', 'Add_Input_File_Directory_to_Search_Path')
#: The files that :func:`missing_files_message` names, and the objects of each one
_NAMES_SHOWN = 5
#: The encoding with which EnergyPlus opens the paths of an IDF file: the code page of Windows (measured with EnergyPlus
#: 9.4, 9.6, 25.1, 25.2 and 26.2, which do not find a file with an accent in its path in UTF-8), or that of the file
#: system (UTF-8 on Linux and macOS, where it was not measured)
_ENCODING_OF_PATHS = 'mbcs' if sys.platform == 'win32' else sys.getfilesystemencoding()

#: The schedule type limits of the Schedule:File objects of accim: a ScheduleTypeLimits object with only a name, which
#: does not limit the values (the models of DesignBuilder have it; accim adds it to the others)
SCHEDULE_TYPE_LIMITS = 'Any Number'
#: The numbers of hours of a Schedule:File object (Energy+.idd: "should be either 8760 or 8784")
_HOURS = (8760, 8784)
#: The field of the Schedule:File objects with which EnergyPlus does not shift their values with the daylight saving
#: time (not in the IDDs of EnergyPlus 9.4 and 9.6)
_DAYLIGHT_SAVINGS_FIELD = 'Adjust_Schedule_for_Daylight_Savings'
#: The line of the header of a weather file with its daylight saving period (its third and fourth fields, the start and
#: end dates; 0 without one)
_HOLIDAYS_LINE = 'HOLIDAYS/DAYLIGHT SAVINGS'


def model_folder(idf: Any) -> Path:
    """The folder of the file of a model (eppy), or the current folder if the model is in memory."""
    name = getattr(idf, 'idfname', None)
    if isinstance(name, (str, os.PathLike)) and str(name):
        return Path(os.path.abspath(os.fspath(name))).parent
    return Path(os.getcwd())


def _objects(idf: Any, object_type: str) -> List[Any]:
    """The objects of a type of a model (none if it has not the type)."""
    try:
        return list(idf.idfobjects[object_type])
    except (AttributeError, KeyError, TypeError):
        return []


def daylight_saving_period(idf: Any, epw: Union[str, os.PathLike, None] = None) -> Optional[str]:
    """The daylight saving time of a model, if it has one: that of its RunPeriodControl:DaylightSavingTime object, or,
    if a RunPeriod uses the daylight saving period of the weather file (its field Use Weather File Daylight Saving
    Period, Yes by default), that of the header of the weather file ``epw`` (the start and end dates of its line
    'HOLIDAYS/DAYLIGHT SAVINGS', 0 without one).

    :param idf: The model (eppy).
    :param epw: The weather file of the simulations, or None.
    :return: A description of the period, such as 'RunPeriodControl:DaylightSavingTime, from Last Sunday in March to
        Last Sunday in October', or None without one.
    """
    for control in _objects(idf, 'RunPeriodControl:DaylightSavingTime'):
        return (f'RunPeriodControl:DaylightSavingTime, from {str(getattr(control, "Start_Date", "")).strip()} to '
                f'{str(getattr(control, "End_Date", "")).strip()}')
    uses_weather_file = any(str(getattr(run_period, 'Use_Weather_File_Daylight_Saving_Period', '') or 'Yes').strip()
                            .upper() != 'NO' for run_period in _objects(idf, 'RunPeriod'))
    if epw is None or not uses_weather_file:
        return None
    try:
        with open(epw, 'r', encoding='latin-1') as file:
            header = [next(file, '') for _ in range(8)]
        name = Path(os.fspath(epw)).name
    except (OSError, TypeError, ValueError):
        return None
    for line in header:
        if line.upper().startswith(_HOLIDAYS_LINE):
            fields = [field.strip() for field in line.split(',')]
            start, end = (fields + ['', '', '', ''])[2:4]
            if start not in ('', '0') and end not in ('', '0'):
                return f'that of the weather file {name}, from {start} to {end}'
    return None


def write_schedule_file(idf: Any, name: str, values: Sequence[float], file_name: str,
                        folder: Union[str, os.PathLike, None] = None,
                        epw: Union[str, os.PathLike, None] = None) -> Path:
    """Write the hourly values of a schedule in a CSV file and give the model a Schedule:File object with that name
    that reads them (or update the one it has; a schedule of another type with that name is replaced, since EnergyPlus
    stops with two).

    Without the field Adjust Schedule for Daylight Savings in the IDD of the model (EnergyPlus 9.4 and 9.6), it warns
    if the model has daylight saving time (:func:`daylight_saving_period`): EnergyPlus then shifts the values of the
    Schedule:File object by one hour while it is active, so each hour takes the value of the next hour of the file
    (measured on 2026-11-18 with EnergyPlus 9.6 and the sample model of 9.6 in July; not in January, nor with EnergyPlus
    25.1, whose Schedule:File objects accim writes with that field No).

    :param idf: The model (eppy), changed in place.
    :param name: The name of the Schedule:File object.
    :param values: The value of each hour of the year, from the hour 1 of 1 January: 8760 values, or 8784 with 29
        February.
    :param file_name: The name of the CSV file.
    :param folder: The folder of the CSV file (made if it does not exist); None for that of the model
        (:func:`model_folder`).
    :param epw: The weather file of the simulations, whose daylight saving period the model may use, for the warning;
        None to look only at the model.
    :return: The absolute path of the CSV file (unchanged if it already had these values).
    :raises ValueError: If the number of values is not 8760 or 8784, or if the path of the CSV file has a character that
        a model cannot have in a field (',', ';' or '!').
    """
    from accim.sim.hvac.schedules import find_schedule

    values = [float(value) for value in values]
    if len(values) not in _HOURS:
        raise ValueError(f'A Schedule:File object needs 8760 or 8784 hourly values (Number of Hours of Data), not '
                         f'{len(values)}.')
    path = Path(os.path.abspath(folder if folder is not None else model_folder(idf))) / file_name
    _check_path(str(path))
    # The values as repr writes them, so that EnergyPlus reads the same floats
    text = f'{name}\n' + '\n'.join(repr(value) for value in values) + '\n'
    if not is_trial(idf) and (not path.is_file() or path.read_text(encoding='utf-8') != text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
    if idf.getobject('ScheduleTypeLimits', SCHEDULE_TYPE_LIMITS) is None:
        idf.newidfobject('ScheduleTypeLimits', Name=SCHEDULE_TYPE_LIMITS)
    object_type, schedule = find_schedule(idf, name)
    if object_type != 'Schedule:File':
        if schedule is not None:
            idf.removeidfobject(schedule)
        schedule = idf.newidfobject('Schedule:File', Name=name)
    fields = dict(Schedule_Type_Limits_Name=SCHEDULE_TYPE_LIMITS, File_Name=_text_in_a_model(str(path)) or str(path),
                  Column_Number=1, Rows_to_Skip_at_Top=1, Number_of_Hours_of_Data=len(values),
                  Column_Separator='Comma', Interpolate_to_Timestep='No', Minutes_per_Item=60)
    if _DAYLIGHT_SAVINGS_FIELD in schedule.fieldnames:
        fields[_DAYLIGHT_SAVINGS_FIELD] = 'No'
    else:
        period = daylight_saving_period(idf, epw)
        if period is not None:
            warnings.warn(f'The Schedule:File object {name} reads its values from {path.name}, and the IDD of the '
                          f'model has not the field Adjust Schedule for Daylight Savings (EnergyPlus 9.4 and 9.6): '
                          f'while the daylight saving time of the model is active ({period}), EnergyPlus shifts '
                          f'the values of the object by one hour, so each hour takes the value of the next hour of '
                          f'the file. Remove the daylight saving time from the model, or simulate it with a version of '
                          f'EnergyPlus whose Schedule:File objects have that field (such as 25.1), which accim writes '
                          f'as No.', UserWarning, stacklevel=find_stack_level())
    for field, value in fields.items():
        setattr(schedule, field, value)
    return path


def _check_path(path: str, object_type: str = 'Schedule:File') -> None:
    """Raise an error for the path of a file that no field of a model can have
    (:data:`accim.energyplus.NOT_IN_A_FIELD`): the IDF file saved with it is another model, which neither eppy nor
    EnergyPlus reads."""
    if any(character in path for character in NOT_IN_A_FIELD):
        raise ValueError(f'A {object_type} object cannot read {path}: a path with a comma, a semicolon or an '
                         f'exclamation mark cannot be in an IDF file, where they end a field or begin a comment. '
                         f'Rename its folder, or work in another one.')


def schedule_file_path(idf: Any, name: str) -> Optional[str]:
    """The path of the file of a Schedule:File object of a model, as the object has it (relative to the folder of the
    model after :func:`relative_schedule_files`), or None if the model has not the object."""
    schedule = idf.getobject('Schedule:File', name)
    return None if schedule is None else str(schedule.File_Name)


def remove_schedule_file(idf: Any, name: str) -> None:
    """Remove a Schedule:File object from a model (the CSV file stays: other models can read it)."""
    schedule = idf.getobject('Schedule:File', name)
    if schedule is not None:
        idf.removeidfobject(schedule)


def _model(idf: Any) -> Tuple[Any, bool]:
    """The model (eppy) of ``idf``, and whether it was read from a file: a path is that of an IDF file, read with the
    IDD of its EnergyPlus version (:func:`accim.sim.accis.load_idf`), with the text of its numbers
    (:func:`accim.sim.accis.numbers_as_text`), so that the file saved again changes only in the paths."""
    if isinstance(idf, (str, os.PathLike)):
        from accim.sim.accis import load_idf, numbers_as_text

        with numbers_as_text():
            return load_idf(idf), True
    return idf, False


def _paths_of_the_file(path: str) -> List[Tuple[str, Optional[str]]]:
    """The path that a model has for a file and, if it has characters that are not ASCII, those that it can be in the
    IDF file of the model, each one with the encoding of that file. eppy reads all the files as ISO-8859-2: the 'ñ' of
    a path in the code page of Windows is 'ń' in the model, and that of one in UTF-8, two other letters
    (:func:`accim.sim.accis.save_models_with_their_bytes`)."""
    paths: List[Tuple[str, Optional[str]]] = [(path, None)]
    if not path.isascii():
        from accim.sim.accis import IDF_ENCODING

        # 'mbcs' is the code page of Windows, which the other systems do not have
        for encoding in ('utf-8', 'mbcs', 'cp1252'):
            try:
                paths.append((path.encode(IDF_ENCODING).decode(encoding), encoding))
            except (LookupError, UnicodeError):
                pass
    return paths


def _text_in_a_model(path: str, encoding: Optional[str] = None) -> Optional[str]:
    """The text with which a model (eppy) is saved with a path as EnergyPlus opens it, or None if it opens it with none.
    It is another one if eppy saves other bytes for its letters, as it does with an accent on Linux and macOS
    (:func:`accim.sim.accis.save_models_with_their_bytes`).

    :param encoding: That with which EnergyPlus opens it; None for that of the files (:data:`_ENCODING_OF_PATHS`).
    """
    if path.isascii():
        return path
    from accim.sim.accis import IDF_ENCODING

    try:
        data = path.encode(encoding or _ENCODING_OF_PATHS)
    except UnicodeEncodeError:
        return None
    return path if path.encode(IDF_ENCODING, 'replace') == data else data.decode(IDF_ENCODING)


def _relative_path(path: str, folder: Path) -> Optional[str]:
    """The path of a file relative to a folder, with '/' between its folders, or None if the file is not in that
    folder or in its subfolders."""
    try:
        relative = os.path.relpath(os.path.abspath(path), folder)
    except ValueError:  # On another drive (Windows)
        return None
    if relative in (os.curdir, os.pardir) or relative.startswith(os.pardir + os.sep):
        return None
    return Path(relative).as_posix()


def relative_schedule_files(idf: Any, folder: Union[str, os.PathLike, None] = None,
                            idf_writer: str = 'eppy_units_table') -> Dict[str, str]:
    """Give the Schedule:File objects of a model the paths of their files relative to the folder of the model, so
    that the model can be moved with its files, to another folder or computer (since accim 1.2.0): those whose files
    are in that folder or in its subfolders, with '/' between the folders (the separator of Linux and macOS, which
    EnergyPlus 25.1 also read on Windows in the tests of accim). The objects whose files are elsewhere keep their
    absolute paths, with a warning; those with relative paths keep them. accim writes the absolute paths
    (:func:`write_schedule_file`), so this is done once the model is complete: the output IDFs of
    :class:`accim.sim.accis.AddAccis`, whose files of T0 of the outdoor metric 'te_ref_nl' are in their folder, or a
    model with a function of the clothing insulation (:func:`accim.sim.apmv.set_pmv_input_parameters`), whose files are
    in the folder of the model (``modify_accis`` with ``epw`` writes the absolute path of the file of T0 again).

    EnergyPlus looks for the file of a relative path in the current folder and then in the folder of the IDF file
    (measured with EnergyPlus 25.1 on 2026-11-18), so it finds the files of the model from any current folder that has
    no file with the same path. The runners of accim (``run_ep``, with both backends, and the parametric module)
    simulate copies of the models in other folders, so they give the copies the absolute paths of the files
    (:func:`absolute_schedule_files`); other tools that do so, such as the evaluators of besos and its function
    ``run_building``, need the absolute paths first.

    :param idf: The model (eppy), changed in place (to be saved afterwards), or the path of an IDF file, which is read
        (:func:`accim.sim.accis.load_idf`) and saved again with eppy if a path changes.
    :param folder: The folder of the IDF file of the model: None for that of the model (:func:`model_folder`).
    :param idf_writer: How eppy saves the file of a path (:func:`accim.sim.accis.units_from_table`): 'eppy_units_table'
        (the default) or 'eppy'.
    :return: The new paths, by the name of the Schedule:File object.
    """
    model, from_file = _model(idf)
    base = Path(os.path.abspath(folder if folder is not None else model_folder(model)))
    changed: Dict[str, str] = {}
    elsewhere = []
    for schedule in _objects(model, 'Schedule:File'):
        path = str(schedule.File_Name).strip()
        if not path or not os.path.isabs(path):
            continue
        relative = encoding = None
        for path_of_file, encoding in _paths_of_the_file(path):
            relative = _relative_path(path_of_file, base)
            if relative is not None:
                break
        if relative is None:
            elsewhere.append(f'{schedule.Name} ({path})')
            continue
        if encoding is not None:
            from accim.sim.accis import IDF_ENCODING

            # As eppy reads it, so that the file saved has the letters that it had
            relative = relative.encode(encoding).decode(IDF_ENCODING)
        schedule.File_Name = relative
        changed[str(schedule.Name)] = relative
    if elsewhere:
        warnings.warn(f'The files of the Schedule:File objects {", ".join(elsewhere)} are not in the folder of the '
                      f'model ({base}) or in its subfolders: the objects keep their absolute paths, so the model finds '
                      f'those files only where they are now.', UserWarning, stacklevel=find_stack_level())
    if changed and from_file:
        from accim.sim.accis import units_from_table

        with units_from_table(idf_writer):
            model.save()
    return changed


def _find(path: str, folders: Sequence[Union[str, os.PathLike]]) -> Optional[Path]:
    """The file of a path of a model, looked for in some folders, in their order, or None if it is not there."""
    # A path written on Windows may have '\' between its folders, which is no separator on Linux and macOS
    candidates = (Path(os.path.abspath(os.path.join(os.fspath(folder), path_of_file.replace('\\', '/'))))
                  for path_of_file, _ in _paths_of_the_file(path) for folder in folders)
    return next((file for file in candidates if file.is_file()), None)


def _files(idf: Any, folders: Sequence[Union[str, os.PathLike]]
           ) -> Iterator[Tuple[str, Any, str, str, Optional[Path]]]:
    """The files that the objects of a model read (:data:`FILE_FIELDS`), looked for in some folders, in their order: the
    type of the object, the object, the field, the path that it has and the file, or None if it is not there."""
    # Several objects can read the columns of the same file
    found: Dict[str, Optional[Path]] = {}
    for object_type, field in FILE_FIELDS.items():
        for item in _objects(idf, object_type):
            path = str(getattr(item, field, '')).strip() or _DEFAULT_FILES.get(object_type, '')
            if not path:
                continue
            if path not in found:
                found[path] = _find(path, folders)
            yield object_type, item, field, path, found[path]


def _object_name(object_type: str, item: Any) -> str:
    """The type and the name of an object, or its type alone if it has no name."""
    return f'{object_type} {str(getattr(item, "Name", "")).strip()}'.strip()


def _some_of(names: Sequence[str]) -> str:
    """The first of some names, and the number of the others."""
    more = f' and {len(names) - _NAMES_SHOWN} more' if len(names) > _NAMES_SHOWN else ''
    return ', '.join(names[:_NAMES_SHOWN]) + more


def missing_files_message(idf: Any, folders: Optional[Sequence[Union[str, os.PathLike]]] = None) -> str:
    """The files of a model (:data:`FILE_FIELDS`) that are not where EnergyPlus looks for them, for the error of its
    simulation (since accim 1.2.0): the message of EnergyPlus does not name the object of a table or of a window, and
    the folders in it are those of the copy that accim simulates. For a model whose paths
    :func:`absolute_schedule_files` has not changed yet.

    :param idf: The model (eppy).
    :param folders: Those of :func:`absolute_schedule_files`.
    :return: The files with their objects, and the folders; '' if there are all the files.
    """
    folders = [os.path.abspath(folder) for folder in folders or (os.getcwd(), model_folder(idf))]
    missing: Dict[str, List[str]] = {}
    for object_type, item, _, path, file in _files(idf, folders):
        if file is None:
            # With the letters of the IDF file, if eppy read others
            written = [text for text, encoding in _paths_of_the_file(path) if encoding is not None]
            missing.setdefault((written or [path])[0], []).append(_object_name(object_type, item))
    if not missing:
        return ''
    files = [f'{path} ({_some_of(names)})' for path, names in missing.items()]
    message = f'These files of the model were not found: {_some_of(files)}.'
    if not all(os.path.isabs(path) for path in missing):
        message += f' The relative paths were looked for in {" and in ".join(dict.fromkeys(folders))}.'
    return message


def _encoding_of_the_plugins(model: Any) -> Optional[str]:
    """The encoding with which EnergyPlus takes the folders of the Python plugins, by the version of a model. On
    Windows, 25.1, 25.2 and 26.2 take them as the paths of the files (:data:`_ENCODING_OF_PATHS`), and 9.4 and 9.6 in
    UTF-8; with other letters, they stop or do not find the modules. None for the versions between them, where it was
    not measured.
    """
    # ('9.4.0.002', in the IDFs of DesignBuilder)
    version = tuple(int(part) for item in _objects(model, 'Version')[:1]
                    for part in re.findall(r'\d+', str(item.Version_Identifier))[:2])
    if sys.platform != 'win32' or version >= (25, 1):
        return _ENCODING_OF_PATHS
    return 'utf-8' if version and version <= (9, 6) else None


def _give_search_paths(model: Any, folders: Sequence[Union[str, os.PathLike]],
                       run_folder: Union[str, os.PathLike, None]) -> Dict[str, str]:
    """Give a model with Python plugins the folders where EnergyPlus looks for their modules, which are others for a
    copy of the model: the current one and that of the IDF, unless its PythonPlugin:SearchPaths object says No, and
    those of the relative paths of that object, which EnergyPlus takes from the current folder.

    :param run_folder: The folder where EnergyPlus runs, for the paths from it of the folders whose absolute paths it
        does not open. Without it, those folders are left out.
    :return: ``{'PythonPlugin:SearchPaths': the paths}``, or an empty dictionary if they do not change.
    """
    if not _objects(model, 'PythonPlugin:Instance'):
        return {}
    encoding = _encoding_of_the_plugins(model)

    def path_in_a_field(folder: str) -> Optional[str]:
        if run_folder is not None:
            try:
                folder = path_from(folder, run_folder, field=True)
            except ValueError:  # On another drive (Windows)
                pass
        if folder.isascii():
            return folder if opens(folder, field=True) else None
        if encoding is None or any(character in folder for character in NOT_IN_A_FIELD):
            return None
        return _text_in_a_model(folder, encoding)

    paths = next(iter(_objects(model, 'PythonPlugin:SearchPaths')), None)
    own = [] if paths is None else [
        str(path).strip() for path in paths.fieldvalues[paths.fieldnames.index('Search_Path_1'):] if str(path).strip()]
    # EnergyPlus gives priority to the last one
    searched = [path_in_a_field(os.path.abspath(folder)) for folder, field in zip(folders, _SEARCHED_FOLDERS)
                if str(getattr(paths, field, '')).strip().upper() != 'NO']
    searched = [folder for folder in dict.fromkeys(searched) if folder is not None and folder not in own]
    for path in own:
        candidates = (os.path.abspath(os.path.join(os.fspath(folders[0]), text.replace('\\', '/')))
                      for text, _ in _paths_of_the_file(path))
        folder = next((folder for folder in candidates if os.path.isdir(folder)), None)
        searched.append((folder and path_in_a_field(folder)) or path)
    if searched == own:
        return {}
    if paths is None:
        paths = model.newidfobject('PythonPlugin:SearchPaths', Name='Search Paths')
    for number, path in enumerate(searched, start=1):
        setattr(paths, f'Search_Path_{number}', path)
    return {'PythonPlugin:SearchPaths': os.pathsep.join(searched)}


def absolute_schedule_files(idf: Any, folders: Optional[Sequence[Union[str, os.PathLike]]] = None,
                            idf_writer: str = 'eppy_units_table', copies: Union[str, os.PathLike, None] = None,
                            run_folder: Union[str, os.PathLike, None] = None) -> Dict[str, str]:
    """Give the objects of a model that read files with relative paths, such as a Schedule:File or a Table:Lookup (all
    the types of :data:`FILE_FIELDS`), the absolute paths of those files, looked for in the folders given, in their
    order: by default, the current folder and the folder of the model, where EnergyPlus looks for them (measured with
    EnergyPlus 25.1 on 2026-11-18). The paths of files that are not found there do not change
    (:func:`missing_files_message` names them). A model with Python plugins (PythonPlugin:Instance) gets those folders,
    where EnergyPlus looks for their modules, in its PythonPlugin:SearchPaths object.

    The runners of accim do it in the copies of the models that they simulate in other folders (``run_ep``, with both
    backends, and the parametric module, with the models that it gets), where EnergyPlus would not find the files:
    before accim 1.2.0, it stopped there with an error such as ``Schedule:File="...", File Name: "..." not found`` with
    any model with relative paths.

    :param idf: The model (eppy), changed in place, or the path of an IDF file, which is read
        (:func:`accim.sim.accis.load_idf`) and saved again with eppy if a path changes.
    :param folders: The folders where the files are looked for: the current folder of the simulation of the model itself
        and that of the model. None for the current folder and that of :func:`model_folder`.
    :param idf_writer: How eppy saves the file of a path (:func:`accim.sim.accis.units_from_table`): 'eppy_units_table'
        (the default) or 'eppy'.
    :param copies: The folder of a simulation, for copies of the files that EnergyPlus may not open on Windows, such as
        those of a folder with an accent in its path, or on any system, as those of one with a comma
        (:func:`accim.energyplus.opens`): those of the relative paths and those of the absolute ones, which accim
        writes. None to give the paths as they are.
    :param run_folder: The folder where EnergyPlus runs. With ``copies``, it gets their paths from there if it does not
        open their absolute ones either (:func:`accim.energyplus.path_from`). Without them, the files that it finds from
        there keep their relative paths if it may not open their absolute ones: those of the models of the studies,
        which it simulates in the folder that is the current one when they run.
    :return: The new paths, by the name of the Schedule:File object; those of the other types, by their type and their
        name ('Table:Lookup <name>').
    :raises ValueError: Without ``copies``, if the absolute path of a file has a character that a model cannot have in a
        field (',', ';' or '!').
    """
    model, from_file = _model(idf)
    if folders is None:
        folders = (os.getcwd(), model_folder(model))
    changed: Dict[str, str] = {}
    copied: Dict[str, str] = {}
    for object_type, item, field, path, found in _files(model, folders):
        if found is None or os.path.isabs(path) and (copies is None or opens(path, field=True)):
            continue
        file = str(found)
        if copies is None:
            if run_folder is not None and not opens(file, field=True) and _find(path, [run_folder]) == found:
                if path.isascii():
                    continue
                # With its own letters: EnergyPlus does not find those of an IDF file in UTF-8 on Windows
                file = os.path.relpath(file, run_folder)
            _check_path(file, object_type)
        else:
            if file not in copied:
                # With its extension, which tells EnergyPlus how to read it
                copy = Path(copies) / f'file_{len(copied)}{found.suffix}'
                copied[file] = path_from(file_to_open(file, copy, field=True), run_folder, field=True)
            file = copied[file]
        setattr(item, field, _text_in_a_model(file) or file)
        changed[str(item.Name) if object_type == 'Schedule:File' else _object_name(object_type, item)] = file
    changed.update(_give_search_paths(model, folders, None if copies is None else run_folder))
    if changed and from_file:
        from accim.sim.accis import units_from_table

        with units_from_table(idf_writer):
            model.save()
    return changed
