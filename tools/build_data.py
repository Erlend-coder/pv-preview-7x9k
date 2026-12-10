"""Rebuild the Floating PV Atlas v5 data, exports and statistics (Python 3, no dependencies).

Usage:
  python tools/build_data.py [fpv_water_matches.geojson] [fpv_matched_water_bodies.geojson]
Defaults: source/fpv_water_matches.geojson and downloads/fpv_water_bodies.geojson.

Inputs are the outputs of the single-script water matcher (Water_body_coverage.py):
  fpv_water_matches.geojson         one feature per FPV system with match/coverage fields
  fpv_matched_water_bodies.geojson  the matched water polygons, linked via water_ids
and, written by tools/prepare_sources.py into source/:
  fpv_timing_per_system.csv           capacity with the build year and the completion half-year per system
  notebook_stats.json                 capacity timeline, SERIS comparison and report figures of the timing notebook
  fpv_capacity_estimate.csv           snapshot capacity table: tagged capacity, footprint, region, size class
  fpv_capacity_estimate_summary.json  density model of the snapshot, for systems outside the timing run
  osm_tags.json                       name, operator, start date, website and capacity tags from the Overpass extract

Capacity per system:
  tagged      recorded in OpenStreetMap (capacity table of the OSM script; a plant whose floaters are mapped
              takes the higher of its own tag and the sum of the floaters' tags)
  estimated   no tag: footprint area x power density of the tagged systems of the same region and size, and
              of the same build year where Sentinel-2 gave one (timing notebook); the snapshot density where not

DC-equivalent capacity per system (dc), at the DEFAULT_ILR DC/AC ratio (model and scenario totals: dcAc in the statistics):
  tagged DC               as recorded
  tagged AC               scaled by the ratio
  tagged, no DC/AC unit   the likely-AC share of the system scaled by the ratio
  estimated               footprint area x the DC-only density model (trained on the confirmed-DC plants)
  The timeline, the annual series and the regional totals carry the matching dc_equivalent figures.
"""
import argparse
import collections
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import re
import statistics

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = 'v13 • quarterly Sentinel-2 + Sentinel-1 timing (8 Dec 2026)'
NAMES = {'Iran, Islamic Republic of': 'Iran', 'Korea, Republic of': 'South Korea',
         'Palestine, State of': 'Palestine', 'Russian Federation': 'Russia',
         'Syrian Arab Republic': 'Syria', 'Taiwan, Province of China': 'Taiwan',
         'Tanzania, United Republic of': 'Tanzania', 'Viet Nam': 'Vietnam'}
COLS = [('site_id', 'id'), ('osm_url', 'osm'), ('name', 'name'), ('operator', 'op'),
        ('start_date', 'sd'), ('website', 'web'), ('country_code', 'cc'), ('country', 'cn'), ('country_method', 'cm'),
        ('osm_power_tag', 'pw'), ('latitude', 'lat'), ('longitude', 'lon'),
        ('mapped_area_ha', 'a'), ('capacity_source', 'src'), ('recorded_capacity_mw', 'cap'),
        ('estimated_capacity_mw', 'est'), ('estimate_basis', 'basis'), ('power_density_mw_ha', 'den'),
        ('estimated_capacity_snapshot_mw', 'est0'), ('region', 'rg'), ('size_class', 'sz'), ('footprint', 'fp'),
        ('build_start', 'bs'), ('build_quarter', 'bh'), ('build_quarters', 'bq'), ('build_year', 'by'),
        ('multi_stage_build', 'ms'), ('s1_bridged_quarters', 's1b'), ('mid_drop_s1_confirmed', 'dip'),
        ('host_water_class', 'cl'), ('host_water_kind', 'wk'), ('host_water_name', 'wn'),
        ('host_water_uid', 'wu'), ('host_water_area_ha', 'wa'), ('water_coverage_pct', 'cov'),
        ('fpv_systems_on_same_water', 'n'), ('total_fpv_area_ha_on_water', 'tot'),
        ('matched_water_bodies', 'mb'), ('water_source', 'ws'), ('water_match_method', 'wm'),
        ('match_stage', 'st'), ('host_water_outline_included', 'wg'),
        ('ocean_share_pct', 'osh'), ('distance_to_shore_m', 'sh'), ('shore_label', 'sl'),
        ('nearest_mapped_water_m', 'nw'), ('nearest_mapped_water_name', 'nwn'),
        ('nearest_mapped_water_kind', 'nwk'), ('unmatched_reason', 'why'),
        ('dc_equivalent_capacity_mw', 'dc'), ('relocation_note', 'relNote')]
# Display-only water outline simplification (downloads keep the full source geometry).
SMALL_WATER_M2 = 1e6     # water bodies under 1 km2: no simplification
COORD_DP = 6             # about 0.1 m
CAPACITY_KEYS = ('plant:output:electricity', 'generator:output:electricity', 'capacity:electricity', 'capacity')
AREA_TOL_HA = 5e-3        # small tolerance for minor OSM geometry edits between runs
DEFAULT_ILR = 1.25        # DC/AC ratio of the per-system DC-equivalent capacity and of the series derived from it
UNSPEC_UTILITY_MW = 10.0  # split unqualified OSM tags into small (<10 MW) vs utility-scale (>=10 MW) strata for EM


def number(value):
    if value is None or value == '':
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('Non-finite source number')
    return result


def capacity_kw(tag):
    """Capacity of an OSM tag value in kW, read as the OSM script reads it; None where there is no number."""
    if not tag:
        return None
    match = re.search(r'([0-9]*\.?[0-9]+)\s*(kw|mw|gw|w)?', str(tag).lower().replace(',', '.'))
    if not match:
        return None
    value, unit = float(match.group(1)), match.group(2)
    factor = {'gw': 1e6, 'mw': 1e3, 'kw': 1, 'w': 1e-3}.get(unit)
    return value * factor if factor else (value * 1000 if value < 1000 else value / 1000)


def polygons(g):
    if g['type'] == 'Polygon':
        return [g['coordinates']]
    if g['type'] == 'MultiPolygon':
        return g['coordinates']
    if g['type'] == 'GeometryCollection':
        return [p for child in g['geometries'] for p in polygons(child)]
    raise ValueError('Unsupported geometry: ' + g['type'])


