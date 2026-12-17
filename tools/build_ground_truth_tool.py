#!/usr/bin/env python3
"""
Build a standalone HTML ground-truth labeling workbench (fpv_ground_truth_v13.html)
for Floating PV Atlas v13 with:
  - Priority queue (120 systems = 60 stratified validation + 60 high-impact hard cases)
    plus the 25 previously labeled systems in a separate Prior tab.
  - Interactive Satellite + Polygon Locator Map per system showing the exact yellow
    target polygon, dashed blue host water body, and dashed coral nearby FPV systems
    within 2.5 km so neighboring arrays are never confused.
  - Blind-by-default Sentinel-2 optical + Sentinel-1 radar time-series charts,
    Start/End range sliders, quick presets (1-Q build, Pre-2017, Ongoing, Unreadable),
    Copernicus Browser Sentinel-2 verification links, and CSV import/export.

Writes:
  ../fpv_ground_truth_v13.html
"""
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
V3_DIR = WORKSPACE / "fpv_timing_out_v3"
OUT_HTML = WORKSPACE / "fpv_ground_truth_v13.html"

SEED = 20261214
VAL_QUOTAS = {
    "utility_10ha+": 20,
    "medium_2_10ha": 15,
    "small_0.5_2ha": 15,
    "tiny_<0.5ha": 10,
}

PRIOR_REVIEWS = {
    "way_1316867960": {"status": "prior", "gt_start": "undated", "gt_end": "undated", "note": ""},
    "way_1494544658": {"status": "prior", "gt_start": "2020Q4", "gt_end": "2025Q3", "note": "Started halfway through 2020 Q4 (adjust if needed)"},
    "relation_20671654": {"status": "prior", "gt_start": "2024Q1", "gt_end": "2026Q3", "note": ""},
    "relation_20585097": {"status": "prior", "gt_start": "2018Q4", "gt_end": "2022Q2", "note": ""},
    "way_1530011279": {"status": "prior", "gt_start": "2024Q1", "gt_end": "2024Q1", "note": ""},
    "way_1530769837": {"status": "prior", "gt_start": "2022Q3", "gt_end": "2022Q4", "note": ""},
    "way_1165109737": {"status": "prior", "gt_start": "2019Q2", "gt_end": "2021Q3", "note": "Started 2019 Q2, finished 2021 Q3 per radar"},
    "way_1280542465": {"status": "prior", "gt_start": "2023Q3", "gt_end": "2025Q2", "note": "Started 2023 Q3, ended 2025 Q2"},
    "relation_20592239": {"status": "prior", "gt_start": "2023Q4", "gt_end": "2024Q1", "note": "Completed 2024 Q1 per radar"},
    "way_1283915448": {"status": "prior", "gt_start": "2019Q4", "gt_end": "2019Q4", "note": "Finished quickly in 2019 Q4"},
    "relation_20672280": {"status": "prior", "gt_start": "2018Q1", "gt_end": "2019Q3", "note": "Installed on dry land; optical is better"},
    "way_1494938770": {"status": "prior", "gt_start": "2018Q2", "gt_end": "2018Q2", "note": "Constructed 2018 Q2 before optical saw it"},
    "way_1521015004": {"status": "prior", "gt_start": "2024Q2", "gt_end": "2024Q3", "note": "Started 2024 Q2, finished 2024 Q3"},
    "way_1508904242": {"status": "prior", "gt_start": "2018Q3", "gt_end": "2018Q3", "note": ""},
    "relation_20655491": {"status": "prior", "gt_start": "2025Q2", "gt_end": "2025Q2", "note": "Completely correct"},
    "way_1523529326": {"status": "prior", "gt_start": "2022Q3", "gt_end": "2022Q3", "note": ""},
    "way_1494588674": {"status": "prior", "gt_start": "2018Q1", "gt_end": "2018Q1", "note": ""},
    "way_1355184739": {"status": "prior", "gt_start": "2017Q1", "gt_end": "2019Q4", "note": ""},
    "way_1422284370": {"status": "prior", "gt_start": "2018Q1", "gt_end": "2018Q1", "note": ""},
    "way_1509702563": {"status": "prior", "gt_start": "2017Q1", "gt_end": "2017Q1", "note": ""},
    "relation_20589033": {"status": "prior", "gt_start": "2022Q1", "gt_end": "2022Q2", "note": ""},
    "relation_22181987": {"status": "prior", "gt_start": "2017Q4", "gt_end": "2020Q4", "note": ""},
    "way_1091164593": {"status": "prior", "gt_start": "2018Q1", "gt_end": "2018Q2", "note": ""},
    "way_1512084710": {"status": "prior", "gt_start": "2022Q4", "gt_end": "2022Q4", "note": ""},
    "way_825957090": {"status": "prior", "gt_start": "2020Q2", "gt_end": "2020Q2", "note": ""},
}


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


def size_stratum(a):
    if a >= 10.0:
        return "utility_10ha+"
    if a >= 2.0:
        return "medium_2_10ha"
    if a >= 0.5:
        return "small_0.5_2ha"
    return "tiny_<0.5ha"


def reg_bucket(rg):
    return rg if rg in ("Asia", "Europe", "Middle East") else "Other"


def extract_rings(geom, max_pts=None):
    """Convert compact FPV/water geometry to closed [lon, lat] rings rounded to 5 dp."""
    polys = [geom["c"]] if geom["t"] == "P" else geom["c"]
    rings_out = []
    for poly in polys:
        for ring in poly:
            pts = ring
            if max_pts and len(pts) > max_pts:
                step = (len(pts) - 1) / float(max_pts - 1)
                sampled = [pts[int(round(i * step))] for i in range(max_pts - 1)]
                sampled.append(pts[0])
                pts = sampled
            cleaned = [[round(pt[0], 5), round(pt[1], 5)] for pt in pts]
            if len(cleaned) >= 3:
                rings_out.append(cleaned)
    return rings_out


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


