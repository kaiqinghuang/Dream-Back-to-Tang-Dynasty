"""
oscilloscope.py —— 传统 YT 示波器视频：每帧 = 该帧对应 40ms 原始波形，25fps 与 tang.wav 对齐。

可选融入 tang_drive_merged.csv 里手调的 drive：
  none      纯传统示波器（drive 不参与）
  gain      drive 控制垂直振幅倍率（推荐：手调高潮更炸、安静更收）
  thickness drive 同时影响线粗（振幅仍用 gain 逻辑）

直接运行:  python3 oscilloscope.py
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
SR         = 48000          # 分析采样率（与 tang.wav 192k 无关，重采样即可）

# 示波器外观
BG_COLOR   = (0, 0, 0)      # 传统黑底
LINE_COLOR = (0, 255, 120)  # 磷光绿；可改 (255, 255, 255) 白线
LINE_PX    = 3              # 基础线粗
CENTER_LINE = True          #  faint 中心参考线
CENTER_COLOR = (30, 30, 30)

# 波形占屏幕高度比例（0.5 = 波峰到中心占半屏）
VTRACE     = 0.42

# drive 融合
DRIVE_MODE = "gain"         # none | gain | thickness
DRIVE_FLOOR = 0.08          # drive=0 时仍保留的最低振幅比例
DRIVE_LINE_BOOST = 4        # thickness 模式：线粗 += drive * 此值

START_FRAME = 0
END_FRAME   = None          # None = 到 CSV / 音频较短者
OUT         = None          # None → tang_oscilloscope_<mode>.mp4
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
    """wave: 0~1 已归一化振幅; drive_v: 0~1"""
    img = Image.new("RGB", (width, height), BG_COLOR)
    draw = ImageDraw.Draw(img)

    if CENTER_LINE:
        cy = height // 2
        draw.line([(0, cy), (width, cy)], fill=CENTER_COLOR, width=1)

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
    cy = height // 2
    amp = int(height * vtrace * 0.5 * scale)

    ys = (cy - norm * amp).astype(np.float64)
    xs = np.arange(width, dtype=np.float64)

    pts = list(zip(xs.tolist(), ys.tolist()))
    if len(pts) >= 2:
        draw.line(pts, fill=LINE_COLOR, width=thick)

    return np.asarray(img, dtype=np.uint8)


def main():
    audio_path = resolve(AUDIO)
    csv_path = resolve(DRIVE_CSV)
    out = resolve(OUT or f"tang_oscilloscope_{DRIVE_MODE}.mp4")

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
    print(f"drive 列 '{DRIVE_COL}'  mode={DRIVE_MODE}  floor={DRIVE_FLOOR}")

    # ffmpeg: raw rgb24 + 音轨（按 START_FRAME 裁切对齐）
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

    for i in range(n):
        fi = START_FRAME + i
        s0 = int(fi * SR / FPS)
        s1 = int((fi + 1) * SR / FPS)
        chunk = y[s0:s1]
        wave = resample_chunk(chunk, WIDTH)
        frame = draw_frame(
            wave, drive[i], WIDTH, HEIGHT, VTRACE, LINE_PX,
            DRIVE_MODE, DRIVE_FLOOR, DRIVE_LINE_BOOST,
        )
        proc.stdin.write(frame.tobytes())
        if i % 500 == 0:
            print(f"  写入 {i}/{n} ...", flush=True)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg 失败 exit={rc}")
    print(f"完成 → {out}")


if __name__ == "__main__":
    main()
