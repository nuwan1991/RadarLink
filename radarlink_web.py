#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Web pages served by radarlink_server: live view, settings, about & help, control."""
import html

import radarlink_about as about

E = html.escape

_FOOT = (f'<div class="foot">{E(about.CREDIT)} &middot; v{E(about.VERSION)} &middot; '
         f'{E(about.COPYRIGHT)}</div>')
_NAV = ('<a href="/">live view</a> &middot; <a href="/settings">settings</a> &middot; '
        '<a href="/control">control</a> &middot; <a href="/about">about &amp; help</a>')


def _page(title, css, body, script="", foot=_FOOT):
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><style>
.foot{{font-size:11px;color:#6a6;padding:8px 4px;text-align:center}}
{css}</style></head><body>{body}{foot}<script>{script}</script></body></html>"""


# ------------------------------------------------------------------ live view
VIEWER_CSS = """
body{margin:0;background:#000;color:#9f9;font-family:sans-serif;text-align:center;overflow-x:hidden}
a{color:#9cf}#s{padding:6px;font-size:14px}
#wrap{position:relative;display:inline-block;line-height:0}
#v{display:block;max-width:100vw;max-height:84vh}
body.tg #v{max-height:60vh}
#ov,#bx{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none}
#ov .t{pointer-events:auto;cursor:pointer}
#bx img{position:absolute;image-rendering:auto;border:1px solid #555;box-sizing:border-box}
#vfoot{font-size:12px;color:#6a6;padding:5px 4px}#clock{color:#fff;font-family:monospace;font-size:13px}
#nfn{position:absolute;left:25%;right:25%;top:4px;font:10px sans-serif;color:#ccc;line-height:1.2;display:none;
 text-shadow:0 0 3px #000}
#info{position:absolute;display:none;background:#012c;color:#dfd;font:12px sans-serif;line-height:1.4;
 padding:6px 8px;border:1px solid #4a4;border-radius:4px;text-align:left;pointer-events:auto;z-index:3}
@keyframes bl{50%{opacity:.15}}.danger{animation:bl 1s step-start infinite}
#tp{display:none;max-width:1000px;margin:4px auto;text-align:left;font-size:13px;padding:0 6px}
body.tg #tp{display:block}
table{border-collapse:collapse;width:100%}th,td{padding:2px 6px;border-bottom:1px solid #133;text-align:right}
th{color:#7c7;font-weight:normal}td:nth-child(2),th:nth-child(2){text-align:left}
#own{color:#cfc;margin:4px 0}.dim{color:#585}"""

_VFOOT = (f'<div id="vfoot"><span id="clock"></span> &middot; {E(about.CREDIT)} &middot; v{E(about.VERSION)} &middot; '
          f'{E(about.COPYRIGHT)}</div>')

VIEWER_BODY = f"""
<div id="s"><b>RadarLink</b> <span class="dim">by {E(about.DESIGNER)}</span> &middot;
<a href="/snapshot" target="_blank">snapshot</a> &middot; {_NAV} &middot; <span id="st"></span></div>
<div id="wrap"><img id="v" src="/stream?clean=1" alt="radar">
<svg id="ov" xmlns="http://www.w3.org/2000/svg"><path id="donut" fill-rule="evenodd"/><g id="tg"></g></svg>
<div id="bx"></div><div id="nfn">{E(about.NOT_FOR_NAVIGATION)}</div><div id="info"></div></div>
{_VFOOT}
<div id="tp"><div id="own"></div><table><thead><tr><th>#</th><th>Name</th><th>Brg</th><th>Dist</th>
<th>Spd</th><th>Crs</th><th>CPA</th><th>TCPA</th><th>Status</th><th>Age</th></tr></thead>
<tbody id="tb"></tbody></table><div id="ns" class="dim"></div></div>"""

VIEWER_JS = r"""
const $=id=>document.getElementById(id), SVG='http://www.w3.org/2000/svg';
const n=(v,d=1)=>v==null?'-':v.toFixed(d);
const LS=window.localStorage||{};
// view preferences of this browser (set on the settings page, "This browser's live view")
const P={};function prefs(){P.oc=LS.rl_oc||'#000000';P.ov=LS.rl_ov!=='0';P.bx=LS.rl_bx!=='0';P.bp=LS.rl_bp||'side';
 $('bx').style.display=P.bx?'':'none';}
prefs();window.addEventListener('storage',()=>{prefs();drawDonut();draw();placeBoxes();});
let G=null, O=null, FMT='jpeg';
const SRC=()=>FMT==='png'?'/stream?fmt=png':'/stream?clean=1';
function el(tag,attrs,parent){const e=document.createElementNS(SVG,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);if(parent)parent.appendChild(e);return e;}
function drawDonut(){const d=$('donut');
 if(!G||O.area_mode!=='circle'||P.oc==='#000000'){d.setAttribute('d','');return;}
 const {width:W,height:H,cx,cy,r}=G;
 d.setAttribute('d',`M0 0H${W}V${H}H0Z M${cx-r} ${cy}a${r} ${r} 0 1 0 ${2*r} 0a${r} ${r} 0 1 0 ${-2*r} 0Z`);
 d.setAttribute('fill',P.oc);}
function draw(){const g=$('tg');g.replaceChildren();
 const show=O&&P.ov&&O.points.length;$('nfn').style.display=show?'block':'none';
 if(!show)return;const s=G.width/800, col={normal:'#4f4',danger:'#f33',stale:'#aaa'};
 for(const p of O.points){const c=col[p.style], gg=el('g',{class:'t'+(p.style==='danger'?' danger':'')},g);
  el('circle',{cx:p.x,cy:p.y,r:Math.max(5,7*s),fill:'none',stroke:c,'stroke-width':1.6*s},gg);
  el('circle',{cx:p.x,cy:p.y,r:14*s,fill:'transparent'},gg);
  if(p.vx!==p.x||p.vy!==p.y)el('line',{x1:p.x,y1:p.y,x2:p.vx,y2:p.vy,stroke:c,'stroke-width':1.6*s},gg);
  if(O.labels){const t=el('text',{x:p.x+9*s,y:p.y-6*s,fill:c,'font-size':12*s,'font-family':'sans-serif'},gg);
   t.textContent=(p.num+' '+(p.name||'')).trim();}
  gg.onclick=ev=>{ev.stopPropagation();info(p.num,ev);};}}
function info(num,ev){const t=(O.targets||[]).find(t=>t.num===num);if(!t)return;const b=$('info');
 b.replaceChildren();const rows=[['Target',t.num+(t.name?' '+t.name:'')],['Bearing',n(t.brg)+'°'+(t.brg_ref==='R'?' R':'')],
 ['Distance',n(t.dist,2)+' '+(t.units||'N')],['Speed',n(t.spd)],['Course',n(t.crs)+'°'],['CPA',n(t.cpa,2)],
 ['TCPA',n(t.tcpa)+' min'],['Status',t.status||''],['Age',t.age_s+' s']];
 for(const[k,v]of rows){const d=document.createElement('div');d.textContent=k+': '+v;b.appendChild(d);}
 const w=$('wrap').getBoundingClientRect();b.style.left=Math.min(ev.clientX-w.left+10,w.width-160)+'px';
 b.style.top=Math.max(ev.clientY-w.top-20,0)+'px';b.style.display='block';}
document.addEventListener('click',()=>$('info').style.display='none');
function table(){const tb=$('tb');tb.replaceChildren();const o=O.own||{};
 $('own').textContent='Own ship: HDG '+n(o.hdg)+' COG '+n(o.crs??o.cog)+' SOG '+n(o.spd??o.sog)+
  (o.lat!=null?'  '+o.lat.toFixed(4)+', '+o.lon.toFixed(4):'')+'   | '+O.targets.length+' targets | range '+
  n(G.range_nm,2)+' NM '+G.orientation+'-up ('+G.range_source+')';
 for(const t of O.targets){const tr=document.createElement('tr');
  for(const c of [t.num,t.name||'',n(t.brg)+(t.brg_ref==='R'?'R':''),n(t.dist,2),n(t.spd),n(t.crs),n(t.cpa,2),n(t.tcpa),t.status||'',t.age_s+'s']){
   const td=document.createElement('td');td.textContent=c;tr.appendChild(td);}tb.appendChild(tr);}
 const s=O.serial;$('ns').textContent='Serial '+s.port+' @ '+s.baud+': '+(s.connected?'connected':'not connected')+
  ' | '+s.rate+' sentences/s | NMEA TCP port '+s.tcp_port+' ('+s.tcp_clients+' clients)'+(s.error?' | '+s.error:'');}
async function overlay(){try{const r=await fetch(location.origin+'/api/overlay');O=await r.json();G=O.geom;
 const f=O.png?'png':'jpeg';if(f!==FMT){FMT=f;$('v').src=SRC()+'&t='+Date.now();}
 $('ov').setAttribute('viewBox',`0 0 ${G.width} ${G.height}`);
 document.body.classList.toggle('tg',O.serial.enabled);drawDonut();draw();placeBoxes();if(O.serial.enabled)table();}catch(e){}}
overlay();setInterval(overlay,1000);
setInterval(async()=>{try{const r=await fetch(location.origin+'/status');const j=await r.json();$('clock').textContent=j.local||'';
 $('st').textContent=(j.connected?'SIGNAL OK':'NO SIGNAL')+' | '+j.fps.toFixed(1)+' fps | age '+j.age_s.toFixed(1)+'s | viewers '+j.clients;}
 catch(e){$('st').textContent='connection lost';}},1000);
$('v').onerror=function(){setTimeout(()=>{this.src=SRC()+'&t='+Date.now()},2000)};
// ---- data boxes: only changed boxes are downloaded
const BOX={};let bver=0,lastFull=0;
// "beside": boxes go in the empty space left/right of the picture (not covering it), at up to
// full capture size; if that space is too narrow (e.g. phone upright) they go on the picture corners.
function placeBoxes(){const im=$('v'),Dw=im.clientWidth,Dh=im.clientHeight;if(!G||!Dw)return;
 const k=Dw/G.width, side=(document.documentElement.clientWidth-Dw)/2-12, beside=P.bp==='side'&&side>=70;
 const order=['tl','tr','bl','br'],st={tl:0,tr:0,bl:0,br:0};let ai=0;
 for(const id of Object.keys(BOX).sort()){const b=BOX[id];let c=b.corner;if(c==='auto'){c=order[ai%4];ai++;}
  let bw=b.w*b.zoom*(beside?1:k),bh=b.h*b.zoom*(beside?1:k);
  if(beside&&bw>side){bh*=side/bw;bw=side;}
  const left=c==='tl'||c==='bl',top=c==='tl'||c==='tr',m=beside?0:4*k,off=st[c];
  const x=beside?(left?-bw-6:Dw+6):(left?m:Dw-bw-m), y=top?m+off:Dh-bh-m-off;st[c]+=bh+4;
  Object.assign(b.img.style,{left:x+'px',top:y+'px',width:bw+'px',height:bh+'px'});
  b.img.title=b.label||id;}}
window.addEventListener('resize',placeBoxes);
if(window.ResizeObserver)new ResizeObserver(placeBoxes).observe($('v'));
async function boxes(){for(;;){try{const full=Date.now()-lastFull>60000;if(full)lastFull=Date.now();
  const r=await fetch(location.origin+'/api/boxes?since='+(full?0:bver)+'&wait=15');const j=await r.json();bver=j.version;
  for(const id of Object.keys(BOX))if(!j.ids.includes(id)){BOX[id].img.remove();delete BOX[id];}
  for(const it of j.boxes){let b=BOX[it.id];if(!b){const im=document.createElement('img');$('bx').appendChild(im);b=BOX[it.id]={img:im};}
   Object.assign(b,{w:it.w,h:it.h,zoom:it.zoom,corner:it.corner,label:it.label});b.img.src='/box/'+it.id+'.png?v='+it.v;}
  placeBoxes();}catch(e){await new Promise(r=>setTimeout(r,3000));}}}
boxes();"""


def viewer():
    return _page("RadarLink", VIEWER_CSS, VIEWER_BODY, VIEWER_JS, foot="")


# ------------------------------------------------------------------ settings
SET_CSS = """
body{margin:0;background:#0b0f0b;color:#cfe;font-family:sans-serif;font-size:15px}
main{max-width:760px;margin:auto;padding:10px}a{color:#9cf}
h1{font-size:18px;margin:6px 0}h2{font-size:15px;color:#8d8;margin:18px 0 6px;border-bottom:1px solid #244}
.row{display:flex;align-items:center;gap:8px;margin:6px 0;flex-wrap:wrap}
.row label{min-width:130px;color:#aca}input,select,button{font-size:15px;background:#122;color:#dfd;
border:1px solid #355;border-radius:4px;padding:5px 7px}input[type=number]{width:90px}
input[type=range]{flex:1;min-width:150px}button{cursor:pointer}button.p{background:#1a4d2a}
.v{min-width:40px;text-align:right}.note{color:#8a8;font-size:13px}
#warn{display:none;background:#6b1d1d;color:#fff;padding:8px;border-radius:4px;margin:8px 0}
#msg{position:sticky;top:0;background:#123;padding:6px;display:none;border-radius:4px;z-index:5}
#ss{font-size:13px;color:#aca;white-space:pre-wrap}
#ed{max-width:100%;border:1px solid #355;cursor:crosshair;touch-action:none;background:#000}
.bxrow{display:flex;gap:6px;align-items:center;margin:4px 0;flex-wrap:wrap}
.bxrow input[type=text]{width:120px}.bxrow input[type=number]{width:70px}"""

SET_BODY = f"""<main>
<h1>RadarLink settings &middot; <span class="note">by {E(about.DESIGNER)}</span></h1>
<div class="note">{_NAV}</div>
<div id="warn">&#9888; Login is <b>OFF</b> &mdash; anyone who can open this page can change the settings.
Turn on <i>Require login</i> in the RadarLink window (Network tab) when testing is complete.</div>
<div id="msg"></div>

<h2>Stream (applies immediately)</h2>
<div class="row"><label>Frame rate (fps)</label><input type="range" id="fps" min="0.2" max="25" step="0.2"><span class="v" id="fps_v"></span></div>
<div class="row"><label>JPEG quality</label><input type="range" id="quality" min="10" max="100" step="1"><span class="v" id="quality_v"></span></div>
<div class="row"><label>Scale</label><input type="range" id="scale" min="0.2" max="1" step="0.05"><span class="v" id="scale_v"></span></div>
<div class="row"><label>Timestamp</label><input type="checkbox" id="timestamp">
<span class="note">burned into the video for VLC, snapshots and other software (the live view shows its own clock)</span></div>
<div class="row"><label>Time zone</label>UTC + <input type="number" id="tz_offset_h" step="0.25" min="-12" max="14"> h
label <input type="text" id="tz_label" style="width:70px"><button id="apply_tz">Apply</button>
<span class="note">Sri Lanka = 5.5, SLST</span></div>
<div class="row"><label>Live view picture</label>
<label style="min-width:0"><input type="checkbox" id="png_on"> few-colour PNG</label>
up to <select id="png_colours"><option>4</option><option>8</option><option>16</option><option>32</option><option>64</option></select> colours
<button id="relearn">Re-learn colours</button></div>
<div class="row"><label></label><span id="swatch"></span><span class="note" id="sizes"></span></div>
<div class="note">Radar screens use few colours: PNG keeps them exact and is usually much smaller than JPEG.
Only the web live view uses it; VLC, the virtual camera and OceanEye keep JPEG. Re-learn after changing the radar's colours or day/night mode.</div>
<div class="row"><label>Presets</label><button data-p="10,80,1">LAN / fast</button>
<button data-p="5,75,1">Normal</button><button data-p="1,50,0.6">VSAT / slow</button></div>

<h2>This browser's live view</h2>
<div class="row"><label>Outside colour</label><input type="color" id="p_oc"><span class="note">shown outside the radar circle (black = none)</span></div>
<div class="row"><label>Show</label><label style="min-width:0"><input type="checkbox" id="p_ov"> target overlay</label>
<label style="min-width:0"><input type="checkbox" id="p_bx"> data boxes</label>
<select id="p_bp"><option value="side">beside picture</option><option value="over">on picture</option></select></div>
<div class="note">Saved in this browser only; each viewer can choose its own.</div>

<h2>Capture area &amp; radar circle</h2>
<div class="row"><label>Area sent</label>
<label style="min-width:0"><input type="radio" name="area" value="full"> Full picture</label>
<label style="min-width:0"><input type="radio" name="area" value="box"> Box</label>
<label style="min-width:0"><input type="radio" name="area" value="circle"> Circle</label></div>
<div class="row"><label>Draw on picture</label><select id="tool"><option value="box">Box area (drag)</option>
<option value="circle">Radar circle (click centre, then edge)</option><option value="dbox">Data box (drag)</option></select>
<button id="reload">Refresh picture</button></div>
<canvas id="ed" width="640" height="480"></canvas>
<div class="note">The full capture picture is shown. Box = yellow, radar circle = cyan (also used for the overlay), data boxes = magenta.</div>
<div class="row"><label>Box</label>X<input type="number" id="crop_x"> Y<input type="number" id="crop_y">
W<input type="number" id="crop_w"> H<input type="number" id="crop_h"></div>
<div class="row"><label>Radar circle</label>CX<input type="number" id="circle_cx"> CY<input type="number" id="circle_cy">
R<input type="number" id="circle_r"></div>
<div class="row"><label></label><button class="p" id="apply_area">Apply capture area</button></div>

<h2>Data boxes (sent only when they change)</h2>
<div id="bxlist"></div>
<div class="row"><label>Change threshold</label><input type="number" id="box_threshold" step="0.5" min="0.5" max="50">
<span class="note">higher = ignore more capture noise</span></div>
<div class="row"><label></label><button class="p" id="apply_boxes">Save data boxes</button></div>

<h2>Target overlay &amp; calibration</h2>
<div class="row"><label>Range (NM)</label><input type="number" id="range_nm" step="0.125" min="0.05">
<label style="min-width:0"><input type="checkbox" id="rsd_auto"> follow radar (RSD) when available</label></div>
<div class="row"><label>Orientation</label><select id="orientation"><option value="N">North-up</option>
<option value="H">Head-up</option><option value="C">Course-up</option></select>
North correction <input type="number" id="north_corr" step="0.1"> &deg;</div>
<div class="row"><label>Vector length</label><input type="number" id="vector_min" step="1" min="0"> min
<label style="min-width:0"><input type="checkbox" id="labels"> labels</label></div>
<div class="row"><label>Danger if</label>CPA &lt; <input type="number" id="cpa_nm" step="0.1" min="0"> NM and
TCPA &lt; <input type="number" id="tcpa_min" step="1" min="0"> min</div>
<div class="row"><label>Burn into video</label><label style="min-width:0"><input type="checkbox" id="burn_overlay"> overlay</label>
<label style="min-width:0"><input type="checkbox" id="burn_boxes"> data boxes</label>
<span class="note">for VLC / snapshots; costs CPU</span></div>
<div class="row"><label></label><button class="p" id="apply_ovl">Apply overlay settings</button></div>

<h2>Site (for OceanEye)</h2>
<div class="row"><label>Site name</label><input type="text" id="site_name" style="width:220px"></div>
<div class="row"><label>Antenna position</label>Lat <input type="number" id="site_lat" step="0.00001" style="width:120px">
Lon <input type="number" id="site_lon" step="0.00001" style="width:120px"></div>
<div class="row"><label></label><button class="p" id="apply_site">Apply site</button></div>

<h2>Capture device (re-opens the device)</h2>
<div class="row"><label>Capture device</label><input type="number" id="device" min="0" max="20"></div>
<div class="row"><label>Resolution</label><select id="res"><option value="">custom</option>
<option>640x480</option><option>800x600</option><option>1024x768</option><option>1280x720</option>
<option>1280x1024</option><option>1366x768</option><option>1600x1200</option><option>1920x1080</option></select>
<input type="number" id="width"> x <input type="number" id="height"></div>
<div class="row"><label>MJPG mode</label><input type="checkbox" id="mjpg"><span class="note">USB 2.0 cards at high resolution</span></div>
<div class="row"><label></label><button class="p" id="apply_cap">Apply capture device</button></div>

<h2>Radar serial data (NMEA)</h2>
<div class="row"><label>Enabled</label><input type="checkbox" id="serial_on"></div>
<div class="row"><label>Serial port</label><input id="serial_port" list="ports" placeholder="COM3">
<datalist id="ports"></datalist><button id="refresh">Find ports</button></div>
<div class="row"><label>Baud rate</label><select id="serial_baud"><option>4800</option><option>9600</option>
<option>19200</option><option>38400</option><option>57600</option><option>115200</option></select></div>
<div class="row"><label></label><button class="p" id="apply_ser">Apply serial settings</button></div>
<div id="ss"></div>
<p class="note">Network address, port, login and remote-control settings can only be changed in the RadarLink window on the radar PC.</p>
</main>"""

SET_JS = r"""
const $=id=>document.getElementById(id);
const LIVE=['fps','quality','scale','timestamp'];
const CAP=['device','width','height','mjpg'], SER=['serial_on','serial_port','serial_baud'];
const AREA=['crop_x','crop_y','crop_w','crop_h','circle_cx','circle_cy','circle_r'];
const OVL=['range_nm','rsd_auto','orientation','north_corr','vector_min','labels','cpa_nm','tcpa_min','burn_overlay','burn_boxes'];
const SITE=['site_name','site_lat','site_lon'];
let S={}, BOXES=[];
const DIRTY=new Set();       // edited here but not applied yet: the 3 s refresh leaves these alone
document.addEventListener('input',e=>{if(e.target.id&&!LIVE.includes(e.target.id))DIRTY.add(e.target.id);});
function setv(k,v){$(k).value=v;DIRTY.add(k);}
function msg(t,bad){const m=$('msg');m.textContent=t;m.style.display='block';m.style.background=bad?'#612':'#123';
 clearTimeout(msg.t);msg.t=setTimeout(()=>m.style.display='none',4000);}
function val(k){const e=$(k);if(e.type==='checkbox')return e.checked;
 if(e.type==='range'||e.type==='number'||k==='serial_baud')return Number(e.value);return e.value;}
function show(s){S=s;for(const k in s){const e=$(k);if(!e||e===document.activeElement||DIRTY.has(k))continue;
 if(e.type==='checkbox')e.checked=s[k];else e.value=s[k];}
 for(const k of ['fps','quality','scale'])$(k+'_v').textContent=$(k).value;
 if(!DIRTY.has('area_mode'))for(const r of document.getElementsByName('area'))r.checked=r.value===s.area_mode;
 $('res').value=[...$('res').options].some(o=>o.value===s.width+'x'+s.height)?s.width+'x'+s.height:'';
 if(s.boxes&&!DIRTY.has('boxes')){BOXES=JSON.parse(JSON.stringify(s.boxes));listBoxes();}
 drawEd();}
async function post(body){try{const r=await fetch(location.origin+'/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j=await r.json();if(!r.ok)throw new Error(j.error);for(const k in body)DIRTY.delete(k);show(j.settings);
  msg(j.effects.includes('reopen')?'Saved - capture device re-opening...':j.effects.includes('serial')?'Saved - serial port re-opened':'Saved');}
 catch(e){msg('Error: '+e.message,true);}}
function send(keys){const b={};for(const k of keys)b[k]=val(k);return post(b);}
let tmr;for(const k of LIVE){const e=$(k);e.addEventListener(e.type==='range'?'input':'change',()=>{
 if(e.type==='range')$(k+'_v').textContent=e.value;clearTimeout(tmr);tmr=setTimeout(()=>send([k]),300);});}
for(const b of document.querySelectorAll('[data-p]'))b.onclick=()=>{const[f,q,s]=b.dataset.p.split(',');
 $('fps').value=f;$('quality').value=q;$('scale').value=s;send(['fps','quality','scale']);};
$('res').onchange=()=>{if($('res').value){const[w,h]=$('res').value.split('x');setv('width',w);setv('height',h);}};
$('apply_cap').onclick=()=>send(CAP);$('apply_ser').onclick=()=>send(SER);$('apply_ovl').onclick=()=>send(OVL);
$('apply_site').onclick=()=>send(SITE);
$('png_on').onchange=()=>send(['png_on']);$('png_colours').onchange=()=>send(['png_colours']);
$('relearn').onclick=async()=>{try{const r=await fetch(location.origin+'/api/palette/learn',{method:'POST',
 headers:{'Content-Type':'application/json'},body:'{}'});if(!r.ok)throw new Error((await r.json()).error);
 msg('Colours will be learned again from the next picture');}catch(e){msg('Error: '+e.message,true);}};
function swatches(p){const d=$('swatch');d.replaceChildren();for(const c of p||[]){const x=document.createElement('span');
 Object.assign(x.style,{display:'inline-block',width:'14px',height:'14px',background:c,border:'1px solid #555',marginRight:'2px'});
 x.title=c;d.appendChild(x);}}$('apply_tz').onclick=()=>send(['tz_offset_h','tz_label']);
{const LS=window.localStorage||{};$('p_oc').value=LS.rl_oc||'#000000';$('p_ov').checked=LS.rl_ov!=='0';
 $('p_bx').checked=LS.rl_bx!=='0';$('p_bp').value=LS.rl_bp||'side';
 $('p_oc').oninput=()=>LS.rl_oc=$('p_oc').value;$('p_ov').onchange=()=>LS.rl_ov=$('p_ov').checked?'1':'0';
 $('p_bx').onchange=()=>LS.rl_bx=$('p_bx').checked?'1':'0';$('p_bp').onchange=()=>LS.rl_bp=$('p_bp').value;}
$('apply_area').onclick=()=>{const b={area_mode:[...document.getElementsByName('area')].find(r=>r.checked)?.value||'full'};
 for(const k of AREA)b[k]=val(k);post(b);};
for(const r of document.getElementsByName('area'))r.onchange=()=>{DIRTY.add('area_mode');drawEd();};
for(const k of AREA)$(k).oninput=()=>drawEd();
$('refresh').onclick=async()=>{const r=await fetch(location.origin+'/api/serial/ports');const j=await r.json();
 const d=$('ports');d.replaceChildren();for(const[p,desc]of j.ports){const o=document.createElement('option');o.value=p;o.label=desc;d.appendChild(o);}
 msg(j.ports.length?'Found: '+j.ports.map(p=>p[0]+' ('+p[1]+')').join(', '):'No serial ports found');};
// ---- data box list
function listBoxes(){const L=$('bxlist');L.replaceChildren();
 if(!BOXES.length){const d=document.createElement('div');d.className='note';d.textContent='No data boxes. Choose "Data box" above and drag on the picture.';L.appendChild(d);}
 BOXES.forEach((b,i)=>{const row=document.createElement('div');row.className='bxrow';
  const lab=document.createElement('input');lab.type='text';lab.value=b.label||'';lab.placeholder='label';lab.oninput=()=>{b.label=lab.value;DIRTY.add('boxes');};
  const pos=document.createElement('span');pos.className='note';pos.textContent=`${b.id}: ${b.x},${b.y} ${b.w}x${b.h}`;
  const cor=document.createElement('select');for(const c of ['auto','tl','tr','bl','br']){const o=document.createElement('option');o.value=c;
   o.textContent={auto:'auto corner',tl:'top-left',tr:'top-right',bl:'bottom-left',br:'bottom-right'}[c];cor.appendChild(o);}
  cor.value=b.corner||'auto';cor.onchange=()=>{b.corner=cor.value;DIRTY.add('boxes');};
  const z=document.createElement('input');z.type='number';z.step='0.25';z.min='0.25';z.max='4';z.value=b.zoom||1;z.title='zoom';z.oninput=()=>{b.zoom=Number(z.value);DIRTY.add('boxes');};
  const del=document.createElement('button');del.textContent='Delete';del.onclick=()=>{BOXES.splice(i,1);DIRTY.add('boxes');listBoxes();drawEd();};
  row.append(lab,pos,cor,'zoom',z,del);L.appendChild(row);});}
$('apply_boxes').onclick=()=>post({boxes:BOXES,box_threshold:val('box_threshold')});
// ---- picture editor (coordinates are full capture pixels)
const ed=$('ed'),cx=ed.getContext('2d');let pic=new Image(),drag=null,circStep=0;
function loadPic(){pic=new Image();pic.onload=()=>{ed.width=pic.naturalWidth;ed.height=pic.naturalHeight;drawEd();};
 pic.onerror=()=>msg('No picture from the capture device yet',true);pic.src='/snapshot?raw=1&t='+Date.now();}
$('reload').onclick=loadPic;
function drawEd(){if(!ed.width)return;cx.clearRect(0,0,ed.width,ed.height);if(pic.complete&&pic.naturalWidth)cx.drawImage(pic,0,0);
 const lw=Math.max(2,ed.width/400);cx.lineWidth=lw;cx.font=(12*lw/2)+'px sans-serif';
 cx.strokeStyle='#ff0';cx.strokeRect(val('crop_x'),val('crop_y'),val('crop_w'),val('crop_h'));
 cx.strokeStyle='#0ff';cx.beginPath();cx.arc(val('circle_cx'),val('circle_cy'),Math.max(1,val('circle_r')),0,7);cx.stroke();
 cx.beginPath();cx.arc(val('circle_cx'),val('circle_cy'),3*lw,0,7);cx.stroke();
 cx.strokeStyle='#f0f';cx.fillStyle='#f0f';for(const b of BOXES){cx.strokeRect(b.x,b.y,b.w,b.h);cx.fillText(b.label||b.id,b.x+2,b.y-4);}
 if(drag&&drag.w!=null){cx.strokeStyle='#fff';cx.setLineDash([6,4]);cx.strokeRect(drag.x,drag.y,drag.w,drag.h);cx.setLineDash([]);}}
function pt(e){const r=ed.getBoundingClientRect();return [Math.round((e.clientX-r.left)*ed.width/r.width),Math.round((e.clientY-r.top)*ed.height/r.height)];}
ed.onpointerdown=e=>{const[x,y]=pt(e);const tool=$('tool').value;
 if(tool==='circle'){if(circStep===0){setv('circle_cx',x);setv('circle_cy',y);circStep=1;msg('Now click a point on the circle edge');}
  else{setv('circle_r',Math.round(Math.hypot(x-val('circle_cx'),y-val('circle_cy'))));circStep=0;msg('Circle set - press Apply capture area');}
  drawEd();return;}
 drag={x0:x,y0:y};ed.setPointerCapture(e.pointerId);};
ed.onpointermove=e=>{if(!drag)return;const[x,y]=pt(e);Object.assign(drag,{x:Math.min(x,drag.x0),y:Math.min(y,drag.y0),w:Math.abs(x-drag.x0),h:Math.abs(y-drag.y0)});drawEd();};
ed.onpointerup=()=>{if(!drag||!drag.w||drag.w<4||drag.h<4){drag=null;return;}const d=drag;drag=null;
 if($('tool').value==='box'){setv('crop_x',d.x);setv('crop_y',d.y);setv('crop_w',d.w);setv('crop_h',d.h);msg('Box set - press Apply capture area');}
 else{if(BOXES.length>=8){msg('Maximum 8 data boxes',true);}else{let i=1;while(BOXES.some(b=>b.id==='b'+i))i++;
  DIRTY.add('boxes');BOXES.push({id:'b'+i,label:'',x:d.x,y:d.y,w:d.w,h:d.h,corner:'auto',zoom:1});listBoxes();msg('Data box added - press Save data boxes');}}
 drawEd();};
async function load(){try{const r=await fetch(location.origin+'/api/settings');const j=await r.json();
 $('warn').style.display=j.auth?'none':'block';show(j.settings);swatches(j.settings.png_palette);
 try{const st=await (await fetch(location.origin+'/status')).json();
  $('sizes').textContent=' Frame size: JPEG '+st.jpeg_kb+' KB'+(st.png_kb!=null?' | PNG '+st.png_kb+' KB ('+
   Math.round(100*st.png_kb/Math.max(st.jpeg_kb,0.1))+'% of JPEG)':'');}catch(e){}
 const s=j.serial;
 $('ss').textContent=!s.available?'pyserial is not installed on the radar PC.':
  'Status: '+(s.enabled?(s.connected?'connected':'NOT connected'):'disabled')+' | '+s.sentences+' sentences ('+s.bad_checksum+
  ' bad checksum) | '+s.rate+'/s | last '+(s.age_s<0?'-':s.age_s+'s ago')+'\nTypes: '+(s.types.join(' ')||'-')+
  '\nNMEA TCP share: port '+s.tcp_port+', '+s.tcp_clients+' clients'+(s.error?'\n'+s.error:'');}catch(e){}}
load();loadPic();setInterval(load,3000);"""


def settings():
    return _page("RadarLink settings", SET_CSS, SET_BODY, SET_JS)


# ------------------------------------------------------------------ about & help
ABOUT_CSS = """
body{margin:0;background:#0b0f0b;color:#cfe;font-family:sans-serif;font-size:15px;line-height:1.45}
main{max-width:760px;margin:auto;padding:10px}a{color:#9cf}h1{font-size:20px;margin:6px 0 2px}
h2{font-size:15px;color:#8d8;margin:18px 0 6px;border-bottom:1px solid #244}
.card{display:flex;gap:16px;align-items:center;background:#101a12;border:1px solid #244;border-radius:6px;padding:12px;flex-wrap:wrap}
.card img{width:140px;height:140px;border-radius:6px;object-fit:cover;background:#333}
.card table td{padding:2px 8px 2px 0;vertical-align:top}.k{color:#8a8}.note{color:#8a8;font-size:13px}"""


def about_page():
    contact = "".join(f'<tr><td class="k">{E(k)}</td><td>{E(v)}</td></tr>' for k, v in about.CONTACT)
    guide = "".join(f"<h2>{E(t)}</h2>" + "".join(f"<p>{E(p)}</p>" for p in ps) for t, ps in about.GUIDE)
    body = f"""<main><h1>{E(about.APP_NAME)} <span class="note">v{E(about.VERSION)}</span></h1>
<div class="note">{E(about.TAGLINE)} &middot; {_NAV}</div>
<h2>Designer</h2><div class="card"><img src="/about/photo.png" alt="Designer photo">
<div><div style="font-size:17px"><b>{E(about.DESIGNER)}</b></div><div class="note">{E(about.ROLE)}</div>
<table>{contact}</table></div></div>
<h2>Guide</h2>{guide}
<h2>Copyright</h2><p>{E(about.COPYRIGHT)}<br><span class="note">Unauthorised copying, modification or
distribution is not permitted. See the LICENSE file.</span></p></main>"""
    return _page("About RadarLink", ABOUT_CSS, body)


# ------------------------------------------------------------------ remote control
CTL_CSS = SET_CSS + """
.cmds{display:flex;flex-wrap:wrap;gap:8px}.cmds button{min-width:110px;padding:10px}
#state{padding:8px;border-radius:4px;background:#222;margin:8px 0}
.on{background:#1a4d2a!important}.off{background:#4d1a1a!important}
pre{background:#050805;border:1px solid #244;padding:6px;font-size:12px;max-height:220px;overflow:auto;white-space:pre-wrap}"""

CTL_BODY = f"""<main><h1>RadarLink remote control &middot; <span class="note">by {E(about.DESIGNER)}</span></h1>
<div class="note">{_NAV}</div>
<div id="msg"></div><div id="state">Loading...</div>
<div class="row"><label>Control password</label><input type="password" id="pw" autocomplete="off">
<span class="note">required for every command</span></div>
<h2>Commands</h2><div class="cmds" id="cmds"></div>
<p class="note">Only commands defined on the radar PC can be sent. Every command is logged with time and user.
Remote control must be enabled on the radar PC and switches itself off after a period without commands.</p>
<h2>Replies from the radar</h2><pre id="rx"></pre><h2>Log</h2><pre id="log"></pre></main>"""

CTL_JS = r"""
const $=id=>document.getElementById(id);
function msg(t,bad){const m=$('msg');m.textContent=t;m.style.display='block';m.style.background=bad?'#612':'#123';
 clearTimeout(msg.t);msg.t=setTimeout(()=>m.style.display='none',5000);}
let names='';
async function load(){try{const r=await fetch(location.origin+'/api/control');const j=await r.json();const st=$('state');
 if(!r.ok){st.textContent=j.error;st.className='off';$('cmds').replaceChildren();return;}
 st.className=j.remote_enabled&&j.open?'on':'off';
 st.textContent=!j.open?'Control port not open on the radar PC'+(j.error?' - '+j.error:''):
  j.remote_enabled?'Remote control ENABLED on the radar PC'+(j.idle_left_s!=null?' (auto-off in '+Math.ceil(j.idle_left_s/60)+' min without commands)':''):
  'Remote control is DISABLED on the radar PC (enable it in the RadarLink window, Control tab)';
 const nn=j.commands.join('\n');if(nn!==names){names=nn;const c=$('cmds');c.replaceChildren();
  if(!j.commands.length){c.textContent='No commands defined on the radar PC yet.';}
  for(const name of j.commands){const b=document.createElement('button');b.textContent=name;b.onclick=()=>run(name);c.appendChild(b);}}
 $('rx').textContent=j.rx.map(x=>x.utc+'  '+x.text).join('\n')||'-';
 $('log').textContent=j.log.map(x=>[x.utc,x.source,x.user,x.command,x.bytes,x.result].join('  ')).join('\n')||'-';}catch(e){}}
async function run(name){if(!confirm('Send "'+name+'" to the radar?'))return;
 try{const r=await fetch(location.origin+'/api/control',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({command:name,password:$('pw').value})});const j=await r.json();
  if(!r.ok)throw new Error(j.error);msg('Sent: '+name+' ('+j.bytes+')');load();}catch(e){msg('Not sent: '+e.message,true);}}
load();setInterval(load,2000);"""


def control():
    return _page("RadarLink control", CTL_CSS, CTL_BODY, CTL_JS)
