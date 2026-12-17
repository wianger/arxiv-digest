"""抓取：查询构造、关键词匹配、翻页、抓取窗口"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from arxiv_digest import core
from arxiv_digest.archive import save_digest_record
from arxiv_digest.fetch import (
    _keyword_match,
    build_query,
    fetch_topic,
    plain_title,
)
from arxiv_digest.pipeline import compute_lookback_hours
from helpers import patch_all


class HttpGetRetryTest(unittest.TestCase):
    def _run(self, error):
        sleeps = []
        with mock.patch.object(core.request, "urlopen", side_effect=error), \
                mock.patch.object(core.time, "sleep", side_effect=sleeps.append), \
                mock.patch.object(core, "log"):
            with self.assertRaises(RuntimeError):
                core.http_get("https://example.org", retries=3)
        return sleeps

    def test_network_errors_retry_without_waiting_after_last(self):
        self.assertEqual(self._run(core.URLError("down")), [5, 10])

    def test_rate_limit_waits_then_gives_up(self):
        err = core.HTTPError("https://example.org", 429, "slow down", {"Retry-After": "30"}, None)
        self.assertEqual(self._run(err), [30, 30])

    def test_client_error_not_retried(self):
        err = core.HTTPError("https://example.org", 404, "missing", {}, None)
        with mock.patch.object(core.request, "urlopen", side_effect=err) as urlopen, \
                mock.patch.object(core.time, "sleep") as sleep:
            with self.assertRaises(core.HTTPError):
                core.http_get("https://example.org")
        self.assertEqual((urlopen.call_count, sleep.call_count), (1, 0))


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
                              (r'H\"older and Schr\"{o}dinger', "Hölder and Schrödinger"), (r"Pok\'emon, 100\% AT\&T", "Pokémon, 100% AT&T"),
                              (r"$\ell_2$ Norms", "ℓ_2 Norms"), ("Plain Title", "Plain Title")):
            self.assertEqual(plain_title(raw), expected)


class KeywordMatchTest(unittest.TestCase):
    def test_word_boundary_matching(self):
        self.assertTrue(_keyword_match("an IR level optimization", ["IR"]))
        self.assertFalse(_keyword_match("their first paper", ["IR"]))
        self.assertTrue(_keyword_match("a microVM sandbox", ["microVM"]))
        self.assertTrue(_keyword_match("agent runtime for tools", ["agent runtime"]))
        self.assertFalse(_keyword_match("runtime environment only", ["agent runtime"]))


class FetchPagingTest(unittest.TestCase):
    @staticmethod
    def _page(ids_and_times):
        return [{"id": pid, "published": ts} for pid, ts in ids_and_times]

    def _run(self, pages, max_pages=5):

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
                patch_all("PAGE_SIZE", 2), patch_all("MAX_PAGES", max_pages), \
                mock.patch.object(time, "sleep"):
            got = fetch_topic({"name": "T"}, start, end)
        return got, calls

    def test_pages_until_window_start(self):
        pages = [
            self._page([("a", "2026-12-04T00:00:00Z"), ("b", "2026-12-03T00:00:00Z")]),
            self._page([("c", "2026-12-02T00:00:00Z"), ("d", "2026-11-30T00:00:00Z")]),
            self._page([("e", "2026-11-29T00:00:00Z"), ("f", "2026-11-28T00:00:00Z")]),
        ]
        got, calls = self._run(pages)
        self.assertEqual(sorted(p["id"] for p in got), ["a", "b", "c"])
        self.assertEqual(len(calls), 2)
        self.assertIn("start=2", calls[1])

    def test_stops_on_short_page(self):
        pages = [self._page([("a", "2026-12-04T00:00:00Z")])]
        got, calls = self._run(pages)
        self.assertEqual([p["id"] for p in got], ["a"])
        self.assertEqual(len(calls), 1)

    def test_window_not_covered_raises_instead_of_dropping_papers(self):
        full = [self._page([(f"p{i}a", "2026-12-04T00:00:00Z"), (f"p{i}b", "2026-12-04T00:00:00Z")])
                for i in range(3)]
        with self.assertRaisesRegex(RuntimeError, "3 页"):
            self._run(full, max_pages=3)                   # 安全上限
        with patch_all("budget_left", return_value=60), \
                self.assertRaisesRegex(RuntimeError, "运行时间不够"):
            self._run(full)                                # 时间预算不够：第 2 页前停下


class LookbackTest(unittest.TestCase):
    def test_window_is_96_hours_up_to_120_after_missed_days(self):
        now = datetime(2026, 10, 21, 0, 30, tzinfo=UTC)
        for hours_since, expected in ((None, 96), (24, 96), (90, 102), (500, 120)):
            last = hours_since and (now - timedelta(hours=hours_since)).isoformat()
            self.assertEqual(compute_lookback_hours(last, now), expected)
        self.assertEqual(compute_lookback_hours("not-a-date", now), 96)

    def test_empty_day_digest_records_must_read(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            cfg = {}
            must = [{"title": "OSWorld: Benchmarking Multimodal Agents",
                     "url": "https://arxiv.org/abs/2404.07972"}]
            with patch_all("ROOT", tmp_path):
                save_digest_record(cfg, "2026-10-25", [], must)
                data = json.loads(
                    (tmp_path / "state" / "digests.json").read_text(encoding="utf-8"))
            self.assertEqual(data["days"]["2026-10-25"]["must_read"],
                             ["OSWorld: Benchmarking Multimodal Agents"])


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
            with patch_all("PAGE_SIZE", 1), patch_all("MAX_PAGES", 3), self.assertRaises(RuntimeError):
                fetch.fetch_topic({"name": "t", "keywords": ["x"]}, start, start + timedelta(days=2))
        self.assertEqual(wait.call_count, 3)               # 每页请求前都经过共享限速器
        self.assertEqual({c["timeout"] for c in calls}, {30})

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
