#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Web pages served by radarlink_server: live view, settings, about & help, control."""
import html

import radarlink_about as about
import radarlink_weblayout as wlay
import radarlink_webmarks as wmk

E = html.escape

_FOOT = (f'<div class="foot">{E(about.DESIGNED_BY)} &middot; Version {E(about.VERSION)} &middot; '
         f'{E(about.COPYRIGHT)}</div>')
PAGES = (("/", "Live", ""), ("/playback", "Playback", ""), ("#snapshot", "Snapshot", ""), ("/control", "Remote control", "rl-oper"),
         ("/settings", "Settings", "rl-admin"), ("/about", "Help", ""))

TOP_CSS = """
#top{position:relative;z-index:8;text-align:left;font-family:Segoe UI,Arial,sans-serif;background:#0b1411;color:#dfe9e4;border-bottom:1px solid #2b3d36;line-height:1.3}
#top .r1{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:0 12px;padding:3px 12px}
#top .br{color:#b9cbc3;text-decoration:none;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#top .br b{font-size:17px;font-weight:600;color:#6fdca6}
#top .si{font-size:18px;font-weight:600;color:#fff;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:44vw}
#top .us{display:flex;gap:6px;align-items:center;justify-content:flex-end;white-space:nowrap}
#top .r2{display:flex;align-items:center;padding:0 12px 0 4px;border-top:1px solid #1b2a24}
#top button{font:14px Segoe UI,Arial,sans-serif;min-height:28px;padding:2px 10px;background:none;color:#dfe9e4;
 border:1px solid #2b3d36;border-radius:6px;cursor:pointer}#top button:hover{border-color:#4cc38a}
#top nav{display:flex;gap:2px;overflow-x:auto;min-width:0}#top nav a{color:#b9cbc3;text-decoration:none;font-size:15px;padding:5px 9px 4px;
 border-bottom:3px solid transparent;white-space:nowrap}#top nav a:hover{color:#fff}#top nav a.on{color:#fff;border-color:#4cc38a}
#top .warn,.rl-sec .warn{color:#f2b872;border-color:#7a5a2a}
#rlpop{display:none;position:fixed;inset:0;background:#000a;z-index:20;align-items:center;justify-content:center;font:15px Segoe UI,Arial,sans-serif}
#rlpop.on{display:flex}#rlpop>div{background:#0f1c17;color:#dfe9e4;border:1px solid #2b3d36;border-radius:10px;padding:18px 20px;width:340px;
 max-width:90vw;max-height:90vh;overflow:auto;box-sizing:border-box;text-align:left;line-height:1.45}
#rlpop h3{margin:0 0 10px;font-size:17px}#rlpop p{margin:8px 0;color:#b9cbc3;font-size:14px}#rlpop .ad{font-size:18px;font-weight:600;word-break:break-all;user-select:all}
#rlpop img{display:block;margin:12px auto;background:#fff;border-radius:6px;max-width:230px}
#rlpop label{display:flex;gap:10px;align-items:center;min-height:36px;cursor:pointer}#rlpop input{width:18px;height:18px}
#rlpop .bt{display:flex;gap:8px;justify-content:flex-end;margin-top:14px;flex-wrap:wrap}
#rlpop button{font:15px Segoe UI,Arial,sans-serif;min-height:38px;padding:4px 14px;background:#16261f;color:#dfe9e4;border:1px solid #2b3d36;border-radius:6px;cursor:pointer}
#rlpop button.p{background:#1a7f37;border-color:#2f9a50;color:#fff}#rlpop hr{border:0;border-top:1px solid #2b3d36;margin:8px 0}
.foot{font-size:12px;color:#7d948a;padding:10px 6px;text-align:center;line-height:1.4}
#top nav{scrollbar-width:none}#top nav::-webkit-scrollbar{display:none}
body.live .rl-sec .tx{display:none}
@media(max-width:1000px){.rl-sec .tx{display:none}}
@media(max-width:760px){#top .r1{grid-template-columns:minmax(0,1fr) auto;padding:3px 6px;gap:0 6px}#top .si{grid-area:1/1;text-align:left;font-size:15px;max-width:none}
 #top .br{grid-area:2/1;font-size:10px;letter-spacing:-.1px}#top .br b{font-size:10px;letter-spacing:-.1px}#top .us{grid-area:1/2/3/3;gap:4px}#top .r2{padding:0}
 #top nav a{padding:5px 7px 4px;font-size:14px}#top button{font-size:13px;padding:2px 7px}
 #rluser{max-width:19vw;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}"""


def top(page, status=""):
    """The two bars at the top of every page: credit, site and user; the menu and (live view) the status and buttons."""
    links = "".join(f'<a href="{E(h)}" class="{c}{" on" if h == page else ""}"{" id=snaplink" if h == "#snapshot" else ""}>{E(t)}</a>'
                    for h, t, c in PAGES)
    return (f'<header id="top"><div class="r1"><a class="br" href="/"><b>{E(about.APP_NAME)}</b> by {E(about.DESIGNER)}</a><span class="si" id="rlsite"></span>'
            f'<span class="us"><span class="rl-sec"></span><button id="rluser" title="Web address of this site">Web address</button>'
            f'<button id="rlout" style="display:none">Sign out</button></span></div><div class="r2"><nav>{links}</nav>{status}</div></header><div id="rlpop"></div>')


# every page: who is signed in, sign out, snapshot, web address; links the account cannot use are hidden
_ME_JS = r"""{const F=window.fetch;window.fetch=(...a)=>F(...a).then(r=>{if(r.status===401&&!/\/login$/.test(String(a[0])))
 location.href='/login?next='+encodeURIComponent(location.pathname+location.search);return r;});}
const RL={sec:[],id:x=>document.getElementById(x),SS:(()=>{try{return window.sessionStorage;}catch(e){return {removeItem(){}};}})(),
 LS:(()=>{try{return window.localStorage;}catch(e){return {};}})(),
 // a small window over the page. build(box) adds the content; buttons: [[text, function or null, main]]
 pop(title,build,buttons){const o=RL.id('rlpop'),d=document.createElement('div');o.replaceChildren(d);const h=document.createElement('h3');h.textContent=title;
  d.append(h);build(d);const b=document.createElement('div');b.className='bt';d.append(b);
  for(const[t,f,m]of buttons){const x=document.createElement('button');x.textContent=t;if(m)x.className='p';x.onclick=()=>{o.classList.remove('on');if(f)f();};b.append(x);}
  d.onclick=e=>e.stopPropagation();o.onclick=()=>o.classList.remove('on');o.classList.add('on');},
 p(d,t,c){const x=document.createElement('p');x.textContent=t;if(c)x.className=c;d.append(x);return x;},
 copy(t){const done=()=>{};if(navigator.clipboard&&window.isSecureContext)return navigator.clipboard.writeText(t).then(done,done);
  const i=document.createElement('textarea');i.value=t;document.body.append(i);i.select();try{document.execCommand('copy');}catch(e){}i.remove();},
 address(){const u=location.origin;RL.pop('Web address',d=>{RL.p(d,u,'ad');const i=document.createElement('img');i.alt='QR code';i.src='/qr.png?u='+encodeURIComponent(u);d.append(i);
  RL.p(d,'Open this address, or point a phone camera at the code, on a device in the same network. A user name and password may be needed.');},[['Copy',()=>RL.copy(u),true],['Close']]);},
 account(){const[n,r]=RL.me;RL.pop('Account',d=>{RL.p(d,n,'ad');if(n.toLowerCase()!==r.toLowerCase())RL.p(d,r);},[['Web address',()=>RL.address()],['Sign out',()=>RL.out(),true],['Close']]);},
 out(){RL.SS.removeItem('rl_al');fetch(location.origin+'/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(r=>{if(!r.ok)throw 0;location.href='/login'+(RL.ses?'':'?out=1');})
  .catch(()=>RL.pop('Not signed out',d=>RL.p(d,'The radar site did not answer. Try again, or close all browser windows.'),[['Close']]));},
 snapshot(){let f='';try{const v=JSON.parse(RL.LS.rl_lab);if(Array.isArray(v))f='&f='+(v.join(',')||'none');}catch(e){}
  const was=RL.LS.rl_snap||'1',go=l=>{RL.LS.rl_snap=l;window.open('/snapshot?labels='+l+(l==='1'?f:''),'_blank');};
  RL.pop('Snapshot',d=>RL.p(d,'What should the picture show? Both show the time and the operator.'),
   [['With tracks and labels',()=>go('1'),was==='1'],['Radar picture only',()=>go('0'),was==='0'],['Cancel']]);}};
RL.id('rluser').onclick=()=>RL.me?RL.account():RL.address();RL.id('snaplink').onclick=e=>{e.preventDefault();RL.snapshot();};
RL.id('rlout').onclick=()=>RL.out();
document.addEventListener('keydown',e=>{if(e.key==='Escape')RL.id('rlpop').classList.remove('on');});
fetch(location.origin+'/api/me').then(r=>r.json()).then(j=>{const R=j.roles.indexOf(j.role),N={admin:'Administrator',operator:'Operator',viewer:'Viewer'}[j.role]||j.role;
 RL.id('rlsite').textContent=j.site||'';RL.ses=j.session;
 if(j.login&&j.name){const b=RL.id('rluser');RL.me=[j.name,N];b.textContent=j.name.toLowerCase()===j.role?N:j.name+' \u00b7 '+N;b.title='Your account: web address, sign out';RL.id('rlout').style.display='';}
 document.querySelectorAll('.rl-sec').forEach(e=>{const add=(t,title,text)=>{RL.sec.push(t);const b=document.createElement('button');b.className='warn';b.title=t;const x=document.createElement('span');x.className='tx';x.textContent=' '+t;b.append('\u26a0',x);
   b.onclick=()=>RL.pop(title,d=>RL.p(d,text),[['Close']]);e.append(b,' ');};
  if(!j.login)add('Sign-in is off','Sign-in is off','Anyone on the network can watch this site and change its settings. The administrator can turn on "Require sign-in" at the radar PC (Network tab).');
  if(!j.https)add('Not encrypted','The connection is not encrypted','Pictures and passwords can be read on the network. The administrator can turn on HTTPS at the radar PC (Network tab).');
  else{const x=document.createElement('span');x.textContent='\u{1F512}';x.title='Encrypted connection (HTTPS)';e.append(x);}});
 document.querySelectorAll('.rl-admin').forEach(e=>{if(R<2)e.style.display='none';});
 document.querySelectorAll('.rl-oper').forEach(e=>{if(j.login&&R<1)e.style.display='none';});}).catch(()=>{});
"""


