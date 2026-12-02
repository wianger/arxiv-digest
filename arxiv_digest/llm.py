"""LLM 调用：重试、运行时间预算"""
from __future__ import annotations

import json
import time
from urllib.error import HTTPError

from .core import http_post_json, log


def llm_ready(cfg: dict) -> bool:
    llm = cfg.get("llm") or {}
    provider = (llm.get("provider") or "none").lower()
    if provider == "none":
        return False
    return provider == "ollama" or bool(llm.get("api_key"))


def _llm_once(base_url: str, headers: dict, body: dict, timeout: int) -> str:
    raw = http_post_json(f"{base_url}/chat/completions", body, timeout=timeout,
                         headers=headers)
    data = json.loads(raw.decode("utf-8"))
    return data["choices"][0]["message"]["content"]


class BudgetExceeded(RuntimeError):
    """整次运行的时间预算已用完：后续 LLM 调用直接放弃，用已有结果出日报。"""


_RUN_DEADLINE: float | None = None


# 不值得重试的 HTTP 错误（key 错、无权限、地址错）：重试只会白白耗时间
_LLM_FATAL_HTTP = {401, 403, 404}


def set_run_budget(minutes: float | None) -> None:
    """设置整次运行的时间预算（分钟）；None 或 <=0 表示不限制。"""
    global _RUN_DEADLINE
    _RUN_DEADLINE = (time.monotonic() + float(minutes) * 60) if minutes and minutes > 0 else None


def budget_left() -> float:
    return float("inf") if _RUN_DEADLINE is None else _RUN_DEADLINE - time.monotonic()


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
            if e.code in _LLM_FATAL_HTTP:
                raise RuntimeError(f"LLM 调用失败（HTTP {e.code}，不重试）：{e}") from e
            if e.code == 400 and "response_format" in body:
                body.pop("response_format", None)
                log(f"  ! {e.code}，去掉 response_format 重试")
                try:
                    return _llm_once(base_url, headers, body, call_timeout)
                except Exception as inner:  # noqa: BLE001
                    last_error = inner
            else:
                last_error = e
        except Exception as e:  # noqa: BLE001
            last_error = e
        if attempt < attempts - 1:
            wait = min(backoff * (attempt + 1), max(0.0, budget_left() - 20))
            log(f"  ! LLM 调用失败（{attempt + 1}/{attempts}），{wait:.0f}s 后重试：{last_error}")
            time.sleep(wait)
    raise RuntimeError(f"LLM 调用失败（已重试 {attempts} 次）：{last_error}")
