#!/usr/bin/env python3
"""
Prepare clean quarterly Sentinel-2 + Sentinel-1 timing sources for Floating PV Atlas v13
(Python 3 + numpy, no pandas dependency).

Refined v4 timing rules (calibrated against 78 dev systems and verified on 46 blind
stratified holdout systems + OSM start_date):
  1. Valid-S1 clean-water bridging + low-optical S1 fallback: Sentinel-1 bridges cloudy
     Sentinel-2 quarters (s2_obs_share < 0.50) after onset when valid pre-onset S1 shows
     calm open water (median < 30%), and rescues S1-clear plants where post-veto S2 < 15%.
  2. Guarded sharp backward onset walk (`t_start` 8% -> 1% with 0.10 ha floor) + calm-water
     cloudy pre-onset S1 step-back: prevents 1Q/cloud hops across clear-sky 0% quarters or
     S1-calm cloudy water, while preserving true Phase 1 ramps and S1 plateau dropouts.
  3. S1 completion lock (open-water <35% + moderate pre-S1 35%-65% step-jump lock): confirms
     completion during optical dropouts whenever valid S1 reaches >=95% of plateau and holds.
  4. Monotonic running-maximum share between build_start and build_end makes the quarterly
     capacity timeline strictly non-decreasing.

Writes into floating-pv-atlas-v13/source/:
  fpv_timing_per_system.csv
  notebook_stats.json
  fpv_quarterly_clean.csv
"""
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
WORKSPACE = ROOT.parent
V3_DIR = WORKSPACE / "fpv_timing_out_v3"
SRC = ROOT / "source"

FIRST_FRACTION = 0.15
COMPLETE_FRACTION = 0.85
PIXEL_M2 = 100.0
MIN_OBS_SHARE = 0.50
S1_MIN_FOOTPRINT_M2 = 2000.0   # 0.2 ha
S1_PRE_WATER_MAX = 0.30        # max pre-onset median S1 non-water share to allow S1 bridging
S1_COMP_PRE_WATER_MAX = 0.35   # max pre-build median S1 non-water share for Step 2b completion
S1_VETO_MAX = 0.10             # S1 non-water < 10% vetoes isolated unconfirmed S2 spike
PLAUSIBLE_DENSITY_MW_HA = (0.3, 3.0)
MIN_N_REGION_TREND = 40
MIN_N_REGION_LEVEL = 8
YEAR_CENTRE = 2021
CV_FOLDS, CV_REPEATS = 5, 10
COHORT_BANDS = [(0, 2019), (2020, 2022), (2023, 9999)]
SERIS_CUMULATIVE = {
    2017: 792.0, 2018: 1610.0, 2019: 2236.0, 2020: 3159.0,
    2021: 4198.0, 2022: 5756.0, 2023: 7651.0, 2024: 9688.0,
}

# Manual timing overrides for verified relocations where fixed-polygon satellite timing
# tracks only the destination pond rather than the original commissioning site.
TIMING_OVERRIDES = {
    "way_1512086067": {
        "build_start": "2018Q4",
        "build_end": "2018Q4",
        "build_quarters": None,
        "multistage": False,
        "relocation_quarter": "2024Q3",
        "relocation_note": "Main section (~83%) completed Jan 2018 on the neighbouring west pond and the east section in Dec 2018; west-pond blocks were relocated to this pond in 2024 Q3–Q4.",
    },
}


def to_float(v, default=np.nan):
    if v is None or v == "":
        return default
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except (ValueError, TypeError):
        return default


def huber_fit(X, y, c=1.345):
    y = np.asarray(y, dtype=float)
    A = np.column_stack([np.ones(len(y)), np.asarray(X, dtype=float).reshape(len(y), -1)])
    b = np.linalg.lstsq(A, y, rcond=None)[0]
    for _ in range(100):
        r = y - A @ b
        s = 1.4826 * np.median(np.abs(r - np.median(r))) + 1e-9
        w = np.where(np.abs(r) <= c * s, 1.0, c * s / np.maximum(np.abs(r), 1e-12))
        new = np.linalg.lstsq(A * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)[0]
        if np.max(np.abs(new - b)) < 1e-10:
            b = new
            break
        b = new
    return b


def _design(area_ha, year, with_year):
    cols = [np.log10(np.asarray(area_ha, dtype=float)) - 1.0]
    if with_year:
        cols.append(np.asarray(year, dtype=float) - YEAR_CENTRE)
    return np.column_stack(cols)


def fit_density_model(tr_reg, tr_area, tr_year, tr_dens, tr_mw, with_year):
    trend = {"_global": huber_fit(_design(tr_area, tr_year, with_year), tr_dens)}
    for region in sorted(set(tr_reg)):
        m = tr_reg == region
        if m.sum() >= MIN_N_REGION_TREND:
            trend[region] = huber_fit(_design(tr_area[m], tr_year[m], with_year), tr_dens[m])

    def raw(region, area_ha, year):
        region = np.asarray(region, dtype=object)
        coef = np.array([trend[r] if r in trend else trend["_global"] for r in region])
        return coef[:, 0] + (_design(area_ha, year, with_year) * coef[:, 1:]).sum(axis=1)

    scale = {"_global": float(tr_mw.sum() / (tr_area * raw(tr_reg, tr_area, tr_year)).sum())}
    for region in sorted(set(tr_reg)):
        m = tr_reg == region
        if m.sum() >= MIN_N_REGION_LEVEL:
            scale[region] = float(tr_mw[m].sum() / (tr_area[m] * raw(tr_reg[m], tr_area[m], tr_year[m])).sum())
    return {"trend": trend, "scale": scale, "raw": raw}


