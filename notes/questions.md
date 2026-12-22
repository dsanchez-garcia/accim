---
title: Open questions
type: log
tags: [vault, questions]
created: 2026-09-13
---

# Open questions

Pending questions or blockers that need a human decision. Newest first.
Move a question to [[decisions.md]] once it is resolved (and delete or mark
it here as answered).

## How to use this file

```md
## YYYY-MM-DD — Short question
- Context:
- Why it matters:
- Options considered:
- Owner:
- Status: open | answered (see [[decisions.md]])
```

## Open

None. The question of 2026-12-09 on how the models keep the arguments of the hooks of the SET was answered by the
author that day; the four questions of 2026-11-18 (the windows of the model on the design days in full
air-conditioning, check 2 with the HVAC system on in a part of the previous timestep, the static setpoints of IND IMAC,
and `AddAccis` with comfort standard 24) were decided on 2026-11-19 by Claude Code, to which the author delegated them;
the question of 2026-11-18 on the digits of the curves of the VRF systems in the output IDFs of AddAccis and the
question of 2026-11-17 on the range of the bisection of comfort standard 24 were answered on 2026-11-18, the question
of 2026-11-12 on the validation study of F3 and that of 2026-11-13 on checks 1 and 2 of the verification were decided
on 2026-11-13, and the six questions that were open after session 3 of the review of 1.2.0, on 2026-11-12 (see
"Answered" below).

## Answered

