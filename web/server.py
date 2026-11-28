"""Local web app for the Aristotle advisor (replaces the Streamlit demo).

Start it from the aristotle_advisor folder:

    python -m web.server            # opens http://127.0.0.1:8765 in your browser
    python -m web.server --port 9000 --no-browser

It uses only the Python standard library plus the advisor's own code, runs on
your computer, and listens on 127.0.0.1 only. Demo mode (placeholder text) is
free. Live mode needs ANTHROPIC_API_KEY set in the terminal BEFORE starting;
the page never asks for the key and never receives it.

The study does not use this app (it uses run_batch.py), so nothing here
changes the frozen prompts or the results.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
import uuid
import webbrowser
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

STATIC = Path(__file__).parent / "static"
EXAMPLES = Path(__file__).parent / "examples"
MAX_BODY = 2_000_000

STATUS_LABELS = {
    "fetched_from_primary_source": "Quotation from a primary-source edition",
    "paraphrase_checked_against_source": "Summary checked against the full text",
    "paraphrase_with_citation": "Summary; citation checked, content not yet checked",
    "unverified_placeholder": "Not verified",
    "human_verified": "Verified by a person",
}
CONTENT_LABELS = {
    "quotation": "Quotation",
    "paraphrase": "Paraphrase",
    "interpretation": "Interpretation",
    "system_inference": "System inference",
}
# Section number -> where its sources live in the saved memorandum.
SECTION_SOURCE_KEYS = {
    1: ("gateway", "gate1_first_kind_recognition"),
    2: ("dimensions", "evidence"),
    3: ("dimensions", "alternatives"),
    4: ("dimensions", "stakeholders"),
    5: ("dimensions", "virtues_character"),
    6: ("dimensions", "moral_wisdom_counsel"),
    7: ("dimensions", "bias_audit"),
    8: ("dimensions", "ai_analytics_audit"),
    9: ("gateway", "gate2_second_kind_grounding"),
    10: ("gateway", "gate4_third_kind_judgment"),
    11: ("gateway", "gate3_popperian_challenge"),
    14: ("dimensions", "reflection_learning"),
}
SECTION_KEYS = {
    1: "framing", 2: "evidence", 3: "alternatives", 4: "stakeholders", 5: "virtues", 6: "moral",
    7: "bias", 8: "ai", 9: "tensions", 10: "lean", 11: "dissent", 12: "questions", 13: "decision",
    14: "reflection",
}
INTEGRITY_LABELS = {
    "unmatched_quotes": "Quotations not found in the case or the sources this step was given",
    "unmatched_figures": "Figures not found in the case (may be the advisor's own calculations)",
    "unknown_ids": "Citations to sources that were never offered",
    "directive_phrases": "Wording that instructs rather than advises",
}
WHERE_LABELS = {
    "evidence": "Evidence and Uncertainty", "alternatives": "Alternatives", "stakeholders": "Stakeholders",
    "virtues_character": "Virtues and Character", "moral_wisdom_counsel": "Moral and Wisdom Counsel",
    "bias_audit": "Bias Audit", "ai_analytics_audit": "AI and Analytics Audit",
    "reflection_learning": "Reflection Record", "gate1_first_kind_recognition": "Decision Framing",
    "gate2_second_kind_grounding": "Tensions and Tradeoffs", "gate3_popperian_challenge": "Strongest Dissenting Case",
    "gate4_third_kind_judgment": "Advisory Lean", "questions": "Questions Before Acting",
}
_LEAN_DISCLAIMER = re.compile(r"^The following is advice offered.*?decision-maker is\.\s*", re.S)
_SOURCE_LIST = re.compile(r"\n\s*\n(?:Sources cited in this (?:analysis|plan):|Offered to the model but not cited:).*",
                          re.S)
_REFLECTION_TEMPLATE = "[To be completed by the decision-maker after"


# ---------------------------------------------------------------- payload ---

def _sources_index():
    from dimensions.base import citation_line
    from knowledge_base.loader import load_all
    from knowledge_base.traditions import TRADITION_LABELS

    out = {}
    for e in load_all():
        out[e.id] = {
            "id": e.id,
            "citation": citation_line(e),
            "title": e.source_title,
            "tradition": TRADITION_LABELS.get(e.tradition, e.tradition),
            "kind": CONTENT_LABELS.get(e.content_type.value, e.content_type.value),
            "status": STATUS_LABELS.get(e.verification_status.value, e.verification_status.value),
            "status_code": e.verification_status.value,
            "edition": e.translator_or_edition,
            "url": e.source_url,
            "text": e.text,
        }
    return out


def _main_text(number: int, body: str) -> str:
    """The section's prose without the appended source lists or templates."""
    text = body
    if number == 10:
        text = _LEAN_DISCLAIMER.sub("", text)
    if number == 14:
        text = text.split(_REFLECTION_TEMPLATE, 1)[0]
        text = re.sub(r"^Reflection plan prepared in advance by the advisor[^\n]*\n+", "", text)
    if number == 12:
        text = text.split("\nIntegrity checks:", 1)[0]
    return _SOURCE_LIST.sub("", text).strip()


