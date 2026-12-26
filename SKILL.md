---
name: 一镜到底
description: "原创商用级单文件 HTML 光学一镜到底（CineFlow v2.0）动效短片引擎：180° 梯形旋转快门线性光真实运动模糊 + 闭式二阶阻尼弹簧与错峰零件追随 + 5 套 WCAG 设计系统与 WOFF2 字体子集内联 + 真实摄影原生 SVG 光学材质滤镜 + 事件驱动立体声拟音 + 9 维防 PPT 机器验收。完全独立自包含、零 Remotion/第三方依赖、100% 商用安全。当用户提到“一镜到底”、制作 15–45 秒旗舰产品发布片、品牌概念短片、UI Reel、功能演示，或彻底解决动效视频像 PPT/卡顿/不丝滑时使用。"
---

# 一镜到底 · CineFlow v2.0（原创商用光学连续镜头引擎）

> **完全独立自包含**：本技能 100% 原创代码与 SIL OFL 1.1 开源字体，**不依赖、不引用、不导入** Remotion、`my-motion-library`、`视频工作流` 或任何第三方非商用仓库。

## 为什么这套 v2.0 引擎能做出真正“丝滑且高级”的一镜到底

1. **180° 梯形旋转快门线性光积分（`scripts/cineflow_render.py`）**：彻底告别 0° 快门硬截屏带来的 30fps 跳帧频闪感；根据 `window.__cineMotion(t0, t1)` 动态计算每帧 `4–48` 次子帧采样，在 IEC 61966-2-1 Linear RGB 空间按梯形旋转快门加权积分；静止帧自动跳过保持绝对锐利，硬切帧自动只积分单侧避免重影。
2. **闭式二阶阻尼物理弹簧与错峰惯性（`engine/cineflow.js` → `window.CF`）**：严禁全片用对称 `cubicInOut` 滑轨看展板；核心动作必须使用低 `t80`（`0.20–0.28`）爆发曲线（`CF.curve.snap / whip`）、闭式二阶弹簧（`CF.spring` / `CF.chase`）与零件错峰频率（`CF.staggerCorners` 四个角标各自不同角频率与微延迟）。
3. **真实摄影 + 原生 SVG 物理光学滤镜（零 `<canvas>` 假 3D、零土味黑底炫光）**：真实高清照片作为核心材质，通过原生 SVG `feComponentTransfer`（工业黑体热光谱）、`luminanceToAlpha`（按画面自身明暗逐像素冷却显影）、`12×8 → 24×16 → 48×32 → 96×64` 热态马赛克解析与镜头景深对焦追踪（`CF.opticalFocusBlur`）制造真实光学质感。
4. **WCAG 设计系统 + WOFF2 字体子集内联（`themes/palettes.json` + `scripts/design_system.py`）**：5 套原生配色（`studio-ceramic`、`obsidian-optics`、`atelier-linen`、`cobalt-blueprint`、`titanium-slate`）+ 5 套 SIL OFL 1.1 英文字体 + 本机 `NotoSansSC-VF.ttf` 自动子集化为 WOFF2 base64 内联进 `theme.js`，彻底杜绝 `Microsoft YaHei` 默认字体回退。
5. **事件驱动单房声场（`scripts/cinema_foley.py`）**：直接读取 `window.__cineEvents()` 与 120Hz 镜头缩放速度曲线生成混音，全片仅保留 1 次校准低频 sub 冲击，拟音总线 220Hz 四阶高通 + 3.5kHz 空气感提升，并在阅读窗硬切真实静音。

---

## 标准 6 步工作流（严禁跳步）

### Step 1 · 确定视觉概念与配色方案（硬规则）
先提出 **3 个底层画面逻辑完全不同的视觉概念**（绝不做“同一套卡片换三套文案”），每套必须写明：
- **核心视觉隐喻**（如：黑体热态逐像素冷却 / 1×→150× 光学微距深潜 / 游标卡尺精密对焦 / 单零件变形贯通）；
- **Hook 首帧画面**；
- **每个段落边界的真实视觉承接物（Carry）**；
- **明确排除项**（无巨型黑板横移展板、无代码硬画假 3D、无粒子彩带、无土味 MG 图标）；
- **选用 `themes/palettes.json` 中的配色预设名**（推荐优先 `studio-ceramic` / `atelier-linen` / `titanium-slate` 等大面积克制留白体系）。