The choices that the work of pull request 12 (2026-12-09 to 2026-12-12) marked as provisional in [[decisions.md]] and
the questions for the author of the entries of `TODO.md`, which were not questions of this file, were answered by the
author on 2026-12-13: given the whole list as 22 points with a recommendation for each one, they answered "Sí, todas":
see
[[decisions.md#2026-12-13 — The verdicts of the author on the provisional choices of pull request 12 and on the questions of TODO.md|the verdicts of 2026-12-13]].
What only the author can do stays in `TODO.md`: the page of notebook 11, the review of the setpoints of the ATHB in
mixed mode, the spreadsheet of the full table of the setpoints, and the entries of the validation study of block F and
of the message to Ruiji Sun. The issue for eppy was among them until 2026-12-22, when the author decided not to send
it: see
[[decisions.md#2026-12-22 — The time that eppy 0.6 takes to write the objects with many fields is not reported to eppy|the decision of that day]].
The entry of the message to Ruiji Sun left `TODO.md` that day too, since he had answered on 2026-12-04: see
[[decisions.md#2026-12-22 — Ruiji Sun confirmed the SET of the causal model, and the validation study of F3 was simulated out of the repository|his answers]].

The question of 2026-12-09 on how the models keep the arguments of the hooks of the SET (as the lines of an EMS
program that nothing runs, `HookArguments`, with a line `set HookArg_<argument> = <number>` for each one: option (a),
implemented provisionally for the parameters types `'set setpoints'` and `'sun2026 setpoints'` of the parametric
module; the other options were a file next to the IDF, the hooks pickled for the workers and comments in the IDF)
was answered by the author that day: offered, among the extensions of that work, the arguments of the hooks of the
ATHB and of the PMV kept the same way, and `run_ep`, the GUI and check 4 of `verify_accim_simulation` using the kept
arguments, he asked for all of them ("me parece bien, hazlas todas"), which Claude Code took as his acceptance of the
design, and told him so: see
[[decisions.md#2026-12-09 — The models keep the arguments of the hooks of the SET, and the parametric module simulates each model with the hook made from it|the decision of 2026-12-09]].
The same day he decided how accim writes the models with eppy 0.6, which was not a question of this file: see
[[decisions.md#2026-12-09 — accim writes the models with eppy, and with a table of the units of the fields by default with eppy 0.6|its decision]].

The four questions of 2026-11-18 (the windows of the model on the design days in full air-conditioning, `vrf_ac`, with
which the VRF systems of the sample model were sized with its windows open at -4 °C; check 2 with the HVAC system on in
a part of the previous timestep; the range of 85 % and the running means below 15 °C of the static setpoints of IND
IMAC; and whether `AddAccis` writes comfort standard 24 with the fallback of the EMS) were decided by Claude Code on
2026-11-19, to which the author delegated them ("Toma las decisiones que consideres mejores y continua trabajando"):
option (a) of each one, its recommendation, which keep their context: see
[[decisions.md#2026-11-19 — The four questions of 2026-11-18, decided by delegation of the author|the decisions of 2026-11-19]].

The question of 2026-11-18 on whether the output IDFs of `AddAccis` keep all the digits of the curves of the VRF
systems (eppy wrote four coefficients of the curves of the indoor units with 7 significant digits in them, and the
models of `add_accis_to_idf` had all of them, so the results differed in their last digits by the function that made
the model) was answered by the author on 2026-11-18 ("Sí, hazlo"): option (b), the recommendation of Claude Code,
`AddAccis` and the parametric module keep all the digits; extended to the numbers of the input models and to the other
files of models that accim writes: see
[[decisions.md#2026-11-18 — accim keeps all the digits of the numbers of the models that it writes|the decision of 2026-11-18]].

The question of 2026-11-17 on the range of the bisection of comfort standard 24 with the mean radiant temperature of
the zones (with `tr_mode='zone'`, the hooks of the SET looked for the air temperature within `temperature_range`, 10
to 40 °C, so where the mean radiant temperature of a zone was high, the air temperature of the heating setpoint
stopped at 10 °C and the heating setpoint was above that of the causal SET model) was answered by the author on
2026-11-18: option (c), the recommendation of Claude Code, `temperature_range` as the range of the setpoints given to
the thermostats with both values of `tr_mode` (the bisection of the air temperature from 2·low − MRT to 2·high −
MRT): see
[[decisions.md#2026-11-18 — The range of the setpoints of comfort standard 24 with the mean radiant temperature of the zones|the decision of 2026-11-18]].

The questions on the scope and the technology of the GUI, on the names of the arguments of accim 1.0.0, on the EMS
code of the comfort standards of each output IDF of `AddAccis` (option 1, as implemented), on the design days of
`vrf_mm` (option (a): the same rule as `ex_mm`) and on the `schedule` of `set_clothing_method` of A5 (option (b): the
clothing insulation schedule, and another argument for `CalculationMethodSchedule`) were answered: see
[[decisions.md]]. The 36 provisional decisions of the proposals of 1.2.0 (2026-11-09 and 2026-11-10)
were answered on 2026-11-10 (`notes/PROPUESTAS_MEJORAS_post_1.1.0_v04.md` §5): see [[decisions.md#2026-11-10 — The verdicts of the author on the 36 provisional decisions of the proposals of 1.2.0|the verdicts of 2026-11-10]]. The 23 provisional decisions of the session of the review v04 (2026-11-10 and 2026-11-11) were answered on
2026-11-11 (the verdicts of the handoff of Claude Science, §3), but for two that stayed open until 2026-11-12, pending the author with Ruiji Sun (the SET of the indicators of F3 and the static reference of case (i) of its validation study): see
[[decisions.md#2026-11-11 — The verdicts on the 23 provisional decisions of the session of the review v04|the verdicts of 2026-11-11]]. The six questions left open after session 3 of the review of 1.2.0 (the eight findings of the self-audit of session 2 that needed a decision of the author, the details of tasks S4 and S1, comfort standards 9 and 10, and those two of F3) were decided on 2026-11-12 by Claude Code for the author, who delegated them: see [[decisions.md#2026-11-12 — The decisions on the six questions left open after session 3 of the review of 1.2.0|the decisions of 2026-11-12]].

The question of 2026-11-13 on what checks 1 and 2 of `verify_accim_simulation` report, now that they find the zones
and the windows with ':' in their names, was answered by the author that day ("Haz los checks 1 y 2", the
recommendation: check 1 apart from the mismatches, an exact check 2, and one implementation for the function and the
class): see
[[decisions.md#2026-11-13 — Checks 1 and 2 of the verification: check 1 apart, an exact check 2, and one implementation|the decision of 2026-11-13]].

The question of 2026-11-12 on the validation study of F3 (the air speed of the fans of case (iv) in the heating
setpoint of the causal SET model, and the limiter of the drift with setpoints that change within the day) was
decided on 2026-11-13 by Claude Code for the author, who asked for it: the fans are those that the occupants
control (the heating setpoint of still air, `air_speed_heating`), their air speed is that of all the hours of the
cooling season, and the limiter stays as it is; provisional, to be agreed with the authors of the models: see
[[decisions.md#2026-11-13 — The validation study of F3: the fans that the occupants control, and the limiter of the drift with the setpoints of a hook|the decisions of 2026-11-13]].
