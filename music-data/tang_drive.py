"""
tang_drive.py  —  逐帧提取一条"激动/瞬间高潮"主驱动曲线，对齐 24fps，导出 CSV+JSON+PNG。

设计核心(和老版的区别):
  老版主驱动 = 0.6*rms + 0.4*onset, rms 是"电平"→ 响起来就整体趋高、发平。
  新版主驱动 = 运动量 × 能量地板^a。响度只当"放大倍率",不再托着基线,
              所以激烈段是"炸一下就回落",绝不 plateau;人声尖叫=人声+亮度同时猛涨→大尖刺。

输出通道:
  drive   主驱动(喂视觉的就是它)   运动量×能量, 帧间落差大, 不趋高
  loud    响度
  bright  亮度/高音/尖
  vocal   人声强度(harmonic 人声频段)
  move    运动量(起音+人声/亮度上冲, 尖叫的来源)
  floor   能量地板(这一段有多炸, 仅作放大倍率, 一般不直接用)

依赖: pip install librosa numpy scipy soundfile matplotlib
用法: python tang_drive.py
"""

import json
import numpy as np
import librosa
from scipy.ndimage import gaussian_filter1d

# ----------------------- 配置(就这几个旋钮) -----------------------
INPUT      = "tang.wav"
TARGET_FPS = 25

SR         = 22050      # 分析采样率(够用且省内存)
HOP        = 512        # 分析步长

# 强度 level 的配方(算地板和通量用)  —— W_VOCAL=0: 人声不参与(检测不准, 已拔掉)
W_LOUD, W_BRIGHT, W_VOCAL = 0.65, 0.35, 0.0

# 运动量里各"上冲"的放大(越大对应特征的突变越炸)  —— M_VOCAL=0: 人声不参与
M_ONSET, M_VOCAL, M_BRIGHT, M_LOUD = 1.0, 0.0, 1.2, 0.8

FLOOR_SIGMA_S = 0.6    # 能量地板的平滑尺度(秒); 越大越只反映大段落
ENERGY_POW    = 0.6    # 地板对幅度的放大指数(<1 温和, =1 线性, >1 极端)
FLOOR_BASE    = 0.15   # 安静段仍保留的最低运动比例(0~0.3, 越小安静越死)

ATTACK, RELEASE = 0.7, 0.12   # 主驱动包络: 上冲快(0.7)、回落慢(0.12)→"飙上去再拖尾"
VPEAK_GAMMA = 3.0   # vocal_peak 稀疏化指数(越大只在越极端的高潮才点亮)
LOUD_MIX    = 0.25  # drive 里融入响度底的比例(有声就有值,不再为0; 越大底越高但越容易趋平)
VPEAK_BOOST = 0.0   # 人声高潮在 drive 上额外顶多高 —— =0: 人声不参与(检测不准, 已拔掉)

# ===== feel: 感知响度 + 自适应对比 (更贴"人感觉"的起伏曲线, 第一步改动) =====
LOUD_SONE_POW   = 0.3    # 强度→响度感的幂(Stevens 定律 ~0.3): 把物理能量压成"听感响度"
FEEL_BASELINE_S = 7.0    # 自适应基线窗口(秒): 相对最近多久判断"起伏/对比"(越大越只反映大段落)
FEEL_CONTRAST   = 0.6    # 相对对比权重: 越大越强调"相对近期的变化"(安静后一炸更突出)
FEEL_SMOOTH_S   = 0.25   # 轻平滑(秒): 让曲线像"感觉"而非逐帧抖动

OUT = "tang_drive"     # 输出文件名前缀
PLOT = True
# ----------------------------------------------------------------


def robust01(x, lo=2, hi=98):
    """用 2/98 分位归一化到 0~1,避免单个峰值把其它全压扁(老版 min-max 的毛病)"""
    a, b = np.percentile(x, [lo, hi])
    return np.clip((x - a) / (b - a + 1e-9), 0.0, 1.0)


def envelope(x, attack, release):
    """attack/release 包络: 上冲快、回落慢,保留敲击的'急'与拖尾"""
    out = np.zeros_like(x)
    for i in range(1, len(x)):
        coef = attack if x[i] > out[i - 1] else release
        out[i] = out[i - 1] + coef * (x[i] - out[i - 1])
    return out


def to_fps(feat, sr, hop, target_times):
    src_t = librosa.times_like(feat, sr=sr, hop_length=hop)
    return np.interp(target_times, src_t, feat)


