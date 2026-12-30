---
name: 一镜到底
description: "原创商用级全路线无限画布一镜到底（CineFlow v5.6）动效与实拍宣传片引擎：覆盖 6 条制作路线——默认首选路线 A1「统一世界导演相机 + 2.5D 针孔多层视差 + 纯数学 3D 空间原语（Globe3D / 3D 装甲盾 / 雕塑撕裂壁垒 / 3D 圆柱卷页 / 品牌图形传送门 / 文字变轨圆环 / Z 轴隧道飞穿 / 近景遮挡擦除 / 180°-360° 滚转穿门）+ 词画互动 + 极简工业矢量同源演变（cineflow-director.js + cineflow-vectors.js，零塑料感、单景别死停 ≤ 1.8s 每幕微三拍、1:1 兼容未来独显 Blender 3D 升级）」、路线 A2「高密度文字无限画布动态排版 cineflow-layouts.js」、路线 A3「科技产品发布 & 3D UI 动能短片（无糊纯数学 3D 网页/手机舞台 + 1px 流动极光描边 + 虹彩软羽化流式出字 + 速度耦合 RGB 色散 + 5 套语义字效 + 3D 弧面文字墙与图标公转 + aurora-launch 独立双极皮肤）」、路线 B「可选 RTX 独显 Blender 5.x 真光追 3D 光学烘焙」、路线 C「实拍伪一镜到底流式无痕缝合 footage_stitch.py」、路线 D「实拍 × 动态排版混合 + 2D 锚点跟踪」。内置多维频谱 BGM 乐句分析与视觉预判瞬态卡点（beatAnticipate）、30fps 丝滑预览、180° 旋转快门渲染、纯净/克制拟音混音、7 维验收（含 12/45/43 黄金呼吸配比与瞬态预判审计）与严格客观自检铁律。完全独立自包含、零 Remotion 依赖、100% 商用安全。当用户提到“一镜到底”、无限画布展开、根据 BGM/纯文案制作概念短片、软件/AI/产品发布会动画、解决动效像 PPT/全是文字/质感塑料/长时间不动/卡帧/镜头跟随/文字互动，或实拍无缝衔接宣传片时使用。"
---

# 一镜到底 · CineFlow v5.6（统一世界导演相机 × 纯数学 3D 空间原语 × 科技发布 UI 舞台一镜到底引擎）

> **完全独立自包含**：本技能 100% 原创代码 + SIL OFL 1.1 开源字体 + 本地系统 CJK 字体，**不依赖、不引用** Remotion、`my-motion-library`、`视频工作流` 或任何第三方付费插件。

## 6 条制作路线智能路由（v5.6）

| 路线 | 适用场景 | 默认状态 | 核心工具链 |
| :--- | :--- | :--- | :--- |
| **路线 A1｜统一导演相机 × 2.5D 视差词画互动 × 极简工业矢量演变** | **通用纯文本/品牌概念片/企业实力片/工业宏观大片**（严守三色瑞士印刷克制美学，根治“全是字像 PPT”、“廉价塑料 3D”与“局部缩放错位”） | **默认首选主赛道** | `cineflow-director.js`（`CFDirector` 针孔相机 + `Globe3D` / `drawShield3D` / `drawBarrierTear` / `drawPageCurl` / `drawMotifPortal` / `drawTextToRing` + 世界互动文字）+ `cineflow-vectors.js` + `cineflow.js` |
| **路线 A2｜高密度文字无限画布排版** | 300–800 字超长企业大事记/图文全量展陈 | 信息极密集时选用 | `cineflow.js`（`cameraArcAt / fitBounds / worldTour`）+ `cineflow-layouts.js`（6 套排版 + `canvasSpine` + 视口裁剪） |
| **路线 A3｜科技产品发布 & 3D UI 动能短片** | **软件 / AI / SaaS / App / 消费电子发布会片**（与路线 A1 工业三色美学严格隔离，按需启用 `aurora-launch` 独立双极皮肤） | 做产品/软件/AI发布片时选用 | `CFDirector.Stage3D`（无糊 3D 网页/手机舞台 `drawUIFrame3D` + 三段运镜 `obliqueUITour` + `phoneTabletopHandoff` + `drawAuroraBorder` + `drawCylinderTextWall` + `drawOrbitalIcons`）+ `CFDirector.Text`（`drawStreamReveal / drawChromaticText / drawKineticPhrase`）+ `CF.beatAnticipate` |
| **路线 B｜可选 Blender 5.x 3D 光学烘焙** | 真实物理光追玻璃棱镜、拉丝金属大字、工业门廊（**需 RTX 独显跑 Cycles OptiX；无独显严禁硬凑塑料低模 WebGL 3D**） | 有独显按需启用（`--with-3d`） | `scripts/blender_bake.py` + `scripts/blender_presets.py` |
| **路线 C｜实拍真/伪一镜到底无痕缝合** | 工厂/园区巡礼、多段实拍无缝穿行、FPV/稳定器拼成一镜 | 有多段实拍时启用 | `scripts/footage_stitch.py`（流式防爆内存 + 4 种无痕转场 + 曲线变速 + `--optical-flow`） |
| **路线 D｜实拍素材 × 动态排版混合** | 综合企业宣传片、新品上市片（连续空间嵌入实拍，支持文字钉在运动物体上） | 有图文+实拍时启用 | `scripts/asset_prep.py` + `scripts/track_anchors.py` + `CFLayouts.mediaStage` |

