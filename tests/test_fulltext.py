"""全文：HTML 抽取、节选、配图、全文来源、精读缓存与失败处理"""
from __future__ import annotations

import json
import smtplib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arxiv_digest.delivery import send_smtp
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
        cid_html = render_email_html(paper, [], {"fresh": 1}, {},
                                           "2026-10-20", 8.0)
        self.assertIn("cid:fig-1@x", cid_html)
        remote = render_email_html(paper, [], {"fresh": 1}, {},
                                         "2026-10-20", 8.0, figure_mode="remote")
        self.assertIn("https://img.example/x.png", remote)

    def test_send_smtp_inline_images(self):
        from unittest import mock

        captured = {}

        class FakeSMTP:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def login(self, *args):
                pass

            def sendmail(self, sender, recipients, message):
                captured["msg"] = message

        conf = {"host": "smtp.qq.com", "port": 465, "ssl": True,
                "username": "a@qq.com", "password": "x", "from": "a@qq.com",
                "to": ["a@qq.com"]}
        images = [{"cid": "fig-1@arxiv-digest", "ctype": "image/png",
                   "data": b"\x89PNG\r\n\x1a\nfake"}]
        with mock.patch.object(smtplib, "SMTP_SSL", FakeSMTP):
            ok, _ = send_smtp(conf, "sub", "plain text",
                                    html_body="<p>hi</p>", inline_images=images)
        self.assertTrue(ok)
        self.assertIn("multipart/related", captured["msg"])
        self.assertIn("Content-ID: <fig-1@arxiv-digest>", captured["msg"])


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

        def fake_get(url, timeout=60, retries=2, ua=""):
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

    def test_falls_back_to_pypdf(self):
        from arxiv_digest.fulltext import fetch_pdf_text
        with patch_all("http_get", return_value=b"%PDF"), \
                patch_all("pdf_parser_available", return_value=True), \
                patch_all("_pypdf_text", return_value="body " * 2000):
            for broken in (ImportError("no pdfium"), RuntimeError("bad pdf")):
                with patch_all("_pdfium_text", side_effect=broken):
                    self.assertTrue(fetch_pdf_text("2610.00001").startswith("body"))


class DeepCacheTest(unittest.TestCase):
    DEEP = json.dumps({"score": 8.5, "verdict": "v", "highlights": [], "evidence": "",
                       "limitations": "", "topic": "t", "tags": []})

    def _run(self, cfg, paper, today="2026-12-02", save=True, system="sys"):
        stats = {}
        fig = {"url": "https://arxiv.org/html/x/a.png", "caption": "c", "width": 600,
               "height": 300, "alt": "", "kind": "raster"}
        with patch_all("_deep_prompt", return_value=system), \
                patch_all("fetch_fulltext", return_value=("x" * 5000, "html", [fig])) as fetch, \
                patch_all("llm_chat", return_value=self.DEEP) as chat:
            ok = deep_read_candidates(cfg, [paper], today=today,
                                            save_cache=save, stats=stats)
        return ok, stats, fetch.call_count, chat.call_count

    def _paper(self):
        paper = make_paper(id="2610.33333", score=7.0)
        paper.pop("deep")
        return paper

    def test_second_run_hits_cache(self):
        cfg = {"settings": {"state_file": "state/seen.json"}}
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            ok, stats, fetches, chats = self._run(cfg, self._paper())
            self.assertEqual((ok, fetches, chats), (1, 1, 1))
            self.assertEqual(stats["deep_sources"], {"html": 1})
            cached = load_doc(cfg, "deep_cache")["papers"]["2610.33333"]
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

    def test_dry_run_does_not_write_and_disabled_cache_skips(self):
        cfg = {"settings": {"state_file": "state/seen.json"}}
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            self._run(cfg, self._paper(), save=False)
            self.assertFalse((Path(tmp) / "state" / "deep_cache.json").exists())
            off = {**cfg, "deep_read": {"cache": False}}
            self._run(off, self._paper())
            self.assertFalse((Path(tmp) / "state" / "deep_cache.json").exists())

    def test_prune(self):
        papers = {"a": {"date": "2026-11-01"}, "b": {"date": "2026-11-25"}}
        self.assertEqual(list(prune_deep_cache(papers, "2026-12-02", 14)), ["b"])
        self.assertEqual(prune_deep_cache(papers, "2026-12-02", 0), {})

    def testcacheable_figures_drop_inline_svg(self):
        figs = [{"url": "", "kind": "inline_svg", "svg_markup": "<svg/>"},
                {"url": "u", "caption": "c", "kind": "svg", "svg_markup": "x", "extra": 1}]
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
        deep_json = json.dumps({"score": 8.5, "verdict": "v", "highlights": [], "evidence": "",
                                "limitations": "", "topic": "t", "tags": []})

        def fake_fetch(pid, timeout=60, reasons=None):
            return ("full text " * 50, "html", []) if pid == "2610.11111" else None

        with patch_all("_deep_prompt", return_value="sys"), \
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

    def test_whole_paper_is_sent_and_blinding_can_be_switched_off(self):
        body = "Alice\nAbstract\n" + "start " + "x" * 60000 + " end"
        for conf, seen in (({}, False), ({"blind_authors": False}, True)):
            sent = []

            def fake_chat(cfg, messages, sent=sent, **kw):
                sent.append(messages[1]["content"])
                return rubric_deep()
            paper = make_paper(id="2612.00001")
            paper.pop("deep")
            with patch_all("fetch_fulltext", return_value=(body, "html", [])), patch_all("llm_chat", fake_chat):
                deep_read_candidates({"deep_read": conf}, [paper])
            self.assertIn("start " + "x" * 60000 + " end", sent[0])
            self.assertEqual("Alice" in sent[0], seen)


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
            out = _revote_if_boundary({}, {}, self._deep(8.1), [], "infra", 8.0)
        self.assertEqual(out["score"], 8.1)            # 7.6 / 8.1 / 8.3 → 中位数 8.1
        self.assertEqual(out["verdict"], "v8.1")       # 保留中位那次的评语
        self.assertEqual(out["votes"], [8.1, 7.6, 8.3])
        self.assertEqual(temps, [0.7, 0.7])

    def test_far_from_threshold_or_disabled_is_untouched(self):
        from arxiv_digest.fulltext import _revote_if_boundary
        with patch_all("llm_json") as chat:
            self.assertEqual(_revote_if_boundary({}, {}, self._deep(9.0), [], "infra", 8.0)["score"], 9.0)
            self.assertNotIn("votes", _revote_if_boundary({}, {"revote_runs": 1}, self._deep(8.0),
                                                          [], "infra", 8.0))
            self.assertNotIn("votes", _revote_if_boundary({}, {}, self._deep(8.0), [], "infra", None))
        chat.assert_not_called()

    def test_failed_extra_vote_keeps_first_result(self):
        from arxiv_digest.fulltext import _revote_if_boundary
        with patch_all("llm_json", side_effect=RuntimeError("502")):
            out = _revote_if_boundary({}, {}, self._deep(8.0), [], "infra", 8.0)
        self.assertEqual(out, self._deep(8.0))
