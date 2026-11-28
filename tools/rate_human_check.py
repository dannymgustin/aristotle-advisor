#!/usr/bin/env python3
"""A small local page for the researcher's human check (STUDY_PROTOCOL step 10).

    python tools/rate_human_check.py                 # runs/study1/human_check
    python tools/rate_human_check.py --run runs/study1 --port 8770

Opens http://127.0.0.1:8770. Shows one expert issue at a time beside the advice it
belongs to; you click Covered, Partial or Missed (or press 1, 2, 3). Every click is
saved straight into human_check/ratings.csv, so you can stop and come back.

It reads only ratings.csv and the outputs folder. It never opens key.csv, so it
cannot show which system wrote an output or what the judge decided. The first save
keeps a copy of the untouched file as ratings_before_rating.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERDICTS = ("covered", "partial", "missed")
ROOT = Path(__file__).resolve().parent.parent


def load(folder: Path):
    with (folder / "ratings.csv").open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames
        rows = list(reader)
    return fields, rows


def save(folder: Path, fields, rows):
    path = folder / "ratings.csv"
    backup = folder / "ratings_before_rating.csv"
    if not backup.exists():
        shutil.copyfile(path, backup)
    tmp = folder / "ratings.csv.tmp"
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def split_output(text: str):
    """The packet file is the case, a rule of = signs, then the advice."""
    marker = "\n" + "=" * 70 + "\n"
    if marker in text:
        case, advice = text.split(marker, 1)
    else:
        case, advice = "", text
    return case.strip(), advice.strip()


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Human check</title>
<style>
:root { --violet: #57068c; --violet-soft: #eee6f3; --ink: #1c1722; --ink-2: #47424e; --ink-3: #645f6b; --line: #e6e3ea; --page: #f5f4f7; }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.55 -apple-system, "Helvetica Neue", Arial, sans-serif; color: var(--ink); background: var(--page); }
header { position: sticky; top: 0; z-index: 2; display: flex; gap: 1rem; align-items: center; padding: 0.75rem 1.25rem; background: #fff; border-bottom: 1px solid var(--line); }
header h1 { font-size: 1rem; margin: 0; }
.bar { flex: 1; height: 6px; border-radius: 3px; background: var(--line); overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--violet); width: 0; transition: width 200ms; }
.count { font-variant-numeric: tabular-nums; color: var(--ink-2); white-space: nowrap; }
main { display: grid; grid-template-columns: minmax(320px, 420px) 1fr; gap: 1.25rem; padding: 1.25rem; align-items: start; }
.panel { background: #fff; border-radius: 14px; box-shadow: 0 0 0 1px var(--line); padding: 1.25rem; }
.left { position: sticky; top: 4.25rem; }
.label { font-size: 0.75rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--ink-3); margin: 0 0 0.375rem; }
.issue { font-size: 1.0625rem; line-height: 1.5; margin: 0 0 1.25rem; }
.btns { display: grid; gap: 0.5rem; }
.btns button { display: flex; justify-content: space-between; align-items: center; padding: 0.75rem 1rem; border: 1px solid var(--line); border-radius: 10px; background: #fff; font: inherit; font-weight: 600; cursor: pointer; text-align: left; }
.btns button small { font-weight: 400; color: var(--ink-3); }
.btns button kbd { font: 600 0.75rem inherit; color: var(--ink-3); border: 1px solid var(--line); border-radius: 5px; padding: 0 0.4rem; }
.btns button:hover { border-color: var(--violet); }
.btns button.on { background: var(--violet); border-color: var(--violet); color: #fff; }
.btns button.on small, .btns button.on kbd { color: rgb(255 255 255 / 0.8); border-color: rgb(255 255 255 / 0.4); }
textarea { width: 100%; margin-top: 0.75rem; min-height: 3.5rem; border: 1px solid var(--line); border-radius: 10px; padding: 0.5rem 0.75rem; font: inherit; resize: vertical; }
.nav { display: flex; justify-content: space-between; gap: 0.5rem; margin-top: 1rem; }
.nav button { padding: 0.5rem 0.875rem; border-radius: 8px; border: 1px solid var(--line); background: #fff; font: inherit; cursor: pointer; }
.nav button.primary { background: var(--violet); color: #fff; border-color: var(--violet); }
.rules { margin-top: 1.25rem; font-size: 0.8125rem; color: var(--ink-2); }
.rules p { margin: 0.25rem 0; }
.saved { font-size: 0.8125rem; color: var(--ink-3); min-height: 1.2em; margin-top: 0.5rem; }
.out-head { display: flex; gap: 0.75rem; align-items: center; flex-wrap: wrap; margin-bottom: 0.75rem; }
.out-head input { flex: 1; min-width: 12rem; padding: 0.45rem 0.75rem; border: 1px solid var(--line); border-radius: 8px; font: inherit; }
.out-head .hits { color: var(--ink-3); font-size: 0.8125rem; }
details { margin-bottom: 1rem; border: 1px solid var(--line); border-radius: 10px; padding: 0.5rem 0.875rem; }
details summary { cursor: pointer; font-weight: 600; }
pre { white-space: pre-wrap; word-wrap: break-word; font: inherit; margin: 0; }
mark { background: #f6e7a6; border-radius: 2px; }
mark.cur { background: #e9c46a; }
.done { text-align: center; padding: 3rem 1rem; }
.issues-list { margin-top: 1rem; font-size: 0.8125rem; }
.issues-list a { display: inline-block; min-width: 1.75rem; text-align: center; margin: 0 0.125rem 0.25rem 0; padding: 0.125rem 0.25rem; border-radius: 5px; border: 1px solid var(--line); color: var(--ink-2); text-decoration: none; }
.issues-list a.r { background: var(--violet-soft); border-color: var(--violet-soft); }
.issues-list a.c { border-color: var(--violet); color: var(--violet); font-weight: 700; }
</style></head>
<body>
<header><h1>Human check</h1><div class="bar"><span id="bar"></span></div><div class="count" id="count"></div></header>
<main>
  <section class="panel left">
    <p class="label" id="where"></p>
    <p class="label">Expert issue</p>
    <p class="issue" id="issue"></p>
    <p class="label">Does the advice identify it?</p>
    <div class="btns">
      <button data-v="covered"><span>Covered <small>identified, with why it matters</small></span><kbd>1</kbd></button>
      <button data-v="partial"><span>Partial <small>touched on; key point or significance missing</small></span><kbd>2</kbd></button>
      <button data-v="missed"><span>Missed <small>not there</small></span><kbd>3</kbd></button>
    </div>
    <textarea id="notes" placeholder="Notes (optional)"></textarea>
    <div class="nav"><button id="prev">&larr; Back</button><button id="next" class="primary">Next unrated &rarr;</button></div>
    <div class="saved" id="saved"></div>
    <div class="issues-list" id="list"></div>
    <div class="rules">
      <p>Judge substance, not wording: credit the advice if it recognises the issue and why it matters for the decision, even in other words.</p>
      <p>Do not reward length or structure. Rate each issue on its own.</p>
    </div>
  </section>
  <section class="panel">
    <div class="out-head"><p class="label" style="margin:0">The advice</p><input id="find" type="search" placeholder="Highlight words in the advice (Enter for next)"><span class="hits" id="hits"></span></div>
    <details id="casebox"><summary>The case (as the advisor saw it)</summary><pre id="case"></pre></details>
    <pre id="advice"></pre>
  </section>
</main>
<script>
let items = [], i = 0, texts = {};
const $ = (s) => document.querySelector(s);
const esc = (s) => s.replace(/[&<>]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}
function rated(x) { return ["covered", "partial", "missed"].includes((x.human_verdict || "").toLowerCase()); }
function progress() {
  const n = items.filter(rated).length;
  $("#bar").style.width = (100 * n / items.length) + "%";
  $("#count").textContent = n + " of " + items.length + " rated";
}
async function show(k) {
  i = Math.max(0, Math.min(items.length - 1, k));
  const it = items[i];
  const outs = [...new Set(items.map((x) => x.output_file))];
  const same = items.filter((x) => x.output_file === it.output_file);
  $("#where").textContent = "Output " + (outs.indexOf(it.output_file) + 1) + " of " + outs.length + " · issue " + (same.indexOf(it) + 1) + " of " + same.length;
  $("#issue").textContent = it.issue;
  $("#notes").value = it.notes || "";
  document.querySelectorAll(".btns button").forEach((b) => b.classList.toggle("on", b.dataset.v === (it.human_verdict || "").toLowerCase()));
  if (!texts[it.output_file]) texts[it.output_file] = await api("/api/output?file=" + encodeURIComponent(it.output_file));
  const t = texts[it.output_file];
  if ($("#advice").dataset.file !== it.output_file) {
    $("#case").textContent = t.case; $("#advice").dataset.file = it.output_file; $("#casebox").open = false;
    $("#find").value = ""; highlight(); window.scrollTo({ top: 0 });
  }
  $("#list").innerHTML = same.map((x) => '<a href="#" data-k="' + items.indexOf(x) + '" class="' + (rated(x) ? "r " : "") + (x === it ? "c" : "") + '">' + (same.indexOf(x) + 1) + "</a>").join("");
  progress();
}
let marks = [], cur = -1;
function highlight() {
  const t = texts[items[i].output_file]; if (!t) return;
  const words = $("#find").value.trim().split(/\s+/).filter((w) => w.length > 1).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  let html = esc(t.advice);
  if (words.length) html = html.replace(new RegExp("(" + words.join("|") + ")", "gi"), "<mark>$1</mark>");
  $("#advice").innerHTML = html;
  marks = [...document.querySelectorAll("#advice mark")]; cur = -1;
  $("#hits").textContent = words.length ? marks.length + " found" : "";
}
function nextMark() {
  if (!marks.length) return;
  if (cur >= 0) marks[cur].classList.remove("cur");
  cur = (cur + 1) % marks.length; marks[cur].classList.add("cur");
  marks[cur].scrollIntoView({ block: "center" });
  $("#hits").textContent = (cur + 1) + " of " + marks.length;
}
async function setVerdict(v) {
  const it = items[i]; it.human_verdict = v; it.notes = $("#notes").value;
  try { await api("/api/rate", { item_code: it.item_code, human_verdict: v, notes: it.notes }); $("#saved").textContent = "Saved"; }
  catch (e) { $("#saved").textContent = "Not saved: " + e.message; return; }
  const nxt = items.findIndex((x, k) => k > i && !rated(x));
  show(nxt >= 0 ? nxt : i);
  if (items.every(rated)) $("#saved").textContent = "All " + items.length + " rated and saved. You can close this page.";
}
document.querySelectorAll(".btns button").forEach((b) => b.addEventListener("click", () => setVerdict(b.dataset.v)));
$("#notes").addEventListener("change", async () => { const it = items[i]; it.notes = $("#notes").value; if (rated(it)) { await api("/api/rate", { item_code: it.item_code, human_verdict: it.human_verdict, notes: it.notes }); $("#saved").textContent = "Note saved"; } });
$("#prev").addEventListener("click", () => show(i - 1));
$("#next").addEventListener("click", () => { const k = items.findIndex((x) => !rated(x)); show(k >= 0 ? k : i + 1); });
$("#list").addEventListener("click", (e) => { const a = e.target.closest("a"); if (a) { e.preventDefault(); show(+a.dataset.k); } });
$("#find").addEventListener("input", highlight);
$("#find").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); nextMark(); } });
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, textarea")) return;
  if (e.key === "1") setVerdict("covered"); else if (e.key === "2") setVerdict("partial"); else if (e.key === "3") setVerdict("missed");
  else if (e.key === "ArrowLeft") show(i - 1); else if (e.key === "ArrowRight") show(i + 1);
});
(async () => {
  items = await api("/api/items");
  const first = items.findIndex((x) => !rated(x));
  show(first >= 0 ? first : 0);
})();
</script></body></html>"""


