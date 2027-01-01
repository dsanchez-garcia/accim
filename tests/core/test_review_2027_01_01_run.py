"""accim.run without EnergyPlus: the answer to the question of run_ep, and the files that a model needs in the folder
where it is simulated."""
import builtins
from pathlib import Path

import pytest

from accim.run import run

from ._eppy_idd import model_class, new_model


@pytest.mark.parametrize('answer, goes_on', [('y', True), ('n', False), ('', False)])
def test_run_ep_goes_on_only_after_a_yes(answer, goes_on, monkeypatch):
    monkeypatch.setattr(builtins, 'input', lambda prompt='': answer)
    assert run._confirm(None, 3) is goes_on


def test_a_model_finds_its_files_where_it_is_simulated(tmp_path, monkeypatch):
    """EnergyPlus simulates a copy of the model in another folder, where it would stop without the file."""
    idf = new_model()
    idf.newidfobject('Schedule:File', Name='Occupancy', File_Name='occupancy.csv', Column_Number=1,
                     Rows_to_Skip_at_Top=0)
    idf.saveas(str(tmp_path / 'model.idf'))
    (tmp_path / 'occupancy.csv').write_text('1\n' * 8760)
    (tmp_path / 'Seville.epw').write_text('')
    (tmp_path / 'work').mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run, 'IDF', model_class())

    simulation, = run._prepared_simulations(['model.idf'], ['Seville.epw'], {'9.2': tmp_path}, tmp_path / 'work',
                                            'eppy')

    assert simulation.error is None and simulation.name == 'model[Seville'
    schedule, = model_class()(simulation.command[-1]).idfobjects['Schedule:File']
    assert Path(simulation.folder, schedule.File_Name) == tmp_path / 'occupancy.csv'
