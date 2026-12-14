"""领域必读"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from arxiv_digest.core import load_config
from arxiv_digest.interests import (
    _is_topic_duplicate,
    _title_tokens,
    _write_auto_items,
    generate_must_read_items,
    load_must_read_items,
    pick_must_read,
)
from helpers import ROOT, patch_all


class MustReadPromptTest(unittest.TestCase):
    def test_prompt_lists_every_infra_topic(self):
        cfg = load_config(ROOT / "config.toml")
        with patch_all("llm_ready", return_value=True), \
                patch_all("llm_chat", return_value='{"items": []}') as chat:
            generate_must_read_items(cfg, [{"title": "vLLM", "topic": "LLM Serving & Inference", "url": "u"}], 1)
        prompt = chat.call_args[0][1][0]["content"]
        for topic in cfg["topics"]:
            self.assertEqual(f"{topic['name']}、" in prompt or f"、{topic['name']}。" in prompt, topic.get("section") != "ai")
        self.assertIn("vLLM | LLM Serving & Inference | u", prompt)


class MustReadDedupeTest(unittest.TestCase):
    def test_title_tokens_skip_stopwords(self):
        tokens = _title_tokens(
            "TVM: An Automated End-to-End Optimizing Compiler for Deep Learning")
        self.assertIn("tvm", tokens)
        self.assertIn("compiler", tokens)
        self.assertNotIn("for", tokens)
        self.assertNotIn("an", tokens)

    def test_topic_duplicate(self):
        existing = [{"title": "gVisor Container Runtime — User-space kernel"}]
        self.assertTrue(_is_topic_duplicate("gVisor Container Runtime Security Analysis",
                                                  existing))
        self.assertFalse(_is_topic_duplicate("Apache TVM 官方文档", existing))
        self.assertFalse(_is_topic_duplicate(
            "My VM is Lighter than your Container", existing))
        # 固定的已有条目（不读每天被机器人改写的 must_read_auto.toml）：只共享 large language model 这类泛词不算重复
        existing = [{"title": t} for t in (
            "Triton — Language and Compiler for Tiled Neural Network Computations",
            "Halide: A Language and Compiler for Optimizing Parallelism, Locality, and Recomputation (PLDI'13)",
            "Efficient Memory Management for Large Language Model Serving with PagedAttention (SOSP'23)",
            "Megatron-LM: Training Multi-Billion Parameter Language Models Using Model Parallelism",
        )]
        self.assertTrue(_is_topic_duplicate("Triton: An Intermediate Language and Compiler for Tiled Neural "
                                            "Network Computations", existing))
        for title in ("MegaScale: Scaling Large Language Model Training to More Than 10,000 GPUs",
                      "Efficiently Programming Large Language Models using SGLang"):
            self.assertFalse(_is_topic_duplicate(title, existing), title)


class MustReadTest(unittest.TestCase):
    def test_rotation(self):
        cfg = load_config(ROOT / "config.toml")
        meta: dict = {}
        first = pick_must_read(cfg, meta)
        self.assertTrue(first)
        second = pick_must_read(cfg, meta)
        self.assertTrue(second)
        self.assertNotEqual(first[0]["url"], second[0]["url"])

    def test_load_merges_and_dedupes_base_and_auto(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "must_read.toml").write_text(
                '[[items]]\ntitle = "Base A"\nurl = "https://example.com/a"\n'
                '[[items]]\ntitle = "Base B"\nurl = "https://example.com/b"\n',
                encoding="utf-8")
            (tmp_path / "must_read_auto.toml").write_text(
                '[[items]]\ntitle = "Auto A"\nurl = "https://example.com/a"\n'
                '[[items]]\ntitle = "Auto C"\nurl = "https://example.com/c"\n',
                encoding="utf-8")
            with patch_all("ROOT", tmp_path):
                items = load_must_read_items()
            self.assertEqual([i["url"] for i in items],
                             ["https://example.com/a", "https://example.com/b",
                              "https://example.com/c"])
            self.assertEqual(items[0]["title"], "Base A")

    def test_write_auto_items_roundtrip(self):
        import tomllib

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            items = [{"title": "TVM", "url": "https://arxiv.org/abs/1802.04799",
                      "kind": "paper", "topic": "AI Compiler",
                      "reading": "~50 min", "why": "编译器起点"}]
            with patch_all("ROOT", tmp_path):
                _write_auto_items(items)
                with open(tmp_path / "must_read_auto.toml", "rb") as f:
                    data = tomllib.load(f)
            self.assertEqual(data["items"][0]["title"], "TVM")
            self.assertEqual(data["items"][0]["why"], "编译器起点")

    def test_exhausted_cycle_resets(self):

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "must_read.toml").write_text(
                '[[items]]\ntitle = "Only"\nurl = "https://example.com/only"\n',
                encoding="utf-8")
            meta: dict = {}
            with patch_all("ROOT", tmp_path):
                first = pick_must_read({}, meta, "2026-10-20")
                second = pick_must_read({}, meta, "2026-10-20")
            self.assertEqual(first[0]["url"], second[0]["url"])
            self.assertEqual(meta.get("must_read_cycle"), 1)
