#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Web pages served by radarlink_server: live view, settings, about & help, control."""
import html

import radarlink_about as about
import radarlink_webmarks as wmk

E = html.escape

_FOOT = (f'<div class="foot">{E(about.CREDIT)} &middot; v{E(about.VERSION)} &middot; '
         f'{E(about.COPYRIGHT)}</div>')
_NAV = ('<a href="/">live view</a> &middot; <a href="/playback">playback</a> &middot; '
        '<span class="rl-admin"><a href="/settings">settings</a> &middot; </span>'
        '<span class="rl-oper"><a href="/control">control</a> &middot; </span><a href="/about">about &amp; help</a>'
        '<span class="rl-me"></span>')
# every page: show who is signed in, and hide links the account cannot use
_ME_JS = """{const F=window.fetch;window.fetch=(...a)=>F(...a).then(r=>{if(r.status===401&&!/\\/login$/.test(String(a[0])))
 location.href='/login?next='+encodeURIComponent(location.pathname+location.search);return r;});}
function rlOut(){fetch(location.origin+'/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
 .then(()=>location.href='/login');}
fetch(location.origin+'/api/me').then(r=>r.json()).then(j=>{const R=j.roles.indexOf(j.role);
document.querySelectorAll('.rl-me').forEach(e=>{e.textContent=(j.login?' \u00b7 signed in as '+j.name+' ('+j.role+')':'')
 +(j.https?' \u00b7 \U0001F512 encrypted':'');
 if(j.session){const a=document.createElement('a');a.href='#';a.textContent='log out';a.onclick=ev=>{ev.preventDefault();rlOut();};
  e.append(' \u00b7 ',a);}
 if(!j.login||!j.https){const w=document.createElement('span');w.style.cssText='color:#ff8a65;font-weight:bold';
  w.textContent=' \u00b7 \u26a0 '+(!j.login?'login is off: anyone on the network can use RadarLink':'not encrypted (no HTTPS)');e.append(w);}});
document.querySelectorAll('.rl-admin').forEach(e=>{if(R<2)e.style.display='none';});
document.querySelectorAll('.rl-oper').forEach(e=>{if(j.login&&R<1)e.style.display='none';});}).catch(()=>{});
"""


