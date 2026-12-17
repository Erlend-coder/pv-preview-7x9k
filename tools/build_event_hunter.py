#!/usr/bin/env python3
"""
Build a standalone HTML Event Hunter (fpv_event_hunter_v13.html) for Floating PV Atlas v13.
Surfaces all unflagged damage, removal, temporary removal, and relocation candidates across
six blind spots in the existing dual-sensor detector alongside the 21 verified Atlas v13 events,
complete with an interactive Satellite/Light/Dark Locator Map, S2+S1 charts (including radar
on <0.2 ha sites), single-tab Copernicus Browser S2 links + scrubber, and CSV triage export/import.

Writes:
  ../fpv_event_hunter_v13.html
"""
import csv
import json
import math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
V3_DIR = WORKSPACE / "fpv_timing_out_v3"
OUT_HTML = WORKSPACE / "fpv_event_hunter_v13.html"

EXCLUDED_FP_IDS = {"way_1532223046", "way_1499437124", "way_1005511334", "way_1070616696"}

VERIFIED_MANUAL_EVENTS = {
    "way_676954938": {
        "evType": "dip",
        "evQ_str": "2018Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Temp. removed",
        "evNote": "Temporarily removed around mid-September 2018 (2018 Q4 drop in Sentinel-1 radar) and reinstalled by 2019 Q1.",
    },
    "way_1578349687": {
        "evType": "rem",
        "evQ_str": "2024Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Offshore pilot visible for two quarters in Sentinel-2 imagery (2024 Q2–Q3) and removed by 2024 Q4.",
    },
    "way_1578352646": {
        "evType": "rem",
        "evQ_str": "2025Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Short-lived system in the Netherlands visible in 2025 Q3 and removed by 2025 Q4.",
    },
    "way_1508819401": {
        "evType": "rem",
        "evQ_str": "2026Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "System in Spain removed in 2026 Q4 (-89% optical, -97% radar).",
    },
    "way_1499735932": {
        "evType": "dip",
        "evQ_str": "2024Q4",
        "evDd": 33,
        "evConf": 90,
        "evTag": "Damage / partial",
        "evNote": "Partial damage or loss in Spain during 2024 Q4–2025 Q1 (-33% optical, -28% radar).",
    },
    "way_1101433136": {
        "evType": "dip",
        "evQ_str": "2019Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Storm damage",
        "evNote": "Shintaku Tameike (Japan): storm damage in 2019 Q4–2020 Q2 dropped optical fraction to 0% while wreckage kept Sentinel-1 high; rebuilt by 2020 Q3.",
    },
    "way_1499256356": {
        "evType": "rem",
        "evQ_str": "2025Q1",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system at Magat Dam (Philippines) removed in 2025 Q1 (2024 Q3–Q4 optical zeros were cloud-masked while Sentinel-1 remained near 100%).",
    },
    "way_1499612406": {
        "evType": "rem",
        "evQ_str": "2024Q1",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Part of a five-unit cluster in China removed by 2024 Q1.",
    },
    "way_1499612407": {
        "evType": "rem",
        "evQ_str": "2024Q1",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Part of a five-unit cluster in China removed by 2024 Q1.",
    },
    "way_1499665142": {
        "evType": "rem",
        "evQ_str": "2024Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Malaysia removed by 2024 Q4.",
    },
    "relation_22208270": {
        "evType": "rem",
        "evQ_str": "2023Q1",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in China removed by 2023 Q1.",
    },
    "way_1523953474": {
        "evType": "rem",
        "evQ_str": "2022Q3",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Colombia removed by 2022 Q3.",
    },
    "way_1499665851": {
        "evType": "rel",
        "evQ_str": "2025Q2",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Relocated",
        "evNote": "Relocated to the edge of the pond in the United Kingdom by 2025 Q2.",
    },
    "way_1499665686": {
        "evType": "rel",
        "evQ_str": "2024Q2",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Relocated",
        "evNote": "Relocated to the edge of the pond in the United Kingdom by 2024 Q2.",
    },
    "way_1499650526": {
        "evType": "rel",
        "evQ_str": "2025Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Relocated",
        "evNote": "Relocated within the pond in Chile by 2025 Q4.",
    },
    "way_1528826081": {
        "evType": "rem",
        "evQ_str": "2025Q3",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Thailand removed by 2025 Q3.",
    },
    "way_1516907570": {
        "evType": "rem",
        "evQ_str": "2023Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in the United Arab Emirates removed in 2023 Q4 (confirmed by Sentinel-1 radar drop to 0%).",
    },
    "way_1591320740": {
        "evType": "rem",
        "evQ_str": "2024Q3",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Jamaica removed by 2024 Q3.",
    },
    "way_1015272268": {
        "evType": "rem",
        "evQ_str": "2023Q2",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in the Netherlands removed by 2023 Q2.",
    },
    "way_1498169255": {
        "evType": "rem",
        "evQ_str": "2023Q1",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Russia removed by 2023 Q1.",
    },
    "way_1509733985": {
        "evType": "rem",
        "evQ_str": "2026Q2",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Poland removed by 2026 Q2.",
    },
    "way_1499305024": {
        "evType": "rem",
        "evQ_str": "2026Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Chile removed by 2026 Q4 (optical and Sentinel-1 radar both dropped to 0%).",
    },
    "way_1509733984": {
        "evType": "rem",
        "evQ_str": "2026Q2",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Poland (paired with way_1509733985) removed in 2026 Q2.",
    },
    "way_1585023310": {
        "evType": "rem",
        "evQ_str": "2025Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Short-lived system in Norway active in 2025 Q2–Q3 and removed by 2025 Q4 (optical and Sentinel-1 dropped to 0%).",
    },
    "way_1583890970": {
        "evType": "rem",
        "evQ_str": "2019Q4",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Australia removed in 2019 Q4 (Sentinel-1 radar dropped from 100% to 0%).",
    },
    "way_1499689483": {
        "evType": "rem",
        "evQ_str": "2023Q2",
        "evDd": 100,
        "evConf": 95,
        "evTag": "Removed",
        "evNote": "Small system in Panama removed in 2023 Q2 (Sentinel-1 radar dropped from 100% to 0%).",
    },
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


def med(arr):
    if not arr:
        return None
    a = sorted(arr)
    m = len(a) // 2
    return a[m] if len(a) % 2 else 0.5 * (a[m - 1] + a[m])


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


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


def detect_known_event(s, rec, periods, p_idx):
    """Exact replica of Atlas v13 app.js dual-sensor event detection + manual overrides."""
    sid = s["id"]
    K = len(periods)
    ev = None

    if s.get("rel"):
        ev = {
            "evType": "rel",
            "evQ": p_idx.get(s["rel"], -1),
            "evDd": 0,
            "evConf": 95,
            "evTag": "Relocated",
            "evNote": s.get("relNote") or f"Relocated in {s['rel']}",
        }

    if rec and rec.get("u") and rec.get("f") and rec.get("s1") and len(rec["f"]) >= 6:
        f = [v / 1e4 for v in rec["f"]]
        s1 = [v / 1e4 for v in rec["s1"]]
        usual = sum(sorted(f)[-4:]) / 4.0
        if usual >= max(s["a"] * 0.40, 0.15):
            first_full = next((j for j, v in enumerate(f) if v >= 0.70 * usual), -1)
            if first_full >= 0:
                op_idx = [j for j in range(first_full, K) if f[j] >= 0.50 * usual]
                if len(op_idx) >= 3:
                    lh = op_idx[-1]
                    s1_base = med([s1[j] for j in op_idx])
                    if s1_base is not None and s1_base >= max(s["a"] * 0.30, 0.10):
                        f_op = [f[j] / usual for j in op_idx]
                        s1_op = [s1[j] / s1_base for j in op_idx]
                        fm, sm = med(f_op), med(s1_op)
                        stab = clamp(1.0 - 2.0 * (med([abs(x - fm) for x in f_op]) + med([abs(x - sm) for x in s1_op])), 0.0, 1.0)
                        size_s = clamp(math.log10(max(s["a"], 0.1) * 10.0) / 2.2, 0.0, 1.0)

                        if (
                            first_full < K - 3
                            and f[K - 2] < 0.15 * usual and f[K - 1] < 0.15 * usual
                            and s1[K - 2] < 0.35 * s1_base and s1[K - 1] < 0.35 * s1_base
                        ):
                            rem_q = min(lh + 1, K - 1)
                            opt_d = 1.0 - (f[K - 1] + f[K - 2]) / (2.0 * usual)
                            rad_d = 1.0 - (s1[K - 1] + s1[K - 2]) / (2.0 * s1_base)
                            conf = round(100 * (0.40 * min(opt_d, rad_d) + 0.25 * stab + 0.20 * min(1.0, (K - rem_q) / 4.0) + 0.15 * size_s))
                            ev = {
                                "evType": "rem",
                                "evQ": rem_q,
                                "evDd": 100,
                                "evConf": conf,
                                "evTag": "Removed",
                                "evNote": f"Array no longer detected from {periods[rem_q]} (confidence {conf}%)",
                            }
                        else:
                            if lh > first_full + 1:
                                dip_js = [j for j in range(first_full + 1, lh) if f[j] < 0.70 * usual and s1[j] < 0.70 * s1_base]
                                if len(dip_js) >= 2:
                                    min_j = min(dip_js, key=lambda j: f[j] / usual + s1[j] / s1_base)
                                    opt_d, rad_d = 1.0 - f[min_j] / usual, 1.0 - s1[min_j] / s1_base
                                    dur = 1
                                    for d in (-1, 1):
                                        kk = min_j + d
                                        while kk in dip_js:
                                            dur += 1
                                            kk += d
                                    if dur >= 2 and opt_d >= 0.50 and not (min(opt_d, rad_d) < 0.45 and stab < 0.55):
                                        start_j = min_j
                                        while (start_j - 1) in dip_js and (1.0 - f[start_j - 1] / usual) >= 0.60 * opt_d and (1.0 - s1[start_j - 1] / s1_base) >= 0.60 * rad_d:
                                            start_j -= 1
                                        agree = 1.0 - abs(opt_d - rad_d)
                                        conf = round(100 * (0.38 * min(opt_d, rad_d) + 0.22 * agree + 0.20 * stab + 0.10 * min(1.0, dur / 3.0) + 0.10 * size_s))
                                        dd = round(opt_d * 100)
                                        ev = {
                                            "evType": "dip",
                                            "evQ": start_j,
                                            "evDd": dd,
                                            "evConf": conf,
                                            "evTag": f"Damage / −{dd}% drop",
                                            "evNote": f"Mid-timeline optical & radar drop ({dd}% at {periods[start_j]}, confidence {conf}%)",
                                        }
                            if ev is None and K - first_full >= 6:
                                best = None
                                for t in range(first_full + 4, K - 1):
                                    pre_f, post_f = f[first_full:t], f[t:]
                                    pre_s1, post_s1 = s1[first_full:t], s1[t:]
                                    pf, qf, ps, qs = med(pre_f), med(post_f), med(pre_s1), med(post_s1)
                                    if pf < 0.70 * usual or ps < max(s["a"] * 0.30, 0.10):
                                        continue
                                    opt_d, rad_d = 1.0 - qf / pf, 1.0 - qs / ps
                                    if min(opt_d, rad_d) < 0.18 or max(opt_d, rad_d) < 0.25:
                                        continue
                                    pre_stab = clamp(1.0 - 2.0 * (med([abs(x / pf - 1.0) for x in pre_f]) + med([abs(x / ps - 1.0) for x in pre_s1])), 0.0, 1.0)
                                    if pre_stab < 0.75:
                                        continue
                                    cons = sum(1 for a_v, b_v in zip(post_f, post_s1) if a_v <= 0.85 * pf and b_v <= 0.85 * ps) / len(post_f)
                                    if cons < 0.75:
                                        continue
                                    sc = min(opt_d, rad_d) + 0.3 * max(opt_d, rad_d)
                                    if best is None or sc > best[0]:
                                        best = (sc, t, opt_d, rad_d, pre_stab, len(post_f))
                                if best:
                                    _, t, opt_d, rad_d, pre_stab, dur = best
                                    start_t = t
                                    pf0, ps0 = med(f[first_full:t]), med(s1[first_full:t])
                                    while start_t > first_full + 1 and f[start_t - 1] <= 0.85 * pf0 and s1[start_t - 1] <= 0.85 * ps0:
                                        start_t -= 1
                                    conf = round(100 * (0.35 * min(opt_d, rad_d) + 0.15 * max(opt_d, rad_d) + 0.25 * pre_stab + 0.15 * min(1.0, dur / 4.0) + 0.10 * size_s))
                                    dd = round(opt_d * 100)
                                    ev = {
                                        "evType": "dip",
                                        "evQ": start_t,
                                        "evDd": dd,
                                        "evConf": conf,
                                        "evTag": f"Step-down −{dd}%",
                                        "evNote": f"Sustained partial step-down from {periods[start_t]} (−{dd}%, confidence {conf}%)",
                                    }

    if sid in VERIFIED_MANUAL_EVENTS:
        ov = VERIFIED_MANUAL_EVENTS[sid]
        ev = {
            "evType": ov["evType"],
            "evQ": p_idx[ov["evQ_str"]],
            "evDd": ov["evDd"],
            "evConf": ov["evConf"],
            "evTag": ov["evTag"],
            "evNote": ov["evNote"],
        }
    return ev


def detect_new_candidates(s, rec, periods):
    """Detect all unflagged candidate events across 5 blind-spot buckets."""
    K = len(periods)
    if not rec or not rec.get("f") or len(rec["f"]) < 6:
        return None
    f = [v / 1e4 for v in rec["f"]]
    s1 = [v / 1e4 for v in (rec.get("s1") or [0] * K)]
    obs = rec.get("obs") or [100] * K
    s1u = bool(rec.get("u"))
    usual = sum(sorted(f)[-4:]) / 4.0
    if usual <= 0:
        return None
    first_full = next((j for j, v in enumerate(f) if v >= 0.70 * usual), -1)
    if first_full < 0:
        return None
    op_idx = [j for j in range(first_full, K) if f[j] >= 0.50 * usual]
    s1_base = med([s1[j] for j in op_idx]) if op_idx else 0.0

    matches = []  # (tier, cat, evType, evQ, sev_score, sort_key, tag_label, reason)

    # 1a. Short-lived removal (1-2 healthy Qs, then gone >=2Q in S2+S1)
    if s1u and 1 <= len(op_idx) <= 2 and first_full < K - 3 and s1_base and s1_base >= max(s["a"] * 0.30, 0.08):
        if f[K - 2] < 0.15 * usual and f[K - 1] < 0.15 * usual and s1[K - 2] < 0.35 * s1_base and s1[K - 1] < 0.35 * s1_base:
            ev_q = min(op_idx[-1] + 1, K - 1)
            od = 1.0 - (f[K - 1] + f[K - 2]) / (2.0 * usual)
            rd = 1.0 - (s1[K - 1] + s1[K - 2]) / (2.0 * s1_base)
            sev = round(min(od, rd) * 100)
            matches.append((
                1, "short_26q4", "rem", ev_q, sev, (1, -sev, -s["a"]),
                f"Short-lived removal ({len(op_idx)}Q active)",
                f"Active {len(op_idx)}Q ({periods[first_full]}), then optical −{round(od*100)}% & radar −{round(rd*100)}% over final ≥2Q (from {periods[ev_q]}).",
            ))

    # 1b. Recent 2026Q4 1Q dual-sensor drop
    if s1u and len(op_idx) >= 3 and s1_base and s1_base >= max(s["a"] * 0.30, 0.10):
        if f[K - 2] >= 0.50 * usual and s1[K - 2] >= 0.60 * s1_base and obs[K - 1] >= 50:
            if f[K - 1] < 0.50 * usual and s1[K - 1] < 0.65 * s1_base:
                od = 1.0 - f[K - 1] / usual
                rd = 1.0 - s1[K - 1] / s1_base
                sev = round(min(od, rd) * 100)
                matches.append((
                    1, "short_26q4", "rem", K - 1, sev, (1, -sev, -s["a"]),
                    f"2026 Q4 dual drop (−{round(od*100)}% / −{round(rd*100)}%)",
                    f"Too recent for ≥2Q rule: {periods[K-1]} clear-sky ({obs[K-1]}%) dropped −{round(od*100)}% optical and −{round(rd*100)}% radar.",
                ))

    # 2a. Relaxed 2Q mid-life dip (30-50% S2 & >=25% S1)
    if s1u and len(op_idx) >= 4 and s1_base and s1_base >= max(s["a"] * 0.30, 0.10):
        lh = op_idx[-1]
        djs = [j for j in range(first_full + 1, lh) if f[j] < 0.70 * usual and s1[j] < 0.75 * s1_base]
        for j in djs:
            if (j + 1) in djs:
                od = 1.0 - min(f[j], f[j + 1]) / usual
                rd = 1.0 - min(s1[j], s1[j + 1]) / s1_base
                sev = round((0.5 * (od + rd)) * 100)
                matches.append((
                    2, "relaxed_2q", "dip", j, sev, (2, -sev, -s["a"]),
                    f"Relaxed 2Q dip (−{round(od*100)}% / −{round(rd*100)}%)",
                    f"2+ consecutive quarters ({periods[j]}–{periods[j+1]}) with optical −{round(od*100)}% and radar −{round(rd*100)}% before recovering.",
                ))
                break

    # 2b. Relaxed partial step-down (10-25% dual-sensor on >=0.5 ha)
    if s1u and s["a"] >= 0.5 and len(op_idx) >= 4 and s1_base and s1_base >= s["a"] * 0.30 and K - first_full >= 6:
        best = None
        for t in range(first_full + 4, K - 1):
            pf, qf = med(f[first_full:t]), med(f[t:])
            ps, qs = med(s1[first_full:t]), med(s1[t:])
            if not pf or not ps or pf < 0.70 * usual or ps < s["a"] * 0.30:
                continue
            od, rd = 1.0 - qf / pf, 1.0 - qs / ps
            if min(od, rd) < 0.10 or max(od, rd) < 0.15:
                continue
            cons = sum(1 for a_v, b_v in zip(f[t:], s1[t:]) if a_v <= 0.90 * pf and b_v <= 0.90 * ps) / len(f[t:])
            if cons < 0.75:
                continue
            if best is None or min(od, rd) > best[0]:
                best = (min(od, rd), t, od, rd)
        if best:
            _, t, od, rd = best
            sev = round(min(od, rd) * 100)
            matches.append((
                2, "relaxed_2q", "dip", t, sev, (2, -sev, -s["a"]),
                f"Relaxed step −{round(od*100)}% / −{round(rd*100)}%",
                f"Sustained post-{periods[t]} median drop of −{round(od*100)}% optical & −{round(rd*100)}% radar across ≥75% of remaining quarters.",
            ))

    # 3. Large >=1 ha optical-only permanent step-downs (>=30% clear-sky S2 drop while S1 stays high)
    if s["a"] >= 1.0 and len(op_idx) >= 4 and K - first_full >= 6:
        for t in range(first_full + 4, K - 2):
            pre_c = [f[j] for j in range(first_full, t) if obs[j] >= 50]
            post_c = [f[j] for j in range(t, K) if obs[j] >= 50]
            if len(pre_c) < 4 or len(post_c) < 3:
                continue
            pf, qf = med(pre_c), med(post_c)
            if pf < 0.70 * usual:
                continue
            od = 1.0 - qf / pf
            if od >= 0.30 and all(v <= 0.75 * pf for v in post_c):
                ps, qs = med(s1[first_full:t]), med(s1[t:])
                rd = (1.0 - qs / ps) if ps else 0.0
                if rd < 0.18:
                    sev = round(od * 100)
                    matches.append((
                        3, "opt_only", "dip", t, sev, (3, -sev, -s["a"]),
                        f"Optical-only step −{sev}% (S1 high)",
                        f"Clear-sky optical dropped −{sev}% from {periods[t]} while radar stayed elevated (−{max(0, round(rd*100))}%): check for wreckage vs. dry/turbid pond.",
                    ))
                    break

    # 3b. Any-size clear-sky optical permanent step-down (>=35% drop across >=3 clear-sky Qs after >=4 stable clear Qs)
    if not any(m[1] == "opt_only" for m in matches) and usual >= max(s["a"] * 0.30, 0.08) and K - first_full >= 7:
        best_sd = None
        for t in range(first_full + 4, K - 2):
            pre_c = [f[j] for j in range(first_full, t) if obs[j] >= 80]
            post_c = [f[j] for j in range(t, K) if obs[j] >= 80]
            if len(pre_c) < 4 or len(post_c) < 3:
                continue
            pm, qm = med(pre_c), med(post_c)
            if pm < 0.65 * usual:
                continue
            od = 1.0 - qm / pm
            if od < 0.35:
                continue
            pre_mad = med([abs(x / pm - 1.0) for x in pre_c])
            if pre_mad > 0.12:
                continue
            cons = sum(1 for x in post_c if x <= 0.75 * pm) / len(post_c)
            if cons >= 0.85 and (best_sd is None or od > best_sd[0]):
                best_sd = (od, t, len(post_c))
        if best_sd:
            od, t, post_n = best_sd
            pm = med([f[j] for j in range(first_full, t) if obs[j] >= 80])
            while t > first_full + 4 and (obs[t - 1] < 80 or f[t - 1] <= 0.75 * pm):
                if obs[t - 1] >= 80 and f[t - 1] > 0.75 * pm:
                    break
                if obs[t - 1] < 80:
                    break
                t -= 1
            sev = round(od * 100)
            matches.append((
                3, "opt_only", "dip", t, sev, (3, -sev, -s["a"]),
                f"Clear-sky optical step −{sev}% ({post_n}Q)",
                f"Clear-sky optical dropped −{sev}% from {periods[t]} across ≥{post_n} clear-sky quarters after a stable baseline.",
            ))

    # 4. Small (<0.20 ha or usual <0.15 ha) sustained optical removals (>=3Q healthy, last 3Q clear-sky <15%)
    if (not s1u or usual < 0.15) and len(op_idx) >= 3 and first_full < K - 4:
        if all(f[j] < 0.15 * usual and obs[j] >= 50 for j in range(K - 3, K)):
            ev_q = min(op_idx[-1] + 1, K - 1)
            sev = min(100, round(len(op_idx) * 5))
            matches.append((
                4, "small_rem", "rem", ev_q, 100, (4, -s["a"], -len(op_idx)),
                f"Small-site removal ({len(op_idx)}Q active)",
                f"Small array (<0.2 ha radar cutoff): active {len(op_idx)}Q (until {periods[op_idx[-1]]}), then <15% clear-sky optical for final ≥3Q.",
            ))

    # 5. Single-quarter mid-life dips (exact figure_dual_sensor_validation.py dip_1q rule)
    if s1u and usual >= max(s["a"] * 0.40, 0.15) and len(op_idx) >= 3:
        lh = op_idx[-1]
        if s1_base and s1_base >= max(s["a"] * 0.30, 0.10) and lh > first_full + 1:
            f_op = [f[j] / usual for j in op_idx]
            s1_op = [s1[j] / s1_base for j in op_idx]
            fm, sm = med(f_op), med(s1_op)
            stab = clamp(1.0 - 2.0 * (med([abs(x - fm) for x in f_op]) + med([abs(x - sm) for x in s1_op])), 0.0, 1.0)
            dip_js = [j for j in range(first_full + 1, lh) if f[j] < 0.70 * usual and s1[j] < 0.70 * s1_base]
            if dip_js:
                min_j = min(dip_js, key=lambda j: f[j] / usual + s1[j] / s1_base)
                od, rd = 1.0 - f[min_j] / usual, 1.0 - s1[min_j] / s1_base
                dur = 1
                for d in (-1, 1):
                    kk = min_j + d
                    while kk in dip_js:
                        dur += 1
                        kk += d
                if dur == 1 and not (min(od, rd) < 0.45 and stab < 0.55):
                    sev = round(min(od, rd) * 100)
                    matches.append((
                        5, "dip_1q", "dip", min_j, sev, (5, -sev, -s["a"]),
                        f"1Q dual dip ({periods[min_j]}: −{round(od*100)}% / −{round(rd*100)}%)",
                        f"Single-quarter drop at {periods[min_j]} (−{round(od*100)}% optical, −{round(rd*100)}% radar): fast repair vs. seasonal ice/glare.",
                    ))

    # 6. Radar-only drops (S1 removal or post-build Plover Cove-style S1 mid-life drop)
    a_min = max(s["a"], 1e-6)
    s1_hi_js = [j for j in range(K) if s1[j] >= max(0.60 * a_min, 0.04)]
    if len(s1_hi_js) >= 3 and s1_hi_js[0] < K - 3 and s1_hi_js[-1] <= K - 3:
        s1_hi = med([s1[j] for j in s1_hi_js])
        if s1[K - 1] < 0.20 * s1_hi and s1[K - 2] < 0.20 * s1_hi and (max(f) >= 0.15 * a_min or (s1u and len(s1_hi_js) >= 4)):
            ev_q = min(s1_hi_js[-1] + 1, K - 1)
            rd = 1.0 - (s1[K - 1] + s1[K - 2]) / (2.0 * s1_hi)
            sev = round(rd * 100)
            matches.append((
                2, "radar_only", "rem", ev_q, sev, (2, -sev, -s["a"]),
                f"Radar-only removal (−{sev}% S1)",
                f"Sentinel-1 backscatter held ≥60% for {len(s1_hi_js)}Q through {periods[s1_hi_js[-1]]}, then dropped −{sev}% over final ≥2Q from {periods[ev_q]}.",
            ))
    if not any(m[1] == "radar_only" for m in matches):
        for j in range(first_full + 2, K - 2):
            if s1[j] < 0.20 * a_min and s1[j - 1] >= 0.75 * a_min and s1[j - 2] >= 0.75 * a_min:
                rec_j = next((k for k in range(j + 1, min(K, j + 4)) if s1[k] >= 0.75 * a_min), -1)
                if rec_j > 0:
                    rd = 1.0 - s1[j] / a_min
                    sev = round(rd * 100)
                    matches.append((
                        3, "radar_only", "dip", j, sev, (3, -sev, -s["a"]),
                        f"Radar-only dip ({periods[j]}: −{sev}% S1)",
                        f"Sentinel-1 dropped to {round(100*s1[j]/a_min)}% at {periods[j]} between ≥75% shoulders and recovered by {periods[rec_j]}.",
                    ))
                    break

    if not matches:
        return None
    matches.sort(key=lambda m: m[5])
    primary = matches[0]
    all_cats = []
    for m in matches:
        if m[1] not in all_cats:
            all_cats.append(m[1])
    return {
        "cat": primary[1],
        "cats": all_cats,
        "evType": primary[2],
        "evQ": primary[3],
        "evDd": primary[4],
        "sortKey": primary[5],
        "evTag": primary[6],
        "evReason": " | ".join(m[7] for m in matches),
    }


LAST_CV_AUC = 0.0


def score_all_systems(systems, by_ts, periods, known_ids):
    """5-fold stratified CV logistic regression trained on the verified events."""
    K = len(periods)
    feat_rows, ids_all, y_all, meta_all = [], [], [], []
    for s in systems:
        sid = s["id"]
        rec = by_ts.get(sid)
        if not rec or not rec.get("f") or len(rec["f"]) < 6:
            continue
        a = max(s["a"], 1e-6)
        f = np.array(rec["f"], dtype=float) / 1e4
        s1 = np.array(rec.get("s1") or [0] * K, dtype=float) / 1e4
        obs = np.array(rec.get("obs") or [100] * K, dtype=float)

        usual = float(np.mean(np.sort(f)[-4:]))
        if usual <= 1e-6:
            continue
        ff = int(np.argmax(f >= 0.65 * usual))
        if f[ff] < 0.65 * usual or ff >= K - 2:
            continue

        post_f = f[ff:] / usual
        post_obs = obs[ff:]
        op_mask = post_f >= 0.50
        s1_base = float(np.median(s1[ff:][op_mask])) if np.any(op_mask) else float(np.max(s1[ff:]))
        s1_base = max(s1_base, 1e-6)
        post_s1 = s1[ff:] / s1_base
        has_s1 = (float(np.median(s1[ff:][op_mask])) if np.any(op_mask) else 0.0) >= 0.25 * a

        clr = post_obs >= 80
        end2_opt_drop = 1.0 - float(np.mean(post_f[-2:]))
        end1_opt_drop = 1.0 - float(post_f[-1])
        end2_s1_drop = (1.0 - float(np.mean(post_s1[-2:]))) if has_s1 else 0.0
        end1_s1_drop = (1.0 - float(post_s1[-1])) if has_s1 else 0.0
        max_clr_opt_drop = float(np.max(1.0 - post_f[clr])) if np.any(clr) else 0.0
        n_clr_zero = float(np.sum((post_f < 0.20) & clr))
        max_consec_zero, cur = 0, 0
        for v, o in zip(post_f, post_obs):
            if o >= 80 and v < 0.20:
                cur += 1
                max_consec_zero = max(max_consec_zero, cur)
            elif o >= 50:
                cur = 0
        joint_drops = np.minimum(1.0 - post_f, 1.0 - post_s1) if has_s1 else np.zeros_like(post_f)
        max_joint_drop = float(np.max(joint_drops[clr])) if np.any(clr) else 0.0

        best_opt_step, best_joint_step, best_step_t = 0.0, 0.0, ff
        if len(post_f) >= 6:
            for t in range(3, len(post_f) - 1):
                pf = post_f[:t][post_obs[:t] >= 80]
                qf = post_f[t:][post_obs[t:] >= 80]
                if len(pf) >= 3 and len(qf) >= 2:
                    pm, qm = float(np.median(pf)), float(np.median(qf))
                    if pm >= 0.65:
                        od = 1.0 - qm / pm
                        if od > best_opt_step:
                            best_opt_step = od
                            st_local = t
                            while st_local > 3 and post_obs[st_local - 1] >= 80 and post_f[st_local - 1] <= 0.80 * pm:
                                st_local -= 1
                            best_step_t = ff + st_local
                        if has_s1:
                            ps = float(np.median(post_s1[:t]))
                            qs = float(np.median(post_s1[t:]))
                            if ps >= 0.65:
                                jd = min(od, 1.0 - qs / ps)
                                if jd > best_joint_step:
                                    best_joint_step = jd

        act = post_f[op_mask & clr]
        opt_stab = max(0.0, 1.0 - 2.0 * float(np.median(np.abs(act - np.median(act))))) if len(act) >= 3 else 0.0
        max_s1_drop = float(np.max(1.0 - post_s1)) if has_s1 else 0.0

        # Compute fallback event metadata if model selects an unseen system without a hard rule
        if end2_opt_drop >= 0.65 or end2_s1_drop >= 0.65:
            ev_type = "rem"
            if end2_s1_drop >= 0.65 and end2_opt_drop < 0.65:
                la = max((j for j in range(ff, K) if s1[j] >= 0.50 * s1_base), default=ff)
            elif has_s1 and end2_s1_drop >= 0.65:
                la = max((j for j in range(ff, K) if f[j] >= 0.50 * usual or (obs[j] < 50 and s1[j] >= 0.50 * s1_base)), default=ff)
            else:
                la = max((j for j in range(ff, K) if f[j] >= 0.50 * usual), default=ff)
            ev_q = min(la + 1, K - 1)
            while has_s1 and ev_q < K - 1 and obs[ev_q] == 0 and s1[ev_q] >= 0.70 * s1_base:
                ev_q += 1
            ev_dd = round(max(end2_opt_drop, end2_s1_drop) * 100)
            ev_tag = f"Model removal (−{ev_dd}%)"
            ev_reason = f"45-event model score flags sustained removal from {periods[ev_q]} (end drop {round(end2_opt_drop*100)}% optical / {round(end2_s1_drop*100)}% radar)."
        elif best_opt_step >= 0.30:
            ev_type = "dip"
            ev_q = best_step_t
            ev_dd = round(best_opt_step * 100)
            ev_tag = f"Model step-down (−{ev_dd}%)"
            ev_reason = f"45-event model score flags −{ev_dd}% clear-sky step-down starting {periods[ev_q]} (joint step −{round(best_joint_step*100)}%)."
        else:
            clr_indices = [j for j in range(ff, K) if obs[j] >= 80]
            worst_j = min(clr_indices, key=lambda j: f[j]) if clr_indices else int(np.argmin(f[ff:]) + ff)
            ev_type = "dip"
            ev_q = worst_j
            ev_dd = round(max_clr_opt_drop * 100)
            ev_tag = f"Model drop (−{ev_dd}%)"
            ev_reason = f"45-event model score flags −{ev_dd}% clear-sky drop around {periods[ev_q]}."

        feat_rows.append([
            end2_opt_drop, end1_opt_drop, end2_s1_drop, end1_s1_drop,
            max_clr_opt_drop, min(n_clr_zero, 10.0) / 10.0, min(max_consec_zero, 6.0) / 6.0,
            max_joint_drop, best_opt_step, best_joint_step, opt_stab, max_s1_drop,
            math.log10(max(a, 0.02)),
        ])
        ids_all.append(sid)
        y_all.append(1 if sid in known_ids else 0)
        meta_all.append({
            "evType": ev_type,
            "evQ": int(ev_q),
            "evDd": int(ev_dd),
            "evTag": ev_tag,
            "evReason": ev_reason,
        })

    X = np.array(feat_rows, dtype=float)
    y = np.array(y_all, dtype=float)
    mu, sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    Xs = (X - mu) / sd

    def fit_logreg(Xtr, ytr, l2=3.0, pos_w=8.0):
        w = np.zeros(Xtr.shape[1] + 1)
        Xa = np.column_stack([np.ones(len(Xtr)), Xtr])
        sw = np.where(ytr > 0.5, pos_w, 1.0)
        reg = np.diag(np.r_[0.0, np.ones(Xtr.shape[1])])
        for _ in range(300):
            z = np.clip(Xa @ w, -20.0, 20.0)
            p = 1.0 / (1.0 + np.exp(-z))
            g = Xa.T @ (sw * (p - ytr)) + l2 * np.r_[0.0, w[1:]]
            H = (Xa.T * (sw * p * (1.0 - p))) @ Xa + l2 * reg
            step = np.linalg.solve(H + 1e-6 * np.eye(len(w)), g)
            w -= step
            if np.max(np.abs(step)) < 1e-6:
                break
        return w

    pos_idx = np.where(y == 1)[0]
    neg_idx = np.where(y == 0)[0]
    oof = np.zeros(len(y))
    for fold in range(5):
        val = np.r_[pos_idx[fold::5], neg_idx[fold::5]]
        tr = np.setdiff1d(np.arange(len(y)), val)
        w = fit_logreg(Xs[tr], y[tr])
        z = np.clip(np.column_stack([np.ones(len(val)), Xs[val]]) @ w, -20.0, 20.0)
        oof[val] = 1.0 / (1.0 + np.exp(-z))

    pos_s, neg_s = oof[y == 1], oof[y == 0]
    cv_auc = float(np.mean(pos_s[:, None] > neg_s[None, :]) + 0.5 * np.mean(pos_s[:, None] == neg_s[None, :]))
    scores_by_id = {sid: float(p) for sid, p in zip(ids_all, oof)}
    top_meta_by_id = {sid: m for sid, m in zip(ids_all, meta_all)}
    return scores_by_id, cv_auc, top_meta_by_id


def build_data():
    global LAST_CV_AUC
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

    known_map = {}
    for s in systems:
        sid = s["id"]
        kev = detect_known_event(s, by_ts.get(sid), periods, p_idx)
        if kev:
            known_map[sid] = kev
    known_ids = set(known_map.keys())

    scores_by_id, cv_auc, top_meta_by_id = score_all_systems(systems, by_ts, periods, known_ids)
    LAST_CV_AUC = cv_auc
    unseen_ranked = sorted(
        [sid for sid in scores_by_id if sid not in known_ids and sid not in EXCLUDED_FP_IDS],
        key=lambda sid: (-scores_by_id[sid], sid),
    )
    model_top_ids = {sid for sid in unseen_ranked[:35] if scores_by_id[sid] >= 0.15}

    selected = []
    needed_wk = set()
    needed_nb = set()

    for s in systems:
        sid = s["id"]
        rec = by_ts.get(sid)
        known_ev = known_map.get(sid)
        if sid in EXCLUDED_FP_IDS and not known_ev:
            continue
        cand_ev = None if known_ev else detect_new_candidates(s, rec, periods)
        if not known_ev and not cand_ev and sid not in model_top_ids:
            continue
        mp = round(scores_by_id.get(sid, 0.0), 3)
        if not known_ev and sid in model_top_ids:
            if cand_ev is None:
                m = top_meta_by_id[sid]
                cand_ev = {
                    "cat": "model_top",
                    "cats": ["model_top"],
                    "evType": m["evType"],
                    "evQ": m["evQ"],
                    "evDd": m["evDd"],
                    "sortKey": (0, -mp, -s["a"]),
                    "evTag": m["evTag"],
                    "evReason": m["evReason"],
                }
            else:
                if "model_top" not in cand_ev["cats"]:
                    cand_ev["cats"] = ["model_top"] + cand_ev["cats"]
                cand_ev["sortKey"] = (0, -mp, -s["a"])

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
                needed_nb.add(oid)

        wk = water_of.get(sid, "")
        if wk:
            needed_wk.add(wk)

        bs = s.get("bs") or ""
        bh = s.get("bh") or ""
        bq = s.get("bq")
        dc_mw = s.get("dc") if s.get("dc") is not None else (s.get("cap") or s.get("est") or 0)

        item = {
            "id": sid,
            "name": s.get("name") or sid,
            "cn": s.get("cn") or "",
            "rg": s.get("rg") or "",
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "a": round(s["a"], 3),
            "dc": round(dc_mw, 2),
            "osm": s.get("osm") or "",
            "bs": bs,
            "bh": bh,
            "bq": bq if bq is not None else -1,
            "iBs": p_idx.get(bs, -1),
            "iBh": p_idx.get(bh, -1),
            "ms": 1 if s.get("ms") else 0,
            "s1u": s1u,
            "s1m": s1_gaps.get(sid, []),
            "f": f,
            "d": diffs,
            "s1": s1,
            "obs": obs,
            "wk": wk,
            "nb": nb,
            "modelP": mp,
            "poly": extract_rings(geom[sid], max_pts=80),
        }

        if known_ev:
            item.update({
                "cat": "known",
                "cats": ["known"],
                "isKnown": 1,
                "evType": known_ev["evType"],
                "evQ": known_ev["evQ"],
                "evDd": known_ev["evDd"],
                "evTag": known_ev["evTag"],
                "evReason": known_ev["evNote"],
                "sortKey": (99, -known_ev["evConf"], -dc_mw),
            })
        else:
            item.update({
                "cat": cand_ev["cat"],
                "cats": cand_ev["cats"],
                "isKnown": 0,
                "evType": cand_ev["evType"],
                "evQ": cand_ev["evQ"],
                "evDd": cand_ev["evDd"],
                "evTag": cand_ev["evTag"],
                "evReason": cand_ev["evReason"],
                "sortKey": cand_ev["sortKey"],
            })
        selected.append(item)

    selected.sort(key=lambda r: r["sortKey"])
    for r in selected:
        del r["sortKey"]

    sys_by_id = {s["id"]: s for s in systems}
    sel_ids = {r["id"] for r in selected}
    nearby_geom = {}
    for oid in needed_nb:
        if oid not in sel_ids and oid in geom and oid in sys_by_id:
            osys = sys_by_id[oid]
            nearby_geom[oid] = {
                "name": osys.get("name") or oid,
                "a": round(osys["a"], 3),
                "poly": extract_rings(geom[oid], max_pts=60),
            }

    water_sets = {
        wk: [ring for w in water_sets_raw[wk] for ring in extract_rings(w["g"], max_pts=80)]
        for wk in needed_wk
        if wk in water_sets_raw
    }
    return periods, selected, water_sets, nearby_geom


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Atlas v13 · Event Hunter (Damage, Removals &amp; Relocations)</title>
<style>
:root{
  --bg:#f4f6f9;--card:#ffffff;--ink:#0f172a;--muted:#475569;--dim:#64748b;--line:#e2e8f0;
  --blue:#1d6fa5;--teal:#0f766e;--amber:#d97706;--red:#dc2626;--green:#15803d;--violet:#7c3aed;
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
.spacer{flex:1}
.btn{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:5px 10px;border-radius:7px;font-size:12px;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:4px;line-height:1.2}
.btn:hover{background:#f1f5f9;border-color:#cbd5e1}
.btn:disabled{opacity:.45;cursor:default;pointer-events:none}
.btn-xs{padding:3px 8px;font-size:11.5px;border-radius:6px}
.btn-2xs{padding:3px 8px;font-size:11px;border-radius:6px;font-weight:600}
.btn-primary{background:var(--blue);border-color:var(--blue);color:#fff}
.btn-primary:hover{background:#165a87}
.btn-danger{color:#b91c1c;border-color:#fecaca;background:#fff}
.btn-danger:hover{background:#fef2f2}
.ctrl{padding:5px 8px;border:1px solid var(--line);border-radius:6px;font-size:12px;background:#fff;color:var(--ink)}
.chk-lbl{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none}

.tabs{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.tab{border:1px solid var(--line);background:#f8fafc;color:var(--muted);padding:4px 10px;border-radius:99px;font-size:11.5px;cursor:pointer;display:inline-flex;align-items:center;gap:5px}
.tab:hover{border-color:#cbd5e1;color:var(--ink)}
.tab.known{border-color:#fde68a;background:#fffbeb;color:#92400e}
.tab.on{background:var(--ink);color:#fff;border-color:var(--ink)}
.tab .cnt{opacity:.78;font-family:var(--mono);font-size:10.5px}
.legend-bar{display:flex;gap:10px;align-items:center;font-size:11px;color:var(--muted);flex-wrap:wrap}
.legend-bar span{display:inline-flex;align-items:center;gap:4px}
.sw{display:inline-block;width:10px;height:8px;border-radius:2px}
.ln{display:inline-block;width:12px;height:0;border-top:2px solid}

.grid-wrap{padding:16px 18px}
.grid{display:grid;gap:14px;grid-template-columns:minmax(0,1fr);max-width:1220px;margin:0 auto}
.grid.c2{grid-template-columns:repeat(2,minmax(0,1fr));max-width:none}
@media(max-width:1120px){.grid.c2{grid-template-columns:minmax(0,1fr)}}

.card{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:13px 15px;display:flex;flex-direction:column;gap:9px}
.card.t-rem{border-color:#fda4af;background:#fff1f2}
.card.t-dmg{border-color:#fcd34d;background:#fffbeb}
.card.t-tmp{border-color:#93c5fd;background:#eff6ff}
.card.t-rel{border-color:#c4b5fd;background:#f5f3ff}
.card.t-fp{border-color:#cbd5e1;background:#f8fafc;opacity:.82}
.c-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.c-title{font-size:14.5px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.c-sub{font-size:12px;color:var(--muted);display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:3px}
.c-actions{display:flex;gap:4px;flex-shrink:0;align-items:center}

.cat-pill{font-size:10.5px;font-weight:700;padding:1px 7px;border-radius:99px;background:#e2e8f0;color:#1e293b}
.cat-pill.model_top{background:#dbeafe;color:#1e40af}
.cat-pill.short_26q4{background:#ffe4e6;color:#9f1239}
.cat-pill.relaxed_2q{background:#fef3c7;color:#92400e}
.cat-pill.opt_only{background:#ede9fe;color:#5b21b6}
.cat-pill.radar_only{background:#cffafe;color:#155e75}
.cat-pill.small_rem{background:#e0f2fe;color:#075985}
.cat-pill.dip_1q{background:#f1f5f9;color:#334155}
.cat-pill.known{background:#dcfce7;color:#166534}
.model-pill{font-size:10.5px;font-weight:700;padding:1px 7px;border-radius:99px;background:#dcfce7;color:#166534;font-family:var(--mono)}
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
.ev-reason{font-size:11.5px;color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:7px;padding:5px 8px}
.ev-reason.rem{color:#9f1239;background:#fff1f2;border-color:#fecdd3}
.ev-reason.rel{color:#5b21b6;background:#f5f3ff;border-color:#ddd6fe}
.ev-reason.known{color:#166534;background:#f0fdf4;border-color:#bbf7d0}

.svg-box svg{width:100%;height:auto;display:block}
.q-hit{fill:transparent;cursor:pointer}
.q-hit:hover{fill:rgba(29,111,165,.10)}

.triage-bar{display:flex;align-items:center;gap:5px;flex-wrap:wrap;padding:6px 8px;background:#f8fafc;border:1px solid var(--line);border-radius:7px}
.v-btn{border:1px solid #cbd5e1;background:#fff;color:var(--ink);padding:3px 8px;border-radius:6px;font-size:11px;font-weight:600;cursor:pointer}
.v-btn:hover{background:#f1f5f9}
.v-btn.on-rem{background:#e11d48;border-color:#e11d48;color:#fff}
.v-btn.on-dmg{background:#d97706;border-color:#d97706;color:#fff}
.v-btn.on-tmp{background:#1d6fa5;border-color:#1d6fa5;color:#fff}
.v-btn.on-rel{background:#7c3aed;border-color:#7c3aed;color:#fff}
.v-btn.on-fp{background:#475569;border-color:#475569;color:#fff}
.q-sel{padding:3px 6px;border:1px solid #cbd5e1;border-radius:6px;font-size:11px;font-family:var(--mono);background:#fff;color:var(--ink)}
.f-note{flex:1;min-width:150px;font-size:11.5px;padding:4px 7px;border:1px solid #cbd5e1;border-radius:6px;background:#fff;color:var(--ink)}

.s2-bar{display:flex;align-items:center;gap:5px;flex-wrap:wrap;padding-top:5px;border-top:1px solid #f1f5f9}
.s2-btn{font-size:11.5px;padding:3px 8px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;color:var(--blue);text-decoration:none;font-weight:600;white-space:nowrap}
.s2-btn:hover{background:#eff6ff;border-color:#93c5fd}
.s2-btn.ev{border-color:#f59e0b;background:#fffbeb;color:#92400e}
.scrub-group{display:inline-flex;align-items:center;border:1px solid #cbd5e1;border-radius:6px;overflow:hidden;background:#f8fafc}
.scrub-step{border:0;background:transparent;color:var(--ink);padding:3px 7px;font-size:12px;font-weight:700;cursor:pointer}
.scrub-step:hover{background:#e2e8f0}
.scrub-link{border-left:1px solid #e2e8f0;border-right:1px solid #e2e8f0;padding:3px 8px;font-size:11px;font-family:var(--mono);font-weight:600;color:var(--blue);text-decoration:none;white-space:nowrap}
.scrub-link:hover{background:#eff6ff}
.s2-meta{margin-left:auto;display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:11px;color:#64748b}
.s2-meta a{color:var(--blue);text-decoration:none}
.s2-meta a:hover{text-decoration:underline}
.sid-copy{border:0;background:none;padding:0;font:inherit;color:#94a3b8;cursor:pointer}
.sid-copy:hover{color:var(--ink);text-decoration:underline}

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
.q-link.is-ev{background:#ffe4e6;border-color:#fb7185;color:#9f1239;font-weight:700}
</style>
</head>
<body>
<header>
  <div class="h-row">
    <h1>Atlas v13 · Event Hunter</h1>
    <div class="stats" id="stats"></div>
    <div class="spacer"></div>
    <input id="search" class="ctrl" type="search" placeholder="Search name, country, ID…" style="width:175px">
    <select id="countrySel" class="ctrl" aria-label="Country"></select>
    <label class="chk-lbl"><input type="checkbox" id="chkHideTriaged">Hide triaged</label>
    <select id="baseSel" class="ctrl" aria-label="Basemap">
      <option value="sat" selected>Basemap: Satellite</option>
      <option value="light">Basemap: Light</option>
      <option value="dark">Basemap: Dark</option>
    </select>
    <select id="colsSel" class="ctrl" aria-label="Columns">
      <option value="c1" selected>1 col</option>
      <option value="c2">2 cols</option>
    </select>
    <button class="btn btn-primary" id="btnExport" type="button">Export CSV</button>
    <button class="btn" id="btnImport" type="button">Import CSV</button>
    <input id="fileImport" type="file" accept=".csv,text/csv" hidden>
    <button class="btn btn-danger" id="btnClear" type="button">Clear triage</button>
  </div>
  <div class="h-row" style="justify-content:space-between">
    <div class="tabs" id="tabs"></div>
    <div class="legend-bar">
      <span><i class="sw" style="background:#facc15;border:1px solid #0f172a"></i>Target</span>
      <span><i class="ln" style="border-color:#fb7185;border-top-style:dashed"></i>Nearby FPV</span>
      <span><i class="sw" style="background:#0f766e"></i>S2 Optical</span>
      <span><i class="ln" style="border-color:#1d6fa5"></i>S1 Radar (≥0.2 ha)</span>
      <span><i class="ln" style="border-color:#60a5fa;border-top-style:dashed"></i>S1 (&lt;0.2 ha)</span>
      <span><i class="sw" style="background:rgba(217,119,6,.35)"></i>Candidate Q</span>
    </div>
  </div>
</header>
<main class="grid-wrap">
  <div class="grid" id="grid"></div>
</main>

<div class="modal-backdrop" id="modalBackdrop" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
  <div class="modal" id="modal"></div>
</div>

<script>
const PERIODS = __PERIODS__;
const RECORDS = __RECORDS__;
const WATER_SETS = __WATER_SETS__;
const NEARBY_GEOM = __NEARBY_GEOM__;
for (const r of RECORDS) {
  const s2 = r.f.slice();
  if (r.d) for (const [j, v] of r.d) s2[j] = v;
  r.s2 = s2;
  r.s1mSet = new Set(r.s1m || []);
}
const BY_ID = Object.fromEntries(RECORDS.map(r => [r.id, r]));
const STORAGE_KEY = 'fpv_v13_event_hunter_v1';

const TABS = [
  ['model_top', 'Model-ranked top'],
  ['all_new', 'All new candidates'],
  ['short_26q4', 'Short-lived & 2026Q4'],
  ['relaxed_2q', 'Relaxed 2Q & step-downs'],
  ['opt_only', 'Optical-only & step-downs'],
  ['radar_only', 'Radar-only drops'],
  ['small_rem', 'Small <0.2 ha removals'],
  ['dip_1q', 'Single-Q dips'],
  ['known', 'Known 45 events'],
  ['triaged', 'My triage'],
];
const CAT_LABELS = {
  model_top: '45-event model',
  short_26q4: 'Short-lived / 2026Q4',
  relaxed_2q: 'Relaxed 2Q / step-down',
  opt_only: 'Optical-only drop',
  radar_only: 'Radar-only drop',
  small_rem: 'Small <0.2 ha removal',
  dip_1q: 'Single-Q dip',
  known: 'Verified Atlas v13',
};
const VERDICTS = [
  ['rem', 'Removal'],
  ['dmg', 'Damage / partial'],
  ['tmp', 'Temp. removed'],
  ['rel', 'Relocation'],
  ['fp', 'False positive'],
];

let triageMap = {};
try { triageMap = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch {}
let activeTab = 'model_top', country = '', query = '', hideTriaged = false, basemap = 'sat', colsCls = 'c1';
let modalId = null;
const mapZoomOff = {};
const scrubQ = {};

function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(triageMap)); }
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

function getScrubIdx(r) {
  if (r.id in scrubQ) return scrubQ[r.id];
  return (r.evQ >= 0 && r.evQ < PERIODS.length) ? r.evQ : (PERIODS.length - 1);
}

function isTriaged(r) {
  const t = triageMap[r.id];
  return !!(t && (t.verdict || (t.note && t.note.trim())));
}

function baseRecords() {
  const q = query.trim().toLowerCase();
  return RECORDS.filter(r => {
    if (country && (r.cn || 'Unknown') !== country) return false;
    if (q && !(r.name.toLowerCase().includes(q) || r.cn.toLowerCase().includes(q) || r.id.toLowerCase().includes(q) || r.evTag.toLowerCase().includes(q))) return false;
    return true;
  });
}

function filteredRecords() {
  const out = baseRecords().filter(r => {
    if (hideTriaged && activeTab !== 'triaged' && isTriaged(r)) return false;
    if (activeTab === 'all_new') return !r.isKnown;
    if (activeTab === 'known') return !!r.isKnown;
    if (activeTab === 'triaged') return isTriaged(r);
    return (r.cats || [r.cat]).includes(activeTab);
  });
  if (activeTab === 'model_top') {
    out.sort((a, b) => (b.modelP || 0) - (a.modelP || 0) || b.a - a.a);
  }
  return out;
}

function initCountries() {
  const counts = {};
  for (const r of RECORDS) counts[r.cn || 'Unknown'] = (counts[r.cn || 'Unknown'] || 0) + 1;
  const list = Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  document.getElementById('countrySel').innerHTML =
    `<option value="">All countries (${RECORDS.length})</option>` +
    list.map(([cn, n]) => `<option value="${esc(cn)}">${esc(cn)} (${n})</option>`).join('');
}

function renderHeaderStats(shownCount) {
  const base = baseRecords();
  const c = {};
  for (const [k] of TABS) c[k] = 0;
  for (const r of base) {
    if (!r.isKnown) c.all_new++;
    else c.known++;
    for (const ct of (r.cats || [r.cat])) {
      if (ct in c && ct !== 'known') c[ct]++;
    }
    if (isTriaged(r)) c.triaged++;
  }
  document.getElementById('tabs').innerHTML = TABS.map(([k, lbl]) => {
    const cls = ['tab', k === 'known' ? 'known' : '', activeTab === k ? 'on' : ''].filter(Boolean).join(' ');
    return `<button class="${cls}" data-tab="${k}" type="button">${lbl} <span class="cnt">(${c[k]})</span></button>`;
  }).join('');

  const allT = Object.values(triageMap).filter(x => x && x.verdict);
  const confirmed = allT.filter(x => x.verdict !== 'fp').length;
  const fps = allT.filter(x => x.verdict === 'fp').length;
  const newCnt = RECORDS.filter(r => !r.isKnown).length;
  document.getElementById('stats').innerHTML =
    `<span><b>${shownCount}</b> shown</span>` +
    `<span>·</span><span><b>${newCnt}</b> new candidates</span>` +
    (confirmed ? `<span>·</span><span><b style="color:#15803d">${confirmed}</b> confirmed</span>` : '') +
    (fps ? `<span>·</span><span><b style="color:#64748b">${fps}</b> false pos.</span>` : '');
}

/* Web Mercator Locator Map */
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
  if (basemap === 'sat') {
    const tx0 = Math.floor(ox / 256), tx1 = Math.floor((ox + W) / 256);
    const ty0 = Math.max(0, Math.floor(oy / 256)), ty1 = Math.min(nTiles - 1, Math.floor((oy + H) / 256));
    for (let tx = tx0; tx <= tx1; tx++) {
      const txW = ((tx % nTiles) + nTiles) % nTiles;
      for (let ty = ty0; ty <= ty1; ty++) {
        tilesSvg += `<image href="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${ty}/${txW}" x="${(tx * 256 - ox).toFixed(1)}" y="${(ty * 256 - oy).toFixed(1)}" width="256" height="256" preserveAspectRatio="none"/>`;
      }
    }
  }
  const bgCol = basemap === 'light' ? '#eef2f6' : (basemap === 'sat' ? '#1e293b' : '#0f172a');
  const wStroke = basemap === 'light' ? '#0284c7' : '#38bdf8';
  const wFill = basemap === 'sat' ? 'rgba(56,189,248,0.08)' : (basemap === 'light' ? 'rgba(56,189,248,0.22)' : 'rgba(56,189,248,0.18)');
  const tStroke = basemap === 'light' ? '#b45309' : '#facc15';
  const tOutline = basemap === 'light' ? '#ffffff' : '#0f172a';

  let waterSvg = '';
  const wRings = r.wk ? WATER_SETS[r.wk] : null;
  if (wRings && wRings.length) {
    const dw = ringsPath(wRings, nPx, ox, oy);
    waterSvg = `<path d="${dw}" fill="${wFill}" fill-rule="evenodd" stroke="${wStroke}" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  }

  let nearbySvg = '';
  for (const nbId of r.nb || []) {
    const o = BY_ID[nbId] || NEARBY_GEOM[nbId];
    if (!o) continue;
    const dn = ringsPath(o.poly, nPx, ox, oy);
    if (!dn) continue;
    nearbySvg += `<path d="${dn}" fill="rgba(251,113,133,0.18)" fill-rule="evenodd" stroke="#fb7185" stroke-width="1.5" stroke-dasharray="3 2"><title>${esc(`Nearby FPV: ${o.name} (${o.a} ha)`)}</title></path>`;
  }

  const dt = ringsPath(r.poly, nPx, ox, oy);
  const mPerPx = 156543.03392 * Math.cos(cLat * Math.PI / 180) / Math.pow(2, z);
  let barM = 100;
  for (const s of [25, 50, 100, 200, 500, 1000, 2000, 5000]) if (Math.abs(s - mPerPx * 56) < Math.abs(barM - mPerPx * 56)) barM = s;
  const barPx = Math.max(20, Math.min(92, barM / mPerPx));
  const barLbl = barM >= 1000 ? `${barM / 1000} km` : `${barM} m`;
  return `<svg viewBox="0 0 ${W} ${H}"><rect width="${W}" height="${H}" fill="${bgCol}"/>` +
    tilesSvg + waterSvg + nearbySvg +
    `<path d="${dt}" fill="none" fill-rule="evenodd" stroke="${tOutline}" stroke-width="4" stroke-linejoin="round" opacity="0.85"/>` +
    `<path d="${dt}" fill="rgba(250,204,21,0.22)" fill-rule="evenodd" stroke="${tStroke}" stroke-width="2.1" stroke-linejoin="round"><title>${esc(`Target: ${r.name} (${r.a} ha)`)}</title></path>` +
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
  const hasRadar = !!(r.s1 && r.s1.some(v => v > 0));
  const maxY = Math.max(r.a, ...r.f, ...(hasRadar ? r.s1 : []), 0.1) * 1.1;
  const Y = v => T + ih * (1 - v / maxY);
  const y0 = T + ih;
  let g = '';

  if (r.s1mSet.size) {
    for (let j = 0; j < K; j++) {
      if (r.s1mSet.has(j)) g += `<rect x="${(L + j * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="#e2e8f0" opacity="0.5"/>`;
    }
  }
  const t = triageMap[r.id];
  const activeEvQ = (t && t.evQ && PERIODS.includes(t.evQ)) ? PERIODS.indexOf(t.evQ) : r.evQ;
  if (activeEvQ >= 0 && activeEvQ < K) {
    const evBg = r.evType === 'rel' ? 'rgba(124,58,237,.16)' : r.evType === 'rem' ? 'rgba(225,29,72,.14)' : 'rgba(217,119,6,.18)';
    g += `<rect x="${(L + activeEvQ * step).toFixed(1)}" y="${T}" width="${step.toFixed(1)}" height="${ih}" fill="${evBg}"/>`;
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
    const barCol = (activeEvQ === j && r.evType !== 'rel') ? '#d97706' : '#0f766e';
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

  if (hasRadar) {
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
    g += `<line x1="${xs.toFixed(1)}" x2="${xs.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#16a34a" stroke-width="${opts.large ? 2.0 : 1.5}" stroke-dasharray="3 2" opacity="0.85"/>`;
  }
  if (r.iBh >= 0) {
    const xe = L + (r.iBh + 0.5) * step + off;
    g += `<line x1="${xe.toFixed(1)}" x2="${xe.toFixed(1)}" y1="${T}" y2="${y0}" stroke="#94a3b8" stroke-width="${opts.large ? 2.0 : 1.5}" stroke-dasharray="3 2" opacity="0.85"/>`;
  }
  if (activeEvQ >= 0 && activeEvQ < K) {
    const xv = L + (activeEvQ + 0.5) * step;
    const evCol = r.evType === 'rel' ? '#7c3aed' : r.evType === 'rem' ? '#e11d48' : '#b45309';
    const dSz = opts.large ? 4.4 : 3.6;
    g += `<line x1="${xv.toFixed(1)}" x2="${xv.toFixed(1)}" y1="${T}" y2="${y0}" stroke="${evCol}" stroke-width="${opts.large ? 2.2 : 1.9}"/>`;
    g += `<polygon points="${(xv - dSz).toFixed(1)},${T} ${(xv + dSz).toFixed(1)},${T} ${xv.toFixed(1)},${(T + dSz * 1.4).toFixed(1)}" fill="${evCol}"/>`;
  }

  for (let j = 0; j < K; j++) {
    const vf = r.f[j], obs = r.obs ? r.obs[j] : 100;
    const s1Txt = !hasRadar ? '' : r.s1mSet.has(j) ? ' · Radar: no pass' : ` · Radar: ${r.s1[j].toFixed(2)} ha${r.s1u ? '' : ' (<0.2ha)'}`;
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

function s2BarHtml(r) {
  const btns = [], seen = new Set();
  const K = PERIODS.length;
  const t = triageMap[r.id];
  const eq = (t && t.evQ && PERIODS.includes(t.evQ)) ? PERIODS.indexOf(t.evQ) : r.evQ;
  const add = (idx, lbl, cls) => {
    if (idx < 0 || idx >= K) return;
    const p = PERIODS[idx];
    if (seen.has(p)) return;
    seen.add(p);
    btns.push(`<a class="s2-btn ${cls}" href="${copernicusUrl(r, p)}" target="copernicus_s2">${esc(lbl)} (${fmtQ(p)}) ↗</a>`);
  };
  if (eq >= 0) {
    add(eq - 1, 'Before', '');
    add(eq, 'Event', 'ev');
    add(Math.min(K - 1, eq + 1), 'After', '');
  } else {
    add(r.iBs, 'Start', '');
    add(r.iBh, 'End', '');
    add(K - 1, 'Latest', '');
  }
  const si = getScrubIdx(r);
  const sp = PERIODS[si];
  return `
    ${btns.join('')}
    <div class="scrub-group" title="Step quarter or click chart bars (single reused Copernicus tab)">
      <button class="scrub-step" data-scrub="-1" data-id="${esc(r.id)}" type="button" aria-label="Previous quarter">‹</button>
      <a class="scrub-link" data-scrub-link="${esc(r.id)}" href="${copernicusUrl(r, sp)}" target="copernicus_s2">S2 · ${fmtQ(sp)} ↗</a>
      <button class="scrub-step" data-scrub="1" data-id="${esc(r.id)}" type="button" aria-label="Next quarter">›</button>
    </div>
    <div class="s2-meta">
      ${r.osm ? `<a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
      <button class="sid-copy" data-copy="${esc(r.id)}" type="button" title="Copy ID">${esc(r.id)}</button>
    </div>`;
}

function triageBarHtml(r) {
  const st = triageMap[r.id] || {};
  const v = st.verdict || '';
  const eqVal = st.evQ || (r.evQ >= 0 ? PERIODS[r.evQ] : '');
  const qOpts = ['<option value="">Event Q…</option>']
    .concat(PERIODS.map(p => `<option value="${p}" ${eqVal === p ? 'selected' : ''}>${fmtQ(p)}</option>`)).join('');
  return `
    <div class="triage-bar">
      ${VERDICTS.map(([vk, vlbl]) => `<button class="v-btn ${v === vk ? 'on-' + vk : ''}" data-verdict="${vk}" data-id="${esc(r.id)}" type="button">${vlbl}</button>`).join('')}
      <select class="q-sel" data-evq="${esc(r.id)}" title="Confirmed event quarter">${qOpts}</select>
      <input class="f-note" data-note="${esc(r.id)}" type="text" placeholder="Note (e.g. storm date, dry pond, removed to…)" value="${esc(st.note || '')}">
    </div>`;
}

function render() {
  const list = filteredRecords();
  renderHeaderStats(list.length);
  const grid = document.getElementById('grid');
  grid.className = 'grid ' + (colsCls === 'c2' ? 'c2' : '');

  grid.innerHTML = list.map(r => {
    const st = triageMap[r.id] || {};
    const v = st.verdict || '';
    const cardCls = v ? `t-${v}` : '';
    const winTxt = r.bh ? (r.bs === r.bh ? fmtQ(r.bh) : `${fmtQ(r.bs)} → ${fmtQ(r.bh)} (${r.bq} Q)`) : 'Undated';
    const pills = (r.cats || [r.cat]).map(c => `<span class="cat-pill ${c}">${esc(CAT_LABELS[c] || c)}</span>`).join('');
    return `
      <article class="card ${cardCls}" data-card="${esc(r.id)}">
        <div class="c-head">
          <div style="min-width:0;flex:1">
            <div class="c-title" title="${esc(r.name)}">${esc(r.name)}</div>
            <div class="c-sub">
              <span>${esc(r.cn)}</span>
              <span>·</span><span>${r.a} ha</span>
              <span>·</span><span>${r.dc} MWp</span>
              <span>· Built: ${esc(winTxt)}</span>
              ${!r.isKnown && (r.modelP || 0) >= 0.10 ? `<span class="model-pill" title="5-fold CV logistic score from 45 verified events">Model ${Math.round(r.modelP * 100)}%</span>` : ''}
              ${pills}
              ${r.nb.length ? `<span class="nb-pill">${r.nb.length} nearby FPV</span>` : ''}
            </div>
          </div>
          <div class="c-actions">
            <button class="btn btn-xs" data-expand="${esc(r.id)}" type="button" title="Expand map & all 40 quarters">⤢ Expand</button>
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
            <div class="ev-reason ${r.cat === 'known' ? 'known' : r.evType}"><b>${esc(r.evTag)}:</b> ${esc(r.evReason)}</div>
            <div class="svg-box" data-chart="${esc(r.id)}">${renderChart(r)}</div>
            ${triageBarHtml(r)}
            <div class="s2-bar" data-s2bar="${esc(r.id)}">${s2BarHtml(r)}</div>
          </div>
        </div>
      </article>`;
  }).join('') || '<div style="padding:24px;color:#64748b">No candidates match the current filters.</div>';

  if (modalId) renderModal();
}

function setVerdict(id, verdict) {
  const r = BY_ID[id]; if (!r) return;
  const cur = triageMap[id] || { verdict: '', evQ: '', note: '' };
  const nextV = cur.verdict === verdict ? '' : verdict;
  cur.verdict = nextV;
  if (nextV && !cur.evQ && r.evQ >= 0) cur.evQ = PERIODS[r.evQ];
  if (!cur.verdict && !cur.note) delete triageMap[id];
  else triageMap[id] = cur;
  save();

  const card = document.querySelector(`#grid .card[data-card="${CSS.escape(id)}"]`);
  if (card) {
    card.className = 'card ' + (nextV ? `t-${nextV}` : '');
    card.querySelectorAll('button[data-verdict]').forEach(b => {
      const vk = b.dataset.verdict;
      b.className = 'v-btn' + (vk === nextV ? ` on-${vk}` : '');
    });
    const sel = card.querySelector(`select[data-evq="${CSS.escape(id)}"]`);
    if (sel) sel.value = cur.evQ || (r.evQ >= 0 ? PERIODS[r.evQ] : '');
  }
  renderHeaderStats(filteredRecords().length);
  if (modalId === id) renderModal();
}

function quarterMatrixHtml(r) {
  const years = []; for (let y = 2017; y <= 2026; y++) years.push(y);
  const t = triageMap[r.id];
  const eq = (t && t.evQ) ? t.evQ : (r.evQ >= 0 ? PERIODS[r.evQ] : '');
  return `<div class="yr-grid">${years.map(y => `
    <div class="yr-box"><div class="y">${y}</div><div class="yr-qs">
      ${[1, 2, 3, 4].map(q => {
        const p = `${y}Q${q}`;
        const cls = eq === p ? 'is-ev' : r.bs === p ? 'is-bs' : r.bh === p ? 'is-bh' : '';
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
  const winTxt = r.bh ? (r.bs === r.bh ? fmtQ(r.bh) : `${fmtQ(r.bs)} → ${fmtQ(r.bh)} (${r.bq} Q)`) : 'Undated';

  backdrop.classList.add('open');
  document.getElementById('modal').innerHTML = `
    <div class="m-head">
      <div style="min-width:0;flex:1">
        <h2 id="modalTitle">${esc(r.name)}</h2>
        <div class="c-sub">
          <span>${esc(r.cn)} (${esc(r.rg)})</span>
          <span>·</span><span>${r.a} ha</span>
          <span>·</span><span>${r.dc} MWp</span>
          <span>· Built: ${esc(winTxt)}</span>
          ${r.nb.length ? `<span class="nb-pill">${r.nb.length} nearby FPV within 2.5 km</span>` : ''}
          ${r.osm ? `<span>·</span><a href="${esc(r.osm)}" target="_blank" rel="noopener">OSM ↗</a>` : ''}
          <span>· ${esc(r.id)}</span>
        </div>
      </div>
      <div class="c-actions">
        <button class="btn btn-xs" id="mPrev" type="button" ${pos <= 0 ? 'disabled' : ''}>← Prev</button>
        <button class="btn btn-xs" id="mNext" type="button" ${pos < 0 || pos >= list.length - 1 ? 'disabled' : ''}>Next →</button>
        <button class="btn btn-xs" id="mClose" type="button">Close</button>
      </div>
    </div>
    <div class="m-body">
      <div class="ev-reason ${r.cat === 'known' ? 'known' : r.evType}"><b>${esc(r.evTag)}:</b> ${esc(r.evReason)}</div>
      ${triageBarHtml(r)}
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
          <div class="m-readout" id="mReadout">Hover any quarter for optical &amp; radar measurements; click any bar to open Copernicus Sentinel-2.</div>
          <div class="s2-bar">${s2BarHtml(r)}</div>
        </div>
      </div>
      <div>
        <div style="font-size:12px;font-weight:700;margin-bottom:5px;color:var(--muted)">All 40 quarters in Copernicus Browser (reused tab · red = event Q, green = start, amber = end)</div>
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
    const s1Txt = vs1 === null ? 'n/a' : r.s1mSet.has(j) ? 'no pass' : `${vs1.toFixed(2)} ha${pct(vs1)}${r.s1u ? '' : ' (<0.2ha)'}`;
    ro.innerHTML = `<span><b>${fmtQ(PERIODS[j])}</b></span><span>Optical: <b>${vf.toFixed(2)} ha</b>${pct(vf)}</span><span>Radar: <b>${s1Txt}</b></span><span>Clear sky: <b>${obs}%</b></span>`;
  });
}

function stepModal(delta) {
  const list = filteredRecords();
  const pos = list.findIndex(x => x.id === modalId);
  if (pos >= 0 && list[pos + delta]) { modalId = list[pos + delta].id; renderModal(); }
}

function updateScrubber(id, nextIdx) {
  const r = BY_ID[id]; if (!r) return;
  const idx = Math.max(0, Math.min(PERIODS.length - 1, nextIdx));
  scrubQ[id] = idx;
  const p = PERIODS[idx], url = copernicusUrl(r, p);
  document.querySelectorAll(`a[data-scrub-link="${CSS.escape(id)}"]`).forEach(a => {
    a.href = url;
    a.textContent = `S2 · ${fmtQ(p)} ↗`;
  });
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

document.getElementById('tabs').addEventListener('click', e => {
  const b = e.target.closest('button[data-tab]'); if (!b) return;
  activeTab = b.dataset.tab; render();
});

function handleDelegatedClick(e) {
  const zBtn = e.target.closest('button[data-zoom]');
  if (zBtn) { nudgeZoom(zBtn.dataset.id, +zBtn.dataset.zoom); return; }
  const vBtn = e.target.closest('button[data-verdict]');
  if (vBtn) { setVerdict(vBtn.dataset.id, vBtn.dataset.verdict); return; }
  const scBtn = e.target.closest('button[data-scrub]');
  if (scBtn) {
    const r = BY_ID[scBtn.dataset.id];
    if (r) updateScrubber(r.id, getScrubIdx(r) + (+scBtn.dataset.scrub));
    return;
  }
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
    if (r) {
      const q = +hit.dataset.q;
      updateScrubber(r.id, q);
      window.open(copernicusUrl(r, PERIODS[q]), 'copernicus_s2');
    }
  }
}

document.getElementById('grid').addEventListener('click', handleDelegatedClick);
document.getElementById('modal').addEventListener('click', handleDelegatedClick);

function handleInputOrChange(e) {
  if (e.target.dataset.note) {
    const id = e.target.dataset.note;
    const cur = triageMap[id] || { verdict: '', evQ: '', note: '' };
    cur.note = e.target.value;
    if (!cur.verdict && !cur.note) delete triageMap[id];
    else triageMap[id] = cur;
    save();
    document.querySelectorAll(`input[data-note="${CSS.escape(id)}"]`).forEach(el => { if (el !== e.target) el.value = e.target.value; });
    renderHeaderStats(filteredRecords().length);
  } else if (e.target.dataset.evq) {
    const id = e.target.dataset.evq;
    const cur = triageMap[id] || { verdict: '', evQ: '', note: '' };
    cur.evQ = e.target.value;
    triageMap[id] = cur;
    save();
    const r = BY_ID[id];
    if (r) {
      const ch = document.querySelector(`.svg-box[data-chart="${CSS.escape(id)}"]`);
      if (ch) ch.innerHTML = renderChart(r);
      const sb = document.querySelector(`.s2-bar[data-s2bar="${CSS.escape(id)}"]`);
      if (sb) sb.innerHTML = s2BarHtml(r);
      if (modalId === id) renderModal();
    }
  }
}
document.getElementById('grid').addEventListener('input', handleInputOrChange);
document.getElementById('grid').addEventListener('change', handleInputOrChange);
document.getElementById('modal').addEventListener('input', handleInputOrChange);
document.getElementById('modal').addEventListener('change', handleInputOrChange);

document.getElementById('modalBackdrop').addEventListener('click', e => { if (e.target.id === 'modalBackdrop') { modalId = null; renderModal(); } });
document.addEventListener('keydown', e => {
  if (!modalId) return;
  const tag = document.activeElement?.tagName;
  if (e.key === 'Escape') { modalId = null; renderModal(); return; }
  if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
  if (e.key === 'ArrowLeft') { e.preventDefault(); stepModal(-1); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); stepModal(1); }
});

document.getElementById('countrySel').addEventListener('change', e => { country = e.target.value; render(); });
document.getElementById('chkHideTriaged').addEventListener('change', e => { hideTriaged = e.target.checked; render(); });
document.getElementById('baseSel').addEventListener('change', e => { basemap = e.target.value; render(); });
document.getElementById('colsSel').addEventListener('change', e => { colsCls = e.target.value; render(); });
document.getElementById('search').addEventListener('input', e => { query = e.target.value; render(); });

document.getElementById('btnExport').addEventListener('click', () => {
  const cols = ['site_id', 'name', 'country', 'area_ha', 'dc_mwp', 'category', 'build_start', 'build_end', 'detected_q', 'detected_tag', 'verdict', 'confirmed_event_q', 'note'];
  const escCsv = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
  const rows = [cols.join(',')];
  for (const r of RECORDS) {
    const st = triageMap[r.id];
    if (!st || (!st.verdict && !(st.note && st.note.trim()))) continue;
    const detQ = r.evQ >= 0 ? PERIODS[r.evQ] : '';
    rows.push([r.id, r.name, r.cn, r.a, r.dc, r.cat, r.bs, r.bh, detQ, r.evTag, st.verdict || '', st.evQ || detQ, st.note || ''].map(escCsv).join(','));
  }
  const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'fpv_event_hunter_v13.csv';
  a.click();
});

function parseCsvRow(line) {
  const out = []; let cur = '', q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (q) { if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (ch === '"') q = false; else cur += ch; }
    else { if (ch === '"') q = true; else if (ch === ',') { out.push(cur); cur = ''; } else cur += ch; }
  }
  out.push(cur);
  return out;
}

document.getElementById('btnImport').addEventListener('click', () => document.getElementById('fileImport').click());
document.getElementById('fileImport').addEventListener('change', e => {
  const f = e.target.files?.[0]; if (!f) return;
  const rd = new FileReader();
  rd.onload = () => {
    const lines = String(rd.result || '').split(/\r?\n/).filter(Boolean);
    if (lines.length < 2) return;
    const hdr = parseCsvRow(lines[0]);
    const idxId = hdr.indexOf('site_id'), idxV = hdr.indexOf('verdict'), idxQ = hdr.indexOf('confirmed_event_q'), idxN = hdr.indexOf('note');
    if (idxId < 0) return;
    for (let i = 1; i < lines.length; i++) {
      const cols = parseCsvRow(lines[i]);
      const sid = cols[idxId];
      if (!BY_ID[sid]) continue;
      const v = idxV >= 0 ? (cols[idxV] || '') : '';
      const eq = idxQ >= 0 ? (cols[idxQ] || '') : '';
      const nt = idxN >= 0 ? (cols[idxN] || '') : '';
      if (v || nt) triageMap[sid] = { verdict: v, evQ: eq, note: nt };
    }
    save(); render();
  };
  rd.readAsText(f);
  e.target.value = '';
});

document.getElementById('btnClear').addEventListener('click', () => {
  if (!Object.keys(triageMap).length) return;
  if (!confirm('Clear all saved Event Hunter triage verdicts and notes?')) return;
  triageMap = {}; save(); render();
});

initCountries();
render();
</script>
</body>
</html>
"""


def main():
    periods, records, water_sets, nearby_geom = build_data()
    html = (
        HTML_TEMPLATE
        .replace("__PERIODS__", json.dumps(periods))
        .replace("__WATER_SETS__", json.dumps(water_sets, ensure_ascii=False, separators=(",", ":")))
        .replace("__NEARBY_GEOM__", json.dumps(nearby_geom, ensure_ascii=False, separators=(",", ":")))
        .replace("__RECORDS__", json.dumps(records, ensure_ascii=False, separators=(",", ":")))
    )
    OUT_HTML.write_text(html, encoding="utf-8")
    from collections import Counter
    new_cnt = sum(1 for r in records if not r["isKnown"])
    known_cnt = sum(1 for r in records if r["isKnown"])
    all_cats = Counter(c for r in records for c in r["cats"])
    print(f"Wrote {OUT_HTML} ({OUT_HTML.stat().st_size / 1e3:.1f} KB; total={len(records)}, new={new_cnt}, known={known_cnt}, cv_auc={LAST_CV_AUC:.4f}, water_sets={len(water_sets)}, nearby_geom={len(nearby_geom)}, tags={dict(all_cats)})")


if __name__ == "__main__":
    main()
