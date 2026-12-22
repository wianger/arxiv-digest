"""会议论文来源：列表解析、队列流转、arXiv 查重、渲染分节、配置校验"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arxiv_digest import venues
from arxiv_digest.config_check import validate_config
from arxiv_digest.core import RateLimiter
from arxiv_digest.fulltext import parse_deep
from arxiv_digest.render import render_digest, render_email_html
from helpers import make_paper, patch_all, rubric_deep

DEEP = parse_deep(rubric_deep())

USENIX_PAGE = """
<h2>
  <a href="/conference/osdi26/presentation/keynote"></a>
</h2>
<h2>
  <a href="/conference/osdi26/presentation/lee">KVFlow: Disaggregated KV Cache Serving</a>
</h2>
<div class="content"><div class="field field-name-field-paper-people-text"><div><div><p>Ann Lee and Bo Wu, <em>MIT;</em> Cy Xu, <em>CMU</em></p></div></div></div>
<div class="field field-name-field-paper-description-long field-type-text-long"><p>We build a KV cache &amp; serving system.</p></div>
<h2>
  <a href="/conference/osdi26/presentation/kim">A File System for Tape</a>
</h2>
<div class="field field-name-field-paper-description-long"><p>Tape storage.</p></div>
<h2>
  <a href="/conference/atc26/presentation/zhao">Co-located ATC Paper</a>
</h2>
"""

PAPERS_SITE_PAGE = """
<li class="conference"><div class="paper-content">
  <a title="paper title" href="/paper_files/paper/2026/hash/03dbc11a22e79cd38bea53cf518c2371-Abstract-Conference.html">ProfInfer: An eBPF LLM Inference Profiler</a>
  <span class="paper-authors">Bohua Zou, Haibo Chen</span>
</div></li>
"""

DETAIL_PAGE = """
<meta name="citation_pdf_url" content="https://proceedings.neurips.cc/paper_files/paper/2026/file/03dbc-Paper-Conference.pdf">
<section class="paper-section"><h2 class="section-label">Abstract</h2>
<p class="paper-abstract"><p>We profile LLM inference with eBPF.</p>
</p></section>
"""

PMLR_INDEX = """<li><a href="v306"><b>Volume 306</b></a> Proceedings of ICML 2026</li>
<li><a href="v292"><b>Volume 292</b></a> TerraBytes at ICML 2025</li>"""

PMLR_VOLUME = """
<div class="paper">
  <p class="title">Fast MoE Inference on GPUs</p>
  <p class="details"><span class="authors">A&nbsp;B,&nbsp;C D</span>;</p>
  <p class="links">[<a href="https://proceedings.mlr.press/v306/ab26a.html">abs</a>][<a href="https://raw.githubusercontent.com/mlresearch/v306/main/assets/ab26a/ab26a.pdf" target="_blank">Download PDF</a>]</p>
