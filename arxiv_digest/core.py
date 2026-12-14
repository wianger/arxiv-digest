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


DELIVERY_RETRIES = 3  # 邮件最多发几次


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


STAGE_LABELS = {"fetch": "抓取", "hf": "代码链接", "score": "打分", "deep": "精读",
                "venues": "会议论文", "select": "选片配图", "render": "渲染",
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


BEIJING = timezone(timedelta(hours=8))


def local_date(now: datetime | None = None) -> date:
    """项目统一的“今天”：按北京时间计算。

    各类日期和清理阈值都用它，避免 UTC 与北京时间混用导致
    北京时间 00:00~08:00 的记录被记到前一天。"""
    return (now or datetime.now(UTC)).astimezone(BEIJING).date()


def load_config(path: Path) -> dict:
    if not path.exists():
        fatal(f"找不到配置文件 {path}")
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    return _expand_env(cfg)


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
            if i < retries - 1:  # 最后一次失败直接报错，不再白等
                time.sleep(5 * (i + 1))
        except (URLError, TimeoutError, OSError) as e:
            last_err = e
            log(f"  ! 请求失败（{i + 1}/{retries}）：{e}")
            if i < retries - 1:  # 最后一次失败直接报错，不再白等
                time.sleep(5 * (i + 1))
    raise RuntimeError(str(last_err))


def http_post_json(url: str, payload: dict, timeout: int = 30, headers: dict | None = None) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "arxiv-daily-digest/1.0"}
    hdrs.update(headers or {})
    req = request.Request(url, data=data, headers=hdrs, method="POST")
    with request.urlopen(req, timeout=timeout) as resp:
        return resp.read()
