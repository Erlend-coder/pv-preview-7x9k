"""Validate the v13 build against its source files and check that the rebuild is deterministic."""
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
src = json.loads((ROOT / 'source/fpv_water_matches.geojson').read_text())['features']
bodies = {f['properties']['uid']: f for f in json.loads((ROOT / 'downloads/fpv_water_bodies.geojson').read_text())['features']}


def var(file, name):
    text = (ROOT / file).read_text()
    return json.JSONDecoder().raw_decode(text.split('window.' + name + '=', 1)[1])[0]


def table(name):
    with (ROOT / 'source' / name).open(encoding='utf-8-sig', newline='') as f:
        return {r['site_id']: r for r in csv.DictReader(f)}


def close(a, b, tol=1e-9):
    return math.isclose(a, b, abs_tol=tol)


S, meta = var('data/systems.js', 'FPV_SYSTEMS'), var('data/systems.js', 'FPV_META')
G, sets, of = var('data/geometry.js', 'FPV_GEOM'), var('data/water.js', 'FPV_WATER_SETS'), var('data/water.js', 'FPV_WATER_OF')
exp = json.loads((ROOT / 'downloads/fpv_systems.geojson').read_text())['features']
with (ROOT / 'downloads/fpv_systems.csv').open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f))
cap, timing = table('fpv_capacity_estimate.csv'), table('fpv_timing_per_system.csv')
nb = json.loads((ROOT / 'source/notebook_stats.json').read_text())
assert len(src) == len(S) == len(G) == len(exp) == len(rows) == meta['n']
assert len({s['id'] for s in S}) == meta['n']
assert meta == json.loads((ROOT / 'downloads/statistics.json').read_text())

outside = set()
for f, s, e, r in zip(src, S, exp, rows):
    p = f['properties']
    assert s['id'] == f"{p['osm_type']}_{p['osm_id']}" == r['site_id']
    assert s['a'] == p['fpv_area_m2'] / 10000
    assert s.get('cov') == p.get('coverage_pct') and s['cl'] == p['classification']
    assert e['geometry'] == f['geometry'] and all(e['properties'][k] == v for k, v in p.items())
    inland = [i for i in p['water_ids'] if bodies[i]['properties']['kind'] != 'ocean']
    assert bool(inland) == (s['id'] in of) == s['wg']
    if inland:
        assert len(sets[of[s['id']]]) == len(inland)
    # capacity: tagged where OpenStreetMap has a value, otherwise estimated from the array area; never both
    assert (s.get('cap') is not None) + (s.get('est') is not None) == 1
    assert s['src'] == r['capacity_source'] == ('tagged' if s.get('cap') is not None else 'estimated')
    if s.get('cap') is not None:
        assert close(s['cap'], float(r['recorded_capacity_mw'])) and r['estimated_capacity_mw'] == ''
        assert s['den'] == s['cap'] / s['a']                               # the system's own power density
    else:
        assert close(s['dc'], float(r['estimated_capacity_mw'])) and r['recorded_capacity_mw'] == ''
        assert math.isclose(s['dc'], s['a'] * float(r['power_density_mw_ha']), rel_tol=1e-3)
        # array area x the model density (allowing small OSM geometry edit tolerance between matcher and capacity runs)
        assert math.isclose(s['est'], s['a'] * s['den'], rel_tol=1e-2, abs_tol=1e-4)
        assert r['estimate_basis'] in ('build year', 'no build date')
    if s['id'] in cap:                                    # the capacity table of the OSM script
        t = cap[s['id']]
        assert s['rg'] == t['region'] and s['sz'] == t['size_class']
        if t['tagged_mw']:
            assert close(s['cap'], float(t['tagged_mw'])) and t['source'].startswith('tagged')
        else:
            assert t['source'] == 'estimated from area' and close(s['est0'], float(t['model_mw']), 1e-4)
        if s['id'] in timing:                             # and the timing notebook
            assert close(s.get('cap', s.get('est')), float(timing[s['id']]['capacity_mw_build_year']))
            built = timing[s['id']]['built']
            assert s.get('bh') == (built.removeprefix('complete in ') if built.startswith('complete in ') else None)
            assert bool(s.get('nd')) == (not built.startswith('complete in '))
    else:
        outside.add(s['id'])
        assert s.get('basis') == 'no build date' and s.get('bh') is None and 'nd' not in s
    assert (s.get('by') is None) == (s.get('bh') is None)          # the build year goes with the build half-year
    if s.get('bh'):
        assert s['by'] == int(s['bh'][:4])
