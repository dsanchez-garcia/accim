"""Runtime patches for BESOS evaluator and EnergyPlus execution.

This module injects helper behavior used by optimisation workflows, including
capturing per-run ``in.idf`` files, storing evaluation records, optional cleanup
of simulation outputs, and JSONL logging. Since accim 1.2.0, it also makes BESOS
simulate the models whose setpoints are those of a hook of the backend of the
Python API of EnergyPlus (the setpoints of the SET of
:mod:`accim.sim.comfort_hooks`) with that backend and the hook that each model
keeps (``_ensure_run_energyplus_runs_setpoint_hooks``).

Usage
-----
Import these helpers when configuring BESOS evaluators that need ACCIM-specific
recording and cleanup behavior.

Examples
--------
_ensure_run_energyplus_copies_in_idf()
problem = _patched_to_platypus(evaluator)
"""

import contextlib
import glob
import os
import json
import functools
import importlib.metadata
import multiprocessing
import random
import shutil
import subprocess
import tempfile
import warnings
from accim import _interruption
from accim._stack_level import find_stack_level
from accim.parametric_and_optimisation.file_cleanup import prune_simulation_output_files
from accim.parametric_and_optimisation.optimisation_progress import current_evaluation

#: The versions of besos with which the patches of accim were tested. They replace functions of besos in the whole
#: process, those of this module and those of accim/_besos_compat.py, so another version may need others.
TESTED_BESOS_VERSIONS = ('2.2.3',)
#: True once the version of besos was checked in this process (``check_besos_version``)
_BESOS_VERSION_CHECKED = False
#: True while BESOS simulates the models with the setpoints of a hook as the others (``_without_setpoint_hooks``)
_SETPOINT_HOOKS_BYPASSED = False
#: Size of the objectives of the candidates whose simulation failed (``_results_of_a_failure``)
FAILED_OBJECTIVE = 1e30
#: The arguments of ``besos.eplus_funcs.run_energyplus`` after the path of the model, in their order
_RUN_ENERGYPLUS_ARGUMENTS = ('out_dir', 'epw', 'err_dir', 'schema_file', 'error_mode', 'version', 'ep_path',
                             'expand_objects')

def _besos_version() -> str:
    """The version of the besos that is installed, or 'unknown'."""
    try:
        return importlib.metadata.version('besos')
    except importlib.metadata.PackageNotFoundError:
        return 'unknown'


def check_besos_version() -> None:
    """Warn, once in each session, if the patches of accim were not tested with the besos that is installed.

    Called by :mod:`accim.parametric_and_optimisation` before the first patch. The worker processes do not repeat the
    warning of the process that started them.
    """
    global _BESOS_VERSION_CHECKED
    if _BESOS_VERSION_CHECKED:
        return
    _BESOS_VERSION_CHECKED = True
    version = _besos_version()
    if version not in TESTED_BESOS_VERSIONS and multiprocessing.parent_process() is None:
        warnings.warn(
            f'The installed version of besos is {version}, and accim replaces some of its functions with patches that '
            f"were only tested with {', '.join(TESTED_BESOS_VERSIONS)}: they may not apply to this version, and the "
            f"results may be wrong. Install the tested one: pip install besos=={TESTED_BESOS_VERSIONS[-1]}",
            UserWarning,
            stacklevel=find_stack_level(),
        )


def _missing_in_besos(what: str) -> RuntimeError:
    """The error for a name of besos that a patch of accim needs and this version of besos does not have."""
    return RuntimeError(
        f'accim cannot patch besos {_besos_version()}: {what}. The patches of accim were tested with besos '
        f"{', '.join(TESTED_BESOS_VERSIONS)}: pip install besos=={TESTED_BESOS_VERSIONS[-1]}"
    )


def _from_besos(owner, name: str):
    """The attribute of a module or a class of besos that a patch uses, or an error that names besos and its version."""
    try:
        return getattr(owner, name)
    except AttributeError as error:
        raise _missing_in_besos(f"'{owner.__name__}' has no '{name}'") from error


class GlobalAllCapsDict(dict):
    """Dictionary wrapper that resolves keys case-insensitively in uppercase.

    Usage
    -----
    Use this helper when upstream code writes keys in mixed case but consumers
    always access keys as uppercase tokens.

    Examples
    --------
    data = GlobalAllCapsDict({'CSV': 1})
    value = data['csv']
    """

    def __getitem__(self, key):
        """Fetch item value using ``key.upper()`` lookup.

        Parameters
        ----------
        key : str
            Dictionary key requested by caller.

        Returns
        -------
        Any
            Value stored under the uppercase version of ``key``.

        Usage
        -----
        Called automatically by ``dict`` indexing operations.

        Examples
        --------
        data = GlobalAllCapsDict({'ABC': 10})
        value = data['abc']
        """
        return super().__getitem__(key.upper())


@contextlib.contextmanager
def _without_setpoint_hooks():
    """A context in which BESOS simulates the models with the setpoints of a hook as the others, with the EMS of
    EnergyPlus and without the hook (``_ensure_run_energyplus_runs_setpoint_hooks`` does nothing in it): for the
    simulations whose results are not read, such as the test simulation of ``get_available_outputs``, which only needs
    the files of the available outputs (RDD and MDD), the same with and without the hook. Nor are the values of the
    model that have to agree with each other looked at (``param_accis.check_setpoint_pairs``): the parameters of the
    study, which can change them, come later.

    Usage
    -----
    Wrap the call of ``besos.eplus_funcs.run_building`` of such a simulation.

    Examples
    --------
    with _without_setpoint_hooks():
        run_building(building, out_dir='available_outputs', epw='site.epw')
    """
    global _SETPOINT_HOOKS_BYPASSED
    previous = _SETPOINT_HOOKS_BYPASSED
    _SETPOINT_HOOKS_BYPASSED = True
    try:
        yield
    finally:
        _SETPOINT_HOOKS_BYPASSED = previous


