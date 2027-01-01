"""The setpoints of every comfort standard, category and comfort mode that AddAccis generates, calculated by the EMS
programs of accim in its Erl interpreter with running means below, within and above the applicability limits: they are
those of the full table of the documentation (``docs/source/html_files/full_setpoint_table.html``); the heating one is
always below the cooling one (until 2026-12-28 those of BRA Rupp NV and AC, 15 and 16, were equal in cold weather with
category 90 and comfort mode 1); and the ventilation setpoint of mixed mode is between them (until that day, with the
static setpoints, it was the comfort temperature of the adaptive model)."""
import itertools
import re
from pathlib import Path

import pytest

from accim.sim.ems import program_lines as pl
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.sim.ems.setast import master_program_lines, subprograms
from accim.sim.ems.standard_lines import BUILT_IN_METRICS
from accim.sim.generation import generates_output_idf
from accim.sim.standards import COMFORT_STANDARDS

TABLE = Path(__file__).resolve().parents[2] / 'docs' / 'source' / 'html_files' / 'full_setpoint_table.html'
#: The running mean outdoor temperatures: from -10 to 45 °C every degree, the limits of the comfort standards among them
METRICS = range(-10, 46)
#: Days of the two seasons, of the cooling season (121 to 273) and of the Mexican standards (122 to 295), and hours of
#: the periods of the setpoints that depend on the hour
DAYS = (15, 121, 180, 285, 300)
HOURS = (3.0, 6.5, 9.0, 18.0, 23.5)
#: The outdoor metric of the adaptive model of each comfort standard (that of the others is PMOT), the names of the
#: metrics in the table, and how far from the metric of the comfort standard the comparison with the table takes the
#: other ones. Until 2026-12-29 the three had the same value, so the test could not see that the table had the running
#: means of 9 and 10 swapped, as accim until its version 1.1.0, and RMOT in 11 and 13
METRIC = {1: 'RMOT', 3: 'RMOT', 23: 'RMOT', **{number: 'Tout_metric' for number in (4, 5, 6, 9, 13, 14, 15, 16, 21)}}
NAMES_IN_THE_TABLE = {'PMOT': 'PMOT', 'RMOT': 'RMOT', '7DRM': 'Tout_metric', '7DWRM': 'Tout_metric'}
APART = {'PMOT': 1.7, 'RMOT': -2.3, 'Tout_metric': 3.1}


def _combinations():
    """The comfort standards, categories and comfort modes of the output IDFs, but those of the custom model and of INT
    Sun2026 SET, whose setpoints are those of a hook."""
    for number, standard in COMFORT_STANDARDS.items():
        if number == 0:
            yield 0, 1, 0
        elif number not in (24, 99) and number < 100:
            for category, mode in itertools.product(standard.categories, standard.comfort_modes):
                if generates_output_idf(number, category, mode):
                    yield number, category, mode


@pytest.fixture(scope='module')
def setpoints():
    """A function that gives the values of the EMS variables of a zone with a comfort standard, category and comfort
    mode, without the tolerance of the setpoints."""
    programs = {'SetAppLimits': pl.set_app_limits_lines(), 'ApplyCAT': pl.apply_cat_lines(),
                'SetComfTemp': pl.set_comf_temp_lines(), 'SetAST_Master': master_program_lines(None),
                **subprograms(None), 'SetVST': pl.set_vst_lines()}
    programs = {name: list(lines) for name, lines in programs.items()}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    given = dict(CATcoolOffset=0, CATheatOffset=0, ACSTtol=0, AHSTtol=0, SetpointAcc=10000, CoolSeasonStart=121,
                 CoolSeasonEnd=274, StaticACST=28, StaticAHST=20, VSToffset=0, MinOToffset=7, VentCtrl=0)

    def calculate(standard, category, mode, metric, day=180, hour=12.0, **others):
        values = dict(given, ComfStand=standard, CAT=category, ComfMod=mode, RMOT=metric, PMOT=metric,
                      Tout_metric=metric, DayOfYear=day, CurrentTime=hour)
        for name, value in {**values, **others}.items():
            erl.set(name, float(value))
        for name in ('SetAppLimits', 'ApplyCAT', 'SetComfTemp', 'SetAST_Master', 'SetVST'):
            erl.run(name)
        return erl.get

    return calculate


