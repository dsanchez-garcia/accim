"""Tests for the simulations of :func:`accim.run.run_ep` (:mod:`accim.run._simulations`) from the scripts of the users:
without ``if __name__ == '__main__':``, without a console, with simulations that fail, and with the files that the
folder had before. EnergyPlus is a small Python program in the tests that do not need it; the others simulate a day of
the sample model with EnergyPlus 25.1.
"""
import _thread
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pandas as pd
import pytest

from accim.energyplus import csv_output_names, find_energyplus
from accim.run import run
from accim.run._process_tree import ProcessTrees
from accim.run._simulations import Simulation, _errors, energyplus_command, number_of_processes, run_all

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
ENERGYPLUS = find_energyplus('25.1', required=False)
needs_energyplus = pytest.mark.skipif(ENERGYPLUS is None or not SAMPLE_IDF.exists() or not EPW.exists(),
                                      reason='needs EnergyPlus 25.1 and the sample files of the repository')
needs_api = pytest.mark.skipif(ENERGYPLUS is None or not (ENERGYPLUS / 'pyenergyplus').is_dir(),
                               reason='needs EnergyPlus 25.1 with its Python API')
#: More than what the scripts of the tests take
TIMEOUT = 300


def _python(name, code, folder):
    """A simulation whose EnergyPlus is a Python program."""
    return Simulation(name, [sys.executable, '-c', code], str(folder), str(folder / f'{name}.err'))


@pytest.mark.parametrize('processes', [0, 2])
def test_a_simulation_that_ends_without_its_csv_file_is_told(tmp_path, capsys, processes):
    # EnergyPlus ends without an error when its ReadVarsESO cannot make the CSV file, as in a folder whose path has
    # an accent: before, nothing said that a simulation had no results
    (tmp_path / 'stale.csv').write_text('the results of a simulation of before')

    def simulation(name, code='pass', csv=True):
        return Simulation(name, [sys.executable, '-c', code], str(tmp_path), str(tmp_path / f'{name}.err'),
                          csv_file=str(tmp_path / f'{name}.csv') if csv else '')

    simulations = [simulation('wrote', "open('wrote.csv', 'w').write('Date/Time')"), simulation('silent'),
                   simulation('stale'), simulation('not asked for', csv=False)]

    with pytest.warns(UserWarning, match='2 of 4 simulations ended without errors but wrote no CSV file') as record:
        run_all(iter(simulations), 4, processes)

    assert 'silent' in str(record[0].message) and 'stale' in str(record[0].message)
    assert 'wrote' not in str(record[0].message).split(':', 1)[1].split('.')[0]
    printed = capsys.readouterr().out
    assert 'ended WITHOUT A CSV FILE: silent' in printed and 'ended WITHOUT A CSV FILE: stale' in printed
    assert 'ended: wrote' in printed and 'ended: not asked for' in printed


def test_a_simulation_that_fails_does_not_stop_the_others(tmp_path, capsys):
    (tmp_path / 'old.err').write_text('the errors of a simulation of before')
    write = "import sys; open({!r}, 'w').write('ok')"
    simulations = [
        _python('fatal', "open('fatal.err', 'w').write('x' * 5000 + '** Fatal ** the reason'); raise SystemExit(1)",
                tmp_path),
        _python('old', "print('the output of EnergyPlus'); raise SystemExit(3)", tmp_path),
        Simulation('unread', error='the model could not be prepared: ValueError: why'),
        Simulation('missing', [str(tmp_path / 'no.exe')], str(tmp_path), ''),
    ]
    for processes in (0, 2):
        good = [_python(f'good{n}', write.format(f'good{n}_{processes}'), tmp_path) for n in range(3)]
        if processes:
            (tmp_path / 'fatal.err').unlink()
        with pytest.raises(RuntimeError) as raised:
            run_all(iter(simulations + good), 7, processes)
        message = str(raised.value)
        assert message.startswith('4 of 7 simulations failed:')
        assert '** Fatal ** the reason' in message and 'x' * 2000 not in message
        assert 'exit code 3' in message and 'the output of EnergyPlus' in message
        assert 'of a simulation of before' not in message
        assert 'unread: the model could not be prepared: ValueError: why' in message
        assert 'missing: EnergyPlus could not be run' in message
        assert all((tmp_path / f'good{n}_{processes}').exists() for n in range(3))
        out = capsys.readouterr().out
        assert out.count(' of 7 ended: good') == 3 and out.count(' of 7 FAILED: ') == 4


