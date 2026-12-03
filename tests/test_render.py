"""渲染：邮件 / Markdown"""
from __future__ import annotations

import unittest

from arxiv_digest.render import render_digest, render_email_html
from helpers import make_paper


class RenderTest(unittest.TestCase):
    def test_email_html_contains_cards_and_escapes(self):
        paper = make_paper(title="Sandbox <script>alert(1)</script>")
        html = render_email_html(paper, [make_paper(id="2", title="B")],
                                      {"fresh": 10, "picked": 2, "deep_read_ok": 2},
                                      {}, "2026-10-20", 7.0)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("arXiv digest", html)
        self.assertIn("今日首选", html)
        self.assertIn("实验 / 数据", html)
        self.assertNotIn("<script>alert", html)

    def test_email_html_must_read_card(self):
        must = [{"title": "TVM", "url": "https://arxiv.org/abs/1802.04799",
                 "kind": "paper", "why": "编译器起点", "reading": "~40 min"}]
        html = render_email_html(make_paper(), [], {"fresh": 3},
                                      {}, "2026-10-20", 7.0, must_read=must)
        self.assertIn("领域必读", html)
        self.assertIn("TVM", html)

    def test_email_dark_mode_and_toc(self):
        html = render_email_html(make_paper(), [make_paper(id="2", title="Second")],
                                       {"fresh": 4, "deep_read_ok": 2}, {}, "2026-12-02", 8.0)
        self.assertIn("prefers-color-scheme: dark", html)
        self.assertIn("今日速览", html)
        self.assertIn('href="#p-2"', html)
        self.assertIn("周三", html)

    def test_markdown_digest_has_deep_fields(self):
        _, md = render_digest(make_paper(), [make_paper(id="2")],
                                    {"fetched": 10, "unique": 10, "fresh": 10, "picked": 2,
                                     "deep_read_ok": 2, "seen_total": 3},
                                    {}, "2026-10-20", min_pick=7.0)
        self.assertIn("arXiv digest", md)
        self.assertIn("机制要点", md)
        self.assertIn("实验/数据", md)
        self.assertIn("局限", md)
