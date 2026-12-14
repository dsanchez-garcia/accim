"""Tests for the simulations of the models of a folder with the hooks that they keep (since accim 1.2.0; the entry "A4
and A6" of ``TODO.md``, done on 2026-12-10): with the backend of the Python API of EnergyPlus and no hook of the
setpoints given, :func:`accim.run.run_ep` simulates each model with the hook made from the arguments that the model
keeps (:mod:`accim.sim.ems.hook_arguments`; the argument ``kept_hook`` of
:func:`accim.sim.energyplus_api.run_simulation` and ``run_simulations``), so a folder can have models of several hooks
and models without one.

The last test simulates the sample model with EnergyPlus 25.1, in the processes of the simulations.
"""
import shutil
import warnings

import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch
from accim.sim.ems import hook_setpoints as hs

from ._optional import pythermalcomfort_models
from .test_comfort_hooks import EPW, ZONES, needs_energyplus, needs_idd
from .test_hook_arguments import ATHB, COMMON, SET_ARGUMENTS, _eso, _july_model, _same

#: A file that keeps arguments from which no hook can be made (those of the SET, without its setpoints)
BAD_MODEL = 'Version,25.1;\n\nEnergyManagementSystem:Program,\n    HookArguments,\n    set HookArg_kind = 1;\n'


def _folder(folder):
    """A folder with a weather file and three models with the ACCIS for 15 July: 'plain[x.idf', without a hook,
    'set[x.idf', prepared for the setpoints of the SET, and 'athb[x.idf', for those of the ATHB; return the hooks that
    prepared the last two, by the names of their files."""
    hooks = {}
    for name, apply, arguments in (('set', ch.apply_set_setpoints, SET_ARGUMENTS),
                                   ('athb', ch.apply_athb_setpoints, {})):
        path, hooks[f'{name}[x.idf'] = _july_model(folder / name, apply=apply, **arguments)
        shutil.move(str(path), str(folder / f'{name}[x.idf'))
        shutil.rmtree(folder / name)
    # The model without a hook, made as the others, with a function that adds nothing
    path, _ = _july_model(folder / 'plain', apply=lambda idf: None)
    shutil.move(str(path), str(folder / 'plain[x.idf'))
    shutil.rmtree(folder / 'plain')
    shutil.copy(EPW, folder / 'Seville.epw')
    return hooks


def _after_hook(controller, calling_point):
    """A hook that runs after the EMS programs."""


@needs_idd
def test_the_hook_that_a_file_keeps(tmp_path):
    from accim.sim.energyplus_api import runner

    pythermalcomfort_models()
    hooks = _folder(tmp_path)
    assert not runner.keeps_a_hook(tmp_path / 'plain[x.idf') and runner.kept_hooks(tmp_path / 'plain[x.idf') == []
    assert not runner.keeps_a_hook(tmp_path / 'missing.idf') and runner.kept_hooks(tmp_path / 'missing.idf') == []
    for name, names in (('set[x.idf', COMMON), ('athb[x.idf', ATHB)):
        assert runner.keeps_a_hook(tmp_path / name)
        [hook] = runner.kept_hooks(tmp_path / name)
        # The hook that prepared the model, made again
        _same(hook, hooks[name], names)
        assert hook is not hooks[name] and hook.runs_before_programs
    # The arguments from which no hook can be made are an error, not a simulation without its hook
    (tmp_path / 'bad.idf').write_text(BAD_MODEL, encoding='utf-8')
    assert runner.keeps_a_hook(tmp_path / 'bad.idf')
    with pytest.raises(ValueError):
        runner.kept_hooks(tmp_path / 'bad.idf')


