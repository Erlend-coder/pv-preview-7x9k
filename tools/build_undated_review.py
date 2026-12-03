#!/usr/bin/env python3
"""
Build a standalone HTML review workbench (fpv_undated_review_v9.html) for manually dating
the 49 undated systems in Floating PV Atlas v9 (20 never detected by Sentinel-2 + 29 recently
added systems not yet in the GEE export) using Copernicus Browser deep links.

Produces:
  ../fpv_undated_review_v9.html
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
OUT_HTML = WORKSPACE / "fpv_undated_review_v9.html"


def load_js_var(rel_path, var_name):
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text.split("window." + var_name + "=", 1)[1])[0]


def extract_undated():
    systems = load_js_var("data/systems.js", "FPV_SYSTEMS")
    ts = load_js_var("data/timeseries.js", "FPV_TS")
    by_ts = ts["byId"]
    periods = ts["periods"]

    items = []
    for s in systems:
        if s.get("bh"):
            continue
        in_gee = s["id"] in by_ts
        group = "never_detected" if s.get("nd") or in_gee else "not_in_gee"
        cap_mw = s.get("cap") if s.get("cap") is not None else s.get("est")
        rec = by_ts.get(s["id"])
        items.append({
            "id": s["id"],
            "name": s.get("name") or s["id"],
            "cn": s.get("cn") or "",
            "lat": round(s["lat"], 5),
            "lon": round(s["lon"], 5),
            "a": round(s["a"], 3),
            "cap": round(cap_mw, 2) if cap_mw is not None else None,
            "capSrc": s.get("src"),
            "osm": s.get("osm"),
            "sd": s.get("sd") or "",
            "group": group,
            "s1": [round(v / 1e4, 3) for v in rec["s1"]] if (rec and rec.get("u") and rec.get("s1")) else None,
        })

    # Sort never_detected first (by capacity desc), then not_in_gee (by capacity desc)
    items.sort(key=lambda x: (0 if x["group"] == "never_detected" else 1, -(x["cap"] or 0), -x["a"]))
    return periods, items


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FPV Atlas v9 — Undated &amp; Never-Detected Systems Review</title>
<style>
:root{
  --bg:#f6f7f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--green:#15803d;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--sans);background:var(--bg);color:var(--ink);height:100vh;display:flex;flex-direction:column;overflow:hidden}
header{background:var(--card);border-bottom:1px solid var(--line);padding:10px 18px;display:flex;align-items:center;gap:16px;flex-wrap:wrap}
header h1{margin:0;font-size:16px;font-weight:700}
.stats-pill{display:flex;gap:12px;font-size:12.5px;color:var(--muted);font-family:var(--mono)}
.stats-pill b{color:var(--ink)}
.hdr-actions{margin-left:auto;display:flex;gap:8px;align-items:center}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:6px 11px;border-radius:7px;font-size:12.5px;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:5px}
.btn:hover{background:#f1f5f9;border-color:#cbd5e1}
.btn-primary{background:var(--blue);border-color:var(--blue);color:#fff}
.btn-primary:hover{background:#165a87}
.btn-sm{padding:4px 8px;font-size:12px}
.main{flex:1;display:grid;grid-template-columns:340px 1fr;min-height:0}
.sidebar{background:var(--card);border-right:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
.sb-controls{padding:10px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:8px}
.sb-controls input{width:100%;padding:6px 9px;border:1px solid var(--line);border-radius:6px;font-size:13px}
.tabs{display:flex;gap:4px;flex-wrap:wrap}
.tab{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:3px 8px;border-radius:99px;font-size:11.5px;cursor:pointer}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.queue{flex:1;overflow-y:auto;padding:6px}
.q-item{width:100%;text-align:left;background:none;border:1px solid transparent;border-radius:8px;padding:8px 10px;cursor:pointer;display:flex;flex-direction:column;gap:3px;margin-bottom:3px}
.q-item:hover{background:#f8fafc}
.q-item.on{background:#eff6ff;border-color:#93c5fd}
.q-top{display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:13px;font-weight:600}
.q-name{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.q-sub{display:flex;gap:6px;align-items:center;font-size:11.5px;color:var(--dim);font-family:var(--mono);flex-wrap:wrap}
.badge{font-size:10.5px;padding:1px 6px;border-radius:99px;font-weight:600;font-family:var(--mono);white-space:nowrap}
.b-nd{background:#fef3c7;color:#92400e}
.b-new{background:#dbeafe;color:#1e40af}
.b-done{background:#dcfce7;color:#166534}
.pane{overflow-y:auto;padding:18px 24px;display:flex;flex-direction:column;gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.sys-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.sys-head h2{margin:0;font-size:20px}
.sys-meta{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-top:6px;font-family:var(--mono)}
.sys-meta b{color:var(--ink)}
.yr-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(122px,1fr));gap:6px;margin-top:10px}
.yr-box{border:1px solid var(--line);border-radius:8px;padding:6px 8px;background:#f8fafc;display:flex;flex-direction:column;gap:4px}
.yr-box .y{font-family:var(--mono);font-size:12px;font-weight:700;color:var(--ink)}
.yr-qs{display:flex;gap:3px}
.q-link{flex:1;text-align:center;font-family:var(--mono);font-size:11px;padding:3px 0;border-radius:5px;border:1px solid var(--line);background:#fff;color:var(--blue);text-decoration:none}
.q-link:hover{background:#eff6ff;border-color:#93c5fd;font-weight:700}
.form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;align-items:end}
.field label{display:block;font-size:12px;font-weight:600;color:var(--muted);margin-bottom:4px}
.field select,.field input{width:100%;padding:7px 9px;border:1px solid var(--line);border-radius:7px;font-size:13px;background:#fff}
.quick-row{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}
.nav-row{display:flex;justify-content:space-between;align-items:center;margin-top:12px;padding-top:10px;border-top:1px solid var(--line);font-size:12px;color:var(--dim)}
.chart-wrap svg{width:100%;height:auto;display:block}
</style>
</head>
<body>
<header>
  <h1>FPV Atlas v9 · Undated &amp; Never-Detected Systems</h1>
  <div class="stats-pill" id="statsPill"></div>
  <div class="hdr-actions">
    <button class="btn" id="btnImport" type="button">Import CSV</button>
    <input type="file" id="fileImport" accept=".csv" hidden>
    <button class="btn btn-primary" id="btnExport" type="button">Export Dates CSV</button>
  </div>
</header>
<div class="main">
  <aside class="sidebar">
    <div class="sb-controls">
      <input id="search" type="search" placeholder="Search name, country, site_id…">
      <div class="tabs" id="filterTabs">
        <button class="tab on" data-f="all">All</button>
        <button class="tab" data-f="never_detected">Never detected</button>
        <button class="tab" data-f="not_in_gee">Not in GEE</button>
        <button class="tab" data-f="todo">Undated</button>
        <button class="tab" data-f="done">Dated</button>
      </div>
    </div>
    <div class="queue" id="queue"></div>
  </aside>
  <section class="pane" id="pane"></section>
</div>
<script>
const PERIODS = __PERIODS__;
const ITEMS = __ITEMS__;
const STORAGE_KEY = 'fpv_v9_undated_dates_v1';
const YEARS = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026];
const Q_OPTS = ['', 'pre-2017', ...PERIODS];

let dates = {};
try { dates = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let filter = 'all', query = '', curId = ITEMS[0]?.id || null;

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(dates)); }

function copernicusUrl(c, period) {
  const y = +period.slice(0, 4), q = +period.slice(5);
  const m0 = (q - 1) * 3 + 1, m1 = q * 3;
  const lastDay = new Date(y, m1, 0).getDate();
  const pad = n => String(n).padStart(2, '0');
  const fromTime = `${y}-${pad(m0)}-01T00:00:00.000Z`;
  const toTime = `${y}-${pad(m1)}-${pad(lastDay)}T23:59:59.999Z`;
  const zoom = c.a >= 50 ? 14 : c.a >= 5 ? 15 : 16;
  return `https://browser.dataspace.copernicus.eu/?zoom=${zoom}&lat=${c.lat}&lng=${c.lon}&themeId=DEFAULT-THEME&datasetId=S2_L2A_CDAS&fromTime=${encodeURIComponent(fromTime)}&toTime=${encodeURIComponent(toTime)}&layerId=1_TRUE_COLOR&dateMode=MOSAIC&cloudCoverage=20&mosaickingOrder=leastCC`;
}

function gmapsUrl(c) { return `https://www.google.com/maps/@${c.lat},${c.lon},17z/data=!3m1!1e3`; }

function isDone(id) {
  const r = dates[id];
  return !!(r && (r.build_end || (r.status && r.status !== '')));
}

function visibleList() {
  const q = query.trim().toLowerCase();
  return ITEMS.filter(c => {
    if (filter === 'never_detected' && c.group !== 'never_detected') return false;
    if (filter === 'not_in_gee' && c.group !== 'not_in_gee') return false;
    if (filter === 'todo' && isDone(c.id)) return false;
    if (filter === 'done' && !isDone(c.id)) return false;
    if (q && !(c.name.toLowerCase().includes(q) || c.cn.toLowerCase().includes(q) || c.id.toLowerCase().includes(q))) return false;
    return true;
  });
}

function renderStats() {
  const nd = ITEMS.filter(x => x.group === 'never_detected');
  const ng = ITEMS.filter(x => x.group === 'not_in_gee');
  const doneAll = ITEMS.filter(x => isDone(x.id)).length;
  const doneNd = nd.filter(x => isDone(x.id)).length;
  const doneNg = ng.filter(x => isDone(x.id)).length;
  document.getElementById('statsPill').innerHTML =
    `<span>Completed: <b>${doneAll}/${ITEMS.length}</b></span>` +
    `<span>Never detected: <b>${doneNd}/${nd.length}</b></span>` +
    `<span>Not in GEE: <b>${doneNg}/${ng.length}</b></span>`;
}

function renderQueue() {
  const list = visibleList();
  document.getElementById('queue').innerHTML = list.map(c => {
    const r = dates[c.id] || {};
    const gb = c.group === 'never_detected' ? '<span class="badge b-nd">Never det.</span>' : '<span class="badge b-new">New</span>';
    const db = isDone(c.id) ? `<span class="badge b-done">${r.build_end || r.status}</span>` : '';
    return `<button class="q-item ${c.id === curId ? 'on' : ''}" data-id="${c.id}">
      <div class="q-top"><span class="q-name">${c.name}</span>${gb}</div>
      <div class="q-sub"><span>${c.cn}</span><span>${c.a} ha</span><span>${c.cap != null ? c.cap + ' MW' : ''}</span>${db}</div>
    </button>`;
  }).join('') || '<div style="padding:14px;color:#64748b;font-size:13px">No systems match filter.</div>';
}

function buildS1Chart(c) {
  if (!c.s1) return '';
  const W = 820, H = 130, L = 42, R = 14, T = 20, B = 24;
  const iw = W - L - R, ih = H - T - B, K = PERIODS.length, step = iw / K;
  const maxY = Math.max(c.a, ...c.s1, 0.2) * 1.15;
  const Y = v => T + ih * (1 - v / maxY);
  let g = '';
  for (let i = 0; i <= 2; i++) {
    const v = maxY * i / 2, y = Y(v);
    g += `<line x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>`;
    g += `<text x="${L - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end" style="font:10px var(--mono);fill:#64748b">${v.toFixed(1)}</text>`;
  }
  g += `<line x1="${L}" x2="${W - R}" y1="${Y(c.a).toFixed(1)}" y2="${Y(c.a).toFixed(1)}" stroke="#94a3b8" stroke-dasharray="4 3"/>`;
  const pts = c.s1.map((v, j) => `${(L + (j + 0.5) * step).toFixed(1)},${Y(v).toFixed(1)}`).join(' ');
  g += `<polyline fill="none" stroke="#1d6fa5" stroke-width="2" points="${pts}"/>`;
  PERIODS.forEach((p, j) => {
    if (p.endsWith('Q1')) g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 6}" text-anchor="middle" style="font:10px var(--mono);fill:#64748b">${p.slice(0, 4)}</text>`;
  });
  g += `<text x="${L}" y="12" style="font:10.5px var(--mono);fill:#1d6fa5">Sentinel-1 radar non-water area (ha) — hint only (responds to many non-water surfaces)</text>`;
  return `<div class="card chart-wrap"><svg viewBox="0 0 ${W} ${H}">${g}</svg></div>`;
}

function renderPane() {
  const c = ITEMS.find(x => x.id === curId) || visibleList()[0];
  if (!c) { document.getElementById('pane').innerHTML = '<div class="card">No system selected.</div>'; return; }
  curId = c.id;
  const r = dates[c.id] || {};
  const list = visibleList();
  const idx = list.findIndex(x => x.id === c.id);
  const optHtml = sel => Q_OPTS.map(q => `<option value="${q}" ${sel === q ? 'selected' : ''}>${q || '— select —'}</option>`).join('');

  document.getElementById('pane').innerHTML = `
    <div class="card">
      <div class="sys-head">
        <div>
          <h2>${c.name} <span class="badge ${c.group === 'never_detected' ? 'b-nd' : 'b-new'}" style="vertical-align:middle">${c.group === 'never_detected' ? 'Never detected by S2' : 'Newly added (not in GEE)'}</span></h2>
          <div class="sys-meta">
            <span><b>ID:</b> ${c.id}</span>
            <span><b>Country:</b> ${c.cn}</span>
            <span><b>Area:</b> ${c.a} ha</span>
            <span><b>Capacity:</b> ${c.cap != null ? c.cap + ' MW (' + c.capSrc + ')' : '—'}</span>
            ${c.sd ? `<span><b>OSM start_date:</b> ${c.sd}</span>` : ''}
            <span><b>Coords:</b> ${c.lat}, ${c.lon}</span>
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <a class="btn" href="${c.osm}" target="_blank" rel="noopener">OSM ↗</a>
          <a class="btn" href="${gmapsUrl(c)}" target="_blank" rel="noopener">Google Maps ↗</a>
        </div>
      </div>

      <div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--line)">
        <div style="font-size:12px;font-weight:600;color:#475569">Open quarter in Copernicus Browser (Sentinel-2 True Color):</div>
        <div class="yr-grid">
          ${YEARS.map(y => `
            <div class="yr-box">
              <div class="y">${y}</div>
              <div class="yr-qs">
                ${[1,2,3,4].map(q => `<a class="q-link" href="${copernicusUrl(c, y + 'Q' + q)}" target="_blank" rel="noopener">Q${q}</a>`).join('')}
              </div>
            </div>`).join('')}
        </div>
      </div>
    </div>

    ${buildS1Chart(c)}

    <div class="card">
      <div class="form-grid">
        <div class="field">
          <label for="fEnd">Build complete quarter</label>
          <select id="fEnd">${optHtml(r.build_end || '')}</select>
        </div>
        <div class="field">
          <label for="fStart">Build start quarter (optional)</label>
          <select id="fStart">${optHtml(r.build_start || '')}</select>
        </div>
        <div class="field">
          <label for="fStatus">Special status (if undatable)</label>
          <select id="fStatus">
            ${[
              ['', '— normal / dated —'],
              ['too_small', 'Too small / not visible in S2'],
              ['under_construction', 'Under construction'],
              ['removed', 'Removed / gone'],
              ['not_fpv', 'Not FPV / polygon issue'],
            ].map(([v, l]) => `<option value="${v}" ${(r.status || '') === v ? 'selected' : ''}>${l}</option>`).join('')}
          </select>
        </div>
      </div>
      <div class="quick-row">
        <button class="btn btn-sm" id="qPre2017" type="button">Built pre-2017</button>
        <button class="btn btn-sm" id="qSameStart" type="button">Start = Complete</button>
        <button class="btn btn-sm" id="qTooSmall" type="button">Too small for S2</button>
        <button class="btn btn-sm" id="qClear" type="button">Clear</button>
      </div>
      <div class="field" style="margin-top:10px">
        <label for="fNote">Notes (source, exact date, etc.)</label>
        <input id="fNote" type="text" placeholder="e.g., visible in 2026Q2, or from news/OSM start_date…" value="${(r.note || '').replace(/"/g, '&quot;')}">
      </div>
      <div class="nav-row">
        <span>${idx >= 0 ? (idx + 1) + ' / ' + list.length : ''} · Use ← / → keys to navigate</span>
        <div style="display:flex;gap:8px">
          <button class="btn" id="btnPrev" type="button">← Prev</button>
          <button class="btn btn-primary" id="btnNext" type="button">Save &amp; Next →</button>
        </div>
      </div>
    </div>
  `;

  const sync = () => {
    dates[c.id] = {
      build_end: document.getElementById('fEnd').value,
      build_start: document.getElementById('fStart').value,
      status: document.getElementById('fStatus').value,
      note: document.getElementById('fNote').value,
    };
    save(); renderStats(); renderQueue();
  };
  document.getElementById('fEnd').addEventListener('change', sync);
  document.getElementById('fStart').addEventListener('change', sync);
  document.getElementById('fStatus').addEventListener('change', sync);
  document.getElementById('fNote').addEventListener('input', sync);
  document.getElementById('qPre2017').addEventListener('click', () => {
    document.getElementById('fEnd').value = 'pre-2017';
    document.getElementById('fStart').value = 'pre-2017';
    sync();
  });
  document.getElementById('qSameStart').addEventListener('click', () => {
    document.getElementById('fStart').value = document.getElementById('fEnd').value;
    sync();
  });
  document.getElementById('qTooSmall').addEventListener('click', () => {
    document.getElementById('fStatus').value = 'too_small';
    sync(); step(1);
  });
  document.getElementById('qClear').addEventListener('click', () => { delete dates[c.id]; save(); updateAll(); });
  document.getElementById('btnPrev').addEventListener('click', () => step(-1));
  document.getElementById('btnNext').addEventListener('click', () => step(1));
}

function step(delta) {
  const list = visibleList();
  const idx = list.findIndex(x => x.id === curId);
  if (idx < 0) return;
  const next = list[idx + delta];
  if (next) { curId = next.id; updateAll(); }
}

function updateAll() { renderStats(); renderQueue(); renderPane(); }

document.getElementById('queue').addEventListener('click', e => {
  const b = e.target.closest('.q-item'); if (!b) return;
  curId = b.dataset.id; updateAll();
});
document.getElementById('filterTabs').addEventListener('click', e => {
  const b = e.target.closest('.tab'); if (!b) return;
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x === b));
  filter = b.dataset.f;
  const list = visibleList();
  if (list.length && !list.some(x => x.id === curId)) curId = list[0].id;
  updateAll();
});
document.getElementById('search').addEventListener('input', e => { query = e.target.value; updateAll(); });
document.addEventListener('keydown', e => {
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight') { e.preventDefault(); step(1); }
  else if (e.key === 'ArrowLeft') { e.preventDefault(); step(-1); }
});

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = ['site_id', 'name', 'country', 'group', 'area_ha', 'capacity_mw', 'osm_start_date', 'build_start', 'build_end', 'status', 'note'];
  const esc = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const c of ITEMS) {
    const r = dates[c.id] || {};
    rows.push([c.id, c.name, c.cn, c.group, c.a, c.cap ?? '', c.sd, r.build_start || '', r.build_end || '', r.status || '', r.note || ''].map(esc).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_undated_dates_v9.csv';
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
    const iId = hdr.indexOf('site_id'), iS = hdr.indexOf('build_start'), iE = hdr.indexOf('build_end'), iSt = hdr.indexOf('status'), iN = hdr.indexOf('note');
    for (let i = 1; i < lines.length; i++) {
      const r = parse(lines[i]);
      if (r[iId] && (r[iS] || r[iE] || r[iSt] || r[iN])) {
        dates[r[iId]] = { build_start: r[iS] || '', build_end: r[iE] || '', status: r[iSt] || '', note: r[iN] || '' };
      }
    }
    save(); updateAll();
  };
  reader.readAsText(f);
});

updateAll();
</script>
</body>
</html>
"""


def main():
    periods, items = extract_undated()
    html = HTML_TEMPLATE.replace("__PERIODS__", json.dumps(periods)).replace(
        "__ITEMS__", json.dumps(items, ensure_ascii=False)
    )
    OUT_HTML.write_text(html, encoding="utf-8")
    n_nd = sum(1 for x in items if x["group"] == "never_detected")
    n_ng = sum(1 for x in items if x["group"] == "not_in_gee")
    print(f"Wrote {OUT_HTML} ({len(items)} undated systems: {n_nd} never detected, {n_ng} not yet in GEE)")


if __name__ == "__main__":
    main()
