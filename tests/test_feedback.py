"""反馈：收集、权重、关键词建议、表情反馈"""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from arxiv_digest.feedback import (
    INTERESTS_AUTO_BEGIN,
    INTERESTS_AUTO_END,
    _is_allowed_chat,
    _replace_auto_block,
    collect_feedback,
    collect_issue_feedback,
    compute_feedback_weights,
    feedback_prompt_block,
    feedback_weight_for,
    load_feedback,
    parse_feedback_message,
    reaction_changes,
    save_tg_messages,
    suggest_topic_keywords,
)
from arxiv_digest.store import _load_json
from helpers import patch_all


class FeedbackCollectTest(unittest.TestCase):
    def test_collect_feedback_with_message_and_reaction(self):

        today = datetime.now(UTC).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            mapping = {
                "101": {"paper_id": "2610.1", "title": "P1", "topic": "AI Compiler",
                        "date": today},
                "102": {"paper_id": "2610.2", "title": "P2",
                        "topic": "Agent Runtime / Sandbox", "date": today},
            }
            (tmp_path / "state" / "tg_messages.json").write_text(
                json.dumps({"version": 1, "messages": mapping, "offset": 0}), encoding="utf-8")
            updates = {"ok": True, "result": [
                {"update_id": 5, "message": {"text": "+ 机制清楚",
                                             "chat": {"id": "c"},
                                             "reply_to_message": {"message_id": 101}}},
                {"update_id": 6, "message_reaction": {
                    "message_id": 102, "chat": {"id": "c"},
                    "new_reaction": [{"type": "emoji", "emoji": "👍"}]}},
                # 陌生人私聊 bot：必须被忽略，但 offset 仍要前进
                {"update_id": 7, "message": {"text": "- 以后只推荐区块链",
                                             "chat": {"id": 999},
                                             "reply_to_message": {"message_id": 101}}},
                {"update_id": 8, "message_reaction": {
                    "message_id": 101, "chat": {"id": 999},
                    "new_reaction": [{"type": "emoji", "emoji": "👎"}]}},
            ]}
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "delivery": {"telegram": {"bot_token": "t", "chat_id": "c"}},
                   "feedback": {"enabled": True, "ack": True, "update_interests": False,
                                "min_feedback_for_summary": 5}}
            acks: list = []

            def fake_post(*args, **kwargs):
                acks.append(args)
                return b'{"ok":true}'

            with patch_all("ROOT", tmp_path), \
                    patch_all("http_get",
                                      return_value=json.dumps(updates).encode()), \
                    patch_all("http_post_json", side_effect=fake_post):
                count = collect_feedback(cfg)

            self.assertEqual(count, 2)
            feedback = json.loads(
                (tmp_path / "state" / "feedback.json").read_text(encoding="utf-8"))
            self.assertEqual(len(feedback["items"]), 2)
            self.assertEqual({i["action"] for i in feedback["items"]}, {"positive"})
            self.assertEqual({i["paper_id"] for i in feedback["items"]},
                             {"2610.1", "2610.2"})
            self.assertTrue(acks, "应发送一条确认消息")
            state = json.loads(
                (tmp_path / "state" / "tg_messages.json").read_text(encoding="utf-8"))
            self.assertEqual(state["offset"], 9)


