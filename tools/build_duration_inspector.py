#!/usr/bin/env python3
"""
Build a standalone HTML Construction Duration Bucket Inspector (fpv_duration_inspector_v13.html)
for Floating PV Atlas v13. Mirrors the exact 7 duration buckets of Atlas v13's Construction
duration chart (plus Pre-2017, Undated, and Damage/events), renders an interactive Satellite +
Polygon Locator Map directly on every card (highlighting the target polygon in yellow, host
water in blue, and nearby FPV systems within 2.5 km in coral), and flags all Atlas v13
damage, removal, and relocation events on the cards and charts.

Writes:
  ../fpv_duration_inspector_v13.html
"""
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
V3_DIR = WORKSPACE / "fpv_timing_out_v3"
OUT_HTML = WORKSPACE / "fpv_duration_inspector_v13.html"


def load_js_var(rel_path, var_name):
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text.split("window." + var_name + "=", 1)[1])[0]


def to_float(v, default=math.nan):
    if v is None or v == "":
        return default
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def r3(v):
    return 0 if v == 0 else round(v / 1e4, 3)


def extract_rings(geom, max_pts=80):
    polys = [geom["c"]] if geom["t"] == "P" else geom["c"]
    out = []
    for poly in polys:
        for ring in poly:
            pts = ring
            if max_pts and len(pts) > max_pts:
                step = (len(pts) - 1) / float(max_pts - 1)
                pts = [pts[int(round(i * step))] for i in range(max_pts - 1)] + [pts[0]]
            cleaned = [[round(pt[0], 5), round(pt[1], 5)] for pt in pts]
            if len(cleaned) >= 3:
                out.append(cleaned)
    return out


def compute_s1_gaps(periods):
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
        out[sid] = [] if max(obs, default=0.0) < 0.50 else [j for j, v in enumerate(obs) if v < 0.50]
    return out


def duration_bucket(s):
    bh = s.get("bh")
    bq = s.get("bq")
    if not bh:
        return "undated"
    if bh == "2017Q1":
        return "pre2017"
    if bq is None:
        return "other"
    if s.get("ms"):
        return "ms"
    if bq == 0:
        return "q0"
    if bq == 1:
        return "q1"
    if bq == 2:
        return "q2"
    if bq == 3:
        return "q3"
    if 4 <= bq <= 5:
        return "q4_5"
    return "q6p"


