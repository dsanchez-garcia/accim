# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The EMS objects of its own that a model has, and the names that they cannot share with those of accim (since
2026-12-29).

The EMS objects of accim have fixed names (``OutT``, ``DesignDay``, ``ComfStand``, ``ACST``, ``m``, ``n``...) and names
made with those of the zones and windows (``<zone>_OpT``...). EnergyPlus stops with two sensors, actuators, internal
variables or global variables with the same name, whatever their capitals, so accim does not add those that a model has.
If they are of the model and not of accim, both share them, and until that day nothing said it. Measured with EnergyPlus
25.1 on that day (``tests/core/test_own_ems_names.py`` simulates the main ones):

- a sensor, actuator or internal variable of the model with the name of one of accim is what the programs of accim read
  or set: another outdoor temperature, another component;
- a global variable is shared: a counter of the model named ``n`` counts from the ``n`` that accim sets in each
  timestep;
- a program or a program calling manager of the model with the name of one of accim runs in place of it, a subroutine
  stops EnergyPlus, and an EMS output variable reports the variable of the model with the name of an output of accim;
- the variables that a program does not declare are local to it, and keep their values from one run of the program to
  the next one. If accim declares their names, they are global. Those that a program of the model reads before it sets
  them, or after it runs another program that sets them, change; and what a program of the model sets in a sensor of
  accim is what the programs of accim read afterwards. A variable that the programs of both always set before they read
  it, such as the ``m`` and ``n`` of three example files of EnergyPlus (``EMSTestMathAndKill.idf``,
  ``HospitalBaselineReheatReportEMS.idf`` and, only ``n``, ``AtticRoof_RadiantBarriers.idf``), changes nothing but the
  test outputs of accim that report it (``z_test_CustAST_m`` and ``z_test_CustAST_n``, in the first one);
- the local variables of the programs of accim (``slope``, ``NoH_NoC_reqs``...) set the global variable, internal
  variable or actuator of the model with their name, if there is one. A sensor gets its value again each time that
  EnergyPlus calls the EMS, in which the programs of the model run before those of accim, so only an output that reports
  it changes.

:func:`check_own_ems_names` refuses the models in which the results would change, before accim changes them, and names
the objects. The names of accim are not in a list: the function that is going to change the model runs first on a copy
of it without its own EMS objects, and what it writes there is compared with them. So the names are those of the call
(its script type, zones, windows and options), and those that accim gets in the future are checked too. The models
without EMS objects of their own (and those that only have those of accim) have nothing to compare: no copy is made.

An object of the model that is the same as that of accim (the sensor of the same output, a program with the same
lines) can be shared. In a model that has the ACCIS, or the setpoints based on the PMV, the programs of accim are known
by their names (:data:`ACCIM_PROGRAMS`), and the variables that they use are of accim: the functions of accim can be
called again on it, and its user can add programs that read or set the variables of accim. An object that declares a
local variable of those programs (:data:`ACCIM_LOCAL_VARIABLES`) is of its user, who has added it: its programs, at the
end of the model, run after those of accim, so what they read in it is what accim has set. With ``slope``, a sensor of
the wind speed gave -0.16 to them instead of 2.7 m/s on average, and a counter, 1 instead of 144 (the results of accim
did not change).

Two things are said in a warning, since the models with them work and what EnergyPlus does with them is known:

- **EMS actuators of the model on what accim controls**, with other names. EnergyPlus gives a component the value of the
  last actuator that it has in the IDF, whatever the order of the programs that set them, and its own control if that
  value is Null (measured with EnergyPlus 9.4, 9.6, 25.1, 25.2 and 26.2). So accim undoes those of the windows that it
  opens, since it adds its actuators at the end, unless the user has added them after those of accim. But accim gives
  the setpoints of the zones, and the opening of the ``ZoneVentilation`` objects, with schedules, and an actuator of the
  model on the setpoints of a zone (``Zone Temperature Control``, ``Zone Comfort Control``) or on the flow of one of
  those objects (``Zone Ventilation``) replaces them.
- **Global variables of the model that none of its EMS objects uses**, and that accim uses. A Python script or plugin
  can read and set them through the API of EnergyPlus (``get_ems_global_handle``), which finds by its name any variable
  of the EMS, also the sensors and the local variables of the programs. What is in the scripts, accim cannot see:
  neither the names that they use nor the components that they actuate. The variables of ``PythonPlugin:Variables``
  objects are others, whatever their names.