def compact(polys):
    if not polys:
        raise ValueError('Empty geometry')
    return {'t': 'P' if len(polys) == 1 else 'M', 'c': polys[0] if len(polys) == 1 else polys}


def compact_geom(g):
    return compact(polygons(g))


def centroid(g):
    parts = []
    for poly in polygons(g):
        for i, ring in enumerate(poly):
            ox, oy = ring[0][:2]
            pts = [(x - ox, y - oy) for x, y, *rest in ring]
            pairs = list(zip(pts, pts[1:] + pts[:1]))
            cross = [x * v - u * y for (x, y), (u, v) in pairs]
            twice = math.fsum(cross)
            if twice == 0:
                continue
            cx = ox + math.fsum((a[0] + b[0]) * c for (a, b), c in zip(pairs, cross)) / (3 * twice)
            cy = oy + math.fsum((a[1] + b[1]) * c for (a, b), c in zip(pairs, cross)) / (3 * twice)
            parts.append((abs(twice) * (1 if i == 0 else -1), cx, cy))
    weight = math.fsum(a for a, _, _ in parts)
    if weight <= 0:
        raise ValueError('Degenerate polygon centroid')
    return (math.fsum(a * x for a, x, _ in parts) / weight,
            math.fsum(a * y for a, _, y in parts) / weight)


