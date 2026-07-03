#!/usr/bin/env node
/**
 * edit-image.mjs —— 自包含的 AI 图像编辑工具(从 image-blaster 抽取)。
 *
 * 给一张图 + 一句话指令, 调 FAL 的图像编辑模型改图, 结果存到本地 output/。
 * 不依赖 image-blaster 的任何东西, 只需要一个 FAL_KEY。
 *
 * 两个模型(provider):
 *   nano-banana  (默认) fal-ai/nano-banana-2/edit  —— 通用改图, 听话、保结构, 日常首选
 *   gpt-image-2         openai/gpt-image-2/edit    —— 语义理解强, 支持 mask 局部重绘
 *
 * 用法:
 *   node edit-image.mjs --image <图路径> --prompt "<改图指令>"
 *   node edit-image.mjs --image a.png --prompt "把天空换成黄昏" --provider gpt-image-2
 *   node edit-image.mjs --image a.png --image ref.png --prompt "把a的风格改成ref"   # 多图参考
 *
 * 常用选项:
 *   --provider  nano-banana | gpt-image-2   (默认 nano-banana)
 *   --out       输出目录                     (默认 ./output)
 *   --name      输出文件名前缀               (默认取输入图名)
 *   --num       生成几张                     (默认 1)
 *   --aspect    nano: 宽高比 auto/1:1/16:9…  (默认 auto)
 *   --resolution nano: 1K/2K/4K              (默认 1K)
 *   --size      gpt: auto/1024x1024…         (默认 auto)
 *   --quality   gpt: low/medium/high         (默认 medium)
 *   --mask      gpt: 局部重绘的蒙版图         (可选)
 *   --seed      固定随机种子(复现)            (可选)
 *
 * FAL_KEY 查找顺序: 环境变量 → ./.env → ../.env → ../../image-blaster/.env
 */

import { mkdir, readFile, writeFile, stat, readdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));

const PROVIDERS = {
  "nano-banana": {
    endpoint: "fal-ai/nano-banana-2/edit",
    build: (prompt, urls, f) => ({
      prompt,
      image_urls: urls,
      num_images: Number(f.num ?? 1),
      aspect_ratio: f.aspect ?? "auto",
      resolution: f.resolution ?? "1K",
      output_format: "png",
      safety_tolerance: "4",
      limit_generations: true,
      ...(f.seed !== undefined ? { seed: Number(f.seed) } : {})
    })
  },
  "gpt-image-2": {
    endpoint: "openai/gpt-image-2/edit",
    build: (prompt, urls, f) => ({
      prompt,
      image_urls: urls,
      image_size: f.size ?? "auto",
      quality: f.quality ?? "medium",
      num_images: Number(f.num ?? 1),
      output_format: "png"
      // mask_image_url 在 main 里按需注入
    })
  }
};

// ----------------------- 小工具 -----------------------
function parseArgs(argv = process.argv.slice(2)) {
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith("--")) continue;
    const key = t.slice(2);
    const next = argv[i + 1];
    const val = next === undefined || next.startsWith("--") ? true : next;
    if (val !== true) i++;
    if (flags[key] === undefined) flags[key] = val;
    else if (Array.isArray(flags[key])) flags[key].push(val);
    else flags[key] = [flags[key], val];
  }
  return flags;
}

const asArray = (v) => (v === undefined ? [] : Array.isArray(v) ? v : [v]);

async function exists(p) {
  try { await stat(p); return true; } catch { return false; }
}