def test_the_errors_of_a_simulation_have_the_first_severe_error():
    warnings, notes = '** Warning ** w\n' * 500, '   **   ~~~   ** note\n' * 500
    assert '** Severe  ** the cause' in _errors(warnings + '** Severe  ** the cause\n** Fatal ** end')
    long = _errors(f'{warnings}** Severe  ** the cause\n{notes}**  Fatal  ** the end\n')
    assert long.startswith('** Severe  ** the cause') and long.endswith('**  Fatal  ** the end') and len(long) < 3100
    middle = _errors(f'{warnings}** Severe  ** the cause\n{notes[:2000]}**  Fatal  ** the end\n')
    assert middle.startswith('** Severe  ** the cause') and middle.endswith('**  Fatal  ** the end')
    assert _errors('no errors') == 'no errors'


def test_the_simulations_at_the_same_time(tmp_path, monkeypatch):
    lock, running, most = threading.Lock(), 0, 0
    simulations = [_python(f's{n}', 'import time; time.sleep(0.6)', tmp_path) for n in range(6)]
    run_tree = ProcessTrees.run

    def counted(*args):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        try:
            return run_tree(*args)
        finally:
            with lock:
                running -= 1

    monkeypatch.setattr(ProcessTrees, 'run', counted)
    for processes in (0, 1, 2):
        most = 0
        run_all(iter(simulations), 6, processes)
        assert most == max(1, processes)
    assert number_of_processes(3) == 3
    assert number_of_processes(-1) == max(1, os.cpu_count() - 1)
    assert number_of_processes(-10000) == 1


#: A program that starts another one, as EnergyPlus starts ReadVarsESO, which writes a file until it is ended, and
#: gives it its standard output
_GRANDCHILD = "import time\nfor n in range(600): open('beat', 'a').write('x'); time.sleep(0.1)"
_CHILD = f'import subprocess, sys; subprocess.run([sys.executable, "-c", {_GRANDCHILD!r}])'


def _beats(folder):
    """The number of times that the program of _GRANDCHILD has written its file."""
    path = folder / 'beat'
    return path.stat().st_size if path.exists() else 0


def _wait_for_beats(folder):
    limit = time.monotonic() + 60
    while not _beats(folder):
        assert time.monotonic() < limit, 'the program did not start'
        time.sleep(0.05)


def _has_ended(folder):
    """Whether the program of _GRANDCHILD writes no more."""
    time.sleep(1)
    beats = _beats(folder)
    time.sleep(1.5)
    return _beats(folder) == beats


@pytest.mark.parametrize('processes', [0, 1, 2])
def test_an_interruption_ends_the_processes_of_the_simulations(tmp_path, processes):
    csv = tmp_path / 'long.csv'
    long = _python('long', _CHILD, tmp_path)
    long.csv_files = [str(csv)]
    waiting = [_python(f'waiting{n}', "open('waiting', 'w')", tmp_path) for n in range(1 if processes == 2 else 3)]
    if processes == 2:
        waiting = [_python('other', 'import time; time.sleep(60)', tmp_path)] + waiting
    csv.write_text('not complete')
    interrupted = []

    def interrupt():
        # As Ctrl+C does, while the main thread waits for the simulations
        _wait_for_beats(tmp_path)
        interrupted.append(time.monotonic())
        _thread.interrupt_main()

    thread = threading.Thread(target=interrupt, daemon=True)
    thread.start()
    with pytest.raises(KeyboardInterrupt):
        run_all(iter([long] + waiting), 1 + len(waiting), processes)
    assert time.monotonic() - interrupted[0] < 10
    assert _has_ended(tmp_path)
    assert not (tmp_path / 'waiting').exists()
    assert not csv.exists()


