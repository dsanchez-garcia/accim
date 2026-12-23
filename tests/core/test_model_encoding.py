"""Tests for the names that are not ASCII in the models: accim makes eppy save the models with the encoding with
which it reads them, so that those names keep the bytes of the file read.

Before, a model in UTF-8 with an accent or an 'ñ' in a name stopped AddAccis with UnicodeEncodeError when it saved
its output IDFs, after all the processing; in the code page of Windows, 'ñ' stopped it and the accented vowels did
not (eppy reads the models as ISO-8859-2 and saved them as latin-1).
"""
import io
import shutil
import subprocess
import warnings
from pathlib import Path

import pytest

from accim.energyplus import find_energyplus
from accim.sim import accis

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
NAMES = ['Añil', 'Salón', 'Čeština', 'Größe']


def _energyplus():
    folder = find_energyplus('25.1', required=False)
    return folder if folder is not None and SAMPLE_IDF.exists() and EPW.exists() else None


needs_energyplus = pytest.mark.skipif(_energyplus() is None,
                                      reason='needs EnergyPlus 25.1 and the sample files of the repository')


def test_eppy_saves_with_the_encoding_with_which_it_reads():
    from eppy.modeleditor import IDF

    for name in ('save', 'saveas', 'savecopy'):
        assert getattr(IDF, name).__defaults__[-1] == accis.IDF_ENCODING
    # The characters that eppy reads from the bytes of a file (as ISO-8859-2) become those bytes again
    data = bytes(range(256))
    assert data.decode(accis.IDF_ENCODING) == data.decode('iso-8859-2')
    assert data.decode(accis.IDF_ENCODING).encode(accis.IDF_ENCODING) == data


def test_a_name_given_in_python_is_saved_as_eppy_saves_it():
    # 'ñ' and 'ã' are not in ISO-8859-2: they are saved in latin-1, the default of eppy (before this encoding, eppy
    # saved them; they must not stop the saving now)
    assert 'Añil São'.encode(accis.IDF_ENCODING) == 'Añil São'.encode('latin-1')
    # The characters of both encodings have the same bytes in them
    assert 'Salón Größe'.encode(accis.IDF_ENCODING) == 'Salón Größe'.encode('latin-1')
    # A character of neither is an error, as in eppy
    with pytest.raises(UnicodeEncodeError):
        'Ω'.encode(accis.IDF_ENCODING)


def _model(tmp_path, *lines, encoding='utf-8'):
    path = tmp_path / 'model.idf'
    path.write_bytes(b'Version,\n    25.1;\n\n' + '\n'.join(lines).encode(encoding) + b'\n')
    return path


@pytest.mark.parametrize('lines, misread', [
    # 'Å' is the bytes C3 85 in UTF-8, and eppy takes 85 for a line break: 'Block1:Ă' and 'rhus1'
    (['Zone,', '    Block1:Århus1;'], ['line 5: Block1:Århus1;']),
    (['Zone,', '    Кухня,  !- Name', '    0;'], ['line 5: Кухня,  !- Name']),
    # In a comment too: what follows the byte becomes text of the model
    (['Zone,  ! the zone of Århus', '    Block1:Zone1;'], ['line 4: Zone,  ! the zone of Århus']),
    # 'à' is C3 A0, and eppy takes A0 at the end of a name for a blank
    (['Zone,', '    Block1:Città  ,  !- Name', '    0;'], ['line 5: Block1:Città  ,  !- Name']),
    (['Zone,', '    Block1:Città;'], ['line 5: Block1:Città;']),
    # Not at the end of the name, nor in a comment, where it is not cut
    (['Zone,  ! in the città', '    Città di Roma:Zone1;'], []),
    (['Zone,', '    Añil Salón Größe;'], []),
])
def test_the_lines_of_a_file_in_utf8_that_eppy_does_not_read_as_they_are(tmp_path, lines, misread):
    assert accis.lines_that_eppy_misreads(_model(tmp_path, *lines)) == misread


def test_the_lines_of_a_file_in_the_code_page_of_windows_that_eppy_does_not_read_as_they_are(tmp_path):
    # The ellipsis is the byte 85 there, a line break for eppy; a blank that does not break (A0) at the end of a name
    # is a blank, which it may strip
    path = _model(tmp_path, 'Zone,  ! the zone\x85', '    Block1:Sal\xf3n\xa0;', encoding='latin-1')

    assert accis.lines_that_eppy_misreads(path) == ['line 4: Zone,  ! the zone…']


