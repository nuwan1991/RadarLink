#!/usr/bin/env python3
"""
RadarLink - Radar Picture Capture & IP Transmit Server
For Furuno FAR-2157 (or any radar) video via USB capture card (UVC "camera").

Captures frames with OpenCV and serves them over HTTP:
  /           live web viewer
  /stream     MJPEG live stream (works in browser, VLC, OpenCV)
  /snapshot   single JPEG of latest frame
  /status     JSON status
  /settings   web settings page (capture, stream, serial)
  /api/targets, /api/nmea, /nmea/raw   radar serial data (see radarlink_serial.py)
Optional: saves periodic snapshots to disk (log/archive).
"""
import argparse, base64, datetime, json, os, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

import radarlink_serial as rser


class Grabber(threading.Thread):
    """Continuously reads the capture card; auto-reconnects on failure."""

    def __init__(self, args):
        super().__init__(daemon=True)
        self.a = args
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.jpeg = None
        self.frame_id = 0
        self.connected = False
        self.last_frame_time = 0.0
        self.fps = 0.0
        self.frame = None          # latest processed frame (for local preview)
        self.resolution = (0, 0)
        self.stop_event = threading.Event()
        self.reopen_event = threading.Event()   # set to re-open the device with new settings

    def reopen(self):
        self.reopen_event.set()

    def stop(self):
        self.stop_event.set()
        with self.cond:
            self.cond.notify_all()

    def open(self):
        backend = cv2.CAP_ANY
        if sys.platform.startswith("win"):
            backend = cv2.CAP_DSHOW
        elif sys.platform.startswith("linux"):
            backend = cv2.CAP_V4L2
        cap = cv2.VideoCapture(self.a.device, backend)
        if self.a.width and self.a.height:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.a.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.a.height)
        if self.a.mjpg:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def run(self):
        interval = 1.0 / self.a.fps
        last_save = 0.0
        while not self.stop_event.is_set():
            self.reopen_event.clear()
            cap = self.open()
            if not cap.isOpened():
                print(f"[!] Cannot open capture device {self.a.device}, retrying in 3s")
                self.connected = False
                self.reopen_event.wait(3)
                continue
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"[+] Capture device {self.a.device} opened at {w}x{h}")
            self.connected = True
            self.resolution = (w, h)
            fails, t_prev, last_sent = 0, time.time(), 0.0
            while not self.stop_event.is_set():
                if self.reopen_event.is_set():
                    print("[+] Re-opening capture device with new settings")
                    break
                ok, frame = cap.read()
                if not ok or frame is None:
                    fails += 1
                    if fails > 30:
                        print("[!] Lost video signal, reconnecting...")
                        break
                    time.sleep(0.05)
                    continue
                fails = 0
                now = time.time()
                if now - last_sent < interval:
                    continue  # keep draining the buffer, but throttle output
                last_sent = now
                interval = 1.0 / max(self.a.fps, 0.1)   # settings may change live
                if self.a.crop:
                    x, y, cw, ch = self.a.crop
                    cropped = frame[max(y, 0):y + ch, max(x, 0):x + cw]
                    if cropped.size:                     # ignore a crop outside the picture
                        frame = cropped
                if self.a.scale != 1.0:
                    frame = cv2.resize(frame, None, fx=self.a.scale, fy=self.a.scale,
                                       interpolation=cv2.INTER_AREA)
                if self.a.timestamp:
                    ts = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
                    cv2.putText(frame, ts, (10, frame.shape[0] - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
                    cv2.putText(frame, ts, (10, frame.shape[0] - 10),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
                ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, self.a.quality])
                if not ok:
                    continue
                data = buf.tobytes()
                with self.cond:
                    self.jpeg = data
                    self.frame = frame
                    self.frame_id += 1
                    dt = now - t_prev
                    self.fps = 0.9 * self.fps + 0.1 * (1.0 / dt if dt > 0 else 0)
                    self.last_frame_time = now
                    t_prev = now
                    self.cond.notify_all()
                if self.a.save_dir and now - last_save >= self.a.save_every:
                    last_save = now
                    self.save(data)
            cap.release()
            self.connected = False
            if not self.reopen_event.is_set():
                self.stop_event.wait(1)

    def save(self, data):
        d = datetime.datetime.utcnow()
        folder = os.path.join(self.a.save_dir, d.strftime("%Y-%m-%d"))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, d.strftime("radar_%H%M%S.jpg")), "wb") as f:
            f.write(data)

    def wait_frame(self, last_id, timeout=5.0):
        with self.cond:
            self.cond.wait_for(lambda: self.frame_id != last_id, timeout=timeout)
            return self.frame_id, self.jpeg