def build_data():
    systems = load_js_var("data/systems.js", "FPV_SYSTEMS")
    ts = load_js_var("data/timeseries.js", "FPV_TS")
    geom = load_js_var("data/geometry.js", "FPV_GEOM")
    water_sets_raw = load_js_var("data/water.js", "FPV_WATER_SETS")
    water_of = load_js_var("data/water.js", "FPV_WATER_OF")

    periods = ts["periods"]
    by_ts = ts["byId"]
    p_idx = {p: i for i, p in enumerate(periods)}
    K = len(periods)
    s1_gaps = compute_s1_gaps(periods)

    water_sets = {
        wk: [ring for w in wset for ring in extract_rings(w["g"], max_pts=80)]
        for wk, wset in water_sets_raw.items()
    }

    records = []
    for s in systems:
        sid = s["id"]
        rec = by_ts[sid]
        f = [r3(v) for v in rec["f"]]
        s2 = [r3(v) for v in rec.get("s2", rec["f"])]
        diffs = [[j, s2[j]] for j in range(K) if abs(s2[j] - f[j]) > 1e-4]
        s1 = [r3(v) for v in rec["s1"]] if rec.get("s1") else None
        s1u = 1 if rec.get("u") else 0
        obs = rec.get("obs") or [100] * K

        lat, lon = s["lat"], s["lon"]
        cos_lat = max(0.15, math.cos(math.radians(lat)))
        nb = []
        for o in systems:
            oid = o["id"]
            if oid == sid:
                continue
            dy = (o["lat"] - lat) * 111.32
            dx = (o["lon"] - lon) * 111.32 * cos_lat
            if dx * dx + dy * dy <= 2.5 * 2.5:
                nb.append(oid)

        bs = s.get("bs") or ""
        bh = s.get("bh") or ""
        bq = s.get("bq")
        dc_mw = s.get("dc") if s.get("dc") is not None else (s.get("cap") or s.get("est") or 0)

        records.append({
            "id": sid,
            "name": s.get("name") or sid,
            "cn": s.get("cn") or "",
            "rg": s.get("rg") or "",
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "a": round(s["a"], 3),
            "dc": round(dc_mw, 2),
            "osm": s.get("osm") or "",
            "sd": s.get("sd") or "",
            "bs": bs,
            "bh": bh,
            "bq": bq if bq is not None else -1,
            "iBs": p_idx.get(bs, -1),
            "iBh": p_idx.get(bh, -1),
            "ms": 1 if s.get("ms") else 0,
            "bkt": duration_bucket(s),
            "relQ": s.get("rel") or "",
            "rel": s.get("relNote") or "",
            "s1u": s1u,
            "s1m": s1_gaps.get(sid, []),
            "f": f,
            "d": diffs,
            "s1": s1,
            "obs": obs,
            "wk": water_of.get(sid, ""),
            "nb": nb,
            "poly": extract_rings(geom[sid], max_pts=80),
        })

    records.sort(key=lambda r: (-r["bq"], -r["dc"], -r["a"]))
    return periods, records, water_sets


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Atlas v13 · Construction Duration Bucket Inspector</title>
<style>
:root{
  --bg:#f4f6f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--red:#dc2626;--green:#15803d;--violet:#7c3aed;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--sans);background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:30;background:var(--card);border-bottom:1px solid var(--line);padding:10px 18px 10px;display:flex;flex-direction:column;gap:8px;box-shadow:0 1px 4px rgba(15,23,42,.05)}
.h-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header h1{margin:0;font-size:15.5px;font-weight:700;letter-spacing:-.01em}
.stats{font-size:12px;color:var(--muted);display:flex;gap:8px;align-items:center}
.stats b{color:var(--ink)}
.spacer{flex:1}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:5px 10px;border-radius:7px;font-size:12px;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px;line-height:1.2}
.btn:hover{background:#f1f5f9;border-color:#cbd5e1}
.btn:disabled{opacity:.45;cursor:default;pointer-events:none}
.btn-xs{padding:3px 8px;font-size:11.5px;border-radius:6px}
.btn-2xs{padding:2px 7px;font-size:10.5px;border-radius:5px}
.btn-primary{background:var(--blue);border-color:var(--blue);color:#fff}
.btn-primary:hover{background:#165a87}
.btn-flag.on-ok{background:#15803d;border-color:#15803d;color:#fff}
.btn-flag.on-ms{background:#0f766e;border-color:#0f766e;color:#fff}
.btn-flag.on-bad{background:#dc2626;border-color:#dc2626;color:#fff}
.ctrl{padding:5px 8px;border:1px solid var(--line);border-radius:6px;font-size:12px;background:#fff;color:var(--ink)}
.chk-lbl{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none}

/* Top interactive Duration Bar Chart */
.dur-strip{display:flex;align-items:flex-end;gap:14px;flex-wrap:wrap}
.dur-bars{display:grid;grid-template-columns:repeat(7,minmax(68px,1fr));gap:6px;flex:1;min-width:500px;max-width:740px}
.d-bar{border:1px solid var(--line);background:#f8fafc;border-radius:8px;padding:5px 6px 4px;display:flex;flex-direction:column;align-items:center;gap:3px;cursor:pointer;transition:border-color .12s,background .12s,box-shadow .12s}
.d-bar:hover{border-color:#94a3b8;background:#f1f5f9}
.d-bar.on{border-color:var(--ink);background:#fff;box-shadow:0 0 0 2px rgba(15,23,42,.15)}
.d-cnt{font-family:var(--mono);font-size:11.5px;font-weight:700;color:var(--ink)}
.d-well{width:100%;height:34px;display:flex;align-items:flex-end;justify-content:center;padding:0 18%}
.d-fill{width:100%;border-radius:3px 3px 1px 1px;min-height:3px;transition:height .18s}
.d-lbl{font-size:10.5px;color:var(--muted);font-weight:600;white-space:nowrap}
.d-bar.on .d-lbl{color:var(--ink);font-weight:700}

.extra-tabs{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.tab{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:4px 10px;border-radius:99px;font-size:11.5px;cursor:pointer;display:inline-flex;align-items:center;gap:5px}
.tab:hover{border-color:#cbd5e1;color:var(--ink)}
.tab.ev{border-color:#fcd34d;background:#fffbeb;color:#92400e;font-weight:600}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.tab .cnt{opacity:.75;font-family:var(--mono);font-size:10.5px}
.legend-bar{display:flex;gap:10px;align-items:center;font-size:11px;color:var(--muted);flex-wrap:wrap}
.legend-bar span{display:inline-flex;align-items:center;gap:4px}
.sw{display:inline-block;width:10px;height:8px;border-radius:2px}
.ln{display:inline-block;width:12px;height:0;border-top:2px solid}

.grid-wrap{padding:16px 18px}
.grid{display:grid;gap:14px;grid-template-columns:minmax(0,1fr);max-width:1220px;margin:0 auto}
.grid.c2{grid-template-columns:repeat(2,minmax(0,1fr));max-width:none}
@media(max-width:1120px){.grid.c2{grid-template-columns:minmax(0,1fr)}}

.card{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:13px 15px;display:flex;flex-direction:column;gap:9px}
.card.ok{border-color:#86efac;background:#f7fef9}
.card.msflag{border-color:#5eead4;background:#f0fdfa}
.card.bad{border-color:#fca5a5;background:#fef2f2}
.c-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.c-title{font-size:14.5px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.c-sub{font-size:12px;color:var(--muted);display:flex;gap:7px;flex-wrap:wrap;align-items:center;margin-top:3px}
.c-actions{display:flex;gap:4px;flex-shrink:0;align-items:center}
.dur-pill{font-size:11px;font-weight:700;padding:1px 7px;border-radius:99px;background:#e2e8f0;color:#1e293b}
.dur-pill.ms{background:#ccfbf1;color:#115e59}
.dur-pill.long{background:#fee2e2;color:#991b1b}
.dur-pill.mid{background:#fef3c7;color:#92400e}
.ev-pill{font-size:11px;font-weight:700;padding:1px 7px;border-radius:99px;background:#fef3c7;border:1px solid #f59e0b;color:#92400e}
.ev-pill.rem{background:#ffe4e6;border-color:#fb7185;color:#9f1239}
.ev-pill.rel{background:#ede9fe;border-color:#a78bfa;color:#5b21b6}
.nb-pill{font-size:10.5px;font-weight:600;padding:1px 6px;border-radius:99px;background:#ffe4e6;color:#9f1239}

.card-body{display:grid;grid-template-columns:270px minmax(0,1fr);gap:14px;align-items:start}
.grid.c2 .card-body{grid-template-columns:minmax(0,1fr)}
@media(max-width:780px){.card-body{grid-template-columns:minmax(0,1fr)}}

.map-col{display:flex;flex-direction:column;gap:4px}
.map-box{position:relative;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden;background:#0f172a;aspect-ratio:270/196}
.map-box svg{width:100%;height:100%;display:block}
.map-ctrl{position:absolute;top:6px;left:6px;display:flex;flex-direction:column;gap:3px;z-index:2}
.map-ctrl button{width:22px;height:22px;border:1px solid rgba(15,23,42,.3);background:rgba(255,255,255,.92);color:var(--ink);border-radius:5px;font-size:13px;font-weight:700;cursor:pointer;padding:0;display:flex;align-items:center;justify-content:center}
.map-ctrl button:hover{background:#fff}
.map-links{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;color:var(--dim)}
.map-links a,.map-links button{color:var(--blue);text-decoration:none;font-family:var(--mono);border:0;background:none;padding:0;font-size:11px;cursor:pointer}
.map-links a:hover,.map-links button:hover{text-decoration:underline}

.ts-col{display:flex;flex-direction:column;gap:6px;min-width:0}
.ev-note{font-size:11.5px;color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:7px;padding:5px 8px}
.ev-note.rel{color:#5b21b6;background:#f5f3ff;border-color:#ddd6fe}
.ev-note.rem{color:#9f1239;background:#fff1f2;border-color:#fecdd3}

.svg-box svg{width:100%;height:auto;display:block}
.q-hit{fill:transparent;cursor:pointer}
.q-hit:hover{fill:rgba(29,111,165,.10)}

.note-row{display:flex;gap:6px;align-items:center}
.note-row.hidden{display:none}
.note-row input{flex:1;min-width:0;font-size:12px;padding:4px 8px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}

.s2-bar{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding-top:6px;border-top:1px solid #f1f5f9}
.s2-btn{font-size:11.5px;padding:3px 8px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;color:var(--blue);text-decoration:none;font-weight:600;white-space:nowrap}
.s2-btn:hover{background:#eff6ff;border-color:#93c5fd}
.s2-btn.start{border-color:#86efac;background:#f0fdf4;color:#166534}
.s2-btn.end{border-color:#fcd34d;background:#fffbeb;color:#92400e}
.s2-meta{margin-left:auto;display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:11px;color:#64748b}
.s2-meta a{color:var(--blue);text-decoration:none}
.s2-meta a:hover{text-decoration:underline}
.sid-copy{border:0;background:none;padding:0;font:inherit;color:#94a3b8;cursor:pointer}
.sid-copy:hover{color:var(--ink);text-decoration:underline}
.pager{display:flex;justify-content:center;align-items:center;gap:10px;padding:14px 16px 28px;font-size:12.5px}

/* Modal */
.modal-backdrop{position:fixed;inset:0;z-index:50;background:rgba(15,23,42,.58);display:none;align-items:center;justify-content:center;padding:14px}
.modal-backdrop.open{display:flex}
.modal{background:var(--card);border:1px solid var(--line);border-radius:12px;width:min(1180px,100%);max-height:94vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 50px rgba(15,23,42,.25)}
.m-head{padding:11px 16px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.m-head h2{margin:0;font-size:16px;font-weight:700}
.m-body{padding:14px 16px;overflow-y:auto;display:flex;flex-direction:column;gap:12px}
.m-split{display:grid;grid-template-columns:380px minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:900px){.m-split{grid-template-columns:minmax(0,1fr)}}
.m-body .map-box{aspect-ratio:380/280}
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
</style>
</head>
<body>
<header>
  <div class="h-row">
    <h1>Atlas v13 · Construction Duration Inspector</h1>
    <div class="stats" id="stats"></div>
    <div class="spacer"></div>
    <input id="search" class="ctrl" type="search" placeholder="Search name, country, ID…" style="width:185px">
    <select id="countrySel" class="ctrl" aria-label="Country"></select>
    <select id="sizeSel" class="ctrl" aria-label="Size filter">
      <option value="">All sizes</option>
      <option value="u">&ge; 10 ha</option>
      <option value="m">2–10 ha</option>
      <option value="s">0.5–2 ha</option>
      <option value="t">&lt; 0.5 ha</option>
    </select>
    <select id="sortBy" class="ctrl" aria-label="Sort by">
      <option value="bq_desc">Sort: Longest build</option>
      <option value="dc_desc">Sort: Largest (MWp)</option>
      <option value="area_asc">Sort: Smallest (ha)</option>
      <option value="newest">Sort: Newest</option>
      <option value="oldest">Sort: Oldest</option>
    </select>
    <select id="colsSel" class="ctrl" aria-label="Columns">
      <option value="c1" selected>1 col (map + chart)</option>
      <option value="c2">2 cols</option>
    </select>
    <label class="chk-lbl"><input type="checkbox" id="chkSat" checked>Satellite</label>
    <button class="btn btn-primary" id="btnExport" type="button">Export Notes CSV</button>
  </div>
  <div class="dur-strip">
    <div class="dur-bars" id="durBars"></div>
    <div style="display:flex;flex-direction:column;gap:6px;flex:1;min-width:290px">
      <div class="extra-tabs" id="extraTabs"></div>
      <div class="legend-bar">
        <span><i class="sw" style="background:#facc15;border:1px solid #0f172a"></i>Target polygon</span>
        <span><i class="ln" style="border-color:#fb7185;border-top-style:dashed"></i>Nearby FPV</span>
        <span><i class="sw" style="background:#0f766e"></i>Optical (S2)</span>
        <span><i class="ln" style="border-color:#1d6fa5"></i>Radar (S1)</span>
        <span><i class="ln" style="border-color:#16a34a;border-top-style:dashed"></i>Start</span>
        <span><i class="ln" style="border-color:#d97706;border-top-style:dashed"></i>End</span>
        <span><i class="sw" style="background:rgba(217,119,6,.35)"></i>Damage/removal</span>
      </div>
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
const WATER_SETS = __WATER_SETS__;
for (const r of RECORDS) {
  const s2 = r.f.slice();
  if (r.d) for (const [j, v] of r.d) s2[j] = v;
  r.s2 = s2;
  r.s1mSet = new Set(r.s1m || []);
}
const BY_ID = Object.fromEntries(RECORDS.map(r => [r.id, r]));
const STORAGE_KEY = 'fpv_v13_duration_qa_v1';
const PAGE_SIZE = 30;

const VERIFIED_EVENTS = {
  way_676954938: {
    evType: 'dip',
    evQ: PERIODS.indexOf('2018Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Temp. removed',
    evNote: 'Temporarily removed around mid-September 2018 (2018 Q4 drop in Sentinel-1 radar) and reinstalled by 2019 Q1.',
  },
  way_1578349687: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2024Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Offshore pilot visible for two quarters in Sentinel-2 imagery (2024 Q2–Q3) and removed by 2024 Q4.',
  },
  way_1578352646: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2025Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Short-lived system in the Netherlands visible in 2025 Q3 and removed by 2025 Q4.',
  },
  way_1508819401: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2026Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'System in Spain removed in 2026 Q4 (-89% optical, -97% radar).',
  },
  way_1499735932: {
    evType: 'dip',
    evQ: PERIODS.indexOf('2024Q4'),
    evDd: 33,
    evConf: 90,
    evTag: 'Damage / partial',
    evNote: 'Partial damage or loss in Spain during 2024 Q4–2025 Q1 (-33% optical, -28% radar).',
  },
  way_1101433136: {
    evType: 'dip',
    evQ: PERIODS.indexOf('2019Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Storm damage',
    evNote: 'Shintaku Tameike (Japan): storm damage in 2019 Q4–2020 Q2 dropped optical fraction to 0% while wreckage kept Sentinel-1 high; rebuilt by 2020 Q3.',
  },
  way_1499256356: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2025Q1'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system at Magat Dam (Philippines) removed in 2025 Q1 (2024 Q3–Q4 optical zeros were cloud-masked while Sentinel-1 remained near 100%).',
  },
  way_1499612406: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2024Q1'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Part of a five-unit cluster in China removed by 2024 Q1.',
  },
  way_1499612407: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2024Q1'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Part of a five-unit cluster in China removed by 2024 Q1.',
  },
  way_1499665142: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2024Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Malaysia removed by 2024 Q4.',
  },
  relation_22208270: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2023Q1'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in China removed by 2023 Q1.',
  },
  way_1523953474: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2022Q3'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Colombia removed by 2022 Q3.',
  },
  way_1499665851: {
    evType: 'rel',
    evQ: PERIODS.indexOf('2025Q2'),
    evDd: 100,
    evConf: 95,
    evTag: 'Relocated',
    evNote: 'Relocated to the edge of the pond in the United Kingdom by 2025 Q2.',
  },
  way_1499665686: {
    evType: 'rel',
    evQ: PERIODS.indexOf('2024Q2'),
    evDd: 100,
    evConf: 95,
    evTag: 'Relocated',
    evNote: 'Relocated to the edge of the pond in the United Kingdom by 2024 Q2.',
  },
  way_1499650526: {
    evType: 'rel',
    evQ: PERIODS.indexOf('2025Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Relocated',
    evNote: 'Relocated within the pond in Chile by 2025 Q4.',
  },
  way_1528826081: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2025Q3'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Thailand removed by 2025 Q3.',
  },
  way_1516907570: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2023Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in the United Arab Emirates removed in 2023 Q4 (confirmed by Sentinel-1 radar drop to 0%).',
  },
  way_1591320740: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2024Q3'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Jamaica removed by 2024 Q3.',
  },
  way_1015272268: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2023Q2'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in the Netherlands removed by 2023 Q2.',
  },
  way_1498169255: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2023Q1'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Russia removed by 2023 Q1.',
  },
  way_1509733985: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2026Q2'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Poland removed by 2026 Q2.',
  },
  way_1499305024: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2026Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Chile removed by 2026 Q4 (optical and Sentinel-1 radar both dropped to 0%).',
  },
  way_1509733984: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2026Q2'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Poland (paired with way_1509733985) removed in 2026 Q2.',
  },
  way_1585023310: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2025Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Short-lived system in Norway active in 2025 Q2–Q3 and removed by 2025 Q4 (optical and Sentinel-1 dropped to 0%).',
  },
  way_1583890970: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2019Q4'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Australia removed in 2019 Q4 (Sentinel-1 radar dropped from 100% to 0%).',
  },
  way_1499689483: {
    evType: 'rem',
    evQ: PERIODS.indexOf('2023Q2'),
    evDd: 100,
    evConf: 95,
    evTag: 'Removed',
    evNote: 'Small system in Panama removed in 2023 Q2 (Sentinel-1 radar dropped from 100% to 0%).',
  },
};

function medianArr(arr) {
  if (!arr.length) return null;
  const s = [...arr].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : 0.5 * (s[m - 1] + s[m]);
}
function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, x)); }

/* Replicate Atlas v13's dual-sensor damage, removal & relocation detection */
function detectEvents() {
  const K = PERIODS.length;
  for (const r of RECORDS) {
    r.evType = ''; r.evQ = -1; r.evDd = 0; r.evConf = 0; r.evTag = ''; r.evNote = '';
    if (r.relQ) {
      r.evType = 'rel';
      r.evQ = PERIODS.indexOf(r.relQ);
      r.evConf = 95;
      r.evTag = 'Relocated';
      r.evNote = r.rel || `Relocated in ${r.relQ}`;
    }
    if (r.s1u && r.s1 && r.f.length >= 6) {
      const f = r.f, s1 = r.s1;
      const usual = [...f].sort((a, b) => a - b).slice(-4).reduce((a, b) => a + b, 0) / 4;
      if (usual >= Math.max(r.a * 0.40, 0.15)) {
        const firstFull = f.findIndex(v => v >= 0.70 * usual);
        if (firstFull >= 0) {
          const opIdx = [];
          for (let j = firstFull; j < K; j++) if (f[j] >= 0.50 * usual) opIdx.push(j);
          if (opIdx.length >= 3) {
            const lastHealthy = opIdx[opIdx.length - 1];
            const s1Base = medianArr(opIdx.map(j => s1[j]));
            if (s1Base != null && s1Base >= Math.max(r.a * 0.30, 0.10)) {
              const fOp = opIdx.map(j => f[j] / usual), s1Op = opIdx.map(j => s1[j] / s1Base);
              const fMed = medianArr(fOp), s1Med = medianArr(s1Op);
              const fMad = medianArr(fOp.map(x => Math.abs(x - fMed)));
              const s1Mad = medianArr(s1Op.map(x => Math.abs(x - s1Med)));
              const stab = clamp(1 - 2 * (fMad + s1Mad), 0, 1);
              const sizeS = clamp(Math.log10(Math.max(r.a, 0.1) * 10) / 2.2, 0, 1);

              /* 1. Removal */
              if (firstFull < K - 3 && f[K - 2] < 0.15 * usual && f[K - 1] < 0.15 * usual && s1[K - 2] < 0.35 * s1Base && s1[K - 1] < 0.35 * s1Base) {
                const remQ = Math.min(lastHealthy + 1, K - 1);
                const optD = 1 - (f[K - 1] + f[K - 2]) / (2 * usual);
                const radD = 1 - (s1[K - 1] + s1[K - 2]) / (2 * s1Base);
                r.evType = 'rem'; r.evQ = remQ; r.evDd = 100;
                r.evConf = Math.round(100 * (0.40 * Math.min(optD, radD) + 0.25 * stab + 0.20 * Math.min(1, (K - remQ) / 4) + 0.15 * sizeS));
                r.evTag = 'Removed';
                r.evNote = `Array no longer detected from ${PERIODS[remQ]} (confidence ${r.evConf}%)`;
              } else if (lastHealthy > firstFull + 1) {
                /* 2. Mid-life drop */
                const dipJs = [];
                for (let j = firstFull + 1; j < lastHealthy; j++) {
                  if (f[j] < 0.70 * usual && s1[j] < 0.70 * s1Base) dipJs.push(j);
                }
                if (dipJs.length >= 2) {
                  let minJ = dipJs[0], minScore = Infinity;
                  for (const j of dipJs) {
                    const sc = f[j] / usual + s1[j] / s1Base;
                    if (sc < minScore) { minScore = sc; minJ = j; }
                  }
                  const optD = 1 - f[minJ] / usual, radD = 1 - s1[minJ] / s1Base;
                  let dur = 1;
                  for (const d of [-1, 1]) { let k = minJ + d; while (dipJs.includes(k)) { dur++; k += d; } }
                  if (dur >= 2 && optD >= 0.50 && !(Math.min(optD, radD) < 0.45 && stab < 0.55)) {
                    let startJ = minJ;
                    while (dipJs.includes(startJ - 1) && (1 - f[startJ - 1] / usual) >= 0.60 * optD && (1 - s1[startJ - 1] / s1Base) >= 0.60 * radD) startJ--;
                    const agree = 1 - Math.abs(optD - radD);
                    r.evType = 'dip'; r.evQ = startJ; r.evDd = Math.round(optD * 100);
                    r.evConf = Math.round(100 * (0.38 * Math.min(optD, radD) + 0.22 * agree + 0.20 * stab + 0.10 * Math.min(1, dur / 3) + 0.10 * sizeS));
                    r.evTag = `Damage / −${r.evDd}% drop`;
                    r.evNote = `Mid-timeline optical & radar drop (${r.evDd}% at ${PERIODS[startJ]}, confidence ${r.evConf}%)`;
                  }
                }
              }
              /* 3. Sustained partial damage / step-down */
              if (!r.evType && K - firstFull >= 6) {
                let best = null;
                for (let t = firstFull + 4; t < K - 1; t++) {
                  const preF = f.slice(firstFull, t), postF = f.slice(t);
                  const preS1 = s1.slice(firstFull, t), postS1 = s1.slice(t);
                  const pfMed = medianArr(preF), qfMed = medianArr(postF);
                  const psMed = medianArr(preS1), qsMed = medianArr(postS1);
                  if (pfMed < 0.70 * usual || psMed < Math.max(r.a * 0.30, 0.10)) continue;
                  const optD = 1 - qfMed / pfMed, radD = 1 - qsMed / psMed;
                  if (Math.min(optD, radD) < 0.18 || Math.max(optD, radD) < 0.25) continue;
                  const preFMad = medianArr(preF.map(x => Math.abs(x / pfMed - 1)));
                  const preS1Mad = medianArr(preS1.map(x => Math.abs(x / psMed - 1)));
                  const preStab = clamp(1 - 2 * (preFMad + preS1Mad), 0, 1);
                  if (preStab < 0.75) continue;
                  let cons = 0;
                  for (let j = 0; j < postF.length; j++) if (postF[j] <= 0.85 * pfMed && postS1[j] <= 0.85 * psMed) cons++;
                  if (cons / postF.length < 0.75) continue;
                  const sc = Math.min(optD, radD) + 0.3 * Math.max(optD, radD);
                  if (!best || sc > best.sc) best = { sc, t, optD, radD, preStab, dur: postF.length };
                }
                if (best) {
                  let startT = best.t;
                  const pfMed0 = medianArr(f.slice(firstFull, best.t)), psMed0 = medianArr(s1.slice(firstFull, best.t));
                  while (startT > firstFull + 1 && f[startT - 1] <= 0.85 * pfMed0 && s1[startT - 1] <= 0.85 * psMed0) startT--;
                  r.evType = 'dip'; r.evQ = startT; r.evDd = Math.round(best.optD * 100);
                  r.evConf = Math.round(100 * (0.35 * Math.min(best.optD, best.radD) + 0.15 * Math.max(best.optD, best.radD) + 0.25 * best.preStab + 0.15 * Math.min(1, best.dur / 4) + 0.10 * sizeS));
                  r.evTag = `Step-down −${r.evDd}%`;
                  r.evNote = `Sustained partial step-down from ${PERIODS[startT]} (−${r.evDd}%, confidence ${r.evConf}%)`;
                }
              }
            }
          }
        }
      }
    }
    const ov = VERIFIED_EVENTS[r.id];
    if (ov) Object.assign(r, ov);
  }
}
detectEvents();

const BUCKETS = [
  ['q0', '0 Q (≤3 mo)', '#93c5fd'],
  ['q1', '1 Q', '#38bdf8'],
  ['q2', '2 Q', '#1d6fa5'],
  ['q3', '3 Q', '#1d6fa5'],
  ['q4_5', '4–5 Q', '#d97706'],
  ['q6p', '≥6 Q', '#dc2626'],
  ['ms', 'Multi-stage', '#0f766e'],
];
const EXTRA_TABS = [
  ['events', 'Damage / events'],
  ['pre2017', 'Pre-2017'],
  ['undated', 'Undated'],
  ['all', 'All systems'],
  ['flagged', 'My notes'],
];

let notesMap = {};
try { notesMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let activeBkt = 'q6p', country = '', sizeBand = '', query = '', sortBy = 'bq_desc', colsCls = 'c1', page = 0;
let modalId = null;
const mapZoomOff = {};
let showSat = true;

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(notesMap)); }
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, ch => (
    ch === '&' ? '&amp;' : ch === '<' ? '&lt;' : ch === '>' ? '&gt;' : ch === '"' ? '&quot;' : '&#39;'
  ));
}
function fmtQ(p) {
  if (!p) return '—';
  return p.length === 6 && p[4] === 'Q' ? `${p.slice(0, 4)} ${p.slice(4)}` : p;
}
function copernicusUrl(r, period) {
  if (!period || period.length < 6) return '#';
  const y = +period.slice(0, 4), q = +period.slice(5);
  const m0 = (q - 1) * 3 + 1, m1 = q * 3;
  const lastDay = new Date(y, m1, 0).getDate();
  const pad = n => String(n).padStart(2, '0');
  const fromTime = `${y}-${pad(m0)}-01T00:00:00.000Z`;
  const toTime = `${y}-${pad(m1)}-${pad(lastDay)}T23:59:59.999Z`;
  const zoom = r.a >= 50 ? 14 : r.a >= 5 ? 15 : 16;
  return `https://browser.dataspace.copernicus.eu/?zoom=${zoom}&lat=${r.lat}&lng=${r.lon}&themeId=DEFAULT-THEME&datasetId=S2_L2A_CDAS&fromTime=${encodeURIComponent(fromTime)}&toTime=${encodeURIComponent(toTime)}&layerId=1_TRUE_COLOR&dateMode=MOSAIC&cloudCoverage=15&mosaickingOrder=leastCC`;
}
function googleSatUrl(r) {
  const z = r.a >= 20 ? 15 : r.a >= 2 ? 16 : 17;
  return `https://www.google.com/maps/@${r.lat},${r.lon},${z}z/data=!3m1!1e3`;
}

function sizeMatch(r, band) {
  if (!band) return true;
  if (band === 'u') return r.a >= 10;
  if (band === 'm') return r.a >= 2 && r.a < 10;
  if (band === 's') return r.a >= 0.5 && r.a < 2;
  if (band === 't') return r.a < 0.5;
  return true;
}

function baseRecords() {
  const q = query.trim().toLowerCase();
  return RECORDS.filter(r => {
    if (country && (r.cn || 'Unknown') !== country) return false;
    if (!sizeMatch(r, sizeBand)) return false;
    if (q && !(r.name.toLowerCase().includes(q) || r.cn.toLowerCase().includes(q) || r.id.toLowerCase().includes(q))) return false;
    return true;
  });
}

function filteredRecords() {
  let arr = baseRecords().filter(r => {
    if (activeBkt === 'all') return true;
    if (activeBkt === 'events') return !!r.evType;
    if (activeBkt === 'flagged') {
      const st = notesMap[r.id];
      return st && (st.tag === 'ms_cand' || st.tag === 'wrong_dates' || st.note);
    }
    return r.bkt === activeBkt;
  });
  if (sortBy === 'bq_desc') arr.sort((a, b) => (b.evType ? 1 : 0) * (activeBkt === 'events' ? 0 : 0) || b.bq - a.bq || b.dc - a.dc);
  else if (sortBy === 'dc_desc') arr.sort((a, b) => b.dc - a.dc || b.a - a.a);
  else if (sortBy === 'area_asc') arr.sort((a, b) => a.a - b.a || b.bq - a.bq);
  else if (sortBy === 'newest') arr.sort((a, b) => b.iBh - a.iBh || b.dc - a.dc);
  else if (sortBy === 'oldest') arr.sort((a, b) => (a.iBh < 0 ? 999 : a.iBh) - (b.iBh < 0 ? 999 : b.iBh) || b.dc - a.dc);
  if (activeBkt === 'events' && sortBy === 'bq_desc') arr.sort((a, b) => b.evConf - a.evConf || b.dc - a.dc);
  return arr;
}

function initCountries() {
  const counts = {};
  for (const r of RECORDS) counts[r.cn || 'Unknown'] = (counts[r.cn || 'Unknown'] || 0) + 1;
  const list = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  document.getElementById('countrySel').innerHTML =
    `<option value="">All countries (${RECORDS.length})</option>` +
    list.map(([cn, n]) => `<option value="${esc(cn)}">${esc(cn)} (${n})</option>`).join('');
}

function renderDurationStrip(shownCount) {
  const base = baseRecords();
  const c = {};
  for (const [k] of BUCKETS) c[k] = 0;
  for (const [k] of EXTRA_TABS) c[k] = 0;
  for (const r of base) {
    if (r.bkt in c) c[r.bkt]++;
    if (r.evType) c.events++;
    c.all++;
    const st = notesMap[r.id];
    if (st && (st.tag === 'ms_cand' || st.tag === 'wrong_dates' || st.note)) c.flagged++;
  }
  const maxBar = Math.max(1, ...BUCKETS.map(([k]) => c[k]));
  document.getElementById('durBars').innerHTML = BUCKETS.map(([k, lbl, col]) => {
    const hPct = c[k] ? Math.max(10, Math.round(100 * c[k] / maxBar)) : 0;
    return `
      <button class="d-bar ${activeBkt === k ? 'on' : ''}" data-bkt="${k}" type="button" title="Inspect ${c[k]} systems in ${lbl}">
        <span class="d-cnt">${c[k]}</span>
        <span class="d-well"><span class="d-fill" style="height:${hPct}%;background:${col}"></span></span>
        <span class="d-lbl">${lbl}</span>
      </button>`;
  }).join('');

  document.getElementById('extraTabs').innerHTML = EXTRA_TABS.map(([k, lbl]) => {
    const cls = ['tab', k === 'events' ? 'ev' : '', activeBkt === k ? 'on' : ''].filter(Boolean).join(' ');
    return `<button class="${cls}" data-bkt="${k}" type="button">${lbl} <span class="cnt">(${c[k]})</span></button>`;
  }).join('');

  const vals = Object.values(notesMap);
  const nMs = vals.filter(x => x && x.tag === 'ms_cand').length;
  const nBad = vals.filter(x => x && x.tag === 'wrong_dates').length;
  const nOk = vals.filter(x => x && x.tag === 'ok').length;
  document.getElementById('stats').innerHTML =
    `<span><b>${shownCount}</b> shown</span>` +
    (nOk ? `<span>·</span><span><b style="color:#15803d">${nOk}</b> OK</span>` : '') +
    (nMs ? `<span>·</span><span><b style="color:#0f766e">${nMs}</b> Multi-stage?</span>` : '') +
    (nBad ? `<span>·</span><span><b style="color:#dc2626">${nBad}</b> Wrong dates</span>` : '');
}

/* Web Mercator Satellite + Polygon Locator Map */
function mercX(lon, nPx) { return ((lon + 180) / 360) * nPx; }
function mercY(lat, nPx) {
  const cl = Math.max(-85.05112878, Math.min(85.05112878, lat));
  const s = Math.sin(cl * Math.PI / 180);
  return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * nPx;
}
function ringsPath(rings, nPx, ox, oy) {
  let d = '';
  for (const ring of rings || []) {
    if (!ring.length) continue;
    for (let i = 0; i < ring.length; i++) {
      const x = (mercX(ring[i][0], nPx) - ox).toFixed(1);
      const y = (mercY(ring[i][1], nPx) - oy).toFixed(1);
      d += (i === 0 ? `M${x} ${y}` : `L${x} ${y}`);
    }
    d += 'Z';
  }
  return d;
}

function renderLocatorMap(r, W = 270, H = 196) {
  let minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
  for (const ring of r.poly || []) for (const [lo, la] of ring) {
    if (lo < minLon) minLon = lo; if (lo > maxLon) maxLon = lo;
    if (la < minLat) minLat = la; if (la > maxLat) maxLat = la;
  }
  if (minLon > maxLon) { minLon = maxLon = r.lon; minLat = maxLat = r.lat; }
  const cLon = (minLon + maxLon) / 2, cLat = (minLat + maxLat) / 2;
  const cosL = Math.max(0.15, Math.cos(cLat * Math.PI / 180));
  const spanLat = Math.max(450 / 111320, (maxLat - minLat) * 2.4);
  const spanLon = Math.max(450 / (111320 * cosL), (maxLon - minLon) * 2.4);
  let bestZ = 14;
  for (let z = 18; z >= 11; z--) {
    const nPx = 256 * (1 << z);
    const dx = mercX(cLon + spanLon / 2, nPx) - mercX(cLon - spanLon / 2, nPx);
    const dy = mercY(cLat - spanLat / 2, nPx) - mercY(cLat + spanLat / 2, nPx);
    if (dx <= W - 16 && dy <= H - 16) { bestZ = z; break; }
  }
  const z = Math.max(10, Math.min(18, bestZ + (mapZoomOff[r.id] || 0)));
  const nTiles = 1 << z, nPx = 256 * nTiles;
  const ox = mercX(cLon, nPx) - W / 2, oy = mercY(cLat, nPx) - H / 2;

  let tilesSvg = '';
  if (showSat) {
    const tx0 = Math.floor(ox / 256), tx1 = Math.floor((ox + W) / 256);
    const ty0 = Math.max(0, Math.floor(oy / 256)), ty1 = Math.min(nTiles - 1, Math.floor((oy + H) / 256));
    for (let tx = tx0; tx <= tx1; tx++) {
      const txW = ((tx % nTiles) + nTiles) % nTiles;
      for (let ty = ty0; ty <= ty1; ty++) {
        tilesSvg += `<image href="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${ty}/${txW}" x="${(tx * 256 - ox).toFixed(1)}" y="${(ty * 256 - oy).toFixed(1)}" width="256" height="256" preserveAspectRatio="none"/>`;
      }
    }
  }

  let waterSvg = '';
  const wRings = r.wk ? WATER_SETS[r.wk] : null;
  if (wRings && wRings.length) {
    const dw = ringsPath(wRings, nPx, ox, oy);
    const fillW = showSat ? 'rgba(56,189,248,0.08)' : 'rgba(56,189,248,0.22)';
    waterSvg = `<path d="${dw}" fill="${fillW}" fill-rule="evenodd" stroke="#38bdf8" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  }

  let nearbySvg = '';
  for (const nbId of r.nb || []) {
    const o = BY_ID[nbId];
    if (!o) continue;
    const dn = ringsPath(o.poly, nPx, ox, oy);
    if (!dn) continue;
    nearbySvg += `<path d="${dn}" fill="rgba(251,113,133,0.18)" fill-rule="evenodd" stroke="#fb7185" stroke-width="1.5" stroke-dasharray="3 2"><title>${esc(`Other nearby system: ${o.name} (${o.a} ha)`)}</title></path>`;
  }

  const dt = ringsPath(r.poly, nPx, ox, oy);
  const mPerPx = 156543.03392 * Math.cos(cLat * Math.PI / 180) / Math.pow(2, z);
  let barM = 100;
  for (const s of [25, 50, 100, 200, 500, 1000, 2000, 5000]) if (Math.abs(s - mPerPx * 56) < Math.abs(barM - mPerPx * 56)) barM = s;
  const barPx = Math.max(20, Math.min(92, barM / mPerPx));
  const barLbl = barM >= 1000 ? `${barM / 1000} km` : `${barM} m`;
  return `<svg viewBox="0 0 ${W} ${H}"><rect width="${W}" height="${H}" fill="${showSat ? '#1e293b' : '#0f172a'}"/>` +
    tilesSvg + waterSvg + nearbySvg +
    `<path d="${dt}" fill="none" fill-rule="evenodd" stroke="#0f172a" stroke-width="4" stroke-linejoin="round" opacity="0.85"/>` +
    `<path d="${dt}" fill="rgba(250,204,21,0.20)" fill-rule="evenodd" stroke="#facc15" stroke-width="2.1" stroke-linejoin="round"><title>${esc(`Target system: ${r.name} (${r.a} ha)`)}</title></path>` +
    `<rect x="6" y="${H - 25}" width="${(barPx + 10).toFixed(0)}" height="19" rx="4" fill="rgba(15,23,42,0.72)"/>` +
    `<line x1="10" y1="${H - 12}" x2="${(10 + barPx).toFixed(1)}" y2="${H - 12}" stroke="#fff" stroke-width="2"/>` +
    `<text x="${(10 + barPx / 2).toFixed(1)}" y="${H - 15}" text-anchor="middle" style="font:9.5px var(--mono);fill:#fff">${barLbl}</text>` +
    `<g transform="translate(${W - 18},16)"><circle r="9" fill="rgba(15,23,42,0.72)"/><text y="3.5" text-anchor="middle" style="font:700 9.5px var(--sans);fill:#fff">N</text></g>` +
    `</svg>`;
}

function renderChart(r, opts = {}) {
  const W = opts.w || 580, H = opts.h || 152;
  const L = opts.l || 36, R = opts.r || 8, T = opts.t || 10, B = opts.b || 18;
  const iw = W - L - R, ih = H - T - B, K = PERIODS.length, step = iw / K;
  const showRadar = !!(r.s1 && (r.s1u || (r.evNote && r.s1.some(v => v > 0))));
  const maxY = Math.max(r.a, ...r.f, ...(showRadar ? r.s1 : []), 0.1) * 1.1;
  const Y = v => T + ih * (1 - v / maxY);
  const y0 = T + ih;
  let g = '';

  if (r.s1mSet.size) {
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) g += `<rect x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="#e2e8f0" opacity="0.5"/>`;
    }
  }
  if (r.evType && r.evQ >= 0 && r.evQ < K) {
    const evBg = r.evType === 'rel' ? 'rgba(124,58,237,.16)' : r.evType === 'rem' ? 'rgba(225,29,72,.14)' : 'rgba(217,119,6,.18)';
    g += `<rect x="${(L + r.evQ * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="${evBg}"/>`;
  }
  [0.5, 1.0].forEach(frac => {
    const y = Y(maxY * frac);
    g += `<line x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#f1f5f9"/>`;
  });
  g += `<line x1="${L}" x2="${W - R}" y1="${Y(r.a).toFixed(1)}" y2="${Y(r.a).toFixed(1)}" stroke="#cbd5e1" stroke-dasharray="3 2"/>`;

  const bw = Math.max(2.0, step - 1.8);
  for (let j = 0; j < K; j++) {
    const x = L + j * step + 0.9;
    const vf = r.f[j], vs2 = r.s2[j];
    const barCol = (r.evType && r.evQ === j && r.evType !== 'rel') ? '#d97706' : '#0f766e';
    if (vf > vs2 + 1e-4) {
      if (vs2 > 0) {
        const y = Y(vs2);
        g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.5, y0 - y).toFixed(1)}" fill="${barCol}" opacity="0.84"/>`;
      }
      const yTop = Y(vf), yBot = Y(vs2);
      g += `<rect x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.8, yBot - yTop).toFixed(1)}" fill="#38bdf8" opacity="0.72"/>`;
    } else if (vf > 0) {
      const y = Y(vf);
      g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(0.5, y0 - y).toFixed(1)}" fill="${barCol}" opacity="0.84"/>`;
    }
  }

  if (showRadar) {
    const col = r.s1u ? '#1d6fa5' : '#60a5fa';
    const dash = r.s1u ? '' : ' stroke-dasharray="3 2"';
    const sw = r.s1u ? (opts.large ? '2' : '1.7') : (opts.large ? '1.6' : '1.3');
    let seg = [];
    const flush = () => {
      if (seg.length >= 2) g += `<polyline fill="none" stroke="${col}" stroke-width="${sw}"${dash} points="${seg.map(([px, py]) => `${px.toFixed(1)},${py.toFixed(1)}`).join(' ')}"/>`;
      else if (seg.length === 1) g += `<circle cx="${seg[0][0].toFixed(1)}" cy="${seg[0][1].toFixed(1)}" r="2" fill="${col}"/>`;
      seg = [];
    };
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) flush();
      else seg.push([L + (j + 0.5) * step, Y(r.s1[j])]);
    }
    flush();
  }

  const sameQ = r.iBs >= 0 && r.iBs === r.iBh;
  const off = sameQ ? 1.3 : 0;
  if (r.iBs >= 0) {
    const xs = L + (r.iBs + 0.5) * step - off;
    g += `<line x1="${xs.toFixed(1)}" x2="${xs.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#16a34a" stroke-width="${opts.large ? 2.2 : 1.8}" stroke-dasharray="3 2"/>`;
  }
  if (r.iBh >= 0) {
    const xe = L + (r.iBh + 0.5) * step + off;
    g += `<line x1="${xe.toFixed(1)}" x2="${xe.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#d97706" stroke-width="${opts.large ? 2.2 : 1.8}" stroke-dasharray="3 2"/>`;
  }
  if (r.evType && r.evQ >= 0 && r.evQ < K) {
    const xv = L + (r.evQ + 0.5) * step;
    const evCol = r.evType === 'rel' ? '#7c3aed' : r.evType === 'rem' ? '#e11d48' : '#b45309';
    const dSz = opts.large ? 4.2 : 3.4;
    g += `<line x1="${xv.toFixed(1)}" x2="${xv.toFixed(1)}" y1="${T}" y2="${y0}" stroke="${evCol}" stroke-width="${opts.large ? 2.2 : 1.9}"/>`;
    g += `<polygon points="${(xv - dSz).toFixed(1)},${T} ${(xv + dSz).toFixed(1)},${T} ${xv.toFixed(1)},${(T + dSz * 1.4).toFixed(1)}" fill="${evCol}"/>`;
  }

  for (let j = 0; j < K; j++) {
    const vf = r.f[j], obs = r.obs ? r.obs[j] : 100;
    const s1Txt = !showRadar ? '' : r.s1mSet.has(j) ? ' · Radar: no pass' : ` · Radar: ${r.s1[j].toFixed(2)} ha`;
    const tip = `${fmtQ(PERIODS[j])} · Optical: ${vf.toFixed(2)} ha${s1Txt} · Clear sky: ${obs}% — click for Sentinel-2`;
    g += `<rect class="q-hit" data-id="${esc(r.id)}" data-q="${j}" x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}"><title>${esc(tip)}</title></rect>`;
  }

  const fsz = opts.large ? '10.5px' : '9px';
  g += `<text x="${L - 4}" y="${T + 8}" text-anchor="end" style="font:${fsz} var(--mono);fill:#64748b">${maxY.toFixed(maxY >= 10 ? 0 : 1)}</text>`;
  g += `<text x="${L - 4}" y="${y0}" text-anchor="end" style="font:${fsz} var(--mono);fill:#64748b">0</text>`;
  const yrs = opts.large || colsCls === 'c1' ? [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026] : [2017, 2019, 2021, 2023, 2025];
  yrs.forEach(yr => {
    const j = (yr - 2017) * 4;
    g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 4}" text-anchor="middle" style="font:${fsz} var(--mono);fill:#64748b">${yr}</text>`;
  });
  g += `<line x1="${L}" x2="${W - R}" y1="${y0}" y2="${y0}" stroke="#cbd5e1"/>`;
  return `<svg viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function s2ButtonsHtml(r) {
  const btns = [], seen = new Set();
  const add = (p, lbl, cls) => {
    if (!p || seen.has(p)) return; seen.add(p);
    btns.push(`<a class="s2-btn ${cls}" href="${copernicusUrl(r, p)}" target="copernicus_s2">${esc(lbl)} (${fmtQ(p)}) ↗</a>`);
  };
  if (r.iBs >= 0 && r.iBh >= 0) {
    if (r.iBs > 0) add(PERIODS[r.iBs - 1], 'Before', '');
    add(r.bs, 'Start', 'start');
    add(r.bh, 'End', 'end');
    if (r.evQ >= 0 && r.evQ < PERIODS.length) add(PERIODS[r.evQ], r.evType === 'rel' ? 'Reloc.' : 'Event', '');
    if (r.bh !== '2026Q4' && btns.length < 4) add('2026Q4', 'Latest', '');
  } else {
    [['2018Q3', '2018'], ['2020Q3', '2020'], ['2022Q3', '2022'], ['2024Q3', '2024'], ['2026Q4', '2026']].forEach(([p, yr]) => add(p, yr, ''));
  }
  return btns.join('');
}

function durPillHtml(r) {
  if (!r.bh) return '<span class="dur-pill">Undated</span>';
  if (r.bh === '2017Q1') return '<span class="dur-pill">Pre-2017</span>';
  if (r.ms) return `<span class="dur-pill ms">Multi-stage (${r.bq} Q)</span>`;
  if (r.bq >= 6) return `<span class="dur-pill long">${r.bq} Q (${fmtQ(r.bs)} → ${fmtQ(r.bh)})</span>`;
  if (r.bq >= 4) return `<span class="dur-pill mid">${r.bq} Q (${fmtQ(r.bs)} → ${fmtQ(r.bh)})</span>`;
  if (r.bq === 0) return `<span class="dur-pill">0 Q (${fmtQ(r.bh)})</span>`;
  return `<span class="dur-pill">${r.bq} Q (${fmtQ(r.bs)} → ${fmtQ(r.bh)})</span>`;
}

function eventPillHtml(r) {
  if (!r.evType) return '';
  const cls = r.evType === 'rem' ? 'rem' : r.evType === 'rel' ? 'rel' : '';
  const qTxt = (r.evQ >= 0 && r.evQ < PERIODS.length) ? ` (${fmtQ(PERIODS[r.evQ])})` : '';
  return `<span class="ev-pill ${cls}">${esc(r.evTag)}${esc(qTxt)}</span>`;
}

function render() {
  const list = filteredRecords();
  renderDurationStrip(list.length);
  const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  if (page >= totalPages) page = totalPages - 1;
  const slice = list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const grid = document.getElementById('grid');
  grid.className = 'grid ' + (colsCls === 'c2' ? 'c2' : '');

  grid.innerHTML = slice.map(r => {
    const st = notesMap[r.id] || {};
    const tag = st.tag || '';
    const cardCls = tag === 'ok' ? 'ok' : tag === 'ms_cand' ? 'msflag' : tag === 'wrong_dates' ? 'bad' : '';
    const showNote = tag === 'ms_cand' || tag === 'wrong_dates' || !!st.note;
    return `
      <article class="card ${cardCls}" data-card="${esc(r.id)}">
        <div class="c-head">
          <div style="min-width:0;flex:1">
            <div class="c-title" title="${esc(r.name)}">${esc(r.name)}</div>
            <div class="c-sub">
              <span>${esc(r.cn)}</span>
              <span>·</span><span>${r.a} ha</span>
              <span>·</span><span>${r.dc} MWp</span>
              ${durPillHtml(r)}
              ${eventPillHtml(r)}
              ${r.nb.length ? `<span class="nb-pill">${r.nb.length} nearby FPV</span>` : ''}
              ${r.sd ? `<span>· OSM: ${esc(r.sd)}</span>` : ''}
            </div>
          </div>
          <div class="c-actions">
            <button class="btn btn-2xs btn-flag ${tag === 'ok' ? 'on-ok' : ''}" data-tag="ok" data-id="${esc(r.id)}" type="button">OK</button>
            <button class="btn btn-2xs btn-flag ${tag === 'ms_cand' ? 'on-ms' : ''}" data-tag="ms_cand" data-id="${esc(r.id)}" type="button">Multi-stage?</button>
            <button class="btn btn-2xs btn-flag ${tag === 'wrong_dates' ? 'on-bad' : ''}" data-tag="wrong_dates" data-id="${esc(r.id)}" type="button">Wrong dates</button>
            <button class="btn btn-xs" data-expand="${esc(r.id)}" type="button" title="Expand map & all 40 quarters">⤢</button>
          </div>
        </div>
        <div class="card-body">
          <div class="map-col">
            <div class="map-box" data-map="${esc(r.id)}">
              <div class="map-ctrl">
                <button type="button" data-zoom="1" data-id="${esc(r.id)}" title="Zoom in">+</button>
                <button type="button" data-zoom="-1" data-id="${esc(r.id)}" title="Zoom out">−</button>
              </div>
              <div class="map-svg">${renderLocatorMap(r)}</div>
            </div>
            <div class="map-links">
              <a href="${googleSatUrl(r)}" target="_blank" rel="noopener">Google Sat ↗</a>
              ${r.osm ? `<a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
              <button data-coords="${esc(r.id)}" type="button">${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}</button>
            </div>
          </div>
          <div class="ts-col">
            ${r.evNote ? `<div class="ev-note ${r.evType}"><b>${esc(r.evTag)}:</b> ${esc(r.evNote)}</div>` : ''}
            <div class="svg-box">${renderChart(r)}</div>
            <div class="note-row ${showNote ? '' : 'hidden'}">
              <input class="f-note" data-id="${esc(r.id)}" type="text" placeholder="Optional note (e.g. phase 2 expansion, missed start/end)…" value="${esc(st.note || '')}">
            </div>
            <div class="s2-bar">
              ${s2ButtonsHtml(r)}
              <div class="s2-meta">
                <button class="sid-copy" data-copy="${esc(r.id)}" type="button" title="Copy ID">${esc(r.id)}</button>
              </div>
            </div>
          </div>
        </div>
      </article>`;
  }).join('') || '<div style="padding:24px;color:#64748b">No systems in this bucket match the current filters.</div>';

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

function toggleTag(id, tagVal) {
  const cur = notesMap[id] || { tag: '', note: '' };
  const nextTag = cur.tag === tagVal ? '' : tagVal;
  if (!nextTag && !cur.note) delete notesMap[id];
  else notesMap[id] = { tag: nextTag, note: cur.note || '' };
  save();
  const card = document.querySelector(`#grid .card[data-card="${CSS.escape(id)}"]`);
  if (card) {
    card.classList.toggle('ok', nextTag === 'ok');
    card.classList.toggle('msflag', nextTag === 'ms_cand');
    card.classList.toggle('bad', nextTag === 'wrong_dates');
    card.querySelectorAll('button[data-tag]').forEach(b => {
      const t = b.dataset.tag;
      b.classList.toggle('on-ok', t === 'ok' && nextTag === 'ok');
      b.classList.toggle('on-ms', t === 'ms_cand' && nextTag === 'ms_cand');
      b.classList.toggle('on-bad', t === 'wrong_dates' && nextTag === 'wrong_dates');
    });
    const nr = card.querySelector('.note-row');
    if (nr) nr.classList.toggle('hidden', !(nextTag === 'ms_cand' || nextTag === 'wrong_dates' || cur.note));
  }
  renderDurationStrip(filteredRecords().length);
  if (modalId === id) renderModal();
}

function quarterMatrixHtml(r) {
  const years = []; for (let y = 2017; y <= 2026; y++) years.push(y);
  return `<div class="yr-grid">${years.map(y => `
    <div class="yr-box"><div class="y">${y}</div><div class="yr-qs">
      ${[1, 2, 3, 4].map(q => {
        const p = `${y}Q${q}`;
        const isBs = r.bs === p, isBh = r.bh === p;
        const cls = isBs && isBh ? 'is-both' : isBs ? 'is-bs' : isBh ? 'is-bh' : '';
        return `<a class="q-link ${cls}" href="${copernicusUrl(r, p)}" target="copernicus_s2">Q${q}</a>`;
      }).join('')}
    </div></div>`).join('')}</div>`;
}

function renderModal() {
  const backdrop = document.getElementById('modalBackdrop');
  if (!modalId || !BY_ID[modalId]) { backdrop.classList.remove('open'); return; }
  const r = BY_ID[modalId];
  const list = filteredRecords();
  const pos = list.findIndex(x => x.id === modalId);
  const st = notesMap[r.id] || {};
  const tag = st.tag || '';

  backdrop.classList.add('open');
  document.getElementById('modal').innerHTML = `
    <div class="m-head">
      <div style="min-width:0;flex:1">
        <h2 id="modalTitle">${esc(r.name)}</h2>
        <div class="c-sub">
          <span>${esc(r.cn)} (${esc(r.rg)})</span>
          <span>·</span><span>${r.a} ha</span>
          <span>·</span><span>${r.dc} MWp</span>
          ${durPillHtml(r)}
          ${eventPillHtml(r)}
          ${r.nb.length ? `<span class="nb-pill">${r.nb.length} nearby FPV within 2.5 km</span>` : ''}
          ${r.sd ? `<span>· OSM: ${esc(r.sd)}</span>` : ''}
          ${r.osm ? `<span>·</span><a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
          <span>· ${esc(r.id)}</span>
        </div>
      </div>
      <div class="c-actions">
        <button class="btn btn-xs" id="mPrev" type="button" ${pos <= 0 ? 'disabled' : ''}>← Prev</button>
        <button class="btn btn-xs" id="mNext" type="button" ${pos < 0 || pos >= list.length - 1 ? 'disabled' : ''}>Next →</button>
        <button class="btn btn-xs btn-flag ${tag === 'ok' ? 'on-ok' : ''}" data-tag="ok" data-id="${esc(r.id)}" type="button">OK</button>
        <button class="btn btn-xs btn-flag ${tag === 'ms_cand' ? 'on-ms' : ''}" data-tag="ms_cand" data-id="${esc(r.id)}" type="button">Multi-stage?</button>
        <button class="btn btn-xs btn-flag ${tag === 'wrong_dates' ? 'on-bad' : ''}" data-tag="wrong_dates" data-id="${esc(r.id)}" type="button">Wrong dates</button>
        <button class="btn btn-xs" id="mClose" type="button">Close</button>
      </div>
    </div>
    <div class="m-body">
      ${r.evNote ? `<div class="ev-note ${r.evType}"><b>${esc(r.evTag)}:</b> ${esc(r.evNote)}</div>` : ''}
      <div class="m-split">
        <div class="map-col">
          <div class="map-box" data-map="${esc(r.id)}">
            <div class="map-ctrl">
              <button type="button" data-zoom="1" data-id="${esc(r.id)}" title="Zoom in">+</button>
              <button type="button" data-zoom="-1" data-id="${esc(r.id)}" title="Zoom out">−</button>
            </div>
            <div class="map-svg">${renderLocatorMap(r, 380, 280)}</div>
          </div>
          <div class="map-links">
            <a href="${googleSatUrl(r)}" target="_blank" rel="noopener">Google Sat ↗</a>
            ${r.osm ? `<a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
            <button data-coords="${esc(r.id)}" type="button">${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}</button>
          </div>
        </div>
        <div style="display:flex;flex-direction:column;gap:8px;min-width:0">
          <div class="svg-box" id="mChartWrap">${renderChart(r, { w: 740, h: 225, l: 38, r: 10, t: 12, b: 22, large: true })}</div>
          <div class="m-readout" id="mReadout">Hover any quarter on the chart for exact optical &amp; radar measurements; click to open Copernicus Sentinel-2.</div>
          <div class="note-row"><input class="f-note" data-id="${esc(r.id)}" type="text" placeholder="Optional note…" value="${esc(st.note || '')}"></div>
          <div class="s2-bar">${s2ButtonsHtml(r)}</div>
        </div>
      </div>
      <div>
        <div style="font-size:12px;font-weight:700;margin-bottom:5px;color:var(--muted)">All 40 quarters in Copernicus Browser (reused tab · green = start, amber = end)</div>
        ${quarterMatrixHtml(r)}
      </div>
    </div>`;

  document.getElementById('mClose').addEventListener('click', () => { modalId = null; renderModal(); });
  document.getElementById('mPrev').addEventListener('click', () => stepModal(-1));
  document.getElementById('mNext').addEventListener('click', () => stepModal(1));

  const cw = document.getElementById('mChartWrap'), ro = document.getElementById('mReadout');
  cw.addEventListener('mousemove', e => {
    const hit = e.target.closest('.q-hit'); if (!hit) return;
    const j = +hit.dataset.q, vf = r.f[j], vs2 = r.s2[j], vs1 = r.s1 ? r.s1[j] : null, obs = r.obs ? r.obs[j] : 100;
    const pct = v => r.a > 0 ? ` (${Math.round(100 * v / r.a)}%)` : '';
    const s1Txt = vs1 === null ? 'n/a' : r.s1mSet.has(j) ? 'no pass' : `${vs1.toFixed(2)} ha${pct(vs1)}${r.s1u ? '' : ' (small site)'}`;
    const optNote = vf > vs2 + 1e-4 ? ` (radar-filled; raw optical ${vs2.toFixed(2)} ha)` : '';
    ro.innerHTML = `<span><b>${fmtQ(PERIODS[j])}</b></span><span>Optical: <b>${vf.toFixed(2)} ha</b>${pct(vf)}${esc(optNote)}</span><span>Radar: <b>${s1Txt}</b></span><span>Clear sky: <b>${obs}%</b></span>`;
  });
  cw.addEventListener('click', e => {
    const hit = e.target.closest('.q-hit');
    if (hit) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), 'copernicus_s2');
  });
}

function stepModal(delta) {
  const list = filteredRecords();
  const pos = list.findIndex(x => x.id === modalId);
  if (pos >= 0 && list[pos + delta]) { modalId = list[pos + delta].id; renderModal(); }
}

function nudgeZoom(id, delta) {
  const r = BY_ID[id]; if (!r) return;
  mapZoomOff[id] = Math.max(-3, Math.min(3, (mapZoomOff[id] || 0) + delta));
  const cSvg = document.querySelector(`#grid .map-box[data-map="${CSS.escape(id)}"] .map-svg`);
  if (cSvg) cSvg.innerHTML = renderLocatorMap(r);
  if (modalId === id) {
    const mSvg = document.querySelector('#modal .map-svg');
    if (mSvg) mSvg.innerHTML = renderLocatorMap(r, 380, 280);
  }
}

document.getElementById('durBars').addEventListener('click', e => {
  const b = e.target.closest('button[data-bkt]'); if (!b) return;
  activeBkt = b.dataset.bkt; page = 0; render();
});
document.getElementById('extraTabs').addEventListener('click', e => {
  const b = e.target.closest('button[data-bkt]'); if (!b) return;
  activeBkt = b.dataset.bkt; page = 0; render();
});
document.getElementById('grid').addEventListener('click', e => {
  const zBtn = e.target.closest('button[data-zoom]');
  if (zBtn) { nudgeZoom(zBtn.dataset.id, +zBtn.dataset.zoom); return; }
  const tBtn = e.target.closest('button[data-tag]');
  if (tBtn) { toggleTag(tBtn.dataset.id, tBtn.dataset.tag); return; }
  const ex = e.target.closest('button[data-expand]');
  if (ex) { modalId = ex.dataset.expand; renderModal(); return; }
  const cp = e.target.closest('button[data-copy]');
  if (cp) {
    const id = cp.dataset.copy;
    navigator.clipboard?.writeText(id).catch(() => {});
    cp.textContent = 'Copied!'; setTimeout(() => { cp.textContent = id; }, 900);
    return;
  }
  const cpb = e.target.closest('button[data-coords]');
  if (cpb) {
    const r = BY_ID[cpb.dataset.coords];
    if (r) {
      navigator.clipboard?.writeText(`${r.lat.toFixed(5)}, ${r.lon.toFixed(5)}`).catch(() => {});
      cpb.textContent = 'Copied!'; setTimeout(() => { cpb.textContent = `${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`; }, 900);
    }
    return;
  }
  const hit = e.target.closest('.q-hit');
  if (hit) {
    const r = BY_ID[hit.dataset.id];
    if (r) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), 'copernicus_s2');
  }
});
document.getElementById('modal').addEventListener('click', e => {
  const tBtn = e.target.closest('button[data-tag]');
  if (tBtn) { toggleTag(tBtn.dataset.id, tBtn.dataset.tag); return; }
  const zBtn = e.target.closest('button[data-zoom]');
  if (zBtn) { nudgeZoom(zBtn.dataset.id, +zBtn.dataset.zoom); return; }
  const cpb = e.target.closest('button[data-coords]');
  if (cpb) {
    const r = BY_ID[cpb.dataset.coords];
    if (r) {
      navigator.clipboard?.writeText(`${r.lat.toFixed(5)}, ${r.lon.toFixed(5)}`).catch(() => {});
      cpb.textContent = 'Copied!'; setTimeout(() => { cpb.textContent = `${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`; }, 900);
    }
  }
});
document.getElementById('grid').addEventListener('input', e => {
  if (!e.target.classList.contains('f-note')) return;
  const id = e.target.dataset.id;
  const cur = notesMap[id] || { tag: '', note: '' };
  cur.note = e.target.value;
  if (!cur.tag && !cur.note) delete notesMap[id];
  else notesMap[id] = cur;
  save();
  renderDurationStrip(filteredRecords().length);
});
document.getElementById('modal').addEventListener('input', e => {
  if (!e.target.classList.contains('f-note')) return;
  const id = e.target.dataset.id;
  const cur = notesMap[id] || { tag: '', note: '' };
  cur.note = e.target.value;
  if (!cur.tag && !cur.note) delete notesMap[id];
  else notesMap[id] = cur;
  save();
  const cardInput = document.querySelector(`#grid .f-note[data-id="${CSS.escape(id)}"]`);
  if (cardInput) cardInput.value = e.target.value;
  renderDurationStrip(filteredRecords().length);
});
document.getElementById('modalBackdrop').addEventListener('click', e => { if (e.target.id === 'modalBackdrop') { modalId = null; renderModal(); } });
document.addEventListener('keydown', e => {
  if (!modalId) return;
  const tag = document.activeElement?.tagName;
  if (e.key === 'Escape') { modalId = null; renderModal(); return; }
  if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
  if (e.key === 'ArrowLeft') { e.preventDefault(); stepModal(-1); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); stepModal(1); }
});

document.getElementById('countrySel').addEventListener('change', e => { country = e.target.value; page = 0; render(); });
document.getElementById('sizeSel').addEventListener('change', e => { sizeBand = e.target.value; page = 0; render(); });
document.getElementById('sortBy').addEventListener('change', e => { sortBy = e.target.value; page = 0; render(); });
document.getElementById('colsSel').addEventListener('change', e => { colsCls = e.target.value; render(); });
document.getElementById('chkSat').addEventListener('change', e => { showSat = e.target.checked; render(); });
document.getElementById('search').addEventListener('input', e => { query = e.target.value; page = 0; render(); });

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = ['site_id', 'name', 'country', 'area_ha', 'dc_mwp', 'bucket', 'build_start', 'build_end', 'build_quarters', 'multistage', 'event_type', 'event_tag', 'tag', 'note'];
  const escCsv = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const r of RECORDS) {
    const st = notesMap[r.id];
    if (!st || (!st.tag && !st.note)) continue;
    rows.push([r.id, r.name, r.cn, r.a, r.dc, r.bkt, r.bs, r.bh, r.bq >= 0 ? r.bq : '', r.ms, r.evType, r.evTag, st.tag || '', st.note || ''].map(escCsv).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_duration_notes_v13.csv';
  a.click();
});

initCountries();
render();
</script>
</body>
</html>
"""


def main():
    periods, records, water_sets = build_data()
    html = (
        HTML_TEMPLATE
        .replace("__PERIODS__", json.dumps(periods))
        .replace("__WATER_SETS__", json.dumps(water_sets, ensure_ascii=False, separators=(",", ":")))
        .replace("__RECORDS__", json.dumps(records, ensure_ascii=False, separators=(",", ":")))
    )
    OUT_HTML.write_text(html, encoding="utf-8")
    from collections import Counter
    bkts = Counter(r["bkt"] for r in records)
    print(f"Wrote {OUT_HTML} ({OUT_HTML.stat().st_size / 1e6:.2f} MB; total={len(records)}; water_sets={len(water_sets)}; buckets={dict(bkts)})")


if __name__ == "__main__":
    main()
