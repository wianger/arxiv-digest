"""会议论文来源：从各会议的官方论文页抓取已录用论文，补上不在 arXiv 上的工作。

支持的站点（都是公开页面，不需要登录；dblp / OpenReview 的 API 有人机验证，不用）：
  usenix  OSDI / NSDI / ATC / FAST 等的 technical-sessions 页（列表里直接带摘要，PDF 免费）
  mlsys   proceedings.mlsys.org（列表只有标题，摘要和 PDF 在每篇的详情页）
  neurips proceedings.neurips.cc（同上，和 MLSys 用同一套页面）
  pmlr    proceedings.mlr.press，按「Proceedings of ICML 2026」这类卷名找卷号

流程（每天一次，跟在 arXiv 深读之后）：
  1. 列表页每 recheck_days 天重新抓一次，新出现的论文按关键词初筛后进入待处理队列
  2. 每天最多给 max_score_per_day 篇补摘要并做摘要打分；分数离阈值太远的直接结束
  3. 分数最高的 deep_read_top_n 篇先查 arXiv 上有没有同名论文（有就交给 arXiv 流程，这里不重复推），
     没有的下载 PDF 读全文打分；读不到全文的隔几天再试，几次都不行就放弃
  4. 全文分达到阈值的进日报的「会议新论文」一节，每天最多 max_picks 篇

状态在 state/venues.json：列表页检查时间、待处理队列（含摘要分）、已处理的论文。
"""
from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta
from urllib import parse

from .core import ARXIV_API, RateLimiter, clean, http_get, log
from .fetch import ARXIV_API_LIMITER, _keyword_match, parse_feed
from .fulltext import deep_read_candidates
from .scoring import score_with_llm

UA = "arxiv-daily-digest/1.0"
USENIX = "https://www.usenix.org"
MLSYS = "https://proceedings.mlsys.org"
NEURIPS = "https://proceedings.neurips.cc"
PMLR = "https://proceedings.mlr.press"

DEFAULTS = {
    "recheck_days": 7,          # 列表页多久重新抓一次（论文集发布后基本不变）
    "years_back": 1,            # 除了今年，再看前几年的论文集
    "max_score_per_day": 40,    # 每天最多给多少篇补摘要 + 摘要打分
    "deep_read_top_n": 4,       # 每天最多读几篇全文
    "shortlist_band": 1.0,      # 摘要分低于「阈值 - band」的不再读全文，直接结束
    "max_picks": 3,             # 每天最多推几篇
    "retry_days": 7,            # 全文读不到时隔几天再试
    "max_attempts": 4,          # 最多试几次
    "done_retention_days": 800,
    "fetch_interval_seconds": 1.0,
}

KINDS = ("usenix", "mlsys", "neurips", "pmlr")


def venue_conf(cfg: dict) -> dict:
    conf = dict(DEFAULTS)
    conf.update({k: v for k, v in (cfg.get("venues") or {}).items() if k != "sources"})
    return conf


def _text(fragment: str) -> str:
    """HTML 片段 → 纯文本（去标签、反转义、压空白）。"""
    return clean(html.unescape(re.sub(r"<[^>]+>", " ", fragment or "")))


def _get(url: str, limiter: RateLimiter | None = None, timeout: int = 60) -> str:
    if limiter is not None:
        limiter.wait()
    return http_get(url, timeout=timeout, retries=2, ua=UA).decode("utf-8", "ignore")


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
    """MLSys / NeurIPS 论文集（同一套页面）：列表只有标题和作者，摘要和 PDF 在详情页。"""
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


def pmlr_volume_for(index_page: str, label: str, year: int) -> str | None:
    """在 PMLR 首页找「Proceedings of ICML 2026」对应的卷号（v306）。"""
    m = re.search(rf'<a href="(v\d+)"><b>Volume \d+</b></a>\s*Proceedings of {re.escape(label)} {year}\s*</li>',
                  index_page)
    return m.group(1) if m else None


