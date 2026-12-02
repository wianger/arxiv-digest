"""阈值校准与自我迭代"""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from arxiv_digest.calibration import (
    _write_min_pick_score,
    choose_new_threshold,
    compute_calibration,
    feedback_threshold_bias,
    mean_pick_count,
    recommend_threshold,
    save_score_history,
)
from arxiv_digest.core import _merge_extra_keywords
from arxiv_digest.feedback import apply_keyword_suggestions, merge_keyword_hints
from arxiv_digest.regression import regression_drift
from arxiv_digest.weekly import weekly_self_check
from helpers import ROOT, patch_all


class AutoCalibrationTest(unittest.TestCase):
    def test_mean_pick_count(self):
        history = {"days": {"d1": {"deep_scores": [8.0, 7.6, 7.2]},
                             "d2": {"deep_scores": [7.4]}}}
        self.assertEqual(mean_pick_count(history, 7.5), 1.0)
        self.assertEqual(mean_pick_count(history, 7.0), 2.0)

    def test_recommend_threshold(self):
        history = {"days": {
            "d1": {"deep_scores": [8.2, 8.0, 7.7, 7.3]},
            "d2": {"deep_scores": [8.1, 7.8, 7.5, 7.1]},
        }}
        best = recommend_threshold(history, 2.0)
        self.assertIsNotNone(best)
        self.assertEqual(best["mean"], 2.0)
        self.assertEqual(best["threshold"], 7.8)

    def test_choose_new_threshold(self):
        cfg = {"calibration": {"tolerance": 0.8, "hysteresis": 0.3, "max_step": 0.3,
                               "min_threshold": 6.5, "max_threshold": 8.8}}
        self.assertEqual(
            choose_new_threshold(7.5, 0.5, {"threshold": 7.0, "mean": 2.0,
                                                  "score": 0.0}, 2.0, cfg), 7.2)
        self.assertIsNone(
            choose_new_threshold(7.5, 2.2, {"threshold": 7.4, "mean": 2.0,
                                                  "score": 0.2}, 2.0, cfg))
        tight = {"calibration": {"max_step": 0.3, "min_threshold": 7.4,
                                 "max_threshold": 8.8, "tolerance": 0.1,
                                 "hysteresis": 0.0}}
        self.assertEqual(
            choose_new_threshold(7.5, 0.2, {"threshold": 6.6, "mean": 3.0,
                                                  "score": 1.0}, 2.0, tight), 7.4)

    def test_write_min_pick_score(self):

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text("# comment\n[settings]\nmin_pick_score = 7.5\nother = 1\n\n"
                            "[ai]\nmin_pick_score = 8.0  # 独立阈值\n",
                            encoding="utf-8")
            self.assertTrue(_write_min_pick_score(path, 7.2))
            text = path.read_text(encoding="utf-8")
            self.assertIn("[settings]\nmin_pick_score = 7.2\n", text)
            self.assertIn("other = 1", text)
            # [ai] 段的独立阈值不能被一起改掉
            self.assertIn("[ai]\nmin_pick_score = 8.0  # 独立阈值", text)

    def test_write_min_pick_score_real_config(self):
        import tomllib

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text((ROOT / "config.toml").read_text(encoding="utf-8"),
                            encoding="utf-8")
            before = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(_write_min_pick_score(path, 6.9))
            after = tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(after["settings"]["min_pick_score"], 6.9)
            self.assertEqual(after["ai"]["min_pick_score"], before["ai"]["min_pick_score"])


