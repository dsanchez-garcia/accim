---
title: Comfort standards checked against their sources
type: review
tags: [review, comfort-standards, record]
created: 2026-12-22
---

# Comfort standards checked against their sources

It answers finding RES-15 of `code-review-2026-12-22.md`. No code was changed with it: the tables below say what accim had
until 2026-12-29. That day the author accepted what was proposed for the differences ([[decisions.md]]), and the code has
since what the next section says.

## What accim has since 2026-12-29

| CS | Item | Until then | Now | Source |
|---|---|---|---|---|
| 3 | Metric | PMOT, 30 days | exponential mean, α = 0.8: RMOT or, with the weather file, that of the EMS (`rmot_alpha`), as 23 | equation 6 |
| 4, 5 | Metric | PMOT | 7 previous days, α = 0.8 (`rmot_7day`) | [GBT] 5.2.4 |
| 4, 5 | 18 to 28 and 16 to 30 °C | limits of the outdoor temperature | limits of the setpoints, 2 K apart at least | the same |
| 4, 5 | Applicability limits | those | 7.8 to 29 and 3.7 to 31.3 °C (4), 11.3 to 32.5 and 7.2 to 34.8 °C (5), only for the hour counters | [Yao22] table 6 |
| 6 | Metric | PMOT | weights of EN 15251, 7 days (`rmot_7day`) | equation 3 |
| 7, 8 | Static, 85 %, comfort mode 2 | 25.72 and 20.77; 27.89 and 24.26 °C | 24.5 and 19.5; 26.5 and 22.5 °C | the table of the documentation |
| 11 | Comfort mode 0 | none | the line of the Indian building code | the same |
| 13 | Metric | PMOT | α = 0.65 (`rmot_alpha`) | equation 6 |
| 13, 14 | Static heating setpoint of the day | until noon | until midnight | [NCC22] |
| 14 | Metric | PMOT | α = 0.6 (`rmot_alpha`): the paper does not give its α (below) | section 2 of the paper |
| 15, 16 | Metric | PMOT | α = 0.6 (`rmot_alpha`) | equation 1 |
| 18, 20 | Limits of the summer | from 23, and to 45 °C | from 22, and to 40 °C | the data of the paper |
| 21 | Metric | PMOT | weights of EN 15251, 7 days (`rmot_7day`) | equation 4 |
| 21 | Upper limit | 20 °C | 12 °C | table 5 |

The equations of 13, 15 and 16 stop at the seventh day (95.1 % of the weight with α = 0.65, 97.2 % with 0.6). That of 13 is
divided by the sum of its weights (equation 6 of its paper); those of 15 and 16 are not. accim has the recursive mean, with
all the days before. In a year of Seville, Chicago and San Francisco:

| Difference of the outdoor mean, K (average and largest) | Seville | Chicago | San Francisco |
|---|---|---|---|
| α = 0.65: the recursive one less the series as it is written | 0.90, 1.50 | 0.49, 1.37 | 0.68, 0.90 |
| α = 0.6: the same | 0.52, 0.86 | 0.28, 0.79 | 0.39, 0.53 |
| α = 0.65: the recursive one and the series divided by its weights | 0.10, 0.41 | 0.18, 0.75 | 0.07, 0.27 |
| α = 0.6: the same | 0.06, 0.24 | 0.11, 0.44 | 0.04, 0.16 |

The comfort temperature of accim for 13 is thus 0.03 K from that of its paper on average in Seville (0.11 K at most) and, if
the authors of 15 and 16 did not divide theirs, 0.3 K (15) and 0.05 K (16) above them.

The weights of 14 were looked for in the literature on 2026-12-29, and no publication that could be read has them. The model
is already in Kim et al. (2016), 9th Windsor Conference, equations 6 to 8, with the same words. Its figure 12, the
events of air conditioning against the outdoor mean of their day, points to α = 0.6: its two warmest days with cooling are at
26.69 and 26.62 °C, and with the observations of Bankstown Airport, the station of the climate of Sydney of that paper, the
means of 7 days are 26.71 and 26.62 °C with α = 0.6, 26.12 and 26.05 with 0.7, 25.58 and 25.38 with 0.8, and 25.66 and
25.50 with the weights of EN 15251, those of the case study of the author (2024), which accim had for some hours of
2026-12-29. 0.6 is also the α of 15 and 16 (Rupp et al., 2018), of the same laboratory. It is an inference: the paper does
not say which stations its homes have, and with other stations of Sydney the best α is another one (0.5 to 0.7, and never
0.8). The author decided that day that it is 0.6. The setpoints of comfort mode 3 with it are 0.08 K on average from those
with the weights of EN 15251 in Seville, 0.10 in Chicago and 0.07 in San Francisco, and 0.34, 0.90 and 0.31 K at most, and
the hours within the applicability limits are the same percentages.

The other items of the summary stay as they were (the hours of the CTE, the static setpoints
of the winter of 1, the limits of 3 and 11, the bands of 90 % of 14 to 16, the names of the bands of 13 and the winter band
of 20), and the documentation says them (section 4.2 of the detailed use).

On 2026-12-29 the papers of 2, 3, 6 and 9 to 20 were read (section "Second reading"): the summary has the verdicts of that
day for them, and the sections 2, 3, 6 and 9 to 20 are those of the first reading, kept as they were.

## Summary

"Line" is the slope and the intercept; "metric", the outdoor temperature. Keys such as [Yao22] are in "Sources".

