# DEVLOG

Internal development log for the repository.

## Tracking files

The repository tracks its work in four Markdown files:

- `CHANGELOG.md`: user-facing changes per release.
- `DEVLOG.md` (this file): internal log of completed technical work, with day-to-day notes (tests, decisions, blockers).
- `TODO.md`: active short-term tasks and priorities.
- `ROADMAP.md`: medium- and long-term initiatives.

Recommended flow: track active work in `TODO.md`, move completed outcomes to `DEVLOG.md`, and promote user-facing changes to `CHANGELOG.md` during release preparation.

## Conventions

- Add one entry per work block or PR.
- Use status: `done`, `in progress`, or `blocked`.
- Reference touched file paths, and issues and pull requests when available, in the format of the conventions of `TODO.md` (`#123` for this repository, `owner/repo#123` for others).
- Include a minimal verification step (tests, script, or manual check).
- Keep entries in reverse chronological order (most recent first).

## Entry template

```md
### YYYY-MM-DD
#### [status] Short title
- Context:
- Changes:
- Files:
- Verification:
- Next step:
```

## Entries

### 2026-12-14
#### [done] The verdicts of the author on the provisional choices of the sensitivity analysis, and `SALib>=1.4.8` in `setup.py` (branch `claude/parametric-set-setpoints`, #12)
- Context: the two entries of 2026-12-13 of `notes/decisions.md` (the sensitivity analysis that follows the sampling
  of its plan, and its error in a session that only loaded results) left 14 choices of the implementation marked
  provisional, and the question of a minimum version of SALib in `setup.py`. The author asked for a review of them
  ("Sí, prepáralo"), got 15 numbered points with a recommendation each, and accepted all of them ("Sí, todas",
  2026-12-14): the 14 choices stay as they are, and `setup.py` asks for a version of SALib (`notes/decisions.md`, the
  verdicts of 2026-12-14).
- What was read for the minimum version: the code of SALib at the tags of its repository on GitHub, on 2026-12-13 and
  2026-12-14 (the function `analyze` of `SALib.analyze.morris` at v1.4.7 and at v1.4.8, in two separate reads, which
  agree). Nothing of it was run.
  - `src/SALib/sample/sobol.py`, the sampler that `sampling_sobol` uses since accim 1.2.0, is not among the files of
    the tag v1.4.5, and is among those of v1.4.6, where its `sample` takes `calc_second_order` and `seed`.
    `SALib.sample.saltelli` of the SALib of the server says that it is deprecated since SALib 1.4.6.
  - `SALib.analyze.morris.analyze` has no argument `scaled` at the tags v1.4.6, v1.4.6.1 and v1.4.7, and has it at
    v1.4.8 (`scaled: bool = False`). accim 1.1.0 gave it that argument already (`run_sensitivity_analysis` of the tag
    `v1.1.0`), so its analysis of Morris needed SALib 1.4.8 too.
  - The other arguments that accim gives to the four functions (`SALib.sample.sobol.sample`,
    `SALib.sample.morris.sample`, `SALib.analyze.sobol.analyze` and `SALib.analyze.morris.analyze`) are in their
    signatures at v1.4.6.
  - The releases of SALib on PyPI after 1.4.4 (`pip index versions SALib`, 2026-12-14): 1.4.5, 1.4.6, 1.4.6.1, 1.4.7,
    1.4.8, 1.5.0, 1.5.1, 1.5.2 and 1.6.0. The server has 1.5.2. In its Python environment, only accim (the 1.1.0
    installed there) and besos (in its extra `complete`) require SALib, neither with a version.
- Changes:
  - `setup.py`: `'SALib'` is `'SALib>=1.4.8'` in `install_requires`, with a comment that says why.
  - `tests/parametric_and_optimisation/test_sampling_plans.py` (one new test, 24 now):
    `test_setup_asks_for_the_salib_whose_functions_take_the_arguments_of_accim` reads the requirement of `setup.py`
    (it must be `>=1.4.8`, and the installed SALib must meet it) and the keyword arguments of the four calls of accim
    to SALib from the code of its two modules, and checks that each one is an argument of the function of the
    installed SALib, with `scaled` and the `seed` of the sampler of Sobol among them. And a heading for the test of
    the comparators, which the tests of the entry below had left under theirs.
  - Docs: `docs/source/parametric_and_optimisation.rst` (a paragraph in *Sensitivity analysis*: the version of SALib
    that accim requires, and why).
  - `notes/decisions.md`: the verdicts, as an entry of 2026-12-14; the status of the two entries of 2026-12-13, which
    says that the author accepted their choices; and what the first of them said of `setup.py`.
  - `TODO.md`: a new entry, of what this change did not do (below).
- Not done: accim was not run with SALib 1.4.8 nor with SALib 1.6.0, which need a download and an installation apart
  from the Python environment of the server. The message of the review offered those runs as something for the author
  to ask for separately, and the author did not ask for them: they are the new entry of `TODO.md`. The release notes
  of SALib 1.4.8 on GitHub say nothing of `scaled` ("Bump version to 1.4.8"), and its changelog was not found at the
  address tried: the versions above are those of the code.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, besos 2.2.3, eppy
  0.5.69, SALib 1.5.2):
  - The new test with the `setup.py` of the commit before (a tree at that commit with the test file of this entry): 1
    failed, since the requirement has no version (`assert '' == '>=1.4.8'`), and the 23 other tests of the file
    passed. With the `setup.py` of this entry: 24 passed. Five pieces changed, one at a time, in a copy of the tree:
    `setup.py` without a version of SALib, as before; `setup.py` with `SALib>=1.4.6`, the version of the sampler of
    Sobol alone; a call of accim to SALib with an argument that its function does not take; the analysis of Morris
    without its argument `scaled`; and the sampler of Sobol called by a name that the test does not look for. Each one
    makes the new test fail.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2588 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 20 min 15 s: the 2588 tests of the entry below, each with its name, and the new
    one. Its 368 warnings are as many as those of the suite of the entry below. The copy had the code, the test, the
    documentation and the notes of this entry; after the copy was made, only these totals were written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the pandoc of `pypandoc_binary`
    on the `PATH`): exit 0 in 2 min 6 s, `build succeeded, 47 warnings.`; its log is that of the build of the entry
    below, line by line (without the folders of the copies). The page of the module has the new paragraph of
    *Sensitivity analysis*.

### 2026-12-13
#### [done] The sensitivity analysis of the results loaded in another session says what the session lacks (branch `claude/parametric-set-setpoints`, #12)
- Context: the entry of `TODO.md` "The sensitivity analyses of a session loaded from results: an error that says what
  the session lacks", which the second review of the change of the sensitivity analysis left (the entry below). The
  author decided it on 2026-12-13: of the two ways of its definition of done, the error that says what the session
  lacks, with a test and a sentence in the documentation; the bounds of the parameters are not kept with the results.
  How it is done is a set of choices of the implementation, provisional (`notes/decisions.md`). The entry leaves
  `TODO.md`.
- What was wrong, measured with the code of the commit before and the methods of the module (the sample model with
  three ranges of the setpoints of the SET as its parameters, a plan of Morris of 4 trajectories for two weather
  files, 32 rows, and a worker that simulates nothing):
  - In a session as the documentation loads the results (`ParametricSimulation()` and `load_outputs_parametric`), with
    their Pickle or JSON file, `run_sensitivity_analysis` and `run_sensitivity_analysis_by_epw` stopped with
    `AttributeError: 'MockProblem' object has no attribute 'inputs'`, the second one after it had made its folder,
    which stayed empty. With their CSV file, which keeps no names, both stopped with `AttributeError:
    'ParametricSimulation' object has no attribute 'problem'`. A session with its model that loads the results (the
    Pickle file) before its parameters are set stopped as the first one.
  - What those sessions lack is the problem of besos, from whose ranges accim takes the bounds for SALib
    (`_get_salib_problem`): `load_outputs_parametric` gives a session without a problem a stand-in with the names of
    the parameters and of the outputs alone, and none with a CSV file. Neither error said it.
  - With `set_parameters`, `set_output_readers` and `set_problem` called after the load in the session of the Pickle
    file, which has no model, and in the one with its model, both analyses ran and gave the indices of the session
    that simulated (mu* of 40, 30 and 0 for the heating energy); and so did a session made as that of the study that
    loaded the results afterwards, from the Pickle file and from the CSV file. The three methods left the results of
    the session without a model as they were loaded (the test of the module, below, checks it).
- Changes:
  - `accim/parametric_and_optimisation/main.py`: `_get_salib_problem`, which builds the problem of SALib for
    `sampling_sobol`, `sampling_morris` and the two analyses, raises a `ValueError` when the session has no problem of
    besos (none, or the stand-in). The error says that the samplings and the sensitivity analysis of Sobol and of
    Morris need the ranges of the parameters and that the session lacks the problem that holds them; that
    `set_problem()` makes it from the parameters of `set_parameters()` and the outputs of `set_output_readers()`, and
    that a session that only loads results has, at most, the names of their parameters and outputs; and that those
    three methods give it to the session, as before the simulations, with the loaded results left in place. The
    `AttributeError` of before is not shown behind it. The problem is read once, as before: besos gives a
    `DeprecationWarning` for each read of `Problem.inputs`.
  - `sampling_sobol` and `sampling_morris` called with the parameters set and before `set_problem()` get that error
    too (they stopped with the `AttributeError` of the problem that the session has not).
  - `accim/parametric_and_optimisation/analysis.py`: `run_sensitivity_analysis_by_epw` builds the problem of SALib
    before its filter, its count of the rows and its folder, so the refusal comes before anything is written. Its
    count of the rows takes the number of the parameters from that problem, as that of `run_sensitivity_analysis`
    does. It took it from the names of the inputs of the problem of the session without the building (the entry below,
    the second review), for the stand-in of a session loaded from the results of several buildings, which is now
    refused before the rows are counted; the plans still count so (`_drop_sampling_of_other_rows`, of
    `sampling_custom`, the m-n filter and `run_parametric_simulation`).
  - Docs: `docs/source/parametric_and_optimisation.rst` (a paragraph in *Sensitivity analysis*: what the analysis
    takes from the session, the error of a session that only loaded the results, and the two ways to analyse loaded
    results, which are the script of the study up to `set_problem()` with the results loaded in that session, or the
    three methods called after the load; and the paragraph of the table of results, which said that the loaded results
    can be analysed without simulating again, points to it). The docstrings of `run_sensitivity_analysis`,
    `run_sensitivity_analysis_by_epw`, `load_outputs_parametric` and `_get_salib_problem` say it too.
  - Tests. `tests/parametric_and_optimisation/test_sampling_plans.py` (two new ones, without EnergyPlus, and one
    changed; 23 now). `test_a_session_that_only_loaded_results_is_told_what_its_analysis_lacks`: a session as the
    documentation makes it loads the Pickle, the JSON and the CSV file of the results of a plan of Morris for two
    weather files; both analyses raise the error, which names the three methods and `load_outputs_parametric()` and
    has not the error of before behind it; that of each weather file makes no folder, and the session keeps its
    results; and with the problem of the study in the session, the indices of both analyses are those of the session
    that simulated. `test_the_samplings_of_a_session_without_its_problem_are_told_what_it_lacks`: the two samplings
    before the problem is set, and a plan once it is.
    `test_the_rows_of_a_session_loaded_from_the_results_of_two_buildings`, of the entry below, ended with the
    `AttributeError` of before as what stops the analysis of each weather file in that session: it ends now with the
    new error, no folder, and the analysis of the results of the two buildings once the session has the problem of the
    study. `tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py` (one new, with the methods of the
    module and the sample model, which needs the IDD of EnergyPlus 25.1 and simulates nothing):
    `test_the_sensitivity_analysis_of_the_results_loaded_in_another_session`, in which the session of the
    documentation is refused by both analyses, writes nothing, and, once `set_parameters`, `set_output_readers` and
    `set_problem` are called in it, keeps the results as it loaded them and gives the indices of the session that
    simulated; so do a session made as that of the study that loads the results, and one with its model that loads
    them first, is refused, and is given its parameters and its problem afterwards.
- Not done, and not tried: the other way of the entry of `TODO.md`, the bounds of the parameters kept with the
  results, so that a session that only loaded them could run the analysis. The analysis of loaded results in a session
  without a model was tried with the parameters of the setpoints of the SET alone. With two ranges of the custom model
  and two of the setpoints of the aPMV, only the three methods were tried in such a session, which then gives the
  problem of SALib with those ranges (it has no parameters type, so `set_parameters` does not check the names against
  one); the parameters of `additional_params` were not tried.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, besos 2.2.3, eppy
  0.5.69, SALib 1.5.2):
  - The three new tests and the changed one with the code of the commit before (a tree at that commit with the two
    test files of this entry): 4 failed, three with `AttributeError: 'MockProblem' object has no attribute 'inputs'`
    and that of the samplings with `AttributeError: 'ParametricSimulation' object has no attribute 'problem'`. With
    the code of this entry: 4 passed. Eight pieces of the change taken out or changed, one at a time (the new error,
    with the read of the problem alone; that of the session without a problem at all, with the stand-in alone refused;
    the three methods, out of the text of the error; the error of before, shown behind the new one; the folder of the
    analysis of each weather file, made before the refusal; its count of the rows as before, with the names of the
    inputs of the session, with which the stand-in passes and the folder is made; that count with one parameter more;
    and the results of the session, changed by the refusal): each one makes at least one of those four tests fail.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2587 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 22 min 52 s: the 2585 tests of the entry below, each with its name, and the 3 of
    this entry. Its 368 warnings are 3 more than those of the suite of the entry below: the `DeprecationWarning` of
    besos for `Problem.inputs`, which the analysis of each weather file now reads once more in each call, in two tests
    of the entry below (2 in that of the rows of that analysis, which did not read the problem before it refused, and
    1 in that of the analysis of each weather file of the setpoints of the SET; counted with each test alone, with the
    code of the commit before and with this one). The copy had the code, the tests and the documentation of this
    entry, and its notes; after the copy was made, only these totals and what the notes say of the three methods in a
    session without a model with the parameters of other types, tried while the suite ran, were written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the pandoc of `pypandoc_binary`
    on the `PATH`): exit 0 in 2 min 2 s, `build succeeded, 47 warnings.`; its log is that of the build of the entry
    below, line by line (without the folders of the copies). The page of the module has the new paragraph of
    *Sensitivity analysis* and the sentence of the paragraph of the table of results.

#### [done] The sensitivity analysis is that of the sampling of the plan, with a seed for its plans and `SALib.sample.sobol` (branch `claude/parametric-set-setpoints`, #12)
- Context: the entry of `TODO.md` "The sensitivity analysis: the sampling of each plan remembered, a seed for the
  plans of Morris, and `SALib.sample.sobol`", found on 2026-12-09 with the sensitivity analysis of the setpoints of
  the SET and decided by the author on 2026-12-13 (point 5 of the verdicts of the entry below): the sampling of the
  plan is remembered and `run_sensitivity_analysis` refuses the other method, `sampling_morris` takes a seed, and
  `sampling_sobol` moves from `SALib.sample.saltelli` to `SALib.sample.sobol`. How it is done is a set of choices of
  the implementation, provisional (`notes/decisions.md`). The entry leaves `TODO.md`, and a new one enters it, of the
  second review (below): the error of the sensitivity analyses of a session loaded from results without its
  parameters.
- What was wrong, measured (SALib 1.5.2; three parameters and the output x1 + 4·x2 + 0.5·x3², whose second parameter
  matters most; none of these analyses raises an error):
  - The results of a plan of Morris of 16 rows (4 trajectories) analysed as those of a plan of Sobol: first-order
    indices of 0.01, −0.12 and 1.43, and total ones of 0.01, 0.02 and 0.76.
  - Those of a plan of Sobol of 64 rows analysed as those of a plan of Morris: mu* of 5.72, 8.41 and 5.61 (1.0, 8.0
    and 0.667 with a plan of Morris).
  - Those of a plan of Morris of 4 levels analysed with `num_levels=6`: mu* of 1.111, 8.889 and 0.741.
  - Those of a plan of Sobol of two parameters with the rows of the second-order indices (48 rows) analysed with
    `calc_second_order=False`: total indices of 0.471 and 1.374, instead of 0.021 and 0.872.
- Changes:
  - `accim/parametric_and_optimisation/sampling_plans.py` (new): what a plan says of its sampling. `record_sampling`
    writes in the attrs of the DataFrame of a plan which sampling method drew it, and with which arguments
    (`plan.attrs['sampling']`, such as `{'method': 'morris', 'num_samples': 10, 'num_levels': 4, 'seed': 1}`; the
    numbers of numpy, as those of Python, which the JSON file of the results keeps as numbers); `sampling_of` reads it
    from a plan or from some results; `is_sensitivity_plan`; `sensitivity_arguments` gives the method, the number of
    levels and the second-order indices of the analysis of some results (those of their plan when they say it; those
    of the call otherwise) and raises the `ValueError` of the analyses that are refused; `merged_sampling`, for the
    results of two sessions put together; `plan_rows`, `rows_of_each_group`, `has_the_rows_of_its_plan` and
    `check_rows_of_results`, which count the rows of a table that says the sampling of a plan of Sobol or of Morris
    against those of that plan, for each building and weather file (`num_samples` × (2 × parameters + 2) for a plan of
    Sobol, and `num_samples` × (parameters + 1) for one of Morris; `number_of_parameters` counts those of a session,
    without its building and its weather file); and `seed_of_call`.
  - `accim/parametric_and_optimisation/main.py`. The sampling methods write the sampling of their plan in
    `parameters_values_df` (`sampling_custom` keeps what the DataFrame that it is given says).
    `sampling_sobol(num_samples, seed=None)` draws its plan with `SALib.sample.sobol.sample(problem, num_samples,
    calc_second_order=True, seed=seed)`, and `sampling_morris(num_samples, num_levels, seed=None)` gives its seed to
    SALib. `run_parametric_simulation` copies the sampling of the plan that it simulates to the attrs of its results
    (`outputs_param_simulation.attrs['sampling']`), which their Pickle and JSON files keep (`load_outputs_parametric`
    reads it with them; the CSV file has no place for it). The plan of the checkpoints keeps it: a resumed run that
    goes on with the plan of its checkpoint has the sampling of that plan, also when the same plan is given from a CSV
    file. `merge` gives the merged results what the analysis of both sessions needs (the method, and the number of
    levels or the rows of the second-order indices) when the two say it and it is the same, and no sampling otherwise.
    A plan that says the sampling of a plan of Sobol or of Morris and has not its rows is taken as one that does not
    say its sampling, with a warning (`_drop_sampling_of_other_rows`, in `sampling_custom`, in the m-n filter and in
    `run_parametric_simulation`). `sampling_morris` gives SALib a seed that is an integer of numpy as that of Python.
    The comparators of two runs (`compare_simulation_instances`, `compare_with` and the others) do not compare the
    sampling by default: their `ignore_attr_keys` is `['idf_backup_path', 'sampling']`.
  - `accim/parametric_and_optimisation/analysis.py`. `run_sensitivity_analysis(method=None, ..., num_levels=None)` and
    `run_sensitivity_analysis_by_epw(method=None, ..., num_levels=None)` take the method and the number of levels from
    the sampling of the plan of the results, and raise a `ValueError`, before any analysis (and before any file of the
    second one), for another method, for another number of levels, for `calc_second_order=False` with the results of a
    plan of `sampling_sobol`, for the results of a plan of `sampling_lhs`, `sampling_full_factorial` or
    `sampling_full_set`, and for the results that say the sampling of a plan of Sobol or of Morris and have not as
    many rows as that plan for each building and weather file (in the second method, after its `data_filter`). The
    results that do not say their sampling are analysed with the arguments of the call, with the defaults of before
    (`'sobol'` in the first method and `'morris'` in the second one; 4 levels). `run_sensitivity_analysis_by_epw` puts
    the results of all the weather files back in the session when the analysis of one of them stops.
  - What changes for a study: a call with the method and the number of levels of the plan gives what it gave.
    `run_sensitivity_analysis()` without a method after a plan of Morris gave the indices of Sobol of its rows (or the
    error of SALib, when their number did not fit), and gives now those of Morris; `run_sensitivity_analysis_by_epw()`
    without a method after a plan of Sobol analysed it as one of Morris, without an error (the rows of a plan of Sobol
    are always a whole number of trajectories), and analyses it now as one of Sobol. The plan of `sampling_sobol` has
    the same number of rows, but it is not that of accim 1.1.0 for the same `num_samples`, and without a seed it is
    another one in each call (it was always the same).
  - Docs: `docs/source/parametric_and_optimisation.rst` (*Sensitivity analysis*, rewritten, with an example; the table
    of the samplings, and a paragraph on the seeds, on what a plan says of its sampling and on the rows chosen from
    it; the example of the sensitivity analysis of the setpoints of the SET; the m-n filter; `compare_with`) and the
    new module in the page of the API (`docs/source/api/accim.parametric_and_optimisation.rst`). Notebook 05
    (*Sampling strategies and sensitivity analysis*): its plans have seeds, its analysis takes the method from the
    plan and shows the error of the other one, and its text no longer says that the analysis uses the settings of the
    last sampling method (it used the arguments of the call). It was run again with the code of this entry
    (`docs/prepare_parametric_notebooks.py run`: 59 s, without errors, with the 12 simulations of its plan of Morris
    of seed 1) and exported to its page of the documentation (`export`), whose other outputs are those of this run too
    (the page was that of a run of 2026-11-02, with accim 1.0.0 in its messages). The run had
    `PYTHONWARNINGS=ignore:IProgress not found` in its environment: the Python of the server has no ipywidgets, and a
    first run had the warning of tqdm about it in the output of its first cell, which the page did not have (that of
    notebook 11, of this pull request, has it).
  - Tests. `tests/parametric_and_optimisation/test_sampling_plans.py` (new, 21, without EnergyPlus; the outputs are a
    known function of the parameters): what each sampling method writes in its plan; the plans of a seed (those of
    SALib with that seed; another plan without one), and the plan of Sobol without the warning of
    `SALib.sample.saltelli`; the results of a plan of Morris of 16 rows and 6 levels, analysed as such without
    arguments (the indices of SALib with those arguments, digit by digit), and the errors of `method='sobol'` and of
    `num_levels=4`; those of a plan of Sobol, and the errors of `method='morris'` and of `calc_second_order=False`;
    the errors with the plans of the other samplings; the results that do not say their sampling, analysed with the
    arguments of the call and the defaults of before; the analysis of each weather file, with the method of the plan
    and its files; the arguments of the analysis of each sampling, and the sampling of two tables put together; the
    merged results of two sessions (`merge`, which had no test), and their analysis; and, with a worker that simulates
    nothing, `run_parametric_simulation`: its results say the sampling of the plan of the session or of the plan that
    it is given, their Pickle and JSON files keep it and the CSV file does not, and a resumed run has the sampling of
    the plan of its checkpoint, which the checkpoint of each run keeps for the next one. And, for the fixes of the
    review: a seed that is an integer of numpy; the rows of the plan of each sampling (those of the plans of SALib),
    counted for each building and weather file; the results without the rows of their plan (the 8 best ones, those
    without a row, and the results twice), refused, and analysed as before without their record; the analysis of each
    weather file, refused before any file for the results of a filter that removes rows of the plan, and the results
    of the session after the error of SALib for one file; the rows chosen from a plan, as a custom plan and in
    `run_parametric_simulation`, with their warning and without a sampling in their results; and the comparison of the
    results of a plan with those of the same plan read from its CSV file. And, for those of the second review: the
    first trajectories of a plan, refused with the way out that the error tells, and analysed without their record
    (the indices of SALib for those rows); the parameters of a session, counted without its building, and the rows of
    a categorical column; and a session of two buildings, whose plan and results have the rows of their sampling for
    each of them, also in the session that is loaded from its results. `test_mn_filter.py` (3 more: the plans of Sobol
    and of Morris, simulated whole, with 2 cases; the rows chosen from a plan of Morris, which are filtered; and the
    excluded rows of the plan before). `test_set_setpoints_sensitivity.py`: the plans of four of its tests have a seed
    (its two tests with EnergyPlus simulated another plan of Morris in each run, and simulate now that of a seed); the
    first of those two checks that the results of the simulations of the two processes say the sampling of their plan,
    analyses them without a method, and checks the error of the other one. `test_sensitivity_analysis_by_epw.py` makes
    its samples of Sobol with `SALib.sample.sobol`: the `DeprecationWarning` of `SALib.sample.saltelli` was among the
    warnings of the suite.
- A defect found and fixed with it: the m-n filter and the plans of the sensitivity analysis. With the filter set,
  `sampling_sobol` and `sampling_morris` warn that the filter is not applied, "because the sensitivity analysis needs
  the complete sample", and the documentation and the docstring of `set_mn_filter` say that those plans are not
  filtered. But `run_parametric_simulation` filtered every plan that it simulated, and `set_mn_filter` called after a
  sampling filtered the plan of the object: measured with three ranges (a slope from 0 to 0.7, an intercept from 5 to
  22.5 °C and an offset from 1 to 5 K) and the code of the commit before, 24 of the 64 rows of a plan of Sobol were
  left for the simulations, and 3 and 5 of the 16 of two plans of Morris. Their results were not those of a plan that
  SALib can analyse. No test covered it. Now the plans that say that `sampling_sobol` or `sampling_morris` drew them
  are left whole by both, with a warning (`_filter_plan_by_mn_filter`): with the plans of seed 1 of the new test, the
  64 rows of the plan of Sobol (40 of them outside the band) and the 16 of the plan of Morris (10 outside) are
  simulated. The same rows in a plan that does not say its sampling are filtered, as before (24 and 6 rows are left).
- An independent review of the change before its commit (a subagent of Claude Code that read the code and ran its own
  scripts, without changing anything) found five defects of it. All were reproduced, and they are fixed in this
  commit, each with a test that fails without its fix:
  - The rows chosen from a plan said its sampling. pandas keeps the attrs of a table in the tables made from it
    (measured with pandas 3.0.3: `iloc`, boolean indexing, `query`, `nsmallest`, `head`, `sort_values`, `sample`,
    `drop` and `groupby(...).head`), so every other row of a plan of Morris, or the best results of its simulations,
    said the sampling of the whole plan: the m-n filter left them whole ("the sensitivity analysis needs the complete
    sample"), their results said it too, and `run_sensitivity_analysis` analysed them without an error (the 8 best of
    the 16 results of a plan of Morris of seed 1 give mu* of 4.208, 1.417 and 0.917; the plan, 1.0, 8.0 and 0.667).
    Now the record of a plan of Sobol or of Morris tells how many rows the plan has for each building and weather
    file, and accim counts them where it reads the record: a plan with other rows is taken as one that does not say
    its sampling, with a warning (so the m-n filter is applied to it, and its results say no sampling), and the
    analysis of results with other rows raises a `ValueError`. Neither the order of the rows nor their values are
    checked.
  - The comparators of two runs compare the attrs of the two tables, but for the paths of the backups: the results of
    a plan and those of the same plan read from its CSV file (which the documentation advises to keep for the Latin
    hypercube), or those saved before this change, were reported as not equal, in both modes of the comparison. The
    sampling is now among the attrs that they do not compare by default, so they report what they reported before this
    change; `ignore_attr_keys=['idf_backup_path']` compares it.
  - `merge` gave the merged results the whole record when both sessions said the same, and two calls of a sampling
    without a seed draw two plans that say the same: the 32 rows of two plans of Morris said `num_samples: 4`. The
    merged results say now what their analysis needs, and nothing of the plan of either session.
  - A plan of Sobol or of Morris given as a custom plan left in `mn_filter_excluded_df` the rows that the filter had
    excluded from the plan before, which `plot_mn_filter` draws; `sampling_sobol` and `sampling_morris` left them too,
    before this change. Both reset them now.
  - `sampling_morris` with a seed that is an integer of numpy stopped with the error of SALib ("Unsupported seed type:
    <class 'numpy.int64'>"; its sampler of Sobol takes it): accim gives it that of Python.
  - One more, of before this change, fixed with them: `run_sensitivity_analysis_by_epw` left the session with the
    results of one weather file when the analysis of that file stopped. The refusals of this change are raised before
    its loop, and after an error of SALib for one file the session has the results of all of them again.
- A second independent review, of the change with those fixes (another subagent, which read the code and ran its own
  scripts without EnergyPlus, and changed nothing), found no defect in what the code calculates and no study that
  worked and does not now. Two of its comparisons were run again with the code of this commit: 54 calls of the two
  analyses with results that do not say their sampling (9 calls, three plans, one and two buildings) give the results,
  the errors and the files of the code of the commit before, but for the results of the session, put back now after an
  error (4 of them); and 28 studies without the samplings of Sobol and of Morris (the Latin hypercube, all the
  combinations, the m-n filter, custom plans, plans given to the simulation and resumed runs) have the same plans,
  results, warnings and excluded rows. What it found, all reproduced:
  - Fixed: the count of the rows took the building for a parameter in a session loaded from the results of several
    buildings (`load_outputs_parametric` gives it a problem that has `idf` among its inputs). With the results of a
    plan of Morris of 4 trajectories and three parameters, of two buildings, `run_sensitivity_analysis_by_epw` said
    that their plan has 20 rows for each building and weather file and that they have 16, "rows were removed or
    added", and the whole plan given to `sampling_custom` lost its record with the warning of the rows. The parameters
    are now counted without the building and the weather file (`sampling_plans.number_of_parameters`), and that
    analysis stops for what stopped it before this change: the problem of besos that such a session has not
    (`'MockProblem' object has no attribute 'inputs'`).
  - Fixed: the refusal of the results without the rows of their plan did not tell how to analyse the rows that SALib
    can analyse on their own. The first 10 trajectories of a plan of Morris of 20 (a study of its convergence) are
    refused as the 8 best results are, since only the number of the rows is counted; without the record, they are
    analysed with the arguments of the call. The error tells it now ("delete attrs['sampling'] from them"), and so do
    the documentation and the docstring of `run_sensitivity_analysis`.
  - Fixed, and not measured with another pandas: `rows_of_each_group` grouped the rows with the default of pandas for
    the categorical columns. Measured with pandas 3.0.3 and the rows of one of the two weather files of a table whose
    `epw` column is categorical: 16 rows with the default and with `observed=True`, and 16 and 0 with
    `observed=False`, which the review gives as the default of pandas before 3 (the server has no other pandas to
    measure it). The function asks for `observed=True`.
  - Documented: a plan of Sobol or of Morris that does not say its sampling (one read from a CSV file) is filtered by
    the m-n filter as any other plan of the user (12 of the 32 rows of one were simulated, and their results say no
    sampling), and the documentation and the docstring of `set_mn_filter` said that those plans are simulated whole,
    without that condition. They say it now.
  - Left as it is: a resumed run with the m-n filter set and the plan of the first run read from its CSV file. The
    filter prints what it leaves of the plan given ("12 of 13 (custom_slope, custom_intercept) combinations are
    outside the band and are not simulated; 6 rows remain"), and the run then goes on with the whole plan of the
    checkpoint, with the warning that says so ("accim is reusing the ORIGINAL sampling plan stored in the
    checkpoint"): its results are the 48 rows of the plan, with its sampling, without a new simulation. The message of
    the filter is about the plan given, not about the one that is simulated: the filter is applied before the
    checkpoint is read, and that order is not changed here.
  - `setup.py` asks for SALib without a minimum version, which was among the questions for the author already
    (`notes/decisions.md`).
  - For the author, in a new entry of `TODO.md` (nothing was changed): in a session loaded from results without its
    parameters, `run_sensitivity_analysis` stops with that error of the stand-in problem too, and the error does not
    say what the session lacks: the problem of besos, from whose ranges accim takes the bounds for SALib. Measured
    with the results of a plan of Morris of one and of two buildings, with the code of the commit before and with that
    of this one: both analyses stop there, and both run in a session that has its problem before the results are
    loaded (it keeps it). The documentation says that the loaded results can be analysed without simulating again, and
    it does not tell that condition.
- Measured for the change (2026-12-13; SALib 1.5.2, pandas 3.0.3, numpy 2.4.6):
  - pandas keeps the attrs of a DataFrame through `copy`, `loc`, `reset_index`, `rename`, boolean indexing, `assign`,
    `astype`, `drop_duplicates`, Pickle and `concat` of frames with the same attrs, and not through `merge`. The
    selections of the rows of a table keep them too (the first defect of the review, above).
  - `SALib.sample.saltelli.sample` gives the same plan in every call. `SALib.sample.sobol.sample` gives another one in
    each call without a seed, and the same one with the same seed; it warns when the number of samples is not a power
    of 2 ("The balance properties of Sobol' points require n to be a power of 2."), and without scrambling its first
    rows are the lower limits of the ranges. `SALib.sample.morris.sample` gives another plan in each call without a
    seed, and the same one with the same seed (with the seed 0 too); it refuses a seed that is an integer of numpy,
    which `SALib.sample.sobol.sample` takes. The docstring of `SALib.sample.saltelli` says that it is deprecated since
    SALib 1.4.6, and its warning, that it "will be removed in SALib 1.5.1" (the 1.5.2 of the server has it).
  - The indices of Sobol of the linear outputs of `test_the_indices_of_sobol_of_the_setpoints_of_the_set` (128 samples
    and three parameters, whose exact shares of the variance of the cooling energy are 0.6377, 0.3587 and 0.0036):
    with the plan of `SALib.sample.saltelli`, at most 0.0018 from them (0.0062 in the heating energy); with the plans
    of `SALib.sample.sobol` of the seeds 0 to 299, 0.0063 on average and at most 0.0430 (0.0056 and 0.0338 in the
    heating energy); with seed 1, that of the test, 0.0103 and 0.0102. The tolerance of the test (0.08) holds with the
    300 seeds.
  - `json.dump(..., default=str)` writes the attrs of the results in their JSON file: a number of numpy in the record
    would be read back as a text, so `record_sampling` writes those of Python.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, besos 2.2.3, eppy
  0.5.69, SALib 1.5.2):
  - The new tests with the code of the commit before (a tree at that commit with the four test files of this one): as
    they are, the new file is not collected (`ImportError`: there is no module `sampling_plans`). With the new module
    alone, next to the `main.py` and the `analysis.py` of before: 26 failed and 23 passed of the 49 tests of the four
    files. The 26 are 18 of the 21 tests of the new file (the other 3 are those of the functions of the module alone),
    the 4 new ones of the m-n filter, and the 4 tests of `test_set_setpoints_sensitivity.py` that give a seed to their
    samplings (its two with EnergyPlus among them, which stop before any simulation). Without the seed in 30 calls of
    the samplings of the tests (so that the missing argument is not all that fails), and without those two with
    EnergyPlus: 22 failed, those 18 and those 4, 1 of them for the argument `seed` and 21 for what they check
    (`KeyError: 'sampling'` in 10 of them, `KeyError: 'mu_star'`, the `ValueError` that is not raised or is another
    one, the warnings that are not given, the warning of `SALib.sample.saltelli`, and two other assertions). With the
    code of this entry: the four files, their 49 passed in 147 s, the two with EnergyPlus among them (their plans of
    seed 1). And 36 pieces of the new code taken out, one at a time (the copy of the sampling to the results, the
    three of the checkpoints, that of the merged results and what it keeps, the plans left whole by the m-n filter,
    the seeds given to SALib, two of the records of the plans, the arguments of the analysis of each weather file,
    three of the refusals and the numbers of numpy of a record; and, of the fixes of the review, the three counts of
    the rows of a plan and the plan that a session without parameters leaves as it is, the two counts of the rows of
    the results, four pieces of the count, the two resets of the excluded rows, the seed of numpy, the attrs that the
    comparators do not compare, and the results put back after an error; and, of those of the second review, the
    building left out of the parameters, in the function and in the two places that count them, the way out that the
    error tells, and the rows of a categorical column, with `observed=False` in the place of `observed=True`, since
    without the argument the pandas of the server counts the same): each one makes a new test fail. That of the plan
    of the checkpoints did not at first, and the test of the resumed run has one more run for it.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2584 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 20 min 44 s: the 2560 tests of the entry below, each with its name, and the 25 of
    this entry (the 21 of `test_sampling_plans.py` and the 4 of `test_mn_filter.py`). The copy had the code, the tests
    and the documentation of this entry, and its notes; after the suite, only these totals and the new entry of
    `TODO.md`, with what this entry and that of `notes/work-log.md` say of it, were written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the pandoc of `pypandoc_binary`
    on the `PATH`): exit 0 in 2 min 8 s, `build succeeded, 47 warnings.`; its log is that of the build of the entry
    below, line by line (without the folders of the copies), but for the numbers of the lines of four warnings of
    before (the `Unexpected indentation` of the docstrings of `set_mn_filter`, which has four more lines above it, and
    of `compare_simulation_instances`, which has two more) and for the lines of the highlighting of the code (one
    more, that of the new module, and the percentages of 30 others).

#### [done] The verdicts of the author on the provisional choices of #12 and on the questions of `TODO.md` (branch `claude/parametric-set-setpoints`, #12)
- Context: the work of the pull request left 14 entries of `notes/decisions.md` (2026-12-09 to 2026-12-12) with 115
  numbered points marked as provisional, five entries of November with provisional parts, and 18 entries of `TODO.md`,
  13 of them with a question for the author. The author asked for help to take those decisions ("necesito que me
  ayudes a tomar las decisiones"); Claude Code gave them the whole list as 22 points with a recommendation for each
  one, and they answered "Sí, todas".
- Changes (the notes, a docstring and a sentence of the documentation; no code):
  - `notes/decisions.md`: the entry of the verdicts of 2026-12-13, and the status of the 14 entries of December and of
    the five of November, which now say that the author accepted them.
  - `TODO.md`: ten entries leave the file (below); those of the sensitivity analysis (now a task: the author decided
    its three changes), of the notebook of the setpoints of the SET (what is left: the author reads its page) and of
    the report to eppy (its draft) are rewritten; that of the relative humidity that the hooks read has the status of
    that day.
  - `notes/BORRADOR_issue_eppy_EpBunch_repr_2026-12-13.md` (new): the draft of the issue for eppy, for the author to
    send.
  - `notes/questions.md`: the paragraph of the answers of that day.
  - `CHANGELOG.md`: eight entries of *Unreleased* no longer call their choices provisional.
    `accim/sim/ems/static_setpoints.py`: its docstring, the same. `docs/source/4_detailed use.md` (4.2.7): the limiter
    of each time of the day is no longer "an entry of `TODO.md`".
- The entries that leave `TODO.md`, with their outcome (the verdicts of `notes/decisions.md`, by their numbers):
  - *F2: a limiter of the drift of the setpoints of each time of the day*: not done (15); case (v) of the validation
    study has been aside since 2026-11-19.
  - *E4: `morph_epws(engine='java')` with the versions 3 and 4 of the Future Weather Generator*: not checked (16);
    `engine='pyfwg'` runs them.
  - *The parameters of the schedules of the People objects by season with `'apmv setpoints'` and `'epmv setpoints'`*:
    not done (12), until a study needs them.
  - *The schedules of the People objects in the zones with several People objects*: nothing changed (13).
  - *The slope of the fallback of the EMS of the setpoints of the SET: one number for the whole simulation*: it stays
    (4).
  - *Comfort standard 24 in `AddAccis`*: its zones stay without applicability limits (8), and `AddAccis` does not
    request the outputs that check 4 needs (9).
  - *The time of the simulations with the hooks, after the faster SET: what is left*: left as it is (14).
  - *The objectives of the comfort of the SET: what is left*: the simulations of `run_parametric_simulation` do not
    take the readers (10), and the timesteps in which a zone passes a limit of the causal band count as out of it (2).
  - *The parametric study of the GUI with the setpoints of the hooks: the results of the comfort of the SET*: not in
    the tab (11).
  - *The outputs with a schedule of their own in the results of a study*: besos is left as it is (6), and the three
    choices of the reader of accim are confirmed (7).
- Checked on that day, for the recommendations:
  - `SetAppLimits` (`accim/sim/ems/program_lines.py`) has branches for the custom model (99), for comfort standards 1
    to 21 and, from the comfort standards defined by their data, for 23: those without one (ESP CTE, 0; INT ISO 7730,
    22; and comfort standard 24) get the limits of its `else`, 50.
  - The RDD file of the sample model with EnergyPlus 25.1: `Zone Mean Air Humidity Ratio` and `Zone Mean Air
    Temperature` are "Zone Average", and `Zone Air Relative Humidity` and `Zone Air Humidity Ratio`, "HVAC Average".
  - The 32 IDF files of `accim/sample_files` have 56 People objects (45 name a zone and 11 a space list), and none of
    those models has more than one People object in a zone (counted from the text of the files, with the space lists
    expanded to the zones of their spaces).
  - SALib 1.5.2 is the version of the environment; the suite shows its `DeprecationWarning` of
    `SALib.sample.saltelli`.
  - eppy, for the draft of the issue: with the IDD of EnergyPlus 25.1 (`Schedule:Compact` has 10,000 fields), `str()`
    of a `Schedule:Compact` object of 6 fields takes 733 ms with eppy 0.6.7 and 1.0 ms with eppy 0.5.69 (the best of
    3; Windows 11, Python 3.14.3); with the units of the fields that the object has only (`self.objls[:len(self.obj)]`
    in `EpBunch.__repr__`), 1.0 ms with eppy 0.6.7 and the same text, also for a `Zone` object, which has units. eppy
    0.6.7 is the latest version on PyPI, and the issues and pull requests of its repository have none about this
    (searched by several words, and the latest ones, up to santoshphilip/eppy#475); the units of the comments came
    with santoshphilip/eppy#463.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, besos 2.2.3, eppy
  0.5.69):
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2559 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 25 min 38 s: the 2560 tests of the entry below, each with its name (this entry
    changes no code and no test). The copy had the notes of this entry; after the suite, only these totals were
    written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on another copy of the same tree, with the pandoc
    of `pypandoc_binary` on the `PATH`, while the suite ran): exit 0 in 1 min 59 s, `build succeeded, 47 warnings.`;
    its log is that of the build of the entry below, line by line (391 lines, without the folders of the copies). A
    first build, launched on the copy of the suite before it, had no pandoc on its `PATH` and stopped at the first
    notebook (`PandocMissing`).

### 2026-12-12
#### [done] The outputs with a schedule of their own in the reader of accim of the ESO files (branch `claude/parametric-set-setpoints`, #12)
- Context: one of the two things that the entry below left for the author, in its entry of `TODO.md` ("The outputs
  with a schedule of their own in the results of the simulations: whether accim should read them"). The reader of
  accim of the ESO files (`read_eso_using_readvarseso` of `accim/utils/outputs.py`, which reads the CSV file of
  ReadVarsESO with `read_csv_outputs`) listed the outputs with a schedule under the frequency `Other`, with the end of
  the name of the schedule as their variable. The author decided on 2026-12-12 to fix it as proposed: the reader lists
  those outputs with their variable and their frequency, and how to tell apart two outputs that differ in the schedule
  only is a provisional choice, noted for the author (`notes/decisions.md`). besos reads the ESO files as before: that
  part of the entry of `TODO.md` stays.
- The cause, measured (EnergyPlus 25.1):
  - ReadVarsESO writes the name of the schedule of an output after the frequency of its column, with a ':':
    `BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly:ON)`, and so with every frequency (`TimeStep`, `Hourly`,
    `Daily`, `Monthly`, `RunPeriod`, `Annual`, and `Each Call`, that of the reporting frequency `Detailed`). The
    ReadVarsESO of the five versions of EnergyPlus of the server (9.4, 9.6, 25.1, 25.2 and 26.2) write the same
    columns for the ESO file of the first measurement below.
  - `read_csv_outputs` took the frequency of a column from its end (`(Hourly)`), and its key and its variable from the
    text before and after its last ':'. The column of an output with a schedule does not end with a frequency alone,
    so it went to `Other`; and its last ':' is that of the schedule, so its variable was `ON)` and its key,
    `BLOCK1:ZONE1:Zone Mean Air Temperature(Hourly`.
  - EnergyPlus reports an output with a schedule and the same output without it (or with another schedule) as
    different outputs: the data dictionary of the ESO file has a line for each. A model generated by DesignBuilder to
    which accim adds its outputs has them: the model of the PTAC units of the tests with the ACCIS reports the hourly
    operative temperature of each zone twice, that of accim and that of the model, with the schedule `On`.
  - A schedule whose name has square brackets is not whole in the column of an hourly output: for the schedule
    `Occupancy (Office): 8-18 [h]`, ReadVarsESO writes `(Hourly:OCCUPANCY (OFFICE): 8-18)`, and `(Daily:OCCUPANCY
    (OFFICE): 8-18 [H])` in the column of a daily one.
  - EnergyPlus reports an output only while its schedule is on. In the sample model, an hourly output with a schedule
    that is on from 8 to 18 h has, on a day of July, the ten rows of the hours that end from 08:00 to 17:00: the model
    has daylight saving time in July (`RunPeriodControl:DaylightSavingTime`; the time records of the ESO file say so),
    which the schedules follow and the dates and times of the rows do not.
- Changes:
  - `accim/utils/outputs.py`. `_csv_column_and_schedule`: the name of a column of ReadVarsESO as that of the same
    output without a schedule, and the name of the schedule (the text after the ':' that follows the frequency, when
    the frequency is right after the units). `read_csv_outputs` takes the frequency, the key, the variable and the
    units of each column from that name: an output with a schedule is in the table of its frequency, as the same
    output without it, with its values in the rows in which EnergyPlus reported it (the other rows have no value).
    When the file has the same output more than once (the same key, variable, units and frequency), the one without a
    schedule has its name, and each of those with a schedule has the name of its schedule after the variable (`Zone
    Mean Air Temperature (ON)`), so that the columns of a table are different. The metadata of a file with such
    outputs have a fourth column, `Schedule`, with the name of the schedule of each output (empty without one). The
    docstrings of `read_csv_outputs` and of `read_eso_using_readvarseso` say it.
  - What does not change: the tables and the metadata of a file without such outputs (the name of a column without a
    schedule is the column itself); the outputs of the frequency `Detailed`, which stay under `Other` with `(Each
    Call)` after their variable (with a schedule too, now with their key and their variable); and
    `identify_variable_key_pattern`, whose simulation still runs without the schedules of the outputs (its comment
    said why with the reader of before; it says now that besos would warn about the ESO file of that simulation).
  - Docs: the point of the outputs with a schedule of step 3 of `docs/source/parametric_and_optimisation.rst` has the
    reader too.
  - Tests. `tests/core/test_utils_outputs_schedules.py` (new, 4): the name of a column without the schedule (each
    frequency; names of schedules with spaces, parentheses, a ':' and square brackets; and columns that are not of an
    output with a schedule); a CSV file with an output of each frequency with a schedule, which gives the tables of
    the same file without the schedules, and the metadata with the schedule of each one; a file with the same output
    with and without a schedule (the names, the values of each column, the rows without a value, the metadata, and the
    outputs of the frequency `Detailed`); and, with EnergyPlus 25.1, the sample model with eight outputs, three of
    them the hourly mean air temperature of the zones without a schedule, with `On` and with a schedule that is on
    from 8 to 18 h (the columns that ReadVarsESO writes; with `On`, the values of the output without a schedule, digit
    by digit; with the other schedule, the same values in its ten hours of each day; and the outputs of the other
    frequencies, in their tables). `tests/parametric_and_optimisation/test_outputs_with_schedule.py` (1 more): the
    hourly outputs that the parametric module reads from an ESO file with outputs with a schedule.
- Left for the author to decide, in the entry of `TODO.md`, rewritten ("The outputs with a schedule of their own in
  the results of a study: whether besos should read them, and the choices of the reader of accim"): whether besos
  should read those outputs, so that a study can keep them, and the choices of this entry (the name of the schedule
  after the variable of the outputs that the file has more than once; the column `Schedule` of the metadata, only in
  the files with such outputs; the outputs of the frequency `Detailed`, under `Other`).
- Measurements (2026-12-12; the server, EnergyPlus 25.1, eppy 0.5.69):
  - The sample model with the ACCIS (`vrf_ac`, the standard outputs, hourly) and twelve more outputs, eleven of them
    with a schedule (of every frequency; four schedules, one with parentheses, a ':' and square brackets in its name),
    on 15 and 16 July. Before: 101 hourly outputs, and 19 under `Other` in a table of 288 rows. Now: the 101 hourly
    ones with the same values in the same rows, and 7 more; the daily, monthly, run period and timestep ones, in their
    tables (of 2, 1, 1 and 120 rows: the schedule of the timestep ones is on ten hours a day); the two annual ones,
    which have no value in a run period of two days, in a table without rows; and the one of the frequency `Detailed`,
    under `Other`, with its key and `(Each Call)` after its variable. The 17 with values have the values of before.
    Five of them are outputs that the file has more than once, with the name of the schedule after the variable; those
    with `On` have the values of the output without a schedule.
  - The model of the PTAC units of the tests of the golden master, generated by DesignBuilder, with the ACCIS
    (`ex_ac`) and the standard hourly outputs of accim next to its own (289 `Output:Variable` objects, eight of them
    with `On`), on 15 and 16 July. Before: 164 hourly outputs, 67 daily ones and 24 under `Other`. Now: 176 and 79,
    each of the 231 of before with the same values in the same rows, and none under `Other`; the 24 have the values of
    before. The hourly operative temperature of the three zones, which the model reports with `On` and accim without a
    schedule, is there twice: `Zone Operative Temperature`, that of accim, and `Zone Operative Temperature (ON)`, with
    the same values.
  - `verify_accim_simulation` on that simulation: the same result and the same text with the reader of before and with
    this one (check 1 with the hourly outputs, without a mismatch).
  - The hourly outputs that the parametric module reads from the ESO file of that simulation (`file_source='eso'`):
    164 before and 176 now, the 164 with the same values. Asked for the mean air temperature of a zone, which the
    model reports with `On`: before, the warning `Some requested ESO columns were not found`; now, its 48 values.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, besos 2.2.3, eppy
  0.5.69):
  - The new tests, in the whole suite below: the 4 of `tests/core/test_utils_outputs_schedules.py` passed in 2 s, and
    the one more of `tests/parametric_and_optimisation/test_outputs_with_schedule.py` in 0.1 s, with the 7 of the
    module of before, none changed (8 in 1 min 21 s). Before the suite, on the files of this commit: with the code of
    the commit before, the new module does not import (`_csv_column_and_schedule` is of this commit) and the test of
    the parametric module failed (it had one of the three hourly outputs of its file); with that import alone taken
    out of a copy of the module, the test of that function failed on its name, and the other three on the tables of
    the frequencies (the outputs with a schedule, under `Other`). The 12 tests of the two modules passed also with
    eppy 0.6.7 first in the path (in 3 min 5 s).
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2559 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 19 min 40 s: the 2555 tests of the entry below, each with its name, and 5 more.
    The copy had the code, the tests, the docs and the notes of this entry; after the suite, only these totals were
    written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the docs of this commit): exit
    0 in 2 min 1 s, with the same 59 lines of warnings.

#### [done] The test simulation of the outputs with a model whose outputs have a schedule of their own (branch `claude/parametric-set-setpoints`, #12)
- Context: the finding of the entry of the setpoints of the hooks in the parametric study of the GUI, below, which had
  an entry of `TODO.md` (P2, "The test simulation of the outputs stops with a model whose outputs have a schedule of
  their own"; it leaves the file). The study of the tab stopped in the test simulation that finds the outputs of the
  model (`AttributeError: 'NoneType' object has no attribute 'keys'`) with the model of the PTAC units of the tests of
  the golden master, a file generated by DesignBuilder. The author decided on 2026-12-12 to fix it as proposed: the
  test simulation without the schedule of the outputs in its copy of the model, and an error that says the cause
  (`notes/decisions.md`).
- The cause, measured (EnergyPlus 25.1, besos 2.2.3):
  - EnergyPlus writes the name of the schedule of an `Output:Variable` object (its field Schedule Name), in capitals,
    at the end of the line of the output in the data dictionary of the ESO file: `346,1,BLOCK1:ZONE2,Zone Mean Air
    Temperature [C] !Hourly,ON`, or `366,7,BLOCK1:ZONE2,Zone Air Relative Humidity [%] !Daily
    [Value,Min,Hour,Minute,Max,Hour,Minute],OCCUPIED HOURS`.
  - The regular expression of `besos.objectives.read_eso` (`_get_data_dict_regex`) takes as the frequency the letters,
    digits, underscores, `|` and commas after the `!`, and then the items in square brackets, if any, up to the end of
    the line. So besos reads the line of an hourly or timestep output with a schedule whose name has only those
    characters, with the name in the frequency (`Hourly,ON`), and does not read (`ValueError: could not match`) the
    line of a daily, monthly or run period output with a schedule, whose name follows the items, nor that of a
    schedule whose name has another character, such as a space. Apart from the schedules, it does not read the line of
    an output of the frequency `Detailed` either (`!Each Call`).
  - The patch of accim for the ESO files that besos cannot read (`patch_besos_read_eso` of `accim/_besos_compat.py`)
    warns and returns None, so that the simulation goes on. The test simulation of the outputs
    (`print_available_outputs_mod` of `accim/utils/outputs.py`) took None as the results, and so do the readers of
    besos in a study (`TypeError: 'NoneType' object is not subscriptable`).
  - ReadVarsESO, with which accim reads the ESO files (`read_eso_using_readvarseso`), writes the name of the schedule
    in the column of such an output: `BLOCK1:ZONE2:Zone Mean Air Temperature [C](Hourly:ON)`. The reader of accim
    splits the name of each column at its last colon, so it lists those outputs under the frequency `Other`, with
    `ON)` as the variable. `accim.utils.identify_variable_key_pattern`, which simulates a day of its copy of the model
    to see how EnergyPlus names the outputs of a variable, looks for the variable in that list: found while checking
    this fix, with a model that reports the variable with a schedule (hourly or daily, `On`) it returned `Error:
    Variable 'Zone Mean Air Temperature' was not found in the simulation output.`
  - The eight outputs with the schedule `On` of the model of the PTAC units are four hourly and four daily ones (the
    models `exbeams` and `exrad` of the golden master have the same eight): the daily ones stopped the test
    simulation. With hourly ones only, it did not stop: the table of the outputs had them with the frequency
    `Hourly,ON`.
  - What the entry of `TODO.md` had as not measured, the simulations of a study whose model keeps such outputs (the
    studies keep the outputs of their models by default, `keep_existing_outputs=True`; the tab of the GUI clears them,
    `clean_mode='all'`): a study of comfort standard 24 with the fallback of the EMS on 15 July of the sample model,
    which reads two meters, ran with an hourly output with the schedule `On` in its model, and stopped in its first
    simulation with that `TypeError` with a daily one.
- Changes:
  - `accim/utils/outputs.py`. `_outputs_without_schedule`, a context: within it, the `Output:Variable` objects of a
    model of eppy have their field Schedule Name blank, and after it (also after an error) they have their schedule
    again; the `Schedule` objects stay, and the dictionary of an epJSON model is left as it is.
    `print_available_outputs_mod` runs its test simulation within it, so the copy of the model that besos writes has
    the outputs without a schedule. And if besos returns no results, it raises a `RuntimeError` with the cause, and
    the files of the test simulation stay in its folder (as when EnergyPlus fails). `identify_variable_key_pattern`
    runs its simulation within the context too: it finds the variable that the model reports with a schedule, and the
    file of the model is not changed.
  - `accim/parametric_and_optimisation/main.py`: the test simulation of
    `discover_available_outputs(prefer='rdd_mdd')`, which reads the RDD and MDD files and not the ESO file, runs
    within that context too (besos warned about a file that is not used there). The docstring of
    `discover_available_outputs` says it.
  - `accim/_besos_compat.py`. The patch of `read_eso` keeps the path and the text of the error of the last ESO file
    that besos could not read in the process, and how many there were (the text only: the error holds the lines of the
    file); `unread_eso_message()` makes the message of the errors with them, and when the line of the error ends with
    the name of a schedule, the message says so, with the name, and what to change in the model. The warning of the
    patch has that advice too. A new patch, applied with the others when the parametric module is imported, wraps
    `EvaluatorEP.eval_single` of besos: an evaluation that fails after besos could not read the ESO file of its
    simulation raises a `RuntimeError` with that message, from the error of the reader. The patch of `read_eso` still
    returns None, so the evaluations that read no results go on, and the other errors of the evaluations are as they
    were.
  - The tab of the GUI has no change of code: its task calls `discover_available_outputs`.
  - Docs: step 3 of `docs/source/parametric_and_optimisation.rst` (the outputs with a schedule of their own, what the
    test simulation does and what the error of a study says) and the paragraph of the tab 8 of section 4.10 of
    `docs/source/4_detailed use.md`.
  - Tests. `tests/parametric_and_optimisation/test_outputs_with_schedule.py` (new, 7): the context (the copy written
    within it, the model after it and after an error, an epJSON model); the ESO files that besos reads and does not
    read, written by the test, with the warning and the message of each; the error of the test simulation when besos
    returns no results, with its files left; and, with EnergyPlus 25.1 on the sample model, the test simulations of a
    model with five outputs with a schedule (the tables of the model without the schedules, also with the model itself
    in the test simulation; no warning of besos by the RDD and MDD files; and the model as it was after each), the key
    pattern of a variable that the model reports with a schedule (hourly, and daily with another output with a
    schedule whose name has a space; no warning of besos, and the file as it was), a study whose model keeps a daily
    output with a schedule (its error; with the field blank, the results of the model without that output, digit by
    digit), and the evaluations of an evaluator of besos (the error from that of the reader; an evaluation without
    readers, which goes on; the error of besos of a meter that the model has not). `tests/core/test_gui.py` (1 more):
    the study of the tab on the sample model with three outputs with the schedule `On` runs, with the results of the
    model with those outputs without a schedule, digit by digit, and the file of the model keeps them.
- Left for the author to decide, in a new entry of `TODO.md` ("The outputs with a schedule of their own in the results
  of the simulations: whether accim should read them"): besos reads the ESO files as before, so a study cannot keep an
  output with a schedule that besos does not read, and the results of those that it reads are under a frequency with
  the name of the schedule; and the reader of accim of the ESO files lists the outputs with a schedule as said above.
- Measurements (2026-12-12; the server, EnergyPlus 25.1, besos 2.2.3, eppy 0.5.69):
  - The sample model with the ACCIS (`vrf_ac`, the standard outputs, hourly) and five outputs with a schedule (an
    hourly one, a monthly one and one of the run period with `On`, a daily one with `Occupied hours` and a timestep
    one with `Out_Sched`): the test simulation lists 102 variables and 6 meters, the same lists as with those five
    outputs without a schedule, with the frequencies `Hourly`, `Daily`, `Monthly`, `RunPeriod` and `TimeStep`, without
    a warning of besos, and the model has its five schedules after it. With an hourly output with `On` only, the two
    rows of that output have the frequency `Hourly` (`Hourly,ON` with the code of the commit before). By the RDD and
    MDD files, with a daily output with `On`: 718 variables and 156 meters with and without the context, and no
    warning of besos with it.
  - `identify_variable_key_pattern` of `Zone Mean Air Temperature` on the sample model: `[Zone Name]` with the model
    as it is, and also when the model reports that variable with the schedule `On`, hourly or daily (before, the error
    above, with the warning of besos in the daily case), and when it reports another variable daily with `On` (before,
    `[Zone Name]` with the warning of besos); now, without a warning of besos in any of them.
  - With an output of the frequency `Detailed`, the test simulation stops with `The test simulation of the outputs of
    the model ended, but its outputs cannot be listed: besos could not read the ESO file of the simulation
    ('out_detailed\eplusout.eso'): could not match: 348,1,BLOCK1:ZONE2,Zone Operative Temperature [C] !Each Call.`
  - The study of comfort standard 24 above (the fallback of the EMS, `set_offset` of 1 and 3 K, 15 July): with the
    hourly output with `On`, 189.4 and 152.7 MJ of cooling, as before. With the daily one, it stops with `The results
    of the simulation cannot be read: besos could not read the ESO file of the simulation
    ('results\BESOS_Output\...\eplusout.eso'): could not match: 356,7,BLOCK1:ZONE2,Zone Mean Air Temperature [C]
    !Daily [Value,Min,Hour,Minute,Max,Hour,Minute],ON. That line of the data dictionary of the file ends with the name
    of a schedule ('ON'): an Output:Variable object of the model has that schedule in its field Schedule Name, and
    besos does not read the line of such an output. Blank the field Schedule Name of the Output:Variable objects of
    the model, or remove those objects.` With two processes (`processes=2`), it stops with the same error, that of the
    process of the simulation.
  - The study of the tab of the GUI on the model of the PTAC units as it is (`ex_ac`, 15 and 16 July, two processes;
    224 `Output:Variable` objects, eight of them with `On`), which stopped before: with the predefined models
    (`comfort_standard` 1, `category` 1 and 3), 96.6 and 50.2 MJ of cooling in 34 s; with comfort standard 24 with its
    hook (`tsv_limit` of 0.5 and 1.0), 107.7 and 10.2 MJ in 56 s; with the setpoints of the SET
    (`set_cooling_setpoint` of 26 and 28 °C), 158.3 and 109.2 MJ in 49 s. Each one gives, digit by digit, the results
    of the same study of the model without those eight outputs (33, 57 and 48 s), and the file of the model keeps its
    224 outputs.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, besos 2.2.3, eppy
  0.5.69):
  - The new tests, in the whole suite below: the 7 of
    `tests/parametric_and_optimisation/test_outputs_with_schedule.py` passed in 1 min 21 s, and the one more of
    `tests/core/test_gui.py` in 51 s, with the 179 of the module of before, none changed (180 in 2 min 45 s). Before
    the suite, on the files of this commit: the eight failed with the code of the commit before (the two of the test
    simulations of a model with such outputs and that of the tab, with the `AttributeError` of the finding; that of
    the study, with the `TypeError`; that of the key pattern, with the error that the function returned; the other
    three, on the names that this commit adds), and the 7 of the new module passed also with eppy 0.6.7 first in the
    path.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2554 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 19 min 56 s: the 2547 tests of the entry below, each with its name, and 8 more.
    The copy had the code, the tests, the docs and the notes of this entry; after the suite, only these totals were
    written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the docs of this commit): exit
    0 in 1 min 59 s, with the same 59 lines of warnings.

#### [done] A notebook of the setpoints of the SET: a parametric simulation and an optimisation (branch `claude/parametric-set-setpoints`, #12)
- Context: the twelfth and last of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry of the
  extensions, which leaves the file with this one), the third of the three that the author asked on 2026-12-12 to go
  on with, autonomously: "a notebook with a parametric simulation and an optimisation of the setpoints of the SET",
  with those of the parametric module and its page of the documentation. The examples of the module
  (`accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples`: the topic tutorials `00` to `10` and
  the workflows `wf1` to `wf5`, whose pages of the documentation are copies run beforehand) had none of the setpoints
  of the SET, which the page of the module explains with fragments of code.
- Changes:
  - The notebook, `11_set_setpoints_parametric_and_optimization.ipynb`: a topic tutorial with the style of the series
    (an explanation before each code cell, with its arguments, its variables and what to verify; the cleanup cells; no
    outputs), 39 cells. A function of the notebook loads the sample model for each part (the high-performance one, in
    Seville), with the run period of the variable `RUN_PERIOD` (the whole year), the occupants of its People object
    (0.1 m/s, no work efficiency, and 1.0 clo from October to March and 0.5 clo from April to September: the model has
    1 for the three) and its always-open ventilation objects closed, since both parts are in full air-conditioning
    (`vrf_ac`).
  - Part 1, a parametric simulation of `'set setpoints'` with the hook: `setpoints_arguments` with the two setpoints
    of the SET and numbers for the occupants (so the hook takes its setpoints from a table); the heating and the
    cooling meters and `SETsaturated_<zone>` with the reducer `hours_at_setpoint_limit`; the full set of
    `set_midpoint` (23 and 25 °C), `set_band` (4 and 6 K) and `set_clo` (0.5 and 1.0), eight simulations; and a table
    with the setpoints of each row, the energy in kWh and the hours at a limit.
  - Part 2, an optimisation of `'sun2026 setpoints'` in comfort mode 2 with the fallback of the EMS: the electricity
    of the HVAC system and `SetComfort(metric='mean absolute causal TSV')` as the objectives (the reader, with the
    argument `readers` of `set_output_readers`), `SetComfort(metric='percentage in causal band')` and
    `SetComfort(metric='hours at setpoint limit')` as the constraints (`'>=90'` and `'<=0'`), `set_offset` (1 to 5 K)
    and `air_velocity_cooling_season` (0.1 to 0.8 m/s) as the parameters, NSGA-II with 12 evaluations and
    `random.seed(SEED)`, as the workflows WF4 and WF5, and a table of the non-dominated solutions with their setpoints
    of the SET.
  - A fix that the optimisation of the notebook needed (`accim/parametric_and_optimisation/patches.py`, `main.py`).
    With `processes` greater than 1, `run_optimisation` stopped in its first generation with `TypeError: 'NoneType'
    object is not subscriptable` when a parameter of the study adds objects to the model: those of the schedules of
    the People objects (`air_velocity_cooling_season` here; `clothing_insulation`, `activity_level` and
    `air_velocity`, those of `'apmv setpoints'` of the whole year, failed alike), whose modifiers write
    `Schedule:Compact` objects with `newidfobject`. eppy keeps the IDD in the class of the models (`IDF.iddname`,
    `IDF.idd_info`), which a process sets when it reads its first model, and the processes of platypus read none: they
    receive the model of the evaluator pickled. `set_evaluator` now gives the evaluator the path of the IDD of its
    model (`_accim_iddname`, next to `_accim_idf_writer`), and `_patched_eval_func`, which runs in those processes,
    calls `_ensure_idd_of_model` before each evaluation: if the model has no IDD there, it sets the path in the class
    of the model and reads a blank model of that class, which makes eppy read the IDD, as any new model does. It does
    nothing in a process that has the IDD (the main one, with one process), with a model of an epJSON file, or without
    the path. The parametric simulations were not affected: their processes read their models from files.
  - The page of the documentation: the notebook run with `docs/prepare_parametric_notebooks.py` (the whole year, six
    simulations at a time) and exported by it, as the other pages.
    `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/index.rst` lists it (and says that it runs on
    its own and what it needs); `docs/source/parametric_and_optimisation.rst` points to it from the section of the
    setpoints of the SET and from step 5, and has it in the table of the topics; `docs/source/2_installation.md`,
    `README.md`, the `README.md` of the folder of the examples and the docstring of the script count the tutorials
    `00` to `11`; and the guide of the documentation (`docs/README.md`, section 7) has what the notebook needs, its
    run time and its seed, with which its two tables of results are the same in each run.
  - Tests. `tests/parametric_and_optimisation/test_set_setpoints_notebook.py` (new, 4): the notebook has the format of
    the others of its folder, no outputs, its two parts and the sample files that it names; it imports names that
    accim has, and its parameters and metrics are those of the parametric module; its page of the documentation has
    the same cells, run without errors, with its results, without paths of the computer, and the index, the page of
    the module and the script of the export take it; and its code runs, as it is but for a run period of two days and
    two processes, in a process of its own (EnergyPlus 25.2 and pythermalcomfort): the eight rows of Part 1, with less
    cooling the higher and the wider the band is and more with more clothing, and the twelve evaluations of Part 2
    within their ranges, with the Pareto flags that their objectives and constraints give.
    `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (2 more): in a process that has read no
    model, the modifier of a parameter of the People objects fails without the IDD and, with `_ensure_idd_of_model`,
    writes the model that the main process writes, character by character; and an optimisation of comfort standard 24
    with the fallback of the EMS and `air_velocity_cooling_season`, in two processes, whose evaluation gives, digit by
    digit, the results of a parametric simulation of its values. `tests/core/test_docs_notebook_pages.py` has one case
    more, that of the new page.
- Measurements (2026-12-12; the server, 12 logical CPUs, EnergyPlus 25.2, pythermalcomfort 4.8.1, eppy 0.5.69):
  - The notebook as it is (the whole year, six simulations at a time, run by `docs/prepare_parametric_notebooks.py`):
    127 s with the server idle, and 128, 132 and 144 s in three runs while the whole suite of the entry below ran on
    it. The eight simulations of Part 1, with the hook, took 51 or 52 s, and the twelve evaluations of Part 2, with
    the fallback of the EMS, 34 to 45 s (in a run of 35 s, 19 s for the first generation, which has the start of the
    processes, and 8 s for each of the other two).
  - Part 1 (the sample model in Seville, a year): from 11,510 kWh of cooling and 40 kWh of heating (the setpoints of
    the SET of 22 and 28 °C, 0.5 clo) to 19,984 kWh and none (21 and 25 °C, 1.0 clo). A band 2 K higher needed 13 to
    18 % less cooling, and one 2 K wider, 7 to 10 % less; 1.0 clo instead of 0.5 clo, 31 to 38 % more. No hour with a
    setpoint at a limit.
  - Part 2 (the seed 20261212): ten of the twelve evaluations are non-dominated, two of them the same individual,
    which the algorithm evaluated twice: from 18,151 kWh with a mean absolute causal TSV of 0.12 (`set_offset` of 1.40
    K) to 15,528 kWh with 0.32 (3.75 K), with 98.85 to 99.99 % of the occupied hours within the causal band and no
    hour with a setpoint at a limit. The three runs with the seed printed the same tables.
  - The IDD in the processes of platypus. In a process that receives the model pickled, `type(building).idd_info` is
    `None`, and the modifier of `air_velocity_cooling_season` raises that `TypeError` with eppy 0.5.69 and with eppy
    0.6.7; reading the blank model takes 0.75 s (0.77 s with eppy 0.6.7), once in each process, and the modifier then
    writes the model of the main process. Before the fix, the first trial of Part 2, with several processes, stopped
    in its first generation, and it ran with one process (eight annual evaluations in 56 s). The new test of the
    optimisation in two processes, run without the fix (a copy of the commit `251fc41` with only that test more),
    fails with that `TypeError`; with the fix, the two new tests pass with eppy 0.5.69 and with eppy 0.6.7 first in
    the path.
- Left for the author to decide, in a new entry of `TODO.md` ("The notebook of the setpoints of the SET: the choices
  to confirm, and what it leaves out"; the choices, in `notes/decisions.md`, 2026-12-12, provisional): the design of
  the notebook (a topic tutorial, its two parts, full air-conditioning, the occupants, the parameters, the objectives
  and the budget) and what it leaves out (the mixed mode, the hook in the optimisation, figures, a complete workflow
  of the setpoints of the SET, and the setpoints of the ATHB and of the PMV of the hook, which have no notebook).
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1 and 25.2, eppy 0.5.69,
  pythermalcomfort 4.8.1):
  - The new tests, in the whole suite below: the 4 of
    `tests/parametric_and_optimisation/test_set_setpoints_notebook.py` passed in 1 min 33 s (the one that runs the
    code of the notebook, 1 min 32 s); the 2 more of
    `tests/parametric_and_optimisation/test_people_inputs_parameters.py`, in 50 s, and the 10 of the module of before
    passed, none changed (12 in 3 min 19 s); and `tests/core/test_docs_notebook_pages.py` has the case of the new page
    (29 passed). Before the suite, the two of the fix passed also with eppy 0.6.7 first in the path.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2546 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 19 min 21 s: the 2540 tests of the entry below, each with its name, and 7 more.
    The copy had the code, the tests, the docs and the notes of this entry; after the suite, only these totals were
    written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the docs of this commit): exit
    0 in 2 min 0 s, with the 59 lines of warnings that it had before this task: the new page adds none.
- Next step: none of the extensions is left: the entry of the extensions of `TODO.md` is done, with this one. What
  each one left for the author to decide is in its own entry of `TODO.md`.

#### [done] The setpoints of the hooks in the parametric study of the GUI (branch `claude/parametric-set-setpoints`, #12)
- Context: the eleventh of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry of the
  extensions, which loses its line "The parameters types of the setpoints of the SET in the parametric tab of the
  GUI"), the second of the three that the author asked on 2026-12-12 to go on with, autonomously. The tab "8.
  Parametric study" of the GUI ran a basic `ParametricSimulation` of the predefined and the custom models of accim
  (`PARAMETERS_TYPES` of `accim/gui/forms.py`). The parametric module has four parameters types of the setpoints that
  a hook of the Python API of EnergyPlus gives to the ACCIS: `'set setpoints'` and `'sun2026 setpoints'` (the SET and
  comfort standard 24), and `'athb setpoints'` and `'pmv hook setpoints'` (2026-12-10), whose simulation prepares each
  model with a function of `accim.sim.comfort_hooks` and the arguments of `setpoints_arguments`. The entry said that
  the tab could take the four, and that the fields of `setpoints_arguments` could follow those of the tab "3.
  Setpoints of a hook" (2026-12-10).
- Changes:
  - `accim/gui/forms.py`, the parameters. `PARAMETERS_TYPES` has the four parameters types with their parameters,
    those of `accim.parametric_and_optimisation.params_dicts` in their order: `SET_SETPOINTS_PARAMETERS`,
    `SUN2026_SETPOINTS_PARAMETERS`, `ATHB_SETPOINTS_PARAMETERS` and `PMV_HOOK_SETPOINTS_PARAMETERS`, which share
    `PEOPLE_INPUT_PARAMETERS` (the schedules of the People objects; the ATHB has not those of the clothing insulation)
    and `HOOK_ACCIS_PARAMETERS` (the arguments of the ACCIS that act on the setpoints of a hook). They are written in
    the module, as those of the predefined and the custom models: the forms do not import the parametric module, which
    needs besos, and a test compares them. `PARAMETRIC_HOOK_SETPOINTS` gives the setpoints of each type in
    `HOOK_SETPOINT_FUNCTIONS`, whose function prepares its models.
  - `accim/gui/forms.py`, the arguments. `parametric_arguments` returns `setpoints_arguments` with those types, and
    only with them: the keyword arguments of the function of the type from the fields and the boxes of the form of the
    setpoints of the hooks (`HOOK_SETPOINT_FIELDS`, `HOOK_SETPOINT_CHOICES` and `HOOK_SETPOINT_OPTIONS`; those of the
    function, `HOOK_SETPOINT_PARAMETERS`), which `PARAMETRIC_DEFAULTS` now has (the fields empty, the boxes as the
    defaults of their arguments). `_hook_function_arguments` builds them for both forms: it is the loop that
    `hook_setpoints_arguments` had, which gives what it gave. The form checks what needs no model: `tsv_limit` takes
    its three values (those of `accim.sim.comfort_hooks`) as options, never as a range; and, in a Latin hypercube
    sample, the ranges of the heating and the cooling setpoint of a pair must not overlap (a `FormError` that names
    `set_midpoint` and `set_band` for those of the SET), since the parametric module stops before simulating a plan
    with a row whose setpoints cross each other, and the form cannot edit the plan.
  - `accim/gui/tasks.py`. `parametric_study` gives `setpoints_arguments` to the simulation when its arguments have
    them, and then calls `accim.parametric_and_optimisation.set_setpoints.check_parameters` with the models of the
    simulation, the check that `set_parameters` runs later: the values of the parameters that a model cannot take (a
    setpoint that crosses the one that the model keeps, `set_offset` in comfort mode 1, a parameter of the occupants
    that the hook does not read from the People objects, the setpoints of the SET together with their midpoint or
    band...) stop the study before the test simulation that finds its outputs, and not after it. The steps of the
    other parameters types are those of before.
  - `accim/gui/app.py`, the tab. A frame "Setpoints of a hook" with the fields of the tab 3 in two columns
    (`_grid_combo` takes a `column`, as `_grid_entry`), enabled with the parameters types of the hooks (those of the
    function of the type only), and a note with the function, what its setpoints are and its defaults, or with the
    parameters types that enable the frame; the hint of the values and the help text of the tab say what these studies
    need; and the count of the simulations says what the full set leaves out with each type. The values of the fields
    are saved in the sessions with those of the tab, and a session saved before leaves them as they are.
  - Documentation. `docs/source/4_detailed use.md`: item 8 of section 4.10.
    `docs/source/parametric_and_optimisation.rst`: a paragraph at the end of the section of the setpoints of the ATHB
    and of the PMV of a hook, which points to it.
  - Tests. `tests/core/test_gui.py` (24 more; two of them with EnergyPlus): the parameters of the form against those
    of `params_dicts`, the parameters types against `SET_PARAMETERS_TYPES` and their functions, the arguments of all
    the fields of each function against `check_setpoints_arguments`, and the parameters that take some values only and
    the pairs of setpoints against those of the parametric module; the arguments of a study of each type (the fields
    of the other functions left out, `people`, `adaptive`, the boxes, the full set and the Latin hypercube sample, and
    none with the predefined and the custom models, whatever their fields have); 18 forms that are refused, with their
    messages; the task with a simulation that records its calls (the arguments of the hook, the check of the
    parameters before the test simulation, and the steps of the other types as they were); the tab (the fields enabled
    with each type, its notes, a value that is refused, the count, the task with the arguments of the form, and the
    sessions, with one saved before); a study of comfort standard 24 with the fallback of the EMS on the sample model,
    whose model keeps the arguments of the form and whose result with `tsv_limit` as an argument of the form is that
    of `tsv_limit` as the parameter, digit by digit; and a study of the setpoints of the SET with its hook, with a
    value of the parameter that crosses the heating setpoint of the form refused before any simulation. No test was
    changed.
- Measurements (2026-12-12; the sample model of two zones in Seville, the days 15 and 16 of July, EnergyPlus 25.1;
  each study run by `accim.gui.tasks.parametric_study` with the arguments that `accim.gui.forms.parametric_arguments`
  gives for a form, two simulations at the same time; the times are those of the whole task, with the ACCIS, the
  setpoints and the test simulation of the outputs, while the whole suite ran on the same server):
  - Comfort standard 24 in full air-conditioning (`vrf_ac`), `tsv_limit` of 0.5 and 1.0: with the fallback of the EMS,
    283.5 and 121.0 MJ of cooling in 34 s, the values of the same study in Python (the example of step 3 of the
    documentation of the parametric module, in the entry below); with the hook, 270.8 and 109.2 MJ in 49 s.
  - The setpoints of the SET (27 and 21 °C of SET, 1.1 met, 0.5 clo and 0.1 m/s in the fields of the form) with
    `set_cooling_setpoint` of 26 and 28 °C: 329.1 and 266.9 MJ in 44 s. A Latin hypercube sample of three rows of
    `set_midpoint` (23 to 26 °C) and `set_band` (3 to 6 K): 57 s.
  - The setpoints of the ATHB with `athb_cooling_setpoint` of 0.3 and 0.6: 342.9 and 281.1 MJ in 50 s. The PMV of the
    hook with `pmv_hook_cooling_setpoint` of 0.3 and 0.6: 310.2 and 282.4 MJ in 55 s; and with `clothing_insulation`
    of 0.5 and 0.9 clo, the schedules of the People objects that its hook reads: 291.3 and 374.6 MJ of cooling, and
    89.8 and 0.1 MJ of heating, in 55 s.
  - Mixed mode (`vrf_mm`, the script type of the form by default) with comfort standard 24 and its hook: the full set
    of `tsv_limit` (0.5 and 1.0) and `hvac_mode` (0 and 2), an argument of the ACCIS, four simulations in 69 s: 295.4
    MJ of cooling with both modes with 0.5, and 205.0 MJ in full air-conditioning and 97.3 MJ in mixed mode with 1.0.
  - A model with an HVAC system of its own (`ex_ac`, with the arguments of the existing HVAC system of the form as
    they are by default): that of the PTAC units of the tests of the golden master
    (`tests/core/golden_master/inputs/exptac.idf.xz`), without its own outputs. Comfort standard 24 with its hook and
    `tsv_limit` of 0.5 and 1.0: 107.7 and 10.2 MJ of cooling in 55 s. The setpoints of the SET with
    `set_cooling_setpoint` of 26 and 28 °C: 158.3 and 109.2 MJ in 47 s.
  - A finding that this task does not change, with every parameters type: with that model as it is, the study stops in
    the test simulation that finds its outputs (`AttributeError: 'NoneType' object has no attribute 'keys'`, in
    `print_available_outputs_mod` of `accim/utils/outputs.py`). Eight of its 224 `Output:Variable` objects have a
    schedule (`On` in their field Schedule Name); EnergyPlus writes the name of the schedule at the end of their lines
    of the data dictionary of the ESO file, which besos cannot read (`could not match`); the patch of accim for the
    ESO files that besos cannot read (`accim/_besos_compat.py`) warns and returns nothing, and the discovery of the
    outputs takes it as results. The same study with the predefined models of accim (`comfort_standard` 1 and
    `category` 1 and 3) stops in the same way, and runs without those eight outputs (96.6 and 50.2 MJ of cooling in 33
    s): the code of that path is that of before this task. A new entry of `TODO.md` has it.
  - The results of the six studies of full air-conditioning with options (all those above but the Latin hypercube
    sample, the mixed mode and the model with an HVAC system of its own) were the same, digit by digit, before and
    after the last changes of the form and of the task (the check of the parameters before the test simulation, the
    ranges that overlap), which do not change the models; the rows of a Latin hypercube sample are random.
- Left for the author to decide, in a new entry of `TODO.md` ("The parametric study of the GUI with the setpoints of
  the hooks: the results of the comfort of the SET"; the choices, in `notes/decisions.md`, 2026-12-12, provisional):
  whether the tab should have the results of the comfort of the SET (the occupied hours within the causal band, the
  mean causal TSV and the hours with a setpoint at a limit, of each zone), which need Python now. The finding about
  the outputs with a schedule of their own has an entry of its own ("The test simulation of the outputs stops with a
  model whose outputs have a schedule of their own").
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69, pythermalcomfort
  4.8.1):
  - The new tests, in the whole suite below: the 24 more of `tests/core/test_gui.py` passed in 1 min 20 s (nearly all
    of it, the two with EnergyPlus: 43 s and 37 s), and the 155 of the module of before passed, none changed (179 in 1
    min 56 s).
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2539 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 19 min 4 s: the 2516 tests of the entry below, each with its name, and 24 more.
    The copy had the code, the tests, the docs and the notes of this entry; after the suite, only these totals were
    written.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the docs of this commit): exit
    0 in 1 min 59 s, with the 59 lines of warnings that it had before this task.
  - The tab was looked at in pictures of the window (the frame with each parameters type, and with those of the models
    of accim, whose fields are disabled).
- Next step: the last of the extensions (`TODO.md`, the entry of the extensions): the notebook with a parametric
  simulation and an optimisation of the setpoints of the SET.

#### [done] Objectives and constraints of the comfort of the SET for the optimisations (branch `claude/parametric-set-setpoints`, #12)
- Context: the tenth of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry of the
  extensions, which loses its line "Objectives and constraints of the comfort of the SET for the optimisations"). The
  author had asked on 2026-12-10 to leave pending the three extensions that were not begun, and asked on 2026-12-12 to
  go on with them, autonomously. The models of the setpoints of the SET report, for each zone, the occupied hours with
  the SET within the causal band of comfort standard 24 (`HoursInCausalBand_<zone>`), its causal TSV
  (`TSV_causal_<zone>`) and the hours with a setpoint at a limit of the temperature range of the hook
  (`SETsaturated_<zone>`), which the hook or the fallback of the EMS sets in each timestep. A study could read them
  with the plain reducers (`sum_results`, `average_results`), but nothing checked that an output was the one meant,
  and nothing gave them for the building, as a percentage of the occupied hours of each evaluation, or as the mean of
  the occupied hours. The entry named `WorstPeriodDeviation`, a reader of besos, as the pattern.
- Changes:
  - `accim/parametric_and_optimisation/objectives.py`, the reducers. `hours_in_causal_band` (the sum of
    `HoursInCausalBand_<zone>`), `mean_causal_tsv` (the mean of `TSV_causal_<zone>` of all the rows, with timestep,
    hourly or daily values, whose rows last the same time: a `ValueError` with monthly or run period ones) and
    `hours_at_setpoint_limit` (the sum of `SETsaturated_<zone>`, and of `ATHB_saturated_<zone>` and
    `HookPMVsaturated_<zone>` of the hooks of the ATHB and of the PMV). As the reducers of the long-term discomfort,
    they check the name of the output (a `ValueError` that says which models have it) and that its values are finite
    numbers. `_check_name` and `_checked_values` are those checks, taken out of `_named_sum` and
    `checked_sum_results`, which do what they did.
  - `accim/parametric_and_optimisation/objectives.py`, the reader. `SetComfort(zone='Building', metric='hours outside
    causal band', frequency='Hourly', name='')` reads, in each evaluation, the outputs of a zone (by its name in the
    EMS outputs, whatever its case) or of all the zones with them (`'Building'`) and their occupied hours (`Occupied
    Hours_<zone>`, the counter of the ACCIS), in the rows of the run period, and returns one of seven metrics: `'hours
    in causal band'`, `'hours outside causal band'` (the occupied hours minus those within the band), `'percentage in
    causal band'` and `'percentage outside causal band'` (over the occupied hours of the evaluation), `'mean causal
    TSV'` and `'mean absolute causal TSV'` (each row weighted by its occupied hours) and `'hours at setpoint limit'`.
    For the building, the hours are the sums of those of the zones, and the percentages and the means those of the
    occupied hours of all of them. Its `setup`, which the evaluator of besos calls with its model, finds the zones in
    the `EnergyManagementSystem:OutputVariable` objects, adds to the model the outputs that it reads at its frequency
    (`'Hourly'`, or `'Timestep'`), and reads the rows of the sizing periods and of the run period
    (`accim.sim.results_size`), with the days 29 February that EnergyPlus may skip: a `ValueError` if the model has
    not the outputs of the metric or the zone (it lists the zones that have them), or does not simulate one run
    period. The percentages and the means raise a `ValueError` when the zones have no occupied hours in the run
    period.
  - `accim/parametric_and_optimisation/objectives.py`, `RunPeriodReader`: the class of the readers that keep the state
    of the model with which they are set up, `WorstPeriodDeviation` and `SetComfort`. It has what both share: the rows
    of the run period of an output after those of the sizing periods (`_run_period_values`, as it was in
    `WorstPeriodDeviation`), the check that `setup` has run, and the sentence that says what the simulations of
    `run_parametric_simulation` can do instead (`PARAMETRIC_ALTERNATIVE`). `WorstPeriodDeviation` gives the same
    values and raises the same errors (the 40 tests of `tests/parametric_and_optimisation/test_objectives.py` pass as
    they were); the message of the one that was not set up now says that it can be an objective too.
  - `accim/parametric_and_optimisation/main.py`. `set_output_readers` takes `readers`, a list of readers of besos
    given as objects, which follow those of the data frames in the outputs of the problem (a `TypeError` otherwise):
    the objectives of both kinds of simulations were the rows of the two data frames only, so a reader of several
    outputs could be a constraint or an `add_output`, not an objective. The evaluators, which gave each model its own
    copy of a `WorstPeriodDeviation` and set up those of the `add_outputs`, do so with every `RunPeriodReader`
    (`_readers_with_model_state`); the signature of a checkpoint of an optimisation has the metric of the reader
    (`_READER_SIGNATURE_FIELDS`); and the `ValueError` of `run_parametric_simulation`, whose workers make their
    readers again from the output and the reducer of each one, names the class of the reader and what to do instead.
  - `accim/sim/comfort_hooks.py`: the docstring of `Sun2026SetpointHook` points to the reducers and the reader.
  - Documentation. `docs/source/parametric_and_optimisation.rst`: in step 3, the paragraph *The comfort of the
    setpoints of the SET* (the three reducers, with the readers of the outputs of each zone and the percentage of the
    occupied hours after the run) and the argument `readers`; in step 5, `SetComfort` with its metrics and an
    optimisation with it as an objective, two constraints and two `add_outputs`; and the bullets of the outputs of the
    hooks, which point to them. `docs/source/4_detailed use.md`: a paragraph in section 4.9.3. The two examples were
    run as they are written (two days of July, with the fallback of the EMS).
  - Tests. New: `tests/parametric_and_optimisation/test_set_comfort_objectives.py` (16; four of them with EnergyPlus):
    the names of the outputs against those of the hooks; the three reducers and their checks; the arguments of
    `SetComfort`; its seven metrics for a zone and for the building with hand-made results, at both frequencies, with
    the rows of a design day before those of the run period, a skipped 29 February and a copy made with pickle; its
    values as constraints of platypus; its errors (an output or a frequency that the results have not, a NaN, no
    occupied hours); its place in the problems of the parametric module (the `ValueError` of
    `run_parametric_simulation`, the copies of the evaluators, the signature of the checkpoints, the argument
    `readers` and its `TypeError`); what its `setup` reads of a model and adds to it; an evaluation of besos of a week
    with design days, against the hourly outputs of the evaluation; a parametric simulation with the three reducers
    and with readers given as objects, against the CSV files of its simulations; an optimisation with `SetComfort` as
    an objective, a constraint and three `add_outputs` (with the fallback of the EMS); and an optimisation with the
    hook of comfort standard 24, in a process of its own, and the reducers of the zones. No test was changed.
- Measurements (2026-12-12; the sample model of two zones in Seville in full air-conditioning, EnergyPlus 25.1, hourly
  outputs):
  - A week of July (12 to 18) with the fallback of the EMS and the four design days of the model, in an evaluation of
    besos with the 21 readers of the seven metrics of the building and of the two zones: 115.83 of the 120 occupied
    hours of the building within the band (96.53 %; 57.67 and 58.17 of the 60 of each zone), a mean causal TSV of the
    occupied hours of 0.402 (0.407 and 0.396 in the zones; the means of all the hours of the week, 0.358 and 0.351),
    and no hours at a setpoint limit: the values calculated from the hourly outputs of the evaluation, without the 96
    rows of the design days (which have 36 occupied hours of each zone). With the outputs at timestep frequency (576
    and 1008 rows), the same values to 15 significant figures.
  - The same week with the outdoor units of the VRF systems at 1.5 kW of rated cooling capacity and a temperature
    range of 22 to 40 °C (the evaluation of the tests): 38 of the 120 occupied hours within the band (31.7 %), a mean
    causal TSV of 0.692, and 335.67 hours at a setpoint limit (the heating setpoint of both zones, in every timestep
    but the first).
  - A day of July (15) with the hook of comfort standard 24, in an optimisation whose parameter is `tsv_limit`: with
    the band of ±0.5, 23.67 of the 24 occupied hours of the building within it (98.6 %), a mean causal TSV of 0.372
    and 129.2 MJ of cooling; with that of ±1.0, 23.17 hours (96.5 %), 0.638 and 46.0 MJ. The hours out of the band are
    those of the second zone when it arrives at its cooling setpoint, which is the limit of the band: 20 minutes of
    the hour that ends at 12:00 with the band of ±0.5 (the hourly mean of its causal TSV, 0.499) and 50 minutes of the
    two hours that end at 15:00 and 16:00 with that of ±1.0 (0.967 and 1.002).
  - The example of step 3 of the documentation (two days, the fallback of the EMS, `tsv_limit` of 0.5, 0.7 and 1.0):
    23.5 and 23.5, 24.0 and 21.83, and 23.83 and 20.5 of the 24 occupied hours of the two zones within each band, and
    283.5, 234.4 and 121.0 MJ of cooling. The example of step 5 (six evaluations of NSGAII, comfort mode 2 with
    `set_offset` from 1 to 5 K): every evaluation was within the band in all the occupied hours, with a mean causal
    TSV of the occupied hours from 0.12 (an offset of 1.49 K) to 0.36 (4.45 K) and from 403 to 322 MJ of the HVAC
    system.
- Left for the author to decide, in a new entry of `TODO.md` ("The objectives of the comfort of the SET: what is
  left"; the choices, in `notes/decisions.md`, 2026-12-12, provisional): whether the simulations of
  `run_parametric_simulation` should read the readers that keep the state of a model (`SetComfort` and
  `WorstPeriodDeviation`); and whether the occupied hours in which a zone passes a limit of the band when it arrives
  at a setpoint that is that limit (comfort mode 1) should count as out of the band, as the output
  `HoursInCausalBand_<zone>` counts them now.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69, pythermalcomfort
  4.8.1):
  - The new test module, in the whole suite below: `tests/parametric_and_optimisation/test_set_comfort_objectives.py`
    (16 passed in 1 min 5 s; its four tests with EnergyPlus, 1 min 2 s). The tests of the reducers and of
    `WorstPeriodDeviation` of before (`tests/parametric_and_optimisation/test_objectives.py`, 40, none changed) passed
    with the class that the two readers now share.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2515 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 18 min 38 s: the 2500 tests of the entry below, each with its name, and 16 more.
    The copy had the code, the tests and the docs of this entry; its notes, which no test reads, were written while
    the suite ran.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on that copy, with the docs of this commit): exit
    0 in 2 min 13 s, with the 59 lines of warnings that it had before this task.
- Next step: the two extensions that are left, in their order (`TODO.md`, the entry of the extensions): the parameters
  types of the setpoints of the SET in the parametric tab of the GUI, and the notebook.

### 2026-12-10
#### [done] A faster hook of comfort standard 24: the SET with the function of the two-node model of pythermalcomfort (branch `claude/parametric-set-setpoints`, #12)
- Context: the ninth of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry of the
  extensions, which loses its line "A faster hook of comfort standard 24"). The hook of comfort standard 24 calculates
  its setpoints by bisection of the SET for each zone in each timestep: a year of the sample model took 7 min 30 s
  with it, against 33 s with EnergyPlus alone, and of the 34.8 s of two days some 33 s were neither eppy nor
  EnergyPlus (2026-12-09). The entry said to measure first where they went (the first calls of pythermalcomfort and
  numba, or the bisection itself), and named the table of `SetSetpointHook(method='table')` as a pattern.
- Where the time went (measured on 2026-12-10 with the code of the commit before; the output IDF of comfort standard
  24 of the sample model in Seville in full air-conditioning, 15 to 17 July, outputs at timestep frequency; EnergyPlus
  25.1, Python 3.14.3, pythermalcomfort 4.8.1, numba 0.68.1, numpy 2.4.6; with the whole suite of the commit before
  running on the same server, so these are approximate):
  - `run_simulation` with the hook that the model keeps took 46 to 49 s, 37.3 s of them in the hook: 34.7 s in its
    10966 bisections (3.17 ms each) and 2.3 s in the SET of the zones that it reports. The rest: 3.2 to 3.6 s to
    import pythermalcomfort (`prepare`), 1.8 s in the two times that the model is read with eppy (one of them to make
    the hook that it keeps, which takes 1.3 s with it), about 0.9 s in the EMS programs, which run in Python, and
    about 1.9 s in EnergyPlus itself. The first SET of a process took 0.02 s besides the import (numba loads the
    compiled functions from its cache on disk), so the first calls were not the problem.
  - The hook ran in 5485 calls of its calling point: 4188 of them (76 %) in the four design days of the sizing and in
    their warm-up days, 865 in the six warm-up days of the run period and 432 in its three days. So most of the time
    of a short simulation with the hook does not depend on its length (the "47 s whatever the length" of 2026-12-09).
  - A call of `set_tmp` with the two temperatures of a step of the bisection took 206 to 228 µs: about 190 µs whatever
    the size of its arrays and 11 µs for each set of inputs. `set_tmp` validates its inputs (`SETInputs`), calls
    `two_nodes_gagge`, which validates them again (`GaggeTwoNodesInputs`) and makes a `numpy.vectorize` of the
    function of the two-node model that numba compiles (`_gagge_two_nodes_optimized`), and that function takes 7.6 µs
    for each set of inputs. So nine tenths of the time of each SET were neither the model nor the bisection. (The
    argument `calculate_ce=True` of `set_tmp`, which calls a function compiled for arrays, gives another SET: that of
    the cooling effect, without the term of the activity in the convective coefficient.)
- Changes:
  - `accim/sim/comfort_hooks.py`, the SET. `standard_effective_temperature` calculates the SET with
    `_gagge_two_nodes_optimized` itself (`_two_node_set`): the inputs are broadcast and given one set at a time, as
    numbers of Python, with the arguments that `set_tmp` gives through `two_nodes_gagge` (`_TWO_NODE_ARGUMENTS`: the
    defaults of both, with their types, so that numba runs the function that it has compiled for `set_tmp`), and with
    the vapour pressure of the air calculated with numpy from the arrays of the call, as `two_nodes_gagge` does
    (`pythermalcomfort.psychrometrics.p_sat_torr`). The first SET of each process chooses the function
    (`_choose_set_function`, kept in `_SET_FUNCTION`): it compares that of the two-node model with `set_tmp` in five
    sets of inputs (`_SET_CHECKS`), bit by bit, and uses it only if they are equal; else (pythermalcomfort does not
    have the function where 4.8.1 does, it takes other arguments, or its SET differs) every SET is that of `set_tmp`,
    with a `UserWarning` that says which of the three it was and that the results are the same. The environment
    variable `ACCIM_SET_TMP` (`SET_TMP_VARIABLE`; any value but `''` and `'0'`) asks for `set_tmp` without the
    comparison. The inputs that are not numbers or arrays of numpy of numbers (`_are_numbers`: lists, None, strings,
    booleans, empty arrays; also the numbers that `set_tmp` refuses, those of numpy of 16 bits and the whole numbers
    of Python that do not fit in 64 bits) and the postures other than `'sitting'` and `'standing'`
    (`_TWO_NODE_POSITIONS`) get the SET of `set_tmp`, with its checks and its errors. `set_tmp` is still imported in
    every call (`_set_tmp`), so without pythermalcomfort every SET raises the `ImportError` that says how to install
    it.
  - `accim/sim/comfort_hooks.py`, the bisection. `_bisect` (that of the four hooks) does its arithmetic with the
    numbers of Python instead of with arrays of numpy of two values: the same temperatures, in 0.1 ms less for each
    bisection. The index still gets an array of numpy of the two temperatures of each step.
  - Docstrings: the module, `SetSetpointHook` (the time of its table and of its bisection) and its method `prepare` in
    `accim/sim/comfort_hooks.py`; the times of the simulations with the hooks that the models keep in
    `accim/sim/energyplus_api/model_hooks.py` and `accim/parametric_and_optimisation/set_setpoints.py`.
  - Documentation. `docs/source/4_detailed use.md`: in section 4.9.2, the times of the two methods of the hook of the
    SET and the new paragraph *The function of the SET* (what accim calls, the comparison of each process, the warning
    and the fallback, the inputs that `set_tmp` still gets, `ACCIM_SET_TMP`); in 4.9.3, the time of the three days of
    comfort standard 24 with its hook. `docs/source/parametric_and_optimisation.rst`: the times of the simulations
    with `'set setpoints'` and `'sun2026 setpoints'`, and those of `'athb setpoints'` and `'pmv hook setpoints'`,
    measured again.
  - Tests. New: `tests/core/test_set_function.py` (7): the SET of accim against `set_tmp`, bit by bit, in 1500 random
    sets of inputs (numbers and arrays of two and of seven values, standing and sitting, from -15 to 60 °C) and 200 of
    whole numbers, with inputs that are not finite, and that the first SET chooses the function of the two-node model
    without a warning with the pythermalcomfort of the environment; the choice of the first SET of a process (without
    the function or its module, with other arguments, with another SET by its last bit, with another vapour pressure,
    and with the environment variable: the SET is that of `set_tmp` in every case, with the warning that says why);
    every SET needs pythermalcomfort, also once the process has its function; the inputs that are not those of the
    hooks get the SET, the type and the errors of `set_tmp` (thirteen cases through `set_tmp`, among them the numbers
    that it refuses, and twelve through the function of the two-node model, counted); the bisection against that of
    before in 3000 cases, with indices that are not numbers; the setpoints and the SET of the zones of six hooks in
    six cases each, and a table of 101 relative humidities, against those with `set_tmp` and the bisection of before;
    and a simulation of one day of the output IDF of comfort standard 24 with EnergyPlus 25.1, with and without the
    environment variable, each in a process: the same results, digit by digit (`run.csv`, and `run.eso`, `run.mtr`,
    `runZsz.csv` and `runMeter.csv` but for the line of their date).
- Measurements, after (2026-12-10, the same server with nothing else running; the times with `set_tmp` are those of
  the same code with `ACCIM_SET_TMP=1`):
  - A SET with the two temperatures of a step of the bisection: 29 to 31 µs, against 204 to 212 µs with `set_tmp`;
    with numbers, 17 against 185 µs. A bisection of both setpoints of a zone of the hook of comfort standard 24 (13
    SET of two temperatures): 0.43 ms (0.45 ms in a second run, with the code of the commit), against 2.81 ms (2.77
    ms) with `set_tmp` and 2.96 ms with `set_tmp` and the bisection of before, with the same setpoints. The table of a
    hook of the SET (101 bisections): 0.04 s, against 0.24 to 0.26 s. The first SET of a process: 4.1 to 4.5 s, those
    of importing pythermalcomfort, as before.
  - The three days of July above (`run_simulation` with the hook that the model keeps, in a process; twice): 14.4 and
    15.1 s, against 43.1 s with `set_tmp`. The hook: 5.6 and 5.8 s (5.2 and 5.4 s in its 10966 bisections, 0.47 to
    0.49 ms each, and 0.3 s in the SET of its zones), against 34.3 s (31.7 s in its bisections, 2.89 ms each, and 2.3
    s in the SET of its zones). The rest, as before: 3.3 to 3.6 s to import pythermalcomfort, 1.8 s to read the model
    twice with eppy, and EnergyPlus with the EMS programs in Python. The results of these three runs: `run.csv`,
    `runMeter.csv`, `runZsz.csv`, `run.eso`, `run.mtr`, `run.eio` and `run.rdd` are the same files with the function
    of the two-node model and with `set_tmp`, byte by byte (the runs began in the same minute, so the line of the date
    of the last four is the same too).
  - The simulations as the parametric module runs them (`run_kept_hook_simulation`: a new process for each one; the
    sample model in Seville in full air-conditioning, hourly outputs), for 2 days of July, 7 days and a year (those of
    2 days and of a year, twice with the code of now). With the hook of comfort standard 24 (the model without the
    fallback of the EMS, as those that the parametric module simulates with the hook): 17.3 and 16.8 s, 18.9 s, and
    120.9 and 117.3 s, against 44.4, 48.5 and 419.2 s with `set_tmp` (50 s for two days and 7 min 30 s for a year on
    2026-12-09). With the hook of the SET and its table: 11.7 and 11.2 s, 13.2 s, and 64.2 and 61.1 s (12.3, 12.4 and
    65.2 s with `set_tmp`: its table is made once). With EnergyPlus alone (the model with the ACCIS, without a hook):
    2.2 and 2.3 s, 2.6 s, and 34.5 and 33.5 s. So a simulation with a hook takes some 9 s more than with EnergyPlus
    alone whatever its length, some 15 s with the bisections of comfort standard 24 (those of the design days of the
    sizing and of the warm-up days), and, for a year, about 1.6 and 3 times the time of EnergyPlus alone besides them
    (11 times with `set_tmp`).
  - The output IDF of comfort standard 24 of `AddAccis`, which has the objects of the fallback of the EMS too (with
    the Pierce model of its People objects, which EnergyPlus calculates in each timestep), in the same way: 17.9 and
    16.4 s, 19.7 s, and 126.0 and 117.1 s with its hook (47.9, 53.6 and 416.7 s with `set_tmp`), and 2.4 s, 2.6 s, and
    41.2 and 39.6 s with EnergyPlus alone, whose setpoints are those of the feedback.
  - The other hooks, whose `_bisect` is the same one: a bisection of the ATHB takes 0.57 ms and one of the PMV 0.99 ms
    (`pmv_athb` and `pmv_ppd_iso` with two temperatures, 54 and 55 µs), so they are now the slow ones. Two days and a
    year of the sample model took 17.9 and 134.5 s with `'athb setpoints'`, and 22.1 and 183.0 s with `'pmv hook
    setpoints'` (23.0 and 192.6 s with numbers for its occupants); earlier that day, with the bisection of before and
    with other simulations running, 19 s and 2 min 35 s, and 24 to 25 s and 3 min 35 s to 3 min 50 s.
  - The tests with EnergyPlus that the documentation quotes, run alone:
    `test_the_set_setpoints_by_bisection_in_energyplus` (two days by bisection), 18.8 s (45.4 s in the whole suite of
    the commit before); `test_the_set_setpoints_in_energyplus` (a week with the table), 16.0 s as the first test of
    its process, with the imports (12.7 s in that suite).
- Left as it was, in a new entry of `TODO.md` for the author to decide ("The time of the simulations with the hooks,
  after the faster SET: what is left"): the bisections of the hooks of the ATHB and of the PMV, the import of
  pythermalcomfort and the two reads of the model in each simulation with a hook, and the bisections of the design
  days of the sizing. The choices of the implementation, provisional, are in `notes/decisions.md`.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69, pythermalcomfort
  4.8.1):
  - The new test module, in the whole suite below: `tests/core/test_set_function.py` (7 passed in 48 s). The modules
    whose tests run the hooks that calculate the SET (`tests/core/test_comfort_hooks.py`,
    `tests/core/test_sun2026_set.py`, `tests/core/test_people_set_inputs.py`, `tests/core/test_set_fallback.py`,
    `tests/core/test_sun2026_add_accis.py`: 120 tests, the same ones as before, none changed) passed in 10 min 54 s,
    against 18 min 24 s in the suite of the entry below; `test_the_set_setpoints_by_bisection_in_energyplus` took 17.6
    s in it, against 45.4 s.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2499 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 13 min 59 s: the 2493 tests of the entry below and 7 more. The copy had the code,
    the tests, the docs and the notes of this entry; after the run, only these totals were written in this file and in
    `notes/work-log.md`.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on a copy, with the docs of this commit): exit 0
    in 2 min 6 s, with the 59 lines of warnings that it had before this task.
- Next step: none of the list is begun. The author asked on 2026-12-10 to finish the tasks that were begun and to
  leave the others pending: the objectives and constraints of the comfort of the SET, the parameters types of the
  setpoints of the SET in the parametric tab of the GUI, and the notebook (`TODO.md`, the entry of the extensions).

#### [done] Comfort standard 24 (INT Sun2026 SET) in `AddAccis`, with its hook and the fallback of the EMS (branch `claude/parametric-set-setpoints`, #12)
- Context: the eighth of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry "`AddAccis` with
  comfort standard 24 and the fallback of the EMS", which is closed). Comfort standard 24, the causal SET band of Sun,
  Brager & Schiavon (2026), had no EMS code: `AddAccis` raised a `ValueError` with it, and its models were made in two
  steps (the output IDF of another comfort standard, then `apply_sun2026_setpoints`), with the comfort temperature and
  the applicability limits of that other comfort standard in the outputs and its name in the name of the file. The
  author asked for `AddAccis` to write it, with the fallback of the EMS; the design of its arguments, of the comfort
  temperature and the applicability limits of its zones and of the People objects was left to this task (the
  definition of done of the entry).
- Changes:
  - `accim/sim/ems`. Comfort standard 24 has EMS code in the models prepared for it:
    `setpoint_lines.SETPOINT_LINES[(24, None)]` are the static setpoints of the zone with the tolerance (`set ACST =
    StaticACST+ACSTtol`, `set AHST = StaticAHST+AHSTtol`), those of the timesteps in which neither the hook nor the
    feedback of the EMS gives the setpoints (the first one of each environment with the EMS backend, and those with an
    activity level of 0), whatever the comfort mode is; `setast.HOOK_COMFORT_MODES = {24: [1, 2]}` gives it the
    subprogram `SetAST_CS24_0`, which `master_program_lines` and `subprograms` write only when comfort standard 24 is
    given (`_comfort_modes`), so the models with the code of all the comfort standards, and the golden files, do not
    change; `static_setpoints.COMFORT_STANDARDS` is `{23, 24}`, so its zones have the inputs `StaticAHST` and
    `StaticACST` (20 and 28 °C by default, `static_heating_setpoint` and `static_cooling_setpoint`). The other
    programs of the comfort standard of the zones (`set_comfort_standard_code`) are those that a comfort standard
    without a branch in their chains already got: `SetAppLimits` sets the four applicability limits to 50, `ApplyCAT`
    and `SetComfTemp` do nothing, `CountHours_<zone>` has the branch of PMOT, and `SetVST` takes the midpoint of the
    setpoints out of the limits. Comments of `inputs.py`, `objects.py` and `programs.py`.
  - `accim/sim/generation.py`. `GenerationArguments` has `tsv_limit`, `set_offset`, `ems_relaxation` and `ems_slope`
    (None by default) and no longer refuses comfort standard 24; `combinations` gives those of its categories (80, 90)
    and comfort modes (1, 2), and skips those of comfort mode 2 without `set_offset`, with a warning that names them;
    `zone_arguments_errors` takes comfort standard 24 with its comfort modes; the new
    `hook_zone_arguments_errors(combination, zone_arguments)` gives the reasons why a zone cannot have another comfort
    standard, category or comfort mode in an output IDF of comfort standard 24, nor comfort standard 24 in another
    output IDF; the new `hook_setpoints_arguments(args, combination)` gives the arguments of `apply_sun2026_setpoints`
    for a combination of comfort standard 24 (its comfort mode and category, `tsv_limit`, `set_offset` with comfort
    mode 2 only, `ems_fallback=True`, `ems_relaxation`, `ems_slope`), and None for the others.
  - `accim/sim/accis.py`. `AddAccis(..., tsv_limit=None, set_offset=None, ems_relaxation=None, ems_slope=None)`, after
    `idf_writer`: the four are checked before any model is read (`comfort_hooks.check_sun2026_arguments`), each input
    IDF with the ACCIS is checked for the hook before any output IDF is written (`_check_sun2026_model`, which names
    the input IDF: the schedules of the People objects that the hook and the Pierce model need), and a warning tells
    of those given that no output IDF uses (`_warn_unused_sun2026_arguments`: without comfort standard 24 or with the
    PMV-based setpoints, and `set_offset` without comfort mode 2). `_write_output_idfs` reads a model of its own for
    each output IDF of comfort standard 24 (the objects of its hook are not those of the other output IDFs, which are
    still one model saved with the arguments of each combination), sets the arguments of the combination in it and
    then calls `apply_sun2026_setpoints(idf, **hook_arguments)`, after the minimum heating setpoints of the zones,
    which the hook reads for its warning. The message of the estimated size of the results has a note with the number
    of output IDFs of comfort standard 24 of each input IDF, whose outputs of the hook the estimate does not count
    (`_results_size_message(sizes, output_idfs, hook_idfs=0)`). `modify_accis` raises a `ValueError` when a zone would
    get comfort standard 24 (in all the zones or in `zone_arguments`, also in the models of earlier versions), or
    another category or comfort mode in a zone that has it (`_check_hook_standard_zones`, before anything changes);
    the other arguments of those zones are changed as those of any zone, and a zone can leave comfort standard 24 (it
    keeps the objects of the hook, as a model of the two steps). The docstrings of `AddAccis` and `modify_accis`.
  - `accim/sim/comfort_hooks.py`. New: `check_sun2026_arguments(tsv_limit, set_offset, ems_relaxation, ems_slope)`
    (the checks of `sun2026_set_setpoints` and of the fallback, without the warning of the extrapolation, which the
    function that prepares each model gives) and `check_sun2026_model(building)` (what `apply_sun2026_setpoints` with
    the fallback needs of a model, without changing it), both in `__all__`. `modify_set_setpoints` keeps the inputs
    `CAT` and `ComfMod` of the zones of comfort standard 24 in step with the category and the comfort mode of the hook
    (`_set_hook_standard_inputs`; the zones of another comfort standard, those of the models of the two steps, keep
    theirs). The docstring of `apply_sun2026_setpoints`.
  - `accim/sim/standards.py`. `hook_comfort_standard_error(24)` is now the reason why a zone cannot get comfort
    standard 24 by changing its comfort standard only ("…needs the objects of the hook of the backend of the Python
    API of EnergyPlus that sets its setpoints and of the feedback of the EMS that follows them (ems_fallback=True):
    generate the model with AddAccis (comfort_standard=[24]), or with another comfort standard and prepare it with
    accim.sim.comfort_hooks.apply_sun2026_setpoints"), instead of "…has no EMS code…".
  - `accim/utils/ems_code.py`. `get_setpoint_ems_code`, `get_setpoint_ems_programs` and `print_setpoint_ems_code` take
    comfort standard 24, with a header that says that its setpoints are those of its hook or of the feedback of the
    EMS and that the code is that of the timesteps without them (the category and the comfort mode, "of the setpoints
    of its hook").
  - `accim/sim/preview.py`. `compute_setpoints` raises a `ValueError` with comfort standard 24 without
    `hook_setpoints` (its setpoints depend on the simulation); with them, it gives the setpoints of the hook and the
    static ones in the timesteps without them, `ComfTemp` NaN and `applicable` 0. `accim/sim/prompts.py`: a comment
    (the prompts still do not offer comfort standard 24, whose arguments they do not ask).
  - `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`. `modify_ComfStand` raises a `ValueError` when
    it would give comfort standard 24 to a model whose zones do not have it (`_check_hook_standard`; before, the zones
    got a comfort standard without EMS code and EnergyPlus stopped at the first timestep), and `modify_CAT` and
    `modify_ComfMod` when they would change those of the zones of comfort standard 24 (`_check_hook_standard_input`).
    Docstrings of `parameters.py` and a comment of `params_dicts.py` (the static setpoints).
  - `accim/gui`. `forms.comfort_standard_choices(hook_standards=True)` has comfort standard 24 (the table of the zones
    asks for it without, `zone_field_choices`); `forms.SUN2026_FIELDS` (the four arguments, empty by default),
    `SUN2026_STANDARDS`, `sun2026_arguments(form)` and `STATIC_SETPOINT_STANDARDS = (23, 24)`; `add_accis_arguments`
    passes the four arguments with comfort standard 24 and the setpoint type `temperature`, before the zones are
    checked (the offset decides whether comfort mode 2 gives output IDFs), and `zone_arguments_problems` has the
    reasons of `hook_zone_arguments_errors`. `app.py`: the four fields in the frame of the comfort models, enabled
    with comfort standard 24 (`sun2026_widgets`), and the message of no output IDFs names the offset of comfort mode
    2.
  - Golden master. `tests/core/golden_master/configs.py`: `b23_vrf_ac_sun2026` (`vrf2zones`, comfort standards 1 and
    24, categories 1, 80 and 90, comfort modes 1 and 2, with the defaults of the arguments: 4 output IDFs, two of each
    comfort standard, since comfort mode 2 of 24 gives none without the offset) and `b24_vrf_mm_sun2026_arguments`
    (`vrf_mm`, comfort standard 24 with `tsv_limit=0.7`, `set_offset=2.5`, `ems_relaxation=0.4`, `ems_slope=0.9`, the
    static setpoints 19 and 27 °C and a minimum heating setpoint of 18 °C; HVAC modes 0 and 2 and ventilation controls
    0 and 2: 6 output IDFs), and `NOT_IN_LEGACY`, the configurations that accim 0.x cannot run. `runner.py`:
    `names_to_write(only, legacy)`, with which `write --legacy` skips them (and says so). Their golden files,
    `golden/b23_vrf_ac_sun2026.txt.xz` and `golden/b24_vrf_mm_sun2026_arguments.txt.xz`, are the outputs of this day;
    the other 31 did not change (the test compares them). The README (33 configurations).
  - Documentation. `docs/source/4_detailed use.md`: section 4.2 (the table of the arguments, with a row for the four
    new ones; the comfort standard in the table of the comfort standards and a paragraph after it; the list of the
    arguments), 4.2.1 (the zones, `modify_accis`), 4.3 and 4.3.1 (the EMS code of the setpoints, `compute_setpoints`),
    4.6.1 (check 4 needs the outputs of `add_people_input_outputs`), 4.9 (the kept hooks), 4.9.3 (the two ways, and a
    new part, *Comfort standard 24 in `AddAccis`*, with two examples run as they are written: the arguments, the
    categories, comfort modes and zones, the EMS code and the counters of the hours, the simulation with each backend
    and its measurement, the equivalence with the model of the two steps, and how to change it and check it) and 4.10
    (the GUI). `docs/source/parametric_and_optimisation.rst`: what the parameters of the ACCIS do with comfort
    standard 24. `CHANGELOG.md`: besides the entries of this task, two sentences of the entries of comfort standard 24
    and of its fallback of the EMS (*Added* of Unreleased), which said that `AddAccis` does not take it, say since
    when it does.
  - Tests. New: `tests/core/test_sun2026_add_accis.py` (14: the EMS code of comfort standard 24; its combinations and
    the warning of comfort mode 2 without the offset; the arguments of the zones; `compute_setpoints`; `AddAccis` in
    full air-conditioning and in mixed mode with the four arguments, next to INT EN16798, whose output IDFs are byte
    by byte those of a call without comfort standard 24; the output IDF against the model of the two steps, object by
    object, in `vrf_ac` and `vrf_mm`; the errors before any output IDF is written; the warnings of the arguments that
    are not used; `modify_accis`; the parameters of the ACCIS; and two with EnergyPlus, below), two in
    `tests/core/test_gui.py` (the form, and the window with its four fields), `b23`, `b24` and
    `test_the_configurations_of_comfort_standard_24_are_not_run_with_accim_0_x` in `tests/core/test_golden_master.py`.
    Tests whose specification changed with this task, none skipped or weakened: (1)
    `test_comfort_standard_24_has_no_ems_code` of `tests/core/test_sun2026_set.py`, which fixed that `AddAccis`, the
    arguments of the zones, the EMS code of the setpoints and the list of the GUI refused comfort standard 24, is now
    `test_comfort_standard_24_needs_the_objects_of_its_hook`: the new message of `hook_comfort_standard_error`, and
    the four take it; (2) the case of comfort standard 24 of `test_the_arguments_that_give_no_setpoints_are_rejected`
    of `tests/core/test_ems_code.py` ("has no EMS code") is replaced by two: comfort mode 3 and category 85 are not
    those of comfort standard 24; (3) the case of comfort standard 24 of
    `test_the_arguments_of_a_zone_must_give_setpoints` of `tests/core/test_zone_arguments.py` (the same message) is
    replaced by three: its category and comfort mode are valid, comfort mode 3 and category 85 are not; (4) the
    docstring of `tests/core/test_golden_master.py` (33 configurations).
- Measurements (2026-12-10; the sample model in Seville, EnergyPlus 25.1, 6 timesteps per hour, pythermalcomfort
  4.8.1, outputs at timestep frequency; the People objects of the model: 1.06 met, 0.137 m/s, 0.5 clo in summer; the
  output IDF of comfort standard 24, category 80, comfort mode 1, with the defaults):
  - The output IDF against the model of the two steps (`AddAccis` with JPN Aqilah 2025 in comfort mode 0, whose
    setpoints are the same static ones, then `apply_sun2026_setpoints(ems_fallback=True)`, saved with all the digits
    of its numbers): the same objects, but for the EMS programs of the comfort standard (`SetAST_CS24_0` against
    `SetAST_CS23_0` and `SetAST_CS23_1`; `ApplyCAT`, `SetAST_Master`, `SetAppLimits`, `SetComfTemp`,
    `CountHours_<zone>`, `SetInputData_<zone>` and, in mixed mode, `SetVST`). A first comparison of their results
    differed at the 1e-8 to 1e-10 level: the model of the two steps had been saved with `idf.saveas`, which writes the
    coefficients of the curves of the VRF systems with 7 digits; saved within `numbers_with_all_digits()`, the results
    are the same.
  - 15 to 17 July in full air-conditioning (432 timesteps; `tests/core/test_sun2026_add_accis.py` reproduces it): with
    the EMS backend, and with the backend of the API and the hook that each model keeps, the results of the two models
    are the same, digit by digit, but for 17 of the 118 columns, those of the code of the comfort standard: the
    comfort temperature (0 with comfort standard 24), the inputs and the applicability limits that the ACCIS reports
    (`z_test_*`: the limits are 50) and the hours with applicability (all of them `Discomfortable Non Applicable Cold
    Hours` with comfort standard 24). The same in mixed mode (HVAC mode 2, ventilation control 0) in those days, in
    which the windows of the zones do not open, with both backends; and from 15 to 17 May, in which they open in 106
    and 118 of the 432 timesteps, with the EMS backend (the test).
  - The feedback against the hook, in those days of July, in Block1_Zone1 / Block1_Zone2 (the setpoints without the
    tolerance; the feedback with EnergyPlus alone minus the hook): the first three cooling setpoints are 28.0 (the
    static one), 28.61 and 28.63 °C with the feedback, against 28.54 / 28.52, 28.54 and 28.58 °C with the hook; from
    the second day (288 timesteps), cooling setpoints +0.198 / +0.222 K on average (0.375 / 0.382 K in absolute value,
    1.44 / 1.42 K at most), heating setpoints +0.061 / +0.077 K (0.121 / 0.208 K in absolute value, 0.50 / 0.67 K at
    most).
  - The time of one simulation of those three days (with the whole suite of the commit before running on the same
    server): 2.1 and 2.2 s with the EMS backend (two runs), 49.9 and 49.3 s with the backend of the API and the hook
    that the model keeps.
  - Check 4 of `verify_accim_simulation`: on the output IDF simulated with its hook, once `add_people_input_outputs`
    has requested the outputs that the sensors of the hook read, the hook gives its setpoints in the 432 timesteps and
    there is no mismatch (the SET, the causal TSV and the hours within the band are checked in 431: not in the first
    one, whose sensor of the mean air temperature read that of the timestep before it); on the simulation with the EMS
    backend, the zones are not checked (no hook ran: the setpoints are those of the fallback of the EMS).
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69, pythermalcomfort
  4.8.1):
  - The new and the changed test modules, in the whole suite below: `tests/core/test_sun2026_add_accis.py` (14 passed
    in 2 min 18 s), `tests/core/test_gui.py` (155 passed, two more than before), `tests/core/test_golden_master.py`
    (38 passed in 53 s, three more than before), `tests/core/test_sun2026_set.py` (32 passed, as before, one of them
    with its new name), `tests/core/test_ems_code.py` (36 passed, one more than before) and
    `tests/core/test_zone_arguments.py` (34 passed, two more than before).
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2492 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 23 min 16 s: the 2471 tests of the entry below and 22 more. The copy had the
    code, the tests, the docs and the notes of this entry; after the run, only these totals were written in this file
    and in `notes/work-log.md`.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on a copy, with the docs of this commit): exit 0
    in 1 min 54 s, with the 59 lines of warnings that it had before this task.
- Next step: a faster hook of comfort standard 24 (`TODO.md`, the entry of the extensions): the 50 s of the three days
  above against the 2 s of EnergyPlus alone are its subject; measure first where they go.

#### [done] The fallback of the EMS for the setpoints of the SET of `apply_set_setpoints` (branch `claude/parametric-set-setpoints`, #12)
- Context: the seventh of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry of the
  extensions). Comfort standard 24 had a fallback in the EMS since 2026-11-18 (`accim.sim.ems.set_feedback`,
  `apply_sun2026_setpoints(ems_fallback=True)`): a feedback of the setpoints on the SET of the Pierce model of
  EnergyPlus, with which its models run with EnergyPlus alone. The setpoints of the SET of `apply_set_setpoints` had
  none: their models needed the backend of the Python API and the hook, in `run_ep`, in the parametric module (a new
  process and, by bisection, some 13 s for each day of the sample model) and in the EnergyPlus versions before 24.2
  not at all. `set_set_feedback_code` already took the two setpoints of the SET.
- Changes:
  - `accim/sim/ems/set_feedback.py`. `program_lines` and `set_set_feedback_code` take `band`, `tsv_slope` and
    `tsv_intercept` None: the program of the zone then has no lines of the causal TSV (`TSV_causal_<zone>` and
    `HoursInCausalBand_<zone>`, 32 lines instead of 39) and declares none of their variables; with a band, the lines
    are those of before (the tests of comfort standard 24 compare them). The docstring of the module tells the two
    uses and has the measurement below.
  - `accim/sim/comfort_hooks.py`. `apply_set_setpoints(..., ems_fallback=False, ems_relaxation=None, ems_slope=None)`:
    with `ems_fallback=True`, the People objects get the Pierce model and the output of its SET, the zones the
    program `SetSETFeedback_<zone>` (which `RunACCIS_<zone>` runs right after `SetAST` and right before
    `ApplyHookSetpoints_<zone>`) with the two setpoints of the SET, the range of the hook, the relaxation and the
    slope (0.5 and 1.0 by default, those of comfort standard 24), skipping the timesteps with an activity level of 0
    as the hook, and the model keeps `ems_fallback` (1), `ems_relaxation` and `ems_slope` with the arguments of its
    hook. The fallback takes the SET of EnergyPlus, with the schedules of the People objects and the mean radiant
    temperature of each zone, so it needs the hook that reads them: `method='bisection'`, `tr_mode='zone'`, and
    `met`, `clo`, `air_speed` and `air_speed_heating` None; otherwise the function raises a ValueError that names all
    the arguments given otherwise, before it changes the model (with the defaults of the function, `method='table'`
    and `tr_mode='equal_air'`). The checks of the relaxation and of the slope are now one helper of both functions
    (`_ems_fallback_arguments`; the messages of `apply_sun2026_setpoints` are those of before).
    `modify_set_setpoints` changes `ems_relaxation` and `ems_slope` in the models of `apply_set_setpoints` with the
    fallback (None for their defaults), refuses `air_speed_heating` in them, and writes the programs of the feedback
    again with the setpoints of the SET that the model keeps (also those of `set_midpoint` and `set_band`), the
    range, the relaxation and the slope (`_kept_feedback`, which had the band of comfort standard 24 only); with
    `check=False`, the way of the modifiers of the parametric module, a pair of setpoints that cross each other on
    the way is written as it is kept. In a model of `apply_set_setpoints` without the fallback, `ems_relaxation` and
    `ems_slope` raise the error of comfort standard 24 ("…is an argument of the fallback of the EMS, which this
    model has not"), and no longer "cannot change ems_slope".
  - `accim/parametric_and_optimisation`. `params_dicts.set_setpoints_params` has `ems_relaxation` and `ems_slope`
    (37 parameters; the modifiers of `param_set` and the classes `EmsRelaxation` and `EmsSlope` of `parameters.py`
    are those of `'sun2026 setpoints'`; `all_params` still has 79), after the parameters of the occupants of the hook.
    `setpoints_arguments` takes `ems_fallback`, `ems_relaxation` and `ems_slope` with `'set setpoints'` (they are
    arguments of the function). The models with the fallback need no hook (`needs_hook_backend`), so BESOS
    simulates them with EnergyPlus alone, as those of the other parameters types. No hook checks their setpoints
    then, so the patched `run_energyplus` of BESOS (`patches._check_feedback_setpoints`) reads the arguments that the
    model keeps from the text of its file and raises the ValueError of the hook for a heating setpoint of the SET
    that is not lower than the cooling one, before EnergyPlus runs (not in the test simulation of the available
    outputs, whose results are not read). The message of `check_hook_backend` for a model of an EnergyPlus version
    before 24.2 names the fallback of both parameters types.
  - `accim/gui`. The form of the setpoints of a hook passes the box of the fallback and the fields of its
    relaxation and slope with the setpoints `set` too (`forms.HOOK_SETPOINT_PARAMETERS`; a relaxation or a slope
    without the box is a `FormError`, as with `sun2026`), and the note of the tab tells what the fallback of the SET
    needs; the form does not check it: the error of the function is shown.
  - The messages and the docstrings that said that the fallback was that of comfort standard 24 only:
    `accim/sim/ems/hook_setpoints.py` (the `MissingHookWarning` and the error of `run_ep` name the fallback of both
    functions), `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`, `accim/utils/verification.py` (check 4:
    the zones simulated with the fallback are not checked, with either function, as before),
    `accim/parametric_and_optimisation/main.py`, `set_setpoints.py`, `parameters.py` and
    `funcs_for_besos/param_set.py`. The docstring of `run_ep` said that both backends simulate the models with the
    fallback with its setpoints: since 2026-12-10 the backend of the API gives each model the hook that it keeps, so
    it simulates them with those of the hook (the sentence is corrected; nothing changed in the code).
  - Documentation. `docs/source/4_detailed use.md`: section 4.9.2 (the signature, a new part, *The fallback of the
    EMS: `ems_fallback=True`*, with what it needs, the measurement and its limits, the arguments that the model
    keeps and `modify_set_setpoints`), and the mentions of the fallback in sections 4.6.1 (check 4), 4.9.1, 4.9.3
    and 4.10 (the GUI). `docs/source/parametric_and_optimisation.rst`: the row of `'set setpoints'` in the table of
    step 2, the parameters, the sensitivity analysis, a new example with `'set setpoints'` and the fallback, the
    People objects and the tips.
  - Tests. New: `tests/core/test_set_fallback.py` (9: the lines of the program without the causal band, the feedback
    in the Erl interpreter of accim, the model that the function prepares, its errors before the model changes, the
    model prepared without pythermalcomfort, `modify_set_setpoints`, and three with EnergyPlus: the measurements of
    three days of July and of January below, and the sample model of EnergyPlus 9.6, in a new Python session, skipped
    where that version is not installed) and `tests/parametric_and_optimisation/test_set_fallback_parameters.py` (6:
    the parameters, the models that the simulation objects prepare, `set_parameters`, the modifiers, the check of the
    patch of BESOS, and a parametric simulation with EnergyPlus alone); one new case of the wrong arguments of the
    form in `tests/core/test_gui.py`, and two new models in `tests/core/test_verify_hook_setpoints.py` (the fallback
    of the SET with its hook, which check 4 checks as the model without it, and without it, which it does not check).
    Tests whose specification changed with this task, none skipped or weakened: (1)
    `test_modify_set_setpoints_changes_the_kept_arguments` of `tests/core/test_hook_arguments.py`, whose case of
    `ems_slope` in a model of `apply_set_setpoints` expected "cannot change ems_slope" and now expects the error of a
    model without the fallback (and a new case, `ems_fallback`, which cannot be changed); (2)
    `test_the_parameters_of_the_setpoints_of_the_set` of
    `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` and
    `test_the_parameters_of_the_schedules_of_the_people_objects` of `test_people_inputs_parameters.py`, which takes
    the list of the first file and is not changed itself: the list of the parameters of `'set setpoints'` has the two
    new ones; (3) `test_the_arguments_of_the_setpoints_are_those_of_their_function` of the first of those files, where
    `ems_fallback` was the example of an argument that `apply_set_setpoints` had not (now `comfort_mode` is, and the
    arguments of the fallback are taken); (4)
    `test_what_the_simulations_with_the_hooks_of_the_athb_and_of_the_pmv_need` of `test_hook_setpoints_parameters.py`,
    with the new message of the models of an EnergyPlus version before 24.2; (5)
    `test_arguments_of_the_setpoints_of_the_hooks` of `tests/core/test_gui.py`, where `ems_fallback` was a field that
    the form left out with the setpoints `set` (now `tsv_limit` is, and a case with the fallback is added), and
    `test_the_setpoints_of_the_hooks_of_the_form_on_the_sample_model`, with the model of the SET with the fallback
    among those of the folder that `run_ep` simulates; (6) `test_check_4_of_the_simulations_without_the_hook` of
    `tests/core/test_verify_hook_setpoints.py`, which also checks the model of the SET with the fallback (the module
    simulates twelve models instead of ten).
- Measurements (2026-12-10; the sample model with the ACCIS in Seville, full air-conditioning, EnergyPlus 25.1, 6
  timesteps per hour, pythermalcomfort 4.8.1; setpoints of the SET of 21 and 27 °C; the People objects of the model:
  1.06 met, 0.137 m/s, 0.5 clo in summer and 1.0 clo in winter). Each measurement has three simulations: the model
  without the fallback with its hook (by bisection, with the mean radiant temperature of each zone), the model with
  the fallback with EnergyPlus alone, and the model with the fallback with its hook. The numbers are those of the
  fallback with EnergyPlus alone minus those of the hook, with the setpoints without the tolerance, in every timestep
  after the first day of each run, in Block1_Zone1 / Block1_Zone2:
  - With its hook, the model with the fallback gives the results of the model without it, digit by digit (the 112
    columns that both have), in every run.
  - 15 to 17 July (288 timesteps; `tests/core/test_set_fallback.py` reproduces it): cooling setpoints +0.112 / +0.115
    K on average (0.258 / 0.274 K in absolute value, 0.766 / 0.755 K at the 95th percentile, 0.987 / 0.982 K at most);
    heating setpoints −0.069 / −0.055 K (0.109 / 0.139 K in absolute value); with the cooling coil of the zone on in
    both simulations (181 / 175 timesteps), cooling setpoints −0.12 / −0.12 K (0.22 / 0.26 K at most); operative
    temperatures −0.113 / −0.123 K (0.724 / 0.825 K at most); electricity for cooling 486.74 against 481.76 MJ (+1.0
    %). EnergyPlus alone took 2.95 s, and the simulation with the hook 39.9 s. With `ems_slope=0.78`: cooling
    setpoints +0.355 / +0.365 K, heating setpoints −1.519 / −1.497 K.
  - 8 to 10 January (the same test file reproduces it), with the zones floating between the setpoints most of the
    time: with the default slope, cooling setpoints −0.607 / −0.606 K and heating setpoints +1.002 / +1.026 K; with
    `ems_slope=0.78`, −0.010 / −0.030 K (0.162 / 0.154 K in absolute value) and −0.094 / −0.091 K (0.124 / 0.121 K in
    absolute value). Electricity for cooling: 194.42 MJ (default) and 154.30 MJ (0.78) against 137.26 MJ; for heating:
    13.35 and 6.25 MJ against 20.23 MJ.
  - The week of 15 to 21 July (864 timesteps): cooling setpoints +0.097 / +0.103 K (0.277 / 0.289 K in absolute value,
    0.733 / 0.743 K at the 95th percentile, 1.296 / 1.310 K at most); heating setpoints +0.091 / +0.095 K (0.186 /
    0.198 K in absolute value); with the cooling coil on in both (467 / 446 timesteps), cooling setpoints −0.15 /
    −0.17 K (0.34 / 0.33 K at most); operative temperatures −0.094 / −0.102 K (0.174 / 0.181 K in absolute value, 2.03
    / 2.11 K at most); electricity for cooling 1012.74 against 986.41 MJ (+2.7 %); a window open in 307 timesteps with
    the fallback and in 314 with the hook.
  - The week of 8 to 14 January, default slope: cooling setpoints −0.615 / −0.604 K (0.622 / 0.607 K in absolute
    value, 1.288 / 1.230 K at the 95th percentile, 1.724 / 1.442 K at most); heating setpoints +1.000 / +1.037 K; the
    cooling coil on in 268 / 235 timesteps with the fallback and in 146 / 171 with the hook, and with it on in both
    (146 / 171), cooling setpoints −0.35 / −0.29 K (0.69 / 0.65 K at most); operative temperatures +0.387 / +0.179 K
    (0.597 / 0.408 K in absolute value, 5.47 / 3.98 K at most); electricity for cooling 423.27 against 242.54 MJ
    (+74.5 %), for heating 26.07 against 17.47 MJ (+49.2 %); a window open in 56 timesteps with the fallback and in
    131 with the hook.
  - The same week with `ems_slope=0.78`: cooling setpoints −0.010 / −0.025 K (0.237 / 0.214 K in absolute value, 0.513
    / 0.468 K at the 95th percentile, 0.780 / 0.746 K at most); heating setpoints −0.088 / −0.076 K (0.128 / 0.129 K
    in absolute value); the cooling coil on in 188 / 194 timesteps with the fallback, and with it on in both (140 /
    162), cooling setpoints −0.18 / −0.20 K (0.33 / 0.45 K at most); operative temperatures +0.177 / +0.081 K (0.388 /
    0.315 K in absolute value, 5.68 / 3.40 K at most); electricity for cooling 310.68 against 242.54 MJ (+28.1 %), for
    heating 10.35 against 17.47 MJ (−40.8 %); a window open in 94 timesteps against 131.
  - With the windows of the model closed all the time (`NoVent` as the ventilation control mode of the
    `AirflowNetwork:MultiZone:Zone` objects and of the six `AirflowNetwork:MultiZone:Surface` objects of the windows,
    which have a control of their own: they open above 24 °C of zone air temperature, about the cooling setpoints of
    winter). The week of July: cooling setpoints −0.086 / −0.101 K (0.108 / 0.107 K in absolute value, 0.244 / 0.285 K
    at most), heating setpoints +0.114 / +0.196 K, operative temperatures −0.095 / −0.110 K (0.244 / 0.283 K at most),
    electricity for cooling 1241.36 against 1233.17 MJ (+0.7 %). The week of January, default slope: cooling setpoints
    −0.274 / −0.193 K (0.275 / 0.206 K in absolute value, 1.243 / 0.948 K at most), and −0.18 / −0.17 K with the
    cooling coil on in both (320 / 312 timesteps); heating setpoints +1.010 / +0.933 K; operative temperatures −0.102
    / −0.094 K (0.420 / 0.470 K at most); electricity for cooling 530.65 against 505.78 MJ (+4.9 %), and no heating.
    The same week with `ems_slope=0.78`: cooling setpoints +0.163 / +0.223 K (0.292 / 0.320 K in absolute value), and
    −0.12 / −0.11 K with the coil on in both; heating setpoints −0.246 / −0.344 K; operative temperatures −0.050 /
    −0.042 K (0.075 / 0.076 K in absolute value); electricity for cooling 526.84 against 505.78 MJ (+4.2 %).
  - The two SETs, in the simulations of the model with the fallback and its hook, which report both: the SET of
    EnergyPlus of the previous timestep, which the fallback reads, minus that of the hook was +0.12 to +0.14 K on
    average in all the timesteps of the runs of July, and +0.15 to +0.19 K while the zones were cooled (the cooling
    coil on in the timestep and in the one before); in those of January, +0.03 to +0.04 K and +0.12 to +0.15 K. It is
    most of the difference of the cooling setpoints while the zones are cooled.
  - 15 to 17 July with 126 W/person in the People objects (1.2 met): the SET of EnergyPlus 1.28 / 1.27 K above that of
    the hook; cooling setpoints −0.931 / −0.918 K (1.466 / 1.369 K at most; −1.14 / −1.13 K with the coil on in both),
    heating setpoints −1.444 / −1.419 K, operative temperatures −0.850 / −0.817 K, electricity for cooling 532.29
    against 474.42 MJ (+12.2 %).
  - EnergyPlus 9.6 (the sample model of that version, 15 and 16 July; the new test runs it): return code 0 and no
    severe error; on 16 July, cooling setpoints of 26.53 to 27.51 °C and of 26.37 to 27.49 °C, within 0.053 / 0.067 K
    of those of the model of EnergyPlus 25.1 in every timestep (0.009 / 0.013 K in absolute value on average); in the
    timesteps with the cooling coil on for seven timesteps in a row, the SET of the zone plus the slope times the
    distance of its operative temperature to its cooling setpoint is within 0.14 K of the setpoint of the SET (−0.131
    to +0.102 K and −0.085 to +0.098 K; −0.130 to +0.112 K and −0.087 to +0.088 K in the model of EnergyPlus 25.1).
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69,
  pythermalcomfort 4.8.1):
  - The new and the changed test modules, in the whole suite below: `tests/core/test_set_fallback.py` (9 passed in 2
    min 22 s), `tests/parametric_and_optimisation/test_set_fallback_parameters.py` (6 passed in 59 s),
    `tests/core/test_verify_hook_setpoints.py` (13 passed in 2 min 19 s, one more than before),
    `tests/core/test_gui.py` (153 passed, one more than before), `tests/core/test_hook_arguments.py` (24 passed),
    `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` (18 passed),
    `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py` (12 passed) and
    `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (10 passed).
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2470 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 23 min 2 s: the 2454 tests of the entry below and 17 more. The copy had the code,
    the tests, the docs and the notes of this entry; after the run, only these totals were written in this file and in
    `notes/work-log.md`.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on a copy, with the docs of this commit): exit 0
    in 1 min 54 s, with the 59 lines of warnings that it had before this task (a first build had two more: an inline
    literal of the docstring of modify_ems_slope cut by the end of a line in its "Usage" section, whose lines napoleon
    takes one by one; it is in one line now).
- Next step: comfort standard 24 in `AddAccis`, with its fallback of the EMS (`TODO.md`, its entry).

#### [done] The schedules of the People objects as parameters of the setpoints of the hooks (branch `claude/parametric-set-setpoints`, #12)
- Context: the sixth of the extensions that the author asked for on 2026-12-09 (`TODO.md`, the entry of the
  extensions). The hooks of accim read from the People objects the inputs of the occupants of which they get no
  number (`met`, `clo` or `air_speed` None): that of comfort standard 24 always, that of the PMV by default, and those
  of the SET and of the ATHB when they are asked to. Those models had no parameter of their occupants in the
  parametric module: `set_met`, `pmv_hook_clo` and the like are those of the models prepared with numbers (the entries
  below), and `clothing_insulation`, `activity_level` and `air_velocity`, which set the schedules of the People
  objects with `set_pmv_input_parameters`, were parameters of `'apmv setpoints'` and `'epmv setpoints'` only. Giving
  them to the parameters types of the hooks as they were would not have worked, for three reasons found on the way:
  (1) the sensors of a hook are those of the schedules that the People objects had when the model was prepared, and
  `set_pmv_input_parameters` gives the People objects new schedules (`Sch_Clo_<people>`...), which those sensors do
  not read, so the setpoints would not have followed the parameter; (2) in a model with the ACCIS,
  `set_pmv_input_parameters` wrote the Fanger model over the first thermal comfort model of the People objects, and
  EnergyPlus stopped (below); and (3) the function took the values of the two seasons in one dictionary (and not
  those of the air velocity), while a parameter has one value.
- Changes:
  - `accim/sim/comfort_hooks.py`. `kept_people_inputs(building)` gives the inputs of the occupants that the hook of a
    model reads from its People objects (those of `'met'`, `'clo'` and `'air_speed'` of which the model keeps no
    number, by the kind of its hook: the ATHB never reads the clothing insulation; None for a model that keeps no
    arguments). `update_people_sensors(building)` adds the sensors of those inputs again for the People objects as
    they are now: it finds the zones of the hook (`_kept_hook_zones`: those of the sensors `SET_RH_<zone>`, or
    `ATHB_RH_<zone>`), reads their People objects with the checks of the functions that prepare the models
    (`_people_inputs`: one schedule of each input in each zone, and those that the Pierce model needs), gives the
    People objects the thermal comfort model that reports the clothing insulation if they have the dynamic clothing
    model now (Pierce, or Fanger with the hook of the PMV), removes the sensors of the hook of those inputs
    (`SET_Act_<zone>`, `SET_Clo_<zone>`, `SET_CloValue_<zone>`, `SET_CloMethod_<zone>`, `SET_Vel_<zone>`, or
    `ATHB_Act_<zone>` and `ATHB_Vel_<zone>`) and adds them again (`_add_people_sensors`); where the model requested
    the output *Schedule Value* of the schedule of a sensor, it requests that of the new one, with the same
    frequencies. It raises before changing the model, and does nothing in a model whose hook reads no input from the
    People objects. The old schedules and the requests of their outputs stay in the model (another object may read
    them). Both are in `__all__`. The error of `modify_set_setpoints`, `modify_athb_setpoints` and
    `modify_pmv_hook_setpoints` for a number of an input that the model reads from its People objects
    (`_modified_occupants_input`) now names the argument of `set_pmv_input_parameters` and the parameter of the
    parametric module that set it.
  - `accim/sim/apmv.py` (`set_pmv_input_parameters`). `air_velocity` takes a dictionary by season, as the activity
    level and the clothing insulation. A dictionary with one season changes its value and keeps that of the other
    season, read from the schedule that each People object has (`_seasonal_schedule_values`): a `Schedule:Constant`
    object, or a `Schedule:Compact` object whose fields are those that this function would write with its values,
    for one value or for the two seasons with the same days (the fields are written again with the values of the
    object in both orders and compared without spaces and capitals, so no date is read; eppy reads
    `Until: 24:00,0.5` as one field in memory and as two from a file, and both are taken). Any other schedule (other
    days, other periods, a `Schedule:File`, none) raises a ValueError that names the People object and its schedule
    and tells to give both seasons, before the model changes. The Fanger model goes to the first field *Thermal
    Comfort Model n Type* that is empty (`_give_fanger_model`), and no longer over the first model: the fix below.
    The docstring tells that the sensors of a hook are those of the schedules that the People objects had, and to
    call `update_people_sensors` (this function does not call it: `accim.sim.apmv` knows nothing of the hooks).
  - `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`. The modifiers of the three inputs go through
    `_set_pmv_input`: in a model that keeps the arguments of a hook, it raises a ValueError if the hook does not read
    that input from the People objects (with the parameter of its number: `set_met`, `athb_air_speed`,
    `pmv_hook_clo`...), or if a zone of the hook has several People objects (each one gets its own schedule, and the
    hook reads one of each zone); it sets the schedules, and then calls `update_people_sensors`. In the models
    without a hook (`'apmv setpoints'`, `'epmv setpoints'`), they do what they did. Six new modifiers,
    `change_<input>_heating_season_all_zones` and `change_<input>_cooling_season_all_zones`, give
    `set_pmv_input_parameters` a dictionary with their season for the zones of each cooling season of the ACCIS
    (`_cooling_seasons`: `CoolSeasonStart` and `CoolSeasonEnd` of `SetInputData_<zone>`, which the zones can have
    different; with several, the calls are tried in a copy of the model first, so that an error of one zone leaves
    the model as it was). The error of a schedule that cannot be read adds what to do in a study (set both seasons
    in the model before it, with the days of the cooling season of the ACCIS). They warn out of the ranges of
    ISO 7730, as those of the whole year.
  - `accim/parametric_and_optimisation/params_dicts.py`. `people_inputs_params`, the nine parameters with their
    modifiers, in `set_setpoints_params` (35 parameters now), `sun2026_setpoints_params` (32),
    `pmv_hook_setpoints_params` (32) and, without those of the clothing insulation, `athb_setpoints_params` (29),
    between the parameters of each hook and those of the ACCIS; `all_params` has 79. The six new names have no name
    of accim 0.x.
  - `accim/parametric_and_optimisation/parameters.py`. The classes `CloHeatingSeason`, `CloCoolingSeason`,
    `MetHeatingSeason`, `MetCoolingSeason`, `AirVelocityHeatingSeason` and `AirVelocityCoolingSeason`, as `Clo`,
    `Met` and `AirVelocity`; the docstrings of the lists of the parameters of the four parameters types.
  - `accim/parametric_and_optimisation/set_setpoints.py` (`check_parameters`, which `set_parameters` calls with the
    parameters types of a hook). It also tries the parameters of the People objects in a copy of each model, so
    their errors are those of `set_parameters` and not those of the first simulation, and refuses the parameter of
    the whole year of an input with those of its seasons: the first writes both seasons, so the values of each
    simulation would depend on the order of the parameters.
  - Fixed: `set_pmv_input_parameters` in a model with the ACCIS. It set the Fanger model in the field *Thermal
    Comfort Model 1 Type* of the People objects, which in the output IDFs of `AddAccis` has `AdaptiveASH55`; a
    sensor of the ACCIS reads its running mean, and EnergyPlus 25.1 stopped ("Invalid Output:Variable or
    Output:Meter Name =ZONE THERMAL COMFORT ASHRAE 55 ADAPTIVE MODEL RUNNING AVERAGE OUTDOOR AIR TEMPERATURE", and
    the fatal error of the EMS input). Found with the first trial of a parameter in a model of a hook; the People
    objects of the tests end with `AdaptiveASH55`, `AdaptiveCEN15251` and `Fanger`.
  - Documentation. `docs/source/parametric_and_optimisation.rst`: the rows of the four parameters types in the table
    of step 2, a new subsection, *The occupants of the People objects as parameters* (a table of the nine
    parameters, an example, the rules and a measurement), and the notes of the sections of the SET and of the ATHB
    and the PMV that said that those occupants were not parameters. `docs/source/4_detailed use.md`: section 4.8
    (the air velocity by season, a dictionary with one season, the Fanger model beside the others, and the sensors
    of a hook) and section 4.9.2 (`kept_people_inputs` and `update_people_sensors`, with an example and a
    measurement).
  - Tests. New: `tests/core/test_update_people_sensors.py` (17 cases: the inputs that each kind of model reads, the
    sensors that go on reading the old schedules, those added again, the dynamic clothing model, the outputs of the
    new schedules, the errors before changing the model, and two with EnergyPlus) and
    `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (10: the lists of the parameters, the
    classes, the modifiers of the whole year and of a season, the cooling season of each zone, the four hooks, what
    they refuse, `set_parameters`, and a parametric simulation with EnergyPlus); 10 new cases in
    `tests/core/test_pmv_input_parameters.py`. Tests whose specification changed with this task, none skipped or
    weakened: (1) `test_the_wrong_values_stop_before_changing_the_model` of
    `tests/core/test_pmv_input_parameters.py`, the case of a dictionary with one season
    (`clothing_insulation={'heating_season': 1.0}`), which was refused for its keys and is now refused only because
    the clothing insulation schedule of the sample model cannot be read (its message is the new one); (2)
    `test_the_parameters_of_the_setpoints_of_the_set` of
    `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` and (3)
    `test_the_parameters_of_the_setpoints_of_the_athb_and_of_the_pmv` of
    `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py`, whose lists of the parameters of each type
    have the new ones between those of the hook and those of the ACCIS; (4)
    `test_the_legacy_names_are_those_of_all_the_parameters` of
    `tests/parametric_and_optimisation/test_legacy_names.py`, with the six new names among those without a name of
    accim 0.x; (5) `test_people_instances_simulate_as_people_with_apmv_setpoints_and_26_2` of
    `tests/core/test_energyplus_versions.py`, which expected in the People:Definition objects of the sample model the
    thermal comfort models that `set_pmv_input_parameters` left before the fix above (`Fanger`, `AdaptiveCEN15251`
    and `Fanger`: the Fanger model written over `AdaptiveASH55`), and now expects those that the objects had
    (`AdaptiveASH55`, `AdaptiveCEN15251` and `Fanger`); its other assertions (the schedules of the instances, the
    sensors of the PMV and the results of the model with People:Instance objects against those of the model with
    People objects, with EnergyPlus 26.2) are as they were. The first run of the whole suite found it (the tests
    related to the task that were run before it did not include that file). Three comments of the tests of
    `test_set_setpoints_parameters.py` and `test_hook_setpoints_parameters.py` that said that the occupants of the
    People objects were not parameters say now which ones are (no assertion changed).
- Measurements (the server of the author; EnergyPlus 25.1, pythermalcomfort 4.8.1; 15 July of the sample model of two
  zones in Seville, full air-conditioning, hourly outputs):
  - The sensors after the People objects change (`tests/core/test_update_people_sensors.py`, the PMV of the hook,
    −0.5 and 0.5): the model whose clothing insulation is set to 0.7 clo after the setpoints, with
    `update_people_sensors`, gives the results of the model prepared with 0.7 clo before them, digit by digit (all
    the columns of the CSV file, compared exactly). Its cooling setpoints are 26.0 to 26.6 °C, against 27.1 to
    27.7 °C with the clothing insulation of the model (0.5 clo in summer): 0.9 to 1.2 K lower in every hour, and
    13 % more electricity for cooling (159.7 MJ against 140.9 MJ).
  - The same with the fallback of the EMS of comfort standard 24 and EnergyPlus alone, without the hook (its
    feedback follows the SET of the Pierce model of EnergyPlus, which reads the schedules of the People objects):
    digit by digit too; cooling setpoints of 26.4 to 27.5 °C against 27.8 to 29.0 °C (1.2 to 1.7 K lower in every
    hour), and 13 % more electricity for cooling (149.8 MJ against 132.9 MJ).
  - A parametric simulation (`tests/parametric_and_optimisation/test_people_inputs_parameters.py`, `'pmv hook
    setpoints'`, `activity_level_cooling_season` of 110.7 and 140 W/person, 1.06 and 1.34 met): the row with the
    activity level of the model gives, digit by digit, the results of the model without the parameter (the columns
    of the CSV files: the ESO files number their variables in another order, with the two schedules more of the
    row); the other row has cooling setpoints of 26.1 to 27.0 °C against 27.1 to 27.7 °C (0.55 to 1.07 K lower in
    every hour) and 9 % more electricity for cooling (154.0 MJ against 140.9 MJ).
  - A trial of the four hooks, not a test (the modifiers with 0.8 clo, 130 W/person in the cooling season and
    0.3 m/s; the cooling setpoints of Block1:Zone1 without and with them): the SET with setpoints of 21 and 27 °C by
    bisection, 26.8 to 27.8 °C and 24.7 to 25.9 °C; comfort standard 24, 28.0 to 28.9 °C and 26.2 to 27.2 °C (the
    same with the fallback of the EMS and its hook; with the fallback and EnergyPlus alone, 28.0 to 29.0 °C and 26.4
    to 27.2 °C); the ATHB, which reads the activity level and the air velocity only, 27.7 to 28.6 °C and 27.8 to
    28.6 °C (within −0.14 and 0.08 K: the two changes pull its setpoints in opposite directions). No simulation had
    a severe error.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69,
  pythermalcomfort 4.8.1):
  - The new and the changed test modules, in the whole suite below: `tests/core/test_update_people_sensors.py` (17
    passed in 1 min 5 s), `tests/parametric_and_optimisation/test_people_inputs_parameters.py` (10 passed in 2 min 32
    s), `tests/core/test_pmv_input_parameters.py` (55 passed, 10 more than before),
    `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` (18 passed),
    `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py` (12 passed) and
    `tests/parametric_and_optimisation/test_legacy_names.py` (18 passed).
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2453 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 16 min 31 s: the 2417 tests of the entry below and 37 more. The copy had the
    code, the tests, the docs and the notes of this entry; after the run, only these totals were written in this file
    and in `notes/work-log.md`. A first run of the whole suite, on another copy, had one failure (1 failed, 2452
    passed and 1 skipped in 1 h 19 min 39 s): the test of `tests/core/test_energyplus_versions.py` whose specification
    changed with this task ((5), above); it was updated, and the suite was run again, whole, on a new copy: these are
    the totals of that run.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on a copy, with the docs of this commit): exit 0
    in 1 min 59 s, with the 59 lines of warnings that it had before this task.
- Next step: the fallback of the EMS for the setpoints of `apply_set_setpoints` (`TODO.md`, the entry of the
  extensions).

#### [done] `run_ep`, the GUI and check 4 of `verify_accim_simulation` with the hooks that the models keep (branch `claude/parametric-set-setpoints`, #12)
- Context: the fifth of the extensions that the author asked for on 2026-12-09, part (2) of what was left of the
  entry "A4 and A6" of `TODO.md`, which it closes. Since the entry below, the models prepared for the setpoints of
  the four hooks of accim (the ATHB, the SET, comfort standard 24 and the PMV of Fanger as temperature setpoints)
  keep the arguments of their hook, and `hook_from_file` makes it again. But `run_ep` still took the hooks as Python
  objects, the same ones for all the models of a folder (a model simulated without `hooks=[hook]` ran with the
  setpoints of its comfort standard, with a warning); the graphical user interface could neither apply those
  setpoints nor run their models; and check 4 of `verify_accim_simulation` left the zones of a hook unchecked.
- Changes:
  - `accim/sim/energyplus_api/runner.py`. `run_simulation` has the new argument `kept_hook` (False by default): with
    True, the hook of the setpoints that the model keeps runs before the EMS programs, before the hooks of
    `before_programs`. `kept_hooks(idf)` gives it in a list (that of `hook_from_file`; an empty list for a model
    that keeps none), and `keeps_a_hook(idf)` reads the text of the file, without eppy, so the modules of the hooks
    are only imported for the models that keep one. The hook is made before the library of the API of EnergyPlus is
    loaded in the process (the hook of the table of the SET calls pythermalcomfort when it is made).
    `run_simulations` passes the argument to its simulations (to all of them, or to those of the jobs that give it),
    so each hook is made in the process of its simulation; in the current process (`processes=0`), all are made
    before the first simulation, once for each IDF file. A hook that cannot be made (kept arguments that are not
    those of a hook, or pythermalcomfort missing) is the error of its simulation only. The warning of the models
    prepared for a hook that get none (`warn_without_setpoint_hook`) leaves out those simulated with the hook that
    they keep. The package (`__init__.py`) exports `kept_hooks` and `keeps_a_hook`, and its docstring tells of them.
  - `accim/run/run.py`. `run_ep(backend='api')` without a hook that runs before the EMS programs among `hooks`
    (none at all, for instance), in a folder with models that keep the arguments of their hook
    (`_models_keeping_a_hook`), passes `kept_hook=True`: each model runs with its own hook, so a folder can have
    models of the four hooks and models without one, and nothing but `backend='api'` has to be given. With such a
    hook among `hooks`, all the models run with it, as before; and the models that keep no arguments (those prepared
    before accim kept them) are simulated as before, with the warning.
  - `accim/sim/ems/hook_setpoints.py`. `missing_hook_message` (the error of the EMS backend and the warning of the
    backend of the API for the models prepared for a hook) names the four functions (`apply_pmv_hook_setpoints` was
    missing) and tells to simulate the models with `run_ep(backend='api')`, which makes the hook of each one, and
    with `hooks=[hook]` those that keep no arguments. The new `HUMIDITY_PREFIX` (`'HookRH_'`), with a paragraph of
    the docstring of the module on the relative humidity that the hooks report.
  - `accim/sim/comfort_hooks.py`. The hooks report the relative humidity that their sensor read at the beginning of
    each timestep: `AthbSetpointHook` and `SetSetpointHook` (and so those of comfort standard 24 and of the PMV) set
    the EMS global variable `HookRH_<zone>` (%) in each timestep, to 0 where they have not the values of the sensors
    of the zone, and `_add_hook_objects` adds the variable and its averaged EMS output to each zone, after the other
    ones of the hook, with `Output:Variable` objects at the frequencies of the other outputs of the hook. The
    docstrings of the module, of the four functions, of `hook_from_model` and of the `from_model` methods tell that
    `run_ep` makes the hooks.
  - `accim/sim/preview.py`. `compute_setpoints` has the new argument `hook_setpoints`: the pairs (heating, cooling)
    that a hook gave to the zone in each timestep from the first one of the run period (NaN or `None` where it gave
    none, as after the last pair). With it, the program `ApplyHookSetpoints_<zone>` runs right after SetAST, as
    `RunACCIS_<zone>` runs it in the models prepared for a hook, so the setpoints are those of the hook with the
    tolerance, the rounding and the minimum and maximum of the setpoints of the zone, and those of the comfort
    standard in the other timesteps. A `ValueError` for values that are not pairs and for more pairs than timesteps.
  - `accim/utils/verification.py`. Check 4 (`_setpoint_mismatches`) checks the zones whose setpoints a hook sets.
    `_replay_hook` makes the hook that the model keeps (`hook_from_model`) and runs it in each timestep of the run
    period with a controller that gives it the values of the outputs at timestep frequency instead of those of
    EnergyPlus (`_HookController`): the relative humidity of `HookRH_<zone>`; the running mean outdoor temperature
    of the weather file (the sensor `RMOT` of the ACCIS: that of the row before, and 0 in the first row, as
    `compute_setpoints` takes it); the mean radiant temperature, the schedules of the People objects and the
    occupants of the row of the timestep, and the other variables (the mean air temperature, the clothing
    insulation of the dynamic clothing model...) of the row before (`_SENSORS_OF_THE_ROW`, as the tests of the
    hooks measured them with copies of the sensors); a sensor without an output of its variable takes the EMS
    output that reports it (the occupants: the sensor `Occ_count_<zone>` has no `Output:Variable`, and the ACCIS
    reports it as `People Occupant Count_<zone>`). The setpoints that the hook gave go to
    `compute_setpoints(hook_setpoints=...)`, so the setpoints of the zone are checked as those of the other zones
    (`Check4_ACST`, `Check4_AHST`, `Check4_ACSTnoTol`...), and the other values that the hook set are compared with
    their outputs (`Check4_<output>`: `Check4_ATHB_PMV`, `Check4_ATHB_clo`, `Check4_ATHB_met`,
    `Check4_ATHB_saturated`, `Check4_SET`, `Check4_SETsaturated`, `Check4_TSV_causal`, `Check4_HoursInCausalBand`,
    `Check4_HookPMV`, `Check4_HookPMVsaturated`). The mean air temperature that the sensors read in the first
    timestep is that of the timestep before the run period, which the outputs have not: the hook gets 25 °C in its
    place (`_TEMPERATURE_IN_PLACE`; no setpoint depends on it) and its outputs that depend on it are not checked in
    that timestep (those of `_TEMPERATURE_FREE_OUTPUTS` are); the same in all the timesteps of a simulation without
    the outputs of the temperatures of the zone, but for the mean radiant temperature of the hooks of the SET with
    `tr_mode='zone'`, on which their setpoints depend. The summary has a line for each zone with the class of the
    hook and the timesteps in which it gave its setpoints, and says why a zone is not checked (hourly outputs only;
    a model that does not keep the arguments of its hook; a hook that cannot be made, with the text of its error;
    no output `HookRH_<zone>`; no output of a variable that a sensor reads; the limiter of the drift) and how many
    timesteps are not (those without a value that the hook read). A zone prepared for a hook in whose simulation no
    hook ran (`HookRH_<zone>` is 0 in all the timesteps) is a mismatch, `Check4_hook`, and its setpoints are checked
    as those of its comfort standard; with the fallback of the EMS of comfort standard 24, whose setpoints depend on
    the SET of the simulation, it is not checked. `_Outputs.variable` gives the name of an output as the model
    writes it.
  - `accim/gui`. The new tab "3. Setpoints of a hook" (`HookSetpointsTab` of `app.py`; the tabs after it are now 4
    to 8) prepares an IDF of the folder that has the ACCIS for the setpoints of a hook and saves it with another
    name: the setpoints (`athb`, `set`, `sun2026` or `pmv`), the arguments of their function (the fields of the
    other functions are disabled; an empty field leaves the default of the function, which a note shows; the word
    `people` in the metabolic rate, the clothing insulation or the air speed is `None`, with which the hook reads it
    from the People objects; `adaptive` is the clothing of the ATHB), the output frequencies, and a box for the
    outputs of the inputs of the occupants (`add_people_input_outputs`). `forms.hook_setpoints_arguments` makes the
    arguments from the form and refuses what is not valid with a `FormError` (no setpoint of the SET, which have no
    defaults; a range that is not two growing numbers; an argument of the fallback of the EMS without its box; the
    name of the IDF with the ACCIS as that of the new one...), and `tasks.apply_hook_setpoints` applies the function
    and saves the model as the other tasks save theirs (all the digits of the numbers, and the units of the fields
    from the table), by default as `<IDF>_ATHB.idf`, `<IDF>_SET.idf`, `<IDF>_Sun2026.idf` or `<IDF>_PMVhook.idf`.
    The tab of the simulations says that those models need the backend `api`, which runs each one with the hook
    that it keeps (the tab calls `run_ep` with the values of its form, as before). The texts that name a tab by its
    number have the new ones (`app.py`, `tasks.py` and `accim/utils/session.py`); the session files name the tabs
    by their keys, so those saved before open as before, with the new tab as it is.
  - Docs (`docs/source/4_detailed use.md`): `compute_setpoints(hook_setpoints=...)` in 4.3.1; check 4 with the hook
    that the model keeps in 4.6.1 (`HookRH_<zone>`, the checks, the outputs that it needs, why a zone or a timestep
    is not checked, `Check4_hook`, its time); `run_ep(backend='api')` with the hook of each model in 4.9 and in the
    examples of 4.9.1 to 4.9.4 (no `hooks=[hook]`); and the eight tabs of the graphical user interface in 4.10.
- Files: those above, `tests/core/test_run_ep_kept_hooks.py` and `tests/core/test_verify_hook_setpoints.py` (new),
  `tests/core/test_gui.py`, `tests/core/test_preview.py`, `tests/core/test_verification.py`,
  `tests/core/test_comfort_hooks.py`, `CHANGELOG.md`, `TODO.md` (the entry "A4 and A6" goes; the entry of the
  extensions, and a line in that of the relative humidity that the hooks read), `notes/decisions.md` (the choices,
  provisional), `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 89).
- Tests whose specification changed with this task (none skipped or weakened; each one checks the new behaviour):
  - `tests/core/test_gui.py`: `test_the_tabs_of_the_window` has the eight tabs, and
    `test_a_session_of_the_window_is_saved_and_opened_again` the new numbers of two tabs in the messages of a
    session ("4. Rename the EPWs" and "8. Parametric study").
  - `tests/core/test_verification.py`, `test_the_setpoints_against_compute_setpoints`: the line of the summary of
    the zones of a hook with hourly outputs only (they were not checked before, and are not with those outputs)
    ends with the reason ("... they are checked with the outputs at timestep frequency").
  - `tests/core/test_comfort_hooks.py`: `test_the_hook_sets_the_setpoints_and_the_outputs` also checks the relative
    humidity that the hook of the ATHB reports, and that a hook without the values of its sensors sets that variable
    to 0 and nothing else (before, it set nothing); `test_apply_set_setpoints_prepares_the_model` counts two EMS
    outputs for each zone (one before) and checks the new one; and `test_the_set_setpoints_in_energyplus` and
    `test_the_set_setpoints_by_bisection_in_energyplus`, which give the setpoints of the SET to the model of the
    ATHB of the other tests after removing the sensors of its hook, also remove its variable and outputs of the
    relative humidity, which the function of the SET adds again (`_remove_athb_hook`; accim refuses a model with
    the sensors of another hook, so only a test gets there).
- Measurements (EnergyPlus 25.1, pythermalcomfort 4.8.1, 15 and 16 July of the sample model of two zones in
  Seville, full air-conditioning, six timesteps per hour: 288 timesteps):
  - The relative humidity that the hooks read against the output of the zone in the row before (*Zone Air Relative
    Humidity*, the mean of the system timesteps of each timestep; the sensor reads that of the last one, the entry
    of `TODO.md` of 2026-11-19): in the 287 timesteps of each zone with a row before, they differ by more than 0.5
    percentage points in 50 to 74 of them, by 0.31 to 0.49 on average and by up to 5.9 to 8.3 (the hooks of the
    ATHB, of the SET by its table, of comfort standard 24 and of the PMV). With the output of the row before in
    place of the humidity that the hook read, the setpoints of the ATHB of Block1:Zone1 are others by more than
    0.001 K in 25 (heating) and 36 (cooling) of the 287 timesteps, by up to 0.156 K: no tolerance of check 4 would
    tell them from a wrong setpoint, hence the output `HookRH_<zone>`.
  - Check 4 with `HookRH_<zone>` and the default `calculation_tolerance` (0.001): no mismatch in the seven
    simulations of the tests (the ATHB with numbers and with the inputs of the People objects, the SET by its table
    with a minimum and a maximum of the setpoints and by bisection with `tr_mode='zone'`, comfort standard 24 with
    and without the fallback of the EMS, and the PMV), with the setpoints of the hook given in the 288 timesteps of
    each zone.
  - The outputs have the digits that the sensors read: EnergyPlus 25.1 writes the values of the ESO file with all
    their digits (the shortest text that gives the same number), and ReadVarsESO copies them to the CSV files, so
    the bisection of a hook takes the same steps in check 4 as in the simulation.
  - The time of check 4 in the zones of a hook is about that of the hook in the simulation: 1.17 s (the SET by its
    table), 1.34 s (the ATHB), 1.61 s (the PMV), 2.69 s (the SET by bisection with `tr_mode='zone'`) and 2.74 s
    (comfort standard 24) for the 576 timesteps of the two zones, 2.0 to 4.8 ms per zone and timestep (with other
    runs on the server at the same time, so they are approximate): 1.8 to 4.2 minutes per zone and year at six
    timesteps per hour (the documentation gives them rounded: 2 to 5 ms, and 2 to 4.5 minutes).
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69,
  pythermalcomfort 4.8.1):
  - The new and the changed test modules, in the whole suite below: `tests/core/test_run_ep_kept_hooks.py` (6 passed
    in 57 s), `tests/core/test_verify_hook_setpoints.py` (12 passed in 1 min 57 s, with its ten simulations of two
    days), `tests/core/test_gui.py` (152 passed, 19 of them new), `tests/core/test_preview.py` (49, 4 new),
    `tests/core/test_verification.py` and `tests/core/test_comfort_hooks.py` (55 passed in 6 min 19 s).
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2416 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 12 min 30 s: the 2376 tests of the entry below and the 41 new cases. The copy was
    made before the commit of the entry below, with the files of both; after it, only totals were written in this file
    and in `notes/work-log.md` (those of that entry and these).
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on a copy, with the docs of this commit): exit 0
    in 2 min 0 s, with the 59 lines of warnings that it had before this task (the same ones, compared without the
    folder of each copy and without the numbers of the lines).
- Next step: the schedules of the People objects as parameters of the parametric module (`TODO.md`, the entry of
  the extensions).

#### [done] The models keep the arguments of the hooks of the ATHB and of the PMV, with their parameters types (branch `claude/parametric-set-setpoints`, #12)
- Context: the fourth of the extensions that the author asked for on 2026-12-09, part (1) of what was left of the
  entry "A4 and A6" of `TODO.md`. Since 2026-12-09 the models of the hooks of the SET and of comfort standard 24 keep
  the arguments of their hook (the EMS program `HookArguments`, which nothing runs), and the parametric module
  changes them in each model and simulates it with the hook made from them. The models of the two other hooks, those
  of the ATHB (`apply_athb_setpoints`) and of the PMV of Fanger as temperature setpoints
  (`apply_pmv_hook_setpoints`), kept none: their hooks were only the Python objects that those functions returned,
  `hook_from_model` gave `None` for them, and the patch of besos stopped with an error for their models.
- Changes:
  - `accim/sim/comfort_hooks.py`. `AthbSetpointHook` and `PmvSetpointHook` have a kind in the kept arguments (3 and
    4; 1 and 2 are the hooks of the SET and of comfort standard 24), `kept_arguments()` and `_kept_to_arguments()`,
    and `apply_athb_setpoints` and `apply_pmv_hook_setpoints` write them in the model (`_keep_arguments`). The ATHB
    keeps its two setpoints, the metabolic rate and the air speed given as numbers (not those that the hook reads
    from the People objects), a clothing insulation when one is given (none for `clo='adaptive'`, that of its
    behavioural adaptation: the argument without its line is the default), the tolerance, the iterations and the
    range of the bisection. The PMV keeps its two setpoints, the metabolic rate, the clothing insulation and the air
    speed given as numbers, the tolerance, the iterations, the range, the mode of the mean radiant temperature (its
    code, as the hooks of the SET) and `relative_air_speed` as 1 or 0. `AthbSetpointHook.from_model(building)` makes
    the hook from them and from the zones of the model (those with the sensor `ATHB_RH_<zone>`, with the schedules of
    their People objects when the hook reads the metabolic rate or the air speed from them); the hook of the PMV is
    made by the `from_model` that it has from `SetSetpointHook`, whose sensors it shares. `hook_from_model` and
    `hook_from_file` make the hook of the kind that the model keeps (`_KEPT_HOOKS`; before, always with
    `SetSetpointHook.from_model`), so `run_kept_hook_simulation` simulates these models too, with nothing changed in
    it. `modify_athb_setpoints(building, check=True, **arguments)` and `modify_pmv_hook_setpoints(...)` change the
    kept arguments (the setpoints; `met`, `clo` and `air_speed` when the model keeps numbers of them, and `clo` of
    the ATHB always, a number or `'adaptive'`; `tolerance_k`, `max_iterations`, `temperature_range`; with the PMV,
    `relative_air_speed`), make the hook with the new ones to check them, and change nothing if they are not valid;
    each of the three functions changes the models of its hooks only, and names the function of the hook that a
    model of another one keeps. What `modify_set_setpoints` did with the inputs of the occupants and with the range
    is now shared (`_modified_occupants_input`, `_modified_range`, `_kept_hook_class`, `_kept_zones` with the prefix
    of the sensor).
  - `accim/sim/ems/hook_arguments.py` and `accim/sim/energyplus_api/model_hooks.py`: their docstrings (the four
    hooks); no code.
  - The parametric module. `parameters_type` takes `'athb setpoints'` and `'pmv hook setpoints'` (`main.py`: the
    three constructors, the flags `is_athb_setpoints` and `is_pmv_hook_setpoints`, and `is_hook_setpoints`, the
    setpoints that a hook gives to the ACCIS, which `set_parameters`, `sampling_full_set` and
    `run_parametric_simulation` now ask instead of the two types of the SET), with `setpoints_arguments` as those of
    their functions. `set_setpoints.py`: `SET_PARAMETERS_TYPES` has the four types (the function and the kind of
    each); `check_parameters` also tries the modifiers of the new module in a copy of each model, and the only
    setpoint of a pair in a study against the other one that the model keeps; `check_plan` checks the three pairs of
    setpoints (`_SETPOINT_PAIRS`: the parameters of the PMV of the hook have other names than the arguments that the
    models keep); `check_hook_backend` takes the parameters type for its messages (pythermalcomfort and EnergyPlus
    24.2 are needed for these hooks too; the fallback of the EMS that the message of the SET suggests is that of
    comfort standard 24 only). `params_dicts.py`: `athb_setpoints_params` (`athb_cooling_setpoint`,
    `athb_heating_setpoint`, `athb_met`, `athb_air_speed`, `athb_clo`) and `pmv_hook_setpoints_params`
    (`pmv_hook_cooling_setpoint`, `pmv_hook_heating_setpoint`, `pmv_hook_met`, `pmv_hook_clo`,
    `pmv_hook_air_speed`), each with the arguments of the ACCIS that act on the setpoints of a hook
    (`hook_accis_params`). `funcs_for_besos/param_hooks.py` (new): their ten modifiers, which call the two functions
    above with `check=False` (one argument at a time). `parameters.py`: `get_available_params_athb_setpoints()`,
    `get_available_params_pmv_hook_setpoints()` and a class for each parameter (`AthbCoolingSetpoint`...,
    `PmvHookAirSpeed`). `funcs_for_besos/param_accis.py` (`drop_invalid_param_combinations`): the full sets leave out
    the rows whose heating setpoint of the ATHB or of the PMV of the hook is not lower than the cooling one.
    `patches.py`: the error of the patch of besos for a model prepared for a hook that keeps no arguments names the
    four functions and says to prepare the model again (its simulations are those of
    `run_kept_hook_simulation`, as before).
  - Tests. `tests/core/test_hook_arguments.py` (24 cases, 14 before): what the models of the ATHB and of the PMV
    keep, and the hooks made again from the model and from its file (with the inputs of the People objects and with
    numbers); the kinds; the models without the program; the two new functions (what they change, what they refuse,
    and that nothing is changed then); and, with EnergyPlus 25.1 (15 July of the sample model in Seville), the
    simulation of a model of each hook with the hook made from its file, in a new process, whose ESO file is that of
    the simulation with the hook that prepared it, line by line, and, with the cooling setpoint changed in the model
    from 0.5 to 0.2, that of the model prepared with 0.2.
    `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py` (new, 12 cases): the parameters and their
    modifiers, the wrappers, `setpoints_arguments`, the models (those that the simulation prepares, those of
    `bypass_add_accis=True`, and those of another hook or without their arguments, which are refused), what the
    simulations need, `set_parameters` with each parameters type, the full sets and the plans with crossed
    setpoints, and a parametric simulation of two rows of each type with EnergyPlus 25.1, in two processes: the ESO
    file of each row is, line by line, that of the simulation of its `in.idf` with the hook that the function makes
    with the value of the row.
  - Docs: the section *The setpoints of the ATHB and of the PMV of a hook* of
    `docs/source/parametric_and_optimisation.rst` (with the two rows of the table of the parameters types), and
    section 4.9.2 of `docs/source/4_detailed use.md` (what the models of the four hooks keep, the kinds, the two new
    functions), with a paragraph in the sections of the two hooks (4.9.1 and 4.9.4) and the API page of
    `funcs_for_besos`.
- Files: those above, `CHANGELOG.md`, `TODO.md` (the entry "A4 and A6": part (1) done; and the order of what is left
  in the entry of the extensions), `notes/decisions.md` (the choices, provisional), `notes/work-log.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (section 88).
- Tests whose specification changed with this task (none skipped or weakened; each one checks the new behaviour):
  - `test_the_models_of_the_other_hooks_keep_no_arguments` of `tests/core/test_hook_arguments.py` (2 cases) checked
    that the models of the ATHB and of the PMV kept no arguments. It is replaced by
    `test_the_models_that_keep_no_arguments_of_their_hook` (3 cases), which checks the same behaviour (no hook from
    the model or from its file, and the errors of `from_model` and of the three functions that change arguments) in
    the models without the program `HookArguments`, those prepared for a hook before accim kept them.
  - `tests/parametric_and_optimisation/test_set_setpoints_parameters.py`, three assertions: the list of the
    parameters types in two messages (four types of a hook, and the `KeyError` of an unknown type); and a model of
    the ATHB given to `'set setpoints'`, which was refused as a model "whose arguments it does not keep" and is now
    refused as the model of another hook (kind 3), while the first message stays for the same model without its
    program.
  - `tests/parametric_and_optimisation/test_epmv_parameters.py`, one assertion: the same `KeyError`, with the two
    new types.
  - `tests/parametric_and_optimisation/test_legacy_names.py`, its list of the parameters added after accim 1.0.0,
    which have no name of accim 0.x: the ten new parameters are in it. The first run of the whole suite found it
    without them (the only failure: the verification below).
- Measurements (EnergyPlus 25.1, pythermalcomfort 4.8.1, 15 July of the sample model of two zones in Seville, full
  air-conditioning):
  - The cooling setpoint of the ATHB of 0.5 and 0.2 (1.1 met, 0.1 m/s, the clothing of the adaptation): hourly
    cooling setpoints of 27.07 to 28.03 °C and of 24.90 to 25.82 °C in the two zones (1.95 to 2.50 K lower in each
    hour of Block1:Zone1), and 141.7 and 171.7 MJ of cooling electricity, without heating.
  - The cooling setpoint of the PMV of 0.5 and 0.2 (the inputs of the People objects): 27.07 to 27.70 °C and 26.39
    to 26.81 °C in Block1:Zone1 (0.68 to 0.94 K lower).
  - The PMV of the hook (−0.5 and 0.5, 1.2 met, 0.1 m/s) with 0.5 and 1.0 clo: cooling setpoints of 26.42 to
    26.98 °C and of 23.98 to 24.41 °C, and 150.7 and 214.2 MJ of cooling electricity. With 0.5 clo the heating
    setpoints of the two zones are 23.7 to 24.2 °C, and the model has 10.8 MJ of heating electricity between 03:00
    and 09:00 (hourly outdoor air temperatures of 19 to 24 °C), with its windows open in 10 or 11 hours of the day;
    with 1.0 clo (heating setpoints of 20.3 to 20.7 °C), no heating, and the windows do not open.
  - No setpoint at a limit of the range of the bisection in any of them.
  - The time of a simulation with the kept hook (`run_kept_hook_simulation`, a new process; hourly outputs; with
    other runs on the server at the same time, so they are approximate): two days of July (15 and 16), a week (15
    to 21 July) and the year took 19.1, 19.9 and 154.3 s with the ATHB (the defaults of `apply_athb_setpoints`:
    1.1 met, 0.1 m/s, the clothing of the adaptation); 23.7, 26.4 and 216.4 s with the PMV and the inputs of the
    People objects (the defaults of `apply_pmv_hook_setpoints`); and 24.8, 26.3 and 228.7 s with the PMV and numbers
    (1.2 met, 0.6 clo, 0.1 m/s). With EnergyPlus alone and the same model, 2.1 s the two days and 33 s the year (the
    entry of the table of the units of the fields, 2026-12-09, below): 4.7 times in the year with the ATHB, and 6.6
    to 6.9 times with the PMV.
- Verification (the server of the author: Windows 11, Python 3.14.3, EnergyPlus 25.1, eppy 0.5.69,
  pythermalcomfort 4.8.1):
  - `tests/core/test_hook_arguments.py` (24 cases, 14 before) and
    `tests/parametric_and_optimisation/test_hook_setpoints_parameters.py` (12): all passed, in 3 min 57 s and 3 min 43
    s in the whole suite below.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): the first run, on a copy made before the docs and
    the notes were finished, gave 2374 passed, 1 skipped (that of EnergyPlus 26.1) and 1 failed, in 1 h 12 min 59 s:
    `test_the_legacy_names_are_those_of_all_the_parameters` of
    `tests/parametric_and_optimisation/test_legacy_names.py`, whose list of the parameters without a name of accim 0.x
    had not the ten new ones. With the list updated (its module: 18 passed in 11.77 s), the whole suite was run again
    on a fresh copy with the code, the tests and the docs of this commit (after it, only the lines of the notes about
    that list and these totals were written): 2375 passed and 1 skipped (the same one), without a failure, in 1 h 12
    min 56 s (the 2354 tests of the entry below, less the 2 cases of the test that was replaced, and the 24 new
    cases).
  - The docs build (`py -m sphinx -M html docs/source docs/_build`, on another copy, with the docs of this
    commit): exit 0, and the 59 lines of warnings that it had before this task (the same ones, compared without the
    folder of each copy and without the numbers of the lines).
- The rest of the whole suite of the entry of the table of the units of the fields (2026-12-09, below) with eppy 0.6.7
  as the eppy of the processes, which its commit and the entry above left running: its other 1410 tests passed in 1 h
  49 min 41 s (`1410 passed, 936 deselected`); with the first 936 of the run that was cut (935 passed and 1 skipped),
  the 2346 tests of that commit gave 2345 passed and 1 skipped with eppy 0.6.7, as with eppy 0.5.69.
- Next step: `run_ep`, the GUI and check 4 of `verify_accim_simulation` with the kept arguments (`TODO.md`, the
  entry "A4 and A6").

### 2026-12-09
#### [done] The sensitivity analysis with the parameters types of the setpoints of the SET (branch `claude/parametric-set-setpoints`, #12)
- Context: the third of the extensions that the author asked for on 2026-12-09 (`TODO.md`). `sampling_sobol`,
  `sampling_morris`, `run_sensitivity_analysis` and `run_sensitivity_analysis_by_epw` take any parameter given as a
  range, so they needed nothing for `'set setpoints'` and `'sun2026 setpoints'`. Their tests were missing (of the
  sensitivity analysis, the suite that pytest collects had the two cases of `test_sensitivity_analysis_by_epw.py`
  only, with results made in the test; the scripts `02_test_parametric_sampling.py` and `05_test_analysis_mixin.py`
  and those of the folder of the full workflow, which use the samplings, are not collected), and which parameters of
  the setpoints of the SET suit those plans had to be known.
- Changes:
  - `accim/parametric_and_optimisation/set_setpoints.py` (`check_parameters`, which `set_parameters` calls): a
    `ValueError` for a range of `tsv_limit`, which takes three values only (0.5, 0.7 and 1.0) and is a list of
    options (`_OPTIONS_ONLY`). Before, the range passed, since its two limits are valid, and the study stopped with
    the `ValueError` of the modifier in the first simulation whose sample was between them (tried at `ec56925` with
    a plan of the Latin hypercube of four rows: in its first row, `tsv_limit must be 0.5 [...] not 0.879...`).
    Nothing else changes in the code: the samplings and the analysis are as they were.
  - Tests: `tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py` (8). The plans of Sobol and Morris
    with `set_midpoint`, `set_band` and `set_clo`: their rows are within the ranges (those of Morris, on its four
    levels), and all of them can be simulated (`check_plan`); with the ranges of the two setpoints that overlap, a
    plan of Sobol has crossed rows and `run_parametric_simulation` stops before simulating anything, and with ranges
    that do not overlap the plan is valid. The indices, with a worker that simulates nothing and gives outputs that
    are a linear function of the setpoints and the clothing: those of Morris are the coefficients by the ranges
    (`mu`, with `sigma` 0), those of Sobol the shares of the variance (within 0.08 with N = 128), and the results
    come back in the order of the plan, with the repeated rows simulated once. `run_sensitivity_analysis_by_epw`
    with two weather files (an analysis, a table and a figure for each). The parameters of comfort standard 24: the
    range of `tsv_limit` refused, its options with `sampling_full_set` (and the `KeyError` of `sampling_sobol` for
    them), and `set_offset`, `ems_relaxation` and `ems_slope` as the ranges of a plan of Morris. And two with
    EnergyPlus 25.1, 15 July of the sample model in Seville: a plan of Morris of six rows of `set_midpoint` and
    `set_band`, in two processes, each row with the hook that its model keeps (the setpoints of the SET of its row,
    read from the `in.idf` of its folder): the cooling energy falls with the cooling setpoint in every step, and the
    heating energy does not fall with the midpoint nor grow with the band; and one of comfort standard 24 with the
    fallback of the EMS (`set_offset` and `ems_relaxation`), which EnergyPlus alone simulates.
  - Docs: "The sensitivity analysis" in the section *The setpoints of the SET* of
    `docs/source/parametric_and_optimisation.rst` (which parameters are ranges, an example with `sampling_morris`,
    and the heating energy of the narrow or high bands), and its section *Sensitivity analysis* (the method must be
    that of the sampling of the plan, which accim does not check).
- Files: those above, `CHANGELOG.md`, `TODO.md` (the line of the sensitivity analysis goes; a new P3 entry, for what
  follows), `notes/decisions.md` (the choices, provisional), `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md`
  (section 87).
- Findings, with nothing changed (the new P3 entry of `TODO.md`, for the author):
  - `run_sensitivity_analysis(method=...)` does not check that its method is that of the sampling of the plan, and
    SALib does not notice when the number of rows fits. Tried with SALib 1.5.2, three parameters and a linear
    output: the results of the plans of Morris with an even number of trajectories (4N rows, a multiple of the 8 of
    Sobol) are analysed as those of Sobol without an error, with first-order indices below 0 and total ones above 1
    (with N = 4 and the seed 1: S1 of −0.49, −1.32 and −1.22 and ST of 0.83, 3.24 and 3.25, where both are 0.64,
    0.36 and 0.00), and those of a plan of Sobol as those of Morris (N = 4: `mu` of −782, −241 and 5, where the
    effects are −400, −300 and 30).
  - `sampling_morris` gives SALib no seed: its plan is another one in each run (with a seed, SALib gives the same
    one). That of `sampling_sobol` (`SALib.sample.saltelli`) is always the same; SALib announces that it will remove
    `saltelli` in favour of `SALib.sample.sobol`, whose plans need a seed to be the same.
  - So the two tests with EnergyPlus simulate another plan in each run. Their rows are points of a grid of 4 × 4
    (the four levels of each range), on which SALib can draw 32 trajectories: each grid was simulated whole, once,
    and what the tests check held for the 32 trajectories and for their 1024 pairs. With `set_midpoint` from 23 to
    26 °C of SET and `set_band` from 2 to 6 K (1.1 met, 0.5 clo, 0.1 m/s), the cooling electricity goes from
    204.9 MJ (setpoints of 22 and 24 °C of SET) to 112.2 MJ (23 and 29), and the heating one from none (a heating
    setpoint of 21 °C of SET or less) to 115.6 MJ (25 and 27): the sample model opens its windows above 24 °C, so
    its high heating setpoints need heating in July (the documentation says to read both energies together). With
    comfort standard 24 and the fallback of the EMS, `set_offset` from 1 to 4 K and `ems_relaxation` from 0.4 to
    0.8: from 189.4 to 139.3 MJ of cooling by the offset, and 0.3 MJ at most by the relaxation (its `mu_star`, below
    1 % of that of the offset for every pair of trajectories).
- Verification (the server of the author, as in the entry below; SALib 1.5.2):
  - `py -m pytest tests/parametric_and_optimisation/test_set_setpoints_sensitivity.py`: 8 passed in 2 min 10 s
    (57 s and 31 s the two with EnergyPlus), with the whole suite running at the same time.
  - The whole suite (`py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, on a copy of
    the working tree, with `ACCIM_FWG_JAR` and `ACCIM_OTHER_EPPY`): 2353 passed and 1 skipped (that of EnergyPlus
    26.1), without a failure, in 1 h 7 min 19 s (with other runs at the same time; it ended in the first hour of
    2026-12-10): the 2345 of the entry below and the 8 new ones.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`): it ends without an error in 1 min 58 s, with
    the 59 lines of warnings of the entry below (the same ones).
  - The rest of the whole suite of the entry below with eppy 0.6.7 as the eppy of the processes (its other 1410
    tests) was still running when this entry was written: 504 of them, without a failure. Its totals go in the
    next entry of this log.
- Next step: the arguments of the hooks of the ATHB and of the PMV in the model, with their parameters types
  (`TODO.md`, the entry "A4 and A6").

#### [done] The table of the units of the fields: eppy 0.6 writes the models of accim in a fraction of the time (branch `claude/parametric-set-setpoints`, #12)
- Context: eppy 0.6.1 to 0.6.7 write the units of each field in its comment, and to write an object
  `EpBunch.__repr__` looks up every field of its IDD object (10,001 in `Schedule:Compact` of EnergyPlus 25.1): half
  a minute for each model that accim writes (the entry of `TODO.md` of that day, which goes). The author chose a table
  of the units of the fields, used by default while eppy writes, with an argument to go back to eppy as it is, in
  code that stays that of eppy (`notes/decisions.md`). The second of the extensions of the setpoints of the SET, and
  the first one made in Claude Code on the server of the author, where the whole suite runs (Windows, the five
  EnergyPlus versions installed, eppy 0.5.69).
- Changes:
  - `accim/sim/accis.py`: the context `units_from_table(idf_writer='eppy_units_table')`, beside
    `numbers_with_all_digits()`. While it is open, `eppy.bunch_subclass.getunits`, which `EpBunch.__repr__` asks, is
    a `_UnitsTable`: it reads the units of a field from a table of the fields of its IDD object, made the first
    time from the names of the fields and the IDD that eppy keeps in each object (`objls` and `objidd`;
    `_units_of_fields`: the units of the first field of each name, as `list.index` finds it), and asks eppy's own
    function what the table lacks; that function comes back at the end. `'eppy'` is eppy as it is, also inside
    another context (the innermost one decides), and nothing is replaced with an eppy without `getunits` (0.5.69).
    `IDF_WRITERS`, `check_idf_writer()` and `active_idf_writer()` (the `idf_writer` of the innermost open context,
    for the code that writes inside besos). `AddAccis(idf_writer=...)` writes the text of each model and each output
    IDF in the context.
  - `accim/run/run.py`: `run_ep(idf_writer=...)`; with the EMS backend, eppy writes the copies in this process
    (`prepare_run`), in the context; with the API backend, the processes of the simulations get an `idf_writer` that
    is not the default. `accim/sim/energyplus_api`: `run_simulation(idf_writer=...)` (`runner.py`), and
    `run_kept_hook_simulation` gives it to its new process (`model_hooks.py`).
  - `accim/parametric_and_optimisation`: the argument and the attribute `idf_writer` of `SimulationBase`,
    `ParametricSimulation` and `OptimisationSimulation` (a default of the class, for the objects made before); the
    backups, the copies of the test simulations, the robustness analysis and the evaluations run in its context; the
    workers of the parallel simulations get it in their `worker_kwargs` (`_run_single_evaluation_worker`), and the
    processes of platypus with the evaluator (`set_evaluator`, `_accim_idf_writer`, `_patched_eval_func`), when it is
    not the default. `patches.py`: the patched `run_building` of besos writes the copy of each simulation in the
    context of `active_idf_writer()`, and the simulation with the hook that a model keeps gets it.
  - The other functions that write a model take the argument: `print_available_outputs_mod` and
    `identify_variable_key_pattern` (`accim/utils/outputs.py`), `modify_timesteps_path`,
    `set_occupancy_to_always_path` and `set_operative_temp_control` (`accim/utils/editing.py`),
    `relative_schedule_files` and `absolute_schedule_files` (`accim/sim/schedule_files.py`) and
    `apply_heating_activation_time_sch` (`accim/sim/chile_funcs.py`). With the default: the task of the setpoints
    based on the PMV of the graphical user interface (`accim/gui/tasks.py`), and the models that
    `tools/indoor_adaptation_study.py` and `tools/compare_backends.py` save.
  - Tests: `tests/core/test_idf_writer.py` (16) and
    `tests/parametric_and_optimisation/test_parametric_idf_writer.py` (10). Two of them run in new processes, with a
    version of eppy that writes the units and with one that does not (that of the environment, and the one of the
    folder of the environment variable `ACCIM_OTHER_EPPY`; skipped without it): the files written with the table and
    by eppy alone, byte by byte (the sample model with the ACCIS, and an output IDF of `AddAccis`), with the table
    answering for all the fields; and nothing changed in `eppy.bunch_subclass`, nor in the files, with eppy 0.5.69.
    The others do not depend on the version of eppy: the table, the nested contexts, and the `idf_writer` of the
    context in which each site writes (also the arguments of the workers, the evaluators, the JSON of the process of
    the hook, and a simulation with `run_simulation` in a new process).
  - Docs: section 4.9 of the detailed use (how accim writes the models with eppy 0.6, and the context for the models
    that the users save), the arguments of `AddAccis` (section 4.2) and of `run_ep` (4.6); "The time of the
    simulations" of `docs/source/parametric_and_optimisation.rst`, with the times measured again, and the docstrings
    of `accim.sim.energyplus_api.model_hooks`, `accim.parametric_and_optimisation.set_setpoints` and
    `SimulationBase`.
- Files: those above, `CHANGELOG.md` (the new entry, and the times of that of the parametric module), `TODO.md` (the
  entry of the time of eppy 0.6 goes; a P3 entry to report it to eppy, which the author decides), `notes/decisions.md`
  (the choices of the implementation, provisional), `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 86).
- Verification (the server of the author: Windows 11, Python 3.14.3, a CPU of 6 cores, EnergyPlus 9.4, 9.6, 25.1,
  25.2 and 26.2, eppy 0.5.69; eppy 0.6.7 installed in a folder apart, `pip install --target <folder> --no-deps
  eppy==0.6.7`, which is the first of the paths of the modules of the processes that use it):
  - The files: with eppy 0.6.7, the sample model with the ACCIS and the setpoints of the SET (561 objects, 45 of
    them `Schedule:Compact`) written with the table and by eppy alone is the same file, byte by byte (671,034
    bytes), and so are the sample model with the ACCIS and an output IDF of `AddAccis`
    (`test_eppy_writes_the_same_files_with_the_table_of_the_units`); eppy 0.5.69 writes 662,196 bytes, without the
    units.
  - The times, with that model, EnergyPlus 25.1 and hourly outputs, with nothing else running but for the figures in
    brackets (measured with the suite or other tests running): `saveas` takes 0.1 s with eppy 0.5.69, 0.4 s with
    eppy 0.6.7 and the table, and 34.1 to 34.3 s with eppy 0.6.7 alone (35.8 to 36.0 s). The simulations with the
    hook that the model keeps (`run_kept_hook_simulation`, a new process), for 2, 7 and 31 days of July and a year:
    with the hook of the table of the SET, 10.9, 11.7, 13.8 and 56.4 s with eppy 0.5.69, 10.7, 10.9, 14.1 and 60.4 s with eppy 0.6.7
    and the table, and 44.4, 45.1, 47.7 and 89.0 s with eppy 0.6.7 alone; with the hook of comfort standard 24,
    49.5, 54.9, 86.1 and 452.3 s (7 min 32 s) with eppy 0.5.69, 49.7, 52.9, 80.8 and 445.5 s (7 min 26 s) with eppy 0.6.7 and the table, and 80.0 s
    for the 2 days with eppy 0.6.7 alone. EnergyPlus alone with those models, without their hook: 2.1, 2.6, 4.3 and 33.4 s with that of the setpoints of the SET and
    2.2, 2.5, 4.4 and 33.1 s with that of comfort standard 24; with the fallback of the EMS of comfort standard 24, 2.3, 2.5, 4.6 and 37.4 s. So the simulation with the
    hook of the table of the SET takes some 8.5 s more than EnergyPlus alone whatever its length, and that of
    comfort standard 24 some 47 s (where they go is the question of its faster hook, `TODO.md`); in a year, 1.7 to 1.8 and 13.5 to 13.7
    times as long as EnergyPlus alone; and eppy 0.6.7 alone adds the 34 s of writing the copy. The rows of a
    parametric simulation of four rows and one process (the time of `run_parametric_simulation` by its rows): with
    `'set setpoints'`, (13.2 s) for 2 days and (61.1 s) for a year with eppy 0.5.69, 14.0 and 60.2 s with eppy 0.6.7
    and the table, and 89.8 s for 2 days with eppy 0.6.7 alone (besos writes the model, the process of the hook
    writes it again, and the backup is written once); with `'sun2026 setpoints'` and the fallback of the EMS,
    (4.9 s) and (45.8 s), 5.3 and 43.8 s, and 47.4 s. The times of the documentation of 2026-12-09 (20 s more for
    each simulation; 22 and 62 s with the table of the SET, 51 s and 6 min 9 s with comfort standard 24, against 1.2
    and 25 s) were those of eppy 0.6.7 alone in the Linux container: the documentation has now those of the server.
  - The whole suite at `ec56925`, before the changes, in a worktree of the commit (`py -m pytest tests/core
    tests/parametric_and_optimisation -q -p no:cacheprovider`, one process): 2316 passed and 4 skipped, without a
    failure, in 57 min 29 s (with other runs at the same time). It is the first run of the whole suite of this
    branch on Windows: the 14 tests that failed in the Linux container pass here, and the 4 skipped are that of
    EnergyPlus 26.1, which is not installed, and the 3 of the tool of the Future Weather Generator, which need its
    jar in `ACCIM_FWG_JAR` and Java 17.
  - The whole suite with the changes, on a copy of the tree (the same command, one process, the eppy 0.5.69 of the
    environment, with the jar of the Future Weather Generator in `ACCIM_FWG_JAR` and Java 17 in the `PATH`, with
    which the 3 tests of the tool run): 2345 passed and 1 skipped (that of EnergyPlus 26.1), without a failure, in
    1 h 6 min 7 s (with other runs at the same time).
  - Where accim writes its models: the whole suite again with a probe in every process (it records each call of
    `IDF.idfstr` of eppy, which `save`, `saveas` and `savecopy` call, with the contexts of `units_from_table` that are
    open and the code that calls it; a script of the session, not part of accim): 2345 passed and 1 skipped, in
    1 h 4 min 36 s, and 1301 writes in 103 processes. The 993 of the code of accim were all inside a context: 989
    with the table (653 of the output IDFs of `AddAccis` and 218 of its constructor, 66 of `run_simulation`, 14 of
    the patched `run_building` of besos, 11 of the backups and of the copies of the test simulations of the
    parametric module, 6 of `run_ep`, and 21 of the functions that save a model) and the 4 of the tests that ask for
    `idf_writer='eppy'`. The other 308 are those of the tests themselves and of the scripts that they run in new
    processes, which save the models that they prepare: 299 with eppy alone, and 9 inside a context that the test
    opens.
  - The whole suite with eppy 0.6.7 as the eppy of the processes (its folder first in `PYTHONPATH`, and that of eppy
    0.5.69 in `ACCIM_OTHER_EPPY`): its first 936 tests, 935 passed and 1 skipped, without a failure, in the 2 hours
    after which the run was cut (a limit of the session, not a failure: the tests save their own models with eppy
    0.6.7 alone, so that part of the suite took some 4 times as long); the other 1410 are running again, and their
    totals go in the next entry of this log.
  - The docs build (`py -m sphinx -M html docs/source docs/_build`): it ends without an error in 1 min 48 s, with the
    59 lines of warnings that it has at `ec56925` (the same ones, but for the numbers of their lines).
- Next step: the sensitivity analysis with the parameters types of the setpoints of the SET (`TODO.md`).

#### [done] The setpoints of the SET by their midpoint and the width of their band (branch `claude/parametric-set-setpoints`, #12)
- Context: the modifiers of the parameters of `'set setpoints'` change one argument at a time, so nothing kept the
  heating setpoint of the SET below the cooling one in the plans of the samplings that take ranges (with ranges that
  overlap, those of the Latin hypercube, Sobol and Morris had crossed rows, which `check_plan` refuses) nor in the
  optimisations, where an evaluation with crossed setpoints fails. The first of the extensions that the author asked
  for on 2026-12-09 (`TODO.md`).
- Changes:
  - `accim/sim/comfort_hooks.py`: `modify_set_setpoints` takes `set_midpoint` (°C of SET) and `set_band` (K of SET,
    greater than 0) in the models of `apply_set_setpoints`: the heating setpoint of the SET is `set_midpoint -
    set_band/2` and the cooling one `set_midpoint + set_band/2`. The model keeps both numbers beside its setpoints
    (two more lines of `HookArguments`, which the hook does not read: `_kept_to_arguments` takes the setpoints), so
    the one that is not given is the one kept, or that of the setpoints (their midpoint, or their difference), and
    the setpoints do not depend on the order of the changes; changing a setpoint by itself removes them. A
    `ValueError` with both ways in a call, with a band that is not greater than 0 and with comfort standard 24.
  - `accim/parametric_and_optimisation`: the parameters `set_midpoint` and `set_band` of `'set setpoints'`
    (`funcs_for_besos/param_set.py`: `modify_set_midpoint` and `modify_set_band`; `params_dicts.py`; `parameters.py`:
    the classes `SetMidpoint` and `SetBand`); `set_setpoints.check_parameters` refuses a study with the setpoints and
    their midpoint or band, whose setpoints would depend on the order of the parameters.
  - Tests: `tests/core/test_hook_arguments.py` (the band alone, the midpoint alone, both in both orders against the
    pair of setpoints and against a model prepared with them, a setpoint changed afterwards, the values that are not
    valid, comfort standard 24) and `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` (the ranges
    of both without a warning, a Latin hypercube of 12 samples whose plan `check_plan` takes and whose hooks have a
    heating setpoint below the cooling one, the band alone, a band of 0, both ways in a study, and `'sun2026
    setpoints'`, which has neither); `test_legacy_names.py` (the two parameters have no names of accim 0.x).
  - Docs: the section *The setpoints of the SET* of `docs/source/parametric_and_optimisation.rst` (the table of the
    parameters types, and a point with an example) and section 4.9.2 of the detailed use.
- Files: those above, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 85), `notes/decisions.md`,
  `notes/work-log.md`.
- Verification (the Linux container of the entries below: EnergyPlus 25.1, Python 3.12):
  - The whole suite with eppy 0.5.69, on a copy of the working tree (a worktree of `509e02e` with the changes of the
    two entries, a process of pytest for each of its 134 files, three at a time, with a virtual display): 2243 passed,
    63 skipped and 14 failed (10 min 59 s), against 2241, 63 and 14 at `509e02e` (the entry below): the two new tests
    (`test_hook_arguments.py`, 14 passed; `test_set_setpoints_parameters.py`, 18 passed), and the same 14 failures of
    the container, test by test.
  - With eppy 0.6.7, the two new tests and those of the lists of the parameters: 22 passed (1 of
    `test_hook_arguments.py`, and 21 of `test_set_setpoints_parameters.py` and `test_legacy_names.py`).
  - The docs build: 95 warnings, those of `4d39bb7` (the same messages); the new point of the section of the
    parametric module, with its example, and the paragraph of section 4.9.2 are in the HTML.
  - Not simulated: the new parameters change the two setpoints that the model already kept, which the tests compare
    with those of a model prepared with them; the simulations with those setpoints are those of the entry of
    `509e02e`.
- Next step: how accim writes the models with eppy 0.6 (the table of the units of the fields, `TODO.md`), and the other
  extensions of the entry of `TODO.md`.

#### [done] The setpoints of the SET in the parametric module: the whole suite, the version of eppy in its times, and the answers of the author (branch `claude/parametric-set-setpoints`, #12)
- Context: the entry below was committed (`509e02e`) while the tests of `tests/core` that use neither the hooks, the
  parametric package nor the GUI were still running, and with the times of the simulations measured with eppy 0.6.7,
  the version that pip installs today. The author answered the list of extensions of #12 the same day.
- Changes (notes only, no code):
  - The results that were left (the verification below); the entry below no longer says that those tests were
    running, nor names "an earlier note" for the factor of 15 between the backends, which no note of the repository
    had (it was a measurement of the same work, with runs of two days).
  - The time that eppy takes to write the models is that of eppy 0.6.1 to 0.6.7, not that of eppy 0.5.69, the version
    of the environment of the author (`notes/INFORME_SESION_v1.2.0_2026-11-12_4.md`): `EpBunch.__repr__` of eppy
    0.5.69 writes the comments of the fields without their units and never looks them up, and the six releases of
    eppy 0.6 have the `__repr__` that does. So the "fixed time of some 20 s for each simulation" of the entry below,
    of `docs/source/parametric_and_optimisation.rst` ("The time of the simulations"), of the docstrings of
    `accim.sim.energyplus_api.model_hooks` and `accim.parametric_and_optimisation.set_setpoints` and of section 84 of
    `CAMBIOS_CODIGO_v1.2.0.md` is that of eppy 0.6.7: section 84 says so now, and the documentation is corrected with
    the times measured again, in the commit that changes how accim writes the models (`TODO.md`).
  - The answers of the author (2026-12-09), recorded in `TODO.md`, `notes/decisions.md` and `notes/questions.md`: he
    asked for all the extensions of the list, each with its commit and with `TODO.md` updated (the new entry "The
    setpoints of the SET: the extensions that the author asked for on 2026-12-09", and the status of the entries "A4
    and A6" and "`AddAccis` with comfort standard 24"); his request for the hooks of the ATHB and of the PMV, `run_ep`,
    the GUI and check 4 with the design of the kept arguments was taken as his acceptance of it (he was told so); and
    on the time of eppy 0.6, he wants the code of accim based on eppy and besos, and chose the table of the units of
    the fields used by default while eppy writes, with an argument to go back to eppy as it is (not implemented yet).
    `CHANGELOG.md` no longer calls the design of the kept arguments provisional.
- Files: `DEVLOG.md`, `TODO.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 84), `notes/decisions.md`,
  `notes/questions.md`, `notes/work-log.md`.
- Verification (the Linux container of the entry below: EnergyPlus 25.1, Python 3.12, 4 CPUs):
  - The whole suite at `509e02e` with eppy 0.5.69 (`pytest tests/core tests/parametric_and_optimisation`, in a
    worktree of that commit, a process of pytest for each of its 134 files, three at a time, with a virtual display):
    2241 passed, 63 skipped and 14 failed, in 12 min 5 s. At `4d39bb7`, the same way (132 files): 2211 passed, 63
    skipped and 14 failed, in 10 min 32 s; the 30 more that pass are the new tests (13 and 17). The 14 that
    fail in both are the 8 of `tests/core/test_energyplus_versions.py`, which expect the folders of EnergyPlus of
    Windows (`C:/EnergyPlusV25-2-0/Energy+.idd`), and the 6 of
    `tests/parametric_and_optimisation/test_plotting_parametric_new_methods.py` (`'FigureCanvasBase' object has no
    attribute 'get_renderer'`, the matplotlib of the container, also with the display). The 63 skipped: 24 look for
    EnergyPlus 25.1 in its folder of Windows (`C:/EnergyPlusV25-1-0`), 17 need EnergyPlus 25.2, 10 EnergyPlus 26.2, 2
    both 25.1 and 25.2, 1 EnergyPlus 9.6 and 1 EnergyPlus 26.1, 3 the jar of the Future Weather Generator and 1 pyfwg,
    and 4 are checks of Windows (3 of `MAX_PATH` and 1 of the drives). The golden master is among those that pass (31
    passed and 4 skipped, which need EnergyPlus 26.2, in 44 s).
  - With eppy 0.6.7, the rest of the run of the entry below: of the other 49 files of `tests/core`, 48 gave 860 passed
    and 17 skipped, without a failure. The process of pytest of the 49th, the golden master, was stopped by mistake
    with another run; the processes that it had started went on to their end (1 h 12 min, with other runs in the same
    CPUs) and wrote the 27 outputs that this container can make (the other 4 need EnergyPlus 26.2), which are identical
    to the golden files with the comparison of the test itself, run by hand. So with eppy 0.6.7 the golden master was
    compared, not passed as a test.
  - The time of eppy by version: `saveas` of the sample model with the ACCIS (`vrf_ac`) and the setpoints of the SET
    (561 objects, 45 of them `Schedule:Compact`) takes 0.07 s with eppy 0.5.69 (650,373 bytes) and 18.2 to 25.4 s with
    eppy 0.6.7 (659,211 bytes: the units of the fields in their comments). The tests show it: with eppy 0.5.69,
    `tests/core/test_hook_arguments.py` takes 30 s (4 min 11 s with eppy 0.6.7), and
    `test_set_setpoints_parameters.py`, `test_epmv_parameters.py` and `test_legacy_names.py`, 1 min 10 s (4 min 34 s).
  - The times of the simulations with eppy 0.5.69 (the model and the periods of the entry below, with one or two of the
    4 CPUs taken by another run): with the hook of `'set setpoints'`, 5.4 s for 2 days, 7.5 s for 7, 7.0 s for 31 and
    29.6 s for a year, against 1.2, 1.5, 2.1 and 16.5 s with EnergyPlus alone; with the hook of comfort standard 24,
    34.8, 39.5 and 56.7 s for 2, 7 and 31 days (its year was not measured), against 1.3, 2.0 and 2.1 s. So the fixed
    time of the backend of the API with the table of the SET is some 4 s with eppy 0.5.69, and the other 16 s of the
    entry below are eppy 0.6.7 writing the copy of the model; with comfort standard 24, some 33 s of two days are
    neither eppy nor EnergyPlus (to be looked into with its faster hook, `TODO.md`).
- Next step: the extensions, in the order of the entry of `TODO.md`: the setpoints of the SET by their midpoint and the
  width of their band, and how accim writes the models with eppy 0.6.

#### [done] The setpoints of the SET in the parametric module: the models keep the arguments of their hook (branch `claude/parametric-set-setpoints`, #12)
- Context: the parametric module had four parameters types (the accim predefined and custom models, and the aPMV and
  ePMV setpoints); the setpoints of the SET (`apply_set_setpoints`) and of comfort standard 24
  (`apply_sun2026_setpoints`) are those of a hook of the backend of the Python API of EnergyPlus, a Python object that
  besos cannot run and whose arguments were not in the model (the entry "A4 and A6" of `TODO.md`), so a parametric
  simulation or an optimisation could not vary them, and the models prepared for a hook that besos simulated ran
  without their setpoints, in silence.
- Changes:
  - `accim/sim/ems/hook_arguments.py` (new): the EMS program `HookArguments`, which nothing runs, with a line
    `set HookArg_<argument> = <number>` for each argument (`program_lines`, `set_hook_arguments`, `hook_arguments`,
    `hook_arguments_of_file`).
  - `accim/sim/comfort_hooks.py`: `SetSetpointHook.kept_arguments()` and `from_model()` (and those of
    `Sun2026SetpointHook`), `hook_from_model()`, `hook_from_file()` and `modify_set_setpoints()`;
    `apply_set_setpoints` and `apply_sun2026_setpoints` keep the arguments of their hook in the model (with those of
    the fallback of the EMS). The hooks of the ATHB and of the PMV keep none (`kept_kind = None`).
  - `accim/sim/energyplus_api/model_hooks.py` (new): `run_kept_hook_simulation()`, the simulation of a model with the
    hook that it keeps, in a new process started with `subprocess`, whose result and warnings come back as JSON.
  - `accim/parametric_and_optimisation`: `set_setpoints.py` (new: the checks of the arguments, of the models, of the
    parameters and of the plan), `funcs_for_besos/param_set.py` (new: the modifiers), `params_dicts.py`
    (`hook_accis_params`, `set_setpoints_params`, `sun2026_setpoints_params`), `parameters.py` (the lists of the
    parameters and a class for each one), `patches.py` (`_ensure_run_energyplus_runs_setpoint_hooks`, which the patch
    of the copies of `in.idf` applies first, and `_without_setpoint_hooks`), `funcs_for_besos/param_accis.py`
    (`drop_invalid_param_combinations` leaves out the crossed setpoints of the SET) and `main.py` (the parameters
    types `'set setpoints'` and `'sun2026 setpoints'` and the argument `setpoints_arguments` of `SimulationBase`,
    `ParametricSimulation` and `OptimisationSimulation`; `get_available_parameters`, `set_parameters`,
    `sampling_full_set`, `set_evaluator`, `run_parametric_simulation` and the test simulations of the available
    outputs).
  - Tests: `tests/core/test_hook_arguments.py` (13) and
    `tests/parametric_and_optimisation/test_set_setpoints_parameters.py` (17); `test_legacy_names.py` (the ten new
    parameters have no names of accim 0.x) and `test_epmv_parameters.py` (the message of the parameters types).
  - Docs: the section *The setpoints of the SET* of `docs/source/parametric_and_optimisation.rst`, section 4.9.2 of
    the detailed use (the arguments that the model keeps) and 4.9.1 (check 4), and the four new modules in the API
    reference.
- Files: those above, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 84), `notes/decisions.md`,
  `notes/questions.md`, `notes/work-log.md`.
- Verification (a Linux container, EnergyPlus 25.1, Python 3.12, pythermalcomfort and numba of `accim[comfort]`):
  - The new tests, in their last state: `tests/core/test_hook_arguments.py`, 13 passed (4 min 11 s);
    `tests/parametric_and_optimisation/test_set_setpoints_parameters.py`, `test_epmv_parameters.py` and
    `test_legacy_names.py`, 37 passed (4 min 34 s). Three of them simulate with EnergyPlus.
  - The folder `tests/parametric_and_optimisation`: 526 passed, 18 skipped and 6 failed (11 min 31 s, with other
    simulations running), against 508 passed, 18 skipped and 7 failed at `4d39bb7` in the same container (6 min
    34 s): the 17 new tests, and `test_identify_variable_key_pattern_with_a_model_moved_with_its_schedule_files`,
    which did not find `ReadVarsESO` at `4d39bb7` (`accim/utils/outputs.py` looks for it in `/usr/local/bin`, where
    a link to that of the installation was made between both runs). The six that fail in both runs are those of
    `test_plotting_parametric_new_methods.py` (`'FigureCanvasBase' object has no attribute 'get_renderer'`: the
    matplotlib backend of the container).
  - `tests/core`, with a process of pytest for each file. The files of the hooks (those that name `comfort_hooks`, its
    functions and classes or the study script): `test_comfort_hooks.py`, 55 passed (30 min 57 s);
    `test_sun2026_set.py`, `test_people_set_inputs.py`, `test_pierce_set.py` and `test_missing_hook.py`, 53 passed
    (31 min 55 s); `test_drift_limiter.py`, `test_indoor_adaptation.py`, `test_indoor_adaptation_study.py`,
    `test_table_optional_outputs.py` and `test_verification.py`, 103 passed and 1 failed (40 min 24 s):
    `test_the_limiter_in_energyplus_with_both_backends`, which did not find `ReadVarsESO` either and passed with that
    link (1 min 44 s). The backend of the API and the text of the numbers: `test_energyplus_api.py`, 33 passed (5 min
    54 s), and `test_numbers_as_text.py`, 5 passed (7 min 10 s). The 24 files that import the parametric package or
    the GUI (`test_gui.py`, `test_printed_messages.py`, `test_setpoint_limits.py`, `test_jpn_aqilah2025.py`,
    `test_existing_hvac.py`, `test_outdoor_metric.py`, `test_pmv_input_parameters.py`...): 532 passed, 53 skipped and
    8 failed; the 8 are those of `test_energyplus_versions.py`, which expect the folders of EnergyPlus of Windows
    (`C:/EnergyPlusV25-2-0/Energy+.idd`, where Linux has `/usr/local/EnergyPlus-25-2-0/Energy+.idd`) and fail the same
    at `4d39bb7`. Of the 53 skipped, 29 are the tests of `test_gui.py` that open windows: with a virtual display
    (`xvfb-run`), that file gives 133 passed (4 min 43 s). The other 49 files of `tests/core`, which use neither
    the hooks, the parametric package nor the GUI, ended after the commit: their result, and that of the whole suite,
    are in the entry above. The other tests skipped are those that need
    EnergyPlus 25.2, 26.1 or 26.2, or EnergyPlus in the folders of Windows, the Future Weather Generator and pyfwg:
    the whole suite is left for the machine of the author. The tests call `energyplus.exe`: in the container, a link
    to `energyplus` in the folder of the installation.
  - The results, digit by digit (`test_the_simulation_with_the_hook_that_the_model_keeps`: 15 July of the sample
    model in Seville, `vrf_ac`, setpoints of 21 and 27 °C of the SET): the ESO files are identical with the hook made
    from the file in a new process and with the hook that prepared the model; with and without the program
    `HookArguments`; and with the model changed with `modify_set_setpoints` (a cooling setpoint of 25 °C of the SET)
    and the model prepared with it. The copy without the program and the changed model are read with
    `numbers_as_text(only_wide=True)`: read without it and saved, the copy had the coefficients of the curves of the
    VRF system with 7 significant digits, and 869 of the some 2,600 lines of data of its ESO file differed (up to
    2.7e-10 K in the zone temperatures and 1.1e-3 J in the hourly energies), which the first version of the test took
    for an effect of the program. With EnergyPlus alone (two days of July, comfort standard 24 with the fallback of
    the EMS), the ESO file is also the same with and without the program (5,693 lines, and the same 25 warnings).
  - The parametric module, end to end (two days of July of the sample model in Seville, hourly outputs): with
    `'set setpoints'`, the cooling electricity went from 267 MJ with a cooling setpoint of 28 °C of the SET to 372 MJ
    with 25 °C, and the cooling setpoints of the zones were those of the tables of each hook; with `'sun2026
    setpoints'`, from 271 MJ with the band of ±0.5 of TSV to 109 MJ with ±1.0 with the hook, and from 283 to 121 MJ
    with the fallback of the EMS, which EnergyPlus simulated alone. With two processes, the four rows of the cooling
    setpoints of 25 and 28 °C of the SET and the clothing insulations of 0.5 and 0.7 clo: 372, 441, 267 and 310 MJ
    (2 min 4 s, with the tests running). Two optimisations (NSGA-II, 4 evaluations, one process): `set_offset` from
    1.0 to 4.0 with the fallback, 1 min 18 s (about 20 s for each evaluation), and `set_cooling_setpoint` from 25 to
    28 °C with the hook, 2 min 38 s (about 39 s for each one). The other samplings (`sampling_lhs`,
    `sampling_full_factorial`, `sampling_sobol`, `sampling_morris` and `sampling_custom`) make their plans with the
    new parameters (not simulated): with ranges of both setpoints of the SET that overlap, `set_parameters` warns, and
    the plans of the Latin hypercube, Sobol and Morris had a crossed row each, which `check_plan` refuses.
  - The times of the simulations themselves (the same model, with other processes running in the 4 CPUs of the
    container): with the hook of `'set setpoints'` (its table), 21.9 s for 2 days, 27.9 s for 7, 36.0 s for 31 and
    61.8 s for a year, against 1.2, 1.5, 2.7 and 24.6 s with EnergyPlus alone; with the hook of comfort standard 24
    (the bisection in each timestep), 51.2, 64.0, 71.4 and 368.7 s (6 min 9 s), against 1.2, 2.5, 3.1 and 23.8 s; and
    with its fallback of the EMS, EnergyPlus alone, 1.3, 2.6, 2.2 and 27.1 s. So the ratio between the backends
    depends on the period (18 with two days and the table): the backend of the API has a fixed time of some 20 s
    (with eppy 0.6.7: the entry above), and a year takes 2.5 times as long with the table and 15 times with the
    bisection.
  - Most of that fixed time is eppy 0.6.7 writing the model (the new entry of `TODO.md`): `saveas` of the sample model
    with the ACCIS and the setpoints of the SET takes 23.5 to 25.4 s, of which 18.9 to 22.6 s are its 45
    `Schedule:Compact` objects (`EpBunch.__repr__` calculates the units of the 10,001 fields of their IDD object for
    each of them); with the units read from a table made once for each IDD object, 2.2 s and the same file, byte by
    byte. It is not changed here: besos writes the model of each simulation the same way, with every parameters
    type.
  - The docs build (Sphinx 9.1.1, without the notebooks): 95 warnings, those of `4d39bb7` (the same messages, at
    other lines); the new section of the parametric module, its link and the four new modules of the API
    reference are in the HTML.
- Next step: the answer of the author on the provisional design (`notes/questions.md`); then the rest of the entry
  "A4 and A6" of `TODO.md` (the hooks of the ATHB and of the PMV, check 4 of the verification, `run_ep` and the GUI).

### 2026-11-24
#### [done] The study in mixed mode with EnergyPlus: its tests, the hooks in mixed mode and the indicators of the tables made with `block_zone_hierarchy` (branch `v1.2.0`)
- Context: the entry below (Claude Science, in the working tree, without a commit) left four things for the repository:
  the tests that simulate with EnergyPlus (15 of the 99 of the five files of the hooks and the study), a test with
  EnergyPlus of the hooks in mixed mode, the indicators of the models whose zones have not the pattern block:zone, and
  the documentation build. A session of Claude Code on the server did them, by instruction of the author: without
  reopening the decisions of 2026-11-24, without changing the defaults of the script and without the simulations of
  the study; it committed this entry and the one below when the author asked for it, after its report.
- Changes: `tests/core/test_comfort_hooks.py`: a test with EnergyPlus of the hooks in mixed mode,
  `test_the_windows_of_mixed_mode_follow_the_setpoints_of_the_hook_in_energyplus` (six simulations: the hooks of
  comfort standard 24, of the PMV and of the ATHB, each with the ventilation controls 2 and 1), with
  `_mixed_mode_model` (the sample model with `vrf_mm`, HVAC mode 2 and an offset of the ventilation setpoint of −0.5 K,
  `VST_OFFSET`, at timestep frequency, with the flag `HookVST_<zone>` as an output and the copies of the values that
  the sensors of the ACCIS and of the hook read at the beginning of each timestep) and `_hook_setpoints`.
  `accim/data/postprocessing/indoor_adaptation.py`: `_output_key`, with which
  `table_indicators(pythermalcomfort_set=...)` finds the People objects and the outputs of the zones that `Table` names
  with a block of `block_zone_hierarchy` by their names without it (their names in the table first, so nothing changes
  for the zones named block:zone). `tools/indoor_adaptation_study.py`: `simulate_run_periods()`, with which the models
  simulate the run periods of the weather file and not their sizing periods, and its docstring.
  `tests/core/test_people_set_inputs.py` (`test_the_indicators_of_the_tables_made_with_block_zone_hierarchy`, without
  EnergyPlus: a model with the zones Core_ZN and Perimeter_ZN_1) and `tests/core/test_indoor_adaptation_study.py`
  (`test_the_models_simulate_the_run_periods_and_not_the_sizing_periods`). Sections 4.1.2 and 4.7.6 of the detailed
  use.
- The tests that simulate (EnergyPlus 25.1, Python 3.14.3, pythermalcomfort 4.8.1, numba 0.68.1):
  - The five files (`test_comfort_hooks.py`, `test_sun2026_set.py`, `test_indoor_adaptation_study.py`,
    `test_missing_hook.py` and `test_people_set_inputs.py`) on the working tree as Claude Science left it: 99 passed
    (12 min 48 s), the 15 that simulate among them.
  - The whole suite, `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`, in worktrees
    of `5032816` (several runs at the same time, so the times are longer than those of a run alone): the commit itself,
    2263 passed and 4 skipped (54 min 27 s; the test of EnergyPlus 26.1, not installed, and the three of
    `test_morphing.py` that need the jar of the Future Weather Generator in `ACCIM_FWG_JAR`); with the 11 files of
    2026-11-24, 2276 passed and the same 4 skipped (53 min 16 s): the 2266 tests that both runs have give the same
    outcome, and 14 are new (one of them a test of before with another name, `test_apply_athb_setpoints_needs_the_accis`,
    without its check of the `ValueError` of mixed mode); with the files of this entry, 2284 passed and the same 4
    skipped (55 min 21 s): the eight new tests, and no other outcome changed (that run had the test of the hooks in
    mixed mode before a variable of it was renamed; its six simulations passed again after it, below). No test fails
    with the changes of 2026-11-24, so nothing was fixed in them.
- The hooks in mixed mode with EnergyPlus, measured in the six simulations of the new test (two days of July in
  Seville, 288 timesteps of each of the two zones, 144 of them occupied; 25 to 60 s each):
  - The days are those in which the zones of each hook both ventilate and are cooled while they are occupied: 2 and 3
    July (up to 34 and 29 °C outdoors) with comfort standard 24 and the ATHB, and 4 and 5 July (up to 24.6 and 26 °C)
    with the PMV. On 2 and 3 July, the VRF systems of the zones with the PMV setpoints cool in 142 of their 144
    occupied timesteps (all but the first one of each day), and their windows never open, as in the week of July of
    the entry below; and on 15 to 17 July no zone ventilates with comfort standard 24 either (its systems cool in all
    the occupied timesteps). The zones have no occupants on 6 and 7 July (a weekend of the run period).
  - The hook gave its setpoints in every timestep (`HookVST_<zone>` is 1 in the 288); the setpoints without the
    tolerance are those of its bisection with the values that its sensors read (within 1e-6 K, every 25 timesteps),
    and those of the thermostats are 0.1 K within them. The ventilation setpoint is the midpoint of the two setpoints
    of the zone plus the offset with the ventilation control 2 (within 4e-15 K; 0.39 K or more away from the comfort
    temperature of the comfort standard of the zone plus the offset, in every timestep) and the heating setpoint plus
    the offset with 1 (exactly), and the minimum outdoor temperature is the heating setpoint minus 50 K.
  - The ventilation hours of each timestep of each zone are those that `ApplyAST_<zone>` decides with those setpoints
    and the copies of its sensors (occupied, the two coils off, the operative temperature above the ventilation
    setpoint, below the cooling setpoint and above the outdoor temperature, the outdoor temperature above the minimum
    and the wind speed up to the maximum): no timestep differs in the six simulations. The zones of comfort standard
    24 ventilate in 80 and 91 of their 144 occupied timesteps with the ventilation control 2 and in 89 and 92 with 1;
    those of the PMV, in 21 and 25, and in 67 and 87; those of the ATHB, in 56 and 32, and in 62 and 38. Each zone has
    18 to 99 occupied timesteps with its operative temperature at or above the cooling setpoint of its thermostat and
    50 to 110 with a coil on, none of them with ventilation. The air change rate through the windows of a zone (*AFN
    Zone Ventilation Air Change Rate*) is 13.6 ach or more in its timesteps with ventilation hours and 0.28 ach at most
    in the others. The output *AFN Surface Venting Window or Door Opening Factor* of the three windows of each zone
    is above 0 in the timesteps with ventilation hours, and only in them (1 with the ventilation control 1, 0.25 to
    0.97 with 2), in the six simulations: with the sample model and timestep outputs, it does show the opening that
    the EMS sets (the test does not use it, as the instructions of the session asked).
  - The values that the sensors read are not always the outputs of the previous row: the sensors of the coils read
    those of the last system timestep of the previous timestep, and the outputs are the means of the timestep (in an
    exploratory run of the PMV setpoints from 4 to 6 July, the heating coil of a zone was on in 9 rows by its output
    and in 8 by its sensor). So the test copies the sensors, as those of the hooks do since 2026-11-19.
  - Checked by breaking the code: with a program `ApplyHookVST_<zone>` that does nothing, the test of the ATHB with
    the ventilation control 2 fails (the ventilation setpoint of its first zone differs in 287 of its 288 timesteps, by
    up to 2.1 K) and that with 1 passes.
  - For the decision of the author on the limits of the ventilation (the entry of block F of `TODO.md`): while a zone
    ventilates, `ApplyAST_<zone>` does not set its thermostat, which keeps the setpoints of the last timestep without
    ventilation (in all the timesteps with ventilation of the six simulations: 100 and −100 °C, those of the timesteps
    without occupants, or those of the last occupied timestep without ventilation). With the PMV setpoints (heating
    setpoints of 24.0 to 25.7 °C with the 0.5 clo of the model, and the outdoor air at 16.1 to 25.0 °C while the zones
    ventilate), the heating coils of the two zones give 7.7 and 9.3 kWh in the two days of July with the ventilation
    control 2 and 41.5 and 53.4 kWh with 1, all of it in the timesteps with the windows open (92 to 94 %: 16 of 21 and
    20 of 25 of them with the ventilation control 2, and 29 of 67 and 30 of 87 with 1) and in the timestep after one
    of them (2 and 2, and 21 and 21 timesteps), in which the EMS reads the coil on and closes the windows; none in any
    other timestep. With comfort standard 24 and the ATHB (heating setpoints of 20.4 °C at most) the heating coils do
    not work. This is the order within the hour that the hourly results of the entry below could not show: the system
    heats while the windows are open, and in the timestep in which they close.
- The indicators of the models whose zones have not the pattern block:zone, with the small office of the DOE
  (`RefBldgSmallOfficeNew2004_Chicago.idf` of EnergyPlus 25.1 and its weather file of Chicago, `--begin 7/15 --end
  7/16 --cases ii_en16798,iii_model,i_pmv --script-type ex_ac`):
  - Reproduced: `ValueError: The zones ['BUILDING:CORE_ZN', 'BUILDING:PERIMETER_ZN_1', ...] of the table have no People
    objects in the model of the simulation`. `Table` names the zones with their block, `people_inputs` gives them by
    the key of their outputs ('Core_ZN'), and `set_of_results` looked for the columns of the CSV file by the names of
    the table. With `_output_key`, the run ends and writes `indicators.csv`: no other error followed.
  - But its 48 rows were those of the design days (24 of 21 January and 24 of 21 July), not of 15 and 16 July: the
    example files of EnergyPlus simulate their sizing periods only (`SimulationControl`: Yes for the sizing periods
    and No for the run periods of the weather file), and the script only set the dates of the run period (483, 428
    and 600 kWh of the heating coils of the three cases, all the occupied hours above the seasonal range). With
    `simulate_run_periods()`, the 48 rows are those of 15 and 16 July: 0.0 kWh of the heating coils, 159.4, 137.7 and
    235.3 kWh of the cooling coils and 64.0, 43.8 and 83.1 kWh of the HVAC system (EN 16798-1, the causal SET model
    and the PMV setpoints), 90 occupied hours of the five zones, 3, 7 and 4 of them outside their own setpoints, a mean
    PMV of pythermalcomfort of 0.75, 0.84 and 0.45, and a mean SET of pythermalcomfort of 27.7, 28.0 and 26.7 °C (that
    of the Pierce model: 27.8, 28.0 and 26.8 °C).
  - Nothing changes for the models whose zones are named block:zone: `indicators.csv` of two days of July of the sample
    model (`--epw Seville_Present.epw --begin 7/15 --end 7/16`, the five cases of `--cases study` in mixed mode) is
    identical byte for byte before the two changes and after them (2213 bytes, SHA-256 `5e481e5f...cec01251`), and so
    are the five models and the five CSV files of the simulations. In those two days, the cooling coils give 157.7
    (`i_pmv`), 168.1 (`i_fixed`), 104.0 (`ii_en16798`), 106.6 (`ii_ashrae55`) and 156.2 kWh (`iii_model`), with 0, 0,
    6.2, 6.8 and 0 ventilation hours.
  - The new test fails with the code of before (the zones looked for by their names in the table only), with that
    error, and the tests of the models named block:zone pass with both.
- The documentation: built as `dist_build_docs.bat` does, without regenerating the pages of the API (`sphinx-apidoc`
  would only swap two modules of `accim.sim.rst` that these changes do not touch): 47 warnings (59 lines in
  `sphinx_warnings.txt`), the same lines as with `5032816` (built in its worktree) but for the paths, none of the
  detailed use. Section 4.9.4 is in the page with its label, and the references to `pmv-hook-setpoints` (1),
  `set-setpoints` (20) and `setpoint-limits` (12) are links with the titles of their sections; no `{ref}` is left as
  text. The folder of the build must be in the drive of the sources: with the sources in D: and the build in C:,
  nbsphinx stops (`ValueError: path is on mount 'C:', start on mount 'D:'`).
- Corrected in the entry below: its two days of the small office of the DOE were its two design days, not 15 and 16
  July (noted there).
- Files: `tests/core/test_comfort_hooks.py`, `accim/data/postprocessing/indoor_adaptation.py`,
  `tools/indoor_adaptation_study.py`, `tests/core/test_people_set_inputs.py`,
  `tests/core/test_indoor_adaptation_study.py`, `docs/source/4_detailed use.md`, `TODO.md`, `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md`, `notes/work-log.md`.
- Verification: the runs above; the six new tests with EnergyPlus alone, 6 passed (3 min 52 s); and the five files
  of the hooks and the study on the working tree at the end, 107 passed (15 min 57 s; the 99 of before, the six with
  EnergyPlus and the two without it).
- Next step: the decisions of the author on what the pilot showed (the occupancy of the model and the limits of the
  ventilation, with the heating of the zones that ventilate measured above); the simulations of the study.

#### [done] The validation study of F3 in mixed mode: the hooks in mixed mode, the hook of the PMV and the case `i_pmv` (branch `v1.2.0`, committed with the entry above)
- Context: in the session of Claude Science on the article with Ruiji Sun, the author decided five cases for the study
  (the PMV setpoints among them), mixed mode in all of them with the ventilation control 2, the midpoint of the
  setpoints as the ventilation setpoint of the cases without a comfort temperature, and a hook for the PMV setpoints,
  with the Fanger thermostats as the alternative (`notes/decisions.md`, 2026-11-24). Claude Science made the changes
  in a copy of the repository and saved the files in the working tree without a commit, as the author asked.
- Changes: `accim/sim/ems/hook_setpoints.py`: in mixed mode, `HookVST_<zone>` and the program `ApplyHookVST_<zone>`
  after SetVST (the midpoint of the setpoints of the hook as the ventilation setpoint, with the ventilation controls 0
  and 2); the programs of full air-conditioning do not change. `accim/sim/comfort_hooks.py`: the hooks no longer raise
  in mixed mode; `fanger_pmv`, `PmvSetpointHook`, `apply_pmv_hook_setpoints`, `pmv_hook_zone_outputs`;
  `SetSetpointHook._index` and the names of its outputs as attributes; `set_of_results` with the index of the hook.
  `tools/indoor_adaptation_study.py`: the case `i_pmv`, five cases in `--cases study`, the arguments of mixed mode
  (`--script-type`, `--hvac-mode`, `--ventilation-control`, `--ventilation-setpoint-offset`,
  `--min-outdoor-temp-offset`, `--max-wind-speed`), the midpoint as the comfort temperature of the fixed setpoints,
  `block_zone_hierarchy` for `Table` (the occupied zones without the pattern block:zone), and the indicators of the
  electricity of the HVAC system, the ventilation hours and the PMV. Section 4.9.4 of the detailed use, and paragraphs
  of 4.1.2, 4.7.6, 4.9.1 and 4.9.2.
- Files: `accim/sim/ems/hook_setpoints.py`, `accim/sim/comfort_hooks.py`, `tools/indoor_adaptation_study.py`,
  `tests/core/test_comfort_hooks.py`, `tests/core/test_indoor_adaptation_study.py`, `docs/source/4_detailed use.md`,
  `notes/decisions.md`, `TODO.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`.
- Verification: in the sandbox of Claude Science (Windows, Python 3.12, pythermalcomfort 4.8.1, EnergyPlus 25.1),
  `tests/core/test_comfort_hooks.py`, `test_sun2026_set.py`, `test_indoor_adaptation_study.py`, `test_missing_hook.py`
  and `test_people_set_inputs.py` have 99 tests: 84 passed (82 with `-k "not in_energyplus and not both_backends and not
  run_period_only and not is_that_of_the_hook"`, and the 2 of `ventilation_setpoint_of_the_heating_setpoint`, which that
  filter also leaves out). The other 15 simulate: they fail there before and after the changes with `PermissionError:
  [WinError 5]` in `multiprocessing.Pipe` (the sandbox denies the named pipes of the processes of `run_simulations`), so
  they were **not run**. Instead, the script ran in series (`--processes 0`) the five cases in mixed mode with the model
  of the building of the study in Seville, 15–21 January and 15–21 July (about 14 minutes each week): the simulations
  end, the ventilation setpoints are the midpoints and the PMV of the hook is that of pythermalcomfort with the outputs
  of each hour (the numbers are in `notes/decisions.md`). That the windows do not open while the coils work nor above
  the cooling setpoint of the hook was checked with the Erl interpreter
  (`test_the_windows_of_mixed_mode_follow_the_setpoints_of_the_hook`), not in these hourly results, in which an hour can
  have timesteps with the windows open and timesteps with the coils on. With the small office of the DOE
  (`RefBldgSmallOfficeNew2004_Chicago.idf` of EnergyPlus 25.1, `--script-type ex_ac`, three cases, two days), the
  simulations end and `Table` takes its occupied zones as one block, but the indicators stop in
  `table_indicators(pythermalcomfort_set='people')`, which does not find the People objects of the zones that `Table`
  names with their block ('BUILDING:CORE_ZN'): **not solved**. (Corrected by the entry above, of the same day: those
  two days were the two design days of the model, 21 January and 21 July, not 15 and 16 July, since the example file
  simulates its sizing periods only; and the indicators are solved there.)
- Next step: the author runs the tests that simulate and reviews the diff before the commit; a test with EnergyPlus of
  the hooks in mixed mode; the indicators of the models whose zones have not the pattern block:zone, as the small office
  of the DOE; the decisions of the author on what the pilot showed (the entry of block F of `TODO.md`).

### 2026-11-22
#### [done] The validation study of F3 narrowed: the case `iii_model` and `--cases study` (branch `v1.2.0`)
- Context: on 2026-11-19, in the session of Claude Science on the article with Ruiji Sun, the author decided to narrow
  the study to what Sun, Brager & Schiavon (2026) specify (`notes/decisions.md`): one case of the causal SET model with
  the inputs of the occupants of the model, no fans, no clothing by season, the limiter of the drift left aside, and no
  minimum heating setpoint by default. Claude Science changed `tools/indoor_adaptation_study.py` (`--heating-minimum`
  none by default) and wrote that entry, without committing them, and left the rest for the repository.
- Changes: `tools/indoor_adaptation_study.py`: the case `iii_model` (comfort standard 24 with the clothing insulation,
  the activity and the air speed of the People objects of the model); `STUDY_CASES` and `--cases study`, the default
  (`i_fixed`, `ii_en16798`, `ii_ashrae55` and `iii_model`), with `--cases all` still running all the cases (the others
  as sensitivities) and `--list` marking those of the study; its docstring. `TODO.md`: the block F narrowed (5 cases
  for each weather file, the climates, the energy relative to the causal SET model), F2 to P3 (the study no longer needs
  it), the message to Ruiji Sun without cases (iv) and (v) and with the climates. Section 4.7.6 of the detailed use.
- Files: `tools/indoor_adaptation_study.py`, `tests/core/test_indoor_adaptation_study.py` (new), `TODO.md`,
  `docs/source/4_detailed use.md`, `notes/decisions.md`, `CHANGELOG.md`.
- Verification: the four cases of the study, two days of July of the sample model in Seville (the default `--cases`):
  `iii_model` ran with the hook and the schedules of the model (cooling coils 117.9 kWh, between the 153.5 of the fixed
  setpoints and the 86.2 and 91.5 of the adaptive ones; 93.8 % of the occupied hours within the causal band);
  `tests/core/test_indoor_adaptation_study.py` (2, without simulations); the docs build.
- Next step: the simulations of the study (a year of each case in Seville, Singapore and Shanghai or Ningbo), once
  the author has the answers of Ruiji Sun and the weather files.

### 2026-11-19
#### [done] Full air-conditioning closes the windows on the design days (branch `v1.2.0`)
- Context: the P1 entry of `TODO.md` (found on 2026-11-18): in `vrf_ac` the windows of the model kept its own control
  on the design days, and those of the sample model open on its winter design day (its venting setpoint schedule
  `20001` is 0 °C on the winter design days), so its VRF systems were sized for the outdoor air at −4 °C through them,
  about 100 times too big. Decided by the delegation of the author on 2026-11-19 (option (a), `notes/decisions.md`);
  a workflow of four agents mapped mixed mode, the code path of full air-conditioning, the tests and the golden master,
  and the semantics of EnergyPlus 25.1 (about 40 short runs) before the implementation.
- Changes: `accim/sim/ems/design_days.py` (new): `close_windows_on_design_days()` adds the sensor `DesignDay` (and the
  schedule `ACCIS Design Days`), an actuator of each window of mixed mode (`<window>_DesignDayVOF`, the venting opening
  factor of the AirflowNetwork windows; otherwise `<instance>_DesignDayFlow`, the flow rate of each instance of the
  natural ventilation objects), the program `CloseWindowsOnDesignDays` (0 on the design days, Null otherwise) and its
  calling manager at `BeginTimestepBeforePredictor`; `design_day_actuators()` leaves out, with a warning, the windows
  with an occupant ventilation control and those that the EMS of the model actuates. Called by `add_accis_objects()` in
  full air-conditioning and by `accim.sim.apmv.add_vrf_system()`. `accim/sim/windows.py`: `ventilation_instances()`
  (the instances of the ventilation objects with the names that EnergyPlus gives them) and
  `occupant_controlled_surfaces()`. Docs: sections 4.1 and 4.1.3 (new), 4.8, the parametric module, the notebooks WF1
  and WF4, the API page; the golden master (10 configurations written again: `b01`, `b04`, `b06`, `b18` to `b20`,
  `s03`, `s05`, `s07`, `s08`, after checking that no line changed and that only these objects were added).
- The measurements made with the oversized systems, taken again (two workflows: one for the tests, one for the docs,
  each with a skeptic; 51 statements confirmed by an inventory of 84 candidates):
  - The tests (16 that failed in the full suite): the measured values re-measured with the same procedure and
    tolerance (`A8_MEASURED` of the drift limiter, `MEASURED` and `MEASURED_WITHOUT_THE_ACTIVITY_TERM` of the Pierce
    SET, `MEASURED` and the share of the inverted air temperatures below 10 °C of comfort standard 24, the rows of the
    results against the hook); the premises that no longer held, kept with another scenario (check 1, C2 and the
    long-term reducers: VRF outdoor units of 1.5 kW, so that they do not hold the setpoints; method C of the PPD and
    the values by season of the PMV: the windows of the model NoVent); the comparisons of the hooks with the outputs
    (ATHB, SET and the SET of the results), made exact again with copies of the sensors. The skeptic found one check
    dropped instead of re-measured (the mean SET of the rows against the hook, now +0.0125 and +0.0058 K), pinned again.
  - The root cause of the failures of the hooks, no defect: *Zone Air Relative Humidity* is a variable of the system
    timesteps, whose sensor reads the last one of the previous timestep, while the output of the timestep is their
    mean; with the right-sized systems, EnergyPlus shortens 365 of the 1008 timesteps of a week of July with the
    setpoints of the ATHB (while the windows of the model open and close), and with those of comfort standard 24 the
    two differ in 392 of 1007 timesteps, by up to 10.6 points (a P3 entry of `TODO.md`).
  - The docs (section 4.1.1, the PTACs 99.8 to 99.9 % in a year; 4.2.6, the seasonal range; 4.2.7, the drift limiter
    in January, April and July; 4.6.1, check 1; 4.7.6, the SET of the rows; 4.9.1 to 4.9.3, the ATHB, the table of
    E-F1 and comfort standard 24 with its fallback), the docstrings (`drift_limiter`, `set_feedback`, `comfort_hooks`,
    `indoor_adaptation`, the study script), `CHANGELOG.md`, `TODO.md` (blocks F and F2) and the draft of the issue of
    the Pierce SET for EnergyPlus.
- Verification: the sizing of the sample model (`vrf_ac`, INT EN16798 II, comfort mode 3, Seville, EnergyPlus 25.1):
  design heating loads 302.5 and 356.9 kW → 1.51 and 1.73 kW (as with the schedule `20001` at 24 °C on the winter
  design day), cooling 3.23 and 4.21 → 3.36 and 4.34 kW, indoor units 62.3 and 73.5 → 0.63 and 0.81 m³/s, fans 8.9 and
  10.5 kW → 90 and 116 W; in a week of January, cooling coils 1401 and 1666 → 46 and 87 kWh, zones 22.6–26.6 → 19.3–25.1
  °C, the windows of the model open 39 and 45 h; the backend of the API gives the same sizing, digit by digit. The
  names of the instances of the ventilation objects checked against the EDD of EnergyPlus 25.1 (a zone of two spaces,
  ZoneList, SpaceList, space) and 9.6 (ZoneList); a wrong name stops EnergyPlus. `tests/core/test_design_day_windows.py`
  (16 tests, two with EnergyPlus); the full suite (2261 passed, 4 skipped); the docs build with the warnings of the baseline.
- Review (two independent reviewers, after the measurements): the reviewer of the code found five defects, each shown
  with EnergyPlus and fixed with a test: an actuator of accim released on the other days the windows that a Python
  plugin of the model opens (now a model with Python plugins or actuators of external interfaces gets no program, with
  a warning); the names of windows that begin with a digit stopped EnergyPlus (now `Win_` or `Vent_` before them); a
  global variable or a sensor of the model named `DesignDay` stopped EnergyPlus or was taken for the sensor of the
  design days (now `DesignDay_2`...); a ZoneList named like a zone was taken for it (EnergyPlus takes the zone; the
  order of mixed mode, `windows._members()`, is kept: a rare case); and with `ex_ac` the zones with thermostats without
  occupants kept their windows open while EnergyPlus sized their systems (now closed too). The reviewer of the figures
  found three entries of `CHANGELOG.md` and some texts with the values of the oversized systems, and the fallback test
  of comfort standard 24 within 0.004 K of its bound (its measured means pinned, within 0.01 K); all fixed. The model
  with electric radiators, measured again for a year: no change (its windows are closed on its winter design day by
  their availability schedule, so its sizing was right), so its 27 to 32 % of section 4.1.1 stands.
- Findings for the author: the windows of the sample model keep its venting control (above 24 °C) in full
  air-conditioning, so they are open in most of the hours in which its right-sized VRF systems heat, also in January;
  the sample model stays a test model.
- Files: `accim/sim/ems/design_days.py`, `accim/sim/windows.py`, `accim/sim/build.py`, `accim/sim/apmv.py`,
  `accim/sim/ems/objects.py`, `accim/sim/hvac/schedules.py`, `accim/sim/accis.py`, the docstrings above, 11 test files,
  `tests/core/golden_master/`, the docs, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`.

#### [done] The standard outputs of mixed mode, decided by delegation of the author (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` left to the author whether the standard outputs of mixed mode get the outdoor air
  temperature and the wind speed of the zones (and, with `ex_mm`, the load to the setpoints) that the EMS programs of
  the windows read, with which check 2 of `verify_accim_simulation` is exact.
- Changes: they do not (`notes/decisions.md`, 2026-11-19): `output_type='detailed'` adds them, and the note of section
  4.6 of the detailed use says so; the entry of `TODO.md` is closed. No change of code.
- Files: `notes/decisions.md`, `TODO.md`, `notes/work-log.md`.

#### [done] The resume of `run_optimisation` checks the problem (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md`, found by the review of C2 on 2026-11-18 (its root cause predates C2): the
  signature of the checkpoints of `run_optimisation` had not the problem, so a resume with other objectives,
  constraints, bounds, parameters or add_outputs reused the cases computed with the old ones.
- Changes: `_problem_signature` and `_reader_signature` (`accim/parametric_and_optimisation/main.py`): the payload of
  the signature gets `problem`, with the names of the inputs and the name, minimum, maximum and options of the
  descriptors of the parameters, what each reader of the objectives, constraints and add_outputs reads (its name, key,
  variable and frequency, and the zone, output, period and level of `WorstPeriodDeviation`) and the module and name of
  its reducer, the directions and the bounds; only plain values, so that a problem gives the same signature in every
  run. A resume with another problem starts from scratch with the warning of the signature.
- Files: `accim/parametric_and_optimisation/main.py`,
  `tests/parametric_and_optimisation/test_optimisation_checkpoint_resume.py`, `CHANGELOG.md` (Fixed), `TODO.md`.
- Verification: `test_optimisation_resume_starts_from_scratch_with_another_problem` (the same problem resumes, another
  bound of a constraint starts from scratch with the warning) and `test_the_signature_of_a_problem_of_besos` (a problem
  of besos with a parameter, a meter and a `WorstPeriodDeviation`: the same signature twice, another one with another
  level, bound or range); `_build_resume_signature` of the tests follows the new payload; the tests of
  `tests/parametric_and_optimisation`.

#### [done] The four questions of 2026-11-18, decided by delegation of the author (branch `v1.2.0`)
- Context: the author delegated the decisions on the open questions to Claude Code ("Toma las decisiones que consideres
  mejores y continua trabajando").
- Changes: option (a) of each question (`notes/decisions.md`, 2026-11-19, with their context; `notes/questions.md`
  has no open question): the windows of full air-conditioning closed on the design days (the P1 entry of `TODO.md`,
  now in progress); check 2 kept exact, with a note in section 4.6 of the detailed use, and its entry of `TODO.md`
  closed; the static setpoints of IND IMAC unchanged; `AddAccis` without comfort standard 24 until the validation
  study of F3 needs it. The provisional decisions of 2026-11-18 (the fallback of the EMS of comfort standard 24 and
  C2) accepted.
- Files: `notes/decisions.md`, `notes/questions.md`, `TODO.md`, `docs/source/4_detailed use.md`.
- Verification: the docs build with the warnings of the baseline.
- Next step: the resume of `run_optimisation` with the problem in its signature, and the windows of full
  air-conditioning on the design days.

### 2026-11-18
#### [done] The fallback of the EMS of comfort standard 24 after its review (branch `v1.2.0`)
- Context: a review of the commit of the fallback (02a4b41) by a workflow of four reviewers, with a skeptic for each
  finding, in the autonomous session of 2026-11-18, found three defects.
- Changes:
  - In the timesteps in which a hook of the SET gives a zone no setpoints (without the values of its sensors, or with
    an activity level of 0), the flag `HookSetpoints_<zone>` stayed 0, and the feedback gave the setpoints and its
    outputs, so the model with the fallback and the hook did not give the results of the model without the fallback
    in them. `SetSetpointHook._not_given` now sets the flag to −1 (`ApplyHookSetpoints_<zone>` applies the setpoints
    only with 1 and sets it back to 0, and the feedback runs only with 0), and the feedback also skips the timesteps
    with an activity level of 0 or less itself (`SET_Act_<zone>`, as the hook; finding A5), with the EMS backend.
  - The docstrings of `run_ep`, `_check_setpoint_hooks`, `run_simulation` (`before_programs`),
    `warn_without_setpoint_hook` and of `accim.sim.ems.hook_setpoints`, and the section of the ATHB of the detailed use,
    still said that every model with `ApplyHookSetpoints_<zone>` needs the hook; the message of the missing hook now
    points to `ems_fallback=True` too.
  - The measurement of the fallback was made with a model of category III without the minimum heating setpoint of
    Block1:Zone1, not that of the measurement of the hook of section 4.9.3, whose figures it compared: measured again
    with that model (EnergyPlus 25.1, a week of July and one of January): cooling setpoints +0.00 and +0.02 K on
    average in July (0.26 and 0.27 K in absolute value, 0.61 K at the 95th percentile), heating setpoints +0.41 and
    +0.42 K; −0.88 and −0.87 K and, in Block1:Zone2, +2.2 K in January (Block1:Zone1 at its minimum); operative
    temperatures 0.29 and 0.23 K below those of the hook in July (3.5 and 3.6 K at most in the first timesteps, 0.49
    and 0.55 K after the first day) and 0.05 and 0.07 K below in January; the occupied hours within the band 33.5 and
    35.5 h against 27.8 and 34.3 h in July, and 60 and 53.5 h against 60 and 56.0 h in January (the figures of the hook
    of section 4.9.3).
- Files: `accim/sim/comfort_hooks.py`, `accim/sim/ems/set_feedback.py`, `accim/sim/ems/hook_setpoints.py`,
  `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`, `tests/core/test_sun2026_set.py`,
  `docs/source/4_detailed use.md` (4.9.3 and the ATHB), `CHANGELOG.md`, `notes/decisions.md`.
- Verification: `test_the_fallback_of_the_ems_does_nothing_where_a_hook_ran` (the programs SetSETFeedback_<zone> and
  ApplyHookSetpoints_<zone> in the Erl interpreter: the flag 0 with the SET, −1, and an activity level of 0) and
  `test_the_hooks_of_the_set_mark_the_zones_without_setpoints`; the tests of the hooks, of comfort standard 24 and of
  the missing hook (92 passed, with EnergyPlus); the full suite of `tests/core` and `tests/parametric_and_optimisation`
  (2237 passed, 4 skipped).

#### [done] The VRF heating of the sample model with warm zones: its windows open on the winter design day (branch `v1.2.0`)
- Context: noted on 2026-11-18 with the range of the setpoints of comfort standard 24 (the heating coils of the sample
  model worked in a few timesteps with the zones above 22 °C in January), investigated in the autonomous session of
  the same day. It happens without the hook too.
- Findings (EnergyPlus 25.1, the output IDF of `AddAccis` of the sample model with `vrf_ac`, INT EN16798 category II,
  comfort mode 3, Seville, 8 to 14 January): the AirflowNetwork windows of the model keep its own venting control in
  `vrf_ac` (Temperature, the schedule `20001`: 24 °C on weekdays, weekends and summer design days, 0 °C on the winter
  design days), so they are open in the sizing of the winter design day (−4 °C): design heating loads of 302.5 and
  356.9 kW (cooling 3.2 and 4.2 kW), VRF indoor units of 62.3 and 73.5 m³/s, coils and outdoor units of 1.03 and 1.22
  MW, and constant fans (`On 24/7`) of 8.9 and 10.5 kW. Their heat keeps the zones at 22.6 to 26.6 °C in that week
  (24.1 °C on average), with the cooling coils on in 1007 of its 1008 timesteps (VRF heat pumps in cooling mode in
  January nights; 1401 and 1666 kWh) and 1495 and 1763 kWh of the fans; the heating (1.4 and 7.1 kWh, in 1 and 5
  timesteps) is that of the timesteps in which the windows open (zone air at 24 °C; an opening factor of 0.26 to 0.41
  after 0), whose predicted loads jump (+43 to +87 kW to the cooling setpoint). With the schedule at 24 °C on the winter
  design days too: 1.5 and 1.7 kW, 0.61 and 0.79 m³/s, fans of 87 and 113 W, and in that week the zones at 17.3 to
  25.1 °C, 45 and 69 kWh of cooling, 15 and 19 kWh of the fans and 6.8 and 7.4 kWh of heating (still with some
  timesteps above 22 °C, those in which the windows open). In mixed mode (`vrf_mm`, a year) the EMS closes the windows
  on the design days, and the sizing is that of the setpoints (1.5 and 1.7 kW, 0.63 and 0.81 m³/s, 90 and 116 W).
- Changes: none in the code: a P1 entry of `TODO.md` and a question for the author in `notes/questions.md` (what
  `vrf_ac` does with the windows of the model on the design days), since the comparisons between cases of the sample
  model hold but their absolute values do not (the measurements of comfort standard 24 and the try-runs of F3).
- Verification: the scripts of the session (`vrf_heating.py` and the analyses of its outputs, with the EIO file of
  each run), the model as it is and with the schedule `20001` changed.

#### [done] Check 2 with the HVAC system on in a part of the previous timestep: a year without the case (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` (found with task B2): a window that the EMS opens after a timestep in which a coil
  worked in a part of it would be a false mismatch of check 2; no EnergyPlus case had been found in four weeks.
- Findings (EnergyPlus 25.1, a year of the sample model in mixed mode, `vrf_mm`, HVACmode 2, VentCtrl 0, INT EN16798
  category II, comfort mode 3, Seville, the detailed outputs at timestep frequency): no mismatch of check 2 (1146
  timesteps of check 1, which are not mismatches); the windows of the two zones were open in 2401 and 3193 timesteps
  and opened 1841 and 2138 times, never in a timestep after one with the coils of their zone on (12902 and 11643 such
  timesteps).
- Changes: none in the code. The definition of done of the entry (both states accepted where the coils worked) would
  make check 2 accept a window open after a timestep with the coils on all of it, which it reports now and one of its
  tests checks, so the entry is blocked on the question of 2026-11-18 for the author (`notes/questions.md`;
  recommendation: keep check 2 as it is and close the entry).
- Verification: the script of the session (`check2_year.py` and its analysis).

#### [done] The static setpoints of IND IMAC checked in the National Building Code of India 2016 (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` (the line 0.078·T + 23.25 of comfort modes 0 and 1 of comfort standards 7 to 10,
  not verified in the codes on 2026-11-12, `notes/decisions.md`). The code is in the library of the author since
  2026-11-09 (`Bureau of Indian Standards_2016_National Building Code of India Volume 2.pdf`), which the search of
  2026-11-12 did not find.
- Findings: Part 8, Section 3 (Air Conditioning, Heating and Mechanical Ventilation), 6.2 (Design of Indoor
  Conditions as per Adaptive Thermal Comfort Model), c) the air-conditioned buildings, 1) the approach of the air
  temperature: the neutral operative temperature 0.078·Tout + 23.25, with Tout the 30-day outdoor running mean air
  temperature, and ±1.5 °C for 90 % of acceptability; the code gives no range of 85 % or 80 %, says that its equations
  are not applicable with outdoor running means below 15 °C, and also has an approach of the SET (0.014·Tout + 24.53,
  ±1.0 °C). The line is equation 3 of Dhaka & Mathur (2017), Building and Environment 112, 296-307,
  doi:10.1016/j.buildenv.2016.11.035 (air-conditioned buildings of the composite climate of India; outdoor
  temperatures of 25 to 44 °C, R² = 0.03), whose text gives 1.47 and 2.72 K as the half-widths of the 90 % and 80 %
  acceptability limits, although its Table 7 gives bands of those widths (±0.73 and ±1.36 K; the review of
  2026-11-18 found the contradiction). So the ±1.5 K of category 90 is that of the code, the ±2.72 K of category 80
  that of the text of the paper, and the ±2.11 K of category 85 (comfort standards 7 and 8) the mean of both
  (inferred: neither gives 85 %); comfort mode 1 of comfort standard 11 (IND Dhaka) takes the line too out of its
  applicability limits; accim reads PMOT, the 30-day running mean of EnergyPlus, as the code says. The setpoints of
  accim do not change.
- Changes: section 4.2 of the detailed use (the static setpoints of IND IMAC, with both references, and the paragraph
  of IND IMAC R, which called the line unchecked, pointing to them), a comment in `accim/sim/ems/setpoint_lines.py`,
  the entry of `CHANGELOG.md` of comfort standards 9 and 10 (Fixed); the entry of `TODO.md` removed;
  `notes/decisions.md`, and a question in `notes/questions.md` (the range of 85 % and the running means below 15 °C).
  The review of 2026-11-18 (a workflow, before the commit) found the paragraph and the entry that still called the
  line unchecked, the contradiction of the paper and the scope (category 85 of 7 and 8 only; comfort standard 11).
- Verification: the text of the code and of the paper, read on 2026-11-18 (pages 333 and 334 of the PDF of the code,
  9 and 10 of the paper). The docs build with the warnings of the baseline.

#### [done] C2: the deviations of Table E.1 of the worst week, month or year as a constraint (branch `v1.2.0`)
- Context: the P2 entry C2 of `TODO.md` (proposal C2 of v03): `deviation_constraint_bound` gave the bound of the
  yearly criterion only; the weekly and monthly criteria compare the hours outside the range of each week or month
  with its occupied hours, which a reducer of besos does not get together, so they were checked after the
  simulations. Done in the autonomous session of 2026-11-18, with the provisional decision of the same day
  (`notes/decisions.md`).
- Changes:
  - `accim.parametric_and_optimisation.objectives.WorstPeriodDeviation(zone, output, period, level, name)`, a
    `VariableReader` of besos for the constraints of `set_problem`: besos calls each constraint with all the results of
    the evaluation, so it reads the hours outside the range (`Hours Above Upper Limit_<zone>` or `Hours Below Lower
    Limit_<zone>`, `report_long_term_discomfort=True`) and the occupied hours (`Occupied Hours_<zone>`, those of the
    zones of the long-term discomfort added up for the building) of the evaluation itself, at daily (weekly), monthly
    or run period frequency, and returns the largest excess over the deviation of the occupied hours of each calendar
    week (from Monday to Sunday, with *Site Day Type Index*), calendar month or run period; bound `'<=0'`. `setup`
    adds those outputs to the model of the evaluator and reads its sizing periods and its run period (one
    `RunPeriod`; `ValueError` otherwise): the rows of the run period are those after the rows of the sizing periods
    (EnergyPlus simulates them first), with or without the days 29 February of a leap year (`_leap_days` and `_dates`
    of `accim.sim.results_size`), and other rows raise a `ValueError`. Measured before writing it (EnergyPlus 25.1,
    the sample model, 20 June to 10 August): 52 daily rows, 3 monthly and 1 of the run period, with 4 more of each
    before them with the 4 design days simulated; *Site Day Type Index* is 1 for Sunday to 7 for Saturday (5 on
    Thursday 20 June 2002), and 9 and 10 on the summer and winter design days.
  - `set_evaluator` of the parametric module (`_problem_for_evaluator`, `_readers_with_model_state`): each evaluator
    gets a copy of the problem with its own copies of these readers, which it sets up with its model (also those of
    the `add_outputs`, which besos does not set up); `_serialize_output_readers` (`run_parametric_simulation`) raises
    a `ValueError` with them, since its workers rebuild the readers as plain ones.
  - The review of 2026-11-18 (a workflow of four reviewers and a skeptic for each finding) found, before the commit:
    the weekly reader took the last rows of the outputs as those of the run period, counting 29 February of a leap
    year, which EnergyPlus skips with the weather files without it (a `ValueError`, or a design day taken as the first
    day of the run period, reproduced with EnergyPlus); an `add_output` was never set up; the parametric worker
    rebuilt the reader as a plain one (the sum of the daily values); one reader kept the state of the last model of
    an optimisation of several; and `period_deviations` dropped the rows without a period. All fixed, with tests.
  - `accim.data.postprocessing.long_term_discomfort.period_deviations(hours_outside, occupied_hours, periods, period,
    level)` (the deviation of each period of some rows, with `deviation_limit` and `deviation_check`) and
    `calendar_weeks(day_types)` (the calendar weeks of some consecutive days from their day types; the holidays and
    special days take the place of their day of the week).
- Files: `accim/parametric_and_optimisation/objectives.py`, `accim/parametric_and_optimisation/main.py`
  (`set_evaluator`, `_serialize_output_readers`), `accim/sim/results_size.py`,
  `accim/data/postprocessing/long_term_discomfort.py`, `tests/parametric_and_optimisation/test_objectives.py`,
  `tests/core/test_long_term_discomfort.py`, `docs/source/parametric_and_optimisation.rst` (step 5),
  `docs/source/4_detailed use.md` (4.7.4), `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`.
- Verification: the tests of the calendar weeks (against `datetime.isocalendar`) and of `period_deviations` (against
  `deviation_check`, period by period); the reader with results of besos (the design days left out, the weeks, the
  months, the run period, the levels, its arguments, the results without its outputs or with fewer rows or NaN, and a
  copy by pickle, for the processes of an optimisation in parallel), its `setup` with the sample model (without the
  long-term discomfort, an unknown zone, the zone in another case, two run periods or none); and an evaluation of
  besos with EnergyPlus 25.1 (`EvaluatorEP` with nine of them as constraints, 20 June to 10 August with the four
  design days): each constraint is the largest excess of the weeks (ISO weeks 25 to 32 of the dates), months or run
  period of the hourly outputs of the evaluation, and is 0 or less exactly when `deviation_check` holds in all of
  them; a run period of 2004 over 29 February with the design days (23 February to 7 March: EnergyPlus simulates 13
  days, and the weeks and months of the reader are those of the hourly outputs of the days simulated); two of them as
  the constraints of `OptimisationSimulation.run_optimisation` and one as an `add_output` (NSGAII, two evaluations of
  two weeks of July: finite values in their columns, the `add_output` equal to the constraint of the same week, the
  copies of the evaluator set up and those of the problem not), and the copies of `_problem_for_evaluator`. The full
  suite of `tests/core` and `tests/parametric_and_optimisation`.
- Next step: none (the author may confirm the provisional decision).

#### [done] Comfort standard 24 with the EMS backend: the fallback of the EMS (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` of task F1 (way (a) of proposal A6 of v03): comfort standard 24 is a hook of the
  backend of the Python API, and without it the model had the setpoints of the comfort standard of its zones, so
  `run_ep` refused it with the EMS backend. Done in the autonomous session of 2026-11-18, with the provisional
  decision of the same day (`notes/decisions.md`).
- Changes:
  - `accim.sim.ems.set_feedback` (new): the program `SetSETFeedback_<zone>` and the sensor `SET_Pierce_<zone>` of the
    SET of the Pierce model of the People object of each zone; `RunACCIS_<zone>` runs it right after `SetAST`, before
    `ApplyHookSetpoints_<zone>`. Where no hook has given the setpoints of the timestep (`HookSetpoints_<zone>` is 0),
    it estimates each setpoint as the operative temperature whose SET would be the setpoint of the SET if the SET grew
    by `Slope` K per K of operative temperature (1.0), from the SET and the operative temperature of the previous
    timestep, moves the setpoint a fraction `Relaxation` (0.5) of the way to its estimate, within `temperature_range`,
    and sets the outputs of the hook (`SET_<zone>`, `TSV_causal_<zone>`, `HoursInCausalBand_<zone>`,
    `SETsaturated_<zone>`) from the SET of EnergyPlus. `feedback_zones`, `feedback_zones_of_file` and
    `zones_needing_a_hook`.
  - `apply_sun2026_setpoints(..., ems_fallback=False, ems_relaxation=None, ems_slope=None)`: the feedback, with
    `tr_mode='zone'` and without `air_speed_heating` (`ValueError` otherwise, and with `ems_relaxation` or
    `ems_slope` without `ems_fallback`), checked before the model changes.
  - `run_ep` (`_check_setpoint_hooks`) and the backend of the API (`warn_without_setpoint_hook`) take the zones with
    the feedback as zones that do not need the hook: no `ValueError` and no `MissingHookWarning` for them.
  - The message of `hook_comfort_standard_error` (`AddAccis`, `modify_accis`, the EMS code and `compute_setpoints`
    with comfort standard 24) points to `ems_fallback=True`.
  - Measured on 2026-11-18 before choosing the design: with pythermalcomfort, the growth s of the SET per K of
    operative temperature (30 to 90 % of relative humidity, 0.1 to 1.2 m/s, 1.0 to 1.2 met, 0.5 to 1.0 clo, 16 to
    32 °C and mean radiant temperatures 0 to 4 K above) is 0.66 to 4.0 K/K, 1.27 in the median: the loop of the
    proposal (a gain of about 0.8 on the setpoint) does not converge above s = 2.5 and drifts while the zone floats,
    and a first version (a gain of 0.5 on the estimate itself) put the setpoint far from the zone at half its distance
    (4.2 K above the heating setpoints of the hook in a week of July). With EnergyPlus 25.1, the sample model in
    Seville (the defaults, every timestep of a week, against the setpoints of the hook without the tolerance; a model
    with category III and without the minimum heating setpoint of Block1:Zone1, not that of section 4.9.3: measured
    again with it in the entry "The fallback of the EMS of comfort standard 24 after its review"): in
    July, cooling setpoints +0.01 to +0.02 K on average (0.26 K in absolute value, 0.62 K at the 95th percentile) and
    heating setpoints +0.40 to +0.42 K; in January, with the zones far from both setpoints, −0.88 and +2.2 K; the
    operative temperatures of the zones 0.21 to 0.22 K below those of the hook in July (2.6 K at most, in the first
    timesteps of the week, and 0.45 and 0.51 K after its first day) and 0.01 to 0.02 K below in January; the occupied
    hours within the band 33.5 and 35.3 h against 28.5 and 34.3 h in July, and 60 and 52 h against 60 and 57.5 h in
    January.
- Files: `accim/sim/ems/set_feedback.py`, `accim/sim/comfort_hooks.py`, `accim/run/run.py`,
  `accim/sim/energyplus_api/runner.py`, `accim/sim/standards.py`, `tests/core/test_sun2026_set.py`,
  `docs/source/4_detailed use.md` (4.9.3), `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`, `notes/questions.md`.
- Verification: `test_the_fallback_of_the_ems_of_comfort_standard_24` (the objects, the order of the programs, the
  lines, the arguments, checked before the model changes) and `test_the_fallback_of_the_ems_of_comfort_standard_24_in_energyplus`
  (EnergyPlus 25.1, 15 to 17 July: `run_ep` with the EMS backend without warnings; the backend of the API without the
  hook gives its results exactly, without the `MissingHookWarning`; with the hook, those of the model without the
  fallback, exactly; the setpoints and the operative temperatures of the last two days near those of the hook; the
  outputs of the hook from the SET of EnergyPlus); the full suite of `tests/core` and `tests/parametric_and_optimisation`.
- Next step: whether `AddAccis` writes comfort standard 24 with the fallback (a question for the author in
  `notes/questions.md`, and an entry of `TODO.md`).

#### [done] accim keeps all the digits of the numbers of the models that it writes (branch `v1.2.0`)
- Context: the question of 2026-11-18 (`notes/questions.md`), answered by the author the same day with option (b):
  `AddAccis` and the parametric module keep all the digits. After the previous entry, the copies of the runners kept the
  text of the IDF, but eppy wrote the output IDFs of `AddAccis` (from the text of each model read again) and the copies
  of the parametric module with the numbers wider than 18 characters with 7 significant digits.
- Changes:
  - `accim.sim.accis.numbers_with_all_digits()`: a context in which eppy writes the numbers with all their digits (its
    `scientificnotation` does nothing); `numbers_as_text(only_wide=True)`: only the numbers that eppy would write as
    other numbers keep their text, and the others are converted, so the code that reads the fields as numbers works as
    before (`_eppy_text`, `_is_wide`, `_convert_but_wide`).
  - `AddAccis`: the text of each model (`idfstr`) and its output IDFs in `numbers_with_all_digits()`, and the model
    read again in `numbers_as_text(only_wide=True)` (the code of each combination reads the run period and the
    timesteps with `int`, and otherwise the EMS programs).
  - The parametric module: its backups in `numbers_with_all_digits()`, its workers read them in
    `numbers_as_text(only_wide=True)`, and besos writes the copies that it simulates in `numbers_with_all_digits()`
    (`besos.eplus_funcs.run_building` patched by `_ensure_run_building_writes_all_digits`, in the workers,
    `_patched_eval_func` and `set_evaluator`); also the test simulations of the outputs.
  - The other files of models that accim writes: the IDFs of the setpoints based on the PMV of the GUI, the functions of
    `accim.utils.editing` with a path and `accim.sim.chile_funcs`, in `numbers_with_all_digits()`; the functions of
    `accim.sim.schedule_files` with a path read the model in `numbers_as_text()` (they change only paths).
  - The input models have such numbers too: the sample model (`2.23467901234568E-07`, `1.85773456790123E-07`) and the
    office models of OpenStudio (`0.00299999999999999`, `0.00319999999999998`, `4.03777256956784e-06`), which the output
    IDFs had as `2.234679e-07`, `1.857735e-07`, `0.003`, `0.0032` and `4.037773e-06`.
  - The golden master written again on purpose: 18 files (the 14 with the curves of the VRF systems and 4 of the office
    models with their HVAC systems), the same number of lines, and only those numbers changed: the four coefficients
    (407 times each) and those of the input models (7 to 388 times each), checked line by line.
  - Tests: `numbers_as_text(only_wide=True)`; the output IDF of `AddAccis` gives the results of the model of
    `add_accis_to_idf` with the same arguments, exactly, and without the two contexts it does not (the coefficients with
    7 digits); the copy that besos simulates in the parametric module keeps the digits, and without the contexts it
    does not. The tests of the parametric module whose controls make besos fail send the files of the failed
    simulations to their temporary folders (fixture `besos_errors`): besos copies them to `BESOS_Errors` in the folder
    where it was imported, which was the repository when pytest ran there (a folder left by the previous commit's tests,
    removed).
  - Section 4.9 of the detailed use; `CHANGELOG.md` (Changed); `notes/decisions.md`; `notes/questions.md` (answered);
    `TODO.md` (the P3 entry closed).
- Files: `accim/sim/accis.py`, `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/patches.py`,
  `accim/gui/tasks.py`, `accim/utils/editing.py`, `accim/sim/chile_funcs.py`, `accim/sim/schedule_files.py`,
  `tests/core/test_numbers_as_text.py`, `tests/parametric_and_optimisation/test_schedule_file_paths.py`,
  `tests/core/golden_master/golden/*.txt.xz` (18), `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`,
  `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 72).
- Verification: the golden master written again with `--update-golden` and compared line by line with that of the
  previous commit (only those numbers change). The affected test files (`test_numbers_as_text.py`,
  `test_golden_master.py`, `test_schedule_files.py`, `test_gui.py`, `test_schedule_file_paths.py`): 190 passed. All the
  test files of `tests/core` and `tests/parametric_and_optimisation` (130 files, in a copy of the working tree): 2223
  passed, 4 skipped, in 45 min. The documentation builds with the 33 warnings of before.
- Next step: the next entry of `TODO.md` that does not need the author.

#### [done] The difference between the EMS and API backends: eppy's copies of the models (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` of 2026-11-12: with the models of `add_accis_to_idf`, the outputs that are not
  those of the EMS differed in their last digits between EnergyPlus with the IDF (the EMS) and the backend of the API
  (up to 5e-10 K and 5e-3 J in two days of July), unlike with the output IDFs of `AddAccis`; three hypotheses on the
  first runs of the programs had been discarded on 2026-11-12. The author asked to take it on 2026-11-18.
- Changes:
  - Measured with EnergyPlus 25.1 and the model of the test of A24 (`Output:SQLite`, all the digits, with the design
    days and the warm-up days reported): the EMS outputs and the values of the actuators were identical at every
    reported timestep, and the sizes of the components too; the first difference was in the cooling coil of the indoor
    unit of Block1:Zone2 at the first timestep of the warm-up of the first design day (an operative temperature of the
    zone of 23.11511456644945 and 23.11511456644859 °C). Each backend gave the same results twice, and the EMS gave the same with
    `energyplus.exe` and with the library of the API in a Python process. The trace of the EMS (EDD, `Verbose`) and the
    calls of the controller matched at every call, but for the 15 calls of the kick-off of the simulation (three per
    environment), in which EnergyPlus runs the Erl programs and not the callbacks; setting the actuators of the API to
    the values of the EMS before the kick-off, or releasing them, did not change any digit of the results of the API.
  - The cause: both backends simulate a copy that eppy writes (`runIDFs` and `model.saveas`), and eppy, which converts
    the numbers to floats when it reads a model, writes those wider than 18 characters with 7 significant digits
    (`'%e'` in `EpBunch.__repr__`): four coefficients of the curves of the indoor units of the VRF systems,
    `VRFTUCoolCapFT` and `VRFTUHeatCapFT` (`-0.000010819418650677` became `-1.081942e-05`). An eppy copy simulated
    with the EMS gave the results of the API, all the 513 216 values, and so did `run_ep(backend='ems')`. The output
    IDFs of `AddAccis` were not affected: `AddAccis` writes them from the text of each model read again by eppy, so they
    already have the coefficients with 7 digits.
  - EnergyPlus 9.4, 9.6, 25.1 and 25.2 read the numbers wider than 18 characters (against the comment of eppy), but not
    always as the nearest float: 11 of 31 numbers as Python writes them were one bit away, and
    `1.7976931348623157e+308` infinite. So `accim.sim.accis.numbers_as_text()` keeps the text of the numbers of the
    file (eppy's `convertallfields` does nothing in it), instead of writing them back with all their digits; `run_ep`
    (EMS backend) and `run_simulation` (API) read the models of their copies in it. With it, the results of both
    backends and of EnergyPlus with the IDF are identical, digit by digit, also in the warm-up days.
  - The tests of both backends that compared within 1e-6 because of this (the model of A24, and those of the
    setpoints of the PMV, aPMV and ePMV and of Method C, whose differences were put down to the thermal comfort
    thermostats) compare all their outputs exactly. New `tests/core/test_numbers_as_text.py`: the copy has the fields of
    the file; `run_ep` with both backends gives the results of EnergyPlus with the IDF, and without the context they
    differ (within 1e-6).
  - The tests of `run_ep` with the backend of the API (the new one, and that of the `Schedule:File` objects of the
    previous commit) run it in a process of their own: `processes=1`, and a script in a new process for their controls
    (the function of accim replaced there). With `processes=0`, the library of the API stayed in the process of pytest,
    and the first call of numba of pythermalcomfort in a later test (`test_people_set_inputs.py`) stopped that process
    with an access violation: the first full run of the tests of this task crashed after 24 min (the known conflict of
    `accim.sim.energyplus_api.prepare_hooks`; the other tests of the API already ran it out of the process of pytest).
  - Section 4.9 of the detailed use (the paragraph on the identical results, and on the rounding errors that were not)
    and 4.6; `CHANGELOG.md` (Fixed, and two entries that spoke of the rounding); `TODO.md` (the entry closed, and a P3
    entry for the output IDFs of `AddAccis` and the copies of the parametric module); `notes/decisions.md`;
    `notes/questions.md` (whether `AddAccis` keeps all the digits).
- Files: `accim/sim/accis.py`, `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`,
  `tests/core/test_numbers_as_text.py`, `tests/core/test_jpn_aqilah2025.py`, `tests/core/test_pmv_index.py`,
  `tests/core/test_apmv_coefficients.py`, `tests/core/test_epmv.py`, `tests/core/test_ppd_weighted_hours.py`,
  `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`, `notes/questions.md`,
  `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 71).
- Verification: the measurements above, with scripts and EnergyPlus 25.1 (and 9.4, 9.6 and 25.2 for the reading of
  the wide numbers). `tests/core/test_numbers_as_text.py` (3 tests) and the tightened tests of both backends of
  `test_jpn_aqilah2025.py`, `test_pmv_index.py`, `test_apmv_coefficients.py`, `test_epmv.py` and
  `test_ppd_weighted_hours.py` pass, comparing exactly. All the test files of `tests/core` and
  `tests/parametric_and_optimisation` (130 files, in a copy of the working tree): 2220 passed, 4 skipped, in 42 min,
  with the golden master unchanged. The documentation builds with the 33 warnings of before.
- Next step: the answer of the author to the question of 2026-11-18 (`notes/questions.md`).

#### [done] The paths of the `Schedule:File` objects relative to the folder of the model (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` of decision 7 of the review of accim 1.2.0 (task S5 of 2026-11-11): accim gives
  the `Schedule:File` objects of T0 of `'te_ref_nl'` (H2) and of the functions of the clothing insulation (H6) the
  absolute paths of their CSV files, so a model moved to another folder or computer does not find them. The author
  accepted on 2026-11-18 the design proposed at the end of the previous task (`notes/decisions.md`, 2026-11-18).
- Changes:
  - Measured with EnergyPlus 25.1 before the changes, with a model of two days whose `Schedule:File` object had a
    relative path, moved with its CSV file: EnergyPlus run from another current folder found the file next to the
    IDF file, and read instead a file with the same path in the current folder; `run_ep` stopped with
    `Schedule:File="PROBE", File Name: "probe.csv" not found` with both backends, even in the folder of the model
    (eppy simulates the copy `multi_runs/idf_<n>/in.idf` from a temporary current folder; the API backend the copy
    `in.idf` of a temporary folder), and so did the parametric module (besos in `~/.besos_*`, a
    `CalledProcessError`).
  - `accim.sim.schedule_files.relative_schedule_files(idf, folder=None)` and `absolute_schedule_files(idf,
    folders=None)`, for a model of eppy or the path of an IDF file (read with `load_idf`, saved again if a path
    changes): the paths relative to the folder of the model, with `/`, of the files in it or in its subfolders (a
    warning for the others); the absolute paths of the relative ones, looked for in the current folder and then in
    that of the model, or in the folders given (those not found do not change).
  - `run_ep` (each model before eppy copies it), `run_simulation` of the API backend (the current folder and that of
    the IDF), `SimulationBase.__init__` of the parametric module (the models it gets) and
    `identify_variable_key_pattern` give the absolute paths; the IDF files keep the relative ones.
  - Section 4.6.2 (new) of the detailed use; sections 4.2.2 and 4.8 point to it. `CHANGELOG.md` (Added; Fixed; and the
    entry of H2 of Changed, which called the relative path a pending option).
- Files: `accim/sim/schedule_files.py`, `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`,
  `accim/parametric_and_optimisation/main.py`, `accim/utils/outputs.py`, `tests/core/test_schedule_files.py`,
  `tests/parametric_and_optimisation/test_schedule_file_paths.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`,
  `TODO.md`, `notes/decisions.md`, `notes/work-log.md`, `CAMBIOS_CODIGO_v1.2.0.md` (section 70).
- Verification: before the changes, the measurements above, with a script and EnergyPlus 25.1. After them:
  `tests/core/test_schedule_files.py` (the new tests of the two functions, of EnergyPlus run directly from another
  current folder, with a file in a subfolder of the model and with one of the same path in the current folder, and of
  `run_ep` with both backends) and `tests/parametric_and_optimisation/test_schedule_file_paths.py` (the parametric
  module with `'te_ref_nl'` and its CSV file, and `identify_variable_key_pattern`), each test of a runner also with the
  conversion disabled, which gives the error of before: 16 passed. All the test files of `tests/core` and
  `tests/parametric_and_optimisation` (129 files, in a copy of the working tree made before the test of
  `identify_variable_key_pattern` was added): 2216 passed, 4 skipped, in 42 min, with the golden master unchanged.
  The documentation builds with the 33 warnings of before.
- Next step: the next entry of `TODO.md` that does not need the author.

#### [done] The `Schedule:File` objects of accim with EnergyPlus 9.4 and 9.6 and daylight saving time (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` of findings A22 and A26 of the self-audit of 2026-11-11: the IDDs of EnergyPlus
  9.4 and 9.6 have no field Adjust Schedule for Daylight Savings in `Schedule:File`, so EnergyPlus shifts the values
  of the CSV files of accim (T0 of 'te_ref_nl', H2; the clothing insulation of a function, H6) by one hour while the
  daylight saving time is active (read in ScheduleManager.cc of EnergyPlus 9.6.0, documented, not measured).
- Measurement: EnergyPlus 9.4 and 9.6 are installed on the server. With the sample model of 9.6 (its
  `RunPeriodControl:DaylightSavingTime`, from the last Sunday of March to the last Sunday of October), the custom
  model with 'te_ref_nl' and the weather file of Seville, 14 to 16 July: each hourly value of the `Schedule:File` is
  that of the next hour of the CSV file (T0 of the last hour of each day is that of the next day: 27.5, 29.0 and 30.2
  °C instead of 30.0, 27.5 and 29.0 °C); 14 to 16 January, the same hour. With EnergyPlus 25.1 (the field No), the same
  hour in both.
- Changes: `accim/sim/schedule_files.py`: `daylight_saving_period(idf, epw)` gives the daylight saving time of a
  model (its `RunPeriodControl:DaylightSavingTime` object, or, with a RunPeriod that uses that of the weather file,
  Yes by default, the start and end dates of the line 'HOLIDAYS/DAYLIGHT SAVINGS' of the weather file), and
  `write_schedule_file(..., epw=None)` warns when the IDD of the model has not the field and the model has daylight
  saving time; `accim/sim/ems/outdoor_metric.py` (T0 of 'te_ref_nl', with AddAccis and modify_accis) and
  `accim/sim/apmv.py` (a function of the clothing insulation of `set_pmv_input_parameters`) give it the weather file.
  Not the CSV file shifted by one hour in that period: the period depends on the dates of the object (or of the weather
  file) in the year of the run period, and the CSV files are shared by the models with the same values. The module
  docstring, sections 4.2.2 and 4.8 of the detailed use and the entry of H6 of `CHANGELOG.md`; the entry of `TODO.md`
  removed.
- Files: `accim/sim/schedule_files.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/apmv.py`,
  `tests/core/test_schedule_files.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§69), `notes/work-log.md`.
- Verification: unit tests (the warning with a model without the field: its `RunPeriodControl:DaylightSavingTime`,
  the daylight saving period of the weather file with Use Weather File Daylight Saving Period Yes and empty, and none
  without them; `daylight_saving_period` of the sample model of 25.1; `modify_accis` and `set_pmv_input_parameters`
  give the weather file to `write_schedule_file`) and tests with EnergyPlus 9.6 and 25.1 (accim in a new process with
  the IDD of each version: AddAccis warns once with 9.6, whose `Schedule:File` gives each hour of 14 to 16 July the
  value of the next hour, and does not with 25.1, whose values are those of the same hour: the test of H2 in a week of
  daylight saving time). In a snapshot of the working tree, the seven test files of the `Schedule:File` objects, the
  outdoor metric, the inputs of the PMV, the GUI and the versions of EnergyPlus, with the golden master (unchanged):
  329 passed and 1 skipped, which needs EnergyPlus 26.1 (7 min). The documentation builds with the warnings of the
  baseline (33); Python 3.9 compiles the changed files.
- Next step: none for this entry.

#### [done] A4: the metabolic rate and the air speed of the People objects in the hook of the ATHB (branch `v1.2.0`)
- Context: the P2 entry of A4 of `TODO.md` (finding A4-2 of v04): `met` and `air_speed` of `AthbSetpointHook` were
  those of the hook, whatever the activity level and the air velocity of the People objects, which EnergyPlus uses
  for the internal gains and its own comfort outputs; the hooks of the SET read them since F1 (`met=None`...).
- Changes: `accim/sim/comfort_hooks.py`: `AthbSetpointHook` and `apply_athb_setpoints` take `met=None` (the activity
  level schedule of the People object of each zone in each timestep, divided by `MET_ACTIVITY_LEVEL`: the EMS sensor
  `ATHB_Act_<zone>`) and `air_speed=None` (the relative air speed of its air velocity schedule, `ATHB_Vel_<zone>`, with
  the metabolic rate of the zone: the new `relative_air_speed()`, the `v_relative` of `pythermalcomfort.environment`,
  which rounds it to 3 decimals; in pythermalcomfort 4.8.1 that of `pythermalcomfort.utilities` is deprecated);
  `operative_temperatures()` takes `met` and `air_speed`, and `zone_inputs()` gives those of a zone in a timestep; the
  outputs `ATHB_met_<zone>` and `ATHB_clo_<zone>` are those of each zone; in a timestep with an activity level of 0,
  or a sensor of the People object without a value, the hook gives no setpoints to the zone and
  `ATHB_saturated_<zone>` is 0 (the output is summed); it warns once of each zone whose metabolic rate or relative air
  speed is out of the ranges of ISO 7730 (in each simulation). `_people_inputs()` and `_add_people_sensors()` serve
  both hooks (the clothing insulation calculation method is only checked when the hook reads the clothing
  insulation). The module docstring, section 4.9.1 of the detailed use and the entry of the ATHB of `CHANGELOG.md`;
  the entry of `TODO.md` removed.
- Files: `accim/sim/comfort_hooks.py`, `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`,
  `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§68), `notes/work-log.md`.
- Verification: unit tests (the inputs of the People objects with a fake controller: the setpoints, the ATHB_PMV and
  the adapted metabolic rate and clothing of each zone; only the metabolic rate; an activity level of 0 and a sensor
  without a value; the warnings, once for each zone and simulation; the sensors of `apply_athb_setpoints` and its
  errors) and a test with EnergyPlus 25.1 (three days of July of the sample model: 110.7 W/person, 1.057 met, and
  0.137 m/s, a relative air speed of 0.154 m/s: the adapted metabolic rate and clothing of the outputs, and the
  setpoints of the bisection with those inputs, 0.1 K or more on average away from those of the default inputs of the
  hook). In a snapshot of the working tree, the nine test files that use the hooks, with the golden master
  (unchanged): 181 passed and 1 failed, a test that replaced `operative_temperatures` by a function of two arguments
  (the hook gives it the metabolic rate and the air speed of each zone now), whose stub takes them now; then
  `tests/core/test_comfort_hooks.py`, 38 passed (3 min). The documentation builds with the warnings of the baseline
  (33); Python 3.9 compiles the changed files.
- Next step: none for A4-2 (the setpoints of the ATHB in mixed mode and in the model stay in `TODO.md`).

#### [done] B2: check 4 of `verify_accim_simulation` with the conditions 'hvac_off' and 'hvac_on' (branch `v1.2.0`)
- Context: the P2 entry of B2 of `TODO.md`: `compute_setpoints` could not evaluate the conditions 'hvac_off' and
  'hvac_on' of the regimes of the custom model (they depend on the HVAC system of the simulation in the previous
  timestep), so check 4 did not check the zones whose regimes had them.
- Changes: `accim/sim/preview.py`: `compute_setpoints(..., hvac_off=...)`, whether the HVAC system of the zone was
  off in the timestep before each timestep of the run period (NoH_NoC_reqs; the timesteps after the last value take
  it as on); the Erl interpreter sets the sensors of the coils and of the load from it, and the program of the regimes
  evaluates the conditions as the EMS (`script_type` 'vrf_mm' by default; a `ValueError` without `hvac_off` with
  those conditions, with `hvac_off` without them, and with more values than timesteps). `accim/utils/verification.py`:
  check 4 checks those zones with the outputs at timestep frequency (with hourly outputs, not checked, since their
  regime can change from one timestep to the next): the HVAC system off where the outputs that the EMS sensors of the
  program of the regimes read (`<zone>_CoolCoil` and `<zone>_HeatCoil`, or `<zone>_LoadToSetpoint`) are 0 in the
  previous timestep, and elsewhere, in the first timestep and without those outputs, as the regime reported
  (`_states_of_regimes`: the first condition of the HVAC system that the chain evaluates); the summary says which.
  Docstrings, sections 4.2.4, 4.3.1 and 4.6.1 of the detailed use, the entry of the regimes of `CHANGELOG.md`; the
  entry of `TODO.md` replaced by one for check 2.
- Finding: the first version took the HVAC system as on wherever the outputs of the coils of the previous timestep
  were not 0, and found 2 mismatches in each zone of the sample model in mixed mode (3 June at 06:30 and 07:10): the
  heating coil had given 119 W on average in the timestep before, and the EMS chose the regime of the HVAC system off.
  The sensors read the values of the last system timestep, which EnergyPlus makes shorter than the timestep of the
  zone when the HVAC system needs it, so the outputs of a timestep only tell that the HVAC system was off when they are
  0. Check 2 (the windows) takes them as exact: a false mismatch is possible there (none found), a new entry of
  `TODO.md`.
- Files: `accim/sim/preview.py`, `accim/utils/verification.py`, `tests/core/test_custom_regimes.py`,
  `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§67), `notes/work-log.md`.
- Verification: unit tests (`compute_setpoints` with `hvac_off`: the regime of each timestep with 'hvac_off' and
  'hvac_on', with 'vrf_mm', 'ex_mm' and by default, the setpoints of each regime, the hourly means and the errors; the
  state of the HVAC system from the regimes reported) and tests with EnergyPlus 25.1 (mixed mode, 3 to 5 June, the
  regimes 'hvac_off', PMOT above 19.9 °C and the others: with the outputs of the coils, without them, and hourly; all
  the regimes and setpoints of check 4 without mismatches in the 432 timesteps, and with 'hvac_on' in the place of
  'hvac_off' in the model after the simulation, more than 100 mismatches of the regime in each zone). In a snapshot
  of the working tree, the fifteen test files that use the preview or the verification, with the golden master
  (unchanged): 506 passed (20 min). The documentation builds with the warnings of the baseline (33); Python 3.9
  compiles the changed files.
- Next step: the entry of check 2 of `TODO.md`.

#### [done] E1: the running means of EnergyPlus with the weather files of 366 days (branch `v1.2.0`)
- Context: the entry of E1 of `TODO.md` left on 2026-11-17: `accim.sim.preview` needed a weather file of 365 days,
  and the code of EnergyPlus 25.1 (`ThermalComfort.cc`) reads the days before the run period from the weather file
  by lines, counting 366 days only when the year of the run period is a leap year.
- Measurement (EnergyPlus 25.1, the sample model with INT EN16798 and INT ASHRAE 55, and the weather file of Seville
  with 29 February made from 28 February plus 10 K): (1) with LeapYear Observed `Yes` in the header of the weather
  file, whatever its number of days (366 or 365) and the year of the run period (2023, 2024 or none), EnergyPlus stops
  before the simulation with the severe error "GetNextEnvironment: AdaptiveComfort Reporting does not work correctly
  with leap years in weather files" (with 366 days and a run period in 2024, also "... with weather files that do not
  contain 365 days"): a model with the adaptive comfort models of the People objects, which the ACCIS reads, cannot
  be simulated with such a file. (2) With 366 days and `No`, it simulates a year of 365 days in 2023 and in 2024 (no
  row of 29 February, and the outdoor temperatures of the file of 365 days), and reads the days before the run period
  by their position in the file, counting 365 days: from 5 March, PMOT 11.9769 and RMOT 9.4264 °C on the first day
  (those of the positions), not 11.5818 and 8.7730 °C (those of the dates); from 5 January, the last days of the file
  before its 366th, and the 365th (30 December) over the day before the run period. (3) T0 of 'te_ref_nl', from the
  `Schedule:File` object of 8784 hours that AddAccis writes with such a file, by the dates of the simulated days. (4)
  With a file of 365 days and a run period in 2024, a year of 365 days without 29 February, with the running means of
  the preview to 1e-15.
- Changes: `accim/sim/preview.py`: `_energyplus_days()` raises a `ValueError` for the weather files whose header says
  that they observe leap years, and gives the records of the simulated year (29 February left out of a file of 366
  days) and the daily means of the days of the file by their position; `_energyplus_daily()` takes the days before
  the run period by their position (the same days as by their dates in a file of 365 days) and returns the records,
  which `compute_setpoints()` uses for its rows; T0 of 'te_ref_nl' without 29 February. The docstrings, section 4.3.1
  of the detailed use and the entry of `accim.sim.preview` of `CHANGELOG.md`; the entry of `TODO.md` removed.
- Files: `accim/sim/preview.py`, `tests/core/test_preview.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`,
  `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§66), `notes/work-log.md`.
- Verification: unit tests (a file of 366 days whose hourly temperatures are the positions of its days: the simulated
  days by their dates, PMOT and RMOT of the first day by position from 5 March and from 5 January, the rows of
  `compute_setpoints`, and a file of 366 days without 29 February; the header with `Yes`, with 365 and 366 days) and
  tests with EnergyPlus 25.1 (the file of Seville with 29 February and `No`: from 5 March in 2002 and in 2024, and from
  5 January to 10 March, the running means within 1e-9 and the setpoints within 1e-4; 'te_ref_nl' from 25 February;
  with `Yes`, EnergyPlus stops before the simulation with 366 and 365 days, and `compute_setpoints` raises). `_model`
  of the tests sets the run period in the input IDF before AddAccis now, so that the outdoor metric of the custom
  model begins with its first day. In a snapshot of the working tree, the thirteen test files that use the preview,
  with the golden master (unchanged): 418 passed (16 min). The documentation builds with the warnings of the baseline
  (33); Python 3.9 compiles the changed files.
- Next step: none for E1.

#### [done] The range of the setpoints of comfort standard 24 with the mean radiant temperature (branch `v1.2.0`)
- Context: the question of 2026-11-17 of `notes/questions.md`, raised by the outputs of task A6: with
  `tr_mode='zone'`, the default of comfort standard 24, `temperature_range` (10 to 40 °C) was the range of the air
  temperature of the bisection, so where the mean radiant temperature of a zone was high, the heating air temperature
  stopped at 10 °C and the heating setpoint was (10 + MRT)/2, above that of the causal SET model (in the weeks of the
  tests of the sample model in Seville, in all the timesteps of January and in 62–64 % of those of July). The author
  chose option (c), the recommendation, on 2026-11-18 (`notes/decisions.md`).
- Changes: `accim/sim/comfort_hooks.py`: with `tr_mode='zone'`, `SetSetpointHook.inverted_temperatures()` looks for
  the air temperatures from 2·low − MRT to 2·high − MRT (`_bisection_range()`), so that the setpoints of the
  thermostats, (air + MRT)/2, are within `temperature_range`, as with `'equal_air'`; an air temperature at a limit of
  its range gives the limit of `temperature_range` itself (`_operative()`), and `saturated()` takes the setpoints of
  the thermostats (those of `operative_temperatures()`, also in the callback), so `SETsaturated_<zone>`,
  `saturated_hours` and the warning report the setpoints at a limit with both values of `tr_mode`. The unknown is
  still the air temperature, `tolerance_k` the width of its interval, and the default range 10 to 40 °C. Docstrings
  of the module, `SET_TEMPERATURE_RANGE`, `SetSetpointHook` and `apply_sun2026_setpoints`; sections 4.9.2 and 4.9.3
  of the detailed use; the entries of comfort standard 24 and of A6 of `CHANGELOG.md`; the decision in
  `notes/decisions.md`, the question answered in `notes/questions.md`, and the entries of the validation study of F3
  and of the limiter of the drift of `TODO.md` (their try-runs were made with the range of before).
- Measurement: the SET of pythermalcomfort (4.8.1, without the limits of its inputs) is finite over the ranges of the
  air temperature of mean radiant temperatures of −10 to 60 °C (9000 combinations of humidity, air speed, metabolic
  rate, clothing and posture), and grows with the air temperature but for local dips of up to 0.014 K over 0.1 K of
  air at 1.0 and 1.06 met (20 of them within 10 to 40 °C). With EnergyPlus 25.1, in the two weeks of the tests (the
  code of the commit before and of this one): no setpoint at a limit (168 h of 168 in January and 104.5 and 108.3 h in
  July before); the heating setpoint of Block1:Zone2 (no minimum) from 17.49 to 15.04 °C on average in January
  (18.29 to 14.77 °C in the occupied hours), that of Block1:Zone1 on its minimum of 18 °C (18.31 before), and both
  from 19.80 to 18.81 °C in July; the zones stay far above them (the operative temperature does not go below 22.6 °C in
  January), so their temperatures change by 0.02 K at most on average, the cooling coils by −0.3 to +0.04 %, the
  occupied hours within the causal band from 58.2 to 56.0 in Block1:Zone2 in January (above the band, near its upper
  limit) and not elsewhere, and the maximums of the hourly differences of the SET of the hook with that of the Pierce
  model in January from 0.187 and 0.204 K to 0.190 and 0.205 K; the heating coils of the VRF system of the sample
  model, which work a few hours with the zones above 22 °C (not investigated), give 14.5 kWh in January instead of
  5.0.
- Files: `accim/sim/comfort_hooks.py`, `tests/core/test_comfort_hooks.py`, `tests/core/test_sun2026_set.py`,
  `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§65), `notes/decisions.md`,
  `notes/questions.md`, `notes/work-log.md`.
- Verification: new unit tests: the range of the bisection and the setpoints at its limits, exactly (with a SET that
  is the mean of the temperatures, and a mean radiant temperature of −9.91 °C, with which the mean of the air
  temperature at the limit and the mean radiant temperature is 15.999999999999998, not 16), and the heating setpoint
  of comfort standard 24 with the inputs of January and 25 °C of mean radiant temperature (15.0 °C; 17.5 before).
  Changed: the unit test of A6 (with `tr_mode='zone'`, the setpoint at the limit is 16 °C, the air temperature 10 °C),
  that of the People objects (its zone 2, with 0.8 clo and 31 °C of mean radiant temperature, warns now: 15.73 °C
  instead of 20.5), and those of comfort standard 24 with EnergyPlus (no setpoint at a limit in the two weeks, the
  heating air temperature below 10 °C in all the timesteps of January and in most of those of July, the maximums of
  January measured again, and with the range from 18 °C, the heating setpoint 18 °C at the limit). In a snapshot of
  the working tree, the ten test files that use the hooks of the SET, with the golden master (unchanged): 217 passed
  (15 min). Python 3.9 compiles the changed files; the documentation builds with the warnings of the baseline (33).
- Next step: the simulations of the validation study of F3 (`TODO.md`), once the author has agreed its choices with
  Ruiji Sun.

### 2026-11-17
#### [done] E1: the running mean of ASHRAE 55 of EnergyPlus with a .stat file next to the weather file (branch `v1.2.0`)
- Context: the first half of the P2 entry of E1 of `TODO.md`: with a .stat file next to the weather file
  (`Seville.stat` for `Seville.epw`, as the weather files of EnergyPlus come and as the Future Weather Generator of
  `morph_epws` writes them), EnergyPlus takes as the running mean of ASHRAE 55 (PMOT) of each day the mean of its
  month in the .stat file, which `energyplus_running_means`, `compute_setpoints` and check 4 of
  `verify_accim_simulation` did not reproduce (documented, and said in the summary of check 4). With the future weather
  file of Seville of the Future Weather Generator of task E4 (ssp585, 2080) and its .stat file, PMOT with the .stat
  file minus without it: 1.88 K on average in absolute value, 7.71 K at most (at the changes of month); the comfort
  temperature of INT ASHRAE 55, 0.58 K and 2.39 K.
- Changes: `accim/sim/preview.py`: `read_stat_monthly_means(stat_file)` reads the 12 means as
  `CalcThermalComfortAdaptiveASH55` of `ThermalComfort.cc` of EnergyPlus 25.1 reads them (the 8th line after the
  first one with 'Monthly Statistics for Dry Bulb temperatures', the line 'Daily Avg', split by tabs, its columns 3
  to 14; read from the source code of EnergyPlus 25.1 on GitHub), with a `ValueError` if they are not there
  (EnergyPlus would take 0 °C without an error); `stat_file_of(epw)` gives the .stat file next to a weather file.
  `energyplus_running_means` and `compute_setpoints` have the argument `stat_file`: `'auto'` (the default) for the
  .stat file next to the weather file, if there is one, as EnergyPlus; None for none; or the path of another one;
  their `attrs` say which was read. RMOT does not use it. `accim/utils/verification.py`: the note of check 4 says that
  PMOT is that of the .stat file. Section 4.3.1 of the detailed use and its description of check 4, and the entry of
  `accim.sim.preview` of `CHANGELOG.md` (a function of 1.2.0).
- The leap years: `ThermalComfort.cc` reads the 30 days before the run period from the weather file by lines, 24 for
  each day from 1 January, and takes 366 days only when the run period is in a leap year; what it does with a weather
  file of 366 days must be measured with EnergyPlus before reproducing it, so the entry of `TODO.md` stays with that.
- Files: `accim/sim/preview.py`, `accim/utils/verification.py`, `tests/core/test_preview.py`,
  `tests/core/test_verification.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§64), `notes/work-log.md`.
- Verification: the new tests of `test_preview.py`: the means of a .stat file written as those of EnergyPlus and of
  the Future Weather Generator, and of the .stat file of Golden (Colorado) of the weather files of EnergyPlus 25.1; its
  errors; the running means with the .stat file next to the weather file, without it (`stat_file=None`, the same as
  before) and with another one; the setpoints of INT ASHRAE 55; and, with EnergyPlus 25.1, the sample model from 20
  January to 10 February (hourly) with a .stat file next to the weather file: the reported PMOT is the mean of
  January and then that of February of the .stat file, within 1e-9, and the setpoints of INT EN16798 and INT ASHRAE
  55 are those of `compute_setpoints` within 1e-4 (without the .stat file, PMOT is more than 1 K away and the
  setpoints of INT ASHRAE 55 differ). Check 4 (`test_verification.py`): with a .stat file, no mismatch with the
  outputs of its running means and the note; with the outputs of the weather file alone, the mismatches of PMOT and of
  the setpoints of INT ASHRAE 55 (not those of INT EN16798); with a .stat file without the means, not checked, with
  the error. In a snapshot of the working tree, the seventeen test files that use the preview and the verification:
  506 passed (18 min). Python 3.9 compiles the changed files; the documentation builds with the warnings of the
  baseline (33).
- Next step: the leap years (the entry of `TODO.md`).

#### [done] The tests of `tests/core` are skipped without besos, not failed (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md`: task G5 (2026-11-10) gave `pytest.importorskip('besos')` to the four tests of
  the finding of v04 §3.4, but other tests of `tests/core` needed besos too and failed without it, while rule 1 of the
  instructions asks to skip them: `test_modifyaccis_setast.py` imported the parametric module at module level (an
  error of collection), twelve test files and the golden master read the models with `besos.eppy_funcs.get_building`,
  and other tests imported the parametric module.
- Changes: `tests/core/_optional.py` has `read_model(path)`, with which the twelve files read the models: with
  `accim.sim.accis.load_idf` (eppy) if eppy has no IDD yet in the session, and otherwise with the IDD that eppy
  already uses, as `get_building` of besos did (with a warning). `load_idf` itself cannot replace it: the tests read
  models of EnergyPlus 25.1 and 25.2 in one session, and it raises a `ValueError` for a model of another version than
  that of the IDD of the session. The scripts that `test_energyplus_versions.py` runs in new processes (models of
  EnergyPlus 26.2 only) use `load_idf`. The tests of the parametric module (`test_modifyaccis_setast.py`, which no
  longer imports it at module level, `test_comfort_standard_code.py`, `test_epmv.py`, `test_pmv_index.py`, three of
  `test_gui.py`) and the test of the functions of besos that `accim.utils` gives (`test_utils_package.py`) call
  `pytest.importorskip('besos')` first. `tests/core/golden_master/runner.py` reads the models of the in-memory
  functions with `load_idf`, and with besos only with `--legacy` (accim 0.x has no `load_idf`).
- Golden master: `get_building` returns an IDF of geomeppy (`besos.IDF_class.IDF`), which writes the numbers of the
  input models as they are, while eppy writes some of them in another way (`2.0` as `2`, `0.00000001` as `1e-08`,
  `0.9550` as `0.955`, `-0` as `0`), as with `AddAccis` in accim 1.1.0. The outputs of the nine configurations of
  the in-memory functions (`s01` to `s09`) differed from their golden files only in such lines (7 to 18 in each, the
  same values, checked line by line), and their golden files were written again; its README says so.
- Files: `tests/core/_optional.py`, `tests/core/golden_master/runner.py`, `tests/core/golden_master/README.md`, the
  golden files `s01` to `s09`, and in `tests/core`: `test_apmv_calling_managers.py`, `test_apmv_defaults.py`,
  `test_comfort_standard_code.py`, `test_energyplus_versions.py`, `test_epmv.py`, `test_existing_hvac.py`,
  `test_existing_hvac_mixed_mode.py`, `test_gui.py`, `test_mixed_mode_windows.py`, `test_modifyaccis_setast.py`,
  `test_pmv_index.py`, `test_sizing.py`, `test_utils_accim_args.py`, `test_utils_editing.py`,
  `test_utils_idf_hierarchy.py`, `test_utils_package.py`, `test_vrf_ideal_loads.py`, `test_zone_arguments.py`;
  `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§63), `notes/work-log.md`.
- Verification: with a plugin of the scratch folder that makes besos unavailable in every process (a finder of the
  import system that raises `ModuleNotFoundError`, loaded by `sitecustomize.py` in `PYTHONPATH`, so also in the
  processes that the tests start; not `sys.modules['besos'] = None`, which the tests that check that accim does not
  import besos would take for an import). Before the change (HEAD), eleven of the files, without besos: the collection
  of `test_modifyaccis_setast.py` failed, which stops `py -m pytest tests/core` before any test runs, and the others
  gave 6 failures and 20 errors of their fixtures (126 passed). After it, `tests/core` in a snapshot of the working
  tree without besos: 1649 passed and 19 skipped (38 min), 15 of them for besos (`test_gui.py`,
  `test_jpn_aqilah2025.py` and `test_modifyaccis_setast.py` 3 each, `test_setpoint_limits.py` 2,
  `test_comfort_standard_code.py`, `test_epmv.py`, `test_pmv_index.py` and `test_utils_package.py` 1 each) and 4 for
  EnergyPlus 26.1 and the jar of the Future Weather Generator (not set); with besos, 1664 passed and the same 4
  skipped (38 min), with the nine new golden files. The outputs of the nine configurations, written with `runner.py`
  before the update of their golden files, differed from those of HEAD only in lines with the same number written in
  another way (7 to 18 in each, checked line by line), and the new golden files are those outputs. Python 3.9
  compiles the changed files.
- Next step: none.

#### [done] A6: the hooks of the SET report the hours of their setpoints at the limits of their range (branch `v1.2.0`)
- Context: the P2 entry A6 of `TODO.md`: finding A4-1 of v04 mentions that the setpoints of the SET saturate
  silently too, at the limits of `temperature_range` (10 and 40 °C by default), while task H4 (2026-11-10) reported
  only those of the hook of the ATHB (`ATHB_saturated_<zone>` and a warning at the end of the simulation).
- Changes: `accim/sim/comfort_hooks.py`: with either method, `SetSetpointHook` and `Sun2026SetpointHook` set in each
  timestep the EMS variable `SETsaturated_<zone>` (`SET_SATURATED`), the length of the timestep if a setpoint of the
  zone is at a limit of the range (`saturated()`: with the table, its setpoints; with the bisection, the temperatures
  that it finds, the air temperatures with `tr_mode='zone'`) and 0 otherwise or without the values of the sensors;
  they add the hours of the run periods out of their warm-up days to `saturated_hours` (which `prepare()` resets), and
  `finish()` warns of them. `apply_set_setpoints()` and `apply_sun2026_setpoints()` add its global variable, a summed
  EMS output variable (h) and its `Output:Variable`; `set_zone_outputs()` and `sun2026_zone_outputs()` give its name.
  `accim/data/postprocessing/optional_output_columns.py`: `Table` names it `<zone>_SETsaturated (h)` and sums it
  (`frequency_agg_func`). The name has no `_` after `SET`, since `Table` averages the columns whose names contain
  `EMS:SET_` (those of the SET of the zones): `SET_saturated` would have been averaged.
- Finding (an open question of `notes/questions.md`, 2026-11-17): with `tr_mode='zone'`, the default of comfort
  standard 24, the range of the bisection is that of the air temperature found, not that of the setpoint of the
  thermostat, (air + MRT)/2. In the weeks of the EnergyPlus tests of the sample model in Seville (8–14 January and
  15–21 July), the air temperature whose SET is the heating setpoint of the SET was below 10 °C in all the timesteps
  of January and in 62–64 % of those of July (79–86 % of the occupied ones; the mean radiant temperature of the zones
  was 25 and 29 °C on average), so the heating setpoints were (10 + MRT)/2: higher than with a range of −20 to 40 °C,
  in which none was at a limit, by 2.4 K on average in January (3.5 K in the occupied hours, 5.9 K at most) and by
  1.0 K in July (1.6 to 1.8 K in the occupied hours, 3.5 K at most). The cooling setpoints never reached 40 °C. The
  default is unchanged (decided with F1 on 2026-11-10); the question recommends applying `temperature_range` to the
  setpoints of the thermostats. Sections 4.9.2 and 4.9.3 of the detailed use and the CHANGELOG say it.
- Files: `accim/sim/comfort_hooks.py`, `accim/data/postprocessing/optional_output_columns.py`,
  `tests/core/test_comfort_hooks.py`, `tests/core/test_sun2026_set.py`, `tests/core/test_table_optional_outputs.py`,
  `docs/source/4_detailed use.md` (4.7.5, 4.9.2 and 4.9.3), `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md`
  (§62), `notes/questions.md`, `notes/work-log.md`.
- Verification: a new test of the hook with a simulated controller (1.0 clo, 1.1 met, 0.1 m/s, 40 % of relative
  humidity and the range from 16 °C; the table, and the bisection with both values of `tr_mode`; the warm-up days, a
  timestep without the values of the sensors, the warning, and none within the range); the objects that
  `apply_set_setpoints()` adds with both methods; the names and the aggregation in `Table`; with EnergyPlus 25.1, two
  days of January of the sample model with the range from 18 °C (the output is, in each timestep, the saturation of
  the bisection of the values that the sensors read, and the heating setpoint where it saturates is (18 + MRT)/2, or
  the minimum of 18 °C of Block1:Zone1), and the two weeks of the test of comfort standard 24 (the same check: all the
  timesteps of January, and between half and all those of July). Before its change, that test failed: it assumed no
  setpoint at a limit, which showed the finding; and the test of the optional outputs of `Table` with a simulation
  skips the outputs of the SET, which its model of the ATHB does not have. In a snapshot of the working tree, the
  thirteen test files of the hooks, `Table`, the GUI and the verification: 380 passed (15 min; after it, two docstrings
  of the module were only rewrapped). Python 3.9 compiles the changed files; the documentation builds with the
  warnings of the baseline (33).
- Next step: the answer of the author to the question of the range.

#### [done] The tests that need `pythermalcomfort.models` are skipped where numba cannot be loaded (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` of the session of 2026-11-12: on the server, Windows Smart App Control blocked
  the DLLs of numba (2026-11-11 and 2026-11-12, until the author turned it off), so `import pythermalcomfort.models`
  raised an `ImportError`, and the tests that took `pytest.importorskip('pythermalcomfort')` (the package imports
  without numba) for the models failed, while rule 1 of the instructions asks to skip without a dependency.
  `pytest.importorskip` skips such an `ImportError` (not a `ModuleNotFoundError`) with a warning in pytest 8.2 to 9.0
  and not at all from pytest 9.1, and its `exc_type=ImportError` needs pytest 8.2, while `requirements-dev.txt` takes
  pytest 8.0.
- Changes: `tests/core/_optional.py` (new) has `pythermalcomfort_models()`, which imports `pythermalcomfort.models`
  or skips the test with the reason; the 25 guards of `test_comfort_hooks.py`, `test_sun2026_set.py`,
  `test_people_set_inputs.py`, `test_indoor_adaptation.py`, `test_pierce_set.py` and `test_table_optional_outputs.py`
  call it. Three tests made a hook of the SET by the table, which calculates its setpoints when it is made, to check
  other things (the order of the programs of the hooks, the warnings of the arguments, and the limiter of the drift
  after a hook): they make it by bisection, which calculates nothing then, so they run without pythermalcomfort; and
  `test_apply_set_setpoints_prepares_the_model`, which checks the hook of the table, calls the guard.
- Files: `tests/core/_optional.py`, the six test files above, `tests/core/test_drift_limiter.py`, `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§61), `notes/work-log.md`.
- Verification: with a plugin of the scratch folder that makes `import numba` raise the `ImportError` of Smart App
  Control in every process (`sitecustomize.py` in `PYTHONPATH`, so also in the simulations that `run_ep` starts):
  before the change, 20 tests of `test_comfort_hooks.py`, `test_sun2026_set.py`, `test_people_set_inputs.py`,
  `test_indoor_adaptation.py`, `test_pierce_set.py`, `test_table_optional_outputs.py` and `test_missing_hook.py`
  failed, and one of `test_drift_limiter.py` (three of them called no guard); after it, none fails in the ten
  files that use the hooks of `accim.sim.comfort_hooks` (those, and `test_energyplus_api.py` and `test_gui.py`):
  269 passed and 37 skipped, with the reason. Without the plugin, the same files: 306 passed and none skipped (12
  min). Python 3.9 compiles the changed files.
- Next step: none.

#### [done] `read_eso_using_readvarseso` and `read_csv_outputs` keep the whole run period (branch `v1.2.0`)
- Context: the P2 entry of `TODO.md` of 2026-11-09 (found with B1): with `only_run_period=True` (the default),
  `read_csv_outputs` (the part of `read_eso_using_readvarseso` that reads its CSV file) told the sizing periods apart
  by a jump back of the month of their dates (`month*100 + day` falling by more than 100), and cut a file without
  such a jump and with more than 8800 rows to its last 8760. Measured with EnergyPlus 25.1 (the sample model, its
  sizing periods in the outputs, the outdoor air temperature at each frequency): the outputs of a run period of 74
  days at timestep frequency without sizing periods were cut to 8760 rows, from 14 January at 04:10; and with the
  four sizing periods of the sample model (15 July, August and September, and 15 January, in that order) and a run
  period from 1 January, the jump back was that of 15 September to 15 January, so the winter design day was taken as
  the first day of the run period (and the daily, monthly and run period outputs had a row of it).
- Changes: `accim/utils/outputs.py`: `_csv_environment_starts()` gives the rows that begin an environment, those
  whose date and time do not follow the row before (a later or the same time of the day, or, after 24:00, the first
  hour of the next day, with 29 February or without it, and 31 December followed by 1 January; ReadVarsESO writes
  the outputs of the days, months and run periods in the row of their last timestep, so all the rows have a date and
  time); `_eso_run_period_start()` reads from the ESO file the date and time of the first time record of its last
  environment, as ReadVarsESO writes it, with which `_run_period_start()` tells apart a sizing period that ends the day
  before the run period begins (the dates alone do not); `read_csv_outputs` has the argument `run_period_start`, which
  `read_eso_using_readvarseso` and `AccimSimulationVerifier` (with the CSV file next to the ESO file) give. The
  heuristic of the 8760 rows is gone, and numpy is no longer imported by the module.
- Files: `accim/utils/outputs.py`, `accim/utils/verification.py`, `tests/core/test_utils_outputs.py` (new),
  `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§60), `TODO.md`, `notes/work-log.md`.
- Verification: `tests/core/test_utils_outputs.py`, 4 passed (12 s): the environments of synthetic rows (the sizing
  periods of the sample model and a run period, timesteps of 10 minutes, the end of the year, February with and
  without 29 February, a missing day, an environment that begins on the day on which the previous one ends, rows
  without a date and time); `read_csv_outputs` with 74 days at timestep frequency (10 656 rows; the code before gives
  8760 from 14 January at 04:10, run with the module of the last commit) and with the sizing periods before them (the
  code before gives the winter design day first); the first date and time of a synthetic ESO file; and, with
  EnergyPlus 25.1, the sample model with its sizing periods and a run period from 16 January to 31 March: 10 800
  rows at timestep frequency, 1800 hourly, 75 daily, 3 monthly and 1 of the run period, with the values of the last
  rows of the CSV file, while the dates alone take the winter design day of 15 January for the first day. The seventeen
  test files of `tests/core` that use the reader or the verification, in a snapshot of the working tree: 520
  passed and 1 skipped (19 min); `tests/parametric_and_optimisation`: 520 passed; Python 3.9 compiles the changed
  modules.
- Next step: none.

#### [done] E4 with the jar of the Future Weather Generator: the Java engine of `morph_epws`, the Java of the tool, the test with the tool and the How-to notebook (branch `v1.2.0`)
- Context: the two entries of E4 of `TODO.md` that waited for the jar of the tool (the How-to notebook and the test
  with the tool, blocked; and the command line of `engine='java'`). The author downloaded the jar of FWG CMIP6 Global
  5.3.0 and said so on 2026-11-17, with the news of a recent update of pyfwg (0.4.0, the version installed and the
  latest in PyPI, which runs the FWG Engine).
- Changes: `accim/data/morphing.py`. `fwg_jar_info(fwg_path)` reads from the jar, without running it, the version of
  the tool and that of its FWG Engine (the manifest) and the Java that its classes need (the class file version of
  its main class minus 44). `morph_epws` checks the Java of the PATH against it (`_java_version()`, `_check_java()`)
  before it moves any file, with both engines, and raises a `RuntimeError` that says both. With `engine='java'` and a
  jar of the FWG Engine, it runs its command line (`_engine_command()`: `java -jar <jar> -g -epw=... -output_folder=...
  -output_layout=ORGANIZED -models=... -ensemble=... -smooth_hours=... -multithread=... -grid_interpolation_method=...
  -epw_dictionary_limits=... -output_type=EPW`, that of pyfwg 0.4.0 with the same options) and takes the future EPW
  files from the folder `weather` of the folder of each EPW file; the other jars get the 8 positional arguments of
  before, and their error says that pyfwg runs the versions 3 and 4. `ENGINE_INTERPOLATION_METHODS` has the
  interpolation methods of the FWG Engine by the identifiers of pyfwg (`fwg_options_interpolation_method_id`, also by
  name; a `ValueError` otherwise, before any file is moved). The docstrings say the identifiers of each version of
  the tool (0 is the inverse distance weighting since the version 3, not the bilinear interpolation) and that the
  version 5.3.0 has 23 climate models (`DEFAULT_GCMS` keeps its 20). The How-to notebook `using_morph_epws`
  (`accim/sample_files/jupyter_notebooks/future_weather_files`, with copies of the sample model and of the weather
  file of Seville): the tool of the jar, the morphing, the temperatures of the nine weather files, a naturally
  ventilated model with the ACCIS, its nine simulations and their long-term discomfort; `NOTEBOOKS` of
  `docs/prepare_howto_notebooks.py` has it, and the documentation lists it (the index, sections 2, 3 and 4.5.1, and
  `docs/README.md`, whose table of the How-to notebooks lacked that of the comfort standards defined by their data).
- Files: `accim/data/morphing.py`, `tests/core/test_morphing.py`,
  `accim/sample_files/jupyter_notebooks/future_weather_files/` (new), `docs/prepare_howto_notebooks.py`,
  `docs/source/jupyter_notebooks/future_weather_files/using_morph_epws.ipynb` (new, the executed copy),
  `docs/source/index.rst`, `docs/source/2_installation.md`, `docs/source/3_quick tutorial.md`,
  `docs/source/4_detailed use.md` (4.5.1), `docs/README.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§59),
  `TODO.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: with the jar (EnergyPlus 25.1; the Java 17.0.4 of another program of the server first in the PATH of
  the process, since the Java of its PATH is 1.8.0_481). Before the change, `morph_epws(engine='java')` stopped with
  the exit code 1 of the tool ("Unknown or malformed option" for each of its 8 arguments), and with the Java of the
  PATH the tool stopped with an `UnsupportedClassVersionError`. After it: with the Java 8 of the PATH, both engines
  raise the `RuntimeError` of the Java, and the EPW file is not moved; with Java 17, both engines give the eight
  future EPW files of `Seville_Present.epw`, the same byte by byte (two climate models, about 40 s each engine; also
  with a Java 25, 32 s), and the command line of `engine='java'` is that of pyfwg (the three tests that are skipped
  without the jar pass with it; with the rest of `test_morphing.py`, `test_docs_notebook_pages.py` and
  `test_printed_messages.py`, 63 passed in 6 min 46 s). `tests/core/test_morphing.py`: 30 passed and 3 skipped
  without the jar,
  with its new tests: the information of a jar (of the FWG Engine, of an earlier version, not a jar), the version of
  Java (1.8.0_481 is 8; 17.0.4; 25.0.4.1), the command line and the files of the FWG Engine with its options, a
  failure of the tool with each kind of jar, and the check of the Java with both engines. The notebook: run with
  `docs/prepare_howto_notebooks.py run --only using_morph_epws` (549 s, 0 problems: 403 s of them the morphing with
  the 20 climate models) and exported; in it, the annual mean dry bulb temperature of Seville goes from 18.4 °C to
  20.0 to 22.9 °C, and the occupied hours above the upper limit of category II of EN 16798-1 of the naturally
  ventilated model from 25.4 % (5314 Kh) to 30.4 to 40.6 % (12 266 Kh with SSP5-8.5 in 2080).
  The documentation builds with the 33 warnings of before (with the page of the notebook), and Python 3.9 compiles
  the changed modules; no other test file uses `accim.data.morphing`.
- Next step: the jars of the versions 3 and 4 of the tool, to check what `engine='java'` does with them (a new entry
  of `TODO.md`); the future weather files of the validation study of F3, once its climates and climate models are
  agreed; and a Java 17 or later in the PATH of the server, which the author installs, to use the tool there without
  setting the PATH of each session.

### 2026-11-13
#### [done] The validation study of F3: the fans that the occupants control (`air_speed_heating`), in all the hours of the cooling season (branch `v1.2.0`)
- Context: the question of `notes/questions.md` of 2026-11-12, which the author asked to resolve on 2026-11-13. The
  try-runs of `tools/indoor_adaptation_study.py` had shown that the fans of case (iv) raised the heating setpoint of
  the causal SET model as well as the cooling one (one air speed, that of the People objects, converts both limits of
  the band: decision 5 of 2026-11-10), so the heating coils worked in their hours; and that the limiter of the drift,
  which limits every timestep, held the setpoints of the hours of the fans all day. Decided for the author
  (`notes/decisions.md`, provisional, to be agreed with the authors of the models): the fans are those that the
  occupants control, their air speed is that of all the hours of the cooling season, and the limiter stays as it is.
- Changes: `accim.sim.comfort_hooks`: `SetSetpointHook`, `Sun2026SetpointHook`, `apply_set_setpoints()` and
  `apply_sun2026_setpoints()` have `air_speed_heating` (m/s, `None` by default, with which nothing changes). With it,
  the air speed of the hook (or of the People objects) is that of the fans, which the occupants have only when they
  need it: `inverted_temperatures()` inverts the heating setpoint with `air_speed_heating` (the lower of both in the
  timesteps with a lower air speed: `heating_air_speed()`) and the cooling setpoint with the air speed of the fans,
  in one bisection (an array of two air speeds), with either method and radiant temperature; and the SET of the zones
  (`zone_set()`, so the outputs `SET_<zone>`, `TSV_causal_<zone>` and `HoursInCausalBand_<zone>`, and
  `set_of_results()`: `_occupant_set()`) is that without the fans while it is not above the cooling setpoint of the
  SET, and that with them when it is. `prepare()` also calls the SET with the array of air speeds before the library
  of the API is loaded. `accim.data.postprocessing.indoor_adaptation.table_indicators()` takes it as the key
  `'air_speed_heating'` of `pythermalcomfort_set` (or from the hook given), with the upper limit of the causal band
  of `tsv_limit` as the threshold (the cooling setpoint of the SET of a hook given). `tools/indoor_adaptation_study.py`:
  the cases with fans call `apply_sun2026_setpoints(..., air_speed_heating=0.1)` and take the reference SET of their
  indicators with it (`--air-speed-heating`, −1 for none), and their air velocity schedule has the air speed of the
  fans in all the hours of the cooling season (`--fan-hours`, which was 7 to 19 h by default, gives the hours of the
  weekdays). The limiter of the drift does not change; section 4.2.7 of the detailed use says what it does with
  setpoints that change within the day, with the numbers below.
- Files: `accim/sim/comfort_hooks.py`, `accim/data/postprocessing/indoor_adaptation.py`,
  `tools/indoor_adaptation_study.py`, `tests/core/test_sun2026_set.py`, `tests/core/test_people_set_inputs.py`,
  `docs/source/4_detailed use.md` (4.2.7, 4.7.6, 4.9.2 and 4.9.3), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§58),
  `TODO.md`, `notes/questions.md`, `notes/decisions.md`, `notes/work-log.md`,
  `notes/INFORME_SESION_v1.2.0_2026-11-12_4.md` (its addendum).
- Verification: five new tests. Without EnergyPlus: the setpoints with `air_speed_heating` are the heating setpoint
  of still air and the cooling setpoint of the fans, exactly (by bisection with both radiant temperatures, and by the
  table), and the SET of a zone is that of still air up to the cooling setpoint of the SET and that of the fans above
  it; the hook of comfort standard 24 with a fake controller (a zone at 23 °C, whose SET with fans of 1.2 m/s is
  below the band and that of still air within it, and a zone at 30 °C, above the band without the fans and within it
  with them); `set_of_results()` and `table_indicators()` with the inputs of the People objects. With EnergyPlus
  25.1: three days of July of the sample model with fans of 1.2 m/s in its air velocity schedule: the setpoints of
  the outputs are those of still air (heating) and of the fans (cooling), more than 3 K and 1 K away from those of
  the other air speed, the SET reported is that of the rule in every timestep (with and without the fans), and the
  heating coils do not work. The try-runs again (EnergyPlus 25.1, Seville; in brackets, those of 2026-11-12 with the
  fans from 7 to 19 h and one air speed): in the week of 15–21 July, the heating coils give 0 kWh in the sixteen
  cases (1.4 and 10.6 kWh with 0.9 and 1.2 m/s; 0.5 to 343.6 kWh with the limiter); the cooling coils, 1546.4, 1413.8
  and 1341.2 kWh with 0.6, 0.9 and 1.2 m/s (2082.0, 2058.8 and 2043.7) and 2374.9 kWh without fans (the same); with
  the limiter at 0.25, 0.5 and 1.0 K/day, +2.4, +0.2 and −1.1 % with 0.6 m/s, +5.1, +1.9 and −0.8 % with 0.9 m/s and
  +6.7, +3.1 and −0.5 % with 1.2 m/s (−24.2, −25.0 and −23.6 % with 1.2 m/s); the cases with fans have all their
  occupied hours within the causal band with the reference SET (59.2 % without fans). The cases without fans and the
  week of 8–14 January (four cases) give the results of 2026-11-12.
  In that week of July (hourly means), the cooling setpoint of the hook changes by 0.2 to 0.9
  K within the occupied hours of each day without fans and by 2.0 to 3.5 K with 1.2 m/s, and its daily mean by 0.16
  to 0.25 K and by 0.02 to 1.35 K between days: the limiter changes a setpoint in 81.3, 70.2 and 25.2 of the 120
  occupied hours without fans and in 85.8, 74.8 and 56.0 with 1.2 m/s. The whole `tests/core` in a snapshot of
  the working tree: 1647 passed and 2 skipped (EnergyPlus 26.1; the jar of the Future Weather Generator), no failure,
  in 37 min 41 s; `tests/parametric_and_optimisation`: 520 passed. The documentation builds with the 33 warnings of
  before, and Python 3.9 compiles the changed modules.
- Next step: the author agrees these choices with the authors of the models (the entry of the message to Ruiji Sun
  of `TODO.md`), and decides whether the cases of the causal SET model stay in case (v), or the limiter gets a mode
  that keeps the profile of the setpoints within the day (a new entry of `TODO.md`); then, the simulations of the
  study.

#### [done] Checks 1 and 2 of the verification: check 1 apart, an exact check 2, and one implementation for the function and the class (branch `v1.2.0`)
- Context: the answer of the author of 2026-11-13 ("Haz los checks 1 y 2") to the question of that day of
  `notes/questions.md`, with the recommendation of Claude Code: option (b) for check 1, option (c) for check 2, and one
  implementation of both for `verify_accim_simulation` and `AccimSimulationVerifier` (the entry of the class of
  `TODO.md`). With the outputs of the zones and the windows with ':' found (the entry below), check 1 reported the
  hours in which the system of the sample model does not hold its setpoint, and check 2, mismatches that were not
  errors of the EMS.
- Changes: the two checks are functions of `accim.utils.verification`, which the function and the class call.
  `_setpoints_not_met()` (check 1) gives the timesteps in which the system of a zone cools and the zone is above its
  cooling setpoint by more than `tolerance`, or heats and it is below its heating setpoint, at timestep frequency or
  else hourly; the zones are those of the EMS sensors `<zone>_OpT`, and what their systems cool and heat is read in
  the outputs of the sensors `<zone>_CoolCoil` and `<zone>_HeatCoil`, or else in the first output of a coil whose key
  has that of the zone. `verify_accim_simulation` counts them in its summary and returns them in
  `attrs['setpoints_not_met']` of its result, and in the result itself only with the new argument
  `setpoints_not_met=True`: an empty result means that the EMS does what its programs say. `_window_opening()` is the
  opening factor that the programs `SetMyVOF_<window>` and `SetWindowOperation_<window>` give from the values that
  they read, and `_window_mismatches()` (check 2, `Check2_OpeningFactor`) compares it with that of each window (the
  output of the surface or of the schedule that its EMS actuator sets), within `calculation_tolerance`, for the three
  HVAC modes and for the VRF and the existing HVAC systems. What the programs read was measured with simulations of
  the sample model (EnergyPlus 25.1): the operative temperature of the zone and its coils (or the load to the
  setpoints of its thermostat), of the previous timestep; the outdoor air temperature and the wind speed of the zone,
  the occupants and the EMS variables of the setpoints, of the timestep itself. Check 2 needs the outputs at
  timestep frequency (a line in the summary says so otherwise) and does not check the first timestep of each
  environment. The outdoor outputs that the programs read are those of the zone, which the standard outputs lack:
  `accim.sim.outputs._add_window_program_outputs()` adds them with `output_type='detailed'` in mixed mode (and the
  load to the setpoints, with `ex_mm`), and without them check 2 takes those of the site, with a note in its summary.
  The standard outputs do not change; the output IDFs of the detailed outputs in mixed mode do, on purpose, so the
  golden files of the three configurations that have them (`b02_vrf_mm_grid`, `b13_vrf_mm_scheduled_vent` and
  `s02_add_modify`) are written again. `AccimSimulationVerifier` calls both
  functions (it had its own checks, with other criteria and identifiers): it keeps its attributes, has the arguments
  `tolerance` and `calculation_tolerance`, and does not raise a `ValueError` without an output. The module has 1397
  lines instead of 1990. `accim.utils.outputs.read_csv_outputs()` (public, also in `accim.utils`) is the part of
  `read_eso_using_readvarseso()` that reads its CSV file, which the class uses for the CSV file next to the ESO file.
  The two test files that asserted "no mismatch but those of check 1" since the entry below assert an empty result
  again.
- Files: `accim/utils/verification.py`, `accim/utils/outputs.py`, `accim/utils/__init__.py`, `accim/sim/outputs.py`,
  `tests/core/test_verification.py`, `tests/core/test_drift_limiter.py`,
  `tests/core/test_long_term_discomfort_counters.py`, three golden files of `tests/core/golden_master/golden`,
  `docs/source/4_detailed use.md` (4.1 and 4.6.1), `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§57), `TODO.md`, `notes/questions.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_verification.py`: 38 passed (EnergyPlus 25.1). Those of checks 1 and 2: check 1 with
  made-up outputs (the rows apart, `setpoints_not_met=True`, another tolerance, the coils found by the EMS sensors and
  by their names, the timestep outputs before the hourly ones); the opening factor of `_window_opening()` against the
  programs of the windows run by the Erl interpreter (`vrf_mm` and `ex_mm`, seven cases of HVAC mode and ventilation
  control, 1500 random timesteps each); check 2 with made-up outputs (each condition that closes a window, a window
  wrongly open and another wrongly closed, the outputs of the site with their note, the hourly outputs not checked);
  the detailed outputs of mixed mode; and, with simulations, check 1 of 1 and 2 July, check 2 of 29 April to 1 May
  with the detailed and the standard outputs, HVAC modes 2 and 1 and ventilation controls 0 and 2 (no mismatch in the
  431 timesteps of each window; a window opened on purpose is one), with `AccimSimulationVerifier`, and check 2 of 29
  April to 5 May of the model with radiators of the golden master (`ex_mm`: no mismatch in the 1007 timesteps of each
  window). In the week of 29 April in mixed mode in which the old check 2 reported 213 mismatches, the new one
  reports none (6042 values). The twenty test files of `tests/core` that use the changed modules, in a snapshot of
  the working tree: 548 passed, 1 skipped and 3 failed, the three configurations of the golden master with the
  detailed outputs in mixed mode: their outputs are their golden files plus the new Output:Variable objects (1040,
  48 and 4 objects, and 8 rows of the CSV file of the outputs of `b02`; without them the texts are the same), so
  their golden files are written again on purpose (`--update-golden`; then they pass). After the last changes,
  `test_verification.py`, `test_utils_package.py`, `test_printed_messages.py`, `test_drift_limiter.py` and
  `test_long_term_discomfort_counters.py` in another snapshot: 169 passed. `tests/parametric_and_optimisation`: 520
  passed. The documentation builds with the 33 warnings of before, and Python 3.9 compiles the changed modules.
- Next step: the author decides whether the standard outputs of mixed mode get the outdoor air temperature and the
  wind speed of the zones of the windows (a new entry of `TODO.md`). Check 1 does not find what the existing HVAC
  systems without coils of their zones cool and heat (the radiators of the model of the golden master): its summary
  says that those zones are not checked. Checks 3 to 6 are still in the function only.

#### [done] Checks 1 and 2 of `verify_accim_simulation` and `AccimSimulationVerifier` find the zones and the windows whose names have ':' (branch `v1.2.0`)
- Context: the P1 entry of `TODO.md` of 2026-11-09 (found with E2), the only P1 left after the session of 2026-11-12;
  the author asked for it on 2026-11-13. Checks 1 and 2 split the names of the outputs, `<key>:<variable>`, at their
  first ':', so the key of the zone `Block1:Zone1` was `BLOCK1`: `verify_accim_simulation` skipped the zones and the
  windows of the models whose names have ':' (those of DesignBuilder, as the sample model) with a warning, and
  `AccimSimulationVerifier` raised a `ValueError` with them.
- Changes: `accim.utils.verification` has `_key_and_variable()` (the key of a column is the text before its last
  ':', as `read_eso_using_readvarseso` reads it; also for the columns of the CSV files, with their units and
  frequency) and `_find_column()`, which the searches of the function and of the class use: of the columns with both
  fragments, it takes the one whose key is closest to the fragment (the fragment itself, then with it as whole words,
  then within a longer name) and then the one whose variable is, so the outputs of `Block1:Zone1` are not taken from
  `Block1:Zone10`. Each window is checked with the opening factor of its own surface (the component that its EMS
  actuator `<window>_VentOpenFact` sets: `_window_components()`), not with that of the first window of its zone, and
  with the cooling setpoint and the occupancy of its own zone, not of the first one (`_own_zone_first()`). The logic
  of the checks does not change. They report now what they skipped: check 1, the timesteps in which the system of a
  zone is on and the zone is beyond its setpoint (the system of the sample model does not hold the cooling setpoint
  in many hours); check 2 of the function, the windows open against the conditions of the same timestep, with
  constants for the ventilation setpoint and the minimum outdoor temperature, which include the timesteps of the
  delay of the EMS (the class has neither). The docstring of `verify_accim_simulation`, section 4.6.1 of the detailed
  use and `CHANGELOG.md` say what each check reports; what to do with it is an open question (`notes/questions.md`),
  and the entry of `AccimSimulationVerifier` of `TODO.md` has the differences between the checks of the function and
  of the class. Four tests (six cases: that of the limiter of the drift and those of the long-term discomfort)
  asserted that `verify_accim_simulation` had no mismatch at all in simulations of the sample model, when check 1
  skipped its zones: they assert it now of the other checks.
- Files: `accim/utils/verification.py`, `tests/core/test_verification.py`, `tests/core/test_drift_limiter.py`,
  `tests/core/test_long_term_discomfort_counters.py`, `docs/source/4_detailed use.md` (4.6.1), `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§56), `TODO.md`, `notes/questions.md`, `notes/decisions.md`, `notes/work-log.md`,
  `notes/INFORME_SESION_v1.2.0_2026-11-12_4.md` (an addendum).
- Verification: `tests/core/test_verification.py`: 18 passed, with its six new tests: the key and the variable of a
  column; the closest column, with `Block1:Zone1` and `Block1:Zone10`; check 1 and check 2 with made-up outputs of the
  sample model, whose two zones and six windows the code before the fix skips with warnings (run with the module of
  the commit before, loaded from a file); and, with EnergyPlus 25.1, check 1 of 1 and 2 July, whose mismatches are
  the timesteps of the CSV file in which a zone is cooled and above its setpoint by more than 0.1 °C, and both checks
  and `AccimSimulationVerifier` (which raised a `ValueError` before) with 29 April to 1 May in mixed mode. The
  fourteen test files that use the module of the verification, with the four tests whose assertion changes: 400
  passed (16 min 54 s). What the checks report, measured with scripts of the session (the sample model in Seville):
  check 1, with the hourly outputs of the weeks of January and July of the try-runs of F3 (fixed setpoints, EN
  16798-1 and ASHRAE 55), 6 to 77 of the 168 hours of each zone, in which the cooling coils give 86 to 99 % of their
  largest output of the week and the zones are 0.2 to 1.2 K above their setpoint on average; and none in the week of
  29 April in mixed mode (timestep outputs). Check 2 of the function in that week: 213 mismatches of the six windows
  (12 or 13 timesteps of each one with the HVAC system on, 21 or 23 with the zone at or below 20 °C, and 1 with it at
  or above the cooling setpoint), and none of `AccimSimulationVerifier` in the 42 or 45 timesteps of each window that
  it checks. The documentation builds with the warnings of the baseline, and the changed files compile with Python
  3.9.
- Next step: the decision of the author on what checks 1 and 2 report (`notes/questions.md`, 2026-11-13), and one
  implementation of them for the function and the class (`TODO.md`).

### 2026-11-12
#### [done] The final checks and the report of session 4 (branch `v1.2.0`)
- Context: the last step of the implementation session of the decisions of 2026-11-12: the checks of the whole
  repository with all its tasks together, and the report of the session, as in the review sessions.
- Changes: `notes/INFORME_SESION_v1.2.0_2026-11-12_4.md` (the tasks and their commits, the deviations and why, the
  entries of `TODO.md`, the choices and the open question, the tests and the backend comparisons, what is left to the
  author, and the environment). The entry of the backends of `TODO.md` has the three things that were checked and
  discarded while its cause was looked for. No code changes.
- Files: `notes/INFORME_SESION_v1.2.0_2026-11-12_4.md` (new), `notes/work-log.md`, `TODO.md`, `DEVLOG.md`.
- Verification: on the code of `f808f24`, in a temporary worktree: `py -m pytest tests/core -q -p no:cacheprovider`,
  1615 passed and 2 skipped (EnergyPlus 26.1; the jar of the Future Weather Generator), no failure, in 34 min 29 s;
  `py -m pytest tests/parametric_and_optimisation -q -p no:cacheprovider`, 520 passed. On `aa4931c`, which changed
  one test after them: `tests/core/test_jpn_aqilah2025.py`, 31 passed, and the golden master, 35 passed
  (byte-identical). The documentation build after the last change of the documentation: the warnings of the baseline
  (no new one, none gone). The 45 Python files changed since `f3f9eb5` compile with Python 3.9.
- Next step: for the author, the open question of the validation study (`notes/questions.md`), the message to Ruiji
  Sun, the weather file of the humid climate and a model of the study, the jar of the Future Weather Generator and
  the issue for EnergyPlus; the review of Claude Science; and the entries of `TODO.md` (one P1 left: check 1 of
  `verify_accim_simulation`).

#### [done] Both backends in the test of A24, and a finding: they differ in their last digits with the models of `add_accis_to_idf` (branch `v1.2.0`)
- Context: in the final checks of the session, the definition of done of A24 (both backends when the EMS code
  changes) was read again: its EnergyPlus test, a zone switched by hand to comfort standard 23 in a model of
  `add_accis_to_idf`, ran with the EMS backend only.
- Changes: the test also runs the model with the backend of the Python API and compares both CSV files. They are not
  identical: the EMS outputs and the setpoints of the thermostats (their schedule values, the only inputs of accim to
  EnergyPlus) are, in every timestep, but the other outputs differ in their last digits. It is not of A24 nor of this
  session (the same numbers with the code of `f3f9eb5`), and it happens with every model of `add_accis_to_idf`, the
  not edited one too, and not with the output IDFs of `AddAccis`, which are those that the tests of both backends
  compare. The test compares the EMS outputs and the schedule values exactly, and the other outputs within 1e-6;
  section 4.9 of the detailed use says it, beside the known case of the thermostats of the PMV; `TODO.md` has a P2
  entry for its cause, which was not found. No code of the package changes.
- Files: `tests/core/test_jpn_aqilah2025.py`, `docs/source/4_detailed use.md` (4.9), `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§55), `notes/work-log.md`.
- Verification: `tests/core/test_jpn_aqilah2025.py`: 31 passed (EnergyPlus 25.1). The measurements, with scripts of the
  session (1 and 2 July of the sample model in Seville, both backends in each case): `add_accis_to_idf` with `vrf_ac`
  and timestep outputs, not edited and with zone 1 edited to comfort standard 23 (comfort modes 0 and 3) and to
  comfort mode 0 of INT EN16798; with hourly outputs; and with `vrf_mm`: 24 to 35 of the 99 or 110 outputs differ, up
  to 5e-10 K, 2e-6 W and 5e-3 J (1.5e-7 of the value at most), and none of the 57 or 68 EMS outputs and schedule
  values. With the warm-up days and the design days reported, the first difference is in the first timestep of the
  first design day, and no EMS output differs in the whole file. The not edited model and that with comfort mode 0,
  with the code of `f3f9eb5` (a worktree): the same numbers. The output IDF of `AddAccis` (`vrf_ac`, INT EN16798), 1
  and 2 July and 1 and 2 January: identical files. The documentation builds with the warnings of the baseline, and
  the test file compiles with Python 3.9.
- Next step: the report of the session.

#### [done] The script of the simulations of the validation study of F3; the study itself stays in `TODO.md` (branch `v1.2.0`)
- Context: the decisions of 2026-11-12 (`notes/decisions.md`, decision 13) made the choices that the design of the
  study of the proposal of block F left open (the static references, the clothing insulation by season, the air
  speeds, the climates), as the position of the author, to be agreed with Ruiji Sun before its simulations; the entry
  of `TODO.md` asked for the simulations of the study with them.
- Changes: `tools/indoor_adaptation_study.py` makes the model of each case from a model with the ACCIS (fixed
  setpoints of 20 and 26 °C; EN 16798-1 and ASHRAE 55; the causal SET model with the clothing by season, with the
  dynamic clothing model and with air speeds of 0.6, 0.9 and 1.2 m/s in the hours of the fans of the cooling season;
  and the limiter of the drift at 0.25, 0.5 and 1.0 K/day over the adaptive standards and over the causal SET model
  with the dynamic clothing model, at 0.1 m/s and with the three air speeds: 26 cases), simulates them with the
  backend of the API and writes `indicators.csv` (the energy, the long-term discomfort with the seasonal range of EN
  16798-1, and the indicators of the adaptation to the indoor climate, with the reference SET and the inputs of the
  occupants of each model, and with the Pierce SET). Section 4.7.6 of the detailed use has the decided choices and
  points to the script. Not done (the entry of `TODO.md` stays, with what is left): the simulations of the study, a
  year of each case in each climate; the hot and humid climate; the static reference of the PMV setpoints, whose
  models have no outputs of the ACCIS for the indicators; the years 2050 and 2080; and a model of the study (the
  sample model is a test model). The try-runs showed two things of the design of cases (iv) and (v), which are an
  open question now (`notes/questions.md`, with their numbers and the options): the air speed of the fans raises the
  heating setpoint of the causal SET model as well as the cooling one (its hook converts both limits of the band with
  the air speed of the People objects), and the limiter of the drift, which keeps every timestep within its rate of
  the mean of the setpoints of the occupied timesteps of the day before, acts on the setpoints of a hook within the
  day and in the unoccupied hours more than on the drift between days; section 4.2.7 of the detailed use says so now.
- Files: `tools/indoor_adaptation_study.py` (new), `tools/README.md`, `docs/source/4_detailed use.md` (4.2.7 and
  4.7.6), `CAMBIOS_CODIGO_v1.2.0.md` (§54), `TODO.md`, `notes/questions.md`, `notes/decisions.md`,
  `notes/work-log.md`.
- Verification: no tests (a tool of `tools/`, as `compare_backends.py`). The script was run with EnergyPlus 25.1 and the
  sample model in Seville (`Seville_Present.epw`): three cases for 15-17 July first; its first 23 cases for 8-14
  January (207 s with 8 processes) and for 15-21 July (174 s); the three cases added afterwards (the limiter over the
  causal SET model at 0.1 m/s), with `iii_dynamic`, for both weeks (43 and 41 s with 4 processes); and two cases for
  three days after the last edits. No simulation failed; each week has 120 occupied hours, and every row has every
  indicator (the limited hours, in the cases with the limiter only). `iii_dynamic` gives the same row in both runs;
  in January, the cases (iv) are equal to `iii_dynamic` (the air speeds are those of the cooling season), those of
  the limiter over (iv) to those over `iii_dynamic`, and those over (ii) to (ii) (no limited hour). In July: the
  fixed setpoints, 3554 kWh of the cooling coils and all the occupied hours within the causal band; EN 16798-1,
  1782 kWh and 49.2 % of them (43.3 % with the Pierce SET); the causal SET model with the dynamic clothing model,
  2375 kWh and 59.2 % (54.2 %), and with 0.6 m/s, 2082 kWh and all of them. They are numbers of a test model, not
  results of the study: in July, 91 of the 120 occupied hours of the fixed setpoints are outside them (its VRF system
  does not hold 26 °C). The open question comes from these runs: with 1.2 m/s, the heating coils give 10.6 kWh in the
  week of July, and 343.6 kWh with the limiter at 0.25 K/day, 268.3 of them in the unoccupied hours. The script
  compiles with Python 3.9, and the documentation builds with the warnings of the baseline (in a temporary worktree
  with a copy of the working tree).
- Next step: the final checks and the report of the session; then, with the author, the open question, the message
  to Ruiji Sun, the weather file of the humid climate and the model of the study.

#### [done] The seasonal range of EN 16798-1 for the long-term discomfort, and the limitation of the constant one (A15; branch `v1.2.0`)
- Context: finding A15 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decision 5):
  `long_term_range=('en16798', category)` takes the minimum of the heating season (about 1.0 clo) and the maximum of
  the cooling season (about 0.5 clo) of Table B.2 as a constant range of all the timesteps, so it counts as
  comfortable the summer hours that are too cold and the winter hours that are too warm within it.
- Changes: the documentation and the docstrings say so (option (i)), and point to the overcooling indicator. Option
  (ii): `long_term_range=('en16798_seasonal', category, building_type)` takes the ranges of the heating and cooling
  seasons of EN 16798-1:2019, Table B.5 (`accim.constants.EN16798_TABLE_B5`, read in UNE-EN 16798-1:2020, p. 54), by
  the running mean outdoor temperature of CEN 15251 of EnergyPlus of each timestep (the sensor `RMOT`): the heating
  season below 10 °C, the cooling season above 15 °C, and between them the lower limit of the first one and the upper
  limit of the second one (`EN16798_SEASON_RUNNING_MEANS`). `accim.sim.ems.long_term_discomfort` has `SeasonalRange`
  and `seasonal_lines()`, and the programs `CountLongTermDiscomfort_<zone>` set the limits of each timestep in local
  variables; check 6 of `verify_accim_simulation` follows them; and
  `accim.data.postprocessing.long_term_discomfort` has `range_limits()` and `table_indicators(...,
  long_term_range=None, running_mean=None)`. Without `long_term_range`, or with `'en16798'`, the output IDFs do not
  change.
- Files: `accim/constants.py`, `accim/sim/ems/long_term_discomfort.py`,
  `accim/data/postprocessing/long_term_discomfort.py`, `accim/utils/verification.py`, `accim/sim/accis.py` and
  `accim/parametric_and_optimisation/main.py` (docstrings), `tests/core/test_long_term_discomfort_counters.py`,
  `tests/core/test_long_term_discomfort.py`, `docs/source/4_detailed use.md` (4.2, 4.2.6, 4.6.1, 4.7.4 and 4.10),
  `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§53), `TODO.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_long_term_discomfort_counters.py` and `tests/core/test_long_term_discomfort.py` (the
  eight ranges of Table B.5, typed from the standard, and their errors; the program of a zone with the Erl interpreter
  against the functions of D1, with ten pairs of running mean and temperature; `range_limits`; the model of
  `add_accis_to_idf`; `table_indicators` with the constant and the seasonal range; and, with EnergyPlus 25.1 and both
  backends, 15-28 January and 12-25 March of the sample model in Seville with the ranges of the offices of category
  II: identical results, check 6 without mismatches, two seasons in each run, and the totals of the counters equal to
  those of the functions of D1 with the running mean of the previous timestep; in January, 69.7 and 70.3 of the 120
  occupied hours of each zone are above the upper limit, against 4.8 and 19.3 above the 26 °C of the constant range).
  With the test files of the verification and of the graphical user interface, the golden master (35 passed, without
  changes) and `tests/parametric_and_optimisation`: 779 passed. The documentation builds without new warnings, and
  the changed modules compile with Python 3.9 (the tests and the build, in a temporary worktree with a copy of the
  working tree).
- Next step: the script of the validation study of F3.

#### [done] `pythermalcomfort_set` with the inputs of the occupants of the People objects (S4, option (ii); branch `v1.2.0`)
- Context: the decisions of 2026-11-12 (`notes/decisions.md`, decision 9): the indicators of the causal band with the
  SET of pythermalcomfort are those of reference, so they must take the inputs of the occupants that the hook of
  comfort standard 24 takes (those of the People objects of each zone in each timestep), not only constant values;
  cases (iii) and (iv) of the validation study need them.
- Changes: `accim.sim.comfort_hooks.people_inputs()` (the schedules of the People objects of each occupied zone) and
  `add_people_input_outputs()` (the outputs of those schedules, of the clothing insulation of the dynamic clothing
  model and of the conditions of the zones), which `accim.sim.people.add_thermal_comfort_outputs(...,
  occupant_inputs=True)` calls; `set_of_results(..., people=None)` reads the metabolic rate, the clothing insulation
  and the air speed of each row from those outputs for the hooks that read them from the People objects (a
  `ValueError` before), with the posture of each row, and `apply_set_setpoints` and `apply_sun2026_setpoints` give
  their hooks the schedules (`hook.people`); `table_indicators(..., pythermalcomfort_set='people')` (or `'people'` as
  an input of the dict, and the key `'idf'`) reads the schedules from the model of each simulation.
  `MissingOccupantInputs` (a `ValueError`) says how to request the outputs. The documentation and the docstrings of
  the hooks now say that the sensor of the mean radiant temperature reads that of the timestep itself (measured here),
  not that of the previous one.
- Files: `accim/sim/comfort_hooks.py`, `accim/sim/people.py`, `accim/data/postprocessing/indoor_adaptation.py`,
  `tests/core/test_people_set_inputs.py` (new), `docs/source/4_detailed use.md` (4.7.6, 4.9.1 and 4.9.2),
  `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§52), `TODO.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_people_set_inputs.py` (7 tests: the schedules of the People objects of a model; the
  outputs requested, also with the dynamic clothing model; `set_of_results` with each source of the clothing
  insulation, the posture and mixed inputs, and its errors; `table_indicators` with `'people'`, with the key `'idf'`
  and with a hook, and its errors; and, with EnergyPlus 25.1 and the backend of the API, a week of July with comfort
  standard 24: with the values that the sensors of the hook read, the SET of the results is that of the hook within
  0.001 K, and with those of each row, 0.012 and 0.013 K away on average and 0.14 K at most; with the rows of each
  timestep, the hours within the causal band with `'people'` are those of the hook, 27.8 and 34.3 of the 60 occupied
  hours of each zone, against 24.7 and 31.2 with the Pierce SET). With the test files of the hooks, comfort standard
  24, the indicators, E-F1, the optional outputs of `Table`, the limiter of the drift, the missing hook and the
  graphical user interface: 268 passed. The documentation builds without new warnings, and the three changed modules
  compile with Python 3.9 (the tests and the build, in a temporary worktree with a copy of the working tree).
- Next step: the seasonal range of the long-term discomfort (A15).

#### [done] The SET of pythermalcomfort is the reference of the causal band: the documentation (decision 9; branch `v1.2.0`)
- Context: the documentation and the docstrings said that the indicators of the causal band with the SET of
  pythermalcomfort were provisional until the authors of the causal model said which SET they used, and sent to a
  question of `notes/questions.md` that is answered. Decided on 2026-11-12 (`notes/decisions.md`, decision 12): the
  model takes the SET of the ASHRAE Global Thermal Comfort Database II, version 2.1, which the script of the database
  calculates with `set_tmp` of pythermalcomfort, so that is the reference SET, and the Pierce SET of EnergyPlus is
  the indicator that every model has without pythermalcomfort.
- Changes: only texts. Section 4.7.6 of the detailed use (the paragraph of the SET of pythermalcomfort: which SET is
  the reference and why, which indicators are those of reference, what stays with the Pierce SET, and the posture:
  the database calculated its SET standing and the hooks of accim sit the occupants with 1.2 met or less, 0.03 to
  0.07 K lower, so `'position': 'standing'` gives that of the database), sections 4.9.2 and 4.9.3, the docstrings of
  `accim.data.postprocessing.indoor_adaptation` and of `apply_sun2026_setpoints`, and `CHANGELOG.md`. No output or
  column changes its name, and `Table(indoor_adaptation_indicators=True)` does not change.
- Files: `docs/source/4_detailed use.md` (4.7.6, 4.9.2 and 4.9.3), `accim/data/postprocessing/indoor_adaptation.py`,
  `accim/sim/comfort_hooks.py` (docstrings), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§51), `TODO.md`,
  `notes/decisions.md`, `notes/work-log.md`.
- Verification: the documentation builds without new warnings (the same lines as the baseline of session 3), with the
  references between its sections resolved; `tests/core/test_indoor_adaptation.py`: 26 passed; the two modules whose
  docstrings change compile with Python 3.9 (the build and the tests, in a temporary worktree with a copy of the
  working tree).
- Next step: the inputs of the occupants of the People objects in `pythermalcomfort_set` (S4, option (ii)).

#### [done] `drift_mode='window'` is an experimental mode, with a warning; `'rate'` is the recommended one (A8; branch `v1.2.0`)
- Context: finding A8 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decision 4): the
  window clips both setpoints to T_rm_in ± delta, and T_rm_in is the running mean of the operative temperature of
  the zone itself, so the band between the setpoints is `delta_heat` + `delta_cool` at most (2 K) and the heating or
  the cooling run to keep the zone within about 1 K of its own recent mean. It is decision 6 of the author as it was
  implemented, not an error; it is not redefined in accim 1.2.0.
- Changes: `accim.sim.ems.drift_limiter.WINDOW_WARNING` and `accim.sim.accis._warn_window_drift_mode`: `AddAccis` and
  `modify_accis` warn (`UserWarning`), once in each call, when a zone gets `drift_mode='window'` (in the arguments or
  in `zone_arguments`), after the checks of the arguments. The docstring of the module, section 4.2.7 of the detailed
  use, the table of the parameters of the parametric module and `CHANGELOG.md` say that the window is experimental
  and `'rate'` the recommended mode, with the measurements of the finding, made again: in the sample model in Seville
  (INT EN16798, category II, comfort mode 3), the heating coils use 42 814, 32 488 and 4464 kWh in January, April and
  July with the window, instead of 19.7, 125.9 and 10.4 kWh, and the VRF system 32 654, 21 715 and 11 709 kWh of
  electricity instead of 9918, 7817 and 8249 kWh; the rate (0.5 K/day) changed the setpoints by about 0.2 K on two
  Mondays of April and one of July (the finding had it equal to no limiter).
- Files: `accim/sim/ems/drift_limiter.py`, `accim/sim/accis.py`, `tests/core/test_drift_limiter.py`,
  `docs/source/4_detailed use.md` (4.2.7), `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§50), `TODO.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_drift_limiter.py` (17 tests: the warning, once in each call of `modify_accis` and of
  `AddAccis`, also with `zone_arguments`, and not with `'rate'`, nor for the zones that keep the window, nor when the
  arguments are not valid; and April with EnergyPlus 25.1, without the limiter, with the window and with the rate:
  the energy of the coils within 0.01 kWh, the mean band and the mean heating setpoint within 0.001 K, and the hours
  limited). With the test files of the indicators of the indoor adaptation, the limits of the setpoints, the graphical
  user interface and the parameters of the limiter of the parametric module: 229 passed. The measurements of January
  and July are those of a script of the session (nine simulations of a month: each month without the limiter, with
  the window and with the rate), not of a test. The two changed modules compile with Python 3.9.
- Next step: the documentation of the reference SET of the causal band.

#### [done] `modify_accis` warns when the zones of JPN Aqilah 2025 lose the start with the weather file (A25; branch `v1.2.0`)
- Context: finding A25 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decision 8): a
  call of `modify_accis` without `epw` that writes the programs of the outdoor metric again (one that only changes the
  outdoor metric of the custom model of another zone, for instance) leaves them beginning with PMOT, and the zones of
  JPN Aqilah 2025 go from the running mean of the weather file back to the RMOT of EnergyPlus (about 21 % low on the
  first day), without the warning of RMOT and with a warning that named their `rmot_alpha` among the metrics that
  begin with PMOT, which their code no longer read.
- Changes: `modify_accis` records whether the programs of the outdoor metric began with the values of a weather file
  before its changes, and gives the warning of RMOT (with the reason) whenever the model has zones of 23 and its
  programs do not begin with them after the call; if they did not begin with them, it warns as before (when the call
  gives comfort standard 23). `set_outdoor_metric_code` leaves the metric of the zones of 23 out of the warning of the
  metrics that begin with PMOT when the programs are written without a weather file. The setpoints and the output
  IDFs do not change: only the warnings.
- Files: `accim/sim/accis.py`, `accim/sim/ems/outdoor_metric.py`, `tests/core/test_jpn_aqilah2025.py`,
  `docs/source/4_detailed use.md` (4.2, JPN Aqilah 2025), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§49), `TODO.md`,
  `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_jpn_aqilah2025.py::test_modify_accis_warns_when_its_zones_lose_the_weather_file` (the
  case of the finding: one warning of RMOT, with the reason, and that of PMOT with `rmot_7day` only; a call that does
  not touch the outdoor metric keeps the start with the weather file, without warnings; a later call without `epw`
  does not repeat the warning; `epw` gives the running mean of the weather file back; and a model whose zones are all
  of 23 gets the warning of RMOT only). The test files of JPN Aqilah 2025, the outdoor metric, IND IMAC R, the
  registry of comfort standards, the regimes, the zone arguments and `modify_accis`, the golden master (35 passed,
  without changes: only the warnings change) and `tests/parametric_and_optimisation`: 802 passed. The two changed
  modules compile with Python 3.9.
- Next step: A8 (the warning of `drift_mode='window'` and its cost in the documentation).

#### [done] A model prepared for a hook is not simulated without it in silence (A4; branch `v1.2.0`)
- Context: finding A4 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decision 3): a
  model prepared by `apply_athb_setpoints`, `apply_set_setpoints` or `apply_sun2026_setpoints` (the programs
  `ApplyHookSetpoints_<zone>`) that was simulated without the hook (the EMS backend of `run_ep`, its default, or the
  backend of the API without it) ran with the setpoints of the comfort standard of its zones and the outputs of the
  hook at 0, without an error or a warning.
- Changes: `accim.sim.ems.hook_setpoints` has `hook_zones_of_file()` (the zones with that program, from the text of
  an IDF file), `missing_hook_message()` and `MissingHookWarning`; `run_ep` raises a `ValueError` with the EMS backend
  that names the models of the folder prepared for a hook, before any simulation; `run_simulation` warns
  (`MissingHookWarning`) when such a model gets no hook in `before_programs`, and `run_simulations` (also through
  `run_ep(backend='api')`) once for all its models. The models simulated out of accim still run without the hook
  (documented); the optional EMS output of the finding is not added.
- Files: `accim/sim/ems/hook_setpoints.py`, `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`,
  `tests/core/test_missing_hook.py` (new), `tests/core/test_sun2026_set.py`,
  `tests/core/test_table_optional_outputs.py`, `docs/source/4_detailed use.md` (4.9.1 and 4.9.3), `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§48), `TODO.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_missing_hook.py` (5 tests: the message, the zones of an IDF file, the `ValueError` of
  `run_ep` before anything runs, and the warning of `run_simulation`, `run_simulations` and `run_ep(backend='api')`,
  once in each call), `tests/core/test_sun2026_set.py` (with EnergyPlus 25.1: `run_ep` raises with the EMS backend for
  the model of comfort standard 24, the backend of the API warns without the hook, and both backends still give the
  same results without it) and `tests/core/test_table_optional_outputs.py` (its simulation of the model with the
  ATHB, now with the backend of the API and the hook): 45 passed. The whole suite of `tests/core` ran with these
  changes (the run of the entry of A24 below): the other 18 test files that call `run_ep`, `run_simulation` or
  `run_simulations` passed. The three changed modules compile with Python 3.9.
- Next step: A25 (the warning of RMOT in `modify_accis`).

#### [done] E-F1 measured again: the SET of EnergyPlus (Pierce) against that of pythermalcomfort, by activity level (A1 and A2; branch `v1.2.0`)
- Context: findings A1 and A2 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decisions
  1 and 2): the Pierce model of EnergyPlus converts the activity level with 1.8258 m² (the hooks of accim, with 1.8
  m²), and its code has no term of the activity in the convective coefficient of the real environment, so the
  measurement of E-F1, made with the 110.7 W/person of the sample model, held near 1 met only.
- Changes: no code of accim changes (the hooks keep 1.8 m²). `tests/core/test_pierce_set.py` is written again with
  the activity level as its parameter (110.7, 115 and 126 W/person: three simulations of a year, run at the same
  time, each one in its folder), both conversions (1.8 and 1.8258 m²) and both postures; it also checks that the
  difference grows with the activity level, and that without the term of the activity in the real environment of
  pythermalcomfort (a copy of its source 4.8.1 with that condition disabled) it is 0.05 to 0.06 K at the three levels.
  Standing, with the conversion of the Pierce model, the SET of pythermalcomfort is 0.058, 0.331 and 0.966 K below
  that of EnergyPlus on average (1.04, 1.08 and 1.19 met); the conversion of accim changes it by 0.01 to 0.02 K. The
  comments of `PMV_BODY_SURFACE_AREA` and `MET_ACTIVITY_LEVEL` and the docstring of
  `accim.data.postprocessing.indoor_adaptation` say which models of EnergyPlus take 1.8 m², and give the differences
  by activity level. The documentation (sections 4.9.2, 4.9.3 and 4.7.6) and `CHANGELOG.md` give the table by activity
  level and what the code of EnergyPlus does against its Engineering Reference; `notes/decisions.md` has all the
  values; and `notes/BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md` is the draft of the issue for the repository
  of EnergyPlus, which the author posts (it asks which behaviour is intended: the program of the SET of ASHRAE
  55-2017 that the code cites is not in the library).
- Files: `tests/core/test_pierce_set.py`, `tests/core/test_indoor_adaptation.py` (the call of its helper),
  `accim/constants.py`, `accim/sim/comfort_hooks.py`, `accim/data/postprocessing/indoor_adaptation.py` (comments and
  docstrings), `docs/source/4_detailed use.md` (4.7.6, 4.9.2 and 4.9.3), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`
  (§47), `TODO.md`, `notes/decisions.md`, `notes/work-log.md`,
  `notes/BORRADOR_issue_EnergyPlus_SET_Pierce_2026-11-12.md`.
- Verification: `tests/core/test_pierce_set.py`: 6 passed with EnergyPlus 25.1 and pythermalcomfort 4.8.1 (the three
  simulations of a year: the 24 measured cases within 0.001 K, the growth of the difference with the activity level,
  and the difference without the term of the activity), and `tests/core/test_indoor_adaptation.py`, which calls its
  helper: 26 passed. The convective coefficient and the body surface areas of EnergyPlus were read in its sources (the
  tag `v25.1.0`: `ThermalComfort.cc`, `ThermalComfort.hh` and `occupant-thermal-comfort.tex` of the Engineering
  Reference). The changed modules compile with Python 3.9, and the documentation builds without new warnings.
- Next step: A4 (the error and the warning when a model prepared for a hook is simulated without it).

#### [done] The static setpoints of JPN Aqilah 2025 in every zone of the models with its code (A24; branch `v1.2.0`)
- Context: finding A24 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decision 7): in
  the models with the EMS code of all the comfort standards (`add_accis_to_idf`), a zone switched to comfort standard
  23 by editing `set ComfStand = 23` in its program `SetInputData_<zone>` stopped EnergyPlus in the warm-up
  ("Variable = 'STATICACST' used in expression has not been initialized"), since only the zones of 23 had the inputs
  `StaticAHST` and `StaticACST`.
- Changes: `accim.sim.ems.static_setpoints.set_static_setpoint_inputs(idf, enabled=True)` gives every zone the two
  inputs that it lacks, with their defaults (20.0 and 28.0 °C), in the place of the inputs of the zones, or removes
  them from the zones whose comfort standard does not use them; `set_static_setpoint_variables` calls it (with the
  code of 23, every zone has them; without it, none), so `add_accis_to_idf`, `AddAccis`, `modify_accis` and the
  parametric module follow. The output IDFs of `AddAccis` without the code of 23 do not change.
- Files: `accim/sim/ems/static_setpoints.py`, `tests/core/test_jpn_aqilah2025.py`, `tests/core/test_zone_arguments.py`,
  `tests/core/test_modifyaccis_setast.py`, the golden files `s01` to `s06` and `s09`,
  `tests/core/golden_master/README.md`, `docs/source/4_detailed use.md` (4.2 and 4.2.1), `CHANGELOG.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§46), `TODO.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_jpn_aqilah2025.py`, `tests/core/test_zone_arguments.py` and
  `tests/core/test_modifyaccis_setast.py`: 71 passed, with EnergyPlus 25.1 for the zone switched by hand (a model of
  `add_accis_to_idf` whose zone 1 gets only `ComfStand = 23`, `CAT = 80` and `ComfMod = 0` runs two days of July with
  setpoints of 20 and 28 °C, and the other zone keeps the adaptive setpoints of INT EN16798; with the commit before
  the change, in a temporary worktree, the test fails with the error of EnergyPlus). The golden master: only `s01` to
  `s06` and `s09` change, two added lines in each program `SetInputData_<zone>` (`set StaticAHST = 20.0` and
  `set StaticACST = 28.0`), compared line by line before writing them again; 35 passed. The whole suite of
  `tests/core`, run with the working tree of that moment, which also had the changes in progress of the next tasks
  (A4 and E-F1): 1585 passed, 2 skipped and 3 failed, the three from those changes and none from this one (a helper
  of the test of E-F1 that another test calls, a wrong expectation of a new test of A4, and a test that simulated a
  model prepared for a hook with the EMS backend, which A4 no longer allows), corrected in their tasks;
  `tests/parametric_and_optimisation`: 520 passed. `accim/sim/ems/static_setpoints.py` compiles with Python 3.9.
- Next step: E-F1 measured again (findings A1 and A2).

#### [done] The thermostats get the minimum and the maximum of the setpoints with the tolerance (A19, with S1; branch `v1.2.0`)
- Context: finding A19 of the self-audit of 2026-11-11, decided on 2026-11-12 (`notes/decisions.md`, decisions 6 and
  10): where the minimum heating setpoint or the maximum cooling setpoint binds, the thermostat got the limit itself,
  so the tolerance vanished there, unlike in every other setpoint of the ACCIS and in those of the hooks, and the hour
  counters, the long-term discomfort and `report_hours_below` counted the decimals of the control as discomfort.
- Changes: `limit_program_lines` bounds `AHST` and `ACST` with `AHSTmin+AHSTtol` and `ACSTmax+ACSTtol` (exact after
  the rounding) and `AHSTnoTol` and `ACSTnoTol` with the limits, as before; `check_setpoint_limits` takes
  `setpoint_tolerance` and raises a `ValueError` when the maximum is less than twice the tolerance above the minimum
  (from `AddAccis`, with the largest tolerance of its output IDFs; `modify_accis`, in every call, also for the limits
  that the zones keep; the EMS code of `accim.utils.ems_code`; and the parameters of the parametric module);
  `thermostat_limits` gives the setpoints of the thermostats on the limits, which `warn_crossed_setpoint_limits` (S1)
  compares with those of the comfort model and names in its message; check 5 of `verify_accim_simulation` compares the
  setpoints of the thermostats with the limits with the tolerance. `compute_setpoints` and `print_setpoint_ems_code`
  follow the program. Nothing changes with `setpoint_tolerance=0`, nor in the models without limits.
- Files: `accim/sim/ems/setpoint_limits.py`, `accim/utils/verification.py`, `accim/sim/accis.py`,
  `accim/utils/ems_code.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`,
  `tests/core/test_setpoint_limits.py`, `tests/core/test_comfort_hooks.py`, `tests/core/test_sun2026_set.py`,
  `docs/source/4_detailed use.md` (4.2.3 and 4.6.1), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§45), `TODO.md`,
  `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_setpoint_limits.py` (32 tests: the lines; the Erl interpreter with tolerances of 0, 0.1
  and 0.25 K; `compute_setpoints` with and without the tolerance; the `ValueError` of twice the tolerance in
  `check_setpoint_limits`, `AddAccis`, `modify_accis`, the EMS code and the parametric module; the warning with a
  minimum that only crosses with the tolerance; and, with EnergyPlus 25.1, a winter and a summer week of Seville with
  limits of 20 and 26 °C: the thermostats are exactly at 20.1 and 25.9 °C where the limits bind, checks 4 and 5 find
  no mismatch, and the EMS and API backends give identical results). The test files of the limits, the hooks, the
  limiter of the drift, the verification, the EMS code, the preview, the graphical user interface, the long-term
  counters and the parameters of the limits: 390 passed, once the measurement of the winter week of comfort standard
  24 was made again (its zone with a minimum of 18 °C now heats to 18.1 °C: the largest hourly difference of the SET
  goes from 0.191 to 0.187 K, and the other zone is within the causal band in 58.2 of its 60 occupied hours instead
  of 56.3; the commit before the change, in a temporary worktree, gives the old values). The golden master: 35
  passed, without changes (no configuration has limits). The changed modules compile with Python 3.9.
- Next step: A24 (the static inputs of JPN Aqilah 2025 in every zone).

#### [done] Comfort standards 9 and 10, IND IMAC R 7DRM and 30DRM, read the running means of their models (branch `v1.2.0`)
- Context: the decisions of 2026-11-12 (`notes/decisions.md`, decision 11) correct in accim 1.2.0 the running means of
  comfort standards 9 and 10, which the review of Claude Science of 2026-11-11 found swapped (Rawal et al., 2022,
  Building and Environment 219, 109187: model A with the 7-day running mean and model B with the 30-day one, both
  simple means), and the sign of the heating setpoint of comfort mode 1 of 9 out of its applicability limits. The
  first task of the implementation session of those decisions (Claude Code, autonomous, asked by the author).
- Changes: comfort standard 10 reads `PMOT` in its setpoints, `CountHours_<zone>` and `SetVST` (they read `RMOT`).
  Comfort standard 9 reads `Tout_metric`, the arithmetic mean of the daily means of the 7 previous days that the EMS
  code of the outdoor metric of the custom model calculates (`'ndrm'` with 7 days): `BUILT_IN_METRICS`,
  `built_in_metric()`, `own_metric_inputs()`, `left_metric_inputs()` and `DEFAULT_METRIC_INPUTS` in
  `accim.sim.ems.standard_lines`; its branches of `CountHours` and `SetVST` in `BUILT_IN_BRANCHES[9]`; its zones get
  the inputs of its metric and the model the code (`input_values`, `uses_outdoor_metric`,
  `_set_built_in_metric_inputs` in `set_outdoor_metric_code`, `modify_accis`, `modify_ComfStand` of the parametric
  module), beginning with the weather file or, without it, with PMOT and the warning of the outdoor metrics of the EMS;
  a zone that leaves 9 gets `'pmot'` again and the model loses the code if no zone needs it. The heating setpoint of
  comfort mode 1 of 9 out of the limits takes the minus sign. `get_setpoint_ems_code` and
  `get_setpoint_ems_programs` have the programs of the outdoor metric of 9 (and a comment with its metric),
  `compute_setpoints` runs them (`attrs['metric']` is `'ndrm'`), `verify_accim_simulation` checks them (check 4), and
  the temperature table of `Table` takes `Tout_metric (°C)` for 9 and the running mean of ASHRAE 55 for 10. The models
  of earlier versions of accim keep their code (those before 0.8 get the subprograms of 9 with `PMOT`). The choices
  that the decision does not cover are in `notes/decisions.md` (the implementation of the decisions of 2026-11-12).
- Files: `accim/sim/ems/standard_lines.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/setpoint_lines.py`,
  `accim/sim/ems/outdoor_metric.py`, `accim/sim/ems/inputs.py`, `accim/sim/accis.py`, `accim/sim/preview.py`,
  `accim/utils/ems_code.py`, `accim/data/postprocessing/main.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/gui/forms.py`, `accim/gui/app.py`,
  `tests/core/test_imac_r.py` (new), `tests/core/test_comfort_standard_code.py`,
  `tests/core/test_comfort_standard_registry.py`, `tests/core/test_table_columns.py`, the golden files of the golden
  master, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§44), `TODO.md`,
  `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_imac_r.py` (32 tests: the lines; `compute_setpoints` of 9 against the mean of the 7
  previous days of the weather file from 1 January, 8 January and 1 July, within 1e-9 K, and of 10 against PMOT; the
  start with PMOT; the sign; `AddAccis` and `modify_accis`; a zone edited by hand; and, with EnergyPlus 25.1, check 4
  of `verify_accim_simulation` without mismatches for 9 with and without the weather file and for 10, and the EMS and
  API backends with identical results for 9, with and without the weather file, and for 10). `py -m pytest tests/core
  -q -p no:cacheprovider` without the golden master: 1536 passed, 2 skipped and 3 failed; the three pass when run
  again: two fixed the old chains (`test_comfort_standard_registry.py` and `test_table_columns.py`, changed with this
  task), and the third (`test_energyplus_reads_the_clothing_insulation_of_a_function`) ran EnergyPlus in the working
  folder at the same time as three simulations of the measurement of E-F1 of this session, which wrote there the files
  of ExpandObjects. `tests/parametric_and_optimisation`: 520 passed. The golden master: 21 of its 31 configurations
  change, compared line by line before `--update-golden` (the output IDFs of 9 and 10 in `b01` and `b03`; the line
  `elseif ComfStand == 1 || ComfStand == 10` of `SetVST`, now `elseif ComfStand == 1`, in the models in mixed mode; and
  the chains and subprograms of 9 and 10 in `s01` to `s06` and `s09`), and it passes again (35 passed). The
  documentation build (with the pandoc of `pypandoc_binary` on the `PATH`): the same distinct warnings as the baseline
  of session 3. The changed modules compile with Python 3.9. With `Seville_Present.epw` and a year, the mean of the 7
  previous days is up to 5.15 K from PMOT (1.64 K on average), and PMOT up to 4.11 K from RMOT from day 22 (1.47 K on
  average), so the comfort temperatures of 9 and 10 change by up to 2.0 and 1.7 K (0.6 K on average).
- Next step: the next tasks of `TODO.md` (A19 with S1, A24, A25, A4, A8, E-F1, the documentation of the reference SET,
  and the P2 ones); the line 0.078·T + 23.25 is still to be checked in the National Building Code of India 2016 (a P2
  entry of `TODO.md`).

#### [done] The decisions on the six questions left open after session 3, taken for the author (branch `v1.2.0`)
- Context: after session 3, `notes/questions.md` had six open entries (the eight findings of the self-audit of session
  2 that needed a decision of the author, the details of tasks S4 and S1, comfort standards 9 and 10, and the two
  questions of F3 that waited for the author with Ruiji Sun). On 2026-11-12 the author delegated all of them to Claude
  Code, and said where the papers are on the server.
- Changes: none in the code, the tests or the documentation. `notes/decisions.md`: the entry of 2026-11-12, with what
  was checked in the sources and the six entries moved from `notes/questions.md` with their verdicts (A1 (i); A2 (i)
  and (ii); A4 (ii); A8 (i) and (iii); A15 (i) and (ii); A19 (ii); A24 (ii); A25 (i); S4 accepted, with option (ii)
  added; S1 accepted, with the change of A19; comfort standards 9 and 10 corrected in 1.2.0; the SET of
  pythermalcomfort as the reference of the causal band; both static references of the validation study), and notes in
  the status of the entries of 2026-11-10 and 2026-11-11 that they change (F3, F2, E-F1, G4, G5 and the verdicts of
  2026-11-11). `notes/questions.md`: no open question. `TODO.md`: the entries of comfort standards 9 and 10 and of
  E-F1 with what was decided, that of the validation study with its choices (not blocked any more, but for the future
  weather files), eight new entries (A19 with S1, A24, A4, A8, A25, the documentation of the reference SET, the
  inputs of the People objects in `pythermalcomfort_set`, A15) and that of the message of the author to Ruiji Sun;
  the entry of CIBSE TM52 and TM59 moved to `ROADMAP.md` (R-07).
- Files: `notes/decisions.md`, `notes/questions.md`, `TODO.md`, `ROADMAP.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the sources read on the server on 2026-11-12: Sun, Brager & Schiavon (2026) and Sun et al. (2024),
  Rawal et al. (2022), UNE-EN 16798-1:2020 (Tables B.2, B.4 and B.5) and UNE-CEN/TR 16798-2:2019 (Table B.4, 7.2.2,
  Annex D), `ThermalComfort.cc` of EnergyPlus 25.1 (the body surface area and the convective coefficient of its Pierce
  model), the script that makes version 2.1 of the ASHRAE Global Thermal Comfort Database II (its column `set`, with
  `set_tmp` of pythermalcomfort) and the notebook of the paper of 2024 (which reads that column), pythermalcomfort
  4.8.1 (`two_nodes_gagge.py`, and the SET at 1.0 to 1.2 met with and without the term of the activity of the
  convective coefficient: 0.16 and 0.40 K at 1.1 and 1.2 met with 0.5 clo, 0.06 and 0.16 K with 1.0 clo), and the code
  of accim of each finding. No test run: nothing but notes changed.
- Next step: the tasks of `TODO.md` (P1 first: comfort standards 9 and 10, A19 with S1, A24, A4, A8, A25, E-F1
  measured again, the documentation of the reference SET), in the next implementation session; the review of Claude
  Science of sessions 2 and 3 (the v05), which can contrast these decisions; for the author, the message to Ruiji Sun,
  the jar of the Future Weather Generator and, after E-F1, the issue for EnergyPlus.

### 2026-11-12
#### [done] The tests that need pythermalcomfort, with numba again on the server (branch `v1.2.0`)
- Context: the final checks of session 3 left 19 failed and 12 skipped tests of `tests/core` because Windows Smart App
  Control blocked the DLLs of numba 0.68.1 on the server (the report
  `notes/INFORME_SESION_v1.2.0_2026-11-11_3.md`, sections 2 and 5), to be run again where numba loads. The author
  turned Smart App Control off on 2026-11-12.
- Changes: none in the code or the tests. `TODO.md`: the entry of E-F1 measured again (A1, A2) is not blocked any
  more, and the context of the entry of the tests that fail instead of skipping without numba; `notes/questions.md`:
  A1 and A2 can be measured on the server; the report: an addendum to section 5, and its sections 3, 6 and 7 point
  to it.
- Files: `TODO.md`, `notes/questions.md`, `notes/INFORME_SESION_v1.2.0_2026-11-11_3.md`, `DEVLOG.md`,
  `notes/work-log.md`.
- Verification: on `bf05404` (the code of `7cb4058`), with numba 0.68.1 and pythermalcomfort 4.8.1: the five test
  files that need them (`test_comfort_hooks.py`, `test_sun2026_set.py`, `test_drift_limiter.py`,
  `test_indoor_adaptation.py`, `test_pierce_set.py`), 99 passed (7 min 36 s); `py -m pytest tests/core -q -p
  no:cacheprovider`, 1542 passed and 2 skipped (EnergyPlus 26.1; the jar of the Future Weather Generator), no failure
  (29 min 34 s). The 19 failures were the environment only. Smart App Control had been on since 2026-11-03 at least;
  numba, installed on 2026-11-10, loaded that day and was blocked file by file from 2026-11-11 at 17:23 (the verdict
  of the reputation service of Microsoft changes with time).
- Next step: the review of Claude Science of sessions 2 and 3 (the v05); the answers of the author
  (`notes/questions.md`); the `TODO.md` entries of A1 and A2 (E-F1 measured again) and of the tests that skip
  without numba.

### 2026-11-12
#### [done] The final checks and the report of session 3 (branch `v1.2.0`)
- Context: §8 of `notes/COPILOT_SIGUIENTE_SESION.md`: the whole suites, the golden master, the documentation build, the
  compilation with Python 3.9, and the report. The session of GitHub Copilot stopped on 2026-11-11 (its monthly quota)
  with every task committed and pushed (`7cb4058`), the report drafted and the suite of `tests/core` still running;
  the report was completed on 2026-11-12 with Claude Code, from the logs of those checks.
- Changes: `notes/INFORME_SESION_v1.2.0_2026-11-11_3.md` (new): the tasks and their commits, the deviations, the
  entries of `TODO.md`, the provisional decisions, the tests and the comparisons of the backends, the blocked items,
  the environment and the self-audit (the findings by severity, those fixed and those left open). No code changes.
- Files: `notes/INFORME_SESION_v1.2.0_2026-11-11_3.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: on `7cb4058`, `py -m pytest tests/core -q -p no:cacheprovider`: 1511 passed, 19 failed, 14 skipped
  (22 min 43 s); `py -m pytest tests/parametric_and_optimisation -q -p no:cacheprovider`: 520 passed; the golden
  master, 35 passed (byte-identical); the documentation build, succeeded with the 47 warnings of session 2 (the file
  of warnings is identical); the 9 modules of accim changed in the session compile with Python 3.9. The 19 failures
  are tests of session 2, not changed, that need `pythermalcomfort.models`, which cannot be imported on the server
  since 2026-11-11 (Windows Smart App Control blocks the DLLs of numba 0.68.1); 12 of the skipped ones too. With a
  pure-Python stand-in of numba on the `PYTHONPATH` of the test processes (the appendix of the report; nothing
  installed, no setting changed), the five test files that hold them pass: 99 passed, none skipped; it does not check
  the compiled code of numba nor its behaviour in the callbacks of EnergyPlus.
- Next step: the review of Claude Science of sessions 2 and 3 (the v05); the answers of the author
  (`notes/questions.md`); the tests that need pythermalcomfort run again on a computer where numba loads (and the
  `TODO.md` entry that makes them skip where it does not).

### 2026-11-11
#### [done] The findings of the self-audit of session 2 left to the author, in notes/questions.md and TODO.md (branch `v1.2.0`)
- Context: §7 of `notes/COPILOT_SIGUIENTE_SESION.md`: the findings whose fix needs a decision of the author, or is not small, go to `notes/questions.md` or `TODO.md`.
- Changes: `notes/questions.md`, the entry "The findings of the self-audit of session 2 that need a decision of the author" with the options of A1 and A2 (scientific: the body surface area of 1.8258 m² of the Pierce model, and its convective coefficient without the term of the activity), A4 (a model prepared for a hook simulated without it), A8 (the window collapses the band), A15 (the constant range of EN 16798-1, Table B.2), A19 (the tolerance where the minimum or the maximum binds), A24 (the static setpoints of a zone switched to 23 by hand) and A25 (`modify_accis` without `epw` and the zones of 23); `TODO.md`, the entries of A22 and A26 (a warning, or the CSV files shifted, with EnergyPlus 9.4 and 9.6 and daylight saving time), of A1 and A2 (E-F1 measured again; blocked here by numba) and of the tests that need `pythermalcomfort.models` (skip instead of failing).
- Files: `notes/questions.md`, `TODO.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: documents only.

### 2026-11-11
#### [done] A21: the name of the CSV file of T0 of 'te_ref_nl' with a hash of its values (self-audit of session 2) (branch `v1.2.0`)
- Context: finding A21 (design) of the self-audit of session 2: the CSV file of the `Schedule:File` object of T0 (task H2) was named after the weather file only, `<epw>_outdoor_mid_range.csv`, in the folder of the model, and `write_schedule_file` rewrites it when its values change, so two weather files with the same name in other folders (present and 2050) used by models of the same folder replaced each other, and the models written first read the T0 of the other one through their absolute path. H6 had avoided it with 8 characters of the SHA-1 of the values in the name (decision 1, accepted on 2026-11-11).
- Changes: `accim.sim.ems.outdoor_metric.mid_range_file_name(epw, values=None)` gives `<epw>_outdoor_mid_range_<hash>.csv`; `_set_mid_range_schedule` uses it; `MID_RANGE_FILE_SUFFIX` is `'_outdoor_mid_range'`. Section 4.2.2 and the H2 entry of `CHANGELOG.md`. The golden master has no model with `te_ref_nl`.
- Files: `accim/sim/ems/outdoor_metric.py`, `tests/core/test_outdoor_metric.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_two_weather_files_with_the_same_name_have_their_own_files_of_t0` (two `Seville.epw` of different folders give two names, the same values the same hash, and two models of one folder read the values of their own weather file); the tests of H2 with the new name; `tests/core/test_outdoor_metric.py` 43 passed. Compiles with Python 3.9.

### 2026-11-11
#### [done] A5 and A6: the hours in the causal band of a timestep without the SET, and the order of prepare() and the API (self-audit of session 2) (branch `v1.2.0`)
- Context: findings A5 (minor) and A6 (test) of the self-audit of session 2: when the hook of the SET calculated no SET of a zone in a timestep, it did not update `HoursInCausalBand_<zone>`, a summed output, which repeated the hours of the last timestep with the SET (also in unoccupied timesteps); and no test checked that `run_simulation` calls `prepare()` of the hooks before it loads the library of the API of EnergyPlus.
- Changes: `SetSetpointHook._skipped(controller, zone)`, called when the hook calculates no SET of a zone (no value of a sensor, `zone_inputs` None, or no mean air temperature with `method='bisection'`); `Sun2026SetpointHook._skipped` sets `HoursInCausalBand_<zone>` to 0 (`SET_<zone>` and `TSV_causal_<zone>`, averaged, keep their last values). Section 4.9.3 of the detailed use.
- Files: `accim/sim/comfort_hooks.py`, `tests/core/test_sun2026_set.py`, `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_a_timestep_without_the_set_of_a_zone_has_no_hours_in_the_band` (a fake controller and a SET of the test: numba is blocked here) fails without the fix (the hours of the previous timestep, 1/6 h) and passes with it; `test_run_simulation_prepares_the_hooks_before_it_loads_the_api` (`load_energyplus_api` replaced) checks the order `prepare` of the hooks before and after the programs, then `load` (the code already did it). Compiles with Python 3.9.

### 2026-11-11
#### [done] A11 and A23: the arguments of the limiter without drift_mode, and the old names of the minimum and maximum in the plans (self-audit of session 2) (branch `v1.2.0`)
- Context: findings A11 and A23 (minor) of the self-audit of session 2: `AddAccis` ignored silently the arguments of the limiter of the drift without `drift_mode` in any zone (`modify_accis` raises a `ValueError`); `param_accis.drop_invalid_param_combinations` did not map the names of the development of 1.2.0 (`heating_setpoint_floor`, `cooling_setpoint_ceiling`), so their rule was skipped while H1 says that the old names keep working.
- Changes: `accim.sim.accis._warn_unused_drift_arguments` (a `UserWarning` from `AddAccis`, so the output IDFs do not change); the mapping of the columns of `drop_invalid_param_combinations` takes the old names (the columns of the plan are kept). Section 4.2.7, `CHANGELOG.md` (the entries of the limiter and of the minimum and maximum), the docstring of `drop_invalid_param_combinations`.
- Files: `accim/sim/accis.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `tests/core/test_drift_limiter.py`, `tests/parametric_and_optimisation/test_setpoint_limit_parameters.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_addaccis_warns_of_the_arguments_of_the_limiter_without_drift_mode` and `test_the_plans_with_the_names_of_the_development_of_accim_1_2_0` fail without the fixes ("DID NOT WARN"; the plan kept its 3 rows) and pass with them. Compiles with Python 3.9.

### 2026-11-11
#### [done] The documentation findings A14, A16, A17, A18, A20, A22, A24 and A26 of the self-audit of session 2 (branch `v1.2.0`)
- Context: findings of severity doc or minor of the self-audit of session 2 with a small and unambiguous fix in the documentation (§7 of the instructions: one commit per group of related fixes).
- Changes: A14, the docstring of `indoor_running_mean` (with timestep rows, the T_rm_in of the EMS of the limiter but for one timestep: the operative temperature shifted by one row gives it). A16, `CHANGELOG.md` and section 4.9.1: the ATHB_PMV was at most 0.25 above the cooling setpoint of the ATHB (an upper bound, which the test checks in 95 % of the occupied timesteps with the cooling coil on), not "within 0.25". A17, the signature of `apply_athb_setpoints` in `CHANGELOG.md` (`output_frequencies=None`). A18, the YAML file of Qatar (both copies), section 4.2.5, the How-to notebook of the registry and `CHANGELOG.md`: the α = 0.8 of its running mean is that of the article (Indraganti & Boussaa, 2018, equation 4, "we used the value of 0.8 in this analysis"), not a choice, and its full citation (Energy and Buildings 159, 201–212, doi:10.1016/j.enbuild.2017.10.087); the notebook was run and exported again (`docs/prepare_howto_notebooks.py run --run-dir ... --only using_comfort_standard_registry`, 63 s, 0 problems; `export --executed-dir ...`). A20, the docstring of `accim.sim.ems.erl.format_number`: the inputs of `SetInputData_<zone>` are written with `str(value)`, with an exponent for some numbers, which EnergyPlus reads too. A22 and A26, the docstring of `accim.sim.schedule_files`, sections 4.2.2 and 4.8 and `CHANGELOG.md`: with the IDDs of EnergyPlus 9.4 and 9.6 (no field Adjust Schedule for Daylight Savings), EnergyPlus shifts the `Schedule:File` objects by one hour during the daylight saving time (T0 of `te_ref_nl` of the next day in the last hour of each day; the clothing insulation of the next hour). A24, section 4.2.1: a zone switched to comfort standard 23 by editing its program needs `StaticAHST` and `StaticACST` (EnergyPlus stops otherwise); the code fix contradicts the decision of G4 and goes to `notes/questions.md`.
- Files: `accim/data/postprocessing/indoor_adaptation.py`, `accim/sim/ems/erl.py`, `accim/sim/schedule_files.py`, `accim/sample_files/comfort_standards/qat_indraganti2018_hvac.yaml`, `accim/sample_files/jupyter_notebooks/comfort_standards_registry/qat_indraganti2018_hvac.yaml` and `using_comfort_standard_registry.ipynb`, `docs/source/jupyter_notebooks/comfort_standards_registry/using_comfort_standard_registry.ipynb`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: the source of A18 checked in the text of the article (equation 4); A20 checked with EnergyPlus 25.1 (an EMS program with `set TestExpA = 5e-05*100000` reported 5, and `-1E-05*100000+2.5e+1`, 24); `tests/core/test_comfort_standard_registry.py` and `tests/core/test_indoor_adaptation.py` 69 passed, 1 skipped; the tests of the GUI with the YAML files, 4 passed. The changed modules compile with Python 3.9.

### 2026-11-11
#### [done] A9: the window of the limiter of the drift cannot be narrower than twice the tolerance (self-audit of session 2) (branch `v1.2.0`)
- Context: finding A9 (bug) of the self-audit of session 2: with `drift_mode='window'`, where both setpoints reach the limits of the window (T_rm_in − `delta_heat`, T_rm_in + `delta_cool`), the thermostats get them with the tolerance (the heating setpoint raised by it, the cooling one lowered), so with `delta_heat + delta_cool` below twice the tolerance they crossed; the arguments were accepted silently (AddAccis, modify_accis, zone_arguments, the GUI and the parametric module). B5 raises a `ValueError` for the analogous minimum not lower than the maximum.
- Changes: `accim.sim.ems.drift_limiter.check_window_width(delta_heat, delta_cool, setpoint_tolerance, where='')` raises a `ValueError`; `AddAccis` checks the default and each zone of `zone_arguments` (its own tolerance, or the largest tolerance of the output IDFs, `GenerationArguments.tolerances()`, after the prompts) before writing the output IDFs; `modify_accis` checks each zone with the window after the call (the deltas given or those of the zone, and the tolerance of the call or of the zone) before changing anything; `param_accis.drop_invalid_param_combinations` drops the rows with `drift_mode` 2 or 'window' and `delta_heat + delta_cool < 2·setpoint_tolerance` (also with the name `ASTtol`). Section 4.2.7, the limiter entry of `CHANGELOG.md`. The collapse of the band when it is all out of the window (finding A8, design) is in `notes/questions.md`.
- Files: `accim/sim/ems/drift_limiter.py`, `accim/sim/accis.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `tests/core/test_drift_limiter.py`, `tests/parametric_and_optimisation/test_drift_parameters.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_the_window_cannot_be_narrower_than_twice_the_tolerance` and `test_the_plans_drop_the_windows_narrower_than_twice_the_tolerance` fail without the fix (no `check_window_width`; the plan kept its 5 rows) and pass with it; `tests/core/test_drift_limiter.py`, `tests/parametric_and_optimisation/test_drift_parameters.py`, `tests/core/test_setpoint_limits.py`, `tests/core/test_jpn_aqilah2025.py` and `tests/core/test_custom_regimes.py`: 94 passed, 1 failed (`test_addaccis_and_modify_accis_add_the_limiter`, the `ImportError` of numba, as before). Compiles with Python 3.9.

### 2026-11-11
#### [done] A13: the source of the 22 °C of the overcooling (self-audit of session 2) (branch `v1.2.0`)
- Context: finding A13 (scientific) of the self-audit of session 2: the indicators of F3 attributed the overcooling threshold of 22 °C to Parkinson, Schiavon, de Dear & Brager (2021), *Overcooling of offices...*, Scientific Reports 11, as the proposal of block F does; that paper gives no temperature threshold. The value comes from Parkinson, de Dear & Brager (2020), Energy and Buildings 206, 109559, section 4.3.2 ("current summertime practices (~22 °C)", the typical summer setpoint of the air-conditioned offices).
- Changes: the module docstring of `accim.data.postprocessing.indoor_adaptation`, the comment of `OVERCOOLING_TEMPERATURE`, the docstring of `overcooling_hours`, the overcooling row of section 4.7.6 of the detailed use and a note in the decision "F3: the definition of the overcooling" of `notes/decisions.md` cite the 2020 paper; the value stays a design decision of the proposal (the proposals of block F, historical documents, are not changed).
- Files: `accim/data/postprocessing/indoor_adaptation.py`, `docs/source/4_detailed use.md`, `notes/decisions.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: checked in the text of both papers (extracted from the PDFs of the library by the self-audit): the 2020 paper, section 4.3.2, has "temperatures are set at around 22 °C" and "current summertime practices (∼22 °C)"; the 2021 paper has no temperature threshold. Only documentation changes, so no test fails before (a deviation from §7 of the instructions, which asks for one: a citation has none); `tests/core/test_indoor_adaptation.py` 25 passed, 1 skipped.

### 2026-11-11
#### [done] A12: the cooling season of the indicators of the adaptation to the indoor climate that goes on in the next year (self-audit of session 2) (branch `v1.2.0`)
- Context: finding A12 (bug) of the self-audit of session 2: `accim.data.postprocessing.indoor_adaptation.table_indicators` took the cooling season as `(day >= start) & (day < end)`, so a season that goes on in the next year (start after end, which the ACCIS takes, `COOLING_SEASON_LINES` of `accim.sim.ems.setast`) had no day and the overcooling indicators were 0 h and NaN %; and `Table(indoor_adaptation_indicators=True)` always takes 121–274, while section 4.7.6 said "the cooling season of the ACCIS".
- Changes: `_cooling_season(day, start, end)`: as the ACCIS, the union of both parts when the start is after the end, and no day when they are equal. The docstring of `table_indicators` and section 4.7.6 of the detailed use say it, and that `Table` takes the defaults (give the season of the simulations to `table_indicators` otherwise).
- Files: `accim/data/postprocessing/indoor_adaptation.py`, `tests/core/test_indoor_adaptation.py`, `docs/source/4_detailed use.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_the_arguments_of_the_indicators` (from 27 October to 1 May, both days of the table; to 30 April, the first one; an empty season) fails without the fix (0 h instead of 7 h) and passes with it; `tests/core/test_indoor_adaptation.py` 25 passed, 1 skipped (pythermalcomfort). Compiles with Python 3.9.

### 2026-11-11
#### [done] A3: the hook of the SET with the dynamic clothing model adds the Pierce model (self-audit of session 2) (branch `v1.2.0`)
- Context: finding A3 (bug) of the self-audit of session 2: `apply_set_setpoints(..., clo=None, method='bisection')` on a model whose People objects have the dynamic clothing model (`DynamicClothingModelASHRAE55` or `CalculationMethodSchedule`) added the sensors `SET_CloValue_<zone>` of *Zone Thermal Comfort Clothing Value*, which EnergyPlus sets up only for the People objects with the Fanger, Pierce or KSU model (ThermalComfort.cc of EnergyPlus 25.1); the models of the ACCIS with temperature setpoints have AdaptiveASH55 and AdaptiveCEN15251 only, so EnergyPlus stopped before the simulation in both backends. `apply_sun2026_setpoints` already added the Pierce model.
- Changes: `accim.sim.comfort_hooks.apply_set_setpoints`: with `clo=None` and the dynamic clothing model in a zone, the People objects get the Pierce model (`add_thermal_comfort_model`, after `_people_inputs(..., pierce=True)` checks the schedules that it needs, before changing anything) unless they all have the Fanger, Pierce or KSU model (`_needs_comfort_model`, `_CLOTHING_VALUE_MODELS`; the People:Definition objects of EnergyPlus 26.2 too). The models that ran before do not change. Docstring, section 4.9.2 of the detailed use, the SET entry of `CHANGELOG.md`.
- Files: `accim/sim/comfort_hooks.py`, `tests/core/test_sun2026_set.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_the_hook_of_the_set_with_the_dynamic_clothing_model_adds_the_pierce_model` (the People objects get Pierce, not with Fanger already nor with the clothing insulation given; the `ValueError` without the work efficiency schedule, the model unchanged) and `test_the_model_of_the_hook_of_the_set_with_the_dynamic_clothing_model_runs` (EnergyPlus 25.1, the EMS backend without the hook, 15 July) fail without the fix (EnergyPlus: "FATAL: Errors found in processing Energy Management System input") and pass with it. `tests/core/test_sun2026_set.py` 9 passed, 8 skipped, 4 failed and `tests/core/test_comfort_hooks.py` 17 passed, 2 skipped, 14 failed, all failures the `ImportError` of numba, as before. Compiles with Python 3.9.

### 2026-11-11
#### [done] A7: the saturated hours of the hook of the ATHB are those of the run period (self-audit of session 2) (branch `v1.2.0`)
- Context: finding A7 (bug) of the self-audit of session 2 (`notes/attachments/autoauditoria_sesion2_v1.2.0.json`): `AthbSetpointHook` added up its saturated hours "out of the warm-up days" with `controller.get('WarmupFlag')`, but `ErlController` updates the built-in variables only for the EMS programs that read them, and no program of a model of the ACCIS without the outdoor metric of the custom model or the limiter of the drift reads `WarmupFlag`, so it was `None` and the hours of the warm-up days and of the sizing periods (design days) were added up too (the audit measured 4476 warm-up calls and 576 calls of design days out of their warm-up in a 2-day run).
- Changes: `accim.sim.comfort_hooks._in_run_period(controller)`: the timesteps of the run periods of the weather file (`kind_of_sim` of the API of EnergyPlus is 3, `_RUN_PERIOD_WEATHER`) out of their warm-up days (`warmup_flag`); with a controller without the API, `WarmupFlag` as before. `AthbSetpointHook.__call__` uses it for `saturated_hours`; its docstring, section 4.9.1 of the detailed use and the ATHB entry of `CHANGELOG.md`. The outputs `ATHB_saturated_<zone>` do not change.
- Files: `accim/sim/comfort_hooks.py`, `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§43), `DEVLOG.md`.
- Verification: `test_the_saturated_hours_are_those_of_the_run_period_out_of_the_warm_up_days` (a fake controller whose API gives the kind of simulation and the warm-up flag, without the variable `WarmupFlag`) fails without the fix (it counted the warm-up: 1/6 h instead of 0) and passes with it; `test_the_hooks_count_the_hours_of_the_run_period_only` (EnergyPlus 25.1, the real controller, 15–16 July of the sample model, a probe hook in the process of the simulation) counts exactly the 288 timesteps of the run period, all with `kind_of_sim` 3 and out of the warm-up, and leaves out the design days and the warm-up days. `tests/core/test_comfort_hooks.py`: 17 passed, 2 skipped, 14 failed, all with the `ImportError` of numba (Smart App Control), as before. Compiles with Python 3.9.

### 2026-11-11
#### [done] S5: the notes of the accepted decisions 1, 7, 16 and 22 (branch `v1.2.0`)
- Context: the verdicts of 2026-11-11 (`notes/decisions.md`; the handoff of Claude Science §3) accepted decisions 1 (H6), 7 (H2), 16 (F1) and 22 (G4) with an instruction each (task S5 of `notes/COPILOT_SIGUIENTE_SESION.md`).
- Changes: #1: section 4.8 of the detailed use has an example of a clothing function of the outdoor air temperature at 6:00 with `clothing_outdoor_metric='Tout'` (ASHRAE 55-2020, Figure 5-1, after Schiavon & Lee, 2013, equation 4, the formulas of v03 §11.3): the sixth value of each day of the Series ends at 6:00 (checked against the dates of `outdoor_metrics`). #7: sections 4.2.2 and 4.8 say that the `Schedule:File` objects of accim (`ACCIS Outdoor Mid Range` of H2, `Sch_Clo_<people>` of H6) have the absolute path of their CSV files, so an output IDF simulated on another computer does not find them, and EnergyPlus 25.1 stops before the simulation with the severe error `Schedule:File="...", File Name: "..." not found` (checked on 2026-11-11 with a one-day run of the sample model and a missing file); a P2 entry of `TODO.md` for a relative mode. #16: comfort modes 0 and 3 of comfort standard 24 already raised a clear `ValueError` (naming modes 1 and 2): a test of it. #22: the one-day delay of the running means of EnergyPlus in the first timestep of each day, which also affects comfort standard 1, documented in the section of comfort standard 23 (where the test of 23 against 101 is described) and in that of `compute_setpoints`, with the values measured with `compute_setpoints` (`Seville_Present.epw` from 1 January: the comfort temperature of the first timestep of each day is exactly that of the day before, up to 0.44 K (1) and 0.51 K (23 without the weather file) away from that of the rest of the day, on 2 May, 0.12 and 0.13 K on average from day 9, and up to 0.13 K with PMOT, comfort standard 2). `CHANGELOG.md` (the entries of H6, H2 and `compute_setpoints`).
- Files: `docs/source/4_detailed use.md`, `tests/core/test_pmv_input_parameters.py`, `tests/core/test_sun2026_set.py`, `TODO.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§42), `DEVLOG.md`, `notes/work-log.md`.
- Verification: the new tests pass (`test_a_clothing_function_of_the_outdoor_temperature_at_6am`, `test_comfort_modes_0_and_3_of_comfort_standard_24_give_a_clear_error`); `tests/core/test_pmv_input_parameters.py` and `tests/core/test_jpn_aqilah2025.py` with them, 74 passed. No code of accim changes.
- Next step: the fixes of the self-audit (§7 of the instructions).

### 2026-11-11
#### [done] S4: the indicators of the causal band with the SET of pythermalcomfort, as an option (decision 9, provisional) (branch `v1.2.0`)
- Context: decision 9 (`notes/questions.md`, the SET of the indicators of the causal band; the handoff of Claude Science §2.3 and §3, #9), pending Ruiji Sun: the text of Sun, Brager & Schiavon (2026) does not say which implementation of the SET they used. Until the answer, F3 keeps the Pierce SET of EnergyPlus and reports also the indicators of the SET of pythermalcomfort (E-F1 measured −0.045 K on average and at most 0.18–0.20 K standing, −0.12 K and at most 0.32–0.34 K sitting).
- Changes: `accim.data.postprocessing.indoor_adaptation.table_indicators(..., pythermalcomfort_set=None)`: with a dict of the inputs of the occupants (`met`, `clo`, `air_speed`, optionally `position`, by default that of the hooks) or a hook of the SET with them, the SET of `accim.sim.comfort_hooks.set_of_results` of the outputs Zone Mean Air Temperature, Zone Mean Radiant Temperature and Zone Air Relative Humidity of each zone (keyed by its name in the table) in each row of the CSV file of each simulation (`Source` + `.csv`, in the current folder), averaged over the rows of the CSV file of each row of the table (the hour of each row as `Table` gives it: that of the label, minus 1 for the labels that end an hour), and with it the indicators of the causal band (`causal_band_hours`) in the columns `PYTHERMALCOMFORT_SET_INDICATORS` (`<zone>_Mean SET_pythermalcomfort (°C)`, `<zone>_Mean TSV_causal_pythermalcomfort`, `<zone>_Hours In / Above / Below Causal Band_pythermalcomfort (h)`, `<zone>_Hours In Causal Band_pythermalcomfort (%)`) after those of each zone and of the building; NaN with a warning for the zones without the outputs; `ValueError` for invalid inputs, a missing CSV file or a table without hours. `_building` refactored with module-level `_total`, `_weighted` and `_percentage` (same values). The design choices (the argument of `table_indicators` only, constant inputs, the CSV files, the matching of the rows) are provisional in `notes/questions.md`. Docstrings, section 4.7.6 of the detailed use, `CHANGELOG.md`.
- Files: `accim/data/postprocessing/indoor_adaptation.py`, `tests/core/test_indoor_adaptation.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§41), `notes/questions.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: `tests/core/test_indoor_adaptation.py` 25 passed and 1 skipped (the test with pythermalcomfort: numba is blocked on this server by Smart App Control, so the others use a SET of the test that depends on all its inputs): without the argument, the same output; the new columns and their order; the values of each zone and of the building from the formulas (Fig. 7a); a hook as the inputs, the posture and `tsv_limit=1.0`; an hourly table and a table of timesteps from a CSV file of two timesteps per hour (the mean of the SET of the timesteps of each hour); the errors and the warning; and, in the test of the simulation of the sample model with EnergyPlus 25.1 (four days, hourly), the indicators of each zone from the hourly outputs of the real CSV file. The changed module compiles with Python 3.9.
- Next step: S5.

### 2026-11-11
#### [done] S3: the reference of the rate of the limiter of the drift, the mean of the occupied timesteps of the previous day (decision 13) (branch `v1.2.0`)
- Context: decision 13 (`notes/decisions.md`, the verdicts of 2026-11-11; the handoff of Claude Science §3, #13): with `drift_mode='rate'`, the reference of the daily limit is the mean of the setpoints applied in the occupied timesteps of the previous day, not that of its last timestep (the provisional option (i) of F2); the days without occupied timesteps keep the reference of the last occupied day (decision 14). The same for setpoints constant within the occupied timesteps of a day (the ACCIS without hooks); different for those of the hooks, which follow the humidity and the mean radiant temperature.
- Changes: `accim.sim.ems.drift_limiter.program_lines`: in the occupied timesteps outside the warm-up, after the clamps, `DriftSumAHST_<zone>` and `DriftSumACST_<zone>` add the applied setpoints (counted by `n_occ_<zone>`, the counter of the operative temperature of T_rm_in); at the change of `DayOfYear`, if `n_occ_<zone>` > 0, `DriftRefAHST_<zone>`/`DriftRefACST_<zone>` are the sums divided by it; the sums go back to 0 with the others; `DriftLastAHST_<zone>`/`DriftLastACST_<zone>` removed (`_STATE`, so `InitDriftLimiter` too). The docstrings of the module and of `AddAccis` (`drift_mode`), section 4.2.7 of the detailed use, `CHANGELOG.md` (the entry of the limiter), `notes/decisions.md` (the implementation in the F2 record).
- Files: `accim/sim/ems/drift_limiter.py`, `accim/sim/accis.py`, `tests/core/test_drift_limiter.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§40), `notes/decisions.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: `tests/core/test_drift_limiter.py` 12 passed and 1 failed only because `pythermalcomfort.models` cannot be imported on this server (numba blocked by Smart App Control; the test calls `apply_set_setpoints`); `tests/parametric_and_optimisation/test_drift_parameters.py` 2 passed. New: with the Erl interpreter, a hook whose setpoints rise 0.25 K per hour gives the mean of the occupied hours (23.125 °C), not the last one (25.75 °C); the test of the day without occupants follows decision 14 (the reference of the last occupied day); with EnergyPlus 25.1, from Monday 1 to Tuesday 9 April, the same rising setpoints given by a Python hook (API backend) and by the equivalent Erl lines at the beginning of `RunACCIS_<zone>` (EMS backend) give identical results (`check_exact`), with the rule of the mean checked day by day with pandas (also the weekend without occupants) and the limit active on Tuesday; the test of the two backends checks that the reference is the mean of the applied setpoints of the occupied timesteps, and equal to that of the last timestep with the setpoints of the ACCIS (constant in the occupied timesteps of each day of the sample office). This also covers finding A10 of the self-audit (the rate never active in an EnergyPlus test). The changed modules compile with Python 3.9.
- Next step: S4.

### 2026-11-11
#### [done] S2: the static setpoints of the YAML file of Qatar, 20 and 26 °C (decision 20) (branch `v1.2.0`)
- Context: decision 20 (`notes/decisions.md`, the verdicts of 2026-11-11; the handoff of Claude Science §2.2): v04 §6.3 gave the YAML file of Qatar (102) the static setpoints 20 and 25.5 °C citing EN 16798-1:2019, Table B.2, offices, category II, whose values are 20.0 and 26.0 °C (`accim.constants.EN16798_TABLE_B2`); 25.5 °C is the cooling one of category I.
- Changes: `qat_indraganti2018_hvac.yaml` (both copies, which a test keeps identical): `static_setpoints: {heating: 20.0, cooling: 26.0}`, the comment and the evidence; they are the setpoints of comfort modes 0 and 1 of comfort standard 102. The test of the file checks them against Table B.2. Section 4.2.5 of the detailed use, the CHANGELOG entry of the comfort standards defined by their data, `notes/decisions.md` (the decisions of v04 §6.3 and G5 point to decision 20); the How-to notebook `using_comfort_standard_registry` (its text on Qatar), run with `docs/prepare_howto_notebooks.py run --only using_comfort_standard_registry` (64 s, 0 problems) and exported, so its output of the evidence of Qatar says 20 and 26 °C.
- Files: `accim/sample_files/comfort_standards/qat_indraganti2018_hvac.yaml`, `accim/sample_files/jupyter_notebooks/comfort_standards_registry/qat_indraganti2018_hvac.yaml` and `using_comfort_standard_registry.ipynb`, `docs/source/jupyter_notebooks/comfort_standards_registry/using_comfort_standard_registry.ipynb`, `tests/core/test_comfort_standard_registry.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§39), `notes/decisions.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: `tests/core/test_comfort_standard_registry.py` 44 passed (with EnergyPlus 25.1); no other test cites the static setpoints of Qatar; no output IDF of the golden master has comfort standard 102.
- Next step: S3.

### 2026-11-11
#### [done] S1: the warning of the minimum and maximum of the setpoints, with the setpoints of the comfort model (decision 19) (branch `v1.2.0`)
- Context: decision 19 (`notes/decisions.md`, the verdicts of 2026-11-11; the handoff of Claude Science §2.2): the warning of verdict 13 of v04, implemented literally in G5, compared the minimum heating setpoint and the maximum cooling setpoint with `ACSTaul`/`AHSTall`, applicability limits of the outdoor metric (10 and 30 °C for INT EN16798), not setpoints; task S1 of `notes/COPILOT_SIGUIENTE_SESION.md` replaces it by option (ii).
- Changes: `accim.sim.ems.setpoint_limits.warn_crossed_setpoint_limits(idf, epw=None)` (the comparison with the applicability limits, `_applicability_limits`, removed; unreleased, so no deprecation): without `epw`, no warning; with it, for each zone with a minimum or a maximum, the setpoints of its comfort model from `accim.sim.preview.compute_setpoints` (the arguments of its `SetInputData_<zone>` without the limits, through `accim.utils.verification._compute_setpoints_arguments`, and the regimes of `SelectCustomRegime_<zone>` of the custom model), by timestep, with the timesteps per hour of the model, from the first day of its first `RunPeriod` to its last day (`_run_period`), the outdoor metric of the custom model beginning as its programs do; one warning per zone (`_crossing_message`) if the minimum is at or above the cooling setpoint of the thermostats (`ACST`) in some timestep, or the maximum at or below the heating setpoint (`AHST`), with the limit, the extreme setpoint, the number of days and the first day. Left out with a debug message of the logger of the module: the zones of a hook of the API backend, those with the limiter of the drift, those whose arguments `compute_setpoints` rejects, and the models without a `RunPeriod` or a `Timestep` object. `AddAccis` (each output IDF) and `modify_accis` pass their `epw`; the `ValueError` of a minimum not lower than the maximum is kept. Docstrings (module, `AddAccis`, `modify_accis`), section 4.2.3 of the detailed use, `CHANGELOG.md` (the entry of the minimum and maximum), `notes/decisions.md` (G5 points to decision 19), `notes/questions.md` (the details: which setpoints, which days, when `modify_accis` compares, the first timestep of the run period).
- Found while testing it: the first timestep of a run period reads running means of 0 in the EMS (as EnergyPlus does, and `compute_setpoints` reproduces), so with comfort mode 3 of INT EN16798 its setpoints are those below the applicability limits: a minimum of 24 °C crosses the cooling setpoint of 23.9999 °C in that timestep of a run period from 1 June; the warning counts it (documented).
- Files: `accim/sim/ems/setpoint_limits.py`, `accim/sim/accis.py`, `tests/core/test_setpoint_limits.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§38), `notes/decisions.md`, `notes/questions.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: `tests/core/test_setpoint_limits.py` 30 passed (4 new instead of the test of the literal warning: no warning without a crossing or without the weather file, and the model unchanged; with a minimum of 24.5 °C and a maximum of 25.5 °C in Seville, INT EN16798, category I, comfort mode 3, one warning per zone with the numbers of a calculation by day with pandas from `compute_setpoints` (65 and 10 days); the minimum of one zone; the run period of the model from June to August; the zones of a hook and of the limiter, and a model without a `RunPeriod`, with their debug messages; `AddAccis` with and without `epw`, with byte-identical output IDFs). `compute_setpoints` takes 0.8 s for a year by timestep. No EMS code changes (golden master unaffected; the warning does not change the IDFs); the changed modules compile with Python 3.9.
- Next step: S2.

### 2026-11-11
#### [done] The self-audit of session 2 (0f8bb628..47d0b486) (branch `v1.2.0`)
- Context: `notes/COPILOT_SIGUIENTE_SESION.md` §5: audit the 15 code tasks of session 2 (G1–G5, H1–H6, E-F1, F1–F3) with the common checks (1)–(7) and the checks of each group of the handoff of Claude Science (`notes/TRASPASO_ClaudeScience_2026-11-11_v01.md`, Appendix A), as an independent reviewer, from the sources and the code, without fixing anything.
- Changes: `notes/attachments/autoauditoria_sesion2_v1.2.0.json` (new): one object for each group (Hooks-SET: G1, G3, E-F1, F1; Drift-Indicators: F2, F3, H3, H4; Preview-Custom: G2, G4, G5, H1, H2, H5, H6) with the keys of `notes/attachments/revision_v1.2.0_hallazgos.json`. Three independent, read-only reviewers (sub-agents of this session) worked on a git worktree at `fe42957` (the code of `47d0b486`), reading the commits, the current files, the EnergyPlus source where needed and the papers by DOI (never the manuscripts under review), and running the test files of their groups; the ids A1–A26 were given when their reviews were compiled. Verdicts: G1, G2 and H5 correct; the other twelve correct with issues; none incorrect. Findings (26): 5 bug (A3, A7, A9, A12, A24), 3 scientific (A1, A2, A13), 6 design (A4, A8, A15, A19, A21, A25), 3 test (A6, A10, A16), 4 doc (A14, A17, A18, A26), 5 minor (A5, A11, A20, A22, A23). The fixes are the task of §7 of the instructions, after S1–S5.
- Files: `notes/attachments/autoauditoria_sesion2_v1.2.0.json`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the JSON loads, has the keys of the reference file, one object per group and the ids A1–A26 once each; the tests run by the reviewers are in its `tests_run` (the failures of `test_comfort_hooks.py`, `test_sun2026_set.py`, `test_pierce_set.py` and one of `test_drift_limiter.py` are those of numba, whose DLLs Smart App Control blocks on this server since 2026-11-11: `pythermalcomfort.models` cannot be imported, so what needs it is in `not_assessed`); no code changes.
- Next step: S1.

### 2026-11-11
#### [done] Step 0 of session 3: the verdicts on the 23 provisional decisions, and the pending items (branch `v1.2.0`)
- Context: the task of the author of 2026-11-11 (`notes/COPILOT_SIGUIENTE_SESION.md` §4) makes binding the verdicts of the review of Claude Science of 2026-11-11 (`notes/TRASPASO_ClaudeScience_2026-11-11_v01.md` §3) on the 23 provisional decisions that the session of the review v04 left in `notes/questions.md`, and asks to record the pending items: comfort standards 9 and 10 (the analysis of the handoff §2.1; the author decided not to change them in this session) and the proposal of the handoff §4 for the validation study of F3 (still blocked).
- Changes: `notes/decisions.md`: a new entry with the verdicts, and the 21 entries of `notes/questions.md` moved as they were (the provisional option kept), each with its status and verdict: 18 accepted (#1, #7, #16 and #22 with an instruction for task S5), 3 changed (#13 → S3, #19 → S1, #20 → S2); the status of the decisions of 2026-11-10 that pointed to `notes/questions.md` (F3, F2, F1, G5, G4, G1) now points to the verdicts. `notes/questions.md`: #9 (the SET of the indicators of F3) and #12 (the static reference of case (i) of its study) stay open, with the instruction of the handoff and the owner "the author, with Ruiji Sun"; a new question on comfort standards 9 and 10; the section Answered links the verdicts. `TODO.md`: the entry of comfort standards 9 and 10 with the verified analysis (the source, Rawal et al. 2022, and its two metrics, the swap, the recommended correction, the static equation that could not be verified) and the status; the entry of the sign of comfort mode 1 of 9 with the confirmation and the status; the entry of the validation study of F3 with the proposal of the handoff §4 (climates, cases (i), (iii) and (iv), the future weather files), still blocked. CIBSE TM52/TM59 and the jar of the Future Weather Generator unchanged.
- Files: `notes/decisions.md`, `notes/questions.md`, `TODO.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the entries moved by a script that matches each title with one verdict and checks that the numbers 1 to 23 are all used, in the order of the handoff; the lines of the code of the analysis of 9 and 10 checked again (`setpoint_lines.py`: 9 with `PMOT*0.39+18.42` and, in comfort mode 1, `AHST = PMOT*0.078+23.25+2.72` and `+1.5`; 10 with `RMOT*0.42+17.6`; `program_lines.py`: `SetComfTemp` with `PMOT` for both, `CountHours` with `RMOT` for 1 and 10) and the DOI of the source in the inventory of the library; the wiki link to the new heading resolves. No code changes.
- Next step: the self-audit of session 2.

### 2026-11-11
#### [done] The report of the session of the review v04 (branch `v1.2.0`)
- Context: the task of 2026-11-10 asks, once the list of v04 §7 is finished or every remaining item is blocked, for a
  report with the sections of the previous one: the tasks and commits, the deviations from v04 and why, the entries
  added to `TODO.md`, the provisional decisions of `notes/questions.md`, the tests and the comparisons of the backends,
  and the blocked items with the information they miss.
- Changes: `notes/INFORME_SESION_v1.2.0_2026-11-10_2.md` (new, in English as the notes of the vault), from this log,
  `notes/questions.md`, `TODO.md` (compared with `d6dbae1`) and the commits of the branch (`8c63702` to `7ddd446`).
- Files: `notes/INFORME_SESION_v1.2.0_2026-11-10_2.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the commits, test counts and comparisons of the report checked against the entries of this log and
  `git log`; no code changes.
- Next step: the answers of the author to the provisional decisions (`notes/questions.md`) and to the blocked tasks
  (`TODO.md`).

### 2026-11-10
#### [done] H6: the clothing insulation as a function of the outdoor temperature (branch `v1.2.0`)
- Context: task H6 of v04 §7 (A5, the decision of its §6): `clothing_insulation=callable` of
  `set_pmv_input_parameters`, written as a `Schedule:File` generated from the weather file with
  `accim.sim.preview.outdoor_metrics`; no Erl version by sections.
- Changes: `accim.sim.apmv`: `CLOTHING_OUTDOOR_METRICS` (the hourly columns of `outdoor_metrics`: 'Tout',
  'daily_mean', 'daily_max', 'daily_min', 'RMOT', 'RMOT_7day', 'PMOT_n', 'Te_ref_nl', 'monthly_mean');
  `clothing_insulation_values(function, epw, outdoor_metric='RMOT')` (the function receives the pandas Series of the
  column, indexed by the end of each hour, and must return one number of at least 0 per hour; `ValueError` otherwise,
  with a hint for the functions of one value; warnings outside 0–2 clo, `PMV_INPUT_RANGES`, ISO 7730:2025, and above
  1.5 clo, `ASHRAE55_MAX_CLOTHING_INSULATION`, ASHRAE 55-2020, as the parametric parameter); `_write_clothing_schedule`
  (`accim.sim.schedule_files.write_schedule_file`; the CSV file `Sch_Clo_<people>_<weather file>_<8 hex of the SHA-1 of
  the values>.csv` in the folder of the model, so that other values or models do not replace it; the
  `Schedule:Compact` of that name removed); `set_pmv_input_parameters(clothing_insulation=function, epw=...,
  clothing_outdoor_metric='RMOT')` (keyword-only; the values of each function calculated before the model changes; a
  function for another parameter is a `ValueError`; a number or a dictionary removes the `Schedule:File` of a function,
  if the model has `Schedule:File` objects; the method ClothingInsulationSchedule set as for the numbers).
  `accim.sim.preview.read_epw_dry_bulb` reads the weather files as Latin-1: the sample `Seville.epw` (a header in
  Latin-1) stopped `outdoor_metrics`/`compute_setpoints` with a `UnicodeDecodeError`. Docs: section 4.8 (the function,
  its outdoor temperature, its file, and the output of the clothing of EnergyPlus).
- Measured with EnergyPlus 25.1 (the sample model, `Seville.epw`, 1-3 January and 1-3 July, timestep): the *Schedule
  Value* of `Sch_Clo_<people>` is the value of the function in each hour of the weather file, in standard time also in
  July (the model has daylight saving time; the schedule has Adjust Schedule for Daylight Savings No); *Zone Thermal
  Comfort Clothing Value* is 0 in every timestep with the method ClothingInsulationSchedule (the same with a
  `Schedule:Compact`, while the Fanger PMV is calculated), as E-F1 had seen, and it is the value of the schedule with
  the method CalculationMethodSchedule (a method schedule of 1).
- Provisional choice (`notes/questions.md`): the function gets a Series of a column of `outdoor_metrics` ('RMOT' by
  default) and returns one value per hour; the name of the CSV file; the GUI takes numbers only.
- Files: `accim/sim/apmv.py`, `accim/sim/preview.py`, `tests/core/test_pmv_input_parameters.py`,
  `tests/core/test_preview.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md` (the A5 entry removed),
  `CAMBIOS_CODIGO_v1.2.0.md` (§37), `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_pmv_input_parameters.py` (11 new tests: the function of RMOT and of `Tout`, the file
  and its fields, the replacements by a number, a dictionary by season and other values, the values by zone, the errors
  without changing the model nor writing a file, the warnings, and with EnergyPlus 25.1 the *Schedule Value* and the
  clothing of the method CalculationMethodSchedule equal to the function hour by hour) and `tests/core/test_preview.py`
  (a weather file with a Latin-1 header), with `test_people_instance.py` and `test_space_instance_names.py` (their fake
  models have no `Schedule:File` class: the first run of the suite failed 3 of their tests, fixed by looking for the
  `Schedule:File` of a function only in the models that have such objects): 119 passed; `tests/core` 1520 passed, 2 skipped (golden
  master byte-identical); `tests/parametric_and_optimisation` 518 passed; the Sphinx build with the same 35 warnings;
  the modified modules compile with Python 3.9.
- Next step: the session report.

### 2026-11-10
#### [done] H5: the outdoor metric of each regime, and several regimes of a comfort standard (branch `v1.2.0`)
- Context: task H5 of v04 §7: decision 1 of §6 (an outdoor metric for each regime of the custom model; the conditions
  compare the metric of the zone), decision 4 of §6 (the key `regimes:` of the YAML files of the comfort standards,
  with the schema of `CustomRegime`; a scalar `comfort_temperature` is one regime 'always'), and findings B2-1 (the
  regimes can alternate with 'hvac_off'/'hvac_on') and B2-2 (the hourly `CustomRegime_<zone>` is a mean).
- Changes (B2): `CustomRegime` gets `outdoor_metric`, `alpha` and `days` (checked with
  `check_outdoor_metric_arguments`; `alpha`/`days` need `outdoor_metric`) and the property `metric_spec`.
  `accim.sim.ems.custom_regimes`: `REGIME_METRIC_INPUTS`, `uses_regime_metrics`, `regime_metrics`; the branch of a
  regime with its own metric sets `CustAST_metric` (and `CustAST_alpha`/`CustAST_days` if given) and `Tout_metric =
  ToutRegime_<regime>_<zone>`, and the chain closes with `set Tout_metric_<zone> = Tout_metric`;
  `parse_regime_program` reads these lines with strict checks. `accim.sim.ems.outdoor_metric`: `REGIME_METRIC_PREFIX`,
  `regime_metric_variable`, `zone_regime_metrics`, the lines of each regime metric in `SetOutdoorMetric_<zone>` (with
  the equations of the metrics of the zone; `RMOTr_<regime>_<zone>` for an own alpha, which begins with the weather
  file), `init_program_lines`/`global_variables` with them, `uses_outdoor_metric` true with them, and
  `set_outdoor_metric_code` keeps the programs while they calculate the regime metrics of each zone
  (`_regime_lines_match`) and writes them again otherwise (with a warning without `epw` if they began with a weather
  file). `modify_accis` writes the code of the outdoor metric whenever `custom_regimes` is given, and a zone that
  leaves the custom model loses its regimes if one has its own metric (`set_standard_regimes`); `AddAccis` stops
  early with 'monthly_mean' in a regime without `epw`. `print_setpoint_ems_code`/`get_setpoint_ems_programs`
  (`_outdoor_metric_programs` with the regime metrics), the GUI (`outdoor_metric=... alpha=... days=...` after the
  coefficients of a regime, `forms.parse_custom_regimes`). Docs 4.2.4 (B2-1, B2-2, the metric of each regime) and 4.10.
- Changes (B3): `accim.sim.standards`: the key `regimes` (`_regimes_from_mapping`; the eight coefficients required, as
  in `CustomRegime`; mutually exclusive with `comfort_temperature`/`applicability`), and `ComfortStandardDefinition`
  takes several regimes, the last one 'always', without 'hvac_off'/'hvac_on'. `accim.sim.ems.standard_lines`:
  `uses_regimes`, `regime_standards`, `standard_metric_variable`; with regimes, the branches read the inputs of the
  custom model (`Tout_metric*m+n`, `CustAST_ACSTaul`..., the category offsets plus `CustAST_ACSToffset`/
  `CustAST_AHSToffset`) and `needs_outdoor_metric_code` is true. `accim.sim.ems.custom_regimes`: `standard_regimes`,
  `set_custom_regimes` writes the regimes of the comfort standard in its zones, and `set_standard_regimes` (new;
  `modify_accis` without `custom_regimes` and `param_accis.modify_ComfStand` call it) removes them from the zones that
  leave it. `uses_outdoor_metric` counts the zones of these comfort standards. `ems_code`: `_regimes`, the regimes in
  the header (`_regime_text`) and their program; `verify_accim_simulation` (check 4) passes `custom_regimes` for the
  zones of the custom model only; `param_accis.modify_custom_regime` skips the zones of these comfort standards. Docs
  4.2.5 (the key, an example).
- Measured: a comfort standard with two regimes (one with its own metric 'daily_mean' below 16 °C of 'rmot_7day') gives
  exactly the setpoints, outdoor metric and regime of `compute_setpoints` of the custom model with the same regimes
  (all columns equal, also with category offsets). With EnergyPlus 25.1 (the sample model, 1-7 April in Seville):
  the custom model with two regimes with their own metrics ('rmot_alpha' α 0.7 below 16.5 °C of 'rmot_7day', 'ndrm' 7
  days) and the comfort standard with two regimes both give 0 mismatches of check 4 (`custom_regime`, `Tout_metric`,
  ACST, AHST, ComfTemp) in the 1008 timesteps of each zone, both regimes appear, and the EMS and API backends give
  identical CSV files.
- Files: `accim/sim/arguments.py`, `accim/sim/standards.py`, `accim/sim/ems/custom_regimes.py`,
  `accim/sim/ems/outdoor_metric.py`, `accim/sim/ems/standard_lines.py`, `accim/sim/accis.py`,
  `accim/utils/ems_code.py`, `accim/utils/verification.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/gui/forms.py`,
  `tests/core/test_regime_metrics.py` (new), `tests/core/test_standard_regimes.py` (new),
  `tests/core/test_custom_regimes.py`, `tests/core/test_comfort_standard_registry.py`, `tests/core/test_gui.py`,
  `tests/parametric_and_optimisation/test_registered_comfort_standards.py`, `docs/source/4_detailed use.md`,
  `CHANGELOG.md`, `TODO.md` (the two H5 entries removed), `CAMBIOS_CODIGO_v1.2.0.md` (§36), `notes/questions.md`
  (three provisional decisions), `notes/work-log.md`.
- Verification: `tests/core` 1508 passed, 2 skipped (golden master byte-identical: the output IDFs without regimes,
  and those of the comfort standards without them, do not change); `tests/parametric_and_optimisation` 518 passed;
  the Sphinx build with the same 35 warnings.
- Next step: H6.

### 2026-11-10
#### [done] H4: the saturation, frequencies and ranges of the hook of the ATHB (branch `v1.2.0`)
- Context: task H4 of v04 §7: findings A4-1 (the setpoints of the ATHB saturate silently at the limits of
  `temperature_range`), A4-2 (`met` and `air_speed` of the hook are not those of the People objects; `air_speed` is the
  relative air speed), A4-3 (`output_frequencies=('hourly',)` ignores those of the model; `met = 0` accepted) and the
  test finding of §3.4 (the test with EnergyPlus only checked −3 ≤ ATHB_PMV ≤ 3).
- Changes: `accim.sim.comfort_hooks`: `ATHB_SATURATED` ('ATHB_saturated') and `_SUMMED_OUTPUTS`, the summed output
  `ATHB_saturated_<zone>` (H), which the hook sets to `ZoneTimeStep` when a setpoint is at a limit of the range
  (`AthbSetpointHook.saturated`); `saturated_hours` out of the warm-up days (`WarmupFlag`), `prepare()` (resets them)
  and `finish()` (warns of them); `met` must be greater than 0 and `_warn_pmv_ranges` warns out of 0.8–4 met
  (`accim.constants.PMV_MET_RANGE`, new) and above 1 m/s (`PMV_INPUT_RANGES`); `apply_athb_setpoints(output_frequencies=
  None)` (the frequencies of the EMS outputs of the model, `_output_frequencies`, as the hooks of the SET);
  `zone_outputs` also gives `ATHB_saturated_<zone>`. `accim.sim.energyplus_api.finish_hooks` (new), which
  `run_simulation` calls after each simulation. `Table`: `ATHB_saturated (h)` (`optional_output_columns.ZONE_OUTPUTS`),
  summed, with block and building values, not in the comfort hours. Docs: 4.9.1 (the saturation, the frequencies, the
  ranges, 1 met ≈ 104.8 W/person with the body surface area of 1.8 m² of EnergyPlus, Input Output Reference, Activity
  Level Schedule Name of People, and the relative air speed, v + 0.3·(met − 1) above 1 met,
  `pythermalcomfort.utilities.v_relative`) and 4.7.5.
- Measured with EnergyPlus 25.1 (the sample model in Seville, 15-21 July, INT EN16798 II comfort mode 3, the ATHB
  setpoints −0.5 and 0.5, met 1.1, 0.1 m/s): the cooling setpoints of the ATHB were 27.4 to 28.4 °C, without
  saturation; in the 310 occupied timesteps of each zone with the cooling coil on in the previous timestep, the ATHB_PMV
  was at most 0.62 and 0.68 (all within 0.25 of the setpoint; 93 % and 74 % within 0.1); the ATHB_PMV reported by the
  hook differs from that of the outputs of the mean air and radiant temperatures and relative humidity of the previous
  timestep by up to 0.020 (median 0.003 and 0.006), since the sensors read the last system timestep and the outputs
  average them. With `temperature_range=(10, 27.5)`, `ATHB_saturated_<zone>` is 1/6 h in exactly the timesteps whose
  cooling setpoint is 27.5 °C.
- Files: `accim/sim/comfort_hooks.py`, `accim/sim/energyplus_api/runner.py`, `accim/sim/energyplus_api/__init__.py`,
  `accim/constants.py`, `accim/data/postprocessing/optional_output_columns.py`, `tests/core/test_comfort_hooks.py`,
  `tests/core/test_table_optional_outputs.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§35), `notes/work-log.md`.
- Verification: `tests/core/test_comfort_hooks.py` and `tests/core/test_table_optional_outputs.py` 49 passed (the
  saturation with a fake controller, the warning of `finish()` and `prepare()`, the warnings of met and air speed, the
  default frequencies; with EnergyPlus 25.1, the bounded claim (at least 95 % of the occupied timesteps with cooling
  within 0.25 of the cooling setpoint of the ATHB; all of them in this week), the ATHB_PMV against the outputs of the
  previous timestep (median ≤ 0.01, maximum ≤ 0.03), the hours at a limit of a narrower range, and both backends
  identical without the hook and with constant setpoints given by a hook and by the programs); `tests/core` 1472
  passed, 2 skipped (golden master byte-identical); the Sphinx build with the same 35 warnings.
- Next step: H5.

### 2026-11-10
#### [done] H3: the constant long-term range, Method C and `Table` by timestep (branch `v1.2.0`)
- Context: task H3 of v04 §7: finding C2-1 (the range of the long-term counters of the ACCIS is its own setpoints
  without the tolerance, so models with different comfort standards are not compared with the same range), decision 5
  of v04 §6 (Method C, the PPD-weighted hours, only for the setpoints based on the PMV, counter `PpdWeightedHours_<zone>`,
  wf = PPD(PMV)/PPD(PMV_limit) with formula (5) of ISO 7730:2025 in Erl), verdict #20 (the half-open range of Method C)
  and finding D1-1 (the P1 TODO of `Table` with `source_frequency='timestep'`, and the difference between its hourly
  indicators and the EMS counters by timestep).
- Changes: `accim.sim.ems.long_term_discomfort`: `LONG_TERM_RANGES`, `long_term_limits(long_term_range)` (None, or
  `('en16798', category[, building_type])` → the minimum for heating and the maximum for cooling of
  `accim.constants.EN16798_TABLE_B2`; the building type is required in categories III and IV; `ValueError` for the rest),
  `zone_lines(zone, limits)` (the constants, written with `format_number`, instead of `AHSTnoTol`/`ACSTnoTol`),
  `model_long_term_limits(idf)` (the range of each program) and `set_long_term_discomfort_code(..., long_term_range)`;
  `long_term_range` in `AddAccis`, `add_accis_to_idf` (`_check_long_term_range`: `ValueError` without
  `report_long_term_discomfort`) and the four classes of the parametric module; check 6 of `verify_accim_simulation`
  with the limits of each program; the GUI list of the ranges of Table B.2 (`forms.LONG_TERM_RANGE_CHOICES`).
  `accim.sim.pmv_index`: `report_ppd_weighted_hours` (`apply_pmv_index_setpoints` and the three functions of
  `accim.sim.apmv`), `PPD_WEIGHTED_HOURS_OUTPUTS` (`PPD Weighted Hours`, `PpdWeightedHours`, H, summed),
  `PPD_WEIGHTED_HOURS_PROGRAM`, `ppd_weighted_hours_lines` (the PPD with local variables and `@Exp`, the limits with the
  inverse of the index, after the hour counters of the zone), `zone_outputs(..., ppd_weighted_hours)`,
  `program_names(..., ppd_weighted_hours)`; the reducer `objectives.ppd_weighted_hours` (with `_named_sum`, shared with
  Methods A and B); in the parametric module, `report_long_term_discomfort=True` with 'apmv setpoints' and 'epmv
  setpoints' adds Method C, and `long_term_range` raises a `ValueError` with them; `Check3_PpdWeightedHours` in
  `verify_accim_simulation`; `Table` names it `<zone>_PPD Weighted Hours (h)` (`pmv_index_columns`); the box of the GUI
  in the tab of the PMV-based setpoints. D1: `ppd_weighted_hours` half-open (a PMV on the upper limit, wf = 1).
  `Table`: the frequency token of the columns compared in any case (`standard_outputs` and `output_cols_to_keep`), the
  timesteps relabelled with the hour they end in before the hourly aggregation (`Minute`/`Second` 00 after it),
  `timesteps_per_hour` in the checks of the aggregation, and, with `frequency='timestep'`, only the rows that end an
  hour get the hour before. Docs: 4.2.6, 4.7.3, 4.7.4 (the indicators of `Table` against the EMS counters), 4.8.2
  (new), 4.6.1, 4.10, `parametric_and_optimisation.rst`, and the API pages of `accim.sim.ems.long_term_discomfort` and
  `accim.sim.schedule_files`, which were missing.
- Measured with EnergyPlus 25.1 (the sample model in Seville): in 15-21 July (INT EN16798, category II, comfort mode 3),
  the occupied hours above the upper limit were 5.8 and 13.2 h (of 60) with the setpoints without the tolerance, and
  55.0 and 53.2 h (151 and 148 Kh) with `long_term_range=('en16798', 2)`, 26 °C, which the adaptive band of the ACCIS
  exceeds; the PPD-weighted hours were 23.2 and 2.6 h (of 60 occupied hours) with the aPMV setpoints in 1-7 July, and
  2.4 and 5.4 h (of 36) with the PMV setpoints in 10-14 January.
- Provisional choices (`notes/questions.md`): the building type required in categories III and IV; Method C on the
  scale of the PMV with the inverse of the index, one output per zone with both periods and no building total, and the
  parametric argument `report_long_term_discomfort` for it.
- Files: `accim/sim/ems/long_term_discomfort.py`, `accim/sim/accis.py`, `accim/sim/pmv_index.py`, `accim/sim/apmv.py`,
  `accim/utils/verification.py`, `accim/parametric_and_optimisation/objectives.py`,
  `accim/parametric_and_optimisation/main.py`, `accim/data/postprocessing/main.py`,
  `accim/data/postprocessing/long_term_discomfort.py`, `accim/data/postprocessing/pmv_index_columns.py`,
  `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_long_term_discomfort_counters.py`,
  `tests/core/test_ppd_weighted_hours.py` (new), `tests/core/test_long_term_discomfort.py`,
  `tests/core/test_table_pmv_index.py`, `tests/core/test_gui.py`, `tests/parametric_and_optimisation/test_objectives.py`,
  `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `docs/source/api/accim.sim.rst`,
  `docs/source/api/accim.sim.ems.rst`, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§34),
  `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_long_term_discomfort_counters.py` 52 passed (the limits of Table B.2 and their errors,
  the Erl programs with the constants against D1, the models of `add_accis_to_idf` and AddAccis, and, with EnergyPlus
  25.1, a summer week with `long_term_range=('en16798', 2)` whose sums are those of D1 with 20 and 26 °C, check 6
  without mismatches and the EMS and API backends identical); `tests/core/test_ppd_weighted_hours.py` 49 passed (the
  Erl program against `ppd_weighted_hours` of D1 with the PMV, the aPMV by season and by sign and the ePMV with and
  without `apply_to_heating`, the half-open range, the models without the argument unchanged, and, with EnergyPlus 25.1,
  a July week with the aPMV and five January days with the PMV: sums equal to D1, `Check3_PpdWeightedHours` without
  mismatches, the EMS outputs identical with both backends but those calculated from the PMV, within 1e-9, the
  rounding of the thermal comfort thermostats); `tests/core/test_long_term_discomfort.py` 10 passed (Method C
  half-open, `Table` of timestep outputs); `tests/core` 1469 passed, 2 skipped (golden master byte-identical);
  `tests/parametric_and_optimisation` 517 passed; the Sphinx build with the same 35 warnings; the modified modules
  compile with Python 3.9.
- Next step: H4.

### 2026-11-10
#### [done] H2: T0 of `te_ref_nl` from the weather file (branch `v1.2.0`)
- Context: task H2 of v04 §7 (finding B1-1, verdict #8 in `notes/decisions.md`): van der Linden et al. (2006) define Ti
  with the maximum and minimum of the whole day ("the day under study and the three preceding days", v03 §11), and the
  EMS took for T0 those of the hours of the day so far, so Te,ref drifted within the day.
- Changes: new module `accim.sim.schedule_files` (`write_schedule_file`, `remove_schedule_file`, `schedule_file_path`,
  `model_folder`, `SCHEDULE_TYPE_LIMITS`; shared with H6): a CSV file of hourly values (a header row, one column, the
  values as `repr` writes them) in the folder of the model, and a `Schedule:File` object with its absolute path, Any
  Number, no interpolation, 60 minutes per item and, where the IDD has the field, Adjust Schedule for Daylight Savings
  No. `accim.sim.ems.outdoor_metric`: `MID_RANGE_SCHEDULE` ('ACCIS Outdoor Mid Range'), `MID_RANGE_FILE_SUFFIX`,
  `MID_RANGE_SENSOR` ('OutdoorMidRangeToday'), `mid_range_values(epw)` (the mean of the maximum and minimum of the day
  of each hour, from 1 January, 8760 or 8784 values; `ValueError` for other weather files), `reads_mid_range(idf)`;
  `zone_program_lines(..., mid_range_sensor)`: the branch of `te_ref_nl` sets `OutdoorMidRange` to the sensor or to
  `Tmid_1` (before: the running (max+min)/2 of the day so far, or the outdoor temperature before the end of its first
  hour); `set_outdoor_metric_code` writes the schedule, the CSV file and the sensor when a zone has `te_ref_nl` and the
  weather file is given (removes them otherwise, and with the code), warns without it, and writes the programs again
  (beginning with PMOT) when they begin with the values of a weather file without the sensor and a zone has
  `te_ref_nl`. `get_setpoint_ems_programs`/`print_setpoint_ems_code` (the branch and the legend), `compute_setpoints`
  (it gives the sensor the value of the day in each timestep), and the docstrings of AddAccis, `verify_accim_simulation`
  and `param_accis.modify_CustAST_metric`; section 4.2.2 of the detailed use.
- Measured with EnergyPlus 25.1: the *Schedule Value* sensor of a `Schedule:File` at `BeginTimestepBeforePredictor` has
  the value of the day of the timestep from its first timestep (four days of March, 6 timesteps per hour); EnergyPlus
  read the file with a relative name (next to the IDF, run from another folder) and with an absolute path of 139
  characters (the Input Output Reference recommends a full path and says 100 characters at most).
- Provisional choices (`notes/questions.md`): the CSV file in the folder of the model with its absolute path; the
  schedule only in the models with a zone with `te_ref_nl`, and the programs written again (beginning with PMOT) when
  they begin with a weather file but do not read it.
- Files: `accim/sim/schedule_files.py` (new), `accim/sim/ems/outdoor_metric.py`, `accim/utils/ems_code.py`,
  `accim/sim/preview.py`, `accim/sim/accis.py`, `accim/utils/verification.py`,
  `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `tests/core/test_outdoor_metric.py`,
  `tests/core/test_schedule_files.py` (new), `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§33), `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_outdoor_metric.py` 42 passed (the reference temperature of the ATG with T0 of the whole day with the weather file and of the previous day without it, against pandas; `mid_range_values`; the EMS code; AddAccis and modify_accis with the schedule, the CSV file and the sensor, and the rewriting of the programs; with EnergyPlus 25.1, `verify_accim_simulation` without mismatches in check 4 and Te,ref of each timestep equal to its equation from the weather file to 1e-9 K, and the EMS and API backends identical with te_ref_nl and the schedule); `tests/core/test_schedule_files.py` 4 passed; `tests/core` 1386 passed, 2 skipped (golden master byte-identical); `tests/parametric_and_optimisation` 511 passed; the Sphinx build with the same 35 warnings; the new and modified modules compile with Python 3.9.
- Next step: H3.

### 2026-11-10
#### [done] F3: the indicators of the adaptation to the indoor climate (branch `v1.2.0`)
- Context: task F3 of block F (`notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4 F3 and §7; it has no prompt of its own in
  `notes/PROMPTS_COPILOT_bloque_F_v02.md`, and v04 §5 #35 and §6.8 postpone the cooling effect of A6 to it as an
  indicator, not a setpoint): the columns of `Table` of the SET and the PMV of the SET of EnergyPlus, the causal TSV,
  the hours within the causal band and T_rm_in, an indicator of overcooling, the neutrality by exposure Tn_exp of
  Parkinson et al. (2020, Fig. 6) and the design of the validation study.
- Changes: new module `accim.data.postprocessing.indoor_adaptation` (`ENERGYPLUS_OUTPUTS`, `EXPOSURE_NEUTRAL_TEMPERATURE`,
  `OVERCOOLING_TEMPERATURE`, `EXPOSURE_DIFFERENCE`, `TABLE_INDICATORS`; `exposure_neutral_temperature`,
  `indoor_running_mean`, `causal_band_hours`, `overcooling_hours`, `exposure_hours`, `table_indicators`);
  `Table(indoor_adaptation_indicators=False)` and the attribute `indoor_adaptation_indicators` (in its JSON file); the
  outputs of the Pierce model and of the cooling effect averaged (`_AVERAGED_OUTPUTS`), kept with
  `standard_outputs=True`, with block and building values (the longer names in `_LONGER_OUTPUTS`, so that the SET is not
  added up with the PMV of the SET) and renamed `<zone>_SET_Pierce (°C)`, `<zone>_SET_Pierce_PMV`,
  `<zone>_CoolingEffect (°C)`, `<zone>_CoolingEffect_PMV` and `<zone>_CoolingEffect_PPD` (not `SET` and `PMV_SET` as
  the proposal writes: `SET (°C)` is the SET of the hook, and `<zone>_PMV`, the PMV of Fanger, would be part of
  `<zone>_PMV_SET`); `optional_output_columns.comfort_hours()` adds `HoursInCausalBand (h)`;
  `accim.sim.people.add_thermal_comfort_outputs` and `THERMAL_COMFORT_OUTPUTS`, and `CoolingEffectASH55` in
  `THERMAL_COMFORT_MODELS`, checked against the choices of the field in the IDD of the model (the planning of the fields
  is now `_comfort_model_changes`, so that several models are added or none); the GUI box and log of the indicators;
  section 4.7.6 of the detailed use (the outputs, the indicators and the design of the validation study mapped to the
  functions of accim), notes in 4.7.5, 4.9.2 and 4.10; the API pages of `indoor_adaptation` and of
  `accim.sim.ems.drift_limiter`, which F2 had not added (its docstring had `|...|`, a substitution of reST: now
  `abs(...)`).
- Measured: the outputs of the three models exist for each People object of the sample model with EnergyPlus 25.1
  (2 days of July: cooling effect 0.16–0.25 K with the air velocity schedule of 0.137 m/s; SET 23.5–30.4 °C).
- Decisions and provisional choices: the record of `notes/decisions.md` (F3); in `notes/questions.md`: the SET of the
  indicators is that of the Pierce model of EnergyPlus for every simulation; both variants of the overcooling are
  counted in the cooling season of the ACCIS, with one threshold (22 °C by default, or the reference heating
  setpoint given); T_rm_in is calculated from the rows of the table for every simulation; the 2.5 K of the band of
  Tn_exp is the default although the proposal marks it as inferred; case (i) of the validation study.
- Files: `accim/data/postprocessing/indoor_adaptation.py` (new), `accim/data/postprocessing/main.py`,
  `accim/data/postprocessing/optional_output_columns.py`, `accim/sim/people.py`, `accim/sim/ems/drift_limiter.py`
  (docstring), `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_indoor_adaptation.py` (new),
  `tests/core/test_pierce_set.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`,
  `docs/source/api/accim.data.postprocessing.rst`, `docs/source/api/accim.sim.ems.rst`, `CHANGELOG.md`, `TODO.md`,
  `CAMBIOS_CODIGO_v1.2.0.md` (§32), `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_indoor_adaptation.py` 20 passed (the formulas of the sources computed in the tests, the running mean against the Erl of the limiter of F2 to 1e-9 K, `Table` with `rename_cols` True and False and two occupant instances in a zone, `add_thermal_comfort_outputs` on the sample model, and a simulation of 4 days with EnergyPlus 25.1 whose indicators are those of the outputs); `tests/core` 1377 passed, 2 skipped (golden master byte-identical: no output IDF changes); the Sphinx build with the same 35 warnings as before; the new and modified modules compile with Python 3.9.
- Next step: H2.

### 2026-11-10
#### [done] F2: the limiter of the drift of the setpoints by the indoor thermal history (branch `v1.2.0`)
- Context: task F2 of block F (`notes/PROMPTS_COPILOT_bloque_F_v02.md`, `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §4 and §6), after Parkinson, de Dear & Brager (2020), Energy and Buildings 206, 109559, with decisions 6 and 7 of the author (copied in `notes/decisions.md`).
- Changes:
  - `accim/sim/ems/drift_limiter.py` (new): `DRIFT_MODES`, `ARGUMENTS`, `INPUTS`, `DEFAULTS`, `OUTPUTS`, `check_drift_arguments`, `drift_inputs` (the inputs of a zone from the arguments given, those of the zone or the defaults), `program_lines` (ApplyDriftLimiter_<zone>: the targets AHST − AHSTtol and ACST − ACSTtol; out of the warm-up, the flush of `sum_T_occ_<zone>`/`n_occ_<zone>` at the change of DayOfYear into T_rm_in and the state of the rate, the accumulation of `<zone>_OpT` with `Occ_count_<zone>` > 0, the clamp of the rate or of the window, and AHST/ACST rewritten and rounded where it changes them; `DriftLimitedHours_<zone>`), `init_program_lines`, `set_drift_limiter_code` (inputs declared, programs, the run line before SetASTnoTol, outputs, InitDriftLimiter at BeginNewEnvironment; idempotent), `has_drift_limiter`, `zone_outputs`.
  - `accim/sim/ems/inputs.py`: the six optional inputs, and `input_values` with `drift_inputs`. `accim/sim/generation.py`: the fields of `GenerationArguments` and `zone_input_arguments`. `accim/sim/accis.py`: the arguments of `AddAccis` (validation, `ValueError` with `setpoint_type='pmv'`, `set_drift_limiter_code` for each output IDF at the frequencies of its EMS outputs, `_ems_output_frequencies`) and of `modify_accis` (None keeps them; `drift_inputs` with the inputs of the zone; `ValueError` if no zone has or gets the limiter, or for a model of an earlier version).
  - `accim/utils/ems_code.py`: the arguments in `get_setpoint_ems_code` and `get_setpoint_ems_programs` (InitDriftLimiter first, ApplyDriftLimiter_<zone> before SetASTnoTol, the legend); `accim/sim/preview.py`: `compute_setpoints` raises a `ValueError` with `drift_mode`; `accim/utils/verification.py`: check 4 compares the targets of the zones with the limiter (`Check4_DriftTargetAHST`/`ACST`, with `compute_setpoints` without the minimum and maximum) and not their applied setpoints.
  - Parametric module: `param_accis.modify_DriftMode` (codes 0/1/2 or names; 0 turns it off), `modify_MaxDriftRate`, `modify_AlphaIndoor`, `modify_DeltaCool`, `modify_DeltaHeat`, `modify_InitTrmIn` (`_set_drift_input`); `params_dicts` (predefined and custom models); the classes of `parameters.py`.
  - GUI: `forms.DRIFT_FIELDS`, `drift_arguments` (in `add_accis_arguments` and the calls of the EMS code), `PREDEFINED_MODEL_PARAMETERS`/`CUSTOM_MODEL_PARAMETERS`; `app.py`: the fields in the frame of the minimum and maximum (disabled with the PMV).
  - `Table`: the outputs in `optional_output_columns.ZONE_OUTPUTS`.
  - Docs: section 4.2.7 (new) and 4.7.5 of the detailed use, `parametric_and_optimisation.rst`.
- Measured with EnergyPlus 25.1 (1–30 April, Seville, window in Block1:Zone1 and rate in Block1:Zone2): both backends identical; T_rm_in 25.6–26.3 °C in the first 12 days, the heating setpoint of the window 24.6–25.3 °C instead of 19–20.8 °C (252 occupied hours limited in the month), and the rate never active (the adaptive targets move less than 0.5 K a day).
- Provisional decisions (`notes/questions.md`): the setpoint applied the previous day is that of its last timestep; the days without occupied hours do not change T_rm_in; the parameter `drift_mode` takes the codes 0, 1 and 2, and 0 turns the limiter off.
- Files: `accim/sim/ems/drift_limiter.py`, `accim/sim/ems/inputs.py`, `accim/sim/generation.py`, `accim/sim/accis.py`, `accim/utils/ems_code.py`, `accim/sim/preview.py`, `accim/utils/verification.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `params_dicts.py`, `parameters.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `accim/data/postprocessing/optional_output_columns.py`, `tests/core/test_drift_limiter.py`, `tests/parametric_and_optimisation/test_drift_parameters.py`, `tests/core/test_table_optional_outputs.py`, `tests/parametric_and_optimisation/test_legacy_names.py`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§31), `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_drift_limiter.py` 11 passed (with the Erl interpreter: a 5 K step of the targets reached after 10 days at 0.5 K/day, the first occupied day and the warm-up, the window and T_rm_in, `initial_T_rm_in` and the minimum of B5; `drift_mode=None` gives byte-identical output IDFs; AddAccis, modify_accis, the hook before the limiter, the errors, the EMS code, the GUI; with EnergyPlus 25.1, both backends identical, T_rm_in of a pandas calculation from the outputs within 1e-4 K, the window and the rate in the outputs, and `verify_accim_simulation` without mismatches); `tests/parametric_and_optimisation/test_drift_parameters.py` 2 passed; `tests/core` 1356 passed, 2 skipped (golden master byte-identical); `tests/parametric_and_optimisation` 511 passed; the Sphinx build with the same 35 warnings as before; the new and modified modules compile with Python 3.9.
- Next step: F3.

### 2026-11-10
#### [done] F1: comfort standard 24, INT Sun2026 SET, on the hook of the SET by bisection (branch `v1.2.0`)
- Context: task F1 of block F (`notes/PROMPTS_COPILOT_bloque_F_v02.md`, `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §3, §4, §6; v04 §4.6 and §7), on `SetSetpointHook(method='bisection')` of G3, with the names of H1 and the `tr_mode` decision of 2026-11-10; the causal SET model of Sun, Brager & Schiavon (2026), Energy and Buildings 370, 118097: TSV = 0.11·SET − 2.6.
- Changes:
  - `accim/sim/comfort_hooks.py`: `SetSetpointHook` and `apply_set_setpoints` take `met`, `clo` and `air_speed` None (with `method='bisection'`: read from the People object of each zone in each timestep, sensors `SET_Act_<zone>` (Schedule Value of the activity schedule / `MET_ACTIVITY_LEVEL` = 58.2·1.8 = 104.76 W/met), `SET_Clo_<zone>` (clothing schedule), `SET_CloValue_<zone>` (*Zone Thermal Comfort Clothing Value* of the occupants, the dynamic clothing model), `SET_CloMethod_<zone>` (the calculation method schedule) and `SET_Vel_<zone>`; the clothing source by the *Clothing Insulation Calculation Method*, `clothing_sources`) and `tr_mode` (`TR_MODES`: 'equal_air', the default and the behaviour of A6; 'zone', the air temperature with the mean radiant temperature of the zone, written as (air + MRT)/2); new methods `inverted_temperatures`, `zone_inputs`, `posture` (the posture of the met of each timestep without `position`), `_given`/`_report` for the subclasses; `prepare` also calls the SET with a scalar mean radiant temperature; `set_of_results` raises a `ValueError` for the hooks without their own inputs. `causal_tsv`, `sun2026_set_setpoints` (modes 1 'SET band', 2 'SET neutral +/- offset'; `tsv_limit` 0.5, 0.7/1.0 with a warning; categories 80/90 → 0.5), `Sun2026SetpointHook` (bisection 10–40 °C, 0.05 K, `tr_mode='zone'`; outputs `TSV_causal_<zone>` and `HoursInCausalBand_<zone>`; a warning once per zone without minimum when the heating setpoint falls below 18 °C, `low_heating_setpoints`), `apply_sun2026_setpoints` (People inputs checked, the minimums read with `zone_limits`, the Pierce model and its output added, outputs averaged and summed: `_add_hook_objects(summed=...)`), `sun2026_zone_outputs`.
  - `accim/sim/standards.py`: `ComfortStandard(24, 'INT Sun2026 SET', ...)` with categories 80/90 and comfort modes 1/2; `HOOK_COMFORT_STANDARDS` and `hook_comfort_standard_error`; `accim/sim/generation.py` (`GenerationArguments` and `zone_arguments_errors`), `accim/utils/ems_code.py` (`_checked_arguments`, so also `compute_setpoints`) reject it with that message; `accim/gui/forms.py` (`comfort_standard_choices`) and `accim/sim/prompts.py` do not offer it.
  - `accim/data/postprocessing/optional_output_columns.py`: `TSV_causal` (averaged) and `HoursInCausalBand (h)` (summed) in `ZONE_OUTPUTS`.
  - Tests: `tests/core/test_sun2026_set.py` (new: the setpoints, the catalogue and the rejection, the inversion against `set_tmp` for 0.5/1.0 clo, 0.1/0.8 m/s and 40/70 % in both `tr_mode`, the 15.8 °C case with the minimum of 18 °C in the Erl interpreter and the warning, the inputs of the People objects with a fake controller, the preparation of the model, the dynamic clothing model, the errors, the two weeks with EnergyPlus 25.1 and both backends without the hook); updated: `test_comfort_hooks.py` (the table needs the inputs, `ValueError` instead of `TypeError`; `prepare` makes three calls), `test_ems_code.py` (25 is not a comfort standard; 24 has no EMS code), `test_jpn_aqilah2025.py` (the order of the catalogue), `test_table_optional_outputs.py` (the new outputs), `test_zone_arguments.py` (25 is not a comfort standard; 24 has no EMS code).
  - Docs: sections 4.3, 4.7.5, 4.9.2 (the inputs of the People objects and `tr_mode`) and the new 4.9.3 of the detailed use.
- Measured (scope 6 of the prompt, `notes/decisions.md`): hourly SET of the hook minus the Pierce SET of EnergyPlus, sample model in Seville, EnergyPlus 25.1: 8–14 January −0.080/0.081/0.191 K (Block1:Zone1, mean/mean absolute/maximum) and −0.082/0.083/0.204 K (Block1:Zone2); 15–21 July −0.156/0.156/0.262 K and −0.154/0.154/0.291 K; standing and aligned with the timestep that the sensors read, −0.01 K (winter) and −0.08 K (summer). Occupied hours within the band 60/56.3 of 60 (winter) and 27.8/34.3 of 60 (summer, the VRF system above the cooling setpoint by a median 0.45–0.71 K in those hours).
- Deviations and provisional decisions (`notes/questions.md`): the comfort modes are 1 and 2; the "CustAST_ACSTaul/all and AHSTaul/all limits" of the prompt are applicability limits of the outdoor metric in the ACCIS, so the setpoints of the SET are bounded by the range of the bisection and the minimum and maximum of B5 only; the clothing of the dynamic model is read from its output. The IDF-only backend is a P2 entry of `TODO.md` (scope 5 of the prompt).
- Files: `accim/sim/comfort_hooks.py`, `accim/sim/standards.py`, `accim/sim/generation.py`, `accim/sim/prompts.py`, `accim/utils/ems_code.py`, `accim/gui/forms.py`, `accim/data/postprocessing/optional_output_columns.py`, `tests/core/test_sun2026_set.py`, `tests/core/test_comfort_hooks.py`, `tests/core/test_ems_code.py`, `tests/core/test_jpn_aqilah2025.py`, `tests/core/test_table_optional_outputs.py`, `tests/core/test_zone_arguments.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§30), `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_sun2026_set.py` 18 passed (with EnergyPlus 25.1: the setpoints without the tolerance are those of the bisection with the values of the sensors, bounded by the minimum of 18 °C in Block1:Zone1, within 1e-6; `SET_<zone>`, `TSV_causal_<zone>` and `HoursInCausalBand_<zone>` those of the hook; the hour counters of the ACCIS follow the setpoints of the hook; without the hook, the EMS and API backends give identical results and the outputs of the hook are 0); `tests/core` 1329 passed and 2 skipped up to `test_zone_arguments.py`, whose 32 tests pass once its example of a comfort standard that does not exist is 25 (with the golden master, byte-identical: no output IDF of `AddAccis` changes); `tests/parametric_and_optimisation` 509 passed; the documentation build has the warnings of the baseline; the files compile with Python 3.9.
- Next step: F2.

### 2026-11-10
#### [done] E-F1: the SET of EnergyPlus's Pierce model against pythermalcomfort, measured (branch `v1.2.0`)
- Context: task E-F1 of the review v04 (§7) and of block F (`notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §3 and §5): before F1 (the causal SET of Sun et al. 2026 as a comfort standard, on `SetSetpointHook(method='bisection')`), measure how far the SET of `pythermalcomfort.models.set_tmp` (the one the hooks invert) is from that of EnergyPlus's Pierce two-node model with the same inputs.
- Changes:
  - `accim.sim.people.add_thermal_comfort_model(building, comfort_model, verbose=False)`: adds `'Fanger'`, `'Pierce'` or `'KSU'` (`THERMAL_COMFORT_MODELS`, the choices of the IDDs of EnergyPlus 9.4 to 26.2) in the first empty field Thermal Comfort Model n Type of the People objects (and of the People:Definition objects of the People:Instance objects of EnergyPlus 26.2), keeping the models of the ACCIS; `ValueError` before any change for another model, a People:Instance without its definition or an object without an empty field. `PIERCE_SET_OUTPUT` = `'Zone Thermal Comfort Pierce Model Standard Effective Temperature'` (in the `.rdd` of EnergyPlus 25.1; Engineering Reference 25.2, 19.1.4).
  - Measured (the sample model with the ACCIS, INT EN16798 category II mode 3, `vrf_ac`, a year in Seville, EnergyPlus 25.1, 6 timesteps per hour; `set_tmp` of pythermalcomfort 4.8.1 with the hourly Zone Mean Air Temperature, Zone Mean Radiant Temperature and Zone Air Relative Humidity and the activity, clothing and air velocity schedules of the People objects; body area 1.8258 m², 101325 Pa): pythermalcomfort − EnergyPlus of the hourly means of all the hours of the year, Zone 1 / Zone 2: standing (the posture of EnergyPlus, radiant area 0.72) −0.045 / −0.045 K mean, 0.056 / 0.056 K mean absolute, 0.180 / 0.196 K maximum absolute; sitting (the posture of the hook with 1.2 met or less) −0.116 / −0.116 K, 0.118 / 0.117 K, 0.324 / 0.344 K. The body area and the pressure of the weather file change the result by less than 0.001 K; the difference grows with the SET (about −0.01 K below 26 °C, −0.14 K above 30 °C, standing); the output Zone Thermal Comfort Clothing Value of EnergyPlus 25.1 was 0 with ClothingInsulationSchedule, so the clothing came from the schedule.
  - Recorded in `notes/decisions.md` (the table, the diagnostics and the consequences for F1: the SET of accim is that of EnergyPlus within 0.2 K standing and 0.35 K sitting, slightly lower; F1 keeps the posture of the hook and reports both SET) and in section 4.9.2 of the detailed use.
- Files: `accim/sim/people.py`, `tests/core/test_pierce_set.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§29), `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_pierce_set.py` 2 passed (the helper; the yearly EnergyPlus 25.1 run reproduces the measured table within 0.001 K, skipped without EnergyPlus 25.1), with `test_people_instance.py` and `test_pmv_input_parameters.py` 50 passed; no EMS code nor default changes (golden master unaffected: `add_thermal_comfort_model` is only called on request); the files compile with Python 3.9.
- Next step: F1.

### 2026-11-10
#### [done] H1: the floor and ceiling of the setpoints renamed to the minimum and maximum (branch `v1.2.0`)
- Context: task H1 of the review v04 (§4.5 and §7; decision 8 of block F, `notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md` §6): `heating_setpoint_floor` could be read as a physical floor; the names are public API of 1.2.0.
- Changes:
  - Names: `heating_setpoint_minimum`/`cooling_setpoint_maximum` (arguments of `AddAccis`, `modify_accis`, `zone_arguments`, `get_setpoint_ems_code`, `get_setpoint_ems_programs`, `print_setpoint_ems_code`, `compute_setpoints`, `GenerationArguments`), EMS inputs `AHSTmin`/`ACSTmax` (`setpoint_limits.INPUTS`, `inputs.INPUT_VARIABLES`), checks `Check5_AHSTmin`/`Check5_ACSTmax` (and `_noTol`), parameters and classes `HeatingSetpointMinimum`/`CoolingSetpointMaximum`, modifiers `param_accis.modify_AHSTmin`/`modify_ACSTmax`, GUI fields and labels; the prose of the code, the docs (sections 4.1, 4.2.3, 4.3, 4.6.1, 4.9, 4.10; `parametric_and_optimisation.rst`) and the tests says "the minimum heating setpoint" and "the maximum cooling setpoint" (the local variables and the names of the tests too); the program keeps its name `ApplySetpointLimits_<zone>`.
  - Deprecated aliases: `accim.sim.arguments.DEPRECATED_ARGUMENT_NAMES`; `accim._deprecation` takes `version` (default 1.0.0) in `warn_deprecated`, `rename_legacy_kwargs`, `deprecated_alias` and `accepts_legacy_kwargs` (whose message names the class of an `__init__`: `AddAccis()`); `accepts_legacy_kwargs(DEPRECATED_ARGUMENT_NAMES, version='1.2.0')` on `AddAccis.__init__`, `modify_accis`, `get_setpoint_ems_code`, `get_setpoint_ems_programs`, `print_setpoint_ems_code` and `compute_setpoints`; `check_zone_arguments` renames the old keys with a warning (`ValueError` with both names); `params_dicts.LEGACY_PARAMETER_NAMES` has the old names (warning "since accim 1.2.0"; `rename_legacy_parameter_columns` keeps its message for the names of 0.x); `parameters.HeatingSetpointFloor`/`CoolingSetpointCeiling` and `param_accis.modify_AHSTfloor`/`modify_ACSTceil` are `deprecated_alias`; the GUI reads the old names of the session files (`forms.current_names`, `_pairs`, the rows of the parametric tab). The models with the old EMS inputs (development builds only) must be made again.
- Files: `accim/_deprecation.py`, `accim/sim/arguments.py`, `accim/sim/accis.py`, `accim/sim/generation.py`, `accim/sim/preview.py`, `accim/sim/ems/inputs.py`, `accim/sim/ems/setpoint_limits.py`, `accim/sim/comfort_hooks.py`, `accim/sim/ems/hook_setpoints.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/constants.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `accim/parametric_and_optimisation/params_dicts.py`, `parameters.py`, `funcs_for_besos/param_accis.py`, `main.py`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, tests (`test_setpoint_limits.py`, `test_comfort_hooks.py`, `test_gui.py`, `test_legacy_names.py`, `test_setpoint_limit_parameters.py`, `test_pmv_and_metric_parameters.py`), `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§28), `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core` 1323 passed, 2 skipped (with the golden master, byte-identical: no configuration has a minimum or a maximum); `tests/parametric_and_optimisation` 509 passed. New tests: the old names in the EMS code functions and `compute_setpoints` (warnings and identical results; both names, `TypeError`), in `AddAccis` (warnings; identical output IDFs), `modify_accis` and `zone_arguments` (both names, `ValueError`); the parametric names, classes and modifiers; the GUI sessions. With EnergyPlus 25.1, the B5 tests (checks 4 and 5, both backends identical) pass with the new names. Documentation build with the warnings of the baseline; the files compile with Python 3.9.
- Next step: E-F1.

### 2026-11-10
#### [done] G5: the housekeeping of the review of 1.2.0 (branch `v1.2.0`)
- Context: task G5 of the review v04 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §3.2–§3.5 and §7): findings A3-1, A3-2, B5-1 to B5-3, B1-2, B3-1 to B3-3, E4-1 to E4-3, the tests of §3.4 and the documentation of §3.5, with verdicts #3, #13, #26 and #28 and the data of Qatar of §6.3.
- Changes:
  - Tests without besos (§3.4): `pytest.importorskip('besos')` right before the parametric parts of `test_setpoint_limits.py::test_modify_accis_adds_and_keeps_the_floor_and_ceiling` and `::test_the_models_of_earlier_versions_have_no_floor_nor_ceiling`, and `test_jpn_aqilah2025.py::test_the_valid_combinations_of_the_parametric_module` and `::test_the_models_of_earlier_versions_do_not_have_it` (checked with a plugin that sets `sys.modules['besos'] = None`: 5 skipped); the other tests of `tests/core` that need besos are a P2 entry of `TODO.md`.
  - `processes=0` (§3.4): `accim.sim.energyplus_api.run_simulations(processes=0)` runs the jobs in the current process (`ValueError` for a negative or non-integer number); `run_ep(processes=0)` passes 0 to it with `backend='api'`, and with `backend='ems'` runs the IDFs one after another with eppy's `prepare_run` and `multirunner` (`_run_idfs_in_this_process`; before, eppy took 0 as all the processors).
  - A3 (`accim/sim/pmv_index.py`, `apmv.py`): `APMV_DEFAULT_COEFFICIENTS`; `resolve_adaptive_coefficients` warns for a key with the numeric default on the other side; `both_adaptive_coefficients(key, cooling, heating)` and `apply_apmv_setpoints(adaptive_coefficients=<key>)`; `check_pmv_sign_setpoints`, called by `apply_pmv_index_setpoints` with `'pmv_sign'` before the model changes.
  - B5 (`accim/sim/ems/setpoint_limits.py`): `limit_program_lines` bounds `AHST`/`ACST`, rounds, sets `roundedAHST`/`roundedACST` to the floor/ceiling where they bound them, and bounds `AHSTnoTol`/`ACSTnoTol`; the program runs right after `SetASTnoTol` (`_after_setpoints`; `_insert_run_line(move=True)` moves the line of earlier builds); `warn_crossed_setpoint_limits` (SetInputData_<zone> and SetAppLimits run with the Erl interpreter), called by `AddAccis` and `modify_accis`; the module docstring (B5-3, SetVST). `accim/sim/preview.py` (the order of `compute_setpoints`), `accim/utils/ems_code.py` (the order, the legend and the docstrings), `accim/utils/verification.py` (check 5 with `Check5_AHSTfloor_noTol` and `Check5_ACSTceil_noTol`), `accim/sim/accis.py` (docstrings), the GUI label.
  - B1-2: `accim.sim.ems.erl.format_number` (`numpy.format_float_positional`; `keep_decimal` keeps `.0`), used by `custom_regimes`, `standard_lines`, `outdoor_metric`, `setpoint_limits` and `ems_code`; `outdoor_metric._initial_values` raises a `ValueError` for a weather file without the 12 months.
  - B3: `qat_indraganti2018_hvac.yaml` (both copies) with the data of v04 §6.3; `standard_lines` iterates `sorted(category_offsets)` (ApplyCAT and comfort mode 2); `ComfortStandardDefinition` warns for a cooling offset below 0 or a heating offset above 0; the How-to notebook `using_comfort_standard_registry` reads Qatar (run with `docs/prepare_howto_notebooks.py run --only using_comfort_standard_registry`, 66 s, 0 problems, and exported).
  - E4 (`accim/data/morphing.py`): `fwg_add_uhi=False` unless `pyfwg_arguments` gives it (pyfwg 0.4.0 defaults it to True for the command lines of the versions 3 and 4: `workflow.py`, `final_fwg_params['add_uhi'] = True`); the warning of `fwg_options_ensemble=0` (both engines); the cleanup of the folders after a `ValueError` of pyfwg.
  - Docs (§3.5 and the changes above): sections 4.2.3, 4.2.5, 4.5.1, 4.6 (`processes=0`), 4.7 (the sums of block and building of the quantities that are not additive) and 4.8 (`adaptive_coefficients`, the signs with `'pmv_sign'`) of the detailed use; `parametric_and_optimisation.rst` (`activity_level` with the metabolic correction); `packaging/README.md` (the `BANNER` takes `__version__`); the comment of `_pmv_index_mismatches` on the lines of `monitor_ePMV_<zone>`. E1 ("a few seconds") and E2 ("six categories", the .stat note) were already right.
- Deviations: the floor is also exact after the rounding (the finding only asked it for the ceiling; 19.1 °C with an accuracy of 100 gave 19.11 °C); verdict #13 implemented literally, with `ACSTaul`/`AHSTall` (applicability limits of the outdoor metric); the static setpoints of Qatar are the numbers of v04 §6.3 (20/25.5 °C), although Table B.2 gives 20/26 °C for the offices of category II: the three are provisional in `notes/questions.md`.
- Files: `accim/sim/ems/setpoint_limits.py`, `accim/sim/ems/erl.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/ems/standard_lines.py`, `accim/sim/ems/custom_regimes.py`, `accim/sim/standards.py`, `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/sim/accis.py`, `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/run/run.py`, `accim/sim/energyplus_api/runner.py`, `accim/data/morphing.py`, `accim/gui/app.py`, `accim/sample_files/comfort_standards/qat_indraganti2018_hvac.yaml`, `accim/sample_files/jupyter_notebooks/comfort_standards_registry/` (the YAML copy and the notebook), `docs/source/jupyter_notebooks/comfort_standards_registry/using_comfort_standard_registry.ipynb`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `packaging/README.md`, tests (`test_setpoint_limits.py`, `test_comfort_hooks.py`, `test_apmv_coefficients.py`, `test_energyplus_api.py`, `test_outdoor_metric.py`, `test_comfort_standard_registry.py`, `test_morphing.py`, `test_gui.py`, `test_jpn_aqilah2025.py`), `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.2.0.md` (§27), `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core` 1286 passed, 2 skipped (without the golden master), golden master 35 passed (byte-identical: no configuration has a floor or a ceiling, and the formatter writes the same numbers); `tests/parametric_and_optimisation` 507 passed. New or changed tests: the lines and the exact rounding of the limits in the Erl interpreter (floors 20, 19.1 and 18.6 °C, accuracies 10000, 100 and 10), the setpoints without the tolerance bounded by the floor and ceiling themselves (`compute_setpoints`, two comfort standards, with the tolerance of 0.1 K), the move of the line, the warnings of verdict #13 (INT EN16798 and the custom model); with EnergyPlus 25.1, a winter and a summer week (checks 4 and 5 with 0 mismatches, also `_noTol`; the setpoints exactly 20 and 26 °C) and both backends identical (`check_exact`); the hooks with the limits (order and values); A3 (17 tests); `processes=0` (API in a subprocess and EMS in the process, identical CSVs); the outdoor metrics of EnergyPlus against their equations with pandas (`rmot_alpha`, `te_ref_nl`, `rmot_7day`, `ndrm`, every timestep within 1e-9 °C), the formatter and the missing months; Qatar (data, folder, setpoints), the order of the categories, the warning of the signs; E4 (the default and the override of `fwg_add_uhi`, the warning, the cleanup with `delete_morphing_files` True and False). Documentation build with the warnings of the baseline (35 unique lines); the files compile with Python 3.9.
- Next step: H1 (the rename of the floor and ceiling).

### 2026-11-10
#### [done] G4: JPN Aqilah 2025 with the weather file, and its static setpoints as arguments (branch `v1.2.0`)
- Context: task G4 of the review v04 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §3.1, §3.2 and §7, findings B4-1 and B4-2, verdicts #29 and #30, decision §6.2): comfort standard 23 read the RMOT of EnergyPlus, whose first value in a run period is the sum of equation 19.82 not divided by 1 − α⁷, so its comfort temperature was biased low for about three weeks (the YAML twin 101, `rmot_alpha` initialised from the weather file, has no such transient), and its static setpoints were the literals 20/28. Decisions applied: `rmot_alpha` from the weather file when `AddAccis` gets one, RMOT otherwise with a warning; test 23 vs 101; the arguments `static_heating_setpoint`/`static_cooling_setpoint` (20.0/28.0, EMS keys `StaticAHST`/`StaticACST`) in `AddAccis`, `modify_accis` and `zone_arguments`, for the comfort standards with comfort mode 1 whose standard does not fix static setpoints (only 23; the others ignore them), and the parameters of the parametric module.
- Design (the decisions of the task leave it open): the code of 23 reads `Tout_metric` instead of RMOT exactly when the programs of the outdoor metric of the model begin with the values of a weather file (`begins_with_weather_file`), and then its zones get the inputs of `rmot_alpha` (code 2, α 0.8, 30 days, those of the definition with that metric); otherwise its code reads RMOT and the inputs of the outdoor metric of its zones are not used (`uses_outdoor_metric` does not count them). The switch is applied by `set_weather_file_lines` (branch by branch in `SetComfTemp`, `CountHours_<zone>` and `SetVST`, and whole in `SetAST_CS23_<chunk>`), reverted while `set_comfort_standard_code` and `set_outdoor_metric_code` rewrite the chains (whose exact comparisons expect the lines of accim) and applied again at their end; one decision (`outdoor_metric_needed`) for `set_comfort_standard_code`, `modify_accis` and the parametric module. A model whose programs already begin with the values of a weather file keeps them for 23 (`modify_accis` without `epw`, `modify_ComfStand`); if the alpha of a zone that gets 23 changes while the programs are kept, a warning says that its running mean begins with the value of the weather file for its previous alpha. The static setpoints are inputs of the zones of 23 only (`InputVariable.static_only`), so the output IDFs of the other comfort standards do not change; the models with the code of 23 declare them as global variables (`set_static_setpoint_variables`, also in `add_global_variables`, removed by `set_comfort_standard_code` when the code of 23 goes).
- Measurement (`compute_setpoints`, Seville, category 90, comfort mode 3; 23 without the weather file vs 101): on the first day, hours 2 to 24, 23 is 0.92 K (1 January), 1.47 K (1 April) and 1.93 K (1 July) lower; from day 21, hours 2 to 24, at most 0.024, 0.024 and 0.028 K. In the first hour of each day the two differ for one timestep (23 still reads the RMOT of the previous day, 101 has updated its running mean), up to 0.10 K in the hourly mean (0.1013 K on 2 May from 1 January, 0.52 K in that timestep). So the criterion of the task (|ΔComfTemp| < 0.1 K from day 21, > 1 K on day 1) holds for the transient with the starts of 1 April and 1 July and the hours 2 to 24 (and for all the hours of days 21 to 30), not from 1 January (0.92 K on day 1, hours 2 to 24; 1.30 K in the hourly maximum, which includes the first timestep, RMOT 0) nor in every first hour of the year: the test checks it that way and records it.
- Changes:
  - `accim/sim/ems/static_setpoints.py` (new): `INPUTS`, `ARGUMENTS`, `DEFAULTS`, `COMFORT_STANDARDS` ({23}), `has_static_setpoints`, `check_static_setpoints`, `static_setpoint_values`, `set_static_setpoint_variables`.
  - `accim/sim/ems/setpoint_lines.py`: modes 0 and 1 of 23 read `StaticACST`/`StaticAHST`. `accim/sim/ems/standard_lines.py`: `setpoint_lines` writes the inputs for the comfort standards of `static_setpoints`; `WEATHER_FILE_METRICS`, `weather_file_definition`, `weather_file_lines`.
  - `accim/sim/ems/outdoor_metric.py`: `outdoor_metric_needed`, `weather_file_zones`, `set_weather_file_lines`, the inputs of the zones of 23 in `set_outdoor_metric_code`, `uses_outdoor_metric` without the zones of 23. `accim/sim/ems/programs.py`, `objects.py`, `inputs.py` (`StaticAHST`, `StaticACST`, `static_only`).
  - `accim/sim/accis.py` (`AddAccis`, `modify_accis`: arguments, checks, warnings), `accim/sim/generation.py`, `accim/utils/ems_code.py` (arguments, header, inputs and code with `epw`), `accim/sim/preview.py`, `accim/utils/verification.py` (`Check4_Tout_metric` for 23 with the weather file), `accim/sim/standards.py` (docstring, verdict #30).
  - Parametric module: `param_accis.modify_StaticAHST`, `modify_StaticACST`, `modify_ComfStand` (defaults and the outdoor metric of 23), `_refresh_outdoor_metric_code`, `drop_invalid_param_combinations`; `params_dicts`; `parameters.StaticHeatingSetpoint`, `StaticCoolingSetpoint`. GUI: `STATIC_SETPOINT_FIELDS`, `static_setpoint_arguments`, `weather_file_standards`, the fields in the comfort models of the tab *1. Add the ACCIS*, the weather file enabled with 23.
  - Golden master: `s01` to `s06` and `s09` (the models of `add_accis_to_idf`, with the code of all the comfort standards) written again: their only differences are the static lines of 23 with the inputs and the object of the global variables `StaticAHST`, `StaticACST`; the 22 configurations of `AddAccis` do not change.
  - Docs: sections 4.1 (the table of the arguments), 4.2 (JPN Aqilah 2025, and the arguments of the zones), 4.2.5, 4.3, 4.3.1 and 4.10 (the GUI) of the detailed use; `docs/source/api/accim.sim.ems.rst`.
- Files: `accim/sim/ems/static_setpoints.py`, `accim/sim/ems/setpoint_lines.py`, `accim/sim/ems/standard_lines.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/ems/programs.py`, `accim/sim/ems/objects.py`, `accim/sim/ems/inputs.py`, `accim/sim/accis.py`, `accim/sim/generation.py`, `accim/sim/preview.py`, `accim/sim/standards.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/parametric_and_optimisation/params_dicts.py`, `accim/parametric_and_optimisation/parameters.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_jpn_aqilah2025.py`, `tests/core/test_comfort_standard_code.py`, `tests/core/test_gui.py`, `tests/parametric_and_optimisation/test_legacy_names.py`, `tests/core/golden_master/golden/s0[1-6]*.txt.xz`, `s09*.txt.xz`, `docs/source/4_detailed use.md`, `docs/source/api/accim.sim.ems.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_jpn_aqilah2025.py`, 28 tests (13 new or changed): the lines of the static setpoints; the code with the weather file; 23 with the weather file is 101 in every timestep (3 starts, 2 categories, 4 comfort modes, within 1e-9); the transient without it (> 1 K on day 1 and < 0.1 K from day 21, as above); the static setpoints in `compute_setpoints` and their checks; `AddAccis` with the weather file (the IDFs of the other comfort standards identical to those without it and without the static arguments), without it (the warning), with wrong static setpoints; `modify_accis` (RMOT and warning, then `epw`, the static setpoints of the call and of a zone, a model that keeps the weather file for 23); `add_accis_to_idf`; the parameters (besos); and with EnergyPlus 25.1: from 8 January with the weather file, static 19/27 and comfort mode 0 in a zone, check 4 with 0 mismatches in 2016 timesteps (also `Check4_Tout_metric`) and `Tout_metric_<zone>` that of `compute_setpoints` within 1e-6; the EMS and API backends give identical CSV files (`check_exact=True`) with the weather file and static 21/26, and without it as before. `tests/core/test_comfort_standard_code.py` (its helper sets the static inputs of the zones of 23): 15 passed. `tests/core/test_gui.py`: 132 passed. Golden master: 35 passed after writing again the 7 files above. The full `tests/core`: 1269 passed, 2 skipped (with the golden master apart); `tests/parametric_and_optimisation`: 507 passed (`test_legacy_names.py` lists the two new parameters among those without names of accim 0.x). Python 3.9: the changed files compile. The documentation build: the warnings of the baseline (two references to the label of section 4.2 without a title, which MyST cannot resolve, fixed).
- Next step: G5.

### 2026-11-10
#### [done] G3: the SET in the callbacks of EnergyPlus (method 'bisection'), its outputs and the documentation of A6 (branch `v1.2.0`)
- Context: task G3 of the review v04 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §3.1 and §7, findings A6-1 to A6-4, verdict #35): the table of A6 rested on "`set_tmp` cannot run in the callbacks of EnergyPlus", while the review ran it there with Python 3.12 and numba 0.68.1; block F needs the SET in the callbacks; the prepared model had no outputs of the air and radiant temperatures; `position='standing'` by default; the insensitivity of the SET of ASHRAE 55 to low air speeds and the cost of the JIT were undocumented. The rule of the session: if `set_tmp` crashes in the callbacks, warm it up before `run_simulation`, then try `NUMBA_DISABLE_JIT=1`, and record the versions and the outcome here before falling back to the table.
- Experiments (a script outside the repository: the sample model with the ACCIS, 15 July, a hook that calls `set_tmp` with an array of two values and with numbers at every BeginTimestepBeforePredictor, `run_simulation` in its own process; Python 3.14.3, numba 0.68.1, pythermalcomfort 4.8.1, EnergyPlus 25.1, Windows): (1) no call before: the process stops with an access violation (exit code -1073741819), twice, also with the cache of numba on disk; (2) one call with numbers and one with an array before `run_simulation`: completed, 5340 callbacks (first 0.65 ms); (3) one call with numbers only before it: completed (so the specialisation for arrays compiles fine inside the callbacks); (4) `NUMBA_DISABLE_JIT=1`: pythermalcomfort fails (`AttributeError: 'function' object has no attribute 'py_func'`, its `heat_index_lu` uses `.py_func`), so it is not an option; (5) the library of the API of EnergyPlus loaded (`load_energyplus_api('25.1')`) and then the same calls: the process stops at the first call, outside any callback. So the access violation is the first call of `set_tmp` (numba) in a process that has loaded the library of the API of EnergyPlus, not the callback itself; this is why the warm-up of A6 (before the simulation, but in a process with the library loaded, or in the parent of the simulation process) did not help. With an empty cache of numba (`NUMBA_CACHE_DIR`), importing pythermalcomfort took 13.6 s and the first SET 2.3 s; with the cache, 2.0 s and 0.02 s. In `run_ep`, the first version of `prepare_hooks` (after `load_energyplus_api`) broke the process pool (the same access violation in the worker), and moving it before `load_energyplus_api` fixed it.
- Changes:
  - `accim/sim/comfort_hooks.py`: `SetSetpointHook(..., position=None, ..., method='table')`: `method='bisection'` calculates the setpoints in each timestep and the SET of each zone (`SET_<zone>`, from the sensors `SET_MAT_<zone>`, `SET_MRT_<zone>`, `SET_RH_<zone>`), with `prepare()` (one SET with numbers and one with an array of two values); `position=None` is 'sitting' with 1.2 met or less, 'standing' above; `zone_set()`, `keys`. `apply_set_setpoints(..., method='table', output_frequencies=None)`: the three sensors, the outputs of EnergyPlus *Zone Mean Air Temperature*, *Zone Mean Radiant Temperature* and *Zone Air Relative Humidity* of the zones (at the frequencies of the EMS outputs of the model by default, `_model_output_frequencies`), and `SET_<zone>` with the bisection. `set_of_results(results, hook)`: the SET of each zone in each row of the results. `SET_METHODS`, `set_zone_outputs()`. The statement on `set_tmp` reworded in the docstrings (module, class), with the documentation of the JIT cost, of the air speeds below which the SET of ASHRAE 55 does not change (0.1 m/s; about 0.16 m/s at 1.1 met and 0.21 m/s at 1.2 met, from `two_nodes_gagge.py` of pythermalcomfort 4.8.1: `air_speed = max(v, 0.1)` and `h_cc = max(h_cc, 5.66·(met − 0.85)^0.39)`), of the posture and of the weighting of the air and radiant temperatures (measured: posture 0.004–0.008 K heating and 0.05 K cooling; |tr − ta| = 3 K, 0.10 K heating and 0.07 K cooling).
  - `accim/sim/energyplus_api/runner.py`: `prepare_hooks()` (exported by `accim.sim.energyplus_api`), which `run_simulation` calls before `load_energyplus_api`.
  - `accim/data/postprocessing/optional_output_columns.py`: `SET_<zone>` in `Table`, `<zone>_SET (°C)`, averaged, with block and building values (the test of the optional outputs against `accim.sim` checks it).
  - Docs: sections 4.9, 4.9.2 and 4.7.5 of the detailed use. `CHANGELOG.md` (the entry of A6), `CAMBIOS_CODIGO_v1.2.0.md` §25 (and a correction in §21), the correction noted in the entry of A6 of this log and in the decision of A6, `notes/decisions.md` (G3), `TODO.md` (the task of A6 in the callbacks closed), `notes/work-log.md`.
  - Deviations: none from the task; the tolerance of the bisection stays 0.1 K (A6), the position default follows v04 §3.3 A6-4, and the table stays the default (v04 §3.1).
- Files: `accim/sim/comfort_hooks.py`, `accim/sim/energyplus_api/runner.py`, `accim/sim/energyplus_api/__init__.py`, `accim/data/postprocessing/optional_output_columns.py`, `tests/core/test_comfort_hooks.py`, `tests/core/test_table_optional_outputs.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_comfort_hooks.py`, 28 tests (5 new, 3 changed): the posture by default; the bisection with a fake controller (the setpoints and `SET_<zone>`, `prepare()` with numbers and an array, not with the table, pickle); `prepare_hooks`; `set_of_results` (synthetic results, from the CSV file, missing outputs); the prepared model (sensors, outputs of EnergyPlus and of the SET, keys); and with EnergyPlus 25.1 and `run_ep(backend='api')` in a new process, two days by bisection (Python 3.14.3: no access violation): the setpoints without the tolerance and `SET_<zone>` are those of the values that the sensors read (copied by a program of the test into reported variables), within 1e-6, and `set_of_results` of the CSV is within 0.05 K of it in the median (the outputs are means of the timestep); the table test still passes. `tests/core/test_comfort_hooks.py` and `test_energyplus_api.py`: 58 passed; `test_table_optional_outputs.py` and `test_table_pmv_index.py`: 47 passed. No EMS code of the ACCIS changes (the hook only adds sensors and outputs), and no IDF of `AddAccis`. Python 3.9: the changed files compile. The documentation build: the same 59 warning lines as before the session.
- Next step: G4.

### 2026-11-10
#### [done] G2: the running mean of ASHRAE 55 of EnergyPlus with a run period from the 2nd to the 30th of January (branch `v1.2.0`)
- Context: task G2 of the review v04 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §3.1 and §7, finding E1-1, and the doc finding of E2): `energyplus_running_means` and `compute_setpoints` gave a PMOT 0.142361 °C above that of EnergyPlus 25.1 with a run period from 8 January (the P1 task found with B5). The reviewer traced it in `ThermalComfort.cc` (25.1, `CalcThermalComfortAdaptiveASH55`): for a run period that begins on day D of January with 2 ≤ D ≤ 30, the branch that wraps the year reads the days 1 to D − 1 of January and then the last days of December, so the scalar `avgDryBulbASH` keeps the mean of 31 December, and the first `BeginDayFlag` writes it over the mean of D − 1 January (the slot 30 of the window), where it stays for 30 days; on 1 January and from the 31st the last day read is the day before the run period, so nothing changes; RMOT is not affected.
- Changes:
  - `accim/sim/preview.py`: in `_energyplus_daily`, the daily mean of the day before the run period is that of 31 December in the windows of PMOT when the run period begins on the 2nd to the 30th of January; docstrings of `energyplus_running_means` and `compute_setpoints`.
  - `accim/utils/verification.py`: the docstring says six categories of checks (not four); check 4 documents the January start and, when the weather file has a .stat file next to it, its summary says that EnergyPlus took PMOT from its monthly means (if it was next to the weather file of the simulation), which `energyplus_running_means` does not reproduce.
  - Docs: sections 4.3.1 and 4.6.1 of the detailed use. `CHANGELOG.md`: the entries of E1 (also "a year in a few seconds" instead of "about a second", v04 §3.5: 3.3 s measured by the reviewer) and E2. `CAMBIOS_CODIGO_v1.2.0.md` §24, `TODO.md` (the P1 task of the 0.14 °C closed), `notes/work-log.md`.
- Files: `accim/sim/preview.py`, `accim/utils/verification.py`, `tests/core/test_preview.py`, `tests/core/test_verification.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: `energyplus_running_means('Seville_Present.epw', 6, '08/01')` now gives 10.574306 °C on 8 January and 9.678426 °C on 14 January, the values of EnergyPlus 25.1 recorded in the task, and the step leaves the window on 7 February. `tests/core/test_preview.py` (2 new tests): with a weather file whose daily means are the number of the day, from 8 January, PMOT has 31 December in place of 7 January in its 30 windows and not after them, RMOT has no step, and the starts on 1 January, 31 January and 1 March do not change; and with EnergyPlus 25.1, the sample model from 8 January to 20 February (44 days, hourly; INT EN16798 and INT ASHRAE 55): the setpoints of both zones are those of `compute_setpoints` (within 1e-4 °C), and RMOT and PMOT those of `energyplus_running_means` (within 1e-9 °C). `tests/core/test_verification.py`: the note of a .stat file, and the zones of the hooks of G1 not checked. Both files: 44 passed. No other test starts between the 2nd and the 30th of January (grep), and no IDF or EMS code changes (no golden master or backends to compare). The documentation build (with pandoc, which this server lacked and was installed for the build with `pip install pypandoc_binary`): 59 warning lines, the same set as the build of the commit before the session (`0f8bb62`, in a worktree), after G1 and after G2.
- Next step: G3.

### 2026-11-10
#### [done] G1: the hooks of the ATHB and of the SET and the hour counters and outputs of the ACCIS (branch `v1.2.0`)
- Context: task G1 of the review v04 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §3.1 and §7, finding A4/A6-1): `AthbSetpointHook` and `SetSetpointHook` wrote only the actuators `AHST_Act_<zone>`/`ACST_Act_<zone>`, after the programs of the ACCIS, so `CountHours_<zone>`, `CountHoursNoApp_<zone>`, the long-term discomfort of C2 and the outputs `Adaptive ... Setpoint Temperature_<zone>` used the adaptive setpoints that the thermostats no longer followed. The task asks for option (a): the hook updates `ACST`, `AHST`, `ACSTnoTol`, `AHSTnoTol` and the rounded setpoints, and the counting programs run after it (option (b), counters of their own, only if (a) is not viable). The counters run inside `RunACCIS_<zone>`, with the variables of each zone, right after SetAST and SetASTnoTol, while the hooks of the controller run after all the programs of the calling point, so the setpoints of the hook have to enter the programs of the zone right after SetAST: option (a) is viable that way.
- Changes:
  - `accim/sim/ems/hook_setpoints.py` (new): the program `ApplyHookSetpoints_<zone>` (`if HookSetpoints_<zone> == 1`: `AHST = HookAHST_<zone>+AHSTtol`, `ACST = HookACST_<zone>+ACSTtol`, the lines of ROUNDING; then `HookSetpoints_<zone> = 0`), run by `RunACCIS_<zone>` right after `run SetAST`; `InitHookSetpoints` (the flags and setpoints to 0) with its calling manager at BeginNewEnvironment; `set_hook_setpoints_code()` (idempotent: the hooks of the ATHB and of the SET share the objects), `hook_zones()`, `program_lines()`, `zone_variables()`.
  - `accim/sim/comfort_hooks.py`: both hooks have `runs_before_programs = True` and give their setpoints through the new variables (`_give_setpoints`) instead of the actuators; run after the programs, they raise a `RuntimeError` (the programs of the timestep would not take their setpoints); `_add_hook_objects` adds the code of `hook_setpoints`; docstrings.
  - `accim/sim/ems/setpoint_limits.py`: `ApplySetpointLimits_<zone>` runs after `ApplyHookSetpoints_<zone>` when the zone has it (`_after_setpoints`), so the floor and ceiling of B5 bound the setpoints of the hooks (D5), whichever is added first.
  - `accim/run/run.py`: `run_ep(hooks=...)` passes the hooks whose `runs_before_programs` is True as `before_programs`, and the others as `after_programs`.
  - `accim/utils/verification.py`: check 4 does not check the zones whose setpoints a hook sets (they are not those of `compute_setpoints`), with a line in the summary.
  - Docs: sections 4.9, 4.9.1 (the mechanism, what follows the hook and what does not, `setpoint_tolerance=0`, `before_programs`), 4.9.2 and 4.6.1 of the detailed use; `api/accim.sim.ems.rst`. `CHANGELOG.md` (the entries of A4 and A6 describe the final behaviour), `CAMBIOS_CODIGO_v1.2.0.md` §23, `TODO.md` (task G1 removed), `notes/decisions.md` (G1, and the decisions of A4 and A6 partly superseded), `notes/questions.md` (the tolerance), `notes/work-log.md`.
  - Decision taken provisionally (in `notes/questions.md`): the setpoints of a hook are the limits of the comfort band (the setpoints without the tolerance), and the thermostats get them with the tolerance of the setpoints of the zone, as the adaptive setpoints; so the thermostat setpoints of A4 and A6, not released yet, change by the tolerance (0.1 K by default: the outputs of the models with hooks change on purpose; `setpoint_tolerance=0` gives the setpoints of the hook as they are). The comfort temperature and the applicability limits of `CountHours_<zone>` stay those of the comfort standard of the zone.
- Files: `accim/sim/ems/hook_setpoints.py`, `accim/sim/comfort_hooks.py`, `accim/sim/ems/setpoint_limits.py`, `accim/run/run.py`, `accim/utils/verification.py`, `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.sim.ems.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_comfort_hooks.py`, 23 tests (5 new, 6 changed): the fake controller (the hooks set the variables of `hook_setpoints`, not the actuators; after the programs, a `RuntimeError`); `run_ep` routes the hooks (`before_programs`/`after_programs`); the model (the programs and their order after SetAST and before the floor and ceiling, whether these are added before or after the hook; `InitHookSetpoints` at BeginNewEnvironment; idempotent); the Erl interpreter with the programs of one zone (INT EN16798 II, tolerance 0.1, C2): without the hook, the adaptive setpoints; with 22/26 °C, the thermostats 22.1/25.9 °C, the setpoints without the tolerance 22/26 °C, the rounded ones 22.1/25.8999 °C, the comfortable and discomfortable hours, the hot hours and the long-term discomfort of 26.5 °C counted with them, the flag used once; and the floor and ceiling bounding them. With EnergyPlus 25.1 (15–21 July, sample model, API backend): the setpoints without the tolerance are those of the bisection of the ATHB (and of the table of the SET), the schedules those with the tolerance (within 1e-4), the occupied comfortable hours those of the operative temperature of the previous timestep within them (the rows within 1e-3 K of a setpoint left out); both backends: the model with the hooks' objects without a hook, identical (`check_exact=True`), and constant setpoints (21.5/26.5 °C) given by a hook with the API backend and by the same lines at the top of `RunACCIS_<zone>` with the EMS backend, identical (`check_exact=True`: schedules 21.6/26.4 °C, setpoints without the tolerance 26.5 °C, comfortable hours). `tests/core/test_setpoint_limits.py`, `test_verification.py`, `test_golden_master.py`, `test_energyplus_api.py` and `test_long_term_discomfort_counters.py`: 119 passed; the golden master unchanged (no output IDF of `AddAccis` changes). Python 3.9: the changed modules and the tests compile.
- Next step: G2.

### 2026-11-10
#### [done] Step 0 of the review v04: the verdicts of the author on the 36 provisional decisions, and the blocked tasks unblocked (branch `v1.2.0`)
- Context: the independent review of the session of the proposals of 1.2.0 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md`, with the structured results in `notes/attachments/revision_v1.2.0_hallazgos.json`) gives the verdicts of the author on the 36 provisional decisions of `notes/questions.md` (§5) and the decisions that unblock the tasks of `TODO.md` (§6); the task of the session (2026-11-10) makes them binding, asks to move the 36 entries to `notes/decisions.md`, to update `TODO.md` and to add the P1 task of the renaming of B5 (§4.5), and answers the open question of v04 §4.4 (`tr_mode`).
- Changes: `notes/decisions.md`: three new entries: the decision on `tr_mode` (with `'zone'`, the inverted air-temperature setpoint becomes Top_sp = (ta_sp + tr_zone)/2, with the mean radiant temperature of the previous timestep, written to the operative-temperature thermostats of the ACCIS, whose radiative fraction is 0.5; with `'equal_air'`, as it is); the decisions of v04 §4.5 and §6; and the verdicts, with the 36 entries of `notes/questions.md` moved as they were (their provisional option kept), each with its status and verdict (29 accepted, 7 changed: #3, #8, #13, #20, #28, #29, #35; #30 changed with a weather file); the status of the decisions of 2026-11-09 and 2026-11-10 that pointed to `notes/questions.md` now points to the verdicts. `notes/questions.md`: no open questions. `TODO.md`: B2 (metric of each regime), B4 (static setpoints, with the running mean begun with the weather file of G4), B3 (Qatar and several regimes), C2 (Method C for the setpoints based on the PMV) and A5 (clothing as a function of the outdoor temperature) unblocked with the decisions; A6 rewritten (the Erl way discarded, the cooling effect to F3, the SET in the callbacks as G3); the cause of the 0.14 °C of E1 (finding E1-1); the reference command line of E4; new tasks G1, G5, H1 (the P1 renaming of B5), H2, H4, block F (E-F1, F1, F2; F3) and the ATHB in mixed mode (verdict #34); CIBSE TM52/TM59 and the notebook of the Future Weather Generator stay blocked.
- Files: `notes/decisions.md`, `notes/questions.md`, `TODO.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the 36 entries moved by a script that checks that each one gets exactly one verdict and that the numbers 1 to 36 are all used; the radiative fraction of the operative-temperature thermostats checked in `accim/sim/hvac/schedules.py` (`TypOperativeTempControlSch`) and `accim/sim/hvac/existing.py`; no code changes.
- Next step: G1.

### 2026-11-10
#### [done] The report of the session of the proposals of 1.2.0 (branch `v1.2.0`)
- Context: the author asked, once the list of proposals was finished or blocked, for a report with the proposals and their commits, the deviations from the v03 prompts, the entries added to `TODO.md`, the provisional decisions of `notes/questions.md`, the tests and the comparisons of the backends, and the blocked items with the information they miss.
- Changes: `notes/INFORME_SESION_v1.2.0_2026-11-10.md` (new, in English as the notes of the vault; the name is that of the author), from this log, `notes/questions.md`, `TODO.md` and the commits of the branch (`aff9cfc` to `eec5f8e`).
- Files: `notes/INFORME_SESION_v1.2.0_2026-11-10.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the commits, test counts and comparisons of the report checked against the entries of this log and `git log`; no code changes.
- Next step: the answers of the author to the provisional decisions (`notes/questions.md`) and to the blocked tasks (`TODO.md`).

### 2026-11-10
#### [done] D2, completed: the optional outputs of the ACCIS and of the ATHB in `Table` (branch `v1.2.0`)
- Context: D2 (v03: "Reconocer `ePMV_<zone>`, `e_<zone>`, `Activity_corrected_<zone>`, `aPMV_<zone>`, `ATHB_PMV_<zone>`, `Tout_metric`, `HoursBelow_*_<zone>` en las tablas de renombrado (`rename_cols`) y en `time_plot`/`wrangled_table`; unidades: adimensional, W/persona, °C, h") was done on 2026-11-09 for the PMV-based setpoints, before the outputs of A4, B1 and B5 existed, with a task in `TODO.md` for them (and `CustomRegime_<zone>` of B2). With A4 done, the task was no longer blocked, so it was done after A6 and R-06, before the report, so that D2 is complete; the outputs of C2 (`report_long_term_discomfort`), of the same kind, too. An experiment (outside the repository) simulated 3 days of April of the sample model with the custom model, `custom_outdoor_metric='rmot_7day'` and `epw`, two regimes, `report_hours_below=[18, 17.5]`, `report_long_term_discomfort=True` and `apply_athb_setpoints` (EnergyPlus 25.1, API backend with the hook): the columns are `EMS:Tout_metric [C](Hourly)`, `EMS:Tout_metric_Block1_Zone1 [C](Hourly)`, `EMS:CustomRegime_Block1_Zone1 [](Hourly)`, `EMS:HoursBelow_17p5_Block1_Zone1 [H](Hourly)`, `EMS:Degree Hours Above Upper Limit_Block1_Zone1 [KH](Hourly)`, `EMS:Hours Above Upper Limit_Building [H](Hourly)`, `EMS:ATHB_met_Block1_Zone1 [MET](Hourly)`, `EMS:ATHB_clo_Block1_Zone1 [clo](Hourly)`...; `Table` (daily, `frequency_agg_func='sum'`) dropped them all with `standard_outputs=True`, and without it kept their EMS names in capitals, without block and building values, and added up the ATHB_PMV (6.36 instead of 0.265), the clothing and the metabolic rate.
- Changes:
  - `accim/data/postprocessing/optional_output_columns.py` (new, as `pmv_index_columns`): `LONG_TERM_OUTPUTS`, `ZONE_OUTPUTS` (name in `Table`, averaged over time, block and building values), `HOURS_BELOW`, `OUTDOOR_METRIC`, `OUTDOOR_METRIC_NAME`, `BUILDING`; `averaged_outputs()`, `standard_outputs()`, `comfort_hours()`, `zone_columns()` (exact outputs, longest first; `HoursBelow_<T>_<zone>` with the temperature, which has no `_`, back in lower case) and `other_columns()` (the outdoor metric of the model and the building outputs of C2).
  - `accim/data/postprocessing/main.py`: `_averaged_outputs()` adds those of the new module (`EMS:Tout_metric` and `EMS:CustomRegime` move there from `_AVERAGED_OUTPUTS`, the same columns averaged); the standard outputs; `_add_pmv_index_levels` is `_add_zone_output_levels`, with the columns of both modules; the renaming (`rename_cols`); `format_table(type_of_table='comfort hours')` also takes the hours below the temperatures and above and below the limits.
  - Names: `Block1:Zone1_CustomRegime`, `Block1:Zone1_HoursBelow_18 (h)`, `Block1:Zone1_HoursBelow_17p5 (h)`, `Block1:Zone1_Hours Above Upper Limit (h)`, `Block1:Zone1_Degree Hours Below Lower Limit (Kh)` (those of the indicators of `Table(long_term_indicators=True)`), `Building_Hours Above Upper Limit (h)` (the EMS sums of all the zones), `Block1:Zone1_ATHB_PMV`, `Block1:Zone1_ATHB_clo (clo)`, `Block1:Zone1_ATHB_met (met)`, `Tout_metric (°C)`; the outdoor metric of each zone keeps its EMS name, as the comfort temperature and the setpoints of each zone. Block and building values for the hours, the degree hours and the ATHB.
  - Docs: section 4.7.5 of the detailed use (new), a sentence in sections 4.2.2, 4.2.3, 4.2.4, 4.2.6 and 4.9.1, `api/accim.data.postprocessing.rst`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §22 (and §1, §7), `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`, `TODO.md` (the task of D2 removed).
  - Decisions taken provisionally (in `notes/questions.md`): the outdoor metric of each zone keeps its EMS name (`<zone>_Tout_metric (°C)` would contain `Tout_metric (°C)`, and the figures would take the zones with the metric of the model); the outputs of C2, which v03 does not list in D2, with the names of the indicators of D1; no block and building values for the regime and the outdoor metric of the zones.
- Files: `accim/data/postprocessing/optional_output_columns.py`, `accim/data/postprocessing/main.py`, `tests/core/test_table_optional_outputs.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.data.postprocessing.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_table_optional_outputs.py`, 18 tests: the names and units against the modules of `accim.sim` that create the outputs (`long_term_discomfort.OUTPUTS` and `BUILDING`, `comfort_hooks.zone_outputs`, the prefixes of `custom_regimes`, `outdoor_metric` and `setpoint_limits`, `hours_below_variable` with 18, 17.5 and −2); with the three fake models of the tests of D2 (one People object in each zone, a People object of two zones named after their spaces, two People objects in a zone) and the column names of the experiment: the names, that no name contains another one, the means and sums over a day, the block and building values (also with an excluded zone, which the EMS building sums keep); `rename_cols=False`; `standard_outputs=True`; the table `'comfort hours'` (with and without `rename_cols`); `time_plot` (one column for each name) and `wrangled_table` (two models in two cities); and one with EnergyPlus 25.1: 8–9 January of the sample model with all the options and the objects of the ATHB (EMS backend, so its outputs are 0), whose daily values in `Table` are the means or sums of the hourly CSV, and whose `Building_<name>` are `Building_Total_<name> (summed)`. The tests of `Table` and of the outputs (`tests/core/test_table*.py`, `test_long_term_discomfort.py`, `test_custom_regimes.py`, `test_session.py`, `test_postprocessing_utils.py`, `test_gui.py`, `test_outdoor_metric.py`, `test_setpoint_limits.py`): 352 passed. No output IDF or EMS code changes (no golden master or backends to compare). `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1783 passed, 2 skipped (the test with the jar of the Future Weather Generator, and that of EnergyPlus 26.1, not installed); golden master unchanged. Python 3.9: the module, `main.py` and the tests compile, and the module imports. The documentation build has the same 59 warning lines (a warning of before of the docstring of `format_table` is now one line lower).
- Next step: the report of the session.

### 2026-11-10
#### [done] C3: the initiative R-06 in `ROADMAP.md` (branch `v1.2.0`)
- Context: C3 (to decouple the parametric module from besos) and E3 are out of the scope of the list of the author for this session: only the initiative R-06 goes to `ROADMAP.md`, as v03 (§5, C3) writes it.
- Changes: `ROADMAP.md`: [R-06] "Parametric and optimisation module without besos" (long term, accim 2.0; dependencies: E3 and the regression tests of the full workflow), with the text of v03 unchanged, after R-05.
- Files: `ROADMAP.md`, `DEVLOG.md`.
- Verification: the text is that of v03 (§5, C3), line by line; no code changes.
- Next step: the report of the session (`notes/INFORME_SESION_v1.2.0_2026-11-10.md`).

### 2026-11-10
#### [done] A6: the setpoints of the standard effective temperature (SET) and of the PPD with the Python API (branch `v1.2.0`)
- Context: A6 is the last proposal of the list of the author. v03 (A6, no prompt, and no adjustment in the brief) gives two ways for the setpoints of the SET: (a) a proportional control in Erl of the temperature setpoint from the SET of the previous timestep (`T_sp = T_sp_prev + k·(SET_target − SET_prev)`, with saturation, k ≈ 0.8; "sencillo pero con retardo y posible oscilación") and (b) a hook of the API backend, as A4, with `pythermalcomfort.models.set_tmp` and bisection on the operative temperature ("exacto"); the setpoints of the PPD of the categories of ISO 7730:2025 (Table A.1: I < 6 %, II < 10 %, III < 15 %, IV < 25 %), equivalent to the PMV ±0.2/0.5/0.7/1.0, "se resuelve con A2"; and names the setpoints by cooling effect (the outputs of the model `CoolingEffectASH55` of the People objects) without a design. It gives no defaults for the SET setpoints, the metabolic rate, the clothing or the air speed. pythermalcomfort 4.8.1 was installed for A4.
- Changes:
  - `accim/sim/comfort_hooks.py`: the code of A4 shared by both hooks: `_bisect` (the vectorised bisection of both setpoints), `_model_zones` (the checks of the model; the ATHB and the SET set the same thermostats, so a model can only have one of them) and `_add_hook_objects` (the sensors, and the global variables and outputs only when the hook has some). New: `standard_effective_temperature` (`set_tmp(..., limit_inputs=False, round_output=False).set`, lazily imported; an `ImportError` that says `pip install accim[comfort]`), `SET_TEMPERATURE_RANGE` (10–40 °C, the limits of the air and mean radiant temperatures of `set_tmp`), `SetSetpointHook` (required `set_cooling_setpoint`, `set_heating_setpoint`, `met`, `clo` and `air_speed`, and `position`; a `UserWarning` out of the limits of the inputs of pythermalcomfort; `operative_temperatures(relative_humidity)`; `table`, the setpoints of each relative humidity from 0 to 100 %, every 1 %, made in `__init__`; `setpoints_of_humidity`, their linear interpolation, clipped to 0–100 %; `__call__` at `BEGINTIMESTEPBEFOREPREDICTOR`: `SET_RH_<zone>` → `AHST_Act_<zone>` and `ACST_Act_<zone>`; picklable) and `apply_set_setpoints` (the sensor `SET_RH_<zone>`, with the key of `<zone>_OpT`; no global variables or outputs, so no `output_frequencies`). Module docstring.
  - `setup.py`: the comment of the extra `comfort` (it serves the SET too). `accim/run/run.py`: the docstring of `hooks` of `run_ep` (the hook of the SET; the same hooks run in every simulation of the folder).
  - Docs: section 4.9.2 of the detailed use (new) and a note in 4.8 (the setpoints of the PPD of the categories of ISO 7730:2025, Table A.1, are those of the PMV of `apply_pmv_setpoints`, also category IV, ±1.0). `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §21, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`, `TODO.md` (two tasks).
  - Found: `set_tmp` of pythermalcomfort 4.8.1 (numba) stops EnergyPlus 25.1 with an access violation (exit code -1073741819) at its first call from a callback of the Python API (a hook that only calls it), also with a warm-up before the simulation and in a thread with a stack of 64 MB, while `pmv_athb` works there; the cause was not found (task in `TODO.md`; corrected on 2026-11-10 by G3: the access violation is specific to this environment, Python 3.14.3 with numba 0.68.1, and happens at the first call of `set_tmp` in a process after the library of the API of EnergyPlus has been loaded, in a callback or not; a call before loading it avoids it, and the review of 1.2.0 ran it in the callbacks with Python 3.12 and numba 0.68.1). With the other inputs fixed, the setpoints of the SET depend only on the relative humidity, so the hook tabulates them when it is made (about 1.5 s: 101 bisections of about 14 ms) and interpolates them in the callbacks, where nothing of pythermalcomfort runs.
  - Deviations from v03 and decisions taken provisionally (in `notes/questions.md`): only the way (b), with the table instead of a bisection in each timestep; no output of the SET of the zones (`standard_effective_temperature` calculates it after the simulation from their outputs); no defaults for the SET setpoints, met, clo and air speed (v03 gives none); full air-conditioning only and every timestep, as A4; the setpoints of the PPD are not new code, but those of the PMV of A2, documented (as v03 says); the way (a) and the cooling effect wait for the author (blocked task in `TODO.md`: v03 does not say which index is kept within which setpoints, nor whether the air speed or the temperature is controlled). The arguments of the hook are not in the model, as for A4, so neither `verify_accim_simulation` nor the GUI handle these setpoints (the task of A4 and A6 in `TODO.md`); `print_setpoint_ems_code` does not change (the EMS code does not).
- Files: `accim/sim/comfort_hooks.py`, `accim/run/run.py`, `setup.py`, `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_comfort_hooks.py`, 6 new tests (18 in total): the SET against `set_tmp` of pythermalcomfort (also sitting, and rounded with its limits of the inputs); the bisection brackets the setpoints within 0.1 K for 3 humidities and gives the limits of the range out of it; the table (101 rows; the interpolation between two rows, within the tolerance of the exact setpoints; humidities above 100 %), the hook with a fake controller (other calling points, both zones) and pickle; the checks of its arguments and the warnings; `apply_set_setpoints` (the sensors, no global variables, EMS outputs or `Output:Variable` objects; the exclusion of the ATHB and the SET in both orders; mixed mode); and one with EnergyPlus 25.1: 15–21 July of the sample model (`vrf_ac`, INT EN16798 category II, comfort mode 3, timestep) with `run_ep(backend='api', hooks=[hook])` in a process of its own (the setpoints of the schedules are those of the table with the relative humidity of the previous timestep within 1e-3 K, and within the tolerance those of the exact bisection, every 50 timesteps). The EMS code does not change (applying the setpoints only adds sensors), so there is no new comparison of the backends: that of A4 (the model without a hook, identical with both, `check_exact=True`) still passes. Golden master unchanged. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1765 passed, 2 skipped. Python 3.9: the module, its tests and `setup.py` compile, and the module imports (without pythermalcomfort). The documentation build has the same warnings as before (59 lines).
- Next step: R-06 in `ROADMAP.md` (C3) and the report of the session.

### 2026-11-10
#### [done] A4: the setpoints of the adaptive thermal heat balance (ATHB) with the Python API (branch `v1.2.0`)
- Context: A4 is the next proposal of the list of the author: its prompt (v03) asks for `accim/sim/comfort_hooks.py` with `AthbSetpointHook` (an `after_programs` hook of the API backend that computes the ATHB-PMV of each zone with `pythermalcomfort.models.pmv_athb`, lazily imported, from the zone mean air temperature, mean radiant temperature, relative humidity, a given air speed and met and RMOT, and finds by bisection to 0.1 K the operative temperatures of the heating and cooling ATHB setpoints, written to the setpoint schedule actuators of the ACCIS), `apply_athb_setpoints(building, ...)` (sensors, outputs `ATHB_PMV_<zone>`, `ATHB_clo_<zone>`, `ATHB_met_<zone>`) and a `hooks` argument of `run_ep` only with `backend='api'`; the brief adds D10 (pythermalcomfort only under the extra `accim[comfort]`) and reading `help(ErlController)` first (done: `get(name, program)`, `set(name, value)`, `hook(controller, calling_point)`). pythermalcomfort was not installed: 4.8.1 (the version of v03) was installed from PyPI; it needs Python 3.11 or later. Its source has the equations of v03 (`met_adapted`, `clo_adapted`, the thermal load, the ATHB_PMV rounded to 3 decimals) and returns only the ATHB_PMV.
- Changes:
  - `accim/sim/comfort_hooks.py` (new): `athb_met`, `athb_clo`, `athb_pmv` (an `ImportError` that says `pip install accim[comfort]`), `ATHB_TEMPERATURE_RANGE` (10–30 °C, the air temperatures with which ISO 7730:2025 uses the PMV, v03 C1), `AthbSetpointHook` (checked arguments; `operative_temperatures(humidity, trm)`: both setpoints by one vectorised bisection, the limits of the range outside it; `__call__` at `BEGINTIMESTEPBEFOREPREDICTOR`: `RMOT`, the sensors of each zone, `AHST_Act_<zone>`/`ACST_Act_<zone>`, `ATHB_PMV/clo/met_<zone>`; `setpoints`; picklable), `apply_athb_setpoints` (the ACCIS of accim 1.0.0 or later, full air-conditioning, once: sensors `ATHB_MAT/MRT/RH_<zone>` with the key of `<zone>_OpT`, global variables, averaged EMS outputs, `Output:Variable` objects), `zone_outputs`.
  - `accim/run/run.py`: `run_ep(..., hooks=None)`: with `backend='api'`, the `after_programs` of `run_simulations`; with `'ems'`, `NotImplementedError`.
  - `setup.py`: the extra `comfort` (`pythermalcomfort>=4.8; python_version >= "3.11"`).
  - Docs: section 4.9.1 of the detailed use (new; the equations, the hook, an example), 4.9 (`hooks`), section 2 (the extra), `api/accim.sim.rst`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §20, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`, `TODO.md`.
  - Deviations and decisions taken provisionally (in `notes/questions.md`): full air-conditioning only (in mixed mode the windows follow the setpoints of the ACCIS); the setpoints in every timestep, as the ACCIS; the range of 10–30 °C (an argument); the ATHB_PMV of each zone from its air and radiant temperatures; at the first timestep of each environment the running mean is 0 (as for the ACCIS); no cache (about 1 ms for each zone and timestep: a week of two zones in 16 s). Test (3) of v03 (ATHB_PMV within the setpoints in the hours with the HVAC on) does not hold strictly in the sample model, whose VRF exceeds the cooling setpoint by up to 1.0 K while it cools (690 timesteps of 1008; ATHB_PMV up to 0.63), and the ATHB_PMV of the zone uses its air and radiant temperatures; the tests check instead that the setpoints of the schedules are those of the bisection. The sensors read the last values of the previous timestep, and the outputs are the means of each timestep, so the ATHB_PMV of the outputs is not that of the reported temperatures (58 of 1007 timesteps equal within 1e-9); the setpoints are (exact with the humidity and the running mean of the previous row). The arguments of the hook are not in the model, so `verify_accim_simulation` does not check these setpoints (`TODO.md`).
- Files: `accim/sim/comfort_hooks.py`, `accim/run/run.py`, `setup.py`, `tests/core/test_comfort_hooks.py`, `docs/source/4_detailed use.md`, `docs/source/2_installation.md`, `docs/source/api/accim.sim.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_comfort_hooks.py`, 12 tests: the equations (trm 18 °C, met 1.1, test 2 of v03), and against pythermalcomfort (its ATHB with the clothing of `athb_clo` is that of its own behavioural adaptation); the bisection brackets the setpoints within 0.1 K for 5 running means and 3 humidities, and gives the limits out of the range; the hook with a fake controller (setpoints, outputs, fixed clothing, missing sensors, other calling points); the checks of its arguments; pickle; without pythermalcomfort; `apply_athb_setpoints` and its errors (mixed mode, without the ACCIS, twice); `run_ep` with hooks and the EMS; and two with EnergyPlus 25.1: 15–21 July of the sample model (`vrf_ac`, INT EN16798 category II, comfort mode 3, timestep) with `run_ep(backend='api', hooks=[hook])` in a process of its own (the setpoints of the schedules are those of the bisection with the humidity and the running mean of the previous timestep, within the tolerance, exact in the experiment; the clothing and metabolic rate those of the running mean; more than 90 % of the cooling setpoints differ from the adaptive ones by more than 0.1 K), and the same model without the hook with the EMS and the API backends, identical (`check_exact=True`), with the outputs of the ATHB at 0. Golden master unchanged. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1759 passed, 2 skipped. Python 3.9: the module, `run.py`, the tests and `setup.py` compile, and the module imports (without pythermalcomfort). The documentation build has the same warnings as before (59 lines).
- Next step: A6.

### 2026-11-10
#### [done] E4: the future weather files with pyfwg (branch `v1.2.0`)
- Context: E4 is the next proposal of the list of the author. v03: "`accim.data.morphing.morph_epws()` delega opcionalmente en `pyfwg` (Future Weather Generator) y acepta TMY de `pyweatherfiles`; sólo si están instalados (`accim[weather]`). Cuaderno: EPW presente → EPW futuros → `run_ep` → `Table` con los indicadores de D1"; no prompt, and no adjustment in the brief. pyfwg was not installed (pyfwg 0.4.0 installed from PyPI for this proposal, which adds it to an extra; its API was read in its installed source); pyweatherfiles 0.0.0 was installed (0.0.1 on PyPI).
- Changes:
  - `accim/data/morphing.py`: `morph_epws(..., engine='java', pyfwg_arguments=None)`. `engine='pyfwg'` (`_morph_with_pyfwg`) imports pyfwg (an `ImportError` that says `pip install accim[weather]`), checks with `pyfwg.detect_fwg_tool` that the jar is the global tool (`ValueError` for Europe, CORDEX...; an unidentified jar is left to pyfwg), and calls `pyfwg.morph_epw_global(epw_paths=[epw], fwg_jar_path, output_dir=<folder of the EPW>/<name>, temp_base_dir=<that folder>/pyfwg_temp, delete_temp_files=delete_morphing_files, fwg_show_tool_output=True, fwg_gcms, fwg_create_ensemble, fwg_month_transition_hours, fwg_use_multithreading, fwg_interpolation_method_id, fwg_limit_variables, **pyfwg_arguments)` for each EPW, which stays in its folder (paths of any folder are accepted); the future EPWs are renamed `<EPW>_<scenario>.epw` and moved next to it by `_move_scenario_epws`, which the Java engine now uses too (the same moves); a `RuntimeError` at the end lists the EPWs without future EPWs (pyfwg logs the errors of the tool and goes on) or without Java. `pyfwg_arguments` is checked against the signature of `pyfwg.morph_epw_global` (and cannot set the files and folders). Module docstring; constants `SCENARIOS`, `DEFAULT_GCMS` (the default models of before) and `ENGINES`; `epw_filepaths: Any` (it was the builtin `any`).
  - `setup.py`: the extra `weather` (`pyfwg>=0.4.0`, `pyweatherfiles`), as in v03 (E3); accim does not import pyweatherfiles (its EPWs are given by path).
  - Docs: section 4.5.1 of the detailed use (new) and section 2 (the extra); `tests/README.md` (`ACCIM_FWG_JAR`). `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §19, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`, `TODO.md` (two tasks).
  - Deviations from v03 and decisions taken provisionally (in `notes/questions.md`): pyfwg on request (`engine`), not whenever it is installed (the default behaviour does not change); only the global tool (that of the Java engine); the TMY of pyweatherfiles as EPW files by path (no conversion in accim); no notebook: the jar of the tool is not on this machine (blocked task in `TODO.md`). Found: the Java engine gives the tool 8 positional arguments, while pyfwg gives 12 to the version 3 (`_build_command_v3`) and key-value arguments to the versions 4 and 5, so the Java engine may not run the current versions correctly (task in `TODO.md`, to check with the jar).
- Files: `accim/data/morphing.py`, `setup.py`, `tests/core/test_morphing.py`, `tests/README.md`, `docs/source/4_detailed use.md`, `docs/source/2_installation.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_morphing.py`: the 9 tests of before pass unchanged, and 10 new ones (pyfwg mocked: EPWs of the working folder and of another folder with blanks, with and without `delete_morphing_files`; the options and `pyfwg_arguments`; the checks of `engine` and `pyfwg_arguments`; the global tool only; a tool that writes nothing and Java missing, reported after morphing the other EPW; without pyfwg; against the installed pyfwg 0.4.0: `SCENARIOS` are `GLOBAL_SCENARIOS` × `ALL_POSSIBLE_YEARS`, `DEFAULT_GCMS` are in `DEFAULT_GLOBAL_GCMS`, the signature of `morph_epw_global` binds the arguments that `morph_epws` gives, and `detect_fwg_tool` identifies a jar of Europe; and one with the tool, skipped without `ACCIM_FWG_JAR`). `py -m pytest tests/core -q -p no:cacheprovider`: 1240 passed, 2 skipped (the parametric module does not use `accim.data.morphing`). Python 3.9: the module, its tests and `setup.py` compile, and the module imports. The documentation build has the same warnings as before (59 lines). No EMS code or output IDF changes (no golden master or backends to compare).
- Next step: A4.

### 2026-11-10
#### [done] C2: long-term comfort objectives (branch `v1.2.0`)
- Context: C2 is the next proposal of the list of the author. v03 asks, reusing D1, for `hours_outside_range` (Method A), `degree_hours` (Method B) and `ppd_weighted_hours` (Method C) of CEN/TR 16798-2:2019 (Annex D) in `objectives.py`, by zone and building and by warm and cold period, with the categories of EN 16798-1 as ranges, and the acceptable deviations of Table E.1 (Annex E) as constraints of the optimisation; it has no prompt, and the brief no adjustment; CIBSE TM52/TM59 are out of scope (D12).
- Changes:
  - The reducers of besos get one output each (`EPResults(name, frequency, units, data)`, read in `besos/objectives.py`), while the indicators need the operative temperature, the limits and the occupants together, so the EMS counts them. `accim/sim/ems/long_term_discomfort.py` (new): with `report_long_term_discomfort=True`, each zone gets the program `CountLongTermDiscomfort_<zone>`, which `RunACCIS_<zone>` runs right after `CountHoursNoApp_<zone>`: in each occupied timestep, `Hours Above Upper Limit_<zone>` and `Hours Below Lower Limit_<zone>` are the length of the timestep if the operative temperature is above `ACSTnoTol` or below `AHSTnoTol` (Method A), and `Degree Hours Above Upper Limit_<zone>` and `Degree Hours Below Lower Limit_<zone>` the difference times that length (Method B, units `Kh`); 0 without occupants; summed outputs. The building gets their sums (`..._Building`) from the program `CountLongTermDiscomfort_Building` (one zone per line, so the lines do not grow with the zones; eppy writes programs of more than the 131 lines of the IDD), whose calling manager is after those of the zones (the order of the IDF, as `programs.py` already assumes). `set_long_term_discomfort_code(idf, frequencies)` adds them to a model of `add_accis_to_idf`; `has_long_term_discomfort`, `zone_lines`, `building_lines`, `output_names`, `OUTPUTS`.
  - `accim/sim/accis.py`: `report_long_term_discomfort` (False by default) of `AddAccis` and `add_accis_to_idf` (`ValueError` if it is not a boolean, or with `setpoint_type='pmv'`: the inputs of the zones keep their defaults there, so the setpoints of the ACCIS are not those of the control); with `output_type='simplified'`, their `Output:Variable` objects (`_request_outputs`, which `_add_hours_below_outputs` now uses too); `AddAccis.arguments` records it.
  - `accim/parametric_and_optimisation/objectives.py`: `hours_outside_range` and `degree_hours` (checked sums that check the name of the output, `'EMS,<output>_<zone>'`, when the result has it) and `deviation_constraint_bound(occupied_hours, period, level)` (`'<=126.0'` for 2100 h, yearly, 6 %, the format of the constraint bounds of besos and platypus); `accim/data/postprocessing/long_term_discomfort.py`: `deviation_limit` (Table E.1), which `deviation_check` now uses (same expression). `accim/parametric_and_optimisation/main.py`: the four classes forward `report_long_term_discomfort` to `add_accis_to_idf`.
  - `accim/utils/verification.py`: check 6 of `verify_accim_simulation` (each zone from `Occupied Hours_<zone>`, its operative temperature of the previous timestep, through its sensor `<zone>_OpT`, and its setpoints without the tolerance; the building as the sum of its zones; timestep outputs; the first timestep of each environment is not checked). While writing it, an edit dropped the last lines of check 5; `tests/core/test_setpoint_limits.py` caught it and they were restored before the commit.
  - GUI: a box `report_long_term_discomfort` in the frame of the floor and ceiling of the setpoints of the tab of `AddAccis` (`forms.ADD_ACCIS_DEFAULTS`, `add_accis_arguments`: only when checked, `FormError` with the PMV-based setpoints), disabled and left out with them (`AddAccisTab.form`).
  - Docs: section 4.2.6 of the detailed use (new), 4.2 (the table of the arguments), 4.6.1 (check 6), 4.7.4 (`deviation_limit`, the EMS outputs) and 4.10; `parametric_and_optimisation.rst` (the long-term objectives with the selection of outputs and the readers, and the constraint of Table E.1). `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §18, `notes/decisions.md`, `notes/questions.md` (two entries), `notes/work-log.md`, `TODO.md` (three tasks, and the task of `AccimSimulationVerifier`).
  - Deviations from v03 and decisions taken provisionally (in `notes/questions.md`): the EMS counts the indicators, on request; the range is that of the setpoints without the tolerance of the ACCIS (that of the hour counters of accim and of `Table(long_term_indicators=True)`, the limits of the categories of EN 16798-1 with INT EN16798 within its applicability), not fixed ranges; the building is the sum of its zones (as D1); the constraint bound is that of the simulated period (the yearly criterion), and the weekly and monthly criteria are checked after the simulations (`TODO.md`); Method C (`ppd_weighted_hours`) is not counted, since it needs a PMV and limits that the author has to choose (blocked task in `TODO.md`); TM52/TM59, a blocked task (D12). EnergyPlus writes the units of the EMS output variables in capitals (the field has no `\retaincase`): the degree hours are `[KH]` in its outputs. `print_setpoint_ems_code` does not change (the counters do not change the setpoints; as with `report_hours_below` of B5).
- Files: `accim/sim/ems/long_term_discomfort.py`, `accim/sim/accis.py`, `accim/parametric_and_optimisation/objectives.py`, `accim/parametric_and_optimisation/main.py`, `accim/data/postprocessing/long_term_discomfort.py`, `accim/utils/verification.py`, `accim/gui/app.py`, `accim/gui/forms.py`, `tests/core/test_long_term_discomfort_counters.py`, `tests/parametric_and_optimisation/test_objectives.py`, `tests/core/test_long_term_discomfort.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_long_term_discomfort_counters.py`, 22 tests (the outputs; the Erl lines in the interpreter of accim against `hours_outside_range` and `degree_hours` of D1 in 8 cases, also on the limits and with the heating setpoint above the cooling setpoint; the building as the sum; the objects of `add_accis_to_idf` and `AddAccis` with 'standard' and 'simplified', the calling manager of the building after those of the zones; the errors; the models of earlier versions; and four with EnergyPlus 25.1: a winter and a summer week by timestep, check 6 with 0 mismatches in 1007 timesteps for each output of each zone and 1008 for the building, the totals of the functions of D1 with the operative temperature of the previous timestep, the hours above and below equal to `Occupied Discomfortable Hours_No Applicability_<zone>`; the other outputs of a simulation are identical with and without the counters; and both backends with `check_exact=True`); `tests/parametric_and_optimisation/test_objectives.py`, 6 (the reducers, their errors, the bounds of Table E.1 also with `platypus.Constraint`, the reducers with the results of besos `read_eso` of a simulated week, and the classes of the parametric module with and without the argument); `deviation_limit` in `tests/core/test_long_term_discomfort.py`; the GUI (1 new, 1 extended; screenshot of the frame). Backends (`run_ep`, `backend='ems'` and `'api'`, timestep, 1008 rows): January (`vrf_ac`, INT EN16798, category 2, comfort mode 3; 112 columns, 65 of the EMS), April (`vrf_mm`, category 1, comfort mode 2, HVAC mode 1; 123, 76) and July (`vrf_mm`, INT ASHRAE55, category 80, comfort mode 3, HVAC mode 2; 123, 76): largest difference 0.0 in all the columns; times ems 6.2 / 4.8 / 4.4 s, api 8.1 / 7.4 / 7.1 s; building totals above the range 49.2 h / 34.8 Kh, 53.7 h / 114.0 Kh (and 4.2 h / 1.7 Kh below), 0.17 h / 0.015 Kh. A parametric study of the docs (`ParametricSimulation(..., report_long_term_discomfort=True)`, `select_outputs` of the two outputs of the building, readers with `hours_outside_range` and `degree_hours`, categories I and III, 1–7 July): the values of `outputs_param_simulation` are the totals of the CSV of each simulation (10.17 h and 2.31 Kh with category I; 0 with III). Golden master unchanged. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1738 passed, 1 skipped. Python 3.9: the changed modules compile and the counters run in the Erl interpreter. The documentation build has the same warnings as before (59 lines; one new warning of a role in the "Usage" text of a reducer, which napoleon takes as part of "Raises", was fixed).
- Next step: E4.

### 2026-11-09
#### [done] B4: JPN Aqilah 2025, comfort standard 23 (branch `v1.2.0`)
- Context: B4 is the next proposal of the list of the author. v03 gives its scientific basis (Aqilah, Rijal, Yoshida & Nicol 2025: `Tc = 0.38·Trm + 16.9`, equation 8, with `Trm` the running mean of α = 0.8 of McCartney & Nicol, equation 7; applicable from 5 to 30 °C; comfort bands ±1.5 K (90 %) and ±2.0 K (80 %), conclusions 5 and 6) and its design decision (ComfStand 3 does not change; a new ComfStand 23 `JPN Aqilah2025`, or the YAML file of B3; the differences from ComfStand 3 in the docs; static setpoints of 20/28 °C as user values, configurable), but no prompt. Decisions D1 (ComfStand 23 for JPN Aqilah 2025) and D2 (static setpoints 20.0/28.0 °C by default, configurable, documented as a choice of the user) of the brief.
- Changes:
  - `accim/sim/standards.py`: `ComfortStandard(23, 'JPN Aqilah2025', '23 = JPN Aqilah2025', 80/90, comfort modes 0–3)` between 22 and 99; `built_in_definitions()` (its `ComfortStandardDefinition`: metric 'rmot', regime 0.38/16.9 with limits 5–30, offsets ±2.0 (80) and ±1.5 (90), static setpoints (20.0, 28.0), the evidence and citation of v03) and `definition_of(number)` (built-in or registry; `comfort_standard_definition` stays that of the registry).
  - `accim/sim/ems/program_lines.py`: `BUILT_IN_BRANCHES[23]` (SetComfTemp `RMOT*0.38+16.9`, SetAppLimits, ApplyCAT, CountHours and SetVST with RMOT), added at the end of the chains with those of the registry (`_all_branches`; `registered_standards_in` knows them); `setpoint_lines.py`: `SETPOINT_LINES[(23, 0..3)]`; `setast.py`: `MODULAR_COMFORT_MODES[23]`. The literal chains of 1.1.0 do not change, so the filtered chains of the output IDFs of `AddAccis` of the other comfort standards do not change either (and the models of 1.1.0 are still recognised by B1 and B3). A test checks that these literal lines are those that `accim.sim.ems.standard_lines` writes from the definition, and that comfort modes 2 and 3 are those of JPN Rijal with RMOT and the coefficients of equation 8.
  - `accim/sim/generation.py` (`_generates` with `definition_of`), `accim/utils/ems_code.py` (the header of the built-in comfort standard defined by its data: "Comfort standard built in, defined by its data", its metric, static setpoints and evidence), `accim/sim/accis.py` and `param_accis.modify_ComfStand` (a `ValueError` for the models of earlier versions, which lack the code of 23 and of the registry), `param_accis.get_valid_param_combinations` / `drop_invalid_param_combinations` (23: [[80, 90], [0, 1, 2, 3]]); docstrings with the list of comfort standards; `README.md`.
  - Golden master: the 22 configurations of `AddAccis` do not change; `s01`–`s06` and `s09` (the in-memory functions, whose models have the code of all the comfort standards) only gain the code of 23 (231–363 added lines each, none removed; checked with `difflib` against the golden files), written again with `--update-golden`; `tests/core/golden_master/README.md` explains it.
  - Tests updated (the set of the built-in comfort standards changed): `test_comfort_standard_code.py` and `test_outdoor_metric.py` (the whole chains are now those of `set_app_limits_lines()`, `count_hours_lines()`, `set_comf_temp_lines(True)` and `set_vst_lines(True)`), `test_ems_code.py`, `test_prompts.py` and `test_zone_arguments.py` (24, not 23, as an invalid comfort standard), `test_comfort_standard_registry.py` (the branches of 23 before those of the registry).
  - Docs: section 4.2 of the detailed use (the table of the arguments, the list and table of the comfort standards, a paragraph and a table of the differences from JPN Rijal, the transcript of the prompts), 4.2.5 and 4.3 (the full table of the setpoints does not have 23). `CHANGELOG.md` (Added, Changed), `CAMBIOS_CODIGO_v1.2.0.md` §17, `notes/decisions.md`, `notes/questions.md` (two entries), `notes/work-log.md`, `TODO.md` (two tasks).
  - Deviations and decisions taken provisionally (in `notes/questions.md`): the running mean is RMOT of EnergyPlus (CEN 15251, α = 0.8), as for INT EN16798, not the `rmot_alpha` of B1 that the YAML file of B3 uses; the static setpoints are configurable through a comfort standard defined by its data with the same data (B3), not with new arguments (blocked task in `TODO.md`); comfort modes 0–3, with the ISO 7730 static setpoints of the code in comfort mode 2, as the YAML file of v03; no How-to notebook (v03 asks for none; that of B3 compares the same model with JPN Rijal).
- Files: `accim/sim/standards.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/setpoint_lines.py`, `accim/sim/ems/setast.py`, `accim/sim/ems/standard_lines.py`, `accim/sim/generation.py`, `accim/sim/accis.py`, `accim/utils/ems_code.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `README.md`, `tests/core/test_jpn_aqilah2025.py`, `tests/core/test_comfort_standard_registry.py`, `tests/core/test_comfort_standard_code.py`, `tests/core/test_outdoor_metric.py`, `tests/core/test_zone_arguments.py`, `tests/core/test_ems_code.py`, `tests/core/test_prompts.py`, `tests/core/golden_master/golden/` (7 files), `tests/core/golden_master/README.md`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_jpn_aqilah2025.py`, 13 tests (the catalogue and the definition, equal to the YAML file of B3 but its metric; its literal EMS code against the generator of B3 and against JPN Rijal; the EMS code with the evidence; `compute_setpoints` against the formula in comfort modes 0–3, with the static setpoints at the first timestep; the parametric combinations; `AddAccis`, whose output IDFs of comfort standard 1 are identical byte by byte; `modify_accis` on an output IDF of comfort standard 1; the models of earlier versions; and two with EnergyPlus 25.1: 1–7 January, category 80, comfort mode 1, timestep, `verify_accim_simulation` check 4 with 0 mismatches in 1008 timesteps (`Check4_ACST`, `Check4_AHST`, `Check4_ComfTemp` of each zone) and the static 28 °C at the first timestep; and both backends with `check_exact=True`). Backends (`run_ep`, `backend='ems'` and `'api'`, timestep, 1008 rows): January (`vrf_ac`, category 90, comfort mode 1; 100 columns, 53 of the EMS), April (`vrf_mm`, 90, comfort mode 2; 111, 64) and June (`vrf_mm`, 80, comfort mode 3; 111, 64): largest difference 0.0 in all the columns; times ems 5.4 / 4.4 / 4.3 s, api 7.0 / 7.4 / 7.0 s. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1707 passed, 1 skipped, 2 failed: two more tests that took 23 as a comfort standard that does not exist (`test_zone_arguments.py`, now 24) and the chains of a model of `add_accis_to_idf` as the literal ones (`test_outdoor_metric.py`, now those of `set_comf_temp_lines(True)`...); after fixing them, their two files: 65 passed. Python 3.9: the changed modules compile. The documentation build has the same warnings as before (59 lines).
- Next step: C2.

### 2026-11-09
#### [done] B3: comfort standards defined by their data (branch `v1.2.0`)
- Context: B3 is the next proposal of the list of the author. Its prompt asks for a registry of comfort standards in `accim/sim/standards.py`: `ComfortStandardDefinition` (standard, outdoor_metric, regimes, category_offsets with asymmetric offsets, static_setpoints, evidence, citation), `register_comfort_standard()` and `load_comfort_standards(yaml_path)` with the YAML schema of the proposal and clear error messages; the Erl of `SET_COMF_TEMP`, `SET_APP_LIMITS`, `APPLY_CAT`, `COUNT_HOURS` and `setpoint_lines.py` built from the registry for the numbers 100 or more while the built-in comfort standards 0–22 and 99 keep their literal lines (byte-identical output IDFs); the two YAML examples, a How-to notebook, the GUI lists from the registry, `print_setpoint_ems_code` with the evidence block, the docs, `CHANGELOG.md` and `DEVLOG.md`. Decisions D1 (23 is for JPN Aqilah 2025 built in, B4; 100 or more for YAML) and D11 (the two examples of v03; the evidence block is mandatory) of the brief.
- Changes:
  - `accim/sim/standards.py`: `ComfortStandardDefinition` (frozen and checked: number, label without `[]\/:*?"<>|`, outdoor metric of B1 with the new fields `alpha` and `days`, one regime 'always', the offsets of each category, the static setpoints of comfort modes 0 and 1, comfort mode 2 only with the categories 80 and 90, non-empty evidence and a citation), `definition_from_mapping` (the YAML keys; the messages name the file and the key), `register_comfort_standard(definition, replace=False)` (numbers of 100 or more, `FIRST_REGISTRY_NUMBER`; no duplicate labels), `unregister_comfort_standard`, `registered_comfort_standards`, `comfort_standard_definition`, `load_comfort_standards(path, register=True, replace=False)` (a file or a folder; PyYAML imported when used). `accim.sim` exports `load_comfort_standards`, `register_comfort_standard` and `ComfortStandardDefinition`; `setup.py` adds `pyyaml` (already installed with besos).
  - `accim/sim/ems/standard_lines.py` (new): the branches `elseif ComfStand == <n>` of SetComfTemp, SetAppLimits, ApplyCAT and, with a metric other than PMOT, CountHours and SetVST; the setpoint lines of comfort modes 0–3 (comfort mode 2 with the ISO 7730 values of the code, `ISO7730_STATIC_SETPOINTS`; with the coefficients of ASHRAE 55 and PMOT, its lines are those of `SETPOINT_LINES[(2, 2)]`, and comfort mode 3 with those of JPN Rijal, `SETPOINT_LINES[(3, 3)]`); `add_standard_lines` / `remove_standard_lines` (they fill `program_lines.REGISTERED_BRANCHES`, `SETPOINT_LINES` and `MODULAR_COMFORT_MODES`); `metric_variable`, `needs_outdoor_metric_code`, `outdoor_metric_standards`, `standard_inputs`. A negative slope is written as `<intercept>-<metric>*<-slope>`: the Erl interpreter of accim rejected `PMOT*(-0.2)` ("Minus sign used on the right side of multiplication sign", as EnergyPlus).
  - `accim/sim/ems/program_lines.py`: `set_comf_temp_lines`, `set_app_limits_lines`, `apply_cat_lines`, `count_hours_lines`, `set_vst_lines` (the literal chains with the branches of the registry at the end; the literal constants without them) and `registered_standards_in`; `programs.py` (`set_comfort_standard_code`, `code_comfort_standards`, `accis_programs`, `_set_vst_registered_branches`; `add_comfort_standard_code` takes `epw`), `outdoor_metric.py` (`metric_comfort_standards`; `_set_custom_model_lines` keeps the branches of the registry), `inputs.py` (`input_values` gives the zones of a registered comfort standard the inputs of its metric), `accis.py` (`modify_accis` gives them to the zones that keep it, and writes the EMS code of the metric when a zone needs it), `generation.py`.
  - `accim/utils/ems_code.py` (the header has the citation, the metric, the static setpoints and the evidence; the programs of the metric of a registered comfort standard), `accim/sim/preview.py`, `accim/utils/verification.py` (check 4 and `Check4_Tout_metric` for them).
  - Parametric: `param_accis.modify_ComfStand` sets the inputs of the metric of a registered comfort standard (`_set_outdoor_metric_inputs`); `get_valid_param_combinations` and `drop_invalid_param_combinations` include their categories and comfort modes; the workers of `run_parametric_simulation` (`_run_single_evaluation_worker(comfort_standards=...)`) and the evaluations of `run_optimisation` (`evaluator._accim_comfort_standards`, registered by `_patched_eval_func`) receive the definitions of the main process (`patches._register_comfort_standards`), since a new process has no registry.
  - GUI: *Load comfort standards (YAML)...* in the tab *1. Add the ACCIS* (`tasks.load_comfort_standards`, `AddAccisTab.load_comfort_standards` and `refresh_standards`, which keeps the selection and updates the table of the zones; the valid files load even if another is not valid); the weather file `epw` for the registered comfort standards whose metric the EMS calculates (`forms.registered_metric_standards`, `weather_file_arguments`), also in the window of the EMS code; the session files keep the YAML files loaded (`comfort_standard_files`), and opening a session loads them again and lists those not found and the comfort standards that are not registered.
  - Samples: `accim/sample_files/comfort_standards/jpn_aqilah2025_fr.yaml` (101, the data of v03 and D2) and `qat_indraganti2018_hvac.yaml` (102, incomplete: rejected); the How-to notebook `jupyter_notebooks/comfort_standards_registry/using_comfort_standard_registry.ipynb` (with copies of the model, the EPW and the two YAML files; run with EnergyPlus 25.1 and exported with `docs/prepare_howto_notebooks.py`, whose `NOTEBOOKS` has it).
  - Docs: section 4.2.5 of the detailed use (new), and 4.2 (the table of the arguments), 4.3, 4.3.1, 4.6.1 and 4.10; `parametric_and_optimisation.rst`; `3_quick tutorial.md`, `2_installation.md`, `index.rst` (the How-to page); `api/accim.sim.ems.rst`. `CHANGELOG.md` (Added, Changed), `CAMBIOS_CODIGO_v1.2.0.md` §16, `notes/decisions.md`, `notes/questions.md` (four entries), `notes/work-log.md`, `TODO.md` (two blocked tasks).
  - Deviations from v03 (in `notes/questions.md`, decided provisionally): one regime 'always' for each definition (several, pending the author); comfort mode 2 only with the categories 80 and 90, with the ISO 7730 values of the code; the metrics that the EMS calculates go through the inputs `CustAST_metric`, `CustAST_alpha` and `CustAST_days` of the zone (shared with the custom model); the fields `alpha` and `days`; `load_comfort_standards` registers by default; the Qatar file is shipped incomplete (v03 gives neither its metric, nor its band, nor its limits) and rejected; beyond the prompt, the branches of SetVST, the parametric module and its parallel processes.
- Files: `accim/sim/standards.py`, `accim/sim/ems/standard_lines.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/programs.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/ems/inputs.py`, `accim/sim/accis.py`, `accim/sim/generation.py`, `accim/sim/__init__.py`, `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/patches.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/gui/app.py`, `accim/gui/forms.py`, `accim/gui/tasks.py`, `setup.py`, `accim/sample_files/comfort_standards/`, `accim/sample_files/jupyter_notebooks/comfort_standards_registry/`, `docs/prepare_howto_notebooks.py`, `docs/source/jupyter_notebooks/comfort_standards_registry/using_comfort_standard_registry.ipynb`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `docs/source/3_quick tutorial.md`, `docs/source/2_installation.md`, `docs/source/index.rst`, `docs/source/api/accim.sim.ems.rst`, `tests/core/test_comfort_standard_registry.py`, `tests/parametric_and_optimisation/test_registered_comfort_standards.py`, `tests/core/test_gui.py`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_comfort_standard_registry.py`, 43 tests (the two YAML files; 22 errors of the schema; the definitions; files and folders; the registry; the Erl lines, also with negative slopes in the Erl interpreter; the chains and the EMS code of the built-in comfort standards do not change; the evidence; `compute_setpoints` against the formula and in comfort modes 0–3 out of the limits; `AddAccis`, whose output IDFs of comfort standard 1 are identical byte by byte with and without the registry; `modify_accis`; PyYAML; and two with EnergyPlus 25.1), `tests/parametric_and_optimisation/test_registered_comfort_standards.py` (5: the valid combinations, the workers and the evaluations of the optimisation in new processes, `modify_ComfStand`, a plan generated with `EvaluatorEP.generate_building`) and 2 of the GUI. EnergyPlus 25.1, Seville, 1–7 April, JPN Aqilah 2025 (category 80, comfort mode 1, `vrf_mm`, timestep): check 4 of `verify_accim_simulation`, 0 mismatches (`Check4_Tout_metric`, `Check4_ACST`, `Check4_AHST`, `Check4_ComfTemp` of each zone, 1008 timesteps); the How-to notebook, a year (hourly, `vrf_mm`, category 80, comfort mode 3): 0 mismatches in 8760 hours. Backends (`run_ep`, `backend='ems'` and `'api'`, timestep, 1008 rows, without the registry loaded): JPN Aqilah 2025 in April (`vrf_ac`, category 80, comfort mode 1; 103 columns, 56 of the EMS), in June (`vrf_mm`, 90, comfort mode 3; 114, 67) and a comfort standard 102 with RMOT and limits 15–25 °C in January (`vrf_ac`, 90, comfort mode 2, the ISO 7730 setpoints 24/20 °C; 100, 53): largest difference 0.0 in all the columns; times ems 5.4 / 4.5 / 4.1 s, api 7.7 / 8.1 / 6.6 s; and the test of the backends (`check_exact=True`). Golden master unchanged. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1695 passed, 1 skipped (then the session files of the GUI: `tests/core/test_gui.py`, 130 passed). Python 3.9: the changed modules compile, and a YAML file loads and its setpoints run. The documentation build has the same warnings as before (59 lines).
- Next step: B4.

### 2026-11-09
#### [done] B2: several regimes of the custom model (branch `v1.2.0`)
- Context: B2 is the next proposal of the list of the author. Its prompt asks for the frozen dataclass `CustomRegime` in `accim/sim/arguments.py` (slope, intercept, offsets, the four applicability limits, a condition among 'always', 'cooling_season', 'heating_season', 'hvac_off', 'hvac_on', ('metric_below', x), ('metric_above', x) and ('metric_between', (x1, x2)), and an optional `outdoor_metric`), the argument `custom_regimes` of `AddAccis`, an Erl program `SelectCustomRegime` with an `if/elseif` chain (the last regime 'always') that assigns the coefficients of the first regime whose condition holds without changing SetComfTemp, SetAppLimits, ApplyCAT and the setpoint lines of comfort standard 99, the scalar `CustAST_*` arguments as a single regime 'always' (identical output IDFs), a `ValueError` for 'hvac_on'/'hvac_off' without mixed mode, the factory `custom_regime_parameters(n)`, tests with two regimes (`metric_below 10` and 'always') of the Erl text and of a one-week simulation, `print_setpoint_ems_code`, the docs, `CHANGELOG.md` and `DEVLOG.md`. Decision D6 of the brief: the list order is the priority, and the last regime is 'always' or accim appends one with the scalar arguments.
- Changes:
  - `accim/sim/arguments.py`: `CustomRegime` (frozen; checks the eight numbers, normalises the condition to lower case and tuples, and only accepts `outdoor_metric=None`), `REGIME_CONDITIONS`, `METRIC_CONDITIONS` and `check_custom_regimes` (a regime 'always' that is not the last raises a `ValueError`); `accim.sim.CustomRegime`.
  - `accim/sim/ems/custom_regimes.py` (new): `regime_program_lines`, `set_custom_regimes` / `set_zone_custom_regimes` (the program `SelectCustomRegime_<zone>` in the zones of comfort standard 99, run by `RunACCIS_<zone>` right before `SetAppLimits`, the EMS global and output variable `CustomRegime_<zone>` and its Output:Variable objects at the frequencies of the comfort temperature; removed from the other zones and without regimes), `custom_regimes_of` / `parse_regime_program` (the regimes read back from the Erl lines, since eppy drops the comment lines of the programs when it reads an IDF), `hvac_off_lines`, `condition_expression`, `condition_text`. The conditions of the seasons use `COOLING_SEASON_LINES` of `SetAST_Master`, those of the HVAC system the lines of `NoH_NoC_reqs` of `ApplyAST_<zone>` (now public, `program_lines.HVAC_OFF_FROM_COILS` and `HVAC_OFF_FROM_LOAD`), and those of the metric PMOT, or `Tout_metric` (B1 rewrites them as the other programs of the custom model, `_set_custom_model_lines`).
  - `accim/sim/accis.py`: `AddAccis(..., custom_regimes=None)` (checks: `setpoint_type` 'temperature', mixed mode for the HVAC conditions, comfort standard 99 in the output IDFs or in `zone_arguments`) and `modify_accis(..., custom_regimes=None)` (None keeps, a list sets in the zones of the custom model, [] removes; checked before changing the model).
  - `accim/utils/ems_code.py` (`custom_regimes`, `script_type`), `accim/sim/preview.py` (`compute_setpoints` runs the program and reports `custom_regime`; `ValueError` with the HVAC conditions), `accim/utils/verification.py` (check 4 with the regimes of each zone and `Check4_custom_regime`), `accim/data/postprocessing/main.py` (`Table` averages `EMS:CustomRegime`).
  - Parametric: `param_accis.modify_custom_regime`; `params_dicts.custom_regime_parameter` / `custom_regime_modifier` (the parameters `custom_regime_<regime>_<field>` of the accim custom models, through `accis_parameter` and `set_parameters`; applied by BESOS, also in other processes); `parameters.CustomRegimeParameter` and `custom_regime_parameters(n)` (`CustAST_m_1`, `CustAST_n_1`...). This closes the task of C1 in `TODO.md`.
  - GUI: the field *Regimes (custom_regimes)* in the frame of the custom model (`forms.parse_custom_regimes`, `custom_regime_arguments`, `CUSTOM_REGIMES_HINT`), and the EMS code of the window with them and the script type.
  - Docs: section 4.2.4 of the detailed use (new), and 4.2 (table of the arguments), 4.3, 4.3.1, 4.6.1 and 4.10; `parametric_and_optimisation.rst`; `docs/source/api/accim.sim.ems.rst`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §15, `notes/decisions.md`, `notes/questions.md` (four entries), `notes/work-log.md`, `TODO.md`.
  - Deviations from v03 (in `notes/questions.md`, decided provisionally): one program for each zone, `SelectCustomRegime_<zone>` (the HVAC conditions read the sensors of the zone); it writes the inputs `m`, `n`, `CustAST_*`, not ACSToffset, ACSTall... (which ApplyCAT and SetAppLimits would overwrite); the regime appended by D6 is the inputs of `SetInputData_<zone>` (no `else`), not a frozen copy, so `modify_accis` and the parametric module still change it; the output `CustomRegime_<zone>`, which v03 does not ask for; `outdoor_metric` of each regime not implemented (blocked in `TODO.md`, pending the author); the same regimes in all the zones of the custom model; the factory makes parameters of the eight coefficients, not of the values of the conditions.
- Files: `accim/sim/arguments.py`, `accim/sim/ems/custom_regimes.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/outdoor_metric.py`, `accim/sim/accis.py`, `accim/sim/__init__.py`, `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/data/postprocessing/main.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/parametric_and_optimisation/params_dicts.py`, `accim/parametric_and_optimisation/parameters.py`, `accim/parametric_and_optimisation/main.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_custom_regimes.py`, `tests/parametric_and_optimisation/test_custom_regime_parameters.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `docs/source/api/accim.sim.ems.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_custom_regimes.py`, 20 tests (the checks of the regimes and of the list; the Erl text of two regimes, `metric_below 10` and 'always', and of the other conditions, and its parsing; the Erl interpreter at the limits of the conditions; `compute_setpoints` with two regimes, with the seasons and without 'always', with the metric of B1, and a single regime equal to the scalar arguments, which gives the same results; the EMS code; `AddAccis`, whose output IDFs without regimes, and those of the other comfort standards, are identical byte by byte; `zone_arguments`, the metric of B1, the errors, `modify_accis`, the models of earlier versions, `Table`; and three with EnergyPlus 25.1), `tests/parametric_and_optimisation/test_custom_regime_parameters.py` (4, with a two-point design of `custom_regime_1_slope` generated with `EvaluatorEP.generate_building`) and 2 of the GUI. EnergyPlus 25.1, Seville: 1–7 April with three regimes (`metric_below 16`, 'cooling_season' from 5 April and 'always'), at timestep frequency: `verify_accim_simulation`, check 4, 0 mismatches (`Check4_custom_regime`, `Check4_ACST`, `Check4_AHST`, `Check4_ComfTemp` of each zone, 1008 timesteps), and the three regimes in the week; 1–7 June in mixed mode (`vrf_mm`) with 'hvac_off' and 'always': the regime of each timestep is 1 exactly when the coils of the zone were off in the previous timestep, and the setpoints are those of `compute_setpoints` for the regime of each timestep. Backends (`run_ep`, `backend='ems'` and `'api'`, timestep): the April model (`vrf_ac`) 1008 rows × 102 columns and the June model (`vrf_mm`, 'hvac_off') 1008 × 113, largest difference 0.0 in both (14 and 17 columns of the regimes and the setpoints); times ems 4.7 / 4.3 s, api 6.3 / 6.9 s; and the test of the backends (`vrf_mm`, 1–10 April, hourly, three regimes with 'hvac_off') with `check_exact=True`. Golden master unchanged. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1644 passed, 1 skipped. Python 3.9: the changed modules compile and the regimes run. The documentation build has the same warnings as before (59 lines).
- Next step: B3.

### 2026-11-09
#### [done] D1: the indicators of the long-term thermal discomfort (branch `v1.2.0`)
- Context: D1 is the next proposal of the list of the author. Its prompt asks for `accim/data/postprocessing/long_term_discomfort.py` with pure pandas functions for CEN/TR 16798-2:2019 Annex D (Method A, hours and % outside the range; Method B, degree hours by warm and cold side; Method C, PPD weighted), `ppd_from_pmv` (ISO 7730), `deviation_check` (Annex E, Table E.1) and `hours_below`, the option `Table(long_term_indicators=True)` by zone and building for the warm and cold periods with ACSTnoTol/AHSTnoTol as the limits, tests of Table D.1, the docs, `CHANGELOG.md` and `DEVLOG.md`. Decision D8 of the brief replaces the test of Table D.1: Method B analytically, Method C with the PPD of the formula, `ppd_from_pmv` at 0, ±0.5 and ±1 computed with the formula.
- Changes:
  - `accim/data/postprocessing/long_term_discomfort.py` (new): `ppd_from_pmv`, `hours_outside_range` (Method A), `degree_hours` (Method B), `ppd_weighted_hours` (Method C), `deviation_check` with `DEVIATION_LIMITS` (levels '3%' and '6%'), `hours_below`, and `table_indicators` (Methods A and B of each simulation, zone and building of a Table). The functions take Series of each row with the occupancy and the hours of each row, and leave out the rows with missing values. Checked in UNE-CEN/TR 16798-2:2019 (pages 68–71) and ISO 7730:2025 (formula 5).
  - `accim/data/postprocessing/main.py`: `Table(..., long_term_indicators=False)` (last; with True, `ValueError` unless `frequency` is 'timestep' or 'hourly'); the attribute `long_term_indicators` only in the tables that ask for it (the JSON files of the others do not change); `_JSON_ATTRIBUTES`. GUI: the check box of the tab *Table and figures* (`TABLE_DEFAULTS`, `table_arguments`), and the log shows the indicators.
  - Docs: section 4.7.4 of the detailed use (new) and 4.10; `docs/source/api/accim.data.postprocessing.rst`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §14, `notes/decisions.md`, `notes/questions.md` (three decisions taken provisionally: the warm and cold periods are those of the TR; Table gives Methods A and B in an attribute; a PMV equal to the upper limit is within, and `deviation_check` uses the percentages), `TODO.md` (the timestep filter of `Table`).
  - Deviations from v03: the tests follow D8, not Table D.1; `Table` gives Methods A and B (not C, which needs the PMV and its limits, nor the deviations of Table E.1, which depend on the period) in an attribute with a row per simulation, not as columns of `Table.df`; the warm and cold periods are those of the TR (above and below the range), not the seasons.
  - Findings: `Table(source_frequency='timestep', standard_outputs=True)` drops all the outputs (EnergyPlus writes `(TimeStep)`, the filter looks for `Timestep`), in `TODO.md`; Table E.1 rounds 25 % of 175 h (43.75 h) to 44 h, and its weekly total time of 58 h of 166 h does not match 50 %.
- Files: `accim/data/postprocessing/long_term_discomfort.py`, `accim/data/postprocessing/main.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_long_term_discomfort.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.data.postprocessing.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_long_term_discomfort.py`, 9 tests (the PPD against the formula computed in the test, 5 % at 0, 10.2 % at ±0.5, 26.1 % at ±1; the weights 3, 2, 1 and 1, 2, 3 K of Method B for Table D.1, with occupancy, hours of each row and limits of each row; Method A with occupants, missing values and no occupied hours; the PPD weights of Method C; Table E.1 on the working time; the hours below; `Table` on a made-up CSV file of two zones, with and without `rename_cols`, against the calculation of each zone and of the building; its errors; the other tables do not have the attribute), and 2 of the GUI. With the timestep CSV file of a simulation of B5, the indicators of a timestep table equal those calculated directly from the CSV file (zone 1: 60 occupied h, 25.1667 h above and 16.7978 K·h). No EMS code changed (no comparison of the backends). `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1618 passed, 1 skipped. Python 3.9: the changed modules compile and the functions run. The documentation build has the same warnings as before (59 lines; two new ones, the `|...|` of a docstring read as a substitution, were fixed).
- Next step: B2.

### 2026-11-09
#### [done] C1: the parameters of the occupants, the new indices and the custom model in the parametric module (branch `v1.2.0`)
- Context: C1 is the next proposal of the list of the author. Its prompt asks for the Parameter classes `Clo`, `Met`, `AirVelocity` (with `set_pmv_input_parameters`), `ExpectancyFactor`, `HeatingSetpointFloor`, `CoolingSetpointCeiling`, `CustAST_metric`, `CustAST_alpha` and `CustAST_days`, with warnings outside the ranges of ISO 7730:2025 §4 (0.8–4 met, 0–2 clo, 0–1 m/s) and of ASHRAE 55 (clo ≤ 1.5), registered in `params_dicts.py` and in the lists of available parameters, a test with a two-point design of `Clo` that checks the clothing schedule of the generated IDFs, and the docs; its table also has `AdaptiveCoefficientCooling/Heating` (if missing) and the factory `custom_regime_parameters(n)` of B2. The brief replaces `clo`/`met` with `clothing_insulation`/`activity_level` and points to `get_available_params_epmv_setpoints()` as the pattern.
- Changes:
  - `accim/constants.py`: `PMV_BODY_SURFACE_AREA` (1.8 m²), `PMV_INPUT_RANGES` (82.8–417.6 W/person, 0–2 clo, 0–1 m/s) and `ASHRAE55_MAX_CLOTHING_INSULATION` (1.5 clo), checked in ISO 7730:2025 §4 (46–232 W/m², 0–0.310 m²·K/W, 0–1 m/s, A_Du = 1.8 m²) and in the Engineering Reference of EnergyPlus 25.2 §19.1 (1.8 m² in all its thermal comfort models), and v03 §11.3.
  - `funcs_for_besos/param_apmv.py`: `change_clothing_insulation_all_zones`, `change_activity_level_all_zones`, `change_air_velocity_all_zones` (`set_pmv_input_parameters`, with `_check_pmv_input`). `funcs_for_besos/param_accis.py`: `modify_CustAST_metric` (name or code), `modify_CustAST_alpha`, `modify_CustAST_days` (rounded), with `_set_outdoor_metric_input` (the checks of D7 by zone; the EMS code of the metric where the model needs it or has it; the inputs are not removed while the metric is 'pmot' and the model has no code, as local Erl variables, so that a `custom_alpha` applied before `custom_outdoor_metric` in a sample is kept); `drop_invalid_param_combinations` drops a floor not lower than the ceiling.
  - `params_dicts.py`: the inputs of the PMV in `apmv_setpoints_params` and `epmv_setpoints_params`; the metric in `accim_custom_model_params` (and in `forms.CUSTOM_MODEL_PARAMETERS`). `main.py`: `sampling_full_set()` also drops the combinations that are not valid of the accim custom models. `parameters.py`: the classes `Clo`, `Met`, `AirVelocity`, `ExpectancyFactor`, `AdaptiveCoefficientCooling`, `AdaptiveCoefficientHeating`, `CustAST_metric`, `CustAST_alpha`, `CustAST_days` (those of B5 were added with B5).
  - Docs: `docs/source/parametric_and_optimisation.rst` (the parameters of each type, the warnings, the classes, the full sets), sections 4.2.2 and 4.8 of the detailed use. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §13, `notes/decisions.md`, `notes/questions.md` (four decisions taken provisionally: the types of the inputs of the PMV; `activity_level` in W/person; the metric as a parameter (codes, rounded days, the weather file of `modify_accis`, the inputs kept while 'pmot'); the plans without floor ≥ ceiling), `TODO.md` (`custom_regime_parameters(n)` with B2).
  - Deviations from v03: the names of the parameters are those of the arguments of accim (the brief); the range of the activity level is in W/person; the inputs of the PMV are not parameters of the accim models (temperature setpoints); `AdaptiveCoefficientCooling/Heating` added (they were missing); `custom_regime_parameters(n)` waits for B2. Found while testing: with the order of the parameters of a sample, `custom_alpha` before `custom_outdoor_metric` lost the alpha (the inputs were removed while the metric was 'pmot'), fixed as above. CEN/TR 16798-2, Table E.1 (for D1): the weekly total time "33 / 58 of 166 h" does not match 20 %/50 % (58 h is 35 %); D1 uses the percentages.
- Files: `accim/constants.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/parametric_and_optimisation/params_dicts.py`, `accim/parametric_and_optimisation/parameters.py`, `accim/parametric_and_optimisation/main.py`, `accim/gui/forms.py`, `tests/parametric_and_optimisation/test_pmv_and_metric_parameters.py`, `tests/parametric_and_optimisation/test_epmv_parameters.py`, `tests/parametric_and_optimisation/test_legacy_names.py`, `docs/source/parametric_and_optimisation.rst`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/parametric_and_optimisation/test_pmv_and_metric_parameters.py`, 8 tests (the registration and the classes; the ranges and their warnings; the plans without floor ≥ ceiling, also of the custom models; the modifiers of the inputs of the PMV on the sample model with the aPMV setpoints; a two-point design of `clothing_insulation` with `ParametricSimulation`, `sampling_full_set()` and `EvaluatorEP.generate_building` of besos, without simulating: each IDF has its `Sch_Clo_<people>` schedules with its value, assigned to the People objects; the modifiers of the metric in the order of a sample, with the rounding of the days, the ring of 45 days, the warnings and the errors; the metric keeps the weather file of `modify_accis`; the models of 0.x), and the lists of `test_epmv_parameters.py` and `test_legacy_names.py`. No EMS code changed (the modifiers write it with the functions of B1 and B5), so no new comparison of the backends. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1608 passed, 1 skipped. Python 3.9: the changed modules compile. The documentation build has the same warnings as before (59 lines).
- Next step: D1.

### 2026-11-09
#### [done] B5: the floor and ceiling of the setpoints, and the occupied hours below some temperatures (branch `v1.2.0`)
- Context: B5 is the next proposal of the list of the author. Its prompt asks for `heating_setpoint_floor` (key `AHSTfloor`) and `cooling_setpoint_ceiling` (`ACSTceil`) of AddAccis, `None` by default, applied in every comfort standard and comfort mode as the last lines of SetAST before ROUNDING; `EN16798_TABLE_B2` in `accim/constants.py` (EN 16798-1:2019, Table B.2); the optional `report_hours_below` with the counters `HoursBelow_<T>_<zone>`; the parametric classes `HeatingSetpointFloor` and `CoolingSetpointCeiling`; tests in a winter and a summer week; and `print_setpoint_ems_code`, the GUI, the docs, `CHANGELOG.md` and `DEVLOG.md`. Decision D5 of the brief: the setpoints based on the PMV have neither (documented). The checks of E2 that waited for B5 (`AHST ≥ AHSTfloor`, `ACST ≤ ACSTceil`) are part of it.
- Changes:
  - `accim/sim/ems/setpoint_limits.py` (new): `INPUTS`, `PROGRAM_PREFIX` (`ApplySetpointLimits_`), `HOURS_BELOW_PROGRAM_PREFIX` (`CountHoursBelow_`), `HOURS_BELOW_PREFIX`; `check_setpoint_limits`, `check_hours_below`, `hours_below_variable` (`HoursBelow_17p5_<zone>`), `limit_program_lines`, `hours_below_lines`, `set_setpoint_limits_code` (adds, updates or removes the program of each zone, its line after `run SetAST` in `RunACCIS_<zone>`, and the global variables), `set_hours_below_code` (the program after `run CountHoursNoApp_<zone>`, the global variables and the summed EMS outputs in hours), `has_setpoint_limits`, `zone_limits`.
  - `accim/constants.py`: `EN16798_TABLE_B2` (checked in UNE-EN 16798-1:2020: Table B.2 on page 49, in B.2.1; B.2.2, page 51, applies it in winter to the buildings without mechanical cooling). `accim/sim/ems/inputs.py`: `InputVariable.optional` and the optional inputs `AHSTfloor` and `ACSTceil`, written only with a value. `accim/sim/generation.py`: the two arguments in `GenerationArguments` and `zone_input_arguments`.
  - `accim/sim/accis.py`: `AddAccis(heating_setpoint_floor, cooling_setpoint_ceiling, report_hours_below)` at the end of the signature (`_check_setpoint_limits`, also by zone; `ValueError` with `setpoint_type='pmv'`; the prompts do not ask them, `_NOT_ASKED_ARGUMENTS`; `_add_hours_below_outputs` with 'simplified'); `_write_output_idfs` calls `set_setpoint_limits_code`; `modify_accis(..., heating_setpoint_floor=None, cooling_setpoint_ceiling=None)` (None keeps; the missing lines are added; the models of 0.x raise). `accim/sim/ems/programs.py`: `set_comfort_standard_code` writes the code of the outdoor metric of B1 first, so that the subprograms are always the last programs (the same order of programs in every output IDF; it only affects the output IDFs of 99 with a metric other than 'pmot').
  - `accim/utils/ems_code.py`: the two arguments in `get_setpoint_ems_code` and `get_setpoint_ems_programs` (the inputs and the program `ApplySetpointLimits_<zone>` before SetASTnoTol, with a legend). `accim/sim/preview.py`: `compute_setpoints` runs it after SetAST. `accim/utils/verification.py`: check 5 (`Check5_AHSTfloor`, `Check5_ACSTceil`, with `calculation_tolerance`); check 4 already takes the inputs of each zone, so it compares the bounded setpoints.
  - Parametric: `param_accis.modify_AHSTfloor` and `modify_ACSTceil` (all the zones, the floor checked against the ceiling of each zone), the classes `HeatingSetpointFloor` and `CoolingSetpointCeiling`, and the parameters `heating_setpoint_floor` and `cooling_setpoint_ceiling` of the accim predefined and custom models (`params_dicts`, the tuples of the GUI). GUI: a frame of *Add the ACCIS* with a list of the values of Table B.2 that fills the floor and ceiling (disabled and left out with the PMV-based setpoints) and `report_hours_below`; `forms.setpoint_limit_arguments`, `SETPOINT_LIMIT_FIELDS`, `EN16798_TABLE_B2_CHOICES`; the EMS code of the form and of the zones has them.
  - Docs: section 4.2.3 of the detailed use (new), the table of 4.2, 4.2.1, 4.3, 4.6.1 and 4.10; `docs/source/api/accim.sim.ems.rst`; `docs/source/parametric_and_optimisation.rst`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §12, `notes/decisions.md`, `notes/questions.md` (four decisions taken provisionally: a program of each zone after SetAST; None in `modify_accis`; the outputs of `report_hours_below` and its setpoint types; a floor above the cooling setpoint as v03 writes it), `TODO.md` (the checks of E2 for B5 done and removed; D2 updated; new: the PMOT of `energyplus_running_means` from 8 January, and `AccimSimulationVerifier` without checks 3 to 5).
  - Deviations from v03: the lines are not at the end of the subprograms of SetAST but in a program of each zone, run right after SetAST, that bounds ACST and AHST and runs ROUNDING again: since ROUNDING reads them unrounded and writes `roundedACST` and `roundedAHST`, the setpoints are exactly those of bounding before the rounding (checked with the interpreter over half a year, against the formulas of ROUNDING), the shared subprograms do not change, and no sentinel value is needed for the zones without them (a Null variable stops EnergyPlus); the parametric classes have the names of v03, not the name of the EMS variable as the other classes (`ASTtol`...); the parameters are registered now (C1 adds the others); the winter week of the EnergyPlus tests begins on 1 January, not 8 January, because of the PMOT finding below.
  - Findings: with a run period from 8 to 14 January, the PMOT of `energyplus_running_means` (E1) is 0.142361 °C above that of EnergyPlus on every day (1008 mismatches of `Check4_PMOT`; none from 1 January or 15 July): in `TODO.md`. The counters of EnergyPlus are those of the occupants of the timestep and the operative temperature of the previous one (with that of the timestep, 5 to 8 timesteps per week differ). `modify_accis` writes the numbers that are its defaults (`min_outdoor_temp_offset=50`, `setpoint_tolerance=0.1`, the arguments of the custom model...), so a call with only the floor resets them (as before B5).
- Files: `accim/sim/ems/setpoint_limits.py`, `accim/constants.py`, `accim/sim/ems/inputs.py`, `accim/sim/ems/programs.py`, `accim/sim/generation.py`, `accim/sim/accis.py`, `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/parametric_and_optimisation/parameters.py`, `accim/parametric_and_optimisation/params_dicts.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_setpoint_limits.py`, `tests/core/test_gui.py`, `tests/parametric_and_optimisation/test_setpoint_limit_parameters.py`, `tests/parametric_and_optimisation/test_legacy_names.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.sim.ems.rst`, `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_setpoint_limits.py`, 20 tests (Table B.2; the checks and names; the program lines; the counters in the Erl interpreter; `compute_setpoints` from 1 July with floor and ceiling (INT EN16798), floor only (INT ASHRAE55) and ceiling only (ESP CTE, static setpoints): the setpoints are those of bounding before rounding, the other columns do not change; the EMS code; AddAccis: with None the output IDFs are byte-identical to those without the arguments, and with them only the inputs, the lines of `RunACCIS_<zone>`, the new programs and the global variables change; the floor of one zone; the errors; the counters with standard and simplified outputs and with 'pmv'; `modify_accis` and the parametric modifiers; the models of 0.x; EnergyPlus 25.1, 1–7 January and 15–21 July by timestep with floor 20, ceiling 26 and counters below 26, 25 and 24.5 °C: no mismatch in checks 4 and 5, the floor bounds every winter timestep and the ceiling (25.9999 °C) more than 90 % of the summer ones, the counters are exactly the length of the timestep when the zone has occupants and its operative temperature of the previous timestep is below, decreasing with T; both backends identical), `tests/parametric_and_optimisation/test_setpoint_limit_parameters.py` (2) and 2 of the GUI; `test_legacy_names.py` lists the two parameters among those without names of 0.x. `run_ep(backend='ems')` against `run_ep(backend='api')` (the two weeks by timestep): 1008 rows and 108 columns identical (largest difference 0.0, also in the 18 columns of the setpoints and counters), 5.7 s against 7.0 s and 4.1 s against 6.5 s. A screenshot of the frame. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1600 passed, 1 skipped; the golden master unchanged. Python 3.9: the changed modules compile and `compute_setpoints` runs with the floor and ceiling. The documentation build has the same warnings as before (59 lines).
- Next step: C1.

### 2026-11-09
#### [done] B1: the outdoor metric of the custom model (branch `v1.2.0`)
- Context: B1 is the next proposal of the list of the author. Its prompt asks for `custom_outdoor_metric` ('pmot' by default, as before; 'rmot'; 'rmot_alpha' with `custom_alpha`; 'rmot_7day'; 'daily_mean'; 'ndrm' with `custom_days`; 'monthly_mean' from the EPW; 'te_ref_nl') for the custom model, in a new Erl program `SetOutdoorMetric` without `EnergyManagementSystem:TrendVariable`, with `Tout_metric` as a global variable and EMS output used by SetComfTemp, SetAppLimits and COUNT_HOURS of ComfStand 99, and the updates of `print_setpoint_ems_code`, the GUI, `verify_accim_simulation` and the docs, with tests; decisions D3 (the running means begin with the values of the EPW given to AddAccis, or with PMOT and a warning; 'monthly_mean' needs the EPW) and D7 (warnings outside 0.6–0.9 and 7–30) of the brief.
- Changes:
  - `accim/sim/ems/outdoor_metric.py` (new): `OUTDOOR_METRICS`, `metric_code`, `metric_name`, `check_outdoor_metric_arguments`, `ring_days`, the lines of `SetOutdoorMetric`, `SetOutdoorMetric_<zone>` and `InitOutdoorMetric`, `initial_values` (from `accim.sim.preview.outdoor_metrics`, with a cache), `set_outdoor_metric_code` (adds or removes the inputs, programs, calling managers, global variables, outputs `Tout_metric` and `Tout_metric_<zone>`, and the variants of the programs of the custom model), `uses_outdoor_metric`, `has_outdoor_metric_code`, `begins_with_weather_file`.
  - `accim/sim/ems/program_lines.py`: the constants of 1.1.0 do not change; new `SET_COMF_TEMP_OUTDOOR_METRIC`, `COUNT_HOURS_OUTDOOR_METRIC`, `SET_VST_OUTDOOR_METRIC`, `OUTDOOR_METRIC_VARIABLE` and `chain_comfort_standards` (`_branches` shared with `for_comfort_standards`). `accim/sim/ems/setast.py`: `outdoor_metric=True` in `get_setpoint_lines` and `subprograms`. `accim/sim/ems/programs.py`: `set_comfort_standard_code(..., epw=None)` writes the code of the outdoor metric where a zone needs it; `code_comfort_standards`. `accim/sim/ems/inputs.py`: the inputs `CustAST_metric`, `CustAST_alpha`, `CustAST_days`. `accim/sim/generation.py`: the three arguments in `GenerationArguments`; `set_combination` writes the inputs.
  - `accim/sim/accis.py`: `AddAccis(custom_outdoor_metric, custom_alpha, custom_days, epw)` (at the end of the signature, `_check_outdoor_metric`); `modify_accis(..., custom_outdoor_metric=None, custom_alpha=None, custom_days=None, epw=None)` (None keeps; the models of 0.x only 'pmot'). `accim/utils/ems_code.py`: the three arguments, `epw` and `start_date` in `get_setpoint_ems_code` and `get_setpoint_ems_programs`. `accim/sim/preview.py`: `compute_setpoints` runs the programs of the metric (`outdoor_metric_start`). `accim/utils/verification.py`: `Check4_Tout_metric`. `accim/data/postprocessing/main.py`: `Table` averages `EMS:Tout_metric`. GUI: the metric (list with descriptions), `custom_alpha`, `custom_days` and `epw` in the frame of the custom model; the metric in the pairs of the zones and in the EMS code.
  - Findings: the built-in variable `TimeStepsPerHour`, which the EMS Application Guide lists, is 0 at BeginTimestepBeforePredictor in EnergyPlus 25.1 (an EMS output of a copy of it), so the hourly values were never added (`compute_setpoints` had hidden it, since it set the value); the end of the hour is `Minute > 59.5` (Minute, "1.0–60.0", the end of the timestep, 60 at the end of each hour in the outputs). Without the EPW, `RMOTa_<zone>` was used before it was set at the first timestep of the warm-up and EnergyPlus stopped; `InitOutdoorMetric` sets the values to 0 (the PMOT of EnergyPlus at that timestep). `read_eso_using_readvarseso` keeps the last 8760 rows of long outputs at timestep frequency (`TODO.md`).
  - Docs: section 4.2.2 of the detailed use (new), the table of 4.2, 4.3.1, 4.6.1 and 4.10, and `docs/source/api/accim.sim.ems.rst`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §11, `notes/decisions.md`, `notes/questions.md` (five decisions taken provisionally: the code only where a zone needs it; SetVST and the setpoints of 99 also use `Tout_metric`; the start with the EPW on the first day of the RunPeriod; T0 of te_ref_nl before the first hourly value; None in `modify_accis`), `TODO.md` (the checks of E2 wait for B5 only; D2 and comfort standards 9 and 10 updated; the 8760 rows of `read_eso_using_readvarseso`).
  - Deviations from v03: the code is only in the output IDFs whose zones use a metric other than 'pmot' (the output IDFs of 1.1.0 do not change); SetAppLimits does not compare the metric in accim, but `SetAST_CS99_0` and `SetVST` do, and use `Tout_metric`; the test of rmot_alpha(0.8) against the native RMOT is after 21 days, not 14 (0.10 K on day 15 with `Seville_Present.epw` from 1 January, since EnergyPlus begins its running mean with equation 19.82 not divided by 1 − α⁷); `Check4_Tout_metric` compares with `compute_setpoints` (which runs the same programs, and begins as the model), not with `outdoor_metrics` (with which the tests compare those programs).
- Files: `accim/sim/ems/outdoor_metric.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/setast.py`, `accim/sim/ems/programs.py`, `accim/sim/ems/inputs.py`, `accim/sim/generation.py`, `accim/sim/accis.py`, `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/verification.py`, `accim/data/postprocessing/main.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_outdoor_metric.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.sim.ems.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_outdoor_metric.py`, 34 tests (the codes, D7 and the errors; the variants of the programs; the EMS code; with the Erl interpreter and a made-up EPW against pandas: (B.1) recursive with α 0.8 and 0.7, (B.2), `rolling(n).mean()` shifted for 7, 30 and 45 days, the daily and monthly means, Te,ref at the end of the day and of each hour, the native RMOT and the start with PMOT; AddAccis: the output IDF of EN 16798-1 identical to that of an AddAccis without the metric, and the objects of that of the custom model; `modify_accis` adds the metric and, back to 'pmot', the model is identical to the reference; the models of 0.x; EnergyPlus 25.1: rmot_alpha and te_ref_nl from 1/01 to 28/02 by timestep without mismatches in check 4 and within 0.05 K of the native RMOT from day 22; both backends identical with ndrm and daily_mean from PMOT), and 2 of the GUI. Five simulations of EnergyPlus 25.1 by timestep (rmot_alpha + te_ref_nl, ndrm(7) + rmot_7day, monthly_mean + daily_mean, rmot_alpha(0.7) + rmot without the EPW, rmot_alpha + pmot in mixed mode): no mismatch in check 4, `Check4_Tout_metric` included. `run_ep(backend='ems')` against `run_ep(backend='api')` (three of them): all the columns identical (largest difference 0.0; 8496, 8496 and 5904 rows), 13.5 s against 16.2 s, 12.8 against 16.2 and 9.5 against 13.1. A screenshot of the frame of the custom model. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1573 passed, 1 skipped and 1 failed (`test_the_prompts_keep_the_name_suffix_of_the_call`, which calls `_generation_arguments` without the new arguments: they now have defaults there); then 1576 passed, 1 skipped; the golden master unchanged. Python 3.9: the changed modules compile and `compute_setpoints` runs with a metric. The documentation build has the same warnings as before (59 lines).
- Next step: B5.

### 2026-11-09
#### [done] A3: the catalogue of adaptive coefficients of the aPMV and the coefficient by the sign of the PMV (branch `v1.2.0`)
- Context: A3 is the next proposal of the list of the author. Its prompt asks for `APMV_ADAPTIVE_COEFFICIENTS` (Yao 2009; GB/T 50785-2012 by climate zone and type of building; the λN of Zhang, Yao and Li 2024 by Köppen zone, grade 'literature'), keys of it in `adaptive_coefficient_cooling/heating` resolved in `generate_df_from_args` with a warning for 'literature', `get_adaptive_coefficients(key)`, `adaptive_coefficient_by='season'|'pmv_sign'` (by the sign of the PMV of the previous timestep, in Erl), the GUI, documentation and tests; decision D4 of the brief keeps 'season' as the default.
- Changes:
  - `accim/constants.py`: `APMV_ADAPTIVE_COEFFICIENTS` (19 entries with `cooling`, `heating`, `grade`, `source` and `notes`; the values of v03 §11.2 and A3).
  - `accim/sim/pmv_index.py`: `get_adaptive_coefficients`, `resolve_adaptive_coefficients` and `ADAPTIVE_COEFFICIENT_BY`; the hooks `PmvIndex.resolve` (applied by `_index_values`) and `PmvIndex.seasonal_coefficient`; the option `adaptive_coefficient_by` of the index 'apmv', with `_apmv_validate`; with 'pmv_sign', the monitor chooses the coefficient by the sign of the PMV of the zone and each setpoint is converted with the λ of its side.
  - `accim/sim/apmv.py`: `apply_apmv_setpoints` takes keys and the new argument `adaptive_coefficient_by` (last); `generate_df_from_args` resolves the keys; `get_adaptive_coefficients` exported.
  - GUI: *λ of the literature* fills the coefficients and describes the entry; *Adaptive coefficient by*; `forms.APMV_OPTIONS`, `forms.ADAPTIVE_COEFFICIENT_BY`, `adaptive_coefficient_choices`, `adaptive_coefficient_entry`.
  - Docs: section 4.8 of the detailed use (the catalogue, the keys, the warning and 'pmv_sign') and the GUI section. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §10, `notes/decisions.md`, `notes/questions.md` (two decisions taken provisionally: each argument takes the coefficient of its side of a key; with 'pmv_sign', each setpoint is converted with the λ of its side).
  - Deviations from v03: a key does not fill both coefficients (the design text says it does, the prompt does not; the defaults are numbers); the conversion of the setpoints with 'pmv_sign' is not in v03; the resolution is in the engine (`accim.sim.pmv_index`) as well as in `generate_df_from_args`; the GUI fills numbers instead of passing keys.
- Files: `accim/constants.py`, `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `tests/core/test_apmv_coefficients.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_apmv_coefficients.py`, 6 tests (the catalogue against the values of v03, with its anomalous signs; `get_adaptive_coefficients`; the resolution of the keys, the warning once per key of the literature and the error of Aw; the output IDF with keys equal to that with numbers; `generate_df_from_args`; the Erl of 'pmv_sign' run by the interpreter in both seasons with positive, negative and zero PMV; and the sample model with both backends of EnergyPlus 25.1: equal CSV files, both coefficients used and no mismatch in check 3 of `verify_accim_simulation`), and the forms and the tab in `tests/core/test_gui.py`. `run_ep(backend='ems')` against `run_ep(backend='api')` (the sample model with 'pmv_sign' and the coefficients of `gbt50785_cold_general`, 24/04 to 07/05, outputs at timestep and hourly frequency): 2016 rows and 81 columns identical (largest difference 0.0), 5.0 s and 7.4 s. A screenshot of the tab (the list fills the coefficients and describes the entry). `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1539 passed, 1 skipped and 1 failed, `test_the_texts_of_accim_can_be_printed_in_cp1252` (a '≥' in a label of the GUI, replaced by '>='; then it and the tests of the GUI passed); the golden master unchanged. The documentation build has the same warnings as before (59 lines).
- Next step: B1.

### 2026-11-09
#### [done] E2: `verify_accim_simulation` checks what the EMS calculates (branch `v1.2.0`)
- Context: E2 is the next proposal of the list of the author (brief `notes/COPILOT_BRIEF_v1.2.0_v01.md`). v03 asks `verify_accim_simulation` to check ePMV = e·PMV, aPMV = PMV/(1 + λ·PMV), the corrected activity level, `Tout_metric` against `outdoor_metrics()` (B1), the floor and ceiling of B5 and, for B3, the setpoints of the registered models against `compute_setpoints`; the brief adds ePMV only with PMV > 0 and the metabolic correction "with the tolerance of 5.5–6.1 %". Three simulations of EnergyPlus 25.1 with outputs at timestep frequency (outside the repository; 28/04 to 03/05: aPMV and PMV setpoints of the sample model, ePMV with the metabolic correction of the residential model, whose People object has two floors) showed that the EMS reads the PMV of the previous timestep and the occupants of the current one (`Occupied hours_<zone>` and the schedule of 100 follow the occupants of the timestep), with which the outputs follow the formulas within 1e-16, except at the first timestep of each environment (the design days, also in the outputs of `read_eso_using_readvarseso`, and the run period). Before, a model with these setpoints passed every check (check 1 looks for the sensors `<zone>_OpT` of the ACCIS).
- Changes:
  - `accim/utils/verification.py`: check 3 (`_pmv_index_mismatches`), with the outputs at timestep frequency (a warning with hourly ones): `Check3_aPMV`, `Check3_ePMV` (e·PMV with PMV > 0, or with any PMV if the monitor of the zone has no `if`, `apply_to_heating`), `Check3_PMV`, `Check3_MetabolicFactor` (1 − 0.067·PMV in the cooling season, between 0 and 3; the season from the programs of the model run by the Erl interpreter; the mean of the zones of a People object weighted by their occupants) and `Check3_CorrectedActivity` (if the activity level without the correction is in the outputs). Check 4 (`_setpoint_mismatches`), with the new argument `epw`: the setpoints of each zone of an output IDF of `AddAccis` against `compute_setpoints` with the arguments of its program `SetInputData_<zone>` (`_compute_setpoints_arguments`), the first day of the RunPeriod and the timesteps per hour of the model, and the running means of EnergyPlus against `energyplus_running_means`, in the last environment of the outputs. Helpers: `_dates_and_times`, `_environment_starts`, `_Outputs` (outputs by key and variable), `_weighted_mean`, `_mismatch_rows`, `_timesteps_per_hour`. New argument `calculation_tolerance` (0.001). Checks 1 and 2 do not change.
  - `accim/sim/preview.py`: `SETPOINT_EMS_VARIABLES` (the EMS variable of each column of `compute_setpoints` that the zones report).
  - Docs: section 4.6.1 of the detailed use (new, also with checks 1 and 2) and a pointer from 4.8; the docstring of `verify_accim_simulation`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §9, `notes/decisions.md`, `notes/questions.md` (the 5.5–6.1 % of the brief: the exact relation of the EMS is checked, decided provisionally), `TODO.md` (check 1 skips the zones whose names have ':', a pre-existing bug found on the way; the checks of B1 and B5).
  - Deviations from v03: `Tout_metric` and the floor and ceiling wait for B1 and B5, which add those outputs; check 4 covers every comfort standard, not only those of B3 (which do not exist yet). The GUI does not have the verification, and `print_setpoint_ems_code` does not change (no new arguments or outputs of the models).
- Files: `accim/utils/verification.py`, `accim/sim/preview.py`, `tests/core/test_verification.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_verification.py`, 12 tests (the dates and environments; the weighted mean; the arguments of `compute_setpoints`; check 3 with made-up outputs: aPMV, ePMV with and without `apply_to_heating`, PMV, a wrong value, the aPMV of the PMV of the same timestep, the metabolic correction of a People object of two zones, which fails with the occupants of the previous timestep, and the warning without outputs at timestep frequency; check 4 with outputs of `compute_setpoints` after a design day, another EPW and another run period; two simulations of EnergyPlus 25.1: the ePMV with the metabolic correction passes with a tolerance of 1e-6, and an output IDF of the custom model and ESP CTE passes check 4 with its EPW and fails, with another one, in the running means and the custom model but not in ESP CTE). With the three simulations above, check 3 finds no mismatches (863 timesteps per zone for the aPMV and the PMV; 1292 for the ePMV and 1296 for the metabolic correction of the residential model, whose outputs also have its design days); check 4, none in two output IDFs of `AddAccis` (EN 16798-1 and ASHRAE 55, 36 days, hourly; the custom model and ESP CTE, 4 days, timestep) with their EPW. `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1533 passed, 1 skipped (EnergyPlus 26.1); the golden master unchanged. The documentation build has the same warnings as before (59 lines).
- Next step: A3.

### 2026-11-09
#### [done] E1: the setpoints of the ACCIS without EnergyPlus, `accim.sim.preview` (branch `v1.2.0`)
- Context: E1 is the first proposal of the list of the author for this session (brief `notes/COPILOT_BRIEF_v1.2.0_v01.md`, decisions D1-D12; D2 was done first because it was in progress). The proposal asks for `outdoor_metrics`, `compute_setpoints` (the Erl of the setpoints run with the Erl interpreter of accim, with the running means as EnergyPlus calculates them, Engineering Reference 25.2, 19.1) and `plot_setpoints`, with tests against the hourly CSV of EnergyPlus for comfort standards 1, 2 and 99 within the rounding of `SetpointAcc`; the brief adds the outdoor series with which B1 will initialise its running means (D3) and D9 (reproduce the running means of EnergyPlus). `get_setpoint_ems_code` cuts the subprograms to the lines of the comfort mode, so its text cannot be run. Five simulations of the sample model with EnergyPlus 25.1 (outside the repository: comfort standard 1, a year, hourly; 2, 10/03 to 20/04, hourly; 1, 0 and 99, some days in timesteps) and its source code (`ThermalComfort.cc` of 25.1) showed how EnergyPlus calculates the running means: ASHRAE 55, the simple mean of the 30 previous daily means, those of the weather file before the run period; CEN 15251, equation 19.82 on the first day without dividing by 1 − α⁷ (5.92 °C on 1 January in Seville, against 8.34 °C of EN 16798-1 B.1), then 19.83; the daily mean of a simulated day, that of the first timestep of each hour, interpolated; and the EMS sensors read the running means of the previous day at the first timestep of each day, 0 at the first timestep of the run period.
- Changes:
  - New module `accim/sim/preview.py`: `read_epw_dry_bulb`; `outdoor_metrics(epw, alpha=0.8, days=30, frequency='hourly')` (daily mean, maximum and minimum, EN 16798-1 B.1 with any α for a year that repeats, B.2, the mean of the n previous days, the Te,ref of van der Linden et al. 2006, the monthly mean); `energyplus_running_means(epw, timesteps_per_hour=6, start_date=1)` (the running means of EnergyPlus for each day of a run period); `compute_setpoints(epw, comfort_standard, category=None, comfort_mode=None, *, timesteps_per_hour=6, start_date=1, frequency='hourly', **custom_arguments)` (the programs run in each timestep in the order of `RunACCIS_<zone>`, from the state of `InitASTvariables`, with `CountHours_<zone>` for the applicability; the hourly values are the means of the timesteps); `plot_setpoints`.
  - `accim/utils/ems_code.py`: `get_setpoint_ems_programs` (the programs by name, with the whole subprograms; the category and the comfort mode are required when the comfort standard has them) and `_checked_arguments`, shared with `get_setpoint_ems_code`, whose text does not change.
  - Docs: section 4.3.1 of the detailed use (new); the API page of the module; the docstrings of `accim.sim` and `accim.utils`. `CHANGELOG.md` (Added), `CAMBIOS_CODIGO_v1.2.0.md` §8, `notes/decisions.md`, `notes/questions.md` (the first days of `outdoor_metrics`, decided provisionally), `TODO.md` (A5 unblocked; the `.stat` file and leap years; two possible errors of comfort standards 9 and 10 for the author: their running means look swapped, and the heating setpoint of comfort mode 1 of 9 out of the limits has the sign of the cooling one).
  - Deviation from v03: v03 says that the running means, calculated from the weather file, have no start-up transient; that of CEN 15251 in EnergyPlus has one, and it is reproduced (D9). The GUI, `print_setpoint_ems_code` and `verify_accim_simulation` do not change: E1 adds no arguments or outputs to the models (E2 will use `compute_setpoints`).
- Files: `accim/sim/preview.py`, `accim/utils/ems_code.py`, `accim/utils/__init__.py`, `accim/sim/__init__.py`, `tests/core/test_preview.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.sim.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_preview.py`, 30 tests (the formulas with made-up weather files; the running means of EnergyPlus at the start of a run period, on the simulated days and at the beginning of the year; the programs against the text of `get_setpoint_ems_code`; the arguments; two simulations of the sample model with EnergyPlus 25.1: EN 16798-1 and ASHRAE 55 in its two zones, 36 days of January and February, hourly, and the custom model and ESP CTE, 4 days of July, in timesteps, within 0.0001 °C for the setpoints and 1e-9 for the running means). `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1521 passed, 1 skipped (EnergyPlus 26.1); the golden master unchanged. The documentation build has the same warnings as before (59 lines). The new and changed modules import, and `compute_setpoints` runs, with Python 3.9.4.
- Next step: E2.

### 2026-11-09
#### [done] D2: `Table` with the simulations of the setpoints based on the PMV (branch `v1.2.0`)
- Context: The author included D2 in 1.2.0 ("Columnas de los índices nuevos en `Table`": recognise `ePMV_<zone>`, `e_<zone>`, `aPMV_<zone>` and, in v03 of the proposals, `Activity_corrected_<zone>`, in the renaming of `rename_cols`, in `time_plot` and in `wrangled_table`), and later his session plan (E1 → D2 → E2...). D2 was in progress when the plan arrived, so it was finished first. A simulation of 3 days of July of the sample model with ePMV setpoints and the metabolic correction (EnergyPlus 25.1, a script outside the repository) showed that `Table` could not read their CSV files at all (`ValueError: Columns must be same length as key`: `run_ep` names them `<IDF>[<EPW>.csv`, and `Table` split every name into the 12 parts of the names of the output IDFs of `AddAccis`, also from the GUI); with a name of 12 parts, it added up the index, the expectancy factor (16.8 instead of 0.7 in a day), the setpoints, the schedules and the mean air temperature with `frequency_agg_func='sum'`, converted the corrected activity level (W/person) into kWh/m2, kept the EMS names, dropped them with `standard_outputs=True`, and gave infinite block and building totals of energy per m2 (no floor areas in these simulations).
- Changes:
  - `accim/data/postprocessing/main.py`: `_name_fields` (names with 2 parts: `Model` and `EPW`, and `CS_X`... `NS_X`; other names, a clear `ValueError`); `_averaged_outputs` (those of the setpoints, but the hour counters); the outputs of the setpoints kept with `standard_outputs=True`; the outputs of the metabolic correction of a People object of one zone get the suffix of the zone in `_occupied_zones` (the mean in a zone with several People objects); the corrected activity level is not converted into energy; `Zone Mean Air Temperature` renamed and with levels, as the operative temperature; `_add_pmv_index_levels` (block and building values, at once); the renaming of `rename_cols`; `format_table('comfort hours')` with the hour counters of the setpoints; `per_area` (the block and building totals per m2 are NaN, listed, where the floor area is 0); `_zorder` (the figures draw the series with `Setpoint` over the others).
  - New module `accim/data/postprocessing/pmv_index_columns.py`: the columns of `Table` of these outputs, from the names of `accim.sim.pmv_index`, which has `zone_outputs()`, `PMV_SETPOINT_SCHEDULES` and `METABOLIC_CORRECTION_OUTPUTS` (`_add_outputs` and the metabolic correction write their outputs from them; the golden master does not change).
  - Names in `Table`: `<zone>_aPMV`, `<zone>_ePMV`, `<zone>_Adaptive Coefficient`, `<zone>_Expectancy Factor`, `<zone>_Heating Setpoint (aPMV)`, `<zone>_Cooling Setpoint_No Tolerance (aPMV)`, `<zone>_Comfortable Hours (h)`..., `<zone>_Thermostat Heating Setpoint (PMV)`, `<zone>_Zone Mean Air Temperature (°C)`, `<zone>_Metabolic Correction Factor`, `<zone>_Corrected Activity Level (W/person)`; no name contains another one, which the figures and `wrangled_table` would also take. `PMV_<zone>` of the PMV setpoints, `Occupied hours_<zone>` and the metabolic correction of a People object of several zones keep their EMS names (decision record).
  - Docs: section 4.7.3 of the detailed use (new) and a pointer from 4.8; the docstrings of `Table` and `format_table`; the API page of the module. `CHANGELOG.md` (Added; Fixed: the aggregation and the energy per m2), `CAMBIOS_CODIGO_v1.2.0.md` §7, `notes/decisions.md`, `TODO.md` (the columns of B1, B5, D1 and A4, blocked).
- Files: `accim/data/postprocessing/main.py`, `accim/data/postprocessing/pmv_index_columns.py`, `accim/sim/pmv_index.py`, `tests/core/test_table_pmv_index.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.data.postprocessing.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `tests/core/test_table_pmv_index.py`, 29 tests (CSV files with the column names of EnergyPlus and made-up values; the DesignBuilder model, the residential model of OpenStudio and a zone with two People objects; the three indices; no name contains another one; aggregation; levels and excluded zones; `rename_cols=False`; `standard_outputs`; comfort hours; the names of the CSV files, also with those of `AddAccis` in one table; `time_plot`; `wrangled_table`; the energy per m2 without floor areas). The two simulations above (the sample model and the residential model of the ePMV notebook, 3 days each) give the expected tables (the daily mean ePMV 0.639 of the pandas mean, the expectancy factor 0.7, the corrected activity level about 104 and 96 W/person). `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1490 passed, 1 skipped (EnergyPlus 26.1); the golden master and the characterization tests of `Table` unchanged; the documentation build has the same warnings as before (55 lines).
- Next step: E1.

### 2026-11-09
#### [done] The criteria of the priorities and the format of the references to issues and pull requests, approved by the author (branch `v1.2.0`)
- Context: The two process tasks of `TODO.md` (proposals of 2026-10-31) waited for the author, who approved both on 2026-11-09 ("¿Apruebas las dos propuestas del TODO.md (prioridades y formato de enlaces)? Sí").
- Changes:
  - `TODO.md`: the conventions have the criteria of `P0`, `P1` and `P2` and the format of the references (`#123` for this repository, `owner/repo#123` for others, full URLs only for other sites); the two tasks left the backlog. The task of A5 says that the author asked for E1.
  - `DEVLOG.md`: its conventions refer to that format, and the two references to the pull requests of EnergyPlus follow it: NatLabRockies/EnergyPlus#11409 and NatLabRockies/EnergyPlus#11551 (before, "EnergyPlus pull request 11409" and "its pull request 11551"). GitHub now names the repository of EnergyPlus `NatLabRockies/EnergyPlus` and redirects `NREL/EnergyPlus` to it, so the references use the current name and not the `NREL/EnergyPlus#11409` of the proposal. The numbered "PR 1" to "PR 4" of the entries of 2026-10-31 are the steps of `notes/branch-reviews.md`, not pull requests of GitHub, and were kept; "PR #N" already follows the format.
  - `ROADMAP.md`: R-01 has no dependency left.
  - `notes/decisions.md`: the decision.
  - `tests/README.md`: five tests simulate with EnergyPlus 26.2 (it said four; the test of A5 of `6a6267d` was missing), and it names the files with tests that simulate with EnergyPlus 25.1 (it said that, but for `test_energyplus_api.py`, the tests do not run simulations).
- Files: `TODO.md`, `DEVLOG.md`, `ROADMAP.md`, `notes/decisions.md`, `notes/work-log.md`, `tests/README.md`.
- Verification: the two pull requests read on GitHub (11409, "Catch EMS variables initialized after reference", merged on 2026-02-24; 11551, "Catch EMS variables initialized after reference, follow-up", merged on 2026-05-07); `DEVLOG.md`, `TODO.md` and `ROADMAP.md` have no other "pull request" followed by a number (only the quotation of the old text in this entry). Before, with the EnergyPlus 26.2 that the author installed (`C:\EnergyPlusV26-2-0`; the tests of 26.x had run with the zip files linked temporarily, see the entry of the open points), the golden master and `tests/core/test_energyplus_versions.py`: 86 passed and 1 skipped (it needs EnergyPlus 26.1, not installed); then the work of A5 and the How-to page of the ePMV were committed (`6a6267d`) and pushed to `origin/v1.2.0`, as the author asked.
- Next step: D2, E2 and E1, which the author included in 1.2.0, and then the rest of A5.

### 2026-11-09
#### [done] `accim.sim.people.set_clothing_method` (A5), with the `schedule` that the author chose; the dynamic clothing model checked in Schiavon and Lee (2013) and ASHRAE 55-2020 (branch `v1.2.0`)
- Context: The author answered the open question of `notes/questions.md` with "Opción (b)": the `schedule` of the proposed `set_clothing_method(building, method, schedule=None)` is the clothing insulation schedule of `'ClothingInsulationSchedule'`, and `'CalculationMethodSchedule'` needs another argument. Then he gave the folders of the articles that §9.2 of the proposals lacked: `D:\DSG\Otros articulos pendientes` (Schiavon and Lee 2013, Aqilah et al. 2025 and Schweiker 2022) and the library `D:\DSG\Mendeley library` (where ANSI/ASHRAE 55-2020 is "Arens et al._2021_Thermal Environmental Conditions for Human Occupancy").
- Changes:
  - `accim/sim/people.py`: `set_clothing_method(building, method, schedule=None, calculation_method_schedule=None, verbose=True)` sets the *Clothing Insulation Calculation Method* of all the People objects (and People:Instance objects): `'ClothingInsulationSchedule'`, `'DynamicClothingModelASHRAE55'` or `'CalculationMethodSchedule'` (`CLOTHING_METHODS`, in any case). `schedule` is the clothing insulation schedule (with the first method, and for the periods of the method 1 of the third one; an error with the dynamic model; without it, the People objects keep theirs), and `calculation_method_schedule`, named as its field in the IDD, the schedule that chooses the method, required with `'CalculationMethodSchedule'` and an error with the others. Before changing anything, it checks the method, that the schedules are in the model and that the values of the calculation method schedule are 1 and 2 (`schedule_values` of `accim.sim.hvac.schedules`); it warns about the People objects without a clothing insulation schedule with the methods that read it.
  - Docs: section 4.8 of the detailed use (`set_clothing_method`, with an example; the sources of the equations of the dynamic model and the note of ASHRAE 55-2020); `CHANGELOG.md`; `CAMBIOS_CODIGO_v1.2.0.md` (§1, §4, §5, §6); `notes/decisions.md` (the decision); `notes/questions.md` (answered); `TODO.md` (only the part of A5 that needs E1 is left); a note in §9.2 of the proposals (v02): the items 1, 2 and 7 are available, and 4, 5 and 8 are not in the library.
- Findings:
  - With `'CalculationMethodSchedule'`, EnergyPlus 25.1 reports in `Zone Thermal Comfort Clothing Value` the clothing insulation of the schedule in the periods of the method 1 (1 clo), unlike `'ClothingInsulationSchedule'` (0), and that of the dynamic model in those of the method 2; no severe errors.
  - The equations of the dynamic model in the proposal, the documentation and the tests are equation 10 of Schiavon and Lee (2013, §3.6) and those of Figure 5-1 of ANSI/ASHRAE 55-2020 (5.2.2.2 g, and "Method 4" of its informative appendix), which accepts the model in mechanically conditioned buildings and notes that it is based on field studies and may not be appropriate for all cultures and occupancy types; the standard does not apply to occupants above 1.5 clo (5.2.2.3).
- Files: `accim/sim/people.py`, `tests/core/test_pmv_input_parameters.py`, `tests/core/test_people_instance.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`, `notes/PROPUESTAS_MEJORAS_post_1.1.0_v02.md`.
- Verification: 13 new tests in `test_pmv_input_parameters.py` (each method, the schedules, six errors that leave the model unchanged, the warning, and a simulation with EnergyPlus 25.1 of the calculation method schedule, 1 in the heating season and 2 in the cooling season: 1 clo in January, the equations of ASHRAE 55 in July) and one in `test_people_instance.py`; `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1451 passed and 11 skipped (EnergyPlus 26.1 and 26.2, not installed); the documentation build: the same 47 warnings (59 lines), none of the new code. The modified Python files parse as Python 3.9.
- Next step: the tasks of `TODO.md`.

### 2026-11-09
#### [done] The open points of CAMBIOS_CODIGO_v1.2.0.md: the tests with EnergyPlus 26.1 and 26.2, the metabolic correction before the internal gains, and where the two backends start to differ (branch `v1.2.0`)
- Context: The author asked "continúa con lo que puedas hacer del documento CAMBIOS_CODIGO_v1.2.0.md". The document left open: the golden master and the tests of EnergyPlus 26.1 and 26.2, which this computer could not run (`TODO.md`); the calling point `BeginZoneTimestepBeforeInitHeatBalance` for the metabolic correction, considered "sin probarlo" (§3); the cause of the rounding differences between the backends with the thermal comfort thermostats, not looked for (§2); and the two parts of A5 not done, blocked on E1 and on the author.
- Changes:
  - The tests with EnergyPlus 26.1 and 26.2: the zip files of NREL (`EnergyPlus-26.2.0-4bd7a1f26f-Windows-x86_64.zip` and `EnergyPlus-26.1.0-6f2e40d102-Windows-x86_64.zip`) extracted outside the repository and linked temporarily, with directory junctions, at `C:\EnergyPlusV26-2-0` and `C:\EnergyPlusV26-1-0`; removed afterwards. `ACCIM_ENERGYPLUS_DIR` alone is not enough: besos (the configuration `s09_add_vrf_mm_262_instances` of the golden master, `InstallationError`) and four tests of `test_energyplus_versions.py`, which compare the path of the IDD with the default one, look for the default folders.
  - `tests/core/test_energyplus_versions.py`: a new test with EnergyPlus 26.2, `test_people_instances_with_the_clothing_by_season_and_the_dynamic_clothing_model_and_26_2`: the sample model with People objects and with People:Definition and People:Instance objects, `'dynamic_ashrae55'` in one zone and the activity level and the clothing insulation by season, one day of July: the People:Instance objects have the fields of A5 (the method `DynamicClothingModelASHRAE55` is in them), EnergyPlus gives the same results for both models, and the clothing insulation of the dynamic model is the same in every hour from 8:00.
  - The metabolic correction at `BeginZoneTimestepBeforeInitHeatBalance` (a scratch script outside the repository that changes the calling point of the programs `correct_activity_<people>` in copies of the models): the heat gains of the occupants are then exactly the occupants times the corrected activity level of the same timestep (1.7e-13 W; at `BeginTimestepBeforePredictor`, that of the previous timestep), with the same PMV (of the previous timestep), and the Python API backend supports the calling point (largest difference with the EMS backend, 8.1e-4 J, against 6.5e-4 J at `BeginTimestepBeforePredictor`); but the season arrives one timestep late: the first timestep of 1 October still has the correction (factor 0.9586) with e = 1. Zones with several occupant instances were not tried. A year of the residential model of the notebook: 9149.74 against 9149.70 kWh of HVAC electricity, the same mean PMV (0.539) and the same mean operative temperature (26.15 °C) in the cooling season. The correction stays at `BeginTimestepBeforePredictor`.
  - Where the backends start to differ (the PMV setpoints on the sample model, one day of July, with `ReportDuringWarmup` in `Output:Diagnostics`, comparing the ESO files): the sizing is identical (the `.eio` files only differ in the convergence of the warm-up); the first difference is in the first warm-up day of the run period, from 7:20 to 7:30, in the air temperatures of both zones (in the 14th decimal) and the sensible cooling rate of zone 1 (in the 11th), while the PMV setpoints and EMS variables, the temperature setpoints of the comfort thermostats, the mean radiant temperatures, the humidity ratios and the PMV are identical in that timestep. So it starts in the simulation of the HVAC system or of the air heat balance of the zones; it was not looked for further inside EnergyPlus.
  - `notes/questions.md`: the question of the `schedule` of `set_clothing_method` (A5), with the options read from the IDD; `TODO.md` refers to it, and the task of the tests with EnergyPlus 26.x is done.
  - `CAMBIOS_CODIGO_v1.2.0.md` §1, §2, §3 and §5.
- Files: `tests/core/test_energyplus_versions.py`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: with EnergyPlus 26.1 and 26.2 linked, `test_golden_master.py` and `test_energyplus_versions.py`: 86 passed before the new test; then `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1448 passed, without skips. The modified test file parses as Python 3.9.
- Next step: the tasks of `TODO.md` (the parts of A5, blocked on E1 and on the author; the two proposals that need the approval of the author).

### 2026-11-09
#### [done] A5: the activity level and the clothing insulation by season, and the dynamic clothing model of ASHRAE 55; the references to ISO 7730 and EN 16798-1 checked in the standards (branch `v1.2.0`)
- Context: The second part of the request of the author ("cuando termines, vamos a continuar con las tareas de los cambios de la v1.2.0 ... todo lo que no puedas hacer, añádelo a las tareas pendientes del TODO.md, pero no quiero que te inventes nada"). A5 was the P1 proposal of block A left pending (`TODO.md`); its prompt asks for `clothing_insulation` as a number, `'dynamic_ashrae55'` or a dictionary by season aligned with the cooling season, the same dictionary for `activity_level`, and tests of the fields of the People objects and of the schedules on the days 120, 121, 274 and 275. Then the author gave the standards that §9.2 of the proposals (v02) lacked: UNE-EN 16798-1:2020 (EN 16798-1:2019), UNE-CEN/TR 16798-2:2019 and UNE-EN ISO 7730:2025, in `D:\DSG\Normativas` (on the server).
- Changes:
  - `accim/sim/apmv.py`, `set_pmv_input_parameters()`: `activity_level` and `clothing_insulation` take a dictionary by season (`{'heating_season': x, 'cooling_season': y}`), for the model or as the value of a zone in the dictionaries by zone, which gives a `Schedule:Compact` with the value of the cooling season from `cooling_season_start` to the day before `cooling_season_end` (new keyword-only arguments after `verbose`, 121 and 274 by default, as the cooling season of the setpoints; `_seasonal_schedule_fields`, `_day_of_year`); `clothing_insulation='dynamic_ashrae55'` sets the method `DynamicClothingModelASHRAE55` of the field *Clothing Insulation Calculation Method* of the People objects (of the People:Instance objects in EnergyPlus 26.2), and a number or a dictionary by season sets `ClothingInsulationSchedule` back if the field had another method. Each call writes the schedules of the parameters that it receives again (`_write_compact_schedule`): before, a new call kept the schedule of the first one with its value (reproduced: 0.5 and then 1.0 left 0.5).
  - The standards: the categories of the PMV cited by section 4.8, the docstring of `apply_pmv_setpoints` and `PMV_INDICES['pmv']` are the categories I to III of Table A.1 of ISO 7730:2025 and of Table B.1 of EN 16798-1 (both also have IV, ±1). ISO 7730:2025 names I to III the categories A to C of 2005, so the ePMV notebook says "the category II of EN 16798-1 and ISO 7730" instead of "the category B of ISO 7730" (run and exported again: 45 s, the same results). The clothing insulation of the example of A5 (1 and 0.5 clo) is the one that EN 16798-1 (Table B.2) and ISO 7730:2025 (A.4) assume in the heating and cooling seasons. The PMV program of Annex D of ISO 7730:2025, written in Python outside the repository, reproduces its Table D.1 within 0.01 (runs 3, 7 and 10, rounding), and with it the approximation of the metabolic correction of section 4.8.1: with the air temperature equal to the mean radiant temperature, 0.1 m/s and 50 % relative humidity, 6.1 % (PMV 0.914 against 0.905 for Fanger and Toftum) with 1.2 met and 5.5 % (0.823 against 0.782) with 1 met; the same reductions from 0.1 to 0.3 m/s and from 40 to 70 %, and PMV within ±0.01. In CEN/TR 16798-2:2019, the long-term evaluation of the comfort (proposals C2 and D1) is in clause 8 and Annex D, not in an Annex F as the proposals say.
  - Docs: section 4.8 of the detailed use (the values by season and the dynamic model, with an example) and 4.8.1 (the conditions of the approximation); `CHANGELOG.md` (Added, and Fixed for the reuse of the schedules); `CAMBIOS_CODIGO_v1.2.0.md` (§1, §3, the new §4 of A5 and §6 of the standards, §5 of the tests; the proposals are in git since `e238dad`); `TODO.md` (A5 done; its two parts not done and the tests with EnergyPlus 26.x, pending); `notes/decisions.md`; a dated note in §9.2 of `notes/PROPUESTAS_MEJORAS_post_1.1.0_v02.md`.
- Findings (EnergyPlus 25.1, the sample model of two zones in Seville):
  - EnergyPlus applies the schedules in the local time of the daylight saving time of the model: in the standard time of the results, the schedule by season changes at 23:00 of the day before, and the EMS program of the cooling season (`DayOfYear`) at 0:00 of the same day.
  - The EPW of Seville has no leap years, so a run period of 2004 has no 29 February: the EMS changes the season on 1 May, as the schedule.
  - With `DynamicClothingModelASHRAE55`, EnergyPlus takes the outdoor air temperature of the first timestep after 6 a.m. and applies the equations of ASHRAE 55 (Schiavon and Lee, 2013) of the proposal, and keeps the value until then on the next day (0.75 clo before the first one of each run period); checked in three of the four ranges (Seville was never below −5 °C). The output `Zone Thermal Comfort Clothing Value` reports the clothing insulation of the dynamic model only (0 with the schedule).
  - The field and its option are in the People objects of the IDDs of 9.4, 9.6, 25.1 and 25.2, and in the People:Instance objects of the IDD of the tag `v26.2.0` of EnergyPlus.
- Files: `accim/sim/apmv.py`, `tests/core/test_pmv_input_parameters.py` (new), `tests/core/test_people_instance.py`, `accim/sample_files/jupyter_notebooks/example_epmv_setpoints/using_epmv_setpoints.ipynb`, `docs/source/jupyter_notebooks/example_epmv_setpoints/using_epmv_setpoints.ipynb`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`, `notes/PROPUESTAS_MEJORAS_post_1.1.0_v02.md`.
- Verification:
  - `tests/core/test_pmv_input_parameters.py` (new, 20 tests), among them two simulations with EnergyPlus 25.1: the schedules by season at noon of the days 120, 121, 273, 274 and 275, with the expectancy factor of the ePMV as the cooling season of the setpoints, and the clothing insulation of the dynamic model against the equations of ASHRAE 55 in three days of January and three of July; `tests/core/test_people_instance.py` (one new test). With the related suites (`test_epmv.py`, `test_pmv_index.py`, `test_gui.py`): 179 passed.
  - `py -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider` (Python 3.14): 1437 passed and 10 skipped (EnergyPlus 26.1 and 26.2 are not installed on this computer: the golden master and 6 tests of `test_energyplus_versions.py`, pending in `TODO.md`).
  - The documentation build: the same 47 warnings (59 lines) as `HEAD` built in the same environment. The modified Python files parse as Python 3.9.
- Next step: the tasks of `TODO.md`.

### 2026-11-09
#### [done] The pending tasks of TODO.md: the How-to page of the ePMV setpoints, and the version `v1.1.0` of Read the Docs (branch `v1.2.0`)
- Context: The author asked to update the copy of accim of the server (`D:\DSG\accim`, a shallow clone of July of the branch `refactor/outputs-api-consolidation`, at 0.7.8) to the branch `v1.2.0`, and then "vamos a trabajar en las tareas pendientes; mira las del TODO.md". The branch was fetched with its history since July, and accim was installed in editable mode in the Python 3.14 of `py` (`pip install -e D:\DSG\accim`, run from another folder; it added geopy). On this computer, `python` is Python 3.10, with accim 0.7.8: the commands of these entries use `py`. The tasks blocked on the approval of the author (the priority rules and the format of the links) stay as they are.
- Changes:
  - The How-to notebook of the ePMV setpoints: `py docs/prepare_howto_notebooks.py run --run-dir D:\runs --only using_epmv_setpoints` (47 s with EnergyPlus 25.1, no problems) and `export`. Its conclusion agrees with its results: with the ePMV setpoints, the PMV of the cooling season rises from 0.38 to 0.54 and the HVAC electricity falls from 10212 to 9588 kWh; with the metabolic correction (3.6 % less activity on average), 9150 kWh with the same mean PMV; the mean operative temperatures of the cooling season, 25.11, 25.71 and 26.15 °C, from a separate run of the same simulations (the notebook does not show them).
  - Its page in the toctree of the How-to Guides (`docs/source/index.rst`), in the table of `docs/source/2_installation.md` (instead of the section 4.8.1) and in that of `docs/README.md` §7.1 ("< 1 min"), and linked from section 4.8.1 and from the Quick tutorial (§3.2); `docs/README.md` §7.2 said "los siete" notebooks, eight since A1; `CHANGELOG.md`.
  - Read the Docs: the author had activated `v1.1.0`. `/en/v1.1.0/` says "accim 1.1.0 documentation", its PDF (10.2 MB) and EPUB (8.5 MB) download, and its build (35735664) is of the commit `33f2cae8`; `docs/README.md` §2 lists the active tags up to `v1.1.0`.
- Files: `docs/source/jupyter_notebooks/example_epmv_setpoints/using_epmv_setpoints.ipynb` (new), `docs/source/index.rst`, `docs/source/2_installation.md`, `docs/source/3_quick tutorial.md`, `docs/source/4_detailed use.md`, `docs/README.md`, `CHANGELOG.md`, `TODO.md`, `DEVLOG.md`.
- Verification: `tests/core/test_docs_notebook_pages.py` (26 passed); the exported page has no paths of this computer. The documentation build (Sphinx 9.1.0, nbsphinx 0.9.8, sphinx-rtd-theme 3.1.0, myst-parser 5.1.0, pandoc 3.13): the same 47 warnings (59 lines) as `HEAD` built in the same environment, in a worktree.
- Next step: A5 (the entry above).

### 2026-11-09
#### [done] The ePMV setpoints (A1), with their metabolic correction, in the parametric module and the GUI (branch `v1.2.0`)
- Context: The author asked to go on with the work of the previous session (A2 committed and pushed in `c0693c7f`): "termines el A1 y el A5 lo dejes pendiente". His choices for A1 (2026-11-08): the expectancy factor only in the cooling season and on the cooling setpoint, with `apply_to_heating=True` also on the heating setpoint (warning), and the metabolic correction optional and documented; and a new How-to notebook `using_epmv_setpoints`, "pero no lo ejecutes; déjalo como tarea pendiente". His file of proposals has a v02 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v02.md`, not in git), with the coefficients of A1 checked in Fanger and Toftum (2002): Table 1 for e, 6.7 % per unit of PMV, and only the upper limit of the comfort zone depends on e.
- Changes:
  - `accim/sim/pmv_index.py`: the index `'epmv'` (`e` = `expectancy_factor_<zone>` in the cooling season and 1 in the heating season; the cooling setpoint divided by e; the ePMV, e·PMV for positive PMV; the options `apply_to_heating` and `metabolic_correction`; the check of 0.5 ≤ e ≤ 1); `PmvIndex.add_objects`, the EMS objects of an index besides those of the engine; the metabolic correction (`_add_metabolic_correction`, `metabolic_correction_names()`): a copy of the activity level schedule of each People object, which the EMS sets, a sensor of the original one, a program `correct_activity_<people>` (the PMV of the previous timestep of its zone, or the mean of its occupants in several zones, between 0 and 3, in the cooling season), and the outputs `Metabolic Correction Factor_<people>` and `Corrected Activity Level_<people>`.
  - `accim/sim/apmv.py`: `apply_epmv_setpoints()`; `set_pmv_input_parameters()` stops with a `ValueError` before changing anything if it is asked to set the activity level of a People object with the correction.
  - `accim/constants.py`: `EPMV_EXPECTANCY_RANGES` and `EPMV_MET_REDUCTION_PER_PMV`.
  - Parametric module: `param_apmv.change_expectancy_factor_all_zones()`, `params_dicts.epmv_setpoints_params`, the parameters type `'epmv setpoints'` in `SimulationBase` (`main.py`), `parameters.get_available_params_epmv_setpoints()`.
  - GUI: the tab *2. PMV-based setpoints* (the index, the expectancy factor and the two options; the fields of the other indices disabled, also in the table of the zones, which has a field for e); `forms.apmv_arguments()` returns `index` and only the arguments of the index; the task sets the inputs of the PMV before the setpoints and calls the function of the index.
  - The source notebook `accim/sample_files/jupyter_notebooks/example_epmv_setpoints/using_epmv_setpoints.ipynb` (PMV, ePMV and ePMV with the metabolic correction on the residential model of the aPMV notebook in Seville, with copies of its model and EPW), written with nbformat and registered in `docs/prepare_howto_notebooks.py`; not run.
  - Docs: section 4.8.1 of the detailed use (new) and 4.8 and 4.10, `parametric_and_optimisation.rst`, `2_installation.md`, `README.md`; `CHANGELOG.md`; `CAMBIOS_CODIGO_v1.2.0.md` (section 3); `TODO.md` (the notebook to run, and A5 pending); `notes/decisions.md`.
- Findings:
  - In a simulation (EnergyPlus 25.1), the sensors read at the beginning of each timestep the PMV of the previous timestep and the occupants of the current one; the heat gains of the occupants (`People Total Heating Rate`) are exactly the occupants times the corrected activity level of the previous timestep (EnergyPlus calculates the internal gains before `BeginTimestepBeforePredictor`), while the Fanger thermostat and the PMV use that of the timestep.
  - The actuators of `Schedule:Year` schedules work (the residential model), and the reporting of an actuator through an EMS output variable too, with both backends.
  - With the PMV of ISO 7730 (a scratch script, not in the repository), the correction converges to a smaller reduction than that of Fanger and Toftum: for a PMV of 1 before the correction, 6.1 % instead of 6.7 % with 1.2 met and 0.5 clo (PMV 0.914 instead of 0.906), and 5.5 % with 1 met (0.824 instead of 0.783).
- Files: `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/constants.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`, `params_dicts.py`, `parameters.py`, `main.py`, `accim/gui/forms.py`, `tasks.py`, `app.py`, `accim/sample_files/jupyter_notebooks/example_epmv_setpoints/` (new), `docs/prepare_howto_notebooks.py`, `tests/core/test_epmv.py` (new), `tests/parametric_and_optimisation/test_epmv_parameters.py` (new), `tests/parametric_and_optimisation/test_legacy_names.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `docs/source/2_installation.md`, `README.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `TODO.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification:
  - `tests/core/test_epmv.py` (new, 17 tests), among them three days of July of the sample model with both backends: the ePMV is 0.7 times the PMV of the previous timestep when it is positive, the factor is 1 - 0.067·PMV between 0 and 3, the cooling setpoint is 0.4/0.7 while the zones are occupied, and the gains follow the activity level of the previous timestep.
  - Simulations of the residential model (one People object for two floors, `Schedule:Year` activity level) with both backends: identical CSV files, and the factor is that of the mean PMV of the floors weighted by their occupants (except in the first timestep of each environment, whose previous PMV is that of the warm-up days).
  - `tests/core/test_gui.py`: 120 passed (6 new tests); a screenshot of the tab with the ePMV.
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1421 passed and 1 failed, `test_the_legacy_names_are_those_of_all_the_parameters`, which expected a name of accim 0.x for every parameter (`expectancy_factor` is new: the test now leaves out the parameters added after 1.0.0); then, with two new tests of the parameters type `'epmv setpoints'` and one of the modifier of the expectancy factor, the affected files passed (35). The documentation build: the same 59 lines of warnings. The modified Python files parse as Python 3.9. The code cells of the notebook parse; it was not run.
- Next step: run and export the notebook (`TODO.md`); A5, pending.

### 2026-11-08
#### [done] One engine for the setpoints based on indices derived from the PMV (A2), and the PMV setpoints (branch `v1.2.0`)
- Context: The author asked for the new functions of his file of proposals after 1.1.0 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v01.md`, block A: comfort indices derived from the PMV) in a new branch `v1.2.0`; he chose its P1 proposals, in the order A2, A1, A5, with one commit for each, pushed to GitHub. A2 first: one engine, so that the ePMV of A1 does not copy the code of the aPMV.
- Changes:
  - `accim/sim/pmv_index.py` (new): `apply_pmv_index_setpoints(building, index, index_parameters, ...)` and the registry `PMV_INDICES` of `PmvIndex` objects (`'apmv'` and `'pmv'`) with what depends on the index: its name in the EMS objects, its parameters by zone, the coefficient of each season, the inverse (the PMV setpoint of the thermostat) and the monitor (the index of the zone). The infrastructure, sensors, actuators, global variables, programs, calling managers and outputs of `apmv.py` moved there with the same code, except the names of the functions and the lines that depend on the index; `arguments_table` is the generic `generate_df_from_args`. A model has the setpoints of one index only (`ValueError`).
  - `accim/sim/apmv.py`: `apply_apmv_setpoints` calls the engine (the same signature, defaults and names of accim 0.x); new `apply_pmv_setpoints` (the index `'pmv'`: no coefficient and no monitor, since the index of the zone is its PMV sensor); `generate_df_from_args` calls `arguments_table`.
  - `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`: `_set_input_line` finds the lines of `set_zone_input_data_<zone>` by the names of their variables (before, the modifiers wrote the lines 1 to 4, which are other lines in the models of other indices); `_get_apmv_program_targets`, no longer used, removed.
  - Docs: sections 4.8 (the PMV setpoints, the engine, the index of each zone calculated from the PMV of the previous timestep) and 4.9 (the backends with the thermal comfort thermostats) of the detailed use, `docs/source/api/accim.sim.rst` (`accim.sim.pmv_index`), the docstring of `accim.sim`; `CHANGELOG.md`; `CAMBIOS_CODIGO_v1.2.0.md` (new); `notes/decisions.md`.
- Findings:
  - The aPMV of each zone and the hours within the setpoints are calculated at `BeginTimestepBeforePredictor`, from the PMV of the previous timestep: in a simulation, the PMV that the EMS reports in each timestep is the PMV of EnergyPlus of the previous one.
  - With the thermal comfort thermostats, the EMS and API backends give the same setpoints and EMS variables, but the results of EnergyPlus differ by rounding errors: 2.9e-10 °C in the zone temperatures and 7e-4 J in the meters, in three days of July of the sample model with two zones and VRF systems. It already happened with accim 1.1.0 and the aPMV (a worktree of `master` gives the same maximum difference as the branch); with the models of `AddAccis`, the CSV files are identical. Its cause, inside EnergyPlus, was not looked for.
- Files: `accim/sim/pmv_index.py`, `accim/sim/apmv.py`, `accim/sim/__init__.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_apmv.py`, `tests/core/test_pmv_index.py`, `docs/source/4_detailed use.md`, `docs/source/api/accim.sim.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.2.0.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification:
  - Golden master: `s07` and `s08` (the aPMV) do not change, nor do the other 33 configurations.
  - `tests/core/test_pmv_index.py` (new, 8 tests): the registry and the check of the parameters; `apply_apmv_setpoints` writes the same model as the engine; the EMS objects of the PMV setpoints; the PMV setpoints are those of the aPMV with adaptive coefficients of 0 (the programs run with the Erl interpreter of accim, in both seasons, with and without occupants); two indices in a model; the modifiers of the parametric module; three days of July with both backends of EnergyPlus 25.1 (setpoints, schedules and hours identical, the rest within a relative tolerance of 1e-6).
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1394 passed and 1 failed, the check of the texts that cp1252 lacks ('λ' in the description of the aPMV, replaced); then it passed. The modified files parse as Python 3.9.
- Next step: A1, the ePMV setpoints.

#### [done] Release 1.1.0
- Context: The author asked "quiero publicar en github, pypi, y actualizar readthedocs con la v1.1.0", after the tutorials that show the functions of 1.1.0 (entry below).
- Changes:
  - Release commit `33f2cae8` (`Release v1.1.0`): the section 1.1.0 of `CHANGELOG.md`, dated 2026-11-08, with an empty `[Unreleased]` above it and the link references; its introduction said that the simulations give the same results, and now gives the exception of mixed mode (the design days). `__version__` was already 1.1.0.
  - The branch `v1.1.0` (`ff024aab`, contained in `master`) deleted locally (`git branch -d`) and on GitHub before pushing the tag: Read the Docs removed its inactive version `v1.1.0` (of the branch) within seconds, and the tag got the slug `v1.1.0`.
  - `dist_build_package.bat`: accim wheel 0.6 MB and sdist 0.6 MB, accim-samples wheel 21.4 MB (133 files); `release.py check`, with `twine check --strict`, passed. `release.py upload` to TestPyPI and then to PyPI; `master` and only the tag pushed. GitHub release "Version v1.1.0", with the three files of `dist/` and notes in the order of 0.8.2 and 1.0.0: installation; what 1.1.0 brings, with links to the two tutorials, and how to upgrade; what changes in the usage (`modify_accis` for the comfort standard of an output IDF, and one EnergyPlus version in each Python session); the results that change; the v0.8.0 release; the documentation; and the section 1.1.0 of the changelog.
  - Read the Docs: the builds 35733306 (`latest`) and 35733307 (`master`) at `33f2cae8` passed. The version `v1.1.0` of the tag exists, but it is inactive: its activation needs the session of the author (`TODO.md`).
- Files: `CHANGELOG.md`, `TODO.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification:
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1386 passed in 13 min 49 s (the package of the release; the commit of the tutorials only changed, besides the notebooks, the export of the pages, whose tests pass).
  - Three new venvs (Python 3.14), outside the repository and with `PYTHONPATH` empty (the local one has an empty entry, the current folder): the local wheels; TestPyPI (`accim` and `accim-samples` with `--no-deps`, and their dependencies from PyPI; the three files of TestPyPI have the SHA-256 of the local ones); and PyPI, without the cache of pip. In all of them `pip check` passed (eppy 0.6.7, besos 2.2.3, pandas 3.1.1, numpy 2.5.4, PuLP 3.3.2), accim 1.1.0 was imported from the venv, with 133 sample files and the imports of the guide. With the local wheels and with PyPI, a smoke test (in the session folder, not in the repository): `get_setpoint_ems_code`, `AddAccis` with the sample `TestModel` (`results_size`), `modify_accis` on its output IDF (it adds `SetAST_CS2_*`), `estimate_results_size`, and one day of simulation of the two output IDFs with EnergyPlus 25.1 with both backends: 0 severe errors, identical CSV files.
  - Read the Docs: `/en/latest/` says "accim 1.1.0 documentation", and its pages *Using AddAccis()* (sections 2.3 and 2.4, the estimate and the banner of 1.1.0), *Using run_ep()* and the Quick tutorial (3.1.3) have the new content; the builds have the same 30 warnings as those of `e1d19f0f`, and their LaTeX commands exit with 0.
- Next step: the author activates `v1.1.0` in Read the Docs (`TODO.md`); then `docs/README.md` §2 lists the active tags up to `v1.1.0`.

#### [done] The tutorials show the functions of 1.1.0, and the How-to pages generated again with 1.1.0
- Context: The author asked: "quiero que los tutoriales (al menos, uno de ellos) muestren las nuevas funcionalidades que hemos implementado", and to publish 1.1.0 on GitHub, PyPI and Read the Docs (the release has its own entry). None of the tutorials used `print_setpoint_ems_code`, `get_setpoint_ems_code`, `estimate_results_size`, `results_size` or `modify_accis`, and the pages of `using_addAccis`, `using_runEp`, `full_example_IBPSA` and `research_paper_case_study` printed the banner of 1.0.0.
- Changes:
  - `using_addAccis` (the source notebook, in `accim/sample_files/jupyter_notebooks/addAccis`): the introduction lists the functions of 1.1.0 that it shows; section 2.1, the EMS code of the comfort standard of an output IDF only (36 EMS programs, the subprograms `SetAST_CS14_*`; 78 programs with 1.0.0, checked with the code of `v1.0.0`); 2.2.2, the estimated size of the results, which `AddAccis` prints and keeps in `results_size` (its 36 output IDFs: 31.2 MB for each simulation, 1.1 GB with each EPW; with the filtered outputs, 6.7 MB and 242 MB, since `outputs_dataframe` does not filter the meters); new section 2.3, `print_setpoint_ems_code()` (EN 16798-1, category II, comfort mode 3) and `get_setpoint_ems_code()` (the setpoints of comfort mode 2, static out of the applicability limits); new section 2.4, `modify_accis()` changes the comfort standard of an output IDF to ASHRAE 55 (it adds `SetAST_CS2_*` and indents the programs), and the IDF is saved with the name that `AddAccis` would give it.
  - `using_runEp`: `estimate_results_size()` before `run_ep()`, without simulation (23.3 MB) and with `simulate=True` (21.9 MB), compared with the files of the simulation (21.9 MB). `full_example_IBPSA`: `estimate_results_size()` before `run_ep()` (12 simulations, 362.4 MB).
  - The Quick tutorial: new section 3.1.3 (the EMS code of the setpoints and the size of the results before generating the output IDFs), and section 3.2 lists `modify_accis` and `estimate_results_size`; labels `setpoint-ems-code` and `running-simulations` in the detailed use (sections 4.3 and 4.6); `README.md` (sections 2.2.1 and 2.2.3, the description of PyPI).
  - The pages of `using_addAccis`, `using_runEp`, `full_example_IBPSA` and `research_paper_case_study` generated again (`docs/prepare_howto_notebooks.py run` and `export`, `docs/README.md` §7.2). Compared with the previous pages cell by cell (by the ids of the cells): the full example gives the same tables and figures as its page of 2026-11-07; the results of the research paper case study change slightly (the total energy demand of `Ind_Adap_MM` in Shimla, 89.67 to 89.59 kWh/m2; Ahmedabad unchanged), and `AddAccis` warns that its core zone has no windows that accim can open.
  - `docs/prepare_howto_notebooks.py`: `_merge_streams` joined the outputs of a cell up to 100 line breaks, but `_clean_stream` shortens the outputs of more than 100 lines counted with `split('\n')`, that is, from 100 line breaks: a joined output of exactly 100 line breaks was shortened, which hid the estimated size and the confirmation of the short version of `using_addAccis` (four lines more than in 1.0.0). It now joins them while they have fewer than 100 line breaks. `docs/README.md` (§7.1): the times of the pages.
- Files: `accim/sample_files/jupyter_notebooks/addAccis/using_addAccis.ipynb`, `runEp/using_runEp.ipynb`, `full_example_IBPSA/full_example_IBPSA.ipynb`; their pages and that of `research_paper_case_study` in `docs/source/jupyter_notebooks/`; `docs/source/3_quick tutorial.md`, `docs/source/4_detailed use.md`, `README.md`, `docs/prepare_howto_notebooks.py`, `docs/README.md`, `tests/core/test_docs_notebook_pages.py`, `CHANGELOG.md`.
- Verification: the four notebooks ran without problems (`using_addAccis` 62 and 101 s, `using_runEp` 201 and 202 s, `full_example_IBPSA` 554 s, `research_paper_case_study` 2102 s, with other work running); the new test of `test_docs_notebook_pages.py` fails with the export before the change, and the file passes (25 tests); the documentation builds with the same 59 lines of warnings, all of them of docstrings, and the links of the Quick tutorial to the new labels and to the pages resolve; `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider` (before the change of the export): 1386 passed.
- Next step: the release of 1.1.0.

#### [done] The GUI reviewed against the code of 1.1.0: fields for the arguments of each zone, the EMS code of the setpoints, the size of the results, the aPMV setpoints of each zone
- Context: The author asked: "quiero que revises la GUI para comprobar que está actualizada con el código; por ejemplo, no he visto ninguna opción para especificar la configuración de accis (comfort standard, etc) por zona", and then "trabaja de forma autónoma".
- Findings: the table of `zone_arguments` existed (since 2026-11-02), but at the end of the tab *Add the ACCIS* (y = 1122 of 1497 px, with 600 px visible), below the existing HVAC systems and the tolerances, as a single free-text field. Not in the GUI: `get_setpoint_ems_code`/`print_setpoint_ems_code` and `estimate_results_size` (1.1.0); the estimate that `AddAccis` prints before writing the output IDFs (the window asked before running it, with `confirm=True`); the arguments `vrf_availability_schedule`, `vrf_eer`, `vrf_cop`, `category_cooling_offset`, `category_heating_offset`, `setpoint_accuracy` and `debug_ems`; the dictionaries of `apply_apmv_setpoints` (whose keys are those of the targets, '<space> <people>' in the models with spaces, and whose unknown keys only give a warning); the zones of `filter_by_hours_within_setpoints`. The parametric tab now gives `ParametricSimulation` an eppy building (`load_idf` of 1.1.0), which its test replaced with a fake: besos only uses `saveas` and `deepcopy` of it, and a real run works. Not covered, as documented: the `custom` outputs, `modify_accis()`, the other figures and the reshaping of `Table`, and the aPMV parameters, outputs, objectives, optimisations and plots of the parametric module.
- Changes: `accim/gui/forms.py` (`zone_row_text`, `split_zone_arguments`, `zone_field_choices`, `zone_arguments_problems`, which checks each zone with every output IDF as `AddAccis` does, `setpoint_ems_code_calls`, `results_size_arguments`, `hours_zones`, `parse_apmv_zone_setpoints`, `apmv_zone_row_text`, `split_apmv_zone_setpoints`, `apmv_zone_setpoints`, and the new arguments of `add_accis_arguments` and `apmv_arguments`); `accim/gui/tasks.py` (`setpoint_ems_code`, `results_size`, `apmv_target_keys`); `accim/gui/app.py` (`_ZoneTable`, the table of the zones of the tabs 1 and 2, with fields and other arguments as pairs name=value, right below the comfort models in the tab 1; `_TextWindow`; bars of buttons below the content of the tabs 1 and 2; `AccimApp.ask_from_task` and answers of `_no_prompts` that are functions of the question and of what the task printed, so `AddAccis` runs with `confirm=None` and the window asks after its estimate; the button *Estimate the size of the results*; the zones of the tab 5; an explanation when eppy cannot read an IDF of another EnergyPlus version). The rows of the tables keep the text of the arguments: the session files do not change.
- Files: `accim/gui/forms.py`, `accim/gui/tasks.py`, `accim/gui/app.py`, `tests/core/test_gui.py`, `docs/source/4_detailed use.md` (4.10), `README.md` (2.2.7), `CHANGELOG.md`, `notes/decisions.md`.
- Verification: `python -m pytest tests/core/test_gui.py -q -p no:cacheprovider`: 109 passed (24 new). Screenshots of the tabs (with `PrintWindow`). A run through the window with EnergyPlus 25.1 and the sample model: *Find the occupied zones*, `AddAccis` with a zone in ASHRAE 55 (the output IDF has ComfStand 1 and 2) and the confirmation after the estimate (30.2 MB, as the files of the simulation: ESO 16.3, CSV 11.3, MTR and Meter.csv 2.0 MB), the EMS code, *Estimate the size of the results*, `run_ep`, the hours within the setpoints of a zone, and a parametric study with the eppy building: no error. The documentation builds with the same warnings.
- Next step: the review of the author.

#### [done] accim 1.1.0 in development on `master`: `__version__` is `1.1.0`
- Context: The author asked "hay que actualizar la versión a 1.1.0": `master` already has the changes of 1.1.0, but the GUI, the banner of `AddAccis` and the pages of Read the Docs built from `master` showed 1.0.0. He chose to change only the number now and to keep `## [Unreleased]` in `CHANGELOG.md` until the release, since the work on the GUI goes on.
- Changes: `__version__ = '1.1.0'`, which `setup.py`, `docs/source/conf.py`, the GUI and the banner of `AddAccis` read; `test_version` expects it; the two headers of the transcriptions of `AddAccis()` in the detailed use (`docs/README.md` §5: their text is already that of 1.1.0). The other mentions of 1.0.0 are historical ("since accim 1.0.0", the migration guide) and stay. §4.2 of `packaging/README.md` now names `test_version`.
- Files: `accim/__init__.py`, `tests/core/test_deprecation.py`, `docs/source/4_detailed use.md`, `packaging/README.md`.
- Verification: `python -m pytest tests/core/test_deprecation.py tests/core/test_addaccis_banner.py tests/core/test_session.py -q -p no:cacheprovider`: 36 passed; after reinstalling the editable install, `importlib.metadata.version('accim')` and `accim.__version__` are 1.1.0.
- Next step: at the release, only the `CHANGELOG.md` (`[Unreleased]` to `[1.1.0] - date`, and the links) and the commit `Release v1.1.0` remain of §4.2 of `packaging/README.md`.

#### [done] The size of the results of the simulations, estimated before running them (`accim.run.estimate_results_size`, and in `AddAccis`) (branch `v1.1.0`)
- Context: The author asked: "la próxima tarea es añadir función o método para estimar el peso de los resultados de simulación, de forma similar al existente en parametric_and_optimisation, pero que funcione con el módulo run; me gustaría que se pudiera estimar sin simulación, o de forma más exacta, con simulación, y que el usuario lo pueda elegir", and then "creo que también estaría bien conocer el peso estimado cuando se genera el idf, para poder decidir sobre los outputs". The estimate of the parametric module is the memory of the hourly tables (`get_hourly_df_parametric`); for `run_ep`, the weight of the results is that of its files on disk (and the memory of the CSV values is also given).
- Measurements (scripts in the session folder, not in the repository): the files of 9 simulations of calibration with EnergyPlus 25.1 (the sample model with the outputs of `AddAccis` at every frequency, 5ZoneAirCooled with its own outputs and with those of `ex_ac`, with design days and with SQLite): the ESO and CSV files are 90 to 95 % of the results; an ESO line of about 16.6 bytes for each hourly or timestep value, 52 to 68 bytes for each daily, monthly or run period value (with the minimum and the maximum), 39 bytes for each time stamp; the CSV has a row for each time stamp of the most frequent frequency, with a comma for each column and about 10.5 bytes for each value; the ESO has the design days when they are simulated, and the CSV too, unless `OutputControl:Files` has `Output CSV` (as in the output IDFs of `AddAccis`): then EnergyPlus writes it with the run periods only; `Output:Meter` goes to the ESO and the MTR files, `MeterFileOnly` to the MTR file only; the SQL file has about 20 bytes for each value and, with `SimpleAndTabular`, the tables. A standard hourly output IDF of the sample model writes 30.1 MB in each simulation (ESO 16.3 MB, CSV 11.3 MB, MTR and Meter.csv 2.0 MB, other files 0.5 MB), so 140 output IDFs with 6 EPWs take about 25 GB.
- Changes:
  - `accim/sim/results_size.py` (new): `estimate_simulation_size(idf)` estimates, without simulation, the size of the files of a simulation (`SimulationSize`: the bytes of the ESO, CSV, MTR, Meter.csv, SQL and other files, the cells of the CSV file, the series at each frequency and notes): the series of the `Output:Variable` objects (each key of each variable; with the key `*`, the objects that report it, `_keys`: zones, People objects, coils, VRF units, AirflowNetwork zones and surfaces with openings, plant loops, nodes...; the EMS output variables, one; the others, one each, named in the notes) and of the `Output:Meter` objects, times the times each one is reported in the run periods and in the simulated sizing periods (`SimulationControl`), times the bytes measured. Three cases found in the calibration: accim requests the HVAC demand of the facility with its name before and after EnergyPlus 9.4, and only one exists; the `District...` meters do not exist without district heating or cooling or ideal loads objects; the operative temperature of the thermostats is reported for the zones with a thermostat only. Notes for the variables reported at each HVAC timestep (`Detailed`), the `HVACTemplate` objects (not expanded) and the EDD file of `debug_ems=True`, not estimated (it can take gigabytes).
  - `accim/run/results_size.py` (new), exported by `accim.run`: `estimate_results_size(simulate=False, only_accim_idfs=None, idfs=None, epws=None, processes=2, verbose=True)`: for the IDFs and EPWs of the working folder (or of `idfs` and `epws`), groups the IDFs with the same output objects and number of objects of each type, read as text (`_outputs_signature`; eppy takes about 0.7 s for each output IDF), reads one IDF of each group with eppy and estimates it or, with `simulate=True`, runs it with the first EPW as `run_ep` runs it (EnergyPlus `-r -x -s C -p 'IDF[EPW'`), in a temporary folder that is also its working folder, and measures its files (if the simulation fails, a warning and the estimate). It prints the size of each simulation and of all of them, after `remove_files()` and the memory of the CSV values, and returns a table with a row for each IDF. `run_ep` points to it.
  - `AddAccis` estimates the size of the results of each model after adding its outputs, prints it before asking whether to write the output IDFs (with the size of all the output IDFs with one EPW), so that other outputs can be chosen, and keeps it in `results_size`; an estimate that fails only warns.
  - Documentation: `CHANGELOG.md`, `docs/source/4_detailed use.md` (4.1, the transcript of 4.4 and 4.6), `docs/source/9_migration_guide.md` (9.4), the API reference (`sphinx-apidoc`: `accim.run.results_size`, `accim.sim.results_size`), `CAMBIOS_CODIGO_v1.1.0.md` (new section 9; the tests, section 10), `notes/decisions.md`, `notes/work-log.md`.
- Files: `accim/sim/results_size.py` (new), `accim/run/results_size.py` (new), `accim/run/__init__.py`, `accim/run/run.py`, `accim/sim/accis.py`; `tests/core/test_results_size.py` (new); the documentation above.
- Verification:
  - Calibration: the totals of the 9 simulations within ±8 % (the standard hourly output IDF of the sample model, 0.4 %); validation with 7 example files of EnergyPlus that were not used to calibrate: within ±10 % for the results of more than 5 MB, and within ±45 % for those of 1 MB or less, where the other files (estimated more roughly) are a larger part.
  - `estimate_results_size` on a folder with 4 output IDFs (two groups) and 2 EPWs: 2.2 s without simulation (206.1 MB), 66 s with simulation (206.3 MB, the sizes of the earlier simulations), and no files left in the folder or in the temporary folder.
  - `tests/core/test_results_size.py` (10 tests: the series of a small model, the design days, the leap year, the SQL file and the notes, the groups, the errors, the estimate when the simulation fails, a simulation of January of an output IDF of the sample model, whose estimate is within 15 % of its ESO and CSV files, and the message of `AddAccis` before the question); the test of the simulation fails with other bytes for the hourly values (checked with a pytest plugin).
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1362 passed (10 more: `test_results_size.py`). The documentation builds with the same warnings as before.
- Next step: committed and pushed to `v1.1.0` at the request of the author; his review.

### 2026-11-07
#### [done] The EMS code of the setpoints before adding the ACCIS (`print_setpoint_ems_code`), the How-to pages generated again, and the indentation of an output IDF (branch `v1.1.0`)
- Context: The author asked: "creo que estaría bien que el usuario pudiera conocer el EMS program de las consignas que se va a usar antes de implementarlo con accim, principalmente para conocer la lógica de qué consignas se van a usar y qué sucede cuando se exceden los límites de aplicabilidad; por ejemplo, una función de ayuda que te permitiera visualizarlo"; then, to do the pending task of `TODO.md` (the How-to pages that show EMS programs); and "quiero que me enseñes un ejemplo de la indentación del código EMS en el idf; el código debería estar indentado al generar el idf, sin modificar nada más".
- Changes:
  - `accim/utils/ems_code.py` (new), exported by `accim.utils`: `get_setpoint_ems_code(comfort_standard, category, comfort_mode, ...)` gives as text the EMS code with which the ACCIS calculates the setpoints, and `print_setpoint_ems_code(...)` prints it; they take the arguments of `modify_accis`, with one value each and the same defaults. The code is built with the functions that write the output IDFs, indented, in the order in which `RunACCIS_<zone>` runs it: the inputs of the setpoints (`SetInputData_<zone>`, with those of the custom model for `ComfStand` 99), `SetAppLimits`, `ApplyCAT` and `SetComfTemp` (the branch of the comfort standard, or `return`), `SetAST`, `SetAST_Master`, the lines of the comfort mode in its subprogram `SetAST_CS<n>_<chunk>` with their rounding (`setast.subprogram_name`, new; without a comfort mode, the subprograms whole) and `SetASTnoTol`, after comments that name the comfort standard, the category and the comfort mode and explain the variables. A comfort standard that does not exist, a category that is not one of the comfort standard and a comfort mode without setpoints raise a `ValueError`, as in `AddAccis`.
  - How-to pages `full_example_IBPSA` and `using_apmv_setpoints` generated again (`docs/prepare_howto_notebooks.py run` and `export`, `docs/README.md` section 7.2; 378 and 38 s, no problems), and their item removed from `TODO.md`. Compared with the pages of 1.0.0 (section 7.4): an output IDF has 34 EMS programs instead of 78, the program `apply_aPMV_<zone>` is indented, the model is an IDF of eppy instead of besos, and logs, line numbers of warnings and times change. The results of the full example also change slightly (the tables of cells 92 to 103 and three figures; for instance, the heating demand of `BRA_Stat_MM`, 130.42 to 130.20 kWh/m2): the notebook run with the code of `a235b1c9` (before the design days of `vrf_mm`, through `PYTHONPATH`, section 7.5) gives the results of the pages of 1.0.0 exactly, so they only come from the design days of `vrf_mm` (also those of `hvac_mode` 1, whose VRF systems are sized again).
  - The indentation of an output IDF, shown to the author (nothing changed): an output IDF of `AddAccis` (the sample model, `vrf_mm`, INT EN16798, category II, comfort mode 3) has its 34 EMS programs indented, each one as `indent_lines` writes its lines; the same IDF generated with the indentation off (`indent_lines` replaced in that process only) has the same 6962 lines, and the 1071 that differ only differ in spaces (the indentation, and the alignment of the comments `!-`).
  - Documentation: `CHANGELOG.md` (Added: the functions; Changed: the pages), `docs/source/4_detailed use.md` (4.3, with an example), `docs/source/api/accim.utils.rst` (`sphinx-apidoc`), `CAMBIOS_CODIGO_v1.1.0.md` (sections 7 and 9), `TODO.md`, `notes/work-log.md`.
- Files: `accim/utils/ems_code.py` (new), `accim/utils/__init__.py`, `accim/sim/ems/setast.py`; `tests/core/test_ems_code.py` (new); `docs/source/jupyter_notebooks/full_example_IBPSA/full_example_IBPSA.ipynb`, `docs/source/jupyter_notebooks/example_apmv_setpoints_paper/using_apmv_setpoints.ipynb`; the documentation above.
- Verification: `tests/core/test_ems_code.py` (33 tests: the sections are those of the functions that write the output IDFs; the lines of each comfort mode of each comfort standard are those of its branch in its subprogram; all the categories and comfort modes without them; the static comfort standards; the custom model; the arguments rejected; the printed text); `tests/core/test_docs_notebook_pages.py`; the documentation builds with the same 59 lines of warnings; `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1352 passed (35 more: the 33 of `test_ems_code.py`, and the import of the two functions from `accim.utils` in `test_utils_package.py`).
- Next step: committed and pushed to `v1.1.0` at the request of the author; his review.

#### [done] The answers of the author: `vrf_mm` air-conditions the zones on the design days, and the EMS code of the comfort standards stays as it is (branch `v1.1.0`)
- Context: The author answered the two open questions of `notes/questions.md`: "Should `vrf_mm` also air-condition the zones on the design days? Opción (a)" and "Keep only the EMS code of the comfort standards of each output IDF of `AddAccis`? Opción (1)".
- Changes:
  - `vrf_mm` gets the rule of the design days of `ex_mm`: `program_lines.APPLY_AST_MIXED_MODE` and `SET_WINDOW_OPERATION` end with `_DESIGN_DAY_ZONE` and `_DESIGN_DAY_WINDOW`; `add_design_day_sensor` moves from `hvac/existing.py` to `ems/objects.py`, and `build.py` calls it in mixed mode (with `ex_mm`, at the same point as before, so its output IDFs do not change).
  - Option 1 was implemented on 2026-11-06 (entry below): only the status of its decision changes.
  - Tests: the Erl test of the design days, and a new test of the sensor, its schedule and the lines of the programs, both with `ex_mm` and `vrf_mm` (`test_existing_hvac_mixed_mode.py`); `test_hour_counters.py` sets the sensor `DesignDay`, as the other sensors (its strict Erl interpreter stopped: "Variable = 'DESIGNDAY' used in expression has not been initialized").
  - Documentation: `CHANGELOG.md`, `docs/source/4_detailed use.md` (4.1, `vrf_mm`), `docs/source/9_migration_guide.md` (9.4), `CAMBIOS_CODIGO_v1.1.0.md` (sections 8 and 9), `notes/decisions.md` (a new decision; that of 2026-11-06 accepted), `notes/questions.md` (no open questions), `notes/work-log.md`.
- Files: `accim/sim/ems/program_lines.py`, `accim/sim/ems/objects.py`, `accim/sim/build.py`, `accim/sim/hvac/existing.py`, `accim/sim/hvac/schedules.py`; `tests/core/test_existing_hvac_mixed_mode.py`, `tests/core/test_hour_counters.py`, 12 golden files (`b02`, `b03`, `b05`, `b12`, `b13`, `b15`, `b16`, `b17`, `s01`, `s02`, `s06`, `s09`); the documentation above.
- Verification:
  - The two tests fail with `vrf_mm` and the programs and the sensor of before (restored by a pytest plugin), and pass with `ex_mm`.
  - Golden master: only the 12 configurations of `vrf_mm` change, and only with added lines (the sensor, its schedule and the lines of the design days of each zone and window; none removed), checked line by line with a script; the golden files were written again.
  - EnergyPlus 25.1, sizing periods of the sample model (`TestModel`, without occupants on its winter design day) with `vrf_mm`, before (a worktree of `a235b1c9`) and after: both complete without severe errors. The heating design loads of its two zones go from 0 (EnergyPlus warned "Calculated design heating load for zone=... is zero") to 1871 and 2155 W, and the cooling design loads from 3709 and 4767 W to 3477 and 4496 W (the peak no longer includes the pull-down after the hours without occupants), so the VRF systems, sized by cooling, are 6.3 and 5.7 % smaller.
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1317 passed (3 more: the two tests with `vrf_mm`).
- Next step: committed and pushed to `v1.1.0` at the request of the author; before the release, the How-to pages of `TODO.md` (they show EMS programs).

#### [done] `ex_ac` and `ex_mm` with the example files of EnergyPlus: fixes for any HVAC system and the windows of mixed mode (branch `v1.1.0`)
- Context: The author asked: "quiero que trabajemos en el script type ex_mm y ex_ac; quiero que pruebes distintos idfs que te inventes o existentes modificados con distintos HVAC system para comprobar que funciona en cualquiera, independientemente de todo (siempre y cuando el modelo original funcione bien, claro)", then "ten en cuenta que en el ex_mm puede haber ventilación scheduled o con airflow network" and "las ventanas se deben poder abrir y cerrar cuando sea necesario para trabajar en modo mixto", to work autonomously, and, when the first campaign took hours, to reduce the number or the length of the simulations.
- Campaign (scripts in the session folder, not in the repository): each example file of EnergyPlus 25.1 with `People` (631; the 13 largest left out) prepared with its external files, three run periods in Seville and some outputs; simulated; if it worked, `AddAccis` with `ex_ac`, `ex_mm` (natural ventilation `ZoneVentilation` objects added to the occupied zones without it, alternately `WindandStackOpenArea` and `DesignFlowRate`), and both with all the `existing_hvac_*` options, simulated, and checked: errors of accim and EnergyPlus, severe errors that the original model does not have, whether the thermostats follow the setpoints of accim, the occupied time within the setpoints and, in mixed mode, whether EnergyPlus opens the windows that the EMS opens and only those (AirflowNetwork opening factors, or the air changes of the `ZoneVentilation` objects, against the ventilation hours of the EMS, timestep by timestep). Baseline (the code before, 10-day periods): 588 models whose original simulates, 2352 output IDFs: 46 errors of accim, 269 simulations stopped by EnergyPlus, 155 with new severe errors. After the fixes, 170 models chosen to save time (those that failed, at most two per kind of failure, those with natural ventilation and those that cover each kind of HVAC object; 5-day periods), 680 output IDFs: no error of accim; 662 complete; the 18 that stop are the two Kiva models (8), an evaporative cooler of a data center with `ex_mm` (2), a fan-powered box with all the options (1), the intermittent crash of EnergyPlus 25.1 (`HeatPumpVSAS`, below) and crashes of the parallel runs that simulate when run alone (6 of 7 checked one by one). In mixed mode, 1221 zones checked (62 with AirflowNetwork windows, 1159 with `ZoneVentilation` windows): the windows ventilate when the EMS opens them and only then, except where explained (hybrid ventilation managers kept with `MultizoneWithDistribution`; `MultizoneWithDistributionOnlyDuringFanOperation`, whose `ZoneVentilation` objects EnergyPlus only simulates while the fans are off; the fans of the models, `Intake`, `Exhaust` and `Balanced`, whose air changes are reported with those of the windows).
- Changes (problems found → fix):
  - Windows of mixed mode (`accim/sim/windows.py`, new; `model.py`): only DesignBuilder names were found (`..._Win`, `..._Door`, the zone before the first `_`; the doors between zones were opened as windows) → the exterior windows, doors and glass doors with AirflowNetwork openings (`afn_openings`), when the AirflowNetwork simulates the multizone airflows (`uses_airflow_network`; `NoMultizoneOrDistribution` was taken as AirflowNetwork); `ZoneVentilation:DesignFlowRate` gave a `BadEPFieldError` (field `Zone_or_Space_Name`) → the third field; the fans were windows → only `Natural`; ZoneLists and SpaceLists ignored → split per zone or space; the limits of the objects kept the windows closed (the OSM residential model of the golden master: maximum indoor temperature a schedule of 1 °C, its window never ventilated) → removed (`VENTILATION_LIMITS`); window names with `-` or spaces gave invalid EMS variables (`SPACE1-1_Win_OpT`) → `sanitize_ems_name`, unique; occupant ventilation controls (of the surface, or of the zone, which EnergyPlus gives to all the windows and doors of the zone, checked in `AirflowNetwork/src/Solver.cpp` of 25.1) and hybrid ventilation managers (which act on all the `ZoneVentilation` objects of the zones of their air loops) overrode the EMS → removed with a warning when accim controls windows, except the managers with `MultizoneWithDistribution` (without them, `AirflowNetwork_MultiZone_SmallOffice_VAV` stopped: "A diagonal entity is zero in AirflowNetwork matrix"); warnings for the zones without windows, the EMS actuators of the model on the windows and `MultizoneWithDistributionOnlyDuringFanOperation`.
  - `ex_mm` on the design days: the HVAC systems were off without occupants (usually the winter design day), EnergyPlus sized them for no load and stopped (`House-2FurnaceAC-*`: "air flow less than ...", water coils: "Autosizing of heating coil UA failed") → sensor `DesignDay` of the schedule `ACCIS Design Days` and lines at the end of `ApplyAST_<zone>` and `SetWindowOperation_<window>` (not wrapping the body: EnergyPlus allows 5 nested `IF`, and the window program has 5).
  - EMS of the models: `add_global_variables` and `add_internal_variables` replaced those of the model (33 example files stopped: "EMS variable not found among global variables", divisions by internal variables that no longer existed) → kept.
  - Thermostats: those of ZoneLists stopped accim (`ValueError`) → split per zone with their references (`ZoneControl:Thermostat:OperativeTemperature`, `:TemperatureAndHumidity`, `FaultModel:ThermostatOffset`, `DemandManager:Thermostats`), also the staged ones; with `existing_hvac_operative_temperature_control=True`, the thermal comfort thermostats (PMV) of the occupied zones are removed (`FurnaceWithDXSystemComfortControl`: 7 % within the setpoints, and EnergyPlus crashed) and the staged thermostats get the setpoint schedules of their zones (`MultiSpeedHP_StagedThermostat`: 0 to 0.6 % following them); with `False`, the setpoint schedules of all the occupied zones are added (EnergyPlus stopped: "Actuator AHST_ACT_... not found").
  - `HVACTemplate` models: accim did not see their thermostats, and the output IDFs kept the setpoints of the templates → `AddAccis` expands them (`accim.energyplus.expand_objects`, ExpandObjects with the IDD in its working folder); `add_accis_to_idf` stops with a `ValueError` for them.
  - Backup ideal loads (`existing_hvac_ideal_loads_backup=True`): its inlet node went into NodeLists that other objects use as single nodes (`SetpointManager:SingleZone:*`, `ZoneHVAC:IdealLoadsAirSystem`, `ZoneHVAC:VentilatedSlab`: "a Nodelist may not be valid in this context") → NodeLists of accim; it broke the models with AirflowNetwork distribution ("... is not defined as an AirflowNetwork:Distribution:Node object") and with the RoomAir model AirflowNetwork → not added there, with a warning.
  - `existing_hvac_availability_schedule` with VRF systems: `BadEPFieldError` (`obj.Name`) → `_object_name`.
  - Not accim: EnergyPlus 25.1 and 25.2 crash with the two Kiva models (`ZoneCoupledKivaConvection*`, adaptive convection algorithm) with operative temperature control, constant or scheduled; EnergyPlus 25.1 crashes at random with `HeatPumpVSAS` when the radiative fraction of the operative temperature thermostat is scheduled (3 of 5 runs, also with a schedule always 0.5; never with `Constant` nor with EnergyPlus 25.2): accim keeps its schedule. A `ZoneVentilation:WindandStackOpenArea` with height difference 0 gives no flow with the wind from behind (EnergyPlus 25.1, `ZoneEquipmentManager.cc`); the time within the setpoints of some models is limited by the models (zones without thermostats, controlled from another zone; capacity).
  - Documentation: `CHANGELOG.md`, `docs/source/4_detailed use.md` (4.1, 4.1.1, new 4.1.2 on the windows), `docs/source/5_troubleshooting.md` (the crashes of EnergyPlus), `docs/source/9_migration_guide.md` (9.4), `docs/source/api/accim.sim.rst` (the new module, with `sphinx-apidoc` as in `docs/README.md` §6), `CAMBIOS_CODIGO_v1.1.0.md` (section 8), `notes/decisions.md`, `notes/questions.md` (`vrf_mm` and the design days), `notes/work-log.md`.
- Files: `accim/sim/windows.py` (new), `accim/sim/model.py`, `accim/sim/hvac/existing.py`, `accim/sim/hvac/schedules.py`, `accim/sim/ems/objects.py`, `accim/sim/ems/program_lines.py`, `accim/sim/build.py`, `accim/sim/accis.py`, `accim/energyplus.py`; `tests/core/test_mixed_mode_windows.py` (new), `tests/core/test_existing_hvac.py`, `tests/core/test_existing_hvac_mixed_mode.py`, `tests/core/golden_master/golden/` (`b07` to `b10`, `b13`, `b15`, `b22`, `s04`); the documentation above.
- Verification: the campaigns above; new tests (11 of the windows, two of them simulations in which EnergyPlus opens the windows that the EMS opens and only those, timestep by timestep; 11 of the existing HVAC systems, one of them a simulation of `ex_mm` with the furnaces of `House-2FurnaceAC-SequentialLoad`; the design days with the Erl interpreter); golden master: only the `ex_mm` configurations (the design days), `b13` and `b15` (the limit schedules of the OSM residential model) and `b22` (the NodeLists of the backup) change, checked line by line, and the golden files were written again; `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1314 passed; the documentation build gives the same warnings as before.
- Next step: the review of the author; the open question on `vrf_mm` and the design days (`notes/questions.md`).

### 2026-11-06
#### [done] EMS programs: only the code of the comfort standards of each output IDF, and indented lines (branch `v1.1.0`)
- Context: The author asked "sería posible que el código de EMS tuviera indentaciones cuando se genera el idf? [...] de forma que se pueda ver claramente dónde empiezan y terminan los bloques if-elif-else-endif" and "qué te parecería añadir únicamente el EMS program para las consignas especificadas, en lugar de añadir todas las líneas de todos los posible comfort_standard?". He was not available to choose among the options (the code of the comfort standards of each output IDF in all the programs that depend on it; only in the subprograms and `SetAST_Master`; or no change), so the recommended one was implemented, in the output IDFs of `AddAccis` only, for his review (`notes/questions.md`).
- Changes:
  - Indentation: `ems.programs.indent_lines` (4 spaces, `INDENTATION`, for each block `IF` or `WHILE`; the keyword is what comes before the first space, as in EnergyPlus; the spaces that a line had are replaced), used by `add_program` and `set_program_lines`. eppy strips the fields when it reads an IDF, so `indent_programs(idf)` indents all the programs and subroutines of a model: `AddAccis` calls it after reading the text of the model again, and `modify_accis` at its end.
  - The code of the comfort standards: `ems.program_lines.for_comfort_standards(lines, standards)` keeps the branches of some comfort standards of a chain `if ComfStand == ... endif` (the conditions only name them; `else` becomes an `elseif` of those that no condition names; a `ValueError` for other lines). `setast.master_program_lines(comfort_standards)`, `setast.subprograms(comfort_standards)` (the argument was `comf_stands`), `setast.subprogram_comfort_standards(idf)` and `inputs.zone_comfort_standards(idf)`. `programs.set_comfort_standard_code(idf, standards)` writes `SetComfTemp`, `SetAppLimits`, `ApplyCAT`, `CountHours_<zone>` and `SetAST_Master` from their templates and replaces the subprograms `SetAST_CS<n>_<chunk>` (at the end of the programs); a program without code for these comfort standards (`SetComfTemp` and `ApplyCAT` with ESP CTE and INT ISO7730) only returns, since EnergyPlus needs a line (`\min-fields 2`). `AddAccis._write_output_idfs` calls it before saving each output IDF, with the comfort standards of its zones; `modify_accis`, and `modify_ComfStand` of the parametric module (with an output IDF and `bypass_add_accis=True`, for instance), add the code of the comfort standards that they set if the model lacks it, and remove none (`programs.add_comfort_standard_code`); `add_accis_to_idf` keeps the code of all of them (the parametric module changes `ComfStand` in each sample).
  - Tests: new `tests/core/test_comfort_standard_code.py` (15 tests: the indentation; the chains; with the Erl compiler, the programs with the code of each comfort standard give the same variables as with that of all of them for every category and comfort mode, in 36 timesteps with RMOT and PMOT different; a comfort standard without its code stops; two zones with different comfort standards; `modify_accis` and `modify_ComfStand`). `test_zone_arguments.py` checks the code and the indentation of the output IDFs; `test_modifyaccis_setast.py` and `test_space_instance_names.py` compare indented lines.
  - Documentation: `CHANGELOG.md` (Unreleased), the migration guide (9.4), the detailed use (4.2: the comfort standard of an output IDF is changed with `modify_accis`), the docstrings of `AddAccis`, `add_accis_to_idf` and `modify_accis`, `CAMBIOS_CODIGO_v1.1.0.md` (section 7), the text of the source notebook `full_example_IBPSA`, `TODO.md` (regenerate two How-to pages), `notes/decisions.md` and `notes/questions.md`.
- Files: `accim/sim/accis.py`, `accim/sim/ems/programs.py`, `accim/sim/ems/program_lines.py`, `accim/sim/ems/setast.py`, `accim/sim/ems/inputs.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`; `tests/core/test_comfort_standard_code.py` (new), `tests/core/test_zone_arguments.py`, `tests/core/test_modifyaccis_setast.py`, `tests/core/test_space_instance_names.py`, the 22 golden files `b*.txt.xz`; the documentation above.
- Verification:
  - An output IDF of the sample model (`vrf_mm`, two zones, INT EN16798): 78 EMS programs with 6851 lines (645 KB) before, 34 with 1393 lines (357 KB) now.
  - The test of the Erl compiler fails if the branch `else` is left out or if the hours of a comfort standard with PMOT are counted with the branch of RMOT (checked by changing `for_comfort_standards`); with RMOT and PMOT equal, as in its first version, it missed the second.
  - Golden master: the 22 configurations of `AddAccis` change. In their 424 output IDFs, a script checked that the other objects are identical, that only subprograms of comfort standards that the zones do not use are removed (18434), and that the chains and `SetAST_Master` are the old ones cut by `for_comfort_standards`; the 9 configurations of the in-memory functions do not change (the comparison ignores the spaces). The golden files were written again.
  - EnergyPlus: identical CSV results for 19 pairs of output IDFs (before: the golden files or a worktree of `5f133cb0`; now: this code): 13 of the golden master (`b01` with ESP CTE, CHN GBT50785 Cold, AUS Williamson with comfort mode 0.1, MEX Oropeza Arid and INT ISO7730; `b02`; `b04`, PMV; `b07`, `ex_mm`; `b11`, OSM office; `b15`, OSM residential; `b16`, `b17` and `b18`, with EnergyPlus 26.2), one of INT EN16798 with `vrf_mm`, two with `zone_arguments` (comfort standards 0 and 13, 1 and 13), the custom model with valid coefficients, and the sample models of EnergyPlus 9.4 and 9.6. The custom model with the default coefficients of the golden master stops in the sizing, before and now. Simulations run in parallel need a working folder each: ReadVarsESO writes `readvars.audit` in the working folder, and EnergyPlus ends with a fatal error when another run removes it.
  - Speed: `AddAccis` with the 140 output IDFs of the sample model, in interleaved runs: 15.5 to 16.4 s now, 16.0 to 17.0 s before (`5f133cb0`), 4.7 to 5.8 s with 1.0.0.
  - `tests/core` and `tests/parametric_and_optimisation`: 1292 passed in 9 min 41 s. The numbered tests of the parametric module (EnergyPlus 9.6, models of `add_accis_to_idf` with indented programs): 87 passed in 37 min (at the same time as the other tests); `08_test_accim_predef_model.py` again after the last change of `modify_ComfStand`: 4 passed. The documentation builds with the same 59 lines of warnings, none from the changed modules or pages.
- Next step: the review of the author (`notes/questions.md`); regenerate the How-to pages `full_example_IBPSA` and `using_apmv_setpoints` before the release (`TODO.md`).

#### [done] `accim.sim` restructured around eppy (branch `v1.1.0`)
- Context: The author asked for "otra reestructuración de accim, usando, cuando sea posible, eppy", mainly in `accim.sim`, in a new branch `v1.1.0`, "lo más fácil y simple de entender"; on seeing that eppy is slower, he preferred it "más entendible aunque sea un poco más lento", and eppy rather than besos "siempre que podamos" (decision in `notes/decisions.md`). Branch `v1.1.0` from `master` (`73f958b5`).
- Changes:
  - Reading: `accim.sim.accis.load_idf` reads every model with eppy, also with `'auto'` (the version of the `Version` object of the file, `idd_path`, and `find_energyplus` for a `FileNotFoundError` with the folders searched), and stops with a `ValueError` for a model of another version once eppy has an IDD; `_set_idd`, `_idd_version` and `_check_besos_idd` removed. `Table`, `chile_funcs.apply_heating_activation_time_sch` (which imported besos with the module), `verify_accim_simulation`, `AccimSimulationVerifier`, `modify_timesteps_path`, `set_occupancy_to_always_path` and `set_operative_temp_control(idf_path=...)` use it instead of `besos.eppy_funcs.get_building`. besos stays in the parametric module and in `accim.utils.outputs` (it runs EnergyPlus and reads the ESO); `accim.utils.get_building` is still that of besos.
  - Writing: `generation.IdfWriter` and `_save_text` removed; `generation.set_combination(idf, args, combination, zone_arguments)` sets the inputs of each zone (`set_program_lines` with `input_lines`), and `AddAccis._write_output_idfs` saves each output IDF with `IDF.savecopy`. `AddAccis` reads each input file twice (`input_idfs`, and the model that gets the ACCIS; `copy_idf` removed) and keeps `idf.idfstr()` of each model, which `IDF(StringIO(text))` reads again (an eppy model of the sample takes about 20 MB, its text 0.14 MB).
  - Editing: `accim/sim/idf_tools.py` removed. `try_objects` → `idf.idfobjects[...]` (the types that all the IDDs 9.1 to 26.2 have) or `idf.idfobjects.get('SPACE', [])` (Space and SpaceList since 9.6, People:Instance and People:Definition since 26.2, the radiant `:Design` objects since 9.6; checked in the IDDs of 9.0.1, 9.4 and 9.6; with besos, `.get` needs the key in capitals); `remove_objects` → `removeallidfobjects`; `add_program` and `set_program_lines` (which deletes `fieldvalues[2:]` and sets each line by its field name, so that eppy extends the fields of the IDD) in `ems/programs.py`; `.obj` → `fieldvalues`/`key` in `ems/inputs.py`, `ems/programs.py`, `ems/objects.py`, `hvac/schedules.py`, `hvac/existing.py`, `utils/people.py` and `utils/accim_args.py`; the existence checks with `IDF.getobject` (case-insensitive) in `model.py`, `ems/objects.py`, `ems/programs.add_programs`, `hvac/vrf.py`, `hvac/schedules.add_compact_schedule`, `hvac/existing.py` (availability managers, node lists, equipment lists, radiant design objects), `apmv.py` and `utils/people.get_people_definition`. One `ems.objects.add_sensor` for the sensors of `ems/objects`, `hvac/vrf` and `hvac/existing`; `existing._add_schedule` → `add_compact_schedule`; `existing._zone_lists` shared; the probe of the names of the limits of the VRF outdoor units, once instead of once per zone.
  - Python API backend: `energyplus_api/idf.py` rewritten: `read_ems(idf)` with the field names of eppy, and `prepare_for_api(idf)` (removes the programs, subroutines, calling managers and actuators with `removeallidfobjects`, changes the EMS output variables of programs, adds the global variable); `parse_idf`, `read_idf`, `render_idf`, `objects_for_api` and `IdfObject` removed. `runner.run_simulation` reads the version with `read_idf_version` (so the check of the API version comes first), the model with `load_idf`, and saves it with `saveas`. `tools/compare_backends.py` shortens the run period with eppy.
  - `apmv.py`: the programs as lists of lines through `add_program`, the lines of the cooling season shared with `SetAST_Master` (`ems/setast.COOLING_SEASON_LINES`), the four blocks of `set_pmv_input_parameters` as one loop. `chile_funcs.py`: the 130 fields of the schedule from `_MONTHS` (identical to the old ones, checked), `load_idf`, one `savecopy`.
  - Found on the way: `existing._outdoor_temperature_limits` read each limit with `str(value or '')`, so a limit of 0 °C given as a number (as eppy reads it) was taken as the default of the IDD; fixed.
  - Tests: `test_generation.py` (`set_combination` instead of `IdfWriter`), `test_energyplus_api.py` (the models read with eppy through `_idf()`, the run periods set by their field names), `test_load_idf_versions.py` (the message of eppy, and a new test that `load_idf` gives the `IDF` of eppy), `test_chile_funcs.py` (new), `test_existing_hvac.py` (the limit of 0 °C, new; `idfstr`), `test_modifyaccis_setast.py`, the fakes of `test_people_instance.py`, `test_space_instance_names.py`, `test_table_columns.py`, `test_table_spaces.py`, `test_utils_idf_hierarchy.py` and `test_zone_arguments.py` (`getobject`, `.get`, `fieldvalues`), and the tests of `Table`, which patch `accim.sim.accis.load_idf` instead of `get_building`; the golden files of 19 configurations written again.
  - Documentation: `CHANGELOG.md` (Unreleased), the migration guide (9.4, new), the detailed use (4.1, eppy; the aPMV example with `load_idf`; `run_simulation`), the troubleshooting (the IDD of the session), `docs/source/api/accim.sim.rst` (without `idf_tools`), `tests/core/golden_master/README.md`, `CAMBIOS_CODIGO_v1.1.0.md` (new, with a pointer in the 1.0.0 guide), `notes/decisions.md`, `notes/work-log.md`.
- Files: `accim/sim/` (`accis.py`, `apmv.py`, `chile_funcs.py`, `generation.py`, `model.py`, `outputs.py`, `people.py`, `ems/inputs.py`, `ems/objects.py`, `ems/programs.py`, `ems/setast.py`, `energyplus_api/__init__.py`, `energyplus_api/idf.py`, `energyplus_api/runner.py`, `hvac/existing.py`, `hvac/schedules.py`, `hvac/vrf.py`; `idf_tools.py` removed), `accim/utils/` (`accim_args.py`, `editing.py`, `people.py`, `verification.py`), `accim/data/postprocessing/main.py`, `tools/compare_backends.py`, 20 test files and `tests/core/golden_master/golden/` (19 files), `docs/source/` (`4_detailed use.md`, `5_troubleshooting.md`, `9_migration_guide.md`, `api/accim.sim.rst`), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `CAMBIOS_CODIGO_v1.1.0.md`, `DEVLOG.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification:
  - Baseline on `master`: 1273 passed in 10 min 24 s.
  - Golden master: 12 configurations did not change: those of the in-memory functions (`s01` to `s09`, whose models the golden master reads with besos), `b15` (with an explicit version, read with eppy before too) and `b13` and `b14` (OpenStudio models, whose numbers are already as eppy writes them); the other 19 differed only in 2926 numeric fields with the same values (compared field by field: `0.0`→`0` 814, `2.0`→`2` 798, `1.0`→`1` 405, `0.00000001`→`1e-08` 399, `3.0`→`3` 399, `-0`→`0` 36, the glare angle of the `Daylighting:Controls` of the OSM office...). The first output IDF of `b02`, `b11` and `b17` (EnergyPlus 25.1 and 26.2), as in the golden files and as written now, simulated for 3 days with Seville.epw: identical CSV files. Then the golden files were written again.
  - `tests/core` and `tests/parametric_and_optimisation`: 1277 passed in 8 min 50 s; the numbered tests of the parametric module (EnergyPlus 9.6, IDF objects of besos): 87 passed in 24 min 19 s; the tests of the API backend run the sample model and the shading example of EnergyPlus with both backends: identical CSV files.
  - The new test of the limit of 0 °C fails with the code before (the old line restored for the check).
  - Speed: `AddAccis` with the 140 output IDFs of the sample model: 5.5 to 5.9 s with 1.0.0 (a worktree of `master`, with the import of besos of `'auto'`), 16.7 s now; one output IDF saved by eppy, 126 ms, and by `IdfWriter`, 7 ms (`EpBunch.__repr__` formats the comments of all the fields of the IDD of each object).
- Next step: the review of the author (committed and pushed to `v1.1.0` at his request); the version 1.1.0 in `accim/__init__.py` at the release, and the branch `v1.1.0` merged and deleted before pushing the tag (`packaging/README.md`).

### 2026-11-03
#### [done] Release 1.0.0
- Context: The author said that 1.0.0 was finished, and asked to publish it on PyPI, make the GitHub release, move the changes to `master` and push them, and make sure that the notebook pages of Read the Docs show the results of every cell (entry below). It gathers the work of the branch `v1.0.0` (`CHANGELOG.md`, section 1.0.0), with the sessions saved in files of the same day, which were not committed yet.
- Changes:
  - On `v1.0.0`: the sessions (`70883b3a`, code and tests; `2789546a`, notebook, documentation and tracking, after 99 tests of `test_session.py` and `test_gui.py`) and the notebook pages (`0092cce4`). `master` fast-forwarded from `a4a3e164` to `v1.0.0`, and release commit `b5dd5578`: the section 1.0.0 of `CHANGELOG.md`, dated 2026-11-03 and without "(branch `v1.0.0`)", and its link references (`__version__` was already 1.0.0).
  - The branch `v1.0.0`, with the approval of the author, deleted locally (`git branch -D`, after checking that it is an ancestor of `master`: `-d` compares it with `origin/v1.0.0`) and on GitHub (after pushing `master`), before pushing the tag: with a branch and a tag of the same name, git cannot tell which one `v1.0.0` is, and Read the Docs had a version `v1.0.0` of the branch, which would have given the tag the slug `v1.0.0_a`. Read the Docs removed that version within seconds.
  - `dist_build_package.bat`, and `release.py upload` to TestPyPI and then to PyPI; `master` and only the tag pushed. GitHub release "Version v1.0.0", with the three files of `dist/` and notes in the order of 0.8.2: installation, what 1.0.0 brings, the old names as deprecated aliases (migration guide), some results that change, the v0.8.0 release, the documentation and the section of the changelog.
  - Read the Docs: the builds of `master` and `latest` at `b5dd5578` failed in the PDF, "TeX capacity exceeded, sorry [buffer size=200000]": the value of `accim.sim.ems.setpoint_lines.SETPOINT_LINES` took more than 200,000 characters in one line of the LaTeX file. With a failed format, Read the Docs publishes none, so the site still showed 0.8.2. `docs/source/conf.py` (`6cb7d172`) cuts the values of the `py:data` and `py:attribute` directives longer than `MAX_VALUE_LENGTH` (300) characters (the longest line of `accim.tex`, from 185,439 to 11,618 characters; the directives are the same in Sphinx 7.4.7, that of Read the Docs). With the approval of the author, the tag `v1.0.0` was moved to that commit (`git tag -f`, `git push --force origin refs/tags/v1.0.0`; the files of the package are those of `b5dd5578`, from which the distributions were built), so that Read the Docs can build the version `v1.0.0`; the GitHub release follows the tag. Read the Docs updated the commit of the tag with the next push to `master` (`2cb98244`, the guides), and the author then activated the version `v1.0.0`.
  - Guides: `packaging/README.md` (a branch with the name of the tag, the builds of `master` that must pass, the moved tag, the count of the sample files without `__pycache__`) and `docs/README.md` (§2: the fatal errors of pdflatex, `MAX_VALUE_LENGTH`, the active versions up to `v1.0.0`). `TODO.md`: the release left the backlog.
- Files: `CHANGELOG.md`, `docs/source/conf.py`, `docs/README.md`, `packaging/README.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification:
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider` on `b5dd5578`: 1273 passed in 10 min 15 s.
  - Distributions: accim wheel 0.6 MB and sdist 0.5 MB, accim-samples wheel 21.4 MB (133 files); `release.py check` passed, with `twine check --strict`.
  - Three clean venvs (Python 3.14), outside the repository: the local wheels; TestPyPI (`accim` and `accim-samples` with `--no-deps` and the dependencies from PyPI; the downloaded wheel is identical to the local one); and PyPI without the cache of pip (in the first minute, "No matching distribution", the CDN). In all of them `pip check` passed (PuLP 3.3.2, eppy 0.6.7, pandas 3.1.0, numpy 2.5.4, besos 2.2.3), `ParametricSimulation`, `OptimisationSimulation`, `rename_epw_files`, `accim.sim.accis`, `save_session`, `load_session` and `accim.gui` imported, and there were 133 sample files (175 with the `__pycache__` that pip compiles; the command of the guide now leaves them out). With the local wheels and with PyPI, the installed accim generated with `AddAccis` two output IDFs of the sample `TestModel` (`vrf_mm`, EN 16798-1 and the custom model) and simulated them for 1 day with EnergyPlus 25.1 with both backends: 0 severe errors, identical CSV files.
  - Read the Docs: `master` and `latest` passed at `6cb7d172` and at `2cb98244`, with the PDF (1090 pages); the version `v1.0.0` (build 35619777, at `6cb7d172`) built its HTML, PDF (1090 pages) and EPUB, and `/en/latest/` and `/en/v1.0.0/` say "accim 1.0.0 documentation". The script of the entry below compared the 23 notebook pages of `latest`, `master` and `v1.0.0` with their notebooks, cell by cell: every cell with outputs shows all of them, with no empty output, and all their images load (HTTP 200).
- Next step: none for the release.

### 2026-11-03
#### [done] Notebook pages without empty outputs in Read the Docs
- Context: Before the release, the author asked to make sure that the notebook pages of Read the Docs show the results of every cell. The pages are executed copies (`nbsphinx_execute = 'never'`), exported by `docs/prepare_howto_notebooks.py` and `docs/prepare_parametric_notebooks.py`.
- Changes: `_clean_outputs` of `docs/prepare_parametric_notebooks.py` (which the How-to export also uses) leaves out the views of widgets (`application/vnd.jupyter.widget-view+json`) through `_without_widget_view`: the export drops the state of the widgets (`metadata.widgets`), without which nbsphinx renders them as an empty `<script>`; their other formats are kept, unless they are only a progress bar (tqdm). The page of tutorial 10 (`10_decision_support_robustness_and_session_merge.ipynb`) had two of them, the progress bars of `run_robustness_analysis` (empty boxes in the published page of 0.8.2 too); they were removed from the page without running it again (the rest of the file is byte for byte the same). New test `tests/core/test_docs_notebook_pages.py` (no views of widgets, errors or empty streams in the 23 pages; the export drops progress bars and keeps the other formats of other widgets). `docs/README.md` (§7.2, §7.4).
- Files: `docs/prepare_parametric_notebooks.py`, `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/10_decision_support_robustness_and_session_merge.ipynb`, `tests/core/test_docs_notebook_pages.py` (new), `docs/README.md`, `CHANGELOG.md`.
- Verification: the new tests pass, and 2 of them fail with the code before (the page of tutorial 10 and the export). Local Sphinx build (`python -m sphinx -E -b html`, Sphinx 9.1, nbsphinx 0.9.8): 47 warnings, all from docstrings. A script compared each of the 23 notebook pages of the build with its notebook, cell by cell (outputs, consecutive streams joined as nbsphinx does, images and their files): every cell with outputs shows all of them, with no empty output and no missing image; the same script finds the two empty outputs in the published page.
- Next step: the release of 1.0.0, and the same check on Read the Docs.

### 2026-11-03
#### [done] Sessions saved in a pickle file, to resume them, and a JSON file, to read them (Table, accim.utils, the GUI)
- Context: The author asked that the classic workflow (as in the notebook of the research paper case study: `rename_epw_files`, `AddAccis`, `run_ep`, `Table`) could save a pickle file to resume the session, "as the parametric module already does", also in the GUI, and additionally a JSON file that people can read. Asked to choose, he took both `Table.save`/`Table.load` and `save_session`/`load_session`, and in the GUI the whole session (the forms of all the tabs, the table, the hours and the parametric results) plus opening in the tab *Table and figures* the tables saved in Python. The results of `run_ep` stay in the CSV files, but the tables were lost with the session: the hourly table of the 4 sample CSV files takes about 9 s to make (its pickle, 0.06 s to write and 0.1 s to read).
- Changes:
  - `accim/utils/session.py` (new; `save_session` and `load_session` exported lazily by `accim.utils`): `save_session(filename, /, *, json_max_rows=1000, **objects)` writes `<filename>.pkl` (`pd.to_pickle` of `{'accim_session': 1, 'accim_version', 'saved', 'folder', 'objects'}`) and then `<filename>.json` (a description, the metadata and each object as `{'type', 'value'}`; `_json_value`: the tables of `Table` through their `_json_content`, the DataFrames and Series as `{'number_of_rows', 'rows_shown', 'data'}` with their first `json_max_rows` rows and their index unless it is the default one (pandas 3 turns `iloc[[0, 2]]` into `RangeIndex(0, 4, 2)`, which is not), the columns of several levels joined with '[', the numbers of numpy, dates and paths, NaN as null and infinity as 'Infinity' (strict JSON: `allow_nan=False`, `ensure_ascii=False`), and other objects as their `repr`). Each file is written through a temporary one (`os.replace`), the pickle first (if the JSON fails, a `RuntimeError` says that the pickle file was saved), and an object that pickle cannot save is named in a `TypeError` (`_check_picklable`), with no file written. `load_session` returns the objects by name and prints when, with which version and where they were saved; the JSON file and the tables of `Table.save` get hints.
  - `Table` (`accim/data/postprocessing/main.py`): `arguments` (the arguments of `__init__`, from `locals()` at its start), `type_of_table`/`custom_cols` of the last successful `format_table` (`'all'` while it runs and after a failure; `custom_cols` is read once, so generators work), `_JSON_ATTRIBUTES`, `_json_content`, `save(filename='accim_table', json_max_rows=1000)` (pickles the table itself; a table of `concatenated_csv_name` has nothing to save) and the classmethod `load(pickle_path)` (`.pkl` can be left out).
  - GUI: `tasks.SESSION_FORMS` (`'gui_forms'`), `table_format`, `save_table`, `open_table` (formats the table again as it was), `save_session` and `open_session` (rejects the sessions saved in Python); `app.py`: the menu *Session* (*Open a session...*, *Save the session...*), `state()`/`restore()` in every tab (fields, check buttons, selections of the lists, tables of the zones and of the parameters, texts of the cities and countries), `HoursTab.shown`/`clear` (`show` takes the zones), `TableTab.save_table`/`open_table`/`clear` (the buttons *Save the table...* and *Open a table...*; the figures make the table again with `tasks.table_format` instead of the former `table_type`), `ParametricTab.clear_results`, and `AccimApp.tabs`/`session_objects`/`save_session`/`open_session`/`restore_session` (the folder first, so that the lists have the files of the folder before their selections are restored; the list of the comfort standards is enabled to restore its selection with PMV setpoints; the files that are not in the folder are listed in the log; a session without results clears those of the window). The paths are made absolute before the tasks, which run in the folder of the file.
  - The notebook of the research paper case study: section 3.3.3 (`dataset_runperiod.save`, `save_session` with both tables and the lists of files, `load_session` and `Table.load` to resume them, and the keys of the JSON file), before the cleanup, which deletes these files too; its page was regenerated.
  - Documentation: section 4.7.2 (new) and 4.10 of `docs/source/4_detailed use.md`, `docs/source/api/accim.utils.rst`, `README.md`, the docstrings of `accim.gui`; `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`, `notes/decisions.md`.
- Files: `accim/utils/session.py` (new), `accim/utils/__init__.py`, `accim/data/postprocessing/main.py`, `accim/gui/app.py`, `accim/gui/tasks.py`, `accim/gui/__init__.py`, `tests/core/test_session.py` (new), `tests/core/test_gui.py`, `accim/sample_files/jupyter_notebooks/research_paper_case_study_v0-7-3/research_paper_case_study.ipynb`, `docs/source/jupyter_notebooks/research_paper_case_study/research_paper_case_study.ipynb`, and the documentation above.
- Verification: 14 tests in `tests/core/test_session.py` and 9 new ones in `tests/core/test_gui.py` (the window saves and opens sessions, with the selections, the results and the files that are no longer in the folder; tab 6 saves and opens real tables). A review of the change found three problems, fixed with tests: the JSON of whole hourly tables (the hourly table of the 4 sample CSV files with all its columns: 5.4 s and 70 MB against 0.06 s for its pickle; the reviewer measured 21.5 s, 292 MB and 0.5 GB of memory for 24 simulations; now 0.11 s and 2.3 MB), `format_table` recording its arguments before its checks (a table saved after a failed call could not be opened by the GUI) and consuming generators, and relative paths resolved twice by the GUI. A session saved in one window and opened in a new one (screenshot reviewed). The notebook ran end to end with EnergyPlus 25.1 (2007 s, no problems) and its page was exported: against `HEAD`, only its new cells, the line numbers in the warnings of pandas, the cut of a long log of `AddAccis` and the list of files of the cleanup differ (the figures and the tables are the same). `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1249 passed in 9 min 20 s; the documentation builds without new warnings (`python -m sphinx -E -b html`, with an output folder on the drive of the sources: nbsphinx stops when they are on different drives).
- Next step: the review of the author; the release (`TODO.md`, P1).

### 2026-11-03
#### [done] The answers of the author to the P2 items: radiant systems, GUI, ESP CTE in the full sets, CHN Yang and EnergyPlus 26.1
- Context: The author answered the five P2 items of `TODO.md`: the radiant systems, ventilated slabs and cooling panels follow the setpoints, "but as one or several True/False arguments that apply the change or not, in line with the previous decisions" (he chose `True` as the default when asked); the GUI shows the `existing_hvac_*` arguments (with `ex_ac` and `ex_mm`); `sampling_full_set()` keeps one row of ESP CTE for each combination of the other parameters (the first value of `category` and `comfort_mode`); he checked the formulas of CHN Yang `(6, 2)` and `(6, 3)` against the source and corrected 2 lines of `(6, 2)`; and he installed EnergyPlus 26.1 for the simulations. Then he asked to see an output IDF, to know whether the EMS code changed from 0.x to 1.0.0.
- Changes:
  - Radiant systems (`existing_hvac_radiant_setpoints=True`, `hvac/existing.set_radiant_setpoints`): the objects of `_RADIANT_FIELDS` in occupied zones (the zone of a cooling panel is that of the `ZoneHVAC:EquipmentList` that has it, through `ZoneHVAC:EquipmentConnections`) get `AHST_Sch_<zone>`/`ACST_Sch_<zone>` (added if missing, `_add_schedule`) in the setpoint fields that are not blank, so EnergyPlus keeps deciding whether they heat or cool from their nodes, flows and schedules; the control temperature becomes `OperativeTemperature` (`OperativeTemperatureSetpoint` for the types `...Setpoint`). Variable flow: the control temperature schedules and type of its `:Design` object (since 9.6; in the main object before), copied as '<zone> ACCIS <design>' when systems of several zones share it (`_design_object`). Constant flow and ventilated slabs: both the high and the low control temperature of each mode are the setpoint (on/off at it; EnergyPlus accepts equal values: `LowTempRadiantSystem.cc` and `VentilatedSlab.cc` of 25.1 divide by the difference only when it is not 0, and stop only when high < low). Electric and high temperature: the heating setpoint. Cooling panels: in a zone with a thermostat (also through a `ZoneList`, `_thermostat_zones`), the control type `ZoneTotalLoad`, because their operative temperature control gave 420 "Plant flows do not resolve" severe errors in `5ZoneCoolingPanelBaseboard` (isolated: the control type, not the schedule); without a thermostat, the cooling setpoint schedule; the panels already controlled by the load are skipped. The step runs before the thermostats, so that the zones whose radiant systems follow the setpoints (`model.radiant_zones`) are left out of the warning about zones without a thermostat. `False` keeps the warning (`warn_own_setpoints`). The argument in `build.add_accis_objects`, `AddAccis`, `add_accis_to_idf` (`_check_existing_hvac_arguments`) and the four constructors of the parametric module.
  - GUI: `forms.EXISTING_HVAC_OPTIONS`, `EXISTING_HVAC_AVAILABILITY`, `EXISTING_HVAC_DEFAULTS` (those of `AddAccis`) and `existing_hvac_arguments()` (an empty schedule is `None`; commas, semicolons and `!` are rejected); `add_accis_arguments` gives them with `ex_*`, `parametric_arguments` with `ex_ac` (`existing_hvac`), and `tasks.parametric_study` passes them to `ParametricSimulation`. `app.py`: a frame of these options in *Add the ACCIS* and *Parametric study* (`_existing_hvac_widgets`, `_set_existing_hvac_state`: enabled with `ex_*`, the two options of the setpoints only with temperature setpoints, an editable combobox for the schedule).
  - ESP CTE and INT ISO7730 in the full sets (`param_accis.drop_invalid_param_combinations`, `_INDEPENDENT_OF`): their rows keep only the first value of `category` and `comfort_mode` (ISO7730: `comfort_mode`) in the plan, instead of all being dropped (ESP CTE) or kept only with `comfort_mode` 0 (ISO7730); the setpoints of ESP CTE depend only on the hour and the tolerances (`SETPOINT_LINES[(0, None)]`).
  - CHN Yang: the 2 lines of the author in `setpoint_lines.py`; `tests/core/test_setast_chn_yang.py` (22 tests; 12 fail with the former lines). The golden master changes in all its configurations, since every output IDF has the subprograms of all the comfort standards; a script checked that only these 2 lines differ in each output (the aPMV configurations `s07`, `s08` do not change), and the golden files were written again.
  - Golden master: with a change in every configuration, the test hung for more than 25 minutes in `_golden.text_diff` (a full `difflib` diff of the text of `b01`); it now diffs a window of 4000 lines from the first different line (`itertools.islice`, hunk headers moved to the real line numbers by `_shift_hunk`); about a minute again. New test of the window.
  - EnergyPlus 26.1: new test `test_custom_model_simulates_with_26_1`; the comments that dated the stop of the custom model to 26.1 now say 26.2 (see Verification).
  - Documentation: `4_detailed use.md` (4.1.1: the fifth argument, the results of the radiant example files, the warnings of the outdoor air controllers with `'On 24/7'`; arguments table and list; 4.10), `9_migration_guide.md` (9.2; 9.3: the radiant systems, CHN Yang, the rows of ESP CTE), `parametric_and_optimisation.rst`; `CHANGELOG.md`, `TODO.md` (the five items done), `notes/decisions.md` (four decisions; the one of 2026-10-31 on CHN Yang superseded), `CAMBIOS_CODIGO_v1.0.0.md`, `tests/README.md`, `tests/core/golden_master/README.md`.
- Files: `accim/sim/hvac/existing.py`, `accim/sim/model.py`, `accim/sim/build.py`, `accim/sim/accis.py`, `accim/sim/ems/setpoint_lines.py` (by the author), `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `accim/gui/forms.py`, `accim/gui/app.py`, `accim/gui/tasks.py`; tests: `tests/core/test_existing_hvac.py`, `test_setast_chn_yang.py` (new), `test_gui.py`, `test_energyplus_versions.py`, `test_golden_master.py`, `_golden.py`, `golden_master/golden/*` (all), `tests/parametric_and_optimisation/test_param_accis_filter.py`, `10_test_outputs_preflight.py`, `08_test_accim_predef_model.py` (comments), `tests/parametric_and_optimisation_full_workflow/test_01_*.py`, `test_02_*.py` (comments); the documentation and tracking files above.
- Verification:
  - Radiant systems: year simulations in Seville (EnergyPlus 25.1, INT EN16798-1 category II, comfort mode 3) of six example files of EnergyPlus with and without the option: `RadLoHydrHeatCoolAuto` from 65-82 % of the occupied hours within the setpoints to 99.5-100 %; in `RadLoTempCFloHeatCool`, `RadLoTempElecTermReheat`, `RadHiTempElecTermReheat` and `VentilatedSlab`, the degree-hours below the heating setpoint from 49-479 to 0-64 K·h per zone, while the hours above the cooling setpoint come from the models (heating-only radiant systems with air loops, a slow slab, capacity); a zone of `5ZoneCoolingPanelBaseboard` from 98.9 to 99.9 %, without new severe errors. `ex_mm` with radiant-only models simulates (only the condensation warnings of the models). 7 new tests in `test_existing_hvac.py` (one simulates 3 days of January of `RadLoHydrHeatCoolAuto`: more than 2 K below the heating setpoint without the option, less than 0.1 K with it).
  - GUI: 78 tests in `test_gui.py` (new: the arguments of `ex_*`, a wrong schedule, the state of the fields, the window, the parametric task with `ex_ac`, `AddAccis` with the arguments of the form for `ex_mm` without prompts); a screenshot of the new frame.
  - EnergyPlus 26.1 (`C:\EnergyPlusV26-1-0`), against 25.2 and 26.2 with the same script (each version in its own process): the sample `TestModel` (`vrf_ac` with INT EN16798-1 and INT ASHRAE 55, comfort modes 0 and 3; `vrf_mm` with `HVACmode` 1 and 2 and `VentCtrl` 0 and 1; the custom model), the OSM office (`ex_ac`, and with the availability `'On 24/7'`, wider limits and the backup), the PTAC model (`ex_mm`), `RadLoHydrHeatCoolAuto` of each version (`ex_ac`; its run period is the design days) and the aPMV setpoints, updated with `update_idf_version`, with `AddAccis` from the GUI forms (`'auto'`) and `run_ep` (`'auto'`), a whole year in Seville: the 14 simulations of each version complete with the same numbers of warnings and severe errors (two of warmup convergence in the fully air-conditioned models with comfort mode 3, in all three versions), and the sums of all the columns of 26.1 equal those of 25.2 (relative difference 0), and those of 26.2 differ by 3e-5 at most (cooling electricity); the occupied hours within the setpoints are the same. The Python API backend gives the same CSV files as the EMS (difference 0) for three of them with each version, and a parametric study of the custom model (4 simulations, `tasks.parametric_study`) gives the same results with 26.1 and 25.2. The OSM office has 435 757 warnings in all versions (recurring, of its service water heating), and 782 253 with the options: 2-week runs with one option at a time showed that only `'On 24/7'` adds them (its outdoor air controllers, while the zones are empty; documented).
  - The stop of the custom model: the output IDF of 0.8.2 for the custom model (worktree of `v0.8.2`), without `InitASTvariables`, simulates with EnergyPlus 26.1 and stops with 26.2 ("Variable = 'N' used in expression has not been initialized"), and that of 1.0.0 simulates without it with 26.1, so the check came with EnergyPlus 26.2 (probably with NatLabRockies/EnergyPlus#11551), not with 26.1 as the entry of 2026-10-18 and the notes of 0.8.2 say; `InitASTvariables` is still needed for 26.2.
  - EMS of 0.8.2 and 1.0.0 (asked by the author): the output IDFs of the sample models with `vrf_mm` and `ex_mm` (INT EN16798-1, category 3, comfort mode 3, `HVACmode` 2) of both versions, compared object by object (scripts and results in the session folder of this work, not in the repository): 61 of the 76 programs of 0.8.2 are the same; the changes are those of the migration guide (9.3): `RunACCIS_<zone>` and `SetInputData_<zone>`, 5 calling managers instead of 29, `SetAST` reduced to `run SetAST_Master`, the custom model and category offsets in variables, `InitASTvariables`, the hour counters, the subprograms of ESP CTE, INT ISO7730 and CHN Yang, the per-zone outputs, and the sensors of the load to the setpoints of `ex_mm`; sensors and actuators of `vrf_mm` do not change. A year in Seville with EnergyPlus 25.1: 86 of the 96 common columns (`vrf_mm`) and 90 of 100 (`ex_mm`) are identical; the others are the corrected hour counters and the test outputs of `m` and `n` (0.8.2 set them to 0.31 and 17.8 in every model).
  - Tests: `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1226 passed (with the golden master, unchanged by the radiant systems: none of its models has them); `10_test_outputs_preflight.py`, run explicitly from a scratch folder: 32 passed; pyflakes on the changed files; the Sphinx build has no warning from the edited pages (one in the new docstring of `AddAccis`, `LowTemperatureRadiant:*` read as emphasis, fixed).
- Next step: the review of the author (committed and pushed to `v1.0.0` at his request); the release (`TODO.md`, P1).

### 2026-11-02
#### [done] The existing HVAC systems keep the operative temperature between the setpoints (arguments `existing_hvac_*`)
- Context: The author had seen that, with some models and their existing HVAC systems, the operative temperature did not follow the adaptive setpoints and exceeded them, and had used the VRF systems of accim instead; he asked whether the existing equipment could keep it between them (related to `ex_mm`), and then to investigate the HVAC systems themselves (capacity, cooling that stops above an outdoor temperature, which he had fixed in the VRF systems), for any IDF and HVAC system, with arguments that simulate the model as it is when they are off. He chose: the operative temperature control behind an argument enabled by default, the availability as an option with a warning, and the names `existing_hvac_operative_temperature_control` and `existing_hvac_availability_schedule` (the other two follow them; decision in `notes/decisions.md`).
- Investigation (year in Seville, EnergyPlus 25.1, timestep outputs, INT EN16798-1 category II, comfort mode 3, tolerance 0.1; percentage of the occupied time with the operative temperature between the setpoints without tolerance, per zone): (1) the existing thermostats controlled the air temperature, and the VRF systems of accim the operative temperature (`ZoneControl:Thermostat:OperativeTemperature`, `TypOperativeTempControlSch`): the sample OSM office had 53 to 77 % (86 to 93 % with operative temperature control); the sample models of DesignBuilder already had it (PTACs 100 %, beams 99.9 %; without it, 78 and 31 to 35 %); only 3 of the 619 example files of EnergyPlus have it. (2) accim only gave the setpoints to the first control of each thermostat: 287 of the 619 example files have thermostats with a single cooling, a single heating and a dual setpoint object shared by all the zones, and with `5ZoneAirCooled` the dual one, which the control type schedule selects, kept the setpoints of the model, and EnergyPlus stopped (the `AHST_Sch_*` schedules of the actuators were missing). (3) Availability: the OSM office is off from 19 to 23 h (operation schedule and night cycle) while occupied: 100 % with operative temperature control and always available (99.9 to 100 % with `ex_mm`). (4) The HVAC system itself: the VAV terminals of `5ZoneAirCooled` deliver at most 3 kW against a load of 8 kW (winter afternoons of SPACE1-1), and their reheat at the minimum flow cannot meet the heating of the summer mornings (SPACE5-1); the radiators cannot cool (27 to 32 %); the outdoor temperature limits (VRF in EnergyPlus: cooling from -6 to 43 °C, heating from -20 to 16 °C; the OSM heat pumps: compressor down to -12.2 °C and gas heaters only up to 4.44 °C) did not matter in Seville. (5) In mixed mode, the rest of the hours out of the setpoints are timesteps with the windows open (air from 23 to 5 °C in 10 minutes in the PTAC model) and the first hour after the unoccupied periods. (6) Radiant systems, ventilated slabs and cooling panels follow setpoint schedules of their own, and plant operation schemes with one seasonal scheme switch off the plant equipment.
- Changes: `hvac/existing.py`: `set_operative_temperature_thermostats` (`existing_hvac_operative_temperature_control=True`, the default with temperature setpoints): the thermostat of each occupied zone uses only a `ThermostatSetpoint:DualSetpoint` of its own (one it had, or '<zone> Dual SP', if no other thermostat uses it; otherwise a new one) with `AHST_Sch_<zone>`/`ACST_Sch_<zone>`, `Control type schedule: Always 4`, and a `ZoneControl:Thermostat:OperativeTemperature` with `TypOperativeTempControlSch` if it has none (an adaptive comfort model of EnergyPlus in it is set to None); the zones without a thermostat get their schedules with a warning; a `ZoneList` thermostat with occupied zones raises a `ValueError`; `False` runs `add_setpoint_schedules` as before. `make_available` (`existing_hvac_availability_schedule`, `None` by default, with `warn_availability`): the field 'Availability Schedule Name' of the HVAC objects that heat or cool (zone equipment, air terminals, unitary systems, fans, coils, coil systems, VRF, evaporative coolers; not exhaust fans, ERV, outdoor air units, DOAS, dehumidifiers), the operation schemes objects with one scheme, `AvailabilityManager:Scheduled` 'ACCIS Availability Manager' for the air and plant loops with availability managers, no managers for the zone equipment. `widen_outdoor_temperature_limits` (`existing_hvac_widen_outdoor_temperature_limits`, `False`, with `warn_outdoor_temperature_limits`): the fields 'Minimum/Maximum Outdoor ... Temperature' and 'Minimum/Maximum Condenser Inlet Node Temperature in ... Mode' (not defrost, crankcase heaters, heat recovery mode) widened to -20 and 80 °C within the bounds of the IDD. `add_ideal_loads_backups` (`existing_hvac_ideal_loads_backup`, `False`): '<zone> ACCIS Backup Ideal Loads', last in the cooling and heating sequences (`SequentialLoad`), own inlet and exhaust nodes (added to the NodeLists of the zone, or to new ones), no limits, no outdoor air, no humidity control; outputs in `outputs.py` (`model.ideal_loads_backups`). `warn_own_setpoints`: the radiant systems, ventilated slabs and cooling panels. New `hvac/schedules.py`: the schedules shared with the VRF systems (`add_compact_schedule`, `add_radiative_fraction_schedule`, from `vrf.py`) and the values of the schedules of a model (`schedule_values`, `is_always_on`: Constant, Compact, Year/Week/Day, without the design days). The four arguments in `build.add_accis_objects`, `AddAccis`, `add_accis_to_idf` (checked by `_check_existing_hvac_arguments`) and the four constructors of the parametric module.
- Files: `accim/sim/hvac/existing.py`, `accim/sim/hvac/schedules.py` (new), `accim/sim/hvac/vrf.py`, `accim/sim/build.py`, `accim/sim/accis.py`, `accim/sim/outputs.py`, `accim/sim/model.py`, `accim/parametric_and_optimisation/main.py`; `tests/core/test_existing_hvac.py` (new), `tests/parametric_and_optimisation/10_test_outputs_preflight.py`, `tests/core/golden_master/` (`configs.py`, `runner.py`, `README.md`, goldens of `b10`, `b11`, `s04`, new `b21`, `b22`), `tests/core/test_golden_master.py`, `tests/README.md`; `docs/source/4_detailed use.md` (4.1, new 4.1.1, arguments), `docs/source/9_migration_guide.md` (9.2, 9.3), `docs/source/parametric_and_optimisation.rst`, `docs/source/api/accim.sim.hvac.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`.
- Verification: 21 new tests (one simulates 3 days of July of the model with radiators with and without the backup); `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: all passed; the three preflight tests of the parametric module, run explicitly; the golden master changes only in the thermostats of the OSM office (`b10`, `b11`, `s04`), the VRF configurations and the models of DesignBuilder are unchanged, and `b21` (`False`) gives byte for byte the former output of `b11`. Year simulations of the four sample models with existing HVAC and `5ZoneAirCooled` with the variants (the percentages above): with the backup, 99.7 to 100 % in all of them, without new warnings of EnergyPlus, and the energy of the existing HVAC system unchanged where it meets the setpoints (PTACs, 3.45 MWh); the edge cases (a zone without a thermostat in `ex_mm`, thermostats of single heating) simulate.
- Next step: the review of the author (the defaults and the backup); the P2 items of `TODO.md` on the radiant systems and on the GUI.

### 2026-11-02
#### [done] The findings of the branch reviews and two P2 items of `TODO.md`, fixed
- Context: The author asked (2026-11-02) to continue with what could be done without his answers. The P2 items of `TODO.md` that needed no decision: the block means of `Table` with excluded zones, `keep_input` in the parametric notebooks, and the findings of the branch reviews still open in `v1.0.0` (`notes/branch-reviews.md`, 1.4, and those of the tests brought on 2026-10-31). Two more were found on the way: the messages that stopped two full-workflow scripts with their output redirected to a file, and `load_idf('auto')` with models of several EnergyPlus versions (in the item of the findings).
- Changes: `Table` (`accim/data/postprocessing/main.py`): the block means leave out the excluded zones; `rename_cols=False` works (the columns of accim always get their names; 'energy demand' and 'comfort hours' find the outputs in capitals; 'temperature' needs the renamed columns) and the figures use `rename_subplot_cols` instead of overwriting `rename_cols`; `_label_subplots` labels the subplots of every layout (one row and several columns had no titles); the preset 'temperature' takes the running mean outdoor temperature of the setpoints (`_running_mean_outputs`: `RMOT`, that of EN 16798-1, or `PMOT`, that of ASHRAE 55, from `SETPOINT_LINES` and the comfort standard and mode of each simulation); the tables read back from `gen_csv_concatenated` keep the order of the columns and the parts of the dates as text (`DATE_PART_COLUMNS`, also when it joins its parts); the docstring of `comparison_cols` says that the relative comparisons are fractions. `rename_epw_files` deletes only the originals that it copied, and the geolocation identifies accim (`NOMINATIM_USER_AGENT`), has a timeout, accepts the coordinates without an address (asked for) and falls back to `give_address` with any error of the geopy service (`_osm_address`, `_fill_from_osm_address`, which replaces the three repeated branches of `give_address*`). `morph_epws`: a list of arguments, and a `RuntimeError` after moving the EPWs back when Java fails. `make_eplaunch_options`: the first three numbers of the version. `accim.utils`: `remove_accents_in_idf` reads UTF-8, cp1252 or Latin-1 and keeps the line endings; `reduce_runtime` takes the timesteps that divide 60 (from 2); `WorkspaceArtifactCleaner` keeps the folders of the snapshot; `get_accim_args` computes the arithmetic expressions of numbers with `ast` (`_value`) instead of `eval`; the messages of `verification.py` and of `get_hourly_df_optimisation` (as those of `get_hourly_df_parametric`) in ASCII. `accim.sim`: the prompt of the output frequencies asks again after an empty answer; `load_idf('auto')` stops when besos already uses the IDD of another version (`_check_besos_idd`, which reads the version of the IDD from its first line); `apply_apmv_setpoints` only gives calling managers to its programs (`_apmv_program_names`). `select_outputs` drops the repeated outputs of each IDF, not of all of them. The notebooks: `keep_input` described correctly in the nine parametric notebooks (and the comment of its argument in 00), and the comment of `comparison_cols` in the How-to notebook of `Table`, edited identically in the sources and in the pages of the documentation.
- Files: `accim/data/postprocessing/main.py`, `accim/data/postprocessing/utils.py`, `accim/data/preprocessing.py`, `accim/data/morphing.py`, `accim/run/run.py`, `accim/utils/editing.py`, `accim/utils/workspace.py`, `accim/utils/accim_args.py`, `accim/utils/verification.py`, `accim/sim/prompts.py`, `accim/sim/accis.py`, `accim/sim/apmv.py`, `accim/parametric_and_optimisation/main.py`, the notebooks (`accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples/` (9), `Table/using_Table.ipynb`, and their pages in `docs/source/jupyter_notebooks/`); tests: `tests/core/test_printed_messages.py`, `test_apmv_calling_managers.py` and `test_load_idf_versions.py` (new), `test_table_columns.py`, `test_table_plotting.py`, `test_postprocessing_utils.py`, `test_rename_epw_files.py`, `test_preprocessing_address.py`, `test_morphing.py`, `test_run_eplaunch_options.py`, `test_utils_editing.py`, `test_utils_accim_args.py`, `test_workspace_artifact_cleaner.py`, `test_prompts.py`, `tests/parametric_and_optimisation/test_select_outputs_idfs.py` (new) and `test_reduce_runtime_messages.py`; `tests/parametric_and_optimisation_full_workflow/test_05_range_sampling_sobol_factorial.py`; `CHANGELOG.md`, `TODO.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `notes/branch-reviews.md`.
- Verification: each new test fails with the code before (checked by setting the module aside with `git stash`); `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1160 passed; the golden master is unchanged (the aPMV configurations too); the pages of the notebooks still have the cells of their sources (the comparison of `docs/prepare_parametric_notebooks.py export`); the whole workflow of the GUI with real simulations again (rename, AddAccis with the arguments of a zone, run, hours, Table and a figure, a parametric study, the aPMV setpoints), without errors.
- Next step: the release (`TODO.md`, P1); the open P2 items need the author (`sampling_full_set` with ESP CTE, the check of CHN Yang) or EnergyPlus 26.1.

### 2026-11-02
#### [done] Seven tabs in the GUI: the arguments of each zone, the aPMV setpoints, the EPWs, Table and its figures, and a parametric study
- Context: The author answered (2026-11-02) the open question on the scope and the technology of the GUI: keep tkinter and add tabs for more steps (`notes/decisions.md`).
- Changes: `accim/gui/forms.py`: the forms of the new steps, checked without tkinter: the arguments of some zones of *Add the ACCIS* (`ZONE_ARGUMENTS`, `parse_zone_arguments`: `name=value` pairs; not with PMV setpoints), the aPMV setpoints (`APMV_DEFAULTS`, `apmv_arguments`: the setpoints, tolerances and seasons, VRF systems, occupants always present and the inputs of the PMV), `rename_epws_arguments` (the cities and countries as `key = value` lines), `table_arguments` and `figure_arguments` (scatter or time plot, the colours of the columns, the width of the subplots; the time plot only for tables with dates), and `parametric_arguments` (predefined or custom model, `parse_parameter_values`: options or ranges, full set or Latin hypercube, meters, processes; `parametric_simulation_count`); `TEMP_CTRLS` and `VENT_CTRLS` are `SETPOINT_TYPES` and `VENTILATION_CONTROLS`. New `accim/gui/tasks.py`: the tasks that call accim with these arguments (the occupied zones of an IDF, the aPMV setpoints, `rename_epw_files`, `Table` and its figures with the Agg backend, and the parametric study with `ParametricSimulation`: the outputs found by a test simulation, the meters of the form, `use_default_values=True`), and the answers of the questions that the GUI knows (`RENAME_EPWS_ANSWERS`: no amendments or exclusions; `FIGURE_ANSWERS`: the rows and columns of the subplots keep their names). `accim/gui/app.py`: seven tabs; *Add the ACCIS* with the table of the zones (*Find the occupied zones*), and the tabs *aPMV setpoints*, *Rename the EPWs*, *Table and figures* and *Parametric study*; `run_task` and `execute` take the answers (`_no_prompts`). `Table.generate_fig_data` works with run period tables.
- Files: `accim/gui/forms.py`, `accim/gui/tasks.py` (new), `accim/gui/app.py`, `accim/gui/__init__.py`, `accim/data/postprocessing/main.py`, `tests/core/test_gui.py`, `tests/core/test_table_figures.py` (new), `docs/source/4_detailed use.md` (4.10), `docs/source/api/accim.gui.rst`, `README.md` (2.2.7), `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`.
- Verification: `tests/core/test_gui.py` (72 tests: the forms, the tasks, and the window: its seven tabs, the table of the zones, the aPMV tab, the answers of the renaming of the EPWs and of the figures, the Table tab with a table, the parametric tab); `tests/core/test_table_figures.py` (5 tests with real `Table`s of two simulations: the scatter and time plots with the arguments and answers of the GUI, the scatter plot of a run period table, which fails without the fix, and no time plot of a run period table). The whole workflow through the window, with its threads and real simulations (the sample model with three short run periods, the EPW of Seville): the EPW renamed with the city and the country of the form (`Spain_Sevilla_Present.epw`), the occupied zones found, 4 output IDFs with the arguments of one zone (`comfort_standard=2, category=90, comfort_mode=3`), 4 simulations, the hours (4 of 4 above 90 %), the table (4 rows; CAT and HVACmode differ), a scatter plot of the run period table (reviewed), a parametric study (`hvac_mode` 0 and 2: 2 simulations after the test simulation), and the aPMV setpoints applied to the model and simulated; no error or traceback in the log. Its first run found three problems of the figures, which the test with a fake `Table` had missed: the run period tables of `Table` (above), the colours that `scatter_plot` needs (`colorlist_y_main_axis`, IndexError) and its questions about renaming the rows and columns. The window tests retry opening the window: Tcl sometimes failed to read its own library files when the tests opened many windows (1 or 2 skipped tests per run; none in 4 runs after).
- Next step: the release (`TODO.md`, P1).

### 2026-11-02
#### [done] Descriptive names of the arguments, attributes and parameters, the same in the whole package
- Context: The author answered (2026-11-02) the review of the names of the arguments (`notes/questions.md`): option (a), the suggested names, and also in `accim.parametric_and_optimisation`, whose arguments and parameters the decision of 2026-10-30 had left with the names of 0.x ("el módulo debe ser consistente con el resto"); with the related names of `apply_apmv_setpoints` and `run_ep` (decision in `notes/decisions.md`).
- Changes: `accim.sim`: the arguments of `AddAccis`, `add_accis_to_idf`, `modify_accis` and `zone_arguments`, and those of the internal functions (`GenerationArguments`, `AccimModel(setpoint_type)`, `ems/inputs.INPUT_VARIABLES`, `ems/setast.py`, `prompts.py`...), have the new names (`comfort_standard`, `category`, `comfort_mode`, `setpoint_type`, `output_frequencies`, `keep_existing_outputs`, `make_outputs_dataframe`, `outputs_dataframe`, `vrf_availability_schedule`, `vrf_eer`, `vrf_cop`, `add_building_averages`, `debug_ems`, `verbose`, `confirm`, `ventilation_control`, `opening_factor_max_temp_diff`, `min_opening_factor`, `setpoint_tolerance_start`..., `custom_slope`...); `arguments.LEGACY_ARGUMENT_NAMES` maps those of 0.x to them (also `make_averages`, `debugging`, `eer` and `cop`). `accim.sim.apmv`: the arguments of `apply_apmv_setpoints`, `generate_df_from_args`, `set_zones_always_occupied`, `add_vrf_system`, `add_ems_debug_output` and `set_pmv_input_parameters` (`output_frequencies`, `adaptive_coefficient_cooling`, `pmv_cooling_setpoint`, `cooling_setpoint_tolerance_cooling_season`, `default_*`...; `_LEGACY_ARGUMENTS`), and `change_adaptive_coeff` takes the old columns with a warning; the global EMS variables keep their names. `run_ep`: `only_accim_idfs`, `confirm` and `processes`. The parametric module: the arguments of its classes and of `set_parameters` (`script_type`, `supply_air_temp_input_method`, `output_frequencies`, `verbose`, `bypass_add_accis`, `use_default_values`...; `_LEGACY_ARGUMENTS`), its attributes (the old ones are deprecated properties, `_LEGACY_ATTRIBUTES`), and its parameters (`params_dicts`: `comfort_standard`, `category`, `comfort_mode`, `custom_slope`, `custom_offset`, `adaptive_coefficient`, `pmv_setpoint`...), whose names of 0.x `params_dicts.resolve_parameter_name` translates in `set_parameters`, `accis_parameter`, `Parameter`, `sampling_custom` and the plans of `run_parametric_simulation`, and `rename_legacy_parameter_columns` in the results loaded by `load_outputs_parametric` and `load_outputs_optimisation` (with a `UserWarning`); `drop_invalid_param_combinations` takes the new or the old columns; `get_custom_model_arguments` and `CUSTOM_MODEL_VARIABLES` (new in 1.0.0) use the new names; `mn_filter`, `plotting`, `hourly_plotting` and `patches` follow. Fixed on the way: `Parameter.modify()` called the modifiers of all the parameters, and the error of an invalid `supply_air_temp_input_method` said "Invalid ScriptType". `accepts_legacy_kwargs` only uses the entries of a mapping whose new name is an argument of the function. Kept: the EMS variables, the tags of the names of the output IDFs, the columns of `Table`, the prompts, the `modify_*` functions of `param_accis` and the class names of the wrappers of `parameters.py`. The tests, the golden master configurations (with the names that 0.8.2 needs), the sample scripts, the sources of the example notebooks (How-to: only the arguments, since their CamelCase names are columns of `Table`; parametric: all), the documentation (`9_migration_guide.md` §9.2 with all the tables, `4_detailed use.md`, `3_quick tutorial.md`, `parametric_and_optimisation.rst`, `hourly_plotting.rst`, the README) and `CAMBIOS_CODIGO_v1.0.0.md` use the new names.
- Files: `accim/_deprecation.py`, `accim/sim/` (`accis.py`, `arguments.py`, `generation.py`, `prompts.py`, `build.py`, `model.py`, `apmv.py`, `accis_single_idf.py`, `ems/`, `hvac/`...), `accim/run/run.py`, `accim/parametric_and_optimisation/` (`main.py`, `params_dicts.py`, `parameters.py`, `funcs_for_besos/param_accis.py`, `mn_filter.py`, `plotting.py`, `hourly_plotting.py`, `patches.py`, `__init__.py`), `accim/sample_files/` (scripts and notebook sources), `tests/` (core, golden master, parametric, the new `tests/parametric_and_optimisation/test_legacy_names.py`, full workflow), `docs/source/` (the pages above and the executed notebooks), `README.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`.
- Verification: `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1115 passed (with the GUI tabs of the entry above); the 87 numbered tests of the parametric module (real simulations with EnergyPlus 9.6, given explicitly from a scratch folder) pass; the five full-workflow scripts (`tests/parametric_and_optimisation_full_workflow`) run to the end (with their output redirected to a file, two stopped at a message with `→`, which the encoding of the redirection, cp1252, does not have: that of `get_hourly_df_optimisation` in script 4, which then ran to the end in UTF-8 mode, and the last summary of script 5; noted in `TODO.md`); the golden master passes, so the output IDFs do not change; the names of 0.x of the arguments, attributes, parameters and saved results are tested (`test_deprecation.py`, `test_legacy_names.py`: 35 tests). The How-to notebooks `using_addAccis`, `full_example_IBPSA`, `research_paper_case_study`, `using_apmv_setpoints` and `using_runEp` and the 16 parametric notebooks were run again (`docs/prepare_*_notebooks.py run`) with no errors and exported; their outputs have no `DeprecationWarning` of accim.
- Next step: the GUI tabs (entry above).

### 2026-11-02
#### [done] The check of the branch `claude/admiring-cori-fe6c57` ported, and the branch deleted
- Context: The author asked (2026-11-02) for the recommended option of the question on that branch (`notes/questions.md`): 2 commits of 2026-10-19 on the old `master` that kept the `tests` package out of the wheel (already done by `setup.py` of `v1.0.0`), added a check to `packaging/release.py` and updated the release guide.
- Changes: `check_files` of `packaging/release.py` reports any top-level entry of the wheel of accim other than `accim` and its `.dist-info`; `packaging/README.md`: step 5 of §4.3 lists it, and §7 (whose only pending item was that problem) is removed; CHANGELOG (Unreleased, Fixed). The branch was saved in `llm_project_files/branch_review_reports/claude-admiring-cori-fe6c57.bundle` (git-ignored, verified), and its worktree and the branch were removed (the empty `modules` folder of its gitdir blocked `git worktree remove`).
- Files: `packaging/release.py`, `packaging/README.md`, `CHANGELOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: a wheel of `v1.0.0` built in a temporary folder has only `accim` and `accim-1.0.0.dist-info`, and `check_files` finds no problem in it; a copy with `tests/__init__.py` is reported. `git worktree list` and `git branch -a` no longer list the branch.
- Next step: none.

### 2026-11-01
#### [done] A graphical user interface (GUI) in English: `accim-gui`
- Context: The third priority task asked by the author (2026-11-01). Its item said that the author would choose the scope and the technology; he could not answer, so the first version was made with the options of the decision (`notes/decisions.md`) and the question stays open (`notes/questions.md`).
- Changes: new package `accim.gui`: `forms.py` (the choices and defaults of the forms, from the catalogue of comfort standards and the arguments of accim; `add_accis_arguments`, `run_ep_arguments` and `output_idf_count`, which checks the values and gives all the arguments, without tkinter), `app.py` (tkinter: tabs *Add the ACCIS*, *Run the simulations* and *Hours within the setpoints* with a common working folder; the fields that do not apply are disabled; the hints of the categories and comfort modes of the selected standards; a log with what accim prints; each task in a thread, one at a time, in the folder, with `input()` raising an error; the dialogs in methods that the tests replace), `__main__.py`, and the command `accim-gui` (`console_scripts` of `setup.py`). `import accim` makes `accim.gui` available. Documentation: section 4.10 of the detailed use, the landing page, the README (2.2.7), the API pages (with `autodoc_mock_imports = ['tkinter']` for builds without Tk).
- Files: `accim/gui/` (new: `__init__.py`, `__main__.py`, `forms.py`, `app.py`), `accim/__init__.py`, `setup.py`, `tests/core/test_gui.py` (new), `docs/source/4_detailed use.md`, `docs/source/index.rst`, `docs/source/conf.py`, `docs/source/api/accim.rst`, `docs/source/api/accim.gui.rst` (new), `README.md`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`.
- Verification: `tests/core/test_gui.py` (25 tests: the forms, AddAccis run with the arguments of the form of `vrf_ac` and `vrf_mm` without any prompt, and the window: its form, the fields that follow the script type and the standards, the errors shown, the log of a task and the error of a prompt, the table of the hours); the whole workflow through the window with its threads (the sample model with three short run periods: 4 output IDFs, 4 simulations with `run_ep` and its processes, and the hours table, 4 of 4 above 90 %); `python -m accim.gui` opens without errors; screenshots of the three tabs reviewed (layout).
- Next step: the answer of the author on the scope of the GUI (`notes/questions.md`).

### 2026-11-01
#### [done] `ex_mm` works with any existing HVAC system: the windows follow the loads of the thermostats
- Context: The second priority task asked by the author (2026-11-01): `ex_mm` was "UNDER DEVELOPMENT"; it found one heating and one cooling object of each zone (`hvac/resolver.py`: the zone field, the zone equipment, the air loops, the names; or `hvac_zone_map`) and read their coils (`<zone>_CoolCoil`, `<zone>_HeatCoil`, initialised by `InitExisHVACCoils`). A baseline simulation of the four sample models with existing HVAC systems (golden master inputs, `ex_mm`, HVACmode 2, Seville, timestep outputs): PTACs worked; the electric radiators stopped EnergyPlus (`BLOCK1_ZONE2_COOLCOIL` not initialised: no cooling object); the OSM office was rejected (two kinds of heating coils); with the cooled beams, the windows were open in 13 and 44 timesteps in which the thermostat had been asking for cooling. The output `Zone Air System Sensible Heating/Cooling Rate` was not usable as the state (the DOAS of the beams keeps it above 0 in every timestep, and it does not count the heat of the radiators).
- Changes: `ex_mm` reads, for each zone and window, the load to the setpoints that the thermostat of the zone asks for (`Zone Predicted Sensible Load to Setpoint Heat Transfer Rate`, 0 between the setpoints): `hvac/existing.add_load_sensors` (sensors `<zone>_LoadToSetpoint`, `<window>_LoadToSetpoint`, keyed by the zone of each target and window), and the programs `ApplyAST_<zone>` and `SetWindowOperation_<window>` of `ex_mm` start with `if <name>_LoadToSetpoint == 0` instead of the two coil conditions (`program_lines`: the shared bodies, `_HVAC_OFF_FROM_COILS` and `_HVAC_OFF_FROM_LOAD`, and the constants `..._EXISTING_HVAC`; `programs.accis_programs` chooses by script type). Removed: `scan_existing_hvac`, the coil sensors, `InitExisHVACCoils`, `ExistingHvacGroup` and `hvac/resolver.py`. `hvac_zone_map` is deprecated and has no effect (`DeprecationWarning` in `AddAccis` and `add_accis_to_idf`). The definition of done of the task said "identifies the heating and cooling equipment of each zone"; the load of the thermostat gives the same state for any equipment, without finding it (decision in `notes/decisions.md`).
- Files: `accim/sim/ems/program_lines.py`, `accim/sim/ems/programs.py`, `accim/sim/hvac/existing.py`, `accim/sim/hvac/resolver.py` (removed), `accim/sim/model.py`, `accim/sim/build.py`, `accim/sim/accis.py`, `tests/core/test_existing_hvac_mixed_mode.py` (new), `tests/core/golden_master/` (`configs.py`, `README.md` and the goldens of `b07` to `b10` and `s04`), `docs/source/4_detailed use.md` (4.1 and the arguments), `docs/source/9_migration_guide.md` (9.2, 9.3), `docs/source/api/accim.sim.hvac.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`.
- Verification: the four sample models simulate (before, two did not); the PTACs give the same CSV as before (0 of 124 columns differ); in every timestep with the windows open and a load, the load was 0 in the previous timestep (the timestep in which the HVAC system starts), in the four models; the EMS and the Python API backend give the same CSV with the radiators and the beams (10 days of July). The golden master changes only in the five configurations of `ex_mm`, and only in the sensors, the first lines of `ApplyAST_*` and `SetWindowOperation_*` and `InitExisHVACCoils` (checked object by object); all their output IDFs simulate (`b10` writes two now). The coil variants of `vrf_mm` are the same lines as before.
- Next step: the GUI in English (the last priority task).

### 2026-11-01
#### [done] The hours within the setpoints: corrected counters, their percentage and a filter of the simulations
- Context: The author asked (2026-11-01, priority task of `TODO.md`) that the hours within the setpoints (with the EMS output of the comfortable hours, or similar) be easy to measure, to filter out the simulations below a percentage. A baseline simulation of the sample model (four configurations, three weeks of Seville) showed that `Occupied Comfortable Hours_No Applicability_<zone>` exceeded `Occupied Hours_<zone>` (up to 107 % with natural ventilation): `CountHoursNoApp_<zone>` did not set it out of the setpoints, so it kept the value of the previous timestep. The two problems of `CountHours_<zone>` found earlier (no counter below the heating setpoint within the applicability limits; the setpoints of the previous timestep) were confirmed. The P2 task of `make_averages` (`b02`, `b17`) came from the same counters.
- Changes: `COUNT_HOURS` and `COUNT_HOURS_NO_APP` set all their counters in every timestep (one of the five with applicability is the timestep; the occupied comfortable and discomfortable hours add up to the occupied hours), `RunACCIS_<zone>` runs `CountHours_<zone>` after `SetASTnoTol`, and `ACSTnoTol`/`AHSTnoTol` moved from `ZONE_STATE_VARIABLES` (no program reads them before they are set now) to `ZONE_RESULT_VARIABLES`; `APPLY_AST_MIXED_MODE` sets `VentHours_<zone>` to 0 with `HVACmode` 0. New module `accim.data.postprocessing.setpoint_hours`: `hours_within_setpoints()` (CSV files, folders, or a table with one row per simulation: results of the parametric module, `Table.df`) and `filter_by_hours_within_setpoints()` (building, every zone, or a list of zones). `Table`: the block and building totals no longer add up the columns of longer outputs that contain the name of the output (the occupied counters in `Comfortable Hours_No Applicability`) or the building averages of `make_averages` (`_of_output`). Design: the percentage is computed in Python from the two existing counters (exact at any reporting frequency, and the building is the ratio of the sums of the zones), instead of a new EMS output, whose hourly averages would mix the occupied and unoccupied timesteps; in an optimisation, the sum of the occupied discomfortable hours works as a constraint (decision in `notes/decisions.md`).
- Files: `accim/sim/ems/program_lines.py`, `accim/sim/ems/programs.py`, `accim/data/postprocessing/setpoint_hours.py` (new), `accim/data/postprocessing/main.py`, `tests/core/test_hour_counters.py` (new), `tests/core/test_setpoint_hours.py` (new), `tests/core/test_table_columns.py`, `tests/core/test_zone_arguments.py`, `tests/core/test_energyplus_versions.py`, `tests/core/golden_master/golden/*` (26 files), `docs/source/4_detailed use.md` (4.7.1), `docs/source/parametric_and_optimisation.rst`, `docs/source/9_migration_guide.md` (9.3), `docs/source/api/accim.data.postprocessing.rst`, `CHANGELOG.md`, `CAMBIOS_CODIGO_v1.0.0.md`, `TODO.md`.
- Verification: the sample model simulated before and after (vrf_ac, vrf_mm with `HVACmode` 0, 1 and 2; Seville, three weeks): after, no row where the occupied comfortable and discomfortable hours differ from the occupied hours (before, up to 67 of 600), nor where the five counters with applicability do not add up to one hour, and the percentages within the setpoints went from 100-107 % to 79-98 %; no other column changed (setpoints, temperatures, energy). `b02` (`HVACmode` 0) and `b17` (EnergyPlus 26.2) with `make_averages` simulate. The tests of the counters fail with the old programs, and the test of the totals of `Table` with the old `Table`. The golden master changed only in `CountHours_*`, `CountHoursNoApp_*`, `ApplyAST_*`, `RunACCIS_*`, `InitASTvariables` and the global variables (checked object by object) and was written again. The example of the parametric documentation run end to end (one IDF of the tests, `HVACmode` 0 and 1): 99.1 % and 42.6 % of the occupied hours of the building within the setpoints, and the filter at 90 % keeps `HVACmode` 0. `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 1012 passed.
- Next step: the other priority tasks (`ex_mm`, the GUI in English); the block means of `Table` with excluded zones (P2, found here).

### 2026-11-01
#### [done] The arguments of each zone (`zone_arguments`), in one EMS program per zone
- Context: The author asked (2026-11-01) that the user can give the arguments of the ACCIS for each zone or space, that the inputs of the EMS be in one program (`SetInputData`) per zone, and a review of the names of the arguments with suggestions (in `notes/questions.md`). He chose the options: `zone_arguments` in `AddAccis` and `modify_accis`; outputs of each zone besides those of the whole model; `modify_accis` still working with the models of earlier versions, without arguments per zone. Decision in `notes/decisions.md`.
- Changes:
  - New `accim/sim/ems/inputs.py`: `INPUT_VARIABLES` (the 26 inputs of `SetInputData_<zone>`: the 12 of `SetInputData` and those of `SetVOFinputData`, `ApplyCAT`, `SetAppLimits` and `SetAST`, with the argument and default of each one), `input_lines`, `input_values`, `input_programs`, `read_inputs`, `set_inputs` (by variable name), `check_zone_arguments`, `zone_names` and `resolve_zone_arguments` (zones by name, key of the aPMV setpoints or EMS name, in any case).
  - `ems/programs.py`: `SetInputData_<zone>` and `RunACCIS_<zone>` for each zone. `RunACCIS_<zone>` runs `SetInputData_<zone>`, restores the variables that the shared programs read before setting them (`ZONE_STATE_VARIABLES`: `ACST`, `AHST`, `ACSTnoTol`, `AHSTnoTol`, `ComfTemp`, `CoolingSeason`), runs `SetAppLimits`, `ApplyCAT`, `SetComfTemp`, `CountHours_<zone>`, `SetAST`, `SetASTnoTol`, `CountHoursNoApp_<zone>`, `SetVST`, `ApplyAST_<zone>` and the programs of the windows of the zone (the order of 0.x), and stores those variables and the setpoints of the zone (`roundedACST_<zone>`...). `InitASTvariables` initialises them at each new environment (the setpoints as Null). Only `SetGeoVar<zone>`, `RunACCIS_<zone>` and `InitASTvariables` (and the windows outside the occupied zones) have calling managers. `program_lines.py`: `SetAppLimits` and `ApplyCAT` read the custom model from `CustAST_*`, `ApplyCAT` no longer sets `CATcoolOffset` and `CATheatOffset`, `SetAST` only runs `SetAST_Master`; `SetInputData` and `SetVOFinputData` removed.
  - `ems/objects.py`: global variables of the new inputs and of each zone; outputs of the setpoints of each zone (`ZONE_SETPOINT_OUTPUT_VARIABLES`).
  - `generation.py`: `IdfWriter` writes the programs `SetInputData_<zone>` of each combination (`zone_input_arguments`, with the zones of `zone_arguments`); `zone_arguments_errors`. `accis.py`: `AddAccis(zone_arguments=...)` (checked before writing any output IDF, attribute `zone_arguments`), `modify_accis(zone_arguments=...)`, `_modify_accis_of_earlier_versions` (the previous code, for the models with one `SetInputData`).
  - Consumers: `param_accis.py` (the setters set a variable in all the zones, or the lines of the models of earlier versions, `_EARLIER_VERSION_LINES`; new `get_custom_model_arguments`, used by `main.py`, whose unused `import accim` was removed), `accim/utils/accim_args.py` (`get_accim_args` per zone), `verification.py` (fallback to `SetInputData_<zone>`), the deprecated class of `accis_single_idf` (`zone_input_programs`; no lines appended to `SetAST`), the sample script `accis_for_single_idf_usage.py`.
  - Docs: `docs/source/4_detailed use.md` (section 4.2.1 and the table of arguments), the migration guide (9.3), `docs/source/parametric_and_optimisation.rst`, `CAMBIOS_CODIGO_v1.0.0.md` and the CHANGELOG.
  - `TODO.md`: three P1 tasks asked by the author (the hours within the setpoints as a measure to filter the simulations, the script type `ex_mm`, a GUI in English) and a P2 one (`make_averages` stops EnergyPlus in two cases, found here); the context of the release.
- Files: `accim/sim/ems/inputs.py` (new), `accim/sim/ems/programs.py`, `program_lines.py`, `objects.py`, `setast.py`, `accim/sim/generation.py`, `accis.py`, `accis_single_idf.py`, `accim/utils/accim_args.py`, `verification.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `main.py`, `accim/sample_files/script_usage/accis_for_single_idf_usage.py`; `tests/core/test_zone_arguments.py` (new), `test_modifyaccis_setast.py`, `test_addaccis_setast.py`, `test_generation.py`, `test_erl.py`, `test_setast_static_standards.py`, `test_utils_accim_args.py`, `test_energyplus_versions.py`, `test_energyplus_api.py`, `tests/parametric_and_optimisation/test_parametric_plan.py`, `test_predef_wrapper_baseline.py`, `tests/core/golden_master/golden/*` (26 configurations written again); the docs and tracking files above.
- Verification:
  - Simulations (EnergyPlus 25.1 and 26.2, Seville, three short run periods and the sizing periods) of up to four output IDFs of each configuration of the golden master, generated with `a4a3e164` and with this change: every output and meter common to both (8 to 217 columns) is identical in all of them, and the new outputs of each zone equal those of the whole model; the 6 simulations that EnergyPlus does not complete stop with the same error in both versions (the coil sensors of `ex_mm`, the custom model without coefficients of `b16`, and `make_averages`, now in `TODO.md`).
  - Different arguments per zone (`TestModel`, zone 2 with ASHRAE 55 and natural ventilation): the setpoints of each zone (comfort temperature, setpoints with and without tolerance, ventilation setpoint, minimum outdoor temperature) equal, hour by hour, those of a model whose two zones have its arguments; the EMS and Python API backends give identical CSV files (`test_energyplus_api.py`).
  - Golden master: only the EMS objects and the `Output:Variable` of the new outputs change (the other objects and their order do not), and the aPMV configurations not at all; written again with `--update-golden`.
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 987 passed (953 before; new `test_zone_arguments.py` with the inputs, the checks, the programs of each zone run with the Erl interpreter and the functions of accim). Numbered tests of the parametric module (EnergyPlus 9.6, from a scratch folder): 87 passed in 37 minutes.
  - pyflakes: no messages in the changed files (`main.py` keeps its 11). Sphinx (`python -m sphinx -E -b html docs/source docs/_build/html`): no warning from the changed pages and modules; `docs/source/api/accim.sim.ems.rst` regenerated with `sphinx.ext.apidoc` (only the new module).
- Next step: the answer of the author on the names of the arguments (`notes/questions.md`), then the release (`master` must be fast-forwarded again).

### 2026-10-31
#### [done] The refs of the branch reviews deleted
- Context: The three review items of the TODO (`refactor/sim-v1`, the tag `archive/feat-comfort-metrics-experiment-api` and the local tag `archive/codex-paper-simple-energy`, with the related branch `review/refactor-sim-v1-20261024`) were done (`notes/branch-reviews.md`, and the entries below): everything worth keeping is in `v1.0.0` or with the files of the paper. They only waited for the author to confirm the deletion of the refs, which the author did.
- Changes: deleted, locally and on `origin`, the branches `refactor/sim-v1` (`ef1ec593`) and `review/refactor-sim-v1-20261024` (`6e090d59`) and the annotated tag `archive/feat-comfort-metrics-experiment-api` (tag `ef50329a`, commit `32c8942a`); and, locally, the annotated tag `archive/codex-paper-simple-energy` (tag `0b3877b6`, commit `aa1ce90b`; it was never pushed). Before, neither branch had a pull request or a commit that `origin` did not have; their commits were saved in a git bundle (1.6 MB, `git bundle verify` passed, `master` as its prerequisite) and the agent reports of the two branches (`docs/refactor-sim-v1-review.md`, `INFORME_REVISION_2026-07-19.md`, `PLAN_IMPLEMENTACION_2026-07-19.md`) as files, in `llm_project_files/branch_review_reports/` (git-ignored, on the computer of the author). The three items left `TODO.md`; `notes/branch-reviews.md` and `notes/decisions.md` record the deletion.
- Files: `TODO.md`, `notes/branch-reviews.md`, `notes/decisions.md`, `notes/work-log.md`.
- Verification: `git ls-remote origin` lists only the branches `master` and `v1.0.0`, and no `archive/` tag; locally, `git branch -a` and `git tag -l 'archive/*'` list none of the four refs.
- Next step: none.

#### [done] The last two recommendations: Pareto status with constraints, identity of the checkpoints, comfort objectives
- Context: The author chose the recommendations of `notes/questions.md` for the integrity block of `review/refactor-sim-v1-20261024` and for a comfort objective independent of the control (decision records in `notes/decisions.md`; no question is open now).
- Changes:
  - New `accim/parametric_and_optimisation/_pareto.py` (adapted from that branch): `non_dominated_mask` compares the evaluations as the `ParetoDominance` of platypus (a smaller total violation of the constraints dominates a larger one; the objectives decide between equal violations), and the evaluations without finite values are never non-dominated and dominate none. `_annotate_pareto_status` uses it (by position, so repeated index labels work; with a warning if the columns of the constraints are missing), and so does the cleanup of the workers with `keep_sim_files='non-dominated'` (`patches._patched_eval_func`), which keeps the folders of the evaluations without finite values.
  - Checkpoints: `_build_parametric_task_signature(content=...)` gets the SHA-256 of the IDF of each task (its objects, without comments or spaces: `_content_digest(idf=True)`) and of its EPW, and the names of the outputs, computed once for each file in `_iter_parametric_task_blueprints`; a resumed run says how many tasks of the checkpoint it does not reuse. The preflight report counts the repeated rows of the plan as before.
  - Comfort objectives: `objectives.hours_outside_comfort` (hourly values: the sum of 1 - value over the values from 0 to 1) and `fraction_outside_comfort` (hourly or timestep values: their mean), which check that the values are a comfort status (-1 to 1) and their frequency. The overview page of the parametric module shows how to add the status variable (`set_output_variables_to_idf(..., validate=False)`: `select_outputs` only finds the variables that the model requests) and read it.
  - Docs: the overview page of the parametric module (constraints, long runs, comfort objectives), the migration guide (9.3), `CAMBIOS_CODIGO_v1.0.0.md` (2, 10) and the CHANGELOG.
- Files: `accim/parametric_and_optimisation/_pareto.py` (new), `main.py`, `patches.py`, `objectives.py`; `tests/parametric_and_optimisation/test_constraint_pareto.py` and `test_parametric_checkpoint_identity.py` (new), `test_objectives.py`, `test_parametric_batch_checkpoint.py`; `docs/source/parametric_and_optimisation.rst`, `docs/source/9_migration_guide.md`; `CAMBIOS_CODIGO_v1.0.0.md`, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`, `notes/questions.md`, `notes/branch-reviews.md`, `notes/work-log.md`.
- Verification:
  - New tests: `test_constraint_pareto.py` (21: the Pareto status equals the front of the `ParetoDominance` of platypus for 9 problems with the bounds `<=`, `>=`, `==`, `<`, `!=` and none; groups with repeated labels; values that are not finite; missing columns of constraints; and the cleanup of the workers), `test_parametric_checkpoint_identity.py` (5) and 8 more in `test_objectives.py`, one of them a simulation of 7 days with EnergyPlus 25.1. With the code before, the tests of the constraints and of the content fail.
  - The comfort status of an output IDF of `AddAccis` (`vrf_ac`, the sample `TestModel`, 15 days of May in Seville, EnergyPlus 25.1), read as besos reads it: frequencies `TimeStep` and `Hourly`, keys of the `People` objects, 6 timesteps per hour, statuses -1, 0 and 1, and hourly means with no hour that mixes -1 with the others. `hours_outside_comfort` of the hourly values equals the timesteps with 0 divided by 6 for both zones and both models (47.833 h, for instance), and `fraction_outside_comfort` gives the same with both frequencies. End to end with `ParametricSimulation` (the sample model of the parametric notebooks, custom model, `CustAST_m` 0.2 and 0.4): one reader for each `People` object, and 8.3 and 80.5 hours outside CEN 15251 II on the first floor.
  - `python -m pytest tests/parametric_and_optimisation -q -p no:cacheprovider`: 457 passed (423 before); with `tests/core`, 953 passed (919 before). Numbered tests `03` and `04` (parametric runs and optimisations, EnergyPlus 9.6): 12 passed (15 min). The full workflow `test_04_optimisation.py` (`keep_sim_files` 'all', 'non-dominated' and 'none', with the Pareto plots and the analyses) runs to the end (11 min).
  - pyflakes: no new messages (`main.py` has the same 11 as before).
- Next step: the author confirms the deletion of the refs (`refactor/sim-v1`, `review/refactor-sim-v1-20261024`, the tag `archive/feat-comfort-metrics-experiment-api` and the local tag `archive/codex-paper-simple-energy`).

#### [done] Answers of the author on the branch reviews: everything to `v1.0.0` (PRs 2 to 4), orphan ideal loads removed, CS6 kept until checked
- Context: The author answered the open questions of `notes/questions.md`: (1) the fixes and tests of the branch reviews go to `v1.0.0` before the release (option (a)); (4) the setpoints of comfort standard 6 with `ComfMod` 2 are kept for now, with a later check; (5) `add_vrf_objects` removes the ideal loads systems of the model. For (2), the integrity block of `review/refactor-sim-v1-20261024`, and (3), a comfort objective independent of the control, the author asked for a recommendation. Decision records in `notes/decisions.md`.
- Changes:
  - Ideal loads (5): `hvac/vrf.add_vrf_objects` removes the `ZoneHVAC:IdealLoadsAirSystem` objects of the model (`AddAccis`, `add_accis_to_idf` and so the parametric module, `apmv.add_vrf_system`); `set_ideal_loads_availability_on` was removed (new in 1.0.0, without an alias). Detailed use, the migration guide (9.3), the docstring of `apmv.add_vrf_system` and `CAMBIOS_CODIGO_v1.0.0.md` say so. New `tests/core/test_vrf_ideal_loads.py` (the existing HVAC systems keep them).
  - PR 2: `objectives.checked_sum_results()` (from the comfort-metrics tag), with `tests/parametric_and_optimisation/test_objectives.py`, and mentioned in `docs/source/parametric_and_optimisation.rst`; `openpyxl>=3.1.5` in `install_requires`.
  - PR 3, by two subagents in parallel: the tests of sim-v1 adapted to `tests/core` (107 tests: `test_table_pivot`, `test_table_characterization` with its goldens in `tests/core/golden/table`, `test_table_methods`, `test_table_plotting`, `test_postprocessing_utils`, `test_utils_editing`, `test_utils_idf_hierarchy`, `test_utils_accim_args`, `test_prompts`, `test_preprocessing_address`, `test_run_eplaunch_options`, and more cases in `test_workspace_artifact_cleaner` and `test_morphing`). They found 11 bugs, all fixed with a test: `Table.wrangled_table(reshaping='pivot')` (rewritten: one row per combination of the other variables that change, as `'unstack'`), the answer of its prompt ignored, the column `UNNAMED: 0` of `gen_csv_concatenated`, the subplot titles of `time_plot`, the order of `occupied_zone_list` and `block_list` (sets); in `accim.utils`, `get_accim_args` with air-conditioned models, `get_idf_hierarchy` and `get_spaces_from_spacelist` before EnergyPlus 9.6, `get_available_fields(source='idf')`, `amend_idf_version_from_dsb` (bytes) and `WorkspaceArtifactCleaner(remove_empty_dirs=True)` (it removed the empty folders of `.git`). The How-to page of `Table` was run again (the pivot, now by city) and its source says `CAT` instead of Category. The findings left open are in the TODO item of the findings.
  - PR 4: the golden master of the output IDFs: `tests/core/test_golden_master.py` and `tests/core/golden_master/` (`configs.py`, the 29 configurations with the names of 1.0.0; `runner.py`, which runs each one in its own process and compares results, also with accim 0.x (`--legacy`); `README.md`; the input models, 116 KB, and the goldens, 397 KB, compressed with xz); a shared harness for golden files (`tests/core/_golden.py`, `tests/core/conftest.py`: `--update-golden` or `ACCIM_UPDATE_GOLDEN=1`, and a missing golden is a failure); `tools/compare_backends.py` (the EMS and API backends on one model) with `tools/README.md`. `tests/README.md`, `CAMBIOS_CODIGO_v1.0.0.md` (11, 12) and the migration guide (9.3) mention them.
  - CS6 (4): decision record, and a TODO item with what makes the setpoints doubtful: with `ComfMod` 2, the heating setpoint uses the formula of the cooling one, so within the applicability limits both are equal (30.4 °C for a PMOT of 15 °C with `CAT` 80; with `ComfMod` 3, the heating setpoint is 19.7 °C).
  - (2) and (3): recommendations in `notes/questions.md`: adapt only the Pareto status with constraints and the identity of the parametric checkpoints (content of the IDF and EPW); and a comfort objective from the adaptive comfort status that EnergyPlus already computes in the models of accim (`ThermalComfort.cc`: 1, 0 or -1 when unoccupied), not the EMS module of the tag.
  - Found on the way: with `energyplus_version='auto'`, besos reads the models with the IDD that eppy already has in the Python session (it only warns), so a model of another version loses objects (the `People:Instance` of 26.2 after a model of 25.1): added to the TODO item of the findings.
- Files: `accim/sim/hvac/vrf.py`, `accim/sim/apmv.py`, `accim/parametric_and_optimisation/objectives.py`, `accim/data/postprocessing/main.py`, `accim/data/postprocessing/utils.py`, `accim/utils/accim_args.py`, `editing.py`, `people.py`, `workspace.py`, `setup.py`; `tests/core/` (`_golden.py`, `conftest.py`, `golden/`, `golden_master/`, `test_golden_master.py`, `test_vrf_ideal_loads.py` and the tests of PR 3), `tests/parametric_and_optimisation/test_objectives.py`, `tests/README.md`; `tools/`; `docs/source/4_detailed use.md`, `9_migration_guide.md`, `parametric_and_optimisation.rst`, `docs/source/jupyter_notebooks/Table/using_Table.ipynb` and its source; `CAMBIOS_CODIGO_v1.0.0.md`, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`, `notes/questions.md`, `notes/branch-reviews.md`, `notes/work-log.md`.
- Verification:
  - Ideal loads: the sample `TestModel` (V2510), Seville, whole year, EnergyPlus 25.1: `AddAccis` (`vrf_ac`, EN 16798-1 CAT 3, `ComfMod` 3) goes from 4 to 2 severe errors (the 2 of warmup convergence remain) and the aPMV setpoints from 2 to 0; the hourly CSV files are identical (8760 rows, 90 and 41 columns), the IDFs only lose the two objects, and the `.err` files only those messages.
  - Golden master: its goldens are the outputs checked against 0.8.2 on 2026-10-30, except the removed ideal loads systems (17 configurations; the other 12 are identical, and the other objects keep their order); the configurations, translated back to the names of 0.8.2, are those used then. The test passes with random hash seeds (70-85 s). With a temporary worktree of `master` (0.8.2) and `--legacy`, 28 of the 29 configurations run (s04 stops with a `NameError` of 0.8.2) and differ only in the corrections of the migration guide and the ideal loads systems; the worktree was removed. `tools/compare_backends.py`: 4 days of an output IDF, 89 columns identical.
  - The parametric module reads, with `get_accim_args`, the same zero coefficients of the custom model with `vrf_ac` as the defaults it used before. The order test of `Table` passes with three hash seeds.
  - `python -m pytest tests/core tests/parametric_and_optimisation -q -p no:cacheprovider`: 919 passed (762 before, and 157 new tests), in 6 minutes. Numbered parametric tests (EnergyPlus 9.6): 87 passed (28 min). The How-to notebook of `Table`: run without problems (108 s); its page only changes in the pivot cells and the corrected text.
  - pyflakes on the 32 new and changed Python files: no new messages (the two of `accim/data/postprocessing/main.py`, unused local variables, were already there).
- Next step: the author: confirm the deletion of `refactor/sim-v1` (locally and on `origin`), and answer (2) and (3).

#### [done] The air-conditioned parametric notebooks close the windows of the sample model (option (a))
- Context: The review of the notebook texts found that WF1 and WF4 (`ScriptType="vrf_ac"`, `HVACmode` 0) and 03, WF3 and WF5 (aPMV setpoints) simulated "fully air-conditioned" buildings with the windows open all year: the two `ZoneVentilation:WindandStackOpenArea` objects of the sample model have the schedule `Always On`, and accim only controls them with the mixed-mode script types (also with 0.8.2). The author chose option (a) of `notes/questions.md` (decision record in `notes/decisions.md`).
- Changes: WF1 and WF4 add the VRF system with `ScriptType="vrf_mm"`, and `modify_HVACmode(building, 0)` keeps the windows closed (with `HVACmode` 0, `SetWindowOperation_<window>` sets their opening factor to 0); 03, WF3 and WF5 set the `Opening_Area_Fraction_Schedule_Name` of the ventilation objects to the `Always Off Discrete` schedule of the model (a constant 0). The markdown of the five explains it; in WF1, WF3, WF4 and WF5 the design days add "about 2 %", not 3 %, to the HVAC electricity. accim does not change: Detailed use and the overview page of the parametric module now say that `vrf_ac` and `ex_ac` keep the natural ventilation of the model, and how to close it. `docs/README.md` (§7.3): each run of the notebooks needs a new working folder (`run` does not delete the results of an earlier run, and WF1 and WF4 print the size of their result folders).
- Files: the notebooks `03`, `wf1`, `wf3`, `wf4` and `wf5` (sources) and their pages; `docs/source/4_detailed use.md`, `docs/source/parametric_and_optimisation.rst`, `docs/README.md`; `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: the five notebooks run without errors in a new working folder (`D:\runs_param_v100_closed`) and were exported. The results, windows open -> closed, in kWh/m2: 03, heating 52.0-70.6 -> 3.0-12.6 and cooling 53.4-128.8 -> 36.3-80.4; WF3, HVAC electricity 171.2-228.5 -> 66.7-87.3 (heating 6.4-11.3); WF5, 151.5-236.7 -> 59.4-98.9; WF4, Seville 86.7-269.6 -> 63.1-132.9 and Sydney 80.3-183.9 -> 36.9-110.2 (heating 0-0.7); WF1 (a new random sample), Seville 95.3-231.1 -> 55.6-123.7 and Sydney 68.5-179.1 -> 36.5-99.9, with heating 0-0.4 (zero in 25 of the 40 runs), as WF2 in air conditioning. The backups of the models of WF1 and WF4 have the schedules `Vent_Sch_<zone>` and the window programs with `HVACmode` 0; those of 03, WF3 and WF5, `Always Off Discrete` in both ventilation objects. A subagent checked the texts against the new outputs, and two of their claims by simulation: the design days (+1.25-2.69 % in the four notebooks, so "about 2 %"), and the overheating with the original inputs of the People objects (annual mean operative temperature 38.1-38.6 °C, so "about 38 °C" holds). 03, WF3, WF4 and WF5 give the same results in the new folder as in the reviewed run, and their pages print the sizes of their own folders (WF4, 1.3 MB and 68.6 MB of hourly results; before, 31.3 and 94.0 MB with the files of the morning). WF1 drew a new random sample, and its texts were checked again against the final run: one statement changed (the intercept `n` tends to be higher in the evaluations that are too warm; there is no too-cool run in Sydney now). `export` wrote the five pages, without errors or personal paths.
- Next step: none. Found on the way (TODO, P2): nine notebooks describe `keep_input` wrongly.

#### [done] Parametric example notebooks run again with accim 1.0.0, and their texts checked
- Context: TODO P1: the pages of the 16 parametric notebooks (`00` to `10`, `wf1` to `wf5`) had been computed with 0.8.2, and their results change in 1.0.0 (the ventilation of the sample model, controlled in mixed mode; the post-processing of the day).
- Changes: the 16 notebooks were run with `docs/prepare_parametric_notebooks.py run --run-dir D:\runs_param_v100` (all without errors; EnergyPlus 25.2) and exported. A subagent compared every page with the previous one (the comparison script of `docs/README.md` §7.4) and checked every statement of their markdown against the new outputs; it edited 7 cells of 5 notebooks (the same edit in the source and in the executed copy, then exported again): WF2 no longer says that mixed mode needs AirflowNetwork (accim controls the `ZoneVentilation` objects of the sample model, closed in air conditioning; mixed mode uses about 3 % (Seville) and 4 % (Sydney) less HVAC electricity, up to 10 % and 14 % with EN 16798-1 category III adaptive), the design days add about 2 % (checked with 32 extra simulations), heating is small and the alternatives differ mainly in cooling; WF3, the aPMV kept within its setpoints for more hours with s = 0.7 (wrong also in 0.8.2); WF4 and WF5, the label of the MCDM axis; 09, the plots check whether the table is normalised; `docs/source/parametric_and_optimisation.rst`, only WF4 and WF5 fix a seed. Tutorial 09 labels its 8,760 hourly values from `start_date="2023-01-01 01"` (it gave `2024-01-01 01`, a leap year, so its monthly tables had a 29 February), run and exported again.
- Files: the notebooks `09`, `wf2`, `wf3`, `wf4` and `wf5` of `accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples/`; the 16 pages of `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/`; `docs/source/parametric_and_optimisation.rst`; `TODO.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification: `run` reported no errors in the 16 notebooks, and `export` wrote the 16 pages; the source notebooks change only in the edited lines; the outputs of WF2 were checked against the sample model (its two `ZoneVentilation` objects had `Always On`, so in 0.8.2 the windows were open all year, even in air conditioning: heating 2.6e10 J and HVAC 1.66e11 J in the first rows, now about 1e8 J and 6.3e10 J). Run times not recorded: the notebooks ran while other simulations loaded the computer.
- Next step: WF1 and WF4 (`vrf_ac`) and 03, WF3 and WF5 (aPMV) still heat and cool with the windows of the sample model open all year (also in 0.8.2): a new P1 item in `TODO.md`, blocked on the author (`notes/questions.md`).

#### [done] Reviews of `refactor/sim-v1` and of the archived tags, and the five small fixes of its PR 1
- Context: TODO P2 (three items): review the branch `refactor/sim-v1` and the tags `archive/feat-comfort-metrics-experiment-api` and `archive/codex-paper-simple-energy` (local) against `v1.0.0`, marking each change as port, adapt or drop. Done by a subagent with read-only git.
- Changes: new note `notes/branch-reviews.md` (linked from `Home.md` and `notes/README.md`): `refactor/sim-v1`, 20 items (6 port, 5 adapt, 9 drop; do not merge, `v1.0.0` supersedes it); the comfort-metrics tag, 9 items (2 port, 1 adapt, 6 drop; `compute_hourly_indicators` covers all its metrics but PMV); the Codex tag, 9 items (nothing for the repository; the useful files are already with the paper). The five fixes of its PR 1 were brought into `v1.0.0`, with tests ported from `refactor/sim-v1` and `review/refactor-sim-v1-20261024`: `morph_epws()` (NameError when the first EPW gave no scenario), `WorkspaceArtifactCleaner` (an empty snapshot taken as none), `Table` without `idf_path` (clear `ValueError`), `set_problem()` without output readers (`sim_outputs = None`), and `script_usage/using_Table.py`, which was the script of the notebook of 0.7.3 and no longer worked (no `idf_path`, `Category`, `scatter_plot_adap_vs_stat()`), regenerated from the current How-to notebook with `jupyter nbconvert --to script`. The decisions that need the author (target branch of the other PRs, the integrity block of `review/refactor-sim-v1-20261024`, a comfort objective independent of the control, the setpoints of comfort standard 6 with `ComfMod` 2, the orphan ideal loads systems with VRF) are in `notes/questions.md`; the findings still open, in a new TODO item.
- Files: `notes/branch-reviews.md` (new), `notes/questions.md`, `notes/README.md`, `Home.md`, `accim/data/morphing.py`, `accim/utils/workspace.py`, `accim/data/postprocessing/main.py`, `accim/parametric_and_optimisation/main.py`, `accim/sample_files/script_usage/using_Table.py`, tests `tests/core/test_morphing.py`, `test_workspace_artifact_cleaner.py` (new), `test_table_columns.py`, `tests/parametric_and_optimisation/test_set_problem_without_outputs.py` (new), `CHANGELOG.md`, `TODO.md`.
- Verification: the new tests, 27 passed (`test_morphing.py`, `test_workspace_artifact_cleaner.py`, `test_table_columns.py` and `test_set_problem_without_outputs.py`); with the code before the fixes, 2 of the 4 cases of `morph_epws`, 2 of the cleaner, the one of `Table` and the first of `set_problem()` fail. The wiki links of the note resolve.
- Next step: the decisions of the author (`notes/questions.md`), then the other PRs of the note and the deletion of the refs.

#### [done] Schema-heterogeneity tests of the groups of `split_by`, and the 3 problems they found
- Context: TODO P2: tests for the groups of `split_by` with `drop_all_empty_output_columns=True` (each group keeps the outputs of its own models). Written by a subagent with two fake IDFs (2 and 3 zones, one with a gas meter) simulated with two EPWs; it found 3 problems, also in 0.8.2, fixed without changing the usage.
- Changes: `_aggregate_hourly_dataframe()` groups with `dropna=False` (the simulations without category were left out of the daily, monthly and run-period tables) and leaves empty the sums without any value (the outputs that a simulation does not report were 0.0, so the groups kept them); `normalize_outputs()` normalises the groups stored by `split_by` with their table (`_energy_normalisation_plan()` computes every divisor before converting anything, so a missing floor area leaves the table and its groups unchanged), and loading another hourly table clears the groups of the replaced one.
- Files: `accim/parametric_and_optimisation/main.py`, `analysis.py`; new test `tests/parametric_and_optimisation/test_split_by_schemas.py`; `CHANGELOG.md`, `docs/source/9_migration_guide.md`, `TODO.md`.
- Verification: `test_split_by_schemas.py`, 52 passed (25 fail with the code before the fixes); the aggregation of tables with every value present gives the same values and dtypes as before (compared in memory); `pytest tests/core tests/parametric_and_optimisation`: 757 passed, and 762 after the fixes of the branch review. With EnergyPlus 9.6, after these fixes: the numbered tests that aggregate or normalise (05, 09 and 10), 38 passed; the 5 full-workflow scripts run to the end again (exit 5).
- Next step: none.

#### [done] Regression tests of the post-processing of the parametric module, and the 11 problems they found
- Context: TODO P1 (three items): regression tests for the floor areas of several IDFs in `normalize_outputs()`, the normalised units across the aggregation frequencies, and the diagnostics when the simulation CSV files were removed by the storage options. Written by a subagent with fakes (no EnergyPlus), which found 11 problems, all also in 0.8.2; then fixed, without changing the usage of the module.
- Changes:
  - Floor areas: `analysis._floor_areas_of_rows()` (used by `normalize_outputs()`, `run_robustness_analysis()` and, through `PlottingMixin._per_m2_divisors()`, by the plots) raises a `ValueError` when an IDF has no area or a table without `idf` column has several, instead of dividing by 1 m2 or by the first area; it matches labels and keys without folder, extension or backup affixes, and `_strip_idf_extension()` removes `.IDF` in any case. `HourlyPlottingMixin._hp_floor_area()` too (it left those values out of the plot).
  - Units: only the columns in J (and the meters and objectives without unit) are normalised, in `normalize_outputs()` and in the plots (`_is_energy_like_column()`, which also took the setpoint temperatures of accim as energy); the aggregated tables inherit the normalisation state of the hourly table (they were divided twice), and the optimisation methods build the hourly table in J.
  - Calendar: hour-ending labels are grouped into their own day and month (`_interval_reference_times()`), and the hourly tables without `start_date` are labelled in a leap year only for 8784 values (`_AutoYearStartDate`); decision record in `notes/decisions.md`.
  - Diagnostics: the hourly methods raise a `ValueError` with the missing files and the storage options when no simulation has its file, and warn naming the simulations left out when only some have it; `get_hourly_df_columns()` lists the files it checked; the detection of hourly columns no longer fails on missing values with pandas 3; the expansion keeps a datetime column when some rows are empty.
- Files: `accim/parametric_and_optimisation/analysis.py`, `main.py`, `utils.py`, `plotting.py`, `hourly_plotting.py`; new tests `tests/parametric_and_optimisation/test_normalisation_multi_idf.py`, `test_normalised_units_aggregation.py`, `test_missing_csv_diagnostics.py` and `test_plot_floor_areas.py`; `CHANGELOG.md`, `docs/source/9_migration_guide.md`, `TODO.md`, `notes/decisions.md`.
- Verification: the four new files, 102 passed (86 + 16); each of the 11 problems was first pinned with a strict `xfail` and checked with `--runxfail`, and the subagent checked that the tests fail when the per-IDF divisor, the unit label, the aggregation function or the messages are broken on purpose. With EnergyPlus 9.6, after all the changes of the day: the numbered tests, 87 passed (1 h 30 min, under load); the 5 full-workflow scripts run to the end (exit 5). `pytest tests/core tests/parametric_and_optimisation`: 695 passed.
- Next step: none.

#### [done] Optimisation algorithms of `run_optimisation()`
- Context: TODO P2: PAES and ParticleSwarm could never run, and several algorithms failed with the defaults of `run_optimisation()`. Checking each algorithm of platypus 1.4.1 on small problems (real and categorical parameters, populations of 2 to 5, one step at a time) found more than the TODO said: platypus takes the size of the generations of OMOPSO and SMPSO from `swarm_size` and of CMAES, GeneticAlgorithm and EvolutionaryStrategy from `offspring_size` (100 by default), and ignores `population_size` for the first three (`Algorithm` swallows unknown keyword arguments), so these optimisations ran 100 simulations per generation; EvolutionaryStrategy, like PAES, takes one parent, and besos gives every algorithm a two-parent crossover; OMOPSO fails with categorical parameters at its first iteration; NSGAIII only minimises and takes its population from `divisions_outer`. The smoke test of the 16 algorithms hid these failures, because with `evaluations=2` most algorithms stopped after the initial population.
- Changes: `_check_optimisation_algorithm()` raises clear errors before anything is written (`ParticleSwarm`, with the advice to use OMOPSO or SMPSO; unknown names; `epsilons` of EpsMOEA, OMOPSO and EpsNSGAII; `divisions_outer` and maximised objectives with NSGAIII; SPEA2 with a population below k + 2; categorical parameters with OMOPSO, SMPSO and CMAES; single-objective algorithms with several objectives). The dispatch of the 16 `if` branches is one call: `population_size` is also passed as `swarm_size` or `offspring_size`, PAES gets no `population_size`, PAES and EvolutionaryStrategy get the mutation of besos as their variator, and `algorithm_options` overrides all of them. The docstring of `run_optimisation()` documents the requirements and the meaning of `population_size` for each algorithm. Decision record in `notes/decisions.md`.
- Files: `accim/parametric_and_optimisation/main.py`, `tests/parametric_and_optimisation/test_optimisation_algorithms.py` (new), `tests/parametric_and_optimisation/04_test_optimization.py`, `tests/parametric_and_optimisation/README.md`, `docs/source/9_migration_guide.md`, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`.
- Verification:
  - `test_optimisation_algorithms.py`: 35 passed (the checks, and the options that each algorithm gets, with a fake optimizer).
  - `04_test_optimization.py` with EnergyPlus 9.6: each of the 15 algorithms runs with the settings it needs and `evaluations=5`, so that it iterates (OMOPSO, SMPSO, CMAES and IBEA with the ranges of the custom model), and ParticleSwarm stops with the error; 6 passed. Before the fix of EvolutionaryStrategy, it was the only one that failed (`unexpected number of offspring, expected 2, received 1`). IBEA failed once, randomly, with the three categories of `CAT` and a population of 2 ("objective with empty range": platypus normalises the objectives by their range, so it stops when all the solutions of a generation have the same objectives); documented in the docstring, and the test gives it numeric ranges (it then ran twice without errors).
- Next step: the author confirms the decision (it changes the results of 5 algorithms).

#### [done] Baseline of `AccimPredefModelsParamSim`
- Context: TODO P2: the wrapper set the custom comfort model (`ComfStand` 99, `CAT` 80, `ComfMod` 3) without its coefficients (all 0), so its heating setpoint (0.1 °C) was above the cooling one (-0.1 °C), and EnergyPlus stopped in the test simulations of the outputs and in the plans without `ComfStand`. As in 0.8.2.
- Changes: the wrapper applies the default coefficients that `ParametricSimulation(parameters_type='accim custom model')` gives the coefficients not set by the plan (those of ASHRAE 55 with 80 % acceptability), from one constant (`_CUSTOM_MODEL_DEFAULTS`) used by both. The plans with another `ComfStand` do not change (only `ComfStand` 99 uses the coefficients). The full-workflow script 02 validates its meters against the `.rdd`/`.mdd` of a test simulation of the baseline instead of skipping the validation (the default discovery reads the outputs that the model reports, and with `output_type='simplified'` it does not report these meters yet).
- Files: `accim/parametric_and_optimisation/main.py`, `tests/parametric_and_optimisation/test_predef_wrapper_baseline.py` (new), `tests/parametric_and_optimisation/08_test_accim_predef_model.py`, `tests/parametric_and_optimisation_full_workflow/test_02_parametric_wrapper_and_bypass.py`, `CAMBIOS_CODIGO_v1.0.0.md`, `docs/source/9_migration_guide.md`, `CHANGELOG.md`, `TODO.md`.
- Verification: `test_predef_wrapper_baseline.py` (the setpoints of the baseline, run with the Erl interpreter): 2 passed, and they fail with the coefficients of 0.x; the new numbered test (meters validated with a test simulation of the baseline, and a plan without `ComfStand`) passes with EnergyPlus 9.6, and with the baseline of 0.x EnergyPlus stops ("Effective heating set-point higher than effective cooling set-point"); the full-workflow scripts 01 and 02 run to the end.
- Next step: none.

#### [done] ESP CTE and INT ISO7730 in the parametric module, and the rules of the plan filter
- Context: TODO P1: the subprograms `SetAST_CS0_0` and `SetAST_CS22_0` only set the setpoints with `ComfMod` 0, and the models of the parametric module keep the `ComfMod` of their baseline (3), so their plans with `ComfStand` 0 or 22 stopped EnergyPlus; and `drop_invalid_param_combinations()` skipped all the remaining rules of a row at the first missing column (`except KeyError: continue`). As in 0.8.2.
- Changes: `ems/setast.py` writes the lines of the standards whose setpoints do not depend on the comfort mode (only key `(ComfStand, None)` in `SETPOINT_LINES`: 0 and 22; 13 and 14 use that key as a fallback and keep their branches) without the branches of `ComfMod` (`depends_on_comfort_mode()`); `subprograms()` takes the standards to write. `modify_accis()` rewrites these two subprograms in the models of earlier versions (`bypass_addAccis=True`). The plan filter checks each rule when the plan has its columns (`pass`). Decision record in `notes/decisions.md`; a new P2 item in `TODO.md` for the rows of `ComfStand` 0 that the filter still drops when the plan has `CAT` or `ComfMod` (design of 0.x, for the author).
- Files: `accim/sim/ems/setast.py`, `accim/sim/accis.py`, `accim/parametric_and_optimisation/funcs_for_besos/param_accis.py`, `tests/core/test_setast_static_standards.py` (new), `tests/core/test_modifyaccis_setast.py`, `tests/parametric_and_optimisation/test_param_accis_filter.py` (new), `tests/parametric_and_optimisation/08_test_accim_predef_model.py`, the comments of the full-workflow scripts 01 and 02, `CAMBIOS_CODIGO_v1.0.0.md`, `docs/source/9_migration_guide.md`, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`.
- Verification:
  - `test_setast_static_standards.py`: 34 passed (the setpoints of ESP CTE and INT ISO7730 in every comfort mode, with the Erl interpreter and no initialised variables, as in the first run of EnergyPlus); with the subprograms of 0.x, the run stops with the error of EnergyPlus ("Variable = 'ACST' used in expression has not been initialized!" in `SetASTnoTol`). `test_modifyaccis_setast.py`: 7 passed; `test_param_accis_filter.py`: 3 passed (the first fails with `continue`).
  - EnergyPlus 9.6: the new numbered test (`AccimPredefModelsParamSim`, `ComfStand` 0 and 22 with the baseline `ComfMod` 3) passes; with the subprograms of 0.x, EnergyPlus stops with the error above.
  - Golden master: the 426 output IDFs with ACCIS differ only in `SetAST_CS0_0` and `SetAST_CS22_0` (the 2 aPMV ones are identical); `out_new` replaced.
  - `pytest tests/core tests/parametric_and_optimisation`: 556 passed (before the two entries above).
- Next step: none.

#### [done] Guide to the code changes of accim 1.0.0
- Context: The author asked for a Markdown document to understand how the code changed in 1.0.0.
- Changes: New `CAMBIOS_CODIGO_v1.0.0.md` (in Spanish, for the maintainer, as `docs/README.md` and `packaging/README.md`), at the root of the repository and linked from `Home.md`: what does not change; the map of the modules of 0.8.2 to those of 1.0.0, and of the methods of `accimJob` to the new functions; how `AddAccis`, `add_accis_to_idf` and `modify_accis` work, and why they are faster; the EMS programs; the compatibility mechanism; the Python API backend; the rest of the package; the changes of behaviour (linked, not repeated); the tests; and where to change what.
- Files: `CAMBIOS_CODIGO_v1.0.0.md`, `Home.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the modules, functions, line counts and references were taken from the code of both branches (inventory scripts of the session, `git show master:...`); the cross-references (`ROADMAP.md` R-03, the test files, `_FAST_NAMESPACE`...) exist.
- Next step: the pending tasks of `TODO.md`.

#### [done] Sizing calculations of the VRF systems with `add_accis_to_idf` and `add_vrf_system` (option b)
- Context: Open question of 2026-10-30: `AddAccis` enabled the sizing calculations, but `add_accis_to_idf` (used by the parametric module) and `apmv.add_vrf_system` did not, so the VRF models whose zone sizing was off stopped EnergyPlus. The author chose option (b), which was recommended after checking three cases with EnergyPlus 9.6.
- Changes: `add_accis_to_idf` with `vrf_ac` and `vrf_mm`, and `apmv.add_vrf_system`, call `enable_sizing_calculations()` as `AddAccis` does; with `ex_ac` and `ex_mm`, the sizing does not change. `enable_sizing_calculations()` warns when the model has sizing objects but no `SizingPeriod` objects, which EnergyPlus stops (`CheckEnvironmentSpecifications` of `SimulationManager.cc`, checked in the source of 25.1), and names the IDF file. Documentation: migration guide 9.3; Detailed use (sizing, and the scheduled natural ventilation of `vrf_mm`, which was not documented); the parametric overview page (sizing, mixed mode with `ZoneVentilation` objects, `accim.sim.apmv` and `add_accis_to_idf` instead of the names of 0.x); CHANGELOG; `notes/decisions.md` (the question becomes a decision); the READMEs of the tests and `enable_sizing()`.
- Files: `accim/sim/accis.py`, `accim/sim/apmv.py`, `accim/sim/outputs.py`, `tests/core/test_sizing.py` (new), `tests/test_setup.py`, `tests/parametric_and_optimisation/README.md`, `tests/parametric_and_optimisation_full_workflow/README.md`, `docs/source/4_detailed use.md`, `docs/source/9_migration_guide.md`, `docs/source/parametric_and_optimisation.rst`, `CHANGELOG.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification:
  - EnergyPlus 9.6, `SF_Detached_B` (zone sizing off) with `add_accis_to_idf(vrf_mm)` and no change of the sizing by hand: with a sizing period it runs; without, accim warns and EnergyPlus stops with the expected message.
  - `tests/core/test_sizing.py`: 8 passed; without the change, 6 fail (the 2 cases of `ex_*` pass both ways).
  - Golden master (29 configurations): the 20 of `AddAccis` and the 2 of `ex_*` in memory are identical; the 7 VRF and aPMV configurations in memory differ only in `SimulationControl` (the sizing flags).
  - `pytest tests/core tests/parametric_and_optimisation`: 518 passed.
- Next step: the guide to the code changes of 1.0.0, and the pending tasks of `TODO.md`.

### 2026-10-30
#### [done] accim 1.0.0: parametric tests that run, two fixes of the parametric module, and integer actuators of the API backend
- Context: After the push of the samples and notebooks, the author asked to commit, push and keep working. Pending: the numbered tests and the full-workflow scripts of the parametric module (which had never run), and the integer actuators of the API backend.
- Changes:
  - Numbered tests (`tests/parametric_and_optimisation/NN_test_*.py`, tests only): the output readers before `set_problem()` (new helper `set_meter_readers`), the range samplings with the custom model and tuples (`CUSTOM_RANGES`; the predefined model only takes options), booleans in `minimize_outputs`, the parameters of the aPMV setpoints in `accis_params_dict` with the VRF system and the PMV inputs of notebook 03, `estimate_optimisation_sims(epws=...)`, `_save_idf_backup(out_dir=...)`, the timestamped result files (`latest_output`), valid comfort models (ComfStand 0 needs ComfMod 0, see `TODO.md`), two EPWs in the multi-EPW tests (they had one), and assertions instead of logs. `tests/test_setup.py`: `enable_sizing()` (the IDFs `SF_Detached_*` have zone sizing off and no sizing periods, which the VRF systems need), and a run period of two weeks across June and July with 2 timesteps per hour (two months of hourly results; about 11 s per simulation instead of 33).
  - Full-workflow scripts (`tests/parametric_and_optimisation_full_workflow`): `enable_sizing()`, valid comfort models, part B of `test_02` with `SF_Detached_D` (as its docstring says; it used an OSM model of EnergyPlus 25.2, but eppy reads all the models of a process with the IDD of the first one, of 9.6), `accis.add_accis_to_idf`, the meters of the wrapper without the test simulation (its baseline is not a valid comfort model, see `TODO.md`), the version of SALib with `importlib.metadata`, and `test_04` no longer replaces `problem.names` (which left the plots without parameters). README: run them with pytest from their folder (run directly on Windows, the processes of the simulations import the script again and break the pool).
  - `accim.parametric_and_optimisation` (internal fixes found by these tests; the usage does not change; the same errors in 0.8.2): the log of the evaluations of `run_optimisation()` had the path of the EPW in its name (`OSError: [Errno 22]` on Windows with EPWs given as paths), and `run_sensitivity_analysis_by_epw(method='sobol')` stopped with `KeyError: 'names'` (SALib's Sobol results have no names). New default tests for both.
  - Python API backend: the controller finds the type of each actuator when it first finds it (it writes 0.5, reads it back, restores the value and releases the actuator), and sets the integer actuators to the number rounded down and the logical ones to true only for 1, as the EMS (`EMSManager.cc`); the API rounds the integers (`std::lround`) and takes the numbers within 1e-5 of 1 as true (`datatransfer.cc`, the same in 24.2, 25.1 and 26.2). New Erl functions `@WarnEP`, `@SevereWarnEP` and `@FatalHaltEP` (messages in the error file through `issue_warning`/`issue_severe` of the API; the programs that use them run with the exact rules, so that a message is never reported twice).
- Files: `tests/test_setup.py`, `tests/parametric_and_optimisation/0*_test_*.py`, `tests/parametric_and_optimisation/README.md`, `tests/parametric_and_optimisation/test_optimisation_checkpoint_resume.py`, `tests/parametric_and_optimisation/test_sensitivity_analysis_by_epw.py` (new), `tests/parametric_and_optimisation_full_workflow/test_0*.py`, `tests/parametric_and_optimisation_full_workflow/README.md`, `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/analysis.py`, `accim/sim/energyplus_api/controller.py`, `accim/sim/ems/erl.py`, `tests/core/test_energyplus_api.py`, `tests/core/test_erl.py`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification:
  - The 11 numbered files: 84 passed (28 failed before, the same on `master`); 34 min with other runs in parallel.
  - Full-workflow scripts (run with pytest from a copy of their folder, in parallel): the 5 run to the end, in 22 to 90 minutes each: `test_01` (32 simulations, hourly and monthly results, category mapping, floor areas, loading from PKL and JSON, boxplots), `test_02` (the wrapper, the bypass of `addAccis` and `parameters_type=None`), `test_03` (Morris with 54 simulations and its sensitivity analyses, LHS and a custom plan), `test_04` (optimisation with the three `keep_sim_files`, MCDM, Pareto fronts, clustering, hourly and monthly results, robustness) and `test_05` (Sobol with 128 simulations and its analysis by EPW, and a full factorial design).
  - API backend: the probe found integer actuators in the examples `EMSWindowShadeControl` (status of the shading control) and `EMSReplaceTraditionalManagers_LargeOffice` (night cycle status of the air loops). New test with `EMSWindowShadeControl` setting the status to 6.6: the EMS sets 6 (interior blind), and without the fix the API set 7 (exterior blind, which the window does not have) and EnergyPlus stopped with an access violation; with it, the CSV files of both backends are identical. `EMSDiscreteAirSystemSizes`, which uses `@SevereWarnEP`, now runs with the API backend: 89 of 89 columns identical, with the same warnings.
  - `pytest tests/core tests/parametric_and_optimisation`: 510 passed (20 new tests).
- Next step: the decisions of the author (scheduled ventilation, sizing in `add_accis_to_idf`, ComfStand 0 and the plan filter, the baseline of the wrapper); run the parametric notebooks again; review, merge and release.

#### [done] accim 1.0.0: samples, notebooks, transcripts and a check of the parametric module against 0.8.2
- Context: After the push of branch `v1.0.0`, the author asked to keep working autonomously. Pending: the sample scripts and notebooks still used the names of 0.x, the transcripts of `4_detailed use.md` showed 0.8.2, and the stale tests of the parametric module.
- Changes:
  - `import accim` makes the subpackages and modules attributes of `accim`, imported when they are first used (`__getattr__`, PEP 562), with a test. The banner of `AddAccis` names the tutorials after `AddAccis()` and `run_ep()`.
  - Sample scripts (`accim/sample_files/script_usage`): `AddAccis`, `add_accis_to_idf`, `modify_accis`, `accim.sim.apmv` and the snake-case arguments; the scripts of the deprecated class use the functions.
  - Notebooks of the How-to Guides (sources): the names of 1.0.0 in the code and the texts, with notes on the old names and on `backend='api'`; the prompts and the columns of `Table` keep their names. Run with `docs/prepare_howto_notebooks.py` and exported. Parametric notebooks (sources and pages): only the imports of `apmv_setpoints` (now `accim.sim.apmv`) and the mention of `accim.utils.reduce_runtime`; not run.
  - `4_detailed use.md`: the two transcripts of `AddAccis()` regenerated as in `docs/README.md` §5 (banner of 1.0.0, `Script type is`, the zones in the order of the IDF, the new message of the IDFs that will not work, and the last confirmation, which was cut).
  - `docs/prepare_howto_notebooks.py` (answers keyed by the new texts); `docs/README.md` (new names; the order of the zones in §7.4 and §9).
  - A comparison of the parametric module with 0.8.2 found that `add_accis_to_idf` now applies the scheduled natural ventilation of 0.7.8 (mixed mode through `ZoneVentilation` objects), which only `addAccis` applied in 0.8.2, so the parametric results of these models change. Kept as a fix (`notes/decisions.md`), documented in `CHANGELOG.md` and the migration guide (9.3), with a test. Open question for the author: `add_accis_to_idf` does not enable the sizing calculations, unlike `AddAccis`, as in 0.8.2 (`notes/questions.md`).
  - New test: the model of `add_accis_to_idf` does not depend on the hash seed of Python (the TODO item about the order of the zones is closed: 1.0.0 keeps the order of the IDF).
  - `TODO.md`: the stale numbered tests (analysis of the 28 failures), the scripts of `parametric_and_optimisation_full_workflow`, and running the parametric notebooks again.
- Files: `accim/__init__.py`, `accim/sim/accis.py`, `accim/sample_files/script_usage/*.py`, `accim/sample_files/jupyter_notebooks/**/*.ipynb`, `docs/source/jupyter_notebooks/**/*.ipynb`, `docs/source/4_detailed use.md`, `docs/source/9_migration_guide.md`, `docs/prepare_howto_notebooks.py`, `docs/README.md`, `tests/core/test_utils_package.py`, `tests/core/test_modifyaccis_setast.py`, `tests/core/test_generation.py`, `CHANGELOG.md`, `TODO.md`, `notes/decisions.md`, `notes/questions.md`, `notes/work-log.md`.
- Verification:
  - How-to notebooks: all 7 run without errors (`rename_epw_files` needs `geopy`, a dependency of accim that was missing in the local Python). The comparison of `docs/README.md` §7.4 against the pages of 0.8.2: no figure changes; the texts change in the banner and the names, the keys of `arguments`, the order of the zones, addresses and times, the warnings of pandas (gone) and the location of those of the aPMV module, and `output_idfs`, which gives each name its own IDF (the full example now shows the static setpoints of its first IDF, `CM_0`; 0.8.2 showed those of the last one).
  - Parametric module against 0.8.2 (session script, outside the repository: the model and EPW of the parametric notebooks, one week): the IDFs built by `ParametricSimulation` with `vrf_ac` and with the aPMV setpoints are identical; with `vrf_mm` (predefined and custom models, `AccimPredefModelsParamSim`, `OptimisationSimulation`) they differ only in the 30 objects of the scheduled ventilation. The results of identical IDFs differ only in rounding (the order of the objects; 0.8.2 gives the same results with two hash seeds), and those of `vrf_mm` show 17% to 35% less cooling. The seeded optimisation evaluates the same samples.
  - The 11 numbered files of `tests/parametric_and_optimisation`, run explicitly: 56 passed and 28 failed, the same tests with the same errors on `master`. The 5 scripts of `parametric_and_optimisation_full_workflow` fail, also on `master` (`TODO.md`).
  - `pytest tests/core tests/parametric_and_optimisation`: 490 passed, plus the test of the hash seed (run on its own).
- Next step: the author confirms the decision on the scheduled ventilation and answers the question on the sizing calculations; the parametric notebooks are run again; review, merge and release.

#### [done] accim 1.0.0: refactoring to the conventions of Python and Python API backend (branch `v1.0.0`)
- Context: The author asked (in Spanish) for a refactoring of accim to the standards of Python, more efficient if possible, free to split the code into new files, with the possibility of using accim through the Python API of EnergyPlus in parallel to the current approach (eppy and EMS), keeping the usage similar (the names of classes and arguments may change where they break rules), in a new branch `v1.0.0`, working autonomously. Later, the author asked not to change the usage of `accim.parametric_and_optimisation`.
- Changes:
  - `accim.sim` rebuilt in small modules: `accis` (public API: `AddAccis`, `add_accis_to_idf`, `modify_accis`, `gen_outputs_df`, `load_idf`), `arguments` (valid values, checks, `LEGACY_ARGUMENT_NAMES`), `prompts`, `model` (`AccimModel`: occupied zones, windows, thermostats and existing HVAC), `targets`, `people`, `build` (the sequence that adds the ACCIS, shared by files and IDF objects), `outputs`, `generation` (combinations, names and `IdfWriter`, which renders the static objects once and only the 5 programs that change for each output IDF, with the bytes of eppy's `save`), `standards`, `idf_tools`, `ems/` (`program_lines`, `setpoint_lines`, `setast`, `programs`, `objects`, `erl`) and `hvac/` (`vrf`, `vrf_data`, `existing`, `resolver`). The old internal modules (`accim_*`, `setAST_models`, `dicts`, `lists`, `utils`) were removed.
  - PEP 8 names with deprecated aliases (`accim/_deprecation.py`): `addAccis` (subclass of `AddAccis`), `accis_single_idf`, `accis_single_idf_funcs`, `apmv_setpoints` (shims), `runEp`, `removefiles`, `genCSVconcatenated`, `preview_Table_cols`, and the old keyword arguments (renamed with a `DeprecationWarning`; both names at once raise `TypeError`).
  - Python API backend: `accim/sim/ems/erl.py` compiles the Erl programs to Python functions (fast path on floats, and a fallback evaluator with the exact rules of `RuntimeLanguageProcessor.cc` for Null, uninitialised values and errors); `accim/sim/energyplus_api/` (`idf`: the IDF that the API runs, without programs, calling managers and actuators, with global variables for the reported variables; `controller`: `ErlController`, which does at each calling point what `EMSManager.cc` does; `runner`: `run_simulation`, `run_simulations`; `runtime`: loads `pyenergyplus` from the installation, EnergyPlus 24.2 or later); `accim.run.run_ep(backend='ems'|'api')`.
  - `accim.utils` split into a package whose modules are imported lazily (`people`, `editing`, `accim_args`, `versions`, `outputs`, `verification`, `workspace`), so `accim.sim` does not import besos. New `accim.constants` and `accim.energyplus` (`find_energyplus`, `idd_path`, `read_idf_version`, `ACCIM_ENERGYPLUS_DIR`). `accim/__init__.py` has no side effects; the patches of besos, dask and platypus are in `accim/_besos_compat.py`, applied by `accim.parametric_and_optimisation`.
  - `accim.parametric_and_optimisation`: only its internal calls changed (`accis.add_accis_to_idf`, `accis.modify_accis`, `accim.sim.apmv`); its classes and arguments are the same.
  - `accim.data`: `gen_csv_concatenated` and `preview_table_cols` (with aliases), `name_export_rows_with_nan` in `Table` (the old name is accepted), unused imports (`datapackage`, `numpy`, `csv`...) removed.
  - Fixes found by the comparison with 0.8.2 (listed in `CHANGELOG.md`): combinations without setpoints and natural ventilation with the controls 2 and 3 skipped, the tolerances of `np.arange`, `ThermostatSetpoint:SingleCooling`, `make_averages`, calling managers of the programs of the input model, repeated outputs, `modify_accis` with `None` and without `SetVOFinputData`, the prompts that replaced `name_suffix`, `output_idfs`, People objects created again, and the order of the zones.
  - Documentation: migration guide (`docs/source/9_migration_guide.md`), section 4.9 (Python API backend) and new names in `1_requirements`, `2_installation`, `3_quick tutorial`, `4_detailed use`, `5_troubleshooting`, `index.rst` and `README.md`; API reference regenerated with `sphinx-apidoc`.
  - `setup.py` excludes the `tests` package (pending since 0.8.2).
- Files: `accim/__init__.py`, `accim/_besos_compat.py`, `accim/_deprecation.py`, `accim/constants.py`, `accim/energyplus.py`, `accim/lists.py`, `accim/sim/**`, `accim/utils/**`, `accim/run/**`, `accim/data/postprocessing/main.py`, `accim/data/postprocessing/utils.py`, `accim/data/preprocessing.py`, `accim/parametric_and_optimisation/__init__.py`, `accim/parametric_and_optimisation/main.py`, `tests/core/**`, `tests/parametric_and_optimisation/10_test_outputs_preflight.py`, `docs/source/**`, `README.md`, `setup.py`, `CHANGELOG.md`, `TODO.md`, `ROADMAP.md`, `notes/work-log.md`, `notes/decisions.md`.
- Verification:
  - Golden master (session tooling, outside the repository): 29 configurations (`AddAccis` with all the script types, comfort standards, PMV, OpenStudio and DesignBuilder models, EnergyPlus 25.1 to 26.2, `People:Instance`, `output_take_dataframe`, tolerance ranges; `add_accis_to_idf`, `modify_accis`, `gen_outputs_df`, the deprecated class, and the aPMV setpoints) generated with 0.8.2 and with the new code: all the output IDFs are byte-identical, once the corrections above are applied to the files of 0.8.2 (checked one by one) and the IDD defaults that 0.8.2 added to the People objects are normalised. Run again with the final code.
  - EMS against API (EnergyPlus 25.1, 25.2 and 26.2): the CSV files of both backends are identical for the 10 model types of accim (also over a whole year: 52,560 timesteps, in the same time) and for 9 of the 11 EMS examples of EnergyPlus; `EMSPlantLoopOverrideControl` differs by 3e-9 °C in 3 columns, and `EMSPlantOperation_largeOff` stops with the error for the calling point `UserDefinedComponentModel`.
  - `pytest tests/core`: 279 passed (130 on `master`), including the simulations with EnergyPlus 26.2 and a new test that runs an output IDF with both backends. New test files: `test_erl.py`, `test_generation.py`, `test_energyplus_api.py`, `test_deprecation.py`, `test_utils_package.py`. `pytest tests/parametric_and_optimisation`: 209 passed, as on `master`. The numbered files `01`, `08` and `10` (not collected by default): 39 passed and 2 failed (`test_idf_backup` without `out_dir`, and `test_accim_predef_models_parametric` without outputs), which fail in the same way on `master`.
  - Speed (sample `TestModel`, `vrf_mm`, 140 output IDFs): `AddAccis` 5.8-7.2 s instead of 19.4-20.8 s, and `from accim.sim import accis` 1.3-1.7 s instead of 15.9-24.4 s.
  - pyflakes (temporary installation): no undefined names in `accim`. Local Sphinx build: no warnings from the pages (only the docstrings of 0.8.2). `python -m build --wheel`: 77 files, without `tests` or `sample_files`.
- Review: a code review of the branch (by a review agent) found 6 problems, all fixed and covered by tests: (1) in the API backend, an operator whose operands are not both numbers (for instance, with Null) gave Null, but `EvaluateExpression` of EnergyPlus starts with the number 0 and only changes it when the operands are numbers, so it gives an unset 0 (checked in `RuntimeLanguageProcessor.cc` of 24.2, 25.1, 26.1 and 26.2): new `UNINITIALISED_NUMBER`, actuated with 0 instead of released; (2) an EMS output variable that names a program but reports a global variable (as `FindEMSVariable` allows) reported 0; (3) sums of more than 200 terms (the building averages of `make_averages` in models with more than 200 zones) did not compile in Python: the chains of one operator are written without nested parentheses, and the programs that Python still cannot compile are evaluated with the exact rules; (4) `0 ^ -1` stopped the simulation, while `std::pow` gives an infinity; (5) the EMS backend of `run_ep` cut the name of the EPW at its first dot (behaviour of 0.8.2, which made EPWs such as `Seville.2050.epw` and `Seville.2080.epw` overwrite each other's results): both backends now use `simulation_name()`; (6) the deprecated class `accis_single_idf.addAccis` did not keep the positional arguments and the `arguments` of 0.x, and `AddAccis.arguments.get()` and `in` did not accept the old names. After the fixes, the golden master and the comparison of both backends were run again with the same results.
- Next step: the sample scripts and the notebooks still use the names of 0.x (they work, with warnings): update them and run the notebooks again; then merge and release 1.0.0 (with accim-samples 1.0.0).

### 2026-10-19
#### [done] Release guide (`packaging/README.md`)
- Context: After the guide of the documentation, the author asked for a similar one for building the distributions and uploading them to PyPI.
- Changes: New `packaging/README.md`, in Spanish, for the author. It covers what is published (accim and accim-samples, pinned to each other, and a version can never be uploaded twice); the files and scripts; what is needed once (`py`, `build`, `twine` 6.1 or later, `.pypirc` and its sections); the steps of a release, with the commands (tests, the release commit and the CHANGELOG, `dist_build_package.bat` and what it checks, a test of the local wheels in a clean venv before uploading anything, the lightweight tag, TestPyPI and a safe install from it, PyPI and the CDN delay, the push of `master` and of the tag alone, the GitHub release with `gh`, Read the Docs and the logs); how to run it from Git Bash or an agent; frequent problems; and what is pending. `docs/README.md` links to it from its release checklist.
- Files: `packaging/README.md`, `docs/README.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: `release.py tools build` and `tools upload`, `release.py check` (the 0.8.2 files of `dist/` pass, with `twine check --strict`) and `release.py upload --dry-run` for TestPyPI and PyPI (both distributions of 0.8.2 already published, nothing to upload) ran as the guide says. The imports of the smoke test work, and the one-liner that lists the dependencies of accim runs in cmd. The notes of the GitHub release are described from `gh release view v0.8.2`. The links of the guide exist, and markdown-it renders its table, its 9 code blocks and the code blocks inside the numbered lists. Found while writing it: the wheel of accim 0.8.2 installs a top-level `tests` package (61 files) in site-packages, because `setuptools.find_packages()` finds `tests/__init__.py` (left as pending in the guide); and the editable install of the author's Python keeps the metadata of 0.7.6 (`pip show accim`, and `importlib.metadata` lists the dependencies of then, without geopy, `pulp<4`, SALib or seaborn), although it imports the current code.
- Next step: exclude `tests` from the packages of `setup.py` in the next release.

#### [done] Maintenance guide of the documentation (`docs/README.md`)
- Context: The author asked for a Markdown file in `docs` with all the instructions about the documentation, to reread it when in doubt, including where the executed notebooks that Read the Docs shows are.
- Changes: New `docs/README.md`, in Spanish, for the author. It covers where each file is; how Read the Docs builds and publishes (versions, activating the version of a release, the public API to check builds, the PDF and its Unicode characters, the URLs that the code prints); the local build (`dist_build_docs.bat` or `python -m sphinx`, and the known warnings); writing pages (MyST, `{{ version }}`, texts repeated in several files); the `addAccis()` transcripts of Detailed use, with a script that regenerates them; the API reference (`sphinx-apidoc`); the notebook pages (where the executed copies and their sources are, how to run and export them, how to check a refreshed page, with a script, and how to run them with another copy of accim); a checklist for releases; frequent problems; and what is pending. Sphinx does not read it, because it is outside `docs/source`.
- Files: `docs/README.md`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the transcript script ran `addAccis()` with the answers of `using_addAccis` (36 output IDFs, banner v0.8.2), and the comparison script found the differences of `full_example_IBPSA` against `HEAD~1`; the links and paths of the guide exist, and markdown-it renders its 2 tables and 8 code blocks. Checked for the guide: the Read the Docs API (`v0.7.5` to `v0.8.2` active, `stable` inactive); the warnings of the build of `master` (39 from docstrings and 5 others, two of them because MDPI answers 403 to Read the Docs for the ComfMod figure of `4_detailed use.md`, which is linked from MDPI: it shows in the HTML, but it is missing from the PDF and the EPUB); and that `docs/Makefile` points to `.` instead of `source` (`make.bat` works).
- Next step: none.

#### [done] How-to pages and previous versions after 0.8.2
- Context: Asked whether the documentation needed updates after 0.8.2, a review found the pages up to date (EnergyPlus 9.1 to 26.2, `People:Instance`, `Space`, the docstrings of `Table`), and the Read the Docs build of `master` (`0bbd7ba`) with the same 44 warnings and errors as before 0.8.2, all from docstrings. `using_Table` run again with 0.8.2 gives the same page, except the order of `occupied_zone_list` and of the comparison columns of `wrangled_table`, which come from sets; the zone columns that changed in 0.8.2 are in the part of the column list that the page does not show, and the case study only lists the names of its zone energy columns, which did not change. Left: the version banner of the executed pages (`ACCIM v0.7.8`, a version that was never published) and of the two transcripts of `Detailed use` (v0.8.0), and the page of previous versions, which only had the PDF of 0.6.12 although Read the Docs serves the versions since 0.7.5. The author asked to change the transcripts by hand, run again the three How-to notebooks that print the banner, and update that page.
- Changes: `docs/source/4_detailed use.md`: the banners of the two transcripts of `addAccis()` say v0.8.2. `docs/source/8_pdfs_for_prev_versions.md`: explains the Read the Docs menu (the versions since 0.7.5, and the PDF and EPUB of the version being read) and keeps the PDF of 0.6.12 for earlier versions. `using_addAccis`, `full_example_IBPSA` and `research_paper_case_study` run again with `docs/prepare_howto_notebooks.py` in `D:\runs` (accim 0.8.2, EnergyPlus 25.1; 54 s, 348 s and 1605 s, no problems) and exported. The pages now show the banner v0.8.2, the lines of the EMS program `InitASTvariables` (76 EMS programs instead of 75 in `full_example_IBPSA`) and, in the text of `using_addAccis` and `full_example_IBPSA`, the prompt `9.1 to 26.2`, which the samples already had since `80a33f9`.
- Files: `docs/source/4_detailed use.md`, `docs/source/8_pdfs_for_prev_versions.md`, `docs/source/jupyter_notebooks/addAccis/using_addAccis.ipynb`, `docs/source/jupyter_notebooks/full_example_IBPSA/full_example_IBPSA.ipynb`, `docs/source/jupyter_notebooks/research_paper_case_study/research_paper_case_study.ipynb`, `DEVLOG.md`, `notes/work-log.md`.
- Verification: the text outputs of the three pages only differ in the banner, `InitASTvariables`, the order of the zones (from sets), object addresses, timings, and where the export shortens the long logs (every line of the old log of `addAccis()` in the case study is in the new one); their 6 figures are identical, byte for byte. The sources of the seven How-to pages match the samples. Local Sphinx html build (Sphinx 9.1): no warnings from the pages (41, all from docstrings); the built pages show v0.8.2 and no v0.7.8, and the page of previous versions links to `/en/v0.8.1/` and to the PDF of 0.6.12.
- Next step: the executed pages of 12 parametric notebooks still print `ACCIM v0.7.8` (all but 03, 09, wf3 and wf5); running them again also changes the random results of 00, 01, 05, 07, 08 and wf1.

#### [done] Release 0.8.2
- Context: The author asked to publish accim 0.8.2 (and accim-samples) like 0.8.1, with a test on TestPyPI before PyPI. It gathers the work of 2026-10-18 and 2026-10-19: EnergyPlus 26.1 and 26.2, the `People:Definition` and `People:Instance` objects of 26.2, the names of the occupant instances in models with `Space` objects, the fixes of `addAccis` with `TempCtrl='pmv'` and with `ComfStand=[0]`, and the zone columns of `Table`. Asked about Semantic Versioning (the release adds features, which would make it 0.9.0), the author kept 0.8.2.
- Changes: `__version__` is 0.8.2. `CHANGELOG.md`: the Unreleased section becomes 0.8.2 (2026-10-19), with its link reference. Release commit `c88ec88`, with the lightweight tag `v0.8.2`; only that tag was pushed. `dist_build_package.bat` built both distributions, and `packaging/release.py upload` uploaded them to TestPyPI and then to PyPI. GitHub release "Version v0.8.2", with an installation note, a note on the zone columns of `Table` that change, the CHANGELOG section, a link to the v0.8.0 release and the three files of `dist/`.
- Files: `accim/__init__.py`, `CHANGELOG.md`.
- Verification: `pytest tests/core tests/parametric_and_optimisation` on the merged `master` (`1021ebf`): 130 and 209 passed. Wheels: core 0.6 MB without `sample_files`, with `Requires-Dist: pulp<4` and the extra `samples` pinned to `accim-samples==0.8.2`; samples wheel 21.4 MB, 133 files, pinned to `accim==0.8.2`; `twine check --strict` passed. Three clean venvs (Python 3.14): the local wheels with the dependencies from PyPI; TestPyPI, with `accim` and `accim-samples` installed with `--no-deps` and the dependencies from PyPI, so that no other package came from TestPyPI; and PyPI without pip's cache. In all of them `pip check` finds no problems (PuLP 3.3.2, eppy 0.6.7, pandas 3.0.6), `ParametricSimulation`, `OptimisationSimulation`, `rename_epw_files` and `accim.sim.accis` import, the 133 sample files are installed, and the installed accim generates the custom model (`ComfStand=99`) on the sample `TestModel` updated to 26.2 and simulates 1 day with EnergyPlus 26.2 without uninitialized variables (its 2 severe errors are the orphaned `ZoneHVAC:IdealLoadsAirSystem` objects of the sample model). The first install from PyPI, right after the upload, failed with "No matching distribution" (CDN); a minute later it worked. Read the Docs built `master` and `latest` from `c88ec88`: they show "accim 0.8.2 documentation", and the Requirements page says 9.1 to 26.2.
- Read the Docs version: `v0.8.2` activated from the dashboard (Add version → `v0.8.2` → Active → Update version), with the session of the author already open in the browser of the app. Its first build passed: `/en/v0.8.2/` shows "accim 0.8.2 documentation", and its Requirements page says 9.1 to 26.2.
- Next step: none for the release.

#### [done] Zone-level energy, EMS columns and names of the zones in `Table`
- Context: The other two tasks of `Table` in `TODO.md`: the zone-level energy units and EMS columns of the DesignBuilder models (added that morning), which concern the other models too (entry below), and the zones whose names contain the name of another zone (found in the work of the entry below). They change columns that users may rely on, so the author decided the design first: divide all the energy of each zone by the floor area of the zone, name the EMS outputs of the zones after their zones in all the models, as `Table` already did in the OpenStudio models, and find the columns of each zone by its whole name. Built on the work of the entry below (same branch, not committed yet).
- Changes (`accim/data/postprocessing/main.py`):
  - `_longest_name_in()` (new): the longest of the names that a text contains, which is the zone of a column (`Block1:Zone10`, not `Block1:Zone1`, in the columns of `Block1:Zone10`).
  - `_replace_names()` (new): replaces names of zones in the columns in one pass, with a regular expression that tries the longest names first, so that the name of a zone is not replaced within the name of another, nor twice. `Table` uses it to rename the zones after their spaces and to add their blocks, which it did name by name.
  - `_occupied_zones()`: the EMS suffix of each zone becomes the name of the zone in `Table` (`Block1_Zone1` becomes `BLOCK1:ZONE1`, `Zone_1` becomes `ZONE 1`, and `Space_2_People_Block1_Zone2`, in a zone with one space not named after it, becomes `BLOCK1:ZONE2`), except in the zones named after their spaces, whose suffix keeps the name of the People object (entry below). So `Table` renames these columns after their zones, as it did in the OpenStudio models (`Block1:Zone1_Comfortable Hours_No Applicability (h)`, `Block1:Zone1_Zone Floor Area (m2)`), and the EMS outputs that it does not rename have the name of the zone (`EMS:OCCUPIED HOURS_BLOCK1:ZONE1 [H](HOURLY)`).
  - `Table.__init__`: the zone of each column (`zone_of`) is the longest of the names of the zones that it contains. The occupied zones of the models without SpaceLists, the zone totals, the block totals (the columns of the zones of each block, and the columns of no zone by the longest name of a block they contain), the excluded zones of `level_excluded_zones` and the renaming of the zone columns use it. With `normalised_energy_units=True`, the energy of each zone (cooling and heating demand and consumption, and the zone totals) is divided by the floor area of the zone, its EMS output; `Table` prints the energy columns whose zone or floor area it does not find, which are not divided. `hvac_zone_list_underscore` is no longer used. The docstring of `normalised_energy_units` says what is divided by what.
- Files: `accim/data/postprocessing/main.py`, `tests/core/test_table_columns.py`, `tests/core/test_table_spaces.py`, `CHANGELOG.md`, `TODO.md`.
- Verification:
  - `tests/core/test_table_columns.py`: 5 new tests (6 cases: the zone-level energy of a DesignBuilder model divided by the floor area of each zone, its EMS outputs named after their zones, zones without spaces named `Zone 1` and `Zone 2`, the zones `Block1:Zone1` and `Block1:Zone10`, the blocks `Block1` and `Block10`, and an excluded zone whose name is part of another), and the test of the normalised energy of the OpenStudio models now checks the energy of the zones too (2 cases). The 8 cases fail with the code of the entry below. In `tests/core/test_table_spaces.py`, two tests checked the raw names of the EMS outputs (a model without spaces, and a SpaceList without Space Types); they now check their new names.
  - `pytest tests/core`: 127 passed (121 before). `pytest tests/parametric_and_optimisation`: 209 passed, as before.
  - With the simulations of the entries below (`PYTHONHASHSEED=0`, run period and hourly, `vrf_ac` and `vrf_mm`), against the code of the entry below, the only differences are the expected ones:
    - the EMS columns of the zones renamed after their zones, with the same values: 20 with `vrf_ac` and 22 with `vrf_mm` in NS, Z2S and SL, and 18 in the 12 CSV files of the sample notebook of `Table`; none in OSL, SL_os and OSM, which already had them;
    - the energy columns of the zones divided by the floor area of their zone in the 8760 hours: 12 in each model (the cooling and heating demand and consumption, and the zone totals, of two zones), and 4 in OSM, whose zone totals were already divided and which has no heating.
  - The block and building totals, the other columns and the lists of zones do not change, and OSM without normalisation is identical. In all the cases, the energy of the zones weighted by their floor areas equals the building totals (differences below 1e-13 kWh/m2). With fake models, the zones `Block1:Zone1` and `Block1:Zone10` give the same columns and the right zone totals with `PYTHONHASHSEED` from 0 to 5. Before, the zone total of `Block1:Zone1` added up both zones, and with 5 both zones got the same column names. The zones `Zone 1` and `Zone 10` no longer stop with normalisation.
- Next step: none for `Table`. This branch is built on `7697c1b`, which is not merged with `master` (`75e1f68`).

#### [done] Zone and block totals of `Table` with OpenStudio models
- Context: Task of `TODO.md` (P2) added the same day by the work on `Table` with zones of several occupant instances (entry below), on whose commit this work is built (`7697c1b`, branch `claude/keen-torvalds-5a3ddf`, not yet merged into `master`). The other task added that day (zone-level energy units and EMS columns of `Table` with DesignBuilder models) waits for the decision of the author, because it changes columns that users may rely on.
- Checked first, with the annual simulations of the entry below (EnergyPlus 25.1, Seville, `vrf_ac` and `vrf_mm`; `Table` at block and building level, sum and mean, for the run period and hourly) and with fake models (scripts and results outside the repository). With the code of `7697c1b`:
  - OSM (`OSM_TestResidentialUnit_v01_onlygeometry`: zones `Floor_1_Zone` and `Floor_2_Zone`, spaces `Floor_1` and `Floor_2`): with `normalised_energy_units=True`, `Table` stopped with `IndexError: list index out of range`, because the normalisation looked for the floor area of each zone with the name of the zone (`Floor_1_Zone`), and the EMS floor area outputs end with `<Space>_<People>` (`EMS:ZONE FLOOR AREA_RESIDENTIAL:FLOOR_1_RESIDENTIAL_LIVING_OCCUPANTS`, once `Table` adds the block). Without normalisation, the zone totals (`Floor_1_Zone_Total Energy Demand (kWh) (summed)` and `Total Energy Consumption`) were 0, because `Table` looked for the columns of each zone with the name of the zone after renaming the zones after their spaces (`RESIDENTIAL:FLOOR_1 VRF INDOOR UNIT ...`).
  - OSL (the sample TestModel with one space per zone, `Space 1` and `Space 2`, and the Space Types of OpenStudio): zone totals of 0 too. The EMS outputs end with `Space_1_Occupants`, with the blank replaced by `_`, so they did not get the block when `Table` renamed `SPACE 1` to `BLOCK1_SPACE 1`: they kept their raw names, the block totals of comfort hours, floor area and air volume were 0 (`nan` with the mean), and those of energy, divided by that floor area, `inf`.
  - SL_os: the zone named after its space (Block1:Zone2, `Space 2`) had zone totals of 0 too.
  - Found too, and not changed (added to the other task of `TODO.md`): in the models without spaces whose zones are not named `block:zone` (fake models), the zones `Zone 1` and `Zone 2` have the same problems as OSL (EMS outputs without the block, block totals of comfort hours of 0) and `Table` stops with `IndexError` with normalisation; with `ZoneOne` and `ZoneTwo`, the zone totals are divided by the floor area, but not the other zone-level energy columns. No model has the zone-level energy columns (demand and consumption of cooling and heating) divided by the floor area, although they are labelled kWh/m2. And with the zones `Block1:Zone1` and `Block1:Zone10` (fake model), the zone total of `Block1:Zone1` also adds up the demand of `Block1:Zone10`, and with some orders of `occupied_zone_list`, which comes from `list(set(...))`, the columns of both zones get the same names (new task in `TODO.md`).
- Changes (`accim/data/postprocessing/main.py`):
  - `_occupied_zones()`: the EMS suffix of a zone named after its space, when the name of the space has characters that EMS names cannot have (`Space_1_Occupants`, for `Space 1`), gets back the name of the space (`SPACE 1_OCCUPANTS`), so the EMS outputs of the zone get the block and are renamed after the zone, as those of the spaces without such characters already were (OSM).
  - `Table.__init__`: the name of each occupied zone in the columns (`zone_names_in_columns`: after its space, with its block); the zone totals take the columns of the HVAC system of each zone with that name, and the normalisation looks for the floor area of each zone with it. The names of the zone totals do not change (those of `hvac_zone_list`).
- Files: `accim/data/postprocessing/main.py`, `tests/core/test_table_columns.py` (new), `tests/core/test_table_spaces.py`, `CHANGELOG.md`, `TODO.md`.
- Verification:
  - `tests/core/test_table_columns.py` (new, 6 tests: zone totals, block totals and normalised energy units of an OpenStudio model with the names of OSM, and of one with the default names of OpenStudio, `Thermal Zone 1` and `Space 1`): the 6 fail with the code of `7697c1b`. In `tests/core/test_table_spaces.py`, the test of the OpenStudio model with `Space 1` and `Space 2` checked that the EMS outputs kept their raw names; it now checks their new names and a block total.
  - `pytest tests/core`: 121 passed (115 before). `pytest tests/parametric_and_optimisation`: 209 passed, as before.
  - With the simulations of the entry below (`PYTHONHASHSEED=0`, run period and hourly, `vrf_ac` and `vrf_mm`): the DataFrames and the lists of zones of NS, Z2S, SL and of the 12 CSV files of the sample notebook of `Table` are identical to those of `7697c1b`. In OSL, SL_os (both hierarchies) and OSM without normalisation, only the fixed columns change: the zone totals, which were 0, are equal to those of NS for OSL and to those of SL for SL_os (the same simulations), in the 8760 hours; the block totals of OSL, which were 0, `nan` or `inf`, are equal to those of NS; and the EMS columns of OSL are renamed after their zones (20 columns with `vrf_ac`, 22 with `vrf_mm`), with the same values. OSM with normalisation no longer stops: its zone totals are its zone totals in kWh divided by the floor area of each zone (46.45 m2), in the 8760 hours (97.1 and 99.8 kWh/m2 of annual demand with `vrf_ac`). The fake models without spaces (`Zone 1`, `ZoneOne`) and of DesignBuilder give the same columns and values as with `7697c1b`.
- Next step: the decision of the author on the other task of `Table` (zone-level energy and EMS columns); taken the same day, and that task and the new one done (entry above).

#### [done] `Table` with zones of several occupant instances
- Context: Task of `TODO.md` (P2) added on 2026-10-18 by the work on the names of the occupant instances (entry below), on whose commit this work is built (`23d36b1`, branch `claude/jolly-antonelli-194839`, not yet merged into `master`). Since that commit, accim simulates models with `Space` objects where a zone has several occupant instances, whose EMS objects are named after the zone, while those of the zones with one instance keep `<Space>_<People>`; before, those models stopped in EnergyPlus, so `Table` had never read their results.
- Checked first (scripts and results outside the repository): annual simulations with EnergyPlus 25.1 in Seville (`runEp`) of the sample `TestModel` of 25.1 without `Space` objects (NS); with the floor of Block1:Zone1 split in two spaces, a space in Block1:Zone2 and the `People` objects assigned to the zones (Z2S); with those spaces in a SpaceList and one `People` object, `People Block1:Zone1`, assigned to it (SL; also read by `Table` with the Space Types of OpenStudio in the spaces, SL_os); with one space per zone, a SpaceList with the Space Types of OpenStudio and one `People` object `Occupants` (OSL, like the OpenStudio models that worked before); and the sample `OSM_TestResidentialUnit_v01_onlygeometry` (OSM). `addAccis` with `vrf_ac` (HVACmode 0) and `vrf_mm` (HVACmode 2), EN 16798-1, CAT 3, ComfMod 3; `Table` at block and building level (sum and mean), for the run period and hourly. With the code of `23d36b1`:
  - Z2S: each output of the occupants of Block1:Zone1 (the running mean outdoor temperatures of EN 16798-1 and ASHRAE 55; also PMV and PPD when they are reported) appeared twice with the same name, one per instance (`Space 1a People Block1:Zone1` and `Space 1b People Block1:Zone1`).
  - SL: no occupied zones, because `Table` looked for the spaces whose Space Type is the name of the SpaceList, so the zone columns kept their raw names and there were no block totals.
  - SL_os: Block1:Zone1 was named after `Space 1a`, and `Space 1b` was an occupied zone with only the outputs of its instance; with `block_zone_hierarchy` listing Block1:Zone1, the zone became `BLOCK1:BLOCK1:ZONE1`. The instance of Block1:Zone2 (`Space 2 People Block1:Zone1`) and its EMS suffix (`Space_2_People_Block1_Zone1`) contain the name of Block1:Zone1, and `Table` attributes the columns to the zone whose name they contain, so they can be taken for those of Block1:Zone1.
  - The building totals were right in all cases, and so were NS and OSL. The hourly readers of the parametric module do not depend on the names of the zones: `compute_hourly_indicators` gives the same indicators for Z2S and SL, and for NS and OSL (the split floor changes them slightly: 26.295 °C against 26.308 °C of mean operative temperature with `vrf_ac`).
  - Found too, and not changed here (they were there before; two new tasks in `TODO.md`): in the models whose zones are named after their spaces (OSL, OSM), the zone columns `Total Energy Demand` and `Total Energy Consumption` (summed) are 0, and the block totals of OSL are divided by a block floor area of 0 (`inf`); OSM stops with `IndexError` in the normalisation by floor area (`normalised_energy_units=True`, the default); in the models without spaces, the zone-level energy is labelled kWh/m2 but is not divided by the floor area, and the EMS outputs of the zones keep their raw names. The output discovery of the parametric module gives the EMS outputs of a zone with several instances the object `EMS` instead of the zone (their names have no space name); that column is informative only.
- Changes (`accim/data/postprocessing/main.py`):
  - `_occupied_zones()`: the occupied zones from the targets of the EMS of accim (`_resolve_targets`, one per occupied zone, imported in the function as in `scan_zones`; importing `accim.sim.apmv_setpoints` applies its patch of `besos.objectives.read_eso`, as `addAccis` already did), and the names `Table` gives them: in the models with SpaceLists, the name of the space for a zone with one instance placed through a SpaceList named like the Space Type of its space (as before), and the name of the zone otherwise. It also gives the columns to rename after their zone: the outputs of the instances of a zone with several instances, and, in models with `Space` objects, the outputs of a zone with one instance whose names contain the name of another zone (the outputs keyed by the instance, and the EMS outputs and schedules that end with its suffix, which becomes the sanitized zone name, as for a zone with several instances, or the name of the space if the zone is named after it).
  - `_rename_and_merge_columns()`: the columns that get the same name are merged, with their mean for the outputs that `Table` averages over time (`_AVERAGED_OUTPUTS`, the list of the aggregation over time, moved to the module) and their sum for the others.
  - `Table.__init__` uses them before the occupied zones are found. The branch of the models with SpaceLists renames the zones after their spaces in the same order as before (People objects, then Space objects). When `Table` asks for the blocks, the zones whose names already have the pattern `block:zone` keep them, so `block_zone_hierarchy` only needs the others; the parameter is now documented. The import of `get_people_objects` in `Table.__init__` is no longer needed.
- Files: `accim/data/postprocessing/main.py`, `tests/core/test_table_spaces.py` (new), `CHANGELOG.md`, `TODO.md`.
- Verification:
  - `tests/core/test_table_spaces.py` (new, 7 tests, with an eppy-like model and CSV files with the names of the columns of the simulations above and made-up values): the zone of two spaces, two `People` objects in a zone without spaces, the SpaceList without Space Types and with them (two hierarchies), and two models that worked before (OpenStudio with one space per zone, and a model without spaces). The first five fail with the code of `23d36b1` (duplicated columns, a missing zone column, no occupied zones, `Space 1b` as an occupied zone, `BLOCK1:BLOCK1:ZONE1`); the other two pass with both.
  - `pytest tests/core`: 115 passed (108 before), in 4 minutes. `pytest tests/parametric_and_optimisation`: 209 passed, as before.
  - With the simulations above (`PYTHONHASHSEED=0`): the DataFrames and the lists of zones of NS and OSL (run period and hourly, `vrf_ac` and `vrf_mm`), of OSM without normalisation, and of the 12 CSV files of the sample notebook of `Table` are identical to those of `23d36b1`, and OSM with normalisation stops with the same `IndexError`. Z2S, SL and SL_os have no duplicated columns and find the zones Block1:Zone1 and Block1:Zone2 (SL_os, `BLOCK1:ZONE1` and `BLOCK1:SPACE 2` with `block_zone_hierarchy={'Block1': ['Space 2']}`); in the 8760 hours, their hourly zone columns (operative temperature, running mean outdoor temperature as the mean of the instances, cooling demand and comfortable hours) are equal to the columns of each zone in the CSV files, and SL has the same columns as NS.
- Next step: the two new tasks of `TODO.md`. This branch is built on `23d36b1`, which is not merged with `master` (`81903b8`).

### 2026-10-18
#### [done] Names of the occupant instances in models with Space objects
- Context: Task of `TODO.md` (P1) added the same day by the work on `People:Definition` and `People:Instance` (entry below), which found that in models with `Space` objects `_resolve_targets` gave the EMS sensors keys that EnergyPlus does not create. Built on that work (`91b5bfd`, not yet merged into `master`), with the permission of the author, who decided before the implementation: detect the remainder spaces as EnergyPlus does, with a warning; make a zone with several occupant instances one target, named after the zone, with the occupancy of the zone and the PMV of its instances weighted by their occupants; and keep the names of the targets of the zones with one instance (only the sensor keys that were wrong change).
- Checked first with EnergyPlus 25.2 and 26.2 (1-day simulations of 20 variants of the sample `TestModel`, with the names read from the ESO and from the `People Internal Gains Nominal` lines of the eio; both versions give the same names, and both stop with the variant that adds a second `Space` without surfaces to a zone): assigned to a space, the instance is `<People>`, also in a zone of several spaces; assigned to a zone, `<People>` if the zone has one space and `<Space> <People>` for each space if it has several; assigned to a space list or a zone list, `<Space> <People>` for each space, also with one member. The default space of a zone without `Space` objects, also in models that have them, has the name of the zone. EnergyPlus creates `<ZONE>-REMAINDER` only when some heat transfer surfaces of a zone with `Space` objects have a Space Name and others do not (`CreateMissingSpaces` in `SurfaceGeometry.cc`: InternalMass, subsurfaces and shading surfaces do not count; checked with walls without space, which create it, and with an InternalMass without space, which does not), and the only `Space` of a zone, if it has no surfaces, does not create it either. The names do not depend on the case. The old resolver gave the names of EnergyPlus in 4 of the 13 main variants: it failed with the occupants assigned to a space or to a zone of one space, left out the zones without `Space` objects of the models that have them, and ignored the remainder spaces. `Zone People Occupant Count` (key: the zone) adds up the occupants of all the instances of a zone in 25.2 and 26.2.
- Changes:
  - `accim.utils`: new `get_energyplus_spaces()` (the spaces of each zone as EnergyPlus creates them; the remainder space comes from the Space Name of the 14 classes of heat transfer surfaces that have one, `SURFACE_OBJECTS_WITH_SPACE_NAME`) and `get_people_instances()` (the instances of the `People` and `People:Instance` objects, with the names of EnergyPlus, their space, zone and assignment). `get_people_hierarchy()`, `get_people_names_for_ems()` and `get_idf_hierarchy_with_people()` use them: they include the default and remainder spaces, and `get_people_names_for_ems()` returns the names of EnergyPlus (before, `<Space> <People>` also for the occupants of a space, and nothing for the zones without `Space` objects). `identify_variable_key_pattern()` checks `<Zone> <People>` before `<Space> <People>`, for the default spaces.
  - `_resolve_targets`: one target per occupied zone. With one instance, the target is as before (`df_key` and `ems_suffix` are the zone name for occupants assigned to a zone without `Space` objects, and `<Space> <People>` otherwise), and its sensor key is the name of the instance. With several, the target is named after the zone, its sensor key is its first instance, and its occupancy is the `Zone People Occupant Count` of the zone; the remainder spaces give a warning. The targets have four new keys: `occupancy_key`, `occupancy_variable`, `instance_keys` and `people_names`.
  - `addAccis`: `scan_zones` gives `ems_occupancy_keys` and `ems_occupancy_variables`, which `addEMSSensorsBase` uses for `Occ_count_<target>` and `<window>_Occ_count`. With one target per zone, `addForscriptSchVRFsystem` no longer creates the `ThermostatSetpoint:DualSetpoint` `<Zone> Dual SP` once per instance (`Duplicate name found` in EnergyPlus), and `ex_ac` no longer creates the actuators of the existing thermostats for the first target of each zone only (`Actuator ... = AHST_ACT_SPACE_1B_PEOPLE_BLOCK1_ZONE1 not found`).
  - aPMV setpoints: in a zone with several instances, a PMV sensor and an occupancy sensor per instance (`PMV_<zone>_<n>`, `People_Occupant_Count_<zone>_<n>`), the global variable `PMV_<zone>` and the program `average_PMV_<zone>`, called before `monitor_aPMV_<zone>`, with the average of the PMV of the instances weighted by their occupants (the simple average while the zone is unoccupied), as the PeopleAverage method of the Fanger thermostats.
  - `set_pmv_input_parameters`: each `People` object takes the value of the first target of its instances, with a warning if its targets have different values. Before, the occupants assigned to a zone of one or several spaces matched no key and did not change.
  - Parametric module: the output discovery maps the keys of the outputs of the occupants to their spaces with `get_people_instances()`.
  - Requirements and Detailed use (4.8): the occupants of the models with `Space` objects, and the names of the zones in the dictionaries of the aPMV setpoints. `tests/README.md`, `CHANGELOG.md`. In `TODO.md`, the P1 task is closed and there are two new P2 tasks (see Next step).
- Files: `accim/utils.py`, `accim/sim/apmv_setpoints.py`, `accim/sim/utils.py`, `accim/sim/accim_Base_EMS.py`, `accim/parametric_and_optimisation/main.py`, `tests/core/test_space_instance_names.py` (new), `tests/core/test_energyplus_versions.py`, `tests/core/test_people_instance.py`, `tests/README.md`, `docs/source/1_requirements.md`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`.
- Verification:
  - `tests/core/test_space_instance_names.py` (new, 27 tests with eppy-like objects, without EnergyPlus): the names of 15 assignments (one with a `People:Instance` object), the remainder spaces, the targets, the hierarchy functions, `set_pmv_input_parameters`, `scan_zones`, the occupancy sensors of `addAccis` and the EMS of the aPMV setpoints. All fail with the code of `91b5bfd` (most of them on behaviour; the rest because the new functions do not exist there). In `test_energyplus_versions.py`, a new test with EnergyPlus 26.2, skipped without it: the sample model with the occupants assigned to a space and to a zone of one space, to a zone of two spaces and to a space list, with `addAccis` (`vrf_ac`) and with aPMV setpoints in the zone of two spaces, simulated for 1 day; with the code of `91b5bfd` it stops with `Invalid Output:Variable or Output:Meter Index Key Name = SPACE 2 PEOPLE BLOCK1:ZONE2`. In `test_people_instance.py`, the test that compares whole targets includes the new keys.
  - `pytest tests/core`: 108 passed (80 before), in 3 minutes. `pytest tests/parametric_and_optimisation`: 209 passed, as before.
  - Campaign (scripts outside the repository), 1 day, Seville: the 18 variants that EnergyPlus can simulate (a 19th, with a space of one wall and no floor, stops in EnergyPlus with or without accim), with `addAccis` (`vrf_ac`, EN 16798-1 CAT 3, HVACmode 0) and with aPMV setpoints (`add_vrf_system`, `apply_apmv_setpoints`), and 8 of them with `vrf_mm` (HVACmode 2) and `ex_ac`: the 104 simulations with EnergyPlus 25.2 and 26.2 complete, with the same outcome in both versions. The severe errors are the known ones (warmup convergence and the orphaned `ZoneHVAC:IdealLoadsAirSystem` objects of the sample model) and, in the variants with a remainder space without floor, `ComputeIntSolarAbsorpFactors`. With the code of `80a33f9` (the same resolver as `91b5bfd` for `People` objects), 12 of the 54 simulations with 26.2 complete: the models without `Space` objects, the space list with one space per zone, and a zone list where the old resolver left out the zone without `Space` objects and the remainder space.
  - Occupancy and PMV of a zone with two `People` objects of different PMV and number of occupants (2 people at 200 W, and People/Area), 1 day with EnergyPlus 26.2: the zone PMV of the EMS is the weighted average of the PMV of the instances in the 144 timesteps, and the occupancy of the zone, their sum (differences of 0).
  - Regression: the output IDFs of `addAccis` (`vrf_ac`, `vrf_mm`, `ex_ac`) and of the aPMV setpoints for the sample models that work today (the OpenStudio residential unit of 25.1 and 25.2, the OpenStudio small office converted to 25.1, `TestModel` of 9.4, 9.6 and 25.1, `SF_Detached_B_min_North` of 9.6 and the small office of the case study of 25.1) are identical byte by byte to those of `91b5bfd` (16 cases, with `PYTHONHASHSEED=0`: `scan_zones` orders the zones with a `set`), and `_resolve_targets` gives the same targets as `91b5bfd` for the 29 sample IDFs of the repository (EnergyPlus 9.4 to 25.2).
  - After merging `master` (`75e1f68`, with the fixes of `TempCtrl='pmv'` and of `ComfStand=[0]` as the only standard) on 2026-10-19: `pytest tests/core`, 111 passed; `pytest tests/parametric_and_optimisation`, 209 passed. With EnergyPlus 26.2, `addAccis` with `TempCtrl='pmv'` and with `ComfStand=[0]` (`vrf_ac`) on 8 of the variants (one space per zone with the occupants in the zones and in the spaces, a zone of two spaces, space lists, a remainder space, a zone list with a zone without `Space` objects, no `Space` objects, and two `People` objects in a zone): the 16 simulations of 1 day complete, with the known severe errors.
- Next step: not changed here (see `TODO.md`): `Table` with models whose zones have several spaces, and the order of the zones of `scan_zones`, which changes from one process to another.

#### [done] `addAccis` with `ComfStand=[0]` as the only standard
- Context: Found while fixing `TempCtrl='pmv'` (see the entry below), and the author asked to fix it in the same branch. With `TempCtrl='temperature'` and `ComfStand=[0]` (Spanish CTE) as the only standard, `genIDF` stopped with `UnboundLocalError: cannot access local variable 'ComfMod_value'` (line 1389 with `vrf_ac`, line 1436 with `vrf_mm`). The branch of ComfStand 0 has no ComfMod loop, and since the SetAST refactoring (`95b695b`) it appends the lines of the comfort model with `ComfMod_value`. With another standard in the list, `ComfMod_value` kept the last value of the loops of that standard, which gives the same lines. accim 0.8.0 and 0.8.1 have it.
- Changes: the branch of ComfStand 0 of `genIDF` sets `ComfMod_value = 0`, next to the `set ComfMod = 0` it writes in `SetInputData`, with a comment. `get_SetAST_lines(0, ComfMod)` returns the same 37 lines for any ComfMod, so the output IDFs are the same as when another standard is in the list.
- Files: `accim/sim/accim_IDFgeneration.py`, `tests/core/test_addaccis_setast.py`, `CHANGELOG.md`, `TODO.md`.
- Verification:
  - `test_each_output_idf_has_the_setast_lines_of_its_comfort_model` (`tests/core/test_addaccis_setast.py`) has two new cases, `vrf_ac` and `vrf_mm` with `ComfStand=[0]`: the output IDF has the 4 base lines of `SetAST` followed by the lines of ComfStand 0. Both fail with the previous code (`UnboundLocalError` in lines 1389 and 1436). `pytest tests/core`: 69 passed (67 before). `pytest tests/parametric_and_optimisation`: 208 passed, as before.
  - Simulations with EnergyPlus 26.2 (scripts kept outside the repository; the sample `TestModel` updated to 26.2 and the same two weeks as in the entry below): the output IDFs of `ComfStand=[0]` with `vrf_ac` (HVACmode 0) and `vrf_mm` (HVACmode 2, VentCtrl 0) complete, with the same messages as the same runs with ComfStand 1 (CAT 3, ComfMod 3), except the 2 severe errors of warmup convergence of the `vrf_ac` run with ComfStand 1. No variable is read before it is set. `ACST` and `AHST` follow the setpoints of ComfStand 0 with the tolerance of 0.1 °C: 26.9 and 17.1 °C until 8:00 and from 23:00, and 24.9 and 20.1 °C in between.
- Next step: none.

#### [done] People:Definition and People:Instance objects of EnergyPlus 26.2
- Context: Task of `TODO.md` of 2026-10-18 (P2). EnergyPlus 26.2 can describe the occupants with a `People:Instance` object (name, zone, zone list, space or space list, schedules of occupancy, activity, work efficiency, clothing insulation and air velocity, and a multiplier) that references a `People:Definition` object (number of people, heat gain fractions, CO2 rate and thermal comfort models 1 to 7), instead of a `People` object. accim only read `People` objects, and since the entry below `scan_zones` stopped with a `ValueError` for the models with the new objects. The author approved the design before the implementation.
- Checked first with EnergyPlus 26.2 (1-day simulations of the sample `TestModel` updated to 26.2, with the occupants assigned to a zone, a zone list, a space, a space list, a zone list of zones with spaces, a zone of one space and a zone of two spaces, each with `People` and with `People:Instance` objects): EnergyPlus names the instances of a `People:Instance` after the `People:Instance` object, never after its `People:Definition`, with the same rules as for `People` objects (Input Output Reference, 1.14.1): `<object>` for a space or a zone of one space, and `<space> <object>` for space lists, zone lists and zones of several spaces (the default space of a zone without `Space` objects has the name of the zone, and `<zone>-Remainder` gets the surfaces of a zone with spaces that have no space). The outputs that the EMS sensors of accim read (`People Occupant Count`, `Zone Thermal Comfort Fanger Model PMV` and the running mean outdoor temperatures of the ASHRAE 55 and CEN 15251 adaptive models) have those names when the thermal comfort models are in the `People:Definition`.
- Changes:
  - `accim.utils`: new `get_people_objects()` (the `People` objects and then the `People:Instance` objects; only the `People` objects with the IDDs before 26.2), `is_people_instance()` and `get_people_definition()`.
  - `_resolve_targets` reads both kinds of objects, with the same naming logic as before, so `scan_zones` (occupied zones, `ems_objs_key`) and the EMS sensors of `addAccis` (RMOT, PMOT, `Occ_count_<zone>`, `<window>_Occ_count`) and of `apply_apmv_setpoints` use the names of the instances; `accim_Base_EMS.py` does not change.
  - `scan_zones` accepts the models with `People:Instance` objects, and stops with a `ValueError` when the model has neither `People` nor `People:Instance` objects.
  - `setComfFieldsPeople`: the `People` objects as before. The `People:Definition` objects referenced by the `People:Instance` objects get, in place, AdaptiveASH55 and AdaptiveCEN15251 as models 1 and 2, Fanger as model 3 with `TempCtrl='pmv'` (else empty), and models 4 to 7 empty, as the `People` objects it creates again; a `People:Definition` that no instance references does not change, and a missing one stops with a `ValueError`. Its final `del ppl, firstpeopleobject` stopped with `UnboundLocalError` without `People` objects.
  - aPMV: `set_pmv_input_parameters` sets the schedules in the `People:Instance` objects and the Fanger model in their `People:Definition`; `set_zones_always_occupied` also changes the `People:Instance` objects.
  - The other readers of `People` objects: `get_people_hierarchy` (and so `get_people_names_for_ems`), `get_idf_hierarchy_with_people`, `set_occupancy_to_always`, `apply_heating_activation_time_sch` (`chile_funcs`), the occupied spaces of `Table` and `AnalysisMixin._resolve_occupied_zone_names` (floor area with `mode='occupied'` in the parametric module, which was 0 for these models).
  - Requirements (the limitation is gone), Detailed use (the comfort models and the PMV inputs of the `People:Instance` objects), `tests/README.md`, `CHANGELOG.md`, `TODO.md`.
- Files: `accim/utils.py`, `accim/sim/apmv_setpoints.py`, `accim/sim/utils.py`, `accim/sim/accim_Base.py`, `accim/sim/chile_funcs.py`, `accim/data/postprocessing/main.py`, `accim/parametric_and_optimisation/analysis.py`, `tests/core/test_people_instance.py` (new), `tests/core/test_energyplus_versions.py`, `tests/parametric_and_optimisation/test_analysis_floor_area.py`, `tests/README.md`, `docs/source/1_requirements.md`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `TODO.md`.
- Verification:
  - `tests/core/test_people_instance.py` (new, 13 tests with eppy-like objects, without EnergyPlus): `get_people_objects`, `get_people_definition`, `_resolve_targets` with zones and with a zone list, `scan_zones`, `setComfFieldsPeople`, `set_pmv_input_parameters`, the always-occupied functions and the hierarchy functions. With the code of the previous commit the module does not import; with only the three new functions of `accim.utils` added to that code, 10 tests fail (the other 3 test those functions). In `tests/parametric_and_optimisation/test_analysis_floor_area.py`, a new test of the occupied floor area of a model with `People:Instance` objects (0 with the previous code).
  - `tests/core/test_energyplus_versions.py`: two new tests with EnergyPlus 26.2, skipped without it, which fail with the code of the previous commit (the `ValueError` of `scan_zones`): the sample model with `People` objects and the same model with `People:Definition` + `People:Instance` pairs, with `addAccis` (`vrf_mm`) and with aPMV setpoints (`add_vrf_system`, `apply_apmv_setpoints`, `set_pmv_input_parameters`), simulated for 1 summer day, give the same EMS sensors and the same hourly results (identical CSV files). The test that expected the `ValueError` is removed. `_run_in_new_process` gives the new process the repository in `PYTHONPATH`: before, it imported the installed accim, and the editable installation of the author points to `D:\Python\accim`, so the tests run from a worktree tested the code of the main checkout.
  - `pytest tests/core`: 80 passed (66 before: 13 new, 2 new with EnergyPlus 26.2, 1 removed), in 3 minutes. `pytest tests/parametric_and_optimisation`: 209 passed (208 before).
  - Campaign with EnergyPlus 26.2 (scripts outside the repository), Seville, whole year: the sample `TestModel` updated to 26.2 with `People` objects; the same model with `People:Definition` + `People:Instance` pairs; the same with one `People:Definition` shared by both instances; and a variant with one `People` object (and one `People:Instance`) assigned to a `ZoneList` of both zones. For each, `addAccis` with `vrf_ac` (EN 16798-1 CAT 3, and ASHRAE 55 CAT 80), `vrf_mm` (HVACmode 2, VentCtrl 0) and the custom model (`ComfStand=99`), and aPMV setpoints. The 25 simulations complete. The 15 with the new objects give the same hourly CSV files as their model with `People` objects (identical, 8760 rows and 41 to 97 columns), the same `.err` files apart from the times, and output IDFs that only differ in the occupant objects. The severe errors are the known ones (warmup convergence and orphaned `ZoneHVAC:IdealLoadsAirSystem` objects), the same with `People` objects.
  - `addAccis(TempCtrl='pmv')` (`vrf_ac`), checked after merging its fix (`81903b8`, see its entry below): the same five models, simulated for the whole year with EnergyPlus 26.2, complete, and those with the new objects give the same hourly CSV files as their model with `People` objects (identical, 8760 rows and 92 columns), the same `.err` files and output IDFs that only differ in the occupant objects. The `People:Definition` objects get AdaptiveASH55, AdaptiveCEN15251 and Fanger as models 1 to 3. After the merge, `pytest tests/core`: 81 passed; `pytest tests/parametric_and_optimisation`: 209 passed.
- Next step: the names of the EMS sensors in models with `Space` objects, a problem found here that also affects `People` objects (new P1 task in `TODO.md`). accim does not convert `People` objects into the new objects.

#### [done] `addAccis(TempCtrl='pmv')` generates the output IDFs again
- Context: Task of `TODO.md`, found while checking EnergyPlus 26.2 (see the entry below). With `TempCtrl='pmv'`, `genIDF` stopped with `UnboundLocalError: cannot access local variable 'ComfStand_value'` with any version of EnergyPlus, before saving any output IDF. The SetAST refactoring (`95b695b`, 2026-05-04) made the PMV branch append the lines of a comfort model with `ComfStand_value` and `ComfMod_value`, which only exist in the loops of the temperature branch, and `dd116ea` kept them in the call to `replace_SetAST_dynamic_lines`. accim 0.8.0 and 0.8.1 have it; in 0.7.7, the PMV branch did not change `SetAST`.
- Changes: the PMV branch of `genIDF` no longer calls `replace_SetAST_dynamic_lines`, so `SetAST` keeps its 4 base lines (`SetpointAcc`, `m`, `n` and `run SetAST_Master`); a comment says why. Reasons:
  - Each occupied zone of a PMV IDF has a `ZoneControl:Thermostat:ThermalComfort` with a `ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint` (PMV -0.5 and 0.5, control type 4 all year). According to the Input Output Reference of EnergyPlus 25.2, a thermal comfort control with a non-zero control type overrides the `ZoneControl:Thermostat` of the zone, whose setpoint schedules the EMS sets to `AHST` and `ACST`.
  - The PMV IDF has no comfort model (`[CS_PMV[CA_X[CM_X`): the PMV branch only writes `set HVACmode = 0` in `SetInputData`, and the `ComfStand`, `CAT` and `ComfMod` arguments are not used.
  - `run SetAST_Master` still sets `ACST` and `AHST` with the default comfort model of `SetInputData` (ComfStand 1, CAT 1, ComfMod 2). Only `ApplyAST_<zone>`, `SetASTnoTol` and the programs that count comfort hours read them, and they are set before they are read, which EnergyPlus 26.1 and later require. 0.7.7 did the same with the monolithic `SetAST`.
- Files: `accim/sim/accim_IDFgeneration.py`, `tests/core/test_addaccis_setast.py`, `CHANGELOG.md`, `TODO.md`.
- Verification:
  - New test `test_pmv_output_idf_has_only_the_base_lines_of_setast` in `tests/core/test_addaccis_setast.py`: `addAccis` with `TempCtrl='pmv'` on the sample `TestModel` (EnergyPlus 25.1) saves one output IDF, `TestModel[CS_PMV[CA_X[CM_X[HM_0[VC_X[VO_X[MT_X[MW_X[AT_X[NS_X.idf`, removes the `_pymod` IDF, and the output IDF has the 4 base lines of `SetAST` and the Fanger thermostats of the 2 zones. It fails with the previous code (`UnboundLocalError` in line 1677). `pytest tests/core`: 67 passed (66 before). `pytest tests/parametric_and_optimisation`: 208 passed, as before.
  - Simulations (scripts kept outside the repository): the sample `TestModel` updated to 25.2 and 26.2 with `update_idf_version`; `addAccis` (`vrf_ac`, `Output_type='standard'`, hourly) with `TempCtrl='pmv'` and, as reference, with `TempCtrl='temperature'` (ComfStand 1, CAT 3, ComfMod 3); only the RunPeriod changed, to 1-7 January and 1-7 July (two environments); Seville. The 4 simulations complete. With both versions, the PMV IDF has 17 warnings and 2 severe errors (the orphaned `ZoneHVAC:IdealLoadsAirSystem` objects), and the temperature IDF the same ones plus 2 severe errors of warmup convergence in January. No message appears only in the PMV run, and EnergyPlus 26.2 finds no variable read before it is set. `ACST` and `AHST` have values in every hour of the PMV run.
  - A copy of the PMV IDF with setpoint outputs (26.2): the comfort control type is 4 and the PMV setpoints are -0.5 and 0.5 in every hour, and the thermostat setpoints come from the Fanger control, not from the schedules of `AHST` and `ACST` (zone 1, occupied hours: cooling setpoint 23.9 °C on average against an `ACST` of 27.2 °C).
- Next step: `genIDF` also stops with `UnboundLocalError` (`ComfMod_value`) when `ComfStand=[0]` is the only standard of a temperature run (new task in `TODO.md`; not changed here). Seen and not investigated: in the PMV runs, the hourly PMV of the occupied hours is above 0.55 in 80 and 65 of 120 hours (zones 1 and 2; up to 0.75 in January and 1.09 in July), with the zone air above the Fanger cooling setpoint while the VRF indoor units deliver 13-14 kW (autosized at 1.2 MW). This does not depend on `SetAST`.

#### [done] EnergyPlus 26.1 and 26.2
- Context: The author installed EnergyPlus 26.2 (`C:\EnergyPlusV26-2-0`) and asked to update accim to use it (task of `TODO.md` of 2026-10-17). EnergyPlus 26.1 is not installed, but the installation of 26.2 has the IDDs of 25.2, 26.1 and 26.2 and the transition programs: both versions were checked against the IDD, and only 26.2 was simulated. EnergyPlus 25.2 was used as reference.
- Changes:
  - `'26.1'` and `'26.2'` in `accim.lists` (`fullEPversionsList`, `epvers_space_objs`), `accim.sim.lists`, the list of `accis_single_idf_funcs.addAccis` (it rejected the IDFs of 26.x even with `EnergyPlus_version=None`, so the parametric module could not use them), `get_idd_path_from_ep_version` and the ReadVarsESO search of `read_eso_using_readvarseso` (26.2 and 26.1 first). The prompts, messages and docstrings say 9.1 to 26.2.
  - EMS: new program `InitASTvariables`, called at `BeginNewEnvironment` (`addEMSProgramsBase`, `addEMSPCMBase`), which sets `m`, `n`, `ACSTnoTol` and `AHSTnoTol` to 0. In each timestep, `SetComfTemp` reads `m` and `n` (custom model, `ComfStand=99`) and `CountHours_<zone>` reads `ACSTnoTol` and `AHSTnoTol` before `SetAST` and `SetASTnoTol` set them. Since EnergyPlus 26.1 (NatLabRockies/EnergyPlus#11409, followed in 26.2 by NatLabRockies/EnergyPlus#11551), the variables read before they are set during the setup of the simulation are reset before each environment, and reading them again before they are set is a fatal error; before, they kept the value of the previous pass. With EnergyPlus 26.2, the custom model stopped in the first timestep with "Variable = 'N' used in expression has not been initialized", in `addAccis` and in the parametric module. `ACSTnoTol` and `AHSTnoTol` are only read when the running mean outdoor temperature is within the applicability limits, which did not happen during the setup in the models checked, but could with a lower limit of 0 or less. `ComfTemp` is only read by its output variable, and the first timestep of an environment is a warmup timestep, so the results do not change.
  - `scan_zones` stops with a `ValueError` when the model has no People objects (before, `UnboundLocalError` in `setComfFieldsPeople`), with its own message when the model has `People:Definition` and `People:Instance` objects, new in EnergyPlus 26.2, which accim does not support.
  - README, Requirements (with the limitation of `People:Definition`/`People:Instance`), Detailed use, Troubleshooting, `tests/README.md`, `CHANGELOG.md`.
- Files: `accim/lists.py`, `accim/sim/lists.py`, `accim/utils.py`, `accim/run/run.py`, `accim/sim/accim_Main.py`, `accim/sim/accis.py`, `accim/sim/accis_single_idf.py`, `accim/sim/accis_single_idf_funcs.py`, `accim/sim/accim_Base_EMS.py`, `accim/sim/utils.py`, `tests/core/test_energyplus_versions.py`, `tests/README.md`, `README.md`, `docs/source/1_requirements.md`, `docs/source/4_detailed use.md`, `docs/source/5_troubleshooting.md`, `accim/sample_files/jupyter_notebooks/addAccis/using_addAccis.ipynb` and `full_example_IBPSA/full_example_IBPSA.ipynb` (text of the prompt), `CHANGELOG.md`, `TODO.md`.
- Verification:
  - Transitions: the Rules and OutputChanges files of 25.2 to 26.1 and 26.1 to 26.2, and a field-by-field comparison of the three IDDs for the classes accim creates or reads (about 180). 25.2 to 26.1: only the PIU air terminals lose "Reheat Coil Air Inlet Node Name" (the resolver of `ex_*` reads outlet nodes by field name). 26.1 to 26.2: `Space` gets "Construction Assignment Set Name" before its tags and `Building` one at the end, `Material` and `Material:NoMass` get inside-face absorptances, `FenestrationSurface:Detailed` gets new surface types (accim finds windows by the names of the AirflowNetwork openings or by the ZoneVentilation objects, not by surface type), `ZoneControl:Humidistat` renames two fields and `Coil:Cooling:DX:CurveFit:OperatingMode` gets one (accim creates neither), and there are 22 new classes, among them `People:Definition` and `People:Instance`. Only some Refrigeration report variables are renamed, none read by accim.
  - `pytest tests/core`: 66 passed (46 before), in 2 minutes. The new tests of the lists, `addAccis`, `accis_single_idf_funcs.addAccis`, `runEp`, ReadVarsESO, `scan_zones` and `addEMSPCMBase` fail with the code of the previous commit (the test of the version corrected in the prompt loops there). Two tests need EnergyPlus 26.2 and skip without it: `addAccis` on the sample `TestModel` updated to 26.2, and a 1-day simulation of its custom model with EnergyPlus 26.2, which stops with the code of the previous commit ("has not been initialized"). `pytest tests/parametric_and_optimisation`: 208 passed, as before.
  - Campaign with EnergyPlus 25.2 and 26.2 (scripts kept outside the repository): `TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510` (`vrf_ac` with ComfStand 1 and 2 and ComfMod 0 and 3; `vrf_mm` with HVACmode 1 and 2 and VentCtrl 0 and 1), `OSM_SmallOffice_exHVAC_V2320` (`ex_ac`) and `TestModel_ExistingHVAC_PTAC_V950` (`ex_mm`), updated with `update_idf_version`, `addAccis` with `'auto'`, `runEp` with `'auto'`, Seville, whole year. The 10 simulations of each version complete, with the same number of warnings and severe errors (orphaned `ZoneHVAC:IdealLoadsAirSystem` objects and warmup convergence, also in 25.2); the sums of the columns of the hourly CSV files differ by 0.003 % at most; `Table` (runperiod, building level) gives the same values, and `read_eso_using_readvarseso` finds ReadVarsESO of 26.2. With `InitASTvariables`, the results of 26.2 are the same as before it, and those of 25.2 differ by 1e-16.
  - Custom model (`ComfStand=99`): with 25.2 it completes; with 26.2 it stopped before `InitASTvariables` (with and without design days) and completes after it. aPMV setpoints (`add_vrf_system`, `apply_apmv_setpoints`): they complete with 25.2 and 26.2, with the same errors and warnings, without changes in accim. Short parametric run (`ParametricSimulation`, custom model, 4 simulations of the sample residential model, Seville, `reduce_runtime`): with 26.2 it failed before `InitASTvariables`; after it, the results differ from those of 25.2 by 0.007 % at most (cooling electricity) and those of 25.2 do not change.
  - A static check of the order of the EMS programs (variables read before any line of an earlier program sets them, in all branches) on the generated IDFs found only `m`, `n`, `ACSTnoTol` and `AHSTnoTol`, and none after the change.
- Next step: not checked or not changed here (see `TODO.md`): `addAccis(TempCtrl='pmv')` stops with `UnboundLocalError` in `genIDF` with any version of EnergyPlus; the `People:Definition` and `People:Instance` objects of 26.2 are not supported; EnergyPlus 26.1 was not simulated. The executed copies of the How-to notebooks in `docs/source/jupyter_notebooks` still show the prompt "9.1 to 25.2" until they run again. The transition program from 24.2 to 25.1 of the installation of 26.2 stopped once with a segmentation fault while two conversions ran at the same time; run again, it worked.

### 2026-10-17
#### [done] Release 0.8.1: `pulp<4`
- Context: In the clean install of 0.8.0 from PyPI, pip installed PuLP 4, and `accim.parametric_and_optimisation` did not import (see "Release 0.8.0" below). The author asked to add `pulp<4` to `install_requires`, bump the version to 0.8.1 and publish it like 0.8.0.
- Changes: `setup.py`: `'pulp<4'` in `install_requires`, with a comment on why. `__version__` is 0.8.1. `CHANGELOG.md`: section 0.8.1 (Fixed). `docs/source/5_troubleshooting.md`: the error `No module named 'pulp.apis.cplex_api'`, and `pip install "pulp<4"` for 0.8.0. Release commit `a40b7e1`, with the lightweight tag `v0.8.1`; only that tag was pushed. Uploaded to TestPyPI and then to PyPI. GitHub release "Version v0.8.1", with an installation note, the CHANGELOG section, a link to the v0.8.0 release and the three files of `dist/`. The PuLP item of `TODO.md` is closed.
- Files: `setup.py`, `accim/__init__.py`, `CHANGELOG.md`, `docs/source/5_troubleshooting.md`, `TODO.md`.
- Verification: `pytest tests/core/ tests/parametric_and_optimisation/`: 254 passed. Wheel metadata: `Requires-Dist: pulp<4`, extra `samples` pinned to `accim-samples==0.8.1`; samples wheel pinned to `accim==0.8.1`, with 133 files. `twine check --strict` passed. Before the upload, `pip install --find-links dist "accim[samples]==0.8.1"` in a clean venv (dependencies from PyPI) installed PuLP 3.3.2, and `ParametricSimulation`, `OptimisationSimulation`, `rename_epw_files` and `accim.sim` imported; `pip check` found no problems. From PyPI, in a clean venv without pip's cache, `pip install "accim[samples]==0.8.1"` installs accim 0.8.1, accim-samples 0.8.1 (133 sample files) and PuLP 3.3.2. The same imports work, and `pip check` finds no problems. Until about 3 minutes after the upload, pip did not see 0.8.1, as happened with 0.8.0. Read the Docs built `latest` and `master` from `a40b7e1` without errors. Both show "accim 0.8.1 documentation", and the Troubleshooting page has the PuLP error. The build of `master` for `223c544` was cancelled because the push of `a40b7e1` came after it.
- Read the Docs versions: after the author logged in, `v0.7.7` and `v0.8.0` were activated, and then `v0.8.1` from the dashboard (Edit version → Active). Its first build passed. `/en/v0.8.0/` shows "accim 0.8.0 documentation", and `/en/v0.8.1/` and `/en/master/` show "accim 0.8.1 documentation".
- Next step: none for the release. The executed notebooks of the documentation still print `ACCIM v0.7.8` in their saved outputs.

#### [done] Release 0.8.0: PyPI, GitHub and Read the Docs
- Context: The author asked to publish accim on PyPI as v0.8.0, with Read the Docs showing 0.8.0 and a release on GitHub. PyPI had 0.7.7, and 0.7.8 was never published, so 0.8.0 is the first version with the sample files in `accim-samples`.
- Changes: `__version__` is 0.8.0. `CHANGELOG.md`: the Unreleased section becomes 0.8.0 (2026-10-17), with the link references and a note on upgrading from 0.7.7 without losing the sample files. The texts that said 0.7.8 now say 0.8.0: two transcripts in `docs/source/4_detailed use.md`, `docs/source/5_troubleshooting.md`, the `versionadded` of `accim/parametric_and_optimisation/__init__.py` and two CHANGELOG items. `README.md`: sections 2.2.7 and 2.2.8 removed, as the author left them in the working copy. The test `test_resolve_subplot_orders_custom_missing_dimension_raises` was removed (`119abec`): it expected an error for partial custom subplot orders, which `f1e6bdc` made valid on purpose and `test_subplot_ordering_utils.py` checks. Release commit `cb76d00`, with the lightweight tag `v0.8.0` like the earlier version tags; only this tag was pushed. `dist_build_package.bat` built both distributions, and `packaging/release.py upload` uploaded them to TestPyPI and then to PyPI. GitHub release "Version v0.8.0", with an installation note, the CHANGELOG section and the three files of `dist/`.
- Files: `accim/__init__.py`, `accim/parametric_and_optimisation/__init__.py`, `CHANGELOG.md`, `README.md`, `docs/source/4_detailed use.md`, `docs/source/5_troubleshooting.md`, `tests/parametric_and_optimisation/test_subplot_ordering.py`.
- Verification: `pytest tests/core/ tests/parametric_and_optimisation/`: 254 passed and 1 failed (the stale test); after its removal, the subplot ordering tests pass. Core wheel: 0.5 MB, without `sample_files`, with `Requires-Dist: geopy` and the extra `samples` pinned to `accim-samples==0.8.0`. Samples wheel: 21.4 MB, 133 files, pinned to `accim==0.8.0`. `twine check --strict` passed. From TestPyPI, in a clean venv, `pip install --dry-run "accim[samples]==0.8.0"` resolves accim 0.8.0 and accim-samples 0.8.0. Run it from a folder without `accim.egg-info`: from the repository root, pip takes the development install of the author. From PyPI, in a clean venv (Python 3.14, without pip's cache), `pip install "accim[samples]==0.8.0"` installs accim 0.8.0 and accim-samples 0.8.0 (133 sample files), and `pip check` finds no problems. `rename_epw_files` and `accim.sim` import, but `from accim.parametric_and_optimisation import ...` fails with `ModuleNotFoundError: No module named 'pulp.apis.cplex_api'`. pip installs PuLP 4.0.1 (released on 2026-10-14; 4.0.0 on 2026-09-25), which renamed `pulp.apis.cplex_api` and the other `*_api` modules, and `pyehub` (a dependency of besos) imports them in `pylp/problem.py`. With `pulp<4` (3.3.2) the module imports. The author's Python has PuLP 3.3.0, so the tests did not see it. The first install from PyPI, a few minutes after the upload, failed with "No matching distribution found for accim==0.8.0": the CDN still served the old index page of `accim`. `curl` saw 0.8.0 first, and pip a few minutes later. Read the Docs built `latest` and `master` from `cb76d00` without errors (about 4.5 minutes each), and both pages show "accim 0.8.0 documentation".
- Next step: release 0.8.1 with `pulp<4` in `install_requires` (see `TODO.md`); until then, `pip install "pulp<4"`. Activate the version `v0.8.0` in Read the Docs (it needs the author's login; `v0.7.7` was never activated either). The executed notebooks in `docs/source/jupyter_notebooks` still print `ACCIM v0.7.8` in their saved outputs, because they ran before the version change.

#### [done] Branches merged into `master` and deleted
- Context: The author asked to merge every branch into `master` and delete it, except `refactor/sim-v1`, which holds the old refactoring towards accim 1.0 and is kept for a later review (new item in `TODO.md`).
- Changes: PRs #6 to #11 merged in this order: #6 code fixes; #7, #8 and #9 the pages of the parametric notebooks and the order of the hourly columns; #10 the How-to notebooks; #11 the removal of the old `full_example`. The conflicts of #10 and #11 in `DEVLOG.md` and `notes/work-log.md` (entries added in the same place) were resolved by keeping both entries. #10 removed the data files of the How-to pages from `docs/source/jupyter_notebooks`, so two tests of #6 that read them (`tests/core/test_rename_epw_files.py`, `tests/core/test_table_time_plot.py`) now read the same files from `accim/sample_files/jupyter_notebooks`, and skip if the sample files are missing.
- Files: `TODO.md`, `tests/core/test_rename_epw_files.py`, `tests/core/test_table_time_plot.py`, `DEVLOG.md`.
- Verification: `pytest tests/core tests/parametric_and_optimisation`: all pass except `test_subplot_ordering.py::test_resolve_subplot_orders_custom_missing_dimension_raises`, which already failed before. Sphinx html build of the merged `master`: no warnings from the pages (47 from docstrings, as before).
- Not merged: `feat/comfort-metrics-experiment-api` and `codex/paper-simple-energy`, which add paper experiment code and documents (the first one brings back the Spanish description of the module for the paper, removed on 2026-10-16; the second adds agent validation reports in Spanish). The author chose to archive them: tags `archive/feat-comfort-metrics-experiment-api` (also on GitHub) and `archive/codex-paper-simple-energy` (local only, never published); both branches and the Codex worktree were deleted.
- Next step: review `refactor/sim-v1` and the two archived tags (items in `TODO.md`).

### 2026-10-16
#### [done] Order of the hourly columns and room for the suptitles of the faceted plots; pages of tutorial 09 and wf1-wf5 run again
- Context: The entry below (pages of tutorials 00-02, 04-10 and wf1-wf3) found two issues of `accim.parametric_and_optimisation` that show on the documentation pages. `_attach_hourly_outputs_from_simulation_files` (`main.py`) collected the names of the hourly columns in a `set`, so their order changed from one Python process to the next (string hash randomisation): the list printed by `get_hourly_df_parametric` and `get_hourly_df_optimisation` (wf1, wf2, wf4, tutorial 09) and the order and colours of the series of `plot_hourly_scatter` (wf2). The suptitle of `plot_categorical_boxplots` overlapped the facet titles (tutorial 09, wf2): `subplots_adjust(top=0.9)` kept a tenth of the figure height for it, too little for one row of facets 3.6 to 4 inches high. `plot_parametric_scatter`, `plot_parametric_lines`, `plot_parametric_distributions` and `plot_parametric_ecdf` did the same (overlap in the five line plots of wf3, suptitle squeezed between the facet titles in the scatter plots of wf2, wf4 and wf5).
- Changes: a dict keeps the order of the files, or of `output_columns`. The new helper `PlottingMixin._set_grid_suptitle` adds the suptitle and calls `FacetGrid.tight_layout`, which reserves its height and keeps the room of seaborn's legend; the five methods use it, and `plot_categorical_boxplots` applies `subplots_right` after it when it draws its combined highlight legend. `tight_layout` also recomputes the other margins, so the figures with a legend outside the axes get a wider plot area: seaborn widens the figure for the legend after its own layout, which left an empty left margin that `bbox_inches='tight'` cropped (wf1 scatter: plot area 3.6 instead of 2.6 inches wide). Two entries in `CHANGELOG.md` (Fixed). Tutorial 09 and wf1-wf5 run again and exported.
- Files: `accim/parametric_and_optimisation/main.py`, `accim/parametric_and_optimisation/plotting.py`, `tests/parametric_and_optimisation/test_hourly_parametric_public_api.py`, `tests/parametric_and_optimisation/test_plotting_parametric_new_methods.py`, `CHANGELOG.md`, `DEVLOG.md`, and the pages of 09 and wf1-wf5 in `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/`.
- Verification: 9 new tests, which fail with the old code: the order of the hourly columns from the CSV files and from `output_columns` (parametric and optimisation), the gap between the suptitle and the facet titles of the five methods, and `subplots_right` with `highlight_dict`. `pytest tests/parametric_and_optimisation tests/core`: 254 passed; only `test_resolve_subplot_orders_custom_missing_dimension_raises` fails, as before. Run with `docs/prepare_parametric_notebooks.py run --only 09 wf1 wf2 wf3 wf4 wf5` against `4e50053` (`git archive`, first in `PYTHONPATH`), in a new run folder with copies of the results of tutorials 02 and 07 of the entry below, so tutorial 09 reads the same results as the pages of 02 and 07: 1274 s (09 23 s, wf1 160 s, wf2 371 s, wf3 68 s, wf4 447 s, wf5 205 s), no errors. Exported with `export`, with the run folder of the entry below as a second `--executed-dir` (the results of 02 and 07 print its path): no personal paths. The pages list the hourly columns in the order of the files or of `output_columns`, and no suptitle overlaps the facet titles. Compared with the previous pages once object addresses, timestamps and BESOS folder names are masked: tutorial 09 and wf2-wf5 have the same text outputs except the lists of hourly columns (wf2, wf4), the order of the lines of parallel processes and warnings, and the part of the long logs that `export` keeps; the figures that change are those of the five methods, those of `plot_hourly_scatter` in wf2 and the points of the boxplots (random jitter). wf4 and wf5 evaluate the same solutions as before (same seed; the energy differs by at most 3e-5 J), with the rows of the optimisation in another order (parallel evaluation), so the comfort screening of wf4 gives the same best solution with another index (1 -> 7) and a few pixels of its MCDM, parallel-coordinates and m-n filter figures change. wf1 draws its sample without a seed.
- Next step: merge after PR #8.

#### [done] Documentation pages of tutorials 00-02 and 04-10, wf1, wf2 and wf3 run and exported again
- Context: The executed copies of these 13 notebooks in `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/` ran on 2026-10-15, before `ea4392d` and PR #6. All but tutorial 09 printed the old messages of `reduce_runtime` ("... days" for the timesteps per hour and the maximum figures in shadow overlap), and all but tutorial 09 and wf3 the old "Full example" link of `addAccis` (`full_example/full_example.html`, a page that does not exist). Tutorial 09 showed the seaborn FutureWarning of `plot_categorical_boxplots` fixed in `ea4392d`.
- Changes: the 13 notebooks run again with `docs/prepare_parametric_notebooks.py run --only 00 01 02 04 05 06 07 08 09 10 wf1 wf2 wf3` and exported with `export`. The pages print the current messages of `reduce_runtime`, the link to `full_example_IBPSA`, and the NSGA-II estimate of tutorials 07 and 08 as "4 initial + 1 x 4 offspring" (`ea4392d`); tutorial 09 no longer shows the FutureWarning. The notebooks without random draws (tutorials 02, 04 and 06, wf2 and wf3: full sets and a custom plan) give the same results: their text outputs are the same once object addresses, timestamps and the random names of the BESOS folders are masked, and the 7 figures of wf3 are byte-identical. The other notebooks draw without a seed (`sampling_lhs`, `sampling_sobol` and `sampling_morris` in tutorials 00, 01 and 05 and in wf1; NSGA-II in tutorials 07 and 08), so their values change on every run; tutorials 09 and 10 read the results of 02 and 07 and change with 07 (9 non-dominated solutions instead of 10, so 78,840 hourly rows instead of 87,600 in 09, and other compromise solutions in 10). Other differences, not caused by the code: the "Baseline file count" (it counts the files of the run folder, which now holds `prepare_parametric_notebooks_run.json` and no results of tutorial 03; the old tutorial 05 ran in a folder with an earlier run of it, so its two Morris files were not listed as new), the line numbers of two warnings (`main.py` and `apmv_setpoints.py`, edited in PR #6), the points of the boxplots and violins with `show_points=True` (random jitter), and the part of the long logs that `export` keeps (the kernel splits the output into chunks differently).
- Found: `_attach_hourly_outputs_from_simulation_files` (`accim/parametric_and_optimisation/main.py`) collects the names of the hourly columns in a `set`, so their order changes from one Python process to the next (string hash randomisation). wf1 and wf2 now list the hourly columns in another order, and the `plot_hourly_scatter` figures of wf2 (against the running mean outdoor temperature) show the same points with the series in another order and other colours. The title of `plot_categorical_boxplots` overlaps the facet titles (tutorial 09, wf2), as before. Neither changed.
- Files: the 13 pages in `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/`, `DEVLOG.md`.
- Verification: run against accim `656ff8a` (PR #6), extracted with `git archive` and first in `PYTHONPATH`, in a new run folder: 1226 s in total (tutorials 578 s, wf1 168 s, wf2 372 s, wf3 108 s), with no errors. `export` checked that the executed copies have the code of the notebooks and no errors, and found no personal paths. No page of the section prints "days" for the timesteps per hour or the maximum figures in shadow overlap, or the link `full_example/full_example.html`.
- Next step: keep the order of the hourly columns in `_attach_hourly_outputs_from_simulation_files` (for example with `dict.fromkeys`), then run wf1 and wf2 again.

#### [done] Documentation pages of tutorial 03, wf4 and wf5 run and exported again
- Context: The executed copies of `wf4` and `wf5` in `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/` ran before `ea4392d`, so their MCDM figures and summaries labelled the temperature objective in kWh/m2. Tutorial 03 creates `ParametricSimulation(parameters_type="apmv setpoints")` without `bypass_addAccis`, so it applies the defaults of `apply_apmv_setpoints`, which PR #6 changed. Both pages were tasks in `TODO.md`.
- Changes: tutorial 03, `wf4` and `wf5` run again with `docs/prepare_parametric_notebooks.py run --only 03 wf4 wf5` and exported with `export`. The MCDM figures and summaries of `wf4` and `wf5` show the temperature objective without kWh/m2 (`Annual mean operative temperature FLOOR_1_ZONE=23.1`); the three pages print the current messages of `reduce_runtime` (without "days"), and `wf4` and `wf5` the NSGA-II estimate as "20 initial + 2 x 20 offspring". The results are the same as before. `wf4` and `wf5` reproduce theirs exactly with the same seed. Those of tutorial 03 do not change: the cooling season only chooses between the cooling and heating adaptive coefficients and tolerances, and in tutorial 03 they are equal (its `Adaptive coefficient` parameter sets both coefficients, and the default tolerances are the same in both seasons), while its `PMV setpoint` parameter replaces the default setpoints; so the new season (121-274, written in the model) has no effect on its simulations.
- Files: `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/03_parametric_apmv_setpoints.ipynb`, `wf4_optimisationsimulation_accim_custom_model.ipynb`, `wf5_optimisationsimulation_apmv_setpoints.ipynb`, `TODO.md`, `DEVLOG.md`.
- Verification: run against accim `656ff8a` (PR #6), extracted with `git archive` and first in `PYTHONPATH`: tutorial 03 (59 s), `wf4` (434 s) and `wf5` (184 s), with no errors. `export` checked that the executed copies have the code of the notebooks and no errors, and found no personal paths. In the MCDM figures of `wf4` and `wf5`, the y axis reads "Annual mean operative temperature FLOOR_1_ZONE" (before, "... (kWh/m2)").
- Next step: 12 other pages still print the old messages of `reduce_runtime` ("... days"), and 11 of them the old "Full example" link of `addAccis` (fixed in PR #6); refreshing them means running those notebooks again (about 20 min). The x axis of the MCDM figure repeats the unit of the energy objective ("Electricity:HVAC_kWh/m2 (kWh/m2)"); not changed.

#### [done] Code fixes from the documentation review and the How-to notebooks
- Context: The documentation review of 2026-10-16 (report kept outside the repository) listed code issues and left them untouched; the author approved fixing them, and also three bugs found by the session that refreshes the How-to notebooks (`rename_epw_files` with EPW files without a scenario, `SetAST` of `genIDF` with several output IDFs, and `modifyAccis`). The paper campaign (`campaign_v03`) is not affected: its IDFs are of EnergyPlus 9.4, it goes through `accis_single_idf_funcs.addAccis` with `EnergyPlus_version=None` and gives the aPMV values explicitly with `bypass_addAccis=True`, and it does not use `runEp`, `removefiles`, `Table.time_plot`, `rename_epw_files`, `genIDF` or `modifyAccis` (the `SetAST` of its evaluated IDFs is correct).
- Changes: EnergyPlus 25.2 in `accim.lists`, `accim.sim.lists`, `get_idd_path_from_ep_version`, the ReadVarsESO search of `read_eso_using_readvarseso`, the prompts, messages and docstrings; `runEp` with `'auto'` (`get_iddfile_from_idfs`, which reads the Version object of the IDFs) and with a version corrected in the prompt; `'auto'` in `accis_single_idf` and `accis_single_idf_funcs`; `geopy` in `install_requires` and imported only to geolocate (`import_geopy`), and no longer mocked in `docs/source/conf.py`; `pd.isna` and missing columns in the scenario and year checks of `rename_epw_files`; defaults of `apply_apmv_setpoints` (0.5/-0.5, cooling season 121-274); `replace_SetAST_dynamic_lines` in the seven branches of `genIDF` and in `accis_single_idf.addAccis.modifyAccis`; `modifyAccis` of `accis_single_idf_funcs` keeps `set m` and `set n`; `removefiles` only deletes the simulation files of `runEp`; `Table.time_plot` with pandas 3; the link to the full example; `SupplyAirTempInputMethod` not needed with `ex_*`; `SetpointAcc` 10000 when omitted in the prompts; "sample_EPWs" texts. The documentation (Detailed use, Troubleshooting) and the README describe the new behaviour. New test folder `tests/core` for the modules outside `parametric_and_optimisation`.
- Files: `accim/lists.py`, `accim/sim/lists.py`, `accim/utils.py`, `accim/run/run.py`, `accim/sim/accis.py`, `accim/sim/accis_single_idf.py`, `accim/sim/accis_single_idf_funcs.py`, `accim/sim/accim_Main.py`, `accim/sim/accim_IDFgeneration.py`, `accim/sim/apmv_setpoints.py`, `accim/data/preprocessing.py`, `accim/data/postprocessing/main.py`, `setup.py`, `docs/source/conf.py`, `docs/source/4_detailed use.md`, `docs/source/5_troubleshooting.md`, `README.md`, `tests/core/*`, `tests/README.md`, `CHANGELOG.md`, `TODO.md`.
- Verification: `pytest tests/core` passes (the tests that need EnergyPlus 25.1 or 25.2 skip without it), and each new test failed with the code before the fixes, run on a copy of the previous commit (the `runEp` and `addAccis` prompt tests loop there, since '25.2' was never accepted). `pytest tests/parametric_and_optimisation`: same result as before the changes (only `test_resolve_subplot_orders_custom_missing_dimension_raises` fails, as before). ReadVarsESO of EnergyPlus 25.1 and 25.2 gave byte-identical CSV files for `1ZoneUncontrolled.idf`. The repro of the notebooks session (`ComfStand=[2]`, `ComfMod=[0, 3]`, `HVACmode=[0]` on `TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf`): the `SetAST` of the CM_3 IDF went from 9 `if` and 8 `endif` to 6 and 6. Not checked: simulations of the generated IDFs, the notebooks that use these functions.
- Next step: run tutorial 03 of `parametric_and_optimisation_examples` again and export its page (it relies on the defaults of `apply_apmv_setpoints`; see `TODO.md`).

#### [done] How-to notebooks: one source, updated for accim 0.7.8 and EnergyPlus 25.1
- Context: The documentation review of the same day found that the copies of the How-to notebooks in `docs/source/jupyter_notebooks` and in `accim/sample_files/jupyter_notebooks` differed, that some imported modules that no longer exist (`accim.data.data_preprocessing`, `data_postprocessing`), that the aPMV notebook predated `5f77515`, and that their IDFs were for EnergyPlus 22.2/23.1.
- Changes: The seven notebooks in the sample files are the source, without outputs. Taken as base: the newer copy of each (the documentation copy of `using_rename_epw_files`, `using_runEp` and `using_Table`). Current API of `rename_epw_files` (`rename_city_dict`, `country_to_city_dict`) and `Table` (`idf_path`); IDFs for EnergyPlus 25.1 (the V2510 TestModel of `sample IDFs/input_IDFs`; `SmallOffice.idf` updated with `update_idf_version`); `EnergyPlus_version='auto'` in `addAccis`; texts of the review (axes and variables of the `Table` figures, `frequency_agg_func`, the renaming questions, links, the published title of the JBPS paper); aPMV: setpoints on the aPMV scale, same PMV inputs in both cases, comparison of the PMV setpoints per case and season; IBPSA and research: EPWs renamed with dictionaries (no geolocation) and the IDF changed by `set_occupancy_to_always_path` restored at the end. New `docs/prepare_howto_notebooks.py` (`run` answers the questions of `addAccis()`, `rename_epw_files()` and the `Table` figures with scripted answers; `export` reuses the cleaning of `prepare_parametric_notebooks.py` and joins short output chunks up to the length from which logs are shortened). The IDF/EPW/CSV/XLS copies in `docs/source/jupyter_notebooks` (about 150 MB) are removed, and the unused Sapporo EPW of `rename_epw_files`.
- Files: `accim/sample_files/jupyter_notebooks/{addAccis,rename_epw_files,runEp,Table,full_example_IBPSA,research_paper_case_study_v0-7-3,example_apmv_setpoints_paper}/`, `docs/prepare_howto_notebooks.py`, `docs/source/jupyter_notebooks/`, `CHANGELOG.md`.
- Verification: the seven notebooks run without errors with the code of PR #6 (`656ff8a`, which fixes `Table.time_plot` with pandas 3, the `'nan'` checks of `rename_epw_files` and the `SetAST` program that `genIDF` wrote with several output IDFs, all three found here), EnergyPlus 25.1 and pandas 3.0.5, and are exported; with `master` alone, `full_example_IBPSA`, `research_paper_case_study` and `using_rename_epw_files` fail. Times on this computer (12 logical CPUs; the notebooks use 2 or 4 processes): research case study 30 min (20 simulations), IBPSA 6 min (12), the rest under 2 min each. `full_example_IBPSA` lists the names of the EMS programs and shows `SetAST` instead of printing the 75 programs. Local html build: no warnings from the notebook pages; pages checked in a browser. `accim-samples` wheel: 25.3 MB, 151 files (29.8 MB before).
- Next step: merge after PR #6. `using_rename_epw_files` needs internet access (OpenStreetMap), and its scripted answers in `docs/prepare_howto_notebooks.py` assume the names it proposes today (Aberdeen-Dyce, London-Gatwick).

#### [done] Sample notebook `full_example` removed
- Context: `accim/sample_files/jupyter_notebooks/full_example/full_example.ipynb`, the older full example (EPW files of Sapporo and Naha, present and SSP5-8.5 2080; ASHRAE 55 and the Japanese model of Rijal), failed after `pip install "accim[samples]"`: it imported `accim.data.data_preprocessing`, which no longer exists, and its IDF and the calls to `addAccis`/`runEp` were for EnergyPlus 23.1. It was not in the documentation, and the update of the How-to notebooks (PR #10) left it out.
- Changes: The author chose to remove the folder instead of updating it. It repeated the steps of `full_example_IBPSA` (`addAccis` with `vrf_mm`, `rename_epw_files`, `runEp`, `Table`), which explains more and is in the documentation; it only added the comparison of two comfort models and the SSP5-8.5 EPW files.
- Files: `accim/sample_files/jupyter_notebooks/full_example/` (removed: the notebook, `TestModel.idf` and 4 EPW files, 7.9 MB), `CHANGELOG.md`, `notes/work-log.md`.
- Verification: no file of the repository links to the folder: the table of example folders of `README.md`, the How-to Guides of `docs/source/index.rst` and `packaging/` do not name it (`accim-samples` takes the whole of `accim/sample_files`). The link that `addAccis()` prints, `jupyter_notebooks/full_example/full_example.html` (also in two transcripts of `docs/source/4_detailed use.md`), is a page that Read the Docs does not have (404), and PR #6 changes it to `full_example_IBPSA`; the other copies of that link are in saved outputs of notebooks. `accim-samples` wheel built with `packaging/build_samples_dist.py`: 27.6 MB, 144 files (29.8 MB and 152 files with `master`); together with PR #10, 23.2 MB (25.3 MB with PR #10 alone).
- Next step: accim 0.7.8 and earlier still print the old link; a page redirect in the admin of Read the Docs, from `/jupyter_notebooks/full_example/full_example.html` to `/jupyter_notebooks/full_example_IBPSA/full_example_IBPSA.html`, would fix it for them.

#### [done] PDF of the documentation: Unicode characters for pdflatex
- Context: After merging PR #4, the Read the Docs build of `fb74435` succeeded, but its PDF step reported 191 LaTeX errors (179 before the PR): Unicode characters that pdflatex has no definition for, mostly λ in the notebooks (and now in the aPMV section of "Detailed use"), plus ≤, −, ⌈, ⌉ and some emoji. latexmk runs with `-f`, so the PDF was produced without those characters. The other 9 errors ("Too deeply nested") come from docstrings.
- Changes: `latex_elements['preamble']` in `docs/source/conf.py` declares those 9 characters.
- Files: `docs/source/conf.py`.
- Verification: `python -m sphinx -b latex docs/source docs/_build/latex` writes the declarations in the preamble of `accim.tex`, and no other non-ASCII character outside the fonts of pdflatex appears in it. There is no LaTeX on this computer: the PDF itself is checked in the next Read the Docs build of `master`.
- Next step: check the error count of the PDF step after merging.

#### [done] Documentation review and overview page of `parametric_and_optimisation`
- Context: The author asked for a review of `docs/source` for obsolete text, for improvements that make it easier to understand, and for a narrative page on `parametric_and_optimisation`, which only had notebooks.
- Changes: new page `docs/source/parametric_and_optimisation.rst`; landing page text; corrected Requirements, Quick tutorial, Detailed use (current `addAccis()` prompts captured from a real run, table of arguments, `ex_mm` resolver, `runEp()`, new aPMV section), Troubleshooting and Citation; `conf.py` (`release`, MyST substitutions, `autodoc_mock_imports = ['geopy']`, `custom.css` so that table cells wrap); module docstring of `accim.parametric_and_optimisation` (wrong example and `versionadded`).
- Files: `docs/source/*.md`, `docs/source/index.rst`, `docs/source/parametric_and_optimisation.rst`, `docs/source/conf.py`, `docs/source/_static/custom.css`, `docs/source/filter_output_csvs.rst`, `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/index.rst`, `accim/parametric_and_optimisation/__init__.py`.
- Verification: full Sphinx build (`python -m sphinx -E -b html docs/source docs/_build/html`): no warnings from the pages; the 47 that remain come from docstrings (69 before). The cross-references of the new page resolve, and the pages were checked in a browser. The PDF build was not checked.
- Next step: not changed here, and listed in the review report (kept outside the repository): the legacy How-to notebooks (copies in `docs/source` and in the sample files differ; some import modules that no longer exist), EnergyPlus 25.2 in `accim.lists`/`get_idd_path_from_ep_version`/`runEp`, `geopy` missing from `install_requires`, inverted defaults of `pmv_cooling_sp`/`pmv_heating_sp` in `apply_apmv_setpoints`, the broken "Full example" link printed by `addAccis()`, and `Table.time_plot` with pandas 3.

#### [done] README and documentation: running the example notebooks with `accim-samples`; tracking files moved to DEVLOG
- Context: The author asked to remove the section "0. Development workflow files" from `README.md`, which does not interest users, after checking whether agents need it, and to explain how to run the example notebooks now that they are installed with `accim[samples]`.
- Changes: That section was the reference of `.github/copilot-instructions.md` (section 3) and of the links in `Home.md`, `notes/README.md` and `notes/decisions.md`. Its content (the four tracking files and the recommended flow) is now the section "Tracking files" at the top of this file, and those files point to it. `README.md`: new section 2.1.1 "Running the example notebooks" (table of the example folders; `pip install "accim[samples]" notebook`; find the installed folder, copy the example to a working folder and run `jupyter notebook`; EnergyPlus 25.2 for the parametric notebooks; links to the documentation and GitHub). The six copies of the old instructions, with Python 3.9 paths, became one line per example that points to 2.1.1. EnergyPlus versions up to 25.2 in the requirements and in the options of `EnergyPlus_version`, as in `fullEPversionsList`. The documentation has the same instructions: new section "Running the example notebooks" in `docs/source/2_installation.md`, with a link to the page of each notebook, to which `docs/source/4_detailed use.md` (sections 4.4 to 4.7, which had the old instructions) and `docs/source/1_requirements.md` point; EnergyPlus up to 25.2 in `1_requirements.md`; the link of section 4.7 pointed to the runEp notebook instead of Table.
- Files: `README.md`, `docs/source/1_requirements.md`, `docs/source/2_installation.md`, `docs/source/4_detailed use.md`, `DEVLOG.md`, `.github/copilot-instructions.md`, `Home.md`, `notes/README.md`, `notes/decisions.md`, `CHANGELOG.md`.
- Verification: no file links to the removed heading any more (only an older entry of this log names it); `twine check --strict` passes for the accim distributions built with the new README. Local html build with `dist_build_docs.bat`: the same 45 warnings, none from these pages; the 8 links of the table, the 4 of `4_detailed use.md` and the one of `1_requirements.md` resolve.
- Next step: none.

#### [done] Release scripts: build, check and upload `accim` and `accim-samples`
- Context: The author wants to publish accim on PyPI and build the documentation by running the `dist_*.bat` scripts. After the split of `accim-samples`, the upload scripts uploaded every file in `dist/`, which still held `accim-0.7.8.1` (a local build of June, with the sample files, on no index). twine, sphinx-rtd-theme and myst-parser were missing from the Python 3.14 of the author; the docs script recommended `pip install -r docs/requirements.txt`, which pins numpy<2 and matplotlib<=3.7 for Read the Docs; and `sphinx-apidoc --force` overwrote a hand-written paragraph of `docs/source/api/accim.parametric_and_optimisation.rst`, a page that lacked four modules.
- Changes: New `packaging/release.py`. `tools build|upload|docs` checks the packages of each script (twine >= 6.1, which reads metadata 2.4; pandoc for nbsphinx) and offers to install the missing ones. `check` takes the files of the current version in `dist/` (files of other versions are listed and left out), checks both wheels (core: no `sample_files`, extra `samples` pinned to `accim-samples==<version>`; samples: only `accim/sample_files`, pinned to `accim==<version>`) and runs `twine check --strict`. `upload --repository pypi|testpypi [--dry-run] [--verbose]` runs the same checks, asks the index which distribution of the version is already published (skipped), warns if the version is lower than the latest, asks to type the version to confirm and uploads `accim-samples` before `accim`, with the `.pypirc` section `accim-samples` or `testpypi-accim-samples` for the samples when it is defined. The `dist_*.bat` scripts (Spanish, ASCII) call it: `dist_build_package.bat` checks the tools, cleans, builds both distributions and runs `check`; `dist_upload_test.bat` and `dist_upload.bat` check the tools and run `upload`; `dist_build_docs.bat` checks the tools, regenerates `docs/source/api`, builds the html with the warnings also in `docs/_build/sphinx_warnings.txt` (counted with `findstr`: the `find` of Git can come first in PATH), lists the changed API pages and offers to open the result. The hand-written paragraph of the API page became a link to the guide in the docstring of `filter_simulation_output_csvs`.
- Files: `packaging/release.py`, `dist_build_package.bat`, `dist_upload.bat`, `dist_upload_test.bat`, `dist_build_docs.bat`, `docs/source/api/accim.parametric_and_optimisation.rst`, `accim/parametric_and_optimisation/main.py`, `CHANGELOG.md`.
- Verification: twine 7.0.0, sphinx-rtd-theme 3.1.0 and myst-parser 5.1.0 installed through `tools`. `dist_build_package.bat` (40 s): core wheel 0.5 MB without `sample_files`, metadata 2.4 and `Requires-Dist: accim-samples==0.7.8; extra == "samples"`; samples wheel 29.8 MB with the 152 tracked files of `accim/sample_files`; `twine check --strict` passed for the three files. `upload --dry-run` for TestPyPI and PyPI with the 0.7.8.1 files back in `dist/`: they were left out, and `accim-samples` goes first; with a fake `.pypirc`, the section `accim-samples` was used for the samples on PyPI. Typing another version or closing the input cancels with exit code 2, also through `dist_upload_test.bat`. Nothing was uploaded. `dist_build_docs.bat` (1 min 57 s): 45 warnings, all from older docstrings and the environment; the API page documents `file_cleanup`, `hourly_plotting`, `mn_filter` and `optimisation_progress`, and the link to `HourlyPlottingMixin` in `hourly_plotting.rst` now resolves.
- Next step: first upload of `accim-samples` (TestPyPI, then PyPI), which creates the project and needs a token for the entire account.

#### [done] Remove agent-generated files from the repository
- Context: The author asked to remove the files written by AI agents that do not belong in the repository, and the Spanish page on comparing pickles, which Read the Docs showed among the tutorials.
- Changes: Removed three Spanish reports in `docs/` (docstring review of `parametric_and_optimisation`, description of the module for the paper, map of the output retrieval methods), `docs/source/9_pickle_comparison_tutorial.md` with its entry in `docs/source/index.rst` and in the unreleased section of `CHANGELOG.md`, the run logs `exp_4_*_run.log`, `informe_exp_4_3_parametric_apmv_w-figs.md`, the copy of `article_objectives.py` at the root (the same as `to_be_hold/article_objectives.py`) and the 38 tracked files in `.ipynb_checkpoints` folders, which `accim-samples` already left out. The review and plan of 2026-07-25 (`INFORME_REVISION_PARAMETRIC_2026-07-25.md`, `PLAN_IMPLEMENTACION_PARAMETRIC_2026-07-25.md`) left the repository and are kept in the author's project files. `.gitignore` adds `.ipynb_checkpoints/` and `*.log`. `Home.md` and `notes/references.md` no longer link to the removed files.
- Files: `.gitignore`, `CHANGELOG.md`, `Home.md`, `docs/source/index.rst`, `notes/references.md`, `notes/work-log.md`, and the removed files above.
- Verification: no tracked file refers to the removed files. Local html build (Sphinx 9.1, `nbsphinx_execute = 'never'`, no notebook executed, 149 s): no warnings about the index or missing pages, and the 17 pages of the parametric section are built; the other warnings come from docstrings of accim modules and from the environment (`accim.data.preprocessing` not imported).
- Next step: none.

#### [done] Show the parametric_and_optimisation notebooks in the documentation
- Context: The author wants to see the tutorials of `parametric_and_optimisation_examples` on Read the Docs. Read the Docs builds `master` (Python 3.9, html, pdf and epub) with nbsphinx, which runs every notebook without outputs during the build; these notebooks need EnergyPlus, and the repository keeps them without outputs. The other notebook pages are copies with outputs in `docs/source/jupyter_notebooks/`.
- Changes: new section "Parametric simulation and optimisation" (`docs/source/jupyter_notebooks/parametric_and_optimisation_examples/index.rst`, linked from `index.rst`) with the 16 notebooks, run with their default settings. New script `docs/prepare_parametric_notebooks.py`: `run` runs the notebooks in a working folder and records which accim it imported; `export` checks that each executed copy has the code of the notebook and no errors, makes the paths of the machine relative or generic, removes progress bars, shortens logs of more than 100 lines, scales figures down to 1400 px and reduces them to 256 colours unless that changes more than 1 % of the pixels visibly (heatmaps keep their colours), and refuses to export if a personal path is left. `conf.py`: `nbsphinx_execute = 'never'` and `**/.ipynb_checkpoints` excluded. `docs/requirements.txt`: IPython, whose lexer the code cells use (the RTD log warned that `ipython3` was unknown). Tutorials 05, 08 and 09 show the figures they save.
- Files: `docs/prepare_parametric_notebooks.py`, `docs/requirements.txt`, `docs/source/conf.py`, `docs/source/index.rst`, `docs/source/jupyter_notebooks/parametric_and_optimisation_examples/` (index and 16 notebooks, 6.4 MB), tutorials `05`, `08` and `09`, `CHANGELOG.md`.
- Verification: the notebooks ran against accim `27de193`, extracted with `git archive` and first in `PYTHONPATH`, because another session was editing the working copy: tutorials 00-10 in order, then wf1 (219 s), wf2 (381 s), wf3 (79 s), wf4 (411 s) and wf5 (164 s), with no errors. Local build with Sphinx 9.1, nbsphinx 0.9.8, myst-parser 5.1 and sphinx-rtd-theme 3.1: html, latex and epub without errors and without warnings from the new pages; pages checked in the browser (figures load, code highlighted).
- Next step: Read the Docs shows the section once the branch is merged into `master`. After the minor fixes are committed, export again the notebooks whose outputs they change (the MCDM figures of wf4 and wf5 label the temperature objective in kWh/m2).

#### [done] Fix the minor bugs found in the parametric notebooks
- Context: After the major bugs (entries of 2026-10-15), the review of the notebooks of `parametric_and_optimisation_examples` left seven minor bugs: normalisation in plots, the NSGA-II estimate, the units of two messages, the facets of the hourly plots, the units of the MCDM plot, a seaborn warning and the normalisation state after a new simulation. The author asked to fix them, each with its own test, before releasing 0.7.8.
- Changes: (1) new `PlottingMixin._is_plot_source_normalized(df_source)`, which reads the state of the plotted table (`_is_df_type_normalized`) and falls back on `outputs_normalized` for objects that do not keep it; `_normalise_plot_columns` takes `df_source` (passed by the eight `plot_parametric_*` calls), and `plot_categorical_boxplots`, `plot_best_compromise_solutions`, `plot_pareto_front` and `plot_pairwise_scatter_matrix` use it. (2) New `estimate_case_simulations(evaluations, population_size)` in `optimisation_progress.py`: the initial population plus ⌈(evaluations − population) / offspring⌉ generations of offspring, the population rounded up to an even number, as platypus NSGA-II with the BESOS operators (SBX and SSX give two children per crossover); used by `estimate_optimisation_sims`, by `preflight_report_optimisation` (same formula, same defect), by the progress of `run_optimisation` and by the header of `OptimisationProgressReporter`; docstrings updated. (3) `reduce_runtime` and `modify_timesteps` (same message) print the timesteps per hour and the maximum figures without "days". (4) `prepare_hourly_long_df` takes `extra_id_vars`, kept when they are in the hourly table; `plot_hourly_scatter` and `plot_hourly_lines` pass `row`, `col` and `hue`, and print the facets that are not in the data (`_ignore_missing_facet_columns`) instead of dropping them silently, which also happens with the default `row='CustAST_m'` and `col='CustAST_n'` on the predefined models. (5) `plot_best_compromise_solutions` converts and labels with kWh or kWh/m2 only the energy objectives (`_is_energy_like_column`), in the figure and in the printed summary. (6) `plot_categorical_boxplots` without `hue` passes `hue='Energy_Type'`, `hue_order`, `legend=False` and `dodge=False` with the palette, the replacement suggested by seaborn. (7) `run_parametric_simulation`, `_set_optimisation_outputs` (run and load of optimisations), `load_outputs_parametric` and the loads of hourly tables reset the state of the tables they replace with `_invalidate_normalized_df_types`; the tables they do not replace keep their state, so they are not divided twice.
- Files: `accim/parametric_and_optimisation/plotting.py`, `main.py`, `optimisation_progress.py`; `accim/utils.py`; `tests/parametric_and_optimisation/test_normalization_state.py`, `test_mcdm_plot_objective_units.py`, `test_reduce_runtime_messages.py` (new), `test_optimisation_progress.py`, `test_optimisation_preflight_report.py`, `test_plotting_hourly_methods.py`, `test_plotting_parametric_new_methods.py`; `CHANGELOG.md`.
- Verification: 25 new tests. The 21 that reproduce the bugs fail with the code of 27de193 (run against an export of that commit) and pass with the fixes; the other 4 check that the fixes go no further (a table that is not normalised is still converted, an hourly table that is not replaced keeps its state, and even populations and runs shorter than the first generation keep their count). The estimate equals the evaluations of platypus NSGA-II with populations 3, 4 and 5. `pytest tests/parametric_and_optimisation`: 199 passed, 1 failed (`test_subplot_ordering.py::test_resolve_subplot_orders_custom_missing_dimension_raises`, which already failed). The boxplot without `hue` keeps the colours and layout of before (figures compared) and the seaborn FutureWarning no longer appears.
- Next step: notebook 09 no longer needs to normalise every table after building it, and wf2 no longer needs `id_vars` in `plot_hourly_scatter` (the notebooks were not changed here). `estimate_optimisation_sims` still multiplies by the number of EPWs only, not by the number of IDFs as `run_optimisation` and `preflight_report_optimisation` do (not changed).

### 2026-10-15
#### [done] Fix the plan, the extra parameters and the custom baseline of parametric runs, and MCDM per front
- Context: Running the tutorials showed that tutorial 06 did not do what it says and that tutorial 05 needed workarounds. With one IDF loaded, `run_parametric_simulation` dropped the `idf` column of the plan, so the rows meant for the low-performance model were simulated with the high-performance one. Loading both was not enough either, because `set_parameters` only wrote the custom-model baseline in the first IDF. The evaluation worker only applied accim parameters, so the roof insulation of 06 (a BESOS `FieldSelector`) never reached the model. Repeated rows of a plan were all simulated and all but the last dropped, and with several processes the results came back in completion order, which breaks Morris and Sobol. `get_best_compromise_solution` normalised and compared the fronts of all EPWs together. The author asked to fix these bugs, with tests, and to adapt tutorial 06.
- Changes: `_prepare_dataframe_for_buildings` matches the `idf` column by identifier, file name or path (`_normalize_plan_idf_value`) and raises when it names an IDF that is not loaded, with one IDF or several. `set_parameters` writes the custom baseline and the default or user values in every loaded IDF. `run_parametric_simulation` passes the BESOS parameters that are not accim parameters (`_get_additional_problem_parameters`) to the worker as a keyword argument, checks that they can be pickled when `processes > 1`, simulates each distinct task once, and returns one row per task in task order (by IDF, then EPW, then plan order). The worker gives those parameters to the BESOS problem in place of the placeholders, so BESOS writes them. `get_best_compromise_solution` applies the method to each front (`separate_by_epw`, `separate_by_idf`, defaults from the attributes of the results as in `plot_best_compromise_solutions`, which now passes its own grouping) through `_best_compromise_in_front`. Tutorial 06 loads both IDFs and simulates 2 models x 2 EPWs x 2 roof thicknesses with the same comfort model, with a table of the heating; tutorial 05 runs Morris in parallel without redrawing the plan; tutorial 10 chooses the solution of the robustness check with `get_best_compromise_solution`.
- Files: `accim/parametric_and_optimisation/main.py`, `analysis.py`, `plotting.py`; `tests/parametric_and_optimisation/test_parametric_plan.py` (new), `test_parametric_worker.py`, `test_analysis_output_resolution.py`; tutorials `05`, `06` and `10`; `CHANGELOG.md`.
- Verification: 14 new tests, 11 of which fail on the previous code. `pytest tests/parametric_and_optimisation`: 174 passed, 1 failed (`test_subplot_ordering.py::test_resolve_subplot_orders_custom_missing_dimension_raises`, which already failed). Tutorials 05, 06 and 10 executed: 05 runs Morris in parallel (12 rows in plan order, 7 distinct points simulated, 64 s instead of 105 s); in 06 each row reports the planned model, the roof thickness changes the heating in the four model-climate pairs (low-performance model in Seville: 15,948 kWh with 0.04 m, 9,702 kWh with 0.16 m), and the backup of the low-performance IDF has ComfStand 99; 10 picks one TOPSIS solution per EPW and its robustness check reproduces the optimisation. With the fixes, tutorials 00-10 also run in order in a clean folder without errors (10 min), and so do wf2 and wf4 with reduced runs, whose hourly re-runs reproduce the annual HVAC electricity exactly.
- Next step: none.

#### [done] Run the tutorials 00-10 of `parametric_and_optimisation_examples` end to end
- Context: The tutorials had not been run against the current API: several failed (outputs returned as dicts, a missing `tools` module, notebook 09 creating objects with `__new__`), and others ran but gave wrong or empty results.
- Changes: in all of them, the dict results of `discover_available_outputs` and `select_outputs`, `set_output_readers` instead of the deprecated `set_outputs_for_simulation`, `reduce_runtime` with the full-year run period and no sizing periods, `PROCESSES` (half of the logical CPUs), and the final deletion behind `DELETE_RESULTS = False` (09 and 10 read the results of 02 and 07). 01: a Latin hypercube sample instead of a run before the plan existed; variable readers named after the variable and its key, averaged instead of summed; IDF count of the estimate. 02: the three EN 16798-1 categories (6 simulations) and the simulation CSV files kept for 09. 03: PMV inputs of the occupants (work efficiency 0, 0.1 m/s, seasonal clothing schedule), as in wf3. 04: non-deprecated method names. 05: the Morris analysis with one EPW, a plan drawn again until it has no repeated points, and one process (see the known issues below); Sobol is only sampled. 06: `return_time_series` from `accim.parametric_and_optimisation.objectives`. 07: even population (4) so the run matches the estimate. 08: notes on the algorithms. 09: JSON results of 02 and 07, the floor area of the sample model, and the hourly and monthly tables built before `normalize_outputs`, which then normalizes all the tables (see the known issues). 10: rewritten: the session of 07 configured again and its results loaded, compromise solutions per EPW (`plot_best_compromise_solutions`), clusters, robustness of the Seville TOPSIS solution with both EPWs, and the merge with 02.
- Files: `accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples/00_*.ipynb` to `10_*.ipynb`.
- Verification: all executed in order with nbconvert in a clean copy of the folder, without errors, in 10 min: 00 49 s, 01 69 s, 02 55 s, 03 46 s, 04 24 s, 05 105 s, 06 42 s, 07 66 s, 08 68 s, 09 21 s, 10 35 s. Notebook 10 reproduces the annual results of 07 exactly in the robustness check.
- Known issues, not fixed (they need changes in accim): with one building, `run_parametric_simulation` drops the `idf` column of the plan without a warning, so the low-performance rows of 06 were simulated with the first IDF; the worker only applies accim parameters, so the `additional_params` of besos (the roof insulation of 06) are ignored in parametric runs; `set_parameters` sets the custom-model baseline (ComfStand 99, ComfMod 3, CAT 80) only on the first building; repeated rows of a plan are simulated once and dropped, and with several processes the results come back in completion order, which breaks Morris and Sobol (05 works around both); `get_best_compromise_solution` mixes the fronts of all EPWs; `estimate_optimisation_sims` assumes `population_size` evaluations per generation, but NSGA-II creates offspring in pairs; the plotting methods check the global `outputs_normalized` flag, which stays False while any loaded table is not normalized, so a table already in kWh/m2 is divided by 3.6e6 again and labelled kWh (09 normalized only the annual table before building the hourly and monthly ones).
- Next step: the author decides whether to fix those issues in accim; then notebook 06 can load both IDFs.

#### [done] Rewrite the notebooks wf3 and wf5, and the seasons of Sydney in wf2
- Context: Examples 3 and 5 of the paper (aPMV setpoints), after wf1, wf2 and wf4. In wf2, the static setpoints of the predefined models used the cooling season of the northern hemisphere for Sydney.
- Changes: wf3 and wf5 use Seville only (the cooling season of the aPMV setpoints is given by dates), `add_vrf_system`, `apply_apmv_setpoints` with λheat -0.293 and the cooling season from 1 April to 1 October, and the PMV inputs of the occupants (the sample model has a work efficiency, clothing and air velocity of 1, which overheated the zones to an annual mean of 38 °C): `set_pmv_input_parameters` (work efficiency 0, 0.1 m/s) and a clothing schedule of 1 clo from October to March and 0.5 clo from April to September (the thermal comfort thermostats need a clothing schedule, so the dynamic clothing model cannot be used). The comfort-hours EMS output is reported as the share of hours within the aPMV setpoints. wf3: λcool {0, 0.1, 0.3, 0.5} x s {0.2, 0.5, 0.7} (12 simulations). wf5: NSGA-II over λcool [0, 0.5], λheat [-0.5, 0] and s [0.2, 0.9] (population 20, 60 evaluations). wf2: `CoolSeasonStart` and `CoolSeasonEnd` per EPW (Seville 121-274, Sydney 274-121).
- Files: `wf2_parametricsimulation_accim_predefined_model.ipynb`, `wf3_parametricsimulation_apmv_setpoints.ipynb`, `wf5_optimisationsimulation_apmv_setpoints.ipynb`.
- Verification: wf3 executed in full and wf5 with a reduced run (population 4, 8 evaluations), without errors; wf2 executed with a reduced plan after the season change.
- Next step: none.

#### [done] Fix the evaluation worker of `run_parametric_simulation`
- Context: While rewriting the notebooks wf2 and wf4, parametric runs failed or lost data in `_run_single_evaluation_worker`, which runs every evaluation, with one process or several: with `keep_dirs=False`, every simulation used the same `<out_dir>/BESOS_Output` folder, so parallel simulations collided and EnergyPlus failed; with several processes, two workers could try to create `BESOS_Output` at the same time (`FileExistsError`, intermittent); and the reported outputs (`add_outputs`) were looked for in the tuple returned by BESOS, which only holds the objectives and the simulation folder, so they were empty, or the first one got the folder path and `output_dir` was missing.
- Changes: the BESOS evaluator gets `out_dir=None` when `keep_dirs=False` (BESOS then runs each simulation in a temporary folder); with `keep_dirs=True`, `<out_dir>/BESOS_Output` is created with `exist_ok=True` before the evaluator; when there are reported outputs, `problem.pre_optimisation()` makes BESOS record them and the worker reads them from the last row of `problem.add_outputs_list`; `output_dir` is the last element of the BESOS result whenever `keep_dirs=True`.
- Files: `accim/parametric_and_optimisation/main.py`, `tests/parametric_and_optimisation/test_parametric_worker.py`, `CHANGELOG.md`.
- Verification: the new tests call the real worker with a fake BESOS evaluator (no EnergyPlus run); 4 of the 6 fail on the previous code and all pass with the fix. `pytest tests/parametric_and_optimisation`: 160 passed, 1 failed (`test_subplot_ordering.py::test_resolve_subplot_orders_custom_missing_dimension_raises`, which already failed before the change). Notebooks wf1, wf2 and wf4 executed with reduced runs and several processes, without the notebook workarounds (see the next entry).
- Next step: none.

#### [done] Rewrite the notebooks wf1, wf2 and wf4 of `parametric_and_optimisation_examples`
- Context: Handoff from the paper chat (`llm_project_files/HANDOFF_notebooks_claude_code.md`): distributable notebooks that reproduce experiments similar to Examples 1, 2 and 4 of the paper with the sample IDF and EPW files. The author asked for simulations as light as possible with annual results, and for full hourly results only in wf1.
- Changes: all three use `reduce_runtime(timesteps=2)` with the full-year run period, `Run_Simulation_for_Sizing_Periods = "No"` (the sample IDFs simulate 7 design days, which the annual readers added to the results: 8,928 h, +3.3 % HVAC electricity), only the outputs that are used, and parallel processes. wf1: LHS of the custom model inside the m-n band, ASHRAE 55 screening (`compute_hourly_indicators`, `plot_results_scatter_matrix`, `plot_comfort_screening`, `plot_adaptive_comfort_chart`). wf2: the 40 predefined configurations of the paper in annual mode (`keep_dirs=False`), then the 4 EN 16798-1 Cat. III configurations simulated again with hourly outputs for the hourly views. wf4: NSGA-II (population 20, 60 evaluations per EPW, fixed seed) with annual results, knee point and TOPSIS, then the non-dominated solutions simulated again with hourly outputs for the screening and the hourly views of the compromise solutions.
- Files: `accim/sample_files/jupyter_notebooks/parametric_and_optimisation_examples/wf1_parametricsimulation_accim_custom_model.ipynb`, `wf2_parametricsimulation_accim_predefined_model.ipynb`, `wf4_optimisationsimulation_accim_custom_model.ipynb`.
- Verification: executed with nbconvert in a copy of the folder, with reduced runs (wf1: 3 LHS samples; wf2: 4 configurations; wf4: population 4 and 8 evaluations per EPW). The hourly re-simulations reproduce the annual HVAC electricity of the main runs exactly.
- Next step: decide whether to set `Run Simulation for Sizing Periods` to `No` in the sample IDFs; mixed mode needs AirflowNetwork openings, which the sample model lacks; wf3, wf5 and tutorials 00-10.

#### [done] Split sample files into the optional distribution `accim-samples`
- Context: More notebooks are going to be added to `accim/sample_files` (already about 125 MB uncompressed, 36 MB wheel). The user wants to install accim with or without them from pip.
- Changes: pip extras cannot add files to a distribution, only dependencies, so the sample files go into a second distribution. Root `setup.py` now excludes `accim.sample_files*` from `find_packages`, adds `exclude_package_data` as a safety net and declares `extras_require={'samples': ['accim-samples==<accim version>']}`. Root `MANIFEST.in` now uses `prune accim/sample_files`. New `packaging/accim-samples/` (setup.py, MANIFEST.in, README.md for PyPI) and `packaging/build_samples_dist.py`, which stages a copy of `accim/sample_files` (without `__pycache__`, `*.pyc`, `.ipynb_checkpoints`) in `build/samples_stage`, builds a wheel by default (`--sdist` optional) and checks its content. The samples wheel never contains `accim/__init__.py`, so both distributions install into `site-packages/accim` and uninstall independently. `accim-samples` requires `accim==<same version>`. `dist_build_package.bat` builds both; upload scripts upload both from `dist/`. `/build/` added to `.gitignore`.
- Files: `setup.py`, `MANIFEST.in`, `packaging/accim-samples/*`, `packaging/build_samples_dist.py`, `dist_build_package.bat`, `dist_upload.bat`, `dist_upload_test.bat`, `.gitignore`, `README.md`, `docs/source/1_requirements.md`, `docs/source/2_installation.md`, `docs/source/4_detailed use.md`, `CHANGELOG.md`, `notes/work-log.md`, `notes/decisions.md`.
- Verification: Built with Python 3.14, setuptools 82.0.1, build 1.5.0. Core wheel, built from the source tree and through the sdist: 0.51 MB, no `sample_files` entries, metadata `Provides-Extra: samples` and `Requires-Dist: accim-samples==0.7.8; extra == "samples"`. Samples wheel: 29.1 MB, 129/129 source files (same set as the filtered source tree), no `accim/__init__.py`, `Requires-Dist: accim==0.7.8`; `--sdist` also works (29.4 MB). In a temporary venv (`--no-deps`): both installed together, `import accim.sample_files` resolved to site-packages; uninstalling `accim-samples` kept accim intact, and uninstalling `accim` kept `sample_files`. Resolution of `accim[samples]` against a real index was not tested (`accim-samples` is not on PyPI yet; the name was free on 2026-10-15). The existing `dist/` (0.7.8.1) was not touched.
- Next step: First upload of `accim-samples` (needs an account-scoped PyPI token, or a token for the new project); test `pip install "accim[samples]"` from TestPyPI.


### 2026-10-03
#### [done] Diagnose exp 4.4 failure: EnergyPlus output path exceeds MAX_PATH
- Context: Exp 4.4 test run failed on this PC: every simulation ended with "EnergyPlus Terminated--Error(s) Detected" and no `eplusout.err` was written. The same script works on another PC.
- Root cause: `llm_project_files` is a junction to `D:\OneDrive - Universidad de Cádiz (uca.es)\...`. The script's `Path(__file__).resolve()` expanded it, so the BESOS run folder was 257 characters long. EnergyPlus 9.4 cannot open its output files at 260 or more characters (`MAX_PATH`), even with `LongPathsEnabled=1`. Reproduced: the same `in.idf` succeeds in a short path, also with "á" in it, and fails with `**FATAL:OpenOutputFiles: Could not open file ... for output` in a 262-character ASCII path.
- Changes: Added `SimulationBase._warn_if_out_dir_too_long_for_energyplus`, called from `run_optimisation` and `run_parametric_simulation`. In the 5 delivery scripts (`entrega_pc_lab_20261002/.../exp_4_*.py`), `HERE` now uses `os.path.abspath` instead of `.resolve()`. Re-applied the `run_optimisation` progress edits: most of them had not been saved to `main.py` in the previous session.
- Files: `accim/parametric_and_optimisation/main.py`, `tests/parametric_and_optimisation/test_energyplus_path_length_warning.py`, delivery scripts, `CHANGELOG.md`, `notes/work-log.md`.
- Verification: path warning + progress + checkpoint tests: 9 passed (Python 3.14).
- Next step: Regenerate the delivery zip if the patched scripts must be shipped.

### 2026-10-03
#### [done] Add progress reporting to run_optimisation
- Context: `run_optimisation` only showed the EnergyPlus "Running…/Completed" lines from the workers. `run_parametric_simulation` already reports batch progress through tqdm.
- Changes: Added the new module `accim/parametric_and_optimisation/optimisation_progress.py`, with `OptimisationProgressReporter` and `ProgressReportingEvaluator`. The evaluator wraps `PlatypusConfig.default_evaluator`, which is `MapEvaluator` or `ProcessPoolEvaluator`. It re-implements `evaluate_all` with `submit_func` + `as_completed`, or with sequential `job.run()`, so it can report each finished job while keeping the result order. For unknown evaluators it delegates the whole batch. `run_optimisation` gained `show_progress=True` and case start/skip/end hooks. The `finally` block now always restores the original default evaluator.
- Files: `accim/parametric_and_optimisation/optimisation_progress.py`, `accim/parametric_and_optimisation/main.py`, `tests/parametric_and_optimisation/test_optimisation_progress.py`, `CHANGELOG.md`, `notes/work-log.md`.
- Verification: New tests run Platypus NSGA-II on a toy problem with `MapEvaluator` and with `ProcessPoolEvaluator(2)`: 3 passed. `test_optimisation_checkpoint_resume.py`: 3 passed. Both runs used Python 3.14 and platypus 1.4.1. No real EnergyPlus run.
- Next step: Check the output in a real run with `processes>1` on the simulation PC (Python 3.9).


### 2026-10-03
#### [done] Add filtered copies of per-simulation output CSVs
- Context: Large campaigns need to keep only a few hourly outputs of already-run simulations. The existing `get_hourly_df*` methods build one joint DataFrame and read full CSVs, and `keep_only_outputs_in_idfs` only affects future runs.
- Changes: Added public `SimulationBase.filter_simulation_output_csvs` and private helpers. The method validates all arguments before writing. It resolves session paths with `_resolve_simulation_file_path`, including all optimisation evaluations, or accepts explicit paths, and removes duplicate paths. Columns are matched exactly, then case-insensitively, then by substring, with `Date/Time` always kept. Reads use positional `usecols`, `dtype=str` and an optional `chunksize`. Output is written through `csv.writer` with the source line terminator, so it does not depend on pandas `to_csv` keyword versions. Each file is published from a temporary file, and destinations avoid collisions. The method returns a per-file report. No existing method changed.
- Files: `accim/parametric_and_optimisation/main.py`, `tests/parametric_and_optimisation/test_filter_simulation_output_csvs.py`, `docs/source/filter_output_csvs.rst`, `docs/source/index.rst`, `docs/source/api/accim.parametric_and_optimisation.rst`, `CHANGELOG.md`, `notes/work-log.md`.
- Verification: New tests: 33 passed. Related existing suites (`test_hourly_parametric_public_api`, `test_sim_file_cleanup`, `test_data_filtering_api`, `test_analysis_output_resolution`): 17 passed. Both runs used Python 3.14 and pandas 3.0.5. Real-data check on the Plan A results loaded from pickles, with output written to a temporary folder outside OneDrive: 4.1 wrote 120/120 files, 145.1 → 63.2 MB, and 4.2 wrote 300/300 files, 399.2 → 193.9 MB. In both runs, 4 of 9 columns were kept and a sampled copy matched the original subset verbatim. Experiment 4.3 has no consolidated results and no CSVs; it raised the expected pre-write `ValueError`. Sphinx build not run.
- Next step: Optionally run on the simulation PC with Python 3.9 / older pandas, and build the docs.

### 2026-06-11
#### [done] Align README.rst with development workflow documentation
- Context: The workflow section had been added in `README.md` but not mirrored in `README.rst`.
- Changes: Added a matching "Development workflow files" section to `README.rst`.
- Files: `README.rst`.
- Verification: Manual review of reStructuredText formatting and wording consistency.
- Next step: Keep both README files aligned when workflow documentation changes.

### 2026-06-11
#### [done] Translate tracking docs to English and add README workflow section
- Context: The tracking files and process docs needed to be fully in English.
- Changes: Translated `DEVLOG.md`, `TODO.md`, and `ROADMAP.md`, and added a workflow section in `README.md`.
- Files: `DEVLOG.md`, `TODO.md`, `ROADMAP.md`, `README.md`.
- Verification: Manual review of Markdown structure and wording.
- Next step: Keep all new tracking entries and updates in English.

### 2026-06-11
#### [done] Split tracking into DEVLOG, TODO, and ROADMAP
- Context: The team decided to separate done work, active tasks, and long-term initiatives.
- Changes: Created `TODO.md` and `ROADMAP.md`; kept `DEVLOG.md` focused on completed technical work.
- Files: `DEVLOG.md`, `TODO.md`, `ROADMAP.md`.
- Verification: Manual review of links and Markdown structure.
- Next step: Track new tasks in `TODO.md` and move completed outcomes to `DEVLOG.md`.

### 2026-06-11
#### [done] Create initial DEVLOG structure
- Context: The repository needed a continuous technical change record.
- Changes: Created `DEVLOG.md` with conventions, template, and tracking pointers.
- Files: `DEVLOG.md`.
- Verification: Manual Markdown format review.
- Next step: Start logging all technical changes from now on.

## Tracking

- Active tasks: `TODO.md`
- Future implementations: `ROADMAP.md`


