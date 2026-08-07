"""
oscilloscope.py —— 传统 YT 示波器，25fps 与 tang.wav 对齐。

输出带 Alpha 透明通道：
  png        每帧一张 PNG（推荐，直接进 AE / PR 合成）
  mov_alpha  ProRes 4444 透明视频（单文件）

填充规则：
  波线上方 (200,231,245)，顶边纯实 → 越靠近波线越透明
  波线下方 (170,201,185)，向下透明度渐减，到底全透明
  波线本身不透明

依赖: pip install numpy pillow soundfile
      png 模式无需 ffmpeg；mov_alpha 需要 ffmpeg
"""
import csv
import os
import subprocess

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw

# ==================== 配置区 ====================
AUDIO      = "tang.wav"
DRIVE_CSV  = "/Users/hhh/Documents/homework/works/valueInAI/ae/tang_drive_merged.csv"
DRIVE_COL  = "drive"

FPS        = 25
WIDTH      = 1072
HEIGHT     = 1920
SR         = 48000

# 示波器外观
SKY_COLOR    = (200, 231, 245)   # 波线上方
FILL_COLOR   = (170, 201, 185)   # 波线下方
LINE_COLOR   = (170, 201, 185)   # 波线（不透明）
LINE_PX      = 3

# 天空：顶边往下 FADE_EDGE_FRAC_UP 比例纯实，剩余部分渐隐到波线
# FADE_EDGE_FRAC_UP = 0.9 → 上方 90% 纯实，下方 10% 参与渐变
# FADE_GAMMA_UP = 1.0 → 渐隐区均匀线性；≠1 则曲线弯曲
FADE_EDGE_FRAC_UP   = 0.50
FADE_GAMMA_UP       = 1.0
FADE_EDGE_FRAC_DOWN = 0.01   # 波线下方（山林）
FADE_GAMMA_DOWN     = 10.0

VTRACE        = 0.80
WAVE_BASELINE = 0.41            # 静音波线高度(0=顶 1=底)

WINDOW_MS  = 7

DRIVE_MODE       = "gain"
DRIVE_FLOOR      = 0.005
DRIVE_LINE_BOOST = 4

# --- drive 动态范围（压低日常、突出高潮）---
# linear = 旧版线性；curve = 推荐（与 oscilloscope-video.py 一致）
DRIVE_MAP_MODE = "curve"
DRIVE_GAIN_POW = 1.61
MID_CEILING    = 0.61

PEAK_THRESH    = 0.9
PEAK_BOOST     = 0.47
PEAK_POW       = 1.0

# --- 波形归一化 ---
WAVE_NORM_MODE = "peak"
WAVE_NORM_SOFT = 0.32             # 仅 soft 模式生效

# 输出：png = 逐帧 PNG 目录；mov_alpha = 透明 ProRes MOV
OUTPUT       = "png"
OUT_DIR      = "oscilloscope_peak/png/9134-9260"              # png 模式目录；None → oscilloscope_png/
OUT          = None              # mov_alpha 文件；None → tang_oscilloscope_alpha.mov

START_FRAME = 9134
END_FRAME   = 9260
# ===============================================

HERE = os.path.dirname(os.path.abspath(__file__))


def resolve(p):
    return p if (p is None or os.path.isabs(p)) else os.path.join(HERE, p)


def load_drive(csv_path, col, start, end):
    with open(csv_path, newline="") as f:
        rows = list(csv.DictReader(f))
    if end is None:
        end = len(rows) - 1
    rows = rows[start : end + 1]
    if not rows:
        raise SystemExit("CSV 帧范围为空")
    if col not in rows[0]:
        raise SystemExit(f"CSV 无列 {col!r}，现有: {list(rows[0].keys())}")
    vals = np.array([float(r[col]) for r in rows], dtype=np.float64)
    return np.clip(vals, 0.0, 1.0)


def resample_chunk(chunk, width):
    if len(chunk) < 2:
        return np.zeros(width, dtype=np.float64)
    xi = np.linspace(0, len(chunk) - 1, width)
    return np.interp(xi, np.arange(len(chunk)), chunk)


