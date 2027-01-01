# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Output IDFs of :class:`accim.sim.accis.AddAccis`: one for each combination of the arguments.

All the output IDFs of an input IDF are the same model, with the ACCIS, and only differ in the EMS programs
SetInputData_<zone>, with the arguments of each zone (those of the combination, or those of ``zone_arguments`` for
some zones). :func:`set_combination` sets them in the model, which eppy then saves as each output IDF.

The output IDFs of comfort standard 24, INT Sun2026 SET (since 2026-12-10), also have the objects of its hook of the
backend of the Python API of EnergyPlus and of the feedback of the EMS that follows it, which
:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` writes with the arguments of :func:`hook_setpoints_arguments`.
"""

import math
import re
import warnings
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Dict, Iterator, List, Optional, Union

import numpy as np

from accim._stack_level import find_stack_level
from accim.sim.arguments import _number_of, as_list, check_outdoor_limits, to_day_of_year
from accim.sim.ems.auto_opening import AUTOMATIC_OPENING
from accim.sim.ems.inputs import input_lines, input_programs, input_values
from accim.sim.ems.programs import set_program_lines
from accim.sim.ems.setast import has_setpoints
from accim.sim.ems.static_setpoints import check_thermostat_setpoints, has_static_setpoints
from accim.sim.standards import COMFORT_STANDARDS, HOOK_COMFORT_STANDARDS

__all__ = ['Combination', 'DEFAULT_VENTILATION_CONTROLS', 'GenerationArguments', 'OutputIdfs', 'check_combinations',
           'check_name_suffix', 'check_static_setpoints_of_zones', 'combinations', 'generates_output_idf',
           'hook_setpoints_arguments',
           'hook_zone_arguments_errors', 'output_name', 'set_combination', 'uses_opening_factor', 'valid_values',
           'zone_arguments_errors', 'zone_input_arguments']

Number = Union[int, float]
#: The ventilation controls (``ventilation_control``) of mixed mode (HVACmode 2)
VENTILATION_CONTROLS = (0, 1, 2, 3, AUTOMATIC_OPENING)
#: The ventilation control of each HVAC mode if nobody gives it (since 2026-12-31): in mixed mode, the automatic
#: opening, with which the windows do not cool the zones too much in cold weather; the other modes do not have it
DEFAULT_VENTILATION_CONTROLS = {0: 0, 1: 0, 2: AUTOMATIC_OPENING}
#: The ventilation controls of mixed mode that open the windows with the venting opening factor, by the difference
#: between the indoor and outdoor temperatures
OPENING_FACTOR_CONTROLS = (2, 3)
#: The ventilation controls that natural ventilation (HVAC mode 1) does not have
_MIXED_MODE_CONTROLS = (2, 3, AUTOMATIC_OPENING)
_STATIC_MODES = (0.1, 0.2, 0.3, 0.4, 0.5, 1.1, 1.2, 1.3, 1.4, 1.5)
#: The ventilation arguments of the zones with HVACmode 0 in the output IDFs, where ventilation is not used
NO_VENTILATION = {'ventilation_control': 0, 'ventilation_setpoint_offset': 0, 'min_outdoor_temp_offset': 7,
                   'max_wind_speed': 6}
#: The comfort mode of comfort standard 24 whose setpoints need ``set_offset`` ('SET neutral +/- offset',
#: :data:`accim.sim.comfort_hooks.SUN2026_COMFORT_MODES`); that of the band of TSV, 1, does not take it
_SET_OFFSET_COMFORT_MODES = {24: 2}
#: The arguments of a zone that the hook of a comfort standard sets for all the zones of the model
_HOOK_ZONE_ARGUMENTS = ('comfort_standard', 'category', 'comfort_mode')
#: The characters that a file name cannot have, and '[', which separates the parts of the names of the output IDFs
_NOT_IN_SUFFIX = re.compile(r'[\\/:*?"<>|\[]')


def check_name_suffix(name_suffix: Any) -> str:
    """The suffix of the names of the output IDFs, '' for None.

    :raises ValueError: If it has a character that a file name cannot have, or '[' (since 2026-12-29). Windows writes a
        file with ':' in its name inside another one, without an error, and
        :class:`accim.data.postprocessing.main.Table` cannot read the results of a name with '['.
    """
    suffix = '' if name_suffix is None else str(name_suffix)
    if _NOT_IN_SUFFIX.search(suffix):
        raise ValueError('name_suffix: give it without \\ / : * ? " < > |, which a file name cannot have, nor [, which '
                         f'separates the parts of the names of the output IDFs, not {suffix!r}.')
    return suffix


def uses_opening_factor(hvac_mode: Any, ventilation_control: Any) -> bool:
    """Whether the windows of a zone open with the venting opening factor, whose arguments are
    ``opening_factor_max_temp_diff``, ``opening_factor_min_temp_diff`` and ``min_opening_factor``: always with natural
    ventilation (HVAC mode 1), and with :data:`OPENING_FACTOR_CONTROLS` in mixed mode (2)."""
    return hvac_mode == 1 or (hvac_mode == 2 and ventilation_control in OPENING_FACTOR_CONTROLS)


def _once(values: Any) -> List[Any]:
    """The values of a list, once each: a repeated one would write the same output IDFs again."""
    return list(dict.fromkeys(as_list(values)))


def _numbers_once(name: str, values: Any) -> List[float]:
    """The numbers of an argument with an output IDF for each value, once each (:func:`_once`).

    :raises ValueError: If one of them is not a number, with the name of the argument.
    """
    try:
        return _once([float(value) for value in as_list(values)])
    except (TypeError, ValueError):
        raise ValueError(f'{name} must be a number, or a list of numbers, not {values!r}.') from None


@dataclass
class GenerationArguments:
    """Arguments of the output IDFs (the lists give one output IDF for each combination of their values)."""

    comfort_standard: List[int]
    category: List[Number]
    comfort_mode: List[Number]
    hvac_mode: List[int] = field(default_factory=lambda: [0])
    #: None for that of each HVAC mode (:data:`DEFAULT_VENTILATION_CONTROLS`)
    ventilation_control: Optional[List[int]] = None
    setpoint_accuracy: Number = 10000
    category_cooling_offset: Number = 0
    category_heating_offset: Number = 0
    custom_cooling_upper_limit: Number = 0
    custom_cooling_lower_limit: Number = 0
    custom_heating_upper_limit: Number = 0
    custom_heating_lower_limit: Number = 0
    custom_slope: Number = 0
    custom_intercept: Number = 0
    custom_cooling_offset: Number = 0
    custom_heating_offset: Number = 0
    cooling_season_start: int = 121
    cooling_season_end: int = 274
    opening_factor_max_temp_diff: Number = 6
    opening_factor_min_temp_diff: Number = 1
    min_opening_factor: Number = 0.25
    ventilation_setpoint_offset: List[float] = field(default_factory=lambda: [0.0])
    min_outdoor_temp_offset: List[float] = field(default_factory=lambda: [50.0])
    max_wind_speed: List[float] = field(default_factory=lambda: [50.0])
    setpoint_tolerance_start: Number = 0.1
    setpoint_tolerance_end: Number = 0.1
    setpoint_tolerance_step: Number = 0.1
    name_suffix: str = ''
    #: The outdoor metric of the custom model (see :mod:`accim.sim.ems.outdoor_metric`)
    custom_outdoor_metric: Union[str, int] = 'pmot'
    custom_alpha: Number = 0.8
    custom_days: int = 30
    #: The minimum heating setpoint and the maximum cooling setpoint (see
    #: :mod:`accim.sim.ems.setpoint_limits`); None for none
    heating_setpoint_minimum: Optional[Number] = None
    cooling_setpoint_maximum: Optional[Number] = None
    #: The static setpoints of the comfort standards whose standard does not give them (JPN Aqilah 2025, see
    #: :mod:`accim.sim.ems.static_setpoints`), and those of the zones of INT Sun2026 SET in the timesteps without the
    #: setpoints of its hook
    static_heating_setpoint: Number = 20.0
    static_cooling_setpoint: Number = 28.0
    #: The limiter of the drift of the setpoints (task F2 of block F, see :mod:`accim.sim.ems.drift_limiter`); None for
    #: none (the zones without drift_mode have none of its inputs)
    drift_mode: Optional[str] = None
    max_drift_rate: Number = 0.5
    alpha_indoor: Number = 0.8
    delta_cool: Number = 1.0
    delta_heat: Number = 1.0
    initial_T_rm_in: Optional[Number] = None  # noqa: N815
    #: What decides when the windows take over from the HVAC system in mixed mode (see
    #: :mod:`accim.sim.ems.mixed_mode_control`; the zones with 'default' do not have its input)
    mixed_mode_control: str = 'default'
    #: Neither heating nor cooling in the zones while their windows are open in mixed mode (see
    #: :mod:`accim.sim.ems.hvac_off`; the zones without it do not have its input)
    hvac_off_with_windows_open: bool = False
    #: The arguments of the output IDFs of comfort standard 24, INT Sun2026 SET (since 2026-12-10), which are those of
    #: :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`: the half-width of its band of TSV, the offset of the
    #: setpoints from the neutral SET (comfort mode 2 only), and the relaxation and the slope of the feedback of the
    #: EMS; None for their defaults (``set_offset`` has none: without it, comfort mode 2 gives no output IDF)
    tsv_limit: Optional[Number] = None
    set_offset: Optional[Number] = None
    ems_relaxation: Optional[Number] = None
    ems_slope: Optional[Number] = None

    def __post_init__(self):
        self.comfort_standard = _once(self.comfort_standard)
        self.category = _once(self.category)
        self.comfort_mode = _once(self.comfort_mode)
        self.hvac_mode = _once([_number_of(mode) for mode in as_list(self.hvac_mode)])
        if self.ventilation_control is not None:
            self.ventilation_control = _once(self.ventilation_control)
        for name in ('ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed'):
            setattr(self, name, _numbers_once(name, getattr(self, name)))
        check_outdoor_limits(vars(self))
        self.cooling_season_start = to_day_of_year(self.cooling_season_start, 'cooling_season_start')
        self.cooling_season_end = to_day_of_year(self.cooling_season_end, 'cooling_season_end')
        self.name_suffix = check_name_suffix(self.name_suffix)

    @classmethod
    def air_conditioned(cls, **kwargs) -> 'GenerationArguments':
        """The arguments for full air-conditioning (no natural ventilation): HVACmode 0 only."""
        kwargs.update(hvac_mode=[0], ventilation_control=[0], ventilation_setpoint_offset=[0],
                      min_outdoor_temp_offset=[0], max_wind_speed=[0], opening_factor_max_temp_diff=1,
                      opening_factor_min_temp_diff=0, min_opening_factor=0)
        return cls(**kwargs)

    def ventilation_controls(self, hvac_mode: int) -> List[int]:
        """The ventilation controls of the output IDFs (or of the zones) with an HVAC mode: those given, whether or not
        it has them, or its default."""
        if self.ventilation_control is None:
            return [DEFAULT_VENTILATION_CONTROLS.get(hvac_mode, 0)]
        return self.ventilation_control

    def tolerances(self) -> List[float]:
        """The setpoint tolerances, from setpoint_tolerance_start to setpoint_tolerance_end (both included) in steps
        of setpoint_tolerance_step.

        The values are those of ``numpy.arange``, but their number does not depend on the rounding of the floats
        (``numpy.arange(0.1, 0.3 + 0.1, 0.1)`` gives 0.4 too).
        """
        start, step = round(self.setpoint_tolerance_start, 2), round(self.setpoint_tolerance_step, 2)
        stop = round(self.setpoint_tolerance_end + self.setpoint_tolerance_step, 2)
        if step <= 0:
            raise ValueError(f'setpoint_tolerance_step must be greater than 0 '
                             f'(it is {self.setpoint_tolerance_step}).')
        count = math.ceil((stop - start) / step - 1e-6)
        if count <= 0:
            return []
        return np.arange(start, start + (count - 0.5) * step, step).tolist()


