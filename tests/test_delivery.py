"""推送：重试、告警"""
from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from arxiv_digest.core import DELIVERY_RETRIES
from arxiv_digest.delivery import deliver, notify_telegram, send_telegram
from arxiv_digest.store import already_ran_today
from helpers import patch_all


class RetryTest(unittest.TestCase):
    def test_already_ran_today(self):
        self.assertTrue(already_ran_today({"last_run_local": "2026-10-20"}, "2026-10-20"))
        self.assertFalse(already_ran_today({"last_run_local": "2026-10-19"}, "2026-10-20"))
        self.assertFalse(already_ran_today({}, "2026-10-20"))


class DeliveryRetryTest(unittest.TestCase):
    def test_smtp_retried_until_success(self):

        calls = []

        def flaky_smtp(*args, **kwargs):
            calls.append(1)
            if len(calls) < 3:
                raise OSError("smtp timeout")
            return True, "ok"

        cfg = {"delivery": {"channels": ["smtp"], "smtp": {}}}
        with patch_all("send_smtp", side_effect=flaky_smtp), \
                mock.patch.object(time, "sleep"):
            self.assertTrue(deliver(cfg, "s", "md"))
        self.assertEqual(len(calls), 3)

    def test_smtp_gives_up_after_retries(self):

        cfg = {"delivery": {"channels": ["smtp"], "smtp": {}}}
        with patch_all("send_smtp", side_effect=OSError("down")) as m, \
                mock.patch.object(time, "sleep"):
            self.assertFalse(deliver(cfg, "s", "md"))
        self.assertEqual(m.call_count, DELIVERY_RETRIES)


class TelegramSendTest(unittest.TestCase):
    def test_photo_failure_falls_back_to_text(self):
        calls = []

        def fake_post(url, payload, **kw):
            calls.append(url.rsplit("/", 1)[1])
            ok = calls[-1] == "sendMessage" or payload["photo"] == "good"
            return b'{"ok": true}' if ok else b'{"ok": false, "description": "bad photo"}'

        messages = [{"text": "a", "photo": None}, {"text": "b", "photo": "good"}, {"text": "c", "photo": "bad"}]
        with patch_all("http_post_json", side_effect=fake_post), mock.patch.object(time, "sleep"):
            ok, _ = send_telegram({"bot_token": "t", "chat_id": "c"}, messages)
        self.assertTrue(ok)
        self.assertEqual(calls, ["sendMessage", "sendPhoto", "sendPhoto", "sendMessage"])


class AlertMarkerTest(unittest.TestCase):
    def test_notify_marks_github_env(self):
        from unittest import mock

        cfg = {"delivery": {"telegram": {"bot_token": "t", "chat_id": "c"}}}
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / "env"
            env_file.write_text("", encoding="utf-8")
            with patch_all("http_post_json", return_value=b"{}"), \
                    mock.patch.dict("os.environ", {"GITHUB_ENV": str(env_file)}):
                notify_telegram(cfg, "x")
            self.assertIn("ALERT_SENT=1", env_file.read_text(encoding="utf-8"))
            env_file.write_text("", encoding="utf-8")
            with patch_all("http_post_json", side_effect=OSError("down")), \
                    mock.patch.dict("os.environ", {"GITHUB_ENV": str(env_file)}):
                notify_telegram(cfg, "x")
            self.assertEqual(env_file.read_text(encoding="utf-8"), "")
