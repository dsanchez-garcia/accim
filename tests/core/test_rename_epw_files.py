"""Tests for accim.data.preprocessing.rename_epw_files with the EPW files of its sample notebook.

The dictionaries give the city and country of each EPW, so nothing is geolocated (no geopy or internet connection
needed), except in the tests of the geolocation, which replace Nominatim. input() fails unless a test answers it: with
confirm_renaming and confirm_deletion, rename_epw_files asks nothing. The plan and the copies are tested in
test_epw_names.py.
"""
import builtins
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

import accim.data.epw_names as epw_names
import accim.data.preprocessing as preprocessing

EPW_DIR = Path(__file__).resolve().parents[2] / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'rename_epw_files'
RENAME_CITY_DICT = {'aberdeen': 'Aberdeen', 'london': 'London', 'ponta_grossa': 'Ponta Grossa'}
COUNTRY_TO_CITY_DICT = {'United Kingdom': ['London', 'Aberdeen'], 'Brazil': ['Ponta Grossa']}

pytestmark = pytest.mark.skipif(not EPW_DIR.is_dir(), reason='needs the sample files of the repository')


@pytest.fixture
def epw_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(builtins, 'input', lambda prompt='': pytest.fail(f'nothing should be asked: {prompt}'))
    monkeypatch.setattr(epw_names, '_wait_turn', lambda seconds: None)
    monkeypatch.setattr(epw_names, 'import_geopy', lambda: pytest.fail('nothing should be geolocated'))
    return tmp_path


def _rename(folder, epw_names):
    for name in epw_names:
        shutil.copy(EPW_DIR / name, folder)
    preprocessing.rename_epw_files(
        rename_city_dict=RENAME_CITY_DICT,
        country_to_city_dict=COUNTRY_TO_CITY_DICT,
        confirm_renaming=True,
        confirm_deletion=False,
    )


def test_epws_without_scenario_are_present(epw_folder):
    _rename(epw_folder, [
        'GBR_Aberdeen.Dyce.030910_IWEC.epw',
        'GBR_London.Gatwick.037760_IWEC.epw',
        'RCP26_2100_GC03_Ponta_Grossa.epw',
    ])

    assert (epw_folder / 'United-Kingdom_Aberdeen_Present.epw').exists()
    assert (epw_folder / 'United-Kingdom_London_Present.epw').exists()
    assert (epw_folder / 'Brazil_Ponta-Grossa_RCP26-2100.epw').exists()


def test_no_epw_names_a_scenario_or_year(epw_folder):
    _rename(epw_folder, ['GBR_London.Gatwick.037760_IWEC.epw'])

    assert (epw_folder / 'United-Kingdom_London_Present.epw').exists()


NAMES = ['GBR_Aberdeen.Dyce.030910_IWEC.epw', 'GBR_London.Gatwick.037760_IWEC.epw']


def _rename_and_delete(folder, exclusions=None, confirm_renaming=True):
    for name in NAMES:
        shutil.copy(EPW_DIR / name, folder)
    preprocessing.rename_epw_files(epw_files=NAMES, rename_city_dict=RENAME_CITY_DICT,
                                   country_to_city_dict=COUNTRY_TO_CITY_DICT, confirm_renaming=confirm_renaming,
                                   confirm_deletion=True, exclusions=exclusions)
    return sorted(p.name for p in folder.glob('*.epw'))


def test_the_originals_of_the_renamed_epws_are_deleted(epw_folder):
    assert _rename_and_delete(epw_folder) == ['United-Kingdom_Aberdeen_Present.epw',
                                                           'United-Kingdom_London_Present.epw']


def test_the_epws_excluded_from_the_renaming_are_kept(epw_folder):
    # Before, confirm_deletion deleted the originals of all the EPWs, also those excluded from the renaming, which
    # were not copied: they were lost
    assert _rename_and_delete(epw_folder, exclusions=[NAMES[1]]) == ['GBR_London.Gatwick.037760_IWEC.epw',
                                                                        'United-Kingdom_Aberdeen_Present.epw']


