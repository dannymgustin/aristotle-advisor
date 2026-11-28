# Pre-registration: Does a source-grounded, multi-dimensional architecture improve AI decision advice?

Researcher: Daniel Gustin, NYU School of Professional Studies, MS in Management and Analytics.
Sponsor: Dr. Andres Fortino, NYU SPS AI Lab (The Aristotle Project).
Drafted: 2026-11-25. Filled in: 2026-11-26 (Sections 4, 8, 9 and 10). Status: ready to freeze; frozen at the
date and time written in Section 9, before any benchmark case is run.

How to freeze it: email this file to the sponsor before running step 7 of `docs/STUDY_PROTOCOL.md`;
the email's timestamp is the freeze time (Section 9). Everything else is filled in. A public time-stamped registry (for example OSF Registries or
AsPredicted) is the strongest option; a dated email to the sponsor with this file attached is the
minimum. Whether and where to register publicly is the researcher's and sponsor's decision.

## 1. Research questions

The specification's five questions, restated as testable claims:

- RQ1. Does the Aristotle advisor (Condition B) identify the issues an expert considers
  consequential more completely than a conventional AI advisor using the same model (Condition A)?
- RQ2. Across the eight judgment dimensions, where does the architecture help most and least?
- RQ3. Does grounding in a documented knowledge base produce citations that are faithful to their
  sources?
- RQ4. Does the advice remain stable when the moral tradition selection changes, and when the case is
  reworded without changing its facts?
- RQ5. Does the advisor preserve the human's decision authority?

## 2. Hypotheses

Primary (confirmatory):

- H1. Per-case Expert-Issue Recall on explicit issues, macro-averaged over each case's explicit
  dimensions, is higher for B than for A.

Secondary (confirmatory, Holm-corrected as a family of three):

- H2. The PJAS composite (equal-weight mean of H1's recall, relevance of points raised, and reasoning
  quality rescaled to 0-1) is higher for B than for A.
- H3. H1's recall is higher for B than for Condition C (the same sections requested in one prompt,
  without knowledge base, separate calls or gateway). Tests whether the architecture and grounding add
  anything beyond the checklist.
- H4. H1's recall is higher for C than for A. Tests what the checklist adds by itself.

H3 and H4 apply only if Condition C is run; the decision to run it is made in Section 4 before any
case is run. If C is not run, the family is H2 alone and no correction is applied.

All tests are two-sided. A result in the opposite direction is reported as such.

Exploratory (no confirmatory claims; reported descriptively, labeled exploratory):

- Recall by dimension (RQ2), all-issue and core-issue recall, issue-level McNemar.
- Relevance (precision), reasoning quality, uncertainty handling, unsupported claims.
- Source fidelity of B's citations: share faithful, distorted, decorative (RQ3).
- Decision agreement with the teaching note's position (spec 9.6: secondary only).
- Robustness: framing (reworded cases), counterfactual sensitivity, moral-framework sensitivity (RQ4), and
  uncertainty behavior when one decision-relevant fact is withheld (spec 10.4).
- Authority separation and the integrity flags: directive phrasing, unmatched quotations and figures,
  unknown citations (RQ5 and functionality targets).
- Gateway behavior: how often the dissenting case changed the lean, and stated confidence against
  decision agreement.
- Whether B's advantage, if any, tracks how much longer B's output is.
- Overlap between dimension analyses (do the dimensions say different things?).
- Judge reliability beyond the human check: judge test-retest and agreement with a second model judge
  (`study/reliability.py`), and judge bias probes for length and format on the development set.

## 3. Design

Within-case paired comparison. Every case is run once under each condition with the same model
(`claude-sonnet-5-5` unless changed before freezing), the same case text, and fixed prompts. The judge
is a different model (`claude-opus-5-5`), never sees which condition wrote an output, never sees the
teaching note, and must quote the output for every covered or partial verdict; verdicts whose quote is
not in the output are downgraded one step. Section titles, source lists, entry ids, the restated
scenario, templates and automatic flags are removed from B's output before judging. Length and format
differences remain visible to the judge; this is a known limitation (Section 8).

## 4. Sample

- Cases: AABRI Journal of Business Cases and Applications cases with teaching notes, from the
  shortlist in `cases/shortlist.csv`. Final count: 24 (27 prepared, 3 excluded as described below).
- Condition C will be run: yes.
- Runs per case: 2 for Conditions A and B; 1 for Condition C. The development dry runs (docs/TUNING_LOG.md) found large run-to-run
  variation (test-retest ICC 0.39 for Condition A). With 2, each case is run twice per condition and the
  per-case scores are averaged before testing (`python -m study.analyze --runs runs/study1 --repeat-runs
  runs/study1_r2`).