| CS | Name | Verdict | Differences, in one line |
|---|---|---|---|
| 0 | ESP CTE | differs | hours one later; 25 °C from 8 to 16 h and all year, where the CTE gives none |
| 1 | INT EN16798 | adaptive: matches | static, winter: category III 18 (19 in [Olesen]); upper limits |
| 2 | INT ASHRAE55 | adaptive: matches | static values of ISO 7730 not verified in ISO 7730 |
| 3 | JPN Rijal | **differs** (metric) | the paper has an exponential mean, α = 0.8; the line matches; no bands or limits in it |
| 4 | CHN GBT50785 Cold | **differs** | the limits are of the indoor temperature; the metric is a 7-day one |
| 5 | CHN GBT50785 HotMild | **differs** | as 4 |
| 6 | CHN Yang | **differs** (metric) | 7-day mean with the weights of EN 15251; the lines and the limits match |
| 7 | IND IMAC C NV | matches | (static setpoints of 80 and 85 % not verified here) |
| 8 | IND IMAC C MM | matches | (static setpoints of 80 and 85 % not verified here) |
| 9 | IND IMAC R 7DRM | matches | - |
| 10 | IND IMAC R 30DRM | matches | - |
| 11 | IND Dhaka | line, offsets match | the paper does not say which mean its outdoor temperature is, and has no limits |
| 12 | ROU Udrea | matches | (static setpoints not verified) |
| 13 | AUS Williamson | **differs** (metric) | 7-day mean, α = 0.65; the bands of 80 and 90 % swapped, of another concept; static heating: 20 °C until noon, the code says midnight |
| 14 | AUS DeDear | **differs** (metric) | weighted 7-day mean; the 90 % offset is not in the paper; static heating as 13 |
| 15 | BRA Rupp NV | **differs** (metric) | 7-day mean, α = 0.6; the 90 % offset is not in the source |
| 16 | BRA Rupp AC | **differs** (metric) | as 15; the source has no band of 90 % at all (minimum discomfort 13 %) |
| 17 | MEX Oropeza Arid | lines, limits match | the paper has the outdoor temperature of the hour, not a mean, and no bands of 80 and 90 % |
| 18 | MEX Oropeza DryTropic | lines match | as 17; the summer limits, from 23 °C, where the data begin at 22 |
| 19 | MEX Oropeza Temperate | lines, limits match | as 17 |
| 20 | MEX Oropeza HumTropic | lines match | as 17; the summer limit, 45 °C, where the data end at 40; the winter offset, 2 K, where the lines give 0.5 |
| 21 | CHL Perez-Fargallo | **differs** | upper limit 12, not 20 °C; 7-day weighted metric; no line below 6.5 °C |
| 22 | INT ISO7730 | not verified | the same values were seen as those of EN 16798-1, not in ISO 7730 |
| 23, 24, 99 | - | not covered | 23 and 24 were checked in November 2026; 99 is the model of the user |

**The doubt of RES-15 is confirmed for 4, 5 and 21 with sources that state it, and for 3 with a paper of the same
authors on the same survey, not with the paper that accim cites. Standards 15 and 16 have the same problem.**

## Second reading, 2026-12-29: the papers of 2, 3, 6 and 9 to 20

The papers themselves were read (*source*), in the copies of the author. What was in doubt in the first reading:

| CS | Item | accim | Paper | Verdict | Where in the paper |
|---|---|---|---|---|---|
| 2 | Lines, 80 % | 0.31·T + 17.8 ± 3.5 | 0.31·T + 21.3 and 0.31·T + 14.3 | matches | ASHRAE 55-2013, 5.4.2.2 |
| 2 | Limits, metric | 10 to 33.5; PMOT, 30 days | above 10 and below 33.5; arithmetic mean of 7 to 30 previous days | matches | the same, 5.4.1 and 5.4.2.1 |
| 3 | Line | 0.48·T + 14.4 | 0.480·T + 14.4 | matches | table 13: free running (neither heating nor cooling in use), n = 25 177 |
| 3 | Metric | PMOT, 30 days | exponential running mean, α = 0.80 | **differs** | equation 6 and the text after it |
| 3 | Offsets, limits | ±3.5, ±2.5; 5 to 30 | none | not in the paper | - |
| 6 | Upper, 80 % and 90 % | 0.30·T + 25.9, 0.30·T + 23.6 | the same | matches | equations 6 and 8 |
| 6 | Lower, 80 % and 90 % | 0.32·T + 14.88, 0.31·T + 17.14 | the same | matches | equations 7 and 9 |
| 6 | Limits | -7 to 30 | the range of its running mean, -7 to 30 | matches | section 3.1.3 |
| 6 | Metric | PMOT, 30 days | 7 previous days, weights of EN 15251 (1, 0.8, 0.6, 0.5, 0.4, 0.3 and 0.2 over 3.8) | **differs** | equation 3 |
| 9, 10 | Lines, metrics | 0.39·T + 18.42 (7 days), 0.42·T + 17.6 (30) | the same | matches | figure 15 |
| 9, 10 | Offsets, limits | ±3.6, ±2.15; 5.5 to 33 | the same, for both | matches | section 4.4 and figure 15 |
| 11 | Metric | PMOT, 30 days | called a mean, without its period; its figures have the temperature of each vote | undefined in the paper | equation 8, figures 12 and 13 |
| 11 | Offsets | ±3.5 (80 %), ±2.5 (90 %) | the same | matches | section 3.7 and figure 13; the labels of equations 11 to 14 are swapped in print |
| 11 | Limits | 5.5 to 33 | none; the data go from 12 to 41 | not in the paper | figure 13 |
| 12 | Metric | PMOT, 30 days | arithmetic mean of the 30 previous days | matches | section 4.6 |
| 12 | Offsets | ±2.89 (80 %), ±1.7 (90 %) | the same | matches | table 5 |
| 12 | Limits | 10 to 33.5 | the same | matches | figure 5 |
| 13 | Metric | PMOT, 30 days | exponential mean of 7 days, α = 0.65 | **differs** | equation 6 and section 3.2.3 |
| 13 | Offsets | ±4.55 (80 %), ±3.45 (90 %) | widths of 6.9 K (80 %) and 9.1 K (90 %) | see below | section 4.4, equations 10 to 13 |
| 13 | Limits | 10 to 25 | the same | matches | section 5 |
| 14 | Metric | PMOT, 30 days | weighted 7-day mean of ASHRAE 55, α not given | **differs** | section 2 |
| 14 | Offsets | ±4.5 (80 %), ±3.5 (90 %) | ±4.5 (80 %) only | matches; 90 %, not in the paper | equations 3 and 4 |
| 14 | Limits | 8 to 27 | the same | matches | section 3 |
| 15, 16 | Metric | PMOT, 30 days | exponential mean of 7 days, α = 0.6 | **differs** | equation 1 |
| 15, 16 | Lines, 80 % offsets, limits | as in the first reading | the same | matches | equations 5 and 6, table 9, figures 7 and 8 |
| 17 to 20 | Lines, winter | 0.48·T + 13.9, 0.84·T + 5.3, 0.27·T + 17.9, 0.38·T + 15.7 | the same | matches | table 2, heating |
| 17 to 20 | Lines, summer | 0.59·T + 9.6, 0.96·T - 3.6, 0.53·T + 10.3, 0.47·T + 9.07 | the same | matches | table 2, cooling |
| 17 to 20 | Metric | PMOT, 30 days | the outdoor temperature of the hour of each answer | no mean in the paper | section 2.3 |
| 17 to 20 | 90 % offsets, winter | ±2, ±2, ±2, ±2 | 2, 2, 2 and 0.53 K | 20 differs | figures 4 to 7, see below |
| 17 to 20 | 90 % offsets, summer | ±2, ±2, ±1, ±5 | 2, 2, 1 and 5 K | matches | the same |
| 17 to 20 | Limits, winter | 11.25-25.25, 15.5-27.5, 5-25.25, 13-29.75 | the range of the data | matches | the same |
| 17 to 20 | Limits, summer | 23-45, 23-34, 11.75-25.25, 23-45 | the range of the data: 22-34 in 18 and 23-40 in 20 | 18 and 20 differ | the same |
| 17 to 20 | Seasons | summer from day 122 to 295 | surveys in the winter and summer holidays, no dates of the seasons | not in the paper | section 2.3 |

