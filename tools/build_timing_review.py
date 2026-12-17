#!/usr/bin/env python3
"""
Build a clean multi-grid HTML visual QA workbench (fpv_timing_review_v13.html) showing
quarterly Sentinel-2 + Sentinel-1 time series for all 1,533 systems in Floating PV Atlas v13,
with missing-S1 gap rendering, interactive Start/End sliders, Copernicus Browser verification
links, and structured feedback export.

Produces:
  ../fpv_timing_review_v13.html
"""
import csv
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
V3_DIR = WORKSPACE / "fpv_timing_out_v3"
OUT_HTML = WORKSPACE / "fpv_timing_review_v13.html"


def load_js_var(rel_path, var_name):
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text.split("window." + var_name + "=", 1)[1])[0]


def parse_osm_year(sd):
    if not sd:
        return None
    m = re.search(r"(19|20)\d{2}", str(sd))
    return int(m.group(0)) if m else None


def r3(v):
    return 0 if v == 0 else round(v / 1e4, 3)


def to_float(v, default=math.nan):
    if v is None or v == "":
        return default
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def compute_s1_gaps(periods):
    """Extract missing-S1 pass quarter indices from raw v3 S1 exports."""
    with (ROOT / "source/fpv_capacity_estimate.csv").open(encoding="utf-8-sig", newline="") as f:
        by_site = {r["site_id"]: r for r in csv.DictReader(f)}
    with (V3_DIR / "fpv_quarter_per_system_s1.csv").open(encoding="utf-8-sig", newline="") as f:
        s1_by_site = {str(r["site_id"]): r for r in csv.DictReader(f)}

    out = {}
    for sid, cr in by_site.items():
        r1 = s1_by_site.get(sid)
        if not r1:
            out[sid] = []
            continue
        a_ha = to_float(cr.get("area_ha"))
        fp = a_ha * 1e4 if math.isfinite(a_ha) else to_float(r1.get("area_sqm"), 0.0)
        if fp < 2000.0:
            out[sid] = []
            continue
        obs = []
        for p in periods:
            va = to_float(r1.get(f"s1_valid_asc_m2_{p}"), 0.0)
            vd = to_float(r1.get(f"s1_valid_desc_m2_{p}"), 0.0)
            obs.append(min(1.0, max(va, vd) / fp))
        if max(obs, default=0.0) < 0.50:
            out[sid] = []
        else:
            out[sid] = [j for j, v in enumerate(obs) if v < 0.50]
    return out


