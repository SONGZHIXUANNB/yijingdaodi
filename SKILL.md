---
name: 一镜到底
description: "原创商用级单文件 HTML + Blender 5.x 3D 光学一镜到底（CineFlow v2.1）动效短片引擎：支持“纯一段文字稿零素材生成概念短片”与“可选穿插用户图片/视频素材”，支持 16:9 横屏与 9:16 竖屏双画幅；内置硬件自适应 Blender 3D 光学烘焙管线（6套PBR预设 + --lookdev 3帧定妆照防返工 + RTX OptiX/CUDA/EEVEE自动切换 + 哈希缓存）、C¹速度连续样条摄影机、180°梯形旋转快门线性光运动模糊、闭式二阶阻尼弹簧、电影氛围声场与旁白闪避、Studio可视化工作台（画廊看图+网页改字调节奏）及9维防PPT验收。完全独立自包含、零Remotion依赖、100%商用安全。当用户提到“一镜到底”、用纯文字稿做概念短片、旗舰产品发布片、品牌概念片、UI Reel，或彻底解决动效视频像PPT/卡顿/不丝滑时使用。"
---

# 一镜到底 · CineFlow v2.1 × Blender 3D（原创商用光学连续镜头引擎）

> **完全独立自包含**：本技能 100% 原创代码 + 本机开源 Blender 5.x + SIL OFL 1.1 开源字体，**不依赖、不引用、不导入** Remotion、`my-motion-library`、`视频工作流` 或任何第三方付费插件。

## 核心能力与四大防返工闸门

1. **纯文字零素材造物 × 可选图片/视频无缝穿插**：
   - 内置 **6 套商业级 Blender 5.x PBR 光学 3D 预设**：`prism_refract`（光学玻璃棱镜）、`monolith_stage`（工业器物展台，支持 `--asset` 嵌图）、`portal_corridor`（建筑光门 Z 轴深潜，支持 `--asset`）、`kinetic_sculpture`（12 件阻尼雕塑）、`hero_3d_type`（真 3D 雕塑大字/数字 `--text`）、`silk_ribbon`（多层空间流体丝绸光带），亦支持自定义 `bpy` 场景；
   - 支持 **`16:9`（1920×1080）与 `9:16`（1080×1920）双画幅**全链路贯通；
   - 若用户穿插 **MP4/MOV 视频或录屏**，经 `scripts/asset_prep.py` 帧锁解帧为 `window.CF_ASSETS`，0 掉帧同步享受 180° 快门模糊；
   - **硬件全自适应 + 哈希缓存**：自动识别 RTX `OPTIX / CUDA`、AMD `HIP` 或核显 `EEVEE`；改文案、换配色、调节奏时 3D 层 `0.0s` 命中缓存。
2. **C¹ 速度连续样条摄影机 + 180° 梯形旋转快门线性光积分**：
   - `CF.cameraSplineAt` 跨镜节点保持动量贯通不停顿，仅在阅读窗精确刹停；配合 `CF.velocityDefocus` 速度失焦、`CF.spring` 闭式阻尼与 `cineflow_render.py` 180° 线性光旋转快门，丝滑零卡顿。
3. **通用电影声场（拟音 + 氛围铺底 + BGM + 可选人声旁白闪避）**：
   - `cinema_foley.py` 内置通用概念片音效词典（`whoosh / whip / sub_drop / impact / crystal / tick / mechanical_lock / portal_dive / end_chord`）+ `--mood dark|ceramic|minimal|none` 电影低频氛围铺底 + `--voiceover` 人声自动闪避。
4. **CineFlow v2.1 Studio 可视化工作台**：
   - 横竖屏自动适配 60fps 预览、内置 **「🖼️ 验收画廊」** 大图查看定妆照/抽检图/9 维报告、内置 **「📝 文案与节奏微调」**（`project_config.json` 实时改字调停顿，0 秒重烘 Blender）。

> 深度规范必读：[references/text-to-concept-and-blender.md](./references/text-to-concept-and-blender.md) · [references/carry-and-rhythm.md](./references/carry-and-rhythm.md) · [references/cineflow-architecture.md](./references/cineflow-architecture.md)

---

## 严格 4 关防返工标准工作流（前关未确认，严禁跳步重算！）

### 🟢 Gate 1 · 文字稿转译、画幅与概念方案（0 算力停机确认）
收到用户文字稿（无论是否附带素材）后，先确认画幅（默认 `16:9`，竖屏短视频选 `9:16`），输出 **3 个底层视觉逻辑完全不同的概念方案**（绝不做“同一套卡片换三套文案”），每套写明：
- **文案瘦身清单**：把原文浓缩为 **4–6 个极简银幕锚点金句**（严禁整段文字墙上屏）；
- **核心 Blender 3D 光学主角**（从 6 套预设选 2–3 个，或说明自定义 `bpy` 场景）+ 用户可选图片/视频的穿插位；
- **每个段落边界的真实视觉承接物（Carry）与变速节奏骨架**（`CV ≥ 0.25`、`max/min ≥ 4×`、3–4 段死静阅读窗）；
- **选用 `themes/palettes.json` 配色预设名**。
> **硬卡点**：获用户确认方案与金句后，才开始初始化工程与出 3D 定妆照。

