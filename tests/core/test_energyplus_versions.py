"""Tests for the EnergyPlus versions accepted by AddAccis, run_ep and the IDD lookup.

Before, the lists of versions and get_idd_path_from_ep_version stopped at EnergyPlus 25.1, so
addAccis(EnergyPlus_version='25.2') raised ValueError. runEp did not handle 'auto' (it called
IDF.setiddname('not-supported')), and when a wrong version was corrected in the prompt it kept
the IDD path of the wrong one.

EnergyPlus 26.1 and 26.2 were added later in the same places. Before, addAccis rejected them,
runEp with 'auto' stopped because they were not supported, the addAccis of
accis_single_idf_funcs (used by the parametric module) rejected the IDFs of 26.x even with
EnergyPlus_version=None, and read_eso_using_readvarseso did not look for ReadVarsESO in their
installation folders. A model without People objects now stops with a clear error.
Since EnergyPlus 26.2, a variable that a program reads before another one sets it stops the
simulation in the first timestep of each environment, which stopped the custom model; the program
InitASTvariables now sets those variables at BeginNewEnvironment. EnergyPlus 26.1 does not stop
(the custom model is simulated with both).

accim also reads the People:Definition and People:Instance objects of EnergyPlus 26.2, which it
rejected before (see test_people_instance.py): the sample model converted to these objects gives the
same results as with People objects, with AddAccis and with aPMV setpoints.

In models with Space objects, the EMS sensors now read the names that EnergyPlus gives the occupant
instances, and a zone with several instances is one target (see test_space_instance_names.py): the sample
model with People assigned to a Space, to Zones of one and two spaces and to a SpaceList now simulates.

accim 1.0.0 renamed addAccis to AddAccis (add_accis_to_idf for IDF objects) and runEp to run_ep, with
arguments that follow PEP 8; the old names still work (see test_deprecation.py).
"""
import builtins
import collections
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.lists
import accim.utils
import accim.utils.outputs
from accim.constants import ENERGYPLUS_VERSIONS_WITH_SPACES, SUPPORTED_ENERGYPLUS_VERSIONS
from accim.energyplus import default_energyplus_folder, idd_path, read_idf_version, unsupported_version_message
from accim.run import run
from accim.sim import accis
from accim.sim.ems.programs import add_program_calling_managers
from accim.sim.model import AccimModel
from accim.utils import get_idd_path_from_ep_version

# The folders where the installer of EnergyPlus puts each version in this operating system
IDD_25_2 = (default_energyplus_folder('25.2') / 'Energy+.idd').as_posix()
IDD_26_2 = (default_energyplus_folder('26.2') / 'Energy+.idd').as_posix()
LATEST_VERSIONS = ['25.2', '26.1', '26.2']

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
UPDATER_26_2 = default_energyplus_folder('26.2') / 'PreProcess' / 'IDFVersionUpdater'
SAMPLE_EPW = (REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
              / 'Seville.epw')

FIRST_STAGE_ARGS = dict(
    script_type='vrf_ac',
    supply_air_temp_input_method='supply air temperature',
    output_type='standard',
    output_frequencies=['hourly'],
    keep_existing_outputs=False,
    setpoint_type='temp',
)


class _Reached(Exception):
    """Raised by the stubs: the function validated its arguments and started with the models."""


def _stub_load_idf(path, energyplus_version='auto'):
    raise _Reached(energyplus_version)


def _stub_accim_model(*args, **kwargs):
    raise _Reached()


def _no_prompts(prompt=''):
    raise AssertionError(f'Unexpected prompt: {prompt}')


def _write_idf(path, version):
    path.write_text(f'Version,\n    {version};                    !- Version Identifier\n')


def _idd_path(version):
    return (default_energyplus_folder(version) / 'Energy+.idd').as_posix()


def _program(version):
    """The program of an EnergyPlus version in the folder of its installer."""
    name = 'energyplus.exe' if platform.system() == 'Windows' else 'energyplus'
    return (default_energyplus_folder(version) / name).as_posix()


@pytest.mark.parametrize('version', LATEST_VERSIONS)
def test_version_lists_include_the_latest_versions(version):
    assert version in SUPPORTED_ENERGYPLUS_VERSIONS
    assert version in ENERGYPLUS_VERSIONS_WITH_SPACES
    # The lists of accim 0.x
    with pytest.warns(DeprecationWarning, match='use accim.constants'):
        assert version in accim.lists.fullEPversionsList
        assert version in accim.lists.epvers_space_objs


@pytest.mark.parametrize('version', SUPPORTED_ENERGYPLUS_VERSIONS)
def test_every_supported_version_has_an_idd_path(version):
    assert get_idd_path_from_ep_version(version) == _idd_path(version)


def test_unlisted_versions_have_no_idd_path():
    assert get_idd_path_from_ep_version('26.3') == 'not-supported'
    assert get_idd_path_from_ep_version('auto') == 'not-supported'
    with pytest.raises(ValueError, match=r'EnergyPlus 26\.2 \(enter 26\.2\)'):
        idd_path('26.3')


def test_unsupported_version_message_names_the_supported_versions():
    message = unsupported_version_message('26.3')

    assert 'EnergyPlus 26.3 is not supported' in message
    assert 'EnergyPlus 9.1 (enter 9.1)' in message
    assert 'EnergyPlus 26.2 (enter 26.2)' in message


def test_read_idf_version(tmp_path):
    _write_idf(tmp_path / 'a.idf', '25.2.0')
    _write_idf(tmp_path / 'dsb.idf', '9.4.0.002')
    (tmp_path / 'comment.idf').write_text('! Version, 8.9;\n  VERSION ,26.2;\n', encoding='utf-8')
    (tmp_path / 'none.idf').write_text('Building, Office;\n')

    assert read_idf_version(tmp_path / 'a.idf') == '25.2'
    assert read_idf_version(tmp_path / 'dsb.idf') == '9.4'
    assert read_idf_version(tmp_path / 'comment.idf') == '26.2'
    with pytest.raises(ValueError, match='could not be read'):
        read_idf_version(tmp_path / 'none.idf')


