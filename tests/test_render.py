"""渲染：邮件 / TG / Markdown"""
from __future__ import annotations

import unittest

from arxiv_digest.render import join_with_limit, render_digest, render_email_html, render_telegram
from arxiv_digest.render.telegram import CAPTION_LIMIT, visible_length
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

    def test_telegram_returns_detailed_message_per_paper(self):
        paper = make_paper(title="A & B <c>")
        messages = render_telegram(paper, [make_paper(id="2")],
                                         {"fresh": 5, "picked": 2, "deep_read_ok": 2},
                                         "2026-10-20", 7.0)
        self.assertEqual(len(messages), 3)  # 1 概览 + 2 篇
        texts = [m["text"] for m in messages]
        text = "\n".join(texts)
        self.assertIn("<b>", text)
        self.assertIn("&amp;", text)
        self.assertNotIn("<c>", text)
        for one in texts:
            self.assertLessEqual(len(one.encode("utf-8")), 3900)
        self.assertIn("实验", texts[1])
        self.assertIn("blockquote", texts[1])
        self.assertIsNone(messages[0]["photo"])

    def test_telegram_card_order_and_overview_groups(self):
        ai = make_paper(id="a1", title="AI first")
        ai["section"] = "ai"
        infra = make_paper(id="i1", title="Infra second")
        messages = render_telegram(ai, [infra], {"fresh": 2, "deep_read_ok": 2},
                                         "2026-12-02", 8.0, photo_cards=False)
        self.assertIn("AI first", messages[1]["text"])
        self.assertIn("Infra second", messages[2]["text"])
        # 概览目录按板块分组，AI Infra 在前
        overview = messages[0]["text"]
        self.assertLess(overview.index("Infra second"), overview.index("AI first"))

    def test_email_dark_mode_and_toc(self):
        html = render_email_html(make_paper(), [make_paper(id="2", title="Second")],
                                       {"fresh": 4, "deep_read_ok": 2}, {}, "2026-12-02", 8.0)
        self.assertIn("prefers-color-scheme: dark", html)
        self.assertIn("今日速览", html)
        self.assertIn('href="#p-2"', html)
        self.assertIn("周三", html)

    def test_telegram_photo_caption(self):
        paper = make_paper()
        paper["figure"] = {"url": "https://img.example/fig.png",
                           "caption": "Overview of the architecture"}
        messages = render_telegram(paper, [],
                                         {"fresh": 1, "deep_read_ok": 1},
                                         "2026-10-20", 8.0)
        self.assertEqual(messages[1]["photo"], "https://img.example/fig.png")
        self.assertIn("机制", messages[1]["text"])  # 带图卡片和文字卡片内容一样
        plain = render_telegram({**paper, "figure": {}}, [], {}, "2026-10-20", 8.0)[1]["text"]
        self.assertEqual(messages[1]["text"], plain)

    def test_long_photo_caption_drops_details_but_keeps_links(self):
        deep = {**make_paper()["deep"], "highlights": ["长" * 60] * 3, "evidence": "长" * 110,
                "limitations": "长" * 80, "takeaway": "长" * 80}
        paper = make_paper(title="T" * 700, deep=deep, figure={"url": "https://img.example/f.png"})
        text = render_telegram(paper, [], {}, "2026-10-20", 8.0)[1]["text"]
        self.assertLessEqual(visible_length(text), CAPTION_LIMIT)
        self.assertIn("🔗", text)
        self.assertNotIn("启发", text)

    def test_markdown_digest_has_deep_fields(self):
        _, md = render_digest(make_paper(), [make_paper(id="2")],
                                    {"fetched": 10, "unique": 10, "fresh": 10, "picked": 2,
                                     "deep_read_ok": 2, "seen_total": 3},
                                    {}, "2026-10-20", min_pick=7.0)
        self.assertIn("arXiv digest", md)
        self.assertIn("机制要点", md)
        self.assertIn("实验/数据", md)
        self.assertIn("局限", md)

    def test_join_with_limit(self):
        lines = [f"line-{i}-" + "x" * 100 for i in range(100)]
        out = join_with_limit(lines, 2000)
        self.assertLessEqual(len(out.encode("utf-8")), 2000)
        self.assertIn("已截断", out)
