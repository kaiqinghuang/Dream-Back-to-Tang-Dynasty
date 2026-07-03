"""
debug-curve-video.py —— 把 tang_drive.csv 里某一列逐帧画成"白底黑线"视频, 配上歌, 用来 debug 曲线手感。

每帧: 1072x1920 白底, 一根黑色水平线, 线的高度 = 该帧数值(0=贴底, 1=到顶)。
线随你选的那列数据上下跳。混进 tang.wav, 直接听着歌看线动, 判断对不对味。

直接运行:  python3 debug-curve-video.py
改下面【配置区】选列 / 帧范围 / 线粗。
依赖: numpy + 系统 ffmpeg
"""
import os
import csv
import subprocess
import numpy as np

# ==================== 配置区 ====================
CSV_PATH   = "/Users/hhh/Documents/homework/works/valueInAI/ae/tang_drive_merged.csv"   # 数据 csv
COLUMN     = "drive"             # 画哪一列: feel / drive / loud / bright / move / floor ...
AUDIO      = "tang.wav"         # 混进去的音轨; 设 None 则不加音
FPS        = 25
WIDTH      = 1072
HEIGHT     = 1920
LINE_PX    = 6                  # 黑线粗细(像素)
START_FRAME = 0                 # 起始帧(含)
END_FRAME   = None              # 结尾帧(含); None = 到最后一帧
OUT        = None               # 输出文件; None = debug_<列名>.mp4
# ===============================================

HERE = os.path.dirname(os.path.abspath(__file__))
def resolve(p):
    return p if (p is None or os.path.isabs(p)) else os.path.join(HERE, p)


def main():
    csv_path = resolve(CSV_PATH)
    audio = resolve(AUDIO) if AUDIO else None
    out = resolve(OUT or f"debug_{COLUMN}.mp4")

    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    end = len(rows) - 1 if END_FRAME is None else END_FRAME
    rows = rows[START_FRAME:end + 1]
    vals = np.array([float(r[COLUMN]) for r in rows])
    vals = np.clip(vals, 0.0, 1.0)
    n = len(vals)
    print(f"列 '{COLUMN}'  帧 {START_FRAME}~{end}  共 {n} 帧  @ {FPS}fps  ({n/FPS:.1f}s)")
    print(f"该列范围: 最小{vals.min():.3f} 最大{vals.max():.3f} 均值{vals.mean():.3f}")

    # ffmpeg: 从 stdin 收灰度 rawvideo, (可选)再加音轨, 编码成 mp4
    vin = ["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-"]
    if audio:
        cmd = (["ffmpeg", "-y", *vin, "-i", audio,
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"])
    else:
        cmd = ["ffmpeg", "-y", *vin]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast", out]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    white = np.full((HEIGHT, WIDTH), 255, np.uint8)
    half = max(1, LINE_PX // 2)
    for i, v in enumerate(vals):
        frame = white.copy()
        y = int(round((1.0 - v) * (HEIGHT - 1)))        # 0→底部, 1→顶部
        y0, y1 = max(0, y - half), min(HEIGHT, y + half + 1)
        frame[y0:y1, :] = 0                             # 黑线
        proc.stdin.write(frame.tobytes())
        if i % 1000 == 0:
            print(f"  写入 {i}/{n} 帧...", flush=True)

    proc.stdin.close()
    proc.wait()
    print(f"完成 → {out}")


if __name__ == "__main__":
    main()