_KILLED = """
import sys
from pathlib import Path
from accim.run._simulations import Simulation, run_all
run_all([Simulation('long', [sys.executable, '-c', Path('child.py').read_text()], '.')], 1, int(sys.argv[1]))
"""


@pytest.mark.parametrize('processes', [0, 2])
def test_the_simulations_end_with_the_python_process(tmp_path, processes):
    # As when its console is closed: without any code of Python that ends them
    (tmp_path / 'child.py').write_text(_CHILD)
    process = subprocess.Popen([sys.executable, '-c', _KILLED, str(processes)], cwd=tmp_path,
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env=dict(os.environ, PYTHONPATH=str(REPO)))
    try:
        _wait_for_beats(tmp_path)
    finally:
        process.kill()
        process.wait()
    assert _has_ended(tmp_path)


#: The process of a simulation of the backend of the API, which writes a file as the program of _GRANDCHILD
_API = """
import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor

from accim.sim.energyplus_api.runner import _start_process


def simulate():
    for n in range(600):
        with open('beat', 'a') as file:
            file.write('x')
        time.sleep(0.1)


if __name__ == '__main__':
    with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn'),
                             initializer=_start_process, initargs=('.',)) as executor:
        executor.submit(simulate).result()
"""


def test_the_processes_of_the_api_end_with_the_python_process(tmp_path):
    # As when the kernel of a notebook is restarted. They ended their simulations, whose files took the place of those
    # of a new call, and then they waited for ever
    (tmp_path / 'script.py').write_text(_API)
    process = subprocess.Popen([sys.executable, 'script.py'], cwd=tmp_path, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env=dict(os.environ, PYTHONPATH=str(REPO)))
    try:
        _wait_for_beats(tmp_path)
    finally:
        process.kill()
        process.wait()
    assert _has_ended(tmp_path)


def test_a_simulation_that_fails_has_no_csv_files_of_before(tmp_path):
    names = csv_output_names('model[x[Seville')
    others = ['model[x[Seville 2050.csv', 'model[x[Seville.eio', 'mine.csv']
    for name in names + others:
        (tmp_path / name).write_text('of before')
    fails = _python('model[x[Seville', 'raise SystemExit(1)', tmp_path)
    fails.csv_files = [str(tmp_path / name) for name in names]
    with pytest.raises(RuntimeError):
        run_all([fails], 1, 1)
    assert sorted(path.name for path in tmp_path.iterdir()) == sorted(others)

    # A folder with one of those names is of the user: it was deleted, with its files
    (tmp_path / names[0]).mkdir()
    (tmp_path / names[0] / 'mine.txt').write_text('mine')
    with pytest.raises(RuntimeError):
        run_all([fails], 1, 1)
    assert (tmp_path / names[0] / 'mine.txt').read_text() == 'mine'


def test_the_names_of_the_csv_files():
    assert {'x.csv', 'xTable.csv', 'xMeter.csv', 'xZsz.csv'} <= set(csv_output_names('x'))
    assert {'xout.csv', 'xtbl.csv', 'xmtr.csv', 'xzsz.csv'} <= set(csv_output_names('x', 'L'))
    assert {'x-out.csv', 'x-table.csv', 'x-meter.csv', 'x-zsz.csv'} <= set(csv_output_names('x', 'd'))