def _page(title, css, body, script="", foot=_FOOT, page=None, status=""):
    """page: its address in the menu; None = a page without the top bar."""
    bar = "" if page is None else top(page, status)
    me = "" if page is None else _ME_JS
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title><style>
{css}{TOP_CSS}</style></head><body>{bar}{body}{foot}<script>{me}{script}</script></body></html>"""


# ------------------------------------------------------------------ live view
VIEWER_CSS = """
body{margin:0;background:#000;color:#cfe3da;font-family:Segoe UI,Arial,sans-serif;text-align:center;overflow-x:hidden}
a{color:#8fd0ff}#s{flex:1;display:flex;align-items:center;gap:4px 8px;font-size:14px;color:#b9cbc3;white-space:nowrap;padding-left:12px}#s .sp{flex:1}
#st{flex:0 1 270px;min-width:150px;font:inherit;text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#s #st{border-color:transparent;padding:2px 6px}#s #st:hover{border-color:#2b3d36}#s #st.ok{color:#6fdca6}#s #st.warn{color:#f2b872}
#s #st.bad{color:#fff;background:#a11;border-color:#f66;font-weight:600;flex:0 0 auto}#st.in{animation:stin .35s}@keyframes stin{from{opacity:0;transform:translateY(5px)}}
@media(prefers-reduced-motion:reduce){#st.in{animation:none}}
#s button{font:14px Segoe UI,Arial,sans-serif;min-height:28px;padding:2px 10px;background:none;color:#dfe9e4;border:1px solid #2b3d36;border-radius:6px;cursor:pointer}
#below #s{flex-wrap:wrap;justify-content:center;padding:6px;white-space:normal}#below #s button,#below #lk{min-height:36px}#below #s .sp{flex-basis:100%;height:0}#below #st{flex:1 1 100%;text-align:center}
@media(max-width:1480px){#s .lq{display:none}}
#s button.off{color:#f2b872;border-color:#7a5a2a}
#wrap{position:relative;display:inline-block;line-height:0}
#v{display:block;max-width:100vw;max-height:calc(100vh - 74px);background:#000}
#lk{background:#0b1411;color:#dfe9e4;border:1px solid #2b3d36;border-radius:6px;font-size:14px;min-height:28px}
body.tg.tb #v{max-height:60vh}
#ov,#bx{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none}
#ov .t{pointer-events:auto;cursor:pointer}
#bx img{position:absolute;image-rendering:auto;border:1px solid #555;box-sizing:border-box}
#clock{color:#fff;font-size:14px;font-variant-numeric:tabular-nums}
#nfn{position:absolute;left:25%;right:25%;top:4px;font:10px sans-serif;color:#ccc;line-height:1.2;display:none;
 text-shadow:0 0 3px #000}
#info{position:absolute;display:none;background:#012c;color:#dfd;font:12px sans-serif;line-height:1.4;
 padding:6px 8px;border:1px solid #4a4;border-radius:4px;text-align:left;pointer-events:auto;z-index:3}
@keyframes bl{50%{opacity:.15}}.danger{animation:bl 1s step-start infinite}
#tp{display:none;max-width:1000px;margin:4px auto;text-align:left;font-size:13px;padding:0 6px}
body.tg.tb #tp{display:block}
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
#snd{color:#fc3;cursor:pointer;font-size:13px}
#tt{display:none;max-width:1000px;margin:4px auto;text-align:left;font-size:13px;padding:0 6px}body.tb #tt.on{display:block}
.th{display:flex;align-items:center;gap:8px;margin:4px 0}.th .x{margin-left:auto}#tp button{font-size:14px;min-height:32px;background:#122;color:#fff;border:1px solid #2b3d36;border-radius:5px;padding:3px 9px;cursor:pointer}
#tt .alarm td{color:#fc3}#tt .danger td{color:#f66}
.k{pointer-events:auto;cursor:pointer}""" + wmk.CSS + wlay.CSS

_STATUS = """<div id="s"><button id="st" title="Show all messages"></button><span id="clock"></span><span id="rgi"></span><span class="sp"></span>
<button id="bal" title="Alert messages and sound on this screen">Alerts off</button><button id="btt">Tracks</button>
<button id="bsh">Show / Hide</button><label><span class="lq">Picture quality </span><select id="lk" aria-label="Picture quality" title="For this browser. Lower settings use less data. Data only shows tracks and labels without the picture.">
<option value="auto">Automatic</option><option value="high">High</option><option value="medium">Medium</option>
<option value="low">Low</option><option value="data">Data only</option></select></label></div>"""

VIEWER_BODY = f"""
<div id="al"></div>
<div id="wrap"><div id="hint"></div><div id="vp"><div id="zm"><canvas id="v" width="800" height="800"></canvas>
<svg id="ov" xmlns="http://www.w3.org/2000/svg"><path id="donut" fill-rule="evenodd"/><g id="bk"></g><g id="tg"></g><g id="ts"></g><g id="tk"></g><g id="tz"></g></svg></div>{wmk.VIEW_HTML[0]}
<div id="zc" class="min"><button id="tadd" title="New track: tap an echo" style="display:none">&#10010; Track</button>
<button id="mark" title="Groups, places, guard zones and labels">Mark</button>
<button id="rng" title="Range of the radar now" style="display:none">Range</button>
<span id="zl">100%</span><button id="zo" title="Zoom out">&minus;</button>
<button id="zi" title="Zoom in">+</button><button id="zf" title="Whole picture">Fit</button><button id="zff" title="Only the radar picture">Full screen</button></div></div>
<div id="bx"></div><div id="nfn">{E(about.NOT_FOR_NAVIGATION)}</div><div id="info"></div></div>{wmk.VIEW_HTML[1]}
<div id="below"></div>{wlay.HTML}
<div id="tt"><div class="th"><b>Tracks</b> <span id="snd"></span><button class="x">&#10005; Close</button></div><table><thead><tr><th>No.</th><th>Name</th><th>Type</th><th>Identity</th><th>Bearing (°)</th>
<th>Range (NM)</th><th>Speed (kn)</th><th>Course (°)</th><th>CPA (NM)</th><th>TCPA (min)</th><th>State</th><th>Note</th></tr></thead><tbody id="ttb"></tbody></table></div>
<div id="tp"><div class="th"><b>Radar targets</b><button class="x">&#10005; Close</button></div><div id="own"></div><table><thead><tr><th>No.</th><th>Name</th><th>Bearing (°)</th><th>Range (NM)</th>
<th>Speed</th><th>Course (°)</th><th>CPA</th><th>TCPA (min)</th><th>Status</th><th>Age</th></tr></thead>
<tbody id="tb"></tbody></table><div id="ns" class="dim"></div></div>"""

VIEWER_JS = wmk.DRAW_JS + r"""
const $=id=>document.getElementById(id), SVG='http://www.w3.org/2000/svg';
const n=(v,d=1)=>v==null?'-':v.toFixed(d);
const LS=window.localStorage||{};
// view preferences of this browser (set on the settings page, "This browser's live view")
// Show / Hide: kept in this browser. Alerts: kept until sign-out; they start as the administrator chose (off when new)
const SHOW={tb:['Tracks table',1],lb:['Labels beside targets',1],ov:['Radar targets',1],bx:['Data boxes',1],inf:['Time and operator',1]};
const on=k=>LS['rl_'+k]!=='0';let AL=null;
const alerts=()=>AL||(O&&O.alert_start)||'off';
function setAlerts(v){AL=v;try{sessionStorage.setItem('rl_al',v);}catch(e){}shown();if(O)alarms();}
try{AL=sessionStorage.getItem('rl_al');}catch(e){}
function shown(){prefs();document.body.classList.toggle('tb',on('tb'));$('clock').style.display=on('inf')?'':'none';
 const a=alerts(),b=$('bal');b.textContent=a==='off'?'Alerts off':a==='full'?'Alerts on':'Alerts on (no sound)';b.classList.toggle('off',a==='off');
 const c=O?(O.tracks||[]).length+((O.marks||{}).groups||[]).length+(O.serial&&O.serial.enabled?O.targets.length:0):0;$('btt').textContent='Tracks'+(c?' ('+c+')':'');
 if(O&&G){drawDonut();draw();drawTracks();placeBoxes();}}
function setShow(k,v){LS['rl_'+k]=v?'1':'0';delete LS.rl_was;shown();}
$('bal').onclick=()=>setAlerts(alerts()==='off'?'full':'off');$('btt').onclick=()=>setShow('tb',!on('tb'));
for(const x of document.querySelectorAll('.th .x'))x.onclick=()=>setShow('tb',false);
$('bsh').onclick=()=>RL.pop('Show / Hide',d=>{const box=(t,v,f)=>{const l=document.createElement('label'),i=document.createElement('input');i.type='checkbox';i.checked=v;
  i.onchange=()=>f(i.checked);l.append(i,t);d.append(l);return i;};
 for(const k in SHOW)box(SHOW[k][0],on(k),v=>setShow(k,v));d.append(document.createElement('hr'));
 const m=box('Alert messages',alerts()!=='off',v=>{setAlerts(v?'message':'off');s.checked=false;}),s=box('Alert sound',alerts()==='full',v=>{setAlerts(v?'full':'message');m.checked=true;});},
 [...(O&&!O.operator?[['Label details',()=>labelsForm()]]:[]),[LS.rl_was?'Restore the display':'Clean picture',()=>{if(LS.rl_was){const w=JSON.parse(LS.rl_was);delete LS.rl_was;for(const k in w)LS['rl_'+k]=w[k];}
  else{const w={};for(const k in SHOW){w[k]=on(k)?'1':'0';LS['rl_'+k]='0';}LS.rl_was=JSON.stringify(w);setAlerts('off');}shown();}],['Close',null,true]]);
const P={};function prefs(){P.oc=LS.rl_oc||'#000000';P.ov=LS.rl_ov!=='0';P.bx=LS.rl_bx!=='0';P.bp=LS.rl_bp||'side';
 $('bx').style.display=P.bx?'':'none';}
let G=null, O=null;
window.addEventListener('storage',shown);setTimeout(shown,0);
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
  if(O.labels&&on('lb')){const t=el('text',{x:p.x+9*s,y:p.y-6*s,fill:c,'font-size':12*s,'font-family':'sans-serif'},gg);
   t.textContent=(p.num+' '+(p.name||'')).trim();}
  gg.onclick=ev=>{ev.stopPropagation();info(p.num,ev);};}}
function info(num,ev){const t=(O.targets||[]).find(t=>t.num===num);if(!t)return;const b=$('info');
 b.replaceChildren();const rows=[['Target',t.num+(t.name?' '+t.name:'')],['Bearing',n(t.brg)+'°'+(t.brg_ref==='R'?' R':'')],
 ['Range',n(t.dist,2)+' '+(t.units||'N')],['Speed',n(t.spd)],['Course',n(t.crs)+'°'],['CPA',n(t.cpa,2)],
 ['TCPA',n(t.tcpa)+' min'],['Status',t.status||''],['Age',t.age_s+' s']];
 for(const[k,v]of rows){const d=document.createElement('div');d.textContent=k+': '+v;b.appendChild(d);}
 const w=$('wrap').getBoundingClientRect();b.style.left=Math.min(ev.clientX-w.left+10,w.width-160)+'px';
 b.style.top=Math.max(ev.clientY-w.top-20,0)+'px';b.style.display='block';}
document.addEventListener('click',()=>$('info').style.display='none');
function table(){const tb=$('tb');tb.replaceChildren();const o=O.own||{};
 $('own').textContent='Own ship: heading '+n(o.hdg)+'\u00b0, course '+n(o.crs??o.cog)+'\u00b0, speed '+n(o.spd??o.sog)+
  (o.lat!=null?'  '+o.lat.toFixed(4)+', '+o.lon.toFixed(4):'')+'   | '+O.targets.length+' targets | Range '+
  n(G.range_nm,2)+' NM '+G.orientation+'-up ('+G.range_source+')';
 for(const t of O.targets){const tr=document.createElement('tr');
  for(const c of [t.num,t.name||'',n(t.brg)+(t.brg_ref==='R'?'R':''),n(t.dist,2),n(t.spd),n(t.crs),n(t.cpa,2),n(t.tcpa),t.status||'',t.age_s+'s']){
   const td=document.createElement('td');td.textContent=c;tr.appendChild(td);}tb.appendChild(tr);}
 const s=O.serial;$('ns').textContent='Serial '+s.port+' @ '+s.baud+': '+(s.connected?'connected':'not connected')+
  ' | '+s.rate+' sentences/s | NMEA TCP port '+s.tcp_port+' ('+s.tcp_clients+' clients)'+(s.error?' | '+s.error:'');}
const opn=o=>o.rank+' '+o.name+' (No. '+o.number+')';
// ---- message area: one message at a time, the next after 4 s. Signal loss stays until it is over. Press: all messages
const MS={};let mi=0,mt=0,mh=false;
function say(k,t,c){if(t)MS[k]=[t,c||''];else delete MS[k];}
function msgs(){if(MS.lost)return [MS.lost];if(MS.still)return [MS.still];const m=['sig','net','duty','link'].filter(k=>MS[k]).map(k=>MS[k]);for(const t of RL.sec)m.push(['\u26a0 '+t,'warn']);return m;}
function msgShow(next){const m=msgs(),e=$('st');if(!m.length)return;if(next)mi++;mi%=m.length;const[t,c]=m[mi];
 if(e.textContent!==t)e.textContent=t;e.className=c;if(next&&m.length>1){void e.offsetWidth;e.classList.add('in');}}
setInterval(()=>{if(!mh&&++mt>=4){mt=0;msgShow(true);}},1000);
$('st').onmouseenter=()=>{mh=true;};$('st').onmouseleave=()=>{mh=false;mt=0;};
$('st').onclick=()=>{mh=false;RL.pop('Messages',d=>{for(const[t]of msgs())RL.p(d,t);},[['Close']]);};
document.body.classList.add('live');
function duty(){say('duty',!O.login||!on('inf')?'':O.duty?'Operator on duty: '+opn(O.duty):'\u26a0 No operator selected',O.duty?'':'warn');msgShow();}      // the operator is sent to signed-in users only
let OT=0,MODE=null;                 // time of the last good update: alarms only sound while RadarLink is reachable
function drawTracks(){drawMarks($('tk'),O.tracks,O.marks,on('lb')?labF()||O.label_fields||MK.def:null,G.width,G.height,pick);}
async function overlay(){try{const r=await fetch(location.origin+'/api/overlay');if(!r.ok)throw new Error(r.status);
 O=await r.json();G=O.geom;OT=Date.now();
 tracks();duty();shown();
 linkInfo();
 $('ov').setAttribute('viewBox',`0 0 ${G.width} ${G.height}`);
 document.body.classList.toggle('tg',O.serial.enabled);if(O.serial.enabled)table();}catch(e){}}
overlay();setInterval(overlay,1000);
setInterval(async()=>{try{const r=await fetch(location.origin+'/status');const j=await r.json();$('clock').textContent=j.local||'';
 say('lost',j.connected?'':'\u26a0 NO SIGNAL','bad');say('still',j.frozen_s?'\u26a0 Radar picture is not changing. Check the connection.':'','bad');say('sig','Signal OK \u00b7 '+j.fps.toFixed(1)+' fps','ok');
 say('net','Delay '+(j.age_s<0?'-':j.age_s.toFixed(1)+' s')+' \u00b7 Viewers: '+j.clients);msgShow();}
 catch(e){say('lost','\u26a0 Connection lost','bad');msgShow();}},1000);
// ---- live picture: only the changed squares are sent (radarlink_live.py)
const LV=['high','medium','low','data'],LVN={high:'High',medium:'Medium',low:'Low',data:'Data only'};
const LIVE={g:'',s:-1,l:''},CID=Math.random().toString(36).slice(2,12),cv=$('v'),cx=cv.getContext('2d');
const lowest=(a,b)=>LV.indexOf(a)>=LV.indexOf(b)?a:b,sleep=ms=>new Promise(r=>setTimeout(r,ms));
$('lk').value=LS.rl_link||'auto';$('lk').onchange=()=>{LS.rl_link=$('lk').value;LIVE.s=-1;linkInfo();};
function wantLevel(){const c=LS.rl_link||'auto',k=O&&O.link;let l=c==='auto'?'high':c;
 if(k&&k.remote&&k.cap)l=lowest(l,k.cap);return l;}
function linkInfo(){const k=O&&O.link,c=LS.rl_link||'auto';let t='';
 if(k&&k.remote&&k.cap&&k.cap!=='high'&&LV.indexOf(k.cap)>LV.indexOf(c==='auto'?'high':c))
  t='Lowered to '+LVN[k.cap]+(k.why?' ('+k.why+')':' by the site');
 say('link',t&&'Picture quality: '+t[0].toLowerCase()+t.slice(1),'warn');}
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
 const k=Dw/G.width, cs=getComputedStyle(document.body),side=(document.documentElement.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight)-Dw)/2-12, beside=P.bp==='side'&&side>=70;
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
// ---- manual tracks and their alerts (changes only by signed-in operators)
function send(b){return fetch(location.origin+'/api/tracks',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify(b)}).then(async r=>{const j=await r.json();if(!r.ok)throw new Error(j.error);overlay();return j;});}
const tpost=b=>send(b).catch(e=>{alert(e.message);});
$('tadd').onclick=e=>{e.stopPropagation();setMode(MODE==='add'?null:'add');};
document.addEventListener('keydown',e=>{if(e.key==='Escape')setMode(null);});
function picXY(e){const r=$('v').getBoundingClientRect();return [(e.clientX-r.left)*G.width/r.width,(e.clientY-r.top)*G.height/r.height];}
function black(){const r=$('bk');r.replaceChildren();if(!G)return;const k=G.width/($('ov').getBoundingClientRect().width||G.width);
 for(const p of O.black||[]){const x=document.createElementNS('http://www.w3.org/2000/svg','text');x.setAttribute('x',p[0]);x.setAttribute('y',p[1]);x.setAttribute('fill','#aaa');
  x.setAttribute('text-anchor','middle');x.setAttribute('font-size',Math.max(12*k,G.width/70));x.setAttribute('font-family','sans-serif');x.textContent='Area blacked out';r.appendChild(x);}}
