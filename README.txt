FLOATING PV ATLAS v5 - static website, 25 November 2026 systems, capacity and water update
============================================================================
Upload the entire folder to any static host. No server or build step is required.
For local preview, run: python -m http.server 8000 --bind 127.0.0.1
Then open http://127.0.0.1:8000/ (from this folder).
Satellite / street / dark Esri tiles need internet; the system data works without them.

Folder
  index.html          page (keeps noindex/nofollow until publication)
  assets/config.js    site settings, licence/citation and basemap key (it holds no figures any more, see Capacity)
  assets/style.css    design (unchanged since v3, plus the styles of the new controls)
  assets/app.js       canvas map + charts + table (no external libraries)
  data/               systems.js, geometry.js, water.js (water.js loads when a system is selected)
  downloads/          fpv_systems.csv, fpv_systems.geojson, fpv_water_bodies.geojson,
                      fpv_capacity_timeline.csv, statistics.json
  source/             fpv_water_matches.geojson (unmodified matcher output) and the slimmed power sources:
                      fpv_timing_per_system.csv, notebook_stats.json, fpv_capacity_estimate.csv,
                      fpv_capacity_estimate_summary.json, osm_tags.json
  tools/prepare_sources.py  reads the timing notebook, the Overpass extract and the capacity table
  tools/build_data.py       dependency-free Python 3 rebuild
  tools/test_data.py        source conservation, capacity consistency and deterministic-rebuild checks
  tools/test_app.js         offline application checks with a simulated DOM (not browser QA)
  CHANGELOG.txt       v5 changes and statistics
  VALIDATION.txt      what was tested

Sources of this update
  Systems and host water   fpv_water_matches.geojson / fpv_matched_water_bodies.geojson of 24 Nov 2026
                           (1,508 systems; the same counts as fpv_water_map.html)
  Tagged capacity,
  footprint                fpv_capacity_estimate.csv of the OSM script, 25 Nov 2026 (OSM extract of 25 Nov 2026)
  Estimates, build dates,
  timeline, SERIS          FPV_GEE_timing_after running.ipynb, run of 25 Nov 2026
  Name, operator, website  overpass_raw.json of 25 Nov 2026

Rebuild after a new run (from the site folder)
  1. Copy the new matcher outputs to source/fpv_water_matches.geojson and
     downloads/fpv_water_bodies.geojson.
  2. python tools/prepare_sources.py --notebook "<notebook saved after a complete run>"
        --overpass overpass_raw.json --capacity fpv_capacity_estimate.csv
        --summary fpv_capacity_estimate_summary.json
     It stops when the notebook, the capacity table and the summary are not from one run.
  3. python tools/build_data.py            (defaults to the files above)
  4. python tools/test_data.py and node tools/test_app.js (update the counts in the tests if they change).
  The timing notebook saves its per-system table on Google Drive. prepare_sources.py therefore reads the
  per-system values from the notebook's area-vs-capacity figure and the timeline from its printed report,
  and compares every figure that the notebook gives twice.

Capacity
  Every system has one of two capacities, never both:
    tagged      recorded in OpenStreetMap: 399 systems, 6,371.6 MW. A plant whose floaters (generators)
                are mapped takes the higher of its own tag and the sum of the floaters' tags.
    estimated   no tag: footprint area x power density of the tagged systems of the same region and
                size, and of the same build year where Sentinel-2 gave one: 1,109 systems, 5,239.5 MW.
  Total 11,611.1 MW (11.61 GW), 45% of it estimated. The notebook gives a 90% interval of
  11.45-11.91 GW for its own total (11.58 GW for 1,507 footprints; see "Differences between the sources").
  The figures of the manuscript (docx of 17 Nov: 9.7 GW and 1,586 systems at the end of 2025) are no
  longer used on the site. The annual series now comes from the half-year timeline:
  2017 0.77 GW ... 2024 9.16 GW (SERIS: 9.58 GW).

