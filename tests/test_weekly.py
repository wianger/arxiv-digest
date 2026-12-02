"""周报"""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from arxiv_digest.weekly import build_weekly_report, render_weekly_html
from helpers import patch_all


class WeeklyTest(unittest.TestCase):
    def test_build_weekly_none_without_data(self):

        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "weekly": {"lookback_days": 7}}
            with patch_all("ROOT", Path(tmp)):
                self.assertIsNone(build_weekly_report(cfg))

    def test_build_weekly_with_data(self):

        tz = timezone(timedelta(hours=8))
        today = datetime.now(UTC).astimezone(tz).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            days = {today: {
                "picked": 1,
                "titles": [{"id": "2610.1", "title": "P", "score": 8.2,
                            "topic": "AI Compiler", "tags": []}],
                "must_read": ["MR"], "stats": {}}}
            (tmp_path / "state" / "digests.json").write_text(
                json.dumps({"version": 1, "days": days}), encoding="utf-8")
            (tmp_path / "state" / "feedback.json").write_text(
                json.dumps({"version": 1, "items": [], "last_summary_count": 0}),
                encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json", "utc_offset_hours": 8},
                   "weekly": {"lookback_days": 7}, "feedback": {}}
            with patch_all("ROOT", tmp_path):
                report = build_weekly_report(cfg)
        self.assertIsNotNone(report)
        subject, md, tg, html = report
        self.assertIn("周报", subject)
        self.assertIn("P", md)
        self.assertIn("WEEKLY DIGEST", html)
        self.assertNotIn("width:640px", html)
        self.assertIn("自检与建议", md)
        self.assertIn("反馈", md)
        self.assertIn("[P](https://arxiv.org/abs/2610.1)", md)  # 入选论文带链接
        self.assertIn("<code>8.2</code>", tg[0])
        self.assertIn('href="https://arxiv.org/abs/2610.1"', tg[0])
        self.assertIn("prefers-color-scheme: dark", html)

    def test_weekly_html_is_mobile_first(self):
        md = ("# arXiv digest 周报\n\n> 本周运行 4 天 · 入选 4 篇\n\n"
              "## 🔭 本周方向\n\n- Serverless 推理下沉\n\n"
              "## 🏆 本周最值得读\n\n- **gKSM**（8.2 分 · Agent Runtime）\n")
        html = render_weekly_html(
            "arXiv digest 周报", md,
            {"range": "2026-10-19 ~ 2026-10-25", "days": 5, "picked": 4,
             "feedback_positive": [], "feedback_negative": []})
        for token in ("viewport", "@media only screen and (max-width:600px)",
                      "w-wrap", "max-width:100%", "本周最值得读", "gKSM"):
            self.assertIn(token, html)
        self.assertNotIn("width:640px", html)


class RedFlagLogTest(unittest.TestCase):
    def test_saved_deduped_and_listed_in_weekly(self):
        from arxiv_digest.archive import save_red_flags
        from arxiv_digest.weekly import weekly_red_flags
        cfg = {"settings": {"state_file": "state/seen.json"}}
        item = {"id": "2612.00001", "title": "AgentOS", "section": "infra",
                "flags": ["no_mechanism"], "score": 5.0, "uncapped_score": 8.4}
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            save_red_flags(cfg, "2026-12-02", [item])
            save_red_flags(cfg, "2026-12-02", [item])          # 同一天重跑不重复记
            save_red_flags(cfg, "2026-12-03", [{**item, "id": "2612.00002"}])
            save_red_flags(cfg, "2026-12-03", [])
            got = weekly_red_flags(cfg, "2026-11-27", "2026-12-03")
        self.assertEqual([(i["date"], i["id"]) for i in got],
                         [("2026-12-02", "2612.00001"), ("2026-12-03", "2612.00002")])
        self.assertEqual(got[0]["uncapped_score"], 8.4)


class WeekOverWeekTest(unittest.TestCase):
    def test_compare_and_rubric_averages(self):
        from arxiv_digest.weekly import rubric_averages, week_over_week
        now = [{"topic": "A", "score": 8.0, "section": "infra",
                "rubric": {"mechanism": 8, "fit": 9, "experiments": 7, "novelty": 8}},
               {"topic": "A", "score": 9.0, "section": "infra",
                "rubric": {"mechanism": 9, "fit": 9, "experiments": 8, "novelty": 7}},
               {"topic": "C", "score": 8.5, "section": "ai"}]           # 旧记录没有分项
        prev = [{"topic": "B", "score": 8.0}, {"topic": "A", "score": 8.0}]
        wow = week_over_week(now, prev)
        self.assertEqual((wow["picked"], wow["prev_picked"], wow["avg"], wow["prev_avg"]),
                         (3, 2, 8.5, 8.0))
        self.assertEqual([(r["topic"], r["now"], r["prev"]) for r in wow["topics"]],
                         [("A", 2, 1), ("C", 1, 0), ("B", 0, 1)])
        avg = rubric_averages(now)
        self.assertEqual(list(avg), ["infra"])
        self.assertEqual(avg["infra"]["n"], 2)
        self.assertEqual(avg["infra"]["items"],
                         [("机制", 8.5), ("契合", 9.0), ("实验", 7.5), ("新意", 7.5)])

    def test_weekly_report_has_comparison_sections(self):
        tz = timezone(timedelta(hours=8))
        today = datetime.now(UTC).astimezone(tz).date()
        last_week = (today - timedelta(days=8)).isoformat()
        rubric = {"mechanism": 8, "fit": 9, "experiments": 7, "novelty": 8}
        days = {
            today.isoformat(): {"picked": 2, "titles": [
                {"id": "1", "title": "P1", "score": 8.5, "topic": "Serving", "section": "infra",
                 "rubric": rubric},
                {"id": "2", "title": "P2", "score": 8.1, "topic": "Serving", "section": "infra",
                 "rubric": rubric}], "stats": {}},
            last_week: {"picked": 1, "titles": [
                {"id": "3", "title": "P3", "score": 8.0, "topic": "Compiler"}], "stats": {}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            (tmp_path / "state" / "digests.json").write_text(
                json.dumps({"version": 1, "days": days}), encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json", "utc_offset_hours": 8},
                   "weekly": {"lookback_days": 7}, "feedback": {}}
            with patch_all("ROOT", tmp_path):
                _subject, md, tg, html = build_weekly_report(cfg)
        self.assertIn("## 📈 和上周对比", md)
        self.assertIn("- 入选 2 篇（上周 1 篇，+1） · 平均 8.3 分（上周 8.0，+0.30）", md)
        self.assertIn("- ↑ Serving：2 篇（上周 0，+2）", md)
        self.assertIn("- ↓ Compiler：0 篇（上周 1，-1）", md)
        self.assertIn("机制 8 · 契合 9 · 实验 7 · 新意 8", md)
        self.assertIn("较上周 +1 篇 · 升温：Serving", tg[0])
        self.assertIn("和上周对比", html)
        self.assertNotIn("P3", md.split("## 📄 本周入选论文")[-1])  # 上周的论文不算进本周
