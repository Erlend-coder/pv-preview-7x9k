/* Floating PV Atlas v13 — application code. No external libraries. */
(function () {
'use strict';

const CFG = window.SITE_CONFIG || {};
const S = window.FPV_SYSTEMS || [];
const META = window.FPV_META || {};
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const lerp = (a, b, t) => a + (b - a) * t;
const REDUCED = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const nf0 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const CLASSES = {
  lake_or_reservoir: { label: 'Lake / reservoir', color: '#1d6fa5' },
  river:             { label: 'River / canal',    color: '#0f766e' },
  other_water:       { label: 'Other water',      color: '#7c3aed' },
  ocean:             { label: 'Open water (sea)', color: '#0284c7' },
  unmatched:         { label: 'Unmatched',        color: '#64748b' },
};
const FPV_COLOR = '#c96a1b';

/* ---------- helpers ---------- */
function merc(lon, lat) {
  lat = clamp(lat, -85.0511, 85.0511);
  return [(lon + 180) / 360, (1 - Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / Math.PI) / 2];
}
function fmtCap(mw) {
  if (mw == null) return '—';
  if (mw >= 1000) return nf2.format(mw / 1000) + ' GW';
  return (mw >= 100 ? nf0.format(mw) : mw >= 10 ? nf1.format(mw) : nf2.format(mw)) + ' MW';
}
/* DC-equivalent capacity is in peak watts: GWp / MWp */
const fmtCapDc = mw => fmtCap(mw).replace(/(G|M)W$/, '$&p');
function fmtArea(ha) {
  if (ha == null) return '—';
  if (ha >= 100) return nf0.format(ha) + ' ha';
  if (ha >= 10) return nf1.format(ha) + ' ha';
  return nf2.format(ha) + ' ha';
}
function fmtPct(v) { return v == null ? '—' : (v >= 10 ? nf1.format(v) : nf2.format(v)) + '%'; }
function median(a) { if (!a.length) return null; const b = [...a].sort((x, y) => x - y); const m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; }
function mean(a) { return a.length ? a.reduce((x, y) => x + y, 0) / a.length : null; }
const title = s => s.name || (s.wn ? 'FPV on ' + s.wn : 'Unnamed system');
const osmRef = s => s.id.replace('_', '/');
const srcOf = s => s.cap != null ? 'tagged' : s.est != null ? 'estimated' : 'none';
const capOf = s => s.cap ?? (s.dc ?? s.est) ?? null;
const dcCapOf = s => s.dc ?? capOf(s);                                     // DC-equivalent capacity where the data carries it, else as reported
const fmtCapAc = mw => fmtCap(mw).replace(/(G|M)W$/, '$&ac');
const capText = s => s.cap != null ? (s.capBasis === 'dc' ? fmtCapDc(s.cap) : s.capBasis === 'ac' ? fmtCapAc(s.cap) : fmtCap(s.cap)) : (s.dc ?? s.est) != null ? '≈ ' + (s.dc != null ? fmtCapDc(s.dc) : fmtCap(s.est)) : '—';
const density = s => s.cap != null ? (s.den ?? null) : (s.dc != null && s.a > 0 ? s.dc / s.a : (s.den ?? null));
const denUnit = s => ((s.src === 'estimated' && s.dc != null) || s.capBasis === 'dc') ? 'MWp/ha' : s.capBasis === 'ac' ? 'MWac/ha' : 'MW/ha';
const denText = s => { const d = density(s); return d == null ? '—' : (s.src === 'estimated' ? '≈ ' : '') + nf2.format(d) + ' ' + denUnit(s); };
function capBasisOf(s) {
  if (s.src !== 'tagged') return s.src;
  const ct = s.ct || '';
  if (/(?:[kmgt]?wp|[kmgt]?wdc|[kmgt]?wc|\bdc)\b/i.test(ct)) return 'dc';
  if (/(?:[kmgt]?wac|\bac|mva|kva)\b/i.test(ct)) return 'ac';
  return 'unspec';
}
function matchesCapSrc(s, v) {
  if (v === 'all') return true;
  if (v === 'tagged' || v === 'estimated') return s.src === v;
  return s.capBasis === v;
}
const fmtHalf = h => h ? h.slice(0, 4) + ' ' + h.slice(4) : '';
const FOOTPRINT = {
  floaters: 'floaters (mapped generator polygons)',
  'generator polygon': 'generator polygon',
  'plant outline': 'plant outline',
};
const footprintOf = s => FOOTPRINT[s.fp] || (s.fp ? s.fp.replace(/ \(\d+ per-module generators absorbed\)/, ', mapped per module') : '');
function scaleColor(t, stops) {
  t = clamp(t, 0, 1);
  for (let i = 1; i < stops.length; i++) {
    if (t <= stops[i][0]) {
      const [t0, c0] = stops[i - 1], [t1, c1] = stops[i], u = (t - t0) / (t1 - t0);
      return `rgb(${Math.round(lerp(c0[0], c1[0], u))},${Math.round(lerp(c0[1], c1[1], u))},${Math.round(lerp(c0[2], c1[2], u))})`;
    }
  }
  return '#f43f5e';
}
/* Original v10 map & chart colour scales */
const COV_RAMP = [[0, [13, 148, 136]], [.35, [217, 119, 6]], [.7, [194, 65, 12]], [1, [185, 28, 28]]];
const CAP_RAMP = [[0, [96, 165, 250]], [.3, [13, 148, 136]], [.55, [217, 119, 6]], [.8, [194, 65, 12]], [1, [159, 18, 57]]];
const rampStops = st => st.map(([t, c]) => `<stop offset="${Math.round(t * 100)}%" stop-color="rgb(${c.join(',')})"/>`).join('');
const covColor = v => scaleColor(v / 70, COV_RAMP);
/* Capacity on an adaptive log scale matching the filtered systems currently shown */
const capScale = { lo: 0.01, hi: 650, l0: -2, span: 4.8129 };
function updateCapScale(rows) {
  let lo = Infinity, hi = -Infinity;
  const scan = list => {
    for (const s of list) {
      const c = capOf(s);
      if (c != null && c > 0) { if (c < lo) lo = c; if (c > hi) hi = c; }
    }
  };
  scan(rows);
  if (!Number.isFinite(lo)) scan(S);
  if (!Number.isFinite(lo)) { lo = 0.01; hi = 650; }
  const l0 = Math.log10(Math.max(lo, 1e-4)), l1 = Math.log10(Math.max(hi, 1e-4));
  capScale.lo = lo; capScale.hi = hi; capScale.l0 = l0; capScale.span = l1 - l0;
}
function fmtLegendCap(mw) {
  if (mw == null || !Number.isFinite(mw)) return '—';
  if (mw >= 1000) return nf2.format(mw / 1000) + ' GW';
  if (mw >= 100) return nf0.format(mw) + ' MW';
  if (mw >= 10) return nf1.format(mw) + ' MW';
  if (mw >= 0.9995) return nf2.format(mw) + ' MW';
  const kw = mw * 1000;
  return (kw >= 10 ? nf0.format(kw) : nf1.format(kw)) + ' kW';
}
const capColor = mw => capScale.span > 1e-6
  ? scaleColor((Math.log10(Math.max(mw, 1e-4)) - capScale.l0) / capScale.span, CAP_RAMP)
  : scaleColor(0.5, CAP_RAMP);
/* Power density colour scale: <=0.6 MW/ha (blue) -> 1.0 (teal) -> 1.4 (amber) -> >=1.8 (crimson) */
const denColor = d => scaleColor((d - 0.6) / 1.2, [[0, [96, 165, 250]], [.33, [13, 148, 136]], [.67, [217, 119, 6]], [1, [185, 28, 28]]]);
/* Build year colour scale: 2017 (terracotta) -> 2021 (teal) -> 2026 (ocean blue) */
const yearColor = y => scaleColor((y - 2017) / 9, [[0, [194, 65, 12]], [.33, [217, 119, 6]], [.66, [15, 118, 110]], [1, [29, 111, 165]]]);
const validCoverage = s => Number.isFinite(s.cov) && s.cov >= 0 && s.cov <= 100;
function distinctCoverage(rows) {
  const m = new Map();
  rows.forEach(s => { if (s.cl === 'lake_or_reservoir' && s.wu && validCoverage(s)) m.set(s.wu, s.cov); });
  return [...m.values()];
}

/* ---------- data prep ---------- */
const byId = new Map();
S.forEach((s, i) => {
  s.i = i; s.cap = s.cap ?? null; s.est = s.est ?? null; s.src = srcOf(s); s.capBasis = capBasisOf(s);
  const m = merc(s.lon, s.lat); s.mx = m[0]; s.my = m[1];
  s.search = [s.name, s.op, s.cn, s.rg, s.cc, s.id, s.id.replace('_', '/'), s.wn, s.wk].filter(Boolean).join(' ').toLowerCase();
  byId.set(s.id, s);
});
const byWater = new Map();
S.forEach(s => { if (s.wu) { if (!byWater.has(s.wu)) byWater.set(s.wu, []); byWater.get(s.wu).push(s); } });
const drawOrder = [...S].sort((a, b) => b.a - a.a);
const countries = [...new Set(S.map(s => s.cn))].sort((a, b) => a.localeCompare(b));
const SRC_N = { tagged: 0, estimated: 0, none: 0 };
const BASIS_N = { dc: 0, ac: 0, unspec: 0, estimated: 0, none: 0 };
S.forEach(s => { SRC_N[s.src]++; BASIS_N[s.capBasis] = (BASIS_N[s.capBasis] || 0) + 1; });
const sumCap = (rows, k) => rows.reduce((a, s) => a + (s[k] ?? 0), 0);
const TOTAL_MW = sumCap(S, 'cap') + sumCap(S, 'est');

/* ---------- static text from config ---------- */
const setTxt = (sel, txt) => { const e = $(sel); if (e) e.textContent = txt; };
document.title = (CFG.siteName || 'Floating PV Atlas') + ' — global inventory of floating solar systems';
$$('[data-cfg="siteName"]').forEach(e => e.textContent = CFG.siteName || 'Floating PV Atlas');
setTxt('#footOrg', CFG.orgLine || '');
setTxt('#licenseLine', CFG.licenseLine || '');
setTxt('#citeText', CFG.citation || '');
const cl = $('#contactLink'); if (cl) { cl.textContent = CFG.contactEmail || ''; cl.href = 'mailto:' + (CFG.contactEmail || ''); }

const CAP = META.capacity || {};
const cohorts = (CAP.densityByBuildYear || []).filter(c => c.n >= 20), early = cohorts[0], late = cohorts[cohorts.length - 1];
const dcDensAll = S.filter(s => s.capBasis === 'dc' && s.den != null && s.den >= 0.3 && s.den <= 3.0).map(s => s.den);
const dcDensMed = median(dcDensAll);
const densityText = (early && late)
  ? `confirmed-DC median ${dcDensMed != null ? nf2.format(dcDensMed) + ' MWp/ha overall — ' : ''}${nf2.format(early.all_mw_ha)} MWp/ha for systems started ${early.cohort}, rising to ${nf2.format(late.all_mw_ha)} MWp/ha for ${late.cohort}`
  : '';
const extract = META.osmExtractDate ? new Date(META.osmExtractDate + 'T00:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }) : '';

setTxt('#recordedN', nf0.format(META.capN));
setTxt('#estimatedN2', nf0.format(META.estN));
if (extract) setTxt('#extractLine', `Extract date: ${extract}.`);

(function methodText() {
  const dating = CAP.datingCheck;
  const dcMeta = META.dcAc;
  if (dcMeta && Number.isFinite(dcMeta.dcEquivalentMW)) {
    const ci = dcMeta.interval90MW;
    const ciPart = ci ? `, 90% CI ${fmtCapDc(ci[0])} – ${fmtCapDc(ci[1])}` : '';
    setTxt('#intervalText', `${fmtCapDc(dcMeta.dcEquivalentMW)} DC-equivalent at ${dcMeta.defaultIlr || 1.25}× DC/AC${ciPart}`);
  } else if (CAP.interval90MW) {
    setTxt('#intervalText', `${fmtCap(TOTAL_MW)}, 90% CI ${fmtCap(CAP.interval90MW[0])} – ${fmtCap(CAP.interval90MW[1])}`);
  }
  setTxt('#densityText', densityText);
  const st = CAP.settings || {};
  const unit = META.cadence === 'quarter' ? 'quarter' : 'half-year';
  setTxt('#builtText', `the ${unit} in which Sentinel-2 (with Sentinel-1 cloud bridging and radar plateau confirmation) first reaches 85% of the array footprint (scaling up to 92% for utility-scale plants), with construction start traced backward to early onset (8% down to 1%, 0.10 ha floor).` +
    (dating ? ` Validated against ${dating.n_val ?? dating.n} OSM start dates (${Math.round(dating.within_1yr * 100)}% within one year) and a 46-system blind Sentinel-2 holdout (100% within ±1 quarter for ≥0.5 ha).` : ''));
})();

$('#copyCite')?.addEventListener('click', e => {
  navigator.clipboard?.writeText(CFG.citation || '').then(() => { e.target.textContent = 'Copied'; setTimeout(() => e.target.textContent = 'Copy citation', 1600); });
});

/* ---------- KPIs ---------- */
(function kpis() {
  const dc = META.dcAc, ilr = dc && dc.defaultIlr;
  const dcAdj = dc && Number.isFinite(dc.dcEquivalentMW) && dc.dcEquivalentMW > TOTAL_MW;
  const dcMW = dcAdj ? dc.dcEquivalentMW : TOTAL_MW;
  const dcAdjGW = (dcMW / 1000).toFixed(2);
  const items = [
    { v: META.n, d: 0, unit: 'systems' },
    { v: dcMW / 1000, d: 2, unit: dcAdj ? 'GWp' : 'GW', dcTip: dcAdj ? 'Click to view breakdown' : '' },
    { v: META.countries, d: 0, unit: 'countries' },
    { v: META.areaHa, d: 0, unit: 'ha' },
  ];
  const box = $('#kpis');
  box.innerHTML = items.map(k => k.dcTip
    ? `<div class="kpi kpi-has-tip" tabindex="0" role="button" aria-label="Global capacity: ${dcAdjGW} GWp DC-adjusted. Click to view breakdown"><dd>0</dd><div class="kpi-tip">${k.dcTip}</div></div>`
    : `<div class="kpi"><dd>0</dd></div>`).join('');
  const dcKpi = $('.kpi-has-tip', box);
  if (dcKpi) {
    const goBreakdown = () => $('#dcAcCard')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    dcKpi.addEventListener('click', goBreakdown);
    dcKpi.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); goBreakdown(); }
    });
  }
  const els = $$('dd', box);
  const t0 = performance.now(), dur = REDUCED ? 0 : 1200;
  (function tick(now) {
    const p = dur ? clamp((now - t0) / dur, 0, 1) : 1, e = 1 - Math.pow(1 - p, 3);
    els.forEach((el, i) => {
      const k = items[i], val = k.v * e;
      el.innerHTML = (k.d ? val.toFixed(k.d) : nf0.format(Math.round(val)))
        + (k.unit ? `<small>${k.unit}</small>` : '');
    });
    if (p < 1) requestAnimationFrame(tick);
  })(t0);
})();

/* =====================================================================
   MINI MAP ENGINE (Web-Mercator tiles + canvas overlay)
   ===================================================================== */
class MiniMap {
  constructor(el, canvas) {
    this.el = el; this.cv = canvas; this.ctx = canvas.getContext('2d');
    this.z = 2; this.cmx = .5; this.cmy = .5; this.minZ = 1; this.maxZ = 18;
    this.layers = []; this.cache = new Map(); this.bg = '#0a0e14';
    this.tileOk = 0; this.tileErr = 0;
    this.drawOverlay = null; this.onClick = null; this.onHover = null; this.onHint = null; this.onView = null;
    this.engaged = false; this.anim = null; this.ptrs = new Map(); this.padFn = null;
    this.resize();
    new ResizeObserver(() => this.resize()).observe(el);
    this.bind();
  }
  get size() { return 256 * Math.pow(2, this.z); }
  get pad() { return this.padFn ? this.padFn() : { l: 0, r: 0 }; }
  resize() {
    const r = this.el.getBoundingClientRect();
    if (!r.width || !r.height) return;
    this.w = r.width; this.h = r.height; this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.cv.width = Math.round(this.w * this.dpr); this.cv.height = Math.round(this.h * this.dpr);
    const pp = this.pad; this.minZ = Math.max(.5, Math.log2(Math.max(this.w - pp.l - pp.r, 200) / 256));
    if (this.z < this.minZ) this.z = this.minZ;
    this.clampView(); this.invalidate();
  }
  clampView() {
    const s = this.size, hw = this.w / 2 / s, hh = this.h / 2 / s, p = this.pad;
    const lo = Math.min(hw, (this.w / 2 - p.l) / s), hi = 1 - Math.min(hw, (this.w / 2 - p.r) / s);
    this.cmx = lo > hi ? .5 : clamp(this.cmx, lo, hi);
    this.cmy = hh >= .5 ? .5 : clamp(this.cmy, hh, 1 - hh);
  }
  toScreen(mx, my) { const s = this.size; return [(mx - this.cmx) * s + this.w / 2, (my - this.cmy) * s + this.h / 2]; }
  fromScreen(x, y) { const s = this.size; return [this.cmx + (x - this.w / 2) / s, this.cmy + (y - this.h / 2) / s]; }
  invalidate() { if (!this._raf) this._raf = requestAnimationFrame(() => this.draw()); }

  tile(layer, z, x, y, load) {
    const key = layer.id + '|' + z + '|' + x + '|' + y;
    let t = this.cache.get(key);
    if (!t && load) {
      t = { img: new Image(), ok: false, err: false };
      const sub = layer.subs ? layer.subs[(x + y) % layer.subs.length] : '';
      t.img.onload = () => { t.ok = true; this.tileOk++; this.invalidate(); };
      t.img.onerror = () => { t.err = true; this.tileErr++; this.invalidate(); };
      let url = layer.url.replace('{s}', sub).replace('{z}', z).replace('{x}', x).replace('{y}', y)
        .replace('{r}', layer.retina && this.dpr > 1 ? '@2x' : '');
      if (layer.noBlankAbove != null && z > layer.noBlankAbove) url += '?blankTile=false';
      t.img.src = url;
      this.cache.set(key, t);
      if (this.cache.size > 1000) {
        let n = 0;
        for (const k of this.cache.keys()) {
          if (+k.split('|')[1] <= 3) continue; // keep low-zoom overview/home tiles pinned in cache
          this.cache.delete(k);
          if (++n > 250) break;
        }
      }
    }
    return t;
  }
  drawTiles(layer) {
    const ctx = this.ctx, maxN = layer.maxNative || 19;
    const tz = clamp(Math.round(this.z), 0, maxN), n = 1 << tz;
    const ts = 256 * Math.pow(2, this.z - tz);
    const left = this.cmx * n - this.w / 2 / ts, top = this.cmy * n - this.h / 2 / ts;
    const x0 = Math.max(0, Math.floor(left)), x1 = Math.min(n - 1, Math.floor(left + this.w / ts));
    const y0 = Math.max(0, Math.floor(top)), y1 = Math.min(n - 1, Math.floor(top + this.h / ts));
    const shouldLoad = !this.anim; // avoid flooding Esri with 100+ abandoned mid-flight zoom tiles
    ctx.globalAlpha = layer.opacity ?? 1;
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const sx = (x - left) * ts, sy = (y - top) * ts, t = this.tile(layer, tz, x, y, shouldLoad);
      if (t && t.ok) { ctx.drawImage(t.img, sx, sy, ts + .6, ts + .6); continue; }
      if (t && t.err && shouldLoad && layer.noBlankAbove != null && tz > layer.noBlankAbove) {
        const k = tz - layer.noBlankAbove;
        this.tile(layer, layer.noBlankAbove, x >> k, y >> k, true);
      }
      for (let k = 1; k <= 8 && tz - k >= 0; k++) {
        const p = this.tile(layer, tz - k, x >> k, y >> k, false);
        if (p && p.ok) {
          const sw = p.img.naturalWidth / (1 << k);
          ctx.drawImage(p.img, (x - ((x >> k) << k)) * sw, (y - ((y >> k) << k)) * sw, sw, sw, sx, sy, ts + .6, ts + .6);
          break;
        }
      }
    }
    ctx.globalAlpha = 1;
  }
  draw() {
    this._raf = 0;
    if (!this.w) return;
    const ctx = this.ctx; ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.fillStyle = this.bg; ctx.fillRect(0, 0, this.w, this.h);
    for (const l of this.layers) this.drawTiles(l);
    if (this.drawOverlay) this.drawOverlay(ctx, this);
  }

  cancelAnim() { if (this.anim) { cancelAnimationFrame(this.anim.raf); this.anim = null; } }
  setView(mx, my, z) { this.z = clamp(z, this.minZ, this.maxZ); this.cmx = mx; this.cmy = my; this.clampView(); this.invalidate(); this.onView && this.onView(); }
  zoomAround(x, y, z) {
    const [mx, my] = this.fromScreen(x, y);
    this.z = clamp(z, this.minZ, this.maxZ);
    const s = this.size; this.cmx = mx - (x - this.w / 2) / s; this.cmy = my - (y - this.h / 2) / s;
    this.clampView(); this.invalidate(); this.onView && this.onView();
  }
  flyTo(mx, my, z, dur = 800) {
    this.cancelAnim(); z = clamp(z, this.minZ, this.maxZ);
    if (REDUCED || !dur) return this.setView(mx, my, z);
    const a = { mx: this.cmx, my: this.cmy, z: this.z }, t0 = performance.now();
    const dz = z - a.z;
    const dist = Math.hypot(mx - a.mx, my - a.my) * 256 * Math.pow(2, Math.min(a.z, z));
    // Only arc out when panning laterally at similar zoom; zoom straight in/out otherwise
    const arc = Math.abs(dz) < 2 ? Math.min(1.8, 0.9 * Math.log2(1 + dist / Math.max(this.w, 400))) : 0;
    const step = now => {
      const p = clamp((now - t0) / dur, 0, 1), e = p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
      const curZ = Math.max(this.minZ, lerp(a.z, z, e) - arc * Math.sin(Math.PI * e));
      // Scale-weighted center interpolation keeps the target moving straight toward center when zooming in
      const posT = Math.abs(dz) > 0.5 ? (1 - Math.pow(2, a.z - curZ)) / (1 - Math.pow(2, -dz)) : e;
      this.anim = p < 1 ? { raf: requestAnimationFrame(step) } : null;
      this.setView(lerp(a.mx, mx, clamp(posT, 0, 1)), lerp(a.my, my, clamp(posT, 0, 1)), curZ);
    };
    this.anim = { raf: requestAnimationFrame(step) };
  }
  zoomAnimated(dz, x = this.w / 2, y = this.h / 2) {
    this.cancelAnim();
    const target = clamp(Math.round((this.z + dz) * 2) / 2, this.minZ, this.maxZ), z0 = this.z;
    if (REDUCED) return this.zoomAround(x, y, target);
    const t0 = performance.now(), dur = 260;
    const step = now => {
      const p = clamp((now - t0) / dur, 0, 1), e = 1 - Math.pow(1 - p, 3);
      this.anim = p < 1 ? { raf: requestAnimationFrame(step) } : null;
      this.zoomAround(x, y, lerp(z0, target, e));
    };
    this.anim = { raf: requestAnimationFrame(step) };
  }
  fitMerc(b, o = {}) {
    const pad = Object.assign({ l: 40, t: 40, r: 40, b: 40 }, o.pad || {});
    const aw = Math.max(80, this.w - pad.l - pad.r), ah = Math.max(80, this.h - pad.t - pad.b);
    const dx = Math.max(b[2] - b[0], 1e-9), dy = Math.max(b[3] - b[1], 1e-9);
    let z = Math.log2(Math.min(aw / (dx * 256), ah / (dy * 256)));
    z = clamp(z, this.minZ, o.maxZoom ?? 16);
    const s = 256 * Math.pow(2, z), bx = (b[0] + b[2]) / 2, by = (b[1] + b[3]) / 2;
    const cx = pad.l + aw / 2, cy = pad.t + ah / 2;
    const mx = bx - (cx - this.w / 2) / s, my = by - (cy - this.h / 2) / s;
    if (o.instant) this.setView(mx, my, z); else this.flyTo(mx, my, z, o.dur ?? 1000);
  }

  bind() {
    const el = this.el; let moved = 0, downT = 0, rect = null, pinch = null, lastMid = null;
    const pos = e => [e.clientX - rect.left, e.clientY - rect.top];
    el.addEventListener('pointerdown', e => {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      rect = el.getBoundingClientRect(); el.setPointerCapture(e.pointerId);
      this.ptrs.set(e.pointerId, pos(e)); this.engaged = true; this.cancelAnim(); el.focus({ preventScroll: true });
      if (this.ptrs.size === 1) { moved = 0; downT = Date.now(); }
      if (this.ptrs.size === 2) {
        const [a, b] = [...this.ptrs.values()];
        pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: this.z }; lastMid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      }
    });
    el.addEventListener('pointermove', e => {
      rect = el.getBoundingClientRect(); const p = pos(e);
      if (!this.ptrs.has(e.pointerId)) { if (e.pointerType === 'mouse' && this.onHover) this.onHover(p); return; }
      const prev = this.ptrs.get(e.pointerId); this.ptrs.set(e.pointerId, p);
      if (this.ptrs.size === 1) {
        const dx = p[0] - prev[0], dy = p[1] - prev[1]; moved += Math.abs(dx) + Math.abs(dy);
        if (moved > 4) {
          el.classList.add('dragging');
          const s = this.size; this.cmx -= dx / s; this.cmy -= dy / s; this.clampView(); this.invalidate(); this.onView && this.onView();
        }
      } else if (this.ptrs.size === 2 && pinch) {
        const [a, b] = [...this.ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        const s = this.size; this.cmx -= (mid[0] - lastMid[0]) / s; this.cmy -= (mid[1] - lastMid[1]) / s; lastMid = mid;
        this.zoomAround(mid[0], mid[1], pinch.z + Math.log2(d / pinch.d)); moved = 99;
      }
    });
    const up = e => {
      if (!this.ptrs.has(e.pointerId)) return;
      const single = this.ptrs.size === 1; const p = this.ptrs.get(e.pointerId);
      this.ptrs.delete(e.pointerId); el.classList.remove('dragging'); if (this.ptrs.size < 2) pinch = null;
      if (single && moved < 5 && Date.now() - downT < 600 && e.type === 'pointerup' && this.onClick) this.onClick(p);
    };
    el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    el.addEventListener('pointerleave', () => { if (!this.ptrs.size && this.onHover) this.onHover(null); });
    el.addEventListener('wheel', e => {
      if (!this.engaged && !e.ctrlKey) { this.onHint && this.onHint(); return; }
      e.preventDefault(); this.cancelAnim(); rect = el.getBoundingClientRect();
      const k = e.ctrlKey ? .01 : (e.deltaMode === 1 ? .08 : .0035);
      this.zoomAround(e.clientX - rect.left, e.clientY - rect.top, this.z + clamp(-e.deltaY * k, -1, 1));
    }, { passive: false });
    el.addEventListener('dblclick', e => {
      rect = el.getBoundingClientRect();
      const x = e.clientX - rect.left, y = e.clientY - rect.top;
      if (this.onDblClick && this.onDblClick([x, y])) return;
      this.zoomAnimated(1, x, y);
    });
    el.addEventListener('keydown', e => {
      const s = this.size, st = 80 / s;
      if (e.key === 'ArrowLeft') this.cmx -= st; else if (e.key === 'ArrowRight') this.cmx += st;
      else if (e.key === 'ArrowUp') this.cmy -= st; else if (e.key === 'ArrowDown') this.cmy += st;
      else if (e.key === '+' || e.key === '=') return this.zoomAnimated(1);
      else if (e.key === '-') return this.zoomAnimated(-1);
      else return;
      e.preventDefault(); this.clampView(); this.invalidate(); this.onView && this.onView();
    });
  }
}

/* =====================================================================
   EXPLORER
   ===================================================================== */
const explorerEl = $('#explorer'), mapEl = $('#mapEl'), map = new MiniMap(mapEl, $('#mapCanvas'));
const F = { capSrc: 'all', q: '', country: '', off: new Set(), colorBy: 'capacity', sortBy: 'cap', sortAsc: false, capMin: null, capMax: null, denMin: null, denMax: null, yrMin: null, yrMax: null, covMin: null, covMax: null, durBucket: null, rows: S.slice(), counts: {} };
let vis = new Uint8Array(S.length).fill(1);
let selected = null, hovered = null, drawn = [];
let waterReady = false;
const waterCache = new Map();

/* Keep scroll-to-zoom engaged while interacting anywhere inside the map explorer */
if (explorerEl) {
  const engage = () => { map.engaged = true; };
  explorerEl.addEventListener('pointerdown', engage);
  explorerEl.addEventListener('change', engage);
  explorerEl.addEventListener('input', engage);
  explorerEl.addEventListener('mouseleave', () => { map.engaged = false; });
}

/* On narrow screens, start with the sidebar closed so the map is unobstructed */
if (window.innerWidth <= 900) {
  $('#panel')?.classList.remove('open');
  $('#panelToggle')?.setAttribute('aria-expanded', 'false');
}