assert outside == set(meta['outsideCapacityTable'])
assert meta['neverDetectedN'] == sum(1 for t in timing.values() if not t['built'].startswith('complete in ')) == nb['never_detected']['n']
not_in_timing = {s['id'] for s in S if s['id'] not in timing}
assert meta['untimedN'] == meta['neverDetectedN'] + len(not_in_timing)
unused = set(cap) - {s['id'] for s in S}                   # capacity-table systems without an atlas record
assert all(cap[i]['source'] == 'no area to estimate from' for i in unused)
assert close(math.fsum(float(r['mapped_area_ha']) for r in rows), meta['areaHa'])
assert close(math.fsum(float(r['recorded_capacity_mw'] or 0) for r in rows), meta['capMW'])
assert close(math.fsum(float(r['estimated_capacity_mw'] or 0) for r in rows), math.fsum(s['dc'] for s in S if s.get('cap') is None), 1e-3)
assert close(math.fsum(s['est'] for s in S if s.get('cap') is None), meta['estMW'])
assert sum(meta['classes'].values()) == meta['n'] and meta['capN'] + meta['estN'] + meta['capNoneN'] == meta['n']
assert meta['missingInlandOutlineN'] == 0

# the per-system values add up to the notebook: tagged total, last period of the timeline, regional totals
assert close(math.fsum(s.get('cap', 0) for s in S if s['id'] in timing), nb['tagged']['mw'], 1e-6)
built = [s for s in S if s.get('bh')]
assert close(meta['capMW'] + meta['estMW'], meta['timeline'][-1]['capacity_mw'], 0.05)
assert close(meta['capMW'], meta['timeline'][-1]['tagged_mw'], 0.05)
assert len(built) + sum(1 for s in timing.values() if not s['built'].startswith('complete in ')) == len(timing)
for region in meta['byRegion']:
    group = [s for s in S if s['rg'] == region['r']]
    assert len(group) == region['n'] and sum(s.get('cap') is not None for s in group) == region['tagN']
    assert close(math.fsum(s.get('cap', 0) for s in group), region['tagMW'])
    assert close(math.fsum(s.get('est', 0) for s in group), region['estMW'])
tl = meta['timeline']
assert [t['period'] for t in tl] == [f"{y}Q{q}" for y in range(2017, 2027) for q in (1, 2, 3, 4)]
assert all(t['capacity_mw'] >= t['tagged_mw'] >= 0 and t['systems_under_construction'] >= 0 for t in tl)
assert all(b['capacity_mw'] >= a['capacity_mw'] - 1e-6 for a, b in zip(tl, tl[1:])), 'Quarterly capacity timeline must be monotonic'
for a in meta['annual']:                                  # year X = mean of X Q4 and X+1 Q1
    year = a['year']
    assert close(a['inventory_mw'], (tl[4 * (year - 2017) + 3]['capacity_mw'] + tl[4 * (year - 2017) + 4]['capacity_mw']) / 2, 1e-3)
with (ROOT / 'downloads/fpv_capacity_timeline.csv').open(encoding='utf-8-sig', newline='') as f:
    assert [[r['period'], float(r['capacity_mw']), float(r['tagged_mw']), float(r['dc_equivalent_mw']), float(r['dc_equivalent_tagged_mw'])] for r in csv.DictReader(f)] == \
        [[t['period'], t['capacity_mw'], t['tagged_mw'], t['dc_mw'], t['dc_tagged_mw']] for t in tl]

# DC-equivalent capacity per system at the ratio recorded in the statistics, and the series derived from it
dc, ilr = meta['dcAc'], meta['dcAc']['defaultIlr']
scenario = dc['model']['byIlr'][f'{ilr:.2f}']
tagged = [s for s in S if s.get('cap') is not None]
assert ilr in (1.15, 1.20, 1.25, 1.30) and all(('dc' in s) == ('cap' in s or 'est' in s) for s in S)
assert all(r['dc_equivalent_capacity_mw'] == ('' if 'dc' not in s else repr(s['dc'])) for r, s in zip(rows, S))
assert close(math.fsum(s.get('dc', 0) for s in S), dc['dcEquivalentMW'], 5e-4)
assert close(math.fsum(s.get('dc', 0) for s in tagged), dc['dcEquivalentTagMW'], 5e-4)
assert close(math.fsum(s.get('dc', 0) for s in S) - meta['capMW'] - meta['estMW'],
             scenario['acUpliftMW'] + scenario['unspecUpliftMW'] + scenario['estDcUpliftMW'], 0.05)   # the per-system values against the scenario