## 核心架构特性（v5.6 全量升级）

1. **统一世界导演相机 × 纯数学 3D 空间原语 × 刚柔并济跨极性传送门（`engine/cineflow-director.js`）**
   - **彻底禁绝“局部缩放/平移拼接”**：全片所有粒子变形、矢量图形、互动文字必须全部活在**同一台针孔世界相机（`CFDirector.makeCameraState`）**下，通过 `cam.applyPlane(ctx, W, H, planeZ)` 统一投影（`scale = focalLen / (camZ - planeZ)`），从根源消灭局部缩放错位重影。
   - **11 种通用空间运镜与刚柔传送门原语**：`followToPullBack`、180°/360° 滚转穿切、Z 轴隧道飞穿（`drawTunnelFrames`）、透明光学长廊（`drawOpticalCorridor`）、3D 折页翻面（`drawPlaneFlip`）、近景实体遮挡擦除（`drawOcclusionWipe`）、硬核金属壁垒撕裂（`drawBarrierTear`），以及 **v5.6 新增优雅型传送门**：**3D 圆柱卷曲翻页（`drawPageCurl`）**、**品牌图形墨化钻穿 / 线框内缩（`drawMotifPortal`）**、**文字弯成发光圆环角动量甩字穿镜（`drawTextToRing`）**；配合 `cam.to3D()`（1:1 兼容未来 RTX 独显 Blender 5.x 路线 B 升级）与 `cam.toCineCam()`。
   - **零塑料感纯数学 3D 组件（无独显 CPU 30fps 丝滑直出）**：`Math3D`、`Globe3D`（3D 全息地球仪 + 大圆辐射弧）、`Effects.drawShield3D`（三层 Z 深 3D 装甲盾 + 蜂窝连锁冲击波）、`Effects.drawBarrierTear`；以及 **v5.6 新增 `CFDirector.Stage3D` 产品发布舞台**：`drawUIFrame3D`（纯矢量透视无糊 Web/手机舞台）、`obliqueUITour`（斜角微距→阅读斜漂→英雄摆正）、`phoneTabletopHandoff`（68° 躺平+地平线升字）、`drawAuroraBorder`（1px 流动极光细描边/卡片聚光灯）、`drawCylinderTextWall`（3D 弧面循环文字墙）、`drawOrbitalIcons`（3D 椭圆轨道图标公转+前景柔焦散景）。
2. **世界空间词画互动 + 发布会级语义字效与光学微材质（`CFDirector.Text`）**
   - **工业/建筑词画互动（6 套）**：`drawBeamWipeText`、`drawApertureText`、`drawNodeCallout`、`drawPartingHeadline`、`drawEditorialBlock`、`drawRackFocusSprite`；
   - **v5.6 语义字效与光学微材质（3 组 7 招，配色完全解耦）**：`drawChromaticText`（速度耦合 RGB 色散残影，静止 100% 锐利、高速才拖彩影）、`drawStreamReveal`（虹彩/品牌色软羽化流式显现，替代硬切打字机）、`drawKineticPhrase`（5 套一键语义表演：`wave` 波浪、`selectBox` 反选高亮、`puzzleSwap` 字母拆散磁吸拼图、`elasticStretch` 弹性字符增殖甩镜、`codeCompile` 语法编译）。