/* basemaps */
const KEY = (CFG.cartoKey || '').trim();
const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/';
const esriAttr = 'Tiles © <a href="https://www.esri.com" target="_blank" rel="noopener">Esri</a>';
const cartoAttr = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors, © <a href="https://carto.com/attributions" target="_blank" rel="noopener">CARTO</a>';
const cartoSubs = ['a', 'b', 'c', 'd'];
const BASES = KEY ? {
  light:  { bg: '#e8ecf1', layers: [{ id: 'cp', url: `https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(KEY)}`, subs: cartoSubs, retina: true, maxNative: 20 }], attr: cartoAttr },
  dark:   { bg: '#0a0e14', layers: [{ id: 'cd', url: `https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(KEY)}`, subs: cartoSubs, retina: true, maxNative: 20 }], attr: cartoAttr },
} : {
  light:  { bg: '#e8ecf1', layers: [{ id: 'el', url: ESRI + 'Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}', maxNative: 16, noBlankAbove: 13 },
                                      { id: 'elr', url: ESRI + 'Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}', maxNative: 16, noBlankAbove: 13 }],
            attr: esriAttr + ', HERE, Garmin, © OpenStreetMap contributors' },
  dark:   { bg: '#0a0e14', layers: [{ id: 'ed', url: ESRI + 'Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}', maxNative: 16 },
                                      { id: 'edr', url: ESRI + 'Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}', maxNative: 16 }],
            attr: esriAttr + ', HERE, Garmin, © OpenStreetMap contributors' },
};
BASES.sat = { bg: '#0a0e14', layers: [{ id: 'ei', url: ESRI + 'World_Imagery/MapServer/tile/{z}/{y}/{x}', maxNative: 19 }],
              attr: esriAttr + ', Maxar, Earthstar Geographics' };
const esriDateCache = new Map();
const MONTHS_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function parseEsriDate(raw) {
  if (!raw || raw === 'Null') return null;
  let y, m, d;
  const s = String(raw).trim();
  const mdy = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (mdy) { m = +mdy[1]; d = +mdy[2]; y = +mdy[3]; }
  else {
    const dt = new Date(s);
    if (isNaN(dt)) return null;
    y = dt.getUTCFullYear(); m = dt.getUTCMonth() + 1; d = dt.getUTCDate();
  }
  if (!y || y < 2000 || y > 2035) return null;
  const mon = MONTHS_SHORT[m - 1] || '';
  return { year: y, month: m, day: d, label: `${d} ${mon} ${y}`, short: `${mon} '${String(y).slice(2)}`, fracYr: y + (m - 0.5) / 12 };
}
function fetchEsriDate(lon, lat, z = 15) {
  const zz = Math.round(clamp(z, 9, 17));
  const key = `${lon.toFixed(3)},${lat.toFixed(3)},${zz}`;
  if (esriDateCache.has(key)) return Promise.resolve(esriDateCache.get(key));
  const span = 180 / Math.pow(2, zz);
  const qs = new URLSearchParams({
    f: 'json',
    geometry: JSON.stringify({ x: lon, y: lat, spatialReference: { wkid: 4326 } }),
    geometryType: 'esriGeometryPoint',
    sr: '4326',
    layers: 'all',
    tolerance: '0',
    mapExtent: `${lon - span},${lat - span},${lon + span},${lat + span}`,
    imageDisplay: '256,256,96',
    returnGeometry: 'false',
  });
  return fetch(`${ESRI}World_Imagery/MapServer/identify?${qs}`)
    .then(r => r.ok ? r.json() : null)
    .then(data => {
      const results = (data && data.results) || [];
      let parsed = null;
      for (const r of results) {
        const p = parseEsriDate(r.attributes && r.attributes.SRC_DATE2);
        if (p) { parsed = p; if (r.layerName && /high|metro|15cm|30cm|60cm/i.test(r.layerName)) break; }
      }
      esriDateCache.set(key, parsed);
      return parsed;
    })
    .catch(() => null);
}
const unmerc = (mx, my) => [mx * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * my))) * 180 / Math.PI];
let esriMapTimer = null;
function updateMapEsriDate(lon, lat, z) {
  const attr = $('#attrib');
  if (!attr) return;
  if (curBase !== 'sat') { attr.innerHTML = (BASES[curBase] || BASES.light).attr; return; }
  if (z < 10) { attr.innerHTML = BASES.sat.attr; return; }
  fetchEsriDate(lon, lat, z).then(info => {
    if (curBase !== 'sat') return;
    attr.innerHTML = (info ? `<b>Satellite photo: ${esc(info.label)}</b> · ` : '') + BASES.sat.attr;
  });
}
map.onView = () => {
  if (curBase !== 'sat') return;
  clearTimeout(esriMapTimer);
  esriMapTimer = setTimeout(() => {
    if (curBase !== 'sat') return;
    const [lon, lat] = unmerc(map.cmx, map.cmy);
    updateMapEsriDate(lon, lat, map.z);
  }, 450);
};
let curBase = 'light';
let showPolygons = true;
function setPolygons(on) {
  showPolygons = !!on;
  const btn = $('#polyToggle');
  if (btn) {
    const label = showPolygons ? 'Hide polygons' : 'Show polygons';
    btn.classList.toggle('on', showPolygons);
    btn.setAttribute('aria-pressed', String(showPolygons));
    btn.setAttribute('aria-label', label);
    btn.title = label;
  }
  map.invalidate();
}
$('#polyToggle')?.addEventListener('click', () => setPolygons(!showPolygons));
function setBase(k) {
  const b = BASES[k] || BASES.light;
  curBase = k;
  renderLegend();
  map.layers = b.layers; map.bg = b.bg; map.tileOk = 0; map.tileErr = 0;
  $('#attrib').innerHTML = b.attr; $$('#baseSeg button').forEach(x => x.classList.toggle('on', x.dataset.base === k));
  if (k === 'sat') {
    const [lon, lat] = selected ? [selected.lon, selected.lat] : unmerc(map.cmx, map.cmy);
    updateMapEsriDate(lon, lat, Math.max(map.z, selected ? 14 : map.z));
  }
  if (selected && typeof syncDetailSatDot === 'function') syncDetailSatDot(selected);
  $('#mapBanner').hidden = true; map.invalidate();
  clearTimeout(setBase.t);
  setBase.t = setTimeout(() => {
    if (map.tileOk === 0 && map.tileErr > 3) {
      const ban = $('#mapBanner');
      ban.textContent = KEY && k !== 'sat' ? 'Basemap tiles did not load. Check your connection and CARTO key.' : 'Basemap tiles did not load. Systems are still shown.';
      ban.hidden = false;
    }
  }, 5000);
}
$$('#baseSeg button').forEach(b => b.addEventListener('click', () => setBase(b.dataset.base)));

/* geometry (lazy) */
function loadScript(src) { return new Promise((res, rej) => { const s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = rej; document.head.appendChild(s); }); }
function prepShapes(g) {
  const polys = g.t === 'P' ? [g.c] : g.c, out = [];
  for (const rings of polys) {
    let x0 = 9, y0 = 9, x1 = -9, y1 = -9; const rs = [];
    rings.forEach((ring, ri) => {
      const a = new Float64Array(ring.length * 2);
      ring.forEach((p, k) => {
        const m = merc(p[0], p[1]); a[2 * k] = m[0]; a[2 * k + 1] = m[1];
        if (ri === 0) { if (m[0] < x0) x0 = m[0]; if (m[0] > x1) x1 = m[0]; if (m[1] < y0) y0 = m[1]; if (m[1] > y1) y1 = m[1]; }
      });
      rs.push(a);
    });
    out.push({ rings: rs, bb: [x0, y0, x1, y1] });
  }
  return out;
}
loadScript('data/geometry.js').then(() => {
  const G = window.FPV_GEOM || {};
  S.forEach(s => {
    const g = G[s.id]; if (!g) return;
    s.shapes = prepShapes(g);
    let x0 = 9, y0 = 9, x1 = -9, y1 = -9;
    s.shapes.forEach(sh => { x0 = Math.min(x0, sh.bb[0]); y0 = Math.min(y0, sh.bb[1]); x1 = Math.max(x1, sh.bb[2]); y1 = Math.max(y1, sh.bb[3]); });
    s.bb = [x0, y0, x1, y1];
  });
  window.FPV_GEOM = null; map.invalidate();
}).catch(() => {});
function ensureWater(sys) {
  const finish = () => {
    const h = (window.FPV_WATER_OF || {})[sys.id];
    if (!h) return;
    if (!waterCache.has(h)) waterCache.set(h, (window.FPV_WATER_SETS[h] || []).map(f => ({ k: f.k, n: f.n, shapes: prepShapes(f.g) })));
    map.invalidate();
  };
  if (waterReady) return finish();
  loadScript('data/water.js').then(() => { waterReady = true; finish(); }).catch(() => {});
}

let tsReady = false, tsPromise = null;
function ensureTimeSeries(cb) {
  if (tsReady && window.FPV_TS) { cb(window.FPV_TS); return; }
  if (!tsPromise) tsPromise = loadScript('data/timeseries.js').then(() => { tsReady = true; return window.FPV_TS; }).catch(() => null);
  tsPromise.then(ts => { if (ts) cb(ts); });
}

function durColor(s) {
  if (s.ms) return '#0f766e';
  const firstP = (META.timeline[0] || {}).period;
  if (s.bq == null || !s.bh || s.bh === firstP) return '#94a3b8';
  if (s.bq === 0) return '#93c5fd';
  if (s.bq === 1) return '#38bdf8';
  if (s.bq <= 3) return '#1d6fa5';
  if (s.bq <= 5) return '#d97706';
  return '#dc2626';
}
function colorOf(s) {
  if (F.colorBy === 'uniform') return FPV_COLOR;
  if (F.colorBy === 'year') return s.by != null ? yearColor(s.by) : '#64748b';
  if (F.colorBy === 'duration') return durColor(s);
  if (F.colorBy === 'coverage') {
    if ((s.cl === 'lake_or_reservoir' || s.cl === 'river' || s.cl === 'other_water') && validCoverage(s)) return covColor(s.cov);
    return '#64748b';
  }
  if (F.colorBy === 'capacity') return capOf(s) != null ? capColor(capOf(s)) : '#64748b';
  if (F.colorBy === 'density') return density(s) != null ? denColor(density(s)) : '#64748b';
  if (F.colorBy === 'source') return s.src === 'none' ? '#64748b' : FPV_COLOR;
  return (CLASSES[s.cl] || CLASSES.unmatched).color;
}

