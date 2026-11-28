"""Compact checklist for the researcher's profile spot-check (sample fixed in docs/PREREGISTRATION.md).

    python -m study.make_spotcheck
"""
import difflib
import re
from pathlib import Path

import yaml

SAMPLE = ["203297", "213389", "223564", "253968", "264098", "264131"]   # seed 2026, fixed in advance


def flat(s):
    return re.sub(r"\s+", " ", s or "").strip()


def ctx(q, t, w=220):
    q, t = flat(q), flat(t)
    i = t.find(q)
    if i < 0:
        m = difflib.SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
        i = m.a
    return f"...{t[max(0, i - w):i]} **[{t[i:i + len(q)]}]** {t[i + len(q):i + len(q) + w]}..."


def main():
    out = ["# Profile spot-check (researcher)", "",
           "About 45 to 60 minutes. This is your check, not Claude's: please judge each line yourself.", "",
           "For each line, tick **OK** if all of these hold, otherwise tick **Fix** and write one line saying what is wrong:", "",
           "- **Supported:** the highlighted teaching-note text says what the statement says (no more, no less).",
           "- **Decision:** it is something an advisor should raise for this decision, not a point about what students "
           "learn, and it does not depend on events after the case text ends.",
           "- **Tags:** the dimension fits; core means the note treats it as central; explicit means the note states it "
           "rather than implies it.", "",
           "If the context is not enough to judge, open `cases_clean/teaching_notes/<id>.txt`. When done, copy the totals "
           "into the table in `study/PROFILE_REVIEW.md` and tell Claude about any Fix.", "",
           "Dimensions: evidence, bias_audit, ai_analytics_audit, stakeholders, alternatives, moral_wisdom_counsel, "
           "virtues_character, reflection_learning.", ""]
    totals = []
    for cid in SAMPLE:
        p = yaml.safe_load(open(f"study/profiles/{cid}.yaml", encoding="utf-8"))
        note = open(f"cases_clean/teaching_notes/{cid}.txt", encoding="utf-8").read()
        case = flat(open(f"cases_clean/{cid}.txt", encoding="utf-8").read())
        out += ["---", "", f"## Case {cid}", "",
                f"**Where the case text ends (the advisor sees nothing after this):** ...{case[-350:]}", "",
                f"**Expert position:** {p.get('expert_disposition') or '(none)'}", "",
                f"Note says: {ctx(p.get('disposition_quote', ''), note, 150)}", "", "- [ ] OK  - [ ] Fix: ", ""]
        for i in p["issues"]:
            out += [f"### {i['id']}  ({i['dimension']}, {i['salience']}, {'explicit' if i['explicit'] else 'implicit'})", "",
                    i["statement"], "", f"Note says: {ctx(i['evidence_quote'], note)}", "", "- [ ] OK  - [ ] Fix: ", ""]
        totals.append((cid, len(p["issues"]) + 1))
    out += ["---", "", "## Totals", "", "| Case | Lines | OK | Fix |", "|---|---|---|---|"]
    out += [f"| {c} | {n} | | |" for c, n in totals]
    Path("study/SPOTCHECK_CHECKLIST.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{sum(n for _, n in totals)} lines written to study/SPOTCHECK_CHECKLIST.md")


if __name__ == "__main__":
    main()
