"""LLM 调用层：OpenAI 兼容接口、重试与退避、JSON 输出校验、运行时间预算、用量统计。"""
from __future__ import annotations

import json
import random
import threading
import time
from collections.abc import Callable
from typing import TypeVar
from urllib.error import HTTPError

from .core import http_post_json, log

T = TypeVar("T")


def llm_ready(cfg: dict) -> bool:
    llm = cfg.get("llm") or {}
    provider = (llm.get("provider") or "none").lower()
    if provider == "none":
        return False
    return provider == "ollama" or bool(llm.get("api_key"))


# ── 用量统计 ─────────────────────────────────────────────────────────────

class LLMUsage:
    """整次运行的 LLM 用量（多线程安全）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with getattr(self, "_lock", threading.Lock()):
            self.calls = 0          # 成功返回的请求数
            self.errors = 0         # 失败的请求数（含随后重试成功的）
            self.json_repairs = 0   # 输出不是合法 JSON、要求模型重写的次数
            self.truncated = 0      # 因 max_tokens 被截断的回复数
            self.prompt_tokens = 0
            self.cached_tokens = 0  # 命中服务端前缀缓存的输入 token（DeepSeek / OpenAI 会返回）
            self.completion_tokens = 0

    def record(self, usage: dict | None, finish_reason: str | None) -> None:
        usage = usage or {}
        cached = usage.get("prompt_cache_hit_tokens")
        if cached is None:
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        with self._lock:
            self.calls += 1
            self.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            self.cached_tokens += int(cached or 0)
            self.completion_tokens += int(usage.get("completion_tokens") or 0)
            if finish_reason == "length":
                self.truncated += 1

    def add(self, field: str, n: int = 1) -> None:
        with self._lock:
            setattr(self, field, getattr(self, field) + n)

    def snapshot(self, cfg: dict | None = None) -> dict:
        with self._lock:
            out = {"calls": self.calls, "errors": self.errors,
                   "json_repairs": self.json_repairs, "truncated": self.truncated,
                   "prompt_tokens": self.prompt_tokens, "cached_tokens": self.cached_tokens,
                   "completion_tokens": self.completion_tokens}
        cost = estimate_cost(cfg or {}, out)
        if cost is not None:
            out["cost"] = cost
            out["currency"] = str(((cfg or {}).get("llm") or {}).get("pricing", {})
                                  .get("currency") or "")
        return out


USAGE = LLMUsage()


def estimate_cost(cfg: dict, usage: dict) -> float | None:
    """按 [llm.pricing] 的单价（每百万 token）估算费用；没配置单价时返回 None。

    单价随服务商调整，不在代码里写死，请按自己账户页面上的价格填写。"""
    pricing = (cfg.get("llm") or {}).get("pricing") or {}
    if not pricing.get("input_per_mtok") and not pricing.get("output_per_mtok"):
        return None
    inp = float(pricing.get("input_per_mtok") or 0)
    cached_price = float(pricing.get("cached_input_per_mtok", inp) or 0)
    out = float(pricing.get("output_per_mtok") or 0)
    cached = int(usage.get("cached_tokens") or 0)
    uncached = max(0, int(usage.get("prompt_tokens") or 0) - cached)
    total = (uncached * inp + cached * cached_price
             + int(usage.get("completion_tokens") or 0) * out) / 1_000_000
    return round(total, 4)


def usage_summary(cfg: dict) -> str:
    u = USAGE.snapshot(cfg)
    if not u["calls"] and not u["errors"]:
        return "未调用"
    parts = [f"调用 {u['calls']} 次",
             f"输入 {u['prompt_tokens']:,} tokens（缓存命中 {u['cached_tokens']:,}）",
             f"输出 {u['completion_tokens']:,}"]
    if u["errors"]:
        parts.append(f"失败 {u['errors']} 次")
    if u["json_repairs"]:
        parts.append(f"JSON 重写 {u['json_repairs']} 次")
    if u["truncated"]:
        parts.append(f"输出被截断 {u['truncated']} 次")
    if "cost" in u:
        parts.append(f"估算费用 {u['cost']:.4f} {u['currency']}".rstrip())
    return " · ".join(parts)


# ── 运行时间预算 ─────────────────────────────────────────────────────────

class BudgetExceeded(RuntimeError):
    """整次运行的时间预算已用完：后续 LLM 调用直接放弃，用已有结果出日报。"""


_RUN_DEADLINE: float | None = None


def set_run_budget(minutes: float | None) -> None:
    """设置整次运行的时间预算（分钟）；None 或 <=0 表示不限制。"""
    global _RUN_DEADLINE
    _RUN_DEADLINE = (time.monotonic() + float(minutes) * 60) if minutes and minutes > 0 else None


def budget_left() -> float:
    return float("inf") if _RUN_DEADLINE is None else _RUN_DEADLINE - time.monotonic()


# ── 请求与重试 ───────────────────────────────────────────────────────────

# 不值得重试的 HTTP 错误（key 错、无权限、地址错）：重试只会白白耗时间
_LLM_FATAL_HTTP = {401, 403, 404}
# 服务端繁忙 / 限流：按 Retry-After（若有）或指数退避等待
_LLM_BUSY_HTTP = {429, 500, 502, 503, 504}


def _llm_once(base_url: str, headers: dict, body: dict, timeout: int) -> str:
    raw = http_post_json(f"{base_url}/chat/completions", body, timeout=timeout,
                         headers=headers)
    data = json.loads(raw.decode("utf-8"))
    choice = data["choices"][0]
    USAGE.record(data.get("usage"), choice.get("finish_reason"))
    if choice.get("finish_reason") == "length":
        log(f"  ! LLM 输出达到 max_tokens={body.get('max_tokens')} 被截断")
    return choice["message"]["content"]


def _retry_wait(attempt: int, backoff: float, error: Exception | None) -> float:
    """第 attempt 次失败后的等待秒数：优先服从 Retry-After，否则指数退避 + 抖动。"""
    if isinstance(error, HTTPError) and error.headers is not None:
        retry_after = error.headers.get("Retry-After")
        if retry_after:
            try:
                return min(60.0, max(0.0, float(retry_after)))
            except ValueError:
                pass
    if backoff <= 0:
        return 0.0
    return min(60.0, backoff * (2 ** attempt)) * random.uniform(0.75, 1.25)


def llm_chat(cfg: dict, messages: list[dict], max_tokens: int = 4096,
             json_mode: bool = True) -> str:
    llm = cfg.get("llm") or {}
    provider = (llm.get("provider") or "openai").lower()
    base_url = (llm.get("base_url") or ("http://localhost:11434/v1" if provider == "ollama"
                                        else "https://api.openai.com/v1")).rstrip("/")
    headers = {}
    if provider != "ollama":
        headers["Authorization"] = f"Bearer {llm.get('api_key', '')}"
    base_body = {
        "model": llm.get("model") or "deepseek-chat",
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    timeout = int(llm.get("timeout_seconds", 120))
    attempts = max(1, int(llm.get("retries", 3)))
    backoff = float(llm.get("retry_backoff_seconds", 2))
    last_error: Exception | None = None
    for attempt in range(attempts):
        left = budget_left()
        if left < 20:
            raise BudgetExceeded(f"运行时间预算已用完，放弃 LLM 调用（上次错误：{last_error}）")
        call_timeout = int(min(timeout, left - 10))
        body = dict(base_body)
        if json_mode and provider in ("deepseek", "openai"):
            body["response_format"] = {"type": "json_object"}
        try:
            return _llm_once(base_url, headers, body, call_timeout)
        except HTTPError as e:
            USAGE.add("errors")
            if e.code in _LLM_FATAL_HTTP:
                raise RuntimeError(f"LLM 调用失败（HTTP {e.code}，不重试）：{e}") from e
            if e.code == 400 and "response_format" in body:
                body.pop("response_format", None)
                log(f"  ! {e.code}，去掉 response_format 重试")
                try:
                    return _llm_once(base_url, headers, body, call_timeout)
                except Exception as inner:  # noqa: BLE001
                    USAGE.add("errors")
                    last_error = inner
            else:
                last_error = e
        except Exception as e:  # noqa: BLE001
            USAGE.add("errors")
            last_error = e
        if attempt < attempts - 1:
            wait = min(_retry_wait(attempt, backoff, last_error), max(0.0, budget_left() - 20))
            log(f"  ! LLM 调用失败（{attempt + 1}/{attempts}），{wait:.0f}s 后重试：{last_error}")
            time.sleep(wait)
    raise RuntimeError(f"LLM 调用失败（已重试 {attempts} 次）：{last_error}")


def llm_json(cfg: dict, messages: list[dict], parse: Callable[[str], T],
             max_tokens: int = 4096) -> T:
    """调用 LLM 并用 parse 解析输出；输出不是合法 JSON / 缺字段时，把原输出和错误
    反馈给模型要求重写一次（llm.json_repair_attempts，默认 1）。"""
    repairs = max(0, int((cfg.get("llm") or {}).get("json_repair_attempts", 1)))
    convo = list(messages)
    for attempt in range(repairs + 1):
        content = llm_chat(cfg, convo, max_tokens=max_tokens)
        try:
            return parse(content)
        except (ValueError, KeyError, TypeError) as e:
            if attempt >= repairs:
                raise ValueError(f"模型输出无法解析：{e}") from e
            USAGE.add("json_repairs")
            log(f"  ! 模型输出无法解析（{e}），要求重写")
            convo = list(messages) + [
                {"role": "assistant", "content": content[:4000]},
                {"role": "user", "content": f"上面的输出无法解析：{e}。请只输出一个完整、合法的 JSON 对象，"
                                            "字段与要求一致，不要任何其他文字。"},
            ]
    raise AssertionError("unreachable")
