# Dream Back to Tang Dynasty（valueInAI）

以音乐音频为驱动、生成同步视觉内容的工具链。围绕曲目 `tang.wav`（25 fps、竖屏 1072×1920），从音频提取「激动/高潮」驱动曲线，在 After Effects 里手工修整曲线手感，再驱动示波器画面与参考图山林树线动画。

**GitHub**：https://github.com/kaiqinghuang/Dream-Back-to-Tang-Dynasty

核心目录（已纳入版本库）：`music-data/`（音频分析与示波器）、`ae/`（曲线导入导出）、`image-edit/`（图像序列与 AI 改图）、`image-blaster/`（独立 Web 应用）。

---

## Clone 与本地素材

仓库只跟踪**脚本、配置 CSV 和小体积数据**；大体积媒体与工程文件需在本机自行放置（见 `.gitignore`）。

```bash
git clone https://github.com/kaiqinghuang/Dream-Back-to-Tang-Dynasty.git
cd Dream-Back-to-Tang-Dynasty
pip install numpy pillow soundfile librosa scipy matplotlib
```

| 本地需准备 | 放置位置 | 用途 |
|------------|----------|------|
| `tang.wav` | `music-data/tang.wav` | 特征提取、示波器、debug 视频 |
| 参考背景图 | `photo/window2.jpg` 等 | `blend-oscilloscope-bg.py`、`drive-to-frames.py` |
| AE 工程（可选） | `ae/` 下本地 `.aep` | 曲线手工修整（不提交 Git） |
| Premiere 工程（可选） | `pr/` | 剪辑合成（不提交 Git） |
| 3D 模型（可选） | `model/` | 其它视觉实验（不提交 Git） |

仓库内已包含 `music-data/tang_drive.csv` / `tang_drive.json` 及 `ae/tang_drive_merged.csv`，可**跳过**「从 wav 提取 → AE 修整」直接试跑示波器与树线脚本；但若改了音频或曲线，需重新生成 CSV 并更新本地 wav。

生成物（PNG 序列、MP4、合成帧等）写入各脚本配置的输出目录，默认已在 `.gitignore` 中，不会进入 Git。

---

## 整体流程

```mermaid
flowchart LR
    A[tang.wav] --> B[tang_drive.py]
    B --> C[tang_drive.csv]
    C --> D[import_to_ae.jsx]
    D --> E[AE 手工调曲线]
    E --> F[export_from_ae.jsx]
    F --> G[tang_drive_merged.csv]
    G --> H1[oscilloscope.py]
    G --> H1b[oscilloscope-high.py]
    G --> H2[oscilloscope-video.py]
    G --> H3[drive-to-frames.py]
    G --> H4[debug-curve-video.py]
    H1 --> I[blend-oscilloscope-bg.py]
    I --> J[合成帧序列 / 视频]
    H3 --> K[树线动画帧序列]
```

| 阶段 | 做什么 | 主要产出 |
|------|--------|----------|
| 1. 提取 | 从音频算多通道特征，生成原始驱动曲线 | `music-data/tang_drive.csv` |
| 2. 修整 | 在 AE 里用 Graph Editor 调 `drive` 手感 | Null 图层关键帧 |
| 3. 导出 | 按帧插值补齐，得到最终驱动数据 | `ae/tang_drive_merged.csv` |
| 4. 生成 | 用最终曲线驱动示波器 / 树线 / 调试图 | PNG 序列、MP4 |

**建议顺序**：先跑小帧范围试效果（如 `START_FRAME=0`、`END_FRAME=200`），满意后再跑全片（约 10625 帧 / 425 秒）。

---

## 环境依赖

### Python（`music-data/`、`image-edit/drive-to-frames.py`）

```bash
pip install numpy pillow soundfile librosa scipy matplotlib
```

| 脚本 | 必需包 | ffmpeg |
|------|--------|--------|
| `tang_drive.py` | numpy, librosa, scipy, matplotlib | 否 |
| `oscilloscope.py` | numpy, pillow, soundfile | 仅 `mov_alpha` |
| `oscilloscope-high.py` | numpy, pillow, soundfile | 仅 `mov_alpha` |
| `oscilloscope-video.py` | numpy, pillow, soundfile | 是 |
| `blend-oscilloscope-bg.py` | pillow | 否 |
| `debug-curve-video.py` | numpy | 是 |
| `drive-to-frames.py` | numpy, pillow | 否 |

