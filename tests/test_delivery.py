"""推送：重试、告警"""
from __future__ import annotations

import time
import unittest
from email import message_from_string
from unittest import mock

from arxiv_digest import delivery
from arxiv_digest.core import DELIVERY_RETRIES
from arxiv_digest.delivery import deliver, notify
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

        cfg = {"delivery": {"smtp": {}}}
        with patch_all("send_smtp", side_effect=flaky_smtp), \
                mock.patch.object(time, "sleep"):
            self.assertTrue(deliver(cfg, "s", "md"))
        self.assertEqual(len(calls), 3)

    def test_smtp_gives_up_after_retries(self):

        cfg = {"delivery": {"smtp": {}}}
        with patch_all("send_smtp", side_effect=OSError("down")) as m, \
                mock.patch.object(time, "sleep"):
            self.assertFalse(deliver(cfg, "s", "md"))
        self.assertEqual(m.call_count, DELIVERY_RETRIES)


class NotifyTest(unittest.TestCase):
    def test_alert_is_mailed_and_failure_is_ignored(self):
        with patch_all("send_smtp") as m:
            notify({"delivery": {"smtp": {"host": "h"}}}, "出错了")
        self.assertEqual(m.call_args.args[0], {"host": "h"})
        self.assertIn("出错了", m.call_args.args)
        with patch_all("send_smtp", side_effect=OSError("down")):
            notify({}, "x")


class MessageShapeTest(unittest.TestCase):
    def _sent(self, **kwargs):
        conf = {"host": "h", "username": "u@x", "password": "p"}
        with mock.patch.object(delivery.smtplib, "SMTP_SSL") as smtp:
            delivery.send_smtp(conf, "主题", "# 标题\n[链接](https://example.org)", **kwargs)
        return message_from_string(smtp.return_value.__enter__.return_value.sendmail.call_args.args[2])

    def test_alert_is_plain_text(self):
        msg = self._sent()
        self.assertEqual(msg.get_content_type(), "text/plain")
        self.assertFalse(msg.is_multipart())

    def test_digest_has_plain_and_html(self):
        msg = self._sent(html_body="<p>hi</p>")
        self.assertEqual([p.get_content_type() for p in msg.walk()],
                         ["multipart/alternative", "text/plain", "text/html"])

    def test_inline_images_wrap_in_related(self):
        msg = self._sent(html_body="<p>hi</p>", inline_images=[{"data": b"\x89PNG", "ctype": "image/png", "cid": "f1@x"}])
        self.assertEqual([p.get_content_type() for p in msg.walk()],
                         ["multipart/related", "multipart/alternative", "text/plain", "text/html", "image/png"])
        self.assertEqual(list(msg.walk())[-1]["Content-ID"], "<f1@x>")