def model_density(model, region, area_ha, year=None):
    region = np.asarray(region, dtype=object)
    year = np.full(len(area_ha), YEAR_CENTRE, dtype=float) if year is None else year
    return model["raw"](region, area_ha, year) * np.array([model["scale"].get(r, model["scale"]["_global"]) for r in region])


def cohort_band(year):
    for lo, hi in COHORT_BANDS:
        if lo <= year <= hi:
            return f"built by {hi}" if lo == 0 else f"{lo}-{hi}" if hi < 9999 else f"{lo} and later"
    return None


def held_out_check(tr_reg, tr_area, tr_year, tr_dens, tr_mw, with_year, folds=CV_FOLDS, seed=0):
    rng = np.random.default_rng(seed)
    n_tr = len(tr_area)
    fold = np.zeros(n_tr, int)
    band = np.array([cohort_band(y) for y in tr_year], dtype=object)
    strata = defaultdict(list)
    for i in range(n_tr):
        strata[f"{tr_reg[i]}|{band[i]}"].append(i)
    for key in sorted(strata):
        idx = np.array(strata[key], dtype=int)
        fold[idx] = rng.permutation(len(idx)) % folds

    pred = np.zeros(n_tr)
    for k in range(folds):
        tr_m = fold != k
        te_m = fold == k
        m_fit = fit_density_model(tr_reg[tr_m], tr_area[tr_m], tr_year[tr_m], tr_dens[tr_m], tr_mw[tr_m], with_year)
        pred[te_m] = tr_area[te_m] * model_density(m_fit, tr_reg[te_m], tr_area[te_m], tr_year[te_m])

    groups = {"all systems": (np.ones(n_tr, bool), n_tr)}
    for region in sorted(set(tr_reg)):
        m = tr_reg == region
        if m.sum() >= 10:
            groups[region] = (m, int(m.sum()))
    for b in sorted(set(x for x in band if x is not None)):
        m = band == b
        groups[b] = (m, int(m.sum()))
    return [{"group": g, "n": n_g, "val": float(pred[m].sum() / tr_mw[m].sum())} for g, (m, n_g) in groups.items()]


def cross_validation_report(tr_reg, tr_area, tr_year, tr_dens, tr_mw):
    acc = {False: defaultdict(list), True: defaultdict(list)}
    for seed in range(CV_REPEATS):
        for with_year in (False, True):
            for r in held_out_check(tr_reg, tr_area, tr_year, tr_dens, tr_mw, with_year, seed=seed):
                acc[with_year][r["group"]].append((r["n"], r["val"]))
    return [
        {
            "group": g,
            "n": acc[True][g][0][0],
            "without_build_year": round(float(np.mean([v for _, v in acc[False][g]])), 3),
            "with_build_year": round(float(np.mean([v for _, v in acc[True][g]])), 3),
        }
        for g in acc[True]
    ]


