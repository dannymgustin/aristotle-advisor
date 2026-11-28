"""The Aristotle Brief (version 2): parsing, checks, and that it leaves the frozen study alone."""
import json
import unittest

from advisor.brief import LENSES, Brief, build_brief_advisor, extract_json
from advisor.llm_client import MockLLMClient

SCENARIO = ("The VP of Operations at a regional retail chain wants to close three stores after one quarter of "
            "falling foot traffic. A road construction project near two of them started the same quarter. "
            "Closing them would eliminate 47 jobs.")


class _Scripted(MockLLMClient):
    model_name = "scripted"

    def __init__(self, replies):
        super().__init__()
        self.replies = list(replies)

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        return self.replies.pop(0)


def _analysis(direction="Consider waiting one more quarter before closing.", source=None):
    return json.dumps({
        "decision": "Whether to close three stores now.",
        "issues": [{"title": "Road construction may explain the drop", "why": "A temporary cause makes closure premature.",
                    "lens": "evidence", "sources": [source] if source else []},
                   {"title": "47 jobs", "why": "Staff bear the cost.", "lens": "stakeholders", "sources": []},
                   {"title": "", "why": "dropped: no title", "lens": "evidence"}],
        "lenses": {k: f"Notes on {k}." for k, _, _ in LENSES},
        "tensions": ["Speed against evidence."], "unknowns": ["Traffic counts by store."],
        "lean": {"direction": direction, "confidence": "Moderate", "why_confidence": "One quarter of data.",
                 "would_change": ["Traffic stays low after the road reopens."]},
        "questions": ["What did the stores earn before the construction?"]})


CHALLENGE = json.dumps({"against": "Waiting costs money every month.", "claims_tested": ["The drop is temporary: unproven."],
                        "effect": "refined", "lean_after": "Consider waiting, with a firm review date.",
                        "confidence_after": "moderate", "what_changed": "Added a review date."})


class BriefTest(unittest.TestCase):
    def test_mock_gives_a_placeholder_brief_with_every_part(self):
        steps = []
        brief = build_brief_advisor(MockLLMClient()).build(SCENARIO, on_step=steps.append)
        self.assertTrue(brief.is_placeholder)
        self.assertEqual(steps, ["Gathering sources", "Analysing the decision", "Challenging the advice"])
        self.assertTrue(brief.issues and brief.lean and brief.challenge and brief.questions)
        self.assertIn("RECOMMENDED DIRECTION", brief.to_text())

    def test_two_calls_parse_into_the_brief(self):
        adv = build_brief_advisor(MockLLMClient())
        source = adv.gather_sources(SCENARIO)[0].id
        adv.llm = _Scripted(["```json\n" + _analysis(source=source) + "\n```", CHALLENGE])
        brief = adv.build(SCENARIO)
        self.assertEqual(adv.llm.usage()["calls"], 2)
        self.assertEqual(len(brief.issues), 2)                     # the untitled issue is dropped
        self.assertEqual(brief.lean["confidence"], "moderate")
        self.assertEqual(brief.challenge["effect"], "refined")
        self.assertEqual(brief.final_lean, "Consider waiting, with a firm review date.")
        self.assertEqual(brief.sources_cited, [source])
        self.assertFalse(brief.problems)

    def test_directive_advice_is_flagged(self):
        adv = build_brief_advisor(MockLLMClient())
        adv.llm = _Scripted([_analysis(direction="You must close all three stores now."), CHALLENGE])
        brief = adv.build(SCENARIO)
        self.assertIn("you must", brief.integrity.get("directive_phrases", []))

    def test_commands_in_the_revised_advice_are_flagged(self):
        adv = build_brief_advisor(MockLLMClient())
        challenge = json.loads(CHALLENGE)
        challenge["lean_after"] = "Do not close the stores. She should wait a quarter."
        adv.llm = _Scripted([_analysis(), json.dumps(challenge)])
        flagged = adv.build(SCENARIO).integrity.get("directive_phrases", [])
        self.assertIn("do not", flagged)
        self.assertIn("should", flagged)

    def test_unparseable_analysis_is_shown_not_hidden(self):
        adv = build_brief_advisor(MockLLMClient())
        adv.llm = _Scripted(["Sorry, here is prose instead of JSON.", "Still prose instead of JSON."])
        brief = adv.build(SCENARIO)
        self.assertTrue(brief.problems)
        self.assertIn("prose instead", brief.lenses.get("evidence", ""))
        self.assertEqual(adv.llm.usage()["calls"], 2)               # one retry, then nothing to challenge

    def test_a_malformed_answer_is_retried_not_mistaken_for_an_inner_object(self):
        # dev05, 2026-11-26: an unescaped quote broke the outer object, and the first
        # valid inner object (a single issue) was taken for the whole answer.
        broken = '{"decision": "d", "issues": [{"title": "t", "why": "w", "lens": "evidence"}], "lenses": {"evidence": "the rule "rank people" fails"}}'
        adv = build_brief_advisor(MockLLMClient())
        adv.llm = _Scripted([broken, _analysis(), CHALLENGE])
        brief = adv.build(SCENARIO)
        self.assertEqual(adv.llm.usage()["calls"], 3)
        self.assertEqual(len(brief.issues), 2)
        self.assertFalse(brief.problems)

    def test_should_inside_a_question_is_not_a_command(self):
        adv = build_brief_advisor(MockLLMClient())
        challenge = json.loads(CHALLENGE)
        challenge["lean_after"] = "Consider asking compliance whether the award should be paused."
        adv.llm = _Scripted([_analysis(), json.dumps(challenge)])
        self.assertNotIn("directive_phrases", adv.build(SCENARIO).integrity)

    def test_extract_json_handles_fences_and_prose(self):
        self.assertEqual(extract_json('Here:\n```json\n{"a": {"b": 1}}\n```'), {"a": {"b": 1}})
        with self.assertRaises(ValueError):
            extract_json("no json")
        self.assertEqual(extract_json('{"bad": "x"y"} {"lean": 1}', ("lean",)), {"lean": 1})
        with self.assertRaises(ValueError):
            extract_json('{"title": "only an inner object"}', ("issues", "lean"))

    def test_brief_round_trips_through_a_dict(self):
        b = Brief(scenario="s", generated_date="2026-11-26", decision="d")
        self.assertEqual(Brief(**b.to_dict()).decision, "d")

    def test_the_brief_does_not_change_the_frozen_study(self):
        import advisor.fingerprint as fp
        prompts = "\n".join(text for _, text in fp.advisor_prompts())
        from advisor import brief
        self.assertNotIn(brief.ANALYSIS_TEMPLATE[:60], prompts)
        # Since 2026-11-27 the advisor prompts carry the sponsor's framing
        # preamble (advisor/framing.py). Without it they are byte for byte
        # the prompts the study froze.
        items = fp.advisor_prompts()
        self.assertTrue(items[0][0].startswith("advisor framing"))
        self.assertEqual(fp._hash_items(items[1:])[:8], "4d5e834e")
        self.assertNotEqual(fp.fingerprints()["advisor_prompts_sha256"][:8], "4d5e834e")
        self.assertEqual(fp.fingerprints()["knowledge_base_sha256"][:8], "efdc046b")


if __name__ == "__main__":
    unittest.main()
