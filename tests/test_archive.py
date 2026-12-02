"""论文库归档"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from arxiv_digest.archive import (
    archive_picks,
    paper_figure_url,
    parse_digest_md_papers,
    rebuild_papers_index,
    save_digest_record,
)
from helpers import ROOT, patch_all


class PaperLibraryTest(unittest.TestCase):
    def test_parse_digest_md_papers(self):
        md = (
            "# arXiv digest · 2026-10-21\n\n"
            "## ⭐ 今日首选\n\n"
            "> summary here\n\n"
            "- **一句话**：值得读\n"
            "- **机制要点**：\n"
            "  · 机制1\n"
            "  · 机制2\n"
            "- **实验/数据**：数据\n"
            "- **局限**：局限\n"
            "- **作者**：A, B\n"
            "- **链接**：https://arxiv.org/abs/2610.12345\n"
            "- **PDF**：https://arxiv.org/pdf/2610.12345\n\n"
            "## 📄 值得读（1 篇）\n\n"
            "### 1. Second Paper（7.8 分）\n\n"
            "> summary2\n\n"
            "- **链接**：https://arxiv.org/abs/2610.54321\n"
        )
        parsed = parse_digest_md_papers(md)
        self.assertIn("2610.12345", parsed)
        self.assertIn("2610.54321", parsed)
        self.assertEqual(parsed["2610.12345"]["summary"], "summary here")
        self.assertEqual(parsed["2610.12345"]["highlights"], ["机制1", "机制2"])
        self.assertEqual(parsed["2610.12345"]["evidence"], "数据")

    def test_archive_picks_and_index(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            cfg = {"settings": {"state_file": "state/seen.json", "output_dir": "output"}}
            paper = {
                "id": "2611.00001", "title": "P", "score": 8.0,
                "score_source": "deep", "pick_topic": "LLM Serving & Inference",
                "pick_why": "值得读", "pick_tags": ["kv"],
                "deep": {"summary": "s", "highlights": ["h"],
                         "evidence": "e", "limitations": "l"},
                "url": "https://arxiv.org/abs/2611.00001",
                "pdf": "https://arxiv.org/pdf/2611.00001",
                "categories": ["cs.DC"], "authors": ["A"],
                "figure": {"data": b"\x89PNG\r\n\x1a\nfake", "ctype": "image/png",
                           "cid": "fig-1@x",
                           "url": "https://arxiv.org/html/2611.00001v1/x2.png"},
            }
            with patch_all("ROOT", tmp_path):
                archived = archive_picks(cfg, [paper], "2026-11-28")
                save_digest_record(cfg, "2026-11-28", [paper], {"fresh": 1})
                total = rebuild_papers_index(cfg)
                page = (tmp_path / "papers" / "2611.00001.md").read_text(encoding="utf-8")
                index = (tmp_path / "papers" / "index.md").read_text(encoding="utf-8")
                has_fig_dir = (tmp_path / "papers" / "figures").exists()
            self.assertEqual(archived, 1)
            self.assertEqual(total, 1)
            self.assertFalse(has_fig_dir)  # 图片不再保存进仓库
            self.assertIn("# P", page)
            self.assertIn("![架构图](https://arxiv.org/html/2611.00001v1/x2.png)", page)
            self.assertIn("2611.00001.md", index)


    def test_archive_inline_svg_has_no_figure(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            cfg = {"settings": {"state_file": "state/seen.json"}}
            paper = {"id": "2611.00002", "title": "S", "score": 8.0,
                     "pick_topic": "T",
                     "url": "https://arxiv.org/abs/2611.00002",
                     "pdf": "https://arxiv.org/pdf/2611.00002"}
            figures = [{
                "kind": "inline_svg", "url": "",
                "svg_markup": "<svg xmlns='http://www.w3.org/2000/svg' "
                              "width='400' height='200'></svg>",
                "caption": "Overview of the architecture",
                "width": 400, "height": 200, "alt": "",
            }]
            with patch_all("ROOT", tmp_path), \
                    patch_all("fetch_arxiv_figures", return_value=figures):
                archived = archive_picks(cfg, [paper], "2026-11-28")
                page = (tmp_path / "papers" / "2611.00002.md").read_text(encoding="utf-8")
                has_fig_dir = (tmp_path / "papers" / "figures").exists()
            self.assertEqual(archived, 1)
            self.assertFalse(has_fig_dir)
            # 内联 SVG 没有独立地址：不放配图，但保留 arXiv 链接
            self.assertNotIn("![", page)
            self.assertIn("[arXiv](https://arxiv.org/abs/2611.00002)", page)


class RepoGrowthTest(unittest.TestCase):
    def test_index_built_from_pages_not_digests(self):

        page = ("# Old Paper\n\n> **日期**：2025-01-02 · **分数**：8.4/10（全文深读） · "
                "**主题**：LLM Serving · **发表**：OSDI 2025\n\n## 一句话结论\n\n值得读。\n")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "papers").mkdir()
            (tmp_path / "papers" / "2501.00001.md").write_text(page, encoding="utf-8")
            with patch_all("ROOT", tmp_path):
                total = rebuild_papers_index({})  # digests.json 不存在也能重建
                index = (tmp_path / "papers" / "index.md").read_text(encoding="utf-8")
        self.assertEqual(total, 1)
        self.assertIn("| 2025-01-02 | 8.4 | — | LLM Serving · OSDI 2025 | [Old Paper]", index)
        self.assertIn("## 2025 年 1 月（1 篇）", index)
        self.assertIn("| LLM Serving | 1 | 2025-01-02 | 8.4 · [Old Paper](2501.00001.md) |", index)
        self.assertIn("值得读。", index)

    def test_figure_url_prefers_arxiv_url_and_skips_inline_svg(self):

        figs = [{"kind": "inline_svg", "url": "", "caption": "Overview architecture",
                 "width": 800, "height": 400},
                {"kind": "raster", "url": "https://arxiv.org/html/2611.00003v2/x1.png",
                 "caption": "Overview of the system architecture", "width": 800, "height": 400}]
        with patch_all("fetch_arxiv_figures", return_value=figs):
            self.assertEqual(paper_figure_url({}, {"id": "2611.00003"}),
                             "https://arxiv.org/html/2611.00003v2/x1.png")
        with patch_all("fetch_arxiv_figures", return_value=figs[:1]):
            self.assertIsNone(paper_figure_url({}, {"id": "2611.00003"}))
        # 非 arXiv 域名的图片地址不用
        self.assertIsNone(paper_figure_url(
            {}, {"figure": {"url": "https://evil.example/x.png"}, "id": ""}))

    def test_backfill_set_figure_ref(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import backfill_figures as bf

        page = "# T\n\n> meta\n\n![架构图](figures/1.png)\n\n[arXiv](u)\n"
        url = "https://arxiv.org/html/1v1/x1.png"
        self.assertIn(f"![架构图]({url})", bf.set_figure_ref(page, url))
        removed = bf.set_figure_ref(page, None)
        self.assertNotIn("![", removed)
        self.assertIn("[arXiv](u)", removed)
        self.assertIn(f"![架构图]({url})\n\n[arXiv](u)",
                      bf.set_figure_ref("# T\n\n[arXiv](u)\n", url))
        self.assertIsNone(bf.set_figure_ref(f"![架构图]({url})\n", url))


class IndexLayoutTest(unittest.TestCase):
    def test_months_topics_and_rubric_column(self):
        import tempfile

        from arxiv_digest.archive import _paper_page_markdown, rebuild_papers_index
        from arxiv_digest.fulltext import parse_deep
        from helpers import make_paper, rubric_deep
        deep = parse_deep(rubric_deep(scores=(8.5, 9, 6.5, 7.5)))
        new = make_paper(id="2612.00001", title="New | Paper", deep=deep, score=deep["score"],
                         pick_topic="Serving", score_source="deep")
        flagged = parse_deep(rubric_deep(flags=["no_mechanism"]))
        old = make_paper(id="2611.00001", title="Old", deep=flagged, score=5.0, pick_topic="Serving")
        other = make_paper(id="2611.00002", title="Other", pick_topic="Compiler", score=8.9)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "papers").mkdir()
            for paper, day in ((new, "2026-12-02"), (old, "2026-11-20"), (other, "2026-11-21")):
                (root / "papers" / f"{paper['id']}.md").write_text(
                    _paper_page_markdown(paper, day), encoding="utf-8")
            with patch_all("ROOT", root):
                self.assertEqual(rebuild_papers_index({}), 3)
                index = (root / "papers" / "index.md").read_text(encoding="utf-8")
        months = [line for line in index.splitlines() if line.startswith("## 20")]
        self.assertEqual(months, ["## 2026 年 12 月（1 篇）", "## 2026 年 11 月（2 篇）"])
        self.assertIn("| Serving | 2 | 2026-12-02 |", index)               # 主题按篇数排在前
        self.assertLess(index.index("| Serving |"), index.index("| Compiler |"))
        self.assertIn("| 机 8.5 · 契 9 · 实 6.5 · 新 7.5 |", index)
        self.assertIn("· 🚩 |", index)                                       # 红旗论文有标记
        self.assertIn("[New \\| Paper]", index)                             # 表格里的 | 被转义
