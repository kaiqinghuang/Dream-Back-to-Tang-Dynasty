"""
oscilloscope test.py —— 示波器测试版：高潮冲顶时波线/下方快速变色。

默认波线及下方保持 (170,201,185)。
仅当波线冲入画布顶部 GRAD_TOP_FRAC 区域时，按波线高度快速渐变为 (143,135,116)。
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
FILL_COLOR     = (170, 201, 185)   # 默认：波线及下方
FILL_COLOR_TOP = (212, 202, 180)   # 岩石乳白（冲进顶区后的目标色）
LINE_PX        = 3

# 高潮变色：波线 y 高于此线（更靠顶）时开始混色
#   GRAD_ZONE_FRAC=0.35 → 波线进入画面上方 35% 即触发
#   GRAD_SHARPNESS 越小变色越快、越明显（推荐 0.3~0.6；勿用超大值！）
#   GRAD_AMOUNT 混色强度 0~1
GRAD_ZONE_FRAC = 0.3
GRAD_SHARPNESS = 0.4
GRAD_AMOUNT    = 1.0

# 透明渐隐（波线处 alpha=1，顶/底 alpha=0）— 上方 / 下方分开调
# FADE_EDGE_FRAC_*: 该侧总高度里，从顶/底边向内参与渐变的比例
# FADE_GAMMA_*: 渐变曲线幂次，>1 半透区往波线收拢
FADE_EDGE_FRAC_UP   = 0.35   # 波线上方（天空）
FADE_GAMMA_UP       = 1.2
FADE_EDGE_FRAC_DOWN = 0.07   # 波线下方（山林）
FADE_GAMMA_DOWN     = 1.8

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
PEAK_BOOST     = 0.37
PEAK_POW       = 1.0

# --- 波形归一化 ---
WAVE_NORM_MODE = "peak"
WAVE_NORM_SOFT = 0.32             # 仅 soft 模式生效

# 输出：png = 逐帧 PNG 目录；mov_alpha = 透明 ProRes MOV
OUTPUT       = "png"
OUT_DIR      = "oscilloscope_png_test/3801-4200"
OUT          = None              # mov_alpha 文件；None → tang_oscilloscope_alpha.mov

START_FRAME = 3801
END_FRAME   = 4200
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


def fade_alpha(progress, edge_frac, gamma):
    """progress: 0=顶/底边(全透明) → 1=波线(不透明)"""
    progress = np.clip(progress, 0.0, 1.0)
    fade_start = max(1.0 - edge_frac, 0.0)
    if fade_start < 1e-9:
        return progress ** gamma
    outer = progress <= fade_start
    u = np.clip(progress / fade_start, 0.0, 1.0)
    return np.where(outer, u ** gamma, 1.0)


def fill_color_for_wave_y(wave_y, height):
    """波线未进顶区 → 纯 FILL_COLOR；冲进顶区后按深入程度混 FILL_COLOR_TOP"""
    zone_y = height * GRAD_ZONE_FRAC
    a = np.array(FILL_COLOR, dtype=np.float64)
    b = np.array(FILL_COLOR_TOP, dtype=np.float64)
    # penetration: 0=刚触碰顶区边界，1=冲到画布最顶
    penetration = np.clip((zone_y - wave_y) / max(zone_y, 1.0), 0.0, 1.0)
    u = (penetration ** GRAD_SHARPNESS) * GRAD_AMOUNT
    return ((1.0 - u)[..., None] * a + u[..., None] * b).astype(np.uint8)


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
    sky_prog = y_grid / wave_y
    fill_prog = ((height - 1) - y_grid) / below_len
    sky_alpha = fade_alpha(sky_prog, FADE_EDGE_FRAC_UP, FADE_GAMMA_UP)
    fill_alpha = fade_alpha(fill_prog, FADE_EDGE_FRAC_DOWN, FADE_GAMMA_DOWN)
    alpha = np.where(sky_mask, sky_alpha, fill_alpha)

    sky = np.array(SKY_COLOR, dtype=np.uint8)
    col_rgb = fill_color_for_wave_y(wave_y[0], height)[None, :, :]
    rgb = np.where(sky_mask[..., None], sky, col_rgb)

    frame = np.zeros((height, width, 4), dtype=np.uint8)
    frame[:, :, :3] = rgb
    frame[:, :, 3] = (alpha * 255.0).astype(np.uint8)

    img = Image.fromarray(frame, "RGBA")
    draw = ImageDraw.Draw(img)
    xs = np.arange(width, dtype=np.float64)
    pts = list(zip(xs.tolist(), ys.tolist()))
    col_line = fill_color_for_wave_y(ys, height)
    if len(pts) >= 2:
        for i in range(len(pts) - 1):
            c = tuple(col_line[i].tolist())
            draw.line([pts[i], pts[i + 1]], fill=(*c, 255), width=thick)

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