function tracks(){black();$('tadd').style.display=$('rng').style.display=O.operator?'':'none';$('mark').style.display=O.operator?'':'none';$('rgi').textContent=G&&!O.operator?'Range '+G.range_nm+' NM':'';
 if(!G)return;$('rng').textContent='Range '+G.range_nm+' NM';$('rng').classList.toggle('on',!!O.held);
 drawSugg($('ts'),(O.ai||{}).suggestions,G.width,suggest);drawHo($('ts'),O.handover,G.width,hoPick);if(MODE)drawShape();
 alarms();ttable();}
const sttx=t=>t.state!=='tracking'?t.state.toUpperCase():t.quality||t.state;
// range entered by the operator when the radar does not send it
const RANGES=[0.125,0.25,0.5,0.75,1,1.5,2,3,4,6,8,12,16,24,32,36,48,64,72,96];
$('rng').onclick=ev=>{ev.stopPropagation();const b=$('info');b.replaceChildren();const t=document.createElement('div');
 t.textContent=G.range_source==='RSD'?'Range '+G.range_nm+' NM is sent by the radar':'Present radar range (NM):';b.appendChild(t);
 const add=(txt,f)=>{const x=document.createElement('button');x.textContent=txt;x.onclick=e=>{e.stopPropagation();b.style.display='none';f();};b.appendChild(x);};
 if(O.held)add(G.range_nm+' NM is right - go on',()=>tpost({action:'range_ok'}));
 if(G.range_source!=='RSD'){for(const r of RANGES)add((r===G.range_nm?'\u25cf ':'')+r,()=>tpost({action:'range',nm:r}));
  add('Other...',()=>{const v=parseFloat(prompt('Range of the radar now (NM):',G.range_nm));if(v>0)tpost({action:'range',nm:v});});}
 const w=$('wrap').getBoundingClientRect();b.style.left=Math.max(0,Math.min(ev.clientX-w.left-100,w.width-260))+'px';
 b.style.top='8px';b.style.display='block';};