def test_the_originals_are_kept_if_they_are_not_copied(epw_folder):
    assert _rename_and_delete(epw_folder, confirm_renaming=False) == NAMES


class _Location:
    def __init__(self, raw):
        self.raw = raw


def _geolocate(folder, monkeypatch, reverse, **arguments):
    """Rename the London EPW without the dictionaries, so it is geolocated with a fake Nominatim of geopy, whose
    reverse() is the function given."""
    import geopy

    made = {}

    class FakeNominatim:
        def __init__(self, **kwargs):
            made.update(kwargs)

        def reverse(self, query):
            made['query'] = query
            return reverse(query)

    shutil.copy(EPW_DIR / NAMES[1], folder)
    monkeypatch.setattr(epw_names, 'import_geopy', lambda: (geopy, FakeNominatim))
    preprocessing.rename_epw_files(epw_files=[NAMES[1]], confirm_renaming=True, confirm_deletion=False, **arguments)
    return made, sorted(p.name for p in folder.glob('*.epw') if p.name != NAMES[1])


def test_geolocated_epw(epw_folder, monkeypatch):
    made, renamed = _geolocate(epw_folder, monkeypatch, lambda query: _Location(
        {'address': {'city': 'Crawley', 'country_code': 'gb'}, 'display_name': 'Gatwick, Crawley, United Kingdom'}))

    # The usage policy of Nominatim asks for a User-Agent that identifies the application
    assert made['user_agent'].startswith('accim/') and made['timeout'] == 10 and made['query'] == '51.15,-0.18'
    assert renamed == ['United-Kingdom_Gatwick_Present.epw']


def test_coordinates_without_an_address_use_the_location_line(epw_folder, monkeypatch, capsys):
    made, renamed = _geolocate(epw_folder, monkeypatch, lambda query: None)

    assert renamed == ['United-Kingdom_London-Gatwick_Present.epw']
    assert 'the geocoder gives no address for the coordinates 51.15, -0.18' in capsys.readouterr().out


def test_the_amendments_replace_what_was_found(epw_folder, monkeypatch):
    made, renamed = _geolocate(epw_folder, monkeypatch, lambda query: None, amendments={NAMES[1]: 'London'})

    assert renamed == ['United-Kingdom_London_Present.epw']


def test_without_geopy_service_the_address_is_asked_to_nominatim_directly(epw_folder, monkeypatch):
    import geopy.exc

    def timed_out(query):
        raise geopy.exc.GeocoderTimedOut('timed out')

    sent = []

    def fake_get(url, **kwargs):
        sent.append(kwargs)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
            'address': {'city': 'London', 'country_code': 'gb', 'country': 'United Kingdom'}})

    monkeypatch.setattr(requests, 'get', fake_get)
    made, renamed = _geolocate(epw_folder, monkeypatch, timed_out)

    assert renamed == ['United-Kingdom_London_Present.epw']
    assert sent[0]['headers']['User-Agent'].startswith('accim/')


def test_without_a_network_the_location_line_is_used(epw_folder, monkeypatch, capsys):
    import geopy.exc

    def unavailable(query):
        raise geopy.exc.GeocoderUnavailable('no network')

    def no_network(url, **kwargs):
        raise requests.exceptions.ConnectionError('no network')

    monkeypatch.setattr(requests, 'get', no_network)
    made, renamed = _geolocate(epw_folder, monkeypatch, unavailable)

    assert renamed == ['United-Kingdom_London-Gatwick_Present.epw']
    assert 'GeocoderUnavailable: no network' in capsys.readouterr().out


def test_a_request_that_nominatim_refuses_is_not_repeated(epw_folder, monkeypatch):
    import geopy.exc

    def refused(query):
        raise geopy.exc.GeocoderRateLimited('too many requests')

    monkeypatch.setattr(requests, 'get', lambda url, **kwargs: pytest.fail('asked again'))
    made, renamed = _geolocate(epw_folder, monkeypatch, refused)

    assert renamed == ['United-Kingdom_London-Gatwick_Present.epw']