@dataclass(frozen=True)
class Combination:
    """The arguments of one output IDF. None is not applicable ('X' in the name of the file)."""

    comfort_standard: Optional[int]
    category: Optional[Number]
    comfort_mode: Optional[Number]
    hvac_mode: int
    ventilation_control: Optional[int]
    ventilation_setpoint_offset: Optional[float]
    min_outdoor_temp_offset: Optional[float]
    max_wind_speed: Optional[float]
    setpoint_tolerance: Optional[float]

    @property
    def is_pmv(self) -> bool:
        return self.comfort_standard is None


def _generates(comfort_standard: int, category: Number, comfort_mode: Number) -> bool:
    """The combinations of ComfStand, CAT and ComfMod that give an output IDF (as in accim 0.x; for the comfort
    standards defined by their data, built in or registered, those of their categories and comfort modes)."""
    from accim.sim.standards import definition_of

    definition = definition_of(comfort_standard)
    if definition is not None:
        return category in definition.standard.categories and comfort_mode in definition.standard.comfort_modes
    if comfort_standard in HOOK_COMFORT_STANDARDS:
        # INT Sun2026 SET (24), whose setpoints a hook sets: its categories and comfort modes (since 2026-12-10)
        standard = COMFORT_STANDARDS[comfort_standard]
        return category in standard.categories and comfort_mode in standard.comfort_modes
    if comfort_standard in (1, 4, 5, 22):
        # Not category 0, which accim took until its version 1.1.0: no program has a branch for it, and EnergyPlus stops
        if comfort_standard in (1, 22) and category not in (1, 2, 3):
            return False
        if comfort_standard in (4, 5) and category not in (1, 2):
            return False
        if comfort_mode in _STATIC_MODES:
            return False
        return not (comfort_standard == 22 and comfort_mode != 0)
    if comfort_standard in (2, 3, 6, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21) \
            and category not in range(80, 91, 10):
        return False
    if comfort_standard in (7, 8) and category not in range(80, 91, 5):
        return False
    if comfort_standard in (13, 14) and comfort_mode in (0, 1):
        return False
    if comfort_standard not in (13, 14) and comfort_mode in _STATIC_MODES:
        return False
    return not (comfort_standard == 21 and comfort_mode not in (2, 3))