# ---------------------------------------------------------------- settings
# key: (type, min, max, effect)  effect: live = applies at once,
# reopen = capture device re-opened, serial = serial port re-opened
SPEC = {
    "device": (int, 0, 20, "reopen"), "width": (int, 160, 4096, "reopen"),
    "height": (int, 120, 4096, "reopen"), "mjpg": (bool, None, None, "reopen"),
    "fps": (float, 0.1, 30, "live"), "quality": (int, 10, 100, "live"),
    "scale": (float, 0.1, 1.0, "live"), "timestamp": (bool, None, None, "live"),
    "crop_on": (bool, None, None, "live"), "crop_x": (int, 0, 8192, "live"),
    "crop_y": (int, 0, 8192, "live"), "crop_w": (int, 16, 8192, "live"),
    "crop_h": (int, 16, 8192, "live"),
    "serial_on": (bool, None, None, "serial"), "serial_port": (str, None, None, "serial"),
    "serial_baud": (int, 300, 921600, "serial"),
}


def init_args(a):
    """Fill in attributes the settings API relies on (CLI and GUI both call this)."""
    if not hasattr(a, "crop_box"):
        a.crop_box = list(a.crop) if a.crop else [0, 0, 1024, 1024]
    a.crop_on = bool(a.crop)
    for k, v in (("serial_port", ""), ("serial_baud", 38400), ("nmea_port", 10110),
                 ("config_path", None)):
        if getattr(a, k, None) is None:
            setattr(a, k, v)
    if not hasattr(a, "serial_on"):
        a.serial_on = bool(a.serial_port)
    return a


def current_settings(a):
    x, y, w, h = a.crop_box
    return {"device": a.device, "width": a.width, "height": a.height, "mjpg": bool(a.mjpg),
            "fps": a.fps, "quality": a.quality, "scale": a.scale, "timestamp": bool(a.timestamp),
            "crop_on": bool(a.crop_on), "crop_x": x, "crop_y": y, "crop_w": w, "crop_h": h,
            "serial_on": bool(a.serial_on), "serial_port": a.serial_port or "",
            "serial_baud": a.serial_baud}


def save_config(a):
    """Write changed settings into the GUI's radarlink_config.json, if one is in use."""
    if not a.config_path:
        return
    try:
        with open(a.config_path) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg.update(current_settings(a))
    tmp = a.config_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, a.config_path)


def apply_settings(a, grabber, hub, stats, updates):
    """Validate and apply a dict of settings. Returns the list of effects triggered."""
    clean = {}
    for k, v in updates.items():
        if k not in SPEC:
            raise ValueError(f"Unknown setting '{k}'")
        typ, lo, hi, _ = SPEC[k]
        try:
            if typ is bool:
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes")
            elif typ is str:
                v = str(v).strip()[:200]
            else:
                v = typ(float(v)) if typ is int else typ(v)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid value for '{k}': {v!r}")
        if lo is not None and not lo <= v <= hi:
            raise ValueError(f"'{k}' must be between {lo} and {hi}")
        clean[k] = v
    effects = set()
    for k, v in clean.items():
        if k.startswith("crop_") and k != "crop_on":
            a.crop_box["xywh".index(k[-1])] = v
        else:
            setattr(a, k, v)
        effects.add(SPEC[k][3])
    a.crop = list(a.crop_box) if a.crop_on else None
    if "reopen" in effects:
        grabber.reopen()
    if "serial" in effects and hub:
        hub.restart(port=a.serial_port, baud=a.serial_baud, enabled=a.serial_on)
    stats["version"] = stats.get("version", 0) + 1
    save_config(a)
    return sorted(effects)


