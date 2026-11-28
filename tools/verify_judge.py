#!/usr/bin/env python3
"""Verify a sample of the judge's verdicts (deviation logged 2026-11-26).

    python tools/verify_judge.py              # opens http://127.0.0.1:8771
    python tools/verify_judge.py --summary    # results, once every item is answered

A faster check than rating from scratch. For a fixed random sample of the judge's
issue verdicts on runs/study1:
  - 30 issues the judge CREDITED (covered or partial; 10 per condition): you see the
    issue, the sentence the judge quoted as evidence, and the text around it, and say
    whether it really shows the issue;
  - 10 issues the judge said were MISSED (4 A, 4 B, 2 C): you search the advice and
    say whether the issue is really absent.

This is verification, not blind rating: you see the judge's verdict, which can pull
you toward agreeing. Report it as such. The condition is not shown. Answers save to
runs/study1/judge_verification/answers.csv on every click.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SEED = 20261127
CREDITED = {"A": 10, "B": 10, "C": 10}
MISSED = {"A": 4, "B": 4, "C": 2}
FIELDS = ["item", "case_id", "condition", "issue_id", "issue", "judge_verdict", "evidence", "answer", "notes"]
ANSWERS = {"credited": ("yes", "partly", "no"), "missed": ("absent", "partly", "present")}


def build_sample(run_dir: Path, profiles_dir: Path) -> list:
    from study.profiles import load_profiles
    profiles = load_profiles(profiles_dir)
    pools = {}
    for f in sorted((run_dir / "judgments").glob("*.json")):
        m = re.fullmatch(r"(.+)_([ABC])", f.stem)
        if not m:
            continue
        case_id, cond = m.groups()
        if case_id.split("__")[0] not in profiles:
            continue
        issues = {i.id: i.statement for i in profiles[case_id.split("__")[0]].issues}
        for v in json.loads(f.read_text(encoding="utf-8")).get("verdicts", []):
            kind = "credited" if v["verdict"] in ("covered", "partial") and v.get("evidence") else \
                   "missed" if v["verdict"] == "missed" else None
            if kind and v["issue_id"] in issues:
                pools.setdefault((kind, cond), []).append(
                    {"case_id": case_id, "condition": cond, "issue_id": v["issue_id"], "issue": issues[v["issue_id"]],
                     "judge_verdict": v["verdict"], "evidence": v.get("evidence", "")})
    rng = random.Random(SEED)
    sample = []
    for kind, quota in (("credited", CREDITED), ("missed", MISSED)):
        for cond, n in quota.items():
            pool = pools.get((kind, cond), [])
            sample += rng.sample(pool, min(n, len(pool)))
    rng.shuffle(sample)
    for n, s in enumerate(sample, 1):
        s.update(item=f"V{n:02d}", answer="", notes="")
    return sample


def read(path: Path) -> list:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def write(path: Path, rows: list) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def kind_of(row) -> str:
    return "missed" if row["judge_verdict"] == "missed" else "credited"


def summary(rows: list) -> str:
    score = {"yes": 1.0, "partly": 0.5, "no": 0.0, "absent": 1.0, "present": 0.0}
    lines = ["# Verification of the judge's verdicts", "",
             "A sample of the judge's verdicts on runs/study1, checked by the researcher, who saw each verdict "
             "(verification, not blind rating). Confirmed = 1, partly = 0.5, not confirmed = 0.", ""]
    for kind, label in (("credited", "Issues the judge credited (covered or partial)"),
                        ("missed", "Issues the judge said were missed")):
        sub = [r for r in rows if kind_of(r) == kind and r["answer"]]
        lines.append(f"## {label}")
        if not sub:
            lines += ["No answers yet.", ""]
            continue
        conf = sum(score[r["answer"]] for r in sub) / len(sub)
        lines.append(f"{len(sub)} checked; confirmed {conf:.0%}.")
        for cond in "ABC":
            c = [r for r in sub if r["condition"] == cond]
            if c:
                lines.append(f"- Condition {cond}: {len(c)} checked, confirmed {sum(score[r['answer']] for r in c) / len(c):.0%}")
        wrong = [r for r in sub if r["answer"] in ("no", "present")]
        if wrong:
            lines.append("Not confirmed: " + ", ".join(f"{r['issue_id']} ({r['condition']})" for r in wrong))
        lines.append("")
    return "\n".join(lines)


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verify the judge</title><style>
:root { --violet:#57068c; --soft:#eee6f3; --ink:#1c1722; --ink2:#47424e; --ink3:#645f6b; --line:#e6e3ea; }
* { box-sizing:border-box; } body { margin:0; font:15px/1.55 -apple-system,"Helvetica Neue",Arial,sans-serif; color:var(--ink); background:#f5f4f7; }
header { position:sticky; top:0; z-index:2; display:flex; gap:1rem; align-items:center; padding:.75rem 1.25rem; background:#fff; border-bottom:1px solid var(--line); }
header h1 { font-size:1rem; margin:0; } .bar { flex:1; height:6px; border-radius:3px; background:var(--line); overflow:hidden; } .bar span { display:block; height:100%; background:var(--violet); width:0; }
main { display:grid; grid-template-columns:minmax(320px,440px) 1fr; gap:1.25rem; padding:1.25rem; align-items:start; }
.panel { background:#fff; border-radius:14px; box-shadow:0 0 0 1px var(--line); padding:1.25rem; } .left { position:sticky; top:4.25rem; }
.label { font-size:.75rem; font-weight:700; letter-spacing:.04em; text-transform:uppercase; color:var(--ink3); margin:0 0 .375rem; }
.issue { font-size:1.0625rem; margin:0 0 1rem; } .q { margin:0 0 1rem; padding:.625rem .875rem; border-left:3px solid var(--violet); background:var(--soft); border-radius:6px; }
.btns { display:grid; gap:.5rem; } .btns button { display:flex; justify-content:space-between; padding:.75rem 1rem; border:1px solid var(--line); border-radius:10px; background:#fff; font:inherit; font-weight:600; cursor:pointer; text-align:left; }
.btns button kbd { font-weight:600; color:var(--ink3); } .btns button.on { background:var(--violet); color:#fff; border-color:var(--violet); } .btns button.on kbd { color:#fff; }
textarea { width:100%; margin-top:.75rem; min-height:3rem; border:1px solid var(--line); border-radius:10px; padding:.5rem .75rem; font:inherit; }
.nav { display:flex; justify-content:space-between; margin-top:1rem; } .nav button { padding:.5rem .875rem; border-radius:8px; border:1px solid var(--line); background:#fff; font:inherit; cursor:pointer; }
.hint { font-size:.8125rem; color:var(--ink2); margin-top:1rem; } .saved { font-size:.8125rem; color:var(--ink3); min-height:1.2em; margin-top:.5rem; }
.head { display:flex; gap:.75rem; align-items:center; margin-bottom:.75rem; } .head input { flex:1; padding:.45rem .75rem; border:1px solid var(--line); border-radius:8px; font:inherit; }
pre { white-space:pre-wrap; word-wrap:break-word; font:inherit; margin:0; } mark { background:#f6e7a6; } mark.ev { background:#e3d4f0; } mark.cur { background:#e9c46a; }
</style></head><body>
<header><h1>Verify the judge</h1><div class="bar"><span id="bar"></span></div><div id="count"></div></header>
<main><section class="panel left">
<p class="label" id="kind"></p><p class="label">Expert issue</p><p class="issue" id="issue"></p>
<div id="evbox"><p class="label">The judge's evidence</p><p class="q" id="ev"></p></div>
<p class="label" id="ask"></p><div class="btns" id="btns"></div>
<textarea id="notes" placeholder="Notes (optional)"></textarea>
<div class="nav"><button id="prev">&larr; Back</button><button id="next">Next unanswered &rarr;</button></div>
<div class="saved" id="saved"></div><p class="hint" id="hint"></p></section>
<section class="panel"><div class="head"><p class="label" style="margin:0">The advice the judge read</p><input id="find" type="search" placeholder="Highlight words (Enter for next)"><span id="hits"></span></div>
<pre id="advice"></pre></section></main>
<script>
let items=[], i=0, cache={}; const $=s=>document.querySelector(s); const esc=s=>s.replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
const OPTS={credited:[["yes","Yes, it shows the issue"],["partly","Partly"],["no","No, it does not"]],missed:[["absent","Really missing"],["partly","Partly there"],["present","It is there"]]};
async function api(p,b){const r=await fetch(p,b?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}:{}); if(!r.ok) throw new Error(await r.text()); return r.json();}
const kind=it=>it.judge_verdict==="missed"?"missed":"credited";
function prog(){const n=items.filter(x=>x.answer).length; $("#bar").style.width=100*n/items.length+"%"; $("#count").textContent=n+" of "+items.length+" checked";}
let marks=[],cur=-1;
function paint(){const it=items[i], t=cache[it.advice]||""; let h=esc(t);
 if(kind(it)==="credited"&&it.evidence){const words=it.evidence.trim().split(/\s+/).slice(0,6).map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("\\s+"); h=h.replace(new RegExp("("+words+")","i"),'<mark class="ev" id="evmark">$1</mark>');}
 const ws=$("#find").value.trim().split(/\s+/).filter(w=>w.length>1).map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"));
 if(ws.length) h=h.replace(new RegExp("(?![^<]*>)("+ws.join("|")+")","gi"),"<mark>$1</mark>");
 $("#advice").innerHTML=h; marks=[...document.querySelectorAll("#advice mark:not(.ev)")]; cur=-1; $("#hits").textContent=ws.length?marks.length+" found":"";
 const e=$("#evmark"); if(e) e.scrollIntoView({block:"center"});}
async function show(k){i=Math.max(0,Math.min(items.length-1,k)); const it=items[i], kd=kind(it), key=it.advice;
 $("#kind").textContent=(kd==="credited"?"The judge credited this issue ("+it.judge_verdict+")":"The judge said this issue was missed")+" · item "+(i+1)+" of "+items.length;
 $("#issue").textContent=it.issue; $("#evbox").style.display=kd==="credited"?"":"none"; $("#ev").textContent=it.evidence;
 $("#ask").textContent=kd==="credited"?"Does the advice really identify this issue, with why it matters?":"Is the issue really absent from the advice? Search before answering.";
 $("#hint").textContent=kd==="credited"?"Read the highlighted passage and the text around it. If the quote cannot be found, search for it.":"Search for the issue's key ideas in different words before saying it is missing.";
 $("#btns").innerHTML=OPTS[kd].map(([v,l],n)=>'<button data-v="'+v+'" class="'+(it.answer===v?"on":"")+'"><span>'+l+'</span><kbd>'+(n+1)+'</kbd></button>').join("");
 $("#notes").value=it.notes||""; if(!cache[key]) cache[key]=(await api("/api/advice?code="+encodeURIComponent(key))).text;
 $("#find").value=""; paint(); if(kd==="missed") window.scrollTo({top:0}); prog();}
async function answer(v){const it=items[i]; it.answer=v; it.notes=$("#notes").value;
 try{await api("/api/answer",{item:it.item,answer:v,notes:it.notes}); $("#saved").textContent="Saved";}catch(e){$("#saved").textContent="Not saved: "+e.message; return;}
 const n=items.findIndex((x,k)=>k>i&&!x.answer); if(items.every(x=>x.answer)) $("#saved").textContent="All checked and saved. Close this page and run: python tools/verify_judge.py --summary"; show(n>=0?n:i);}
$("#btns").addEventListener("click",e=>{const b=e.target.closest("button"); if(b) answer(b.dataset.v);});
$("#prev").onclick=()=>show(i-1); $("#next").onclick=()=>{const k=items.findIndex(x=>!x.answer); show(k>=0?k:i+1);};
$("#find").addEventListener("input",paint);
$("#find").addEventListener("keydown",e=>{if(e.key==="Enter"&&marks.length){e.preventDefault(); if(cur>=0) marks[cur].classList.remove("cur"); cur=(cur+1)%marks.length; marks[cur].classList.add("cur"); marks[cur].scrollIntoView({block:"center"}); $("#hits").textContent=(cur+1)+" of "+marks.length;}});
document.addEventListener("keydown",e=>{if(e.target.matches("input,textarea")) return; const o=OPTS[kind(items[i])]; if(["1","2","3"].includes(e.key)) answer(o[+e.key-1][0]); else if(e.key==="ArrowLeft") show(i-1); else if(e.key==="ArrowRight") show(i+1);});
(async()=>{items=await api("/api/items"); const f=items.findIndex(x=>!x.answer); show(f>=0?f:0);})();
</script></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", default=str(ROOT / "runs" / "study1"))
    ap.add_argument("--profiles", default=str(ROOT / "study" / "profiles"))
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    run_dir = Path(args.runs)
    folder = run_dir / "judge_verification"
    path = folder / "answers.csv"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        write(path, build_sample(run_dir, Path(args.profiles)))
    if args.summary:
        text = summary(read(path))
        (folder / "summary.md").write_text(text + "\n", encoding="utf-8")
        print(text)
        return 0

    from study.score_runs import output_text
    lock = threading.Lock()
    pairs = sorted({(r["case_id"], r["condition"]) for r in read(path)})
    random.Random(SEED + 1).shuffle(pairs)
    code_of = {pair: f"T{n:02d}" for n, pair in enumerate(pairs, 1)}
    by_code = {code: pair for pair, code in code_of.items()}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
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
            if self.path == "/":
                return self.send(HTTPStatus.OK, PAGE.encode(), "text/html")
            if self.path == "/api/items":
                # the page gets an opaque code per output, never the condition or case id
                return self.send(HTTPStatus.OK, [{k: r[k] for k in ("item", "issue", "judge_verdict", "evidence", "answer", "notes")}
                                                 | {"advice": code_of[(r["case_id"], r["condition"])]} for r in read(path)])
            if self.path.startswith("/api/advice?code="):
                pair = by_code.get(self.path.split("=", 1)[1])
                if not pair:
                    return self.send(HTTPStatus.NOT_FOUND, {"error": "not found"})
                return self.send(HTTPStatus.OK, {"text": output_text(run_dir, *pair)})
            return self.send(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self):
            if self.path != "/api/answer":
                return self.send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            with lock:
                rows = read(path)
                hit = [r for r in rows if r["item"] == body.get("item")]
                if len(hit) != 1 or body.get("answer") not in ANSWERS[kind_of(hit[0])]:
                    return self.send(HTTPStatus.BAD_REQUEST, {"error": "bad answer"})
                hit[0]["answer"], hit[0]["notes"] = body["answer"], str(body.get("notes", ""))[:1000]
                write(path, rows)
            return self.send(HTTPStatus.OK, {"ok": True})

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Verification page at {url}  (answers save to {path}). Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped. When every item is answered: python tools/verify_judge.py --summary")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
