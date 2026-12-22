"""会议论文来源：从各会议的官方论文页抓取已录用论文，补上不在 arXiv 上的工作。

支持的站点（都是公开页面，不需要登录；dblp / OpenReview 的 API 有人机验证，不用）：
  usenix  OSDI / NSDI / ATC / FAST 等的 technical-sessions 页（列表里直接带摘要，PDF 免费）
  mlsys   mlsys.org 新站的公开 JSON 接口（只有标题和作者），摘要和全文读对应的 arXiv 版本
  neurips proceedings.neurips.cc（列表只有标题，摘要和 PDF 在每篇的详情页）
  pmlr    proceedings.mlr.press，按「Proceedings of ICML 2026」这类卷名找卷号
  csconf  github.com/RealZST/csconf-papers 每月从 DBLP 同步的录用列表，用于 ACM 的会议
          （SOSP / EuroSys / ASPLOS / SIGCOMM）。ACM 的 PDF 下载不了，全文读对应的 arXiv 版本

流程（每天一次，跟在 arXiv 深读之后）：
  1. 列表页每 recheck_days 天重新抓一次，新出现的论文按关键词初筛后进入待处理队列
  2. 每天最多给 max_score_per_day 篇补摘要并做摘要打分；分数离阈值太远的直接结束
  3. 分数最高的 deep_read_top_n 篇先查 arXiv 上有没有同名论文：arXiv 流程已经评过的不重复评，
     其余读全文打分；读不到全文的隔几天再试，几次都不行就放弃
  4. 全文分达到阈值的交给日报选片，和 arXiv 论文按分区一起排名；真正推送了才移出队列（mark_picked），
     没排进名额的转进备选池（见 backlog.py），之后每天和新论文一起比较，不再占这里的名额

状态在 state/venues.json：列表页检查时间、待处理队列（含摘要分）、已处理的论文。
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from urllib import parse

from .core import ARXIV_API, RateLimiter, clean, http_get, log
from .fetch import ARXIV_API_LIMITER, _keyword_match, parse_feed
from .fulltext import cached_deep_ids, deep_read_candidates, fetch_pdf_text
from .llm import budget_left
from .scoring import score_with_llm

USENIX = "https://www.usenix.org"
MLSYS = "https://mlsys.org"
NEURIPS = "https://proceedings.neurips.cc"
ICLR = "https://proceedings.iclr.cc"
PMLR = "https://proceedings.mlr.press"
CROSSREF = "https://api.crossref.org/works"
CSCONF = "https://raw.githubusercontent.com/RealZST/csconf-papers/main/data"

DEFAULTS = {
    "recheck_days": 7,          # 列表页多久重新抓一次（论文集发布后基本不变）
    "years_back": 1,            # 除了今年，再看前几年的论文集
    "max_score_per_day": 60,    # 每天最多给多少篇补摘要 + 摘要打分
    "deep_read_top_n": 8,       # 每天最多读几篇全文
    "shortlist_band": 0.5,      # 摘要分低于「阈值 - band」的不再读全文，直接结束
    "queue_days": 30,           # 摘要分够高但一直排不上读全文的，超过这么多天就放弃
    "retry_days": 7,            # 全文读不到时隔几天再试
    "max_attempts": 4,          # 最多试几次
    "done_retention_days": 800,
    "fetch_interval_seconds": 1.0,
}

KINDS = ("usenix", "mlsys", "neurips", "iclr", "pmlr", "csconf", "crossref")


ALERT_AFTER_FAILURES = 3  # 列表连续抓取失败几次后发提醒（失败的列表每天重试）


def _text(fragment: str) -> str:
    """HTML 片段 → 纯文本（去标签、反转义、压空白）。"""
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment or "")))


def _get(url: str, limiter: RateLimiter | None = None, timeout: int = 60) -> str:
    if limiter is not None:
        limiter.wait()
    return http_get(url, timeout=timeout, retries=2).decode("utf-8", "ignore")


# ── 各站点的列表解析 ─────────────────────────────────────────────────────
# 每个条目：id / title / authors / url / pdf（可能为空）/ abstract（可能为空）/ venue / year

def parse_usenix(page: str, slug: str, year: int) -> list[dict]:
    """USENIX technical-sessions 页：<h2><a href="/conference/osdi25/presentation/x">标题</a></h2>，
    后面跟作者和摘要。同页会混有同期举办的其他会议（如 OSDI 页里的 ATC），按路径只取本会议。"""
    conf = f"{slug}{year % 100:02d}"
    pattern = re.compile(
        rf'<h2>\s*<a href="/conference/{re.escape(conf)}/presentation/([\w-]+)">(.*?)</a>\s*</h2>', re.S)
    matches = list(pattern.finditer(page))
    out: dict[str, dict] = {}
    for i, m in enumerate(matches):
        key, title = m.group(1), _text(m.group(2))
        if not title or key in out:
            continue
        chunk = page[m.end():matches[i + 1].start() if i + 1 < len(matches) else m.end() + 20000]
        authors_m = re.search(r'field-name-field-(?:paper-people-text|presented-by).*?<p>(.*?)</p>', chunk, re.S)
        abstract_m = re.search(r'field-name-field-paper-description-long[^>]*>(.*?)</div>', chunk, re.S)
        authors = _usenix_authors(authors_m.group(1)) if authors_m else []
        out[key] = {
            "id": f"{conf}-{key}",
            "title": title,
            "authors": authors,
            "url": f"{USENIX}/conference/{conf}/presentation/{key}",
            "pdf": f"{USENIX}/system/files/{conf}-{key}.pdf",
            "abstract": _text(abstract_m.group(1)) if abstract_m else "",
        }
    return list(out.values())


def _usenix_authors(fragment: str) -> list[str]:
    """「A and B, <em>单位</em>; C, <em>单位</em>」→ [A, B, C]（去掉单位）。"""
    plain = re.sub(r"<em>.*?</em>", "", fragment, flags=re.S)
    names: list[str] = []
    for part in re.split(r",|;|\band\b", _text(plain)):
        name = part.strip()
        if name:
            names.append(name)
    return names


def parse_papers_site(page: str, base: str, prefix: str, year: int) -> list[dict]:
    """NeurIPS / ICLR 论文集（同一套页面）：列表只有标题和作者，摘要和 PDF 在详情页。"""
    pattern = re.compile(
        r'<a title="paper title" href="(/paper_files/paper/\d+/hash/([0-9a-f]+)-Abstract[^"]*\.html)">'
        r'(.*?)</a>\s*<span class="paper-authors">(.*?)</span>', re.S)
    out: dict[str, dict] = {}
    for m in pattern.finditer(page):
        path, digest, title = m.group(1), m.group(2), _text(m.group(3))
        pid = f"{prefix}{year % 100:02d}-{digest[:10]}"
        if title and pid not in out:
            out[pid] = {"id": pid, "title": title,
                        "authors": [a.strip() for a in _text(m.group(4)).split(",") if a.strip()],
                        "url": base + path, "pdf": "", "abstract": ""}
    return list(out.values())


MLSYS_TRACKS = ("Research", "Industry")  # 不要青年学者研讨会（Young Professional Symposium）


def parse_mlsys(data: dict, year: int) -> list[dict]:
    """mlsys.org 的 search_papers 接口：只有标题、作者、track，没有摘要和 PDF，全文读 arXiv 版本。"""
    return [{"id": f"mlsys{year % 100:02d}-{p['id'][:10]}", "title": _text(p["title"]),
             "authors": [str(a.get("name") or "") for a in p.get("authors") or []],
             "url": f"{MLSYS}/{year}/papers/{p['id']}", "pdf": "", "abstract": "", "arxiv_id": "",
             "via_arxiv": True}
            for p in data.get("papers") or [] if p.get("track") in MLSYS_TRACKS and p.get("title")]


def parse_pmlr_volume(page: str, prefix: str, year: int) -> list[dict]:
    pattern = re.compile(
        r'<div class="paper">\s*<p class="title">(.*?)</p>.*?<span class="authors">(.*?)</span>'
        r'.*?\[<a href="(https://proceedings\.mlr\.press/v\d+/([\w-]+)\.html)">abs</a>\]'
        r'(?:\[<a href="([^"]+\.pdf)")?', re.S)
    out: dict[str, dict] = {}
    for m in pattern.finditer(page):
        pid = f"{prefix}{year % 100:02d}-{m.group(4)}"
        title = _text(m.group(1))
        if title and pid not in out:
            out[pid] = {"id": pid, "title": title,
                        "authors": [a.strip() for a in _text(m.group(2)).split(",") if a.strip()],
                        "url": m.group(3), "pdf": m.group(5) or "", "abstract": ""}
    return list(out.values())


_ARXIV_URL = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})")


def parse_csconf(data: dict, name: str, year: int) -> list[dict]:
    """csconf-papers 的 data/<年>/<会议>.json：标题、作者、DOI 链接，部分带 arXiv 编号；没有摘要。"""
    out: dict[str, dict] = {}
    for p in data.get("papers") or []:
        title = clean(str(p.get("title") or ""))
        if not title:
            continue
        links = f"{p.get('arxiv_id') or ''} {p.get('url') or ''} {p.get('pdf_url') or ''}"
        m = (re.match(r"(\d{4}\.\d{4,5})", str(p.get("arxiv_id") or "")) or _ARXIV_URL.search(links))
        key = re.sub(r"\W+", "", str(p.get("doi") or "").rsplit(".", 1)[-1].lower())
        pid = f"{name.lower()}{year % 100:02d}-{key or hashlib.sha256(title.encode()).hexdigest()[:10]}"
        url = str(p.get("url") or "")
        out.setdefault(pid, {
            "id": pid, "title": title,
            "authors": [str(a.get("display_name") or a.get("name") or "") for a in p.get("authors") or []],
            "url": url if url.startswith("https://") else (f"https://arxiv.org/abs/{m.group(1)}" if m else ""),
            "pdf": "", "abstract": "", "arxiv_id": m.group(1) if m else "", "via_arxiv": True})
        pdf = str(p.get("pdf_url") or "")
        if pdf.startswith("https://www.vldb.org/"):  # VLDB 的 PDF 能直接下载，不用等 arXiv 版本
            out[pid].update({"pdf": pdf, "via_arxiv": False})
    return list(out.values())


def parse_crossref(data: dict, label: str, name: str, year: int) -> list[dict]:
    """Crossref 搜索结果 → 指定会议（论文集名称以 label 结尾，可带「(ISCA)」这样的简称）的论文；没有摘要和 PDF。"""
    proceedings = re.compile(rf"{re.escape(label)}(?: \(\w+\))?$", re.I)
    out: dict[str, dict] = {}
    for p in (data.get("message") or {}).get("items") or []:
        title, doi = _text(" ".join(p.get("title") or [])), str(p.get("DOI") or "")
        if not title or not doi or not any(proceedings.search(str(c)) for c in p.get("container-title") or []):
            continue
        pid = f"{name.lower()}{year % 100:02d}-{re.sub(r'[^a-z0-9]+', '-', doi.split('/', 1)[-1].lower())}"
        out.setdefault(pid, {
            "id": pid, "title": title,
            "authors": [" ".join(filter(None, (a.get("given"), a.get("family")))) for a in p.get("author") or []],
            "url": f"https://doi.org/{doi}", "pdf": "", "abstract": "", "arxiv_id": "", "via_arxiv": True})
    return list(out.values())


def pmlr_volume_for(index_page: str, label: str, year: int) -> str | None:
    """在 PMLR 首页找「Proceedings of ICML 2026」对应的卷号（v306）。"""
    m = re.search(rf'<a href="(v\d+)"><b>Volume \d+</b></a>\s*Proceedings of {re.escape(label)} {year}\s*</li>',
                  index_page)
    return m.group(1) if m else None


def parse_detail_page(page: str) -> tuple[str, str]:
    """详情页 → (摘要, PDF 地址)。NeurIPS / PMLR / USENIX 的写法都覆盖。"""
    abstract = ""
    for pattern in (r'<p class="paper-abstract">(.*?)</section>',
                    r'<div id="abstract" class="abstract">(.*?)</div>',
                    r'field-name-field-paper-description[^>]*>.*?<p>(.*?)</div>',
                    r'<meta name="citation_abstract" content="([^"]*)"'):
        m = re.search(pattern, page, re.S)
        if m and _text(m.group(1)):
            abstract = _text(m.group(1))
            break
    pdf = ""
    m = re.search(r'<meta name="citation_pdf_url" content="([^"]+)"', page)
    if m:
        pdf = html.unescape(m.group(1))
    else:
        m = re.search(r'href="(https://www\.usenix\.org/system/files/[^"]+?\.pdf)"', page)
        if m and "slides" not in m.group(1):
            pdf = m.group(1)
    return abstract, pdf


# ── 列表抓取 ──────────────────────────────────────────────────────────────

def listing_key(source: dict, year: int) -> str:
    return f"{str(source.get('name') or source.get('kind')).lower()}-{year}"


def fetch_listing(source: dict, year: int, limiter: RateLimiter | None = None) -> list[dict] | None:
    """抓一个会议某一年的论文列表；该年还没有论文集（404）时返回 None。"""
    kind = source.get("kind")
    name = str(source.get("name") or kind)
    try:
        if kind == "usenix":
            slug = str(source.get("slug") or name).lower()
            page = _get(f"{USENIX}/conference/{slug}{year % 100:02d}/technical-sessions", limiter)
            items = parse_usenix(page, slug, year)
        elif kind == "mlsys":  # 每页最多 50 篇
            items, offset, total = [], 0, 1
            while offset < total:
                data = json.loads(_get(f"{MLSYS}/api/q/search_papers?slug=mlsys&calendar_year={year}"
                                       f"&limit=50&offset={offset}", limiter))
                total, offset = int(data.get("total") or 0), offset + 50
                items += parse_mlsys(data, year)
            if not total:
                return None  # 该年还没有论文
        elif kind in ("neurips", "iclr"):
            base = NEURIPS if kind == "neurips" else ICLR
            page = _get(f"{base}/paper_files/paper/{year}", limiter)
            main = re.search(rf'href="(/paper_files/paper/{year}/vol\d+-main-conference)"', page)
            if main:  # 主会单独一卷，年份页只放了附属 track
                page = _get(base + main.group(1), limiter)
            items = parse_papers_site(page, base, kind, year)
        elif kind == "pmlr":
            label = str(source.get("label") or name)
            volume = pmlr_volume_for(_get(f"{PMLR}/", limiter), label, year)
            if not volume:
                return None
            page = _get(f"{PMLR}/{volume}/", limiter)
            items = parse_pmlr_volume(page, label.lower(), year)
        elif kind == "csconf":
            items = parse_csconf(json.loads(_get(f"{CSCONF}/{year}/{name}.json", limiter)), name, year)
        elif kind == "crossref":
            label = str(source.get("label") or name)
            query = parse.urlencode({"query.container-title": label, "rows": 1000,
                                     "filter": f"from-pub-date:{year},until-pub-date:{year},type:proceedings-article",
                                     "select": "DOI,title,container-title,author"})
            items = parse_crossref(json.loads(_get(f"{CROSSREF}?{query}", limiter, timeout=90)), label, name, year)
        else:
            return None
    except Exception as e:  # noqa: BLE001
        if getattr(e, "code", None) == 404 or "404" in str(e):
            return None
        raise
    venue = f"{name} {year}"
    for item in items:
        item.update({"venue": venue, "year": year, "source_name": name,
                     "section": str(source.get("section") or "infra")})
    return items


def prefilter(items: list[dict], source: dict, keywords: list[str]) -> list[dict]:
    """关键词初筛：mlsys 这种全是相关论文的会议不筛；其余按标题（有摘要时连摘要）匹配主题关键词。"""
    mode = str(source.get("filter") or ("none" if source.get("kind") == "mlsys" else "keywords"))
    if mode == "none" or not keywords:
        return items
    return [p for p in items if _keyword_match(f"{p['title']} {p.get('abstract') or ''}", keywords)]


def section_keywords(cfg: dict, section: str) -> list[str]:
    out: list[str] = []
    for topic in cfg.get("topics") or []:
        if str(topic.get("section") or "infra") == section:
            out += [str(k) for k in topic.get("keywords") or []]
    return list(dict.fromkeys(out))


# ── arXiv 同名查重 ────────────────────────────────────────────────────────

def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def find_many_on_arxiv(titles: list[str]) -> dict[str, dict]:
    """按标题在 arXiv 上查同名论文，一次请求最多查 10 个。返回 {norm_title(标题): 论文}；查询失败抛异常。"""
    out: dict[str, dict] = {}
    for i in range(0, len(titles), 10):
        wanted = {t for t in map(norm_title, titles[i:i + 10]) if t}
        if not wanted:
            continue
        query = " OR ".join(f'ti:"{" ".join(t.split()[:20])}"' for t in sorted(wanted))
        ARXIV_API_LIMITER.wait()
        raw = http_get(f"{ARXIV_API}?{parse.urlencode({'search_query': query, 'max_results': 50})}",
                       retries=2, timeout=30)
        for paper in parse_feed(raw):
            if norm_title(paper["title"]) in wanted:
                out.setdefault(norm_title(paper["title"]), paper)
    return out


def find_on_arxiv(title: str) -> dict | None:
    return find_many_on_arxiv([title]).get(norm_title(title))


def arxiv_abstracts(ids: list[str]) -> dict[str, str]:
    """一次请求查一批 arXiv 论文的摘要。"""
    if not ids:
        return {}
    ARXIV_API_LIMITER.wait()
    query = parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})
    return {p["id"]: p["abstract"] for p in parse_feed(http_get(f"{ARXIV_API}?{query}", retries=2,
                                                              timeout=30))}


# ── 状态 ─────────────────────────────────────────────────────────────────

def refresh_listings(cfg: dict, state: dict, today: str,
                     limiter: RateLimiter | None = None, warnings: list[str] | None = None) -> int:
    """到期的列表页重新抓取，新论文进待处理队列。返回新入队篇数；来源疑似失效时写进 warnings。"""
    conf = DEFAULTS
    listings = state.setdefault("listings", {})
    pending = state.setdefault("pending", {})
    done = state.setdefault("done", {})
    year = int(today[:4])
    cutoff = (date.fromisoformat(today) - timedelta(days=int(conf["recheck_days"]))).isoformat()
    added = 0
    warnings = warnings if warnings is not None else []
    for source in (cfg.get("venues") or {}).get("sources") or []:
        keywords = section_keywords(cfg, str(source.get("section") or "infra"))
        for y in range(year, year - int(conf["years_back"]) - 1, -1):
            key = listing_key(source, y)
            info = listings.get(key) or {}
            if str(info.get("checked") or "") > cutoff:
                continue
            if budget_left() < 240:  # 第一次要抓很多列表：时间不够就留到明天，不耽误日报
                log("[会议] 时间不够，剩下的论文列表明天再抓")
                return added
            try:
                items = fetch_listing(source, y, limiter)
            except Exception as e:  # noqa: BLE001  单个会议失败不影响其他会议
                log(f"[会议] {key}：列表抓取失败（{e}），下次再试")
                failures = int(info.get("failures") or 0) + 1
                listings[key] = {**info, "failures": failures}
                if failures == ALERT_AFTER_FAILURES:
                    warnings.append(f"{key} 的论文列表连续 {failures} 次抓取失败（{e}）")
                continue
            if not items and info.get("papers"):
                warnings.append(f"{key} 的论文列表变空了（原来 {info['papers']} 篇），可能是网站改版")
            if items is None:
                listings[key] = {"checked": today, "papers": 0}
                continue
            matched = prefilter(items, source, keywords)
            new = [p for p in matched if p["id"] not in done and p["id"] not in pending]
            for p in new:
                pending[p["id"]] = {**p, "added": today}
            added += len(new)
            listings[key] = {"checked": today, "papers": len(items), "matched": len(matched)}
            log(f"[会议] {key}：论文 {len(items)} 篇，初筛命中 {len(matched)} 篇，新增待处理 {len(new)} 篇")
    return added


def finish(state: dict, pid: str, today: str, outcome: str, **extra) -> None:
    """一篇论文处理完（入选 / 没达标 / 已在 arXiv / 放弃），移出待处理队列。"""
    state.setdefault("pending", {}).pop(pid, None)
    state.setdefault("done", {})[pid] = {"date": today, "outcome": outcome, **extra}


def mark_picked(state: dict, picks: list[dict], today: str) -> None:
    """推送出去的会议论文移出队列。"""
    for paper in picks:
        if paper.get("source") == "venue":
            finish(state, paper["id"], today, "picked", score=paper["score"])


def mark_held(state: dict, overflow: list[dict], today: str) -> None:
    """达标但没推上的会议论文转进备选池，移出队列。"""
    for paper in overflow:
        if paper.get("source") == "venue" and paper["id"] in (state.get("pending") or {}):
            finish(state, paper["id"], today, "held", score=paper["score"])


def prune_done(state: dict, today: str, days: int) -> None:
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    state["done"] = {k: v for k, v in state["done"].items()
                     if str((v or {}).get("date") or "") >= cutoff}


def due(entry: dict, today: str) -> bool:
    return str(entry.get("next_try") or "") <= today


def to_paper(entry: dict) -> dict:
    """待处理条目 → 和 arXiv 候选同样结构的论文字典（打分、深读、渲染、归档共用）。"""
    authors = entry.get("authors") or []
    if isinstance(authors, str):  # 存盘时合并成了一行
        authors = authors.split("; ")
    return {
        "id": entry["id"], "title": entry["title"], "abstract": entry.get("abstract") or "",
        # 链接不是 https 的条目存盘时 url 为空（slim_state 会去掉），之后按标题找到 arXiv 版本就用它的链接
        "authors": authors,
        "url": entry.get("url") or (f"https://arxiv.org/abs/{entry['arxiv_id']}" if entry.get("arxiv_id") else ""),
        "pdf": entry.get("pdf") or (
            f"https://arxiv.org/pdf/{entry['arxiv_id']}" if entry.get("arxiv_id") else entry.get("url") or ""),
        "venue": entry.get("venue") or "", "categories": [],
        # 论文集里的 PDF 下载不了时，全文读 arXiv 版本
        "arxiv_id": "" if entry.get("pdf") else entry.get("arxiv_id") or "",
        "comment": "", "published": "", "updated": entry.get("added") or "",
        "section": entry.get("section") or "infra", "topics": [], "source": "venue",
        "source_name": entry.get("source_name") or "",
    }


def pdf_abstract(text: str) -> str:
    """从论文全文里取摘要：ABSTRACT 之后的一段；找不到标题就取开头。"""
    m = re.search(r"\bAbstract\b[\s.:—-]*", text[:6000], re.I)
    return clean(text[m.end() if m else 0:][:1500])


def fill_details(entries: list[dict], interval: float = 1.0) -> None:
    """缺摘要或 PDF 的条目抓详情页补上：不同网站并行，同一网站内保持请求间隔。"""
    by_host: dict[str, list[dict]] = {}
    for entry in entries:
        if not entry.get("via_arxiv") and not (entry.get("abstract") and entry.get("pdf")):
            by_host.setdefault(parse.urlsplit(entry["url"]).netloc, []).append(entry)

    def fill(group: list[dict]) -> None:
        limiter = RateLimiter(interval)
        for entry in group:
            try:
                if entry["url"].endswith(".pdf"):  # 没有详情页（VLDB）
                    limiter.wait()
                    entry["abstract"] = pdf_abstract(fetch_pdf_text(entry["id"], url=entry["pdf"]) or "")
                    continue
                abstract, pdf = parse_detail_page(_get(entry["url"], limiter))
            except Exception as e:  # noqa: BLE001
                log(f"    ! {entry['id']} 详情页抓取失败：{e}")
                continue
            entry["abstract"] = entry.get("abstract") or abstract
            entry["pdf"] = entry.get("pdf") or pdf

    if by_host:
        with ThreadPoolExecutor(max_workers=len(by_host), thread_name_prefix="venue") as pool:
            list(pool.map(fill, by_host.values()))


def slim_state(state: dict) -> dict:
    """存盘前去掉还没打分的论文的摘要（打分当天再取）和空字段，作者存成一行，减小提交进 git 的体积。"""
    def slim(entry: dict) -> dict:
        out = {k: v for k, v in entry.items()
               if v not in ("", None, []) and not (k == "abstract" and entry.get("score") is None)}
        if isinstance(out.get("authors"), list):
            out["authors"] = "; ".join(out["authors"])
        return out
    return {**state, "pending": {pid: slim(e) for pid, e in state["pending"].items()}}


# ── 每日处理 ─────────────────────────────────────────────────────────────

def next_batch(pending: dict, today: str, limit: int, source_order: dict[str, int]) -> list[dict]:
    """今天要打分的论文：新的论文集优先，同一年各会议轮流取，避免某个会议独占。"""
    groups: dict[tuple, list[dict]] = {}
    for entry in pending.values():
        if entry.get("score") is None and due(entry, today):
            key = (-int(entry.get("year") or 0), source_order.get(str(entry.get("source_name")), 99))
            groups.setdefault(key, []).append(entry)
    ranked = [(key[0], i, key[1], entry) for key, items in groups.items()
              for i, entry in enumerate(sorted(items, key=lambda e: e["id"]))]
    return [r[3] for r in sorted(ranked, key=lambda r: r[:3])][:limit]


def _retry_later(state: dict, entry: dict, today: str, conf: dict, outcome: str) -> bool:
    """记一次失败：隔 retry_days 天再试；试满 max_attempts 次就放弃。返回是否已放弃。"""
    entry["attempts"] = int(entry.get("attempts") or 0) + 1
    if entry["attempts"] >= int(conf["max_attempts"]):
        finish(state, entry["id"], today, outcome)
        return True
    entry["next_try"] = (date.fromisoformat(today) + timedelta(days=int(conf["retry_days"]))).isoformat()
    return False


def _prepare_abstracts(cfg: dict, state: dict, batch: list[dict], today: str, conf: dict,
                       is_known, stats: dict) -> list[dict]:
    """给这一批论文补摘要，返回可以打分的。arXiv 流程已经评过的直接结束。"""
    interval = float(conf["fetch_interval_seconds"])
    # ACM / IEEE 的论文要靠 arXiv 版本读全文：没有编号的按标题查，查不到的过几天再试
    unknown = [e for e in batch if e.get("via_arxiv") and not e.get("arxiv_id")]
    batch = [e for e in batch if e not in unknown]
    try:
        found = find_many_on_arxiv([e["title"] for e in unknown])
        for entry in unknown:
            paper = found.get(norm_title(entry["title"]))
            if paper:
                entry["arxiv_id"], entry["abstract"] = paper["id"], paper["abstract"]
                batch.append(entry)
            else:
                _retry_later(state, entry, today, conf, "no_fulltext")
    except Exception as e:  # noqa: BLE001
        log(f"[会议] 按标题查 arXiv 失败（{e}），这些论文下次再查")
    for entry in [e for e in batch if e.get("arxiv_id") and is_known(e["arxiv_id"])]:
        stats["on_arxiv"] += 1
        finish(state, entry["id"], today, "on_arxiv", arxiv=entry["arxiv_id"])
        batch.remove(entry)

    need = [e for e in batch if e.get("arxiv_id") and not e.get("abstract")]
    try:
        found_abstracts = arxiv_abstracts([e["arxiv_id"] for e in need])
        for entry in need:
            entry["abstract"] = found_abstracts.get(entry["arxiv_id"]) or ""
    except Exception as e:  # noqa: BLE001
        log(f"[会议] arXiv 摘要查询失败（{e}），这些论文下次再试")
        failed = {e["id"] for e in need}
        batch = [e for e in batch if e["id"] not in failed]

    # USENIX 的摘要都在列表页上，缺摘要时每个会议只需重抓一页
    for source in (cfg.get("venues") or {}).get("sources") or []:
        missing: dict[int, list[dict]] = {}
        for entry in batch:
            if (source.get("kind") == "usenix" and entry.get("source_name") == source.get("name")
                    and not entry.get("abstract")):
                missing.setdefault(int(entry["year"]), []).append(entry)
        for year, entries in missing.items():
            try:
                page = {p["id"]: p for p in fetch_listing(source, year, RateLimiter(interval)) or []}
            except Exception as e:  # noqa: BLE001
                log(f"[会议] {source.get('name')} {year} 摘要抓取失败（{e}），改抓详情页")
                continue
            for entry in entries:
                entry["abstract"] = (page.get(entry["id"]) or {}).get("abstract") or ""
    fill_details(batch, interval)
    ready = []
    for entry in batch:
        if entry.get("abstract"):
            ready.append(entry)
        else:
            _retry_later(state, entry, today, conf, "no_abstract")
    return ready


def process_venues(cfg: dict, state: dict, today: str, thresholds: dict[str, float],
                   save_cache: bool = True, *, is_pushed, is_known,
                   factor: int = 1, extra_interests: str = "") -> tuple[list[dict], dict]:
    """跑一天的会议论文流程，返回 (入选论文, 统计)。state 原地更新，由调用方决定是否保存。

    thresholds：{"infra": 阈值, "ai": 阈值}；is_pushed(id) 为真的论文不重复推；
    is_known(arXiv id) 为真表示 arXiv 流程已经评过；factor 放大当天的处理量；
    extra_interests 追加到打分 / 深读提示词的兴趣画像后（专题用）。"""
    conf = DEFAULTS
    limiter = RateLimiter(float(conf["fetch_interval_seconds"]))
    warnings: list[str] = []
    stats: dict = {"new": refresh_listings(cfg, state, today, limiter, warnings), "scored": 0,
                   "on_arxiv": 0, "deep_ok": 0, "qualified": 0, "warnings": warnings}
    pending: dict = state.setdefault("pending", {})
    order = {str(s.get("name") or s.get("kind")): i
             for i, s in enumerate((cfg.get("venues") or {}).get("sources") or [])}

    # 1) 补摘要 + 摘要打分
    batch = next_batch(pending, today, int(conf["max_score_per_day"]) * factor, order)
    ready = _prepare_abstracts(cfg, state, batch, today, conf, is_known, stats)
    band = float(conf["shortlist_band"])
    for section in ("infra", "ai"):
        group = [e for e in ready if (e.get("section") or "infra") == section]
        scores = score_with_llm([to_paper(e) for e in group], cfg, section, extra_interests) if group else {}
        for entry in group:
            res = scores.get(entry["id"])
            if res is None:
                continue  # 这批 LLM 失败：留在队列里，下次重评
            stats["scored"] += 1
            entry.update({"score": res["score"], "why": res.get("why") or "", "scored_on": today,
                          "topic": res.get("topic") or "", "tags": res.get("tags") or []})
            if res["score"] < thresholds.get(section, 8.0) - band:
                finish(state, entry["id"], today, "below_abstract", score=res["score"])

    # 2) 按摘要分从高到低读全文。没有 arXiv 编号的先按标题查：arXiv 流程评过的不重复评
    expired = (date.fromisoformat(today) - timedelta(days=int(conf["queue_days"]))).isoformat()
    top_n = int(conf["deep_read_top_n"]) * factor
    queue = sorted((e for e in pending.values() if e.get("score") is not None and due(e, today)),
                   key=lambda e: (-float(e["score"]), e["id"]))
    # 读过全文的（有缓存，比如昨天邮件没发出去）再读不花钱，不占名额
    cached: set[str] = set()
    for section in ("infra", "ai"):
        cached |= cached_deep_ids(cfg, [to_paper(e) for e in queue if (e.get("section") or "infra") == section],
                                  section, extra_interests)
    papers: list[dict] = []
    new_reads = 0
    for entry in queue:
        if str(entry.get("scored_on") or today) < expired and not entry.get("attempts"):
            finish(state, entry["id"], today, "expired", score=entry["score"])
            continue
        if entry["id"] not in cached and new_reads >= top_n:
            continue
        if not entry.get("arxiv_id"):
            try:
                found = find_on_arxiv(entry["title"])
            except Exception as e:  # noqa: BLE001  查不了就先不读，免得和 arXiv 流程重复推
                log(f"[会议] arXiv 查重失败（{e}），先不读全文，晚点再试")
                stats["incomplete"] = True
                break
            if found:
                entry["arxiv_id"] = found["id"]
        if entry.get("arxiv_id") and is_known(entry["arxiv_id"]):
            stats["on_arxiv"] += 1
            finish(state, entry["id"], today, "on_arxiv", arxiv=entry["arxiv_id"])
            continue
        paper = to_paper(entry)
        paper.update({"score": entry["score"], "score_source": "abstract",
                      "pick_why": entry.get("why") or "", "pick_topic": entry.get("topic") or "",
                      "pick_tags": entry.get("tags") or []})
        papers.append(paper)
        new_reads += entry["id"] not in cached
    for section in ("infra", "ai"):
        group = [p for p in papers if p["section"] == section]
        if group:
            log(f"[会议] 读全文 {len(group)} 篇（{'AI 前沿' if section == 'ai' else 'AI Infra'}）…")
            stats["deep_ok"] += deep_read_candidates(
                cfg, group, section, today=today, save_cache=save_cache,
                threshold=thresholds.get(section), extra_interests=extra_interests)

    # 3) 全文分达标、最近没推过的交给日报选片；先留在队列里，邮件发出后由 mark_picked / mark_held 移出
    for paper in papers:
        # 只有确实取不到全文才算一次失败；LLM 出错或时间预算用完的留在队列里，明天接着读
        if not paper.get("deep") and paper.get("deep_fail_reason"):
            entry = pending.get(paper["id"])
            if entry is not None:
                gave_up = _retry_later(state, entry, today, conf, "no_fulltext")
                reason = paper.get("deep_fail_reason") or "原因未知"
                log(f"[会议] {paper['id']} 没读到全文（{reason}）" + ("，已放弃" if gave_up else "，过几天再试"))
    qualified = sorted((p for p in papers if p.get("deep")
                        and p["score"] >= thresholds.get(p["section"], 8.0)
                        and not is_pushed(p["id"])),
                       key=lambda p: (-p["score"], p["id"]))
    for paper in papers:
        if paper.get("deep") and paper not in qualified:
            finish(state, paper["id"], today, "below", score=paper["score"])
    stats["qualified"] = len(qualified)
    stats["pending"] = len(pending)
    prune_done(state, today, int(conf["done_retention_days"]))
    return qualified, stats
