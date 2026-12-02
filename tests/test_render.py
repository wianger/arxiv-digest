"""渲染：邮件 / TG / Markdown"""
from __future__ import annotations

import unittest

from arxiv_digest.render import join_with_limit, render_digest, render_email_html, render_telegram
from helpers import make_paper


class RenderTest(unittest.TestCase):
    def test_email_html_contains_cards_and_escapes(self):
        paper = make_paper(title="Sandbox <script>alert(1)</script>")
        html = render_email_html(paper, [make_paper(id="2", title="B")],
                                      {"fresh": 10, "picked": 2, "deep_read_ok": 2},
                                      {"feedback": {"repo": "me/repo"}}, "2026-10-20", 7.0)
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("arXiv digest", html)
        self.assertIn("今日首选", html)
        self.assertIn("实验 / 数据", html)
        self.assertIn("issues/new", html)  # 邮件内反馈按钮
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

    def test_telegram_card_order_matches_feedback_meta(self):
        # 表情反馈按消息顺序对应 [首选] + rest，卡片顺序不能按板块重排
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
        text = messages[1]["text"]
        self.assertLessEqual(len(text.encode("utf-8")), 1024)
        self.assertIn("arXiv", text)
        self.assertIn("完整机制", text)
        self.assertNotIn("▸", text)  # 图卡只留标题+结论+链接

    def test_markdown_digest_has_deep_fields(self):
        _, md = render_digest(make_paper(), [make_paper(id="2")],
                                    {"fetched": 10, "unique": 10, "fresh": 10, "picked": 2,
                                     "deep_read_ok": 2, "scorer": "LLM", "seen_total": 3},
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