def _page(title, css, body, script="", foot=_FOOT):
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><style>
.foot{{font-size:11px;color:#6a6;padding:8px 4px;text-align:center}}
{css}</style></head><body>{body}{foot}<script>{_ME_JS}{script}</script></body></html>"""


# ------------------------------------------------------------------ live view
VIEWER_CSS = """
body{margin:0;background:#000;color:#9f9;font-family:sans-serif;text-align:center;overflow-x:hidden}
a{color:#9cf}#s{padding:6px;font-size:14px}
#wrap{position:relative;display:inline-block;line-height:0}
#v{display:block;max-width:100vw;max-height:84vh;background:#000}
#lk{background:#111;color:#9f9;border:1px solid #363;font-size:12px}#lki{color:#fc6;font-size:12px}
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
#own{color:#cfc;margin:4px 0}.dim{color:#585}
#vp{position:relative;overflow:hidden;touch-action:none;cursor:grab}#vp.pan{cursor:grabbing}
#zm{position:relative;transform-origin:0 0}
#zc{position:absolute;right:6px;bottom:6px;display:flex;gap:4px;align-items:center;line-height:normal;z-index:2}
#zc button{min-width:38px;height:38px;font-size:18px;background:#012a;color:#dfd;border:1px solid #4a4;
 border-radius:6px;cursor:pointer;padding:0 8px}#zc button:hover{background:#033c}
#zl{font:12px sans-serif;color:#cfc;background:#012a;padding:3px 6px;border-radius:4px;min-width:40px}
#zc.min #zl{display:none}
#zc button.on{background:#7a5a00;border-color:#fc3}#vp.add{cursor:crosshair}
#al{display:none;background:#8a1010;color:#fff;padding:6px;font-size:14px;text-align:left;max-width:1000px;margin:0 auto 4px;
 border-radius:4px}#al.on{display:block}#al.quiet{background:#5a3a10}
#al div{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:2px 0}
#al button,#info button,#tt button{font-size:14px;min-height:32px;background:#122;color:#fff;border:1px solid #c88;border-radius:5px;
 padding:3px 9px;cursor:pointer}#info button{border-color:#4a4;margin:4px 4px 0 0}
#hint{display:none;position:absolute;left:0;right:0;top:6px;width:fit-content;max-width:90%;margin:0 auto;box-sizing:border-box;z-index:3;
 line-height:1.3;color:#fc3;background:#012d;border-radius:5px;font-size:14px;padding:4px 10px;pointer-events:none}#hint.on{display:block}
#duty{font-size:14px;color:#cfc;padding:2px 6px}#duty:empty{display:none}#duty.no{color:#fc3}
#snd{color:#fc3;cursor:pointer;font-size:13px}
#tt{display:none;max-width:1000px;margin:4px auto;text-align:left;font-size:13px;padding:0 6px}#tt.on{display:block}
#tt .alarm td{color:#fc3}#tt .danger td{color:#f66}
.k{pointer-events:auto;cursor:pointer}""" + wmk.CSS

_VFOOT = (f'<div id="vfoot"><span id="clock"></span> &middot; {E(about.CREDIT)} &middot; v{E(about.VERSION)} &middot; '
          f'{E(about.COPYRIGHT)}</div>')

VIEWER_BODY = f"""
<div id="s"><b>RadarLink</b> <span class="dim">by {E(about.DESIGNER)}</span> &middot;
<a href="/snapshot" target="_blank">snapshot</a> &middot; {_NAV} &middot;
<select id="lk" title="Picture for this browser. Lower settings use less data; Data only shows tracks and labels without the picture.">
<option value="auto">Picture: best</option><option value="high">High</option><option value="medium">Medium</option>
<option value="low">Low</option><option value="data">Data only</option></select> <span id="lki"></span> &middot; <span id="st"></span></div>
<div id="al"></div>
<div id="wrap"><div id="hint"></div><div id="vp"><div id="zm"><canvas id="v" width="800" height="800"></canvas>
<svg id="ov" xmlns="http://www.w3.org/2000/svg"><path id="donut" fill-rule="evenodd"/><g id="tg"></g><g id="ts"></g><g id="tk"></g><g id="tz"></g></svg></div>{wmk.VIEW_HTML[0]}
<div id="zc" class="min"><button id="tadd" title="New track: tap an echo" style="display:none">&#10010; Track</button>
<button id="mark" title="Groups, places, guard zones and labels">Mark</button>
<button id="rng" title="Range of the radar now" style="display:none">Range</button>
<span id="zl">100%</span><button id="zo" title="Zoom out">&minus;</button>
<button id="zi" title="Zoom in">+</button><button id="zf" title="Whole picture">Fit</button></div></div>
<div id="bx"></div><div id="nfn">{E(about.NOT_FOR_NAVIGATION)}</div><div id="info"></div></div>{wmk.VIEW_HTML[1]}
{_VFOOT}
<div id="duty"></div>
<div id="tt"><b>Manual tracks</b> <span id="snd"></span><table><thead><tr><th>Id</th><th>Name</th><th>Type</th><th>Identity</th><th>Brg</th>
<th>Dist</th><th>Spd</th><th>Crs</th><th>CPA</th><th>TCPA</th><th>State</th><th>Note</th></tr></thead><tbody id="ttb"></tbody></table></div>
<div id="tp"><div id="own"></div><table><thead><tr><th>#</th><th>Name</th><th>Brg</th><th>Dist</th>
<th>Spd</th><th>Crs</th><th>CPA</th><th>TCPA</th><th>Status</th><th>Age</th></tr></thead>
<tbody id="tb"></tbody></table><div id="ns" class="dim"></div></div>"""

VIEWER_JS = wmk.DRAW_JS + r"""
const $=id=>document.getElementById(id), SVG='http://www.w3.org/2000/svg';
const n=(v,d=1)=>v==null?'-':v.toFixed(d);
const LS=window.localStorage||{};
// view preferences of this browser (set on the settings page, "This browser's live view")
const P={};function prefs(){P.oc=LS.rl_oc||'#000000';P.ov=LS.rl_ov!=='0';P.bx=LS.rl_bx!=='0';P.bp=LS.rl_bp||'side';
 $('bx').style.display=P.bx?'':'none';}
prefs();window.addEventListener('storage',()=>{prefs();drawDonut();draw();placeBoxes();});
let G=null, O=null;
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
const opn=o=>o.rank+' '+o.name+' (No. '+o.number+')';
function duty(){const d=$('duty');d.classList.toggle('no',!O.duty);      // the operator is sent to signed-in users only
 d.textContent=O.login?(O.duty?'Operator on duty: '+opn(O.duty):'\u26a0 No operator selected'):'';}
let OT=0,MODE=null;                 // time of the last good update: alarms only sound while RadarLink is reachable
async function overlay(){try{const r=await fetch(location.origin+'/api/overlay');if(!r.ok)throw new Error(r.status);
 O=await r.json();G=O.geom;OT=Date.now();
 tracks();duty();
 linkInfo();
 $('ov').setAttribute('viewBox',`0 0 ${G.width} ${G.height}`);
 document.body.classList.toggle('tg',O.serial.enabled);drawDonut();draw();placeBoxes();if(O.serial.enabled)table();}catch(e){}}
overlay();setInterval(overlay,1000);
setInterval(async()=>{try{const r=await fetch(location.origin+'/status');const j=await r.json();$('clock').textContent=j.local||'';
 $('st').textContent=(j.connected?'SIGNAL OK':'NO SIGNAL')+' | '+j.fps.toFixed(1)+' fps | age '+j.age_s.toFixed(1)+'s | viewers '+j.clients;}
 catch(e){$('st').textContent='connection lost';}},1000);
// ---- live picture: only the changed squares are sent (radarlink_live.py)
const LV=['high','medium','low','data'],LVN={high:'High',medium:'Medium',low:'Low',data:'Data only'};
const LIVE={g:'',s:-1,l:''},CID=Math.random().toString(36).slice(2,12),cv=$('v'),cx=cv.getContext('2d');
const lowest=(a,b)=>LV.indexOf(a)>=LV.indexOf(b)?a:b,sleep=ms=>new Promise(r=>setTimeout(r,ms));
$('lk').value=LS.rl_link||'auto';$('lk').onchange=()=>{LS.rl_link=$('lk').value;LIVE.s=-1;linkInfo();};
function wantLevel(){const c=LS.rl_link||'auto',k=O&&O.link;let l=c==='auto'?'high':c;
 if(k&&k.remote&&k.cap)l=lowest(l,k.cap);return l;}
function linkInfo(){const k=O&&O.link,c=LS.rl_link||'auto';let t='';
 if(k&&k.remote&&k.cap&&k.cap!=='high'&&LV.indexOf(k.cap)>LV.indexOf(c==='auto'?'high':c))
  t='picture lowered to '+LVN[k.cap]+(k.why?' ('+k.why+')':' by the site');
 $('lki').textContent=t;}
function blank(){const w=G?G.width:800,h=G?G.height:800;if(cv.width!==w||cv.height!==h){cv.width=w;cv.height=h;}
 cx.fillStyle='#000';cx.fillRect(0,0,cv.width,cv.height);}
async function liveApply(buf){const d=new DataView(buf),td=new TextDecoder();let i=0;
 while(i<buf.byteLength){const n=d.getUint32(i);i+=4;const h=JSON.parse(td.decode(new Uint8Array(buf,i,n)));i+=n;
  const m=d.getUint32(i);i+=4;const pic=new Uint8Array(buf,i,m);i+=m;
  if(!h.k&&(h.g!==LIVE.g||h.s!==LIVE.s+1)){LIVE.s=-1;return;}        // a gap: the next answer starts with a full picture
  const bm=await createImageBitmap(new Blob([pic]));
  if(cv.width!==h.W||cv.height!==h.H){cv.width=h.W;cv.height=h.H;}
  const k=h.W/h.w,kh=h.H/h.h;
  if(h.k)cx.drawImage(bm,0,0,cv.width,cv.height);
  else{const T=h.T,cols=Math.ceil(h.w/T);let j=0;
   for(let q=0;q<h.r.length;q+=2)for(let t=h.r[q];t<h.r[q]+h.r[q+1];t++,j++){
    const r=Math.floor(t/cols),c=t%cols,mr=Math.floor(j/h.c),mc=j%h.c;
    const x0=Math.floor(c*T*k),y0=Math.floor(r*T*kh);
    cx.drawImage(bm,mc*T,mr*T,T,T,x0,y0,Math.ceil((c+1)*T*k)-x0,Math.ceil((r+1)*T*kh)-y0);}}
  if(bm.close)bm.close();LIVE.g=h.g;LIVE.s=h.s;}}
async function live(){for(;;){const l=wantLevel();
 if(l==='data'){LIVE.l='data';LIVE.s=-1;blank();await sleep(2000);continue;}
 try{const r=await fetch(location.origin+'/live?l='+l+'&s='+(l===LIVE.l?LIVE.s:-1)+'&g='+LIVE.g+'&c='+CID+'&wait=10');
  if(!r.ok)throw new Error(r.status);const got=r.headers.get('X-Live-Level')||l,buf=await r.arrayBuffer();
  if(got!==LIVE.l){LIVE.l=got;LIVE.s=-1;}
  if(got==='data'){blank();await sleep(5000);continue;}
  await liveApply(buf);}
 catch(e){await sleep(2000);}}}
live();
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
boxes();
// ---- zoom & pan: changes only this browser's view, never the picture sent
const Z={z:1,tx:0,ty:0};const vp=$('vp'),zm=$('zm');
function zApply(){const W=vp.clientWidth,H=vp.clientHeight;
 Z.z=Math.min(8,Math.max(1,Z.z));Z.tx=Math.min(0,Math.max(W-W*Z.z,Z.tx));Z.ty=Math.min(0,Math.max(H-H*Z.z,Z.ty));
 zm.style.transform=`translate(${Z.tx}px,${Z.ty}px) scale(${Z.z})`;$('zl').textContent=Math.round(Z.z*100)+'%';
 $('zc').classList.toggle('min',Z.z===1);}
function zoomAt(f,x,y){const W=vp.clientWidth,H=vp.clientHeight;if(x==null){x=W/2;y=H/2;}
 const z=Math.min(8,Math.max(1,Z.z*f)),u=(x-Z.tx)/Z.z,v=(y-Z.ty)/Z.z;Z.tx=x-u*z;Z.ty=y-v*z;Z.z=z;zApply();}
function rel(e){const r=vp.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top];}
$('zi').onclick=e=>{e.stopPropagation();zoomAt(1.5);};$('zo').onclick=e=>{e.stopPropagation();zoomAt(1/1.5);};
$('zf').onclick=e=>{e.stopPropagation();Z.z=1;Z.tx=Z.ty=0;zApply();};
for(const b of $('zc').querySelectorAll('button'))b.onpointerdown=e=>e.stopPropagation();
vp.addEventListener('wheel',e=>{e.preventDefault();const[x,y]=rel(e);zoomAt(e.deltaY<0?1.25:0.8,x,y);},{passive:false});
vp.ondblclick=e=>{if(e.target.closest('#zc'))return;const[x,y]=rel(e);if(Z.z>1){Z.z=1;Z.tx=Z.ty=0;zApply();}else zoomAt(2.5,x,y);};
const PT=new Map();let G0=null,moved=false;
function gesture(){const p=[...PT.values()];
 if(p.length>=2){const[a,b]=p;return{two:true,d:Math.hypot(a[0]-b[0],a[1]-b[1]),x:(a[0]+b[0])/2,y:(a[1]+b[1])/2,z:Z.z,tx:Z.tx,ty:Z.ty};}
 if(p.length===1)return{two:false,x:p[0][0],y:p[0][1],tx:Z.tx,ty:Z.ty};return null;}
