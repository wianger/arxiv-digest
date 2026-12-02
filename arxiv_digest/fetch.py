"""抓取 arXiv（API / RSS）与 Hugging Face Daily"""
from __future__ import annotations

import html as html_lib
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib import parse

from .core import ARXIV, ARXIV_API, ATOM, HF_DAILY_API, RateLimiter, clean, http_get, log

# arXiv API 要求「每 3 秒不超过 1 次请求」：按请求开始时间计间隔，所有主题、所有页共用。
# 请求本身通常要 2-5 秒，所以大多数时候不需要额外等待（以前每页固定 sleep 3 秒、主题之间 3.5 秒）。
ARXIV_API_LIMITER = RateLimiter(3.0)


def build_query(topic: dict, start: datetime, end: datetime) -> str:
    cats = topic.get("arxiv_categories") or []
    kws = topic.get("keywords") or []
    parts = []
    if cats:
        parts.append("(" + " OR ".join(f"cat:{c}" for c in cats) + ")")
    if kws:
        def clause(kw: str) -> str:
            return f'abs:"{kw}"' if re.search(r"\s", kw) else f"abs:{kw}"
        parts.append("(" + " OR ".join(clause(k) for k in kws) + ")")
    parts.append(f"submittedDate:[{start:%Y%m%d%H%M} TO {end:%Y%m%d%H%M}]")
    return " AND ".join(parts)


def parse_feed(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw)
    papers = []
    for entry in root.findall(ATOM + "entry"):
        raw_id = clean(entry.findtext(ATOM + "id"))
        base_id = re.sub(r"v\d+$", "", raw_id.rstrip("/").rsplit("/", 1)[-1])
        if not base_id:
            continue
        links = entry.findall(ATOM + "link")
        pdf = ""
        for link in links:
            if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                pdf = link.get("href", "")
                break
        primary_el = entry.find(ARXIV + "primary_category")
        papers.append({
            "id": base_id,
            "title": clean(entry.findtext(ATOM + "title")),
            "abstract": clean(entry.findtext(ATOM + "summary")),
            "authors": [clean(a.findtext(ATOM + "name")) for a in entry.findall(ATOM + "author")],
            "published": entry.findtext(ATOM + "published") or "",
            "updated": entry.findtext(ATOM + "updated") or "",
            "primary_category": primary_el.get("term", "") if primary_el is not None else "",
            "categories": [c.get("term", "") for c in entry.findall(ATOM + "category")],
            "comment": clean(entry.findtext(ARXIV + "comment")),
            "journal_ref": clean(entry.findtext(ARXIV + "journal_ref")),
            "pdf": re.sub(r"v\d+$", "", pdf) if pdf else f"https://arxiv.org/pdf/{base_id}",
            "url": f"https://arxiv.org/abs/{base_id}",
        })
    return papers


def parse_dt(s: str) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (ValueError, TypeError):
        return None


def parse_rss_date(value: str) -> datetime | None:
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _keyword_match(text: str, keywords: list[str]) -> bool:
    """按词边界匹配关键词，避免 "IR" 命中 "their"/"first" 这类子串误判。"""
    low = text.lower()
    for kw in keywords:
        probe = str(kw).strip().lower()
        if not probe:
            continue
        if re.search(rf"(?<![a-z0-9]){re.escape(probe)}(?![a-z0-9])", low):
            return True
    return False