### Node.js（`image-edit/edit-image.mjs`，可选）

```bash
# 需要 FAL_KEY，见 image-edit/GUIDE.md
node edit-image.mjs --image <图> --prompt "<指令>"
```

### Adobe After Effects（`ae/*.jsx`）

在 AE 中：**文件 → 脚本 → 运行脚本文件…**

---

## 目录说明

```
valueInAI/
├── music-data/          # [Git] 脚本 + tang_drive.*；tang.wav 需本地放置
├── ae/                  # [Git] jsx + tang_drive_merged.csv；.aep 仅本地
├── image-edit/          # [Git] 脚本；output/ 等为生成物
├── image-blaster/       # [Git] 独立图像编辑 Web 应用
├── photo/               # [本地] 参考图、AI 出图（不提交）
├── model/               # [本地] 3D 模型与贴图（不提交）
├── pr/                  # [本地] Premiere 工程（不提交）
└── AIexpanding/         # [本地] ComfyUI 实验输出（不提交）
```

### `.gitignore` 概要

| 类别 | 规则示例 |
|------|----------|
| 输出目录 | `music-data/oscilloscope_png/`、`oscilloscope_composited/`、`oscilloscope_peak/`、`oscilloscope_png_test/`、`image-edit/output/`、`aioutput/`、`aioutput2/`、`aioutput3-peaks/`、`image-blaster/worlds/*/output/` |
| 本地工程与素材目录 | `photo/`、`model/`、`pr/`、`AIexpanding/` |
| 大媒体 | `*.wav`、`*.mp4`、`*.psd`、`*.flac`、`*.mov` 等 |
| 3D / 剪辑工程 | `*.blend`、`*.aep`、`*.prproj`、`*.obj`、`*.fbx`、`*.spz` 等 |
| 缓存 | `__pycache__/`、`*.pyc`、`.DS_Store` |

---

## music-data/

将 `tang.wav` 放在本目录（**不在 Git 中**，需自行拷贝）。所有脚本顶部的**配置区**可直接改参数，无需命令行参数。

### `tang_drive.py` — 音频特征提取

从 `tang.wav` 逐帧（25 fps）提取多条 0~1 归一化曲线，核心是 **`drive`**：运动量 × 能量地板，强调「炸一下再回落」，避免长时间 plateau。

| 列名 | 含义 |
|------|------|
| `drive` | 主驱动，喂给所有视觉脚本 |
| `feel` | 感知响度 + 自适应对比，更贴人耳起伏 |
| `move` | 运动量（起音、亮度上冲等） |
| `floor` | 能量地板，段落有多「炸」 |
| `loud` / `bright` / `vocal` | 响度、高频、人声强度 |
| `energy` | 老版 0.6×rms + 0.4×onset 包络 |

```bash
cd music-data
python tang_drive.py
# → tang_drive.csv / tang_drive.json / tang_drive.png（预览图）
```

### `debug-curve-video.py` — 曲线手感调试

把 CSV 某一列画成白底黑线（高度 = 数值），混上 `tang.wav`，边听边看曲线是否对味。

```bash
python3 debug-curve-video.py
# 改 COLUMN = "drive" | "feel" | "move" ...
# → debug_drive.mp4
```

默认读取 `ae/tang_drive_merged.csv`（修整后的最终曲线）。

### `oscilloscope.py` — 透明示波器 PNG 序列

传统 YT 示波器风格，与 `oscilloscope-video.py` **共用同一套 drive 曲线与波形算法**，仅输出形式不同（带 Alpha 渐隐）。

**填充与透明**

| 区域 | 颜色 | Alpha |
|------|------|--------|
| 波线上方 | `(200,231,245)` 天空 | 波线处不透明 → 顶部全透明 |
| 波线下方 | `(170,201,185)` 山林 | 波线处不透明 → 底部全透明 |
| 波线 | `(170,201,185)` | 始终不透明 |