def _setpoint_hook_zones(building_path) -> list:
    """The zones of the model of an IDF file whose setpoints only a hook of the backend of the Python API of EnergyPlus
    can give: those prepared for a hook (the programs ``ApplyHookSetpoints_<zone>`` of
    :mod:`accim.sim.comfort_hooks`) without the fallback of the EMS of the setpoints of the SET; read from the text of
    the file (none for the models that are not IDF files).

    Usage
    -----
    Used by the patched ``run_energyplus`` to choose how each model is simulated.

    Examples
    --------
    zones = _setpoint_hook_zones('in.idf')
    """
    from accim.sim.ems.hook_setpoints import hook_zones_of_file
    from accim.sim.ems.set_feedback import feedback_zones_of_file, zones_needing_a_hook

    if not str(building_path).lower().endswith('.idf'):
        return []
    return zones_needing_a_hook(hook_zones_of_file(building_path), feedback_zones_of_file(building_path))


def _check_feedback_setpoints(building_path) -> None:
    """Check the setpoints of the SET that the model of an IDF file with the fallback of the EMS keeps (the models of
    :func:`accim.sim.comfort_hooks.apply_set_setpoints` with ``ems_fallback=True``; read from the text of the file):
    EnergyPlus alone simulates it, without the hook, which would refuse a heating setpoint that is not lower than the
    cooling one. The modifiers of the parameters write the setpoints one at a time, without that check, and the
    programs of the feedback with them (:func:`accim.sim.comfort_hooks.modify_set_setpoints`).

    Raises
    ------
    ValueError
        If the heating setpoint of the SET that the model keeps is not lower than the cooling one (as the hook of the
        models without the fallback, when it is made for their simulations).

    Usage
    -----
    Called by the patched ``run_energyplus`` for the models that it does not simulate with a hook.

    Examples
    --------
    _check_feedback_setpoints('in.idf')
    """
    from accim.sim.ems.hook_arguments import hook_arguments_of_file
    from accim.sim.ems.set_feedback import feedback_zones_of_file

    if not str(building_path).lower().endswith('.idf') or not feedback_zones_of_file(building_path):
        return
    kept = hook_arguments_of_file(building_path) or {}
    heating, cooling = kept.get('set_heating_setpoint'), kept.get('set_cooling_setpoint')
    # Those of apply_set_setpoints (kind 1): comfort standard 24 keeps no setpoints of the SET, which are those of its
    # band
    if kept.get('kind') == 1 and heating is not None and cooling is not None and not heating < cooling:
        raise ValueError(f'set_heating_setpoint ({heating}) must be lower than set_cooling_setpoint ({cooling}): the '
                         f'model keeps them so, with the fallback of the EMS of the setpoints of the SET, with which '
                         f'EnergyPlus alone would simulate it with setpoints that cross each other.')


def _run_energyplus_with_kept_hook(building_path, out_dir=None, epw=None, err_dir=None, error_mode='Silent',
                                   ep_path=None, expand_objects=False, stdout_mode='Silent', **_ignored):
    """Simulate the model of an IDF file with the backend of the Python API of EnergyPlus and the hook of the setpoints
    that the model keeps, in a new process (:func:`accim.sim.energyplus_api.run_kept_hook_simulation`), as
    ``besos.eplus_funcs.run_energyplus`` simulates the others: the output files of EnergyPlus are written in
    ``out_dir`` with their default names (``eplusout.eso``...), and when the simulation fails, the ``.err`` file is
    printed (unless ``error_mode`` is 'Silent'), ``out_dir`` is copied to ``err_dir`` and an error is raised.

    Parameters
    ----------
    building_path : Union[str, os.PathLike]
        The IDF file that BESOS has written (``in.idf``).
    out_dir, epw, err_dir, error_mode, ep_path, expand_objects, stdout_mode
        The arguments of ``besos.eplus_funcs.run_energyplus`` (``ep_path`` is the folder of the EnergyPlus
        installation; the IDD is that of the installation).

    Returns
    -------
    None
        As ``run_energyplus``.

    Raises
    ------
    ValueError
        If the model keeps no arguments of a hook (a model prepared for a hook without them: the functions of accim
        1.2.0 or later that prepare the models for the hooks of the SET, of comfort standard 24, of the ATHB and of
        the PMV keep them).
    RuntimeError
        If the simulation fails.

    Usage
    -----
    Called by the patched ``run_energyplus`` of ``_ensure_run_energyplus_runs_setpoint_hooks``.

    Examples
    --------
    _run_energyplus_with_kept_hook('in.idf', out_dir='sim', epw='site.epw')
    """
    from accim.sim.accis import IDF_WRITERS, active_idf_writer
    from accim.sim.ems.hook_arguments import hook_arguments_of_file
    from accim.sim.energyplus_api.model_hooks import run_kept_hook_simulation

    building_path = os.fspath(building_path)
    if hook_arguments_of_file(building_path) is None:
        raise ValueError(
            'The model is prepared for the setpoints of a hook of the backend of the Python API of EnergyPlus (the '
            'programs ApplyHookSetpoints_<zone> of accim.sim.comfort_hooks), and it does not keep the arguments of the '
            'hook, so the parametric module cannot make it: EnergyPlus alone would simulate the model with the '
            'setpoints of the comfort standard of its zones and the outputs of the hook at 0. The models keep the '
            'arguments of the hooks of the setpoints of the SET (apply_set_setpoints), of comfort standard 24 '
            '(apply_sun2026_setpoints), of the ATHB (apply_athb_setpoints) and of the PMV (apply_pmv_hook_setpoints) '
            "when those functions of accim 1.2.0 or later prepare them (the parameters types 'set setpoints', "
            "'sun2026 setpoints', 'athb setpoints' and 'pmv hook setpoints'): prepare the model again with its "
            'function; the setpoints of the SET and comfort standard 24 can also have the fallback of the EMS '
            '(ems_fallback=True), which needs no hook.')
    output_directory = os.fspath(out_dir) if out_dir else os.path.dirname(os.path.abspath(building_path))
    verbose = stdout_mode == 'Verbose'
    if not verbose:
        print('Running EnergyPlus with its Python API and the setpoints hook of the model (stdout output '
              'suppressed)...')
    # The new process writes its copy of the model as this one writes the models (the default of
    # run_kept_hook_simulation, unless the idf_writer of the study is another one)
    writer = {} if active_idf_writer() == IDF_WRITERS[0] else {'idf_writer': active_idf_writer()}
    result = run_kept_hook_simulation(
        building_path, epw, raise_errors=False, energyplus_dir=ep_path, output_directory=output_directory,
        output_prefix='eplus', output_suffix='L', readvars=False, expand_objects=bool(expand_objects),
        verbose=verbose, **writer)
    if result.success:
        return None
    # As besos.eplus_funcs.run_energyplus does when EnergyPlus fails
    if error_mode != 'Silent':
        err_file = os.path.join(output_directory, 'eplusout.err')
        if os.path.exists(err_file):
            with open(err_file, 'r', errors='replace') as file:
                print(file.read())
    if err_dir is not None and os.path.exists(output_directory) \
            and os.path.abspath(os.fspath(err_dir)) != os.path.abspath(output_directory):
        if os.path.exists(err_dir):
            shutil.rmtree(err_dir)
        shutil.copytree(output_directory, err_dir)
    raise RuntimeError(f'The simulation with the Python API of EnergyPlus and the setpoints hook of the model failed: '
                       f'{result.error}')


