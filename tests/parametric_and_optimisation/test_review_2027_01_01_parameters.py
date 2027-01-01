"""What the parameters of the ACCIS of a study change in the thermostats and in the windows, without EnergyPlus: the
functions of ``param_accis`` change a model (``tests/core/_eppy_idd.py``) whose EMS runs with the outputs of EnergyPlus
that the tests give (``tests/core/_accis_run.py``)."""
import pytest

from ..core._accis_run import AccisRun
from ..core._eppy_idd import accis_model, sample_model
from ..core.test_review_2027_01_01_generation import _output_idfs

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONE_1 = 'Block1:Zone1'
NEAR = dict(abs=1e-3)


def _opening_factor(run):
    """That of all the windows of the first zone."""
    factors = set(run.windows(ZONE_1))
    assert len(factors) == 1, factors
    return factors.pop()


def _programs(idf):
    return {program.Name: list(program.fieldvalues) for program in idf.idfobjects['EnergyManagementSystem:Program']}


class _Study:
    """A model that a function of ``param_accis`` changes, and that is as before afterwards."""

    def __init__(self, script_type, **arguments):
        from accim.sim.accis import modify_accis

        self.idf = accis_model(script_type)
        modify_accis(self.idf, **arguments)
        self.before = _programs(self.idf)

    def run(self, name, value, outputs, **arguments):
        from accim.parametric_and_optimisation.funcs_for_besos import param_accis

        getattr(param_accis, f'modify_{name}')(self.idf, value, **arguments)
        # (in the first timestep, the windows are closed: at 21 °C, the zones need no ventilation)
        run = AccisRun(self.idf).step(**{**outputs, 'operative': 21}).step(**outputs)
        for program in list(self.idf.idfobjects['EnergyManagementSystem:Program']):
            if program.Name in self.before:
                program.fieldvalues[:] = self.before[program.Name]
            else:
                self.idf.removeidfobject(program)
        return run


@pytest.fixture(scope='module')
def custom():
    """The custom model 0.5 PMOT + 10 ± 3 °C, between 10 and 30 °C and constant out of them; the tolerance, 0.1 K."""
    return _Study('vrf_ac', comfort_standard=99, category=80, comfort_mode=3, custom_slope=0.5, custom_intercept=10,
                  custom_cooling_offset=3, custom_heating_offset=-3, custom_cooling_upper_limit=30,
                  custom_cooling_lower_limit=10, custom_heating_upper_limit=30, custom_heating_lower_limit=10)


@pytest.mark.parametrize('name, value, heating, cooling', [
    ('ASTtol', 0.5, 17.5, 22.5), ('CustAST_m', 0.4, 15.1, 20.9), ('CustAST_n', 12, 19.1, 24.9),
    ('CustAST_ASToffset', 2, 18.1, 21.9), ('CustAST_ACSToffset', 4, 17.1, 23.9), ('CustAST_AHSToffset', -2, 18.1, 22.9),
    ('CustAST_ASTaul', 16, 15.1, 20.9), ('CustAST_ACSTaul', 16, 17.1, 20.9), ('CustAST_AHSTaul', 16, 15.1, 22.9),
    ('CustAST_ASTall', 24, 19.1, 24.9), ('CustAST_ACSTall', 24, 17.1, 24.9), ('CustAST_AHSTall', 24, 19.1, 22.9),
    ('AHSTmin', 18, 18.1, 22.9), ('ACSTmax', 21, 17.1, 20.9)])
def test_the_parameters_of_the_custom_model(custom, name, value, heating, cooling):
    """With a mean outdoor temperature of 20 °C, its setpoints are 17.1 and 22.9 °C."""
    run = custom.run(name, value, dict(pmot=20))
    assert [run.thermostat(zone) for zone in (ONE, TWO)] == [pytest.approx((heating, cooling), **NEAR)] * 2


def test_a_coefficient_of_a_regime_of_the_custom_model():
    """The others stay, and so do those of the other regimes."""
    from accim.sim.arguments import CustomRegime

    limits = dict(cooling_lower_limit=5, cooling_upper_limit=33, heating_lower_limit=5, heating_upper_limit=33)
    regimes = [CustomRegime(condition=condition, slope=slope, intercept=intercept, cooling_offset=offset,
                            heating_offset=-offset, **limits)
               for condition, slope, intercept, offset in (('cooling_season', 0.5, 10, 2),
                                                           ('heating_season', 0.2, 18, 3))]
    study = _Study('vrf_mm', comfort_standard=99, category=80, comfort_mode=3, hvac_mode=0, custom_regimes=regimes)
    for day, heating, cooling in ((200, 18.1, 21.9), (20, 21.1, 26.9)):
        run = study.run('custom_regime', 0.3, dict(day=day, pmot=20), regime=2, field='slope')
        assert run.thermostat(ONE) == pytest.approx((heating, cooling), **NEAR)