async function loadFalKey() {
  if (process.env.FAL_KEY) return process.env.FAL_KEY;
  const candidates = [
    path.join(HERE, ".env"),
    path.join(HERE, "..", ".env"),
    path.join(HERE, "..", "..", "image-blaster", ".env")
  ];
  for (const file of candidates) {
    if (!(await exists(file))) continue;
    const text = await readFile(file, "utf8");
    for (const line of text.split(/\r?\n/)) {
      const s = line.trim();
      if (!s || s.startsWith("#")) continue;
      const i = s.indexOf("=");
      if (i === -1) continue;
      const k = s.slice(0, i).trim();
      let v = s.slice(i + 1).trim().replace(/^['"]|['"]$/g, "");
      if (k === "FAL_KEY" && v) return v;
    }
  }
  throw new Error("FAL_KEY 没找到。设个环境变量, 或在 pr/.env 里写 FAL_KEY=...");
}

const MIME = { ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
  ".webp": "image/webp", ".gif": "image/gif", ".heic": "image/heic" };

async function toDataUri(p) {
  if (/^https?:\/\//i.test(p) || /^data:/i.test(p)) return p; // 已经是 URL / data uri
  if (!(await exists(p))) throw new Error(`输入图不存在: ${p}`);
  const buf = await readFile(p);
  const mime = MIME[path.extname(p).toLowerCase()] ?? "application/octet-stream";
  return `data:${mime};base64,${buf.toString("base64")}`;
}

// 在结果对象里递归找所有 {url} 的远程文件
function collectFiles(value, out = [], seen = new Set()) {
  if (!value) return out;
  if (Array.isArray(value)) { value.forEach((v) => collectFiles(v, out, seen)); return out; }
  if (typeof value === "object") {
    if (typeof value.url === "string" && !seen.has(value.url)) { seen.add(value.url); out.push(value); return out; }
    for (const v of Object.values(value)) collectFiles(v, out, seen);
  }
  return out;
}

async function nextIndex(dir, base) {
  if (!(await exists(dir))) return 1;
  const files = await readdir(dir);
  const re = new RegExp(`^${base.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}-(\\d+)\\.`);
  let max = 0;
  for (const f of files) { const m = f.match(re); if (m) max = Math.max(max, Number(m[1])); }
  return max + 1;
}

// ----------------------- FAL 队列调用 -----------------------
async function callFal(endpoint, input, falKey) {
  const headers = { Authorization: `Key ${falKey}`, "Content-Type": "application/json" };

  // 1) 提交
  const submit = await fetch(`https://queue.fal.run/${endpoint}`, {
    method: "POST", headers, body: JSON.stringify(input)
  });
  const sb = await submit.json().catch(() => ({}));
  if (!submit.ok) throw new Error(`FAL 提交失败 (${submit.status}): ${JSON.stringify(sb).slice(0, 300)}`);
  const requestId = sb.request_id;
  if (!requestId) throw new Error("FAL 没返回 request_id");

  // 2) 轮询直到完成
  const statusUrl = sb.status_url || `https://queue.fal.run/${endpoint}/requests/${requestId}/status`;
  while (true) {
    const r = await fetch(statusUrl, { headers });
    const st = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(`FAL 状态查询失败 (${r.status})`);
    process.stderr.write(`  …${st.status || "?"}\r`);
    if (st.status === "COMPLETED") {
      if (st.error) throw new Error(`FAL 生成失败: ${JSON.stringify(st.error)}`);
      break;
    }
    await new Promise((res) => setTimeout(res, 4000));
  }

  // 3) 取结果
  const resUrl = sb.response_url || `https://queue.fal.run/${endpoint}/requests/${requestId}`;
  const rr = await fetch(resUrl, { headers });
  const data = await rr.json().catch(() => ({}));
  if (!rr.ok) throw new Error(`FAL 取结果失败 (${rr.status})`);
  return { requestId, data };
}

// ----------------------- 主流程 -----------------------
async function main() {
  const f = parseArgs();
  const images = [...asArray(f.image), ...asArray(f["input-image"])].filter((x) => typeof x === "string");
  const prompt = typeof f.prompt === "string" ? f.prompt : null;

  if (!prompt || images.length === 0) {
    console.error('用法: node edit-image.mjs --image <图> --prompt "<指令>" [--provider nano-banana|gpt-image-2]');
    process.exit(1);
  }

  const providerName = (typeof f.provider === "string" ? f.provider : "nano-banana");
  const provider = PROVIDERS[providerName];
  if (!provider) throw new Error(`未知 provider "${providerName}"。可选: ${Object.keys(PROVIDERS).join(", ")}`);

  const outDir = path.resolve(typeof f.out === "string" ? f.out : path.join(HERE, "output"));
  const base = (typeof f.name === "string" ? f.name : path.parse(images[0]).name)
    .toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "edit";

  const falKey = await loadFalKey();
  await mkdir(outDir, { recursive: true });

  process.stderr.write(`用 ${providerName} 改图: ${images.join(", ")}\n指令: ${prompt}\n`);

  const urls = [];
  for (const img of images) urls.push(await toDataUri(img));

  const input = provider.build(prompt, urls, f);
  if (providerName === "gpt-image-2" && typeof f.mask === "string") {
    input.mask_image_url = await toDataUri(f.mask);
  }

  const { requestId, data } = await callFal(provider.endpoint, input, falKey);

  // 下载产出的图
  const remote = collectFiles(data);
  if (remote.length === 0) throw new Error(`没拿到产出图。返回: ${JSON.stringify(data).slice(0, 300)}`);

  let idx = await nextIndex(outDir, base);
  const saved = [];
  for (const file of remote) {
    const ext = path.extname(file.file_name || "") || ".png";
    const outPath = path.join(outDir, `${base}-${idx}${ext}`);
    const resp = await fetch(file.url);
    await writeFile(outPath, Buffer.from(await resp.arrayBuffer()));
    saved.push(outPath);
    idx++;
  }

  process.stderr.write("\n");
  console.log(JSON.stringify({
    provider: providerName, endpoint: provider.endpoint, requestId,
    prompt, inputs: images, outputs: saved
  }, null, 2));
}

main().catch((e) => { console.error("\n错误:", e.message); process.exit(1); });
