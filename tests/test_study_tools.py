"""Tests for the pieces added for the validation study and the demo app:
usage and cost tracking, tradition selection, the plain-AI baseline, the
batch runner, and the structured memorandum."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from advisor.baseline import BaselineAdvisor
from advisor.factory import ALL_DIMENSION_CLASSES, build_advisor
from advisor.llm_client import LLMClient, MockLLMClient, estimate_cost_usd
from advisor.memorandum import HumanDecisionRecord
from knowledge_base.traditions import ALL_TRADITIONS, SECULAR_ONLY
from run_batch import load_cases, run_batch, summarize

SCENARIO = "A VP wants to close three stores based on one quarter of declining foot traffic."


class RecordingClient(LLMClient):
    """Keeps every prompt it is sent."""

    model_name = "mock"

    def __init__(self):
        self.prompts = []

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        self.prompts.append((system_prompt, user_prompt))
        return "ok"


class TestUsageAndCost(unittest.TestCase):
    def test_full_advisor_makes_thirteen_calls_and_baseline_makes_one(self):
        llm = MockLLMClient()
        build_advisor(llm).build(SCENARIO)
        self.assertEqual(llm.usage()["calls"], len(ALL_DIMENSION_CLASSES) + 4 + 1)
        llm.reset_usage()
        BaselineAdvisor(llm).advise(SCENARIO)
        self.assertEqual(llm.usage()["calls"], 1)

    def test_cost_estimate(self):
        self.assertEqual(estimate_cost_usd("mock", 10, 10), 0.0)
        self.assertEqual(estimate_cost_usd("claude-sonnet-5-5", 1_000_000, 1_000_000), 12.0)
        self.assertIsNone(estimate_cost_usd("some-future-model", 1000, 1000))

    def test_progress_callback_fires_once_per_step(self):
        builder = build_advisor(MockLLMClient())
        labels = []
        builder.build(SCENARIO, on_step=labels.append)
        self.assertEqual(len(labels), builder.total_steps)


class TestParallelDimensions(unittest.TestCase):
    def test_parallel_run_keeps_order_and_reports_progress_from_the_calling_thread(self):
        import os
        import threading
        main = threading.get_ident()
        seen = []
        os.environ["ARISTOTLE_WORKERS"] = "4"
        try:
            memo = build_advisor(MockLLMClient()).build(SCENARIO, on_step=lambda label: seen.append(threading.get_ident()))
        finally:
            del os.environ["ARISTOTLE_WORKERS"]
        self.assertEqual(set(seen), {main})
        self.assertEqual(list(memo.dimension_outputs), [c.name for c in ALL_DIMENSION_CLASSES])


class TestTraditionSelection(unittest.TestCase):
    def test_secular_mode_offers_only_secular_sources(self):
        memo = build_advisor(MockLLMClient(), allowed_traditions=SECULAR_ONLY).build(SCENARIO)
        offered = {e.tradition for out in memo.dimension_outputs.values() for e in out.retrieved}
        self.assertTrue(offered)
        self.assertTrue(offered <= set(SECULAR_ONLY), offered)

    def test_secular_mode_includes_aristotle_stoics_and_spinoza(self):
        self.assertTrue({"aristotelian", "stoic", "spinoza"} <= set(SECULAR_ONLY))
        self.assertFalse({"confucian", "gita"} & set(SECULAR_ONLY))

    def test_a_narrow_selection_reports_the_core_sources_it_left_out(self):
        # The gateway pins Spinoza and Aristotle; a selection without them
        # must say so rather than degrade silently.
        memo = build_advisor(MockLLMClient(), allowed_traditions={"behavioral", "kantian"}).build(SCENARIO)
        flags = [f for g in memo.gateway_result.all_gates() for f in g.flags]
        self.assertTrue(any("left out by the tradition selection" in f for f in flags))

    def test_all_traditions_is_the_same_as_no_filter(self):
        a = build_advisor(MockLLMClient()).build(SCENARIO)
        b = build_advisor(MockLLMClient(), allowed_traditions=ALL_TRADITIONS).build(SCENARIO)
        ids = lambda m: {n: [e.id for e in o.retrieved] for n, o in m.dimension_outputs.items()}
        self.assertEqual(ids(a), ids(b))


class TestBaseline(unittest.TestCase):
    def test_baseline_sees_the_scenario_and_no_knowledge_base(self):
        llm = RecordingClient()
        BaselineAdvisor(llm).advise(SCENARIO)
        system_prompt, user_prompt = llm.prompts[0]
        self.assertIn(SCENARIO, user_prompt)
        for needle in ("Reference material", "tversky-kahneman", "bracketed id"):
            self.assertNotIn(needle, system_prompt + user_prompt)


class TestMemorandumStructure(unittest.TestCase):
    def setUp(self):
        self.memo = build_advisor(MockLLMClient()).build(SCENARIO)

    def test_to_dict_is_json_serializable_and_lists_sources_per_dimension(self):
        data = json.loads(json.dumps(self.memo.to_dict()))
        self.assertEqual(len(data["sections"]), 14)
        self.assertEqual(len(data["dimensions"]), 8)
        self.assertIn("offered_source_ids", data["dimensions"]["evidence"])
        self.assertIsNone(data["human_decision"])

    def test_human_decision_is_recorded_as_the_humans_words(self):
        self.memo.record_human_decision(HumanDecisionRecord(
            decision="Pause for a four-week review", decision_maker="A. Person, VP",
            date_decided="2026-11-16", rationale="Evidence was too thin.",
        ))
        body = self.memo.section("Human Decision Record").body
        self.assertIn("Pause for a four-week review", body)
        self.assertIn("not generated by the advisor", body)
        self.assertEqual(self.memo.to_dict()["human_decision"]["decision_maker"], "A. Person, VP")

    def test_reflection_plan_is_kept_out_of_the_synthesis(self):
        llm = RecordingClient()
        build_advisor(llm).build(SCENARIO)
        synthesis_prompts = [u for s, u in llm.prompts if "Tensions and Tradeoffs section" in s]
        self.assertEqual(len(synthesis_prompts), 1)
        self.assertIn("-- evidence --", synthesis_prompts[0])
        self.assertNotIn("-- reflection_learning --", synthesis_prompts[0])


class TestBatchRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.cases = root / "cases"
        self.cases.mkdir()
        (self.cases / "case_b.txt").write_text("Second case text.", encoding="utf-8")
        (self.cases / "case_a.txt").write_text("First case text.", encoding="utf-8")
        (self.cases / "empty.txt").write_text("   ", encoding="utf-8")
        (self.cases / "notes.md").write_text("not a case", encoding="utf-8")
        self.out = root / "runs"

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_cases_takes_non_empty_txt_files_in_order(self):
        self.assertEqual([cid for cid, _ in load_cases(self.cases)], ["case_a", "case_b"])

    def test_case_containing_teaching_note_material_stops_the_batch(self):
        (self.cases / "case_c.txt").write_text("Story text.\nTeaching Notes\nThe answer is...", encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            load_cases(self.cases)
        self.assertIn("case_c.txt", str(ctx.exception))

    def test_batch_writes_outputs_manifest_and_run_info(self):
        rows = run_batch(self.cases, self.out, ["A", "B"], MockLLMClient(), log=lambda m: None)
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["status"] == "ok" for r in rows))
        for case_id in ("case_a", "case_b"):
            for name in ("A_baseline.txt", "B_aristotle.txt", "B_aristotle.json"):
                self.assertTrue((self.out / case_id / name).exists(), f"{case_id}/{name}")
        with (self.out / "manifest.csv").open(encoding="utf-8") as fh:
            manifest = list(csv.DictReader(fh))
        self.assertEqual([(r["case_id"], r["condition"], r["calls"]) for r in manifest],
                         [("case_a", "A", "1"), ("case_a", "B", "13"), ("case_b", "A", "1"), ("case_b", "B", "13")])
        info = json.loads((self.out / "run_info.json").read_text(encoding="utf-8"))
        self.assertEqual(info["model"], "mock")
        self.assertIn("2 run(s) completed", summarize(rows[:2]))

    def test_rerun_skips_finished_work_unless_forced(self):
        run_batch(self.cases, self.out, ["A"], MockLLMClient(), log=lambda m: None)
        again = run_batch(self.cases, self.out, ["A"], MockLLMClient(), log=lambda m: None)
        self.assertEqual(again, [])
        forced = run_batch(self.cases, self.out, ["A"], MockLLMClient(), force=True, log=lambda m: None)
        self.assertEqual(len(forced), 2)

    def test_one_failing_case_does_not_stop_the_batch(self):
        class FailsOnSecond(MockLLMClient):
            def complete(self, system_prompt, user_prompt):
                if "Second case" in user_prompt:
                    raise RuntimeError("simulated API failure")
                return super().complete(system_prompt, user_prompt)

        rows = run_batch(self.cases, self.out, ["A"], FailsOnSecond(), log=lambda m: None)
        self.assertEqual([r["status"] for r in rows], ["ok", "error"])
        self.assertFalse((self.out / "case_b" / "A_baseline.txt").exists())
        self.assertIn("FAILED: case_b A", summarize(rows))


if __name__ == "__main__":
    unittest.main()