- **13, the bands.** The paper calls 80 % the narrow band and 90 % the wide one, because they are those that hold 80
  and 90 % of the acceptable votes: a coverage, which the paper itself tells apart from the acceptability of ASHRAE 55.
  accim gives the narrow one to category 90 and the wide one to category 80, as in its other comfort standards.
- **17 to 20, the bands.** The paper has a line for the dwellings in free running and another one for those with air
  conditioning, with the same slope, and its table 2 has their mean, which is the line of accim. The offsets of
  category 90 are the distance from that mean to each of the two lines, and those of category 80 are 1 K wider: the
  paper has no acceptability of 80 or 90 %. The two lines of the thesis [Sanchez21] of the first reading are thus
  explained: + 11.62 is that of free running, and + 9.60 the mean.
- **The static setpoints** of these papers were not looked for.

### The outdoor temperature

accim reads PMOT (the arithmetic mean of the 30 previous days) in 3, 6, 13, 14, 15, 16 and 21, whose papers have a mean
of the last days that weighs the nearest ones more. How much the comfort temperature (in 6, which has none, the
heating setpoint of category 80) changes with that of the paper, in K, on average and at most, in a year of three
weather files (with the daily means of each file):

| CS | Metric of the paper | Seville | Chicago | San Francisco |
|---|---|---|---|---|
| 3 | α = 0.80 | 0.7, 2.0 | 1.1, 5.0 | 0.3, 1.0 |
| 6 | 7 days, weights of EN 15251 | 0.6, 1.8 | 0.9, 4.3 | 0.3, 0.9 |
| 13 | 7 days, α = 0.65 | 0.5, 1.5 | 0.8, 3.8 | 0.2, 1.0 |
| 14 | 7 days weighted (here, α = 0.8) | 0.5, 1.4 | 0.7, 3.5 | 0.2, 0.7 |
| 15 | 7 days, α = 0.6 | 1.1, 3.6 | 1.7, 8.0 | 0.6, 2.0 |
| 16 | the same | 0.2, 0.6 | 0.3, 1.3 | 0.1, 0.3 |
| 21 | 7 days, weights of EN 15251 | 1.2, 3.7 | 1.9, 9.1 | 0.6, 2.0 |

The days within the applicability limits change too: with 15, 71 of the 365 days of Seville are within them with one
of the two means and not with the other. The EMS of accim can already calculate these means, as it does for 9 and 23:
the outdoor metric `rmot_alpha` (α from 0.6 to 0.9), `rmot_7day` (the weights of EN 15251: that of 6 and 21) and the RMOT of
EnergyPlus (α = 0.8). Whether these comfort standards change is a decision of the author, since it changes their
results, as with 9 and 10 in accim 1.2.0 (`../TODO.md`).

## How this was done

- **Code**: `accim/sim/ems/setpoint_lines.py`, `accim/sim/ems/program_lines.py` (`SET_COMF_TEMP`,
  `SET_APP_LIMITS`, `APPLY_CAT`), `accim/sim/standards.py`, the sensors in `accim/sim/ems/objects.py`, and the
  table of references of `docs/source/4_detailed use.md`. In the code, `PMOT` is the running mean of the ASHRAE
  55 model of EnergyPlus (30 days, arithmetic, according to the documentation of accim), and `RMOT`, that of its
  CEN 15251 model (exponential, α = 0.8, 7 days). `Tout_metric` is the 7-day arithmetic mean of standard 9.
  `ACSTall` and `ACSTaul` are always compared with the outdoor metric.