# The questions, and the other arguments ------------------------------------------------------------------------------

def _answer(monkeypatch, *answers):
    """Answer the questions in order; the questions asked."""
    asked, answers = [], list(answers)

    def fake_input(prompt=''):
        asked.append(prompt)
        return answers.pop(0)

    monkeypatch.setattr(builtins, 'input', fake_input)
    return asked


@pytest.fixture
def london(epw_folder):
    shutil.copy(EPW_DIR / NAMES[1], epw_folder)
    return epw_folder


def _names(folder):
    return sorted(p.name for p in folder.iterdir())


def test_the_two_confirmations_are_asked_before_any_file_is_written(london, monkeypatch):
    asked = _answer(monkeypatch, 'y', 'yes')
    written = preprocessing.rename_epw_files(geocode=False)

    assert ['copy' in asked[0], 'delete' in asked[1], len(asked)] == [True, True, 2]
    assert written == [str(london / 'United-Kingdom_London-Gatwick_Present.epw')]
    assert _names(london) == ['United-Kingdom_London-Gatwick_Present.epw']


@pytest.mark.parametrize('answer', ['n', ''])
def test_without_a_yes_nothing_is_copied_nor_deleted(london, monkeypatch, answer):
    asked = _answer(monkeypatch, answer)

    assert preprocessing.rename_epw_files(geocode=False) == []
    assert len(asked) == 1 and _names(london) == [NAMES[1]]


@pytest.mark.parametrize('arguments, argument', [
    ({}, 'confirm_renaming'), ({'confirm_renaming': True}, 'confirm_deletion')])
def test_without_a_console_the_error_says_the_argument(london, monkeypatch, arguments, argument):
    def no_console(prompt=''):
        raise EOFError

    monkeypatch.setattr(builtins, 'input', no_console)
    with pytest.raises(RuntimeError, match=f'give {argument}=True or {argument}=False'):
        preprocessing.rename_epw_files(geocode=False, **arguments)
    assert _names(london) == [NAMES[1]]


def test_the_files_of_other_folders_are_copied_beside_them_or_to_the_output_folder(london, tmp_path, monkeypatch):
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    arguments = dict(confirm_renaming=True, confirm_deletion=False, geocode=False)

    preprocessing.rename_epw_files([london / NAMES[1]], **arguments)
    preprocessing.rename_epw_files(path=london, exclusions=['United-Kingdom_London-Gatwick_Present'],
                                   output_dir=tmp_path / 'new', **arguments)

    assert _names(elsewhere) == []
    assert (london / 'United-Kingdom_London-Gatwick_Present.epw').exists()
    assert _names(tmp_path / 'new') == ['United-Kingdom_London-Gatwick_Present.epw']


def test_the_old_name_of_the_first_argument_is_deprecated(london):
    with pytest.warns(DeprecationWarning, match='filelist -> epw_files'):
        written = preprocessing.rename_epw_files(filelist=[NAMES[1]], confirm_renaming=True, confirm_deletion=False,
                                                 geocode=False)
    assert len(written) == 1


@pytest.mark.parametrize('arguments, message', [
    (dict(exclusions=['Paris']), r"exclusions has \['Paris'\], which are not among the EPW files"),
    (dict(amendments={'Paris.epw': 'Paris'}), r"amendments has \['Paris.epw'\]"),
    (dict(amendments={NAMES[1]: {'town': 'London'}}), "it must be a dictionary with any of the keys")])
def test_the_arguments_are_checked(london, arguments, message):
    with pytest.raises(ValueError, match=message):
        preprocessing.rename_epw_files(confirm_renaming=True, confirm_deletion=False, geocode=False, **arguments)


def test_a_folder_without_epws(epw_folder, capsys):
    assert preprocessing.rename_epw_files() == []
    assert 'There are no EPW files to rename' in capsys.readouterr().out
