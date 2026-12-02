"""兴趣画像与领域必读清单"""
from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from urllib import request
from urllib.error import HTTPError

from . import core
from .core import clean, local_date, log
from .llm import llm_chat, llm_ready
from .store import _atomic_write_text


def load_interests(cfg: dict) -> str:
    settings = cfg.get("settings") or {}
    path = core.ROOT / (settings.get("interests_file") or "interests.md")
    if not path.exists():
        return "（未提供兴趣画像）"
    try:
        return path.read_text(encoding="utf-8")[:6000]
    except OSError:
        return "（读取兴趣画像失败）"


MUST_READ_PROMPT = """你是 AI infra 领域的资深研究者，负责维护一份「领域必读」清单（经典论文 / 官方文档 / 高质量博客 / 权威信息源）。

读者画像：
__INTERESTS__

现有清单（不要重复推荐）：
__EXISTING__

请推荐 __N__ 条新的必读资源，要求：
- 优先：系统会议（OSDI/SOSP/ASPLOS/MLSys/PLDI/CGO/NSDI）的经典或高影响力论文、官方文档、长期有价值的工程博客、权威信息源
- 与 Agent Runtime / Sandbox（OS 隔离、虚拟化、执行环境、工具运行时）或 AI Compiler（IR、codegen、kernel、autotuning）直接相关
- **同一系统 / 同一资源只推荐一次**：如果某主题已在现有清单里，请换一个子方向（宁缺毋滥）
- **URL 必须是真实存在、可公开访问的**；不确定的不要写。arXiv 论文统一用 https://arxiv.org/abs/<id> 形式
- 每条给一句中文「为什么必读」（<=60 字），reading 给预计阅读时间（如 "~30 min" / "持续追"）

只输出 JSON，不要任何解释：
{"items":[{"title":"...","url":"https://...","kind":"paper|blog|news|tool","topic":"Agent Runtime / Sandbox 或 AI Compiler","reading":"~30 min","why":"..."}]}"""


MUST_READ_AUTO_FILE = "must_read_auto.toml"


_TITLE_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "using", "towards", "toward", "via",
    "a", "an", "of", "on", "in", "to", "by", "at", "is", "are", "as", "or", "vs",
    "under", "over", "beyond", "not", "your", "their", "this", "that", "how", "why",
}