def build_records():
    systems = load_js_var("data/systems.js", "FPV_SYSTEMS")
    ts = load_js_var("data/timeseries.js", "FPV_TS")
    by_ts = ts["byId"]
    periods = ts["periods"]
    p_idx = {p: i for i, p in enumerate(periods)}
    K = len(periods)

    s1_gaps = compute_s1_gaps(periods)

    records = []
    for s in systems:
        sid = s["id"]
        if sid not in by_ts:
            raise KeyError(f"System {sid} missing from data/timeseries.js")
        rec = by_ts[sid]

        f = [r3(v) for v in rec["f"]]
        s2 = [r3(v) for v in rec.get("s2", rec["f"])]
        diffs = [[j, s2[j]] for j in range(K) if abs(s2[j] - f[j]) > 1e-4]
        s1 = [r3(v) for v in rec["s1"]] if rec.get("s1") else None
        s1u = 1 if rec.get("u") else 0
        obs = rec.get("obs") or [100] * K

        bs = s.get("bs") or ""
        bh = s.get("bh") or ""
        bq = s.get("bq")
        by = s.get("by") or 0
        ms = 1 if s.get("ms") else 0
        s1b = s.get("s1b") or 0
        dip = 1 if s.get("dip") else 0
        i_bs = p_idx.get(bs, -1)
        i_bh = p_idx.get(bh, -1)
        s1_miss = s1_gaps.get(sid, [])

        flags = []
        score = 0
        max_f = max(f) if f else 0.0
        a = s["a"]

        # 1. Early blip: build_start triggered, then drops to <5% of max_f for >=2 quarters before build_end
        if i_bs >= 0 and i_bh > i_bs + 2 and max_f > 0:
            zeros_between = sum(1 for j in range(i_bs + 1, i_bh) if f[j] < 0.05 * max_f)
            if zeros_between >= 2:
                flags.append("early_blip")
                score += 45 + min(20, zeros_between * 3)

        # 2. OSM start_date mismatch (>= 2 years off, ignoring pre-2017 censoring)
        osm_yr = parse_osm_year(s.get("sd"))
        if osm_yr and by and osm_yr > 2017 and by > 2017 and abs(by - osm_yr) >= 2:
            flags.append("osm_mismatch")
            score += 45

        # 3. Long continuous build duration (>= 6 quarters, excluding flagged multistage)
        if bq is not None and bq >= 6 and not ms:
            flags.append("long_continuous")
            score += 25 + min(25, (bq - 5) * 3)

        # 4. Multistage / expanded build
        if ms:
            flags.append("multistage")
            score += 16

        # 5. S1 vs S2 timing discrepancy on clean-water S1-usable systems
        s1_gap = 0
        if s1u and s1 and a > 0 and K >= 4:
            s1_top = sorted(s1)[-4]
            if s1_top >= 0.50 * a and sorted(s1[:4])[2] < 0.20 * s1_top:
                s1_on = next(
                    (j for j in range(K - 1) if s1[j] >= 0.30 * s1_top and s1[j + 1] >= 0.30 * s1_top),
                    -1,
                )
                s1_done = next((j for j in range(K) if s1[j] >= 0.85 * s1_top), -1)
                g_on = abs(i_bs - s1_on) if (i_bs >= 0 and s1_on >= 0) else 0
                g_done = abs(i_bh - s1_done) if (i_bh >= 0 and s1_done >= 0) else 0
                if g_on >= 2 or g_done >= 3:
                    s1_gap = max(g_on, g_done)
                    flags.append("s1_s2_diff")
                    score += min(36, 14 + s1_gap * 3)

        # 6. Pre-start S2 optical blip (>= 15% of max_f before build_start)
        if i_bs > 0 and max_f > 0 and any(s2[j] >= 0.15 * max_f for j in range(i_bs)):
            flags.append("pre_s2_blip")
            score += 14

        # 7. Low peak optical detection (< 45% of mapped footprint)
        if a > 0 and max_f > 0 and max_f < 0.45 * a:
            flags.append("low_detect")
            score += 22

        # 8. Raw S2 glint spikes vetoed by calm S1
        if diffs and any(s2[j] > f[j] + 1e-4 for j in range(K)):
            flags.append("s2_vetoed")
            score += 12

        # 9. S1 bridged quarters
        if s1b > 0:
            flags.append("s1_bridged")
            if s1b >= 4:
                score += 10

        # 10. High S1 before build_start (possible dry pond / land / missed early build)
        if s1u and s1 and i_bs >= 4 and a > 0:
            pre_s1 = sorted(s1[:i_bs])
            if pre_s1[len(pre_s1) // 2] > 0.50 * a:
                flags.append("high_pre_s1")
                score += 12

        # 11. Complete in 2017Q1 (left-censored or early build)
        if bh == "2017Q1":
            flags.append("pre_2017")
            score += 10

        # 12. Never detected / undated
        if not bh:
            flags.append("undated")
            score += 18

        # 13. Recent 2026 H2 builds (right-edge window)
        if bh in ("2026Q3", "2026Q4") or bs in ("2026Q3", "2026Q4"):
            flags.append("recent_2026")
            score += 8

        # 14. Mid-timeline dual-sensor drop
        if dip:
            flags.append("mid_drop")
            score += 10

        if s1_miss:
            flags.append("s1_gap")

        cap_mw = s.get("cap") if s.get("cap") is not None else s.get("est")
        records.append({
            "id": sid,
            "name": s.get("name") or sid,
            "cn": s.get("cn") or "",
            "rg": s.get("rg") or "",
            "lat": round(s["lat"], 5),
            "lon": round(s["lon"], 5),
            "a": round(a, 3),
            "cap": round(cap_mw, 2) if cap_mw is not None else 0,
            "src": "OSM" if s.get("src") == "tagged" else "est",
            "osm": s.get("osm") or "",
            "sd": s.get("sd") or "",
            "bs": bs,
            "bh": bh,
            "bq": bq if bq is not None else -1,
            "by": by,
            "iBs": i_bs,
            "iBh": i_bh,
            "s1m": s1_miss,
            "ms": ms,
            "s1b": s1b,
            "dip": dip,
            "rel": s.get("relNote") or "",
            "s1u": s1u,
            "s1Gap": s1_gap,
            "flags": flags,
            "score": score,
            "f": f,
            "d": diffs,
            "s1": s1,
            "obs": obs,
        })

    records.sort(key=lambda r: (-r["score"], -r["cap"], -r["a"]))
    return periods, records


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Atlas v13 · Construction Timelines</title>
<style>
:root{
  --bg:#f6f7f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--red:#dc2626;--green:#15803d;--emerald:#059669;--orange:#ea580c;--violet:#7c3aed;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--sans);background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:20;background:var(--card);border-bottom:1px solid var(--line);padding:10px 18px;display:flex;flex-direction:column;gap:8px;box-shadow:0 1px 4px rgba(15,23,42,.05)}
.h-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header h1{margin:0;font-size:15.5px;font-weight:700;letter-spacing:-.01em}
.stats{font-size:12px;color:var(--muted);display:flex;gap:8px;align-items:center}
.stats b{color:var(--ink)}
.spacer{flex:1}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:5px 10px;border-radius:7px;font-size:12px;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px;line-height:1.2}
.btn:hover{background:#f1f5f9;border-color:#cbd5e1}
.btn:disabled{opacity:.45;cursor:default;pointer-events:none}
.btn-xs{padding:3px 8px;font-size:11.5px;border-radius:6px}
.btn-2xs{padding:2px 6px;font-size:10.5px;border-radius:5px}
.btn-primary{background:var(--blue);border-color:var(--blue);color:#fff}
.btn-primary:hover{background:#165a87}
.btn-ok{border-color:#86efac;color:#166534;background:#fff}
.btn-ok:hover{background:#f0fdf4}
.btn-ok.on{background:#15803d;border-color:#15803d;color:#fff}
.ctrl{padding:5px 8px;border:1px solid var(--line);border-radius:6px;font-size:12px;background:#fff;color:var(--ink)}
.chk-lbl{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none}
.tabs{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.tab{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:4px 10px;border-radius:99px;font-size:11.5px;cursor:pointer;display:inline-flex;align-items:center;gap:5px}
.tab:hover{border-color:#cbd5e1;color:var(--ink)}
.tab.accent{border-color:#6ee7b7;background:#ecfdf5;color:#065f46;font-weight:600}
.tab.accent:hover{border-color:#10b981}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.tab .cnt{opacity:.75;font-family:var(--mono);font-size:10.5px}
.more-sel{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:4px 8px;border-radius:99px;font-size:11.5px;cursor:pointer}
.more-sel.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.legend-bar{display:flex;gap:12px;align-items:center;font-size:11.5px;color:var(--muted);flex-wrap:wrap}
.legend-bar span{display:inline-flex;align-items:center;gap:4px}
.sw{display:inline-block;width:10px;height:8px;border-radius:2px}
.ln{display:inline-block;width:12px;height:0;border-top:2px solid}
.grid-wrap{padding:16px 18px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(2,minmax(0,1fr))}
.grid.c1{grid-template-columns:minmax(0,1fr);max-width:960px;margin:0 auto}
.grid.c3{grid-template-columns:repeat(3,minmax(0,1fr))}
@media(max-width:1180px){.grid.c3{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:760px){.grid,.grid.c3{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:13px 15px;display:flex;flex-direction:column;gap:8px;transition:border-color .12s,box-shadow .12s}
.card.adjusted{border-color:#a78bfa;box-shadow:0 0 0 2px rgba(124,58,237,.11);background:#fcfaff}
.card.ok{border-color:#86efac;background:#f7fef9}
.c-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.c-title{font-size:14px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.c-actions{display:flex;gap:4px;flex-shrink:0}
.c-sub{font-size:12px;color:var(--muted);display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:2px}
.tl-strip{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--muted);padding:5px 9px;background:#f8fafc;border:1px solid var(--line);border-radius:7px}
.tl-strip b{color:var(--ink)}
.diff-box{background:#ecfdf5;border:1px solid #a7f3d0;border-radius:8px;padding:6px 10px;display:flex;flex-direction:column;gap:2px}
.diff-line{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px}
.diff-old{color:var(--muted);text-decoration:line-through}
.diff-new{color:#065f46;font-weight:700}
.diff-why{font-size:11.5px;color:#047857}
.pill-mini{font-size:10.5px;padding:1px 6px;border-radius:99px;font-weight:600;background:#e2e8f0;color:#334155}
.pill-ms{background:#ccfbf1;color:#115e59}
.pill-rel{background:#ede9fe;color:#5b21b6}
.svg-box svg{width:100%;height:auto;display:block}
.q-hit{fill:transparent;cursor:pointer}
.q-hit:hover{fill:rgba(29,111,165,.10)}

/* Axis-aligned Start/End sliders */
.slider-box{display:flex;flex-direction:column;gap:4px;padding:4px 0 2px}
.sl-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:var(--muted)}
.sl-readout{display:flex;align-items:center;gap:7px;flex-wrap:wrap;flex:1;min-width:0}
.sl-readout .my{color:#6d28d9;font-weight:700}
.sl-readout a{color:#6d28d9;text-decoration:none;font-weight:600;font-size:11px;padding:1px 5px;border:1px solid #ddd6fe;border-radius:5px;background:#f5f3ff}
.sl-readout a:hover{background:#ede9fe}
.sl-quick{display:flex;gap:4px;align-items:center}
.sl-tracks{display:flex;flex-direction:column;gap:2px;padding:0 1.8% 0 7%}
.sl-tracks.modal-pad{padding:0 1.2% 0 4.4%}
.sl-tracks input[type=range]{width:100%;margin:0;height:15px;accent-color:var(--violet);cursor:pointer;display:block}
.note-row{display:flex;gap:6px;align-items:center;margin-top:2px}
.note-row.hidden{display:none}
.note-row input{flex:1;min-width:0;font-size:12px;padding:4px 8px;border:1px solid #ddd6fe;border-radius:6px;background:#fff;color:var(--ink)}

.s2-bar{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding-top:6px;border-top:1px solid #f1f5f9}
.s2-btn{font-size:11.5px;padding:3px 8px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;color:var(--blue);text-decoration:none;font-weight:600;white-space:nowrap}
.s2-btn:hover{background:#eff6ff;border-color:#93c5fd}
.s2-btn.start{border-color:#86efac;background:#f0fdf4;color:#166534}
.s2-btn.end{border-color:#fcd34d;background:#fffbeb;color:#92400e}
.s2-btn.pstart{border-color:#10b981;background:#ecfdf5;color:#065f46}
.s2-btn.pend{border-color:#fb923c;background:#fff7ed;color:#9a3412}
.s2-meta{margin-left:auto;display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:11px;color:#64748b}
.s2-meta a{color:var(--blue);text-decoration:none}
.s2-meta a:hover{text-decoration:underline}
.sid-copy{border:0;background:none;padding:0;font:inherit;color:#94a3b8;cursor:pointer}
.sid-copy:hover{color:var(--ink);text-decoration:underline}
.pager{display:flex;justify-content:center;align-items:center;gap:10px;padding:14px 16px 28px;font-size:12.5px}
.rel-note{font-size:12px;color:#5b21b6;background:#f5f3ff;border:1px solid #ddd6fe;border-radius:7px;padding:6px 9px}

/* Modal */
.modal-backdrop{position:fixed;inset:0;z-index:50;background:rgba(15,23,42,.55);display:none;align-items:center;justify-content:center;padding:16px}
.modal-backdrop.open{display:flex}
.modal{background:var(--card);border:1px solid var(--line);border-radius:12px;width:min(1020px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 50px rgba(15,23,42,.25)}
.m-head{padding:12px 16px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.m-head h2{margin:0;font-size:16px;font-weight:700}
.m-body{padding:14px 16px;overflow-y:auto;display:flex;flex-direction:column;gap:12px}
.m-readout{font-size:12px;color:var(--muted);background:#f8fafc;border:1px solid var(--line);border-radius:7px;padding:7px 10px;display:flex;gap:14px;flex-wrap:wrap;min-height:32px;align-items:center}
.m-readout b{color:var(--ink)}
.yr-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px}
@media(max-width:780px){.yr-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
.yr-box{border:1px solid var(--line);border-radius:8px;padding:6px 8px;background:#f8fafc;display:flex;flex-direction:column;gap:4px}
.yr-box .y{font-family:var(--mono);font-size:11.5px;font-weight:700;color:var(--ink)}
.yr-qs{display:flex;gap:3px}
.q-link{flex:1;text-align:center;font-family:var(--mono);font-size:10.5px;padding:3px 0;border-radius:5px;border:1px solid var(--line);background:#fff;color:var(--blue);text-decoration:none}
.q-link:hover{background:#eff6ff;border-color:#93c5fd;font-weight:700}
.q-link.is-bs{background:#dcfce7;border-color:#4ade80;color:#166534;font-weight:700}
.q-link.is-bh{background:#fef3c7;border-color:#f59e0b;color:#92400e;font-weight:700}
.q-link.is-both{background:#d9f99d;border-color:#65a30d;color:#365314;font-weight:700}
.q-link.is-pbs{box-shadow:inset 0 -3px 0 #059669}
.q-link.is-pbh{box-shadow:inset 0 3px 0 #ea580c}
.m-diag{font-size:11.5px;color:var(--dim);font-family:var(--mono)}
</style>
</head>
<body>
<header>
  <div class="h-row">
    <h1>Atlas v13 · Construction Timelines</h1>
    <div class="stats" id="stats"></div>
    <div class="spacer"></div>
    <input id="search" class="ctrl" type="search" placeholder="Search name, country, ID…" style="width:190px">
    <select id="countrySel" class="ctrl" aria-label="Filter by country"></select>
    <select id="sortBy" class="ctrl" aria-label="Sort by">
      <option value="susp">Sort: Default</option>
      <option value="cap">Sort: Largest (MW)</option>
      <option value="bq">Sort: Longest build</option>
      <option value="newest">Sort: Newest</option>
      <option value="oldest">Sort: Oldest</option>
    </select>
    <select id="colsSel" class="ctrl" aria-label="Grid columns">
      <option value="c1">1 col</option>
      <option value="c2" selected>2 cols</option>
      <option value="c3">3 cols</option>
    </select>
    <button class="btn" id="btnImport" type="button">Import</button>
    <input type="file" id="fileImport" accept=".csv" hidden>
    <button class="btn btn-primary" id="btnExport" type="button">Export CSV</button>
  </div>
  <div class="h-row">
    <div class="tabs" id="filterTabs"></div>
    <select id="moreFilter" class="more-sel" aria-label="More filters"></select>
    <div class="spacer"></div>
    <label class="chk-lbl"><input type="checkbox" id="chkHideReviewed">Hide reviewed</label>
    <div class="legend-bar">
      <span><i class="sw" style="background:#0f766e"></i>Optical (S2)</span>
      <span><i class="ln" style="border-color:#1d6fa5"></i>Radar (S1)</span>
      <span><i class="ln" style="border-color:#16a34a;border-top-style:dashed"></i>Start</span>
      <span><i class="ln" style="border-color:#d97706;border-top-style:dashed"></i>End</span>
      <span><b style="color:#7c3aed;font-size:10px">◆</b>My dates</span>
      <span><i class="sw" style="background:#e2e8f0"></i>No radar pass</span>
    </div>
  </div>
</header>
<main class="grid-wrap">
  <div class="grid" id="grid"></div>
</main>
<div class="pager" id="pager"></div>

<div class="modal-backdrop" id="modalBackdrop" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
  <div class="modal" id="modal"></div>
</div>

<script>
const PERIODS = __PERIODS__;
const RECORDS = __RECORDS__;
for (const r of RECORDS) {
  const s2 = r.f.slice();
  if (r.d) for (const [j, v] of r.d) s2[j] = v;
  r.s2 = s2;
  r.s1mSet = new Set(r.s1m || []);
}
const BY_ID = Object.fromEntries(RECORDS.map(r => [r.id, r]));
const STORAGE_KEY = 'fpv_v13_timing_qa_v1';
const PAGE_SIZE = 60;

const SEED_REVIEWS = {
  way_1316867960: { status: 'adjusted', correct_start: 'undated', correct_end: 'undated', note: '' },
  way_1494544658: { status: 'adjusted', correct_start: '2020Q4', correct_end: '2025Q3', note: 'Started halfway through 2020 Q4 (adjust if needed)' },
  relation_20671654: { status: 'ok', correct_start: '2024Q1', correct_end: '2026Q3', note: '' },
  relation_20585097: { status: 'ok', correct_start: '2018Q4', correct_end: '2022Q2', note: '' },
  way_1530011279: { status: 'ok', correct_start: '2024Q1', correct_end: '2024Q1', note: '' },
  way_1530769837: { status: 'ok', correct_start: '2022Q3', correct_end: '2022Q4', note: '' },
  way_1165109737: { status: 'adjusted', correct_start: '2019Q2', correct_end: '2021Q3', note: 'Started 2019 Q2, finished 2021 Q3 per radar' },
  way_1280542465: { status: 'adjusted', correct_start: '2023Q3', correct_end: '2025Q2', note: 'Started 2023 Q3, ended 2025 Q2' },
  relation_20592239: { status: 'ok', correct_start: '2023Q4', correct_end: '2024Q1', note: 'Completed 2024 Q1 per radar' },
  way_1283915448: { status: 'adjusted', correct_start: '2019Q4', correct_end: '2019Q4', note: 'Finished quickly in 2019 Q4' },
  relation_20672280: { status: 'ok', correct_start: '2018Q1', correct_end: '2019Q3', note: 'Installed on dry land; optical is better' },
  way_1494938770: { status: 'adjusted', correct_start: '2018Q2', correct_end: '2018Q2', note: 'Constructed 2018 Q2 before optical saw it' },
  way_1521015004: { status: 'ok', correct_start: '2024Q2', correct_end: '2024Q3', note: 'Started 2024 Q2, finished 2024 Q3' },
  way_1508904242: { status: 'adjusted', correct_start: '2018Q3', correct_end: '2018Q3', note: '' },
  relation_20655491: { status: 'ok', correct_start: '2025Q2', correct_end: '2025Q2', note: 'Completely correct' },
  way_1523529326: { status: 'adjusted', correct_start: '2022Q3', correct_end: '2022Q3', note: '' },
  way_1494588674: { status: 'adjusted', correct_start: '2018Q1', correct_end: '2018Q1', note: '' },
  way_1355184739: { status: 'adjusted', correct_start: '2017Q1', correct_end: '2019Q4', note: '' },
  way_1422284370: { status: 'adjusted', correct_start: '2018Q1', correct_end: '2018Q1', note: '' },
  way_1509702563: { status: 'adjusted', correct_start: '2017Q1', correct_end: '2017Q1', note: '' },
  relation_20589033: { status: 'adjusted', correct_start: '2022Q1', correct_end: '2022Q2', note: '' },
  relation_22181987: { status: 'adjusted', correct_start: '2017Q4', correct_end: '2020Q4', note: '' },
  way_1091164593: { status: 'adjusted', correct_start: '2018Q1', correct_end: '2018Q2', note: '' },
  way_1512084710: { status: 'adjusted', correct_start: '2022Q4', correct_end: '2022Q4', note: '' },
  way_825957090: { status: 'adjusted', correct_start: '2020Q2', correct_end: '2020Q2', note: '' },
};

const FLAG_LABELS = {
  early_blip: 'Early isolated optical blip',
  osm_mismatch: 'OSM start date differs (>= 2 yr)',
  long_continuous: 'Long continuous build (>= 6Q)',
  multistage: 'Multi-stage expansion',
  s1_s2_diff: 'Radar and optical timing differ',
  pre_s2_blip: 'Optical blip before start',
  low_detect: 'Low optical detection (<45% of area)',
  s2_vetoed: 'Optical glint vetoed by calm radar',
  s1_bridged: 'Cloudy quarters filled by radar',
  high_pre_s1: 'High radar signal before start',
  pre_2017: 'Completed by 2017 Q1',
  undated: 'Undated',
  recent_2026: 'Built in late 2026',
  mid_drop: 'Mid-life drop',
  s1_gap: 'Missing radar passes',
};

const PRIMARY_FILTERS = [
  ['all', 'All'],
  ['susp', 'Needs check'],
  ['long_continuous', 'Long builds'],
  ['multistage', 'Multi-stage'],
  ['undated', 'Undated'],
  ['adjusted', 'Adjusted'],
  ['ok', 'Verified OK'],
];

const MORE_FILTERS = [
  ['s1_s2_diff', 'Radar vs optical differ'],
  ['s1_gap', 'Missing radar data'],
  ['osm_mismatch', 'OSM date differs'],
  ['low_detect', 'Low optical signal'],
  ['pre_2017', 'Pre-2017'],
  ['recent_2026', 'Built in late 2026'],
  ['mid_drop', 'Mid-life drop'],
  ['early_blip', 'Early optical blip'],
  ['pre_s2_blip', 'Pre-build optical blip'],
  ['s2_vetoed', 'Optical glint vetoed'],
  ['s1_bridged', 'Cloud-bridged'],
  ['unreviewed', 'Unreviewed'],
];

let stored = {};
try { stored = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let reviewsMap = { ...SEED_REVIEWS, ...stored };
let filter = 'susp', sortBy = 'susp', country = '', query = '', page = 0, colsCls = 'c2';
let hideReviewed = false;
let modalId = null;

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(reviewsMap)); }

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, ch => (
    ch === '&' ? '&amp;' : ch === '<' ? '&lt;' : ch === '>' ? '&gt;' : ch === '"' ? '&quot;' : '&#39;'
  ));
}

function fmtQ(p) {
  if (!p) return '—';
  if (p === 'pre-2017') return 'Pre-2017';
  if (p === 'undated') return 'Undated';
  return p.length === 6 && p[4] === 'Q' ? `${p.slice(0, 4)} ${p.slice(4)}` : p;
}

function fmtRange(bs, bh, bq) {
  if (!bh) return 'Undated';
  if (!bs || bs === bh) return fmtQ(bh);
  return `${fmtQ(bs)} → ${fmtQ(bh)}${bq >= 0 ? ` (${bq}Q)` : ''}`;
}

function isAdjustedStatus(st) {
  return st && (st.status === 'adjusted' || st.status === 'flagged');
}

function isReviewedStatus(st) {
  return st && (st.status === 'ok' || st.status === 'adjusted' || st.status === 'flagged');
}

function getSliderIndices(r) {
  const st = reviewsMap[r.id];
  let sIdx = st?.correct_start ? PERIODS.indexOf(st.correct_start) : -1;
  if (sIdx < 0) sIdx = st?.correct_start === 'pre-2017' ? 0 : (r.iBs >= 0 ? r.iBs : 0);
  let eIdx = st?.correct_end ? PERIODS.indexOf(st.correct_end) : -1;
  if (eIdx < 0) eIdx = st?.correct_end === 'pre-2017' ? 0 : (r.iBh >= 0 ? r.iBh : PERIODS.length - 1);
  if (eIdx < sIdx) eIdx = sIdx;
  return [sIdx, eIdx];
}

function copernicusUrl(c, period) {
  if (!period || period.length < 6) return '#';
  const y = +period.slice(0, 4), q = +period.slice(5);
  if (!y || q < 1 || q > 4) return '#';
  const m0 = (q - 1) * 3 + 1, m1 = q * 3;
  const lastDay = new Date(y, m1, 0).getDate();
  const pad = n => String(n).padStart(2, '0');
  const fromTime = `${y}-${pad(m0)}-01T00:00:00.000Z`;
  const toTime = `${y}-${pad(m1)}-${pad(lastDay)}T23:59:59.999Z`;
  const zoom = c.a >= 50 ? 14 : c.a >= 5 ? 15 : 16;
  return `https://browser.dataspace.copernicus.eu/?zoom=${zoom}&lat=${c.lat}&lng=${c.lon}&themeId=DEFAULT-THEME&datasetId=S2_L2A_CDAS&fromTime=${encodeURIComponent(fromTime)}&toTime=${encodeURIComponent(toTime)}&layerId=1_TRUE_COLOR&dateMode=MOSAIC&cloudCoverage=15&mosaickingOrder=leastCC`;
}

function initCountries() {
  const counts = {};
  for (const r of RECORDS) counts[r.cn || 'Unknown'] = (counts[r.cn || 'Unknown'] || 0) + 1;
  const list = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const sel = document.getElementById('countrySel');
  sel.innerHTML = `<option value="">All countries (${RECORDS.length})</option>` +
    list.map(([cn, n]) => `<option value="${esc(cn)}">${esc(cn)} (${n})</option>`).join('');
}

function matchesFilter(r, f) {
  const st = reviewsMap[r.id];
  if (hideReviewed && f !== 'ok' && f !== 'adjusted' && isReviewedStatus(st)) return false;
  if (f === 'all') return true;
  if (f === 'susp') return r.score >= 20;
  if (f === 'adjusted') return isAdjustedStatus(st);
  if (f === 'ok') return st?.status === 'ok';
  if (f === 'unreviewed') return !isReviewedStatus(st);
  return r.flags.includes(f);
}

function baseRecords() {
  const q = query.trim().toLowerCase();
  return RECORDS.filter(r => {
    if (country && (r.cn || 'Unknown') !== country) return false;
    if (q && !(r.name.toLowerCase().includes(q) || r.cn.toLowerCase().includes(q) || r.id.toLowerCase().includes(q))) return false;
    return true;
  });
}

function filteredRecords() {
  let arr = baseRecords().filter(r => matchesFilter(r, filter));
  if (sortBy === 'susp') arr.sort((a, b) => b.score - a.score || b.cap - a.cap);
  else if (sortBy === 'cap') arr.sort((a, b) => b.cap - a.cap || b.a - a.a);
  else if (sortBy === 'bq') arr.sort((a, b) => b.bq - a.bq || b.score - a.score);
  else if (sortBy === 'newest') arr.sort((a, b) => b.iBh - a.iBh || b.cap - a.cap);
  else if (sortBy === 'oldest') arr.sort((a, b) => (a.iBh < 0 ? 999 : a.iBh) - (b.iBh < 0 ? 999 : b.iBh) || b.cap - a.cap);
  return arr;
}

function renderChart(r, opts = {}) {
  const W = opts.w || 460, H = opts.h || 132;
  const L = opts.l || 32, R = opts.r || 8, T = opts.t || 10, B = opts.b || 18;
  const iw = W - L - R, ih = H - T - B, K = PERIODS.length, step = iw / K;
  const maxY = Math.max(r.a, ...r.f, ...(r.s1 || []), 0.1) * 1.1;
  const Y = v => T + ih * (1 - v / maxY);
  const y0 = T + ih;
  let g = '';

  if (r.s1mSet.size) {
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) {
        g += `<rect x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="#e2e8f0" opacity="0.5"/>`;
      }
    }
  }

  [0.5, 1.0].forEach(frac => {
    const y = Y(maxY * frac);
    g += `<line x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#f1f5f9"/>`;
  });

  const yFp = Y(r.a);
  g += `<line x1="${L}" x2="${W - R}" y1="${yFp.toFixed(1)}" y2="${yFp.toFixed(1)}" stroke="#cbd5e1" stroke-dasharray="3 2"/>`;

  const bw = Math.max(2.0, step - 1.5);
  for (let j = 0; j < K; j++) {
    const x = L + j * step + 0.75;
    const vf = r.f[j], vs2 = r.s2[j];
    if (vf > vs2 + 1e-4) {
      if (vs2 > 0) {
        const y = Y(vs2);
        g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.5, y0 - y).toFixed(1)}" fill="#0f766e" opacity="0.82"/>`;
      }
      const yTop = Y(vf), yBot = Y(vs2);
      g += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.8, yBot - yTop).toFixed(1)}" fill="#38bdf8" opacity="0.72"/>`;
    } else if (vf > 0) {
      const y = Y(vf);
      g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.5, y0 - y).toFixed(1)}" fill="#0f766e" opacity="0.82"/>`;
    }
  }

  if (r.s1) {
    const col = r.s1u ? '#1d6fa5' : '#93c5fd';
    const dash = r.s1u ? '' : ' stroke-dasharray="3 2"';
    const sw = r.s1u ? (opts.large ? '2' : '1.6') : (opts.large ? '1.6' : '1.2');
    let seg = [];
    const flushSeg = () => {
      if (seg.length >= 2) {
        g += `<polyline fill="none" stroke="${col}" stroke-width="${sw}"${dash} points="${seg.map(([px, py]) => `${px.toFixed(1)},${py.toFixed(1)}`).join(' ')}"/>`;
      } else if (seg.length === 1) {
        const [px, py] = seg[0];
        g += `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${opts.large ? 2.6 : 1.8}" fill="${col}"/>`;
      }
      seg = [];
    };
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) flushSeg();
      else seg.push([L + (j + 0.5) * step, Y(r.s1[j])]);
    }
    flushSeg();
  }

  const sameQ = r.iBs >= 0 && r.iBs === r.iBh;
  const off = sameQ ? 1.2 : 0;
  if (r.iBs >= 0) {
    const xs = L + (r.iBs + 0.5) * step - off;
    g += `<line x1="${xs.toFixed(1)}" x2="${xs.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#16a34a" stroke-width="${opts.large ? 2 : 1.5}" stroke-dasharray="3 2"/>`;
  }
  if (r.iBh >= 0) {
    const xe = L + (r.iBh + 0.5) * step + off;
    g += `<line x1="${xe.toFixed(1)}" x2="${xe.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#d97706" stroke-width="${opts.large ? 2.2 : 1.7}" stroke-dasharray="3 2"/>`;
  }

  // Purple "My dates" markers for adjusted systems
  const st = reviewsMap[r.id];
  if (isAdjustedStatus(st)) {
    const myS = st.correct_start ? PERIODS.indexOf(st.correct_start) : -1;
    const myE = st.correct_end ? PERIODS.indexOf(st.correct_end) : -1;
    const sameMy = myS >= 0 && myS === myE;
    const mOff = sameMy ? 1.6 : 0;
    const dSz = opts.large ? 4.0 : 3.1;
    const drawMy = (idx, dx) => {
      const xm = L + (idx + 0.5) * step + dx;
      const ym = T + dSz;
      g += `<line x1="${xm.toFixed(1)}" x2="${xm.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#7c3aed" stroke-width="${opts.large ? 2.6 : 2.1}"/>`;
      g += `<polygon points="${xm.toFixed(1)},${(ym - dSz).toFixed(1)} ${(xm + dSz).toFixed(1)},${ym.toFixed(1)} ${xm.toFixed(1)},${(ym + dSz).toFixed(1)} ${(xm - dSz).toFixed(1)},${ym.toFixed(1)}" fill="#7c3aed"/>`;
    };
    if (myS >= 0) drawMy(myS, -mOff);
    if (myE >= 0) drawMy(myE, mOff);
  }

  for (let j = 0; j < K; j++) {
    const vf = r.f[j], obs = r.obs ? r.obs[j] : 100;
    const s1Txt = !r.s1 ? '' : r.s1mSet.has(j) ? ' · Radar: no pass' : ` · Radar: ${r.s1[j].toFixed(2)} ha`;
    const tip = `${fmtQ(PERIODS[j])} · Optical: ${vf.toFixed(2)} ha${s1Txt} · Clear sky: ${obs}% — click for Sentinel-2`;
    g += `<rect class="q-hit" data-id="${esc(r.id)}" data-q="${j}" x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}"><title>${esc(tip)}</title></rect>`;
  }

  const fsz = opts.large ? '10.5px' : '9px';
  g += `<text x="${L - 4}" y="${T + 8}" text-anchor="end" style="font:${fsz} var(--mono);fill:#64748b">${maxY.toFixed(maxY >= 10 ? 0 : 1)}</text>`;
  g += `<text x="${L - 4}" y="${y0}" text-anchor="end" style="font:${fsz} var(--mono);fill:#64748b">0</text>`;
  const yrs = opts.large ? [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026] : [2017, 2019, 2021, 2023, 2025];
  yrs.forEach(yr => {
    const j = (yr - 2017) * 4;
    g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 4}" text-anchor="middle" style="font:${fsz} var(--mono);fill:#64748b">${yr}</text>`;
  });
  g += `<line x1="${L}" x2="${W - R}" y1="${y0}" y2="${y0}" stroke="#cbd5e1"/>`;
  return `<svg viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function sliderReadoutHtml(r) {
  const st = reviewsMap[r.id];
  const isAdj = isAdjustedStatus(st);
  const [sIdx, eIdx] = getSliderIndices(r);
  if (isAdj) {
    const cs = st.correct_start || '';
    const ce = st.correct_end || '';
    const bq = (cs && ce && PERIODS.includes(cs) && PERIODS.includes(ce))
      ? PERIODS.indexOf(ce) - PERIODS.indexOf(cs)
      : -1;
    const rangeTxt = (cs && ce) ? fmtRange(cs, ce, bq) : cs ? `${fmtQ(cs)} → ?` : `? → ${fmtQ(ce)}`;
    const links = [];
    if (cs && PERIODS.includes(cs)) {
      links.push(`<a href="${copernicusUrl(r, cs)}" target="_blank" rel="noopener">Check start ↗</a>`);
    }
    if (ce && ce !== cs && PERIODS.includes(ce)) {
      links.push(`<a href="${copernicusUrl(r, ce)}" target="_blank" rel="noopener">Check end ↗</a>`);
    }
    return `<span class="my">My dates: ${esc(rangeTxt)}</span>${links.join('')}`;
  }
  return `<span>Drag sliders to adjust: <b>${esc(fmtQ(PERIODS[sIdx]))}</b> → <b>${esc(fmtQ(PERIODS[eIdx]))}</b></span>`;
}

function sliderBoxHtml(r, isModal = false) {
  const st = reviewsMap[r.id];
  const isRev = isReviewedStatus(st);
  const isAdj = isAdjustedStatus(st);
  const [sIdx, eIdx] = getSliderIndices(r);
  const showNote = isAdj || !!(st && st.note);
  const note = st?.note || '';
  return `
    <div class="slider-box">
      <div class="sl-top">
        <div class="sl-readout">${sliderReadoutHtml(r)}</div>
        <div class="sl-quick">
          <button class="btn btn-2xs" data-qset="pre-2017" data-id="${esc(r.id)}" type="button" title="Mark built before 2017">Pre-2017</button>
          <button class="btn btn-2xs" data-qset="undated" data-id="${esc(r.id)}" type="button" title="Mark undated">Undated</button>
          ${isRev ? `<button class="btn btn-2xs" data-reset="${esc(r.id)}" type="button" title="Clear review">Reset</button>` : ''}
        </div>
      </div>
      <div class="sl-tracks ${isModal ? 'modal-pad' : ''}">
        <input type="range" class="sl-start" data-id="${esc(r.id)}" min="0" max="${PERIODS.length - 1}" step="1" value="${sIdx}" aria-label="Start quarter">
        <input type="range" class="sl-end" data-id="${esc(r.id)}" min="0" max="${PERIODS.length - 1}" step="1" value="${eIdx}" aria-label="End quarter">
      </div>
      <div class="note-row ${showNote ? '' : 'hidden'}">
        <input class="f-note" data-id="${esc(r.id)}" type="text" placeholder="Optional note (e.g. cloud gap, actual start/end from Sentinel-2)…" value="${esc(note)}">
      </div>
    </div>`;
}

function s2ButtonsHtml(r) {
  const btns = [];
  const seen = new Set();
  const addBtn = (period, label, cls) => {
    if (!period || seen.has(period)) return;
    seen.add(period);
    btns.push(`<a class="s2-btn ${cls}" href="${copernicusUrl(r, period)}" target="_blank" rel="noopener">${esc(label)} (${fmtQ(period)}) ↗</a>`);
  };

  if (r.iBs >= 0 && r.iBh >= 0) {
    if (r.iBs > 0) addBtn(PERIODS[r.iBs - 1], 'Before', '');
    addBtn(r.bs, 'Start', 'start');
    addBtn(r.bh, 'End', 'end');
    if (r.bh !== '2026Q4' && btns.length < 4) addBtn('2026Q4', 'Latest', '');
  } else {
    [['2018Q3', '2018'], ['2020Q3', '2020'], ['2022Q3', '2022'], ['2024Q3', '2024'], ['2026Q4', '2026']].forEach(([p, yr]) => {
      btns.push(`<a class="s2-btn" href="${copernicusUrl(r, p)}" target="_blank" rel="noopener">${yr} ↗</a>`);
    });
  }
  return btns.join('');
}

function timelineBannerHtml(r) {
  const extraPills = [
    r.ms ? '<span class="pill-mini pill-ms">Multi-stage</span>' : '',
    r.rel ? `<span class="pill-mini pill-rel" title="${esc(r.rel)}">Relocated</span>` : '',
    r.s1mSet.size ? '<span class="pill-mini">No radar in some quarters</span>' : '',
  ].filter(Boolean).join('');

  return `
    <div class="tl-strip">
      <span>Timeline: <b>${esc(fmtRange(r.bs, r.bh, r.bq))}</b></span>
      ${extraPills}
    </div>`;
}

function renderStatsAndTabs(shownCount) {
  const base = baseRecords();
  const counts = {};
  for (const [k] of PRIMARY_FILTERS) counts[k] = 0;
  for (const [k] of MORE_FILTERS) counts[k] = 0;
  for (const r of base) {
    for (const [k] of PRIMARY_FILTERS) if (matchesFilter(r, k)) counts[k]++;
    for (const [k] of MORE_FILTERS) if (matchesFilter(r, k)) counts[k]++;
  }
  document.getElementById('filterTabs').innerHTML = PRIMARY_FILTERS.map(([k, lbl]) => {
    const cls = ['tab', filter === k ? 'on' : ''].filter(Boolean).join(' ');
    return `<button class="${cls}" data-f="${esc(k)}" type="button">${esc(lbl)} <span class="cnt">(${counts[k]})</span></button>`;
  }).join('');

  const moreSel = document.getElementById('moreFilter');
  const isMore = MORE_FILTERS.some(([k]) => k === filter);
  moreSel.classList.toggle('active', isMore);
  moreSel.innerHTML = `<option value="">More filters…</option>` +
    MORE_FILTERS.map(([k, lbl]) => `<option value="${esc(k)}" ${filter === k ? 'selected' : ''}>${esc(lbl)} (${counts[k]})</option>`).join('');

  const vals = Object.values(reviewsMap);
  const nAdj = vals.filter(x => isAdjustedStatus(x)).length;
  const nOk = vals.filter(x => x && x.status === 'ok').length;
  document.getElementById('stats').innerHTML =
    `<span><b>${shownCount !== undefined ? shownCount : counts[filter] ?? 0}</b> shown</span>` +
    `<span>·</span><span><b style="color:#15803d">${nOk}</b> OK</span>` +
    `<span>·</span><span><b style="color:#7c3aed">${nAdj}</b> Adjusted</span>`;
}

function render() {
  const list = filteredRecords();
  renderStatsAndTabs(list.length);
  const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  if (page >= totalPages) page = totalPages - 1;
  const slice = list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const grid = document.getElementById('grid');
  grid.className = 'grid ' + (colsCls === 'c2' ? '' : colsCls);

  grid.innerHTML = slice.map(r => {
    const st = reviewsMap[r.id] || {};
    const isAdj = isAdjustedStatus(st);
    const isOk = st.status === 'ok';
    return `
      <article class="card ${isAdj ? 'adjusted' : isOk ? 'ok' : ''}" data-card="${esc(r.id)}">
        <div class="c-head">
          <div style="min-width:0;flex:1">
            <div class="c-title" title="${esc(r.name)}">${esc(r.name)}</div>
            <div class="c-sub">
              <span>${esc(r.cn)}</span>
              <span>·</span>
              <span>${r.a} ha</span>
              <span>·</span>
              <span>${r.cap} MW</span>
              ${r.sd ? `<span>·</span><span>OSM: ${esc(r.sd)}</span>` : ''}
            </div>
          </div>
          <div class="c-actions">
            <button class="btn btn-xs btn-ok ${isOk ? 'on' : ''}" data-ok="${esc(r.id)}" type="button" title="Confirm dates OK">${isOk ? 'OK ✓' : 'OK'}</button>
            <button class="btn btn-xs" data-expand="${esc(r.id)}" type="button" title="Expand details & all quarters">⤢</button>
          </div>
        </div>
        ${timelineBannerHtml(r)}
        <div class="svg-box">${renderChart(r)}</div>
        ${sliderBoxHtml(r, false)}
        <div class="s2-bar">
          ${s2ButtonsHtml(r)}
          <div class="s2-meta">
            ${r.osm ? `<a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
            <button class="sid-copy" data-copy="${esc(r.id)}" type="button" title="Copy ID">${esc(r.id)}</button>
          </div>
        </div>
      </article>`;
  }).join('') || '<div style="padding:20px;color:#64748b">No systems match this filter.</div>';

  const startIdx = list.length ? page * PAGE_SIZE + 1 : 0;
  const endIdx = Math.min((page + 1) * PAGE_SIZE, list.length);
  document.getElementById('pager').innerHTML = `
    <button class="btn" id="pPrev" ${page === 0 ? 'disabled' : ''}>← Prev</button>
    <span>Page <b>${page + 1}</b> / ${totalPages} (${startIdx}–${endIdx} of ${list.length})</span>
    <button class="btn" id="pNext" ${page + 1 >= totalPages ? 'disabled' : ''}>Next →</button>`;
  document.getElementById('pPrev')?.addEventListener('click', () => { if (page > 0) { page--; render(); window.scrollTo(0, 0); } });
  document.getElementById('pNext')?.addEventListener('click', () => { if (page + 1 < totalPages) { page++; render(); window.scrollTo(0, 0); } });

  if (modalId) renderModal();
}

function clearReview(id) {
  if (SEED_REVIEWS[id]) reviewsMap[id] = { status: '' };
  else delete reviewsMap[id];
  save();
  render();
}

function setQuickPreset(id, kind) {
  const cur = reviewsMap[id];
  reviewsMap[id] = {
    status: 'adjusted',
    correct_start: kind,
    correct_end: kind,
    note: cur?.note || '',
  };
  save();
  render();
}

function toggleOk(id) {
  const cur = reviewsMap[id];
  if (cur?.status === 'ok') {
    clearReview(id);
    return;
  }
  const r = BY_ID[id];
  reviewsMap[id] = {
    status: 'ok',
    correct_start: cur?.correct_start || r.bs || '',
    correct_end: cur?.correct_end || r.bh || '',
    note: cur?.note || '',
  };
  save();
  render();
}

function syncSystemDom(id) {
  const r = BY_ID[id];
  if (!r) return;
  const st = reviewsMap[id] || {};
  const isAdj = isAdjustedStatus(st);
  const isOk = st.status === 'ok';
  const [sIdx, eIdx] = getSliderIndices(r);

  const card = document.querySelector(`#grid .card[data-card="${CSS.escape(id)}"]`);
  if (card) {
    card.classList.toggle('adjusted', isAdj);
    card.classList.toggle('ok', isOk);
    const okBtn = card.querySelector('button[data-ok]');
    if (okBtn) {
      okBtn.classList.toggle('on', isOk);
      okBtn.textContent = isOk ? 'OK ✓' : 'OK';
    }
    const svgBox = card.querySelector('.svg-box');
    if (svgBox) svgBox.innerHTML = renderChart(r);
    const ro = card.querySelector('.sl-readout');
    if (ro) ro.innerHTML = sliderReadoutHtml(r);
    const slS = card.querySelector('.sl-start');
    const slE = card.querySelector('.sl-end');
    if (slS && +slS.value !== sIdx) slS.value = sIdx;
    if (slE && +slE.value !== eIdx) slE.value = eIdx;
    const noteRow = card.querySelector('.note-row');
    if (noteRow) noteRow.classList.toggle('hidden', !(isAdj || st.note));
    const quick = card.querySelector('.sl-quick');
    if (quick && !quick.querySelector('[data-reset]')) {
      quick.insertAdjacentHTML('beforeend', `<button class="btn btn-2xs" data-reset="${esc(r.id)}" type="button" title="Clear review">Reset</button>`);
    }
  }

  if (modalId === id) {
    const modal = document.getElementById('modal');
    const chartWrap = modal.querySelector('#mChartWrap');
    if (chartWrap) chartWrap.innerHTML = renderChart(r, { w: 860, h: 230, l: 38, r: 10, t: 12, b: 22, large: true });
    const ro = modal.querySelector('.sl-readout');
    if (ro) ro.innerHTML = sliderReadoutHtml(r);
    const slS = modal.querySelector('.sl-start');
    const slE = modal.querySelector('.sl-end');
    if (slS && +slS.value !== sIdx) slS.value = sIdx;
    if (slE && +slE.value !== eIdx) slE.value = eIdx;
    const mOk = modal.querySelector('#mOk');
    if (mOk) {
      mOk.classList.toggle('on', isOk);
      mOk.textContent = isOk ? 'OK ✓' : 'OK';
    }
    const noteRow = modal.querySelector('.note-row');
    if (noteRow) noteRow.classList.toggle('hidden', !(isAdj || st.note));
    const quick = modal.querySelector('.sl-quick');
    if (quick && !quick.querySelector('[data-reset]')) {
      quick.insertAdjacentHTML('beforeend', `<button class="btn btn-2xs" data-reset="${esc(r.id)}" type="button" title="Clear review">Reset</button>`);
    }
  }

  renderStatsAndTabs();
}

function handleSliderInput(e) {
  const isStart = e.target.classList.contains('sl-start');
  const isEnd = e.target.classList.contains('sl-end');
  if (!isStart && !isEnd) return;
  const id = e.target.dataset?.id;
  if (!id) return;
  const box = e.target.closest('.slider-box');
  const slS = box.querySelector('.sl-start');
  const slE = box.querySelector('.sl-end');
  let sIdx = +slS.value, eIdx = +slE.value;
  if (isStart && sIdx > eIdx) { eIdx = sIdx; slE.value = eIdx; }
  if (isEnd && eIdx < sIdx) { sIdx = eIdx; slS.value = sIdx; }
  const cur = reviewsMap[id];
  reviewsMap[id] = {
    status: 'adjusted',
    correct_start: PERIODS[sIdx],
    correct_end: PERIODS[eIdx],
    note: cur?.note || '',
  };
  save();
  syncSystemDom(id);
}

function quarterMatrixHtml(r) {
  const years = [];
  for (let y = 2017; y <= 2026; y++) years.push(y);
  return `
    <div class="yr-grid">
      ${years.map(y => `
        <div class="yr-box">
          <div class="y">${y}</div>
          <div class="yr-qs">
            ${[1, 2, 3, 4].map(q => {
              const p = `${y}Q${q}`;
              const isBs = r.bs === p, isBh = r.bh === p;
              const cls = isBs && isBh ? 'is-both' : isBs ? 'is-bs' : isBh ? 'is-bh' : '';
              return `<a class="q-link ${cls}" href="${copernicusUrl(r, p)}" target="_blank" rel="noopener" title="Open ${fmtQ(p)} in Copernicus Sentinel-2">Q${q}</a>`;
            }).join('')}
          </div>
        </div>
      `).join('')}
    </div>`;
}

function renderModal() {
  const backdrop = document.getElementById('modalBackdrop');
  if (!modalId || !BY_ID[modalId]) {
    backdrop.classList.remove('open');
    return;
  }
  const r = BY_ID[modalId];
  const list = filteredRecords();
  const pos = list.findIndex(x => x.id === modalId);
  const st = reviewsMap[r.id] || {};
  const isOk = st.status === 'ok';
  const diagNotes = r.flags.map(fl => FLAG_LABELS[fl] || fl);
  if (r.s1b) diagNotes.push(`${r.s1b} cloudy quarter${r.s1b > 1 ? 's' : ''} filled by radar`);

  backdrop.classList.add('open');
  document.getElementById('modal').innerHTML = `
    <div class="m-head">
      <div style="min-width:0;flex:1">
        <h2 id="modalTitle">${esc(r.name)}</h2>
        <div class="c-sub">
          <span>${esc(r.cn)} (${esc(r.rg)})</span>
          <span>·</span><span>${r.a} ha</span>
          <span>·</span><span>${r.cap} MW (${esc(r.src)})</span>
          ${r.sd ? `<span>·</span><span>OSM: ${esc(r.sd)}</span>` : ''}
          ${r.osm ? `<span>·</span><a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
          <span>·</span><span>${esc(r.id)}</span>
        </div>
      </div>
      <div class="c-actions">
        <button class="btn btn-xs" id="mPrev" type="button" ${pos <= 0 ? 'disabled' : ''}>← Prev</button>
        <button class="btn btn-xs" id="mNext" type="button" ${pos < 0 || pos >= list.length - 1 ? 'disabled' : ''}>Next →</button>
        <button class="btn btn-xs btn-ok ${isOk ? 'on' : ''}" id="mOk" type="button">${isOk ? 'OK ✓' : 'OK'}</button>
        <button class="btn btn-xs" id="mClose" type="button">Close</button>
      </div>
    </div>
    <div class="m-body">
      ${timelineBannerHtml(r)}
      ${r.rel ? `<div class="rel-note"><b>Relocation note:</b> ${esc(r.rel)}</div>` : ''}
      <div class="svg-box" id="mChartWrap">${renderChart(r, { w: 860, h: 230, l: 38, r: 10, t: 12, b: 22, large: true })}</div>
      ${sliderBoxHtml(r, true)}
      <div class="m-readout" id="mReadout">Hover any quarter on the chart for exact optical &amp; radar measurements; click to open Sentinel-2 imagery.</div>
      <div class="s2-bar">${s2ButtonsHtml(r)}</div>
      <div>
        <div style="font-size:12px;font-weight:700;margin-bottom:5px;color:var(--muted)">Sentinel-2 imagery by quarter (green = start, amber = end)</div>
        ${quarterMatrixHtml(r)}
      </div>
      ${diagNotes.length ? `<div class="m-diag">Diagnostics: ${esc(diagNotes.join(' · '))}</div>` : ''}
    </div>`;

  document.getElementById('mClose').addEventListener('click', () => { modalId = null; renderModal(); });
  document.getElementById('mOk').addEventListener('click', () => toggleOk(r.id));
  document.getElementById('mPrev').addEventListener('click', () => stepModal(-1));
  document.getElementById('mNext').addEventListener('click', () => stepModal(1));

  const chartWrap = document.getElementById('mChartWrap');
  const readout = document.getElementById('mReadout');
  chartWrap.addEventListener('mousemove', e => {
    const hit = e.target.closest('.q-hit');
    if (!hit) return;
    const j = +hit.dataset.q;
    const vf = r.f[j], vs2 = r.s2[j], vs1 = r.s1 ? r.s1[j] : null;
    const obs = r.obs ? r.obs[j] : 100;
    const pct = v => r.a > 0 ? ` (${Math.round(100 * v / r.a)}%)` : '';
    const s1Text = vs1 === null
      ? 'n/a'
      : r.s1mSet.has(j)
      ? 'no pass'
      : `${vs1.toFixed(2)} ha${pct(vs1)}${r.s1u ? '' : ' (small site)'}`;
    const optNote = vf > vs2 + 1e-4 ? ` (filled from radar; raw optical ${vs2.toFixed(2)} ha)` : '';
    readout.innerHTML =
      `<span><b>${fmtQ(PERIODS[j])}</b></span>` +
      `<span>Optical: <b>${vf.toFixed(2)} ha</b>${pct(vf)}${esc(optNote)}</span>` +
      `<span>Radar: <b>${s1Text}</b></span>` +
      `<span>Clear sky: <b>${obs}%</b></span>`;
  });
  chartWrap.addEventListener('click', e => {
    const hit = e.target.closest('.q-hit');
    if (hit) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), '_blank', 'noopener');
  });
}

function stepModal(delta) {
  if (!modalId) return;
  const list = filteredRecords();
  const pos = list.findIndex(x => x.id === modalId);
  if (pos < 0) return;
  const next = list[pos + delta];
  if (next) {
    modalId = next.id;
    renderModal();
  }
}

document.getElementById('grid').addEventListener('click', e => {
  const ok = e.target.closest('button[data-ok]');
  if (ok) { toggleOk(ok.dataset.ok); return; }
  const qset = e.target.closest('button[data-qset]');
  if (qset) { setQuickPreset(qset.dataset.id, qset.dataset.qset); return; }
  const rst = e.target.closest('button[data-reset]');
  if (rst) { clearReview(rst.dataset.reset); return; }
  const ex = e.target.closest('button[data-expand]');
  if (ex) { modalId = ex.dataset.expand; renderModal(); return; }
  const cp = e.target.closest('button[data-copy]');
  if (cp) {
    const id = cp.dataset.copy;
    navigator.clipboard?.writeText(id).catch(() => {});
    cp.textContent = 'Copied!';
    setTimeout(() => { cp.textContent = id; }, 900);
    return;
  }
  const hit = e.target.closest('.q-hit');
  if (hit) {
    const r = BY_ID[hit.dataset.id];
    if (r) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), '_blank', 'noopener');
  }
});

document.getElementById('modal').addEventListener('click', e => {
  const qset = e.target.closest('button[data-qset]');
  if (qset) { setQuickPreset(qset.dataset.id, qset.dataset.qset); return; }
  const rst = e.target.closest('button[data-reset]');
  if (rst) { clearReview(rst.dataset.reset); return; }
});

document.getElementById('grid').addEventListener('input', e => {
  if (e.target.classList.contains('sl-start') || e.target.classList.contains('sl-end')) {
    handleSliderInput(e);
  } else if (e.target.classList.contains('f-note')) {
    const id = e.target.dataset?.id;
    if (!id) return;
    const cur = reviewsMap[id] || { status: 'adjusted', correct_start: '', correct_end: '', note: '' };
    cur.note = e.target.value;
    reviewsMap[id] = cur;
    save();
  }
});

document.getElementById('modal').addEventListener('input', e => {
  if (e.target.classList.contains('sl-start') || e.target.classList.contains('sl-end')) {
    handleSliderInput(e);
  } else if (e.target.classList.contains('f-note')) {
    const id = e.target.dataset?.id;
    if (!id) return;
    const cur = reviewsMap[id] || { status: 'adjusted', correct_start: '', correct_end: '', note: '' };
    cur.note = e.target.value;
    reviewsMap[id] = cur;
    save();
    const cardInput = document.querySelector(`#grid .f-note[data-id="${CSS.escape(id)}"]`);
    if (cardInput) cardInput.value = e.target.value;
  }
});

document.getElementById('modalBackdrop').addEventListener('click', e => {
  if (e.target.id === 'modalBackdrop') { modalId = null; renderModal(); }
});
document.addEventListener('keydown', e => {
  if (!modalId) return;
  const tag = document.activeElement?.tagName;
  if (e.key === 'Escape') { modalId = null; renderModal(); return; }
  if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
  if (e.key === 'ArrowLeft') { e.preventDefault(); stepModal(-1); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); stepModal(1); }
});

document.getElementById('filterTabs').addEventListener('click', e => {
  const b = e.target.closest('.tab'); if (!b) return;
  filter = b.dataset.f; page = 0; render();
});
document.getElementById('moreFilter').addEventListener('change', e => {
  if (e.target.value) { filter = e.target.value; page = 0; render(); }
});
document.getElementById('sortBy').addEventListener('change', e => { sortBy = e.target.value; page = 0; render(); });
document.getElementById('countrySel').addEventListener('change', e => { country = e.target.value; page = 0; render(); });
document.getElementById('colsSel').addEventListener('change', e => { colsCls = e.target.value; render(); });
document.getElementById('chkHideReviewed').addEventListener('change', e => { hideReviewed = e.target.checked; page = 0; render(); });
document.getElementById('search').addEventListener('input', e => { query = e.target.value; page = 0; render(); });

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = [
    'site_id', 'name', 'country', 'area_ha', 'capacity_mw', 'osm_start_date',
    'build_start', 'build_end', 'build_quarters',
    'multistage', 'status', 'correct_start', 'correct_end', 'note',
  ];
  const escCsv = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const r of RECORDS) {
    const st = reviewsMap[r.id];
    if (!isReviewedStatus(st)) continue;
    const cs = st.correct_start || (st.status === 'ok' ? (r.bs || '') : '');
    const ce = st.correct_end || (st.status === 'ok' ? (r.bh || '') : '');
    rows.push([
      r.id, r.name, r.cn, r.a, r.cap, r.sd, r.bs, r.bh, r.bq >= 0 ? r.bq : '',
      r.ms ? '1' : '0', st.status, cs, ce, st.note || '',
    ].map(escCsv).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_timing_feedback_v13.csv';
  a.click();
});

document.getElementById('btnImport').addEventListener('click', () => document.getElementById('fileImport').click());
document.getElementById('fileImport').addEventListener('change', e => {
  const f = e.target.files[0]; if (!f) return;
  const reader = new FileReader();
  reader.onload = () => {
    const lines = reader.result.split(/\r?\n/).filter(Boolean);
    if (lines.length < 2) return;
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
    const idx = k => hdr.indexOf(k);
    const iId = idx('site_id'), iSt = idx('status'),
      iCs = idx('correct_start'), iCe = idx('correct_end'), iN = idx('note');
    if (iId < 0) return;
    for (let i = 1; i < lines.length; i++) {
      const row = parse(lines[i]);
      const id = row[iId];
      if (!id) continue;
      const rawSt = iSt >= 0 && row[iSt] ? row[iSt] : 'adjusted';
      reviewsMap[id] = {
        status: rawSt === 'flagged' ? 'adjusted' : rawSt,
        correct_start: iCs >= 0 ? (row[iCs] || '') : '',
        correct_end: iCe >= 0 ? (row[iCe] || '') : '',
        note: iN >= 0 ? (row[iN] || '') : '',
      };
    }
    save(); render();
  };
  reader.readAsText(f);
  e.target.value = '';
});

initCountries();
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
    n_s1gap = sum(1 for r in records if "s1_gap" in r["flags"])
    n_long = sum(1 for r in records if "long_continuous" in r["flags"])
    n_ms = sum(1 for r in records if "multistage" in r["flags"])
    n_s1diff = sum(1 for r in records if "s1_s2_diff" in r["flags"])
    n_blip = sum(1 for r in records if "early_blip" in r["flags"])
    n_osm = sum(1 for r in records if "osm_mismatch" in r["flags"])
    print(
        f"Wrote {OUT_HTML} ({len(records)} systems; "
        f"s1_gap={n_s1gap}, suspicious={n_susp}, long_continuous={n_long}, "
        f"multistage={n_ms}, s1_s2_diff={n_s1diff}, early_blip={n_blip}, osm_mismatch={n_osm})"
    )


if __name__ == "__main__":
    main()
