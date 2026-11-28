# Development scenarios (synthetic, not benchmark cases)

Eight short decision scenarios written for this project on 2026-11-25 by
Claude (the assistant), for three uses only:

1. Tuning prompts. Prompt changes are tried on these scenarios, never on the
   benchmark cases, so the study's results are not inflated by tuning on
   the test set.
2. Dry-running the whole pipeline live (run, score, analyze) before the
   benchmark cases are ready, to find bugs and real costs.
3. Probing the judge (`study/judge_probes.py`).

Each scenario has a synthetic analyst note in `notes/` and a profile in
`profiles/` (status draft). The notes and profiles are the assistant's
reading of its own scenarios, not expert analyses, and must never be
reported as validation results. Coverage by design: AI and analytics
(dev01, dev02, dev05, and dev08, which has no analytic input at all, to
test that the advisor does not invent one), bias (dev03, dev05, dev06),
moral and stakeholder conflicts (dev02, dev04, dev05, dev07), and reflection
(dev06, dev08).

Dry run (about $3 on the default model):

    ARISTOTLE_LLM_MODE=anthropic python run_batch.py --cases cases_dev --out runs/dev1 --conditions A B C
    ARISTOTLE_LLM_MODE=anthropic python -m study.score_runs --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles
    python -m study.analyze --runs runs/dev1 --include-drafts
