# 图像编辑能力包（从 image-blaster 抽取）

放在 `pr/image-edit/` 下，自包含。你只要跟我对话说"把这张图怎么改"，我就按下面两个能力来做。

> 说明：这不是 Claude Code 的自动 `/斜杠技能`（那套注册在 image-blaster 里）。这是我读完即照做的「能力手册」+ 一个可执行脚本。你正常说人话即可。

---

## 能力 A · 识别图源（编辑前先看图）

改图前我先把源图看清楚，避免瞎改。我会读你给的图，产出：

1. **literal 描述** —— 客观说图里有什么（主体、背景、光线、色调、风格）
2. **可编辑元素清单** —— 哪些东西能单独动（天空 / 某个物体 / 颜色 / 风格 / 光线…）
3. **改图建议** —— 基于你的目标，哪种改法最稳

这一步靠我自己的看图能力，不调 API、不花钱。你也可以跳过直接说改法。

---

## 能力 B · 编辑图片（调 FAL 改图）

确认改法后，我用 `edit-image.mjs` 调模型出图，存到 `output/`。

### 两个模型怎么选

| provider | 适合 | 特点 |
|---|---|---|
| **nano-banana**（默认） | 日常改图、换元素、调风格/光线/颜色、保结构 | 听话、稳、保原图结构好 |
| **gpt-image-2** | 语义复杂的改动、**局部重绘(带 mask)** | 理解强，可只改蒙版区域 |

### 调用方式

```bash
node edit-image.mjs --image <图路径> --prompt "<改图指令>"
node edit-image.mjs --image a.png --prompt "把天空换成黄昏" --provider gpt-image-2
node edit-image.mjs --image a.png --image ref.png --prompt "把a的风格改成ref的"   # 多图参考
node edit-image.mjs --image a.png --prompt "只重画左上角的灯" --provider gpt-image-2 --mask mask.png
```

常用选项：`--out 输出目录` `--name 文件名前缀` `--num 生成几张` `--aspect 16:9`（nano）`--resolution 2K`（nano）`--quality high`（gpt）`--seed 固定种子`。

输出存到 `pr/image-edit/output/<名字>-<序号>.png`，序号自动递增不覆盖。脚本会把输入/输出路径打印出来。

---

## 写改图指令（prompt）的几条经验

- **只说要改的，别复述整张图**：模型默认保留没提到的部分。说"把白天改成夜晚"比"一张房子在夜晚"更稳。
- **具体 + 可视**："换成暖橙色黄昏天空、长投影"好过"让它好看点"。
- **保留什么也明说**："保持人物姿势和构图不变，只改背景"。
- **局部精修用 gpt-image-2 + mask**：圈出区域只改那块，其它不动。
- **不满意就迭代**：拿上一次的 `output/...png` 当 `--image` 再改一轮，或加 `--seed` 复现后微调。

---

## FAL_KEY 从哪来

脚本按顺序找：环境变量 `FAL_KEY` → `pr/image-edit/.env` → `pr/.env` → `image-blaster/.env`。
现在能直接复用 image-blaster 里那个 key，不用额外配置。
