# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2025 Daniel Sánchez-García

# accim is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# any later version.

# accim is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

from typing import Tuple, Union

from accim._deprecation import accepts_legacy_kwargs
from accim._stack_level import find_stack_level
from accim.data.postprocessing import (compared_rows, figure_texts, indoor_adaptation, occupant_counts,
                                       optional_output_columns, pmv_index_columns, simulation_csv, table_stages,
                                       zone_geometry)
# The names that other modules and the tests take from here
from accim.data.postprocessing.table_stages import (  # noqa: F401
    DATE_PART_COLUMNS, _AVERAGED_OUTPUTS, _BUILDING_AVERAGE, _LONGER_OUTPUTS, _add_zone_output_levels,
    _averaged_outputs, _longest_name_in, _occupied_zones, _of_output, _rename_and_merge_columns, _replace_names,
    _varies)

_NAME_PARTS = simulation_csv.NAME_PARTS
_name_fields = simulation_csv.name_fields
# The values of the arguments of Table and of its methods that are words
_TABLE_TYPES = ('all', 'energy demand', 'comfort hours', 'temperature', 'custom')
_RESHAPINGS = ('pivot', 'unstack', 'stack', 'multiindex')
_COMPARISON_MODES = ('others compared to baseline', 'baseline compared to others')
# The end of the errors of the rows that nothing tells apart
_SAME_ROWS = ('with the same names and dates, as those of CSV files with the same name in several folders, of run '
              'periods of several years or of the sizing periods.')


def _flag(name: str, value):
    """The value of an argument that is True or False, which can also be 1 or 0, 'true' or 'false', or None (which is
    left as it is, and counts as False).

    :raises ValueError: If it is something else.
    """
    import numbers

    import numpy as np

    from accim.sim.arguments import to_bool

    if value is None:
        return None
    return bool(value) if isinstance(value, (numbers.Real, np.bool_)) and value in (0, 1) else to_bool(value, name)


def _words(name: str, values, valid: tuple) -> list:
    """The value of an argument that is a list of some of the words of ``valid``; a text is a list of one. A text that
    has one of them in it is taken for it, as always ('blocks' for 'block').

    :raises ValueError: If a value has none of them in it.
    """
    values = [values] if isinstance(values, str) else list(values or [])
    wrong = [value for value in values if not any(word in str(value) for word in valid)]
    if wrong:
        raise ValueError(f'{wrong} are not valid {name}. Valid values: {list(valid)}.')
    return values


def _share_y_axis(reference_ax, ax):
    """Share the y-axis of ax with reference_ax (GrouperView.join was removed in matplotlib 3.8)."""
    if ax is reference_ax:
        return
    if hasattr(ax, 'sharey'):  # matplotlib >= 3.3
        ax.sharey(reference_ax)
    else:
        reference_ax.get_shared_y_axes().join(reference_ax, ax)


def _legend_handles(leg):
    """Legend handles (Legend.legendHandles was renamed legend_handles in matplotlib 3.7 and removed in 3.9)."""
    handles = getattr(leg, 'legend_handles', None)
    return handles if handles is not None else leg.legendHandles


def _axis_label(axes: list) -> str:
    """The label of the main y axis of a figure: the names of the data on it (the first item of each list of
    ``data_on_y_main_axis``), each one in a line."""
    return '\n'.join(dict.fromkeys(str(axis[0]) for axis in axes))


