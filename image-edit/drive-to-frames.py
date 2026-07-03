"""
drive-to-frames.py —— 用 tang_drive_merged.csv 的 drive 数据驱动 treeline 高度, 逐帧出图。

按文件夹内图片文件名排序, 从上到下依次处理: 第 1 张图 → 第 1 条 drive, 第 2 张 → 第 2 条, ...
直接运行即可:  python3 drive-to-frames.py
要改什么(输入文件夹 / 输出路径 / CSV 起始帧)直接改下面【手动配置区】。

映射:  目标 treeline 高度% = drive(0~1) × 100   (距底部)
天空背景: 每张参考图各自检测树线, 其"天空拉满"状态作为该帧固定背景(不随 drive 变化)。
每帧只把山林贴到这个固定天空上, 在 treeline 处相接:
  treeline 往上(目标 >= 源高度, 山丘变高) → 山林带 resize 拉升后贴上
  treeline 往下(目标 <  源高度, 山丘变矮) → 山林带原生比例平移后贴上(超出底部裁掉)
依赖: pip install pillow numpy
"""
import os
import csv
import numpy as np
from PIL import Image

# ==================== 手动配置区(改这里) ====================
IMAGE_DIR   = "/Users/hhh/Desktop/output"   # 输入: 按文件名排序后依次逐帧处理
OUT_DIR     = "/Users/hhh/Desktop/xiu"  # 输出目录
DRIVE_CSV   = "/Users/hhh/Documents/homework/works/valueInAI/ae/tang_drive_merged.csv"  # drive 数据 csv
START_FRAME = 0          # 文件夹里第 1 张图对应 csv 的第几帧 (frame 列); 第 2 张 = START_FRAME+1, ...
DATA_COLUMN = "drive"    # 用哪一列驱动 treeline

# --- 天空 / 山林树线检测阈值 ---
# 算法: 每行平均亮度 lum; 从上往下找首个 lum < threshold 的行作为树线 crest
#   sky = 图像顶部若干行的亮度中位数(代表天空)
#   lo  = 全图行亮度的低分位(代表山林暗部)
#   threshold = sky * (1 - TREELINE_THRESHOLD_BLEND) + lo * TREELINE_THRESHOLD_BLEND
SKY_REF_TOP_DIV          = 20    # 天空参考区 = 顶部 1/N 行(20 → 顶 5%); 调大=取样区更窄
FOREST_LUM_PERCENTILE    = 20    # 山林暗部参考 = 全图亮度的 N 分位(0~100); 调大=暗部参考更亮
TREELINE_THRESHOLD_BLEND = 0.5   # 树线阈值混合比(0~1): 0=纯天空亮度(树线偏低/天空多), 1=纯暗部(树线偏高/山林多), 0.5=二者中点

TREELINE_MARGIN = 50     # 裁切线在检测树线之上抬高的像素: 把树梢毛刺并入山林(调大=保留更多毛刺)
FEATHER         = 100    # 山林带顶部羽化高度(px): 顶边淡入天空, 软化接缝(调大=过渡更柔)
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
# ===========================================================

HERE = os.path.dirname(os.path.abspath(__file__))
def resolve(p):
    return p if os.path.isabs(p) else os.path.join(HERE, p)


def list_images(image_dir):
    paths = []
    for name in sorted(os.listdir(image_dir)):
        if name.lower().endswith(IMAGE_EXTS):
            paths.append(os.path.join(image_dir, name))
    return paths