def drive_to_scale(d):
    """drive 0~1 → 振幅倍率；curve 模式压低中段、强化 PEAK_THRESH 以上"""
    d = float(np.clip(d, 0.0, 1.0))
    if DRIVE_MAP_MODE == "linear":
        gain = d
    elif DRIVE_MAP_MODE == "curve":
        if d < PEAK_THRESH:
            t = (d / PEAK_THRESH) ** DRIVE_GAIN_POW if PEAK_THRESH > 0 else 0.0
            gain = MID_CEILING * t
        else:
            u = ((d - PEAK_THRESH) / max(1.0 - PEAK_THRESH, 1e-9)) ** PEAK_POW
            top = 1.0 + PEAK_BOOST
            gain = MID_CEILING + (top - MID_CEILING) * u
    else:
        raise ValueError(f"未知 DRIVE_MAP_MODE: {DRIVE_MAP_MODE}")
    return DRIVE_FLOOR + (1.0 - DRIVE_FLOOR) * gain


def normalize_wave(wave, global_peak):
    peak = float(np.max(np.abs(wave)))
    if WAVE_NORM_MODE == "peak":
        denom = max(peak, 1e-9)
    elif WAVE_NORM_MODE == "global":
        denom = max(global_peak, 1e-9)
    elif WAVE_NORM_MODE == "soft":
        denom = max(peak, global_peak * WAVE_NORM_SOFT, 1e-9)
    else:
        raise ValueError(f"未知 WAVE_NORM_MODE: {WAVE_NORM_MODE}")
    return wave / denom


def fade_alpha_from_top(progress, solid_frac, gamma):
    """progress: 0=波线(全透明) → 1=顶边(不透明)
    solid_frac=0.9 → 从上往下 90% 纯实，最靠近波线的 10% 渐隐"""
    progress = np.clip(progress, 0.0, 1.0)
    fade_end = 1.0 - solid_frac          # 渐隐区上界（progress 低于此开始.fade）
    solid = progress >= fade_end
    u = np.clip(progress / max(fade_end, 1e-9), 0.0, 1.0)
    return np.where(solid, 1.0, u ** gamma)


def fade_alpha_from_bottom(progress, edge_frac, gamma):
    """progress: 0=底边(全透明) → 1=波线(不透明)"""
    progress = np.clip(progress, 0.0, 1.0)
    fade_start = max(1.0 - edge_frac, 0.0)
    if fade_start < 1e-9:
        return progress ** gamma
    outer = progress <= fade_start
    u = np.clip(progress / fade_start, 0.0, 1.0)
    return np.where(outer, u ** gamma, 1.0)


def draw_frame(wave, drive_v, width, height, vtrace, line_px, mode, floor, line_boost, global_peak):
    """返回 RGBA uint8 (H, W, 4)"""
    if mode == "none":
        scale = 1.0
        thick = line_px
    elif mode == "gain":
        scale = drive_to_scale(drive_v)
        thick = line_px
    elif mode == "thickness":
        scale = drive_to_scale(drive_v)
        thick = max(1, int(round(line_px + drive_v * line_boost)))
    else:
        raise ValueError(f"未知 DRIVE_MODE: {mode}")

    norm = normalize_wave(wave, global_peak)
    baseline_y = height * WAVE_BASELINE
    amp = height * vtrace * 0.5 * scale
    ys = np.clip(baseline_y - norm * amp, 0, height - 1).astype(np.float64)

    y_grid = np.arange(height, dtype=np.float64)[:, None]
    wave_y = np.clip(ys[None, :], 1.0, height - 2.0)
    sky_mask = y_grid < wave_y

    below_len = np.maximum((height - 1) - wave_y, 1.0)
    sky_prog_from_top = 1.0 - y_grid / wave_y
    fill_prog = ((height - 1) - y_grid) / below_len
    sky_alpha = fade_alpha_from_top(sky_prog_from_top, FADE_EDGE_FRAC_UP, FADE_GAMMA_UP)
    fill_alpha = fade_alpha_from_bottom(fill_prog, FADE_EDGE_FRAC_DOWN, FADE_GAMMA_DOWN)
    alpha = np.where(sky_mask, sky_alpha, fill_alpha)

    sky = np.array(SKY_COLOR, dtype=np.uint8)
    fill = np.array(FILL_COLOR, dtype=np.uint8)
    rgb = np.where(sky_mask[..., None], sky, fill)

    frame = np.zeros((height, width, 4), dtype=np.uint8)
    frame[:, :, :3] = rgb
    frame[:, :, 3] = (alpha * 255.0).astype(np.uint8)

    img = Image.fromarray(frame, "RGBA")
    draw = ImageDraw.Draw(img)
    xs = np.arange(width, dtype=np.float64)
    pts = list(zip(xs.tolist(), ys.tolist()))
    if len(pts) >= 2:
        draw.line(pts, fill=(*LINE_COLOR, 255), width=thick)

    return np.asarray(img, dtype=np.uint8)


