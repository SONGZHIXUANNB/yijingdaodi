#!/usr/bin/env python3
"""
cineflow_studio.py — CineFlow v2.0 Interactive Visual Workbench (Zero-dependency local HTTP Studio).

Features:
- Real-time 60fps interactive scrubbing of comp.html (window.__cineSeek) + synced mix.wav audio playback
- Interactive beat timeline, read-window markers, keyboard shortcuts (Space / Left / Right)
- Live Palette Switcher (rebuilds theme.js via design_system.py)
- One-click Fast Preview (720p30 ~25s), Stills Sheet, Probe Audit, Foley Synth, BGM Upload + Remux,
  1080p30 180-deg Shutter Render, 4K60 Master Render, and 9-Leg Verify — with live streaming logs.

Usage:
  python cineflow_studio.py <project_dir> [--port 8765] [--no-browser]
"""
import argparse, json, mimetypes, os, pathlib, shutil, subprocess, sys, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
PALETTES_JSON = SKILL_ROOT / "themes" / "palettes.json"

STATE = {
    "project": None,
    "running": False,
    "task_name": "",
    "logs": [],
    "exit_code": None,
    "started_at": 0.0,
    "proc": None,
}
LOCK = threading.Lock()


def push_log(line):
    with LOCK:
        STATE["logs"].append(line.rstrip("\r\n"))
        if len(STATE["logs"]) > 600:
            STATE["logs"] = STATE["logs"][-600:]