def _table_rows():
    """The rows of the table: the texts of its 12 columns, repeated in the rows and columns that each cell spans."""
    cells = {}
    rows = re.findall(r'<tr.*?</tr>', TABLE.read_text(encoding='utf-8'), flags=re.DOTALL)
    for number, row in enumerate(rows):
        column = 0
        for cell in re.finditer(r'<(t[dh])([^>]*)>(.*?)</\1>', row, flags=re.DOTALL):
            text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', cell.group(3)).replace('&nbsp;', ' ')).strip()
            height, width = (int((re.search(rf'{name}="?(\d+)', cell.group(2)) or [0, 1])[1])
                             for name in ('rowspan', 'colspan'))
            while (number, column) in cells:
                column += 1
            for place in itertools.product(range(number, number + height), range(column, column + width)):
                cells[place] = text
            column += width
    return [[cells.get((number, column), '') for column in range(12)] for number in range(len(rows))]


def test_the_summer_of_the_mexican_standards_is_that_of_the_guide(setpoints):
    # The table has a row for each season of 17 to 20, and nothing said their days until 2027-01-01
    page = (TABLE.parents[1] / '4_detailed use.md').read_text(encoding='utf-8')
    [(first, last)] = re.findall(r'In 17 to 20, [^(]*\(days (\d+) to (\d+)\)', page)
    for number in (17, 18, 19, 20):
        winter, summer = (setpoints(number, 80, 3, 24.0, day)('ACST') for day in (15, 180))
        found = [setpoints(number, 80, 3, 24.0, day)('ACST') for day in range(1, 367)]
        assert found == [summer if int(first) <= day <= int(last) else winter for day in range(1, 367)], number


def test_the_note_of_the_table_has_the_weights_of_each_comfort_standard():
    # The comparison of the setpoints does not see them: '7DWRM' is Tout_metric in all. Until 2027-01-01 the note had
    # the weights of EN 15251 for 14, whose α is 0.6
    [note] = re.findall(r'7DWRM: (.*?); WS: ', TABLE.read_text(encoding='utf-8'))
    found = {}
    for weights, standards in re.findall(r'(EN 15251|α = 0\.\d+)[^α]*?ComfStand ([\d, and]+)\)', note):
        for number in re.findall(r'\d+', standards):
            found[int(number)] = weights

    assert found == {number: 'EN 15251' if metric == 'rmot_7day' else f'α = {alpha}'
                     for number, (metric, alpha, _) in BUILT_IN_METRICS.items() if metric != 'ndrm'}


def _expected(text, metrics):
    """The setpoints that a cell of the table allows with the values of the outdoor metrics."""
    text = text.rstrip('*')
    if re.fullmatch(r'\d+-\d+', text):
        # The Spanish building code: a setpoint in the night and another one in the day; from 7:00 to 15:00, no cooling
        return {*(float(part) for part in text.split('-')), 50.0}
    if ';' in text or '/' in text:
        # Those that depend on the hour
        return {float(part) for part in re.findall(r':\s(\d+)(?!\d*:)', text)}
    # The lines of CHN GBT50785 (4 and 5), kept within the limits of the indoor temperature: 'line (20 to 28)'
    text, lowest, highest = re.fullmatch(r'(.*?)(?: \((\d+) to (\d+)\))?', text).groups()
    text = re.sub('|'.join(NAMES_IN_THE_TABLE), lambda name: repr(metrics[NAMES_IN_THE_TABLE[name.group()]]), text)
    value = eval(text)  # noqa: S307 (the arithmetic of the table)
    return {round(value if lowest is None else min(max(value, float(lowest)), float(highest)), 6)}