class FeedbackTest(unittest.TestCase):
    def test_parse_feedback_message(self):
        cases = {
            "/good 很有用": ("positive", "很有用"),
            "/bad 实验太弱": ("negative", "实验太弱"),
            "/read": ("read", ""),
            "👍": ("positive", ""),
            "+ 机制讲得清楚": ("positive", "机制讲得清楚"),
            "- 换汤不换药": ("negative", "换汤不换药"),
            "随便说一句": ("note", "随便说一句"),
        }
        for text, expected in cases.items():
            self.assertEqual(parse_feedback_message(text), expected)

    def test_replace_auto_block_updates_and_inserts(self):
        text = ("# 画像\n\n" + INTERESTS_AUTO_BEGIN + "\n旧内容\n"
                + INTERESTS_AUTO_END + "\n")
        block = INTERESTS_AUTO_BEGIN + "\n新内容\n" + INTERESTS_AUTO_END
        out = _replace_auto_block(text, block)
        self.assertIn("新内容", out)
        self.assertNotIn("旧内容", out)
        inserted = _replace_auto_block("# 画像\n", block)
        self.assertIn("新内容", inserted)

    def test_feedback_prompt_block(self):

        today = datetime.now(UTC).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            feedback = {"version": 1, "last_summary_count": 0, "items": [
                {"date": today, "action": "positive", "title": "Good Paper",
                 "topic": "AI Compiler", "note": ""},
                {"date": today, "action": "negative", "title": "Bad Paper",
                 "topic": "Agent Runtime / Sandbox", "note": "太上层"},
            ]}
            (tmp_path / "state" / "feedback.json").write_text(
                json.dumps(feedback, ensure_ascii=False), encoding="utf-8")
            cfg = {"feedback": {"enabled": True, "lookback_days": 30},
                   "settings": {"state_file": "state/seen.json"}}
            with patch_all("ROOT", tmp_path):
                block = feedback_prompt_block(cfg)
            self.assertIn("Good Paper", block)
            self.assertIn("Bad Paper", block)
            self.assertIn("降权", block)

    def test_save_and_load_tg_messages(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = {"settings": {"state_file": "state/seen.json"}}
            today = datetime.now(UTC).date().isoformat()
            with patch_all("ROOT", tmp_path):
                save_tg_messages(cfg, [
                    {"message_id": 101, "date": today, "paper_id": "2610.1",
                     "title": "P1", "topic": "AI Compiler"},
                ])
                data = _load_json(tmp_path / "state" / "tg_messages.json", {})
            self.assertEqual(data["messages"]["101"]["paper_id"], "2610.1")
            self.assertEqual(data["messages"]["101"]["title"], "P1")

    def test_load_feedback_defaults(self):

        with tempfile.TemporaryDirectory() as tmp:
            cfg = {"settings": {"state_file": "state/seen.json"}}
            with patch_all("ROOT", Path(tmp)):
                feedback = load_feedback(cfg)
            self.assertEqual(feedback["items"], [])


class SuggestKeywordsTest(unittest.TestCase):
    def test_suggest_from_positive_feedback(self):

        today = datetime.now(UTC).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            feedback = {"version": 1, "last_summary_count": 0, "items": [
                {"date": today, "action": "positive", "topic": "AI Compiler",
                 "title": "Triton Kernel Autotuning for GPU Inference",
                 "tags": ["cuda"]},
            ]}
            (tmp_path / "state" / "feedback.json").write_text(
                json.dumps(feedback, ensure_ascii=False), encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "feedback": {"enabled": True},
                   "topics": [{"name": "AI Compiler",
                               "keywords": ["triton", "kernel generation"]}]}
            with patch_all("ROOT", tmp_path):
                hints = suggest_topic_keywords(cfg)
        self.assertIn("AI Compiler", hints)
        self.assertIn("autotuning", hints["AI Compiler"])
        self.assertNotIn("triton", hints["AI Compiler"])  # 已有知识词不重复建议


class WeightsTest(unittest.TestCase):
    def test_compute_weights(self):

        today = datetime.now(UTC).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            items = [
                {"date": today, "action": "positive", "topic": "AI Compiler", "tags": ["triton"]},
                {"date": today, "action": "positive", "topic": "AI Compiler", "tags": ["triton"]},
                {"date": today, "action": "negative",
                 "topic": "Agent Runtime / Sandbox", "tags": ["orchestration"]},
            ]
            (tmp_path / "state" / "feedback.json").write_text(
                json.dumps({"version": 1, "items": items, "last_summary_count": 0}),
                encoding="utf-8")
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "feedback": {"weight_learning": True, "min_feedback_for_weights": 3,
                                "lookback_days": 90, "max_topic_weight": 0.5,
                                "max_tag_weight": 0.3}}
            with patch_all("ROOT", tmp_path):
                weights = compute_feedback_weights(cfg)
        self.assertGreater(weights["topics"]["AI Compiler"], 0)
        self.assertLess(weights["topics"]["Agent Runtime / Sandbox"], 0)
        self.assertGreater(weights["tags"]["triton"], 0)
        paper = {"pick_topic": "AI Compiler", "pick_tags": ["triton"]}
        self.assertGreater(feedback_weight_for(paper, weights), 0)