def test_the_command_line(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    options = {'output_directory': '', 'output_prefix': 'model[x[Seville', 'output_suffix': 'C', 'readvars': True,
               'expandobjects': True}
    command = energyplus_command(tmp_path / 'EnergyPlus', 'copy/in.idf', 'Seville.epw', options)
    assert Path(command[0]).parent == tmp_path / 'EnergyPlus'
    assert command[1:] == ['--weather', str(tmp_path / 'Seville.epw'), '--output-directory', str(tmp_path),
                           '--output-prefix', 'model[x[Seville', '--output-suffix', 'C', '--expandobjects',
                           '--readvars', str(tmp_path / 'copy' / 'in.idf')]


def test_the_energyplus_of_the_environment_variable_runs(tmp_path, monkeypatch):
    installation = tmp_path / 'EnergyPlus elsewhere'
    installation.mkdir()
    (installation / 'Energy+.idd').write_text('!IDD_Version 25.1.0\n')
    monkeypatch.setenv('ACCIM_ENERGYPLUS_DIR', str(installation))
    folder = tmp_path / 'run'
    folder.mkdir()
    (folder / 'model[x.idf').write_text('Version, 25.1;\n')
    (folder / 'Seville.epw').write_text('')
    monkeypatch.chdir(folder)

    class FakeIDF:
        setiddname = staticmethod(lambda path: None)

        def __init__(self, idf):
            self.idfname = idf
            self.idfobjects = {'version': [type('Version', (), {'Version_Identifier': '25.1'})]}

        def saveas(self, path):
            Path(path).write_text('')

    monkeypatch.setattr(run, 'IDF', FakeIDF)
    monkeypatch.setattr('accim.sim.schedule_files.absolute_schedule_files', lambda model, **kwargs: {})
    ran = []
    monkeypatch.setattr(run, 'run_all', lambda simulations, total, processes: ran.extend(simulations))
    run.run_ep(confirm=True)
    [simulation] = ran
    assert simulation.error is None
    assert Path(simulation.command[0]).parent == installation
    assert simulation.name == 'model[x[Seville' and simulation.err_file == str(folder / 'model[x[Seville.err')


def _day_model(path, fatal=False, outputs=True):
    """The sample model for 1 July with an hourly output, or without any; with ``fatal``, EnergyPlus stops with a fatal
    error."""
    from accim.sim.accis import load_idf, units_from_table

    path.parent.mkdir(exist_ok=True)
    shutil.copy(SAMPLE_IDF, path)
    model = load_idf(path)
    period = model.idfobjects['RunPeriod'][0]
    period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 7, 1, 7, 1
    if outputs:
        model.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Zone Operative Temperature',
                           Reporting_Frequency='Hourly')
    else:
        for name in ('Output:Variable', 'Output:Meter'):
            model.idfobjects[name].clear()
    if fatal:
        model.idfobjects['BuildingSurface:Detailed'][0].Construction_Name = 'No such construction'
    with units_from_table():
        model.save()


def _run_script(folder, code, **variables):
    """Run a script in a new process, without a console; its process tree is ended if it takes longer than TIMEOUT."""
    script = folder / 'script.py'
    script.write_text(code, encoding='utf-8')
    log = folder / 'script.log'
    environment = dict(os.environ, PYTHONPATH=str(REPO), **variables)
    with open(log, 'w') as output:
        process = subprocess.Popen([sys.executable, str(script)], cwd=folder, stdin=subprocess.DEVNULL, stdout=output,
                                   stderr=subprocess.STDOUT, env=environment)
        try:
            code = process.wait(TIMEOUT)
        except subprocess.TimeoutExpired:
            if sys.platform == 'win32':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(process.pid)], capture_output=True)
            process.kill()
            process.wait()
            pytest.fail(f'The script did not end in {TIMEOUT} s: {log.read_text(errors="replace")[-3000:]}')
    return code, log.read_text(errors='replace')


@needs_energyplus
def test_a_script_without_the_main_guard(tmp_path):
    folder = tmp_path / 'folder 1'
    _day_model(folder / 'model[x.idf')
    shutil.copy(EPW, folder / 'Seville.epw')
    shutil.copy(EPW, folder / 'Seville.2050.epw')
    # Files that the call does not create
    (folder / 'multi_runs').mkdir()
    (folder / 'multi_runs' / 'mine.txt').write_text('mine')
    before = {path.name for path in folder.iterdir()}
    code, log = _run_script(folder, 'from accim.run import run_ep\nrun_ep(confirm=True)\n')
    assert code == 0, log[-3000:]
    assert log.count('The IDFs we are going to run are:') == 1
    assert 'Simulation 2 of 2 ended' in log
    for epw in ('Seville', 'Seville.2050'):
        assert len(pd.read_csv(folder / f'model[x[{epw}.csv')) == 24
        # ReadVarsESO reads the outputs of each simulation, also when two run at the same time
        assert f'model[x[{epw}.eso' in (folder / f'model[x[{epw}.rvaudit').read_text(errors='replace')
        for ending in ('.eso', '.eio', '.err', 'Table.csv'):
            assert (folder / f'model[x[{epw}{ending}').is_file()
    assert (folder / 'multi_runs' / 'mine.txt').read_text() == 'mine'
    new = {path.name for path in folder.iterdir()} - before - {'script.py', 'script.log'}
    assert all(name.startswith('model[x[Seville') for name in new), new