</div>
"""


class ParseTest(unittest.TestCase):
    def test_usenix_only_this_conference_with_abstract_and_pdf(self):
        items = venues.parse_usenix(USENIX_PAGE, "osdi", 2026)
        self.assertEqual([i["id"] for i in items], ["osdi26-lee", "osdi26-kim"])
        first = items[0]
        self.assertEqual(first["authors"], ["Ann Lee", "Bo Wu", "Cy Xu"])
        self.assertEqual(first["abstract"], "We build a KV cache & serving system.")
        self.assertEqual(first["pdf"], "https://www.usenix.org/system/files/osdi26-lee.pdf")
        self.assertEqual(first["url"], "https://www.usenix.org/conference/osdi26/presentation/lee")

    def test_papers_site_and_detail_page(self):
        items = venues.parse_papers_site(PAPERS_SITE_PAGE, venues.NEURIPS, "neurips", 2026)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "neurips26-03dbc11a22")
        self.assertEqual(items[0]["authors"], ["Bohua Zou", "Haibo Chen"])
        abstract, pdf = venues.parse_detail_page(DETAIL_PAGE)
        self.assertEqual(abstract, "We profile LLM inference with eBPF.")
        self.assertTrue(pdf.endswith("03dbc-Paper-Conference.pdf"))

    def test_mlsys_api_pages_and_tracks(self):
        import json

        def page(offset):
            papers = [{"id": f"{offset + i:04d}aaaa-bbbb", "title": f"P{offset + i}", "track": track,
                       "authors": [{"name": "Ann Lee"}]}
                      for i, track in enumerate(["Research", "Industry", "Young Professional Symposium"])]
            return json.dumps({"papers": papers if offset < 100 else [], "total": 53})

        urls = []
        with patch_all("_get", side_effect=lambda url, *a, **k: urls.append(url) or page(len(urls) * 50 - 50)):
            items = venues.fetch_listing({"name": "MLSys", "kind": "mlsys"}, 2026)
        self.assertEqual(len(urls), 2)                                    # 53 篇翻 2 页
        self.assertIn("offset=50", urls[1])
        self.assertEqual([i["title"] for i in items], ["P0", "P1", "P50", "P51"])  # 不要青年学者研讨会
        self.assertEqual(items[0]["id"], "mlsys26-0000aaaa-b")
        self.assertTrue(items[0]["via_arxiv"])
        self.assertEqual(items[0]["url"], "https://mlsys.org/2026/papers/0000aaaa-bbbb")
        with patch_all("_get", return_value=json.dumps({"papers": [], "total": 0})):
            self.assertIsNone(venues.fetch_listing({"name": "MLSys", "kind": "mlsys"}, 2027))

    def test_pmlr_volume_lookup_and_parse(self):
        self.assertEqual(venues.pmlr_volume_for(PMLR_INDEX, "ICML", 2026), "v306")
        self.assertIsNone(venues.pmlr_volume_for(PMLR_INDEX, "ICML", 2025))  # 只有 workshop 卷
        items = venues.parse_pmlr_volume(PMLR_VOLUME, "icml", 2026)
        self.assertEqual(items[0]["id"], "icml26-ab26a")
        self.assertEqual(items[0]["authors"], ["A B", "C D"])
        self.assertTrue(items[0]["pdf"].endswith("ab26a.pdf"))

    def test_prefilter_uses_section_keywords(self):
        cfg = {"topics": [{"name": "Serving", "keywords": ["KV cache"]},
                          {"name": "AI", "section": "ai", "keywords": ["reasoning"]}]}
        items = venues.parse_usenix(USENIX_PAGE, "osdi", 2026)
        kw = venues.section_keywords(cfg, "infra")
        self.assertEqual([p["id"] for p in venues.prefilter(items, {"kind": "usenix"}, kw)],
                         ["osdi26-lee"])
        self.assertEqual(len(venues.prefilter(items, {"kind": "mlsys"}, kw)), 2)  # mlsys 不筛


def _feed(title: str, pid: str) -> bytes:
    return (f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/{pid}v1</id>'
            f'<title>{title}</title><summary>s</summary></entry></feed>').encode()


class ProcessTest(unittest.TestCase):
    CFG = {
        "topics": [{"name": "LLM Serving & Inference", "keywords": ["KV cache", "serving"]}],
        "venues": {"enabled": True,
                   "sources": [{"name": "OSDI", "kind": "usenix", "slug": "osdi"}]},
    }
    PAGE = (USENIX_PAGE
            + '<h2><a href="/conference/osdi26/presentation/ng">Serving LLMs on Spot GPUs</a></h2>'
              '<div class="field-name-field-paper-description-long"><p>Spot serving.</p></div>'
            + '<h2><a href="/conference/osdi26/presentation/qi">Weak Serving Idea</a></h2>'
              '<div class="field-name-field-paper-description-long"><p>A serving tweak.</p></div>'
            + '<h2><a href="/conference/osdi26/presentation/mu">Serving Without PDF</a></h2>'
              '<div class="field-name-field-paper-description-long"><p>Serving.</p></div>')

    def run_day(self, state: dict, today: str = "2026-12-03", pushed=(), deep=None,
                known=("2611.00001",), factor=1, **limits):
        def fake_get(url, **kw):
            if "technical-sessions" in url:
                if "osdi26" in url:
                    return self.PAGE.encode()
                raise RuntimeError("HTTP Error 404: Not Found")
            if "export.arxiv.org" in url:
                if "spot" in url.lower():
                    return _feed("Serving LLMs on Spot GPUs", "2611.00001")
                return _feed("Something Else", "2611.00002")
            raise AssertionError(url)

        def fake_score(papers, cfg, section, extra_interests=""):
            table = {"osdi26-lee": 8.9, "osdi26-ng": 8.8, "osdi26-qi": 6.0, "osdi26-mu": 8.5}
            return {p["id"]: {"score": table[p["id"]], "why": "w", "topic": "LLM Serving & Inference",
                              "tags": []} for p in papers}

        def fake_deep(cfg, papers, section, **kw):
            ok = 0
            for p in papers:
                if p["id"] == "osdi26-mu":
                    p["deep"] = None
                    p["deep_failed"] = True
                    p["deep_fail_reason"] = "PDF：下载失败（HTTP 404）"
                    continue
                p["deep"] = DEEP
                p["score"] = {"osdi26-lee": 8.6}.get(p["id"], 7.0)
                ok += 1
            return ok

        with patch_all("http_get", fake_get), patch_all("score_with_llm", fake_score), \
                patch_all("deep_read_candidates", deep or fake_deep), \
                patch_all("log", lambda *a, **k: None), \
                patch_all("ARXIV_API_LIMITER", RateLimiter(0)), \
                mock.patch.dict(venues.DEFAULTS, {"deep_read_top_n": 3, "fetch_interval_seconds": 0, **limits}):
            return venues.process_venues(self.CFG, state, today, {"infra": 8.0, "ai": 8.0},
                                         is_pushed=lambda pid: pid in pushed,
                                         is_known=lambda pid: pid in known, factor=factor)

    def test_queue_flow(self):
        state: dict = {}
        picks, stats = self.run_day(state)
        self.assertEqual([p["id"] for p in picks], ["osdi26-lee"])
        pick = picks[0]
        self.assertEqual((pick["source"], pick["venue"], pick["source_name"]), ("venue", "OSDI 2026", "OSDI"))
        self.assertEqual(pick["url"], "https://www.usenix.org/conference/osdi26/presentation/lee")
        done = state["done"]
        self.assertIn("osdi26-lee", state["pending"])                     # 达标先留在队列，推送后才移出
        self.assertEqual(done["osdi26-ng"], {"date": "2026-12-03", "outcome": "on_arxiv",
                                             "arxiv": "2611.00001"})
        self.assertEqual(done["osdi26-qi"]["outcome"], "below_abstract")  # 6.0 < 8.0 - 1.0
        self.assertNotIn("osdi26-kim", done)                              # 关键词初筛没命中
        self.assertEqual(state["pending"]["osdi26-mu"]["attempts"], 1)     # PDF 没读到，下周再试
        self.assertEqual(state["pending"]["osdi26-mu"]["next_try"], "2026-12-10")
        self.assertEqual(state["listings"]["osdi-2026"], {"checked": "2026-12-03", "papers": 5, "matched": 4})
        self.assertEqual(state["listings"]["osdi-2025"], {"checked": "2026-12-03", "papers": 0})
        self.assertEqual((stats["new"], stats["scored"], stats["on_arxiv"], stats["qualified"]), (4, 4, 1, 1))

        # 第二天：列表页不重抓、不再打分；昨天没推出去的达标论文重新参加排名
        picks, stats = self.run_day(state, "2026-12-04")
        self.assertEqual(([p["id"] for p in picks], stats["new"], stats["scored"]), (["osdi26-lee"], 0, 0))
        venues.mark_picked(state, picks, "2026-12-04")                    # 推送出去了
        self.assertEqual(state["done"]["osdi26-lee"]["outcome"], "picked")
        picks, _ = self.run_day(state, "2026-12-05")
        self.assertEqual(picks, [])

    def test_unpushed_venue_papers_move_to_the_backlog(self):
        import json
        from types import SimpleNamespace

        from arxiv_digest.stages import save_held, save_venue_state
        state: dict = {"pending": {"v-a": {"id": "v-a", "score": 8.9}, "v-b": {"id": "v-b", "score": 8.7}}}
        pushed = make_paper(id="v-a", source="venue", score=8.6)
        overflow = [make_paper(id="v-b", source="venue", score=8.4), make_paper(id="2612.1", score=8.3)]
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            (Path(tmp) / "state").mkdir()
            ctx = SimpleNamespace(cfg={}, local_today="2026-12-03", venue_state=state)
            save_venue_state(ctx, [pushed], overflow)
            save_held(ctx, overflow)
            saved = json.loads((Path(tmp) / "state" / "venues.json").read_text(encoding="utf-8"))
            held = json.loads((Path(tmp) / "state" / "held.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["done"]["v-a"]["outcome"], "picked")
        self.assertEqual((saved["pending"], saved["done"]["v-b"]["outcome"]), ({}, "held"))  # 不再占会议队列
        self.assertEqual(list(held["papers"]), ["v-b", "2612.1"])

    def test_entry_without_url_uses_arxiv_link(self):
        entry = {"id": "sosp25-x", "title": "T", "arxiv_id": "2612.00001"}  # slim_state 去掉了空 url
        self.assertEqual(venues.to_paper(entry)["url"], "https://arxiv.org/abs/2612.00001")

    def test_gives_up_after_max_attempts(self):
        state: dict = {}
        self.run_day(state)
        for day in ("2026-12-10", "2026-12-17", "2026-12-24"):
            self.run_day(state, day)
        self.assertEqual(state["done"]["osdi26-mu"]["outcome"], "no_fulltext")
        self.assertNotIn("osdi26-mu", state["pending"])

    def test_budget_or_llm_failure_is_not_an_attempt(self):
        """时间预算用完 / LLM 出错不是论文的问题：不计失败次数，第二天继续。"""
        def out_of_budget(cfg, papers, section, **kw):
            for p in papers:
                p["deep"], p["deep_failed"] = None, True
            return 0
        state: dict = {}
        self.run_day(state, deep=out_of_budget)
        entry = state["pending"]["osdi26-lee"]
        self.assertNotIn("attempts", entry)
        self.assertNotIn("next_try", entry)
        picks, _ = self.run_day(state, "2026-12-04")
        self.assertEqual([p["id"] for p in picks], ["osdi26-lee"])

    def test_unseen_arxiv_version_is_still_read(self):
        """arXiv 上有同名论文、但 arXiv 流程没评过（几个月前挂的）：照常读全文，不跳过。"""
        state: dict = {}
        _, stats = self.run_day(state, known=())
        self.assertEqual(stats["on_arxiv"], 0)
        self.assertEqual(state["done"]["osdi26-ng"]["outcome"], "below")

    def test_slim_state_refetches_abstracts_from_listing(self):
        state: dict = {}
        self.run_day(state, max_score_per_day=1)
        slim = venues.slim_state(state)
        waiting = [e for e in slim["pending"].values() if e.get("score") is None]
        self.assertTrue(waiting)
        self.assertTrue(all("abstract" not in e for e in waiting))
        lee = {**venues.parse_usenix(USENIX_PAGE, "osdi", 2026)[0], "score": 8}
        self.assertEqual(venues.to_paper(venues.slim_state({"pending": {"x": lee}})["pending"]["x"]),
                         venues.to_paper(lee))
        _, stats = self.run_day(slim, "2026-12-04", factor=3, max_score_per_day=1)   # 列表没到期，但能补回摘要
        self.assertEqual((stats["new"], stats["scored"]), (0, 3))

    def test_unread_papers_expire(self):
        state: dict = {"last_run": "", "listings": {"osdi-2026": {"checked": "2026-12-30"},
                                                    "osdi-2025": {"checked": "2026-12-30"}},
                       "pending": {"osdi26-old": {"id": "osdi26-old", "title": "Old", "url": "u",
                                                  "score": 8.0, "scored_on": "2026-11-20"}}}
        self.run_day(state, "2026-12-30")
        self.assertEqual(state["done"]["osdi26-old"]["outcome"], "expired")

    def test_already_read_papers_do_not_block_new_reads(self):
        """有精读缓存的（比如昨天邮件没发出去）不占读全文的名额。"""
        ids = ["r1", "r2", "r3", "n1", "n2"]
        state: dict = {"listings": {"osdi-2026": {"checked": "2026-12-22"}, "osdi-2025": {"checked": "2026-12-22"}},
                       "pending": {pid: {"id": pid, "title": pid, "url": "u", "score": 9 - i / 10,
                                         "scored_on": "2026-12-20"} for i, pid in enumerate(ids)}}
        got = []

        def deep(cfg, papers, section, **kw):
            got.extend(p["id"] for p in papers)
            for p in papers:
                p["deep"], p["score"] = DEEP, 8.5
            return len(papers)
        with patch_all("cached_deep_ids", lambda cfg, papers, *a: {p["id"] for p in papers if p["id"][0] == "r"}):
            picks, _ = self.run_day(state, "2026-12-22", deep=deep, known=(), deep_read_top_n=1)
        self.assertEqual(got, ["r1", "r2", "r3", "n1"])
        self.assertEqual({p["id"] for p in picks}, set(got))

    def test_recently_pushed_not_picked_again(self):
        picks, _ = self.run_day({}, pushed=("osdi26-lee",))
        self.assertEqual(picks, [])

    def test_fetch_pdf_from_proceedings_url(self):
        """会议论文的全文直接读论文集里的 PDF，不去 arXiv。"""
        from arxiv_digest.fulltext import _deep_read_one
        seen: list[str] = []

        def fake_pdf(pid, reasons=None, url="", **kw):
            seen.append(url)
            return None
        paper = venues.to_paper({"id": "osdi26-lee", "title": "T", "url": "u",
                                 "pdf": "https://www.usenix.org/system/files/osdi26-lee.pdf"})
        import threading

        with patch_all("fetch_pdf_text", fake_pdf), \
                patch_all("fetch_fulltext", side_effect=AssertionError("不应访问 arXiv")):
            status, _ = _deep_read_one({}, paper, "sys", RateLimiter(0), threading.Event())
        self.assertEqual(status, "no_fulltext")
        self.assertEqual(seen, ["https://www.usenix.org/system/files/osdi26-lee.pdf"])


class SourceAlertTest(unittest.TestCase):
    CFG = {"venues": {"sources": [{"name": "OSDI", "kind": "usenix"}]}}

    def _refresh(self, state, day, **listing):
        warnings: list[str] = []
        with patch_all("fetch_listing", **listing), mock.patch.dict(venues.DEFAULTS, {"years_back": 0}):
            venues.refresh_listings(self.CFG, state, day, warnings=warnings)
        return warnings

    def test_warns_once_after_repeated_failures(self):
        state: dict = {}
        counts = [len(self._refresh(state, f"2026-12-0{d}", side_effect=OSError("down"))) for d in range(1, 6)]
        self.assertEqual(counts, [0, 0, 1, 0, 0])

    def test_warns_when_listing_becomes_empty(self):
        for empty in ([], None):
            state = {"listings": {"osdi-2026": {"checked": "2026-11-01", "papers": 50}}}
            self.assertEqual(len(self._refresh(state, "2026-12-01", return_value=empty)), 1)
            self.assertEqual(self._refresh(state, "2026-12-20", return_value=empty), [])


class ListingBudgetTest(unittest.TestCase):
    def test_listings_wait_until_tomorrow_when_time_is_short(self):
        with patch_all("budget_left", return_value=100), patch_all("fetch_listing") as fetch:
            self.assertEqual(venues.refresh_listings(SourceAlertTest.CFG, {}, "2026-12-03"), 0)
        fetch.assert_not_called()


class CrossrefTest(unittest.TestCase):
    def test_keeps_only_the_named_conference(self):
        def item(doi, container, title="KV <i>Cache</i> Accelerator"):
            return {"DOI": doi, "title": [title], "container-title": [container], "author": [{"given": "A", "family": "B"}]}
        data = {"message": {"items": [
            item("10.1145/3695053.1", "Proceedings of the 52nd Annual International Symposium on Computer Architecture"),
            item("10.1109/isca2", "2026 ACM/IEEE 53rd Annual International Symposium on Computer Architecture (ISCA)"),
            item("10.1109/sbac", "International Symposium on Computer Architecture and High Performance Computing (SBAC-PAD)"),
            item("10.1109/hpca", "2026 IEEE International Symposium on High Performance Computer Architecture (HPCA)")]}}
        items = venues.parse_crossref(data, "International Symposium on Computer Architecture", "ISCA", 2026)
        self.assertEqual([i["id"] for i in items], ["isca26-3695053-1", "isca26-isca2"])
        self.assertEqual((items[0]["title"], items[0]["authors"]), ("KV Cache Accelerator", ["A B"]))


class CsconfTest(unittest.TestCase):
    DATA = {"papers": [
        {"title": "Fast KV cache", "authors": [{"name": "A B 0001", "display_name": "A B"}],
         "doi": "10.1145/3731569.3764849", "url": "https://doi.org/10.1145/3731569.3764849",
         "pdf_url": "https://dl.acm.org/doi/pdf/10.1145/3731569.3764849", "arxiv_id": "2601.00001"},
        {"title": "KV cache without preprint", "doi": "10.1145/3731569.3764850",
         "url": "https://doi.org/10.1145/3731569.3764850"}]}

    def test_reads_arxiv_version_and_links_to_publisher(self):
        items = venues.parse_csconf(self.DATA, "SOSP", 2025)
        self.assertEqual([i["id"] for i in items], ["sosp25-3764849", "sosp25-3764850"])
        paper = venues.to_paper({**items[0], "venue": "SOSP 2025", "source_name": "SOSP"})
        self.assertEqual((paper["arxiv_id"], paper["pdf"]), ("2601.00001", "https://arxiv.org/pdf/2601.00001"))
        self.assertEqual(paper["url"], "https://doi.org/10.1145/3731569.3764849")

    def test_vldb_pdf_is_read_directly(self):
        pdf = "https://www.vldb.org/pvldb/vol19/p1-x.pdf"
        entry = venues.parse_csconf({"papers": [{"title": "GPU KV store", "url": pdf, "pdf_url": pdf}]}, "VLDB", 2026)[0]
        self.assertEqual((entry["pdf"], entry["via_arxiv"]), (pdf, False))
        with patch_all("fetch_pdf_text", return_value="Title\nAuthor\nABSTRACT\nWe build\na store."):
            venues.fill_details([entry], 0)
        self.assertEqual(entry["abstract"], "We build a store.")

    def test_prepare_abstracts(self):
        """有编号的批量取摘要；没编号的按标题查，查不到过几天再试；评过的结束。"""
        items = {i["id"]: {**i, "venue": "SOSP 2025", "year": 2025} for i in
                 venues.parse_csconf(self.DATA, "SOSP", 2025)}
        for known, ready_ids, on_arxiv in ((False, ["sosp25-3764849"], 0), (True, [], 1)):
            state = {"pending": {k: dict(v) for k, v in items.items()}}
            stats = {"on_arxiv": 0}
            with patch_all("http_get", return_value=_feed("Fast KV cache", "2601.00001")), \
                    patch_all("ARXIV_API_LIMITER", RateLimiter(0)):
                ready = venues._prepare_abstracts({}, state, list(state["pending"].values()), "2026-12-03",
                                                  venues.DEFAULTS, lambda _id, k=known: k, stats)
            self.assertEqual([e["id"] for e in ready], ready_ids)
            self.assertEqual(stats["on_arxiv"], on_arxiv)
            self.assertEqual(state["pending"]["sosp25-3764850"]["attempts"], 1)

    def test_batch_rotates_between_venues(self):
        pending = {f"{s}{i}": {"id": f"{s}{i}", "source_name": s, "year": 2026} for s in "AB" for i in range(3)}
        got = [e["id"] for e in venues.next_batch(pending, "2026-12-03", 4, {"A": 0, "B": 1})]
        self.assertEqual(got, ["A0", "B0", "A1", "B1"])


class RenderTest(unittest.TestCase):
    def test_venue_papers_rank_within_section_and_keep_link_label(self):
        arxiv_paper = make_paper(deep=DEEP)
        venue_paper = {**venues.to_paper({
            "id": "osdi26-lee", "title": "KVFlow", "url": "https://www.usenix.org/conference/osdi26/presentation/lee",
            "pdf": "https://www.usenix.org/system/files/osdi26-lee.pdf", "venue": "OSDI 2026",
            "source_name": "OSDI", "authors": ["Ann Lee"]}),
            "score": 8.6, "pick_why": "分层 KV", "deep": DEEP, "pick_topic": "Serving"}
        stats = {"fresh": 10, "deep_read_ok": 2}
        _subject, md = render_digest(arxiv_paper, [venue_paper], stats, "2026-12-03", min_pick=8.0)
        self.assertNotIn("会议新论文", md)
        self.assertIn("- **发表**：OSDI 2026", md)
        html = render_email_html(arxiv_paper, [venue_paper], stats, "2026-12-03", 8.0)
        self.assertIn("OSDI ↗", html)
        self.assertNotIn("会议新论文", html)

    def test_archive_page_and_index_link_to_proceedings(self):
        from arxiv_digest.archive import archive_picks, rebuild_papers_index
        paper = {**venues.to_paper({
            "id": "osdi26-lee", "title": "KVFlow", "url": "https://www.usenix.org/conference/osdi26/presentation/lee",
            "pdf": "https://www.usenix.org/system/files/osdi26-lee.pdf", "venue": "OSDI 2026",
            "source_name": "OSDI"}), "score": 8.6, "deep": DEEP, "pick_topic": "Serving"}
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            archive_picks([paper], "2026-12-03")
            rebuild_papers_index()
            page = (Path(tmp) / "papers" / "osdi26-lee.md").read_text(encoding="utf-8")
            index = (Path(tmp) / "papers" / "index.md").read_text(encoding="utf-8")
        self.assertIn("[OSDI](https://www.usenix.org/conference/osdi26/presentation/lee)", page)
        self.assertIn("**发表**：OSDI 2026", page)
        self.assertIn("[KVFlow](https://www.usenix.org/conference/osdi26/presentation/lee)", index)


class ConfigTest(unittest.TestCase):
    def test_venue_sources_validated(self):
        errors, warnings = validate_config({"venues": {"enabled": True, "sources": [
            {"name": "OSDI", "kind": "usenix", "slug": "osdi"},
            {"name": "SOSP", "kind": "acm"},
            {"name": "X", "kind": "mlsys", "filtre": "none"}]}})
        self.assertEqual(len(errors), 1)
        self.assertIn("kind 只能是", errors[0])
        self.assertTrue(any("filtre" in w and "filter" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
