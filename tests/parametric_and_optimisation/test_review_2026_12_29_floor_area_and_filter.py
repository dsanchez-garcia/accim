"""A floor area of zero, and the models without a slope or an intercept given to the m-n filter."""
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.parametric_and_optimisation.mn_filter import MNFilter

from .test_analysis_floor_area import DummySimulation, make_idf


def _session(*idfs):
    session = DummySimulation(list(idfs))
    session.last_run_type = 'parametric'
    session.outputs_param_simulation = pd.DataFrame({'idf': ['a', 'b'][:len(idfs)], 'Heating:Electricity': 3.6e8})
    return session


def test_a_model_without_conditioned_zones_has_no_conditioned_floor_area():
    # normalize_outputs said that the floor area had not been set
    session = _session(make_idf('a.idf', zones=['Z1'], floors={'Z1': 10.0}))
    with pytest.warns(UserWarning, match=r"The floor area of the IDF\(s\) \['a'\] is 0"):
        assert session.set_building_floor_area(mode='air-conditioned') == 0

    with pytest.raises(ValueError, match='The floor area of the building is 0 m2'):
        session.normalize_outputs(df_types=['parametric'])

    assert session.outputs_param_simulation['Heating:Electricity'].tolist() == [3.6e8]


def test_one_of_the_models_has_no_conditioned_floor_area():
    # normalize_outputs raised a ZeroDivisionError, which does not say which model has no floor area
    session = _session(make_idf('a.idf', zones=['Z1'], floors={'Z1': 10.0}, equipment_connection_zones=['Z1']),
                       make_idf('b.idf', zones=['Z1'], floors={'Z1': 20.0}))
    with pytest.warns(UserWarning, match=r"The floor area of the IDF\(s\) \['b'\] is 0"):
        assert session.set_building_floor_area(mode='air-conditioned') == {'a': 10.0, 'b': 0}

    with pytest.raises(ValueError, match="The floor area of the IDF 'b' is 0 m2"):
        session.normalize_outputs(df_types=['parametric'])

    assert session.outputs_param_simulation['Heating:Electricity'].tolist() == [3.6e8, 3.6e8]
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        session.set_building_floor_area(mode='all')
    session.normalize_outputs(df_types=['parametric'])
    assert session.outputs_param_simulation['Heating:Electricity_kWh/m2'].tolist() == [10.0, 5.0]


def test_the_models_of_the_data_without_a_slope_or_an_intercept():
    data = pd.DataFrame({'author': list('abcde'), 'm': [0.3, 0.4, 'x', 0.5, 0.2], 'n': [18, 16, 17, np.nan, 20]})

    with pytest.warns(UserWarning, match=r'2 of the 5 models of the data are left out.*the rows \[2, 3\]'):
        band = MNFilter.from_data(data)

    assert band.data['author'].tolist() == ['a', 'b', 'e']
    assert band.source == 'user data, 3 models'
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        assert MNFilter.from_data(data.iloc[[0, 1, 4]]).source == 'user data, 3 models'
        assert '56 linear adaptive models' in MNFilter.from_data().source