/* overlay */
const selGroup = s => (s.wu && byWater.get(s.wu)) || [s];
map.drawOverlay = function (ctx, m) {
  const sz = m.size, ox = m.w / 2 - m.cmx * sz, oy = m.h / 2 - m.cmy * sz, W = m.w, H = m.h;
  drawn = [];
  const trace = sh => {
    ctx.beginPath();
    for (const a of sh.rings) {
      for (let k = 0; k < a.length; k += 2) { const x = a[k] * sz + ox, y = a[k + 1] * sz + oy; k ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }
      ctx.closePath();
    }
  };
  const onScreen = sh => { const x0 = sh.bb[0] * sz + ox, x1 = sh.bb[2] * sz + ox, y0 = sh.bb[1] * sz + oy, y1 = sh.bb[3] * sz + oy; return x1 > -20 && x0 < W + 20 && y1 > -20 && y0 < H + 20; };
  let hasPoly = false;

  if (selected) {
    const h = (window.FPV_WATER_OF || {})[selected.id], ws = h && waterCache.get(h);
    if (ws) for (const f of ws) {
      if (f.k === 'ocean') continue;
      const col = /river|canal|stream|drain/.test(f.k || '') ? CLASSES.river.color : f.k === 'wetland' ? CLASSES.other_water.color : CLASSES.lake_or_reservoir.color;
      for (const sh of f.shapes) {
        if (!onScreen(sh)) continue;
        hasPoly = true;
        if (!showPolygons) continue;
        trace(sh); ctx.globalAlpha = .14; ctx.fillStyle = col; ctx.fill('evenodd');
        ctx.globalAlpha = .9; ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.setLineDash([6, 5]); ctx.stroke(); ctx.setLineDash([]);
      }
    }
  }
  const showOpen = F.colorBy === 'source';
  for (const s of drawOrder) {
    if (!vis[s.i]) continue;
    const x = s.mx * sz + ox, y = s.my * sz + oy;
    if (x < -70 || x > W + 70 || y < -70 || y > H + 70) continue;
    const r = Math.min(12.5, 2.4 + .9 * Math.sqrt(s.a));
    let t = 0;
    if (s.shapes) { const px = Math.max((s.bb[2] - s.bb[0]) * sz, (s.bb[3] - s.bb[1]) * sz); t = clamp((px - r * 1.2) / (r * 1.6 + 6), 0, 1); }
    const col = colorOf(s), open = showOpen && s.src === 'estimated';
    if (t < 1) {
      if (open) {
        ctx.globalAlpha = .92 * (1 - t); ctx.fillStyle = curBase === 'light' ? '#ffffff' : '#0a0e14'; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.2832); ctx.fill();
        ctx.globalAlpha = .95 * (1 - t); ctx.strokeStyle = col; ctx.lineWidth = 1.7; ctx.stroke();
      } else {
        ctx.globalAlpha = .9 * (1 - t); ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x, y, r, 0, 6.2832); ctx.fill();
        ctx.globalAlpha = .75 * (1 - t); ctx.strokeStyle = curBase === 'light' ? 'rgba(255,255,255,.92)' : 'rgba(6,10,16,.85)'; ctx.lineWidth = 1; ctx.stroke();
      }
    }
    if (t > 0) {
      hasPoly = true;
      if (showPolygons) for (const sh of s.shapes) {
        if (!onScreen(sh)) continue;
        trace(sh); ctx.globalAlpha = (open ? .18 : .58) * t; ctx.fillStyle = col; ctx.fill('evenodd');
        ctx.globalAlpha = t; ctx.strokeStyle = col; ctx.lineWidth = open ? 1.8 : 1.4; ctx.stroke();
      }
    }
    drawn.push({ s, x, y, r, t });
  }
  const polyBtn = $('#polyToggle');
  if (polyBtn) polyBtn.hidden = showPolygons && !hasPoly;
  ctx.globalAlpha = 1;
  const ring = (s, w, col) => {
    const d = drawn.find(q => q.s === s); if (!d) return;
    ctx.strokeStyle = col; ctx.lineWidth = w;
    if (d.t > .5) { if (showPolygons) for (const sh of s.shapes) { if (onScreen(sh)) { trace(sh); ctx.stroke(); } } }
    else { ctx.beginPath(); ctx.arc(d.x, d.y, d.r + 3, 0, 6.2832); ctx.stroke(); }
  };
  const hiCol = curBase === 'light' ? '#0f172a' : '#ffffff';
  if (hovered && hovered !== selected) ring(hovered, 2, hiCol);
  if (selected) {
    selGroup(selected).forEach(g => ring(g, g === selected ? 2.8 : 1.8, hiCol));
    const d = drawn.find(q => q.s === selected);
    if (d && d.t < .9 && !REDUCED) {
      const ph = (performance.now() % 1800) / 1800;
      ctx.globalAlpha = (1 - ph) * .7; ctx.strokeStyle = hiCol; ctx.lineWidth = 1.8;
      ctx.beginPath(); ctx.arc(d.x, d.y, d.r + 4 + ph * 20, 0, 6.2832); ctx.stroke(); ctx.globalAlpha = 1;
      map.invalidate();
    }
  }
};
function pointInShape(mx, my, sh) {
  if (mx < sh.bb[0] || mx > sh.bb[2] || my < sh.bb[1] || my > sh.bb[3]) return false;
  let inside = false;
  for (const a of sh.rings) {
    for (let i = 0, j = a.length - 2; i < a.length; j = i, i += 2) {
      const xi = a[i], yi = a[i + 1], xj = a[j], yj = a[j + 1];
      if ((yi > my) !== (yj > my) && mx < (xj - xi) * (my - yi) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}
function hitTest(p) {
  const [mx, my] = map.fromScreen(p[0], p[1]);
  for (let k = drawn.length - 1; k >= 0; k--) {
    const d = drawn[k];
    if (d.t > .5 && d.s.shapes) { if (d.s.shapes.some(sh => pointInShape(mx, my, sh))) return d.s; }
    else if (Math.hypot(p[0] - d.x, p[1] - d.y) <= d.r + 3.5) return d.s;
  }
  return null;
}

const tip = $('#mapTip');
map.onHover = p => {
  const s = p ? hitTest(p) : null;
  mapEl.classList.toggle('hit', !!s);
  if (s !== hovered) { hovered = s; map.invalidate(); }
  if (!s) { tip.hidden = true; return; }
  tip.innerHTML = `<b>${esc(title(s))}</b><span>${esc(s.cn)} · ${fmtArea(s.a)}${capOf(s) != null ? ' · ' + capText(s) : ''}${(F.colorBy === 'density' || F.sortBy === 'den') && density(s) != null ? ' · ' + denText(s) : ''}</span>` +
    (map.z < 11 ? `<span style="display:block;font-size:10.5px;color:#64748b;margin-top:2px">Double-click to zoom in</span>` : '');
  tip.hidden = false;
  const tw = tip.offsetWidth, th = tip.offsetHeight;
  tip.style.left = clamp(p[0] + 14, 6, map.w - tw - 6) + 'px'; tip.style.top = clamp(p[1] + 14, 6, map.h - th - 6) + 'px';
};
map.onClick = p => { const s = hitTest(p); if (s) select(s, { fly: false }); else if (selected) closeDetail(); };
map.onDblClick = p => { const s = hitTest(p); if (!s) return false; select(s, { fly: true }); return true; };
let hintT; map.onHint = () => { const h = $('#mapHint'); h.hidden = false; clearTimeout(hintT); hintT = setTimeout(() => h.hidden = true, 1600); };

function padding() {
  const wide = window.innerWidth > 900, open = !$('#detail').hidden;
  return { l: 36, r: wide && open ? 364 : 36, t: 48, b: !wide && open ? Math.round((map.h || 560) * .56) : 56 };
}
map.padFn = () => padding();
map.resize();
function homeView(instant) {
  let x0 = 9, y0 = 9, x1 = -9, y1 = -9;
  S.forEach(s => { x0 = Math.min(x0, s.mx); x1 = Math.max(x1, s.mx); y0 = Math.min(y0, s.my); y1 = Math.max(y1, s.my); });
  map.fitMerc([x0, y0, x1, y1], { pad: padding(), maxZoom: 6, instant });
}
function fitRows(rows, instant) {
  if (!rows.length) return;
  let x0 = 9, y0 = 9, x1 = -9, y1 = -9;
  rows.forEach(s => {
    const b = s.bb || [s.mx, s.my, s.mx, s.my];
    x0 = Math.min(x0, b[0]); x1 = Math.max(x1, b[2]); y0 = Math.min(y0, b[1]); y1 = Math.max(y1, b[3]);
  });
  map.fitMerc([x0, y0, x1, y1], { pad: padding(), maxZoom: rows.length <= 4 ? 15 : 11, instant });
}

/* ---------- filters ---------- */
const SRC_LABEL = { tagged: 'Recorded nameplate', estimated: 'Area-estimated', none: 'Unknown' };
const SRC_TAG_LABEL = { tagged: 'Recorded', dc: 'Confirmed DC', ac: 'Confirmed AC', unspec: 'DC or AC (MW/kW)', estimated: 'Estimated' };
function clearFilters() {
  F.capSrc = 'all'; F.q = ''; F.country = ''; F.off.clear();
  F.capMin = F.capMax = F.denMin = F.denMax = F.yrMin = F.yrMax = F.covMin = F.covMax = F.durBucket = null;
}
function hasSubFilters() {
  return !!(F.capSrc !== 'all' || F.off.size ||
    F.capMin != null || F.capMax != null || F.denMin != null || F.denMax != null ||
    F.yrMin != null || F.yrMax != null || F.covMin != null || F.covMax != null || F.durBucket);
}
function hasActiveFilters() {
  return !!(F.q || F.country || hasSubFilters());
}
function applyFilters(opts = {}) {
  const terms = F.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const firstPeriod = (META.timeline[0] || {}).period;
  vis = new Uint8Array(S.length); const rows = [], counts = {};
  for (const s of S) {
    if (!matchesCapSrc(s, F.capSrc)) continue;
    if (F.country && s.cn !== F.country) continue;
    if (terms.length && !terms.every(t => s.search.includes(t))) continue;
    if (F.capMin != null || F.capMax != null) {
      const c = capOf(s);
      if (c == null || (F.capMin != null && c < F.capMin) || (F.capMax != null && c >= F.capMax)) continue;
    }
    if (F.denMin != null || F.denMax != null) {
      const d = density(s);
      if (d == null || (F.denMin != null && d < F.denMin) || (F.denMax != null && d >= F.denMax)) continue;
    }
    if (F.yrMin != null || F.yrMax != null) {
      if (s.by == null || (F.yrMin != null && s.by < F.yrMin) || (F.yrMax != null && s.by > F.yrMax)) continue;
    }
    if (F.covMin != null || F.covMax != null) {
      if (s.cl === 'ocean' || s.cov == null || (F.covMin != null && s.cov < F.covMin) || (F.covMax != null && s.cov >= F.covMax)) continue;
    }
    if (F.durBucket) {
      if (F.durBucket.ms) {
        if (!s.ms) continue;
      } else {
        if (s.ms || s.bq == null || !s.bh || s.bh === firstPeriod) continue;
        if (s.bq < F.durBucket.min || s.bq > F.durBucket.max) continue;
      }
    }
    counts[s.cl] = (counts[s.cl] || 0) + 1;
    if (F.off.has(s.cl)) continue;
    vis[s.i] = 1; rows.push(s);
  }
  F.rows = rows; F.counts = counts;
  updateCapScale(rows);
  renderChips(); renderCtxBar(); renderStats(); renderLegend(); renderList();
  if ($('#q').value !== F.q) $('#q').value = F.q;
  $('#country').value = F.country; if ($('#capSrc')) $('#capSrc').value = F.capSrc;
  const extraCount = F.off.size + (F.capSrc !== 'all' ? 1 : 0);
  const badge = $('#filterBadge');
  if (badge) { badge.hidden = extraCount === 0; badge.textContent = String(extraCount); }
  const rst = $('#resetBtn');
  if (rst) rst.hidden = !hasActiveFilters();
  const fdot = $('#filterDot');
  if (fdot) fdot.hidden = !hasSubFilters();
  if (hovered && !vis[hovered.i]) hovered = null;
  if (selected && !vis[selected.i]) closeDetail();
  map.invalidate();
  if (opts.fit && rows.length) {
    fitRows(rows);
    if (rows.length === 1 && selected !== rows[0]) select(rows[0], { fly: false });
  }
}
function renderChips() {
  const el = $('#chips'); if (!el) return;
  const order = ['lake_or_reservoir', 'river', 'other_water', 'ocean', 'unmatched'];
  const total = {}; S.forEach(s => total[s.cl] = (total[s.cl] || 0) + 1);
  el.innerHTML = order.filter(k => total[k]).map(k => {
    const c = CLASSES[k];
    return `<button type="button" class="chip${F.off.has(k) ? ' off' : ''}" data-k="${k}" style="--c:${c.color}" aria-pressed="${!F.off.has(k)}"><i></i>${esc(c.label)} <em>${nf0.format(F.counts[k] || 0)}</em></button>`;
  }).join('');
}
$('#chips')?.addEventListener('click', e => {
  const b = e.target.closest('.chip'); if (!b) return;
  F.off.has(b.dataset.k) ? F.off.delete(b.dataset.k) : F.off.add(b.dataset.k);
  if (selected && F.off.has(selected.cl)) closeDetail(); applyFilters();
});
function renderStats() {
  const r = F.rows, area = r.reduce((a, s) => a + s.a, 0);
  const dc = S.some(s => s.dc != null), totCap = r.reduce((a, s) => a + (dc ? (dcCapOf(s) || 0) : (capOf(s) || 0)), 0);
  $('#miniStats').innerHTML = [
    [nf0.format(r.length), 'Systems'],
    [totCap ? (dc ? fmtCapDc(totCap) : fmtCap(totCap)) : '—', 'Capacity'],
    [area >= 1e4 ? nf1.format(area / 1000) + 'k ha' : nf0.format(area) + ' ha', 'Area'],
  ].map(([v, l]) => `<div><b>${v}</b><span>${l}</span></div>`).join('');
}
function sortRows(rows) {
  const k = F.sortBy, dir = F.sortAsc ? -1 : 1, a = [...rows];
  const cmpNum = (vx, vy) => {
    const mx = vx == null, my = vy == null;
    if (mx && my) return 0;
    if (mx) return 1;
    if (my) return -1;
    return (vy - vx) * dir;
  };
  if (k === 'area') a.sort((x, y) => cmpNum(x.a, y.a));
  else if (k === 'cap') a.sort((x, y) => cmpNum(capOf(x), capOf(y)) || (y.a - x.a) * dir);
  else if (k === 'den') a.sort((x, y) => cmpNum(density(x), density(y)) || (y.a - x.a) * dir);
  else if (k === 'built') {
    a.sort((x, y) => {
      const bx = x.bh || '', by = y.bh || '';
      if (!bx && !by) return (y.a - x.a) * dir;
      if (!bx) return 1;
      if (!by) return -1;
      return by.localeCompare(bx) * dir || (y.a - x.a) * dir;
    });
  } else if (k === 'cov') a.sort((x, y) => cmpNum(x.cl === 'ocean' ? null : x.cov, y.cl === 'ocean' ? null : y.cov));
  else a.sort((x, y) => title(x).localeCompare(title(y)) * dir);
  return a;
}
function renderList() {
  const rows = sortRows(F.rows);
  $('#listCount').textContent = `${nf0.format(rows.length)} system${rows.length === 1 ? '' : 's'}`;
  const ul = $('#list');
  const q = F.q.trim().toLowerCase();
  const isGeoOrId = !q || q.length < 2 || /^(way|relation)[_/\s]?\d*$/.test(q) ||
    countries.some(c => c.toLowerCase().includes(q)) ||
    ['asia', 'europe', 'middle east', 'north america', 'south america', 'africa', 'oceania'].some(r => r.includes(q));
  const opNote = !isGeoOrId
    ? '<li class="list-note">Note: operator and plant-name metadata is still sparse in OpenStreetMap, so keyword searches may not return every installation.</li>'
    : '';
  if (!rows.length) { ul.innerHTML = '<li class="empty">No systems match these filters.</li>' + opNote; return; }
  ul.innerHTML = rows.map(s => {
    const covTxt = s.cov != null && s.cl !== 'ocean' ? fmtPct(s.cov) : '';
    const right = F.sortBy === 'den' ? denText(s) : (F.sortBy === 'cov' || capOf(s) == null ? (covTxt || '—') : capText(s));
    return `<li><button type="button" data-id="${esc(s.id)}" class="${selected === s ? 'sel' : ''}"><span class="dot" style="background:${colorOf(s)}"></span>
      <span><span class="nm">${esc(title(s))}</span><span class="mt">${esc(s.cn)} · ${fmtArea(s.a)}${s.by ? ' · ' + s.by : ''}</span></span><span class="rt${s.src === 'estimated' ? ' est' : ''}">${right}</span></button></li>`;
  }).join('') + opNote;
}
$('#list').addEventListener('click', e => { const b = e.target.closest('button[data-id]'); if (b) select(byId.get(b.dataset.id), { fly: true }); });

let qT;
$('#q').addEventListener('input', e => { F.q = e.target.value; clearTimeout(qT); qT = setTimeout(() => applyFilters({ fit: true }), 260); });
$('#country').innerHTML = `<option value="">All countries</option>` +
  countries.map(c => `<option value="${esc(c)}">${esc(c)} (${S.filter(s => s.cn === c).length})</option>`).join('');
$('#country').addEventListener('change', e => {
  F.country = e.target.value; history.replaceState(null, '', F.country ? '#c=' + encodeURIComponent(F.country) : '#explore');
  closeDetail(); applyFilters({ fit: true }); if (!F.country) homeView();
});
if ($('#capSrc')) {
  $('#capSrc').innerHTML = `<option value="all">All (${nf0.format(S.length)})</option>` +
    ['tagged', 'estimated'].map(k => `<option value="${k}">${SRC_LABEL[k]} (${nf0.format(SRC_N[k])})</option>`).join('');
  $('#capSrc').addEventListener('change', e => {
    F.capSrc = e.target.value;
    if (selected && F.capSrc !== 'all' && selected.src !== F.capSrc) closeDetail();
    applyFilters();
  });
}

function renderLegend() {
  const el = $('#legend'), k = F.colorBy;
  el.hidden = k === 'uniform';
  if (k === 'capacity') el.innerHTML = `<span class="leg-lo">${fmtLegendCap(capScale.lo)}</span><i class="grad cap"></i><span class="leg-hi">${fmtLegendCap(capScale.hi)}</span>`;
  else if (k === 'density') el.innerHTML = '<span class="leg-lo">≤0.6 MW/ha</span><i class="grad den"></i><span class="leg-hi">≥1.8 MW/ha</span>';
  else if (k === 'year') el.innerHTML = '<span class="leg-lo">≤2017</span><i class="grad yr"></i><span class="leg-hi">2026</span>';
  else if (k === 'duration') el.innerHTML = [['#93c5fd', '0 Q'], ['#38bdf8', '1 Q'], ['#1d6fa5', '2–3 Q'], ['#d97706', '4–5 Q'], ['#dc2626', '≥6 Q'], ['#0f766e', 'Multi-stage']].map(([c, l]) => `<span class="key"><i class="dot" style="background:${c}"></i>${l}</span>`).join('');
  else if (k === 'coverage') el.innerHTML = '<span class="leg-lo">0%</span><i class="grad cov"></i><span class="leg-hi">≥70% water</span>';
  else if (k === 'class') el.innerHTML = ['lake_or_reservoir', 'river', 'other_water', 'ocean'].map(c => `<span class="key"><i class="dot" style="background:${CLASSES[c].color}"></i>${CLASSES[c].label}</span>`).join('');
  else if (k === 'source') el.innerHTML = '<span class="key"><i class="dot solid"></i>Recorded</span><span class="key"><i class="dot open"></i>Estimated</span>';
}
function basisPillsHtml() {
  const opts = [
    ['all', 'All', 'All systems'],
    ['tagged', 'Recorded', 'All systems with recorded OSM capacity'],
    ['dc', 'Confirmed DC', 'Tagged explicitly as MWp / kWp / MWdc / MWc in OSM'],
    ...(BASIS_N.ac ? [['ac', 'Confirmed AC', 'Tagged explicitly as MWac / kWac in OSM']] : []),
    ['unspec', 'DC or AC (MW/kW)', 'Recorded in OSM as MW or kW; whether DC or AC is unspecified'],
    ['estimated', 'Estimated', 'Estimated from array area using the confirmed-DC power density model'],
  ];
  return opts.map(([v, l, tip]) =>
    `<button type="button" class="ctx-pill${F.capSrc === v ? ' on' : ''}" data-src="${v}" title="${esc(tip)}">${l}</button>`
  ).join('');
}
function renderCtxBar() {
  const el = $('#ctxBar'); if (!el) return;
  const k = F.colorBy;
  let html = '';
  if (k === 'capacity') {
    const presets = [['All', null, null], ['< 1 MW', null, 1], ['1–10 MW', 1, 10], ['10–50 MW', 10, 50], ['≥ 50 MW', 50, null]];
    html = `<span class="ctx-lbl">Capacity</span><div class="ctx-pills">` +
      presets.map(([l, lo, hi]) => {
        const on = F.capMin === lo && F.capMax === hi;
        return `<button type="button" class="ctx-pill${on ? ' on' : ''}" data-cap-lo="${lo ?? ''}" data-cap-hi="${hi ?? ''}">${l}</button>`;
      }).join('') +
      `</div><span class="ctx-range"><input type="number" id="ctxCapMin" min="0" step="any" placeholder="Min MW" value="${F.capMin ?? ''}">–<input type="number" id="ctxCapMax" min="0" step="any" placeholder="Max MW" value="${F.capMax ?? ''}"></span>` +
      `<span class="ctx-sep" aria-hidden="true"></span><span class="ctx-lbl">Basis</span><div class="ctx-pills">${basisPillsHtml()}</div>`;
  } else if (k === 'density') {
    const presets = [['All', null, null], ['< 0.8', null, 0.8], ['0.8–1.0', 0.8, 1.0], ['1.0–1.2', 1.0, 1.2], ['1.2–1.5', 1.2, 1.5], ['≥ 1.5 MW/ha', 1.5, null]];
    html = `<span class="ctx-lbl">Power density</span><div class="ctx-pills">` +
      presets.map(([l, lo, hi]) => {
        const on = F.denMin === lo && F.denMax === hi;
        return `<button type="button" class="ctx-pill${on ? ' on' : ''}" data-den-lo="${lo ?? ''}" data-den-hi="${hi ?? ''}">${l}</button>`;
      }).join('') +
      `</div><span class="ctx-range"><input type="number" id="ctxDenMin" min="0" step="0.1" placeholder="Min" value="${F.denMin ?? ''}">–<input type="number" id="ctxDenMax" min="0" step="0.1" placeholder="Max" value="${F.denMax ?? ''}"></span>` +
      `<span class="ctx-sep" aria-hidden="true"></span><span class="ctx-lbl">Basis</span><div class="ctx-pills">${basisPillsHtml()}</div>`;
  } else if (k === 'year') {
    const presets = [['All', null, null], ['≤ 2018', 2017, 2018], ['2019–21', 2019, 2021], ['2022–24', 2022, 2024], ['2025', 2025, 2025], ['2026', 2026, 2026]];
    const yrs = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026];
    html = `<span class="ctx-lbl">Build year</span><div class="ctx-pills">` +
      presets.map(([l, lo, hi]) => {
        const on = F.yrMin === lo && F.yrMax === hi;
        return `<button type="button" class="ctx-pill${on ? ' on' : ''}" data-yr-lo="${lo ?? ''}" data-yr-hi="${hi ?? ''}">${l}</button>`;
      }).join('') +
      `</div><span class="ctx-range"><select id="ctxYrMin" aria-label="From year"><option value="">From</option>${yrs.map(y => `<option value="${y}"${F.yrMin === y ? ' selected' : ''}>${y}</option>`).join('')}</select>–<select id="ctxYrMax" aria-label="To year"><option value="">To</option>${yrs.map(y => `<option value="${y}"${F.yrMax === y ? ' selected' : ''}>${y}</option>`).join('')}</select></span>`;
  } else if (k === 'duration') {
    const presets = [
      ['All', null], ['0 Q (≤3 mo)', { lbl: '0 Q (≤3 mo)', min: 0, max: 0 }], ['1 Q', { lbl: '1 Q', min: 1, max: 1 }],
      ['2 Q', { lbl: '2 Q', min: 2, max: 2 }], ['3 Q', { lbl: '3 Q', min: 3, max: 3 }],
      ['4–5 Q', { lbl: '4–5 Q', min: 4, max: 5 }], ['≥6 Q', { lbl: '≥6 Q', min: 6, max: 999 }],
      ['Multi-stage', { lbl: 'Multi-stage / expanded', ms: true }],
    ];
    html = `<span class="ctx-lbl">Build duration</span><div class="ctx-pills">` +
      presets.map(([l, b], i) => {
        const on = (!b && !F.durBucket) || (b && F.durBucket && ((b.ms && F.durBucket.ms) || (!b.ms && !F.durBucket.ms && b.min === F.durBucket.min && b.max === F.durBucket.max)));
        return `<button type="button" class="ctx-pill${on ? ' on' : ''}" data-dur-i="${i}">${l}</button>`;
      }).join('') + `</div>`;
  } else if (k === 'coverage') {
    const presets = [['All', null, null], ['< 10%', null, 10], ['10–30%', 10, 30], ['30–60%', 30, 60], ['≥ 60%', 60, null]];
    html = `<span class="ctx-lbl">Water coverage</span><div class="ctx-pills">` +
      presets.map(([l, lo, hi]) => {
        const on = F.covMin === lo && F.covMax === hi;
        return `<button type="button" class="ctx-pill${on ? ' on' : ''}" data-cov-lo="${lo ?? ''}" data-cov-hi="${hi ?? ''}">${l}</button>`;
      }).join('') + `</div>`;
  } else if (k === 'class') {
    const order = ['lake_or_reservoir', 'river', 'other_water', 'ocean', 'unmatched'];
    html = `<span class="ctx-lbl">Host water</span><div class="ctx-pills">` +
      order.filter(c => F.counts[c] || F.off.has(c)).map(c => {
        const on = !F.off.has(c);
        return `<button type="button" class="ctx-pill${on ? ' on' : ''}" data-cl="${c}">${CLASSES[c].label}</button>`;
      }).join('') + `</div>`;
  } else if (k === 'source') {
    html = `<span class="ctx-lbl">Capacity source</span><div class="ctx-pills">${basisPillsHtml()}</div>`;
  }
  const fmtRange = (lo, hi, u) => lo != null && hi != null ? `${lo}–${hi}${u}` : lo != null ? `≥ ${lo}${u}` : `< ${hi}${u}`;
  if (k !== 'capacity' && (F.capMin != null || F.capMax != null)) {
    html += `<span class="ctx-tag">Capacity: ${fmtRange(F.capMin, F.capMax, ' MW')} <button type="button" data-clear="cap" aria-label="Clear capacity filter">×</button></span>`;
  }
  if (k !== 'density' && (F.denMin != null || F.denMax != null)) {
    html += `<span class="ctx-tag">Density: ${fmtRange(F.denMin, F.denMax, ' MW/ha')} <button type="button" data-clear="den" aria-label="Clear power density filter">×</button></span>`;
  }
  if (k !== 'year' && (F.yrMin != null || F.yrMax != null)) {
    const yl = F.yrMin === F.yrMax && F.yrMin != null ? String(F.yrMin) : fmtRange(F.yrMin, F.yrMax, '');
    html += `<span class="ctx-tag">Year: ${yl} <button type="button" data-clear="yr" aria-label="Clear year filter">×</button></span>`;
  }
  if (k !== 'coverage' && (F.covMin != null || F.covMax != null)) {
    html += `<span class="ctx-tag">Coverage: ${fmtRange(F.covMin, F.covMax, '%')} <button type="button" data-clear="cov" aria-label="Clear coverage filter">×</button></span>`;
  }
  if (k !== 'source' && k !== 'density' && k !== 'capacity' && F.capSrc !== 'all') {
    html += `<span class="ctx-tag">Source: ${esc(SRC_TAG_LABEL[F.capSrc] || F.capSrc)} <button type="button" data-clear="src" aria-label="Clear source filter">×</button></span>`;
  }
  if (k !== 'class' && F.off.size) {
    html += `<span class="ctx-tag">Host water: ${F.off.size} hidden <button type="button" data-clear="cl" aria-label="Clear host water filter">×</button></span>`;
  }
  if (k !== 'duration' && F.durBucket) {
    html += `<span class="ctx-tag">Build duration: ${esc(F.durBucket.lbl)} <button type="button" data-clear="dur" aria-label="Clear duration filter">×</button></span>`;
  }
  el.innerHTML = html;
}

$('#ctxBar')?.addEventListener('click', e => {
  const clr = e.target.closest('button[data-clear]');
  if (clr) {
    const w = clr.dataset.clear;
    if (w === 'cap') { F.capMin = F.capMax = null; }
    else if (w === 'den') { F.denMin = F.denMax = null; }
    else if (w === 'yr') { F.yrMin = F.yrMax = null; }
    else if (w === 'cov') { F.covMin = F.covMax = null; }
    else if (w === 'src') { F.capSrc = 'all'; }
    else if (w === 'cl') { F.off.clear(); }
    else if (w === 'dur') { F.durBucket = null; }
    applyFilters(); return;
  }
  const b = e.target.closest('.ctx-pill'); if (!b) return;
  if ('capLo' in b.dataset) {
    F.capMin = b.dataset.capLo === '' ? null : +b.dataset.capLo;
    F.capMax = b.dataset.capHi === '' ? null : +b.dataset.capHi;
    applyFilters();
  } else if ('denLo' in b.dataset) {
    F.denMin = b.dataset.denLo === '' ? null : +b.dataset.denLo;
    F.denMax = b.dataset.denHi === '' ? null : +b.dataset.denHi;
    applyFilters();
  } else if ('yrLo' in b.dataset) {
    F.yrMin = b.dataset.yrLo === '' ? null : +b.dataset.yrLo;
    F.yrMax = b.dataset.yrHi === '' ? null : +b.dataset.yrHi;
    applyFilters();
  } else if ('durI' in b.dataset) {
    const presets = [
      null, { lbl: '0 Q (≤3 mo)', min: 0, max: 0 }, { lbl: '1 Q', min: 1, max: 1 },
      { lbl: '2 Q', min: 2, max: 2 }, { lbl: '3 Q', min: 3, max: 3 },
      { lbl: '4–5 Q', min: 4, max: 5 }, { lbl: '≥6 Q', min: 6, max: 999 },
      { lbl: 'Multi-stage / expanded', ms: true },
    ];
    F.durBucket = presets[+b.dataset.durI];
    applyFilters();
  } else if ('covLo' in b.dataset) {
    F.covMin = b.dataset.covLo === '' ? null : +b.dataset.covLo;
    F.covMax = b.dataset.covHi === '' ? null : +b.dataset.covHi;
    applyFilters();
  } else if (b.dataset.cl) {
    F.off.has(b.dataset.cl) ? F.off.delete(b.dataset.cl) : F.off.add(b.dataset.cl);
    if (selected && F.off.has(selected.cl)) closeDetail();
    applyFilters();
  } else if (b.dataset.src) {
    F.capSrc = b.dataset.src;
    if (selected && !matchesCapSrc(selected, F.capSrc)) closeDetail();
    applyFilters();
  }
});
$('#ctxBar')?.addEventListener('change', e => {
  if (e.target.id === 'ctxYrMin') { F.yrMin = e.target.value ? +e.target.value : null; applyFilters(); }
  else if (e.target.id === 'ctxYrMax') { F.yrMax = e.target.value ? +e.target.value : null; applyFilters(); }
  else if (e.target.id === 'ctxCapMin') { F.capMin = e.target.value === '' ? null : +e.target.value; applyFilters(); }
  else if (e.target.id === 'ctxCapMax') { F.capMax = e.target.value === '' ? null : +e.target.value; applyFilters(); }
  else if (e.target.id === 'ctxDenMin') { F.denMin = e.target.value === '' ? null : +e.target.value; applyFilters(); }
  else if (e.target.id === 'ctxDenMax') { F.denMax = e.target.value === '' ? null : +e.target.value; applyFilters(); }
});

$('#colorBy').addEventListener('change', e => { F.colorBy = e.target.value; renderLegend(); renderCtxBar(); renderList(); map.invalidate(); });
$('#sortBy').addEventListener('change', e => { F.sortBy = e.target.value; renderList(); });
$('#flipList')?.addEventListener('click', e => {
  F.sortAsc = !F.sortAsc;
  e.currentTarget.textContent = F.sortAsc ? '↑' : '↓';
  e.currentTarget.classList.toggle('flipped', F.sortAsc);
  renderList();
});
$('#resetBtn').addEventListener('click', () => { clearFilters(); closeDetail(); applyFilters(); homeView(); });
$('#filtersToggle')?.addEventListener('click', e => {
  const dr = $('#moreFilters');
  dr.hidden = !dr.hidden;
  e.currentTarget.setAttribute('aria-expanded', String(!dr.hidden));
});
$('#filterToggle')?.addEventListener('click', e => {
  const bar = $('#ctxBar');
  if (!bar) return;
  bar.hidden = !bar.hidden;
  const open = !bar.hidden;
  e.currentTarget.classList.toggle('on', open);
  e.currentTarget.setAttribute('aria-expanded', String(open));
  setTimeout(() => map.resize(), 40);
});
$('#panelToggle')?.addEventListener('click', e => {
  const o = $('#panel').classList.toggle('open');
  e.currentTarget.setAttribute('aria-expanded', String(o));
  setTimeout(() => map.resize(), 40);
});

/* ---------- detail ---------- */
const detail = $('#detail');
function kv(k, v) { return v == null || v === '' ? '' : `<div class="kv"><span>${k}</span><b>${v}</b></div>`; }
function select(s, o = {}) {
  if (!s) return;
  if (!vis[s.i]) { clearFilters(); applyFilters(); }
  selected = s; ensureWater(s);
  if (window.innerWidth <= 900) { $('#panel').classList.remove('open'); $('#panelToggle').setAttribute('aria-expanded', 'false'); }
  const matched = s.cov != null && s.cl !== 'ocean';
  const multi = (s.n || 1) > 1, dens = density(s), est = s.src === 'estimated';
  const capLbl = est ? 'Estimated' : s.capBasis === 'dc' ? 'Capacity (DC)' : s.capBasis === 'ac' ? 'Capacity (AC)' : s.capBasis === 'unspec' ? 'Capacity (DC or AC)' : 'Capacity';
  const capTip = est ? 'Estimated DC capacity from array area and power-density model' : s.capBasis === 'dc' ? 'Tagged DC peak capacity' : s.capBasis === 'ac' ? 'Tagged AC capacity' : s.capBasis === 'unspec' ? 'Tagged capacity; whether DC or AC is not specified in OSM' : '';
  const lat = s.lat.toFixed(5), lon = s.lon.toFixed(5);
  const site = s.web ? `<a href="${esc(s.web)}" target="_blank" rel="noopener">${esc(s.web.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '').slice(0, 38))}</a>` : '';
  const covMetric = s.cl === 'ocean' ? 'Offshore' : matched ? fmtPct(s.cov) : '—';
  const covLabel = s.cl === 'ocean' ? 'Sea site' : 'Water coverage';
  const subParts = [s.cn, (CLASSES[s.cl] || CLASSES.unmatched).label, s.bh ? 'Built ' + fmtHalf(s.bh) : null].filter(Boolean);

  detail.innerHTML = `
    <button class="x" type="button" aria-label="Close details">✕</button>
    <h3>${esc(title(s))}</h3>
    <div class="detail-sub">${esc(subParts.join(' · '))}</div>

    <div class="detail-metrics">
      <div class="dm"${capTip ? ` title="${capTip}"` : ''}><b>${capText(s)}</b><span>${capLbl}</span></div>
      <div class="dm"><b>${fmtArea(s.a)}</b><span>Array area</span></div>
      <div class="dm"><b>${covMetric}</b><span>${covLabel}</span></div>
    </div>

    <div class="detail-ts" id="detailTs" hidden></div>

    ${s.cl !== 'unmatched' && s.wn ? kv('Water body', esc(s.wn)) : ''}
    ${s.wa != null ? kv('Water area', fmtArea(s.wa)) : ''}
    ${s.sh != null ? kv('Distance to shore', (s.sh < 1000 ? `${nf0.format(s.sh)} m` : `≈ ${nf2.format(s.sh / 1000)} km`) + (s.sl ? ` (${esc(s.sl)})` : '')) : ''}
    ${multi ? kv('Combined on water', `${s.n} systems · ${fmtArea(s.tot)}`) : ''}
    ${dens != null ? kv('Power density', `${nf2.format(dens)} ${denUnit(s)}`) : ''}
    ${s.bs && s.bh && s.bs !== s.bh ? kv(s.ms ? 'Multi-stage / expanded' : 'Construction', `${fmtHalf(s.bs)} → ${fmtHalf(s.bh)}`) : ''}
    ${s.evNote ? kv('Verified event', `<span class="warn">${esc(s.evNote)}</span>`) : s.dip ? kv('Satellite note', `<span class="warn">Mid-timeline drop (${Math.round(s.dd || 0)}%)</span>`) : ''}
    ${s.rel ? kv('Relocation', `<span class="warn">${esc(s.relNote || 'Relocated ' + fmtHalf(s.rel))}</span>`) : ''}
    ${kv('Operator', esc(s.op))}
    ${site ? kv('Website', site) : ''}
    ${kv('Coordinates', `<span class="coords-val"><span class="coords-code">${lat}, ${lon}</span><button class="copy-mini" type="button" id="copyCoords" title="Copy coordinates">Copy</button></span>`)}

    <details class="detail-more">
      <summary>Technical &amp; source metadata</summary>
      <div class="detail-more-body">
        ${s.fp ? kv('Footprint', esc(footprintOf(s))) : ''}
        ${s.ct ? kv('OSM capacity tag', `<span class="tagtext">${esc(s.ct)}</span>`) : ''}
        ${est ? kv('Estimate model', `${fmtArea(s.a)} × ${nf2.format(dens)} ${denUnit(s)}`) : ''}
        ${kv('OSM start date', esc(s.sd))}
        ${kv('OSM object', `<a href="${esc(s.osm)}" target="_blank" rel="noopener">${esc(osmRef(s))}</a>`)}
      </div>
    </details>

    <div class="d-actions">
      <a class="btn btn-small btn-ghost" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query=${lat},${lon}">Google Maps</a>
      <a class="btn btn-small btn-ghost" target="_blank" rel="noopener" href="${esc(s.osm)}">OpenStreetMap</a>
      <button class="btn btn-small btn-ghost" type="button" id="copyLink">Copy link</button>
    </div>`;
  detail.hidden = false; detail.scrollTop = 0;
  $('.x', detail).addEventListener('click', closeDetail);
  $('#copyCoords', detail)?.addEventListener('click', e => {
    const btn = e.currentTarget;
    navigator.clipboard?.writeText(`${lat}, ${lon}`);
    btn.textContent = 'Copied'; setTimeout(() => btn.textContent = 'Copy', 1500);
  });
  $('#copyLink', detail).addEventListener('click', e => {
    navigator.clipboard?.writeText(location.href.split('#')[0] + '#s=' + encodeURIComponent(s.id));
    e.target.textContent = 'Copied'; setTimeout(() => e.target.textContent = 'Copy link', 1500);
  });
  ensureTimeSeries(ts => {
    if (selected !== s) return;
    const rec = ts && ts.byId && ts.byId[s.id];
    const box = $('#detailTs', detail);
    if (!rec || !box) return;
    const periods = ts.periods, K = periods.length, W = 300, H = 74, bw = Math.max(2, (W - 6) / K * 0.72), step = (W - 6) / K;
    const fp = Math.max(s.a * 1e4, Math.max(...rec.f, 1));
    let svg = `<line x1="3" x2="${W - 3}" y1="64" y2="64" stroke="#cbd5e1"/>`;
    rec.f.forEach((v, j) => {
      const h = Math.min(1, v / fp) * 54;
      if (h > 0.5) svg += `<rect x="${(3 + j * step).toFixed(1)}" y="${(64 - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" fill="#0f766e" opacity=".85"><title>${fmtHalf(periods[j])}: ${nf2.format(v / 1e4)} ha</title></rect>`;
    });
    if (rec.u) {
      const pts = rec.s1.map((v, j) => `${(3 + (j + 0.5) * step).toFixed(1)},${(64 - Math.min(1, v / fp) * 54).toFixed(1)}`).join(' ');
      svg += `<polyline points="${pts}" fill="none" stroke="#1d6fa5" stroke-width="1.35" opacity=".9"/>`;
    }
    svg += `<text x="3" y="73" style="font:500 9px 'JetBrains Mono',monospace;fill:#64748b">${periods[0].slice(0, 4)}</text><text x="${W - 3}" y="73" text-anchor="end" style="font:500 9px 'JetBrains Mono',monospace;fill:#64748b">${periods[K - 1].slice(0, 4)}</text>`;
    box.innerHTML = `<div class="detail-ts-head"><b>Satellite detection history</b><button type="button" class="link-btn" id="detailToTs">Inspect →</button></div><svg viewBox="0 0 ${W} ${H}" aria-label="Quarterly satellite time series">${svg}</svg><div class="detail-ts-sat" id="detailSatNote" hidden></div>`;
    box.hidden = false;
    box.dataset.p0 = periods[0].slice(0, 4);
    box.dataset.p1 = String(parseInt(periods[K - 1].slice(0, 4), 10) + 1);
    $('#detailToTs', box).addEventListener('click', () => openTimelineSystem(s.id));
    syncDetailSatDot(s);
  });
  history.replaceState(null, '', '#s=' + encodeURIComponent(s.id));
  $$('#list button.sel').forEach(b => b.classList.remove('sel'));
  const selBtn = $(`#list button[data-id="${CSS.escape(s.id)}"]`);
  if (selBtn) selBtn.classList.add('sel');
  if (o.fly !== false) {
    const grp = selGroup(s).filter(g => vis[g.i]);
    fitRows(grp.length > 1 && grp.length < 12 ? grp : [s]);
  }
  map.invalidate();
}
function syncDetailSatDot(s) {
  const box = $('#detailTs', detail);
  if (!box) return;
  const svgElNode = box.querySelector('svg');
  const note = $('#detailSatNote', box);
  svgElNode?.querySelector('.sat-dot-g')?.remove();
  if (note) note.hidden = true;
  if (curBase !== 'sat' || !svgElNode) return;
  fetchEsriDate(s.lon, s.lat, 15).then(info => {
    if (!info || selected !== s || curBase !== 'sat') return;
    updateMapEsriDate(s.lon, s.lat, 15);
    const p0 = parseInt(box.dataset.p0, 10), p1 = parseInt(box.dataset.p1, 10);
    if (!p0 || !p1) return;
    const frac = (info.fracYr - p0) / (p1 - p0);
    if (frac >= 0 && frac <= 1) {
      const ex = 3 + frac * (300 - 6);
      const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      g.setAttribute('class', 'sat-dot-g');
      g.innerHTML = `<circle cx="${ex.toFixed(1)}" cy="64" r="3.4" fill="#b45309" stroke="#ffffff" stroke-width="1.2"><title>Satellite basemap photo: ${esc(info.label)}</title></circle>`;
      svgElNode.appendChild(g);
    }
    if (note) {
      note.innerHTML = `<i></i>Satellite basemap photo: ${esc(info.label)}`;
      note.hidden = false;
    }
  });
}
function closeDetail() {
  selected = null; detail.hidden = true;
  if (location.hash.startsWith('#s=')) history.replaceState(null, '', '#explore');
  $$('#list button.sel').forEach(b => b.classList.remove('sel')); map.invalidate();
}

$('#zin').addEventListener('click', () => map.zoomAnimated(1));
$('#zout').addEventListener('click', () => map.zoomAnimated(-1));
$('#zhome').addEventListener('click', () => { closeDetail(); homeView(); });

/* =====================================================================
   INSIGHTS
   ===================================================================== */
const TOP = 10;
function goCountry(c) {
  clearFilters(); F.country = c; closeDetail(); applyFilters({ fit: true });
  $('#explore').scrollIntoView({ behavior: REDUCED ? 'auto' : 'smooth' });
}
function openSystem(id) {
  $('#explore').scrollIntoView({ behavior: REDUCED ? 'auto' : 'smooth' });
  setTimeout(() => select(byId.get(id), { fly: true }), REDUCED ? 0 : 400);
}
function barChart(el, items, o = {}) {
  const max = Math.max(...items.map(i => i.v), 1);
  el.className = 'bars' + (o.scroll ? ' bars-scroll' : '') + (o.cls ? ' ' + o.cls : '');
  const w = v => (v / max * 100).toFixed(1);
  el.innerHTML = items.map(i => {
    const bar = i.v2 != null ? `<span class="t"><i data-w="${w(i.v - i.v2)}"></i><i class="est" data-w="${w(i.v2)}"></i></span>` : `<span class="t"><i data-w="${w(i.v)}"></i></span>`;
    return `<button type="button" class="bar" data-c="${esc(i.c)}" title="${esc(i.tip || '')}"><span class="l">${esc(i.c)}</span>${bar}<span class="v">${i.txt}</span></button>`;
  }).join('');
  el.onclick = e => { if (o.link === false) return; const b = e.target.closest('.bar'); if (b) goCountry(b.dataset.c); };
  requestAnimationFrame(() => requestAnimationFrame(() => $$('i[data-w]', el).forEach(i => i.style.width = i.dataset.w + '%')));
}
function svgEl(W, H, inner, label) { return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}" class="chart">${inner}</svg>`; }

(function insights() {
  const dc = S.some(s => s.dc != null), capTxt = dc ? fmtCapDc : fmtCap;
  const dcTotalMW = (dc && META.dcAc && Number.isFinite(META.dcAc.dcEquivalentMW)) ? META.dcAc.dcEquivalentMW : TOTAL_MW;
  const cnt = new Map(), tag = new Map(), est = new Map(), tagn = new Map(), estn = new Map();
  S.forEach(s => {
    cnt.set(s.cn, (cnt.get(s.cn) || 0) + 1);
    if (s.cap != null) { tag.set(s.cn, (tag.get(s.cn) || 0) + (dc ? (s.dc ?? s.cap) : s.cap)); tagn.set(s.cn, (tagn.get(s.cn) || 0) + 1); }
    if (s.est != null) { est.set(s.cn, (est.get(s.cn) || 0) + (dc ? (s.dc ?? s.est) : s.est)); estn.set(s.cn, (estn.get(s.cn) || 0) + 1); }
  });

  /* Systems by country (all countries, scrollable + flippable) */
  let sysAsc = false;
  const sysRows = [...cnt].sort((a, b) => b[1] - a[1]).map(([c, v]) => ({ c, v, txt: nf0.format(v) }));
  setTxt('#sysCountryNote', `All ${nf0.format(sysRows.length)} countries by number of mapped systems.`);
  function drawSystems() {
    const list = sysAsc ? [...sysRows].reverse() : sysRows;
    barChart($('#chartSystems'), list, { scroll: true });
  }
  drawSystems();
  $('#flipSystems')?.addEventListener('click', e => {
    sysAsc = !sysAsc;
    e.currentTarget.textContent = sysAsc ? '↑' : '↓';
    e.currentTarget.classList.toggle('flipped', sysAsc);
    drawSystems();
  });

  /* Capacity by country / region (unified card with sideways slide toggle) */
  let capScope = 'country', capMode = 'total', capAsc = false;
  const byCountry = [...new Set([...tag.keys(), ...est.keys()])].map(c => ({ c, tag: tag.get(c) || 0, est: est.get(c) || 0, tagN: tagn.get(c) || 0, estN: estn.get(c) || 0 }))
    .sort((a, b) => (b.tag + b.est) - (a.tag + a.est));
  const byRegion = (META.byRegion || []).map(r => ({ c: r.r, tag: dc ? (r.dcTagMW ?? r.tagMW) : r.tagMW, est: dc ? (r.dcEstMW ?? r.estMW) : r.estMW, tagN: r.tagN, estN: r.estN }))
    .sort((a, b) => (b.tag + b.est) - (a.tag + a.est));
  const CAP_VIEWS = {
    total: r => ({ c: r.c, v: r.tag + r.est, v2: r.est, txt: capTxt(r.tag + r.est), tip: `${capTxt(r.tag)} recorded + ≈ ${capTxt(r.est)} estimated` }),
    tagged: r => ({ c: r.c, v: r.tag, txt: capTxt(r.tag), tip: `${r.tagN} systems with recorded capacity` }),
    estimated: r => ({ c: r.c, v: r.est, txt: '≈ ' + capTxt(r.est), tip: `${r.estN} area-estimated systems` }),
  };
  const CAP_NOTES = {
    total: `Recorded (dark) + estimated (light)${dc ? ', DC-equivalent' : ''} · Total: ${capTxt(dcTotalMW)}.`,
    tagged: `Recorded nameplate capacity${dc ? ', DC-adjusted' : ''} (${nf0.format(META.capN)} systems).`,
    estimated: `Area-estimated capacity${dc ? ', DC-equivalent' : ''} (${nf0.format(META.estN)} systems).`,
  };
  function drawCap(slideDir) {
    const src = capScope === 'region' ? byRegion : byCountry;
    let list = src.map(CAP_VIEWS[capMode]);
    if (capMode !== 'total') list = list.filter(x => x.v > 0).sort((a, b) => b.v - a.v);
    if (capAsc) list = [...list].reverse();
    const el = $('#chartCap');
    barChart(el, list, { scroll: capScope === 'country', link: capScope === 'country', cls: 'blue' + (capMode === 'total' ? ' stack' : capMode === 'estimated' ? ' est-only' : '') });
    if (slideDir && !REDUCED) {
      el.classList.remove('slide-left', 'slide-right');
      void el.offsetWidth;
      el.classList.add(slideDir === 'left' ? 'slide-left' : 'slide-right');
    }
    $('#capNote').textContent = CAP_NOTES[capMode];
  }
  drawCap();
  $('#capScopeSeg')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b || b.dataset.v === capScope) return;
    const prev = capScope;
    capScope = b.dataset.v;
    $$('#capScopeSeg button').forEach(x => x.classList.toggle('on', x === b));
    $('#capScopeSeg').classList.toggle('is-region', capScope === 'region');
    drawCap(capScope === 'region' && prev === 'country' ? 'left' : 'right');
  });
  $('#capSeg').addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    $$('#capSeg button').forEach(x => x.classList.toggle('on', x === b));
    capMode = b.dataset.v; drawCap();
  });
  $('#flipCap')?.addEventListener('click', e => {
    capAsc = !capAsc;
    e.currentTarget.textContent = capAsc ? '↑' : '↓';
    e.currentTarget.classList.toggle('flipped', capAsc);
    drawCap();
  });

  /* ---------- Host water bodies & country coverage explorer ---------- */
  let waterCountry = '', histMode = 'cov', covMinMode = '15', covAsc = false;
  const quantile = (sorted, q) => {
    if (!sorted.length) return null;
    const i = q * (sorted.length - 1), lo = Math.floor(i), hi = Math.min(lo + 1, sorted.length - 1);
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (i - lo);
  };
  const fmtDistM = m => m == null ? '—' : m >= 1000 ? nf2.format(m / 1000) + ' km' : nf0.format(m) + ' m';

  function summarizeWaterRows(list, label) {
    const classes = { lake_or_reservoir: 0, river: 0, other_water: 0, ocean: 0, unmatched: 0 };
    const covMap = new Map(), waMap = new Map(), oceanShores = [];
    let areaHa = 0, capMW = 0, oceanNear = 0, oceanCoastal = 0, oceanOffshore = 0;
    list.forEach(s => {
      areaHa += s.a || 0;
      capMW += (dc ? dcCapOf(s) : capOf(s)) || 0;
      const cl = s.cl || 'unmatched';
      classes[cl] = (classes[cl] || 0) + 1;
      if (cl === 'lake_or_reservoir' && s.wu) {
        if (validCoverage(s)) covMap.set(s.wu, s.cov);
        if (s.wa > 0) waMap.set(s.wu, s.wa);
      }
      if (cl === 'ocean' && Number.isFinite(s.sh)) {
        oceanShores.push(s.sh);
        if (s.sh < 1000) oceanNear += 1;
        else if (s.sh < 10000) oceanCoastal += 1;
        else oceanOffshore += 1;
      }
    });
    const distinctCov = [...covMap.values()].sort((x, y) => x - y);
    const distinctWa = [...waMap.values()].sort((x, y) => x - y);
    oceanShores.sort((x, y) => x - y);
    const n = distinctCov.length, ns = oceanShores.length;
    return {
      c: label, systems: list.length, areaHa, capMW, classes, distinctCov, n,
      mn: mean(distinctCov), md: median(distinctCov),
      min: n ? distinctCov[0] : null, max: n ? distinctCov[n - 1] : null,
      q25: quantile(distinctCov, 0.25), q75: quantile(distinctCov, 0.75),
      distinctWa, medWa: median(distinctWa), totWa: distinctWa.reduce((x, y) => x + y, 0),
      oceanShores, medShore: median(oceanShores), meanShore: mean(oceanShores),
      minShore: ns ? oceanShores[0] : null, maxShore: ns ? oceanShores[ns - 1] : null,
      oceanNear, oceanCoastal, oceanOffshore,
    };
  }

  const byCountryGroups = new Map();
  S.forEach(s => { if (s.cn) { if (!byCountryGroups.has(s.cn)) byCountryGroups.set(s.cn, []); byCountryGroups.get(s.cn).push(s); } });
  const countryWaterMap = new Map();
  byCountryGroups.forEach((list, c) => countryWaterMap.set(c, summarizeWaterRows(list, c)));
  const allWaterRows = [...countryWaterMap.values()];
  const globalWaterStats = summarizeWaterRows(S, 'Global');
  const globalMeanCov = globalWaterStats.mn;

  function waterTypeOf(s) {
    const cl = s.cl || '', wk = (s.wk || '').toLowerCase();
    if (cl === 'ocean' || wk === 'ocean') return 'Marine / sea';
    if (cl === 'river' || /\b(river|canal|drain|stream)\b/.test(wk)) return 'River / canal';
    if (/\b(fishpond|aquaculture|wastewater|sewage|lagoon|wetland)\b/.test(wk)) return 'Other tagged';
    if (/\b(reservoir|water_storage)\b/.test(wk)) return 'Reservoir';
    if (/\b(pond|basin)\b/.test(wk)) return 'Pond / basin';
    if (/\blake\b/.test(wk)) return 'Lake';
    return 'Unspecified freshwater';
  }
  const TYPE_SPEC = [
    ['Reservoir', '#1d6fa5'],
    ['Pond / basin', '#0f766e'],
    ['Lake', '#0284c7'],
    ['Marine / sea', '#0369a1'],
    ['River / canal', '#6366f1'],
    ['Other tagged', '#d97706'],
    ['Unspecified freshwater', '#cbd5e1'],
  ];

  function drawWaterDonut(cn = '') {
    const pool = cn ? S.filter(s => s.cn === cn) : S;
    const counts = new Map(TYPE_SPEC.map(([k]) => [k, 0]));
    pool.forEach(s => { const k = waterTypeOf(s); counts.set(k, (counts.get(k) || 0) + 1); });
    const rows = TYPE_SPEC.filter(([k]) => counts.get(k) > 0);
    const tot = pool.length || 1, R = 70, C = 2 * Math.PI * R; let off = 0;
    const segs = rows.map(([k, col]) => {
      const v = counts.get(k), len = v / tot * C, l2 = rows.length === 1 ? C : Math.max(len - 2, .5);
      const seg = `<circle r="${R}" cx="100" cy="100" fill="none" stroke="${col}" stroke-width="24" stroke-dasharray="${l2} ${Math.max(0, C - l2)}" stroke-dashoffset="${-off}" transform="rotate(-90 100 100)"><title>${k}: ${nf0.format(v)} (${(v / tot * 100).toFixed(1)}%)</title></circle>`;
      off += len;
      return seg;
    });
    const tagged = pool.length - (counts.get('Unspecified freshwater') || 0);
    $('#donut').innerHTML = `<svg viewBox="0 0 200 200" role="img" aria-label="Host water bodies by type">${segs.join('')}
        <text x="100" y="98" text-anchor="middle" style="font:600 28px Fraunces,serif;fill:var(--text)">${Math.round(tagged / tot * 100)}%</text>
        <text x="100" y="118" text-anchor="middle" style="font:500 9.5px 'JetBrains Mono',monospace;fill:var(--dim);letter-spacing:.08em">TYPE TAGGED</text></svg>
      <div class="donut-legend">${rows.map(([k, col]) => `<div><i style="background:${col}"></i>${k}<em>${nf0.format(counts.get(k))} · ${(counts.get(k) / tot * 100).toFixed(1)}%</em></div>`).join('')}</div>`;
    setTxt('#donutNote', cn ? `${cn}: ${nf0.format(pool.length)} ${pool.length === 1 ? 'system' : 'systems'} by water type.` : 'Systems by OpenStreetMap / Overture water type.');
  }

  /* distribution histogram: Coverage vs Water size */
  function drawWaterHist(mode = 'cov', cn = '') {
    const W = 640, H = 264, L = 38, Rr = 12, T = 34, B = 34;
    const pool = cn ? S.filter(s => s.cn === cn) : S;
    const cw = cn ? countryWaterMap.get(cn) : null;
    const yStepFor = mx => mx <= 5 ? 1 : mx <= 12 ? 2 : mx <= 25 ? 5 : mx <= 50 ? 10 : mx <= 100 ? 25 : mx <= 250 ? 50 : 100;

    if (mode === 'size') {
      const distinctWa = new Map();
      pool.forEach(s => { if (s.cl === 'lake_or_reservoir' && s.wu && s.wa > 0) distinctWa.set(s.wu, s.wa); });
      const areas = [...distinctWa.values()], md = median(areas);
      if (!areas.length) {
        const extra = cw && cw.classes.ocean ? `${cw.classes.ocean} coastal/ocean ${cw.classes.ocean === 1 ? 'site' : 'sites'} (median ${fmtDistM(cw.medShore)} offshore).` : 'Only river, canal, or open-sea systems in this country.';
        $('#hist').innerHTML = `<div class="water-empty"><b>No inland lake or reservoir area data for ${esc(cn || 'this scope')}</b><span>${esc(extra)}</span></div>`;
        setTxt('#histNote', `${cn}: 0 inland lakes or reservoirs.`);
        return;
      }
      const edges = [
        { lbl: '<1', min: 0, max: 1 },
        { lbl: '1–2', min: 1, max: 2 },
        { lbl: '2–5', min: 2, max: 5 },
        { lbl: '5–10', min: 5, max: 10 },
        { lbl: '10–25', min: 10, max: 25 },
        { lbl: '25–100', min: 25, max: 100 },
        { lbl: '100–500', min: 100, max: 500 },
        { lbl: '>500', min: 500, max: Infinity },
      ];
      const bins = edges.map(e => areas.filter(a => a >= e.min && a < e.max).length);
      const bw = (W - L - Rr) / bins.length, mx = Math.max(...bins);
      const step = yStepFor(mx), yMax = Math.ceil(mx / step) * step || step;
      const Y = v => T + (1 - v / yMax) * (H - T - B);
      let svg = `<text x="2" y="${T - 14}" text-anchor="start" style="fill:#64748b;font-size:9.5px">Water bodies</text>`;
      for (let v = 0; v <= yMax; v += step) svg += `<line x1="${L}" x2="${W - Rr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
      bins.forEach((v, i) => {
        svg += `<rect x="${L + i * bw + 5}" y="${Y(v)}" width="${bw - 10}" height="${H - B - Y(v)}" rx="4" fill="url(#hg)"><title>${edges[i].lbl} ha: ${nf0.format(v)} water ${v === 1 ? 'body' : 'bodies'} (${(v / areas.length * 100).toFixed(1)}%)</title></rect>`;
        svg += `<text x="${L + i * bw + bw / 2}" y="${H - B + 16}" text-anchor="middle">${edges[i].lbl}</text>`;
      });
      if (md != null) {
        const bi = edges.findIndex(e => md >= e.min && md < e.max);
        if (bi >= 0) {
          const e = edges[bi], frac = e.max < Infinity ? (md - e.min) / (e.max - e.min) : 0.5;
          const mxPos = L + (bi + clamp(frac, 0.1, 0.9)) * bw;
          const anchorEnd = bi >= edges.length - 2;
          svg += `<line x1="${mxPos.toFixed(1)}" x2="${mxPos.toFixed(1)}" y1="${T - 8}" y2="${H - B}" stroke="#c2410c" stroke-width="1.8" stroke-dasharray="4 4"/>`
            + `<text x="${(mxPos + (anchorEnd ? -6 : 6)).toFixed(1)}" y="${T - 12}" text-anchor="${anchorEnd ? 'end' : 'start'}" style="fill:#c2410c">${areas.length === 1 ? 'area' : 'median'} ${fmtArea(md)}</text>`;
        }
      }
      svg += `<text x="${(L + W - Rr) / 2}" y="${H - 2}" text-anchor="middle">Host water body area (ha)</text>`;
      $('#hist').innerHTML = svgEl(W, H, `<defs><linearGradient id="hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b82f6"/><stop offset="1" stop-color="#1d6fa5"/></linearGradient></defs>${svg}`, 'Histogram of host water body size');
      $('#histNote').textContent = `${cn ? cn + ': s' : 'S'}urface area of ${nf0.format(areas.length)} host ${areas.length === 1 ? 'lake or reservoir' : 'lakes & reservoirs'} (median ${fmtArea(md)}).`;
      return;
    }

    const cov = distinctCoverage(pool), mn = mean(cov), md = median(cov);
    if (!cov.length) {
      const extra = cw && cw.classes.ocean ? `${cw.classes.ocean} coastal/ocean ${cw.classes.ocean === 1 ? 'site' : 'sites'} (median ${fmtDistM(cw.medShore)} offshore — open sea has no coverage ratio).` : 'Only river, canal, or open-sea systems in this country.';
      $('#hist').innerHTML = `<div class="water-empty"><b>No lake or reservoir coverage data for ${esc(cn || 'this scope')}</b><span>${esc(extra)}</span></div>`;
      setTxt('#histNote', `${cn}: 0 lakes or reservoirs with a surface coverage ratio.`);
      return;
    }
    const bins = new Array(10).fill(0); cov.forEach(v => bins[clamp(Math.floor(v / 10), 0, 9)]++);
    const bw = (W - L - Rr) / 10, mx = Math.max(...bins);
    const step = yStepFor(mx), yMax = Math.ceil(mx / step) * step || step;
    const X = v => L + v / 100 * (W - L - Rr), Y = v => T + (1 - v / yMax) * (H - T - B);
    let svg = '';
    svg += `<text x="2" y="${T - 14}" text-anchor="start" style="fill:#64748b;font-size:9.5px">Water bodies</text>`;
    for (let v = 0; v <= yMax; v += step) svg += `<line x1="${L}" x2="${W - Rr}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
    bins.forEach((v, i) => {
      svg += `<rect x="${L + i * bw + 4}" y="${Y(v)}" width="${bw - 8}" height="${H - B - Y(v)}" rx="4" fill="url(#hg)"><title>${i * 10}–${i * 10 + 10}%: ${v} water ${v === 1 ? 'body' : 'bodies'}</title></rect>`;
      svg += `<text x="${L + i * bw + bw / 2}" y="${H - B + 16}" text-anchor="middle">${i * 10}–${i * 10 + 10}</text>`;
    });
    const lab = (v, name, col, dy) => `<line x1="${X(v)}" x2="${X(v)}" y1="${T - 8}" y2="${H - B}" stroke="${col}" stroke-width="1.8" stroke-dasharray="4 4"/><text x="${X(v) + (v > 70 ? -6 : 6)}" y="${T - 14 + dy}" text-anchor="${v > 70 ? 'end' : 'start'}" style="fill:${col}">${name} ${fmtPct(v)}</text>`;
    if (cov.length === 1) svg += lab(cov[0], 'coverage', '#1d6fa5', 6);
    else if (mn != null) svg += lab(md, 'median', '#c2410c', 0) + lab(mn, 'mean', '#1d6fa5', 14);
    svg += `<text x="${(L + W - Rr) / 2}" y="${H - 2}" text-anchor="middle">Coverage of water surface (%)</text>`;
    $('#hist').innerHTML = svgEl(W, H, `<defs><linearGradient id="hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b82f6"/><stop offset="1" stop-color="#1d6fa5"/></linearGradient></defs>${svg}`, 'Histogram of water-surface coverage');
    $('#histNote').textContent = `${cn ? cn + ': s' : 'S'}hare of water surface covered across ${nf0.format(cov.length)} ${cov.length === 1 ? 'lake or reservoir' : 'lakes & reservoirs'} (mean ${fmtPct(mn)}, median ${fmtPct(md)}).`;
  }

  function renderWaterCountryStats(cn) {
    const box = $('#waterCountryStats');
    if (!box) return;
    const isCountry = !!(cn && countryWaterMap.has(cn));
    const r = isCountry ? countryWaterMap.get(cn) : globalWaterStats;
    box.hidden = false;
    const hasLakes = r.n > 0;
    const diff = isCountry && hasLakes && globalMeanCov != null ? r.mn - globalMeanCov : null;
    const cmpTxt = !isCountry
      ? `across ${nf0.format(allWaterRows.length)} countries`
      : diff == null ? 'no inland lakes/reservoirs'
      : Math.abs(diff) < 0.05 ? `≈ global mean (${fmtPct(globalMeanCov)})`
      : `${diff > 0 ? '+' : '−'}${nf1.format(Math.abs(diff))} pp vs. global (${fmtPct(globalMeanCov)})`;
    const iqrTxt = !hasLakes ? '—'
      : r.n >= 4 && r.q25 != null && r.q75 != null ? `IQR ${fmtPct(r.q25)} – ${fmtPct(r.q75)}`
      : `${nf0.format(r.n)} distinct ${r.n === 1 ? 'lake/reservoir' : 'lakes/reservoirs'}`;
    const minMaxVal = hasLakes ? (r.n === 1 ? fmtPct(r.min) : `${fmtPct(r.min)} – ${fmtPct(r.max)}`) : '—';
    const minMaxSub = hasLakes ? `across ${nf0.format(r.n)} distinct ${r.n === 1 ? 'body' : 'bodies'}` : '0 distinct lakes/reservoirs';
    const oceanOnly = !hasLakes && r.classes.ocean > 0;
    const singleShore = r.oceanShores.length === 1;
    const kpi4Lbl = oceanOnly ? (singleShore ? 'Distance to shore' : 'Median shore distance') : 'Median water size';
    const kpi4Val = oceanOnly ? fmtDistM(r.medShore) : (r.medWa != null ? fmtArea(r.medWa) : '—');
    const kpi4Sub = oceanOnly
      ? (singleShore ? '1 ocean site' : `range ${fmtDistM(r.minShore)} – ${fmtDistM(r.maxShore)} · mean ${fmtDistM(r.meanShore)}`)
      : (r.totWa > 0 ? `total host water ${fmtArea(r.totWa)}` : `${nf0.format(r.systems)} ${r.systems === 1 ? 'system' : 'systems'}`);

    const pills = [
      ['lake_or_reservoir', 'Lakes/reservoirs', r.classes.lake_or_reservoir],
      ['river', 'Rivers/canals', r.classes.river],
      ['other_water', 'Other water', r.classes.other_water],
      ['ocean', 'Ocean/sea', r.classes.ocean],
      ['unmatched', 'Unmatched', r.classes.unmatched],
    ].filter(([, , v]) => v > 0).map(([k, lbl, v]) => {
      let extra = '', tip = '';
      if (k === 'ocean' && r.oceanShores.length) {
        const parts = [];
        if (r.oceanNear) parts.push(`${r.oceanNear} near`);
        if (r.oceanCoastal) parts.push(`${r.oceanCoastal} coastal`);
        if (r.oceanOffshore) parts.push(`${r.oceanOffshore} offshore`);
        if (r.oceanShores.length > 1) {
          extra = ` · ${parts.join(', ')} · med ${fmtDistM(r.medShore)} (range ${fmtDistM(r.minShore)} – ${fmtDistM(r.maxShore)})`;
          tip = ` title="${esc(`Shore distance: median ${fmtDistM(r.medShore)}, mean ${fmtDistM(r.meanShore)}, min ${fmtDistM(r.minShore)}, max ${fmtDistM(r.maxShore)}`)}"`;
        } else {
          extra = ` · ${parts.join(', ')} · ${fmtDistM(r.medShore)} from shore`;
        }
      }
      return `<span class="wcs-pill"${tip}><i style="background:${CLASSES[k].color}"></i>${lbl}: <b>${nf0.format(v)}</b>${esc(extra)}</span>`;
    }).join('');

    const subPrefix = isCountry ? '' : `${nf0.format(allWaterRows.length)} countries · `;
    const actionsHtml = isCountry
      ? `<button type="button" class="btn btn-small btn-ghost" id="wcsMapBtn">Show on map ↗</button>
         <button type="button" class="wcs-close" id="wcsCloseBtn" title="Back to global water statistics" aria-label="Back to global water statistics">×</button>`
      : '';

    box.innerHTML = `
      <div class="wcs-head">
        <div>
          <h3 class="wcs-title">${esc(r.c)} — water coverage statistics</h3>
          <p class="wcs-sub">${subPrefix}${nf0.format(r.systems)} ${r.systems === 1 ? 'system' : 'systems'} · ${fmtArea(r.areaHa)} FPV array · ${capTxt(r.capMW)}</p>
        </div>
        <div class="wcs-actions">${actionsHtml}</div>
      </div>
      <div class="wcs-kpis">
        <div class="wcs-kpi"><span>Mean coverage</span><b>${fmtPct(r.mn)}</b><small>${esc(cmpTxt)}</small></div>
        <div class="wcs-kpi"><span>Median coverage</span><b>${fmtPct(r.md)}</b><small>${esc(iqrTxt)}</small></div>
        <div class="wcs-kpi"><span>Min – Max coverage</span><b>${minMaxVal}</b><small>${esc(minMaxSub)}</small></div>
        <div class="wcs-kpi"><span>${kpi4Lbl}</span><b>${kpi4Val}</b><small>${esc(kpi4Sub)}</small></div>
      </div>
      <div class="wcs-pills">${pills}</div>
    `;
    if (isCountry) {
      $('#wcsMapBtn')?.addEventListener('click', () => goCountry(r.c));
      $('#wcsCloseBtn')?.addEventListener('click', () => setWaterCountry(''));
    }
  }

  /* coverage by country (≥15 / All toggle + highlight + flippable) */
  function drawCovCountry() {
    let list = covMinMode === '15'
      ? allWaterRows.filter(r => r.n >= 15 || r.c === waterCountry)
      : allWaterRows;

    const withCov = list.filter(r => r.n > 0).sort((a, b) => covAsc ? (a.mn - b.mn) : (b.mn - a.mn));
    const noCov = list.filter(r => r.n === 0).sort((a, b) => (b.systems - a.systems) || a.c.localeCompare(b.c));
    const ordered = [...withCov, ...noCov];

    const el = $('#covCountry');
    el.innerHTML = ordered.map(r => {
      const selCls = r.c === waterCountry ? ' sel' : '';
      const pressed = r.c === waterCountry ? 'true' : 'false';
      if (r.n === 0) {
        const kindLbl = r.classes.ocean ? 'ocean' : r.classes.river ? 'river' : r.classes.other_water ? 'other' : 'unmatched';
        return `<button type="button" class="covrow${selCls}" data-c="${esc(r.c)}" aria-pressed="${pressed}" title="${esc(r.c)}: ${r.systems} ${kindLbl} ${r.systems === 1 ? 'system' : 'systems'} (no inland lake/reservoir coverage)"><span class="l">${esc(r.c)}</span><span class="tr tr-empty"></span><span class="n">${kindLbl} · n=${r.systems}</span></button>`;
      }
      return `<button type="button" class="covrow${selCls}" data-c="${esc(r.c)}" aria-pressed="${pressed}" title="Mean ${fmtPct(r.mn)}, median ${fmtPct(r.md)} (${r.n} distinct)"><span class="l">${esc(r.c)}</span><span class="tr"><i style="width:${clamp(r.mn, 0, 100)}%"></i><u style="left:${clamp(r.md, 0, 100)}%"></u></span><span class="n">${fmtPct(r.mn)} · n=${r.n}</span></button>`;
    }).join('');

    if (waterCountry) {
      const selRow = el.querySelector('.covrow.sel');
      if (selRow) el.scrollTop = Math.max(0, selRow.offsetTop - el.clientHeight / 2 + selRow.offsetHeight / 2);
    }

    const selStats = waterCountry ? countryWaterMap.get(waterCountry) : null;
    if (covMinMode === '15') {
      const pinned = selStats && selStats.n < 15 ? ` + ${waterCountry} highlighted` : '';
      setTxt('#covNote', `Mean (bar) and median (marker) surface coverage for ${nf0.format(ordered.filter(r => r.n >= 15).length)} countries with ≥15 host water bodies${pinned}.`);
    } else {
      setTxt('#covNote', `All ${nf0.format(ordered.length)} countries (${nf0.format(withCov.length)} with inland lakes/reservoirs). Click any country to inspect.`);
    }
    return ordered;
  }

  function populateWaterCountrySelect() {
    const sel = $('#waterCountrySel');
    if (!sel) return;
    const sorted = [...allWaterRows].sort((a, b) => (b.systems - a.systems) || a.c.localeCompare(b.c));
    sel.innerHTML = `<option value="">Global (${nf0.format(allWaterRows.length)} countries · ${nf0.format(S.length)} systems)</option>`
      + sorted.map(r => {
        const tail = r.n > 0 ? `${fmtPct(r.mn)} avg` : (r.classes.ocean ? 'ocean' : 'river');
        return `<option value="${esc(r.c)}">${esc(r.c)} · n=${r.systems} · ${tail}</option>`;
      }).join('');
  }

  function setWaterCountry(cn = '') {
    waterCountry = cn && countryWaterMap.has(cn) ? cn : '';
    const sel = $('#waterCountrySel'), rst = $('#waterCountryReset');
    if (sel) sel.value = waterCountry;
    if (rst) rst.hidden = !waterCountry;
    renderWaterCountryStats(waterCountry);
    drawWaterDonut(waterCountry);
    drawWaterHist(histMode, waterCountry);
    scatterChart(waterCountry);
    drawCovCountry();
  }
  window.__setWaterCountry = setWaterCountry;

  populateWaterCountrySelect();
  renderWaterCountryStats('');
  drawWaterDonut('');
  drawWaterHist('cov', '');
  drawCovCountry();

  $('#waterCountrySel')?.addEventListener('change', e => setWaterCountry(e.target.value));
  $('#waterCountryReset')?.addEventListener('click', () => setWaterCountry(''));
  $('#histScopeSeg')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    histMode = b.dataset.v;
    $$('#histScopeSeg button').forEach(x => x.classList.toggle('on', x === b));
    $('#histScopeSeg').classList.toggle('is-right', histMode === 'size');
    drawWaterHist(histMode, waterCountry);
  });
  $('#covMinSeg')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    covMinMode = b.dataset.v;
    $$('#covMinSeg button').forEach(x => x.classList.toggle('on', x === b));
    $('#covMinSeg').classList.toggle('is-right', covMinMode === 'all');
    drawCovCountry();
  });
  $('#covCountry')?.addEventListener('click', e => {
    const b = e.target.closest('.covrow'); if (!b) return;
    setWaterCountry(b.dataset.c === waterCountry ? '' : b.dataset.c);
  });
  $('#flipCov')?.addEventListener('click', e => {
    covAsc = !covAsc;
    e.currentTarget.textContent = covAsc ? '↑' : '↓';
    e.currentTarget.classList.toggle('flipped', covAsc);
    drawCovCountry();
  });

  /* largest (optional) */
  if ($('#largest')) {
    const big = [...S].sort((a, b) => b.a - a.a).slice(0, 8);
    $('#largest').innerHTML = big.map(s => `<li><button type="button" data-id="${esc(s.id)}"><span><span class="nm">${esc(title(s))}</span><span class="mt">${esc(s.cn)}${capOf(s) != null ? ' · ' + capText(s) : ''}</span></span><span class="rt">${nf0.format(s.a)} ha</span></button></li>`).join('');
    $('#largest').addEventListener('click', e => { const b = e.target.closest('button[data-id]'); if (b) openSystem(b.dataset.id); });
  }

  timelineChart(); scatterChart(); capDistChart('mw'); dcAcScenarioChart(1.25);
  $('#capDistSeg')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    $$('#capDistSeg button').forEach(x => x.classList.toggle('on', x === b));
    capDistChart(b.dataset.v);
  });
  $('#dcAcIlrSeg')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    $$('#dcAcIlrSeg button').forEach(x => x.classList.toggle('on', x === b));
    dcAcScenarioChart(parseFloat(b.dataset.v));
  });
})();