@needs_energyplus
def test_run_ep_runs_the_others_and_names_the_simulation_that_fails(tmp_path, monkeypatch):
    _day_model(tmp_path / 'bad[x.idf', fatal=True)
    _day_model(tmp_path / 'good[x.idf')
    shutil.copy(EPW, tmp_path / 'Seville.epw')
    # The results of a simulation of before
    for ending in ('', 'Table', 'Zsz'):
        (tmp_path / f'bad[x[Seville{ending}.csv').write_text('of before')
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match=r'(?s)1 of 2 simulations failed:.*bad\[x\[Seville: .*Fatal'):
        run.run_ep(confirm=True, processes=1)
    assert len(pd.read_csv(tmp_path / 'good[x[Seville.csv')) == 24
    assert (tmp_path / 'bad[x[Seville.err').is_file()
    assert not list(tmp_path.glob('bad*.csv'))
    assert not [path for path in tmp_path.iterdir() if path.is_dir()]


@needs_energyplus
@pytest.mark.parametrize('backend', ['ems', pytest.param('api', marks=needs_api)])
def test_a_folder_of_temporary_files_with_an_accent(tmp_path, backend):
    folder, temporary = tmp_path / 'run', tmp_path / 'José García'
    temporary.mkdir()
    _day_model(folder / 'model[x.idf')
    shutil.copy(EPW, folder / 'Seville.epw')
    code, log = _run_script(folder, f"from accim.run import run_ep\nrun_ep(confirm=True, processes=0, "
                                    f"backend='{backend}')\n", TEMP=str(temporary), TMP=str(temporary),
                            TMPDIR=str(temporary))
    assert code == 0, log[-3000:]
    assert len(pd.read_csv(folder / 'model[x[Seville.csv')) == 24
    assert 'MissingCsvWarning' not in log
    # Nothing is left in either folder
    assert not list(temporary.glob('accim_*')) and not [path for path in folder.iterdir() if path.is_dir()]


#: A script that gets a Ctrl+C while EnergyPlus runs
_INTERRUPTED = """
import signal
import tempfile
import threading
import time
from pathlib import Path

from accim.run import run_ep

sent = []


def interrupt():
    while not list(Path(tempfile.gettempdir()).glob('accim_api_*/output/*.eso')):
        time.sleep(0.05)
    sent.append(time.monotonic())
    signal.raise_signal(signal.SIGINT)


if __name__ == '__main__':
    threading.Thread(target=interrupt, daemon=True).start()
    try:
        run_ep(confirm=True, processes=PROCESSES, backend='api')
    except KeyboardInterrupt:
        print('INTERRUPTED', time.monotonic() - sent[0])
"""


@needs_energyplus
@needs_api
@pytest.mark.parametrize('processes', [0, 1])
def test_an_interruption_ends_the_simulation_of_the_api_in_course(tmp_path, processes):
    # With processes=0, it was lost. With processes, run_ep waited for the end of the simulation, that of a whole year
    # here: this signal, as that of a notebook, only reaches the first process
    folder, temporary = tmp_path / 'run', tmp_path / 'temporary'
    for path in (folder, temporary):
        path.mkdir()
    for name in 'ab':
        shutil.copy(SAMPLE_IDF, folder / f'{name}[x.idf')
        (folder / f'{name}[x[Seville.csv').write_text('of before')
    shutil.copy(EPW, folder / 'Seville.epw')
    before = set(os.listdir(folder))
    code, log = _run_script(folder, _INTERRUPTED.replace('PROCESSES', str(processes)), TEMP=str(temporary),
                            TMP=str(temporary), TMPDIR=str(temporary))
    assert code == 0 and 'INTERRUPTED' in log, log[-3000:]
    assert float(log.split('INTERRUPTED')[1].split()[0]) < 20
    # No file of a simulation that did not end
    assert set(os.listdir(folder)) == before | {'script.py', 'script.log'} and not os.listdir(temporary)
    assert (folder / 'a[x[Seville.csv').read_text() == (folder / 'b[x[Seville.csv').read_text() == 'of before'


