"""状态存储"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arxiv_digest.archive import recently_pushed
from arxiv_digest.store import (
    STATE_DOCS,
    StateCorruptError,
    StateDoc,
    _load_json,
    _save_json,
    is_empty_day_recheck,
    load_doc,
    load_state,
    prune_seen,
    save_doc,
)
from helpers import ROOT, patch_all


class StateTest(unittest.TestCase):
    def test_prune_seen(self):
        seen = {"a": "2026-01-01", "b": "2026-10-20"}
        pruned = prune_seen(seen, 30, "2026-10-20")
        self.assertNotIn("a", pruned)
        self.assertIn("b", pruned)


class StateStoreTest(unittest.TestCase):
    def _cfg(self, tmp):
        return {"settings": {"state_file": "state/seen.json"}}

    def test_missing_file_returns_default_with_version(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            data = load_doc(self._cfg(tmp), "digests")
        self.assertEqual(data, {"days": {}, "version": 1})

    def test_missing_keys_filled_and_version_stamped(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            path = Path(tmp) / "state" / "tg_messages.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"messages": {"1": {}}}), encoding="utf-8")
            data = load_doc(self._cfg(tmp), "tg_messages")
            self.assertEqual(data["offset"], 0)
            self.assertEqual(data["messages"], {"1": {}})
            save_doc(self._cfg(tmp), "tg_messages", {"messages": {}, "offset": 5})
            saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["offset"], 5)

    def test_migration_runs_in_order(self):
        doc = StateDoc("x.json", {"items": []}, version=3, migrations=(
            lambda d: {**d, "items": d.pop("list", [])},
            lambda d: {**d, "items": [i * 10 for i in d["items"]]},
        ))
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)), \
                mock.patch.dict(STATE_DOCS, {"x": doc}):
            path = Path(tmp) / "state" / "x.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"version": 1, "list": [1, 2]}), encoding="utf-8")
            data = load_doc(self._cfg(tmp), "x")
        self.assertEqual(data["items"], [10, 20])
        self.assertEqual(data["version"], 3)

    def test_newer_version_refuses_to_load(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            path = Path(tmp) / "state" / "digests.json"
            path.parent.mkdir()
            path.write_text(json.dumps({"version": 9, "days": {}}), encoding="utf-8")
            with self.assertRaises(StateCorruptError):
                load_doc(self._cfg(tmp), "digests")

    def test_critical_non_object_raises(self):
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            path = Path(tmp) / "state" / "pushed.json"
            path.parent.mkdir()
            path.write_text("[1, 2]", encoding="utf-8")
            with self.assertRaises(StateCorruptError):
                load_doc(self._cfg(tmp), "pushed")

    def test_every_state_file_is_registered(self):
        known = {doc.filename for doc in STATE_DOCS.values()}
        for path in (ROOT / "state").glob("*.json"):
            self.assertIn(path.name, known, f"{path.name} 未在 STATE_DOCS 登记")


class AtomicStateTest(unittest.TestCase):
    def test_save_json_atomic_and_roundtrip(self):

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state" / "x.json"
            _save_json(path, {"a": 1})
            _save_json(path, {"a": 2, "中文": "ok"})
            self.assertEqual(_load_json(path, {}), {"a": 2, "中文": "ok"})
            self.assertEqual([p.name for p in path.parent.iterdir()], ["x.json"])

    def test_corrupt_noncritical_backs_up_and_defaults(self):

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feedback.json"
            path.write_text('{"items": [', encoding="utf-8")
            self.assertEqual(_load_json(path, {"items": []}), {"items": []})
            backups = list(Path(tmp).glob("feedback.json.corrupt-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), '{"items": [')

    def test_corrupt_seen_raises(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            (tmp_path / "state" / "seen.json").write_text("<<<<<<< HEAD\n", encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json"}}
            with patch_all("ROOT", tmp_path):
                with self.assertRaises(StateCorruptError):
                    load_state(cfg)
                (tmp_path / "state" / "pushed.json").write_text("{", encoding="utf-8")
                with self.assertRaises(StateCorruptError):
                    recently_pushed(cfg, "2610.12345", "2026-12-02")


class RecheckTest(unittest.TestCase):
    def test_empty_day_triggers_recheck(self):
        meta = {"last_run_local": "2026-10-27", "empty_day": True}
        self.assertTrue(is_empty_day_recheck(meta, "2026-10-27"))
        self.assertFalse(is_empty_day_recheck(
            {"last_run_local": "2026-10-27"}, "2026-10-27"))
        self.assertFalse(is_empty_day_recheck(meta, "2026-10-28"))