上方 / 下方渐隐可分开调：`FADE_EDGE_FRAC_UP/DOWN`、`FADE_GAMMA_UP/DOWN`。

**输出**

- `OUTPUT = "png"` → `oscilloscope_png/frame_XXXXXX.png`（推荐，进 AE / PR）
- `OUTPUT = "mov_alpha"` → ProRes 4444 透明 MOV（需 ffmpeg）

```bash
python3 oscilloscope.py
```

### `oscilloscope-high.py` — 透明示波器（顶边纯实天空）

与 `oscilloscope.py` **共用 drive / 波形算法**，天空 Alpha 逻辑不同，适合与固定背景合成时顶边保持纯实天空色。

| 区域 | 颜色 | Alpha |
|------|------|--------|
| 波线上方 | `(200,231,245)` | **顶边纯实** → 仅靠近波线的一小段渐隐到透明 |
| 波线下方 | `(170,201,185)` | 波线处不透明 → 底部全透明（可调） |
| 波线 | `(170,201,185)` | 始终不透明 |

天空专用参数（与 `oscilloscope.py` 相反）：

| 参数 | 参考值 | 含义 |
|------|--------|------|
| `FADE_EDGE_FRAC_UP` | `0.9` | 天空区内**从上往下纯实的比例**（0.9 = 90% 纯实，10% 渐隐） |
| `FADE_GAMMA_UP` | `1.0` | 渐隐区曲线；`1.0` = 均匀线性 |

```bash
python3 oscilloscope-high.py
# 默认输出 → music-data/oscilloscope_peak/png/...
```

### `oscilloscope-video.py` — 纯色示波器 MP4

与 `oscilloscope.py` 同款示波器算法，**无透明、无渐变**，直接编码带音轨 MP4，适合快速预览成片。

```bash
python3 oscilloscope-video.py
# → tang_oscilloscope_video.mp4
```

> **两脚本同步**：调整 drive 手感时，请同时改 `oscilloscope.py` 与 `oscilloscope-video.py` 中的 drive / 波形参数（见下表），保证 PNG 与 MP4 一致。

### 示波器 drive 曲线（`oscilloscope.py` / `oscilloscope-video.py`）

`drive`（0~1）经 **`drive_to_scale()`** 映射为振幅倍率，再乘波形高度。默认 `DRIVE_MAP_MODE = "curve"`：压低日常段、突出 `drive ≥ 0.9` 的高潮。

| 参数 | 当前参考值 | 含义 |
|------|------------|------|
| `DRIVE_MAP_MODE` | `curve` | `linear` = 旧版线性；`curve` = 分段曲线 |
| `DRIVE_FLOOR` | `0.005` | drive≈0 时的最低振幅保底 |
| `DRIVE_GAIN_POW` | `1.61` | drive &lt; 阈值时的压缩幂次，越大中段越收 |
| `MID_CEILING` | `0.61` | drive 未达高潮前，振幅占满幅的上限 |
| `PEAK_THRESH` | `0.9` | 视为「高潮」的 drive 门槛 |
| `PEAK_BOOST` | `0.37` | 高潮可超出满幅的额外比例（scale 可 &gt; 1，波线顶格） |
| `PEAK_POW` | `1.0` | 高潮段爬升曲线，&gt;1 更晚才炸开 |
| `WAVE_NORM_MODE` | `peak` | `peak` = 每帧峰值归一化（保持波线形态）；`soft` / `global` 可选 |
| `DRIVE_MODE` | `gain` | `gain` 调振幅；`thickness` 调线宽；`none` 不驱动 |

**波形形态**：左右锯齿形状由原始音频 + `WINDOW_MS` 决定；`WAVE_NORM_MODE = "peak"` 时帧内轮廓与旧版一致，变的是 drive 控制的**整体跳多高**。

### `blend-oscilloscope-bg.py` — 示波器叠背景

把 `oscilloscope_png/` 逐帧叠到 `photo/window2.jpg` 上。上层整体不透明度 `OVERLAY_OPACITY`（默认约 0.92）；PNG 自带 Alpha 仍生效，透明处露出背景。

