# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Run the simulations of the IDFs and EPWs of the working folder.

Each IDF is run with each EPW, in parallel, and the output files are named 'IDF name[EPW name'
(for instance 'model[CS_INT EN16798[...[NS_X[Seville.csv'), as EP-Launch names them.

Two backends run the EMS programs of the output IDFs of accim:

- 'ems' (default): EnergyPlus runs them with its Energy Management System.
- 'api': EnergyPlus runs through its Python API, and the programs run in Python
  (:mod:`accim.sim.energyplus_api`), with the same results.
"""

import os
import re
import shutil
import sys
import tempfile
import warnings
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Mapping, Optional, Sequence

from eppy.modeleditor import IDDAlreadySetError, IDF

from accim._deprecation import deprecated_alias
from accim._stack_level import find_stack_level
from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS
from accim.energyplus import (RUN_PREFIX, _extended, cannot_write, csv_output_names, file_to_open, find_energyplus,
                              folder_of_runs, idd_path, read_idf_version, remove_files_in_use)
from accim.run._simulations import Simulation, energyplus_command, run_all, same_files_message, say

__all__ = ['BACKENDS', 'get_iddfile_from_idfs', 'make_eplaunch_options', 'remove_files', 'removefiles', 'runEp',
           'run_ep', 'simulation_name']

#: 'ems' runs the EMS programs with the EMS of EnergyPlus; 'api', in Python through the API of EnergyPlus
BACKENDS = ('ems', 'api')
#: In the folder of a simulation, that of its results until they get their names
_RESULTS = 'results'
_VERSIONS = list(SUPPORTED_ENERGYPLUS_VERSIONS) + ['auto']


def get_iddfile_from_idfs(idfnames: Sequence[str]) -> str:
    """The path of the IDD file of the EnergyPlus version of the IDFs.

    eppy uses a single IDD file in each Python session, therefore all IDFs must be of the same
    EnergyPlus version.

    :param idfnames: The IDF file names.
    :return: The path of the IDD file, for instance 'C:/EnergyPlusV26-2-0/Energy+.idd' (see
        :func:`accim.energyplus.idd_path`).
    :raises ValueError: If the IDFs are of different or unsupported versions, or have no Version object.
    """
    versions = set()
    for idfname in idfnames:
        with open(idfname, 'r', encoding='utf-8', errors='ignore') as f:
            match = re.search(r'^\s*Version\s*,\s*(\d+)\.(\d+)', f.read(), re.IGNORECASE | re.MULTILINE)
        if match is None:
            raise ValueError(f'The EnergyPlus version of {idfname} could not be read.')
        versions.add(f'{int(match.group(1))}.{int(match.group(2))}')
    versions = sorted(versions)
    if len(versions) > 1:
        raise ValueError(
            f'The IDFs are of different EnergyPlus versions ({", ".join(versions)}). '
            f'Please run the IDFs of each version separately, or update them to the same version.'
        )
    if versions[0] not in SUPPORTED_ENERGYPLUS_VERSIONS:
        raise ValueError(
            f'The IDFs are of EnergyPlus {versions[0]}, which is not supported. '
            f'The supported versions are: {list(SUPPORTED_ENERGYPLUS_VERSIONS)}'
        )
    return idd_path(versions[0])


def _stem(name: str, extension: str) -> str:
    base = os.path.basename(name)
    return base[:-len(extension)] if base.lower().endswith(extension) else base


def simulation_name(idf: str, epw: str) -> str:
    """The name of the output files of the simulation of an IDF with an EPW: 'IDF name[EPW name'.

    :param idf: The name or path of the IDF file (with or without '.idf').
    :param epw: The name or path of the EPW file (with or without '.epw').
    """
    return f'{_stem(idf, ".idf")}[{_stem(epw, ".epw")}'


def make_eplaunch_options(idf, epw: str) -> dict:
    """The options to run an IDF like EP-Launch on Windows, with the names of those of eppy's ``run``.

    :param idf: The eppy IDF object.
    :param epw: The name of the EPW file (with or without '.epw').
    """
    # The major, minor and patch numbers ('9.4.0.002' of DesignBuilder is '9-4-0', '23.1' is '23-1-0')
    idfversion = [item.strip() for item in idf.idfobjects['version'][0].Version_Identifier.split('.')][:3]
    idfversion.extend([0] * (3 - len(idfversion)))
    idfversionstr = '-'.join([str(item) for item in idfversion])
    return {
        'ep_version': idfversionstr,
        'output_prefix': simulation_name(idf.idfname, epw),
        'output_suffix': 'C',
        'output_directory': os.path.dirname(idf.idfname),
        'readvars': True,
        'expandobjects': True,
    }


def _check_version(energyplus_version: Optional[str]) -> str:
    """The EnergyPlus version to use, 'auto' for None.

    :raises ValueError: If it is not one of the versions of accim nor 'auto'.
    """
    if energyplus_version is None:
        return 'auto'
    version = str(energyplus_version).lower()
    if version not in _VERSIONS:
        raise ValueError(f'{energyplus_version!r} is not a valid energyplus_version. Valid values: {_VERSIONS}.')
    return version


def _check_version_of_idfs(idfnames: Sequence[str], energyplus_version: str) -> None:
    """Check that the IDFs are of the EnergyPlus version given: each one is simulated with the version of its
    ``Version`` object, and with the IDD of another one eppy would take the fields of its objects for others.

    :raises ValueError: If some are of another version.
    """
    others = {}
    for name in idfnames:
        version = read_idf_version(name)
        if version != energyplus_version:
            others.setdefault(version, []).append(name)
    if others:
        listed = '; '.join(f'EnergyPlus {version}: {names}' for version, names in sorted(others.items()))
        raise ValueError(f"energyplus_version={energyplus_version!r}, but the Version objects of these IDFs are of "
                         f"other versions ({listed}). Give energyplus_version='auto', with which each IDF is simulated "
                         f"with its own version, or update them with the IDFVersionUpdater of EnergyPlus.")


def _idf_names(only_accim_idfs: Optional[bool]) -> List[str]:
    if only_accim_idfs is None:
        only_accim_idfs = True
    return sorted(x for x in os.listdir() if x.endswith('.idf') and ('[' in x or not only_accim_idfs))


def _warn_nothing_to_simulate(idfnames: Sequence[str], epwnames: Sequence[str]) -> None:
    """Warn that the working folder has no simulations for :func:`run_ep`, and why: it would end without a word."""
    missing = []
    if not idfnames:
        others = _idf_names(only_accim_idfs=False)
        missing.append(f"none of its IDFs is an output IDF of accim, with '[' in its name ({others}): "
                       f"only_accim_idfs=False simulates them all" if others else 'it has no IDF file (.idf)')
    if not epwnames:
        missing.append('it has no weather file (.epw)')
    warnings.warn(f'run_ep has nothing to simulate in the working folder, {os.getcwd()}: {", and ".join(missing)}.',
                  UserWarning, stacklevel=find_stack_level())


def _confirm(confirm: Optional[bool], number: int) -> bool:
    if confirm is None:
        try:
            answer = input(f'The number of simulations is going to be {number}. Do you still want to proceed? '
                           f'[y or n]: ')
        except (EOFError, RuntimeError) as error:
            # Without a console, input() raises EOFError, or RuntimeError if there is no standard input (pythonw)
            if isinstance(error, RuntimeError) and sys.stdin is not None:
                raise
            raise RuntimeError(f'run_ep asks before running the {number} simulations, and there is no console to '
                               f'answer: call it with confirm=True to run them without asking.') from error
        confirm = answer == 'y'
    if not confirm:
        print('Run has been shut down')
    return bool(confirm)


def run_ep(
    only_accim_idfs: Optional[bool] = None,
    confirm: Optional[bool] = None,
    processes: int = 2,
    energyplus_version: Optional[str] = None,
    backend: str = 'ems',
    hooks: Optional[Sequence[Callable]] = None,
    idf_writer: str = 'eppy_units_table',
):
    """Run the simulations of the IDFs and EPWs in the working folder, with the EnergyPlus version of each IDF.

    :param only_accim_idfs: True to run only the output IDFs of accim (those with '[' in the name), False to
        run all IDFs; None is True. If the folder has none of them, or no EPW, a warning says it (since 2027-01-01).
    :param confirm: True to run the simulations without asking, False to cancel them; None to ask, after printing
        them.
    :param processes: The number of simulations that run at the same time; 0 (since accim 1.2.0) runs them one after
        the other in the current process. With ``backend='ems'``, EnergyPlus runs as a subprocess for each simulation,
        and a negative number is the number of CPUs less that number (-1, all but one). With ``backend='api'``, each
        simulation runs in a new Python process, which imports the script that calls run_ep: the call must be under
        ``if __name__ == '__main__':``, unless ``processes`` is 0 (see
        :func:`accim.sim.energyplus_api.run_simulations`).
    :param energyplus_version: The EnergyPlus version of the IDFs, from '9.1' to '26.2', or 'auto' to read it
        from the IDFs; None is 'auto'. With ``backend='ems'``, an IDF of another version than the one given is an error
        (since accim 1.2.0; before, it was read with the IDD of the version given and simulated with its own). With
        ``backend='api'``, the version of each IDF is used.
    :param backend: 'ems' to run the EMS programs with the EMS of EnergyPlus, or 'api' to run them in Python through
        the API of EnergyPlus (EnergyPlus 24.2 or later), with the same results.
    :param hooks: With ``backend='api'`` (since accim 1.2.0), functions called at each calling point of each simulation,
        as ``hook(controller, calling_point)``: after the EMS programs (the ``after_programs`` of
        :func:`accim.sim.energyplus_api.run_simulation`), or before them if their attribute ``runs_before_programs`` is
        True (``before_programs``), as the hooks of the setpoints of the ATHB and of the SET
        (:func:`accim.sim.comfort_hooks.apply_athb_setpoints` and :func:`accim.sim.comfort_hooks.apply_set_setpoints`),
        whose setpoints the EMS programs of the timestep take;
        the same hooks run in every simulation of the folder; they run in the processes of the simulations, so they
        must be objects that can be pickled (functions or instances of classes defined at the top level of a module).
        Without a hook that runs before the EMS programs among them (none at all, for instance), each model that keeps
        the arguments of the hook of its setpoints (since accim 1.2.0, those prepared by ``apply_set_setpoints``,
        ``apply_sun2026_setpoints``, ``apply_athb_setpoints`` and ``apply_pmv_hook_setpoints`` of
        :mod:`accim.sim.comfort_hooks`: :mod:`accim.sim.ems.hook_arguments`) is simulated with the hook made from them
        in the process of its simulation (:func:`accim.sim.comfort_hooks.hook_from_file`; the argument ``kept_hook``
        of :func:`accim.sim.energyplus_api.run_simulation`): the folder can have models of several hooks, and models
        without one, and nothing but ``backend='api'`` has to be given.
    :param idf_writer: How eppy writes the copies of the models that are simulated (since accim 1.2.0):
        'eppy_units_table' (the default), with the units of the fields read from a table, which with eppy 0.6 writes
        the same files in a fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is.
        With ``backend='api'``, the processes of the simulations write their copies the same way.
    :return: With ``backend='api'``, the results of the simulations
        (:class:`accim.sim.energyplus_api.SimulationResult`); otherwise, None.
    :raises NotImplementedError: If ``hooks`` are given with ``backend='ems'``, whose EMS runs the programs in
        EnergyPlus.
    :raises FileNotFoundError: With ``backend='ems'``, if the EnergyPlus version of an IDF is not installed
        (:func:`accim.energyplus.find_energyplus`).
    :raises RuntimeError: With ``backend='ems'``, if a simulation fails: when all the others have ended, with the
        names of those that failed and the end of their .err files. With both backends, if ``confirm`` is None and
        there is no console to answer, or if the call is made while a process of a simulation imports the script.
    :raises ValueError: If ``energyplus_version`` is not one of those above; or with ``backend='ems'``, if an IDF is
        of another version than the one given, or if a model of the folder is prepared for the setpoints of a hook of
        the backend of the API (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`, ``apply_pmv_hook_setpoints``,
        ``apply_set_setpoints`` or ``apply_sun2026_setpoints``: it has the programs ``ApplyHookSetpoints_<zone>``):
        the EMS backend would run it without the hook, with the setpoints of the comfort standard of its zones and the
        outputs of the hook at 0 (since accim 1.2.0; finding A4 of the self-audit of 2026-11-11). With
        ``backend='api'``, a model prepared for a hook that gets no hook with ``runs_before_programs`` and keeps no
        arguments of its own (a model prepared before accim kept them) is simulated like that, with a warning
        (:class:`accim.sim.ems.hook_setpoints.MissingHookWarning`). The zones with the fallback of the EMS of the
        setpoints of the SET (``apply_set_setpoints`` or ``apply_sun2026_setpoints`` with ``ems_fallback=True``,
        :mod:`accim.sim.ems.set_feedback`) need no hook: neither the error nor the warning names their models, which
        the EMS backend simulates with the setpoints of the fallback, and the backend of the API with those of the
        hook that they keep.

    Both backends simulate a copy of each IDF in another folder, so the objects that read files with relative paths,
    such as those of a Schedule:File, a Table:Lookup or a Construction:WindowDataFile, get in the copy the absolute
    paths of those files, in the working folder, where EnergyPlus also finds the modules of the Python plugins of the
    model (:func:`accim.sim.schedule_files.absolute_schedule_files`; since accim 1.2.0; before, EnergyPlus stopped with
    an error such as ``Schedule:File="...", File Name: "..." not found``). The error of a simulation that fails names
    the files that are not there, with their objects. The copy has the text of the numbers of the IDF
    (:func:`accim.sim.accis.numbers_as_text`, since accim 1.2.0), so the results are those of EnergyPlus with the IDF
    itself; before, eppy wrote the numbers wider than 18 characters with 7 significant digits, such as the
    coefficients of the curves of the VRF systems of the models of ``add_accis_to_idf``, whose results then differed
    in their last digits.

    The names of the IDF and EPW files, and the path of the working folder, can have any character (an accent, for
    instance; since accim 1.2.0). On Windows, EnergyPlus does not write all the output files with those that are not
    ASCII or an exclamation mark, nor if their paths have 260 characters or more
    (:func:`accim.energyplus.cannot_write`). It writes the files of these simulations with other names, in a folder of
    their own, and they get their names in the working folder when each simulation ends, also if it failed, but for its
    CSV files. If the run is interrupted, the files of a simulation of before stay as they were. If a file cannot be
    put there (one of before is open in another program, for instance), the simulation counts as failed, and its error
    says where the file is. A warning names the simulations that wrote no CSV file when all have ended, and another one,
    before they run, those with the same name ('a.idf' with 'b[c.epw', and 'a[b.idf' with 'c.epw'), of which only the
    files of one stay.

    Ctrl+C, or the interruption of a notebook, ends the simulations in course and those that wait, with both backends
    and any number of ``processes``, and is raised as ``KeyboardInterrupt``. With ``backend='api'`` and
    ``processes=0``, EnergyPlus runs in the current process and first ends the sizing, if it is sizing the systems
    (:func:`accim.sim.energyplus_api.run_simulation`).

    EnergyPlus sizes the HVAC systems of each IDF with its design days, whatever the weather file is: a warning names,
    before the simulations, the IDFs whose design days are much milder than some of the EPWs
    (:class:`accim.sim.design_days.DesignDaysWarning`, since 2027-01-01).

    :func:`accim.run.estimate_results_size` estimates the size of the results before running them.
    """
    if backend not in BACKENDS:
        raise ValueError(f'{backend!r} is not a valid backend. Valid values: {list(BACKENDS)}.')
    if hooks and backend != 'api':
        raise NotImplementedError("hooks need run_ep(backend='api'): the EMS of EnergyPlus cannot run Python code (the "
                                  "setpoints of the ATHB, for instance).")
    from accim.sim.accis import IDF_WRITERS, check_idf_writer, units_from_table

    check_idf_writer(idf_writer)
    energyplus_version = _check_version(energyplus_version)
    from accim.sim.energyplus_api.runner import check_main_guard

    check_main_guard()
    idfnames = _idf_names(only_accim_idfs)
    epwnames = sorted(x for x in os.listdir() if x.endswith('.epw'))
    _check_setpoint_hooks(idfnames, backend, hooks)

    print('The IDFs we are going to run are:')
    say('\n'.join(idfnames))
    print(f' and the No. of IDFs is going to be {len(idfnames)}')
    print('The EPWs we are going to run are:')
    say('\n'.join(epwnames))
    print(f' and the No. of EPWs is going to be {len(epwnames)}')
    print('Therefore, the simulations are going to be:')
    pairs = [(idf, epw) for idf in idfnames for epw in epwnames]
    for idf, epw in pairs:
        say(simulation_name(idf, epw))
    print(f' and the No. of simulations is going to be {len(pairs)}')
    if not pairs:
        _warn_nothing_to_simulate(idfnames, epwnames)

    from accim.sim.design_days import warn_mild_design_days

    warn_mild_design_days((idf, idf, epwnames) for idf in idfnames)

    if backend == 'api':
        if not _confirm(confirm, len(pairs)):
            return []
        from accim.sim.energyplus_api import run_simulations
        jobs = [(idf, epw, {'output_directory': os.getcwd(), 'output_prefix': simulation_name(idf, epw)})
                for idf, epw in pairs]
        # The processes of the simulations write their copies with the default of run_simulation, unless another
        # idf_writer is asked for here
        arguments = {} if idf_writer == IDF_WRITERS[0] else {'idf_writer': idf_writer}
        before = [hook for hook in hooks or () if getattr(hook, 'runs_before_programs', False)]
        if not before and _models_keeping_a_hook(idfnames):
            # No hook of the setpoints is given: each model runs with the hook of the arguments that it keeps, made in
            # the process of its simulation
            arguments['kept_hook'] = True
        if hooks:
            after = [hook for hook in hooks if not getattr(hook, 'runs_before_programs', False)]
            arguments.update(before_programs=before, after_programs=after)
        return run_simulations(jobs, processes=processes, **arguments)

    if energyplus_version == 'auto':
        iddfile = get_iddfile_from_idfs(idfnames) if idfnames else None
    else:
        _check_version_of_idfs(idfnames, energyplus_version)
        iddfile = idd_path(energyplus_version)
    same_files = same_files_message((simulation_name(idf, epw), idf, epw) for idf, epw in pairs)
    if same_files:
        # The backend of the API gives it too, when it runs them
        warnings.warn(same_files, RuntimeWarning, stacklevel=find_stack_level())
    if not _confirm(confirm, len(pairs)):
        return None
    # Before the IDD is set: eppy keeps it for the whole session, and that of a version that is not installed would
    # stay after installing it
    versions = {read_idf_version(idf) for idf in idfnames}
    if energyplus_version != 'auto':
        versions.add(energyplus_version)
    folders = {version: find_energyplus(version) for version in sorted(versions)}
    if iddfile is not None:
        try:
            IDF.setiddname(iddfile)
        except IDDAlreadySetError:
            print('IDD was already set.')
    # In the working folder, where the outputs are, unless EnergyPlus cannot run in a folder there
    work = tempfile.mkdtemp(prefix='accim_run_ep_', dir=folder_of_runs([os.getcwd(), tempfile.gettempdir()]))
    try:
        run_all(_prepared_simulations(idfnames, epwnames, folders, Path(work), idf_writer), len(pairs), processes)
    finally:
        _remove_work(work)
    return None


def _remove_work(work: str) -> None:
    """Remove the folder of the copies of run_ep, but for the results that are still there because they could not be put
    in the working folder (:func:`accim.energyplus.put_output_files`), which the error of their simulation names."""
    results = {folder for folder, _, files in os.walk(work)
               if files and _RESULTS in Path(folder).relative_to(work).parts}
    if not results:
        remove_files_in_use([work])
        return
    for folder, _, files in os.walk(work, topdown=False):
        if folder not in results:
            remove_files_in_use(os.path.join(folder, file) for file in files)
            try:
                os.rmdir(folder)
            except OSError:
                # It has some of those results
                pass


def _prepared_simulations(idfnames: Sequence[str], epwnames: Sequence[str], folders: Mapping[str, Path], work: Path,
                          idf_writer: str) -> Iterator[Simulation]:
    """The simulations of each IDF with each EPW for the EMS backend. The copy of each model that EnergyPlus simulates
    is written when its first simulation is asked for.

    :param idfnames: The IDFs, in the working folder.
    :param epwnames: The EPWs, in the working folder.
    :param folders: The folders of the EnergyPlus installations, by version.
    :param work: The folder of the copies, and of the folders where EnergyPlus runs.
    :param idf_writer: How eppy writes the copies.
    """
    from accim.sim.accis import check_that_eppy_reads, numbers_as_text, units_from_table
    from accim.sim.schedule_files import absolute_schedule_files, missing_files_message

    # The path of each weather file, or that of its copy
    weather: Dict[str, str] = {}
    for number, idf in enumerate(idfnames if epwnames else ()):
        copy = work / f'idf_{number}' / 'in.idf'
        try:
            copy.parent.mkdir()
            # A file that eppy does not read as it is would be simulated as another model
            check_that_eppy_reads(idf)
            # The copy has the text of the numbers of the file
            with numbers_as_text():
                model = IDF(idf)
            # EnergyPlus simulates the copy in other folders, where it would not find the files of the relative paths
            # of the model
            missing_files = missing_files_message(model)
            absolute_schedule_files(model, copies=copy.parent, run_folder=copy.parent / 'epw_0' / 'run')
            with units_from_table(idf_writer):
                model.saveas(str(copy))
            # saveas gives the model the name of the copy, and the output files have that of the IDF
            model.idfname = idf
            energyplus = folders[read_idf_version(idf)]
            options = [make_eplaunch_options(model, epw) for epw in epwnames]
        except Exception as error:  # noqa: BLE001 (the other models are simulated, and run_all raises it)
            for epw in epwnames:
                name = simulation_name(idf, epw)
                yield Simulation(name, csv_files=[os.path.abspath(file) for file in csv_output_names(name)],
                                 error=f'the model could not be prepared: {type(error).__name__}: {error}')
            continue
        for order, (epw, option) in enumerate(zip(epwnames, options)):
            # A copy for each simulation: EnergyPlus writes the files of ReadVarsESO (in.rvi) next to its IDF
            folder = copy.parent / f'epw_{order}'
            run_folder = str(folder / 'run')
            os.makedirs(run_folder)
            shutil.copyfile(copy, folder / 'in.idf')
            name = option['output_prefix']
            # Not the absolute path of both: Windows takes the dots and the blanks at the end off it, and the files of
            # 'Seville .epw' would have the names of those of 'Seville.epw'
            output = os.path.join(os.path.abspath(option['output_directory']), name)
            csv_files = csv_output_names(output, option['output_suffix'])
            try:
                if epw not in weather:
                    weather[epw] = file_to_open(epw, work / f'weather_{order}.epw')
            except OSError as error:
                yield Simulation(name, csv_files=csv_files, error=f'the weather file could not be copied: {error}')
                continue
            written, elsewhere = output, cannot_write(output)
            if elsewhere:
                (folder / _RESULTS).mkdir()
                written = str(folder / _RESULTS / RUN_PREFIX)
            directory, prefix = os.path.split(written)
            command = energyplus_command(energyplus, str(folder / 'in.idf'), weather[epw],
                                         dict(option, output_directory=directory, output_prefix=prefix), run_folder)
            yield Simulation(name, command, run_folder, written + '.err',
                             missing_files=missing_files, csv_file=written + '.csv' if option.get('readvars') else '',
                             csv_files=csv_files, output=output, elsewhere=elsewhere)


def _models_keeping_a_hook(idfnames: Sequence[str]) -> List[str]:
    """The models of the folder that keep the arguments of the hook of their setpoints (since accim 1.2.0,
    :mod:`accim.sim.ems.hook_arguments`: read from the text of each IDF file, without eppy), which the backend of the
    API simulates with the hook made from them."""
    from accim.sim.energyplus_api.runner import keeps_a_hook

    return [name for name in idfnames if keeps_a_hook(name)]


def _check_setpoint_hooks(idfnames: Sequence[str], backend: str, hooks: Optional[Sequence[Callable]]) -> None:
    """The models of the folder prepared for the setpoints of a hook of the backend of the Python API
    (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`, ``apply_pmv_hook_setpoints``, ``apply_set_setpoints`` and
    ``apply_sun2026_setpoints``, which give them the programs ``ApplyHookSetpoints_<zone>``) cannot be simulated with
    the EMS backend, which would run them without the hook, with the setpoints of the comfort standard of their zones
    and the outputs of the hook at 0 (finding A4 of the self-audit of 2026-11-11, decided on 2026-11-12): a ValueError
    names them. With the backend of the API, :func:`accim.sim.energyplus_api.run_simulations` warns of those that get
    no hook before their EMS programs (``hooks`` with ``runs_before_programs``, or the hook that each model keeps).
    The zones with the fallback of the EMS of the setpoints of the SET (``SetSETFeedback_<zone>``,
    :mod:`accim.sim.ems.set_feedback`) need no hook, so their models are not named.

    :raises ValueError: With ``backend='ems'``, if a model of the folder is prepared for a hook.
    """
    if backend != 'ems':
        return
    from accim.sim.ems.hook_setpoints import hook_zones_of_file, missing_hook_message
    from accim.sim.ems.set_feedback import feedback_zones_of_file, zones_needing_a_hook

    # The zones with the fallback of the EMS of the setpoints of the SET do not need the hook
    # (accim.sim.ems.set_feedback)
    prepared = [name for name in idfnames
                if zones_needing_a_hook(hook_zones_of_file(name), feedback_zones_of_file(name))]
    if prepared:
        raise ValueError(missing_hook_message(prepared, 'ems'))


def remove_files() -> None:
    """Delete the simulation files written by :func:`run_ep` in the working folder, except '.py', '.idf',
    '.epw', '.csv', '.eso' and '.eio'.

    'Table.csv', 'Meter.csv', 'Zsz.csv', 'Ssz.csv' and 'Spsz.csv' files are deleted as well. run_ep names the
    simulation files 'IDF name[EPW name', so only the files whose name contains '[' are deleted: other files and
    subfolders are kept. The '.eio' files are kept (since accim 1.2.0): they have the floor area and the volume of the
    zones as EnergyPlus calculated them, which :class:`accim.data.postprocessing.main.Table` checks those
    of the CSV files with.
    """
    extensions = ('.py', '.idf', '.epw', '.csv', '.eso', '.eio')
    csv_extensions = ('Table.csv', 'Meter.csv', 'Zsz.csv', 'Ssz.csv', 'Spsz.csv')
    for file in os.listdir():
        # run_ep can write files whose paths Windows only opens as extended ones
        path = _extended(os.path.abspath(file))
        if '[' in file and os.path.isfile(path) and (not file.endswith(extensions) or file.endswith(csv_extensions)):
            os.remove(path)


runEp = deprecated_alias(
    run_ep, 'accim.run.run.runEp', 'accim.run.run_ep',
    legacy_kwargs={'runOnlyAccim': 'only_accim_idfs', 'confirmRun': 'confirm', 'num_CPUs': 'processes',
                   'EnergyPlus_version': 'energyplus_version'})
removefiles = deprecated_alias(remove_files, 'accim.run.run.removefiles', 'accim.run.remove_files')