# ---------------------------------------------------------------- web pages
VIEWER = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RadarLink</title><style>
body{margin:0;background:#000;color:#9f9;font-family:sans-serif;text-align:center}
img{max-width:100vw;max-height:88vh;object-fit:contain}
body.tg img{max-height:62vh}
#s{padding:6px;font-size:14px}a{color:#9cf}
#tp{display:none;max-width:1000px;margin:4px auto;text-align:left;font-size:13px;padding:0 6px}
body.tg #tp{display:block}
table{border-collapse:collapse;width:100%}th,td{padding:2px 6px;border-bottom:1px solid #133;text-align:right}
th{color:#7c7;font-weight:normal}td:nth-child(2),th:nth-child(2){text-align:left}
#own{color:#cfc;margin:4px 0}.dim{color:#585}</style></head><body>
<div id="s"><b>RadarLink</b> live view &middot; <a href="/snapshot" target="_blank">snapshot</a>
&middot; <a href="/settings">settings</a> &middot; <span id="st"></span></div>
<img id="v" src="/stream">
<div id="tp"><div id="own"></div><table><thead><tr><th>#</th><th>Name</th><th>Brg</th><th>Dist</th>
<th>Spd</th><th>Crs</th><th>CPA</th><th>TCPA</th><th>Status</th><th>Age</th></tr></thead>
<tbody id="tb"></tbody></table><div id="ns" class="dim"></div></div>
<script>
const $=id=>document.getElementById(id);
const n=(v,d=1)=>v==null?'-':v.toFixed(d);
setInterval(async()=>{try{const r=await fetch('/status');const j=await r.json();
$('st').textContent=(j.connected?'SIGNAL OK':'NO SIGNAL')+' | '+j.fps.toFixed(1)+' fps | age '+j.age_s.toFixed(1)+'s | viewers '+j.clients;}
catch(e){$('st').textContent='connection lost';}},2000);
async function targets(){try{const r=await fetch('/api/targets');const j=await r.json();
 document.body.classList.toggle('tg',j.serial.enabled);
 if(!j.serial.enabled)return;
 const o=j.own||{};
 $('own').textContent='Own ship: HDG '+n(o.hdg)+' COG '+n(o.crs??o.cog)+' SOG '+n(o.spd??o.sog)+
  (o.lat!=null?'  '+o.lat.toFixed(4)+', '+o.lon.toFixed(4):'')+'   | '+j.targets.length+' targets';
 const tb=$('tb');tb.replaceChildren();
 for(const t of j.targets){const tr=document.createElement('tr');
  for(const c of [t.num,t.name||'',n(t.brg)+(t.brg_ref==='R'?'R':''),n(t.dist,2),n(t.spd),n(t.crs),
   n(t.cpa,2),n(t.tcpa),t.status||'',t.age_s+'s']){const td=document.createElement('td');td.textContent=c;tr.appendChild(td);}
  tb.appendChild(tr);}
 const s=j.serial;$('ns').textContent='Serial '+s.port+' @ '+s.baud+': '+(s.connected?'connected':'not connected')+
  ' | '+s.rate+' sentences/s | NMEA TCP port '+s.tcp_port+' ('+s.tcp_clients+' clients)'+(s.error?' | '+s.error:'');
}catch(e){}}
targets();setInterval(targets,2000);
$('v').onerror=function(){setTimeout(()=>{this.src='/stream?'+Date.now()},2000)};
</script></body></html>"""

SETTINGS_PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RadarLink settings</title><style>
body{margin:0;background:#0b0f0b;color:#cfe;font-family:sans-serif;font-size:15px}
main{max-width:640px;margin:auto;padding:10px}a{color:#9cf}
h1{font-size:18px;margin:6px 0}h2{font-size:15px;color:#8d8;margin:18px 0 6px;border-bottom:1px solid #244}
.row{display:flex;align-items:center;gap:8px;margin:6px 0;flex-wrap:wrap}
.row label{min-width:120px;color:#aca}input,select,button{font-size:15px;background:#122;color:#dfd;
border:1px solid #355;border-radius:4px;padding:5px 7px}input[type=number]{width:90px}
input[type=range]{flex:1;min-width:150px}button{cursor:pointer}button.p{background:#1a4d2a}
.v{min-width:40px;text-align:right}.note{color:#8a8;font-size:13px}
#warn{display:none;background:#6b1d1d;color:#fff;padding:8px;border-radius:4px;margin:8px 0}
#msg{position:sticky;top:0;background:#123;padding:6px;display:none;border-radius:4px}
#ss{font-size:13px;color:#aca;white-space:pre-wrap}</style></head><body><main>
<h1>RadarLink settings &middot; <a href="/">back to live view</a></h1>
<div id="warn">&#9888; Login is <b>OFF</b> &mdash; anyone who can open this page can change the settings.
Turn on <i>Require login</i> in the RadarLink window (Network tab) when testing is complete.</div>
<div id="msg"></div>

<h2>Stream (applies immediately)</h2>
<div class="row"><label>Frame rate (fps)</label><input type="range" id="fps" min="0.2" max="25" step="0.2"><span class="v" id="fps_v"></span></div>
<div class="row"><label>JPEG quality</label><input type="range" id="quality" min="10" max="100" step="1"><span class="v" id="quality_v"></span></div>
<div class="row"><label>Scale</label><input type="range" id="scale" min="0.2" max="1" step="0.05"><span class="v" id="scale_v"></span></div>
<div class="row"><label>Timestamp</label><input type="checkbox" id="timestamp"></div>
<div class="row"><label>Presets</label><button data-p="10,80,1">LAN / fast</button>
<button data-p="5,75,1">Normal</button><button data-p="1,50,0.6">VSAT / slow</button></div>
<div class="row"><label>Crop</label><input type="checkbox" id="crop_on">
X<input type="number" id="crop_x"> Y<input type="number" id="crop_y"></div>
<div class="row"><label></label>W<input type="number" id="crop_w"> H<input type="number" id="crop_h"></div>

<h2>Capture (re-opens the device)</h2>
<div class="row"><label>Capture device</label><input type="number" id="device" min="0" max="20"></div>
<div class="row"><label>Resolution</label><select id="res"><option value="">custom</option>
<option>640x480</option><option>800x600</option><option>1024x768</option><option>1280x720</option>
<option>1280x1024</option><option>1366x768</option><option>1600x1200</option><option>1920x1080</option></select>
<input type="number" id="width"> x <input type="number" id="height"></div>
<div class="row"><label>MJPG mode</label><input type="checkbox" id="mjpg"><span class="note">USB 2.0 cards at high resolution</span></div>
<div class="row"><label></label><button class="p" id="apply_cap">Apply capture settings</button></div>

<h2>Radar serial data (NMEA)</h2>
<div class="row"><label>Enabled</label><input type="checkbox" id="serial_on"></div>
<div class="row"><label>Serial port</label><input id="serial_port" list="ports" placeholder="COM3">
<datalist id="ports"></datalist><button id="refresh">Find ports</button></div>
<div class="row"><label>Baud rate</label><select id="serial_baud"><option>4800</option><option>9600</option>
<option>19200</option><option>38400</option><option>57600</option><option>115200</option></select></div>
<div class="row"><label></label><button class="p" id="apply_ser">Apply serial settings</button></div>
<div id="ss"></div>
<p class="note">Network address, port and login can only be changed in the RadarLink window on the radar PC.</p>
</main><script>
const $=id=>document.getElementById(id);
const LIVE=['fps','quality','scale','timestamp','crop_on','crop_x','crop_y','crop_w','crop_h'];
const CAP=['device','width','height','mjpg'], SER=['serial_on','serial_port','serial_baud'];
function msg(t,bad){const m=$('msg');m.textContent=t;m.style.display='block';m.style.background=bad?'#612':'#123';
 clearTimeout(msg.t);msg.t=setTimeout(()=>m.style.display='none',4000);}
function val(k){const e=$(k);if(e.type==='checkbox')return e.checked;
 if(e.type==='range'||e.type==='number'||k==='serial_baud')return Number(e.value);return e.value;}
function show(s){for(const k in s){const e=$(k);if(!e||e===document.activeElement)continue;
 if(e.type==='checkbox')e.checked=s[k];else e.value=s[k];}
 for(const k of ['fps','quality','scale'])$(k+'_v').textContent=$(k).value;
 $('res').value=[...$('res').options].some(o=>o.value===s.width+'x'+s.height)?s.width+'x'+s.height:'';}
async function send(keys){const body={};for(const k of keys)body[k]=val(k);
 try{const r=await fetch('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j=await r.json();if(!r.ok)throw new Error(j.error);show(j.settings);
  msg(j.effects.includes('reopen')?'Saved - capture device re-opening...':j.effects.includes('serial')?'Saved - serial port re-opened':'Saved');}
 catch(e){msg('Error: '+e.message,true);}}
let tmr;for(const k of LIVE){const e=$(k);e.addEventListener(e.type==='range'?'input':'change',()=>{
 if(e.type==='range')$(k+'_v').textContent=e.value;clearTimeout(tmr);tmr=setTimeout(()=>send([k]),300);});}
for(const b of document.querySelectorAll('[data-p]'))b.onclick=()=>{const[f,q,s]=b.dataset.p.split(',');
 $('fps').value=f;$('quality').value=q;$('scale').value=s;show({});send(['fps','quality','scale']);};
$('res').onchange=()=>{if($('res').value){const[w,h]=$('res').value.split('x');$('width').value=w;$('height').value=h;}};
$('apply_cap').onclick=()=>send(CAP);$('apply_ser').onclick=()=>send(SER);
$('refresh').onclick=async()=>{const r=await fetch('/api/serial/ports');const j=await r.json();
 const d=$('ports');d.replaceChildren();for(const[p,desc]of j.ports){const o=document.createElement('option');o.value=p;o.label=desc;d.appendChild(o);}
 msg(j.ports.length?'Found: '+j.ports.map(p=>p[0]+' ('+p[1]+')').join(', '):'No serial ports found');};
async function load(){try{const r=await fetch('/api/settings');const j=await r.json();
 $('warn').style.display=j.auth?'none':'block';show(j.settings);const s=j.serial;
 $('ss').textContent=!s.available?'pyserial is not installed on the radar PC.':
  'Status: '+(s.enabled?(s.connected?'connected':'NOT connected'):'disabled')+' | '+s.sentences+' sentences ('+s.bad_checksum+
  ' bad checksum) | '+s.rate+'/s | last '+(s.age_s<0?'-':s.age_s+'s ago')+'\\nTypes: '+(s.types.join(' ')||'-')+
  '\\nNMEA TCP share: port '+s.tcp_port+', '+s.tcp_clients+' clients'+(s.error?'\\n'+s.error:'');}catch(e){}}
load();setInterval(load,3000);
</script></body></html>"""


def make_handler(grabber, args, stats):
    auth_token = None
    if args.user:
        auth_token = "Basic " + base64.b64encode(f"{args.user}:{args.password}".encode()).decode()

    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            if args.verbose:
                super().log_message(fmt, *a)

        def check_auth(self):
            if auth_token and self.headers.get("Authorization") != auth_token:
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="RadarLink"')
                self.end_headers()
                return False
            return True

        def send_body(self, body, ctype, code=200):
            if isinstance(body, str):
                body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers(); self.wfile.write(body)

        def send_json(self, obj, code=200):
            self.send_body(json.dumps(obj), "application/json", code)

        def do_POST(self):
            if not self.check_auth():
                return
            if self.path.split("?")[0] != "/api/settings":
                self.send_error(404); return
            # JSON-only: browsers cannot send this cross-site without a CORS preflight,
            # which this server never approves, so other web pages cannot change settings.
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                self.send_json({"error": "Content-Type must be application/json"}, 415); return
            try:
                n = int(self.headers.get("Content-Length", 0))
                if n > 65536:
                    raise ValueError("Request too large")
                updates = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(updates, dict):
                    raise ValueError("Expected a JSON object")
                effects = apply_settings(args, grabber, stats.get("hub"), stats, updates)
            except ValueError as e:
                self.send_json({"error": str(e)}, 400); return
            self.send_json({"ok": True, "effects": effects, "settings": current_settings(args)})

        def do_GET(self):
            if not self.check_auth():
                return
            path = self.path.split("?")[0]
            hub = stats.get("hub")
            if path == "/":
                self.send_body(VIEWER, "text/html; charset=utf-8")
            elif path == "/settings":
                self.send_body(SETTINGS_PAGE, "text/html; charset=utf-8")
            elif path == "/api/settings":
                self.send_json({"settings": current_settings(args), "auth": bool(auth_token),
                                "serial": hub.status() if hub else {"available": False}})
            elif path == "/api/serial/ports":
                self.send_json({"ports": rser.list_ports()})
            elif path == "/api/targets":
                targets, own = hub.state.snapshot_targets() if hub else ([], {})
                self.send_json({"targets": targets, "own": own,
                                "serial": hub.status() if hub else {"enabled": False}})
            elif path == "/api/nmea":
                lines = hub.state.lines_since(0)[-100:] if hub else []
                self.send_json({"lines": [l for _, l in lines]})
            elif path == "/nmea/raw":
                if not hub:
                    self.send_error(404); return
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=ascii")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                seq = hub.state.seq
                try:
                    while not grabber.stop_event.is_set():
                        new = hub.state.wait(seq, timeout=5)
                        if new == seq:
                            continue
                        lines = hub.state.lines_since(seq); seq = new
                        self.wfile.write("".join(l + "\r\n" for _, l in lines).encode("ascii", "replace"))
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
            elif path == "/snapshot":
                _, jpg = grabber.wait_frame(-1, 0)
                if not jpg:
                    self.send_error(503, "No frame yet"); return
                self.send_body(jpg, "image/jpeg")
            elif path == "/status":
                self.send_json({
                    "connected": grabber.connected,
                    "fps": grabber.fps,
                    "age_s": time.time() - grabber.last_frame_time if grabber.last_frame_time else -1,
                    "clients": stats["clients"],
                })
            elif path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                stats["clients"] += 1
                last = -1
                try:
                    while not grabber.stop_event.is_set():
                        fid, jpg = grabber.wait_frame(last)
                        if jpg is None or fid == last:
                            continue
                        last = fid
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n")
                        self.wfile.write(f"Content-Length: {len(jpg)}\r\n\r\n".encode())
                        self.wfile.write(jpg); self.wfile.write(b"\r\n")
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    stats["clients"] -= 1
            else:
                self.send_error(404)
    return H


def list_devices(maxn=10):
    print("Probing capture devices...")
    for i in range(maxn):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ok, f = cap.read()
            print(f"  device {i}: {'OK ' + str(f.shape[1]) + 'x' + str(f.shape[0]) if ok else 'opens, no frame'}")
        cap.release()


class DualStackServer(ThreadingHTTPServer):
    """Listens on IPv6 and IPv4 at once (IPv4 clients arrive as ::ffff:a.b.c.d)."""
    address_family = socket.AF_INET6

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except (AttributeError, OSError):
            pass
        super().server_bind()


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def make_server(host, port, handler):
    """'0.0.0.0', '::' or '' = all addresses, IPv4 + IPv6 (falls back to IPv4 only
    if IPv6 is unavailable). Any other address = listen on that address only."""
    if host in ("", "0.0.0.0", "::"):
        if socket.has_ipv6:
            try:
                return DualStackServer(("::", port), handler)
            except OSError as e:
                print(f"[!] IPv6 not available ({e}); listening on IPv4 only")
        return ThreadingHTTPServer(("0.0.0.0", port), handler)
    if ":" in host:
        return IPv6Server((host.strip("[]"), port), handler)
    return ThreadingHTTPServer((host, port), handler)


def _setup(a):
    init_args(a)
    a.crop = list(a.crop_box) if a.crop_on else None
    g = Grabber(a); g.start()
    hub = rser.SerialHub(a.serial_port, a.serial_baud, a.nmea_port, enabled=a.serial_on).start()
    stats = {"clients": 0, "version": 0, "hub": hub}
    srv = make_server(a.host, a.port, make_handler(g, a, stats))
    srv.daemon_threads = True
    srv.radar_hub = hub
    return g, srv, stats


def start_server(a):
    """Start capture, serial and HTTP server in background threads. Returns (grabber, httpd, stats);
    stats["hub"] is the SerialHub and stats["version"] increases when the web page changes settings."""
    g, srv, stats = _setup(a)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return g, srv, stats


def stop_server(g, srv):
    g.stop()
    hub = getattr(srv, "radar_hub", None)
    if hub:
        hub.stop()
    srv.shutdown()
    srv.server_close()


def main():
    p = argparse.ArgumentParser(description="RadarLink: radar capture -> IP stream server")
    p.add_argument("--device", type=int, default=0, help="capture card index (see --list)")
    p.add_argument("--list", action="store_true", help="list capture devices and exit")
    p.add_argument("--width", type=int, default=1280); p.add_argument("--height", type=int, default=1024)
    p.add_argument("--mjpg", action="store_true", help="request MJPG from card (helps USB2 cards at high res)")
    p.add_argument("--fps", type=float, default=5, help="output frame rate (radar ~ 1-10 is plenty)")
    p.add_argument("--quality", type=int, default=75, help="JPEG quality 1-100")
    p.add_argument("--scale", type=float, default=1.0, help="resize factor to save bandwidth, e.g. 0.75")
    p.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="crop region")
    p.add_argument("--timestamp", action="store_true", help="overlay UTC timestamp")
    p.add_argument("--host", default="0.0.0.0", help="0.0.0.0 = all IPv4 + IPv6 addresses"); p.add_argument("--port", type=int, default=8080)
    p.add_argument("--user"); p.add_argument("--password", default="")
    p.add_argument("--save-dir", help="folder for periodic snapshots")
    p.add_argument("--save-every", type=float, default=60, help="seconds between saved snapshots")
    p.add_argument("--serial", dest="serial_port", metavar="PORT",
                   help="radar NMEA serial port, e.g. COM3 (or a pyserial URL)")
    p.add_argument("--baud", dest="serial_baud", type=int, default=38400,
                   help="serial baud rate (IEC 61162-1: 4800, IEC 61162-2: 38400)")
    p.add_argument("--nmea-port", type=int, default=10110, help="TCP port sharing NMEA (0 = off)")
    p.add_argument("--config", dest="config_path", help="JSON file to save web settings changes into")
    p.add_argument("--verbose", action="store_true")
    a = p.parse_args()
    if a.list:
        list_devices(); return

    g, srv, stats = _setup(a)
    where = "all IPv4 + IPv6 addresses" if srv.address_family == socket.AF_INET6 and a.host in ("", "0.0.0.0", "::") else a.host
    print(f"[+] RadarLink serving on port {a.port} ({where})  (stream: /stream, snapshot: /snapshot,"
          f" settings: /settings)")
    if not a.user:
        print("[!] Login is OFF - anyone who can reach this port can view and change settings")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
        stop_server(g, srv)


if __name__ == "__main__":
    main()
