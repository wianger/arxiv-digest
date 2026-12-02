#!/usr/bin/env python3
"""把历史日报（output/*.md + state/digests.json）回填成 papers/ 论文库。

用法：
  python tools/backfill_papers.py          # 只补缺失的论文页
  python tools/backfill_papers.py --force  # 全部重新生成
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arxiv_digest import core  # noqa: E402
from arxiv_digest.archive import (  # noqa: E402
    _paper_page_markdown,
    papers_dir,
    parse_digest_md_papers,
    rebuild_papers_index,
)
from arxiv_digest.core import load_config, load_dotenv  # noqa: E402
from arxiv_digest.store import _load_json, _state_dir  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="回填历史论文库")
    parser.add_argument("--force", action="store_true", help="覆盖已存在的论文页")
    args = parser.parse_args()

    load_dotenv()
    cfg = load_config(Path(core.ROOT / "config.toml"))
    data = _load_json(_state_dir(cfg) / "digests.json",
                            {"version": 1, "days": {}})
    days = data.get("days") or {}
    out_dir = core.ROOT / ((cfg.get("settings") or {}).get("output_dir") or "output")
    papers_root = papers_dir()
    papers_root.mkdir(parents=True, exist_ok=True)

    written = skipped = 0
    for day in sorted(days):
        md_path = out_dir / f"{day}.md"
        details: dict = {}
        if md_path.exists():
            try:
                details = parse_digest_md_papers(
                    md_path.read_text(encoding="utf-8"))
            except Exception as exc:  # noqa: BLE001
                print(f"  ! 解析 {md_path.name} 失败：{exc}")
        for item in days[day].get("titles") or []:
            pid = str(item.get("id") or "").strip()
            if not pid:
                continue
            page = papers_root / f"{pid}.md"
            if page.exists() and not args.force:
                skipped += 1
                continue
            detail = details.get(pid, {})
            has_deep = bool(detail.get("summary") or detail.get("highlights"))
            paper = {
                "id": pid,
                "title": item.get("title") or "",
                "score": item.get("score"),
                "score_source": item.get("score_source") or ("deep" if has_deep else "abstract"),
                "topic": item.get("topic") or "",
                "venue": item.get("venue") or detail.get("venue") or "",
                "why": item.get("why") or detail.get("why") or "",
                "tags": item.get("tags") or detail.get("tags") or [],
                "authors": detail.get("authors") or [],
                "categories": detail.get("categories") or [],
                "url": detail.get("url") or f"https://arxiv.org/abs/{pid}",
                "pdf": detail.get("pdf") or f"https://arxiv.org/pdf/{pid}",
                "github": detail.get("github") or "",
                "deep": {
                    "summary": detail.get("summary") or "",
                    "highlights": detail.get("highlights") or [],
                    "evidence": detail.get("evidence") or "",
                    "limitations": detail.get("limitations") or "",
                },
            }
            page.write_text(_paper_page_markdown(paper, day), encoding="utf-8")
            written += 1

    total = rebuild_papers_index(cfg)
    print(f"回填 {written} 篇（跳过 {skipped} 篇）| 索引共 {total} 篇")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
