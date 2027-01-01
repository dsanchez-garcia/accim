# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The Python API of EnergyPlus (the package pyenergyplus of each EnergyPlus installation)."""

import ctypes
import sys
from pathlib import Path
from typing import Dict, Tuple

from accim.energyplus import find_energyplus

__all__ = ['MINIMUM_API_VERSION', 'load_energyplus_api']

#: The first EnergyPlus version whose API can read and write the variables of the EMS (getEMSGlobalVariableHandle)
MINIMUM_API_VERSION = (24, 2)


def _version_tuple(version: str) -> Tuple[int, int]:
    major, minor = str(version).split('.')[:2]
    return int(major), int(minor)


def _python_symbols() -> Dict[str, int]:
    """The address of each function and variable of the library of the Python of this process (python314.dll), by its
    name. In Windows only: they are read from the table of names in the header of that library."""
    base = sys.dllhandle

    def number(offset: int) -> int:
        return ctypes.c_uint32.from_address(base + offset).value

    header = number(0x3C) + 24
    # (the table is 16 bytes further in the libraries of 64 bits)
    exports = number(header + (112 if ctypes.c_uint16.from_address(base + header).value == 0x20B else 96))
    count, first = number(exports + 24), number(exports + 32)
    names = [ctypes.string_at(base + number(first + 4 * i)).decode('ascii') for i in range(count)]
    return {name: ctypes.cast(ctypes.pythonapi[name], ctypes.c_void_p).value for name in names
            if name.startswith(('Py', '_Py'))}


def _keep_numba_in_this_python() -> None:
    """Give numba the functions of the Python of this process, before the library of EnergyPlus is loaded in it.

    EnergyPlus brings the library of its own Python (python312.dll in EnergyPlus 25.1 to 26.2). What numba compiles
    calls the functions of Python by their names, which LLVM looks for in Windows in all the libraries of the
    process, and it found those of that other Python: the first function that numba compiled after loading the API (the
    first SET or PMV of pythermalcomfort, for instance) stopped the process with an access violation, unless Python
    was also 3.12 (the same library then). Found on 2026-12-31; it takes 0.15 s, most of them to import llvmlite.
    """
    if sys.platform != 'win32':
        return
    try:
        import llvmlite.binding as llvm
    except ImportError:
        return  # (numba is not installed)
    for name, address in _python_symbols().items():
        # numba gives the exceptions itself: it takes the objects, and these are the variables that point to them
        if not name.startswith('PyExc_'):
            llvm.add_symbol(name, address)


def load_energyplus_api(version: str):
    """Import pyenergyplus from the installation of an EnergyPlus version and return its EnergyPlusAPI object.

    A Python process can only load the API of one EnergyPlus version, since every version has a package
    named pyenergyplus. :func:`accim.sim.energyplus_api.run_simulations` runs each simulation in its own
    process, so it can run models of different versions.

    In Windows, it also gives numba (which pythermalcomfort uses) the functions of the Python of this process, before
    loading the library of EnergyPlus, which brings those of another Python.

    :param version: The EnergyPlus version, such as '25.1'.
    :raises ValueError: If the version is older than 24.2, whose API cannot read and write the variables of the EMS.
    :raises FileNotFoundError: If the version is not installed.
    :raises RuntimeError: If this process has already loaded the API of another version.
    """
    if _version_tuple(version) < MINIMUM_API_VERSION:
        raise ValueError(f'The Python API backend needs EnergyPlus 24.2 or later (whose API can read and write the '
                         f'variables of the EMS), and the model is of EnergyPlus {version}. Run it with the EMS '
                         f'backend, or update it with the transition programs of EnergyPlus '
                         f'(accim.utils.update_idf_version).')
    folder = find_energyplus(version)
    loaded = sys.modules.get('pyenergyplus')
    if loaded is not None:
        loaded_folder = Path(loaded.__file__).resolve().parent.parent
        if loaded_folder != folder.resolve():
            raise RuntimeError(
                f'This Python process has already loaded the Python API of the EnergyPlus in {loaded_folder}, and a '
                f'process can only load one version. Run the models of EnergyPlus {version} in another process '
                f'(accim.sim.energyplus_api.run_simulations runs each model in its own process).'
            )
    else:
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
        _keep_numba_in_this_python()
    from pyenergyplus.api import EnergyPlusAPI
    return EnergyPlusAPI()
