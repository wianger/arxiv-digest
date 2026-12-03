"""多源信号"""
from __future__ import annotations

import unittest

from arxiv_digest.render import render_digest, render_email_html, render_telegram
from arxiv_digest.signals import accepted_venue
from helpers import make_paper


class SignalsTest(unittest.TestCase):
    def test_venue_signal(self):
        self.assertEqual(accepted_venue("Accepted at OSDI 2026"), "OSDI 2026")
        self.assertEqual(accepted_venue("no venue here"), "")

    def test_venue_signal_atc_variants(self):
        # USENIX ATC 从 2026 起转为 ACM SIGOPS 主办，按 comment 里的主办方区分
        self.assertEqual(accepted_venue("Accepted by SIGOPS ATC 2026"),
                         "ACM SIGOPS ATC 2026")
        self.assertEqual(accepted_venue("Accepted at USENIX ATC 2026"),
                         "USENIX ATC 2026")
        self.assertEqual(accepted_venue("Accepted at ATC 2026"),
                         "ATC 2026")

    def test_venue_signal_case_and_context(self):
        self.assertEqual(accepted_venue("accepted to osdi 2026"), "OSDI 2026")
        self.assertEqual(accepted_venue("To appear at ASPLOS 2026"), "ASPLOS 2026")
        self.assertEqual(accepted_venue("MICRO 2025 camera ready"), "MICRO 2025")
        # 普通词组不误判
        self.assertEqual(accepted_venue("fast kernels are fast"), "")
        self.assertEqual(accepted_venue("a micro benchmark"), "")

    def test_venue_shown_in_digest_and_telegram(self):
        paper = make_paper()
        paper["venue"] = "ATC 2026"
        _, md = render_digest(paper, [], {"fresh": 3}, {}, "2026-10-21", 8.0)
        self.assertIn("ATC 2026", md)
        messages = render_telegram(paper, [], {"fresh": 3, "deep_read_ok": 3},
                                         "2026-10-21", 8.0)
        self.assertIn("🎓 ATC 2026", messages[1]["text"])
        html = render_email_html(paper, [], {"fresh": 3}, {}, "2026-10-21", 8.0)
        self.assertIn("ATC 2026", html)