vp.onpointerdown=e=>{PT.set(e.pointerId,rel(e));G0=gesture();moved=false;};
vp.onpointermove=e=>{if(!PT.has(e.pointerId))return;PT.set(e.pointerId,rel(e));const g=gesture();if(!g||!G0)return;
 if(g.two&&G0.two){const z=Math.min(8,Math.max(1,G0.z*g.d/G0.d)),u=(G0.x-G0.tx)/G0.z,v=(G0.y-G0.ty)/G0.z;
  Z.z=z;Z.tx=g.x-u*z;Z.ty=g.y-v*z;moved=true;zApply();return;}
 if(!g.two&&!G0.two){const dx=g.x-G0.x,dy=g.y-G0.y;if(!moved&&Math.hypot(dx,dy)<5)return;
  if(!moved){moved=true;vp.setPointerCapture(e.pointerId);vp.classList.add('pan');}
  Z.tx=G0.tx+dx;Z.ty=G0.ty+dy;zApply();}};
function up(e){PT.delete(e.pointerId);G0=gesture();vp.classList.remove('pan');}
vp.onpointerup=up;vp.onpointercancel=up;
vp.addEventListener('click',e=>{if(moved){e.stopPropagation();moved=false;}},true);
document.addEventListener('keydown',e=>{if(e.target.tagName==='INPUT')return;
 if(e.key==='+'||e.key==='=')zoomAt(1.25);else if(e.key==='-')zoomAt(0.8);else if(e.key==='0'){Z.z=1;Z.tx=Z.ty=0;zApply();}});