Differences between the sources, and how they are handled
  - The notebook and the capacity table have 1,508 systems, but not the same 1,508 as the water matches.
    relation_20499384 (China, 29.5 ha, no capacity tag) is in the water matches and on the atlas, but the
    OSM run of 25 Nov dropped it. It gets the snapshot density of its region and size (34.3 MW,
    estimate_basis = "no build date") and no build half-year; statistics.json lists it under
    outsideCapacityTable.
    node_13502802581 (a point without a polygon) is in the capacity table but has no area and cannot be
    on the map, so it is left out.
  - Six systems have a newer capacity tag than in the water matches (49 -> 98 MW, 100 -> 130 MW, ...):
    OpenStreetMap was edited between the two extracts. The atlas uses the tags of 25 Nov.
  - 28 systems (14 tagged, 14 estimated) were never detected by Sentinel-2: no build date, not in the
    timeline. Their estimate uses the mean build year of their region.
  - Capacity by country and by region is computed on the site from the per-system values.

Coverage
  Coverage = combined FPV area on a host water / host-water area x 100. Touching polygons of
  one water body are merged into one host water (water_uid) by the matcher. Statistics count
  each lake/reservoir once and use ratios within 0-100%.

Host-water matching (Water_body_coverage.py)
  Stage 1 Overture water (all inland subtypes), 2 Overture aquaculture/salt-pond land use,
  3 Overture ocean (distance to shore instead of coverage), 4 Overture wetland,
  5 live OpenStreetMap via Overpass. Country from Natural Earth polygons; offshore or border
  systems take the nearest country (country_method).
  Display water outlines are rounded to ~0.1 m and simplified 5-25 m for water bodies over
  1 km2; fpv_water_bodies.geojson keeps the full source geometry.

Before public release
  1. Remove noindex/nofollow only when publication is intended.
  2. Verify ODbL licence and manuscript citation in assets/config.js.
  3. The manuscript (docx) still gives the older figures; update it before it is cited for capacity figures.
  4. Optionally add a domain-restricted CARTO key; otherwise Esri basemaps are used.
Publishing options: Cloudflare Pages (with Access for partner-only), GitHub Pages, Netlify.
Data licence: Open Database License (ODbL) 1.0, derived from OpenStreetMap contributors.
Original institutional attribution, contact and suggested manuscript citation are preserved.

Data dictionary (downloads/fpv_systems.csv)
  site_id, osm_url            OSM way_/relation_ id and link
  name, operator, start_date  as tagged in OSM (often empty)
  website                     website tag of the OSM object
  country_code, country       country; country_method = inside | nearest_land_<km> | border_largest_share
  osm_power_tag               plant or generator
  latitude, longitude         area-weighted centroid of the system polygon(s)
  mapped_area_ha              footprint area / 10,000 (see footprint)
  capacity_source             tagged | estimated
  recorded_capacity_mw        capacity tagged in OSM; empty when estimated
  estimated_capacity_mw       estimate where there is no tag; empty when tagged
  estimate_basis              build year (Sentinel-2 build date) | no build date
  power_density_mw_ha         recorded capacity / area where tagged; the model density used where estimated
  estimated_capacity_snapshot_mw  the estimate without the build year (density of region and size only)
  region                      Asia, Europe, Middle East, North America, South America, Africa, Oceania, Other
  size_class                  footprint size class of the OSM script (<0.2 ... >=200 ha)
  footprint                   generator polygon | plant outline | floaters (union of the mapped generators)
  build_halfyear, build_year  half-year in which Sentinel-2 first shows 85% of the array; empty when never detected
  host_water_class            lake_or_reservoir | river | other_water | ocean | unmatched
  host_water_kind/name/uid/area_ha  merged host water (uid shared by all systems on it)
  water_coverage_pct          combined FPV area on that water / water area x 100
  fpv_systems_on_same_water, total_fpv_area_ha_on_water, matched_water_bodies
  water_source, water_match_method, match_stage   how the water was found
  host_water_outline_included outline available on the map (True/False)
  ocean_share_pct, distance_to_shore_m, shore_label   sea systems only
  nearest_mapped_water_m/name/kind, unmatched_reason  unmatched systems only
fpv_systems.geojson keeps all original properties plus the fields above (older properties such as
capacity_kw come from the water matcher of 24 Nov; recorded_capacity_mw is the newer value).
fpv_water_bodies.geojson: uid, name, kind, source, source_id, area_m2; systems list their
water polygons in the water_ids property of fpv_systems.geojson.
fpv_capacity_timeline.csv: period, capacity_mw, tagged_mw, estimated_mw, systems_complete,
systems_under_construction for every half-year from 2017H1.