def main():
    audio_path = resolve(AUDIO)
    csv_path = resolve(DRIVE_CSV)

    drive = load_drive(csv_path, DRIVE_COL, START_FRAME, END_FRAME)
    n_csv = len(drive)

    print(f"加载音频 {audio_path}  → sr={SR} ...")
    y, sr_in = sf.read(audio_path, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr_in != SR:
        n_out = int(round(len(y) * SR / sr_in))
        y = np.interp(
            np.linspace(0, len(y) - 1, n_out),
            np.arange(len(y), dtype=np.float64),
            y.astype(np.float64),
        ).astype(np.float32)
    n_audio = int(np.floor(len(y) / SR * FPS))
    n = min(n_csv, n_audio)
    drive = drive[:n]
    print(f"帧 {START_FRAME}~{START_FRAME + n - 1}  共 {n} 帧 @ {FPS}fps ({n / FPS:.1f}s)")
    print(f"输出 {OUTPUT}  drive={DRIVE_MODE}  map={DRIVE_MAP_MODE}  norm={WAVE_NORM_MODE}  window={WINDOW_MS}ms")

    window_samples = max(2, int(round(WINDOW_MS / 1000.0 * SR)))
    global_peak = float(np.max(np.abs(y)))
    proc = None

    if OUTPUT == "png":
        out_dir = resolve(OUT_DIR or "oscilloscope_png")
        os.makedirs(out_dir, exist_ok=True)
        print(f"PNG 目录 → {out_dir}")
    elif OUTPUT == "mov_alpha":
        out = resolve(OUT or "tang_oscilloscope_alpha.mov")
        vin = [
            "-f", "rawvideo", "-pix_fmt", "rgba",
            "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        ]
        cmd = [
            "ffmpeg", "-y", *vin,
            "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
            out,
        ]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        print(f"透明 MOV → {out}")
    else:
        raise SystemExit(f"未知 OUTPUT: {OUTPUT!r}，用 png 或 mov_alpha")

    for i in range(n):
        fi = START_FRAME + i
        end_sample = int((fi + 1) * SR / FPS)
        start_sample = max(0, end_sample - window_samples)
        chunk = y[start_sample:end_sample]
        wave = resample_chunk(chunk, WIDTH)
        frame = draw_frame(
            wave, drive[i], WIDTH, HEIGHT, VTRACE, LINE_PX,
            DRIVE_MODE, DRIVE_FLOOR, DRIVE_LINE_BOOST, global_peak,
        )
        if OUTPUT == "png":
            path = os.path.join(out_dir, f"frame_{fi:06d}.png")
            Image.fromarray(frame, "RGBA").save(path, compress_level=3)
        else:
            proc.stdin.write(frame.tobytes())
        if i % 500 == 0:
            print(f"  写入 {i}/{n} ...", flush=True)

    if proc is not None:
        proc.stdin.close()
        if proc.wait() != 0:
            raise SystemExit("ffmpeg 编码失败")
        print(f"完成 → {out}")
    else:
        print(f"完成 → {out_dir}  ({n} 张 PNG)")


if __name__ == "__main__":
    main()
