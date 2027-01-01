# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The running mean outdoor temperature of CEN 15251 in the versions of EnergyPlus before 9.6.

The setpoints of INT EN16798 (comfort standard 1), of JPN Rijal and JPN Aqilah 2025 (3 and 23, without the weather file
of the simulation) and of the custom model with the outdoor metric 'rmot' follow the running mean outdoor temperature
that EnergyPlus calculates for the adaptive comfort model of CEN 15251 of the People objects (the sensor ``RMOT`` of the
ACCIS). EnergyPlus 9.6 and later calculate it as CEN 15251 and EN 16798-1 say (formula B.1, with α = 0.8). In the
versions before it the two weights are the other way round, so their running mean is nearly the mean temperature of the
previous day:

- 9.5 and before: ``RMOT = 0.2*RMOT of the previous day + 0.8*mean of the previous day``;
- 9.6 and later: ``RMOT = 0.8*RMOT of the previous day + 0.2*mean of the previous day``.

It is in the source code of EnergyPlus (``CalcThermalComfortCEN15251`` of ``ThermalComfort.cc``, read on 2027-01-01 in
those of 8.3, 8.6, 8.9, 9.0 to 9.6 and 22.1), and the values of 9.4 and 9.6 follow each formula to the third decimal.
The first day of the run period is nearly the same in all of them (9.5 and before read the seven days before it one day
and one hour off). The running mean of ASHRAE 55 (``PMOT``) and the outdoor metrics that the EMS of accim calculates
(:mod:`accim.sim.ems.outdoor_metric`) are right with all the versions.

In a year of the sample model of two zones with EN 16798-1 (category II) and EnergyPlus 9.4, the comfort temperature is
0.4 K from that of the standard on average, in Seville and in London, and 1.7 K at most (more than 1 K in 20 and 32
days). The electricity changes less: in Seville, 8,688 kWh instead of 8,706 in full air-conditioning and 5,762 instead
of 5,734 in mixed mode; in London, 5,700 instead of 5,705 and 2,913 instead of 2,962.

