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
from arxiv_digest.render import render_email_html, render_telegram
from arxiv_digest.scoring import score_with_llm
from arxiv_digest.weekly import weekly_run_health, weekly_self_check
from helpers import ROOT, make_paper, patch_all


class PushDedupTest(unittest.TestCase):
    def test_recently_pushed_and_record(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            cfg = {"settings": {"state_file": "state/seen.json", "push_dedup_days": 30}}
            paper = {"id": "2610.26501", "title": "Connection Escrow"}
            with patch_all("ROOT", tmp_path):
                self.assertFalse(recently_pushed(cfg, paper["id"], "2026-10-21"))
                record_pushed(cfg, [paper], "2026-10-20")
                self.assertTrue(recently_pushed(cfg, paper["id"], "2026-10-21"))
                self.assertFalse(recently_pushed(cfg, "2610.99999", "2026-10-21"))
                # 超过 30 天不再拦截
                self.assertFalse(recently_pushed(cfg, paper["id"], "2026-11-25"))

    def test_dedup_does_not_block_never_pushed(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            cfg = {"settings": {"state_file": "state/seen.json", "push_dedup_days": 30}}
            with patch_all("ROOT", tmp_path):
                self.assertFalse(recently_pushed(cfg, "2610.11111", "2026-10-21"))


class EmptyDigestTest(unittest.TestCase):
    def test_email_without_papers_still_has_must_read(self):
        html = render_email_html(
            None, [], {"fresh": 0, "deep_read_ok": 0, "empty_day": True}, {},
            "2026-10-21", 8.0,
            must_read=[{"title": "Kata Containers", "url": "https://katacontainers.io/",
                        "kind": "paper", "why": "VM-level isolation for containers"}])
        self.assertIn("领域必读", html)
        self.assertIn("Kata Containers", html)
        self.assertIn("今日 arXiv 没有新论文", html)
        self.assertIn("公告可能延迟", html)

    def test_telegram_without_papers_still_has_must_read(self):
        messages = render_telegram(
            None, [], {"fresh": 0, "deep_read_ok": 0, "empty_day": True},
            "2026-10-21", 8.0,
            must_read=[{"title": "Kata Containers", "url": "https://katacontainers.io/"}])
        self.assertEqual(len(messages), 1)
        self.assertIn("必读", messages[0]["text"])
        self.assertIn("arXiv 还没有新论文", messages[0]["text"])

    def test_no_picks_on_normal_day_is_not_called_empty_day(self):
        messages = render_telegram(None, [], {"fresh": 450, "deep_read_ok": 0},
                                         "2026-12-02", 8.0,
                                         must_read=[{"title": "K", "url": "https://arxiv.org/abs/1"}])
        self.assertNotIn("还没有新论文", messages[0]["text"])
        self.assertIn("今日没有达标的论文", messages[0]["text"])

    def test_low_score_wording_explains_fallback(self):
        paper = make_paper(score=7.6)
        messages = render_telegram(paper, [], {"fresh": 3, "deep_read_ok": 3},
                                         "2026-10-21", 8.0, low_score=True)
        self.assertIn("无论文达标", messages[0]["text"])
        self.assertIn("供参考", messages[0]["text"])
        self.assertIn("今日最高分", messages[1]["text"])
        html = render_email_html(paper, [], {"fresh": 3}, {}, "2026-10-21",
                                       8.0, low_score=True)
        self.assertIn("未达 8.0 分线", html)


class SameDayRerunTest(unittest.TestCase):
    def test_rerun_after_full_digest_does_not_send_empty_digest(self):

        tz = timezone(timedelta(hours=8))
        today = datetime.now(UTC).astimezone(tz).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            seen_file = tmp_path / "state" / "seen.json"
            seen_file.write_text(json.dumps({
                "version": 1, "papers": {"2610.11111": today},
                "meta": {"last_run_local": today, "empty_day": False}}), encoding="utf-8")
            before = seen_file.read_text(encoding="utf-8")
            paper = make_paper(id="2610.11111")
            with patch_all("ROOT", tmp_path), \
                    patch_all("fetch_topic", return_value=[paper]), \
                    patch_all("fetch_hf_daily", return_value={}), \
                    patch_all("auto_calibrate", return_value=None), \
                    patch_all("deliver") as deliver, \
                    patch_all("notify_telegram"), \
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

        cfg = {"llm": {"provider": "deepseek", "api_key": "k", "retries": 3,
                       "retry_backoff_seconds": 0}}
        set_run_budget(0.001)  # 约 0.06 秒，立刻耗尽
        with patch_all("http_post_json") as post:
            with self.assertRaises(BudgetExceeded):
                llm_chat(cfg, [{"role": "user", "content": "hi"}])
        post.assert_not_called()

    def test_llm_chat_does_not_retry_auth_errors(self):
        from urllib.error import HTTPError

        cfg = {"llm": {"provider": "deepseek", "api_key": "bad", "retries": 3,
                       "retry_backoff_seconds": 0}}
        err = HTTPError("https://x", 401, "Unauthorized", {}, None)
        with patch_all("http_post_json", side_effect=err) as post:
            with self.assertRaises(RuntimeError):
                llm_chat(cfg, [{"role": "user", "content": "hi"}])
        self.assertEqual(post.call_count, 1)

    def test_score_with_llm_circuit_breaker(self):

        cfg = {"llm": {"batch_size": 2, "max_consecutive_batch_failures": 2,
                       "concurrency": 1}}
        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(10)]
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("llm_chat", side_effect=RuntimeError("502")) as chat:
            self.assertEqual(score_with_llm(papers, cfg), {})
        self.assertEqual(chat.call_count, 2)  # 5 批里只试了 2 批就熔断

    def test_score_with_llm_circuit_breaker_parallel(self):
        # 并行时一次发出一整波（concurrency 批），熔断在波与波之间生效
        cfg = {"llm": {"batch_size": 2, "max_consecutive_batch_failures": 2,
                       "concurrency": 3}}
        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(20)]
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("llm_chat", side_effect=RuntimeError("502")) as chat:
            self.assertEqual(score_with_llm(papers, cfg), {})
        self.assertEqual(chat.call_count, 3)  # 10 批里只发了第一波 3 批

    def test_score_with_llm_stops_on_budget(self):

        cfg = {"llm": {"batch_size": 2, "concurrency": 1}}
        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(10)]
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("llm_chat",
                                  side_effect=BudgetExceeded("over")) as chat:
            self.assertEqual(score_with_llm(papers, cfg), {})
        self.assertEqual(chat.call_count, 1)

    def test_deep_read_skips_when_budget_low(self):

        set_run_budget(0.5)  # 30 秒 < 默认 min_budget_seconds 90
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
        snap = timer.snapshot()
        self.assertEqual(snap["stages"], {"fetch": 2.5, "score": 3.5})
        self.assertEqual(snap["total"], 9.0)

    def test_weekly_run_health_and_flags(self):
        records = [
            ("2026-12-01", {"stats": {"timings": {"total": 300, "stages": {"deep": 200, "fetch": 50}},
                                      "deep_sources": {"html": 8, "ar5iv": 1},
                                      "deep_fail_reasons": {"no_fulltext": 2}}}),
            ("2026-12-02", {"stats": {"timings": {"total": 650, "stages": {"deep": 500, "fetch": 60}},
                                      "deep_sources": {"html": 5}, "deep_cached": 2,
                                      "deep_fail_reasons": {"no_fulltext": 2}}}),
            ("2026-12-03", {"stats": {}}),  # 旧记录没有这些字段
        ]
        health = weekly_run_health(records)
        self.assertEqual(health["runs"], 2)
        self.assertEqual(health["avg_seconds"], 475.0)
        self.assertEqual(health["slowest"], ["deep", 350.0])
        self.assertEqual(health["deep_sources"], {"html": 13, "ar5iv": 1})
        self.assertEqual(health["deep_cached"], 2)
        check = weekly_self_check({"settings": {"run_budget_minutes": 12}},
                                        records, [], [], [], [])
        self.assertTrue(any("接近时间预算" in f for f in check["flags"]))
        self.assertTrue(any("取不到全文" in f for f in check["flags"]))


