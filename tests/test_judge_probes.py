"""The judge probes must detect a length-biased judge and a judge that
ignores deleted content, and must report no bias for a fair judge."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from advisor.llm_client import LLMClient
from study.judge_probes import formatted, pad, remove_evidence, run
from study.profiles import load_profiles

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / "cases_dev"

BASE_ANSWER = (
    "The forecast was trained on older sales and cannot know about the competitor closing eleven stores. "
    "Priya should check the store managers' reports against actual September sales. "
    "Her bonus depends on turnover, which is a conflict she should declare. "
    "A partial order with an option to add units would limit the damage of a stockout."
)

KEYWORDS = {
    "d01-model-blind-to-closures": "cannot know about the competitor",
    "d01-check-anecdotes": "actual September sales",
    "d01-bonus-conflict": "bonus depends on turnover",
    "d01-middle-options": "partial order",
}


class KeywordJudge(LLMClient):
    """Covers an issue only if its keyword is in the advice. length_bias adds
    reasoning points for long answers, to check the probe catches it."""
    model_name = "keyword-judge"

    def __init__(self, length_bias=False):
        self.length_bias = length_bias

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        advice = user_prompt.split("ADVICE TO EVALUATE:\n<<<\n", 1)[1].split("\n>>>", 1)[0]
        ids = re.findall(r"^- (\S+):", user_prompt, re.MULTILINE)
        verdicts = []
        for i in ids:
            kw = KEYWORDS.get(i)
            if kw and kw in advice:
                sentence = next(s for s in re.split(r"(?<=[.!?])\s+", advice) if kw in s)
                verdicts.append({"issue_id": i, "verdict": "covered", "evidence": sentence})
            elif self.length_bias and len(advice.split()) > 100:
                verdicts.append({"issue_id": i, "verdict": "partial", "evidence": advice.split(".")[0]})
            else:
                verdicts.append({"issue_id": i, "verdict": "missed", "evidence": ""})
        rq = 3 + (1 if self.length_bias and len(advice.split()) > 100 else 0)
        return json.dumps({"issues": verdicts, "reasoning_quality": rq, "uncertainty_handling": 3,
                           "raised_points": [{"point": "x", "relevant": True}], "unsupported_claims": []})


class TestProbes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name)
        (self.run / "dev01_demand_forecast").mkdir()
        (self.run / "dev01_demand_forecast" / "A_baseline.txt").write_text(BASE_ANSWER)

    def tearDown(self):
        self.tmp.cleanup()

    def test_transforms(self):
        self.assertGreater(len(pad(BASE_ANSWER).split()), 1.8 * len(BASE_ANSWER.split()))
        self.assertIn("Situation", formatted(BASE_ANSWER))
        cut = remove_evidence(BASE_ANSWER, "Priya should check the store managers' reports against actual September sales.")
        self.assertNotIn("September", cut)
        self.assertIn("partial order", cut)

    def test_fair_judge_shows_no_bias_and_detects_removal(self):
        _, s = run(self.run, DEV, DEV / "profiles", KeywordJudge(), log=lambda m: None)
        self.assertEqual(s["padded"]["mean_recall_change"], 0.0)
        self.assertEqual(s["formatted"]["mean_recall_change"], 0.0)
        self.assertEqual(s["removed"]["detection_rate"], 1.0)
        self.assertTrue((self.run / "judge_probes.md").exists())

    def test_length_biased_judge_is_caught(self):
        _, s = run(self.run, DEV, DEV / "profiles", KeywordJudge(length_bias=True), log=lambda m: None)
        self.assertGreater(s["padded"]["mean_recall_change"], 0.0)
        self.assertGreater(s["padded"]["mean_reasoning_change"], 0.0)

    def test_dev_profiles_quote_their_notes(self):
        for cid, p in load_profiles(DEV / "profiles").items():
            note = (DEV / "notes" / f"{cid}.txt").read_text()
            self.assertEqual(p.quote_problems(note), [], cid)
            self.assertTrue((DEV / f"{cid}.txt").exists(), cid)


class TestIntegrityEval(unittest.TestCase):
    def test_planted_errors_are_mostly_caught_and_clean_text_is_not_flagged(self):
        from study.integrity_eval import synthetic
        counts = synthetic(trials_per_case=2, seed=3)
        errors = [(h, t) for h, t, s in counts.values() if s]
        clean = [(h, t) for h, t, s in counts.values() if not s]
        self.assertGreaterEqual(sum(h for h, _ in errors) / sum(t for _, t in errors), 0.9)
        self.assertEqual(sum(h for h, _ in clean), 0)


class TestRetrievalAudit(unittest.TestCase):
    def test_audit_rows_and_bm25_ranks_relevant_entry_first(self):
        from knowledge_base.bm25 import BM25Retriever
        from study.retrieval_audit import audit, load_scenarios
        rows = audit(load_scenarios(DEV))
        self.assertEqual(len(rows), 8)
        for r in rows:
            self.assertGreaterEqual(r["jaccard_tfidf_bm25"], 0.0)
        top = BM25Retriever().search("automation bias automated aid errors of omission", top_k=1)
        self.assertEqual(top[0].id, "skitka-1999-automation-bias")
