"""Tests for the objectives and the constraints of the comfort of the SET of the optimisations (accim 1.2.0; the
extension of the setpoints of the SET that the author asked for on 2026-12-09, done on 2026-12-12).

The reducers hours_in_causal_band, mean_causal_tsv and hours_at_setpoint_limit of
accim.parametric_and_optimisation.objectives read the outputs of each zone of the hooks of the SET and of their
fallback of the EMS (HoursInCausalBand_<zone>, TSV_causal_<zone> and SETsaturated_<zone>); SetComfort is a reader of
besos, as WorstPeriodDeviation, for the objectives and the constraints of a zone or of the building with the occupied
hours of each evaluation, in the rows of its run period; and the argument readers of set_output_readers gives such
readers as objectives.
"""
import pickle
import shutil
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.objectives import (RunPeriodReader, SetComfort, WorstPeriodDeviation,
                                                          hours_at_setpoint_limit, hours_in_causal_band,
                                                          mean_causal_tsv, sum_results)
from accim.energyplus import default_energyplus_folder, find_energyplus  # noqa: E402 (after the patches of besos)
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation  # noqa: E402
from accim.sim import comfort_hooks as ch  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
ZONES = ['Block1_Zone1', 'Block1_Zone2']
METRICS = ['hours in causal band', 'hours outside causal band', 'percentage in causal band',
           'percentage outside causal band', 'mean causal TSV', 'mean absolute causal TSV', 'hours at setpoint limit']