def test_the_setpoints_are_those_of_the_table_of_the_documentation(setpoints):
    compared, combinations, generated = 0, set(), set(_combinations())
    for row in _table_rows():
        number, _, category, mode, _, season, *texts = row
        if not number.isdigit() or not texts[0] or '?' in ''.join(texts):
            continue
        number = int(number)
        category = {'NA': 1}.get(category) or int(re.match(r'\d+', category).group())
        # A comfort mode only in the standards without others: the ESP CTE (0), and the Chinese ones (3)
        mode = {'NA': 0, '-': 3}.get(mode)
        if mode is None:
            mode = float(row[3]) if '.' in row[3] else int(row[3])
        combinations.add((number, category, mode))
        if (number, category, mode) not in generated:
            continue
        for metric, day, hour in itertools.product(METRICS, DAYS, HOURS):
            if season in ('WS', 'SS'):
                # The winter: out of the cooling season of the zone, with the running mean of ASHRAE 55 (PMOT) below 20
                # °C in the static setpoints of the Brazilian ones, and until 121 and from 296 in the Mexican ones
                winter = {15: metric + APART['PMOT'] < 20, 16: metric + APART['PMOT'] < 20}.get(
                    number, not 121 <= day < 274 if number in (1, 2, 22) else day <= 121 or day > 295)
                if winter != (season == 'WS'):
                    continue
            # Each outdoor metric with a value of its own: the cells say which one they read
            metrics = {name: metric + (0 if name == METRIC.get(number, 'PMOT') else apart)
                       for name, apart in APART.items()}
            get = setpoints(number, category, mode, metric, day, hour, **metrics)
            for name, columns in (('ACST', texts[:3]), ('AHST', texts[3:])):
                column = (metric >= get(f'{name}all')) + (metric > get(f'{name}aul'))
                assert round(get(name), 6) in _expected(columns[column], metrics), (row[:6], name, metric, day, hour)
                compared += 1
    # The table has every combination, and no other one (until 2026-12-29, IND Dhaka had no static setpoints in the
    # code)
    assert generated == combinations
    assert compared > 100000


def test_the_setpoints_never_cross(setpoints):
    narrowest = {}
    for number, category, mode in _combinations():
        for metric, day, hour in itertools.product(METRICS, DAYS, HOURS):
            get = setpoints(number, category, mode, metric, day, hour)
            narrowest[number, category, mode] = min(narrowest.get((number, category, mode), 100.0),
                                                    get('ACST') - get('AHST'))
    # The narrowest bands: 21 to 22 °C in the mornings of the climate zone 8 of Australia, and 21.5 to 23 °C in the
    # winter of the Brazilian standard, with 90 % of acceptability
    assert len(narrowest) == len(set(_combinations())) > 150
    assert {combination: round(width, 6) for combination, width in narrowest.items() if width < 1.75} == {
        **{(number, 90, mode): 1.0 for number in (13, 14) for mode in (0.5, 1.5)},
        **{(number, 90, mode): 1.5 for number in (15, 16) for mode in (0, 1)}}


def test_the_static_setpoints_of_the_brazilian_standard(setpoints):
    # Those of ABNT NBR 16401-2 in winter (the running mean of ASHRAE 55 below 20 °C, the criterion of accim until its
    # version 0.7.6) and in summer. From accim 0.8.0 to 1.1.0, they were 25 and 20 °C always, in both categories
    for number, (category, winter, summer) in itertools.product((15, 16), ((80, (21.0, 23.5), (22.5, 25.5)),
                                                                           (90, (21.5, 23.0), (23.0, 25.0)))):
        for metric in METRICS:
            get = setpoints(number, category, 0, metric)
            assert (get('AHST'), get('ACST')) == (winter if metric < 20 else summer), (number, category, metric)
        # Comfort mode 1 has the same ones out of the applicability limits of the adaptive model
        for metric, expected in ((10, winter), (40, summer)):
            get = setpoints(number, category, 1, metric)
            assert (get('AHST'), get('ACST')) == expected, (number, category, metric)


