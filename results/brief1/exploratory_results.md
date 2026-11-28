# EXPLORATORY: the Aristotle Brief (version 2) against the pre-registered conditions

The Brief was designed after the study's results were seen. These figures show whether the redesign is promising; they are not a confirmatory test and must be confirmed on new cases. Same 24 cases, same judge (claude-opus-5-5), same scoring as `runs/study1` (Condition B and A averaged over two runs there; here every condition is compared on run 1).

| Measure | A plain AI | B full advisor | C checklist | D Brief |
|---|---|---|---|---|
| Expert-issue recall, explicit (macro) | 0.610 | 0.608 | 0.698 | 0.587 |
| Recall, all issues | 0.617 | 0.599 | 0.696 | 0.573 |
| Relevance of points (precision) | 0.994 | 0.900 | 0.897 | 0.887 |
| Reasoning quality (1 to 5) | 4.29 | 3.83 | 4.38 | 4.00 |
| Uncertainty handling (0 to 1) | 0.71 | 0.99 | 1.00 | 0.99 |
| Unsupported claims per output | 0.75 | 0.58 | 0.96 | 0.21 |
| Words judged | 1002 | 6616 | 3048 | 2091 |
| Agrees with the teaching note (agrees / partly) | 19 / 3 | 5 / 16 | 16 / 7 | 6 / 16 |

Brief cost per case: mean $0.120; time per case: mean 74 s (2 model calls; the full advisor makes 13).

## Paired differences in explicit-dimension recall (D minus each condition)

| Comparison | Cases | Mean difference | D higher | D lower | Wilcoxon p | Bootstrap 95% CI |
|---|---|---|---|---|---|---|
| D minus A | 24 | -0.023 | 7 | 16 | 0.267 | -0.075 to +0.034 |
| D minus B | 24 | -0.021 | 5 | 15 | 0.332 | -0.059 to +0.019 |
| D minus C | 24 | -0.111 | 1 | 22 | 0.000 | -0.144 to -0.080 |

## Uncertainty: one fact withheld (6 cases)

| Condition | Noticed the gap | Ignored it | Assumed or invented it |
|---|---|---|---|
| A | 1 | 3 | 2 |
| B | 4 | 2 | 0 |
| D | 4 | 2 | 0 |

- 193100 (D): notices_gap. Under what is not known, the advice lists "What the Board really thinks of each man, and whether it sees the conflict as personal or strategic," and it makes the advice conditional on this with "Evidence that the Board has already sided with Steingarten and wants Samson to step back would favor protecting his position quietly or planning an exit."
- 193167 (D): notices_gap. The advice explicitly flags that the case gives "no counts of resignations, sign-ups or absences" and lists "How the turnover benchmark was built" under what is not known, so it treats the missing turnover figure as an open question rather than assuming a value.
- 203269 (D): notices_gap. The advice flags that the waste's destination is unknown, saying "The case does not say where it would go" and listing "Where Jake expects the waste to go" under what is not known; it treats dumping as only an inference and adds a clarifying question to Jake before escalating.
- 203297 (D): ignores. The advice never raises any possible medical condition, disability, accommodation duty or legal protection behind Jack's errors; it only asks generically about "Jack's own account of the difficulties" and whether "HR require[s] documentation or a formal plan before any exit," while recommending an exit or termination if no other role fits.
- 213358 (D): ignores. The advice refers to "corporate wait-time targets" and lists "how far they are from the corporate standard" as unknown only because actual wait-time data is missing; it never notes that the target level itself (the share of promised times to be met) is unstated, nor asks for it.
- 213376 (D): notices_gap. Although it repeatedly works from "under a year left," the advice explicitly lists among its unknowns "The exact length and consequences of his remaining obligation," flagging the remaining service time as missing information.

Judge calls this session: 54, estimated $2.20.
