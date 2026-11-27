#!/usr/bin/env python3
"""为 papers/ 里的历史论文补抓 arXiv HTML 中的架构/概览图。

用法：
  python tools/backfill_figures.py           # 补缺失的配图
  python tools/backfill_figures.py --force   # 重新抓取（覆盖已有配图引用）
  python tools/backfill_figures.py --dry-run # 只统计，不写文件
"""
import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import daily  # noqa: E402

FIG_LINE_RE = re.compile(r"!\[[^\]]*\]\(figures/[^)]+\)")


def fetch_figures(paper_id: str) -> list[dict]:
    """直接抓 arXiv HTML 并抽取 figure（比 fetch_fulltext 更宽松，不依赖正文长度）。"""
    for url in (f"https://arxiv.org/html/{paper_id}",
                f"https://arxiv.org/html/{paper_id}v1"):
        try:
            raw = daily.http_get(url, timeout=60, retries=2,
                                 ua="arxiv-daily-digest/1.0")
        except Exception:  # noqa: BLE001
            continue
        figures = daily.extract_figures(raw.decode("utf-8", "ignore"))
        if figures:
            return figures
    return []


def insert_figure_ref(page: Path, rel: str) -> bool:
    """在链接行前插入图片引用；已有图片则返回 False。"""
    text = page.read_text(encoding="utf-8")
    if FIG_LINE_RE.search(text):
        return False
    lines = text.splitlines()
    out: list[str] = []
    inserted = False
    for line in lines:
        if not inserted and line.startswith("[arXiv]("):
            out += [f"![架构图]({rel})", ""]
            inserted = True
        out.append(line)
    if not inserted:
        return False
    page.write_text("\n".join(out) + "\n", encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="补抓历史论文配图")
    parser.add_argument("--force", action="store_true", help="覆盖已有配图")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划")
    args = parser.parse_args()

    daily.load_dotenv()
    cfg = daily.load_config(Path(daily.ROOT / "config.toml"))
    fig_conf = cfg.get("email") or {}
    max_bytes = int(fig_conf.get("max_image_bytes", 2_600_000))
    min_w = int(fig_conf.get("min_figure_width", 260))
    min_h = int(fig_conf.get("min_figure_height", 90))
    max_width = int(fig_conf.get("max_figure_width", 1100))
    quality = int(fig_conf.get("jpeg_quality", 82))

    root = daily.papers_dir()
    pages = sorted(p for p in root.glob("*.md") if p.name != "index.md")
    fig_dir = root / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    ok = skipped = failed = 0
    for page in pages:
        pid = page.stem
        existing = [p for p in fig_dir.glob(f"{pid}.*")]
        if existing and not args.force:
            skipped += 1
            continue
        if args.dry_run:
            print(f"[dry-run] 需要补图：{pid}")
            ok += 1
            continue
        figures = fetch_figures(pid)
        rel = None
        candidates = daily.choose_figures({"figures": figures}, 4)
        if not candidates:
            candidates = sorted(
                [f for f in figures
                 if f.get("url") and daily.figure_score(f) > -1
                 and (f.get("width") or 0) >= 200],
                key=lambda f: -((f.get("width") or 0) * (f.get("height") or 0)))[:4]
        for fig in candidates:
            if fig.get("kind") == "inline_svg" and fig.get("svg_markup"):
                markup = str(fig["svg_markup"]).encode("utf-8")
                if len(markup) > 2_000_000:
                    continue
                (fig_dir / f"{pid}.svg").write_bytes(markup)
                rel = f"figures/{pid}.svg"
                break
            src = str(fig.get("url") or "")
            if not src:
                continue
            if src.lower().split("?")[0].endswith(".svg"):
                try:
                    raw = daily.http_get(src, timeout=60, retries=2,
                                         ua="arxiv-daily-digest/1.0")
                except Exception:  # noqa: BLE001
                    continue
                head = raw[:2000].lstrip().lower()
                if not raw or len(raw) > 1_500_000:
                    continue
                if b"<svg" not in head and not head.startswith(b"<?xml"):
                    continue
                (fig_dir / f"{pid}.svg").write_bytes(raw)
                rel = f"figures/{pid}.svg"
                break
            image = daily.fetch_image(fig["url"], max_bytes, min_w, min_h)
            if not image:
                continue
            data, ctype = image
            data, ctype = daily.shrink_image(data, ctype, max_width, quality)
            ext = "png" if ctype.endswith("png") else "jpg"
            (fig_dir / f"{pid}.{ext}").write_bytes(data)
            rel = f"figures/{pid}.{ext}"
            break
        if rel is None:
            # 最后兜底：放宽尺寸/大小限制，挑面积最大的位图（可能是结果图而非架构图）
            relaxed = sorted(
                [f for f in figures if f.get("url")
                 and not str(f["url"]).lower().split("?")[0].endswith(".svg")],
                key=lambda f: -((f.get("width") or 0) * (f.get("height") or 0)))
            for fig in relaxed[:4]:
                image = daily.fetch_image(fig["url"], 5_000_000, 200, 60)
                if not image:
                    continue
                data, ctype = image
                data, ctype = daily.shrink_image(data, ctype, max_width, quality)
                ext = "png" if ctype.endswith("png") else "jpg"
                (fig_dir / f"{pid}.{ext}").write_bytes(data)
                rel = f"figures/{pid}.{ext}"
                break
        if rel and insert_figure_ref(page, rel):
            ok += 1
            print(f"  ✓ {pid} → {rel}")
        else:
            failed += 1
            print(f"  ✗ {pid} 没有可用 figure")
        time.sleep(2.0)  # 对 arXiv 友好

    total_size = sum(p.stat().st_size for p in fig_dir.glob("*"))
    print(f"\n完成：成功 {ok} 篇 | 跳过 {skipped} 篇 | 无图 {failed} 篇 | "
          f"图库 {len(list(fig_dir.glob('*')))} 张 / {total_size/1024/1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
