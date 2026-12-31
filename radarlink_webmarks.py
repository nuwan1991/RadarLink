#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Web pages: drawing of tracks, groups, places and guard zones (live view and playback), and the tools to mark them
with mouse or finger. The symbols and colours are those of radarlink_marks.py."""
import json

import radarlink_marks as rmk

_CONST = "const MK=" + json.dumps({"types": rmk.TYPES, "ids": rmk.IDENTITIES, "short": rmk.TYPE_SHORT, "col": rmk.COLOURS,
                                   "fields": rmk.LABEL_FIELDS, "def": rmk.LABEL_DEFAULT, "alarm": rmk.ALARM_COLOUR,
                                   "danger": rmk.DANGER_COLOUR, "ai": rmk.AI_COLOUR, "place": rmk.PLACE_COLOUR, "zone": rmk.ZONE_COLOUR}) + ";"

CSS = """
#tz{pointer-events:none}.k text{paint-order:stroke;stroke:#000;stroke-width:3px;stroke-linejoin:round}
#shp{display:none;position:absolute;left:6px;top:50%;transform:translateY(-50%);flex-direction:column;gap:6px;z-index:3;line-height:normal}
#shp.on{display:flex}#shp button{min-height:44px;font-size:16px;padding:0 16px;border-radius:6px;border:1px solid #4a4;background:#012c;color:#dfd;cursor:pointer}
#shp button.p{background:#1a7f37;color:#fff;font-weight:bold}
#mf{display:none;position:fixed;inset:0;background:#000a;z-index:9;align-items:center;justify-content:center;line-height:normal}#mf.on{display:flex}
#mf form{background:#0c1a12;border:1px solid #4a4;border-radius:8px;padding:14px;min-width:280px;max-width:92vw;max-height:92vh;overflow:auto;text-align:left;color:#dfd;font-size:15px}
#mf h3{margin:0 0 8px;font-size:16px}#mf label{display:block;margin:8px 0 0}#mf label.c{display:flex;gap:8px;align-items:center}
#mf input:not([type=checkbox]):not([type=radio]),#mf select{display:block;box-sizing:border-box;width:100%;font-size:16px;padding:7px;background:#122;color:#dfd;border:1px solid #355;border-radius:4px;margin-top:2px}
#mf .er{color:#f88;min-height:18px;margin-top:6px;font-size:14px}#mf .bt{display:flex;gap:8px;justify-content:flex-end;margin-top:6px}
#mf button{min-height:40px;font-size:15px;padding:0 14px;background:#122;color:#fff;border:1px solid #4a4;border-radius:5px;cursor:pointer}#mf button.p{background:#1a7f37}
@media(max-width:600px){#zc button{font-size:14px;min-width:32px;padding:0 7px;white-space:nowrap}#shp button{min-height:38px;font-size:14px;padding:0 10px}}
#tt,#tp{overflow-x:auto;box-sizing:border-box;max-width:min(1000px,100vw)}"""

VIEW_HTML = ('<div id="shp"><button class="p" id="shd">&#10003; Done</button><button id="shc">Cancel</button></div>', '<div id="mf"></div>')

# ---- used by the live view and by playback
DRAW_JS = _CONST + r"""
const labF=()=>{try{const v=JSON.parse((window.localStorage||{}).rl_lab);if(Array.isArray(v))return v;}catch(e){}return null;};
function ellPts(g,count){const a=g.ang*Math.PI/180,s=Math.sin(a),c=Math.cos(a),out=[];
 for(let k=0;k<(count||48);k++){const t=2*Math.PI*k/(count||48),u=g.a*Math.cos(t),v=g.b*Math.sin(t);out.push([g.x+u*s+v*c,g.y-u*c+v*s]);}return out;}
const ptsD=p=>'M'+p.map(q=>q[0].toFixed(1)+' '+q[1].toFixed(1)).join('L')+'Z';
function symD(id,x,y,r){
 if(id==='neutral')return ptsD([[x-r,y-r],[x+r,y-r],[x+r,y+r],[x-r,y+r]]);
 if(id==='suspect')return ptsD([[x,y-1.3*r],[x+1.2*r,y+.9*r],[x-1.2*r,y+.9*r]]);
 if(id==='hostile')return ptsD([[x,y-1.3*r],[x+1.3*r,y],[x,y+1.3*r],[x-1.3*r,y]]);
 const p=[];for(let i=0;i<32;i++){const a=2*Math.PI*i/32,f=id==='friendly'?1.05:.85+.35*Math.pow(Math.abs(Math.cos(2*a)),.7);p.push([x+r*f*Math.sin(a),y-r*f*Math.cos(a)]);}
 return ptsD(p);}
const cntTxt=g=>g.count?(g.count_by==='operator'?'':'about ')+g.count:'empty';
function labTxt(t,F){const N=(v,d=1)=>v==null?'-':v.toFixed(d),a=[],b=[],c=[];
 if(F.includes('name')||!F.length)a.push(t.name);
 if(F.includes('type')&&MK.short[t.type])a.push(MK.short[t.type]);
 if(t.kind)a.push('('+cntTxt(t)+')');
 if(t.state!=='tracking')a.push('('+t.state.toUpperCase()+')');else if(t.quality==='estimated')a.push('(est)');
 if(F.includes('speed')&&t.spd!=null)b.push(N(t.spd)+' kn');if(F.includes('course')&&t.crs!=null)b.push(N(t.crs,0)+'\u00b0');
 if(F.includes('dist'))c.push(N(t.dist,2)+' NM');if(F.includes('cpa')&&t.cpa!=null)c.push('CPA '+N(t.cpa,2));
 return [a,b,c].filter(q=>q.length).map(q=>q.join(' '));}
const SPOT={};            // where each label was: kept when still good, so labels do not jump about
function placeLabels(items,W,H){const out={},box=items.map(i=>[i.x-i.r,i.y-i.r,i.x+i.r,i.y+i.r]);
 for(const k in SPOT)if(!items.some(i=>i.id===k))delete SPOT[k];
 for(const {id,x,y,r,w,h} of items){const g=r+3,S=[[x+g,y-g-h/2],[x+g,y+g-h/2],[x-g-w,y-g-h/2],[x-g-w,y+g-h/2],[x-w/2,y-g-h],[x-w/2,y+g]];
  for(const f of [2.2,3.6]){const d=g+f*h,q=d*.8;S.push([x+q,y-d-h/2],[x+q,y+d-h/2],[x-q-w,y-d-h/2],[x-q-w,y+d-h/2]);}
  let best=null;S.forEach(([a,b],k)=>{let c=k*.02*w*h-(SPOT[id]===k?.25*w*h:0)+3*(Math.max(0,-a)+Math.max(0,a+w-W))*h+3*(Math.max(0,-b)+Math.max(0,b+h-H))*w;
   if(best&&c>=best[0])return;
   for(const [p,q,u,v] of box){const ox=Math.min(a+w,u)-Math.max(a,p),oy=Math.min(b+h,v)-Math.max(b,q);if(ox>0&&oy>0)c+=ox*oy;}
   if(!best||c<best[0])best=[c,k,a,b];});
  SPOT[id]=best[1];box.push([best[2],best[3],best[2]+w,best[3]+h]);out[id]=[best[2],best[3],best[1]>=6];}
 return out;}
function drawSugg(root,S,W,click){root.replaceChildren();const k=W/(root.ownerSVGElement.getBoundingClientRect().width||W),s=Math.max(W/800,.7*k);
 const P=[];for(const a of [...(S||[])].sort((p,q)=>q.sure-p.sure)){const g=document.createElementNS(SVG,'g');g.setAttribute('class','k');root.appendChild(g);if(click)g.onclick=ev=>click(a,ev);
  const E=(t,o)=>{const x=document.createElementNS(SVG,t);for(const q in o)x.setAttribute(q,o[q]);g.appendChild(x);return x;};
  E('rect',{x:a.x-a.w/2-3*s,y:a.y-a.h/2-3*s,width:a.w+6*s,height:a.h+6*s,fill:'transparent',stroke:MK.ai,'stroke-width':1.6*s,'stroke-dasharray':4*s+' '+3*s});
  const tx=a.x-a.w/2-3*s,ty=a.y+a.h/2+3*s+Math.max(11*s,10*k),fs=Math.max(11*s,10*k);   // text only where it has room
  if(P.some(p=>Math.abs(p[0]-tx)<3.6*fs&&Math.abs(p[1]-ty)<1.2*fs))continue;P.push([tx,ty]);
  const t=E('text',{x:tx,y:ty,fill:MK.ai,'font-size':Math.max(11*s,10*k),'font-family':'sans-serif','font-weight':'bold'});t.textContent='AI '+a.sure+'%';}}
// targets handed over by another site: broken circle where expected, square on the echo RadarLink suggests
function drawHo(root,H,W,click){if(!H||!H.on)return;const k=W/(root.ownerSVGElement.getBoundingClientRect().width||W),s=Math.max(W/800,.7*k),C='#ff9f1a';
 for(const h of H.incoming||[]){if(h.state!=='expected'||h.x==null)continue;const g=document.createElementNS(SVG,'g');g.setAttribute('class','k');root.appendChild(g);
  if(click)g.onclick=ev=>click(h,ev);const E=(t,o)=>{const x=document.createElementNS(SVG,t);for(const q in o)x.setAttribute(q,o[q]);g.appendChild(x);return x;};
  E('circle',{cx:h.x,cy:h.y,r:Math.max(h.r,6*s),fill:'rgba(255,159,26,.08)',stroke:C,'stroke-width':1.6*s,'stroke-dasharray':6*s+' '+4*s});
  if(h.sx!=null){const q=7*s;E('rect',{x:h.sx-q,y:h.sy-q,width:2*q,height:2*q,fill:'transparent',stroke:C,'stroke-width':1.6*s});}
  const fs=Math.max(11*s,10*k),m=Math.floor(Math.max(0,h.left_s||0)/60),sc=Math.max(0,h.left_s||0)%60;
  const t=E('text',{x:h.x-h.r,y:h.y+h.r+fs*1.1,fill:C,'font-size':fs,'font-family':'sans-serif','font-weight':'bold'});
  t.textContent=h.name+' from '+h.from_name+' '+m+':'+String(sc).padStart(2,'0');}}
// F null: no labels
function drawMarks(root,tracks,marks,F,W,H,click){root.replaceChildren();const M=marks||{},L=[],
  k=W/(root.ownerSVGElement.getBoundingClientRect().width||W),s=Math.max(W/800,.7*k),fs=Math.max(12*s,10.5*k),lh=1.17*fs;   // k: picture pixels per screen pixel, so a phone can be read
 const E=(t,a,p)=>{const x=document.createElementNS(SVG,t);for(const k in a)x.setAttribute(k,a[k]);(p||root).appendChild(x);return x;};
 const grp=(d,what)=>{const g=E('g',{class:'k'});if(click)g.onclick=ev=>click(d,ev,what);return g;};
 for(const z of M.zones||[]){const c=!z.on?'#828282':z.alarm?MK.danger:MK.zone,g=grp(z,'zone');
  E('path',Object.assign({d:ptsD(z.pts),fill:'none',stroke:c,'stroke-width':1.5*s},z.on?{}:{'stroke-dasharray':8*s+' '+6*s}),g);
  E('path',{d:ptsD(z.pts),fill:'none',stroke:'transparent','stroke-width':12*s},g);
  const p=z.pts.reduce((a,b)=>b[1]<a[1]?b:a);L.push({id:z.id,x:Math.min(Math.max(4,p[0]),W-4),y:Math.max(lh,p[1]-lh/2),r:1,c,g,t:[z.name+(z.on?'':' (off)')]});}
 for(const p of M.places||[]){const g=grp(p,'place'),r=4*s;E('path',{d:`M${p.x-r} ${p.y}H${p.x+r}M${p.x} ${p.y-r}V${p.y+r}`,stroke:MK.place,'stroke-width':1.5*s},g);
  E('circle',{cx:p.x,cy:p.y,r:14*s,fill:'transparent'},g);L.push({id:p.id,x:p.x,y:p.y,r,c:MK.place,g,t:[p.name]});}
 for(const t of (M.groups||[]).concat(tracks||[])){const G1=!!t.kind,c=MK.col[t.identity||'unknown'],g=grp(t,G1?'group':'track');let r=Math.max(6,8*s),y=t.y;
  const ring=t.state!=='tracking'?MK.alarm:t.danger?MK.danger:null,dash=t.quality==='estimated'||t.kind==='fixed';
  for(const p of t.trail||[])E('circle',{cx:p[0],cy:p[1],r:1.5*s,fill:c},g);
  const tx=F?labTxt(t,F):[];
  if(G1){const P=ellPts(t),d=ptsD(P);E('path',Object.assign({d,fill:'none',stroke:c,'stroke-width':1.8*s},dash?{'stroke-dasharray':8*s+' '+6*s}:{}),g);
   if(ring)E('path',{d,fill:'none',stroke:ring,'stroke-width':2*s,class:'danger'},g);
   E('path',{d,fill:'none',stroke:'transparent','stroke-width':14*s},g);r=3*s;y=Math.min(...P.map(q=>q[1]))-lh*tx.length/2;}
  E('path',Object.assign({d:symD(t.identity,t.x,t.y,r),fill:'none',stroke:c,'stroke-width':1.8*s},dash&&!G1?{'stroke-dasharray':3*s+' '+3*s}:{}),g);
  if(ring&&!G1)E('circle',{cx:t.x,cy:t.y,r:1.8*r,fill:'none',stroke:ring,'stroke-width':1.8*s,class:'danger'},g);
  E('circle',{cx:t.x,cy:t.y,r:16*s,fill:'transparent'},g);
  if(t.vx!==t.x||t.vy!==t.y)E('line',{x1:t.x,y1:t.y,x2:t.vx,y2:t.vy,stroke:c,'stroke-width':1.6*s},g);
  L.push({id:t.id,x:t.x,y,r:1.4*r,c:ring||c,g,t:tx});}
 if(!F)L.length=0;
 for(const l of L){l.w=Math.max(0,...l.t.map(q=>q.length))*fs*.56;l.h=lh*l.t.length;}
 const at=placeLabels(L,W,H);
 for(const l of L){const [a,b,far]=at[l.id];if(far&&l.t.length)E('line',{x1:l.x,y1:l.y,x2:Math.min(Math.max(l.x,a),a+l.w),y2:Math.min(Math.max(l.y,b),b+l.h),stroke:l.c,'stroke-width':s},l.g);
  l.t.forEach((q,k)=>{E('text',{x:a,y:b+lh*(k+1)-3*s,fill:l.c,'font-size':fs,'font-family':'sans-serif','font-weight':'bold'},l.g).textContent=q;});}}
"""

# ---- live view: the Mark menu, shapes and forms (the server checks the rights again)
EDIT_JS = r"""
// MODE: null | 'add' | 'place' | 'shape' | 'corners' | id of the track being clicked again
let SH=null,SHF='',GR=null,CO=[];
const HINT={add:'Tap the echo to track (Esc to cancel)',place:'Tap the place (Esc to cancel)',corners:'Tap the corners of the guard zone, then press Done',
 shape:'Draw across the echoes. Then drag the points to change size and angle, the middle to move it'};
function setMode(m,text){MODE=m;SH=null;SHF='';GR=null;CO=[];vp.classList.toggle('add',!!m);$('tadd').classList.toggle('on',m==='add');
 $('shp').classList.toggle('on',m==='shape'||m==='corners');$('hint').textContent=m?text||HINT[m]:'';$('hint').classList.toggle('on',!!m);drawShape();}
function startShape(what,shape){setMode('shape');SHF=what;SH=shape||null;drawShape();}
const ppx=()=>G.width/$('v').getBoundingClientRect().width;        // picture pixels per screen pixel
function hnd(){const a=SH.ang*Math.PI/180,s=Math.sin(a),c=Math.cos(a);return {a:[SH.x+SH.a*s,SH.y-SH.a*c],A:[SH.x-SH.a*s,SH.y+SH.a*c],
 b:[SH.x+SH.b*c,SH.y+SH.b*s],B:[SH.x-SH.b*c,SH.y-SH.b*s]};}
function drawShape(){const g=$('tz');g.replaceChildren();if(!G)return;const k=ppx();
 if(SH){el('path',{d:ptsD(ellPts(SH)),fill:'none',stroke:'#fff','stroke-width':2*k},g);
  for(const p of Object.values(hnd()))el('circle',{cx:p[0],cy:p[1],r:8*k,fill:'#fff',stroke:'#1a7f37','stroke-width':2*k},g);}
 if(CO.length>1)el('path',{d:'M'+CO.map(p=>p.join(' ')).join('L')+(CO.length>2?'Z':''),fill:'none',stroke:'#fff','stroke-width':2*k},g);
 for(const p of CO)el('circle',{cx:p[0],cy:p[1],r:6*k,fill:'#fff'},g);}
vp.addEventListener('pointerdown',e=>{if(MODE!=='shape'||!G||e.target.closest('#zc,#shp'))return;
 if(GR){e.stopPropagation();return;}                           // second finger while drawing
 const p=picXY(e),R=(e.pointerType==='touch'?30:16)*ppx();
 if(!SH)GR=['new',p];
 else{let best=null;for(const[k,h]of Object.entries(hnd())){const d=Math.hypot(h[0]-p[0],h[1]-p[1]);if(d<=R&&(!best||d<best[0]))best=[d,k];}
  const a=SH.ang*Math.PI/180,dx=p[0]-SH.x,dy=SH.y-p[1],u=dx*Math.sin(a)+dy*Math.cos(a),v=dx*Math.cos(a)-dy*Math.sin(a);
  if(best)GR=[best[1]];else if(Math.hypot(u/SH.a,v/SH.b)<=1)GR=['move',[dx,p[1]-SH.y]];}
 if(GR){GR.id=e.pointerId;e.stopPropagation();e.preventDefault();moved=false;try{vp.setPointerCapture(e.pointerId);}catch(_){}}},true);
vp.addEventListener('pointermove',e=>{if(!GR)return;e.stopPropagation();if(e.pointerId!==GR.id)return;const[x,y]=picXY(e),h=GR[0],q=GR[1];
 if(h==='new'){let a=Math.abs(y-q[1])/2,b=Math.abs(x-q[0])/2;if(e.shiftKey)a=b=Math.max(a,b);SH={x:(x+q[0])/2,y:(y+q[1])/2,a:Math.max(a,1),b:Math.max(b,1),ang:0};}
 else if(h==='move'){SH.x=x-q[0];SH.y=y-q[1];}
 else{let dx=x-SH.x,dy=y-SH.y;if(h==='A'||h==='B'){dx=-dx;dy=-dy;}const d=Math.hypot(dx,dy),l=h.toLowerCase();
  if(d>3){SH[l]=d;SH.ang=(Math.atan2(dx,-dy)*180/Math.PI-(l==='b'?90:0)+360)%360;}}
 drawShape();},true);
function shUp(e){if(!GR)return;e.stopPropagation();if(e.pointerId!==GR.id)return;if(GR[0]==='new'&&SH&&Math.min(SH.a,SH.b)<8*ppx())SH=null;GR=null;drawShape();}
vp.addEventListener('pointerup',shUp,true);vp.addEventListener('pointercancel',shUp,true);
vp.addEventListener('click',e=>{if(!MODE||!G||e.target.closest('#zc,#shp'))return;e.stopPropagation();if(MODE==='shape')return;const[x,y]=picXY(e);
 if(MODE==='corners'){if(CO.length<60)CO.push([x,y]);drawShape();return;}
 const m=MODE;setMode(null);
 if(m==='add')tpost({action:'add',x,y}).then(j=>j&&later(j.id,t=>labelForm(t,true)));
 else if(m==='place')form('New place',[['name','Name','text','']],v=>send({action:'place',x,y,name:v.name}));
 else if(String(m).startsWith('ho:'))tpost({action:'ho_accept',hid:m.slice(3),x,y}).then(j=>j&&later(j.id,t=>labelForm(t)));
 else tpost({action:'move',id:m,x,y});});
for(const b of ['shd','shc'])$(b).onpointerdown=e=>e.stopPropagation();
$('shc').onclick=e=>{e.stopPropagation();setMode(null);};
$('shd').onclick=e=>{e.stopPropagation();const g=SH,w=SHF,c=CO,corner=MODE==='corners';
 if(corner?c.length<3:!g){$('hint').textContent=corner?'A guard zone needs at least 3 corners':'Draw the shape on the picture first';return;}
 setMode(null);
 if(corner||w==='zone')tpost({action:'zone',pts:corner?c:ellPts(g,36)}).then(j=>j&&later(j.id,z=>zoneForm(z,true)));
 else if(w==='group'){const b=Object.assign({action:'group'},g),done=j=>later(j.id,t=>labelForm(t,true));
  send(b).then(done).catch(er=>{if(!/no echo/.test(er.message))return alert(er.message);
   if(confirm('There is no echo inside the shape.\n\nMark it as a fixed area (fishing ground, anchorage)?'))tpost(Object.assign(b,{kind:'fixed'})).then(j=>j&&done(j));});}
 else tpost(Object.assign({action:'shape',id:w},g));};
const marksAll=()=>{const m=O.marks||{};return (O.tracks||[]).concat(m.groups||[],m.zones||[],m.places||[]);};
async function later(id,f){await overlay();const t=marksAll().find(x=>x.id===id);if(t)f(t);}
// a form over the page. fields: [key, label, 'text' | {value: text} | 'check', value]
function form(title,fields,save,discard){const b=$('mf');b.replaceChildren();const f=document.createElement('form'),I={};f.noValidate=true;
 const mk=(t,p,txt)=>{const x=document.createElement(t);if(txt!=null)x.textContent=txt;p.appendChild(x);return x;};mk('h3',f,title);
 for(const[k,label,kind,val]of fields){const l=mk('label',f,kind==='check'?null:label);
  if(kind==='check'){l.className='c';I[k]=mk('input',l);I[k].type='checkbox';I[k].checked=val;l.append(label);}
  else if(kind==='text'){I[k]=mk('input',l);I[k].type='text';I[k].maxLength=120;I[k].value=val;I[k].autocomplete='off';}
  else{I[k]=mk('select',l);for(const v in kind){const o=mk('option',I[k],kind[v]);o.value=v;}I[k].value=val;}}
 const er=mk('div',f);er.className='er';const bt=mk('div',f);bt.className='bt';const close=()=>b.classList.remove('on');
 if(discard){const x=mk('button',bt,'Remove it again');x.type='button';x.onclick=()=>{close();discard();};}
 const s=mk('button',bt,'Save');s.className='p';const c=mk('button',bt,discard?'Close':'Cancel');c.type='button';c.onclick=close;
 f.onsubmit=async e=>{e.preventDefault();const v={};for(const k in I)v[k]=I[k].type==='checkbox'?I[k].checked:I[k].value;
  try{await save(v);close();}catch(x){er.textContent=x.message;}};
 f.onclick=e=>e.stopPropagation();f.onkeydown=e=>{e.stopPropagation();if(e.key==='Escape')close();};
 b.appendChild(f);b.classList.add('on');const t=f.querySelector('input[type=text]');if(t){t.focus();t.select();}}
function labelForm(t,fresh){const g=!!t.kind,F=[['name','Name','text',fresh&&t.name===t.id?'':t.name],['type','Type',MK.types,t.type],['identity','Identity',MK.ids,t.identity],['note','Note','text',t.note||'']];
 if(g)F.push(['count','Number of targets (empty = counted by RadarLink)','text',t.count_by==='operator'?String(t.count):''],['kind','Movement',{moving:'Follows its echoes',fixed:'Stays in place'},t.kind]);
 form((fresh?'New '+(g?'group ':'track '):g?'Group ':'Track ')+t.id,F,v=>{if(g)v.count=v.count.trim()===''?null:v.count.trim();return send(Object.assign({action:'edit',id:t.id},v));},
  fresh?()=>tpost({action:'drop',id:t.id}):null);}
function zoneForm(z,fresh){form((fresh?'New guard zone ':'Guard zone ')+z.id,[['name','Name','text',z.name],['mode','Alert when a track or group',{enter:'enters',leave:'leaves'},z.mode],['on','Switched on','check',z.on]],
 v=>send(Object.assign({action:'mark_edit',id:z.id},v)),fresh?()=>tpost({action:'mark_drop',id:z.id}):null);}
function labelsForm(){const F=labF()||O.label_fields||MK.def;form('Labels show (in this browser)',Object.entries(MK.fields).map(([k,v])=>[k,v,'check',F.includes(k)]),
 async v=>{LS.rl_lab=JSON.stringify(Object.keys(v).filter(k=>v[k]));tracks();});}
function popup(ev,rows,acts){const b=$('info');b.replaceChildren();
 for(const r of rows){const d=document.createElement('div');d.textContent=Array.isArray(r)?r[0]+': '+r[1]:r;b.appendChild(d);}
 for(const[txt,f]of acts){const x=document.createElement('button');x.textContent=txt;x.onclick=e=>{e.stopPropagation();b.style.display='none';f();};b.appendChild(x);}
 b.style.display='block';const w=$('wrap').getBoundingClientRect();b.style.left=Math.max(0,Math.min(ev.clientX-w.left+10,w.width-b.offsetWidth-4))+'px';
 b.style.top=Math.max(0,Math.min(ev.clientY-w.top-20,w.height-b.offsetHeight-4))+'px';}
$('mark').onclick=ev=>{ev.stopPropagation();if(MODE){setMode(null);return;}
 popup(ev,O.operator?['Mark on the picture:']:[],(O.operator?[['Group of targets',()=>startShape('group')],['Place',()=>setMode('place')],['Guard zone, round',()=>startShape('zone')],
  ['Guard zone with corners',()=>setMode('corners')],['Track history (CSV)',()=>{location.href='/api/history.csv';}]]:[]).concat([['Choose labels\u2026',labelsForm]]));};
function pick(d,ev,what){if(MODE)return;ev.stopPropagation();
 if(what==='track'||what==='group')return tinfo(d,ev);
 const del=()=>{if(confirm('Delete '+d.name+'?'))tpost({action:'mark_drop',id:d.id});};
 if(what==='zone')popup(ev,[['Guard zone',d.name],['Alert when',d.mode==='enter'?'entering':'leaving'],['State',d.on?'on':'off']],
  O.operator?[['Change',()=>zoneForm(d)],[d.on?'Switch off':'Switch on',()=>tpost({action:'mark_edit',id:d.id,on:!d.on})],['Delete',del]]:[]);
 else popup(ev,[['Place',d.name],['Bearing',n(d.brg)+'\u00b0'],['Range',n(d.dist,2)+' NM'],['Position',d.lat!=null?d.lat.toFixed(5)+', '+d.lon.toFixed(5):'-']],
  O.operator?[['Rename',()=>form('Place '+d.id,[['name','Name','text',d.name]],v=>send({action:'mark_edit',id:d.id,name:v.name}))],['Delete',del]]:[]);}
function suggest(a,ev){if(MODE)return;ev.stopPropagation();
 popup(ev,[['AI suggestion',a.id],['Certainty',a.sure+' %'],(O.operator?'Accept it to start a track on it.':'An operator can accept it.')],
  O.operator?[['Accept',()=>tpost({action:'ai_accept',id:a.id}).then(j=>j&&later(j.id,t=>labelForm(t,true)))],['Reject',()=>tpost({action:'ai_reject',id:a.id})]]:[]);}
function hoPick(h,ev){if(MODE)return;ev.stopPropagation();
 popup(ev,[['Handover from',h.from_name],['Common number',h.common],['Name',h.name],['Type',MK.types[h.type]||'-'],['Identity',MK.ids[h.identity]||'-'],['Note',h.note||'-'],
  ['Speed',n(h.spd)+' kn'],['Course',n(h.crs)+'\u00b0'],['Handed over by',h.by||'-'],['Answer within',Math.ceil((h.left_s||0)/60)+' min'],
  (h.sx!=null?'The square is the echo RadarLink suggests.':'No echo near the expected position yet.')],
  O.operator?(h.sx!=null?[['Accept on the suggested echo',()=>tpost({action:'ho_accept',hid:h.hid}).then(j=>j&&later(j.id,t=>labelForm(t)))]]:[]).concat(
   [['Accept on an echo I tap',()=>setMode('ho:'+h.hid,'Tap the echo of '+h.name+' (Esc to cancel)')],
    ['Reject\u2026',()=>form('Reject '+h.name,[['reason','Why (the other site is told)','text','']],v=>{if(!v.reason.trim())throw new Error('Give a reason');return send({action:'ho_reject',hid:h.hid,reason:v.reason.trim()});})]]):[]);}
function hoActs(t){const H=O.handover;if(!H||!H.on||!O.operator)return [];
 const busy=(H.outgoing||[]).filter(h=>h.tid===t.id&&(h.state==='sending'||h.state==='offered'));
 return busy.map(h=>['Withdraw handover to '+h.to_name,()=>tpost({action:'ho_cancel',hid:h.hid})]).concat(busy.length?[]:
  (H.sites||[]).filter(s=>s.send&&!s.pending).map(s=>['Hand over to '+s.name+(s.link==='down'?' (no link: sent later)':''),()=>tpost({action:'handover',id:t.id,to:s.id})]));}
function again(t){if(t.kind)startShape(t.id,{x:t.x,y:t.y,a:t.a,b:t.b,ang:t.ang});else setMode(t.id,'Tap where '+t.name+' is now (Esc to cancel)');}
function dropIt(t){if(confirm('Delete '+(t.kind?'group ':'track ')+t.name+'?'))tpost({action:'drop',id:t.id});}
function tinfo(t,ev){const g=!!t.kind;
 const rows=[[g?'Group':'Track',t.id+' '+t.name],['Type',MK.types[t.type]||'-'],['Identity',MK.ids[t.identity]||'-']].concat(g?[['Targets',cntTxt(t)],['Size',n(t.long_nm,2)+' \u00d7 '+n(t.wide_nm,2)+' NM'],['Tracks in it',t.tracks.join(', ')||'-']]:[],
  [['Bearing',n(t.brg)+'\u00b0'],['Range',n(t.dist,2)+' NM'],['Speed',n(t.spd)+' kn'],['Course',n(t.crs)+'\u00b0'],['CPA'+(g?' of the edge':''),n(t.cpa,2)+' NM'],['TCPA',n(t.tcpa)+' min'],['State',sttx(t)],
  ['Position',t.lat!=null?t.lat.toFixed(5)+', '+t.lon.toFixed(5):'-'],['Note',t.note||'-'],['By',t.operator?opn(t.operator):t.by||'-']].concat(t.ai?[['Suggested by',t.ai.name+' '+t.ai.version+' ('+t.ai.sure+' %)']]:[]));
 popup(ev,rows,O.operator?[['Label',()=>labelForm(t)],[g?'Move or resize':'Reposition',()=>again(t)]].concat(t.state!=='tracking'?[['Confirm',()=>tpost({action:'confirm',id:t.id})]]:[],
  hoActs(t),[['History',()=>{location.href='/api/history.csv?id='+t.id;}],['Delete',()=>dropIt(t)]]):[]);}
function ttable(){const g=(O.marks||{}).groups||[],T=O.tracks||[],used=new Set(),rows=[];
 for(const x of g){rows.push([x,'']);for(const t of T)if(x.tracks.includes(t.id)&&!used.has(t.id)){used.add(t.id);rows.push([t,'\u2514 ']);}}
 for(const t of T)if(!used.has(t.id))rows.push([t,'']);
 $('tt').classList.toggle('on',rows.length>0);const tb=$('ttb');tb.replaceChildren();
 for(const[t,in_]of rows){const tr=document.createElement('tr');if(t.state!=='tracking')tr.className='alarm';else if(t.danger)tr.className='danger';
  for(const c of [in_+t.id,t.name,t.type==='unknown'?'-':MK.types[t.type],t.identity==='unknown'?'-':MK.ids[t.identity],n(t.brg),n(t.dist,2),n(t.spd),n(t.crs),n(t.cpa,2),n(t.tcpa),sttx(t),
   [t.kind?cntTxt(t)+(t.count?' targets':''):'',t.note||''].filter(v=>v).join(', ')]){const td=document.createElement('td');td.textContent=c;tr.appendChild(td);}
  tr.onclick=ev=>{ev.stopPropagation();tinfo(t,ev);};tb.appendChild(tr);}}
"""
