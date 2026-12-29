#!/usr/bin/env python3
"""
cineflow_studio.py — CineFlow v3.5 Interactive Visual Workbench (Zero-dependency local HTTP Studio).

Features:
- Real-time 60fps interactive scrubbing of comp.html (16:9 horizontal OR 9:16 vertical auto-fit!)
- Synced mix.wav audio playback, beat timeline, read-window bands, Space / Left / Right shortcuts
- Built-in Visual Review Gallery modal (style_frames.png, blender/lookdev.png, stills_studio.png, audit/contact_sheet.png)
- Built-in Live Copy & Tempo Editor (`project_config.json` -> `project_config.js`)
- Live Palette Switcher, BGM Upload (default `--bgm-mode pure` preserving original music), Auto-Stills, Probe,
  720p Preview, 1080p/4K 180° Rotary Shutter Render, and 6-Leg Hard-Safety Verify.

Usage:
  python cineflow_studio.py <project_dir> [--port 8765] [--no-browser]
"""
import argparse, json, mimetypes, os, pathlib, subprocess, sys, threading, time, urllib.parse, webbrowser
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


def read_project_config(proj):
    cfg_path = proj / "project_config.json"
    if cfg_path.exists():
        try:
            return json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
    return None


def save_project_config(proj, cfg):
    (proj / "project_config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (proj / "project_config.js").write_text(
        "window.CF_CONFIG = " + json.dumps(cfg, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )


def list_review_images(proj):
    cands = [
        ("定妆关键帧 (Gate 2)", "style_frames.png"),
        ("3D 定妆照 (可选)", "blender/lookdev.png"),
        ("全片关键帧抽检", "stills_studio.png"),
        ("抽检拼图 (stills.png)", "stills.png"),
        ("7 维硬底线验收表", "audit/contact_sheet.png"),
    ]
    found = []
    for title, rel in cands:
        p = proj / rel
        if p.exists():
            found.append({"title": title, "rel": rel, "mtime": int(p.stat().st_mtime)})
    return found


STUDIO_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>CineFlow v4.0 Studio · 无限画布一镜到底可视化工作台</title>
<style>
:root {
  --bg: #0e0f12; --panel: #16181d; --panel2: #1d2027; --border: #2a2e38;
  --text: #f1f2f5; --mute: #8e94a4; --accent: #e83828; --accent2: #4f46e5; --ok: #22c55e; --warn: #f59e0b;
}
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); font: 13px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans SC", sans-serif; overflow: hidden; }
.app { display: grid; grid-template-rows: 50px 1fr 220px; grid-template-columns: 1fr 380px; height: 100vh; }
header { grid-column: 1 / 3; display: flex; align-items: center; justify-content: space-between; padding: 0 18px; background: var(--panel); border-bottom: 1px solid var(--border); }
.brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 15px; letter-spacing: -.01em; }
.brand .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 10px var(--accent); }
.brand small { color: var(--mute); font-weight: 500; font-size: 12px; max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.top-actions { display: flex; align-items: center; gap: 8px; }
.btn { background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 8px; padding: 6px 11px; font-size: 12px; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 5px; transition: .15s; }
.btn:hover { background: #262a34; border-color: #3c4252; }
.btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn.primary:hover { filter: brightness(1.1); }
.btn.indigo { background: var(--accent2); border-color: var(--accent2); color: #fff; }
.btn.ok { background: #15803d; border-color: #16a34a; color: #fff; }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.badge { font-family: ui-monospace, Consolas, monospace; font-size: 11px; padding: 3px 8px; border-radius: 99px; background: var(--panel2); color: var(--mute); border: 1px solid var(--border); }

/* Stage Viewport (Auto-fits both 16:9 and 9:16) */
.viewport-area { position: relative; display: flex; align-items: center; justify-content: center; padding: 16px; background: radial-gradient(circle at 50% 45%, #171920 0%, #0b0c0f 100%); overflow: hidden; }
.stage-shell { position: relative; background: #000; border-radius: 12px; overflow: hidden; box-shadow: 0 24px 70px rgba(0,0,0,.6), 0 0 0 1px rgba(255,255,255,.08); }
#comp-frame { position: absolute; left: 0; top: 0; border: 0; transform-origin: 0 0; pointer-events: none; background: #0f1014; }
.vp-pill { position: absolute; right: 12px; top: 12px; background: rgba(14,15,18,.78); backdrop-filter: blur(8px); padding: 4px 10px; border-radius: 6px; font-family: ui-monospace, Consolas, monospace; font-size: 12px; color: #fff; border: 1px solid rgba(255,255,255,.12); z-index: 5; }

/* Right Inspector with Tabs */
.sidebar { grid-row: 2 / 4; grid-column: 2; background: var(--panel); border-left: 1px solid var(--border); display: flex; flex-direction: column; overflow: hidden; }
.tabs { display: grid; grid-template-columns: 1fr 1fr 1fr; border-bottom: 1px solid var(--border); background: #12141a; }
.tab-btn { background: transparent; border: 0; color: var(--mute); padding: 10px 6px; font-size: 12px; font-weight: 600; cursor: pointer; border-bottom: 2px solid transparent; }
.tab-btn.active { color: var(--text); border-bottom-color: var(--accent); background: var(--panel); }
.tab-pane { display: none; flex: 1; flex-direction: column; overflow-y: auto; }
.tab-pane.active { display: flex; }

.sec { padding: 13px 15px; border-bottom: 1px solid var(--border); }
.sec h4 { margin: 0 0 9px; font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: var(--mute); display: flex; justify-content: space-between; align-items: center; }
.pal-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.pal-item { background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 7px 9px; cursor: pointer; display: flex; align-items: center; gap: 8px; font-size: 12px; transition: .15s; }
.pal-item:hover { border-color: #4b5264; }
.pal-item.active { border-color: var(--accent); background: rgba(232,56,40,.12); }
.swatches { display: flex; gap: 2px; }
.swatches i { width: 10px; height: 10px; border-radius: 3px; display: block; border: 1px solid rgba(255,255,255,.15); }
.actions-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.actions-grid .full { grid-column: 1 / 3; }
.file-row { display: flex; gap: 6px; align-items: center; margin-top: 8px; }
.file-row input[type=file] { flex: 1; font-size: 11px; color: var(--mute); min-width: 0; }
.beats-list { flex: 1; overflow-y: auto; padding: 8px 14px; }
.beat-item { display: flex; align-items: center; justify-content: space-between; padding: 6px 9px; border-radius: 6px; cursor: pointer; margin-bottom: 4px; background: var(--panel2); border: 1px solid transparent; font-size: 12px; }
.beat-item:hover { border-color: #3e4454; }
.beat-item .bt { font-family: ui-monospace, Consolas, monospace; color: var(--accent); font-size: 11px; width: 48px; }
.beat-item .bn { flex: 1; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Config Editor */
.cfg-row { margin-bottom: 10px; }
.cfg-row label { display: flex; justify-content: space-between; font-size: 11.5px; color: var(--mute); margin-bottom: 4px; }
.cfg-input { width: 100%; background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; font-size: 12.5px; }
.line-card { background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; padding: 9px; margin-bottom: 8px; }
.line-card .lid { font-family: ui-monospace, Consolas, monospace; font-size: 10.5px; color: var(--accent); margin-bottom: 5px; }

/* Gallery Cards */
.gal-card { background: var(--panel2); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; margin-bottom: 10px; cursor: pointer; }
.gal-card:hover { border-color: var(--accent); }
.gal-card img { width: 100%; display: block; background: #0a0b0e; }
.gal-card .cap { padding: 7px 10px; font-size: 12px; font-weight: 600; display: flex; justify-content: space-between; }

/* Lightbox Modal */
.modal { position: fixed; inset: 0; background: rgba(5,6,9,.88); backdrop-filter: blur(8px); display: none; align-items: center; justify-content: center; flex-direction: column; z-index: 99; padding: 24px; }
.modal.open { display: flex; }
.modal img { max-width: 94vw; max-height: 82vh; border-radius: 10px; box-shadow: 0 24px 80px rgba(0,0,0,.75); border: 1px solid rgba(255,255,255,.15); }
.modal-bar { display: flex; align-items: center; justify-content: space-between; width: min(1200px, 94vw); margin-bottom: 12px; }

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
</style>
</head>
<body>
<div class="app">
  <header>
    <div class="brand">
      <div class="dot"></div>
      <span>CineFlow v4.0 Studio</span>
      <small id="proj-path">Loading...</small>
    </div>
    <div class="top-actions">
      <span class="badge" id="aspect-badge">16:9</span>
      <span class="badge" id="status-badge">IDLE</span>
      <button class="btn" onclick="reloadComp()">↻ 重载画面</button>
      <button class="btn indigo" onclick="runTask('preview')">⚡ 720p 极速预览</button>
      <button class="btn primary" onclick="runTask('render_1080')">🎬 渲染 180°快门终版</button>
    </div>
  </header>

  <main class="viewport-area" id="viewport-area">
    <div class="stage-shell" id="stage-shell">
      <iframe id="comp-frame" src="/project/comp.html"></iframe>
      <div class="vp-pill" id="vp-pill">t=0.000s · z=1.00x</div>
    </div>
  </main>

  <aside class="sidebar">
    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('tools', this)">🎛️ 渲染台</button>
      <button class="tab-btn" onclick="switchTab('editor', this)">📝 文案/节奏</button>
      <button class="tab-btn" onclick="switchTab('gallery', this)">🖼️ 验收画廊</button>
    </div>

    <!-- Tab 1: Tools & Palettes -->
    <div class="tab-pane active" id="pane-tools">
      <div class="sec">
        <h4>配色预设（实时重编译字体与色板）</h4>
        <div class="pal-grid" id="pal-grid"></div>
      </div>
      <div class="sec">
        <h4>Blender 3D & 渲染质检（按 4 关顺序）</h4>
        <div class="actions-grid">
          <button class="btn full ok" onclick="runTask('blender_lookdev')">👁️ Gate 2 · 3帧定妆照 (秒出审材质)</button>
          <button class="btn" onclick="runTask('blender_draft')">🧊 烘Blender草样</button>
          <button class="btn" onclick="runTask('blender_studio')">✨ 烘Blender高清</button>
          <button class="btn" onclick="runTask('stills')">🎞️ 自动抽检拼图</button>
          <button class="btn" onclick="runTask('probe')">🔍 探针连续性质检</button>
          <button class="btn" onclick="runTask('foley')">🔊 重生成拟音/氛围</button>
          <button class="btn" onclick="runTask('verify')">✅ 7 维硬底线验收</button>
          <button class="btn full" onclick="runTask('render_4k')">💎 渲染 4K 60fps 旗舰母带</button>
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
    </div>

    <!-- Tab 2: Live Copy & Rhythm Editor -->
    <div class="tab-pane" id="pane-editor">
      <div class="sec">
        <h4>实时微调（保存即生效，0秒重烘Blender）</h4>
        <div id="cfg-empty" style="color:var(--mute);font-size:12px;display:none">当前项目未使用 project_config.json（可在新项目中通过 --concept 自动生成）。</div>
        <div id="cfg-form" style="display:none">
          <div class="cfg-row">
            <label><span>整体节奏倍率 (tempoScale)</span><strong id="tempo-val">1.00×</strong></label>
            <input type="range" id="cfg-tempo" min="0.7" max="1.4" step="0.05" value="1.0" style="width:100%" oninput="document.getElementById('tempo-val').textContent=parseFloat(this.value).toFixed(2)+'×'">
          </div>
          <div class="cfg-row">
            <label><span>阅读窗额外停顿 (秒)</span><strong id="hold-val">+0.00s</strong></label>
            <input type="range" id="cfg-hold" min="0.0" max="1.2" step="0.1" value="0.0" style="width:100%" oninput="document.getElementById('hold-val').textContent='+'+parseFloat(this.value).toFixed(2)+'s'">
          </div>
          <div class="cfg-row">
            <label><span>内置电影声场氛围 (mood)</span></label>
            <select id="cfg-mood" class="cfg-input">
              <option value="dark">dark（曜石暗场电影铺底）</option>
              <option value="ceramic">ceramic（陶瓷明亮空间感）</option>
              <option value="minimal">minimal（极简低频微氛围）</option>
              <option value="none">none（纯拟音无铺底）</option>
            </select>
          </div>
          <div id="cfg-lines"></div>
          <button class="btn primary" style="width:100%;margin-top:6px" onclick="saveConfig()">💾 保存并即时刷新预览</button>
        </div>
      </div>
    </div>

    <!-- Tab 3: Visual Acceptance Gallery -->
    <div class="tab-pane" id="pane-gallery">
      <div class="sec" style="border-bottom:0">
        <h4>验收图一览（点击看全屏高清大图） <button class="btn" style="padding:3px 7px;font-size:11px" onclick="loadMeta()">↻</button></h4>
        <div id="gal-list"></div>
      </div>
    </div>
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
        <div class="tc" id="tc">00.000s <span>/ 20.00s · F0000</span></div>
      </div>
      <div class="scrub-wrap" id="scrub-wrap">
        <input type="range" id="scrubber" min="0" max="20" step="0.01" value="0">
      </div>
    </div>
    <div class="log-box" id="log-box">
      <div class="log-head"><span>任务控制台日志（绿区 = 严格静止阅读窗，红点 = 镜头/声音事件）</span><span id="log-state">就绪</span></div>
      <div id="log-text">提示：先点「Gate 2 · 3帧定妆照」确认 3D 质感 → 烘草样并预览节奏 → 满意后再烘高清与 180° 快门终版。</div>
    </div>
  </section>
</div>

<div class="modal" id="lightbox" onclick="if(event.target===this) closeModal()">
  <div class="modal-bar">
    <strong id="modal-title">预览</strong>
    <button class="btn" onclick="closeModal()">✕ 关闭 (Esc)</button>
  </div>
  <img id="modal-img" alt="Review">
</div>

<audio id="audio-el" preload="auto"></audio>

<script>
let DUR = 20.0, FPS = 30, COMP_W = 1920, COMP_H = 1080, curT = 0, playing = false, lastRaf = 0, compReady = false;
let currentCfg = null;
const frameEl = document.getElementById('comp-frame');
const shellEl = document.getElementById('stage-shell');
const vpArea = document.getElementById('viewport-area');
const scrubEl = document.getElementById('scrubber');
const audioEl = document.getElementById('audio-el');

function switchTab(id, btn) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('pane-' + id).classList.add('active');
  if (id === 'gallery') loadMeta();
}

function fitFrame() {
  const r = vpArea.getBoundingClientRect();
  const availW = Math.max(200, r.width - 36);
  const availH = Math.max(200, r.height - 36);
  const scale = Math.min(availW / COMP_W, availH / COMP_H);
  shellEl.style.width = Math.round(COMP_W * scale) + 'px';
  shellEl.style.height = Math.round(COMP_H * scale) + 'px';
  frameEl.style.width = COMP_W + 'px';
  frameEl.style.height = COMP_H + 'px';
  frameEl.style.transform = `scale(${scale})`;
  document.getElementById('aspect-badge').textContent = COMP_W >= COMP_H ? `16:9 (${COMP_W}×${COMP_H})` : `9:16 (${COMP_W}×${COMP_H})`;
}
window.addEventListener('resize', fitFrame);
setTimeout(fitFrame, 60);

async function initCompBridge() {
  compReady = false;
  const win = frameEl.contentWindow;
  if (!win) return;
  try {
    if (win.__cineReady) await win.__cineReady;
    const meta = win.__cineMeta || { dur: 20, fps: 30, w: 1920, h: 1080 };
    DUR = meta.dur || 20; FPS = meta.fps || 30;
    COMP_W = meta.w || 1920; COMP_H = meta.h || 1080;
    fitFrame();
    scrubEl.max = DUR;
    compReady = true;
    const evs = win.__cineEvents ? (win.__cineEvents().events || []) : [];
    renderMarkers(meta.read || [], evs);
    await seekTo(Math.min(curT, DUR));
  } catch (e) { console.error(e); }
}
frameEl.addEventListener('load', () => setTimeout(initCompBridge, 80));

function renderMarkers(reads, events) {
  const wrap = document.getElementById('scrub-wrap');
  wrap.querySelectorAll('.read-band, .ev-tick').forEach(n => n.remove());
  reads.forEach(w => {
    const a = Array.isArray(w) ? w[0] : w.t0, b = Array.isArray(w) ? w[1] : w.t1;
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
  if (e.code === 'Escape') { closeModal(); return; }
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT' || e.target.tagName === 'TEXTAREA') return;
  if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
  else if (e.code === 'ArrowLeft') { e.preventDefault(); stepFrame(-1); }
  else if (e.code === 'ArrowRight') { e.preventDefault(); stepFrame(1); }
});

function openModal(title, url) {
  document.getElementById('modal-title').textContent = title;
  document.getElementById('modal-img').src = url;
  document.getElementById('lightbox').classList.add('open');
}
function closeModal() { document.getElementById('lightbox').classList.remove('open'); }

function reloadComp() {
  pause();
  frameEl.src = '/project/comp.html?v=' + Date.now();
  audioEl.src = '/project/mix.wav?v=' + Date.now();
}

function renderConfigEditor(cfg) {
  currentCfg = cfg;
  if (!cfg) {
    document.getElementById('cfg-empty').style.display = 'block';
    document.getElementById('cfg-form').style.display = 'none';
    return;
  }
  document.getElementById('cfg-empty').style.display = 'none';
  document.getElementById('cfg-form').style.display = 'block';
  const ts = cfg.tempoScale ?? 1.0;
  const he = cfg.readHoldExtraSec ?? 0.0;
  document.getElementById('cfg-tempo').value = ts;
  document.getElementById('tempo-val').textContent = Number(ts).toFixed(2) + '×';
  document.getElementById('cfg-hold').value = he;
  document.getElementById('hold-val').textContent = '+' + Number(he).toFixed(2) + 's';
  document.getElementById('cfg-mood').value = cfg.mood || 'dark';
  const wrap = document.getElementById('cfg-lines');
  wrap.innerHTML = '';
  (cfg.lines || []).forEach((ln, idx) => {
    const div = document.createElement('div');
    div.className = 'line-card';
    div.innerHTML = `
      <div class="lid">#${idx + 1} · ${ln.id || ('line_' + idx)}</div>
      <input class="cfg-input" data-idx="${idx}" data-field="title" value="${(ln.title || '').replace(/"/g, '&quot;')}" placeholder="主标题金句" style="margin-bottom:5px">
      <input class="cfg-input" data-idx="${idx}" data-field="sub" value="${(ln.sub || '').replace(/"/g, '&quot;')}" placeholder="副标/辅助短语">
    `;
    wrap.appendChild(div);
  });
}

async function saveConfig() {
  if (!currentCfg) return;
  currentCfg.tempoScale = parseFloat(document.getElementById('cfg-tempo').value) || 1.0;
  currentCfg.readHoldExtraSec = parseFloat(document.getElementById('cfg-hold').value) || 0.0;
  currentCfg.mood = document.getElementById('cfg-mood').value || 'dark';
  document.querySelectorAll('#cfg-lines input').forEach(inp => {
    const idx = parseInt(inp.dataset.idx, 10);
    const fld = inp.dataset.field;
    if (currentCfg.lines && currentCfg.lines[idx]) currentCfg.lines[idx][fld] = inp.value;
  });
  const r = await fetch('/api/config', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(currentCfg),
  }).then(x => x.json());
  if (r.ok) reloadComp();
  else alert(r.msg || '保存失败');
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
  renderConfigEditor(r.config);
  const gl = document.getElementById('gal-list');
  gl.innerHTML = '';
  if (!r.gallery.length) {
    gl.innerHTML = '<div style="color:var(--mute);font-size:12px">暂无验收图。先点「3帧定妆照」或「自动抽检拼图」即可在这里直接看大图！</div>';
  } else {
    r.gallery.forEach(item => {
      const url = `/project/${item.rel}?v=${item.mtime}`;
      const card = document.createElement('div');
      card.className = 'gal-card';
      card.innerHTML = `<img src="${url}" loading="lazy"><div class="cap"><span>${item.title}</span><span style="color:var(--mute);font-size:11px">点击放大</span></div>`;
      card.onclick = () => openModal(item.title, url);
      gl.appendChild(card);
    });
  }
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
    if (s.task_name.startsWith('apply_palette') || s.task_name.startsWith('foley') || s.task_name.startsWith('blender_')) reloadComp();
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
        return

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
                "config": read_project_config(proj),
                "gallery": list_review_images(proj),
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

        if parsed.path == "/api/config":
            try:
                cfg = json.loads(body.decode("utf-8"))
                save_project_config(proj, cfg)
                return self._send(200, json.dumps({"ok": True}))
            except Exception as exc:
                return self._send(400, json.dumps({"ok": False, "msg": str(exc)}))

        if parsed.path == "/api/remux_bgm":
            qs = urllib.parse.parse_qs(parsed.query)
            name = os.path.basename((qs.get("name") or ["custom_bgm.mp3"])[0])
            bgm_path = proj / f"_bgm_{name}"
            bgm_path.write_bytes(body)
            cfg = read_project_config(proj) or {}
            bgm_mode = cfg.get("bgmMode", "pure")
            ok, msg = run_bg_task("foley_bgm", [py, str(SCRIPTS_DIR / "cinema_foley.py"), comp, "--bgm", str(bgm_path), "--bgm-mode", bgm_mode, "--out", mix], proj)
            return self._send(200, json.dumps({"ok": ok, "msg": msg}))

        if parsed.path == "/api/run":
            req = json.loads(body.decode("utf-8") or "{}")
            act = req.get("action", "")
            cmd = None
            task_label = act
            cfg = read_project_config(proj) or {}
            mood = cfg.get("mood", "dark")
            if act == "apply_palette":
                pal = req.get("palette", "studio-ceramic")
                task_label = f"apply_palette:{pal}"
                cmd = [py, str(SCRIPTS_DIR / "design_system.py"), "apply", pal, comp]
                cjk = detect_default_cjk()
                if cjk:
                    cmd += ["--cjk", cjk]
            elif act in ("blender_lookdev", "blender_draft", "blender_studio"):
                plan = proj / "blender" / "bake_plan.json"
                if not plan.exists():
                    return self._send(200, json.dumps({"ok": False, "msg": "未找到 blender/bake_plan.json，请先创建 3D 烘焙计划！"}))
                cmd = [py, str(SCRIPTS_DIR / "blender_bake.py"), str(proj), "--plan", str(plan)]
                if act == "blender_lookdev":
                    cmd.append("--lookdev")
                else:
                    cmd += ["--quality", "draft" if act == "blender_draft" else "studio"]
            elif act == "stills":
                cmd = [py, str(SCRIPTS_DIR / "cineflow_render.py"), comp, "--stills", "auto", "--cols", "4", "--out", str(proj / "stills_studio.png")]
            elif act == "probe":
                cmd = [py, str(SCRIPTS_DIR / "cine_audit.py"), "probe", comp]
            elif act == "foley":
                cmd = [py, str(SCRIPTS_DIR / "cinema_foley.py"), comp, "--mood", mood, "--out", mix]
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
                cmd = [py, str(SCRIPTS_DIR / "cine_audit.py"), "verify", str(mp4), "--comp", comp, "--out", str(proj / "audit")]
            else:
                return self._send(400, json.dumps({"ok": False, "msg": f"unknown action {act}"}))

            ok, msg = run_bg_task(task_label, cmd, proj)
            return self._send(200, json.dumps({"ok": ok, "msg": msg}))

        return self._send(404, "Not found")


def main():
    ap = argparse.ArgumentParser(description="CineFlow v4.0 Interactive Visual Studio")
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
    print(f"CineFlow v4.0 Studio running at {url}  (project: {proj})", flush=True)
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
