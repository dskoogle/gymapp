/* Training Hub front end. Plain JavaScript, no build step. */
"use strict";

// ------------------------------------------------------------------ basics
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v) => (v === "" || v === null || v === undefined || isNaN(Number(v)) ? null : Number(v));
const int = (v) => (num(v) === null ? null : Math.round(Number(v)));
const fmt = (v, d = 1) => (v === null || v === undefined ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d }));
const today = () => new Date().toLocaleDateString("en-CA");
const view = () => $("#view");

async function api(path, opts = {}) {
  const o = { headers: {}, ...opts };
  if (o.body && !(o.body instanceof FormData)) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(o.body); }
  const r = await fetch("/api" + path, o);
  if (r.status === 401) { location.href = "/login"; throw new Error("Signed out"); }
  if (!r.ok) {
    let msg = r.statusText;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) {}
    toast(msg, true);
    throw new Error(msg);
  }
  const ct = r.headers.get("content-type") || "";
  return ct.includes("json") ? r.json() : r.text();
}

function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (err ? " err" : ""); t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), err ? 4500 : 2200);
}

function openModal(html, onBind) {
  $("#modalCard").innerHTML = html; $("#modal").hidden = false;
  if (onBind) onBind($("#modalCard"));
}
function closeModal() { $("#modal").hidden = true; $("#modalCard").innerHTML = ""; }
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });

$("#menuBtn").addEventListener("click", () => { const d = $("#drawer"); d.hidden = !d.hidden; });
$("#drawer").addEventListener("click", () => ($("#drawer").hidden = true));

const AREA_NAMES = { weight_training: "Lift", cardiovascular: "Cardio", therapeutics: "Therapy", kpis: "KPI" };
const STATUS_TEXT = { below_min: "below min", above_max: "over max", in_range: "in range", off: "off" };
const statusBadge = (s) => `<span class="badge ${s === "in_range" ? "good" : s === "below_min" ? "warn" : s === "above_max" ? "bad" : ""}">${STATUS_TEXT[s] || s}</span>`;
const SENSATIONS = ["stiffness", "ache", "sharp", "pull", "fatigue", "burning", "numbness", "tingling", "swelling", "instability"];
const TIMINGS = { pre_session: "Before training", during_session: "During", post_session: "After", rest_day: "Rest day" };
const SIDES = ["n/a", "left", "right", "bilateral"];
const ZONES = ["", "Z1", "Z2", "Z3", "Z4", "Z5"];
const opts = (list, sel) => list.map((v) => `<option value="${esc(v)}" ${v === sel ? "selected" : ""}>${esc(v || "–")}</option>`).join("");
const optsKV = (obj, sel) => Object.entries(obj).map(([k, v]) => `<option value="${k}" ${k === sel ? "selected" : ""}>${esc(v)}</option>`).join("");
const mmss = (sec) => (sec === null || sec === undefined ? "" : `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, "0")}`);
const parseMmss = (s) => { if (!s) return null; const p = String(s).split(":"); return p.length === 2 ? int(p[0]) * 60 + int(p[1]) : int(s); };

// cached reference data
const cache = { catalog: null, categories: null, tags: null, settings: null };
async function catalog(force) { if (!cache.catalog || force) cache.catalog = await api("/catalog"); return cache.catalog; }
async function categories(force) { if (!cache.categories || force) cache.categories = await api("/categories"); return cache.categories; }
async function tags() { if (!cache.tags) cache.tags = await api("/tags"); return cache.tags; }
async function settings(force) { if (!cache.settings || force) cache.settings = await api("/settings"); return cache.settings; }

// ------------------------------------------------------------------ small charts (SVG, no libraries)
function landmarkBar(l) {
  const vals = [l.actual, l.min, l.max].filter((v) => v !== null && v !== undefined);
  const top = Math.max(1, ...vals) * 1.15;
  const pct = (v) => Math.min(100, (100 * v) / top);
  const band = l.min !== null || l.max !== null
    ? `<div class="lm-band" style="left:${pct(l.min || 0)}%;width:${pct(l.max ?? top) - pct(l.min || 0)}%"></div>` : "";
  const range = l.min !== null || l.max !== null ? `${fmt(l.min ?? 0)}–${l.max !== null ? fmt(l.max) : "∞"}` : "no target";
  return `<div class="lm"><div class="lm-head"><span>${esc(l.category || l.name)} <small>${esc(l.goal_mode || "")}</small></span>
    <span><b>${fmt(l.actual)}</b> <small>${esc(l.unit || "")} · ${range}</small> ${statusBadge(l.status)}</span></div>
    <div class="lm-track">${band}<div class="lm-fill ${l.status}" style="width:${pct(l.actual)}%"></div></div></div>`;
}

