#!/usr/bin/env python3
"""
Build a fast multi-grid HTML visual QA workbench (fpv_timing_review_v9.html) showing
quarterly Sentinel-2 + Sentinel-1 time series for all 1,518 systems in Floating PV Atlas v9,
with automatic suspicion scoring to surface potentially wrong construction dates first.

Produces:
  ../fpv_timing_review_v9.html
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
OUT_HTML = WORKSPACE / "fpv_timing_review_v9.html"


def load_js_var(rel_path, var_name):
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text.split("window." + var_name + "=", 1)[1])[0]


def parse_osm_year(sd):
    if not sd:
        return None
    m = re.search(r"(19|20)\d{2}", str(sd))
    return int(m.group(0)) if m else None


def build_records():
    systems = load_js_var("data/systems.js", "FPV_SYSTEMS")
    ts = load_js_var("data/timeseries.js", "FPV_TS")
    by_ts = ts["byId"]
    periods = ts["periods"]
    p_idx = {p: i for i, p in enumerate(periods)}
    K = len(periods)

    records = []
    for s in systems:
        sid = s["id"]
        rec = by_ts.get(sid)
        if not rec:
            continue
        f = [round(v / 1e4, 3) for v in rec["f"]]
        s1 = [round(v / 1e4, 3) for v in rec["s1"]] if rec.get("u") else None
        bs = s.get("bs") or ""
        bh = s.get("bh") or ""
        bq = s.get("bq")
        i_bs = p_idx.get(bs, -1)
        i_bh = p_idx.get(bh, -1)

        # Compute suspicion flags & score
        flags = []
        score = 0
        max_f = max(f) if f else 0.0
        a = s["a"]

        # 1. Early blip: build_start triggered, then drops to <5% of max_f for >=2 quarters before build_end
        if i_bs >= 0 and i_bh > i_bs + 2 and max_f > 0:
            zeros_between = sum(1 for j in range(i_bs + 1, i_bh) if f[j] < 0.05 * max_f)
            if zeros_between >= 2:
                flags.append("early_blip")
                score += 40 + min(20, zeros_between * 3)

        # 2. Long build duration (>= 6 quarters)
        if bq is not None and bq >= 6:
            flags.append("long_build")
            score += 20 + min(25, (bq - 5) * 3)

        # 3. OSM start_date mismatch (>= 2 years off, ignoring pre-2017 censoring)
        osm_yr = parse_osm_year(s.get("sd"))
        by = s.get("by")
        if osm_yr and by and osm_yr > 2017 and by > 2017 and abs(by - osm_yr) >= 2:
            flags.append("osm_mismatch")
            score += 45

        # 4. Low peak optical detection (< 45% of mapped footprint)
        if a > 0 and max_f > 0 and max_f < 0.45 * a:
            flags.append("low_detect")
            score += 22

        # 5. Complete in 2017Q1 (left-censored or noisy early spike)
        if bh == "2017Q1":
            flags.append("pre_2017")
            score += 10

        # 6. Never detected
        if not bh:
            flags.append("undated")
            score += 15

        # 7. High S1 before build_start (possible dry pond / land / missed early build)
        if s1 and i_bs >= 4 and a > 0:
            pre_s1 = sorted(s1[:i_bs])
            med_pre = pre_s1[len(pre_s1) // 2]
            if med_pre > 0.50 * a:
                flags.append("high_pre_s1")
                score += 12

        # 8. S1 bridged quarters
        if s.get("s1b"):
            flags.append("s1_bridged")
            if s["s1b"] >= 4:
                score += 10

        cap_mw = s.get("cap") if s.get("cap") is not None else s.get("est")
        records.append({
            "id": sid,
            "name": s.get("name") or sid,
            "cn": s.get("cn") or "",
            "lat": round(s["lat"], 5),
            "lon": round(s["lon"], 5),
            "a": round(a, 3),
            "cap": round(cap_mw, 2) if cap_mw is not None else 0,
            "osm": s.get("osm"),
            "sd": s.get("sd") or "",
            "bs": bs,
            "bh": bh,
            "bq": bq if bq is not None else -1,
            "by": by or 0,
            "iBs": i_bs,
            "iBh": i_bh,
            "flags": flags,
            "score": score,
            "f": f,
            "s1": s1,
        })

    records.sort(key=lambda r: (-r["score"], -r["cap"], -r["a"]))
    return periods, records


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FPV Atlas v9 — Multi-Grid Timing QA Review (1,518 Systems)</title>
<style>
:root{
  --bg:#f6f7f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--red:#dc2626;--green:#15803d;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--sans);background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:20;background:var(--card);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;flex-direction:column;gap:8px;box-shadow:0 1px 4px rgba(15,23,42,.05)}
.h-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header h1{margin:0;font-size:15.5px;font-weight:700}
.stats{font-family:var(--mono);font-size:12px;color:var(--muted);display:flex;gap:12px}
.stats b{color:var(--ink)}
.spacer{flex:1}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:5px 10px;border-radius:7px;font-size:12px;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px}
.btn:hover{background:#f1f5f9;border-color:#cbd5e1}
.btn-primary{background:var(--blue);border-color:var(--blue);color:#fff}
.btn-primary:hover{background:#165a87}
.btn-flag{border-color:#fca5a5;color:#b91c1c;background:#fff}
.btn-flag:hover{background:#fef2f2}
.btn-flag.on{background:#dc2626;border-color:#dc2626;color:#fff}
.ctrl{padding:5px 8px;border:1px solid var(--line);border-radius:6px;font-size:12.5px;background:#fff}
.tabs{display:flex;gap:4px;flex-wrap:wrap}
.tab{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:3px 8px;border-radius:99px;font-size:11.5px;cursor:pointer}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.grid-wrap{padding:14px 16px}
.grid{display:grid;gap:12px;grid-template-columns:repeat(3,minmax(0,1fr))}
.grid.c2{grid-template-columns:repeat(2,minmax(0,1fr))}
.grid.c4{grid-template-columns:repeat(4,minmax(0,1fr))}
@media(max-width:1200px){.grid,.grid.c4{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:760px){.grid,.grid.c2,.grid.c4{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;transition:border-color .12s,box-shadow .12s}
.card.flagged{border-color:#ef4444;box-shadow:0 0 0 2px rgba(239,68,68,.15);background:#fffafa}
.c-head{display:flex;justify-content:space-between;align-items:flex-start;gap:6px}
.c-title{font-size:13px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
.c-sub{font-family:var(--mono);font-size:11px;color:var(--dim);display:flex;gap:7px;flex-wrap:wrap}
.c-sub b{color:var(--ink)}
.tags{display:flex;gap:4px;flex-wrap:wrap}
.tag{font-family:var(--mono);font-size:10px;padding:1px 5px;border-radius:99px;font-weight:600}
.t-early_blip{background:#fee2e2;color:#991b1b}
.t-osm_mismatch{background:#fce7f3;color:#9d174d}
.t-long_build{background:#fef3c7;color:#92400e}
.t-low_detect{background:#e0e7ff;color:#3730a3}
.t-pre_2017{background:#f1f5f9;color:#475569}
.t-undated{background:#f3f4f6;color:#6b7280}
.t-high_pre_s1{background:#ffedd5;color:#9a3412}
.t-s1_bridged{background:#dbeafe;color:#1e40af}
.svg-box svg{width:100%;height:auto;display:block}
.q-hit{fill:transparent;cursor:pointer}
.q-hit:hover{fill:rgba(29,111,165,.12)}
.c-foot{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding-top:4px;border-top:1px solid #f1f5f9}
.c-foot a{font-size:11px;color:var(--blue);text-decoration:none;font-family:var(--mono)}
.c-foot a:hover{text-decoration:underline}
.fix-row{display:flex;gap:5px;align-items:center;padding-top:4px}
.fix-row select,.fix-row input{font-size:11.5px;padding:4px 6px;border:1px solid #fca5a5;border-radius:6px;background:#fff}
.fix-row input{flex:1;min-width:0}
.pager{display:flex;justify-content:center;align-items:center;gap:10px;padding:14px 16px 28px;font-family:var(--mono);font-size:12.5px}
.legend-bar{display:flex;gap:14px;align-items:center;font-family:var(--mono);font-size:11px;color:var(--muted);flex-wrap:wrap}
.legend-bar span{display:inline-flex;align-items:center;gap:5px}
.sw{display:inline-block;width:10px;height:8px;border-radius:2px}
.ln{display:inline-block;width:12px;height:0;border-top:2px solid}
</style>
</head>
<body>
<header>
  <div class="h-row">
    <h1>FPV Atlas v9 · Construction Timing QA</h1>
    <div class="stats" id="stats"></div>
    <div class="spacer"></div>
    <select id="sortBy" class="ctrl" aria-label="Sort by">
      <option value="susp">Sort: Most suspicious</option>
      <option value="cap">Sort: Largest capacity</option>
      <option value="bq">Sort: Longest build (Q)</option>
      <option value="newest">Sort: Build year (newest)</option>
      <option value="oldest">Sort: Build year (oldest)</option>
    </select>
    <select id="colsSel" class="ctrl" aria-label="Grid columns">
      <option value="c2">2 columns</option>
      <option value="c3" selected>3 columns</option>
      <option value="c4">4 columns</option>
    </select>
    <button class="btn" id="btnImport" type="button">Import CSV</button>
    <input type="file" id="fileImport" accept=".csv" hidden>
    <button class="btn btn-primary" id="btnExport" type="button">Export Flagged CSV</button>
  </div>
  <div class="h-row">
    <input id="search" class="ctrl" type="search" placeholder="Search name, country, site_id…" style="width:220px">
    <div class="tabs" id="filterTabs">
      <button class="tab on" data-f="all">All</button>
      <button class="tab" data-f="susp">Suspicious</button>
      <button class="tab" data-f="early_blip">Early blip</button>
      <button class="tab" data-f="long_build">Long build (≥6Q)</button>
      <button class="tab" data-f="osm_mismatch">OSM mismatch</button>
      <button class="tab" data-f="low_detect">Low detect</button>
      <button class="tab" data-f="pre_2017">2017 Q1</button>
      <button class="tab" data-f="flagged">Flagged by me</button>
    </div>
    <div class="spacer"></div>
    <div class="legend-bar">
      <span><i class="sw" style="background:#0f766e"></i>S2 optical</span>
      <span><i class="ln" style="border-color:#1d6fa5"></i>S1 radar</span>
      <span><i class="ln" style="border-color:#16a34a;border-top-style:dashed"></i>Build start</span>
      <span><i class="ln" style="border-color:#d97706;border-top-style:dashed"></i>Build complete</span>
      <span>(click any quarter → Copernicus S2)</span>
    </div>
  </div>
</header>
<main class="grid-wrap">
  <div class="grid" id="grid"></div>
</main>
<div class="pager" id="pager"></div>
<script>
const PERIODS = __PERIODS__;
const RECORDS = __RECORDS__;
const STORAGE_KEY = 'fpv_v9_timing_qa_v1';
const PAGE_SIZE = 60;
const Q_OPTS = ['', 'pre-2017', ...PERIODS];

let flagsMap = {};
try { flagsMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let filter = 'all', sortBy = 'susp', query = '', page = 0, colsCls = 'c3';

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(flagsMap)); }

function copernicusUrl(c, period) {
  const y = +period.slice(0, 4), q = +period.slice(5);
  const m0 = (q - 1) * 3 + 1, m1 = q * 3;
  const lastDay = new Date(y, m1, 0).getDate();
  const pad = n => String(n).padStart(2, '0');
  const fromTime = `${y}-${pad(m0)}-01T00:00:00.000Z`;
  const toTime = `${y}-${pad(m1)}-${pad(lastDay)}T23:59:59.999Z`;
  const zoom = c.a >= 50 ? 14 : c.a >= 5 ? 15 : 16;
  return `https://browser.dataspace.copernicus.eu/?zoom=${zoom}&lat=${c.lat}&lng=${c.lon}&themeId=DEFAULT-THEME&datasetId=S2_L2A_CDAS&fromTime=${encodeURIComponent(fromTime)}&toTime=${encodeURIComponent(toTime)}&layerId=1_TRUE_COLOR&dateMode=MOSAIC&cloudCoverage=15&mosaickingOrder=leastCC`;
}

function filteredRecords() {
  const q = query.trim().toLowerCase();
  let arr = RECORDS.filter(r => {
    if (filter === 'susp' && r.score < 20) return false;
    else if (filter === 'flagged' && !flagsMap[r.id]?.flagged) return false;
    else if (!['all', 'susp', 'flagged'].includes(filter) && !r.flags.includes(filter)) return false;
    if (q && !(r.name.toLowerCase().includes(q) || r.cn.toLowerCase().includes(q) || r.id.toLowerCase().includes(q))) return false;
    return true;
  });
  arr = [...arr];
  if (sortBy === 'susp') arr.sort((a, b) => b.score - a.score || b.cap - a.cap);
  else if (sortBy === 'cap') arr.sort((a, b) => b.cap - a.cap || b.a - a.a);
  else if (sortBy === 'bq') arr.sort((a, b) => b.bq - a.bq || b.score - a.score);
  else if (sortBy === 'newest') arr.sort((a, b) => b.iBh - a.iBh || b.cap - a.cap);
  else if (sortBy === 'oldest') arr.sort((a, b) => (a.iBh < 0 ? 999 : a.iBh) - (b.iBh < 0 ? 999 : b.iBh) || b.cap - a.cap);
  return arr;
}

function miniChart(r) {
  const W = 380, H = 112, L = 28, R = 8, T = 8, B = 18;
  const iw = W - L - R, ih = H - T - B, K = PERIODS.length, step = iw / K;
  const maxY = Math.max(r.a, ...r.f, ...(r.s1 || []), 0.1) * 1.1;
  const Y = v => T + ih * (1 - v / maxY);
  let g = '';
  // Gridlines
  [0.5, 1.0].forEach(frac => {
    const y = Y(maxY * frac);
    g += `<line x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#f1f5f9"/>`;
  });
  // Footprint dashed line
  const yFp = Y(r.a);
  g += `<line x1="${L}" x2="${W - R}" y1="${yFp.toFixed(1)}" y2="${yFp.toFixed(1)}" stroke="#cbd5e1" stroke-dasharray="3 2"/>`;
  // S2 bars
  r.f.forEach((v, j) => {
    if (v <= 0) return;
    const x = L + j * step + 0.5, bw = Math.max(1.5, step - 1), y = Y(v), h = T + ih - y;
    g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.5, h).toFixed(1)}" fill="#0f766e" opacity="0.82"/>`;
  });
  // S1 line
  if (r.s1) {
    const pts = r.s1.map((v, j) => `${(L + (j + 0.5) * step).toFixed(1)},${Y(v).toFixed(1)}`).join(' ');
    g += `<polyline fill="none" stroke="#1d6fa5" stroke-width="1.4" points="${pts}"/>`;
  }
  // Build start & complete markers
  if (r.iBs >= 0) {
    const xs = L + (r.iBs + 0.5) * step;
    g += `<line x1="${xs.toFixed(1)}" x2="${xs.toFixed(1)}" y1="${T}" y2="${T + ih}" stroke="#16a34a" stroke-width="1.5" stroke-dasharray="3 2"/>`;
  }
  if (r.iBh >= 0) {
    const xe = L + (r.iBh + 0.5) * step;
    g += `<line x1="${xe.toFixed(1)}" x2="${xe.toFixed(1)}" y1="${T}" y2="${T + ih}" stroke="#d97706" stroke-width="1.7" stroke-dasharray="3 2"/>`;
  }
  // Clickable hit bars
  r.f.forEach((v, j) => {
    const tip = `${PERIODS[j]}: S2 ${v.toFixed(2)} ha${r.s1 ? ' · S1 ' + r.s1[j].toFixed(2) + ' ha' : ''} — click for Copernicus`;
    g += `<rect class="q-hit" data-id="${r.id}" data-q="${j}" x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}"><title>${tip}</title></rect>`;
  });
  // Axis labels
  g += `<text x="${L - 3}" y="${T + 7}" text-anchor="end" style="font:8.5px var(--mono);fill:#64748b">${maxY.toFixed(maxY >= 10 ? 0 : 1)}</text>`;
  g += `<text x="${L - 3}" y="${T + ih}" text-anchor="end" style="font:8.5px var(--mono);fill:#64748b">0</text>`;
  [2017, 2019, 2021, 2023, 2025].forEach(yr => {
    const j = (yr - 2017) * 4;
    g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 4}" text-anchor="middle" style="font:8.5px var(--mono);fill:#64748b">${yr}</text>`;
  });
  g += `<line x1="${L}" x2="${W - R}" y1="${T + ih}" y2="${T + ih}" stroke="#cbd5e1"/>`;
  return `<svg viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function render() {
  const list = filteredRecords();
  const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  if (page >= totalPages) page = totalPages - 1;
  const slice = list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const nFlagged = Object.values(flagsMap).filter(x => x.flagged).length;
  const nSusp = RECORDS.filter(r => r.score >= 20).length;
  document.getElementById('stats').innerHTML =
    `<span>Showing: <b>${list.length}</b> / ${RECORDS.length}</span>` +
    `<span>Suspicious: <b>${nSusp}</b></span>` +
    `<span>Flagged by me: <b style="color:#dc2626">${nFlagged}</b></span>`;

  const grid = document.getElementById('grid');
  grid.className = 'grid ' + (colsCls === 'c3' ? '' : colsCls);

  grid.innerHTML = slice.map(r => {
    const st = flagsMap[r.id] || {};
    const isFl = !!st.flagged;
    const tagHtml = r.flags.map(fl => `<span class="tag t-${fl}">${fl.replace('_', ' ')}</span>`).join('');
    const copStart = r.bs ? `<a href="${copernicusUrl(r, r.bs)}" target="_blank" rel="noopener">S2:${r.bs}↗</a>` : '';
    const copEnd = r.bh && r.bh !== r.bs ? `<a href="${copernicusUrl(r, r.bh)}" target="_blank" rel="noopener">S2:${r.bh}↗</a>` : '';
    const fixHtml = isFl ? `
      <div class="fix-row">
        <select class="f-end" data-id="${r.id}" title="Corrected completion quarter">
          ${Q_OPTS.map(q => `<option value="${q}" ${(st.correct_end || '') === q ? 'selected' : ''}>${q || 'Correct end…'}</option>`).join('')}
        </select>
        <input class="f-note" data-id="${r.id}" type="text" placeholder="Note (e.g. early glint, real date)…" value="${(st.note || '').replace(/"/g, '&quot;')}">
      </div>` : '';
    return `
      <article class="card ${isFl ? 'flagged' : ''}" data-card="${r.id}">
        <div class="c-head">
          <div style="min-width:0;flex:1">
            <div class="c-title" title="${r.name}">${r.name}</div>
            <div class="c-sub">
              <span>${r.cn}</span>
              <span>${r.a} ha</span>
              <span>${r.cap} MW</span>
              <span><b>${r.bs || '—'} → ${r.bh || 'undated'}</b>${r.bq >= 0 ? ` (${r.bq}Q)` : ''}</span>
              ${r.sd ? `<span>OSM:${r.sd}</span>` : ''}
            </div>
          </div>
          <button class="btn btn-flag ${isFl ? 'on' : ''}" data-flag="${r.id}" type="button">${isFl ? 'Flagged ✓' : 'Flag'}</button>
        </div>
        ${tagHtml ? `<div class="tags">${tagHtml}</div>` : ''}
        <div class="svg-box">${miniChart(r)}</div>
        <div class="c-foot">
          ${copStart} ${copEnd}
          <a href="${r.osm}" target="_blank" rel="noopener">OSM↗</a>
          <span class="spacer"></span>
          <span style="font-family:var(--mono);font-size:10px;color:#94a3b8">${r.id}</span>
        </div>
        ${fixHtml}
      </article>`;
  }).join('') || '<div style="padding:20px;color:#64748b">No systems match this filter.</div>';

  document.getElementById('pager').innerHTML = `
    <button class="btn" id="pPrev" ${page === 0 ? 'disabled' : ''}>← Prev page</button>
    <span>Page <b>${page + 1}</b> / ${totalPages} (${page * PAGE_SIZE + 1}–${Math.min((page + 1) * PAGE_SIZE, list.length)} of ${list.length})</span>
    <button class="btn" id="pNext" ${page + 1 >= totalPages ? 'disabled' : ''}>Next page →</button>`;
  document.getElementById('pPrev')?.addEventListener('click', () => { if (page > 0) { page--; render(); window.scrollTo(0, 0); } });
  document.getElementById('pNext')?.addEventListener('click', () => { if (page + 1 < totalPages) { page++; render(); window.scrollTo(0, 0); } });
}

document.getElementById('grid').addEventListener('click', e => {
  const fl = e.target.closest('button[data-flag]');
  if (fl) {
    const id = fl.dataset.flag;
    const cur = flagsMap[id] || {};
    if (cur.flagged) delete flagsMap[id];
    else flagsMap[id] = { flagged: true, correct_end: cur.correct_end || '', note: cur.note || '' };
    save(); render();
    return;
  }
  const hit = e.target.closest('.q-hit');
  if (hit) {
    const r = RECORDS.find(x => x.id === hit.dataset.id);
    if (r) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), '_blank', 'noopener');
  }
});
document.getElementById('grid').addEventListener('change', e => {
  if (e.target.classList.contains('f-end')) {
    const id = e.target.dataset.id;
    flagsMap[id] = { ...(flagsMap[id] || { flagged: true }), correct_end: e.target.value };
    save();
  }
});
document.getElementById('grid').addEventListener('input', e => {
  if (e.target.classList.contains('f-note')) {
    const id = e.target.dataset.id;
    flagsMap[id] = { ...(flagsMap[id] || { flagged: true }), note: e.target.value };
    save();
  }
});

document.getElementById('filterTabs').addEventListener('click', e => {
  const b = e.target.closest('.tab'); if (!b) return;
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x === b));
  filter = b.dataset.f; page = 0; render();
});
document.getElementById('sortBy').addEventListener('change', e => { sortBy = e.target.value; page = 0; render(); });
document.getElementById('colsSel').addEventListener('change', e => { colsCls = e.target.value; render(); });
document.getElementById('search').addEventListener('input', e => { query = e.target.value; page = 0; render(); });

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = ['site_id', 'name', 'country', 'area_ha', 'capacity_mw', 'osm_start_date', 'build_start', 'build_end', 'build_quarters', 'auto_flags', 'flagged', 'correct_end', 'note'];
  const esc = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const r of RECORDS) {
    const st = flagsMap[r.id];
    if (!st || !st.flagged) continue;
    rows.push([r.id, r.name, r.cn, r.a, r.cap, r.sd, r.bs, r.bh, r.bq >= 0 ? r.bq : '', r.flags.join(';'), '1', st.correct_end || '', st.note || ''].map(esc).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_timing_flags_v9.csv';
  a.click();
});

document.getElementById('btnImport').addEventListener('click', () => document.getElementById('fileImport').click());
document.getElementById('fileImport').addEventListener('change', e => {
  const f = e.target.files[0]; if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    const lines = reader.result.split(/\r?\n/).filter(Boolean);
    const parse = line => {
      const out = []; let cur = '', inQ = false;
      for (let i = 0; i < line.length; i++) {
        const ch = line[i];
        if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
        else if (ch === '"') inQ = !inQ;
        else if (ch === ',' && !inQ) { out.push(cur); cur = ''; }
        else cur += ch;
      }
      out.push(cur); return out;
    };
    const hdr = parse(lines[0]);
    const iId = hdr.indexOf('site_id'), iC = hdr.indexOf('correct_end'), iN = hdr.indexOf('note');
    for (let i = 1; i < lines.length; i++) {
      const r = parse(lines[i]);
      if (r[iId]) flagsMap[r[iId]] = { flagged: true, correct_end: r[iC] || '', note: r[iN] || '' };
    }
    save(); render();
  };
  reader.readAsText(f);
});

render();
</script>
</body>
</html>
"""


def main():
    periods, records = build_records()
    html = HTML_TEMPLATE.replace("__PERIODS__", json.dumps(periods)).replace(
        "__RECORDS__", json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    )
    OUT_HTML.write_text(html, encoding="utf-8")
    n_susp = sum(1 for r in records if r["score"] >= 20)
    n_blip = sum(1 for r in records if "early_blip" in r["flags"])
    n_long = sum(1 for r in records if "long_build" in r["flags"])
    n_osm = sum(1 for r in records if "osm_mismatch" in r["flags"])
    print(f"Wrote {OUT_HTML} ({len(records)} systems; suspicious={n_susp}, early_blip={n_blip}, long_build={n_long}, osm_mismatch={n_osm})")


if __name__ == "__main__":
    main()