const SHUT=new Set();     // alert messages closed in this browser (a new alarm has a new id and shows again)
function alarms(){const all=O.alarms||[],A=alerts()==='off'?[]:all.filter(a=>!SHUT.has(a.id)),box=$('al');
 for(const id of [...SHUT])if(!all.some(a=>a.id===id))SHUT.delete(id);box.replaceChildren();
 box.classList.toggle('on',A.length>0);box.classList.toggle('quiet',A.every(a=>a.acked||!a.active));
 const held=A.filter(a=>a.kind==='check');
 for(const a of A){if(a.kind==='check'&&a!==held[0])continue;const d=document.createElement('div');const sp=document.createElement('span');
  sp.textContent=a.kind==='handover'?'⚠ '+a.text+(a.acked?' [silenced]':'')+' - '+a.age_s+' s ago':a.kind==='check'?'⚠ '+a.text+'. '+held.length+(held.length>1?' tracks':' track')+' held - '+a.age_s+' s ago':'⚠ '+a.name+' ('+a.track+'): '+a.text+(a.active?'':a.kind==='zone'?' - over':' - recovered')+(a.acked?' [silenced]':'')+' - '+a.age_s+' s ago';d.appendChild(sp);
  const t=(O.tracks||[]).concat((O.marks||{}).groups||[]).find(x=>x.id===a.track);
  if(O.operator&&t&&t.state==='check'){const x=document.createElement('button');x.textContent='Check range';
   x.onclick=e=>$('rng').onclick(e);d.appendChild(x);}
  else if(O.operator&&t&&a.kind!=='zone'){const add=(txt,f)=>{const x=document.createElement('button');x.textContent=txt;x.onclick=f;d.appendChild(x);};
   add('Reposition',()=>again(t));add('Confirm',()=>tpost({action:'confirm',id:t.id}));add('Delete',()=>dropIt(t));}
  box.appendChild(d);}
 if(A.length){const d=document.createElement('div');const x=document.createElement('button');
  if(O.operator){x.textContent='Silence';x.onclick=()=>{for(const a of A)SHUT.add(a.id);alarms();tpost({action:'silence'});};}
  else{x.textContent=alerts()==='full'?'Sound off here':'Sound on here';x.onclick=()=>setAlerts(alerts()==='full'?'message':'full');}
  d.appendChild(x);const c=document.createElement('button');c.textContent='\u2715 Close';
  c.title='Close this message here; the track stays marked';c.onclick=()=>{for(const a of A)SHUT.add(a.id);alarms();};
  d.appendChild(c);box.appendChild(d);}}
""" + wmk.EDIT_JS + r"""
// alarm sound: browsers allow it only after the page has been touched once
let AC=null;
document.addEventListener('pointerdown',()=>{if(!AC){try{AC=new (window.AudioContext||window.webkitAudioContext)();}catch(e){}}
 else if(AC.state==='suspended')AC.resume();},true);
function beep(){if(!AC||AC.state!=='running')return;const t=AC.currentTime;
 for(const k of [0,0.3]){const o=AC.createOscillator(),g=AC.createGain();o.frequency.value=880;o.connect(g);g.connect(AC.destination);
  g.gain.setValueAtTime(0.25,t+k);g.gain.setValueAtTime(0,t+k+0.18);o.start(t+k);o.stop(t+k+0.2);}}