- **Search**: web searches for each standard and paper, then the text of the open documents that could be opened.
  The publisher pages of most papers refused automated reading, so most of the original papers were **not** read.
- **Evidence**, from stronger to weaker:
  - *source*: the paper or standard itself, or the thesis of its author with the same study;
  - *second-hand*: another publication that quotes the numbers;
  - *extract*: only the text that a search result showed of a page (abstract or table), not the page.
- "Matches" is only written where the number was seen in one of these. The documentation of accim, its notes and
  the papers on accim are not evidence here.

## 0. ESP CTE

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| Cooling, night | 27 until 8 h and from 23 h | 27 from 0 to 7 h and from 23 h | differs, 1 h | [CTE] table a |
| Cooling, morning | 25 from 8 to 16 h | no setpoint from 7 to 15 h | differs | [CTE] table a |
| Cooling, evening | 25 from 16 to 23 h | 25 from 15 to 23 h | differs, 1 h | [CTE] table a |
| Cooling, months | all year | June to September only | differs | [CTE] table a |
| Heating, night | 17 until 8 h and from 23 h | 17 from 0 to 7 h and from 23 h | differs, 1 h | [CTE] table a |
| Heating, day | 20 from 8 to 23 h | 20 from 7 to 23 h | differs, 1 h | [CTE] table a |
| Heating, months | all year | January to May, October to December | differs | [CTE] table a |

The table read is that of the edition of 2022 (second-hand copy); accim cites the edition of 2013, not read. The
fallback to the CTE of standards 1 and 2 (comfort mode 1) has the hours of the source (7, 15 and 23) and no
cooling from 7 to 15 h (50 °C), so the two codes of accim for the same table do not agree. It is possible that
the hour of difference in standard 0 is deliberate (summer time); nothing in the code says so.

## 1. INT EN16798

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| Line | 0.33·T + 18.8 | 0.33·T + 18.8 | matches | [Yao22] table 6 |
| Offsets, category I | +2 / -3 | +2 / -3 | matches | [Yao22] table 6, [IEA69] table 3 |
| Offsets, category II | +3 / -4 | +3 / -4 | matches | the same |
| Offsets, category III | +4 / -5 | +4 / -5 | matches | the same |
| Limits | 10 to 30, both | 10 to 30, both | matches | the same |
| Metric | RMOT | exponential running mean, α = 0.8 | matches | [IEA69] section on table 3 |
| Static, summer | 23.5-25.5, 23-26, 22-27 | the same | matches | [Olesen] table 1 |
| Static, winter, lower | 21, 20, 18 | 21, 20, 19 | III differs | [Olesen] table 1 |
| Static, winter, upper | 25, 25, 25 | 23, 24, 25 | I, II differ | [Olesen] table 1 |

All second-hand: EN 16798-1 itself was not read. [Olesen] gives the values for sedentary work; the winter values
of accim may come from another table of the standard (dwellings, or ranges for energy calculations), which was
not seen.

## 2. INT ASHRAE55

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| Line | 0.31·T + 17.8 | 0.31·T + 17.8 | matches | [PF18] equation 5, [Yao22] table 6 |
| Offsets | ±3.5 (80 %), ±2.5 (90 %) | the same | matches | [PF18] section 4.2 |
| Limits | 10 to 33.5 | 10 to 33.5 | matches | [PF18] section 4.2, [Yao22] table 6 |
| Metric | PMOT, 30 days | mean of 7 to 30 days, or weighted | matches | [Yao22] notes of table 6 |
| Static setpoints | 27/22, 25/19; 26/23, 24/20 | - | not verified | see standard 22 |

Second-hand: the standard itself was not read.

## 3. JPN Rijal

The paper that accim cites (Rijal et al., 2019) could not be opened. The evidence is another paper of the same
authors on the four-year survey of dwellings in Kanto, [Rijal18].

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| Slope | 0.48 | 0.481 | matches, rounded | [Rijal18] equation 4 |
| Intercept | 14.4 | 14.3 | differs by 0.1 | [Rijal18] equation 4 |
| Metric | PMOT | exponential running mean, α = 0.80 | **differs** | [Rijal18] equation 4 and figure 9 |
| Mode | "mixed mode" (documentation) | free running (n = 25 054) | differs | [Rijal18] equation 4 |
| Offsets | ±3.5, ±2.5 | - | not verified | they are those of ASHRAE 55 |
| Limits | 5 to 30 | - | not verified | - |
| Static, cooling | 28 (80 %), 27 (90 %) | 28 | 28 matches, 27 no | [CoolBiz], extract |
| Static, heating | 18 (80 %), 19 (90 %) | 20 (Warm Biz) | differs | [CoolBiz], extract |

- The paper of 2019 may have another equation (0.48 and 14.4) of the same survey: the intercept is not a finding
  until that paper is read. Another paper on the survey, [Sasaki19], also uses the running mean `Trm` (its
  equations 8 to 10), so none of the texts read uses a 30-day mean.
- `RMOT` is the metric of accim that corresponds to `Trm` with α = 0.8.

## 4 and 5. CHN GBT50785 Cold, and HotMild

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| 4, I, upper | 0.77·T + 12.04 | 0.77·T + 12.04 | matches | [IEA69] table 3 |
| 4, I, lower | 0.87·T + 2.76 | 0.87·T + 2.76 | matches | [IEA69] table 3 |
| 4, II, upper | 0.73·T + 15.28 | 0.73·T + 15.28 | matches | [IEA69] table 3 |
| 4, II, lower | 0.91·T - 0.48 | 0.91·T - 0.48 | matches | [IEA69] table 3 |
| 5, I, upper | 0.77·T + 9.34 | 0.77·T + 9.33 | differs by 0.01 | [IEA69] table 3 |
| 5, I, lower | 0.87·T - 0.31 | 0.87·T - 0.31 | matches | [IEA69] table 3 |
| 5, II, upper | 0.73·T + 12.72 | 0.73·T + 12.72 | matches | [IEA69] table 3 |
| 5, II, lower | 0.91·T - 3.69 | 0.91·T - 3.69 | matches | [IEA69] table 3 |
| Limits, I | **outdoor** 18 to 28 | **indoor** 18 to 28 | **differs** | [GBT] commentary of 5.2.4 |
| Limits, II | **outdoor** 16 or 18 to 28 or 30 | **indoor** 16 to 30 | **differs** | [GBT] commentary of 5.2.4 |
| Metric | PMOT, 30 days | weighted mean of 7 days, α = 0.8 | **differs** | [GBT] 5.2.4 |