### 🟡 Gate 2 · 工程初始化 + Blender `--lookdev` 3 帧定妆照（~15 秒停机确认）
```powershell
# 1. 初始化工程（支持 --aspect 16:9 或 9:16；自动创建 project_config.json 与 blender/bake_plan.json）
python scripts/init_cineflow.py <project_dir> --palette obsidian-optics --aspect 16:9 --concept

# 2. [若用户提供穿插视频] 用 asset_prep.py 提取帧锁序列
python scripts/asset_prep.py <project_dir> --id user_clip --src path/to/video.mp4 --start 0 --dur 3.5

# 3. 严禁直接烘整段动画！先用 --lookdev 秒出起/中/尾 3 帧定妆照拼图供用户过目材质、透光与构图
python scripts/blender_bake.py <project_dir> --plan blender/bake_plan.json --lookdev
```
> **硬卡点**：先将 `blender/lookdev.png` 展示给用户（或自查确认无发暗/裁切/穿帮），获确认后再批量烘焙草样序列！

### 🔵 Gate 3 · Blender 草样烘焙 + 单文件 `comp.html` + 720p 预览 & Studio 确认
```powershell
# 1. 烘焙 Blender 草样序列（draft 档，带 SHA256 内容哈希缓存）
python scripts/blender_bake.py <project_dir> --plan blender/bake_plan.json --quality draft

# 2. 编写 comp.html（读取 project_config.js / theme.js / cineflow.js / blender/blender_assets.js / assets/user_assets.js）
#    生成 WOFF2 字体配色 + 自动关键帧抽检 + 探针质检
python scripts/design_system.py apply obsidian-optics <project_dir>/comp.html --cjk C:\Windows\Fonts\NotoSansSC-VF.ttf
python scripts/cineflow_render.py <project_dir>/comp.html --stills auto --cols 4 --out <project_dir>/stills.png
python scripts/cine_audit.py probe <project_dir>/comp.html

# 3. 生成电影拟音与氛围混音（可选 --bgm 与 --voiceover）+ 极速 720p 预览（横竖屏自适应）
python scripts/cinema_foley.py <project_dir>/comp.html --mood dark --out <project_dir>/mix.wav
python scripts/cineflow_render.py <project_dir>/comp.html --preview --out <project_dir>/preview_720p30.mp4 --sfx <project_dir>/mix.wav

# 4. 启动 CineFlow v2.1 Studio 可视化工作台（实时 60fps 预览 + 画廊看图 + 网页改文案调节奏 + 换色换BGM）
python scripts/cineflow_studio.py <project_dir>
```
> **硬卡点**：用户看过 720p 预览（或在 Studio 里微调文案/停顿/配色满意）并明确指示出终版后，才进 Gate 4！改文案/停顿/换 BGM 时 3D 层 `0.0s` 复用缓存。

### 🟣 Gate 4 · Blender 升高清 + 180° 旋转快门终版渲染 + 9 维机审交付
```powershell
# 1. 升级 Blender 3D 序列至 1080p Studio（有 RTX 独显自动走 Cycles OptiX 光追 + 180° 物理运动模糊；4K 用 --quality master）
python scripts/blender_bake.py <project_dir> --plan blender/bake_plan.json --quality studio

# 2. 渲染 180° 梯形旋转快门线性光终版（4K60 终审可加 --final）
python scripts/cineflow_render.py <project_dir>/comp.html --out <project_dir>/master_1080p30.mp4 --sfx <project_dir>/mix.wav

# 3. 9 维防 PPT 与光学质量验收（必须全 PASS 才可交付）
python scripts/cine_audit.py verify <project_dir>/master_1080p30.mp4 --comp <project_dir>/comp.html --out <project_dir>/audit
```
必须全部通过 9 项指标：`cadence`（CV ≥ 0.25）、`rest`（静止 ≥ 25% & 最长静段 ≥ 1.0s）、`burst`、`energy_shape`（≥ 0.35）、`audio`（峰值 ≤ -3 dBFS、0 削波、静默 ≥ 15%）、`continuity`（≥ 0.70）、`shutter_blur`（180° 旋转快门）、`framing`（0 裁切）、`read_gate`（阅读窗 100% 逐像素零漂移）。

---

