"""The input IDFs that :class:`accim.sim.accis.AddAccis` leaves out, and those with which it stops (since 2026-12-29).

Until that day, an input IDF without occupants stopped the call, and the others of the folder had no output IDFs; so did
one of another EnergyPlus version, one that eppy does not read, or one with a zone whose name the EMS does not take.
They are left out with a warning that says why, as those with the setpoints based on the PMV, and AddAccis stops only if
no input IDF is left. What an argument of the call asks and one of the models cannot have is still an error.

The first tests need no IDD, so they also run in the workflow of GitHub."""
import builtins
import re
import warnings
from types import SimpleNamespace

import pytest

from accim.sim import accis

from .test_comfort_hooks import SAMPLE_IDF, needs_idd

ARGUMENTS = dict(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='simplified',
                 output_frequencies=['hourly'], keep_existing_outputs=False, setpoint_type='temperature',
                 comfort_standard=[1], category=[2], comfort_mode=[3], verbose=False)
LEFT_OUT = 'No output IDFs are generated from it.'
WITHOUT_PEOPLE = 'The model has no People objects or People:Instance objects'


def _add(folder, monkeypatch, **given):
    """AddAccis on the IDFs of a folder: the object, the names of the output IDFs and the warnings of accim about the
    input IDFs that it leaves out."""
    monkeypatch.chdir(folder)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        job = accis.AddAccis(**{**ARGUMENTS, 'confirm': True, **given})
    messages = [str(warning.message) for warning in caught]
    return job, sorted(path.name for path in folder.glob('*[[]*.idf')), [m for m in messages if LEFT_OUT in m]


# ----------------------------------------------------------------------------------------------------------
# Without an IDD: no input IDF is left
# ----------------------------------------------------------------------------------------------------------

class _WithoutPeople:
    """What AddAccis reads of a model of eppy before its occupants."""

    idd_version = (25, 1, 0)
    iddname = 'Energy+.idd'

    def __init__(self):
        self.idfobjects = _NoObjects()


class _NoObjects(dict):
    def __missing__(self, key):
        return []


def _stand_ins(folder, monkeypatch, **models):
    """Input IDFs (empty files) whose reading gives a stand-in model without occupants, or raises an error."""
    for name in models:
        (folder / f'{name}.idf').write_text('')
    monkeypatch.setattr(accis, 'check_pmv_setpoints', lambda *args: None)

    def load_idf(path, energyplus_version='auto'):
        model = models[str(path)[:-len('.idf')]]
        if isinstance(model, Exception):
            raise model
        return model

    monkeypatch.setattr(accis, 'load_idf', load_idf)


def test_the_only_input_idf_stops_with_its_error_and_without_a_warning(tmp_path, monkeypatch):
    _stand_ins(tmp_path, monkeypatch, Model=_WithoutPeople())
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        monkeypatch.chdir(tmp_path)
        with pytest.raises(ValueError, match=f'^{WITHOUT_PEOPLE}.*so the model Model needs at least one'):
            accis.AddAccis(**ARGUMENTS)
    _stand_ins(tmp_path, monkeypatch, Model=FileNotFoundError('EnergyPlus 9.3 was not found.'))
    with pytest.raises(FileNotFoundError, match=r'^EnergyPlus 9\.3 was not found\.$'):
        accis.AddAccis(**ARGUMENTS)


def test_addaccis_stops_with_the_reasons_if_no_input_idf_is_left(tmp_path, monkeypatch):
    _stand_ins(tmp_path, monkeypatch, a=_WithoutPeople(), b=RuntimeError('ExpandObjects could not expand b'),
               c=TypeError('unsupported operand'), d=_WithoutPeople())
    monkeypatch.setattr(builtins, 'input', lambda question='': pytest.fail(f'Unexpected question: {question}'))
    monkeypatch.chdir(tmp_path)
    with pytest.warns(UserWarning) as caught, pytest.raises(ValueError) as raised:
        # (without the arguments of the output IDFs, which it would ask)
        accis.AddAccis(**{**ARGUMENTS, 'comfort_standard': None})
    first, *lines = str(raised.value).split('\n')
    assert first == 'accim cannot take any of the input IDFs, so there are no output IDFs:'
    assert [line.split(':')[0] for line in lines] == ['a', 'b', 'c', 'd']
    assert lines[0].startswith(f'a: {WITHOUT_PEOPLE}')
    # The messages end with a period, and the errors that are not of accim have their type
    assert lines[1:3] == ['b: ExpandObjects could not expand b.', 'c: TypeError: unsupported operand.']
    assert [str(warning.message) for warning in caught] == [f'{line} {LEFT_OUT}' for line in lines]


def test_an_input_idf_that_is_not_there_is_an_error(tmp_path, monkeypatch):
    # A name of idfs that is wrong is not a model that accim cannot take
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'b.idf').write_text('Version, 25.1;')
    with pytest.raises(FileNotFoundError, match='a.idf'):
        accis.AddAccis(idfs=['a.idf', 'b.idf'], **ARGUMENTS)


# ----------------------------------------------------------------------------------------------------------
# With the sample model
# ----------------------------------------------------------------------------------------------------------

def _without(text, object_type):
    """The text of a model without the objects of a type."""
    text, number = re.subn(rf'(?mi)^[ \t]*{object_type}[ \t]*,[^;]*;', '', text)
    assert number, object_type
    return text


