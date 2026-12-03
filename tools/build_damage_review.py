#!/usr/bin/env python3
"""
Build a standalone, zero-dependency HTML review workbench (fpv_damage_review_v9.html)
for visually validating and tuning the Floating PV Atlas v9 damage & removal detector
using Copernicus Browser (Sentinel-2) deep links.

Produces:
  ../fpv_damage_review_v9.html   (double-click to open in any browser; auto-saves in localStorage)
"""
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
OUT_HTML = WORKSPACE / "fpv_damage_review_v9.html"


def load_js_var(rel_path, var_name):
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text.split("window." + var_name + "=", 1)[1])[0]


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def extract_candidates():
    systems = load_js_var("data/systems.js", "FPV_SYSTEMS")
    ts = load_js_var("data/timeseries.js", "FPV_TS")
    by_ts = ts["byId"]
    periods = ts["periods"]
    K = len(periods)

    candidates = []
    for s in systems:
        rec = by_ts.get(s["id"])
        if not rec or not rec["u"] or not rec["f"] or not rec["s1"] or len(rec["f"]) < 6:
            continue
        f = [v / 1e4 for v in rec["f"]]
        s1 = [v / 1e4 for v in rec["s1"]]
        obs = rec["obs"]
        usual = sum(sorted(f)[-4:]) / 4.0
        if usual < max(s["a"] * 0.40, 0.15):
            continue
        first_full = next((j for j, v in enumerate(f) if v >= 0.70 * usual), -1)
        if first_full < 0:
            continue
        op_idx = [j for j in range(first_full, K) if f[j] >= 0.50 * usual]
        if len(op_idx) < 3:
            continue
        last_healthy = op_idx[-1]
        s1_base = statistics.median([s1[j] for j in op_idx])
        if s1_base < max(s["a"] * 0.30, 0.10):
            continue

        f_op = [f[j] / usual for j in op_idx]
        s1_op = [s1[j] / s1_base for j in op_idx]
        f_med, s1_med = statistics.median(f_op), statistics.median(s1_op)
        f_mad = statistics.median([abs(x - f_med) for x in f_op])
        s1_mad = statistics.median([abs(x - s1_med) for x in s1_op])
        stab = clamp(1.0 - 2.0 * (f_mad + s1_mad), 0.0, 1.0)
        size_s = clamp(math.log10(max(s["a"], 0.1) * 10.0) / 2.2, 0.0, 1.0)

        hit = None

        # ── TIER A: Current v9 detector rules ─────────────────────────────────
        # A1: Removal
        if (
            first_full < K - 3
            and f[K - 2] < 0.15 * usual
            and f[K - 1] < 0.15 * usual
            and s1[K - 2] < 0.35 * s1_base
            and s1[K - 1] < 0.35 * s1_base
        ):
            q_ev = min(last_healthy + 1, K - 1)
            dur = K - q_ev
            opt_d = 1.0 - (f[K - 1] + f[K - 2]) / (2.0 * usual)
            rad_d = 1.0 - (s1[K - 1] + s1[K - 2]) / (2.0 * s1_base)
            conf = round(100 * (0.40 * min(opt_d, rad_d) + 0.25 * stab + 0.20 * min(1.0, dur / 4.0) + 0.15 * size_s))
            hit = ("A", "removal", q_ev, opt_d, rad_d, stab, dur, conf)

        # A2: Mid-life drop
        if hit is None and last_healthy > first_full + 1:
            dip_js = [j for j in range(first_full + 1, last_healthy) if f[j] < 0.70 * usual and s1[j] < 0.70 * s1_base]
            if dip_js:
                min_j = min(dip_js, key=lambda j: f[j] / usual + s1[j] / s1_base)
                opt_d = 1.0 - f[min_j] / usual
                rad_d = 1.0 - s1[min_j] / s1_base
                if not (min(opt_d, rad_d) < 0.45 and stab < 0.55):
                    dur = 1
                    for d in (-1, 1):
                        kk = min_j + d
                        while kk in dip_js:
                            dur += 1
                            kk += d
                    agree = 1.0 - abs(opt_d - rad_d)
                    conf = round(100 * (0.38 * min(opt_d, rad_d) + 0.22 * agree + 0.20 * stab + 0.10 * min(1.0, dur / 3.0) + 0.10 * size_s))
                    hit = ("A", "mid_dip", min_j, opt_d, rad_d, stab, dur, conf)

        # A3: Sustained partial damage / step-down
        if hit is None and K - first_full >= 6:
            best = None
            for t in range(first_full + 4, K - 1):
                pre_f, post_f = f[first_full:t], f[t:]
                pre_s1, post_s1 = s1[first_full:t], s1[t:]
                pf_med, qf_med = statistics.median(pre_f), statistics.median(post_f)
                ps_med, qs_med = statistics.median(pre_s1), statistics.median(post_s1)
                if pf_med < 0.70 * usual or ps_med < max(s["a"] * 0.30, 0.10):
                    continue
                opt_d, rad_d = 1.0 - qf_med / pf_med, 1.0 - qs_med / ps_med
                if min(opt_d, rad_d) < 0.18 or max(opt_d, rad_d) < 0.25:
                    continue
                pre_stab = clamp(
                    1.0 - 2.0 * (
                        statistics.median([abs(x / pf_med - 1.0) for x in pre_f])
                        + statistics.median([abs(x / ps_med - 1.0) for x in pre_s1])
                    ),
                    0.0,
                    1.0,
                )
                if pre_stab < 0.75:
                    continue
                cons = sum(1 for a, b in zip(post_f, post_s1) if a <= 0.85 * pf_med and b <= 0.85 * ps_med) / len(post_f)
                if cons < 0.75:
                    continue
                sc = min(opt_d, rad_d) + 0.3 * max(opt_d, rad_d)
                if best is None or sc > best[0]:
                    best = (sc, t, opt_d, rad_d, pre_stab, len(post_f))
            if best:
                _, t, opt_d, rad_d, pre_stab, dur = best
                conf = round(100 * (0.35 * min(opt_d, rad_d) + 0.15 * max(opt_d, rad_d) + 0.25 * pre_stab + 0.15 * min(1.0, dur / 4.0) + 0.10 * size_s))
                hit = ("A", "step_down", t, opt_d, rad_d, pre_stab, dur, conf)

        # ── TIER B: Borderline / relaxed candidates (for recall & threshold tuning) ──
        if hit is None:
            # B1: Optical-only removal (S1 stayed high, e.g. dry reservoir or floaters left)
            if first_full < K - 3 and f[K - 2] < 0.25 * usual and f[K - 1] < 0.25 * usual:
                q_ev = min(last_healthy + 1, K - 1)
                dur = K - q_ev
                opt_d = 1.0 - (f[K - 1] + f[K - 2]) / (2.0 * usual)
                rad_d = 1.0 - (s1[K - 1] + s1[K - 2]) / (2.0 * s1_base)
                conf = round(100 * max(0.0, 0.35 * opt_d + 0.20 * max(0.0, rad_d) + 0.25 * stab + 0.10 * min(1.0, dur / 4.0) + 0.10 * size_s))
                hit = ("B", "b_rem_opt", q_ev, opt_d, rad_d, stab, dur, conf)

        if hit is None and last_healthy > first_full + 1:
            dip_js = [
                j for j in range(first_full + 1, last_healthy)
                if (f[j] < 0.78 * usual and s1[j] < 0.78 * s1_base) or (f[j] < 0.45 * usual and s1[j] < 0.88 * s1_base)
            ]
            if dip_js and stab >= 0.45:
                min_j = min(dip_js, key=lambda j: f[j] / usual + s1[j] / s1_base)
                opt_d = 1.0 - f[min_j] / usual
                rad_d = 1.0 - s1[min_j] / s1_base
                dur = 1
                for d in (-1, 1):
                    kk = min_j + d
                    while kk in dip_js:
                        dur += 1
                        kk += d
                agree = 1.0 - abs(opt_d - rad_d)
                conf = round(100 * max(0.0, 0.38 * min(opt_d, rad_d) + 0.22 * agree + 0.20 * stab + 0.10 * min(1.0, dur / 3.0) + 0.10 * size_s))
                hit = ("B", "b_dip", min_j, opt_d, rad_d, stab, dur, conf)

        if hit is None and K - first_full >= 6:
            best = None
            for t in range(first_full + 4, K - 1):
                pre_f, post_f = f[first_full:t], f[t:]
                pre_s1, post_s1 = s1[first_full:t], s1[t:]
                pf_med, qf_med = statistics.median(pre_f), statistics.median(post_f)
                ps_med, qs_med = statistics.median(pre_s1), statistics.median(post_s1)
                if pf_med < 0.70 * usual or ps_med < max(s["a"] * 0.30, 0.10):
                    continue
                opt_d, rad_d = 1.0 - qf_med / pf_med, 1.0 - qs_med / ps_med
                if min(opt_d, rad_d) < 0.14 or max(opt_d, rad_d) < 0.20:
                    continue
                pre_stab = clamp(
                    1.0 - 2.0 * (
                        statistics.median([abs(x / pf_med - 1.0) for x in pre_f])
                        + statistics.median([abs(x / ps_med - 1.0) for x in pre_s1])
                    ),
                    0.0,
                    1.0,
                )
                if pre_stab < 0.60:
                    continue
                cons = sum(1 for a, b in zip(post_f, post_s1) if a <= 0.88 * pf_med and b <= 0.88 * ps_med) / len(post_f)
                if cons < 0.65:
                    continue
                sc = min(opt_d, rad_d) + 0.3 * max(opt_d, rad_d)
                if best is None or sc > best[0]:
                    best = (sc, t, opt_d, rad_d, pre_stab, len(post_f))
            if best:
                _, t, opt_d, rad_d, pre_stab, dur = best
                conf = round(100 * (0.35 * min(opt_d, rad_d) + 0.15 * max(opt_d, rad_d) + 0.25 * pre_stab + 0.15 * min(1.0, dur / 4.0) + 0.10 * size_s))
                hit = ("B", "b_step", t, opt_d, rad_d, pre_stab, dur, conf)

        if hit is None:
            continue

        tier, rule, q_ev, opt_d, rad_d, st_val, dur, conf = hit
        # Choose clean Before & After quarters for 1-click Copernicus comparison
        pre_cands = [j for j in range(first_full, q_ev) if f[j] >= 0.75 * usual and obs[j] >= 80]
        q_before = pre_cands[-1] if pre_cands else max(first_full, q_ev - 2)
        if rule in ("removal", "b_rem_opt", "step_down", "b_step"):
            q_after = K - 1
        else:
            post_cands = [j for j in range(q_ev + 1, K) if f[j] >= 0.75 * usual and obs[j] >= 80]
            q_after = post_cands[0] if post_cands else K - 1

        cap_mw = s.get("cap") if s.get("cap") is not None else s.get("est")
        candidates.append({
            "id": s["id"],
            "name": s.get("name") or s["id"],
            "cn": s.get("cn") or "",
            "lat": round(s["lat"], 5),
            "lon": round(s["lon"], 5),
            "a": round(s["a"], 3),
            "cap": round(cap_mw, 2) if cap_mw is not None else None,
            "capSrc": s.get("src"),
            "osm": s.get("osm"),
            "bh": s.get("bh") or "",
            "tier": tier,
            "rule": rule,
            "qEv": q_ev,
            "qBefore": q_before,
            "qAfter": q_after,
            "optD": round(opt_d * 100, 1),
            "radD": round(rad_d * 100, 1),
            "stab": round(st_val, 3),
            "dur": dur,
            "conf": conf,
            "f": [round(v, 3) for v in f],
            "s1": [round(v, 3) for v in s1],
            "obs": obs,
        })

    # Sort Tier A first (highest conf first), then Tier B (highest conf first)
    candidates.sort(key=lambda c: (0 if c["tier"] == "A" else 1, -c["conf"], -(c["cap"] or 0)))
    return periods, candidates


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FPV Atlas v9 — Damage &amp; Removal Validation Workbench</title>
<style>
:root{
  --bg:#f6f7f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--red:#dc2626;--green:#15803d;--purple:#7c3aed;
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
.btn-amber{background:#fef3c7;border-color:#f59e0b;color:#92400e}
.btn-amber:hover{background:#fde68a}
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
.q-sub{display:flex;gap:6px;align-items:center;font-size:11.5px;color:var(--dim);font-family:var(--mono)}
.badge{font-size:10.5px;padding:1px 6px;border-radius:99px;font-weight:600;font-family:var(--mono);white-space:nowrap}
.b-A{background:#dbeafe;color:#1e40af}
.b-B{background:#f1f5f9;color:#475569}
.v-damage{background:#fef3c7;color:#92400e}
.v-removal{background:#fee2e2;color:#991b1b}
.v-relocated{background:#ede9fe;color:#5b21b6}
.v-fp{background:#e2e8f0;color:#334155}
.v-unclear{background:#f3f4f6;color:#6b7280}
.pane{overflow-y:auto;padding:18px 24px;display:flex;flex-direction:column;gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.sys-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.sys-head h2{margin:0;font-size:20px}
.sys-meta{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-top:6px;font-family:var(--mono)}
.sys-meta b{color:var(--ink)}
.cop-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}
.cop-row .lbl{font-size:12px;font-weight:600;color:var(--muted);margin-right:4px}
.verdict-row{display:flex;gap:8px;flex-wrap:wrap}
.v-btn{flex:1;min-width:140px;padding:10px 12px;border-radius:9px;border:2px solid var(--line);background:var(--card);cursor:pointer;text-align:left;transition:all .12s}
.v-btn:hover{border-color:#94a3b8;background:#f8fafc}
.v-btn .k{display:inline-block;width:18px;height:18px;line-height:16px;text-align:center;border-radius:4px;background:#f1f5f9;border:1px solid #cbd5e1;font-family:var(--mono);font-size:11px;margin-right:6px;font-weight:700}
.v-btn .t{font-size:13px;font-weight:600;display:inline}
.v-btn .d{display:block;font-size:11px;color:var(--dim);margin-top:3px}
.v-btn.sel-damage{border-color:var(--amber);background:#fffbeb}
.v-btn.sel-removal{border-color:var(--red);background:#fef2f2}
.v-btn.sel-relocated{border-color:var(--purple);background:#f5f3ff}
.v-btn.sel-fp{border-color:#475569;background:#f1f5f9}
.v-btn.sel-unclear{border-color:#94a3b8;background:#f8fafc}
.note-row{display:flex;gap:10px;align-items:center;margin-top:12px}
.note-row input{flex:1;padding:8px 10px;border:1px solid var(--line);border-radius:7px;font-size:13px}
.nav-row{display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12px;color:var(--dim)}
.chart-wrap svg{width:100%;height:auto;display:block}
.q-hit{fill:transparent;cursor:pointer}
.q-hit:hover{fill:rgba(29,111,165,.08)}
.kbd-hint{font-family:var(--mono);font-size:11.5px;color:var(--dim)}
</style>
</head>
<body>
<header>
  <h1>FPV Atlas v9 · Damage &amp; Removal Validation</h1>
  <div class="stats-pill" id="statsPill"></div>
  <div class="hdr-actions">
    <button class="btn" id="btnImport" type="button" title="Load a previously exported CSV">Import CSV</button>
    <input type="file" id="fileImport" accept=".csv" hidden>
    <button class="btn btn-primary" id="btnExport" type="button">Export Verdicts CSV</button>
  </div>
</header>
<div class="main">
  <aside class="sidebar">
    <div class="sb-controls">
      <input id="search" type="search" placeholder="Search name, country, site_id…">
      <div class="tabs" id="filterTabs">
        <button class="tab on" data-f="all">All</button>
        <button class="tab" data-f="A">Tier A (Atlas)</button>
        <button class="tab" data-f="B">Tier B (Borderline)</button>
        <button class="tab" data-f="todo">Unreviewed</button>
        <button class="tab" data-f="pos">Confirmed</button>
        <button class="tab" data-f="fp">False Pos</button>
      </div>
    </div>
    <div class="queue" id="queue"></div>
  </aside>
  <section class="pane" id="pane"></section>
</div>
<script>
const PERIODS = __PERIODS__;
const CANDIDATES = __CANDIDATES__;
const STORAGE_KEY = 'fpv_v9_damage_validation_v1';

const VERDICTS = [
  { key: 'damage',    k: '1', label: 'Confirmed damage',   desc: 'Storm, fire, partial loss, or rebuild', cls: 'v-damage' },
  { key: 'removal',   k: '2', label: 'Confirmed removal',  desc: 'Array gone / open water returned',      cls: 'v-removal' },
  { key: 'relocated', k: '3', label: 'Reshaped / moved',   desc: 'Relocated floaters or polygon offset',  cls: 'v-relocated' },
  { key: 'fp',        k: '4', label: 'False positive',     desc: 'Dry pond, cloud, ice, glint, or noise', cls: 'v-fp' },
  { key: 'unclear',   k: '5', label: 'Unclear',            desc: 'Too small or cloudy in Sentinel-2',     cls: 'v-unclear' },
];
const VMAP = Object.fromEntries(VERDICTS.map(v => [v.key, v]));

let labels = {};
try { labels = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let filter = 'all', query = '', curId = CANDIDATES[0]?.id || null;

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(labels)); }

function fmtQ(p) { return p ? p.slice(0, 4) + ' ' + p.slice(4) : '—'; }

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

function gmapsUrl(c) {
  return `https://www.google.com/maps/@${c.lat},${c.lon},16z/data=!3m1!1e3`;
}

function visibleList() {
  const q = query.trim().toLowerCase();
  return CANDIDATES.filter(c => {
    const v = labels[c.id]?.verdict || '';
    if (filter === 'A' && c.tier !== 'A') return false;
    if (filter === 'B' && c.tier !== 'B') return false;
    if (filter === 'todo' && v) return false;
    if (filter === 'pos' && v !== 'damage' && v !== 'removal') return false;
    if (filter === 'fp' && v !== 'fp') return false;
    if (q && !(c.name.toLowerCase().includes(q) || c.cn.toLowerCase().includes(q) || c.id.toLowerCase().includes(q) || c.rule.toLowerCase().includes(q))) return false;
    return true;
  });
}

function renderStats() {
  const rev = CANDIDATES.filter(c => labels[c.id]?.verdict);
  const revA = CANDIDATES.filter(c => c.tier === 'A' && labels[c.id]?.verdict);
  const posA = revA.filter(c => ['damage', 'removal'].includes(labels[c.id].verdict));
  const posB = CANDIDATES.filter(c => c.tier === 'B' && ['damage', 'removal'].includes(labels[c.id]?.verdict));
  const precA = revA.length ? Math.round(100 * posA.length / revA.length) + '%' : '—';
  document.getElementById('statsPill').innerHTML =
    `<span>Reviewed: <b>${rev.length}/${CANDIDATES.length}</b></span>` +
    `<span>Tier A precision: <b>${precA}</b> (${posA.length}/${revA.length})</span>` +
    `<span>Tier B confirmed: <b>${posB.length}</b></span>`;
}

function renderQueue() {
  const list = visibleList();
  const qEl = document.getElementById('queue');
  qEl.innerHTML = list.map(c => {
    const v = labels[c.id]?.verdict;
    const vb = v ? `<span class="badge ${VMAP[v].cls}">${VMAP[v].label}</span>` : '';
    return `<button class="q-item ${c.id === curId ? 'on' : ''}" data-id="${c.id}">
      <div class="q-top"><span class="q-name">${c.name}</span><span class="badge b-${c.tier}">T${c.tier} · ${c.conf}%</span></div>
      <div class="q-sub"><span>${c.cn}</span><span>${c.a} ha</span><span>${c.rule}</span>${vb}</div>
    </button>`;
  }).join('') || '<div style="padding:14px;color:#64748b;font-size:13px">No candidates match filter.</div>';
}

function buildChart(c) {
  const W = 820, H = 220, L = 46, R = 16, T = 26, B = 28;
  const iw = W - L - R, ih = H - T - B, K = PERIODS.length, step = iw / K;
  const maxY = Math.max(c.a, ...c.f, ...c.s1, 0.2) * 1.12;
  const Y = v => T + ih * (1 - v / maxY);
  let g = '';
  for (let i = 0; i <= 4; i++) {
    const v = maxY * i / 4, y = Y(v);
    g += `<line x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#e2e8f0"/>`;
    g += `<text x="${L - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end" style="font:10px var(--mono);fill:#64748b">${v.toFixed(1)}</text>`;
  }
  // Highlight Before / Event / After columns
  const hl = (idx, fill) => `<rect x="${(L + idx * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="${fill}"/>`;
  g += hl(c.qBefore, 'rgba(21,128,61,0.12)');
  g += hl(c.qEv, 'rgba(217,119,6,0.22)');
  if (c.qAfter !== c.qEv) g += hl(c.qAfter, 'rgba(29,111,165,0.10)');

  // Footprint dashed line
  const yFp = Y(c.a);
  g += `<line x1="${L}" x2="${W - R}" y1="${yFp.toFixed(1)}" y2="${yFp.toFixed(1)}" stroke="#94a3b8" stroke-dasharray="4 3"/>`;

  // Optical bars (Sentinel-2)
  c.f.forEach((v, j) => {
    const x = L + j * step + 1, bw = Math.max(2, step - 2), y = Y(v), h = T + ih - y;
    g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0, h).toFixed(1)}" fill="#0f766e" opacity="0.82"/>`;
  });

  // Radar polyline (Sentinel-1)
  const pts = c.s1.map((v, j) => `${(L + (j + 0.5) * step).toFixed(1)},${Y(v).toFixed(1)}`).join(' ');
  g += `<polyline fill="none" stroke="#1d6fa5" stroke-width="2" points="${pts}"/>`;

  // Clickable quarter hit areas -> open Copernicus Browser directly
  c.f.forEach((v, j) => {
    const tip = `${fmtQ(PERIODS[j])}: Optical ${v.toFixed(2)} ha · Radar ${c.s1[j].toFixed(2)} ha · Obs ${c.obs[j]}% — click to open in Copernicus`;
    g += `<rect class="q-hit" data-q="${j}" x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}"><title>${tip}</title></rect>`;
  });

  // Year labels
  PERIODS.forEach((p, j) => {
    if (p.endsWith('Q1')) g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 8}" text-anchor="middle" style="font:10px var(--mono);fill:#64748b">${p.slice(0, 4)}</text>`;
  });
  g += `<line x1="${L}" x2="${W - R}" y1="${T + ih}" y2="${T + ih}" stroke="#cbd5e1"/>`;
  // Legend
  g += `<g transform="translate(${L},14)" style="font:10.5px var(--mono);fill:#334155">
    <rect width="10" height="8" y="-7" fill="#0f766e"/><text x="14" y="0">Optical (Sentinel-2)</text>
    <line x1="165" x2="179" y1="-3" y2="-3" stroke="#1d6fa5" stroke-width="2"/><text x="184" y="0">Radar (Sentinel-1)</text>
    <rect x="325" y="-7" width="10" height="8" fill="rgba(21,128,61,0.35)"/><text x="339" y="0">Before (${fmtQ(PERIODS[c.qBefore])})</text>
    <rect x="460" y="-7" width="10" height="8" fill="rgba(217,119,6,0.45)"/><text x="474" y="0">Flagged (${fmtQ(PERIODS[c.qEv])})</text>
    <rect x="605" y="-7" width="10" height="8" fill="rgba(29,111,165,0.28)"/><text x="619" y="0">After (${fmtQ(PERIODS[c.qAfter])})</text>
  </g>`;
  return `<svg viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function renderPane() {
  const c = CANDIDATES.find(x => x.id === curId) || visibleList()[0];
  if (!c) { document.getElementById('pane').innerHTML = '<div class="card">No candidate selected.</div>'; return; }
  curId = c.id;
  const rec = labels[c.id] || {};
  const list = visibleList();
  const idx = list.findIndex(x => x.id === c.id);

  document.getElementById('pane').innerHTML = `
    <div class="card">
      <div class="sys-head">
        <div>
          <h2>${c.name} <span class="badge b-${c.tier}" style="vertical-align:middle">Tier ${c.tier} · ${c.rule}</span></h2>
          <div class="sys-meta">
            <span><b>ID:</b> ${c.id}</span>
            <span><b>Country:</b> ${c.cn}</span>
            <span><b>Area:</b> ${c.a} ha</span>
            <span><b>Capacity:</b> ${c.cap != null ? c.cap + ' MW (' + c.capSrc + ')' : '—'}</span>
            <span><b>Built:</b> ${fmtQ(c.bh)}</span>
          </div>
          <div class="sys-meta">
            <span><b>Optical drop:</b> -${c.optD}%</span>
            <span><b>Radar drop:</b> -${c.radD}%</span>
            <span><b>Stability:</b> ${c.stab}</span>
            <span><b>Duration:</b> ${c.dur} Q</span>
            <span><b>Score:</b> ${c.conf}%</span>
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <a class="btn" href="${c.osm}" target="_blank" rel="noopener">OSM ↗</a>
          <a class="btn" href="${gmapsUrl(c)}" target="_blank" rel="noopener">Google Maps ↗</a>
        </div>
      </div>

      <div class="cop-row">
        <span class="lbl">Open in Copernicus S2:</span>
        <a class="btn" id="linkBefore" href="${copernicusUrl(c, PERIODS[c.qBefore])}" target="_blank" rel="noopener">Before · ${fmtQ(PERIODS[c.qBefore])} (B) ↗</a>
        <a class="btn btn-amber" id="linkDuring" href="${copernicusUrl(c, PERIODS[c.qEv])}" target="_blank" rel="noopener">Flagged · ${fmtQ(PERIODS[c.qEv])} (D) ↗</a>
        <a class="btn" id="linkAfter" href="${copernicusUrl(c, PERIODS[c.qAfter])}" target="_blank" rel="noopener">After · ${fmtQ(PERIODS[c.qAfter])} (A) ↗</a>
      </div>
    </div>

    <div class="card chart-wrap">
      ${buildChart(c)}
      <div style="font-size:11.5px;color:#64748b;margin-top:6px">Click any quarter bar on the chart to open that exact quarter in Copernicus Browser. Sentinel-1 responds to many non-water surfaces (including exposed land).</div>
    </div>

    <div class="card">
      <div class="verdict-row">
        ${VERDICTS.map(v => `
          <button class="v-btn ${rec.verdict === v.key ? 'sel-' + v.key : ''}" data-v="${v.key}">
            <span class="k">${v.k}</span><span class="t">${v.label}</span>
            <span class="d">${v.desc}</span>
          </button>`).join('')}
      </div>
      <div class="note-row">
        <input id="noteInput" type="text" placeholder="Optional note (e.g., Typhoon Danas, drained reservoir, winter ice, rebuilt)…" value="${(rec.note || '').replace(/"/g, '&quot;')}">
        <button class="btn" id="btnClear" type="button">Clear</button>
      </div>
      <div class="nav-row">
        <div class="kbd-hint">Keys: 1–5 label · ←/→ prev/next · B/D/A open Before/During/After in Copernicus</div>
        <div style="display:flex;gap:8px;align-items:center">
          <span>${idx >= 0 ? (idx + 1) + ' / ' + list.length : ''}</span>
          <button class="btn" id="btnPrev" type="button">← Prev</button>
          <button class="btn btn-primary" id="btnNext" type="button">Next →</button>
        </div>
      </div>
    </div>
  `;

  document.querySelectorAll('.v-btn').forEach(b => b.addEventListener('click', () => setVerdict(c.id, b.dataset.v, true)));
  document.getElementById('noteInput').addEventListener('input', e => {
    labels[c.id] = { ...(labels[c.id] || {}), note: e.target.value };
    save();
  });
  document.getElementById('btnClear').addEventListener('click', () => { delete labels[c.id]; save(); updateAll(); });
  document.getElementById('btnPrev').addEventListener('click', () => step(-1));
  document.getElementById('btnNext').addEventListener('click', () => step(1));
  document.querySelectorAll('.q-hit').forEach(r => r.addEventListener('click', () => {
    window.open(copernicusUrl(c, PERIODS[+r.dataset.q]), '_blank', 'noopener');
  }));
}

function setVerdict(id, verdict, autoNext) {
  labels[id] = { ...(labels[id] || {}), verdict, updated: new Date().toISOString() };
  save();
  if (autoNext) {
    const list = visibleList();
    const idx = list.findIndex(x => x.id === id);
    if (idx >= 0 && idx + 1 < list.length) curId = list[idx + 1].id;
  }
  updateAll();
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
  const b = e.target.closest('.q-item');
  if (!b) return;
  curId = b.dataset.id;
  updateAll();
});
document.getElementById('filterTabs').addEventListener('click', e => {
  const b = e.target.closest('.tab');
  if (!b) return;
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x === b));
  filter = b.dataset.f;
  const list = visibleList();
  if (list.length && !list.some(x => x.id === curId)) curId = list[0].id;
  updateAll();
});
document.getElementById('search').addEventListener('input', e => { query = e.target.value; updateAll(); });

document.addEventListener('keydown', e => {
  if (['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
  const v = VERDICTS.find(x => x.k === e.key);
  if (v && curId) { e.preventDefault(); setVerdict(curId, v.key, true); return; }
  if (e.key === 'ArrowRight' || e.key === 'j') { e.preventDefault(); step(1); }
  else if (e.key === 'ArrowLeft' || e.key === 'k') { e.preventDefault(); step(-1); }
  else if (e.key.toLowerCase() === 'b') document.getElementById('linkBefore')?.click();
  else if (e.key.toLowerCase() === 'd') document.getElementById('linkDuring')?.click();
  else if (e.key.toLowerCase() === 'a') document.getElementById('linkAfter')?.click();
});

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = ['site_id', 'name', 'country', 'tier', 'rule', 'area_ha', 'capacity_mw', 'event_quarter', 'opt_drop_pct', 'rad_drop_pct', 'stability', 'duration_q', 'conf_score', 'verdict', 'note'];
  const esc = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const c of CANDIDATES) {
    const r = labels[c.id] || {};
    rows.push([c.id, c.name, c.cn, c.tier, c.rule, c.a, c.cap ?? '', PERIODS[c.qEv], c.optD, c.radD, c.stab, c.dur, c.conf, r.verdict || '', r.note || ''].map(esc).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_damage_validation_v9.csv';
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
    const iId = hdr.indexOf('site_id'), iV = hdr.indexOf('verdict'), iN = hdr.indexOf('note');
    for (let i = 1; i < lines.length; i++) {
      const r = parse(lines[i]);
      if (r[iId] && (r[iV] || r[iN])) labels[r[iId]] = { verdict: r[iV] || '', note: r[iN] || '' };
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
    periods, candidates = extract_candidates()
    html = HTML_TEMPLATE.replace("__PERIODS__", json.dumps(periods)).replace(
        "__CANDIDATES__", json.dumps(candidates, ensure_ascii=False)
    )
    OUT_HTML.write_text(html, encoding="utf-8")
    n_a = sum(1 for c in candidates if c["tier"] == "A")
    n_b = sum(1 for c in candidates if c["tier"] == "B")
    print(f"Wrote {OUT_HTML} ({len(candidates)} candidates: {n_a} Tier A, {n_b} Tier B)")


if __name__ == "__main__":
    main()
