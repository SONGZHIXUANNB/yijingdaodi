# 一镜到底 · CineFlow v2.1 × Blender 5.x

**原创商用级单文件 HTML + Blender 5.x 3D 光学一镜到底（Continuous-Take）动效短片引擎与可视化工作台**

完全独立自包含、零 Remotion / 第三方非商用代码依赖、100% 商用安全（MIT 协议 + SIL OFL 1.1 开源字体），原生支持 **16:9 横屏** 与 **9:16 竖屏** 双画幅，支持“纯文字稿零素材生成概念短片”与“可选穿插用户图片/视频素材”。

## 核心特性

0. **Blender 5.x 硬件自适应 3D 光学烘焙管线（`scripts/blender_bake.py` + `scripts/blender_presets.py` + `scripts/asset_prep.py`）**
   - 内置 6 套商用级 PBR 光学 3D 预设（`prism_refract` / `monolith_stage` / `portal_corridor` / `kinetic_sculpture` / `hero_3d_type` / `silk_ribbon`），并支持结合 Blender 专家 Skill 与 `mcp-for-blender`（Blender MCP）实时调光、突破预设编写定制 `bpy` 场景；
   - 支持 `--lookdev` 3 帧定妆照防返工闸门、SHA256 内容哈希缓存（改文案/换色 0.0s 命中缓存）、以及 RTX `OPTIX/CUDA` / AMD `HIP` / 核显 `EEVEE` 自动切换；
   - 配套 `asset_prep.py` 可将用户 MP4/MOV 视频解帧为 `window.CF_ASSETS` 帧锁序列，0 掉帧同步享受 180° 快门模糊。

1. **180° 梯形旋转快门线性光渲染器（`scripts/cineflow_render.py`）**
   - 根据 `window.__cineMotion(t0, t1)` 自适应分配每帧 `4–48` 次子帧采样，在 IEC 61966-2-1 Linear RGB 空间按梯形旋转快门加权积分，彻底消除 30fps 硬截屏的卡顿跳帧感；
   - 静止帧自动跳过快门保持绝对锐利，硬切帧自动单侧积分避免重影；
   - 内置 `--preview` 720p30 极速预览、`--stills` 关键帧抽检表、`--final` 4K 60fps 母带与 `--remux` 无损换音轨；
   - 逐像素严格阅读静止窗校验（`read_gate`）。

2. **闭式二阶阻尼物理弹簧与光学摄影机引擎（`engine/cineflow.js` → `window.CF`）**
   - 闭式解析二阶阻尼弹簧（`CF.spring` / `CF.springVel` / `CF.chase`）、低 `t80` 非对称爆发曲线（`CF.curve.snap / whip`）；
   - 错峰多频零件追随（`CF.staggerCorners`）、光学游标卡尺（`CF.caliperSpan`）、真实景深对焦追踪（`CF.opticalFocusBlur`）；
   - `0.3× – 300×` 对数空间连续变焦与视差矩阵（`CF.cameraAt` / `CF.depthMatrix`），阅读窗内自动锁死零漂移。

3. **CineFlow v2.0 Studio 可视化工作台（`scripts/cineflow_studio.py`）**
   - 零外部 Web 框架依赖，双击 `打开CineFlow工作台.bat` 即在浏览器打开；
   - 0 秒实时 60fps 拖动时间轴预览 + 音画同步播放 + 35+ 事件一键跳转；
   - 一键切换 5 套配色预设、上传本地 BGM 自动与 60+ 事件拟音闪避融合、一键预览/成片/9 维质检。

4. **5 套 WCAG 设计系统与 WOFF2 字体自动子集内联（`themes/palettes.json` + `scripts/design_system.py`）**
   - 内置 `studio-ceramic`、`obsidian-optics`、`atelier-linen`、`cobalt-blueprint`、`titanium-slate` 5 套实测高对比度配色；
   - 内置 5 套官方 Google Fonts SIL OFL 1.1 字体，支持自动子集化本机中文字体（`--cjk NotoSansSC-VF.ttf`）并内联为 base64 WOFF2 `theme.js`。

5. **事件驱动单房拟音 + BGM 自动闪避混音器（`scripts/cinema_foley.py`）**
   - 直接读取 `window.__cineEvents()` 与 120Hz 镜头缩放速度曲线合成单房立体声拟音；
   - 支持 `--bgm <mp3/wav>` 传入外部配乐（如 Google Flow Music），自动对齐主爆点、在拟音瞬间动态闪避并在阅读窗切出纯净留白。

6. **9 维防 PPT 与光学质量验收官（`scripts/cine_audit.py`）**
   - 渲染前 `probe` 诊断连续性（Carry）、运动曲线（`t80`）与构图裁切（`inFrame`）；
   - 渲染后 `verify` 全自动核验 `cadence / rest / burst / energy_shape / audio / continuity / shutter_blur / framing / read_gate` 9 项指标。

---

## 环境依赖

- Python 3.10+：`pip install playwright numpy scipy pillow matplotlib fonttools brotli opencv-python`
- 安装 Chromium：`python -m playwright install chromium`
- FFmpeg / FFprobe（加入系统 `PATH`）
- Node.js 18+（可选，用于运行 `node scripts/test_cineflow.js` 单元测试）

## 快速上手

```powershell
# 1. 新建项目并生成四级马赛克与工作台双击启动器
python scripts/init_cineflow.py .\my_film --mosaic .\hero_3to2.jpg

# 2. 生成配色与字体 WOFF2 子集内联
python scripts/design_system.py apply studio-ceramic .\my_film\comp.html --cjk C:\Windows\Fonts\NotoSansSC-VF.ttf

# 3. 探针质检 + 生成拟音（或叠加 --bgm）
python scripts/cine_audit.py probe .\my_film\comp.html
python scripts/cinema_foley.py .\my_film\comp.html --out .\my_film\mix.wav

# 4. 启动可视化工作台（0 秒实时预览 + 确认后再渲染）
python scripts/cineflow_studio.py .\my_film

# 5. 先出 720p30 极速预览确认，满意后再出 1080p30 / 4K60 180° 真快门成片
python scripts/cineflow_render.py .\my_film\comp.html --preview --out .\my_film\preview.mp4 --sfx .\my_film\mix.wav
python scripts/cineflow_render.py .\my_film\comp.html --out .\my_film\master_1080p30.mp4 --sfx .\my_film\mix.wav
python scripts/cine_audit.py verify .\my_film\master_1080p30.mp4 --comp .\my_film\comp.html --shots 0,... --out .\my_film\audit
```

## 安装为 Antigravity 全局 Skill（Windows）

双击根目录的 `双击安装_Windows.bat`，或运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
```

## License

代码与文档采用 [MIT License](LICENSE)；`fonts/` 目录下字体遵循官方 [SIL Open Font License 1.1](fonts/OFL-LICENSE.txt)。