class _InterruptibleSubprocess:
    """The module ``subprocess`` for ``besos.eplus_funcs``, whose ``run`` ends EnergyPlus when the user interrupts the
    study (``accim._interruption.run``, since 2027-01-01).

    On Windows, BESOS runs it in a shell, which only hides the window that it would open in a process without a console
    (the kernel of some notebooks): here it has none, since the end of the shell would leave EnergyPlus running, and the
    window is hidden as the shell hides it.

    Usage
    -----
    Put in the place of the module by ``_ensure_run_energyplus_runs_setpoint_hooks``.

    Examples
    --------
    besos.eplus_funcs.subprocess = _InterruptibleSubprocess()
    """

    def __getattr__(self, name):
        return getattr(subprocess, name)

    @staticmethod
    def run(command, shell=False, **options):
        """Run a program as ``subprocess.run``."""
        if shell and os.name == 'nt':
            options['startupinfo'] = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW,
                                                            wShowWindow=subprocess.SW_HIDE)
        return _interruption.run(command, **options)


class EnergyPlusFailed(subprocess.CalledProcessError):
    """A simulation of the parametric module that EnergyPlus ended with an error: its message has the first severe
    error of the .err file, which is lost with the folder of the simulation (until 2026-12-31, it had the command
    only)."""

    def __init__(self, returncode, cmd, error_file=None, errors=''):
        super().__init__(returncode, cmd)
        # (those with which pickle makes it again in the process of the user)
        self.args = (returncode, cmd, error_file, errors)
        self.error_file = error_file
        self.errors = errors

    def __str__(self) -> str:
        return (f'EnergyPlus ended with exit code {self.returncode}. '
                + (f'The first errors of its .err file: {self.errors}' if self.errors else
                   f'It wrote no severe error in {self.error_file}. Its command: {self.cmd}'))


def _first_severe_errors(path, most: int = 700) -> str:
    """The .err file of a simulation from its first severe error on, ``most`` characters of it, or '' without one."""
    from accim.run._simulations import _SEVERE

    try:
        with open(path, encoding='utf-8', errors='replace') as file:
            text = file.read()
    except OSError:
        return ''
    first = _SEVERE.search(text)
    if first is None:
        return ''
    found = ' '.join(text[first.start():].split())
    return found if len(found) <= most else f'{found[:most]}...'


def _keep_errors(out_dir, err_dir) -> None:
    """Copy the folder of a simulation that failed to ``err_dir``, in the place of that of the last one that failed, as
    BESOS does. The processes of a study share that folder: the error of one that copies or removes it at the same time
    does not take the place of the error of the simulation."""
    if err_dir is None or not out_dir or not os.path.isdir(out_dir) \
            or os.path.abspath(os.fspath(err_dir)) == os.path.abspath(os.fspath(out_dir)):
        return
    with contextlib.suppress(OSError):
        if os.path.exists(err_dir):
            shutil.rmtree(err_dir)
        shutil.copytree(out_dir, err_dir)


def _in_its_own_folder(run_energyplus):
    """``run_energyplus`` of BESOS with the HVACTemplate objects of the model expanded first, in a folder of this
    simulation, and with the errors of EnergyPlus in that of a simulation that fails.

    With ``expand_objects``, EnergyPlus runs ExpandObjects in the working folder of the process, in files with fixed
    names (``in.idf``, ``expanded.idf``). All the processes of a study have the same one, so two simulations at once
    could take the model of each other, without any error, or fail (measured with EnergyPlus 25.1 on 2026-12-31: 1 of 30
    rows of a parametric run with 2 processes and 3 of 40 of an optimisation had the results of another one); and the
    ``in.idf`` that the user had there was deleted.

    Parameters
    ----------
    run_energyplus : callable
        ``besos.eplus_funcs.run_energyplus``.

    Returns
    -------
    callable
        The function that replaces it, with the same arguments.

    Usage
    -----
    Used by the patch of ``_ensure_run_energyplus_runs_setpoint_hooks``.

    Examples
    --------
    run = _in_its_own_folder(besos.eplus_funcs.run_energyplus)
    """
    @functools.wraps(run_energyplus)
    def run(building_path, *args, **kwargs):
        from besos import config as besos_config

        arguments = {'out_dir': besos_config.out_dir, 'err_dir': besos_config.err_dir,
                     **dict(zip(_RUN_ENERGYPLUS_ARGUMENTS, args)), **kwargs}
        out_dir = arguments['out_dir']
        err_dir, arguments['err_dir'] = arguments['err_dir'], None
        try:
            if not arguments.get('expand_objects') or not os.fspath(building_path).lower().endswith('.idf'):
                return run_energyplus(building_path, **arguments)
            from besos.eplus_funcs import get_ep_path, get_idf_version_pth

            from accim.energyplus import expand_objects

            version = arguments.get('version') or get_idf_version_pth(building_path)
            with tempfile.TemporaryDirectory(prefix='accim_templates_') as folder:
                expanded = expand_objects(building_path, os.path.join(folder, 'in.idf'),
                                          energyplus_dir=get_ep_path(version, arguments.get('ep_path'))[1])
                if out_dir:
                    # Where EnergyPlus leaves the model that it expands
                    os.makedirs(out_dir, exist_ok=True)
                    shutil.copyfile(expanded, os.path.join(out_dir, 'eplusout.expidf'))
                arguments.update(expand_objects=False, version=version)
                return run_energyplus(expanded, **arguments)
        except subprocess.CalledProcessError as error:
            _keep_errors(out_dir, err_dir)
            # (EnergyPlus writes in the working folder without one of its own)
            error_file = os.path.join(out_dir or '', 'eplusout.err')
            raise EnergyPlusFailed(error.returncode, error.cmd, error_file, _first_severe_errors(error_file)) from error
    return run