def _parse_lean(text: str) -> dict:
    """Split the Advisory Lean into its labelled parts (Lean, Confidence,
    What would change this lean, Effect of the dissenting case)."""
    labels = {
        "lean": r"Lean",
        "confidence": r"Confidence",
        "would_change": r"What would change (?:this|the) lean",
        "dissent_effect": r"Effect of the dissent(?:ing case)?",
        "reasoning": r"Reasoning",
    }
    marks = []
    for key, pat in labels.items():
        m = re.search(r"(?im)^\s*(?:\*\*)?" + pat + r"(?:\*\*)?\s*:\s*(?:\*\*)?", text)
        if m:
            marks.append((m.start(), m.end(), key))
    marks.sort()
    parts = {}
    for i, (start, end, key) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        parts[key] = text[end:stop].strip()
    if "would_change" in parts:
        items = [re.sub(r"^\s*(?:\d+[.)]|[-*])\s*", "", ln).strip()
                 for ln in re.split(r"\n(?=\s*(?:\d+[.)]|[-*])\s)", parts["would_change"])]
        parts["would_change_items"] = [x for x in items if x]
    return parts


def memo_payload(memo: dict, *, usage: dict | None = None, is_demo: bool = False, origin: str = "run") -> dict:
    """Everything the page needs to show one memorandum, from Memorandum.to_dict()
    (a fresh run or a saved JSON file)."""
    sources = _sources_index()
    used = set()
    sections = []
    for s in memo.get("sections", []):
        number = s["number"]
        where = SECTION_SOURCE_KEYS.get(number)
        info = (memo.get(where[0]) or {}).get(where[1]) if where else None
        cited = list((info or {}).get("cited_source_ids", []))
        offered = [i for i in (info or {}).get("offered_source_ids", []) if i not in cited]
        used.update(cited, offered)
        used.update(re.findall(r"\[([a-z][a-z0-9]*(?:-[a-z0-9]+){2,})\]", s["body"]))
        sections.append({
            "number": number,
            "key": SECTION_KEYS.get(number, f"s{number}"),
            "title": re.sub(r"\s*\(advice, not a decision\)", "", s["title"]),
            "text": _main_text(number, s["body"]),
            "body": s["body"],
            "cited": cited,
            "offered": offered,
            "flags": list((info or {}).get("flags", [])),
            "limits": (info or {}).get("confidence_note"),
        })
    gateway = memo.get("gateway") or {}
    gate4 = gateway.get("gate4_third_kind_judgment") or {}
    lean_section = next((s for s in sections if s["number"] == 10), None)
    lean = _parse_lean(lean_section["text"]) if lean_section else {}
    lean["metadata"] = gate4.get("metadata", {})
    integrity = []
    for where, flags in (memo.get("integrity") or {}).items():
        for kind, values in flags.items():
            if values:
                integrity.append({"where": WHERE_LABELS.get(where, where.replace("_", " ").capitalize()),
                                  "kind": INTEGRITY_LABELS.get(kind, kind), "values": values})
    return {
        "origin": origin,
        "is_demo": is_demo,
        "scenario": memo.get("scenario", ""),
        "generated_date": memo.get("generated_date"),
        "sections": sections,
        "lean": lean,
        "challenged_claims": (gateway.get("gate3_popperian_challenge") or {}).get("challenged_claims", []),
        "questions": (memo.get("questions_before_acting") or {}).get("questions", []),
        "integrity": integrity,
        "dimension_errors": memo.get("dimension_errors") or {},
        "prior_view": memo.get("prior_view"),
        "human_decision": memo.get("human_decision"),
        "usage": usage or memo.get("usage"),
        "sources": {i: sources[i] for i in used if i in sources},
        "raw": memo,
    }