@pytest.fixture(scope='module')
def adaptive():
    """EN 16798-1, category II, with its static setpoints: 23 and 26 °C in the cooling season, and 20 and 25 °C."""
    return _Study('vrf_ac', comfort_standard=1, category=2, comfort_mode=0)


@pytest.mark.parametrize('name, value, day, heating, cooling', [
    ('CAT', 1, 200, 23.6, 25.4), ('CAT', 3, 20, 18.1, 24.9), ('ComfStand', 22, 200, 23.1, 25.9),
    ('CoolSeasonStart', '10/07', 190, 20.1, 24.9), ('CoolSeasonEnd', 200, 200, 20.1, 24.9),
    ('CoolSeasonEnd', 201, 200, 23.1, 25.9)])
def test_the_category_and_the_cooling_season(adaptive, name, value, day, heating, cooling):
    run = adaptive.run(name, value, dict(day=day))
    assert run.thermostat(ONE) == pytest.approx((heating, cooling), **NEAR)


@pytest.fixture(scope='module')
def mixed():
    """Mixed mode with the setpoints 19.85 and 26.65 °C, and the ventilation setpoint 23.75 °C: the opening factor of
    the windows goes from 1, with 2 K of difference, to 0.5, with 10 K."""
    return _Study('vrf_mm', comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2, ventilation_control=2,
                  mixed_mode_control='default', opening_factor_min_temp_diff=2, opening_factor_max_temp_diff=10,
                  min_opening_factor=0.5, min_outdoor_temp_offset=10, max_wind_speed=6)


@pytest.mark.parametrize('name, value, outputs, factor', [
    ('VSToffset', 0.5, dict(operative=24.2), 0), ('VSToffset', -0.5, dict(operative=23.3), 0.75),
    ('MinOToffset', 1, dict(outdoor=18.8), 0), ('MinOToffset', 2, dict(outdoor=18.8), 1 - 0.5 * 4.2 / 8),
    ('MaxWindSpeed', 3, dict(wind=4), 0), ('MaxWindSpeed', 5, dict(wind=4), 0.75),
    ('MinTempDiffVOF', 6, dict(), 1), ('MaxTempDiffVOF', 6, dict(), 0.5),
    ('MultiplierVOF', 0, dict(), 0.5), ('MultiplierVOF', 0, dict(outdoor=12), 0), ('MultiplierVOF', 1, dict(), 1),
    ('VentCtrl', 0, dict(), 1), ('HVACmode', 0, dict(), 0)])
def test_the_parameters_of_the_windows(mixed, name, value, outputs, factor):
    """A zone at 25 °C and 6 K warmer than the outdoor air, whose opening factor is 0.75."""
    outputs = {'operative': 25, **outputs}
    run = mixed.run(name, value, {'outdoor': outputs['operative'] - 6, **outputs})
    assert _opening_factor(run) == pytest.approx(factor)


@pytest.mark.parametrize('off', [0, 1])
def test_the_thermostats_while_the_windows_are_open(mixed, off):
    run = mixed.run('HVACoffVent', off, dict(operative=25, outdoor=19))
    assert _opening_factor(run) == pytest.approx(0.75)
    assert run.thermostat(ONE) == ((-100, 100) if off else pytest.approx((19.85, 26.65), **NEAR))


def test_the_second_evaluation_of_an_optimisation_has_the_ventilation_of_the_first_one():
    """An optimisation applies the parameters of all its evaluations to the same model. Here it is an output IDF with
    full air conditioning, whose arguments of the ventilation mean nothing (7 K and 6 m/s). In mixed mode, it gets those
    by default, whatever the evaluation before was: its windows open with a wind of 10 m/s."""
    from accim.parametric_and_optimisation.params_dicts import study_modifier

    idf = accis_model('vrf_mm')
    list(_output_idfs(idf, hvac_mode=[0]))
    for control, mode in ((1, 0), (2, 2)):
        study_modifier('ventilation_control')(idf, control)
        study_modifier('hvac_mode')(idf, mode)
    run = AccisRun(idf).step(operative=21).step(operative=25, outdoor=24, wind=10)
    assert _opening_factor(run) == 1


@pytest.mark.parametrize('parameters_type', ['accim predefined model', 'apmv setpoints'])
def test_a_study_of_a_model_of_a_version_without_output_control_files(tmp_path, parameters_type):
    """EnergyPlus 9.1 to 9.3 have no OutputControl:Files object, and the study stopped with a KeyError (found on
    2027-01-01; the object is of 9.4)."""
    from accim.parametric_and_optimisation.main import ParametricSimulation

    idf = sample_model()
    idf.saveas(str(tmp_path / 'model.idf'))
    assert 'OUTPUTCONTROL:FILES' not in idf.idfobjects
    simulation = ParametricSimulation(building=idf, parameters_type=parameters_type, epws=['Seville.epw'],
                                      verbose=False)
    assert simulation.buildings == [idf] and idf.idfobjects['EnergyManagementSystem:Program']