```bash
python3 blend-oscilloscope-bg.py
# → oscilloscope_composited/frame_XXXXXX.png
```

---

## ae/

AE 负责把算法生成的曲线**调成你想要的手感**（稀疏关键帧 + Graph Editor 曲线），再导出为逐帧完整的驱动表。

### `import_to_ae.jsx` — 导入曲线到 AE

1. 在 AE 打开/选中一个合成（Composition）
2. 修改脚本内 `CSV_PATH`（指向 `tang_drive.csv`）、`FEATURE_NAME`（如 `drive`）
3. 运行脚本 → 创建 Null 图层 `DataCurve_<列名>`，带 Slider Control 关键帧

可调 `DOWNSAMPLE_STEP`：每隔 N 帧打一个关键帧，关键帧越少越好在 Graph Editor 里操作。

### `export_from_ae.jsx` — 从 AE 导出最终 CSV

1. 在 Timeline 里用 Graph Editor 调整好 `DataCurve_drive` 的 Slider 曲线
2. 运行脚本 → 按 25 fps 逐帧导出，缺关键帧的帧位用**线性插值**补齐

产出：`ae/tang_drive_merged.csv`（列：`frame,time,drive`），后续所有视觉脚本都读这份文件。

### 版本库中的文件

| 文件 | 说明 |
|------|------|
| `import_to_ae.jsx` / `export_from_ae.jsx` | 曲线导入 / 导出脚本 |
| `tang_drive_merged.csv` | 最终驱动数据（约 10625 帧） |
| `value_denoise.txt` | 逐行数值，可作参考或手工平滑后的辅助数据 |

AE 工程文件（`*.aep`）仅保存在本地，已列入 `.gitignore`。

> **路径注意**：jsx 脚本里 CSV 路径目前写死为绝对路径，clone 后需改成你本地的路径。Python 脚本里的 `DRIVE_CSV`、`BACKGROUND` 等同理。

---

## image-edit/

### `drive-to-frames.py` — 驱动山林树线高度

用 `tang_drive_merged.csv` 的 `drive`（0~1）控制参考图中**树线（treeline）距底部的高度百分比**，逐帧输出 PNG。

算法要点：

1. 自动检测源图树线位置（亮度阈值）
2. **天空背景固定**：取源图顶部天空带拉满整屏，所有帧共用，避免天空闪烁
3. 每帧只贴山林带：树线变高 → 拉升山林；变矮 → 平移山林（底部裁切）
4. 顶部 `FEATHER` 像素羽化，软化天空与山林接缝

```bash
cd image-edit
python3 drive-to-frames.py
# 改 IMAGE_PATH / START_FRAME / END_FRAME / OUT_DIR
# → output/9001-10624/drive-frame-XXXX.png
```

树线检测相关旋钮（配置区）：

| 参数 | 作用 |
|------|------|
| `SKY_REF_TOP_DIV` | 天空参考取样区（顶部 1/N 行） |
| `FOREST_LUM_PERCENTILE` | 山林暗部亮度分位 |
| `TREELINE_THRESHOLD_BLEND` | 天空亮 vs 山林暗的阈值混合比 |
| `TREELINE_MARGIN` | 裁切线上移，保留树梢毛刺 |
| `FEATHER` | 山林顶边羽化高度（px） |

历史输出目录（生成产物，非脚本）：`waveOutput/`、`waveTreelineOutput/`、`wave-0-10624/` 等。

### `edit-image.mjs` — AI 改图（可选）

调用 FAL 图像编辑 API，按自然语言指令改图。详见 [`image-edit/GUIDE.md`](image-edit/GUIDE.md)。

```bash
node edit-image.mjs --image ../photo/window2.jpg --prompt "把天空换成黄昏"
```

---

## 常用参数对照

各脚本共享的约定：

| 项 | 值 |
|----|-----|
| 帧率 | 25 fps |
| 分辨率 | 1072 × 1920（竖屏） |
| 音频采样率（示波器） | 48000 Hz |
| 主驱动列 | `drive`（0 = 安静，1 = 最激烈） |
| 最终 CSV | `ae/tang_drive_merged.csv` |
| 参考背景 | `photo/window2.jpg` |