def _ventilation(args: GenerationArguments, comfort_standard, category, comfort_mode) -> Iterator[Combination]:
    for hvac_mode in args.hvac_mode:
        if hvac_mode == 0:
            for tol in args.tolerances():
                yield Combination(comfort_standard, category, comfort_mode, hvac_mode, None, None, None, None, tol)
            continue
        for ventilation_control in args.ventilation_controls(hvac_mode):
            # Natural ventilation (HVACmode 1) only has the ventilation controls 0 and 1
            if hvac_mode == 1 and ventilation_control in _MIXED_MODE_CONTROLS:
                continue
            for ventilation_setpoint_offset in args.ventilation_setpoint_offset:
                for min_outdoor_temp_offset in args.min_outdoor_temp_offset:
                    for max_wind_speed in args.max_wind_speed:
                        for tol in args.tolerances():
                            yield Combination(comfort_standard, category, comfort_mode, hvac_mode,
                                              ventilation_control, ventilation_setpoint_offset,
                                              min_outdoor_temp_offset, max_wind_speed, tol)


def generates_output_idf(comfort_standard: int, category: Number, comfort_mode: Number) -> bool:
    """Whether :class:`accim.sim.accis.AddAccis` makes output IDFs of a comfort standard with a category and a comfort
    mode."""
    return (comfort_standard in COMFORT_STANDARDS and _generates(comfort_standard, category, comfort_mode)
            and has_setpoints(comfort_standard, comfort_mode))


