"""Analysis helpers for ACCIM parametric and optimisation post-processing.

This module centralises floor-area normalization, sensitivity analysis,
and decision-support routines used by the simulation workflows.

Usage
-----
Use `AnalysisMixin` in the main workflow class and call the public methods
after running parametric or optimisation simulations.

Examples
--------
sim.set_building_floor_area(mode='all')
sim.normalize_outputs()
"""

import copy
import os
import glob
import ntpath
import shutil
import re
import warnings
import difflib
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from typing import Any, Dict, Literal, Optional, Sequence, Union
from accim._stack_level import find_stack_level
from accim.parametric_and_optimisation import params_dicts, sampling_plans
from accim.parametric_and_optimisation._pareto import valid_rows
from accim.parametric_and_optimisation.hourly import _AVERAGED_WORDS, _HOURS_WORDS, _unit_match
from accim.parametric_and_optimisation.hourly_plotting import GROUP_MARKERS, _group_colours
from accim.parametric_and_optimisation.patches import _error_text
from accim.parametric_and_optimisation.utils import (
    apply_data_filter, first_column_with, names_in_the_results, only_loaded_results, resolve_subplot_orders,
)
from accim.sim.design_days import warn_mild_design_days

#: The words of the energy columns in the names of the outputs without a unit, and among them those of energy proper
_ENERGY_COLUMN_WORDS = re.compile(r'heating|cooling|energy|electricity|gas|facility')
_ENERGY_WORDS = re.compile(r'energy|electricity|gas(?![a-z])|consumption')
#: Those of what is not energy, although its name has a word of energy proper: a rate (in W), a ratio, a cost, or the
#: mass or the volume of something ('Environmental Impact Electricity CO2 Emissions Mass', 'Cooling Tower Make Up Water
#: Volume')
_NOT_ENERGY_WORDS = re.compile(
    r'(?<![a-z])(?:(?:flow)?rate|ratio|share|fraction|percentage|cost|price)(?![a-z])|efficiency|'
    r'(?<![a-z0-9])emissions(?![a-z])|(?<![a-z])(?:mass|volume)(?=$|_|\s*\()')
#: A unit that is not J, written in the name without square brackets
_OTHER_UNITS = re.compile(r'[kmgt]wh|(?<![a-z])(?:wh|[kmgt]j|btu)(?![a-z])|%')
#: The resources of the meters of EnergyPlus (9.1 to 26.2), in lower case. Those of energy are in J; the others are the
#: water (m3) and what is emitted or used to give the energy (kg, m3 or L)
_ENERGY_RESOURCES = frozenset((
    'electricity', 'electricityproduced', 'electricitypurchased', 'electricitysurplussold', 'electricitynet',
    'naturalgas', 'gas', 'gasoline', 'diesel', 'coal', 'propane', 'fueloilno1', 'fueloilno2', 'fueloil#1', 'fueloil#2',
    'otherfuel1', 'otherfuel2', 'districtcooling', 'districtheating', 'districtheatingwater', 'districtheatingsteam',
    'steam', 'energytransfer', 'solarair', 'solarwater', 'plantloopheatingdemand', 'plantloopcoolingdemand', 'source'))
_OTHER_RESOURCES = frozenset((
    'water', 'mainswater', 'onsitewater', 'rainwater', 'wellwater', 'condensate', 'waterenvironmentalfactors',
    'carbon equivalent', 'co2', 'co', 'ch4', 'nox', 'n2o', 'so2', 'pm', 'pm10', 'pm2.5', 'nh3', 'nmvoc', 'hg', 'pb',
    'nuclear high', 'nuclear low'))
#: What follows the resource in the name of the meter of a place ('Water:Facility', 'Heating:Electricity:Zone:Office')
_METER_PLACES = frozenset(('facility', 'building', 'hvac', 'plant', 'zone', 'spacetype', 'system'))


def _meter_resource(name: str) -> Optional[str]:
    """Resource of a meter of EnergyPlus, in lower case; None if ``name`` is not that of a meter.

    It is what the name has before the place, or at the end without a place: 'water' for 'Water:Facility' and
    'Cooling:Water'. What follows a '_' or a bracket is not of the name of the meter ('Water:Facility_time series').
    """
    parts = [re.split(r'_|\s*[(\[]', part)[0].strip().lower() for part in name.split(':')]
    place = next((i for (i, part) in enumerate(parts) if i > 0 and part in _METER_PLACES), len(parts))
    known = len(parts) > 1 and parts[place - 1] in _ENERGY_RESOURCES | _OTHER_RESOURCES
    return parts[place - 1] if known else None


def _floor_areas_of_rows(idf_labels: Optional[pd.Series], area_attr: Any, table_name: str):
    """Floor area (m2) of the IDF of each row of a table, to convert its energy to kWh/m2.

    Parameters
    ----------
    idf_labels : pandas.Series or None
        IDF of each row (the 'idf' column of the table), or None when the table has none.
    area_attr : float or dict
        building_floor_area: one area, or {IDF name: area}.
    table_name : str
        Name of the table, for the error messages.

    Returns
    -------
    float or pandas.Series
        The floor area, for every row or row by row (aligned with ``idf_labels``).

    Raises
    ------
    ValueError
        If an IDF of the table has no floor area, or one that is not greater than 0, or if the
        table has no 'idf' column and the IDFs have different floor areas.
    """
    def check(area, whose):
        # (the area is 0 in the modes that find no floor: 'air-conditioned' without HVAC systems, for instance)
        if not float(area) > 0:
            raise ValueError(f'The floor area of {whose} is {float(area):g} m2, so the energy of {table_name} cannot '
                             'be divided by it. Choose another mode of set_building_floor_area(), or give the area '
                             "with mode='custom'.")
        return float(area)

    if not isinstance(area_attr, dict):
        return check(area_attr, 'the building')
    available = sorted(str(key) for key in area_attr)
    if idf_labels is None:
        distinct_areas = set(area_attr.values())
        if len(distinct_areas) == 1:
            return check(distinct_areas.pop(), 'each IDF')
        raise ValueError(
            f"{table_name} has no 'idf' column, so the floor areas of the {len(area_attr)} IDFs of "
            f"building_floor_area {available} cannot be applied to its rows. Build the table with its "
            "'idf' column (for example get_hourly_df(..., include_summary_columns=True)), or use a "
            "single floor area: set_building_floor_area(mode='custom', custom_area=<area in m2>)."
        )
    # IDF labels and keys are compared without folders, '.idf' extension and backup affixes.
    normalise_name = AnalysisMixin._normalise_floor_area_idf_name
    normalised_areas = {}
    for (key, area) in area_attr.items():
        normalised_areas.setdefault(normalise_name(key), area)
    lookup = {}
    for label in pd.unique(idf_labels):
        if label in area_attr:
            lookup[label] = area_attr[label]
        else:
            lookup[label] = normalised_areas.get(normalise_name(label))
    areas = idf_labels.map(lookup)
    missing = sorted({str(label) for label in idf_labels[areas.isna()]})
    if missing:
        raise ValueError(
            f"building_floor_area has no floor area for the IDF(s) {missing} of {table_name} "
            f"(IDFs with a floor area: {available}). Call set_building_floor_area() with every IDF "
            "of these results loaded in the session (or available in idf_backup_path), or give the "
            "area of each IDF: set_building_floor_area(mode='custom', custom_area={idf: area in m2})."
        )
    for label in pd.unique(idf_labels):
        check(lookup[label], f'the IDF {label!r}')
    return areas.astype(float)