def classify_regime(s, rec, p_idx, K, s1_miss):
    """Determine primary diagnostic regime label for a system."""
    a = s["a"]
    s1 = [v / 1e4 for v in rec["s1"]] if rec.get("s1") else None
    obs = rec.get("obs") or [100] * K
    s1u = bool(rec.get("u"))
    bs, bh, bq = s.get("bs"), s.get("bh"), s.get("bq")
    i_bs = p_idx.get(bs, -1)
    i_bh = p_idx.get(bh, -1)
    miss_set = set(s1_miss)

    flags = set()
    if s.get("ms") or (bq is not None and bq >= 4):
        flags.add("multistage_or_long")
    if s1u and s1 and i_bs >= 4 and a > 0:
        pre_vals = [s1[j] for j in range(i_bs) if j not in miss_set]
        if pre_vals:
            pre_vals.sort()
            if pre_vals[len(pre_vals) // 2] > 0.35 * a:
                flags.add("high_pre_s1")
    if sum(1 for v in obs if v < 50) >= 8:
        flags.add("cloudy_region")
    if s1u and s1 and a > 0 and K >= 4:
        s1_top = sorted(s1)[-4]
        if s1_top >= 0.50 * a and sorted(s1[:4])[2] < 0.20 * s1_top:
            s1_on = next((j for j in range(K - 1) if s1[j] >= 0.30 * s1_top and s1[j + 1] >= 0.30 * s1_top), -1)
            s1_done = next((j for j in range(K) if s1[j] >= 0.85 * s1_top), -1)
            g_on = abs(i_bs - s1_on) if (i_bs >= 0 and s1_on >= 0) else 0
            g_done = abs(i_bh - s1_done) if (i_bh >= 0 and s1_done >= 0) else 0
            if g_on >= 2 or g_done >= 3:
                flags.add("s1_s2_diff")

    for reg in ("multistage_or_long", "high_pre_s1", "cloudy_region", "s1_s2_diff"):
        if reg in flags:
            return reg, flags
    if not bh:
        return "undated", flags
    if bh == "2017Q1":
        return "pre_2017", flags
    return "standard", flags


def build_sample(systems, by_ts, p_idx, K, s1_gaps):
    """Build deterministic 60-val + 60-tune priority queue + 25 prior systems."""
    rng = random.Random(SEED)
    by_id = {s["id"]: s for s in systems}
    flags_by_id = {}
    regime_by_id = {}
    for s in systems:
        sid = s["id"]
        reg, fl = classify_regime(s, by_ts[sid], p_idx, K, s1_gaps.get(sid, []))
        regime_by_id[sid] = reg
        flags_by_id[sid] = fl

    # 1) Unbiased stratified validation set (60)
    pool_val = [s for s in systems if s["id"] not in PRIOR_REVIEWS]
    val_by_stratum = {}
    for st, quota in VAL_QUOTAS.items():
        sub = [s for s in pool_val if size_stratum(s["a"]) == st]
        by_rb = defaultdict(list)
        for s in sub:
            by_rb[reg_bucket(s["rg"])].append(s)
        exact = {rb: quota * len(lst) / len(sub) for rb, lst in by_rb.items()}
        alloc = {rb: int(math.floor(v)) for rb, v in exact.items()}
        rem = quota - sum(alloc.values())
        for rb in sorted(exact, key=lambda r: (-(exact[r] - alloc[r]), r))[:rem]:
            alloc[rb] += 1
        chosen = []
        for rb in sorted(by_rb):
            lst = list(by_rb[rb])
            lst.sort(key=lambda x: x["id"])
            rng.shuffle(lst)
            chosen.extend(lst[:alloc[rb]])
        rng.shuffle(chosen)
        val_by_stratum[st] = chosen

    # Order 60 validation systems into 10 balanced mini-batches of 6 (2U, 1-2M, 1-2S, 1T)
    val_ordered = []
    for r in range(10):
        batch = []
        batch.extend(val_by_stratum["utility_10ha+"][2 * r : 2 * r + 2])
        m0, m1 = (r * 15) // 10, ((r + 1) * 15) // 10
        batch.extend(val_by_stratum["medium_2_10ha"][m0:m1])
        s0, s1 = (r * 15) // 10, ((r + 1) * 15) // 10
        batch.extend(val_by_stratum["small_0.5_2ha"][s0:s1])
        batch.extend(val_by_stratum["tiny_<0.5ha"][r : r + 1])
        val_ordered.extend(batch)

    val_ids = {s["id"] for s in val_ordered}

    # 2) High-impact hard-regime tuning set (60)
    rem_pool = [s for s in systems if s["id"] not in PRIOR_REVIEWS and s["id"] not in val_ids]
    rem_pool.sort(key=lambda s: (-s.get("dc", 0), -s["a"], s["id"]))

    used_tune = set()
    tune_buckets = []
    for bucket_name, quota, pred in [
        ("multistage_or_long", 15, lambda s: "multistage_or_long" in flags_by_id[s["id"]]),
        ("high_pre_s1", 15, lambda s: "high_pre_s1" in flags_by_id[s["id"]]),
        ("cloudy_region", 12, lambda s: "cloudy_region" in flags_by_id[s["id"]]),
        ("s1_s2_diff", 12, lambda s: "s1_s2_diff" in flags_by_id[s["id"]]),
    ]:
        picked = []
        for s in rem_pool:
            if s["id"] in used_tune:
                continue
            if pred(s):
                picked.append((s, bucket_name))
                used_tune.add(s["id"])
                if len(picked) >= quota:
                    break
        tune_buckets.append(picked)

    # Round-robin across hard buckets, then top up with major_utility
    tune_ordered = []
    pos = 0
    while len(tune_ordered) < 54:
        progressed = False
        for b in tune_buckets:
            if pos < len(b):
                tune_ordered.append(b[pos])
                progressed = True
        if not progressed:
            break
        pos += 1

    for s in rem_pool:
        if len(tune_ordered) >= 60:
            break
        if s["id"] not in used_tune:
            tune_ordered.append((s, "major_utility"))
            used_tune.add(s["id"])

    # 3) Priority queue: Ranks 1..100 = 3 val + 2 tune per round of 5; Ranks 101..120 = remaining 20 tune
    queue = []
    vi, ti = 0, 0
    rank = 1
    while vi < len(val_ordered) or ti < len(tune_ordered):
        for _ in range(3):
            if vi < len(val_ordered):
                s = val_ordered[vi]
                vi += 1
                queue.append((rank, "val", size_stratum(s["a"]), regime_by_id[s["id"]], s))
                rank += 1
        for _ in range(2):
            if ti < len(tune_ordered):
                s, bucket = tune_ordered[ti]
                ti += 1
                queue.append((rank, "tune", size_stratum(s["a"]), bucket, s))
                rank += 1

    # 4) Prior 25 labeled systems
    prior_list = []
    for sid in PRIOR_REVIEWS:
        if sid in by_id:
            s = by_id[sid]
            prior_list.append((0, "prior", size_stratum(s["a"]), regime_by_id[sid], s))

    return queue + prior_list


def build_records():
    systems = load_js_var("data/systems.js", "FPV_SYSTEMS")
    ts = load_js_var("data/timeseries.js", "FPV_TS")
    geom = load_js_var("data/geometry.js", "FPV_GEOM")
    water_sets = load_js_var("data/water.js", "FPV_WATER_SETS")
    water_of = load_js_var("data/water.js", "FPV_WATER_OF")

    periods = ts["periods"]
    by_ts = ts["byId"]
    p_idx = {p: i for i, p in enumerate(periods)}
    K = len(periods)
    s1_gaps = compute_s1_gaps(periods)

    selected = build_sample(systems, by_ts, p_idx, K, s1_gaps)

    # Pre-cache rings for all 1,533 systems so nearby neighbors (<2.5 km) can be included
    records = []
    for rank, split, stratum, regime, s in selected:
        sid = s["id"]
        if sid not in geom:
            raise KeyError(f"System {sid} missing from data/geometry.js")
        if sid not in by_ts:
            raise KeyError(f"System {sid} missing from data/timeseries.js")

        rec = by_ts[sid]
        f = [r3(v) for v in rec["f"]]
        s2 = [r3(v) for v in rec.get("s2", rec["f"])]
        s1 = [r3(v) for v in rec["s1"]] if rec.get("s1") else None
        s1u = 1 if rec.get("u") else 0
        obs = rec.get("obs") or [100] * K
        s1_miss = s1_gaps.get(sid, [])

        lat, lon = s["lat"], s["lon"]
        cos_lat = max(0.15, math.cos(math.radians(lat)))
        nearby = []
        for o in systems:
            if o["id"] == sid:
                continue
            dy = (o["lat"] - lat) * 111.32
            dx = (o["lon"] - lon) * 111.32 * cos_lat
            if dx * dx + dy * dy <= 2.5 * 2.5:
                nearby.append({
                    "id": o["id"],
                    "name": o.get("name") or o["id"],
                    "a": round(o["a"], 2),
                    "rings": extract_rings(geom[o["id"]]),
                })

        w_rings = []
        if sid in water_of:
            for wobj in water_sets[water_of[sid]]:
                w_rings.extend(extract_rings(wobj["g"], max_pts=200))

        dc_mw = s.get("dc") if s.get("dc") is not None else (s.get("cap") or s.get("est") or 0)
        bs = s.get("bs") or ""
        bh = s.get("bh") or ""
        bq = s.get("bq")

        records.append({
            "rank": rank,
            "split": split,
            "stratum": stratum,
            "regime": regime,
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
            "rel": s.get("relNote") or "",
            "s1u": s1u,
            "s1m": s1_miss,
            "f": f,
            "s2": s2,
            "s1": s1,
            "obs": obs,
            "poly": extract_rings(geom[sid]),
            "water": w_rings,
            "nearby": nearby,
            "nearbyN": len(nearby),
        })

    return periods, records


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Atlas v13 · Ground-Truth Timing Workbench</title>
<style>
:root{
  --bg:#f4f6f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--green:#15803d;--violet:#7c3aed;--rose:#e11d48;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--sans);background:var(--bg);color:var(--ink)}
header{position:sticky;top:0;z-index:30;background:var(--card);border-bottom:1px solid var(--line);padding:10px 18px;display:flex;flex-direction:column;gap:8px;box-shadow:0 1px 4px rgba(15,23,42,.05)}
.h-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
header h1{margin:0;font-size:15.5px;font-weight:700;letter-spacing:-.01em}
.stats{font-size:12px;color:var(--muted);display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.stats b{color:var(--ink)}
.prog-wrap{width:140px;height:7px;background:#e2e8f0;border-radius:99px;overflow:hidden}
.prog-fill{height:100%;background:var(--violet);transition:width .2s}
.spacer{flex:1}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:5px 10px;border-radius:7px;font-size:12px;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px;line-height:1.2}
.btn:hover{background:#f1f5f9;border-color:#cbd5e1}
.btn:disabled{opacity:.45;cursor:default;pointer-events:none}
.btn-xs{padding:3px 8px;font-size:11.5px;border-radius:6px}
.btn-2xs{padding:2px 6px;font-size:10.5px;border-radius:5px}
.btn-primary{background:var(--blue);border-color:var(--blue);color:#fff}
.btn-primary:hover{background:#165a87}
.btn-2xs.on{background:#ede9fe;border-color:#a78bfa;color:#5b21b6;font-weight:700}
.ctrl{padding:5px 8px;border:1px solid var(--line);border-radius:6px;font-size:12px;background:#fff;color:var(--ink)}
.chk-lbl{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none}
.tabs{display:flex;gap:5px;flex-wrap:wrap;align-items:center}
.tab{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:4px 10px;border-radius:99px;font-size:11.5px;cursor:pointer;display:inline-flex;align-items:center;gap:5px}
.tab:hover{border-color:#cbd5e1;color:var(--ink)}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.tab .cnt{opacity:.75;font-family:var(--mono);font-size:10.5px}
.legend-bar{display:flex;gap:12px;align-items:center;font-size:11.5px;color:var(--muted);flex-wrap:wrap}
.legend-bar span{display:inline-flex;align-items:center;gap:4px}
.sw{display:inline-block;width:10px;height:8px;border-radius:2px}
.ln{display:inline-block;width:12px;height:0;border-top:2px solid}

.grid-wrap{padding:16px 18px}
.grid{display:grid;gap:14px;grid-template-columns:minmax(0,1fr);max-width:1180px;margin:0 auto}
.grid.c2{grid-template-columns:repeat(2,minmax(0,1fr));max-width:none}
@media(max-width:1120px){.grid.c2{grid-template-columns:minmax(0,1fr)}}

.card{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:13px 15px;display:flex;flex-direction:column;gap:10px;transition:border-color .12s,box-shadow .12s}
.card.labeled{border-color:#a78bfa;box-shadow:0 0 0 2px rgba(124,58,237,.10);background:#fcfaff}
.card.unreadable{border-color:#cbd5e1;background:#f8fafc}
.card.prior{border-color:#93c5fd;background:#f8fbff}

.c-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.c-title-row{display:flex;align-items:center;gap:7px;min-width:0}
.rank-pill{font-family:var(--mono);font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;background:#0f172a;color:#fff;flex-shrink:0}
.rank-pill.val{background:#1d6fa5}
.rank-pill.tune{background:#0f766e}
.rank-pill.prior{background:#64748b}
.c-title{font-size:14.5px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.c-sub{font-size:12px;color:var(--muted);display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:3px}
.badge{font-size:10.5px;padding:1px 6px;border-radius:99px;font-weight:600;background:#e2e8f0;color:#334155}
.badge.val{background:#e0f2fe;color:#075985}
.badge.tune{background:#ccfbf1;color:#115e59}
.badge.nearby{background:#ffe4e6;color:#9f1239}
.badge.ms{background:#fef3c7;color:#92400e}
.badge.rel{background:#ede9fe;color:#5b21b6}

.card-body{display:grid;grid-template-columns:290px minmax(0,1fr);gap:14px;align-items:start}
.grid.c2 .card-body{grid-template-columns:minmax(0,1fr)}
@media(max-width:780px){.card-body{grid-template-columns:minmax(0,1fr)}}

.map-col{display:flex;flex-direction:column;gap:5px}
.map-box{position:relative;border:1px solid #cbd5e1;border-radius:8px;overflow:hidden;background:#0f172a;aspect-ratio:290/210}
.map-box svg{width:100%;height:100%;display:block}
.map-ctrl{position:absolute;top:6px;left:6px;display:flex;flex-direction:column;gap:3px;z-index:2}
.map-ctrl button{width:22px;height:22px;border:1px solid rgba(15,23,42,.3);background:rgba(255,255,255,.92);color:var(--ink);border-radius:5px;font-size:13px;font-weight:700;line-height:1;cursor:pointer;padding:0;display:flex;align-items:center;justify-content:center}
.map-ctrl button:hover{background:#fff}
.map-legend{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;color:var(--muted)}
.map-legend span{display:inline-flex;align-items:center;gap:4px}
.map-links{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11px;color:var(--dim)}
.map-links a,.map-links button{color:var(--blue);text-decoration:none;font-family:var(--mono);border:0;background:none;padding:0;font-size:11px;cursor:pointer}
.map-links a:hover,.map-links button:hover{text-decoration:underline}

.ts-col{display:flex;flex-direction:column;gap:7px;min-width:0}
.tl-strip{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--muted);padding:5px 9px;background:#f8fafc;border:1px solid var(--line);border-radius:7px}
.tl-strip.labeled{background:#f5f3ff;border-color:#ddd6fe;color:#5b21b6}
.tl-strip.unreadable{background:#f1f5f9;border-color:#cbd5e1;color:#475569}
.tl-strip b{color:var(--ink)}
.atlas-ref{font-size:11.5px;color:var(--dim)}

.svg-box svg{width:100%;height:auto;display:block}
.q-hit{fill:transparent;cursor:pointer}
.q-hit:hover{fill:rgba(29,111,165,.10)}

.slider-box{display:flex;flex-direction:column;gap:4px;padding:2px 0}
.sl-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:var(--muted)}
.sl-readout{display:flex;align-items:center;gap:7px;flex-wrap:wrap;flex:1;min-width:0}
.sl-readout .my{color:#6d28d9;font-weight:700}
.sl-quick{display:flex;gap:4px;align-items:center;flex-wrap:wrap}
.sl-tracks{display:flex;flex-direction:column;gap:2px;padding:0 1.4% 0 6.1%}
.sl-tracks.modal-pad{padding:0 1.4% 0 5.3%}
.sl-tracks input[type=range]{width:100%;margin:0;height:15px;accent-color:var(--violet);cursor:pointer;display:block}
.note-row{display:flex;gap:6px;align-items:center;margin-top:2px}
.note-row.hidden{display:none}
.note-row input{flex:1;min-width:0;font-size:12px;padding:4px 8px;border:1px solid #ddd6fe;border-radius:6px;background:#fff;color:var(--ink)}

.s2-bar{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding-top:6px;border-top:1px solid #f1f5f9}
.s2-btn{font-size:11.5px;padding:3px 8px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;color:var(--blue);text-decoration:none;font-weight:600;white-space:nowrap}
.s2-btn:hover{background:#eff6ff;border-color:#93c5fd}
.s2-btn.gt{border-color:#c4b5fd;background:#f5f3ff;color:#5b21b6}
.s2-meta{margin-left:auto;font-size:11px;color:var(--dim)}

.pager{display:flex;justify-content:center;align-items:center;gap:10px;padding:14px 16px 28px;font-size:12.5px}
.rel-note{font-size:12px;color:#5b21b6;background:#f5f3ff;border:1px solid #ddd6fe;border-radius:7px;padding:6px 9px}

.modal-backdrop{position:fixed;inset:0;z-index:50;background:rgba(15,23,42,.58);display:none;align-items:center;justify-content:center;padding:14px}
.modal-backdrop.open{display:flex}
.modal{background:var(--card);border:1px solid var(--line);border-radius:12px;width:min(1180px,100%);max-height:94vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 20px 50px rgba(15,23,42,.25)}
.m-head{padding:11px 16px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.m-head h2{margin:0;font-size:16px;font-weight:700}
.m-body{padding:14px 16px;overflow-y:auto;display:flex;flex-direction:column;gap:12px}
.m-split{display:grid;grid-template-columns:400px minmax(0,1fr);gap:16px;align-items:start}
@media(max-width:900px){.m-split{grid-template-columns:minmax(0,1fr)}}
.m-body .map-box{aspect-ratio:400/320}
.m-readout{font-size:12px;color:var(--muted);background:#f8fafc;border:1px solid var(--line);border-radius:7px;padding:7px 10px;display:flex;gap:14px;flex-wrap:wrap;min-height:32px;align-items:center}
.m-readout b{color:var(--ink)}
.yr-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px}
@media(max-width:780px){.yr-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
.yr-box{border:1px solid var(--line);border-radius:8px;padding:6px 8px;background:#f8fafc;display:flex;flex-direction:column;gap:4px}
.yr-box .y{font-family:var(--mono);font-size:11.5px;font-weight:700;color:var(--ink)}
.yr-qs{display:flex;gap:3px}
.q-link{flex:1;text-align:center;font-family:var(--mono);font-size:10.5px;padding:3px 0;border-radius:5px;border:1px solid var(--line);background:#fff;color:var(--blue);text-decoration:none}
.q-link:hover{background:#eff6ff;border-color:#93c5fd;font-weight:700}
.q-link.is-gt-s{background:#ede9fe;border-color:#7c3aed;color:#5b21b6;font-weight:700}
.q-link.is-gt-e{background:#ddd6fe;border-color:#6d28d9;color:#4c1d95;font-weight:700}
.q-link.is-gt-both{background:#7c3aed;border-color:#7c3aed;color:#fff;font-weight:700}
</style>
</head>
<body>
<header>
  <div class="h-row">
    <h1>Atlas v13 · Ground-Truth Timing Workbench</h1>
    <div class="stats" id="stats"></div>
    <div class="spacer"></div>
    <input id="search" class="ctrl" type="search" placeholder="Search name, country, ID…" style="width:185px">
    <select id="countrySel" class="ctrl" aria-label="Filter by country"></select>
    <select id="colsSel" class="ctrl" aria-label="Grid layout">
      <option value="c1" selected>1 col</option>
      <option value="c2">2 cols</option>
    </select>
    <button class="btn" id="btnImport" type="button">Import CSV</button>
    <input type="file" id="fileImport" accept=".csv" hidden>
    <button class="btn btn-primary" id="btnExport" type="button">Export CSV</button>
  </div>
  <div class="h-row">
    <div class="tabs" id="filterTabs"></div>
    <div class="spacer"></div>
    <label class="chk-lbl"><input type="checkbox" id="chkHideDone">Hide done</label>
    <label class="chk-lbl" title="Toggle satellite basemap vs vector-only map"><input type="checkbox" id="chkSat" checked>Satellite</label>
    <label class="chk-lbl" title="Blind mode keeps Atlas v13 estimates hidden until toggled on"><input type="checkbox" id="chkShowAtlas">Show Atlas v13 dates</label>
    <div class="legend-bar">
      <span><i class="sw" style="background:#facc15;border:1px solid #0f172a"></i>Target polygon</span>
      <span><i class="ln" style="border-color:#fb7185;border-top-style:dashed"></i>Nearby FPV</span>
      <span><i class="sw" style="background:#0f766e"></i>Optical (S2)</span>
      <span><i class="ln" style="border-color:#1d6fa5"></i>Radar (S1)</span>
      <span><b style="color:#7c3aed;font-size:10px">◆</b>My dates</span>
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
for (const r of RECORDS) r.s1mSet = new Set(r.s1m || []);
const BY_ID = Object.fromEntries(RECORDS.map(r => [r.id, r]));
const STORAGE_KEY = 'fpv_v13_ground_truth_v1';
const SEED_LABELS = __SEED_LABELS__;
const PAGE_SIZE = 30;

const STRATUM_LABELS = {
  'utility_10ha+': 'Utility (>=10 ha)',
  'medium_2_10ha': 'Medium (2-10 ha)',
  'small_0.5_2ha': 'Small (0.5-2 ha)',
  'tiny_<0.5ha': 'Tiny (<0.5 ha)',
};
const REGIME_LABELS = {
  multistage_or_long: 'Multi-stage / long build',
  high_pre_s1: 'High pre-build radar',
  cloudy_region: 'Cloudy region',
  s1_s2_diff: 'Radar vs optical differ',
  major_utility: 'Major capacity plant',
  undated: 'Undated',
  pre_2017: 'Built by 2017 Q1',
  standard: 'Standard signal',
};

let stored = {};
try { stored = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let labelsMap = { ...SEED_LABELS, ...stored };
let filter = 'queue', country = '', query = '', page = 0, colsCls = 'c1';
let hideDone = false, showAtlas = false, showSat = true;
let modalId = null;
const mapZoomOff = {};

function save() {
  const toSave = {};
  for (const [id, st] of Object.entries(labelsMap)) {
    if (!SEED_LABELS[id] || JSON.stringify(st) !== JSON.stringify(SEED_LABELS[id])) {
      toSave[id] = st;
    }
  }
  localStorage.setItem(STORAGE_KEY, JSON.stringify(toSave));
}

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, ch => (
    ch === '&' ? '&amp;' : ch === '<' ? '&lt;' : ch === '>' ? '&gt;' : ch === '"' ? '&quot;' : '&#39;'
  ));
}

function fmtQ(p) {
  if (!p) return '—';
  if (p === 'pre-2017') return 'Pre-2017';
  if (p === 'ongoing') return 'Ongoing (incomplete)';
  if (p === 'undated') return 'Unreadable / undated';
  return p.length === 6 && p[4] === 'Q' ? `${p.slice(0, 4)} ${p.slice(4)}` : p;
}

function fmtRange(bs, bh) {
  if (!bs && !bh) return 'Not set yet';
  if (bs === 'undated' || bh === 'undated') return 'Unreadable / undated';
  if (bs === 'pre-2017' && bh === 'pre-2017') return 'Complete before 2017';
  if (bs && bh === 'ongoing') return `${fmtQ(bs)} → Ongoing`;
  if (bs && bh) {
    if (bs === bh) return `${fmtQ(bh)} (1Q)`;
    const is0 = PERIODS.indexOf(bs), ie0 = PERIODS.indexOf(bh);
    const dur = (is0 >= 0 && ie0 >= 0) ? ` (${ie0 - is0 + 1}Q span)` : '';
    return `${fmtQ(bs)} → ${fmtQ(bh)}${dur}`;
  }
  return bs ? `${fmtQ(bs)} → ?` : `? → ${fmtQ(bh)}`;
}

function isUserDone(st) {
  return st && (st.status === 'labeled' || st.status === 'unreadable');
}
function isAnyDone(st) {
  return st && (st.status === 'labeled' || st.status === 'unreadable' || st.status === 'prior');
}

function getSliderIndices(r) {
  const st = labelsMap[r.id];
  const defS = r.f.findIndex(v => v >= Math.max(0.01, 0.1 * r.a));
  const peak = Math.max(0, ...r.f);
  const defE = peak > 0 ? r.f.findIndex(v => v >= 0.8 * peak) : PERIODS.length - 1;
  let sIdx = st?.gt_start ? PERIODS.indexOf(st.gt_start) : -1;
  if (sIdx < 0) sIdx = st?.gt_start === 'pre-2017' ? 0 : (defS >= 0 ? defS : 0);
  let eIdx = st?.gt_end ? PERIODS.indexOf(st.gt_end) : -1;
  if (eIdx < 0) {
    eIdx = st?.gt_end === 'pre-2017' ? 0 : st?.gt_end === 'ongoing' ? PERIODS.length - 1 : (defE >= 0 ? defE : PERIODS.length - 1);
  }
  if (eIdx < sIdx) eIdx = sIdx;
  return [sIdx, eIdx];
}

function copernicusUrl(r, period) {
  if (!period || period.length < 6) return '#';
  const y = +period.slice(0, 4), q = +period.slice(5);
  if (!y || q < 1 || q > 4) return '#';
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

/* ---------- Web Mercator Satellite + Polygon Locator Map ---------- */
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

function chooseZoom(minLon, minLat, maxLon, maxLat, W, H, r) {
  const cLat = (minLat + maxLat) / 2;
  const cLon = (minLon + maxLon) / 2;
  const cosL = Math.max(0.15, Math.cos(cLat * Math.PI / 180));
  const minDLat = 450 / 111320;
  const minDLon = 450 / (111320 * cosL);
  const spanLat = Math.max(minDLat, (maxLat - minLat) * 2.4);
  const spanLon = Math.max(minDLon, (maxLon - minLon) * 2.4);
  const eMinLon = cLon - spanLon / 2, eMaxLon = cLon + spanLon / 2;
  const eMinLat = cLat - spanLat / 2, eMaxLat = cLat + spanLat / 2;

  let bestZ = 14;
  for (let z = 18; z >= 11; z--) {
    const nPx = 256 * (1 << z);
    const dx = mercX(eMaxLon, nPx) - mercX(eMinLon, nPx);
    const dy = mercY(eMinLat, nPx) - mercY(eMaxLat, nPx);
    if (dx <= W - 16 && dy <= H - 16) { bestZ = z; break; }
  }
  const off = mapZoomOff[r.id] || 0;
  return Math.max(10, Math.min(18, bestZ + off));
}

function renderLocatorMap(r, W = 290, H = 210) {
  let minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
  for (const ring of r.poly || []) {
    for (const [lo, la] of ring) {
      if (lo < minLon) minLon = lo;
      if (lo > maxLon) maxLon = lo;
      if (la < minLat) minLat = la;
      if (la > maxLat) maxLat = la;
    }
  }
  if (minLon > maxLon) { minLon = maxLon = r.lon; minLat = maxLat = r.lat; }
  const cLon = (minLon + maxLon) / 2, cLat = (minLat + maxLat) / 2;
  const z = chooseZoom(minLon, minLat, maxLon, maxLat, W, H, r);
  const nTiles = 1 << z;
  const nPx = 256 * nTiles;
  const ox = mercX(cLon, nPx) - W / 2;
  const oy = mercY(cLat, nPx) - H / 2;

  let tilesSvg = '';
  if (showSat) {
    const tx0 = Math.floor(ox / 256), tx1 = Math.floor((ox + W) / 256);
    const ty0 = Math.max(0, Math.floor(oy / 256)), ty1 = Math.min(nTiles - 1, Math.floor((oy + H) / 256));
    for (let tx = tx0; tx <= tx1; tx++) {
      const txW = ((tx % nTiles) + nTiles) % nTiles;
      for (let ty = ty0; ty <= ty1; ty++) {
        const px = (tx * 256 - ox).toFixed(1);
        const py = (ty * 256 - oy).toFixed(1);
        const url = `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${ty}/${txW}`;
        tilesSvg += `<image href="${url}" x="${px}" y="${py}" width="256" height="256" preserveAspectRatio="none"/>`;
      }
    }
  }

  let waterSvg = '';
  if (r.water && r.water.length) {
    const dw = ringsPath(r.water, nPx, ox, oy);
    const fillW = showSat ? 'rgba(56,189,248,0.08)' : 'rgba(56,189,248,0.22)';
    waterSvg = `<path d="${dw}" fill="${fillW}" fill-rule="evenodd" stroke="#38bdf8" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  }

  let nearbySvg = '';
  for (const nb of r.nearby || []) {
    const dn = ringsPath(nb.rings, nPx, ox, oy);
    if (!dn) continue;
    nearbySvg += `<path d="${dn}" fill="rgba(251,113,133,0.18)" fill-rule="evenodd" stroke="#fb7185" stroke-width="1.5" stroke-dasharray="3 2"><title>${esc(`Other nearby system (ignore): ${nb.name} (${nb.a} ha)`)}</title></path>`;
  }

  const dt = ringsPath(r.poly, nPx, ox, oy);
  const targetSvg =
    `<path d="${dt}" fill="none" fill-rule="evenodd" stroke="#0f172a" stroke-width="4.2" stroke-linejoin="round" opacity="0.85"/>` +
    `<path d="${dt}" fill="rgba(250,204,21,0.20)" fill-rule="evenodd" stroke="#facc15" stroke-width="2.1" stroke-linejoin="round"><title>${esc(`Target system: ${r.name} (${r.a} ha)`)}</title></path>`;

  // Metric scale bar
  const mPerPx = 156543.03392 * Math.cos(cLat * Math.PI / 180) / Math.pow(2, z);
  const targetM = mPerPx * 58;
  const steps = [25, 50, 100, 200, 500, 1000, 2000, 5000];
  let barM = steps[0];
  for (const s of steps) if (Math.abs(s - targetM) < Math.abs(barM - targetM)) barM = s;
  const barPx = Math.max(20, Math.min(95, barM / mPerPx));
  const barLbl = barM >= 1000 ? `${barM / 1000} km` : `${barM} m`;
  const sx = 10, sy = H - 10;
  const scaleSvg =
    `<rect x="${sx - 4}" y="${sy - 17}" width="${(barPx + 10).toFixed(0)}" height="21" rx="4" fill="rgba(15,23,42,0.72)"/>` +
    `<line x1="${sx}" y1="${sy - 3}" x2="${(sx + barPx).toFixed(1)}" y2="${sy - 3}" stroke="#fff" stroke-width="2"/>` +
    `<line x1="${sx}" y1="${sy - 6}" x2="${sx}" y2="${sy - 1}" stroke="#fff" stroke-width="1.5"/>` +
    `<line x1="${(sx + barPx).toFixed(1)}" y1="${sy - 6}" x2="${(sx + barPx).toFixed(1)}" y2="${sy - 1}" stroke="#fff" stroke-width="1.5"/>` +
    `<text x="${(sx + barPx / 2).toFixed(1)}" y="${sy - 7}" text-anchor="middle" style="font:10px var(--mono);fill:#fff">${barLbl}</text>`;

  const northSvg =
    `<g transform="translate(${W - 22},18)">` +
    `<circle r="10" fill="rgba(15,23,42,0.72)"/>` +
    `<text y="3.5" text-anchor="middle" style="font:700 10px var(--sans);fill:#fff">N</text>` +
    `</g>`;

  const bgCol = showSat ? '#1e293b' : '#0f172a';
  return `<svg viewBox="0 0 ${W} ${H}">` +
    `<rect width="${W}" height="${H}" fill="${bgCol}"/>` +
    tilesSvg + waterSvg + nearbySvg + targetSvg + scaleSvg + northSvg +
    `</svg>`;
}

function renderChart(r, opts = {}) {
  const W = opts.w || 580, H = opts.h || 150;
  const L = opts.l || 36, R = opts.r || 8, T = opts.t || 10, B = opts.b || 18;
  const iw = W - L - R, ih = H - T - B, K = PERIODS.length, step = iw / K;
  const maxY = Math.max(r.a, ...r.f, ...(r.s1 || []), 0.1) * 1.1;
  const Y = v => T + ih * (1 - v / maxY);
  const y0 = T + ih;
  let g = '';

  if (r.s1mSet.size) {
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) {
        g += `<rect x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="#e2e8f0" opacity="0.55"/>`;
      }
    }
  }

  [0.5, 1.0].forEach(frac => {
    const y = Y(maxY * frac);
    g += `<line x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}" stroke="#f1f5f9"/>`;
  });

  const yFp = Y(r.a);
  g += `<line x1="${L}" x2="${W - R}" y1="${yFp.toFixed(1)}" y2="${yFp.toFixed(1)}" stroke="#cbd5e1" stroke-dasharray="3 2"/>`;

  const bw = Math.max(2.0, step - 1.8);
  for (let j = 0; j < K; j++) {
    const x = L + j * step + 0.9;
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
    const sw = r.s1u ? (opts.large ? '2' : '1.7') : (opts.large ? '1.6' : '1.2');
    let seg = [];
    const flush = () => {
      if (seg.length >= 2) {
        g += `<polyline fill="none" stroke="${col}" stroke-width="${sw}"${dash} points="${seg.map(([px, py]) => `${px.toFixed(1)},${py.toFixed(1)}`).join(' ')}"/>`;
      } else if (seg.length === 1) {
        g += `<circle cx="${seg[0][0].toFixed(1)}" cy="${seg[0][1].toFixed(1)}" r="2" fill="${col}"/>`;
      }
      seg = [];
    };
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) flush();
      else seg.push([L + (j + 0.5) * step, Y(r.s1[j])]);
    }
    flush();
  }

  // Only show Atlas v13 estimates when Show Atlas v13 dates is explicitly enabled (blind mode default OFF)
  if (showAtlas) {
    const sameQ = r.iBs >= 0 && r.iBs === r.iBh;
    const off = sameQ ? 1.2 : 0;
    if (r.iBs >= 0) {
      const xs = L + (r.iBs + 0.5) * step - off;
      g += `<line x1="${xs.toFixed(1)}" x2="${xs.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#16a34a" stroke-width="1.8" stroke-dasharray="3 2"/>`;
    }
    if (r.iBh >= 0) {
      const xe = L + (r.iBh + 0.5) * step + off;
      g += `<line x1="${xe.toFixed(1)}" x2="${xe.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#d97706" stroke-width="1.8" stroke-dasharray="3 2"/>`;
    }
  }

  // User ground-truth purple markers
  const st = labelsMap[r.id];
  if (st && (st.status === 'labeled' || st.status === 'prior')) {
    const myS = st.gt_start ? PERIODS.indexOf(st.gt_start) : -1;
    const myE = st.gt_end ? PERIODS.indexOf(st.gt_end) : -1;
    const sameMy = myS >= 0 && myS === myE;
    const mOff = sameMy ? 1.6 : 0;
    const dSz = opts.large ? 4.2 : 3.4;
    const drawGt = (idx, dx) => {
      const xm = L + (idx + 0.5) * step + dx;
      const ym = T + dSz;
      g += `<line x1="${xm.toFixed(1)}" x2="${xm.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#7c3aed" stroke-width="${opts.large ? 2.6 : 2.2}"/>`;
      g += `<polygon points="${xm.toFixed(1)},${(ym - dSz).toFixed(1)} ${(xm + dSz).toFixed(1)},${ym.toFixed(1)} ${xm.toFixed(1)},${(ym + dSz).toFixed(1)} ${(xm - dSz).toFixed(1)},${ym.toFixed(1)}" fill="#7c3aed"/>`;
    };
    if (myS >= 0) drawGt(myS, -mOff);
    if (myE >= 0) drawGt(myE, mOff);
  }

  for (let j = 0; j < K; j++) {
    const vf = r.f[j], obs = r.obs ? r.obs[j] : 100;
    const s1Txt = !r.s1 ? '' : r.s1mSet.has(j) ? ' · Radar: no pass' : ` · Radar: ${r.s1[j].toFixed(2)} ha`;
    const tip = `${fmtQ(PERIODS[j])} · Optical: ${vf.toFixed(2)} ha${s1Txt} · Clear sky: ${obs}% — click for Sentinel-2`;
    g += `<rect class="q-hit" data-id="${esc(r.id)}" data-q="${j}" x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}"><title>${esc(tip)}</title></rect>`;
  }

  const fsz = opts.large ? '10.5px' : '9.5px';
  g += `<text x="${L - 4}" y="${T + 8}" text-anchor="end" style="font:${fsz} var(--mono);fill:#64748b">${maxY.toFixed(maxY >= 10 ? 0 : 1)}</text>`;
  g += `<text x="${L - 4}" y="${y0}" text-anchor="end" style="font:${fsz} var(--mono);fill:#64748b">0</text>`;
  [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026].forEach(yr => {
    const j = (yr - 2017) * 4;
    g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 4}" text-anchor="middle" style="font:${fsz} var(--mono);fill:#64748b">${yr}</text>`;
  });
  g += `<line x1="${L}" x2="${W - R}" y1="${y0}" y2="${y0}" stroke="#cbd5e1"/>`;
  return `<svg viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

function tlStripHtml(r) {
  const st = labelsMap[r.id];
  const atlasTxt = showAtlas ? `<span class="atlas-ref">Atlas v13: ${esc(r.bh ? `${fmtQ(r.bs)} → ${fmtQ(r.bh)}` : 'Undated')}</span>` : '';
  if (st?.status === 'unreadable') {
    return `<div class="tl-strip unreadable"><span>My ground truth: <b>Unreadable / undated in Sentinel-2</b></span>${atlasTxt}</div>`;
  }
  if (st?.status === 'labeled' || st?.status === 'prior') {
    const lbl = st.status === 'prior' ? 'Prior label' : 'My ground truth';
    return `<div class="tl-strip labeled"><span>${lbl}: <b>${esc(fmtRange(st.gt_start, st.gt_end))}</b></span>${atlasTxt}</div>`;
  }
  return `<div class="tl-strip"><span>Set <b>Start</b> (first visible in yellow polygon) &amp; <b>End</b> (finished) below</span>${atlasTxt}</div>`;
}

function sliderBoxHtml(r, isModal = false) {
  const st = labelsMap[r.id];
  const done = isAnyDone(st);
  const [sIdx, eIdx] = getSliderIndices(r);
  const isOneQ = (st?.status === 'labeled') && st.gt_start && st.gt_start === st.gt_end && PERIODS.includes(st.gt_start);
  const isPre = st?.gt_start === 'pre-2017' && st?.gt_end === 'pre-2017';
  const isOng = st?.gt_end === 'ongoing';
  const isUnr = st?.status === 'unreadable';
  const showNote = done || !!(st && st.note);
  const note = st?.note || '';

  const readout = (st?.status === 'labeled' || st?.status === 'prior')
    ? `<span class="my">${esc(fmtRange(st.gt_start, st.gt_end))}</span>`
    : st?.status === 'unreadable'
    ? `<span>Marked: <b>Unreadable / undated</b></span>`
    : `<span>Sliders: <b>${esc(fmtQ(PERIODS[sIdx]))}</b> → <b>${esc(fmtQ(PERIODS[eIdx]))}</b></span>`;

  return `
    <div class="slider-box">
      <div class="sl-top">
        <div class="sl-readout">${readout}</div>
        <div class="sl-quick">
          <button class="btn btn-2xs ${isOneQ ? 'on' : ''}" data-qset="oneq" data-id="${esc(r.id)}" type="button" title="Finished within one quarter (End = Start)">1-Q build</button>
          <button class="btn btn-2xs ${isPre ? 'on' : ''}" data-qset="pre-2017" data-id="${esc(r.id)}" type="button" title="Already complete by 2017 Q1">Pre-2017</button>
          <button class="btn btn-2xs ${isOng ? 'on' : ''}" data-qset="ongoing" data-id="${esc(r.id)}" type="button" title="Started, still incomplete by 2026 Q4">Ongoing</button>
          <button class="btn btn-2xs ${isUnr ? 'on' : ''}" data-qset="unreadable" data-id="${esc(r.id)}" type="button" title="Too small/cloudy to verify visually">Unreadable</button>
          ${done ? `<button class="btn btn-2xs" data-reset="${esc(r.id)}" type="button" title="Clear label">Reset</button>` : ''}
        </div>
      </div>
      <div class="sl-tracks ${isModal ? 'modal-pad' : ''}">
        <input type="range" class="sl-start" data-id="${esc(r.id)}" min="0" max="${PERIODS.length - 1}" step="1" value="${sIdx}" aria-label="Start quarter">
        <input type="range" class="sl-end" data-id="${esc(r.id)}" min="0" max="${PERIODS.length - 1}" step="1" value="${eIdx}" aria-label="End quarter">
      </div>
      <div class="note-row ${showNote ? '' : 'hidden'}">
        <input class="f-note" data-id="${esc(r.id)}" type="text" placeholder="Optional note (e.g. cloud gap, partial finish)…" value="${esc(note)}">
      </div>
    </div>`;
}

function s2ButtonsHtml(r) {
  const st = labelsMap[r.id];
  const btns = [];
  const seen = new Set();
  const add = (p, lbl, cls) => {
    if (!p || !PERIODS.includes(p) || seen.has(p)) return;
    seen.add(p);
    btns.push(`<a class="s2-btn ${cls}" href="${copernicusUrl(r, p)}" target="_blank" rel="noopener">${esc(lbl)} (${fmtQ(p)}) ↗</a>`);
  };
  if (st && (st.status === 'labeled' || st.status === 'prior') && PERIODS.includes(st.gt_start)) {
    const is0 = PERIODS.indexOf(st.gt_start);
    const ie0 = PERIODS.indexOf(st.gt_end);
    if (is0 > 0) add(PERIODS[is0 - 1], 'Before', '');
    add(st.gt_start, 'Start', 'gt');
    if (ie0 >= 0) {
      add(st.gt_end, 'End', 'gt');
      if (ie0 + 1 < PERIODS.length) add(PERIODS[ie0 + 1], 'After', '');
    } else if (st.gt_end === 'ongoing') {
      add('2026Q4', 'Latest', '');
    }
  } else {
    [['2018Q3', '2018'], ['2020Q3', '2020'], ['2022Q3', '2022'], ['2024Q3', '2024'], ['2026Q4', '2026']].forEach(([p, yr]) => {
      btns.push(`<a class="s2-btn" href="${copernicusUrl(r, p)}" target="_blank" rel="noopener">${yr} ↗</a>`);
    });
  }
  return btns.join('');
}

function initCountries() {
  const counts = {};
  for (const r of RECORDS) counts[r.cn || 'Unknown'] = (counts[r.cn || 'Unknown'] || 0) + 1;
  const list = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  document.getElementById('countrySel').innerHTML =
    `<option value="">All countries (${RECORDS.length})</option>` +
    list.map(([cn, n]) => `<option value="${esc(cn)}">${esc(cn)} (${n})</option>`).join('');
}

function baseRecords() {
  const q = query.trim().toLowerCase();
  return RECORDS.filter(r => {
    if (country && (r.cn || 'Unknown') !== country) return false;
    if (q && !(r.name.toLowerCase().includes(q) || r.cn.toLowerCase().includes(q) || r.id.toLowerCase().includes(q))) return false;
    return true;
  });
}

function matchesFilter(r, f) {
  const st = labelsMap[r.id];
  if (hideDone && f !== 'labeled' && f !== 'prior' && isUserDone(st)) return false;
  if (f === 'queue') return r.split !== 'prior';
  if (f === 'val') return r.split === 'val';
  if (f === 'tune') return r.split === 'tune';
  if (f === 'prior') return r.split === 'prior';
  if (f === 'labeled') return isUserDone(st);
  if (f === 'remaining') return r.split !== 'prior' && !isUserDone(st);
  return true;
}

function filteredRecords() {
  const arr = baseRecords().filter(r => matchesFilter(r, filter));
  if (filter === 'prior') return arr;
  return arr.sort((a, b) => (a.rank || 999) - (b.rank || 999));
}

function renderStatsAndTabs() {
  const base = baseRecords();
  const tabs = [
    ['queue', 'Priority queue'],
    ['val', 'Validation (stratified)'],
    ['tune', 'Hard cases'],
    ['remaining', 'Remaining'],
    ['labeled', 'Labeled'],
    ['prior', 'Prior'],
  ];
  const counts = Object.fromEntries(tabs.map(([k]) => [k, 0]));
  for (const r of base) for (const [k] of tabs) if (matchesFilter(r, k)) counts[k]++;

  document.getElementById('filterTabs').innerHTML = tabs.map(([k, lbl]) => {
    const cls = ['tab', filter === k ? 'on' : ''].filter(Boolean).join(' ');
    return `<button class="${cls}" data-f="${esc(k)}" type="button">${esc(lbl)} <span class="cnt">(${counts[k]})</span></button>`;
  }).join('');

  const newPool = RECORDS.filter(r => r.split !== 'prior');
  const nDone = newPool.filter(r => isUserDone(labelsMap[r.id])).length;
  const nVal = newPool.filter(r => r.split === 'val' && isUserDone(labelsMap[r.id])).length;
  const nTune = newPool.filter(r => r.split === 'tune' && isUserDone(labelsMap[r.id])).length;
  const nUnr = newPool.filter(r => labelsMap[r.id]?.status === 'unreadable').length;
  const pct = Math.round(100 * nDone / Math.max(1, newPool.length));

  document.getElementById('stats').innerHTML =
    `<div class="prog-wrap" title="${nDone} / ${newPool.length} new systems labeled"><div class="prog-fill" style="width:${pct}%"></div></div>` +
    `<span><b>${nDone}</b> / ${newPool.length} done (Val: <b>${nVal}</b>/60 · Hard: <b>${nTune}</b>/60${nUnr ? ` · Unreadable: ${nUnr}` : ''})</span>`;
}

function cardMapFooterHtml(r) {
  const nearbyBadge = r.nearbyN
    ? `<span class="badge nearby" title="${r.nearbyN} other Atlas FPV system(s) within 2.5 km shown in dashed coral">${r.nearbyN} nearby FPV (dashed coral)</span>`
    : `<span>Target polygon in yellow</span>`;
  return `
    <div class="map-legend">
      ${nearbyBadge}
      ${r.water && r.water.length ? '<span>· Water outline in blue</span>' : ''}
    </div>
    <div class="map-links">
      <a href="${googleSatUrl(r)}" target="_blank" rel="noopener">Google Sat ↗</a>
      ${r.osm ? `<a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
      <button data-coords="${esc(r.id)}" type="button" title="Copy coordinates">${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}</button>
    </div>`;
}

function render() {
  renderStatsAndTabs();
  const list = filteredRecords();
  const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  if (page >= totalPages) page = totalPages - 1;
  const slice = list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const grid = document.getElementById('grid');
  grid.className = 'grid ' + (colsCls === 'c2' ? 'c2' : '');

  grid.innerHTML = slice.map(r => {
    const st = labelsMap[r.id] || {};
    const cardCls = st.status === 'labeled' ? 'labeled' : st.status === 'unreadable' ? 'unreadable' : st.status === 'prior' ? 'prior' : '';
    const rankTxt = r.rank ? `#${r.rank}` : 'Prior';
    const splitBadge = r.split === 'val'
      ? `<span class="badge val">Validation · ${esc(STRATUM_LABELS[r.stratum] || r.stratum)}</span>`
      : r.split === 'tune'
      ? `<span class="badge tune">Hard case · ${esc(REGIME_LABELS[r.regime] || r.regime)}</span>`
      : `<span class="badge">Prior verified</span>`;
    return `
      <article class="card ${cardCls}" data-card="${esc(r.id)}">
        <div class="c-head">
          <div style="min-width:0;flex:1">
            <div class="c-title-row">
              <span class="rank-pill ${r.split}">${rankTxt}</span>
              <div class="c-title" title="${esc(r.name)}">${esc(r.name)}</div>
            </div>
            <div class="c-sub">
              <span>${esc(r.cn)}</span>
              <span>·</span><span>${r.a} ha</span>
              <span>·</span><span>${r.dc} MWp</span>
              ${splitBadge}
              ${r.ms ? '<span class="badge ms">Multi-stage</span>' : ''}
              ${r.rel ? `<span class="badge rel" title="${esc(r.rel)}">Relocated</span>` : ''}
              ${r.s1mSet.size ? '<span class="badge">Radar gap</span>' : ''}
            </div>
          </div>
          <div class="c-actions">
            <button class="btn btn-xs" data-expand="${esc(r.id)}" type="button" title="Expand map, chart & all 40 quarters">Expand ⤢</button>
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
            ${cardMapFooterHtml(r)}
          </div>
          <div class="ts-col">
            ${tlStripHtml(r)}
            <div class="svg-box">${renderChart(r)}</div>
            ${sliderBoxHtml(r, false)}
            <div class="s2-bar">
              ${s2ButtonsHtml(r)}
              <span class="s2-meta">Sentinel-2 · click chart bars for any quarter</span>
            </div>
          </div>
        </div>
      </article>`;
  }).join('') || '<div style="padding:24px;color:#64748b">No systems match this filter.</div>';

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

function syncSystemDom(id) {
  const r = BY_ID[id];
  if (!r) return;
  const st = labelsMap[id] || {};
  const done = isAnyDone(st);
  const [sIdx, eIdx] = getSliderIndices(r);
  const isOneQ = (st.status === 'labeled') && st.gt_start && st.gt_start === st.gt_end && PERIODS.includes(st.gt_start);
  const isPre = st.gt_start === 'pre-2017' && st.gt_end === 'pre-2017';
  const isOng = st.gt_end === 'ongoing';
  const isUnr = st.status === 'unreadable';

  const updateContainer = (root, isModal) => {
    if (!root) return;
    const strip = root.querySelector('.tl-strip');
    if (strip) strip.outerHTML = tlStripHtml(r);
    const svgBox = root.querySelector('.svg-box');
    if (svgBox) svgBox.innerHTML = isModal ? renderChart(r, { w: 720, h: 215, l: 38, r: 10, t: 12, b: 22, large: true }) : renderChart(r);
    const slBox = root.querySelector('.slider-box');
    if (slBox) {
      const ro = slBox.querySelector('.sl-readout');
      if (ro) {
        ro.innerHTML = (st.status === 'labeled' || st.status === 'prior')
          ? `<span class="my">${esc(fmtRange(st.gt_start, st.gt_end))}</span>`
          : st.status === 'unreadable'
          ? `<span>Marked: <b>Unreadable / undated</b></span>`
          : `<span>Sliders: <b>${esc(fmtQ(PERIODS[sIdx]))}</b> → <b>${esc(fmtQ(PERIODS[eIdx]))}</b></span>`;
      }
      const slS = slBox.querySelector('.sl-start'), slE = slBox.querySelector('.sl-end');
      if (slS && +slS.value !== sIdx) slS.value = sIdx;
      if (slE && +slE.value !== eIdx) slE.value = eIdx;
      slBox.querySelector('[data-qset="oneq"]')?.classList.toggle('on', isOneQ);
      slBox.querySelector('[data-qset="pre-2017"]')?.classList.toggle('on', isPre);
      slBox.querySelector('[data-qset="ongoing"]')?.classList.toggle('on', isOng);
      slBox.querySelector('[data-qset="unreadable"]')?.classList.toggle('on', isUnr);
      const noteRow = slBox.querySelector('.note-row');
      if (noteRow) noteRow.classList.toggle('hidden', !(done || st.note));
      const quick = slBox.querySelector('.sl-quick');
      if (quick) {
        const rst = quick.querySelector('[data-reset]');
        if (done && !rst) quick.insertAdjacentHTML('beforeend', `<button class="btn btn-2xs" data-reset="${esc(r.id)}" type="button" title="Clear label">Reset</button>`);
        if (!done && rst) rst.remove();
      }
    }
    const s2Bar = root.querySelector('.s2-bar');
    if (s2Bar) {
      s2Bar.innerHTML = `${s2ButtonsHtml(r)}<span class="s2-meta">Sentinel-2 · click chart bars for any quarter</span>`;
    }
  };

  const card = document.querySelector(`#grid .card[data-card="${CSS.escape(id)}"]`);
  if (card) {
    card.classList.toggle('labeled', st.status === 'labeled');
    card.classList.toggle('unreadable', st.status === 'unreadable');
    card.classList.toggle('prior', st.status === 'prior');
    updateContainer(card, false);
  }
  if (modalId === id) {
    const modal = document.getElementById('modal');
    updateContainer(modal, true);
    const qMat = modal.querySelector('#mQMatrix');
    if (qMat) qMat.innerHTML = quarterMatrixHtml(r);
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
  const slS = box.querySelector('.sl-start'), slE = box.querySelector('.sl-end');
  let sIdx = +slS.value, eIdx = +slE.value;
  if (isStart && sIdx > eIdx) { eIdx = sIdx; slE.value = eIdx; }
  if (isEnd && eIdx < sIdx) { sIdx = eIdx; slS.value = sIdx; }
  const cur = labelsMap[id];
  labelsMap[id] = {
    status: 'labeled',
    gt_start: PERIODS[sIdx],
    gt_end: PERIODS[eIdx],
    note: cur?.note || '',
  };
  save();
  syncSystemDom(id);
}

function handleQuickPreset(id, kind) {
  const r = BY_ID[id];
  if (!r) return;
  const cur = labelsMap[id];
  const [sIdx] = getSliderIndices(r);
  if (kind === 'oneq') {
    const q = cur?.gt_start && PERIODS.includes(cur.gt_start) ? cur.gt_start : PERIODS[sIdx];
    labelsMap[id] = { status: 'labeled', gt_start: q, gt_end: q, note: cur?.note || '' };
  } else if (kind === 'pre-2017') {
    labelsMap[id] = { status: 'labeled', gt_start: 'pre-2017', gt_end: 'pre-2017', note: cur?.note || '' };
  } else if (kind === 'ongoing') {
    const q = cur?.gt_start && PERIODS.includes(cur.gt_start) ? cur.gt_start : PERIODS[sIdx];
    labelsMap[id] = { status: 'labeled', gt_start: q, gt_end: 'ongoing', note: cur?.note || '' };
  } else if (kind === 'unreadable') {
    labelsMap[id] = { status: 'unreadable', gt_start: 'undated', gt_end: 'undated', note: cur?.note || '' };
  }
  save();
  syncSystemDom(id);
}

function clearLabel(id) {
  delete labelsMap[id];
  save();
  syncSystemDom(id);
}

function nudgeZoom(id, delta) {
  const r = BY_ID[id];
  if (!r) return;
  mapZoomOff[id] = Math.max(-3, Math.min(3, (mapZoomOff[id] || 0) + delta));
  const cardSvg = document.querySelector(`#grid .map-box[data-map="${CSS.escape(id)}"] .map-svg`);
  if (cardSvg) cardSvg.innerHTML = renderLocatorMap(r);
  if (modalId === id) {
    const mSvg = document.querySelector('#modal .map-box .map-svg');
    if (mSvg) mSvg.innerHTML = renderLocatorMap(r, 400, 320);
  }
}

function quarterMatrixHtml(r) {
  const st = labelsMap[r.id] || {};
  const hasGt = st.status === 'labeled' || st.status === 'prior';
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
              const isS = hasGt && st.gt_start === p;
              const isE = hasGt && st.gt_end === p;
              const cls = isS && isE ? 'is-gt-both' : isS ? 'is-gt-s' : isE ? 'is-gt-e' : '';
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
  const rankTxt = r.rank ? `#${r.rank}` : 'Prior';

  backdrop.classList.add('open');
  document.getElementById('modal').innerHTML = `
    <div class="m-head">
      <div style="min-width:0;flex:1">
        <div class="c-title-row">
          <span class="rank-pill ${r.split}">${rankTxt}</span>
          <h2 id="modalTitle">${esc(r.name)}</h2>
        </div>
        <div class="c-sub">
          <span>${esc(r.cn)} (${esc(r.rg)})</span>
          <span>·</span><span>${r.a} ha</span>
          <span>·</span><span>${r.dc} MWp</span>
          <span>·</span><span>${esc(STRATUM_LABELS[r.stratum] || r.stratum)}</span>
          ${r.nearbyN ? `<span class="badge nearby">${r.nearbyN} nearby FPV within 2.5 km</span>` : ''}
          <span>·</span><span>${esc(r.id)}</span>
        </div>
      </div>
      <div class="c-actions">
        <button class="btn btn-xs" id="mPrev" type="button" ${pos <= 0 ? 'disabled' : ''}>← Prev</button>
        <button class="btn btn-xs" id="mNext" type="button" ${pos < 0 || pos >= list.length - 1 ? 'disabled' : ''}>Next →</button>
        <button class="btn btn-xs" id="mClose" type="button">Close</button>
      </div>
    </div>
    <div class="m-body">
      ${r.rel ? `<div class="rel-note"><b>Note from Atlas:</b> ${esc(r.rel)}</div>` : ''}
      <div class="m-split">
        <div class="map-col">
          <div class="map-box" data-map="${esc(r.id)}">
            <div class="map-ctrl">
              <button type="button" data-zoom="1" data-id="${esc(r.id)}" title="Zoom in">+</button>
              <button type="button" data-zoom="-1" data-id="${esc(r.id)}" title="Zoom out">−</button>
            </div>
            <div class="map-svg">${renderLocatorMap(r, 400, 320)}</div>
          </div>
          ${cardMapFooterHtml(r)}
        </div>
        <div class="ts-col">
          ${tlStripHtml(r)}
          <div class="svg-box">${renderChart(r, { w: 720, h: 215, l: 38, r: 10, t: 12, b: 22, large: true })}</div>
          ${sliderBoxHtml(r, true)}
          <div class="m-readout" id="mReadout">Hover any quarter on the chart for exact optical &amp; radar area; click to open Sentinel-2 imagery.</div>
          <div class="s2-bar">${s2ButtonsHtml(r)}<span class="s2-meta">Sentinel-2 · click bars or grid below</span></div>
        </div>
      </div>
      <div>
        <div style="font-size:12px;font-weight:700;margin-bottom:5px;color:var(--muted)">All 40 quarters in Copernicus Browser (purple = your Start / End)</div>
        <div id="mQMatrix">${quarterMatrixHtml(r)}</div>
      </div>
    </div>`;

  document.getElementById('mClose').addEventListener('click', () => { modalId = null; renderModal(); });
  document.getElementById('mPrev').addEventListener('click', () => stepModal(-1));
  document.getElementById('mNext').addEventListener('click', () => stepModal(1));

  const chartBox = document.querySelector('#modal .svg-box');
  const readout = document.getElementById('mReadout');
  chartBox.addEventListener('mousemove', e => {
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
    const optNote = vf > vs2 + 1e-4 ? ` (radar-filled; raw optical ${vs2.toFixed(2)} ha)` : '';
    readout.innerHTML =
      `<span><b>${fmtQ(PERIODS[j])}</b></span>` +
      `<span>Optical: <b>${vf.toFixed(2)} ha</b>${pct(vf)}${esc(optNote)}</span>` +
      `<span>Radar: <b>${s1Text}</b></span>` +
      `<span>Clear sky: <b>${obs}%</b></span>`;
  });
  chartBox.addEventListener('click', e => {
    const hit = e.target.closest('.q-hit');
    if (hit) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), '_blank', 'noopener');
  });
}

function stepModal(delta) {
  if (!modalId) return;
  const list = filteredRecords();
  const pos = list.findIndex(x => x.id === modalId);
  const next = pos >= 0 ? list[pos + delta] : null;
  if (next) { modalId = next.id; renderModal(); }
}

document.getElementById('grid').addEventListener('click', e => {
  const zBtn = e.target.closest('button[data-zoom]');
  if (zBtn) { nudgeZoom(zBtn.dataset.id, +zBtn.dataset.zoom); return; }
  const qset = e.target.closest('button[data-qset]');
  if (qset) { handleQuickPreset(qset.dataset.id, qset.dataset.qset); return; }
  const rst = e.target.closest('button[data-reset]');
  if (rst) { clearLabel(rst.dataset.reset); return; }
  const ex = e.target.closest('button[data-expand]');
  if (ex) { modalId = ex.dataset.expand; renderModal(); return; }
  const cp = e.target.closest('button[data-coords]');
  if (cp) {
    const r = BY_ID[cp.dataset.coords];
    if (r) {
      const txt = `${r.lat.toFixed(5)}, ${r.lon.toFixed(5)}`;
      navigator.clipboard?.writeText(txt).catch(() => {});
      cp.textContent = 'Copied!';
      setTimeout(() => { cp.textContent = `${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`; }, 900);
    }
    return;
  }
  const hit = e.target.closest('.q-hit');
  if (hit) {
    const r = BY_ID[hit.dataset.id];
    if (r) window.open(copernicusUrl(r, PERIODS[+hit.dataset.q]), '_blank', 'noopener');
  }
});

document.getElementById('modal').addEventListener('click', e => {
  const zBtn = e.target.closest('button[data-zoom]');
  if (zBtn) { nudgeZoom(zBtn.dataset.id, +zBtn.dataset.zoom); return; }
  const qset = e.target.closest('button[data-qset]');
  if (qset) { handleQuickPreset(qset.dataset.id, qset.dataset.qset); return; }
  const rst = e.target.closest('button[data-reset]');
  if (rst) { clearLabel(rst.dataset.reset); return; }
  const cp = e.target.closest('button[data-coords]');
  if (cp) {
    const r = BY_ID[cp.dataset.coords];
    if (r) {
      navigator.clipboard?.writeText(`${r.lat.toFixed(5)}, ${r.lon.toFixed(5)}`).catch(() => {});
      cp.textContent = 'Copied!';
      setTimeout(() => { cp.textContent = `${r.lat.toFixed(4)}, ${r.lon.toFixed(4)}`; }, 900);
    }
  }
});

document.getElementById('grid').addEventListener('input', e => {
  if (e.target.classList.contains('sl-start') || e.target.classList.contains('sl-end')) {
    handleSliderInput(e);
  } else if (e.target.classList.contains('f-note')) {
    const id = e.target.dataset?.id;
    if (!id) return;
    const cur = labelsMap[id] || { status: 'labeled', gt_start: '', gt_end: '', note: '' };
    cur.note = e.target.value;
    labelsMap[id] = cur;
    save();
  }
});

document.getElementById('modal').addEventListener('input', e => {
  if (e.target.classList.contains('sl-start') || e.target.classList.contains('sl-end')) {
    handleSliderInput(e);
  } else if (e.target.classList.contains('f-note')) {
    const id = e.target.dataset?.id;
    if (!id) return;
    const cur = labelsMap[id] || { status: 'labeled', gt_start: '', gt_end: '', note: '' };
    cur.note = e.target.value;
    labelsMap[id] = cur;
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
document.getElementById('countrySel').addEventListener('change', e => { country = e.target.value; page = 0; render(); });
document.getElementById('colsSel').addEventListener('change', e => { colsCls = e.target.value; render(); });
document.getElementById('chkHideDone').addEventListener('change', e => { hideDone = e.target.checked; page = 0; render(); });
document.getElementById('chkSat').addEventListener('change', e => { showSat = e.target.checked; render(); });
document.getElementById('chkShowAtlas').addEventListener('change', e => { showAtlas = e.target.checked; render(); });
document.getElementById('search').addEventListener('input', e => { query = e.target.value; page = 0; render(); });

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = [
    'rank', 'split', 'stratum', 'regime', 'site_id', 'name', 'country',
    'area_ha', 'dc_mwp', 'lat', 'lon', 'atlas_v13_start', 'atlas_v13_end',
    'status', 'gt_start', 'gt_end', 'note',
  ];
  const escCsv = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const r of RECORDS) {
    const st = labelsMap[r.id];
    if (!isAnyDone(st)) continue;
    rows.push([
      r.rank, r.split, r.stratum, r.regime, r.id, r.name, r.cn,
      r.a, r.dc, r.lat, r.lon, r.bs, r.bh,
      st.status, st.gt_start || '', st.gt_end || '', st.note || '',
    ].map(escCsv).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_ground_truth_v13.csv';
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
    const iId = idx('site_id'), iSt = idx('status');
    const iGs = idx('gt_start') >= 0 ? idx('gt_start') : idx('correct_start');
    const iGe = idx('gt_end') >= 0 ? idx('gt_end') : idx('correct_end');
    const iN = idx('note');
    if (iId < 0) return;
    for (let i = 1; i < lines.length; i++) {
      const row = parse(lines[i]);
      const id = row[iId];
      if (!id || !BY_ID[id]) continue;
      const rawSt = iSt >= 0 && row[iSt] ? row[iSt] : 'labeled';
      const gs = iGs >= 0 ? (row[iGs] || '') : '';
      const ge = iGe >= 0 ? (row[iGe] || '') : '';
      let stNorm = rawSt;
      if (rawSt === 'adjusted' || rawSt === 'flagged' || rawSt === 'ok') stNorm = 'labeled';
      if (gs === 'undated' || ge === 'undated') stNorm = 'unreadable';
      labelsMap[id] = {
        status: stNorm,
        gt_start: gs,
        gt_end: ge,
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
    html = (
        HTML_TEMPLATE
        .replace("__PERIODS__", json.dumps(periods))
        .replace("__SEED_LABELS__", json.dumps(PRIOR_REVIEWS, ensure_ascii=False))
        .replace("__RECORDS__", json.dumps(records, ensure_ascii=False, separators=(",", ":")))
    )
    OUT_HTML.write_text(html, encoding="utf-8")

    val = [r for r in records if r["split"] == "val"]
    tune = [r for r in records if r["split"] == "tune"]
    prior = [r for r in records if r["split"] == "prior"]
    with_nb = sum(1 for r in records if r["nearbyN"] > 0)
    print(
        f"Wrote {OUT_HTML} ({OUT_HTML.stat().st_size / 1e6:.2f} MB; "
        f"total={len(records)}: val={len(val)}, tune={len(tune)}, prior={len(prior)}; "
        f"nearby_fpv_sites={with_nb})"
    )


if __name__ == "__main__":
    main()