assert all(s['dc'] >= s['cap'] - 1e-9 for s in tagged)                 # the adjustment to DC never reduces a recorded capacity
for region in meta['byRegion']:
    group = [s for s in S if s['rg'] == region['r']]
    assert close(math.fsum(s.get('dc', 0) for s in group if s.get('cap') is not None), region['dcTagMW'])
    assert close(math.fsum(s.get('dc', 0) for s in group if s.get('est') is not None), region['dcEstMW'])
assert all(t['dc_mw'] >= t['capacity_mw'] and t['dc_mw'] >= t['dc_tagged_mw'] >= t['tagged_mw'] >= 0 for t in tl)
assert all(b['dc_mw'] >= a['dc_mw'] - 1e-6 for a, b in zip(tl, tl[1:])), 'DC-equivalent capacity timeline must be monotonic'
assert close(tl[-1]['dc_mw'], dc['dcEquivalentMW'], 0.05) and close(tl[-1]['dc_tagged_mw'], dc['dcEquivalentTagMW'], 0.05)
for a in meta['annual']:                                  # the DC series follows the same year rule
    assert close(a['inventory_dc_mw'], (tl[4 * (a['year'] - 2017) + 3]['dc_mw'] + tl[4 * (a['year'] - 2017) + 4]['dc_mw']) / 2, 1e-3)

# Confidence intervals bracket their point estimates; national timelines are monotonic and sum to the global curve
rep_ci = meta['capacity']['interval90MW']
assert rep_ci[0] < meta['capMW'] + meta['estMW'] < rep_ci[1]
assert dc['interval90MW'][0] < dc['dcEquivalentMW'] < dc['interval90MW'][1]
dco = dc['model']['dcOnly']
assert dco['interval90MW'][0] < dco['totalMW'] < dco['interval90MW'][1]
ct_map = meta['countryTimelines']
assert set(ct_map) == {s['cn'] for s in S} and len(ct_map) == meta['countries']
for cn, ct in ct_map.items():
    assert len(ct['t']) == len(tl) and len(ct['r']) == len(tl) and len(ct['n']) == len(tl)
    assert all(b >= a - 1e-6 for a, b in zip(ct['t'], ct['t'][1:]))
    assert all(b >= a - 1e-6 for a, b in zip(ct['r'], ct['r'][1:]))
for qi, t in enumerate(tl):
    assert close(math.fsum(ct['t'][qi] for ct in ct_map.values()), t['dc_mw'], 0.5)
    assert close(math.fsum(ct['r'][qi] for ct in ct_map.values()), t['dc_tagged_mw'], 0.5)
    assert sum(ct['n'][qi] for ct in ct_map.values()) == t['systems_complete']
dby = meta['capacity']['densityByBuildYear']
assert len(dby) >= 8 and sum(r['n'] for r in dby) <= dc['dc']['n']

ts = var('data/timeseries.js', 'FPV_TS')
assert ts['periods'] == [t['period'] for t in tl]
assert len(ts['byId']) == len(timing)
assert all(len(v['f']) == len(tl) and len(v['s1']) == len(tl) and len(v['s2']) == len(tl) and len(v['obs']) == len(tl) for v in ts['byId'].values())

files = ['data/systems.js', 'data/geometry.js', 'data/water.js', 'data/timeseries.js', 'downloads/fpv_systems.csv',
         'downloads/fpv_systems.geojson', 'downloads/statistics.json', 'downloads/fpv_capacity_timeline.csv',
         'downloads/fpv_quarterly_timeseries.csv']
before = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files}
subprocess.run([sys.executable, str(ROOT / 'tools/build_data.py')], check=True, stdout=subprocess.DEVNULL)
assert before == {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files}
print(f"PASS: {meta['n']} systems, {meta['countries']} countries, {meta['waterBodiesN']} water polygons, {meta['waterOutlineN']} systems with outlines; "
      f"{meta['capN']} tagged ({meta['capMW']:,.1f} MW) and {meta['estN']} estimated ({meta['estMW']:,.1f} MW) systems match the OSM capacity table "
      f"and v13 quarterly timing; {len(tl)} monotonic quarters, reported and DC-equivalent ({dc['dcEquivalentMW'] / 1000:.2f} GWp at {ilr}x DC/AC); {len(ts['byId'])} S1+S2 time series; deterministic rebuild.")
