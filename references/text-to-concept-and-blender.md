# 路线 B（可选 GPU 扩展）｜Blender 5.x 3D 光学镜头烘焙指南（CineFlow v3.5）

> **定位说明**：CineFlow v3.5 默认主赛道为**路线 A（纯高级平面 × 动态排版一镜到底，无独显友好、完整保留原文事实）**。本模块为**按需启用的可选 3D 扩展**——仅当用户明确要求真实 3D 光学镜头且具备独显（或愿意等待离线烘焙耗时）时启用，通过 `init_cineflow.py --with-3d` 开启。

---

## 一、6 套内置 PBR 3D 光学预设（零额外建模即可用）

在路线 A 连续排版空间中，可按需穿插 1–3 个 Blender 5.x 烘焙的透明通道（RGBA）3D 视觉锚点镜头，既保持全量信息表达，又在开场、转折或片尾提供真实光影冲击：

| 预设 ID | 视觉隐喻与最佳语境 | 可否嵌用户素材 |
| :--- | :--- | :--- |
| `prism_refract` | **光学玻璃棱镜 + 发光内核 + 钛金双环**：适合 AI/光学/激光/洞察类品牌开场 | 纯 3D 自给 |
| `monolith_stage` | **精密倒角工业器物展台**：大角度 3D 旋转并精确落定 0° 正视，完美交接给 HTML 2D 层 | 支持 `--asset` 物理玻璃覆膜嵌图 |
| `portal_corridor` | **多层悬浮建筑光学门廊 Z 轴深潜**：极强 10×–100× 空间穿越一镜到底质感 | 支持 `--asset` 走廊终点揭示主图 |
| `kinetic_sculpture` | **12 块陶瓷/金属/玻璃零件错峰阻尼聚拢**：视觉收束、秩序成型、片尾落版 | 纯 3D 自给 |
| `hero_3d_type` | **真 3D 金属/玻璃雕塑大字或数字（`--text`）**：把核心年份/功率数字做成真实 3D 倒角光影雕塑飞越 | 纯 3D 自给 |
| `silk_ribbon` | **多层空间流体丝绸光带**：适合品牌理念、美学、情绪叙事片段 | 纯 3D 自给 |

> 严禁为了凑 3D 而牺牲原文事实信息量：3D 镜头承担 **Tier 1 视觉锚点/宏观转场**，详细年份、机型、数据事实仍由路线 A 的 `CFLayouts` 三层排版完整承载。

---

## 二、3D 与 2D 画布同速无缝交接（Momentum Handoff）

1. **曲线同源**：`scripts/blender_presets.py` 与 `engine/cineflow.js` 共用同一套 `cinemaInOut / snap / spring` 数学公式，确保 3D 物体落定瞬间与 2D 排版入场零速度断层。
2. **帧锁预加载**：
   - `comp.html` 通过 `<script src="blender/blender_assets.js"></script>` 零跨域加载 `window.CF_BLENDER`；
   - 在 `window.__cineReady` 中执行 `await CF.preloadBlenderSeqs(window.CF_BLENDER)`；
   - 在 `window.__cineSeek(t)` 中用 `CF.blenderSeq(t, CF_BLENDER.hero_prism, { startT, endT })` 帧级锁死切换 `<img>` 帧源，支持 `clamp / loop / pingpong` 与 `timeCurve` 变速。
3. **180° 旋转快门联动**：把 3D 层的运动边界一并登记到 `window.__cineTrack(t)` 与 `window.__cineMotion(t0, t1)`，自动享受 `cineflow_render.py` 180° 线性光运动模糊。

---

## 三、硬件自适应与 SHA256 零耗时缓存

`scripts/blender_bake.py` 按内容哈希自动缓存每段 3D 序列：
- **自动硬件探测**：优先 `OPTIX`（NVIDIA RTX）→ `CUDA` → `HIP` → `ONEAPI` → `CPU/iGPU`：
  - 配有 RTX 独显时，`--quality studio / master` 自动启用 **Cycles GPU 硬件光追 + OptiX 降噪 + 180° 物理运动模糊**；
  - 核显/轻薄本环境下，优先建议走路线 A；若仍需 3D，先用 `--lookdev` 渲染 3 帧静态定妆照确认光影，再用 `--quality draft`（EEVEE）或手动 `--engine cycles` 走 CPU 降噪。
- **改文案/换节奏 0 秒重烘**：只要 3D 预设参数和贴图未变，重跑 `blender_bake.py` 自动命中 `CACHE HIT (0.0s)`。