function lineChart(series, { height = 180, yLabel = "" } = {}) {
  // series: [{name, color, points:[{x: 'YYYY-MM-DD' or label, y}], dots}]
  const all = series.flatMap((s) => s.points.filter((p) => p.y !== null));
  if (!all.length) return `<div class="empty">No data yet</div>`;
  const W = 600, H = height, L = 42, R = 10, T = 10, B = 26;
  const xs = [...new Set(series.flatMap((s) => s.points.map((p) => p.x)))].sort();
  const ys = all.map((p) => p.y);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (lo === hi) { lo -= 1; hi += 1; }
  const pad = (hi - lo) * 0.1; const nonneg = lo >= 0; lo -= pad; hi += pad; if (nonneg && lo < 0) lo = 0;
  const X = (x) => L + (xs.length === 1 ? (W - L - R) / 2 : ((W - L - R) * xs.indexOf(x)) / (xs.length - 1));
  const Y = (y) => T + (H - T - B) * (1 - (y - lo) / (hi - lo));
  let g = "";
  for (let i = 0; i <= 3; i++) {
    const v = lo + ((hi - lo) * i) / 3, y = Y(v);
    g += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="#323844"/><text x="${L - 6}" y="${y + 4}" fill="#9aa4b2" font-size="11" text-anchor="end">${fmt(v, 1)}</text>`;
  }
  const step = Math.max(1, Math.ceil(xs.length / 6));
  xs.forEach((x, i) => { if (i % step === 0 || i === xs.length - 1) g += `<text x="${X(x)}" y="${H - 6}" fill="#9aa4b2" font-size="11" text-anchor="middle">${esc(String(x).slice(5))}</text>`; });
  for (const s of series) {
    const pts = s.points.filter((p) => p.y !== null);
    if (pts.length > 1 && !s.dotsOnly) g += `<polyline fill="none" stroke="${s.color}" stroke-width="2.2" points="${pts.map((p) => `${X(p.x)},${Y(p.y)}`).join(" ")}"/>`;
    if (s.dots || pts.length === 1) g += pts.map((p) => `<circle cx="${X(p.x)}" cy="${Y(p.y)}" r="3" fill="${s.color}"><title>${esc(p.x)}: ${fmt(p.y, 2)}</title></circle>`).join("");
  }
  const legend = series.length > 1 ? `<div class="legend">${series.map((s) => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join("")}</div>` : "";
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(yLabel)}">${g}</svg>${legend}`;
}

function barChart(rows, { color = "#4f9dff", height = 160, unit = "" } = {}) {
  // rows: [{label, value}]
  if (!rows.some((r) => r.value)) return `<div class="empty">No data yet</div>`;
  const W = 600, H = height, L = 8, B = 22, T = 16;
  const max = Math.max(...rows.map((r) => r.value || 0)) || 1;
  const bw = (W - L * 2) / rows.length;
  let g = "";
  rows.forEach((r, i) => {
    const h = ((H - B - T) * (r.value || 0)) / max, x = L + i * bw + bw * 0.15, y = H - B - h;
    g += `<rect x="${x}" y="${y}" width="${bw * 0.7}" height="${h}" rx="3" fill="${r.color || color}"><title>${esc(r.label)}: ${fmt(r.value)} ${unit}</title></rect>`;
    if (r.value) g += `<text x="${x + bw * 0.35}" y="${y - 3}" fill="#9aa4b2" font-size="10" text-anchor="middle">${fmt(r.value, 0)}</text>`;
    g += `<text x="${x + bw * 0.35}" y="${H - 6}" fill="#9aa4b2" font-size="10" text-anchor="middle">${esc(r.label)}</text>`;
  });
  return `<svg class="chart" viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function zoneBar(byZone) {
  const colors = { Z1: "#6b7a90", Z2: "#3ec28f", Z3: "#f2b14c", Z4: "#ef8a63", Z5: "#ef6363" };
  const total = Object.values(byZone).reduce((a, b) => a + b, 0);
  if (!total) return `<div class="empty">No cardio this week</div>`;
  const segs = Object.entries(byZone).map(([z, v]) => `<div title="${z}: ${fmt(v)} min" style="width:${(100 * v) / total}%;background:${colors[z] || "#888"}"></div>`).join("");
  return `<div style="display:flex;height:14px;border-radius:99px;overflow:hidden">${segs}</div>
    <div class="legend" style="margin-top:.35rem">${Object.entries(byZone).map(([z, v]) => `<span><i style="background:${colors[z] || "#888"}"></i>${z} ${fmt(v, 0)} min</span>`).join("")}</div>`;
}

function md(text) {
  // tiny markdown: headings, bold, lists, paragraphs
  const lines = esc(text).split("\n");
  let html = "", list = null;
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
  for (const ln of lines) {
    const m = ln.match(/^\s*([-*]|\d+\.)\s+(.*)/);
    if (m) { const t = /\d/.test(m[1]) ? "ol" : "ul"; if (list !== t) { if (list) html += `</${list}>`; html += `<${t}>`; list = t; } html += `<li>${inline(m[2])}</li>`; continue; }
    if (list) { html += `</${list}>`; list = null; }
    const h = ln.match(/^#+\s+(.*)/);
    if (h) html += `<h3>${inline(h[1])}</h3>`; else if (ln.trim()) html += `<p>${inline(ln)}</p>`;
  }
  if (list) html += `</${list}>`;
  return `<div class="md">${html}</div>`;
}

// ------------------------------------------------------------------ item picker (type-ahead + add new)
async function pickItem({ area = null, title = "Add exercise", onPick }) {
  const items = await catalog();
  let filterArea = area;
  openModal(`<div class="row between"><h3>${esc(title)}</h3><button class="small" data-x>Close</button></div>
    <input id="pickQ" placeholder="Type to search, e.g. calf, ruck, side plank" autocomplete="off">
    <div class="chips" style="margin:.5rem 0" id="pickAreas">
      ${["", "weight_training", "cardiovascular", "therapeutics"].map((a) => `<span class="chip ${a === (filterArea || "") ? "on" : ""}" data-a="${a}">${a ? AREA_NAMES[a] : "All"}</span>`).join("")}
    </div><div class="results" id="pickRes"></div>`, (el) => {
    const q = $("#pickQ", el), res = $("#pickRes", el);
    const draw = () => {
      const t = q.value.trim().toLowerCase();
      const words = t.split(/\s+/).filter(Boolean);
      const list = items.filter((i) => i.area !== "kpis" && (!filterArea || i.area === filterArea))
        .filter((i) => words.every((w) => `${i.name} ${i.category} ${i.tags.map((x) => x.name).join(" ")}`.toLowerCase().includes(w)))
        .sort((a, b) => (b.name.toLowerCase().startsWith(t) - a.name.toLowerCase().startsWith(t)) || a.name.localeCompare(b.name)).slice(0, 60);
      const exact = items.some((i) => i.name.toLowerCase() === t);
      res.innerHTML = list.map((i) => `<div class="result" data-id="${i.id}"><b>${esc(i.name)}</b> <small>${esc(i.category)} · ${AREA_NAMES[i.area]}</small></div>`).join("")
        + (t && !exact ? `<div class="result" data-new="1">+ Add <b>${esc(q.value.trim())}</b> as a new item</div>` : "")
        + (!list.length && !t ? `<div class="empty">Start typing</div>` : "");
    };
    q.addEventListener("input", draw);
    $("#pickAreas", el).addEventListener("click", (e) => { const c = e.target.closest(".chip"); if (!c) return; filterArea = c.dataset.a || null; $$(".chip", el).forEach((x) => x.classList.toggle("on", x === c)); draw(); });
    res.addEventListener("click", async (e) => {
      const r = e.target.closest(".result"); if (!r) return;
      if (r.dataset.new) { newItemForm(q.value.trim(), filterArea || "weight_training", async (item) => { closeModal(); onPick(item); }); return; }
      closeModal(); onPick(items.find((i) => i.id === Number(r.dataset.id)));
    });
    $("[data-x]", el).onclick = closeModal;
    draw(); setTimeout(() => q.focus(), 50);
  });
}

const TYPE_BY_AREA = {
  weight_training: { strength_lift: "Lift" },
  cardiovascular: { steady_cardio: "Steady cardio / run", ruck: "Ruck / loaded carry", hiit_interval: "Intervals / VO2", circuit: "Circuit / metcon" },
  therapeutics: { pt_drill: "PT drill", stretch: "Stretch / mobility" },
  kpis: { kpi_metric: "KPI metric" },
};

async function newItemForm(name, area, onDone) {
  const cats = await categories();
  const catList = (a) => cats.filter((c) => c.area === a).map((c) => `<option value="${esc(c.name)}">`).join("");
  openModal(`<h3>New item</h3>
    <label>Name</label><input id="niName" value="${esc(name)}">
    <label>Area</label><select id="niArea">${optsKV({ weight_training: "Weight training", cardiovascular: "Cardio & conditioning", therapeutics: "Therapeutics", kpis: "KPI" }, area)}</select>
    <label>Category (pick or type a new one)</label><input id="niCat" list="niCats" placeholder="e.g. Calves, Hip Mobility"><datalist id="niCats">${catList(area)}</datalist>
    <label>Type</label><select id="niType"></select>
    <div id="niUnitWrap" hidden><label>Unit</label><input id="niUnit" placeholder="lb, %, in, min"></div>
    <label class="row"><input type="checkbox" id="niBw"> Bodyweight exercise</label>
    <label class="row"><input type="checkbox" id="niUni"> One side at a time</label>
    <div class="row" style="margin-top:.8rem"><button class="primary grow" id="niSave">Save</button><button id="niCancel">Cancel</button></div>`, (el) => {
    const areaSel = $("#niArea", el), typeSel = $("#niType", el);
    const sync = () => { typeSel.innerHTML = optsKV(TYPE_BY_AREA[areaSel.value]); $("#niCats", el).innerHTML = catList(areaSel.value); $("#niUnitWrap", el).hidden = areaSel.value !== "kpis"; };
    areaSel.onchange = sync; sync();
    $("#niCancel", el).onclick = closeModal;
    $("#niSave", el).onclick = async () => {
      const body = { area_slug: areaSel.value, category_name: $("#niCat", el).value.trim() || "General", name: $("#niName", el).value.trim(),
        item_type: typeSel.value, is_bodyweight: $("#niBw", el).checked, is_unilateral: $("#niUni", el).checked, unit: $("#niUnit", el).value.trim() };
      const item = await api("/catalog", { method: "POST", body });
      await catalog(true); await categories(true);
      toast(`Added ${item.name}`); onDone(item);
    };
  });
}

// ------------------------------------------------------------------ pain form
function painForm({ title = "Log pain or discomfort", itemId = null, initial = {}, onSave }) {
  tags().then((tg) => {
    const areas = tg.filter((t) => t.kind === "joint" || t.kind === "tissue").map((t) => t.name);
    const p = { body_area: "", side: "n/a", pain_level: 3, sensation: "ache", timing: "during_session", notes: "", ...initial };
    openModal(`<h3>${esc(title)}</h3>
      <label>Where?</label><input id="pBody" list="pAreas" value="${esc(p.body_area)}" placeholder="knee, lower back, achilles..."><datalist id="pAreas">${areas.map((a) => `<option value="${esc(a)}">`).join("")}</datalist>
      <div class="grid2"><div><label>Side</label><select id="pSide">${opts(SIDES, p.side)}</select></div>
      <div><label>When</label><select id="pTiming">${optsKV(TIMINGS, p.timing)}</select></div></div>
      <label>How bad? <span class="slider-val" id="pLvlV">${p.pain_level}</span>/10</label><input type="range" min="0" max="10" id="pLvl" value="${p.pain_level}">
      <label>Feels like</label><div class="chips" id="pSens">${SENSATIONS.map((s) => `<span class="chip ${s === p.sensation ? "on" : ""}" data-s="${s}">${s}</span>`).join("")}</div>
      <label>Notes</label><input id="pNotes" value="${esc(p.notes)}">
      <p class="muted" style="font-size:.8rem">Sharp pain, numbness, tingling, swelling, instability or anything 7+ gets flagged to have it checked by a professional.</p>
      <div class="row"><button class="primary grow" id="pSave">Save</button><button id="pCancel">Cancel</button></div>`, (el) => {
      let sens = p.sensation;
      $("#pLvl", el).oninput = (e) => ($("#pLvlV", el).textContent = e.target.value);
      $("#pSens", el).onclick = (e) => { const c = e.target.closest(".chip"); if (!c) return; sens = c.dataset.s; $$("#pSens .chip", el).forEach((x) => x.classList.toggle("on", x === c)); };
      $("#pCancel", el).onclick = closeModal;
      $("#pSave", el).onclick = () => {
        const body = { body_area: $("#pBody", el).value.trim(), side: $("#pSide", el).value, pain_level: int($("#pLvl", el).value),
          sensation: sens, timing: $("#pTiming", el).value, notes: $("#pNotes", el).value, catalog_item_id: itemId };
        if (!body.body_area) return toast("Say where it hurts", true);
        closeModal(); onSave(body);
      };
    });
  });
}

// ------------------------------------------------------------------ router
const routes = [];
const route = (re, fn, title, tab) => routes.push({ re, fn, title, tab });

async function render() {
  const hash = location.hash.slice(1) || "/";
  for (const r of routes) {
    const m = hash.match(r.re);
    if (m) {
      $("#pageTitle").textContent = r.title;
      $$(".tabbar a").forEach((a) => a.classList.toggle("active", a.dataset.tab === r.tab));
      view().innerHTML = `<div class="empty">Loading…</div>`;
      view().onclick = null; view().oninput = null; view().onchange = null;
      try { await r.fn(...m.slice(1)); } catch (e) { console.error(e); view().innerHTML = `<div class="card flag">Something went wrong: ${esc(e.message)}</div>`; }
      window.scrollTo(0, 0);
      return;
    }
  }
  location.hash = "#/";
}
window.addEventListener("hashchange", render);

// ------------------------------------------------------------------ Home
function sessionRow(s) {
  const mods = [...new Set(s.modalities)].map((m) => `<span class="badge">${esc(m.replace("_", " "))}</span>`).join(" ");
  return `<a class="list-item" href="#/session/${s.id}"><span><b>${esc(s.title)}</b><br><small>${esc(s.session_date)} · ${esc(s.items.slice(0, 4).join(", "))}${s.items.length > 4 ? "…" : ""}</small></span><span>${mods}</span></a>`;
}

function painAlertCard(h) {
  return `<div class="card ${h.see_clinician ? "flag" : "warn"}"><div class="row between"><b>${esc(h.body_area)}${h.side !== "n/a" ? ` (${esc(h.side)})` : ""}</b>
    <span>${h.see_clinician ? '<span class="badge bad">get it checked</span>' : ""} <span class="badge">${h.trend}</span></span></div>
    <small>${h.reports} reports, avg ${h.avg}/10, max ${h.max}/10. Latest ${esc(h.latest.date)}: ${h.latest.level}/10 ${esc(h.latest.sensation)}</small>
    <p style="margin:.4rem 0 .2rem">${esc(h.message)}</p>
    ${h.linked_training.length ? `<small>Recent training that loads this area: ${h.linked_training.map((x) => esc(x.item)).join(", ")}</small>` : ""}</div>`;
}

route(/^\/$/, async () => {
  const t = await api("/today");
  const draft = loadDraft();
  const p = t.program;
  const flagged = t.week.landmarks.filter((l) => l.status !== "in_range" && l.status !== "off");
  view().innerHTML = `
    ${draft ? `<div class="card warn"><div class="row between"><span><b>Workout in progress</b><br><small>${esc(draft.title)} · ${draft.groups.length} exercises</small></span><a class="btn primary" href="#/log/resume">Resume</a></div></div>` : ""}
    <div class="card">
      ${p ? (p.next ? `<small>${esc(p.name)}</small><h3>Week ${p.next.week}, ${esc(p.day_name)} ${p.is_deload ? '<span class="badge accent">deload</span>' : ""}</h3>
        <div class="row"><a class="btn primary grow" href="#/log/program/${p.id}/${p.next.week}/${p.next.day}">Start this workout</a><a class="btn" href="#/program/${p.id}">View plan</a></div>`
        : `<h3>${esc(p.name)} is complete</h3><a class="btn" href="#/programs">Set up the next block</a>`)
      : `<h3>No active program</h3><p class="muted">Build one or import one from Excel, or just log freely.</p><a class="btn" href="#/programs">Programs</a>`}
      <div class="row" style="margin-top:.5rem"><a class="btn grow" href="#/log">Empty workout</a><button id="homePain">Log pain</button></div>
    </div>
    ${t.pain_alerts.length ? `<h2>Pain to watch</h2>${t.pain_alerts.map(painAlertCard).join("")}` : ""}
    <h2>This week <small>(${esc(t.week.window.start)} to ${esc(t.week.window.end)})</small></h2>
    <div class="card">
      <div class="grid3" style="text-align:center">
        <div><div class="slider-val">${fmt(t.week.sessions_per_week, 0)}</div><small>sessions</small></div>
        <div><div class="slider-val">${fmt(t.week.cardiovascular.aerobic_minutes, 0)}</div><small>cardio min</small></div>
        <div><div class="slider-val">${fmt(t.week.weight_training.volume_lb / 1000, 1)}k</div><small>lb lifted</small></div>
      </div>
      ${t.week.guardrails.map((g) => landmarkBar({ ...g, category: g.name, unit: "" })).join("")}
    </div>
    <div class="card"><div class="row between"><h3>Targets needing attention</h3><a href="#/summary">All</a></div>
      ${flagged.length ? flagged.map(landmarkBar).join("") : `<p class="muted">Everything with a target is in range.</p>`}</div>
    <h2>Recent</h2><div class="card">${t.recent_sessions.length ? t.recent_sessions.map(sessionRow).join("") : `<div class="empty">No workouts logged yet</div>`}</div>`;
  $("#homePain").onclick = () => painForm({ onSave: async (b) => { await api("/pain", { method: "POST", body: b }); toast("Saved"); render(); } });
}, "Training Hub", "home");

// ------------------------------------------------------------------ Lift area
route(/^\/lift$/, async () => {
  const [s, hist, sessions] = await Promise.all([api("/summary/weekly"), api("/summary/history?weeks=8"), api("/sessions?area=weight_training&limit=8")]);
  const lms = s.landmarks.filter((l) => l.area === "weight_training");
  view().innerHTML = `
    <div class="row"><a class="btn primary grow" href="#/log?area=weight_training">Log lifting</a><a class="btn" href="#/programs">Programs</a></div>
    <h2>Sets per muscle this week</h2>
    <div class="card"><small class="muted">Secondary muscles count as part sets (e.g. bench press gives triceps half a set). Bands show each muscle's min–max for its goal mode. Change targets in <a href="#/summary">Weekly summary</a>.</small>
      ${lms.map(landmarkBar).join("") || `<div class="empty">No lifting yet this week</div>`}</div>
    <h2>Weekly volume (lb lifted)</h2>
    <div class="card">${barChart(hist.map((h) => ({ label: h.week_start.slice(5), value: h.volume_lb })), { unit: "lb" })}</div>
    <h2>Working sets per week</h2>
    <div class="card">${barChart(hist.map((h) => ({ label: h.week_start.slice(5), value: h.working_sets })), { color: "#3ec28f" })}</div>
    <h2>Check a lift</h2><div class="card"><button class="block" id="liftLook">Search an exercise for its history and next target</button><div id="liftRec"></div></div>
    <h2>Recent lifting</h2><div class="card">${sessions.sessions.map(sessionRow).join("") || `<div class="empty">None yet</div>`}</div>`;
  $("#liftLook").onclick = () => pickItem({ area: "weight_training", title: "Check a lift", onPick: (i) => showRec(i, $("#liftRec")) });
}, "Weight Training", "lift");

async function showRec(item, el) {
  const r = await api(`/recommendations/${item.id}`);
  const table = r.rep_table && Object.keys(r.rep_table).length
    ? `<table class="data"><tr><th>Reps</th>${Object.keys(r.rep_table).map((k) => `<th class="num">${k}</th>`).join("")}</tr><tr><td>Weight</td>${Object.values(r.rep_table).map((v) => `<td class="num">${fmt(v)}</td>`).join("")}</tr></table>` : "";
  el.innerHTML = `<h3 style="margin-top:.7rem">${esc(item.name)}</h3>
    <p class="${r.flag ? "rec flag" : ""}">${esc(r.message)}</p>
    ${r.estimated_1rm ? `<small>Estimated 1-rep max: <b>${fmt(r.estimated_1rm)}</b> lb. Suggested weights by rep target (5% safety margin):</small>${table}` : ""}
    ${r.last && r.last.sets ? `<small>Last time (${esc(r.last.date)}): ${r.last.sets.map((x) => `${fmt(x.weight)}×${x.reps}${x.rpe ? ` @${x.rpe}` : ""}`).join(", ")}</small>` : ""}
    ${r.weekly ? `<small>This week ${fmt(r.weekly.this_week_miles)} mi of ${esc(item.category)}; last week ${fmt(r.weekly.last_week_miles)} mi${r.weekly.this_week_cap ? `; cap ${fmt(r.weekly.this_week_cap)} mi` : ""}.</small>` : ""}`;
}

// ------------------------------------------------------------------ Cardio area
route(/^\/cardio$/, async () => {
  const [s, hist, sessions] = await Promise.all([api("/summary/weekly"), api("/summary/history?weeks=8"), api("/sessions?area=cardiovascular&limit=8")]);
  const c = s.cardiovascular;
  const lms = s.landmarks.filter((l) => l.area === "cardiovascular");
  view().innerHTML = `
    <div class="row"><a class="btn primary grow" href="#/log?area=cardiovascular">Log cardio</a><a class="btn" href="#/data">Import Strava</a></div>
    <h2>This week</h2>
    <div class="card">
      <div class="grid3" style="text-align:center">
        <div><div class="slider-val">${fmt(c.aerobic_minutes, 0)}</div><small>total min</small></div>
        <div><div class="slider-val">${fmt(c.high_intensity_share_pct, 0)}%</div><small>zone 4–5 share</small></div>
        <div><div class="slider-val">${fmt(c.impact_load, 0)}</div><small>impact load</small></div>
      </div>
      <h3 style="margin-top:.8rem">Time in each heart-rate zone</h3>${zoneBar(c.minutes_by_zone)}
      ${s.guardrails.map((g) => landmarkBar({ ...g, category: g.name, unit: "" })).join("")}
      <p class="muted" style="font-size:.8rem">Training load weighs minutes by zone (engine). Impact load weighs miles by how hard each activity is on joints, plus pack weight (legs and feet). Your engine can be fresh while your joints are near their cap.</p>
    </div>
    <h2>Weekly targets</h2><div class="card">${lms.map(landmarkBar).join("") || `<div class="empty">No cardio yet this week</div>`}</div>
    <h2>Last 8 weeks</h2>
    <div class="card">${lineChart([
      { name: "Total cardio min", color: "#4f9dff", points: hist.map((h) => ({ x: h.week_start, y: h.aerobic_min })), dots: true },
      { name: "Zone 4–5 min", color: "#ef6363", points: hist.map((h) => ({ x: h.week_start, y: h.hi_min })), dots: true }])}</div>
    <div class="card">${lineChart([
      { name: "Running miles", color: "#3ec28f", points: hist.map((h) => ({ x: h.week_start, y: h.run_miles })), dots: true },
      { name: "Impact load", color: "#f2b14c", points: hist.map((h) => ({ x: h.week_start, y: h.impact_load })), dots: true }])}</div>
    <h2>Next session</h2><div class="card"><button class="block" id="cLook">Pick an activity for its next target</button><div id="cRec"></div></div>
    <h2>Recent cardio</h2><div class="card">${sessions.sessions.map(sessionRow).join("") || `<div class="empty">None yet</div>`}</div>`;
  $("#cLook").onclick = () => pickItem({ area: "cardiovascular", title: "Pick an activity", onPick: (i) => showRec(i, $("#cRec")) });
}, "Cardio & Conditioning", "cardio");

// ------------------------------------------------------------------ Therapy area
route(/^\/therapy$/, async () => {
  const [pain, s, list, items] = await Promise.all([api("/pain/analysis?days=28"), api("/summary/weekly"), api("/pain?days=30"), catalog()]);
  const lms = s.landmarks.filter((l) => l.area === "therapeutics");
  const drills = items.filter((i) => i.area === "therapeutics");
  view().innerHTML = `
    <div class="row"><a class="btn primary grow" href="#/log?area=therapeutics">Log stretching / PT</a><button id="tPain">Log pain</button></div>
    <h2>Pain hotspots <small>(last 28 days)</small></h2>
    ${pain.hotspots.length ? pain.hotspots.map(painAlertCard).join("") : `<div class="card empty">No pain logged. Use “Log pain” any time, or flag pain on any set while logging.</div>`}
    <h2>Therapy sessions this week</h2><div class="card">${lms.map(landmarkBar).join("") || `<div class="empty">None yet</div>`}</div>
    <h2>Drills & stretches</h2><div class="card">${drills.map((d) => `<div class="list-item"><span><b>${esc(d.name)}</b><br><small>${esc(d.category)} · ${esc(d.tags.filter((t) => t.kind !== "equipment").map((t) => t.name).join(", "))}</small></span><button class="small" data-rec="${d.id}">Guidance</button></div><div id="tr${d.id}"></div>`).join("")}</div>
    <h2>Pain log</h2><div class="card">${list.map((p) => `<div class="list-item"><span>${esc(p.report_date)} · <b>${esc(p.body_area)}</b> ${p.side !== "n/a" ? esc(p.side) : ""} · ${p.pain_level}/10 ${esc(p.sensation)}<br><small>${esc(TIMINGS[p.timing] || p.timing)}${p.item ? " · " + esc(p.item) : ""}${p.notes ? " · " + esc(p.notes) : ""}</small></span><button class="small danger" data-delpain="${p.id}">Delete</button></div>`).join("") || `<div class="empty">Nothing logged</div>`}</div>`;
  $("#tPain").onclick = () => painForm({ onSave: async (b) => { await api("/pain", { method: "POST", body: b }); toast("Saved"); render(); } });
  view().onclick = async (e) => {
    const r = e.target.closest("[data-rec]");
    if (r) { const it = drills.find((d) => d.id === Number(r.dataset.rec)); const box = $(`#tr${it.id}`); box.className = "card"; showRec(it, box); }
    const d = e.target.closest("[data-delpain]");
    if (d && confirm("Delete this pain entry?")) { await api(`/pain/${d.dataset.delpain}`, { method: "DELETE" }); render(); }
  };
}, "Therapeutics", "therapy");

// ------------------------------------------------------------------ KPIs
route(/^\/kpis$/, async () => {
  const list = await api("/kpis");
  view().innerHTML = `
    <div class="row"><button class="primary grow" id="kAdd">Add a measurement</button><button id="kNew">New KPI</button></div>
    ${list.map((k) => `<a class="card row between" href="#/kpi/${k.item_id}" style="color:inherit"><span><b>${esc(k.name)}</b><br><small>${esc(k.category)} · ${k.count} readings</small></span>
      <span style="text-align:right">${k.latest ? `<span class="slider-val">${fmt(k.latest.value, 2)}</span> <small>${esc(k.unit)}</small><br><small>7-day avg ${fmt(k.latest.avg7, 2)}${k.change_28d !== null ? ` · 28d ${k.change_28d > 0 ? "+" : ""}${fmt(k.change_28d, 2)}` : ""}</small>` : `<small>no data</small>`}</span></a>`).join("")}
    <p class="muted" style="font-size:.8rem">Have past weigh-ins in a spreadsheet? Bulk import them in <a href="#/data">Excel &amp; imports</a>.</p>`;
  $("#kAdd").onclick = () => kpiForm(list);
  $("#kNew").onclick = () => newItemForm("", "kpis", () => render());
}, "KPIs", "kpis");

function kpiForm(list, preset) {
  openModal(`<h3>Add a measurement</h3>
    <label>Metric</label><select id="kItem">${list.map((k) => `<option value="${k.item_id}" ${k.item_id === preset ? "selected" : ""}>${esc(k.name)} (${esc(k.unit)})</option>`).join("")}</select>
    <div class="grid2"><div><label>Value</label><input id="kVal" inputmode="decimal"></div><div><label>Date</label><input type="date" id="kDate" value="${today()}"></div></div>
    <label>Notes</label><input id="kNotes">
    <div class="row" style="margin-top:.7rem"><button class="primary grow" id="kSave">Save</button><button id="kCancel">Cancel</button></div>`, (el) => {
    $("#kCancel", el).onclick = closeModal;
    $("#kSave", el).onclick = async () => {
      const v = num($("#kVal", el).value); if (v === null) return toast("Enter a number", true);
      await api("/kpis", { method: "POST", body: { catalog_item_id: Number($("#kItem", el).value), value: v, measured_date: $("#kDate", el).value, notes: $("#kNotes", el).value } });
      closeModal(); toast("Saved"); render();
    };
    setTimeout(() => $("#kVal", el).focus(), 50);
  });
}

route(/^\/kpi\/(\d+)$/, async (id) => {
  const [s, list] = await Promise.all([api(`/kpis/${id}`), api("/kpis")]);
  view().innerHTML = `<div class="row between"><h2>${esc(s.name)} <small>${esc(s.unit)}</small></h2><button class="primary" id="kAdd">Add</button></div>
    <div class="card">${lineChart([{ name: "Reading", color: "#9aa4b2", points: s.points.map((p) => ({ x: p.date, y: p.value })), dots: true, dotsOnly: true },
      { name: "7-day average", color: "#4f9dff", points: s.points.map((p) => ({ x: p.date, y: p.avg7 })) }])}
      <small class="muted">The 7-day average smooths out day-to-day water and food swings.</small></div>
    <div class="card"><table class="data"><tr><th>Date</th><th class="num">Value</th><th class="num">7d avg</th><th></th></tr>
    ${s.points.slice().reverse().map((p) => `<tr><td>${esc(p.date)}</td><td class="num">${fmt(p.value, 2)}</td><td class="num">${fmt(p.avg7, 2)}</td><td><button class="small danger" data-del="${p.id}">×</button></td></tr>`).join("")}</table></div>`;
  $("#kAdd").onclick = () => kpiForm(list, Number(id));
  view().onclick = async (e) => { const d = e.target.closest("[data-del]"); if (d && confirm("Delete this reading?")) { await api(`/kpis/entry/${d.dataset.del}`, { method: "DELETE" }); render(); } };
}, "KPI", "kpis");

// ------------------------------------------------------------------ Workout logger (Strong-style)
const DRAFT_KEY = "th_draft_v2";
const loadDraft = () => { try { return JSON.parse(localStorage.getItem(DRAFT_KEY)); } catch (_) { return null; } };
const saveDraft = (d) => localStorage.setItem(DRAFT_KEY, JSON.stringify(d));
const clearDraft = () => localStorage.removeItem(DRAFT_KEY);
let draft = null;

function blankDraft(extra = {}) {
  return { id: null, title: "Workout", session_date: today(), start_time: new Date().toISOString(), location: "", readiness: null,
    sleep_hours: null, notes: "", program_id: null, program_week: null, program_day: null, groups: [], pain_reports: [], ...extra };
}

function newRow(item, pre = {}, n = 1) {
  const r = { set_number: n, done: false, is_warmup: false, side: "n/a", previous: "", ...pre };
  if (item.metric_schema === "hold_side" && item.is_unilateral && !pre.side) r.side = n % 2 ? "left" : "right";
  return r;
}

function itemEntry(item, { prefill = [], pi = null, rec = null } = {}) {
  let sets = [];
  if (item.metric_schema === "weight_reps") {
    sets = prefill.length ? prefill.map((p) => newRow(item, { weight: p.weight, reps: p.reps, previous: p.previous }, p.set_number))
      : [1, 2, 3].map((n) => newRow(item, {}, n));
  } else if (item.metric_schema === "hold_side") {
    const n = pi?.target_sets || (item.is_unilateral ? 2 : 2);
    sets = Array.from({ length: n }, (_, i) => newRow(item, { hold_sec: pi?.hold_sec ?? rec?.suggested_hold_sec ?? rec?.last?.hold_sec ?? null }, i + 1));
  } else {
    sets = [newRow(item, {
      duration_min: pi?.target_duration_min ?? null, distance_miles: pi?.target_distance ?? rec?.suggested_distance ?? null,
      hr_zone: pi?.target_hr_zone ?? "", rounds: pi?.target_rounds ?? rec?.suggested_rounds ?? null, work_sec: pi?.work_sec ?? rec?.last?.work_sec ?? null,
      rest_sec: pi?.interval_rest_sec ?? rec?.last?.rest_sec ?? null, pack_weight_lb: pi?.pack_weight_lb ?? rec?.suggested_pack_weight ?? null,
    })];
  }
  return { item, program_item_id: pi?.id ?? null, prescription: pi?.prescription ?? "", rest_sec: pi?.rest_sec ?? null,
    rec: rec ? { message: rec.message, flag: !!rec.flag, action: rec.action } : null, sets };
}

async function addItemToDraft(item) {
  const rec = await api(`/recommendations/${item.id}`);
  draft.groups.push({ items: [itemEntry(item, { prefill: rec.prefill || [], rec })] });
  saveDraft(draft); drawLogger();
}

function groupKind(n) { return n === 1 ? "" : n === 2 ? "Superset" : n <= 4 ? "Giant set" : "Circuit"; }

const FIELD_DEFS = {
  distance_duration_hr: [["duration_min", "Minutes"], ["distance_miles", "Miles"], ["avg_hr", "Avg HR"], ["max_hr", "Max HR"], ["hr_zone", "Zone"], ["zone4_5_min", "Min in Z4–5"]],
  intervals_rounds: [["rounds", "Rounds"], ["work_sec", "Work (s)"], ["rest_sec", "Rest (s)"], ["hr_zone", "Zone"], ["avg_hr", "Avg HR"], ["max_hr", "Max HR"], ["avg_power", "Avg power"], ["duration_min", "Total min"]],
  circuit_amrap: [["rounds", "Rounds"], ["extra_reps", "+ Reps"], ["completion_sec", "Time (m:ss)"], ["duration_min", "Total min"], ["avg_hr", "Avg HR"], ["hr_zone", "Zone"]],
};

function fieldInput(path, key, label, val) {
  if (key === "hr_zone") return `<div><label>${label}</label><select data-f="${path}|${key}">${opts(ZONES, val || "")}</select></div>`;
  const v = key === "completion_sec" ? mmss(val) : (val ?? "");
  return `<div><label>${label}</label><input data-f="${path}|${key}" value="${esc(v)}" inputmode="${key === "completion_sec" ? "text" : "decimal"}"></div>`;
}

function setsHtml(gi, ii, e) {
  const it = e.item, sch = it.metric_schema;
  if (sch === "weight_reps") {
    return `<table class="sets"><tr><th>Set</th><th>Previous</th><th>${it.is_bodyweight ? "+lb" : "lb"}</th><th>Reps</th><th>RPE</th><th></th></tr>
      ${e.sets.map((s, si) => { const p = `${gi}|${ii}|${si}`; return `<tr class="${s.done ? "done" : ""} ${s.is_warmup ? "warm" : ""}">
        <td><button class="setnum" data-act="warm" data-p="${p}" title="Tap to mark warm-up">${s.is_warmup ? "W" : s.set_number}</button></td>
        <td class="prev">${esc(s.previous || "")}${s.pain ? ' <span class="badge bad">pain</span>' : ""}</td>
        <td><input data-f="${p}|weight" value="${s.weight ?? ""}" inputmode="decimal"></td>
        <td><input data-f="${p}|reps" value="${s.reps ?? ""}" inputmode="numeric"></td>
        <td><input data-f="${p}|rpe" value="${s.rpe ?? ""}" inputmode="decimal" placeholder="–"></td>
        <td><button class="check" data-act="done" data-p="${p}">&#10003;</button></td></tr>`; }).join("")}</table>`;
  }
  if (sch === "hold_side") {
    return `<table class="sets"><tr><th>Set</th><th>Side</th><th>Hold (s)</th><th>Reps</th><th></th></tr>
      ${e.sets.map((s, si) => { const p = `${gi}|${ii}|${si}`; return `<tr class="${s.done ? "done" : ""}"><td>${si + 1}${s.pain ? ' <span class="badge bad">!</span>' : ""}</td>
        <td><select data-f="${p}|side">${opts(SIDES, s.side)}</select></td>
        <td><input data-f="${p}|hold_sec" value="${s.hold_sec ?? ""}" inputmode="numeric"></td>
        <td><input data-f="${p}|reps" value="${s.reps ?? ""}" inputmode="numeric"></td>
        <td><button class="check" data-act="done" data-p="${p}">&#10003;</button></td></tr>`; }).join("")}</table>`;
  }
  const defs = [...(FIELD_DEFS[sch] || FIELD_DEFS.distance_duration_hr)];
  if (it.item_type === "ruck") defs.splice(2, 0, ["pack_weight_lb", "Pack (lb)"]);
  return e.sets.map((s, si) => { const p = `${gi}|${ii}|${si}`;
    const pace = s.duration_min && s.distance_miles ? `<small class="muted">Pace ${mmss((s.duration_min * 60) / s.distance_miles)}/mi</small>` : "";
    return `<div class="${s.done ? "card" : ""}" style="${s.done ? "border-color:var(--good);padding:.5rem" : ""}">
      ${e.sets.length > 1 ? `<small>Bout ${si + 1}</small>` : ""}<div class="fields">${defs.map(([k, l]) => fieldInput(p, k, l, s[k])).join("")}</div>
      <div class="row between" style="margin-top:.4rem">${pace}${s.pain ? '<span class="badge bad">pain flagged</span>' : "<span></span>"}<button class="check" data-act="done" data-p="${p}">&#10003;</button></div></div>`; }).join("");
}

function drawLogger() {
  const d = draft;
  const letters = "ABCDEFGHIJKLMNOP";
  let letter = 0;
  view().innerHTML = `
    <div class="card">
      <input id="lgTitle" value="${esc(d.title)}" style="font-weight:600;font-size:1.05rem">
      <div class="grid2"><div><label>Date</label><input type="date" id="lgDate" value="${esc(d.session_date)}"></div>
      <div><label>Location</label><input id="lgLoc" value="${esc(d.location)}" placeholder="gym, home, track"></div>
      <div><label>Readiness (1–10)</label><input id="lgReady" value="${d.readiness ?? ""}" inputmode="numeric"></div>
      <div><label>Sleep (hours)</label><input id="lgSleep" value="${d.sleep_hours ?? ""}" inputmode="decimal"></div></div>
      ${d.program_id ? `<small class="muted">From your program: week ${d.program_week}, day ${d.program_day}${d.is_deload ? " (deload)" : ""}</small>` : ""}
      <p class="muted" style="font-size:.78rem;margin:.4rem 0 0">Tick ✓ each set as you finish it; only ticked sets are saved. Ticking starts the rest timer.</p>
    </div>
    ${d.groups.map((g, gi) => { const multi = g.items.length > 1; const lab = multi ? letters[letter++] : "";
      return `<div class="ex-group ${multi ? "multi" : ""}">${multi ? `<div class="row between"><span class="badge hi">${groupKind(g.items.length)} ${lab}</span><small class="muted">do one set of each in a row, then rest</small></div>` : ""}
      ${g.items.map((e, ii) => `<div class="ex-card">
        <div class="row between"><b>${esc(e.item.name)}</b><span class="badge">${esc(e.item.category)}</span></div>
        ${e.prescription ? `<small>Plan: ${esc(e.prescription)}</small>` : ""}
        ${e.rec ? `<div class="rec ${e.rec.flag ? "flag" : ""}">${esc(e.rec.message)}</div>` : ""}
        ${setsHtml(gi, ii, e)}
        <div class="row" style="margin-top:.45rem">
          <button class="small" data-act="addset" data-p="${gi}|${ii}">+ ${e.item.metric_schema === "weight_reps" || e.item.metric_schema === "hold_side" ? "Set" : "Bout"}</button>
          <button class="small" data-act="rmset" data-p="${gi}|${ii}">− Last</button>
          <button class="small" data-act="pain" data-p="${gi}|${ii}">Flag pain</button>
          ${gi < d.groups.length - 1 && ii === g.items.length - 1 && g.items.length + d.groups[gi + 1].items.length <= 4 ? `<button class="small" data-act="link" data-p="${gi}|${ii}">Superset with next</button>` : ""}
          ${multi ? `<button class="small" data-act="unlink" data-p="${gi}|${ii}">Unlink</button>` : ""}
          ${gi > 0 && ii === 0 ? `<button class="small" data-act="up" data-p="${gi}|${ii}">↑</button>` : ""}
          <button class="small danger" data-act="rmitem" data-p="${gi}|${ii}">Remove</button>
        </div></div>`).join("")}</div>`; }).join("")}
    <button class="block" id="lgAdd">+ Add exercise / activity</button>
    ${d.pain_reports.length ? `<div class="card"><b>Pain notes</b>${d.pain_reports.map((p, i) => `<div class="list-item"><span>${esc(p.body_area)} ${p.side !== "n/a" ? esc(p.side) : ""} · ${p.pain_level}/10 ${esc(p.sensation)}</span><button class="small danger" data-act="rmpain" data-p="${i}">×</button></div>`).join("")}</div>` : ""}
    <button class="block" id="lgPain" style="margin-top:.5rem">Log general pain / discomfort</button>
    <label>Notes</label><textarea id="lgNotes" rows="2">${esc(d.notes)}</textarea>
    <div class="row" style="margin-top:.8rem"><button class="primary grow" id="lgFinish">${d.id ? "Save changes" : "Finish workout"}</button><button class="danger" id="lgDiscard">Discard</button></div>`;
  bindLogger();
}

function setAt(p) { const [g, i, s] = p.split("|").map(Number); return { g, i, s, e: draft.groups[g].items[i], row: s >= 0 ? draft.groups[g].items[i]?.sets[s] : null }; }

function bindLogger() {
  const v = view();
  const head = { lgTitle: "title", lgDate: "session_date", lgLoc: "location", lgNotes: "notes" };
  Object.entries(head).forEach(([id, k]) => ($("#" + id).oninput = (e) => { draft[k] = e.target.value; saveDraft(draft); }));
  $("#lgReady").oninput = (e) => { draft.readiness = int(e.target.value); saveDraft(draft); };
  $("#lgSleep").oninput = (e) => { draft.sleep_hours = num(e.target.value); saveDraft(draft); };
  const onField = (e) => {
    const f = e.target.dataset.f; if (!f) return;
    const parts = f.split("|"); const key = parts.pop(); const { row } = setAt(parts.join("|"));
    const val = e.target.value;
    row[key] = key === "hr_zone" || key === "side" ? val : key === "completion_sec" ? parseMmss(val) : num(val);
    saveDraft(draft);
  };
  v.oninput = onField; v.onchange = onField;
  v.onclick = (e) => {
    const b = e.target.closest("[data-act]"); if (!b) return;
    const act = b.dataset.act, p = b.dataset.p;
    if (act === "rmpain") { draft.pain_reports.splice(Number(p), 1); saveDraft(draft); return drawLogger(); }
    const { g, i, s, e: ent, row } = setAt(p + (p.split("|").length === 2 ? "|-1" : ""));
    const group = draft.groups[g];
    if (act === "done") {
      row.done = !row.done;
      if (row.done && ent.item.metric_schema === "weight_reps" && row.reps === null) row.done = false, toast("Enter reps first", true);
      saveDraft(draft); drawLogger();
      if (row.done) {
        const lastInGroup = i === group.items.length - 1;
        if (lastInGroup || group.items.length === 1) startRest(Math.max(...group.items.map((x) => x.rest_sec || 0)) || defaultRest(ent.item));
      }
      return;
    }
    if (act === "warm") { row.is_warmup = !row.is_warmup; renumber(ent); }
    if (act === "addset") { const last = ent.sets[ent.sets.length - 1] || {}; const n = newRow(ent.item, { weight: last.weight ?? null, reps: last.reps ?? null, hold_sec: last.hold_sec ?? null }, ent.sets.length + 1); if (ent.item.is_unilateral && ent.item.metric_schema === "hold_side") n.side = last.side === "left" ? "right" : "left"; ent.sets.push(n); renumber(ent); }
    if (act === "rmset" && ent.sets.length > 1) ent.sets.pop();
    if (act === "rmitem" && confirm(`Remove ${ent.item.name}?`)) { group.items.splice(i, 1); if (!group.items.length) draft.groups.splice(g, 1); }
    if (act === "link") { const next = draft.groups.splice(g + 1, 1)[0]; group.items.push(...next.items); }
    if (act === "unlink") { const [it] = group.items.splice(i, 1); draft.groups.splice(g + 1, 0, { items: [it] }); }
    if (act === "up") { const [gr] = draft.groups.splice(g, 1); draft.groups.splice(g - 1, 0, gr); }
    if (act === "pain") {
      const target = [...ent.sets].reverse().find((x) => x.done) || ent.sets[ent.sets.length - 1];
      const tagName = ent.item.tags.find((t) => t.kind === "joint" || t.kind === "tissue")?.name || "";
      return painForm({ title: `Pain during ${ent.item.name}`, itemId: ent.item.id, initial: { body_area: tagName, timing: "during_session" },
        onSave: (body) => { target.pain = body; saveDraft(draft); drawLogger(); toast("Pain flagged on that set"); } });
    }
    saveDraft(draft); drawLogger();
  };
  $("#lgAdd").onclick = () => pickItem({ area: draft.area || null, onPick: addItemToDraft });
  $("#lgPain").onclick = () => painForm({ onSave: (b) => { draft.pain_reports.push(b); saveDraft(draft); drawLogger(); } });
  $("#lgDiscard").onclick = () => { if (confirm(draft.id ? "Discard your changes?" : "Discard this workout?")) { clearDraft(); stopRest(); location.hash = draft.id ? `#/session/${draft.id}` : "#/"; } };
  $("#lgFinish").onclick = finishWorkout;
}

function renumber(ent) { let n = 0; ent.sets.forEach((s) => { if (!s.is_warmup) s.set_number = ++n; else s.set_number = 0; }); }
function defaultRest(item) { const s = cache.settings; return item.area === "weight_training" ? (item.fatigue_cost >= 3 ? 150 : 90) : 60; }

async function finishWorkout() {
  const letters = "ABCDEFGHIJKLMNOP";
  let li = 0;
  const entries = [];
  for (const g of draft.groups) {
    const label = g.items.length > 1 ? letters[li++] : null;
    for (const e of g.items) {
      for (const s of e.sets) {
        if (!s.done) continue;
        const { done, previous, pain, ...rest } = s;
        const entry = { catalog_item_id: e.item.id, group_label: label, completed: true };
        for (const [k, v] of Object.entries(rest)) if (v !== null && v !== "" && v !== undefined) entry[k] = v;
        if (!entry.hr_zone) delete entry.hr_zone;
        if (pain) entry.pain = pain;
        entries.push(entry);
      }
    }
  }
  if (!entries.length && !draft.pain_reports.length) return toast("Tick ✓ at least one set first", true);
  const unticked = draft.groups.reduce((a, g) => a + g.items.reduce((b, e) => b + e.sets.filter((s) => !s.done).length, 0), 0);
  if (unticked && !confirm(`${unticked} set(s) aren't ticked and won't be saved. Finish anyway?`)) return;
  const body = { title: draft.title || "Workout", session_date: draft.session_date, location: draft.location, readiness: draft.readiness,
    sleep_hours: draft.sleep_hours, notes: draft.notes, program_id: draft.program_id, program_week: draft.program_week,
    program_day: draft.program_day, start_time: draft.start_time, end_time: draft.id ? draft.end_time : new Date().toISOString(),
    entries, pain_reports: draft.pain_reports };
  const s = draft.id ? await api(`/sessions/${draft.id}`, { method: "PUT", body }) : await api("/sessions", { method: "POST", body });
  clearDraft(); stopRest(); draft = null;
  toast("Saved"); location.hash = `#/session/${s.id}`;
}

// rest timer
let restTimer = null;
function startRest(sec) {
  stopRest();
  let end = Date.now() + sec * 1000;
  const bar = $("#restBar"); bar.hidden = false;
  const tick = () => {
    const left = Math.max(0, Math.round((end - Date.now()) / 1000));
    bar.innerHTML = `<span>Rest</span><span class="time">${mmss(left)}</span><button data-r="-15">−15</button><button data-r="15">+15</button><button data-r="skip">Skip</button>`;
    if (left <= 0) { stopRest(); if (navigator.vibrate) navigator.vibrate([200, 100, 200]); toast("Rest done. Next set!"); }
  };
  bar.onclick = (e) => { const r = e.target.dataset.r; if (!r) return; if (r === "skip") return stopRest(); end += Number(r) * 1000; tick(); };
  tick(); restTimer = setInterval(tick, 500);
}
function stopRest() { clearInterval(restTimer); restTimer = null; $("#restBar").hidden = true; }

function useDraftOrAsk(make) {
  const existing = loadDraft();
  if (existing && !confirm("You have a workout in progress. Replace it with a new one?")) { draft = existing; return drawLogger(); }
  draft = make(); saveDraft(draft); drawLogger();
}

route(/^\/log\/resume$/, async () => { draft = loadDraft(); if (!draft) { location.hash = "#/log"; return; } await settings(); drawLogger(); }, "Workout", "");

route(/^\/log(?:\?area=(\w+))?$/, async (area) => {
  await settings();
  const existing = loadDraft();
  if (existing) { draft = existing; return drawLogger(); }
  draft = blankDraft({ area: area || null, title: area ? { weight_training: "Lifting", cardiovascular: "Cardio", therapeutics: "Mobility & PT" }[area] : "Workout" });
  saveDraft(draft); drawLogger();
  if (!draft.groups.length) pickItem({ area: area || null, onPick: addItemToDraft });
}, "Workout", "");

route(/^\/log\/program\/(\d+)\/(\d+)\/(\d+)$/, async (pid, w, d) => {
  await settings();
  const day = await api(`/programs/${pid}/day?week=${w}&day=${d}`);
  useDraftOrAsk(() => blankDraft({
    title: `${day.program} · W${day.week} ${day.day_name}`, program_id: day.program_id, program_week: day.week, program_day: day.day, is_deload: day.is_deload,
    groups: day.groups.map((g) => ({ items: g.items.map((x) => itemEntry(x.item, { prefill: x.prefill, pi: { ...x.program_item, id: x.program_item.id }, rec: x.recommendation })).map((e, _, arr) => { if (g.rest_sec) e.rest_sec = g.rest_sec; return e; }) })),
  }));
}, "Workout", "");

route(/^\/log\/edit\/(\d+)$/, async (sid) => {
  await settings();
  const [s, items] = await Promise.all([api(`/sessions/${sid}`), catalog()]);
  const groups = [];
  let lastKey = null;
  const all = s.blocks.flatMap((b) => b.entries);
  for (const e of all) {
    const item = items.find((i) => i.id === e.catalog_item_id) || (await api(`/catalog/${e.catalog_item_id}`));
    const key = `${e.group_label || ""}`;
    let g = e.group_label ? groups.find((x) => x.label === e.group_label) : null;
    if (!g) {
      const last = groups[groups.length - 1];
      if (last && !e.group_label && last.items.length === 1 && last.items[0].item.id === item.id) g = last;
      else { g = { label: e.group_label, items: [] }; groups.push(g); }
    }
    let ent = g.items.find((x) => x.item.id === item.id);
    if (!ent) { ent = { item, program_item_id: null, prescription: "", rest_sec: null, rec: null, sets: [] }; g.items.push(ent); }
    const row = { done: true, previous: "" };
    for (const k of ["set_number", "is_warmup", "reps", "weight", "rpe", "rir", "duration_min", "distance_miles", "avg_hr", "max_hr", "hr_zone", "zone4_5_min",
      "pace_sec_per_mile", "avg_power", "pack_weight_lb", "rounds", "extra_reps", "completion_sec", "work_sec", "rest_sec", "hold_sec", "side", "notes"]) row[k] = e[k];
    const pr = s.pain_reports.find((p) => p.entry_id === e.id);
    if (pr) row.pain = { body_area: pr.body_area, side: pr.side, pain_level: pr.pain_level, sensation: pr.sensation, timing: pr.timing, notes: pr.notes };
    ent.sets.push(row);
    lastKey = key;
  }
  draft = blankDraft({ id: s.id, title: s.title, session_date: s.session_date, location: s.location, readiness: s.readiness, sleep_hours: s.sleep_hours,
    notes: s.notes, program_id: s.program_id, program_week: s.program_week, program_day: s.program_day, start_time: s.start_time, end_time: s.end_time,
    groups: groups.map((g) => ({ items: g.items })),
    pain_reports: s.pain_reports.filter((p) => !p.entry_id).map((p) => ({ body_area: p.body_area, side: p.side, pain_level: p.pain_level, sensation: p.sensation, timing: p.timing, notes: p.notes, catalog_item_id: p.catalog_item_id })) });
  saveDraft(draft); drawLogger();
}, "Edit workout", "");

// ------------------------------------------------------------------ Session detail & history
function entryText(e) {
  const parts = [];
  if (e.weight !== null || e.reps !== null) parts.push(`${e.weight !== null ? fmt(e.weight) + " lb × " : ""}${e.reps ?? "?"}`);
  if (e.rpe !== null) parts.push(`RPE ${e.rpe}`);
  if (e.distance_miles) parts.push(`${fmt(e.distance_miles, 2)} mi`);
  if (e.duration_min) parts.push(`${fmt(e.duration_min)} min`);
  if (e.pack_weight_lb) parts.push(`${fmt(e.pack_weight_lb)} lb pack`);
  if (e.rounds) parts.push(`${e.rounds} rounds${e.work_sec ? ` × ${e.work_sec}s/${e.rest_sec ?? "?"}s` : ""}${e.extra_reps ? ` + ${e.extra_reps}` : ""}`);
  if (e.completion_sec) parts.push(mmss(e.completion_sec));
  if (e.hold_sec) parts.push(`${e.hold_sec}s hold`);
  if (e.side && e.side !== "n/a") parts.push(e.side);
  if (e.avg_hr) parts.push(`${e.avg_hr} bpm`);
  if (e.hr_zone) parts.push(e.hr_zone);
  return parts.join(" · ");
}

route(/^\/session\/(\d+)$/, async (sid) => {
  const s = await api(`/sessions/${sid}`);
  const painFor = (id) => s.pain_reports.find((p) => p.entry_id === id);
  view().innerHTML = `<div class="card"><h3>${esc(s.title)}</h3><small>${esc(s.session_date)}${s.location ? " · " + esc(s.location) : ""}${s.readiness ? ` · readiness ${s.readiness}/10` : ""}${s.sleep_hours ? ` · ${s.sleep_hours} h sleep` : ""}${s.external_source !== "manual" ? ` · from ${esc(s.external_source)}` : ""}</small>
    ${s.notes ? `<p>${esc(s.notes)}</p>` : ""}</div>
    ${s.blocks.map((b) => `<div class="card"><span class="badge">${esc(b.modality.replace("_", " "))}</span>
      ${b.entries.map((e) => { const p = painFor(e.id); return `<div class="list-item"><span>${e.group_label ? `<span class="badge hi">${esc(e.group_label)}</span> ` : ""}<b>${esc(e.item)}</b> ${e.is_warmup ? '<span class="badge warn">warm-up</span>' : ""}<br><small>${esc(entryText(e))}</small>${p ? `<br><small style="color:var(--bad)">Pain: ${esc(p.body_area)} ${p.pain_level}/10 ${esc(p.sensation)}</small>` : ""}</span></div>`; }).join("")}</div>`).join("")}
    ${s.pain_reports.filter((p) => !p.entry_id).map((p) => `<div class="card warn">Pain: ${esc(p.body_area)} ${p.side !== "n/a" ? esc(p.side) : ""} ${p.pain_level}/10 ${esc(p.sensation)} (${esc(TIMINGS[p.timing] || p.timing)})</div>`).join("")}
    <div class="row"><a class="btn grow" href="#/log/edit/${s.id}">Edit</a><button class="danger" id="sDel">Delete</button></div>`;
  $("#sDel").onclick = async () => { if (confirm("Delete this workout for good?")) { await api(`/sessions/${sid}`, { method: "DELETE" }); toast("Deleted"); location.hash = "#/history"; } };
}, "Workout", "");

route(/^\/history(?:\?page=(\d+))?$/, async (page) => {
  const pg = Number(page || 0), size = 25;
  const r = await api(`/sessions?limit=${size}&offset=${pg * size}`);
  view().innerHTML = `<div class="card">${r.sessions.map(sessionRow).join("") || `<div class="empty">No workouts yet</div>`}</div>
    <div class="row between">${pg > 0 ? `<a class="btn" href="#/history?page=${pg - 1}">Newer</a>` : "<span></span>"}<small>${r.total} workouts</small>${(pg + 1) * size < r.total ? `<a class="btn" href="#/history?page=${pg + 1}">Older</a>` : "<span></span>"}</div>`;
}, "History", "");

// ------------------------------------------------------------------ Programs
route(/^\/programs$/, async () => {
  const list = await api("/programs");
  view().innerHTML = `
    <div class="row"><button class="primary grow" id="pNew">New program</button><a class="btn" href="#/data">Import from Excel</a></div>
    ${list.map((p) => `<a class="card row between" style="color:inherit" href="#/program/${p.id}"><span><b>${esc(p.name)}</b> ${p.is_active ? '<span class="badge good">active</span>' : ""}<br>
      <small>${p.weeks} weeks${p.deload_weeks.length ? ` · deload week ${p.deload_weeks.join(", ")}` : ""} · ${p.days.filter((d) => !d.is_rest).length || "?"} training days</small></span><span>›</span></a>`).join("")
      || `<div class="card empty">No programs yet. Make one here, or import your RP-style spreadsheet.</div>`}`;
  $("#pNew").onclick = () => openModal(`<h3>New program</h3>
    <label>Name</label><input id="npName" placeholder="Hypertrophy block 1">
    <div class="grid2"><div><label>Weeks</label><input id="npWeeks" value="5" inputmode="numeric"></div><div><label>Deload week(s)</label><input id="npDel" value="5" placeholder="e.g. 5"></div></div>
    <label>Training days (one name per line)</label><textarea id="npDays" rows="5">Push\nPull\nLegs\nConditioning</textarea>
    <p class="muted" style="font-size:.8rem">You'll fill in week 1, then the app builds the remaining weeks from each exercise's progression rule, with the deload week lighter.</p>
    <div class="row"><button class="primary grow" id="npSave">Create</button><button id="npCancel">Cancel</button></div>`, (el) => {
    $("#npCancel", el).onclick = closeModal;
    $("#npSave", el).onclick = async () => {
      const names = $("#npDays", el).value.split("\n").map((s) => s.trim()).filter(Boolean);
      const p = await api("/programs", { method: "POST", body: { name: $("#npName", el).value.trim() || "New program", weeks: int($("#npWeeks", el).value) || 5,
        deload_weeks: $("#npDel", el).value.split(",").map(int).filter(Boolean), days: names.map((n, i) => ({ day_number: i + 1, name: n, is_rest: /^rest/i.test(n) })) } });
      closeModal(); location.hash = `#/program/${p.id}`;
    };
  });
}, "Programs", "");

let progWeek = {};
route(/^\/program\/(\d+)$/, async (pid) => {
  const p = await api(`/programs/${pid}`);
  const wk = progWeek[pid] || p.next_day?.week || 1;
  const days = p.days.length ? p.days : [...new Set(p.items.map((i) => i.day_number))].map((d) => ({ day_number: d, name: `Day ${d}`, is_rest: false }));
  const logged = new Set(p.logged.map(([w, d]) => `${w}-${d}`));
  const itemsFor = (d) => p.items.filter((i) => i.week_number === wk && i.day_number === d).sort((a, b) => a.order_index - b.order_index);
  const groupsOf = (items) => { const out = []; const map = {}; for (const i of items) { if (i.group_label) { if (!map[i.group_label]) { map[i.group_label] = { label: i.group_label, items: [] }; out.push(map[i.group_label]); } map[i.group_label].items.push(i); } else out.push({ label: null, items: [i] }); } return out; };
  view().innerHTML = `
    <div class="card"><div class="row between"><h3>${esc(p.name)} ${p.is_active ? '<span class="badge good">active</span>' : ""}</h3><button class="small" id="pEdit">Edit</button></div>
      <small>${p.weeks} weeks${p.deload_weeks.length ? ` · deload: week ${p.deload_weeks.join(", ")}` : ""}${p.next_day ? ` · next up: week ${p.next_day.week}, day ${p.next_day.day}` : ""}</small>
      <div class="row" style="margin-top:.5rem">${p.is_active ? "" : `<button class="primary" id="pAct">Make active</button>`}<button id="pGen">Build weeks 2–${p.weeks} from week 1</button><button class="danger" id="pDel">Delete</button></div></div>
    <div class="week-tabs">${Array.from({ length: p.weeks }, (_, i) => i + 1).map((w) => `<span class="chip ${w === wk ? "on" : ""}" data-w="${w}">W${w}${p.deload_weeks.includes(w) ? " · deload" : ""}</span>`).join("")}</div>
    ${days.map((d) => { const items = itemsFor(d.day_number); return `<div class="card"><div class="row between"><b>Day ${d.day_number}: ${esc(d.name)}</b>
      ${logged.has(`${wk}-${d.day_number}`) ? '<span class="badge good">done</span>' : ""}</div>
      ${d.is_rest ? `<small class="muted">Rest / conditioning day</small>` : ""}
      ${groupsOf(items).map((g) => `<div class="ex-group ${g.items.length > 1 ? "multi" : ""}">${g.items.length > 1 ? `<span class="badge hi">${groupKind(g.items.length)} ${esc(g.label)}</span>` : ""}
        ${g.items.map((i) => `<div class="list-item"><span><b>${esc(i.item_name)}</b><br><small>${esc(i.prescription || "no targets yet")}${i.progression_text ? ` · ${esc(i.progression_text)}` : ""}</small></span><button class="small" data-edit="${i.id}">Edit</button></div>`).join("")}</div>`).join("")}
      <div class="row" style="margin-top:.4rem"><button class="small" data-add="${d.day_number}">+ Exercise</button>${items.length ? `<a class="btn small primary" href="#/log/program/${p.id}/${wk}/${d.day_number}">Start</a>` : ""}</div></div>`; }).join("")}`;
  view().onclick = async (e) => {
    const w = e.target.closest("[data-w]"); if (w) { progWeek[pid] = Number(w.dataset.w); return render(); }
    const a = e.target.closest("[data-add]"); if (a) return pickItem({ title: "Add to program", onPick: (item) => programItemForm(p, { catalog_item_id: item.id, item_name: item.name, metric_schema: item.metric_schema, item_type: item.item_type, week_number: wk, day_number: Number(a.dataset.add), order_index: itemsFor(Number(a.dataset.add)).length }) });
    const ed = e.target.closest("[data-edit]"); if (ed) return programItemForm(p, p.items.find((i) => i.id === Number(ed.dataset.edit)));
  };
  $("#pAct") && ($("#pAct").onclick = async () => { await api(`/programs/${pid}/activate`, { method: "POST" }); toast("Active"); render(); });
  $("#pGen").onclick = async () => {
    if (!confirm(`This replaces weeks 2–${p.weeks} with weeks built from week 1's exercises and progression rules. Continue?`)) return;
    const r = await api(`/programs/${pid}/generate?source_week=1`, { method: "POST" }); toast(`Built ${r.created} prescriptions`); render();
  };
  $("#pDel").onclick = async () => { if (confirm("Delete this program? Logged workouts are kept.")) { await api(`/programs/${pid}`, { method: "DELETE" }); location.hash = "#/programs"; } };
  $("#pEdit").onclick = () => openModal(`<h3>Edit program</h3><label>Name</label><input id="epName" value="${esc(p.name)}">
    <div class="grid2"><div><label>Weeks</label><input id="epWeeks" value="${p.weeks}"></div><div><label>Deload week(s)</label><input id="epDel" value="${p.deload_weeks.join(", ")}"></div></div>
    <label>Days (one per line; start a line with "Rest" for rest days)</label><textarea id="epDays" rows="6">${days.map((d) => d.name).join("\n")}</textarea>
    <div class="row" style="margin-top:.6rem"><button class="primary grow" id="epSave">Save</button><button id="epCancel">Cancel</button></div>`, (el) => {
    $("#epCancel", el).onclick = closeModal;
    $("#epSave", el).onclick = async () => {
      const names = $("#epDays", el).value.split("\n").map((s) => s.trim()).filter(Boolean);
      await api(`/programs/${pid}`, { method: "PATCH", body: { name: $("#epName", el).value, weeks: int($("#epWeeks", el).value), deload_weeks: $("#epDel", el).value.split(",").map(int).filter(Boolean),
        days: names.map((n, i) => ({ day_number: i + 1, name: n, is_rest: /^rest/i.test(n) })) } });
      closeModal(); render();
    };
  });
}, "Program", "");

function repsText(pi) {
  if (pi.rep_scheme === "afap") return `AFAP ${pi.afap_total_reps ?? ""}`.trim();
  if (pi.rep_scheme === "amap") return "AMAP";
  if (pi.reps_low && pi.reps_high && pi.reps_high !== pi.reps_low) return `${pi.reps_low}-${pi.reps_high}`;
  return pi.reps_low ?? "";
}
function parseRepsText(t) {
  t = String(t || "").trim().toUpperCase();
  let m;
  if ((m = t.match(/^AFAP\s*(\d+)?$/))) return { rep_scheme: "afap", afap_total_reps: int(m[1]), reps_low: null, reps_high: null };
  if (t === "AMAP" || t === "AMRAP") return { rep_scheme: "amap", reps_low: null, reps_high: null };
  if ((m = t.match(/^(\d+)\s*-\s*(\d+)$/))) return { rep_scheme: "range", reps_low: int(m[1]), reps_high: int(m[2]) };
  return { rep_scheme: "fixed", reps_low: int(t), reps_high: int(t) };
}

function programItemForm(p, pi) {
  const sch = pi.metric_schema;
  const lift = sch === "weight_reps", hold = sch === "hold_side";
  const v = (k) => esc(pi[k] ?? "");
  openModal(`<h3>${esc(pi.item_name)} <small>week ${pi.week_number}, day ${pi.day_number}</small></h3>
    <div class="grid2">
      ${lift || hold ? `<div><label>Sets</label><input id="fSets" value="${v("target_sets")}" inputmode="numeric"></div>` : ""}
      ${lift ? `<div><label>Reps (8, 8-12, AMAP, AFAP 35)</label><input id="fReps" value="${esc(repsText(pi))}"></div>
        <div><label>Weight (lb)</label><input id="fW" value="${v("target_weight")}" inputmode="decimal"></div>
        <div><label>Target RPE</label><input id="fRpe" value="${v("target_rpe")}" inputmode="decimal"></div>
        <div><label>…or RIR</label><input id="fRir" value="${v("target_rir")}" inputmode="decimal"></div>
        <div><label>Rest (sec)</label><input id="fRest" value="${v("rest_sec")}" inputmode="numeric"></div>` : ""}
      ${hold ? `<div><label>Hold (sec)</label><input id="fHold" value="${v("hold_sec")}" inputmode="numeric"></div><div><label>Reps</label><input id="fReps" value="${esc(repsText(pi))}"></div>` : ""}
      ${!lift && !hold ? `<div><label>Minutes</label><input id="fDur" value="${v("target_duration_min")}"></div><div><label>Miles</label><input id="fDist" value="${v("target_distance")}"></div>
        <div><label>HR zone</label><select id="fZone">${opts(ZONES, pi.target_hr_zone || "")}</select></div><div><label>Rounds</label><input id="fRounds" value="${v("target_rounds")}"></div>
        <div><label>Work (sec)</label><input id="fWork" value="${v("work_sec")}"></div><div><label>Rest between (sec)</label><input id="fIRest" value="${v("interval_rest_sec")}"></div>
        <div><label>Pack (lb)</label><input id="fPack" value="${v("pack_weight_lb")}"></div>` : ""}
      <div><label>Group (same letter = superset / giant set)</label><input id="fGroup" value="${v("group_label")}" placeholder="A" maxlength="3"></div>
      <div><label>Order on the day</label><input id="fOrder" value="${v("order_index")}" inputmode="numeric"></div>
    </div>
    ${lift ? `<label class="row"><input type="checkbox" id="fBw" ${pi.bodyweight ? "checked" : ""}> Bodyweight (weight above is added load)</label>` : ""}
    <label>Progression rule</label><input id="fProg" value="${v("progression_text")}" placeholder="Add 5 lbs weekly, add sets after week 2">
    <label>Notes</label><input id="fNotes" value="${v("notes")}">
    <div class="row" style="margin-top:.7rem"><button class="primary grow" id="fSave">Save</button>${pi.id ? `<button class="danger" id="fDel">Remove</button>` : ""}<button id="fCancel">Cancel</button></div>`, (el) => {
    const g = (id) => $(id, el)?.value;
    $("#fCancel", el).onclick = closeModal;
    $("#fDel", el) && ($("#fDel", el).onclick = async () => { await api(`/program-items/${pi.id}`, { method: "DELETE" }); closeModal(); render(); });
    $("#fSave", el).onclick = async () => {
      const body = { catalog_item_id: pi.catalog_item_id, week_number: pi.week_number, day_number: pi.day_number, order_index: int(g("#fOrder")) ?? 0,
        group_label: (g("#fGroup") || "").trim().toUpperCase() || null, target_sets: int(g("#fSets")), progression_text: g("#fProg") || "", notes: g("#fNotes") || "",
        load_step: null, load_every_weeks: null, sets_every_weeks: null, sets_after_week: null, reps_step: null };
      if (lift || hold) Object.assign(body, parseRepsText(g("#fReps")));
      if (lift) Object.assign(body, { target_weight: num(g("#fW")), target_rpe: num(g("#fRpe")), target_rir: num(g("#fRir")), rest_sec: int(g("#fRest")), bodyweight: $("#fBw", el).checked });
      if (hold) body.hold_sec = int(g("#fHold"));
      if (!lift && !hold) Object.assign(body, { target_duration_min: num(g("#fDur")), target_distance: num(g("#fDist")), target_hr_zone: g("#fZone") || null,
        target_rounds: int(g("#fRounds")), work_sec: int(g("#fWork")), interval_rest_sec: int(g("#fIRest")), pack_weight_lb: num(g("#fPack")) });
      if (pi.id) await api(`/program-items/${pi.id}`, { method: "PATCH", body }); else await api(`/programs/${p.id}/items`, { method: "POST", body });
      closeModal(); render();
    };
  });
}

// ------------------------------------------------------------------ Weekly summary (and target editing)
let sumState = { offset: 0, weeks: 1 };
route(/^\/summary$/, async () => {
  const end = new Date(); end.setDate(end.getDate() - 7 * sumState.offset);
  const [s, cats, hist] = await Promise.all([api(`/summary/weekly?weeks=${sumState.weeks}&end_date=${end.toLocaleDateString("en-CA")}`), categories(true), api("/summary/history?weeks=8")]);
  const byArea = (a) => s.landmarks.filter((l) => l.area === a);
  view().innerHTML = `
    <div class="row between"><button id="sPrev">‹ Earlier</button><span class="chips">
      <span class="chip ${sumState.weeks === 1 ? "on" : ""}" data-weeks="1">1 week</span><span class="chip ${sumState.weeks === 4 ? "on" : ""}" data-weeks="4">4-week avg</span></span>
      <button id="sNext" ${sumState.offset === 0 ? "disabled" : ""}>Later ›</button></div>
    <p class="muted">${esc(s.window.start)} to ${esc(s.window.end)} (${esc(s.window.note)})</p>
    <div class="card"><h3>Guardrails</h3>${s.guardrails.map((g) => landmarkBar({ ...g, category: g.name, unit: "" }) + (g.note ? `<small class="muted">${esc(g.note)}</small>` : "")).join("")}</div>
    ${[["weight_training", "Weight training (sets)"], ["cardiovascular", "Cardio & conditioning"], ["therapeutics", "Therapeutics (sessions)"]].map(([a, t]) => `<div class="card"><h3>${t}</h3>${byArea(a).map(landmarkBar).join("") || `<div class="empty">Nothing logged</div>`}</div>`).join("")}
    <h2>Targets <small>(tap to edit)</small></h2>
    <div class="card"><p class="muted" style="font-size:.8rem">Goal mode decides the floor: <b>build/peak</b> use Min, <b>maintain</b> uses the smaller Maintain floor, <b>off</b> turns the target off. Lifting defaults follow RP's landmarks (Min = MEV, Max = MRV, Maintain = MV).</p>
      <table class="data"><tr><th>Category</th><th>Mode</th><th class="num">Maint.</th><th class="num">Min</th><th class="num">Max</th><th>Unit</th></tr>
      ${cats.filter((c) => c.area !== "kpis").map((c) => `<tr data-cat="${c.id}"><td>${esc(c.name)}</td><td>${esc(c.goal_mode)}</td><td class="num">${fmt(c.maintain_min)}</td><td class="num">${fmt(c.weekly_min)}</td><td class="num">${fmt(c.weekly_max)}</td><td>${esc(c.target_unit)}</td></tr>`).join("")}</table></div>
    <h2>8-week trend</h2><div class="card">${barChart(hist.map((h) => ({ label: h.week_start.slice(5), value: h.sessions })), { color: "#c084fc", unit: "sessions" })}<small class="muted">Sessions per week</small></div>`;
  $("#sPrev").onclick = () => { sumState.offset++; render(); };
  $("#sNext").onclick = () => { sumState.offset = Math.max(0, sumState.offset - 1); render(); };
  view().onclick = (e) => {
    const w = e.target.closest("[data-weeks]"); if (w) { sumState.weeks = Number(w.dataset.weeks); return render(); }
    const r = e.target.closest("[data-cat]"); if (!r) return;
    const c = cats.find((x) => x.id === Number(r.dataset.cat));
    openModal(`<h3>${esc(c.name)}</h3><label>Goal mode</label><select id="cMode">${opts(["off", "maintain", "build", "peak"], c.goal_mode)}</select>
      <div class="grid3"><div><label>Maintain floor</label><input id="cMaint" value="${c.maintain_min ?? ""}"></div><div><label>Min (build)</label><input id="cMin" value="${c.weekly_min ?? ""}"></div><div><label>Max</label><input id="cMax" value="${c.weekly_max ?? ""}"></div></div>
      <label>Unit</label><select id="cUnit">${opts(["sets", "minutes", "miles", "sessions", "loaded_miles"], c.target_unit)}</select>
      <div class="row" style="margin-top:.7rem"><button class="primary grow" id="cSave">Save</button><button id="cCancel">Cancel</button></div>`, (el) => {
      $("#cCancel", el).onclick = closeModal;
      $("#cSave", el).onclick = async () => {
        const vals = { maintain_min: num($("#cMaint", el).value), weekly_min: num($("#cMin", el).value), weekly_max: num($("#cMax", el).value) };
        const clear = Object.entries(vals).filter(([, v]) => v === null).map(([k]) => k);
        await api(`/categories/${c.id}`, { method: "PATCH", body: { goal_mode: $("#cMode", el).value, target_unit: $("#cUnit", el).value, ...vals, clear } });
        closeModal(); render();
      };
    });
  };
}, "Weekly summary", "");

// ------------------------------------------------------------------ Exercise library
let libArea = "weight_training";
route(/^\/library$/, async () => {
  const [items, tg] = await Promise.all([api(`/catalog?include_inactive=true`), tags()]);
  cache.catalog = items.filter((i) => i.is_active);
  const shown = items.filter((i) => i.area === libArea);
  const byCat = {};
  shown.forEach((i) => (byCat[i.category] = byCat[i.category] || []).push(i));
  view().innerHTML = `
    <div class="chips">${Object.entries(AREA_NAMES).map(([a, n]) => `<span class="chip ${a === libArea ? "on" : ""}" data-area="${a}">${n}</span>`).join("")}</div>
    <div class="row" style="margin:.6rem 0"><input id="libQ" class="grow" placeholder="Filter"><button class="primary" id="libNew">+ New</button></div>
    ${Object.entries(byCat).sort().map(([c, list]) => `<div class="card lib-cat"><h3>${esc(c)}</h3>${list.map((i) => `<div class="list-item" data-name="${esc(i.name.toLowerCase())}"><span><b>${esc(i.name)}</b> ${i.is_active ? "" : '<span class="badge">hidden</span>'}<br>
      <small>${esc(i.item_type.replace("_", " "))}${i.secondary_muscles.length ? " · also " + esc(i.secondary_muscles.map((m) => m.category).join(", ")) : ""}${i.tags.length ? " · " + esc(i.tags.map((t) => t.name).join(", ")) : ""}</small></span><button class="small" data-item="${i.id}">Edit</button></div>`).join("")}</div>`).join("")}`;
  $("#libQ").oninput = (e) => { const q = e.target.value.toLowerCase(); $$("[data-name]").forEach((r) => (r.style.display = r.dataset.name.includes(q) ? "" : "none")); };
  $("#libNew").onclick = () => newItemForm("", libArea, () => render());
  view().onclick = (e) => {
    const a = e.target.closest("[data-area]"); if (a) { libArea = a.dataset.area; return render(); }
    const b = e.target.closest("[data-item]"); if (b) editItemForm(items.find((i) => i.id === Number(b.dataset.item)), tg);
  };
}, "Exercise library", "");

async function editItemForm(i, tg) {
  const cats = await categories();
  const muscleCats = cats.filter((c) => c.area === "weight_training").map((c) => c.name);
  const tagsOf = (kind) => i.tags.filter((t) => t.kind === kind).map((t) => t.name).join(", ");
  const tagList = (kind) => tg.filter((t) => t.kind === kind).map((t) => t.name).join(", ");
  openModal(`<h3>Edit ${esc(i.name)}</h3>
    <label>Name</label><input id="eName" value="${esc(i.name)}">
    <label>Category</label><input id="eCat" list="eCats" value="${esc(i.category)}"><datalist id="eCats">${cats.filter((c) => c.area === i.area).map((c) => `<option value="${esc(c.name)}">`).join("")}</datalist>
    <div class="grid2"><div><label>Type</label><select id="eType">${optsKV(TYPE_BY_AREA[i.area], i.item_type)}</select></div>
    ${i.area === "kpis" ? `<div><label>Unit</label><input id="eUnit" value="${esc(i.unit)}"></div>` : `<div><label>Load step (lb)</label><input id="eInc" value="${i.load_increment}"></div>`}</div>
    ${i.area === "weight_training" ? `<label>Secondary muscles (name:share, e.g. Triceps:0.5, Front Delts:0.5)</label><input id="eMus" value="${esc(i.secondary_muscles.map((m) => `${m.category}:${m.fraction}`).join(", "))}">
      <small class="muted">Muscles: ${esc(muscleCats.join(", "))}</small>` : ""}
    ${i.area === "cardiovascular" ? `<div class="grid2"><div><label>Engine factor (per minute)</label><input id="eMet" value="${i.metabolic_factor}"></div><div><label>Impact factor (per mile)</label><input id="eImp" value="${i.impact_factor}"></div></div>
      <label>Progress by</label><select id="eLever">${opts(["distance", "duration", "rounds", "rest", "pace", "pack_weight"], i.progression_lever)}</select>` : ""}
    ${i.area !== "kpis" ? `<label>Joints / tissues it loads (comma separated)</label><input id="eJoints" value="${esc([tagsOf("joint"), tagsOf("tissue")].filter(Boolean).join(", "))}">
      <small class="muted">Known: ${esc(tagList("joint"))}, ${esc(tagList("tissue"))}</small>
      <label>Movement pattern / equipment</label><input id="ePat" value="${esc([tagsOf("pattern"), tagsOf("equipment")].filter(Boolean).join(", "))}">
      <div class="grid2"><div><label>Fatigue cost (1–5)</label><input id="eFat" value="${i.fatigue_cost}"></div><div><label>Joint stress (1–5)</label><input id="eJs" value="${i.joint_stress}"></div></div>
      <label class="row"><input type="checkbox" id="eBw" ${i.is_bodyweight ? "checked" : ""}> Bodyweight</label>
      <label class="row"><input type="checkbox" id="eUni" ${i.is_unilateral ? "checked" : ""}> One side at a time</label>
      <label>Default progression</label><input id="eProg" value="${esc(i.default_progression)}">` : ""}
    <label>Notes</label><input id="eNotes" value="${esc(i.notes)}">
    <div class="row" style="margin-top:.7rem"><button class="primary grow" id="eSave">Save</button><button class="danger" id="eDel">${i.is_active ? "Delete" : "Restore"}</button><button id="eCancel">Cancel</button></div>`, (el) => {
    const g = (id) => $(id, el)?.value;
    $("#eCancel", el).onclick = closeModal;
    $("#eDel", el).onclick = async () => {
      if (!i.is_active) { await api(`/catalog/${i.id}`, { method: "PATCH", body: { is_active: true } }); }
      else if (confirm(`Delete ${i.name}? If it has history it will be hidden instead.`)) { const r = await api(`/catalog/${i.id}`, { method: "DELETE" }); if (r.message) toast(r.message); }
      closeModal(); await catalog(true); render();
    };
    $("#eSave", el).onclick = async () => {
      const kindOf = (name) => tg.find((t) => t.name.toLowerCase() === name.toLowerCase())?.kind;
      const split = (s) => (s || "").split(",").map((x) => x.trim()).filter(Boolean);
      const body = { name: g("#eName"), category_name: g("#eCat"), item_type: g("#eType"), notes: g("#eNotes") };
      if (i.area === "kpis") body.unit = g("#eUnit");
      else {
        Object.assign(body, { load_increment: num(g("#eInc")) ?? undefined, fatigue_cost: int(g("#eFat")), joint_stress: int(g("#eJs")), is_bodyweight: $("#eBw", el).checked,
          is_unilateral: $("#eUni", el).checked, default_progression: g("#eProg") });
        body.tags = [...split(g("#eJoints")).map((n) => ({ kind: kindOf(n) === "tissue" ? "tissue" : "joint", name: n })),
          ...split(g("#ePat")).map((n) => ({ kind: kindOf(n) === "equipment" ? "equipment" : "pattern", name: n }))];
      }
      if (i.area === "weight_training") body.secondary_muscles = split(g("#eMus")).map((x) => { const [c, f] = x.split(":"); return { category: c.trim(), fraction: num(f) ?? 0.5 }; });
      if (i.area === "cardiovascular") Object.assign(body, { metabolic_factor: num(g("#eMet")), impact_factor: num(g("#eImp")), progression_lever: g("#eLever") });
      await api(`/catalog/${i.id}`, { method: "PATCH", body });
      closeModal(); await catalog(true); await categories(true); cache.tags = null; toast("Saved"); render();
    };
  });
}

// ------------------------------------------------------------------ AI check-in
route(/^\/checkin$/, async () => {
  const [st, payload] = await Promise.all([settings(true), api("/ai/payload")]);
  const tw = payload.this_week;
  const below = tw.landmarks.filter((l) => l.status === "below_min").map((l) => l.category);
  const over = tw.landmarks.filter((l) => l.status === "above_max").map((l) => l.category);
  view().innerHTML = `
    <div class="card"><h3>What gets sent</h3>
      <p class="muted" style="font-size:.85rem">The app computes the numbers first (this week, 4-week averages, an 8-week trend, pain hotspots and KPI trends), so the AI reviews accurate figures instead of doing math on raw logs.</p>
      <ul><li>Below minimum this week: ${esc(below.join(", ") || "none")}</li><li>Over maximum: ${esc(over.join(", ") || "none")}</li>
      <li>Pain hotspots: ${payload.pain_last_28_days.hotspots.length}</li><li>KPIs tracked: ${payload.kpis.map((k) => esc(k.metric)).join(", ") || "none"}</li></ul>
      <label>Your current goal (saved)</label><input id="aiGoal" value="${esc(st.training_goal)}" placeholder="e.g. build legs and back while running 20 mi/week for a half marathon">
      <label>Anything specific to ask?</label><textarea id="aiQ" rows="2" placeholder="optional"></textarea>
      <div class="row" style="margin-top:.6rem"><button class="primary grow" id="aiAsk" ${st.anthropic_api_key_set ? "" : "disabled"}>Ask Claude now</button><button id="aiCopy">Copy for chat</button></div>
      ${st.anthropic_api_key_set ? "" : `<small class="muted">To ask from inside the app, add a Claude API key in <a href="#/settings">Settings</a>. Without one, "Copy for chat" copies everything so you can paste it into Claude yourself.</small>`}
    </div><div id="aiOut"></div>`;
  const saveGoal = async () => { const v = $("#aiGoal").value; if (v !== st.training_goal) { await api("/settings", { method: "PUT", body: { values: { training_goal: v } } }); st.training_goal = v; } };
  $("#aiCopy").onclick = async () => {
    await saveGoal();
    let text = await api("/ai/prompt");
    const q = $("#aiQ").value.trim(); if (q) text += `\n\nI also want to ask: ${q}`;
    try { await navigator.clipboard.writeText(text); toast("Copied. Paste it into Claude."); }
    catch (_) { openModal(`<h3>Copy this</h3><textarea rows="14" style="font-size:12px">${esc(text)}</textarea><button class="block" onclick="closeModal()">Done</button>`); }
  };
  $("#aiAsk").onclick = async () => {
    await saveGoal();
    $("#aiOut").innerHTML = `<div class="card empty">Asking Claude… this can take up to a minute.</div>`;
    $("#aiAsk").disabled = true;
    try {
      const r = await api("/ai/checkin", { method: "POST", body: { question: $("#aiQ").value } });
      $("#aiOut").innerHTML = r.ok ? `<div class="card">${md(r.text)}<small class="muted">${esc(r.model)} · ${today()}</small></div>` : `<div class="card flag">${esc(r.error)}</div>`;
    } finally { $("#aiAsk").disabled = false; }
  };
}, "AI check-in", "");

// ------------------------------------------------------------------ Excel & imports
route(/^\/data$/, async () => {
  view().innerHTML = `
    <div class="card"><h3>Export everything</h3><p class="muted">One Excel file with your workout log, weekly totals, KPIs, pain log, programs and exercise library.</p>
      <a class="btn primary" href="/api/excel/export">Download Excel export</a></div>
    <div class="card"><h3>Import a program</h3>
      <p class="muted" style="font-size:.85rem">Works with the Training Hub template, or an RP-style workbook with tabs named “Week 1”, “Week 2”… (Day, Muscle Group, Exercise, Sets, Reps, Weight, RPE/RIR, Notes). “SS” exercises become supersets, “AFAP”/“AMAP” are kept, a much lighter final week is marked as a deload, and progression rules are read from an “Exercise Table” tab.</p>
      <a href="/api/excel/program-template">Download the program template</a>
      <label>File (.xlsx or .csv)</label><input type="file" id="ipFile" accept=".xlsx,.xls,.csv">
      <label>Program name</label><input id="ipName" placeholder="My program">
      <div class="grid2"><div><label>Weeks (blank = from file)</label><input id="ipWeeks" inputmode="numeric"></div><div><label>Deload week(s) (blank = detect)</label><input id="ipDel" placeholder="e.g. 5"></div></div>
      <label class="row"><input type="checkbox" id="ipBuild"> File only has week 1: build the other weeks from its progression rules</label>
      <button class="primary" id="ipGo" style="margin-top:.5rem">Import program</button><div id="ipRes"></div></div>
    <div class="card"><h3>Import KPI history</h3><p class="muted" style="font-size:.85rem">A sheet with a Date column and one column per metric (Body Weight, Body Fat %…), or Date / Metric / Value rows. Duplicates are skipped.</p>
      <a href="/api/excel/kpi-template">Download the KPI template</a>
      <input type="file" id="ikFile" accept=".xlsx,.xls,.csv" style="margin-top:.5rem"><button class="primary" id="ikGo" style="margin-top:.5rem">Import KPIs</button><div id="ikRes"></div></div>
    <div class="card"><h3>Import from Strava</h3><p class="muted" style="font-size:.85rem">On strava.com: Settings → My Account → Download or Delete Your Account → Request your archive. Upload the <b>activities.csv</b> from it. Runs, rides, rows, swims and hikes come in as cardio; re-importing skips ones you already have. Set your max heart rate in Settings to get HR zones.</p>
      <label>Distances in the file are in</label><select id="isUnit"><option value="km">kilometres (Strava default)</option><option value="mi">miles</option></select>
      <input type="file" id="isFile" accept=".csv" style="margin-top:.5rem"><button class="primary" id="isGo" style="margin-top:.5rem">Import activities</button><div id="isRes"></div></div>`;
  const upload = async (fileId, path, extra, out) => {
    const f = $(fileId).files[0]; if (!f) return toast("Choose a file first", true);
    const fd = new FormData(); fd.append("file", f);
    Object.entries(extra).forEach(([k, v]) => v !== null && v !== "" && fd.append(k, v));
    $(out).innerHTML = `<p class="muted">Importing…</p>`;
    try { const r = await api(path, { method: "POST", body: fd }); cache.catalog = null; cache.categories = null; return r; }
    catch (e) { $(out).innerHTML = `<p style="color:var(--bad)">${esc(e.message)}</p>`; return null; }
  };
  $("#ipGo").onclick = async () => {
    const r = await upload("#ipFile", "/excel/import-program", { name: $("#ipName").value || ($("#ipFile").files[0]?.name || "Imported").replace(/\.\w+$/, ""), weeks: $("#ipWeeks").value,
      deload_weeks: $("#ipDel").value || "auto", build_from_week1: $("#ipBuild").checked }, "#ipRes");
    if (r) $("#ipRes").innerHTML = `<p>Imported <b>${esc(r.name)}</b> (${esc(r.format)}): ${r.weeks} weeks, ${r.prescriptions} prescriptions${r.deload_weeks.length ? `, deload week ${r.deload_weeks.join(", ")}` : ""}, ${r.new_catalog_items} new exercises. <a href="#/program/${r.program_id}">Open it</a></p>`;
  };
  $("#ikGo").onclick = async () => { const r = await upload("#ikFile", "/excel/import-kpis", {}, "#ikRes"); if (r) $("#ikRes").innerHTML = `<p>Added ${r.added} readings, skipped ${r.skipped_duplicates} duplicates.</p>`; };
  $("#isGo").onclick = async () => { const r = await upload("#isFile", "/import/activities", { distance_unit: $("#isUnit").value }, "#isRes"); if (r) $("#isRes").innerHTML = `<p>Added ${r.added} activities, skipped ${r.skipped_duplicates} already imported.</p>`; };
}, "Excel & imports", "");

// ------------------------------------------------------------------ Settings
route(/^\/settings$/, async () => {
  const st = await settings(true);
  const f = (k, label, hint = "", type = "text") => `<label>${label}</label><input id="s_${k}" type="${type}" value="${esc(st[k] ?? "")}" placeholder="${esc(hint)}">`;
  view().innerHTML = `
    <div class="card"><h3>Cardio guardrails</h3>
      ${f("aerobic_min_weekly", "Minimum cardio minutes per week", "150")}
      ${f("aerobic_max_weekly", "Maximum cardio minutes per week (optional)", "")}
      ${f("hi_share_max", "Max share of cardio in zones 4–5 (%)", "20")}
      ${f("ramp_max_pct", "Max weekly mileage increase (%)", "10")}
      ${f("max_hr", "Your max heart rate (for zones on imported activities)", "e.g. 188")}</div>
    <div class="card"><h3>AI check-ins</h3>
      ${f("training_goal", "Your current goal", "")}
      <label>Claude API key ${st.anthropic_api_key_set ? '<span class="badge good">saved</span>' : ""}</label><input id="s_anthropic_api_key" type="password" placeholder="${st.anthropic_api_key_set ? "leave blank to keep the saved key" : "sk-ant-…"}">
      <small class="muted">Optional. Get one at console.anthropic.com (separate from a Claude.ai subscription; billed per use). It's stored only in this app's database on your computer.</small>
      ${st.anthropic_api_key_set ? `<button class="small danger" id="sClearKey" style="margin-top:.4rem">Remove saved key</button>` : ""}
      ${f("ai_model", "Model", "claude-opus-5-5")}</div>
    <button class="primary block" id="sSave">Save settings</button>
    <p class="muted" style="font-size:.8rem;margin-top:1rem">Weights are in pounds and distances in miles throughout.</p>`;
  $("#sSave").onclick = async () => {
    const values = {};
    $$("[id^=s_]").forEach((el) => (values[el.id.slice(2)] = el.value));
    await api("/settings", { method: "PUT", body: { values } }); await settings(true); toast("Saved"); render();
  };
  $("#sClearKey") && ($("#sClearKey").onclick = async () => { await api("/settings/anthropic_api_key", { method: "DELETE" }); toast("Key removed"); render(); });
}, "Settings", "");

// ------------------------------------------------------------------ start
render();