@needs_energyplus
@needs_api
def test_the_backend_of_the_api_warns_without_a_csv_file(tmp_path):
    folder = tmp_path / 'run'
    _day_model(folder / 'model[x.idf', outputs=False)
    shutil.copy(EPW, folder / 'Türkiye.epw')
    code, log = _run_script(folder, "from accim.run import run_ep\n"
                                    "[result] = run_ep(confirm=True, processes=0, backend='api')\n"
                                    "print('RESULT', result.success, result.wrote_csv)\n")
    assert code == 0, log[-3000:]
    assert 'RESULT True False' in log and log.count('MissingCsvWarning: 1 of 1 simulations') == 1
    assert (folder / 'model[x[Türkiye.eio').is_file()


@needs_energyplus
@needs_api
def test_a_script_without_the_main_guard_and_the_backend_of_the_api(tmp_path):
    # The processes end before they read the models
    for name in range(20):
        (tmp_path / f'{name}[x.idf').write_text('Version, 25.1;\n')
    (tmp_path / 'Seville.epw').write_text('')
    code, log = _run_script(tmp_path, "from accim.run import run_ep\nrun_ep(confirm=True, backend='api')\n")
    assert code == 1
    # The error of the script, and not one process after another
    last = log[log.rindex('Traceback'):]
    assert "put the call under \"if __name__ == '__main__':\"" in last and 'processes=0' in last
    assert 1 <= log.count('RuntimeError: The simulations cannot be run while a new process imports the script') < 10
    assert not list(tmp_path.glob('*.csv'))


_CRASH = """import os


class Crash:
    def __init__(self, how):
        self.how = how

    def __call__(self, controller, calling_point):
        if self.how == 'exit':
            os._exit(7)
        raise ValueError('the hook fails')


if __name__ == '__main__':
    from accim.sim.energyplus_api import run_simulations
    jobs = [('exit[x.idf', 'Seville.epw', {'after_programs': [Crash('exit')], 'output_prefix': 'exit'}),
            ('error[x.idf', 'Seville.epw', {'after_programs': [Crash('error')], 'output_prefix': 'error'}),
            ('good[x.idf', 'Seville.epw', {'output_prefix': 'good'})]
    results = run_simulations(jobs, processes=2)
    print([result.success for result in results])
    print(results[0].error)
    print(results[1].error)
"""


@needs_energyplus
@needs_api
def test_a_process_of_the_api_that_crashes_does_not_lose_the_others(tmp_path):
    for name in ('exit[x.idf', 'error[x.idf', 'good[x.idf'):
        _day_model(tmp_path / name)
    shutil.copy(EPW, tmp_path / 'Seville.epw')
    temporary = tmp_path / 'temporary'
    temporary.mkdir()
    # The results of a simulation of before
    for name in ('exit.csv', 'exitTable.csv', 'error.csv', 'errorTable.csv'):
        (tmp_path / name).write_text('of before')
    code, log = _run_script(tmp_path, _CRASH, TEMP=str(temporary), TMP=str(temporary), TMPDIR=str(temporary))
    assert code == 0, log[-3000:]
    assert '[False, False, True]' in log
    assert 'The process of the simulation ended without a result' in log and 'the hook fails' in log
    assert len(pd.read_csv(tmp_path / 'good.csv')) == 24
    # An incomplete CSV file would be read as the results
    assert (tmp_path / 'error.err').is_file()
    # What the process that crashed wrote is in the output folder, and nothing is left in that of the temporary files
    assert 'Program Version' in (tmp_path / 'exit.err').read_text(errors='replace')
    assert 'exit.err' in log
    assert not list(temporary.glob('accim_*'))
    assert not list(tmp_path.glob('exit*.csv')) and not list(tmp_path.glob('error*.csv'))
