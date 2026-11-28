/* Aristotle Advisor front end. No framework, no build step. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const ID_RE = /\[([a-z][a-z0-9]*(?:-[a-z0-9]+){2,})\]/g;

  const DIMENSIONS = [
    "Evidence and Uncertainty", "Alternatives", "Stakeholders", "Virtues and Character",
    "Moral and Wisdom Counsel", "Bias Audit", "AI and Analytics Audit", "Reflection and Learning",
  ];
  const GATES = [
    ["Framing the decision", "Framing the decision"],
    ["Synthesizing the dimension analyses", "Weighing the analyses together"],
    ["Building the strongest dissenting case", "Building the strongest dissenting case"],
    ["Forming the advisory lean", "Forming the advisory lean"],
    ["Drafting questions before acting", "Drafting questions before acting"],
  ];
  const ic = (d) => `<svg viewBox="0 0 20 20" width="16" height="16"><g fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${d}</g></svg>`;
  const ICONS = {
    lean: ic('<path d="M4 10.5l4 4 8-9"/>'),
    dissent: ic('<path d="M10 3.5v8"/><circle cx="10" cy="15.5" r=".6" fill="currentColor"/>'),
    tension: ic('<path d="M3 10h14M6 6.5L3 10l3 3.5M14 6.5l3 3.5-3 3.5"/>'),
    questions: ic('<path d="M7.5 7.5a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1 1-1.1 1.8v.5"/><circle cx="10" cy="15.5" r=".6" fill="currentColor"/>'),
    frame: ic('<rect x="3.5" y="3.5" width="13" height="13" rx="2.5"/><path d="M3.5 8h13"/>'),
    evidence: ic('<circle cx="8.5" cy="8.5" r="4.5"/><path d="M12 12l4.5 4.5"/>'),
    alternatives: ic('<path d="M10 17v-6M10 11L5 4M10 11l5-7"/>'),
    stakeholders: ic('<circle cx="7" cy="7.5" r="2.5"/><circle cx="14" cy="8.5" r="2"/><path d="M2.5 16c.6-2.6 2.3-4 4.5-4s3.9 1.4 4.5 4M12 12.4c2.2-.3 4 .9 5 3.6"/>'),
    virtues: ic('<path d="M10 3l2.2 4.4 4.8.7-3.5 3.4.8 4.8L10 14l-4.3 2.3.8-4.8L3 8.1l4.8-.7z"/>'),
    moral: ic('<path d="M10 3.5v13M5 16.5h10M4 7h12M4 7l-2 5h4zM16 7l-2 5h4z"/>'),
    bias: ic('<path d="M2.5 10s2.8-5 7.5-5 7.5 5 7.5 5-2.8 5-7.5 5-7.5-5-7.5-5z"/><circle cx="10" cy="10" r="2.2"/>'),
    ai: ic('<rect x="5" y="5" width="10" height="10" rx="2"/><path d="M8 2.5v2.5M12 2.5v2.5M8 15v2.5M12 15v2.5M2.5 8h2.5M2.5 12h2.5M15 8h2.5M15 12h2.5"/>'),
    record: ic('<path d="M5 2.5h7l3 3v12H5z"/><path d="M8 10h4M8 13h4"/>'),
    reflect: ic('<path d="M15.5 8.5A6 6 0 1 0 16 12"/><path d="M16 4v4.5h-4.5"/>'),
  };
  const GLYPH = {
    10: ["lean", "blue"], 11: ["dissent", "red"], 9: ["tension", "orange"], 12: ["questions", "indigo"],
    1: ["frame", "gray"], 2: ["evidence", "teal"], 3: ["alternatives", "green"], 4: ["stakeholders", "orange"],
    5: ["virtues", "yellow"], 6: ["moral", "brown"], 7: ["bias", "pink"], 8: ["ai", "cyan"],
    13: ["record", "gray"], 14: ["reflect", "green"],
  };
  const PARTS = [
    { title: "The advice", numbers: [10, 11, 9, 12] },
    { title: "The analysis", numbers: [1, 2, 3, 4, 5, 6, 7, 8] },
    { title: "Your record", numbers: [13, 14] },
  ];
  const STANDING = [
    "What would change your mind, and have you checked whether that evidence exists?",
    "Have you read the sources listed under each section, not only the advisor's summary of them?",
  ];

  const state = { config: null, memo: null, runId: null, poll: null, examples: [], lastFocus: null };

  // ------------------------------------------------------------ motion ---
  // Springs in Apple's terms (damping ratio + response), sharing one display-synced
  // loop. A spring always continues from its current value and velocity, so every
  // motion can be re-targeted mid-flight without a jump or a velocity "brick wall".
  const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const active = new Set();
  let loopRaf = 0, lastT = 0;
  function loop(now) {
    const dt = Math.min(0.064, (now - lastT) / 1000);
    lastT = now;
    for (const s of [...active]) s._step(dt);
    loopRaf = active.size ? requestAnimationFrame(loop) : 0;
  }
  class Spring {
    constructor(value, onUpdate, eps = 0.3) {
      Object.assign(this, { value, target: value, velocity: 0, onUpdate, eps, damping: 1, response: 0.35, onRest: null });
    }
    to(target, { velocity, damping = 1, response = 0.35, onRest = null } = {}) {
      Object.assign(this, { target, damping, response, onRest });
      if (velocity !== undefined) this.velocity = velocity;
      if (reducedMotion()) { this.set(target); return this; }
      if (!active.has(this)) {
        active.add(this);
        if (!loopRaf) { lastT = performance.now(); loopRaf = requestAnimationFrame(loop); }
      }
      return this;
    }
    set(v) {
      active.delete(this);
      Object.assign(this, { value: v, target: v, velocity: 0 });
      this.onUpdate(v);
      const cb = this.onRest; this.onRest = null; cb && cb();
    }
    grab() { active.delete(this); }          // hold it where it is, keep its velocity
    get moving() { return active.has(this); }
    _step(dt) {
      const w = (2 * Math.PI) / this.response, k = w * w, c = 2 * this.damping * w;
      const n = Math.max(1, Math.ceil(dt / 0.004)), h = dt / n;
      let x = this.value, v = this.velocity;
      for (let i = 0; i < n; i++) { v += (-k * (x - this.target) - c * v) * h; x += v * h; }
      this.value = x; this.velocity = v;
      if (Math.abs(x - this.target) < this.eps && Math.abs(v) < this.eps * 20) this.set(this.target);
      else this.onUpdate(x);
    }
  }
  const project = (v, d = 0.99) => (v / 1000) * d / (1 - d);              // Apple's momentum projection
  const rubberband = (over, dim, c = 0.55) => (over * dim * c) / (dim + c * Math.abs(over));
  const clamp01 = (x) => Math.max(0, Math.min(1, x));
  function velocityOf(hist, now) {
    const recent = hist.filter((h) => now - h.t < 100);
    const a = recent[0] || hist[0], b = hist[hist.length - 1];
    return b && a && b.t > a.t ? ((b.x - a.x) / (b.t - a.t)) * 1000 : 0;
  }

  // Glass that materializes: blur, saturation, tint and scale arrive together
  // with opacity, so the surface reads as material forming, not a flat fade.
  function materialize(el, p, { blur = 30, scaleFrom = 0.94, tx = 0, ty = 0 } = {}) {
    const q = clamp01(p);
    el.style.opacity = String(clamp01(q * 1.4));
    el.style.setProperty("--mat", q.toFixed(3));
    el.style.setProperty("--blur", `${(blur * q).toFixed(1)}px`);
    if (reducedMotion()) { el.style.transform = "none"; return; }
    const s = scaleFrom + (1 - scaleFrom) * p;   // p may overshoot slightly after a flick
    el.style.transform = `translate(${tx}px, ${ty}px) scale(${s.toFixed(4)})`;
  }

  // ------------------------------------------------------------- api ---
  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: opts.body ? { "Content-Type": "application/json" } : {},
      ...opts,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    let data = null;
    try { data = await res.json(); } catch (_) { /* not json */ }
    if (!res.ok) throw new Error((data && data.error) || `Request failed (${res.status}).`);
    return data;
  }

  let toastSpring = null;
  function toast(msg) {
    const t = $("#toast");
    if (!toastSpring) toastSpring = new Spring(0, (p) => materialize(t, p, { blur: 22, scaleFrom: 0.9, ty: 14 * (1 - clamp01(p)) }), 0.002);
    t.textContent = msg;
    t.hidden = false;
    toastSpring.to(1, { damping: 1, response: 0.34 });
    clearTimeout(toast._t);
    toast._t = setTimeout(() => toastSpring.to(0, { damping: 1, response: 0.28, onRest: () => { t.hidden = true; } }), 2600);
  }

  // ------------------------------------------------------------ views ---
  // A view leaves the way it came in (fades and drops 8px), then the next one enters.
  let viewTimer = 0;
  function show(view) {
    const next = $(`#view-${view}`);
    const current = ["compose", "progress", "memo", "brief"].map((v) => $(`#view-${v}`)).find((el) => !el.hidden && el !== next);
    clearTimeout(viewTimer);
    $$(".view.leaving").forEach((el) => { el.classList.remove("leaving"); el.hidden = true; });
    if (current && !reducedMotion()) {
      current.classList.add("leaving");
      viewTimer = setTimeout(() => { current.classList.remove("leaving"); current.hidden = true; swapView(view); }, 140);
      return;
    }
    if (current) current.hidden = true;
    swapView(view);
  }
  function swapView(view) {
    for (const v of ["compose", "progress", "memo", "brief"]) $(`#view-${v}`).hidden = v !== view;
    $("#new-btn").hidden = view === "compose";
    window.scrollTo({ top: 0 });
    if (view === "compose") requestAnimationFrame(() => $$(".segmented").forEach((seg) => placeThumb(seg, { instant: true })));
  }

  // ---------------------------------------------------------- compose ---
  function wordCount() {
    const n = ($("#scenario").value.trim().match(/\S+/g) || []).length;
    const el = $("#scenario-count");
    el.textContent = n > 0 && n < 15 ? `${n} word${n === 1 ? "" : "s"} · add a little more detail` : `${n} word${n === 1 ? "" : "s"}`;
    el.classList.toggle("short", n > 0 && n < 15);
  }

  // Segmented controls: one thumb on two springs (position and width). It moves on
  // pointer-down, and the selected thumb can be dragged 1:1 across the control,
  // rubber-banding at the ends and landing where its momentum projects.
  function segGeom(seg) {
    return $$("label", seg).map((lab) => ({ lab, input: lab.querySelector("input"), x: lab.offsetLeft, w: lab.offsetWidth }));
  }
  function placeThumb(seg, opts = {}) {
    const st = seg._thumb;
    const checked = seg.querySelector("input:checked");
    if (!st || !checked || !seg.offsetWidth) return;
    const lab = checked.closest("label");
    if (opts.instant) { st.x.set(lab.offsetLeft); st.w.set(lab.offsetWidth); return; }
    st.x.to(lab.offsetLeft, { damping: opts.damping || 1, response: 0.32, velocity: opts.velocity });
    st.w.to(lab.offsetWidth, { damping: 1, response: 0.32 });
  }
  function setupSegmented() {
    $$(".segmented").forEach((seg) => {
      const thumb = document.createElement("span");
      thumb.className = "thumb";
      thumb.setAttribute("aria-hidden", "true");
      seg.prepend(thumb);
      seg.classList.add("has-thumb");
      const st = { scale: 1 };
      const draw = () => { thumb.style.width = `${st.w.value}px`; thumb.style.transform = `translateX(${st.x.value}px) scale(${st.s.value})`; };
      st.x = new Spring(0, draw); st.w = new Spring(0, draw); st.s = new Spring(1, draw, 0.001);
      seg._thumb = st;
      seg.addEventListener("change", () => { if (!st.drag) placeThumb(seg); });
      seg.addEventListener("pointerdown", (e) => {
        const lab = e.target.closest("label");
        const input = lab && lab.querySelector("input");
        if (!input || input.disabled) return;
        if (input.checked) {
          // Grab the selected thumb: it shrinks a touch, then follows the pointer.
          st.x.grab();
          st.drag = { id: e.pointerId, startX: e.clientX, grabX: st.x.value, hist: [{ t: e.timeStamp, x: st.x.value }], moved: false };
          seg.setPointerCapture(e.pointerId);
          st.s.to(0.95, { damping: 1, response: 0.2 });
        } else {
          st.x.to(lab.offsetLeft, { damping: 1, response: 0.32 });    // respond on press
          st.w.to(lab.offsetWidth, { damping: 1, response: 0.32 });
        }
      });
      seg.addEventListener("pointermove", (e) => {
        const d = st.drag;
        if (!d || e.pointerId !== d.id) return;
        const dx = e.clientX - d.startX;
        if (!d.moved) {
          if (Math.abs(dx) < 6) return;
          d.moved = true; d.startX += Math.sign(dx) * 6;           // no jump when tracking starts
        }
        const geo = segGeom(seg).filter((g) => !g.input.disabled);
        const min = geo[0].x, max = geo[geo.length - 1].x + geo[geo.length - 1].w - st.w.value;
        let x = d.grabX + (e.clientX - d.startX);
        if (x < min) x = min + rubberband(x - min, seg.offsetWidth);
        if (x > max) x = max + rubberband(x - max, seg.offsetWidth);
        st.x.value = x; draw();
        d.hist.push({ t: e.timeStamp, x }); if (d.hist.length > 8) d.hist.shift();
      });
      const end = (e) => {
        const d = st.drag;
        if (!d || e.pointerId !== d.id) return;
        st.drag = null;
        st.s.to(1, { damping: 1, response: 0.25 });
        if (!d.moved) { placeThumb(seg); return; }
        const v = velocityOf(d.hist, e.timeStamp);
        const center = st.x.value + st.w.value / 2 + project(v, 0.985);
        const geo = segGeom(seg).filter((g) => !g.input.disabled);
        const pick = geo.reduce((a, g) => Math.abs(g.x + g.w / 2 - center) < Math.abs(a.x + a.w / 2 - center) ? g : a);
        if (!pick.input.checked) { pick.input.checked = true; pick.input.dispatchEvent(new Event("change", { bubbles: true })); }
        st.x.to(pick.x, { velocity: v, damping: Math.abs(v) > 300 ? 0.8 : 1, response: 0.32 });
        st.w.to(pick.w, { damping: 1, response: 0.32 });
        // The drag ends with a click on the label under the pointer; keep the dragged choice.
        const keep = pick.input;
        const guard = (ev) => { ev.preventDefault(); keep.checked = true; };
        seg.addEventListener("click", guard, { once: true, capture: true });
        setTimeout(() => seg.removeEventListener("click", guard, { capture: true }), 0);
      };
      seg.addEventListener("pointerup", end);
      seg.addEventListener("pointercancel", end);
    });
    requestAnimationFrame(() => $$(".segmented").forEach((seg) => placeThumb(seg, { instant: true })));
    window.addEventListener("resize", () => $$(".segmented").forEach((seg) => placeThumb(seg, { instant: true })));
  }

  function setupCompose() {
    const cfg = state.config;
    $("#kb-count").textContent = cfg.kb_count;
    const secular = cfg.traditions.filter((t) => t.secular);
    state.secularCount = secular.reduce((a, t) => a + t.count, 0);
    $("#secular-count").textContent = state.secularCount;
    const live = $("#mode-live");
    if (!cfg.live_available) {
      live.disabled = true;
      $("#live-sub").innerHTML = "Needs <code>ANTHROPIC_API_KEY</code> set before the app starts.";
    } else {
      $("#live-sub").textContent = `The real model (${cfg.model}). About $0.30 and 3 minutes.`;
    }
    $("#tradition-chips").innerHTML = cfg.traditions.map((t) => `
      <label class="chip"><input type="checkbox" value="${esc(t.id)}" checked>${esc(t.label)} <span class="muted">${t.count}</span></label>`).join("");
    $$('input[name="sources"]').forEach((r) => r.addEventListener("change", () => {
      $("#tradition-chips").hidden = r.value !== "custom" || !r.checked;
    }));
    setupRunMenus();
    $("#scenario").addEventListener("input", wordCount);
    $("#use-sample").addEventListener("click", () => { $("#scenario").value = cfg.default_scenario; wordCount(); $("#scenario").focus(); });
    $("#compose-form").addEventListener("submit", onRun);
    // ⌘↵ / Ctrl+Enter runs from anywhere in the form (named in the button's tooltip only).
    $("#run-btn").title = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘↵" : "Ctrl+Enter";
    $("#compose-form").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); $("#compose-form").requestSubmit(); }
    });
  }

  // The run sentence: "Run a [free demo] with [all 40 sources]." Each bracketed word is a
  // button that opens a small menu holding the real radio buttons.
  function updateRunCopy() {
    const live = $('input[name="mode"]:checked').value === "live";
    const src = $('input[name="sources"]:checked').value;
    const brief = $('input[name="kind"]:checked').value === "brief";
    $("#tok-kind-label").textContent = brief ? "a one-page brief" : "the full memorandum";
    $("#tok-mode-label").textContent = live ? "the live model" : "a free demo";
    $("#tok-src-label").textContent = src === "all" ? `all ${state.config.kb_count} sources`
      : src === "secular" ? `the ${state.secularCount} secular sources` : "the traditions you choose";
    $("#run-note").textContent = !live ? "Free and instant. Placeholder text that shows the structure."
      : brief ? "About a minute and a few cents. The real model reads your decision."
      : "About $0.30 and about 3 minutes. The real model reads your decision.";
  }
  function setupRunMenus() {
    let open = null;
    const close = (focusTok) => {
      if (!open) return;
      const { tok, menu } = open;
      open = null;
      menu.classList.remove("open"); menu.inert = true;
      tok.setAttribute("aria-expanded", "false");
      if (focusTok) tok.focus({ preventScroll: true });
    };
    const openMenu = (tok, menu) => {
      close(false);
      menu.inert = false; menu.classList.add("open");
      tok.setAttribute("aria-expanded", "true");
      open = { tok, menu };
      (menu.querySelector("input:checked:not(:disabled)") || menu.querySelector("input:not(:disabled)"))?.focus({ preventScroll: true });
    };
    [["#tok-kind", "#menu-kind"], ["#tok-mode", "#menu-mode"], ["#tok-src", "#menu-src"]].forEach(([t, m]) => {
      const tok = $(t), menu = $(m);
      tok.addEventListener("click", (e) => { e.stopPropagation(); if (open?.menu === menu) close(true); else openMenu(tok, menu); });
      menu.addEventListener("click", (e) => e.stopPropagation());
      // Keep focus on the menu's radio while pressing a row, so the menu does not close on blur
      menu.addEventListener("mousedown", (e) => { if (e.target.closest(".tok-item")) e.preventDefault(); });
      // A choice made with the pointer closes the menu; arrow keys move the choice and keep it open
      menu.addEventListener("pointerup", (e) => {
        const item = e.target.closest(".tok-item");
        if (item && !item.querySelector("input").disabled) setTimeout(() => close(true), 130);
      });
      menu.addEventListener("keydown", (e) => {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
        else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); const i = document.activeElement; if (i?.matches("input") && !i.checked) { i.checked = true; i.dispatchEvent(new Event("change", { bubbles: true })); } close(true); }
      });
      menu.addEventListener("focusout", (e) => { if (open?.menu === menu && !menu.contains(e.relatedTarget) && e.relatedTarget !== tok) close(false); });
    });
    document.addEventListener("click", () => close(false));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && open) close(true); });
    $$('input[name="kind"], input[name="mode"], input[name="sources"]').forEach((r) => r.addEventListener("change", updateRunCopy));
    updateRunCopy();
  }

  // Pressing Run: the label changes to "Starting" until the progress screen takes over
  function morphRun(btn) {
    btn.querySelector(".run-label").innerHTML = '<span class="spinner" aria-hidden="true"></span>Starting';
    return Promise.resolve();
  }
  function resetRun(btn) {
    btn.disabled = false;
    btn.querySelector(".run-label").textContent = "Run the advisor";
  }

  function chosenTraditions() {
    const mode = $('input[name="sources"]:checked').value;
    if (mode === "all") return null;
    if (mode === "secular") return state.config.traditions.filter((t) => t.secular).map((t) => t.id);
    return $$("#tradition-chips input:checked").map((i) => i.value);
  }

  async function onRun(ev) {
    ev.preventDefault();
    const err = $("#compose-error");
    err.hidden = true;
    const body = {
      scenario: $("#scenario").value,
      prior_view: $("#prior").value,
      live: $('input[name="mode"]:checked').value === "live",
      traditions: chosenTraditions(),
      kind: $('input[name="kind"]:checked').value,
    };
    const btn = $("#run-btn");
    btn.disabled = true;
    const stretched = morphRun(btn);
    try {
      const [{ id }] = await Promise.all([api("/api/runs", { method: "POST", body }), stretched]);
      startProgress(id, body.live, body.kind);
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
    } finally {
      resetRun(btn);
    }
  }

  // --------------------------------------------------------- progress ---
  // The step lists are built once; each poll only changes data-state, so
  // every change animates from where it is (no flashing re-render).
  const BRIEF_STEPS = [
    ["Gathering sources", "Gathering the sources for each lens"],
    ["Analysing the decision", "Analysing the decision through eight lenses"],
    ["Challenging the advice", "Building the strongest case against the advice"],
  ];
  function buildSteps(kind = "full") {
    const item = (label, key) => `<li class="step" data-state="waiting" data-key="${esc(key)}" data-title="${esc(label)}"><span class="state" aria-hidden="true">${checkSVG()}</span>
      <span class="step-main"><span class="label">${esc(label)}</span><span class="snippet"></span></span><span class="t"></span><span class="visually-hidden sr-state">waiting</span></li>`;
    const brief = kind === "brief";
    const groups = $$("#view-progress .step-group");
    groups[0].hidden = brief;
    groups[1].querySelector(".group-title").innerHTML = brief ? 'Three steps <span class="muted">in order</span>' : 'Reasoning gates <span class="muted">in order</span>';
    $("#progress-title").textContent = brief ? "Writing your brief" : "Working through your decision";
    $("#progress-sub").textContent = brief ? "Sources for each lens, one analysis through all eight, then a challenge to the advice."
      : "Each analysis runs on its own, then four gates test and weigh them.";
    $("#steps-dims").innerHTML = brief ? "" : DIMENSIONS.map((d) => item(d, d)).join("");
    $("#steps-gates").innerHTML = brief ? BRIEF_STEPS.map(([key, shown]) => item(shown, key)).join("")
      : GATES.map(([, shown], i) => item(shown, i < 4 ? `gate${i + 1}` : "questions")).join("");
    resetChallenge();
    if (!state.meter) state.meter = new Spring(0, (v) => { $("#meter-fill").style.transform = `scaleX(${clamp01(v).toFixed(4)})`; }, 0.0005);
    state.meter.set(0);
  }
  function setStep(li, st, t) {
    if (li.dataset.state !== st) {
      li.dataset.state = st;
      li.querySelector(".sr-state").textContent = st;
    }
    li.querySelector(".t").textContent = st === "done" && t != null ? fmtTime(t) : "";
  }

  function startProgress(id, live, kind = "full") {
    state.runId = id;
    location.hash = `#/run/${id}`;
    stopReplay();
    $("#progress-mode").textContent = live ? "Live run" : "Demo run · placeholder text";
    $("#progress-error").hidden = true;
    buildSteps(kind);
    show("progress");
    clearInterval(state.poll);
    const tick = async () => {
      try {
        const snap = await api(`/api/runs/${id}`);
        if (snap.kind === "brief") renderBriefProgress(snap); else renderProgress(snap);
        if (snap.status === "done" && snap.kind === "brief") {
          clearInterval(state.poll);
          renderBrief(snap.brief, { runId: id });
        } else if (snap.status === "done") {
          clearInterval(state.poll);
          state.memo = snap.memo;
          progressDone(() => renderMemo(snap.memo, { runId: id }));
        } else if (snap.status === "error") {
          clearInterval(state.poll);
          const e = $("#progress-error");
          e.innerHTML = `The run stopped: ${esc(snap.error)}. <button class="link" type="button" id="err-back">Back to the decision</button>`;
          e.hidden = false;
          $("#err-back").addEventListener("click", () => { location.hash = ""; });
        }
      } catch (e) {
        clearInterval(state.poll);
        const box = $("#progress-error");
        box.textContent = e.message;
        box.hidden = false;
      }
    };
    tick();
    state.poll = setInterval(tick, 700);
  }

  const checkSVG = () => '<svg viewBox="0 0 20 20" width="18" height="18"><circle cx="10" cy="10" r="9" fill="currentColor" opacity=".14"/><path d="M6 10.4l2.6 2.6L14 7.6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const fmtTime = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  function renderBriefProgress(snap) {
    const at = BRIEF_STEPS.map(([key]) => snap.steps.find((s) => s.label === key));
    $$("#steps-gates .step").forEach((li, i) => {
      const done = at[i];
      const active = !done && (i === 0 || at[i - 1]) && snap.status === "running";
      setStep(li, done ? "done" : active ? "active" : "waiting", done ? done.t - (i ? at[i - 1].t : 0) : null);
    });
    const n = at.filter(Boolean).length;
    state.meter.to(Math.min(1, n / BRIEF_STEPS.length), { damping: 1, response: 0.6 });
    $("#progress-count").textContent = `${n} of ${BRIEF_STEPS.length} steps`;
    $("#progress-time").textContent = fmtTime(snap.elapsed || 0);
  }

  function renderProgress(snap) {
    const doneDims = {};
    for (const s of snap.steps) {
      const m = s.label.match(/^Analyzed:\s*(.*)$/);
      if (m) doneDims[m[1]] = s.t;
    }
    const gateIndex = GATES.map(([raw]) => snap.steps.find((s) => s.label === raw));
    const gatesStarted = gateIndex.filter(Boolean).length;
    $$("#steps-dims .step").forEach((li, i) => {
      const d = DIMENSIONS[i];
      if (d in doneDims) setStep(li, "done", doneDims[d]);
      else setStep(li, gatesStarted ? "done" : "active");
    });
    $$("#steps-gates .step").forEach((li, i) => {
      const started = gateIndex[i];
      const next = gateIndex[i + 1];
      let st = "waiting";
      if (started) st = next || snap.status === "done" ? "done" : "active";
      setStep(li, st, st === "done" && next ? next.t - started.t : null);
    });
    const done = Object.keys(doneDims).length + Math.max(0, gatesStarted - 1) + (snap.status === "done" ? 1 : 0);
    const total = snap.total || 13;
    state.meter.to(Math.min(1, done / total), { damping: 1, response: 0.6 });
    $("#progress-count").textContent = `${Math.min(done, total)} of ${total} steps`;
    $("#progress-time").textContent = fmtTime(snap.elapsed || 0);
    const pv = snap.previews || {};
    $$("#view-progress .step").forEach((li) => {
      const item = pv[li.dataset.key];
      if (!item || li.classList.contains("has-preview")) return;
      const snip = li.dataset.key === "questions" ? `${item.count || "Several"} questions to answer before acting`
        : li.dataset.key === "gate4" && item.lean?.lean ? summary(item.lean.lean, 150) : summary(item.text, 150);
      li.querySelector(".snippet").textContent = snip;
      li.classList.add("has-preview");
      li.tabIndex = 0;
      li.setAttribute("role", "button");
      li.setAttribute("aria-label", `${li.dataset.title}: read what it found`);
    });
    updateChallenge(pv);
  }

  // ------------------------------------------------- live previews ---
  // Plain text for one-line summaries: no citation ids, no markdown, no list numbers.
  // Headings ("Where the analyses agree") are short lines with no closing punctuation: drop them.
  const dropHeadings = (t) => String(t || "").split("\n").filter((l) => {
    const x = l.replace(/[*#]/g, "").trim();
    return !x || /[.!?:;"”’)\]]$/.test(x) || x.split(/\s+/).length > 9;
  }).join("\n");
  const plain = (t) => dropHeadings(t).replace(ID_RE, "").replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/(^|\s)\*([^*\s][^*]*?)\*/g, "$1$2").replace(/^\s*(#{1,4}|\d+[.)]|[-*•])\s+/gm, "")
    .replace(/\[MOCK RESPONSE[^\]]*\]/g, "").replace(/\s+/g, " ").trim();
  const sentencesOf = (t) => plain(t).match(/[^.!?]+(?:[.!?]+["”’)]*|$)/g)?.map((x) => x.trim()).filter(Boolean) || [];
  function summary(text, max = 220) {
    let out = "";
    for (const sn of sentencesOf(text)) { out += (out ? " " : "") + sn; if (out.length >= 70) break; }   // skip short lead-ins like "Evidence offered."
    return out.length > max ? out.slice(0, max).replace(/\s+\S*$/, "") + "…" : out;
  }
  const firstPara = (t) => {
    const body = String(t || "").split(/\n\s*CHALLENGED CLAIMS:?/i)[0];
    return body.split(/\n\s*\n/).find((p) => plain(p).length > 40) || body;
  };

  function openPreview(li) {
    const pv = state.progressPreviews || {};
    const item = pv[li.dataset.key];
    if (!item) return;
    state.lastFocus = li;
    $("#sheet-kind").textContent = state.replaying ? "From the saved run" : "Just finished";
    const body = li.dataset.key === "questions" ? `<p>${item.count || "Several"} questions were drafted. They appear in the memorandum under Questions Before Acting.</p>` : prose(String(item.text || "").replace(ID_RE, ""), null);
    $("#sheet-body").innerHTML = `<h2 id="sheet-title">${esc(li.dataset.title)}</h2><div class="prose">${body}</div>
      <p class="sheet-note">This is the step's output as it came back${state.replaying ? "" : " while the rest of the run continues"}. The memorandum adds its sources and integrity checks.</p>`;
    $("#sheet-body").scrollTop = 0;
    showSheet(li);
    $("#sheet-close").focus({ preventScroll: true });
  }

  // ------------------------------------------------- the challenge ---
  // The advisor argues against its own synthesis before it advises. This card shows
  // that happen: what the synthesis favoured, the case against it, and the advice after.
  const LEVEL = { revised: "Revised the lean", reversed: "Reversed the lean", refined: "Refined the lean", narrowed: "Narrowed the lean", held: "Held the lean", unchanged: "Held the lean", strengthened: "Strengthened the lean" };
  function challengeParts(pv) {
    const g2 = pv.gate2, g3 = pv.gate3, g4 = pv.gate4;
    const out = {};
    if (g2) {
      const ss = sentencesOf(g2.text);
      const found = [...ss].reverse().find((x) => /\b(leans?|favou?rs?|recommends?|on balance|best course|points? toward)\b/i.test(x) && x.length < 320);
      out.before = found || summary(g2.text, 260);
      out.beforeLabel = found ? "Before the challenge" : "The analyses weighed together";
    }
    if (g3) {
      // The dissent usually opens by restating what the synthesis favoured; that is the
      // clearest "before". The rest of its opening paragraph is the case against.
      const ss = sentencesOf(firstPara(g3.text));
      if (ss.length > 1 && /\b(synthesis|analyses|advisor)\b/i.test(ss[0]) && /\b(leans?|favou?rs?|recommends?|toward)\b/i.test(ss[0])) {
        out.before = ss[0];
        out.beforeLabel = "Before the challenge";
        out.against = summary(ss.slice(1).join(" "), 380);
      } else out.against = summary(firstPara(g3.text), 380);
    }
    if (g3 && g3.claims) out.claims = g3.claims;
    if (g4 && g4.lean) {
      const lean = g4.lean, meta = lean.metadata || {};
      out.after = lean.lean || summary(g4.text, 300);
      const effect = String(lean.dissent_effect || meta.dissent_effect || "");
      const lvl = (meta.dissent_effect_level || effect.split(/[\s.,;:-]/)[0] || "").toLowerCase();
      out.level = lvl;
      out.changed = /^(revised|reversed|changed)$/.test(lvl) || /^yes/i.test(meta.dissent_changed_lean || "");
      const fav = effect.match(/\b(?:synthesis|analys[ie]s|advisor)\s+(?:had\s+)?(?:favou?red|leaned toward|leaned|recommended)\s+([^.]+)\./i);
      if (fav && out.beforeLabel !== "Before the challenge") { out.before = `The synthesis favored ${fav[1].trim()}.`; out.beforeLabel = "Before the challenge"; }
      // strike the old position only when we actually have one to strike
      out.changed = out.changed && out.beforeLabel === "Before the challenge";
      const why = effect.replace(/^\s*\w+\s*[-:–—]\s*/, "").split(/(?<=[.!?])\s+/).filter((x) => !/favou?red|leaned/i.test(x)).join(" ");
      out.why = why.length > 260 ? why.slice(0, 260).replace(/\s+\S*$/, "") + "…" : why;
    }
    return out;
  }
  function challengeHTML(c, { idPrefix = "ch" } = {}) {
    const row = (key, label, text, extra = "") => `<div class="ch-row ${key}" id="${idPrefix}-${key}"${text ? "" : " hidden"}>
      <p class="ch-label">${label}</p><p class="ch-text">${esc(text || "")}</p>${extra}</div>`;
    return `<header class="challenge-head"><span class="glyph red" aria-hidden="true">${ICONS.dissent}</span>
        <div><h2>The challenge</h2><p class="ch-status" id="${idPrefix}-status">The advisor argues against its own synthesis before it advises.</p></div>
        <span class="verdict${c.changed ? " changed" : ""}" id="${idPrefix}-verdict"${c.level ? "" : " hidden"}>${esc(LEVEL[c.level] || (c.level ? cap(c.level) + " the lean" : ""))}</span></header>
      <div class="ch-rows">
        ${row("before", c.beforeLabel || "Before the challenge", c.before)}
        ${row("against", c.claims ? `The case against · tests ${c.claims} claim${c.claims === 1 ? "" : "s"}` : "The case against", c.against)}
        ${row("after", "After the challenge", c.after, `<p class="ch-why" id="${idPrefix}-why"${c.why ? "" : " hidden"}>${esc(c.why || "")}</p>`)}
      </div>`;
  }
  function resetChallenge() {
    const card = $("#challenge");
    card.innerHTML = challengeHTML({});
    card.hidden = true;
    card.classList.remove("resolved", "changed");
    $("#progress-done").hidden = true;
    state.challengeKey = "";
  }
  function updateChallenge(pv) {
    state.progressPreviews = pv;
    const c = challengeParts(pv);
    const key = ["before", "against", "after"].filter((k) => c[k]).join("|");
    if (!c.before || key === state.challengeKey) return;
    state.challengeKey = key;
    const card = $("#challenge");
    card.hidden = false;
    const setRow = (k, text, label) => {
      const r = $(`#ch-${k}`);
      if (!text) return;
      r.querySelector(".ch-text").textContent = text;
      if (label) r.querySelector(".ch-label").textContent = label;
      if (r.hidden) { r.hidden = false; r.classList.add("arrive"); }
    };
    setRow("before", c.before, c.beforeLabel);
    setRow("against", c.against, c.claims ? `The case against · tests ${c.claims} claim${c.claims === 1 ? "" : "s"}` : null);
    const status = $("#ch-status");
    if (!c.against) status.textContent = "Building the strongest case against the synthesis…";
    else if (!c.after) status.textContent = "Weighing the case against before forming the advice…";
    if (c.after) {
      setRow("after", c.after);
      if (c.why) { $("#ch-why").textContent = c.why; $("#ch-why").hidden = false; }
      status.textContent = c.changed ? "The challenge changed the advice." : "The advice after the challenge.";
      const v = $("#ch-verdict");
      v.textContent = LEVEL[c.level] || (c.level ? cap(c.level) + " the lean" : "");
      v.hidden = !c.level;
      card.classList.add("resolved");
      card.classList.toggle("changed", !!c.changed);
    }
    if (!reducedMotion() && card.dataset.seen !== "1") { card.dataset.seen = "1"; card.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
  }

  function progressDone(open) {
    const box = $("#progress-done");
    box.hidden = false;
    state.openMemo = open;
    $("#open-memo").focus({ preventScroll: true });
  }

  // ------------------------------------------------------- replay ---
  // Replays a saved run on the progress screen, sped up, with the saved texts:
  // the way to show the live experience in a demo without waiting three minutes.
  const DIM_SECTION = [2, 3, 4, 5, 6, 7, 8, 14];
  function stopReplay() { clearInterval(state.replayTimer); state.replaying = false; }
  function replayRun(memo, origin) {
    clearInterval(state.poll);
    stopReplay();
    const sec = (n) => sectionBy(memo, n)?.text || "";
    const order = [0, 6, 2, 1, 5, 3, 7, 4];                 // finish order, as in a parallel run
    const dimsDone = order.map((i, k) => [DIMENSIONS[i], 2.4 + k * 0.62 + (k % 3) * 0.18]);
    const gateStart = [7.9, 9.6, 12.4, 17.2, 20.6];
    const end = 22.4;
    const events = [];
    for (const [label, t] of dimsDone) events.push({ t, label: `Analyzed: ${label}`, key: label, value: { text: sec(DIM_SECTION[DIMENSIONS.indexOf(label)]) } });
    GATES.forEach(([raw], i) => events.push({ t: gateStart[i], label: raw }));
    events.push({ t: gateStart[1], key: "gate1", value: { text: sec(1) } });
    events.push({ t: gateStart[2], key: "gate2", value: { text: sec(9) } });
    events.push({ t: gateStart[3], key: "gate3", value: { text: sec(11), claims: memo.challenged_claims.length } });
    events.push({ t: gateStart[4], key: "gate4", value: { text: sec(10), lean: memo.lean } });
    events.push({ t: end, key: "questions", value: { count: memo.questions.length } });
    events.sort((a, b) => a.t - b.t);

    state.replaying = true;
    $("#progress-mode").textContent = "Replay of a saved run · sped up";
    $("#progress-error").hidden = true;
    buildSteps();
    show("progress");
    window.scrollTo(0, 0);
    const speed = 1, t0 = performance.now();
    const tick = () => {
      const t = (performance.now() - t0) / 1000 * speed;
      const snap = { status: t >= end ? "done" : "running", steps: [], previews: {}, total: 13, elapsed: t * 8.5 };
      for (const e of events) {
        if (e.t > t) break;
        if (e.label) snap.steps.push({ label: e.label, t: e.t * 8.5 });
        if (e.key) snap.previews[e.key] = e.value;
      }
      renderProgress(snap);
      if (snap.status === "done") {
        clearInterval(state.replayTimer);
        state.replaying = false;
        progressDone(() => renderMemo(memo, { origin }));
      }
    };
    tick();
    state.replayTimer = setInterval(tick, 120);
  }

  // ------------------------------------------------------------ prose ---
  function inline(text, cites) {
    let h = esc(text);
    // keep a citation chip on the same line as the word before it
    h = h.replace(/(\S+)\s*\[([a-z][a-z0-9]*(?:-[a-z0-9]+){2,})\]/g, (_, w, id) => `<span class="nw">${w}${citeChip(id, cites)}</span>`);
    h = h.replace(ID_RE, (_, id) => citeChip(id, cites));
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,;:]|$)/g, "$1<em>$2</em>");
    return h;
  }

  function citeChip(id, cites) {
    if (!cites) return "";
    if (!cites.map.has(id)) cites.map.set(id, cites.map.size + 1);
    const n = cites.map.get(id);
    const known = state.memo && state.memo.sources[id];
    return `<button type="button" class="cite${known ? "" : " unknown"}" data-source="${esc(id)}" aria-label="Source ${n}${known ? ": " + esc(known.citation) : ", not in the knowledge base"}">${n}</button>`;
  }

  function leadIn(html) {
    // "Evidence offered. The strongest item..." -> bold the short lead phrase.
    const m = html.match(/^([A-Z][^.<>]{2,48}\.)(\s)/);
    if (m && m[1].split(/\s+/).length <= 6) return `<span class="lead-in">${m[1]}</span>${html.slice(m[1].length)}`;
    return html;
  }

  function prose(text, cites) {
    const out = [];
    const blocks = String(text || "").replace(/\r/g, "").split(/\n\s*\n/);
    for (const block of blocks) {
      const lines = block.split("\n").filter((l) => l.trim());
      let i = 0;
      while (i < lines.length) {
        const line = lines[i];
        const ul = /^\s*[-*•]\s+/;
        const ol = /^\s*(\d+)[.)]\s+/;
        if (/^\s*#{1,4}\s+/.test(line) || /^\s*\*\*[^*]+\*\*:?\s*$/.test(line)) {
          out.push(`<h3>${inline(line.replace(/^\s*#{1,4}\s+/, "").replace(/^\s*\*\*|\*\*:?\s*$/g, ""), cites)}</h3>`);
          i++;
        } else if (ul.test(line)) {
          const items = [];
          while (i < lines.length && ul.test(lines[i])) items.push(lines[i++].replace(ul, ""));
          out.push(`<ul>${items.map((x) => `<li>${inline(x, cites)}</li>`).join("")}</ul>`);
        } else if (ol.test(line)) {
          const start = Number(line.match(ol)[1]);
          const items = [];
          while (i < lines.length && ol.test(lines[i])) {
            let item = lines[i++].replace(ol, "");
            while (i < lines.length && !ol.test(lines[i]) && !ul.test(lines[i])) item += " " + lines[i++].trim();
            items.push(item);
          }
          if (items.length === 1 && items[0].split(/\s+/).length <= 8 && !/[.?!:;]$/.test(items[0].trim())) {
            out.push(`<h3>${inline(items[0], cites)}</h3>`);   // "1. What to record now" is a heading
          } else {
            out.push(`<ol start="${start}">${items.map((x) => `<li>${leadIn(inline(x, cites))}</li>`).join("")}</ol>`);
          }
        } else {
          const para = [];
          while (i < lines.length && !ul.test(lines[i]) && !ol.test(lines[i])) para.push(lines[i++].trim());
          out.push(`<p>${inline(para.join(" "), cites)}</p>`);
        }
      }
    }
    return out.join("");
  }

  // ------------------------------------------------------------- memo ---
  function sectionBy(memo, n) { return memo.sections.find((s) => s.number === n); }

  function sourcesBlock(section, cites) {
    const ids = [...section.cited];
    for (const id of cites.map.keys()) if (!ids.includes(id)) ids.push(id);
    for (const id of ids) if (!cites.map.has(id)) cites.map.set(id, cites.map.size + 1);
    const row = (id) => {
      const s = state.memo.sources[id];
      const n = cites.map.get(id);
      if (!s) return `<li><button type="button" class="source-row" data-source="${esc(id)}"><span class="k">${n ?? ""}</span><span class="c">${esc(id)} <span>· not in the knowledge base</span></span><span class="meta">check</span></button></li>`;
      return `<li><button type="button" class="source-row" data-source="${esc(id)}"><span class="k">${n ?? ""}</span><span class="c">${esc(s.citation)} <span>· ${esc(s.tradition)}</span></span><span class="meta">${esc(s.kind)}</span></button></li>`;
    };
    const offered = section.offered.filter((id) => !cites.map.has(id));
    if (!ids.length && !offered.length) return "";
    return `<div class="sources">
      <p class="mini-title">Sources</p>
      ${ids.length ? `<ul class="source-list">${ids.map(row).join("")}</ul>` : '<p class="muted small">No sources cited in this section.</p>'}
      ${offered.length ? `<details class="offered"><summary>${offered.length} more offered to the model but not used</summary>
        <ul class="source-list">${offered.map((id) => row(id)).join("")}</ul></details>` : ""}
      ${section.limits ? `<p class="limits">Limits of this section: ${esc(section.limits)}</p>` : ""}
    </div>`;
  }

  function sectionCard(section, inner, extraHead = "") {
    return `<section class="section" id="sec-${section.key}" data-n="${section.number}" aria-labelledby="h-${section.key}">
      <div class="section-head"><span class="glyph ${GLYPH[section.number]?.[1] || "gray"}" aria-hidden="true">${ICONS[GLYPH[section.number]?.[0]] || ""}</span><h2 id="h-${section.key}">${esc(section.title)}</h2><span class="num">Element ${section.number} of 14${extraHead}</span></div>
      ${inner}
    </section>`;
  }

  function standardSection(section) {
    const cites = { map: new Map() };
    const html = `<div class="prose">${prose(section.text, cites)}</div>`;
    return sectionCard(section, html + sourcesBlock(section, cites));
  }

  function leanSection(memo, section) {
    const lean = memo.lean || {};
    const cites = { map: new Map() };
    let html = "";
    if (lean.lean) {
      if (lean.dissent_effect) {
        const eff = lean.dissent_effect.replace(/^\s*(reversed|revised|refined|unchanged)\s*[-:,.]+\s*/i, (_, w) => `**${cap(w)}.** `).replace(/\*\* ([a-z])/, (m, c) => `** ${c.toUpperCase()}`);
        html += `<p class="mini-title">Effect of the dissenting case</p><div class="prose">${prose(eff, cites)}</div>`;
      }
      if (lean.reasoning) html += `<p class="mini-title" style="margin-top:24px">Reasoning</p><div class="prose">${prose(lean.reasoning, cites)}</div>`;
    } else {
      html = `<div class="prose">${prose(section.text, cites)}</div>`;
    }
    return sectionCard(section, html + sourcesBlock(section, cites));
  }

  function dissentSection(memo, section) {
    const cites = { map: new Map() };
    const text = section.text.split(/\n\s*CHALLENGED CLAIMS:?/i)[0];
    let html = `<div class="prose">${prose(text, cites)}</div>`;
    if (memo.challenged_claims.length) {
      html += `<p class="mini-title" style="margin-top:28px">Claims the dissent tests</p><div class="claims">${memo.challenged_claims.map((c) => `
        <div class="claim"><p>${inline(c.claim, cites)}</p><dl>
          <dt>Wrong if</dt><dd>${inline(c.wrong_if, cites)}</dd>
          <dt>Would settle it</dt><dd>${inline(c.would_settle_it, cites)}</dd></dl></div>`).join("")}</div>`;
    }
    return sectionCard(section, html + sourcesBlock(section, cites));
  }

  function questionsSection(memo, section) {
    const groups = new Map();
    for (const q of memo.questions) {
      if (!groups.has(q.source)) groups.set(q.source, []);
      groups.get(q.source).push(q.question);
    }
    let html = "";
    if (groups.size) {
      for (const [src, qs] of groups) {
        html += `<div class="q-group"><p class="q-source">From ${esc(src)}</p><ul class="q-list">${qs.map((q) => `<li><span>${esc(q)}</span></li>`).join("")}</ul></div>`;
      }
    } else {
      html += `<div class="prose">${prose(section.text, null)}</div>`;
    }
    html += `<div class="q-group"><p class="q-source">Always asked</p><ul class="q-list">${STANDING.map((q) => `<li><span>${esc(q)}</span></li>`).join("")}</ul></div>`;
    const errs = Object.entries(memo.dimension_errors || {});
    if (memo.integrity.length || errs.length) {
      html += `<div class="checks" id="integrity"><strong>Integrity checks: ${memo.integrity.length + errs.length} item${memo.integrity.length + errs.length === 1 ? "" : "s"} to look at</strong>
        <ul>${memo.integrity.map((f) => `<li>${esc(f.where)}: ${esc(f.kind)}: ${f.values.map(esc).join(", ")}</li>`).join("")}
        ${errs.map(([d, e]) => `<li>${esc(d)}: the analysis failed (${esc(e)})</li>`).join("")}</ul>
        <p class="muted small" style="margin:10px 0 0">Automatic checks, no model involved. A flag is a prompt to check, not proof of an error.</p></div>`;
    } else {
      html += `<div class="checks clean" id="integrity"><strong>Integrity checks: nothing flagged.</strong> <span class="muted">Quotations, figures, citations and directive wording were checked automatically.</span></div>`;
    }
    return sectionCard(section, html);
  }

  function decisionSection(memo, section, runId) {
    let html;
    const d = memo.human_decision;
    if (d) {
      html = `<div class="decision-done"><strong>Recorded by the decision-maker</strong><dl>
        <dt>Decision</dt><dd>${esc(d.decision)}</dd><dt>Decision-maker</dt><dd>${esc(d.decision_maker)}</dd>
        <dt>Date</dt><dd>${esc(d.date_decided)}</dd><dt>Rationale</dt><dd>${esc(d.rationale)}</dd></dl></div>`;
    } else if (runId) {
      html = `<p class="muted" style="margin-top:0">This record is yours. The advisor does not write it, and you remain accountable for the decision.</p>
        <form class="decision-form" id="decision-form">
          <div><label for="d-decision">Decision actually made</label><textarea id="d-decision" rows="3" required></textarea></div>
          <div class="row"><div><label for="d-maker">Decision-maker (name and role)</label><input id="d-maker" required></div>
            <div><label for="d-date">Date decided</label><input id="d-date" type="date" value="${new Date().toISOString().slice(0, 10)}"></div></div>
          <div><label for="d-rationale">Rationale, including any departure from the advisory lean</label><textarea id="d-rationale" rows="3"></textarea></div>
          <div><button class="btn primary" type="submit">Save to the memorandum</button></div>
          <p class="form-error" id="decision-error" role="alert" hidden></p>
        </form>`;
    } else {
      html = `<p class="muted" style="margin-top:0">Filled in by the decision-maker, never by the advisor. Recording a decision is available for runs made in this session.</p>`;
    }
    if (memo.prior_view) html += `<p class="mini-title" style="margin-top:24px">Your view before reading the advice</p><div class="prior">${esc(memo.prior_view)}</div>`;
    return sectionCard(section, html);
  }

  function reflectionSection(memo, section) {
    const cites = { map: new Map() };
    const tpl = (section.body.split("[To be completed by the decision-maker after")[1] || "");
    let html = `<p class="muted" style="margin-top:0">A plan prepared before the decision, for reviewing it once the outcome is known.</p><div class="prose">${prose(section.text, cites)}</div>`;
    html += sourcesBlock(section, cites);
    if (tpl) html += `<p class="mini-title" style="margin-top:24px">After the outcome is known</p><div class="template">${esc(tpl.replace(/^[^\]]*\]\s*/, "").replace(/^\s+/gm, "").trim())}</div>`;
    return sectionCard(section, html);
  }

  function heroCard(memo) {
    const lean = memo.lean || {};
    const meta = lean.metadata || {};
    const leanText = lean.lean || (sectionBy(memo, 10)?.text || "").split(/\n\s*\n/)[0];
    const conf = meta.confidence || (lean.confidence || "").split(/[\s.,;:-]/)[0];
    const effect = meta.dissent_effect_level || (lean.dissent_effect || "").split(/[\s.,;:-]/)[0];
    const flags = memo.integrity.length + Object.keys(memo.dimension_errors || {}).length;
    const nSources = Object.keys(memo.sources).length;
    let confRest = (lean.confidence || "").replace(/^\s*\w+\s*[-:,.]?\s*/, "");
    confRest = confRest.charAt(0).toUpperCase() + confRest.slice(1);
    const cites = { map: new Map() };
    return `<section class="hero platter" id="sec-advice" aria-labelledby="advice-title">
      <div class="hero-head"><span class="glyph blue" aria-hidden="true">${ICONS.lean}</span><div><h2 id="advice-title">Advisory lean</h2><p class="hero-sub">Advice for the decision-maker, not a decision</p></div></div>
      <p class="lean-text">${inline(leanText, null)}</p>
      <ul class="facts">
        ${conf ? `<li class="fact"><span>Confidence</span> <b>${esc(cap(conf))}</b></li>` : ""}
        ${effect ? `<li class="fact"><span>Dissent</span> <b>${esc(cap(effect))} the lean</b></li>` : ""}
        <li><button type="button" class="fact ${flags ? "warn" : "ok"}" data-jump="integrity">${flags ? `<b>${flags}</b> integrity flag${flags === 1 ? "" : "s"}` : "No integrity flags"}</button></li>
        <li class="fact"><b>${nSources}</b> sources</li>
      </ul>
      <div class="hero-cols"${confRest || (lean.would_change_items || []).length || memo.prior_view ? "" : " hidden"}>
        ${confRest ? `<div><h3>Why this confidence</h3><div class="prose">${prose(confRest, cites)}</div></div>` : ""}
        ${(lean.would_change_items || []).length ? `<div><h3>What would change this lean</h3><ol class="change-list">${lean.would_change_items.map((x) => `<li><span>${inline(x, null)}</span></li>`).join("")}</ol></div>` : ""}
        ${memo.prior_view ? `<div><h3>Your view before the advice</h3><div class="prior">${esc(memo.prior_view)}</div></div>` : ""}
      </div>
    </section>`;
  }
  const cap = (s) => String(s).charAt(0).toUpperCase() + String(s).slice(1).toLowerCase();

  // ------------------------------------------------------------ brief ---
  // Version 2: the one-page Aristotle Brief (advisor/brief.py). The recommended
  // direction and the case against it first, then the ranked issues, then what to
  // ask and what would change the advice; the lens-by-lens analysis is one click away.
  const LENS_GLYPH = {
    evidence: ["evidence", "teal", "Evidence and Uncertainty"], alternatives: ["alternatives", "green", "Alternatives"],
    stakeholders: ["stakeholders", "orange", "Stakeholders"], virtues_character: ["virtues", "yellow", "Virtues and Character"],
    moral_wisdom_counsel: ["moral", "brown", "Moral and Wisdom Counsel"], bias_audit: ["bias", "pink", "Bias Audit"],
    ai_analytics_audit: ["ai", "cyan", "AI and Analytics Audit"], reflection_learning: ["reflect", "green", "Reflection and Learning"],
  };
  const EFFECT = { holds: "The advice held up", refined: "Refined by the challenge", revised: "Revised by the challenge" };
  const cited = (text, cites) => esc(String(text || "")).replace(ID_RE, (_, id) => citeChip(id, cites));
  const lensGlyph = (key, small) => {
    const [ic, col] = LENS_GLYPH[key] || ["lean", "gray"];
    return `<span class="glyph ${col}${small ? " sm" : ""}" aria-hidden="true">${ICONS[ic] || ICONS.lean}</span>`;
  };

  function briefText(b) {
    const ch = b.challenge || {}, lean = b.lean || {};
    const L = ["ARISTOTLE BRIEF (advice, not a decision)", `Generated ${b.generated_date || ""}`, "", "THE DECISION", b.decision || "", "",
      "RECOMMENDED DIRECTION", `${ch.lean_after || lean.direction || ""} (confidence: ${ch.confidence_after || lean.confidence || "not stated"})`, ""];
    if (ch.against) L.push("THE STRONGEST CASE AGAINST", ch.against, `Effect on the advice: ${ch.effect || ""}. ${ch.what_changed || ""}`, "");
    L.push("ISSUES THAT MATTER MOST", ...(b.issues || []).map((i, n) => `${n + 1}. ${i.title}: ${i.why}`), "");
    L.push("QUESTIONS BEFORE ACTING", ...(b.questions || []).map((q) => `- ${q}`), "");
    if ((lean.would_change || []).length) L.push("WHAT WOULD CHANGE THIS ADVICE", ...lean.would_change.map((w) => `- ${w}`), "");
    if ((b.unknowns || []).length) L.push("WHAT IS NOT KNOWN", ...b.unknowns.map((u) => `- ${u}`), "");
    if ((b.tensions || []).length) L.push("TENSIONS", ...b.tensions.map((t) => `- ${t}`), "");
    L.push("FULL ANALYSIS");
    for (const [k, [, , label]] of Object.entries(LENS_GLYPH)) if (b.lenses?.[k]) L.push(label.toUpperCase(), b.lenses[k], "");
    return L.join("\n").trim() + "\n";
  }

  function renderBrief(payload, { runId = null, origin = "run" } = {}) {
    state.memo = payload;          // the source sheet and citations read state.memo.sources
    state.runId = runId;
    const b = payload.brief, ch = b.challenge || {}, lean = b.lean || {};
    const cites = { map: new Map() };
    const date = b.generated_date ? new Date(b.generated_date + "T12:00:00").toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "";
    const originLabel = origin === "file" ? "Opened from file" : payload.is_demo ? "Demo run" : "Live run";
    const finalLean = ch.lean_after || lean.direction || "";
    const conf = ch.confidence_after || lean.confidence || "";
    const changed = ch.effect === "revised" || ch.effect === "refined";
    const issues = b.issues || [];
    const issueLi = (i, n) => `<li class="issue">${lensGlyph(i.lens, true)}<div><p class="issue-title"><span class="n">${n + 1}</span>${esc(i.title)}</p>
      <p class="issue-why">${cited(i.why, cites)}${(i.sources || []).map((id) => citeChip(id, cites)).join("")}</p></div></li>`;
    const list = (items) => `<ul class="b-list">${items.map((x) => `<li>${cited(x, cites)}</li>`).join("")}</ul>`;
    const scenParas = b.scenario.split(/\n\s*\n/).map((p) => `<p>${esc(p)}</p>`).join("");

    let html = `<header class="brief-head">
      <p class="eyebrow">Aristotle brief · advice, not a decision</p>
      <h1 class="title" id="brief-title">${esc(b.decision || titleFrom({ scenario: b.scenario }))}</h1>
      <p class="memo-meta">${date ? esc(date) + " · " : ""}${esc(originLabel)}${payload.usage?.estimated_cost_usd ? ` · $${payload.usage.estimated_cost_usd.toFixed(2)}` : ""}</p>
      <div class="brief-actions">
        <button class="btn secondary" type="button" id="b-dl-txt">Download text</button>
        <button class="btn ghost" type="button" id="b-dl-json">Save file</button>
        <button class="btn ghost" type="button" id="b-print">Print</button>
        <button class="btn ghost" type="button" id="b-full">Run the full memorandum</button>
      </div>
    </header>`;
    if (payload.is_demo) html += `<div class="banner warn" role="note"><span><strong>Demo mode.</strong> This shows the shape of a brief with placeholder text; it is not an analysis of your decision. Choose the live model to run it for real.</span></div>`;
    if (payload.usage && payload.usage.truncated_calls) html += `<div class="banner warn" role="note"><span><strong>Part of the analysis was cut off</strong> at the output limit. Run it again before relying on it.</span></div>`;
    if ((b.problems || []).length) html += `<div class="banner warn" role="note"><span>${b.problems.map(esc).join(" ")}</span></div>`;

    html += `<section class="window b-card b-lean" aria-labelledby="b-lean-h">
      <div class="b-head">${`<span class="glyph blue" aria-hidden="true">${ICONS.lean}</span>`}<h2 id="b-lean-h">Recommended direction</h2>
        <span class="b-pills">${conf ? `<span class="fact">Confidence <b>${esc(conf)}</b></span>` : ""}${ch.effect ? `<span class="fact${changed ? " ok" : ""}">${esc(EFFECT[ch.effect] || ch.effect)}</span>` : ""}</span></div>
      <p class="b-lean-text">${cited(finalLean, cites)}</p>
      ${changed && lean.direction && lean.direction !== finalLean ? `<p class="b-before"><span class="mini-title">Before the challenge</span><s>${cited(lean.direction, cites)}</s></p>` : ""}
      ${lean.why_confidence ? `<p class="muted b-why">${cited(lean.why_confidence, cites)}</p>` : ""}
    </section>`;

    if (ch.against) html += `<section class="window b-card" aria-labelledby="b-against-h">
      <div class="b-head"><span class="glyph red" aria-hidden="true">${ICONS.dissent}</span><h2 id="b-against-h">The strongest case against</h2></div>
      <p class="b-text">${cited(ch.against, cites)}</p>
      ${(ch.claims_tested || []).length ? `<p class="mini-title">Claims the advice rests on</p>${list(ch.claims_tested)}` : ""}
      ${ch.what_changed ? `<p class="muted">${cited(ch.what_changed, cites)}</p>` : ""}
    </section>`;

    html += `<section class="window b-card" aria-labelledby="b-issues-h">
      <div class="b-head"><span class="glyph indigo" aria-hidden="true">${ICONS.questions || ICONS.lean}</span><h2 id="b-issues-h">Issues that matter most</h2><span class="num">${issues.length} found</span></div>
      <ol class="issues">${issues.slice(0, 5).map(issueLi).join("")}</ol>
      ${issues.length > 5 ? `<details class="b-more"><summary>${issues.length - 5} more issue${issues.length - 5 === 1 ? "" : "s"}</summary><ol class="issues">${issues.slice(5).map((i, n) => issueLi(i, n + 5)).join("")}</ol></details>` : ""}
    </section>`;

    const small = [["Questions before acting", b.questions], ["What would change this advice", lean.would_change],
                   ["What is not known", b.unknowns], ["Tensions", b.tensions]].filter(([, xs]) => (xs || []).length);
    if (small.length) html += `<div class="b-grid">${small.map(([t, xs]) => `<section class="window b-card b-small"><h2 class="b-h3">${esc(t)}</h2>${list(xs)}</section>`).join("")}</div>`;

    const lensKeys = Object.keys(LENS_GLYPH).filter((k) => b.lenses?.[k]);
    if (lensKeys.length) html += `<details class="window b-card b-full"><summary><h2 class="b-h3">The full analysis, lens by lens</h2></summary>
      ${lensKeys.map((k) => `<div class="b-lens"><div class="b-head">${lensGlyph(k)}<h3>${esc(LENS_GLYPH[k][2])}</h3></div><p>${cited(b.lenses[k], cites)}</p></div>`).join("")}
    </details>`;

    const hd = b.human_decision;
    html += `<section class="window b-card" aria-labelledby="b-record-h"><div class="b-head"><span class="glyph gray" aria-hidden="true">${ICONS.record || ICONS.lean}</span><h2 id="b-record-h">Your decision</h2></div>`;
    if (hd) html += `<div class="decision-done"><strong>Recorded by the decision-maker</strong><dl><dt>Decision</dt><dd>${esc(hd.decision)}</dd><dt>Decision-maker</dt><dd>${esc(hd.decision_maker)}</dd><dt>Date</dt><dd>${esc(hd.date_decided)}</dd><dt>Rationale</dt><dd>${esc(hd.rationale)}</dd></dl></div>`;
    else if (runId) html += `<p class="muted" style="margin-top:0">This record is yours. The advisor does not write it, and you remain accountable for the decision.</p>
      <form class="decision-form" id="b-decision-form">
        <div><label for="bd-decision">Decision actually made</label><textarea id="bd-decision" rows="2" required></textarea></div>
        <div class="row"><div><label for="bd-maker">Decision-maker (name and role)</label><input id="bd-maker" required></div>
          <div><label for="bd-date">Date decided</label><input id="bd-date" type="date" value="${new Date().toISOString().slice(0, 10)}"></div></div>
        <div><label for="bd-rationale">Rationale, including any departure from the advice</label><textarea id="bd-rationale" rows="2"></textarea></div>
        <div><button class="btn primary" type="submit">Save to the brief</button></div>
        <p class="form-error" id="bd-error" role="alert" hidden></p>
      </form>`;
    else html += `<p class="muted" style="margin-top:0">Recording a decision is available for briefs made in this session.</p>`;
    if (b.prior_view) html += `<p class="mini-title" style="margin-top:20px">Your view before reading the advice</p><div class="prior">${esc(b.prior_view)}</div>`;
    html += `</section>`;

    html += `<details class="b-scenario"><summary>The decision as you described it</summary><div class="scenario">${scenParas}</div></details>`;
    if (payload.integrity?.length) html += `<p class="muted small b-flags">Integrity checks flagged ${payload.integrity.reduce((n, f) => n + f.values.length, 0)} item(s): ${payload.integrity.map((f) => `${esc(f.kind)} (${f.values.map(esc).join("; ")})`).join(" · ")}</p>`;
    html += `<p class="muted small b-foot">Version 2 brief: one analysis through eight lenses and one challenge, grounded in ${(b.sources_offered || []).length} sources from the knowledge base. It advises; you decide.</p>`;

    $("#brief").innerHTML = html;
    $("#b-dl-txt").addEventListener("click", () => runId ? (location.href = `/api/runs/${runId}/brief.txt`) : download("aristotle_brief.txt", briefText(b), "text/plain"));
    $("#b-dl-json").addEventListener("click", () => runId ? (location.href = `/api/runs/${runId}/brief.json`) : download("aristotle_brief.json", JSON.stringify(payload.raw, null, 2), "application/json"));
    $("#b-print").addEventListener("click", () => window.print());
    $("#b-full").addEventListener("click", () => {
      location.hash = "";
      $("#scenario").value = b.scenario; wordCount();
      const full = $('input[name="kind"][value="full"]'); full.checked = true; updateRunCopy();
      setTimeout(() => { $("#run-btn").scrollIntoView({ block: "center" }); $("#run-btn").focus({ preventScroll: true }); toast("Ready to run the full memorandum on the same decision"); }, 200);
    });
    const form = $("#b-decision-form");
    if (form) form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const err = $("#bd-error"); err.hidden = true;
      try {
        const snap = await api(`/api/runs/${runId}/decision`, { method: "POST", body: {
          decision: $("#bd-decision").value, decision_maker: $("#bd-maker").value,
          date_decided: $("#bd-date").value, rationale: $("#bd-rationale").value } });
        renderBrief(snap.brief, { runId });
        $("#b-record-h")?.scrollIntoView({ block: "center" });
        toast("Decision saved to the brief");
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    });
    show("brief");
  }

  function renderMemo(memo, { runId = null, origin = "run" } = {}) {
    state.memo = memo;
    state.runId = runId;
    const date = memo.generated_date ? new Date(memo.generated_date + "T12:00:00").toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "";
    const originLabel = origin === "example" ? "Saved example" : origin === "file" ? "Opened from file" : memo.is_demo ? "Demo run" : "Live run";
    const scenParas = memo.scenario.split(/\n\s*\n/).map((p) => `<p>${esc(p)}</p>`).join("");
    let html = `<header class="memo-head">
      <h1 class="title memo-title" id="memo-title">${esc(titleFrom(memo))}</h1>
      <p class="memo-meta">Advisory memorandum${date ? " · " + esc(date) : ""} · ${esc(originLabel)}</p>
      <div class="scenario clamped" id="scenario-text">${scenParas}</div>
      <button class="link" type="button" id="scenario-toggle">Show the full decision</button>
    </header>`;
    if (memo.is_demo) html += `<div class="banner warn" role="note"><span><strong>Demo mode.</strong> The text below is placeholder output that shows the structure only; it is not an analysis of your decision. Choose Live to run the real advisor${state.examples.length ? `, or <button type="button" class="link" data-example="${esc(state.examples[0].id)}">open a saved real memorandum</button>` : ""}.</span></div>`;
    if (memo.usage && memo.usage.truncated_calls) html += `<div class="banner warn" role="note"><span><strong>${memo.usage.truncated_calls} section(s) were cut off</strong> at the output limit. Rerun before relying on them.</span></div>`;
    html += heroCard(memo);

    const builders = {
      10: (s) => leanSection(memo, s), 11: (s) => dissentSection(memo, s), 12: (s) => questionsSection(memo, s),
      13: (s) => decisionSection(memo, s, runId), 14: (s) => reflectionSection(memo, s),
    };
    let toc = `<a href="#sec-advice" data-target="sec-advice"><span class="glyph blue" aria-hidden="true">${ICONS.lean}</span><span class="label">Summary</span></a>`;
    for (const part of PARTS) {
      html += `<h2 class="group-header part">${esc(part.title)}</h2>`;
      toc += `<h3>${esc(part.title)}</h3>`;
      for (const n of part.numbers) {
        const s = sectionBy(memo, n);
        if (!s) continue;
        html += (builders[n] || standardSection)(s);
        const flagged = (n === 12 && memo.integrity.length) || memo.integrity.some((f) => f.where === s.title);
        const [ic, col] = GLYPH[n] || ["lean", "gray"];
        toc += `<a href="#sec-${s.key}" data-target="sec-${s.key}"><span class="glyph ${col}" aria-hidden="true">${ICONS[ic]}</span><span class="label">${esc(s.title)}</span>${flagged ? '<span class="dot" title="Has an integrity flag"></span>' : `<span class="n">${n}</span>`}</a>`;
      }
    }
    const u = memo.usage;
    const usage = u ? `${esc(u.model || "")} · ${u.calls} calls · ${Number(u.input_tokens).toLocaleString()} in / ${Number(u.output_tokens).toLocaleString()} out${u.estimated_cost_usd != null ? ` · about $${Number(u.estimated_cost_usd).toFixed(2)}` : ""}` : "";
    html += `<footer class="memo-foot"><div class="usage">${usage}</div><div>
      <button class="btn primary" type="button" id="present-btn">Present</button>
      <button class="btn ghost" type="button" id="replay-btn">Replay the run</button>
      <button class="btn ghost" type="button" id="dl-txt">Download text</button>
      <button class="btn ghost" type="button" id="dl-json">Download JSON</button>
      <button class="btn secondary" type="button" id="print-btn">Print</button></div></footer>`;

    stopReplay();
    $("#memo").innerHTML = html;
    $("#toc").innerHTML = toc;
    show("memo");
    wireMemo(memo, runId);
    $("#present-btn").addEventListener("click", () => present(memo));
    $("#replay-btn").addEventListener("click", () => replayRun(memo, origin));
  }

  function titleFrom(memo) {
    if (memo.raw && memo.raw.example_title) return memo.raw.example_title.split(" (")[0];
    // Skip leading headings in pasted cases (short lines with no lower-case letters, e.g. "COMPANY OVERVIEW").
    const lines = memo.scenario.trim().split(/\n+/);
    while (lines.length > 1 && lines[0].trim().length < 60 && !/[a-z]/.test(lines[0])) lines.shift();
    const first = lines.join(" ").trim().replace(/^[\s.,;:]+/, "").split(/(?<=[.?!])\s/)[0] || "Decision under review";
    if (first.length <= 72) return first;
    return first.slice(0, 72).replace(/\s+\S*$/, "") + "…";
  }

  function download(name, text, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  function memoText(raw) {
    const lines = ["ARISTOTLE PROFESSIONAL JUDGMENT ADVISORY MEMORANDUM", `Generated: ${raw.generated_date || ""}`, "", "Decision scenario under review:", raw.scenario.trim(), "", "=".repeat(72), ""];
    for (const s of raw.sections) { const h = `${s.number}. ${s.title}`; lines.push(h, "-".repeat(h.length), s.body.trim(), ""); }
    return lines.join("\n");
  }

  function wireMemo(memo, runId) {
    $("#scenario-toggle").addEventListener("click", (e) => {
      const el = $("#scenario-text");
      el.classList.toggle("clamped");
      e.target.textContent = el.classList.contains("clamped") ? "Show the full decision" : "Show less";
    });
    $("#dl-txt").addEventListener("click", () => runId ? (location.href = `/api/runs/${runId}/memo.txt`) : download("aristotle_memorandum.txt", memoText(memo.raw), "text/plain"));
    $("#dl-json").addEventListener("click", () => runId ? (location.href = `/api/runs/${runId}/memo.json`) : download("aristotle_memorandum.json", JSON.stringify(memo.raw, null, 2), "application/json"));
    $("#print-btn").addEventListener("click", () => window.print());
    $$("#memo [data-example]").forEach((b) => b.addEventListener("click", () => openExample(b.dataset.example)));
    $$("[data-jump]").forEach((b) => b.addEventListener("click", () => document.getElementById(b.dataset.jump)?.scrollIntoView({ behavior: "smooth", block: "center" })));
    const form = $("#decision-form");
    if (form) form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const err = $("#decision-error");
      err.hidden = true;
      try {
        const snap = await api(`/api/runs/${runId}/decision`, { method: "POST", body: {
          decision: $("#d-decision").value, decision_maker: $("#d-maker").value,
          date_decided: $("#d-date").value, rationale: $("#d-rationale").value } });
        renderMemo(snap.memo, { runId });
        document.getElementById("sec-decision")?.scrollIntoView({ block: "start" });
        toast("Decision saved to the memorandum");
      } catch (ex) { err.textContent = ex.message; err.hidden = false; }
    });
    // Contents: one highlight pill glides between entries on springs. It moves on
    // pointer-down when you choose an entry, and follows the reading position.
    const toc = $("#toc");
    const pill = document.createElement("span");
    pill.className = "toc-pill"; pill.setAttribute("aria-hidden", "true");
    toc.prepend(pill);
    const drawPill = () => { pill.style.transform = `translateY(${py.value}px)`; pill.style.height = `${ph.value}px`; };
    const py = new Spring(0, drawPill), ph = new Spring(0, drawPill);
    const links = new Map($$("#toc a").map((a) => [a.dataset.target, a]));
    let current = null, first = true;
    const moveTo = (a) => {
      if (!a || a === current) return;
      current?.classList.remove("active"); a.classList.add("active"); current = a;
      // Keep the highlighted entry in view when the list is taller than the panel
      const nav = toc, top = a.offsetTop, bottom = top + a.offsetHeight;
      if (top < nav.scrollTop || bottom > nav.scrollTop + nav.clientHeight) {
        nav.scrollTo({ top: Math.max(0, top - nav.clientHeight / 2 + a.offsetHeight / 2), behavior: reducedMotion() ? "auto" : "smooth" });
      }
      if (first) { py.set(a.offsetTop); ph.set(a.offsetHeight); pill.style.opacity = "1"; first = false; return; }
      py.to(a.offsetTop, { damping: 1, response: 0.34 }); ph.to(a.offsetHeight, { damping: 1, response: 0.34 });
    };
    $$("#toc a").forEach((a) => a.addEventListener("pointerdown", () => moveTo(a)));
    const io = new IntersectionObserver((entries) => {
      for (const en of entries) if (en.isIntersecting) moveTo(links.get(en.target.id));
    }, { rootMargin: "-80px 0px -65% 0px" });
    $$("#memo .section, #memo .hero").forEach((s) => io.observe(s));
  }

  // ------------------------------------------------------------ sheet ---
  // A floating glass sheet. One spring drives its offset x (0 = open, SHEET_D =
  // dissolved); its material, the scrim and the page behind are all derived from
  // that one value, so dragging, flicking and interrupting stay perfectly in sync.
  const SHEET_D = 200;   // distance over which the sheet forms (and dissolves when swiped)
  let sheetAnchorY = 0;
  const sheetSpring = new Spring(SHEET_D, renderSheet, 0.3);
  const sheetDrag = { on: null };

  function renderSheet(x) {
    const sheet = $("#sheet"), scrim = $("#scrim"), page = $("#main");
    const xr = x < 0 ? rubberband(x, sheet.offsetWidth) : x;   // soft edge when pulled past open
    const p = 1 - xr / SHEET_D;                     // 1 open, 0 gone; slightly >1 while rubber-banding
    sheet.style.transformOrigin = `100% ${sheetAnchorY}px`;
    materialize(sheet, Math.min(p, 1.04), { blur: 44, scaleFrom: 0.92, tx: xr });
    scrim.style.opacity = String(clamp01(p));
    if (!reducedMotion()) {
      // Dim to focus: the page recedes slightly while the sheet is up.
      const q = clamp01(p);
      page.style.transform = q > 0.001 ? `scale(${(1 - 0.014 * q).toFixed(4)})` : "";
      page.style.filter = q > 0.001 ? `saturate(${(1 - 0.25 * q).toFixed(3)})` : "";
    }
  }
  function sheetIsOpen() { return !$("#sheet").hidden && sheetSpring.target === 0; }

  function showSheet(trigger) {
    const sheet = $("#sheet"), scrim = $("#scrim"), page = $("#main");
    if (trigger && trigger.getBoundingClientRect) {
      const r = trigger.getBoundingClientRect();
      sheetAnchorY = Math.max(40, Math.min(window.innerHeight - 40, r.top + r.height / 2)) - 12;
    }
    page.style.transformOrigin = `50% ${window.scrollY + window.innerHeight / 2}px`;
    if (sheet.hidden) { sheet.hidden = false; scrim.hidden = false; sheetSpring.set(SHEET_D); }
    scrim.style.pointerEvents = ""; sheet.style.pointerEvents = "";
    sheetSpring.to(0, { damping: 1, response: 0.38 });     // no bounce: nothing was thrown
    document.body.style.overflow = "hidden";
  }

  function closeSheet(velocity) {
    if ($("#sheet").hidden) return;
    // Never lock out input during a transition: while it dissolves, clicks reach the page.
    $("#scrim").style.pointerEvents = "none"; $("#sheet").style.pointerEvents = "none";
    sheetSpring.to(SHEET_D, {
      velocity, damping: 1, response: 0.3,
      onRest: () => {
        $("#sheet").hidden = true; $("#scrim").hidden = true;
        $("#main").style.transform = ""; $("#main").style.filter = "";
      },
    });
    document.body.style.overflow = "";
    state.lastFocus?.focus?.({ preventScroll: true });
  }

  function setupSheetDrag() {
    const sheet = $("#sheet");
    const onDown = (e) => {
      if (e.button !== 0 || e.target.closest("button, a, input, textarea, code, blockquote, dd")) return;
      if (sheet.hidden) return;
      sheetSpring.grab();                                    // catch it mid-flight
      sheet.setPointerCapture(e.pointerId);
      sheetDrag.on = { id: e.pointerId, startX: e.clientX, grabX: sheetSpring.value, hist: [{ t: e.timeStamp, x: sheetSpring.value }], moved: false };
    };
    const onMove = (e) => {
      const d = sheetDrag.on;
      if (!d || e.pointerId !== d.id) return;
      const dx = e.clientX - d.startX;
      if (!d.moved) {
        if (Math.abs(dx) < 10) return;                       // hysteresis before committing
        d.moved = true; d.startX += Math.sign(dx) * 10;          // track 1:1 from here, no jump
        sheet.classList.add("dragging");
        window.getSelection()?.removeAllRanges();
      }
      const x = d.grabX + (e.clientX - d.startX);            // 1:1, from where it was grabbed
      sheetSpring.value = x; renderSheet(x);
      d.hist.push({ t: e.timeStamp, x }); if (d.hist.length > 8) d.hist.shift();
    };
    const onUp = (e) => {
      const d = sheetDrag.on;
      if (!d || e.pointerId !== d.id) return;
      sheetDrag.on = null;
      sheet.classList.remove("dragging");
      if (!d.moved) { sheetSpring.to(sheetSpring.target); return; }
      const v = velocityOf(d.hist, e.timeStamp);
      const x = sheetSpring.value;
      if (x + project(v) > SHEET_D * 0.5) closeSheet(v);
      else sheetSpring.to(0, { velocity: v, damping: Math.abs(v) > 300 ? 0.8 : 1, response: 0.3 }); // bounce only after a throw
    };
    sheet.addEventListener("pointerdown", onDown);
    sheet.addEventListener("pointermove", onMove);
    sheet.addEventListener("pointerup", onUp);
    sheet.addEventListener("pointercancel", onUp);
  }

  function sourceHTML(id) {
    const s = state.memo?.sources[id];
    if (!s) return { kind: "Unknown source", html: `<h2 id="sheet-title">${esc(id)}</h2><p class="loc">This id is not in the knowledge base. The integrity check flags citations like this; treat the claim it supports as unsourced.</p>` };
    const ok = /primary|checked|person/i.test(s.status);
    const unverified = /not verified/i.test(s.status);
    const loc = s.citation !== s.title ? (s.citation.startsWith(s.title) ? s.citation.slice(s.title.length).replace(/^[,\s]+/, "") : s.citation) : "";
    return {
      kind: `${s.tradition} · ${s.kind}`, ok, unverified, loc, s,
      html: `<h2 id="sheet-title">${esc(s.title)}</h2>${loc ? `<p class="loc">${esc(loc)}</p>` : ""}
        <div class="badges"><span class="badge ${ok ? "ok" : unverified ? "" : "warn"}">${esc(s.status)}</span></div>
        <blockquote class="source-text">${esc(s.text)}</blockquote>
        <dl>${s.edition ? `<dt>Edition</dt><dd>${esc(s.edition)}</dd>` : ""}
          <dt>Source id</dt><dd><code>${esc(s.id)}</code></dd>
          ${s.url ? `<dt>Link</dt><dd><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.url)}</a></dd>` : ""}</dl>
        <p class="sheet-note">This is the text the advisor was given. A citation shows what the model referenced; it does not prove the model represented the source accurately. Swipe the sheet to the right or press Esc to close it.</p>`,
    };
  }

  function openSource(id, trigger) {
    hidePeek(true);
    state.lastFocus = trigger || document.activeElement;
    const { kind, html } = sourceHTML(id);
    $("#sheet-kind").textContent = kind;
    $("#sheet-body").innerHTML = html;
    $("#sheet-body").scrollTop = 0;
    showSheet(trigger);
    $("#sheet-close").focus({ preventScroll: true });
  }

  // ------------------------------------------------------------- peek ---
  // Hovering a citation previews its source in a small glass card that grows out
  // of the citation; moving to another citation glides the card there.
  const peek = { el: null, p: null, x: null, y: null, cur: null, timer: 0, hideTimer: 0, px: 0, py: 0, origin: "50% 100%" };
  function renderPeek() {
    materialize(peek.el, peek.p.value, { blur: 34, scaleFrom: 0.86, tx: peek.x.value, ty: peek.y.value });
  }
  function setupPeek() {
    peek.el = $("#peek");
    peek.p = new Spring(0, renderPeek, 0.002);
    peek.x = new Spring(0, renderPeek, 0.3);
    peek.y = new Spring(0, renderPeek, 0.3);
    document.addEventListener("pointerover", (e) => {
      if (e.pointerType !== "mouse") return;
      const chip = e.target.closest(".cite");
      if (!chip || chip === peek.cur) return;
      clearTimeout(peek.hideTimer);
      clearTimeout(peek.timer);
      const visible = peek.p.target === 1;
      peek.timer = setTimeout(() => showPeek(chip), visible ? 0 : 160);   // glide at once if already showing
    });
    document.addEventListener("pointerout", (e) => {
      if (!e.target.closest || !e.target.closest(".cite")) return;
      if (e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest(".cite")) return;
      clearTimeout(peek.timer);
      peek.hideTimer = setTimeout(() => hidePeek(), 90);
    });
    window.addEventListener("scroll", () => hidePeek(true), { passive: true });
  }
  function showPeek(chip) {
    if (!$("#sheet").hidden) return;
    const s = state.memo?.sources[chip.dataset.source];
    const el = peek.el;
    el.innerHTML = s
      ? `<p class="peek-kind">${esc(s.tradition)} · ${esc(s.kind)}</p><p class="peek-title">${esc(s.citation)}</p><p class="peek-status ${/primary|checked|person/i.test(s.status) ? "ok" : ""}">${esc(s.status)}</p><p class="peek-hint">Click for the full source</p>`
      : `<p class="peek-title">Not in the knowledge base</p><p class="peek-hint">Click for details</p>`;
    el.hidden = false;
    const r = chip.getBoundingClientRect();
    const w = el.offsetWidth, h = el.offsetHeight;
    let left = r.left + r.width / 2 - w / 2;
    left = Math.max(12, Math.min(window.innerWidth - w - 12, left));
    const above = r.top - h - 10 > 64;
    const top = above ? r.top - h - 10 : r.bottom + 10;
    el.style.transformOrigin = `${r.left + r.width / 2 - left}px ${above ? h : 0}px`;
    const first = peek.p.value < 0.02;
    peek.cur = chip;
    if (first) { peek.x.set(left); peek.y.set(top + (above ? 6 : -6)); }
    peek.x.to(left, { damping: 1, response: 0.3 });
    peek.y.to(top, { damping: 1, response: 0.3 });
    peek.p.to(1, { damping: 1, response: 0.3 });
  }
  function hidePeek(now) {
    if (!peek.el) return;
    clearTimeout(peek.timer);
    peek.cur = null;
    if (now) { peek.p.set(0); peek.el.hidden = true; return; }
    peek.p.to(0, { damping: 1, response: 0.24, onRest: () => { peek.el.hidden = true; } });
  }

  // ------------------------------------------------------------- menu ---
  // Glass menu that materializes out of its button and dissolves back into it.
  let menuSpring = null;
  function setMenu(open) {
    const btn = $("#examples-btn"), pop = $("#examples-pop");
    if (!menuSpring) menuSpring = new Spring(0, (p) => materialize(pop, p, { blur: 30, scaleFrom: 0.9, ty: -6 * (1 - clamp01(p)) }), 0.002);
    btn.setAttribute("aria-expanded", String(open));
    if (open) {
      pop.hidden = false; pop.classList.remove("closed");
      menuSpring.to(1, { damping: 1, response: 0.32 });
      pop.querySelector("button")?.focus({ preventScroll: true });
    } else {
      pop.classList.add("closed");
      menuSpring.to(0, { damping: 1, response: 0.24, onRest: () => { if (pop.classList.contains("closed")) pop.hidden = true; } });
    }
  }
  const menuOpen = () => !$("#examples-pop").classList.contains("closed");

  // ---------------------------------------------------------- loaders ---
  async function openExample(id) {
    if (menuOpen()) setMenu(false);
    try { renderMemo(await api(`/api/examples/${id}`), { origin: "example" }); location.hash = `#/example/${id}`; }
    catch (e) { toast(e.message); }
  }

  function setupChrome() {
    $("#brand").addEventListener("click", () => { location.hash = ""; });
    $("#new-btn").addEventListener("click", () => { location.hash = ""; });
    const btn = $("#examples-btn"), pop = $("#examples-pop");
    pop.hidden = true;
    btn.addEventListener("click", (e) => { e.stopPropagation(); setMenu(!menuOpen()); });
    pop.addEventListener("click", (e) => e.stopPropagation());
    document.addEventListener("click", () => { if (menuOpen()) setMenu(false); });
    // A real button, so the file picker is reachable by keyboard (a label is not)
    $("#open-btn").addEventListener("click", () => $("#file-input").click());
    $("#file-input").addEventListener("change", async (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (!f) return;
      try {
        const data = JSON.parse(await f.text());
        const view = await api("/api/view", { method: "POST", body: data });
        if (view.kind === "brief") renderBrief(view, { origin: "file" }); else renderMemo(view, { origin: "file" });
        location.hash = "#/file";
      } catch (ex) { toast(ex instanceof SyntaxError ? "That file is not valid JSON." : ex.message); }
    });
    document.addEventListener("click", (e) => {
      const t = e.target.closest("[data-source]");
      if (t) openSource(t.dataset.source, t);
    });
    $("#sheet-close").addEventListener("click", () => closeSheet());
    const pview = $("#view-progress");
    pview.addEventListener("click", (e) => { const li = e.target.closest(".step.has-preview"); if (li) openPreview(li); });
    pview.addEventListener("keydown", (e) => {
      const li = e.target.closest(".step.has-preview");
      if (li && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openPreview(li); }
    });
    $("#open-memo").addEventListener("click", () => state.openMemo && state.openMemo());
    setupPresent();
    $("#scrim").addEventListener("click", () => closeSheet());
    setupSheetDrag();
    setupPeek();
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (sheetIsOpen()) closeSheet();
      else if (menuOpen()) { setMenu(false); btn.focus(); }
      else hidePeek();
    });
    // Scroll-edge effect: the bar's edge appears only when content is under it.
    const bar = $("#bar");
    const onScroll = () => bar.classList.toggle("scrolled", window.scrollY > 4);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    window.addEventListener("hashchange", route);
    // In-page links (the contents list, "Skip to content") scroll to their target
    // instead of changing the address: the router reads any other hash as "go home"
    document.addEventListener("click", (e) => {
      const a = e.target.closest && e.target.closest('a[href^="#"]');
      if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey) return;
      const h = a.getAttribute("href");
      if (h === "#" || h.startsWith("#/")) return;
      const el = document.getElementById(h.slice(1));
      if (!el) return;
      e.preventDefault();
      el.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "start" });
      if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "-1");
      el.focus({ preventScroll: true });
    });
  }

  function renderExamples() {
    if (!state.examples.length) { $("#examples-menu").hidden = true; return; }
    $("#examples-pop").innerHTML = state.examples.map((x) => `<button type="button" role="menuitem" data-example="${esc(x.id)}">${esc(x.title)}<span class="muted">Saved run · free to open</span></button>`).join("");
    $("#example-cards").innerHTML = state.examples.map((x) => {
      const [title, note] = x.title.split(" (");
      return `<button type="button" class="example-card" data-example="${esc(x.id)}">
        <span class="tags"><span class="tag">Saved live run</span>${note ? `<span class="tag">${esc(cap(note.replace(/\)$/, "").split(", ").pop()))}</span>` : ""}</span>
        <strong>${esc(title)}</strong><span>All 14 elements, every source, free to open.</span>
        <span class="open">Open memorandum <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M3 8h9M8.5 4.5L12 8l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span></button>`;
    }).join("");
    $("#examples-strip").hidden = false;
    $$("[data-example]").forEach((b) => b.addEventListener("click", () => openExample(b.dataset.example)));
  }

  // ------------------------------------------------- presentation ---
  // A guided walk through one memorandum, one idea per slide, for presenting it.
  // Arrow keys, space or a click move on; Esc leaves; F toggles full screen.
  function slidesFor(memo) {
    const sec = (n) => sectionBy(memo, n);
    const lean = memo.lean || {};
    const meta = lean.metadata || {};
    const title = titleFrom(memo);
    const date = memo.generated_date ? new Date(memo.generated_date + "T12:00:00").toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "";
    const logo = state.config?.logo ? `<img class="present-logo" src="${esc(state.config.logo)}" alt="New York University">` : "";
    const d = (i) => `style="--d:${i}"`;
    const slides = [];

    slides.push({ cls: "title", html: `${logo ? `<div class="reveal" ${d(0)}>${logo}</div>` : ""}
      <p class="kicker reveal" ${d(1)}>Aristotle · Professional Judgment Advisor</p>
      <h1 class="reveal" ${d(2)}>${esc(title)}</h1>
      <p class="sub reveal" ${d(3)}>Advisory memorandum${date ? " · " + esc(date) : ""}</p>` });

    const scen = memo.scenario.split(/\n\s*\n/).filter((x) => x.trim());
    let scenText = "";
    for (const p of scen) { if ((scenText + p).length > 900) break; scenText += `<p>${esc(p)}</p>`; }
    if (!scenText) scenText = `<p>${esc(summary(scen[0] || memo.scenario, 900))}</p>`;
    slides.push({ html: `<p class="kicker reveal" ${d(0)}>The decision</p>
      <div class="slide-card window reveal scen" ${d(1)}>${scenText}</div>` });

    slides.push({ html: `<p class="kicker reveal" ${d(0)}>How it works</p>
      <h2 class="reveal" ${d(1)}>Eight analyses, four gates, one human decision</h2>
      <div class="slide-demo reveal" ${d(2)} data-demo></div>
      <div class="flow reveal" ${d(2)} data-demo-fallback>
        <div class="flow-col"><p class="flow-label">Analyses, run separately</p><div class="flow-dims">${DIMENSIONS.map((x, i) => `<span class="flow-chip" style="--d:${3 + i * 0.4}">${esc(x)}</span>`).join("")}</div></div>
        <div class="flow-arrow" aria-hidden="true"></div>
        <div class="flow-col"><p class="flow-label">Gates, in order</p><ol class="flow-gates">
          <li><b>1</b> Frame the decision</li><li><b>2</b> Weigh the analyses</li><li class="red"><b>3</b> Argue the other side</li><li><b>4</b> Form a lean</li></ol></div>
        <div class="flow-arrow" aria-hidden="true"></div>
        <div class="flow-col you"><p class="flow-label">Then</p><p class="flow-you">Questions before acting</p><p class="flow-you strong">You decide</p></div>
      </div>` });

    const cards = DIMENSIONS.map((label, i) => {
      const n = DIM_SECTION[i], s = sec(n);
      if (!s) return "";
      const [icn] = GLYPH[n] || ["lean"];
      return `<div class="dim-card window reveal" ${d(1 + i * 0.5)}><div class="dim-head"><span class="glyph ${(GLYPH[n] || [])[1] || ""}" aria-hidden="true">${ICONS[icn]}</span><h3>${esc(s.title)}</h3></div><p>${esc(summary(s.text, 170))}</p></div>`;
    }).join("");
    slides.push({ cls: "dense", html: `<p class="kicker reveal" ${d(0)}>What the analyses found</p><div class="dim-grid">${cards}</div>` });

    const ds = sec(11);
    const pv = { gate2: { text: sec(9)?.text || "" }, gate3: { text: ds?.text || "", claims: memo.challenged_claims.length }, gate4: { text: sec(10)?.text || "", lean } };
    const c = challengeParts(pv);
    if (ds) {
      const claims = memo.challenged_claims.slice(0, 2);
      slides.push({ html: `<p class="kicker red reveal" ${d(0)}>The strongest dissenting case</p>
        <blockquote class="big-quote reveal" ${d(1)}>${esc(c.against || summary(firstPara(ds.text), 420))}</blockquote>
        ${claims.length ? `<div class="claim-row">${claims.map((c, i) => `<div class="slide-claim reveal" ${d(2 + i)}><p class="ch-label">Claim tested</p><p>${esc(plain(c.claim))}</p><p class="ch-label">Wrong if</p><p class="muted">${esc(plain(c.wrong_if))}</p></div>`).join("")}</div>` : ""}` });
    }

    if (c.after) slides.push({ cls: "challenge-slide", html: `<section class="challenge window resolved${c.changed ? " changed" : ""} reveal" ${d(0)}>${challengeHTML(c, { idPrefix: "pch" })}</section>` });

    const conf = meta.confidence || (lean.confidence || "").split(/[\s.,;:-]/)[0];
    slides.push({ html: `<p class="kicker reveal" ${d(0)}>Advisory lean · advice, not a decision</p>
      <p class="lean-big reveal" ${d(1)}>${esc(plain(lean.lean || summary(sec(10)?.text || "", 400)))}</p>
      ${conf ? `<p class="reveal" ${d(2)}><span class="pill">Confidence <b>${esc(cap(conf))}</b></span></p>` : ""}
      ${(lean.would_change_items || []).length ? `<div class="slide-card window reveal" ${d(3)}><p class="ch-label">What would change this lean</p><ol>${lean.would_change_items.slice(0, 3).map((x) => `<li>${esc(plain(x))}</li>`).join("")}</ol></div>` : ""}` });

    if (memo.questions.length) {
      slides.push({ html: `<p class="kicker reveal" ${d(0)}>Questions before acting</p>
        <ul class="q-slide">${memo.questions.slice(0, 4).map((q, i) => `<li class="reveal" ${d(1 + i * 0.6)}><span class="q-mark" aria-hidden="true">?</span><span>${esc(q.question)}<small>From ${esc(q.source)}</small></span></li>`).join("")}</ul>` });
    }

    const srcs = Object.values(memo.sources || {});
    if (srcs.length) {
      const by = new Map();
      for (const x of srcs) by.set(x.tradition, (by.get(x.tradition) || 0) + 1);
      const rows = [...by].sort((a, b) => b[1] - a[1]).slice(0, 6);
      const max = rows[0][1];
      const flags = memo.integrity.length + Object.keys(memo.dimension_errors || {}).length;
      slides.push({ html: `<p class="kicker reveal" ${d(0)}>Traceable to its sources</p>
        <div class="stat-row reveal" ${d(1)}><div><b>${srcs.length}</b><span>sources cited or offered</span></div><div><b>${by.size}</b><span>traditions</span></div><div><b>${flags}</b><span>integrity flag${flags === 1 ? "" : "s"} raised</span></div></div>
        <div class="slide-card window reveal" ${d(2)}><div class="bars">${rows.map(([t, n], i) => `<div class="bar-row"><span>${esc(t)}</span><span class="bar-track"><span class="bar-fill" style="--w:${(n / max * 100).toFixed(1)}%;--d:${3 + i * 0.4}"></span></span><b>${n}</b></div>`).join("")}</div>
        <p class="muted small">Every citation in the memorandum opens the exact text the advisor was given.</p></div>` });
    }

    const hd = memo.human_decision;
    slides.push({ cls: "title end", html: `<p class="kicker reveal" ${d(0)}>The advisor illuminates</p>
      <h1 class="reveal" ${d(1)}>You decide.</h1>
      <p class="sub reveal" ${d(2)}>${hd ? `Decided by ${esc(hd.decision_maker || "the decision-maker")}: ${esc(hd.decision)}` : "The decision, who made it and why are recorded in the memorandum, and reviewed later against what happened."}</p>
      ${logo ? `<div class="reveal" ${d(3)}>${logo}</div>` : ""}` });
    return slides;
  }

  const deck = { i: 0, n: 0, open: false };
  function present(memo) {
    hidePeek(true);
    if (sheetIsOpen()) closeSheet();
    const slides = slidesFor(memo);
    deck.n = slides.length;
    deck.i = 0;
    deck.open = true;
    deck.lastFocus = document.activeElement;
    $("#present-stage").innerHTML = slides.map((sl, i) => `<section class="slide ${sl.cls || ""}" aria-roledescription="slide" aria-label="${i + 1} of ${slides.length}"><div class="slide-inner">${sl.html}</div></section>`).join("");
    $("#present-dots").innerHTML = slides.map((_, i) => `<button type="button" class="dot" aria-label="Slide ${i + 1}" data-go="${i}"></button>`).join("");
    const slot = $("#present-stage [data-demo]");
    deck.unmountDemo = slot ? mountDemo(slot) : null;
    if (deck.unmountDemo) $("#present-stage [data-demo-fallback]").remove();
    else slot?.remove();
    $("#present").hidden = false;
    document.body.style.overflow = "hidden";
    for (const el of [$("#main"), $("#bar")]) el.inert = true;      // the page behind is out of reach
    goSlide(0, true);
    $("#present-next").focus({ preventScroll: true });
  }
  function goSlide(i, instant) {
    deck.i = Math.max(0, Math.min(deck.n - 1, i));
    $$("#present-stage .slide").forEach((el, k) => {
      el.classList.toggle("current", k === deck.i);
      el.classList.toggle("past", k < deck.i);
      el.setAttribute("aria-hidden", k === deck.i ? "false" : "true");
      el.inert = k !== deck.i;
    });
    $$("#present-dots .dot").forEach((el, k) => el.classList.toggle("on", k === deck.i));
    $("#present-count").textContent = `${deck.i + 1} / ${deck.n}`;
    $("#present-prev").disabled = deck.i === 0;
    $("#present-next").disabled = deck.i === deck.n - 1;
    if (instant) $("#present-stage").classList.add("instant"), requestAnimationFrame(() => requestAnimationFrame(() => $("#present-stage").classList.remove("instant")));
  }
  function closePresent() {
    if (!deck.open) return;
    deck.open = false;
    if (document.fullscreenElement) document.exitFullscreen?.();
    $("#present").hidden = true;
    deck.unmountDemo?.(); deck.unmountDemo = null;
    document.body.style.overflow = "";
    for (const el of [$("#main"), $("#bar")]) el.inert = false;
    deck.lastFocus?.focus?.({ preventScroll: true });
  }
  function setupPresent() {
    $("#present-next").addEventListener("click", () => goSlide(deck.i + 1));
    $("#present-prev").addEventListener("click", () => goSlide(deck.i - 1));
    $("#present-close").addEventListener("click", closePresent);
    $("#present-full").addEventListener("click", toggleFull);
    $("#present-dots").addEventListener("click", (e) => { const b = e.target.closest("[data-go]"); if (b) goSlide(Number(b.dataset.go)); });
    $("#present-stage").addEventListener("click", (e) => { if (!e.target.closest("button, a")) goSlide(deck.i + 1); });
    let sx = null;
    $("#present-stage").addEventListener("pointerdown", (e) => { sx = e.clientX; });
    $("#present-stage").addEventListener("pointerup", (e) => {
      if (sx == null) return;
      const dx = e.clientX - sx; sx = null;
      if (Math.abs(dx) > 60) { e.stopPropagation(); goSlide(deck.i + (dx < 0 ? 1 : -1)); }
    });
    document.addEventListener("keydown", (e) => {
      if (!deck.open) return;
      const k = e.key;
      const onButton = e.target.closest && e.target.closest("button");
      if (k === "ArrowRight" || k === "PageDown" || ((k === " " || k === "Enter") && !onButton)) { e.preventDefault(); goSlide(deck.i + 1); }
      else if (["ArrowLeft", "PageUp", "Backspace"].includes(k)) { e.preventDefault(); goSlide(deck.i - 1); }
      else if (k === "Home") goSlide(0);
      else if (k === "End") goSlide(deck.n - 1);
      else if (k === "f" || k === "F") toggleFull();
      else if (k === "Escape") { e.stopImmediatePropagation(); if (!document.fullscreenElement) closePresent(); }
      else if (k === "Tab") {                                   // keep focus inside the presentation
        const f = $$("#present button:not(:disabled)").filter((x) => !x.closest("[inert]") && x.offsetParent !== null);
        if (!f.length) return;
        const i = f.indexOf(document.activeElement);
        const next = e.shiftKey ? (i <= 0 ? f.length - 1 : i - 1) : (i === f.length - 1 ? 0 : i + 1);
        e.preventDefault(); f[next].focus();
      }
    }, true);
  }
  function toggleFull() {
    if (document.fullscreenElement) document.exitFullscreen?.();
    else $("#present").requestFullscreen?.().catch(() => {});
  }

  async function route() {
    const h = location.hash;
    let m;
    if ((m = h.match(/^#\/run\/(\w+)/))) {
      if (state.runId === m[1] && state.memo && (!$("#view-memo").hidden || !$("#view-brief").hidden)) return;
      if (state.runId === m[1] && !$("#view-progress").hidden) return;
      try {
        const snap = await api(`/api/runs/${m[1]}`);
        if (snap.status === "done" && snap.kind === "brief") renderBrief(snap.brief, { runId: m[1] });
        else if (snap.status === "done") renderMemo(snap.memo, { runId: m[1] });
        else startProgress(m[1], snap.live, snap.kind);
      } catch (_) { location.hash = ""; }
    } else if ((m = h.match(/^#\/example\/([\w-]+)/))) {
      if ($("#view-memo").hidden) openExample(m[1]);
    } else if (h === "#/file") {
      if (!state.memo) location.hash = "";
    } else {
      clearInterval(state.poll);
      stopReplay();
      closePresent();
      show("compose");
    }
  }

  function setupSpecular() {
    if (window.matchMedia("(pointer: coarse)").matches) return;
    let raf = 0, last = null;
    document.addEventListener("pointermove", (e) => {
      last = e;
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        const el = last.target.closest && last.target.closest(".window, .bar-inner, .list, .example-card, .toc, .step-list, .glass");
        if (!el) return;
        const r = el.getBoundingClientRect();
        el.style.setProperty("--mx", `${((last.clientX - r.left) / r.width * 100).toFixed(1)}%`);
        el.style.setProperty("--my", `${((last.clientY - r.top) / r.height * 100).toFixed(1)}%`);
        // the rim is brightest on the side facing the pointer
        const ang = Math.atan2(last.clientX - (r.left + r.width / 2), -(last.clientY - (r.top + r.height / 2))) * 180 / Math.PI;
        el.style.setProperty("--ang", `${(ang + 180).toFixed(0)}deg`);
      });
    }, { passive: true });
  }

  // Use the official NYU logo when a copy is placed at web/static/nyu-logo.svg (or .png).
  // Show the NYU logo (web/static/nyu-logo.*) in the toolbar, with the square torch mark
  // (web/static/nyu-mark.*) on narrow screens. Without the files the violet "A" stays.
  function setupLogo(wide, square) {
    const mark = document.querySelector(".mark");
    if (!mark || !(wide || square)) return;
    const load = (src, cls, alt) => new Promise((res) => {
      if (!src) return res(null);
      const img = new Image();
      img.onload = () => res(img); img.onerror = () => res(null);
      img.className = cls; img.alt = alt; img.src = src;
    });
    Promise.all([load(wide, "logo-wide", "New York University"), load(square || wide, "logo-mark", "NYU")]).then(([w, m]) => {
      if (!w && !m) return;
      mark.replaceChildren(...[w, m].filter(Boolean));
      mark.classList.add("has-logo");
      if (!w) mark.classList.add("mark-only");
      mark.removeAttribute("aria-hidden");
      const sub = document.querySelector(".brand-sub");
      if (sub && w) sub.textContent = "Professional Judgment Advisor";
    });
  }

  // The "How it works" product demo (web/static/demo, built with stageshow). Optional:
  // the page works without it.
  function mountDemo(el, play = "loop") {
    try { return window.AristotleDemo ? window.AristotleDemo.mount(el, { play }) : null; } catch (_) { return null; }
  }

  async function init() {
    setupSpecular();
    const how = $("#how-demo");
    if (how && !mountDemo(how)) how.closest(".how").hidden = true;
    setupChrome();
    try {
      state.config = await api("/api/config");
      setupLogo(state.config.logo, state.config.logo_mark);
      setupCompose();
      state.examples = await api("/api/examples");
      renderExamples();
    } catch (e) {
      const err = $("#compose-error");
      err.textContent = "Could not reach the advisor server. Is it still running in the terminal?";
      err.hidden = false;
    }
    route();
  }

  init();
})();