window.addEventListener('resize',zApply);
// ---- manual tracks and their alarms (changes only by logged-in operators)
function send(b){return fetch(location.origin+'/api/tracks',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify(b)}).then(async r=>{const j=await r.json();if(!r.ok)throw new Error(j.error);overlay();return j;});}
const tpost=b=>send(b).catch(e=>{alert(e.message);});
$('tadd').onclick=e=>{e.stopPropagation();setMode(MODE==='add'?null:'add');};
document.addEventListener('keydown',e=>{if(e.key==='Escape')setMode(null);});
function picXY(e){const r=$('v').getBoundingClientRect();return [(e.clientX-r.left)*G.width/r.width,(e.clientY-r.top)*G.height/r.height];}
function tracks(){$('tadd').style.display=$('rng').style.display=O.operator?'':'none';$('mark').textContent=O.operator?'Mark':'Labels';
 if(!G)return;$('rng').textContent='Range '+G.range_nm+' NM';$('rng').classList.toggle('on',!!O.held);
 drawMarks($('tk'),O.tracks,O.marks,labF()||O.label_fields||MK.def,G.width,G.height,pick);drawSugg($('ts'),(O.ai||{}).suggestions,G.width,suggest);drawHo($('ts'),O.handover,G.width,hoPick);if(MODE)drawShape();
 alarms();ttable();}
const sttx=t=>t.state!=='tracking'?t.state.toUpperCase():t.quality||t.state;
// range entered by the operator when the radar does not send it
const RANGES=[0.125,0.25,0.5,0.75,1,1.5,2,3,4,6,8,12,16,24,32,36,48,64,72,96];
$('rng').onclick=ev=>{ev.stopPropagation();const b=$('info');b.replaceChildren();const t=document.createElement('div');
 t.textContent=G.range_source==='RSD'?'Range '+G.range_nm+' NM is sent by the radar':'Range of the radar now:';b.appendChild(t);
 const add=(txt,f)=>{const x=document.createElement('button');x.textContent=txt;x.onclick=e=>{e.stopPropagation();b.style.display='none';f();};b.appendChild(x);};
 if(O.held)add(G.range_nm+' NM is right - go on',()=>tpost({action:'range_ok'}));
 if(G.range_source!=='RSD'){for(const r of RANGES)add((r===G.range_nm?'\u25cf ':'')+r,()=>tpost({action:'range',nm:r}));
  add('Other...',()=>{const v=parseFloat(prompt('Range of the radar now (NM):',G.range_nm));if(v>0)tpost({action:'range',nm:v});});}
 const w=$('wrap').getBoundingClientRect();b.style.left=Math.max(0,Math.min(ev.clientX-w.left-100,w.width-260))+'px';
 b.style.top='8px';b.style.display='block';};
