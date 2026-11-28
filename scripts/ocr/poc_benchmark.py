#!/usr/bin/env python3
"""OCR0 本机实测脚本（PDF_SCAN_OCR_FALLBACK_SPEC §5 OCR0 / §4.1）。

只在 .venv-ocr sidecar venv 内手动运行（红线精确白名单文件，主 venv 永不 import
paddleocr / paddle / pypdfium2）。用途：

1. 版本与冷启动记录：import paddleocr + 首次实例化 PaddleOCR（含权重下载）耗时；
2. 预热后单页耗时：印刷样本随机抽页 200 DPI 栅格化 + CPU 推理，p50 / p95；
3. 峰值 RSS：resource.ru_maxrss（进程级）；
4. 10 页子 PDF 体积：pypdf PdfWriter 切片实测（对照客户端 50 MB 上限）；
5. 印刷样本 5 页 OCR 文本落盘（供用户人工转写对照，计算 CER）；
6. 手写样本全部页强制 OCR，与既有文本层逐页 CER 对比（不设门槛，只记录）。

结果汇总为 JSON（--out 目录 report.json）+ 逐页文本 dump，不落库不入 git。
"""
from __future__ import annotations

import argparse
import json
import random
import resource
import time
from pathlib import Path

import pypdfium2 as pdfium


def _render_page(doc: pdfium.PdfDocument, index: int, dpi: int):
    """按 dpi 渲染指定页为 RGB 图像（与生产 sidecar paddle_adapter 同口径）。"""
    page = doc[index]
    scale = dpi / 72.0
    bitmap = page.render(scale=scale, rev_byteorder=True)
    img = bitmap.to_pil()
    page.close()
    return img


def _extract(result) -> tuple[str, float | None]:
    """兼容 PaddleOCR 3.x predict 与 2.x ocr 两种返回结构，取拼接文本与均位置信度。"""
    texts: list[str] = []
    scores: list[float] = []
    items = result if isinstance(result, (list, tuple)) else [result]
    for res in items:
        data = None
        if hasattr(res, "json"):
            data = res.json.get("res", res.json)
        elif isinstance(res, dict):
            data = res
        if data is None:
            continue
        rec_texts = data.get("rec_texts")
        rec_scores = data.get("rec_scores")
        if rec_texts is not None:
            texts.extend(rec_texts)
            scores.extend(rec_scores or [])
        elif isinstance(data.get("result"), list):  # 2.x 形态
            for item in data["result"]:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    pair = item[1]
                    if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                        texts.append(str(pair[0]))
                        scores.append(float(pair[1]))
    text = "\n".join(t for t in texts if t)
    conf = round(sum(scores) / len(scores), 4) if scores else None
    return text, conf


