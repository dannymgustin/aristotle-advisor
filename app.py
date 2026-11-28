"""Streamlit demo app for the Aristotle advisor.

Start it from this folder with:

    streamlit run app.py

It runs on your own computer and opens in your browser. By default it uses
the demo (mock) model, which costs nothing and shows placeholder text. To
use a real model, set ANTHROPIC_API_KEY in the terminal BEFORE starting the
app; the app never asks for the key on screen and never stores it.

The batch runner (run_batch.py) is the tool for the validation study. This
app is for demonstrations: one scenario at a time, each dimension shown
with its sources, and a form for the human decision record.
"""
from __future__ import annotations

import json
import os
from datetime import date

import streamlit as st

from advisor.factory import build_advisor
from advisor.llm_client import AnthropicLLMClient, MockLLMClient
from advisor.memorandum import (
    DIMENSION_ELEMENT_ORDER,
    DIMENSION_TO_ELEMENT_TITLE,
    HumanDecisionRecord,
)
from dimensions.base import citation_line
from knowledge_base.loader import load_all
from knowledge_base.traditions import ALL_TRADITIONS, SECULAR_ONLY, TRADITION_LABELS
from run_demo import DEFAULT_SCENARIO

STATUS_LABELS = {
    "fetched_from_primary_source": "quotation taken from a primary-source edition",
    "paraphrase_checked_against_source": "summary checked against the full paper",
    "paraphrase_with_citation": "summary; citation checked, content not yet checked against the full text",
    "unverified_placeholder": "not verified",
    "human_verified": "verified by a person",
}
DEMO_MODE = "Demo mode (no AI model, placeholder text, free)"
LIVE_MODE = "Live AI model (uses your API key, costs money)"


def source_lines(entries):
    """Markdown bullet lines describing knowledge-base entries."""
    lines = []
    for e in entries:
        line = f"- **{citation_line(e)}**"
        if e.translator_or_edition:
            line += f" ({e.translator_or_edition})"
        line += f". Status: {STATUS_LABELS.get(e.verification_status.value, e.verification_status.value)}."
        if e.source_url:
            line += f" [Link]({e.source_url})"
        line += f"  \n  id: `{e.id}`"
        lines.append(line)
    return "\n".join(lines)


def show_dimension(title, output):
    with st.expander(title, expanded=False):
        if output is None:
            st.info("This dimension was not run.")
            return
        st.text(output.analysis)
        cited_ids = {c.id for c in output.citations}
        uncited = [r for r in output.retrieved if r.id not in cited_ids]
        st.markdown("**Sources cited in this analysis**")
        st.markdown(source_lines(output.citations) or "None.")
        if uncited:
            st.markdown("**Offered to the model but not cited**")
            st.markdown(source_lines(uncited))
        if output.flags:
            st.warning("Flags: " + "; ".join(output.flags))
        if output.confidence_note:
            st.caption("Limits of this section: " + output.confidence_note)


st.set_page_config(page_title="Aristotle Advisor", layout="wide")
st.title("The Aristotle Project: Professional Judgment Advisor")
st.caption("The advisor illuminates. The accountable person decides.")

# ---------------- sidebar: settings ----------------
has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
with st.sidebar:
    st.header("Settings")
    mode = st.radio("Model", [DEMO_MODE, LIVE_MODE], index=0)
    if mode == LIVE_MODE and not has_key:
        st.error(
            "No API key found. Close the app, run "
            "export ANTHROPIC_API_KEY=\"your-key\" in the terminal, then start the app again."
        )
    if mode == LIVE_MODE and has_key:
        st.caption("One run makes 13 model calls and takes a few minutes.")

    st.subheader("Sources")
    secular = st.checkbox("Secular sources only", value=False)
    if secular:
        chosen = set(SECULAR_ONLY)
        st.caption(
            "Uses only the secular packs: behavioral science, AI research, "
            "Kantian and utilitarian ethics, Popper, the NIST AI framework, "
            "Franklin and Adam Smith. What counts as secular is an open "
            "question for the sponsor (see knowledge_base/traditions.py)."
        )
    else:
        picked = st.multiselect(
            "Traditions to draw on",
            options=sorted(ALL_TRADITIONS),
            default=sorted(ALL_TRADITIONS),
            format_func=lambda t: TRADITION_LABELS[t],
        )
        chosen = set(picked)

    entries = load_all()
    st.subheader("Knowledge base")
    st.caption(f"{len(entries)} source entries. " + ", ".join(
        f"{TRADITION_LABELS[t].split(' (')[0]}: {sum(1 for e in entries if e.tradition == t)}"
        for t in sorted(ALL_TRADITIONS)
    ))