setInterval(()=>{const fresh=Date.now()-OT<5000;
 if(!fresh&&O&&O.alarms&&O.alarms.length){O.alarms=[];O.tracks=[];O.marks={};tracks();}      // RadarLink gone: no stale alarms
 const A=(O&&O.alarms)||[],ring=fresh&&A.some(a=>a.active&&!a.acked&&!SHUT.has(a.id))&&alerts()==='full';
 $('snd').textContent=alerts()==='full'&&(!AC||AC.state!=='running')?'(tap the page to allow the alert sound)':'';if(ring)beep();},2000);"""


def viewer():
    return _page("RadarLink - Live", VIEWER_CSS, VIEWER_BODY, VIEWER_JS + wlay.JS, page="/", status=_STATUS)


# ------------------------------------------------------------------ settings
SET_CSS = """
body{margin:0;background:#0b1411;color:#dfe9e4;font-family:Segoe UI,Arial,sans-serif;font-size:15px}
main{max-width:760px;margin:auto;padding:10px 14px}a{color:#8fd0ff}
h1{font-size:22px;font-weight:600;margin:10px 0}h2{font-size:16px;color:#6fdca6;margin:24px 0 8px;padding-bottom:4px;border-bottom:1px solid #2b3d36}
.row{display:flex;align-items:center;gap:8px;margin:6px 0;flex-wrap:wrap}
.row label{min-width:150px;color:#b9cbc3}input,select,button{font-size:15px;background:#16261f;color:#dfe9e4;
border:1px solid #2b3d36;border-radius:4px;padding:5px 7px}input[type=number]{width:90px}
input[type=range]{flex:1;min-width:150px}button{cursor:pointer}button.p{background:#1a7f37;color:#fff}
.v{min-width:40px;text-align:right}.note{color:#8fa69b;font-size:13px}
#warn{display:none;background:#6b1d1d;color:#fff;padding:8px;border-radius:4px;margin:8px 0}
#msg{position:sticky;top:0;background:#123;padding:6px;display:none;border-radius:4px;z-index:5}
#ss{font-size:13px;color:#aca;white-space:pre-wrap}
#ed{max-width:100%;border:1px solid #355;cursor:crosshair;touch-action:none;background:#000}
.bxrow{display:flex;gap:6px;align-items:center;margin:4px 0;flex-wrap:wrap}
.bxrow input[type=text]{width:120px}.bxrow input[type=number]{width:70px}"""

_ALERT = '<option value="off">Off</option><option value="message">Message only</option><option value="full">Message and sound</option>'
SET_BODY = f"""<main>
<h1>Settings</h1>
<div id="warn">&#9888; Sign-in is <b>off</b>: anyone who can open this page can change the settings.
Turn on <i>Require sign-in</i> at the radar PC (Network tab).</div>
<div id="msg"></div>

<h2>Video stream</h2>
<div class="note">Changes in this section apply at once.</div>
<div class="row"><label>Frame rate (fps)</label><input type="range" id="fps" min="0.2" max="25" step="0.2"><span class="v" id="fps_v"></span></div>
<div class="row"><label>Picture quality (JPEG)</label><input type="range" id="quality" min="10" max="100" step="1"><span class="v" id="quality_v"></span></div>
<div class="row"><label>Picture size</label><input type="range" id="scale" min="0.2" max="1" step="0.05"><span class="v" id="scale_v"></span></div>
<div class="row"><label>Presets</label><button data-p="10,80,1">Local network</button>
<button data-p="5,75,1">Standard</button><button data-p="1,50,0.6">Satellite link</button></div>
<div class="row"><label>Show time on video</label><input type="checkbox" id="timestamp">
<span class="note">For VLC, recordings and other software. The live page has its own clock.</span></div>
<div class="row"><label>Time zone</label>UTC + <input type="number" id="tz_offset_h" step="0.25" min="-12" max="14"> h
Label <input type="text" id="tz_label" style="width:70px"><button id="apply_tz">Apply time zone</button>
<span class="note">Sri Lanka: 5.5. The label is optional and is shown after the time.</span></div>
<div class="row"><label>High-clarity picture (PNG)</label><input type="checkbox" id="png_on">
up to <select id="png_colours"><option>4</option><option>8</option><option>16</option><option>32</option><option>64</option></select> colours
<button id="relearn">Refresh colours</button></div>
<div class="row"><label></label><span id="swatch"></span><span class="note" id="sizes"></span></div>
<div class="note">Radar screens use few colours. PNG keeps them exact and usually needs less data than JPEG. It is used by the live page only;
VLC, the virtual camera and OceanEye use JPEG. Refresh the colours after changing the radar's colours or its day or night mode.</div>

<h2>Recording</h2>
<div class="row"><label>Record the radar picture</label><input type="checkbox" id="rec_on">
<span class="note">With the targets and the operator on duty</span></div>
<div class="row"><label>One picture every</label><select id="rec_interval"><option value="10">10 seconds</option>
<option value="30">30 seconds</option><option value="60">1 minute</option><option value="120">2 minutes</option>
<option value="300">5 minutes</option><option value="600">10 minutes</option><option value="900">15 minutes</option>
<option value="1800">30 minutes</option></select></div>
<div class="row"><label>Storage limit (GB)</label><input type="number" id="rec_max_gb" step="0.5" min="0.5" max="2000">
<span class="note">The oldest pictures are deleted first.</span></div>
<div class="row"><label></label><button class="p" id="apply_rec">Apply recording</button>
<a href="/playback">Open Playback</a></div>
<div class="row"><label></label><span class="note" id="recst"></span></div>

<h2>Live page in this browser</h2>
<div class="row"><label>Background colour</label><input type="color" id="p_oc"><span class="note">Outside the radar circle. Black: none</span></div>
<div class="row"><label>Show</label><label style="min-width:0"><input type="checkbox" id="p_ov"> Radar targets</label>
<label style="min-width:0"><input type="checkbox" id="p_bx"> Data boxes</label>
<select id="p_bp"><option value="side">Beside the picture</option><option value="over">On the picture</option></select></div>
<div class="note">Saved in this browser only. Each viewer can choose.</div>

<h2>Picture area and radar circle</h2>
<div class="row"><label>Picture area</label>
<label style="min-width:0"><input type="radio" name="area" value="full"> Full picture</label>
<label style="min-width:0"><input type="radio" name="area" value="box"> Rectangle</label>
<label style="min-width:0"><input type="radio" name="area" value="circle"> Radar circle</label></div>
<div class="row"><label>Draw on the picture</label><select id="tool"><option value="box">Rectangle (drag)</option>
<option value="circle">Radar circle (click the centre, then the edge)</option><option value="dbox">Data box (drag)</option></select>
<button id="reload">Refresh picture</button></div>
<canvas id="ed" width="640" height="480"></canvas>
<div class="note">The full captured picture is shown. Yellow: rectangle. Cyan: radar circle, also used to place targets. Magenta: data boxes.</div>
<div class="row"><label>Rectangle (pixels)</label>X <input type="number" id="crop_x"> Y <input type="number" id="crop_y">
Width <input type="number" id="crop_w"> Height <input type="number" id="crop_h"></div>
<div class="row"><label>Radar circle (pixels)</label>Centre X <input type="number" id="circle_cx"> Y <input type="number" id="circle_cy">
Radius <input type="number" id="circle_r"></div>
<div class="row"><label></label><button class="p" id="apply_area">Apply picture area</button></div>

<h2>Data boxes</h2>
<div class="note">Parts of the radar screen with text. They are sent only when they change.</div>
<div id="bxlist"></div>
<div class="row"><label>Change sensitivity</label><input type="number" id="box_threshold" step="0.5" min="0.5" max="50">
<span class="note">Higher: ignores more capture noise</span></div>
<div class="row"><label></label><button class="p" id="apply_boxes">Save data boxes</button></div>

<h2>Radar targets and range</h2>
<div class="row"><label>Range (NM)</label><input type="number" id="range_nm" step="0.125" min="0.05">
<label style="min-width:0"><input type="checkbox" id="rsd_auto"> Use the range sent by the radar (RSD)</label></div>
<div class="row"><label>Orientation</label><select id="orientation"><option value="N">North-up</option>
<option value="H">Head-up</option><option value="C">Course-up</option></select>
North correction (&deg;) <input type="number" id="north_corr" step="0.1"></div>
<div class="row"><label>Speed vector (min)</label><input type="number" id="vector_min" step="1" min="0">
<label style="min-width:0"><input type="checkbox" id="labels"> Show labels</label></div>
<div class="row"><label>Collision warning</label>CPA below (NM) <input type="number" id="cpa_nm" step="0.1" min="0">
TCPA below (min) <input type="number" id="tcpa_min" step="1" min="0"></div>
<div class="row"><label>Show on video</label><label style="min-width:0"><input type="checkbox" id="burn_overlay"> Tracks and labels</label>
<label style="min-width:0"><input type="checkbox" id="burn_boxes"> Data boxes</label>
<span class="note">For VLC and other software. Uses more processor time.</span></div>
<div class="row"><label></label><button class="p" id="apply_ovl">Apply targets and range</button></div>

<h2>Tracking</h2>
<div class="row"><label>Minimum echo colour strength</label><input type="number" id="trk_min_sat" min="0" max="255">
Minimum brightness <input type="number" id="trk_min_val" min="0" max="255">
<span class="note">What counts as an echo (0 to 255). Colour strength 0: only the brightness counts</span></div>
<div class="row"><label>Highest speed (kn)</label><input type="number" id="trk_max_kn" min="5" max="200" step="1">
<span class="note">Echoes further away than this allows are not taken.</span></div>
<div class="row"><label>Lost target alert after (s)</label><input type="number" id="trk_coast_s" min="5" max="120" step="1">
<span class="note">Until then the position is estimated.</span></div>
<div class="row"><label>Trail (min)</label><input type="number" id="trk_trail_min" min="0" max="60" step="1">
<span class="note">0: off. Areas to ignore are drawn at the radar PC (Overlay tab).</span></div>
<div class="row"><label>AI suggestions</label><label style="min-width:0"><input type="checkbox" id="ai_on"> On</label>
Minimum certainty (%) <input type="number" id="ai_min_sure" min="0" max="100" step="5">
<span class="note">Only an AI approved at the radar PC runs (AI tab).</span></div>
<div class="row"><label>Handover: answer within (min)</label><input type="number" id="ho_wait_min" min="5" max="120" step="1">
<span class="note">For targets handed over by another site. Sites are paired at the radar PC (System tab).</span></div>

<h3>Alerts at the start</h3>
<div class="row"><label>Radar PC</label><select id="alert_pc">{_ALERT}</select></div>
<div class="row"><label>Web operators</label><select id="alert_oper">{_ALERT}</select></div>
<div class="row"><label>Web viewers</label><select id="alert_view">{_ALERT}</select></div>
<div class="note">How alerts start at each sign-in and at each start of RadarLink. Every user can then turn them on or off for their own screen.</div>
<div class="row"><label>OceanEye</label><label style="min-width:0"><input type="checkbox" id="alarms_to_oceaneye"> Send track alerts to OceanEye</label></div>
<div class="row"><label></label><button class="p" id="apply_trk">Apply tracking</button></div>

<h2>Remote connections</h2>
<div class="note">For viewers through the relay or from outside the local network.</div>
<div class="row"><label>Best picture quality</label><select id="link_max"><option value="high">High</option>
<option value="medium">Medium</option><option value="low">Low</option><option value="data">Data only</option></select>
<span class="note">Each viewer can choose a lower one.</span></div>
<div class="row"><label>Monthly data limit (GB)</label><input type="number" id="data_limit_gb" min="0" step="1" style="width:90px">
<span class="note">0: no limit. The quality is lowered to Medium at 75 %, Low at 90 % and Data only at 100 %.</span></div>
<div class="row"><label>Data used</label><span id="datause"></span></div>
<div class="row"><label></label><button class="p" id="apply_link">Apply remote connections</button></div>

<h2>Site</h2>
<div class="row"><label>Site name</label><input type="text" id="site_name" style="width:220px"></div>
<div class="row"><label>Antenna position</label>Latitude <input type="number" id="site_lat" step="0.00001" style="width:120px">
Longitude <input type="number" id="site_lon" step="0.00001" style="width:120px"></div>
<div class="row"><label></label><button class="p" id="apply_site">Apply site</button></div>

<h2>Capture device</h2>
<div class="note">Applying opens the device again; the picture stops for a moment. A radar picture taken from a window or display is set up only at the radar PC.</div>
<div class="row"><label>Device number</label><input type="number" id="device" min="0" max="20"></div>
<div class="row"><label>Resolution</label><select id="res"><option value="">Custom</option>
<option>640x480</option><option>800x600</option><option>1024x768</option><option>1280x720</option>
<option>1280x1024</option><option>1366x768</option><option>1600x1200</option><option>1920x1080</option></select>
<input type="number" id="width"> &times; <input type="number" id="height"></div>
<div class="row"><label>MJPG mode</label><input type="checkbox" id="mjpg"><span class="note">For USB 2.0 capture devices at high resolution</span></div>
<div class="row"><label></label><button class="p" id="apply_cap">Apply capture device</button></div>

<h2>Radar serial data (NMEA)</h2>
<div class="row"><label>Read serial data</label><input type="checkbox" id="serial_on"></div>
<div class="row"><label>Serial port</label><input id="serial_port" list="ports" placeholder="COM3">
<datalist id="ports"></datalist><button id="refresh">Search</button></div>
<div class="row"><label>Baud rate</label><select id="serial_baud"><option>4800</option><option>9600</option>
<option>19200</option><option>38400</option><option>57600</option><option>115200</option></select></div>
<div class="row"><label></label><button class="p" id="apply_ser">Apply serial data</button></div>
<div id="ss"></div>
<p class="note">The network address, port, sign-in and remote control are changed only at the radar PC.</p>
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
  msg(j.effects.includes('reopen')?'Saved. The capture device is being opened again':j.effects.includes('serial')?'Saved. The serial port was opened again':'Saved');}
 catch(e){msg('Not saved: '+e.message,true);}}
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
 (k.cap!==k.link_max?'. The picture is now lowered to '+k.cap_name+(k.why?' ('+k.why+')':''):'');}catch(e){}}
datause();setInterval(datause,15000);
$('apply_trk').onclick=()=>send(['trk_min_sat','trk_min_val','trk_max_kn','trk_coast_s','trk_trail_min','alarms_to_oceaneye','alert_pc','alert_oper','alert_view','ai_on','ai_min_sure','ho_wait_min']);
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
  else{setv('circle_r',Math.round(Math.hypot(x-val('circle_cx'),y-val('circle_cy'))));circStep=0;msg('Circle set. Press Apply picture area');}
  drawEd();return;}
 drag={x0:x,y0:y};ed.setPointerCapture(e.pointerId);};