"""

import contextlib
import copy
import functools
import io
import re
import sys
import warnings
from typing import Any, Callable, Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

from accim.sim.ems.erl import BUILT_IN_VARIABLES

__all__ = ['ACCIM_LOCAL_VARIABLES', 'ACCIM_PROGRAMS', 'OwnEmsObjects', 'check_own_ems_names', 'is_trial',
           'names_checked', 'taken_names', 'trial_copy']

#: The names of the EMS programs that accim writes: those of the ACCIS (of accim 0.x, 1.0 and 1.1 too), those of the
#: setpoints of the hooks and those of the setpoints based on the PMV. Only the models that have them are looked at with
#: this list, to tell them from the programs of the model (tests/core/test_own_ems_names.py fails if the golden files,
#: the constants of the modules or the models of its tests have a program of accim that is not here)
ACCIM_PROGRAMS = re.compile('|'.join((
    'SetComfTemp', 'SetAppLimits', 'ApplyCAT', 'SetAST', r'SetAST_(Master|CS\d+_\d+)', 'SetASTnoTol',
    'SetDesignDayMean', 'InitASTvariables', 'SetVST', r'SetInputData(_\w+)?', r'SetGeoVar\w+',
    r'CountHours(NoApp|Below)?_\w+',
    r'(ApplyAST|RunACCIS|SetMyVOF|SetWindowOperation|ApplyWindowRule|SetAutoOpening|ApplyAutoOpening|ApplyHVACoff)_\w+',
    r'(ApplySetpointLimits|ApplyDriftLimiter|CountLongTermDiscomfort|SelectCustomRegime|SetOutdoorMetric)_\w+',
    'InitWindowRule', 'InitAutoOpening', 'InitDriftLimiter', 'InitOutdoorMetric', 'SetOutdoorMetric',
    r'Make\w+BuildAvg', 'CloseWindowsOnDesignDays', 'ReadHVACSensors',
    r'(ApplyHookSetpoints|ApplyHookVST|SetSETFeedback)_\w+', 'InitHookSetpoints', 'WarnMissingHook', 'HookArguments',
    'set_cooling_season(_input_data)?', r'(set_zone_input_data|average_PMV|apply_mixed_mode)_\w+', 'init_mixed_mode',
    r'(apply|monitor|count)_(aPMV|ePMV|PMV)_\w+', r'count_ppd_weighted_hours_\w+', r'correct_activity_\w+',
)), re.IGNORECASE)
#: The local variables of those programs: the names that they set and that accim does not declare in any model. Only the
#: objects that a model with those programs declares are looked at with this list, to know those that its user has added
#: (the same tests fail if a program of accim has one that is not here)
ACCIM_LOCAL_VARIABLES = re.compile('|'.join((
    r'(ACST|AHST)(roundedUp|x2)', r'rounded(ACST|AHST)x2', r'estimate(ACST|AHST)', 'meets_base_reqs', 'NoH_NoC_reqs',
    r'ventilates_HVACmode[12]_\w+', r'\w+_TempDiffVOF', 'slope', 'HVACoffOpening', 'MixedModeCtrl', r'HookArg_\w+',
    r'\w+BuildAvg(Num|Den)', r'auto(Calm|Forget|LeakNow|Left|Takes|Total|Vent|Wanted)', 'airOverNow', 'coldIfOpen',
    'hotIfOpen', 'optNext', 'outTwith', 'radTopen', 'winEffNow', 'winOpening', r'outdoor(DaysSum|MidRange)',
    'mm_(cooler|drop|high|index|low|mid|open|outdoor|part|span|t_span|vent|vof|vsp)', r'metabolic_PMV_\w+',
    r'ppd_(exp|limit|lower|pmv[24]?|upper)_\w+',
)), re.IGNORECASE)
#: The programs with which a model has the ACCIS or the setpoints based on the PMV
_INPUT_PROGRAMS = re.compile(r'SetInputData(_\w+)?|set_zone_input_data_\w+', re.IGNORECASE)
#: The program of accim that a model can have without them (accim.sim.ems.design_days), and its lines
_DESIGN_DAY_PROGRAM = 'CLOSEWINDOWSONDESIGNDAYS'
_DESIGN_DAY_LINES = re.compile(r'IF \w+ == 1(\|SET \w+ = 0)+\|ELSE(\|SET \w+ = NULL)+\|ENDIF')
#: The program that accim completes, or runs from another calling manager, if the model has one with its name
#: (accim.sim.outputs), and the outputs that it takes for it
_COMPLETED_PROGRAM = 'READHVACSENSORS'
_COMPLETED_OUTPUTS = 'READ BY THE EMS_'
#: The outputs of accim with the inputs of the last zone, for tests: a model is not refused because one of its programs
#: changes what they report
_TEST_OUTPUTS = 'Z_TEST_'

_SENSOR = 'EnergyManagementSystem:Sensor'
_GLOBAL = 'EnergyManagementSystem:GlobalVariable'
_OUTPUT = 'EnergyManagementSystem:OutputVariable'
_METERED_OUTPUT = 'EnergyManagementSystem:MeteredOutputVariable'
_TREND = 'EnergyManagementSystem:TrendVariable'
_PROGRAM = 'EnergyManagementSystem:Program'
_SUBROUTINE = 'EnergyManagementSystem:Subroutine'
_MANAGER = 'EnergyManagementSystem:ProgramCallingManager'
#: The objects that declare a variable for all the EMS programs, with the name in their first field, as the messages
#: call them
_VARIABLES = {
    _SENSOR: 'sensor',
    'EnergyManagementSystem:Actuator': 'actuator',
    'EnergyManagementSystem:InternalVariable': 'internal variable',
    'EnergyManagementSystem:CurveOrTableIndexVariable': 'curve or table index variable',
    'EnergyManagementSystem:ConstructionIndexVariable': 'construction index variable',
    'ExternalInterface:Variable': 'variable of the external interface',
    'ExternalInterface:Actuator': 'actuator of the external interface',
    'ExternalInterface:FunctionalMockupUnitImport:To:Variable': 'variable of the FMU',
    'ExternalInterface:FunctionalMockupUnitImport:To:Actuator': 'actuator of the FMU',
    'ExternalInterface:FunctionalMockupUnitExport:To:Variable': 'variable of the FMU',
    'ExternalInterface:FunctionalMockupUnitExport:To:Actuator': 'actuator of the FMU',
}
_GLOBAL_KIND = 'global variable'
#: The components of the EMS actuators that replace what accim gives with schedules, in upper case: the type of those of
#: the setpoints of a zone, by the type of its thermostat, and the type and the control of the ventilation objects
_THERMOSTATS = {'ZoneControl:Thermostat': 'ZONE TEMPERATURE CONTROL',
                'ZoneControl:Thermostat:ThermalComfort': 'ZONE COMFORT CONTROL'}
_VENTILATION = ('ZONE VENTILATION', 'AIR EXCHANGE FLOW RATE')
_SETPOINT = re.compile('HEATING|COOLING')
#: The attributes of the copy of a model on which a call is tried: that it is one, and the names of the EMS variables
#: of the model, which it has not
_TRIAL = '_accim_names_trial'
_TAKEN = '_accim_taken_names'
#: The attribute of a model while a function that has checked it calls other functions of accim
_CHECKED = '_accim_names_checked'
#: The objects that the message names (the number of the others follows them)
_SHOWN = 12


class _Variable(NamedTuple):
    """A variable that an EMS object declares: its kind in the messages, its name and the other fields of the object
    (none in the global variables), as they are compared and as they are in the model."""

    kind: str
    name: str
    definition: Tuple[str, ...]
    fields: Tuple[str, ...] = ()


class _Program(NamedTuple):
    """An EMS program or subroutine: its kind, its name and its lines."""

    kind: str
    name: str
    lines: Tuple[str, ...]


class _Output(NamedTuple):
    """An EMS output variable: its name, the EMS variable that it reports and the program of that variable."""

    name: str
    variable: str
    program: str


def _objects(idf: Any, object_type: str) -> List[Any]:
    """The objects of a type of a model (none if its version of EnergyPlus has not the type)."""
    try:
        return list(idf.idfobjects[object_type])
    except KeyError:
        return []


def _text(value: Any) -> str:
    """A field as it is compared: EnergyPlus does not tell the capitals of the names apart."""
    return ' '.join(str(value).split()).upper()


def _fields(obj: Any) -> List[str]:
    """The fields of an object after its type, without the empty ones at the end."""
    fields = [str(value).strip() for value in obj.fieldvalues[1:]]
    while fields and not fields[-1]:
        fields.pop()
    return fields


class _EmsObjects:
    """The EMS objects of a model, or some of them, by name (in upper case): their variables, programs, program calling
    managers and output variables, and the variables that the trend variables log."""

    def __init__(self) -> None:
        self.variables: Dict[str, _Variable] = {}
        self.programs: Dict[str, _Program] = {}
        self.managers: Dict[str, Tuple[str, ...]] = {}
        self.outputs: Dict[str, _Output] = {}
        self.logged: Set[str] = set()

    @classmethod
    def of(cls, idf: Any) -> '_EmsObjects':
        """Those of a model."""
        found = cls()
        for object_type, kind in _VARIABLES.items():
            for obj in _objects(idf, object_type):
                fields = _fields(obj)
                if fields:
                    found.variables[_text(fields[0])] = _Variable(kind, fields[0], tuple(map(_text, fields[1:])),
                                                                  tuple(fields[1:]))
        for obj in _objects(idf, _GLOBAL):
            for name in filter(None, _fields(obj)):
                found.variables.setdefault(_text(name), _Variable(_GLOBAL_KIND, name, ()))
        for object_type, kind in ((_PROGRAM, 'program'), (_SUBROUTINE, 'subroutine')):
            for obj in _objects(idf, object_type):
                fields = _fields(obj)
                if fields:
                    found.programs[_text(fields[0])] = _Program(kind, fields[0], tuple(filter(None, fields[1:])))
        for obj in _objects(idf, _MANAGER):
            fields = _fields(obj)
            if fields:
                found.managers[_text(fields[0])] = tuple(fields)
        for object_type in (_METERED_OUTPUT, _OUTPUT):
            for obj in _objects(idf, object_type):
                program = str(obj.EMS_Program_or_Subroutine_Name or '').strip()
                found.outputs[_text(obj.Name)] = _Output(str(obj.Name).strip(), _text(obj.EMS_Variable_Name),
                                                         _text(program))
        for obj in _objects(idf, _TREND):
            found.logged.update(map(_text, _fields(obj)[1:2]))
        return found

    @functools.cached_property
    def flow(self) -> '_Flow':
        """What its programs do with their variables."""
        return _Flow(self.programs)

    def reported(self) -> Set[str]:
        """The variables that its output variables and trend variables take."""
        return {output.variable for output in self.outputs.values()} | self.logged

    def __bool__(self) -> bool:
        return bool(self.variables or self.programs or self.managers or self.outputs)


# ----------------------------------------------------------------------------------------------------------
# What the programs do with their variables
# ----------------------------------------------------------------------------------------------------------

#: The names in an Erl expression that are not functions (``@Max``...) nor parts of numbers (``1E5``)
_NAMES = re.compile(r'(?<![@\w.])[A-Za-z]\w*')


def _names(expression: str) -> Set[str]:
    """The names of the variables of an Erl expression, in upper case."""
    return set(map(str.upper, _NAMES.findall(expression)))


def _statements(lines: Iterable[str]) -> List[Tuple[Any, ...]]:
    """The statements of an EMS program: ``('set', variable, names read)``, ``('run', program)``, ``('return', names
    read)``, and ``('if', branches, statements of the ELSE)`` and ``('while', branches, [])``, whose branches are
    ``(names read by the condition, statements)``.

    Only the names are read, so any expression is good: the compiler of accim (:mod:`accim.sim.ems.erl`) does not have
    all the functions of EnergyPlus. The lines that are not statements, with which EnergyPlus stops, are left out."""
    body: List[Tuple[Any, ...]] = []
    outer: List[List[Tuple[Any, ...]]] = []
    for line in lines:
        keyword, _, rest = line.strip().partition(' ')
        keyword = keyword.upper()
        if keyword == 'SET':
            variable, _, expression = rest.partition('=')
            body.append(('set', _text(variable), _names(expression)))
        elif keyword == 'RUN':
            body.append(('run', _text(rest)))
        elif keyword == 'RETURN':
            body.append(('return', _names(rest)))
        elif keyword in ('IF', 'WHILE'):
            branch = (_names(rest), [])
            body.append((keyword.lower(), [branch], []))
            outer.append(body)
            body = branch[1]
        elif outer and keyword == 'ELSEIF':
            branch = (_names(rest), [])
            outer[-1][-1][1].append(branch)
            body = branch[1]
        elif outer and keyword == 'ELSE':
            body = outer[-1][-1][2]
        elif outer and keyword in ('ENDIF', 'ENDWHILE'):
            body = outer.pop()
    return outer[0] if outer else body


class _Flow:
    """What the lines of some EMS programs do with their variables.

    :param programs: The programs and subroutines, by name in upper case.
    """

    def __init__(self, programs: Dict[str, _Program]) -> None:
        self.statements = {key: _statements(program.lines) for key, program in programs.items()}
        #: The variables that each program reads, and those that it sets (without those of the programs that it runs)
        self.reads: Dict[str, Set[str]] = {key: set() for key in programs}
        self.sets: Dict[str, Set[str]] = {key: set() for key in programs}
        self._runs: Dict[str, Set[str]] = {key: set() for key in programs}
        for key, statements in self.statements.items():
            self._visit(key, statements)

    def _visit(self, key: str, statements: Sequence[Any]) -> None:
        for statement in statements:
            if statement[0] == 'run':
                self._runs[key].add(statement[1])
            elif statement[0] in ('if', 'while'):
                for condition, body in statement[1]:
                    self.reads[key] |= condition
                    self._visit(key, body)
                self._visit(key, statement[2])
            else:
                self.reads[key] |= statement[-1]
                if statement[0] == 'set':
                    self.sets[key].add(statement[1])

    def uses(self, key: str) -> Set[str]:
        """The variables that a program reads or sets."""
        return self.reads[key] | self.sets[key]

    def all_used(self) -> Set[str]:
        """The variables that the programs read or set."""
        return set().union(*(self.uses(key) for key in self.statements)) if self.statements else set()

    def all_set(self) -> Set[str]:
        """The variables that the programs set."""
        return set().union(*self.sets.values()) if self.sets else set()

    def in_run(self, key: str, of: Dict[str, Set[str]]) -> Set[str]:
        """The variables that a program reads or sets (``of``, :attr:`reads` or :attr:`sets`), with those of the
        programs that it runs. None if it is not one of these programs."""
        found: Set[str] = set()
        pending, seen = [key], set()
        while pending:
            program = pending.pop()
            if program not in seen and program in of:
                seen.add(program)
                found |= of[program]
                pending.extend(self._runs[program])
        return found

    def kept(self, key: str) -> Set[str]:
        """The variables that a program can read before it sets them in the same run, or after it has run another
        program that sets them: with the value that they had from its last run if they are local to it, and with that
        of the other programs if they are global."""
        found: Set[str] = set()
        self._follow(self.statements[key], set(), found, None, [])
        return found

    def kept_in_chain(self, keys: Iterable[str]) -> Set[str]:
        """The global variables that some programs, one after the other as a program calling manager runs them, can read
        before one of them sets them, with those of the programs that they run in between."""
        found: Set[str] = set()
        state: Set[str] = set()
        for key in keys:
            state = self._run(key, state, found, [])
        return found

    def _run(self, key: str, state: Set[str], found: Set[str], running: List[str]) -> Set[str]:
        """Follow a program that another one runs, whose variables are the same: the variables set after it."""
        if key in running or key not in self.statements:
            return state
        ends: List[Set[str]] = []
        after = self._follow(self.statements[key], set(state), found, running + [key], ends)
        return set.intersection(*ends, *([] if after is None else [after]))

    def _follow(self, statements: Sequence[Any], state: Set[str], found: Set[str], running: Optional[List[str]],
                returns: List[Set[str]]) -> Optional[Set[str]]:
        """The variables that are set for sure after some statements, given those before them (None if they always end
        the program). ``found`` gets those that the statements can read without being set, and ``returns`` those that
        are set in each RETURN. ``running`` is None to leave the programs that the statements run apart, whose
        variables are others, or the programs that run them."""
        for statement in statements:
            kind = statement[0]
            if kind == 'set':
                found |= statement[2] - state
                state = state | {statement[1]}
            elif kind == 'run':
                if running is None:
                    state = state - (self.in_run(statement[1], self.sets) if statement[1] in self.sets else state)
                else:
                    state = self._run(statement[1], state, found, running)
            elif kind == 'return':
                found |= statement[1] - state
                returns.append(state)
                return None
            else:
                ends = []
                for condition, body in statement[1]:
                    found |= condition - state
                    ends.append(self._follow(body, set(state), found, running, returns))
                if kind == 'if':
                    # (a WHILE can run no time: what it sets is not set for sure)
                    ends.append(self._follow(statement[2], set(state), found, running, returns))
                    ends = [end for end in ends if end is not None]
                    if not ends:
                        return None
                    state = set.intersection(*ends)
        return state


# ----------------------------------------------------------------------------------------------------------
# The objects of the model, and those that accim writes
# ----------------------------------------------------------------------------------------------------------

def is_trial(idf: Any) -> bool:
    """True if a model is the copy on which accim tries what a call writes (:func:`check_own_ems_names`,
    :func:`trial_copy`), which is thrown away: nothing is written on the disk for it."""
    return bool(getattr(idf, _TRIAL, False))


def taken_names(idf: Any) -> Set[str]:
    """The names, in upper case, of the EMS variables of the model whose copy ``idf`` is (:func:`is_trial`), which the
    copy has not: the functions that give another name to an object of accim if the model has one with its name
    (``DesignDay_2``...) give it in the copy too. None in any other model."""
    return set(getattr(idf, _TAKEN, ()))


@contextlib.contextmanager
def names_checked(idf: Any) -> Iterator[None]:
    """While it is active, the names of a model are not checked: for the functions that call others that check them
    once they have checked the whole call."""
    before = getattr(idf, _CHECKED, False)
    setattr(idf, _CHECKED, True)
    try:
        yield
    finally:
        setattr(idf, _CHECKED, before)


def _is_of_accim(program: _Program, key: str, with_accim: bool) -> bool:
    """True if a program of a model is one of accim. The names are enough in the models with the ACCIS or with the
    setpoints based on the PMV; in the others, accim can only have written the program that closes the windows on the
    design days (:func:`accim.sim.apmv.add_vrf_system`)."""
    if program.kind != 'program':
        return False
    if key == _DESIGN_DAY_PROGRAM:
        return _DESIGN_DAY_LINES.fullmatch('|'.join(map(_text, program.lines))) is not None
    return with_accim and ACCIM_PROGRAMS.fullmatch(program.name) is not None


def _own_objects(every: _EmsObjects) -> _EmsObjects:
    """The EMS objects of a model that are not those of accim (see the module): in a model without programs of accim,
    all of them; in the others, its programs, the variables that they use (or that its outputs report) and the programs
    of accim do not, its outputs, the calling managers of its programs, its actuators and the objects that declare a
    variable of the programs of accim that accim does not declare."""
    with_accim = any(_INPUT_PROGRAMS.fullmatch(program.name) for program in every.programs.values())
    of_accim = {key: program for key, program in every.programs.items() if _is_of_accim(program, key, with_accim)}
    if not of_accim:
        return every
    own = _EmsObjects()
    own.programs = {key: program for key, program in every.programs.items() if key not in of_accim}
    used_by_accim = _Flow(of_accim).all_used()
    if with_accim:
        used, set_by_model = own.flow.all_used(), own.flow.all_set()

        def added(key: str, variable: _Variable) -> bool:
            """True if the user of accim has added an object to its model, although the programs of the user do not use
            it, or those of accim do."""
            if ACCIM_LOCAL_VARIABLES.fullmatch(key):
                # (a global variable that the programs of the user do not set is there to read or report that of accim)
                return variable.kind != _GLOBAL_KIND or key in set_by_model
            return 'actuator' in variable.kind and key not in used_by_accim

        of_user = {key for key, variable in every.variables.items() if added(key, variable)}
        own.outputs = {key: output for key, output in every.outputs.items()
                       if output.program in own.programs or output.variable in of_user or (
                           output.variable not in used_by_accim and output.variable in used)}
        used |= {output.variable for output in own.outputs.values()}
        own.variables = {key: variable for key, variable in every.variables.items()
                         if key in of_user or (key in used and key not in used_by_accim)}
    else:
        own.outputs = dict(every.outputs)
        own.variables = {key: variable for key, variable in every.variables.items() if key not in used_by_accim}
    own.managers = {key: fields for key, fields in every.managers.items()
                    if any(_text(name) in own.programs for name in fields[2:])}
    own.logged = every.logged & set(own.variables)
    return own


def _copy_without(idf: Any, own: _EmsObjects, taken: Iterable[str]) -> Any:
    """A copy of a model without some of its EMS objects, whose changes do not change the model.

    :param own: The EMS objects that it does not have.
    :param taken: The names of :func:`taken_names`.
    """
    trial = copy.copy(idf)
    trial.model = copy.copy(idf.model)
    trial.model.dt = {key: [] for key in idf.model.dt}
    trial.idfobjects = type(idf.idfobjects)()
    # The names of the objects that go, by type, and the field with the name
    removed = {_text(object_type): (own.variables, 1) for object_type in _VARIABLES}
    removed.update({_text(_PROGRAM): (own.programs, 1), _text(_SUBROUTINE): (own.programs, 1),
                    _text(_MANAGER): (own.managers, 1), _text(_OUTPUT): (own.outputs, 1),
                    _text(_METERED_OUTPUT): (own.outputs, 1), _text(_TREND): (own.variables, 2)})
    for key, objects in idf.idfobjects.items():
        sequence = type(objects)([], trial.model.dt.setdefault(key, []), trial)
        trial.idfobjects[key] = sequence
        names, field = removed.get(_text(key), ((), 1))
        for obj in objects:
            values = list(obj.obj)
            if names and _text(values[field] if len(values) > field else '') in names:
                continue
            if _text(key) == _text(_GLOBAL):
                values[1:] = [name for name in values[1:] if _text(name) and _text(name) not in own.variables]
                if len(values) == 1:
                    continue
            sequence.append(type(obj)(values, obj.objls, obj.objidd))
    setattr(trial, _TRIAL, True)
    setattr(trial, _TAKEN, frozenset(taken))
    return trial


def trial_copy(idf: Any) -> Any:
    """A copy of a model on which what a call writes can be tried (:func:`is_trial`): its changes do not change the
    model. It takes some hundredths of a second, and reading the model again with eppy, more than one second."""
    return _copy_without(idf, _EmsObjects(), ())


# ----------------------------------------------------------------------------------------------------------
# The comparison
# ----------------------------------------------------------------------------------------------------------

def _with_article(kind: str) -> str:
    return f'{"an" if kind[0] in "aeiou" else "a"} {kind}'


def _is_same(own: _Variable, of_accim: _Variable) -> bool:
    """True if two variables other than the global ones are the same: the sensor of the same output (those of the
    weather have the key Environment, or none), the actuator of the same component..."""
    if own.kind != of_accim.kind:
        return False
    weather = {'', '*', 'ENVIRONMENT'}
    pairs = zip((*own.definition, '', '', ''), (*of_accim.definition, '', '', ''))
    return all(a == b or (own.kind == 'sensor' and {a, b} <= weather) for a, b in pairs)


def _read_after_accim(own: _EmsObjects, accim: _EmsObjects, model: _EmsObjects) -> Set[str]:
    """The variables that a program of a model reads after one of accim has set them in the same call to the EMS:
    EnergyPlus runs the program calling managers of a calling point in the order of the model, where those that accim
    adds are the last ones. The parameters are those of :func:`_clashes`."""
    found: Set[str] = set()
    written: Dict[str, Set[str]] = {}
    for name in dict.fromkeys((*model.managers, *accim.managers)):
        # (those of accim can run more programs after the call)
        fields = [*map(_text, accim.managers.get(name) or model.managers[name])]
        of_accim = written.setdefault(''.join(fields[1:2]), set())
        for program in fields[2:]:
            found |= of_accim & own.flow.in_run(program, own.flow.reads)
            of_accim |= accim.flow.in_run(program, accim.flow.sets)
    return found


def _clashes(own: _EmsObjects, accim: _EmsObjects, model: _EmsObjects) -> List[str]:
    """What the EMS objects of a model and those of accim cannot share (see the module), as the message names it.

    :param own: The EMS objects of the model that are not those of accim.
    :param accim: Those that accim writes in the model, with those that it has written before.
    :param model: Those that the model has before the call, of its own and of accim.
    """
    def lines_of(program: _Program) -> Tuple[str, ...]:
        return (program.kind, *map(_text, program.lines))

    # (a program of the model that is the same as that of accim does what that of accim does)
    programs = {name: program for name, program in own.programs.items()
                if name not in accim.programs or lines_of(program) != lines_of(accim.programs[name])}
    own_flow, accim_flow = _Flow(programs), accim.flow
    used, set_by_model = own_flow.all_used(), own_flow.all_set()
    used_by_accim, set_by_accim = accim_flow.all_used(), accim_flow.all_set()
    # The variables whose value the programs of accim take from before, or its outputs report
    kept_by_accim = {output.variable for name, output in accim.outputs.items() if not name.startswith(_TEST_OUTPUTS)}
    # (some global variables of accim do nothing in some models, such as ACSToffset)
    does_nothing = {name for name, variable in accim.variables.items() if variable.kind == _GLOBAL_KIND
                    and name not in used_by_accim | kept_by_accim}
    for fields in accim.managers.values():
        kept_by_accim |= accim_flow.kept_in_chain(map(_text, fields[2:]))
    # Those of the programs of the model: the global ones, that they share, and the local ones, that each one has
    reported = own.reported()
    kept_global, kept_local = set(reported), set(reported)
    for fields in own.managers.values():
        kept_global |= own_flow.kept_in_chain(map(_text, fields[2:]))
    for name in programs:
        kept_local |= own_flow.kept(name)
    # The sensors get their values again each time that EnergyPlus calls the EMS
    read_after_accim = _read_after_accim(own, accim, model)

    def changes_accim(name: str) -> bool:
        """True if what the programs of the model set in a variable of accim is what those of accim read."""
        return name in set_by_model and (name in kept_by_accim or accim.variables[name].kind != _GLOBAL_KIND)

    def where(name: str) -> str:
        """The programs of the model that use a variable."""
        return ', '.join(program.name for key, program in programs.items() if name in own_flow.uses(key))

    found = []
    # The variables that the model declares
    for name, variable in own.variables.items():
        of_accim = accim.variables.get(name)
        text = f'the {variable.kind} {variable.name}' + (f' (used in {where(name)})' if name in used else '')
        if of_accim is not None:
            if of_accim.kind != variable.kind:
                found.append(f'{text}, which is {_with_article(of_accim.kind)} of accim')
            elif not _is_same(variable, of_accim) or (variable.kind == _GLOBAL_KIND and name not in does_nothing
                                                      and (name in kept_global or changes_accim(name))):
                found.append(text)
        elif name in BUILT_IN_VARIABLES:
            if name in used_by_accim:
                found.append(f'{text}, which hides a variable of EnergyPlus that the programs of accim read')
        elif name in set_by_accim and (variable.kind.startswith('actuator') or name in (
                kept_global if variable.kind == _GLOBAL_KIND else reported | read_after_accim
                if variable.kind == 'sensor' else used | reported)):
            found.append(f'{text}, which the programs of accim set')
    # The variables that its programs set and do not declare, and accim does. (If they only read one, it is of accim:
    # EnergyPlus stops with a variable that nothing sets)
    for name in sorted(set_by_model - set(model.variables)):
        if name in accim.variables and name not in does_nothing and (name in kept_local or changes_accim(name)):
            of_accim = accim.variables[name]
            found.append(f'the variable {of_accim.name} that {where(name)} uses without declaring it, which is '
                         f'{_with_article(of_accim.kind)} of accim')
    # The programs, their calling managers and the outputs
    found.extend(f'the {program.kind} {program.name}' for name, program in programs.items()
                 if name in accim.programs and name != _COMPLETED_PROGRAM)
    for name, fields in own.managers.items():
        of_accim = accim.managers.get(name)
        if of_accim is not None and not name.startswith(_COMPLETED_PROGRAM) and (
                [*map(_text, fields)] != [*map(_text, of_accim)]):
            found.append(f'the program calling manager {fields[0]}')
    for name, output in own.outputs.items():
        of_accim = accim.outputs.get(name)
        if of_accim is not None and _COMPLETED_OUTPUTS not in name and of_accim.variable != output.variable:
            found.append(f'the EMS output variable {output.name}')
    return found


def _set_by_schedules(idf: Any, schedules: Set[str]) -> Set[Tuple[str, ...]]:
    """What a model takes from some schedules and the EMS actuators of other components replace, by the component, its
    type and its control, in upper case: the setpoints of the zones whose thermostats follow them, and the flow rate of
    the ventilation objects that open with them."""
    from accim.sim.hvac.thermostats import zone_lists, zones_of

    found: Set[Tuple[str, ...]] = set()
    setpoints: Dict[str, Set[str]] = {}
    for key, objects in idf.idfobjects.items():
        object_type = _text(key)
        if object_type.startswith('ZONEVENTILATION:'):
            found.update((_text(obj.Name), *_VENTILATION) for obj in objects
                         if schedules & set(map(_text, obj.fieldvalues[2:])))
        elif object_type.startswith('THERMOSTATSETPOINT:'):
            for obj in objects:
                for field, value in zip(obj.fieldnames[2:], obj.fieldvalues[2:]):
                    if _text(value) in schedules:
                        # Which setpoint it is, by its field or, in the objects that have only one, by their type
                        which = _SETPOINT.findall(_text(field)) or _SETPOINT.findall(object_type)
                        setpoints.setdefault(_text(obj.Name), set()).update(f'{name} SETPOINT' for name in which)
    lists = zone_lists(idf)
    for object_type, component_type in _THERMOSTATS.items():
        for thermostat in _objects(idf, object_type):
            controls = set().union(*(setpoints.get(_text(value), ()) for value in thermostat.fieldvalues[3:]))
            found.update((_text(zone), component_type, control) for zone in zones_of(thermostat, lists)
                         for control in controls)
    return found


def _same_components(own: _EmsObjects, accim: _EmsObjects, model: _EmsObjects, idf: Any) -> str:
    """The EMS actuators of a model on what accim controls (see the module), as the warning says them, or ''.

    The first parameters are those of :func:`_clashes`, and ``idf`` is the model in which accim has written."""
    actuators = {name: variable for name, variable in own.variables.items() if 'actuator' in variable.kind}
    if not actuators:
        return ''
    # (the program of the design days leaves out the windows that the EMS of the model opens: accim.sim.ems.design_days)
    of_programs = set().union(*(names for program, names in accim.flow.sets.items() if program != _DESIGN_DAY_PROGRAM))
    of_accim = {variable.definition[:3]: name for name, variable in accim.variables.items()
                if name in of_programs and variable.kind == 'actuator'}
    scheduled = _set_by_schedules(idf, {component for component, kind, _ in of_accim if kind.startswith('SCHEDULE:')})
    order = list(model.variables)
    set_by_model = own.flow.all_set()
    undone, undo, replace, both = [], [], [], []
    for name, variable in actuators.items():
        component, same = variable.definition[:3], of_accim.get(variable.definition[:3])
        found = None
        if same is not None and same != name:
            if variable.kind != 'actuator':
                found = both
            elif same in order and order.index(same) < order.index(name):
                # (one that nothing sets is Null, which gives the component back to its own control)
                found = undo
            elif name in set_by_model:
                found = undone
        elif component in scheduled and (name in set_by_model or variable.kind != 'actuator'):
            found = replace
        if found is not None:
            found.append(f'{variable.name} ({variable.fields[2]} of {variable.fields[0]})')
    last = 'EnergyPlus gives a component the value of its last actuator in the IDF'
    return '; '.join(text for names, text in (
        (undone, f'those of accim undo {", ".join(undone)}, since {last}'),
        (undo, f'{", ".join(undo)} undo{"es" if len(undo) == 1 else ""} those of accim, since {last}'),
        (both, f'{", ".join(both)} and those of accim undo each other'),
        (replace, f'{", ".join(replace)} replace{"s" if len(replace) == 1 else ""} the setpoints or the openings that '
                  f'accim gives with schedules')) if names)


def _only_for_scripts(own: _EmsObjects, accim: _EmsObjects) -> List[str]:
    """The global variables that a model declares and none of its EMS objects uses, and that accim uses (see the
    module). The parameters are those of :func:`_clashes`."""
    used = own.flow.all_used() | own.reported()
    used_by_accim = accim.flow.all_used() | accim.reported()
    return [variable.name for name, variable in own.variables.items()
            if variable.kind == _GLOBAL_KIND and name not in used and name in used_by_accim]


def _level_out_of_accim() -> int:
    """The stack level, for a warning of the function that calls this one, of the first line that is not of accim."""
    level, frame = 1, sys._getframe(1)
    while frame.f_back is not None and frame.f_globals.get('__name__', '').partition('.')[0] == 'accim':
        level, frame = level + 1, frame.f_back
    return level


class OwnEmsObjects:
    """The EMS objects of a model that are not those of accim, and a copy of the model without them, in which accim
    tries what it is going to write in the model (see the module). It is false if the model has none.

    :param idf: The model (eppy), which does not change.
    :param name: The name of the model in the warnings, if there are several.
    """

    def __init__(self, idf: Any, name: str = '') -> None:
        checked = is_trial(idf) or getattr(idf, _CHECKED, False)
        self._model = _EmsObjects() if checked else _EmsObjects.of(idf)
        self._own = _own_objects(self._model)
        self._trial = _copy_without(idf, self._own, self._own.variables) if self._own else None
        self._name = f'The model {name}'.strip()
        self._said: Set[str] = set()

    def __bool__(self) -> bool:
        return bool(self._own)

    def check(self, write: Callable[[Any], Any], keep: bool = True) -> None:
        """Try in the copy what a call writes, and compare it with the EMS objects of the model.

        What the call prints and its warnings are not given for the copy. If the call stops in the copy, nothing is
        compared: it stops in the model too, with its own message. The warnings of the comparison (see the module) are
        given once.

        :param write: The function that writes, which takes the copy.
        :param keep: True to leave what it writes in the copy, for the next call; False to throw it away.
        :raises ValueError: If the model and accim cannot share the names of some EMS objects, with their names.
        """
        if not self:
            return
        trial = self._trial if keep else _copy_without(self._trial, _EmsObjects(), taken_names(self._trial))
        try:
            with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()):
                warnings.simplefilter('ignore')
                write(trial)
        except Exception:  # noqa: BLE001 (that of the call, which the model gives again)
            return
        accim = _EmsObjects.of(trial)
        clashes = _clashes(self._own, accim, self._model)
        if clashes:
            more = f'; and {len(clashes) - _SHOWN} more' if len(clashes) > _SHOWN else ''
            raise ValueError(f'The model has EMS objects of its own with the names of those of accim: '
                             f'{"; ".join(clashes[:_SHOWN])}{more}. EnergyPlus does not take two with the same name, '
                             f'whatever their capitals, so the model and accim would share them, and the results of '
                             f'one of them could be wrong. Give those of the model other names, in its EMS objects '
                             f'and in the lines of its EMS programs, before calling accim. The model has not changed.')
        actuators = _same_components(self._own, accim, self._model, trial)
        names = _only_for_scripts(self._own, accim)
        for message in (
                actuators and f'{self._name} has EMS actuators of its own on what accim controls: {actuators}. Remove '
                              f'them, or the lines of the EMS programs that set them, for accim to control it alone.',
                names and f'{self._name} declares the EMS global variables {names}, which none of its EMS objects uses '
                          f'and accim uses too: a Python script that reads or sets them through the API of EnergyPlus '
                          f'would read or change those of accim. Give them other names, in the model and in the '
                          f'script.'):
            if message and message not in self._said:
                self._said.add(message)
                warnings.warn(message, UserWarning, stacklevel=_level_out_of_accim())


def check_own_ems_names(idf: Any, write: Callable[[Any], Any]) -> None:
    """Stop, before accim changes a model, if the model has EMS objects of its own whose names it cannot share with
    those of accim (see the module).

    :param idf: The model (eppy), which does not change.
    :param write: The function that is going to change the model, which takes the model: if the model has EMS objects
        of its own, it runs on a copy of the model without them, without printing anything nor giving warnings.
    :raises ValueError: If the model has them, with their names.
    """
    OwnEmsObjects(idf).check(write)
