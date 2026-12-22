"""全文：HTML 抽取、节选、配图、全文来源、精读缓存与失败处理"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arxiv_digest.fulltext import (
    cacheable_figures,
    choose_figures,
    deep_read_candidates,
    drop_pdf_references,
    drop_references,
    extract_figures,
    fetch_fulltext,
    figure_score,
    html_to_text,
    image_dimensions,
    pdf_parser_available,
    prune_deep_cache,
    selection_pool,
    shrink_image,
)
from arxiv_digest.llm import set_run_budget
from arxiv_digest.render import render_email_html
from arxiv_digest.store import load_doc
from helpers import make_paper, patch_all, rubric_deep


class HtmlTextTest(unittest.TestCase):
    SAMPLE = (
        "<html><body><article><h2>1 Intro</h2>"
        '<p>Hello <math alttext="x^2"><mi>x</mi></math> world.</p>'
        "<h2>2 Results</h2><p>2x speedup.</p>"
        "<script>evil()</script><h2>References</h2><p>[1] ref</p></article></body></html>"
    )

    def test_keeps_math_alttext_and_drops_scripts(self):
        text = html_to_text(self.SAMPLE)
        self.assertIn("x^2", text)
        self.assertIn("2x speedup", text)
        self.assertNotIn("evil", text)

    def test_references_dropped_but_appendix_kept(self):
        html = "".join(f"<h2>{h}</h2><p>{t}</p>" for h, t in (
            ("1 Intro", "body"), ("Acknowledgments", "thanks"), ("References", "[1] ref"), ("Appendix A Proofs", "proof"),
            ("", "footer")))
        text = drop_references(html_to_text(html))
        for kept in ("body", "proof"):
            self.assertIn(kept, text)
        for dropped in ("thanks", "[1] ref", "footer"):
            self.assertNotIn(dropped, text)

    def test_pdf_references(self):
        body = "Intro text\nReferences\n[1] A. Smith. Paper.\n"
        self.assertEqual(drop_pdf_references(body), "Intro text")
        for head in ("Appendix", "A Proofs of Theorems", "A. Additional Results"):
            text = drop_pdf_references(body + head + "\nproof here")
            self.assertNotIn("Smith", text)
            self.assertIn("proof here", text)


class FigureTest(unittest.TestCase):
    SAMPLE = """
    <figure><img src="2610.1v1/main.png" width="548" height="259" alt="Refer to caption">
      <figcaption>Figure 1: Overview of the system architecture and pipeline.</figcaption></figure>
    <figure><img src="2610.1v1/icon.png" width="16" height="16" alt="[Uncaptioned image]">
      <figcaption>Table 1: Results.</figcaption></figure>
    """

    def test_extract_figures(self):
        figures = extract_figures(self.SAMPLE)
        self.assertEqual(len(figures), 1)  # 表格图/过小图被跳过
        self.assertTrue(figures[0]["url"].startswith("https://arxiv.org/html/"))
        self.assertIn("Overview", figures[0]["caption"])
        self.assertEqual(figures[0]["width"], 548)
        self.assertEqual(figures[0]["kind"], "raster")

    def test_extract_figures_svg_object(self):
        sample = """
        <figure><object type="image/svg+xml" data="2611.1v1/fig1.svg"
                        width="476" height="132"></object>
          <figcaption>Figure 1: Overview of the serving architecture.</figcaption>
        </figure>"""
        figures = extract_figures(sample)
        self.assertEqual(len(figures), 1)
        self.assertTrue(figures[0]["url"].endswith("fig1.svg"))
        self.assertEqual(figures[0]["kind"], "svg")
        self.assertEqual(figures[0]["width"], 476)

    def test_figure_score(self):
        good = {"width": 548, "height": 259,
                "caption": "Figure 1: Overview of the architecture.", "alt": ""}
        small = {"width": 16, "height": 16, "caption": "icon", "alt": ""}
        self.assertGreater(figure_score(good), 0)
        self.assertEqual(figure_score(small), -1.0)

    def test_choose_figure(self):
        paper = {"figures": [
            {"width": 548, "height": 259, "url": "u1",
             "caption": "Figure 1: Overview of the system architecture."},
            {"width": 400, "height": 200, "url": "u2",
             "caption": "Figure 2: Ablation results."},
        ]}
        self.assertEqual(choose_figures(paper)[0]["url"], "u1")

    def test_image_dimensions_png(self):
        data = (b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
                + (548).to_bytes(4, "big") + (259).to_bytes(4, "big"))
        self.assertEqual(image_dimensions(data), (548, 259))

    def test_email_renders_figure_cid_and_remote(self):
        paper = make_paper()
        paper["figure"] = {"url": "https://img.example/x.png", "cid": "fig-1@x",
                           "caption": "Overview of the architecture"}
        cid_html = render_email_html(paper, [], {"fresh": 1}, "2026-10-20", 8.0)
        self.assertIn("cid:fig-1@x", cid_html)
        remote = render_email_html(paper, [], {"fresh": 1}, "2026-10-20", 8.0, figure_mode="remote")
        self.assertIn("https://img.example/x.png", remote)


class ShrinkImageTest(unittest.TestCase):
    def test_invalid_data_returns_original(self):
        data, ctype = b"not an image", "image/png"
        out, out_type = shrink_image(data, ctype)
        self.assertEqual(out, data)
        self.assertEqual(out_type, ctype)

    def test_downscale_with_pillow(self):
        try:
            from io import BytesIO

            from PIL import Image
        except ImportError:
            self.skipTest("Pillow 未安装")
        buffer = BytesIO()
        Image.new("RGB", (2400, 1200), (30, 60, 200)).save(buffer, format="PNG")
        data = buffer.getvalue()
        out, ctype = shrink_image(data, "image/png", max_width=1100)
        self.assertEqual(ctype, "image/jpeg")
        self.assertLess(len(out), len(data))
        image = Image.open(BytesIO(out))
        self.assertEqual(image.width, 1100)


class FulltextSourcesTest(unittest.TestCase):
    ARTICLE = ("<html><body><article><h1>T</h1>" + "<p>" + "body text " * 600 + "</p>"
               '<figure class="ltx_figure"><img src="/html/2002.11054/assets/x1.png" '
               'width="600" height="300"><figcaption>Figure 1: Overview</figcaption></figure>'
               "</article></body></html>")

    def _http(self, ok_hosts):
        from urllib.error import HTTPError
        calls = []

        def fake_get(url, timeout=60, retries=2):
            calls.append(url)
            if any(url.startswith(h) for h in ok_hosts):
                return self.ARTICLE.encode()
            raise HTTPError(url, 404, "nf", None, None)
        return fake_get, calls

    def test_official_html_first(self):
        fake_get, calls = self._http(["https://arxiv.org/html/"])
        with patch_all("http_get", side_effect=fake_get):
            _, source, figures = fetch_fulltext("2610.00001")
        self.assertEqual(source, "html")
        self.assertEqual(len(calls), 1)
        self.assertTrue(figures[0]["url"].startswith("https://arxiv.org/html/"))

    def test_all_sources_fail_reasons(self):
        fake_get, _ = self._http([])
        reasons = []
        with patch_all("http_get", side_effect=fake_get), \
                mock.patch("importlib.util.find_spec", return_value=None):
            self.assertIsNone(fetch_fulltext("2610.00001", reasons=reasons))
            self.assertFalse(pdf_parser_available())
        self.assertEqual(reasons, ["arXiv HTML：HTTP 404", "PDF：未安装 PDF 解析库"])

    def test_no_fulltext_reason_recorded(self):
        paper = make_paper(id="2610.22222")
        paper.pop("deep")
        stats = {}

        def fake_fetch(pid, timeout=60, reasons=None):
            reasons += ["arXiv HTML：HTTP 404", "PDF：未安装 PDF 解析库"]
            return None

        with patch_all("_deep_prompt", return_value="sys"), \
                patch_all("fetch_fulltext", side_effect=fake_fetch):
            ok = deep_read_candidates({}, [paper], stats=stats)
        self.assertEqual(ok, 0)
        self.assertTrue(paper["deep_failed"])
        self.assertIn("未安装 PDF 解析库", paper["deep_fail_reason"])
        self.assertEqual(stats["deep_fail_reasons"], {"no_fulltext": 1})


class PdfTextTest(unittest.TestCase):
    def test_clean_joins_line_breaks_and_ligatures(self):
        from arxiv_digest.fulltext import clean_pdf_text
        self.assertEqual(clean_pdf_text("Nowa\ufffedays, e\ufb03cient\r\nperfor-\nmance GPU-\nCPU"),
                         "Nowadays, efficient\nperformance GPU-\nCPU")

    def test_clean_keeps_real_hyphens(self):
        from arxiv_digest.fulltext import clean_pdf_text
        self.assertEqual(clean_pdf_text("step-level cache. A step\ufffelevel plan, step-\nlevel and sched\ufffeuler"),
                         "step-level cache. A step-level plan, step-level and scheduler")


class DeepCacheTest(unittest.TestCase):
    DEEP = rubric_deep(scores=(8.5, 8.5, 8.5, 8.5))

    def _run(self, cfg, paper, today="2026-12-02", save=True, system="sys", extra=""):
        stats = {}
        fig = {"url": "https://arxiv.org/html/x/a.png", "caption": "c", "width": 600,
               "height": 300, "alt": "", "kind": "raster"}
        with patch_all("_deep_prompt", return_value=system), \
                patch_all("fetch_fulltext", return_value=("x" * 5000, "html", [fig])) as fetch, \
                patch_all("llm_chat", return_value=self.DEEP) as chat:
            ok = deep_read_candidates(cfg, [paper], today=today,
                                      save_cache=save, stats=stats, extra_interests=extra)
        return ok, stats, fetch.call_count, chat.call_count

    def _paper(self):
        paper = make_paper(id="2610.33333", score=7.0)
        paper.pop("deep")
        return paper

    def test_focus_and_daily_keep_separate_cache_slots(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            self._run({}, self._paper())
            self._run({}, self._paper(), system="focus-sys", extra="专题")
            self.assertEqual(len(load_doc("deep_cache")["papers"]), 1)       # 专题存在单独的文件里
            self.assertEqual(len(load_doc("focus_deep_cache")["papers"]), 1)
            _, _, _, chats = self._run({}, self._paper())                     # 日报再读仍命中缓存
            self.assertEqual(chats, 0)

    def test_second_run_hits_cache(self):
        cfg = {}
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            ok, stats, fetches, chats = self._run(cfg, self._paper())
            self.assertEqual((ok, fetches, chats), (1, 1, 1))
            cached = load_doc("deep_cache")["papers"]["2610.33333"]
            self.assertEqual(cached["deep"]["score"], 8.5)

            paper = self._paper()
            ok, stats, fetches, chats = self._run(cfg, paper)
            self.assertEqual((ok, fetches, chats), (1, 0, 0))  # 不取全文、不调模型
            self.assertEqual(stats["deep_cached"], 1)
            self.assertEqual(paper["score"], 8.5)
            self.assertEqual(paper["score_source"], "deep")
            self.assertEqual(paper["figures"][0]["url"], "https://arxiv.org/html/x/a.png")

            # 提示词变了（兴趣画像更新等）：缓存失效，重新精读
            _, _, fetches, chats = self._run(cfg, self._paper(), system="sys v2")
            self.assertEqual((fetches, chats), (1, 1))

    def test_dry_run_does_not_write(self):
        cfg = {}
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            self._run(cfg, self._paper(), save=False)
            self.assertFalse((Path(tmp) / "state" / "deep_cache.json").exists())

    def test_prune(self):
        papers = {"a": {"date": "2026-11-01"}, "b": {"date": "2026-11-25"}}
        self.assertEqual(list(prune_deep_cache(papers, "2026-12-02", 14)), ["b"])
        self.assertEqual(prune_deep_cache(papers, "2026-12-02", 0), {})

    def test_cacheable_figures_keep_only_needed_fields(self):
        figs = [{"url": "", "kind": "raster"},
                {"url": "u", "caption": "c", "kind": "svg", "extra": 1}]
        self.assertEqual(cacheable_figures(figs),
                         [{"url": "u", "caption": "c", "width": None, "height": None,
                           "alt": None, "kind": "svg"}])


class DeepFailureTest(unittest.TestCase):
    """规则：必须读完全文才能评分入选；深读失败的论文不入选，但也不丢弃（下次重试）。"""

    def tearDown(self):
        set_run_budget(None)

    def test_failed_deep_read_not_eligible(self):

        good = make_paper(id="2610.11111", score=8.0)
        no_html = make_paper(id="2610.22222", score=9.2)
        good.pop("deep")
        no_html.pop("deep")
        deep_json = rubric_deep(scores=(8.5, 8.5, 8.5, 8.5))

        def fake_fetch(pid, timeout=60, reasons=None):
            return ("full text " * 50, "html", []) if pid == "2610.11111" else None

        with patch_all("_deep_prompt", return_value="sys"), patch_all("DEEP_FETCH_INTERVAL", 0), \
                patch_all("fetch_fulltext", side_effect=fake_fetch), \
                patch_all("llm_chat", return_value=deep_json):
            ok = deep_read_candidates({}, [good, no_html])
        self.assertEqual(ok, 1)
        self.assertTrue(no_html["deep_failed"])
        self.assertEqual(no_html["score"], 9.2)  # 分数不动，只是不入选
        pool = selection_pool([no_html, good])
        self.assertEqual([p["id"] for p in pool], ["2610.11111"])

    def test_no_successful_deep_read_means_empty_pool(self):
        papers = [make_paper(id="a", deep=None, deep_failed=True), make_paper(id="b", deep=None)]
        self.assertEqual(selection_pool(papers), [])

    def test_budget_skip_marks_rest_failed(self):

        set_run_budget(0.5)
        papers = [make_paper(id="2610.11111", deep=None), make_paper(id="2610.22222", deep=None)]
        with patch_all("_deep_prompt", return_value="sys"):
            deep_read_candidates({}, papers)
        self.assertTrue(all(p.get("deep_failed") for p in papers))


class BlindAuthorsTest(unittest.TestCase):
    def test_drops_front_matter_before_abstract(self):
        from arxiv_digest.fulltext import blind_front_matter
        text = ("[2002.11054] MLIR\n## MLIR: A Compiler Infrastructure\nChris Lattner\nAffiliation: Google\n"
                "Mehdi Amini\nAffiliation: Google\nAbstract\nThis work presents MLIR. Contact x.y@google.com.\n"
                "## 1 Introduction\nBody.")
        out = blind_front_matter(text, "MLIR: A Compiler Infrastructure")
        self.assertTrue(out.startswith("## MLIR: A Compiler Infrastructure\nAbstract\nThis work"))
        for leaked in ("Lattner", "Google", "Amini", "x.y@google.com"):
            self.assertNotIn(leaked, out)
        self.assertIn("[email]", out)
        self.assertIn("## 1 Introduction", out)

    def test_without_abstract_heading_only_strips_affiliation_lines(self):
        from arxiv_digest.fulltext import blind_front_matter
        text = "Title\nAffiliation: MIT\nCorresponding author: A\nIntro text a@b.org"
        out = blind_front_matter(text)
        self.assertNotIn("MIT", out)
        self.assertNotIn("Corresponding", out)
        self.assertIn("Intro text [email]", out)

    def test_whole_paper_is_sent_without_authors(self):
        body = "Alice\nAbstract\n" + "start " + "x" * 60000 + " end"
        paper = make_paper(id="2612.00001")
        paper.pop("deep")
        with patch_all("fetch_fulltext", return_value=(body, "html", [])), \
                patch_all("llm_chat", return_value=rubric_deep()) as chat:
            deep_read_candidates({}, [paper])
        sent = chat.call_args[0][1][1]["content"]
        self.assertIn("start " + "x" * 60000 + " end", sent)
        self.assertNotIn("Alice", sent)


class RevoteTest(unittest.TestCase):
    def _deep(self, score):
        return {"score": score, "verdict": f"v{score}", "red_flags": []}

    def test_boundary_paper_takes_median_of_votes(self):
        from arxiv_digest.fulltext import _revote_if_boundary
        temps = []

        def fake_json(cfg, messages, parse, temperature=0, **kw):
            temps.append(temperature)
            return self._deep([7.6, 8.3][len(temps) - 1])

        with patch_all("llm_json", side_effect=fake_json):
            out = _revote_if_boundary({}, self._deep(8.1), [], "infra", 8.0)
        self.assertEqual(out["score"], 8.1)            # 7.6 / 8.1 / 8.3 → 中位数 8.1
        self.assertEqual(out["verdict"], "v8.1")       # 保留中位那次的评语
        self.assertEqual(out["votes"], [8.1, 7.6, 8.3])
        self.assertEqual(temps, [0.7, 0.7])

    def test_far_from_threshold_is_untouched(self):
        from arxiv_digest.fulltext import _revote_if_boundary
        with patch_all("llm_json") as chat:
            self.assertEqual(_revote_if_boundary({}, self._deep(9.0), [], "infra", 8.0)["score"], 9.0)
            self.assertNotIn("votes", _revote_if_boundary({}, self._deep(8.0), [], "infra", None))
        chat.assert_not_called()

    def test_failed_extra_vote_keeps_first_result(self):
        from arxiv_digest.fulltext import _revote_if_boundary
        with patch_all("llm_json", side_effect=RuntimeError("502")):
            out = _revote_if_boundary({}, self._deep(8.0), [], "infra", 8.0)
        self.assertEqual(out, self._deep(8.0))


class FocusReusesDailyTest(unittest.TestCase):
    """专题遇到日报精读过的论文：沿用分项和评语，只判断专题归属、重评方向契合。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _read(self, paper, section="infra", extra="", reply=None, daily_prompt="daily"):
        stats = {}

        def prompt(sec="infra", extra_interests=""):
            return (daily_prompt if not extra_interests else "focus") + sec
        with patch_all("ROOT", Path(self.tmp.name)), \
                patch_all("_deep_prompt", prompt), \
                patch_all("fetch_fulltext", return_value=("x" * 5000, "html", [])) as fetch, \
                patch_all("llm_chat", return_value=reply or rubric_deep(section)) as chat:
            ok = deep_read_candidates({}, [paper], section, today="2026-12-19",
                                      stats=stats, extra_interests=extra)
        return ok, stats, fetch.call_count, chat

    @staticmethod
    def _paper():
        paper = make_paper(id="2612.44444", score=8.0)
        paper.pop("deep")
        return paper

    def test_reuses_daily_items_and_rescores_fit(self):
        self._read(self._paper())                                  # 日报：机制 9 契合 8 实验 7 新意 6
        paper = self._paper()
        fit = '{"in_focus": true, "fit": {"score": 10, "reason": "正中"}, "reason": "r"}'
        ok, stats, fetches, chat = self._read(paper, extra="专题", reply=fit)
        self.assertEqual((ok, fetches, chat.call_count, stats["deep_reused"]), (1, 0, 1, 1))  # 不读全文
        rubric = paper["deep"]["rubric"]
        self.assertEqual([rubric[k]["score"] for k in ("mechanism", "fit", "experiments", "novelty")],
                         [9, 10, 7, 6])
        self.assertEqual(paper["deep"]["score"], 8.4)              # 0.4*9 + 0.25*10 + 0.2*7 + 0.15*6
        self.assertEqual(paper["deep"]["summary"], "s")            # 评语照搬
        self.assertIn("专题", chat.call_args.args[1][0]["content"])  # 提示词带专题说明
        _, stats, _, chat = self._read(self._paper(), extra="专题", reply=fit)
        self.assertEqual((chat.call_count, stats["deep_cached"]), (0, 1))  # 专题重跑命中自己的缓存

    def test_not_in_focus_is_capped(self):
        self._read(self._paper())
        paper = self._paper()
        reply = '{"in_focus": false, "fit": {"score": 9, "reason": "x"}, "reason": "主要讲训练"}'
        self._read(paper, extra="专题", reply=reply)
        self.assertEqual(paper["deep"]["score"], 5.0)
        self.assertEqual(paper["deep"]["uncapped_score"], 8.15)
        self.assertIn("不属于本专题", paper["deep"]["verdict"])

    def test_ai_section_rescores_fit_only(self):
        self._read(self._paper(), section="ai")
        paper = self._paper()
        self._read(paper, section="ai", extra="专题", reply='{"in_focus": true, "fit": {"score": 10, "reason": "r"}, "reason": "r"}')
        self.assertEqual(paper["deep"]["score"], 8.25)   # 0.35*9 + 0.2*8 + 0.2*7 + 0.15*10 + 0.1*6

    def test_stale_daily_entry_is_read_again(self):
        self._read(self._paper(), daily_prompt="old")               # 日报用的是旧提示词
        paper = self._paper()
        _, stats, fetches, _ = self._read(paper, extra="专题")
        self.assertEqual((fetches, stats.get("deep_reused")), (1, None))
        self.assertNotIn("from_daily", paper["deep"])
