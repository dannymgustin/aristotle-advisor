"""The sponsor's framing (advisor/framing.py) reaches every call of the
Aristotle Advisor and the Brief, and never the two baselines."""
import unittest

from advisor.baseline import BaselineAdvisor
from advisor.brief import build_brief_advisor
from advisor.factory import build_advisor
from advisor.framing import ADVISOR_FRAMING
from advisor.llm_client import MockLLMClient
from advisor.structured_baseline import StructuredBaselineAdvisor

SCENARIO = ("A regional manager must decide whether to close an underperforming store "
            "that employs 40 people in a small town.")


class Recording(MockLLMClient):
    def __init__(self):
        super().__init__()
        self.systems = []

    def complete(self, system_prompt, user_prompt):
        self.systems.append(system_prompt)
        return super().complete(system_prompt, user_prompt)


class FramingTests(unittest.TestCase):
    def test_framing_names_the_sponsors_considerations(self):
        for phrase in ("philosophical advisor for business decisions", "balanced scorecard",
                       "truth and evidence", "moral obligations", "cultural context", "stakeholder perspectives"):
            self.assertIn(phrase, ADVISOR_FRAMING)

    def test_every_advisor_call_is_framed(self):
        llm = Recording()
        build_advisor(llm).build(SCENARIO)
        self.assertEqual(len(llm.systems), 13)
        self.assertTrue(all(s.startswith(ADVISOR_FRAMING) for s in llm.systems))

    def test_brief_calls_are_framed(self):
        llm = Recording()
        build_brief_advisor(llm).build(SCENARIO)
        self.assertTrue(llm.systems)
        self.assertTrue(all(s.startswith(ADVISOR_FRAMING) for s in llm.systems))

    def test_baselines_are_not_framed(self):
        for advisor in (BaselineAdvisor, StructuredBaselineAdvisor):
            llm = Recording()
            advisor(llm).advise(SCENARIO)
            self.assertTrue(llm.systems)
            self.assertFalse(any("philosophical advisor" in s for s in llm.systems))


if __name__ == "__main__":
    unittest.main()
