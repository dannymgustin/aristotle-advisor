# Prompt tuning log (development scenarios only)

Every change made after looking at model output is recorded here, with the evidence that prompted it.
All evidence comes from the development scenarios in `cases_dev/` or the demo scenario, never from
benchmark cases. Report this log with the study, so a reader can see how much the system was adjusted
and on what.

## Round 0: first live demo (2026-11-25, store closures, 1 run, $0.31)

Observed: every new structure worked (lean with confidence and dissent effect, parsed challenged
claims, sourced questions). The integrity check produced 11 quotation flags.

Changes:
- Fixed a pairing bug in the quotation check (one short quoted word shifted every later pair; 7 of the
  11 flags were false). Code fix, not a prompt change.
- Rule added to every prompt against quotation marks around the model's own phrases, hypothetical
  maxims or summaries of other sections (3 of the remaining 4 flags).
- The model's repeated section title is removed by the memorandum builder.

Kept: the flag on a misquotation of Aristotle VI.5 was correct.

## Round 1: development dry run (2026-11-25, runs/dev1, 8 scenarios, A, B and C, $6.54 with scoring)

Observed:
- Recall was near the ceiling for all three conditions (A 0.96, B 0.96). The development notes were
  written by the assistant and their issues are obvious, so this says little about the benchmark; but it
  is a warning that a plain model may also score highly on real teaching notes (see "Ceiling risk"
  below).
- The judge rated B's reasoning 4 of 5 on every scenario and A's 5 on seven of eight, and marked B's
  multi-tradition moral commentary as not relevant to the decision in all eight (C's in seven of
  eight). B's relevance (precision) was 0.91 against A's 1.00. PJAS was lower for B (0.87 against 0.98).
- B rated higher on uncertainty handling (1.00 against 0.81 on the 0 to 1 scale) and made fewer
  unsupported factual claims (0.25 against 1.00 per output).
- Condition C hit the 8,000-token output cap in 6 of 8 scenarios and was cut off.
- The dissenting case changed the lean in some way in all 8 scenarios; the free-text effect line could
  not separate a changed recommendation from a refined one.

Changes:
- Condition C's single call now has a 20,000-token cap (code change), so C is no longer cut off. The
  C runs must be repeated.
- Dimension prompts: do not open with a summary of the case facts (each of eight sections did, which
  repeats the case eight times).
- Moral and Wisdom Counsel: discuss the two to four traditions whose counsel most changes or sharpens
  this decision, end each with "For this decision:" and a concrete implication, and name the rest in
  one sentence. Pluralism is kept in what is offered (at most two entries per tradition); the change is
  in how much space traditions with little to say receive.
- Advisory lean: the effect of the dissenting case starts with one of reversed, revised, refined or
  unchanged, which is parsed and reported.

Not changed, deliberately: nothing was adjusted to raise recall on specific development issues, and the
judge's prompt was not changed.

Next: rerun the development set into runs/dev2 and compare with `python -m study.compare_runs`.

## Round 2: development rerun (2026-11-25, runs/dev2, after the round-1 changes, $6.50)

Observed:
- Run-to-run noise is large. Condition A's prompt did not change, yet its mean recall fell from 0.956
  to 0.894; per-case recall moved by 0.05 on average and the test-retest ICC for A was 0.39. B's mean
  rose from 0.956 to 0.975. With this much noise, B's apparent advantage over A in this round (0.081)
  cannot be told apart from chance, and nothing should be read into round-to-round changes in B.
- Condition C (the checklist in one prompt, now not cut off) matched B on recall (B minus C -0.013) and
  beat A by 0.094; C's reasoning rating (4.88) equalled A's, B's was 4.25. On these scenarios, the
  checklist explains the recall gain; the architecture did not add recall beyond it.
- The judge still marked B's tradition commentary as not relevant in all 8 scenarios. Separately, the
  citation-fidelity judge rated 16 of 205 citations decorative and 5 distorted; 13 of the 16 decorative
  ones were in Moral Counsel and Virtues, and 7 of those 13 were the two pinned entries (the phronesis
  definition and the Gita passage), quoted and then not used. Distortions stretched Mill's impartial spectator and Tversky and Kahneman's
  availability beyond what they say.
- Judge probes (round 1 answers): padding to double length did not change recall but lowered reasoning by
  0.5 and relevance by 0.07, so the judge penalizes padding rather than rewarding length. Formatting
  changed nothing material. Removing the judge's cited sentence for an issue changed the verdict in only
  1 of 8 cases, because plain answers made the same point elsewhere; the probe now repeats the removal up
  to three times.
- The dissent-effect labels worked: refined 5, revised 3.

Changes:
- Every dimension: cite a source only for what it says and only where it does work; mark extensions
  "applied here by extension"; sections 300 to 450 words (was 350 to 550).
- Moral Counsel: no pinned sources (the cap of two per tradition keeps the offer pluralistic).
  Virtues: only Steyl pinned (the phronesis definition was the most often decorative citation).
- Analysis can average repeated runs of each case (`--repeat-runs`), given the noise above.

## Round 3: development rerun of Condition B only (2026-11-25, runs/dev3, after the round-2 changes, about $4.50)

Observed (B only; compare with B in round 2):
- Citations judged decorative or distorted fell from 21 of 205 to 12 of 175; in Moral Counsel and
  Virtues from 15 to 3. Share judged faithful rose from 0.886 to 0.929. This is the change the round was
  meant to test, and with about 200 citations per round it is less exposed to noise than per-case scores.
- Unsupported factual claims per output fell from 1.0 to 0.5; output length fell about 9% (25,552 to
  23,339 output tokens per case); cost per case $0.33.
- Recall (0.969 to 0.979) and reasoning (4.25 to 4.38) moved by amounts within run-to-run noise.
- The judge still marked the moral-tradition commentary as not relevant to the decision in all 8
  scenarios, although its citations are now almost all faithful. This looks like a standing difference
  between the project's premise (pluralistic moral counsel is part of good advice) and a generalist
  evaluator's view of relevance, not a defect in how sources are used. The judge's prompt was not changed
  to accommodate it: doing so would tune the evaluation to favor Condition B. Report it as a finding, and
  report relevance (precision) both with and without the points the judge attributes to moral commentary
  if the pattern holds on the benchmark.

Decision: stop tuning on the development set. Further rounds would chase noise in eight easy scenarios
and risk fitting the advisor to the judge. The prompts at this point are the candidates for freezing.

## Ceiling risk for the benchmark (to raise with Dr. Fortino before freezing)

If a plain model already covers almost every explicit issue in real teaching notes, the primary measure
cannot show an improvement, whatever the architecture adds. Options to decide before the pre-registration
is frozen: score explicit and implicit issues together; weight core issues; or choose cases whose
teaching notes raise less obvious issues. The first few benchmark profiles should be checked for this
before all cases are run.