def fetch_topic_rss(topic: dict, start: datetime, end: datetime,
                    limit: int = 200, include_replace: bool = False) -> list[dict]:
    """arXiv API 被限流时的回退：抓官方分类 RSS，再在本地按关键词过滤。

    arXiv RSS 同时包含 new / cross / replace 三类公告；replace 是旧论文的修订版，
    默认丢弃（避免把几年前的论文当成今日新论文）。
    """
    keywords = [str(k) for k in (topic.get("keywords") or [])]
    papers: dict[str, dict] = {}
    for idx, cat in enumerate(topic.get("arxiv_categories") or []):
        if idx:
            time.sleep(1.5)
        try:
            raw = http_get(f"https://rss.arxiv.org/rss/{cat}", timeout=60, retries=2)
            root = ET.fromstring(raw)
        except Exception as e:  # noqa: BLE001
            log(f"    ! RSS {cat} 获取失败：{e}")
            continue
        for item in root.iter("item"):
            match = re.search(r"abs/(\d{4}\.\d{4,5})", (item.findtext("link") or ""))
            if not match:
                continue
            pid = match.group(1)
            title = html_lib.unescape(clean(item.findtext("title")))
            desc = clean(item.findtext("description"))
            announce_match = re.search(r"Announce Type:\s*(\w+)", desc)
            announce = (announce_match.group(1) if announce_match else "").lower()
            if announce == "replace" and not include_replace:
                continue
            abstract = desc.split("Abstract:", 1)[1].strip() if "Abstract:" in desc else desc
            abstract = re.sub(r"^arXiv:\S+\s+Announce Type:\s*\w+\s*", "", abstract).strip()
            abstract = html_lib.unescape(abstract)
            published = parse_rss_date(item.findtext("pubDate") or "")
            if published is None or not (start <= published <= end):
                continue
            if keywords and not _keyword_match(title + " " + abstract, keywords):
                continue
            if pid in papers:
                if cat not in papers[pid]["categories"]:
                    papers[pid]["categories"].append(cat)
                continue
            iso = published.strftime("%Y-%m-%dT%H:%M:%SZ")
            papers[pid] = {
                "id": pid, "title": title, "abstract": abstract, "authors": [],
                "published": iso, "updated": iso, "primary_category": "",
                "categories": [cat], "comment": "", "journal_ref": "",
                "pdf": f"https://arxiv.org/pdf/{pid}",
                "url": f"https://arxiv.org/abs/{pid}",
                "rss_fallback": True,
            }
            if len(papers) >= limit:
                return list(papers.values())
    return list(papers.values())


def fetch_topic(topic: dict, start: datetime, end: datetime, settings: dict) -> list[dict]:
    """按提交时间倒序翻页抓取，直到本页最早一篇早于窗口起点或达到 max_pages 安全上限。

    宽主题在 96h 窗口里常常超过一页（200 条）；只取一页会系统性漏掉提交较早、
    索引较晚的论文——而 lookback 窗口恰恰是为了兜住它们。
    """
    query = build_query(topic, start, end)
    page_size = int(settings.get("max_results_per_topic", 200))
    max_pages = max(1, int(settings.get("max_pages_per_topic", 5)))
    ua = f"arxiv-daily-digest/1.0 (contact: {settings.get('contact_email', 'you@example.com')})"
    window: dict[str, dict] = {}
    timeout = int(settings.get("arxiv_timeout_seconds", 30))
    for page in range(max_pages):
        ARXIV_API_LIMITER.wait()
        params = parse.urlencode({
            "search_query": query,
            "start": page * page_size,
            "max_results": page_size,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        })
        raw = http_get(f"{ARXIV_API}?{params}", ua=ua, retries=2, timeout=timeout)
        papers = parse_feed(raw)
        for p in papers:
            dt = parse_dt(p["published"])
            if dt and start <= dt <= end:
                window.setdefault(p["id"], p)
        if len(papers) < page_size:
            break  # 最后一页
        oldest = min((dt for p in papers if (dt := parse_dt(p["published"]))), default=None)
        if oldest is None or oldest < start:
            break  # 已经翻过窗口起点
    else:
        log(f"    ! 主题「{topic.get('name', '?')}」翻到 {max_pages} 页上限仍未覆盖整个时间窗，"
            f"可能漏论文（调大 max_pages_per_topic 或收窄关键词）")
    return list(window.values())


def fetch_hf_daily(limit: int = 100) -> dict[str, dict]:
    """Hugging Face Daily Papers 的社区热度（upvotes / 代码仓库），失败则忽略。"""
    try:
        raw = http_get(f"{HF_DAILY_API}?limit={limit}", retries=2)
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log(f"  ! HF Daily 不可用，跳过热度信号：{e}")
        return {}
    out: dict[str, dict] = {}
    for item in data if isinstance(data, list) else []:
        paper = item.get("paper") or {}
        pid = paper.get("id") or ""
        if not pid:
            continue
        out[re.sub(r"v\d+$", "", pid)] = {
            "upvotes": int(paper.get("upvotes") or 0),
            "github": paper.get("githubRepo") or "",
            "stars": int(paper.get("githubStars") or 0),
        }
    return out