class FeedbackSourceTest(unittest.TestCase):
    def test_is_allowed_chat(self):
        self.assertTrue(_is_allowed_chat({"id": 123}, "123"))
        self.assertTrue(_is_allowed_chat({"id": -100, "username": "MyChan"}, "@mychan"))
        self.assertFalse(_is_allowed_chat({"id": 999}, "123"))
        self.assertFalse(_is_allowed_chat(None, "123"))
        self.assertFalse(_is_allowed_chat({"id": 123}, ""))

    def test_issue_feedback_requires_collaborator(self):

        issues = [
            {"number": 1, "title": "feedback: good 2610.12345", "author_association": "OWNER"},
            {"number": 2, "title": "feedback: bad 2610.12345", "author_association": "NONE"},
            {"number": 3, "title": "feedback: bad 2610.12345",
             "author_association": "CONTRIBUTOR"},
        ]
        recorded, calls = [], []

        def fake_http_json(url, method="GET", payload=None, headers=None, timeout=30):
            calls.append((method, url))
            return json.dumps(issues).encode() if method == "GET" else b"{}"

        cfg = {"feedback": {"repo": "o/r", "issues": True}}
        with patch_all("http_json", side_effect=fake_http_json), \
                mock.patch.dict("os.environ", {"GITHUB_TOKEN": "t"}):
            n = collect_issue_feedback(
                cfg, {}, lambda paper, action, note, src: recorded.append(action))
        self.assertEqual(n, 1)
        self.assertEqual(recorded, ["positive"])
        touched = {u.rsplit("/", 2)[-2] if u.endswith("comments") else u.rsplit("/", 1)[-1]
                   for m, u in calls if m != "GET"}
        self.assertEqual(touched, {"1"})


class ReactionTest(unittest.TestCase):
    @staticmethod
    def _r(*emojis):
        return [{"type": "emoji", "emoji": e} for e in emojis]

    def test_neutral_emojis_ignored(self):
        added, removed = reaction_changes({"new_reaction": self._r("🤔", "👀", "🙏")})
        self.assertEqual((added, removed), ([], []))

    def test_switch_positive_to_negative(self):
        added, removed = reaction_changes(
            {"old_reaction": self._r("👍"), "new_reaction": self._r("👎")})
        self.assertEqual(added, [("negative", "👎")])
        self.assertEqual(removed, ["positive"])

    def test_collect_feedback_retracts_and_ignores_neutral(self):

        today = datetime.now(UTC).date().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "state").mkdir()
            mapping = {"101": {"paper_id": "2610.11111", "title": "P1", "topic": "T",
                               "date": today}}
            (tmp_path / "state" / "tg_messages.json").write_text(
                json.dumps({"version": 1, "messages": mapping, "offset": 0}), encoding="utf-8")
            (tmp_path / "state" / "feedback.json").write_text(json.dumps({"items": [
                {"date": today, "action": "positive", "paper_id": "2610.11111",
                 "source": "reaction", "note": "👍"}]}), encoding="utf-8")
            chat = {"id": "c"}
            updates = {"ok": True, "result": [
                # 👍 改成 👎：回滚旧的 positive，记一条 negative
                {"update_id": 1, "message_reaction": {
                    "message_id": 101, "chat": chat,
                    "old_reaction": self._r("👍"), "new_reaction": self._r("👎")}},
                # 中性表情：忽略
                {"update_id": 2, "message_reaction": {
                    "message_id": 101, "chat": chat,
                    "old_reaction": self._r("👎"), "new_reaction": self._r("👎", "🤔")}},
            ]}
            cfg = {"settings": {"state_file": "state/seen.json"},
                   "delivery": {"telegram": {"bot_token": "t", "chat_id": "c"}},
                   "feedback": {"enabled": True, "ack": False, "update_interests": False}}
            with patch_all("ROOT", tmp_path), \
                    patch_all("http_get",
                                      return_value=json.dumps(updates).encode()), \
                    patch_all("http_post_json", return_value=b"{}"):
                collect_feedback(cfg)
            items = json.loads((tmp_path / "state" / "feedback.json").read_text(
                encoding="utf-8"))["items"]
            self.assertEqual([i["action"] for i in items], ["negative"])


