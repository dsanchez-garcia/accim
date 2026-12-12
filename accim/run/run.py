# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Run the simulations of the IDFs and EPWs of the working folder.

Each IDF is run with each EPW, in parallel, and the output files are named 'IDF name[EPW name'
(for instance 'model[CS_INT EN16798[...[NS_X[Seville.csv'), as EP-Launch names them.

Two backends run the EMS programs of the output IDFs of accim:

- 'ems' (default): EnergyPlus runs them with its Energy Management System, through eppy.
- 'api': EnergyPlus runs through its Python API, and the programs run in Python
  (:mod:`accim.sim.energyplus_api`), with the same results.
"""

import os
import re
import shutil
from typing import Callable, List, Optional, Sequence

from eppy.modeleditor import IDDAlreadySetError, IDF
from eppy.runner.run_functions import runIDFs

from accim._deprecation import deprecated_alias
from accim.constants import SUPPORTED_ENERGYPLUS_VERSIONS
from accim.energyplus import idd_path

__all__ = ['BACKENDS', 'get_iddfile_from_idfs', 'make_eplaunch_options', 'remove_files', 'removefiles', 'runEp',
           'run_ep', 'simulation_name']

#: 'ems' runs the EMS programs with the EMS of EnergyPlus; 'api', in Python through the API of EnergyPlus
BACKENDS = ('ems', 'api')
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
    """The options of eppy's runIDFs to run an IDF like EP-Launch on Windows.

    :param idf: The eppy IDF object.
    :param epw: The name of the EPW file (with or without '.epw').
    """
    # The major, minor and patch numbers ('9.4.0.002' of DesignBuilder is '9-4-0', '23.1' is '23-1-0')
    idfversion = [item.strip() for item in idf.idfobjects['version'][0].Version_Identifier.split('.')][:3]
    idfversion.extend([0] * (3 - len(idfversion)))
    idfversionstr = '-'.join([str(item) for item in idfversion])
    return {
        'ep_version': idfversionstr,  # runIDFs needs the version number
        'output_prefix': simulation_name(idf.idfname, epw),
        'output_suffix': 'C',
        'output_directory': os.path.dirname(idf.idfname),
        'readvars': True,
        'expandobjects': True,
    }


def _ask_version(energyplus_version: Optional[str]) -> str:
    if energyplus_version is None:
        print('You must enter an EnergyPlus version from the following list:')
        print(_VERSIONS)
        energyplus_version = input('Please enter the desired EnergyPlus version: ')
    while energyplus_version.lower() not in _VERSIONS:
        print(f'{energyplus_version} is not available. You must enter one of the following list:')
        print(_VERSIONS)
        energyplus_version = input('Please enter the desired EnergyPlus version: ')
    return energyplus_version


def _idf_names(only_accim_idfs: Optional[bool]) -> List[str]:
    if only_accim_idfs is None:
        answer = input('Do you want to run only ACCIM output IDFs? [y or n]: ')
        only_accim_idfs = answer.lower() in ('y', '')
    return sorted(x for x in os.listdir() if x.endswith('.idf') and ('[' in x or not only_accim_idfs))


def _confirm(confirm: Optional[bool], number: int) -> bool:
    if confirm is None:
        answer = input(f'The number of simulations is going to be {number}. Do you still want to proceed? [y or n]: ')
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
        run all IDFs; None to ask.
    :param confirm: True to run the simulations without asking, False to cancel them; None to ask.
    :param processes: The number of simulations that run at the same time; 0 (since accim 1.2.0) runs them one after
        the other in the current process, without multiprocessing (for the environments that do not allow its pipes):
        with ``backend='api'``, see :func:`accim.sim.energyplus_api.run_simulations`; with ``backend='ems'``, eppy runs
        EnergyPlus for each one, and the first simulation that fails stops the others (before accim 1.2.0, 0 was all
        the CPUs, as in eppy's ``runIDFs``). With ``backend='ems'``, a negative number is passed to eppy.
    :param energyplus_version: The EnergyPlus version of the IDFs, from '9.1' to '26.2', or 'auto' to read it
        from the IDFs; None to ask. With ``backend='api'``, the version of each IDF is used.
    :param backend: 'ems' to run the EMS programs with the EMS of EnergyPlus (through eppy), or 'api' to run
        them in Python through the API of EnergyPlus (EnergyPlus 24.2 or later), with the same results.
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
    :raises ValueError: With ``backend='ems'``, if a model of the folder is prepared for the setpoints of a hook of the
        backend of the API (:func:`accim.sim.comfort_hooks.apply_athb_setpoints`, ``apply_pmv_hook_setpoints``,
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

    Both backends simulate a copy of each IDF in another folder, so the Schedule:File objects whose files have relative
    paths (:func:`accim.sim.schedule_files.relative_schedule_files`) get in the copy the absolute paths of those files,
    in the working folder (since accim 1.2.0; before, EnergyPlus stopped with the severe error ``Schedule:File="...",
    File Name: "..." not found``). The copy has the text of the numbers of the IDF
    (:func:`accim.sim.accis.numbers_as_text`, since accim 1.2.0), so the results are those of EnergyPlus with the IDF
    itself; before, eppy wrote the numbers wider than 18 characters with 7 significant digits, such as the
    coefficients of the curves of the VRF systems of the models of ``add_accis_to_idf``, whose results then differed
    in their last digits.

    :func:`accim.run.estimate_results_size` estimates the size of the results before running them.
    """
    if backend not in BACKENDS:
        raise ValueError(f'{backend!r} is not a valid backend. Valid values: {list(BACKENDS)}.')
    if hooks and backend != 'api':
        raise NotImplementedError("hooks need run_ep(backend='api'): the EMS of EnergyPlus cannot run Python code (the "
                                  "setpoints of the ATHB, for instance).")
    from accim.sim.accis import IDF_WRITERS, check_idf_writer, units_from_table

    check_idf_writer(idf_writer)
    if backend == 'api':
        energyplus_version = energyplus_version or 'auto'
    energyplus_version = _ask_version(energyplus_version)
    idfnames = _idf_names(only_accim_idfs)
    epwnames = sorted(x for x in os.listdir() if x.endswith('.epw'))
    _check_setpoint_hooks(idfnames, backend, hooks)

    print('The IDFs we are going to run are:')
    print(*idfnames, sep='\n')
    print(f' and the No. of IDFs is going to be {len(idfnames)}')
    print('The EPWs we are going to run are:')
    print(*epwnames, sep='\n')
    print(f' and the No. of EPWs is going to be {len(epwnames)}')
    print('Therefore, the simulations are going to be:')
    pairs = [(idf, epw) for idf in idfnames for epw in epwnames]
    for idf, epw in pairs:
        print(simulation_name(idf, epw))
    print(f' and the No. of simulations is going to be {len(pairs)}')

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
            return run_simulations(jobs, processes=processes, before_programs=before, after_programs=after,
                                   **arguments)
        return run_simulations(jobs, processes=processes, **arguments)

    if energyplus_version.lower() == 'auto':
        iddfile = get_iddfile_from_idfs(idfnames) if idfnames else None
    else:
        iddfile = idd_path(energyplus_version)
    if iddfile is not None:
        try:
            IDF.setiddname(iddfile)
        except IDDAlreadySetError:
            print('IDD was already set.')
    if not _confirm(confirm, len(pairs)):
        return None
    from accim.sim.accis import numbers_as_text
    from accim.sim.schedule_files import absolute_schedule_files

    runs = []
    for idf, epw in pairs:
        # The copy that eppy simulates has the text of the numbers of the file
        with numbers_as_text():
            model = IDF(idf, epw)
        # eppy simulates a copy of the model in other folders, where EnergyPlus would not find the files of the
        # relative paths of its Schedule:File objects
        absolute_schedule_files(model)
        runs.append((model, make_eplaunch_options(model, epw)))
    # eppy writes the copy of each model in this process, before its simulation (prepare_run of eppy)
    with units_from_table(idf_writer):
        if processes == 0:
            _run_idfs_in_this_process(runs)
        else:
            runIDFs(runs, processes)
    return None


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


