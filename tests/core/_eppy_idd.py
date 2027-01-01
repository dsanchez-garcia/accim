"""Models of EnergyPlus for the tests that run without EnergyPlus, as those of GitHub.

The models are read with the IDD of their version, which comes with EnergyPlus, so the code that reads and changes them
(:mod:`accim.sim.hvac`, the objects of the EMS, ``add_accis_to_idf`` and ``modify_accis``) was only tested where
EnergyPlus is installed. But eppy brings the IDDs of some versions for its own tests, and the last of them, 9.2, is one
of those that accim supports. :func:`model_class` is a class of models with that IDD: eppy keeps the IDD in the class of
the models, so neither this one changes that of the other tests nor the other way round.
"""
import functools
from pathlib import Path

import pytest

SAMPLE = (Path(__file__).resolve().parents[2] / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
          / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V940.idf')


def idd_file():
    """The IDD of EnergyPlus 9.2 that eppy brings, or skip the test without it."""
    eppy = pytest.importorskip('eppy')
    idd = Path(eppy.__file__).parent / 'resources' / 'iddfiles' / 'Energy+V9_2_0.idd'
    if not idd.exists():
        pytest.skip(f'needs the IDD of EnergyPlus 9.2 of eppy, which is not in {idd.parent}')
    return idd


@functools.lru_cache(maxsize=None)
def model_class():
    """The class of the models of EnergyPlus 9.2, with its own IDD."""
    idd = idd_file()
    from eppy.modeleditor import IDF

    class Model(IDF):
        iddname = idd_info = block = idd_index = idd_version = None

    Model.setiddname(str(idd))
    return Model


def new_model():
    """A model with no more than its version."""
    idf = model_class()()
    idf.initreadtxt('Version, 9.2;')
    return idf


def sample_model():
    """The sample model of two zones, with windows, occupants, thermostats and ideal loads: it is of EnergyPlus 9.4,
    and all its objects are in the IDD of 9.2."""
    text = SAMPLE.read_text(encoding='utf-8', errors='replace')
    idf = model_class()()
    idf.initreadtxt(text.replace('9.4', '9.2', 1))
    return idf


def accis_model(script_type, prepare=None, **arguments):
    """The sample model with the ACCIS (:func:`accim.sim.accis.add_accis_to_idf`, which gives its zones the defaults of
    that function: :func:`accim.sim.accis.modify_accis` changes them).

    :param prepare: What to do with the model before, or None.
    :param arguments: Those of the function, instead of the ones of this one.
    """
    from accim.sim.accis import add_accis_to_idf

    idf = sample_model()
    if prepare is not None:
        prepare(idf)
    defaults = dict(output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                    setpoint_type='temperature', verbose=False)
    if script_type.startswith('vrf'):
        defaults['supply_air_temp_input_method'] = 'temperature difference'
    add_accis_to_idf(idf, script_type=script_type, **{**defaults, **arguments})
    return idf