function timelineChart() {
  const T = META.timeline;
  if (!T || !T.length) { $('#timelineCard').hidden = true; return; }
  const A = META.annual || [];
  const isQ = T[0].period.includes('Q'), unit = isQ ? 'quarter' : 'half-year';
  const n = T.length, W = 900, H = 310, L = 52, R = 24, Tp = 34, B = 34;
  /* DC-equivalent capacity in peak watts where the data carries it: SERIS reports GWp, so that is the series it is
     compared with, and the one the headline shows. */
  const dc = T.every(t => Number.isFinite(t.dc_mw)), capTxt = dc ? fmtCapDc : fmtCap;
  const tot = T.map(t => dc ? t.dc_mw : t.capacity_mw), tag = T.map(t => dc ? t.dc_tagged_mw : t.tagged_mw);
  const maxSeris = Math.max(0, ...A.map(a => a.seris_mw || 0));
  const ymax = Math.ceil(Math.max(...tot, maxSeris) / 1000 / 2) * 2;
  const X = i => L + (i + .5) / n * (W - L - R), Y = v => Tp + (1 - v / 1000 / ymax) * (H - Tp - B);
  let s = `<defs><linearGradient id="tl-est" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d6fa5" stop-opacity=".24"/><stop offset="1" stop-color="#1d6fa5" stop-opacity=".03"/></linearGradient><linearGradient id="tl-tag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d97706" stop-opacity=".34"/><stop offset="1" stop-color="#d97706" stop-opacity=".05"/></linearGradient></defs>`;
  for (let v = 0; v <= ymax; v += 2) s += `<line x1="${L}" x2="${W - R}" y1="${Y(v * 1000)}" y2="${Y(v * 1000)}" stroke="#e2e8f0"/><text x="${L - 8}" y="${Y(v * 1000) + 4}" text-anchor="end">${v}</text>`;
  T.forEach((t, i) => { if (t.period.endsWith('Q1') || t.period.endsWith('H1')) s += `<text x="${X(i)}" y="${H - 10}" text-anchor="middle">${t.period.slice(0, 4)}</text>`; });
  const top = arr => arr.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join('');
  const base = `L${X(n - 1).toFixed(1)},${Y(0).toFixed(1)}L${X(0).toFixed(1)},${Y(0).toFixed(1)}Z`;
  s += `<path d="${top(tot)}${base}" fill="url(#tl-est)"/><path d="${top(tot)}" fill="none" stroke="#1d6fa5" stroke-width="2"/>`;
  s += `<path d="${top(tag)}${base}" fill="url(#tl-tag)"/><path d="${top(tag)}" fill="none" stroke="#c96a1b" stroke-width="2"/>`;
  s += `<line class="tl-cursor" x1="0" x2="0" y1="${Tp}" y2="${H - B}" stroke="#94a3b8" stroke-dasharray="3 3" visibility="hidden" pointer-events="none"/>`;
  s += `<circle class="tl-dot-tot" r="4" fill="#ffffff" stroke="#1d6fa5" stroke-width="2" visibility="hidden" pointer-events="none"/>`;
  s += `<circle class="tl-dot-rec" r="3.5" fill="#ffffff" stroke="#c96a1b" stroke-width="1.8" visibility="hidden" pointer-events="none"/>`;
  const bw = (W - L - R) / n;
  T.forEach((t, i) => s += `<rect class="tl-hit" data-kind="q" data-i="${i}" x="${(X(i) - bw / 2).toFixed(1)}" y="${Tp}" width="${bw.toFixed(1)}" height="${H - Tp - B}" fill="transparent"/>`);

  /* Overlay SERIS annual benchmarks aligned to year-end (between Q4 and next Q1) */
  const pIdx = new Map(T.map((t, i) => [t.period, i]));
  const serPts = A.map((a, ai) => {
    if (a.seris_mw == null) return null;
    const idx = pIdx.get(a.year + 'Q4') ?? pIdx.get(a.year + 'H2');
    if (idx == null) return null;
    return [X(idx + .5), Y(a.seris_mw), a.seris_mw, a.year, dc ? (a.inventory_dc_mw ?? a.inventory_mw) : a.inventory_mw];
  }).filter(Boolean);
  if (serPts.length) {
    serPts.forEach((q, si) => {
      s += `<rect class="tl-hit" data-kind="s" data-i="${si}" x="${(q[0] - 5).toFixed(1)}" y="${(q[1] - 5).toFixed(1)}" width="10" height="10" rx="1.5" fill="#ffffff" stroke="#0f172a" stroke-width="1.8" style="cursor:pointer"/>`;
    });
  }

  s += `<text x="${L - 8}" y="${Tp - 14}" text-anchor="end">${dc ? 'GWp' : 'GW'}</text><text x="${X(n - 1)}" y="${Y(tot[n - 1]) - 12}" text-anchor="end" style="fill:var(--text);font-weight:600">${capTxt(tot[n - 1])}</text>`;
  s += `<g transform="translate(${L + 8},${Tp - 22})"><circle r="4.5" cx="5" cy="0" fill="#c96a1b"/><text x="15" y="4">Recorded capacity</text><circle r="4.5" cx="144" cy="0" fill="#1d6fa5"/><text x="154" y="4">Estimated capacity</text>` +
    (serPts.length ? `<rect x="292" y="-4" width="8" height="8" rx="1.5" fill="#ffffff" stroke="#0f172a" stroke-width="1.8"/><text x="306" y="4">SERIS private database</text>` : '') + `</g>`;
  const host = $('#timeline'), tip = $('#timelineTip');
  host.innerHTML = svgEl(W, H, s, `${dc ? 'DC-equivalent installed' : 'Installed'} floating PV capacity per ${unit} alongside SERIS private database`);
  if (tip) {
    const svg = host.querySelector('svg');
    const cur = svg && svg.querySelector('.tl-cursor');
    const dTot = svg && svg.querySelector('.tl-dot-tot');
    const dRec = svg && svg.querySelector('.tl-dot-rec');
    const hideCur = () => {
      cur && cur.setAttribute('visibility', 'hidden');
      dTot && dTot.setAttribute('visibility', 'hidden');
      dRec && dRec.setAttribute('visibility', 'hidden');
    };
    const showTip = e => {
      const hit = e.target.closest('.tl-hit');
      if (!hit) { tip.hidden = true; hideCur(); return; }
      const idx = +hit.dataset.i;
      if (hit.dataset.kind === 'q') {
        const t = T[idx];
        cur && (cur.setAttribute('x1', X(idx)), cur.setAttribute('x2', X(idx)), cur.setAttribute('visibility', 'visible'));
        dTot && (dTot.setAttribute('cx', X(idx)), dTot.setAttribute('cy', Y(tot[idx])), dTot.setAttribute('visibility', 'visible'));
        dRec && (dRec.setAttribute('cx', X(idx)), dRec.setAttribute('cy', Y(tag[idx])), dRec.setAttribute('visibility', 'visible'));
        tip.innerHTML = `<b>${fmtHalf(t.period)}</b><span>Total: <strong>${capTxt(tot[idx])}</strong></span><span>Recorded: <em>${capTxt(tag[idx])}</em></span><span>${nf0.format(t.systems_complete)} systems complete</span>`;
      } else {
        hideCur();
        const q = serPts[idx];
        tip.innerHTML = `<b>SERIS private database (${q[3]})</b><span>SERIS total: <strong>${capTxt(q[2])}</strong></span>${q[4] != null ? `<span>Atlas (${q[3]}): <em>${capTxt(q[4])}</em> (${Math.round(q[4] / q[2] * 100)}%)</span>` : ''}`;
      }
      tip.hidden = false;
      const box = host.getBoundingClientRect();
      const x = e.clientX - box.left, y = e.clientY - box.top;
      tip.style.left = clamp(x + 14, 6, Math.max(6, box.width - tip.offsetWidth - 6)) + 'px';
      tip.style.top = clamp(y - tip.offsetHeight - 10, 6, Math.max(6, box.height - tip.offsetHeight - 6)) + 'px';
    };
    host.onmousemove = showTip;
    host.onmouseleave = () => { tip.hidden = true; hideCur(); };
  }
  const first = T[0].period, last = T[n - 1].period;
  $('#timelineTitle').textContent = `Cumulative ${dc ? 'DC-equivalent ' : ''}capacity, ${fmtHalf(first)} – ${fmtHalf(last)}`;
  const ilr = META.dcAc && META.dcAc.defaultIlr;
  $('#timelineNote').textContent = dc && ilr   /* one line: the caption is clipped with an ellipsis */
    ? `Per ${unit} from satellite detections, DC-equivalent at a ${ilr}× DC/AC ratio (the basis SERIS reports).`
    : `Installed capacity per ${unit} from satellite detections.`;
}

