"""Tradition selection presets.

The specification asks for user-selectable traditions and a mandatory
secular-only mode. This file is the single place that says which source
packs each choice includes.

What counts as "secular": until 2026-11-27 the preset took a narrow reading
that left out Aristotle, the Stoics and Spinoza. On 2026-11-27 the sponsor
asked for them to be included, since their reasoning is philosophical rather
than religious and a moral dimension can draw on secular philosophy. The
validation study (run on 2026-11-26 and 27) used the narrow reading. The
Confucian and Bhagavad Gita packs remain outside secular mode; the sponsor
named only Aristotle, the Stoics and Spinoza.

The Kantian and utilitarian packs were added on 2026-11-25. Before that,
secular mode left the Virtues and Moral Counsel dimensions with no sources.
Popper (critical rationalism) and the NIST AI RMF (professional standards)
were added later the same day; both are secular on any reading.
"""
from __future__ import annotations

from knowledge_base.schema import TRADITION_VOCAB

TRADITION_LABELS = {
    "aristotelian": "Aristotelian",
    "stoic": "Stoic",
    "spinoza": "Spinoza",
    "confucian": "Confucian",
    "gita": "Bhagavad Gita",
    "behavioral": "Behavioral science (secular)",
    "ai_research": "AI and decision-support research (secular)",
    "kantian": "Kantian ethics (secular)",
    "utilitarian": "Utilitarian ethics (secular)",
    "critical_rationalism": "Popper's critical rationalism (secular)",
    "professional_standards": "Professional and public standards (secular)",
    "practical_method": "Practical decision method (secular)",
    "smith": "Adam Smith's moral philosophy (secular)",
}
assert set(TRADITION_LABELS) == TRADITION_VOCAB, "every tradition needs a label"

ALL_TRADITIONS = frozenset(TRADITION_VOCAB)
SECULAR_ONLY = frozenset({
    "aristotelian", "stoic", "spinoza",
    "behavioral", "ai_research", "kantian", "utilitarian",
    "critical_rationalism", "professional_standards", "practical_method",
    "smith",
})
