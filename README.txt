FLOATING PV ATLAS v13 - static website, December 2026 release
============================================================================
Upload the entire folder to any static host. No server or build step is required.
For local preview, run: python3 -m http.server 8000 --bind 127.0.0.1
Then open http://127.0.0.1:8000/ (from this folder).
Satellite / street / dark Esri tiles need internet; the system data works without them.

Folder
  index.html          page (keeps noindex/nofollow until publication)
  assets/config.js    site settings, licence/citation and basemap key (no hardcoded figures)
  assets/style.css    design and responsive styles (light + dark themes)
  assets/app.js       canvas map, interactive charts, system table and filtered CSV export
  data/               systems.js, geometry.js, water.js (lazy-loaded on selection),
                      timeseries.js (lazy-loaded quarterly Sentinel-2 + Sentinel-1 series)
  downloads/          fpv_systems.csv, fpv_systems.geojson, fpv_water_bodies.geojson,
                      fpv_capacity_timeline.csv, fpv_quarterly_timeseries.csv, statistics.json
  source/             fpv_water_matches.geojson, fpv_timing_per_system.csv,
                      fpv_quarterly_clean.csv, notebook_stats.json, fpv_capacity_estimate.csv,
                      fpv_capacity_estimate_summary.json, osm_tags.json
  tools/              prepare_v6_timing.py, build_data.py, test_data.py (+ review/QA helpers)
  CHANGELOG.txt       release history and v13 statistics
  VALIDATION.txt      verification record

Sources of this update
  OSM extract & tags       8 Dec 2026 (1,533 mapped FPV systems across 74 countries, 9,769 ha)
  Water matching           source/fpv_water_matches.geojson, downloads/fpv_water_bodies.geojson
  Quarterly timing         FPV_GEE_timing_v3.ipynb (Refined v4 Sentinel-2 + Sentinel-1 rules, 2017 Q1 - 2026 Q4)
  Nameplate / density      source/fpv_capacity_estimate.csv, source/osm_tags.json

