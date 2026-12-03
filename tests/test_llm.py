"""LLM 调用层：重试、用量与计价、并发"""
from __future__ import annotations

import json
import re
import time
import unittest

from arxiv_digest.fulltext import (
    RateLimiter,
    deep_read_candidates,
)
from arxiv_digest.llm import USAGE, _retry_wait, llm_chat, llm_json, set_run_budget
from arxiv_digest.scoring import score_with_llm
from arxiv_digest.weekly import weekly_llm_usage
from helpers import make_paper, patch_all


class LlmRetryTest(unittest.TestCase):
    def test_llm_chat_retries_then_succeeds(self):

        cfg = {"llm": {"api_key": "k", "retries": 3,
                       "retry_backoff_seconds": 0, "timeout_seconds": 5}}
        calls = {"n": 0}

        def fake_post(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] < 3:
                raise TimeoutError("timeout")
            return json.dumps({"choices": [{"message": {"content": '{"ok": 1}'}}]}).encode()

        with patch_all("http_post_json", side_effect=fake_post):
            content = llm_chat(cfg, [{"role": "user", "content": "hi"}])
        self.assertEqual(content, '{"ok": 1}')
        self.assertEqual(calls["n"], 3)

    def test_llm_chat_raises_after_retries(self):

        cfg = {"llm": {"provider": "deepseek", "api_key": "k", "retries": 2,
                       "retry_backoff_seconds": 0}}
        with patch_all("http_post_json", side_effect=TimeoutError("x")):
            with self.assertRaises(RuntimeError):
                llm_chat(cfg, [{"role": "user", "content": "hi"}])


class LLMLayerTest(unittest.TestCase):
    CFG = {"llm": {"api_key": "k", "retries": 3,
                   "retry_backoff_seconds": 0, "timeout_seconds": 5}}

    def setUp(self):
        set_run_budget(None)
        USAGE.reset()

    @staticmethod
    def _resp(content, usage=None, finish="stop"):
        return json.dumps({"choices": [{"message": {"content": content}, "finish_reason": finish}],
                           "usage": usage or {}}).encode()

    def test_usage_counts_deepseek_and_openai_cache_fields(self):
        replies = [self._resp("{}", {"prompt_tokens": 1000, "completion_tokens": 200,
                                     "prompt_cache_hit_tokens": 600}),
                   self._resp("{}", {"prompt_tokens": 500, "completion_tokens": 50,
                                     "prompt_tokens_details": {"cached_tokens": 100}},
                              finish="length")]
        with patch_all("http_post_json", side_effect=replies):
            llm_chat(self.CFG, [{"role": "user", "content": "a"}])
            llm_chat(self.CFG, [{"role": "user", "content": "b"}])
        u = USAGE.snapshot()
        self.assertEqual((u["calls"], u["prompt_tokens"], u["cached_tokens"],
                          u["completion_tokens"], u["truncated"]), (2, 1500, 700, 250, 1))

    def test_thinking_is_always_disabled(self):
        with patch_all("http_post_json", return_value=self._resp("{}")) as post:
            llm_chat(self.CFG, [{"role": "user", "content": "a"}])
        self.assertEqual(post.call_args.args[1]["thinking"], {"type": "disabled"})

    def test_errors_counted_on_retry(self):
        replies = [TimeoutError("t"), self._resp("{}")]
        with patch_all("http_post_json", side_effect=replies):
            llm_chat(self.CFG, [{"role": "user", "content": "a"}])
        u = USAGE.snapshot()
        self.assertEqual((u["calls"], u["errors"]), (1, 1))

    def test_llm_json_asks_model_to_rewrite_invalid_output(self):
        seen_messages = []

        def fake_chat(cfg, messages, max_tokens=4096, json_mode=True, **kwargs):
            seen_messages.append(messages)
            return "not json" if len(seen_messages) == 1 else '{"score": 8}'

        with patch_all("llm_chat", side_effect=fake_chat):
            result = llm_json(self.CFG, [{"role": "user", "content": "q"}],
                                    lambda c: json.loads(c)["score"])
        self.assertEqual(result, 8)
        self.assertEqual(len(seen_messages), 2)
        self.assertEqual(seen_messages[1][1]["content"], "not json")  # 原输出回传给模型
        self.assertEqual(USAGE.snapshot()["json_repairs"], 1)

    def test_llm_json_gives_up_after_repair_attempts(self):
        with patch_all("llm_chat", return_value="still not json") as chat:
            with self.assertRaises(ValueError):
                llm_json(self.CFG, [{"role": "user", "content": "q"}], json.loads)
        self.assertEqual(chat.call_count, 2)

    def test_retry_wait_honors_retry_after_and_backs_off(self):
        from email.message import Message
        from urllib.error import HTTPError

        headers = Message()
        headers["Retry-After"] = "7"
        err = HTTPError("u", 429, "busy", headers, None)
        self.assertEqual(_retry_wait(0, 2, err), 7.0)
        self.assertEqual(_retry_wait(3, 0, TimeoutError()), 0.0)
        w0, w2 = _retry_wait(0, 2, TimeoutError()), _retry_wait(2, 2, TimeoutError())
        self.assertTrue(1.5 <= w0 <= 2.5 and 6 <= w2 <= 10)

    def test_weekly_llm_usage_sums_days(self):
        records = [("d1", {"stats": {"llm": {"calls": 3, "prompt_tokens": 10}}}),
                   ("d2", {"stats": {"llm": {"calls": 2, "prompt_tokens": 5}}}),
                   ("d3", {"stats": {}})]
        total = weekly_llm_usage(records)
        self.assertEqual((total["calls"], total["prompt_tokens"]), (5, 15))


