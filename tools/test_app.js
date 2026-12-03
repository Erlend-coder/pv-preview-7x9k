/* Offline logic/interaction regression test. Simulated DOM; not a Chromium rendering test. */
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const root = path.resolve(__dirname, '..');
const elements = new Map(), frames = [], timers = [], blobs = [];
const context2d = new Proxy({}, {get: (obj,key) => key==='createRadialGradient' ? () => ({addColorStop(){}}) : (obj[key] || (()=>{})), set:(obj,key,value)=>(obj[key]=value,true)});
class Element {
  constructor(selector='') {this.selector=selector;this.hidden=false;this.value='';this.checked=false;this.textContent='';this.innerHTML='';this.dataset={};this.style={};this.events={};this.className='';this.children=[];this.classList={add(){},remove(){},toggle(){return true;}};this.offsetWidth=180;this.offsetHeight=70;}
  querySelector(s){return get(s);}
  querySelectorAll(){return [];}
  getContext(){return context2d;}
  getBoundingClientRect(){return {width:1400,height:700,left:0,top:0};}
  addEventListener(name,f){this.events[name]=f;}
  setAttribute(){}
  appendChild(e){this.children.push(e);if(e.src){vm.runInContext(fs.readFileSync(path.join(root,e.src),'utf8'),sandbox);Promise.resolve().then(()=>e.onload());}}
  scrollIntoView(){}
  focus(){}
  setPointerCapture(){}
  releasePointerCapture(){}
  click(){if(this.download)download=this.download;}
}
function get(s){if(!elements.has(s))elements.set(s,new Element(s));return elements.get(s);}
const location={hash:'',href:'http://127.0.0.1:8000/'};
let sandbox, download;
const win={SITE_CONFIG:{},FPV_SYSTEMS:[],matchMedia:()=>({matches:true}),innerWidth:1400,devicePixelRatio:1,addEventListener(){}};
const document={querySelector:get,querySelectorAll:()=>[],createElement:()=>new Element(),head:new Element(),documentElement:new Element(),body:new Element()};
sandbox=vm.createContext({window:win,document,location,history:{replaceState(a,b,h){location.hash=h;}},navigator:{clipboard:{writeText:()=>Promise.resolve()}},performance:{now:()=>0},requestAnimationFrame:f=>(frames.push(f),frames.length),cancelAnimationFrame(){},setTimeout:f=>(timers.push(f),timers.length),clearTimeout(){},Image:class{},ResizeObserver:class{observe(){}},IntersectionObserver:class{observe(){}unobserve(){}},Intl,Map,Set,Float64Array,Uint8Array,URL:{createObjectURL:b=>(blobs.push(b),'blob:filtered'),revokeObjectURL(){}},Blob,console});
function run(file){vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),sandbox,{filename:file});}
function flushFrames(){for(let i=0;frames.length&&i<100;i++)frames.shift()(2000);assert.equal(frames.length,0);}
function event(sel,name,extra={}){const e=get(sel);assert(e.events[name],sel+' '+name);e.events[name]({target:e,currentTarget:e,...extra});}
const count=(sel,re)=>(get(sel).innerHTML.match(re)||[]).length;
(async()=>{
 run('assets/config.js');run('data/systems.js');run('assets/app.js');
 await Promise.resolve();await Promise.resolve();flushFrames();
 const app=win.FPVApp,S=win.FPV_SYSTEMS,M=win.FPV_META;
 const nTagged=S.filter(s=>s.src==='tagged').length,nEstimated=S.filter(s=>s.src==='estimated').length,nBuilt=S.filter(s=>s.bh).length;
 assert.equal(S.length,1508);assert.equal(M.capN,nTagged);assert.equal(M.estN,nEstimated);assert.equal(nTagged+nEstimated,1508);
 assert(S.filter(s=>s.src==='estimated').every(s=>s.cap==null&&s.est>0&&s.den>0));assert(S.filter(s=>s.src==='tagged').every(s=>s.est==null&&s.cap>0));
 assert.equal(app.F.rows.length,1508);
 assert(get('#kpis').innerHTML.includes('Capacity, tagged + estimated'));
 assert(get('#historicalNote').textContent.includes('6.37 GW')&&get('#historicalNote').textContent.includes('399 systems')&&get('#historicalNote').textContent.includes('5.24 GW'));
 assert(get('#capNote').textContent.startsWith('Tagged capacity plus the estimates'));assert(get('#chartCap').innerHTML.includes('China'));
 assert.equal(count('#chartCap',/<i class="est"/g),10);                                   // stacked: every bar has an estimated part
 event('#capSeg','click',{target:{closest:()=>({dataset:{v:'tagged'}})}});assert(get('#capNote').textContent.startsWith('Only the capacities tagged'));assert.equal(count('#chartCap',/<i class="est"/g),0);
 event('#capSeg','click',{target:{closest:()=>({dataset:{v:'estimated'}})}});assert(get('#capNote').textContent.startsWith('Only the estimates'));
 assert(get('#histNote').textContent.includes('1,385 distinct'));assert(!get('#histNote').textContent.includes('excluded'));
 assert.equal(count('#scatter',/class="pt"/g),1385);
 assert(get('#datasetNote').textContent.includes('1,506 of 1,508'));assert(get('#datasetNote').textContent.includes('184 via live OpenStreetMap'));
 assert(get('#donut').innerHTML.includes('99.9%'));
 const histCounts=[...get('#hist').innerHTML.matchAll(/<title>[^<]*: (\d+) water bodies<\/title>/g)].map(m=>+m[1]);
 assert.equal(histCounts.length,10);assert.equal(histCounts.reduce((a,b)=>a+b,0),1385);
 /* new charts: quarterly timeline, area vs capacity, capacity by region, timeline explorer */
 assert(get('#timelineTitle').textContent.includes('Capacity timeline, 2017 Q1 – 2026 Q4'));assert.equal(count('#timeline',/<circle [^>]*r="3.5"/g),40);                  // one point per quarter
 assert(get('#chartBuildYear').innerHTML.includes('<rect'));assert(get('#chartDensityYear').innerHTML.includes('<path'));assert(get('#chartBuildDur').innerHTML.includes('<rect'));
 assert(get('#tsChart').innerHTML.includes('<polyline')&&get('#tsInspTitle').textContent.includes('Yamakura'));
 assert.equal(count('#areaCap',/class="pt"/g),1508);assert(get('#areaCap').innerHTML.includes('Density model'));assert(get('#chartRegion').innerHTML.includes('Asia'));
 assert.equal(get('#growthTitle').textContent,'Growth of floating PV, 2017–2024');assert(get('#growthNote').textContent.includes('of the SERIS'));
 assert(get('#growth').innerHTML.includes('<circle'));assert(!('growth' in win.SITE_CONFIG)&&!('estimate' in win.SITE_CONFIG));   // paper figures are gone from the config
 get('#country').value='Taiwan';event('#country','change');assert(app.F.rows.length>0&&app.F.rows.every(s=>s.cn==='Taiwan'));flushFrames();
 event('#resetBtn','click');assert.equal(app.F.rows.length,1508);flushFrames();
 event('#chips','click',{target:{closest:()=>({dataset:{k:'lake_or_reservoir'}})}});assert.equal(app.F.rows.length,41);
 event('#chips','click',{target:{closest:()=>({dataset:{k:'lake_or_reservoir'}})}});assert.equal(app.F.rows.length,1508);
 /* capacity filter replaces the old "only with recorded capacity" switch */
 assert(get('#capSrc').innerHTML.includes(`Estimated (${nEstimated.toLocaleString('en-US')})`));
 get('#capSrc').value='tagged';event('#capSrc','change');assert.equal(app.F.rows.length,nTagged);assert(get('#listCount').textContent.startsWith('Tagged in OSM'));
 get('#capSrc').value='estimated';event('#capSrc','change');assert.equal(app.F.rows.length,nEstimated);assert(app.F.rows.every(s=>s.src==='estimated'));
 get('#capSrc').value='all';event('#capSrc','change');assert.equal(app.F.rows.length,1508);
 event('#resetBtn','click');app.F.q='ZZZ_NO_MATCH_8472';app.applyFilters();assert.equal(app.F.rows.length,0);assert(get('#list').innerHTML.includes('No systems'));
 event('#resetBtn','click');
 const multi=S.find(s=>s.cl==='lake_or_reservoir'&&s.mb>2);app.select(multi,{fly:false});
 await Promise.resolve();await Promise.resolve();flushFrames();
 assert(get('#detail').innerHTML.includes('merged'));assert(get('#detail').innerHTML.includes('Matched in'));assert(!get('#detail').innerHTML.includes('Outline note'));
 const set=win.FPV_WATER_SETS[win.FPV_WATER_OF[multi.id]];assert.equal(set.length,multi.mb);
 assert(S.filter(s=>!['ocean','unmatched'].includes(s.cl)).every(s=>win.FPV_WATER_OF[s.id]));
 const shared=S.find(s=>s.n>1&&s.cl==='lake_or_reservoir');app.select(shared,{fly:false});assert(get('#detail').innerHTML.includes(`all ${shared.n} systems combined`));
 app.F.q=shared.id;app.applyFilters();assert.equal(app.F.rows.length,1);app.select(shared,{fly:false});assert(get('#detail').innerHTML.includes(`all ${shared.n} systems combined`));
 event('#csvBtn','click');assert.equal(download,'fpv_systems_filtered.csv');const csv=await blobs.at(-1).text();assert(csv.includes('capacity_source,recorded_capacity_mw,estimated_capacity_mw'));assert(csv.includes(shared.id));assert.equal(csv.trim().split('\n').length,2);
 event('#resetBtn','click');
 /* single-hit search auto-selects the matching system and clears stale selection */
 const hit1=S.find(s=>s.name&&s.id!==shared.id);
 app.select(shared,{fly:false});assert.equal(app.selected,shared);
 app.F.q=hit1.id;app.applyFilters({fit:true});assert.equal(app.F.rows.length,1);assert.equal(app.selected,hit1);assert.equal(get('#detail').hidden,false);
 app.F.q='ZZZ_NO_MATCH_8472';app.applyFilters({fit:true});assert.equal(app.F.rows.length,0);assert.equal(app.selected,null);assert.equal(get('#detail').hidden,true);
 event('#resetBtn','click');
 /* the details of an estimated and of a tagged system */
 const est=S.find(s=>s.src==='estimated'&&s.bh&&s.basis==='build year');app.select(est,{fly:false});let d=get('#detail').innerHTML;
 assert(d.includes('≈ ')&&d.includes('estimated')&&d.includes('Estimate')&&d.includes(fmtOf(est.bh))&&d.includes('Sentinel-2')&&d.includes(`built in ${est.by}`));
 const tag=S.find(s=>s.src==='tagged'&&s.ct&&s.bh);app.select(tag,{fly:false});d=get('#detail').innerHTML;
 assert(!d.includes('≈ ')&&d.includes('OSM tag')&&d.includes('Sentinel-2'));
 assert(S.filter(s=>s.src==='tagged').every(s=>s.ct));                        // every tagged capacity is shown with the OSM tag it comes from
 const unseen=S.find(s=>s.nd&&s.src==='tagged');app.select(unseen,{fly:false});assert(get('#detail').innerHTML.includes('not detected by Sentinel-2'));
 const untimed=S.find(s=>!s.bh&&!s.nd);app.select(untimed,{fly:false});assert(get('#detail').innerHTML.includes('not in the Sentinel-2 timing run'));
 const floats=S.find(s=>s.fp==='floaters');app.select(floats,{fly:false});assert(get('#detail').innerHTML.includes('floaters'));
 /* quality lists */
 event('#qa','click',{target:{closest:()=>({dataset:{i:'0'}})}});assert.equal(app.F.rows.length,2);
 const um=app.F.rows[0];app.select(um,{fly:false});assert(get('#detail').innerHTML.includes('Why unmatched'));assert(get('#detail').innerHTML.includes('Nearest mapped water'));
 event('#resetBtn','click');event('#qa','click',{target:{closest:()=>({dataset:{i:'1'}})}});assert.equal(app.F.rows.length,2);
 event('#resetBtn','click');event('#qa','click',{target:{closest:()=>({dataset:{i:'5'}})}});assert.equal(app.F.rows.length,20);assert(app.F.rows.every(s=>s.nd&&!s.bh));
 event('#resetBtn','click');
 /* colour modes and legends */
 get('#colorBy').value='year';event('#colorBy','change');assert.equal(get('#legend').hidden,false);assert(get('#legend').innerHTML.includes('2026'));mapColour();
 get('#colorBy').value='capacity';event('#colorBy','change');assert.equal(get('#legend').hidden,false);assert(get('#legend').innerHTML.includes('650 MW'));mapColour();
 get('#colorBy').value='source';event('#colorBy','change');assert(get('#legend').innerHTML.includes('Estimated'));mapColour();
 get('#colorBy').value='class';event('#colorBy','change');assert.equal(get('#legend').hidden,true);
 function mapColour(){app.map.drawOverlay(context2d,app.map);flushFrames();}
 /* table */
 assert(get('#tbl thead').innerHTML.includes('Capacity source'));assert(get('#tbl tbody').innerHTML.includes('estimate')||get('#tbl tbody').innerHTML.includes('OSM tag'));
 const ocean=S.find(s=>s.cl==='ocean');app.select(ocean,{fly:false});assert(get('#detail').innerHTML.includes('no coverage ratio for sea sites'));assert(get('#detail').innerHTML.includes('Distance to shore'));
 const off=S.find(s=>s.cm&&s.cm.startsWith('nearest_land'));app.select(off,{fly:false});assert(get('#detail').innerHTML.includes('Country note'));
 app.setBase('sat');assert(app.map.layers[0].url.includes('World_Imagery'));app.setBase('street');assert(app.map.layers[0].url.includes('World_Street_Map'));app.setBase('dark');flushFrames();
 console.log('PASS: offline simulated-DOM app: 1,508 systems with tagged or estimated capacity, capacity headline, stacked capacity by country and its views, half-year timeline, area vs capacity, capacity by region, annual growth against SERIS, country/class/capacity-source/empty filters, colour modes and legends, lazy geometry and water outlines, merged water sets, tagged/estimated/never-detected details, filtered CSV, QA lists, ocean/offshore details and basemap switching. Not browser/rendering QA.');
})().catch(e=>{console.error(e);process.exitCode=1;});
function fmtOf(h){return h.slice(0,4)+' '+h.slice(4);}
