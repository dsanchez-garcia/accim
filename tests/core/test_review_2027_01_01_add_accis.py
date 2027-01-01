"""AddAccis in the folder of the user, without EnergyPlus: with an installation folder that only has the IDD of
EnergyPlus 9.2 that eppy brings (``_eppy_idd.py``)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ._accis_run import AccisRun
from ._eppy_idd import idd_file, model_class, sample_model

REPO = Path(__file__).resolve().parents[2]
ONE, ZONE_1 = 'Block1_Zone1', 'Block1:Zone1'
NEAR = dict(abs=1e-3)


@pytest.fixture(scope='module')
def add_accis(tmp_path_factory):
    """AddAccis with some arguments and the sample model, in a Python process of its own: eppy reads all the models of a
    process with the IDD of the first one. It gives the models that it writes, by their names."""
    installation = tmp_path_factory.mktemp('EnergyPlusV9-2-0')
    shutil.copy(idd_file(), installation / 'Energy+.idd')

    def run(**arguments):
        folder = tmp_path_factory.mktemp('models')
        sample_model().saveas(str(folder / 'model.idf'))
        script = 'import json, sys; from accim.sim.accis import AddAccis; AddAccis(**json.loads(sys.argv[1]))'
        defaults = dict(output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                        setpoint_type='temperature', supply_air_temp_input_method='temperature difference',
                        confirm=True, verbose=False)
        environment = dict(os.environ, ACCIM_ENERGYPLUS_DIR=str(installation), PYTHONIOENCODING='utf-8',
                           PYTHONPATH=os.pathsep.join([str(REPO), os.environ.get('PYTHONPATH', '')]))
        done = subprocess.run([sys.executable, '-c', script, json.dumps({**defaults, **arguments})], cwd=folder,
                              env=environment, capture_output=True, text=True, encoding='utf-8', timeout=600)
        assert done.returncode == 0, done.stderr
        return {path.name: model_class()(str(path)) for path in folder.glob('model[[]*.idf')}

    return run


def test_the_output_idfs_that_add_accis_writes(add_accis):
    models = add_accis(script_type='vrf_mm', comfort_standard=[1, 22], category=[2], comfort_mode=[0, 3], hvac_mode=[2],
                       ventilation_control=[0], min_outdoor_temp_offset=[5], name_suffix='test')
    name = 'model[CS_INT {}[CA_2[CM_{}[HM_2[VC_0[VO_0.0[MT_5.0[MW_50.0[AT_0.1[NS_test.idf'
    # EN 16798-1, category II, with its static setpoints and with its model, at 15 °C; and ISO 7730, category B
    expected = {name.format('EN16798', 0): (23.1, 25.9), name.format('EN16798', 3): (19.85, 26.65),
                name.format('ISO7730', 0): (23.1, 25.9)}
    assert sorted(models) == sorted(expected)
    for name, setpoints in expected.items():
        run = AccisRun(models[name])
        run.step(day=200, operative=21)
        assert (name, *run.thermostat(ONE)) == (name, *(pytest.approx(setpoint, **NEAR) for setpoint in setpoints))
        run.step(day=200, operative=25.5, outdoor=21)
        assert set(run.windows(ZONE_1)) == {1}


def test_the_output_idf_of_the_setpoints_based_on_the_pmv(add_accis):
    (name, idf), = add_accis(script_type='vrf_ac', setpoint_type='pmv', comfort_standard=[1], category=[3],
                             comfort_mode=[3], hvac_mode=[0]).items()
    assert name == 'model[CS_PMV[CA_X[CM_X[HM_0[VC_X[VO_X[MT_X[MW_X[AT_X[NS_X.idf'
    controlled = {thermostat.Zone_or_ZoneList_Name.upper() for thermostat in
                  idf.idfobjects['ZoneControl:Thermostat:ThermalComfort']}
    assert controlled == {'BLOCK1:ZONE1', 'BLOCK1:ZONE2'}