class DigestRecordTest(unittest.TestCase):
    def test_save_digest_record(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = {"settings": {"state_file": "state/seen.json"}}
            picks = [{"id": "2610.1", "title": "P", "score": 8.2,
                      "pick_topic": "AI Compiler", "pick_tags": ["x"], "pick_why": "w"}]
            with patch_all("ROOT", tmp_path):
                save_digest_record(
                    cfg, "2026-10-20", picks,
                    {"fresh": 5, "deep_read_ok": 2, "min_pick": 8.0},
                    [{"title": "MR"}])
                data = json.loads(
                    (tmp_path / "state" / "digests.json").read_text(encoding="utf-8"))
            self.assertEqual(data["days"]["2026-10-20"]["picked"], 1)
            self.assertEqual(data["days"]["2026-10-20"]["must_read"], ["MR"])


class CronJobSetupTest(unittest.TestCase):
    def test_build_job_payload(self):
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "setup_cronjob", ROOT / "tools" / "setup-cronjob.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        job = module.build_job("github_pat_test")["job"]
        self.assertEqual(job["requestMethod"], 1)  # POST
        self.assertIn("actions/workflows/daily.yml/dispatches", job["url"])
        schedule = job["schedule"]
        self.assertEqual(schedule["timezone"], "Asia/Shanghai")
        self.assertEqual(schedule["hours"], [8])
        self.assertEqual(schedule["minutes"], [30])
        self.assertEqual(job["extendedData"]["body"], '{"ref": "main"}')
        headers = job["extendedData"]["headers"]
        self.assertEqual(headers["Authorization"], "Bearer github_pat_test")
        self.assertEqual(headers["Accept"], "application/vnd.github+json")
        self.assertTrue(job["notification"]["onFailure"])


class RerunWithoutNewPicksTest(unittest.TestCase):
    def _ctx(self, meta):
        from arxiv_digest.pipeline import RunContext
        return RunContext(cfg={}, args=None, settings={}, delivery={}, now=None,
                          local_today="2026-12-03", seen={}, meta=meta, start=None,
                          lookback_hours=36, recheck_run=False)

    def test_rules(self):
        from arxiv_digest.pipeline import Selection, rerun_without_new_picks
        pushed = {"last_run_local": "2026-12-03", "empty_day": False}
        infra = make_paper(id="1", section="infra")
        none = Selection([], [], [], [])
        low_only = Selection([infra], [infra], [], ["infra"])
        qualified = Selection([infra], [infra], [], [])
        self.assertTrue(rerun_without_new_picks(self._ctx(pushed), none))
        self.assertTrue(rerun_without_new_picks(self._ctx(pushed), low_only))   # 只有补推的最高分
        self.assertFalse(rerun_without_new_picks(self._ctx(pushed), qualified))  # 有新的达标论文照常推
        self.assertFalse(rerun_without_new_picks(self._ctx({}), none))           # 今天还没推过
        self.assertFalse(rerun_without_new_picks(               # 今天推的是空日必读，有论文了照常推
            self._ctx({"last_run_local": "2026-12-03", "empty_day": True}), none))


class KeepEmptyDayArchiveTest(unittest.TestCase):
    def test_later_digest_is_put_before_the_earlier_one(self):
        from types import SimpleNamespace

        from arxiv_digest.pipeline import Selection, write_outputs
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            path = out_dir / "2026-12-03.md"
            for empty_day, expected in ((True, "new\n\n---\n\nold"), (False, "new")):
                path.write_text("old", encoding="utf-8")
                ctx = SimpleNamespace(cfg={}, stats={}, local_today="2026-12-03", out_dir=lambda: out_dir,
                                      meta={"last_run_local": "2026-12-03", "empty_day": empty_day})
                with patch_all("render_email_html", return_value=""):
                    write_outputs(ctx, Selection([], [], [], []), 8.0, [], SimpleNamespace(md="new"))
                self.assertEqual(path.read_text(encoding="utf-8"), expected)


class CollectBeforeDailyTest(unittest.TestCase):
    def _run(self, argv, token="t"):
        from arxiv_digest.cli import parse_args
        from arxiv_digest.pipeline import prepare_run
        cfg = {"settings": {"state_file": "state/seen.json"},
               "delivery": {"telegram": {"bot_token": token, "chat_id": "1"}}}
        order = []
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)), \
                patch_all("collect_feedback", side_effect=lambda *a: order.append("collect") or 2), \
                patch_all("load_state", side_effect=lambda c: order.append("state") or ({}, {})), \
                patch_all("auto_calibrate", return_value=None), \
                patch_all("refresh_pricing"):
            prepare_run(cfg, parse_args(["--config", str(Path(tmp) / "c.toml")] + argv))
        return order

    def test_daily_collects_feedback_first(self):
        self.assertEqual(self._run([]), ["collect", "state"])
        self.assertEqual(self._run(["--only-if-missed"]), ["collect", "state"])

    def test_skipped_for_dry_run_weekly_or_no_telegram(self):
        self.assertNotIn("collect", self._run(["--dry-run"]))
        self.assertNotIn("collect", self._run(["--weekly"]))
        self.assertNotIn("collect", self._run([], token=""))