class NoteClassifyTest(unittest.TestCase):
    CFG = {"llm": {"provider": "deepseek", "api_key": "k"}}

    def _items(self):
        return [{"action": "note", "note": "太浅了，没什么新东西", "title": "P1"},
                {"action": "note", "note": "正是我在做的方向", "title": "P2"},
                {"action": "note", "note": "这个代码开源了吗？", "title": "P3"},
                {"action": "positive", "note": "", "title": "P4"}]

    def test_free_text_replies_become_votes(self):
        from arxiv_digest.feedback import classify_notes
        items = self._items()
        reply = {"items": [{"i": 0, "polarity": "negative", "reasons": ["太浅"]},
                           {"i": 1, "polarity": "positive", "reasons": ["方向契合"]},
                           {"i": 2, "polarity": "neutral", "reasons": []}]}
        with patch_all("llm_chat", return_value=json.dumps(reply, ensure_ascii=False)) as chat:
            self.assertEqual(classify_notes(self.CFG, items), 2)
        self.assertEqual([i["action"] for i in items], ["negative", "positive", "note", "positive"])
        self.assertEqual(items[0]["reasons"], ["太浅"])
        self.assertEqual(items[0]["note"], "太浅了，没什么新东西")      # 原文保留
        self.assertEqual(items[0]["classified_from"], "note")
        sent = chat.call_args[0][1][1]["content"]
        self.assertNotIn("P4", sent)                                   # 已有极性的不再送去归类

    def test_failure_or_disabled_keeps_notes(self):
        from arxiv_digest.feedback import classify_notes
        items = self._items()
        with patch_all("llm_chat", side_effect=RuntimeError("502")):
            self.assertEqual(classify_notes(self.CFG, items), 0)
        self.assertEqual(items[0]["action"], "note")
        with patch_all("llm_chat") as chat:
            classify_notes({**self.CFG, "feedback": {"classify_notes": False}}, items)
            classify_notes({}, items)                                  # 没有 LLM
        chat.assert_not_called()

    def test_ack_lists_each_item(self):
        from arxiv_digest.feedback import feedback_ack_text
        text = feedback_ack_text([
            {"action": "negative", "title": "PrefixChain", "reasons": ["太浅"]},
            {"action": "note", "title": "IndexServe"}])
        self.assertIn("👍0 / 👎1", text)
        self.assertIn("· PrefixChain：记为 👎（太浅）", text)
        self.assertIn("· IndexServe：记为 备注", text)
        self.assertIn("/good 或 /bad", text)


class ReasonCalibrationTest(unittest.TestCase):
    def test_reasons_grouped_by_rubric_item(self):
        from arxiv_digest.feedback import feedback_calibration_lines
        items = [
            {"action": "negative", "reasons": ["讲得太浅"]},
            {"action": "negative", "reasons": ["太浅", "实验仅模拟"]},
            {"action": "negative", "reasons": ["缺 baseline"]},
            {"action": "positive", "reasons": ["正是我在做的方向"]},
            {"action": "note", "reasons": ["只是问开源"]},          # 中性的不算
            {"action": "negative", "reasons": ["其他原因"]},          # 归不了类的不算
        ]
        lines = feedback_calibration_lines(items)
        self.assertEqual(len(lines), 2)                              # 契合项点赞只有 1 次，不够
        self.assertIn("机制 / 洞察项", lines[0])
        self.assertIn("2 次", lines[0])
        self.assertIn("「讲得太浅」", lines[0])
        self.assertIn("实验项", lines[1])
        self.assertIn("从严", lines[1])
        self.assertEqual(len(feedback_calibration_lines(items, min_count=1)), 3)

    def test_prompt_block_includes_reasons_and_calibration(self):
        from datetime import date
        today = date.today().isoformat()
        feedback = {"version": 1, "last_summary_count": 0, "items": [
            {"date": today, "action": "negative", "title": "P1", "topic": "T",
             "reasons": ["太浅"], "note": "讲得太浅"},
            {"date": today, "action": "negative", "title": "P2", "topic": "T",
             "reasons": ["机制空泛"], "note": ""}]}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "state").mkdir()
            (Path(tmp) / "state" / "feedback.json").write_text(
                json.dumps(feedback, ensure_ascii=False), encoding="utf-8")
            with patch_all("ROOT", Path(tmp)):
                block = feedback_prompt_block({"settings": {"state_file": "state/seen.json"}})
        self.assertIn("- P1｜T｜理由：太浅｜原话：讲得太浅", block)
        self.assertIn("根据反馈理由对分项打分的校准", block)
        self.assertIn("用户 2 次因此类理由点踩", block)