# ---------------- main: scenario and run ----------------
scenario = st.text_area(
    "Describe the decision",
    value=st.session_state.get("scenario", DEFAULT_SCENARIO),
    height=160,
)
prior_view = st.text_area(
    "Optional, before you see the advice: what would you decide now, and why?",
    value=st.session_state.get("prior_view", ""),
    height=80,
    help=("Writing your own view first makes it easier to notice when the advice changes your mind, "
          "and harder to simply adopt it (Bucinca et al., 2021). It is saved with the memorandum."),
)
run_clicked = st.button("Run the advisor", type="primary")

if run_clicked:
    if not scenario.strip():
        st.error("Enter a decision scenario first.")
    elif not chosen:
        st.error("Choose at least one tradition, or tick secular sources only.")
    elif mode == LIVE_MODE and not has_key:
        st.error("Live mode needs an API key. See the note in the sidebar.")
    else:
        llm = AnthropicLLMClient() if mode == LIVE_MODE else MockLLMClient()
        allowed = None if chosen == set(ALL_TRADITIONS) else chosen
        builder = build_advisor(llm, allowed_traditions=allowed)
        bar = st.progress(0.0)
        status = st.empty()
        step = {"n": 0}

        def on_step(label):
            step["n"] += 1
            status.write(f"Step {step['n']} of {builder.total_steps}: {label}")
            bar.progress(min(1.0, (step["n"] - 1) / builder.total_steps))

        try:
            memo = builder.build(scenario, on_step=on_step)
        except Exception as exc:  # show the problem instead of a blank page
            bar.empty()
            status.empty()
            st.error(f"The run failed: {type(exc).__name__}: {exc}")
        else:
            bar.progress(1.0)
            status.empty()
            if prior_view.strip():
                memo.record_prior_view(prior_view.strip())
            st.session_state["prior_view"] = prior_view
            st.session_state["memo"] = memo
            st.session_state["usage"] = llm.usage()
            st.session_state["scenario"] = scenario
            st.session_state["is_demo"] = mode == DEMO_MODE