def test_the_ventilation_setpoint_is_between_the_setpoints(setpoints):
    # With the ventilation controls 0 and 2, the comfort temperature of the adaptive model within its limits, and the
    # middle of the setpoints out of them and with the static setpoints, which do not follow the comfort temperature:
    # until 2026-12-28 it was the comfort temperature with these too, so in summer it was above the cooling setpoint and
    # the windows never opened. In the hours without cooling of ESP CTE (0) and of the comfort mode 1 of 1 and 2 out of
    # their limits, 22.5 °C (:func:`test_the_ventilation_setpoint_of_the_hours_without_cooling`)
    static, beyond = set(), set()
    for number, category, mode in _combinations():
        for metric, day, hour in itertools.product(METRICS, (15, 180), (3.0, 9.0, 18.0)):
            get = setpoints(number, category, mode, metric, day, hour, VSToffset=0.3, VentCtrl=2)
            cooling, heating, comfort = get('roundedACST'), get('roundedAHST'), get('ComfTemp')
            applicable = get('AHSTall') <= metric <= get('ACSTaul')
            # CHN GBT50785 and CHN Yang have a line for each setpoint, and no comfort temperature
            adaptive = mode >= 1 and applicable and number not in (4, 5, 6)
            middle = 22.5 if cooling > 45 else (cooling + heating) / 2
            assert get('VST') == pytest.approx((comfort if adaptive else middle) + 0.3, abs=2e-4), (
                number, category, mode, metric, day, hour)
            assert heating < get('VST') - 0.3 < cooling
            if mode < 1:
                static.add((number, category, mode))
                if applicable and not heating < comfort < cooling:
                    beyond.add((number, category, mode))
            # With the ventilation controls 1 and 3, the heating setpoint
            get = setpoints(number, category, mode, metric, day, hour, VSToffset=0.3, VentCtrl=3)
            assert get('VST') == get('roundedAHST') + 0.3
    # The comfort temperature leaves the static setpoints in most of the comfort standards that have both
    assert {(1, 2, 0), (2, 80, 0), (3, 90, 0), (12, 80, 0), (13, 80, 0.1)} <= beyond and len(static) > 40


@pytest.mark.parametrize('number, category', [(1, 1), (1, 3), (2, 80), (2, 90)])
def test_the_ventilation_setpoint_of_the_hours_without_cooling(setpoints, number, category):
    # Comfort mode 1 has the setpoints of ESP CTE out of the applicability limits, which do not cool from 7 to 15 h
    # (50 °C). The ventilation setpoint is that of ESP CTE too: until 2026-12-29 it was the middle of 20 and 50 °C,
    # so the windows stayed closed up to 35 °C
    hours = (1 / 6, 6 + 5 / 6, 7, 12, 14 + 5 / 6, 15, 22 + 5 / 6, 23, 23 + 5 / 6)
    expected = (22, 22, 22.5, 22.5, 22.5, 22.5, 22.5, 22, 22)
    for control in (0, 2):
        for metric in (5, 40):
            found = [setpoints(number, category, 1, metric, hour=hour, VSToffset=0.5, VentCtrl=control)
                     ('VST') for hour in hours]
            assert found == pytest.approx([value + 0.5 for value in expected], abs=2e-4), (control, metric)
            assert found == pytest.approx([setpoints(0, 1, 0, metric, hour=hour, VSToffset=0.5, VentCtrl=control)
                                           ('VST') for hour in hours], abs=2e-4)
        # Within the limits, the comfort temperature; and the other comfort modes and the ventilation controls 1 and 3
        # do not have those hours
        get = setpoints(number, category, 1, 20, hour=12, VSToffset=0.5, VentCtrl=control)
        assert get('VST') == get('ComfTemp') + 0.5
        for mode in (0, 2, 3):
            get = setpoints(number, category, mode, 5, hour=12, VSToffset=0.5, VentCtrl=control)
            assert get('VST') == pytest.approx((get('roundedACST') + get('roundedAHST')) / 2 + 0.5, abs=2e-4)
    assert setpoints(number, category, 1, 5, hour=12, VSToffset=0.5, VentCtrl=1)('VST') == 20.5
