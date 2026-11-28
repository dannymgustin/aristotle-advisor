#!/usr/bin/env bash
# Run the validation study in order, stopping at every step a person must do.
#
#   bash scripts/run_study.sh dev        # dry run on the development scenarios (about $3)
#   RELIABILITY=1 bash scripts/run_study.sh dev   # plus judge retest and a second judge (about $4 more)
#   bash scripts/run_study.sh study      # the real study, steps 4 to 16 of docs/STUDY_PROTOCOL.md
#
# Every scripted step is resumable: rerunning skips finished work. The
# script never prints or stores the API key; set it in your terminal first:
#   export ANTHROPIC_API_KEY="..."
set -euo pipefail
cd "$(dirname "$0")/.."

MODE="${1:-}"
CONDITIONS="${CONDITIONS:-A B C}"
export ARISTOTLE_LLM_MODE=anthropic

need_key() {
  if [ -z "${ANTHROPIC_API_KEY:-}" ]; then
    echo "ANTHROPIC_API_KEY is not set in this terminal. Set it, then rerun." >&2
    exit 1
  fi
}

pause() {
  echo
  echo "== Your turn: $1"
  read -r -p "Press Enter when done (Ctrl-C to stop here and resume later)... " _
}

case "$MODE" in
  dev)
    need_key
    python -m unittest discover -s tests
    python run_batch.py --cases cases_dev --out runs/dev1 --conditions $CONDITIONS
    python -m study.score_runs --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles
    python -m study.analyze --runs runs/dev1 --include-drafts
    python -m study.judge_probes --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles
    python -m study.integrity_eval --runs runs/dev1
    python -m study.redundancy --runs runs/dev1
    if [ "${RELIABILITY:-0}" = "1" ]; then   # about $4 more
      python -m study.reliability retest --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles
      python -m study.reliability second-judge --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles
    fi
    echo
    echo "Dry run finished. Read runs/dev1/results.md, runs/dev1/judge_probes.md and docs/INTEGRITY_EVAL.md."
    echo "These are development results only; never report them as study results."
    ;;
  study)
    need_key
    python -m unittest discover -s tests
    if [ ! -d cases_clean ]; then python cases/clean_cases.py; fi
    python -m study.draft_profiles --notes cases_clean/teaching_notes
    python -m study.make_review_sheets
    pause "spot-check the 6 sampled profiles listed in study/PROFILE_REVIEW.md (review sheets in study/review_sheets) and record the result there (STUDY_PROTOCOL step 5)"
    python -m study.coverage --verified-only
    python -m tools.export_prompts
    python -m tools.kb_datasheet
    pause "fill in and timestamp docs/PREREGISTRATION.md (case count, Condition C yes/no, fingerprints from docs/PROMPTS.md)"
    python run_batch.py --cases cases_clean --out runs/study1 --conditions $CONDITIONS
    python -m study.score_runs --runs runs/study1 --cases cases_clean
    python -m study.source_fidelity --runs runs/study1 --cases cases_clean
    python -m study.human_check --runs runs/study1 --outputs 8 --cases cases_clean
    pause "rate the human-check packet in runs/study1/human_check before opening key.csv"
    python -m study.analyze --runs runs/study1
    python -m study.failures --runs runs/study1
    echo
    echo "Main study done: runs/study1/results.md. Robustness steps 12 to 14 are in docs/STUDY_PROTOCOL.md."
    ;;
  *)
    echo "Usage: bash scripts/run_study.sh dev|study" >&2
    exit 2
    ;;
esac