function scatterChart(cn = '') {
  const m = new Map(); S.forEach(s => { if (s.cl === 'lake_or_reservoir' && s.wu && validCoverage(s) && s.wa > 0) m.set(s.wu, s); });
  const pts = [...m.values()]; if (!pts.length) return;
  const W = 560, H = 315, L = 44, R = 14, T = 14, B = 40, lx0 = -1, lx1 = 5;
  const X = a => L + (clamp(Math.log10(a), lx0, lx1) - lx0) / (lx1 - lx0) * (W - L - R), Y = c => T + (1 - clamp(c, 0, 100) / 100) * (H - T - B);
  let s = '';
  for (let c = 0; c <= 100; c += 25) s += `<line x1="${L}" x2="${W - R}" y1="${Y(c)}" y2="${Y(c)}" stroke="#e2e8f0"/><text x="${L - 6}" y="${Y(c) + 4}" text-anchor="end">${c}%</text>`;
  ['0.1', '1', '10', '100', '1k', '10k', '100k'].forEach((t, i) => s += `<text x="${X(Math.pow(10, lx0 + i))}" y="${H - 22}" text-anchor="middle">${t}</text>`);
  s += `<text x="${(L + W - R) / 2}" y="${H - 4}" text-anchor="middle">Water body area (ha, log scale)</text>`;
  const ptSvg = (p, cls, rad, op) => `<circle class="${cls}" data-id="${esc(p.id)}" cx="${X(p.wa).toFixed(1)}" cy="${Y(p.cov).toFixed(1)}" r="${rad}" fill="${covColor(p.cov)}" fill-opacity="${op}"><title>${esc(p.wn || 'Unnamed water')} · ${esc(p.cn)} · ${fmtArea(p.wa)} · ${fmtPct(p.cov)} covered</title></circle>`;
  const hi = cn ? pts.filter(p => p.cn === cn) : [];
  if (cn) {
    pts.filter(p => p.cn !== cn).forEach(p => { s += ptSvg(p, 'pt pt-dim', '2.3', '.14'); });
    hi.forEach(p => { s += ptSvg(p, 'pt pt-hl', '4.6', '.95'); });
    setTxt('#scatterNote', hi.length
      ? `${cn}: ${nf0.format(hi.length)} host ${hi.length === 1 ? 'lake/reservoir' : 'lakes/reservoirs'} highlighted against global distribution.`
      : `No lake or reservoir points for ${cn}; showing global distribution.`);
  } else {
    pts.forEach(p => { s += ptSvg(p, 'pt', '3.1', '.68'); });
    setTxt('#scatterNote', 'Host lake or reservoir area against share covered by FPV.');
  }
  const bins = []; for (let b = lx0; b < lx1; b += .5) { const v = pts.filter(p => Math.log10(p.wa) >= b && Math.log10(p.wa) < b + .5).map(p => p.cov); if (v.length >= 8) bins.push([Math.pow(10, b + .25), median(v)]); }
  if (bins.length > 1) s += `<path d="${bins.map((b, i) => `${i ? 'L' : 'M'}${X(b[0]).toFixed(1)},${Y(b[1]).toFixed(1)}`).join('')}" fill="none" stroke="#0f172a" stroke-width="2" stroke-opacity="${cn ? '.45' : '.85'}"/><text x="${X(bins[0][0]) + 4}" y="${Y(bins[0][1]) - 8}" style="fill:#0f172a;font-weight:500">median</text>`;
  const el = $('#scatter'); el.innerHTML = svgEl(W, H, s, 'Coverage against water body size');
  el.onclick = e => { const c = e.target.closest('.pt'); if (c) openSystem(c.dataset.id); };
}

function capDistChart(mode = 'count') {
  const el = $('#capDistChart'); if (!el) return;
  const dc = S.some(s => s.dc != null), capTxt = dc ? fmtCapDc : fmtCap;
  const uMW = dc ? 'MWp' : 'MW', uGW = dc ? 'GWp' : 'GW';
  const edges = [0, .1, .3, 1, 3, 10, 30, 100, 1e9];
  const labs = ['<0.1', '0.1–0.3', '0.3–1', '1–3', '3–10', '10–30', '30–100', '>100'];
  const buckets = labs.map(lbl => ({ lbl, rec: 0, est: 0, tot: 0, recMW: 0, estMW: 0, totMW: 0 }));
  const caps = [];
  S.forEach(s => {
    const c = dc ? dcCapOf(s) : capOf(s); if (c == null) return;
    caps.push(c);
    const i = edges.findIndex((e, k) => c >= e && c < edges[k + 1]);
    if (i < 0) return;
    buckets[i].tot++;
    buckets[i].totMW += c;
    if (s.cap != null) { buckets[i].rec++; buckets[i].recMW += c; }
    else { buckets[i].est++; buckets[i].estMW += c; }
  });

  const isPct = mode === 'pct', isMW = mode === 'mw';
  const W = 900, H = 268, L = 52, R = 18, T = 36, B = 42, bw = (W - L - R) / buckets.length;
  const rawMax = isMW ? Math.max(...buckets.map(b => b.totMW), 1) : Math.max(...buckets.map(b => b.tot), 1);
  const yStep = isPct ? 25 : isMW ? (rawMax > 4000 ? 1000 : 500) : (rawMax > 400 ? 100 : 50);
  const yMax = isPct ? 100 : Math.ceil(rawMax / yStep) * yStep;
  const Y = v => T + (1 - v / yMax) * (H - T - B);

  let s = `<text x="2" y="${T - 12}" text-anchor="start" style="fill:#64748b;font-size:9.5px">${isPct ? 'Share' : isMW ? 'Capacity' : 'Systems'}</text>`;
  for (let v = 0; v <= yMax; v += yStep) {
    const yLbl = isPct ? v + '%' : isMW ? (v === 0 ? '0' : v >= 1000 ? nf1.format(v / 1000) + ' ' + uGW : v + '') : String(v);
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="#e2e8f0"/>` +
      `<text x="${L - 7}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${yLbl}</text>`;
  }

  buckets.forEach((b, i) => {
    const x = L + i * bw + 16, w = Math.max(18, bw - 32), cx = L + (i + 0.5) * bw;
    const recPct = b.tot ? (b.rec / b.tot * 100) : 0;
    const recMWPct = b.totMW ? (b.recMW / b.totMW * 100) : 0;
    const vRec = isPct ? recPct : isMW ? b.recMW : b.rec;
    const vTot = isPct ? (b.tot ? 100 : 0) : isMW ? b.totMW : b.tot;
    const yBase = Y(0), yRec = Y(vRec), yTot = Y(vTot);
    const tip = `${b.lbl} ${uMW} · ${nf0.format(b.tot)} systems (${capTxt(b.totMW)}): ${nf0.format(b.rec)} recorded (${capTxt(b.recMW)}, ${recMWPct.toFixed(0)}% of ${uMW}), ${nf0.format(b.est)} estimated (${capTxt(b.estMW)})`;

    if ((isMW ? b.estMW : b.est) > 0) {
      s += `<rect x="${x.toFixed(1)}" y="${yTot.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(0.8, yRec - yTot).toFixed(1)}" rx="3" fill="#1d6fa5" opacity=".78"><title>${tip}</title></rect>`;
    }
    if ((isMW ? b.recMW : b.rec) > 0) {
      s += `<rect x="${x.toFixed(1)}" y="${yRec.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(0.8, yBase - yRec).toFixed(1)}" rx="3" fill="#c96a1b" opacity=".92"><title>${tip}</title></rect>`;
    }
    if (b.tot > 0) {
      if (isPct) {
        s += `<text x="${cx.toFixed(1)}" y="${(yTot - 6).toFixed(1)}" text-anchor="middle" style="fill:#475569;font-size:10px">n=${b.tot}</text>`;
        if (yBase - yRec >= 16) {
          s += `<text x="${cx.toFixed(1)}" y="${((yRec + yBase) / 2 + 4).toFixed(1)}" text-anchor="middle" style="fill:#ffffff;font-weight:600;font-size:10.5px">${Math.round(recPct)}%</text>`;
        } else {
          s += `<text x="${cx.toFixed(1)}" y="${(yRec - 4).toFixed(1)}" text-anchor="middle" style="fill:#9a3412;font-weight:600;font-size:10px">${Math.round(recPct)}%</text>`;
        }
      } else if (isMW) {
        const mwShort = b.totMW >= 1000 ? nf1.format(b.totMW / 1000) + ' ' + uGW : b.totMW >= 10 ? nf0.format(b.totMW) : nf1.format(b.totMW);
        s += `<text x="${cx.toFixed(1)}" y="${(yTot - 6).toFixed(1)}" text-anchor="middle" style="fill:#334155;font-size:10px">${mwShort} <tspan style="fill:#9a3412;font-weight:600">(${Math.round(recMWPct)}%)</tspan></text>`;
      } else {
        s += `<text x="${cx.toFixed(1)}" y="${(yTot - 6).toFixed(1)}" text-anchor="middle" style="fill:#334155;font-size:10px">${b.tot} <tspan style="fill:#9a3412;font-weight:600">(${Math.round(recPct)}%)</tspan></text>`;
      }
    }
    s += `<text x="${cx.toFixed(1)}" y="${H - B + 17}" text-anchor="middle">${b.lbl}</text>`;
  });

  s += `<text x="${(L + W - R) / 2}" y="${H - 4}" text-anchor="middle">System capacity (${uMW})</text>`;
  s += `<g transform="translate(${L + 6},15)">` +
    `<rect width="10" height="9" y="-8" rx="1.5" fill="#c96a1b"/><text x="15" y="1">Recorded capacity</text>` +
    `<rect x="198" width="10" height="9" y="-8" rx="1.5" fill="#1d6fa5" opacity=".78"/><text x="213" y="1">Estimated capacity</text>` +
    (!isPct ? `<text x="358" y="1" style="fill:#9a3412">(% = recorded share)</text>` : '') + `</g>`;

  el.innerHTML = svgEl(W, H, s, 'Distribution of system sizes and capacities showing recorded versus estimated share');
  const totAll = buckets.reduce((a, b) => a + b.tot, 0);
  const recAll = buckets.reduce((a, b) => a + b.rec, 0);
  const totMWAll = buckets.reduce((a, b) => a + b.totMW, 0);
  const recMWAll = buckets.reduce((a, b) => a + b.recMW, 0);
  const big = buckets[buckets.length - 1];
  const bigPct = big.tot ? Math.round(big.rec / big.tot * 100) : 0;
  const bigMWShare = totMWAll ? Math.round(big.totMW / totMWAll * 100) : 0;
  if (isMW) {
    $('#capDistNote').textContent = `The ${nf0.format(big.tot)} plants above 100 ${uMW} account for ${bigMWShare}% of global capacity (${capTxt(big.totMW)}). Overall, ${Math.round(recMWAll / totMWAll * 100)}% of total capacity (${capTxt(recMWAll)} of ${capTxt(totMWAll)}) is recorded.`;
  } else if (isPct) {
    $('#capDistNote').textContent = `Share of systems in each capacity class with recorded nameplate capacity vs. area-based estimates — rising to ${bigPct}% recorded above 100 ${uMW}.`;
  } else {
    $('#capDistNote').textContent = `Half of all systems are under ${capTxt(median(caps))}. Overall, ${Math.round(recAll / totAll * 100)}% (${nf0.format(recAll)}) have recorded nameplate capacity and ${Math.round((totAll - recAll) / totAll * 100)}% (${nf0.format(totAll - recAll)}) are area-estimated.`;
  }
}

/* =====================================================================
   CSV EXPORT (filtered systems from map explorer)
   ===================================================================== */