needs_idd = pytest.mark.skipif(
    not ((default_energyplus_folder('25.1') / 'Energy+.idd').exists() and SAMPLE_IDF.exists()),
    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')


def _energyplus(with_api=False):
    folder = find_energyplus('25.1', required=False)
    ready = (folder is not None and SAMPLE_IDF.exists() and EPW.exists()
             and (not with_api or (folder / 'pyenergyplus').is_dir()))
    return folder if ready else None


needs_energyplus = pytest.mark.skipif(
    _energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
needs_energyplus_api = pytest.mark.skipif(
    _energyplus(with_api=True) is None,
    reason='needs EnergyPlus 25.1 (with its Python API) and the sample files of the repository')


def _pythermalcomfort():
    """Skip the test without the models of pythermalcomfort (with numba), which the hooks of the SET use."""
    import importlib

    try:
        return importlib.import_module('pythermalcomfort.models')
    except ImportError as error:
        pytest.skip(f'needs pythermalcomfort.models: {error}')


def _output(name, values, frequency='Hourly'):
    """A BESOS result (EPResults) of an output of a zone."""
    return SimpleNamespace(name=name, frequency=frequency, data=pd.DataFrame({'Value': values}))


def _eso_results(frequency, outputs):
    """Results of besos (read_eso) of some outputs ('<key>,<variable>': values) at a frequency."""
    return {(name, frequency): _output(name, values, frequency) for name, values in outputs.items()}


# The reducers of the outputs of each zone ---------------------------------------------------------------------------

def test_the_outputs_of_the_comfort_of_the_set_are_those_of_the_hooks():
    from accim.parametric_and_optimisation.objectives import _set_comfort_outputs

    outputs = _set_comfort_outputs()
    assert outputs == {'band': 'HoursInCausalBand', 'tsv': 'TSV_causal', 'limit': 'SETsaturated',
                       'occupied': 'Occupied Hours'}
    # Comfort standard 24 has the three of the SET; the setpoints of the SET of apply_set_setpoints, the hours at a
    # limit only
    assert {f"{outputs[key]}_Zone" for key in ('band', 'tsv', 'limit')} <= set(ch.sun2026_zone_outputs('Zone'))
    assert f"{outputs['limit']}_Zone" in ch.set_zone_outputs('Zone')
    assert not {f"{outputs[key]}_Zone" for key in ('band', 'tsv')} & set(ch.set_zone_outputs('Zone'))
    # Every metric of the reader reads outputs of those
    assert list(SetComfort.METRICS) == METRICS
    assert {key for keys in SetComfort.METRICS.values() for key in keys} == set(outputs)


def test_the_reducers_of_the_comfort_of_the_set_read_their_outputs():
    for name in ('EMS,HoursInCausalBand_Block1_Zone1', 'EMS,HOURSINCAUSALBAND_BLOCK1_ZONE2'):
        assert hours_in_causal_band(_output(name, [0.5, 0, 1.0])) == 1.5
    for name in ('EMS,TSV_causal_Block1_Zone1', 'EMS,TSV_CAUSAL_BLOCK1_ZONE2'):
        for frequency in ('TimeStep', 'Hourly', 'Daily'):
            assert mean_causal_tsv(_output(name, [0.2, -0.4, 0.5], frequency)) == pytest.approx(0.1)
    # The hours with a setpoint at a limit of the hooks of the SET, of the ATHB and of the PMV
    for name in ('EMS,SETsaturated_Block1_Zone1', 'EMS,ATHB_saturated_Block1_Zone1',
                 'EMS,HookPMVsaturated_Block1_Zone1', 'EMS,SETSATURATED_BLOCK1_ZONE2'):
        assert hours_at_setpoint_limit(_output(name, [0.25, 0, 1.0 / 6])) == pytest.approx(0.25 + 1 / 6)
    for output in (ch.SET_SATURATED, ch.ATHB_SATURATED, ch.PMV_HOOK_SATURATED):
        assert hours_at_setpoint_limit(_output(f'EMS,{output}_Zone', [1.0, 2.0])) == 3.0
    # Without the name of a BESOS result, only the values are checked
    assert hours_in_causal_band(SimpleNamespace(data={'Value': [1.0, 2.0]})) == 3.0
    assert mean_causal_tsv(SimpleNamespace(data={'Value': [0.5, -0.5, 0.3]})) == pytest.approx(0.1)
    assert hours_at_setpoint_limit(SimpleNamespace(data={'Value': [0.0, 0.0]})) == 0.0
    assert all(isinstance(reducer(SimpleNamespace(data={'Value': [1, 2]})), float)
               for reducer in (hours_in_causal_band, mean_causal_tsv, hours_at_setpoint_limit))


def test_the_reducers_of_the_comfort_of_the_set_check_their_outputs():
    with pytest.raises(ValueError, match='hours_in_causal_band reads the outputs "HoursInCausalBand_<zone>" of comfort '
                                         'standard 24'):
        hours_in_causal_band(_output('EMS,SETsaturated_Block1_Zone1', [1.0]))
    with pytest.raises(ValueError, match='mean_causal_tsv reads the outputs "TSV_causal_<zone>" of comfort standard '
                                         r'24 .*, not "EMS,SET_Block1_Zone1"'):
        mean_causal_tsv(_output('EMS,SET_Block1_Zone1', [25.0]))
    with pytest.raises(ValueError, match='hours_at_setpoint_limit reads the outputs "SETsaturated_<zone>" or '
                                         '"ATHB_saturated_<zone>" or "HookPMVsaturated_<zone>" of the hooks'):
        hours_at_setpoint_limit(_output('EMS,HoursInCausalBand_Block1_Zone1', [1.0]))
    # The other reducers of the hours do not take them
    from accim.parametric_and_optimisation.objectives import hours_outside_range

    with pytest.raises(ValueError, match='hours_outside_range reads the outputs'):
        hours_outside_range(_output('EMS,HoursInCausalBand_Block1_Zone1', [1.0]))
    # The values as checked_sum_results checks them: an incomplete simulation is not a valid objective
    for reducer, name in ((hours_in_causal_band, 'EMS,HoursInCausalBand_Zone'),
                          (mean_causal_tsv, 'EMS,TSV_causal_Zone'),
                          (hours_at_setpoint_limit, 'EMS,SETsaturated_Zone')):
        for values in ([1.0, np.nan], [], [np.inf]):
            with pytest.raises(ValueError, match='finite numbers'):
                reducer(_output(name, values))
        with pytest.raises(ValueError, match='"Value" series'):
            reducer(SimpleNamespace(name=name, data=None))
    # The mean of the causal TSV is that of rows of the same length
    for frequency in ('Monthly', 'RunPeriod'):
        with pytest.raises(ValueError, match=f'frequency {frequency}; mean_causal_tsv needs timestep, hourly or daily'):
            mean_causal_tsv(_output('EMS,TSV_causal_Zone', [0.1, 0.2], frequency))


# The reader of besos ------------------------------------------------------------------------------------------------

def _reader(rows, sizing=0, skipped=(0,), zones=('Block1_Zone1', 'Block1_Zone2'), **kwargs):
    """A SetComfort as setup leaves it with some zones, the rows of some sizing periods and a run period of some
    rows."""
    from accim.parametric_and_optimisation.objectives import _set_comfort_outputs

    reader = SetComfort(**kwargs)
    outputs = _set_comfort_outputs()
    reader.zone_outputs = {key: [f'{outputs[key]}_{zone}' for zone in zones]
                           for key in SetComfort.METRICS[reader.metric]}
    reader.sizing_rows = sizing
    reader.run_period_rows = rows
    reader.skipped_rows = skipped
    return reader


#: Two rows of a design day (which come first, and do not count) and four rows of the run period of two zones, each
#: one with a row without occupants, whose causal TSV does not count, and with an occupied hour out of the band
RESULTS = {
    'EMS,Occupied Hours_Block1_Zone1': [1.0, 1.0] + [1.0, 1.0, 0.5, 0.0],
    'EMS,HoursInCausalBand_Block1_Zone1': [1.0, 1.0] + [1.0, 0.0, 0.5, 0.0],
    'EMS,TSV_causal_Block1_Zone1': [3.0, 3.0] + [0.2, 0.8, -0.4, 9.0],
    'EMS,SETsaturated_Block1_Zone1': [1.0, 1.0] + [0.0, 0.0, 0.25, 1.0],
    'EMS,Occupied Hours_Block1_Zone2': [1.0, 1.0] + [0.0, 1.0, 1.0, 1.0],
    'EMS,HoursInCausalBand_Block1_Zone2': [1.0, 1.0] + [0.0, 1.0, 1.0, 0.0],
    'EMS,TSV_causal_Block1_Zone2': [3.0, 3.0] + [5.0, -0.6, 0.1, 0.9],
    'EMS,SETsaturated_Block1_Zone2': [1.0, 1.0] + [0.0, 0.0, 0.0, 0.0],
}
#: The metrics of the first zone and of the building in those rows of the run period
EXPECTED = {
    'Block1_Zone1': {'hours in causal band': 1.5, 'hours outside causal band': 1.0, 'percentage in causal band': 60.0,
                     'percentage outside causal band': 40.0, 'mean causal TSV': (0.2 + 0.8 - 0.4 * 0.5) / 2.5,
                     'mean absolute causal TSV': (0.2 + 0.8 + 0.4 * 0.5) / 2.5, 'hours at setpoint limit': 1.25},
    'Building': {'hours in causal band': 3.5, 'hours outside causal band': 2.0,
                 'percentage in causal band': 100 * 3.5 / 5.5, 'percentage outside causal band': 100 * 2.0 / 5.5,
                 'mean causal TSV': (0.2 + 0.8 - 0.2 - 0.6 + 0.1 + 0.9) / 5.5,
                 'mean absolute causal TSV': (0.2 + 0.8 + 0.2 + 0.6 + 0.1 + 0.9) / 5.5,
                 'hours at setpoint limit': 1.25},
}


def test_set_comfort_checks_its_arguments():
    reader = SetComfort()
    assert isinstance(reader, RunPeriodReader) and isinstance(WorstPeriodDeviation(), RunPeriodReader)
    assert (reader.zone, reader.metric, reader.frequency) == ('Building', 'hours outside causal band', 'Hourly')
    assert (reader.key_value, reader.variable_name) == ('EMS', 'HoursInCausalBand_Building')
    assert reader.name == 'Hours outside causal band_Building'
    assert [SetComfort('Block1_Zone1', metric).name for metric in METRICS] == [
        'Hours in causal band_Block1_Zone1', 'Hours outside causal band_Block1_Zone1',
        'Percentage in causal band_Block1_Zone1', 'Percentage outside causal band_Block1_Zone1',
        'Mean causal TSV_Block1_Zone1', 'Mean absolute causal TSV_Block1_Zone1',
        'Hours at setpoint limit_Block1_Zone1']
    assert SetComfort(metric='mean causal TSV', name='TSV of the occupants').name == 'TSV of the occupants'
    assert SetComfort(metric='mean causal TSV').variable_name == 'TSV_causal_Building'
    assert SetComfort(metric='hours at setpoint limit').variable_name == 'SETsaturated_Building'
    # The metric and the frequency, whatever their case
    other = SetComfort(' block1_zone1 ', 'MEAN CAUSAL tsv', 'timestep')
    assert (other.zone, other.metric, other.frequency) == ('block1_zone1', 'mean causal TSV', 'Timestep')
    for kwargs, match in ((dict(metric='hours in band'), 'metric must be one of'),
                          (dict(metric=None), 'metric must be one of'),
                          (dict(frequency='Daily'), r"frequency must be one of \['Hourly', 'Timestep'\]"),
                          (dict(zone=' '), 'zone must be the name of a zone')):
        with pytest.raises(ValueError, match=match):
            SetComfort(**kwargs)
    # Without setup, it does not know the zones and the run period of the model
    assert (reader.zone_outputs, reader.sizing_rows, reader.run_period_rows) == (None, None, None)
    with pytest.raises(ValueError, match=r'SetComfort reads the zones and the run period of the model in '
                                         r'setup\(building\)'):
        reader(_eso_results('Hourly', RESULTS))


@pytest.mark.parametrize('zone', ['Block1_Zone1', 'Building'])
@pytest.mark.parametrize('frequency', ['Hourly', 'Timestep'])
def test_the_metrics_of_set_comfort_of_the_rows_of_the_run_period(zone, frequency):
    # besos names the timestep frequency of the ESO file 'TimeStep'
    results = _eso_results({'Hourly': 'Hourly', 'Timestep': 'TimeStep'}[frequency], RESULTS)
    zones = ZONES if zone == 'Building' else [zone]
    for metric in METRICS:
        reader = _reader(4, sizing=2, zones=zones, zone=zone, metric=metric, frequency=frequency)
        value = reader(results)
        assert isinstance(value, float) and value == pytest.approx(EXPECTED[zone][metric], abs=1e-12), metric
        # The processes of an optimisation in parallel get it with what setup read
        copy = pickle.loads(pickle.dumps(reader))
        assert (copy.metric, copy.zone_outputs, copy.run_period_rows) == (metric, reader.zone_outputs, 4)
        assert copy(results) == value
        # The rows of the run period are those after the rows of the sizing periods: with other rows, a ValueError
        for rows, sizing in ((4, 1), (4, 3), (3, 2), (5, 2)):
            with pytest.raises(ValueError, match=f'not {sizing} of the sizing periods and {rows} of the run period'):
                _reader(rows, sizing=sizing, zones=zones, zone=zone, metric=metric, frequency=frequency)(results)
    # Without the rows of the design day, and with the day 29 February that EnergyPlus may skip (two rows here)
    run_period = _eso_results({'Hourly': 'Hourly', 'Timestep': 'TimeStep'}[frequency],
                              {name: values[2:] for name, values in RESULTS.items()})
    for rows, skipped in ((4, (0,)), (6, (0, 2))):
        reader = _reader(rows, skipped=skipped, zones=zones, zone=zone, metric='mean causal TSV', frequency=frequency)
        assert reader(run_period) == pytest.approx(EXPECTED[zone]['mean causal TSV'], abs=1e-12)


def test_the_constraints_of_set_comfort_are_those_of_platypus():
    import platypus

    results = _eso_results('Hourly', RESULTS)
    in_band = _reader(4, sizing=2, metric='percentage in causal band')(results)
    assert in_band == pytest.approx(63.6363636)
    # No violation within the bound, and the points of percentage, the hours or the TSV beyond it
    assert platypus.Constraint('>=60')(in_band) == 0
    assert platypus.Constraint('>=90')(in_band) == pytest.approx(90 - 63.6363636)
    outside = _reader(4, sizing=2, metric='hours outside causal band')(results)
    assert platypus.Constraint('<=1.5')(outside) == pytest.approx(0.5) and platypus.Constraint('<=2')(outside) == 0
    tsv = _reader(4, sizing=2, metric='mean causal TSV')(results)
    assert platypus.Constraint('<=0.2')(tsv) == pytest.approx(1.2 / 5.5 - 0.2)
    assert platypus.Constraint('>=-0.2')(tsv) == 0
    limit = _reader(4, sizing=2, metric='hours at setpoint limit')(results)
    assert platypus.Constraint('<=0')(limit) == pytest.approx(1.25)


def test_set_comfort_checks_the_results():
    results = _eso_results('Hourly', RESULTS)
    # An output of a zone that the results have not, or at another frequency
    missing = {key: value for key, value in results.items() if key[0] != 'EMS,TSV_causal_Block1_Zone2'}
    with pytest.raises(ValueError, match='no output EMS,TSV_causal_Block1_Zone2 at Hourly frequency'):
        _reader(4, sizing=2, metric='mean causal TSV')(missing)
    assert _reader(4, sizing=2, metric='hours in causal band')(missing) == 3.5
    with pytest.raises(ValueError, match='no output EMS,HoursInCausalBand_Block1_Zone1 at Timestep frequency'):
        _reader(4, sizing=2, frequency='Timestep')(results)
    # Values that are not finite numbers (an incomplete simulation)
    broken = _eso_results('Hourly', dict(RESULTS, **{'EMS,Occupied Hours_Block1_Zone2': [1.0] * 5 + [np.nan]}))
    with pytest.raises(ValueError, match='Occupied Hours_Block1_Zone2 at Hourly frequency, not 2 of the sizing periods '
                                         'and 4 of the run period of the model, as finite numbers'):
        _reader(4, sizing=2)(broken)
    # Without occupied hours in the run period, the percentages and the means are not defined; the hours are
    empty = _eso_results('Hourly', dict(RESULTS, **{'EMS,Occupied Hours_Block1_Zone1': [1.0, 1.0] + [0.0] * 4,
                                                    'EMS,HoursInCausalBand_Block1_Zone1': [1.0, 1.0] + [0.0] * 4}))
    for metric in ('percentage in causal band', 'percentage outside causal band', 'mean causal TSV',
                   'mean absolute causal TSV'):
        with pytest.raises(ValueError, match=f'have no occupied hours in the run period .*so the {metric} is not '
                                             f'defined'):
            _reader(4, sizing=2, zones=ZONES[:1], zone=ZONES[0], metric=metric)(empty)
        assert np.isfinite(_reader(4, sizing=2, metric=metric)(empty))
    assert _reader(4, sizing=2, zones=ZONES[:1], zone=ZONES[0], metric='hours in causal band')(empty) == 0.0
    assert _reader(4, sizing=2, zones=ZONES[:1], zone=ZONES[0], metric='hours outside causal band')(empty) == 0.0
    assert _reader(4, sizing=2, zones=ZONES[:1], zone=ZONES[0], metric='hours at setpoint limit')(empty) == 1.25


def test_set_comfort_in_the_problems_of_the_parametric_module():
    from besos.objectives import MeterReader, VariableReader

    from accim.parametric_and_optimisation.main import (SimulationBase, _problem_for_evaluator, _problem_signature,
                                                        _reader_signature, _readers_with_model_state)

    reader = SetComfort()
    plain = VariableReader(key_value='EMS', variable_name='HoursInCausalBand_Block1_Zone1', frequency='Hourly',
                           func=hours_in_causal_band)
    # The simulations of run_parametric_simulation make their readers again from their outputs and reducers: they
    # cannot read it, and the reducers of the outputs of each zone are for them
    with pytest.raises(ValueError, match='the simulations of run_parametric_simulation cannot read a SetComfort, a '
                                         'reader that the evaluators of run_optimisation set up with their models '
                                         r'\(as an objective, a constraint or an add_output\); give the reducers '
                                         'hours_in_causal_band, mean_causal_tsv and hours_at_setpoint_limit'):
        SimulationBase._serialize_output_readers([plain, reader], ['plain', reader.name])
    [spec] = SimulationBase._serialize_output_readers([plain], ['plain'])
    assert (spec['kind'], spec['func']) == ('variable',
                                            'accim.parametric_and_optimisation.objectives:hours_in_causal_band')
    # Each evaluator gets its own copy of it, as of WorstPeriodDeviation
    worst = WorstPeriodDeviation()
    assert _readers_with_model_state([plain, reader, worst]) == [reader, worst]
    problem = SimpleNamespace(outputs=[plain, reader], constraints=[worst], add_outputs=[reader])
    copies = [_problem_for_evaluator(problem) for _ in range(2)]
    for copied in copies:
        assert copied is not problem and copied.outputs[0] is plain
        assert copied.outputs[1] is not reader and copied.outputs[1].name == reader.name
        assert copied.constraints[0] is not worst and copied.add_outputs[0] is not reader
    copies[0].outputs[1].run_period_rows = 24
    assert reader.run_period_rows is None and copies[1].outputs[1].run_period_rows is None
    # The checkpoints of an optimisation tell its metric and its zone apart
    signature = _reader_signature(reader)
    assert (signature['metric'], signature['zone'], signature['frequency']) == ('hours outside causal band',
                                                                                'Building', 'Hourly')
    signatures = [_reader_signature(SetComfort(zone, metric, name='comfort')) for zone in ('Building', 'Block1_Zone1')
                  for metric in ('mean causal TSV', 'mean absolute causal TSV')]
    assert len({str(sorted(value.items())) for value in signatures}) == 4
    assert 'metric' not in _reader_signature(worst) and 'metric' not in _reader_signature(plain)
    # The readers given as objects follow those of the data frames in the outputs of the problem
    for simulation_type in (ParametricSimulation, OptimisationSimulation):
        simulation = simulation_type()
        simulation.set_parameters()
        meters = pd.DataFrame([{'key_name': 'Electricity:Facility', 'frequency': 'Hourly', 'name': 'energy'}])
        variables = pd.DataFrame([{'key_value': 'EMS', 'variable_name': 'SETsaturated_Block1_Zone1',
                                   'frequency': 'Hourly', 'func': hours_at_setpoint_limit, 'name': 'limit'}])
        meter = MeterReader(key_name='Cooling:Electricity', frequency='Hourly', func=sum_results, name='cooling')
        simulation.set_output_readers(df_output_meter=meters, df_output_variable=variables, readers=[reader, meter])
        assert simulation.sim_outputs[2:] == [reader, meter]
        simulation.set_problem(minimize_outputs=[True, True, True, True])
        assert simulation.problem.names('outputs') == ['energy', 'limit', reader.name, 'cooling']
        assert [value.get('metric') for value in _problem_signature(simulation.problem)['problem']['outputs']] == [
            None, None, 'hours outside causal band', None]
        # Without them, as before
        simulation.set_output_readers(df_output_meter=meters)
        assert [output.name for output in simulation.sim_outputs] == ['energy']
        simulation.set_output_readers(readers=(reader,))
        assert simulation.sim_outputs == [reader]
        for readers in (reader, ['Electricity:Facility'], [reader, None]):
            with pytest.raises(TypeError, match='readers must be a list of readers of besos'):
                simulation.set_output_readers(df_output_meter=meters, readers=readers)


# The models ---------------------------------------------------------------------------------------------------------

def _sample_model(folder, days=None, first_day=15):
    """The sample model, read by BESOS from a copy in ``folder`` (with ``days``, simulated from a day of July for
    them)."""
    from besos.eppy_funcs import get_building

    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    building = get_building(str(folder / 'model.idf'))
    if days is not None:
        run_period = building.idfobjects['RunPeriod'][0]
        run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, first_day
        run_period.End_Month, run_period.End_Day_of_Month = 7, first_day + days - 1
    return building


def _accis_model(folder, days=None, first_day=15):
    """The sample model with the ACCIS (full air-conditioning, hourly outputs)."""
    from accim.sim.accis import add_accis_to_idf

    building = _sample_model(folder, days, first_day)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    return building


def _simulation(buildings, parameters_type, cls=ParametricSimulation, **arguments):
    arguments.setdefault('script_type', 'vrf_ac')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return cls(buildings=buildings, epws=[str(EPW)], parameters_type=parameters_type,
                   output_frequencies=['hourly'], verbose=False, **arguments)


@needs_idd
def test_set_comfort_checks_the_model(tmp_path):
    _pythermalcomfort()
    # A model with the ACCIS only has none of the outputs of the SET
    building = _accis_model(tmp_path / 'accis')
    with pytest.raises(ValueError, match=r'no zones with the output HoursInCausalBand_<zone> of comfort standard 24 '
                                         r"\(apply_sun2026_setpoints, or 'sun2026 setpoints' in the parametric "
                                         r'module\)'):
        SetComfort().setup(building)
    with pytest.raises(ValueError, match='no zones with the output SETsaturated_<zone> of the setpoints of the SET'):
        SetComfort(metric='hours at setpoint limit').setup(building)
    # With the setpoints of the SET of apply_set_setpoints, the hours with a setpoint at a limit only
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        ch.apply_set_setpoints(building, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                               air_speed=0.1, output_frequencies=['hourly'])
    reader = SetComfort(metric='hours at setpoint limit')
    reader.setup(building)
    assert {key: sorted(names) for key, names in reader.zone_outputs.items()} == {
        'limit': ['SETsaturated_Block1_Zone1', 'SETsaturated_Block1_Zone2']}
    for metric in METRICS[:-1]:
        with pytest.raises(ValueError, match='no zones with the output (HoursInCausalBand|TSV_causal)_<zone> of '
                                             'comfort standard 24'):
            SetComfort(metric=metric).setup(building)
    # Comfort standard 24 (here, with the fallback of the EMS) has them all
    building = _accis_model(tmp_path / 'sun2026')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        ch.apply_sun2026_setpoints(building, ems_fallback=True, output_frequencies=['hourly'])
    before = len(building.idfobjects['Output:Variable'])
    outputs = {'band': 'HoursInCausalBand', 'tsv': 'TSV_causal', 'limit': 'SETsaturated', 'occupied': 'Occupied Hours'}
    for metric in METRICS:
        reader = SetComfort(metric=metric)
        reader.setup(building)
        assert {key: sorted(names) for key, names in reader.zone_outputs.items()} == {
            key: [f'{outputs[key]}_{zone}' for zone in ZONES] for key in SetComfort.METRICS[metric]}
        # The run period of the sample model is a year that is not a leap year, without its design days
        assert (reader.sizing_rows, reader.run_period_rows, reader.skipped_rows) == (0, 8760, (0,))
    # The setup added to the model the outputs that the readers read, each one once
    added = [(o.Key_Value, o.Variable_Name, o.Reporting_Frequency)
             for o in building.idfobjects['Output:Variable']][before:]
    assert sorted(added) == sorted(('EMS', f'{output}_{zone}', 'Hourly') for zone in ZONES
                                   for output in ('HoursInCausalBand', 'Occupied Hours', 'TSV_causal', 'SETsaturated'))
    # A zone that the model has not, and a zone as in the names of the outputs of the model, whatever its case
    with pytest.raises(ValueError, match=r"no output TSV_causal_Block1_Zone3 of comfort standard 24 .*; its zones with "
                                         r"that output are \['Block1_Zone1', 'Block1_Zone2'\]"):
        SetComfort('Block1_Zone3', 'mean causal TSV').setup(building)
    reader = SetComfort('block1_zone2', 'mean causal TSV', 'timestep')
    reader.setup(building)
    assert reader.variable_name == 'TSV_causal_Block1_Zone2'
    assert reader.zone_outputs == {'tsv': ['TSV_causal_Block1_Zone2'], 'occupied': ['Occupied Hours_Block1_Zone2']}
    timesteps = int(building.idfobjects['Timestep'][0].Number_of_Timesteps_per_Hour)
    assert (reader.sizing_rows, reader.run_period_rows) == (0, 8760 * timesteps)
    assert ('EMS', 'TSV_causal_Block1_Zone2', 'Timestep') in {
        (o.Key_Value, o.Variable_Name, o.Reporting_Frequency) for o in building.idfobjects['Output:Variable']}
    # The rows of the design days, which come first, and those of the days 29 February that EnergyPlus may skip
    building.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'Yes'
    design_days = len(building.idfobjects['SizingPeriod:DesignDay'])
    run_period = building.idfobjects['RunPeriod'][0]
    run_period.Begin_Year, run_period.End_Year = 2004, 2004
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 2, 23
    run_period.End_Month, run_period.End_Day_of_Month = 3, 7
    for frequency, rows in (('Hourly', 24), ('Timestep', 24 * timesteps)):
        reader = SetComfort(frequency=frequency)
        reader.setup(building)
        assert design_days > 0
        assert (reader.sizing_rows, reader.run_period_rows, reader.skipped_rows) == (design_days * rows, 14 * rows,
                                                                                    (0, rows))
    # One run period
    building.copyidfobject(run_period)
    with pytest.raises(ValueError, match='SetComfort needs a model that simulates one run period .* not 2'):
        SetComfort().setup(building)
    building.removeidfobject(building.idfobjects['RunPeriod'][1])
    building.idfobjects['SimulationControl'][0].Run_Simulation_for_Weather_File_Run_Periods = 'No'
    with pytest.raises(ValueError, match='not 0'):
        SetComfort().setup(building)


# EnergyPlus ---------------------------------------------------------------------------------------------------------

@needs_energyplus
def test_set_comfort_in_an_evaluation_of_besos(tmp_path):
    # The objectives and the constraints of an evaluation of besos against the hourly outputs of the evaluation: a week
    # of July of comfort standard 24 with the fallback of the EMS (EnergyPlus alone), with the design days, whose rows
    # come first in the outputs
    _pythermalcomfort()
    from besos.evaluator import EvaluatorEP
    from besos.objectives import MeterReader, read_eso
    from besos.problem import EPProblem

    building = _accis_model(tmp_path / 'model', days=7, first_day=12)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        # The heating setpoint of the band (a SET of 19.1 °C) is below 22 °C in July, so it is at the lower limit of
        # this range in every timestep
        ch.apply_sun2026_setpoints(building, ems_fallback=True, output_frequencies=['hourly'],
                                   temperature_range=(22.0, 40.0))
    building.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'Yes'
    design_days = len(building.idfobjects['SizingPeriod:DesignDay'])
    # The outdoor units of the VRF systems with a rated cooling capacity of 1.5 kW (autosized, they have more than
    # 10 kW), too small for the afternoons of July: the SET of the zones goes above the band
    for unit in building.idfobjects['AirConditioner:VariableRefrigerantFlow']:
        unit.Gross_Rated_Total_Cooling_Capacity = 1500
    readers = [SetComfort(zone, metric) for zone in ('Building', 'Block1_Zone1', 'block1_zone2') for metric in METRICS]
    problem = EPProblem(inputs=[], outputs=[MeterReader('Electricity:Facility')] + readers[:7],
                        constraints=readers[7:], constraint_bounds=['<=0'] * len(readers[7:]))
    evaluator = EvaluatorEP(problem=problem, building=building, epw=str(EPW), out_dir=str(tmp_path / 'out'))
    assert {(reader.sizing_rows, reader.run_period_rows, reader.skipped_rows) for reader in readers} == {
        (design_days * 24, 7 * 24, (0,))}
    *values, out_dir = evaluator.eval_single([], keep_dirs=True)
    results = read_eso(out_dir)
    hours = 7 * 24
    assert design_days > 0
    assert len(results[('EMS,Occupied Hours_Block1_Zone1', 'Hourly')].data) == hours + design_days * 24

    def hourly(output, zones, rows=slice(-hours, None)):
        return np.array([results[(f'EMS,{output}_{zone}', 'Hourly')].data['Value'].to_numpy()[rows] for zone in zones])

    found = {}
    for reader, value in zip(readers, values[1:]):
        zones = ZONES if reader.zone == 'Building' else [ZONES[int(reader.zone[-1]) - 1]]
        occupied, band, tsv, limit = (hourly(output, zones) for output in ('Occupied Hours', 'HoursInCausalBand',
                                                                           'TSV_causal', 'SETsaturated'))
        expected = {'hours in causal band': band.sum(), 'hours outside causal band': occupied.sum() - band.sum(),
                    'percentage in causal band': 100 * band.sum() / occupied.sum(),
                    'percentage outside causal band': 100 * (1 - band.sum() / occupied.sum()),
                    'mean causal TSV': (tsv * occupied).sum() / occupied.sum(),
                    'mean absolute causal TSV': (np.abs(tsv) * occupied).sum() / occupied.sum(),
                    'hours at setpoint limit': limit.sum()}[reader.metric]
        assert value == pytest.approx(expected, rel=1e-12, abs=1e-12), reader.name
        assert reader(results) == value
        # In each row, the hours within the band are occupied hours
        assert (band <= occupied + 1e-12).all()
        found[(reader.zone, reader.metric)] = value
    reader_zones = ('Block1_Zone1', 'block1_zone2')
    building_values = {metric: found[('Building', metric)] for metric in METRICS}
    zone_values = {metric: [found[(zone, metric)] for zone in reader_zones] for metric in METRICS}
    # The occupants of the sample model: 12 h on each of the five working days, in each zone
    occupied_hours = building_values['hours in causal band'] + building_values['hours outside causal band']
    assert occupied_hours == pytest.approx(2 * 60.0)
    # The hours of the building are those of its zones; its percentages and its means, those of the occupied hours
    # of both (the two zones have the same occupied hours, so they are the means of theirs)
    for metric in ('hours in causal band', 'hours outside causal band', 'hours at setpoint limit'):
        assert building_values[metric] == pytest.approx(sum(zone_values[metric]))
    for metric in ('percentage in causal band', 'percentage outside causal band', 'mean causal TSV'):
        assert building_values[metric] == pytest.approx(sum(zone_values[metric]) / 2)
    # With the undersized VRF systems, the zones are above the band (a causal TSV above 0.5) in most of their occupied
    # hours, and the heating setpoint is at the limit of the range all the time, but for the first timestep
    assert 30 < building_values['hours outside causal band'] < occupied_hours
    assert building_values['mean causal TSV'] == building_values['mean absolute causal TSV'] > 0.5
    assert building_values['hours at setpoint limit'] == pytest.approx(2 * (hours - 1 / 6))
    # The reducers of the outputs of each zone take all the rows, those of the design days too (36 occupied hours of
    # each zone in them, here)
    for zone, reader_zone, in_band, limit in zip(ZONES, reader_zones, zone_values['hours in causal band'],
                                                 zone_values['hours at setpoint limit']):
        design_band = hourly('HoursInCausalBand', [zone], slice(0, -hours)).sum()
        design_limit = hourly('SETsaturated', [zone], slice(0, -hours)).sum()
        assert hourly('Occupied Hours', [zone], slice(0, -hours)).sum() == pytest.approx(36.0)
        assert hours_in_causal_band(results[(f'EMS,HoursInCausalBand_{zone}', 'Hourly')]) == pytest.approx(
            in_band + design_band)
        assert hours_at_setpoint_limit(results[(f'EMS,SETsaturated_{zone}', 'Hourly')]) == pytest.approx(
            limit + design_limit)
        assert design_limit > 0
        tsv = results[(f'EMS,TSV_causal_{zone}', 'Hourly')]
        assert mean_causal_tsv(tsv) == pytest.approx(tsv.data['Value'].mean())
        # The mean of all the hours is not that of the occupied ones
        assert abs(mean_causal_tsv(tsv) - found[(reader_zone, 'mean causal TSV')]) > 0.01
        with pytest.raises(ValueError, match='hours_in_causal_band reads the outputs'):
            hours_in_causal_band(tsv)


def _meters(simulation, meters=('Cooling:Electricity',)):
    simulation.set_output_meters_to_idf(output_meters=list(meters), validate=False)
    return pd.DataFrame({'key_name': list(meters), 'frequency': ['Hourly'] * len(meters)})


@needs_energyplus
def test_the_reducers_of_the_comfort_of_the_set_in_a_parametric_simulation(tmp_path, monkeypatch):
    # The reducers of the outputs of each zone in the simulations of run_parametric_simulation (comfort standard 24
    # with the fallback of the EMS, which EnergyPlus alone simulates), against the CSV file of each simulation
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=2)
    simulation = _simulation([building], 'sun2026 setpoints', setpoints_arguments={'ems_fallback': True})
    outputs = {'HoursInCausalBand': hours_in_causal_band, 'TSV_causal': mean_causal_tsv,
               'SETsaturated': hours_at_setpoint_limit}
    variables = pd.DataFrame([{'key_value': 'EMS', 'variable_name': f'{output}_{zone}', 'frequency': 'Hourly',
                               'func': reducer, 'name': f'{output}_{zone}'}
                              for output, reducer in outputs.items() for zone in ZONES])
    # The occupied hours, with readers given as objects, which follow those of the data frames
    from besos.objectives import VariableReader

    occupied = [VariableReader(key_value='EMS', variable_name=f'Occupied Hours_{zone}', frequency='Hourly',
                               func=sum_results, name=f'Occupied Hours_{zone}') for zone in ZONES]
    simulation.set_output_readers(df_output_meter=_meters(simulation), df_output_variable=variables,
                                  readers=occupied)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation.set_parameters(accis_params_dict={'tsv_limit': [0.5, 1.0]})
    simulation.set_problem()
    simulation.sampling_full_set()
    results = simulation.run_parametric_simulation(out_dir=str(tmp_path / 'results'), processes=1, keep_dirs=True,
                                                   keep_input=True)
    assert results['tsv_limit'].tolist() == [0.5, 1.0]
    names = [name for name in results.columns if name.startswith((*outputs, 'Occupied Hours'))]
    assert names == variables['name'].tolist() + [reader.name for reader in occupied]
    for _, row in results.iterrows():
        csv = pd.read_csv(Path(row['output_dir']) / 'eplusout.csv')
        for zone in ZONES:
            [band] = [column for column in csv.columns if column.startswith(f'EMS:HoursInCausalBand_{zone} [')]
            [tsv] = [column for column in csv.columns if column.startswith(f'EMS:TSV_causal_{zone} [')]
            [limit] = [column for column in csv.columns if column.startswith(f'EMS:SETsaturated_{zone} [')]
            assert row[f'HoursInCausalBand_{zone}'] == pytest.approx(csv[band].sum(), abs=1e-9)
            assert row[f'TSV_causal_{zone}'] == pytest.approx(csv[tsv].mean(), abs=1e-9)
            assert row[f'SETsaturated_{zone}'] == pytest.approx(csv[limit].sum(), abs=1e-9) == 0
            # Two working days of July of 12 occupied hours, most of them within the band: a zone can pass a limit of
            # the band in the timesteps in which it arrives at a setpoint, which is that limit, and in the hottest
            # hours, those for which the VRF systems are sized (by 0.024 at most)
            assert row[f'Occupied Hours_{zone}'] == pytest.approx(24.0, abs=1e-9)
            assert 16.0 < row[f'HoursInCausalBand_{zone}'] <= 24.0
            [occupied_hours] = [name for name in csv.columns if name.startswith(f'EMS:Occupied Hours_{zone} [')]
            assert csv.loc[csv[occupied_hours] > 0, tsv].max() < row['tsv_limit'] + 0.03
    # The wider band (a cooling setpoint of a higher SET) has a higher causal TSV, and needs less energy (measured on
    # 2026-12-12 with EnergyPlus 25.1: a mean causal TSV of the two days of 0.31 and 0.32 with the band of 0.5, and of
    # 0.53 and 0.55 with that of 1.0)
    narrow, wide = results.to_dict('records')
    assert all(wide[f'TSV_causal_{zone}'] > narrow[f'TSV_causal_{zone}'] + 0.1 for zone in ZONES)
    assert 0 < wide['Cooling:Electricity'] < 0.9 * narrow['Cooling:Electricity']
    # A reader of several outputs is for the optimisations: these simulations stop before simulating
    simulation.set_output_readers(df_output_meter=_meters(simulation), readers=[SetComfort()])
    simulation.set_problem()
    with pytest.raises(ValueError, match='the simulations of run_parametric_simulation cannot read a SetComfort'):
        simulation.run_parametric_simulation(out_dir=str(tmp_path / 'other'), processes=1)


def _optimise(simulation, objectives, constraints, bounds, reported, out_dir):
    simulation.set_output_readers(df_output_meter=_meters(simulation), readers=objectives)
    simulation.set_problem(minimize_outputs=[True] * (1 + len(objectives)), constraints=constraints,
                           constraint_bounds=bounds, add_outputs=reported)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return simulation.run_optimisation(out_dir=str(out_dir), algorithm='NSGAII', evaluations=2,
                                           population_size=2, processes=1)


def _check_optimisation(simulation, results, objectives, constraints, reported, days):
    readers = objectives + constraints + reported
    assert len(results) == 2 and 'pareto-optimal' in results.columns
    values = {reader.name: results[reader.name].to_numpy(dtype=float) for reader in readers}
    assert all(np.isfinite(value).all() for value in values.values())
    # The occupied hours of the building (12 h on each working day, in each of its two zones) are those within the
    # band and those out of it, and the percentage is that of the hours within it
    occupied = values['Hours in causal band_Building'] + values['Hours outside causal band_Building']
    np.testing.assert_allclose(occupied, 2 * 12.0 * days, rtol=1e-12)
    np.testing.assert_allclose(values['Percentage in causal band_Building'],
                               100 * values['Hours in causal band_Building'] / occupied, rtol=1e-12)
    # The evaluator set up its own copies of the readers with its model; those of the problem keep no state
    [evaluator] = [value for value in simulation.evaluators.values() if value is not None]
    copies = [reader for reader in (list(evaluator.problem.outputs) + list(evaluator.problem.constraints)
                                    + list(evaluator.problem.add_outputs)) if isinstance(reader, SetComfort)]
    assert [copy.name for copy in copies] == [reader.name for reader in readers]
    assert [copy.run_period_rows for copy in copies] == [24 * days] * len(readers)
    assert all(reader.run_period_rows is None for reader in readers)
    return values


@needs_energyplus
def test_set_comfort_as_an_objective_and_a_constraint_of_an_optimisation(tmp_path, monkeypatch):
    # The reader as an objective, a constraint and an add_output of an OptimisationSimulation of accim (its evaluator
    # of besos, the model with its outputs, and the Pareto status with the constraint), with comfort standard 24 and
    # the fallback of the EMS, which EnergyPlus alone simulates
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=2)
    optimisation = _simulation([building], 'sun2026 setpoints', cls=OptimisationSimulation,
                               setpoints_arguments={'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True})
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        optimisation.set_parameters(accis_params_dict={'set_offset': (1.0, 4.0)})
    objectives = [SetComfort(metric='hours outside causal band')]
    constraints = [SetComfort(metric='percentage in causal band')]
    reported = [SetComfort(metric='hours in causal band'), SetComfort('Block1_Zone1', 'mean causal TSV'),
                SetComfort(metric='hours at setpoint limit')]
    results = _optimise(optimisation, objectives, constraints, ['>=50'], reported, tmp_path / 'optim')
    values = _check_optimisation(optimisation, results, objectives, constraints, reported, days=2)
    assert results['Cooling:Electricity'].gt(0).all()
    # The cooling setpoint is a SET of 24.6 to 27.6 °C (a causal TSV of 0.1 to 0.4): within the band
    assert (values['Mean causal TSV_Block1_Zone1'] > 0).all() and (values['Mean causal TSV_Block1_Zone1'] < 0.5).all()
    assert (values['Percentage in causal band_Building'] > 50).all()
    assert (values['Hours at setpoint limit_Building'] == 0).all()


@needs_energyplus_api
def test_set_comfort_with_the_outputs_of_the_hook_in_an_optimisation(tmp_path, monkeypatch, capfd):
    # The same with the hook of comfort standard 24, which sets the outputs in each timestep of the simulations with
    # the Python API of EnergyPlus (each one in its own process), and the reducers of the outputs of each zone
    _pythermalcomfort()
    from besos.objectives import VariableReader

    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=1)
    optimisation = _simulation([building], 'sun2026 setpoints', cls=OptimisationSimulation)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        optimisation.set_parameters(accis_params_dict={'tsv_limit': [0.5, 1.0]})
    objectives = [SetComfort(metric='hours outside causal band')]
    constraints = [SetComfort(metric='percentage in causal band')]
    zone_readers = [VariableReader(key_value='EMS', variable_name=f'{output}_{zone}', frequency='Hourly',
                                   func=reducer, name=f'{output}_{zone}')
                    for output, reducer in (('HoursInCausalBand', hours_in_causal_band),
                                            ('SETsaturated', hours_at_setpoint_limit)) for zone in ZONES]
    reported = [SetComfort(metric='hours in causal band'), SetComfort(metric='mean causal TSV'),
                SetComfort(metric='hours at setpoint limit')]
    results = _optimise(optimisation, objectives, constraints, ['>=50'], reported + zone_readers,
                        tmp_path / 'optim')
    assert 'Running EnergyPlus with its Python API and the setpoints hook of the model' in capfd.readouterr().out
    values = _check_optimisation(optimisation, results, objectives, constraints, reported, days=1)
    # The hours of the building are those of the reducers of its zones (the model simulates no design days)
    for metric, output in (('Hours in causal band', 'HoursInCausalBand'), ('Hours at setpoint limit', 'SETsaturated')):
        np.testing.assert_allclose(values[f'{metric}_Building'],
                                   sum(results[f'{output}_{zone}'].to_numpy(dtype=float) for zone in ZONES),
                                   rtol=1e-12, atol=1e-12)
    # The hook holds the SET of the zones at the upper limit of the band in the afternoon, within the tolerance of
    # the setpoints: a warm sensation on average, within the widest band
    assert (values['Mean causal TSV_Building'] > 0).all() and (values['Mean causal TSV_Building'] < 1.0).all()
    assert (values['Hours at setpoint limit_Building'] == 0).all()
