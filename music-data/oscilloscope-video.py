"""
oscilloscope-video.py —— 纯色填充示波器，直接输出带音轨的 MP4（25fps）。

波线上方 (200,231,245)，波线下方 (170,201,185)，无透明通道、无渐变。

直接运行:  python3 oscilloscope-video.py
改下面【配置区】；先小范围 START/END_FRAME 试效果再跑全片。
依赖: pip install numpy pillow soundfile
      系统 ffmpeg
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
SKY_COLOR  = (200, 231, 245)   # 波线上方
FILL_COLOR = (170, 201, 185)   # 波线下方
LINE_COLOR = (170, 201, 185)   # 波线
LINE_PX    = 3

VTRACE        = 0.8
WAVE_BASELINE = 0.38            # 静音波线高度(0=顶 1=底)

WINDOW_MS = 7

DRIVE_MODE       = "gain"         # none | gain | thickness
DRIVE_FLOOR      = 0.02
DRIVE_LINE_BOOST = 4

START_FRAME = 0
END_FRAME   = None              # None = 到 CSV / 音频较短者
OUT         = None              # None → tang_oscilloscope_video.mp4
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


def draw_frame(wave, drive_v, width, height, vtrace, line_px, mode, floor, line_boost):
    """返回 RGB uint8 (H, W, 3)"""
    if mode == "none":
        scale = 1.0
        thick = line_px
    elif mode == "gain":
        scale = floor + (1.0 - floor) * drive_v
        thick = line_px
    elif mode == "thickness":
        scale = floor + (1.0 - floor) * drive_v
        thick = max(1, int(round(line_px + drive_v * line_boost)))
    else:
        raise ValueError(f"未知 DRIVE_MODE: {mode}")

    peak = max(float(np.max(np.abs(wave))), 1e-9)
    norm = wave / peak
    baseline_y = height * WAVE_BASELINE
    amp = height * vtrace * 0.5 * scale
    ys = np.clip(baseline_y - norm * amp, 0, height - 1).astype(np.float64)

    y_grid = np.arange(height, dtype=np.float64)[:, None]
    wave_y = ys[None, :]
    sky_mask = y_grid < wave_y

    sky = np.array(SKY_COLOR, dtype=np.uint8)
    fill = np.array(FILL_COLOR, dtype=np.uint8)
    frame = np.where(sky_mask[..., None], sky, fill)

    img = Image.fromarray(frame.astype(np.uint8))
    draw = ImageDraw.Draw(img)
    xs = np.arange(width, dtype=np.float64)
    pts = list(zip(xs.tolist(), ys.tolist()))
    if len(pts) >= 2:
        draw.line(pts, fill=LINE_COLOR, width=thick)

    return np.asarray(img, dtype=np.uint8)


def main():
    audio_path = resolve(AUDIO)
    csv_path = resolve(DRIVE_CSV)
    out = resolve(OUT or "tang_oscilloscope_video.mp4")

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
    print(f"输出 MP4 → {out}")
    print(f"drive={DRIVE_MODE}  window={WINDOW_MS}ms")

    vin = [
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
    ]
    ss = START_FRAME / FPS
    cmd = [
        "ffmpeg", "-y", *vin,
        "-ss", f"{ss:.4f}", "-i", audio_path,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast",
        "-c:a", "aac", "-shortest",
        out,
    ]
    proc = subprocess.Popen(
        cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    window_samples = max(2, int(round(WINDOW_MS / 1000.0 * SR)))

    for i in range(n):
        fi = START_FRAME + i
        end_sample = int((fi + 1) * SR / FPS)
        start_sample = max(0, end_sample - window_samples)
        chunk = y[start_sample:end_sample]
        wave = resample_chunk(chunk, WIDTH)
        frame = draw_frame(
            wave, drive[i], WIDTH, HEIGHT, VTRACE, LINE_PX,
            DRIVE_MODE, DRIVE_FLOOR, DRIVE_LINE_BOOST,
        )
        proc.stdin.write(frame.tobytes())
        if i % 500 == 0:
            print(f"  写入 {i}/{n} ...", flush=True)

    proc.stdin.close()
    if proc.wait() != 0:
        raise SystemExit("ffmpeg 编码失败")
    print(f"完成 → {out}")


if __name__ == "__main__":
    main()