### Step 2 · 编写节拍与承接分镜表（`BEAT_SHEET.md`）
- 黄金时长：**24–38 秒**（高密度电影级视听魔术，禁止强拉 80–120 秒注水停顿）。
- 节拍时长跨度 `>= 4×`（如 `0.20s` 闪切爆点 vs `4.5s` 冷却显影与 `2.0s` 死静落版），`CV >= 0.25`。
- 明确列出 **3–4 段真正 100% 死静的阅读窗口**（`window.__cineMeta.read`，期间零推镜、零手抖、零闪烁）。

### Step 3 · 准备素材与工程脚手架
```powershell
python scripts/init_cineflow.py <project_dir> --mosaic <hero_3to2.jpg>
```
将真实高分辨率产品/建筑照片统一裁切为干净的 `3:2`（如 `1440×960`）放入 `<project_dir>/photos/`，确保无水印、无裁切文字；同时生成 `hero_96.png` 与 `hero.blocks.js`。

### Step 4 · 编写单文件 `comp.html` + 生成 `theme.js` + 预检探针
`comp.html` 必须严格履行以下契约：
- `<script src="theme.js"></script>` 与 `<script src="cineflow.js"></script>`
- `window.__cineReady`（等待 `CF_THEME.ready`、`document.fonts.ready` 及所有 `<img>.decode()` 完成）
- `window.__cineSeek(t)`（纯函数，重复调用像素完全一致；隐藏元素一律 `display:none`，禁用 3D 变换压糊 DOM 文字）
- `window.__cineCam(t)`（返回 `{x, y, zoom, rot}`，在 `read` 窗内严格冻结量化）
- `window.__cineTrack(t)`（返回各核心元素的屏幕投影框 `CF.projectRect(M, rect)`）
- `window.__cineMotion(t0, t1)`（调用 `CF.estimateMotion`，返回有限像素位移驱动 180° 快门）
- `window.__cineEvents()`（导出事件时间轴、脉冲窗口与静音门控给 `cinema_foley.py`）
- `window.__cineMeta = { dur, fps: 30, w: 1920, h: 1080, cuts: [...], inFrame: {...}, read: [...] }`

生成字体配色并执行渲染前双检：
```powershell
python scripts/design_system.py apply studio-ceramic <project_dir>/comp.html --cjk C:\Windows\Fonts\NotoSansSC-VF.ttf
python scripts/cineflow_render.py <project_dir>/comp.html --stills 0.4,3.5,8.2,12.5,16.2,21.5,25.5,32.0 --out <project_dir>/stills.png
python scripts/cine_audit.py probe <project_dir>/comp.html
```
**硬规则**：必须肉眼检查 `stills.png` 的排版对齐、热冷却状态、留白呼吸感，且 `probe` 的 `continuity >= 0.75`、`inFrame` 全为 `0` 裁切，才允许进入正式渲染！

### Step 5 · 极速预览 + 可视化工作台确认（硬规则：严禁跳过直接出完整成片！）
```powershell
# 1. 生成事件驱动混音
python scripts/cinema_foley.py <project_dir>/comp.html --out <project_dir>/mix.wav

# 2. 先出 720p30 极速预览版（0°快门，约 20–30 秒完成），严禁未经用户确认直接启动长耗时 180° 快门全片渲染！
python scripts/cineflow_render.py <project_dir>/comp.html --preview --out <project_dir>/preview_720p30.mp4 --sfx <project_dir>/mix.wav

# 3. 启动 CineFlow 可视化工作台（60fps 实时拖动预览 + 音画同步 + 切换配色 + 替换BGM + 一键渲染）
python scripts/cineflow_studio.py <project_dir>
```
**必须等用户看过极速预览（或在可视化工作台里确认满意）并明确指示导出完整版后，才执行正式 180° 梯形旋转快门渲染：**
```powershell
python scripts/cineflow_render.py <project_dir>/comp.html --out <project_dir>/draft_1080p30.mp4 --sfx <project_dir>/mix.wav
# 客户终审确认后可加 --final 出 4K 60fps 终版母带；换音乐可用 --remux 极速无损重封装
```