def _ensure_run_energyplus_runs_setpoint_hooks():
    """Patch BESOS so that it simulates the models whose setpoints are those of a hook with the hook.

    BESOS writes each model to a temporary file and runs EnergyPlus on it (``run_energyplus``), whose EMS cannot run
    the hooks of the backend of the Python API of EnergyPlus (:mod:`accim.sim.comfort_hooks`): without them, the models
    prepared for their setpoints run with the setpoints of the comfort standard of their zones. The patched
    ``run_energyplus`` reads the text of each file: the model with zones that need a hook (those with the programs
    ``ApplyHookSetpoints_<zone>`` and without the fallback of the EMS of the setpoints of the SET) is simulated with
    the backend of the API and the hook that the model keeps (``_run_energyplus_with_kept_hook``; since accim 1.2.0,
    the models keep the arguments of the hooks of the setpoints of the SET, of comfort standard 24, of the ATHB and of
    the PMV, as the modifiers of the parameters of the study have changed them), and an error is raised for the models
    that keep none (those prepared for a hook without them), which until now were simulated without their setpoints.
    The other models are simulated by BESOS as before; those with the fallback of the EMS, after the check of their
    setpoints of the SET that the hook would have made (``_check_feedback_setpoints``); and those with HVACTemplate
    objects, once they are expanded in a folder of the simulation (``_in_its_own_folder``). An interruption of the user
    ends EnergyPlus in all of them (``_InterruptibleSubprocess``).

    Parameters
    ----------
    None

    Returns
    -------
    None
        The patch is applied in-place to ``besos.eplus_funcs.run_energyplus``.

    Usage
    -----
    It must be applied in each process before BESOS simulates a model, and before the patch of
    ``_ensure_run_energyplus_copies_in_idf``, so that the copy of ``in.idf`` is also made for these models: that
    function calls it first (in the workers of ``run_parametric_simulation`` and in ``_patched_eval_func``), and
    ``set_evaluator`` calls it for the evaluators of the main process.

    Examples
    --------
    _ensure_run_energyplus_runs_setpoint_hooks()
    """
    import besos.eplus_funcs as eplus_funcs

    if getattr(eplus_funcs, '_accim_setpoint_hooks_patched', False):
        return

    original_run_energyplus = _in_its_own_folder(_from_besos(eplus_funcs, 'run_energyplus'))
    _from_besos(eplus_funcs, 'subprocess')
    # Those that the patch reads when it simulates a model with a hook: now, and not in the middle of a run
    from besos import config
    for name in ('out_dir', 'files', 'err_dir'):
        _from_besos(config, name)

    @functools.wraps(original_run_energyplus)
    def _patched_run_energyplus(building_path, *args, **kwargs):
        if _SETPOINT_HOOKS_BYPASSED:
            return original_run_energyplus(building_path, *args, **kwargs)
        if not _setpoint_hook_zones(building_path):
            # EnergyPlus alone simulates the models with the fallback of the EMS, which no hook checks
            _check_feedback_setpoints(building_path)
            return original_run_energyplus(building_path, *args, **kwargs)
        from besos import config as besos_config

        # The arguments as run_energyplus takes them, with its defaults
        arguments = {'out_dir': besos_config.out_dir, 'epw': besos_config.files['epw'],
                     'err_dir': besos_config.err_dir}
        arguments.update(zip(_RUN_ENERGYPLUS_ARGUMENTS, args))
        arguments.update(kwargs)
        return _run_energyplus_with_kept_hook(building_path, **arguments)

    eplus_funcs.subprocess = _InterruptibleSubprocess()
    eplus_funcs.run_energyplus = _patched_run_energyplus
    eplus_funcs._accim_setpoint_hooks_patched = True


