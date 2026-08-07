"""
blend-oscilloscope-bg.py —— 把 oscilloscope_png 逐帧叠到 window2.jpg 上。

示波器 PNG 在上层，整体不透明度 OVERLAY_OPACITY（默认 0.85）；
下层 PNG 自带的 Alpha 仍生效（透明处露出背景）。

直接运行:  python3 blend-oscilloscope-bg.py
依赖: pip install pillow
"""
import os

from PIL import Image

# ==================== 配置区 ====================
OVERLAY_DIR = "oscilloscope_peak/png/9134-9260"   # oscilloscope.py 输出的 PNG 目录
BACKGROUND  = "/Users/hhh/Documents/homework/works/valueInAI/photo/window2long.jpg"
OUT_DIR     = "oscilloscope_peak/composited/9134-9260"   # 混合结果输出目录

OVERLAY_OPACITY = 0.94            # 上层整体透明度(0=全透 1=不透明)

START_FRAME = None                # 起始帧号；None = 从最小帧
END_FRAME   = None                # 结尾帧号；None = 到最大帧
SAVE_FORMAT = "png"               # png | jpg
JPG_QUALITY = 95
# ===============================================   

HERE = os.path.dirname(os.path.abspath(__file__))


def resolve(p):
    return p if os.path.isabs(p) else os.path.join(HERE, p)


def parse_frame_num(name):
    stem, _ = os.path.splitext(name)
    if stem.startswith("frame_"):
        try:
            return int(stem.split("_", 1)[1])
        except ValueError:
            return None
    return None


def load_background(path, size):
    bg = Image.open(path).convert("RGBA")
    if bg.size != size:
        bg = bg.resize(size, Image.Resampling.LANCZOS)
    return bg


def composite(bg, overlay, opacity):
    """overlay 盖在 bg 上，整体乘以 opacity"""
    fg = overlay.convert("RGBA")
    if opacity < 1.0:
        r, g, b, a = fg.split()
        a = a.point(lambda v: int(v * opacity))
        fg = Image.merge("RGBA", (r, g, b, a))
    out = bg.copy()
    out.alpha_composite(fg)
    return out


def main():
    overlay_dir = resolve(OVERLAY_DIR)
    bg_path = resolve(BACKGROUND)
    out_dir = resolve(OUT_DIR)

    if not os.path.isdir(overlay_dir):
        raise SystemExit(f"找不到 PNG 目录: {overlay_dir}")
    if not os.path.isfile(bg_path):
        raise SystemExit(f"找不到背景图: {bg_path}")

    names = sorted(f for f in os.listdir(overlay_dir) if f.lower().endswith(".png"))
    if not names:
        raise SystemExit(f"{overlay_dir} 里没有 PNG")

    frames = []
    for name in names:
        n = parse_frame_num(name)
        if n is None:
            continue
        if START_FRAME is not None and n < START_FRAME:
            continue
        if END_FRAME is not None and n > END_FRAME:
            continue
        frames.append((n, name))

    if not frames:
        raise SystemExit("帧范围为空，检查 START_FRAME / END_FRAME")

    os.makedirs(out_dir, exist_ok=True)

    sample = Image.open(os.path.join(overlay_dir, frames[0][1]))
    bg = load_background(bg_path, sample.size)
    print(f"背景 {bg_path}  {bg.size[0]}x{bg.size[1]}")
    print(f"上层 {overlay_dir}  opacity={OVERLAY_OPACITY}")
    print(f"帧 {frames[0][0]}~{frames[-1][0]}  共 {len(frames)} 张 → {out_dir}")

    ext = ".jpg" if SAVE_FORMAT.lower() == "jpg" else ".png"
    save_kw = {"quality": JPG_QUALITY, "subsampling": 0} if ext == ".jpg" else {}

    for i, (n, name) in enumerate(frames):
        overlay = Image.open(os.path.join(overlay_dir, name))
        if overlay.size != bg.size:
            overlay = overlay.resize(bg.size, Image.Resampling.LANCZOS)
        out = composite(bg, overlay, OVERLAY_OPACITY)
        out_path = os.path.join(out_dir, f"frame_{n:06d}{ext}")
        if ext == ".jpg":
            out.convert("RGB").save(out_path, **save_kw)
        else:
            out.save(out_path)
        if i % 500 == 0:
            print(f"  {i}/{len(frames)} ...", flush=True)

    print(f"完成 → {out_dir}  ({len(frames)} 张)")


if __name__ == "__main__":
    main()