$('#csvBtn')?.addEventListener('click', () => {
  const head = ['site_id', 'osm_url', 'name', 'operator', 'start_date', 'website', 'country_code', 'country', 'latitude', 'longitude', 'mapped_area_ha', 'capacity_source', 'recorded_capacity_mw', 'estimated_capacity_mw', 'estimate_basis', 'power_density_mw_ha', 'region', 'size_class', 'footprint', 'build_quarter', 'build_year', 'host_water_class', 'host_water_name', 'host_water_uid', 'host_water_area_ha', 'water_coverage_pct', 'fpv_systems_on_same_water', 'total_fpv_area_ha_on_water', 'matched_water_bodies', 'water_source', 'water_match_method', 'match_stage', 'host_water_outline_included', 'distance_to_shore_m', 'shore_label', 'dc_equivalent_capacity_mw'];
  const q = v => { v = String(v ?? ''); return /[",\r\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; };
  const lines = [head.join(',')].concat(F.rows.map(s => {
    const expEst = s.cap != null ? '' : (s.dc ?? s.est);
    const expDen = s.cap != null ? s.den : (s.dc != null && s.a > 0 ? Number((s.dc / s.a).toFixed(4)) : s.den);
    return [s.id, s.osm, s.name, s.op, s.sd, s.web, s.cc, s.cn, s.lat, s.lon, s.a, s.src, s.cap, expEst, s.basis, expDen, s.rg, s.sz, s.fp, s.bh, s.by, s.cl, s.wn, s.wu, s.wa, s.cov, s.n, s.tot, s.mb, s.ws, s.wm, s.st, s.wg, s.sh, s.sl, s.dc].map(q).join(',');
  }));
  const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'fpv_systems_filtered.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
});

/* =====================================================================
   SATELLITE MONITORING SHOWCASE & GROWTH CHARTS
   ===================================================================== */
const tsState = { selId: null, cat: null, showS1: true, selQ: null, byMetric: 'mw' };
let tsCategories = [];
let tsCatMap = new Map();
let tsStoryLabels = new Map();

const VERIFIED_EVENTS = {
  way_676954938: {
    dip: true,
    dipQ: '2018Q4',
    dd: 100,
    conf: 95,
    tag: 'Temp. removed',
    note: 'Temporarily removed around mid-September 2018 (visible as a 2018 Q4 drop in Sentinel-1 radar) and reinstalled by 2019 Q1.',
  },
  way_1578349687: {
    rem: true,
    remQ: '2024Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Offshore pilot visible for two quarters in Sentinel-2 optical imagery (2024 Q2–Q3) and removed from the site by 2024 Q4.',
  },
  way_1578352646: {
    rem: true,
    remQ: '2025Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Short-lived system in the Netherlands visible in 2025 Q3 and removed by 2025 Q4.',
  },
  way_1508819401: {
    rem: true,
    remQ: '2026Q4',
    conf: 95,
    tag: 'Removed',
    note: 'System in Spain removed in 2026 Q4 (-89% optical, -97% radar).',
  },
  way_1499735932: {
    dip: true,
    dipQ: '2024Q4',
    dd: 33,
    conf: 90,
    tag: 'Damage / partial',
    note: 'Partial damage or loss in Spain during 2024 Q4–2025 Q1 (-33% optical, -28% radar).',
  },
  way_1101433136: {
    dip: true,
    dipQ: '2019Q4',
    dd: 100,
    conf: 95,
    tag: 'Storm damage',
    note: 'Shintaku Tameike (Japan): storm damage in 2019 Q4–2020 Q2 dropped optical fraction to 0% while wreckage kept Sentinel-1 backscatter high; rebuilt by 2020 Q3.',
  },
  way_1499256356: {
    rem: true,
    remQ: '2025Q1',
    conf: 95,
    tag: 'Removed',
    note: 'Small system at Magat Dam (Philippines) removed in 2025 Q1 (2024 Q3–Q4 optical zeros were cloud-masked while Sentinel-1 remained near 100%).',
  },
  way_1499612406: {
    rem: true,
    remQ: '2024Q1',
    conf: 95,
    tag: 'Removed',
    note: 'Part of a five-unit cluster in China removed by 2024 Q1.',
  },
  way_1499612407: {
    rem: true,
    remQ: '2024Q1',
    conf: 95,
    tag: 'Removed',
    note: 'Part of a five-unit cluster in China removed by 2024 Q1.',
  },
  way_1499665142: {
    rem: true,
    remQ: '2024Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Malaysia removed by 2024 Q4.',
  },
  relation_22208270: {
    rem: true,
    remQ: '2023Q1',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in China removed by 2023 Q1.',
  },
  way_1523953474: {
    rem: true,
    remQ: '2022Q3',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Colombia removed by 2022 Q3.',
  },
  way_1499665851: {
    rem: true,
    remQ: '2025Q2',
    conf: 95,
    tag: 'Relocated',
    note: 'Relocated to the edge of the pond in the United Kingdom by 2025 Q2.',
  },
  way_1499665686: {
    rem: true,
    remQ: '2024Q2',
    conf: 95,
    tag: 'Relocated',
    note: 'Relocated to the edge of the pond in the United Kingdom by 2024 Q2.',
  },
  way_1499650526: {
    rem: true,
    remQ: '2025Q4',
    conf: 95,
    tag: 'Relocated',
    note: 'Relocated within the pond in Chile by 2025 Q4.',
  },
  way_1528826081: {
    rem: true,
    remQ: '2025Q3',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Thailand removed by 2025 Q3.',
  },
  way_1516907570: {
    rem: true,
    remQ: '2023Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in the United Arab Emirates removed in 2023 Q4 (confirmed by Sentinel-1 radar drop to 0%).',
  },
  way_1591320740: {
    rem: true,
    remQ: '2024Q3',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Jamaica removed by 2024 Q3.',
  },
  way_1015272268: {
    rem: true,
    remQ: '2023Q2',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in the Netherlands removed by 2023 Q2.',
  },
  way_1498169255: {
    rem: true,
    remQ: '2023Q1',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Russia removed by 2023 Q1.',
  },
  way_1509733985: {
    rem: true,
    remQ: '2026Q2',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Poland removed by 2026 Q2.',
  },
  way_1499305024: {
    rem: true,
    remQ: '2026Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Chile removed by 2026 Q4 (optical and Sentinel-1 radar both dropped to 0%).',
  },
  way_1509733984: {
    rem: true,
    remQ: '2026Q2',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Poland (paired with way_1509733985) removed in 2026 Q2.',
  },
  way_1585023310: {
    rem: true,
    remQ: '2025Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Short-lived system in Norway active in 2025 Q2–Q3 and removed by 2025 Q4 (optical and Sentinel-1 dropped to 0%).',
  },
  way_1583890970: {
    rem: true,
    remQ: '2019Q4',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Australia removed in 2019 Q4 (Sentinel-1 radar dropped from 100% to 0%).',
  },
  way_1499689483: {
    rem: true,
    remQ: '2023Q2',
    conf: 95,
    tag: 'Removed',
    note: 'Small system in Panama removed in 2023 Q2 (Sentinel-1 radar dropped from 100% to 0%).',
  },
};

function applyVerifiedEvents(periods) {
  for (const [id, ev] of Object.entries(VERIFIED_EVENTS)) {
    const s = byId.get(id);
    if (!s) continue;
    if (ev.dip != null) s.dip = !!ev.dip;
    if (ev.rem != null) s.rem = !!ev.rem;
    if (ev.dd != null) s.dd = ev.dd;
    if (ev.conf != null) s.conf = ev.conf;
    s.evTag = ev.tag || '';
    s.evNote = ev.note || '';
    if (periods && ev.dipQ) {
      const idx = periods.indexOf(ev.dipQ);
      if (idx >= 0) s.dipQ = idx;
    }
    if (periods && ev.remQ) {
      const idx = periods.indexOf(ev.remQ);
      if (idx >= 0) s.remQ = idx;
      if (!ev.dip) { s.dip = false; s.dipQ = null; }
    }
  }
}

function copernicusUrl(s, period) {
  const yr = +period.slice(0, 4), q = +period.slice(5);
  const m0 = String((q - 1) * 3 + 1).padStart(2, '0');
  const m1 = String(q * 3).padStart(2, '0');
  const lastDay = [31, 30, 30, 31][q - 1] || 30;
  const fromTime = `${yr}-${m0}-01T00:00:00.000Z`;
  const toTime = `${yr}-${m1}-${lastDay}T23:59:59.999Z`;
  const zoom = s.a >= 100 ? 14 : s.a >= 15 ? 15 : s.a >= 2 ? 16 : 17;
  return `https://browser.dataspace.copernicus.eu/?zoom=${zoom}&lat=${s.lat.toFixed(5)}&lng=${s.lon.toFixed(5)}&themeId=DEFAULT-THEME&datasetId=S2_L2A_CDAS&fromTime=${encodeURIComponent(fromTime)}&toTime=${encodeURIComponent(toTime)}&layerId=1_TRUE_COLOR&dateMode=MOSAIC&cloudCoverage=15&mosaickingOrder=leastCC`;
}

function defaultQuarterIdx(s, periods, fHa, firstSeen, lastSeen) {
  const K = periods.length;
  if (s.rel) { const relIdx = periods.indexOf(s.rel); if (relIdx >= 0) return relIdx; }
  if (s.dip && s.dipQ != null && s.dipQ >= 0 && s.dipQ < K) return s.dipQ;
  if (s.rem && s.remQ != null && s.remQ >= 0 && s.remQ < K) return s.remQ;
  if (s.dip && firstSeen >= 0 && lastSeen > firstSeen) {
    let minJ = -1, minV = Infinity;
    for (let j = firstSeen + 1; j < lastSeen; j++) {
      if (fHa[j] < minV) { minV = fHa[j]; minJ = j; }
    }
    if (minJ >= 0) return minJ;
  }
  const idxS = s.bs ? periods.indexOf(s.bs) : -1;
  const idxE = s.bh ? periods.indexOf(s.bh) : -1;
  if (idxS >= 0 && idxE >= 0 && idxS !== idxE) return Math.round((idxS + idxE) / 2);
  if (idxE >= 0) return idxE;
  if (idxS >= 0) return idxS;
  const peak = Math.max(...fHa);
  return peak > 0 ? fHa.indexOf(peak) : K - 1;
}

function tsOptionLabel(s, catKey) {
  const name = tsStoryLabels.get(s.id) || title(s);
  if (catKey === 'damage') {
    const tag = s.evTag ? s.evTag : s.rel ? 'Relocated' : s.rem ? 'Removed' : s.dd ? `−${Math.round(s.dd)}% drop` : 'Drop';
    return `${tag} · ${name} (${s.cn}, ${capText(s)})`;
  }
  const extra = catKey === 'phased' && s.bq ? `, ${s.bq} Q` : '';
  return `${capText(s)} · ${name} (${s.cn}${extra})`;
}

function populateTsSelect(cat, selectId) {
  const selEl = $('#tsSystemSelect');
  const lblEl = $('#tsCatLabel');
  if (lblEl) lblEl.textContent = cat ? `${cat.tag} (${cat.items.length})` : 'System';
  if (!selEl) return;
  const items = cat ? cat.items : [];
  selEl.innerHTML = items.map(s => `<option value="${esc(s.id)}">${esc(tsOptionLabel(s, cat && cat.key))}</option>`).join('');
  if (selectId) {
    if (![...selEl.options].some(o => o.value === selectId)) {
      const s = byId.get(selectId);
      if (s) {
        const opt = document.createElement('option');
        opt.value = s.id;
        opt.textContent = tsOptionLabel(s, null);
        selEl.prepend(opt);
      }
    }
    selEl.value = selectId;
  }
}

function setTsCategory(catKey, targetId) {
  const cat = tsCatMap.get(catKey) || null;
  tsState.cat = cat ? cat.key : null;
  $$('#tsPresets .story-card').forEach(b => b.classList.toggle('on', b.dataset.cat === tsState.cat));
  const pickId = targetId || (cat && cat.featuredId) || (cat && cat.items[0] && cat.items[0].id);
  populateTsSelect(cat, pickId);
  const s = pickId ? byId.get(pickId) : null;
  if (s) drawTsInspector(s);
}

function openTimelineSystem(id) {
  const s = byId.get(id);
  if (!s) return;
  const curCat = tsCatMap.get(tsState.cat);
  if (curCat && curCat.items.some(x => x.id === s.id)) {
    const sel = $('#tsSystemSelect');
    if (sel) sel.value = s.id;
    drawTsInspector(s);
  } else {
    const match = tsCategories.find(c => c.items.some(x => x.id === s.id));
    if (match) {
      setTsCategory(match.key, s.id);
    } else {
      tsState.cat = null;
      $$('#tsPresets .story-card').forEach(b => b.classList.remove('on'));
      populateTsSelect(null, s.id);
      drawTsInspector(s);
    }
  }
  $('#satellite')?.scrollIntoView({ behavior: REDUCED ? 'auto' : 'smooth' });
}

function drawTsInspector(s, keepQ = false) {
  if (!s || !$('#tsChart')) return;
  if (!keepQ || tsState.selId !== s.id) tsState.selQ = null;
  tsState.selId = s.id;
  $$('#tsPresets .story-card').forEach(b => b.classList.toggle('on', b.dataset.cat === tsState.cat));
  const titleStr = title(s);
  $('#tsInspTitle').textContent = titleStr;
  $('#tsInspTitle').title = titleStr;
  $('#tsInspSub').textContent = `${s.cn} · ${fmtArea(s.a)} · ${capText(s)} · ${s.bh ? 'built ' + fmtHalf(s.bh) + (s.bs && s.bs !== s.bh ? ' (started ' + fmtHalf(s.bs) + ')' : '') : 'not detected'}`;
  ensureTimeSeries(ts => {
    if (tsState.selId !== s.id) return;
    const rec = ts && ts.byId && ts.byId[s.id];
    if (!rec) { $('#tsChart').innerHTML = '<p class="cap">No quarterly time series stored for this system.</p>'; return; }
    const periods = ts.periods, K = periods.length;
    const W = 900, H = 278, L = 52, R = 20, Tp = 54, B = 32, iw = W - L - R, ih = H - Tp - B;
    const step = iw / K, bw = Math.max(3, step * 0.68);
    const fHa = rec.f.map(v => v / 1e4), s1Ha = rec.s1.map(v => v / 1e4);
    const showRadar = !!(rec.u || (s.evNote && s1Ha.some(v => v > 0)));
    const topVal = Math.max(...fHa, ...(tsState.showS1 && showRadar ? s1Ha : [0]), s.a, 0.01) * 1.14;
    const Y = v => Tp + ih * (1 - clamp(v, 0, topVal) / topVal);
    const X = j => L + j * step + (step - bw) / 2, XC = j => L + (j + 0.5) * step;

    const sortedTop = [...fHa].sort((a, b) => a - b).slice(-4);
    const usual = sortedTop.reduce((a, b) => a + b, 0) / Math.max(sortedTop.length, 1);
    const firstFull = fHa.findIndex(v => v >= 0.7 * usual && usual > 0);
    const opIdx = firstFull >= 0 ? fHa.map((v, j) => j >= firstFull && v >= 0.5 * usual ? j : -1).filter(j => j >= 0) : [];
    const lastSeen = opIdx.length ? opIdx[opIdx.length - 1] : -1;
    const s1Base = rec.u && opIdx.length >= 2 ? median(opIdx.map(j => s1Ha[j])) : null;

    if (tsState.selQ == null || tsState.selQ < 0 || tsState.selQ >= K) {
      tsState.selQ = defaultQuarterIdx(s, periods, fHa, firstFull, lastSeen);
    }
    const qIdx = tsState.selQ;
    const copLink = $('#tsCopernicus');
    if (copLink) {
      copLink.href = copernicusUrl(s, periods[qIdx]);
      copLink.textContent = `Copernicus S2 · ${fmtHalf(periods[qIdx])} ↗`;
    }
    const prevBtn = $('#tsQPrev'), nextBtn = $('#tsQNext');
    if (prevBtn) prevBtn.disabled = qIdx <= 0;
    if (nextBtn) nextBtn.disabled = qIdx >= K - 1;

    let g = '';
    const nTicks = 4, tick = topVal / nTicks;
    for (let i = 0; i <= nTicks; i++) {
      const vv = i * tick;
      g += `<line x1="${L}" x2="${W - R}" y1="${Y(vv).toFixed(1)}" y2="${Y(vv).toFixed(1)}" stroke="#e2e8f0"/><text x="${L - 8}" y="${(Y(vv) + 4).toFixed(1)}" text-anchor="end">${nf2.format(vv)}</text>`;
    }
    /* Highlight currently selected quarter for Copernicus Browser */
    g += `<rect x="${(L + qIdx * step).toFixed(1)}" y="${Tp}" width="${step.toFixed(1)}" height="${ih}" fill="rgba(29,111,165,.14)" stroke="#1d6fa5" stroke-opacity=".45" stroke-width="1"/>`;
    g += `<rect x="${(L + qIdx * step).toFixed(1)}" y="${Tp}" width="${step.toFixed(1)}" height="3" fill="#1d6fa5"/>`;

    const evQ = s.dip && s.dipQ != null && s.dipQ >= 0 && s.dipQ < K
      ? s.dipQ
      : (s.rem && s.remQ != null && s.remQ >= 0 && s.remQ < K ? s.remQ : -1);
    const idxRel = s.rel ? periods.indexOf(s.rel) : -1;
    const hlQ = evQ >= 0 ? evQ : idxRel;
    if (hlQ >= 0) {
      g += `<rect x="${(L + hlQ * step).toFixed(1)}" y="${Tp}" width="${step.toFixed(1)}" height="${ih}" fill="rgba(217,119,6,.16)"/>`;
    }
    fHa.forEach((v, j) => {
      const h = Math.max(v > 0 ? 1.5 : 0, (Y(0) - Y(v)));
      if (h > 0) g += `<rect x="${X(j).toFixed(1)}" y="${(Y(0) - h).toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="1.5" fill="#0f766e" opacity=".88"/>`;
    });
    if (tsState.showS1 && showRadar) {
      const pts = s1Ha.map((v, j) => `${XC(j).toFixed(1)},${Y(v).toFixed(1)}`).join(' ');
      g += `<polyline points="${pts}" fill="none" stroke="#1d6fa5" stroke-width="2" opacity=".92"/>`;
      s1Ha.forEach((v, j) => { g += `<circle cx="${XC(j).toFixed(1)}" cy="${Y(v).toFixed(1)}" r="2" fill="#1d6fa5"/>`; });
    }
    if (s.a > 0) {
      const yFp = Y(s.a);
      g += `<line x1="${L}" x2="${W - R}" y1="${yFp.toFixed(1)}" y2="${yFp.toFixed(1)}" stroke="#475569" stroke-dasharray="5 4" stroke-width="1.2" opacity=".7"/><text x="${W - R}" y="${(yFp - 5).toFixed(1)}" text-anchor="end" style="fill:#475569">mapped footprint ${fmtArea(s.a)}</text>`;
    }
    const markers = [];
    const idxStart = s.bs ? periods.indexOf(s.bs) : -1;
    const idxEnd = s.bh ? periods.indexOf(s.bh) : -1;
    if (idxStart >= 0 && idxStart === idxEnd) {
      markers.push({ x: XC(idxEnd), col: '#1d6fa5', text: `Built ${fmtHalf(s.bh)}` });
    } else {
      if (idxStart >= 0) markers.push({ x: XC(idxStart), col: '#b45309', text: `Start ${fmtHalf(s.bs)}` });
      if (idxEnd >= 0) markers.push({ x: XC(idxEnd), col: '#1d6fa5', text: `Complete ${fmtHalf(s.bh)}` });
    }
    if (idxRel >= 0) markers.push({ x: XC(idxRel), col: '#b45309', text: `Relocated ${fmtHalf(s.rel)}` });
    if (evQ >= 0 && evQ !== idxRel) {
      const evLbl = s.evTag ? s.evTag : s.rem ? 'Removed' : (s.dd ? `Damage −${Math.round(s.dd)}%` : 'Damage');
      markers.push({ x: XC(evQ), col: '#b45309', text: `${evLbl} ${fmtHalf(periods[evQ])}` });
    }
    for (const m of markers) {
      g += `<line x1="${m.x.toFixed(1)}" x2="${m.x.toFixed(1)}" y1="${Tp}" y2="${Tp + ih}" stroke="${m.col}" stroke-dasharray="3 3" stroke-width="1.4"/>`;
    }
    const rowYs = [46, 32], rowBoxes = [[], []], pad = 8;
    const fitsRow = (r, x0, x1) => rowBoxes[r].every(([a, b]) => x1 + pad <= a || x0 >= b + pad);
    markers.sort((a, b) => a.x - b.x);
    for (const m of markers) {
      const estW = m.text.length * 6.5 + 6;
      const prefX = clamp(m.x - estW / 2, L, W - R - estW);
      let placed = null;
      for (const r of [0, 1]) {
        if (fitsRow(r, prefX, prefX + estW)) { placed = { r, x0: prefX }; break; }
      }
      if (!placed) {
        for (const r of [1, 0]) {
          let bestX = null, bestDist = Infinity;
          const cands = [L, ...rowBoxes[r].map(([, b]) => b + pad), ...rowBoxes[r].map(([a]) => a - estW - pad)];
          for (const cx of cands) {
            const tx = clamp(cx, L, W - R - estW);
            if (fitsRow(r, tx, tx + estW) && Math.abs(tx - prefX) < bestDist) {
              bestDist = Math.abs(tx - prefX); bestX = tx;
            }
          }
          if (bestX != null) { placed = { r, x0: bestX }; break; }
        }
      }
      if (!placed) placed = { r: 1, x0: prefX };
      rowBoxes[placed.r].push([placed.x0, placed.x0 + estW]);
      g += `<text x="${placed.x0.toFixed(1)}" y="${rowYs[placed.r]}" text-anchor="start" style="fill:${m.col};font-size:10.5px">${esc(m.text)}</text>`;
    }
    /* Clickable quarter columns for selecting Copernicus Browser date */
    fHa.forEach((v, j) => {
      const tip = `${fmtHalf(periods[j])}: Optical ${nf2.format(v)} ha${showRadar ? ` · Radar ${nf2.format(s1Ha[j])} ha` : ''} — click to select for Copernicus Browser`;
      g += `<rect class="ts-q-hit" data-q="${j}" x="${(L + j * step).toFixed(1)}" y="${Tp}" width="${step.toFixed(1)}" height="${ih}"><title>${tip}</title></rect>`;
    });
    periods.forEach((p, j) => { if (p.endsWith('Q1')) g += `<text x="${(L + (j + 2) * step).toFixed(1)}" y="${H - 10}" text-anchor="middle">${p.slice(0, 4)}</text>`; });
    g += `<line x1="${L}" x2="${W - R}" y1="${Tp + ih}" y2="${Tp + ih}" stroke="#cbd5e1"/>`;
    g += `<text x="${L - 6}" y="14" text-anchor="end" style="fill:#64748b;font-size:9.5px">ha</text>`;
    g += `<g transform="translate(${L},14)"><rect width="10" height="8" y="-7" fill="#0f766e"/><text x="14" y="0" style="font-size:10.5px">Optically detected area (Sentinel-2)</text>` +
      (showRadar ? `<line x1="275" x2="289" y1="-3" y2="-3" stroke="#1d6fa5" stroke-width="2"/><text x="294" y="0" style="font-size:10.5px">Radar, all-weather (Sentinel-1)</text>` : '') + `</g>`;
    $('#tsChart').innerHTML = svgEl(W, H, g, `Quarterly satellite time series for ${title(s)}`);
    $('#tsMeta').innerHTML = [
      s.rel
        ? `<span><b>Originally built:</b> ${s.bh ? fmtHalf(s.bh) : '—'}</span>`
        : `<span><b>${s.ms ? 'Multi-stage / expanded' : 'Build window'}:</b> ${s.bs ? fmtHalf(s.bs) : '—'} → ${s.bh ? fmtHalf(s.bh) : '—'}${s.bq != null && !s.ms ? ` (${s.bq} Q)` : ''}</span>`,
      s.rel ? `<span><b style="color:#b45309">Relocation:</b> ${esc(s.relNote || `Relocated in ${fmtHalf(s.rel)}.`)}</span>` : '',
      s.evNote ? `<span><b style="color:#b45309">Verified event:</b> ${esc(s.evNote)}</span>` : '',
      !s.evNote && s.dip ? `<span><b style="color:#f59e0b">Damage / change:</b> down ${Math.round(s.dd || 0)}% (optical &amp; radar${s.conf != null ? ` · confidence ${s.conf}%` : ''}, verified)</span>` : '',
      !s.evNote && s.rem ? `<span><b style="color:#b45309">Removal:</b> array no longer detected in recent imagery (${s.conf != null ? `confidence ${s.conf}%, ` : ''}verified)</span>` : '',
      showRadar ? `<span><b>Sentinel-1 note:</b> radar responds to many non-water surfaces, so positive values may also reflect exposed land.</span>` : '',
    ].filter(Boolean).join('');
  });
}

function buildYearChart(metric) {
  const el = $('#chartBuildYear'); if (!el) return;
  const dc = S.some(s => s.dc != null), capTxt = dc ? fmtCapDc : fmtCap;
  const mwBtn = $('#byMetricSeg button[data-v="mw"]');
  if (mwBtn) mwBtn.textContent = dc ? 'MWp' : 'MW';
  const yrs = [...new Set(S.filter(s => s.by != null).map(s => s.by))].sort((a, b) => a - b);
  if (!yrs.length) return;
  const regs = [['Asia', '#0f766e'], ['Europe', '#d97706'], ['Other', '#1d6fa5']];
  const agg = yrs.map(y => {
    const out = { y, Asia: 0, Europe: 0, Other: 0 };
    S.forEach(s => {
      if (s.by !== y) return;
      const r = s.rg === 'Asia' || s.rg === 'Europe' ? s.rg : 'Other';
      out[r] += metric === 'mw' ? (dcCapOf(s) || 0) : 1;
    });
    out.tot = out.Asia + out.Europe + out.Other;
    return out;
  });
  const W = 560, H = 270, L = 48, R = 14, Tp = 26, B = 34, bw = (W - L - R) / yrs.length;
  const rawMax = Math.max(...agg.map(a => a.tot), 1);
  const yStep = metric === 'mw' ? (rawMax > 2000 ? 1000 : 500) : (rawMax > 200 ? 100 : 50);
  const ymax = Math.ceil(rawMax / yStep) * yStep;
  const Y = v => Tp + (1 - v / ymax) * (H - Tp - B);
  let s = `<text x="2" y="14" text-anchor="start" style="fill:#64748b;font-size:9.5px">${metric === 'mw' ? 'Capacity' : 'Systems'}</text>`;
  for (let v = 0; v <= ymax; v += yStep) {
    const lbl = metric === 'mw' ? (v === 0 ? '0' : v >= 1000 ? nf1.format(v / 1000) + (dc ? ' GWp' : ' GW') : v + '') : String(v);
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${lbl}</text>`;
  }
  agg.forEach((a, i) => {
    let acc = 0;
    const x = L + i * bw + 4, w = Math.max(6, bw - 8);
    regs.forEach(([r, col]) => {
      const v = a[r]; if (!v) return;
      const y1 = Y(acc + v), y0 = Y(acc);
      s += `<rect x="${x.toFixed(1)}" y="${y1.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(0.8, y0 - y1).toFixed(1)}" fill="${col}"><title>${a.y === 2017 ? '≤2017' : a.y} · ${r}: ${metric === 'mw' ? capTxt(v) : nf0.format(v) + ' systems'}</title></rect>`;
      acc += v;
    });
    s += `<text x="${(L + (i + .5) * bw).toFixed(1)}" y="${H - 12}" text-anchor="middle">${a.y === 2017 ? '≤17' : String(a.y).slice(2)}</text>`;
  });
  s += `<g transform="translate(${L + 6},14)">` + regs.map(([r, col], i) => `<rect x="${i * 92}" y="-8" width="9" height="9" fill="${col}"/><text x="${i * 92 + 13}" y="1">${r === 'Other' ? 'Rest of world' : r}</text>`).join('') + '</g>';
  el.innerHTML = svgEl(W, H, s, 'New floating PV installations by build year and region');
  const peak = agg.reduce((a, b) => b.tot > a.tot ? b : a, agg[0]);
  $('#buildYearNote').textContent = metric === 'mw'
    ? `${dc ? 'DC-equivalent capacity' : 'Capacity'} completed each year by region. Peak: ${peak.y} (${capTxt(peak.tot)}).`
    : `Systems completed each year by region. Peak: ${peak.y} (${nf0.format(peak.tot)} systems).`;
}

const DEN_YEARS = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025, 2026];
const startYearOf = s => s.bs ? parseInt(s.bs.slice(0, 4), 10) : (s.by ?? null);
let _densityCache = null;
function getDensityCountries() {
  if (_densityCache) return _densityCache;
  const dcDated = S.filter(s => s.capBasis === 'dc' && startYearOf(s) != null && s.den != null && s.den >= 0.3 && s.den <= 3.0);
  const matchYear = (s, y) => { const sy = startYearOf(s); return y === 2017 ? sy <= 2017 : sy === y; };
  const globalBins = DEN_YEARS.map(y => {
    const v = dcDated.filter(s => matchYear(s, y)).map(s => s.den);
    return v.length >= 2 ? { med: median(v), n: v.length } : null;
  });
  const byCn = new Map();
  dcDated.forEach(s => {
    if (!byCn.has(s.cn)) byCn.set(s.cn, []);
    byCn.get(s.cn).push(s);
  });
  const countries = [...byCn.entries()].map(([cn, items]) => {
    const bins = DEN_YEARS.map(y => {
      const v = items.filter(s => matchYear(s, y)).map(s => s.den);
      return v.length >= 2 ? { med: median(v), n: v.length } : null;
    });
    return { cn, short: shortCountry(cn), n: items.length, items, bins };
  }).filter(c => c.n >= 15 && c.bins.filter(Boolean).length >= 3)
    .sort((a, b) => b.n - a.n || a.cn.localeCompare(b.cn));
  _densityCache = { globalBins, countries };
  return _densityCache;
}

const DEN_CN_COLORS = {
  Japan: '#7c3aed', Netherlands: '#1d6fa5', India: '#d97706', 'United States of America': '#0284c7',
  Germany: '#dc2626', China: '#0f766e', France: '#db2777', Taiwan: '#16a34a', Thailand: '#ea580c',
};
const denState = { scope: 'regions', active: null, showGlobal: true };

function densityByYearChart() {
  const el = $('#chartDensityYear');
  if (!el) return;
  const W = 560, H = 270, L = 44, R = 16, B = 34;

  if (denState.scope === 'countries') {
    const Tp = 48;
    const { globalBins, countries } = getDensityCountries();
    if (!countries.length) return;
    if (!denState.active) denState.active = new Set(countries.slice(0, 6).map(c => c.cn));

    const activeCountries = countries.filter(c => denState.active.has(c.cn));
    const vals = [
      ...activeCountries.flatMap(c => c.bins.filter(Boolean).map(b => b.med)),
      ...(denState.showGlobal ? globalBins.filter(Boolean).map(b => b.med) : []),
    ];
    const y0 = vals.length ? Math.max(0.5, Math.floor(Math.min(...vals) * 5) / 5 - 0.1) : 0.7;
    const y1 = vals.length ? Math.ceil(Math.max(...vals) * 5) / 5 + 0.1 : 2.1;
    const X = i => L + (i + .5) / DEN_YEARS.length * (W - L - R);
    const Y = v => Tp + (1 - (v - y0) / (y1 - y0)) * (H - Tp - B);

    let s = `<text x="2" y="14" text-anchor="start" style="fill:#64748b;font-size:9.5px">MWp/ha</text>`;
    for (let i = 0; i <= 4; i++) {
      const v = y0 + (y1 - y0) * i / 4;
      s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${v.toFixed(2)}</text>`;
    }

    const yrTip = y => y === 2017 ? '≤2017' : String(y);
    if (denState.showGlobal) {
      const gPts = globalBins.map((b, i) => b ? [X(i), Y(b.med), b.med, yrTip(DEN_YEARS[i]), b.n] : null).filter(Boolean);
      if (gPts.length > 1) s += `<path d="${gPts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('')}" fill="none" stroke="#64748b" stroke-width="1.5" stroke-dasharray="4 3"/>`;
      gPts.forEach(p => { s += `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="2.5" fill="#64748b"><title>Global (${p[3]}): ${p[2].toFixed(2)} MWp/ha (n=${p[4]})</title></circle>`; });
    }

    const fallbackCols = ['#0f766e', '#1d6fa5', '#7c3aed', '#d97706', '#dc2626', '#0284c7', '#db2777', '#16a34a', '#ea580c'];
    const colOf = (c, idx) => DEN_CN_COLORS[c.cn] || fallbackCols[idx % fallbackCols.length];
    countries.forEach((c, ci) => {
      if (!denState.active.has(c.cn)) return;
      const col = colOf(c, ci);
      const pts = c.bins.map((b, i) => b ? [X(i), Y(b.med), b.med, yrTip(DEN_YEARS[i]), b.n] : null).filter(Boolean);
      if (pts.length > 1) s += `<path d="${pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('')}" fill="none" stroke="${col}" stroke-width="2"/>`;
      pts.forEach(p => { s += `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.4" fill="${col}"><title>${esc(c.short)} (${p[3]}): ${p[2].toFixed(2)} MWp/ha (n=${p[4]})</title></circle>`; });
    });

    DEN_YEARS.forEach((y, i) => { s += `<text x="${X(i).toFixed(1)}" y="${H - 12}" text-anchor="middle">${y === 2017 ? '≤17' : String(y).slice(2)}</text>`; });

    const pillItems = countries.map((c, ci) => ({ key: c.cn, lbl: c.short, col: colOf(c, ci), on: denState.active.has(c.cn), dashed: false }));
    pillItems.push({ key: '__global__', lbl: 'Global', col: '#64748b', on: denState.showGlobal, dashed: true });
    const rowSplit = Math.ceil(pillItems.length / 2);
    [pillItems.slice(0, rowSplit), pillItems.slice(rowSplit)].forEach((row, ri) => {
      let lx = L + 2;
      const py = ri === 0 ? 2 : 23;
      row.forEach(p => {
        const pw = Math.round(22 + p.lbl.length * 5.8);
        const stroke = p.on ? p.col : '#cbd5e1';
        const dash = p.on ? '' : ' stroke-dasharray="2.5 2"';
        const fill = p.on ? 'rgba(29,111,165,.08)' : 'transparent';
        const marker = p.dashed
          ? `<line x1="${lx + 6}" x2="${lx + 15}" y1="${py + 9}" y2="${py + 9}" stroke="${p.on ? p.col : '#94a3b8'}" stroke-width="1.6" stroke-dasharray="3 2"/>`
          : `<circle cx="${lx + 10}" cy="${py + 9}" r="3.3" fill="${p.on ? p.col : '#cbd5e1'}"/>`;
        s += `<g class="den-pill-hit" data-cn="${esc(p.key)}">`
          + `<rect x="${lx}" y="${py}" width="${pw}" height="18" rx="9" fill="${fill}" stroke="${stroke}" stroke-width="1.1"${dash}/>`
          + marker
          + `<text x="${lx + 18}" y="${py + 12.5}" style="font-size:10px;font-weight:${p.on ? '600' : '400'};fill:${p.on ? 'var(--text)' : '#94a3b8'}">${esc(p.lbl)}</text>`
          + `</g>`;
        lx += pw + 6;
      });
    });

    el.innerHTML = svgEl(W, H, s, 'Median confirmed-DC power density by country and construction start year');
    setTxt('#densityYearNote', 'Annual confirmed-DC medians by construction start year (n≥2/yr). Click countries to compare.');
    return;
  }

  const Tp = 26;
  const dcDatedAll = S.filter(s => s.capBasis === 'dc' && startYearOf(s) != null && s.den != null);
  const rows = (CAP.densityByBuildYear || []).filter(r => r.n >= 5).map(r => {
    if (Number.isFinite(r.other_mw_ha)) return r;
    const subOt = dcDatedAll.filter(s => {
      const sy = startYearOf(s);
      return (r.year === 2017 ? sy <= 2017 : sy === r.year) && s.rg !== 'Asia' && s.rg !== 'Europe';
    }).map(s => s.den);
    return { ...r, other_mw_ha: subOt.length ? Math.round(median(subOt) * 100) / 100 : null, n_other: subOt.length };
  });
  if (!rows.length) return;
  const vals = rows.flatMap(r => [r.all_mw_ha, r.asia_mw_ha, r.europe_mw_ha, r.other_mw_ha]).filter(v => Number.isFinite(v));
  const y0 = Math.max(0.6, Math.floor(Math.min(...vals) * 5) / 5 - 0.1), y1 = Math.ceil(Math.max(...vals) * 5) / 5 + 0.1;
  const X = i => L + (i + .5) / rows.length * (W - L - R), Y = v => Tp + (1 - (v - y0) / (y1 - y0)) * (H - Tp - B);
  let s = `<text x="2" y="14" text-anchor="start" style="fill:#64748b;font-size:9.5px">MWp/ha</text>`;
  for (let i = 0; i <= 4; i++) {
    const v = y0 + (y1 - y0) * i / 4;
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${v.toFixed(2)}</text>`;
  }
  const series = [['all_mw_ha', 'Global', '#0f172a', 2.3, 'n'], ['asia_mw_ha', 'Asia', '#0f766e', 1.8, 'n_asia'], ['europe_mw_ha', 'Europe', '#d97706', 1.8, 'n_europe'], ['other_mw_ha', 'Rest of world', '#1d6fa5', 1.8, 'n_other']];
  series.forEach(([k, lbl, col, sw, nk]) => {
    const pts = rows.map((r, i) => Number.isFinite(r[k]) ? [X(i), Y(r[k]), r[k], r.cohort, r[nk]] : null).filter(Boolean);
    if (pts.length > 1) s += `<path d="${pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join('')}" fill="none" stroke="${col}" stroke-width="${sw}"/>`;
    pts.forEach(p => { s += `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.4" fill="${col}"><title>${lbl} (${p[3]}): ${p[2].toFixed(2)} MWp/ha (n=${p[4]})</title></circle>`; });
  });
  rows.forEach((r, i) => { s += `<text x="${X(i).toFixed(1)}" y="${H - 12}" text-anchor="middle">${r.year === 2017 ? '≤17' : String(r.year).slice(2)}</text>`; });
  s += `<g transform="translate(${L + 6},14)">` + series.map(([, lbl, col], i) => `<circle cx="${i * 86 + 5}" cy="-3" r="4" fill="${col}"/><text x="${i * 86 + 14}" y="1">${lbl}</text>`).join('') + '</g>';
  el.innerHTML = svgEl(W, H, s, 'Median areal power density by construction start year');
  setTxt('#densityYearNote', 'Median confirmed-DC power density (MWp/ha) by construction start year.');
}

function initDensityYear() {
  const seg = $('#denScopeSeg'), chartEl = $('#chartDensityYear');
  const { countries } = getDensityCountries();
  denState.active = new Set(countries.slice(0, 6).map(c => c.cn));
  if (seg) {
    seg.addEventListener('click', e => {
      const b = e.target.closest('button[data-v]');
      if (!b || b.dataset.v === denState.scope) return;
      denState.scope = b.dataset.v;
      $$('#denScopeSeg button').forEach(x => x.classList.toggle('on', x === b));
      seg.classList.toggle('is-right', denState.scope === 'countries');
      densityByYearChart();
    });
  }
  if (chartEl) {
    chartEl.addEventListener('click', e => {
      const pill = e.target.closest('.den-pill-hit');
      if (!pill || denState.scope !== 'countries') return;
      const cn = pill.dataset.cn;
      if (cn === '__global__') denState.showGlobal = !denState.showGlobal;
      else if (denState.active.has(cn)) denState.active.delete(cn);
      else denState.active.add(cn);
      densityByYearChart();
    });
  }
  densityByYearChart();
}

