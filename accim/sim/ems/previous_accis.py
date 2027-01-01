# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The ACCIS that a model already has when accim adds it again (since 2026-12-26).

:class:`accim.sim.accis.AddAccis` can get one of its own output IDFs (once renamed: it leaves out those with a '[' in
their names), and :func:`accim.sim.accis.add_accis_to_idf` can be called twice on a model. The EMS programs that the
model has are not written again (:func:`accim.sim.ems.programs.add_programs` only adds those that it lacks), so:

- ``AddAccis`` writes the arguments of its call in the programs ``SetInputData_<zone>``, in full. The options that a
  call can add have programs of their own, or lines of their own in those of accim, which stayed there without their
  inputs if the new call did not give them: with ``mixed_mode_control``,
  ``hvac_off_with_windows_open`` or the limiter of the drift of the setpoints, EnergyPlus stopped ("EMS variable not
  initialized"), and the hours below some temperatures and the long-term discomfort were counted although the call did
  not ask for them (and were an error if it did). The programs of the outdoor metric kept the values of the weather
  file of the earlier call if the new one gave none: with 'te_ref_nl' and the weather file of another place, the
  cooling setpoints of a week of July differed by up to 1.3 K. :func:`remove_options` takes the options of the earlier
  call away first, so that the output IDFs are those that ``AddAccis`` writes from the model without the ACCIS.
- ``add_accis_to_idf`` has no arguments of the ACCIS: the model keeps those that it has, and its options, which
  :func:`accim.sim.accis.modify_accis` changes.
- In mixed mode with the existing HVAC systems, the equipment of a zone may have changed since then: a zone with
  radiators that gets a backup ideal loads air system in the new call can be cooled, and its windows have other
  conditions (:func:`accim.sim.hvac.existing.zones_without_cooling`). :func:`accim.sim.ems.programs.add_programs` writes
  its programs again, unless one of them is not that of accim (since 2026-12-29).
- Both need the programs that the model has to be those of the script type of the call. They are not with full
  air-conditioning and mixed mode ('vrf_ac' or 'ex_ac' and 'vrf_mm' or 'ex_mm': other programs ApplyAST_<zone> and
  RunACCIS_<zone>, and other windows, whose controls the mixed mode replaces), nor in mixed mode with the VRF systems
  of accim and with the existing HVAC systems ('vrf_mm' and 'ex_mm', whose programs read whether the zone is heated or
  cooled from the coils and from the load to its setpoints). EnergyPlus ran those models without a word, with other
  results (in three days of May of the sample model in Seville, 'vrf_mm' on an output IDF of 'vrf_ac' gave other
  values in 49 of its 110 outputs), so :func:`check_previous_accis` refuses them. 'vrf_ac' and 'ex_ac' have the same
  programs.
- The setpoints of a hook of the backend of the Python API (the SET, comfort standard 24 too, or the ATHB) replace
  those of the comfort standard, and their objects cannot be taken away: ``AddAccis`` refuses a model with them.
- The models of earlier versions of accim have other programs: refused too. Those of accim 0.x have one program
  SetInputData for all the zones; those of accim 1.0.0 and 1.1.0 have the names of those of this version, but halve
  the floor area and the air volume of the zones (``SetGeoVar<zone>``) and choose the ventilation setpoint of a comfort
  standard with another outdoor metric, and those of 1.0.0 do not give the setpoints on the design days (with an output
  IDF of 1.0.0, the heating of the VRF systems was sized for 0 W, without a word, until 2026-12-26).

``AddAccis`` leaves out the IDFs that it cannot take with a warning that has the reason, as it does with the models
that have the setpoints based on the PMV; ``add_accis_to_idf`` raises the ValueError.
"""

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

__all__ = [
    'AIR_CONDITIONED',
    'EARLIER_VERSION',
    'MIXED_MODE_EXISTING_HVAC',
    'MIXED_MODE_VRF',
    'accis_kind',
    'check_previous_accis',
    'remove_options',
]

#: The kinds of ACCIS that a model can have (:func:`accis_kind`), as the messages name them
AIR_CONDITIONED = 'full air-conditioning'
MIXED_MODE_VRF = 'mixed mode with the VRF systems of accim'
MIXED_MODE_EXISTING_HVAC = 'mixed mode with the existing HVAC systems'
EARLIER_VERSION = 'an earlier version of accim'
#: The script types whose EMS programs are those of each kind
SCRIPT_TYPES: Dict[str, Tuple[str, ...]] = {
    AIR_CONDITIONED: ('vrf_ac', 'ex_ac'),
    MIXED_MODE_VRF: ('vrf_mm',),
    MIXED_MODE_EXISTING_HVAC: ('ex_mm',),
}
#: What the programs of mixed mode read with the existing HVAC systems, instead of the coils of the VRF systems
_LOAD_SENSOR = '_LOADTOSETPOINT'


def _halves_the_zones(program) -> bool:
    """True if a program SetGeoVar<zone> gives half the floor area and air volume of its zone, as those of accim 1.0.0
    and 1.1.0 (``set ZoneFloorArea_<zone> = ZFA_<zone>/2``)."""
    return any(re.search(r'/\s*2\s*$', str(line)) for line in program.fieldvalues[2:])


def accis_kind(idf) -> Optional[str]:
    """The kind of ACCIS that a model has: :data:`AIR_CONDITIONED`, :data:`MIXED_MODE_VRF`,
    :data:`MIXED_MODE_EXISTING_HVAC` or :data:`EARLIER_VERSION` (accim 0.x, with one program SetInputData for all the
    zones, or accim 1.0.0 or 1.1.0, whose programs SetGeoVar<zone> halve the zones); None if it has none."""
    from accim.sim.ems.inputs import input_programs

    programs = {str(program.Name).strip().upper(): program
                for program in idf.idfobjects['EnergyManagementSystem:Program']}
    zones = input_programs(idf)
    if not zones:
        return EARLIER_VERSION if 'SETINPUTDATA' in programs else None
    if any(name.startswith('SETGEOVAR') and _halves_the_zones(program) for name, program in programs.items()):
        return EARLIER_VERSION
    if 'SETVST' not in programs:
        return AIR_CONDITIONED
    for zone in zones:
        program = programs.get(f'APPLYAST_{zone}'.upper())
        if program is not None and any(_LOAD_SENSOR in str(line).upper() for line in program.fieldvalues[2:]):
            return MIXED_MODE_EXISTING_HVAC
    return MIXED_MODE_VRF


def check_previous_accis(idf, script_type: str, new_arguments: bool = False) -> Optional[str]:
    """Check that the ACCIS that a model already has, if any, is one that a call can add again (see the module).

    :param idf: The model, before accim changes it.
    :param script_type: That of the call.
    :param new_arguments: True if the call writes the arguments of the ACCIS (:class:`accim.sim.accis.AddAccis`), which
        a model with the setpoints of a hook cannot take.
    :return: The kind of ACCIS that the model has (:func:`accis_kind`).
    :raises ValueError: If the model has the changeover from the cooling to the windows of a development version of
        accim 1.2.0 (that of the ACCIS or that of the setpoints based on the PMV), or the ACCIS of an earlier version of
        accim or of another script type, or, with ``new_arguments``, the setpoints of a hook.
    """
    from accim.sim.ems.hook_setpoints import hook_zones
    from accim.sim.ems.mixed_mode_control import check_no_changeover

    # First, since what the other messages say to do is not possible with it
    check_no_changeover(idf)
    kind = accis_kind(idf)
    if kind is None:
        return None
    if kind == EARLIER_VERSION:
        raise ValueError('The model has the ACCIS of an earlier version of accim (1.1.0 or before), whose EMS programs '
                         'are not those of this version, and would be mixed with them. Add the ACCIS with this version '
                         'of accim to the model without it. A study (accim.parametric_and_optimisation) simulates it '
                         'with the ACCIS that it has if it is made with bypass_add_accis=True.')
    if script_type not in SCRIPT_TYPES[kind]:
        own = ' or '.join(repr(name) for name in SCRIPT_TYPES[kind])
        raise ValueError(f'The model already has the ACCIS of {kind} (script_type {own}), whose EMS programs and '
                         f'windows are not those of script_type={script_type!r}: they would stay in the model, whose '
                         f'results would be neither those of one nor those of the other. Add the ACCIS to the model '
                         f'without it, or give {own}.')
    if new_arguments:
        zones = hook_zones(idf)
        if zones:
            raise ValueError(f'The model has the setpoints of a hook of the backend of the Python API of EnergyPlus '
                             f'(those of the SET, comfort standard 24 too, or of the ATHB) in the zones {zones}, which '
                             f'replace those of the comfort standard of the call and cannot be taken away. Add the '
                             f'ACCIS to the model without it.')
    return kind


def remove_options(idf) -> List[str]:
    """Take away from a model with the ACCIS what the options of an earlier call of
    :class:`accim.sim.accis.AddAccis` added to it (see the module): ``mixed_mode_control``, the automatic opening of the
    windows (``ventilation_control=4``), ``hvac_off_with_windows_open``, the limiter of the drift of the setpoints, the
    hours below some temperatures, the long-term discomfort, the averages of the building, the readings of the HVAC
    systems of the output type 'detailed' and the programs of the outdoor metric, which begin with the values of the
    weather file of that call (``epw``), with their inputs, programs, variables and outputs. The model is then as one of
    ``AddAccis`` without them; the options that the new call gives are written later, as in any other model.

    :return: The arguments of the options taken away.
    """
    from accim.sim.ems.auto_opening import remove_automatic_opening
    from accim.sim.ems.drift_limiter import remove_drift_limiter
    from accim.sim.ems.hvac_off import remove_hvac_off
    from accim.sim.ems.long_term_discomfort import remove_long_term_discomfort
    from accim.sim.ems.mixed_mode_control import remove_mixed_mode_control
    from accim.sim.ems.objects import remove_building_averages
    from accim.sim.ems.outdoor_metric import begins_with_weather_file, has_outdoor_metric_code, set_outdoor_metric_code
    from accim.sim.ems.setpoint_limits import remove_hours_below
    from accim.sim.outputs import remove_hvac_reading_outputs

    def remove_outdoor_metric(idf) -> bool:
        """Remove the programs of the outdoor metric; True if they began with the values of a weather file. The call
        writes them again where its comfort standards and its arguments need them."""
        with_weather_file = begins_with_weather_file(idf)
        if has_outdoor_metric_code(idf):
            set_outdoor_metric_code(idf, False)
        return with_weather_file

    options: Tuple[Tuple[str, Callable[[Any], bool]], ...] = (
        ('mixed_mode_control', remove_mixed_mode_control),
        ('ventilation_control=4', remove_automatic_opening),
        ('hvac_off_with_windows_open', remove_hvac_off),
        ('drift_mode', remove_drift_limiter),
        ('report_hours_below', remove_hours_below),
        ('report_long_term_discomfort', remove_long_term_discomfort),
        ('add_building_averages', remove_building_averages),
        ("output_type='detailed'", remove_hvac_reading_outputs),
        ('epw', remove_outdoor_metric),
    )
    return [argument for argument, remove in options if remove(idf)]
