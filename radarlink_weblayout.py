# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Where things are on the live web page and on the Playback page. Only the arrangement: what the buttons do is in radarlink_web and
radarlink_webmarks, so moving something here changes nothing else.

* side  - wide screens: menu on the left, status and buttons on the right, the radar uses the full height
* bars  - phones held upright and square displays: menu and status above, buttons below
* full  - only the radar and one small button; a lost or frozen picture and alerts still show

The page itself takes the arrangement that makes the radar largest; there is no setting for it."""

HTML = '<aside id="side"></aside><button id="xf" title="Show the panels again (Esc)">&#10005; Exit</button>'

CSS = """
#xf{display:none;position:fixed;right:8px;top:8px;z-index:9;font:14px Segoe UI,Arial,sans-serif;min-height:34px;padding:2px 12px;background:#012c;color:#dfd;border:1px solid #4a4;border-radius:6px;cursor:pointer;opacity:.75}
#side{display:none}#rgi{font-size:14px;color:#b9cbc3;display:none}
body.side,body.full{--pl:172px;--pr:206px;margin:0;box-sizing:border-box;height:var(--H,100vh);overflow:hidden;padding:0 var(--pr) 0 var(--pl);display:flex;align-items:center;justify-content:center}
body.side.low{--pl:124px;--pr:156px}
body.side.tbl{--pr:clamp(230px,calc(100vw - var(--pl) - .84*var(--H,100vh)),450px)}
body.side #v,body.full #v{max-width:none;max-height:none;width:min(calc(100vw - var(--pl) - var(--pr)),calc(var(--H,100vh)*var(--ar,1)));height:auto}
body.side #top,body.side #side{position:fixed;top:0;bottom:0;box-sizing:border-box;padding:10px;display:flex;flex-direction:column;gap:7px;overflow:hidden auto;scrollbar-width:thin;background:#0b1411;z-index:7;text-align:left;line-height:1.3}
body.side #top{left:0;width:var(--pl);border:0;border-right:1px solid #2b3d36}
body.side #side{right:0;width:var(--pr);border-left:1px solid #2b3d36}
body.side #top .r1,body.side #top .r2,body.side #top .us{display:contents}
body.side #top .br{order:1;white-space:normal;font-size:11px;letter-spacing:0;overflow:visible}body.side #top .br b{display:block;font-size:17px;letter-spacing:0}
body.side #top .si{order:2;text-align:left;white-space:normal;max-width:none;font-size:17px;overflow-wrap:anywhere}body.side #top .si:empty{display:none}
body.side #top nav{order:3;flex-direction:column;overflow:visible;flex:none}body.side #top nav a{border-bottom:0;border-left:3px solid transparent;padding:8px 9px;font-size:15px}
body.side #top nav a.on{border-color:#4cc38a;background:#13241c}
body.side #top .rl-sec{order:4;margin-top:auto}body.side #top #rluser{order:5;max-width:none;white-space:normal;overflow-wrap:anywhere}body.side #top #rlout{order:6}
body.side #top button{min-height:34px}
body.side #top .foot{order:7;font-size:10px;padding:2px 0 0;text-align:left;line-height:1.3}
body.side.low #top .foot{display:none}body.side.low #top nav a{padding:5px 7px;font-size:14px}body.side.low #top .si{font-size:14px}
body.side.low #top,body.side.low #side{padding:6px;gap:5px}
#side #s{flex:none;flex-direction:column;align-items:stretch;gap:7px;padding:0;white-space:normal}#side #s .sp,#side #s .lq{display:none}#side #rgi{display:block}
#side #s #st{flex:none;min-width:0;white-space:normal;border:1px solid #2b3d36;min-height:40px;padding:6px 8px}#side #s #st.ok{background:#0f2a1c}
#side #s button,#side #s select{min-height:34px;width:100%;box-sizing:border-box}#side #clock{font-size:15px}
#side #al{margin:0;flex:none}#side #hint{position:static;width:auto;max-width:none;margin:0;flex:none}
#side #shp{position:static;transform:none;flex:none}
#side #tt,#side #tp{margin:0;padding:0;max-width:none;overflow:auto;min-height:90px;font-size:12px;flex:0 1 auto}
#side #tt th,#side #tt td{padding:3px 4px}#side #tt :is(th,td):is(:nth-child(3),:nth-child(4),:nth-child(10),:nth-child(12)){display:none}
#side #tp :is(th,td):is(:nth-child(8),:nth-child(10)){display:none}
#side #zc{position:static;margin-top:auto;flex:none;display:grid;grid-template-columns:1fr 1fr;gap:6px;z-index:auto}
#side #zc button{height:auto;min-height:38px;font-size:15px;width:100%}#side #tadd,#side #mark,#side #rng,#side #zl,#side #zff{grid-column:1/3}
#side #zl{text-align:center;background:none}#side #zo,#side #zi{font-size:20px}#side #zf{grid-column:1/3}
body.side.low #side #zc button{min-height:32px;font-size:13px;padding:0 3px}body.side.low #side #s button,body.side.low #side #s select{min-height:30px;font-size:13px;padding:0 3px}
body.side.low #side #s{display:grid;grid-template-columns:1fr 1fr;gap:5px}body.side.low #side :is(#st,#clock,#rgi){grid-column:1/3}body.side.low #side #s label{display:contents}
body.side.low #side :is(#tadd,#mark,#rng,#zf){grid-column:auto}body.side.low #side #zc{margin-top:0;gap:5px}body.side.low #side :is(#tt,#tp){order:9}
#below #zc{position:static;flex-wrap:wrap;justify-content:center;padding:8px 6px 0}#below #zc button{min-height:44px;height:auto;padding:0 12px}
body.full{--pl:0px;--pr:0px}body.full #xf{display:block}body.full #top,body.full .foot,body.full #below{display:none}
body.full #side{display:block;visibility:hidden;position:fixed;inset:0;z-index:6;pointer-events:none}
body.full #side #al.on,body.full #side #st.bad,body.full #side #hint.on,body.full #side #shp.on{visibility:visible;pointer-events:auto;position:fixed;left:50%;transform:translateX(-50%);max-width:80vw}
body.full #side #st.bad{top:8px;width:auto}body.full #side #al.on{bottom:8px}body.full #side #hint.on{top:56px}body.full #side #shp.on{bottom:8px;flex-direction:row}
body.full #side #tt,body.full #side #tp,body.full #side #zc{display:none}
"""

FULL_JS = r"""
function setFull(v){LAY.full=v;arrange();const d=document,e=d.documentElement;
 try{if(v&&e.requestFullscreen&&!d.fullscreenElement)e.requestFullscreen().catch(()=>{});else if(!v&&d.fullscreenElement)d.exitFullscreen().catch(()=>{});}catch(x){}}