const SHUT=new Set();     // alert messages closed in this browser (a new alarm has a new id and shows again)
function alarms(){const all=O.alarms||[],A=all.filter(a=>!SHUT.has(a.id)),box=$('al');
 for(const id of [...SHUT])if(!all.some(a=>a.id===id))SHUT.delete(id);box.replaceChildren();
 box.classList.toggle('on',A.length>0);box.classList.toggle('quiet',A.every(a=>a.acked||!a.active));
 const held=A.filter(a=>a.kind==='check');
 for(const a of A){if(a.kind==='check'&&a!==held[0])continue;const d=document.createElement('div');const sp=document.createElement('span');
  sp.textContent=a.kind==='handover'?'⚠ '+a.text+(a.acked?' [silenced]':'')+' - '+a.age_s+' s ago':a.kind==='check'?'⚠ '+a.text+'. '+held.length+(held.length>1?' tracks':' track')+' held - '+a.age_s+' s ago':'⚠ '+a.name+' ('+a.track+'): '+a.text+(a.active?'':a.kind==='zone'?' - over':' - recovered')+(a.acked?' [silenced]':'')+' - '+a.age_s+' s ago';d.appendChild(sp);
  const t=(O.tracks||[]).concat((O.marks||{}).groups||[]).find(x=>x.id===a.track);
  if(O.operator&&t&&t.state==='check'){const x=document.createElement('button');x.textContent='Check range';
   x.onclick=e=>$('rng').onclick(e);d.appendChild(x);}
  else if(O.operator&&t&&a.kind!=='zone'){const add=(txt,f)=>{const x=document.createElement('button');x.textContent=txt;x.onclick=f;d.appendChild(x);};
   add(t.kind?'Draw again':'Re-click',()=>again(t));add('Confirm',()=>tpost({action:'confirm',id:t.id}));add('Drop',()=>dropIt(t));}
  box.appendChild(d);}
 if(A.length){const d=document.createElement('div');const x=document.createElement('button');
  if(O.operator){x.textContent='Silence alarms';x.onclick=()=>{for(const a of A)SHUT.add(a.id);alarms();tpost({action:'silence'});};}
  else{x.textContent=MUTE?'Sound on here':'Mute here';x.onclick=()=>{MUTE=!MUTE;alarms();};}
  d.appendChild(x);const c=document.createElement('button');c.textContent='\u2715 Close';
  c.title='Close this message here; the track stays marked';c.onclick=()=>{for(const a of A)SHUT.add(a.id);alarms();};
  d.appendChild(c);box.appendChild(d);}}
""" + wmk.EDIT_JS + r"""
// alarm sound: browsers allow it only after the page has been touched once
let AC=null,MUTE=false;
document.addEventListener('pointerdown',()=>{if(!AC){try{AC=new (window.AudioContext||window.webkitAudioContext)();}catch(e){}}
 else if(AC.state==='suspended')AC.resume();},true);
function beep(){if(!AC||AC.state!=='running')return;const t=AC.currentTime;
 for(const k of [0,0.3]){const o=AC.createOscillator(),g=AC.createGain();o.frequency.value=880;o.connect(g);g.connect(AC.destination);
  g.gain.setValueAtTime(0.25,t+k);g.gain.setValueAtTime(0,t+k+0.18);o.start(t+k);o.stop(t+k+0.2);}}