def _ensure_run_energyplus_copies_in_idf():
    """Patch BESOS so each simulation directory keeps the executed ``in.idf``.

    BESOS usually runs EnergyPlus with a temporary input file (often named
    ``in.idf`` under ``.besos_*``). This patch copies that exact file into the
    simulation output directory, so each result folder contains the final IDF
    used for that run.

    Parameters
    ----------
    None

    Returns
    -------
    None
        The patch is applied in-place to ``besos.eplus_funcs.run_energyplus``.

    Usage
    -----
    Call once during evaluator setup before launching optimisation workers.

    Examples
    --------
    _ensure_run_energyplus_copies_in_idf()
    """
    import besos.eplus_funcs as eplus_funcs

    # First, so that this patch wraps it: the copy of in.idf is also made for the models that it simulates
    _ensure_run_energyplus_runs_setpoint_hooks()
    if getattr(eplus_funcs, '_accim_copy_in_idf_patched', False):
        return

    original_run_energyplus = _from_besos(eplus_funcs, 'run_energyplus')

    @functools.wraps(original_run_energyplus)
    def _patched_run_energyplus(building_path, *args, **kwargs):
        """Copy executed IDF into ``out_dir`` before delegating to BESOS.

        Parameters
        ----------
        building_path : Union[str, os.PathLike]
            Input IDF path BESOS passes to ``run_energyplus``.
        *args, **kwargs
            The other arguments of ``run_energyplus``, in its order (``_RUN_ENERGYPLUS_ARGUMENTS``) or by name:
            ``out_dir`` is where ``in.idf`` is copied.

        Returns
        -------
        Any
            Return value from the original ``run_energyplus`` implementation.

        Usage
        -----
        Created internally by ``_ensure_run_energyplus_copies_in_idf`` and used
        as a monkey-patched replacement.

        Examples
        --------
        result = _patched_run_energyplus('in.idf', 'sim', epw='site.epw')
        """
        out_dir = {**dict(zip(_RUN_ENERGYPLUS_ARGUMENTS, args)), **kwargs}.get('out_dir')
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
            src = os.fspath(building_path)
            dst = os.path.join(out_dir, 'in.idf')
            try:
                # (not if the model is already the in.idf of the folder)
                if not (os.path.exists(dst) and os.path.samefile(src, dst)):
                    shutil.copy2(src, dst)
            except OSError as error:
                # Never fail the simulation because of a copy issue.
                warnings.warn(
                    f"The model '{src}' could not be copied to '{dst}' ({type(error).__name__}: {error}): the folder of "
                    'the simulation will not have its in.idf.',
                    UserWarning,
                    stacklevel=find_stack_level(),
                )

        return original_run_energyplus(building_path, *args, **kwargs)

    eplus_funcs.run_energyplus = _patched_run_energyplus
    eplus_funcs._accim_copy_in_idf_patched = True


def _ensure_folder_names_leave_the_seed():
    """Patch BESOS so that the names of the folders of its simulations are not drawn from the random numbers of the
    algorithm.

    BESOS draws them with ``random``, as platypus the candidates of an optimisation. So the same seed gave some
    candidates when the simulations kept their folders and ran in the same process, and others with
    ``keep_sim_files='none'`` or with several processes (until 2026-12-31).

    Parameters
    ----------
    None

    Returns
    -------
    None
        The patch is applied in-place to ``besos.eppy_funcs.generate_dir``.

    Usage
    -----
    It must be applied in each process before BESOS simulates a model of an optimisation (``_patched_eval_func``).

    Examples
    --------
    _ensure_folder_names_leave_the_seed()
    """
    import besos.eppy_funcs as eppy_funcs

    if getattr(eppy_funcs, '_accim_folder_names_patched', False):
        return

    original_generate_dir = _from_besos(eppy_funcs, 'generate_dir')

    @functools.wraps(original_generate_dir)
    def _patched_generate_dir(*args, **kwargs):
        state = random.getstate()
        random.seed()
        try:
            return original_generate_dir(*args, **kwargs)
        finally:
            random.setstate(state)

    eppy_funcs.generate_dir = _patched_generate_dir
    eppy_funcs._accim_folder_names_patched = True


def _ensure_run_building_writes_all_digits():
    """Patch BESOS so that the copies of the models that it simulates keep all the digits of their numbers.

    BESOS writes each model with eppy before simulating it (``run_building``), and eppy writes the numbers wider than
    18 characters with 7 significant digits, such as the coefficients of the curves of the VRF systems of accim:
    the patched ``run_building`` writes them with all their digits (``accim.sim.accis.numbers_with_all_digits``; since
    accim 1.2.0, decided by the author on 2026-11-18). eppy 0.6 takes half a minute to write a model with some forty
    Schedule:Compact objects, such as the sample model with the ACCIS: the patched ``run_building`` also writes the
    copies with the units of their fields read from a table (``accim.sim.accis.units_from_table``, decided by the
    author on 2026-12-09), the same files in a fraction of the time, unless the ``idf_writer`` of the simulation is
    'eppy' (that of the context of ``units_from_table`` in which BESOS is called,
    ``accim.sim.accis.active_idf_writer``).

    And it looks first at the values of the model that have to agree with each other
    (``param_accis.check_setpoint_pairs``: the minimum heating setpoint and the maximum cooling setpoint, the static
    setpoints, the HVAC mode and the ventilation control...), which the parameters of a study write one after the other:
    here the model has all of them, in the parametric simulations and in the optimisations, so a pair that does not
    agree is a ``ValueError`` with both values, and EnergyPlus does not run (since 2026-12-29). Not in the test
    simulations that only find the outputs of a model (``_without_setpoint_hooks``).

    Parameters
    ----------
    None

    Returns
    -------
    None
        The patch is applied in-place to ``besos.eplus_funcs.run_building``.

    Usage
    -----
    Call it in each process before BESOS simulates a model (the workers of ``run_parametric_simulation``,
    ``_patched_eval_func`` and ``set_evaluator``).

    Examples
    --------
    _ensure_run_building_writes_all_digits()
    """
    import besos.eplus_funcs as eplus_funcs

    if getattr(eplus_funcs, '_accim_all_digits_patched', False):
        return

    original_run_building = _from_besos(eplus_funcs, 'run_building')

    @functools.wraps(original_run_building)
    def _patched_run_building(*args, **kwargs):
        from accim.parametric_and_optimisation.funcs_for_besos.param_accis import check_setpoint_pairs
        from accim.sim import accis

        if not _SETPOINT_HOOKS_BYPASSED:
            check_setpoint_pairs(args[0] if args else kwargs.get('building'))
        with accis.numbers_with_all_digits(), accis.units_from_table(accis.active_idf_writer()):
            return original_run_building(*args, **kwargs)

    eplus_funcs.run_building = _patched_run_building
    eplus_funcs._accim_all_digits_patched = True