@pytest.mark.parametrize('version', LATEST_VERSIONS)
def test_addaccis_accepts_the_latest_versions(monkeypatch, version):
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    with pytest.raises(_Reached) as reached:
        accis.AddAccis(idfs=['model.idf'], energyplus_version=version, verbose=False, **FIRST_STAGE_ARGS)

    assert str(reached.value) == version


def test_addaccis_rejects_unlisted_version(monkeypatch):
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    with pytest.raises(ValueError, match="'26.3' is not a valid energyplus_version"):
        accis.AddAccis(idfs=['model.idf'], energyplus_version='26.3', **FIRST_STAGE_ARGS)


def test_addaccis_rejects_the_idfs_of_unsupported_versions(monkeypatch):
    # With 'auto', the version is that of each IDF
    monkeypatch.setattr(accis, 'load_idf',
                        lambda path, version='auto': SimpleNamespace(iddname='Energy+.idd', idd_version=(26, 3, 0)))

    with pytest.raises(ValueError, match=r'EnergyPlus 26\.2 \(enter 26\.2\)'):
        accis.AddAccis(idfs=['model.idf'], energyplus_version='auto', verbose=False, **FIRST_STAGE_ARGS)


def test_addaccis_prompt_accepts_26_2(monkeypatch):
    answers = iter(['vrf_ac', 'supply air temperature', 'false', 'standard', 'hourly', 'false', '26.2', 'temp'])
    prompts = []

    def scripted_input(prompt=''):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)
    monkeypatch.setattr(builtins, 'input', scripted_input)

    with pytest.raises(_Reached) as reached:
        accis.AddAccis(idfs=['model.idf'])

    assert str(reached.value) == '26.2'
    assert any('(9.1 to 26.2, or auto)' in p for p in prompts)
    assert not any('EnergyPlus version was not correct' in p for p in prompts)


@pytest.mark.parametrize('idd_version, energyplus_version', [
    ((26, 1, 0), None),
    ((26, 2, 0), None),
    ((26, 2, 0), 'auto'),
    ((26, 2, 0), '26.2'),
])
def test_add_accis_to_idf_accepts_26_x(monkeypatch, idd_version, energyplus_version):
    monkeypatch.setattr(accis, 'AccimModel', _stub_accim_model)

    # (a model without objects: add_accis_to_idf looks at its EMS programs and its thermostats before AccimModel)
    with pytest.raises(_Reached):
        accis.add_accis_to_idf(SimpleNamespace(idd_version=idd_version, idfobjects=collections.defaultdict(list)),
                               energyplus_version=energyplus_version, verbose=False, **FIRST_STAGE_ARGS)


def test_add_accis_to_idf_rejects_unlisted_version(monkeypatch):
    monkeypatch.setattr(accis, 'AccimModel', _stub_accim_model)

    with pytest.raises(ValueError, match="'26.3' is not a valid energyplus_version"):
        accis.add_accis_to_idf(SimpleNamespace(idd_version=(26, 3, 0)), verbose=False, **FIRST_STAGE_ARGS)


def test_get_iddfile_from_idfs_reads_the_idf_version(tmp_path):
    _write_idf(tmp_path / 'a.idf', '25.2')
    _write_idf(tmp_path / 'b.idf', '25.2.0')
    _write_idf(tmp_path / 'dsb.idf', '9.4.0.002')
    _write_idf(tmp_path / 'new.idf', '26.2')
    # A comment with non-ASCII characters before the Version object, in UTF-8
    (tmp_path / 'c.idf').write_text('! Oficina en C\u00e1diz, a\u00f1o 2026\n  Version, 25.2;\n', encoding='utf-8')

    idfs = [str(tmp_path / name) for name in ['a.idf', 'b.idf', 'c.idf']]
    assert run.get_iddfile_from_idfs(idfs) == IDD_25_2
    assert run.get_iddfile_from_idfs([str(tmp_path / 'dsb.idf')]) == _idd_path('9.4')
    assert run.get_iddfile_from_idfs([str(tmp_path / 'new.idf')]) == IDD_26_2


def test_get_iddfile_from_idfs_rejects_mixed_or_unsupported_versions(tmp_path):
    _write_idf(tmp_path / 'a.idf', '25.2')
    _write_idf(tmp_path / 'b.idf', '25.1')
    _write_idf(tmp_path / 'old.idf', '8.9')
    _write_idf(tmp_path / 'future.idf', '26.3')

    with pytest.raises(ValueError, match=r'different EnergyPlus versions \(25\.1, 25\.2\)'):
        run.get_iddfile_from_idfs([str(tmp_path / 'a.idf'), str(tmp_path / 'b.idf')])
    with pytest.raises(ValueError, match='EnergyPlus 8.9, which is not supported'):
        run.get_iddfile_from_idfs([str(tmp_path / 'old.idf')])
    with pytest.raises(ValueError, match='EnergyPlus 26.3, which is not supported'):
        run.get_iddfile_from_idfs([str(tmp_path / 'future.idf')])
    (tmp_path / 'no_version.idf').write_text('Building, Office;\n')
    with pytest.raises(ValueError, match='could not be read'):
        run.get_iddfile_from_idfs([str(tmp_path / 'no_version.idf')])


class _FakeIDF:
    """Replaces eppy's IDF in run_ep: records the IDD and the IDF/EPW pairs, without reading them."""
    iddname = None

    def __init__(self, idfname, epw):
        self.idfname = idfname
        self.epw = epw
        self.idfobjects = {'version': [SimpleNamespace(Version_Identifier='25.2')]}

    @classmethod
    def setiddname(cls, iddname):
        cls.iddname = iddname


@pytest.fixture
def fake_run_folder(tmp_path, monkeypatch):
    _write_idf(tmp_path / 'model[CS_INT EN16798[NS_X.idf', '25.2')
    (tmp_path / 'Seville_Present.epw').write_text('')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(_FakeIDF, 'iddname', None)
    monkeypatch.setattr(run, 'IDF', _FakeIDF)
    # The IDD is set just before the simulations, which these tests do not run
    monkeypatch.setattr(run, 'run_all', lambda *args, **kwargs: None)
    monkeypatch.setattr(run, 'find_energyplus', lambda version: Path(_idd_path(version)).parent)
    return tmp_path