accim does not correct it, but it says it: with a warning in :class:`accim.sim.accis.AddAccis`,
:func:`accim.sim.accis.modify_accis` and the studies of the parametric module (:func:`warn_running_mean`), and with a
note in check 4 of :func:`accim.utils.verification.verify_accim_simulation`, whose mismatches show it.
"""

import warnings
from typing import Any, Iterable, List, Mapping, Optional

from accim._stack_level import find_stack_level

__all__ = [
    'FIRST_RIGHT_VERSION',
    'has_wrong_running_mean',
    'reads_running_mean',
    'running_mean_note',
    'warn_running_mean',
    'warn_running_mean_of_model',
    'warn_running_mean_of_study',
    'zones_with_running_mean',
]

#: The first version of EnergyPlus whose running mean of CEN 15251 is that of the standard
FIRST_RIGHT_VERSION = (9, 6)
#: The comfort standard with the running mean of CEN 15251 in all the models
_EN16798 = 1
_CUSTOM_MODEL = 99


def _numbers(version: Any) -> Optional[tuple]:
    """The first two numbers of a version ('9.4', (9, 4, 0)...), or None if they are not known."""
    parts = version.split('.') if isinstance(version, str) else version
    try:
        numbers = tuple(int(part) for part in tuple(parts)[:2])
    except (TypeError, ValueError):
        return None
    return numbers if len(numbers) == 2 else None


def has_wrong_running_mean(version: Any) -> bool:
    """Whether the running mean outdoor temperature of CEN 15251 of a version of EnergyPlus has its weights the other
    way round (9.5 and before).

    :param version: The version: '9.4', or that of the IDD of a model (``idf.idd_version``). False if it is not known.
    """
    numbers = _numbers(version)
    return numbers is not None and numbers < FIRST_RIGHT_VERSION


def reads_running_mean(comfort_standard: Any, comfort_mode: Any = None, outdoor_metric: Any = 'pmot',
                       weather_file: bool = False) -> bool:
    """Whether the setpoints of a comfort standard follow the running mean of CEN 15251 of EnergyPlus (``RMOT``).

    :param comfort_standard: Its number.
    :param comfort_mode: The comfort mode. Those of the comfort mode 0 are static, and follow no outdoor temperature.
    :param outdoor_metric: The outdoor metric of the custom model (its name, or the input ``CustAST_metric``), which
        only the custom model uses.
    :param weather_file: Whether the model has the values of the weather file of the simulation (``epw``), with which
        the EMS calculates the running mean of JPN Rijal and JPN Aqilah 2025.
    """
    from accim.sim.ems.outdoor_metric import OUTDOOR_METRICS
    from accim.sim.ems.standard_lines import WEATHER_FILE_METRICS
    from accim.sim.standards import comfort_standard_definition

    try:
        number = int(comfort_standard)
        if comfort_mode is not None and float(comfort_mode) == 0:
            return False
    except (TypeError, ValueError):
        return False
    if number == _EN16798:
        return True
    if number in WEATHER_FILE_METRICS:
        return not weather_file
    if number == _CUSTOM_MODEL:
        return OUTDOOR_METRICS.get(outdoor_metric, outdoor_metric) == OUTDOOR_METRICS['rmot']
    # The comfort standards defined by their data
    definition = comfort_standard_definition(number)
    return definition is not None and 'rmot' in (
        definition.outdoor_metric, *(regime.outdoor_metric for regime in definition.regimes))


def zones_with_running_mean(idf) -> List[str]:
    """The zones of the ACCIS of a model whose setpoints follow the running mean of CEN 15251 of EnergyPlus
    (:func:`reads_running_mean`, or a regime of their custom model with the outdoor metric 'rmot').

    :param idf: The model (eppy).
    """
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.outdoor_metric import OUTDOOR_METRICS, begins_with_weather_file, zone_regime_metrics

    weather_file = begins_with_weather_file(idf)
    regimes = {zone.upper() for zone, metrics in zone_regime_metrics(idf).items()
               if any(metric[0] == OUTDOOR_METRICS['rmot'] for metric in metrics.values())}
    found = []
    for zone, program in input_programs(idf).items():
        inputs = read_inputs(program)
        if zone.upper() in regimes or reads_running_mean(inputs.get('ComfStand'), inputs.get('ComfMod'),
                                                         inputs.get('CustAST_metric', 0), weather_file):
            found.append(zone)
    return found


def running_mean_note(version: Any) -> str:
    """What the running mean of CEN 15251 is in a version of EnergyPlus before 9.6, for the messages."""
    return (f'EnergyPlus {".".join(str(number) for number in _numbers(version))} does not calculate the running mean '
            f'outdoor temperature of CEN 15251 (RMOT) as the standard says: the mean temperature of the previous day '
            f'has the weight 0.8 and the running mean 0.2, and not 0.2 and 0.8 (corrected in EnergyPlus 9.6)')


def warn_running_mean(version: Any, whose: str) -> None:
    """Warn that some setpoints follow the running mean of CEN 15251 of a version of EnergyPlus before 9.6. Nothing with
    the later ones (:func:`has_wrong_running_mean`).

    :param version: The version of EnergyPlus of the model.
    :param whose: Whose setpoints they are, for the message.
    """
    if has_wrong_running_mean(version):
        warnings.warn(f'{running_mean_note(version)}. The setpoints of {whose} follow it, so they change from one day '
                      f'to the next more than those of the comfort standard. Update the model to EnergyPlus 9.6 or '
                      f'later (accim.utils.update_idf_version); or use the custom model with the coefficients of the '
                      f"comfort standard, custom_outdoor_metric='rmot_alpha' and the weather file of the simulation "
                      f'(epw), whose running mean the EMS calculates.', UserWarning, stacklevel=find_stack_level())


def warn_running_mean_of_model(idf) -> None:
    """:func:`warn_running_mean` with the zones of a model whose setpoints follow it
    (:func:`zones_with_running_mean`)."""
    if has_wrong_running_mean(getattr(idf, 'idd_version', None)):
        zones = zones_with_running_mean(idf)
        if zones:
            warn_running_mean(idf.idd_version, f'the zones {zones[:6]}{"..." if len(zones) > 6 else ""}')


def warn_running_mean_of_study(models: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """:func:`warn_running_mean` with the models of a study of the parametric module of EnergyPlus 9.5 or before, if a
    zone of them, or an option of the parameters ``comfort_standard`` and ``custom_outdoor_metric``, follows it.

    :param models: The models of the study (eppy).
    :param parameters: The parameters of the study, with their options.
    """
    from accim.sim.ems.outdoor_metric import begins_with_weather_file

    def options(name):
        values = parameters.get(name)
        return values if isinstance(values, (list, set, range)) else []

    for model in models:
        version = getattr(model, 'idd_version', None)
        if not has_wrong_running_mean(version):
            continue
        weather_file = begins_with_weather_file(model)
        if (zones_with_running_mean(model)
                or any(reads_running_mean(number, weather_file=weather_file) for number in options('comfort_standard'))
                or any(reads_running_mean(_CUSTOM_MODEL, outdoor_metric=metric)
                       for metric in options('custom_outdoor_metric'))):
            warn_running_mean(version, 'some simulations of the study')
            return