ed.onpointermove=e=>{if(!drag)return;const[x,y]=pt(e);Object.assign(drag,{x:Math.min(x,drag.x0),y:Math.min(y,drag.y0),w:Math.abs(x-drag.x0),h:Math.abs(y-drag.y0)});drawEd();};
ed.onpointerup=()=>{if(!drag||!drag.w||drag.w<4||drag.h<4){drag=null;return;}const d=drag;drag=null;
 if($('tool').value==='box'){setv('crop_x',d.x);setv('crop_y',d.y);setv('crop_w',d.w);setv('crop_h',d.h);msg('Rectangle set. Press Apply picture area');}
 else{if(BOXES.length>=8){msg('Maximum 8 data boxes',true);}else{let i=1;while(BOXES.some(b=>b.id==='b'+i))i++;
  DIRTY.add('boxes');BOXES.push({id:'b'+i,label:'',x:d.x,y:d.y,w:d.w,h:d.h,corner:'auto',zoom:1});listBoxes();msg('Data box added. Press Save data boxes');}}
 drawEd();};
async function load(){try{const r=await fetch(location.origin+'/api/settings');const j=await r.json();
 $('warn').style.display=j.auth?'none':'block';show(j.settings);swatches(j.settings.png_palette);
 try{const st=await (await fetch(location.origin+'/status')).json();
  $('sizes').textContent=' Frame size: JPEG '+st.jpeg_kb+' KB'+(st.png_kb!=null?' | PNG '+st.png_kb+' KB ('+
   Math.round(100*st.png_kb/Math.max(st.jpeg_kb,0.1))+'% of JPEG)':'');}catch(e){}
 const s=j.serial;
 $('ss').textContent=!s.available?'pyserial is not installed on the radar PC.':
  'Status: '+(s.enabled?(s.connected?'connected':'NOT connected'):'off')+' | '+s.sentences+' sentences ('+s.bad_checksum+
  ' damaged) | '+s.rate+' per second | last '+(s.age_s<0?'-':s.age_s+' s ago')+'\nTypes: '+(s.types.join(' ')||'-')+
  '\nNMEA TCP share: port '+s.tcp_port+', '+s.tcp_clients+' clients'+(s.error?'\n'+s.error:'');}catch(e){}}
