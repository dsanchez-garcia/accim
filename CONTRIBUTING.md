# Contributing to accim

How to set up a development environment, run the tests and record a change. The conventions of the notes of the
project are in [notes/README.md](notes/README.md), and how the documentation is built and published, in
[docs/README.md](docs/README.md).

## Environment

- Python 3.11 or later for the whole suite (pythermalcomfort, which the comfort hooks use, needs it). The suite is
  run with Python 3.14, pandas 3 and NumPy 2.
- Install accim in editable mode, with the optional dependencies that the tests use, and pytest:

  ```
  python -m pip install -e ".[comfort,weather]" pytest
  ```

- EnergyPlus is needed only by the tests that read models with its IDD or simulate them: 25.1 for most of them;
  25.2, 26.1 and 26.2 for the rest. accim looks for it in `C:\EnergyPlusVx-y-z` (and the usual folders of the other
  operating systems) and in the folder of the environment variable `ACCIM_ENERGYPLUS_DIR`
  (`accim.energyplus.find_energyplus`). The tests that need a version that is not installed are skipped.

## Tests

- `python -m pytest` runs `tests/core` and `tests/parametric_and_optimisation` (about 2,900 tests). Many of them
  simulate, so with EnergyPlus installed the whole run takes hours.
- `python -m pytest -m "not energyplus"` leaves out the tests that need an EnergyPlus installation (those whose
  `skipif` names it; `tests/conftest.py` marks them): about 2,350 tests, in some 50 minutes on a desktop PC.
- One file: `python -m pytest tests/core/test_generation.py -q`.
- eppy keeps one IDD for the whole Python process. A selection of test files whose first model is of another
  EnergyPlus version than the others can fail with "eppy is already using the IDD": run those files on their own.
- The golden files pin the output IDFs of `AddAccis` (`tests/core/golden_master/golden`) and the tables of `Table`
  (`tests/core/golden/table`). After an intended change, write them again with `--update-golden` and check that
  their diff is only what was intended before keeping them:

  ```
  python -m pytest tests/core/test_golden_master.py tests/core/test_table_characterization.py --update-golden
  ```

- The numbered files of `tests/parametric_and_optimisation` and of `tests/parametric_and_optimisation_full_workflow`
  simulate whole studies; they are run by name.
- On Windows, a script that starts a process pool (the Python API backend, the parametric module) needs
  `if __name__ == '__main__':`. `run_ep()` with its default backend does not.

## Conventions

- English, in the code, the docstrings (reST), the tests and the notes.
- The library asks nothing with `input()`, except the confirmations of `AddAccis`, `run_ep` and `rename_epw_files`,
  which an argument answers. What a function needs and does not get is an error that names the value given and the
  valid choices.
- New code takes the folders and files that it works with as arguments, and deletes only what it created.
- A warning shows the line of the user, not one of accim: `warnings.warn(..., stacklevel=find_stack_level())`
  (`accim._stack_level`; `tests/core/test_warning_places.py` finds those without it).
- Each fix has a test that fails without it. The tests use `tmp_path`, no network and seeded random numbers.

## Recording a change

- `CHANGELOG.md`, under `[Unreleased]`: what a user will notice, in the sections Added, Changed, Fixed and Removed.
- `notes/work-log.md`: a short entry at its top (objective, affected files, finding or decision, validation, next
  step).
- A review of the code is written into `notes/code-review-2026-12-22.md` (what was read, the findings with their
  evidence, what was fixed and what was not covered), so that it is not repeated.

## Continuous integration

`.github/workflows/tests.yml` builds the distribution, installs it in a clean environment and runs the tests that
need no EnergyPlus installation, on each push to `master` and on each pull request.
