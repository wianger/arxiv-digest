"""状态存储"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from arxiv_digest.store import (
    StateCorruptError,
    already_ran_today,
    load_doc,
    needs_recheck,
    prune_seen,
    save_doc,
)
from helpers import patch_all


class StateTest(unittest.TestCase):
    def test_prune_seen(self):
        seen = {"a": "2026-01-01", "b": "2026-10-20"}
        pruned = prune_seen(seen, 30, "2026-10-20")
        self.assertNotIn("a", pruned)
        self.assertIn("b", pruned)


class StateStoreTest(unittest.TestCase):
    def test_missing_file_and_missing_keys_use_defaults(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            self.assertEqual(load_doc({}, "digests"), {"days": {}})
            save_doc({}, "venues", {"pending": {"中文": {}}})
            self.assertEqual(load_doc({}, "venues"), {"listings": {}, "pending": {"中文": {}}, "done": {}})
            self.assertEqual([p.name for p in (Path(tmp) / "state").iterdir()], ["venues.json"])  # 没有残留临时文件

    def test_corrupt_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            state = Path(tmp) / "state"
            state.mkdir()
            for name in ("digests", "seen", "pushed"):
                (state / f"{name}.json").write_text("{broken", encoding="utf-8")
            self.assertEqual(load_doc({}, "digests"), {"days": {}})            # 普通文件：备份后按空状态处理
            self.assertEqual(len(list(state.glob("digests.json.corrupt-*"))), 1)
            for name in ("seen", "pushed"):                                     # 关键文件：停止运行，避免重复推送
                with self.assertRaises(StateCorruptError):
                    load_doc({}, name)
            (state / "seen.json").write_text("[]", encoding="utf-8")
            with self.assertRaises(StateCorruptError):
                load_doc({}, "seen")


class RecheckTest(unittest.TestCase):
    def test_already_ran_today(self):
        self.assertTrue(already_ran_today({"last_run_local": "2026-10-20"}, "2026-10-20"))
        self.assertFalse(already_ran_today({"last_run_local": "2026-10-19"}, "2026-10-20"))
        self.assertFalse(already_ran_today({}, "2026-10-20"))

    def test_empty_day_triggers_recheck(self):
        meta = {"last_run_local": "2026-10-27", "empty_day": True}
        self.assertTrue(needs_recheck(meta, "2026-10-27"))
        self.assertFalse(needs_recheck({"last_run_local": "2026-10-27"}, "2026-10-27"))
        self.assertFalse(needs_recheck(meta, "2026-10-28"))
