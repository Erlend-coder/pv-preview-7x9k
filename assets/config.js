/* ------------------------------------------------------------------
   Floating PV Atlas — site settings. Edit this file, nothing else.
   ------------------------------------------------------------------ */
window.SITE_CONFIG = {
  siteName: 'Floating PV Atlas',

  // Shown in the footer.
  orgLine: 'Institute for Energy Technology (IFE), Department of Solar Power Systems. Supported by the Research Council of Norway through SPACE FPV (grant 358889).',
  contactEmail: 'erlend.honningdalsnes@ife.no',

  // The inventory is derived from OpenStreetMap, so it is covered by the ODbL (share-alike).
  licenseLine: 'Data licence: Open Database License (ODbL) 1.0, as a derivative of OpenStreetMap.',

  // Suggested citation (Download section). Update when the article is out.
  citation: 'Honningdalsnes, E. H., Selj, J. H. K., Otnes, G., Kjeldstad, T., Marstein, E. S., Vukovic, M., Torvik, S., Riise, H. N. (2026). A global inventory of floating photovoltaic systems and their growth. Manuscript in preparation.',

  // CARTO basemaps need a free API key (https://carto.com/basemaps/apikey).
  // Leave empty to use the Esri basemaps instead. Restrict the key to your domain.
  cartoKey: '',

  // Capacity figures (headline, capacity by country, the half-year timeline and the comparison with SERIS)
  // are computed from the per-system data and come with data/systems.js from tools/build_data.py.
  // The density model and the Sentinel-2 build dates are those of the timing notebook;
  // see source/notebook_stats.json and CHANGELOG.txt.
};
