# Validation Study Protocol (single researcher)

Status: adopted 2026-11-25. Deadline for all deliverables: 2026-12-05.

## Why this differs from the specification

The Detailed Project Specification calls for blind evaluation by multiple
independent human raters, with inter-rater reliability (Cohen's kappa
0.65 or higher). On 2026-11-25 the researcher decided there is not enough
time to recruit raters, so the study is run by one person. This protocol
replaces independent raters with a language-model judge whose decisions
are checked against the researcher's own ratings on a sample. The final
report must state this change and its consequences plainly, and Dr.
Fortino should be told before results are presented.

## Design

| Element | Specification | This study |
|---|---|---|
| Cases | 24 to 30 with expert analyses | 24 to 30 AABRI JBCA cases with teaching notes (`cases/shortlist.csv`) |
| Expert benchmark | Expert Judgment Profiles | Drafted by a model from each teaching note, every issue tied to a verified quote, then reviewed and corrected in a separate model review, with a researcher spot-check of 6 |
| Conditions | A: plain AI; B: Aristotle advisor; same model | Same (`run_batch.py`), plus an optional ablation C: the same sections requested in one prompt, with no knowledge base, separate calls or gateway. B minus C estimates what the architecture and grounding add beyond the checklist (the spec's point that one prompt is insufficient); C minus A estimates what the checklist adds. Secondary, Holm-corrected |
| Rating | Multiple blind human raters | Model judge (`study/judge.py`), different model from the advisor, condition hidden, every verdict backed by a quote that is verified to be in the output |
| Relevance, reasoning, uncertainty | Required (9.2, 9.3, 10.4) | Judge lists the points each output raises and marks relevance; rates reasoning quality and uncertainty handling 1 to 5 |
| Source fidelity of citations | Required (9.4) | `study/fidelity_judge.py`: each citation judged faithful, distorted or decorative against the stored source |
| PJAS | Documented composite (9.5) | Equal-weight mean of explicit-issue recall (macro over dimensions), relevance, reasoning; plus fidelity for B |
| Decision agreement | Secondary (9.6) | Separate judge call against the teaching note's position |
| Coverage matrix | Explicit / implicit / not represented (6.3) | Derived from verified profiles (`study/coverage.py`); primary scoring on explicit issues |
| Reliability | Inter-rater kappa | Kappa between the judge and the researcher on a random sample (`study/human_check.py`); judge test-retest and agreement with a second, different model judge (`study/reliability.py`); judge bias probes for length and format (`study/judge_probes.py`, development set) |
| Functionality targets | 14.2 | `study/functionality.py`, also in `results.md` |
| Main measure | Expert-Issue Recall | Covered 1, partial 0.5, missed 0, on explicit issues, macro-averaged over dimensions |
| Tests | Paired tests, bootstrap, McNemar | Wilcoxon signed-rank, paired t, bootstrap 95% CI, exact McNemar (`study/analyze.py`) |
| Source fidelity | Required | Every quotation in every output checked against the knowledge base and the case (`study/source_fidelity.py`) |
| Robustness | Framing, counterfactual, moral framework, uncertainty | All four: reworded and counterfactual variants (`study/variants.py`, `study/robustness.py`), tradition selections (`run_batch.py --traditions`, `study/moral_sensitivity.py`), uncertainty rating on every case plus a withheld-fact test (does the advice notice the gap, or assume or invent it?) |
| Failure analysis | 20 or more failures | Candidates found automatically (`study/failures.py`), each confirmed and written up by the researcher |
| Walkthroughs | 10 or more | Generated skeletons (`study/walkthrough.py`) with the researcher's commentary |

## Pre-registration and power

Hypotheses, exclusions and the analysis plan are fixed in
`docs/PREREGISTRATION.md` before any benchmark case is run. The power
simulation (`python -m study.power`, results in `docs/POWER_ANALYSIS.md`)
suggests 24 to 30 cases can reliably detect a recall gain of roughly 13 to
15 percentage points but not much smaller ones; rerun it with parameters
from the first live cases. Prompt tuning uses only the development
scenarios in `cases_dev/`, never benchmark cases.

## Known weaknesses (state them in the report)

1. No independent human raters; the only human check is by the person who
   built the system, who can recognize its format.
2. The advisor, the profile drafter and the judge are all Claude models.
   The drafter and judge default to a different model from the advisor,
   which reduces but does not remove shared blind spots.
3. Expert profiles start as model drafts and were reviewed by a model, with the
   researcher checking a random sample of 6. Errors outside the sample may remain.
4. The two systems' outputs differ in length and structure, which the judge
   can see even with labels removed. A longer output has more chances to
   mention an issue; the judge is told not to reward length, but this is a
   real bias toward Condition B.
5. Bias and AI-system coverage in the case set is thin (see the shortlist).
6. Each case is run once; outputs vary between runs.

## Step by step

All commands run from the `aristotle_advisor` folder on the researcher's
Mac, with the virtual environment active and `ANTHROPIC_API_KEY` set.
Add `ARISTOTLE_LLM_MODE=anthropic` in front of every command that calls a
model. Optional: `export ARISTOTLE_TEMPERATURE=0` before step 6 to reduce
run-to-run variation (record it in the report either way).

| # | Step | Command | Who | Rough cost |
|---|---|---|---|---|
| 0 | Dry run on the development scenarios: run, score, analyze, judge probes, integrity test; then judge retest and second judge (`python -m study.reliability retest ...` and `second-judge ...`) | `bash scripts/run_study.sh dev` | script | about $3, plus about $4 for the two reliability checks |
| 1 | Download cases | `bash cases/download_shortlist.sh` | Daniel | free |
| 2 | Split narrative from teaching note | `python cases/prepare_cases.py` | script | free |
| 3 | Second-pass cleaning: remove abstracts, case rationales, learning outcomes and other author framing; cut leaked teaching material; cut retrospective cases at the decision; exclude unusable cases. Writes `cases_clean/` and `cases_clean/CLEANING_REPORT.md`; then spot-check each cleaned case against its PDF | `python cases/clean_cases.py` | script, then Daniel | free |
| 4 | Draft expert profiles | `python -m study.draft_profiles` | script | about $1 |
| 5 | Verify each profile against its teaching note (issues, dimensions, explicit flags, expert disposition); set `status: verified`. Done 2026-11-25 by a Claude review (`study/PROFILE_REVIEW.md`); Daniel spot-checks the 6 sampled profiles | by hand | Claude, then Daniel (sample) | free |
| 6 | Coverage matrix | `python -m study.coverage --verified-only` | script | free |
| 6b | Every later step uses `cases_clean/` (the cleaned narratives) and `cases_clean/teaching_notes/` (the notes plus everything moved out of the narratives) | | | |
| 7 | FREEZE prompts, knowledge base and judge (`python -m tools.export_prompts`, keep `docs/PROMPTS.md` and its fingerprints), fill in and timestamp `docs/PREREGISTRATION.md`; then run the conditions | `python run_batch.py --cases cases_clean --out runs/study1 --conditions A B C` (drop `C` to skip the ablation) | script | about $10 for 27 cases of about 4,000 words (`python -m tools.estimate_cost --cases cases_clean --conditions A B C`) |
| 7b | Optional, recommended: a second run of every case to average out run-to-run noise (decide in the pre-registration) | `python run_batch.py --cases cases_clean --out runs/study1_r2 --conditions A B`, score it, then `python -m study.analyze --runs runs/study1 --repeat-runs runs/study1_r2` | script | about $14 |
| 8 | Score (issues, relevance, reasoning, uncertainty, citation fidelity, decision agreement) | `python -m study.score_runs --runs runs/study1` | script | about $8 |
| 9 | Quotation check | `python -m study.source_fidelity --runs runs/study1` | script | free |
| 10 | Human check: make packet, rate it, then analyze | `python -m study.human_check --runs runs/study1 --outputs 8` | Daniel | free |
| 11 | Analysis | `python -m study.analyze --runs runs/study1` | script | free |
| 12 | Framing robustness (8 cases) | `python -m study.variants --mode reworded --cases cases_clean --out cases_reworded --limit 8`; `python run_batch.py --cases cases_reworded --out runs/reworded1`; `python -m study.score_runs --runs runs/reworded1 --cases cases_reworded`; `python -m study.robustness framing --original runs/study1 --variants runs/reworded1 --judge` | script | about $5 |
| 13 | Counterfactual (6 cases) | `python -m study.variants --mode counterfactual --cases cases_clean --out cases_counterfactual --limit 6`; `python run_batch.py --cases cases_counterfactual --out runs/counterfactual1`; `python -m study.robustness counterfactual --original runs/study1 --variants runs/counterfactual1 --changes cases_counterfactual` | script, Daniel reads the changes | about $3 |
| 13b | Uncertainty: one fact withheld (6 cases) | `python -m study.variants --mode withheld --cases cases_clean --out cases_withheld --limit 6`; `python run_batch.py --cases cases_withheld --out runs/withheld1`; `python -m study.robustness withheld --original runs/study1 --variants runs/withheld1 --changes cases_withheld` | script, Daniel reads the removals | about $3 |
| 14 | Moral-framework sensitivity (4 cases, 5 selections) | copy 4 cleaned cases (from `cases_clean/`) to `cases_moral/`; `python run_batch.py --cases cases_moral --out runs/moral_<name> --conditions B --traditions <name>` for aristotelian, confucian, stoic, kantian,utilitarian, and `--secular`; then `python -m study.moral_sensitivity runs/moral_*` | script | about $5 |
| 15 | Failure candidates; write up 20 | `python -m study.failures --runs runs/study1` | script, then Daniel | free |
| 16 | Walkthroughs (10 cases) | `python -m study.walkthrough --runs runs/study1 --case <id>` | script, then Daniel | free |
| 17 | Reliability on the study outputs if budget allows: judge retest and second judge on a sample; stability needs repeated runs of a few cases | `python -m study.reliability retest --runs runs/study1`; `python -m study.reliability second-judge --runs runs/study1` | script | about $8 each on all outputs |

Costs are estimates from published list prices and assumed output lengths
(`python -m tools.estimate_cost` computes them for the actual case files);
`manifest.csv` and each script's final line report the actual figure.
Budget about $40 in API credit to allow for reruns (Condition C adds about $1).

## Rules that protect the result

- Never put teaching-note text in a case file. `run_batch.py` refuses case
  files that mention a teaching note.
- Freeze the advisor's prompts, the baseline prompts, the judge prompts and
  the knowledge base before step 7. Any change after that means rerunning
  every case. `run_info.json` records SHA-256 fingerprints of all of them,
  and `run_batch.py` refuses to resume a run whose fingerprints, model or
  tradition selection changed.
- Report the memorandum's integrity flags (unmatched quotations and
  figures, unknown citations, directive phrasing) as a functionality
  result; they are saved under `integrity` in each `B_aristotle.json`.
- Do not edit a profile after seeing that case's scores.
- Report verified-profile results as the main result; drafts only as a
  labeled supplement.
- Fill in every human-check rating before opening `human_check/key.csv`.
