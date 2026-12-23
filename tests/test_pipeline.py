"""主流程：去重、空日、同日重跑、时间预算、运行记录"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from arxiv_digest.archive import recently_pushed, record_pushed, save_digest_record
from arxiv_digest.cli import main
from arxiv_digest.core import StageTimer
from arxiv_digest.fulltext import deep_read_candidates
from arxiv_digest.llm import BudgetExceeded, llm_chat, set_run_budget
from arxiv_digest.render import render_email_html
from arxiv_digest.scoring import score_with_llm
from helpers import ROOT, make_paper, patch_all


class PushDedupTest(unittest.TestCase):
    def test_recently_pushed_and_record(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            paper = {"id": "2610.26501", "title": "Connection Escrow"}
            with patch_all("ROOT", tmp_path):
                self.assertFalse(recently_pushed(paper["id"], "2026-10-21"))
                record_pushed([paper], "2026-10-20")
                self.assertTrue(recently_pushed(paper["id"], "2026-10-21"))
                self.assertFalse(recently_pushed("2610.99999", "2026-10-21"))
                # 超过 30 天不再拦截
                self.assertFalse(recently_pushed(paper["id"], "2026-11-25"))

    def test_dedup_does_not_block_never_pushed(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            with patch_all("ROOT", tmp_path):
                self.assertFalse(recently_pushed("2610.11111", "2026-10-21"))


class EmptyDigestTest(unittest.TestCase):
    def test_email_without_papers_still_has_must_read(self):
        html = render_email_html(
            None, [], {"fresh": 0, "deep_read_ok": 0, "empty_day": True}, "2026-10-21", 8.0,
            must_read=[{"title": "Kata Containers", "url": "https://katacontainers.io/",
                        "kind": "paper", "why": "VM-level isolation for containers"}])
        self.assertIn("领域必读", html)
        self.assertIn("Kata Containers", html)
        self.assertIn("今日 arXiv 没有新论文", html)
        self.assertIn("公告可能延迟", html)

    def test_no_picks_on_normal_day_is_not_called_empty_day(self):
        html = render_email_html(None, [], {"fresh": 450, "deep_read_ok": 0}, "2026-12-02", 8.0,
                                 must_read=[{"title": "K", "url": "https://arxiv.org/abs/1"}])
        self.assertNotIn("今日 arXiv 没有新论文", html)


class SameDayRerunTest(unittest.TestCase):
    def test_rerun_after_full_digest_does_not_send_empty_digest(self):

        tz = timezone(timedelta(hours=8))
        today = datetime.now(UTC).astimezone(tz).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            seen_file = tmp_path / "state" / "seen.json"
            seen_file.write_text(json.dumps({
                "papers": {"2610.11111": today},
                "meta": {"last_run_local": today, "empty_day": False}}), encoding="utf-8")
            before = seen_file.read_text(encoding="utf-8")
            paper = make_paper(id="2610.11111")
            with patch_all("ROOT", tmp_path), \
                    mock.patch.dict("os.environ", {"DEEPSEEK_API_KEY": "k"}), \
                    patch_all("fetch_topic", return_value=[paper]), \
                    patch_all("fetch_code_links", return_value={}), \
                    patch_all("deliver") as deliver, \
                    patch_all("notify"), \
                    mock.patch.object(time, "sleep"):
                rc = main(["--config", str(ROOT / "config.toml")])
            self.assertEqual(rc, 0)
            deliver.assert_not_called()
            self.assertEqual(seen_file.read_text(encoding="utf-8"), before)
            self.assertFalse((tmp_path / "output").exists())


class RunBudgetTest(unittest.TestCase):
    def tearDown(self):
        set_run_budget(None)

    def test_llm_chat_stops_when_budget_exhausted(self):

        cfg = {"llm": {"api_key": "k"}}
        set_run_budget(0.001)  # 约 0.06 秒，立刻耗尽
        with patch_all("http_post_json") as post:
            with self.assertRaises(BudgetExceeded):
                llm_chat(cfg, [{"role": "user", "content": "hi"}])
        post.assert_not_called()

    def test_llm_chat_does_not_retry_auth_errors(self):
        from urllib.error import HTTPError

        cfg = {"llm": {"api_key": "bad"}}
        err = HTTPError("https://x", 401, "Unauthorized", {}, None)
        with patch_all("http_post_json", side_effect=err) as post:
            with self.assertRaises(RuntimeError):
                llm_chat(cfg, [{"role": "user", "content": "hi"}])
        self.assertEqual(post.call_count, 1)

    def test_score_with_llm_circuit_breaker(self):

        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(10)]
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("SCORE_BATCH", 2), patch_all("SCORE_WORKERS", 1), \
                patch_all("llm_chat", side_effect=RuntimeError("502")) as chat:
            self.assertEqual(score_with_llm(papers, {}), {})
        self.assertEqual(chat.call_count, 2)  # 5 批里只试了 2 批就熔断

    def test_score_with_llm_circuit_breaker_parallel(self):
        # 并行时一次发出一整波（concurrency 批），熔断在波与波之间生效
        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(20)]
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("SCORE_BATCH", 2), patch_all("SCORE_WORKERS", 3), \
                patch_all("llm_chat", side_effect=RuntimeError("502")) as chat:
            self.assertEqual(score_with_llm(papers, {}), {})
        self.assertEqual(chat.call_count, 3)  # 10 批里只发了第一波 3 批

    def test_score_with_llm_stops_on_budget(self):

        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(10)]
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("SCORE_BATCH", 2), patch_all("SCORE_WORKERS", 1), \
                patch_all("llm_chat",
                                  side_effect=BudgetExceeded("over")) as chat:
            self.assertEqual(score_with_llm(papers, {}), {})
        self.assertEqual(chat.call_count, 1)

    def test_deep_read_skips_when_budget_low(self):

        set_run_budget(0.5)  # 30 秒 < 90
        papers = [make_paper(id="2610.11111"), make_paper(id="2610.22222")]
        with patch_all("_deep_prompt", return_value="sys"), \
                patch_all("fetch_fulltext") as fetch:
            self.assertEqual(deep_read_candidates({}, papers), 0)
        fetch.assert_not_called()


class RunHealthTest(unittest.TestCase):
    def test_stage_timer(self):
        ticks = iter([0.0, 2.0, 5.5, 6.0, 9.0])
        timer = StageTimer(clock=lambda: next(ticks))
        timer.mark("fetch")   # 2.0
        timer.mark("score")   # 3.5
        timer.mark("fetch")   # +0.5
        self.assertEqual(timer.stages, {"fetch": 2.5, "score": 3.5})
        self.assertEqual(timer.summary(), "抓取 2s · 打分 4s · 总计 9s")


class DigestRecordTest(unittest.TestCase):
    def test_save_digest_record(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            picks = [{"id": "2610.1", "title": "P", "score": 8.2,
                      "pick_topic": "AI Compiler", "pick_tags": ["x"], "pick_why": "w"}]
            with patch_all("ROOT", tmp_path):
                save_digest_record(
                    "2026-10-20", picks, [{"title": "MR"}])
                data = json.loads(
                    (tmp_path / "state" / "digests.json").read_text(encoding="utf-8"))
            self.assertEqual(data["days"]["2026-10-20"]["picked"], 1)
            self.assertEqual(data["days"]["2026-10-20"]["must_read"], ["MR"])
            with patch_all("ROOT", tmp_path):                    # 空日：没有入选论文也记必读
                save_digest_record("2026-10-25", [], [{"title": "OSWorld"}])
                data = json.loads((tmp_path / "state" / "digests.json").read_text(encoding="utf-8"))
            self.assertEqual(data["days"]["2026-10-25"]["must_read"], ["OSWorld"])


class RerunWithoutNewPicksTest(unittest.TestCase):
    def _ctx(self, meta):
        from arxiv_digest.pipeline import RunContext
        return RunContext(cfg={}, args=None, now=None,
                          local_today="2026-12-03", seen={}, meta=meta, start=None,
                          lookback_hours=36, recheck_run=False)

    def test_rules(self):
        from arxiv_digest.pipeline import Selection, rerun_without_new_picks
        pushed = {"last_run_local": "2026-12-03", "empty_day": False}
        infra = make_paper(id="1", section="infra")
        none = Selection([])
        qualified = Selection([infra])
        self.assertTrue(rerun_without_new_picks(self._ctx(pushed), none))
        self.assertFalse(rerun_without_new_picks(self._ctx(pushed), qualified))  # 有新的达标论文照常推
        self.assertFalse(rerun_without_new_picks(self._ctx({}), none))           # 今天还没推过
        self.assertFalse(rerun_without_new_picks(               # 今天推的是空日必读，有论文了照常推
            self._ctx({"last_run_local": "2026-12-03", "empty_day": True}), none))


class HeldPapersTest(unittest.TestCase):
    """达标但超出每日篇数的论文顺延到后面几天。"""

    def _day(self, day, papers, seen_day=None):
        from types import SimpleNamespace

        from arxiv_digest.context import Thresholds
        from arxiv_digest.stages import save_held, select_picks
        ctx = SimpleNamespace(cfg={"topics": [], "settings": {"max_daily_picks": 3}}, stats={}, local_today=day,
                              args=SimpleNamespace(dry_run=False))
        sel = select_picks(ctx, papers, Thresholds(8.0, 8.0))
        record_pushed(sel.picks, day)
        save_digest_record(day, sel.picks)
        save_held(ctx, sel.overflow)
        return [p["id"] for p in sel.picks]

    def test_overflow_is_pushed_on_later_days(self):
        papers = [make_paper(id=str(i), title=f"Paper {i}", section="infra", score=9 - i / 10) for i in range(8)]
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            self.assertEqual(self._day("2026-12-04", papers), ["0", "1", "2"])
            self.assertEqual(self._day("2026-12-04", []), [])                     # 同一天重跑不多推
            new = make_paper(id="new", title="New", section="infra", score=8.65)
            self.assertEqual(self._day("2026-12-05", [new]), ["3", "new", "4"])    # 和新论文一起按分数排
            self.assertEqual(self._day("2027-01-20", []), ["5", "6", "7"])        # 不按天数过期，一直参加比较

    def test_venue_paper_later_posted_on_arxiv_is_not_pushed_again(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            save_digest_record("2026-12-01", [make_paper(id="osdi26-x", title="Fast: KV Cache", source="venue")])
            again = make_paper(id="2612.1", title="FAST: KV cache", section="infra")
            self.assertEqual(self._day("2026-12-03", [again]), [])

    def test_below_threshold_is_never_pushed(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            self.assertEqual(self._day("2026-12-04", [make_paper(id="1", section="infra", score=7.9)]), [])


class AllScoringFailedTest(unittest.TestCase):
    def test_nothing_recorded_so_later_runs_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with patch_all("ROOT", tmp_path), \
                    mock.patch.dict("os.environ", {"DEEPSEEK_API_KEY": "k"}), \
                    patch_all("fetch_topic", return_value=[make_paper(id="2612.00001")]), \
                    patch_all("fetch_code_links", return_value={}), \
                    patch_all("llm_chat", side_effect=RuntimeError("down")), \
                    patch_all("deliver") as deliver, patch_all("notify") as notify:
                self.assertEqual(main(["--config", str(ROOT / "config.toml")]), 1)
            deliver.assert_not_called()
            notify.assert_called_once()
            self.assertFalse((tmp_path / "state" / "seen.json").exists())


class NoFulltextAtAllTest(unittest.TestCase):
    def _run(self, count):
        papers = [make_paper(id=f"2612.{i:05d}", section="infra") for i in range(count)]
        picks = json.dumps({"picks": [{"id": p["id"], "score": 8.5} for p in papers]})
        for p in papers:
            p.pop("deep")
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)), \
                mock.patch.dict("os.environ", {"DEEPSEEK_API_KEY": "k"}), patch_all("fetch_topic", return_value=papers), \
                patch_all("fetch_code_links", return_value={}), patch_all("llm_chat", return_value=picks), \
                patch_all("fetch_fulltext", return_value=None), patch_all("process_venues", side_effect=OSError), \
                patch_all("pick_must_read", return_value=[{"title": "K", "url": "https://arxiv.org/abs/1"}]), \
                patch_all("deliver", return_value=True) as deliver, patch_all("notify"), \
                mock.patch.object(time, "sleep"):
            rc = main(["--config", str(ROOT / "config.toml")])
        return rc, deliver.call_count

    def test_retries_later_unless_only_a_few_papers(self):
        self.assertEqual(self._run(12), (1, 0))
        self.assertEqual(self._run(3), (0, 1))   # 只有几篇读不到时照常出日报

    def test_few_unreadable_leftovers_count_as_a_day_without_new_papers(self):
        with patch_all("run_empty_day", return_value=0) as empty:
            self._run(2)
        empty.assert_called_once()


class SecondDigestSameDayTest(unittest.TestCase):
    def test_must_read_of_the_first_digest_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            save_digest_record("2026-12-03", [], [{"title": "MR"}])
            save_digest_record("2026-12-03", [make_paper(id="1")], [])
            day = json.loads((Path(tmp) / "state" / "digests.json").read_text(encoding="utf-8"))["days"]["2026-12-03"]
        self.assertEqual((day["must_read"], day["picked"]), (["MR"], 1))


class WeeklyDeliveryTest(unittest.TestCase):
    def test_failed_delivery_fails_the_run(self):
        from types import SimpleNamespace

        from arxiv_digest.pipeline import run_weekly
        with patch_all("deliver", return_value=False), \
                patch_all("build_weekly_report", return_value=("s", "m", "h")):
            ctx = SimpleNamespace(cfg={}, args=SimpleNamespace(dry_run=False), local_today="x")
            self.assertEqual(run_weekly(ctx), 1)


class MostTopicsFailedTest(unittest.TestCase):
    NOW = datetime(2026, 12, 3, tzinfo=UTC)

    def test_retry_later_only_when_more_than_half_fail(self):
        from types import SimpleNamespace

        from arxiv_digest.pipeline import fetch_candidates

        def fetch(topic, *args):
            if topic["bad"]:
                raise OSError("429")
            return [make_paper()]
        for bad, gives_up in ((3, True), (2, False)):
            ctx = SimpleNamespace(cfg={"topics": [{"name": str(i), "bad": i < bad} for i in range(4)]},
                                  stats={"fetched": 0}, timer=StageTimer(), start=self.NOW, now=self.NOW, meta={})
            with patch_all("fetch_topic", side_effect=fetch), patch_all("FETCH_COOLDOWN", 0):
                self.assertEqual(fetch_candidates(ctx) is None, gives_up)
            self.assertEqual("0" in ctx.failed_topics, True)

    def test_failed_topics_are_retried_once_after_a_cooldown(self):
        from types import SimpleNamespace

        from arxiv_digest.pipeline import fetch_candidates
        calls = []

        def fetch(topic, *args):
            calls.append(topic["name"])
            if topic["name"] == "b" and calls.count("b") == 1:
                raise OSError("429")
            return [make_paper(id=topic["name"])]

        def run(budget):
            calls.clear()
            ctx = SimpleNamespace(cfg={"topics": [{"name": n} for n in "abc"]}, stats={"fetched": 0},
                                  timer=StageTimer(), start=self.NOW, now=self.NOW, meta={}, failed_topics=[])
            with patch_all("fetch_topic", side_effect=fetch), patch_all("FETCH_COOLDOWN", 0), \
                    patch_all("budget_left", return_value=budget):
                return ctx, fetch_candidates(ctx)
        ctx, got = run(1400)
        self.assertEqual((calls, set(got), ctx.failed_topics), (["a", "b", "c", "b"], {"a", "b", "c"}, []))
        ctx, got = run(600)                                         # 时间不够：不等，留给打分和精读
        self.assertEqual((calls, set(got), ctx.failed_topics), (["a", "b", "c"], {"a", "c"}, ["b"]))