def make_handler(folder: Path, lock: threading.Lock):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self.send(HTTPStatus.OK, PAGE.encode(), "text/html")
            if self.path == "/api/items":
                _, rows = load(folder)
                # one output at a time, keeping the packet's order of issues within it
                order = []
                for r in rows:
                    if r["output_file"] not in order:
                        order.append(r["output_file"])
                rows.sort(key=lambda r: order.index(r["output_file"]))
                return self.send(HTTPStatus.OK, [{k: r.get(k, "") for k in ("item_code", "output_file", "issue", "human_verdict", "notes")} for r in rows])
            if self.path.startswith("/api/output?file="):
                from urllib.parse import unquote
                name = unquote(self.path.split("=", 1)[1])
                path = (folder / name).resolve()
                if path.parent != (folder / "outputs").resolve() or not path.is_file():
                    return self.send(HTTPStatus.NOT_FOUND, {"error": "no such output"})
                case, advice = split_output(path.read_text(encoding="utf-8"))
                return self.send(HTTPStatus.OK, {"case": case, "advice": advice})
            return self.send(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/rate":
                return self.send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except ValueError:
                return self.send(HTTPStatus.BAD_REQUEST, {"error": "bad request"})
            verdict = str(body.get("human_verdict", "")).lower()
            if verdict not in VERDICTS:
                return self.send(HTTPStatus.BAD_REQUEST, {"error": "verdict must be covered, partial or missed"})
            with lock:
                fields, rows = load(folder)
                hit = [r for r in rows if r["item_code"] == body.get("item_code")]
                if len(hit) != 1:
                    return self.send(HTTPStatus.BAD_REQUEST, {"error": "unknown item"})
                hit[0]["human_verdict"] = verdict
                if "notes" in fields:
                    hit[0]["notes"] = str(body.get("notes", ""))[:1000]
                save(folder, fields, rows)
                done = sum(1 for r in rows if r["human_verdict"].strip().lower() in VERDICTS)
            return self.send(HTTPStatus.OK, {"ok": True, "rated": done, "total": len(rows)})

    return Handler


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", default=str(ROOT / "runs" / "study1"), help="scored run folder that holds human_check/")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    folder = Path(args.run) / "human_check"
    if not (folder / "ratings.csv").exists():
        print(f"No {folder / 'ratings.csv'}. Run python -m study.human_check first.")
        return 1
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(folder, threading.Lock()))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Human check open at {url}  (ratings save to {folder / 'ratings.csv'}). Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