## 核心铁律（违背即返工）
1. **单视觉焦点与大留白**：画面至少 60%–70% 为克制底色留白，任意时刻只允许 1 个视觉主角，严禁多列展板堆砌与文字墙。
2. **禁止滑轨看展板 & 逐段顿挫**：必须用 `CF.cameraSplineAt` 保持跨镜连续动量，每个段落边界必须有真实可见的形态/尺度/3D 器物承接。
3. **禁止无快门硬跳帧**：终版高速镜头必须经 `cineflow_render.py` 180° 线性光旋转快门积分，严禁拿 0° 硬抽帧当终版。
4. **真 3D 交给 Blender，禁止网页硬画塑料 3D 与默认微软雅黑**：所有三维实体/玻璃/3D 雕塑字走 `blender_bake.py`；所有字体必须经 `design_system.py` WOFF2 子集内联。
5. **静止窗必须绝对死静**：阅读停留期禁止微推镜、禁止手持漂移、禁止光标闪烁，像素 100% 锁定。
6. **死守 4 关审批**：文案概念 → 3 帧 `--lookdev` 定妆照 → 草样 720p 预览 → 高清终版，绝不跳步盲渲。

## 工具与文件索引
| 路径 | 职责 |
|---|---|
| `engine/cineflow.js` | v2.1 引擎：C¹ 速度连续样条摄影机（`cameraSplineAt`）、速度失焦、Blender/视频帧锁桥（`blenderSeq`）、变速节奏骨架（`rhythmGrid`）、闭式二阶弹簧 |
| `scripts/blender_bake.py` | Blender 5.x 离线 3D 光学烘焙、`--lookdev` 3 帧定妆照、横竖屏双模与 SHA256 哈希缓存管理器 |
| `scripts/blender_presets.py` | 6 套商业级 PBR 光学 3D 预设（`prism_refract` / `monolith_stage` / `portal_corridor` / `kinetic_sculpture` / `hero_3d_type` / `silk_ribbon`）+ 自定义 `bpy` 扩展 |
| `scripts/asset_prep.py` | 用户穿插 MP4/MOV 视频帧锁解帧器（生成 `assets/user_assets.js` → `window.CF_ASSETS`，0 掉帧同步） |
| `scripts/cineflow_studio.py` | **v2.1 本地可视化工作台 GUI**：横竖屏自适应 60fps 预览、定妆照/抽检/验收画廊弹窗、网页改文案调节奏、一键烘 Blender/换色/换 BGM |
| `scripts/cineflow_render.py` | 横竖屏自适应 `--preview` + `--stills auto` + 180° 梯形旋转快门线性光并行渲染器 + `--remux` + 阅读窗守卫 |
| `scripts/cinema_foley.py` | 通用概念片拟音词典 + `--mood` 电影低频氛围铺底 + `--bgm` 混音 + `--voiceover` 人声自动闪避 |
| `scripts/cine_audit.py` | 渲染前 `probe` 连续性/曲线/构图诊断 + 渲染后 9 维防 PPT 验收 |
| `scripts/design_system.py` | WCAG 配色检查 + OFL & CJK 字体自动子集化内联生成 `theme.js` |
| `scripts/init_cineflow.py` | 新项目初始化（`--aspect 16:9|9:16`、`--concept`、`project_config.json`） |
| `scripts/test_cineflow.js` | `node scripts/test_cineflow.js` 核心引擎单元测试 |

---

## 可选生态协同（专家底座 Skill × Blender MCP × 风格参考库）

本引擎保持 **100% 独立自包含**；当运行环境已配置下列专家底座时，按“**本 Skill 为总导演、外部底座为专业工种**”原则协同，大幅拓宽自定义 3D 与美学上限：

1. **突破 6 套固定预设（Blender 专家底座 + `blender` MCP）**：
   - 编写定制 `bpy` 场景时，可协同 `blender-lighting` / `blender-materials` / `blender-lookdev` / `blender-rendering` / `blender-camera-cinematography` / `blender-geometry-nodes` / `blender-cloth-sim` 保证 Cycles/EEVEE 光学材质与几何节点零翻车；
   - 若用户已打开 Blender 且启用 `blender` MCP（`mcp-for-blender`），在 **Gate 2 `--lookdev`** 阶段可通过 MCP 实时微调机位、焦段、灯光与材质并即时观察视口，定妆后再落盘至 `blender/bake_plan.json` 离线批量烘焙。
2. **网页层 Shader 后期与排版动效精修**：
   - 需在 `comp.html` 叠加实时 WebGL2 粒子、色散或光晕后期时，协同 `threejs-fundamentals` / `threejs-shaders` / `threejs-postprocessing` / `threejs-materials` / `threejs-lighting`；
   - 用 `impeccable` + `choreograph` / `improve-animations` 审计版式留白与缓动衔接，用 `ffmpeg-skill` 处理非标穿插素材预处理。
3. **多元美术风格与乐器采样参考（不接管管线）**：
   - 本机独立参考库（如桌面 `lemo-opuscar` 的 99 套 `STYLE.md` 美术配方与开源乐器采样配乐思路）仅作为 Gate 1 概念提案与后期 Shader/配乐的风格弹药库按需查阅，严禁替代本引擎的 4 关审批、180° 旋转快门渲染与 9 维验收。