def _run_idfs_in_this_process(runs) -> None:
    """Run the simulations of eppy's ``runIDFs`` one after the other in the current process (the same folders and
    files, without multiprocessing): EnergyPlus runs as a subprocess for each one."""
    from eppy.runner.run_functions import multirunner, prepare_run

    shutil.rmtree('multi_runs', ignore_errors=True)
    os.mkdir('multi_runs')
    try:
        for run_id, run in enumerate(runs):
            multirunner(prepare_run(run_id, run))
    finally:
        shutil.rmtree('multi_runs', ignore_errors=True)


def remove_files() -> None:
    """Delete the simulation files written by :func:`run_ep` in the working folder, except '.py', '.idf',
    '.epw', '.csv' and '.eso'.

    'Table.csv', 'Meter.csv' and 'Zsz.csv' files are deleted as well. run_ep names the simulation files
    'IDF name[EPW name', so only the files whose name contains '[' are deleted: other files and subfolders
    are kept.
    """
    extensions = ('.py', '.idf', '.epw', '.csv', '.eso')
    csv_extensions = ('Table.csv', 'Meter.csv', 'Zsz.csv')
    simulation_files = [file for file in os.listdir() if '[' in file and os.path.isfile(file)]
    for file in simulation_files:
        if not file.endswith(extensions) or file.endswith(csv_extensions):
            os.remove(file)


runEp = deprecated_alias(
    run_ep, 'accim.run.run.runEp', 'accim.run.run_ep',
    legacy_kwargs={'runOnlyAccim': 'only_accim_idfs', 'confirmRun': 'confirm', 'num_CPUs': 'processes',
                   'EnergyPlus_version': 'energyplus_version'})
removefiles = deprecated_alias(remove_files, 'accim.run.run.removefiles', 'accim.run.remove_files')
