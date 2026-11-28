#!/usr/bin/env python3
"""Second-pass cleaning of the split AABRI cases (run after prepare_cases.py).

    python cases/clean_cases.py

Reads cases/<id>.txt and cases/teaching_notes/<id>.txt and writes
cases_clean/<id>.txt (what the advisors see) and
cases_clean/teaching_notes/<id>.txt (what the profiles are drafted from),
plus cases_clean/CLEANING_REPORT.md. The originals are not changed.

Why a second pass (review of the first split, 2026-11-25):
1. Every case opens with an ABSTRACT, keywords and often a "case
   rationale", "learning outcomes" or a named framework. These are the
   case author's own framing of what matters, written for instructors.
   They are removed: they would hand both conditions part of the expert
   answer and push recall toward the ceiling. Both conditions see the same
   cleaned text, so the comparison stays fair.
2. Some narratives still contained teaching material the automatic split
   missed: an epilogue and an instructors' manual (243794), a teaching
   note (233629), an assignment (233750), learning outcomes (213376), or
   the "Answers/Teacher's Notes" heading (213358, 213380, 213495).
3. Retrospective cases are cut at the decision point, so the advisor is
   not shown what happened (193100, 223564, 253969).
4. Three cases are excluded (see EXCLUDE): two describe real, widely
   reported events whose outcomes the model is likely to know, and one is
   a classroom exercise with the expected analysis embedded in it.
5. 264085 had no heading the automatic split recognized; it is split by
   its own section titles.

Every removed passage is appended to that case's cleaned teaching note,
so nothing the expert wrote is lost to the profile drafter. Read the
report and spot-check the cleaned files before running anything.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "cases_clean"

EXCLUDE = {
    "193091": "real, widely reported event (United Airlines' 2018 lottery bonus); the model is likely to "
              "know the outcome, so the case cannot be run blind",
    "243816": "real, widely reported event (Fruit of the Loom plant closures); outcome known, and the case "
              "embeds the authors' structured ethics analysis",
    "254031": "classroom exercise: learning outcomes, a theory primer, a guided activity with example "
              "answers and student-facing exhibits are woven into the narrative",
}

# Narrative is cut at the first line that starts with this heading (or, for
# CUT_AT_PHRASE, at the first occurrence of the phrase anywhere); the rest
# moves to the teaching note.
CUT_AT_PHRASE = {
    "193100": "After another year of this conflict",   # retrospective: removal and resignation
    # Retrospective: Grace has heard the CFO and CTO want David and has the AI's
    # analysis; the narrative then shows her agreeing and a professor
    # explaining organizational politics (the concept the note teaches).
    "253968": "Although Grace was reluctant to base her decision",
    # A professor then walks Grace through a stakeholder analysis and a
    # power-interest grid, which is the analysis the teaching note expects.
    # The narrative ends at "Grace had to do something."
    "264105": "She thought for a moment and searched for her phone contacts",
}
# Cases whose narrative cites research to tell the reader what matters. In
# these, a sentence that cites research and leans on it ("research shows")
# is removed; elsewhere only the parenthetical citation is removed. Cases
# that cite sources for facts of the situation (for example 233629's
# industry data) are not filtered.
CITATION_FILTER = {"203297", "213358", "223564", "254064"}
CITATION_RE = re.compile(r"\s*\([A-Z][^()]{0,120}?,? \d{4}[a-z]?(?:[;,][^)]*)?\)")
LEANS_ON_RESEARCH = re.compile(r"\b(?:research|studies|study|scholars|literature|theor(?:y|ies|ists)|according to|"
                               r"scholarship|evidence suggests|findings)\b", re.IGNORECASE)
# "Ward and Prenzler (2016) stated ...": a sentence that attributes a claim to named researchers.
NARRATIVE_CITE_RE = re.compile(r"\b[A-Z][A-Za-z\-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z\-]+|\s+et al\.)?\s+\(\d{4}[a-z]?\)")
CUT_AT = {
    "213358": "ANSWERS/TEACHER",
    "213376": "Conclusion:",                 # his decision to file, an uncle's legal hint, then learning outcomes
    "213380": "Answers/Teacher",
    "213495": "ANSWERS/TEACHER",
    "223564": "THE DECISION",                # retrospective: the promotion announcement
    "233629": "THE TEACHING NOTE",
    "233750": "REQUIRED",                    # the assignment
    "243794": "EPILOGUE",                    # epilogue, then the instructors' manual
    "253969": "THE CONFRONTATION",           # retrospective: what happened after the fraud was found
}

# Where the narrative starts (front matter before it is removed).
START_RE = re.compile(r"(?im)^\s*(?:case\s+)?introduction:?\s*$|^\s*brief\s+history\s*$")
# Cases whose introduction is itself teaching material (a lesson on the
# concept the case tests, or a literature review) start at a later heading.
START_AT = {
    "203269": "COMPANY OVERVIEW",   # introduction addresses students and faculty
    "223564": "BACKGROUND",         # introduction is a literature review that frames the issue
    "243794": "BACKGROUND",         # introduction defines lapping, the scheme the questions ask about
}
# Sentences addressed to students or describing what "this case" teaches are
# the author's framing, not facts of the situation.
META_RE = re.compile(r"\b(?:this|the)\s+case(?:\s+study)?\b|\bcase\s+study\b|\bas you read\b|"
                     r"\byou will (?:observe|see|need|be asked)\b|\bposed to students\b|\bbusiness faculty\b|"
                     r"\bstudents (?:will|should|are asked|must|can)\b|\bthe reader\b|\bcase questions\b",
                     re.IGNORECASE)
EXTRA_META = {
    "264098": ["What initially appears to be a resource allocation challenge"],
    # Closing literature paragraph that tells the reader what the remedy is.
    "213358": ["It would lead one to believe the same is true for techs"],   # refers to a removed citation
    "223564": ["Balancing sex division in management levels", "Support networks may also reduce",
               "For instance, they argued that", "Organizations should work intentionally to remove obstacles"],
}

# 264085 is laid out as a research paper with the case inside it.
SECTIONS_264085 = {
    "narrative": ("CASE STUDY: NARRATIVE", "Case Study: Application Questions"),
    "appendix": ("APPENDIX", None),
    "notes": ("Case Study: Application Questions", "REFERENCES"),
}

LEAK_RE = re.compile(r"teaching\s+notes?|suggested\s+(?:answers|responses)|teacher'?’?s\s+notes?|"
                     r"instructors?['’]?\s+manual|learning\s+(?:objectives|outcomes)|discussion\s+questions|"
                     r"epilogue|case\s+rationale", re.IGNORECASE)


def strip_running_headers(text: str) -> str:
    """Remove the journal line and the '<short title>, Page N' running head,
    which pypdf can leave in the middle of sentences."""
    text = re.sub(r"(?m)^\s*Journal of Business Cases and Applications.*$", "", text)
    # Running heads sit on their own line on most pages ("Title, Page 3");
    # learn the title from those lines, then remove it wherever it occurs,
    # including where text extraction merged it into a sentence.
    heads = Counter(m.group(1).strip() for m in
                    re.finditer(r"(?m)^\s*([^\n]{3,70}?),\s*Page\s*-?\s*\d+\s*$", text))
    for head in heads:
        text = re.sub(re.escape(head) + r",\s*Page\s*-?\s*\d+", " ", text)
    text = re.sub(r"(?m)^\s*Page\s*-?\s*\d+\s*$", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


META_LOG = {}
LIT_LOG = {}


def drop_research_framing(text: str):
    kept_pars, dropped = [], []
    for par in re.split(r"\n\s*\n", text):
        sentences = re.split(r"(?<=[.!?”\"])\s+(?=[A-Z“\"])", re.sub(r"\s+", " ", par).strip())
        keep = []
        for sent in sentences:
            if (CITATION_RE.search(sent) and LEANS_ON_RESEARCH.search(sent)) or NARRATIVE_CITE_RE.search(sent):
                dropped.append(sent)
            else:
                keep.append(CITATION_RE.sub("", sent))
        if any(k.strip() for k in keep):
            kept_pars.append(" ".join(keep))
    return "\n\n".join(kept_pars), dropped


def drop_meta_sentences(text: str, extra):
    """Remove sentences that talk about the case rather than tell it."""
    paragraphs = re.split(r"\n\s*\n", text)
    kept_pars, dropped = [], []
    for par in paragraphs:
        flat = re.sub(r"\s+", " ", par).strip()
        if not flat:
            continue
        sentences = re.split(r"(?<=[.!?”\"])\s+(?=[A-Z“\"])", flat)
        keep = []
        for sent in sentences:
            # Idioms that mention "the case" without being about the case study.
            probe = re.sub(r"(?i)\bin the case of\b|\b(?:is|was|were|been|be|not)\s+the\s+case\b", "", sent)
            head, colon, rest = sent.partition(":")
            if colon and rest.strip() and META_RE.search(head) and not META_RE.search(rest):
                # "Here are the six characters in this case: Grace ..." keeps the list.
                dropped.append(head + colon)
                keep.append(rest.strip())
            elif META_RE.search(probe) or any(sent.startswith(x) for x in extra):
                dropped.append(sent)
            else:
                keep.append(sent)
        if keep:
            kept_pars.append(" ".join(keep))
    return "\n\n".join(kept_pars), dropped


def _section(text, start, end):
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find(end, i + len(start)) if end else -1
    return text[i:j] if j > 0 else text[i:]


def clean(case_id: str, narrative: str, note: str):
    actions, moved = [], ""
    if case_id == "264085":
        full = note  # the first split put everything in the note
        body = _section(full, *SECTIONS_264085["narrative"])
        appendix = _section(full, *SECTIONS_264085["appendix"])
        notes = _section(full, *SECTIONS_264085["notes"])
        actions.append("split by its own section titles: narrative and appendix kept; abstract, literature "
                       "review, questions and answers moved to the teaching note")
        return strip_running_headers(body + "\n\n" + appendix), notes, actions

    # Headings are matched as whole lines and case-sensitively, so a heading
    # word at the start of an ordinary sentence ("backgrounds, as well as")
    # does not count.
    m = (re.search(r"(?m)^\s*" + re.escape(START_AT[case_id]) + r":?\s*$", narrative) if case_id in START_AT
         else START_RE.search(narrative))
    if m:
        front = narrative[:m.start()]
        narrative = narrative[m.start():]
        actions.append(f"removed front matter ({len(front.split())} words: abstract, keywords, authors"
                       + (", case rationale" if re.search(r"case\s+rationale", front, re.I) else "")
                       + (", learning outcomes" if re.search(r"learning\s+outcomes", front, re.I) else "") + ")")
        moved += front
    else:
        actions.append("WARNING: no Introduction or Brief History heading found; front matter left in place")

    if case_id in CUT_AT_PHRASE:
        # Whitespace-tolerant: PDF text breaks lines inside phrases.
        pm = re.search(r"\s+".join(re.escape(w) for w in CUT_AT_PHRASE[case_id].split()), narrative)
        i = pm.start() if pm else -1
        if i > 0:
            tail = narrative[i:]
            narrative = narrative[:i]
            actions.append(f"cut at '{CUT_AT_PHRASE[case_id]}' ({len(tail.split())} words moved to the teaching note)")
            moved += "\n\n" + tail
        else:
            actions.append(f"WARNING: cut phrase '{CUT_AT_PHRASE[case_id]}' not found")
    if case_id in CUT_AT:
        heading = CUT_AT[case_id]
        cm = re.search(r"(?m)^\s*" + re.escape(heading), narrative)
        if cm:
            tail = narrative[cm.start():]
            narrative = narrative[:cm.start()]
            actions.append(f"cut at '{heading}' ({len(tail.split())} words moved to the teaching note)")
            moved += "\n\n" + tail
        else:
            actions.append(f"WARNING: cut heading '{heading}' not found")
    narrative = strip_running_headers(narrative)
    narrative, dropped = drop_meta_sentences(narrative, EXTRA_META.get(case_id, []))
    if case_id in CITATION_FILTER:
        narrative, lit = drop_research_framing(narrative)
        if lit:
            actions.append(f"removed {len(lit)} sentence(s) that cite research to frame the issue; "
                           "citations stripped from the rest")
            moved += "\n\n[Research-framing sentences removed]\n" + "\n".join(lit)
            LIT_LOG[case_id] = lit
    if dropped:
        actions.append(f"removed {len(dropped)} sentence(s) of authorial framing (listed below)")
        moved += "\n\n[Framing sentences removed]\n" + "\n".join(dropped)
        META_LOG[case_id] = dropped
    leaks = sorted({x.group(0).lower() for x in LEAK_RE.finditer(narrative)})
    if leaks:
        actions.append(f"CHECK: narrative still mentions {', '.join(leaks)}")
    notes = (note.strip() + "\n\n[Material removed from the narrative by clean_cases.py]\n\n" + moved.strip()) \
        if moved.strip() else note.strip()
    return narrative, notes, actions


def main() -> int:
    (OUT / "teaching_notes").mkdir(parents=True, exist_ok=True)
    ids = sorted({p.stem for p in (HERE / "teaching_notes").glob("*.txt")})
    if not ids:
        print("No split cases found. Run cases/prepare_cases.py first.")
        return 1
    report = ["# Case cleaning report (generated by cases/clean_cases.py)", "",
              "Read this, then spot-check each cleaned case against its PDF.", "",
              "| Case | Words before | Words after | Actions |", "|---|---|---|---|"]
    kept = 0
    for cid in ids:
        narrative = (HERE / f"{cid}.txt").read_text(encoding="utf-8") if (HERE / f"{cid}.txt").exists() else ""
        note = (HERE / "teaching_notes" / f"{cid}.txt").read_text(encoding="utf-8")
        before = len(narrative.split())
        if cid in EXCLUDE:
            report.append(f"| {cid} | {before} | excluded | {EXCLUDE[cid]} |")
            continue
        text, notes, actions = clean(cid, narrative, note)
        (OUT / f"{cid}.txt").write_text(text.strip() + "\n", encoding="utf-8")
        (OUT / "teaching_notes" / f"{cid}.txt").write_text(notes.strip() + "\n", encoding="utf-8")
        kept += 1
        report.append(f"| {cid} | {before} | {len(text.split())} | {'; '.join(actions)} |")
    report += ["", "## Framing sentences removed (check that none is a fact of the case)", ""]
    for cid, sents in sorted(META_LOG.items()):
        report.append(f"**{cid}**")
        report += [f"- {x[:300]}" for x in sents]
        report.append("")
    report += ["## Research-framing sentences removed", ""]
    for cid, sents in sorted(LIT_LOG.items()):
        report.append(f"**{cid}** ({len(sents)} sentences)")
        report += [f"- {x[:220]}" for x in sents]
        report.append("")
    report += ["", f"{kept} cases written to cases_clean/, {len(EXCLUDE)} excluded.",
               "", "Run the study on cases_clean (for example `--cases cases_clean`), and draft profiles from "
               "cases_clean/teaching_notes."]
    (OUT / "CLEANING_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