3. **视觉预判卡点 × 12/45/43 黄金呼吸律 × 音乐巅峰能量金字塔（`cineflow.js` + `cineflow-vectors.js` + `cine_audit.py`）**
   - `CF.beatAnticipate` 对齐真实音乐瞬态（`hits` / `heavy_hits_sec`）并自动提前 **2–4 帧（`-60ms ~ -120ms`）**视觉起跳，让运动峰值与听觉重拍达成神经级同步；
   - `cine_audit.py` 升级内置 **12/45/43 黄金呼吸配比**（爆发/缓滑/稳态占比，防 PPT 冻死也防全程晕车）与视觉预判瞬态同步率校验；
   - 严格审美隔离：路线 A1 坚持哑光炭黑 `#0A0B0D` + 暖陶纸白 `#F3F1EC` + 唯一高纯度品牌色（严禁监控 HUD 与字幕黑框）；仅在路线 A3 科技产品发布片中按需启用 `aurora-launch` 极光双极皮肤。

> 深度规范按需阅读：
> - **路线 A1 必读（工业/宏观概念片）**：[references/vector-morph-and-climax.md](./references/vector-morph-and-climax.md)
> - **路线 A3 必读（科技发布/3D UI 动能片）**：[references/ui-reel-grammar.md](./references/ui-reel-grammar.md)
> - 路线 A2 与承接语法：[references/kinetic-typography-and-world.md](./references/kinetic-typography-and-world.md) · [references/carry-and-rhythm.md](./references/carry-and-rhythm.md)
> - 路线 C/D 实拍必读：[references/live-action-stitching.md](./references/live-action-stitching.md)
> - 音频与光学架构：[references/sound-and-pacing.md](./references/sound-and-pacing.md) · [references/cineflow-architecture.md](./references/cineflow-architecture.md)
> - 可选 GPU 3D 模块：[references/text-to-concept-and-blender.md](./references/text-to-concept-and-blender.md)

---

## 严格 4 关防返工标准工作流（前关未确认，严禁跳步盲渲！）

### 🟢 Gate 1 · 路线选择 + BGM 巅峰能量拆解 + 分镜与全量事实核对（0 渲染停机确认）
1. **分析 BGM（定位真实鼓点与最响 4 小节高潮）**：
   ```powershell
   python scripts/analyze_music_grid.py <bgm_path> --out <project_dir>/music-grid.json --js <project_dir>/music_grid.js
   # [可选] 对标参考片量化拆解：
   python scripts/cine_audit.py ref <reference.mp4> --out <project_dir>/ref_analysis
   ```
2. **输出《分镜与 BGM 巅峰能量曲线表》+ 原文事实覆盖核对**（覆盖率 `≥ 90%`）：明确全片唯一视觉种子、每 2.5–3.5 秒形态演化、3 阶高潮落点（确保最强一幕落在实测 BGM 最高潮）以及**是否要配音 / 是否加无框同步字幕**。
> **硬卡点**：获用户确认后，再进入 Gate 2。

### 🟡 Gate 2 · 工程初始化 + 9～12 格低分定妆照 + 严格客观自检（~15 秒停机确认）
```powershell
# 1. 初始化工程（自动复制 cineflow.js + cineflow-vectors.js + cineflow-layouts.js）
python scripts/init_cineflow.py <project_dir> --palette obsidian-optics --aspect 16:9

# 2. [路线 D/C 按需] 实拍帧锁 / 2D 锚点跟踪 / 无痕缝合
python scripts/asset_prep.py <project_dir> --id user_clip --src path/to/video.mp4 --start 0 --dur 4.0 --format jpg
python scripts/track_anchors.py <project_dir> --id target_pin --src path/to/video.mp4 --x 0.5 --y 0.45 --normalized

# 3. 配色与字体子集化，极速导出低分 9-12 格静态定妆照（Style Frames）
python scripts/design_system.py apply obsidian-optics <project_dir>/comp.html --cjk C:\Windows\Fonts\NotoSansSC-VF.ttf --extra-text <project_dir>/字幕.srt
python scripts/cineflow_render.py <project_dir>/comp.html --stills <comma_times> --cols 4 --width 960 --height 540 --out <project_dir>/style_frames.png
```
> **硬卡点**：亲自用 `read_file` 高清核看 `style_frames.png`；**若 `read_file` 返回 `omitted: unavailable`，必须改调仓库内置看图脚本** `python scripts/vision_inspect.py "<style_frames.png>" --prompt "逐格检查图文重叠、对比度、塑料感元素、构图完整度与视觉瑕疵"`（需配置环境变量 `GEMINI_API_KEY`，严禁盲猜画面），重点客观查杀**图文重叠、对比度偏弱、塑料感元素、长段静滞与高潮力度**，如实告知优缺点并修掉硬伤后展示给用户确认。