示波器几何（`oscilloscope.py` / `oscilloscope-video.py`）：

| 参数 | 参考值 | 含义 |
|------|--------|------|
| `WAVE_BASELINE` | 0.38 | 静音时波线高度（0=顶，1=底） |
| `VTRACE` | 0.8 | 波形最大振幅 |
| `WINDOW_MS` | 7 | 每帧横轴取的音频窗口（ms），越小线越密 |

透明渐隐（`oscilloscope.py`，波线处实 → 顶/底透明）：

| 参数 | 参考值 | 含义 |
|------|--------|------|
| `FADE_EDGE_FRAC_UP` | 0.35 | 上方从顶边向内参与渐变的比例 |
| `FADE_GAMMA_UP` | 1.2 | 上方渐变曲线幂次 |
| `FADE_EDGE_FRAC_DOWN` | 0.11 | 下方从底边向内参与渐变的比例 |
| `FADE_GAMMA_DOWN` | 4.0 | 下方渐变曲线幂次 |

顶边纯实天空见 `oscilloscope-high.py` 的 `FADE_EDGE_FRAC_UP`（含义不同，勿混用）。

drive 曲线与振幅详见上文「示波器 drive 曲线」表。

---

## 快速上手（最小路径）

前提：已将 `music-data/tang.wav` 与 `photo/window2.jpg` 放到本地对应目录。

```bash
# 1. 提取音频特征
cd music-data && python tang_drive.py

# 2. 在 AE 中运行 import_to_ae.jsx → 调曲线 → 运行 export_from_ae.jsx

# 3a. 快速看曲线对不对
python3 debug-curve-video.py

# 3b. 生成示波器预览视频
python3 oscilloscope-video.py

# 3c. 或：透明 PNG（顶边纯实天空变体）
python3 oscilloscope-high.py

# 3d. 或：透明 PNG → 叠背景
python3 oscilloscope.py
python3 blend-oscilloscope-bg.py

# 4. 生成树线动画帧
cd ../image-edit && python3 drive-to-frames.py
```

全片渲染前，务必先把 `START_FRAME` / `END_FRAME` 设成小范围试跑。

---

## 故障排查

| 现象 | 可能原因 |
|------|----------|
| `CSV 帧范围为空` | `START_FRAME` / `END_FRAME` 超出 CSV 行数 |
| `ffmpeg 编码失败` | 未安装 ffmpeg，或 stdin 管道中断 |
| jsx 找不到 CSV | 脚本内 `CSV_PATH` 仍为旧机器的绝对路径 |
| 示波器与音频不同步 | 确认 CSV、音频均为 25 fps；`tang_drive_merged.csv` 是否为最新 AE 导出 |
| 高潮不够炸 / 日常太跳 | 调 `MID_CEILING`、`PEAK_BOOST`、`DRIVE_GAIN_POW`（两示波器脚本同步改） |
| PNG 与 MP4 手感不一致 | 检查两脚本 drive / 波形参数是否相同 |
| 树线检测偏移 | 调 `TREELINE_THRESHOLD_BLEND`、`TREELINE_MARGIN`；换参考图后需重新检测 |
| `ModuleNotFoundError` | 按上文安装对应 Python 包 |
| `找不到 tang.wav` / 音频读取失败 | 将音频放到 `music-data/tang.wav`（该文件不随 Git 分发） |
| 叠背景 / 树线脚本报错找不到图 | 将参考图放到 `photo/`（如 `window2.jpg`） |

---

## 相关目录（本地 / 不提交 Git）

- `photo/` — 参考图、ComfyUI 出图素材
- `model/` — Blender / FBX 模型与贴图
- `pr/` — Premiere 剪辑工程与预览缓存
- `AIexpanding/` — ComfyUI 批量实验图
- `aioutput2/`、`aioutput3-peaks/` — ComfyUI / 峰值段批量出图（体积极大，勿提交）

`image-blaster/` 的脚本与源码在 Git 中；其 `worlds/*/output/` 与世界资源生成物在本地。

---

## 文档维护

对示波器 pipeline、drive 曲线、AE 工作流、`.gitignore` 或目录结构做**较大改动**时，请同步更新本 README。
