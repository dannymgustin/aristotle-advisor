"""SpinozaPopperGateway: chains the four gates into a single pipeline.

See gateway/gates.py for the detailed design caveats (the gate order is an
adaptation of Spinoza's vocabulary, not a faithful rendering of his actual
epistemic ranking; the error-accumulation safeguard against Chen et al.
2024's "accumulative effect" finding). This module is deliberately thin --
it owns sequencing and the final GatewayResult shape, not gate logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from advisor.llm_client import LLMClient
from dimensions.base import DimensionOutput
from gateway.gates import (
    Gate1FirstKindRecognition,
    Gate2SecondKindGrounding,
    Gate3PopperianChallenge,
    Gate4ThirdKindJudgment,
    GateOutput,
)


@dataclass
class GatewayResult:
    gate1: GateOutput
    gate2: GateOutput
    gate3: GateOutput
    gate4: GateOutput

    def all_gates(self) -> List[GateOutput]:
        return [self.gate1, self.gate2, self.gate3, self.gate4]

    @property
    def final_judgment(self) -> str:
        return self.gate4.content


class SpinozaPopperGateway:
    def __init__(self, llm_client: LLMClient, retriever=None, allowed_traditions=None):
        """retriever: when given, each gate is offered the knowledge-base
        entries its method comes from, filtered by allowed_traditions, and
        its citations are tracked. Without one the gates run ungrounded
        (kept for tests and for comparing the two)."""
        kw = dict(retriever=retriever, allowed_traditions=allowed_traditions)
        self.gate1 = Gate1FirstKindRecognition(llm_client, **kw)
        self.gate2 = Gate2SecondKindGrounding(llm_client, **kw)
        self.gate3 = Gate3PopperianChallenge(llm_client, **kw)
        self.gate4 = Gate4ThirdKindJudgment(llm_client, **kw)

    STEP_LABELS = [
        "Framing the decision",
        "Synthesizing the dimension analyses",
        "Building the strongest dissenting case",
        "Forming the advisory lean",
    ]

    def run(self, scenario: str, dimension_outputs: List[DimensionOutput], on_step=None) -> GatewayResult:
        """on_step, if given, is called with a short label before each gate."""
        notify = on_step or (lambda label: None)
        notify(self.STEP_LABELS[0])
        g1 = self.gate1.run(scenario)
        notify(self.STEP_LABELS[1])
        g2 = self.gate2.run(scenario, dimension_outputs)
        notify(self.STEP_LABELS[2])
        g3 = self.gate3.run(scenario, g1, g2)
        notify(self.STEP_LABELS[3])
        g4 = self.gate4.run(scenario, g2, g3, gate1=g1)
        return GatewayResult(gate1=g1, gate2=g2, gate3=g3, gate4=g4)
