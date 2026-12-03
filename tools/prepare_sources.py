"""Slim the power-statistics sources down to what tools/build_data.py needs (Python 3, no dependencies).

Usage (from the site folder):
  python tools/prepare_sources.py --notebook "FPV_GEE_timing_after running.ipynb" \
      --overpass overpass_raw.json --capacity fpv_capacity_estimate.csv \
      --summary fpv_capacity_estimate_summary.json

The notebook must have been run to the end (Cell 8 report, Cell 9 area-vs-capacity figure, Cell 12
SERIS comparison and the two cells after it).  Its saved tables stay on Google Drive, so the figures
and the printed report of the saved notebook are read instead.  Every figure that is available twice
(printed in the report and recomputed from the per-system values) is compared, and the script stops
when the two disagree, so that files from different runs are never mixed.

Writes into source/:
  fpv_timing_per_system.csv          one row per footprint: completion half-year and capacity with the build year
  notebook_stats.json                capacity timeline per half-year, SERIS comparison, report figures
  fpv_capacity_estimate.csv          copy of the snapshot capacity table (tagged capacity, footprint, region)
  fpv_capacity_estimate_summary.json copy of its summary (density model of the snapshot)
  osm_tags.json                      name, operator, start date, website and capacity tags per system
"""
import argparse
import csv
import html
import json
import math
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / 'source'
PERIOD = re.compile(r'^\d{4}H[12]$')
TAG_KEYS = ('name', 'operator', 'start_date', 'website', 'wikidata', 'wikipedia', 'description',
            'plant:output:electricity', 'generator:output:electricity', 'capacity:electricity', 'capacity')
SETTINGS = {'first_fraction': 'FIRST_FRACTION', 'complete_fraction': 'COMPLETE_FRACTION', 'year_centre': 'YEAR_CENTRE',
            'cluster_m': 'CLUSTER_METERS', 'max_generators_per_plant': 'MAX_GENERATORS_PER_PLANT',
            'min_generator_share_in_plant': 'MIN_GENERATOR_SHARE_IN_PLANT'}


def text(x):
    return x if isinstance(x, str) else ''.join(x)


def num(s):
    return float(s.replace(',', ''))


def between(s, a, b):
    i, j = s.find(a), s.find(b, s.find(a) + 1)
    if i < 0 or j < 0:
        raise ValueError(f'Section {a!r} .. {b!r} not found in the report')
    return s[i:j]


def find_cell(nb, prefix):
    hits = [c for c in nb['cells'] if c['cell_type'] == 'code' and text(c['source']).lstrip().startswith(prefix)]
    if len(hits) != 1:
        raise ValueError(f'{prefix!r}: expected one code cell, found {len(hits)}')
    return hits[0]


def report(cell):
    return '\n'.join(text(o['text']) for o in cell.get('outputs', []) if o.get('output_type') == 'stream')


def one(pattern, s, what):
    m = re.search(pattern, s)
    if not m:
        raise ValueError(f'Not found in the notebook output: {what}')
    return m.groups()


def html_tables(cell):
    """Every HTML table among a cell's outputs, as rows of cell texts."""
    tables = []
    for o in cell.get('outputs', []):
        h = (o.get('data') or {}).get('text/html')
        if not h:
            continue
        for table in re.findall(r'<table.*?</table>', text(h), flags=re.S):
            rows = []
            for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', table, flags=re.S):
                cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, flags=re.S)
                rows.append([html.unescape(re.sub(r'<[^>]+>', '', c)).strip() for c in cells])
            tables.append(rows)
    return tables


def plotly_traces(cell):
    for o in cell.get('outputs', []):
        h = text((o.get('data') or {}).get('text/html') or '')
        if 'Plotly.newPlot(' not in h:
            continue
        i = h.index('[', h.index('Plotly.newPlot('))
        traces, _ = json.JSONDecoder().raw_decode(h, i)
        return traces
    raise ValueError('No Plotly figure in the area-vs-capacity cell')


def dating_tables(cell):
    """Rows of the dating-check table: for every start/complete threshold, the completion year against the OSM start_date."""
    return [r for t in html_tables(cell) if t and t[0][1:5] == ['start', 'complete', 'n_val', 'median_err_yr'] for r in t[1:] if len(r) > 6]


def settings_of(nb):
    out = {}
    for c in nb['cells']:
        if c['cell_type'] != 'code':
            continue
        for name, const in SETTINGS.items():
            m = re.search(r'^' + const + r'\s*=\s*([0-9.]+)', text(c['source']), flags=re.M)
            if m:
                out[name] = float(m.group(1)) if '.' in m.group(1) else int(m.group(1))
    missing = set(SETTINGS) - set(out)
    if missing:
        raise ValueError('Settings not found in the notebook: ' + ', '.join(sorted(missing)))
    return out


