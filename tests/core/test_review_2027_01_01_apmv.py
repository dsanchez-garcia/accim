"""The functions of accim.sim.apmv without EnergyPlus (the model, in ``_eppy_idd.py``): the VRF systems of the
thermostats of the PMV, the coefficients of the aPMV and the schedules of the occupants by season."""
import pytest

from ._accis_run import AccisRun
from ._eppy_idd import sample_model


def test_the_vrf_systems_of_the_thermostats_of_the_pmv_are_sized_with_the_windows_closed():
    from accim.sim.apmv import add_vrf_system

    idf = sample_model()
    add_vrf_system(idf, verbose=False)
    control, = idf.idfobjects['SimulationControl']
    assert (control.Do_Zone_Sizing_Calculation, control.Do_System_Sizing_Calculation,
            control.Do_Plant_Sizing_Calculation) == ('Yes', 'Yes', 'Yes')
    assert len(idf.idfobjects['ZoneHVAC:TerminalUnit:VariableRefrigerantFlow']) == 2
    run = AccisRun(idf)
    for design_day, factor in ((1, 0), (0, None)):
        assert set(run.step(design_day=design_day).windows('')) == {factor}


def test_the_coefficient_of_each_season():
    """aPMV = PMV/(1 + λ PMV)."""
    from accim.sim.apmv import apply_apmv_setpoints

    idf = sample_model()
    apply_apmv_setpoints(idf, adaptive_coefficient_cooling=0.25, adaptive_coefficient_heating=-0.2, verbose=False)
    run = AccisRun(idf)
    for day, apmv in ((200, 0.8), (20, 1.25)):
        assert run.step(day=day, pmv=1).output('aPMV_Block1_Zone1') == pytest.approx(apmv)


def _value(idf, schedule, month, day):
    """That of a day in a Schedule:Compact object with one value in each of its periods."""
    fields = [part.strip() for field in idf.getobject('Schedule:Compact', schedule).fieldvalues[3:]
              for part in str(field).split(',')]
    for through, _, _, value in zip(*[iter(fields)] * 4):
        if (month, day) <= tuple(int(number) for number in through.split(':')[1].split('/')):
            return float(value)


@pytest.mark.parametrize('start, end, cooling, heating', [
    ('01/05', '01/10', [(5, 1), (9, 30)], [(1, 1), (4, 30), (10, 1), (12, 31)]),
    ('01/11', '01/04', [(1, 1), (3, 31), (11, 1), (12, 31)], [(4, 1), (10, 31)])])
def test_the_clothing_of_each_season(start, end, cooling, heating):
    """Also in the southern hemisphere. A call with the value of a season keeps that of the other one."""
    from accim.sim.apmv import set_pmv_input_parameters

    idf = sample_model()
    for clothing in ({'heating_season': 1.2, 'cooling_season': 0.5}, {'cooling_season': 0.4}, {'heating_season': 1}):
        set_pmv_input_parameters(idf, clothing_insulation=clothing, cooling_season_start=start, cooling_season_end=end,
                                 verbose=False)
    expected = {**dict.fromkeys(cooling, 0.4), **dict.fromkeys(heating, 1)}
    for people in idf.idfobjects['People']:
        schedule = people.Clothing_Insulation_Schedule_Name
        assert {days: _value(idf, schedule, *days) for days in expected} == expected
