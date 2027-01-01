"""The EMS of a model with the ACCIS, run without EnergyPlus, for the tests of what its programs do together: the test
gives the outputs of EnergyPlus that the sensors of the model read, and asks for what its actuators set. The Erl
interpreter of accim runs the programs of each calling point in the order of the model, as EnergyPlus does, and stops
with a variable that nothing has set."""

#: What the tests call the outputs that the sensors of accim read, and their values if the test gives none
OUTPUTS = {
    'outdoor': (20, 'Site Outdoor Air Drybulb Temperature', 'Zone Outdoor Air Drybulb Temperature'),
    'rmot': (15, 'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature'),
    'pmot': (15, 'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature'),
    'operative': (24, 'Zone Operative Temperature', 'Zone Thermal Comfort Operative Temperature'),
    'radiant': (24, 'Zone Mean Radiant Temperature', 'Zone Thermal Comfort Mean Radiant Temperature'),
    'air': (24, 'Zone Mean Air Temperature', 'Zone Air Temperature'),
    'pmv': (0, 'Zone Thermal Comfort Fanger Model PMV'),
    'heating_setpoint': (20, 'Zone Thermostat Heating Setpoint Temperature'),
    'cooling_setpoint': (26, 'Zone Thermostat Cooling Setpoint Temperature'),
    'occupants': (1, 'People Occupant Count'),
    'wind': (1, 'Zone Outdoor Air Wind Speed'),
    'cooling': (0, 'Cooling Coil Total Cooling Rate'),
    'heating': (0, 'Heating Coil Heating Rate'),
    'load': (0, 'Zone Predicted Sensible Load to Setpoint Heat Transfer Rate'),
    'design_day': (0, 'Schedule Value'),
    # The heat balance of the air of the zones, which the automatic opening reads
    'heat_gains': (0, 'Zone Air Heat Balance Internal Convective Heat Gain Rate'),
    'heat_surfaces': (0, 'Zone Air Heat Balance Surface Convection Rate'),
    'heat_zones': (0, 'Zone Air Heat Balance Interzone Air Transfer Rate'),
    'heat_outdoor': (0, 'Zone Air Heat Balance Outdoor Air Transfer Rate'),
    'heat_system': (0, 'Zone Air Heat Balance System Air Transfer Rate',
                    'Zone Air Heat Balance System Convective Heat Gain Rate'),
}