def notebook_sources(path, match_ids):
    nb = json.loads(Path(path).read_text(encoding='utf-8'))
    run, area, seris_cell = find_cell(nb, '# Cell 8'), find_cell(nb, '# Cell 9'), find_cell(nb, '# Cell 12')

    # --- per system: the area-vs-capacity figure holds every footprint with its capacity and completion
    rows, kind_n, kind_mw = [], {}, {}
    for t in plotly_traces(area):
        if 'customdata' not in t:      # the dotted model lines
            continue
        region, kind = t['name'].rsplit(', ', 1)
        if kind not in ('tagged', 'estimated'):
            raise ValueError('Unknown capacity kind in the figure: ' + t['name'])
        for label, country, ha, mw, dens, built, footprint, url in t['customdata']:
            otype, oid = url.rsplit('/', 2)[-2:]
            rows.append({'site_id': f'{otype}_{oid}', 'region': region, 'capacity_kind': kind, 'label': label,
                         'country': country, 'area_ha': ha, 'capacity_mw_build_year': mw, 'density_mw_ha': dens,
                         'built': built, 'footprint': footprint})
            kind_n[kind] = kind_n.get(kind, 0) + 1
            kind_mw[kind] = kind_mw.get(kind, 0.0) + mw
    ids = [r['site_id'] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError('A system appears twice in the area-vs-capacity figure')

    # --- the printed report of the run cell
    rep = report(run)
    tag_mw = num(one(r'\n {2}tagged systems\s+([\d,]+) MW', rep, 'tagged capacity')[0])
    snap_mw, snap_gw = one(r'untagged, snapshot without build year\s+([\d,]+) MW\s+total ([\d.]+) GW', rep, 'snapshot total')
    year_mw, year_gw = one(r'untagged, with the build year\s+([\d,]+) MW\s+total ([\d.]+) GW', rep, 'total with the build year')
    if abs(kind_mw['tagged'] - tag_mw) > 0.5 or abs(kind_mw['estimated'] - num(year_mw)) > 0.5:
        raise ValueError(f'The printed capacities ({tag_mw:,.0f} and {num(year_mw):,.0f} MW) differ from the per-system values '
                         f'of the figure ({kind_mw["tagged"]:,.1f} and {kind_mw["estimated"]:,.1f} MW): figure and report are not from one run')
    if abs((tag_mw + num(year_mw)) / 1000 - float(year_gw)) > 0.05 or abs((tag_mw + num(snap_mw)) / 1000 - float(snap_gw)) > 0.05:
        raise ValueError('A printed total capacity does not match its parts')

    # --- capacity timeline per half-year: the first table shown after the report
    timeline = []
    for row in html_tables(run)[0]:
        if len(row) >= 6 and PERIOD.match(row[1]):
            timeline.append({'period': row[1], 'capacity_mw': float(row[2]), 'tagged_mw': float(row[3]),
                             'systems_complete': int(row[4]), 'systems_under_construction': int(row[5])})
    first, last = one(r'half-year periods\s+(\d{4}H[12]) - (\d{4}H[12])', rep, 'period range')
    if len(timeline) < 2 or timeline[0]['period'] != first or timeline[-1]['period'] != last:
        raise ValueError('The capacity timeline of the notebook was not found')
    reported = num(one(r'last period against the total of the detected systems:\s*([\d,]+) of ([\d,]+) MW', rep, 'timeline total')[0])
    if abs(timeline[-1]['capacity_mw'] - reported) > 0.5:
        raise ValueError('The last period of the timeline does not match the reported total')

    # --- SERIS comparison: year X = mean of X H2 and X+1 H1, recomputed from the timeline
    tbl = next(t for t in html_tables(seris_cell) if any('seris_capacity_mw' in c for c in t[0]))
    shown = {int(r[1]): float(r[3]) for r in tbl[1:] if len(r) > 3}
    seris = {int(r[1]): float(r[2]) for r in tbl[1:] if len(r) > 3}
    at = {t['period']: t['capacity_mw'] for t in timeline}
    annual = []
    for y in sorted(seris):
        if f'{y}H2' not in at or f'{y + 1}H1' not in at:
            raise ValueError(f'The timeline has no {y}H2 / {y + 1}H1 for the SERIS comparison')
        mw = (at[f'{y}H2'] + at[f'{y + 1}H1']) / 2
        if abs(mw - shown[y]) > 0.1:
            raise ValueError(f'{y}: the inventory value of the SERIS table ({shown[y]}) differs from the timeline ({mw:.1f})')
        annual.append({'year': y, 'inventory_mw': mw, 'seris_mw': seris[y]})

    # --- density model with the build year, held-out check and density by build year
    model = {}
    for m in re.finditer(r'\n {2}(global trend|Asia|Europe)\s+([\d.]+) MW/ha at 10 ha, built (\d{4})\s+([+-][\d.]+) per decade of area\s+([+-][\d.]+) per build year',
                         between(rep, 'Density model with build year', 'Held-out check')):
        model['_global' if m.group(1) == 'global trend' else m.group(1)] = {
            'mw_ha_at_10ha': float(m.group(2)), 'built': int(m.group(3)),
            'per_decade_of_area': float(m.group(4)), 'per_build_year': float(m.group(5))}
    if set(model) != {'_global', 'Asia', 'Europe'}:
        raise ValueError('The density model with the build year was not found in the report')
    held = [{'group': m.group(1), 'n': int(m.group(2)), 'without_build_year': float(m.group(3)), 'with_build_year': float(m.group(4))}
            for m in re.finditer(r'(all systems|Asia|Europe|Middle East|North America|South America|2020-2022|2023 and later|built by 2019)\s+(\d+)\s+([\d.]+)\s+([\d.]+)',
                                 between(rep, 'Held-out check', 'CAPACITY'))]
    if not held or held[0]['group'] != 'all systems':
        raise ValueError('The held-out check was not found in the report')
    dens = [{'cohort': m.group(1), 'all_mw_ha': float(m.group(2)), 'n': int(m.group(3)),
             'asia_mw_ha': float(m.group(4) or 'nan'), 'n_asia': int(m.group(5) or 0),
             'europe_mw_ha': float(m.group(6) or 'nan'), 'n_europe': int(m.group(7) or 0)}
            for m in re.finditer(r'\n {2}(by 2017 or earlier|\d{4})\s+([\d.]+) \[(\d+)\](?:\s+([\d.]+) \[(\d+)\]\s+([\d.]+) \[(\d+)\])?',
                                 between(rep, 'Density of TAGGED systems by build year', 'Density model with build year'))]
    if len(dens) < 5:
        raise ValueError('The power density by build year was not found in the report')

    # --- the interval and the dating check: the short cells after the SERIS comparison
    tail = '\n'.join(report(c) for c in nb['cells'][nb['cells'].index(seris_cell) + 1:] if c['cell_type'] == 'code')
    med, lo, hi = one(r'total ([\d.]+) GW, 90% interval ([\d.]+)-([\d.]+) GW', tail, 'the 90% interval of the total')
    dating = [{'start': float(r[1]), 'complete': float(r[2]), 'n': int(r[3]), 'median_error_yr': float(r[4]),
               'within_1yr': float(r[5]), 'mean_diff_vs_seris_pct': float(r[6])}
              for r in [r for c in nb['cells'][nb['cells'].index(seris_cell) + 1:] if c['cell_type'] == 'code' for r in dating_tables(c)]]
    if not dating:
        raise ValueError('The dating check against the OSM start_date was not found')
    settings = settings_of(nb)
    default = next((d for d in dating if d['start'] == settings['first_fraction'] and d['complete'] == settings['complete_fraction']), None)

    stats = {
        'notebook': Path(path).name, 'settings': settings,
        'footprints': len(rows), 'systems_in_earth_engine_export': int(one(r'systems in the Earth Engine export\s+(\d+)', rep, 'systems in the export')[0]),
        'tagged': {'n': kind_n['tagged'], 'mw': kind_mw['tagged']},
        'estimated': {'n': kind_n['estimated'], 'mw_build_year': kind_mw['estimated'], 'mw_snapshot': num(snap_mw)},
        'total_mw': kind_mw['tagged'] + kind_mw['estimated'], 'total_snapshot_mw': tag_mw + num(snap_mw),
        'never_detected': dict(zip(('n', 'mw_snapshot'), [int(v) for v in one(r'never detected \(not in the timeline\)\s+(\d+)\s+\((\d+) MW', rep, 'never detected systems')])),
        'complete_in_first_period': int(one(r'complete in the first period \(built by \d{4}H\d\)\s+(\d+)', rep, 'systems complete in the first period')[0]),
        'periods': [first, last], 'timeline': timeline, 'annual': annual,
        'model_build_year': model, 'held_out': held, 'density_by_build_year': dens,
        'interval_median_mw': float(med) * 1000, 'interval90_mw': [float(lo) * 1000, float(hi) * 1000],
        'systems_with_osm_start_date': int(one(r'systems with an OSM start_date:\s+(\d+)', tail, 'the OSM start_date count')[0]),
        'dating_check': dating, 'dating_check_default': default,
        'systems_not_in_notebook': sorted(match_ids - set(ids)),
    }
    return rows, stats


def osm_tags(path, ids):
    keep, seen = {}, set()
    for e in json.loads(Path(path).read_text(encoding='utf-8'))['elements']:
        sid = f"{e['type']}_{e['id']}"
        if sid not in ids:
            continue
        seen.add(sid)
        tags = {k: v for k, v in (e.get('tags') or {}).items() if k in TAG_KEYS}
        if tags:
            keep[sid] = tags
    missing = ids - seen
    if missing:
        raise ValueError(f'{len(missing)} system(s) of the matches file are not in the Overpass extract, e.g. {sorted(missing)[:3]}')
    return keep


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--notebook', required=True, type=Path, help='FPV_GEE_timing notebook, saved after a complete run')
    ap.add_argument('--overpass', required=True, type=Path, help='overpass_raw.json of the same OSM extract')
    ap.add_argument('--capacity', required=True, type=Path, help='fpv_capacity_estimate.csv, made by the notebook or the local script')
    ap.add_argument('--summary', required=True, type=Path, help='fpv_capacity_estimate_summary.json of the same run')
    a = ap.parse_args()
    matches = json.loads((SRC / 'fpv_water_matches.geojson').read_text(encoding='utf-8-sig'))
    ids = {f"{f['properties']['osm_type']}_{f['properties']['osm_id']}" for f in matches['features']}

    rows, stats = notebook_sources(a.notebook, ids)
    table = list(csv.DictReader(a.capacity.open(encoding='utf-8-sig')))
    table_ids = {r['site_id'] for r in table}
    if not {r['site_id'] for r in rows} <= table_ids:
        raise ValueError('The capacity table has systems missing that the notebook figure has: not the same run')
    summary = json.loads(a.summary.read_text(encoding='utf-8'))
    # the tagged total is compared exactly; the snapshot estimate is only printed rounded to whole MW
    if summary['n_systems'] != len(table) or abs(summary['tagged_mw'] - stats['tagged']['mw']) > 0.01 \
            or abs(summary['estimated_mw'] - stats['estimated']['mw_snapshot']) > 0.5:
        raise ValueError(f'The summary is not from the same run as the notebook (tagged {summary["tagged_mw"]:,.2f} vs '
                         f'{stats["tagged"]["mw"]:,.2f} MW, estimated {summary["estimated_mw"]:,.2f} vs {stats["estimated"]["mw_snapshot"]:,.2f} MW)')
    # the snapshot estimate is printed rounded to whole MW; the summary and the table have it exactly
    exact = math.fsum(float(r['model_mw']) for r in table if r['source'] == 'estimated from area')
    if abs(exact - summary['estimated_mw']) > 0.01:
        raise ValueError('The estimated capacity of the summary does not match the capacity table')
    stats['estimated']['mw_snapshot'] = exact
    stats['total_snapshot_mw'] = stats['tagged']['mw'] + exact
    tags = osm_tags(a.overpass, ids)

    with (SRC / 'fpv_timing_per_system.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (SRC / 'notebook_stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=1) + '\n', encoding='utf8')
    shutil.copyfile(a.capacity, SRC / 'fpv_capacity_estimate.csv')
    shutil.copyfile(a.summary, SRC / 'fpv_capacity_estimate_summary.json')
    (SRC / 'osm_tags.json').write_text(json.dumps(tags, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')
    print(f"notebook: {stats['tagged']['n']} tagged systems, {stats['tagged']['mw']:,.1f} MW; {stats['estimated']['n']} estimated, "
          f"{stats['estimated']['mw_build_year']:,.1f} MW with the build year ({stats['estimated']['mw_snapshot']:,.1f} MW snapshot)")
    print(f"in the capacity table but without a footprint (no estimate): {sorted(table_ids - {r['site_id'] for r in rows})}")
    print(f"in the water matches but not in the notebook: {stats['systems_not_in_notebook']}")
    print(f"source/: {len(rows)} rows in fpv_timing_per_system.csv, {len(tags)} systems in osm_tags.json, "
          f"{len(stats['timeline'])} half-years, {len(stats['annual'])} years against SERIS")


if __name__ == '__main__':
    main()
