"""通用工具：路径、日志、配置、HTTP、日期"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import tomllib
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from urllib import request
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent.parent


DELIVERY_RETRIES = 3  # 邮件整封重发是幂等的；Telegram 分条发送不重试，避免重复消息


ATOM = "{http://www.w3.org/2005/Atom}"


ARXIV = "{http://arxiv.org/schemas/atom}"


ARXIV_API = "https://export.arxiv.org/api/query"


HF_DAILY_API = "https://huggingface.co/api/daily_papers"


class RateLimiter:
    """多线程共享的最小间隔限速：保证相邻两次请求至少相隔 interval 秒。"""

    def __init__(self, interval: float) -> None:
        self.interval = max(0.0, float(interval))
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if self._next > now:
                time.sleep(self._next - now)
                now = time.monotonic()
            self._next = now + self.interval


def log(msg: str = "") -> None:
    print(msg, flush=True)


def fatal(msg: str) -> None:
    log(f"✗ {msg}")
    sys.exit(1)


STAGE_LABELS = {"fetch": "抓取", "hf": "热度", "score": "打分", "deep": "精读",
                "signals": "信号", "venues": "会议论文", "select": "选片配图", "render": "渲染",
                "deliver": "推送", "archive": "记录归档"}


class StageTimer:
    """按阶段累计耗时：在每个阶段结束处调用 mark(阶段名)，记下距上一个 mark 的秒数。"""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._start = self._last = clock()
        self.stages: dict[str, float] = {}

    def mark(self, name: str) -> None:
        now = self._clock()
        self.stages[name] = round(self.stages.get(name, 0.0) + now - self._last, 1)
        self._last = now

    def snapshot(self) -> dict:
        return {"stages": dict(self.stages), "total": round(self._clock() - self._start, 1)}

    def summary(self) -> str:
        snap = self.snapshot()
        parts = [f"{STAGE_LABELS.get(k, k)} {v:.0f}s" for k, v in snap["stages"].items()]
        return " · ".join(parts + [f"总计 {snap['total']:.0f}s"])


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def load_dotenv() -> None:
    """读取脚本目录下的 .env（本地运行时用，已被 .gitignore 忽略）。"""
    path = ROOT / ".env"
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


KEYWORDS_AUTO_FILE = "keywords_auto.toml"


_UTC_OFFSET_HOURS = 8  # 由 load_config 按 settings.utc_offset_hours 更新


def local_date(cfg: dict | None = None, now: datetime | None = None) -> date:
    """项目统一的“今天”：按 settings.utc_offset_hours（默认北京时间）计算。

    反馈日期、消息日期、各类清理阈值都用它，避免 UTC 与北京时间混用导致
    北京时间 00:00~08:00 的反馈被记到前一天。"""
    hours = _UTC_OFFSET_HOURS
    if cfg is not None:
        hours = int((cfg.get("settings") or {}).get("utc_offset_hours", hours))
    tz = timezone(timedelta(hours=hours))
    return (now or datetime.now(UTC)).astimezone(tz).date()


def load_config(path: Path) -> dict:
    global _UTC_OFFSET_HOURS
    if not path.exists():
        fatal(f"找不到配置文件 {path}")
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg = _expand_env(cfg)
    _merge_extra_keywords(cfg)
    _UTC_OFFSET_HOURS = int((cfg.get("settings") or {}).get("utc_offset_hours", 8))
    return cfg


def _merge_extra_keywords(cfg: dict) -> None:
    """把反馈自动学习的补充关键词（keywords_auto.toml）合并进 topics。"""
    path = ROOT / KEYWORDS_AUTO_FILE
    if not path.exists():
        return
    try:
        with open(path, "rb") as f:
            extra = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return
    by_name = {str(t.get("name") or ""): t for t in (cfg.get("topics") or [])}
    for item in extra.get("topics") or []:
        topic = by_name.get(str(item.get("name") or ""))
        if not topic:
            continue
        words = topic.setdefault("keywords", [])
        seen = {str(w).lower() for w in words}
        for word in item.get("keywords") or []:
            word = str(word).strip()
            if word and word.lower() not in seen:
                words.append(word)
                seen.add(word.lower())


def _expand_env(obj):
    if isinstance(obj, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), obj)
    if isinstance(obj, list):
        return [_expand_env(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _expand_env(v) for k, v in obj.items()}
    return obj


def http_get(url: str, timeout: int = 60, retries: int = 3,
             ua: str = "arxiv-daily-digest/1.0",
             headers: dict | None = None) -> bytes:
    hdrs = {"User-Agent": ua, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    last_err: Exception | None = None
    for i in range(retries):
        try:
            req = request.Request(url, headers=hdrs)
            with request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except HTTPError as e:
            if e.code == 429:  # arXiv 限流：按 Retry-After 等一会儿再试
                wait = 20 * (i + 1)
                try:
                    wait = max(20, int(e.headers.get("Retry-After") or wait))
                except (TypeError, ValueError):
                    pass
                wait = min(wait, 120)
                last_err = e
                log(f"  ! 429 限流，等待 {wait}s 后重试（{i + 1}/{retries}）")
                if i < retries - 1:
                    time.sleep(wait)
                continue
            if 400 <= e.code < 500:  # 参数错误，重试也没用
                raise
            last_err = e
            log(f"  ! 请求失败（{i + 1}/{retries}）：{e}")
            time.sleep(5 * (i + 1))
        except (URLError, TimeoutError, OSError) as e:
            last_err = e
            log(f"  ! 请求失败（{i + 1}/{retries}）：{e}")
            time.sleep(5 * (i + 1))
    raise RuntimeError(str(last_err))


def http_post_json(url: str, payload: dict, timeout: int = 30, headers: dict | None = None) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "arxiv-daily-digest/1.0"}
    hdrs.update(headers or {})
    req = request.Request(url, data=data, headers=hdrs, method="POST")
    with request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_json(url: str, method: str = "GET", payload: dict | None = None,
              headers: dict | None = None, timeout: int = 30) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    hdrs = {"Content-Type": "application/json; charset=utf-8",
            "User-Agent": "arxiv-daily-digest/1.0", "Accept": "application/json"}
    hdrs.update(headers or {})
    req = request.Request(url, data=data, headers=hdrs, method=method)
    with request.urlopen(req, timeout=timeout) as resp:
        return resp.read()
