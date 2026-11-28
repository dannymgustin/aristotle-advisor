#!/usr/bin/env python3
"""Write docs/KNOWLEDGE_BASE.md: a datasheet for the knowledge base.

    python -m tools.kb_datasheet

The specification asks that each source pack document its provenance,
edition or translation, selection rationale, retrieval mechanism, citation
method and limitations. Counts, editions, URLs and coverage are generated
from the YAML files so they cannot drift; the rationale and limitations of
each pack are written below by hand. The format follows the idea of
"datasheets for datasets" (Gebru et al., 2021): say what is in the
collection, why, how it was made, and what it should not be used for.
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict

from advisor.fingerprint import ROOT, knowledge_base_fingerprint
from knowledge_base.loader import load_all
from knowledge_base.schema import DIMENSION_VOCAB
from knowledge_base.traditions import SECULAR_ONLY, TRADITION_LABELS

DIMENSION_ORDER = ["evidence", "alternatives", "stakeholders", "virtues_character",
                   "moral_wisdom_counsel", "bias_audit", "ai_analytics_audit", "reflection_learning"]
assert set(DIMENSION_ORDER) == DIMENSION_VOCAB

RATIONALE = {
    "aristotelian": (
        "The project's governing tradition. Practical wisdom (phronesis, NE VI.5) defines the advisor's aim; "
        "deliberation about means (III.3) grounds the Alternatives dimension; equity (V.10) grounds the question "
        "of when a rule should bend to a case. Steyl (2020) supplies the modern reading of sunesis and gnome "
        "used by the Virtues dimension.",
        "W. D. Ross's translation is old and Aristotle's terms are contested; the advising-Alexander entry is a "
        "placeholder for the governing metaphor and is not citable as a historical claim."),
    "stoic": (
        "Marcus Aurelius on cooperation and on acting well in the present gives the Stakeholders and Moral "
        "Counsel dimensions a Stoic voice.",
        "Two passages only; Long's translation is archaic in style."),
    "spinoza": (
        "Supplies the vocabulary of the Gateway: three kinds of knowledge (Ethics II.40, Schol. 2) and the "
        "ranking of the third kind highest (V.25).",
        "The Gateway's order adapts Spinoza's terms and does not follow his ranking; every description of the "
        "Gateway must say so."),
    "confucian": (
        "The Analects on the exemplary person, reciprocity and righteousness over gain give the Virtues, "
        "Stakeholders and Moral Counsel dimensions a non-Western tradition, as the specification requires.",
        "Legge's 1861 translation uses dated terms (\"superior man\"); four passages cannot represent the "
        "tradition's range."),
    "gita": (
        "Action without attachment to its fruits gives the Moral Counsel and Bias Audit dimensions a "
        "counterweight to outcome-driven justification.",
        "One passage, in Edwin Arnold's verse rendering, which is loose. A prose translation should be added."),
    "kantian": (
        "The universal-law and humanity formulas give secular mode a duty-based moral voice for the Virtues, "
        "Stakeholders and Moral Counsel dimensions.",
        "Abbott's translation; two formulas only, without Kant's own qualifications."),
    "utilitarian": (
        "Mill's greatest-happiness principle and impartial-spectator standard give secular mode a "
        "consequence-based moral voice.",
        "Two passages from Chapter 2 only."),
    "critical_rationalism": (
        "Popper's falsification test grounds the Strongest Dissenting Case (the Gateway's challenge step) and "
        "the Evidence dimension's question about evidence that would have appeared either way.",
        "In copyright, so paraphrased; Popper wrote about scientific theories, and applying the test to a "
        "manager's beliefs is this project's adaptation."),
    "professional_standards": (
        "The NIST AI Risk Management Framework gives the AI and Analytics Audit dimension a public standard for "
        "trustworthiness, human oversight and the limits of measurement. It also starts the professional-ethics "
        "pack the specification asks for.",
        "Written for organizations that build or deploy AI, not for a single decision. Appendix C was not read "
        "verbatim and is not used. No management or accounting code of conduct is included yet."),
    "practical_method": (
        "Franklin's 1772 letter on weighing reasons for and against a choice (\"prudential algebra\") gives the "
        "Alternatives dimension, which the retrieval audit found under-sourced, a public-domain method source.",
        "One letter. The joining punctuation of the last quoted piece and the print page numbers should be checked "
        "against the Papers of Benjamin Franklin."),
    "smith": (
        "Smith's account of prudence in The Theory of Moral Sentiments is a secular virtue ethics written about "
        "commercial life. It gives secular mode a virtue-based voice for the Virtues and Moral Counsel dimensions, "
        "which the retrieval audit found under-sourced.",
        "Copied from a web edition that does not name its source edition; check against the Glasgow edition "
        "before quoting. Two passages on prudence cannot represent Smith's whole theory (for example the "
        "impartial spectator)."),
    "behavioral": (
        "Tversky and Kahneman, Simon, the Kahneman, Lovallo and Sibony checklist, Argyris and Schon, and Heath "
        "and Heath ground the Evidence, Alternatives, Bias Audit and Reflection dimensions, as the "
        "specification names them.",
        "Three entries (Kahneman, Lovallo and Sibony; Argyris and Schon; Heath and Heath) have verified "
        "citations but have not been compared with the full text."),
    "ai_research": (
        "Empirical work on automation bias, algorithm aversion and appreciation, cognitive forcing, citation "
        "faithfulness and reflection machines grounds the AI and Analytics Audit and the advisor's own design.",
        "Findings are paraphrased from single studies with specific samples and tasks; the notes state the "
        "limits of each."),
}

STATUS_LABELS = {
    "fetched_from_primary_source": "quotation copied from a public text",
    "paraphrase_checked_against_source": "paraphrase checked against the full text",
    "paraphrase_with_citation": "paraphrase, citation checked only",
    "unverified_placeholder": "placeholder, not citable",
    "human_verified": "checked by a human against the edition",
}


def render() -> str:
    entries = load_all()
    by_trad = defaultdict(list)
    for e in entries:
        by_trad[e.tradition].append(e)
    status = Counter(e.verification_status.value for e in entries)
    missing_rationale = sorted(set(by_trad) - set(RATIONALE))
    if missing_rationale:
        raise SystemExit(f"Write a rationale for: {missing_rationale}")

    lines = [
        "# Knowledge Base Datasheet (generated)",
        "",
        "Generated by `python -m tools.kb_datasheet` from `knowledge_base/sources/*.yaml`. Counts, editions and "
        "coverage come from the files; rationale and limitations are written in the tool.",
        "",
        f"Entries: {len(entries)} in {len(by_trad)} source packs. Fingerprint: `{knowledge_base_fingerprint()}`.",
        "",
        "## How entries are graded",
        "",
        "| Status | Meaning | Entries |",
        "|---|---|---|",
    ]
    for key, label in STATUS_LABELS.items():
        lines.append(f"| `{key}` | {label} | {status.get(key, 0)} |")
    lines += [
        "",
        "Content types separate quotation (the source's own words), paraphrase, interpretation and system "
        "inference, as the specification requires. A quotation must have a locator and a URL; a checked "
        "paraphrase must have a locator and a URL. The loader rejects entries that break these rules.",
        "",
        "## Retrieval and citation",
        "",
        "- Retrieval: each dimension and each Gateway step is first given the entries its prompt depends on "
        "(pinned by id), then the best TF-IDF matches to the case among entries tagged for that dimension, then "
        "other tagged entries, up to a fixed number. All of this is filtered by the user's tradition selection. "
        "Entries graded as placeholders are never offered. The Moral Counsel and Virtues dimensions take at most "
        "two entries from any one tradition, so one pack cannot crowd out the others. Each entry is shown to the "
        "model with its tradition, content type and verification status. See docs/RETRIEVAL_AUDIT.md for how "
        "much the ranking method matters at this library size.",
        "- Citation: the model must put an entry's id in brackets after any sentence that uses it. The "
        "memorandum lists, for each section, the entries cited separately from those offered but not cited. "
        "Every memorandum also runs integrity checks: quotations not found in the case or the offered sources, "
        "figures not found in either, and ids that were never offered are all flagged.",
        "- Faithfulness: a cited id shows that an entry was referenced, not that it was represented fairly. The "
        "validation study judges each citation as faithful, distorted or decorative.",
        "",
        "## Coverage: entries per dimension and tradition",
        "",
        "| Tradition | Secular | " + " | ".join(DIMENSION_ORDER) + " |",
        "|---|---|" + "---|" * len(DIMENSION_ORDER),
    ]
    for trad in sorted(by_trad):
        counts = Counter(t for e in by_trad[trad] for t in e.dimension_tags)
        lines.append(f"| {TRADITION_LABELS[trad]} | {'yes' if trad in SECULAR_ONLY else 'no'} | "
                     + " | ".join(str(counts.get(d, 0) or "") for d in DIMENSION_ORDER) + " |")
    secular = Counter(t for e in entries if e.tradition in SECULAR_ONLY for t in e.dimension_tags)
    total = Counter(t for e in entries for t in e.dimension_tags)
    lines.append("| **All** | | " + " | ".join(str(total.get(d, 0)) for d in DIMENSION_ORDER) + " |")
    lines.append("| **Secular mode** | | " + " | ".join(str(secular.get(d, 0)) for d in DIMENSION_ORDER) + " |")
    thin = [d for d in DIMENSION_ORDER if secular.get(d, 0) < 2]
    lines += ["", ("Dimensions with fewer than two sources in secular mode: " + ", ".join(thin) + ".")
              if thin else "Every dimension has at least two sources in secular mode."]

    lines += ["", "## Source packs", ""]
    for trad in sorted(by_trad):
        es = by_trad[trad]
        why, limits = RATIONALE[trad]
        st = Counter(e.verification_status.value for e in es)
        editions = sorted({e.translator_or_edition for e in es if e.translator_or_edition})
        urls = sorted({e.source_url for e in es if e.source_url})
        lines += [
            f"### {TRADITION_LABELS[trad]} (`{trad}`, {len(es)} entries)",
            "",
            f"Why it is included: {why}",
            "",
            f"Limitations: {limits}",
            "",
            "Status: " + ", ".join(f"{STATUS_LABELS[k]} {v}" for k, v in st.items()) + ".",
            "",
            "Editions and translations:",
        ]
        lines += [f"- {ed}" for ed in editions] or ["- (not recorded)"]
        lines += ["", "Source URLs:"] + [f"- {u}" for u in urls] + ["", "| Entry | Type | Status | Locator | Dimensions |",
                                                                       "|---|---|---|---|---|"]
        for e in es:
            lines.append(f"| `{e.id}` | {e.content_type.value} | {e.verification_status.value} | "
                         f"{(e.locator or '').replace('|', '/')} | {', '.join(e.dimension_tags)} |")
        lines.append("")
    lines += [
        "## What this knowledge base should not be used for",
        "",
        "- It is not a representative sample of any tradition. It was selected to ground eight specific "
        "questions about management decisions, and small packs mean a tradition's absence from an answer says "
        "nothing about the tradition.",
        "- Quotations copied by an automated reader should be checked against a print edition before they are "
        "quoted in the final report.",
        "- Paraphrases of copyrighted works are this project's wording, not the authors'.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    out = ROOT / "docs" / "KNOWLEDGE_BASE.md"
    out.write_text(render(), encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
