"""Tests for the functions of accim.data.preprocessing that name the EPW files: capitalize_words, and give_address,
which finds the address of the coordinates of an EPW file in OpenStreetMap (Nominatim).

requests.get is replaced, so nothing is sent to OpenStreetMap.
"""
import pytest
import requests

from accim.data import preprocessing
from accim.data.preprocessing import capitalize_words

NOMINATIM = 'https://nominatim.openstreetmap.org/reverse?format=jsonv2'
ADDRESS = {'city': 'Seville', 'county': '', 'state': 'Andalusia', 'country': 'Spain', 'country_code': 'es'}


class _Response:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


@pytest.fixture
def requests_sent(monkeypatch):
    """The URL and the keyword arguments of each request; Nominatim answers with ADDRESS."""
    sent = []

    def fake_get(url, **kwargs):
        sent.append((url, kwargs))
        return _Response({'place_id': 1, 'address': dict(ADDRESS)})

    monkeypatch.setattr(requests, 'get', fake_get)
    return sent


@pytest.mark.parametrize('text, expected', [
    ('madrid', 'Madrid'),
    ('new york city', 'New-York-City'),
    ('SAN sebastian', 'San-Sebastian'),
    ('  ponta   grossa ', 'Ponta-Grossa'),
])
def test_capitalize_words(text, expected):
    assert capitalize_words(text) == expected


def test_give_address(requests_sent):
    # rename_epw_files gives the coordinates as they are written in the EPW file
    address = preprocessing.give_address('37.42', '-5.9')

    [(url, kwargs)] = requests_sent
    assert url == f'{NOMINATIM}&lat=37.42&lon=-5.9'
    # The usage policy of Nominatim asks for a User-Agent that identifies the application; before, there was none
    assert kwargs['headers']['User-Agent'].startswith('accim/') and kwargs['timeout'] == 10
    assert address.address == ADDRESS
    # The values that are not empty, without the country code
    assert address.full_address == 'Seville, Andalusia, Spain'


def test_coordinates_without_an_address(monkeypatch):
    # Nominatim answers so for the coordinates without an address, such as those in the sea
    monkeypatch.setattr(requests, 'get', lambda url, **kwargs: _Response({'error': 'Unable to geocode'}))

    address = preprocessing.give_address(40.0, -30.0)

    assert address.address == {} and address.full_address == ''
    assert address.error == 'Unable to geocode'


@pytest.mark.parametrize('name', ['give_address_ssl', 'give_address_openssl'])
def test_the_other_functions_of_the_address_are_deprecated_aliases(requests_sent, name):
    with pytest.warns(DeprecationWarning, match=f'{name} is deprecated since accim 1.2.0.*give_address instead'):
        address = getattr(preprocessing, name)(57.2, -2.2)

    [(url, kwargs)] = requests_sent
    assert url == f'{NOMINATIM}&lat=57.2&lon=-2.2'
    # requests verifies the certificates with those of certifi, unless it is told not to
    assert 'verify' not in kwargs and kwargs['timeout'] == 10
    assert address.address == ADDRESS and address.full_address == 'Seville, Andalusia, Spain'