class AccisRun:
    """The EMS of a model (eppy), from the beginning of an environment.

    :param timesteps: The timesteps per hour.
    :param sizing: True to run first the calling point of every timestep as EnergyPlus does in the zone sizing
        calculations, before the first environment: :meth:`begin` ends them.
    """

    def __init__(self, idf, timesteps=6, sizing=False, floor_area=50, volume=150):
        from accim.sim.ems.erl import ErlProgramSet
        from accim.sim.energyplus_api.idf import read_ems

        self.ems = read_ems(idf)
        self.reported = {str(output.Name): str(output.EMS_Variable_Name)
                         for output in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
        self.erl = ErlProgramSet(self.ems.programs, global_variables=self.ems.global_names(),
                                 actuators=[actuator[0] for actuator in self.ems.actuators])
        self.timesteps = timesteps
        self.environment = 0                                        # that of the sizing calculations
        self._rows = []
        for name, _, data in self.ems.internal_variables:
            self.erl.set(name, {'Zone Floor Area': floor_area, 'Zone Air Volume': volume}[data])
        self.erl.set('ZoneTimeStep', 1 / timesteps)
        self.erl.strict = not sizing
        if not sizing:
            self.begin()

    def begin(self):
        """Begin an environment: the variables are 0 again, and the programs of that calling point run."""
        if not self.environment:
            self.erl.initialise_set_variables()
        internal = {name: self.erl.get(name) for name, _, _ in self.ems.internal_variables}
        self.erl.reset()
        for name, value in internal.items():
            self.erl.set(name, value)
        self.erl.strict = True
        self.environment += 1
        self._run('BEGINNEWENVIRONMENT')

    def _run(self, point):
        for _, calling_point, programs in self.ems.calling_managers:
            if calling_point == point:
                for program in programs:
                    self.erl.run(program)

    def step(self, day=1, hour=12, timestep=1, **outputs):
        """Run the programs of a timestep: the ``timestep``-th one (from 1) of the hour that begins at ``hour`` on a day
        of the year.

        :param outputs: The values of :data:`OUTPUTS`: a number, or ``{zone: number}`` with the zones that have another
            one (the others have that of ``None``, or the default one).
        """
        from datetime import date, timedelta

        date_of_day = date(2023, 1, 1) + timedelta(days=day - 1)
        time = hour + timestep / self.timesteps
        for name, value in (('Month', date_of_day.month), ('DayOfMonth', date_of_day.day), ('DayOfYear', day),
                            ('DayOfWeek', date_of_day.isoweekday() % 7 + 1), ('Hour', hour), ('CurrentTime', time),
                            ('Minute', (time - hour) * 60), ('TimeStepNum', timestep), ('WarmupFlag', 0),
                            ('CurrentEnvironment', self.environment + 1)):
            self.erl.set(name, value)
        unknown = sorted(set(outputs) - set(OUTPUTS))
        assert not unknown, f'Not outputs of OUTPUTS: {unknown}'
        given = {variable: (outputs.get(name, default), default)
                 for name, (default, *variables) in OUTPUTS.items() for variable in variables}
        read = {}
        for name, key, variable in self.ems.sensors:
            value, default = given[variable]
            if isinstance(value, dict):
                own = [number for zone, number in value.items() if zone is not None and zone.upper() in key.upper()]
                value = own[0] if own else value.get(None, default)
            self.erl.set(name, value)
            read[key, variable] = value
        self._run('BEGINTIMESTEPBEFOREPREDICTOR')
        minutes = round(time * 60)
        self._rows.append((f'{date_of_day:%m/%d}  {minutes // 60:02d}:{minutes % 60:02d}:00', read, {
            **{('EMS', name): self.erl.get(variable) for name, variable in self.reported.items()},
            **{(component, control): self.erl.get(name) for name, component, _, control in self.ems.actuators
               if control == 'Schedule Value'}}))
        return self

    def steps(self, days=(1,), hours=range(24), **outputs):
        """Run whole days: the values of ``outputs`` can also be functions of the day and the hour of the timestep."""
        for day in days:
            for hour in hours:
                for timestep in range(1, self.timesteps + 1):
                    self.step(day, hour, timestep, **{
                        name: value(day, hour + timestep / self.timesteps) if callable(value) else value
                        for name, value in outputs.items()})
        return self

    def outputs(self):
        """The outputs of the timesteps that were run, as ``read_eso_using_readvarseso`` gives them. What the sensors
        read is of the timestep before, but for the occupants and the schedules, which EnergyPlus has before the EMS.
        """
        import pandas as pd

        rows = []
        for n, (_, read, calculated) in enumerate(self._rows):
            after = self._rows[min(n + 1, len(self._rows) - 1)][1]
            before = {output for output in read if output[1] in ('People Occupant Count', 'Schedule Value')}
            rows.append({**{output: (read if output in before else after)[output] for output in read}, **calculated})
        frame = pd.DataFrame(rows, index=[row[0] for row in self._rows], dtype=float)
        frame.columns = pd.MultiIndex.from_tuples([(key, variable, '') for key, variable in frame.columns])
        return frame

    def actuated(self, component, control=None):
        """What the EMS sets in a component of the model, or None if it sets nothing."""
        name, = (name for name, own, _, of in self.ems.actuators
                 if own.upper() == component.upper() and control in (None, of))
        return self.erl.get(name)

    def thermostat(self, zone):
        """The heating and the cooling setpoints of a zone ('Block1_Zone1'), which its thermostat reads."""
        return tuple(self.actuated(f'{setpoint}_Sch_{zone}') for setpoint in ('AHST', 'ACST'))

    def windows(self, zone):
        """The opening factors of the windows of a zone ('Block1:Zone1')."""
        return [self.erl.get(name) for name, component, kind, _ in self.ems.actuators
                if kind.upper() == 'AIRFLOW NETWORK WINDOW/DOOR OPENING' and zone.upper() in component.upper()]

    def output(self, name):
        """The value of an output variable of the EMS."""
        return self.erl.get(self.reported[name])