def brief_payload(brief: dict, *, usage: dict | None = None, is_demo: bool = False, origin: str = "run") -> dict:
    """Everything the page needs to show one Aristotle Brief (advisor/brief.py), from Brief.to_dict()."""
    sources = _sources_index()
    used = list(dict.fromkeys(list(brief.get("sources_cited") or []) + list(brief.get("sources_offered") or [])))
    integrity = [{"where": "Brief", "kind": INTEGRITY_LABELS.get(k, k), "values": v}
                 for k, v in (brief.get("integrity") or {}).items() if v]
    return {
        "kind": "brief",
        "origin": origin,
        "is_demo": is_demo or bool(brief.get("is_placeholder")),
        "brief": brief,
        "integrity": integrity,
        "usage": usage or brief.get("usage"),
        "sources": {i: sources[i] for i in used if i in sources},
        "raw": brief,
    }


# ------------------------------------------------------------------- runs ---

class Run:
    def __init__(self, scenario: str, prior_view: str, live: bool, traditions, kind: str = "full"):
        self.id = uuid.uuid4().hex[:12]
        self.scenario, self.prior_view, self.live, self.traditions = scenario, prior_view, live, traditions
        self.kind = kind          # "full" (the 13-step memorandum) or "brief" (version 2, two calls)
        self.brief = None
        self.steps = []           # [{"label", "t"}]
        self.total = 13
        self.status = "running"
        self.error = None
        self.memo = None          # advisor.memorandum.Memorandum
        self.usage = None
        self.previews = {}        # step key -> what that step produced, shown while the run continues
        self.started = time.time()
        self.lock = threading.Lock()

    def snapshot(self) -> dict:
        with self.lock:
            out = {"id": self.id, "status": self.status, "steps": list(self.steps), "total": self.total,
                   "elapsed": round(time.time() - self.started, 1), "error": self.error, "live": self.live,
                   "previews": dict(self.previews), "kind": self.kind}
            if self.status == "done" and self.kind == "brief":
                out["brief"] = brief_payload(dict(self.brief.to_dict(), usage=self.usage), usage=self.usage,
                                             is_demo=not self.live)
            elif self.status == "done":
                out["memo"] = memo_payload(dict(self.memo.to_dict(), usage=self.usage), usage=self.usage,
                                           is_demo=not self.live)
            return out

    def start(self) -> None:
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        from advisor.factory import build_advisor
        from advisor.llm_client import AnthropicLLMClient, MockLLMClient
        from knowledge_base.traditions import ALL_TRADITIONS

        try:
            llm = AnthropicLLMClient() if self.live else MockLLMClient()
            chosen = set(self.traditions or ALL_TRADITIONS)
            allowed = None if chosen == set(ALL_TRADITIONS) else chosen

            def step(label):
                with self.lock:
                    self.steps.append({"label": label, "t": round(time.time() - self.started, 1)})

            if self.kind == "brief":
                from advisor.brief import build_brief_advisor
                advisor = build_brief_advisor(llm, allowed_traditions=allowed)
                with self.lock:
                    self.total = len(advisor.steps)
                brief = advisor.build(self.scenario, on_step=step)
                if self.prior_view:
                    brief.prior_view = self.prior_view
                with self.lock:
                    self.brief, self.usage, self.status = brief, llm.usage(), "done"
                return
            builder = build_advisor(llm, allowed_traditions=allowed)
            with self.lock:
                self.total = builder.total_steps
            self._watch(builder)

            def on_step(label):
                with self.lock:
                    self.steps.append({"label": label, "t": round(time.time() - self.started, 1)})

            memo = builder.build(self.scenario, on_step=on_step)
            if self.prior_view:
                memo.record_prior_view(self.prior_view)
            with self.lock:
                self.memo, self.usage, self.status = memo, llm.usage(), "done"
        except Exception as exc:  # shown on the page instead of a silent failure
            with self.lock:
                self.status, self.error = "error", f"{type(exc).__name__}: {exc}"[:500]


    def _watch(self, builder) -> None:
        """Keep each step's output as it finishes so the progress page can show it
        while the rest of the run continues. This only observes: every call is passed
        through unchanged, so the memorandum is exactly what it would be without it."""
        from advisor.memorandum import DIMENSION_LABELS

        def keep(key, value):
            with self.lock:
                self.previews[key] = value

        for name, dim in builder.dimensions.items():
            def analyze(scenario, *a, _orig=dim.analyze, _label=DIMENSION_LABELS.get(name, name), **k):
                out = _orig(scenario, *a, **k)
                if out is not None:
                    keep(_label, {"text": out.analysis})
                return out
            dim.analyze = analyze

        gw = builder.gateway
        for i, gate in enumerate((gw.gate1, gw.gate2, gw.gate3, gw.gate4), 1):
            def run(*a, _orig=gate.run, _i=i, **k):
                out = _orig(*a, **k)
                item = {"text": getattr(out, "content", "") or ""}
                if _i == 3:
                    item["claims"] = len(getattr(out, "challenged_claims", None) or [])
                if _i == 4:
                    item["lean"] = dict(_parse_lean(item["text"]), metadata=dict(getattr(out, "metadata", None) or {}))
                keep(f"gate{_i}", item)
                return out
            gate.run = run

        def questions(*a, _orig=builder.questions.run, **k):
            out = _orig(*a, **k)
            keep("questions", {"count": len(getattr(out, "questions", None) or [])})
            return out
        builder.questions.run = questions