def detect_crest(arr):
    """源图树线: 每行平均亮度, 天空亮森林暗, 从上往下首次跌破阈值的行。"""
    H = arr.shape[0]
    lum = arr.mean(axis=2).mean(axis=1)
    sky = np.median(lum[:max(3, H // SKY_REF_TOP_DIV)])
    lo = np.percentile(lum, FOREST_LUM_PERCENTILE)
    threshold = sky * (1 - TREELINE_THRESHOLD_BLEND) + lo * TREELINE_THRESHOLD_BLEND
    below = np.where(lum < threshold)[0]
    return int(below[0]) if len(below) else H // 2


def target_row(H, pct):
    return max(1, min(H - 1, round(H * (1 - pct / 100.0))))


def full_sky_background(img, cut):
    """天空拉满状态: 纯天空带 [0:cut] 拉升到整屏, 作为该帧固定背景。"""
    W, H = img.width, img.height
    return img.crop((0, 0, W, cut)).resize((W, H), Image.LANCZOS)


def feather_mask(size, feather):
    """山林带的透明度遮罩: 顶部 feather 行从全透明(0)渐变到不透明(255), 其余全不透明。"""
    bw, bh = size
    alpha = np.full((bh, bw), 255, np.uint8)
    n = min(feather, bh)
    if n > 0:
        alpha[:n] = np.linspace(0, 255, n, dtype=np.uint8)[:, None]
    return Image.fromarray(alpha, "L")


def prepare_image(image_path):
    """加载参考图并预计算树线、裁切线与固定天空背景。"""
    img = Image.open(image_path).convert("RGB")
    arr = np.asarray(img).astype(int)
    crest = detect_crest(arr)
    cut = max(0, crest - TREELINE_MARGIN)
    src_pct = (img.height - crest) / img.height * 100
    background = full_sky_background(img, cut)
    return img, crest, cut, src_pct, background


def render_frame(img, crest, cut, src_pct, pct, background):
    """把山林带(含树梢毛刺)贴到固定天空背景上。"""
    W, H = img.width, img.height
    T = target_row(H, pct)
    margin = crest - cut
    band = img.crop((0, cut, W, H))
    if pct >= src_pct:
        s = (H - T) / (H - crest)
        band = band.resize((W, round((H - T) + margin * s)), Image.LANCZOS)
        y = T - round(margin * s)
    else:
        y = T - margin
    out = background.copy()
    out.paste(band, (0, y), feather_mask(band.size, FEATHER))
    return out


def main():
    image_dir = resolve(IMAGE_DIR)
    csv_path = resolve(DRIVE_CSV)
    out_dir = resolve(OUT_DIR)

    image_paths = list_images(image_dir)
    if not image_paths:
        raise SystemExit(f"输入文件夹为空: {image_dir}")

    with open(csv_path) as f:
        all_rows = list(csv.DictReader(f))
    drive_by_frame = {int(r["frame"]): float(r[DATA_COLUMN]) for r in all_rows}

    os.makedirs(out_dir, exist_ok=True)
    print(f"输入 {image_dir}  共 {len(image_paths)} 张 (按文件名排序)")
    print(f"数据 {csv_path}  列 {DATA_COLUMN}  起始帧 {START_FRAME}")
    print(f"输出 {out_dir}")

    print(f"{'序号':>4} {'帧':>5} {DATA_COLUMN:>7} {'目标%':>6}  {'方向/算法':<16} 参考图  文件")
    processed = 0
    for idx, image_path in enumerate(image_paths):
        frame = START_FRAME + idx
        if frame not in drive_by_frame:
            print(f"跳过: 第 {idx + 1} 张图 → frame {frame} 在 csv 中不存在")
            continue

        d = drive_by_frame[frame]
        pct = d * 100
        img, crest, cut, src_pct, background = prepare_image(image_path)

        how = "↑ 拉升" if pct >= src_pct else "↓ 平移"
        out = render_frame(img, crest, cut, src_pct, pct, background)
        path = os.path.join(out_dir, f"{DATA_COLUMN}-frame-{frame:04d}.png")
        out.save(path)
        processed += 1
        print(f"{idx + 1:>4} {frame:>5} {d:>7.3f} {pct:>5.1f}%  {how:<16} {os.path.basename(image_path):<28} {os.path.basename(path)}")

    print(f"完成: 输出 {processed} 帧 → {out_dir}")


if __name__ == "__main__":
    main()