def run_bg_task(name, cmd, cwd):
    with LOCK:
        if STATE["running"]:
            return False, f"已有任务正在运行: {STATE['task_name']}"
        STATE["running"] = True
        STATE["task_name"] = name
        STATE["logs"] = [f"$ {' '.join(cmd)}"]
        STATE["exit_code"] = None
        STATE["started_at"] = time.time()

    def worker():
        try:
            proc = subprocess.Popen(
                cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
            with LOCK:
                STATE["proc"] = proc
            for line in proc.stdout:
                push_log(line)
            rc = proc.wait()
            with LOCK:
                STATE["exit_code"] = rc
                STATE["running"] = False
                STATE["proc"] = None
                push_log(f"\n[DONE] {name} exited with code {rc} ({time.time() - STATE['started_at']:.1f}s)")
        except Exception as exc:
            with LOCK:
                STATE["exit_code"] = -1
                STATE["running"] = False
                STATE["proc"] = None
                push_log(f"\n[ERROR] {exc}")

    threading.Thread(target=worker, daemon=True).start()
    return True, "started"


def detect_default_cjk():
    for p in (r"C:\Windows\Fonts\NotoSansSC-VF.ttf", r"C:\Windows\Fonts\Deng.ttf", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            return p
    return None


def find_latest_mp4(proj):
    mp4s = sorted(proj.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return mp4s[0] if mp4s else None


STUDIO_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>CineFlow v2.0 Studio · 一镜到底可视化工作台</title>
<style>
:root {
  --bg: #0e0f12; --panel: #16181d; --panel2: #1d2027; --border: #2a2e38;
  --text: #f1f2f5; --mute: #8e94a4; --accent: #e83828; --accent2: #4f46e5; --ok: #22c55e; --warn: #f59e0b;
}
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); font: 13px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans SC", sans-serif; overflow: hidden; }
.app { display: grid; grid-template-rows: 50px 1fr 220px; grid-template-columns: 1fr 360px; height: 100vh; }
header { grid-column: 1 / 3; display: flex; align-items: center; justify-content: space-between; padding: 0 18px; background: var(--panel); border-bottom: 1px solid var(--border); }
.brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 15px; letter-spacing: -.01em; }
.brand .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 10px var(--accent); }
.brand small { color: var(--mute); font-weight: 500; font-size: 12px; }
.top-actions { display: flex; align-items: center; gap: 8px; }
.btn { background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 6px 12px; font-size: 12px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; transition: .15s; }
.btn:hover { background: #262a34; border-color: #3c4252; }
.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn.primary:hover { filter: brightness(1.1); }
.btn.indigo { background: var(--accent2); border-color: var(--accent2); color: #fff; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.badge { font-family: ui-monospace, Consolas, monospace; font-size: 11px; padding: 3px 8px; border-radius: 99px; background: var(--panel2); color: var(--mute); border: 1px solid var(--border); }

/* Stage Viewport */
.viewport-area { position: relative; display: flex; align-items: center; justify-content: center; padding: 18px; background: radial-gradient(circle at 50% 45%, #171920 0%, #0b0c0f 100%); overflow: hidden; }
.stage-shell { position: relative; width: 100%; max-width: 1120px; aspect-ratio: 16 / 9; background: #000; border-radius: 12px; overflow: hidden; box-shadow: 0 24px 70px rgba(0,0,0,.6), 0 0 0 1px rgba(255,255,255,.08); }
#comp-frame { position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; border: 0; transform-origin: 0 0; pointer-events: none; background: #f2f0ec; }
.vp-pill { position: absolute; right: 12px; top: 12px; background: rgba(14,15,18,.78); backdrop-filter: blur(8px); padding: 4px 10px; border-radius: 6px; font-family: ui-monospace, Consolas, monospace; font-size: 12px; color: #fff; border: 1px solid rgba(255,255,255,.12); }

/* Right Inspector */
.sidebar { grid-row: 2 / 4; grid-column: 2; background: var(--panel); border-left: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; }
.sec { padding: 14px 16px; border-bottom: 1px solid var(--border); }
.sec h4 { margin: 0 0 10px; font-size: 11px; text-transform: uppercase; letter-spacing: .1em; color: var(--mute); display: flex; justify-content: space-between; align-items: center; }
.pal-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.pal-item { background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 7px 9px; cursor: pointer; display: flex; align-items: center; gap: 8px; font-size: 12px; transition: .15s; }
.pal-item:hover { border-color: #4b5264; }
.pal-item.active { border-color: var(--accent); background: rgba(232,56,40,.12); }
.swatches { display: flex; gap: 2px; }
.swatches i { width: 10px; height: 10px; border-radius: 3px; display: block; border: 1px solid rgba(255,255,255,.15); }
.actions-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.actions-grid .full { grid-column: 1 / 3; }
.file-row { display: flex; gap: 6px; align-items: center; margin-top: 8px; }
.file-row input[type=file] { flex: 1; font-size: 11px; color: var(--mute); }
.beats-list { flex: 1; overflow-y: auto; padding: 10px 14px; }
.beat-item { display: flex; align-items: center; justify-content: space-between; padding: 6px 9px; border-radius: 6px; cursor: pointer; margin-bottom: 4px; background: var(--panel2); border: 1px solid transparent; font-size: 12px; }
.beat-item:hover { border-color: #3e4454; }
.beat-item.active { border-color: var(--accent); background: rgba(232,56,40,.14); }
.beat-item .bt { font-family: ui-monospace, Consolas, monospace; color: var(--accent); font-size: 11px; width: 48px; }
.beat-item .bn { flex: 1; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Bottom Timeline & Logs */
.bottom { grid-row: 3; grid-column: 1; background: var(--panel); border-top: 1px solid var(--border); display: grid; grid-template-rows: 96px 1fr; }
.transport { padding: 12px 18px 8px; border-bottom: 1px solid var(--border); display: flex; flex-direction: column; gap: 10px; }
.ctrl-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ctrl-left { display: flex; align-items: center; gap: 8px; }
.tc { font-family: ui-monospace, Consolas, monospace; font-size: 15px; font-weight: 700; min-width: 145px; }
.tc span { color: var(--mute); font-weight: 400; font-size: 12px; }
.scrub-wrap { position: relative; height: 28px; display: flex; align-items: center; }
.read-band { position: absolute; top: 8px; height: 12px; background: rgba(34,197,94,.25); border-left: 1px solid rgba(34,197,94,.6); border-right: 1px solid rgba(34,197,94,.6); pointer-events: none; border-radius: 2px; }
.ev-tick { position: absolute; top: 2px; width: 2px; height: 6px; background: rgba(232,56,40,.65); pointer-events: none; }
#scrubber { position: relative; z-index: 2; width: 100%; accent-color: var(--accent); cursor: pointer; }
.log-box { padding: 8px 16px; background: #0a0b0e; font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; color: #c9d1d9; overflow-y: auto; white-space: pre-wrap; line-height: 1.45; }
.log-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; color: var(--mute); font-size: 11px; }
.status-ok { color: var(--ok); }
.status-run { color: var(--warn); }
</style>
</head>
<body>
<div class="app">
  <header>
    <div class="brand">
      <div class="dot"></div>
      <span>CineFlow v2.0 Studio</span>
      <small id="proj-path">Loading...</small>
    </div>
    <div class="top-actions">
      <span class="badge" id="status-badge">IDLE</span>
      <button class="btn" onclick="reloadComp()">↻ 重载画面</button>
      <button class="btn indigo" onclick="runTask('preview')">⚡ 先出极速预览 (720p30 · ~25s)</button>
      <button class="btn primary" onclick="runTask('render_1080')">🎬 渲染 1080p30 180°快门成片</button>
    </div>
  </header>

  <main class="viewport-area">
    <div class="stage-shell" id="stage-shell">
      <iframe id="comp-frame" src="/project/comp.html"></iframe>
      <div class="vp-pill" id="vp-pill">t=0.000s · z=1.00x</div>
    </div>
  </main>

  <aside class="sidebar">
    <div class="sec">
      <h4>配色预设（实时重编译字体与色板）</h4>
      <div class="pal-grid" id="pal-grid"></div>
    </div>
    <div class="sec">
      <h4>渲染与质检工具箱</h4>
      <div class="actions-grid">
        <button class="btn" onclick="runTask('stills')">🎞️ 20帧关键帧抽检</button>
        <button class="btn" onclick="runTask('probe')">🔍 探针连续性质检</button>
        <button class="btn" onclick="runTask('foley')">🔊 重生成事件拟音</button>
        <button class="btn" onclick="runTask('verify')">✅ 9 维成片验收</button>
        <button class="btn full" onclick="runTask('render_4k')">💎 渲染 4K 60fps 旗舰母带 (确认后使用)</button>
      </div>
      <div class="file-row">
        <input type="file" id="bgm-file" accept=".mp3,.wav,.m4a,.aac">
        <button class="btn" onclick="uploadBgm()">🎵 替换BGM</button>
      </div>
    </div>
    <div class="sec" style="border-bottom:0;padding-bottom:4px">
      <h4>时间轴事件跳转 <span id="ev-count">0</span></h4>
    </div>
    <div class="beats-list" id="beats-list"></div>
  </aside>

  <section class="bottom">
    <div class="transport">
      <div class="ctrl-row">
        <div class="ctrl-left">
          <button class="btn primary" id="play-btn" onclick="togglePlay()">▶ 播放 (Space)</button>
          <button class="btn" onclick="stepFrame(-1)">◀ -1帧</button>
          <button class="btn" onclick="stepFrame(1)">+1帧 ▶</button>
          <button class="btn" onclick="seekTo(0)">⏮ 归零</button>
          <select id="speed-sel" class="btn" style="padding:5px 8px">
            <option value="0.5">0.5×</option>
            <option value="1" selected>1.0×</option>
            <option value="1.5">1.5×</option>
          </select>
          <label style="display:flex;align-items:center;gap:5px;color:var(--mute);margin-left:6px;cursor:pointer">
            <input type="checkbox" id="mute-chk"> 静音
          </label>
        </div>
        <div class="tc" id="tc">00.000s <span>/ 34.00s · F0000</span></div>
      </div>
      <div class="scrub-wrap" id="scrub-wrap">
        <input type="range" id="scrubber" min="0" max="34" step="0.01" value="0">
      </div>
    </div>
    <div class="log-box" id="log-box">
      <div class="log-head"><span>任务控制台日志（绿区 = 严格静止阅读窗，红点 = 声音/镜头事件）</span><span id="log-state">就绪</span></div>
      <div id="log-text">提示：直接拖动进度条或按 Space 实时预览 60fps 动画；满意后再点右上角「先出极速预览」或「渲染 1080p30 成片」。</div>
    </div>
  </section>
</div>
<audio id="audio-el" preload="auto"></audio>

<script>
let DUR = 34.0, FPS = 30, curT = 0, playing = false, lastRaf = 0, compReady = false;
const frameEl = document.getElementById('comp-frame');
const shellEl = document.getElementById('stage-shell');
const scrubEl = document.getElementById('scrubber');
const audioEl = document.getElementById('audio-el');

function fitFrame() {
  const r = shellEl.getBoundingClientRect();
  const s = r.width / 1920;
  frameEl.style.transform = `scale(${s})`;
}
window.addEventListener('resize', fitFrame);
setTimeout(fitFrame, 60);

async function initCompBridge() {
  compReady = false;
  const win = frameEl.contentWindow;
  if (!win) return;
  try {
    if (win.__cineReady) await win.__cineReady;
    const meta = win.__cineMeta || { dur: 34, fps: 30 };
    DUR = meta.dur || 34; FPS = meta.fps || 30;
    scrubEl.max = DUR;
    compReady = true;
    renderMarkers(meta.read || [], win.__cineEvents ? win.__cineEvents().events : []);
    await seekTo(curT);
  } catch (e) { console.error(e); }
}
frameEl.addEventListener('load', () => setTimeout(initCompBridge, 80));

function renderMarkers(reads, events) {
  const wrap = document.getElementById('scrub-wrap');
  wrap.querySelectorAll('.read-band, .ev-tick').forEach(n => n.remove());
  reads.forEach(([a, b]) => {
    const d = document.createElement('div');
    d.className = 'read-band';
    d.style.left = (a / DUR * 100) + '%';
    d.style.width = ((b - a) / DUR * 100) + '%';
    d.title = `静止阅读窗 ${a}s–${b}s`;
    wrap.appendChild(d);
  });
  const list = document.getElementById('beats-list');
  list.innerHTML = '';
  const major = events.filter(e => !e.kind.startsWith('key') && e.kind !== 'flash');
  document.getElementById('ev-count').textContent = major.length;
  major.forEach(ev => {
    const t = document.createElement('div');
    t.className = 'ev-tick';
    t.style.left = (ev.t / DUR * 100) + '%';
    wrap.appendChild(t);

    const row = document.createElement('div');
    row.className = 'beat-item';
    row.innerHTML = `<span class="bt">${ev.t.toFixed(2)}s</span><span class="bn">${ev.kind}</span>`;
    row.onclick = () => { pause(); seekTo(ev.t); };
    list.appendChild(row);
  });
}

async function seekTo(t) {
  curT = Math.max(0, Math.min(DUR, t));
  scrubEl.value = curT;
  const f = Math.round(curT * FPS);
  document.getElementById('tc').innerHTML = `${curT.toFixed(3)}s <span>/ ${DUR.toFixed(2)}s · F${String(f).padStart(4,'0')}</span>`;
  if (compReady && frameEl.contentWindow && frameEl.contentWindow.__cineSeek) {
    await frameEl.contentWindow.__cineSeek(curT);
    const cam = frameEl.contentWindow.__cineCam ? frameEl.contentWindow.__cineCam(curT) : { zoom: 1 };
    document.getElementById('vp-pill').textContent = `t=${curT.toFixed(3)}s · z=${cam.zoom.toFixed(2)}x`;
  }
}

function play() {
  if (playing) return;
  playing = true;
  if (curT >= DUR - 0.05) curT = 0;
  document.getElementById('play-btn').textContent = '⏸ 暂停 (Space)';
  lastRaf = performance.now();
  const spd = parseFloat(document.getElementById('speed-sel').value) || 1;
  if (audioEl.src && !document.getElementById('mute-chk').checked) {
    audioEl.currentTime = curT;
    audioEl.playbackRate = spd;
    audioEl.play().catch(() => {});
  }
  requestAnimationFrame(tick);
}

function pause() {
  playing = false;
  document.getElementById('play-btn').textContent = '▶ 播放 (Space)';
  audioEl.pause();
}

function togglePlay() { playing ? pause() : play(); }
function stepFrame(dir) { pause(); seekTo(curT + dir / FPS); }

function tick(now) {
  if (!playing) return;
  const spd = parseFloat(document.getElementById('speed-sel').value) || 1;
  const dt = Math.min(0.1, (now - lastRaf) / 1000) * spd;
  lastRaf = now;
  curT += dt;
  if (curT >= DUR) { curT = DUR; seekTo(curT); pause(); return; }
  seekTo(curT);
  requestAnimationFrame(tick);
}

scrubEl.addEventListener('input', e => { pause(); seekTo(parseFloat(e.target.value)); });
document.getElementById('mute-chk').addEventListener('change', e => { if (e.target.checked) audioEl.pause(); });
window.addEventListener('keydown', e => {
  if (e.target.tagName === 'INPUT') return;
  if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
  else if (e.code === 'ArrowLeft') { e.preventDefault(); stepFrame(-1); }
  else if (e.code === 'ArrowRight') { e.preventDefault(); stepFrame(1); }
});

function reloadComp() {
  pause();
  frameEl.src = '/project/comp.html?v=' + Date.now();
  audioEl.src = '/project/mix.wav?v=' + Date.now();
}

async function loadMeta() {
  const r = await fetch('/api/info').then(x => x.json());
  document.getElementById('proj-path').textContent = r.project;
  if (r.has_mix) audioEl.src = '/project/mix.wav?v=' + Date.now();
  const pg = document.getElementById('pal-grid');
  pg.innerHTML = '';
  Object.entries(r.palettes).forEach(([name, p]) => {
    const div = document.createElement('div');
    div.className = 'pal-item' + (name === r.active_palette ? ' active' : '');
    div.innerHTML = `<div class="swatches"><i style="background:${p.color.ground}"></i><i style="background:${p.color.ink}"></i><i style="background:${p.color.accent}"></i></div><span>${name}</span>`;
    div.onclick = () => runTask('apply_palette', { palette: name });
    pg.appendChild(div);
  });
}

async function runTask(action, extra = {}) {
  const r = await fetch('/api/run', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, ...extra }),
  }).then(x => x.json());
  if (!r.ok) alert(r.msg);
  pollStatus();
}

async function uploadBgm() {
  const f = document.getElementById('bgm-file').files[0];
  if (!f) { alert('请先选择本地 MP3 / WAV / M4A 配乐文件'); return; }
  const buf = await f.arrayBuffer();
  const r = await fetch('/api/remux_bgm?name=' + encodeURIComponent(f.name), { method: 'POST', body: buf }).then(x => x.json());
  if (!r.ok) alert(r.msg);
  pollStatus();
}

let wasRunning = false;
async function pollStatus() {
  const s = await fetch('/api/status').then(x => x.json());
  const badge = document.getElementById('status-badge');
  badge.textContent = s.running ? `RUNNING: ${s.task_name}` : (s.exit_code === 0 ? 'DONE ✓' : (s.exit_code == null ? 'IDLE' : `ERR (${s.exit_code})`));
  badge.style.color = s.running ? 'var(--warn)' : (s.exit_code === 0 ? 'var(--ok)' : 'var(--mute)');
  document.getElementById('log-state').textContent = s.running ? `执行中 (${s.elapsed.toFixed(0)}s)...` : '就绪';
  if (s.logs.length) {
    const lt = document.getElementById('log-text');
    lt.textContent = s.logs.join('\n');
    const lb = document.getElementById('log-box');
    lb.scrollTop = lb.scrollHeight;
  }
  if (wasRunning && !s.running && s.exit_code === 0) {
    if (s.task_name.startsWith('apply_palette') || s.task_name.startsWith('foley')) reloadComp();
    loadMeta();
  }
  wasRunning = s.running;
}

loadMeta();
setInterval(pollStatus, 1200);
</script>
</body>
</html>
"""


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return  # quiet console

    def _send(self, code, data, ctype="text/plain; charset=utf-8"):
        body = data.encode("utf-8") if isinstance(data, str) else data
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        proj = pathlib.Path(STATE["project"])

        if path == "/" or path == "/index.html":
            return self._send(200, STUDIO_HTML, "text/html; charset=utf-8")

        if path == "/api/info":
            db = json.loads(PALETTES_JSON.read_text(encoding="utf-8"))
            active_pal = ""
            tjs = proj / "theme.js"
            if tjs.exists():
                txt = tjs.read_text(encoding="utf-8", errors="ignore")
                for name in db["palettes"]:
                    if f'"name": "{name}"' in txt or f'"name":"{name}"' in txt:
                        active_pal = name
                        break
            return self._send(200, json.dumps({
                "project": str(proj),
                "has_mix": (proj / "mix.wav").exists(),
                "palettes": db["palettes"],
                "active_palette": active_pal,
            }, ensure_ascii=False), "application/json")

        if path == "/api/status":
            with LOCK:
                payload = {
                    "running": STATE["running"],
                    "task_name": STATE["task_name"],
                    "exit_code": STATE["exit_code"],
                    "elapsed": (time.time() - STATE["started_at"]) if STATE["running"] else 0.0,
                    "logs": STATE["logs"][-120:],
                }
            return self._send(200, json.dumps(payload, ensure_ascii=False), "application/json")

        if path.startswith("/project/"):
            rel = urllib.parse.unquote(path[len("/project/"):]).lstrip("/")
            target = (proj / rel).resolve()
            if not str(target).startswith(str(proj.resolve())) or not target.is_file():
                return self._send(404, "Not found")
            ctype, _ = mimetypes.guess_type(str(target))
            return self._send(200, target.read_bytes(), ctype or "application/octet-stream")

        return self._send(404, "Not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        proj = pathlib.Path(STATE["project"])
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length > 0 else b""
        py = sys.executable
        comp = str(proj / "comp.html")
        mix = str(proj / "mix.wav")

        if parsed.path == "/api/remux_bgm":
            qs = urllib.parse.parse_qs(parsed.query)
            name = os.path.basename((qs.get("name") or ["custom_bgm.mp3"])[0])
            bgm_path = proj / f"_bgm_{name}"
            bgm_path.write_bytes(body)
            ok, msg = run_bg_task("foley_bgm", [py, str(SCRIPTS_DIR / "cinema_foley.py"), comp, "--bgm", str(bgm_path), "--out", mix], proj)
            return self._send(200, json.dumps({"ok": ok, "msg": msg}))

        if parsed.path == "/api/run":
            req = json.loads(body.decode("utf-8") or "{}")
            act = req.get("action", "")
            cmd = None
            task_label = act
            if act == "apply_palette":
                pal = req.get("palette", "studio-ceramic")
                task_label = f"apply_palette:{pal}"
                cmd = [py, str(SCRIPTS_DIR / "design_system.py"), "apply", pal, comp]
                cjk = detect_default_cjk()
                if cjk:
                    cmd += ["--cjk", cjk]
            elif act == "stills":
                cmd = [py, str(SCRIPTS_DIR / "cineflow_render.py"), comp, "--stills",
                       "0.4,1.3,2.6,3.5,4.15,5.05,7.3,8.1,9.3,10.2,11.9,13.55,15.0,16.45,18.4,21.55,24.4,26.15,28.4,32.5",
                       "--cols", "4", "--out", str(proj / "stills_studio.png")]
            elif act == "probe":
                cmd = [py, str(SCRIPTS_DIR / "cine_audit.py"), "probe", comp]
            elif act == "foley":
                cmd = [py, str(SCRIPTS_DIR / "cinema_foley.py"), comp, "--out", mix]
            elif act == "preview":
                cmd = [py, str(SCRIPTS_DIR / "cineflow_render.py"), comp, "--preview", "--out", str(proj / "preview_720p30.mp4")]
                if os.path.exists(mix):
                    cmd += ["--sfx", mix]
            elif act == "render_1080":
                cmd = [py, str(SCRIPTS_DIR / "cineflow_render.py"), comp, "--out", str(proj / "master_1080p30.mp4")]
                if os.path.exists(mix):
                    cmd += ["--sfx", mix]
            elif act == "render_4k":
                cmd = [py, str(SCRIPTS_DIR / "cineflow_render.py"), comp, "--final", "--out", str(proj / "master_4k60.mp4")]
                if os.path.exists(mix):
                    cmd += ["--sfx", mix]
            elif act == "verify":
                mp4 = find_latest_mp4(proj)
                if not mp4:
                    return self._send(200, json.dumps({"ok": False, "msg": "未找到 MP4，请先生成预览或成片！"}))
                cmd = [py, str(SCRIPTS_DIR / "cine_audit.py"), "verify", str(mp4), "--comp", comp,
                       "--shots", "0,0.9,1.75,3.9,4.65,7.8,10.4,15.6,17.6,20.0,25.2,27.2,29.5", "--out", str(proj / "audit")]
            else:
                return self._send(400, json.dumps({"ok": False, "msg": f"unknown action {act}"}))

            ok, msg = run_bg_task(task_label, cmd, proj)
            return self._send(200, json.dumps({"ok": ok, "msg": msg}))

        return self._send(404, "Not found")


def main():
    ap = argparse.ArgumentParser(description="CineFlow v2.0 Interactive Visual Studio")
    ap.add_argument("project_dir", help="Project folder containing comp.html")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    proj = pathlib.Path(args.project_dir).resolve()
    if not (proj / "comp.html").exists():
        sys.exit(f"cineflow_studio.py: comp.html not found in {proj}")
    STATE["project"] = str(proj)

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), StudioHandler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"CineFlow v2.0 Studio running at {url}  (project: {proj})", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