def parse_detail_page(page: str) -> tuple[str, str]:
    """详情页 → (摘要, PDF 地址)。MLSys / NeurIPS / PMLR / USENIX 的写法都覆盖。"""
    abstract = ""
    for pattern in (r'<p class="paper-abstract">(.*?)</section>',
                    r'<div id="abstract" class="abstract">(.*?)</div>',
                    r'field-name-field-paper-description[^>]*>(.*?)</div>',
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
        elif kind == "mlsys":
            page = _get(f"{MLSYS}/paper_files/paper/{year}", limiter)
            items = parse_papers_site(page, MLSYS, "mlsys", year)
        elif kind == "neurips":
            page = _get(f"{NEURIPS}/paper_files/paper/{year}", limiter)
            main = re.search(rf'href="(/paper_files/paper/{year}/vol\d+-main-conference)"', page)
            if main:  # 主会单独一卷，年份页只放了附属 track
                page = _get(NEURIPS + main.group(1), limiter)
            items = parse_papers_site(page, NEURIPS, "neurips", year)
        elif kind == "pmlr":
            label = str(source.get("label") or name)
            volume = pmlr_volume_for(_get(f"{PMLR}/", limiter), label, year)
            if not volume:
                return None
            page = _get(f"{PMLR}/{volume}/", limiter)
            items = parse_pmlr_volume(page, label.lower(), year)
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


def find_on_arxiv(title: str) -> str | None:
    """按标题在 arXiv 上查同名论文，返回 arXiv id；查不到返回 None。查询失败抛异常。"""
    words = norm_title(title).split()
    if not words:
        return None
    query = "ti:\"" + " ".join(words[:20]) + "\""
    ARXIV_API_LIMITER.wait()
    raw = http_get(f"{ARXIV_API}?{parse.urlencode({'search_query': query, 'max_results': 5})}",
                   retries=2, timeout=30, ua=UA)
    target = norm_title(title)
    for paper in parse_feed(raw):
        if norm_title(paper["title"]) == target:
            return paper["id"]
    return None


# ── 状态 ─────────────────────────────────────────────────────────────────

def refresh_listings(cfg: dict, state: dict, today: str,
                     limiter: RateLimiter | None = None) -> int:
    """到期的列表页重新抓取，新论文进待处理队列。返回新入队篇数。"""
    conf = venue_conf(cfg)
    listings = state.setdefault("listings", {})
    pending = state.setdefault("pending", {})
    done = state.setdefault("done", {})
    year = int(today[:4])
    cutoff = (date.fromisoformat(today) - timedelta(days=int(conf["recheck_days"]))).isoformat()
    added = 0
    for source in (cfg.get("venues") or {}).get("sources") or []:
        if source.get("kind") not in KINDS or source.get("enabled") is False:
            continue
        keywords = section_keywords(cfg, str(source.get("section") or "infra"))
        for y in range(year, year - int(conf["years_back"]) - 1, -1):
            key = listing_key(source, y)
            info = listings.get(key) or {}
            if str(info.get("checked") or "") > cutoff:
                continue
            try:
                items = fetch_listing(source, y, limiter)
            except Exception as e:  # noqa: BLE001  单个会议失败不影响其他会议
                log(f"[会议] {key}：列表抓取失败（{e}），下次再试")
                continue
            if items is None:
                listings[key] = {"checked": today, "papers": 0}
                continue
            matched = prefilter(items, source, keywords)
            new = [p for p in matched if p["id"] not in done and p["id"] not in pending]
            for p in new:
                pending[p["id"]] = {**p, "listing": key, "added": today}
            added += len(new)
            listings[key] = {"checked": today, "papers": len(items), "matched": len(matched)}
            log(f"[会议] {key}：论文 {len(items)} 篇，初筛命中 {len(matched)} 篇，新增待处理 {len(new)} 篇")
    return added


def finish(state: dict, pid: str, today: str, outcome: str, **extra) -> None:
    """一篇论文处理完（入选 / 没达标 / 已在 arXiv / 放弃），移出待处理队列。"""
    state.setdefault("pending", {}).pop(pid, None)
    state.setdefault("done", {})[pid] = {"date": today, "outcome": outcome, **extra}


def prune_done(state: dict, today: str, days: int) -> None:
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    state["done"] = {k: v for k, v in (state.get("done") or {}).items()
                     if str((v or {}).get("date") or "") >= cutoff}


def due(entry: dict, today: str) -> bool:
    return str(entry.get("next_try") or "") <= today


def to_paper(entry: dict) -> dict:
    """待处理条目 → 和 arXiv 候选同样结构的论文字典（打分、深读、渲染、归档共用）。"""
    return {
        "id": entry["id"], "title": entry["title"], "abstract": entry.get("abstract") or "",
        "authors": entry.get("authors") or [], "url": entry["url"], "pdf": entry.get("pdf") or "",
        "venue": entry.get("venue") or "", "categories": [],
        "comment": "", "published": "", "updated": entry.get("added") or "",
        "section": entry.get("section") or "infra", "topics": [], "source": "venue",
        "source_name": entry.get("source_name") or "",
    }


def fill_details(entries: list[dict], limiter: RateLimiter | None = None) -> int:
    """缺摘要或 PDF 的条目抓详情页补上。返回补成功的篇数。"""
    filled = 0
    for entry in entries:
        if entry.get("abstract") and entry.get("pdf"):
            continue
        try:
            abstract, pdf = parse_detail_page(_get(entry["url"], limiter))
        except Exception as e:  # noqa: BLE001
            log(f"    ! {entry['id']} 详情页抓取失败：{e}")
            continue
        entry["abstract"] = entry.get("abstract") or abstract
        entry["pdf"] = entry.get("pdf") or pdf
        filled += 1
    return filled


# ── 每日处理 ─────────────────────────────────────────────────────────────

def _retry_later(state: dict, entry: dict, today: str, conf: dict, outcome: str) -> bool:
    """记一次失败：隔 retry_days 天再试；试满 max_attempts 次就放弃。返回是否已放弃。"""
    entry["attempts"] = int(entry.get("attempts") or 0) + 1
    if entry["attempts"] >= int(conf["max_attempts"]):
        finish(state, entry["id"], today, outcome)
        return True
    entry["next_try"] = (date.fromisoformat(today) + timedelta(days=int(conf["retry_days"]))).isoformat()
    return False


def process_venues(cfg: dict, state: dict, today: str, thresholds: dict[str, float],
                   save_cache: bool = True, is_pushed=None) -> tuple[list[dict], dict]:
    """跑一天的会议论文流程，返回 (入选论文, 统计)。state 原地更新，由调用方决定是否保存。

    thresholds：{"infra": 阈值, "ai": 阈值}；is_pushed(id) 为真的论文不重复推。"""
    conf = venue_conf(cfg)
    limiter = RateLimiter(float(conf["fetch_interval_seconds"]))
    stats: dict = {"new": refresh_listings(cfg, state, today, limiter), "scored": 0,
                   "on_arxiv": 0, "deep_ok": 0, "picked": 0}
    pending: dict = state.setdefault("pending", {})
    order = {str(s.get("name") or s.get("kind")): i
             for i, s in enumerate((cfg.get("venues") or {}).get("sources") or [])}

    # 1) 补摘要 + 摘要打分（新的论文集优先，同一年按配置里的会议顺序）
    unscored = sorted((e for e in pending.values() if e.get("score") is None and due(e, today)),
                      key=lambda e: (-int(e.get("year") or 0),
                                     order.get(str(e.get("source_name")), 99), e["id"]))
    batch = unscored[:int(conf["max_score_per_day"])]
    fill_details(batch, limiter)
    ready = []
    for entry in batch:
        if entry.get("abstract"):
            ready.append(entry)
        else:
            _retry_later(state, entry, today, conf, "no_abstract")
    for section in ("infra", "ai"):
        group = [to_paper(e) for e in ready if (e.get("section") or "infra") == section]
        if not group:
            continue
        scores = score_with_llm(group, cfg, section)
        band = float(conf["shortlist_band"])
        for entry in ready:
            res = scores.get(entry["id"])
            if res is None:
                continue  # 这批 LLM 失败：留在队列里，下次重评
            stats["scored"] += 1
            entry.update({"score": res["score"], "why": res.get("why") or "",
                          "topic": res.get("topic") or "", "tags": res.get("tags") or []})
            if res["score"] < thresholds.get(section, 8.0) - band:
                finish(state, entry["id"], today, "below_abstract", score=res["score"])

    # 2) 按摘要分从高到低：先查 arXiv 有没有同名论文，再读 PDF 全文
    top_n = int(conf["deep_read_top_n"])
    queue = sorted((e for e in pending.values() if e.get("score") is not None and due(e, today)),
                   key=lambda e: (-float(e["score"]), e["id"]))
    shortlist: list[dict] = []
    for entry in queue[:top_n * 3]:
        if len(shortlist) >= top_n:
            break
        try:
            arxiv_id = find_on_arxiv(entry["title"])
        except Exception as e:  # noqa: BLE001  查不了就先不读，免得和 arXiv 流程重复推
            log(f"[会议] arXiv 查重失败（{e}），今天先不读全文")
            break
        if arxiv_id:
            stats["on_arxiv"] += 1
            finish(state, entry["id"], today, "on_arxiv", arxiv=arxiv_id)
            continue
        if not entry.get("pdf"):
            fill_details([entry], limiter)
        shortlist.append(entry)
    papers: list[dict] = []
    for entry in shortlist:
        paper = to_paper(entry)
        paper.update({"score": entry["score"], "score_source": "abstract",
                      "pick_why": entry.get("why") or "", "pick_topic": entry.get("topic") or "",
                      "pick_tags": entry.get("tags") or []})
        papers.append(paper)
    deep_stats: dict = {}
    for section in ("infra", "ai"):
        group = [p for p in papers if p["section"] == section]
        if group:
            log(f"[会议] 读全文 {len(group)} 篇（{'AI 前沿' if section == 'ai' else 'AI Infra'}）…")
            stats["deep_ok"] += deep_read_candidates(
                cfg, group, section, today=today, save_cache=save_cache, stats=deep_stats,
                threshold=thresholds.get(section))
    urls = {p["id"]: p["url"] for p in papers}
    stats["red_flags"] = [{**item, "url": urls.get(item["id"], "")}
                          for item in deep_stats.get("red_flags") or []]

    # 3) 选片：全文分达标、最近没推过；超出每日上限的留到明天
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
                        and not (is_pushed and is_pushed(p["id"]))),
                       key=lambda p: (-p["score"], p["id"]))
    picks = qualified[:int(conf["max_picks"])]
    for paper in papers:
        if paper.get("deep") and (paper in picks or paper not in qualified):
            finish(state, paper["id"], today, "picked" if paper in picks else "below",
                   score=paper["score"])
    stats["picked"] = len(picks)
    stats["pending"] = len(pending)
    prune_done(state, today, int(conf["done_retention_days"]))
    return picks, stats
