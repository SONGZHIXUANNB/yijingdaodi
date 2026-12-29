# 路线 C & D｜实拍一镜到底无痕缝合与混合穿插指南（CineFlow v4.0）

商业宣传片中，90% 的实拍“一镜到底”其实是**分段实拍 + 隐藏剪辑点缝合（伪一镜到底）**，或**实拍素材嵌入连续动态排版空间（混合一镜到底）**。本指南说明如何用内置脚本 `scripts/footage_stitch.py`、`scripts/asset_prep.py` 与引擎原语落地。

---

## 一、路线 C：多段实拍无缝缝合（`scripts/footage_stitch.py`）

无需 AE、无需第三方付费插件，通过一份 `stitch_plan.json` 把多段实拍素材（MP4/MOV）直接缝成一条流畅的一镜到底成片，支持 `16:9` 与 `9:16`，自动吸附 BGM 重击点。

### 1. 4 种内置商业隐藏剪辑点转场
| `type` | 视觉机制 | 适用素材与运动方向 |
| :--- | :--- | :--- |
| `whip_pan` | 高速方向性甩镜 + 随速度变化的 1D 运动模糊拖影 + 无黑边无缝拼贴 | 镜头结尾/开头有同向横移或甩镜（`dir`: `left/right/up/down`） |
| `zoom_dive` | 中心指数推进/急拉 + 多阶径向拉丝模糊 | 穿越门洞、镜头推入产品特写或屏幕（`mode`: `in/out`） |
| `luma_wipe` | 利用明暗通道作有机遮罩，让强光/暗影自然漫过画面切景 | 工厂逆光、激光/舞台光束、明暗高对比镜头（`softness`: `0.12-0.24`） |
| `occlude_wipe` | 模拟前景运动模糊暗柱/光带扫屏，遮挡瞬间无痕换景 | 室内走廊、产线立柱、展厅巡礼（`dir`, `band_ratio`） |

### 2. 单段曲线变速（`speed_ramp`）
- `"none"`：1:1 原速播放
- `"whip_in_out"`：入镜极速甩进 → 中段慢动作看清产品/细节 → 出镜加速甩向下一段（最常用）
- `"ramp_in"` / `"ramp_out"`：单端加速切入或加速甩出
- 自定义控制点：`[[0, 0], [0.22, 0.42], [0.78, 0.62], [1, 1]]`（与 `CF.clipSpeedRamp` 同源单调三次 Hermite 曲线）

### 3. 标准 `stitch_plan.json` 示例
```json
{
  "width": 1920,
  "height": 1080,
  "fps": 30,
  "bgm": "bgm.mp3",
  "bgm_offset": 0.0,
  "music_grid": "music-grid.json",
  "clips": [
    {
      "src": "clips/01_exterior.mp4",
      "start": 1.2,
      "dur": 3.4,
      "src_dur": 4.2,
      "speed_ramp": "whip_in_out",
      "transition": { "type": "zoom_dive", "mode": "in", "dur": 0.36 }
    },
    {
      "src": "clips/02_factory_line.mp4",
      "start": 0.5,
      "dur": 3.2,
      "src_dur": 3.8,
      "speed_ramp": "ramp_out",
      "transition": { "type": "whip_pan", "dir": "left", "dur": 0.34 }
    },
    {
      "src": "clips/03_hero_product.mp4",
      "start": 0.0,
      "dur": 4.0,
      "speed_ramp": "ramp_in"
    }
  ]
}
```
运行命令（如 30fps 实拍需丝滑慢动作，追加 `--optical-flow`；内置滑动窗口流式解码，长片多段 1080p60 也不爆内存）：
```powershell
python scripts/footage_stitch.py stitch_plan.json --optical-flow --out stitched_master.mp4
```
会同时产出 `stitched_master.stitch.json`，记录每一处缝合精确秒数（`seams_sec`），方便后续叠加字幕或导入 CineFlow。

### 4. 路线 D 进阶：实拍 2D 锚点跟踪钉字（`scripts/track_anchors.py`）
如果需要把标题、规格标尺或呼出线直接“钉”在移动的设备/建筑上跟随实拍镜头走：
```powershell
python scripts/track_anchors.py <project_dir> --id machine_head --src clips/02_factory_line.mp4 --x 0.52 --y 0.44 --normalized --dur 4.0
```
在 `comp.html` 中引入 `<script src="assets/track_anchors.js"></script>`，通过 `const pin = CF.trackAnchorAt(t, CF_TRACKS.machine_head, { startT: 4.0 });` 即可实时获取平滑像素坐标与缩放比！

---

## 二、路线 D：实拍素材 × 动态排版混合（`asset_prep.py` + `CFLayouts.mediaStage`）

当宣传片需要把多段实拍产品镜头或录屏嵌进同一个连续排版世界时：

1. **轻量高画质帧锁预处理（省 5–10× 内存）**：
   - 不透明实拍视频默认使用 `--format jpg --quality 92`（仅需透明通道时才指定 `--format png`）；
   - 如果计划在 `comp.html` 内对该镜头做慢动作变速，抽帧时提高到 `--fps 60`：
   ```powershell
   python scripts/asset_prep.py <project_dir> --id hero_clip --src raw.mp4 --start 1.0 --dur 4.0 --fps 60 --format jpg
   # 或批量处理多个片段：
   python scripts/asset_prep.py <project_dir> --batch clips_batch.json
   ```
2. **在 `comp.html` 中用 `CFLayouts.mediaStage` + `CF.clipSpeedRamp` 同步**：
   - 预加载：`await CF.preloadBlenderSeqs(window.CF_ASSETS);`
   - 建框：`const stage = CFLayouts.mediaStage(worldEl, { x: 2200, y: 120, w: 1440, h: 810, manifest: CF_ASSETS.hero_clip, startT: 4.0, endT: 8.0, keyframes: [[0,0],[0.2,0.4],[0.8,0.62],[1,1]], wipe: { t0: 4.0, t1: 4.45, dir: 'left' } });`
   - 跨镜头甩镜衔接：可直接用 `CF.whipBridge(t, tCut, { dir: 'left', dur: 0.34 })` 把两个实拍画框或图文舞台无痕甩接。
3. **两条路线组合拳（高阶商用）**：
   - 先用 `footage_stitch.py` 把 6–10 段实拍缝成一条完整实拍底片；
   - 再通过 `asset_prep.py --format jpg` 抽成轻量序列帧铺在 `comp.html` 底层，上层用 `CFLayouts` 叠加建筑级动态排版与数据锚点，最后经 `cineflow_render.py` 统一走 180° 旋转快门渲染输出！