class CalibrationTest(unittest.TestCase):
    def test_compute_calibration(self):
        history = {"days": {
            "2026-10-19": {"deep_scores": [8.4, 8.1, 7.6, 7.2, 6.9]},
            "2026-10-20": {"deep_scores": [8.2, 7.9, 7.4]},
        }}
        rows = compute_calibration(history, [7.0, 8.0])
        self.assertEqual(rows[0]["counts"], [4, 3])
        self.assertEqual(rows[0]["mean"], 3.5)
        self.assertEqual(rows[1]["counts"], [2, 1])
        self.assertEqual(rows[1]["mean"], 1.5)

    def test_compute_calibration_empty(self):
        self.assertEqual(compute_calibration({}, [8.0]), [])

    def test_save_score_history(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = {"settings": {"state_file": "state/seen.json"}}
            fresh = [{"id": "1", "score": 8.4, "deep": {"score": 8.4}},
                     {"id": "2", "score": 6.5},
                     {"id": "3", "score": 7.9, "deep": {"score": 7.9}}]
            with patch_all("ROOT", tmp_path):
                save_score_history(cfg, "2026-10-20", fresh, 8.0, [])
                data = json.loads(
                    (tmp_path / "state" / "score_history.json").read_text(encoding="utf-8"))
            self.assertEqual(data["days"]["2026-10-20"]["deep_scores"], [8.4, 7.9])


class SelfIterationTest(unittest.TestCase):
    def test_feedback_threshold_bias(self):

        today = datetime.now(UTC).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            items = ([{"date": today, "action": "positive", "title": "a"}] * 4
                     + [{"date": today, "action": "negative", "title": "b"}])
            (tmp_path / "state" / "feedback.json").write_text(
                json.dumps({"version": 1, "items": items}), encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "feedback": {"enabled": True, "min_feedback_for_weights": 3,
                                "lookback_days": 30},
                   "calibration": {"feedback_max_bias": 0.2}}
            with patch_all("ROOT", tmp_path):
                bias, stats = feedback_threshold_bias(cfg, today)
            self.assertTrue(stats["applied"])
            self.assertLess(bias, 0)          # 好评多 → 降门槛（负偏置）
            self.assertAlmostEqual(bias, -0.12, places=2)

    def test_feedback_bias_insufficient(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            (tmp_path / "state" / "feedback.json").write_text(
                json.dumps({"version": 1, "items": []}), encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "feedback": {"enabled": True, "min_feedback_for_weights": 3}}
            with patch_all("ROOT", tmp_path):
                bias, stats = feedback_threshold_bias(
                    cfg, datetime.now(UTC).date().isoformat())
            self.assertEqual(bias, 0.0)
            self.assertFalse(stats["applied"])

    def test_merge_keyword_hints(self):
        merged = merge_keyword_hints(
            {"A": ["x"], "B": ["keep"]},
            {"A": ["x", "new1", "new2"], "B": ["bnew"], "C": ["cnew"]},
            max_per_topic=1)
        self.assertEqual(merged["A"], ["x", "new1"])   # 每主题每次最多 1 个
        self.assertEqual(merged["B"], ["keep", "bnew"])
        self.assertEqual(merged["C"], ["cnew"])

    def test_apply_keyword_suggestions_and_merge(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = {"feedback": {"auto_profile": True},
                   "topics": [{"name": "LLM Serving & Inference",
                               "keywords": ["kv cache"]}]}
            with patch_all("ROOT", tmp_path), \
                    patch_all("suggest_topic_keywords",
                                      return_value={"LLM Serving & Inference":
                                                    ["prefill", "decode"]}):
                added = apply_keyword_suggestions(cfg)
                _merge_extra_keywords(cfg)
            self.assertTrue(any("prefill" in a for a in added))
            self.assertIn("prefill", cfg["topics"][0]["keywords"])
            self.assertTrue((tmp_path / "keywords_auto.toml").exists())

    def test_regression_drift(self):
        drifted, mean_diff, max_diff = regression_drift(
            [{"diff": 0.1}, {"diff": -0.2}, {"diff": 0.0}])
        self.assertFalse(drifted)
        self.assertAlmostEqual(mean_diff, 0.1, places=2)
        drifted2, _, _ = regression_drift(
            [{"diff": 1.5}, {"diff": 0.2}], mean_tolerance=0.6, max_tolerance=1.2)
        self.assertTrue(drifted2)

    def test_weekly_self_check_flags(self):
        cfg = {"settings": {"min_pick_score": 8.0}}
        records = [("d1", {"stats": {"low_score": True}})] * 3 + \
                  [("d2", {"stats": {"low_score": False}})]
        picks = [{"score": 8.0, "topic": "LLM Serving"}] * 6 + \
                [{"score": 8.5, "topic": "Training"}]
        check = weekly_self_check(cfg, records, picks, [], [], [])
        self.assertEqual(check["fallback_days"], 3)
        self.assertEqual(check["feedback_total"], 0)
        flags = " ".join(check["flags"])
        self.assertIn("阈值可能偏严", flags)
        self.assertIn("反馈", flags)
        self.assertIn("主题偏科", flags)