def combinations(args: GenerationArguments, setpoint_type: str = 'temperature') -> Iterator[Combination]:
    """The combinations of the arguments, in the order of the output IDFs.

    The combinations whose comfort standard has no setpoints for the comfort mode are skipped with a warning, and so
    are those of comfort mode 2 of comfort standard 24 ('SET neutral +/- offset') without ``set_offset``.
    """
    if setpoint_type == 'pmv':
        yield Combination(None, None, None, 0, None, None, None, None, None)
        return
    skipped = []
    without_offset = []
    for comfort_standard in args.comfort_standard:
        if comfort_standard == 0:
            yield from _ventilation(args, 0, None, None)
            continue
        if comfort_standard not in COMFORT_STANDARDS:
            continue
        for category in args.category:
            for comfort_mode in args.comfort_mode:
                if not _generates(comfort_standard, category, comfort_mode):
                    continue
                if not has_setpoints(comfort_standard, comfort_mode):
                    skipped.append((comfort_standard, comfort_mode))
                    continue
                if comfort_mode == _SET_OFFSET_COMFORT_MODES.get(comfort_standard) and args.set_offset is None:
                    without_offset.append((comfort_standard, comfort_mode))
                    continue
                yield from _ventilation(args, comfort_standard, category, comfort_mode)
    if skipped:
        warnings.warn(f'The combinations of (ComfStand, ComfMod) {sorted(set(skipped))} have no setpoints, so no '
                      f'output IDF has been generated for them.', UserWarning, stacklevel=find_stack_level())
    if without_offset:
        warnings.warn(f'The combinations of (ComfStand, ComfMod) {sorted(set(without_offset))} need set_offset, the '
                      f'offset of their setpoints from the neutral SET (K), so no output IDF has been generated for '
                      f'them.', UserWarning, stacklevel=find_stack_level())


def valid_values(comfort_standard: int):
    """The categories and the comfort modes of a comfort standard that give output IDFs.

    :param comfort_standard: The number of the comfort standard.
    :return: The list of its categories and that of its comfort modes.
    """
    standard = COMFORT_STANDARDS[comfort_standard]
    categories = sorted(set(standard.categories) | {1, 2, 3, 80, 85, 90})
    comfort_modes = sorted(set(standard.comfort_modes) | {0, 1, 2, 3} | set(_STATIC_MODES))
    pairs = [(category, comfort_mode) for category in categories for comfort_mode in comfort_modes
             if generates_output_idf(comfort_standard, category, comfort_mode)]
    return sorted({category for category, _ in pairs}), sorted({comfort_mode for _, comfort_mode in pairs})


def _needs_set_offset(args: GenerationArguments, comfort_standard: int) -> bool:
    """Whether a comfort standard gives no output IDF because its comfort mode needs ``set_offset``, although its
    category and comfort mode are valid: :func:`combinations` has already told it with a warning."""
    comfort_mode = _SET_OFFSET_COMFORT_MODES.get(comfort_standard)
    return (args.set_offset is None and comfort_mode in args.comfort_mode
            and any(generates_output_idf(comfort_standard, category, comfort_mode) for category in args.category))


def _why_no_ventilation(args: GenerationArguments) -> str:
    """Why the arguments of the HVAC mode, the ventilation and the tolerance give no combination, whatever the comfort
    standard; '' if they give some."""
    if any(True for _ in _ventilation(args, 0, None, None)):
        return ''
    if not list(args.tolerances()):
        return (f'setpoint_tolerance_start={args.setpoint_tolerance_start}, setpoint_tolerance_end='
                f'{args.setpoint_tolerance_end} and setpoint_tolerance_step={args.setpoint_tolerance_step} give no '
                f'tolerance of the setpoints: the start must not be above the end')
    empty = [name for name in ('hvac_mode', 'ventilation_control', 'ventilation_setpoint_offset',
                               'min_outdoor_temp_offset', 'max_wind_speed') if getattr(args, name) == []]
    if 'hvac_mode' in empty or (empty and all(mode != 0 for mode in args.hvac_mode)):
        return f'{", ".join(empty)} {"is an empty list" if len(empty) == 1 else "are empty lists"}'
    return (f'hvac_mode={list(args.hvac_mode)} has natural ventilation only (HVAC mode 1), whose ventilation controls '
            f'are 0 and 1, and ventilation_control={list(args.ventilation_control)}')


