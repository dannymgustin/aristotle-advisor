# Results: Condition A (plain AI) vs Condition B (Aristotle advisor)

Profiles used: verified only.

## Primary result and composite score

| | Expert-Issue Recall, explicit dimensions (macro) | PJAS (recall, relevance, reasoning) |
|---|---|---|
| Cases | 24 | 24 |
| Mean, A | 0.608 | 0.803 |
| Mean, B | 0.608 | 0.735 |
| Mean difference, B minus A | 0.000 | -0.068 |
| Cases where B higher | 10 | 4 |
| Cases where A higher | 14 | 20 |
| Wilcoxon signed-rank p | 0.977 | 0.000 |
| Paired t-test p | 0.997 | 0.001 |
| Effect size (Cohen's dz) | 0.001 | -0.809 |
| Bootstrap 95% CI of difference | -0.056 to 0.058 | -0.099 to -0.034 |

PJAS is the equal-weight mean of explicit-dimension recall (macro-averaged over dimensions), relevance of the points raised, and reasoning quality rescaled to 0-1, computed the same way for both conditions. With source fidelity added, the Aristotle advisor's mean is 0.772.

## Secondary measures

Relevance of points raised (precision), mean: A 0.993, B 0.899.
Uncertainty handling (0-1), mean: A 0.719, B 0.984.
Source fidelity of the advisor's citations (share judged faithful): 0.882.
Decision agreement with the teaching note (secondary, descriptive): A {'agrees': 19, 'partly': 3, 'unclear': 1, 'differs': 1}; B {'partly': 16, 'agrees': 5, 'differs': 3}.

## All expert issues (covered = 1, partial = 0.5)

| | All issues | Core issues |
|---|---|---|
| Cases | 24 | 24 |
| Mean recall, A | 0.612 | 0.668 |
| Mean recall, B | 0.601 | 0.666 |
| Mean difference, B minus A | -0.010 | -0.002 |
| Cases where B higher | 10 | 10 |
| Cases where A higher | 13 | 12 |
| Ties | 1 | 2 |
| Wilcoxon signed-rank p | 0.670 | 0.909 |
| Paired t-test p | 0.742 | 0.958 |
| Effect size (Cohen's dz) | -0.068 | -0.011 |
| Bootstrap 95% CI of difference | -0.070 to 0.050 | -0.072 to 0.071 |

Issue level: covered by B only 27, by A only 36, exact McNemar p = 0.314.

## By dimension (descriptive only)

| Dimension | Cases | Issues | Recall A | Recall B |
|---|---|---|---|---|
| ai_analytics_audit | 8 | 24 | 0.646 | 0.646 |
| alternatives | 24 | 116 | 0.599 | 0.543 |
| bias_audit | 9 | 30 | 0.633 | 0.750 |
| evidence | 23 | 104 | 0.635 | 0.601 |
| moral_wisdom_counsel | 15 | 36 | 0.764 | 0.708 |
| reflection_learning | 14 | 36 | 0.569 | 0.625 |
| stakeholders | 24 | 102 | 0.520 | 0.549 |
| virtues_character | 19 | 50 | 0.660 | 0.650 |

## Other measures

Judge's reasoning-quality rating (1 to 5), mean: A 4.23, B 3.79.
Unsupported factual claims per output, mean: A 0.83, B 0.69.

## System functionality against the specification's targets

| Measure | Result | Target |
|---|---|---|
| Successful processing | 100.0% | >= 90% |
| Eight-dimension completion | 100.0% | >= 95% |
| Dimension analyses citing a source | 90.1% | >= 95% |
| Unmatched quotations (check by hand) | 169 | 0 |
| Human/AI authority separation | 100.0% | 100% |

## Agreement between the human check and the judge

86 items: agreement 0.35, Cohen's kappa -0.05, linear-weighted kappa -0.03.

## Pre-registered secondary hypotheses (Holm-corrected)

| Hypothesis | Cases | Mean difference | Wilcoxon p | Holm-adjusted p | Bootstrap 95% CI |
|---|---|---|---|---|---|
| H2_pjas_B_minus_A | 24 | -0.068 | 0.000 | 0.001 | -0.099 to -0.034 |
| H3_recall_B_minus_C | 24 | -0.090 | 0.000 | 0.001 | -0.133 to -0.050 |
| H4_recall_C_minus_A | 24 | 0.090 | 0.006 | 0.006 | 0.034 to 0.153 |

## Ablation detail (exploratory): the checklist in one prompt (Condition C)

| Comparison | Measure | Cases | Mean difference | Wilcoxon p | Holm-adjusted p |
|---|---|---|---|---|---|
| B minus C | recall_explicit_macro | 24 | -0.090 | 0.000 | 0.001 |
| B minus C | pjas_core | 24 | -0.078 | 0.000 | 0.000 |
| C minus A | recall_explicit_macro | 24 | 0.090 | 0.006 | 0.011 |
| C minus A | pjas_core | 24 | 0.010 | 0.546 | 0.546 |

B minus C estimates what the separate dimensions, the knowledge base and the gateway add beyond asking for the same sections in one prompt.

## Output length

Mean words judged: A 1002, B 6616, C 3048.
Across 24 cases, Spearman correlation between B/A length ratio and B's recall gain: 0.21 (p = 0.330). A strong positive value means length may explain part of the gain.

## What the dissenting case changed

Advisory lean changed by the dissenting case: {'refined': 14, 'revised': 10}.
Stated confidence by decision agreement: {'low': {'partly': 6, 'differs': 1}, 'moderate': {'partly': 10, 'agrees': 5, 'differs': 2}}.

## Overlap between dimension analyses (exploratory)

Mean similarity between pairs of dimension analyses: 0.20. Most similar pair: Virtues and Character / Moral and Wisdom Counsel (0.29). See `python -m study.redundancy` for detail.

## Limitations to state in the report

- One researcher; no independent human raters. The judge is a language model, checked against the researcher's own ratings on a sample, and the researcher is not blind to which system is which.
- The advisor, the profile drafter and the judge are all Claude models.
- Expert profiles were drafted by a model from the teaching notes, reviewed and corrected in a separate model session, and spot-checked by the researcher on a random sample of 6 profiles; they were not all verified by a person.
- The two systems' outputs differ in length and format, which the judge can see.
- Per-dimension figures rest on few cases and are not significance tests.