def test_run_ep_auto_uses_the_idd_of_the_idf_version(fake_run_folder, monkeypatch, capsys):
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    run.run_ep(only_accim_idfs=True, confirm=True, energyplus_version='auto')

    assert _FakeIDF.iddname == IDD_25_2
    out = capsys.readouterr().out
    assert 'The EPWs we are going to run are:' in out
    assert 'sample_EPWs' not in out


def test_run_ep_auto_accepts_idfs_of_26_2(fake_run_folder, monkeypatch):
    _write_idf(fake_run_folder / 'model[CS_INT EN16798[NS_X.idf', '26.2')
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    run.run_ep(only_accim_idfs=True, confirm=True, energyplus_version='auto')

    assert _FakeIDF.iddname == IDD_26_2


@pytest.mark.parametrize('version', LATEST_VERSIONS)
def test_run_ep_accepts_the_latest_versions(fake_run_folder, monkeypatch, version):
    _write_idf(fake_run_folder / 'model[CS_INT EN16798[NS_X.idf', version)
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    run.run_ep(only_accim_idfs=True, confirm=True, energyplus_version=version)

    assert _FakeIDF.iddname == _idd_path(version)


def test_run_ep_rejects_a_version_that_is_not_that_of_the_idfs(fake_run_folder, monkeypatch):
    # Until 2026-12-29, eppy read an IDF of 25.2 with the IDD of 26.2, and took some fields of its objects for others
    monkeypatch.setattr(builtins, 'input', _no_prompts)
    _write_idf(fake_run_folder / 'other[CS_INT EN16798[NS_X.idf', '26.2')

    with pytest.raises(ValueError, match=r"energyplus_version='26\.2', but .* \(EnergyPlus 25\.2: "
                                         r"\['model\[CS_INT EN16798\[NS_X\.idf'\]\)\. Give energyplus_version='auto'"):
        run.run_ep(only_accim_idfs=True, confirm=False, energyplus_version='26.2')

    assert _FakeIDF.iddname is None


@pytest.mark.parametrize('backend', ['ems', 'api'])
def test_run_ep_rejects_a_version_that_is_not_valid(fake_run_folder, monkeypatch, backend):
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    with pytest.raises(ValueError, match=r"'30\.1' is not a valid energyplus_version\. Valid values: \['9\.1', .*"
                                         r"'26\.2', 'auto'\]"):
        run.run_ep(only_accim_idfs=True, confirm=False, energyplus_version='30.1', backend=backend)

    assert _FakeIDF.iddname is None


def test_run_ep_only_asks_before_running(fake_run_folder, monkeypatch, capsys):
    # The arguments that are not given: the output IDFs of accim, with their version
    _write_idf(fake_run_folder / 'input.idf', '25.2')
    monkeypatch.setattr(builtins, 'input', _no_prompts)
    run.run_ep(confirm=True)
    assert _FakeIDF.iddname == IDD_25_2
    assert 'the No. of IDFs is going to be 1' in capsys.readouterr().out
    prompts = []
    monkeypatch.setattr(builtins, 'input', lambda prompt='': prompts.append(prompt) or 'n')
    run.run_ep()
    assert prompts == ['The number of simulations is going to be 1. Do you still want to proceed? [y or n]: ']

    def no_console(prompt=''):
        raise EOFError

    monkeypatch.setattr(builtins, 'input', no_console)
    for backend in ('ems', 'api'):
        with pytest.raises(RuntimeError, match='call it with confirm=True'):
            run.run_ep(backend=backend)


def test_run_ep_without_a_standard_input(fake_run_folder, monkeypatch):
    # As with pythonw
    monkeypatch.setattr(sys, 'stdin', None)
    with pytest.raises(RuntimeError, match='call it with confirm=True'):
        run.run_ep()
    # The error of another input() is not that
    monkeypatch.undo()
    monkeypatch.setattr(builtins, 'input', _no_prompts)
    with pytest.raises(BaseException) as raised:
        run._confirm(None, 1)
    assert 'call it with confirm=True' not in str(raised.value)


def test_run_ep_sets_no_idd_of_a_version_that_is_not_installed(fake_run_folder, monkeypatch):
    # eppy keeps the IDD for the whole session: once EnergyPlus is found, the models are read with its IDD
    _write_idf(fake_run_folder / 'model[CS_INT EN16798[NS_X.idf', '24.1')
    installation = fake_run_folder / 'EnergyPlus elsewhere'
    installation.mkdir()
    (installation / 'Energy+.idd').write_text('!IDD_Version 24.1.0\n')
    monkeypatch.setattr(run, 'find_energyplus', accim.energyplus.find_energyplus)
    monkeypatch.setattr(accim.energyplus, 'default_energyplus_folder', lambda version: fake_run_folder / 'missing')
    monkeypatch.delenv('ACCIM_ENERGYPLUS_DIR', raising=False)
    for version in ('auto', '24.1'):
        with pytest.raises(FileNotFoundError, match='ACCIM_ENERGYPLUS_DIR'):
            run.run_ep(confirm=True, energyplus_version=version)
        assert _FakeIDF.iddname is None
    monkeypatch.setenv('ACCIM_ENERGYPLUS_DIR', str(installation))
    run.run_ep(confirm=True)
    assert _FakeIDF.iddname == (installation / 'Energy+.idd').as_posix()


def test_runep_is_a_deprecated_alias_with_the_old_arguments(fake_run_folder, monkeypatch):
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    with pytest.warns(DeprecationWarning, match='use accim.run.run_ep instead'):
        run.runEp(runOnlyAccim=True, confirmRun=True, EnergyPlus_version='auto')

    assert _FakeIDF.iddname == IDD_25_2