def _register_comfort_standards(definitions) -> None:
    """Register in this process the comfort standards defined by their data (:mod:`accim.sim.standards`) of the main
    process, which the processes of the parallel simulations do not have (each Python process has its own registry).

    Parameters
    ----------
    definitions : Iterable[accim.sim.standards.ComfortStandardDefinition]
        The comfort standards of the registry of the main process.

    Usage
    -----
    Called by the workers of ``run_parametric_simulation`` and by ``_patched_eval_func`` before the parameters of a
    sample (such as ``comfort_standard`` 101) are written into the model.

    Examples
    --------
    _register_comfort_standards(registered_comfort_standards().values())
    """
    from accim.sim.standards import comfort_standard_definition, register_comfort_standard

    for definition in definitions or ():
        if comfort_standard_definition(definition.number) != definition:
            register_comfort_standard(definition, replace=True)


def _ensure_idd_of_model(building, iddname) -> None:
    """Make eppy read the IDD of a model in this process, if it has not.

    eppy keeps the IDD of the models in their class (``IDF.iddname`` and ``IDF.idd_info``), which each Python process
    sets when it reads its first model. The processes of platypus read none: they receive the model of the evaluator
    pickled. So the modifiers that add objects to the model of an evaluation (``newidfobject``: those of the schedules
    of the People objects, ``clothing_insulation``, ``air_velocity_cooling_season``...) failed in them with
    ``TypeError: 'NoneType' object is not subscriptable`` (``run_optimisation`` with ``processes`` greater than 1,
    until 2026-12-12). A blank model of the class of the model makes eppy read the IDD, as a new model does.

    Parameters
    ----------
    building : Any
        The model of the evaluator: an IDF of eppy (or the dictionary of an epJSON model, which needs no IDD).
    iddname : str or None
        The path of the IDD of the model in the main process (``set_evaluator`` gives it to the evaluator).

    Usage
    -----
    Called by ``_patched_eval_func`` before the parameters of an evaluation are written into its model.

    Examples
    --------
    _ensure_idd_of_model(evaluator._building, evaluator._accim_iddname)
    """
    if iddname is None or getattr(building, 'idd_info', True) is not None:
        return
    from io import StringIO

    cls = type(building)
    if cls.iddname is None:
        cls.setiddname(iddname)
    cls(StringIO(''))


def _error_text(error) -> str:
    """The type and the message of an exception, in a text that fits a cell of a table.

    Parameters
    ----------
    error : Exception
        The exception.

    Returns
    -------
    str
        Text such as 'ValueError: wrong value', of 2000 characters at most.

    Usage
    -----
    Fills the column ``simulation_error`` of the results.

    Examples
    --------
    text = _error_text(ValueError('wrong value'))
    """
    return f'{type(error).__name__}: {error}'[:2000]


def _results_of_a_failure(problem) -> tuple:
    """The objectives and constraints that the algorithm gets for a candidate whose simulation failed: much worse
    than those of any simulation, and against the constraints. They are finite because the algorithms subtract and
    divide the objectives, and infinite ones would give them NaN.

    Parameters
    ----------
    problem : besos.problem.Problem
        Problem of the evaluator.

    Returns
    -------
    tuple
        A value for each output and then one for each constraint.

    Usage
    -----
    Called by ``_patched_eval_func``.

    Examples
    --------
    results = _results_of_a_failure(evaluator.problem)
    """
    from platypus import Constraint

    n_outputs = len(problem.names('outputs'))
    minimize = getattr(problem, 'minimize_outputs', None) or [True] * n_outputs
    objectives = tuple(FAILED_OBJECTIVE if flag else -FAILED_OBJECTIVE for flag in minimize)
    constraints = []
    for bound in list(getattr(problem, 'constraint_bounds', None) or []):
        constraint = Constraint.to_constraint(bound)
        constraints.append(next((value for value in (FAILED_OBJECTIVE, -FAILED_OBJECTIVE) if constraint(value)),
                                FAILED_OBJECTIVE))
    return objectives + tuple(constraints)


def without_failed_solutions(solutions, output_names):
    """The solutions of an algorithm without those whose simulation failed (``_results_of_a_failure``).

    Parameters
    ----------
    solutions : pd.DataFrame
        Solutions that BESOS returns.
    output_names : list
        Names of the columns of the objectives.

    Returns
    -------
    pd.DataFrame
        The rows whose objectives come from a simulation.

    Usage
    -----
    Called by ``run_optimisation`` with the solutions of each case.

    Examples
    --------
    solutions = without_failed_solutions(solutions, problem.names('outputs'))
    """
    columns = [name for name in output_names if name in solutions.columns]
    if len(solutions) == 0 or not columns:
        return solutions
    failed = (solutions[columns].astype(float).abs() >= FAILED_OBJECTIVE).all(axis=1)
    return solutions[~failed].copy() if failed.any() else solutions


def remove_dominated_folders(problem, records) -> None:
    """Delete the folders of the evaluations of an optimisation that others dominate, with
    ``keep_sim_files='non-dominated'``.

    Parameters
    ----------
    problem : besos.problem.Problem
        Problem of the optimisation.
    records : list
        Evaluations, each one a dict with its 'results' (objectives and constraints) and its 'sim_dir', which is None
        once its folder is deleted.

    Returns
    -------
    None

    Usage
    -----
    Called while the optimisation runs, by ``_patched_eval_func`` with one process and by ``FoldersOfDominated`` with
    several, so that the folders do not fill the disk.

    Examples
    --------
    remove_dominated_folders(evaluator.problem, evaluator._optimisation_eval_records)
    """
    import numpy as np
    from accim.parametric_and_optimisation._pareto import non_dominated_mask, valid_rows
    n_outputs = len(problem.names('outputs'))
    n_constraints = len(problem.names('constraints'))
    objectives = [rec['results'][:n_outputs] for rec in records]
    constraints = ([rec['results'][n_outputs:n_outputs + n_constraints] for rec in records]
                   if n_constraints else None)
    try:
        # With the constraints, as the Pareto status of the results: an evaluation that does not meet
        # them must not remove the folder of one that does
        is_pareto = non_dominated_mask(problem, objectives, constraints)
        # The folders of the evaluations without finite values are kept, to see what happened
        removable = valid_rows(objectives, constraints) & ~is_pareto
    except (TypeError, ValueError):
        return
    for i in np.flatnonzero(removable):
        sim_dir = records[i].get('sim_dir')
        if sim_dir is not None and os.path.exists(sim_dir):
            try:
                shutil.rmtree(sim_dir)
            except OSError:
                # Best-effort clean-up (a file open in another program, for instance): what is left of the
                # folder stays on the disk
                pass
            records[i]['sim_dir'] = None