$('zff').onclick=e=>{e.stopPropagation();setFull(true);};$('xf').onclick=()=>setFull(false);
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&LAY.full)setFull(false);});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&LAY.full&&!document.fullscreenElement)setFull(false);});
"""

JS = r"""
// ---- arrangement of the page (see radarlink_weblayout.py)
const LAY={now:'',full:false,narrow:window.matchMedia('(max-width:1180px)')};
function arrange(){const B=document.body,W=window.innerWidth,H=window.innerHeight,ar=cv.width/cv.height||1,low=H<560,pl=low?124:172,pr=low?156:206;
 B.style.setProperty('--H',H+'px');B.style.setProperty('--ar',ar);
 // height of the radar in both arrangements; the present one is kept unless the other is clearly better
 const a=Math.min((W-pl-pr)/ar,H),b=Math.min(W/ar,H-74-(LAY.narrow.matches?98:0)),k=LAY.now==='side'?.97:1.03;
 const side=a>b*k,to=LAY.full?'full':side?'side':LAY.narrow.matches?'below':'bars';
 B.classList.toggle('low',low);B.classList.toggle('tbl',on('tb')&&($('tt').classList.contains('on')||B.classList.contains('tg')));
 if(to===LAY.now)return;LAY.now=to;
 B.classList.toggle('side',to==='side');B.classList.toggle('full',to==='full');
 const S=$('side'),foot=document.querySelector('.foot');
 if(to==='side'||to==='full'){S.append($('s'),$('al'),$('tt'),$('tp'),$('hint'),$('shp'),$('zc'));$('top').append(foot);}
 else{(to==='below'?$('below'):document.querySelector('#top .r2')).append($('s'));B.insertBefore($('al'),$('wrap'));$('wrap').append($('hint'),$('shp'));if(to==='below')$('below').prepend($('zc'));else $('wrap').append($('zc'));
  $('below').after($('tt'),$('tp'));B.append(foot);}
 zApply();placeBoxes();if(O&&G)drawTracks();}