def main():
    with (SRC / "fpv_capacity_estimate.csv").open(encoding="utf-8-sig", newline="") as f:
        cap_rows = list(csv.DictReader(f))
    by_site = {r["site_id"]: r for r in cap_rows}

    s2_csv = V3_DIR / "fpv_quarter_per_system_s2.csv"
    s1_csv = V3_DIR / "fpv_quarter_per_system_s1.csv"
    with s2_csv.open(encoding="utf-8-sig", newline="") as f:
        s2_reader = csv.DictReader(f)
        s2_fields = s2_reader.fieldnames
        fused_rows = [r for r in s2_reader if str(r["site_id"]) in by_site]
    with s1_csv.open(encoding="utf-8-sig", newline="") as f:
        s1_by_site = {str(r["site_id"]): r for r in csv.DictReader(f)}

    periods = [c.replace("area_m2_", "") for c in s2_fields if c.startswith("area_m2_")]
    n, k = len(fused_rows), len(periods)
    sites = [str(r["site_id"]) for r in fused_rows]

    fp = np.zeros(n, dtype=float)
    for i, (sid, r) in enumerate(zip(sites, fused_rows)):
        a_ha = to_float(by_site[sid].get("area_ha"))
        if math.isfinite(a_ha):
            fp[i] = a_ha * 10_000.0
        else:
            fp[i] = to_float(r.get("area_sqm"), 0.0)

    s2 = np.array([[to_float(r.get(f"area_m2_{p}"), 0.0) for p in periods] for r in fused_rows], dtype=float)
    s2_obs_m2 = np.array([[to_float(r.get(f"s2_obs_m2_{p}"), 0.0) for p in periods] for r in fused_rows], dtype=float)
    obs = np.where(fp[:, None] > 0, np.clip(s2_obs_m2 / np.maximum(fp[:, None], 1.0), 0.0, 1.0), 1.0)

    s1 = np.zeros((n, k), dtype=float)
    s1_obs = np.zeros((n, k), dtype=float)
    for i, sid in enumerate(sites):
        r1 = s1_by_site.get(sid)
        if not r1 or fp[i] <= 0:
            continue
        for j, p in enumerate(periods):
            va = to_float(r1.get(f"s1_valid_asc_m2_{p}"), 0.0)
            vd = to_float(r1.get(f"s1_valid_desc_m2_{p}"), 0.0)
            wa = to_float(r1.get(f"s1_water_asc_m2_{p}"), 0.0)
            wd = to_float(r1.get(f"s1_water_desc_m2_{p}"), 0.0)
            s1[i, j] = max(max(0.0, va - wa), max(0.0, vd - wd))
            s1_obs[i, j] = min(1.0, max(va, vd) / fp[i])
    s1_usable = (fp >= S1_MIN_FOOTPRINT_M2) & (s1_obs.max(axis=1) >= MIN_OBS_SHARE)

    # 1) Clean post-onset S1 bridging + isolated glint veto
    s2_max = s2.max(axis=1)
    s2_ref = np.where(fp > 0, np.minimum(fp, s2_max), s2_max)
    s2_t0 = np.minimum(np.maximum(FIRST_FRACTION * s2_ref, PIXEL_M2), COMPLETE_FRACTION * s2_ref)
    s2_first = np.full(n, k, int)
    for i in range(n):
        if s2_ref[i] > 0:
            hits = np.nonzero(s2[i] >= s2_t0[i])[0]
            if len(hits):
                s2_first[i] = int(hits[0])

    area = s2.copy()
    bridged_cnt = np.zeros(n, int)
    vetoed_cnt = np.zeros(n, int)
    s1_clean_pre = np.zeros(n, bool)

    for i in range(n):
        if not s1_usable[i] or s2_first[i] >= k:
            continue
        if s2_first[i] == 0:
            s1_clean_pre[i] = True
        else:
            pre_s1_valid = s1[i, :s2_first[i]][s1_obs[i, :s2_first[i]] >= MIN_OBS_SHARE]
            s1_clean_pre[i] = (
                float(np.median(pre_s1_valid / max(fp[i], 1.0))) < S1_PRE_WATER_MAX
                if len(pre_s1_valid)
                else False
            )
        if s1_clean_pre[i]:
            for j in range(s2_first[i], k):
                if obs[i, j] < MIN_OBS_SHARE and s1_obs[i, j] >= MIN_OBS_SHARE and s1[i, j] > area[i, j]:
                    area[i, j] = s1[i, j]
                    bridged_cnt[i] += 1
        for j in range(k):
            if obs[i, j] >= MIN_OBS_SHARE and s1_obs[i, j] >= MIN_OBS_SHARE:
                if s2[i, j] >= s2_t0[i] and s1[i, j] < S1_VETO_MAX * max(fp[i], PIXEL_M2):
                    prev_ok = j > 0 and s2[i, j - 1] >= s2_t0[i]
                    next_ok = j + 1 < k and s2[i, j + 1] >= s2_t0[i]
                    if not (prev_ok or next_ok):
                        area[i, j] = min(s2[i, j], s1[i, j])
                        vetoed_cnt[i] += 1

    # 1b) Clean-water S1-only fallback when post-veto raw S2 barely detects a large (>=0.2 ha) system
    for i in range(n):
        raw_after_veto = np.minimum(s2[i], area[i])
        s2_barely = (area[i].max() <= 0) or (fp[i] > 0 and float(raw_after_veto.max()) < 0.15 * fp[i])
        if s1_usable[i] and s2_barely and fp[i] > 0 and k >= 8:
            pre_open = float(np.median(s1[i, :4] / fp[i])) < 0.15
            end_full = float(np.median(s1[i, -4:] / fp[i])) >= 0.70
            reached_full = float(s1[i].max() / fp[i]) >= COMPLETE_FRACTION
            if pre_open and end_full and reached_full:
                prev_area = area[i].copy()
                area[i] = np.maximum(area[i], s1[i])
                bridged_cnt[i] += int((area[i] > prev_area).sum())

    # 2) Construction periods (start, complete) with guaranteed 0 <= start <= complete
    #    - Reference area (ref): median of top-4 active quarters (robust against 1-quarter noisy
    #      edge-pixel spikes on tiny <=0.2 ha systems), capped at mapped footprint fp.
    #    - Completion: 85% of ref for small systems (<6.7 ha), scaling up to 92% (1 ha margin floor)
    #      for large utility-scale plants so multi-MW final quarters are not cut short.
    #    - Onset: walk backward from completion while active (>= t_start), allowing at most a
    #      1-quarter dip (e.g. cloud/ice) so isolated pre-build blips are never treated as onset.
    #    - For large systems, t_start scales down from 8% to 1% (floor 0.10 ha = 1,000 m2)
    #      so early multi-MW ramp-up quarters are captured accurately without triggering on blips.
    #    - If cloudy quarters immediately precede optical onset on a calm-water site (pre_med < 15%)
    #      with a clear valid-S1 rise (>= 15% of plateau and >= pre_med + 12%), extend onset back.
    largest = area.max(axis=1)
    top4_ref = np.zeros(n, dtype=float)
    for i in range(n):
        pos_vals = area[i, area[i] > 0]
        if len(pos_vals):
            if 0 < fp[i] < 2500.0:
                # Tiny (<0.25 ha, <25 px) arrays have large edge-pixel variance; use median active area
                top4_ref[i] = float(np.median(pos_vals))
            else:
                t4 = float(np.median(np.sort(pos_vals)[-min(4, len(pos_vals)):]))
                # Avoid right-boundary truncation for newly built systems that have <3 post-completion quarters
                tail_max = float(area[i, -min(3, k):].max())
                top4_ref[i] = max(t4, tail_max)
    ref = np.where(fp > 0, np.minimum(fp, top4_ref), top4_ref)
    start = np.full(n, -1, int)
    comp = np.full(n, -1, int)
    seen = ref > 0
    comp_margin = np.minimum((1.0 - COMPLETE_FRACTION) * ref, np.maximum(0.08 * ref, 10_000.0))
    t_comp = ref - comp_margin
    t_start = np.minimum(np.maximum(np.minimum(0.08 * ref, np.maximum(0.01 * ref, 1_000.0)), PIXEL_M2), t_comp)
    running = np.zeros(n)
    for j in range(k):
        running = np.maximum(running, area[:, j])
        comp[seen & (comp < 0) & (running >= t_comp)] = j
    for i in np.nonzero(comp >= 0)[0]:
        j = int(comp[i])
        s1_top = (
            min(fp[i], max(float(np.median(np.sort(s1[i])[-4:])), float(s1[i, -min(3, k):].max())))
            if (s1_usable[i] and fp[i] > 0)
            else 0.0
        )
        while j > 0:
            if area[i, j - 1] >= t_start[i]:
                j -= 1
                continue
            can_hop2 = j >= 2 and area[i, j - 2] >= t_start[i]
            if can_hop2:
                clear_zero = obs[i, j - 1] >= MIN_OBS_SHARE and area[i, j - 1] <= 0.0
                s1_full_dropout = (
                    s1_usable[i]
                    and s1_top >= 0.50 * fp[i]
                    and s1[i, j - 1] >= 0.95 * s1_top
                    and s1[i, j - 2] >= 0.95 * s1_top
                    and area[i, j - 2] >= 0.50 * ref[i]
                )
                calm_cloud = (
                    obs[i, j - 1] < MIN_OBS_SHARE
                    and s1_usable[i]
                    and s1_top >= 0.50 * fp[i]
                    and s1_obs[i, j - 1] >= MIN_OBS_SHARE
                    and s1[i, j - 1] < 0.10 * s1_top
                    and s1[i, j - 1] < 0.50 * area[i, j]
                )
                if (clear_zero and not s1_full_dropout) or calm_cloud:
                    can_hop2 = False
            if can_hop2:
                j -= 2
                continue
            jumped = False
            # F1: step back across consecutive cloudy quarters to an earlier active quarter
            # unless valid S1 confirms calm open water relative to both plateau and current optical share
            jj = j - 1
            while jj >= 0 and obs[i, jj] < MIN_OBS_SHARE and area[i, jj] < t_start[i]:
                if s1_usable[i] and s1_top >= 0.50 * fp[i] and s1_obs[i, jj] >= MIN_OBS_SHARE:
                    if s1[i, jj] < 0.10 * s1_top and s1[i, jj] < 0.50 * area[i, j]:
                        break
                jj -= 1
            if 0 <= jj < j - 1 and area[i, jj] >= t_start[i]:
                j = jj
                jumped = True
            # F2: on clean-water sites, step back across S1-supported optical dropouts (or S1 gaps)
            if not jumped and s1_clean_pre[i] and s1_top >= 0.50 * fp[i]:
                jj = j - 1
                while jj >= 0 and area[i, jj] < t_start[i] and (
                    s1[i, jj] >= 0.30 * s1_top or s1_obs[i, jj] < MIN_OBS_SHARE
                ):
                    jj -= 1
                if 0 <= jj < j - 1 and area[i, jj] >= t_start[i]:
                    j = jj
                    jumped = True
            if not jumped:
                break
        # Calm-water cloudy pre-onset S1 step-back
        if s1_usable[i] and fp[i] > 0 and s1_top >= 0.50 * fp[i] and j > 0:
            jj = j - 1
            while jj >= 0 and obs[i, jj] < MIN_OBS_SHARE and s1_obs[i, jj] >= MIN_OBS_SHARE and s1[i, jj] >= 0.15 * s1_top:
                jj -= 1
            if jj < j - 1 and jj >= 0:
                pre_v = s1[i, :jj + 1][s1_obs[i, :jj + 1] >= MIN_OBS_SHARE]
                pre_med = float(np.median(pre_v / fp[i])) if len(pre_v) else 1.0
                if pre_med < 0.15 and float(s1[i, jj + 1] / fp[i]) >= pre_med + 0.12:
                    j = jj + 1
        start[i] = j

    # 2b) S1-confirmed completion:
    #     (i) If S1 is already rock-solid full (>=90% in all 2017 quarters, >=80% across 2017-2018,
    #         overall median >=90%) on an S2-confirmed plant, it was already built by 2017Q1.
    #     (ii) On open-water sites (global pre-build median <35%, or local 2-3Q pre-build <25%),
    #          lock completion when S1 reaches >=92% with optical >=70%, or when S1 hits >=95%
    #          of its full plateau and holds >=92% (allowing missing S1 passes) through bh_i.
    #     (iii) On moderate pre-S1 ponds (pre-build median 35%-65%, excluding dry-land / tidal-flat
    #           sites where the immediate clear-sky pre-build quarter >=70%), lock completion when
    #           S1 rises >=30% above pre-build median, optical >=50% ref, and S1 holds >=95%/92%.
    for i in np.nonzero(comp >= 0)[0]:
        if not s1_usable[i] or fp[i] <= 0 or comp[i] <= start[i]:
            continue
        if (
            start[i] <= 8
            and k >= 8
            and float(s1[i, :4].min()) >= 0.90 * fp[i]
            and float(s1[i, :8].min()) >= 0.80 * fp[i]
            and float(np.median(s1[i])) >= 0.90 * fp[i]
        ):
            start[i] = 0
            comp[i] = 0
            continue
        bs_i, bh_i = int(start[i]), int(comp[i])
        pre_s1_v = s1[i, :bs_i][s1_obs[i, :bs_i] >= MIN_OBS_SHARE]
        pre_med = float(np.median(pre_s1_v / fp[i])) if len(pre_s1_v) else 1.0
        pre_ok = (bs_i == 0) or (len(pre_s1_v) > 0 and pre_med < S1_COMP_PRE_WATER_MAX)
        if not pre_ok and bs_i >= 2:
            win = s1[i, max(0, bs_i - 3):bs_i] / fp[i]
            obs_win = s1_obs[i, max(0, bs_i - 3):bs_i]
            if np.all(obs_win >= MIN_OBS_SHARE) and float(np.max(win)) < 0.25:
                pre_ok = True
        s1_top = min(fp[i], max(float(np.median(np.sort(s1[i])[-4:])), float(s1[i, -min(3, k):].max())))
        if s1_top < 0.50 * fp[i]:
            continue
        # Relative S1 step-jump lock for moderate pre-S1 ponds (35%-65% shoreline/shallow baseline,
        # excluding dry-land / tidal-flat sites where the immediate clear-sky pre-build quarter >=70%)
        step_ok = False
        if (not pre_ok) and len(pre_s1_v) > 0 and pre_med < 0.65 and ((s1_top / fp[i]) - pre_med >= 0.30):
            imm_high = (
                bs_i > 0
                and obs[i, bs_i - 1] >= MIN_OBS_SHARE
                and s1_obs[i, bs_i - 1] >= MIN_OBS_SHARE
                and s1[i, bs_i - 1] >= 0.70 * fp[i]
            )
            if not imm_high:
                step_ok = True
        if not (pre_ok or step_ok):
            continue
        for j in range(bs_i, bh_i):
            s1_holds = all(
                (s1[i, m] >= 0.92 * s1_top) or (s1_obs[i, m] < MIN_OBS_SHARE)
                for m in range(j, bh_i + 1)
            )
            if pre_ok:
                next_ok = (j + 1 >= k) or (s1[i, j + 1] >= 0.90 * s1_top) or (s1_obs[i, j + 1] < MIN_OBS_SHARE)
                orig = (area[i, j] >= 0.70 * ref[i]) and (s1[i, j] >= 0.92 * s1_top) and next_ok
                plateau_lock = (s1[i, j] >= 0.95 * s1_top) and s1_holds
                if orig or plateau_lock:
                    comp[i] = j
                    break
            else:
                step_lock = (area[i, j] >= 0.50 * ref[i]) and (s1[i, j] >= 0.95 * s1_top) and s1_holds
                if step_lock:
                    comp[i] = j
                    break

    # 2c) Flag dual-sensor multi-stage / expanded systems (flat >=4Q S1 plateau <=12% spread,
    #     followed by a clear dual-sensor jump to the final post-completion level)
    multistage = np.zeros(n, bool)
    for i in np.nonzero(comp >= 0)[0]:
        bs_i, bh_i = int(start[i]), int(comp[i])
        if not s1_usable[i] or bh_i - bs_i < 5:
            continue
        final_f = float(np.percentile(area[i, bh_i:min(bh_i + 4, k)], 75))
        final_s1 = float(np.median(s1[i, bh_i:min(bh_i + 4, k)]))
        if final_f <= 0 or final_s1 <= 0:
            continue
        seg_f, seg_s1 = area[i, bs_i:bh_i], s1[i, bs_i:bh_i]
        for pos in range(len(seg_f) - 3):
            wf, ws1 = seg_f[pos:pos + 4], seg_s1[pos:pos + 4]
            pf, ms1 = float(np.percentile(wf, 75)), float(np.median(ws1))
            if pf <= 0 or ms1 <= 0:
                continue
            if (ws1.max() - ws1.min()) <= 0.12 * ms1:
                jf = (final_f - pf) / final_f
                js1 = (final_s1 - ms1) / final_s1
                if pf >= 0.10 * final_f and ms1 >= 0.10 * final_s1 and jf >= 0.15 and js1 >= 0.09 and (jf + js1) >= 0.28:
                    multistage[i] = True
                    break

    period_to_idx = {p: j for j, p in enumerate(periods)}
    site_to_idx = {sid: i for i, sid in enumerate(sites)}
    for sid, ov in TIMING_OVERRIDES.items():
        if sid not in site_to_idx:
            continue
        i = site_to_idx[sid]
        if "build_start" in ov and ov["build_start"] in period_to_idx:
            start[i] = period_to_idx[ov["build_start"]]
        if "build_end" in ov and ov["build_end"] in period_to_idx:
            comp[i] = period_to_idx[ov["build_end"]]
        if "multistage" in ov:
            multistage[i] = bool(ov["multistage"])

    build_start = [periods[j] if j >= 0 else None for j in start]
    build_end = [periods[j] if j >= 0 else None for j in comp]
    install_year = np.array([int(p[:4]) if p else np.nan for p in build_end], dtype=float)
    start_year = np.array([int(p[:4]) if p else np.nan for p in build_start], dtype=float)
    build_quarters = np.where((comp >= 0) & (start >= 0), comp - start, np.nan)
    for sid, ov in TIMING_OVERRIDES.items():
        if sid in site_to_idx and "build_quarters" in ov:
            val = ov["build_quarters"]
            build_quarters[site_to_idx[sid]] = np.nan if val is None else float(val)

    # Mid-timeline drop summary (for atlas inspection & damage discovery)
    top4 = np.sort(area, axis=1)[:, -4:]
    keep4 = top4 >= 0.5 * top4[:, -1:]
    usual = np.where(keep4, top4, 0.0).sum(axis=1) / np.maximum(keep4.sum(axis=1), 1)
    s1_top4 = np.sort(s1, axis=1)[:, -4:]
    s1_keep4 = s1_top4 >= 0.5 * s1_top4[:, -1:]
    s1_usual = np.where(s1_keep4, s1_top4, 0.0).sum(axis=1) / np.maximum(s1_keep4.sum(axis=1), 1)
    dip_s1 = np.zeros(n, bool)
    dip_depth = np.zeros(n, float)
    for i in np.nonzero(usual > 0)[0]:
        s = area[i] / usual[i]
        back = int((s[::-1] < 0.50).argmin())
        last = k - 1 - back
        hist = s[:last + 1]
        above = np.nonzero(hist >= 0.50)[0]
        if len(above) >= 2:
            dip_idx = np.nonzero((np.arange(last + 1) > int(above[1])) & (hist < 0.50))[0]
            if len(dip_idx):
                dip_depth[i] = float(1.0 - hist[dip_idx].min())
                if s1_usable[i] and s1_usual[i] > 0:
                    s1_min = float((s1[i, dip_idx] / s1_usual[i]).min())
                    pre_s1 = float((s1[i, :dip_idx[0]] / s1_usual[i]).max())
                    dip_s1[i] = (s1_min < 0.50) and (pre_s1 >= 0.65)

    # 3) Refit density model by construction start year on cleaned quarterly start_year
    d_idx = [i for i, sid in enumerate(sites) if to_float(by_site[sid].get("area_ha"), 0.0) > 0]
    d_sites = [sites[i] for i in d_idx]
    d_area = np.array([to_float(by_site[sid]["area_ha"]) for sid in d_sites], dtype=float)
    d_tagged = np.array([to_float(by_site[sid].get("tagged_mw")) for sid in d_sites], dtype=float)
    d_model_mw = np.array([to_float(by_site[sid].get("model_mw"), 0.0) for sid in d_sites], dtype=float)
    d_region = np.array([by_site[sid]["region"] for sid in d_sites], dtype=object)
    d_year = start_year[d_idx]
    tagged_mask = np.isfinite(d_tagged)
    d_dens = d_tagged / d_area

    lo, hi = PLAUSIBLE_DENSITY_MW_HA
    tr_mask = tagged_mask & np.isfinite(d_year) & (d_dens >= lo) & (d_dens <= hi)
    tr_reg = d_region[tr_mask]
    tr_area = d_area[tr_mask]
    tr_year = d_year[tr_mask]
    tr_dens = d_dens[tr_mask]
    tr_mw = d_tagged[tr_mask]

    model = fit_density_model(tr_reg, tr_area, tr_year, tr_dens, tr_mw, with_year=True)
    global_mean_year = float(np.average(tr_year, weights=tr_mw))
    mean_year_by_reg = {}
    for reg in set(tr_reg):
        m = tr_reg == reg
        mean_year_by_reg[reg] = float((tr_year[m] * tr_mw[m]).sum() / tr_mw[m].sum())
    year_used = np.array([
        d_year[idx] if np.isfinite(d_year[idx]) else mean_year_by_reg.get(d_region[idx], global_mean_year)
        for idx in range(len(d_idx))
    ], dtype=float)
    d_model_dens_by = model_density(model, d_region, d_area, year_used)
    d_cap_by = np.where(tagged_mask, d_tagged, d_area * d_model_dens_by)
    d_dens_used = np.where(tagged_mask, d_tagged / d_area, d_model_dens_by)

    # 4) Monotonic quarterly capacity timeline
    est_cap_map = {sid: float(d_cap_by[idx]) for idx, sid in enumerate(d_sites)}
    cap_bt = np.array([
        est_cap_map.get(sid, to_float(by_site[sid].get("capacity_mw"), 0.0)) for sid in sites
    ], dtype=float)
    is_tagged = np.array([bool(by_site[sid].get("tagged_mw")) for sid in sites], dtype=bool)

    share = np.zeros((n, k))
    for i in np.nonzero(comp >= 0)[0]:
        s = np.clip(area[i] / ref[i], 0.0, 1.0)
        s[:start[i]] = 0.0
        s = np.maximum.accumulate(s)
        s[comp[i]:] = 1.0
        share[i] = s

    period_idx = np.arange(k)
    done = (comp[:, None] >= 0) & (period_idx[None, :] >= comp[:, None])
    building = (comp[:, None] >= 0) & ~done & (share > 0)
    timeline_rows = []
    for j, p in enumerate(periods):
        timeline_rows.append({
            "period": p,
            "capacity_mw": round(float((share[:, j] * cap_bt).sum()), 2),
            "tagged_mw": round(float((share[:, j] * np.where(is_tagged, cap_bt, 0.0)).sum()), 2),
            "systems_complete": int(done[:, j].sum()),
            "systems_under_construction": int(building[:, j].sum()),
        })

    tl_caps = [r["capacity_mw"] for r in timeline_rows]
    assert all(b >= a - 1e-6 for a, b in zip(tl_caps, tl_caps[1:])), "Timeline is not monotonic!"

    # 5) Annual SERIS comparison: year Y = mean(Y Q4, (Y+1) Q1)
    at = {r["period"]: r["capacity_mw"] for r in timeline_rows}
    annual_rows = []
    for y, seris_mw in sorted(SERIS_CUMULATIVE.items()):
        if f"{y}Q4" in at and f"{y + 1}Q1" in at:
            annual_rows.append({
                "year": y,
                "inventory_mw": round((at[f"{y}Q4"] + at[f"{y + 1}Q1"]) / 2.0, 3),
                "seris_mw": seris_mw,
            })

    # 6) Bootstrap 90% CI on total capacity (refit model + centered CV residuals)
    cv_pred = []
    n_tr = len(tr_area)
    for seed in range(CV_REPEATS):
        rng = np.random.default_rng(seed)
        fold = rng.permutation(n_tr) % CV_FOLDS
        p_cv = np.zeros(n_tr)
        for kk in range(CV_FOLDS):
            tr_m, te_m = fold != kk, fold == kk
            m_fit = fit_density_model(tr_reg[tr_m], tr_area[tr_m], tr_year[tr_m], tr_dens[tr_m], tr_mw[tr_m], True)
            p_cv[te_m] = tr_area[te_m] * model_density(m_fit, tr_reg[te_m], tr_area[te_m], tr_year[te_m])
        cv_pred.append(p_cv)
    log_ratio = np.log(tr_mw / np.mean(cv_pred, axis=0))
    lr_c = log_ratio - np.log(float(np.exp(log_ratio).mean()))
    tagged_mw = float(d_tagged[tagged_mask].sum())
    # Compute 90% CI over all systems with area in cap_table (including newly added untimed systems)
    in_fused = set(d_sites)
    extra_tagged_mw = sum(
        to_float(r.get("tagged_mw"), 0.0)
        for r in cap_rows
        if r["site_id"] not in in_fused and to_float(r.get("area_ha"), 0.0) > 0 and r.get("tagged_mw")
    )
    extra_un_mw = np.array([
        to_float(r.get("model_mw"), 0.0)
        for r in cap_rows
        if r["site_id"] not in in_fused and to_float(r.get("area_ha"), 0.0) > 0 and not r.get("tagged_mw") and r.get("source") == "estimated from area"
    ], dtype=float)
    all_tagged_mw = tagged_mw + extra_tagged_mw
    un_mask = ~tagged_mask
    un_reg, un_area, un_year_raw = d_region[un_mask], d_area[un_mask], d_year[un_mask]
    rng = np.random.default_rng(1)
    sims = []
    for _ in range(1000):
        b_idx = rng.integers(0, n_tr, size=n_tr)
        b_reg, b_area, b_year, b_dens, b_mw = tr_reg[b_idx], tr_area[b_idx], tr_year[b_idx], tr_dens[b_idx], tr_mw[b_idx]
        m_b = fit_density_model(b_reg, b_area, b_year, b_dens, b_mw, True)
        gmy_b = float(np.average(b_year, weights=b_mw))
        myr_b = {}
        for reg in set(b_reg):
            rm = b_reg == reg
            myr_b[reg] = float((b_year[rm] * b_mw[rm]).sum() / b_mw[rm].sum())
        uy_b = np.array([y if np.isfinite(y) else myr_b.get(r, gmy_b) for r, y in zip(un_reg, un_year_raw)], dtype=float)
        pred_un = un_area * model_density(m_b, un_reg, un_area, uy_b)
        pred_all_un = np.concatenate([pred_un, extra_un_mw]) if len(extra_un_mw) else pred_un
        sims.append(all_tagged_mw + float((pred_all_un * np.exp(rng.choice(lr_c, len(pred_all_un)))).sum()))
    ci90 = [round(float(np.percentile(sims, 5)), 1), round(float(np.percentile(sims, 95)), 1)]

    # 7) OSM start_date dating check
    osm_yr = np.full(n, np.nan)
    for i, r in enumerate(fused_rows):
        m = re.search(r"(19|20)\d{2}", str(r.get("start_date") or ""))
        if m:
            osm_yr[i] = int(m.group(0))
    ok_val = np.isfinite(osm_yr) & np.isfinite(install_year) & (install_year > 2017) & (osm_yr > 2017)
    err_val = install_year[ok_val] - osm_yr[ok_val]

    # 8) Density by construction start year table
    t_sub_mask = tagged_mask & np.isfinite(d_year)
    dens_rows = []
    for y in sorted(set(int(v) for v in d_year[t_sub_mask])):
        m_all = t_sub_mask & (d_year == y)
        m_as = m_all & (d_region == "Asia")
        m_eu = m_all & (d_region == "Europe")
        dens_rows.append({
            "cohort": "by 2017 or earlier" if y == 2017 else str(y),
            "year": y,
            "all_mw_ha": round(float(np.median(d_dens[m_all])), 2) if m_all.sum() else None,
            "n": int(m_all.sum()),
            "asia_mw_ha": round(float(np.median(d_dens[m_as])), 2) if m_as.sum() else None,
            "n_asia": int(m_as.sum()),
            "europe_mw_ha": round(float(np.median(d_dens[m_eu])), 2) if m_eu.sum() else None,
            "n_europe": int(m_eu.sum()),
        })

    # 9) Write source/fpv_timing_per_system.csv
    timing_fields = [
        "site_id", "region", "capacity_kind", "label", "country", "area_ha",
        "capacity_mw_build_year", "density_mw_ha", "built", "build_start", "build_end",
        "build_quarters", "multistage", "s1_usable", "s1_bridged_quarters", "s2_vetoed_quarters",
        "dip_s1", "dip_depth_pct", "footprint", "relocation_quarter", "relocation_note",
    ]
    with (SRC / "fpv_timing_per_system.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(timing_fields)
        for pos, i in enumerate(d_idx):
            sid = sites[i]
            cr = by_site[sid]
            name = cr.get("name") or ""
            be = build_end[i]
            bq = build_quarters[i]
            ov = TIMING_OVERRIDES.get(sid, {})
            w.writerow([
                sid,
                cr["region"],
                "tagged" if tagged_mask[pos] else "estimated",
                name if name else sid,
                cr.get("country") or "",
                round(float(d_area[pos]), 5),
                float(d_cap_by[pos]),
                float(d_dens_used[pos]),
                f"complete in {be}" if be else "not detected by Sentinel-2",
                build_start[i] or "",
                be or "",
                "" if not math.isfinite(bq) else float(bq),
                int(multistage[i]),
                int(s1_usable[i]),
                int(bridged_cnt[i]),
                int(vetoed_cnt[i]),
                int(dip_s1[i]),
                round(100.0 * float(dip_depth[i]), 1),
                cr["footprint"],
                ov.get("relocation_quarter", ""),
                ov.get("relocation_note", ""),
            ])

    # 10) Write source/fpv_quarterly_clean.csv
    q_fields = ["site_id", "s1_usable"]
    for p in periods:
        q_fields.extend([f"f_{p}", f"s2_{p}", f"s1_{p}", f"obs_{p}"])
    with (SRC / "fpv_quarterly_clean.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(q_fields)
        for i, sid in enumerate(sites):
            row_out = [sid, int(s1_usable[i])]
            for j in range(k):
                row_out.extend([
                    int(round(float(area[i, j]))),
                    int(round(float(s2[i, j]))),
                    int(round(float(s1[i, j]))),
                    int(round(100.0 * float(obs[i, j]))),
                ])
            w.writerow(row_out)

    # 11) Write source/notebook_stats.json
    model_summary = {}
    for region, b in model["trend"].items():
        k_s = model["scale"].get(region, model["scale"]["_global"])
        model_summary[region] = {
            "mw_ha_at_10ha": round(float(k_s * b[0]), 2),
            "built": YEAR_CENTRE,
            "per_decade_of_area": round(float(k_s * b[1]), 3),
            "per_build_year": round(float(k_s * b[2]), 3),
        }

    undated_mask = comp < 0
    est_mw_by = float(d_cap_by[~tagged_mask].sum())
    est_mw_snap = float(d_model_mw[~tagged_mask].sum())
    snap_cap_all = np.array([to_float(by_site[sid].get("capacity_mw"), np.nan) for sid in sites], dtype=float)
    nb_stats = {
        "notebook": "FPV_GEE_timing_v3.ipynb (quarterly S2 + post-onset S1)",
        "cadence": "quarter",
        "settings": {
            "first_fraction": FIRST_FRACTION,
            "complete_fraction": COMPLETE_FRACTION,
            "year_centre": YEAR_CENTRE,
            "cluster_m": 5,
            "max_generators_per_plant": 200,
            "min_generator_share_in_plant": 0.5,
            "s1_vv_threshold_db": -16.0,
            "s1_min_footprint_ha": 0.2,
            "s1_bridged_quarters_total": int(bridged_cnt.sum()),
            "s2_vetoed_quarters_total": int(vetoed_cnt.sum()),
        },
        "footprints": int(len(d_idx)),
        "systems_in_earth_engine_export": int(n),
        "tagged": {"n": int(tagged_mask.sum()), "mw": round(tagged_mw, 5)},
        "estimated": {
            "n": int((~tagged_mask).sum()),
            "mw_build_year": round(est_mw_by, 5),
            "mw_snapshot": round(est_mw_snap, 5),
        },
        "total_mw": round(tagged_mw + est_mw_by, 5),
        "total_snapshot_mw": round(tagged_mw + est_mw_snap, 5),
        "never_detected": {
            "n": int(undated_mask.sum()),
            "mw_snapshot": round(float(np.nansum(snap_cap_all[undated_mask])), 1),
        },
        "complete_in_first_period": int((comp == 0).sum()),
        "periods": [periods[0], periods[-1]],
        "timeline": timeline_rows,
        "annual": annual_rows,
        "model_build_year": model_summary,
        "held_out": cross_validation_report(tr_reg, tr_area, tr_year, tr_dens, tr_mw),
        "density_by_build_year": dens_rows,
        "interval90_mw": ci90,
        "dating_check_default": {
            "n_val": int(ok_val.sum()),
            "median_err_yr": round(float(np.median(err_val)), 2) if len(err_val) else None,
            "within_1yr": round(float(np.mean(np.abs(err_val) <= 1)), 3) if len(err_val) else None,
        },
    }
    (SRC / "notebook_stats.json").write_text(json.dumps(nb_stats, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Prepared v13 quarterly timing sources in '{SRC}':")
    print(f"  dated: {int((comp >= 0).sum())} / {n} (never detected: {int(undated_mask.sum())})")
    print(f"  S1 post-onset bridged quarters: {int(bridged_cnt.sum())}, S1-vetoed glint spikes: {int(vetoed_cnt.sum())}")
    print(f"  S1+S2 mid-timeline drops: {int(dip_s1.sum())}")
    print(f"  total capacity (build year, timed subset): {(tagged_mw + est_mw_by)/1000:.2f} GW (90% CI {ci90[0]/1000:.2f}-{ci90[1]/1000:.2f} GW)")
    print(f"  timeline: {periods[0]} ({timeline_rows[0]['capacity_mw']:.1f} MW) -> {periods[-1]} ({timeline_rows[-1]['capacity_mw']:.1f} MW), strictly monotonic")
    print(f"  OSM start_date check: n={int(ok_val.sum())}, median err={np.median(err_val):+.1f} yr, within 1 yr={np.mean(np.abs(err_val)<=1)*100:.1f}%")


if __name__ == "__main__":
    main()
