# 声音工程与 BGM 节奏规范（CineFlow v3.5）

一镜到底的高级感有一半在耳朵里。画面再连贯，如果配着廉价正弦波“叮咚”音、胡乱把原曲挖出静音窟窿，或每拍一样重的低音轰炸，质感立刻降级。

---

## 一、BGM 先行的 4 条铁律

1. **一首完整主轨推进，绝不生硬拼歌**
   - 15–120 秒宣传片始终使用同一首情绪完整的配乐，或用 `--start` / `--dur` 截取自然起承转合的片段，严禁中途生硬硬切另一首曲子。
2. **先运行 `analyze_music_grid.py` 获取真实音乐地图**
   ```powershell
   python scripts/analyze_music_grid.py bgm.mp3 --out music-grid.json --js music_grid.js
   ```
   - 自动提取 BPM、真实鼓点与重击瞬态时刻（`heavy_hits_sec`）、能量段落（`intro / build / climax / break / outro`）以及曲子自身自带的空拍低谷（`drop_outs_sec`）；
   - 在 `comp.html` 中直接引入 `<script src="music_grid.js"></script>`，通过 `CF.musicEnergyAt(t, CF_MUSIC)`、`CF.musicPulseAt(t, CF_MUSIC)`、`CF.snapToHit(t, CF_MUSIC)` 让所有重击、阶梯跳数、反色冲击和实拍缝合精准踩在真实乐点上。
3. **默认 `--bgm-mode pure`，严禁胡乱挖静音窟窿**
   - `scripts/cinema_foley.py` 默认 `--bgm-mode pure`，无损保留真实 BGM 的自然起落与空拍呼吸；
   - **禁止**在有真实 BGM 时强迫在阅读窗把音乐硬切静音（仅在无 BGM 且主动传 `--respect-gates` 时才做静音门控）。
   - 如果希望在视觉大转折处保留“抽真空再炸开”的爆发感，直接借用曲子本身 `drop_outs_sec` 的自然停顿或段落前奏低谷，而不是粗暴截断音乐。
4. **旁白与版权规范**
   - 如用户提供口播/旁白轨，通过 `cinema_foley.py --bgm bgm.mp3 --voiceover vo.wav` 自动对 BGM 做平滑侧链闪避（Auto-Ducking），保证人声清晰不打架；
   - 商用项目默认使用用户自有授权配乐或可商用免版权音乐。

---

## 二、音效（SFX）克制法则（`--bgm-mode accent`）

仅当用户明确要求叠加轻度过渡音，或在 UI/实拍强交互爆点需要触感时启用 `--bgm-mode accent`：

1. **宁缺毋滥，禁用廉价正弦波“叮咚”音**
   - 禁止给每个文字弹出或小卡片入场都配尖锐的音调提示音；
   - 仅保留极克制的**非音调空气呼啸（whoosh/whip）、低量级机械轻锁或核心高潮单次低频重击**，通过 `--sfx-gain 0.18–0.28` 轻融在 BGM 下方。
2. **高低频分离，避免低频糊泥**
   - `cinema_foley.py` 自动对拟音总线施加 4 阶 `220 Hz` 高通滤波 + `3.5 kHz` 空气感微提，把低频能量完整让给 BGM 底鼓，全片只在最核心 1–2 个高潮节点放行 Sub 重击。
3. **防止连续高频触发的“机械共振”**
   - 连续快速触发（如高速数字跃迁、多格矩阵点亮）时自动加入微小音高与时序微扰，避免听出刺耳的固定频率蜂鸣。

---

## 三、母带安全线与 6 维验收标准（`cine_audit.py`）

- 最终混出音频必须通过 `python scripts/cine_audit.py verify <video.mp4> --comp comp.html` 的 `audio` 项校验：
  - **数字峰值 `≤ -1.0 dBFS`**（`cinema_foley.py` 默认柔性限幅至 `-1.8 dBFS`）；
  - **0 削波采样（`clipped == 0`）**；
  - 不强迫无意义的高静音占比，允许连续完整的 BGM 情绪推进。
- 实拍缝合路线 C（`scripts/footage_stitch.py --bgm`）同样内置首尾淡入淡出与防削波限幅器（`alimiter=limit=0.84`）。
