"""Test of the zone sizing calculations with an outdoor metric that the EMS calculates (finding RES-14 of the review of
2026-12-22). EnergyPlus runs them before BeginNewEnvironment, so the daily means of the programs of the outdoor metric
had no value: the zones were sized without setpoints (no heating, and 1.7 times the cooling of the other comfort
standards in the sample model)."""
import os
import shutil
import subprocess
import warnings
from pathlib import Path

import pytest

from accim.energyplus import idd_path
from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis, units_from_table
from accim.sim.ems import outdoor_metric as om
from accim.sim.ems.custom_regimes import CustomRegime

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
ENERGYPLUS = Path(idd_path('25.1')).parent
CUSTOM = dict(comfort_standard=99, category=80, comfort_mode=3, custom_slope=0.31, custom_intercept=17.8,
              custom_cooling_offset=3.5, custom_heating_offset=-3.5, custom_cooling_upper_limit=33.5,
              custom_cooling_lower_limit=10, custom_heating_upper_limit=33.5, custom_heating_lower_limit=10)

pytestmark = pytest.mark.skipif(not (ENERGYPLUS.exists() and SAMPLE_IDF.exists() and EPW.exists()),
                                reason='needs EnergyPlus 25.1 and the sample files of the repository')


def _design_loads(folder, **arguments):
    """The design loads (W) of the zone sizing of the sample model, {(zone, 'Cooling' or 'Heating'): load}."""
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    idf = load_idf(folder / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
        modify_accis(idf, hvac_mode=0, **arguments)
    run_period = idf.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 15
    with units_from_table():
        idf.saveas(str(folder / 'accis.idf'))
    result = subprocess.run([str(ENERGYPLUS / ('energyplus.exe' if os.name == 'nt' else 'energyplus')), '-d', str(folder / 'out'), '-w', str(EPW),
                             str(folder / 'accis.idf')], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert result.returncode == 0, result.stdout[-3000:]
    loads = {}
    for line in (folder / 'out' / 'eplusout.eio').read_text(errors='replace').splitlines():
        if line.strip().startswith('Zone Sizing Information'):
            _, zone, kind, load = [value.strip() for value in line.split(',')][:4]
            loads[zone, kind] = float(load)
    assert len(loads) == 4
    return loads


@pytest.mark.parametrize('arguments', [dict(custom_outdoor_metric='rmot_alpha'), dict(custom_outdoor_metric='ndrm'),
                                       dict(custom_regimes=[CustomRegime(slope=0.31, intercept=17.8,
                                                                         cooling_offset=3.5, heating_offset=-3.5,
                                                                         cooling_lower_limit=10, cooling_upper_limit=33.5,
                                                                         heating_lower_limit=10, heating_upper_limit=33.5,
                                                                         outdoor_metric='ndrm')])])
def test_the_zones_are_sized_as_with_pmot(tmp_path, arguments):
    # All the daily means of a design day are its mean, PMOT
    expected = _design_loads(tmp_path / 'pmot', **CUSTOM)
    assert all(load > 500 for load in expected.values())
    assert _design_loads(tmp_path / 'metric', **CUSTOM, **arguments) == pytest.approx(expected, rel=0.001)


def test_the_zones_of_imac_r_7drm_are_sized_with_setpoints(tmp_path):
    loads = _design_loads(tmp_path / 'imac', comfort_standard=9, category=80, comfort_mode=3, epw=EPW)
    assert all(load > 500 for load in loads.values())
    # 7782 W without the setpoints
    assert loads['BLOCK1:ZONE2', 'Cooling'] == pytest.approx(4478, rel=0.05)


def test_the_monthly_means_and_rmot_keep_their_values_while_sizing():
    lines = om.zone_program_lines('Zone1', 30)
    condition = lines.index('elseif (CustAST_metric > 1) && (CustAST_metric <> 6)')
    assert lines[condition - 2:condition] == ['if OutdoorStarted == 1', 'set OutdoorStarted = 1']
    assert lines[condition + 1] == 'set Tout_metric = PMOT'
    assert 'set OutdoorStarted = 1' in om.init_program_lines(['Zone1'])