[Yao22] (table 6) gives the same eight lines, rounded to one decimal.

**The limits.** Three texts agree that 18, 28, 16 and 30 °C are indoor operative temperatures:

- the commentary of clause 5.2.4 says it of the "室内体感温度" (the indoor operative temperature) of level I, and gives
  16 °C and 30 °C as the lower and upper limits of level II;
- [IEA69] heads the column of its table 3 with "Top" (operative temperature): "18-28" and "16-28 (30)";
- [Yao22] gives the *outdoor* ranges, and they are others: 7.8 to 29 °C (group 1, I), 3.7 to 31.3 °C (1, II),
  11.3 to 32.5 °C (2, I) and 7.2 to 34.8 °C (2, II). They are the outdoor temperatures at which the lines reach
  the indoor limits (0.77·7.8 + 12 = 18; 0.87·29 + 2.8 = 28).

The tables 5.2.4-1 and 5.2.4-2 of the standard were not visible in the copy read (they are images).

**Consequence**, by hand, with standard 4 and category I. The source is read as its lines, kept between the
indoor limits of 18 and 28 °C:

| Outdoor mean | accim, heating / cooling | Source, lower / upper |
|---|---|---|
| 10 | 18.4 / 25.9 | 18.0 / 19.7 |
| 18 | 18.4 / 25.9 | 18.4 / 25.9 |
| 22 | 21.9 / 29.0 | 21.9 / 28.0 |
| 28 | 27.1 / 33.6 | 27.1 / 28.0 |

With `compute_setpoints`, `Seville_Present.epw` and comfort mode 3 (the first day left out), the cooling setpoint
of standard 4 reaches 33.5 °C (category 1) and 36.3 °C (category 2), and that of standard 5, 30.8 and 33.8 °C. It
is over the indoor limit of the standard (28 or 30 °C) in 3024 and 3240 hours of the year (4), and in 2040 and
2424 hours (5).

## 6. CHN Yang

| Item | accim | Source | Verdict |
|---|---|---|---|
| Upper, 80 % and 90 % | 0.30·T + 25.9, 0.30·T + 23.6 | - | not verified |
| Lower, 80 % and 90 % | 0.32·T + 14.88, 0.31·T + 17.14 | - | not verified |
| Limits | -7 to 30 | - | not verified |
| Metric | PMOT | - | not verified |

Only the abstract and the bibliographic record were found. A review quotes, for the same study, a regression of
the thermal sensation on the indoor temperature, which accim does not use (extract).

## 7 and 8. IND IMAC C NV, and MM

| Item | accim | Source | Verdict | Where in [Manu16] |
|---|---|---|---|---|
| 7, line | 0.54·T + 12.83 | 0.54·T + 12.83 | matches | table 8 and conclusions |
| 7, offsets, 80 / 85 / 90 % | ±4.1 / ±3.3 / ±2.4 | the same | matches | table 10 |
| 7, limits | 12.5 to 31 | 12.5 to 31 | matches | abstract and conclusions |
| 8, line | 0.28·T + 17.87 | 0.28·T + 17.87 | matches | table 8 (17.9 in the conclusions) |
| 8, offsets, 80 / 85 / 90 % | ±5.9 / ±4.8 / ±3.5 | the same | matches | table 10 |
| 8, limits | 13 to 38.5 | 13 to 38.5 | matches | abstract and conclusions |
| Metric | PMOT, 30 days | 30-day outdoor running mean | matches | conclusions |

The paper itself was read (*source*). The National Building Code of India gives the same lines, with ±2.38 K (NV)
and ±3.48 K (MM) for 90 % [TERI], or ±3.46 K (MM) in an extract of the code: the rounding of the paper is another
one.

Static setpoints (7 to 10, comfort modes 0 and 1): the line 0.078·T + 23.25, ±1.5 K for 90 % and the 30-day mean
**match** [TERI], table 2 (second-hand). The ±2.72 K of 80 % and ±2.11 K of 85 % were not looked for again here.

## 9 and 10. IND IMAC R 7DRM, and 30DRM

The paper (Rawal et al., 2022) could not be opened: one host did not answer, and the other refused. Only extracts
of its abstract were seen.

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| 9, line | 0.39·T + 18.42 | - | not verified | - |
| 9, metric | 7-day arithmetic mean | - | not verified | - |
| 9, limits | 5.5 to 33 | 5.5 to 33, for the 30-day mean | not verified for 7 days | abstract, extract |
| 10, line | 0.42·T + 17.6 | - | not verified | - |
| 10, metric | PMOT, 30 days | 30-day outdoor running mean | matches | abstract, extract |
| 10, limits | 5.5 to 33 | 5.5 to 33 | matches | abstract, extract |
| Offsets | ±3.6 (80 %), ±2.15 (90 %) | - | not verified | - |

The documentation of accim says that both models were read in the paper in November 2026 (its section 4.4 and
figure 15). This check does not repeat it, and does not contradict it.

