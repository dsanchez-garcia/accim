"""The files of a simulation as EnergyPlus writes them, without EnergyPlus: its CSV, ESO and eio files.

:class:`SimulationFiles` follows what EnergyPlus 9.4 to 26.2 was seen to write (2026-12-31) in the simulations of models
with several run periods, sizing periods, outputs with a schedule of their own and the object OutputControl:Timestamp.
The tests with EnergyPlus of ``test_simulation_csv_dates.py`` check the main ones.
"""
import calendar

import numpy as np
import pandas as pd

DESIGN_DAY, RUN_PERIOD = 'SizingPeriod:DesignDay', 'WeatherFileRunPeriod'
#: A pass of the HVAC sizing simulation with days of the weather file: the eio file only has its warm-up days
PASS = 'a pass without a line'
#: The frequencies, in the order in which EnergyPlus reports them at the end of a day, and the record of the ESO file
#: with the date of their values
RECORDS = {'TimeStep': 2, 'Hourly': 2, 'Daily': 3, 'Monthly': 4, 'RunPeriod': 5}


class SimulationFiles:
    """The files of a simulation.

    :param environments: ``(type, first day, days)`` of each environment, in the order in which they are simulated.
    :param outputs: The frequency of each output, in the order of the files, with an asterisk if it has a schedule of
        its own, which leaves out one of each three periods, or two of them with two asterisks ('Hourly**'). Each
        value says where it is from: ``1e7`` for each output, ``1e5`` for each environment before it, and the number of
        the period in the environment.
    :param steps: The timesteps of each hour.
    """

    def __init__(self, environments, outputs, steps=2):
        self.environments = [(kind, pd.Timestamp(first), days) for kind, first, days in environments]
        self.outputs = [(f'ZONE {place}:Zone Mean Air Temperature [C]({output.rstrip("*")})', output.rstrip('*'),
                         output.count('*')) for place, output in enumerate(outputs)]
        self.steps = steps

    def periods(self, frequency):
        """The periods of a frequency, in the order of the simulation: the number of the environment, that of the period
        in it, and its beginning and its end."""
        periods = []
        for number, (_, first, days) in enumerate(self.environments):
            dates = pd.date_range(first, periods=days)
            if frequency in ('Monthly', 'RunPeriod'):
                groups = [dates] if frequency == 'RunPeriod' else [
                    dates[dates.to_period('M') == month] for month in dates.to_period('M').unique()]
                spans = [(group[0], group[-1] + pd.Timedelta(days=1)) for group in groups]
            else:
                length = pd.Timedelta(minutes={'TimeStep': 60 // self.steps, 'Hourly': 60, 'Daily': 1440}[frequency])
                spans = [(begin, begin + length) for begin in pd.date_range(
                    first, first + pd.Timedelta(days=days), freq=length, inclusive='left')]
            periods += [(number, place, *span) for place, span in enumerate(spans)]
        return periods

    def values(self, name):
        """The values of an output, one for each period of its frequency: NaN if its schedule leaves it out."""
        place, (_, frequency, scheduled) = next((place, output) for place, output in enumerate(self.outputs)
                                                if output[0] == name)
        return [np.nan if (number + period) % 3 < scheduled else 1e7 * (place + 1) + 1e5 * number + period
                for number, period, _, _ in self.periods(frequency)]

    def date(self, number, begin, end, iso=False, beginning=False):
        """The date of the row of a period: that of its end or, with ``beginning``, of its beginning, which is that of
        the last day in the months and in the run periods; with its year (``iso``), which is 0000 in the sizing periods.
        OutputControl:Timestamp has both."""
        moment = max(begin, end - pd.Timedelta(days=1)) if beginning else end
        day, hour = moment, f'{moment:%H:%M}:00'
        if not beginning and hour == '00:00:00':
            day, hour = moment - pd.Timedelta(days=1), '24:00:00'
        if iso:
            year = day.year if self.environments[number][0] == RUN_PERIOD else 0
            return f' {year:04d}-{day:%m-%d}T{hour}'
        return f' {day:%m/%d}  {hour}'

    def table(self, one_after_another=False, **dates):
        """The table with each value in the row of its date, which has those of the last time that it was simulated; or
        that of the CSV file: in this, the values of an output are ``one_after_another`` from the first period of its
        frequency, without those that its schedule leaves out, and the last periods have none."""
        rows = {}
        for name, frequency, _ in self.outputs:
            stamps = [self.date(number, begin, end, **dates) for number, _, begin, end in self.periods(frequency)]
            values = self.values(name)
            if one_after_another:
                values = [value for value in values if not np.isnan(value)]
                values += [np.nan] * (len(stamps) - len(values))
            for stamp in stamps:
                rows.setdefault(stamp, {})
            for stamp, value in zip(stamps, values):
                rows[stamp][name] = value
        table = pd.DataFrame([{'Date/Time': stamp, **rows[stamp]} for stamp in sorted(rows)],
                             columns=['Date/Time', *(name for name, _, _ in self.outputs)])
        if {frequency for _, frequency, _ in self.outputs} <= {'Monthly', 'RunPeriod'} and not dates.get('iso'):
            table['Date/Time'] = [f' {calendar.month_name[int(stamp[1:3])]}' for stamp in table['Date/Time']]
        return table

    def eso(self):
        """The text of the ESO file, with a record for the date of each period and, after it, the values; but a timestep
        without any value has no record."""
        lines = ['Program Version,EnergyPlus, Version 25.2.0-cf7368216c, YMD=2026.12.31 15:31']
        for code, (name, frequency, scheduled) in enumerate(self.outputs, 7):
            key, variable = name[:name.index('(')].split(':')
            longer = '' if RECORDS[frequency] == 2 else ' [Value,Min,Hour,Minute,Max,Hour,Minute]'
            lines.append(f'{code},{7 if longer else 1},{key},{variable} !{frequency}{longer}'
                         f'{",WORK DAYS" if scheduled else ""}')
        lines.append('End of Data Dictionary')
        values = {name: self.values(name) for name, _, _ in self.outputs}
        periods = [(number, end, place, frequency, begin, position) for place, frequency in enumerate(RECORDS)
                   if frequency in [output[1] for output in self.outputs]
                   for position, (number, _, begin, end) in enumerate(self.periods(frequency))]
        before = None
        for number, end, _, frequency, begin, position in sorted(periods):
            reported = [(code, values[name][position]) for code, (name, of_output, _) in enumerate(self.outputs, 7)
                        if of_output == frequency and not np.isnan(values[name][position])]
            if number != before:
                lines.append(f'1,ENVIRONMENT {number},  41.98, -87.92,  -6.00, 201.00')
                before = number
            if frequency == 'TimeStep' and not reported:
                continue
            last = end - pd.Timedelta(minutes=1)
            day = (last - self.environments[number][1]).days + 1
            lines.append({
                2: f'2,{day},{last.month:2d},{last.day:2d}, 0,{last.hour + 1:2d},'
                   f'{begin.minute:5.2f},{last.minute + 1:5.2f},Monday',
                3: f'3,{day},{last.month:2d},{last.day:2d}, 0,Monday', 4: f'4,{day},{last.month:2d}',
                5: f'5,{day}'}[RECORDS[frequency]])
            longer = '' if RECORDS[frequency] == 2 else ',17.5, 5,60,31.25,15,30'
            lines += [f'{code},{value}{longer}' for code, value in reported]
        return '\n'.join([*lines, 'End of Data', ' Number of Records Written=        1000']) + '\n'

    def eio(self, with_years=True):
        """The text of the eio file; without years in the run periods, as EnergyPlus 8.9 writes it."""
        lines, passes = [], 0
        for number, (kind, first, days) in enumerate(self.environments):
            form = '%m/%d/%Y' if kind == RUN_PERIOD and with_years else '%m/%d'
            last = first + pd.Timedelta(days=days - 1)
            if kind == PASS:
                passes = number + 1
            lines.append(None if kind == PASS else (
                f'Environment,ENVIRONMENT {number},{kind},{first:{form}},{last:{form}},{first:%A},{days},'
                'Use RunPeriod Specified Day,Yes,Yes,Yes,Yes,Yes,Clark and Allen'))
        listed = [line for line in lines if line]
        # With the HVAC sizing simulation, whose environments are the first ones, EnergyPlus goes through the list of
        # environments more times
        simulated = [[text for line in part for text in (line, 'Environment:WarmupDays,  6') if text]
                     for part in (lines[:passes], lines[passes:])]
        return '\n'.join([*listed, *simulated[0], *listed, *simulated[1]] if passes else simulated[1]) + '\n'

    def write(self, folder, late=True, eso=True, eio=True, with_years=True, **dates):
        """Write the files in a folder, and return the path of the CSV file.

        :param late: Whether the value of the first output is in the column of the second one in the rows where it is
            alone, as EnergyPlus 9.6 to 26.2 write it, and not 9.4.
        """
        folder.mkdir(parents=True, exist_ok=True)
        table = self.table(one_after_another=True, **dates)
        lines = [','.join(table.columns)]
        for stamp, *values in table.itertuples(index=False):
            fields = ['' if np.isnan(value) else repr(value) for value in values]
            while fields and not fields[-1]:
                fields.pop()
            # (a row without values has two empty fields, also in a file with one output)
            lines.append(','.join([stamp, *(['', ''] if not fields else ['', *fields] if late and len(fields) == 1
                                            else fields)]))
        path = folder / 'eplusout.csv'
        path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        if eso:
            path.with_suffix('.eso').write_text(self.eso(), encoding='utf-8')
        if eio:
            path.with_suffix('.eio').write_text(self.eio(with_years), encoding='utf-8')
        return path