### 🔵 Gate 3 · 全片 BGM 混音 + `30fps` 丝滑低分带声预览 + 导演级客观自检
```powershell
# 1. 混音（不要配音时不传 --voiceover；纯净原曲用 pure，极轻转场托底用 accent --sfx-gain 0.16）
#    注意接口契约：__cineMeta.read 为 [[t0, t1], ...]；__cineEvents() 事件键名为 kind / v / pan
python scripts/cinema_foley.py <project_dir>/comp.html --bgm <bgm_path> --bgm-offset 0 --bgm-mode accent --sfx-gain 0.16 --fade-in 0.25 --fade-out 1.8 --out <project_dir>/mix.wav

# 2. 极速 540p30 / 720p30 多进程带声预览（严禁 24fps 硬甩卡帧！）
python scripts/cineflow_render.py <project_dir>/comp.html --width 960 --height 540 --scale 1 --fps 30 --shutter 0 --workers 4 --crf 22 --out <project_dir>/preview_540p30.mp4 --sfx <project_dir>/mix.wav

# 3. [可选] 启动本地 Studio 工作台实时拖轴微调
python scripts/cineflow_studio.py <project_dir>
```
> **强制客观导演自检（交付 Gate 3 前必做）**：用 `read_file` 亲自审看预览片；**若 `read_file` 屏蔽本地像素（`omitted: unavailable`），必须改调仓库内置看图脚本** `python scripts/vision_inspect.py "<preview.mp4>" --video-frames 12 --prompt "逐格检查主体一致性、节奏停滞、转场衔接、黑边/虚焦与视觉瑕疵"` 进行真实像素核验，**严禁阿谀奉承、盲猜或盲目夸赞**，客观列出流畅度、节奏停滞点、高潮冲击力与剩余微瑕，再交由用户评审。**防上下文撑爆约束**：对 60s+ 长片的二轮及后续定点修瑕验收，优先抽取改动时间点的关键帧拼图（`--stills` / `ffmpeg` 拼图）+ 仅裁局部改动区间的超短带声片段核验，禁止高 FPS 反复全量读入整条长片。

### 🟣 Gate 4 · 180° 线性光旋转快门高清终版 + 7 维硬底线与连续性验收
```powershell
# 1. 渲染 1080p30 终版（高速 180° 旋转快门 + 低速单帧直出提速；4K60 加 --final）
python scripts/cineflow_render.py <project_dir>/comp.html --out <project_dir>/master_1080p30.mp4 --sfx <project_dir>/mix.wav

# 2. 7 维硬底线与连续性验收
python scripts/cine_audit.py verify <project_dir>/master_1080p30.mp4 --comp <project_dir>/comp.html --music-grid <project_dir>/music-grid.json --out <project_dir>/audit
```

---

## 核心铁律（v5.6）
1. **客观自检铁律（最高准则）**：审看定妆照与预览片时**严禁阿谀奉承、严禁盲目自夸**；必须先客观挑出真实存在的图文打架、静止偏长、对比度弱、粗糙感或卡帧问题，修完或坦诚告知后再推进。
2. **去 PPT × 去塑料感 × 赛道审美隔离**：纯文本/工业企业片默认走路线 A1（严守三色瑞士印刷体系 + 严禁监控 HUD 与字幕黑框）；软件/AI/产品发布会片走路线 A3（按需启用 `aurora-launch` 双极皮肤与 `Stage3D` 纯矢量 3D 舞台，绝不污染 A1 工业风）；无 RTX 独显时绝不硬凑低模 WebGL 3D，待换独显后经 `cam.to3D()` 升级路线 B。
3. **12/45/43 黄金呼吸律 + 单景别死停 ≤ 1.8s + 视觉预判卡点**：任何 ≥ 3s 段落（含尾段聚焦/收束）拆成微三拍；爆发帧约 10%–18%、缓滑 35%–55%、稳态阅读 30%–50%；关键跨幕大转场使用 `CF.beatAnticipate` 比真实瞬态提前 2–4 帧起跳；进入独立主角场时显式隐藏主线 Hero Seed 光子。
4. **巅峰能量留给 BGM 最高潮**：按实测响度曲线建立三阶高潮，全片最具视觉冲击力的居中纪念碑画面必须精准落在 BGM 最强 4 小节高潮点。
5. **丝滑 30fps + 预烘焙微颗粒**：禁用逐帧 SVG `feTurbulence` 滤镜；一律 `30fps` 起步防卡帧；终版开启 180° 线性光旋转快门。
6. **图文零重叠 & 四边零裁切 & 音乐干净**：地图/网格主动避让标题留白区；微距跟拍遇宽幅世界标题须采用阻尼跟随（`lerp(center, actor, 0.2~0.3)`）并按 `W/(2*zoom)` / `H/(2*zoom)` 校核四边留白与喷嘴竖线避让；默认纯净原曲或极克制非音调拟音（`sfx_gain ≤ 0.20`），禁用廉价正弦波叮咚音。
7. **转场零空窗 & 粒子 1:1 接力 & 去镜像手势**：极性撕裂破幕后下一幕首主角与入场相机紧贴 `tearT` 同步升起（杜绝破幕后空白空窗）；近景遮挡擦除（`drawOcclusionWipe`）须与相机甩镜中点锁相并提前淡入下站元素；跨锚点粒子群变形须同步迁移锚点并 1:1 去重（防双曝光叠化与亮度骤降）；从内撕裂手势采用左右独立指型/腕倾、上下错位抓握与逐指错峰探出，拒绝机械镜像。