def halfwave(x):
    """只取上升沿(>0 的部分),下降不算——我们要的是'突然冲上来'"""
    d = np.diff(x, prepend=x[0])
    return np.maximum(d, 0.0)


def main():
    # 1) 读音频(单声道, 22050)
    y, sr = librosa.load(INPUT, sr=SR, mono=True)
    duration = len(y) / sr
    print(f"已加载 {INPUT}  {duration:.1f}s  sr={sr}")

    # 2) HPSS 分离: harmonic≈人声/旋律, percussive≈鼓点/瞬态
    y_harm, y_perc = librosa.effects.hpss(y)

    # 3) 原始帧网格上的各特征
    S      = np.abs(librosa.stft(y, hop_length=HOP))           # 全混音幅度谱
    freqs  = librosa.fft_frequencies(sr=sr)

    rms    = librosa.feature.rms(S=S, hop_length=HOP)[0]
    loud   = librosa.amplitude_to_db(rms, ref=np.max)          # 响度(dB)

    # 亮度/高音/尖: 3kHz 以上能量占比(尖叫/亮人声会顶上去, 比 centroid 更抓"尖")
    hi_mask = freqs > 3000
    bright  = S[hi_mask].sum(axis=0) / (S.sum(axis=0) + 1e-9)

    # 人声: harmonic 分量在 200~3400Hz(人声基频+共振峰)的能量
    Sh      = np.abs(librosa.stft(y_harm, hop_length=HOP))
    voc_mask = (freqs >= 200) & (freqs <= 3400)
    vocal   = librosa.amplitude_to_db(Sh[voc_mask].sum(axis=0) + 1e-9, ref=np.max)

    # 运动/起音
    onset   = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)

    # 感知响度: A 计权(频率感知曲线) + sone 幂 —— 比 RMS-dB 更贴"人觉得多响"
    a_weight  = 10 ** (librosa.A_weighting(freqs) / 10.0)       # 各频率的线性功率权重
    wpow      = (S ** 2 * a_weight[:, None]).sum(axis=0)        # A 计权功率/帧
    loud_perc = wpow ** LOUD_SONE_POW                          # sone-like 感知响度

    # 老版特征(加回来): 频谱质心(明暗/音色高低) + 低频能量(bass/鼓点脉动)
    centroid = librosa.feature.spectral_centroid(S=S, sr=sr)[0]                       # 明暗(Hz)
    bass     = librosa.amplitude_to_db(S[freqs < 250].sum(axis=0) + 1e-9, ref=np.max)  # 低频能量(dB)

    # 4) 统一到 24fps 时间轴 + 归一化
    n_frames     = int(np.floor(duration * TARGET_FPS))
    target_times = np.arange(n_frames) / TARGET_FPS

    L  = robust01(to_fps(loud,   sr, HOP, target_times))
    Bt = robust01(to_fps(bright, sr, HOP, target_times))
    Vo = robust01(to_fps(vocal,  sr, HOP, target_times))
    Mo = robust01(to_fps(onset,  sr, HOP, target_times))
    Ce = robust01(to_fps(centroid, sr, HOP, target_times))    # 老版: 频谱质心
    Ba = robust01(to_fps(bass,     sr, HOP, target_times))    # 老版: 低频能量

    # 老版 energy: 0.6*rms + 0.4*onset 过包络 → "激烈/急"的总驱动
    energy = robust01(envelope(0.6 * L + 0.4 * Mo, ATTACK, RELEASE))

    # feel: 感知响度做绝对底 + "相对近期基线的对比" → 贴合人感觉的起伏(第一步)
    Lp   = robust01(to_fps(loud_perc, sr, HOP, target_times))            # 绝对感知响度
    base = gaussian_filter1d(Lp, sigma=TARGET_FPS * FEEL_BASELINE_S)     # 近期基线(~7s)
    feel = robust01(Lp + FEEL_CONTRAST * (Lp - base))                   # 绝对 + 相对对比
    feel = robust01(gaussian_filter1d(feel, sigma=TARGET_FPS * FEEL_SMOOTH_S))  # 轻平滑成"感觉"

    # 5) 强度 level(仅用于求地板与通量, 不直接进 drive)
    I = W_LOUD * L + W_BRIGHT * Bt + W_VOCAL * Vo

    # 6) 能量地板: 慢包络 → "这一段有多炸",只当放大倍率
    floor = robust01(gaussian_filter1d(I, sigma=TARGET_FPS * FLOOR_SIGMA_S))

    # 7) 运动量: 起音 + 人声/亮度/响度的上冲(尖叫=人声+亮度同时猛涨→大尖刺)
    move = (M_ONSET * Mo
            + M_VOCAL  * halfwave(Vo)
            + M_BRIGHT * halfwave(Bt)
            + M_LOUD   * halfwave(L))
    move = robust01(move)

    # 8) 运动驱动 base: 运动量 × 能量地板。move 是通量→事件间回落→不 plateau。
    gain = (FLOOR_BASE + (1 - FLOOR_BASE) * floor) ** ENERGY_POW
    base = robust01(move * gain)

    # 8.5) vocal_peak: 人声高潮/尖叫点睛通道。平时贴零,只在真·高潮亮。
    #   尖叫 = 人声频段很满(Vo高)且高频很亮(Bt高);叠"冲出局部基线的那一下",过强 gamma 稀疏化。
    vi      = robust01(Vo * (0.4 + 0.6 * Bt))
    vfloor  = robust01(gaussian_filter1d(vi, sigma=TARGET_FPS * 2.5))
    surge   = robust01(np.maximum(vi - vfloor, 0.0))
    vocal_peak = (0.7 * vi + 0.3 * surge) ** VPEAK_GAMMA           # 之后不再归一化!
    vocal_peak = envelope(vocal_peak, ATTACK, RELEASE)

    # 8.6) 主驱动 drive = 运动 base + 一点响度底(有声就有值,不再为0) + 人声高潮再顶一截。
    #   LOUD_MIX 小→只补底不趋平; base 仍主导动态; vocal_peak 让尖叫最爆。
    drive = LOUD_MIX * L + (1 - LOUD_MIX) * base + VPEAK_BOOST * vocal_peak
    drive = envelope(drive, ATTACK, RELEASE)   # 飙上去再拖尾
    drive = robust01(drive, lo=0.5)            # 几乎不裁底:只有真·静音才到 0,有声就有值

    feats = {"feel": feel, "drive": drive, "vocal_peak": vocal_peak,
             "rms": L, "loud": L, "centroid": Ce, "bright": Bt, "bass": Ba,
             "onset": Mo, "energy": energy,
             "vocal": Vo, "move": move, "floor": floor}

    # 9) 导出 CSV
    cols = ["frame", "time"] + list(feats)
    with open(f"{OUT}.csv", "w") as fp:
        fp.write(",".join(cols) + "\n")
        for i in range(n_frames):
            row = [str(i), f"{target_times[i]:.4f}"] + [f"{feats[k][i]:.5f}" for k in feats]
            fp.write(",".join(row) + "\n")

    # 10) 导出 JSON(列式数组, 前端按帧索引最方便)
    with open(f"{OUT}.json", "w") as fp:
        json.dump({"fps": TARGET_FPS, "n_frames": n_frames, "duration": duration,
                   "features": {k: [round(float(v), 5) for v in a] for k, a in feats.items()}}, fp)

    print(f"完成 {OUT}.csv / {OUT}.json  {n_frames} 帧 @ {TARGET_FPS}fps")

    # 11) 预览: drive 当主角放大, 其余通道在下面对照
    if PLOT:
        import matplotlib.pyplot as plt
        order = ["feel", "drive", "rms", "centroid", "onset", "bass", "energy",
                 "bright", "vocal", "move", "floor"]
        fig, ax = plt.subplots(len(order), 1, figsize=(13, 16), sharex=True)
        ax[0].plot(target_times, feats["feel"], lw=0.9, color="green")
        ax[0].set_ylabel("FEEL", fontweight="bold"); ax[0].set_ylim(-0.05, 1.05)
        ax[1].plot(target_times, feats["drive"], lw=0.7, color="crimson")
        ax[1].set_ylabel("drive"); ax[1].set_ylim(-0.05, 1.05)
        for a, name in zip(ax[2:], order[2:]):
            a.plot(target_times, feats[name], lw=0.6)
            a.set_ylabel(name); a.set_ylim(-0.05, 1.05)
        ax[-1].set_xlabel("time (s)")
        plt.tight_layout(); plt.savefig(f"{OUT}.png", dpi=140)
        print(f"预览图 {OUT}.png")


if __name__ == "__main__":
    main()