def _cer(ref: str, hyp: str) -> float:
    """字符错误率：去空白后的 Levenshtein 距离 / 参考长度（参考为空时返回 0.0）。"""
    r = "".join(ref.split())
    h = "".join(hyp.split())
    if not r:
        return 0.0
    prev = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        cur = [i]
        for j, hc in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return round(prev[-1] / len(r), 4)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--printed", required=True, help="印刷体扫描版 PDF 路径")
    parser.add_argument("--handwritten", required=True, help="手写版 PDF 路径")
    parser.add_argument("--out", default="logs/ocr_benchmark", help="输出目录")
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--warm-pages", type=int, default=10,
                        help="耗时抽样页数（p50/p95）")
    parser.add_argument("--sample-pages", type=int, default=5,
                        help="印刷样本落盘对照页数")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {"dpi": args.dpi}

    import pypdf

    # ---- 1. 版本与冷启动（含首次下载权重） ----
    from importlib.metadata import version

    report["versions"] = {
        "paddlepaddle": version("paddlepaddle"),
        "paddleocr": version("paddleocr"),
        "pypdfium2": version("pypdfium2"),
        "pypdf": version("pypdf"),
    }
    t0 = time.perf_counter()
    from paddleocr import PaddleOCR  # noqa: E402  (冷启动计时含 import)

    report["cold_import_s"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    ocr = PaddleOCR(
        lang="ch",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
    )
    report["cold_init_s"] = round(time.perf_counter() - t0, 2)  # 含权重下载/加载

    # 空白小图预热一次推理
    import numpy as np

    warm_img = np.full((256, 256, 3), 255, dtype=np.uint8)
    t0 = time.perf_counter()
    ocr.predict(warm_img)
    report["warmup_infer_s"] = round(time.perf_counter() - t0, 2)

    # ---- 2. 印刷样本：随机抽页耗时 + 文本落盘 ----
    printed_path = Path(args.printed)
    printed_doc = pdfium.PdfDocument(str(printed_path))
    printed_n = len(printed_doc)
    report["printed_pages"] = printed_n
    rng = random.Random(args.seed)
    warm_idx = rng.sample(range(printed_n), min(args.warm_pages, printed_n))
    latencies = []
    for idx in warm_idx:
        t0 = time.perf_counter()
        img = _render_page(printed_doc, idx, args.dpi)
        t_render = time.perf_counter()
        ocr.predict(np.asarray(img))
        t_infer = time.perf_counter()
        latencies.append({
            "page": idx + 1,
            "render_s": round(t_render - t0, 2),
            "total_s": round(t_infer - t0, 2),
        })
    totals = sorted(item["total_s"] for item in latencies)

    def _pct(vals: list[float], q: float) -> float:
        if not vals:
            return 0.0
        k = max(0, min(len(vals) - 1, round(q * (len(vals) - 1))))
        return vals[k]

    report["printed_latency"] = {
        "samples": latencies,
        "p50_s": _pct(totals, 0.50),
        "p95_s": _pct(totals, 0.95),
    }

    sample_idx = rng.sample(range(printed_n), min(args.sample_pages, printed_n))
    report["printed_sample_pages"] = [i + 1 for i in sorted(sample_idx)]
    for idx in sorted(sample_idx):
        img = _render_page(printed_doc, idx, args.dpi)
        text, conf = _extract(ocr.predict(np.asarray(img)))
        (out_dir / f"printed_page_{idx + 1:03d}.txt").write_text(
            f"<!-- confidence={conf} -->\n{text}\n", encoding="utf-8")

    # ---- 3. 10 页子 PDF 体积（与生产客户端 pypdf.PdfWriter 切片同口径） ----
    reader = pypdf.PdfReader(str(printed_path))
    writer = pypdf.PdfWriter()
    for i in range(min(10, len(reader.pages))):
        writer.add_page(reader.pages[i])
    import io

    buf = io.BytesIO()
    writer.write(buf)
    report["slice_10p_bytes"] = buf.tell()

    # ---- 4. 手写样本：全部页强制 OCR + 与既有文本层对比 ----
    hand_path = Path(args.handwritten)
    hand_doc = pdfium.PdfDocument(str(hand_path))
    hand_reader = pypdf.PdfReader(str(hand_path))
    report["handwritten_pages"] = len(hand_doc)
    hand_results = []
    for idx in range(len(hand_doc)):
        t0 = time.perf_counter()
        img = _render_page(hand_doc, idx, args.dpi)
        text, conf = _extract(ocr.predict(np.asarray(img)))
        elapsed = round(time.perf_counter() - t0, 2)
        ref = hand_reader.pages[idx].extract_text() or ""
        ref_chars = len("".join(ref.split()))
        row = {
            "page": idx + 1,
            "elapsed_s": elapsed,
            "ocr_chars": len("".join(text.split())),
            "textlayer_chars": ref_chars,
        }
        if ref_chars >= 20:  # 与 D3 min_page_chars 同口径，仅对有实质文本层的页算 CER
            row["cer_vs_textlayer"] = _cer(ref, text)
        (out_dir / f"handwritten_page_{idx + 1:03d}.txt").write_text(
            f"<!-- confidence={conf} elapsed={elapsed}s -->\n{text}\n", encoding="utf-8")
        hand_results.append(row)
    cers = [r["cer_vs_textlayer"] for r in hand_results if "cer_vs_textlayer" in r]
    report["handwritten"] = {
        "pages": hand_results,
        "cer_vs_textlayer": {
            "n": len(cers),
            "median": _pct(sorted(cers), 0.50) if cers else None,
            "max": max(cers) if cers else None,
        },
    }

    # ---- 5. 峰值 RSS ----
    report["peak_rss_gb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 ** 3), 2)

    report_path = out_dir / "report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("printed_latency", "handwritten")},
                     ensure_ascii=False, indent=2))
    print(f"\nfull report: {report_path}\ntext dumps: {out_dir}/printed_page_*.txt, handwritten_page_*.txt")


if __name__ == "__main__":
    main()