---

## 工具与文件索引
| 路径 | 职责 |
|---|---|
| `engine/cineflow-director.js` | **v5.6 · 统一世界导演相机 & 纯数学 3D 空间原语 & 词画互动 & 3D 产品发布舞台（`window.CFDirector`）**：针孔多平面投影 `makeCameraState/applyPlane/to3D/toCineCam`、`Math3D`、`Globe3D`、`Effects`（`drawShield3D / drawBarrierTear / drawTunnelFrames / drawOpticalCorridor / drawPlaneFlip / drawOcclusionWipe / drawPageCurl / drawMotifPortal / drawTextToRing`）、`Text`（6 套世界互动字 + `drawChromaticText / drawStreamReveal / drawKineticPhrase`）、`Stage3D`（`drawAuroraBorder / obliqueUITour / phoneTabletopHandoff / drawUIFrame3D / drawCylinderTextWall / drawOrbitalIcons`） |
| `engine/cineflow-vectors.js` | **瑞士工业矢量同源演变引擎**（`window.CFVectors`）：`bakeFilmGrain`、`createParticleMorpher`、星群/光学晶格/守护穹顶/极简点阵世界地图/六边形盾生成器、`drawEclipseMonument` 巅峰日全食、`drawPolarityWipe`、`parseSRT/subtitleAt`、`extractPeakClimax` |
| `engine/cineflow.js` | **v5.6 核心动效数学引擎**：弧线压弯相机 `cameraArcAt`、`fitBounds/worldTour`、视口裁剪、2D 锚点插值、BGM 响应与 **视觉预判瞬态卡点 `beatAnticipate`** |
| `engine/cineflow-layouts.js` | 高密度编辑部排版舞台套件（`window.CFLayouts`）：6 套排版构图 + `mediaStage` + `canvasSpine` + 三级无限网格 |
| `scripts/analyze_music_grid.py` | 多维频谱 BGM 乐句分段、响度曲线与瞬态重击分析器 |
| `scripts/footage_stitch.py` | 流式实拍一镜到底缝合器（4 种无痕转场 + 曲线变速 + 光流慢动作） |
| `scripts/track_anchors.py` | 实拍 2D 特征点锚点跟踪器（OpenCV LK 光流） |
| `scripts/asset_prep.py` | 实拍视频帧锁预处理器 |
| `scripts/cinema_foley.py` | BGM 优先混音器（`--bgm-mode pure|accent`、原曲保护、旁白自动闪避） |
| `scripts/cineflow_render.py` | 180° 线性光旋转快门渲染器（低速 `< 2.5px` 单帧直出 3× 提速 + `--stills` / `--preview` / `--final` / `--remux`） |
| `scripts/cine_audit.py` | **v5.6 7 维硬底线与连续性验收**（含 12/45/43 黄金呼吸配比与视觉预判瞬态对齐率）+ `probe` 诊断 + `ref` 参考片拆解 |
| `scripts/vision_inspect.py` | 本地图片与 MP4 抽帧自动视觉质检脚本（基于 `google-genai` Interactions API，需配置 `GEMINI_API_KEY`，解决本地图不可见时的真实像素自检） |
| `scripts/design_system.py` | WCAG 配色检查 + OFL & 本地 CJK 字体自动 WOFF2 子集内联生成 `theme.js`（支持独立可选的 `aurora-launch` 皮肤） |
| `scripts/cineflow_studio.py` | 本地 60fps 可视化工作台 GUI |
| `scripts/init_cineflow.py` | **v5.6 工程初始化脚手架**（自动复制 4 个 engine 文件） |
| `scripts/blender_bake.py` / `scripts/blender_presets.py` | **[可选 RTX 独显扩展]** Blender 5.x 3D 光学烘焙管线（6 套预设） |
| `scripts/test_cineflow.js` | Node.js 全量引擎、矢量演变、3D 舞台与布局单元测试 |