function dcAcScenarioChart(ilr = 1.25) {
  const el = $('#dcAcChart'), d = META.dcAc;
  if (!el || !d) { if ($('#dcAcCard')) $('#dcAcCard').hidden = true; return; }
  const dcMW = d.dc.mw, unqMW = d.unqualified.mw, acMW = d.ac.mw, estMW = d.estimated.mw;
  const m = d.model && d.model.byIlr && d.model.byIlr[ilr.toFixed(2)];
  const acUp = m ? m.acUpliftMW : acMW * (ilr - 1);
  const unUp = m ? m.unspecUpliftMW : 0;
  const estUp = m ? m.estDcUpliftMW : 0;

  const dcAdj = dcMW;
  const unqAdj = unqMW + unUp;
  const acAdj = acMW + acUp;
  const estAdj = estMW + estUp;
  const totMW = dcAdj + unqAdj + acAdj + estAdj;

  const untagHa = Math.round(S.reduce((sum, r) => sum + (r.src === 'estimated' && Number.isFinite(r.a) ? r.a : 0), 0));
  const gw = mw => (mw / 1000).toFixed(2);
  const pct = mw => Math.round((mw / totMW) * 100);
  const ilrNum = ilr.toFixed(2);
  const ilrStr = ilrNum + '×';
  const defIlr = d.defaultIlr || 1.25;
  const showCi = Math.abs(ilr - defIlr) < 1e-6 && Array.isArray(d.interval90MW);

  const likelyAcN = m ? m.likelyAcN : 0;
  const likelyAcPct = m && m.likelyAcMwPct != null ? m.likelyAcMwPct : (m ? m.piAcPct : 0);

  const tipDc = `Confirmed DC: ${gw(dcMW)} GWp (${nf0.format(d.dc.n)} systems)\nExplicitly tagged MWp / DC in OpenStreetMap — kept unchanged.`;
  const tipUnqTop = `Unspecified AC/DC: ${gw(unqMW)} GW (${nf0.format(d.unqualified.n)} systems)\nReported as plain MW or kW without an AC or DC label.`;
  const tipAcTop = `Confirmed AC: ${gw(acMW)} GWac (${nf0.format(d.ac.n)} systems)\nExplicitly tagged MWac / AC in OpenStreetMap.`;
  const tipUntag = `No capacity tag: ${nf0.format(d.estimated.n)} systems (${nf0.format(untagHa)} ha)\nMapped from OpenStreetMap array polygons without a capacity tag.`;

  const tipUnqRib = `Mixture adjustment (${ilrStr} DC/AC): ${gw(unqMW)} → ${gw(unqAdj)} GWp (+${nf0.format(unUp)} MWp)\nAreal power density vs. confirmed-DC plants indicates ~${likelyAcN} systems (~${likelyAcPct}% of unspecified MW) are AC-rated and scaled by ${ilrStr}.`;
  const tipAcRib = `AC-to-DC scaling (${ilrStr}): ${gw(acMW)} GWac → ${gw(acAdj)} GWp (+${nf0.format(acUp)} MWp)\nConfirmed AC systems are multiplied directly by ${ilrStr}.`;
  const tipEstRib = `Power-density model (from confirmed DC): ${nf0.format(d.estimated.n)} systems (${nf0.format(untagHa)} ha) → ${gw(estAdj)} GWp\nEstimated from mapped array area using a regional and build-year density model trained on confirmed-DC plants.`;

  const tipDcBot = `Confirmed DC output: ${gw(dcAdj)} GWp (${pct(dcAdj)}% of global total, ${nf0.format(d.dc.n)} systems)\nExplicitly DC-tagged capacity kept unchanged.`;
  const tipUnqBot = `Unspecified AC/DC output (${ilrStr}): ${gw(unqAdj)} GWp (${pct(unqAdj)}% of global total, +${nf0.format(unUp)} MWp)\nEstimated AC fraction scaled by ${ilrStr}, remaining DC fraction kept unchanged.`;
  const tipAcBot = `Confirmed AC output (${ilrStr}): ${gw(acAdj)} GWp (${pct(acAdj)}% of global total, +${nf0.format(acUp)} MWp)\nAll ${nf0.format(d.ac.n)} AC-tagged systems converted to DC-equivalent at ${ilrStr}.`;
  const tipEstBot = `Area-estimated output: ${gw(estAdj)} GWp (${pct(estAdj)}% of global total, ${nf0.format(d.estimated.n)} systems)\nEstimated from ${nf0.format(untagHa)} ha of untagged FPV arrays via the confirmed-DC density model.`;

  const W = 920, H = 278, L = 124, R = 20, maxGW = 14.5;
  const X = mw => L + (mw / 1000 / maxGW) * (W - L - R);

  const yTop = 58, barH = 38, yBot = 154;
  const cyTop = yTop + barH / 2;
  const cyBot = yBot + barH / 2;
  const yRibTop = yTop + barH;
  const yRibBot = yBot;
  const cyMid = (yRibTop + yRibBot) / 2;

  /* Top bar MW coordinates */
  const tx0_dc = 0, tx1_dc = dcMW;
  const tx0_unq = tx1_dc, tx1_unq = tx1_dc + unqMW;
  const tx0_ac = tx1_unq, tx1_ac = tx1_unq + acMW;

  /* Bottom bar MW coordinates */
  const bx0_dc = 0, bx1_dc = dcAdj;
  const bx0_unq = bx1_dc, bx1_unq = bx1_dc + unqAdj;
  const bx0_ac = bx1_unq, bx1_ac = bx1_unq + acAdj;
  const bx0_est = bx1_ac, bx1_est = bx1_ac + estAdj;

  const ribbonPath = (x0t, x1t, yt, x0b, x1b, yb) => {
    const my = ((yt + yb) / 2).toFixed(1);
    return `M${x0t.toFixed(1)},${yt.toFixed(1)} C${x0t.toFixed(1)},${my} ${x0b.toFixed(1)},${my} ${x0b.toFixed(1)},${yb.toFixed(1)} L${x1b.toFixed(1)},${yb.toFixed(1)} C${x1b.toFixed(1)},${my} ${x1t.toFixed(1)},${my} ${x1t.toFixed(1)},${yt.toFixed(1)} Z`;
  };

  let s = '';

  /* Subtle vertical gridlines & baseline */
  for (let g = 0; g <= 14; g += 2) {
    const gx = X(g * 1000).toFixed(1);
    s += `<line x1="${gx}" x2="${gx}" y1="48" y2="236" stroke="var(--line)"/>`;
    s += `<text x="${gx}" y="251" text-anchor="middle">${g}</text>`;
  }
  s += `<line x1="${L}" x2="${X(14000).toFixed(1)}" y1="236" y2="236" stroke="var(--line2)"/>`;
  s += `<text class="dc-axis-lbl" x="${((X(0) + X(14000)) / 2).toFixed(1)}" y="270" text-anchor="middle">Global installed capacity (GWp)</text>`;

  /* Left row labels */
  s += `<text class="dc-row-lbl" x="${L - 14}" y="${cyTop - 3}" text-anchor="end">OpenStreetMap<tspan x="${L - 14}" dy="14">input</tspan></text>`;
  s += `<text class="dc-row-sub" x="${L - 14}" y="${cyMid + 4}" text-anchor="end">Conversion</text>`;
  s += `<text class="dc-row-lbl" x="${L - 14}" y="${cyBot - 3}" text-anchor="end">DC-equivalent<tspan x="${L - 14}" dy="14">output</tspan></text>`;

  /* Smooth cubic-Bezier flow ribbons */
  s += `<path class="dc-rib dc-rib-dc" d="${ribbonPath(X(tx0_dc), X(tx1_dc), yRibTop, X(bx0_dc), X(bx1_dc), yRibBot)}"><title>${esc(tipDc)}</title></path>`;
  s += `<path class="dc-rib dc-rib-unq" d="${ribbonPath(X(tx0_unq), X(tx1_unq), yRibTop, X(bx0_unq), X(bx1_unq), yRibBot)}"><title>${esc(tipUnqRib)}</title></path>`;
  s += `<path class="dc-rib dc-rib-ac" d="${ribbonPath(X(tx0_ac), X(tx1_ac), yRibTop, X(bx0_ac), X(bx1_ac), yRibBot)}"><title>${esc(tipAcRib)}</title></path>`;
  s += `<path class="dc-rib dc-rib-est" d="${ribbonPath(X(bx0_est), X(bx1_est), yRibTop, X(bx0_est), X(bx1_est), yRibBot)}"><title>${esc(tipEstRib)}</title></path>`;

  /* Middle conversion labels */
  s += `<text class="dc-rib-lbl" x="${((X(tx0_dc) + X(tx1_dc)) / 2).toFixed(1)}" y="${cyMid + 3}" text-anchor="middle">Unchanged</text>`;
  const xUnqMid = ((X(tx0_unq) + X(tx1_unq) + X(bx0_unq) + X(bx1_unq)) / 4).toFixed(1);
  s += `<text class="dc-rib-lbl" x="${xUnqMid}" y="${cyMid - 2}" text-anchor="middle">If likely AC:<tspan x="${xUnqMid}" dy="12">× ${ilrNum}</tspan></text>`;
  const xAcMid = ((X(tx0_ac) + X(tx1_ac) + X(bx0_ac) + X(bx1_ac)) / 4).toFixed(1);
  s += `<text class="dc-rib-lbl dc-rib-lbl-ac" x="${xAcMid}" y="${cyMid + 3}" text-anchor="middle">× ${ilrNum}</text>`;
  const xEstMid = ((X(bx0_est) + X(bx1_est)) / 2).toFixed(1);
  s += `<text class="dc-rib-lbl dc-rib-lbl-est" x="${xEstMid}" y="${cyMid - 2}" text-anchor="middle">Power-density model<tspan x="${xEstMid}" dy="12">(from confirmed DC)</tspan></text>`;

  /* Top bar: OpenStreetMap input */
  s += `<rect class="dc-seg dc-seg-dc" x="${X(tx0_dc).toFixed(1)}" y="${yTop}" width="${(X(tx1_dc) - X(tx0_dc)).toFixed(1)}" height="${barH}" rx="2"><title>${esc(tipDc)}</title></rect>`;
  s += `<rect class="dc-seg dc-seg-unq" x="${X(tx0_unq).toFixed(1)}" y="${yTop}" width="${(X(tx1_unq) - X(tx0_unq)).toFixed(1)}" height="${barH}"><title>${esc(tipUnqTop)}</title></rect>`;
  s += `<rect class="dc-seg dc-seg-ac" x="${X(tx0_ac).toFixed(1)}" y="${yTop}" width="${(X(tx1_ac) - X(tx0_ac)).toFixed(1)}" height="${barH}" rx="2"><title>${esc(tipAcTop)}</title></rect>`;

  /* Dashed untagged placeholder aligned with area-estimated segment */
  const estW = X(bx1_est) - X(bx0_est);
  s += `<rect class="dc-seg dc-seg-untagged" x="${X(bx0_est).toFixed(1)}" y="${yTop}" width="${estW.toFixed(1)}" height="${barH}" rx="3"><title>${esc(tipUntag)}</title></rect>`;
  s += `<text class="dc-untag-lbl" x="${xEstMid}" y="${cyTop - 3}" text-anchor="middle">No capacity tag<tspan x="${xEstMid}" dy="13">${nf0.format(d.estimated.n)} systems (${nf0.format(untagHa)} ha)</tspan></text>`;

  /* Confirmed DC label inside top bar */
  const xDcTopMid = ((X(tx0_dc) + X(tx1_dc)) / 2).toFixed(1);
  s += `<text class="dc-in-light" x="${xDcTopMid}" y="${cyTop - 3}" text-anchor="middle">Confirmed DC<tspan x="${xDcTopMid}" dy="14">${gw(dcMW)} GWp (n = ${nf0.format(d.dc.n)})</tspan></text>`;

  /* Top bar brackets above Unspecified AC/DC and Confirmed AC */
  const ytBase = 53, ytTip = 46, ytStem = 37;
  const xUnqTopL = X(tx0_unq) + 1.5, xUnqTopR = X(tx1_unq) - 1.5, xUnqTopC = (xUnqTopL + xUnqTopR) / 2, xUnqTopLbl = xUnqTopC - 30;
  s += `<path class="dc-brk-unq" d="M${xUnqTopL.toFixed(1)},${ytBase} L${xUnqTopL.toFixed(1)},${ytTip} L${xUnqTopR.toFixed(1)},${ytTip} L${xUnqTopR.toFixed(1)},${ytBase} M${xUnqTopC.toFixed(1)},${ytTip} L${xUnqTopLbl.toFixed(1)},${ytStem}"/>`;
  s += `<text class="dc-lbl-unq" x="${xUnqTopLbl.toFixed(1)}" y="18" text-anchor="middle">Unspecified AC/DC<tspan x="${xUnqTopLbl.toFixed(1)}" dy="13">${gw(unqMW)} GW (n = ${nf0.format(d.unqualified.n)})</tspan></text>`;

  const xAcTopL = X(tx0_ac) + 1.5, xAcTopR = X(tx1_ac) - 1.5, xAcTopC = (xAcTopL + xAcTopR) / 2, xAcTopLbl = xAcTopC + 42;
  s += `<path class="dc-brk-ac" d="M${xAcTopL.toFixed(1)},${ytBase} L${xAcTopL.toFixed(1)},${ytTip} L${xAcTopR.toFixed(1)},${ytTip} L${xAcTopR.toFixed(1)},${ytBase} M${xAcTopC.toFixed(1)},${ytTip} L${xAcTopLbl.toFixed(1)},${ytStem}"/>`;
  s += `<text class="dc-lbl-ac" x="${xAcTopLbl.toFixed(1)}" y="18" text-anchor="middle">Confirmed AC<tspan x="${xAcTopLbl.toFixed(1)}" dy="13">${gw(acMW)} GWac (n = ${nf0.format(d.ac.n)})</tspan></text>`;

  /* Bottom bar: DC-equivalent output */
  s += `<rect class="dc-seg dc-seg-dc" x="${X(bx0_dc).toFixed(1)}" y="${yBot}" width="${(X(bx1_dc) - X(bx0_dc)).toFixed(1)}" height="${barH}" rx="2"><title>${esc(tipDcBot)}</title></rect>`;
  s += `<rect class="dc-seg dc-seg-unq" x="${X(bx0_unq).toFixed(1)}" y="${yBot}" width="${(X(bx1_unq) - X(bx0_unq)).toFixed(1)}" height="${barH}"><title>${esc(tipUnqBot)}</title></rect>`;
  s += `<rect class="dc-seg dc-seg-ac" x="${X(bx0_ac).toFixed(1)}" y="${yBot}" width="${(X(bx1_ac) - X(bx0_ac)).toFixed(1)}" height="${barH}"><title>${esc(tipAcBot)}</title></rect>`;
  s += `<rect class="dc-seg dc-seg-est" x="${X(bx0_est).toFixed(1)}" y="${yBot}" width="${estW.toFixed(1)}" height="${barH}" rx="2"><title>${esc(tipEstBot)}</title></rect>`;

  /* Bottom bar labels */
  const xDcBotMid = ((X(bx0_dc) + X(bx1_dc)) / 2).toFixed(1);
  s += `<text class="dc-in-light" x="${xDcBotMid}" y="${cyBot + 4}" text-anchor="middle">${gw(dcAdj)} GWp (${pct(dcAdj)}%)</text>`;

  const xUnqBotMid = ((X(bx0_unq) + X(bx1_unq)) / 2).toFixed(1);
  s += `<text class="dc-in-light" x="${xUnqBotMid}" y="${cyBot - 2}" text-anchor="middle" style="font-size:10px">${gw(unqAdj)} GWp<tspan x="${xUnqBotMid}" dy="12">(${pct(unqAdj)}%)</tspan></text>`;

  /* Straight vertical bracket directly below Confirmed AC */
  const ybBase = 197, ybTip = 204, ybStem = 210;
  const xAcBotL = X(bx0_ac) + 1.5, xAcBotR = X(bx1_ac) - 1.5, xAcBotC = ((xAcBotL + xAcBotR) / 2).toFixed(1);
  s += `<path class="dc-brk-ac" d="M${xAcBotL.toFixed(1)},${ybBase} L${xAcBotL.toFixed(1)},${ybTip} L${xAcBotR.toFixed(1)},${ybTip} L${xAcBotR.toFixed(1)},${ybBase} M${xAcBotC},${ybTip} L${xAcBotC},${ybStem}"/>`;
  s += `<text class="dc-lbl-ac" x="${xAcBotC}" y="222" text-anchor="middle">${gw(acAdj)} GWp (${pct(acAdj)}%)</text>`;

  s += `<text class="dc-in-dark" x="${xEstMid}" y="${cyBot + 4}" text-anchor="middle">${gw(estAdj)} GWp (${pct(estAdj)}%)</text>`;

  /* Right-end 90% CI error bar + centered headline total */
  if (showCi) {
    const ciLo = d.interval90MW[0], ciHi = d.interval90MW[1];
    const xLo = X(ciLo), xHi = X(ciHi), xTot = X(totMW);
    const tipCi = `90% confidence interval at ${ilrStr}: ${gw(ciLo)}–${gw(ciHi)} GWp\nBootstrap interval combining density-model uncertainty and AC/DC mixture uncertainty.`;
    s += `<line class="dc-ci-bar" x1="${xLo.toFixed(1)}" x2="${xHi.toFixed(1)}" y1="${cyBot}" y2="${cyBot}"/>`;
    s += `<line class="dc-ci-bar" x1="${xLo.toFixed(1)}" x2="${xLo.toFixed(1)}" y1="${cyBot - 5.5}" y2="${cyBot + 5.5}"/>`;
    s += `<line class="dc-ci-bar" x1="${xHi.toFixed(1)}" x2="${xHi.toFixed(1)}" y1="${cyBot - 5.5}" y2="${cyBot + 5.5}"/>`;
    s += `<rect x="${(xLo - 4).toFixed(1)}" y="${(cyBot - 8).toFixed(1)}" width="${(xHi - xLo + 8).toFixed(1)}" height="16" fill="transparent" style="cursor:pointer"><title>${esc(tipCi)}</title></rect>`;
    s += `<text class="dc-tot-lbl" x="${(xHi + 10).toFixed(1)}" y="${cyBot + 4.5}" text-anchor="start">${gw(totMW)} GWp</text>`;
    s += `<text class="dc-ci-lbl" x="${xTot.toFixed(1)}" y="216" text-anchor="middle">90% CI: ${gw(ciLo)}–${gw(ciHi)}</text>`;
  } else {
    s += `<text class="dc-tot-lbl" x="${(X(totMW) + 10).toFixed(1)}" y="${cyBot + 4.5}" text-anchor="start">${gw(totMW)} GWp</text>`;
  }

  el.innerHTML = svgEl(W, H, s, 'Conversion from raw OpenStreetMap capacity tags to DC-equivalent global capacity');
  setTxt('#dcAcNote', `From raw OpenStreetMap tags to DC-equivalent global capacity at ${ilrStr} DC/AC. Hover any segment or flow for details.`);
}

function buildDurationChart() {
  const el = $('#chartBuildDur'); if (!el) return;
  const firstP = (META.timeline[0] || {}).period;
  const cont = S.filter(s => !s.ms && s.bq != null && s.bh && s.bh !== firstP).map(s => s.bq);
  const msCount = S.filter(s => s.ms).length;
  if (!cont.length) return;
  const buckets = [
    { lbl: '0 Q (≤3 mo)', min: 0, max: 0 }, { lbl: '1 Q', min: 1, max: 1 }, { lbl: '2 Q', min: 2, max: 2 },
    { lbl: '3 Q', min: 3, max: 3 }, { lbl: '4–5 Q', min: 4, max: 5 }, { lbl: '≥6 Q', min: 6, max: 999 },
  ].map(b => ({ ...b, n: cont.filter(d => d >= b.min && d <= b.max).length }));
  if (msCount) buckets.push({ lbl: 'Multi-stage', ms: true, n: msCount });
  const W = 900, H = 195, L = 46, R = 16, Tp = 18, B = 32, bw = (W - L - R) / buckets.length;
  const ymax = Math.max(...buckets.map(b => b.n), 1) * 1.15;
  const Y = v => Tp + (1 - v / ymax) * (H - Tp - B);
  let s = `<text x="2" y="11" text-anchor="start" style="fill:#64748b;font-size:9.5px">Systems</text>`;
  for (let i = 0; i <= 3; i++) {
    const v = Math.round(ymax * i / 3);
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="#e2e8f0"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${v}</text>`;
  }
  buckets.forEach((b, i) => {
    const x = L + i * bw + 10, w = Math.max(12, bw - 20), y = Y(b.n);
    const fill = b.ms ? '#0f766e' : '#1d6fa5';
    s += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(2, H - B - y).toFixed(1)}" rx="5" fill="${fill}" opacity=".86" style="pointer-events:none"/>`;
    s += `<rect class="dur-hit" data-i="${i}" x="${(L + i * bw + 2).toFixed(1)}" y="${Tp}" width="${(bw - 4).toFixed(1)}" height="${H - Tp - B}" rx="6" fill="transparent"><title>${b.lbl}: ${nf0.format(b.n)} systems — click to view on map</title></rect>`;
    s += `<text x="${(L + (i + .5) * bw).toFixed(1)}" y="${(y - 5).toFixed(1)}" text-anchor="middle" style="fill:#334155;font-size:10px;pointer-events:none">${b.n}</text>`;
    s += `<text x="${(L + (i + .5) * bw).toFixed(1)}" y="${H - 12}" text-anchor="middle">${b.lbl}</text>`;
  });
  el.innerHTML = svgEl(W, H, s, 'Distribution of construction duration in quarters');
  el.onclick = e => {
    const hit = e.target.closest('.dur-hit'); if (!hit) return;
    const b = buckets[+hit.dataset.i]; if (!b) return;
    clearFilters();
    F.colorBy = 'duration';
    if ($('#colorBy')) $('#colorBy').value = 'duration';
    F.durBucket = b.ms ? { lbl: 'Multi-stage / expanded', ms: true } : { lbl: b.lbl, min: b.min, max: b.max };
    renderLegend();
    closeDetail();
    applyFilters({ fit: true });
    $('#explore').scrollIntoView({ behavior: REDUCED ? 'auto' : 'smooth' });
  };
  $('#buildDurNote').textContent = `Continuous build time across ${nf0.format(cont.length)} systems (median: ${median(cont)} Q), with ${nf0.format(msCount)} multi-stage / expanded systems shown separately. Click any bar to filter on the map.`;
}

function initTimelineExplorer() {
  applyVerifiedEvents(null);
  const largestSys = byId.get('relation_20659850') || [...S].sort((a, b) => b.a - a.a)[0];
  const phasedSys = byId.get('way_818313272') || S.filter(s => s.ms && s.name).sort((a, b) => (capOf(b) || 0) - (capOf(a) || 0))[0];
  const tilayaSys = byId.get('relation_22228952') || S.filter(s => s.by >= 2026 && s.name).sort((a, b) => (capOf(b) || 0) - (capOf(a) || 0))[0];
  const yam = byId.get('way_1211917279') || S.filter(s => s.dip).sort((a, b) => (capOf(b) || 0) - (capOf(a) || 0))[0];

  const byCapDesc = (a, b) => (capOf(b) || 0) - (capOf(a) || 0) || b.a - a.a;
  const withFeaturedFirst = (arr, feat) => {
    const sorted = [...arr].sort(byCapDesc);
    if (!feat) return sorted;
    return [feat, ...sorted.filter(s => s.id !== feat.id)];
  };

  const utilityItems = withFeaturedFirst(S.filter(s => s.bh && (capOf(s) || 0) >= 50), largestSys);
  const phasedItems = withFeaturedFirst(S.filter(s => s.bh && s.ms), phasedSys);
  const recentItems = withFeaturedFirst(S.filter(s => s.bh && (s.by || 0) >= 2026), tilayaSys);
  const damageItems = withFeaturedFirst(S.filter(s => s.dip || s.rem || s.rel), yam);

  tsCategories = [
    largestSys && {
      key: 'utility', featuredId: largestSys.id, tag: 'Utility-scale',
      name: '650 MWp Plant, China',
      desc: `${utilityItems.length} systems ≥ 50 MW`,
      items: utilityItems,
    },
    phasedSys && {
      key: 'phased', featuredId: phasedSys.id, tag: 'Multi-stage / expanded',
      name: 'Zonnepark Tynaarlo, Netherlands',
      desc: `${phasedItems.length} multi-stage or expanded systems`,
      items: phasedItems,
    },
    tilayaSys && {
      key: 'recent', featuredId: tilayaSys.id, tag: 'Recent deployments',
      name: 'Tilaya Project, India',
      desc: `${recentItems.length} systems built in 2026`,
      items: recentItems,
    },
    yam && {
      key: 'damage', featuredId: yam.id, tag: 'Damage & removal',
      name: 'Yamakura Dam, Japan',
      desc: `${damageItems.length} verified damage, removal & relocation events`,
      items: damageItems,
    },
  ].filter(Boolean);

  tsCatMap = new Map(tsCategories.map(c => [c.key, c]));
  tsStoryLabels = new Map([
    largestSys && [largestSys.id, 'Largest plant'],
    phasedSys && [phasedSys.id, 'Zonnepark Tynaarlo'],
    tilayaSys && [tilayaSys.id, 'Tilaya Floating Solar'],
    yam && [yam.id, 'Yamakura Dam'],
  ].filter(Boolean));

  const presetsEl = $('#tsPresets');
  function renderPresetCards() {
    if (!presetsEl) return;
    presetsEl.innerHTML = tsCategories.map(c => `<button type="button" class="story-card${c.key === tsState.cat ? ' on' : ''}" data-cat="${esc(c.key)}"><span class="story-tag">${esc(c.tag)}</span><b>${esc(c.name)}</b><small>${esc(c.desc)}</small></button>`).join('');
  }
  if (presetsEl) {
    renderPresetCards();
    presetsEl.addEventListener('click', e => {
      const b = e.target.closest('button[data-cat]'); if (!b) return;
      setTsCategory(b.dataset.cat);
    });
  }

  /* Once time series load, detect & score radar-confirmed drops (including smaller clean changes) and removals */
  ensureTimeSeries(ts => {
    const byTs = ts && ts.byId;
    if (!byTs) return;
    for (const s of S) {
      s.dip = false; s.dd = null; s.dipQ = null; s.rem = false; s.remQ = null; s.conf = 0;
      const rec = byTs[s.id];
      if (!rec || !rec.u || !rec.f || !rec.s1 || rec.f.length < 6) continue;
      const f = rec.f.map(v => v / 1e4), s1 = rec.s1.map(v => v / 1e4), K = f.length;
      const usual = [...f].sort((a, b) => a - b).slice(-4).reduce((a, b) => a + b, 0) / 4;
      if (usual < Math.max(s.a * 0.40, 0.15)) continue;
      const firstFull = f.findIndex(v => v >= 0.70 * usual);
      if (firstFull < 0) continue;
      const opIdx = [];
      for (let j = firstFull; j < K; j++) if (f[j] >= 0.50 * usual) opIdx.push(j);
      if (opIdx.length < 3) continue;
      const lastHealthy = opIdx[opIdx.length - 1];
      const s1Base = median(opIdx.map(j => s1[j]));
      if (s1Base == null || s1Base < Math.max(s.a * 0.30, 0.10)) continue;

      /* Baseline stability (0..1) from MAD of healthy optical & radar quarters */
      const fOp = opIdx.map(j => f[j] / usual), s1Op = opIdx.map(j => s1[j] / s1Base);
      const fMed = median(fOp), s1Med = median(s1Op);
      const fMad = median(fOp.map(x => Math.abs(x - fMed)));
      const s1Mad = median(s1Op.map(x => Math.abs(x - s1Med)));
      const stab = clamp(1 - 2 * (fMad + s1Mad), 0, 1);
      const sizeS = clamp(Math.log10(Math.max(s.a, 0.1) * 10) / 2.2, 0, 1);

      /* 1. Removal: operating before last 3Q, last 2Q both optical < 15% and radar < 35% of post-build baseline */
      if (firstFull < K - 3 && f[K - 2] < 0.15 * usual && f[K - 1] < 0.15 * usual && s1[K - 2] < 0.35 * s1Base && s1[K - 1] < 0.35 * s1Base) {
        const remQ = Math.min(lastHealthy + 1, K - 1);
        const dur = K - remQ;
        const optD = 1 - (f[K - 1] + f[K - 2]) / (2 * usual);
        const radD = 1 - (s1[K - 1] + s1[K - 2]) / (2 * s1Base);
        s.rem = true;
        s.remQ = remQ;
        s.conf = Math.round(100 * (0.40 * Math.min(optD, radD) + 0.25 * stab + 0.20 * Math.min(1, dur / 4) + 0.15 * sizeS));
        continue;
      }

      /* 2. Mid-life drop (validated multi-quarter >=50% optical & >=30% radar drop) */
      if (lastHealthy > firstFull + 1) {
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
          const optD = 1 - f[minJ] / usual;
          const radD = 1 - s1[minJ] / s1Base;
          let dur = 1;
          for (const d of [-1, 1]) { let k = minJ + d; while (dipJs.includes(k)) { dur++; k += d; } }
          if (dur >= 2 && optD >= 0.50 && !(Math.min(optD, radD) < 0.45 && stab < 0.55)) {
            let startJ = minJ;
            while (dipJs.includes(startJ - 1) && (1 - f[startJ - 1] / usual) >= 0.60 * optD && (1 - s1[startJ - 1] / s1Base) >= 0.60 * radD) startJ--;
            const agree = 1 - Math.abs(optD - radD);
            s.dip = true;
            s.dipQ = startJ;
            s.dd = Math.round(optD * 100);
            s.conf = Math.round(100 * (0.38 * Math.min(optD, radD) + 0.22 * agree + 0.20 * stab + 0.10 * Math.min(1, dur / 3) + 0.10 * sizeS));
          }
        }
      }

      /* 3. Sustained partial damage / rebuild (permanent dual-sensor step-down after a stable plateau) */
      if (!s.dip && K - firstFull >= 6) {
        let best = null;
        for (let t = firstFull + 4; t < K - 1; t++) {
          const preF = f.slice(firstFull, t), postF = f.slice(t);
          const preS1 = s1.slice(firstFull, t), postS1 = s1.slice(t);
          const pfMed = median(preF), qfMed = median(postF);
          const psMed = median(preS1), qsMed = median(postS1);
          if (pfMed < 0.70 * usual || psMed < Math.max(s.a * 0.30, 0.10)) continue;
          const optD = 1 - qfMed / pfMed, radD = 1 - qsMed / psMed;
          if (Math.min(optD, radD) < 0.18 || Math.max(optD, radD) < 0.25) continue;
          const preFMad = median(preF.map(x => Math.abs(x / pfMed - 1)));
          const preS1Mad = median(preS1.map(x => Math.abs(x / psMed - 1)));
          const preStab = clamp(1 - 2 * (preFMad + preS1Mad), 0, 1);
          if (preStab < 0.75) continue;
          let cons = 0;
          for (let j = 0; j < postF.length; j++) if (postF[j] <= 0.85 * pfMed && postS1[j] <= 0.85 * psMed) cons++;
          if (cons / postF.length < 0.75) continue;
          const score = Math.min(optD, radD) + 0.3 * Math.max(optD, radD);
          if (!best || score > best.score) best = { score, t, optD, radD, preStab, dur: postF.length };
        }
        if (best) {
          let startT = best.t;
          const pfMed0 = median(f.slice(firstFull, best.t)), psMed0 = median(s1.slice(firstFull, best.t));
          while (startT > firstFull + 1 && f[startT - 1] <= 0.85 * pfMed0 && s1[startT - 1] <= 0.85 * psMed0) startT--;
          s.dip = true;
          s.dipQ = startT;
          s.dd = Math.round(best.optD * 100);
          s.conf = Math.round(100 * (0.35 * Math.min(best.optD, best.radD) + 0.15 * Math.max(best.optD, best.radD) + 0.25 * best.preStab + 0.15 * Math.min(1, best.dur / 4) + 0.10 * sizeS));
        }
      }
    }
    applyVerifiedEvents(ts.periods);
    const dmgCat = tsCatMap.get('damage');
    if (dmgCat) {
      const sorted = S.filter(s => s.dip || s.rem || s.rel).sort((a, b) => (b.conf || (b.rel ? 95 : 0)) - (a.conf || (a.rel ? 95 : 0)) || (capOf(b) || 0) - (capOf(a) || 0));
      dmgCat.items = yam ? [yam, ...sorted.filter(s => s.id !== yam.id)] : sorted;
      dmgCat.desc = `${dmgCat.items.length} verified damage, removal & relocation events`;
      renderPresetCards();
      if (tsState.cat === 'damage') populateTsSelect(dmgCat, tsState.selId);
    }
  });

  const selEl = $('#tsSystemSelect');
  const stepSys = delta => {
    if (!selEl || selEl.options.length < 2) return;
    const nextIdx = (selEl.selectedIndex + delta + selEl.options.length) % selEl.options.length;
    selEl.selectedIndex = nextIdx;
    const s = byId.get(selEl.value);
    if (s) drawTsInspector(s);
  };
  if (selEl) {
    selEl.addEventListener('change', e => { const s = byId.get(e.target.value); if (s) drawTsInspector(s); });
  }
  $('#tsSysPrev')?.addEventListener('click', () => stepSys(-1));
  $('#tsSysNext')?.addEventListener('click', () => stepSys(1));

  $('#tsOpenMain')?.addEventListener('click', () => { if (tsState.selId) openSystem(tsState.selId); });
  $('#tsChart')?.addEventListener('click', e => {
    const hit = e.target.closest('.ts-q-hit');
    if (!hit) return;
    tsState.selQ = +hit.dataset.q;
    drawTsInspector(byId.get(tsState.selId), true);
  });
  $('#tsQPrev')?.addEventListener('click', () => {
    if (tsState.selQ > 0) { tsState.selQ--; drawTsInspector(byId.get(tsState.selId), true); }
  });
  $('#tsQNext')?.addEventListener('click', () => {
    if (tsState.selQ != null) { tsState.selQ++; drawTsInspector(byId.get(tsState.selId), true); }
  });

  $('#byMetricSeg')?.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]'); if (!b) return;
    $$('#byMetricSeg button').forEach(x => x.classList.toggle('on', x === b));
    tsState.byMetric = b.dataset.v; buildYearChart(tsState.byMetric);
  });

  buildYearChart('mw');
  initDensityYear();
  buildDurationChart();
  if (tsCategories.length) setTsCategory(tsCategories[0].key);
}