## 11. IND Dhaka

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| Line | 0.75·T + 5.37 | 0.75·T + 5.37 | matches, second-hand | [Yao22] table of adaptive models |
| Metric | PMOT, 30 days | "Tout" in the review, not defined | not verified | the same |
| Offsets | ±3.5, ±2.5 | - | not verified | they are those of ASHRAE 55 |
| Limits | 5.5 to 33 | - | not verified | they are those of IMAC-R (9 and 10) |

The review writes `Trm` for the models with a running mean and `Tout` for this one. The limits are those of a
paper of other authors, seven years later: the reason should be looked for.

## 12. ROU Udrea

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| Line | 0.25·T + 19.7 | 0.25·T + 19.7 | matches, second-hand | [Energies22] |
| Metric | PMOT, 30 days | mean of 7 to 30 days, or weighted | compatible, second-hand | [Energies22] |
| Offsets | ±2.89 (80 %), ±1.7 (90 %) | - | not verified | - |
| Limits | 10 to 33.5 | - | not verified | they are those of ASHRAE 55 |
| Static setpoints | 27/20 (80 %), 25.5/21.5 (90 %) | - | not verified | - |

[Energies22] defines the running mean for the adaptive models in general, not for this one.

## 13 and 14. AUS Williamson, and DeDear

| Item | accim | Source | Verdict | Where |
|---|---|---|---|---|
| 13, line | 0.26·T + 15.9 | 0.26·T + 15.9 | matches, second-hand | [Yao22] table of models |
| 13, offsets | ±4.55 (80 %), ±3.45 (90 %) | - | not verified | - |
| 13, limits | 10 to 25 | - | not verified | - |
| 14, line | 0.26·T + 16.75 | 0.26·T + 16.75 | matches, second-hand | [Yao22] table of models |
| 14, offset, 80 % | ±4.5 | width of 9 K | matches | abstract, extract |
| 14, offset, 90 % | ±3.5 | - | not verified | - |
| 14, limits | 8 to 27 | - | not verified | - |
| Metric, both | PMOT, 30 days | prevailing mean (Tpma) | name matches | [Yao22], extract |

A prevailing mean can be of 7 to 30 days, or weighted: which one each paper calculates was not verified. An
extract gave ±4.5 and ±3.5 K for "80 %" and "90 %" without a clear author, so it is not used.

Static setpoints (comfort modes 0.X and 1.X), category 80, against the National Construction Code [NCC22]:

| Item | accim | Source | Verdict |
|---|---|---|---|
| Cooling, day, zones 1-3, 4, 5, 6-7, 8 | 27, 26, 25, 24, 23 | the same | matches |
| Cooling, hours of the day | 6 to 23 h | 6:00 am to 11:00 pm | matches |
| Cooling, night | 24, for every zone, by the hour | 24, for the night-time zones | differs in the zones |
| Heating, day | 20 from 6 to **12 h (noon)** | 20 "from 6:00 am to 12:00 am" | **differs** |
| Heating, the rest | 18 | 18 | matches |
| Heating, climate zone 1 | as the others | none (zones 2 to 8 only) | differs |
| Category 90 | 1 K narrower | - | not in the source |

12:00 am is midnight. The code of accim has `(CurrentTime >6) && (CurrentTime < 12)`, so the heating setpoint is
18 °C from noon to midnight, where the code of Australia says 20 °C. The same lines are in the fallback of modes
1.X. The edition read is that of 2022; accim does not say which one it follows.

## 15 and 16. BRA Rupp NV, and AC

The source read is the thesis of the first author [Rupp18], whose chapter in English has the same study.

| Item | accim | Source | Verdict | Where in [Rupp18] |
|---|---|---|---|---|
| 15, line | 0.56·T + 12.74 | 0.56·T + 12.74 | matches | table 33 and figure 35 |
| 15, offset, 80 % | ±3.8 | ±3.8 (width of 7.6) | matches | equations 9 and 10 |
| 15, offset, 90 % | ±2.8 | no value | not in the source | see below |
| 15, limits | 16.9 to 24.8 | 16.9 to 24.8 | matches | figure 37 |
| 16, line | 0.09·T + 22.32 | 0.09·T + 22.32 | matches | table 33 |
| 16, offset, 80 % | ±2.1 | ±2.1 (width of 4.2) | matches | text of figure 36 |
| 16, offset, 90 % | ±1.1 | impossible with its criterion | **differs** | text of figure 36 |
| 16, limits | 16.4 to 25.7 | 16.4 to 25.7 | matches | figure 37 |
| Metric, both | PMOT, 30 days | last 7 days, weighted, α = 0.6 | **differs** | section 3.5.1.3 |

- **The 90 % offsets** are those of 80 % minus 1 K, as in ASHRAE 55. The source sets its band with the predicted
  discomfort (20 %). In air-conditioning mode the least discomfort is 13 %, so no temperature reaches 90 %. In
  natural ventilation it is 7 %; with the equations of its table 34, calculated here, 10 % gives from -3.2 to
  +0.7 K.
- The thesis presents the line of the air-conditioning mode as an illustration of a relation that is not adaptive
  (R² = 0.02).
- **Static setpoints** against NBR 16401-2:2008, second-hand in [LabEEE]: 22.5 to 25.5 (summer) and 21 to 23.5 °C
  (winter) **match** category 80 of comfort mode 1. Those of category 90 (25/23, and 23/23 in the cold season,
  with no dead band) and of comfort mode 0 (25/20) were not found in it: the values of the standard are for 80 %.

## 17 to 20. MEX Oropeza

The paper (Oropeza-Perez et al., 2017) could not be opened. The only equations found are in table 2.5 of a
master's thesis [Sanchez21], which gives two lines for each of three climates.