class FoldersOfDominated:
    """What deletes the folders of the dominated evaluations of an optimisation with several processes while it runs.

    Each evaluation gets to its process with a copy of the evaluator, which does not have the others, so it is the main
    process that compares them, at the end of a generation, with what the processes have written of each one (until
    2026-12-31, all the folders were there until the end of the optimisation).

    Parameters
    ----------
    problem : besos.problem.Problem
        Problem of the optimisation.
    log_base : str
        Beginning of the paths of the files in which the processes write their evaluations.
    batch_size : int
        How many new evaluations there have to be to compare them again (``keep_sim_files_batch_size``).

    Examples
    --------
    evaluator.after_generation = FoldersOfDominated(problem, evaluator._optimisation_log_base, 50)
    """

    def __init__(self, problem, log_base, batch_size):
        self.problem = problem
        self.log_base = log_base
        self.batch_size = max(1, int(batch_size))
        self.compared = 0
        self.records = []
        self.read = {}  # Up to where each file has been read: with hourly outputs, they have hundreds of MB

    def __call__(self) -> None:
        for path in glob.glob(f'{glob.escape(self.log_base)}_*.jsonl'):
            with open(path, 'rb') as file:
                file.seek(self.read.get(path, 0))
                for line in file:
                    if not line.endswith(b'\n'):
                        break  # A process is writing it
                    self.read[path] = self.read.get(path, 0) + len(line)
                    if line.strip():
                        record = json.loads(line)
                        self.records.append({name: record.get(name) for name in ('results', 'sim_dir')})
        if len(self.records) - self.compared >= self.batch_size:
            self.compared = len(self.records)
            remove_dominated_folders(self.problem, self.records)