@needs_idd
def test_run_ep_gives_each_model_the_hook_that_it_keeps(tmp_path, monkeypatch):
    import accim.sim.energyplus_api as energyplus_api
    from accim.run import run_ep

    pythermalcomfort_models()
    hooks = _folder(tmp_path)
    calls = []

    def fake_run_simulations(jobs, processes=2, **kwargs):
        calls.append(([job[0] for job in jobs], kwargs))
        return []

    monkeypatch.setattr(energyplus_api, 'run_simulations', fake_run_simulations)
    monkeypatch.chdir(tmp_path)
    models = ['athb[x.idf', 'plain[x.idf', 'set[x.idf']
    # Without hooks: each model with the hook that it keeps, made in the process of its simulation
    run_ep(only_accim_idfs=True, confirm=True, backend='api')
    assert calls.pop() == (models, {'kept_hook': True})
    # So with the hooks that run after the EMS programs, which do not give the setpoints
    run_ep(only_accim_idfs=True, confirm=True, backend='api', hooks=[_after_hook])
    assert calls.pop() == (models, {'before_programs': [], 'after_programs': [_after_hook], 'kept_hook': True})
    # A hook that runs before the EMS programs is that of all the models of the folder, as before
    given = hooks['set[x.idf']
    run_ep(only_accim_idfs=True, confirm=True, backend='api', hooks=[given, _after_hook])
    assert calls.pop() == (models, {'before_programs': [given], 'after_programs': [_after_hook]})
    # The other arguments of the simulations go with it
    run_ep(only_accim_idfs=True, confirm=True, backend='api', idf_writer='eppy')
    assert calls.pop() == (models, {'idf_writer': 'eppy', 'kept_hook': True})
    # The EMS backend cannot run them, and its error tells how to
    with pytest.raises(ValueError, match=r'which the EMS backend cannot run: athb\[x\.idf, set\[x\.idf\. They would '
                                         r'be simulated with .* Simulate them with run_ep\(backend=\'api\'\), which '
                                         r'runs each model with the hook of the arguments that it keeps'):
        run_ep(only_accim_idfs=True, confirm=True, energyplus_version='auto')
    # A folder whose models keep no hook: the simulations get the arguments of before
    for name in hooks:
        (tmp_path / name).unlink()
    run_ep(only_accim_idfs=True, confirm=True, backend='api')
    assert calls.pop() == (['plain[x.idf'], {})
    assert not calls


def test_the_messages_name_the_four_functions_and_the_kept_hooks():
    for backend in ('ems', 'api'):
        message = hs.missing_hook_message(['a.idf'], backend)
        for function in ('apply_athb_setpoints', 'apply_pmv_hook_setpoints', 'apply_set_setpoints',
                         'apply_sun2026_setpoints'):
            assert function in message
        assert "run_ep(backend='api'), which runs each model with the hook of the arguments that it keeps" in message
        assert 'for the models that keep none' in message and "run_ep(backend='api', hooks=[hook])" in message
    assert 'the arguments kept_hook and before_programs of run_simulation' in hs.missing_hook_message(['a.idf'], 'api')