class AnalysisMixin:

    """Mixin with post-processing helpers for parametric and optimisation runs.

    The mixin groups internal utilities for floor-area handling, plus public
    methods for normalization, sensitivity analysis, clustering, and robustness.

    Usage
    -----
    Inherit this mixin in the simulation session class and call the public
    APIs once `outputs_param_simulation` or `outputs_optimisation` are available.

    Examples
    --------
    session.set_building_floor_area(mode='occupied')
    session.run_sensitivity_analysis(method='morris')
    """

    @staticmethod
    def _normalise_floor_area_idf_name(name: str) -> str:
        """Normalize an IDF identifier to a canonical name used for floor-area mapping.

        Parameters
        ----------
        name : Any
            Raw IDF/object name or text to normalize.

        Returns
        -------
        str
            Canonical IDF key without backup prefixes/suffixes.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        AnalysisMixin._normalise_floor_area_idf_name('accim_idf_backup_Model_A_post_setup_20260624_101010.idf')
        """

        import re

        normalised = os.path.basename(str(name)) if name is not None else ''
        if normalised.lower().endswith('.idf'):
            normalised = os.path.splitext(normalised)[0]
        normalised = re.sub(r'^accim_idf_backup_', '', normalised)
        normalised = re.sub(
            r'_(?:pre|post)_(?:setup|parametric|optimisation)_\d{8}_\d{6}$',
            '',
            normalised,
        )
        return normalised

    def _get_floor_area_idf_name(self, idf: Any, idx: int) -> str:
        """Resolve a stable, normalized IDF name for floor-area calculations.

        Parameters
        ----------
        idf : Any
            IDF model object.
        idx : Any
            Zero-based IDF index used for deterministic fallback names.

        Returns
        -------
        str
            Normalized IDF name, with a deterministic fallback when unavailable.

        Usage
        -----
        Used internally by `set_building_floor_area` during floor-area resolution.

        Examples
        --------
        self._get_floor_area_idf_name(idf=my_idf, idx=0)
        """

        if hasattr(self, '_get_idf_identifier'):
            raw_name = self._get_idf_identifier(idf, idx)
        else:
            raw_name = getattr(idf, 'idfname', f'unknown_idf_{idx}')
        idf_name = self._normalise_floor_area_idf_name(raw_name)
        return idf_name if idf_name else f'unknown_idf_{idx}'

    @staticmethod
    def _idf_objects(idf: Any, object_key: str) -> list:
        """Retrieve IDF objects for a class key using tolerant key matching.

        Parameters
        ----------
        idf : Any
            IDF model object.
        object_key : Any
            Requested EnergyPlus object class key.

        Returns
        -------
        list
            Matching list of IDF objects for the requested class key.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        self._idf_objects(idf=my_idf, object_key='ZONE')
        """

        idfobjects = getattr(idf, 'idfobjects', {})
        for key in (object_key, object_key.upper(), object_key.lower()):
            try:
                return idfobjects[key]
            except (KeyError, TypeError):
                pass
        try:
            for key in idfobjects.keys():
                if str(key).upper() == object_key.upper():
                    return idfobjects[key]
        except AttributeError:
            pass
        return []

    @staticmethod
    def _idf_object_items(idf: Any):
        """Iterate IDF object-class items safely even when mappings are non-standard.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        Iterator[tuple[str, Any]]
            Pairs of object class name and associated object collection.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._idf_object_items(idf=...)
        """

        idfobjects = getattr(idf, 'idfobjects', {})
        try:
            keys = list(idfobjects.keys())
        except AttributeError:
            return
        for key in keys:
            try:
                yield str(key), idfobjects[key]
            except KeyError:
                continue

    @staticmethod
    def _first_existing_attr(obj: Any, attrs: list):
        """Find the first non-empty attribute value from a list of candidate names.

        Parameters
        ----------
        obj : Any
            IDF object to inspect.
        attrs : Any
            Ordered attribute names to evaluate.

        Returns
        -------
        Any
            First non-empty attribute value or None when no candidate exists.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._first_existing_attr(obj=..., attrs=...)
        """

        for attr in attrs:
            value = getattr(obj, attr, None)
            if value not in (None, ''):
                return value
        return None

    @staticmethod
    def _iter_list_object_values(obj: Any, prefix: str):
        """Yield unique referenced object names from list-like IDF fields.

        Parameters
        ----------
        obj : Any
            IDF object to inspect.
        prefix : Any
            Prefix used to identify list-like field names.

        Returns
        -------
        Iterator[Any]
            Unique referenced names extracted from list-style fields.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._iter_list_object_values(obj=..., prefix=...)
        """

        seen = set()
        fieldnames = getattr(obj, 'fieldnames', [])
        for field in fieldnames:
            if field == 'Name':
                continue
            if prefix.lower() in field.lower() and field.lower().endswith('name'):
                value = getattr(obj, field, None)
                if value not in (None, '') and value not in seen:
                    seen.add(value)
                    yield value
        for i in range(1, 500):
            for attr in (f'{prefix}_{i}_Name', f'{prefix}_Name_{i}'):
                value = getattr(obj, attr, None)
                if value not in (None, '') and value not in seen:
                    seen.add(value)
                    yield value

    def _get_zone_lookup(self, idf: Any) -> Dict[str, str]:
        """Build a lookup from uppercase zone names to original zone names.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        dict
            Dictionary keyed by uppercase zone name.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._get_zone_lookup(idf=...)
        """

        return {
            z.Name.upper(): z.Name
            for z in self._idf_objects(idf, 'ZONE')
            if getattr(z, 'Name', None)
        }

    def _get_space_to_zone_lookup(self, idf: Any) -> Dict[str, str]:
        """Build a lookup from space names to their parent zone names.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        dict
            Dictionary keyed by uppercase space name with uppercase zone values.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._get_space_to_zone_lookup(idf=...)
        """

        lookup = {}
        for space in self._idf_objects(idf, 'SPACE'):
            space_name = getattr(space, 'Name', None)
            zone_name = self._first_existing_attr(space, ['Zone_Name', 'Zone_or_ZoneList_Name'])
            if space_name and zone_name:
                lookup[space_name.upper()] = zone_name.upper()
        return lookup

    def _get_zonelist_lookup(self, idf: Any) -> Dict[str, set]:
        """Build a lookup from zonelist names to the set of contained zones.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        dict
            Dictionary keyed by uppercase zonelist name with zone-name sets.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._get_zonelist_lookup(idf=...)
        """

        lookup = {}
        for zonelist in self._idf_objects(idf, 'ZONELIST'):
            name = getattr(zonelist, 'Name', None)
            if name:
                lookup[name.upper()] = {z.upper() for z in self._iter_list_object_values(zonelist, 'Zone')}
        return lookup

    def _get_spacelist_lookup(self, idf: Any) -> Dict[str, set]:
        """Build a lookup from spacelist names to resolved zone names.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        dict
            Dictionary keyed by uppercase spacelist name with zone-name sets.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._get_spacelist_lookup(idf=...)
        """

        space_to_zone = self._get_space_to_zone_lookup(idf)
        lookup = {}
        for spacelist in self._idf_objects(idf, 'SPACELIST'):
            name = getattr(spacelist, 'Name', None)
            if not name:
                continue
            zones = set()
            for space_name in self._iter_list_object_values(spacelist, 'Space'):
                zone_name = space_to_zone.get(space_name.upper())
                if zone_name:
                    zones.add(zone_name)
            lookup[name.upper()] = zones
        return lookup

    def _resolve_zone_like_names(self, idf: Any, names: list) -> set:
        """Resolve names that can reference zones, spaces, zonelists, or spacelists.

        Parameters
        ----------
        idf : Any
            IDF model object.
        names : Any
            Candidate names that may reference zones, spaces, or list objects.

        Returns
        -------
        set
            Set of uppercase resolved zone names.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._resolve_zone_like_names(idf=..., names=...)
        """

        zone_lookup = self._get_zone_lookup(idf)
        space_to_zone = self._get_space_to_zone_lookup(idf)
        zonelist_lookup = self._get_zonelist_lookup(idf)
        spacelist_lookup = self._get_spacelist_lookup(idf)
        resolved = set()

        for name in names:
            if name in (None, ''):
                continue
            upper_name = str(name).upper()
            if upper_name in zone_lookup:
                resolved.add(upper_name)
            if upper_name in space_to_zone:
                resolved.add(space_to_zone[upper_name])
            if upper_name in zonelist_lookup:
                resolved.update(zonelist_lookup[upper_name])
            if upper_name in spacelist_lookup:
                resolved.update(spacelist_lookup[upper_name])

        return resolved

    def _resolve_occupied_zone_names(self, idf: Any) -> set:
        """Resolve occupied zone names from PEOPLE object targets.

        The PEOPLE:INSTANCE objects of EnergyPlus 26.2 are read as PEOPLE objects.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        set
            Set of uppercase occupied zone names.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._resolve_occupied_zone_names(idf=...)
        """

        targets = []
        people_target_fields = [
            'Zone_or_ZoneList_or_Space_or_SpaceList_Name',
            'Zone_or_ZoneList_Name',
            'Zone_Name',
        ]
        people_objects = list(self._idf_objects(idf, 'PEOPLE')) + list(self._idf_objects(idf, 'PEOPLE:INSTANCE'))
        for people in people_objects:
            target = self._first_existing_attr(people, people_target_fields)
            if target:
                targets.append(target)
        return self._resolve_zone_like_names(idf, targets)

    @staticmethod
    def _is_air_conditioning_object_class(class_name: str) -> bool:
        """Check whether an object class can reference conditioned zones.

        Parameters
        ----------
        class_name : Any
            EnergyPlus object class name.

        Returns
        -------
        bool
            True when the object class is HVAC/zone-control related.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._is_air_conditioning_object_class(class_name=...)
        """

        upper_class = class_name.upper()
        return (
            upper_class == 'ZONEHVAC:EQUIPMENTCONNECTIONS'
            or upper_class.startswith('ZONECONTROL:')
            or upper_class.startswith('ZONEHVAC:')
            or upper_class.startswith('HVACTEMPLATE:ZONE:')
            or upper_class.startswith('AIRTERMINAL:')
        )

    @staticmethod
    def _is_conditioned_zone_field(field_name: str) -> bool:
        """Check whether a field name is likely to represent a conditioned zone reference.

        Parameters
        ----------
        field_name : Any
            Field name to evaluate.

        Returns
        -------
        bool
            True when the field is considered a conditioned-zone reference field.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._is_conditioned_zone_field(field_name=...)
        """

        field = field_name.lower()
        exact_zone_fields = {
            'zone_name',
            'zone_or_zonelist_name',
            'zone_or_zonelist_or_space_or_spacelist_name',
            'control_zone_name',
            'controlled_zone_name',
            'controlling_zone_name',
            'controlling_zone_or_thermostat_location',
        }
        if field in exact_zone_fields:
            return True
        if field.endswith('_zone_name'):
            skipped_terms = ('node', 'equipment', 'supply', 'return', 'inlet', 'outlet', 'exhaust')
            return not any(term in field for term in skipped_terms)
        return False

    def _iter_conditioned_zone_targets(self, obj: Any):
        """Yield unique zone-like targets declared in HVAC-related IDF objects.

        Parameters
        ----------
        obj : Any
            IDF object to inspect.

        Returns
        -------
        Iterator[Any]
            Unique target names extracted from conditioned-zone fields.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        self._iter_conditioned_zone_targets(obj=...)
        """

        explicit_fields = [
            'Zone_Name',
            'Zone_or_ZoneList_Name',
            'Zone_or_ZoneList_or_Space_or_SpaceList_Name',
            'Control_Zone_Name',
            'Controlled_Zone_Name',
            'Controlling_Zone_Name',
            'Controlling_Zone_or_Thermostat_Location',
        ]
        seen = set()
        for field in explicit_fields:
            value = getattr(obj, field, None)
            if value not in (None, '') and value not in seen:
                seen.add(value)
                yield value
        for field in getattr(obj, 'fieldnames', []):
            if self._is_conditioned_zone_field(field):
                value = getattr(obj, field, None)
                if value not in (None, '') and value not in seen:
                    seen.add(value)
                    yield value

    def _resolve_air_conditioned_zone_names(self, idf: Any) -> set:
        """Resolve conditioned zone names from HVAC/control objects.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        set
            Set of uppercase air-conditioned zone names.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._resolve_air_conditioned_zone_names(idf=...)
        """

        targets = []
        for object_class, objects in self._idf_object_items(idf):
            if not self._is_air_conditioning_object_class(object_class):
                continue
            for obj in objects:
                targets.extend(self._iter_conditioned_zone_targets(obj))
        return self._resolve_zone_like_names(idf, targets)

    def _sum_floor_area(self, idf: Any, floors: list, zone_names: set = None) -> float:
        """Sum floor area for all floors or for floors linked to selected zones, with the zone multipliers.

        Parameters
        ----------
        idf : Any
            IDF model object.
        floors : Any
            Collection of floor surfaces.
        zone_names : Any
            Optional set of uppercase zone names used to filter surfaces.

        Returns
        -------
        float
            Summed floor area in m2.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        self._sum_floor_area(idf=..., floors=..., zone_names=...)
        """

        space_to_zone = self._get_space_to_zone_lookup(idf)
        multipliers = self._zone_multipliers(idf)
        total_area = 0.0
        for floor in floors:
            floor_zone_name = getattr(floor, 'Zone_Name', '')
            floor_space_name = getattr(floor, 'Space_Name', '')
            floor_zone_upper = str(floor_zone_name).upper() if floor_zone_name else ''
            floor_space_upper = str(floor_space_name).upper() if floor_space_name else ''
            floor_space_zone = space_to_zone.get(floor_space_upper, '')
            if zone_names is None or floor_zone_upper in zone_names or floor_space_zone in zone_names:
                multiplier = multipliers.get(floor_zone_upper, multipliers.get(floor_space_zone, 1.0))
                total_area += getattr(floor, 'area', 0.0) * multiplier
        return total_area

    def _zone_multipliers(self, idf: Any) -> Dict[str, float]:
        """The number of times that each zone counts in the results of the building: its multiplier times that of
        the groups (ZoneGroup) of its zone lists.

        Parameters
        ----------
        idf : Any
            IDF model object.

        Returns
        -------
        dict
            Multipliers by uppercase zone name.

        Usage
        -----
        Used by `_sum_floor_area`: the meters of EnergyPlus include the multipliers, so the floor area
        that divides them must include them too.

        Examples
        --------
        self._zone_multipliers(idf=...)
        """

        def as_number(value):
            try:
                return float(value)
            except (TypeError, ValueError):
                return 1.0

        multipliers = {}
        for zone in self._idf_objects(idf, 'ZONE'):
            name = getattr(zone, 'Name', None)
            if name:
                multipliers[str(name).upper()] = as_number(getattr(zone, 'Multiplier', 1))
        groups = self._idf_objects(idf, 'ZONEGROUP')
        zonelists = self._get_zonelist_lookup(idf) if groups else {}
        for group in groups:
            list_name = str(getattr(group, 'Zone_List_Name', '')).upper()
            for name in zonelists.get(list_name, ()):
                multipliers[name] = multipliers.get(name, 1.0) * as_number(getattr(group, 'Zone_List_Multiplier', 1))
        return multipliers

    def _resolve_floor_area_config(self, config: Any, idf_name: str, idf_names: list, argument_name: str):
        """Resolve a scalar-or-dictionary floor-area configuration for one IDF.

        Parameters
        ----------
        config : Any
            Scalar value or dictionary keyed by IDF name.
        idf_name : Any
            Normalized IDF name currently being processed.
        idf_names : Any
            Expected normalized IDF names.
        argument_name : Any
            Argument label used in validation error messages.

        Returns
        -------
        Any
            Resolved scalar value for the current IDF.

        Usage
        -----
        Used internally by `set_building_floor_area` during floor-area resolution.

        Examples
        --------
        self._resolve_floor_area_config(config=..., idf_name=..., idf_names=..., argument_name=...)
        """

        if not isinstance(config, dict):
            return config

        normalised_config = {}
        for key, value in config.items():
            normalised_key = self._normalise_floor_area_idf_name(key)
            if normalised_key in normalised_config:
                raise ValueError(f"Duplicate IDF key for {argument_name}: {key!r}")
            normalised_config[normalised_key] = value

        expected = set(idf_names)
        provided = set(normalised_config)
        missing = sorted(expected - provided)
        unknown = sorted(provided - expected)
        if missing or unknown:
            msg = []
            if missing:
                msg.append(f'missing IDF keys: {missing}')
            if unknown:
                msg.append(f'unknown IDF keys: {unknown}')
            raise ValueError(f"Invalid {argument_name} dictionary ({'; '.join(msg)}).")

        return normalised_config[idf_name]

    @staticmethod
    def _coerce_custom_floor_area(value: Union[str, float, int]) -> float:
        """Coerce a custom floor-area value to float.

        Parameters
        ----------
        value : Any
            Input value to convert or normalize.

        Returns
        -------
        float
            Parsed numeric floor area.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        AnalysisMixin._coerce_custom_floor_area(value=...)
        """

        if isinstance(value, str):
            value = value.strip().replace(',', '.')
        return float(value)

    def _coerce_zones_list(self, idf: Any, zones_list: Any, idf_name: str) -> set:
        """Validate and resolve a user-provided zones list into canonical zone names.

        Parameters
        ----------
        idf : Any
            IDF model object.
        zones_list : Any
            Zone list value (list/string) or mapping by IDF.
        idf_name : Any
            Normalized IDF name currently being processed.

        Returns
        -------
        set
            Resolved set of uppercase zone names.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._coerce_zones_list(idf=..., zones_list=..., idf_name=...)
        """

        if zones_list in (None, ''):
            raise ValueError("zones_list must be provided when mode='list'")
        if isinstance(zones_list, str):
            zone_values = [zones_list]
        else:
            zone_values = list(zones_list)
        if not zone_values:
            raise ValueError("zones_list must be provided when mode='list'")

        resolved = self._resolve_zone_like_names(idf, zone_values)
        unknown = [z for z in zone_values if not self._resolve_zone_like_names(idf, [z])]
        if unknown:
            raise ValueError(f"zones_list includes unknown zones/lists for IDF '{idf_name}': {unknown}")
        return resolved

    def _load_floor_area_buildings_from_backup_paths(self, requested_idf_names: Optional[list] = None) -> list:
        """Load IDF objects from backup paths, optionally filtered by requested names.

        Parameters
        ----------
        requested_idf_names : Any
            Optional list of IDF names that must be loaded.

        Returns
        -------
        list
            List of loaded IDF objects.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        self._load_floor_area_buildings_from_backup_paths(requested_idf_names=...)
        """

        backup_path = getattr(self, 'idf_backup_path', None)
        backup_list = backup_path if isinstance(backup_path, list) else ([backup_path] if backup_path else [])
        valid_backups = [p for p in backup_list if p and os.path.isfile(p)]
        if not valid_backups:
            raise AttributeError(
                "self.building is None and no valid idf_backup_path is available. "
                "Either provide mode='custom' with a custom_area value, or load the "
                "session with an IDF object (building= argument)."
            )

        selected_paths = valid_backups
        if requested_idf_names is not None:
            requested_names = []
            for name in requested_idf_names:
                normalised_name = self._normalise_floor_area_idf_name(name)
                if normalised_name and normalised_name not in requested_names:
                    requested_names.append(normalised_name)

            backup_by_name = {}
            duplicated_names = set()
            for path in valid_backups:
                normalised_name = self._normalise_floor_area_idf_name(path)
                if normalised_name in backup_by_name:
                    duplicated_names.add(normalised_name)
                    continue
                backup_by_name[normalised_name] = path

            if duplicated_names:
                duplicated = sorted(duplicated_names)
                raise ValueError(
                    f"Duplicate IDF names found in idf_backup_path for floor area calculation: {duplicated}. "
                    f"Use unique filenames or pre-load self.buildings with those IDFs."
                )

            missing = sorted(name for name in requested_names if name not in backup_by_name)
            if missing:
                available = sorted(backup_by_name.keys())
                raise ValueError(
                    f"Could not find IDF backup path(s) for: {missing}. "
                    f"Available IDFs from idf_backup_path: {available}"
                )

            selected_paths = [backup_by_name[name] for name in requested_names]

        from accim.utils import get_building
        return [get_building(path) for path in selected_paths]

    def _get_floor_area_buildings(self, requested_idf_names: Optional[list] = None) -> list:
        """Get IDF objects for floor-area calculations from loaded models or backup paths.

        Parameters
        ----------
        requested_idf_names : Any
            Optional list of IDF names that must be loaded.

        Returns
        -------
        list
            List of IDF objects matching the requested scope.

        Usage
        -----
        Used internally by `set_building_floor_area` during floor-area resolution.

        Examples
        --------
        self._get_floor_area_buildings(requested_idf_names=['Model_A', 'Model_B'])
        """

        requested_names = None
        if requested_idf_names is not None:
            requested_names = []
            for name in requested_idf_names:
                normalised_name = self._normalise_floor_area_idf_name(name)
                if normalised_name and normalised_name not in requested_names:
                    requested_names.append(normalised_name)

        buildings = getattr(self, 'buildings', [])
        if buildings:
            if requested_names is None:
                return buildings

            available = {
                self._get_floor_area_idf_name(idf, idx): idf
                for idx, idf in enumerate(buildings)
            }
            selected = []
            missing = []
            for name in requested_names:
                idf = available.get(name)
                if idf is None:
                    missing.append(name)
                else:
                    selected.append(idf)

            if not missing:
                return selected

            try:
                loaded_missing = self._load_floor_area_buildings_from_backup_paths(missing)
            except AttributeError:
                raise ValueError(
                    f"Could not find IDF object(s) for floor area calculation: {sorted(missing)}. "
                    f"Load those IDFs in self.buildings or provide matching idf_backup_path entries."
                )

            loaded_missing_map = {
                self._get_floor_area_idf_name(idf, idx): idf
                for idx, idf in enumerate(loaded_missing)
            }
            combined = dict(available)
            combined.update(loaded_missing_map)

            unresolved = sorted(name for name in requested_names if name not in combined)
            if unresolved:
                raise ValueError(
                    f"Could not find IDF object(s) for floor area calculation: {unresolved}."
                )

            return [combined[name] for name in requested_names]

        idf = getattr(self, 'building', None)
        if idf is not None:
            if requested_names is None:
                return [idf]

            idf_name = self._get_floor_area_idf_name(idf, 0)
            selected_names = [name for name in requested_names if name == idf_name]
            missing_names = [name for name in requested_names if name != idf_name]

            if not missing_names and selected_names:
                return [idf]

            try:
                loaded_missing = self._load_floor_area_buildings_from_backup_paths(missing_names) if missing_names else []
            except AttributeError:
                raise ValueError(
                    f"Could not find IDF object(s) for floor area calculation: {sorted(missing_names)}. "
                    f"Load those IDFs in self.buildings or provide matching idf_backup_path entries."
                )
            loaded_missing_map = {
                self._get_floor_area_idf_name(loaded_idf, idx): loaded_idf
                for idx, loaded_idf in enumerate(loaded_missing)
            }
            combined = {idf_name: idf}
            combined.update(loaded_missing_map)

            unresolved = sorted(name for name in requested_names if name not in combined)
            if unresolved:
                raise ValueError(
                    f"Could not find IDF object(s) for floor area calculation: {unresolved}."
                )

            return [combined[name] for name in requested_names]

        loaded = self._load_floor_area_buildings_from_backup_paths(requested_names)
        if requested_names is None:
            self.buildings = loaded
            print(f'  [info] {len(loaded)} IDF(s) auto-loaded from backup paths.')
        else:
            print(f'  [info] {len(loaded)} representative IDF(s) loaded from backup paths.')
        return loaded

    def _idfs_of_the_results(self) -> list:
        """The IDFs of the rows of the tables of results, by their names in the floor areas.

        Returns
        -------
        list
            The names, without folders nor '.idf'; none if the tables have no column 'idf'.

        Usage
        -----
        Used internally by `set_building_floor_area` and `merge`.

        Examples
        --------
        self._idfs_of_the_results()
        """

        names = {}
        for attr in self._normalizable_output_df_mapping().values():
            table = getattr(self, attr, None)
            if isinstance(table, pd.DataFrame) and 'idf' in table.columns:
                names.update(dict.fromkeys(map(self._normalise_floor_area_idf_name, table['idf'].dropna().unique())))
        return list(names)

    def _floor_area_models(self, given: bool) -> tuple:
        """The models whose floor areas are calculated: those of the session and, if its results are of several IDFs,
        those of the others in the results, such as the ones of another session joined with `merge`.

        Parameters
        ----------
        given : bool
            Whether the areas are given (mode='custom'), so that no model is needed.

        Returns
        -------
        tuple
            Their names, the models (None for those that are not needed), and the names of the IDFs of the results whose
            models are not in the session nor in idf_backup_path.

        Usage
        -----
        Used internally by `set_building_floor_area`.

        Examples
        --------
        (names, models, not_found) = self._floor_area_models(given=False)
        """

        results = self._idfs_of_the_results()
        try:
            models = list(self._get_floor_area_buildings())
        except AttributeError:
            if not (given and results):
                raise
            models = []
        names = [self._get_floor_area_idf_name(idf, idx) for idx, idf in enumerate(models)]
        not_found = []
        # (the results of one IDF are those of the model of the session, whatever its name is)
        for name in results if len(results) > 1 or not names else []:
            if name in names:
                continue
            try:
                models.extend([None] if given else self._load_floor_area_buildings_from_backup_paths([name]))
                names.append(name)
            except (AttributeError, ValueError):
                not_found.append(name)
        return names, models, not_found

    def _set_and_return_building_floor_area(self, areas: Dict[str, float], not_found: Sequence[str] = ()):
        """Store calculated floor area(s), print diagnostics, and return the stored value.

        Parameters
        ----------
        areas : Any
            Dictionary mapping IDF names to computed floor areas.
        not_found : Any
            Names of the IDFs of the results without a model: the area of a single IDF is not that of their rows.

        Returns
        -------
        Any
            Stored floor area value (float or mapping).

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        self._set_and_return_building_floor_area(areas=...)
        """

        without_area = [idf_name for (idf_name, area) in areas.items() if not area > 0]
        if without_area:
            warnings.warn(
                f'The floor area of the IDF(s) {without_area} is 0: the mode of set_building_floor_area() found no '
                'floor of their zones (BuildingSurface:Detailed objects with the Surface Type Floor), so their energy '
                "cannot be divided by it. Choose another mode, or give the area with mode='custom'.", UserWarning,
                stacklevel=find_stack_level())
        if not_found:
            warnings.warn(
                f'The results have rows of the IDF(s) {list(not_found)}, whose models are neither in the session nor '
                'in idf_backup_path: they have no floor area, so their energy cannot be divided by it. Give the area '
                "of each IDF: set_building_floor_area(mode='custom', custom_area={idf: area in m2}).", UserWarning,
                stacklevel=find_stack_level())
        if len(areas) == 1 and not not_found:
            self.building_floor_area = list(areas.values())[0]
            print(f'  [info] Building floor area: {self.building_floor_area:.2f} m² (single IDF)')
            return self.building_floor_area

        self.building_floor_area = areas
        for idf_name, area in areas.items():
            print(f'  [info] Building floor area [{idf_name}]: {area:.2f} m²')
        return areas

    def _calculate_floor_area_for_idf(
            self,
            idf: Any,
            idf_name: str,
            idf_names: list,
            normalised_mode: str,
            zones_list: Union[list, Dict[str, list]],
            custom_area: Union[str, float, Dict[str, Union[str, float]]]
    ) -> float:
        """Compute floor area for one IDF according to the selected mode.

        Parameters
        ----------
        idf : Any
            IDF model object.
        idf_name : Any
            Normalized IDF name currently being processed.
        idf_names : Any
            Expected normalized IDF names.
        normalised_mode : Any
            Normalized floor-area mode.
        zones_list : Any
            Zone list value (list/string) or mapping by IDF.
        custom_area : Any
            Custom floor area value or mapping keyed by IDF.

        Returns
        -------
        float
            Calculated floor area for the target IDF in m2.

        Usage
        -----
        Used internally by `set_building_floor_area` during floor-area resolution.

        Examples
        --------
        self._calculate_floor_area_for_idf(idf=my_idf, idf_name='Model_A', idf_names=['Model_A'], normalised_mode='all', zones_list=None, custom_area=None)
        """

        surfaces = self._idf_objects(idf, 'BuildingSurface:Detailed')
        floors = [s for s in surfaces if getattr(s, 'Surface_Type', '').lower() == 'floor']

        if normalised_mode == 'custom':
            custom_value = self._resolve_floor_area_config(custom_area, idf_name, idf_names, 'custom_area')
            return self._coerce_custom_floor_area(custom_value)
        if normalised_mode == 'all':
            return self._sum_floor_area(idf, floors)
        if normalised_mode == 'occupied':
            zone_names = self._resolve_occupied_zone_names(idf)
            return self._sum_floor_area(idf, floors, zone_names)
        if normalised_mode == 'air-conditioned':
            zone_names = self._resolve_air_conditioned_zone_names(idf)
            return self._sum_floor_area(idf, floors, zone_names)
        if normalised_mode == 'list':
            idf_zones_list = self._resolve_floor_area_config(zones_list, idf_name, idf_names, 'zones_list')
            zone_names = self._coerce_zones_list(idf, idf_zones_list, idf_name)
            return self._sum_floor_area(idf, floors, zone_names)

        raise ValueError(f'Unknown mode: {normalised_mode}')

    @staticmethod
    def _normalise_representative_mode(mode: str) -> str:
        """Normalize representative mode labels to the internal canonical form.

        Parameters
        ----------
        mode : Any
            Value for `mode`.

        Returns
        -------
        str
            Normalized representative mode label.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        AnalysisMixin._normalise_representative_mode(mode=...)
        """

        return str(mode).strip().lower().replace('-', '_')

    @staticmethod
    def _normalise_representative_category_value(value: Any):
        """Normalize representative category values, mapping missing values to None.

        Parameters
        ----------
        value : Any
            Input value to convert or normalize.

        Returns
        -------
        Any
            Normalized category value, or None for missing values.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        AnalysisMixin._normalise_representative_category_value(value=...)
        """

        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            # The array that pd.isna gives for a list or an array has no truth value: it is not a missing value
            pass
        return value

    @staticmethod
    def _representative_sort_key(value: Any) -> str:
        """Build a deterministic sort key for representative category values.

        Parameters
        ----------
        value : Any
            Input value to convert or normalize.

        Returns
        -------
        str
            String sort key used for deterministic ordering.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._representative_sort_key(value=...)
        """

        if value is None:
            return ''
        return str(value)

    @staticmethod
    def _format_representative_values(values: set) -> list:
        """Format representative category values in a sorted order for readable messages.

        Parameters
        ----------
        values : Any
            Value for `values`.

        Returns
        -------
        list
            Sorted category values ready for display.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        AnalysisMixin._format_representative_values(values=...)
        """

        return sorted(values, key=AnalysisMixin._representative_sort_key)

    def _available_idf_mapping_categories(self) -> list:
        """Get sorted IDF mapping categories available in the current session.

        Parameters
        ----------
        None
            This helper does not receive explicit arguments.

        Returns
        -------
        list
            Sorted category names from idf_mapping_rules.

        Usage
        -----
        Internal utility used by the analysis pipeline.

        Examples
        --------
        self._available_idf_mapping_categories()
        """

        idf_mapping_rules = getattr(self, 'idf_mapping_rules', {}) or {}
        return sorted(idf_mapping_rules.keys())

    def _get_floor_area_idf_category_groups(self, representative_category: str, available_categories: list):
        """Build IDF-to-category and category-to-IDFs mappings from simulation outputs.

        Parameters
        ----------
        representative_category : Any
            Grouping category name used for representative selection.
        available_categories : Any
            Valid category names available for grouping.

        Returns
        -------
        tuple
            Tuple with (idf_to_category, category_to_idfs).

        Usage
        -----
        Used internally by `set_building_floor_area` during floor-area resolution.

        Examples
        --------
        self._get_floor_area_idf_category_groups(representative_category=..., available_categories=...)
        """

        outputs = getattr(self, 'outputs_param_simulation', None)
        if outputs is None or outputs.empty:
            raise ValueError(
                "outputs_param_simulation must be available and non-empty when "
                "representative_mode is not 'all'."
            )
        if 'idf' not in outputs.columns:
            raise ValueError("Column 'idf' is required in outputs_param_simulation to use representative_mode.")
        if representative_category not in outputs.columns:
            raise ValueError(
                f"Category column '{representative_category}' is missing in outputs_param_simulation. "
                f"Available categories: {available_categories}"
            )

        idf_category_df = outputs[['idf', representative_category]].copy()
        idf_category_df['idf'] = idf_category_df['idf'].apply(self._normalise_floor_area_idf_name)
        idf_category_df[representative_category] = idf_category_df[representative_category].apply(
            self._normalise_representative_category_value
        )
        idf_category_df = idf_category_df[idf_category_df['idf'] != '']

        if idf_category_df.empty:
            raise ValueError('No valid IDF/category rows found in outputs_param_simulation for floor area mapping.')

        category_counts = idf_category_df.groupby('idf')[representative_category].nunique(dropna=False)
        conflicted_idfs = sorted(category_counts[category_counts > 1].index.tolist())
        if conflicted_idfs:
            raise ValueError(
                f"Category '{representative_category}' has multiple values for the same IDF in "
                f"outputs_param_simulation: {conflicted_idfs}"
            )

        unique_pairs = idf_category_df.drop_duplicates(subset=['idf'])
        idf_to_category = dict(zip(unique_pairs['idf'], unique_pairs[representative_category]))

        category_to_idfs = {}
        for idf_name, category_value in idf_to_category.items():
            category_to_idfs.setdefault(category_value, []).append(idf_name)
        for idf_list in category_to_idfs.values():
            idf_list.sort()

        return idf_to_category, category_to_idfs

    def _normalise_representative_map(self, representative_map: Optional[Dict[str, str]]) -> Dict[Any, str]:
        """Normalize and validate a custom representative map.

        Parameters
        ----------
        representative_map : Any
            Custom mapping from category values to representative IDF names.

        Returns
        -------
        dict
            Normalized category-to-representative-IDF mapping.

        Usage
        -----
        Internal utility used by analysis workflows to keep data handling deterministic.

        Examples
        --------
        self._normalise_representative_map(representative_map=...)
        """

        if not isinstance(representative_map, dict) or len(representative_map) == 0:
            raise ValueError("representative_map must be a non-empty dict when representative_mode='custom_map'.")

        normalised_map = {}
        for category_value, representative_idf in representative_map.items():
            normalised_category = self._normalise_representative_category_value(category_value)
            normalised_idf = self._normalise_floor_area_idf_name(representative_idf)
            if not normalised_idf:
                raise ValueError(
                    f"Invalid representative IDF for category {category_value!r}: {representative_idf!r}"
                )
            if normalised_category in normalised_map and normalised_map[normalised_category] != normalised_idf:
                raise ValueError(
                    f"Duplicate category key in representative_map after normalization: {category_value!r}"
                )
            normalised_map[normalised_category] = normalised_idf

        return normalised_map

    def _resolve_floor_area_representative_plan(
            self,
            representative_mode: str,
            representative_category: Optional[str],
            representative_map: Optional[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Resolve representative-IDF planning metadata for grouped floor-area calculation.

        Parameters
        ----------
        representative_mode : Any
            Representative loading strategy.
        representative_category : Any
            Grouping category name used for representative selection.
        representative_map : Any
            Custom mapping from category values to representative IDF names.

        Returns
        -------
        dict
            Representative plan with resolved category and IDF mappings.

        Usage
        -----
        Used internally by `set_building_floor_area` during floor-area resolution.

        Examples
        --------
        self._resolve_floor_area_representative_plan(representative_mode='by_idf_mapping_category', representative_category='building_type', representative_map=None)
        """

        available_categories = self._available_idf_mapping_categories()
        resolved_category = representative_category

        if representative_mode == 'by_idf_mapping_category':
            if not resolved_category:
                raise ValueError(
                    "representative_category must be provided when "
                    "representative_mode='by_idf_mapping_category'."
                )
        elif representative_mode == 'custom_map':
            if not resolved_category and len(available_categories) == 1:
                resolved_category = available_categories[0]
            if not resolved_category:
                raise ValueError(
                    "representative_category must be provided when representative_mode='custom_map'."
                )
        else:
            raise ValueError(f"Unknown representative_mode: {representative_mode}")

        if resolved_category not in available_categories:
            raise ValueError(
                f"Invalid representative_category={resolved_category!r}. "
                f"Available categories: {available_categories}"
            )

        idf_to_category, category_to_idfs = self._get_floor_area_idf_category_groups(
            representative_category=resolved_category,
            available_categories=available_categories,
        )

        if representative_mode == 'by_idf_mapping_category':
            category_to_representative = {
                category_value: idf_names[0]
                for category_value, idf_names in category_to_idfs.items()
            }
        else:
            normalised_map = self._normalise_representative_map(representative_map)
            expected_values = set(category_to_idfs.keys())
            provided_values = set(normalised_map.keys())
            missing_values = expected_values - provided_values
            unknown_values = provided_values - expected_values
            if missing_values or unknown_values:
                error_messages = []
                if missing_values:
                    error_messages.append(
                        f"missing category values: {self._format_representative_values(missing_values)}"
                    )
                if unknown_values:
                    error_messages.append(
                        f"unknown category values: {self._format_representative_values(unknown_values)}"
                    )
                raise ValueError(
                    f"Invalid representative_map ({'; '.join(error_messages)})."
                )

            available_idfs = sorted(idf_to_category.keys())
            category_to_representative = {}
            for category_value in category_to_idfs:
                representative_idf_name = normalised_map[category_value]
                if representative_idf_name not in idf_to_category:
                    raise ValueError(
                        f"Representative IDF '{representative_idf_name}' for category "
                        f"{category_value!r} was not found in outputs_param_simulation IDFs: {available_idfs}"
                    )
                if representative_idf_name not in category_to_idfs[category_value]:
                    expected_group = category_to_idfs[category_value]
                    raise ValueError(
                        f"Representative IDF '{representative_idf_name}' does not belong to category "
                        f"{category_value!r}. Expected one of: {expected_group}"
                    )
                category_to_representative[category_value] = representative_idf_name

        idf_to_representative = {
            idf_name: category_to_representative[category_value]
            for idf_name, category_value in idf_to_category.items()
        }
        all_idf_names = sorted(idf_to_representative.keys())
        representative_idf_names = sorted(set(idf_to_representative.values()))

        return {
            'representative_category': resolved_category,
            'all_idf_names': all_idf_names,
            'representative_idf_names': representative_idf_names,
            'idf_to_representative': idf_to_representative,
        }

    def set_building_floor_area(
            self,
            mode: Literal['all', 'occupied', 'air-conditioned', 'air-condicioned', 'custom', 'list']='all',
            zones_list: Union[list, Dict[str, list]]=None,
            custom_area: Union[str, float, Dict[str, Union[str, float]]]=None,
            representative_mode: Literal['all', 'by_idf_mapping_category', 'custom_map']='all',
            representative_category: Optional[str]=None,
            representative_map: Optional[Dict[str, str]]=None,
    ) -> Union[float, Dict[str, float]]:
        """Calculates or sets the floor area to be used for normalizing energy results (kWh/m2).

        If the results are of several IDFs and the session has the models of some of them only, as after joining
        sessions with ``merge``, those of the others are read from ``idf_backup_path``. The ones that are not there have
        no floor area, with a warning (until 2027-01-01, the area of the only model of the session was that of all the
        rows).

        :param mode: 'all' to use all Floor surfaces in the IDF.
                     'occupied' to use Floor surfaces in zones that have a People object.
                     'air-conditioned' to use Floor surfaces in zones served or controlled by HVAC objects.
                     'custom' to use the value provided in `custom_area`.
                     'list' to use Floor surfaces only in the zones specified in `zones_list`.
        :param zones_list: List of zone names for mode 'list', or a dict mapping each IDF to its list.
        :param custom_area: Float/string value for mode 'custom', or a dict mapping each IDF to its value.
        :param representative_mode: Strategy to reduce IDF loading when calculating areas.
            'all' keeps legacy behaviour.
            'by_idf_mapping_category' loads one deterministic representative IDF per
            category value in `representative_category`.
            'custom_map' uses `representative_map` (category_value -> representative_idf).
        :param representative_category: IDF category column name used to group IDFs.
            Must be one of the keys in `idf_mapping_rules` when representative_mode is
            not 'all'.
        :param representative_map: Explicit mapping for representative_mode='custom_map',
            with format {category_value: representative_idf}.
        
        Example::
        
            sim.set_building_floor_area(mode='air-conditioned')
            sim.set_building_floor_area(
                mode='air-conditioned',
                representative_mode='by_idf_mapping_category',
                representative_category='building_type',
            )
            sim.set_building_floor_area(
                mode='air-conditioned',
                representative_mode='custom_map',
                representative_category='building_type',
                representative_map={
                    'residential': 'Residential_A',
                    'office': 'Office_A',
                },
            )
        
        :return: the calculated or assigned floor area.
        
        Usage
        -----
        Use `AnalysisMixin.set_building_floor_area` within ACCIM parametric and optimisation workflows.
        """
        normalised_mode = str(mode).lower().replace('_', '-').strip()
        if normalised_mode == 'air-condicioned':
            normalised_mode = 'air-conditioned'

        normalised_representative_mode = self._normalise_representative_mode(representative_mode)
        valid_representative_modes = {'all', 'by_idf_mapping_category', 'custom_map'}
        if normalised_representative_mode not in valid_representative_modes:
            raise ValueError(
                f"Invalid representative_mode={representative_mode!r}. "
                f"Valid options are: {sorted(valid_representative_modes)}"
            )

        if normalised_mode == 'custom':
            if custom_area is None:
                raise ValueError("custom_area must be provided when mode='custom'")
            if not isinstance(custom_area, dict):
                self.building_floor_area = self._coerce_custom_floor_area(custom_area)
                return self.building_floor_area

        if normalised_representative_mode == 'all':
            (idf_names, buildings, not_found) = self._floor_area_models(given=normalised_mode == 'custom')

            print(
                f"  [info] Floor area calculation: total IDFs={len(idf_names)}, "
                f"representative IDFs loaded={len(idf_names)}."
            )

            areas = {}
            for idx, idf in enumerate(buildings):
                idf_name = idf_names[idx]
                areas[idf_name] = self._calculate_floor_area_for_idf(
                    idf=idf,
                    idf_name=idf_name,
                    idf_names=idf_names,
                    normalised_mode=normalised_mode,
                    zones_list=zones_list,
                    custom_area=custom_area,
                )

            print(f"  [info] Floor area mapping coverage: {len(areas)}/{len(idf_names) + len(not_found)} IDFs.")
            return self._set_and_return_building_floor_area(areas, not_found)

        representative_plan = self._resolve_floor_area_representative_plan(
            representative_mode=normalised_representative_mode,
            representative_category=representative_category,
            representative_map=representative_map,
        )
        all_idf_names = representative_plan['all_idf_names']
        representative_idf_names = representative_plan['representative_idf_names']
        idf_to_representative = representative_plan['idf_to_representative']

        representative_buildings = self._get_floor_area_buildings(requested_idf_names=representative_idf_names)
        representative_buildings_by_name = {
            self._get_floor_area_idf_name(idf, idx): idf
            for idx, idf in enumerate(representative_buildings)
        }
        missing_representatives = [
            name for name in representative_idf_names
            if name not in representative_buildings_by_name
        ]
        if missing_representatives:
            raise ValueError(
                f"Could not load representative IDF object(s): {sorted(missing_representatives)}"
            )

        print(
            f"  [info] Floor area calculation: total IDFs={len(all_idf_names)}, "
            f"representative IDFs loaded={len(representative_idf_names)}."
        )

        representative_areas = {}
        for representative_idf_name in representative_idf_names:
            representative_areas[representative_idf_name] = self._calculate_floor_area_for_idf(
                idf=representative_buildings_by_name[representative_idf_name],
                idf_name=representative_idf_name,
                idf_names=all_idf_names,
                normalised_mode=normalised_mode,
                zones_list=zones_list,
                custom_area=custom_area,
            )

        areas = {}
        for idf_name in all_idf_names:
            representative_idf_name = idf_to_representative[idf_name]
            areas[idf_name] = representative_areas[representative_idf_name]

        print(f"  [info] Floor area mapping coverage: {len(areas)}/{len(all_idf_names)} IDFs.")
        return self._set_and_return_building_floor_area(areas)

    @staticmethod
    def _normalizable_output_df_mapping() -> dict:
        """Return the canonical mapping between df_type tokens and dataframe attributes."""
        return {
            'parametric': 'outputs_param_simulation',
            'parametric_hourly': 'outputs_param_simulation_hourly',
            'parametric_daily': 'outputs_param_simulation_daily',
            'parametric_monthly': 'outputs_param_simulation_monthly',
            'parametric_runperiod': 'outputs_param_simulation_runperiod',
            'optimisation': 'outputs_optimisation',
            'optimisation_hourly': 'outputs_optimisation_hourly',
            'optimisation_daily': 'outputs_optimisation_daily',
            'optimisation_monthly': 'outputs_optimisation_monthly',
            'optimisation_runperiod': 'outputs_optimisation_runperiod',
        }

    def _stored_split_groups(self, df_key: str) -> dict:
        """Groups that ``split_by`` stored for the table ``df_key`` ({group: DataFrame}, or {}).

        get_hourly_df(split_by=...) stores the groups of the hourly table in
        ``outputs_*_hourly_by_category``, and get_output_df(split_by=...) those of the daily,
        monthly and runperiod tables in ``outputs_*_aggregated_by_category[frequency]``.
        """
        (source, _, frequency) = str(df_key).partition('_')
        if not frequency:
            return {}
        prefix = 'outputs_param_simulation' if source == 'parametric' else 'outputs_optimisation'
        if frequency == 'hourly':
            groups = getattr(self, f'{prefix}_hourly_by_category', None)
        else:
            groups = (getattr(self, f'{prefix}_aggregated_by_category', None) or {}).get(frequency)
        return groups if isinstance(groups, dict) else {}

    def _get_normalized_output_df_types(self) -> set:
        """Return/create the internal tracker of normalized dataframe types."""
        normalized_df_types = getattr(self, '_normalized_output_df_types', None)
        if not isinstance(normalized_df_types, set):
            normalized_df_types = set()
            self._normalized_output_df_types = normalized_df_types
        return normalized_df_types

    def _is_df_type_normalized(self, df_type: str) -> bool:
        """Check whether a specific output dataframe type has already been normalized."""
        return str(df_type) in self._get_normalized_output_df_types()

    def _invalidate_normalized_df_types(self, df_types: Optional[list] = None) -> None:
        """Invalidate normalization state for one or many dataframe types."""
        normalized_df_types = self._get_normalized_output_df_types()
        if df_types is None:
            normalized_df_types.clear()
        else:
            for df_type in df_types:
                normalized_df_types.discard(str(df_type))
        self._refresh_outputs_normalized_flag()

    def _refresh_outputs_normalized_flag(self) -> None:
        """Refresh the legacy global flag based on per-dataframe normalization state."""
        normalized_df_types = self._get_normalized_output_df_types()
        df_mapping = self._normalizable_output_df_mapping()
        loaded_df_types = []
        for (df_key, df_attr) in df_mapping.items():
            df = getattr(self, df_attr, None)
            if isinstance(df, pd.DataFrame) and (not df.empty):
                loaded_df_types.append(df_key)
        self.outputs_normalized = len(loaded_df_types) > 0 and all(
            (df_key in normalized_df_types) for df_key in loaded_df_types
        )

    @staticmethod
    def _is_energy_column(column: Any) -> bool:
        """Whether ``column`` is energy in J, which normalize_outputs() converts to kWh/m2 and the figures to kWh.

        A column with a unit in square brackets (an EnergyPlus output such as
        'Heating:Electricity [J](Hourly)') is energy only when its unit is J, never [C], [W],
        [%], etc.; that unit is the last pair of brackets, since the key of the output can have others
        ('OFFICE [A]:Zone Air System Sensible Heating Energy [J](Hourly)', which until 2026-12-31 was
        not energy). A meter without unit is energy when its resource is: 'Heating:Electricity' and
        'Diesel:Facility' are in J, and 'Water:Facility' (m3) and 'CO2:Facility' (kg), which until
        2026-12-31 were taken for energy, are not. Any other column without unit (an objective, for
        instance) is energy when its name has the word heating, cooling, energy, electricity, gas or
        facility, with capitals or without them ('HVAC energy', which until 2026-12-29 was not
        converted), unless its words say that it is another magnitude or another unit: a rate
        ('Cooling Coil Total Cooling Rate', in W), a ratio, a cost, a column in kWh, and, if the
        name has none of the words of energy proper (energy, electricity, gas, consumption), a
        temperature, a setpoint, a humidity, a number of hours... ('Zone Thermostat Cooling
        Setpoint Temperature', 'Hours outside the heating season'). The words in capitals of a name
        that is not all in capitals are those of its zone ('People Occupant Count_HEATING ROOM')
        and do not count. Columns already in kWh/m2 are never converted again.
        """
        name = str(column)
        unit = _unit_match(name)
        if unit is not None:
            return unit.group(1) == 'J'
        text = name.lower()
        magnitude = text if name.isupper() else re.sub(r'[A-Z]{2,}(?![a-z])', ' ', name).lower()
        if _OTHER_UNITS.search(text) or _NOT_ENERGY_WORDS.search(magnitude):
            return False
        resource = _meter_resource(name)
        if resource is not None:
            return resource in _ENERGY_RESOURCES
        if not _ENERGY_COLUMN_WORDS.search(magnitude):
            return False
        return bool(_ENERGY_WORDS.search(magnitude)) or not (_HOURS_WORDS.search(text) or _AVERAGED_WORDS.search(text))

    @staticmethod
    def _normalised_name(column: Any) -> str:
        """The name of an energy column once normalize_outputs() has converted it to kWh/m2."""
        name = str(column)
        unit = _unit_match(name)
        if unit is None or unit.group(1) != 'J':
            return name + '_kWh/m2'
        return f'{name[:unit.start()]}[kWh/m2]{name[unit.end():]}'

    def _column_of_output(self, name: str, columns) -> Optional[str]:
        """The column of a table of results that has an output of the problem: that with its name, or with the one that
        normalize_outputs() gave it; None without them."""
        return next((column for column in (name, self._normalised_name(name)) if column in columns), None)

    def _floor_area_divisors(self, idf_labels: Optional[pd.Series], area_attr: Any, table_name: str):
        """Divisor(s) that convert the energy of each row from J to kWh/m2.

        3.6e6 times the floor area of the IDF of each row (see ``_floor_areas_of_rows``, which
        explains the arguments and raises a ValueError when the areas cannot be applied).
        """
        return 3600000.0 * _floor_areas_of_rows(idf_labels, area_attr, table_name)

    def _energy_normalisation_plan(self, df: pd.DataFrame, area_attr: Any, table_name: str):
        """Energy columns of ``df`` and the divisors that convert them to kWh/m2 (None if it has none).

        The ValueError of ``_floor_areas_of_rows`` is raised here, before anything is converted.
        """
        parameters = params_dicts.study_parameter_names(self, df)
        energy_cols = [
            col for col in df.columns
            if col not in parameters and self._is_energy_column(col) and pd.api.types.is_numeric_dtype(df[col])
        ]
        if not energy_cols:
            return None
        divisors = self._floor_area_divisors(df['idf'] if 'idf' in df.columns else None, area_attr, table_name)
        return (energy_cols, divisors)

    def _warn_energy_columns_not_converted(self, df: pd.DataFrame, table_name: str) -> None:
        """Tell the energy columns of ``df`` that ``_energy_normalisation_plan`` leaves out, and why."""
        parameters = params_dicts.study_parameter_names(self, df)
        reasons = []
        for col in dict.fromkeys(df.columns):
            if col in parameters or not self._is_energy_column(col):
                continue
            if list(df.columns).count(col) > 1:
                reasons.append(f"'{col}' (several columns have this name)")
            elif not pd.api.types.is_numeric_dtype(df[col]):
                reasons.append(f"'{col}' (its values are not all numbers)")
        if reasons:
            warnings.warn(
                f'normalize_outputs does not convert these energy columns of {table_name}, which stay in their units '
                f"(J) beside those in kWh/m2: {', '.join(reasons)}.",
                UserWarning,
                stacklevel=find_stack_level(),
            )

    @staticmethod
    def _convert_energy_columns(df: pd.DataFrame, energy_cols: list, divisors) -> None:
        """Divide the energy columns of ``df`` in place by ``divisors`` and rename them to kWh/m2."""
        # divisors is either a pd.Series (per-row, when area is a dict) or a float (uniform)
        if isinstance(divisors, float):
            for col in energy_cols:
                df[col] = df[col] / divisors
        else:
            for col in energy_cols:
                def safe_divide(val, div):
                    if isinstance(val, list):
                        return [v / div for v in val]
                    return val / div
                df[col] = [safe_divide(val, div) for val, div in zip(df[col], divisors)]

        new_columns = {col: AnalysisMixin._normalised_name(col) for col in energy_cols}
        # In place, as the division above (the caller keeps the table)
        df.columns = [new_columns.get(col, col) for col in df.columns]

    def normalize_outputs(self, df_types: list=None):
        """
        Normalizes energy-related columns in the specified dataframes by dividing them
        by the building floor area (and converting from Joules to kWh).
        The results are saved in-place, and the legacy `self.outputs_normalized`
        flag is refreshed from per-dataframe normalization tracking.

        Energy columns are those in J (EnergyPlus outputs such as
        'Heating:Electricity [J](Hourly)') and those without unit whose name refers
        to energy, with capitals or without them (meters and objectives such as
        'Heating:Electricity' or 'HVAC energy'); the parameters of
        the study, whatever their name, the meters of water and of emissions
        ('Water:Facility' in m3, 'CO2:Facility' in kg) and the columns with another unit
        ([C], [W], [%], ..., or kWh in the name) are left as they are. With one floor area
        per IDF, each row is divided by the area of the IDF in its 'idf' column.
        The groups that ``split_by`` stored for these dataframes
        (``outputs_*_hourly_by_category`` and ``outputs_*_aggregated_by_category``)
        are normalized with them.

        The converted columns are renamed with their unit ('Heating:Electricity_kWh/m2',
        'Heating:Electricity [kWh/m2](Hourly)'), which tells the figures that they are in
        kWh/m2 when the table is saved and loaded in another session. A total in kWh/m2 added
        to the table needs the unit in its name too ('Total energy [kWh/m2]').

        :param df_types: A list of strings specifying which dataframes to normalize.
            Options include: 'parametric', 'parametric_hourly', 'parametric_daily',
            'parametric_monthly', 'parametric_runperiod',
            'optimisation', 'optimisation_hourly', 'optimisation_daily',
            'optimisation_monthly', 'optimisation_runperiod'.
            If None, all available dataframes will be normalized.
        :raises ValueError: if an IDF of a table (or of one of its groups) has no floor
            area in building_floor_area, or if a table has no 'idf' column and the IDFs
            have different floor areas. That table and its groups are then left unchanged
            and are not marked as normalized.

        Usage::

            Call this method after `set_building_floor_area(...)` and after simulation
            outputs have been generated.

        Example::

            sim.set_building_floor_area(mode='all')
            sim.normalize_outputs(df_types=['parametric', 'optimisation'])
        """
        area_attr = getattr(self, 'building_floor_area', None)
        if area_attr is None or area_attr == {}:
            raise ValueError('building_floor_area is not set. Please call set_building_floor_area() first.')
            
        df_mapping = self._normalizable_output_df_mapping()
        normalized_df_types = self._get_normalized_output_df_types()

        if df_types is None:
            df_types = list(df_mapping.keys())
        else:
            df_types = [str(df_key) for df_key in df_types]
        
        for df_key in df_types:
            df_attr = df_mapping.get(df_key)
            if not df_attr:
                continue

            if df_key in normalized_df_types:
                print(f'  [info] {df_attr} is already normalized. Skipping.')
                continue
                
            df = getattr(self, df_attr, None)
            if df is None or df.empty:
                continue

            # The divisors of the table and of its split_by groups are all computed before
            # converting any of them, so a ValueError leaves them all unchanged.
            groups = self._stored_split_groups(df_key)
            try:
                plan = self._energy_normalisation_plan(df, area_attr, df_attr)
                group_plans = [] if plan is None else [
                    (group, self._energy_normalisation_plan(group, area_attr, f'the group {name!r} of {df_attr}'))
                    for (name, group) in groups.items()
                ]
            except ValueError:
                self._refresh_outputs_normalized_flag()
                raise
            self._warn_energy_columns_not_converted(df, df_attr)
            if plan is None:
                continue

            self._convert_energy_columns(df, *plan)
            for (group, group_plan) in group_plans:
                if group_plan is not None:
                    self._convert_energy_columns(group, *group_plan)
            in_groups = f' and in its {len(groups)} split_by groups' if groups else ''
            print(f'  [info] Normalized {len(plan[0])} energy columns in {df_attr}{in_groups}.')
            normalized_df_types.add(df_key)
            
        self._refresh_outputs_normalized_flag()

    def run_sensitivity_analysis(
            self,
            method: Optional[Literal['sobol', 'morris']] = None,
            calc_second_order: bool = True,
            num_resamples: int = 100,
            conf_level: float = 0.95,
            print_to_console: bool = False,
            parallel: bool = False,
            n_processors: Optional[int] = None,
            keep_resamples: bool = False,
            seed: Optional[int] = None,
            scaled: bool = False,
            num_levels: Optional[int] = None,
    ) -> dict:
        """
        Runs Sensitivity Analysis on the results of a parametric simulation using SALib.

        Since accim 1.2.0, the results say the sampling of their plan (``outputs_param_simulation.attrs['sampling']``,
        which ``sampling_sobol`` and ``sampling_morris`` write in the plan and ``run_parametric_simulation`` copies;
        the Pickle and JSON files of the results keep it). The method and the number of levels are then those of the
        plan, and a ``ValueError`` is raised if another method, another number of levels or
        ``calc_second_order=False`` is asked for, or if the plan was drawn with another sampling: SALib would analyse
        such results without an error, and the indices would mean nothing. It is raised too if the results have not
        as many rows as that plan for each building and weather file (pandas keeps the attrs in the rows chosen from
        the results, which are not those of the plan). The results that do not say their sampling (those of a plan
        made without those methods, of a CSV file or of accim before 1.2.0) are analysed with the arguments of the
        call, and so are some rows of the results of a plan that SALib can analyse on their own (the first
        trajectories of a plan of Morris, for instance) once ``attrs['sampling']`` is deleted from them.

        The analysis takes the ranges of the parameters from the problem of the session (``set_parameters``,
        ``set_output_readers`` and ``set_problem``). A session that only loaded the results
        (``load_outputs_parametric``) lacks it, and a ``ValueError`` says so (since accim 1.2.0): call those three
        methods in it, as before the simulations, before or after loading the results.
        
        :param method: 'sobol' or 'morris'. By default (None), that of the sampling of the plan; 'sobol' if the
            results do not say it. It must be that of the sampling of the plan.
        :param calc_second_order: Sobol only. Calculate second-order sensitivities (the plans of ``sampling_sobol``
            have the rows that they need, and are analysed with them).
        :param num_resamples: number of resamples used for confidence intervals.
        :param conf_level: confidence interval level.
        :param print_to_console: print SALib results directly to console.
        :param parallel: Sobol only. Perform analysis in parallel.
        :param n_processors: Sobol only. Number of parallel processes when parallel=True.
        :param keep_resamples: Sobol only. Store intermediate resampling results.
        :param seed: random seed used by SALib.
        :param scaled: Morris only. Scale elementary effects by X/Y standard deviation.
        :param num_levels: Morris only. Number of grid levels used by sampling_morris. By default (None), that of
            the plan; 4 if the results do not say it.
        :return: a dictionary mapping each output name (that of the problem, also if ``normalize_outputs`` converted
            its column to kWh/m2) to its SALib analysis results. An output that is empty in some simulations, such as
            one that only some of the IDFs have, is left out, with a warning.

        Usage::

            Run this method after `run_parametric_simulation(...)` with a compatible
            SALib sampling workflow.

        Example::

            sim.sampling_morris(num_samples=50)
            sim.run_parametric_simulation(...)
            sa = sim.run_sensitivity_analysis()
        """
        if getattr(self, 'last_run_type', None) != 'parametric':
            raise ValueError('Sensitivity Analysis can only be run after a parametric simulation. Please ensure you run run_parametric_simulation() first.')
        if getattr(self, 'outputs_param_simulation', None) is None or self.outputs_param_simulation.empty:
            raise ValueError('You must run run_parametric_simulation before running sensitivity analysis.')
        try:
            from SALib.analyze import sobol, morris
        except ImportError:
            raise ImportError('SALib is required for Sensitivity Analysis. Install it with: pip install SALib')
        df = self.outputs_param_simulation
        # The method, the levels of Morris and the second-order indices of Sobol are those of the sampling of the plan,
        # when the results say it (since accim 1.2.0): another analysis of them is refused
        (method, num_levels, calc_second_order) = sampling_plans.sensitivity_arguments(
            sampling_plans.sampling_of(df),
            method=method,
            num_levels=num_levels,
            calc_second_order=calc_second_order,
            default_method='sobol',
        )
        case_columns = [column for column in ('idf', 'epw') if column in df.columns and df[column].nunique() > 1]
        if case_columns:
            warnings.warn(
                f'The sensitivity analysis takes the results of several values of {case_columns} as those of one plan, '
                'so its indices mix the effect of the parameters with the differences between those cases. To analyse '
                'each case, use run_sensitivity_analysis_by_epw, with data_filter to choose the IDF.',
                UserWarning,
                stacklevel=find_stack_level(),
            )
        problem = self._get_salib_problem()
        # ... and the results must be those of all the rows of that plan
        sampling_plans.check_rows_of_results(df, problem['num_vars'])
        output_names = self.problem.names('outputs')
        # normalize_outputs renames the outputs in J that it converts
        columns = {output_name: self._column_of_output(output_name, df.columns) for output_name in output_names}
        if not any(columns.values()):
            raise ValueError(f'The results have none of the outputs of the problem ({list(output_names)}), so there is '
                             f'nothing to analyse. Their columns are {list(df.columns)}.')
        results = {}
        for output_name in output_names:
            if columns[output_name] is None:
                print(f'Warning: Output {output_name} not found in results DataFrame. Skipping.')
                continue
            Y = df[columns[output_name]].values.astype(float)
            empty = np.isnan(Y)
            failed = empty & (df['simulation_error'].notna().to_numpy() if 'simulation_error' in df.columns else False)
            if failed.any():
                raise ValueError(
                    f'{int(failed.sum())} of the {len(Y)} simulations failed (see the column simulation_error of the '
                    f'results), and the sensitivity analysis needs the results of the whole plan. The error of the '
                    f"first one: {df.loc[failed, 'simulation_error'].iloc[0]}. Call run_parametric_simulation again "
                    f'with resume_from_checkpoint=True to simulate them or, if it is their values that do not agree, '
                    f'draw a plan with other ranges of the parameters: they would fail again.')
            if empty.any():
                # SALib gives zeros for it (Sobol), as if none of the parameters changed it
                warnings.warn(
                    f"The sensitivity analysis leaves out the output '{output_name}', which is empty in "
                    f'{int(empty.sum())} of the {len(Y)} simulations. If only some of the IDFs have it, analyse each '
                    "of them: run_sensitivity_analysis_by_epw(data_filter={'include': {'idf': ...}}).", UserWarning,
                    stacklevel=find_stack_level())
                continue
            if method == 'sobol':
                try:
                    res = sobol.analyze(
                        problem,
                        Y,
                        calc_second_order=calc_second_order,
                        num_resamples=num_resamples,
                        conf_level=conf_level,
                        print_to_console=print_to_console,
                        parallel=parallel,
                        n_processors=n_processors,
                        keep_resamples=keep_resamples,
                        seed=seed,
                    )
                except ValueError as e:
                    raise ValueError(f'Error analyzing with Sobol. Make sure you generated samples with sampling_sobol(). Details: {e}')
            elif method == 'morris':
                try:
                    res = morris.analyze(
                        problem,
                        df[problem['names']].values.astype(float),
                        Y,
                        num_resamples=num_resamples,
                        conf_level=conf_level,
                        scaled=scaled,
                        print_to_console=print_to_console,
                        num_levels=num_levels,
                        seed=seed,
                    )
                except ValueError as e:
                    raise ValueError(f'Error analyzing with Morris. Make sure you generated samples with sampling_morris(). Details: {e}')
            else:
                raise ValueError(f'Unknown sensitivity analysis method: {method}')
            results[output_name] = res
        if not results:
            raise ValueError(f'The outputs of the problem ({list(output_names)}) have empty values in the results, so '
                             f'there is nothing to analyse.')
        self.sensitivity_results = results
        return results

    @staticmethod
    def _canonical_output_name(name: Any) -> str:
        """Canonicalize an output column name for robust fuzzy matching.

        Parameters
        ----------
        name : Any
            Raw IDF/object name or text to normalize.

        Returns
        -------
        str
            Normalized token used for output-column matching.

        Usage
        -----
        Called by `_resolve_output_columns` to match output names with tolerant normalization.

        Examples
        --------
        AnalysisMixin._canonical_output_name(name=...)
        """

        text = str(name).strip().lower()
        unit = _unit_match(text)
        if unit is not None:
            text = text[:unit.start()] + text[unit.end():]
        text = re.sub(r'kwh/m(?:2|\u00b2)', '', text)
        text = re.sub(r'_kwh[/_]?m2$', '', text)
        text = re.sub(r'[^a-z0-9]+', '', text)
        return text

    def _resolve_output_columns(self, output_names: list, available_columns: list, strict: bool=True) -> list:
        """Resolve requested output names against available dataframe columns.

        :param output_names: Output names requested by the optimisation/sensitivity
            workflow.
        :param available_columns: Actual dataframe columns available for lookup.
        :param strict: If True, raises `KeyError` when one or more outputs cannot be
            resolved. If False, unresolved outputs are skipped.
        :return: Ordered list of resolved column names.

        Usage::

            Called internally before MCDM or sensitivity post-processing to align
            problem output names with dataframe columns.

        Example::

            resolved = self._resolve_output_columns(
                output_names=['Total HVAC Energy'],
                available_columns=list(df.columns),
                strict=False,
            )
        """
        available_cols = [str(col) for col in available_columns]
        lower_lookup = {}
        canonical_lookup = {}
        for col in available_cols:
            lower_lookup.setdefault(col.lower(), []).append(col)
            canonical_lookup.setdefault(self._canonical_output_name(col), []).append(col)

        resolved = []
        used_columns = set()

        def _pick_column(candidates: list) -> Optional[str]:
            if len(candidates) == 0:
                return None
            if len(candidates) == 1:
                return candidates[0]
            not_used = [c for c in candidates if c not in used_columns]
            if len(not_used) >= 1:
                return not_used[0]
            return candidates[0]

        for output_name in output_names:
            requested = str(output_name).strip()
            chosen = None

            if requested in available_cols:
                chosen = requested

            if chosen is None:
                chosen = _pick_column(lower_lookup.get(requested.lower(), []))

            if chosen is None:
                variants = [f'{requested}_kWh/m2', f'{requested} [kWh/m2]', self._normalised_name(requested)]
                for variant in variants:
                    if variant in available_cols:
                        chosen = variant
                        break
                    chosen = _pick_column(lower_lookup.get(variant.lower(), []))
                    if chosen is not None:
                        break

            if chosen is None:
                prefix_matches = [
                    col for col in available_cols
                    if col.lower().startswith(requested.lower())
                ]
                chosen = _pick_column(prefix_matches)

            if chosen is None:
                canonical = self._canonical_output_name(requested)
                chosen = _pick_column(canonical_lookup.get(canonical, []))

            if chosen is None:
                suggestions = difflib.get_close_matches(requested, available_cols, n=3, cutoff=0.45)
                if strict:
                    if suggestions:
                        raise KeyError(
                            f"Could not resolve output column '{requested}'. Suggestions: {suggestions}"
                        )
                    raise KeyError(
                        f"Could not resolve output column '{requested}'. Available columns: {available_cols}"
                    )
                continue

            resolved.append(chosen)
            used_columns.add(chosen)

        if strict and len(resolved) != len(output_names):
            raise KeyError('Could not resolve all output columns in optimisation results.')

        return resolved

    def get_best_compromise_solution(
            self,
            method: Literal['knee_point', 'topsis'] = 'topsis',
            weights: list = None,
            separate_by_epw: Optional[bool] = None,
            separate_by_idf: Optional[bool] = None,
    ) -> pd.DataFrame:
        """
        Identifies the best compromise solution of each Pareto front.

        The non-dominated solutions of each EPW (and of each IDF, when the fronts are separated
        by IDF) form a separate front, so the method is applied to each front, as in
        ``plot_best_compromise_solutions``, and the result has one row per front.

        The solutions without a value in some objective are left out, with a warning. ``run_optimisation`` does not mark
        them as Pareto-optimal, but results of other origin can. Until 2026-12-31, the first solution of their front was
        the best one, whatever it was, with an empty score.

        :param method: The MCDM method to use. 'knee_point' (closest distance to Utopia point) or 'topsis'.
        :param weights: A list of weights for each objective, used only in 'topsis'.
            If None, equal weights are applied. Must match the number of objectives.
        :param separate_by_epw: whether each EPW has its own front. If None, the value is taken
            from ``outputs_optimisation.attrs['pareto_separate_by_epw']`` (fallback: True).
        :param separate_by_idf: whether each IDF has its own front. If None, the value is taken
            from ``outputs_optimisation.attrs['pareto_separate_by_idf']`` (fallback: False).
        :return: A pandas DataFrame with the best compromise solution of each front, with the
            column 'distance_to_utopia' (knee point) or 'topsis_score' (TOPSIS) of that front.

        Usage::

            Call this method after `run_optimisation(...)` when `outputs_optimisation`
            contains Pareto-optimal rows.

        Example::

            best = sim.get_best_compromise_solution(method='topsis', weights=[0.5, 0.5])
            best_seville = best[best['epw'] == 'Seville']
        """
        if getattr(self, 'last_run_type', None) != 'optimisation':
            raise ValueError('MCDM best compromise solutions can only be evaluated after an optimisation simulation. Please ensure you run run_optimisation() first.')
        if getattr(self, 'outputs_optimisation', None) is None or self.outputs_optimisation.empty:
            raise ValueError('No optimization results found. Run optimization first.')
        pareto_df = self.outputs_optimisation[self.outputs_optimisation['pareto-optimal'] == True].copy()
        if pareto_df.empty:
            raise ValueError('No Pareto optimal solutions found in outputs_optimisation.')
        if method not in ('knee_point', 'topsis'):
            raise ValueError(f'Unknown MCDM method: {method}')
        output_names = names_in_the_results(self, 'outputs', 'optimisation', 'get_best_compromise_solution')
        resolved_output_names = self._resolve_output_columns(output_names, list(pareto_df.columns))
        valid = valid_rows(pareto_df[resolved_output_names])
        if not valid.all():
            empty = [name for name in resolved_output_names if not valid_rows(pareto_df[name]).all()]
            if not valid.any():
                raise ValueError(f'None of the {len(valid)} Pareto-optimal solutions has a value of all the objectives:'
                                 f' {empty} is empty in some or in all of them.')
            warnings.warn(f'The choice of the best compromise leaves out {int((~valid).sum())} of the {len(valid)} '
                          f'Pareto-optimal solutions, without a value of {empty}.', UserWarning,
                          stacklevel=find_stack_level())
            pareto_df = pareto_df[valid]
        attrs = getattr(self.outputs_optimisation, 'attrs', None) or {}
        # As their names: of the problem or, in a session that only loaded results, what these say
        minimize_outputs = attrs.get('minimize_outputs') if only_loaded_results(self) and 'outputs_names' in attrs \
            else getattr(self.problem, 'minimize_outputs', None)
        if minimize_outputs is None:
            minimize_flags = [True] * len(resolved_output_names)
        else:
            minimize_flags = [m if m is not None else True for m in minimize_outputs]
        if method == 'topsis':
            if weights is None:
                weights = np.ones(len(resolved_output_names)) / len(resolved_output_names)
            else:
                if len(weights) != len(resolved_output_names):
                    raise ValueError(f'Length of weights ({len(weights)}) must match number of outputs ({len(resolved_output_names)}).')
                weights = np.array(weights) / np.sum(weights)

        if separate_by_epw is None:
            separate_by_epw = attrs.get('pareto_separate_by_epw', True)
        if separate_by_idf is None:
            separate_by_idf = attrs.get('pareto_separate_by_idf', False)
        group_cols = []
        if separate_by_epw and 'epw' in pareto_df.columns:
            group_cols.append('epw')
        if separate_by_idf and 'idf' in pareto_df.columns:
            group_cols.append('idf')
        if group_cols:
            fronts = [front_df for (_, front_df) in pareto_df.groupby(group_cols, sort=False, dropna=False)]
        else:
            fronts = [pareto_df]

        best_rows = [
            self._best_compromise_in_front(
                front_df=front_df,
                method=method,
                weights=weights,
                output_columns=resolved_output_names,
                minimize_flags=minimize_flags,
            )
            for front_df in fronts
        ]
        return pd.concat(best_rows)

    @staticmethod
    def _best_compromise_in_front(
            front_df: pd.DataFrame,
            method: str,
            weights,
            output_columns: list,
            minimize_flags: list,
    ) -> pd.DataFrame:
        """Return the best compromise solution of one Pareto front.

        Parameters
        ----------
        front_df : pd.DataFrame
            Non-dominated solutions of one front.
        method : str
            'knee_point' or 'topsis'.
        weights : Any
            Normalized TOPSIS weights of the objectives (unused by the knee point).
        output_columns : list
            Objective columns.
        minimize_flags : list
            Whether each objective is minimized.

        Returns
        -------
        pd.DataFrame
            One row: the chosen solution, with 'distance_to_utopia' or 'topsis_score'.

        Usage
        -----
        Internal helper of ``get_best_compromise_solution``.

        Examples
        --------
        best = self._best_compromise_in_front(front_df, 'knee_point', None, ['f1', 'f2'], [True, True])
        """
        front_df = front_df.copy()
        obj_values = front_df[output_columns].values.astype(float)
        if method == 'knee_point':
            mins = obj_values.min(axis=0)
            maxs = obj_values.max(axis=0)
            ranges = maxs - mins
            ranges[ranges == 0] = 1.0
            norm_values = (obj_values - mins) / ranges
            utopia = np.zeros(len(output_columns))
            for (i, minimize) in enumerate(minimize_flags):
                if not minimize:
                    utopia[i] = 1.0
            distances = np.sqrt(np.sum((norm_values - utopia) ** 2, axis=1))
            front_df['distance_to_utopia'] = distances
            best_idx = np.argmin(distances)
            return front_df.iloc[[best_idx]].copy()
        sq_sum = np.sqrt(np.sum(obj_values ** 2, axis=0))
        sq_sum[sq_sum == 0] = 1.0
        topsis_norm = obj_values / sq_sum
        weighted_norm = topsis_norm * weights
        ideal_best = np.zeros(len(output_columns))
        ideal_worst = np.zeros(len(output_columns))
        for (i, minimize) in enumerate(minimize_flags):
            if minimize:
                ideal_best[i] = np.min(weighted_norm[:, i])
                ideal_worst[i] = np.max(weighted_norm[:, i])
            else:
                ideal_best[i] = np.max(weighted_norm[:, i])
                ideal_worst[i] = np.min(weighted_norm[:, i])
        d_best = np.sqrt(np.sum((weighted_norm - ideal_best) ** 2, axis=1))
        d_worst = np.sqrt(np.sum((weighted_norm - ideal_worst) ** 2, axis=1))
        denom = d_best + d_worst
        denom[denom == 0] = 1.0
        closeness = d_worst / denom
        front_df['topsis_score'] = closeness
        best_idx = np.argmax(closeness)
        return front_df.iloc[[best_idx]].copy()

    def run_sensitivity_analysis_by_epw(
            self,
            method: Optional[Literal['sobol', 'morris']] = None,
            out_dir: str = '.',
            calc_second_order: bool = True,
            num_resamples: int = 100,
            conf_level: float = 0.95,
            print_to_console: bool = False,
            parallel: bool = False,
            n_processors: Optional[int] = None,
            keep_resamples: bool = False,
            seed: Optional[int] = None,
            scaled: bool = False,
            num_levels: Optional[int] = None,
            subplot_order_mode: Literal['auto', 'alphabetical', 'ascending', 'descending', 'custom'] = 'auto',
            subplot_order_custom: Optional[dict] = None,
            subplot_order_case_sensitive: bool = False,
            data_filter: Optional[dict] = None,
            data_filter_case_sensitive: bool = False,
            data_filter_strict: bool = True,
            data_filter_on_empty: Literal['error', 'warn', 'ignore'] = 'error',
    ) -> dict:
        """
        Runs Sensitivity Analysis separately for each EPW found in
        ``outputs_param_simulation``, saves a CSV and a bar-chart PNG per EPW,
        and returns a nested dict ``{epw_label: SALib_results_dict}``.

        The results are also stored in ``self.sensitivity_results_by_epw``.

        Typical workflow::

            sim.sampling_morris(num_samples=50)
            sim.run_parametric_simulation(epws=['Seville.epw', 'Sydney.epw'], ...)
            sa = sim.run_sensitivity_analysis_by_epw(out_dir='results')

        :param method: ``'sobol'`` or ``'morris'``. By default (None), that of the sampling
            of the plan, which the results say since accim 1.2.0 (see ``run_sensitivity_analysis``);
            ``'morris'`` if they do not say it. It must be that of the sampling of the plan, and
            the results (after ``data_filter``), those of all its rows for each building and
            weather file: otherwise a ``ValueError`` is raised before any file is written. So is
            one if the session lacks the problem that holds the ranges of the parameters (a
            session that only loaded results: see ``run_sensitivity_analysis``).
        :param out_dir: directory where CSV and PNG files will be saved.
        :param calc_second_order: Sobol only. Forwarded to ``run_sensitivity_analysis``.
        :param num_resamples: forwarded to ``run_sensitivity_analysis``.
        :param conf_level: forwarded to ``run_sensitivity_analysis``.
        :param print_to_console: forwarded to ``run_sensitivity_analysis``.
        :param parallel: Sobol only. Forwarded to ``run_sensitivity_analysis``.
        :param n_processors: Sobol only. Forwarded to ``run_sensitivity_analysis``.
        :param keep_resamples: Sobol only. Forwarded to ``run_sensitivity_analysis``.
        :param seed: forwarded to ``run_sensitivity_analysis``.
        :param scaled: Morris only. Forwarded to ``run_sensitivity_analysis``.
        :param num_levels: Morris only. Forwarded to ``run_sensitivity_analysis``: by default
            (None), that of the plan.
        :param subplot_order_mode: Strategy used to order output subplots.
            Accepted values are ``'auto'``, ``'alphabetical'``, ``'ascending'``,
            ``'descending'``, and ``'custom'``.
        :param subplot_order_custom: Custom subplot order mapping passed when
            ``subplot_order_mode='custom'``.
        :param subplot_order_case_sensitive: Whether subplot ordering should respect
            case when comparing labels.
        :param data_filter: Optional filtering spec applied before per-EPW analysis.
        :param data_filter_case_sensitive: Whether text matching in ``data_filter``
            should be case-sensitive.
        :param data_filter_strict: If True, invalid filter keys/values raise errors.
        :param data_filter_on_empty: Behaviour when filtering produces no rows:
            ``'error'``, ``'warn'``, or ``'ignore'``.
        :return: nested dict ``{epw_label: {output_name: SALib_result}}``.

        Usage::

            Use this method after running a parametric simulation with multiple EPWs
            to obtain and export one sensitivity report per climate file.

        Example::

            sa_by_epw = sim.run_sensitivity_analysis_by_epw(
                method='morris',
                out_dir='results_sa',
                subplot_order_mode='alphabetical',
                data_filter={'include': {'building_type': ['residential']}},
            )
        """
        if getattr(self, 'last_run_type', None) != 'parametric':
            raise ValueError('Sensitivity Analysis by EPW can only be run after a parametric simulation. Please ensure you run run_parametric_simulation() first.')
        import matplotlib
        import matplotlib.pyplot as plt
        if getattr(self, 'outputs_param_simulation', None) is None or self.outputs_param_simulation.empty:
            raise ValueError('No parametric simulation results found. Run run_parametric_simulation before calling this method.')
        # The method and the levels of the plan, which the results say since accim 1.2.0 (run_sensitivity_analysis)
        (method, num_levels, calc_second_order) = sampling_plans.sensitivity_arguments(
            sampling_plans.sampling_of(self.outputs_param_simulation),
            method=method,
            num_levels=num_levels,
            calc_second_order=calc_second_order,
            default_method='morris',
        )
        # The ranges of the parameters, which SALib needs: a session without the problem that holds them (one that
        # only loaded results) is refused here, before a folder or a file is written
        problem = self._get_salib_problem()

        (filtered_outputs, _) = apply_data_filter(
            df=self.outputs_param_simulation,
            data_filter=data_filter,
            case_sensitive=data_filter_case_sensitive,
            strict=data_filter_strict,
            on_empty=data_filter_on_empty,
            context='run_sensitivity_analysis_by_epw',
        )
        # ... and the rows of that plan, for each building and weather file, after the filter
        sampling_plans.check_rows_of_results(filtered_outputs, problem['num_vars'])

        os.makedirs(out_dir, exist_ok=True)
        epw_labels = filtered_outputs['epw'].unique()
        results_by_epw = {}
        original_df = self.outputs_param_simulation

        def _parameter_names(res):
            # The results of the Morris analysis of SALib have the names of the parameters; those of Sobol do not
            return list(res['names']) if 'names' in res else list(self.problem.names('inputs'))

        for epw_label in epw_labels:
            raw_tag = str(epw_label).strip()
            if raw_tag.lower().endswith('.epw'):
                raw_tag = os.path.splitext(os.path.basename(raw_tag))[0]
            epw_tag = re.sub(r'[^A-Za-z0-9_.-]+', '_', raw_tag).strip('_') or 'unknown_epw'
            self.outputs_param_simulation = filtered_outputs[filtered_outputs['epw'] == epw_label].copy()
            try:
                sa_results = self.run_sensitivity_analysis(
                    method=method,
                    calc_second_order=calc_second_order,
                    num_resamples=num_resamples,
                    conf_level=conf_level,
                    print_to_console=print_to_console,
                    parallel=parallel,
                    n_processors=n_processors,
                    keep_resamples=keep_resamples,
                    seed=seed,
                    scaled=scaled,
                    num_levels=num_levels,
                )
            finally:
                # The results of the session are those of all the weather files again, also if the analysis stops
                self.outputs_param_simulation = original_df
            results_by_epw[epw_label] = sa_results
            rows = []
            if method == 'sobol':
                for (output_name, res) in sa_results.items():
                    for (param, s1, st) in zip(_parameter_names(res), res['S1'], res['ST']):
                        rows.append({'epw': epw_tag, 'output': output_name, 'parameter': param, 'S1': round(float(s1), 4), 'ST': round(float(st), 4)})
                x_labels = ('S1 (first-order)', 'ST (total-order)')
                bar_keys = ('S1', 'ST')
                y_label = 'Sobol Index'
                title_prefix = 'Sobol Sensitivity'
                bar_colours = ('#457b9d', '#e63946')
                ylim = (0, 1)
            else:
                for (output_name, res) in sa_results.items():
                    for (param, mu, mu_star, sigma) in zip(_parameter_names(res), res['mu'], res['mu_star'], res['sigma']):
                        rows.append({'epw': epw_tag, 'output': output_name, 'parameter': param, 'mu': round(float(mu), 4), 'mu_star': round(float(mu_star), 4), 'sigma': round(float(sigma), 4)})
                x_labels = ('mu* (importance)', 'sigma (interactions)')
                bar_keys = ('mu_star', 'sigma')
                y_label = 'Morris Index'
                title_prefix = 'Morris Sensitivity'
                bar_colours = ('#457b9d', '#e63946')
                ylim = None
            sa_df = pd.DataFrame(rows)
            fname_csv = os.path.join(out_dir, f'results_sa_{method}_{epw_tag}.csv')
            sa_df.to_csv(fname_csv, index=False)
            print(f'  SA ({method}) results saved: {fname_csv}')
            output_names_sa = list(sa_results.keys())
            subplot_orders = resolve_subplot_orders(
                dimension_values={'col': output_names_sa},
                mode=subplot_order_mode,
                custom=subplot_order_custom,
                case_sensitive=subplot_order_case_sensitive,
                context='run_sensitivity_analysis_by_epw',
            )
            if 'col' in subplot_orders:
                order_lookup = {label: idx for (idx, label) in enumerate(subplot_orders['col'])}
                output_names_sa = sorted(output_names_sa, key=lambda name: order_lookup[name])

            n_outputs = len(output_names_sa)
            (fig, axes) = plt.subplots(1, n_outputs, figsize=(6 * n_outputs, 5), squeeze=False)
            width = 0.35
            for (ax_idx, output_name) in enumerate(output_names_sa):
                res = sa_results[output_name]
                ax_sa = axes[0][ax_idx]
                x = np.arange(len(_parameter_names(res)))
                vals_a = np.abs(res[bar_keys[0]])
                vals_b = np.abs(res[bar_keys[1]])
                ax_sa.bar(x - width / 2, vals_a, width, label=x_labels[0], color=bar_colours[0], alpha=0.85)
                ax_sa.bar(x + width / 2, vals_b, width, label=x_labels[1], color=bar_colours[1], alpha=0.85)
                ax_sa.set_xticks(x)
                ax_sa.set_xticklabels(_parameter_names(res), rotation=30, ha='right', fontsize=9)
                ax_sa.set_ylabel(y_label, fontsize=10)
                ax_sa.set_title(f'{title_prefix} — {output_name}\n[{epw_tag}]', fontsize=10)
                ax_sa.legend(fontsize=8)
                if ylim:
                    ax_sa.set_ylim(*ylim)
                ax_sa.axhline(0, color='k', lw=0.5)
            plt.tight_layout()
            fname_plot = os.path.join(out_dir, f'plot_sa_{method}_{epw_tag}.png')
            plt.savefig(fname_plot, dpi=300, bbox_inches='tight')
            plt.close()
            print(f'  SA ({method}) plot saved: {fname_plot}')
        self.sensitivity_results_by_epw = results_by_epw
        return results_by_epw

    def run_clustering(self, n_clusters: int=3, cluster_by: str='parameters', pareto_only: bool=True, out_dir: str='.'):
        """Cluster simulation solutions into design families using KMeans.

        Parameters
        ----------
        n_clusters : Any
            Number of clusters for KMeans.
        cluster_by : Any
            Feature family used for clustering ('parameters' or 'objectives').
        pareto_only : Any
            Whether to use only Pareto-optimal rows when clustering.
        out_dir : Any
            Directory where result files are saved.

        Returns
        -------
        pd.DataFrame
            The clustered rows of the results (the Pareto-optimal ones with ``pareto_only``) with their
            cluster in the column 'Cluster_ID'. Those of the simulations that failed, and those without a value in
            some of the parameters or the objectives that make the clusters, are left out, with a warning that says
            how many (until 2026-12-31, the first ones without a message, and the others were an error of
            scikit-learn: 'Input X contains NaN'). The stored results are not changed.

        Usage
        -----
        Call after a parametric/optimisation run to segment solutions by design similarity.

        Examples
        --------
        clusters = self.run_clustering(n_clusters=3, cluster_by='parameters', pareto_only=True, out_dir='results')
        """

        if pareto_only and getattr(self, 'last_run_type', None) != 'optimisation':
            raise ValueError('Clustering with pareto_only=True requires an optimisation simulation. Please ensure you run run_optimisation() first, or set pareto_only=False.')
        if getattr(self, 'last_run_type', None) not in ['parametric', 'optimisation']:
            raise ValueError('Clustering requires either a parametric or optimisation simulation to be run first.')
        import os
        import pandas as pd
        from sklearn.cluster import KMeans
        from sklearn.preprocessing import StandardScaler
        import matplotlib.pyplot as plt
        # The results of the last run: with pareto_only=False, those of a parametric run too
        table = 'outputs_param_simulation' if self.last_run_type == 'parametric' else 'outputs_optimisation'
        df = getattr(self, table, None)
        if df is None or df.empty:
            raise ValueError(f'There are no results to cluster in {table}.')
        os.makedirs(out_dir, exist_ok=True)
        df = df.copy()
        n_failed = 0
        if 'simulation_error' in df.columns:
            # The simulations that failed have no objectives (and are never Pareto-optimal)
            failed = df['simulation_error'].notna()
            n_failed = 0 if pareto_only else int(failed.sum())
            df = df[~failed].copy()
        if pareto_only:
            df = df[df['pareto-optimal']].copy()
            if df.empty:
                raise ValueError('No Pareto-optimal solutions found to cluster.')
        if cluster_by == 'parameters':
            features = names_in_the_results(self, 'inputs', self.last_run_type, 'run_clustering')
        elif cluster_by == 'objectives':
            # (normalize_outputs renames those in J that it converts)
            features = [self._column_of_output(name, df.columns) or name for name in names_in_the_results(
                self, 'outputs', self.last_run_type, 'run_clustering')]
        else:
            raise ValueError("cluster_by must be 'parameters' or 'objectives'.")
        missing_cols = [f for f in features if f not in df.columns]
        if missing_cols:
            raise KeyError(f'Missing features in DataFrame for clustering: {missing_cols}')
        # KMeans needs all the values: an output can be empty in some rows, such as one that only some of the IDFs have
        empty = df[features].isna() | df[features].isin([np.inf, -np.inf])
        n_empty = int(empty.any(axis=1).sum())
        if n_failed or n_empty:
            n_rows = n_failed + len(df)
            df = df[~empty.any(axis=1)].copy()
            why = ' and '.join(
                [f'{n_failed} whose simulation failed (see the column simulation_error)'] * bool(n_failed)
                + [f'{n_empty} without a value of {[name for name in features if empty[name].any()]}'] * bool(n_empty))
            if df.empty:
                raise ValueError(f'There is nothing to cluster in the {n_rows} rows of the results: {why}.')
            warnings.warn(f'run_clustering leaves out {n_rows - len(df)} of the {n_rows} rows of the results: {why}.',
                          UserWarning, stacklevel=find_stack_level())
        epw_labels = df['epw'].unique()
        df['Cluster_ID'] = -1
        for epw_label in epw_labels:
            of_epw = df['epw'] == epw_label
            X = df.loc[of_epw, features].values
            if len(X) < n_clusters:
                print(f'[!] Warning: Not enough points in {epw_label} to form {n_clusters} clusters.')
                df.loc[of_epw, 'Cluster_ID'] = 0
                continue
            scaler = StandardScaler()
            X_scaled = scaler.fit_transform(X)
            kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
            # By its rows, since the results of two sessions put together can have repeated labels in their index
            df.loc[of_epw, 'Cluster_ID'] = kmeans.fit_predict(X_scaled)
        df['Cluster_ID'] = df['Cluster_ID'].astype(int)
        csv_path = os.path.join(out_dir, 'results_clustering.csv')
        df.to_csv(csv_path, index=False)
        print(f'  Clustering complete. Results saved: {csv_path}')
        return df

    @staticmethod
    def _solutions_to_simulate(solutions: pd.DataFrame) -> pd.DataFrame:
        """The different solutions of a table, whose labels in the index name them: numbered if some are repeated, as
        in the results of two sessions put together, since two solutions would have the same name."""
        solutions = solutions.drop_duplicates()
        return solutions if solutions.index.is_unique else solutions.reset_index(drop=True)

    def run_robustness_analysis(self, optimal_solutions_df: pd.DataFrame, epws_robustness: list, out_dir: str='.', normalize_per_m2: bool=False):
        """Evaluate selected solutions across alternative EPW files to assess robustness.

        Before the first simulation, a warning names the models whose design days are much milder than some of their
        weather files (:class:`accim.sim.design_days.DesignDaysWarning`, since 2027-01-01): EnergyPlus sizes the HVAC
        systems of a model with its design days, whatever the weather file is.

        Parameters
        ----------
        optimal_solutions_df : Any
            Dataframe with selected solutions to be re-evaluated. With several IDFs loaded, its column
            'idf' says the model of each solution; without that column, the first IDF is used.
        epws_robustness : Any
            List of EPW paths used in robustness checks.
        out_dir : Any
            Directory where result files are saved.
        normalize_per_m2 : Any
            Whether to normalize energy metrics by floor area.

        Returns
        -------
        pd.DataFrame
            Dataframe containing robustness results across EPWs, with a row for each solution and EPW. The column
            'Robustness_EPW' has the name of the weather file, or its path if a file of another folder has the same
            name; 'Solution_ID' is ``Sol_`` and the label of the solution in the index of ``optimal_solutions_df`` (its
            number, if that index has repeated labels). A simulation that fails does not stop the others: its outputs
            are empty (NaN), and the column 'simulation_error', which the results only have then, says why.

        Usage
        -----
        Call after selecting candidate solutions to compare their stability under multiple climates.

        Examples
        --------
        robustness = self.run_robustness_analysis(optimal_solutions_df=best_df, epws_robustness=['Seville.epw', 'Sydney.epw'], out_dir='results')
        """

        if getattr(self, 'last_run_type', None) not in ['parametric', 'optimisation']:
            raise ValueError('Robustness analysis requires either a parametric or optimisation simulation to be run first.')
        if only_loaded_results(self):
            raise ValueError('The robustness analysis simulates the solutions, and this session only has loaded '
                             'results: give it the outputs, the parameters and the problem of their study first '
                             '(set_output_readers(), set_parameters() and set_problem()).')
        import os
        import glob
        import pandas as pd
        import matplotlib.pyplot as plt
        import seaborn as sns
        from accim.parametric_and_optimisation.file_cleanup import created_since, epw_label, paths_in, remove_paths
        unit_str = 'kWh/m2' if normalize_per_m2 else 'kWh'
        if normalize_per_m2:
            area_attr = getattr(self, 'building_floor_area', None)
            if not area_attr:
                print('[!] normalize_per_m2 is True but building_floor_area is not set. Call set_building_floor_area() first. Falling back to kWh.')
                unit_str = 'kWh'
                normalize_per_m2 = False
        os.makedirs(out_dir, exist_ok=True)
        input_names = list(self.problem.names('inputs'))
        buildings = list(getattr(self, 'buildings', None) or [getattr(self, 'building', None)])
        by_name = {self._get_floor_area_idf_name(b, i): b for (i, b) in enumerate(buildings)}
        if 'idf' in optimal_solutions_df.columns:
            names = optimal_solutions_df['idf'] if len(buildings) > 1 else optimal_solutions_df['idf'].dropna()
            labels = names.map(self._normalise_floor_area_idf_name)
            unknown = sorted(set(names[~labels.isin(list(by_name))].astype(str)))
            # The results of one IDF are those of the only model of the session, whatever its name is, but they may be
            # of several IDFs since a merge
            if unknown and (len(buildings) > 1 or len({*labels, *self._idfs_of_the_results()}) > 1):
                raise ValueError(f"The column 'idf' of optimal_solutions_df names IDFs that are not loaded: {unknown}. "
                                 f'The loaded ones are {list(by_name)}: analyse the solutions of each IDF in a session '
                                 "with its model, or leave the column 'idf' out to simulate them with the first one.")
        if 'idf' in optimal_solutions_df.columns and len(buildings) > 1:
            # Each solution is simulated with its own model
            df_params = self._solutions_to_simulate(optimal_solutions_df[input_names + ['idf']])
            labels = df_params['idf'].map(self._normalise_floor_area_idf_name)
            # Copies of the models: the evaluators add to them the outputs that they lack (see run_optimisation)
            cases = [(name, {'building': copy.deepcopy(by_name[name])}, df_params.loc[labels == name, input_names])
                     for name in dict.fromkeys(labels)]
        else:
            df_params = self._solutions_to_simulate(optimal_solutions_df[input_names])
            cases = [(None, {'building': copy.deepcopy(getattr(self, 'building', None))}, df_params)]
        warn_mild_design_days((name or self._get_idf_identifier(building, 0), building, epws_robustness)
                              for (name, building) in [(name, model['building']) for (name, model, _) in cases])
        print(f'Starting Robustness Analysis: {len(df_params)} solutions across {len(epws_robustness)} alternative EPWs.')
        results_list = []
        first_error = None
        file_names = {epw: ntpath.basename(epw) for epw in epws_robustness}
        # The simulation folders of other runs in out_dir are not deleted
        simulation_folders = os.path.join(glob.escape(out_dir), 'BESOS_Output*')
        existing_paths = paths_in(*glob.glob(simulation_folders))
        for epw in epws_robustness:
            # The path of the files of two folders with the same name: with it, they would be one climate
            of_other_folders = list(file_names.values()).count(file_names[epw]) > 1
            epw_tag = epw_label(epw if of_other_folders else file_names[epw])
            print(f'  Evaluating robustness against EPW: {epw_tag}...')
            from accim.sim.accis import units_from_table

            for (idf_name, model, solutions) in cases:
                evaluator = self.set_evaluator(epw=epw, out_dir=out_dir, **model)
                for (k, label) in enumerate(solutions.index):
                    solution = solutions.iloc[[k]]
                    try:
                        # BESOS writes each model with eppy before simulating it: as the idf_writer of the simulation
                        # says
                        with units_from_table(self.idf_writer):
                            outputs = evaluator.df_apply(solution, keep_input=True, keep_dirs=False)
                        # BESOS gives numbers, not names, to the columns of the constraints
                        numbers = [column for column in outputs.columns if isinstance(column, int)]
                        if numbers:
                            outputs = outputs.rename(columns=dict(zip(numbers, self.problem.names('constraints'))))
                    except Exception as error:  # noqa: BLE001 (the others go on, as those of a parametric study)
                        first_error = first_error or error
                        outputs = solution.assign(**dict.fromkeys(self.problem.names('outputs'), np.nan),
                                                  simulation_error=_error_text(error))
                    if idf_name is not None:
                        outputs['idf'] = idf_name
                    outputs['Robustness_EPW'] = epw_tag
                    outputs['Solution_ID'] = f'Sol_{label}'
                    results_list.append(outputs)
            remove_paths(created_since(existing_paths, *glob.glob(simulation_folders)))
        robustness_df = self._report_failed_simulations(pd.concat(results_list, ignore_index=True), first_error)
        heating_col = first_column_with(robustness_df.columns, 'Heating:Electricity')
        cooling_col = first_column_with(robustness_df.columns, 'Cooling:Electricity')
        if heating_col and cooling_col:
            if normalize_per_m2:
                if 'idf' in robustness_df.columns:
                    idf_labels = robustness_df['idf']
                else:
                    # set_evaluator() simulates every solution with self.building.
                    idf_labels = pd.Series(self._get_floor_area_idf_name(self.building, 0), index=robustness_df.index)
                divisors = self._floor_area_divisors(idf_labels, area_attr, 'the robustness results')
            else:
                divisors = 3600000.0
                
            energy = f'Total_Energy_{unit_str.replace("/", "_")}'
            robustness_df[energy] = (robustness_df[heating_col] + robustness_df[cooling_col]) / divisors
        # Before the figure, with which an error would lose all the simulations
        csv_path = os.path.join(out_dir, 'results_robustness.csv')
        robustness_df.to_csv(csv_path, index=False)
        print(f'  Robustness data saved: {csv_path}')
        if heating_col and cooling_col and robustness_df[energy].notna().any():
            plt.figure(figsize=(10, 6))
            sns.boxplot(x='Solution_ID', y=energy, data=robustness_df, color='lightblue')
            # Each climate has a colour, a marker and a place across the boxes: the colours alone are not enough for
            # every reader
            places = {solution: k for (k, solution) in enumerate(dict.fromkeys(robustness_df['Solution_ID']))}
            climates = list(dict.fromkeys(robustness_df['Robustness_EPW']))
            for (k, (climate, colour)) in enumerate(zip(climates, _group_colours(len(climates)))):
                # (matplotlib stops with the points of a climate without any value)
                of_climate = robustness_df[robustness_df['Robustness_EPW'] == climate].dropna(subset=[energy])
                across = 0.3 * (k / (len(climates) - 1) - 0.5) if len(climates) > 1 else 0
                plt.scatter([places[solution] + across for solution in of_climate['Solution_ID']], of_climate[energy],
                            color=colour, s=36, marker=GROUP_MARKERS[k % len(GROUP_MARKERS)], edgecolors='0.2',
                            linewidths=0.5, alpha=0.9, zorder=3, label=climate)
            plt.title('Robustness Analysis: Optimal Solutions under Weather Variations')
            plt.ylabel(f'Total HVAC Energy ({unit_str})')
            plt.xlabel('Candidate Solutions')
            plt.legend(title='Climate Scenario', bbox_to_anchor=(1.05, 1), loc='upper left')
            plt.tight_layout()
            fname_plot = os.path.join(out_dir, 'plot_robustness_analysis.png')
            plt.savefig(fname_plot, dpi=300, bbox_inches='tight')
            plt.close()
            print(f'  Robustness plot saved: {fname_plot}')
        return robustness_df
