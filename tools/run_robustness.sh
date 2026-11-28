#!/usr/bin/env bash
# Robustness tests, STUDY_PROTOCOL steps 12, 13, 13b and 14, in one go.
#
#   caffeinate -i bash tools/run_robustness.sh 2>&1 | tee runs/robustness.log
#
# 1. Makes the case variants (8 reworded, 6 counterfactual, 6 with one fact withheld),
#    from the first cases in cases_clean/ in name order, as the protocol specifies.
# 2. Pauses ONCE so you can read what each counterfactual changed and each withheld
#    case removed (a few minutes).
# 3. Runs everything else unattended (about 2.5 to 3 hours, about $25):
#    framing, counterfactual, withheld fact, then moral frameworks (4 cases, 5 selections).
#
# Rerun the same command if it stops: finished runs are skipped. Variants that already
# exist are reused, never remade (remaking would change the test).
set -euo pipefail
cd "$(dirname "$0")/.."
export ARISTOTLE_LLM_MODE=anthropic

if [ -z "${ANTHROPIC_API_KEY:-}" ]; then
  echo "ANTHROPIC_API_KEY is not set in this terminal. Set it, then rerun." >&2; exit 1
fi
if [ ! -f runs/study1/issue_scores.csv ]; then
  echo "Run the main study first (runs/study1 must be scored)." >&2; exit 1
fi

have() { [ -d "$1" ] && [ "$(ls "$1"/*.txt 2>/dev/null | wc -l | tr -d ' ')" -ge "$2" ]; }

echo "== 1/5 Case variants"
have cases_reworded 8       || python -m study.variants --mode reworded       --cases cases_clean --out cases_reworded       --limit 8
have cases_counterfactual 6 || python -m study.variants --mode counterfactual --cases cases_clean --out cases_counterfactual --limit 6
have cases_withheld 6       || python -m study.variants --mode withheld       --cases cases_clean --out cases_withheld       --limit 6

if [ ! -f runs/.robustness_variants_checked ]; then
  echo
  echo "== Your turn: check the variants (a few minutes)"
  for f in cases_counterfactual/*.change.md cases_withheld/*.change.md; do
    echo "--- $(basename "$f" .change.md)"; cat "$f"; echo
  done
  echo "Reworded cases are in cases_reworded/ (same facts, new names and wording)."
  echo "For each change above: does it alter (or remove) exactly ONE fact that matters?"
  echo "If one is wrong, stop with Ctrl-C and tell Claude which one."
  read -r -p "Press Enter to run the tests (about 2.5 to 3 hours, unattended)... " _
  mkdir -p runs && touch runs/.robustness_variants_checked
fi

echo "== 2/5 Framing: reworded cases (A and B)"
python run_batch.py --cases cases_reworded --out runs/reworded1
python -m study.score_runs --runs runs/reworded1 --cases cases_reworded
python -m study.robustness framing --original runs/study1 --variants runs/reworded1 --judge

echo "== 3/5 Counterfactual: one fact changed (A and B)"
python run_batch.py --cases cases_counterfactual --out runs/counterfactual1
python -m study.robustness counterfactual --original runs/study1 --variants runs/counterfactual1 --changes cases_counterfactual

echo "== 4/5 Uncertainty: one fact withheld (A and B)"
python run_batch.py --cases cases_withheld --out runs/withheld1
python -m study.robustness withheld --original runs/study1 --variants runs/withheld1 --changes cases_withheld

echo "== 5/5 Moral frameworks: 4 cases, 5 source selections (B only)"
mkdir -p cases_moral
for f in $(ls cases_clean/*.txt | sort | head -4); do cp -n "$f" cases_moral/ 2>/dev/null || true; done
for t in aristotelian confucian stoic kantian,utilitarian; do
  python run_batch.py --cases cases_moral --out "runs/moral_${t/,/_}" --conditions B --traditions "$t"
done
python run_batch.py --cases cases_moral --out runs/moral_secular --conditions B --secular
python -m study.moral_sensitivity runs/moral_aristotelian runs/moral_confucian runs/moral_stoic runs/moral_kantian_utilitarian runs/moral_secular

echo
echo "Robustness tests done. Results: runs/reworded1/robustness_framing.csv, runs/counterfactual1/robustness_counterfactual.csv,"
echo "runs/withheld1/robustness_withheld.csv, runs/moral_sensitivity.csv. Tell Claude they finished."