/* =====================================================================
   MARKET MOMENTUM VS. WATER-SURFACE SATURATION
   ===================================================================== */
const REG_COL = { Asia: '#0f766e', Europe: '#1d6fa5', 'Middle East': '#c96a1b', 'North America': '#7c3aed', 'South America': '#0284c7', Africa: '#b45309', Oceania: '#64748b' };
const regColor = r => REG_COL[r] || '#64748b';
const shortCountry = c => ({ 'United States of America': 'USA', 'United Kingdom': 'UK', 'South Korea': 'S. Korea', 'Netherlands': 'Netherlands', 'United Arab Emirates': 'UAE' }[c] || c);

function placeLabels(items, bounds) {
  const placed = [];
  const fits = box => box.x0 >= bounds.x0 && box.x1 <= bounds.x1 && box.y0 >= bounds.y0 && box.y1 <= bounds.y1;
  const hits = (a, b) => !(a.x1 + 3 < b.x0 || b.x1 + 3 < a.x0 || a.y1 + 2 < b.y0 || b.y1 + 2 < a.y0);
  const dirs = [
    [1, 0], [-1, 0], [0, -1], [0, 1],
    [1, -0.8], [-1, -0.8], [1, 0.8], [-1, 0.8],
    [1.8, -1.2], [-1.8, -1.2], [1.8, 1.2], [-1.8, 1.2],
    [0, -1.9], [0, 1.9], [2.6, 0], [-2.6, 0],
    [2.4, -2.0], [-2.4, -2.0], [2.4, 2.0], [-2.4, 2.0],
  ];
  return items.map(it => {
    const w = it.text.length * 6.3 + 4, h = 13;
    const pad = (it.r || 6) + 5;
    let best = null, bestScore = Infinity;
    const pref = it.pref ? [it.pref, ...dirs] : dirs;
    for (let k = 0; k < pref.length; k++) {
      const [ux, uy] = pref[k];
      const cx = it.x + ux * (Math.abs(ux) > 1.2 ? pad + 12 : pad);
      const cy = it.y + uy * (Math.abs(uy) > 1.2 ? pad + 8 : pad);
      const anch = ux < -0.25 ? 'end' : ux > 0.25 ? 'start' : 'middle';
      const x0 = anch === 'start' ? cx : anch === 'end' ? cx - w : cx - w / 2;
      const box = { x0, x1: x0 + w, y0: cy - h * 0.72, y1: cy + h * 0.28 };
      let pen = k * 0.6;
      if (!fits(box)) pen += 500;
      for (const p of placed) if (hits(box, p)) pen += 120;
      if (pen < bestScore) { bestScore = pen; best = { ...it, lx: cx, ly: cy + 3, anch, box, dist: Math.hypot(cx - it.x, cy - it.y) }; }
      if (pen < 5) break;
    }
    placed.push(best.box);
    return best;
  });
}

const waterSizeCol = ha => scaleColor((Math.log10(Math.max(ha, 2)) - Math.log10(2)) / (Math.log10(250) - Math.log10(2)), CAP_RAMP);

function momentumQuadrantChart(sinceYear = 2023) {
  const el = $('#chartMomentumQuad'); if (!el) return;
  const dc = S.some(s => s.dc != null), capTxt = dc ? fmtCapDc : fmtCap;

  const byC = new Map();
  S.forEach(s => {
    if (!byC.has(s.cn)) byC.set(s.cn, { cn: s.cn, rg: s.rg, cap: 0, capRecent: 0, n: 0, lakes: new Map() });
    const c = byC.get(s.cn), mw = dcCapOf(s) || 0;
    c.cap += mw; c.n++;
    if (s.by != null && s.by >= sinceYear) c.capRecent += mw;
    if (s.cl === 'lake_or_reservoir' && s.wu && validCoverage(s)) {
      let lk = c.lakes.get(s.wu);
      if (!lk) { lk = { cov: s.cov, mw: 0 }; c.lakes.set(s.wu, lk); }
      lk.mw += mw;
    }
  });
  const items = [...byC.values()].filter(c => c.n >= 10 && c.lakes.size >= 1 && c.cap > 0).map(c => ({
    ...c,
    pctRecent: c.capRecent / c.cap * 100,
    medCov: median([...c.lakes.values()].map(x => x.cov)),
  })).sort((a, b) => b.cap - a.cap);
  if (!items.length) return;

  const W = 900, H = 378, L = 52, R = 26, T = 30, B = 26;
  const xMin = -3, xMax = 104, yMin = -4;
  const yMax = Math.max(60, Math.ceil(Math.max(...items.map(c => c.medCov)) / 20) * 20);
  const X = v => L + (clamp(v, xMin, xMax) - xMin) / (xMax - xMin) * (W - L - R);
  const Y = v => T + (1 - (clamp(v, yMin, yMax) - yMin) / (yMax - yMin)) * (H - T - B);
  const medGlobal = META.coverage?.median ?? 32.3;
  const BLUE = '#1d6fa5';

  let s = '';
  [0, 25, 50, 75, 100].forEach(v => {
    s += `<line x1="${X(v).toFixed(1)}" x2="${X(v).toFixed(1)}" y1="${T}" y2="${H - B}" stroke="var(--line)"/><text x="${X(v).toFixed(1)}" y="${H - B + 16}" text-anchor="middle">${v}%</text>`;
  });
  for (let v = 0; v <= yMax; v += 20) {
    s += `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="var(--line)"/><text x="${L - 7}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end">${v}%</text>`;
  }
  /* Subtle 50% growth divider & global median coverage guide */
  s += `<line x1="${X(50).toFixed(1)}" x2="${X(50).toFixed(1)}" y1="${T}" y2="${H - B}" stroke="#94a3b8" stroke-dasharray="4 4"/>`;
  s += `<line x1="${L}" x2="${W - R}" y1="${Y(medGlobal).toFixed(1)}" y2="${Y(medGlobal).toFixed(1)}" stroke="#94a3b8" stroke-dasharray="4 4"/>`;
  s += `<text class="quad-lbl" x="${L + 6}" y="${T - 10}" style="fill:var(--dim);font-size:10.5px;font-weight:500">← Levelling markets</text>`;
  s += `<text class="quad-lbl" x="${W - R - 6}" y="${T - 10}" text-anchor="end" style="fill:var(--dim);font-size:10.5px;font-weight:500">Accelerating markets →</text>`;
  s += `<text class="quad-lbl" x="${L + 6}" y="${(Y(medGlobal) - 6).toFixed(1)}" style="fill:var(--dim);font-size:10px">global median (${medGlobal.toFixed(0)}%)</text>`;

  const PREF = {
    China: [-1, 0], India: [1, 0.7], Taiwan: [-1, -0.4], Netherlands: [1, 0.4],
    Thailand: [-1, 0.2], France: [1, -0.3], Belgium: [0, -1.2],
    Germany: [0.8, -1.1], Portugal: [-1, -0.7], Indonesia: [-1, -0.6],
    Brazil: [0, -1], 'United Kingdom': [1, 0], Italy: [-1, 0],
    Spain: [1, 0.2], 'United States of America': [-1, 0], Israel: [-1, 0],
    Malaysia: [-1, 0.3], 'South Korea': [-1, 0], Japan: [1, 0],
  };
  const maxCap = items[0].cap;
  const lblReq = [];
  items.forEach((c, i) => {
    const x = X(c.pctRecent), y = Y(c.medCov), r = clamp(4.5 + Math.sqrt(c.cap / maxCap) * 23, 4.5, 27.5);
    const tip = `${c.cn}: ${capTxt(c.cap)} (${c.n} systems)\nAdded since ${sinceYear}: ${Math.round(c.pctRecent)}%\nMedian water coverage: ${c.medCov.toFixed(0)}%`;
    s += `<circle class="nav-country" data-c="${esc(c.cn)}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="${BLUE}" fill-opacity="${i < 10 ? .56 : .34}" stroke="${BLUE}" stroke-opacity=".85" stroke-width="1"><title>${esc(tip)}</title></circle>`;
    lblReq.push({ text: shortCountry(c.cn), x, y, r: r + 1.5, pref: PREF[c.cn] || null });
  });
  placeLabels(lblReq, { x0: L + 4, x1: W - R - 4, y0: T + 6, y1: H - B - 6 }).forEach(p => {
    if (p.dist > p.r + 7) s += `<line x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${p.lx.toFixed(1)}" y2="${(p.ly - 3).toFixed(1)}" stroke="#94a3b8" stroke-width="0.8"/>`;
    s += `<text x="${p.lx.toFixed(1)}" y="${p.ly.toFixed(1)}" text-anchor="${p.anch}" style="fill:var(--text);font-size:10.5px;font-weight:600;pointer-events:none">${esc(p.text)}</text>`;
  });

  s += `<text x="13" y="${(T + H - B) / 2}" transform="rotate(-90 13 ${(T + H - B) / 2})" text-anchor="middle">Median water coverage</text>`;

  el.innerHTML = svgEl(W, H, s, `Market growth since ${sinceYear} versus median water coverage by country`);
  $('#quadNote').textContent = `Bubble size = total ${dc ? 'DC-equivalent ' : ''}capacity. ${items.length} countries with ≥10 systems. Click a bubble to filter the map.`;
  el.onclick = e => { const c = e.target.closest('.nav-country'); if (c) goCountry(c.dataset.c); };
}

/* Cumulative capacity for a single country, rendered into the shared #timeline card */
function niceStep(max, target = 5) {
  const raw = max / target, mag = Math.pow(10, Math.floor(Math.log10(raw))), nrm = raw / mag;
  return (nrm <= 1 ? 1 : nrm <= 2 ? 2 : nrm <= 2.5 ? 2.5 : nrm <= 5 ? 5 : 10) * mag;
}
function countryTimelineChart(cn) {
  const host = $('#timeline'), tip = $('#timelineTip');
  const P = (META.timeline || []).map(t => t.period);
  if (!host || !P.length) return;
  const dc = S.some(s => s.dc != null), capTxt = dc ? fmtCapDc : fmtCap;   // DC-equivalent capacity where the data carries it
  const n = P.length, idx = new Map(P.map((p, i) => [p, i]));
  const pre = META.countryTimelines && META.countryTimelines[cn];
  let tot, rec, sys;
  if (pre && pre.t && pre.t.length === n) {
    tot = pre.t; rec = pre.r; sys = pre.n;
  } else {
    const addT = new Array(n).fill(0), addR = new Array(n).fill(0), addN = new Array(n).fill(0);
    S.forEach(s => {
      if (s.cn !== cn) return;
      const i = !s.bh ? n - 1 : (idx.has(s.bh) ? idx.get(s.bh) : (s.bh < P[0] ? 0 : n - 1));
      addT[i] += dcCapOf(s) || 0; addN[i]++;
      if (s.cap != null) addR[i] += dcCapOf(s) || 0;
    });
    tot = []; rec = []; sys = [];
    for (let i = 0, a = 0, b = 0, c = 0; i < n; i++) { a += addT[i]; b += addR[i]; c += addN[i]; tot.push(a); rec.push(b); sys.push(c); }
  }

  const W = 900, H = 310, L = 52, R = 24, Tp = 34, B = 34;
  const peak = Math.max(...tot, 1), useGW = peak >= 1000, div = useGW ? 1000 : 1;
  const step = niceStep(peak / div), ymax = Math.ceil(peak / div / step) * step;
  const X = i => L + (i + .5) / n * (W - L - R), Y = v => Tp + (1 - v / div / ymax) * (H - Tp - B);
  const dec = step < 1 ? (step < .1 ? 2 : 1) : 0;
  let s = `<defs><linearGradient id="ct-est" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d6fa5" stop-opacity=".24"/><stop offset="1" stop-color="#1d6fa5" stop-opacity=".03"/></linearGradient><linearGradient id="ct-tag" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d97706" stop-opacity=".34"/><stop offset="1" stop-color="#d97706" stop-opacity=".05"/></linearGradient></defs>`;
  for (let v = 0; v <= ymax + 1e-9; v += step) s += `<line x1="${L}" x2="${W - R}" y1="${Y(v * div)}" y2="${Y(v * div)}" stroke="#e2e8f0"/><text x="${L - 8}" y="${Y(v * div) + 4}" text-anchor="end">${v.toFixed(dec)}</text>`;
  P.forEach((p, i) => { if (p.endsWith('Q1') || p.endsWith('H1')) s += `<text x="${X(i)}" y="${H - 10}" text-anchor="middle">${p.slice(0, 4)}</text>`; });
  const top = arr => arr.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join('');
  const base = `L${X(n - 1).toFixed(1)},${Y(0).toFixed(1)}L${X(0).toFixed(1)},${Y(0).toFixed(1)}Z`;
  s += `<path d="${top(tot)}${base}" fill="url(#ct-est)"/><path d="${top(tot)}" fill="none" stroke="#1d6fa5" stroke-width="2"/>`;
  s += `<path d="${top(rec)}${base}" fill="url(#ct-tag)"/><path d="${top(rec)}" fill="none" stroke="#c96a1b" stroke-width="2"/>`;
  s += `<line class="ct-cursor" x1="0" x2="0" y1="${Tp}" y2="${H - B}" stroke="#94a3b8" stroke-dasharray="3 3" visibility="hidden" pointer-events="none"/>`;
  s += `<circle class="ct-dot" r="4" fill="#ffffff" stroke="#1d6fa5" stroke-width="2" visibility="hidden" pointer-events="none"/>`;
  s += `<circle class="ct-dot-rec" r="3.5" fill="#ffffff" stroke="#c96a1b" stroke-width="1.8" visibility="hidden" pointer-events="none"/>`;
  const bw = (W - L - R) / n;
  P.forEach((p, i) => s += `<rect class="tl-hit" data-i="${i}" x="${(X(i) - bw / 2).toFixed(1)}" y="${Tp}" width="${bw.toFixed(1)}" height="${H - Tp - B}" fill="transparent"/>`);
  s += `<text x="${L - 8}" y="${Tp - 14}" text-anchor="end">${useGW ? (dc ? 'GWp' : 'GW') : (dc ? 'MWp' : 'MW')}</text><text x="${X(n - 1)}" y="${Y(tot[n - 1]) - 12}" text-anchor="end" style="fill:var(--text);font-weight:600">${capTxt(tot[n - 1])}</text>`;
  s += `<g transform="translate(${L + 8},${Tp - 22})"><circle r="4.5" cx="5" cy="0" fill="#c96a1b"/><text x="15" y="4">Recorded capacity</text><circle r="4.5" cx="144" cy="0" fill="#1d6fa5"/><text x="154" y="4">Estimated capacity</text></g>`;
  host.innerHTML = svgEl(W, H, s, `Cumulative floating PV capacity in ${cn}`);

  const svg = host.querySelector('svg'), cur = svg && svg.querySelector('.ct-cursor'), dot = svg && svg.querySelector('.ct-dot'), dRec = svg && svg.querySelector('.ct-dot-rec');
  const hide = () => { if (tip) tip.hidden = true; cur && cur.setAttribute('visibility', 'hidden'); dot && dot.setAttribute('visibility', 'hidden'); dRec && dRec.setAttribute('visibility', 'hidden'); };
  host.onmouseleave = hide;
  host.onmousemove = e => {
    const hit = e.target.closest && e.target.closest('.tl-hit');
    if (!hit || !tip) { hide(); return; }
    const i = +hit.dataset.i;
    cur.setAttribute('x1', X(i)); cur.setAttribute('x2', X(i)); cur.setAttribute('visibility', 'visible');
    dot.setAttribute('cx', X(i)); dot.setAttribute('cy', Y(tot[i])); dot.setAttribute('visibility', 'visible');
    dRec.setAttribute('cx', X(i)); dRec.setAttribute('cy', Y(rec[i])); dRec.setAttribute('visibility', 'visible');
    tip.innerHTML = `<b>${fmtHalf(P[i])}</b><span>Total: <strong>${capTxt(tot[i])}</strong></span><span>Recorded: <em>${capTxt(rec[i])}</em></span><span>${nf0.format(sys[i])} systems complete</span>`;
    tip.hidden = false;
    const box = host.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
    tip.style.left = clamp(x + 14, 6, Math.max(6, box.width - tip.offsetWidth - 6)) + 'px';
    tip.style.top = clamp(y - tip.offsetHeight - 10, 6, Math.max(6, box.height - tip.offsetHeight - 6)) + 'px';
  };
  $('#timelineTitle').textContent = `Cumulative ${dc ? 'DC-equivalent ' : ''}capacity, ${fmtHalf(P[0])} – ${fmtHalf(P[n - 1])}`;
  $('#timelineNote').textContent = `${cn} · ${nf0.format(sys[n - 1])} systems · ${capTxt(tot[n - 1])} (${capTxt(rec[n - 1])} recorded)`;
}
function initCountryTimeline() {
  const seg = $('#tlScopeSeg'), sel = $('#countryTimelineSel');
  if (!seg || !sel) return;
  const tot = new Map();
  const capTxt = S.some(s => s.dc != null) ? fmtCapDc : fmtCap;     // DC-equivalent capacity where the data carries it
  S.forEach(s => { tot.set(s.cn, (tot.get(s.cn) || 0) + (dcCapOf(s) || 0)); });
  const list = [...tot].filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]);
  if (!list.length) return;
  sel.innerHTML = list.map(([c, v]) => `<option value="${esc(c)}">${esc(c)} · ${capTxt(v)}</option>`).join('');
  sel.value = list[0][0];

  let scope = 'global';
  const render = () => {
    if (scope === 'national') countryTimelineChart(sel.value);
    else timelineChart();
  };
  seg.addEventListener('click', e => {
    const b = e.target.closest('button[data-v]');
    if (!b || b.dataset.v === scope) return;
    scope = b.dataset.v;
    $$('#tlScopeSeg button').forEach(x => x.classList.toggle('on', x === b));
    seg.classList.toggle('is-right', scope === 'national');
    sel.classList.toggle('is-hidden', scope !== 'national');
    render();
  });
  sel.addEventListener('change', () => { if (scope === 'national') countryTimelineChart(sel.value); });
}

function initQuadrantChart() {
  const sel = $('#quadYearSel');
  const yr = sel ? parseInt(sel.value, 10) || 2023 : 2023;
  momentumQuadrantChart(yr);
  sel?.addEventListener('change', () => momentumQuadrantChart(parseInt(sel.value, 10) || 2023));
}

/* =====================================================================
   THEME (Light / Dark)
   ===================================================================== */
function setTheme(mode, syncMap = true) {
  const dark = mode === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $$('#themeSeg button').forEach(b => b.classList.toggle('on', b.dataset.theme === (dark ? 'dark' : 'light')));
  try { localStorage.setItem('fpv_atlas_theme', dark ? 'dark' : 'light'); } catch {}
  if (syncMap && curBase !== 'sat') setBase(dark ? 'dark' : 'light');
}
$('#themeSeg')?.addEventListener('click', e => {
  const b = e.target.closest('button[data-theme]');
  if (b) setTheme(b.dataset.theme, true);
});
const savedTheme = (() => { try { return localStorage.getItem('fpv_atlas_theme'); } catch { return null; } })();

/* =====================================================================
   INIT
   ===================================================================== */
updateCapScale(S);
setBase(savedTheme === 'dark' ? 'dark' : 'light');
setTheme(savedTheme === 'dark' ? 'dark' : 'light', false);
renderLegend();
applyFilters();
initTimelineExplorer();
initQuadrantChart();
initCountryTimeline();
requestAnimationFrame(() => homeView(true));
(function route() {
  const c = location.hash.match(/^#c=(.+)$/);
  if (c) { const name = decodeURIComponent(c[1]); if (countries.includes(name)) setTimeout(() => { $('#explore').scrollIntoView({ behavior: 'auto' }); F.country = name; applyFilters({ fit: true }); }, 250); }
  const m = location.hash.match(/^#s=(.+)$/);
  if (m) { const s = byId.get(decodeURIComponent(m[1])); if (s) setTimeout(() => { $('#explore').scrollIntoView({ behavior: 'auto' }); select(s, { fly: true }); }, 250); }
})();
(function reveal() {
  const els = $$('.section-head, .card, .steps li, .dl-card');
  els.forEach(e => e.classList.add('reveal'));
  if (!('IntersectionObserver' in window)) { els.forEach(e => e.classList.add('in')); return; }
  const io = new IntersectionObserver(es => es.forEach(en => { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } }), { threshold: .06 });
  els.forEach(e => io.observe(e));
})();

(function initInstantChartTips() {
  const tip = document.createElement('div');
  tip.className = 'svg-tip';
  tip.hidden = true;
  document.body.appendChild(tip);
  let pinned = false, curText = '';

  const getTip = el => {
    if (!el || !el.closest) return null;
    const target = el.closest('svg rect, svg circle, svg path, svg polygon, svg line');
    if (!target || target.classList.contains('tl-hit') || target.closest('.den-pill-hit')) return null;
    if (target.dataset.tip) return { target, text: target.dataset.tip };
    const tEl = target.querySelector(':scope > title');
    if (!tEl || !tEl.textContent.trim()) return null;
    const text = tEl.textContent.trim();
    target.dataset.tip = text;
    tEl.remove();
    return { target, text };
  };

  const place = (x, y) => {
    const pad = 12, w = tip.offsetWidth || 200, h = tip.offsetHeight || 40;
    const left = x + pad + w > window.innerWidth - 8 ? Math.max(8, x - w - pad) : x + pad;
    const top = y - h - pad < 8 ? Math.min(window.innerHeight - h - 8, y + pad) : y - h - pad;
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  };

  const show = (text, x, y, pin, actionHint) => {
    curText = text;
    pinned = !!pin;
    tip.classList.toggle('pinned', pinned);
    tip.innerHTML = `<div class="svg-tip-txt">${esc(text)}</div>` + (pinned
      ? `<div class="svg-tip-bar"><span>Pinned · select or copy</span><span style="display:flex;gap:4px"><button type="button" class="svg-tip-copy">Copy</button><button type="button" class="svg-tip-close" aria-label="Close">×</button></span></div>`
      : actionHint ? `<div class="svg-tip-bar"><span>${actionHint}</span></div>` : '');
    tip.hidden = false;
    place(x, y);
  };

  document.addEventListener('mousemove', e => {
    if (pinned) return;
    const hit = getTip(e.target);
    if (!hit) { tip.hidden = true; return; }
    const cl = hit.target.classList;
    const hint = cl.contains('dur-hit') ? 'Click bar to show systems on map'
      : cl.contains('ts-q-hit') ? 'Click quarter to select for Copernicus'
      : cl.contains('nav-country') ? 'Click to filter map to this country'
      : 'Click datapoint to pin & copy';
    show(hit.text, e.clientX, e.clientY, false, hint);
  });

  document.addEventListener('click', e => {
    if (tip.contains(e.target)) {
      if (e.target.closest('.svg-tip-copy')) {
        navigator.clipboard?.writeText(curText);
        const b = e.target.closest('.svg-tip-copy');
        b.textContent = 'Copied ✓';
        setTimeout(() => { if (b) b.textContent = 'Copy'; }, 1200);
      } else if (e.target.closest('.svg-tip-close')) {
        pinned = false; tip.hidden = true;
      }
      return;
    }
    const hit = getTip(e.target);
    const isAction = hit && ['ts-q-hit', 'dur-hit', 'nav-country'].some(c => hit.target.classList.contains(c));
    if (hit && !isAction) {
      show(hit.text, e.clientX, e.clientY, true);
    } else if (pinned) {
      pinned = false; tip.hidden = true;
    }
  });

  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && pinned) { pinned = false; tip.hidden = true; }
  });
})();

window.FPVApp = { map, select, F, applyFilters, setBase, setPolygons, get showPolygons() { return showPolygons; }, openTimelineSystem, tsState, setWaterCountry: c => window.__setWaterCountry?.(c), get selected() { return selected; } };
})();
