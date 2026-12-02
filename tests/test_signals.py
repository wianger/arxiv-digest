"""多源信号"""
from __future__ import annotations

import unittest

from arxiv_digest.feedback import feedback_issue_url, parse_feedback_issue
from arxiv_digest.render import render_digest, render_email_html, render_telegram
from arxiv_digest.signals import signal_boost, venue_signal
from helpers import make_paper


class SignalsTest(unittest.TestCase):
    def test_venue_signal(self):
        cfg = {"signals": {"venue_boost": True}}
        boost, venue = venue_signal("Accepted at OSDI 2026", cfg)
        self.assertGreater(boost, 0)
        self.assertEqual(venue, "OSDI 2026")
        self.assertEqual(venue_signal("no venue here", cfg), (0.0, ""))

    def test_venue_signal_atc_variants(self):
        cfg = {"signals": {"venue_boost": True}}
        # USENIX ATC 从 2026 起转为 ACM SIGOPS 主办，按 comment 里的主办方区分
        self.assertEqual(venue_signal("Accepted by SIGOPS ATC 2026", cfg),
                         (0.3, "ACM SIGOPS ATC 2026"))
        self.assertEqual(venue_signal("Accepted at USENIX ATC 2026", cfg),
                         (0.3, "USENIX ATC 2026"))
        self.assertEqual(venue_signal("Accepted at ATC 2026", cfg),
                         (0.3, "ATC 2026"))

    def test_venue_signal_case_and_context(self):
        cfg = {"signals": {"venue_boost": True}}
        self.assertEqual(venue_signal("accepted to osdi 2026", cfg)[1], "OSDI 2026")
        self.assertEqual(venue_signal("To appear at ASPLOS 2026", cfg)[1], "ASPLOS 2026")
        self.assertEqual(venue_signal("MICRO 2025 camera ready", cfg)[1], "MICRO 2025")
        # 普通词组不误判
        self.assertEqual(venue_signal("fast kernels are fast", cfg), (0.0, ""))
        self.assertEqual(venue_signal("a micro benchmark", cfg), (0.0, ""))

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

    def test_signal_boost_citations(self):
        cfg = {"signals": {"venue_boost": False, "max_total_boost": 0.6}}
        boost, notes = signal_boost(cfg, {"comment": "", "s2": {"citations": 100}})
        self.assertAlmostEqual(boost, 0.2, places=2)
        self.assertTrue(notes)

    def test_parse_feedback_issue(self):
        self.assertEqual(parse_feedback_issue("feedback: good 2610.25219"),
                         ("positive", "2610.25219"))
        self.assertEqual(parse_feedback_issue("Feedback: bad 2501.01234"),
                         ("negative", "2501.01234"))
        self.assertIsNone(parse_feedback_issue("random issue"))

    def test_feedback_issue_url(self):
        url = feedback_issue_url({"feedback": {"repo": "me/repo"}},
                                       {"id": "2610.1", "title": "T"}, "good")
        self.assertIn("github.com/me/repo/issues/new", url)
        self.assertIn("2610.1", url)