@needs_idd
def test_run_simulations_makes_the_hooks_that_the_models_keep(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf
    from accim.sim.energyplus_api import runner

    pythermalcomfort_models()
    hooks = _folder(tmp_path)
    plain, kept, other = (str(tmp_path / name) for name in ('plain[x.idf', 'set[x.idf', 'athb[x.idf'))
    # A model prepared for a hook that keeps no arguments (as those prepared before accim kept them)
    idf = load_idf(plain)
    hs.set_hook_setpoints_code(idf, ZONES)
    idf.saveas(str(tmp_path / 'old[x.idf'))
    old = str(tmp_path / 'old[x.idf')
    jobs = []

    def run_job(job):
        jobs.append(job)
        return runner.SimulationResult(job[0], job[1], str(tmp_path), 'run', 0)

    monkeypatch.setattr(runner, '_run_job', run_job)
    # In the current process, the hooks are made before the first simulation, each one once for its file, and the
    # models that keep none are simulated without one: the warning names the model prepared for a hook among them
    with pytest.warns(hs.MissingHookWarning) as caught:
        runner.run_simulations([(plain, EPW), (kept, EPW), (kept, None), (other, EPW), (old, EPW)], processes=0,
                               kept_hook=True)
    assert [str(w.message) for w in caught if issubclass(w.category, hs.MissingHookWarning)] == [
        hs.missing_hook_message(['old[x.idf'], 'api')]
    assert [job[0] for job in jobs] == [plain, kept, kept, other, old]
    assert all(job[2]['kept_hook'] is False for job in jobs)
    before = [job[2]['before_programs'] for job in jobs]
    assert before[0] == [] and before[4] == []
    [first], [second], [third] = before[1:4]
    assert first is second
    _same(first, hooks['set[x.idf'], COMMON)
    _same(third, hooks['athb[x.idf'], ATHB)
    # Without kept_hook, as before: the models prepared for a hook get none, and the warning names them all
    jobs.clear()
    with pytest.warns(hs.MissingHookWarning, match=r'no hook runs before their EMS programs: set\[x\.idf, '
                                                   r'athb\[x\.idf, old\[x\.idf\.'):
        runner.run_simulations([(plain, EPW), (kept, EPW), (other, EPW), (old, EPW)], processes=0)
    assert all('kept_hook' not in job[2] and 'before_programs' not in job[2] for job in jobs)
    # The hooks given to a simulation run after that of its model
    jobs.clear()
    with warnings.catch_warnings():
        warnings.simplefilter('error', hs.MissingHookWarning)
        runner.run_simulations([(kept, EPW, {'before_programs': [_after_hook]})], processes=0, kept_hook=True)
    [made, given] = jobs[0][2]['before_programs']
    assert type(made) is ch.SetSetpointHook and given is _after_hook


@needs_idd
def test_a_hook_that_cannot_be_made_is_the_error_of_its_simulation(tmp_path):
    from accim.sim.energyplus_api import runner

    (tmp_path / 'bad.idf').write_text(BAD_MODEL, encoding='utf-8')
    # Neither an exception nor a simulation without the hook: before the library of the API of EnergyPlus is loaded
    with pytest.warns(RuntimeWarning, match=r'1 of 1 simulations failed: bad\.idf: ValueError'):
        [result] = runner.run_simulations([(tmp_path / 'bad.idf', None)], processes=0, kept_hook=True)
    assert not result.success and result.error.startswith('ValueError')
    with pytest.raises(ValueError):
        runner.run_simulation(tmp_path / 'bad.idf', kept_hook=True)


@needs_energyplus
def test_run_ep_simulates_each_model_with_the_hook_that_it_keeps(tmp_path, monkeypatch):
    from accim.run import run_ep
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    folder = tmp_path / 'folder'
    hooks = _folder(folder)
    monkeypatch.chdir(folder)
    # The three models of the folder, each with its hook (or none), in their processes: no model without its hook
    with warnings.catch_warnings():
        warnings.simplefilter('error', hs.MissingHookWarning)
        results = run_ep(only_accim_idfs=True, confirm=True, backend='api', processes=3)
    assert [result.output_prefix for result in results] == ['athb[x[Seville', 'plain[x[Seville', 'set[x[Seville']
    for result in results:
        assert result.success, result.error
    # The same results, line by line, as with the hook that the function that prepared each model returned
    names = ['athb[x', 'plain[x', 'set[x']
    given = run_simulations(
        [(folder / f'{name}.idf', folder / 'Seville.epw',
          {'output_directory': tmp_path / 'given', 'output_prefix': f'{name}[Seville',
           'before_programs': [hooks[f'{name}.idf']] if f'{name}.idf' in hooks else []}) for name in names],
        processes=3)
    for result, name in zip(given, names):
        assert result.success, result.error
        assert _eso(folder / f'{name}[Seville.eso') == _eso(tmp_path / 'given' / f'{name}[Seville.eso')
    # The outputs of the hooks are theirs: the ATHB_PMV of the zones, and other cooling setpoints than those of the
    # comfort standard of the model without a hook
    outputs = {name: pd.read_csv(folder / f'{name}[Seville.csv') for name in names}

    def column(name, start):
        [found] = [c for c in outputs[name].columns if c.startswith(start)]
        return outputs[name][found]

    for zone in ZONES:
        assert column('athb[x', f'EMS:ATHB_PMV_{zone} [').abs().max() > 0
        setpoint = f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} ['
        for name in ('athb[x', 'set[x'):
            assert ((column(name, setpoint) - column('plain[x', setpoint)).abs() > 0.1).mean() > 0.9