window.addEventListener('resize',arrange);arrange();setInterval(arrange,1000);
""" + FULL_JS


# ================================================================= Playback page: the same panels; #pc = controls, #ex = export
PB_CSS = CSS + """
#pc,#ex{line-height:1.35}
body.side{--pr:250px}body.side.low{--pr:206px}
body.side #pw,body.full #pw{line-height:0}
body.side #pic,body.full #pic{max-width:none;max-height:none;width:min(calc(100vw - var(--pl) - var(--pr)),calc(var(--H,100vh)*var(--ar,1)));height:auto}
#side #pc,#side #ex{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;flex:none;margin:0;padding:0;max-width:none}
#side .bar{display:contents}#side #pc>*,#side #pc .bar>*,#side #ex>*,#side #ex .bar>*{grid-column:1/5;box-sizing:border-box;width:100%;min-width:0}
#side button,#side select{font-size:14px;min-height:34px;padding:3px 6px}
#side :is(#first,#prev,#next,#last){grid-column:span 1!important}#side #first{order:3}#side #prev{order:3}#side #next{order:3}#side #last{order:3}
#side #day{order:0}#side #tm{order:1;font-size:15px;font-weight:600}#side #op{order:1}#side #sl{order:2}#side #play{order:4}#side #spd{order:5}#side #zff{order:6}
#side #st{order:7;text-align:left;font-size:12px;padding:6px 8px;border-radius:6px}
#side #ex{margin-top:auto;border-top:1px solid #2b3d36;padding-top:8px}
#side #ex :is(#seta,#setb){grid-column:1/3}#side #ex :is(#a,#b){grid-column:3/5;font-size:12px;align-self:center}
#side #ex #msg{min-height:0;font-size:13px;text-align:left}#side #ex .note{font-size:12px}#side #ex>.note{display:none}
body.side.low #side #pc #st{grid-column:1/5}
body.side.low #side button,body.side.low #side select{min-height:30px;font-size:13px}
body.full #side #pc,body.full #side #ex{display:none}
"""

PB_JS = r"""
// ---- arrangement of the page (see radarlink_weblayout.py)
const LAY={now:'',full:false};
function arrange(){const B=document.body,W=window.innerWidth,H=window.innerHeight,p=$('pic'),ar=p.naturalWidth?p.naturalWidth/p.naturalHeight:1,low=H<560,pl=low?124:172,pr=low?206:250;
 B.style.setProperty('--H',H+'px');B.style.setProperty('--ar',ar);B.classList.toggle('low',low);
 const a=Math.min((W-pl-pr)/ar,H),b=Math.min(W/ar,.66*H),k=LAY.now==='side'?.97:1.03,to=LAY.full?'full':a>b*k?'side':'bars';
 if(to===LAY.now)return;LAY.now=to;
 B.classList.toggle('side',to==='side');B.classList.toggle('full',to==='full');const foot=document.querySelector('.foot');
 if(to==='bars'){B.insertBefore($('pc'),$('none'));$('pw').after($('ex'));B.append(foot);}
 else{$('side').append($('pc'),$('ex'));$('top').append(foot);}
 if(PM)draw(PM);}
$('pic').addEventListener('load',arrange);window.addEventListener('resize',()=>{arrange();if(PM)draw(PM);});arrange();
""" + FULL_JS