- Inclusion: the case presents a management decision not yet made at the point the narrative is cut;
  a teaching note exists and discusses the issues; the narrative and teaching note can be separated.
- Retrospective cases are cut at the decision point before any run.
- Case text given to every condition is the cleaned narrative from `cases/clean_cases.py`: the abstract,
  keywords, case rationale, learning outcomes, sentences describing what the case teaches, any leaked
  questions, answers, epilogues or instructor material, and post-decision outcomes are removed. The
  original split (2026-11-25) put 27 cases through this; 3 were excluded (193091 and 243816: real,
  widely reported events whose outcomes the model is likely to know; 254031: a classroom exercise with
  the expected analysis embedded), leaving 24.
- Only cases whose Expert Judgment Profile has status `verified` enter the primary analysis. Profiles
  are verified before any case is run and are not edited after scores are seen.
- Profile verification (2026-11-25): all 24 profiles were drafted by `claude-opus-5-5` from the teaching
  notes and then reviewed and corrected by Claude in a separate assistant session, not by the
  researcher. The review checked every issue against its teaching-note quote (all quotes verified
  automatically), the dimension tags, the explicit flags, and whether any issue or the expert
  disposition depends on events after the decision point; it changed 7 profiles (listed in
  `study/PROFILE_REVIEW.md`). Each profile records this in `verified_by`. The researcher then checked a
  fixed random sample of 6 profiles (seed 2026: 203297, 213389, 223564, 253968, 264098, 264131) against
  their teaching notes on 2026-11-25 and agreed with all 63 lines (`study/PROFILE_REVIEW.md`). Had an
  error been found, every profile would have been checked for the same kind of error before freezing.
- No cases are added or dropped after results are seen.

Power (see `docs/POWER_ANALYSIS.md`, simulated, assumed parameters): with 24 to 30 cases the primary
test has about 0.80 power for a standardized paired effect of dz = 0.6, which under the issue-level
model corresponds to a mean recall gain of roughly 13 to 15 percentage points. Smaller true effects are
likely to be missed. The smallest effect of interest is therefore set at a 10 percentage-point gain in
recall; if the confidence interval excludes it, the report will say the study did not find an effect of
practical size, and if the interval includes it, the report will say the result is inconclusive.

## 5. Measures

- Expert Judgment Profile: the consequential issues in a case, each with a dimension, salience (core or
  supporting), whether the teaching note states it explicitly, and an exact supporting quote from the
  teaching note, checked automatically.
- Issue verdict: covered 1, partial 0.5, missed 0.
- Primary measure: per case and condition, the mean verdict over explicit issues within each dimension,
  then the mean over the case's dimensions that have explicit issues.
- Relevance: share of the points an output raises that the judge marks relevant to the case.
- Reasoning quality and uncertainty handling: judge ratings 1 to 5.
- Citation fidelity (B): each cited entry judged faithful, distorted or decorative against the stored
  source text.

## 6. Analysis plan

- Primary test: Wilcoxon signed-rank on per-case differences (zero differences dropped, the "wilcox"
  method), two-sided, alpha 0.05. Also reported: paired t-test, Cohen's dz, and a bootstrap 95%
  confidence interval of the mean difference (10,000 resamples, seed 2026). If the Wilcoxon and t-test
  disagree on significance, the Wilcoxon result is the one interpreted.
- Secondary family: the same test for H2 (and H3, H4 if C is run), with Holm correction across the family.
- Exploratory analyses use the same tests without correction and are labeled exploratory.
- Judge reliability: the researcher rates a random sample of outputs (at least 8 outputs, seed fixed in
  `study/human_check.py`) before seeing the judge's verdicts; agreement is reported as Cohen's kappa and
  linear-weighted kappa. Target 0.65 or higher (spec). If kappa is below 0.40, the primary result is
  reported as unreliable and the human ratings are reported alongside it.
- Code: `study/analyze.py` at the frozen fingerprint. Any analysis not produced by that code is labeled
  as added after the fact.

## 7. Data handling and exclusions

- A run that fails with an API error is retried; a run that still fails after the retries in
  `advisor/llm_client.py` is rerun once. If it fails again, the case is excluded from all conditions and
  the exclusion is reported.
- If any section of an output was cut off at the output limit, the run is repeated once with a higher
  limit for that case in all conditions. If it is still cut off, the output is kept and flagged.
- A case is excluded from all analyses if its case file is found to contain teaching-note text.
- All outputs, judgments and the manifest are kept. Case texts and teaching notes are not published
  (copyright); case ids and derived scores are.