def _patched_eval_func(evaluator, all_outputs):
    """Evaluate one candidate while storing ACCIM optimisation metadata.

    Parameters
    ----------
    evaluator : Any
        BESOS evaluator instance patched by ACCIM.
    all_outputs : Sequence[Any]
        Candidate input vector to evaluate.

    Returns
    -------
    Any
        Packaged Platypus-compatible evaluation output.

    Usage
    -----
    Used as the function callback assigned in ``_patched_to_platypus``.

    Examples
    --------
    packed = _patched_eval_func(evaluator, all_outputs)
    """
    mn_filter_map = getattr(evaluator, '_mn_filter_map', None)
    if mn_filter_map is not None:
        # m-n filter (set_mn_filter): map custom_intercept into the band of published adaptive models.
        all_outputs = mn_filter_map.map_inputs(all_outputs)
    # The comfort standards defined by their data of the main process (in the processes of platypus)
    _register_comfort_standards(getattr(evaluator, '_accim_comfort_standards', None))
    # And the IDD of the model, which eppy needs to add objects to it (the schedules of the People objects)
    _ensure_idd_of_model(getattr(evaluator, '_building', None), getattr(evaluator, '_accim_iddname', None))
    # It also makes BESOS simulate the models with the setpoints of a hook with it (since accim 1.2.0)
    _ensure_run_energyplus_copies_in_idf()
    _ensure_run_building_writes_all_digits()
    _ensure_folder_names_leave_the_seed()
    if getattr(evaluator, 'out_dir', None) is not None:
        if not hasattr(evaluator, '_out_dir_patched'):
            evaluator.out_dir = f'{evaluator.out_dir}_{os.getpid()}'
            evaluator._out_dir_patched = True
    keep_dirs = getattr(evaluator, '_keep_dirs', False)
    from accim.sim.accis import IDF_WRITERS, units_from_table

    # eppy writes the model of the evaluation as the idf_writer of the simulation says (set_evaluator gives it to the
    # evaluator, for the processes of platypus)
    error = None
    add_outputs_records = len(getattr(getattr(evaluator, 'problem', None), 'add_outputs_list', None) or [])
    try:
        with units_from_table(getattr(evaluator, '_accim_idf_writer', IDF_WRITERS[0])):
            results = evaluator(all_outputs, keep_dirs=keep_dirs)
    except Exception as exc:
        if getattr(evaluator, '_accim_stop_at_first_failure', True):
            raise
        # The other evaluations go on: this one is recorded without results, with its error
        error = _error_text(exc)
        if getattr(evaluator, '_accim_first_error', None) is None:
            evaluator._accim_first_error = exc
        n_results = len(evaluator.problem.names('outputs')) + len(evaluator.problem.names('constraints'))
        results = (float('nan'),) * n_results + ((None,) if keep_dirs else ())
        # besos looks in add_outputs_list for the additional outputs of each solution of its table, one record for each
        records = getattr(evaluator.problem, 'add_outputs_list', None)
        if records is not None:
            inputs = list(all_outputs)
            if not any(list(record[:len(inputs)]) == inputs for record in records):
                records.append(inputs + [float('nan')] * len(evaluator.problem.add_outputs))
    if not hasattr(evaluator, '_optimisation_eval_records'):
        evaluator._optimisation_eval_records = []
    store_records_in_memory = bool(getattr(evaluator, '_store_optimisation_records_in_memory', True))
    eval_record = {'inputs': tuple(all_outputs), 'error': error}
    if keep_dirs:
        eval_record['results'] = tuple(results[:-1])
        eval_record['sim_dir'] = results[-1]
    else:
        eval_record['results'] = tuple(results)
        eval_record['sim_dir'] = None

    # In multiprocessing, BESOS stores add_outputs in each worker-local problem.
    # Capture the latest computed add_outputs values into the evaluation record.
    def _normalize_add_output_value(value):
        """Convert add-output values to JSON/dataframe-friendly Python objects.

        Parameters
        ----------
        value : Any
            Raw add-output value produced by BESOS.

        Returns
        -------
        Any
            Plain list/scalar representation when conversion is possible.

        Usage
        -----
        Called while building ``eval_record['add_outputs_values']``.

        Examples
        --------
        normalized = _normalize_add_output_value(value)
        """
        # Prefer raw numeric sequences for dataframe/pickle/json portability.
        try:
            data = getattr(value, 'data', None)
            if data is not None:
                if hasattr(data, 'columns') and 'Value' in getattr(data, 'columns', []):
                    return data['Value'].tolist()
                if hasattr(data, 'squeeze'):
                    squeezed = data.squeeze()
                    if hasattr(squeezed, 'tolist'):
                        return squeezed.tolist()
                if hasattr(data, 'tolist'):
                    return data.tolist()
        except (AttributeError, KeyError, TypeError, ValueError):
            pass  # Not a table nor an array: the value is kept as it is
        if hasattr(value, 'tolist'):
            try:
                return value.tolist()
            except (AttributeError, TypeError, ValueError):
                pass  # The value is kept as it is
        return value

    add_outputs_values = []
    try:
        add_outputs_list = getattr(evaluator.problem, 'add_outputs_list', None)
        if add_outputs_list and error is None:
            last_record = add_outputs_list[-1]
            n_inputs = len(all_outputs)
            if len(add_outputs_list) == add_outputs_records:
                # BESOS answered with its cache, without a new record: that of the same inputs
                last_record = next((record for record in reversed(add_outputs_list)
                                    if list(record[:n_inputs]) == list(all_outputs)), [])
            add_outputs_values = [_normalize_add_output_value(v) for v in list(last_record[n_inputs:])]
    except Exception:
        add_outputs_values = []
    eval_record['add_outputs_values'] = tuple(add_outputs_values)

    sim_files_extensions = getattr(evaluator, '_sim_files_extensions', None)
    sim_files_policy = getattr(evaluator, '_sim_files_policy', 'keep')
    if keep_dirs and eval_record.get('sim_dir') is not None and sim_files_extensions is not None:
        try:
            prune_simulation_output_files(
                sim_dir=eval_record['sim_dir'],
                sim_files_extensions=sim_files_extensions,
                sim_files_policy=sim_files_policy,
            )
        except OSError:
            # Never fail optimisation because post-run cleanup failed.
            pass

    if store_records_in_memory:
        evaluator._optimisation_eval_records.append(eval_record)
    log_base = getattr(evaluator, '_optimisation_log_base', None)
    if log_base is not None:

        def _json_safe(value):
            """Recursively convert values into JSON-serializable structures.

            Parameters
            ----------
            value : Any
                Value to serialize into JSON-safe primitives.

            Returns
            -------
            Any
                Converted value containing only JSON-serializable data.

            Usage
            -----
            Used when writing optimisation evaluation logs to JSONL files.

            Examples
            --------
            safe_value = _json_safe(value)
            """
            if isinstance(value, dict):
                return {k: _json_safe(v) for (k, v) in value.items()}
            if isinstance(value, (list, tuple)):
                return [_json_safe(v) for v in value]
            if isinstance(value, os.PathLike):
                return os.fspath(value)
            if hasattr(value, 'item'):
                try:
                    return value.item()
                except (ValueError, TypeError):
                    pass
            if isinstance(value, (str, int, float, bool)) or value is None:
                return value
            return str(value)
        log_payload = {
            'inputs': _json_safe(list(eval_record['inputs'])),
            'results': _json_safe(list(eval_record['results'])),
            'sim_dir': _json_safe(eval_record['sim_dir']),
            'add_outputs_values': _json_safe(list(eval_record.get('add_outputs_values', ()))),
            'error': eval_record['error'],
            'evaluation': current_evaluation(),
        }
        log_path = f'{log_base}_{os.getpid()}.jsonl'
        with open(log_path, 'a', encoding='utf-8') as logfile:
            logfile.write(json.dumps(log_payload) + '\n')
    if keep_dirs:
        results = results[:-1]
    keep_sim_files = getattr(evaluator, '_keep_sim_files', 'all')
    if keep_dirs and keep_sim_files == 'non-dominated' and store_records_in_memory:
        records = evaluator._optimisation_eval_records
        if len(records) > 0 and len(records) % getattr(evaluator, '_keep_sim_files_batch_size', 50) == 0:
            remove_dominated_folders(evaluator.problem, records)
    if error is not None:
        results = _results_of_a_failure(evaluator.problem)
    return evaluator.package_for_platypus(results)


def _patched_to_platypus(self):
    """Build a Platypus problem with ACCIM patched evaluation callback.

    Parameters
    ----------
    self : Any
        BESOS evaluator instance exposing ``problem.to_platypus()``.

    Returns
    -------
    Any
        Platypus problem with ``problem.function`` patched to ACCIM evaluator.

    Usage
    -----
    Call this helper after evaluator setup to inject ``_patched_eval_func``.

    Examples
    --------
    problem = _patched_to_platypus(evaluator)
    """
    from accim.parametric_and_optimisation.optimisation_algorithms import algorithm_types

    problem = self.problem.to_platypus()
    problem.types[:] = algorithm_types(getattr(self, '_accim_algorithm', ''), problem.types)
    problem.function = functools.partial(_patched_eval_func, self)
    return problem