# ---------------- results ----------------
memo = st.session_state.get("memo")
if memo is not None:
    usage = st.session_state.get("usage", {})
    if st.session_state.get("is_demo"):
        st.warning(
            "Demo mode: the text below is placeholder output that shows the "
            "structure only. It is not analysis of your scenario."
        )
    if usage.get("truncated_calls"):
        st.error(
            f"{usage['truncated_calls']} section(s) were cut off at the output limit. "
            "Look for the [OUTPUT TRUNCATED] notice and rerun with a higher limit."
        )
    cost = usage.get("estimated_cost_usd")
    st.caption(
        f"Model: {usage.get('model', 'unknown')}. Calls: {usage.get('calls', 0)}. "
        f"Tokens in/out: {usage.get('input_tokens', 0)}/{usage.get('output_tokens', 0)}. "
        f"Estimated cost: {'unknown' if cost is None else f'${cost:.2f}'}."
    )

    tab_advice, tab_dims, tab_decision, tab_reflect, tab_full = st.tabs(
        ["Advice", "The eight dimensions", "Your decision", "Reflection", "Full memorandum"]
    )

    with tab_advice:
        gw = memo.gateway_result
        meta = gw.gate4.metadata if gw is not None else {}
        n_flags = sum(len(v) for f in memo.integrity.values() for v in f.values())
        c1, c2, c3 = st.columns(3)
        c1.metric("Stated confidence", meta.get("confidence", "not stated"))
        c2.metric("Dissent changed the lean", meta.get("dissent_changed_lean", "not stated"))
        c3.metric("Integrity flags", n_flags)
        if memo.prior_view:
            with st.expander("Your view before the advice"):
                st.text(memo.prior_view)
        st.subheader("Advisory lean (advice, not a decision)")
        st.text(memo.section("Advisory Lean").body)
        st.subheader("Strongest dissenting case")
        st.text(memo.section("Strongest Dissenting Case").body)
        if gw is not None and gw.gate3.challenged_claims:
            st.markdown("**Claims the dissenting case tests**")
            st.table([{"Claim": c["claim"], "Wrong if": c["wrong_if"], "Would settle it": c["would_settle_it"]}
                      for c in gw.gate3.challenged_claims])
        st.subheader("Tensions and tradeoffs")
        st.text(memo.section("Tensions and Tradeoffs").body)
        st.subheader("Questions before acting")
        st.text(memo.section("Questions Before Acting").body)
        with st.expander("How the decision was framed at the start"):
            st.text(memo.section("Decision Framing").body)
        with st.expander(f"Integrity checks ({n_flags} flag(s))"):
            st.write("Automatic checks, no model call: quotations not found in the case or the sources each "
                     "step was given, figures not found in the case, citations never offered, and instructing "
                     "rather than advising. A flag is a prompt to check, not proof of an error.")
            if memo.integrity:
                st.json(memo.integrity)
            else:
                st.success("No flags.")

    with tab_dims:
        st.write(
            "Each dimension is analyzed separately and lists the sources it "
            "used. A listed source shows what the model referenced; it does "
            "not prove the model represented that source accurately."
        )
        for name in DIMENSION_ELEMENT_ORDER:
            show_dimension(DIMENSION_TO_ELEMENT_TITLE[name], memo.dimension_outputs.get(name))

    with tab_decision:
        st.write(
            "This record is yours. The advisor does not write it, and you "
            "remain accountable for the decision."
        )
        with st.form("human_decision"):
            decision = st.text_area("Decision actually made")
            decision_maker = st.text_input("Decision-maker (name and role)")
            decided_on = st.date_input("Date decided", value=date.today())
            rationale = st.text_area("Rationale, including any departure from the advisory lean")
            saved = st.form_submit_button("Save to the memorandum")
        if saved:
            if not decision.strip() or not decision_maker.strip():
                st.error("Enter the decision and who made it.")
            else:
                memo.record_human_decision(HumanDecisionRecord(
                    decision=decision.strip(),
                    decision_maker=decision_maker.strip(),
                    date_decided=decided_on.isoformat(),
                    rationale=rationale.strip() or "(none given)",
                ))
                st.success("Saved. It now appears in the full memorandum and the downloads.")
        if memo.human_decision is not None:
            st.text(memo.section("Human Decision Record").body)

    with tab_reflect:
        st.write(
            "The plan below is prepared before the decision. The record at "
            "the end is for you to complete once the outcome is known."
        )
        st.text(memo.section("Reflection Record").body)
        reflection = memo.dimension_outputs.get("reflection_learning")
        if reflection is not None and reflection.retrieved:
            with st.expander("Sources offered for the reflection plan"):
                st.markdown(source_lines(reflection.retrieved))

    with tab_full:
        text = memo.to_text()
        st.download_button("Download as text", data=text, file_name="aristotle_memorandum.txt")
        st.download_button(
            "Download as JSON (includes which sources each dimension cited)",
            data=json.dumps(dict(memo.to_dict(), usage=usage), indent=2),
            file_name="aristotle_memorandum.json",
        )
        st.text(text)
