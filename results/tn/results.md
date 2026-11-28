# Final validation against the case authors' own answers

Ground truth: the case authors' own answers to the teaching-note discussion questions, verbatim. Outputs matched to answers by the study's model judge.

Ground-truth units (answered questions): 130.

## All cases (24 cases)

Recall: A 0.676, B 0.613, C 0.730.

| Comparison | Mean difference | Cases better / worse / tied | Wilcoxon p | 95% bootstrap CI |
|---|---|---|---|---|
| B minus A | -0.063 | 6 / 14 / 4 | 0.070 | -0.123 to -0.005 |
| C minus A | 0.054 | 13 / 5 / 6 | 0.089 | -0.004 to 0.113 |
| B minus C | -0.117 | 2 / 18 / 4 | 0.001 | -0.163 to -0.069 |

## Excluding the two cases with truncated A outputs (22 cases)

Recall: A 0.697, B 0.620, C 0.728.

| Comparison | Mean difference | Cases better / worse / tied | Wilcoxon p | 95% bootstrap CI |
|---|---|---|---|---|
| B minus A | -0.077 | 5 / 13 / 4 | 0.033 | -0.138 to -0.019 |
| C minus A | 0.031 | 11 / 5 / 6 | 0.224 | -0.021 to 0.082 |
| B minus C | -0.108 | 2 / 16 / 4 | 0.001 | -0.157 to -0.059 |

B minus A by run: first -0.091, second -0.035.

| Case | A | B | C |
|---|---|---|---|
| 193100 | 0.607 | 0.393 | 0.571 |
| 193167 | 0.938 | 0.562 | 0.750 |
| 203269 | 0.694 | 0.833 | 0.833 |
| 203297 | 0.714 | 0.750 | 0.714 |
| 213358 | 0.625 | 0.750 | 0.750 |
| 213376 | 0.417 | 0.417 | 0.500 |
| 213380 | 0.688 | 0.688 | 0.750 |
| 213389 | 0.875 | 0.875 | 1.000 |
| 213409 | 0.222 | 0.444 | 0.667 |
| 213495 | 0.812 | 0.938 | 1.000 |
| 223564 | 0.531 | 0.500 | 0.625 |
| 233629 | 0.925 | 0.900 | 1.000 |
| 233676 | 0.700 | 0.450 | 0.700 |
| 233750 | 0.667 | 0.417 | 0.583 |
| 243794 | 0.938 | 0.750 | 1.000 |
| 243831 | 0.200 | 0.000 | 0.200 |
| 253968 | 0.500 | 0.600 | 0.600 |
| 253969 | 0.917 | 0.833 | 0.667 |
| 254025 | 0.625 | 0.375 | 0.625 |
| 254064 | 0.688 | 0.625 | 1.000 |
| 264085 | 0.667 | 0.625 | 0.833 |
| 264098 | 0.900 | 0.800 | 0.900 |
| 264105 | 0.500 | 0.500 | 0.500 |
| 264131 | 0.875 | 0.688 | 0.750 |