load();loadPic();setInterval(load,3000);"""


def settings():
    return _page("RadarLink - Settings", SET_CSS, SET_BODY, SET_JS, page="/settings")


# ------------------------------------------------------------------ about & help
ABOUT_CSS = """
body{margin:0;background:#0b1411;color:#dfe9e4;font-family:Segoe UI,Arial,sans-serif;font-size:15px;line-height:1.5}
main{max-width:760px;margin:auto;padding:10px 14px}a{color:#8fd0ff}h1{font-size:22px;font-weight:600;margin:10px 0 2px}
h2{font-size:16px;color:#6fdca6;margin:22px 0 6px;padding-bottom:4px;border-bottom:1px solid #2b3d36}
.card{display:flex;gap:16px;align-items:center;background:#111e19;border:1px solid #2b3d36;border-radius:6px;padding:12px;flex-wrap:wrap}
.card img{width:140px;height:140px;border-radius:6px;object-fit:cover;background:#333}
.card table td{padding:2px 8px 2px 0;vertical-align:top}.k{color:#8fa69b}.note{color:#8fa69b;font-size:13px}"""


LOGIN_CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#0b1411;color:#dfe9e4;margin:0;display:flex;
min-height:100vh;align-items:center;justify-content:center}
form{background:#111e19;border:1px solid #2b3d36;border-radius:8px;padding:24px 28px;width:300px;max-width:86vw}
h1{font-size:22px;font-weight:600;color:#6fdca6;margin:0 0 2px}.s{color:#b9cbc3;font-size:13px;margin-bottom:16px}
label{display:block;font-size:13px;margin:10px 0 3px}input{width:100%;box-sizing:border-box;font-size:16px;padding:7px;
background:#0b1411;color:#eef;border:1px solid #3d564c;border-radius:4px}
button{margin-top:16px;width:100%;font-size:16px;padding:9px;background:#1f7a3a;color:#fff;border:0;border-radius:4px;cursor:pointer}
#m{color:#ff8a65;font-size:13px;min-height:18px;margin-top:10px}.w{color:#ffb74d;font-size:12px;margin-top:12px}"""
LOGIN_JS = r"""const q=new URLSearchParams(location.search),nx=q.get('next')||'/';
const go=/^\/(?![\/\\])/.test(nx)?nx:'/';
try{sessionStorage.removeItem('rl_al');}catch(e){}      // alerts start again as the administrator chose
$=id=>document.getElementById(id);if(q.get('out'))$('o').style.display='';$('f').onsubmit=async ev=>{ev.preventDefault();$('b').disabled=true;$('m').textContent='';
 try{const r=await fetch(location.origin+'/login',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({name:$('n').value.trim(),password:$('p').value})});const j=await r.json();
  if(!r.ok)throw new Error(j.error||'Sign-in failed');location.replace(go);}
 catch(e){$('m').textContent=e.message;$('p').value='';$('p').focus();$('b').disabled=false;}};$('n').focus();"""


def login_page(site, https):
    warn = "" if https else ('<div class="w">\u26a0 This connection is not encrypted (no HTTPS): the password can be '
                             'read on the network. Ask the administrator to turn on HTTPS.</div>')
    body = (f'<form id="f"><h1>RadarLink</h1><div class="s">{E(site)}</div>'
            '<label for="n">User name</label><input id="n" autocomplete="username" required>'
            '<label for="p">Password</label><input id="p" type="password" autocomplete="current-password" required>'
            f'<button id="b">Sign in</button><div id="m"></div>'
            '<div id="o" class="w" style="display:none">You are signed out. On a shared computer, also close all browser '
            f'windows: the browser may still remember your password.</div>{warn}</form>')
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RadarLink - Sign in</title>
<style>{LOGIN_CSS}</style></head><body>{body}<script>{LOGIN_JS}</script></body></html>"""


def denied_page(msg):
    return _page("RadarLink - Not allowed", "body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#0b1411;color:#dfe9e4}"
                 "main{max-width:760px;margin:auto;padding:20px}", f"<main><h2>Not allowed</h2><p>{E(msg)}</p>"
                 "<p>Ask the RadarLink administrator (at the radar PC) if you need it.</p></main>", page="")


def about_page():
    contact = "".join(f'<tr><td class="k">{E(k)}</td><td>{E(v)}</td></tr>' for k, v in about.CONTACT)
    guide = "".join(f"<h2>{E(t)}</h2>" + "".join(f"<p>{E(p)}</p>" for p in ps) for t, ps in about.GUIDE)
    body = f"""<main><h1>Help</h1>
<div class="note">{E(about.APP_NAME)} {E(about.VERSION)} &middot; {E(about.TAGLINE)}</div>
<h2>Designer</h2><div class="card"><img src="/about/photo.png" alt="Designer photo">
<div><div style="font-size:17px"><b>{E(about.DESIGNER)}</b></div><div class="note">{E(about.ROLE)}</div>
<table>{contact}</table></div></div>
{guide}
<h2>Copyright</h2><p>{E(about.COPYRIGHT)}<br><span class="note">Unauthorised copying, modification or
distribution is not permitted. See the LICENSE file.</span></p></main>"""
    return _page("RadarLink - Help", ABOUT_CSS, body, page="/about", foot="")


# ------------------------------------------------------------------ remote control
CTL_CSS = SET_CSS + """
.cmds{display:flex;flex-wrap:wrap;gap:8px}.cmds button{min-width:110px;padding:10px}
#state{padding:8px;border-radius:4px;background:#222;margin:8px 0}
.on{background:#1a4d2a!important}.off{background:#4d1a1a!important}
pre{background:#050805;border:1px solid #244;padding:6px;font-size:12px;max-height:220px;overflow:auto;white-space:pre-wrap}"""

CTL_BODY = f"""<main><h1>Remote control</h1>
<div id="msg"></div><div id="state">Loading...</div>
<div class="row"><label>Control password</label><input type="password" id="pw" autocomplete="off">
<span class="note">needed for every command</span></div>
<h2>Commands</h2><div class="cmds" id="cmds"></div>
<p class="note">Only commands set up at the radar PC can be sent. Every command is logged with the time and the user.
Remote control is allowed at the radar PC for one session and turns itself off after a time without commands.</p>
<h2>Replies from the radar</h2><pre id="rx"></pre><h2>Log</h2><pre id="log"></pre></main>"""

CTL_JS = r"""
const $=id=>document.getElementById(id);
function msg(t,bad){const m=$('msg');m.textContent=t;m.style.display='block';m.style.background=bad?'#612':'#123';
 clearTimeout(msg.t);msg.t=setTimeout(()=>m.style.display='none',5000);}
let names='';
async function load(){try{const r=await fetch(location.origin+'/api/control');const j=await r.json();const st=$('state');
 if(!r.ok){st.textContent=j.error;st.className='off';$('cmds').replaceChildren();return;}
 st.className=j.remote_enabled&&j.open?'on':'off';
 st.textContent=!j.open?'The control port is not open at the radar PC'+(j.error?': '+j.error:''):
  j.remote_enabled?'Remote control is ON'+(j.idle_left_s!=null?' (turns off in '+Math.ceil(j.idle_left_s/60)+' min without commands)':''):
  'Remote control is OFF. It can be allowed at the radar PC (Control tab)';
 const nn=j.commands.join('\n');if(nn!==names){names=nn;const c=$('cmds');c.replaceChildren();
  if(!j.commands.length){c.textContent='No commands have been set up at the radar PC yet.';}
  for(const name of j.commands){const b=document.createElement('button');b.textContent=name;b.onclick=()=>run(name);c.appendChild(b);}}
 $('rx').textContent=j.rx.map(x=>x.utc+'  '+x.text).join('\n')||'-';
 $('log').textContent=j.log.map(x=>[x.utc,x.source,x.user,x.command,x.bytes,x.result].join('  ')).join('\n')||'-';}catch(e){}}
async function run(name){if(!confirm('Send "'+name+'" to the radar?'))return;
 try{const r=await fetch(location.origin+'/api/control',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({command:name,password:$('pw').value})});const j=await r.json();
  if(!r.ok)throw new Error(j.error);msg('Sent: '+name+' ('+j.bytes+')');load();}catch(e){msg('Not sent: '+e.message,true);}}
load();setInterval(load,2000);"""


def control():
    return _page("RadarLink - Remote control", CTL_CSS, CTL_BODY, CTL_JS, page="/control")


# ------------------------------------------------------------------ playback
PB_CSS = """
body{margin:0;background:#000;color:#dfe9e4;font-family:Segoe UI,Arial,sans-serif;font-size:15px}
a{color:#8fd0ff}#st{font-size:13px;color:#b9cbc3;text-align:center;padding:6px;background:#111e19}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;justify-content:center;padding:4px}
button,select{font-size:16px;background:#16261f;color:#dfe9e4;border:1px solid #2b3d36;border-radius:6px;padding:6px 10px;
 min-height:40px;cursor:pointer}button.p{background:#1a7f37;color:#fff}button:disabled{opacity:.4}
#tm{font-family:monospace;font-size:16px;color:#fff;min-width:210px}
#sl{width:min(96vw,1000px);height:28px}
#wrap{position:relative;display:inline-block;line-height:0}#pw{text-align:center}
#pic{display:block;max-width:100vw;max-height:66vh;background:#000}
#ov{position:absolute;left:0;top:0;width:100%;pointer-events:none}
#ex{max-width:1000px;margin:6px auto;padding:6px;border-top:1px solid #244}
#msg{text-align:center;min-height:18px;font-size:14px}.note{color:#8a8;font-size:13px}
#none{display:none;text-align:center;padding:40px;color:#aca}"""

PB_BODY = f"""
<div id="pc"><div id="st"></div>
<div class="bar"><select id="day" title="Day"></select>
<button id="first" title="First picture of the day">&#9198;</button><button id="prev" title="Previous (left arrow)">&#9664;</button>
<button class="p" id="play" title="Play / pause (space)">&#9654; Play</button>
<button id="next" title="Next (right arrow)">&#9654;</button><button id="last" title="Latest picture">&#9197;</button>
<select id="spd" title="Playback speed"><option value="1">1 picture per second</option><option value="2" selected>2 pictures per second</option>
<option value="5">5 pictures per second</option><option value="10">10 pictures per second</option></select>
<button id="zff" title="Only the radar picture">Full screen</button>
<span id="tm"></span><span id="op" class="note"></span></div>
<div class="bar"><input type="range" id="sl" min="0" max="0" value="0"></div></div>
<div id="none">Nothing has been recorded yet. The administrator can turn on recording in Settings
or at the radar PC (Recording tab).</div>
<div id="pw"><div id="wrap"><img id="pic" alt="recorded radar picture">
<svg id="ov" xmlns="http://www.w3.org/2000/svg"><g id="tg"></g><g id="tk"></g></svg></div></div>
<div id="ex"><div class="bar"><b>Export</b>
<button id="seta">Set start</button><span id="a" class="note">-</span>
<button id="setb">Set end</button><span id="b" class="note">-</span>
<select id="fmt"><option value="mp4">MP4 video</option><option value="gif">GIF animation</option></select>
<select id="fps"><option value="2">2 pictures per second</option><option value="5" selected>5 pictures per second</option>
<option value="10">10 pictures per second</option></select>
<button class="p" id="exp">Export clip</button><button id="save">Save this picture&hellip;</button></div>
<div id="msg"></div>
<div class="note" style="text-align:center">Recorded pictures, saved pictures and clips show the time and the RadarLink credit.
The recording holds the picture area that was sent to viewers.</div></div>{wlay.HTML}"""

PB_JS = wmk.DRAW_JS + r"""
const $=id=>document.getElementById(id), SVG='http://www.w3.org/2000/svg';
let DAYS=[],T=[],i=0,playing=false,tmr=null,A=null,B=null,loading=false;
function msg(t,bad){const m=$('msg');m.textContent=t;m.style.color=bad?'#f88':'#cfc';}
async function J(u){const r=await fetch(location.origin+u);const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j;}
function gb(b){return (b/1073741824).toFixed(2);}
function status(s){$('st').textContent=(s.on?'Recording on':'Recording off')+' | one picture every '+(s.interval<60?s.interval+' s':s.interval/60+' min')+' | '+
 s.count+' pictures | '+gb(s.bytes)+' of '+gb(s.max_bytes)+' GB ('+s.used_pct+'%)'+
 (s.oldest_local?' | from '+s.oldest_local+' to '+s.newest_local+' '+s.tz_label:'')+
 (s.covers_days?' | the limit holds about '+s.covers_days+' days at this rate':'')+(s.error?' | '+s.error:'');}
async function loadDays(keep){const j=await J('/api/rec/days');status(j.status);DAYS=j.days;const d=$('day'),cur=d.value;
 d.replaceChildren();for(const x of DAYS){const o=document.createElement('option');o.value=x.day;o.textContent=x.day+' ('+x.count+')';d.appendChild(o);}
 $('none').style.display=DAYS.length?'none':'block';$('pw').style.display=DAYS.length?'':'none';
 if(!DAYS.length)return;d.value=keep&&DAYS.some(x=>x.day===cur)?cur:DAYS[DAYS.length-1].day;}
async function loadDay(toEnd){const j=await J('/api/rec/list?day='+$('day').value);const atEnd=i>=T.length-1;T=j.times;
 $('sl').max=Math.max(0,T.length-1);if(toEnd||atEnd)i=T.length-1;i=Math.min(i,T.length-1);show();}
function show(){if(!T.length)return;$('sl').value=i;const t=T[i];loading=true;$('pic').src='/rec/frame?t='+t+'&v=2';
 J('/api/rec/meta?t='+t).then(m=>{$('tm').textContent=m.local;const o=m.operator;
 $('op').textContent=o===undefined?'':o?'Operator: '+o.rank+' '+o.name+' (No. '+o.number+')':'No operator selected';draw(m);}).catch(()=>{});}
let PM=null;
// the credit strip is below the radar picture, the drawing covers only the picture
function fitOv(){const p=$('pic');if(PM&&PM.w&&p.naturalWidth)$('ov').style.height=Math.min(100,100*(PM.h*p.naturalWidth/PM.w)/p.naturalHeight)+'%';}
function draw(m){PM=m;fitOv();const g=$('tg');g.replaceChildren();$('ov').setAttribute('viewBox','0 0 '+(m.w||1)+' '+(m.h||1));
 const s=(m.w||800)/800,col={normal:'#4f4',danger:'#f33',stale:'#aaa'};
 for(const p of m.points||[]){const c=col[p.style]||'#4f4';
  const e=(t,a)=>{const x=document.createElementNS(SVG,t);for(const k in a)x.setAttribute(k,a[k]);g.appendChild(x);return x;};
  e('circle',{cx:p.x,cy:p.y,r:Math.max(5,7*s),fill:'none',stroke:c,'stroke-width':1.6*s});
  if(p.vx!==p.x||p.vy!==p.y)e('line',{x1:p.x,y1:p.y,x2:p.vx,y2:p.vy,stroke:c,'stroke-width':1.6*s});
  const tx=e('text',{x:p.x+9*s,y:p.y-6*s,fill:c,'font-size':12*s,'font-family':'sans-serif'});tx.textContent=(p.num+' '+(p.name||'')).trim();}
 drawMarks($('tk'),m.tracks,m.marks,labF()||MK.def,m.w||800,m.h||800);}
$('pic').onload=$('pic').onerror=()=>{fitOv();loading=false;if(playing){clearTimeout(tmr);tmr=setTimeout(step,1000/Number($('spd').value));}};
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
$('save').onclick=()=>{if(!T.length)return;play(false);const t=T[i],go=l=>{location.href='/rec/frame?credit=1&t='+t+(l?'&labels=1&f='+(labF()||MK.def).join(','):'');};
 RL.pop('Save this picture',d=>RL.p(d,'What should the picture show? Both show the time and the operator.'),[['With tracks and labels',()=>go(1),true],['Radar picture only',()=>go(0)],['Cancel']]);};
$('exp').onclick=async()=>{if(A==null||B==null){msg('Set the start and the end first: move to a picture, then press Set start or Set end',true);return;}
 const n=T.filter(t=>t>=Math.min(A,B)&&t<=Math.max(A,B)).length;msg('Exporting '+n+' pictures. Please wait\u2026');$('exp').disabled=true;
 try{const r=await fetch(location.origin+`/rec/export?from=${A}&to=${B}&fmt=${$('fmt').value}&fps=${$('fps').value}`);
  if(!r.ok)throw new Error((await r.json()).error);const blob=await r.blob();
  const name=(r.headers.get('Content-Disposition')||'').match(/filename="([^"]+)"/);
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name?name[1]:'radar_clip';document.body.appendChild(a);a.click();
  setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},2000);msg('Exported '+(blob.size/1048576).toFixed(1)+' MB');}
 catch(e){msg('Not exported: '+e.message,true);}finally{$('exp').disabled=false;}};
(async()=>{try{await loadDays(false);if(DAYS.length)await loadDay(true);}catch(e){msg('The recordings cannot be read: '+e.message,true);}})();
setInterval(async()=>{if(playing)return;try{await loadDays(true);if(DAYS.length)await loadDay(false);}catch(e){}},30000);"""


def playback():
    return _page("RadarLink - Playback", PB_CSS + wlay.PB_CSS, PB_BODY, PB_JS + wlay.PB_JS, page="/playback")