def simplify_ring(ring, tol_m):
    """Douglas-Peucker in a local metric frame; keeps closure and at least 4 points."""
    if tol_m <= 0 or len(ring) < 6:
        return ring
    kx = 111320 * max(math.cos(math.radians(ring[0][1])), 0.01)
    p = [(x * kx, y * 110540) for x, y, *_ in ring]
    keep = [False] * len(p)
    keep[0] = keep[-1] = True
    stack = [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = p[a], p[b]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        best, idx = -1.0, -1
        for i in range(a + 1, b):
            px, py = p[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / length if length else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if best > tol_m:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    out = [q for q, k in zip(ring, keep) if k]
    return out if len(out) >= 4 else ring


def display_water(g, area_m2):
    tol = 0 if not area_m2 or area_m2 < SMALL_WATER_M2 else min(25.0, max(5.0, math.sqrt(area_m2) / 1000))
    out = []
    for poly in polygons(g):
        rings = [[[round(x, COORD_DP), round(y, COORD_DP)] for x, y, *_ in simplify_ring(r, tol)] for r in poly]
        out.append(rings)
    return compact(out)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def load_fc(path):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if data.get('type') != 'FeatureCollection' or not data.get('features'):
        raise ValueError(f'{path}: expected a non-empty FeatureCollection')
    return data


def shore_bin(m):
    return 'unknown' if m is None else 'nearshore' if m < 1000 else 'coastal' if m < 10000 else 'offshore'


def snapshot_density(model, region, area_ha):
    """Power density (MW/ha) of the snapshot model: a trend in log10(area) per region, scaled to the tagged totals."""
    trend = model['trend_mw_ha_at_10ha_and_per_decade']
    a, b = trend.get(region, trend['_global'])
    scale = model['scale'].get(region, model['scale']['_global'])
    return scale * (a + b * (math.log10(area_ha) - 1))


def power_sources(source):
    """The capacity and timing tables, keyed by site id, and the notebook statistics."""
    with (source / 'fpv_capacity_estimate.csv').open(encoding='utf-8-sig') as f:
        table = {r['site_id']: r for r in csv.DictReader(f)}
    with (source / 'fpv_timing_per_system.csv').open(encoding='utf-8-sig') as f:
        timing = {r['site_id']: r for r in csv.DictReader(f)}
    if set(timing) - set(table):
        raise ValueError('Systems in the timing table that are not in the capacity table')
    for sid, t in timing.items():
        if abs(float(t['area_ha']) - float(table[sid]['area_ha'])) > AREA_TOL_HA:
            raise ValueError(f'{sid}: footprint differs between the timing run and the capacity table')
    return table, timing, json.loads((source / 'notebook_stats.json').read_text(encoding='utf-8'))


SIZE_HA = [0, .2, .5, 1, 2, 5, 10, 20, 50, 200, math.inf]
SIZE_LABELS = ['<0.2', '0.2-0.5', '0.5-1', '1-2', '2-5', '5-10', '10-20', '20-50', '50-200', '>=200']
FOOTPRINTS = {'plant_outline': 'plant outline', 'generators': 'floaters', 'input_polygon': 'generator polygon'}


def size_class(area_ha):
    """Size class of the OSM script: half-open bins, [x, y)."""
    return SIZE_LABELS[max(i for i, lo in enumerate(SIZE_HA) if area_ha >= lo)]


def FOOTPRINT_OF(source):
    for key, label in FOOTPRINTS.items():
        if str(source).startswith(key):
            return label
    return 'generator polygon'


def quarterly_series(q_path, ids):
    """The timing notebook's quarterly table for the systems in `ids`: its period labels, and per system the S1
    usability flag and the detected FPV area, the S2 and S1 detections and the observations per quarter."""
    if not q_path.exists():
        return [], {}
    out = {}
    with q_path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        periods = [c.removeprefix('f_') for c in reader.fieldnames if c.startswith('f_')]
        for r in reader:
            sid = r['site_id']
            if sid not in ids:
                continue
            out[sid] = {
                'u': int(r['s1_usable']),
                'f': [int(r[f'f_{p}']) for p in periods],
                's2': [int(r[f's2_{p}']) for p in periods],
                's1': [int(r[f's1_{p}']) for p in periods],
                'obs': [int(r[f'obs_{p}']) for p in periods],
            }
    return periods, out


def build(matches_path, water_path, source=ROOT / 'source'):
    matches = load_fc(matches_path)
    water_fc = load_fc(water_path)
    table, timing, nb = power_sources(source)
    summary = json.loads((source / 'fpv_capacity_estimate_summary.json').read_text(encoding='utf-8'))
    osm_tags = json.loads((source / 'osm_tags.json').read_text(encoding='utf-8'))
    bodies = {}
    for f in water_fc['features']:
        uid = f['properties']['uid']
        if uid in bodies:
            raise ValueError('Duplicate water uid: ' + uid)
        bodies[uid] = f
    systems, geoms, sets, water_of, used = [], {}, {}, {}, set()
    outside = set(table)             # capacity-table systems that get no atlas record
    outside_matches = []             # atlas systems that the capacity-table run dropped
    region_of = {}                   # country -> region, as the OSM script assigned it
    for t in table.values():
        region_of.setdefault(t['country'], collections.Counter())[t['region']] += 1
    region_of = {c: max(r, key=r.get) for c, r in region_of.items() if c}
    for feat in matches['features']:
        p = feat['properties']
        sid = f"{p['osm_type']}_{p['osm_id']}"
        if p['osm_type'] not in ('way', 'relation') or sid in geoms:
            raise ValueError('Invalid or duplicate OSM identity: ' + sid)
        lon, lat = centroid(feat['geometry'])
        area = number(p['fpv_area_m2']) / 10000
        name = p.get('country_name') or p.get('country_code') or 'Unknown'
        ids = p.get('water_ids') or []
        missing = [i for i in ids if i not in bodies]
        if missing:
            raise ValueError(f'{sid}: water ids not in water file: {missing}')
        tags = osm_tags.get(sid, {})
        row = {'id': sid, 'osm': f"https://www.openstreetmap.org/{p['osm_type']}/{p['osm_id']}",
               'name': p.get('name'), 'op': p.get('operator'), 'sd': p.get('start_date'), 'web': tags.get('website'),
               'cc': p.get('country_code'), 'cn': NAMES.get(name, name),
               'cm': p.get('country_method'), 'cl': p['classification'], 'pw': p.get('power'),
               'a': area, 'lat': lat, 'lon': lon,
               'wk': p.get('water_kind'), 'wn': p.get('water_name'), 'wu': p.get('water_uid'),
               'wa': number(p.get('water_area_ha')), 'cov': number(p.get('coverage_pct')),
               'n': p.get('fpv_systems_in_water'),
               'tot': number(p['total_fpv_area_m2']) / 10000 if p.get('total_fpv_area_m2') is not None else None,
               'mb': p.get('matched_water_bodies'), 'ws': p.get('water_source'),
               'wm': p.get('water_match_method'), 'st': p.get('match_stage'),
               'osh': number(p.get('ocean_share_pct')), 'sh': number(p.get('shore_distance_m')),
               'sl': p.get('shore_label'), 'nw': number(p.get('nearest_water_m')),
               'nwn': p.get('nearest_water_name'), 'nwk': p.get('nearest_water_kind'),
               'why': p.get('unmatched_reason'), 'wg': False}

        # --- capacity: the capacity table has the tagged value and the footprint; the timing run the build year
        row.update({'cap': None, 'est': None, 'basis': None, 'den': None, 'est0': None, 'bh': None, 'by': None, 'nd': None})
        if sid not in table:
            # In the water matches, but dropped by the later OSM run that made the capacity table: tagged from its
            # own OSM tag, else estimated with the snapshot density of its region and size (listed in the statistics).
            outside_matches.append(sid)
            row.update({'rg': region_of.get(name, 'Other'), 'sz': size_class(area), 'fp': FOOTPRINT_OF(p.get('footprint_source', ''))})
            kw = next((k for k in (capacity_kw(tags.get(key)) for key in CAPACITY_KEYS) if k is not None), None)
            if kw:
                row['cap'], row['den'] = kw / 1000, kw / 1000 / area
            elif area > 0:
                row['den'] = snapshot_density(summary['model'], row['rg'], area)
                row.update({'est': area * row['den'], 'est0': area * row['den'], 'basis': 'no build date'})
            else:
                raise ValueError(f'{sid}: neither a capacity tag nor an area to estimate from')
        else:
            outside.discard(sid)
            t = table[sid]
            if abs(number(t['area_ha']) - area) > AREA_TOL_HA:
                raise ValueError(f'{sid}: footprint differs between the capacity table and the water matcher')
            row['name'] = row['name'] or t['name'] or None
            row['op'] = row['op'] or tags.get('operator') or None
            row['sd'] = row['sd'] or tags.get('start_date') or None
            row.update({'rg': t['region'], 'sz': t['size_class'], 'fp': t['footprint']})
            if t['tagged_mw']:
                row['cap'], row['den'] = number(t['tagged_mw']), number(t['tagged_mw']) / area
                for key in CAPACITY_KEYS:     # the tag as written, when it is the value that is used
                    kw = capacity_kw(tags.get(key))
                    if kw is not None and abs(kw - row['cap'] * 1000) < 1:
                        row['ct'] = key + '=' + tags[key]
                        break
            elif t['source'] == 'estimated from area':
                row['est0'] = number(t['model_mw'])
                if sid in timing:
                    r = timing[sid]
                    row['est'], row['den'] = number(r['capacity_mw_build_year']), number(r['density_mw_ha'])
                    row['basis'] = 'build year'
                else:                          # not in the timing run: the density of the same region and size
                    if abs(number(t['model_density_mw_ha']) - snapshot_density(summary['model'], t['region'], area)) > 1e-3:
                        raise ValueError(f'{sid}: the snapshot model does not reproduce the capacity table')
                    row['est'], row['den'], row['basis'] = row['est0'], number(t['model_density_mw_ha']), 'no build date'
            if sid in timing:                           # period in which Sentinel-2 (+ post-onset S1) shows the system complete
                rt = timing[sid]
                built = rt['built']
                if built.startswith('complete in '):
                    row['bh'] = built.removeprefix('complete in ')
                else:
                    row['nd'] = True                    # in the Sentinel-2 series, but never detected
                if rt.get('build_start'):
                    row['bs'] = rt['build_start']
                if rt.get('build_quarters') not in (None, ''):
                    row['bq'] = int(float(rt['build_quarters']))
                if rt.get('multistage') in ('1', 'True', 'true', 1, True):
                    row['ms'] = True
                if rt.get('s1_bridged_quarters') not in (None, ''):
                    b_cnt = int(float(rt['s1_bridged_quarters']))
                    if b_cnt:
                        row['s1b'] = b_cnt
                if rt.get('dip_s1') in ('1', 'True', 'true', 1, True):
                    row['dip'] = True
                    if rt.get('dip_depth_pct') not in (None, ''):
                        row['dd'] = round(float(rt['dip_depth_pct']), 1)
                if rt.get('relocation_quarter'):
                    row['rel'] = rt['relocation_quarter']
                if rt.get('relocation_note'):
                    row['relNote'] = rt['relocation_note']
        row['src'] = 'tagged' if row['cap'] is not None else 'estimated' if row['est'] is not None else 'none'
        row['by'] = int(row['bh'][:4]) if row['bh'] else None
        geoms[sid] = compact_geom(feat['geometry'])
        inland = [i for i in ids if (bodies[i]['properties'].get('kind') != 'ocean')]
        if inland:
            key = p.get('water_uid') or hashlib.sha256(encode(sorted(inland)).encode()).hexdigest()[:16]
            members = sorted(inland)
            if key in sets and sets[key] != members:
                raise ValueError('Inconsistent water set for ' + key)
            sets[key] = members
            water_of[sid] = key
            used.update(inland)
            row['wg'] = True
        systems.append({k: v for k, v in row.items() if v is not None and v != ''})
    if outside:
        print(f'In the capacity table but not in the water matches, so not on the atlas: {sorted(outside)}')
    if outside_matches:
        print(f'On the atlas but not in the capacity table (tag or snapshot density used): {outside_matches}')
    shapes = {}
    for uid in sorted(used):
        f = bodies[uid]
        pr = f['properties']
        shapes[uid] = {'k': pr.get('kind'), 'n': pr.get('name'), 'g': display_water(f['geometry'], number(pr.get('area_m2')))}
    water_sets = {k: [shapes[u] for u in v] for k, v in sets.items()}

    distinct = {}
    for s in systems:
        if s['cl'] == 'lake_or_reservoir' and s.get('wu') and s.get('cov') is not None:
            prior = distinct.get(s['wu'])
            if prior is not None and prior != s['cov']:
                raise ValueError('Inconsistent shared-water coverage: ' + s['wu'])
            distinct[s['wu']] = s['cov']
    valid = [v for v in distinct.values() if 0 <= v <= 100]
    excluded = [{'water_uid': k, 'coverage_pct': v} for k, v in distinct.items() if not 0 <= v <= 100]
    classes = dict(collections.Counter(s['cl'] for s in systems))
    for k in ('lake_or_reservoir', 'river', 'other_water', 'ocean', 'unmatched'):
        classes.setdefault(k, 0)
    tagged = [s for s in systems if s.get('cap') is not None]
    estimated = [s for s in systems if s.get('est') is not None]
    dc_re = re.compile(r'(?:g|m|k)?wp\b|\bdc\b|(?:g|m|k)?w\s*dc\b|(?:g|m|k)?wc\b', re.I)
    ac_re = re.compile(r'(?:g|m|k)?w\s*ac\b|\bac\b|mva\b|kva\b', re.I)
    props_by_id = {f"{f['properties']['osm_type']}_{f['properties']['osm_id']}": f['properties'] for f in matches['features']}
    dc_n = ac_n = unq_n = 0
    dc_mw = ac_mw = unq_mw = 0.0
    for s in tagged:
        p_raw = props_by_id.get(s['id'], {})
        t_raw = osm_tags.get(s['id'], {})
        raw_vals = ' | '.join(
            str(v).strip() for src_d in (p_raw, t_raw) for k in CAPACITY_KEYS
            for v in (src_d.get(k),) if v not in (None, '', 'yes')
        )
        if dc_re.search(raw_vals):
            dc_n += 1
            dc_mw += s['cap']
        elif ac_re.search(raw_vals):
            ac_n += 1
            ac_mw += s['cap']
        else:
            unq_n += 1
            unq_mw += s['cap']
    dc_ac = {
        'dc': {'n': dc_n, 'mw': round(dc_mw, 3)},
        'ac': {'n': ac_n, 'mw': round(ac_mw, 3)},
        'unqualified': {'n': unq_n, 'mw': round(unq_mw, 3)},
        'estimated': {'n': len(estimated), 'mw': round(math.fsum(s['est'] for s in estimated), 3)},
    }
    # Proper DC-only Huber density model (log10 area + build year + regional scaling), matching prepare_v6_timing.py
    def _solve_nxn(A, rhs):
        k = len(rhs)
        M = [row[:] + [rhs[i]] for i, row in enumerate(A)]
        for col in range(k):
            piv = max(range(col, k), key=lambda r: abs(M[r][col]))
            M[col], M[piv] = M[piv], M[col]
            d = M[col][col] or 1e-12
            for j in range(col, k + 1):
                M[col][j] /= d
            for r in range(k):
                if r != col:
                    f = M[r][col]
                    for j in range(col, k + 1):
                        M[r][j] -= f * M[col][j]
        return [M[i][k] for i in range(k)]

    def _huber_fit_3(rows, c=1.345):
        w = [1.0] * len(rows)
        b = [0.0, 0.0, 0.0]
        for _ in range(100):
            AtA = [[sum(w[i] * rows[i][r] * rows[i][col] for i in range(len(rows))) for col in range(3)] for r in range(3)]
            Aty = [sum(w[i] * rows[i][r] * rows[i][3] for i in range(len(rows))) for r in range(3)]
            nb = _solve_nxn(AtA, Aty)
            if max(abs(nb[j] - b[j]) for j in range(3)) < 1e-10:
                b = nb
                break
            b = nb
            res = [rows[i][3] - (b[0] * rows[i][0] + b[1] * rows[i][1] + b[2] * rows[i][2]) for i in range(len(rows))]
            med = statistics.median(res)
            sc = 1.4826 * statistics.median(abs(r - med) for r in res) + 1e-9
            w = [1.0 if abs(r) <= c * sc else c * sc / max(abs(r), 1e-12) for r in res]
        return b

    def _start_year(s):
        return int(s['bs'][:4]) if s.get('bs') else s.get('by')

    def _fit_dc_huber(train_rows):
        def feat(s):
            return (1.0, math.log10(s['a']) - 1.0, (_start_year(s) or 2021) - 2021.0)
        trend = {'_global': _huber_fit_3([(*feat(s), s['den']) for s in train_rows])}
        for rg in sorted({s['rg'] for s in train_rows}):
            sub = [s for s in train_rows if s['rg'] == rg]
            if len(sub) >= 40:
                trend[rg] = _huber_fit_3([(*feat(s), s['den']) for s in sub])

        def raw(s):
            b = trend.get(s['rg'], trend['_global'])
            x0, x1, x2 = feat(s)
            return b[0] * x0 + b[1] * x1 + b[2] * x2

        scale = {'_global': math.fsum(s['cap'] for s in train_rows) / math.fsum(s['a'] * raw(s) for s in train_rows)}
        for rg in sorted({s['rg'] for s in train_rows}):
            sub = [s for s in train_rows if s['rg'] == rg]
            if len(sub) >= 8:
                scale[rg] = math.fsum(s['cap'] for s in sub) / math.fsum(s['a'] * raw(s) for s in sub)

        def pred_d(s):
            return max(0.1, raw(s) * scale.get(s['rg'], scale['_global']))
        return trend, scale, pred_d

    dc_sys_list, ac_sys_list, unspec_sys_list = [], [], []
    for s in tagged:
        p_raw = props_by_id.get(s['id'], {})
        t_raw = osm_tags.get(s['id'], {})
        raw_vals = ' | '.join(
            str(v).strip() for src_d in (p_raw, t_raw) for k in CAPACITY_KEYS
            for v in (src_d.get(k),) if v not in (None, '', 'yes')
        )
        if dc_re.search(raw_vals):
            dc_sys_list.append(s)
        elif ac_re.search(raw_vals):
            ac_sys_list.append(s)
        else:
            unspec_sys_list.append(s)

    dc_train = [s for s in dc_sys_list if _start_year(s) and s.get('den') and 0.3 <= s['den'] <= 3.0]
    dc_total_mw = dc_tag_total_mw = None
    if len(dc_train) >= 15 and unspec_sys_list:
        dc_trend, dc_scale, dc_pred_d = _fit_dc_huber(dc_train)
        # 5-fold x 10-repeat CV on confirmed DC plants
        cv_sum = [0.0] * len(dc_train)
        cv_ratios = []
        for seed in range(10):
            rng = random.Random(seed)
            idx = list(range(len(dc_train)))
            rng.shuffle(idx)
            p_cv = [0.0] * len(dc_train)
            for k_f in range(5):
                te = set(idx[k_f::5])
                tr_sub = [dc_train[i] for i in range(len(dc_train)) if i not in te]
                _, _, pd_f = _fit_dc_huber(tr_sub)
                for i in te:
                    p_cv[i] = dc_train[i]['a'] * pd_f(dc_train[i])
                    cv_sum[i] += p_cv[i]
            cv_ratios.append(math.fsum(p_cv) / math.fsum(s['cap'] for s in dc_train))
        cv_ratio = round(sum(cv_ratios) / len(cv_ratios), 4)

        tr_logres = [math.log(s['den'] / dc_pred_d(s)) for s in dc_train]
        med = statistics.median(tr_logres)
        sigma = max(0.08, 1.4826 * statistics.median(abs(r - med) for r in tr_logres))

        def _run_stratified_em(pairs, sig, ilr_val, iters=80):
            shift = math.log(ilr_val)
            p_map = {}
            strata = (
                [x for x in pairs if x[0]['cap'] < UNSPEC_UTILITY_MW],
                [x for x in pairs if x[0]['cap'] >= UNSPEC_UTILITY_MW],
            )
            for sub in strata:
                if not sub:
                    continue
                pi_ac = 0.5
                p_sub = [0.5] * len(sub)
                for _ in range(iters):
                    p_sub = []
                    for _, df in sub:
                        ldc = (1.0 - pi_ac) * math.exp(-0.5 * (df / sig) ** 2)
                        lac = pi_ac * math.exp(-0.5 * ((df + shift) / sig) ** 2)
                        p_sub.append(lac / (ldc + lac) if (ldc + lac) > 0 else 0.0)
                    pi_ac = sum(p_sub) / len(p_sub)
                for (u, _), p in zip(sub, p_sub):
                    p_map[u['id']] = p
            return p_map

        unspec_ok = [
            (s, math.log(s['den'] / dc_pred_d(s)) - med)
            for s in unspec_sys_list if _start_year(s) and s.get('den') and 0.3 <= s['den'] <= 3.0
        ]
        est_dc_mw = math.fsum(s['a'] * dc_pred_d(s) for s in estimated)
        ac_dc_pred_mw = math.fsum(s['a'] * dc_pred_d(s) for s in ac_sys_list)
        unspec_dc_pred_mw = math.fsum(s['a'] * dc_pred_d(s) for s in unspec_sys_list)
        est_uplift = round(max(0.0, est_dc_mw - dc_ac['estimated']['mw']), 2)
        base_tot_mw = dc_mw + ac_mw + unq_mw + dc_ac['estimated']['mw']
        non_dc_sys = ac_sys_list + unspec_sys_list + estimated
        non_dc_preds = [s['a'] * dc_pred_d(s) for s in non_dc_sys]
        dc_only_tot_mw = round(dc_mw + math.fsum(non_dc_preds), 2)
        log_ratios = [math.log(dc_train[i]['cap'] / (cv_sum[i] / 10.0)) for i in range(len(dc_train))]
        lr_shift = math.log(math.fsum(math.exp(r) for r in log_ratios) / len(log_ratios))
        log_ratios_c = [r - lr_shift for r in log_ratios]
        unspec_em_elig = [s for s in unspec_sys_list if _start_year(s) and s.get('den') and 0.3 <= s['den'] <= 3.0]
        rng_ci = random.Random(1)
        sims_hyb, sims_dconly = [], []
        for _ in range(500):
            b_tr = [dc_train[rng_ci.randrange(len(dc_train))] for _ in range(len(dc_train))]
            _, _, pd_b = _fit_dc_huber(b_tr)
            b_lr = [math.log(s['den'] / pd_b(s)) for s in b_tr]
            b_med = statistics.median(b_lr)
            b_sig = max(0.08, 1.4826 * statistics.median(abs(r - b_med) for r in b_lr))
            un_ok_b = [(s, math.log(s['den'] / pd_b(s)) - b_med) for s in unspec_em_elig]
            p_b = _run_stratified_em(un_ok_b, b_sig, DEFAULT_ILR, iters=40)
            un_ac_mw = math.fsum(s['cap'] for s, _ in un_ok_b if rng_ci.random() < p_b[s['id']])
            est_sim = math.fsum(s['a'] * pd_b(s) * math.exp(rng_ci.choice(log_ratios_c)) for s in estimated)
            sims_hyb.append(dc_mw + ac_mw * DEFAULT_ILR + unq_mw + un_ac_mw * (DEFAULT_ILR - 1.0) + est_sim)
            sims_dconly.append(dc_mw + math.fsum(s['a'] * pd_b(s) * math.exp(rng_ci.choice(log_ratios_c)) for s in non_dc_sys))
        sims_hyb.sort()
        sims_dconly.sort()
        dc_equiv_ci90 = [round(sims_hyb[int(0.05 * len(sims_hyb))], 1), round(sims_hyb[int(0.95 * len(sims_hyb))], 1)]
        dc_only_ci90 = [round(sims_dconly[int(0.05 * len(sims_dconly))], 1), round(sims_dconly[int(0.95 * len(sims_dconly))], 1)]

        by_ilr = {}
        p_ac_default, likely_ac_default = {}, 0.0
        for ilr in (1.15, 1.20, 1.25, 1.30):
            p_map = _run_stratified_em(unspec_ok, sigma, ilr, iters=80)
            p_ac = [p_map[s['id']] for s, _ in unspec_ok]
            pi_ac = sum(p_ac) / len(p_ac)
            likely_ac_mw = math.fsum(p_map[s['id']] * s['cap'] for s, _ in unspec_ok)
            likely_ac_mw_pct = 100.0 * likely_ac_mw / unq_mw if unq_mw else 0.0
            if abs(ilr - DEFAULT_ILR) < 1e-9:          # the ratio of the per-system values
                p_ac_default = p_map
                likely_ac_default = likely_ac_mw
            by_ilr[f'{ilr:.2f}'] = {
                'piAcPct': round(100.0 * pi_ac, 1),
                'likelyAcMwPct': round(likely_ac_mw_pct, 1),
                'likelyAcN': sum(p >= 0.5 for p in p_ac),
                'likelyAcMW': round(likely_ac_mw, 2),
                'acUpliftMW': round(ac_mw * (ilr - 1.0), 2),
                'unspecUpliftMW': round(likely_ac_mw * (ilr - 1.0), 2),
                'estDcUpliftMW': est_uplift,
            }
        dc_ac['model'] = {
            'trainN': len(dc_train),
            'cvRatio': cv_ratio,
            'sigmaLog': round(sigma, 3),
            'dcOnly': {
                'totalMW': dc_only_tot_mw,
                'upliftMW': round(dc_only_tot_mw - base_tot_mw, 2),
                'acPredMW': round(ac_dc_pred_mw, 2),
                'unspecPredMW': round(unspec_dc_pred_mw, 2),
                'estPredMW': round(est_dc_mw, 2),
                'interval90MW': dc_only_ci90,
            },
            'byIlr': by_ilr,
        }
        # DC-equivalent capacity per system at the default ratio (see the module docstring)
        for s in dc_sys_list:
            s['dc'] = s['cap']
        for s in ac_sys_list:
            s['dc'] = round(s['cap'] * DEFAULT_ILR, 4)
        for s in unspec_sys_list:
            s['dc'] = round(s['cap'] * (1.0 + p_ac_default.get(s['id'], 0.0) * (DEFAULT_ILR - 1.0)), 4)
        for s in estimated:
            s['dc'] = round(s['a'] * dc_pred_d(s), 4)
        dc_total_mw = math.fsum(s['dc'] for s in systems if 'dc' in s)
        dc_tag_total_mw = math.fsum(s['dc'] for s in tagged)
        expected = (base_tot_mw + (ac_mw + likely_ac_default) * (DEFAULT_ILR - 1.0)
                    + est_dc_mw - dc_ac['estimated']['mw'])
        if abs(dc_total_mw - expected) > 1e-2:      # the per-system values are rounded to 4 decimals
            raise ValueError(f'The DC-equivalent capacity per system adds up to {dc_total_mw:.3f} MW, '
                             f'not to the DC-adjusted total {expected:.3f} MW')
        dc_ac.update({'defaultIlr': DEFAULT_ILR, 'dcEquivalentMW': round(dc_total_mw, 3),
                      'dcEquivalentTagMW': round(dc_tag_total_mw, 3), 'interval90MW': dc_equiv_ci90})
    for s in tagged:
        if s['id'] in timing and abs(s['cap'] - number(timing[s['id']]['capacity_mw_build_year'])) > 1e-9:
            raise ValueError(f"{s['id']}: tagged capacity differs between the capacity table and the timing notebook")
    if abs(math.fsum(s['cap'] for s in tagged if s['id'] in timing) - nb['tagged']['mw']) > 1e-6:
        raise ValueError('The tagged capacity of the atlas differs from the timing notebook')
    regions = []
    order = sorted({s['rg'] for s in systems}, key=lambda r: -math.fsum(s.get('cap', 0) + s.get('est', 0) for s in systems if s['rg'] == r))
    for r in order:
        rows = [s for s in systems if s['rg'] == r]
        region = {'r': r, 'n': len(rows), 'tagN': sum(s.get('cap') is not None for s in rows),
                  'tagMW': math.fsum(s.get('cap', 0) for s in rows), 'estN': sum(s.get('est') is not None for s in rows),
                  'estMW': math.fsum(s.get('est', 0) for s in rows)}
        if dc_total_mw is not None:
            region.update({'dcTagMW': math.fsum(s['dc'] for s in rows if s.get('cap') is not None),
                           'dcEstMW': math.fsum(s['dc'] for s in rows if s.get('est') is not None)})
        regions.append(region)
    timeline = [dict(t) for t in nb['timeline']]
    periods = [t['period'] for t in timeline]
    # The timing notebook's quarterly table: the S1 + S2 series behind data/timeseries.js, and the detected area
    # per quarter that decides when a system's DC uplift enters the DC-equivalent timeline
    q_path = source / 'fpv_quarterly_clean.csv'
    q_periods, ts_by_id = quarterly_series(q_path, geoms)
    annual = [dict(a) for a in nb['annual']]
    country_timelines = {}
    if timeline and dc_total_mw is not None:
        # DC-equivalent timeline: the notebook's as-reported curve plus the DC uplift of every system, counted with the
        # exact same monotonic footprint share as prepare_v6_timing.py (nothing before build_start, running max of
        # detected area / reference area while under construction, 1.0 from build_end on; undated in the final period).
        idx = {p: i for i, p in enumerate(periods)}
        up_all, up_tag = [0.0] * len(timeline), [0.0] * len(timeline)
        ct_raw = {}
        for s in systems:
            if 'dc' not in s:
                continue
            uplift = s['dc'] - (s.get('cap', 0) + s.get('est', 0))
            dc_val = s['dc']
            ct = ct_raw.setdefault(s['cn'], {'t': [0.0] * len(timeline), 'r': [0.0] * len(timeline), 'n': [0] * len(timeline)})
            if not s.get('bh') or s['bh'] not in idx:
                up_all[-1] += uplift
                ct['t'][-1] += dc_val
                if s.get('cap') is not None:
                    up_tag[-1] += uplift
                    ct['r'][-1] += dc_val
                ct['n'][-1] += 1
                continue
            complete = idx[s['bh']]
            start = min(complete, idx[s['bs']]) if s.get('bs') in idx else 0
            built = ts_by_id.get(s['id'], {}).get('f')
            fp = s['a'] * 1e4
            ref = fp
            if built:
                pos = [v for v in built if v > 0]
                if pos:
                    if 0 < fp < 2500.0:
                        top4 = statistics.median(pos)
                    else:
                        top4 = max(statistics.median(sorted(pos)[-min(4, len(pos)):]), max(built[-min(3, len(built)):]))
                    ref = min(fp, top4) if fp > 0 else top4
            run_max = 0.0
            for i in range(start, len(timeline)):
                if i >= complete:
                    share = 1.0
                elif not built or ref <= 0:
                    share = 0.0
                else:
                    run_max = max(run_max, min(1.0, max(0.0, built[i] / ref)))
                    share = run_max
                up_all[i] += share * uplift
                ct['t'][i] += share * dc_val
                if s.get('cap') is not None:
                    up_tag[i] += share * uplift
                    ct['r'][i] += share * dc_val
                if i >= complete:
                    ct['n'][i] += 1
        for t, u_all, u_tag in zip(timeline, up_all, up_tag):
            t['dc_mw'] = round(t['capacity_mw'] + u_all, 3)
            t['dc_tagged_mw'] = round(t['tagged_mw'] + u_tag, 3)
        for cn, d in sorted(ct_raw.items()):
            if any(b < a - 1e-6 for a, b in zip(d['t'], d['t'][1:])) or any(b < a - 1e-6 for a, b in zip(d['r'], d['r'][1:])):
                raise ValueError(f'Country timeline is not monotonic for {cn}')
            country_timelines[cn] = {'t': [round(v, 2) for v in d['t']], 'r': [round(v, 2) for v in d['r']], 'n': d['n']}
    if timeline:
        # Include undated verified systems (recent additions & small/undetected arrays) in the final period
        timeline[-1]['capacity_mw'] = round(math.fsum(s['cap'] for s in tagged) + math.fsum(s['est'] for s in estimated), 2)
        timeline[-1]['tagged_mw'] = round(math.fsum(s['cap'] for s in tagged), 2)
        timeline[-1]['systems_complete'] = len(systems)
        timeline[-1]['systems_under_construction'] = 0
        if dc_total_mw is not None:
            timeline[-1].update({'dc_mw': round(dc_total_mw, 2), 'dc_tagged_mw': round(dc_tag_total_mw, 2)})
            if any(b['dc_mw'] < a['dc_mw'] - 1e-6 for a, b in zip(timeline, timeline[1:])):
                raise ValueError('The DC-equivalent capacity timeline must be monotonic')
            for i, t in enumerate(timeline):
                ct_tot = math.fsum(d['t'][i] for d in country_timelines.values())
                ct_tag = math.fsum(d['r'][i] for d in country_timelines.values())
                ct_n = sum(d['n'][i] for d in country_timelines.values())
                if abs(ct_tot - t['dc_mw']) > 0.5 or abs(ct_tag - t['dc_tagged_mw']) > 0.5 or ct_n != t['systems_complete']:
                    raise ValueError(f"Country timelines sum mismatch at {t['period']}: "
                                     f"tot={ct_tot:.2f} vs {t['dc_mw']:.2f}, tag={ct_tag:.2f} vs {t['dc_tagged_mw']:.2f}, n={ct_n} vs {t['systems_complete']}")
            for a in annual:                          # year X = mean of X Q4 and X+1 Q1, as for the reported series
                ends = [i for i, p in enumerate(periods) if p.startswith(str(a['year']))]
                if ends and ends[-1] + 1 < len(timeline):
                    a['inventory_dc_mw'] = round((timeline[ends[-1]]['dc_mw'] + timeline[ends[-1] + 1]['dc_mw']) / 2, 3)

    dc_dated = [s for s in dc_sys_list if _start_year(s) is not None and s.get('den') is not None]
    density_by_year_dc = []
    for y in sorted({_start_year(s) for s in dc_dated}):
        sub_all = [s['den'] for s in dc_dated if _start_year(s) == y]
        sub_as = [s['den'] for s in dc_dated if _start_year(s) == y and s['rg'] == 'Asia']
        sub_eu = [s['den'] for s in dc_dated if _start_year(s) == y and s['rg'] == 'Europe']
        sub_ot = [s['den'] for s in dc_dated if _start_year(s) == y and s['rg'] not in ('Asia', 'Europe')]
        density_by_year_dc.append({
            'cohort': 'by 2017 or earlier' if y == 2017 else str(y),
            'year': y,
            'all_mw_ha': round(statistics.median(sub_all), 2) if sub_all else None,
            'n': len(sub_all),
            'asia_mw_ha': round(statistics.median(sub_as), 2) if sub_as else None,
            'n_asia': len(sub_as),
            'europe_mw_ha': round(statistics.median(sub_eu), 2) if sub_eu else None,
            'n_europe': len(sub_eu),
            'other_mw_ha': round(statistics.median(sub_ot), 2) if sub_ot else None,
            'n_other': len(sub_ot),
        })
    meta = {'n': len(systems), 'countries': len({s.get('cc') for s in systems}),
            'areaHa': math.fsum(s['a'] for s in systems),
            'capMW': math.fsum(s['cap'] for s in tagged), 'capN': len(tagged),
            'estMW': math.fsum(s['est'] for s in estimated), 'estN': len(estimated),
            'estSnapshotMW': math.fsum(s['est0'] for s in systems if s.get('est0') is not None),
            'estNoBuildDateN': sum(s.get('basis') == 'no build date' for s in systems),
            'neverDetectedN': sum(bool(s.get('nd')) for s in systems),
            'untimedN': sum(s.get('cap') is not None or s.get('est') is not None for s in systems if not s.get('bh')),
            'capNoneN': sum(s['src'] == 'none' for s in systems),
            'classes': classes,
            'snapshot': SNAPSHOT, 'osmExtractDate': (summary.get('osm_base') or '')[:10] or None,
            'inlandN': sum(s['cl'] not in ('ocean', 'unmatched') for s in systems),
            'oceanN': classes['ocean'],
            'shoreClasses': dict(collections.Counter(shore_bin(s.get('sh')) for s in systems if s['cl'] == 'ocean')),
            'matchMethods': dict(collections.Counter(s.get('wm', 'none') for s in systems)),
            'matchStages': dict(sorted(collections.Counter(s.get('st', 'unmatched') for s in systems).items())),
            'waterSources': dict(collections.Counter(s.get('ws', 'none') for s in systems)),
            'countryOutsideN': sum(s.get('cm') not in (None, 'inside') for s in systems),
            'waterBodiesN': len(bodies), 'waterBodiesInlandN': len(used),
            'waterGroupsN': len({s['wu'] for s in systems if s.get('wu')}),
            'coverage': {'distinctN': len(distinct), 'validN': len(valid), 'excludedN': len(excluded),
                         'mean': statistics.mean(valid) if valid else None,
                         'median': statistics.median(valid) if valid else None,
                         'max': max(valid) if valid else None, 'excluded': excluded},
            'waterOutlineN': len(water_of),
            'missingInlandOutlineN': sum(s['cl'] not in ('ocean', 'unmatched') and not s['wg'] for s in systems),
            'footprints': dict(collections.Counter(s.get('fp', 'unknown') for s in systems)),
            'outsideCapacityTable': outside_matches,
            'byRegion': regions,
            'dcAc': dc_ac,
            'cadence': nb.get('cadence', 'quarter'),
            'midDropS1N': sum(bool(s.get('dip')) for s in systems),
            's1BridgedN': sum(bool(s.get('s1b')) for s in systems),
            'builtBy': dict(collections.Counter(s['bh'] for s in systems if s.get('bh'))),
            'timeline': timeline, 'countryTimelines': country_timelines, 'annual': annual,
            'capacity': {'interval90MW': nb['interval90_mw'], 'neverDetectedN': nb['never_detected']['n'],
                         'settings': nb['settings'], 'modelBuildYear': nb['model_build_year'],
                         'heldOut': nb['held_out'][0],
                         'densityByBuildYear': density_by_year_dc or nb['density_by_build_year'],
                         'densityByBuildYearAll': nb['density_by_build_year'],
                         'datingCheck': nb['dating_check_default'], 'notebook': nb['notebook']},
            'sourceSHA256': {'matches': hashlib.sha256(Path(matches_path).read_bytes()).hexdigest(),
                             'waterBodies': hashlib.sha256(Path(water_path).read_bytes()).hexdigest()}}
    data, dl = ROOT / 'data', ROOT / 'downloads'
    data.mkdir(exist_ok=True)
    dl.mkdir(exist_ok=True)
    for filename, variables in [('systems.js', {'FPV_META': meta, 'FPV_SYSTEMS': systems}),
                                ('geometry.js', {'FPV_GEOM': geoms}),
                                ('water.js', {'FPV_WATER_SETS': water_sets, 'FPV_WATER_OF': water_of})]:
        (data / filename).write_text(''.join(f'window.{k}={encode(v)};\n' for k, v in variables.items()), encoding='utf8')

    # Lazy-loaded quarterly S2 + S1 time series per system (data/timeseries.js + downloadable CSV)
    if q_path.exists():
        (data / 'timeseries.js').write_text(
            f'window.FPV_TS={encode({"periods": q_periods, "byId": ts_by_id})};\n', encoding='utf8'
        )
        (dl / 'fpv_quarterly_timeseries.csv').write_bytes(q_path.read_bytes())
    def export_val(s, key):
        if s.get('cap') is None and s.get('dc') is not None:
            if key == 'est':
                return s['dc']
            if key == 'den' and s.get('a'):
                return round(s['dc'] / s['a'], 4)
        return s.get(key)

    with (dl / 'fpv_systems.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow([name for name, _ in COLS])
        writer.writerows([['' if (v := export_val(s, key)) is None else v for _, key in COLS] for s in systems])
    features = []
    for feat, s in zip(matches['features'], systems):
        out = dict(feat)
        props = dict(feat['properties'])
        for name, key in COLS:
            props.setdefault(name, export_val(s, key))
        out['properties'] = props
        features.append(out)
    (dl / 'fpv_systems.geojson').write_text(encode({'type': 'FeatureCollection', 'features': features}), encoding='utf8')
    (dl / 'statistics.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf8')
    with (dl / 'fpv_capacity_timeline.csv').open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        dc_cols = [('dc_equivalent_mw', 'dc_mw'), ('dc_equivalent_tagged_mw', 'dc_tagged_mw')] if timeline and 'dc_mw' in timeline[-1] else []
        w.writerow(['period', 'capacity_mw', 'tagged_mw', 'estimated_mw', 'systems_complete',
                    'systems_under_construction'] + [name for name, _ in dc_cols])
        w.writerows([[t['period'], t['capacity_mw'], t['tagged_mw'], round(t['capacity_mw'] - t['tagged_mw'], 5),
                      t['systems_complete'], t['systems_under_construction']] + [t[key] for _, key in dc_cols] for t in timeline])
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return meta


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('matches', nargs='?', type=Path, default=ROOT / 'source/fpv_water_matches.geojson')
    ap.add_argument('water', nargs='?', type=Path, default=ROOT / 'downloads/fpv_water_bodies.geojson')
    a = ap.parse_args()
    build(a.matches, a.water)
