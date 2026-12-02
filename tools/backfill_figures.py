#!/usr/bin/env python3
"""把 papers/ 归档页的配图改为直接引用 arXiv 上的图片地址（图片不再提交进 git）。

对每个 papers/<id>.md：
  - 页面里已经是 arXiv 图片地址：跳过（--force 时重新挑选）
  - 页面里是本地 figures/ 引用，或没有配图：从 arXiv HTML 挑一张图，写入其地址
  - arXiv 上没有可用图片地址（例如只有内联 SVG）：删掉本地引用，页面保留 arXiv 链接

用法：
  python tools/backfill_figures.py             # 迁移 / 补全
  python tools/backfill_figures.py --force     # 全部重新挑选
  python tools/backfill_figures.py --dry-run   # 只打印计划，不写文件
  python tools/backfill_figures.py --delete-local  # 迁移后删除 papers/figures/ 目录
"""
import argparse
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arxiv_digest import core  # noqa: E402
from arxiv_digest.archive import paper_figure_url, papers_dir  # noqa: E402
from arxiv_digest.core import load_config  # noqa: E402

FIG_LINE_RE = re.compile(r"^!\[[^\]]*\]\(([^)]+)\)\s*$", re.M)


def set_figure_ref(text: str, url: str | None) -> str | None:
    """把页面里的配图行替换成 url（None 表示删除）；没有配图行时插在链接行前。
    返回新文本；无需修改时返回 None。"""
    match = FIG_LINE_RE.search(text)
    if match:
        if url and match.group(1) == url:
            return None
        if url:
            return text[:match.start()] + f"![架构图]({url})" + text[match.end():]
        # 删除配图行及其后的空行
        return re.sub(r"^!\[[^\]]*\]\([^)]+\)\s*\n(\s*\n)?", "", text, count=1, flags=re.M)
    if not url:
        return None
    lines = text.splitlines()
    out: list[str] = []
    inserted = False
    for line in lines:
        if not inserted and line.startswith("[arXiv]("):
            out += [f"![架构图]({url})", ""]
            inserted = True
        out.append(line)
    return "\n".join(out) + "\n" if inserted else None


def main() -> int:
    parser = argparse.ArgumentParser(description="归档页配图改为 arXiv 图片地址")
    parser.add_argument("--force", action="store_true", help="已是 arXiv 地址的也重新挑选")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划")
    parser.add_argument("--delete-local", action="store_true",
                        help="完成后删除 papers/figures/ 目录")
    args = parser.parse_args()
    cfg = load_config(Path(core.ROOT / "config.toml"))
    root = papers_dir()
    pages = sorted(p for p in root.glob("*.md") if p.name != "index.md")
    changed = removed = skipped = 0
    for idx, page in enumerate(pages):
        text = page.read_text(encoding="utf-8")
        current = FIG_LINE_RE.search(text)
        if current and current.group(1).startswith("https://") and not args.force:
            skipped += 1
            continue
        if idx:
            time.sleep(3)  # arXiv 礼貌间隔
        url = paper_figure_url(cfg, {"id": page.stem})
        new_text = set_figure_ref(text, url)
        if new_text is None:
            skipped += 1
            continue
        print(f"{'✓' if url else '✗'} {page.stem}: {url or '无可用图片地址，移除本地引用'}")
        if url:
            changed += 1
        else:
            removed += 1
        if not args.dry_run:
            page.write_text(new_text, encoding="utf-8")
    print(f"改为 arXiv 地址 {changed} 篇 · 移除引用 {removed} 篇 · 跳过 {skipped} 篇")
    fig_dir = root / "figures"
    if args.delete_local and not args.dry_run and fig_dir.exists():
        shutil.rmtree(fig_dir)
        print(f"已删除 {fig_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
