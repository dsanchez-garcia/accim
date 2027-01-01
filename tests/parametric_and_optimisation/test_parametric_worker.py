"""Tests for the worker that runs each evaluation of run_parametric_simulation.

The real worker is called with a fake BESOS evaluator (no EnergyPlus run) that follows
the BESOS contract: it returns the objectives, followed by the simulation folder when
keep_dirs=True, and records the add_outputs in problem.add_outputs_list only when that
list exists.
"""
import copy
import os

import pandas as pd
import pytest

import accim.parametric_and_optimisation.main as main_module

ADD_OUTPUT_NAMES = ['Heating:Electricity', 'Cooling:Electricity']


WRITTEN_VALUES = []


def _write_roof_thickness(building, value):
    WRITTEN_VALUES.append(('roof thickness', value))


class _FakeEvaluatorEP:
    created = []

    def __init__(self, problem, building, epw, out_dir=None, **kwargs):
        self.problem = problem
        self.building = building
        self.out_dir = out_dir
        self.wrapper_existed = None
        if out_dir is not None:
            wrapper = os.path.join(str(out_dir), 'BESOS_Output')
            self.wrapper_existed = os.path.isdir(wrapper)
            # Same check as BESOS: os.makedirs raises if another worker created the folder
            # between the check and the call.
            if not os.path.exists(wrapper):
                os.makedirs(wrapper)
        _FakeEvaluatorEP.created.append(self)

    def __call__(self, values, keep_dirs=False):
        # Like BESOS, each parameter of the problem writes its value into the building.
        for parameter, value in zip(self.problem.parameters, values):
            parameter.selector.set(self.building, value)
        if self.problem.add_outputs_list is not None:
            self.problem.add_outputs_list.append(list(values) + [11.0, 22.0])
        result = (5.0,)
        if keep_dirs:
            sim_dir = os.path.join(str(self.out_dir), 'BESOS_Output', 'RUN1')
            os.makedirs(sim_dir, exist_ok=True)
            result = result + (sim_dir,)
        return result


@pytest.fixture
def fake_besos(monkeypatch):
    import besos.evaluator
    import accim.utils

    _FakeEvaluatorEP.created = []
    monkeypatch.setattr(besos.evaluator, 'EvaluatorEP', _FakeEvaluatorEP)
    # (a model in the JSON format, which the readers of besos also prepare)
    monkeypatch.setattr(accim.utils, 'get_building', lambda path: {'Output:Meter': {}, 'Output:Variable': {}})
    monkeypatch.setattr(main_module, '_ensure_run_energyplus_copies_in_idf', lambda: None)
    return _FakeEvaluatorEP


def _run_worker(out_dir, keep_dirs, with_add_outputs=False):
    meter = {'kind': 'meter', 'key_name': 'Electricity:HVAC', 'frequency': 'Hourly', 'output_name': 'energy'}
    add_specs = [
        {'kind': 'meter', 'key_name': name, 'frequency': 'Hourly', 'output_name': name}
        for name in ADD_OUTPUT_NAMES
    ] if with_add_outputs else []
    return main_module._run_single_evaluation_worker(
        'model.idf',
        'weather.epw',
        'weather',
        'model',
        str(out_dir),
        ['x'],
        ['energy'],
        [meter],
        add_specs,
        list(ADD_OUTPUT_NAMES) if with_add_outputs else [],
        {'x': 1.0},
        keep_dirs,
        True,
        None,
        'keep',
    )


def test_worker_without_keep_dirs_lets_besos_use_a_temporary_folder(fake_besos, tmp_path):
    out_dir = tmp_path / 'results'
    result = _run_worker(out_dir, keep_dirs=False)

    evaluator = fake_besos.created[-1]
    assert evaluator.out_dir is None
    assert not (out_dir / 'BESOS_Output').exists()
    assert result['energy'] == 5.0
    assert 'output_dir' not in result
    assert result['epw'] == 'weather'
    assert result['x'] == 1.0


def test_worker_with_keep_dirs_creates_the_besos_folder_before_the_evaluator(fake_besos, tmp_path):
    out_dir = tmp_path / 'results'
    result = _run_worker(out_dir, keep_dirs=True)

    evaluator = fake_besos.created[-1]
    assert evaluator.out_dir == str(out_dir)
    assert evaluator.wrapper_existed is True
    assert result['output_dir'] == os.path.join(str(out_dir), 'BESOS_Output', 'RUN1')


