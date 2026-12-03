"""抓取：查询构造、关键词匹配、RSS 回退、翻页、抓取窗口"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from arxiv_digest.archive import save_digest_record
from arxiv_digest.fetch import (
    _keyword_match,
    build_query,
    fetch_topic,
    fetch_topic_rss,
    parse_rss_date,
    plain_title,
)
from arxiv_digest.pipeline import compute_lookback_hours
from helpers import patch_all


class BuildQueryTest(unittest.TestCase):
    def test_query_has_categories_keywords_and_date_window(self):
        topic = {"arxiv_categories": ["cs.OS", "cs.AI"],
                 "keywords": ["sandbox", "agent runtime"]}
        start = datetime(2026, 10, 19, 0, 0, tzinfo=UTC)
        end = datetime(2026, 10, 20, 0, 0, tzinfo=UTC)
        query = build_query(topic, start, end)
        self.assertIn("cat:cs.OS", query)
        self.assertIn('abs:"agent runtime"', query)
        self.assertIn("submittedDate:[202610190000 TO 202610200000]", query)
        self.assertIn(" AND ", query)

    def test_query_without_keywords(self):
        topic = {"arxiv_categories": ["cs.PL"], "keywords": []}
        start = end = datetime(2026, 10, 19, tzinfo=UTC)
        query = build_query(topic, start, end)
        self.assertNotIn("abs:", query)
        self.assertIn("cat:cs.PL", query)


class PlainTitleTest(unittest.TestCase):
    def test_latex_becomes_plain_text(self):
        for raw, expected in ((r"$\mu$Smith: An Agentic Factory", "μSmith: An Agentic Factory"),
                              ("$μ$Smith", "μSmith"), (r"\textbf{Fast} $O(n^{2})$ Attention", "Fast O(n^2) Attention"),
                              (r"$\alpha$-$\beta$ Search", "α-β Search"), ("From $5 to $10 per Token", "From $5 to $10 per Token"),
                              ("Plain Title", "Plain Title")):
            self.assertEqual(plain_title(raw), expected)


class KeywordMatchTest(unittest.TestCase):
    def test_word_boundary_matching(self):
        self.assertTrue(_keyword_match("an IR level optimization", ["IR"]))
        self.assertFalse(_keyword_match("their first paper", ["IR"]))
        self.assertTrue(_keyword_match("a microVM sandbox", ["microVM"]))
        self.assertTrue(_keyword_match("agent runtime for tools", ["agent runtime"]))
        self.assertFalse(_keyword_match("runtime environment only", ["agent runtime"]))


class RssTest(unittest.TestCase):
    def test_parse_rss_date(self):
        dt = parse_rss_date("Tue, 20 Oct 2026 00:00:00 -0400")
        self.assertIsNotNone(dt)
        self.assertEqual(dt.isoformat(), "2026-10-20T04:00:00+00:00")

    def test_parse_rss_date_invalid(self):
        self.assertIsNone(parse_rss_date("not a date"))

    def test_rss_fallback_skips_replace(self):

        xml = """<rss><channel>
          <item><title>New Kernel Work</title><link>https://arxiv.org/abs/2610.11111</link>
            <description>arXiv:2610.11111v1 Announce Type: new Abstract: kernel optimization for GPU.</description>
            <pubDate>Tue, 21 Oct 2026 00:00:00 +0000</pubDate></item>
          <item><title>Old Kernel Work</title><link>https://arxiv.org/abs/2310.22222</link>
            <description>arXiv:2310.22222v3 Announce Type: replace Abstract: kernel optimization for GPU.</description>
            <pubDate>Tue, 21 Oct 2026 00:00:00 +0000</pubDate></item>
        </channel></rss>"""
        topic = {"arxiv_categories": ["cs.OS"], "keywords": ["kernel"]}
        start = datetime(2026, 10, 19, tzinfo=UTC)
        end = datetime(2026, 10, 22, tzinfo=UTC)
        with patch_all("http_get", return_value=xml.encode()):
            papers = fetch_topic_rss(topic, start, end)
            with_replace = fetch_topic_rss(topic, start, end, include_replace=True)
        self.assertEqual([p["id"] for p in papers], ["2610.11111"])
        self.assertEqual(len(with_replace), 2)


class FetchPagingTest(unittest.TestCase):
    @staticmethod
    def _page(ids_and_times):
        return [{"id": pid, "published": ts} for pid, ts in ids_and_times]

    def _run(self, pages, settings):

        calls = []

        def fake_get(url, **kwargs):
            calls.append(url)
            return str(len(calls) - 1).encode()

        start = datetime(2026, 12, 1, tzinfo=UTC)
        end = datetime(2026, 12, 5, tzinfo=UTC)
        with patch_all("http_get", side_effect=fake_get), \
                patch_all("parse_feed",
                                  side_effect=lambda raw: pages[int(raw.decode())]), \
                patch_all("build_query", return_value="q"), \
                mock.patch.object(time, "sleep"):
            got = fetch_topic({"name": "T"}, start, end, settings)
        return got, calls

    def test_pages_until_window_start(self):
        pages = [
            self._page([("a", "2026-12-04T00:00:00Z"), ("b", "2026-12-03T00:00:00Z")]),
            self._page([("c", "2026-12-02T00:00:00Z"), ("d", "2026-11-30T00:00:00Z")]),
            self._page([("e", "2026-11-29T00:00:00Z"), ("f", "2026-11-28T00:00:00Z")]),
        ]
        got, calls = self._run(pages, {"max_results_per_topic": 2, "max_pages_per_topic": 5})
        self.assertEqual(sorted(p["id"] for p in got), ["a", "b", "c"])
        self.assertEqual(len(calls), 2)
        self.assertIn("start=2", calls[1])

    def test_stops_on_short_page_and_respects_cap(self):
        pages = [self._page([("a", "2026-12-04T00:00:00Z")])]
        got, calls = self._run(pages, {"max_results_per_topic": 2})
        self.assertEqual([p["id"] for p in got], ["a"])
        self.assertEqual(len(calls), 1)
        full = [self._page([(f"p{i}a", "2026-12-04T00:00:00Z"), (f"p{i}b", "2026-12-04T00:00:00Z")])
                for i in range(3)]
        got, calls = self._run(full, {"max_results_per_topic": 2, "max_pages_per_topic": 3})
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(got), 6)


class LookbackTest(unittest.TestCase):
    def test_weekday_uses_configured(self):
        now = datetime(2026, 10, 21, 0, 30, tzinfo=UTC)  # 周三
        self.assertEqual(compute_lookback_hours(36, now.weekday(), None, now), 36)

    def test_empty_day_digest_records_must_read(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            cfg = {"settings": {"state_file": "state/seen.json"}}
            must = [{"title": "OSWorld: Benchmarking Multimodal Agents",
                     "url": "https://arxiv.org/abs/2404.07972"}]
            with patch_all("ROOT", tmp_path):
                save_digest_record(cfg, "2026-10-25", [], {"fresh": 0}, must)
                data = json.loads(
                    (tmp_path / "state" / "digests.json").read_text(encoding="utf-8"))
            self.assertEqual(data["days"]["2026-10-25"]["must_read"],
                             ["OSWorld: Benchmarking Multimodal Agents"])

    def test_monday_covers_weekend(self):
        now = datetime(2026, 10, 26, 0, 30, tzinfo=UTC)  # 周一
        self.assertEqual(compute_lookback_hours(36, now.weekday(), None, now), 96)

    def test_missed_days_extend_window(self):
        now = datetime(2026, 10, 21, 0, 30, tzinfo=UTC)
        last = (now - timedelta(hours=60)).isoformat()
        self.assertEqual(compute_lookback_hours(36, now.weekday(), last, now), 72)

    def test_window_capped_at_120(self):
        now = datetime(2026, 10, 21, 0, 30, tzinfo=UTC)
        last = (now - timedelta(hours=500)).isoformat()
        self.assertEqual(compute_lookback_hours(36, now.weekday(), last, now), 120)

    def test_invalid_last_run_falls_back(self):
        now = datetime(2026, 10, 21, 0, 30, tzinfo=UTC)
        self.assertEqual(
            compute_lookback_hours(36, now.weekday(), "not-a-date", now), 36)


class ArxivRateLimitTest(unittest.TestCase):
    def test_pages_share_limiter_and_timeout(self):
        from arxiv_digest import fetch
        page = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2612.00001v1</id>'
                b"<title>T</title><summary>S</summary><published>2026-12-02T00:00:00Z</published>"
                b"</entry></feed>")
        calls = []
        with patch_all("http_get", side_effect=lambda url, **kw: calls.append(kw) or page), \
                mock.patch.object(fetch.ARXIV_API_LIMITER, "wait") as wait:
            start = datetime(2026, 12, 1, tzinfo=UTC)
            fetch.fetch_topic({"name": "t", "keywords": ["x"]}, start, start + timedelta(days=2),
                              {"max_results_per_topic": 1, "max_pages_per_topic": 3,
                               "arxiv_timeout_seconds": 12})
        self.assertEqual(wait.call_count, 3)               # 每页请求前都经过共享限速器
        self.assertEqual({c["timeout"] for c in calls}, {12})

    def test_limiter_spaces_request_starts(self):
        from arxiv_digest.core import RateLimiter
        clock = [100.0]
        slept = []

        def fake_sleep(s):
            slept.append(round(s, 2))
            clock[0] += s

        with mock.patch.object(time, "monotonic", lambda: clock[0]), \
                mock.patch.object(time, "sleep", fake_sleep):
            limiter = RateLimiter(3.0)
            limiter.wait()          # 第一次不等
            clock[0] += 2.5         # 请求本身花了 2.5 秒
            limiter.wait()          # 只需再等 0.5 秒
            clock[0] += 4.0         # 请求花了 4 秒，已超过间隔
            limiter.wait()          # 不用等
        self.assertEqual(slept, [0.5])