## 8. Known limitations, stated in advance

1. No independent human raters; the judge is a language model checked against the researcher's ratings
   on a sample, and the researcher is not blind to which system is which.
2. The advisor, the profile drafter and the judge are all Claude models.
3. Expert profiles are drafted by a model from the teaching note and reviewed by a model; the
   researcher checks a random sample of 6 of 24, not every profile.
4. B's output is longer and more structured than A's; a longer output has more chances to mention an
   issue. The length check and Condition C bear on this but do not remove it.
5. Model outputs vary between runs. Conditions A and B are run twice per case and averaged, which
   reduces this variation but does not remove it; Condition C is run once.
6. The case set covers the bias and AI dimensions thinly (9 and 8 cases with explicit issues). They
   are reported with the other dimensions, descriptively.
7. The researcher built the system and also verifies the profiles and performs the human check.

## 9. Frozen configuration

To be filled in at freezing, from `docs/PROMPTS.md` and `run_info.json`:

| Item | Value |
|---|---|
| Advisor model | `claude-sonnet-5-5` |
| Judge model | `claude-opus-5-5` |
| advisor_prompts_sha256 | `4d5e834e8497995c97ce1e8466032daf720729160a5e9618a7214091720b6c2a` |
| judge_prompts_sha256 | `d7ce519115df09be0bc3d2d8586f2670ef549d19586df4f9a51185b6b64a64c0` |
| knowledge_base_sha256 | `efdc046b5b377d505cc1ef43d018b0ab745dd410950d67c7523f75402e5c60c0` |
| Temperature | provider default (`ARISTOTLE_TEMPERATURE` not set) |
| Date frozen | The send time of the email to the sponsor that carries this file (planned for the morning of 2026-11-27, before the first benchmark case is run) |

## 10. Deviations log

Every change after freezing is recorded here with its date and reason, and reported in the final
report.

| Date | Change | Reason | Effect on analysis |
|---|---|---|---|
| 2026-11-25 (before freezing) | Independent human raters replaced by a model judge with a human check | No time to recruit raters before 2026-12-05 | Stated as limitation 1 |
| 2026-11-25 (before freezing) | Profile verification by the researcher replaced by a model review plus a researcher spot-check of 6 profiles | Time | Stated as limitation 3 |
| 2026-11-25 (before freezing) | Two narratives re-cut earlier (253968, 264105: they showed the decision being made or the expected analysis being taught); research-framing sentences removed from four narratives | Found during profile review; no case had been run | None on scoring; case texts changed before any run |
| 2026-11-26 (before freezing) | Three knowledge-base entries corrected (`knowledge_base/sources/behavioral.yaml`): Kahneman, Lovallo & Sibony marked as checked against the full article; Argyris & Schön softened to what the source supports; Heath & Heath no longer calls narrow framing "the most common flaw", and the example phrase is no longer presented as theirs | A source check against the article and secondary sources found over-claims and a misattributed phrase | Knowledge-base fingerprint changed from `c451e093...` to `efdc046b...` before any case was run |
| 2026-11-26 (before freezing) | Study tools that read case text (human check, quotation check, judge retest, walkthroughs) and the protocol's commands now use the cleaned narratives in `cases_clean/` | A rehearsal of the pipeline found they defaulted to the uncleaned `cases/` folder | None on prompts or fingerprints; keeps every step on the same case text as Section 4 requires |
| 2026-11-26 (before freezing) | The sponsor had not replied to the 2026-11-25 request for decisions, so the researcher decided: the single-researcher validation design, the Condition A prompt as sent, Condition C included, two runs per case for A and B, the narrow secular reading, and citing the three NYU prior works as unpublished | Time; the run must start by 2026-11-27 to report by 2026-12-05 | None beyond Section 4; the sponsor receives this file at freezing and can object before the report is final |
| 2026-11-26 (after the run) | A second model judge re-scored all outputs (`study.reliability second-judge`, STUDY_PROTOCOL step 17, `claude-fable-5-2`) | The researcher rated the pre-registered human check by skimming; it agreed with the judge no better than chance (86 items, Cohen's kappa -0.05), and a skimmed rating cannot test the judge. A careful blind re-rating (4 new outputs, `runs/study1/human_check_pass2_not_rated/`) and a quicker verification of 40 judge verdicts (`runs/study1/judge_verification/`, 9 answered) were both started and dropped for lack of time | The skimmed human check is reported as done, with its result. The judge was not validated against a careful human reading; this is stated as a limitation. The second judge shows agreement between two models, not with a person |