def test_accim_model_rejects_models_without_people():
    # The IDDs before EnergyPlus 26.2 have no People:Instance objects
    idf = SimpleNamespace(idfobjects={'PEOPLE': []})

    with pytest.raises(ValueError, match='The model has no People objects'):
        AccimModel(idf, 'vrf_ac', 'temperature', verbose=False)


class _FakeEMSModel:
    """Minimal IDF for add_program_calling_managers: the EMS programs and the calling managers it creates."""

    def __init__(self, program_names):
        self.idfobjects = {
            'EnergyManagementSystem:Program': [SimpleNamespace(Name=name) for name in program_names],
            'EnergyManagementSystem:ProgramCallingManager': [],
        }

    def newidfobject(self, key, **fields):
        obj = SimpleNamespace(**fields)
        self.idfobjects[key].append(obj)
        return obj


def test_pcm_of_the_initialisation_program_runs_at_begin_new_environment():
    # Since EnergyPlus 26.2 (not 26.1 with these programs, checked on 2026-11-03; it stops with others:
    # test_the_rule_of_mixed_mode_simulates_with_26_1), a variable read before it is set in the first timestep of an
    # environment stops the simulation. The variables that each zone keeps from one timestep to the next are read
    # before they are set, so InitASTvariables sets them at BeginNewEnvironment. The other programs of
    # ACCIS are run by RunACCIS_<zone>, without their own calling managers.
    idf = _FakeEMSModel(['SetComfTemp', 'SetAST_Master', 'SetAST', 'SetASTnoTol', 'InitASTvariables', 'SetInputData_Z1',
                         'SetGeoVarZ1', 'RunACCIS_Z1', 'SetInputData_Z2', 'SetGeoVarZ2', 'RunACCIS_Z2'])
    model = SimpleNamespace(idf=idf, ems_names=['Z1', 'Z2'], windows=[], is_mixed_mode=False,
                            log=lambda *lines: None)

    add_program_calling_managers(model)

    points = {pcm.Name: pcm.EnergyPlus_Model_Calling_Point
              for pcm in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']}
    assert points.pop('InitASTvariables') == 'BeginNewEnvironment'
    assert list(points) == ['SetGeoVarZ1', 'SetGeoVarZ2', 'RunACCIS_Z1', 'RunACCIS_Z2']
    assert set(points.values()) == {'BeginTimestepBeforePredictor'}


class _ReachedReadVarsESO(Exception):
    """Raised by the subprocess.run stub: read_eso_using_readvarseso found ReadVarsESO."""


def test_read_eso_using_readvarseso_prefers_the_newest_installation(tmp_path, monkeypatch):
    eso = tmp_path / 'eplusout.eso'
    eso.write_text('')
    for version in ('24.2', '25.2', '26.2'):
        folder = tmp_path / version / 'PostProcess'
        folder.mkdir(parents=True)
        (folder / 'ReadVarsESO.exe').write_text('')
        (tmp_path / version / 'Energy+.idd').write_text(f'!IDD_Version {version}.0\n')
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        raise _ReachedReadVarsESO

    monkeypatch.setattr(accim.utils.outputs.platform, 'system', lambda: 'Windows')
    monkeypatch.setattr(accim.energyplus, 'default_energyplus_folder', lambda version: tmp_path / version)
    monkeypatch.delenv('ACCIM_ENERGYPLUS_DIR', raising=False)
    monkeypatch.setattr(accim.utils.outputs.subprocess, 'run', fake_run)

    with pytest.raises(_ReachedReadVarsESO):
        accim.utils.read_eso_using_readvarseso(str(eso))

    assert calls[0][0] == str(tmp_path / '26.2' / 'PostProcess' / 'ReadVarsESO.exe')

    # That of the version of the ESO file, and that of the environment variable
    eso.write_text('Program Version,EnergyPlus, Version 25.2.0-cf7368216c, YMD=2026.12.22 21:03\n')
    with pytest.raises(_ReachedReadVarsESO):
        accim.utils.read_eso_using_readvarseso(str(eso))
    assert calls[1][0] == str(tmp_path / '25.2' / 'PostProcess' / 'ReadVarsESO.exe')
    (tmp_path / '25.2').rename(tmp_path / 'other')
    monkeypatch.setenv('ACCIM_ENERGYPLUS_DIR', str(tmp_path / 'other'))
    with pytest.raises(_ReachedReadVarsESO):
        accim.utils.read_eso_using_readvarseso(str(eso))
    assert calls[2][0] == str(tmp_path / 'other' / 'PostProcess' / 'ReadVarsESO.exe')
    assert get_idd_path_from_ep_version('25.2') == (tmp_path / 'other' / 'Energy+.idd').as_posix()


needs_26_2 = pytest.mark.skipif(
    not (Path(IDD_26_2).exists() and UPDATER_26_2.exists() and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
    reason='needs EnergyPlus 26.2 and the sample files of the repository')


@pytest.fixture(scope='module')
def idf_26_2(tmp_path_factory):
    """The sample IDF of EnergyPlus 25.1, updated to 26.2 with the transition programs of EnergyPlus."""
    folder = tmp_path_factory.mktemp('idf_26_2')
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    accim.utils.update_idf_version(str(folder / 'TestModel.idf'), '26.2')
    return folder / 'TestModel.idf'


def _run_in_new_process(script, folder, version='26.2'):
    # eppy only sets one IDD per process, and the other tests of the session may have set the IDD of
    # EnergyPlus 25.1 or 25.2. PYTHONPATH makes the new process import accim from this repository
    # instead of the installed accim (an editable installation may point to another checkout).
    # The scripts run the program of the EnergyPlus version, in the folder of its installer
    script = script.replace('<energyplus>', _program(version))
    pythonpath = [str(REPO)] + ([os.environ['PYTHONPATH']] if os.environ.get('PYTHONPATH') else [])
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(pythonpath))
    result = subprocess.run([sys.executable, '-c', script, str(folder)], capture_output=True, text=True, timeout=900,
                            env=env)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    return result


def _ems_objects(text, object_type):
    """Return the fields of each object of an EMS type in an IDF text, without comments."""
    objects = []
    for block in text.split(';'):
        fields = [line.split('!')[0].strip().rstrip(',').strip() for line in block.splitlines()]
        fields = [f for f in fields if f]
        if fields and fields[0].upper() == object_type.upper():
            objects.append(fields[1:])
    return objects


_ADDACCIS_VRF_MM_SCRIPT = """
import os, sys
os.chdir(sys.argv[1])
from accim.sim import accis
accis.AddAccis(
    script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
    output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto', setpoint_type='temperature',
    comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0], confirm=True, verbose=False,
)
"""


@needs_26_2
def test_addaccis_on_an_idf_updated_to_26_2(idf_26_2, tmp_path):
    shutil.copy(idf_26_2, tmp_path / 'TestModel.idf')

    _run_in_new_process(_ADDACCIS_VRF_MM_SCRIPT, tmp_path)

    output_idfs = sorted(tmp_path.glob('TestModel[[]*.idf'))
    assert len(output_idfs) == 1
    text = output_idfs[0].read_text(encoding='utf-8', errors='ignore')
    assert re.search(r'^\s*Version\s*,\s*26\.2\s*;', text, re.IGNORECASE | re.MULTILINE)
    programs = {fields[0]: fields[1:] for fields in _ems_objects(text, 'EnergyManagementSystem:Program')}
    for name in ['SetComfTemp', 'SetAppLimits', 'ApplyCAT', 'SetAST', 'SetInputData_Block1_Zone1',
                 'RunACCIS_Block1_Zone1']:
        assert name in programs, name
    assert 'SetInputData' not in programs and 'SetVOFinputData' not in programs
    assert any(p.startswith('ApplyAST_') for p in programs)
    assert any(p.startswith('SetWindowOperation_') for p in programs)
    assert programs['InitASTvariables'][:5] == [
        'set SizingDone = 1', 'set ACST_Block1_Zone2 = Null', 'set AHST_Block1_Zone2 = Null',
        'set ComfTemp_Block1_Zone2 = Null', 'set CoolingSeason_Block1_Zone2 = 0']
    pcms = {fields[0]: fields[1] for fields in _ems_objects(text, 'EnergyManagementSystem:ProgramCallingManager')}
    assert pcms['InitASTvariables'] == 'BeginNewEnvironment'
    assert pcms['RunACCIS_Block1_Zone1'] == 'BeginTimestepBeforePredictor'


# The custom model (ComfStand 99), simulated for 1 day with EnergyPlus 26.2. Before, SetComfTemp read
# m and n before SetAST set them, and EnergyPlus 26.2 stopped in the first timestep with
# "Variable = 'N' used in expression has not been initialized".
_SIMULATE_CUSTOM_MODEL_SCRIPT = """
import os, subprocess, sys
os.chdir(sys.argv[1])
from pathlib import Path
from accim.sim import accis
from accim.utils import reduce_runtime
from accim.sim.accis import load_idf
accis.AddAccis(
    script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='simplified',
    output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto', setpoint_type='temperature',
    comfort_standard=[99], category=[80], comfort_mode=[3], hvac_mode=[0],
    custom_slope=0.31, custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.5,
    custom_cooling_upper_limit=33.5, custom_cooling_lower_limit=10, custom_heating_upper_limit=33.5, custom_heating_lower_limit=10,
    confirm=True, verbose=False,
)
output_idf = [p for p in Path('.').glob('TestModel[[]*.idf')][0]
building = load_idf(str(output_idf))
reduce_runtime(idf_object=building)
building.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'No'
building.saveas('custom_model_1_day.idf')
subprocess.run(['<energyplus>', '-w', 'Seville.epw', '-d', 'out',
                'custom_model_1_day.idf'], capture_output=True)
"""


@needs_26_2
def test_custom_model_simulates_with_26_2(idf_26_2, tmp_path):
    shutil.copy(idf_26_2, tmp_path / 'TestModel.idf')
    shutil.copy(SAMPLE_EPW, tmp_path / 'Seville.epw')

    _run_in_new_process(_SIMULATE_CUSTOM_MODEL_SCRIPT, tmp_path)

    err = (tmp_path / 'out' / 'eplusout.err').read_text(encoding='utf-8', errors='ignore')
    assert 'has not been initialized' not in err
    assert 'EnergyPlus Completed Successfully' in err, err[-3000:]


IDD_26_1 = (default_energyplus_folder('26.1') / 'Energy+.idd').as_posix()
UPDATER_26_1 = default_energyplus_folder('26.1') / 'PreProcess' / 'IDFVersionUpdater'
needs_26_1 = pytest.mark.skipif(
    not (Path(IDD_26_1).exists() and UPDATER_26_1.exists() and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
    reason='needs EnergyPlus 26.1 and the sample files of the repository')


@needs_26_1
def test_custom_model_simulates_with_26_1(tmp_path):
    # accim accepted EnergyPlus 26.1 since 0.8.2, checked only against its IDD and transition rules. The custom model
    # is the one that EnergyPlus 26.2 stopped before InitASTvariables; 26.1 does not stop it, even without that
    # program (checked on 2026-11-03 with the output IDFs of 0.8.2 and 1.0.0)
    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    accim.utils.update_idf_version(str(tmp_path / 'TestModel.idf'), '26.1')
    shutil.copy(SAMPLE_EPW, tmp_path / 'Seville.epw')

    _run_in_new_process(_SIMULATE_CUSTOM_MODEL_SCRIPT, tmp_path, version='26.1')

    err = (tmp_path / 'out' / 'eplusout.err').read_text(encoding='utf-8', errors='ignore')
    assert 'EnergyPlus, Version 26.1' in err
    assert 'has not been initialized' not in err
    assert 'EnergyPlus Completed Successfully' in err, err[-3000:]


# The rule of mixed mode ('rule') with ventilation controls 0 and 4, always occupied, for 1 day. Its programs have a
# state that is set at BeginNewEnvironment, and EnergyPlus runs some timesteps before: until 2026-12-28, 26.1 stopped
# there with "Variable = 'OPTNEXT' used in expression has not been initialized" ('HOTIFOPEN' with ventilation control 4).
_SIMULATE_THE_RULE_SCRIPT = """
import os, subprocess, sys
os.chdir(sys.argv[1])
from pathlib import Path
from accim.sim import accis
from accim.sim.accis import load_idf
from accim.sim.apmv import set_zones_always_occupied
from accim.utils import reduce_runtime
building = load_idf('TestModel.idf')
set_zones_always_occupied(building, verbose=False)
building.save()
accis.AddAccis(
    script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='simplified',
    output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto', setpoint_type='temperature',
    comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0, 4],
    mixed_mode_control='rule', confirm=True, verbose=False,
)
for control in (0, 4):
    [output_idf] = Path('.').glob(f'TestModel[[]*VC_{control}*.idf')
    building = load_idf(str(output_idf))
    reduce_runtime(idf_object=building)
    building.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'No'
    building.saveas(f'rule_{control}.idf')
    subprocess.run(['<energyplus>', '-w', 'Seville.epw', '-d', f'out_{control}', f'rule_{control}.idf'],
                   capture_output=True)
"""


@needs_26_1
def test_the_rule_of_mixed_mode_simulates_with_26_1(tmp_path):
    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    accim.utils.update_idf_version(str(tmp_path / 'TestModel.idf'), '26.1')
    shutil.copy(SAMPLE_EPW, tmp_path / 'Seville.epw')

    _run_in_new_process(_SIMULATE_THE_RULE_SCRIPT, tmp_path, version='26.1')

    for control in (0, 4):
        err = (tmp_path / f'out_{control}' / 'eplusout.err').read_text(encoding='utf-8', errors='ignore')
        assert 'EnergyPlus, Version 26.1' in err
        assert 'has not been initialized' not in err, control
        assert 'EnergyPlus Completed Successfully' in err, err[-3000:]


# The sample model in people/ (People objects) and the same model in instances/, where each People object
# becomes a People:Definition named '<name> Definition' and a People:Instance with the name of the People
# object and the values of its fields. Both are simulated for one summer day with EnergyPlus 26.2.
_PEOPLE_AND_INSTANCES_SCRIPT = """
import os, subprocess, sys
from pathlib import Path
from accim.sim.accis import load_idf
from accim.utils import reduce_runtime
root = Path(sys.argv[1]).resolve()
building = load_idf(str(root / 'instances' / 'TestModel.idf'))
for people in list(building.idfobjects['PEOPLE']):
    definition = building.newidfobject('PEOPLE:DEFINITION', Name=people.Name + ' Definition')
    instance = building.newidfobject('PEOPLE:INSTANCE', Name=people.Name, People_Definition_Name=definition.Name)
    for obj in (definition, instance):
        for field in obj.fieldnames[2:]:
            if field in people.fieldnames:
                obj[field] = people[field]
    building.removeidfobject(people)
building.save()


def simulate_1_summer_day(model):
    reduce_runtime(idf_object=model, runperiod_begin_month=7, runperiod_begin_day_of_month=15,
                   runperiod_end_month=7, runperiod_end_day_of_month=15)
    model.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'No'
    model.saveas('model_1_day.idf')
    subprocess.run(['<energyplus>', '-w', str(root / 'Seville.epw'), '-d', 'out',
                    'model_1_day.idf'], capture_output=True)
"""

_ADDACCIS_PEOPLE_AND_INSTANCES_SCRIPT = _PEOPLE_AND_INSTANCES_SCRIPT + """
from accim.sim import accis
for folder in ['people', 'instances']:
    os.chdir(root / folder)
    accis.AddAccis(
        script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
        output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto', setpoint_type='temperature',
        comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0], confirm=True, verbose=False,
    )
    output_idf = [p for p in Path('.').glob('TestModel[[]*.idf')][0]
    simulate_1_summer_day(load_idf(str(output_idf)))
"""

_APMV_PEOPLE_AND_INSTANCES_SCRIPT = _PEOPLE_AND_INSTANCES_SCRIPT + """
from accim.sim.apmv import add_vrf_system, apply_apmv_setpoints, set_pmv_input_parameters
for folder in ['people', 'instances']:
    os.chdir(root / folder)
    building = load_idf('TestModel.idf')
    add_vrf_system(building, verbose=False)
    apply_apmv_setpoints(
        building, output_frequencies=['hourly'], adaptive_coefficient_cooling=0.293, adaptive_coefficient_heating=-0.293,
        pmv_cooling_setpoint=0.5, pmv_heating_setpoint=-0.5, cooling_season_start='01/05', cooling_season_end='01/10',
        verbose=False,
    )
    set_pmv_input_parameters(building, air_velocity=0.1, work_efficiency=0.0, verbose=False)
    simulate_1_summer_day(building)
"""

PEOPLE_NAMES = {'People Block1:Zone1', 'People Block1:Zone2'}


def _idf_objects(text, object_type):
    """Return the fields of each object of a type in an IDF text, without comments, with the empty ones."""
    objects = []
    for block in text.split(';'):
        fields = [f.strip() for f in ''.join(line.split('!')[0] for line in block.splitlines()).split(',')]
        if fields[0].upper() == object_type.upper():
            objects.append(fields[1:])
    return objects


def _people_and_instances_folders(idf_26_2, tmp_path):
    for folder in ['people', 'instances']:
        (tmp_path / folder).mkdir()
        shutil.copy(idf_26_2, tmp_path / folder / 'TestModel.idf')
    shutil.copy(SAMPLE_EPW, tmp_path / 'Seville.epw')


def _simulated_idfs(tmp_path):
    return {folder: (tmp_path / folder / 'model_1_day.idf').read_text(encoding='utf-8', errors='ignore')
            for folder in ['people', 'instances']}


def _hourly_results(folder):
    err = (folder / 'out' / 'eplusout.err').read_text(encoding='utf-8', errors='ignore')
    assert 'EnergyPlus Completed Successfully' in err, err[-3000:]
    return pd.read_csv(folder / 'out' / 'eplusout.csv')


@needs_26_2
def test_people_instances_simulate_as_people_with_addaccis_and_26_2(idf_26_2, tmp_path):
    # Before, addAccis stopped in scan_zones (now AccimModel) with a ValueError for the model with People:Instance
    # objects
    _people_and_instances_folders(idf_26_2, tmp_path)

    _run_in_new_process(_ADDACCIS_PEOPLE_AND_INSTANCES_SCRIPT, tmp_path)

    idfs = _simulated_idfs(tmp_path)
    assert _idf_objects(idfs['instances'], 'People') == []
    assert {fields[0] for fields in _idf_objects(idfs['instances'], 'People:Instance')} == PEOPLE_NAMES
    definitions = _idf_objects(idfs['instances'], 'People:Definition')
    assert [fields[10:12] for fields in definitions] == [['AdaptiveASH55', 'AdaptiveCEN15251']] * 2
    # The EMS sensors read the outputs of the instances, named after the People:Instance objects
    sensors = _ems_objects(idfs['instances'], 'EnergyManagementSystem:Sensor')
    assert sensors == _ems_objects(idfs['people'], 'EnergyManagementSystem:Sensor')
    assert {key for name, key, variable in sensors if variable == 'People Occupant Count'} == PEOPLE_NAMES
    pd.testing.assert_frame_equal(_hourly_results(tmp_path / 'instances'), _hourly_results(tmp_path / 'people'))


@needs_26_2
def test_people_instances_simulate_as_people_with_apmv_setpoints_and_26_2(idf_26_2, tmp_path):
    # Before, add_vrf_system stopped in scan_zones (now AccimModel) with a ValueError for the model with
    # People:Instance objects
    _people_and_instances_folders(idf_26_2, tmp_path)

    _run_in_new_process(_APMV_PEOPLE_AND_INSTANCES_SCRIPT, tmp_path)

    idfs = _simulated_idfs(tmp_path)
    # set_pmv_input_parameters sets the schedules of the instances, and their definitions keep their thermal comfort
    # models, with the Fanger model that they had (until 2026-12-10 it wrote it over the first one, AdaptiveASH55)
    instances = {fields[0]: (fields[6], fields[10]) for fields in _idf_objects(idfs['instances'], 'People:Instance')}
    assert instances == {
        'People Block1:Zone1': ('Sch_Eff_People_Block1_Zone1', 'Sch_Vel_People_Block1_Zone1'),
        'People Block1:Zone2': ('Sch_Eff_People_Block1_Zone2', 'Sch_Vel_People_Block1_Zone2'),
    }
    definitions = _idf_objects(idfs['instances'], 'People:Definition')
    assert [fields[10:13] for fields in definitions] == [['AdaptiveASH55', 'AdaptiveCEN15251', 'Fanger']] * 2
    sensors = _ems_objects(idfs['instances'], 'EnergyManagementSystem:Sensor')
    assert sensors == _ems_objects(idfs['people'], 'EnergyManagementSystem:Sensor')
    assert {key for name, key, variable in sensors if variable == 'Zone Thermal Comfort Fanger Model PMV'} == PEOPLE_NAMES
    pd.testing.assert_frame_equal(_hourly_results(tmp_path / 'instances'), _hourly_results(tmp_path / 'people'))


_CLOTHING_PEOPLE_AND_INSTANCES_SCRIPT = _PEOPLE_AND_INSTANCES_SCRIPT + """
from accim.sim.apmv import set_pmv_input_parameters
for folder in ['people', 'instances']:
    os.chdir(root / folder)
    building = load_idf('TestModel.idf')
    set_pmv_input_parameters(
        building, activity_level={'heating_season': 120, 'cooling_season': 100},
        clothing_insulation={'Block1:Zone1': 'dynamic_ashrae55',
                             'Block1:Zone2': {'heating_season': 1.0, 'cooling_season': 0.5}},
        verbose=False,
    )
    for variable in ('Zone Thermal Comfort Clothing Value', 'Schedule Value'):
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable, Reporting_Frequency='Hourly')
    building.newidfobject('OutputControl:Files', Output_CSV='Yes', Output_MTR='Yes', Output_ESO='Yes')
    simulate_1_summer_day(building)
"""


@needs_26_2
def test_people_instances_with_the_clothing_by_season_and_the_dynamic_clothing_model_and_26_2(idf_26_2, tmp_path):
    # A5: in EnergyPlus 26.2, the Clothing Insulation Calculation Method is a field of the People:Instance objects
    _people_and_instances_folders(idf_26_2, tmp_path)

    _run_in_new_process(_CLOTHING_PEOPLE_AND_INSTANCES_SCRIPT, tmp_path)

    idfs = _simulated_idfs(tmp_path)
    # The activity level, the clothing insulation calculation method and the clothing insulation schedule
    instances = {fields[0]: (fields[4], fields[7], fields[9])
                 for fields in _idf_objects(idfs['instances'], 'People:Instance')}
    assert instances['People Block1:Zone1'][:2] == ('Sch_Act_People_Block1_Zone1', 'DynamicClothingModelASHRAE55')
    assert instances['People Block1:Zone2'] == ('Sch_Act_People_Block1_Zone2', 'ClothingInsulationSchedule',
                                                'Sch_Clo_People_Block1_Zone2')
    results = _hourly_results(tmp_path / 'instances')
    pd.testing.assert_frame_equal(results, _hourly_results(tmp_path / 'people'))
    # 15 July, in the cooling season; EnergyPlus calculates the clothing insulation of the dynamic model after 6 a.m.
    assert set(results['SCH_CLO_PEOPLE_BLOCK1_ZONE2:Schedule Value [](Hourly)']) == {0.5}
    assert set(results['SCH_ACT_PEOPLE_BLOCK1_ZONE1:Schedule Value [](Hourly)']) == {100}
    clothing = results['PEOPLE BLOCK1:ZONE1:Zone Thermal Comfort Clothing Value [clo](Hourly)'].iloc[7:]
    assert clothing.nunique() == 1 and 0.46 <= clothing.iloc[0] <= 1.0


# Models with Space objects, built from the sample model in models/: People assigned to a Space and to a
# Zone of one space, to a Zone of two spaces (the floor of Block1:Zone1 split in two), and to a SpaceList
# of the three spaces. addAccis and the aPMV setpoints (in the zone of two spaces) are simulated for one
# day with EnergyPlus 26.2.
_SPACE_MODELS_SCRIPT = """
import os, subprocess, sys
from pathlib import Path
from accim.sim.accis import load_idf
from accim.utils import reduce_runtime
root = Path(sys.argv[1]).resolve()
os.chdir(root / 'models')


def surfaces(building, zone):
    return [s for s in building.idfobjects['BUILDINGSURFACE:DETAILED'] if s.Zone_Name == zone]


def add_space(building, name, zone, zone_surfaces):
    building.newidfobject('SPACE', Name=name, Zone_Name=zone)
    for surface in zone_surfaces:
        surface.Space_Name = name


def people(building, zone):
    return [p for p in building.idfobjects['PEOPLE'] if p.Name == f'People {zone}'][0]


def split_floor_of_zone_1(building):
    floor = [s for s in surfaces(building, 'Block1:Zone1') if s.Surface_Type.upper() == 'FLOOR'][0]
    half = building.copyidfobject(floor)
    half.Name = 'Block1:Zone1_GroundFloor_B'
    ys = sorted({float(floor[f'Vertex_{n}_Ycoordinate']) for n in range(1, 5)})
    middle = (ys[0] + ys[-1]) / 2
    for n in range(1, 5):
        if float(floor[f'Vertex_{n}_Ycoordinate']) == ys[-1]:
            floor[f'Vertex_{n}_Ycoordinate'] = middle
        if float(half[f'Vertex_{n}_Ycoordinate']) == ys[0]:
            half[f'Vertex_{n}_Ycoordinate'] = middle
    return half


def simulate_1_day(model, name):
    reduce_runtime(idf_object=model)
    model.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'No'
    model.saveas(f'{name}_1_day.idf')
    subprocess.run(['<energyplus>', '-w', str(root / 'Seville.epw'), '-d', f'out_{name}',
                    f'{name}_1_day.idf'], capture_output=True)


building = load_idf('TestModel.idf')
add_space(building, 'Space 1', 'Block1:Zone1', surfaces(building, 'Block1:Zone1'))
add_space(building, 'Space 2', 'Block1:Zone2', surfaces(building, 'Block1:Zone2'))
people(building, 'Block1:Zone1').Zone_or_ZoneList_or_Space_or_SpaceList_Name = 'Space 1'
building.saveas('SpaceAndZoneOfOneSpace.idf')

building = load_idf('TestModel.idf')
half = split_floor_of_zone_1(building)
add_space(building, 'Space 1a', 'Block1:Zone1', [s for s in surfaces(building, 'Block1:Zone1') if s.Name != half.Name])
add_space(building, 'Space 1b', 'Block1:Zone1', [half])
add_space(building, 'Space 2', 'Block1:Zone2', surfaces(building, 'Block1:Zone2'))
building.saveas('ZoneOfTwoSpaces.idf')
building.removeidfobject(people(building, 'Block1:Zone2'))
building.newidfobject('SPACELIST', Name='All spaces', Space_1_Name='Space 1a', Space_2_Name='Space 1b',
                      Space_3_Name='Space 2')
people(building, 'Block1:Zone1').Zone_or_ZoneList_or_Space_or_SpaceList_Name = 'All spaces'
building.saveas('SpaceList.idf')
os.remove('TestModel.idf')

from accim.sim import accis
accis.AddAccis(
    script_type='vrf_ac', supply_air_temp_input_method='supply air temperature', output_type='standard',
    output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto', setpoint_type='temperature',
    comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=[0], confirm=True, verbose=False,
)
for output_idf in sorted(Path('.').glob('*[[]*.idf')):
    simulate_1_day(load_idf(str(output_idf)), output_idf.name.split('[')[0])

from accim.sim.apmv import add_vrf_system, apply_apmv_setpoints
building = load_idf('ZoneOfTwoSpaces.idf')
add_vrf_system(building, verbose=False)
apply_apmv_setpoints(building, output_frequencies=['hourly'], verbose=False)
simulate_1_day(building, 'aPMV_ZoneOfTwoSpaces')
"""


@needs_26_2
def test_models_with_space_objects_simulate_with_26_2(idf_26_2, tmp_path):
    # Before, the sensors of the People assigned to a Space or to a Zone of one space read keys that EnergyPlus
    # does not create ('Space 1 People Block1:Zone1'), and addAccis and add_vrf_system created
    # 'Block1:Zone1 Dual SP' once per space in the zone of two spaces, so EnergyPlus stopped.
    (tmp_path / 'models').mkdir()
    shutil.copy(idf_26_2, tmp_path / 'models' / 'TestModel.idf')
    shutil.copy(SAMPLE_EPW, tmp_path / 'Seville.epw')

    _run_in_new_process(_SPACE_MODELS_SCRIPT, tmp_path)

    for name in ['SpaceAndZoneOfOneSpace', 'ZoneOfTwoSpaces', 'SpaceList', 'aPMV_ZoneOfTwoSpaces']:
        err = (tmp_path / 'models' / f'out_{name}' / 'eplusout.err').read_text(encoding='utf-8', errors='ignore')
        assert 'Index Key Name' not in err and 'Duplicate name found' not in err, (name, err[-3000:])
        assert 'EnergyPlus Completed Successfully' in err, (name, err[-3000:])
    sensors = {name: (key, variable) for name, key, variable in _ems_objects(
        (tmp_path / 'models' / 'ZoneOfTwoSpaces_1_day.idf').read_text(encoding='utf-8', errors='ignore'),
        'EnergyManagementSystem:Sensor')}
    assert sensors['Occ_count_Block1_Zone1'] == ('Block1:Zone1', 'Zone People Occupant Count')
    assert sensors['Occ_count_Space_2_People_Block1_Zone2'] == ('People Block1:Zone2', 'People Occupant Count')
