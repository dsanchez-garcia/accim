"""The tables of the results: the floor area that divides the energy of the whole building, and the days of a run period
that the eio file does not say."""
from accim.data.postprocessing.simulation_csv import Environment, days_of

from .test_table_arguments import DESIGNBUILDER, ZONE_1, ZONE_2, _columns, _table

WHOLE_BUILDING = 'Whole Building:Facility Total HVAC Electricity Demand Rate [W](Hourly)'


def test_the_energy_of_the_building_is_divided_by_the_area_of_the_zones_that_are_not_excluded(tmp_path, monkeypatch):
    """The zones have 10 and 20 m2. Without the values of the blocks and of the building, the table adds them up."""
    columns = {**_columns(DESIGNBUILDER), WHOLE_BUILDING: [600.0, 300.0]}
    divided = {excluded: _table(tmp_path, monkeypatch, columns=columns, normalised_energy_units=True, level=[],
                                level_excluded_zones=list(excluded)).df for excluded in ((), (ZONE_2,), (ZONE_1,))}
    column = 'Whole Building Facility Total HVAC Electricity Demand Rate (Wh/m2)'
    assert {excluded: df[column].tolist() for excluded, df in divided.items()} == {
        (): [20, 10], (ZONE_2,): [60, 30], (ZONE_1,): [30, 15]}


def test_the_days_of_a_run_period_without_their_number():
    """Those from the first one to the last one, which can be of another year."""
    for start, end, days in (((3, 1), (3, 3), [(3, 1), (3, 2), (3, 3)]), ((12, 31), (1, 1), [(12, 31), (1, 1)]),
                             ((7, 4), (7, 4), [(7, 4)])):
        assert days_of(Environment('RUN', 'WeatherFileRunPeriod', start, end)) == days