class ConcurrencyTest(unittest.TestCase):
    def setUp(self):
        set_run_budget(None)

    def test_parallel_scoring_merges_all_batches_and_is_faster(self):
        import threading

        active, peak = [0], [0]
        lock = threading.Lock()

        def fake_chat(cfg, messages, **kwargs):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.15)
            with lock:
                active[0] -= 1
            ids = re.findall(r'"id": "([^"]+)"', messages[1]["content"])
            return json.dumps({"picks": [{"id": i, "score": 7.0} for i in ids]})

        cfg = {"llm": {"batch_size": 2, "concurrency": 4}}
        papers = [make_paper(id=f"2610.{10000 + i}") for i in range(16)]
        start = time.monotonic()
        with patch_all("_system_prompt", return_value="sys"), \
                patch_all("llm_chat", side_effect=fake_chat), \
                patch_all("parse_picks", side_effect=lambda c: {
                    p["id"]: p for p in json.loads(c)["picks"]}):
            results = score_with_llm(papers, cfg)
        elapsed = time.monotonic() - start
        self.assertEqual(len(results), 16)
        self.assertGreater(peak[0], 1)
        self.assertLess(elapsed, 8 * 0.15)  # 8 批串行至少 1.2 秒

    def test_parallel_deep_read_applies_results_to_right_papers(self):
        papers = [make_paper(id=f"2610.{20000 + i}", score=6.0) for i in range(6)]

        def fake_fetch(pid, timeout=60, reasons=None):
            return ("x" * 5000, "html", [])

        def fake_chat(cfg, messages, **kwargs):
            time.sleep(0.05)
            pid = re.search(r"标题：(\S+)", messages[1]["content"]).group(1)
            return pid

        def fake_parse(content, section="infra"):
            return {"score": 7.0 + int(content[-1]) / 10, "verdict": content,
                    "topic": "", "summary": "s"}

        for p in papers:
            p["title"] = p["id"]
        cfg = {"deep_read": {"concurrency": 3, "fetch_interval_seconds": 0}}
        with patch_all("_deep_prompt", return_value="sys"), \
                patch_all("fetch_fulltext", side_effect=fake_fetch), \
                patch_all("llm_chat", side_effect=fake_chat), \
                patch_all("parse_deep", side_effect=fake_parse):
            ok = deep_read_candidates(cfg, papers)
        self.assertEqual(ok, 6)
        for p in papers:
            self.assertEqual(p["pick_why"], p["id"])
            self.assertEqual(p["score"], 7.0 + int(p["id"][-1]) / 10)

    def test_parallel_deep_read_circuit_breaker_marks_rest(self):
        papers = [make_paper(id=f"2610.{30000 + i}") for i in range(10)]
        for p in papers:
            p.pop("deep", None)
        cfg = {"deep_read": {"concurrency": 2, "fetch_interval_seconds": 0}}
        with patch_all("_deep_prompt", return_value="sys"), \
                patch_all("fetch_fulltext", return_value=("x" * 5000, "html", [])), \
                patch_all("llm_chat", side_effect=RuntimeError("502")) as chat:
            ok = deep_read_candidates(cfg, papers)
        self.assertEqual(ok, 0)
        self.assertTrue(all(p.get("deep_failed") for p in papers))
        self.assertLessEqual(chat.call_count, 5)  # 连续 3 次失败后停止，最多多跑在途的几篇

    def test_rate_limiter_spaces_calls(self):
        limiter = RateLimiter(0.05)
        start = time.monotonic()
        for _ in range(4):
            limiter.wait()
        self.assertGreaterEqual(time.monotonic() - start, 0.15)
