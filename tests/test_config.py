"""配置：config.toml 校验、本地日期"""
from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from arxiv_digest.cli import main
from arxiv_digest.core import load_config, local_date
from arxiv_digest.delivery import CHANNELS
from helpers import ROOT, patch_all


class ConfigCheckTest(unittest.TestCase):
    def _check(self, cfg):
        from arxiv_digest.config_check import validate_config
        return validate_config(cfg, set(CHANNELS))

    def test_shipped_config_is_clean(self):
        # 新增配置项时要同步加进 config_check.SCHEMA，否则这里会失败
        cfg = load_config(ROOT / "config.toml")
        self.assertEqual(self._check(cfg), ([], []))

    def test_typo_warns_with_suggestion(self):
        errors, warnings = self._check({"settings": {"min_pick_scroe": 8.0}, "llm": {"modle": "x"}})
        self.assertEqual(errors, [])
        self.assertIn("min_pick_score", warnings[0])
        self.assertIn("model", warnings[1])

    def test_type_and_choice_errors(self):
        errors, _ = self._check({
            "settings": {"min_pick_score": "8", "lookback_hours": True, "run_budget_minutes": 12},
            "llm": {"provider": "deepsek", "thinking": "on", "concurrency": 0},
            "deep_read": "oops",
            "delivery": {"channels": ["telegarm", "smtp"], "smtp": {"port": 465, "to": "a@b"},
                         "telegram": {"photo_cards": "yes"}},
            "topics": [{"name": "A", "section": "systems", "keywords": ["x"]},
                       {"name": "A", "arxiv_categories": ["cs.DC"]}, {"keywords": ["y"]}],
        })
        text = "\n".join(errors)
        for needle in ("settings.min_pick_score 应该是数字", "settings.lookback_hours 应该是整数",
                       "deepsek", "llm.thinking", "llm.concurrency 至少为 1",
                       "delivery.telegram.photo_cards 应该是true/false", "deep_read 应该是一个表",
                       "「telegarm」不是支持的渠道", "是不是想写 telegram",
                       "section 只能是 infra 或 ai", "name「A」重复", "第 3 个 缺少 name"):
            self.assertIn(needle, text)
        self.assertNotIn("run_budget_minutes", text)  # 整数可以填在数字字段
        self.assertFalse([e for e in errors if e.startswith("delivery.smtp")])  # to 允许字符串

    def test_main_refuses_invalid_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text('[llm]\nprovider = "deepsek"\n', encoding="utf-8")
            with patch_all("fetch_topic") as fetch:
                self.assertEqual(main(["--config", str(path), "--dry-run"]), 2)
            fetch.assert_not_called()


class LocalDateTest(unittest.TestCase):
    def test_beijing_morning_is_today_not_yesterday(self):
        # 北京时间 2026-12-02 07:30 = UTC 2026-12-01 23:30
        now = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
        self.assertEqual(local_date({}, now).isoformat(), "2026-12-02")
        self.assertEqual(local_date({"settings": {"utc_offset_hours": 0}}, now).isoformat(),
                         "2026-12-01")