def _place_secondary_axes(fig, axes: list, names: list) -> None:
    """Put the secondary y axes of the last column of subplots side by side, each one after the numbers and the label of
    the one before, and widen the figure by the room that they take, so that the subplots keep their width. The label of
    each axis is written once, in the middle of the rows.

    :param axes: The secondary axes of the last subplot of each row, a list for each row.
    :param names: The names of the axes.
    """
    rows = len(axes)
    for name, axis in zip(names, axes[(rows - 1) // 2]):
        # With an even number of rows, at the lower edge of the row above the middle
        axis.set_ylabel(name, y=0.5 if rows % 2 else 0)
    # The layout, which gives the subplots their size and so the axes their numbers
    fig.draw_without_rendering()
    widths = [max(row[k].yaxis.get_tightbbox().x1 - row[k].bbox.x1 for row in axes) / fig.dpi
              for k in range(len(names))]
    gap, position = 0.1, 0  # inches
    for k, width in enumerate(widths):
        for row in axes:
            row[k].spines['right'].set_position(('outward', 72 * position))
            row[k].spines['right'].set_visible(True)
        position += width + gap
    fig.set_figwidth(fig.get_figwidth() + position - widths[0] - gap)


def _zorder(label) -> int:
    """The zorder of the data of a figure: the setpoints, such as 'Adaptive Cooling Setpoint Temperature (°C)' or
    'Cooling Setpoint (aPMV)', are drawn over the other data."""
    return 1 if 'Setpoint' in str(label) else 0


def _joined(df, columns: list):
    """The values of some columns of each row as one text, joined with '[' ('CS_INT EN16798[CM_3')."""
    first, *others = columns
    joined = df[first].astype(str)
    for column in others:
        joined = joined + '[' + df[column].astype(str)
    return joined.rename(None)


def _columns_named(columns, name: str) -> list:
    """The columns that have a name or, if there is none, those whose names contain it, in any case."""
    exact = [column for column in columns if str(column).lower() == name.lower()]
    return exact or [column for column in columns if name.lower() in str(column).lower()]


def _subplot_columns(df, output: str, col, row) -> list:
    """The columns of an output in the subplot of a column and a row of a figure, in the table that generate_fig_data
    makes, whose columns are '<output>[<column of subplots>[<row of subplots>'. The column and the row are those, not
    others whose names contain theirs ('Seville_2050' and 'Seville')."""
    subplot = f'[{col}[{row}'
    of_subplot = {column[:-len(subplot)]: column for column in df.columns if column.endswith(subplot)}
    return [of_subplot[name] for name in _columns_named(of_subplot, output)]


def _in_order(names: list, order: list, argument: str, of_table: list) -> list:
    """The rows or the columns of subplots in the order given, without those that it does not have. A warning says the
    names of the order that the table does not have: a misspelt one left its category out without a message.

    :param names: The rows or the columns of the figure.
    :param of_table: Those of the table, which has those that ``detailed_cols``, ``detailed_rows`` or the baseline take
        out of the figure too.
    :raises ValueError: If the order has none of those of the figure.
    """
    import warnings

    ordered = [name for name in order if name in names]
    if not ordered:
        raise ValueError(f'{argument}={list(order)} has none of the names of the figure: {list(names)}.')
    unknown = [name for name in order if name not in of_table]
    left_out = [name for name in names if name not in order]
    if unknown:
        without = f' The figure is drawn without {left_out}, which the order does not have.' if left_out else ''
        warnings.warn(f'{argument} has names that the table does not have: {unknown}.{without}', UserWarning,
                      stacklevel=find_stack_level())
    return ordered


def _draw_best_fit(ax, x, y, degree: int, color, linestyle, linewidth: float, background_linewidth: float,
                   zorder: int) -> None:
    """Draw the polynomial of a degree that best fits the points that have a value on both axes."""
    import matplotlib.patheffects as pe
    import numpy as np
    from sklearn.linear_model import LinearRegression
    from sklearn.preprocessing import PolynomialFeatures

    x, y = x.to_numpy(dtype=float), y.to_numpy(dtype=float)
    complete = ~(np.isnan(x).any(axis=1) | np.isnan(y).any(axis=1))
    if not complete.any():
        return
    x, y = x[complete], y[complete]
    if degree > 1:
        # A curve needs its points from left to right
        order = np.argsort(x[:, 0], kind='stable')
        x, y = x[order], y[order]
    powers = PolynomialFeatures(degree=degree, include_bias=False).fit_transform(x)
    ax.plot(x, LinearRegression().fit(powers, y).predict(powers), color=color, linestyle=linestyle,
            linewidth=linewidth, zorder=zorder,
            path_effects=[pe.Stroke(linewidth=background_linewidth, foreground='0'), pe.Normal()])


def _set_date_ticks(ax, dates, frequency: str) -> None:
    """Write the dates of a time axis (day/month): the first day of each month or, if the period has less than two of
    them, the days or the hours that matplotlib chooses."""
    import matplotlib.dates as mdates
    import pandas as pd

    first, last = dates.min(), dates.max()
    if frequency == 'monthly' or first == last or len(pd.date_range(first.normalize(), last, freq='MS')) > 1:
        locator, date_format = mdates.MonthLocator(), '%d/%m'
    else:
        # From three days on, no ticks within a day
        locator = mdates.AutoDateLocator(minticks=3)
        date_format = '%d/%m' if last - first >= pd.Timedelta(days=3) else '%d/%m %H:%M'
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.DateFormatter(date_format))
    ax.tick_params(axis='x', labelrotation=90)


def _row_dates(df, frequency: str):
    """The date of each row of a table, from its columns 'Month', 'Day', 'Hour' (the hour in which it begins) and
    'Minute' (that at which it ends): the end of the hours and of the timesteps, the beginning of the days and the first
    day of the months. The dates of EnergyPlus have no year: it is 1900, or 1904, a leap year, if there is a 29
    February.

    :return: The dates, or None if a row has no date.
    """
    import pandas as pd

    parts = {'monthly': ['Month'], 'daily': ['Month', 'Day'], 'hourly': ['Month', 'Day', 'Hour'],
             'timestep': ['Month', 'Day', 'Hour', 'Minute']}[frequency]
    if any(part not in df.columns for part in parts):
        return None
    numbers = pd.DataFrame({part: pd.to_numeric(df[part].astype(str), errors='coerce') for part in parts})
    if numbers.isna().any(axis=None):
        return None
    day = numbers['Day'] if 'Day' in parts else 1
    leap = 'Day' in parts and ((numbers['Month'] == 2) & (day == 29)).any()
    dates = pd.to_datetime(pd.DataFrame({'year': 1904 if leap else 1900, 'month': numbers['Month'], 'day': day}),
                           errors='coerce')
    if dates.isna().any():
        return None
    if frequency == 'hourly':
        dates = dates + pd.to_timedelta(numbers['Hour'] + 1, unit='h')
    elif frequency == 'timestep':
        # The timestep that ends an hour has the minute 00
        minutes = numbers['Minute'].where(numbers['Minute'] > 0, 60)
        dates = dates + pd.to_timedelta(numbers['Hour'] * 60 + minutes, unit='min')
    return dates


def _running_mean_outputs(comfort_standards, comfort_modes) -> list:
    """
    The running mean outdoor temperatures that the adaptive setpoints of some simulations use, as in the names of the
    columns of Table: 'EN16798-1' (that of CEN 15251 in EnergyPlus, RMOT in the EMS programs of accim) and 'ASHRAE 55'
    (the prevailing mean outdoor temperature, PMOT), from their comfort standards and comfort modes as in the
    columns ComfStand and ComfMod ('CS_INT EN16798', 'CM_3'...). The static setpoints use neither, but for those of the
    IND IMAC comfort standards and IND Dhaka (a line of PMOT) and of BRA Rupp (whose season is that of PMOT). The
    adaptive setpoints of the comfort standards whose mean EnergyPlus does not calculate (IND IMAC R 7DRM, for instance:
    :data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`) use the outdoor metric that the EMS calculates:
    'Tout_metric', the beginning of the name of its column (``Tout_metric (°C)``,
    :mod:`accim.data.postprocessing.optional_output_columns`).
    """
    from accim.sim.ems.setpoint_lines import SETPOINT_LINES
    from accim.sim.standards import COMFORT_STANDARDS

    numbers = {f'CS_{standard.label}': number for number, standard in COMFORT_STANDARDS.items()}
    metric = optional_output_columns.OUTDOOR_METRIC
    variables = set()
    for standard, mode in set(zip(comfort_standards, comfort_modes)):
        try:
            mode = None if str(mode) == 'CM_X' else float(str(mode)[3:])
        except ValueError:
            continue
        lines = ' '.join(SETPOINT_LINES.get((numbers.get(standard), mode), ()))
        variables.update(variable for variable in ('RMOT', 'PMOT', metric) if variable in lines)
    return [name for variable, name in (('RMOT', 'EN16798-1'), ('PMOT', 'ASHRAE 55'), (metric, metric))
            if variable in variables]


class Table:
    """Generates a table or dataframe using the EnergyPlus simulation
    results CSV files of a folder (``path``; the working folder by default).

    It asks nothing: what it needs and does not get is an error that says what to give. The rows of the sizing
    periods (the design days) that the CSV files may have are left out, and the outputs in W are turned into the
    energy of each row, whatever the frequency of the files (:mod:`accim.data.postprocessing.simulation_csv`).

    The names of the CSV files are those that run_ep gives the simulations, '<IDF>[<EPW>.csv': those of the output IDFs
    of AddAccis give the columns Model, ComfStand, CAT... NameSuffix and EPW; those of other IDFs, such as the IDFs with
    the setpoints based on the PMV ('TestModel_aPMV[Seville.csv'), give Model and EPW, and the other columns are not
    applicable ('CS_X', 'CA_X'...).

    :param datasets: A list of strings. The strings are the names of the CSV files
        that you want to work with, in ``path`` (or their paths). None or an empty list for all the CSV files of
        ``path`` but those that are not the outputs of a simulation ('...Table.csv', '...Meter.csv', '...Zsz.csv',
        '...Ssz.csv'... and those that Table writes). A file that is twice in the list is read once. The names of the
        simulations are those of their files, so a warning names the files with the same name in several folders, which
        the table cannot tell apart.
    :type datasets: list
    :param source_concatenated_csv_filepath: A string used as the filepath to read the
        previously concatenated csv file with the argument concatenated_csv_name. The file has the rows that the version
        of accim that wrote it calculated: write again those of accim 1.1.0 or earlier, which added up over time outputs
        that are averaged now (``frequency_agg_func``) and took the outputs in W as Wh at any frequency
        (``source_frequency``). Only their floor areas are corrected (``halved_floor_areas``).
    :type source_concatenated_csv_filepath: str
    :param source_frequency: The frequency of the outputs of the CSV files to read:
        'timestep', 'hourly', 'daily', 'monthly' or 'runperiod'. If a CSV file has outputs at several frequencies,
        only its columns of this one are read, and only the rows that have them (since accim 1.2.0; before, the
        other columns stayed unless ``standard_outputs`` was True, and their rows had no values). With 'timestep',
        the rows of the timesteps that end within an hour belong to it when they are aggregated (the timestep that
        ends at 01:00 is of the hour 00:00-01:00). The outputs in W are turned into energy with the hours of each
        row (since accim 1.2.0; before, they were taken as Wh whatever the frequency, so the energy of timestep
        files was as many times too high as timesteps an hour has, and that of daily, monthly and run period files
        24, about 730 and 8760 times too low).
    :type source_frequency: str
    :param frequency: Rows will be aggregated based on this frequency.
        String can be 'timestep', 'hourly', 'daily', 'monthly' or 'runperiod'.
        For instance, if 'daily', hourly or timesteply rows will be aggregated in days.
        String can be 'timestep', 'hourly', 'daily', 'monthly' or 'runperiod'.
    :type frequency: str
    :param frequency_agg_func: Aggregates the rows based on the defined
        frequency by sum or mean. Can be 'sum' (the default) or 'mean'. Whatever it is, the outputs that are not
        amounts are averaged: the temperatures, the PMV and the other outputs that Table has always averaged, and,
        since accim 1.2.0, any output with intensive units (C, %, ach, m/s, W/W...), the values of the schedules and
        the outputs of EnergyPlus and of accim without units (the opening factors of the windows, the number of
        occupants, the part load ratios...) but the numbers of iterations; before, 'sum' added them up. The hour
        counters of accim have units (H), and are added up. An output without units of an EMS program that is not of
        accim gets ``frequency_agg_func``, since the CSV file does not say what it is
        (:func:`accim.data.postprocessing.simulation_csv.is_averaged`). In the CSV files of the models of accim 1.1.0
        or earlier, the occupants of each zone of the ACCIS (``People Occupant Count_<zone>``) are the sum of the
        timesteps of each row, not their mean, but in the rows of a timestep. Table finds it out from the IDF beside
        each CSV file, and divides them by those timesteps, with a warning
        (:func:`accim.data.postprocessing.occupant_counts.correct_occupant_counts`); those of the files that cannot be
        checked are left as they are, with a warning that names them.
    :type frequency_agg_func: str
    :param standard_outputs: Used to consider only standard outputs from accim.
        It can be True or False. The outputs of the setpoints based on the PMV (the aPMV, the ePMV...) are standard
        outputs, and so are the setpoint schedules of the zones, ``AHST_Sch`` and ``ACST_Sch`` (since accim 1.2.0;
        before, they were left out because EnergyPlus writes their names in capitals).
    :type standard_outputs: bool
    :param output_cols_to_keep: A list of columns from EnergyPlus Output:Variable.
        Used to remove all other columns from EnergyPlus Output:Variable objects
        except the ones specified in this list.
    :type output_cols_to_keep: list
    :param concatenated_csv_name: Used as the name for the concatenated csv file.
    :type concatenated_csv_name: str
    :param idf_path: The path of the IDF used for the simulations, from which the zones of the building are read.
        None for the IDF beside the first CSV file, named like it up to its last '[' (as the files that
        :func:`accim.run.run_ep` leaves beside the IDFs).
    :type idf_path: path-like
    :param drop_nan: If True, drops the rows with NaNs before
        exporting the CSV using concatenated_csv_name.
    :type drop_nan: bool
    :param level: A list of strings. Strings can be 'block' and/or 'building'.
        Used to create columns with block or building values.
    :type level: list
    :param level_agg_func: A list of strings. Strings can be 'sum' and/or 'mean'.
        Used to create the columns for levels preciously stated by summing and/or averaging the values of the zones.
        The energy of a zone is that of all its coils or units, so the mean of an energy is that of a zone (since
        accim 1.2.0; before, the means of 'Total Energy Demand' and 'Total Energy Consumption' were those of the
        columns of the cooling and of the heating, half of it). 'Total Energy Demand' adds the loads of the cooling
        and heating coils, and 'Total Energy Consumption' the electricity of the VRF outdoor units that accim adds.
    :type level_agg_func: list
    :param level_excluded_zones: A list of strings.
        Strings must be the occupied zones excluded from level computations, as in ``occupied_zone_list``. None
        or an empty list to exclude none (since accim 1.2.0; before, None asked for them); a zone that is not an
        occupied zone is an error.
    :type level_excluded_zones: list
    :param block_zone_hierarchy: A dictionary {block: [zones]}, for the occupied zones whose names do not
        have the pattern 'block:zone' of DesignBuilder, each in one block. It may also have the zones of the model
        that are not occupied, such as the corridors: those without outputs are left out. In models without
        SpaceLists, a zone that is not occupied but has outputs counts as the occupied ones in the values of the block
        and of the building, but not in their floor area (``level_excluded_zones`` leaves it out). A name that is not a
        zone of the model is an error. Without this argument, a model with such zones is
        an error that names them (since accim 1.2.0; before, Table asked for the blocks and their zones).
        In models with SpaceLists, a zone with one occupant instance placed through a SpaceList named like the
        Space Type of its space (the conventions of OpenStudio) is named after its space, and the other zones,
        such as those of several spaces, after the zone; the zones whose names already have the pattern
        'block:zone' keep them. The outputs of the occupants of a zone with several occupant instances are
        merged into one column: their mean for the outputs that Table averages (such as the running mean outdoor
        temperature, PMV and PPD), and their sum for the others and for the number of occupants.
    :type block_zone_hierarchy: dict
    :param split_epw_names: It splits the EPW name into Country_City_RCPscenario-Year format.
        To be used if EPWs do have been previously renamed with rename_epw_files(). Names with other parts are
        read as far as they can be (:func:`accim.data.postprocessing.simulation_csv.split_epw_name`): the scenario
        and the year as two parts ('Seville_ssp245_2050'), or no country ('Seville_Present').
    :type split_epw_names: bool
    :param normalised_energy_units: A bool, can be True or False.
        Used to show Wh or Wh/m2 units. If True, the energy of each zone is divided by the floor area of the
        zone, and the block and building totals by the floor area of the occupied zones of the block or the
        building. The floor areas are the EMS outputs ``Zone Floor Area`` of AddAccis or, for the simulations whose CSV
        files do not have them (those of the setpoints based on the PMV, and those of
        ``output_type='simplified'``), those of the eio file of the simulation, if it is beside its CSV file (since
        accim 1.2.0); the block and building totals per m2 of the simulations without either have no value. With
        ``concatenated_csv_name``, give ``idf_path`` too for the simulations of the setpoints based on the PMV,
        whose occupied zones are found in the IDF. The energy of the zones without a floor area in the CSV file, and
        that of the equipment of no zone, is not divided, and the units of their columns are Wh or kWh (since accim
        1.2.0; before, they said Wh/m2 or kWh/m2). The zones that the model of ``idf_path`` counts several times (the
        ``Multiplier`` of the zone times the ``Zone List Multiplier`` of its ``ZoneGroup``) count as many times in the
        sums and means of the block and of the building, in their floor areas and in the floor area that the
        electricity of the whole building is divided by; the columns of each zone, its energy too, are those of
        one zone (EnergyPlus gives the energy of its coils, VRF units and other equipment for all of them: it is divided
        by the multiplier).
    :type normalised_energy_units: bool
    :param halved_floor_areas: Whether the CSV files hold half the floor area and half the air volume of the zones,
        as those of the models generated with accim 0.5.0 to 1.1.0 do (their EMS outputs ``Zone Floor Area`` and
        ``Zone Air Volume``, which the energy is divided by). None (the default) to find out for each CSV file from
        the eio file or the IDF of its simulation, if either is beside it
        (:func:`accim.data.postprocessing.zone_geometry.check_geometry_outputs`): the halved ones are multiplied by 2,
        with a warning. The IDF is not believed if it was modified after the CSV file was written, nor if its outputs
        add up the timesteps (accim 0.3.0 to 0.4.1); the files that cannot be checked are left as they are, with a
        warning that names them. True to multiply them by 2 in every file, for the CSV files of those versions that
        have neither file beside them; False to leave them as they are, without a warning. A concatenated CSV file
        (``source_concatenated_csv_filepath``) has the halves if accim 1.1.0 or earlier wrote it: with None, the
        floor areas of each of its simulations are compared with those of its eio file, if it is beside the
        concatenated file, or else with those of the zones of the model of ``idf_path``, also if it is of a model with
        another name, unless that gives something else than for the simulations of that model, as with another building
        (:func:`accim.data.postprocessing.zone_geometry.correct_concatenated_geometry`). The attribute
        ``geometry_checks`` has what was found for each file, or for each simulation of the concatenated file.
    :type halved_floor_areas: bool
    :param rename_cols: A bool, can be True or False.
        Used to keep the original name of EnergyPlus outputs or rename them for understanding
        purposes. The outputs of the zones of the setpoints based on the PMV are named as in section 4.7.3 of the
        detailed use: 'EMS:aPMV_Block1_Zone1 [](Hourly)' is 'Block1:Zone1_aPMV', and
        'EMS:aPMV Cooling Setpoint_Block1_Zone1 [](Hourly)', 'Block1:Zone1_Cooling Setpoint (aPMV)'.
    :type rename_cols: bool
    :param energy_units_in_kwh: A bool, can be True or False.
        If True, energy units will be in kWh or kWh/m2,
        otherwise these will be in Wh or Wh/m2.
    :type energy_units_in_kwh: bool
    :param name_export_rows_with_nan: This parameter shouldn't be generally used.
        A string used as a name to export a xlsx file with the rows with NaNs.
        Used only to check the rows with NANs.
        (Its name was name_export_rows_with_NaN before accim 1.0.0.)
    :type name_export_rows_with_nan: str
    :param name_export_rows_not_corr_agg: This parameter shouldn't be generally used.
        A string used as a name to export a xlsx file with the rows not correctly aggregated.
        Used only to check the aggregations are correct.
    :type name_export_rows_not_corr_agg: str
    :param long_term_indicators: True to calculate the indicators of the long-term thermal discomfort of
        CEN/TR 16798-2:2019, Annex D, of each simulation, for each occupied zone and the building, in the attribute
        ``long_term_indicators`` (:func:`accim.data.postprocessing.long_term_discomfort.table_indicators`): the
        occupied hours above the upper limit and below the lower limit (the warm and cold periods of Method A) and
        their percentages, and the degree hours above and below (Method B), with the setpoints without the tolerance
        of the ACCIS as the limits. It needs ``frequency`` 'timestep' or 'hourly', and the operative temperature, the
        setpoints without the tolerance and the occupied hours of each zone (the standard outputs of AddAccis). False
        by default (since accim 1.2.0). They are not the outputs that the EMS counts with
        ``report_long_term_discomfort`` (:mod:`accim.sim.ems.long_term_discomfort`), which compare the operative
        temperature of the previous timestep with the setpoints of each timestep, whereas these compare those of the
        same row (with hourly rows, the means of the hour; finding D1-1 of the review of accim 1.2.0).
    :type long_term_indicators: bool
    :param indoor_adaptation_indicators: True to calculate the indicators of the adaptation to the indoor climate of
        each simulation (task F3 of block F of accim 1.2.0), for each occupied zone and the building, in the attribute
        ``indoor_adaptation_indicators``, with the defaults of
        :func:`accim.data.postprocessing.indoor_adaptation.table_indicators` (which takes the table, ``Table.df``, and
        its other arguments): the occupied hours within the causal SET band of Sun, Brager & Schiavon (2026), with the
        SET of the Pierce model of EnergyPlus, the overcooled hours of the cooling season (below 22 °C), the running
        mean indoor temperature and the neutral temperature by exposure of Parkinson, de Dear & Brager (2020), the
        cooling effect of ASHRAE 55 and the hours limited by the limiter of the drift of the setpoints. It needs
        ``frequency`` 'timestep' or 'hourly' and the operative temperature and the occupied hours of each zone (the
        standard outputs of AddAccis); the SET and the cooling effect are those of
        :func:`accim.sim.people.add_thermal_comfort_outputs`. False by default.
    :type indoor_adaptation_indicators: bool
    :param path: The folder of the CSV files; None for the working folder.
    :type path: path-like
    :param sizing_periods: True to keep the rows of the sizing periods (the design days) of the CSV files of the
        models that simulate them; False (the default) to leave them out, so that they are not part of the sums and
        means of the run period (since accim 1.2.0; before, they were). The eio file of each simulation, beside its
        CSV file, says which environments were simulated and when; without it, the rows that follow each other in
        time are taken for an environment, and the environments of one whole day for design days (see
        :func:`accim.data.postprocessing.simulation_csv.read_simulation_csv` for what cannot be told then). The
        attribute ``sizing_period_rows`` has the rows left out of each file, and ``csv_notes`` what could not be
        found out about the rows of each one.
    :type sizing_periods: bool
    :param verbose: False not to print the rows with missing values, those that do not aggregate a whole period
        and the columns of energy that could not be divided by a floor area.
    :type verbose: bool
    :ivar df: The pandas DataFrame instance.
        It is modified when method ``format_table`` is called.
    :ivar df_backup: The full pandas DataFrame instance resulting from class ``Table``.
        It is not modified, so can be used to revert the DataFrame instance to its initial state.
    :ivar cols_for_multiindex: The list of columns (or variables) that change in the dataset.
        These represent the variables that might be interesting to study, and therefore,
        the variables that are suggested to used in arguments
        ``vars_to_gather``, ``vars_to_gather_cols`` or ``vars_to_gather_rows``.
    :ivar wrangled_df_unstacked: The resulting pandas DataFrame after calling the
        method ``wrangled_table`` with ``reshaping='unstack'``
    :ivar wrangled_df_stacked: The resulting pandas DataFrame after calling the
        method ``wrangled_table`` with ``reshaping='stack'``
    :ivar wrangled_df_multiindex: The resulting pandas DataFrame after calling the
        method ``wrangled_table`` with ``reshaping='multiindex'``
    :ivar wrangled_df_pivoted: The resulting pandas DataFrame after calling the
        method ``wrangled_table`` with ``reshaping='pivot'``
    :ivar arguments: A dictionary with the arguments with which the table was made.
    :ivar geometry_checks: What was found about the floor areas and air volumes of each CSV file, or of each simulation
        of a concatenated one (see ``halved_floor_areas``), and which of them were taken from its eio file
        (``from_eio``; :class:`accim.data.postprocessing.zone_geometry.GeometryCheck`).
    :ivar occupant_checks: What was found about the numbers of occupants of the zones of each CSV file, and whether they
        were divided by the timesteps of each row (see ``frequency_agg_func``;
        :class:`accim.data.postprocessing.occupant_counts.OccupantCheck`). An empty list in the tables of
        ``source_concatenated_csv_filepath``, whose numbers are those of the table that wrote the file.
    :ivar sizing_period_rows: ``{CSV file: rows}``, the rows of the sizing periods left out of each file.
    :ivar csv_notes: ``{CSV file: notes}``, what could not be found out about the rows of a file (an eio file that
        is not that of its rows, design days that cannot be told from the run period, a run period whose days are not
        known), which a warning also says.
    :ivar rows_with_nan: The rows of the table, before its columns are named, that have no value in some column.
    :ivar rows_not_fully_aggregated: The rows that do not aggregate the rows of a whole hour, day, month or year,
        as in run periods that do not cover whole ones (their column ``count`` has the rows of each).
    :ivar type_of_table: The ``type_of_table`` of the last call to ``format_table`` (and ``custom_cols``, its
        ``custom_cols``).
    :ivar long_term_indicators: With ``long_term_indicators=True``, a DataFrame with a row for each simulation and the
        indicators of the long-term thermal discomfort of each occupied zone and of the building (``<zone>_Hours Above
        Upper Limit (h)``, ``Building_Degree Hours Below Lower Limit (Kh)``...).
    :ivar indoor_adaptation_indicators: With ``indoor_adaptation_indicators=True``, a DataFrame with a row for each
        simulation and the indicators of the adaptation to the indoor climate of each occupied zone and of the building
        (``<zone>_Hours In Causal Band (h)``, ``Building_Overcooling Hours (h)``...).

    The method ``save`` saves the table in a pickle file, which ``Table.load`` reads to resume the session without
    reading the CSV files again, and in a JSON file that can be read.
    """

    @accepts_legacy_kwargs({'name_export_rows_with_NaN': 'name_export_rows_with_nan'})
    def __init__(
        self,
        datasets: list = None,
        source_concatenated_csv_filepath: str = None,
        source_frequency: str = None,
        frequency: str = None,
        frequency_agg_func: str = None,
        standard_outputs: bool = None,
        output_cols_to_keep: list = None,
        concatenated_csv_name: str = None,
        idf_path: str = None,
        level: list = None,
        level_agg_func: list = None,
        level_excluded_zones: list = None,
        block_zone_hierarchy: dict = None,
        split_epw_names: bool = False,
        normalised_energy_units: bool = True,
        rename_cols: bool = True,
        energy_units_in_kwh: bool = True,
        drop_nan: bool = False,
        name_export_rows_with_nan: str = None,
        name_export_rows_not_corr_agg: str = None,
        long_term_indicators: bool = False,
        indoor_adaptation_indicators: bool = False,
        halved_floor_areas: bool = None,
        path: str = None,
        sizing_periods: bool = False,
        verbose: bool = True,
    ):
        """
        Constructor method
        """
        # The arguments of the table, which its JSON file shows (see save), in the order of the signature: until
        # Python 3.10, locals() has the arguments that the nested functions below use after all the others
        import inspect
        values = locals()
        code = inspect.currentframe().f_code
        arguments = {name: values[name]
                     for name in code.co_varnames[1:code.co_argcount + code.co_kwonlyargcount]}
        import copy
        import os
        import warnings

        import pandas as pd

        from accim.sim.accis import load_idf

        self.arguments = copy.deepcopy(arguments)
        datasets = list(datasets or [])
        level = _words('level', level, ('block', 'building'))
        level_agg_func = _words('level_agg_func', level_agg_func, ('sum', 'mean'))
        (standard_outputs, split_epw_names, normalised_energy_units, rename_cols, energy_units_in_kwh, drop_nan,
         long_term_indicators, indoor_adaptation_indicators, halved_floor_areas, sizing_periods, verbose) = (
            _flag(name, arguments[name]) for name in (
                'standard_outputs', 'split_epw_names', 'normalised_energy_units', 'rename_cols', 'energy_units_in_kwh',
                'drop_nan', 'long_term_indicators', 'indoor_adaptation_indicators', 'halved_floor_areas',
                'sizing_periods', 'verbose'))

        if source_concatenated_csv_filepath is not None:
            # The name of a file of concatenated_csv_name says how it was made
            for part in os.path.basename(str(source_concatenated_csv_filepath)).split('['):
                key, _, value = part.partition('-')
                if key == 'srcfreq':
                    source_frequency = value
                elif key == 'freq':
                    frequency = value
                elif key == 'frequency_agg_func':
                    frequency_agg_func = value
                elif key == 'standard_outputs':
                    standard_outputs = value == 'True'
        frequency_agg_func = frequency_agg_func or 'sum'
        simulation_csv.check_frequencies(source_frequency, frequency)
        if frequency_agg_func not in ('sum', 'mean'):
            raise ValueError(f"frequency_agg_func={frequency_agg_func!r} is not valid: it can be 'sum' or 'mean'.")
        for name, wanted in (('long_term_indicators', long_term_indicators),
                             ('indoor_adaptation_indicators', indoor_adaptation_indicators)):
            if wanted and frequency not in ('timestep', 'hourly'):
                raise ValueError(f"{name} needs the rows of each timestep or hour (frequency 'timestep' or "
                                 f"'hourly'), not frequency {frequency!r}.")

        self.frequency = frequency
        self.source_frequency = source_frequency
        self.normalised_energy_units = normalised_energy_units
        self.split_epw_names = split_epw_names
        self.rename_cols = rename_cols
        # The timesteps of each hour of the CSV files of timestep outputs (found when they are read)
        timesteps_per_hour = 1
        # The model of idf_path, read when it is first needed
        building = None

        # Step: the rows of the simulations at the frequency of the table, from their CSV files or from a file made
        # before with concatenated_csv_name
        if source_concatenated_csv_filepath is None:
            files = simulation_csv.find_csv_files(datasets, path)
            if idf_path is None and concatenated_csv_name is None:
                idf_path = zone_geometry.file_beside(files[0], '.idf')
            averaged = _averaged_outputs()

            def wanted(columns):
                return table_stages.wanted_outputs(columns, source_frequency, bool(standard_outputs),
                                                   output_cols_to_keep)

            def wanted_or_geometry(columns):
                # The floor areas and air volumes are checked even if the table does not keep them
                return wanted(columns) + list(zone_geometry.geometry_columns(columns))

            def zones_of_model():
                nonlocal building
                if building is None and idf_path is not None:
                    building = load_idf(idf_path)
                return {} if building is None else table_stages.zones_of_ems_suffixes(building)

            tables, row_hours, geometry_checks, occupant_checks, sizing_period_rows, csv_notes = [], [], [], [], {}, {}
            for file in files:
                raw = simulation_csv.read_columns(file, source_frequency, wanted_or_geometry)
                # The floor areas and air volumes of the zones, which the models of accim 0.5.0 to 1.1.0 report halved
                raw, geometry_check = zone_geometry.correct_geometry_outputs(raw, file, halved=halved_floor_areas)
                simulation = simulation_csv.read_simulation_csv(file, source_frequency,
                                                                only_run_period=not sizing_periods, table=raw)
                simulation.rows = table_stages.keep_outputs(simulation.rows, source_frequency, bool(standard_outputs),
                                                            output_cols_to_keep)
                # Those that the simulation does not report, from its eio file
                simulation.rows, geometry_check = zone_geometry.add_missing_geometry(
                    simulation.rows, geometry_check, simulation_csv.FREQUENCY_TOKENS[source_frequency],
                    zones_of_model, wanted)
                geometry_checks.append(geometry_check)
                # The numbers of occupants of the zones, which the models of accim 1.1.0 or earlier add up over the
                # timesteps
                simulation, occupant_check = occupant_counts.correct_occupant_counts(simulation, file)
                occupant_checks.append(occupant_check)
                timesteps_per_hour = max(timesteps_per_hour, simulation.timesteps_per_hour)
                if simulation.sizing_rows:
                    sizing_period_rows[os.path.basename(file)] = simulation.sizing_rows
                if simulation.notes:
                    csv_notes[os.path.basename(file)] = simulation.notes
                table = simulation_csv.aggregate_rows(
                    simulation, frequency, frequency_agg_func, averaged=averaged,
                    constant=table_stages.constant_columns(simulation.rows.columns),
                    rates=table_stages.rate_columns(simulation.rows.columns), keep_hours=True)
                row_hours.append(table.pop(simulation_csv.HOURS))
                # Joined, not inserted: in a table of hundreds of columns, pandas warns of each column inserted
                tables.append(pd.concat([table, pd.Series(os.path.basename(file), index=table.index, name='Source')],
                                        axis=1))
            df = pd.concat(tables)
            row_hours = pd.concat(row_hours, ignore_index=True)
            self.geometry_checks = geometry_checks
            self.occupant_checks = occupant_checks
            self.sizing_period_rows = sizing_period_rows
            self.csv_notes = csv_notes
            if csv_notes:
                # One warning, with the files of each thing that could not be found out
                by_note = {}
                for name, notes in csv_notes.items():
                    for note in notes:
                        by_note.setdefault(note, []).append(name)
                warnings.warn('Table could not find out everything about the rows of some CSV files (the attribute '
                              'csv_notes has it for each file). '
                              + ' '.join(f'In {len(names)} of them, {note}: {", ".join(names[:3])}'
                                         + (f' and {len(names) - 3} more.' if len(names) > 3 else '.')
                                         for note, names in by_note.items()), UserWarning,
                              stacklevel=find_stack_level())
            for message in (simulation_csv.same_names_warning(files),
                            zone_geometry.geometry_warning(geometry_checks),
                            occupant_counts.occupants_warning(occupant_checks)):
                if message:
                    warnings.warn(message, UserWarning, stacklevel=find_stack_level())
        else:
            # The file has the columns of the table above, after its index; the parts of the dates are read as text
            # ('01'), as in the CSV files of the simulations
            header = {str(name).strip() for name in pd.read_csv(source_concatenated_csv_filepath, nrows=0).columns}
            missing = [name for name in ('Source', 'count') if name not in header]
            if missing:
                raise ValueError(
                    f'{source_concatenated_csv_filepath} has no column {" nor ".join(map(repr, missing))}, so it is '
                    f'not a file that concatenated_csv_name writes, or another program saved it with other separators: '
                    f'the columns have to be separated by commas and the decimals by points.')
            df = pd.read_csv(filepath_or_buffer=source_concatenated_csv_filepath, index_col=0,
                             dtype={part: str for part in DATE_PART_COLUMNS})
            df = df.reset_index(drop=True)
            # The files of earlier versions have them as numbers ('1')
            for part in ('Month', 'Day', 'Hour', 'Minute', 'Second'):
                if part in df.columns:
                    df[part] = df[part].str.zfill(2)

            def areas_of_model():
                nonlocal building
                if building is None and idf_path is not None:
                    building = load_idf(idf_path)
                return {} if building is None else table_stages.floor_areas_of_ems_suffixes(building)

            # accim 1.1.0 and earlier wrote the floor areas of the CSV files of the simulations as they were
            df, self.geometry_checks = zone_geometry.correct_concatenated_geometry(
                df, source_concatenated_csv_filepath, areas_of_model, halved=halved_floor_areas, idf_path=idf_path)
            message = zone_geometry.geometry_warning(self.geometry_checks, source_concatenated_csv_filepath)
            if message:
                warnings.warn(message, UserWarning, stacklevel=find_stack_level())
            self.occupant_checks, self.sizing_period_rows, self.csv_notes = [], {}, {}
            row_hours = None
        df = df.rename(columns=lambda name: name.strip())

        # Step: the rows with missing values, and those that do not aggregate a whole period
        rows_with_nan = df[df.isna().any(axis=1)]
        rows_per_hour = timesteps_per_hour if source_frequency == 'timestep' else 1
        not_fully_aggregated = table_stages.rows_not_fully_aggregated(df, frequency, source_frequency, rows_per_hour)
        if not_fully_aggregated is None:
            not_fully_aggregated = df.iloc[0:0]
        self.rows_with_nan = rows_with_nan
        self.rows_not_fully_aggregated = not_fully_aggregated
        export_name = f'[source_freq-{source_frequency}[freq-{frequency}['
        if len(rows_with_nan) > 0:
            if verbose:
                print('The following rows have no value (NaN) in some column, as those of the CSV files that lack '
                      'outputs that other files have:')
                print(rows_with_nan)
            if name_export_rows_with_nan is not None:
                rows_with_nan.to_excel(f'{name_export_rows_with_nan}{export_name}Rows_with_NaNs.xlsx')
        if len(not_fully_aggregated) > 0:
            if verbose:
                print('The following rows do not aggregate the rows of a whole hour, day, month or year (as in run '
                      'periods that do not cover whole ones); their column Count has the rows of each:')
                print(not_fully_aggregated)
            if name_export_rows_not_corr_agg is not None:
                not_fully_aggregated.to_excel(f'{name_export_rows_not_corr_agg}{export_name}Rows_not_corr_agg.xlsx')

        if concatenated_csv_name is not None:
            if drop_nan:
                df = df.dropna(axis='columns', how='all')
                df = df.dropna(axis='index', how='any')
            csv_name = (f'{concatenated_csv_name}[srcfreq-{source_frequency}[freq-{frequency}'
                        f'[frequency_agg_func-{frequency_agg_func}[standard_outputs-{standard_outputs}[')
            df.to_csv(f'{csv_name}CSVconcatenated.csv')
            if len(rows_with_nan) > 0:
                rows_with_nan.to_csv(f'{csv_name}Rows_with_NaNs.csv')
            if len(not_fully_aggregated) > 0:
                not_fully_aggregated.to_csv(f'{csv_name}Rows_not_corr_agg.csv')
            return

        # Step: the zones of the model, and the columns named after them
        if idf_path is None:
            raise ValueError(
                "Table needs idf_path, the path of one of the IDFs of the simulations, to find the zones of the "
                "building: Table(..., idf_path='path/to/model.idf')."
            )
        if building is None:
            building = load_idf(idf_path)
        df, zones = table_stages.find_zones(df, building, block_zone_hierarchy)
        zones.exclude(level_excluded_zones)

        # Step: the totals of each zone, the values of the blocks and of the building, and the units of the energy
        df, zone_total_columns = table_stages.add_energy_totals(df, zones)
        df = table_stages.add_level_values(df, zones, level, level_agg_func, normalised_energy_units)
        df = table_stages.label_energy(df, zones, zone_total_columns, normalised_energy_units, energy_units_in_kwh,
                                       verbose)

        # Step: the columns of the simulations (the fields of their names) and of the dates
        df = table_stages.add_name_columns(df, split_epw_names)
        df = df.reset_index(drop=True)
        if drop_nan:
            df = df.dropna(axis='columns', how='all')
            df = df.dropna(axis='index', how='any')
            row_hours = None if row_hours is None else row_hours.loc[df.index].reset_index(drop=True)
            df = df.reset_index(drop=True)
        df = table_stages.tidy_dates(df, frequency)
        df = table_stages.order_and_name_columns(df, source_frequency, split_epw_names)

        # Step: the names of the outputs (the columns of accim have theirs whatever rename_cols is)
        if rename_cols:
            df = table_stages.rename_outputs(df, zones, source_frequency,
                                             table_stages.energy_units(normalised_energy_units, energy_units_in_kwh))

        # Step: the variables whose values differ between the rows, which can be gathered or compared
        available_vars_to_gather = table_stages.variables_to_gather(frequency, split_epw_names)
        cols_to_clean, cols_for_multiindex, suggested_vars_dict = [], [], {}
        for variable in available_vars_to_gather:
            if len(df) and _varies(df[variable]):
                cols_for_multiindex.append(variable)
                suggested_vars_dict[variable] = list(dict.fromkeys(df[variable]))
            else:
                cols_to_clean.append(variable)

        self.hvac_zone_list = zones.hvac
        self.occupied_zone_list = zones.occupied
        self.available_vars_to_gather = available_vars_to_gather
        self.block_list = zones.blocks
        self.df = df
        self.df_backup = df
        # The hours that each row lasts, or None if they are not known (see _hours_of)
        self._row_hours = row_hours
        self.cols_to_clean = cols_to_clean
        self.cols_for_multiindex = cols_for_multiindex
        self.suggested_vars_dict = suggested_vars_dict

        if long_term_indicators:
            # The indicators of CEN/TR 16798-2, Annex D, of each simulation (only in the tables that ask for them, so
            # that the files of the other tables do not change)
            from accim.data.postprocessing.long_term_discomfort import table_indicators

            self.long_term_indicators = table_indicators(df, zones.occupied)

        if indoor_adaptation_indicators:
            # The indicators of the adaptation to the indoor climate of each simulation, only in the tables that ask
            # for them; the zone of each column is that of the table
            self.indoor_adaptation_indicators = indoor_adaptation.table_indicators(df, zones.occupied,
                                                                                   zone_of=zones.zone_of)

    #: The attributes of a table that its JSON file shows (see save), in this order
    _JSON_ATTRIBUTES = (
        'arguments', 'frequency', 'occupied_zone_list', 'hvac_zone_list', 'block_list', 'cols_for_multiindex',
        'suggested_vars_dict', 'type_of_table', 'custom_cols', 'indexcols', 'val_cols', 'df',
        'wrangled_df_pivoted', 'wrangled_df_unstacked', 'wrangled_df_stacked', 'wrangled_df_multiindex',
        'long_term_indicators', 'indoor_adaptation_indicators',
    )

    def _json_content(self) -> dict:
        """The attributes of the table that its JSON file shows (see :meth:`save`), which :mod:`accim.utils.session`
        converts to JSON."""
        return {name: getattr(self, name) for name in self._JSON_ATTRIBUTES if hasattr(self, name)}

    def save(self, filename: str = 'accim_table', json_max_rows: Union[int, None] = 1000) -> Tuple[str, str]:
        """Save the table in a pickle file, to resume the session with :meth:`Table.load` without reading the CSV
        files again, and in a JSON file, to read it::

            dataset_runperiod.save('case_study_runperiod')
            # ... in another session (for instance, after restarting the kernel of a notebook):
            from accim.data.postprocessing.main import Table
            dataset_runperiod = Table.load('case_study_runperiod.pkl')

        - ``<filename>.pkl`` has the whole table: its DataFrames (``df``, ``df_backup`` and the tables of
          :meth:`wrangled_table`) and its other attributes, so that its methods work after :meth:`load` as before.
        - ``<filename>.json`` is a copy that people and other programs can read (it is not read back): the version of
          accim, the date and the working folder, and the attributes of the table: ``arguments`` (those of Table),
          ``frequency``, ``occupied_zone_list``, ``hvac_zone_list``, ``block_list``, ``cols_for_multiindex`` and
          ``suggested_vars_dict`` (the variables whose values differ between the simulations, and their values),
          ``type_of_table``, ``custom_cols``, ``indexcols`` and ``val_cols`` (those of :meth:`format_table`), ``df``
          (the table as :meth:`format_table` left it) and the tables of :meth:`wrangled_table` (the names of their
          columns of several levels joined with '['). Each of these tables shows its number of rows and the values of
          its first rows: ``{'number_of_rows': ..., 'rows_shown': ..., 'data': {column: [values]}}``. The values that
          JSON does not have are null (NaN) or texts ('Infinity').

        To save several tables, or other objects, in one file, use :func:`accim.utils.save_session`.

        :param filename: The name of the two files, without extension (``.pkl`` or ``.json`` are left out), in the
            working folder or with a path. Existing files with these names are replaced.
        :type filename: str
        :param json_max_rows: The number of rows of each table that the JSON file shows (hourly tables of many
            simulations have hundreds of thousands, which would make the JSON file large and slow to write); None
            shows all of them. The pickle file always has all of them.
        :type json_max_rows: int or None
        :return: The paths of the pickle file and of the JSON file.
        :rtype: tuple
        """
        import os

        from accim.utils.session import (_check_json_max_rows, _file_paths, _json_value, _metadata, _rows_note,
                                         _save_files)

        if not hasattr(self, 'df'):
            raise ValueError('This Table has no table to save: with concatenated_csv_name, it only writes the '
                             'concatenated CSV file, which Table reads with source_concatenated_csv_filepath.')
        _check_json_max_rows(json_max_rows)
        pickle_name = os.path.basename(_file_paths(filename)[0])

        def readable() -> dict:
            return {
                'description': f'Table of accim: a readable copy of the table of the pickle file {pickle_name}, '
                               f'which Table.load reads to resume the session (this file is not read back). '
                               f'{_rows_note(json_max_rows)}',
                **_metadata(),
                **_json_value(self, json_max_rows),
            }

        pickle_path, json_path = _save_files(self, readable, filename, {'table': self})
        print(f'The table has been saved in {pickle_path} (Table.load resumes it) and in {json_path} (to read it).')
        return pickle_path, json_path

    @classmethod
    def load(cls, pickle_path: str) -> 'Table':
        """A table saved with :meth:`save`, to resume the session without reading the CSV files again: its methods
        (:meth:`format_table`, :meth:`wrangled_table`, the figures...) work as before saving it::

            from accim.data.postprocessing.main import Table
            dataset_runperiod = Table.load('case_study_runperiod.pkl')

        Open only the files that you or someone you trust saved: pickle files can run code when they are read.

        A table that accim 1.1.0 saved keeps what that version calculated. A warning says it if it has the energy per
        floor area, which is twice the real one with the models generated with accim 0.5.0 to 1.1.0 (see
        ``halved_floor_areas``).

        :param pickle_path: The path of the pickle file (the extension ``.pkl`` can be left out).
        :type pickle_path: str
        :return: The table.
        :raises FileNotFoundError: If the file does not exist.
        :raises ValueError: If it is the JSON file, or a file without a table of :meth:`save` (the sessions of
            :func:`accim.utils.save_session` are read with :func:`accim.utils.load_session`).
        """
        from accim.utils.session import _read_pickle

        table, path = _read_pickle(pickle_path)
        if not isinstance(table, Table):
            hint = (' It is a session saved with save_session: open it with accim.utils.load_session (or, if the '
                    'graphical user interface saved it, with "Open a session..." in its menu Session).'
                    if isinstance(table, dict) and 'accim_session' in table else '')
            raise ValueError(f'{path} does not have a table saved with Table.save.{hint}')
        rows, columns = table.df.shape
        print(f'The table has been loaded from {path}: {rows} rows and {columns} columns, with the frequency '
              f'{table.frequency}.')
        return table

    def __setstate__(self, state: dict):
        """The attributes of a table read from a pickle file. Those of accim 1.1.0 do not have ``source_frequency``,
        which the comparisons of the tables and of the figures need: it is that of the arguments of the table."""
        import os

        self.__dict__.update(state)
        if 'source_frequency' not in state:
            arguments = state.get('arguments') or {}
            # The name of a file of concatenated_csv_name has it, as in Table
            name = os.path.basename(str(arguments.get('source_concatenated_csv_filepath') or ''))
            of_the_name = [part[len('srcfreq-'):] for part in name.split('[') if part.startswith('srcfreq-')]
            self.source_frequency = of_the_name[-1] if of_the_name else arguments.get('source_frequency')

    def _has_energy_of_unchecked_floor_areas(self) -> bool:
        """Whether the table has energy per floor area and accim 1.1.0 or earlier made it, so its floor areas may be
        half the real ones (:mod:`accim.data.postprocessing.zone_geometry`): since then, Table checks them."""
        table = getattr(self, 'df_backup', None)
        return table is not None and not hasattr(self, 'geometry_checks') and any('Wh/m2' in str(column)
                                                                                 for column in table.columns)

    def gather_vars_query(
            self,
            vars_to_gather: list = None
            ):
        """
        Used to inform the user of the variables suitable to be analysed and the available
        options from a certain gathered variables

        :param vars_to_gather: A list of variables.
        :type vars_to_gather: list
        """
        temp_df = self.df.copy()
        print('The categorical columns which have different values and those values are:')
        # print(*self.cols_for_multiindex, sep='\n')
        for i in self.suggested_vars_dict:
            print(f'{i}: {self.suggested_vars_dict[i]}')
        if vars_to_gather:
            temp_df['col_to_pivot'] = _joined(temp_df, vars_to_gather)
            vars_to_gather_values = list(dict.fromkeys(temp_df['col_to_pivot']))
            print('The available options resulting from the data entered in vars_to_gather would be: ')
            print(*vars_to_gather_values, sep='\n')
        del temp_df

    def format_table(self,
                     type_of_table: str = 'all',
                     custom_cols: list = None,
                     # custom_rows: list = None,
                     # split_epw_names: bool = False
                     ):
        """
        It filters the columns.

        :param type_of_table: To get previously set out tables. Can be 'all' (every column), 'energy demand', 'comfort
            hours' (the hour counters of the ACCIS, also the optional ones of ``report_hours_below`` and
            ``report_long_term_discomfort``, and those of the setpoints based on the PMV), 'temperature' or 'custom'
            (the columns of ``custom_cols``).
        :param custom_cols: A list of strings.
            The strings will be used as a filter, and the columns that match will be selected, each one once. Those
            that the table always has, such as 'Model' or 'Hour', are not among them.
        :raises ValueError: If ``type_of_table`` is not one of them, or if ``custom_cols`` selects no column.
        """
        from accim.sim.arguments import check_choice

        check_choice('type_of_table', type_of_table, _TABLE_TYPES)
        if custom_cols is None:
            custom_cols = []
        # Once, since a generator or a map can only be read once
        custom_cols = list(custom_cols)
        # if custom_rows is None:
        #     custom_rows = []

        self.df = self.df_backup
        # The columns of the table, which the files of the table keep (see save), so that the graphical user interface
        # can make the table again from the whole table before each figure: those of the call, once it succeeds (until
        # then, the whole table)
        self.type_of_table, self.custom_cols = 'all', []

        # self.split_epw_names = split_epw_names

        self.indexcols = [
            'Date/time',
            'Model',
            'ComfStand',
            'CAT',
            'ComfMod',
            'HVACmode',
            'VentCtrl',
            'VSToffset',
            'MinOToffset',
            'MaxWindSpeed',
            'ASTtol',
            'NameSuffix',
            'EPW',
            'Source',
            # 'col_to_pivot'
        ]
        # todo to be updated with source frequency
        if 'runperiod' in self.frequency:
            self.indexcols.remove('Date/time')
        if 'monthly' in self.frequency:
            self.indexcols.append('Month')
        if 'daily' in self.frequency:
            self.indexcols.extend(['Month', 'Day'])
        if 'hourly' in self.frequency:
            self.indexcols.extend(['Month', 'Day', 'Hour'])
        if 'timestep' in self.frequency:
            self.indexcols.extend(['Month', 'Day', 'Hour', 'Minute'])
        if self.split_epw_names:
            self.indexcols.extend([
                'EPW_Country_name',
                'EPW_City_or_subcountry',
                'EPW_Scenario-Year',
                'EPW_Scenario',
                'EPW_Year'
            ])

        self.val_cols = []
        if type_of_table == 'custom':
            for custom_col in custom_cols:
                for col in self.df.columns:
                    # A column that is twice in the table stops wrangled_table: one with several of the strings, or one
                    # that the table has already ('Hour', with the string 'hour')
                    if custom_col.lower() in col.lower() and col not in self.indexcols + self.val_cols:
                        self.val_cols.append(col)
        elif type_of_table == 'energy demand':
            if self.rename_cols:
                self.val_cols = [col for col in self.df.columns if
                                 'Total Energy Demand' in col or
                                 'Cooling Energy Demand' in col or
                                 'Heating Energy Demand' in col
                                 ]
            else:
                # The names of the outputs of EnergyPlus, which Table reads in capitals
                self.val_cols = [col for col in self.df.columns if any(
                    name.upper() in col.upper()
                    for name in ('Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate', 'Total Energy Demand'))]
        elif type_of_table == 'comfort hours':
            hours = ['Comfortable Hours_No Applicability', 'Comfortable Hours_Applicability',
                     'Discomfortable Applicable Hot Hours', 'Discomfortable Applicable Cold Hours',
                     'Discomfortable Non Applicable Hot Hours', 'Discomfortable Non Applicable Cold Hours',
                     'Ventilation Hours']
            # And the hours within the setpoints based on the PMV, and out of them ('Comfortable Hours (h)'...), and the
            # optional hours of the ACCIS ('Hours Above Upper Limit (h)'..., 'HoursBelow_18 (h)'...): their block and
            # building values have these names also with rename_cols=False
            index_hours = list(pmv_index_columns.comfort_hours()) + list(optional_output_columns.comfort_hours())
            hours_below = f'{optional_output_columns.HOURS_BELOW}_'
            if self.rename_cols:
                self.val_cols = [col for col in self.df.columns
                                 if any(name in col for name in hours + index_hours + [hours_below])]
            else:
                # The EMS outputs of the zones ('EMS:COMFORTABLE HOURS_BLOCK1:ZONE1 [H](HOURLY)')
                index_hours += [f"EMS:{name[:-len(' (h)')]}_" for name in index_hours]
                self.val_cols = [col for col in self.df.columns
                                 if any(name.upper() in col.upper() for name in hours + index_hours + [hours_below])]
        elif type_of_table == 'temperature':
            if not self.rename_cols:
                raise ValueError("type_of_table='temperature' takes the renamed columns: make the Table with "
                                 "rename_cols=True, or use type_of_table='custom'.")
            self.val_cols = [
                col for col in self.df.columns
                if 'Adaptive Cooling Setpoint Temperature_No Tolerance (°C)' in col
                   or 'Adaptive Heating Setpoint Temperature_No Tolerance (°C)' in col
                   or 'Building_Total_Zone Operative Temperature (°C) (mean)' in col
                   or 'Building_Total_Cooling Energy Demand' in col
                   or 'Building_Total_Heating Energy Demand' in col
            ]
            RMOT_cols = [
                col for col in self.df.columns
                if 'Running mean outdoor temperature' in col
            ]
            # The running mean outdoor temperature that the setpoints of the simulations use (before, the first
            # column, that of ASHRAE 55 for EN 16798-1), or the first one if they use none (static setpoints); with the
            # comfort standards whose outdoor metric the EMS calculates (IND IMAC R 7DRM, for instance), that one
            # ('Tout_metric (°C)'), if the table has it
            used = _running_mean_outputs(self.df['ComfStand'], self.df['ComfMod'])
            chosen = [next(col for col in RMOT_cols if name in col) for name in used
                      if any(name in col for col in RMOT_cols)]
            metric_column = optional_output_columns.OUTDOOR_METRIC_NAME
            if metric_column in self.df.columns and optional_output_columns.OUTDOOR_METRIC in used:
                chosen.append(metric_column)
            self.val_cols.extend(chosen or RMOT_cols[:1])
        # elif type_of_table == 'all':
        #     # self.val_cols = list(set(self.df.columns) - set(self.indexcols))
        #     self.val_cols = []
        #     for col in self.df.columns:
        #         if col not in self.indexcols:
        #             self.val_cols.append(col)

        if type_of_table == 'custom':
            if len(self.val_cols) == 0:
                raise ValueError('You have not selected any column to make the custom table. '
                                 'Please check the columns you want to select. '
                                 'To see the full list of columns, enter print("name of class instance".df.columns)')

        if not (type_of_table == 'all'):
            self.df = self.df[self.indexcols + self.val_cols]
        self.type_of_table, self.custom_cols = type_of_table, custom_cols

        checkpoint = 0

    def custom_order(
            self,
            ordered_list: list = None,
            column_to_order: str = None,
    ):
        """
        Used to order the string values of a column in a custom order. The values of the column that the list does not
        have are lost: their rows have no value (NaN) in it, and :meth:`wrangled_table` and the figures leave them
        out. A warning says which they are, and the names of the list that the column does not have, such as a misspelt
        one.

        :param ordered_list: A list os strings.
            Used to order the string values of a column in a custom order.
        :type ordered_list: list
        :param column_to_order: A string.
            It should be the column whose string values should be ordered.
        :type column_to_order: str
        """
        import warnings

        from pandas.api.types import CategoricalDtype

        if ordered_list is None:
            ordered_list = []

        values = self.df[column_to_order].dropna().unique().tolist()
        unknown = [name for name in ordered_list if name not in values]
        lost = [value for value in values if value not in ordered_list]
        if unknown or lost:
            parts = [f' has names that it does not have: {unknown}'] if unknown else []
            parts += [f' does not have {lost}, whose rows have no value in it from now on'] if lost else []
            warnings.warn(f'The order of the column {column_to_order!r}' + ' and'.join(parts) + '.', UserWarning,
                          stacklevel=find_stack_level())

        self.ordered_list = ordered_list

        custom_order = CategoricalDtype(
            ordered_list,
            ordered=True
        )

        column = self.df[column_to_order]
        self.df[column_to_order] = column.where(column.isin(ordered_list)).astype(custom_order)
        self._ordered_columns = [*getattr(self, '_ordered_columns', []), column_to_order]

    def _rows_of_the_orders(self):
        """A copy of the table without the rows that :meth:`custom_order` left without a value in a column."""
        # (not those without a value in another categorical column, which the user may have added)
        ordered = self.df.select_dtypes('category').columns.intersection(getattr(self, '_ordered_columns', []))
        return self.df.dropna(subset=list(ordered)).copy() if len(ordered) else self.df.copy()

    def _hours_of(self, rows, vars_to_gather: list):
        """The hours that some rows of ``self.df`` last, to compare the categories of ``vars_to_gather``. They are NaN
        if they are not known, as those of a run period whose days neither the CSV file nor its eio file say, or those
        of the rows that are not where the table had them; and if the categories are of other dates (a month is
        compared with another one whatever its days)."""
        import numpy as np
        import pandas as pd

        whole = getattr(self, 'df_backup', None)
        if whole is None or any(i in compared_rows.DATES for i in vars_to_gather):
            return pd.Series(np.nan, index=rows.index)
        hours = getattr(self, '_row_hours', None)
        if hours is None:
            # A table of source_concatenated_csv_filepath, whose file has the number of rows of each
            hours = whole['Count'] * {'hourly': 1.0, 'daily': 24.0}.get(self.source_frequency, np.nan)
        in_place = np.ones(len(rows), dtype=bool)
        for column in ('Source', 'Date/time'):
            if column in rows.columns and column in whole.columns:
                there = whole[column].reindex(rows.index)
                in_place &= (rows[column].astype(str) == there.astype(str)).to_numpy(dtype=bool)
        return hours.reindex(rows.index).where(in_place)

    @staticmethod
    def _tell_comparisons(unlike, with_values: dict, index, vars_to_gather: list, baseline, variables: list):
        """Warn of the categories of a wrangled table that do not have the simulations of the baseline, and of those
        that are in no row with it.

        :param unlike: The :class:`accim.data.postprocessing.compared_rows.UnlikeCells` of the table.
        :param with_values: Whether each row of the table has values of each category.
        :param index: The rows of the table; None if it has only one.
        :param baseline: The baseline of the comparison columns; None if the table does not have them.
        :param variables: The columns that can be in the rows.
        """
        import warnings

        messages = [unlike.message(compared=baseline is not None)]
        if baseline is not None and index is not None:
            reasons = {category: compared_rows.apart(index, with_values[baseline], values)
                       for category, values in with_values.items() if category != baseline}
            messages.append(compared_rows.apart_message(baseline, reasons, list(index.names), vars_to_gather,
                                                        variables))
        for message in messages:
            if message:
                warnings.warn(message, UserWarning, stacklevel=find_stack_level())

    # def hvac_zone_list(self):
    #     return self.hvac_zone_list
    #
    # def occupied_zone_list(self):
    #     return self.occupied_zone_list
    #
    # def block_list(self):
    #     return block_list()

    def wrangled_table(
            self,
            reshaping: str = None,
            vars_to_gather: list = None,
            baseline: str = None,
            comparison_mode: list = ['others compared to baseline'],
            comparison_cols: list = None,
            check_index_and_cols: bool = False,
            vars_to_keep: list = None,
            rename_dict: dict = None,
            transpose: bool = False,
            excel_filename: str = None,
            ):
        """
        Creates a table based on the arguments. Its values, also those of its Excel file, are rounded to 2 decimals;
        those of ``df``, which ``df.to_excel()`` writes to a spreadsheet too, are not.

        :param reshaping: A string.
            Can be 'pivot', 'unstack', 'stack' or 'multiindex', to perform these actions.
            With 'pivot' (stored in ``wrangled_df_pivoted``), the columns are the combinations of the values of
            vars_to_gather (joined by '['), and the rows the combinations of the other variables that change, such
            as the cities (one row per value column if none changes); the values of the rows that fall in the same
            cell are summed. With monthly, daily, hourly or timestep frequencies, the months are in the columns too
            ('CM_3_01_Month'), with their sum ('CM_3_Runperiod_Total'), and the comparisons are made for each of
            them. The cells of the combinations that were not simulated, or that have no value, have none (NaN), nor
            have their comparisons, as with 'unstack' (since accim 1.2.0; before, 0, and so a reduction of 100 %);
            and the totals of two combinations with other months are not compared.
            'unstack' (``wrangled_df_unstacked``) has the same columns, but one row of the table in each cell, and the
            dates in the rows.
        :type reshaping: str
        :param vars_to_gather: A list of the variables to be transposed from rows to columns.
            If the HVAC mode is one of them and each mode has one ventilation control at most, as with the defaults of
            AddAccis (VC_0 in HM_1 and VC_4 in HM_2), the ventilation control is not in the rows, where it would put
            each mode in one of its own, but if ``vars_to_keep`` has it (since accim 1.2.0).
        :type vars_to_gather: list
        :param baseline: The already transposed column you want to use as a baseline for comparisons.
            If it is not one of them and comparison_cols is entered, a ValueError names them (since accim 1.2.0;
            before, it was asked for). The columns of each category are found by their names, so a category
            whose name contains that of another ('CM_0.1' and 'CM_0') is compared with its own values.
            Since accim 1.2.0, a category is compared with it only where both have the same simulations, with the same
            number of hours: having fewer of them, such as a city that was not simulated (see ``vars_to_keep``), a
            shorter run period or an output that is missing, is not a saving. Elsewhere the comparison columns have no
            value (NaN), and a warning says what is missing; another one names the categories that are in no row with
            the baseline, and the variables of the rows that change with them.
        :type baseline: str
        :param comparison_mode: A list of strings.
            Can be 'others compared to baseline' and/or 'baseline compared to others'.
            Used to customise the comparison of variables.
        :type comparison_mode: list
        :param comparison_cols: A list of strings.
            'absolute' to get the difference or 'relative' to get the reduction relative to the baseline, as a
            fraction (the columns '1-(other/baseline)': 0.25 is a reduction of 25 %). With the comparison mode
            'baseline compared to others', they are '1-(baseline/other)': how much lower the baseline is than each of
            the others, as a fraction of the other.
        :type comparison_cols: list
        :param check_index_and_cols: A boolean. True to print the variables of the index and their values, to
            choose those to keep with vars_to_keep (since accim 1.2.0 nothing is asked).
        :type check_index_and_cols: bool
        :param vars_to_keep: A list of strings.
            To remove all variables from the multiindex except those to be kept
            (with 'pivot', the values of the variables removed are summed, and a warning names the combinations with
            fewer simulations than the others).
        :type vars_to_keep: list
        :param excel_filename: A string.
            If entered, the table is written to an Excel file with that name, without its extension ('.xlsx' is added).
        :type excel_filename: str
        :param transpose: True to transpose the dataframe
        :type transpose: bool
        :param rename_dict: Renames all data in the dataframe based on the format
            {'old_string': 'new_string'}
        :type rename_dict: dict
        :raises ValueError: If ``reshaping``, ``comparison_mode`` or ``comparison_cols`` are not valid (since accim
            1.2.0; before, they did nothing); or if several rows of the table are in the same cell with 'unstack', such
            as those of the variables that ``vars_to_keep`` leaves out.
        """
        from accim.sim.arguments import check_choice

        check_choice('reshaping', reshaping, _RESHAPINGS)
        comparison_mode = _words('comparison_mode',
                                 _COMPARISON_MODES[:1] if comparison_mode is None else comparison_mode,
                                 _COMPARISON_MODES)
        comparison_cols = _words('comparison_cols', comparison_cols, ('absolute', 'relative'))
        if vars_to_gather is None:
            vars_to_gather = []
        if vars_to_keep is None:
            vars_to_keep = []

        import pandas as pd

        # todo what if no variable is entered in vars_to_gather? accim should show the variables that change, and therefore could be analysed

        # todo revise stack returns a dataframe suitable for seaborn (one column for values, all others for categoricals)

        # if vars_to_gather is None:


        if reshaping == 'pivot' or reshaping == 'unstack':
            vars_to_gather = self.enter_vars_to_gather(vars_to_gather)

        checkpoint = 0

        wrangled_df = self._rows_of_the_orders()

        if reshaping == 'pivot':
            # The columns are the combinations of the values of vars_to_gather (with the months, if the table has
            # them), and the rows the combinations of the other variables that change, chosen as with
            # reshaping='unstack'; the values of the rows that fall in the same cell are summed. The index and the
            # values are local: self.df and self.indexcols do not change.
            wrangled_df_pivoted = wrangled_df
            del wrangled_df

            if len(vars_to_gather) == 0:
                raise ValueError("reshaping='pivot' needs vars_to_gather, the variables whose values become the "
                                 "columns of the table.")
            if not getattr(self, 'val_cols', None):
                raise ValueError("reshaping='pivot' needs the value columns of the table: call format_table first, "
                                 "with a type_of_table other than 'all'.")

            val_cols = list(dict.fromkeys(self.val_cols))
            gathered = _joined(wrangled_df_pivoted, vars_to_gather)
            # In the order of the values (that of custom_order, if it was used)
            var_to_gather_values = _joined(
                wrangled_df_pivoted[vars_to_gather].drop_duplicates().sort_values(vars_to_gather),
                vars_to_gather).tolist()

            # With monthly or shorter frequencies, each month gets its columns, and their sum is the run period
            months_in_columns = ('Month' in self.indexcols and 'Month' in wrangled_df_pivoted.columns
                                 and 'Month' not in vars_to_gather)
            if months_in_columns:
                month = wrangled_df_pivoted['Month'].astype(str)
                suffixes = [f'_{m}_Month' for m in sorted(month.unique())]
                wrangled_df_pivoted['col_to_pivot'] = gathered + '_' + month + '_Month'
            else:
                suffixes = ['']
                wrangled_df_pivoted['col_to_pivot'] = gathered

            # The rows: as with reshaping='unstack', without Source and the EPW columns that the split EPW columns
            # repeat, nor the variables that do not change, nor the dates when the months are in the columns (or
            # the date, which has the month, the day and the hour, when one of them is in the columns)
            not_in_index = {'Source', 'col_to_pivot', *vars_to_gather}
            repeated = ['EPW'] if self.split_epw_names else []
            if self.split_epw_names:
                not_in_index.add('EPW_Scenario-Year')
            date_parts = ['Month', 'Day', 'Hour', 'Minute']
            if months_in_columns:
                not_in_index.update(['Date/time', *date_parts])
            elif any(i in vars_to_gather for i in date_parts):
                not_in_index.add('Date/time')
            variables = [i for i in dict.fromkeys([*self.indexcols, *repeated])
                         if i not in not_in_index and i in wrangled_df_pivoted.columns]
            index_cols = compared_rows.index_variables(wrangled_df_pivoted, variables, vars_to_gather, vars_to_keep,
                                                       repeated)

            if len(vars_to_keep) == 0 and check_index_and_cols:
                print('The multiindex should contain only the variables you want to compare. '
                      'The variables and values you are going to use for the multiindex, except those already '
                      'specified in vars_to_gather argument, are:')
                for i in index_cols:
                    print(f'{i}: {list(dict.fromkeys(wrangled_df_pivoted[i]))}')
                print('If some variable is not relevant for the comparison, leave it out with vars_to_keep, the '
                      'list of the variables to keep.')
            left_out = []
            if len(vars_to_keep) > 0:
                left_out = [i for i in index_cols if i not in vars_to_keep and i not in compared_rows.DATES]
                index_cols = [i for i in index_cols if i in vars_to_keep]

            # The sum of the rows of each cell. Those without rows (a combination that was not simulated, or a month
            # that it does not have) or without values have none (NaN): with 0, their saving was 100 %.
            table = wrangled_df_pivoted.groupby([*index_cols, 'col_to_pivot'], observed=True)[val_cols].sum(min_count=1)

            # One row per combination of the variables of the rows, with the columns of each value column; or, if
            # there are none, one row per value column. Every combination gets its column.
            labels = [f'{i}{s}' for i in var_to_gather_values for s in suffixes]
            if index_cols:
                groups = val_cols
                table = table.unstack('col_to_pivot').reindex(columns=pd.MultiIndex.from_tuples(
                    [(group, label) for group in val_cols for label in labels]))
            else:
                groups = [None]
                table = table.transpose().reindex(index=val_cols, columns=labels)

            def column(group, label):
                return label if group is None else (group, label)

            relative = any('relative' in k for k in comparison_cols)
            absolute = any('absolute' in k for k in comparison_cols)
            if (relative or absolute) and baseline not in var_to_gather_values:
                raise ValueError(f'baseline={baseline!r} is not one of the categories to compare, the combinations '
                                 f'of the values of vars_to_gather: {var_to_gather_values}.')
            other_than_baseline = [i for i in var_to_gather_values if i != baseline]
            comparison_suffixes = suffixes + ['_Runperiod_Total'] if months_in_columns else suffixes

            # The cells that do not add up the same simulations, or the same hours, as the baseline: having fewer of
            # them is not a saving, so they are not compared
            unlike = compared_rows.unlike_cells(
                wrangled_df_pivoted, self._hours_of(wrangled_df_pivoted, vars_to_gather), val_cols,
                table.index if index_cols else None, left_out, gathered, month=month if months_in_columns else None,
                baseline=baseline)

            def alike(group, category, suffix):
                cells = unlike.cells[category]
                cells = cells.any(axis=1) if suffix == '_Runperiod_Total' else cells[:, suffixes.index(suffix)]
                return ~(cells[0] if group is None else cells[:, val_cols.index(group)])

            pivoted_columns = {}
            for group in groups:
                for label in labels:
                    pivoted_columns[column(group, label)] = table[column(group, label)]
                months = {}
                if months_in_columns:
                    # summing monthly values to make runperiod
                    for i in var_to_gather_values:
                        of_category = table[[column(group, f'{i}{s}') for s in suffixes]]
                        months[i] = of_category.notna().to_numpy()
                        pivoted_columns[column(group, f'{i}_Runperiod_Total')] = of_category.sum(axis=1, min_count=1)
                if not (relative or absolute):
                    continue
                for j in other_than_baseline:
                    for s in comparison_suffixes:
                        other = pivoted_columns[column(group, f'{j}{s}')]
                        base = pivoted_columns[column(group, f'{baseline}{s}')]
                        if s == '_Runperiod_Total':
                            # The totals of other months are not compared: having fewer of them is not a saving
                            other = other.where((months[j] == months[baseline]).all(axis=1))
                        if unlike.cells[j].any():
                            other = other.where(alike(group, j, s))
                        if any(['others compared to baseline' in i for i in comparison_mode]):
                            if relative:
                                pivoted_columns[column(group, f'1-({j}/{baseline}){s}')] = 1 - (other / base)
                            if absolute:
                                pivoted_columns[column(group, f'{baseline} - {j}{s}')] = base - other
                        if any(['baseline compared to others' in i for i in comparison_mode]):
                            if relative:
                                pivoted_columns[column(group, f'1-({baseline}/{j}){s}')] = 1 - (base / other)
                            if absolute:
                                pivoted_columns[column(group, f'{j} - {baseline}{s}')] = other - base

            # Where each category has values: in the rows and, if they are in the columns, in each month
            index = table.index if index_cols else None
            if months_in_columns:
                index = compared_rows.with_months(index, sorted(month.unique()))
            # (the value columns are in the columns of the table, before the categories and the months, or in its rows)
            shape = (len(val_cols), len(var_to_gather_values), len(suffixes))
            values = table.notna().to_numpy().reshape(*([len(table)] if index_cols else []), *shape).any(axis=-3)
            with_values = {i: values[..., number, :].ravel() for number, i in enumerate(var_to_gather_values)}
            self._tell_comparisons(unlike, with_values, index, vars_to_gather,
                                   baseline if relative or absolute else None, variables)

            wrangled_df_pivoted = pd.DataFrame(pivoted_columns, index=table.index)
            if index_cols:
                wrangled_df_pivoted.columns = pd.MultiIndex.from_tuples(wrangled_df_pivoted.columns,
                                                                        names=[None, 'col_to_pivot'])
            else:
                wrangled_df_pivoted.columns.name = 'col_to_pivot'

            wrangled_df_pivoted = wrangled_df_pivoted.round(decimals=2)

            if rename_dict is not None:
                wrangled_df_pivoted = wrangled_df_pivoted.replace(
                    [i for i in rename_dict],
                    [rename_dict[i] for i in rename_dict]
                )
                for i in rename_dict:
                    wrangled_df_pivoted = wrangled_df_pivoted.rename(columns=lambda s: s.replace(i, rename_dict[i]))
                    wrangled_df_pivoted = wrangled_df_pivoted.rename(index=lambda s: s.replace(i, rename_dict[i]))

            if transpose:
                wrangled_df_pivoted = wrangled_df_pivoted.transpose()

            if excel_filename is not None:
                wrangled_df_pivoted.to_excel(f'{excel_filename}.xlsx')

            self.wrangled_df_pivoted = wrangled_df_pivoted

        elif reshaping == 'unstack' or reshaping == 'stack' or reshaping == 'multiindex':

            rows = wrangled_df
            del wrangled_df

            # todo if argument vars_to_keep is not specified, vars_to_keep should be all remaining variables apart from those in vars_to_gather

            # Step: Getting rid of unnecessary columns
            for i in ['Source'] + (['EPW', 'EPW_Scenario-Year'] if self.split_epw_names else []):
                if i in self.indexcols:
                    self.indexcols.remove(i)

            # The variables that tell the rows apart, without those whose values are all the same, and those of the
            # columns. The EPW, which the columns of its parts repeat, is only there if two names have the same parts
            gathered = vars_to_gather if reshaping == 'unstack' else []
            repeated = ['EPW'] if self.split_epw_names else []
            variables = [*self.indexcols, *repeated]
            in_index = compared_rows.index_variables(rows, variables, gathered, vars_to_keep, repeated)
            cols_for_multiindex = [i for i in dict.fromkeys([*variables, *gathered]) if i in in_index or i in gathered]

            checkpoint += 1

            wrangled_df_unstacked_or_stacked = rows.drop(columns=[
                i for i in rows.columns if i in {'Source', 'EPW', 'EPW_Scenario-Year', *variables}
                and i not in cols_for_multiindex])

            # In the order of the columns, so that the comparison columns are always in the same order
            cols_for_values = [i for i in wrangled_df_unstacked_or_stacked.columns if i not in set(cols_for_multiindex)]


            # todo re-review the use of check_index_and_cols and vars_to_gather to avoid repeated rows when stacking
            if len(vars_to_keep) == 0:
                if check_index_and_cols:
                    print('The multiindex should contain only the variables you want to compare. '
                          'The variables and values you are going to use for the multiindex, except those already specified in vars_to_gather argument, are:')
                    for i in cols_for_multiindex:
                        if all([i not in j for j in vars_to_gather]):
                            print(f'{i}: {list(dict.fromkeys(wrangled_df_unstacked_or_stacked[i]))}')
                    print('If some variable is not relevant for the comparison, leave it out with vars_to_keep, '
                          'the list of the variables to keep.')

            add_vars_to_remove = []
            if len(vars_to_keep) > 0:
                add_vars_to_remove = [i for i in cols_for_multiindex
                                      if i not in vars_to_gather and i not in vars_to_keep]
                for i in add_vars_to_remove:
                    cols_for_multiindex.remove(i)
                wrangled_df_unstacked_or_stacked = wrangled_df_unstacked_or_stacked.drop(add_vars_to_remove, axis=1)

            wrangled_df_unstacked_or_stacked = wrangled_df_unstacked_or_stacked.set_index(cols_for_multiindex)

            checkpoint += 1

            if reshaping == 'unstack':
                wrangled_df_unstacked = wrangled_df_unstacked_or_stacked.copy()
                del wrangled_df_unstacked_or_stacked

                try:
                    wrangled_df_unstacked = wrangled_df_unstacked.unstack(vars_to_gather)
                except ValueError as error:
                    if not rows.duplicated(cols_for_multiindex).any():
                        raise
                    example, changing = compared_rows.several_rows(rows, cols_for_multiindex, variables)
                    raise ValueError(
                        f"reshaping='unstack' needs one row for each combination of the values of "
                        f'{cols_for_multiindex}, and the table has several with {example}, '
                        + (f"which have other values of {changing}. Keep those variables in the rows (vars_to_keep), "
                           f"gather them (vars_to_gather), or add their rows up with reshaping='pivot'."
                           if changing else _SAME_ROWS)) from error
                if isinstance(wrangled_df_unstacked, pd.Series):
                    # No other variable changes: one row, with the values of each category
                    wrangled_df_unstacked = wrangled_df_unstacked.to_frame().T

                checkpoint +=1

                # Each column is of a value column and of a category (a combination of the values of
                # vars_to_gather, joined with '['), and is found by them: a name within another one ('CM_0' in
                # 'CM_0.1') is not taken for it
                columns = {}
                for column in wrangled_df_unstacked.columns.values:
                    value_column = str(column[0]) if isinstance(column, tuple) else str(column)
                    category = '['.join(str(part) for part in column[1:]) if isinstance(column, tuple) else ''
                    columns[(value_column, category)] = wrangled_df_unstacked[column]
                var_to_gather_values = list(dict.fromkeys(category for _, category in columns))

                if len(comparison_cols) == 0:
                    baseline = var_to_gather_values[0]
                    comparison_mode = ['baseline compared to others']
                elif baseline not in var_to_gather_values:
                    raise ValueError(f'baseline={baseline!r} is not one of the categories to compare, the '
                                     f'combinations of the values of vars_to_gather: {var_to_gather_values}.')
                other_than_baseline = [category for category in var_to_gather_values if category != baseline]
                relative = any('relative' in k for k in comparison_cols)
                absolute = any('absolute' in k for k in comparison_cols)
                others_to_baseline = any(['others compared to baseline' in o for o in comparison_mode])
                baseline_to_others = any(['baseline compared to others' in o for o in comparison_mode])

                # The rows that are not of the same hours, or of the same simulation, as those of the baseline are not
                # compared: those of a shorter run period are not a saving
                index = wrangled_df_unstacked.index if len(cols_for_multiindex) > len(vars_to_gather) else None
                val_cols = [i for i in dict.fromkeys(self.val_cols) if i in cols_for_values]
                left_out = [i for i in add_vars_to_remove if i not in compared_rows.DATES]
                hours = self._hours_of(rows, vars_to_gather)
                unlike = compared_rows.unlike_cells(
                    rows, hours, val_cols if left_out or hours.nunique() > 1 else [], index, left_out,
                    _joined(rows, vars_to_gather), baseline=baseline if len(comparison_cols) > 0 else None)
                with_values = dict.fromkeys(var_to_gather_values, False)
                for (_, category), column in columns.items():
                    with_values[category] = with_values[category] | column.notna().to_numpy()
                self._tell_comparisons(unlike, with_values, index, vars_to_gather,
                                       baseline if len(comparison_cols) > 0 else None, variables)

                # in this case the months are located in rows, so no need to add months to columns
                for i in cols_for_values:
                    if (i, baseline) not in columns:
                        continue
                    base = columns[(i, baseline)]
                    for j in other_than_baseline:
                        if (i, j) not in columns:
                            continue
                        other = columns[(i, j)]
                        if j in unlike.cells and i in val_cols and unlike.cells[j].any():
                            other = other.where(~unlike.cells[j][:, 0, val_cols.index(i)])
                        if others_to_baseline:
                            if relative:
                                columns[(i, f'1-({j}/{baseline})')] = 1 - (other / base)
                            if absolute:
                                columns[(i, f'{baseline} - {j}')] = base - other
                        if baseline_to_others:
                            if relative:
                                columns[(i, f'1-({baseline}/{j})')] = 1 - (base / other)
                            if absolute:
                                columns[(i, f'{j} - {baseline}')] = other - base

                # The columns of each value column of the table together, in the order of the value columns
                ordered_columns = [key for i in dict.fromkeys(self.val_cols) for key in columns if key[0] == i]
                wrangled_df_unstacked = pd.DataFrame({key: columns[key] for key in ordered_columns},
                                                     index=wrangled_df_unstacked.index)
                wrangled_df_unstacked.columns = pd.MultiIndex.from_tuples(ordered_columns) if ordered_columns \
                    else pd.MultiIndex.from_arrays([[], []])

                wrangled_df_unstacked = wrangled_df_unstacked.round(decimals=2)

                if rename_dict is not None:
                    wrangled_df_unstacked = wrangled_df_unstacked.replace(
                        [i for i in rename_dict],
                        [rename_dict[i] for i in rename_dict]
                    )
                    for i in rename_dict:
                        wrangled_df_unstacked = wrangled_df_unstacked.rename(columns=lambda s: s.replace(i, rename_dict[i]))
                        wrangled_df_unstacked = wrangled_df_unstacked.rename(index=lambda s: s.replace(i, rename_dict[i]))

                if transpose:
                    wrangled_df_unstacked = wrangled_df_unstacked.transpose()

                if excel_filename is not None:
                    wrangled_df_unstacked.to_excel(f'{excel_filename}.xlsx')

                self.wrangled_df_unstacked = wrangled_df_unstacked

            elif reshaping == 'stack':
                wrangled_df_stacked = wrangled_df_unstacked_or_stacked.copy()
                del wrangled_df_unstacked_or_stacked
                wrangled_df_stacked = wrangled_df_stacked.stack()
                wrangled_df_stacked = wrangled_df_stacked.to_frame()
                wrangled_df_stacked.columns = ['values']
                cols_for_multiindex.append('Variable')
                wrangled_df_stacked.index = wrangled_df_stacked.index.set_names(cols_for_multiindex)
                cols_for_multiindex.remove('Variable')

                wrangled_df_stacked = wrangled_df_stacked.round(decimals=2)

                if rename_dict is not None:
                    wrangled_df_stacked = wrangled_df_stacked.replace(
                        [i for i in rename_dict],
                        [rename_dict[i] for i in rename_dict]
                    )
                    for i in rename_dict:
                        wrangled_df_stacked = wrangled_df_stacked.rename(columns=lambda s: s.replace(i, rename_dict[i]))
                        wrangled_df_stacked = wrangled_df_stacked.rename(index=lambda s: s.replace(i, rename_dict[i]))

                if transpose:
                    wrangled_df_stacked = wrangled_df_stacked.transpose()

                if excel_filename is not None:
                    wrangled_df_stacked.to_excel(f'{excel_filename}.xlsx')

                self.wrangled_df_stacked = wrangled_df_stacked

            elif reshaping == 'multiindex':
                wrangled_df_multiindex = wrangled_df_unstacked_or_stacked.copy()
                del wrangled_df_unstacked_or_stacked

                if rename_dict is not None:
                    wrangled_df_multiindex = wrangled_df_multiindex.replace(
                        [i for i in rename_dict],
                        [rename_dict[i] for i in rename_dict]
                    )
                    for i in rename_dict:
                        wrangled_df_multiindex = wrangled_df_multiindex.rename(columns=lambda s: s.replace(i, rename_dict[i]))
                        wrangled_df_multiindex = wrangled_df_multiindex.rename(index=lambda s: s.replace(i, rename_dict[i]))

                if transpose:
                    wrangled_df_multiindex = wrangled_df_multiindex.transpose()

                if excel_filename is not None:
                    wrangled_df_multiindex.to_excel(f'{excel_filename}.xlsx')

                self.wrangled_df_multiindex = wrangled_df_multiindex

                print('No reshaping method has been applied, only multiindexing.')

    def enter_vars_to_gather(
            self,
            vars_to_gather=None
    ):
        """
        Function used by accim to gather variables to be combined in columns.

        :param vars_to_gather: The list of strings containing the variables.
        :type vars_to_gather: list
        """
        if vars_to_gather is None:
            vars_to_gather = []

        vars_to_gather = list(vars_to_gather)
        unknown = [variable for variable in vars_to_gather if variable not in self.available_vars_to_gather]
        repeated = sorted({variable for variable in vars_to_gather if vars_to_gather.count(variable) > 1})
        if unknown or repeated:
            problems = ([f'not available: {unknown}'] if unknown else []) + ([f'repeated: {repeated}'] if repeated else [])
            raise ValueError(f"Some of the variables to gather are {' and '.join(problems)}. The variables of this "
                             f"table that can be gathered are: {self.available_vars_to_gather}.")
        return vars_to_gather


    def _label_subplots(self, ax, rows: list, cols: list) -> None:
        """Label each row of subplots (the y axis of its first subplot) and each column (the title of its first
        subplot), with their new names if they were renamed: one subplot, one row, one column or both."""
        import numpy as np

        def shown(names, new_names):
            # The new names may have formulas; those of the data are written as they are
            return [figure_texts.literal(name) if new == name else new for name, new in zip(names, new_names or names)]

        axes = np.array(ax, dtype=object).reshape(len(rows), len(cols))
        for i, name in enumerate(shown(rows, self.rows_new_names)):
            axes[i, 0].set_ylabel(name, rotation=90, size='large')
        for j, name in enumerate(shown(cols, self.cols_new_names)):
            axes[0, j].set_title(name)

    def generate_fig_data(
            self,
            vars_to_gather_cols: list = None,
            vars_to_gather_rows: list = None,
            detailed_cols: list = None,
            detailed_rows: list = None,
            custom_cols_order: list = None,
            custom_rows_order: list = None,
            data_on_y_axis_baseline_plot: list = None,
            # adap_vs_stat_data_y_sec=None,
            baseline: str = None,
            colorlist_baseline_plot_data: list = None,
            data_on_x_axis: str = None,
            data_on_y_main_axis: list = None,
            data_on_y_sec_axis: list = None,
            colorlist_y_main_axis: list = None,
            colorlist_y_sec_axis: list = None,
            best_fit_deg_y_main_axis: list = None,
            best_fit_deg_y_sec_axis: list = None,
            best_fit_deg: list = None,
            rows_renaming_dict: dict = None,
            cols_renaming_dict: dict = None,
            ):
        """
        Generates list of data to be plotted. The outputs are the columns of the table with the names given or, if
        there is none, those whose names contain them.

        :param vars_to_gather_cols: A list of strings. The list should be the variables you want to show in subplot columns.
        :param vars_to_gather_rows: A list of strings. The list should be the variables you want to show in subplot rows.
        :param detailed_cols: A list of strings. The list should be the specific data you want to show in subplots columns. Used to filter.
        :param detailed_rows: A list of strings. The list should be the specific data you want to show in subplots rows. Used to filter.
        :param custom_cols_order: A list of strings. The list should be the specific order for the items shown in subplot columns.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :param custom_rows_order: A list of strings. The list should be the specific order for the items shown in subplot rows.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :param data_on_y_axis_baseline_plot: A list of strings. Used to select the data you want to show in the graph. Should be a list of the column names you want to plot in each subplot.
        :param baseline: A string, used only in data_on_y_axis_baseline_plot. The baseline should be one of the combinations in vars_to_gather_cols. It will be plotted in x-axis, while the reference combination for comparison in y-axis.
        :param colorlist_baseline_plot_data: A list of strings. Should be the colors using the matplotlib color notation for the columns entered in data_on_y_axis_baseline_plot in the same order.
        :param data_on_x_axis: A string. The column name you want to plot in the x-axis.
        :param data_on_y_main_axis: A list with nested lists and strings. Used to select the data you want to show in the scatter plot main y-axis. It needs to follow this structure:
            [['name_on_y_main_axis', [list of column names you want to plot]]
        :param data_on_y_sec_axis: A list with nested lists and strings. Used to select the data you want to show in the scatter plot secondary y-axis. It needs to follow this structure:
            [['name_on_1st_y_sec_axis', [list of column names you want to plot], ['name_on_2nd_y_sec_axis', [list of column names you want to plot], etc]
        :param colorlist_y_main_axis: A list with nested lists and strings. It should follow the same structure as data_on_y_main_axis, but replacing the column names with the colors using the matplotlib notation.
        :param colorlist_y_sec_axis: A list with nested lists and strings. It should follow the same structure as data_on_y_sec_axis, but replacing the column names with the colors using the matplotlib notation.
        :param best_fit_deg_y_main_axis: A list with nested lists and strings. It should follow the same structure as
            data_on_y_main_axis, but replacing the column names with the polynomial degree for the best fit lines
            (0, or False, for no line; True is 1).
        :param best_fit_deg_y_sec_axis: As best_fit_deg_y_main_axis, with the structure of data_on_y_sec_axis.
        :param best_fit_deg: A list with the polynomial degree for the best fit line of each column of
            data_on_y_axis_baseline_plot.
        :param rows_renaming_dict: A dictionary. Should follow the pattern {'old row name 1': 'new row name 1', 'old row name 2': 'new row name 2'}
        :param cols_renaming_dict: A dictionary. Should follow the pattern {'old col name 1': 'new col name 1', 'old col name 2': 'new col name 2'}
        """
        import copy
        import warnings

        import pandas as pd

        if vars_to_gather_cols is None:
            vars_to_gather_cols = []
        if vars_to_gather_rows is None:
            vars_to_gather_rows = []
        if detailed_cols is None:
            detailed_cols = []
        if detailed_rows is None:
            detailed_rows = []
        if custom_cols_order is None:
            custom_cols_order = []
        if custom_rows_order is None:
            custom_rows_order = []
        if data_on_y_axis_baseline_plot is None:
            data_on_y_axis_baseline_plot = []
        self.data_on_y_axis_baseline_plot = data_on_y_axis_baseline_plot
        # if adap_vs_stat_data_y_sec is None:
        #     adap_vs_stat_data_y_sec = []
        if colorlist_baseline_plot_data is None:
            colorlist_baseline_plot_data = []
        if data_on_y_main_axis is None:
            data_on_y_main_axis = []
        self.data_on_y_main_axis = data_on_y_main_axis
        if data_on_y_sec_axis is None:
            data_on_y_sec_axis = []
        self.data_on_y_sec_axis = data_on_y_sec_axis
        if colorlist_y_main_axis is None:
            colorlist_y_main_axis = []
        if colorlist_y_sec_axis is None:
            colorlist_y_sec_axis = []

        if best_fit_deg_y_main_axis is None:
            best_fit_deg_y_main_axis = copy.deepcopy(data_on_y_main_axis)
            for i in range(len(best_fit_deg_y_main_axis)):
                for j in range(len(best_fit_deg_y_main_axis[i])):
                    if j == 1:
                        for k in range(len(best_fit_deg_y_main_axis[i][j])):
                            best_fit_deg_y_main_axis[i][j][k] = 0
        else:
            best_fit_deg_y_main_axis = copy.deepcopy(best_fit_deg_y_main_axis)
            for i in range(len(best_fit_deg_y_main_axis)):
                for j in range(len(best_fit_deg_y_main_axis[i])):
                    if j == 1:
                        for k in range(len(best_fit_deg_y_main_axis[i][j])):
                            if best_fit_deg_y_main_axis[i][j][k] is True:
                                best_fit_deg_y_main_axis[i][j][k] = 1
                            elif best_fit_deg_y_main_axis[i][j][k] is False:
                                best_fit_deg_y_main_axis[i][j][k] = 0

        if best_fit_deg_y_sec_axis is None:
            best_fit_deg_y_sec_axis = copy.deepcopy(data_on_y_sec_axis)
            for i in range(len(best_fit_deg_y_sec_axis)):
                for j in range(len(best_fit_deg_y_sec_axis[i])):
                    if j == 1:
                        for k in range(len(best_fit_deg_y_sec_axis[i][j])):
                            best_fit_deg_y_sec_axis[i][j][k] = 0
        else:
            best_fit_deg_y_sec_axis = copy.deepcopy(best_fit_deg_y_sec_axis)
            for i in range(len(best_fit_deg_y_sec_axis)):
                for j in range(len(best_fit_deg_y_sec_axis[i])):
                    if j == 1:
                        for k in range(len(best_fit_deg_y_sec_axis[i][j])):
                            if best_fit_deg_y_sec_axis[i][j][k] is True:
                                best_fit_deg_y_sec_axis[i][j][k] = 1
                            elif best_fit_deg_y_sec_axis[i][j][k] is False:
                                best_fit_deg_y_sec_axis[i][j][k] = 0

        if best_fit_deg is None:
            best_fit_deg = copy.deepcopy(data_on_y_axis_baseline_plot)
            for i in range(len(best_fit_deg)):
                best_fit_deg[i] = 0
        else:
            best_fit_deg = list(best_fit_deg)
            for i in range(len(best_fit_deg)):
                if best_fit_deg[i] is True:
                    best_fit_deg[i] = 1
                elif best_fit_deg[i] is False:
                    best_fit_deg[i] = 0

        df_for_graph = self._rows_of_the_orders()

        df_for_graph['col_to_gather_in_cols'] = 'temp'
        df_for_graph['col_to_gather_in_rows'] = 'temp'

        for argument, variables in (('vars_to_gather_rows', vars_to_gather_rows),
                                    ('vars_to_gather_cols', vars_to_gather_cols)):
            unknown = [variable for variable in variables if variable not in df_for_graph.columns]
            if len(variables) == 0 or unknown:
                problem = 'is empty' if len(variables) == 0 else f'has variables that are not columns of the table: {unknown}'
                raise ValueError(f'{argument} {problem}: give the variables whose values are the '
                                 f"{'rows' if argument.endswith('rows') else 'columns'} of subplots. The variables "
                                 f'of this table that can be gathered are: {self.available_vars_to_gather}.')

        if len(vars_to_gather_rows) > 1:
            df_for_graph['col_to_gather_in_rows'] = _joined(df_for_graph, vars_to_gather_rows)
        else:
            df_for_graph['col_to_gather_in_rows'] = df_for_graph[vars_to_gather_rows]

        if len(vars_to_gather_cols) > 1:
            df_for_graph['col_to_gather_in_cols'] = _joined(df_for_graph, vars_to_gather_cols)
        else:
            df_for_graph['col_to_gather_in_cols'] = df_for_graph[vars_to_gather_cols]

        all_cols = list(set(df_for_graph['col_to_gather_in_cols']))
        all_rows = list(set(df_for_graph['col_to_gather_in_rows']))

        all_cols.sort()
        cols = all_cols

        all_rows.sort()
        rows = all_rows

        for argument, detailed, available in (('detailed_cols', detailed_cols, cols),
                                              ('detailed_rows', detailed_rows, rows)):
            unknown = [i for i in detailed if i not in available]
            if unknown:
                raise ValueError(f'{argument} has data that the table does not have: {unknown}. With these variables '
                                 f'to gather, the data available are: {available}.')

        if len(detailed_cols) > 0:
            cols = detailed_cols
        if len(detailed_rows) > 0:
            rows = detailed_rows

        if len(data_on_y_axis_baseline_plot) > 0:
            if baseline not in all_cols:
                raise ValueError(f'baseline={baseline!r} is not one of the categories to compare, the combinations '
                                 f'of the values of vars_to_gather_cols: {all_cols}.')

            cols = [x for x in cols if x not in set([baseline])]

        # cols.sort()
        # rows.sort()

        cols_list_to_filter = cols + [baseline]

        df_for_graph = df_for_graph[
            (df_for_graph['col_to_gather_in_cols'].isin(cols_list_to_filter)) &
            (df_for_graph['col_to_gather_in_rows'].isin(rows))
            ]

        # if baseline is not None and len(data_on_y_axis_baseline_plot) > 0:
        df_for_graph['col_to_unstack'] = _joined(df_for_graph, ['col_to_gather_in_cols', 'col_to_gather_in_rows'])

        # Before the texts of the dates, which tell where the rows were, are changed
        hours = self._hours_of(df_for_graph, vars_to_gather_cols) if len(data_on_y_axis_baseline_plot) > 0 else None

        if self.frequency != 'runperiod':
            # The dates instead of their texts, which put February before January
            dates = _row_dates(df_for_graph, self.frequency)
            if dates is not None:
                df_for_graph['Date/time'] = dates

        rows_of_table = df_for_graph
        columns_to_drop = [
            # 'Date/Time',
            'Model',
            'ComfStand',
            'CAT',
            'ComfMod',
            'HVACmode',
            'VentCtrl',
            'VSToffset',
            'MinOToffset',
            'MaxWindSpeed',
            'ASTtol',
            'Source',
            'EPW',
            'NameSuffix',
            'col_to_gather_in_cols',
            'col_to_gather_in_rows'
        ]
        if 'monthly' in self.frequency:
            columns_to_drop.append('Month')
        if 'daily' in self.frequency:
            columns_to_drop.extend(['Month', 'Day'])
        if 'hourly' in self.frequency:
            columns_to_drop.extend(['Month', 'Day', 'Hour'])
        if 'timestep' in self.frequency:
            columns_to_drop.extend(['Month', 'Day', 'Hour', 'Minute'])

        df_for_graph = df_for_graph.drop(
            columns=columns_to_drop
        )

        multi_index = [
            'col_to_unstack'
        ]
        if self.frequency != 'runperiod':
            multi_index.append('Date/time')

        df_for_graph = df_for_graph.set_index(multi_index)
        outputs = list(data_on_y_axis_baseline_plot) or (
            ([] if data_on_x_axis is None else [data_on_x_axis])
            + [output for axis in (*data_on_y_main_axis, *data_on_y_sec_axis) for output in axis[1]])
        missing = [output for output in outputs if not _columns_named(df_for_graph.columns, output)]
        if missing:
            raise ValueError(f'The table has no columns with these names, or with names that contain them: {missing}. '
                             'Its columns are those of its attribute df.')
        if len(data_on_y_axis_baseline_plot) > 0:
            values = df_for_graph[[column for output in data_on_y_axis_baseline_plot
                                   for column in _columns_named(df_for_graph.columns, output)]]
            self.min_value, self.max_value = values.min().min(), values.max().max()

        standard_units = ['(°C)', '(h)', '(m3)', '(m2)', '(ach)', '(Wh)', '(kWh)', '(Wh/m2)', '(kWh/m2)']

        self.y_main_units = []
        for u in standard_units:
            if any(u in x for x in self.data_on_y_main_axis):
                self.y_main_units.append(
                    [u, [d for d in self.data_on_y_main_axis if u in d]]
                )

        self.y_sec_units = []
        for u in standard_units:
            if any(u in x for x in self.data_on_y_sec_axis):
                self.y_sec_units.append(
                    [u, [d for d in self.data_on_y_sec_axis if u in d]]
                )

        dates = [i for i in compared_rows.DATES if len(multi_index) > 1 and i in rows_of_table.columns]
        try:
            df_for_graph = df_for_graph.unstack('col_to_unstack')
        except ValueError as error:
            if not rows_of_table.duplicated(multi_index).any():
                raise
            example, changing = compared_rows.several_rows(
                rows_of_table, list(dict.fromkeys([*vars_to_gather_cols, *vars_to_gather_rows, *dates])),
                table_stages.NAME_COLUMNS + table_stages.EPW_COLUMNS)
            raise ValueError(
                f"The figure needs one row of the table for each subplot{' and date' if multi_index[1:] else ''}, and "
                f'there are several with {example}, '
                + (f'which have other values of {changing}. Gather those variables in vars_to_gather_cols or '
                   f'vars_to_gather_rows, or leave only one of their values in the attribute df of the table.'
                   if changing else _SAME_ROWS)) from error
        if df_for_graph.ndim == 1:
            # The tables of the run period have no dates, so unstack gives a Series: one row with a column for each
            # output and simulation, with the types of the outputs
            df_for_graph = df_for_graph.to_frame().T.infer_objects()

        if hours is not None and hours.nunique() > 1:
            # The points of a shorter simulation are not a saving
            names = list(dict.fromkeys([*vars_to_gather_rows, *dates]))
            message = compared_rows.unlike_cells(
                rows_of_table, hours, list(values.columns),
                pd.MultiIndex.from_frame(rows_of_table[names].drop_duplicates()), [],
                rows_of_table['col_to_gather_in_cols'], baseline=baseline).message(compared=False, of='the figure')
            if message:
                warnings.warn(message, UserWarning, stacklevel=find_stack_level())

        # A combination that was not simulated has no values, and so an empty subplot
        simulated = set(df_for_graph.columns.get_level_values(1))
        lacking = [subplot for subplot in (f'{col}[{row}' for col in cols_list_to_filter if col in all_cols
                                           for row in rows) if subplot not in simulated]
        if lacking:
            df_for_graph = df_for_graph.reindex(columns=df_for_graph.columns.append(
                pd.MultiIndex.from_product([df_for_graph.columns.get_level_values(0).unique(), lacking])))

        df_for_graph.columns = df_for_graph.columns.map('['.join)

        if len(custom_rows_order) > 0:
            rows = _in_order(rows, custom_rows_order, 'custom_rows_order', all_rows)
        if len(custom_cols_order) > 0:
            cols = _in_order(cols, custom_cols_order, 'custom_cols_order', all_cols)

        self.x_list = []
        for i in range(len(rows)):
            temp_row = []
            for j in range(len(cols)):
                if len(data_on_y_axis_baseline_plot) > 0:
                    temp = [
                        [i, j],
                        f'{rows[i]}_{cols[j]}',
                        [
                            df_for_graph[_subplot_columns(df_for_graph, dataset, baseline, rows[i])]
                            for dataset in data_on_y_axis_baseline_plot
                        ]
                    ]
                else:
                    temp = [
                        [i, j],
                        f'{rows[i]}_{cols[j]}',
                        df_for_graph[[] if data_on_x_axis is None else
                                     _subplot_columns(df_for_graph, data_on_x_axis, cols[j], rows[i])]
                    ]
                temp_row.append(temp)
            self.x_list.append(temp_row)

        self.y_list_main = []
        for i in range(len(rows)):
            temp_row = []
            if baseline is not None and len(data_on_y_axis_baseline_plot) > 0:
                for j in range(len(cols)):
                    temp = [
                        [i, j],
                        f'{rows[i]}_{cols[j]}',
                        [
                            df_for_graph[_subplot_columns(df_for_graph, dataset, cols[j], rows[i])]
                            for dataset in data_on_y_axis_baseline_plot
                        ],
                        [dataset for dataset in data_on_y_axis_baseline_plot],
                        [color for color in colorlist_baseline_plot_data],
                        [deg for deg in best_fit_deg]
                    ]
                    temp_row.append(temp)
                self.y_list_main.append(temp_row)
            else:
                for j in range(len(cols)):
                    temp_col = []
                    for k in range(len(self.data_on_y_main_axis)):
                        temp = {
                            'axis': [i, j],
                            'title': f'{rows[i]}_{cols[j]}',
                            'dataframe': [
                                df_for_graph[_subplot_columns(df_for_graph, dataset, cols[j], rows[i])]
                                for dataset in self.data_on_y_main_axis[k][1]
                            ],
                            'label': [dataset for dataset in self.data_on_y_main_axis[k][1]],
                            'color': [color for color in colorlist_y_main_axis[k][1]],
                            'best fit line deg': [deg for deg in best_fit_deg_y_main_axis[k][1]]
                        }
                        temp_col.append(temp)
                    temp_row.append(temp_col)
                self.y_list_main.append(temp_row)

        self.y_list_sec = []
        for i in range(len(rows)):
            temp_row = []
            for j in range(len(cols)):
                temp_col = []
                for k in range(len(self.data_on_y_sec_axis)):
                    # if baseline is not None and len(adap_vs_stat_data_y_sec) > 0:
                    #     temp = [
                    #         [i, j],
                    #         f'{rows[i]}_{cols[j]}',
                    #         [
                    #             df_for_graph[[x for x in df_for_graph.columns if rows[i] in x and cols[j] in x and dataset in x]]
                    #             for dataset in adap_vs_stat_data_y_sec
                    #         ],
                    #         [dataset for dataset in adap_vs_stat_data_y_sec],
                    #         [color for color in colorlist_y_sec_axis]
                    #     ]
                    # else:
                    temp = {
                        'axis': [i, j],
                        'title': f'{rows[i]}_{cols[j]}',
                        'dataframe': [
                            df_for_graph[_subplot_columns(df_for_graph, dataset, cols[j], rows[i])]
                            for dataset in data_on_y_sec_axis[k][1]
                        ],
                        'label': [dataset for dataset in data_on_y_sec_axis[k][1]],
                        'color': [color for color in colorlist_y_sec_axis[k][1]],
                        'best fit line deg': [deg for deg in best_fit_deg_y_sec_axis[k][1]]
                    }
                    temp_col.append(temp)
                temp_row.append(temp_col)
            self.y_list_sec.append(temp_row)


        print('The number of rows and the list of these is going to be:')
        print(f'No. of rows = {len(rows)}')
        print('List of rows:')
        print(*rows, sep='\n')

        # The new names of the rows and of the columns of subplots (the titles of the subplots): those of the
        # dictionaries, and their own names for the ones that the dictionaries do not have
        for kind, names, renaming in (('rows', rows, rows_renaming_dict), ('cols', cols, cols_renaming_dict)):
            unknown = [name for name in renaming or {} if name not in names]
            if unknown:
                raise ValueError(f'{kind}_renaming_dict has names that are not {kind} of the figure: {unknown}. '
                                 f'They are: {names}.')
        self.rename_rows = 'y' if rows_renaming_dict else 'n'
        self.rows_new_names = [rows_renaming_dict.get(name, name) for name in rows] if rows_renaming_dict else []
        self.rename_subplot_cols = 'y' if cols_renaming_dict else 'n'
        self.cols_new_names = [cols_renaming_dict.get(name, name) for name in cols] if cols_renaming_dict else []

        self.rows = rows
        self.cols = cols
        self.df_for_graph = df_for_graph


    def scatter_plot(
            self,
            vars_to_gather_cols: list = None,
            vars_to_gather_rows: list = None,
            detailed_cols: list = None,
            detailed_rows: list = None,
            custom_cols_order: list = None,
            custom_rows_order: list = None,
            data_on_x_axis: str = None,
            data_on_y_main_axis: list = None,
            data_on_y_sec_axis: list = None,
            colorlist_y_main_axis: list = None,
            colorlist_y_sec_axis: list = None,
            best_fit_deg_y_main_axis: list = None,
            best_fit_deg_y_sec_axis: list = None,
            rows_renaming_dict: dict = None,
            cols_renaming_dict: dict = None,
            sharex: bool = True,
            sharey: bool = True,
            supxlabel: str = None,
            figname: str = None,
            figsize: float = 1,
            ratio_height_to_width: float = 1,
            dpi: int = 500,
            confirm_graph: bool = True,
            set_facecolor: any = (0, 0, 0, 0.10),
            best_fit_background_linewidth: float = 1,
            best_fit_linewidth: float = 0.5,
            best_fit_linestyle: any = (0, (5, 10)),
            show: bool = True,
    ):
        """Used to plot a scatter plot. The rows without a value on one of the axes are not drawn, nor used for the
        best fit lines.

        :param vars_to_gather_cols: A list of strings.
            The list should be the variables you want to show in subplot columns.
        :type vars_to_gather_cols: list
        :param vars_to_gather_rows: A list of strings.
            The list should be the variables you want to show in subplot rows.
        :type vars_to_gather_rows: list
        :param detailed_cols: A list of strings.
            The list should be the specific data you want to show in subplots columns.
            Used to filter.
        :type detailed_cols: list
        :param detailed_rows: A list of strings.
            The list should be the specific data you want to show in subplots rows.
            Used to filter.
        :type detailed_rows: list
        :param custom_cols_order: A list of strings.
            The list should be the specific order for the items shown in subplot columns.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :type custom_cols_order: list
        :param custom_rows_order: A list of strings.
            The list should be the specific order for the items shown in subplot rows.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :type custom_rows_order: list
        :param data_on_x_axis: A string. The column name you want to plot in the x-axis.
        :type data_on_x_axis: str
        :param data_on_y_main_axis: A list with nested lists and strings.
            Used to select the data you want to show in the scatter plot main y-axis.
            It needs to follow this structure:
            [['name_on_y_main_axis', [list of column names you want to plot]]]
            With several lists, all their columns are in the same axis, whose label has all the names, one in each line.
        :type data_on_y_main_axis: list
        :param data_on_y_sec_axis: A list with nested lists and strings.
            Used to select the data you want to show in the scatter plot secondary y-axis.
            It needs to follow this structure:
            [[['name_on_1st_y_sec_axis', [list of column names you want to plot]], ['name_on_2nd_y_sec_axis', [list of column names you want to plot]], etc]
            The axes are drawn side by side at the right of the figure, which is widened by the room that they need.
        :type data_on_y_sec_axis: list
        :param colorlist_y_main_axis: A list with nested lists and strings.
            It should follow the same structure as data_on_y_main_axis,
            but replacing the column names with the colors using the matplotlib notation.
        :type colorlist_y_main_axis: list
        :param colorlist_y_sec_axis: A list with nested lists and strings.
            It should follow the same structure as data_on_y_sec_axis,
            but replacing the column names with the colors using the matplotlib notation.
        :type colorlist_y_sec_axis: list
        :param best_fit_deg_y_sec_axis: A list with nested lists and strings.
            It should follow the same structure as data_on_y_sec_axis,
            but replacing the column names with the polynomial degree for the best fit lines.
        :type best_fit_deg_y_sec_axis: list
        :param best_fit_deg_y_main_axis: A list with nested lists and strings.
            It should follow the same structure as data_on_y_main_axis,
            but replacing the column names with the polynomial degree for the best fit lines.
        :type best_fit_deg_y_main_axis: list
        :param rows_renaming_dict: A dictionary. Should follow the pattern
            {'old row name 1': 'new row name 1', 'old row name 2': 'new row name 2'}
        :type rows_renaming_dict: dict
        :param cols_renaming_dict: A dictionary. Should follow the pattern
            {'old col name 1': 'new col name 1', 'old col name 2': 'new col name 2'}
        :type cols_renaming_dict: dict
        :param sharey: True to share the y-axis across all subplots
        :type sharey: bool
        :param sharex: True to share the x-axis across all subplots
        :type sharex: bool
        :param supxlabel: A string. The label shown in the x-axis. None for the name of the column of data_on_x_axis
            (since accim 1.2.0; before, None for no label), and an empty text for none.
        :type supxlabel: str
        :param figname: A string. The name of the saved figure without extension.
        :type figname: str
        :param figsize: A float. The width of each subplot, in inches. With the default, 1, the texts do not fit in most
            figures: the notebooks of accim use 3 to 6.
        :type figsize: float
        :param ratio_height_to_width: A float. By default, is 1 (squared). If 0.5 is entered, the figure will be half higher than wide.
        :type ratio_height_to_width: float
        :param dpi: An integer. The number of dpis for image quality.
        :type dpi: int
        :param confirm_graph: No longer used (the figure is always made; before, False asked whether to make it).
        :type confirm_graph: bool
        :param show: True to show the figure (``matplotlib.pyplot.show``); False to leave that to the caller, who
            gets the figure back. The figure is saved in ``<figname>.png`` unless ``figname`` is None.
        :type show: bool
        :param set_facecolor: Usage is similar to matplotlib.axes.Axes.set_facecolor
        :type set_facecolor: any
        :param best_fit_linestyle: Anything in matplotlib linestyle notation. Use to change the style of the best fit lines.
        :type best_fit_linestyle: any
        :param best_fit_linewidth: A float. Used to change the width of the best fit lines.
        :type best_fit_linewidth: float
        :param best_fit_background_linewidth: A float.
            Used to change the width of the background best fit lines.
            Must be greater than best_fit_linewidth.
        :type best_fit_background_linewidth: float
        """
        import matplotlib.pyplot as plt

        if data_on_x_axis is None:
            raise ValueError('data_on_x_axis is None: give the name of the column of the x axis.')

        # todo testing from here

        self.generate_fig_data(
            vars_to_gather_cols=vars_to_gather_cols,
            vars_to_gather_rows=vars_to_gather_rows,
            detailed_cols=detailed_cols,
            detailed_rows=detailed_rows,
            custom_cols_order=custom_cols_order,
            custom_rows_order=custom_rows_order,
            data_on_y_main_axis=data_on_y_main_axis,
            data_on_y_sec_axis=data_on_y_sec_axis,
            data_on_x_axis=data_on_x_axis,
            colorlist_y_main_axis=colorlist_y_main_axis,
            colorlist_y_sec_axis=colorlist_y_sec_axis,
            best_fit_deg_y_main_axis=best_fit_deg_y_main_axis,
            best_fit_deg_y_sec_axis=best_fit_deg_y_sec_axis,
            rows_renaming_dict=rows_renaming_dict,
            cols_renaming_dict=cols_renaming_dict,
        )

        # todo testing until here

        rows = self.rows
        cols = self.cols

        # print(f'The number of rows and the list of these is going to be:')
        # print(f'No. of rows = {len(rows)}')
        # print(f'List of rows:')
        # print(*rows, sep='\n')
        #
        # print(f'The number of columns and the list of these is going to be:')
        # print(f'No. of columns = {len(cols)}')
        # print(f'List of columns:')
        # print(*cols, sep='\n')

        # confirm_graph asked whether to make the figure when it was False: the figure is made
        confirm_graph = True

        if confirm_graph:
            fig, ax = plt.subplots(
                nrows=len(rows),
                ncols=len(cols),
                sharex=sharex,
                sharey=sharey,
                constrained_layout=True,
                figsize=(figsize * len(cols), ratio_height_to_width * figsize * len(rows))
            )

            main_y_axis = []
            sec_y_axis = []

            for i in range(len(rows)):
                main_y_axis_temp_rows = []
                sec_y_axis_temp_rows = []
                for j in range(len(cols)):

                    main_y_axis_temp_cols = []
                    sec_y_axis_temp_cols = []

                    if len(rows) == 1 and len(cols) == 1:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax)
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax.twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                    elif len(cols) == 1 and len(rows) > 1:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax[i])
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax[i].twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                    elif len(rows) == 1 and len(cols) > 1:
                        # continue
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax[j])
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax[j].twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                    else:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax[i, j])
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax[i, j].twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                main_y_axis.append(main_y_axis_temp_rows)
                sec_y_axis.append(sec_y_axis_temp_rows)

            # if len(rows) == 1 and len(cols) > 1:


            for i in range(len(rows)):
                for j in range(len(cols)):
                    for k in range(len(self.y_list_main[i][j])):
                        main_y_axis[i][j][k].grid(True, linestyle='-.')
                        main_y_axis[i][j][k].tick_params(axis='both',
                                                         grid_color='black',
                                                         grid_alpha=0.5)
                        main_y_axis[i][j][k].set_facecolor(set_facecolor)

                        for x in range(len(self.y_list_main[i][j][k]['dataframe'])):

                            zord = _zorder(self.y_list_main[i][j][k]['label'][x])

                            if i == 0 and j == 0:
                                main_y_axis[i][j][k].scatter(
                                    self.x_list[i][j][2],
                                    self.y_list_main[i][j][k]['dataframe'][x],
                                    c=self.y_list_main[i][j][k]['color'][x],
                                    s=1,
                                    marker='.',
                                    alpha=0.5,
                                    label=figure_texts.legend_label(self.y_list_main[i][j][k]['label'][x]),
                                    zorder=zord
                                )
                            else:
                                main_y_axis[i][j][k].scatter(
                                    self.x_list[i][j][2],
                                    self.y_list_main[i][j][k]['dataframe'][x],
                                    c=self.y_list_main[i][j][k]['color'][x],
                                    s=1,
                                    marker='.',
                                    alpha=0.5,
                                    zorder=zord
                                )

            for i in range(len(rows)):
                for j in range(len(cols)):
                    for k in range(len(self.y_list_sec[i][j])):
                        _share_y_axis(sec_y_axis[0][0][k], sec_y_axis[i][j][k])
                        if len(self.data_on_y_sec_axis) > 1:
                            if len(self.y_list_sec[i][j]) >= 1:
                                if j < (len(cols) - 1):
                                    # Without the ticks of these subplots only: the axes that share their
                                    # limits also share their ticks
                                    sec_y_axis[i][j][k].tick_params(axis='y', which='both', right=False,
                                                                    labelright=False)
                        for x in range(len(self.y_list_sec[i][j][k]['dataframe'])):
                            zord = _zorder(self.y_list_sec[i][j][k]['label'][x])
                            if i == 0 and j == 0:
                                sec_y_axis[i][j][k].scatter(
                                    self.x_list[i][j][2],
                                    self.y_list_sec[i][j][k]['dataframe'][x],
                                    c=self.y_list_sec[i][j][k]['color'][x],
                                    s=1,
                                    marker='.',
                                    alpha=0.5,
                                    label=figure_texts.legend_label(self.y_list_sec[i][j][k]['label'][x]),
                                    zorder=zord,
                                )
                            else:
                                sec_y_axis[i][j][k].scatter(
                                    self.x_list[i][j][2],
                                    self.y_list_sec[i][j][k]['dataframe'][x],
                                    c=self.y_list_sec[i][j][k]['color'][x],
                                    s=1,
                                    marker='.',
                                    alpha=0.5,
                                    zorder=zord,
                                )

            for i in range(len(rows)):
                for j in range(len(cols)):
                    for k in range(len(self.y_list_main[i][j])):
                        for x in range(len(self.y_list_main[i][j][k]['dataframe'])):
                            if self.y_list_main[i][j][k]['best fit line deg'][x] > 0:
                                _draw_best_fit(
                                    main_y_axis[i][j][k], self.x_list[i][j][2],
                                    self.y_list_main[i][j][k]['dataframe'][x],
                                    self.y_list_main[i][j][k]['best fit line deg'][x],
                                    color=self.y_list_main[i][j][k]['color'][x], linestyle=best_fit_linestyle,
                                    linewidth=best_fit_linewidth,
                                    background_linewidth=best_fit_background_linewidth, zorder=2)
                    for k in range(len(self.y_list_sec[i][j])):
                        for x in range(len(self.y_list_sec[i][j][k]['dataframe'])):
                            if self.y_list_sec[i][j][k]['best fit line deg'][x] > 0:
                                _draw_best_fit(
                                    sec_y_axis[i][j][k], self.x_list[i][j][2],
                                    self.y_list_sec[i][j][k]['dataframe'][x],
                                    self.y_list_sec[i][j][k]['best fit line deg'][x],
                                    color=self.y_list_sec[i][j][k]['color'][x], linestyle=best_fit_linestyle,
                                    linewidth=best_fit_linewidth,
                                    background_linewidth=best_fit_background_linewidth, zorder=2)

            # Before, the figures of one row and several columns had no titles or row labels
            self._label_subplots(ax, rows, cols)

            if supxlabel is None:
                x_columns = _columns_named(self.df.columns, data_on_x_axis)
                supxlabel = figure_texts.literal(x_columns[0] if len(x_columns) == 1 else data_on_x_axis)
            supx = fig.supxlabel(supxlabel)
            supy = fig.supylabel(_axis_label(self.data_on_y_main_axis), multialignment='center')
            if len(self.data_on_y_sec_axis) > 1:
                _place_secondary_axes(fig, [row[-1] for row in sec_y_axis],
                                      [axis[0] for axis in self.data_on_y_sec_axis])

            leg = fig.legend(
                bbox_to_anchor=(0.5, 0),
                loc='upper center',
                fontsize='large'
                # borderaxespad=0.1,
            )
            if len(self.data_on_y_sec_axis) == 1:
                rhstext = fig.text(1, 0.5, s=self.data_on_y_sec_axis[0][0], va='center', rotation='vertical', size='large')

            if len(self.data_on_y_sec_axis) == 1:
                bbox_extra_artists_tuple = (rhstext, leg, supx, supy)
            else:
                bbox_extra_artists_tuple = (leg, supx, supy)

            for handle in _legend_handles(leg):
                handle._sizes = [30]
            figure_texts.align_legends(fig)

            # plt.subplots_adjust(bottom=0.2)
            # plt.tight_layout()

            if figname is not None:
                plt.savefig(figname + '.png',
                            dpi=dpi,
                            format='png',
                            bbox_extra_artists=bbox_extra_artists_tuple,
                            bbox_inches='tight')

            if show:
                plt.show()
            return fig

        self.rows = rows

    def scatter_plot_with_baseline(
            self,
            vars_to_gather_cols: list = None,
            vars_to_gather_rows: list = None,
            detailed_cols: list = None,
            detailed_rows: list = None,
            custom_cols_order: list = None,
            custom_rows_order: list = None,
            data_on_y_axis_baseline_plot: list = None,
            baseline: str = None,
            colorlist_baseline_plot_data: list = None,
            best_fit_deg: list = None,
            rows_renaming_dict: dict = None,
            cols_renaming_dict: dict = None,
            supxlabel: str = None,
            supylabel: str = None,
            figname: str = None,
            figsize: int = 1,
            markersize: int = 1,
            dpi: int = 500,
            confirm_graph: bool = True,
            set_facecolor: any = (0, 0, 0, 0.10),
            best_fit_background_linewidth: float = 1,
            best_fit_linewidth: float = 0.5,
            best_fit_linestyle: any = (0, (5, 10)),
            show: bool = True,
    ):
        """
        Used to plot a scatter plot with baseline. The dashed lines are those of the values that are the same as the
        baseline, two and four times as high, a half and a quarter. The rows without a value in the baseline or in the
        other category are not drawn, nor used for the best fit lines. A warning says which points compare simulations
        with other hours, such as those of a shorter run period.

        :param vars_to_gather_cols: A list of strings.
            The list should be the variables you want to show in subplot columns.
        :type vars_to_gather_cols: list
        :param vars_to_gather_rows: A list of strings.
            The list should be the variables you want to show in subplot rows.
        :type vars_to_gather_rows: list
        :param detailed_cols: A list of strings.
            The list should be the specific data you want to show in subplots columns.
            Used to filter.
        :type detailed_cols: list
        :param detailed_rows: A list of strings.
            The list should be the specific data you want to show in subplots rows.
            Used to filter.
        :type detailed_rows: list
        :param custom_cols_order: A list of strings.
            The list should be the specific order for the items shown in subplot columns.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :type custom_cols_order: list
        :param custom_rows_order: A list of strings.
            The list should be the specific order for the items shown in subplot rows.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :type custom_rows_order: list
        :param data_on_y_axis_baseline_plot: A list of strings.
            Used to select the data you want to show in the graph.
            Should be a list of the column names you want to plot in each subplot.
        :type data_on_y_axis_baseline_plot: list
        :param baseline: A string, used only in data_on_y_axis_baseline_plot.
            The baseline should be one of the combinations in vars_to_gather_cols.
            It will be plotted in x-axis,
            while the reference combination for comparison in y-axis.
        :type baseline: str
        :param colorlist_baseline_plot_data: A list of strings.
            Should be the colors using the matplotlib color notation
            for the columns entered in data_on_y_axis_baseline_plot in the same order.
        :type colorlist_baseline_plot_data: list
        :param best_fit_deg: A list with nested lists and strings.
            It should follow the same structure as data_on_y_axis_baseline_plot,
            but replacing the column names with the polynomial degree for the best fit lines.
        :type best_fit_deg: list
        :param rows_renaming_dict: A dictionary. Should follow the pattern
            {'old row name 1': 'new row name 1', 'old row name 2': 'new row name 2'}
        :type rows_renaming_dict: dict
        :param cols_renaming_dict: A dictionary. Should follow the pattern
            {'old col name 1': 'new col name 1', 'old col name 2': 'new col name 2'}
        :type cols_renaming_dict: dict
        :param supxlabel: A string. The label shown in the x-axis. None for "Baseline" and its name (since accim 1.2.0;
            before, None for no label), and an empty text for none.
        :type supxlabel: str
        :param supylabel: A string. The label shown in the y-axis. None for "Combination of each column", whose names
            are the titles (since accim 1.2.0; before, None for no label), and an empty text for none.
        :type supylabel: str
        :param figname: A string. The name of the saved figure without extension.
        :type figname: str
        :param figsize: A float. The width of each subplot, in inches. With the default, 1, the texts do not fit in most
            figures: the notebooks of accim use 3 to 6.
        :type figsize: float
        :param markersize: An integer. The size of the markers.
        :type markersize: int
        :param dpi: An integer. The number of dpis for image quality.
        :type dpi: int
        :param confirm_graph: No longer used (the figure is always made; before, False asked whether to make it).
        :type confirm_graph: bool
        :param show: True to show the figure (``matplotlib.pyplot.show``); False to leave that to the caller, who
            gets the figure back. The figure is saved in ``<figname>.png`` unless ``figname`` is None.
        :type show: bool
        :param set_facecolor: Usage is similar to matplotlib.axes.Axes.set_facecolor
        :type set_facecolor: any
        :param best_fit_linestyle: Anything in matplotlib linestyle notation.
            Use to change the style of the best fit lines.
        :type best_fit_linestyle: any
        :param best_fit_linewidth: A float. Used to change the width of the best fit lines.
        :type best_fit_linewidth: float
        :param best_fit_background_linewidth: A float. Used to change the width of the
            background best fit lines. Must be greater than best_fit_linewidth.
        :type best_fit_background_linewidth: float
        """
        import matplotlib.lines as lines
        import matplotlib.pyplot as plt
        import numpy as np

        # todo testing from here

        self.generate_fig_data(
            vars_to_gather_cols=vars_to_gather_cols,
            vars_to_gather_rows=vars_to_gather_rows,
            detailed_cols=detailed_cols,
            detailed_rows=detailed_rows,
            custom_cols_order=custom_cols_order,
            custom_rows_order=custom_rows_order,
            data_on_y_axis_baseline_plot=data_on_y_axis_baseline_plot,
            baseline=baseline,
            colorlist_baseline_plot_data=colorlist_baseline_plot_data,
            best_fit_deg=best_fit_deg,
            rows_renaming_dict=rows_renaming_dict,
            cols_renaming_dict=cols_renaming_dict,
        )

        # todo testing until here

        # print(f'The number of rows and the list of these is going to be:')
        # print(f'No. of rows = {len(self.rows)}')
        # print(f'List of self.rows:')
        # print(*self.rows, sep='\n')
        #
        # print(f'The number of columns and the list of these is going to be:')
        # print(f'No. of columns = {len(self.cols)}')
        # print(f'List of columns:')
        # print(*self.cols, sep='\n')

        # confirm_graph asked whether to make the figure when it was False: the figure is made
        confirm_graph = True

        if confirm_graph:
            fig, ax = plt.subplots(nrows=len(self.rows),
                                   ncols=len(self.cols),
                                   sharex=True,
                                   sharey=True,
                                   constrained_layout=True,
                                   figsize=(figsize * len(self.cols), figsize * len(self.rows)))

            axes = np.array(ax, dtype=object).reshape(len(self.rows), len(self.cols))
            # The values below 0 need their room, too
            low, high = min(self.min_value, 0), max(self.max_value, 0)

            for i in range(len(self.rows)):
                for j in range(len(self.cols)):
                    subplot = axes[i, j]
                    subplot.grid(True, linestyle='-.')
                    subplot.tick_params(axis='both', grid_color='black', grid_alpha=0.5)
                    subplot.set_facecolor(set_facecolor)
                    # The lines of the values that are the same, the double, four times, a half and a quarter
                    for x_factor, y_factor in ((1, 1), (1 / 2, 1), (1 / 4, 1), (1, 1 / 2), (1, 1 / 4)):
                        subplot.add_artist(lines.Line2D(
                            [low * x_factor, high * x_factor], [low * y_factor, high * y_factor],
                            dashes=(2, 2, 2, 2), linewidth=1, color='gray'))

                    _, _, y_data, labels, colors, degrees = self.y_list_main[i][j]
                    for k, x_data in enumerate(self.x_list[i][j][2]):
                        subplot.scatter(x_data, y_data[k], c=colors[k], s=markersize, marker='o', alpha=0.5,
                                        label=figure_texts.legend_label(labels[k]) if i == 0 and j == 0 else None)
                        if degrees[k] > 0:
                            _draw_best_fit(subplot, x_data, y_data[k], degrees[k], color=colors[k],
                                           linestyle=best_fit_linestyle, linewidth=best_fit_linewidth,
                                           background_linewidth=best_fit_background_linewidth, zorder=1)
                    subplot.set_ylim((low, high))
                    subplot.set_xlim((low, high))

            axes[0, 0].set_aspect('equal', 'box', share=True)
            self._label_subplots(ax, self.rows, self.cols)

            supx = fig.supxlabel(f'Baseline ({figure_texts.literal(baseline)})' if supxlabel is None else supxlabel)
            supy = fig.supylabel('Combination of each column' if supylabel is None else supylabel)

            leg = fig.legend(
                bbox_to_anchor=(0.5, 0),
                loc='upper center',
                fontsize='large'
                # borderaxespad=0.1,
            )

            for handle in _legend_handles(leg):
                handle._sizes = [30]
            figure_texts.align_legends(fig)

            # plt.subplots_adjust(
            #     # bottom=0.2,
            #     left=0.05
            # )

            # plt.tight_layout()

            if figname is not None:
                plt.savefig(figname + '.png',
                            dpi=dpi,
                            format='png',
                            bbox_extra_artists=(leg, supx, supy),
                            bbox_inches='tight'
                            )

            if show:
                plt.show()
            return fig

    def time_plot(
            self,
            vars_to_gather_cols: list = None,
            vars_to_gather_rows: list = None,
            detailed_cols: list = None,
            detailed_rows: list = None,
            custom_cols_order: list = None,
            custom_rows_order: list = None,
            data_on_y_main_axis: list = None,
            data_on_y_sec_axis: list = None,
            colorlist_y_main_axis: list = None,
            colorlist_y_sec_axis: list = None,
            rows_renaming_dict: dict = None,
            cols_renaming_dict: dict = None,

            sharex: bool = True,
            sharey: bool = True,
            figname: str = None,
            figsize: float = 1,
            ratio_height_to_width: float = 1,
            dpi: int = 500,
            confirm_graph: bool = True,
            set_facecolor: any = (0, 0, 0, 0.10),
            show: bool = True,
    ):
        """
        Used to plot a timeplot. Each row is drawn at its date in a year of its own: the hours and the timesteps
        where they end, the days at their beginning and the months on their first day, whatever the order of the rows
        of the table; the periods that it does not have leave their room. A run period that goes from December to
        January has January first. The ticks are the first day of each month or, in a period with less than two of
        them, some days or hours.

        :param vars_to_gather_cols: A list of strings.
            The list should be the variables you want to show in subplot columns.
        :type vars_to_gather_cols: list
        :param vars_to_gather_rows: A list of strings.
            The list should be the variables you want to show in subplot rows.
        :type vars_to_gather_rows: list
        :param detailed_cols: A list of strings.
            The list should be the specific data you want to show in subplots columns.
            Used to filter.
        :type detailed_cols: list
        :param detailed_rows: A list of strings.
            The list should be the specific data you want to show in subplots rows.
            Used to filter.
        :type detailed_rows: list
        :param custom_cols_order: A list of strings.
            The list should be the specific order for the items shown in subplot columns.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :type custom_cols_order: list
        :param custom_rows_order: A list of strings.
            The list should be the specific order for the items shown in subplot rows.
            Those that it does not have are not drawn; a warning gives the names that the table does not have.
        :type custom_rows_order: list
        :param data_on_y_main_axis: A list with nested lists and strings.
            Used to select the data you want to show in the scatter plot main y-axis.
            It needs to follow this structure:
            [['name_on_y_main_axis', [list of column names you want to plot]]]
            With several lists, all their columns are in the same axis, whose label has all the names, one in each line.
        :type data_on_y_main_axis: list
        :param data_on_y_sec_axis: A list with nested lists and strings.
            Used to select the data you want to show in the scatter plot secondary y-axis.
            It needs to follow this structure:
            [[['name_on_1st_y_sec_axis', [list of column names you want to plot]], ['name_on_2nd_y_sec_axis', [list of column names you want to plot]], etc]
            The axes are drawn side by side at the right of the figure, which is widened by the room that they need.
        :type data_on_y_sec_axis: list
        :param colorlist_y_main_axis: A list with nested lists and strings.
            It should follow the same structure as data_on_y_main_axis,
            but replacing the column names with the colors using the matplotlib notation.
        :type colorlist_y_main_axis: list
        :param colorlist_y_sec_axis: A list with nested lists and strings.
            It should follow the same structure as data_on_y_sec_axis,
            but replacing the column names with the colors using the matplotlib notation.
        :type colorlist_y_sec_axis: list
        :param rows_renaming_dict: A dictionary. Should follow the pattern
            {'old row name 1': 'new row name 1', 'old row name 2': 'new row name 2'}
        :type rows_renaming_dict: dict
        :param cols_renaming_dict: A dictionary. Should follow the pattern
            {'old col name 1': 'new col name 1', 'old col name 2': 'new col name 2'}
        :type cols_renaming_dict: dict
        :param sharey: True to share the y-axis across all subplots
        :type sharey: bool
        :param sharex: True to share the x-axis across all subplots
        :type sharex: bool
        :param figname: A string. The name of the saved figure without extension.
        :type figname: str
        :param figsize: A float. The width of each subplot, in inches. With the default, 1, the texts do not fit in most
            figures: the notebooks of accim use 3 to 6.
        :type figsize: float
        :param ratio_height_to_width: A float. By default, is 1 (squared). If 0.5 is entered, the figure will be half higher than wide.
        :type ratio_height_to_width: float
        :param dpi: An integer. The number of dpis for image quality.
        :type dpi: int
        :param confirm_graph: No longer used (the figure is always made; before, False asked whether to make it).
        :type confirm_graph: bool
        :param show: True to show the figure (``matplotlib.pyplot.show``); False to leave that to the caller, who
            gets the figure back. The figure is saved in ``<figname>.png`` unless ``figname`` is None.
        :type show: bool
        :param set_facecolor: Usage is similar to matplotlib.axes.Axes.set_facecolor
        :type set_facecolor: any
        """
        import matplotlib.pyplot as plt
        import numpy as np
        import pandas as pd

        self.generate_fig_data(
            vars_to_gather_cols=vars_to_gather_cols,
            vars_to_gather_rows=vars_to_gather_rows,
            detailed_cols=detailed_cols,
            detailed_rows=detailed_rows,
            custom_cols_order=custom_cols_order,
            custom_rows_order=custom_rows_order,
            data_on_y_main_axis=data_on_y_main_axis,
            data_on_y_sec_axis=data_on_y_sec_axis,
            colorlist_y_main_axis=colorlist_y_main_axis,
            colorlist_y_sec_axis=colorlist_y_sec_axis,
            rows_renaming_dict=rows_renaming_dict,
            cols_renaming_dict=cols_renaming_dict,
        )

        # print(f'The number of self.rows and the list of these is going to be:')
        # print(f'No. of self.rows = {len(self.rows)}')
        # print(f'List of self.rows:')
        # print(*self.rows, sep='\n')
        #
        # print(f'The number of columns and the list of these is going to be:')
        # print(f'No. of columns = {len(self.cols)}')
        # print(f'List of columns:')
        # print(*self.cols, sep='\n')

        # confirm_graph asked whether to make the figure when it was False: the figure is made
        confirm_graph = True

        if confirm_graph:
            if self.frequency not in ('timestep', 'hourly', 'daily', 'monthly'):
                raise ValueError(f"time_plot needs a table with the frequency 'timestep', 'hourly', 'daily' or "
                                 f"'monthly', not {self.frequency!r}.")
            # The date of each row, in their order (see _row_dates)
            if not isinstance(self.df_for_graph.index, pd.DatetimeIndex):
                raise ValueError('time_plot cannot read the dates of the table: some of its rows have no month, day '
                                 "or hour in the columns 'Month', 'Day', 'Hour' and 'Minute'.")
            self.df_for_graph['Date/time'] = self.df_for_graph.index

            fig, ax = plt.subplots(nrows=len(self.rows),
                                   ncols=len(self.cols),
                                   sharex=sharex,
                                   sharey=sharey,
                                   constrained_layout=True,
                                   figsize=(figsize * len(self.cols), ratio_height_to_width * figsize * len(self.rows)))

            main_y_axis = []
            sec_y_axis = []

            for i in range(len(self.rows)):
                main_y_axis_temp_rows = []
                sec_y_axis_temp_rows = []
                for j in range(len(self.cols)):

                    main_y_axis_temp_cols = []
                    sec_y_axis_temp_cols = []

                    if len(self.rows) == 1 and len(self.cols) == 1:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax)
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax.twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                    elif len(self.cols) == 1 and len(self.rows) > 1:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax[i])
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax[i].twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                    elif len(self.cols) > 1 and len(self.rows) == 1:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax[j])
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax[j].twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                    else:
                        for k in range(len(self.data_on_y_main_axis)):
                            main_y_axis_temp_cols.append(ax[i, j])
                        main_y_axis_temp_rows.append(main_y_axis_temp_cols)
                        if len(self.data_on_y_sec_axis) > 0:
                            for k in range(len(self.data_on_y_sec_axis)):
                                sec_y_axis_temp_cols.append(ax[i, j].twinx())
                            sec_y_axis_temp_rows.append(sec_y_axis_temp_cols)
                main_y_axis.append(main_y_axis_temp_rows)
                sec_y_axis.append(sec_y_axis_temp_rows)

            for i in range(len(self.rows)):
                for j in range(len(self.cols)):

                    for k in range(len(self.y_list_main[i][j])):

                        main_y_axis[i][j][k].grid(True, linestyle='-.')
                        main_y_axis[i][j][k].tick_params(axis='both',
                                                         grid_color='black',
                                                         grid_alpha=0.5)
                        main_y_axis[i][j][k].set_facecolor(set_facecolor)

                        for x in range(len(self.y_list_main[i][j][k]['dataframe'])):
                            zord = _zorder(self.y_list_main[i][j][k]['label'][x])
                            if i == 0 and j == 0:
                                main_y_axis[i][j][k].plot(
                                    self.df_for_graph['Date/time'],
                                    self.y_list_main[i][j][k]['dataframe'][x],
                                    linewidth=1,
                                    c=self.y_list_main[i][j][k]['color'][x],
                                    # ms=markersize,
                                    # marker='o',
                                    # alpha=0.5,
                                    label=figure_texts.legend_label(self.y_list_main[i][j][k]['label'][x]),
                                    zorder=zord,
                                )
                            else:
                                main_y_axis[i][j][k].plot(
                                    self.df_for_graph['Date/time'],
                                    self.y_list_main[i][j][k]['dataframe'][x],
                                    linewidth=1,
                                    c=self.y_list_main[i][j][k]['color'][x],
                                    # ms=markersize,
                                    # marker='o',
                                    # alpha=0.5,
                                    zorder=zord,
                                )

            for i in range(len(self.rows)):
                for j in range(len(self.cols)):
                    for k in range(len(self.y_list_sec[i][j])):
                        _share_y_axis(sec_y_axis[0][0][k], sec_y_axis[i][j][k])
                        if len(self.data_on_y_sec_axis) > 1:
                            if len(self.y_list_sec[i][j]) >= 1:
                                if j < (len(self.cols) - 1):
                                    # Without the ticks of these subplots only: the axes that share their
                                    # limits also share their ticks
                                    sec_y_axis[i][j][k].tick_params(axis='y', which='both', right=False,
                                                                    labelright=False)
                        for x in range(len(self.y_list_sec[i][j][k]['dataframe'])):
                            zord = _zorder(self.y_list_sec[i][j][k]['label'][x])
                            if i == 0 and j == 0:
                                sec_y_axis[i][j][k].plot(
                                    self.df_for_graph['Date/time'],
                                    self.y_list_sec[i][j][k]['dataframe'][x],
                                    linewidth=1,
                                    c=self.y_list_sec[i][j][k]['color'][x],
                                    # ms=markersize,
                                    # marker='o',
                                    # alpha=0.5,
                                    label=figure_texts.legend_label(self.y_list_sec[i][j][k]['label'][x]),
                                    zorder=zord,
                                )
                            else:
                                sec_y_axis[i][j][k].plot(
                                    self.df_for_graph['Date/time'],
                                    self.y_list_sec[i][j][k]['dataframe'][x],
                                    linewidth=1,
                                    c=self.y_list_sec[i][j][k]['color'][x],
                                    # ms=markersize,
                                    # marker='o',
                                    # alpha=0.5,
                                    zorder=zord,
                                )

            self._label_subplots(ax, self.rows, self.cols)

            for subplot in np.array(ax, dtype=object).reshape(-1):
                _set_date_ticks(subplot, self.df_for_graph.index, self.frequency)

            # plt.xticks(rotation=70)

            supx = fig.supxlabel('Time')
            supy = fig.supylabel(_axis_label(self.data_on_y_main_axis), multialignment='center')
            if len(self.data_on_y_sec_axis) > 1:
                _place_secondary_axes(fig, [row[-1] for row in sec_y_axis],
                                      [axis[0] for axis in self.data_on_y_sec_axis])

            leg = fig.legend(
                bbox_to_anchor=(0.5, 0),
                loc='upper center',
                fontsize='large'
                # borderaxespad=0.1,
            )
            if len(self.data_on_y_sec_axis) == 1:
                rhstext = fig.text(1, 0.5, s=self.data_on_y_sec_axis[0][0], va='center', rotation='vertical', size='large')

            if len(self.data_on_y_sec_axis) == 1:
                bbox_extra_artists_tuple = (rhstext, leg, supx, supy)
            else:
                bbox_extra_artists_tuple = (leg, supx, supy)

            for handle in _legend_handles(leg):
                handle._sizes = [30]
            figure_texts.align_legends(fig)

            # plt.subplots_adjust(bottom=0.2)
            # plt.tight_layout()

            if figname is not None:
                plt.savefig(figname + '.png',
                            dpi=dpi,
                            format='png',
                            bbox_extra_artists=bbox_extra_artists_tuple,
                            bbox_inches='tight')

            if show:
                plt.show()
            return fig
