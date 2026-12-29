# 一镜到底 · CineFlow v5.5

**原创商用级全路线无限画布一镜到底（Continuous-Take）动效与实拍宣传片引擎**

完全独立自包含、零 Remotion / 第三方非商用代码依赖、100% 商用安全（MIT 协议 + SIL OFL 1.1 开源字体），原生支持 **16:9 横屏** 与 **9:16 竖屏** 双画幅，完整覆盖 **5 条商业宣传片制作路线**：

- **路线 A1（默认首选）**：统一世界导演相机 × 2.5D 针孔五层视差 × 纯数学 3D 空间原语 × 世界空间词画互动 × 瑞士工业矢量同源演变（零塑料感、CPU 30fps 丝滑直出、`cam.to3D()` 1:1 兼容未来独显真 3D 升级）
- **路线 A2**：高密度文字无限画布编辑部动态排版（300–800 字超长大事记/图文展陈）
- **路线 B（可选 RTX 独显扩展）**：Blender 5.x Cycles OptiX 真光追 3D 光学烘焙与 2D 画布同速交接
- **路线 C（实拍一镜到底）**：多段实拍流式无痕缝合 + 曲线变速 + 光流慢动作
- **路线 D（实拍 × 动态排版混合）**：轻量 JPG 帧锁实拍嵌入连续空间 + 2D 锚点跟踪钉字

## 核心特性（v5.5）

1. **统一世界导演相机 × 纯数学 3D 空间原语 × 词画互动（`engine/cineflow-director.js`）**
   - **唯一针孔相机（`CFDirector.makeCameraState`）**：全片所有粒子、矢量与文字统一经 `cam.applyPlane(ctx, W, H, planeZ)` 在五层 Z 平面（`FAR / MID_BACK / HERO / MID_FRONT / NEAR`）投影，从根源消灭局部缩放错位重影，并通过 `cam.to3D()` 与 `cam.toCineCam()` 无缝桥接 3D 渲染与混音系统。
   - **零塑料感纯数学 3D 组件**：`Math3D` 透视投影与球面大圆弧、`Globe3D`（确定性陆地加权 3D 点阵地球仪 + 螺旋重组 + 红菲涅尔大气边 + 跨洲大圆辐射弧）、`Effects.drawShield3D`（三层 Z 深 3D 装甲环 + 六边形蜂窝冲击波 + 射线弹飞火花）、`Effects.drawBarrierTear`（从内撕裂暗幕 + 非镜像左右独立指型/错位抓握/斜向剪切裂口）、`Effects.drawOpticalCorridor`（透明光学传送门长廊）、`Effects.drawTunnelFrames`、`Effects.drawPlaneFlip`、`Effects.drawOcclusionWipe`。
   - **6 种世界空间词画互动原语**：`drawBeamWipeText`、`drawApertureText`、`drawNodeCallout`、`drawPartingHeadline`、`drawEditorialBlock`、`createRackFocusSprite / drawRackFocusSprite`。

2. **瑞士工业矢量同源演变与音乐巅峰金字塔（`engine/cineflow-vectors.js` + `engine/cineflow.js` + `engine/cineflow-layouts.js`）**
   - 同源多阶段粒子变形（`createParticleMorpher`）配合跨锚点 1:1 去重接力，消除双曝光叠化与亮度骤降；
   - `extractPeakClimax` 锁定 BGM 最响 4 小节驱动三阶高潮金字塔与居中日全食纪念碑（`drawEclipseMonument`）；
   - `bakeFilmGrain` 预烘焙微颗粒（替代耗时的逐帧 SVG `feTurbulence`），配合单景别死停 `≤ 1.8s` 全片（含尾段聚焦收束）微三拍法则；
   - `CF.cameraArcAt` 二维弧线压弯运镜、`CF.fitBounds / worldTour`、`CFLayouts` 六套编辑部布局与视口裁剪。

3. **多维频谱 BGM 乐句分段（`scripts/analyze_music_grid.py`）**
   - 融合 8 频段频谱结构新颖度 + 相对能量 + 鼓点密度 + 小节护栏，精准切出乐句段与重击瞬态点。

4. **实拍流式缝合 + 光流慢动作 + 2D 锚点跟踪（`footage_stitch.py` + `asset_prep.py` + `track_anchors.py`）**
   - `footage_stitch.py` 滑动窗口流式解码（防 1080p60 长片爆内存），内置 `whip_pan / zoom_dive / luma_wipe / occlude_wipe` 4 种隐藏剪辑点转场、曲线变速与 `--optical-flow` 光流补帧；
   - `track_anchors.py` 用 OpenCV LK 光流输出 `window.CF_TRACKS`，让标题直接钉在实拍运动主体上；
   - `asset_prep.py` 默认高画质 JPG 帧锁序列（比 PNG 省 5–10× 内存），支持 `--batch` 批量抽帧。

5. **低速单帧直出提速 180° 线性光旋转快门渲染器（`scripts/cineflow_render.py`）**
   - 30fps 起步防卡帧，`< 2.5px` 低速微动段自动单帧直出（提速 **2.5–4×** 且文字更锐利），高速运动自动启用 180° 梯形旋转快门 Linear RGB 运动模糊，内置 `--stills` 定妆照与 `--remux` 快速换音。

6. **四关防返工工作流 + 纯净/克制拟音混音 + 7 维连续性验收 + Studio**
   - `cinema_foley.py` 支持 `--bgm-mode pure|accent`（`sfx_gain ≤ 0.20` 保护原曲）与可选 `--voiceover` 自动闪避；
   - `cine_audit.py` 提供 `probe`、`verify`（7 维硬底线与 `--music-grid` 踩点校验）及 `ref` 参考片拆解；
   - `cineflow_studio.py` 提供本地 60fps 可视化工作台；内置长片定点拼图与局部短片段防上下文撑爆核验规范。

## 环境依赖

- Python 3.10+：`pip install playwright numpy scipy pillow fonttools brotli opencv-python`
- 安装 Chromium：`python -m playwright install chromium`
- FFmpeg / FFprobe（加入系统 `PATH`）
- Node.js 18+（运行 `node scripts/test_cineflow.js` 单元测试）

## License

代码与文档采用 [MIT License](LICENSE)；`fonts/` 目录下字体遵循官方 [SIL Open Font License 1.1](fonts/OFL-LICENSE.txt)。