def test_worker_tolerates_a_besos_folder_created_by_another_worker(fake_besos, tmp_path):
    out_dir = tmp_path / 'results'
    (out_dir / 'BESOS_Output').mkdir(parents=True)

    result = _run_worker(out_dir, keep_dirs=True)

    assert result['energy'] == 5.0
    assert result['output_dir'] == os.path.join(str(out_dir), 'BESOS_Output', 'RUN1')


@pytest.mark.parametrize('keep_dirs', [False, True])
def test_worker_reads_the_add_outputs_recorded_by_besos(fake_besos, tmp_path, keep_dirs):
    out_dir = tmp_path / 'results'
    result = _run_worker(out_dir, keep_dirs=keep_dirs, with_add_outputs=True)

    assert result['energy'] == 5.0
    assert result['Heating:Electricity'] == 11.0
    assert result['Cooling:Electricity'] == 22.0
    if keep_dirs:
        assert result['output_dir'] == os.path.join(str(out_dir), 'BESOS_Output', 'RUN1')
    else:
        assert 'output_dir' not in result


def test_worker_without_add_outputs_reports_none(fake_besos, tmp_path):
    result = _run_worker(tmp_path / 'results', keep_dirs=True)

    assert not any(name in result for name in ADD_OUTPUT_NAMES)
    assert not pd.isna(result['output_dir'])


def test_worker_applies_the_additional_parameters_and_the_accim_ones(fake_besos, tmp_path, monkeypatch):
    from besos.parameters import GenericSelector, Parameter, RangeParameter

    accim_values = []
    monkeypatch.setitem(
        main_module.params_dicts.all_params,
        'custom_slope',
        lambda building, value: accim_values.append(('custom_slope', value)),
    )
    WRITTEN_VALUES.clear()
    roof = Parameter(
        selector=GenericSelector(set=_write_roof_thickness),
        value_descriptors=RangeParameter(min_val=0.02, max_val=0.2, name='roof_thickness'),
    )

    result = main_module._run_single_evaluation_worker(
        'model.idf', 'weather.epw', 'weather', 'model', str(tmp_path / 'results'),
        ['custom_slope', 'roof_thickness'], ['energy'],
        [{'kind': 'meter', 'key_name': 'Electricity:HVAC', 'frequency': 'Hourly', 'output_name': 'energy'}],
        [], [], {'custom_slope': 0.4, 'roof_thickness': 0.12}, False, True, None, 'keep',
        additional_params=[roof],
    )

    assert accim_values == [('custom_slope', 0.4)]
    assert WRITTEN_VALUES == [('roof thickness', 0.12)]
    parameters = fake_besos.created[-1].problem.parameters
    assert parameters[1] is roof
    assert not parameters[0].selector
    assert result['roof_thickness'] == 0.12


def test_worker_ignores_parameters_without_selector_as_before(fake_besos, tmp_path):
    WRITTEN_VALUES.clear()
    result = _run_worker(tmp_path / 'results', keep_dirs=False)

    assert WRITTEN_VALUES == []
    assert result['energy'] == 5.0


def test_the_copy_of_a_model_looks_for_no_method_among_the_fields_of_its_objects(monkeypatch):
    # BESOS copies the model for each simulation with copy.deepcopy, which asks each object for its __deepcopy__. eppy
    # looked for it among the names of all the fields of the class, 10,001 in Schedule:Compact: 4.3 s for each copy of
    # the sample model with the ACCIS (measured on 2027-01-01 with eppy 0.6.7)
    extensible_fields = pytest.importorskip('eppy.ext_field_functions')
    from eppy.bunch_subclass import EpBunch

    idd = [{'extensible:1': ['']}, {'field': ['Name']}, {'field': ['Schedule Type Limits Name']},
           {'field': ['Field 1'], 'begin-extensible': ['']}, {'field': ['Field 2']}]
    schedule = EpBunch(['SCHEDULE:COMPACT', 'On', 'Any Number', 'Through: 12/31'],
                       ['key', 'Name', 'Schedule_Type_Limits_Name', 'Field_1', 'Field_2'], idd)
    asked = []
    original = extensible_fields.islegalextensiblefield
    monkeypatch.setattr(extensible_fields, 'islegalextensiblefield',
                        lambda objidd, name: asked.append(name) or original(objidd, name))

    copied = copy.deepcopy(schedule)

    assert asked == []
    copied.Field_1 = 'Through: 6/30'
    assert (type(copied), copied.Name, copied.Field_2) == (EpBunch, 'On', '')
    assert schedule.obj == ['SCHEDULE:COMPACT', 'On', 'Any Number', 'Through: 12/31']
    # The fields that an object does not have yet are found as before
    assert schedule.Field_9 == '' and asked == ['Field_9']