def _bad_models(sample):
    """The models that accim cannot read or take, and the beginning of the reason."""
    zone = ('Block1:Zone1', '1stBlock:Zone1')
    return {
        'without_people': (_without(sample, 'People'), WITHOUT_PEOPLE),
        'without_version': (_without(sample, 'Version'), 'The EnergyPlus version of without_version.idf could not be'),
        'old_version': (re.sub(r'(?i)(Version,\s*)25\.1', r'\g<1>8.9', sample), 'EnergyPlus 8.9 is not supported.'),
        'other_version': (re.sub(r'(?i)(Version,\s*)25\.1', r'\g<1>9.4', sample),
                          'eppy is already using the IDD'),
        'zone_name': (sample.replace(*zone),
                      'The EMS names of some occupied zones of the model zone_name do not begin'),
        'misread': (sample + 'Zone, Block1\x85Zone9;\n', 'misread.idf has 1 line(s) that eppy'),
        'too_many_fields': (sample + f'Timestep{", 6" * 9};\n', 'TypeError: '),
    }


@needs_idd
def test_the_input_idfs_that_accim_cannot_take_do_not_stop_the_others(tmp_path, monkeypatch, capsys):
    sample = SAMPLE_IDF.read_bytes().decode('latin-1')
    bad = _bad_models(sample)
    # The good one is not the first one, nor the last one
    for name, text in {'model': sample, **{name: text for name, (text, _) in bad.items()}}.items():
        (tmp_path / f'{name}.idf').write_bytes(text.encode('latin-1'))
    # (the IDD of the session is that of 25.1)
    accis.load_idf(tmp_path / 'model.idf')

    job, outputs, messages = _add(tmp_path, monkeypatch, verbose=True)

    assert len(outputs) == 1 and outputs[0].startswith('model[CS_INT EN16798[')
    assert list(job.output_idfs) == outputs
    names = sorted(bad)
    assert [message.split(':')[0] for message in messages] == names
    for name, message in zip(names, messages):
        assert message.startswith(f'{name}: {bad[name][1]}') and message.endswith(f' {LEFT_OUT}'), message
    # What it prints names them, and what it keeps of the models is that of the others
    printed = capsys.readouterr().out
    assert 'no output IDFs will be generated from them:\n' + '\n'.join(names) + '\n' in printed
    assert list(job.occupied_zones) == ['model'] and job.results_size['idf'].tolist() == ['model']


@needs_idd
def test_what_the_call_asks_and_a_model_cannot_have_is_an_error_that_names_it(tmp_path, monkeypatch):
    sample = SAMPLE_IDF.read_bytes().decode('latin-1')
    for name, text in {'a_model': sample, 'b_model': sample.replace('Block1:Zone1', 'Building'),
                       'c_model': _without(sample, 'People')}.items():
        (tmp_path / f'{name}.idf').write_bytes(text.encode('latin-1'))
    # A schedule that a model has not
    with pytest.raises(ValueError, match="'My schedule' is not a schedule of the model a_model"):
        _add(tmp_path, monkeypatch, script_type='ex_ac', existing_hvac_availability_schedule='My schedule')
    # The outputs of the building of the long-term discomfort, with a zone of that name: its message had no name
    with pytest.raises(ValueError, match='^b_model: A zone of the model is named Building in the EMS objects'):
        _add(tmp_path, monkeypatch, idfs=['a_model.idf', 'b_model.idf'], report_long_term_discomfort=True)
    # The zones of zone_arguments that only a model that is left out has
    with pytest.raises(ValueError, match=r"^The zones \['Block1:Zone3'\] of zone_arguments are not occupied zones of "
                                         r"the input IDFs\. .* \(without those of \['c_model'\], which are left "
                                         r"out\)\.$"):
        _add(tmp_path, monkeypatch, idfs=['a_model.idf', 'c_model.idf'],
             zone_arguments={'Block1:Zone3': dict(comfort_standard=2, category=80, comfort_mode=3)})
    assert not list(tmp_path.glob('*[[]*.idf'))


@needs_idd
def test_the_reasons_that_did_not_stop_addaccis_alone_still_do_not(tmp_path, monkeypatch):
    # An output IDF of accim (renamed) with another script type: AddAccis goes on without any output IDF
    from accim.sim.accis import add_accis_to_idf, load_idf

    model = load_idf(SAMPLE_IDF)
    names = ('script_type', 'supply_air_temp_input_method', 'output_type', 'output_frequencies',
             'keep_existing_outputs', 'setpoint_type', 'verbose')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(model, **{name: ARGUMENTS[name] for name in names})
    with accis.units_from_table():
        model.saveas(str(tmp_path / 'accis.idf'))

    job, outputs, [message] = _add(tmp_path, monkeypatch, script_type='vrf_mm', hvac_mode=[2], ventilation_control=[0])
    assert message.startswith('accis: The model already has the ACCIS of full air-conditioning')
    assert not outputs and not list(job.output_idfs)
    # With another one that did stop it, it stops, with the two reasons
    (tmp_path / 'without_people.idf').write_bytes(
        _without(SAMPLE_IDF.read_bytes().decode('latin-1'), 'People').encode('latin-1'))
    with pytest.raises(ValueError,
                       match=rf'(?s)accis: The model already has the ACCIS.*without_people: {WITHOUT_PEOPLE}'):
        _add(tmp_path, monkeypatch, script_type='vrf_mm', hvac_mode=[2], ventilation_control=[0])


def test_a_people_instance_without_its_definition_is_a_reason_of_the_model():
    # EnergyPlus 26.2: until that day, its error came once the zones of the model had been read, and stopped the call
    from accim.sim.model import AccimModel

    instance = SimpleNamespace(key='PEOPLE:INSTANCE', Name='People Zone1', People_Definition_Name='Missing')
    idf = SimpleNamespace(idfobjects=_NoObjects({'PEOPLE:INSTANCE': [instance]}), getobject=lambda *args: None)
    with pytest.raises(ValueError, match='^The People:Instance object "People Zone1" references the People:Definition '
                                         'object "Missing", which is not in the model.$'):
        AccimModel(idf, 'vrf_ac', 'temperature', verbose=False)