def _values_of_none(args: GenerationArguments) -> List[str]:
    """What to say of the categories, the comfort modes and the ventilation controls given that no comfort standard (or
    HVAC mode) given has, while other values of the same list give output IDFs: nothing else says that they are left out
    (since 2027-01-01).

    Those that only some of the comfort standards have are not told: each one takes its own values of the lists, as in
    most of the calls with several comfort standards (``comfort_standard=[1, 2], category=[2, 80]``), and AddAccis
    prints the names of the output IDFs."""
    own = {number: valid_values(number) for number in dict.fromkeys(args.comfort_standard)
           if number != 0 and number in COMFORT_STANDARDS}
    # (_generates, and not the valid values: the comfort modes that it takes and that have no setpoints are told by
    # combinations)
    categories = {category for number, (_, modes) in own.items() for category in args.category
                  if any(_generates(number, category, mode) for mode in modes)}
    comfort_modes = {mode for number, (valid, _) in own.items() for mode in args.comfort_mode
                     if any(_generates(number, category, mode) for category in valid)}
    messages = []
    for name, values, known, position, label in (
            ('category', args.category, categories, 0, 'categories'),
            ('comfort_mode', args.comfort_mode, comfort_modes, 1, 'comfort modes')):
        left_out = [value for value in values if value not in known]
        if known and left_out:
            standards = '; '.join(f'comfort standard {COMFORT_STANDARDS[number].title} has the {label} '
                                  f'{valid[position]}' for number, valid in own.items())
            messages.append(f'{name}={left_out}: {standards}')
    if 1 in args.hvac_mode and 2 not in args.hvac_mode:
        controls = args.ventilation_controls(1)
        left_out = [control for control in controls if control in _MIXED_MODE_CONTROLS]
        if 0 < len(left_out) < len(controls):
            messages.append(f'ventilation_control={left_out}: natural ventilation (HVAC mode 1) has the ventilation '
                            f'controls 0 and 1')
    return messages


def check_combinations(args: GenerationArguments, combos, setpoint_type: str = 'temperature') -> None:
    """Check that the arguments give output IDFs.

    The categories and the comfort modes given are tried with each comfort standard, and each one takes those that
    it has, so a comfort standard may be left without any. That is told with a warning if other comfort standards
    give output IDFs, and with an error, which says why, if no output IDF would be generated at all: a number that
    is not that of a comfort standard, categories or comfort modes that the comfort standard does not have, or
    arguments of the HVAC mode, the ventilation or the tolerance of the setpoints that give no combination. Comfort
    mode 2 of comfort standard 24 without ``set_offset`` is not an error: :func:`combinations` tells it with a warning.
    An HVAC mode without output IDFs is told with a warning too, if others have them (natural ventilation with
    ``ventilation_control=[4]``, for instance; since 2026-12-31), and so is a category, a comfort mode or a ventilation
    control of a list that none of the comfort standards (or HVAC modes) given has, such as the category 0 (since
    2027-01-01).

    :param args: The arguments.
    :param combos: Their combinations (:func:`combinations`).
    :param setpoint_type: 'pmv' for the setpoints based on the PMV, which have no comfort standard.
    :raises ValueError: If the arguments give no output IDF, or some with an HVAC mode or a ventilation control that
        do not exist (those of the zones with their own arguments are looked at with the rest of them,
        :func:`zone_arguments_errors`).
    """
    if setpoint_type == 'pmv':
        return
    unknown_modes = [mode for mode in args.hvac_mode if mode not in DEFAULT_VENTILATION_CONTROLS]
    if unknown_modes:
        raise ValueError(f'hvac_mode {unknown_modes} is not valid (valid: {list(DEFAULT_VENTILATION_CONTROLS)}).')
    combos = list(combos)
    controls = {combination.ventilation_control for combination in combos} - {None}
    unknown_controls = sorted(controls - set(VENTILATION_CONTROLS), key=str)
    if unknown_controls:
        raise ValueError(f'ventilation_control {unknown_controls} is not valid (valid: {list(VENTILATION_CONTROLS)}).')
    generated = {combination.comfort_standard for combination in combos}
    given = f'category={list(args.category)} and comfort_mode={list(args.comfort_mode)}'
    ventilation = _why_no_ventilation(args)
    unknown, told, details = [], [], []
    for number in dict.fromkeys(args.comfort_standard):
        if number in generated:
            continue
        if number not in COMFORT_STANDARDS:
            unknown.append(number)
        elif ventilation:
            continue
        elif _needs_set_offset(args, number):
            # combinations has told it with a warning
            told.append(f'comfort standard {COMFORT_STANDARDS[number].title} needs set_offset with comfort mode '
                        f'{_SET_OFFSET_COMFORT_MODES[number]}')
        else:
            categories, comfort_modes = valid_values(number) if number != 0 else ([], [])
            details.append(f'comfort standard {COMFORT_STANDARDS[number].title} has the categories {categories} and '
                           f'the comfort modes {comfort_modes}, and {given}')
    if unknown:
        details.insert(0, f'{unknown} {"is not the number of a comfort standard" if len(unknown) == 1 else "are not numbers of comfort standards"} '
                          f'(they are {sorted(COMFORT_STANDARDS)}; those defined by their data are loaded with '
                          f'accim.sim.standards.load_comfort_standards)')
    if ventilation:
        details.insert(0, ventilation)
    if not list(args.comfort_standard):
        details.insert(0, 'comfort_standard is an empty list')
    if not combos and (details or not told):
        raise ValueError(f'No output IDF can be generated with comfort_standard={list(args.comfort_standard)}: '
                         f'{"; ".join(details + told)}.')
    if not combos:
        # Only the comfort modes that need set_offset: combinations has told it with a warning, as before
        return
    if details:
        warnings.warn(f'No output IDF is generated for some of comfort_standard={list(args.comfort_standard)}: '
                      f'{"; ".join(details)}.', UserWarning, stacklevel=find_stack_level())
    left_out = [why for why in (_why_no_ventilation(replace(args, hvac_mode=[mode]))
                                for mode in dict.fromkeys(args.hvac_mode)) if why]
    if left_out:
        warnings.warn(f'No output IDF is generated for some of hvac_mode={list(args.hvac_mode)}: '
                      f'{"; ".join(left_out)}.', UserWarning, stacklevel=find_stack_level())
    for message in _values_of_none(args):
        warnings.warn(f'No output IDF is generated with {message}.', UserWarning, stacklevel=find_stack_level())


