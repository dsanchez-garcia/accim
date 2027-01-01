# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Deprecated module of accim 0.x: use :mod:`accim.constants`. Its two lists keep working, with a
``DeprecationWarning`` each time that they are used:

- ``fullEPversionsList``, the EnergyPlus versions that accim supports and 'auto':
  :data:`accim.constants.SUPPORTED_ENERGYPLUS_VERSIONS`, without 'auto';
- ``epvers_space_objs``, the EnergyPlus versions with Space and SpaceList objects:
  :data:`accim.constants.ENERGYPLUS_VERSIONS_WITH_SPACES`."""

from accim._deprecation import warn_deprecated
from accim.constants import ENERGYPLUS_VERSIONS_WITH_SPACES, SUPPORTED_ENERGYPLUS_VERSIONS

__all__ = ['epvers_space_objs', 'fullEPversionsList']

#: The lists, and the name of the constant that replaces each one
_LISTS = {
    'fullEPversionsList': ([*SUPPORTED_ENERGYPLUS_VERSIONS, 'auto'], 'SUPPORTED_ENERGYPLUS_VERSIONS'),
    'epvers_space_objs': ([*ENERGYPLUS_VERSIONS_WITH_SPACES], 'ENERGYPLUS_VERSIONS_WITH_SPACES'),
}


def __getattr__(name):
    if name not in _LISTS:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    values, constant = _LISTS[name]
    warn_deprecated(f'accim.lists.{name}', f'accim.constants.{constant}')
    return values