setInterval(()=>{const fresh=Date.now()-OT<5000;
 if(!fresh&&O&&O.alarms&&O.alarms.length){O.alarms=[];O.tracks=[];O.marks={};tracks();}      // RadarLink gone: no stale alarms
 const A=(O&&O.alarms)||[],ring=fresh&&A.some(a=>a.active&&!a.acked&&!SHUT.has(a.id))&&!MUTE;
 $('snd').textContent=A.length&&(!AC||AC.state!=='running')?'(tap the page to allow the alarm sound)':'';if(ring)beep();},2000);"""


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

<h2>Recording at this site</h2>
<div class="row"><label>Record</label><input type="checkbox" id="rec_on">
<span class="note">one picture with the targets, continuously</span></div>
<div class="row"><label>One picture every</label><select id="rec_interval"><option value="10">10 seconds</option>
<option value="30">30 seconds</option><option value="60">1 minute</option><option value="120">2 minutes</option>
<option value="300">5 minutes</option><option value="600">10 minutes</option><option value="900">15 minutes</option>
<option value="1800">30 minutes</option></select></div>
<div class="row"><label>Keep up to</label><input type="number" id="rec_max_gb" step="0.5" min="0.5" max="2000"> GB
<span class="note">oldest pictures are deleted first</span></div>
<div class="row"><label></label><button class="p" id="apply_rec">Apply recording</button>
<a href="/playback">open playback</a></div>
<div class="row"><label></label><span class="note" id="recst"></span></div>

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

<h2>Manual tracking</h2>
<div class="row"><label>Echo colour</label>saturation &ge; <input type="number" id="trk_min_sat" min="0" max="255">
brightness &ge; <input type="number" id="trk_min_val" min="0" max="255">
<span class="note">what counts as an echo (saturation 0 = brightness only)</span></div>
<div class="row"><label>Top speed</label><input type="number" id="trk_max_kn" min="5" max="200" step="1"> kn
<span class="note">echoes further away than this allows are not taken</span></div>
<div class="row"><label>No echo</label>alarm after <input type="number" id="trk_coast_s" min="5" max="120" step="1"> s
<span class="note">until then the track goes on as "estimated"</span></div>
<div class="row"><label>Trail</label><input type="number" id="trk_trail_min" min="0" max="60" step="1"> min
<span class="note">0 = off. Ignore areas are drawn in the RadarLink window (Overlay tab)</span></div>
<div class="row"><label>AI suggestions</label><label style="min-width:0"><input type="checkbox" id="ai_on"> on</label>
shown when at least <input type="number" id="ai_min_sure" min="0" max="100" step="5"> % sure
<span class="note">only an AI approved at the radar PC runs (AI tab)</span></div>
<div class="row"><label>Handover</label>answer within <input type="number" id="ho_wait_min" min="5" max="120" step="1" style="width:70px"> min
<span class="note">targets handed over by another site. Sites are paired at the radar PC (System tab)</span></div>
<div class="row"><label>OceanEye</label><label style="min-width:0"><input type="checkbox" id="alarms_to_oceaneye"> send track alarms to OceanEye</label></div>
<div class="row"><label></label><button class="p" id="apply_trk">Apply tracking settings</button></div>

<h2>Link (viewers outside this network)</h2>
<div class="row"><label>Best picture</label><select id="link_max"><option value="high">High</option>
<option value="medium">Medium</option><option value="low">Low</option><option value="data">Data only</option></select>
<span class="note">for viewers through the relay or from outside the local network; each viewer can choose lower</span></div>
<div class="row"><label>Monthly limit</label><input type="number" id="data_limit_gb" min="0" step="1" style="width:90px"> GB
<span class="note">0 = no limit. From 75 % of it the picture steps down to Medium, from 90 % Low, from 100 % Data only</span></div>
<div class="row"><label>Data used</label><span id="datause"></span></div>
<div class="row"><label></label><button class="p" id="apply_link">Apply link settings</button></div>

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
$('apply_link').onclick=()=>send(['link_max','data_limit_gb']);
async function datause(){try{const r=await fetch(location.origin+'/api/link');const k=await r.json();
 $('datause').textContent=k.today_mb+' MB today, '+(k.month_mb/1000).toFixed(2)+' GB this month'+
 (k.cap!==k.link_max?' - picture now lowered to '+k.cap_name+(k.why?' ('+k.why+')':''):'');}catch(e){}}
datause();setInterval(datause,15000);
$('apply_trk').onclick=()=>send(['trk_min_sat','trk_min_val','trk_max_kn','trk_coast_s','trk_trail_min','alarms_to_oceaneye','ai_on','ai_min_sure','ho_wait_min']);
$('apply_rec').onclick=()=>send(['rec_on','rec_interval','rec_max_gb']);
async function recst(){try{const r=await fetch(location.origin+'/api/rec/status');const s=await r.json();
 $('recst').textContent=s.count+' pictures, '+(s.bytes/1073741824).toFixed(2)+' GB used ('+s.used_pct+'%)'+
 (s.covers_days?' - the limit holds about '+s.covers_days+' days at this rate':'')+(s.error?' - '+s.error:'');}catch(e){}}
recst();setInterval(recst,10000);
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


LOGIN_CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#0b1622;color:#cde;margin:0;display:flex;
min-height:100vh;align-items:center;justify-content:center}
form{background:#132233;border:1px solid #2a4560;border-radius:8px;padding:24px 28px;width:300px;max-width:86vw}
h1{font-size:20px;margin:0 0 2px}.s{color:#8ab;font-size:13px;margin-bottom:16px}
label{display:block;font-size:13px;margin:10px 0 3px}input{width:100%;box-sizing:border-box;font-size:16px;padding:7px;
background:#0b1622;color:#eef;border:1px solid #3a5878;border-radius:4px}
button{margin-top:16px;width:100%;font-size:16px;padding:9px;background:#1f7a3a;color:#fff;border:0;border-radius:4px;cursor:pointer}
#m{color:#ff8a65;font-size:13px;min-height:18px;margin-top:10px}.w{color:#ffb74d;font-size:12px;margin-top:12px}"""
LOGIN_JS = r"""const q=new URLSearchParams(location.search),nx=q.get('next')||'/';
const go=/^\/(?![\/\\])/.test(nx)?nx:'/';
$=id=>document.getElementById(id);$('f').onsubmit=async ev=>{ev.preventDefault();$('b').disabled=true;$('m').textContent='';
 try{const r=await fetch(location.origin+'/login',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({name:$('n').value.trim(),password:$('p').value})});const j=await r.json();
  if(!r.ok)throw new Error(j.error||'Sign-in failed');location.replace(go);}
 catch(e){$('m').textContent=e.message;$('p').value='';$('p').focus();$('b').disabled=false;}};$('n').focus();"""