| Item | accim | Second-hand source | Verdict |
|---|---|---|---|
| 17, days 122 to 295 | 0.59·T + 9.6 | arid: 0.59·Trm + 9.60 (and + 11.62) | matches one of the two |
| 18, days 122 to 295 | 0.96·T - 3.6 | dry tropic: 0.96·Trm - 3.6 (and - 5.62) | matches one of the two |
| 20, days 122 to 295 | 0.47·T + 9.07 | humid tropic: 0.47·Trm + 9.07 (and + 14.07) | matches one of the two |
| 19, days 122 to 295 | 0.53·T + 10.3 | - | not verified |
| 17, the rest | 0.48·T + 13.9 | - | not verified |
| 18, the rest | 0.84·T + 5.3 | - | not verified |
| 19, the rest | 0.27·T + 17.9 | - | not verified |
| 20, the rest | 0.38·T + 15.7 | - | not verified |
| Offsets, limits and the days 121 and 295 | as in the code | - | not verified |
| Metric | PMOT, 30 days | "Trm", not defined there | not verified |

- **Which of the two lines is the right one must be looked at in the paper.** The table of the thesis can be read
  as natural ventilation and air conditioning. The differences (2.02, 2.02 and 5.00 K) are also the 90 % offsets
  of accim for 17, 18 and 20 (2, 2 and 5 K), so the second line may be a limit of the band instead. This is an
  inference.
- The paper has models for free-running and for air-conditioned buildings (its abstract). accim does not say
  which one it has.

## 21. CHL Perez-Fargallo

The paper itself was read, in the repository of a university of one of the authors ([PF18], *source*).

| Item | accim | Source | Verdict | Where in [PF18] |
|---|---|---|---|---|
| Slope | 0.678 | 0.678 | matches | equation 7, table 5 |
| Intercept | 13.51 | 13.51 (table 5), 13.602 (equation 7) | matches table 5 | the paper does not agree |
| Offsets | ±4 (80 %), ±2.5 (90 %) | the same | matches | table 5 |
| Lower limit | 6.5 | 6.5, where another line begins | see below | equations 7 and 8 |
| Upper limit | **20** | **12** | **differs** | table 5 |
| Metric | PMOT, 30 days | 7 previous days, weighted | **differs** | equation 4 |

- **Metric**: equation 4 is the approximation of EN 15251, with the weights 1, 0.8, 0.6, 0.5, 0.4, 0.3 and 0.2
  over 3.8. The paper calls it "prevailing mean outdoor air temperature", which explains the PMOT. `RMOT` is the
  nearest one.
- **Upper limit**: table 5 ends at 12 °C, and the outdoor means of the study were of 5.5 to 11.5 °C. At 20 °C the
  line gives 27.1 °C, and 31.1 °C with the offset of 80 %, far from the data.
- **Below 6.5 °C** the paper has 0.115·T + 17.17 (from 5 to 6.5 °C, from table 5) and a constant 17.75 °C (from 0
  to 5 °C). accim has the static setpoints (mode 2) or 17.9 °C (mode 3): in mode 3 the difference is of 0.2 K at
  most.

## 22. INT ISO7730

| Item | accim | Source | Verdict |
|---|---|---|---|
| Summer | 24.5 ±1, ±1.5, ±2.5 | the same ranges, for EN 16798-1 I to III [Olesen] | not verified in ISO 7730 |
| Winter | 22 ±1, ±2, ±3 | the same ranges, for EN 16798-1 I to III [Olesen] | not verified in ISO 7730 |

No text of ISO 7730 with its table of operative temperatures was found. The static setpoints "of ISO 7730" of
comfort mode 2 of the other standards are these: category C for 80 % and category B for 90 %. The equivalence of
these categories with 80 and 90 % was not found in any source. Those of 85 % (25.72, 27.89, 20.77 and 24.26, in 7
and 8) were not found either.

## 23, 24 and 99

Not covered: 23 and 24 were checked in November 2026 (see the files of `notes/attachments`), and 99 has the
coefficients of the user.

## Not verified

After the second reading, what remains of this list: the points 2, 11 (but for ASHRAE 55), 12 and 13; the static setpoints of Romania
in the point 6; and, in the others, what the papers do not have (the table of the second reading).

What remained after the first one, with what was needed to close it (all behind paywalls or hosts that refused):

1. **3**: Rijal et al. (2019): the equation with 0.48 and 14.4, the name and formula of its outdoor temperature,
   the range of 5 to 30 °C, and whether it gives any band.
2. **4 and 5**: the tables 5.2.4-1 and 5.2.4-2 of GB/T 50785-2012, for the limits of each line, and 9.33 or 9.34.
3. **6**: Yang et al. (2020): everything.
4. **9 and 10**: Rawal et al. (2022): the lines and the offsets (read in November 2026, according to the
   documentation).
5. **11**: Dhaka et al. (2015): the outdoor temperature, the offsets and the limits.
6. **12**: Udrea et al. (2018): the offsets and the limits; the Romanian static setpoints.
7. **13**: Williamson and Daniel (2020): the offsets, the limits and the averaging of the outdoor temperature.
8. **14**: de Dear et al. (2018): the 90 % offset, the limits and the averaging of the outdoor temperature.
9. **15 and 16**: whether the article of 2018 gives a band of 90 % that the thesis does not have.
10. **17 to 20**: Oropeza-Perez et al. (2017): all but the three lines above, and which building mode they are
    of.
11. **1, 2 and 22**: the texts of EN 16798-1 (winter values), ASHRAE 55 and ISO 7730 (operative temperatures).
12. **0**: the CTE of 2013, which is the edition that accim cites.
13. **3**: where the heating setpoints of 18 and 19 °C and the cooling setpoint of 27 °C come from.

## Sources

Read, whole or in the part cited:

- **[Manu16]** Manu, Shukla, Rawal, Thomas and de Dear (2016). Field studies of thermal comfort across multiple
  climate zones for the subcontinent: India Model for Adaptive Comfort (IMAC). Building and Environment 98,
  55-70. https://doi.org/10.1016/j.buildenv.2015.12.019 (read at https://opus.lib.uts.edu.au/handle/10453/41878)