def _x(value) -> str:
    return 'X' if value is None else str(value)


def output_name(stem: str, combination: Combination, name_suffix: str = '') -> str:
    """The name of the output IDF of a combination, from the name of the input IDF without '.idf'."""
    suffix = '[NS_X' if name_suffix == '' else f'[NS_{name_suffix}'
    if combination.is_pmv:
        return f'{stem}[CS_PMV[CA_X[CM_X[HM_0[VC_X[VO_X[MT_X[MW_X[AT_X{suffix}.idf'
    c = combination
    return (f'{stem}[CS_{COMFORT_STANDARDS[c.comfort_standard].label}[CA_{_x(c.category)}[CM_{_x(c.comfort_mode)}'
            f'[HM_{c.hvac_mode}[VC_{_x(c.ventilation_control)}[VO_{_x(c.ventilation_setpoint_offset)}'
            f'[MT_{_x(c.min_outdoor_temp_offset)}[MW_{_x(c.max_wind_speed)}'
            f'[AT_{round(c.setpoint_tolerance, 2)}{suffix}.idf')


def zone_input_arguments(args: GenerationArguments, combination: Combination,
                         zone_arguments: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The arguments of a zone in the output IDF of a combination, as those of
    :func:`accim.sim.accis.modify_accis`.

    The arguments of the combination, or those of the zone in ``zone_arguments``. With ESP CTE (ComfStand 0), the
    category is 1 and the comfort mode 0; with HVACmode 0, the ventilation arguments are those of no ventilation.
    The ventilation arguments that the combination does not have (HVACmode 0) and the zone needs (HVACmode 1 or 2
    in ``zone_arguments``) are the first values of those of AddAccis. If neither the call nor the zone gives the
    ventilation control, it is the default of the HVAC mode of the zone, which can be other than that of the
    combination.
    """
    a = args
    c = combination
    arguments = dict(
        comfort_standard=c.comfort_standard, category=c.category, comfort_mode=c.comfort_mode,
        hvac_mode=c.hvac_mode, ventilation_control=c.ventilation_control,
        ventilation_setpoint_offset=c.ventilation_setpoint_offset,
        min_outdoor_temp_offset=c.min_outdoor_temp_offset, max_wind_speed=c.max_wind_speed,
        setpoint_tolerance=c.setpoint_tolerance, cooling_season_start=a.cooling_season_start,
        cooling_season_end=a.cooling_season_end, category_cooling_offset=a.category_cooling_offset,
        category_heating_offset=a.category_heating_offset, setpoint_accuracy=a.setpoint_accuracy,
        custom_slope=a.custom_slope, custom_intercept=a.custom_intercept, custom_cooling_offset=a.custom_cooling_offset,
        custom_heating_offset=a.custom_heating_offset, custom_cooling_upper_limit=a.custom_cooling_upper_limit,
        custom_cooling_lower_limit=a.custom_cooling_lower_limit,
        custom_heating_upper_limit=a.custom_heating_upper_limit,
        custom_heating_lower_limit=a.custom_heating_lower_limit,
        custom_outdoor_metric=a.custom_outdoor_metric, custom_alpha=a.custom_alpha, custom_days=a.custom_days,
        heating_setpoint_minimum=a.heating_setpoint_minimum, cooling_setpoint_maximum=a.cooling_setpoint_maximum,
        static_heating_setpoint=a.static_heating_setpoint, static_cooling_setpoint=a.static_cooling_setpoint,
        drift_mode=a.drift_mode, max_drift_rate=a.max_drift_rate, alpha_indoor=a.alpha_indoor,
        delta_cool=a.delta_cool, delta_heat=a.delta_heat, initial_T_rm_in=a.initial_T_rm_in,
        mixed_mode_control=a.mixed_mode_control, hvac_off_with_windows_open=a.hvac_off_with_windows_open,
        opening_factor_max_temp_diff=a.opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=a.opening_factor_min_temp_diff, min_opening_factor=a.min_opening_factor,
    )
    arguments.update(zone_arguments or {})
    if arguments['comfort_standard'] == 0:
        arguments.update(category=1, comfort_mode=0)
    if arguments['hvac_mode'] == 0:
        arguments.update(NO_VENTILATION)
    else:
        if (zone_arguments or {}).get('ventilation_control') is None and (
                args.ventilation_control is None or arguments['ventilation_control'] is None):
            arguments['ventilation_control'] = args.ventilation_controls(arguments['hvac_mode'])[0]
        for name in NO_VENTILATION:
            if arguments[name] is None:
                arguments[name] = getattr(args, name)[0]
    return arguments


def zone_arguments_errors(arguments: Mapping[str, Any], mixed_mode: bool) -> List[str]:
    """The reasons why the arguments of a zone (see :func:`zone_input_arguments`) give no setpoints (empty if they
    are valid)."""
    errors = []
    comfort_standard = arguments['comfort_standard']
    category, comfort_mode = arguments['category'], arguments['comfort_mode']
    if comfort_standard not in COMFORT_STANDARDS:
        errors.append(f'comfort_standard {comfort_standard!r} is not a comfort standard '
                      f'(valid: {list(COMFORT_STANDARDS)})')
    elif comfort_standard != 0:
        categories = COMFORT_STANDARDS[comfort_standard].categories
        if categories and category not in categories:
            errors.append(f'category {category!r} is not a category of comfort_standard {comfort_standard} '
                          f'(valid: {list(categories)})')
        if comfort_standard in HOOK_COMFORT_STANDARDS:
            # INT Sun2026 SET (24): the comfort modes of its hook (its EMS code does not depend on them)
            comfort_modes = COMFORT_STANDARDS[comfort_standard].comfort_modes
            if comfort_mode not in comfort_modes:
                errors.append(f'comfort_mode {comfort_mode!r} is not a comfort mode of comfort_standard '
                              f'{comfort_standard} (valid: {list(comfort_modes)})')
        elif not has_setpoints(comfort_standard, comfort_mode):
            errors.append(f'comfort_standard {comfort_standard} has no setpoints with comfort_mode {comfort_mode!r}')
    hvac_mode = arguments['hvac_mode']
    if hvac_mode not in (0, 1, 2) or (hvac_mode != 0 and not mixed_mode):
        valid = [0, 1, 2] if mixed_mode else [0]
        errors.append(f'hvac_mode {hvac_mode!r} is not valid with this script type (valid: {valid})')
    elif arguments['ventilation_control'] not in ((0, 1) if hvac_mode == 1 else VENTILATION_CONTROLS):
        errors.append(f"ventilation_control {arguments['ventilation_control']!r} is not valid with "
                      f"hvac_mode {hvac_mode}")
    return errors


def check_static_setpoints_of_zones(args: GenerationArguments, combos,
                                    zone_arguments: Optional[Mapping[str, Mapping[str, Any]]] = None) -> None:
    """Check that the static setpoints of the zones do not cross in their thermostats in any output IDF, with the
    tolerance of the setpoints (:func:`accim.sim.ems.static_setpoints.check_thermostat_setpoints`, since 2027-01-01).

    :param args: The arguments of the output IDFs.
    :param combos: Their combinations (:func:`combinations`).
    :param zone_arguments: The arguments of some zones, as those of :func:`set_combination`.
    :raises ValueError: If they cross.
    """
    for zone, own in {'': {}, **(zone_arguments or {})}.items():
        for combination in combos:
            arguments = zone_input_arguments(args, combination, own)
            if has_static_setpoints(arguments['comfort_standard']):
                check_thermostat_setpoints(input_values(arguments), zone)


def hook_zone_arguments_errors(combination: Combination, zone_arguments: Mapping[str, Any]) -> List[str]:
    """The reasons why the arguments of a zone of ``zone_arguments`` cannot be those of the zone in the output IDF of a
    combination because of a comfort standard whose setpoints a hook sets (24, INT Sun2026 SET:
    :data:`accim.sim.standards.HOOK_COMFORT_STANDARDS`); empty if they can.

    The hook sets the setpoints of all the zones of the model, with one category and one comfort mode: in the output
    IDFs of such a comfort standard, a zone cannot have another comfort standard, category or comfort mode (the other
    arguments of the zones can be given: the tolerance and the limits of the setpoints, the HVAC mode...), and in the
    other output IDFs a zone cannot have that comfort standard.

    :param combination: The combination of the output IDF.
    :param zone_arguments: The arguments of the zone in ``zone_arguments`` (not those of the combination).
    """
    if combination.is_pmv:
        return []
    number = combination.comfort_standard
    if number in HOOK_COMFORT_STANDARDS:
        different = [name for name in _HOOK_ZONE_ARGUMENTS
                     if name in zone_arguments and zone_arguments[name] != getattr(combination, name)]
        if not different:
            return []
        return [f'the hook of comfort standard {number} ({COMFORT_STANDARDS[number].title}) sets the setpoints of all '
                f'the zones of the model, with one category and one comfort mode: the zone cannot have another '
                f'{", ".join(different)} in the output IDFs of that comfort standard']
    own = zone_arguments.get('comfort_standard')
    if own in HOOK_COMFORT_STANDARDS:
        return [f'comfort standard {own} ({COMFORT_STANDARDS[own].title}) cannot be that of some zones only: its hook '
                f'sets the setpoints of all the zones of the model (give it in comfort_standard)']
    return []


def hook_setpoints_arguments(args: GenerationArguments, combination: Combination) -> Optional[Dict[str, Any]]:
    """The arguments of the function that prepares the model of the output IDF of a combination whose setpoints a hook
    sets (:data:`accim.sim.standards.HOOK_COMFORT_STANDARDS`): those of
    :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` for comfort standard 24, INT Sun2026 SET, always with the
    fallback of the EMS, with which the output IDF also runs with the EMS backend; None for the other combinations.

    The comfort mode and the category are those of the combination; ``tsv_limit``, ``ems_relaxation`` and ``ems_slope``,
    those of the output IDFs; and ``set_offset``, that of the output IDFs with comfort mode 2 ('SET neutral +/-
    offset') only, since comfort mode 1 does not take it. The other arguments of the hook have their defaults (the
    mean radiant temperature of each zone, the bisection to 0.05 K within 10 to 40 °C...).
    """
    number = combination.comfort_standard
    if combination.is_pmv or number not in HOOK_COMFORT_STANDARDS:
        return None
    with_offset = combination.comfort_mode == _SET_OFFSET_COMFORT_MODES.get(number)
    return dict(comfort_mode=combination.comfort_mode, category=combination.category, tsv_limit=args.tsv_limit,
                set_offset=args.set_offset if with_offset else None, ems_fallback=True,
                ems_relaxation=args.ems_relaxation, ems_slope=args.ems_slope)


def set_combination(idf, args: GenerationArguments, combination: Combination,
                    zone_arguments: Optional[Mapping[str, Mapping[str, Any]]] = None) -> None:
    """Set the arguments of the output IDF of a combination in the programs SetInputData_<zone> of a model.

    :param idf: The model, with the EMS programs of the ACCIS.
    :param args: The arguments of the output IDFs.
    :param combination: The combination of the output IDF.
    :param zone_arguments: The arguments of some zones, which are the same in all the output IDFs,
        ``{zone name in the EMS objects: {argument: value}}`` (see :func:`zone_input_arguments`).
    """
    # The models in mixed mode have the program SetVST, and the inputs of the venting opening factor. The inputs of
    # the outdoor metric of the custom model are always written: set_comfort_standard_code removes them, and keeps the
    # EMS code of the outdoor metric only if a zone of the custom model has a metric other than 'pmot'
    mixed_mode = idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None
    for zone, program in input_programs(idf).items():
        if combination.is_pmv:
            # The Fanger thermostats control the zones: the inputs keep their default values, except HVACmode
            arguments = dict(hvac_mode=0, opening_factor_max_temp_diff=args.opening_factor_max_temp_diff,
                             opening_factor_min_temp_diff=args.opening_factor_min_temp_diff,
                             min_opening_factor=args.min_opening_factor)
        else:
            arguments = zone_input_arguments(args, combination, (zone_arguments or {}).get(zone))
        set_program_lines(program, input_lines(input_values(arguments), mixed_mode, outdoor_metric=True))


class OutputIdfs(Mapping):
    """The output IDFs by file name. Each one is read (as an IDF object of eppy) the first time it is used.

    :param paths: The path of each output IDF, by file name.
    :param idf_class: The class of the IDF objects (eppy's IDF or a subclass, with the IDD already set).
    """

    def __init__(self, paths: Dict[str, str], idf_class):
        self.paths = dict(paths)
        self._idf_class = idf_class
        self._idfs: Dict[str, object] = {}

    def __getitem__(self, name: str):
        if name not in self._idfs:
            self._idfs[name] = self._idf_class(self.paths[name])
        return self._idfs[name]

    def __iter__(self):
        return iter(self.paths)

    def __len__(self) -> int:
        return len(self.paths)

    def __repr__(self) -> str:
        return f'OutputIdfs({self.paths!r})'
