"""抓取 arXiv 论文和 Hugging Face 上的代码链接"""
from __future__ import annotations

import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib import parse

from .core import ARXIV, ARXIV_API, ATOM, HF_DAILY_API, RateLimiter, clean, http_get, log
from .llm import budget_left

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


_TEX_SYMBOLS = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "eta": "η",
                "theta": "θ", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "pi": "π", "rho": "ρ",
                "sigma": "σ", "tau": "τ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
                "Delta": "Δ", "Sigma": "Σ", "Phi": "Φ", "Omega": "Ω", "infty": "∞", "ell": "ℓ", "times": "×", "to": "→",
                "rightarrow": "→", "leq": "≤", "geq": "≥", "approx": "≈", "sim": "~", "cdot": "·", "pm": "±"}


_TEX_ACCENTS = {'"': "\u0308", "'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", "c": "\u0327", "v": "\u030c"}


def plain_title(title: str) -> str:
    """标题里的 LaTeX 换成普通字符：$\\mu$Smith → μSmith，\\textbf{X} → X，H\\"older → Hölder，100\\% → 100%。"""
    text = re.sub(r"""\\(?:(["'`^~])\s*\{?([A-Za-z])\}?|([cv])\{([A-Za-z])\})""",
                  lambda m: unicodedata.normalize("NFC", (m[2] or m[4]) + _TEX_ACCENTS[m[1] or m[3]]), title)
    text = re.sub(r"\\(?:text|math)\w*\s*\{([^{}]*)\}|\\(?:emph|operatorname)\{([^{}]*)\}",
                  lambda m: m.group(1) or m.group(2) or "", text)
    text = re.sub(r"\\([A-Za-z]+) ?", lambda m: _TEX_SYMBOLS.get(m.group(1), m.group(0)), text)
    # $…$ 里有空格又以数字开头的多半是金额（$5 to $10），不动
    text = re.sub(r"(?<!\\)\$(?!\d[^$]*\s)([^$]+)(?<!\\)\$", lambda m: re.sub(r"[{}]", "", m.group(1)), text)
    return re.sub(r"\\([%&#_$])", r"\1", text)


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
            "title": plain_title(clean(entry.findtext(ATOM + "title"))),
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


PAGE_SIZE = 200
MAX_PAGES = 50          # 安全上限（1 万篇）：正常翻不到，只防 API 异常时无限翻页
FETCH_COOLDOWN = 150    # 抓取失败（多半是 arXiv 限流）的：等其他主题 / 专题跑完，再隔这么多秒重试一次
FETCH_MIN_BUDGET = 420  # 运行时间预算剩不到这么多秒就不再翻页，留给打分和精读


def fetch_topic(topic: dict, start: datetime, end: datetime) -> list[dict]:
    """按提交时间倒序翻页抓取，一直翻到覆盖整个时间窗（宽主题 96h 里常超过 1000 篇）。

    翻不完（时间预算不够或碰到安全上限）就抛异常：这个主题按抓取失败处理，
    当天后面的时间点重新抓，不会悄悄漏掉一部分论文。
    """
    query = build_query(topic, start, end)
    window: dict[str, dict] = {}
    for page in range(MAX_PAGES):
        if page and budget_left() < FETCH_MIN_BUDGET:
            raise RuntimeError(f"运行时间不够，翻了 {page} 页还没覆盖整个时间窗")
        ARXIV_API_LIMITER.wait()
        params = parse.urlencode({
            "search_query": query,
            "start": page * PAGE_SIZE,
            "max_results": PAGE_SIZE,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        })
        raw = http_get(f"{ARXIV_API}?{params}", retries=3, timeout=30)
        papers = parse_feed(raw)
        for p in papers:
            dt = parse_dt(p["published"])
            if dt and start <= dt <= end:
                window.setdefault(p["id"], p)
        if len(papers) < PAGE_SIZE:
            break  # 最后一页
        oldest = min((dt for p in papers if (dt := parse_dt(p["published"]))), default=None)
        if oldest is None or oldest < start:
            break  # 已经翻过窗口起点
    else:
        raise RuntimeError(f"翻了 {MAX_PAGES} 页仍未覆盖整个时间窗")
    return list(window.values())


def fetch_code_links(limit: int = 100) -> dict[str, str]:
    """从 Hugging Face Daily Papers 查论文的代码仓库地址，失败则忽略。"""
    try:
        data = json.loads(http_get(f"{HF_DAILY_API}?limit={limit}", retries=2).decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log(f"  ! Hugging Face 不可用，跳过代码链接：{e}")
        return {}
    papers = [item.get("paper") or {} for item in (data if isinstance(data, list) else [])]
    return {re.sub(r"v\d+$", "", str(p["id"])): p["githubRepo"]
            for p in papers if p.get("id") and p.get("githubRepo")}
