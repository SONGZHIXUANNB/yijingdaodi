# 路线 A3｜科技产品发布 & 3D UI 动能短片语法规范（CineFlow v5.6）

> **与路线 A1 的严格审美隔离**：路线 A1 服务于**宏观企业/工业品牌概念片**（严守哑光炭黑 + 暖陶纸白 + 唯一品牌红的三色瑞士印刷体系）；本规范（**路线 A3**）专用于 **软件 / AI / SaaS / App / 消费电子产品发布片**，可选启用 `aurora-launch` 双极性皮肤与 `CFDirector.Stage3D` 纯数学无糊 3D 舞台，两者互不污染。

---

## 一、大厂发布会级 6 条核心导演律动

1. **12 / 45 / 43 黄金呼吸配比（`cine_audit.py` 自动校验）**
   - 顶级 60–75 秒科技发布片绝不全片狂甩：高速爆发帧控制在 **`10%–18%`**，平缓 3D 滑翔占 **`35%–55%`**，稳态阅读占 **`30%–50%`**；
   - 阅读停泊中位数 `0.5–1.5s`，单景别死停仍严守 `≤ 1.8s`（文字稳住不动，但内部流光渐变、1px 极光边线或背景微弥散光场持续呼吸）。
2. **视觉预判卡点（`CF.beatAnticipate`）**
   - 人脑处理视觉位移比听觉瞬态慢 `40–80ms`。顶级卡点不死磕等距机械正拍，而是对齐真实音乐瞬态（军鼓加花、反拍切分、铜管顿音），并让**跨幕大转场提前 2–4 帧（`leadSec = 0.07..0.12s`）起跳**，让动作动能峰值与听觉重击严丝合缝！
3. **明暗极性绑定产品阶层 + 编曲减法**
   - **亮色微弥散光场**（严禁死白 `#FFF`，使用柔和冷暖弥散 `#E8EDFA ↔ #F1EBF2`）承载日常轻便功能与生态连接；
   - **暗黑曜石旗舰场**（严禁死黑 `#000`，使用 `#121212` + 卡片 `#1F2024` + 1px 流动极光细描边）留给 Pro / Ultra / 旗舰黑科技压轴；极性翻转优先配合音乐过门减法（如抽掉电吉他只留拍手与低频顿音）。
4. **3D 产品 UI 三段式运镜语法（`CFDirector.Stage3D.obliqueUITour`）**
   - 绝不一开始就贴干瘪的正面全屏录屏！固定三拍子：
     1. **斜角微距切入**：带 `yaw/pitch/roll` 复合倾角特写左上角锚点与核心标题；
     2. **顺阅读流斜漂**：沿用户视线从标题滑向卡片或实时流式输出区，配合 `drawAuroraBorder(sweepRatio: 0.48)` 逐张点亮焦点卡片；
     3. **英雄拉远摆正定格**：倾角优雅归零展示完整全貌 `0.8–2.0s` 锚定记忆。
   - 移动端经典交接：`CFDirector.Stage3D.phoneTabletopHandoff` 实现 **手机双轴翻转 68° 躺平下滑 + 下一句标题从顶边地平线升起接管中景**。
5. **优雅型跨次元传送门（与工业风 `drawBarrierTear` 刚柔互补）**
   - `CFDirector.Effects.drawPageCurl`：3D 圆柱卷曲翻页极性反转（带纸背高光与投影，贴合“下一章/新篇章”语义）；
   - `CFDirector.Effects.drawMotifPortal`：品牌图形（`star4 / circle / diamond / hex`）墨化指数级钻穿极性门（`mode: 'dive'`）或全屏线框内缩收束焦点（`mode: 'outline_shrink'`）；
   - `CFDirector.Effects.drawTextToRing`：水平文案直接弯曲贴合圆弧并压成发光细丝，靠角动量将版本号/核心大字从 `-90°` 带径向色散甩正，随后光环放大穿镜！
6. **三大“一眼大厂感”光学微材质 + 5 套语义字效**
   - **虹彩软羽化流式出字（`CFDirector.Text.drawStreamReveal`）**：前沿 140px 染品牌流光并右端羽化渐隐，彻底替代生硬的逐字硬切打字机；
   - **速度耦合 RGB 色散残影（`CFDirector.Text.drawChromaticText`）**：静止时 100% 锐利零色散，仅当瞬时速度超过阈值时按运动反方向拖出红蓝偏色残影；
   - **1px 流动极光细描边（`CFDirector.Stage3D.drawAuroraBorder`）**：暗黑模式下无需粗灰边框，靠 1–2px 游走光丝兼具质感与视觉聚光灯功能；
   - **5 套一键语义字效（`CFDirector.Text.drawKineticPhrase`）**：`wave`（实验波浪抖动）、`selectBox`（光标打字+渐变反选高亮）、`puzzleSwap`（错峰散开→空中 1 帧换词→磁吸拼图压轴落位）、`elasticStretch`（字符弹性增殖甩镜如 `moooooore`）、`codeCompile`（括号代码语法编译 + 终端下划线）；
   - **空间生态矩阵**：`CFDirector.Stage3D.drawCylinderTextWall`（3D 弧面循环文字圆柱墙）与 `drawOrbitalIcons`（多图标 3D 倾斜椭圆公转 + 前景柔焦散景）。

---

## 二、Chromium 无糊渲染铁律（Canvas 3D 舞台 vs DOM 组件）

1. **需要 3D 倾斜的精细文本 UI，一律走纯 Canvas `CFDirector.Stage3D.drawUIFrame3D`（基于 `Math3D` 矢量重绘）**：
   - 浏览器原生 DOM CSS `rotateX/rotateY` 会把元素缓存为低分辨率合成纹理，推近时文字发虚；而 `drawUIFrame3D` 每帧按真实投影矩阵矢量重绘字体与圆角卡片，在任何倾角与缩放倍率下都**绝对锐利、零 WebGL 塑料感、CPU 30fps 丝滑直出**。
2. **若工程混用 HTML DOM 排版层**：
   - 精细文本 DOM 严禁套 CSS `rotateX/Y` 或 `will-change: transform`；
   - 未登场 DOM 彻底 `display: none` 移出合成树；
   - 背景噪点严禁逐帧 SVG `feTurbulence`，一律用 `CFVectors.bakeFilmGrain` 预烘焙。
3. **单屏阅读窗口硬指标**：
   - 1080p 画布下主标有效字高 `≥ 56px`，关键 UI 文案有效渲染字高 `≥ 28px`；
   - 纯文字概念屏严守单焦点（英文 `≤ 6` 词，中文 `≤ 12` 字），短词停泊 `≥ 0.45s`，短句 `≥ 1.0s`，通过 `window.__cineMeta.inFrame` 保障零裁切。