RUNS: dict[str, Run] = {}


# --------------------------------------------------------------- handler ---

class Handler(BaseHTTPRequestHandler):
    server_version = "Aristotle/1.0"

    def log_message(self, fmt, *args):  # quiet console; errors still print
        if args and str(args[1] if len(args) > 1 else "").startswith(("4", "5")):
            super().log_message(fmt, *args)

    # helpers
    def _send(self, status, body: bytes, ctype: str, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=HTTPStatus.OK):
        self._send(status, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status, message):
        self._json({"error": message}, status)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("Request too large.")
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _same_origin(self) -> bool:
        """Refuse cross-site POSTs (another web page in the browser cannot drive
        live runs that spend money)."""
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        return origin is None or urlparse(origin).netloc == host

    # routes
    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._static("index.html")
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path == "/api/config":
            return self._json(config())
        if path == "/api/examples":
            return self._json([{"id": p.stem, "title": _example_title(p)} for p in sorted(EXAMPLES.glob("*.json"))])
        m = re.fullmatch(r"/api/examples/([\w-]+)", path)
        if m:
            f = EXAMPLES / f"{m.group(1)}.json"
            if not f.exists():
                return self._error(HTTPStatus.NOT_FOUND, "No such example.")
            return self._json(memo_payload(json.loads(f.read_text(encoding="utf-8")), origin="example"))
        m = re.fullmatch(r"/api/runs/(\w+)/(brief\.txt|brief\.json)", path)
        if m:
            run = RUNS.get(m.group(1))
            if run is None or run.kind != "brief" or run.status != "done":
                return self._error(HTTPStatus.NOT_FOUND, "No finished brief for that run.")
            if m.group(2) == "brief.txt":
                return self._send(HTTPStatus.OK, run.brief.to_text().encode("utf-8"), "text/plain; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="aristotle_brief.txt"'})
            data = json.dumps(dict(run.brief.to_dict(), usage=run.usage), indent=2).encode("utf-8")
            return self._send(HTTPStatus.OK, data, "application/json; charset=utf-8",
                              {"Content-Disposition": 'attachment; filename="aristotle_brief.json"'})
        m = re.fullmatch(r"/api/runs/(\w+)(?:/(memo\.txt|memo\.json))?", path)
        if m:
            run = RUNS.get(m.group(1))
            if run is None:
                return self._error(HTTPStatus.NOT_FOUND, "Run not found (the app may have been restarted).")
            if m.group(2) and run.status != "done":
                return self._error(HTTPStatus.CONFLICT, "The run has not finished.")
            if m.group(2) == "memo.txt":
                return self._send(HTTPStatus.OK, run.memo.to_text().encode("utf-8"), "text/plain; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="aristotle_memorandum.txt"'})
            if m.group(2) == "memo.json":
                data = json.dumps(dict(run.memo.to_dict(), usage=run.usage), indent=2).encode("utf-8")
                return self._send(HTTPStatus.OK, data, "application/json; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="aristotle_memorandum.json"'})
            return self._json(run.snapshot())
        return self._error(HTTPStatus.NOT_FOUND, "Not found.")

    def do_POST(self):
        if not self._same_origin():
            return self._error(HTTPStatus.FORBIDDEN, "Cross-origin request refused.")
        path = urlparse(self.path).path
        try:
            data = self._body()
        except (ValueError, json.JSONDecodeError) as exc:
            return self._error(HTTPStatus.BAD_REQUEST, f"Could not read the request: {exc}")
        if path == "/api/runs":
            return self._start_run(data)
        if path == "/api/view":
            if isinstance(data, dict) and data.get("kind") == "brief" and "issues" in data:
                return self._json(brief_payload(data, origin="file"))
            if not isinstance(data, dict) or "sections" not in data:
                return self._error(HTTPStatus.BAD_REQUEST, "That file is not a saved Aristotle memorandum (.json).")
            return self._json(memo_payload(data, origin="file"))
        m = re.fullmatch(r"/api/runs/(\w+)/decision", path)
        if m:
            return self._decision(m.group(1), data)
        return self._error(HTTPStatus.NOT_FOUND, "Not found.")

    def _start_run(self, data):
        from knowledge_base.traditions import ALL_TRADITIONS

        scenario = str(data.get("scenario") or "").strip()
        if len(scenario) < 40:
            return self._error(HTTPStatus.BAD_REQUEST, "Describe the decision in a few sentences first.")
        live = bool(data.get("live"))
        if live and not _has_key():
            return self._error(HTTPStatus.BAD_REQUEST,
                               "Live mode needs an API key. Quit the app, run export ANTHROPIC_API_KEY=... "
                               "in the terminal, and start it again.")
        traditions = data.get("traditions")
        if traditions is not None:
            traditions = [t for t in traditions if t in ALL_TRADITIONS]
            if not traditions:
                return self._error(HTTPStatus.BAD_REQUEST, "Choose at least one source tradition.")
        if live and any(r.status == "running" and r.live for r in RUNS.values()):
            return self._error(HTTPStatus.CONFLICT, "A live run is already in progress.")
        kind = "brief" if data.get("kind") == "brief" else "full"
        run = Run(scenario, str(data.get("prior_view") or "").strip(), live, traditions, kind)
        RUNS[run.id] = run
        run.start()
        return self._json({"id": run.id}, HTTPStatus.ACCEPTED)

    def _decision(self, run_id, data):
        from advisor.memorandum import HumanDecisionRecord

        run = RUNS.get(run_id)
        if run is None or run.status != "done":
            return self._error(HTTPStatus.NOT_FOUND, "Run not found or not finished.")
        decision = str(data.get("decision") or "").strip()
        maker = str(data.get("decision_maker") or "").strip()
        if not decision or not maker:
            return self._error(HTTPStatus.BAD_REQUEST, "Enter the decision and who made it.")
        if run.kind == "brief":
            with run.lock:
                run.brief.human_decision = {
                    "decision": decision, "decision_maker": maker,
                    "date_decided": str(data.get("date_decided") or date.today().isoformat()),
                    "rationale": str(data.get("rationale") or "").strip() or "(none given)"}
            return self._json(run.snapshot())
        with run.lock:
            run.memo.record_human_decision(HumanDecisionRecord(
                decision=decision, decision_maker=maker,
                date_decided=str(data.get("date_decided") or date.today().isoformat()),
                rationale=str(data.get("rationale") or "").strip() or "(none given)",
            ))
        return self._json(run.snapshot())

    def _static(self, name):
        f = (STATIC / name).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            return self._error(HTTPStatus.NOT_FOUND, "Not found.")
        text = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml",
                ".txt": "text/plain"}
        binary = {".woff": "font/woff", ".woff2": "font/woff2", ".png": "image/png"}
        if f.suffix in binary:
            return self._send(HTTPStatus.OK, f.read_bytes(), binary[f.suffix], {"Cache-Control": "max-age=86400"})
        ctype = text.get(f.suffix, "application/octet-stream")
        self._send(HTTPStatus.OK, f.read_bytes(), ctype + "; charset=utf-8")


def _has_key() -> bool:
    return bool("".join((os.environ.get("ANTHROPIC_API_KEY") or "").split()))


def _example_title(path: Path) -> str:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("example_title") or path.stem
    except (OSError, json.JSONDecodeError):
        return path.stem


def config() -> dict:
    from knowledge_base.loader import load_all
    from knowledge_base.traditions import ALL_TRADITIONS, SECULAR_ONLY, TRADITION_LABELS
    from run_demo import DEFAULT_SCENARIO

    entries = load_all()
    model = os.environ.get("ARISTOTLE_MODEL") or "claude-sonnet-5-5"
    return {
        "live_available": _has_key(),
        "model": model,
        "default_scenario": DEFAULT_SCENARIO,
        "kb_count": len(entries),
        "logo": next((f"/static/{n}" for n in ("nyu-logo.svg", "nyu-logo.png") if (STATIC / n).is_file()), None),
        "logo_mark": next((f"/static/{n}" for n in ("nyu-mark.svg", "nyu-mark.png") if (STATIC / n).is_file()), None),
        "traditions": [
            {"id": t, "label": TRADITION_LABELS.get(t, t), "secular": t in SECULAR_ONLY,
             "count": sum(1 for e in entries if e.tradition == t)}
            for t in sorted(ALL_TRADITIONS, key=lambda x: TRADITION_LABELS.get(x, x))
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the Aristotle advisor web app on this computer.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    httpd = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://127.0.0.1:{a.port}"
    print(f"Aristotle advisor running at {url}  (live mode {'available' if _has_key() else 'off: no API key set'})")
    print("Press Ctrl+C to stop.")
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