Rebuild from source (from the atlas folder)
  1. python3 tools/prepare_v6_timing.py   (writes source/fpv_timing_per_system.csv,
                                           source/fpv_quarterly_clean.csv, source/notebook_stats.json)
  2. python3 tools/build_data.py          (writes data/*.js and downloads/*)
  3. python3 tools/test_data.py           (validates invariants and deterministic rebuild)

Capacity and DC-equivalent model
  Every system in the atlas has either a recorded OSM nameplate capacity or an area-based
  estimate, never both (1,533 systems total; 9,769.36 ha total array footprint):
    recorded    tagged in OpenStreetMap: 521 systems, 9,325.96 MW as reported (344 confirmed DC
                at 7,435.62 MWp, 8 confirmed AC at 547.81 MWac, 169 DC/AC-unspecified at
                1,342.54 MW); 9,650.09 MWp total after DC adjustment at 1.25x DC/AC.
    estimated   no OSM tag: 1,012 systems, estimated from footprint area using a model trained
                only on confirmed-DC plants stratified by region, size class, and Sentinel-2
                construction start year: 2,993.18 MWp total (vs. 2,906.26 MW in the all-plant
                build-year model and 2,838.24 MW in the legacy snapshot model).
  Global DC-equivalent total at 1.25x DC/AC: 12,643.28 MWp (12.64 GWp, 90% CI 12.48-12.78 GWp).
  Quarterly timeline: 40 quarters (2017 Q1: 152.91 MWp DC-eq -> 2026 Q4: 12,643.28 MWp DC-eq).
  Annual benchmarks (mean of Q4 and next Q1) track SERIS private totals closely
  (e.g. 2017: 0.63 GWp vs. SERIS 0.79 GWp; 2024: 9.68 GWp vs. SERIS 9.69 GWp).
  Validated against 67 OSM start dates (median error 0.0 yr, 95.5% within 1 year) and a
  46-system blind stratified Sentinel-2 holdout (>=0.5 ha: Start 88.9% exact and 100.0%
  within +-1Q, MW-MAE 0.09 Q; End 94.4% within +-1Q, MW-MAE 0.52 Q).
  Timing includes a manual relocation override for way_1512086067 (40 MWp, Huainan, China):
  main section completed Jan 2018 on the adjacent west pond and east section in Dec 2018 (2018 Q4),
  before relocation of the west-pond blocks to the mapped east pond in 2024 Q3-Q4.

Coverage and host-water matching
  Coverage = combined FPV area on a host water body / host-water area x 100 across 1,409 distinct
  inland lakes and reservoirs (mean 32.9%, median 32.0%). Touching polygons of one water body
  are merged into one host water (host_water_uid).
  Matching stages: 1 Overture water (1,299), 2 Overture aquaculture/salt pond (4),
  3 Overture ocean (29, distance to shore instead of coverage), 4 Overture wetland (2),
  5 live OSM (199, including 5 coastal/ocean sites); 0 unmatched. Display water outlines in
  data/water.js are simplified (water bodies under 1 km2 unsimplified); downloads/fpv_water_bodies.geojson
  keeps full source geometry.

Before public release
  1. Remove <meta name="robots" content="noindex, nofollow"> in index.html (and update robots.txt).
  2. Verify ODbL licence and manuscript citation in assets/config.js.
  3. Ensure manuscript figures match the final release before citing.
  4. Optionally add a domain-restricted CARTO key in assets/config.js; otherwise Esri tiles load.

Data dictionary (downloads/fpv_systems.csv & filtered browser export)
  site_id, osm_url            OSM way_/relation_ id and link
  name, operator, start_date  as tagged in OSM (often empty)
  website                     website tag of the OSM object
  country_code, country       country (country_method = inside | nearest_land_<km> | border_largest_share)
  osm_power_tag               plant or generator
  latitude, longitude         area-weighted centroid of the system polygon(s)
  mapped_area_ha              footprint area / 10,000 (ha)
  capacity_source             tagged | estimated
  recorded_capacity_mw        capacity tagged in OSM (MW as tagged); empty when estimated
  estimated_capacity_mw       confirmed-DC estimate (MWp) where untagged; empty when tagged
  estimate_basis              build year | no build date
  power_density_mw_ha         recorded_capacity_mw / area where tagged; confirmed-DC model density
                              (MWp/ha) where estimated
  estimated_capacity_snapshot_mw  legacy snapshot estimate without build year
  region                      Asia, Europe, Middle East, North America, South America, Africa, Oceania
  size_class                  footprint size class (<0.2 ... >=200 ha)
  footprint                   generator polygon | plant outline | floaters
  build_start, build_quarter  Refined v4 Sentinel-2/S1 construction start & completion quarter (85%-92% completion, backward onset walk to 8%-1% with 0.10 ha floor)
  build_quarters, build_year  build duration in quarters & completion year (26 never detected)
  multi_stage_build           True if multi-stage / expanded array detected
  s1_bridged_quarters         number of quarters bridged using Sentinel-1 radar
  mid_drop_s1_confirmed       True if a mid-timeline radar-confirmed area drop was detected
  host_water_class            lake_or_reservoir | river | other_water | ocean | unmatched
  host_water_kind/name/uid/area_ha  merged host water (uid shared by all systems on it)
  water_coverage_pct          combined FPV area on host water / water area x 100
  fpv_systems_on_same_water, total_fpv_area_ha_on_water, matched_water_bodies
  water_source, water_match_method, match_stage, host_water_outline_included
  ocean_share_pct, distance_to_shore_m, shore_label   sea sites only
  nearest_mapped_water_m/name/kind, unmatched_reason  unmatched systems only
  dc_equivalent_capacity_mw   per-system DC-equivalent capacity at 1.25x DC/AC (MWp)
  relocation_note             manual note for verified pond relocations (e.g. way_1512086067)

downloads/fpv_capacity_timeline.csv:
  period, capacity_mw, tagged_mw, estimated_mw, systems_complete, systems_under_construction,
  dc_equivalent_mw, dc_equivalent_tagged_mw (40 quarters, 2017Q1 - 2026Q4).
downloads/fpv_quarterly_timeseries.csv:
  per-system quarterly Sentinel-2 & Sentinel-1 series (f, s2, s1, obs) for 2017Q1 - 2026Q4.