### Step 6 · 9 维防 PPT 与光学质量验收（必须全 PASS 才可交付）
```powershell
python scripts/cine_audit.py verify <project_dir>/draft_1080p30.mp4 --comp <project_dir>/comp.html --shots 0,... --out <project_dir>/audit
```
必须全部通过 9 项指标：`cadence`（CV ≥ 0.25）、`rest`（静止 ≥ 25% & 最长静段 ≥ 1.0s）、`burst`、`energy_shape`（≥ 0.35）、`audio`（峰值 ≤ -3 dBFS、0 削波、静默 ≥ 15%）、`continuity`（≥ 0.70）、`shutter_blur`（180° 旋转快门）、`framing`（0 裁切）、`read_gate`（阅读窗 100% 逐像素零漂移），并肉眼抽检 `audit/contact_sheet.png` 与动态模糊帧后交付。

---

## 核心铁律（违背即返工）
1. **单视觉焦点原则**：画面至少 60%–70% 为克制底色留白，任意时刻只允许 1 个视觉主角，严禁多列展板堆砌。
2. **禁止滑轨看展板**：镜头在巨型黑底画布上左右平移停靠展板，本质仍是 PPT；每个边界必须有真实可见的形态/尺度/零件承接。
3. **禁止无快门硬跳帧**：高速镜头与大位移必须经 `cineflow_render.py` 180° 线性光旋转快门积分，严禁 0° 硬抽帧。
4. **禁止代码硬画塑料 3D 与默认微软雅黑**：优先用真实摄影 + 原生 SVG 光学滤镜；所有字体必须经 `design_system.py` WOFF2 子集内联。
5. **静止窗必须绝对死静**：阅读停留期禁止微推镜、禁止手持漂移、禁止光标闪烁，确保像素 100% 锁定。

6. **先出预览、确认后再渲染完整版**：任何项目在 `probe` 与关键帧抽检通过后，**必须先运行 `--preview` 生成 720p30 极速预览（~25秒）并提供 `cineflow_studio.py` 可视化工作台让用户确认节奏与细节**，严禁跳过预览直接启动长耗时 180° 快门全片渲染。

## 工具与文件索引
| 路径 | 职责 |
|---|---|
| `engine/cineflow.js` | 原创闭式二阶阻尼弹簧、错峰追随、景深对焦、黑体光谱与 0.3×–300× 对数摄影机引擎（`window.CF`） |
| `themes/palettes.json` | 5 套 WCAG 实测配色与 SIL OFL 1.1 排版预设 |
| `fonts/` | 官方 Google Fonts SIL OFL 1.1 字体文件（DM Serif Display / Playfair Display / Plus Jakarta Sans / Space Grotesk / JetBrains Mono） |
| `scripts/design_system.py` | 配色检查 + OFL & CJK 字体自动子集化内联生成 `theme.js` |
| `scripts/cineflow_studio.py` | **本地可视化工作台 GUI**：60fps 实时进度条预览、音画同步播放、一键切换 5 套配色、上传本地 BGM 无损替换、一键预览/成片/质检 |
| `scripts/cineflow_render.py` | `--preview` 极速 720p30 预览 + 180° 梯形旋转快门线性光并行渲染器 + `--stills` + `--remux` + 逐像素阅读窗守卫 |
| `scripts/cinema_foley.py` | 一键抽取 `__cineEvents()` 与 120Hz 变焦速度，生成单房立体声拟音与精密脉冲混音 |
| `scripts/cine_audit.py` | 渲染前 `probe` 连续性/曲线/构图诊断 + 渲染后 9 维防 PPT 验收与抽帧总览表 |
| `scripts/init_cineflow.py` | 新项目初始化 + 3:2 主图四级马赛克数据生成 |
| `scripts/analyze_reference.py` / `analyze_music_grid.py` | 参考片节奏解码 & 音乐 BPM/静默谷检测辅助 |
| `scripts/test_cineflow.js` | `node scripts/test_cineflow.js` 核心数学与物理单元测试 |
