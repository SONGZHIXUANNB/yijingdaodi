# 纯文字稿 → 概念短片 × Blender 3D 光学一镜到底管线指南（v2.1）

本指南解决最核心的商业需求：**用户只提供一段纯文字稿（可完全不给素材，也可按需穿插任意图片/截图/产品素材），全自动产出一条视觉隐喻高级、镜头衔接丝滑零卡顿、节奏张弛有度的一镜到底概念短片。**

---

## 一、纯文字稿视觉转译法则（严禁“动态文字墙 PPT”）

收到一段原始文字稿时，**绝不允许把整段原文逐句堆上屏幕**，必须先完成三步转译并落盘 `CONCEPT_SCRIPT.md`：

1. **文案瘦身（提炼 4–6 个银幕锚点金句）**：
   - 将 80–300 字的原始文字稿，提炼为 **4–6 拍概念主句**（每拍主标题 `2–8` 字，辅助短语 `≤ 14` 字）；
   - 情绪弧线锁定为五段结构：`Hook 破题悬念` → `冲突/演化推进` → `抽空静默留白` → `高潮空间穿越揭示` → `品牌/思想落版收束`。
2. **无素材也能立住视觉主角（Blender 3D 物理隐喻库）**：
   - 当用户**不提供素材**时，从内置 4 套 Blender 5.3.1 光学 3D 预设中挑选 2–3 个（或编写自定义 `bpy` 场景）作为贯穿全片的真实 PBR 视觉主角：
     | 预设 ID | 视觉隐喻与最佳语境 | 可否嵌用户素材 |
     | :--- | :--- | :--- |
     | `prism_refract` | **光学玻璃棱镜 + 发光内核 + 钛金双环**：适合 AI/认知/洞察/破局/品牌哲学类纯文字概念片 | 纯 3D 自给 |
     | `monolith_stage` | **精密倒角工业器物展台**：大角度 3D 旋转并精确落定 0° 正视，完美交接给 HTML 2D 层 | 支持 `--asset` 物理玻璃覆膜嵌图 |
     | `portal_corridor` | **多层悬浮建筑光学门廊 Z 轴深潜**：极强 10×–100× 空间穿越一镜到底质感 | 支持 `--asset` 走廊终点揭示主图 |
     | `kinetic_sculpture` | **12 块陶瓷/金属/玻璃零件错峰阻尼聚拢**：视觉收束、秩序成型、片尾落版 | 纯 3D 自给 |
     | `hero_3d_type` | **真 3D 金属/玻璃雕塑大字或数字（`--text`）**：把文字稿最核心 1 词/数字做成真实 3D 倒角光影雕塑飞越 | 纯 3D 自给 |
     | `silk_ribbon` | **多层空间流体丝绸光带**：极适合品牌理念、美学、情绪叙事类纯文字概念短片 | 纯 3D 自给 |
3. **可选素材无缝穿插规则（图片 + MP4/MOV 视频均支持）**：
   - 若用户提供了图片/截图，用 `monolith_stage --asset` 或 `portal_corridor --asset` 物理贴装进 3D 空间，或借光学显影平滑接入 2D 层；
   - 若用户提供了 **MP4/MOV 视频或录屏**，先用 `python scripts/asset_prep.py <project_dir> --id clip_01 --src raw.mp4 --start 0 --dur 3.5` 提取帧锁序列（输出 `assets/user_assets.js` → `window.CF_ASSETS`），再由 `CF.blenderSeq(t, CF_ASSETS.clip_01, ...)` 精准同步，0 掉帧且支持变速与 180° 快门模糊。

---

## 二、丝滑衔接、零顿挫的三重硬机制

1. **C¹ 速度连续样条摄影机（`CF.cameraSplineAt`）**：
   - 跨镜途经关键帧**不加 `stop: true`**，摄影机以连续速度滑过节点，彻底消除旧版逐段 `in-out` 带来的“推一下、顿一下”PPT 感；
   - **仅在需要观众看字的阅读窗关键帧**标记 `stop: true` 并登记到 `window.__cineMeta.read`，确保该时段 100% 死静不飘移。
2. **Blender 3D 与 HTML 2D 同速交接（Momentum Handoff）**：
   - `blender_presets.py` 与 `engine/cineflow.js` 共用同一套 `cinemaInOut / snap / spring` 曲线公式；
   - `comp.html` 通过 `<script src="blender/blender_assets.js"></script>` 零跨域加载 `window.CF_BLENDER`，并在 `window.__cineReady` 里 `await CF.preloadBlenderSeqs(window.CF_BLENDER)` 预解码所有 RGBA 3D 帧；
   - `window.__cineSeek(t)` 中通过 `CF.blenderSeq(t, CF_BLENDER.hero_prism, { startT, endT })` 帧级锁死切换 `<img>` 帧源，与上层 2D 排版、光晕、SVG 滤镜做到亚像素级同步；
   - 穿插 Blender 3D 层的区间同样把 3D 视觉边界纳入 `window.__cineTrack(t)` 与 `window.__cineMotion(t0, t1)`，确保 180° 旋转快门与 9 维探针连续性全自动协同工作。
3. **非等距变速节奏骨架（`CF.rhythmGrid`）**：
   - 开工先用 `CF.rhythmGrid([...])` 定义拍长，强制 `CV >= 0.28`、`最长拍 / 最短拍 >= 4.0`（例如 `0.35s` 爆发过门 vs `3.2s` 沉浸推进 vs `1.8s` 静默落字），绝不允许机械等长节拍器。

---

## 三、硬件自适应 & 分层缓存工作流

`scripts/blender_bake.py` 会按内容哈希自动缓存每一段 3D 烘焙结果：
- **硬件自适应**：自动探测 `OPTIX`（NVIDIA RTX）→ `CUDA` → `HIP` → `ONEAPI` → `CPU/iGPU`：
  - 配有 RTX/独显时，`--quality studio / master` 自动启用 **Cycles GPU 硬件光追 + OptiX 降噪 + 180° 物理运动模糊**；
  - 核显/轻薄本环境下，`--quality draft / studio` 自动使用 **EEVEE 极速出片**（单镜头几秒到二十几秒），也支持手动 `--engine cycles` 走 CPU + OpenImageDenoise。
- **改字/换色/调节奏 0 秒重烘**：只要 3D 预设参数和素材没变，重新运行 `blender_bake.py` 命中 `CACHE HIT (0.0s)`，你可以在 Studio 里无限次微调文案、配色和节拍，全部确认满意后再升 `--quality studio` 或 `--quality master` 出终版。
