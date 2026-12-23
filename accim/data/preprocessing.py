# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""
Submodule to perform data processing before simulation run.

:func:`rename_epw_files` renames EPW files for the analysis of the results, showing the names and asking for
confirmation in the console. To do it in two steps, without questions, use
:func:`accim.data.epw_names.plan_epw_names` and :func:`accim.data.epw_names.apply_epw_names`.
"""

import os
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Union

from accim._deprecation import accepts_legacy_kwargs, deprecated_alias
from accim.data.epw_names import (
    NOMINATIM_TIMEOUT,
    NOMINATIM_USER_AGENT,
    EpwName,
    Geocoder,
    PathLike,
    _find_epw_files,
    _targets,
    apply_epw_names,
    capitalize_words,
    give_address,
    import_geopy,
    plan_epw_names,
)

__all__ = [
    'NOMINATIM_TIMEOUT',
    'NOMINATIM_USER_AGENT',
    'apply_epw_names',
    'capitalize_words',
    'give_address',
    'import_geopy',
    'plan_epw_names',
    'rename_epw_files',
]

give_address_ssl = deprecated_alias(give_address, 'accim.data.preprocessing.give_address_ssl',
                                    'accim.data.preprocessing.give_address', version='1.2.0')
give_address_openssl = deprecated_alias(give_address, 'accim.data.preprocessing.give_address_openssl',
                                        'accim.data.preprocessing.give_address', version='1.2.0')


def _confirm(question: str, argument: str) -> bool:
    """Ask a question in the console: True only if the answer is y or yes.

    :raises RuntimeError: If there is no console to answer it.
    """
    try:
        answer = input(f'\n{question} [y/n]: ')
    except (EOFError, RuntimeError) as error:
        # input() raises RuntimeError where Python has no standard input at all, as with pythonw
        raise RuntimeError(f'rename_epw_files asks {question!r}, and there is no console to answer it: give '
                           f'{argument}=True or {argument}=False.') from error
    return answer.strip().lower() in ('y', 'yes')


def _file_names(files: Iterable[str], paths: Sequence[str], argument: str) -> List[str]:
    """The names of the EPW files that an argument gives, with or without their extension.

    :raises ValueError: If one of them is not among the EPW files.
    """
    names = [os.path.basename(path) for path in paths]
    known = {**{os.path.splitext(name)[0]: name for name in names}, **{name: name for name in names}}
    unknown = [file for file in files if file not in known]
    if unknown:
        raise ValueError(f'{argument} has {unknown}, which are not among the EPW files: {names}.')
    return [known[file] for file in files]


def _locations(paths: Sequence[str], rename_city_dict: Optional[Mapping[str, str]],
               country_to_city_dict: Optional[Mapping[str, Iterable[str]]],
               amendments: Optional[Mapping[str, Union[str, Mapping[str, Any]]]]) -> Dict[str, Dict[str, Any]]:
    """The values that the arguments of rename_epw_files give for each EPW file, by its name."""
    locations: Dict[str, Dict[str, Any]] = {}
    for path in paths:
        name = os.path.basename(path)
        values = {}
        for text, city in (rename_city_dict or {}).items():
            if text.lower() in os.path.splitext(name)[0].lower():
                values['city'] = capitalize_words(city)
        for country, cities in (country_to_city_dict or {}).items():
            cities = [cities] if isinstance(cities, str) else cities
            if values.get('city', '').lower() in [capitalize_words(city).lower() for city in cities]:
                values['country'] = capitalize_words(country)
        locations[name] = values
    amendments = amendments or {}
    for name, values in zip(_file_names(amendments, paths, 'amendments'), amendments.values()):
        locations[name].update({'city': values} if isinstance(values, str) else values)
    return locations


def _print_plan(plan: Sequence[EpwName]) -> None:
    """Show the present and the new name of each EPW file, with what is missing, ambiguous or worth knowing."""
    print('The present and new names of the EPW files are:')
    for entry in plan:
        print(f'{entry.file_name} -> {f"{entry.new_name}.epw" if entry.new_name else "?"}')
        if entry.address:
            print(f'    address of its coordinates: {entry.address}')
        if entry.missing:
            print(f'    not found: {", ".join(entry.missing)}')
        for text in entry.ambiguous + entry.notes:
            print(f'    {text}')


@accepts_legacy_kwargs({'filelist': 'epw_files'}, version='1.2.0')
def rename_epw_files(
        epw_files: Union[PathLike, Iterable[PathLike], None] = None,
        rename_city_dict: Optional[Mapping[str, str]] = None,
        country_to_city_dict: Optional[Mapping[str, Iterable[str]]] = None,
        confirm_renaming: Optional[bool] = None,
        confirm_deletion: Optional[bool] = None,
        amendments: Optional[Mapping[str, Union[str, Mapping[str, Any]]]] = None,
        exclusions: Optional[Iterable[str]] = None,
        path: Optional[PathLike] = None,
        output_dir: Optional[PathLike] = None,
        overwrite: bool = False,
        geocode: bool = True,
        geocoder: Optional[Geocoder] = None,
) -> List[str]:
    """
    Copy EPW files with the names 'Country_City_Scenario-Year' or 'Country_City_Present', which Table can split.

    The country and the city are those of the arguments; if they are not given, those of the coordinates of the EPW
    file, in OpenStreetMap; and, without an answer from it, those of the first line of the EPW file or of its name.
    The scenario and the year are those of the name of the file, which is of the present climate if it has no scenario
    (see :func:`accim.data.epw_names.plan_epw_names`).

    The new names are shown, and then it asks for confirmation, unless ``confirm_renaming`` and ``confirm_deletion``
    are given: with both, it asks nothing.

    :param epw_files: The EPW files (names in ``path``, or paths); None for all those of ``path``.
    :param rename_city_dict: The cities, by a text of the names of the EPW files, in any case:
        {'text to search in the name of the EPW file': 'city'}.
    :param country_to_city_dict: The countries of the cities of ``rename_city_dict``: {'country': ['city', 'city']}.
    :param confirm_renaming: True to copy the files with their new names, False only to show the names, None to ask.
    :param confirm_deletion: True to delete the original EPW files once all of them have been copied, False to keep
        them, None to ask. Those that are excluded or that already have their new names are kept.
    :param amendments: The values of some EPW files, instead of those found, by the name of the file: the city, or a
        dictionary with any of the keys 'country', 'city', 'scenario' and 'year'.
    :param exclusions: The names of the EPW files that are left as they are.
    :param path: The folder of the EPW files; None for the working folder.
    :param output_dir: The folder of the copies; None to copy each EPW file to its own folder.
    :param overwrite: True to replace the files that already have the new names.
    :param geocode: False not to use the coordinates, which needs an internet connection.
    :param geocoder: Another reverse geocoder than that of OpenStreetMap (see ``plan_epw_names``).
    :return: The paths of the files written.
    :raises ValueError: If the name of a file is incomplete, two files get the same name, or an argument is not valid.
    :raises FileNotFoundError: If an EPW file does not exist.
    :raises FileExistsError: If a file has already one of the new names, and ``overwrite`` is False.
    :raises RuntimeError: If it has to ask for confirmation and there is no console.
    """
    paths = _find_epw_files(epw_files, path)
    excluded = _file_names([exclusions] if isinstance(exclusions, str) else list(exclusions or []), paths,
                           'exclusions')
    paths = [file for file in paths if os.path.basename(file) not in excluded]
    if not paths:
        print('There are no EPW files to rename.')
        return []

    plan = plan_epw_names(paths, locations=_locations(paths, rename_city_dict, country_to_city_dict, amendments),
                          geocode=geocode, geocoder=geocoder)
    _print_plan(plan)
    if confirm_renaming is not None and not confirm_renaming:
        return []
    # What prevents the renaming is said before asking, and both questions are asked before writing any file
    _targets(plan, output_dir, overwrite)
    if confirm_renaming is None and not _confirm('Do you want to copy the EPW files with their new names?',
                                                 'confirm_renaming'):
        return []
    if confirm_deletion is None:
        confirm_deletion = _confirm('Do you want to delete the original EPW files?', 'confirm_deletion')

    written = apply_epw_names(plan, output_dir=output_dir, overwrite=overwrite, delete_originals=confirm_deletion)
    print(f'\n{len(written)} EPW files have been written:')
    print(*written, sep='\n')
    if confirm_deletion and written:
        print('Their original EPW files have been deleted.')
    return written