def test_a_model_that_eppy_would_not_read_as_it_is_stops_before_it_is_read(tmp_path):
    path = _model(tmp_path, 'Zone,', '    Block1:Århus1;', 'Zone,', '    Block1:Città;')

    with pytest.raises(ValueError, match=r'model.idf has 2 line\(s\) that eppy, with which accim reads the models, '
                                         r'does not read as they are: line 5: Block1:Århus1;; line 7: '
                                         r'Block1:Città;\. They have the byte 0x85') as error:
        accis.load_idf(path)
    assert 'Rename those objects' in str(error.value)
    # Before, such a model was read as another one (the zone 'Block1:Ă'), which stopped AddAccis when it was saved
    # and, with the encoding that keeps the bytes of the names, was written with them broken
    accis.check_that_eppy_reads(_model(tmp_path, 'Zone,', '    Block1:Salón;'))


@needs_energyplus
def test_a_model_saved_to_a_text_file_has_its_text(tmp_path):
    model = accis.load_idf(_model(tmp_path, 'Zone,', '    Zone1;'))
    model.idfobjects['Zone'][0].Name = 'Baño São'
    text = io.StringIO()

    model.save(text)

    # The bytes of the encoding of the files would come back as 'Bańo Săo'
    assert 'Baño São' in text.getvalue()
    model.saveas(str(tmp_path / 'saved.idf'))
    assert 'Baño São'.encode('latin-1') in (tmp_path / 'saved.idf').read_bytes()


@needs_energyplus
def test_a_model_changed_in_python_keeps_its_names_and_gets_the_new_ones(tmp_path):
    source = tmp_path / 'model.idf'
    source.write_bytes(b'Version,\n    25.1;\n\nZone,\n    ' + 'Salón'.encode('utf-8') + b';\n')

    model = accis.load_idf(source)
    model.newidfobject('Zone', Name='Baño')
    model.saveas(str(tmp_path / 'saved.idf'))

    data = (tmp_path / 'saved.idf').read_bytes()
    # The name read keeps its bytes (UTF-8), and the one given in Python has those of eppy (latin-1)
    assert 'Salón'.encode('utf-8') in data and 'Baño'.encode('latin-1') in data


@needs_energyplus
@pytest.mark.parametrize('encoding', ['utf-8', 'cp1252'])
@pytest.mark.parametrize('name', NAMES)
def test_a_name_that_is_not_ascii_keeps_its_bytes(tmp_path, encoding, name):
    try:
        name_bytes = name.encode(encoding)
    except UnicodeEncodeError:
        pytest.skip(f'{name} cannot be written in {encoding}')
    source = tmp_path / 'model.idf'
    source.write_bytes(b'Version,\n    25.1;\n\nBuilding,\n    ' + name_bytes + b';\n\nZone,\n    ' + name_bytes
                       + b' 1;\n')

    model = accis.load_idf(source)
    model.saveas(str(tmp_path / 'saved.idf'))
    model.savecopy(str(tmp_path / 'copy.idf'))

    for saved in ('saved.idf', 'copy.idf'):
        data = (tmp_path / saved).read_bytes()
        assert data.count(name_bytes) == 2
        # The file is in the encoding of the model read
        assert name in data.decode(encoding)


@needs_energyplus
def test_addaccis_with_a_model_in_utf8_with_names_that_are_not_ascii(tmp_path, monkeypatch):
    text = SAMPLE_IDF.read_bytes().decode('latin-1')
    assert 'Building,' in text
    # The name of the building, with an 'ñ' and an accent, in UTF-8
    head, _, rest = text.partition('Building,')
    first_field, separator, tail = rest.partition(',')
    model = head + 'Building,\n    Edificio Añil de Córdoba' + separator + tail
    (tmp_path / 'TestModel.idf').write_bytes(model.encode('utf-8'))
    monkeypatch.chdir(tmp_path)

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        accis.AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                       output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                       energyplus_version='auto', setpoint_type='temperature', comfort_standard=[1], category=[2],
                       comfort_mode=[3], confirm=True, verbose=False)

    [output] = tmp_path.glob('TestModel[[]*.idf')
    assert 'Edificio Añil de Córdoba'.encode('utf-8') in output.read_bytes()
    # EnergyPlus reads it: its design days only
    result = subprocess.run([str(_energyplus() / 'energyplus.exe'), '-D', '-d', str(tmp_path / 'out'), '-w', str(EPW),
                             str(output)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