def login_page(site, https):
    warn = "" if https else ('<div class="w">\u26a0 This connection is not encrypted (no HTTPS): the password can be '
                             'read on the network. Ask the administrator to turn on HTTPS.</div>')
    body = (f'<form id="f"><h1>RadarLink</h1><div class="s">{E(site)} &middot; sign in</div>'
            '<label for="n">User name</label><input id="n" autocomplete="username" required>'
            '<label for="p">Password</label><input id="p" type="password" autocomplete="current-password" required>'
            f'<button id="b">Sign in</button><div id="m"></div>{warn}</form>')
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RadarLink - sign in</title>
<style>{LOGIN_CSS}</style></head><body>{body}<script>{LOGIN_JS}</script></body></html>"""


def denied_page(msg):
    return _page("RadarLink - not allowed", "body{font-family:Segoe UI,Arial,sans-serif;background:#0b1622;color:#cde;padding:30px}"
                 "a{color:#7cf}", f"<h2>Not allowed</h2><p>{E(msg)}</p><p>Ask the RadarLink administrator "
                 f"(at the radar PC) if you need it.</p><p>{_NAV}</p>")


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


# ------------------------------------------------------------------ playback
PB_CSS = """
body{margin:0;background:#000;color:#cfe;font-family:sans-serif;font-size:15px}
a{color:#9cf}#hd{padding:6px;font-size:14px;text-align:center}.dim{color:#585}
#st{font-size:13px;color:#aca;text-align:center;padding:2px 6px}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:center;padding:4px}
button,select{font-size:16px;background:#122;color:#dfd;border:1px solid #355;border-radius:6px;padding:6px 10px;
 min-height:40px;cursor:pointer}button.p{background:#1a4d2a}button:disabled{opacity:.4}
#tm{font-family:monospace;font-size:16px;color:#fff;min-width:210px}
#sl{width:min(96vw,1000px);height:28px}
#wrap{position:relative;display:inline-block;line-height:0}#pw{text-align:center}
#pic{display:block;max-width:100vw;max-height:66vh;background:#000}
#ov{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none}
#ex{max-width:1000px;margin:6px auto;padding:6px;border-top:1px solid #244}
#msg{text-align:center;min-height:18px;font-size:14px}.note{color:#8a8;font-size:13px}
#none{display:none;text-align:center;padding:40px;color:#aca}"""

PB_BODY = f"""
<div id="hd"><b>RadarLink playback</b> <span class="dim">by {E(about.DESIGNER)}</span> &middot; {_NAV}</div>
<div id="st"></div>
<div class="bar"><select id="day" title="Day"></select>
<button id="first" title="First picture of the day">&#9198;</button><button id="prev" title="Previous (left arrow)">&#9664;</button>
<button class="p" id="play" title="Play / pause (space)">&#9654; Play</button>
<button id="next" title="Next (right arrow)">&#9654;</button><button id="last" title="Latest picture">&#9197;</button>
<select id="spd" title="Playback speed"><option value="1">1 picture/s</option><option value="2" selected>2 pictures/s</option>
<option value="5">5 pictures/s</option><option value="10">10 pictures/s</option></select>
<span id="tm"></span><span id="op" class="note"></span></div>
<div class="bar"><input type="range" id="sl" min="0" max="0" value="0"></div>
<div id="none">Nothing recorded yet. Recording starts when RadarLink is streaming
(turn it on in the RadarLink window, Recording tab).</div>
<div id="pw"><div id="wrap"><img id="pic" alt="recorded radar picture">
<svg id="ov" xmlns="http://www.w3.org/2000/svg"><g id="tg"></g><g id="tk"></g></svg></div></div>
<div id="ex"><div class="bar"><b>Export</b>
<button id="seta">Set start</button><span id="a" class="note">-</span>
<button id="setb">Set end</button><span id="b" class="note">-</span>
<select id="fmt"><option value="mp4">MP4 video</option><option value="gif">GIF animation</option></select>
<select id="fps"><option value="2">2 pictures/s</option><option value="5" selected>5 pictures/s</option>
<option value="10">10 pictures/s</option></select>
<button class="p" id="exp">Export clip</button><button id="save">Save this picture</button></div>
<div id="msg"></div>
<div class="note" style="text-align:center">Saved pictures and clips carry the RadarLink credit and the time.
Recorded pictures are what was sent (capture area applied).</div></div>"""

PB_JS = wmk.DRAW_JS + r"""
const $=id=>document.getElementById(id), SVG='http://www.w3.org/2000/svg';
let DAYS=[],T=[],i=0,playing=false,tmr=null,A=null,B=null,loading=false;
function msg(t,bad){const m=$('msg');m.textContent=t;m.style.color=bad?'#f88':'#cfc';}
async function J(u){const r=await fetch(location.origin+u);const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j;}
function gb(b){return (b/1073741824).toFixed(2);}
function status(s){$('st').textContent=(s.on?'Recording ON':'Recording OFF')+' - one picture every '+(s.interval<60?s.interval+' s':s.interval/60+' min')+' | '+
 s.count+' pictures | '+gb(s.bytes)+' of '+gb(s.max_bytes)+' GB ('+s.used_pct+'%)'+
 (s.oldest_local?' | from '+s.oldest_local+' to '+s.newest_local+' '+s.tz_label:'')+
 (s.covers_days?' | the limit holds about '+s.covers_days+' days at this rate':'')+(s.error?' | '+s.error:'');}
async function loadDays(keep){const j=await J('/api/rec/days');status(j.status);DAYS=j.days;const d=$('day'),cur=d.value;
 d.replaceChildren();for(const x of DAYS){const o=document.createElement('option');o.value=x.day;o.textContent=x.day+' ('+x.count+')';d.appendChild(o);}
 $('none').style.display=DAYS.length?'none':'block';$('pw').style.display=DAYS.length?'':'none';
 if(!DAYS.length)return;d.value=keep&&DAYS.some(x=>x.day===cur)?cur:DAYS[DAYS.length-1].day;}
async function loadDay(toEnd){const j=await J('/api/rec/list?day='+$('day').value);const atEnd=i>=T.length-1;T=j.times;
 $('sl').max=Math.max(0,T.length-1);if(toEnd||atEnd)i=T.length-1;i=Math.min(i,T.length-1);show();}
function show(){if(!T.length)return;$('sl').value=i;const t=T[i];loading=true;$('pic').src='/rec/frame?t='+t;
 J('/api/rec/meta?t='+t).then(m=>{$('tm').textContent=m.local;const o=m.operator;
 $('op').textContent=o===undefined?'':o?'Operator: '+o.rank+' '+o.name+' (No. '+o.number+')':'No operator selected';draw(m);}).catch(()=>{});}
function draw(m){const g=$('tg');g.replaceChildren();$('ov').setAttribute('viewBox','0 0 '+(m.w||1)+' '+(m.h||1));
 const s=(m.w||800)/800,col={normal:'#4f4',danger:'#f33',stale:'#aaa'};
 for(const p of m.points||[]){const c=col[p.style]||'#4f4';
  const e=(t,a)=>{const x=document.createElementNS(SVG,t);for(const k in a)x.setAttribute(k,a[k]);g.appendChild(x);return x;};
  e('circle',{cx:p.x,cy:p.y,r:Math.max(5,7*s),fill:'none',stroke:c,'stroke-width':1.6*s});
  if(p.vx!==p.x||p.vy!==p.y)e('line',{x1:p.x,y1:p.y,x2:p.vx,y2:p.vy,stroke:c,'stroke-width':1.6*s});
  const tx=e('text',{x:p.x+9*s,y:p.y-6*s,fill:c,'font-size':12*s,'font-family':'sans-serif'});tx.textContent=(p.num+' '+(p.name||'')).trim();}
 drawMarks($('tk'),m.tracks,m.marks,labF()||MK.def,m.w||800,m.h||800);}
$('pic').onload=$('pic').onerror=()=>{loading=false;if(playing){clearTimeout(tmr);tmr=setTimeout(step,1000/Number($('spd').value));}};
function step(){if(i<T.length-1){i++;show();}else play(false);}
function play(on){playing=on;$('play').innerHTML=on?'&#10074;&#10074; Pause':'&#9654; Play';clearTimeout(tmr);
 if(on){if(i>=T.length-1)i=0;show();}}
$('play').onclick=()=>play(!playing);
$('prev').onclick=()=>{play(false);if(i>0){i--;show();}};$('next').onclick=()=>{play(false);if(i<T.length-1){i++;show();}};
$('first').onclick=()=>{play(false);i=0;show();};$('last').onclick=()=>{play(false);i=T.length-1;show();};
$('sl').oninput=()=>{play(false);i=Number($('sl').value);show();};
$('day').onchange=()=>{play(false);i=0;loadDay(false);};
document.addEventListener('keydown',e=>{if(e.target.tagName==='SELECT')return;
 if(e.key==='ArrowLeft')$('prev').onclick();else if(e.key==='ArrowRight')$('next').onclick();
 else if(e.key===' '){e.preventDefault();play(!playing);}});
function lbl(t){return t?$('tm').textContent:'-';}
$('seta').onclick=()=>{A=T[i];$('a').textContent=lbl(A);};$('setb').onclick=()=>{B=T[i];$('b').textContent=lbl(B);};
$('save').onclick=()=>{if(T.length)location.href='/rec/frame?credit=1&t='+T[i];};
$('exp').onclick=async()=>{if(A==null||B==null){msg('Set the start and the end first (move to a picture, then press Set start / Set end)',true);return;}
 const n=T.filter(t=>t>=Math.min(A,B)&&t<=Math.max(A,B)).length;msg('Exporting '+n+' pictures, please wait...');$('exp').disabled=true;
 try{const r=await fetch(location.origin+`/rec/export?from=${A}&to=${B}&fmt=${$('fmt').value}&fps=${$('fps').value}`);
  if(!r.ok)throw new Error((await r.json()).error);const blob=await r.blob();
  const name=(r.headers.get('Content-Disposition')||'').match(/filename="([^"]+)"/);
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name?name[1]:'radar_clip';document.body.appendChild(a);a.click();
  setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},2000);msg('Exported '+(blob.size/1048576).toFixed(1)+' MB');}
 catch(e){msg('Export failed: '+e.message,true);}finally{$('exp').disabled=false;}};
(async()=>{try{await loadDays(false);if(DAYS.length)await loadDay(true);}catch(e){msg('Cannot read the recordings: '+e.message,true);}})();
setInterval(async()=>{if(playing)return;try{await loadDays(true);if(DAYS.length)await loadDay(false);}catch(e){}},30000);"""


def playback():
    return _page("RadarLink playback", PB_CSS, PB_BODY, PB_JS)