def _title_tokens(title: str) -> set[str]:
    """抽取标题里的有辨识度的英文词，用于判断两条必读资源是否主题重复。"""
    tokens = {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", title or "")}
    return {t for t in tokens if t not in _TITLE_STOPWORDS}


def _is_topic_duplicate(title: str, existing: list[dict]) -> bool:
    """两个标题有 ≥2 个有辨识度的词重合时，判为同一主题（避免只重一个通用词误杀）。"""
    tokens = _title_tokens(title)
    if not tokens:
        return False
    for item in existing:
        if len(tokens & _title_tokens(str(item.get("title") or ""))) >= 2:
            return True
    return False


def _must_read_conf(cfg: dict) -> dict:
    return cfg.get("must_read") or {}


def _must_read_paths(cfg: dict) -> tuple[Path, Path]:
    conf = _must_read_conf(cfg)
    base = core.ROOT / (conf.get("file") or "must_read.toml")
    auto = core.ROOT / (conf.get("auto_file") or MUST_READ_AUTO_FILE)
    return base, auto


def load_must_read_items(cfg: dict) -> list[dict]:
    """读取「手写清单 + 自动生成清单」，按 url 去重（手写优先）。"""
    items: list[dict] = []
    for path in _must_read_paths(cfg):
        if not path.exists():
            continue
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            log(f"  ! 读取必读清单 {path.name} 失败：{e}")
            continue
        for item in data.get("items") or []:
            if item.get("title") and item.get("url"):
                items.append(dict(item))
    seen: set[str] = set()
    out: list[dict] = []
    for item in items:
        url = str(item["url"]).strip()
        if url in seen:
            continue
        seen.add(url)
        item["url"] = url
        out.append(item)
    return out


def _write_auto_items(cfg: dict, items: list[dict]) -> None:
    """把自动生成的条目写入 must_read_auto.toml（每次刷新整体重写）。"""
    _, auto_path = _must_read_paths(cfg)
    lines = ["# 由 arXiv digest 自动生成的必读条目（可手动编辑；下次自动刷新会整体重写）", ""]
    for item in items:
        lines.append("[[items]]")
        for key in ("title", "url", "kind", "topic", "reading", "why"):
            value = str(item.get(key) or "").strip()
            if value:
                lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
        lines.append("")
    _atomic_write_text(auto_path, "\n".join(lines))


def _url_alive(url: str, timeout: int = 15) -> bool:
    """粗检 URL 是否可访问，挡掉模型编造的链接（403/429 视为存在但拒绝爬虫）。"""
    if not re.match(r"^https?://\S+$", url):
        return False
    try:
        req = request.Request(url, headers={"User-Agent": "arxiv-daily-digest/1.0 (link check)"})
        with request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except HTTPError as e:
        return e.code in (403, 405, 429)
    except Exception:  # noqa: BLE001
        return False


def generate_must_read_items(cfg: dict, existing: list[dict], count: int) -> list[dict]:
    """用 LLM 生成候选必读条目，并逐条校验 URL 可访问、去重。"""
    if not llm_ready(cfg) or count <= 0:
        return []
    listing = "\n".join(f"- {i.get('title')} | {i.get('url')}" for i in existing[-40:])
    ask_count = max(count * 2, count + 2)  # 多要一些，过滤重复后再取前 count 条
    system = (MUST_READ_PROMPT
              .replace("__INTERESTS__", load_interests(cfg))
              .replace("__EXISTING__", listing or "（空）")
              .replace("__N__", str(ask_count)))
    content = llm_chat(cfg, [{"role": "system", "content": system},
                             {"role": "user", "content": "请按要求生成新的必读条目，只输出 JSON。"}],
                       max_tokens=2000)
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    known = {str(i.get("url") or "").strip() for i in existing}
    out: list[dict] = []
    for row in data.get("items") or []:
        if not isinstance(row, dict):
            continue
        title = clean(str(row.get("title") or ""))
        url = clean(str(row.get("url") or ""))
        if not title or not url or url in known:
            continue
        if _is_topic_duplicate(title, existing):
            log(f"    ! 跳过主题重复：{title[:60]}")
            continue
        if not _url_alive(url):
            log(f"    ! 跳过无效链接：{url}")
            continue
        out.append({
            "title": title, "url": url,
            "kind": clean(str(row.get("kind") or "paper")),
            "topic": clean(str(row.get("topic") or "")),
            "reading": clean(str(row.get("reading") or "")),
            "why": clean(str(row.get("why") or "")),
        })
        known.add(url)
        if len(out) >= count:
            break
    return out


def _refresh_must_read(cfg: dict, meta: dict, reason: str, count: int,
                       local_today: str = "") -> int:
    conf = _must_read_conf(cfg)
    existing = load_must_read_items(cfg)
    log(f"  · 必读清单刷新（{reason}），请求 {count} 条新资源 …")
    try:
        items = generate_must_read_items(cfg, existing, count)
    except Exception as e:  # noqa: BLE001
        log(f"  ! 必读清单生成失败（保持原清单）：{e}")
        return 0
    if not items:
        log("  ! 没有拿到有效的新条目，保持原清单")
        return 0
    _write_auto_items(cfg, items)
    meta["must_read_refreshed_on"] = local_today or local_date(cfg).isoformat()
    meta["must_read_cycle"] = int(meta.get("must_read_cycle") or 0) + 1
    log(f"  ✓ 必读清单已更新：{len(items)} 条（写入 {conf.get('auto_file') or MUST_READ_AUTO_FILE}）")
    for item in items:
        log(f"    + {item['title'][:70]}")
    return len(items)


def pick_must_read(cfg: dict, meta: dict, local_today: str = "") -> list[dict]:
    """轮播「领域必读」；轮完或按每日模式时可自动刷新清单（需配置 LLM）。"""
    conf = _must_read_conf(cfg)
    if not conf.get("enabled", True):
        return []
    per = max(1, int(conf.get("per_digest", 1)))
    mode = str(conf.get("refresh_mode") or "exhausted").lower()
    cycle = int(meta.get("must_read_cycle") or 0)

    if mode == "daily" and llm_ready(cfg) and meta.get("must_read_refreshed_on") != local_today:
        _refresh_must_read(cfg, meta, "每日更新", max(1, int(conf.get("refresh_daily_count", 1))),
                           local_today)
    elif mode == "exhausted" and llm_ready(cfg):
        items_now = load_must_read_items(cfg)
        seen_now = set(meta.get("must_read_seen") or [])
        remaining = [i for i in items_now if i["url"] not in seen_now]
        if len(remaining) < per:
            _refresh_must_read(cfg, meta, f"第 {cycle + 1} 轮轮播完",
                               max(1, int(conf.get("refresh_batch", 6))), local_today)

    items = load_must_read_items(cfg)
    if not items:
        return []
    seen: list[str] = list(meta.get("must_read_seen") or [])  # 保持轮播顺序（不用 set，避免顺序随机）
    fresh = [i for i in items if i["url"] not in set(seen)]
    if len(fresh) < per:
        seen = []
        fresh = items
        meta["must_read_cycle"] = int(meta.get("must_read_cycle") or 0) + 1
        log("  · 必读清单已轮完一遍，从头开始")
    chosen = fresh[:per]
    meta["must_read_seen"] = list(dict.fromkeys(seen + [i["url"] for i in chosen]))
    return chosen


def load_interests_ai(cfg: dict) -> str:
    ai_conf = cfg.get("ai") or {}
    path = core.ROOT / (ai_conf.get("interests_file") or "interests_ai.md")
    if not path.exists():
        return "（未提供 AI 兴趣画像）"
    try:
        return path.read_text(encoding="utf-8")[:6000]
    except OSError:
        return "（读取 AI 兴趣画像失败）"


def _interests_for(cfg: dict, section: str) -> str:
    return load_interests_ai(cfg) if section == "ai" else load_interests(cfg)