- **[PF18]** Pérez-Fargallo, Pulido-Arcas, Rubio-Bellido, Trebilcock, Piderit and Attia (2018). Development of a
  new adaptive comfort model for low income housing in the central-south of Chile. Energy and Buildings 178,
  94-106. https://doi.org/10.1016/j.enbuild.2018.08.030 (read at https://orbi.uliege.be/handle/2268/227540)
- **[Rupp18]** Rupp (2018). Doctoral thesis, Universidade Federal de Santa Catarina, with the study of Rupp, de
  Dear and Ghisi (2018), Energy and Buildings 158, 1475-1486, https://doi.org/10.1016/j.enbuild.2017.11.047. Read
  at https://labeee.ufsc.br/sites/default/files/publicacoes/teses/2018%20RFRupp%20Tese%20A5%20FINAL.pdf
- **[Rijal18]** Rijal, Humphreys and Nicol (2018). Development of a window opening algorithm based on adaptive
  thermal comfort to predict occupant behavior in Japanese dwellings. Japan Architectural Review 1(3), 310-321.
  https://doi.org/10.1002/2475-8876.12043
- **[Sasaki19]** Sasaki and Rijal (2019). Study on the preferred temperature and the adaptive model in dwellings
  of Kanto (in Japanese). Annual meeting of SHASE, 2019.6, 265-268.
  https://www.jstage.jst.go.jp/article/shasetaikai/2019.6/0/2019.6_265/_pdf
- **[GBT]** MOHURD (2012). GB/T 50785-2012, Evaluation standard for indoor thermal environment in civil
  buildings: clause 5.2.4 and its commentary, in a web copy without the figures of the tables.
  https://www.yuanlin8.com/guifan/jianzhu/4211921a.html
- **[IEA69]** International Energy Agency, EBC Annex 69, Strategy and Practice of Adaptive Thermal Comfort,
  Deliverable 2, table 3. https://iea-ebc.org/Data/publications/EBC_Annex_69_Deliverable_2.pdf
- **[Yao22]** Yao et al. (2022). Evolution and performance analysis of adaptive thermal comfort models: a
  comprehensive literature review. Building and Environment. https://doi.org/10.1016/j.buildenv.2022.109020
  (accepted manuscript, repository of the Technical University of Denmark)
- **[TERI]** The Energy and Resources Institute (2021). Thermal comfort prescription for cooling dominated Indian
  residential buildings, table 2 (National Building Code of India 2016).
  https://www.teriin.org/sites/default/files/2021-11/Thermal-Comfort-Prescription.pdf
- **[Energies22]** Thermal network model for an assessment of summer indoor comfort in a naturally ventilated
  residential building (2022). Energies 15(10), 3709. https://doi.org/10.3390/en15103709
- **[Olesen]** Olesen. European standardisation on thermal environment. REHVA Journal, table 1.
  https://www.rehva.eu/rehva-journal/chapter/european-standardisation-on-thermal-environment
- **[NCC22]** Australian Building Codes Board (2022). National Construction Code 2022, Volume One, Specification
  45, clause S45C3.
  https://ncc.abcb.gov.au/editions/ncc-2022/adopted/volume-one/j-energy-efficiency/45-modelling-profiles-j1v5
- **[LabEEE]** Lamberts, Candido, de Dear and De Vecchi (2013). Towards a Brazilian standard on thermal comfort.
  Research report, LabEEE, Universidade Federal de Santa Catarina, section on NBR 16401.
  https://labeee.ufsc.br/sites/default/files/RP_Towards_a_Brazilian_Standard_Complete_Version_0.pdf
- **[Sanchez21]** Sánchez Montes (2021). Master's thesis, TecNM/CENIDET, table 2.5.
  https://rinacional.tecnm.mx/bitstream/TecNM/4131/1/MM_Jessica_Gabriela_Sanchez_Montes_2021.pdf
- **[CTE]** Código Técnico de la Edificación, DB-HE, anejo D, table a (edition of 2022, web copy).
  https://normatia.com/es/normativa/cte-db-he/2022/anejo-d-condiciones-operacionales-y-perfiles-de-uso/

Seen only as extracts of search results:

- **[CoolBiz]** Ministry of the Environment of Japan, press releases on Cool Biz and Warm Biz (2005).
  https://www.env.go.jp/en/press/2005/1028a.html
- Rawal et al. (2022). Building and Environment 219, 109187. https://doi.org/10.1016/j.buildenv.2022.109187
- de Dear, Kim and Parkinson (2018). Energy and Buildings 158, 1296-1305.
  https://doi.org/10.1016/j.enbuild.2017.11.028
- Oropeza-Perez, Petzold-Rodriguez and Bonilla-Lopez (2017). Energy and Buildings 145, 251-258.
  https://doi.org/10.1016/j.enbuild.2017.04.031
- Yang, Fu, He, He and Liu (2020). Energy and Buildings 209, 109678.
  https://doi.org/10.1016/j.enbuild.2019.109678

Looked for, and not opened:

- Rijal, Humphreys and Nicol (2019). Energy and Buildings 202, 109371.
  https://doi.org/10.1016/j.enbuild.2019.109371
- Dhaka, Mathur, Brager and Honnekeri (2015). Building and Environment 86, 17-28.
  https://doi.org/10.1016/j.buildenv.2014.11.024
- Udrea, Croitoru, Nastase, Crutescu and Badescu (2018). International Journal of Ventilation 17(3), 149-165.
  https://doi.org/10.1080/14733315.2017.1356057
- Williamson and Daniel (2020). Energy and Buildings 210, 109728. https://doi.org/10.1016/j.enbuild.2019.109728
