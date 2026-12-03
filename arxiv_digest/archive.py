"""推送记录与 papers/ 论文库归档"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from . import core
from .core import http_get
from .fulltext import choose_figures, extract_figures, fetch_image, shrink_image
from .llm import USAGE
from .prompts import source_label
from .rubric import paper_card
from .store import _atomic_write_text, load_doc, save_doc


def save_digest_record(cfg: dict, local_today: str, picks: list[dict], stats: dict,
                       must_read: list[dict] | None = None) -> None:
    data = load_doc(cfg, "digests")
    days = data.get("days") or {}
    # 无新论文日先推了会议论文、之后重查又补发完整日报时，保留当天已推的会议论文
    new_ids = {p["id"] for p in picks}
    kept = [t for t in (days.get(local_today) or {}).get("titles") or []
            if t.get("source") == "venue" and t.get("id") not in new_ids]
    days[local_today] = {
        "picked": len(picks) + len(kept),
        "titles": kept + [{"id": p["id"], "title": p["title"], "score": p["score"],
                    **({"url": p["url"], "source": "venue"} if p.get("source") == "venue" else {}),
                    "score_source": p.get("score_source") or "abstract",
                    "venue": p.get("venue") or "",
                    "section": p.get("section") or "infra",
                    "topic": p.get("pick_topic") or "",
                    "tags": p.get("pick_tags") or [],
                    "rubric": {k: v.get("score") for k, v in
                               ((p.get("deep") or {}).get("rubric") or {}).items()},
                    "why": p.get("pick_why") or ""} for p in picks],
        "must_read": [m.get("title") for m in (must_read or [])],
        "stats": {"fresh": stats.get("fresh", 0),
                  "fresh_ai": stats.get("fresh_ai", 0),
                  "deep_read_ok": stats.get("deep_read_ok", 0),
                  "min_pick": stats.get("min_pick"),
                  "ai_min_pick": stats.get("ai_min_pick"),
                  "picked_infra": stats.get("picked_infra", 0),
                  "picked_ai": stats.get("picked_ai", 0),
                  "low_score": stats.get("low_score", False),
                  "deep_sources": stats.get("deep_sources") or {},
                  "deep_cached": stats.get("deep_cached", 0),
                  "deep_fail_reasons": stats.get("deep_fail_reasons") or {},
                  "timings": stats.get("timings") or {},
                  "venues": stats.get("venues") or {},
                  "llm": USAGE.snapshot(cfg)},
    }
    cutoff = (datetime.strptime(local_today, "%Y-%m-%d")
              - timedelta(days=60)).strftime("%Y-%m-%d")
    data["days"] = {k: v for k, v in days.items() if k >= cutoff}
    save_doc(cfg, "digests", data)


def save_red_flags(cfg: dict, local_today: str, items: list[dict], keep_days: int = 90) -> None:
    """记录命中红旗的论文（同一天同一篇只记一次），供周报「本周红旗」核对判得准不准。"""
    if not items:
        return
    data = load_doc(cfg, "red_flags")
    existing = [i for i in (data.get("items") or [])
                if not (i.get("date") == local_today and i.get("id") in {x["id"] for x in items})]
    existing += [{**item, "date": local_today} for item in items]
    cutoff = (datetime.strptime(local_today, "%Y-%m-%d")
              - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    data["items"] = [i for i in existing if str(i.get("date") or "") >= cutoff]
    save_doc(cfg, "red_flags", data)


def load_pushed(cfg: dict) -> dict:
    return load_doc(cfg, "pushed")


def recently_pushed(cfg: dict, paper_id: str, local_today: str) -> bool:
    """同一篇论文是否在 push_dedup_days 天内推送过（--force 也不能绕过）。"""
    days_conf = int((cfg.get("settings") or {}).get("push_dedup_days", 30))
    pushed_date = (load_pushed(cfg).get("papers") or {}).get(str(paper_id))
    if not pushed_date:
        return False
    try:
        delta = (datetime.strptime(local_today, "%Y-%m-%d")
                 - datetime.strptime(str(pushed_date), "%Y-%m-%d")).days
    except ValueError:
        return False
    return 0 <= delta <= days_conf


def record_pushed(cfg: dict, papers: list[dict], local_today: str) -> None:
    """记录已推送的论文，避免 --force / 手动重跑造成重复推送。"""
    data = load_doc(cfg, "pushed")
    papers_map = data.get("papers") or {}
    for paper in papers:
        papers_map[str(paper["id"])] = local_today
    cutoff = (datetime.strptime(local_today, "%Y-%m-%d")
              - timedelta(days=400)).strftime("%Y-%m-%d")
    data["papers"] = {k: v for k, v in papers_map.items()
                      if str(v) >= cutoff}
    save_doc(cfg, "pushed", data)


def _paper_page_markdown(paper: dict, local_today: str,
                         figure_rel: str | None = None) -> str:
    """生成单篇论文的归档页（papers/<arxiv-id>.md）。"""
    topic = str(paper.get("topic") or paper.get("pick_topic") or "").strip()
    why = str(paper.get("why") or paper.get("pick_why") or "").strip()
    tags = paper.get("tags") or paper.get("pick_tags") or []
    deep = paper.get("deep") or {}
    summary = str(deep.get("summary") or paper.get("summary") or "").strip()
    highlights = deep.get("highlights") or paper.get("highlights") or []
    evidence = str(deep.get("evidence") or paper.get("evidence") or "").strip()
    limitations = str(deep.get("limitations") or paper.get("limitations") or "").strip()
    authors = paper.get("authors") or []
    cats = paper.get("categories") or []
    pid = str(paper.get("id") or "").strip()
    url = paper.get("url") or f"https://arxiv.org/abs/{pid}"
    pdf = paper.get("pdf") or f"https://arxiv.org/pdf/{pid}"
    github = paper.get("github") or ""
    venue = str(paper.get("venue") or "").strip()
    score = paper.get("score")
    source = "全文深读" if (paper.get("score_source") == "deep" or deep) else "基于摘要"

    meta = [f"**日期**：{local_today}", f"**分数**：{score}/10（{source}）"]
    if topic:
        meta.append(f"**主题**：{topic}")
    if venue:
        meta.append(f"**发表**：{venue}")
    lines = [f"# {str(paper.get('title') or '').strip()}", "",
             "> " + " · ".join(meta), ""]
    if figure_rel:
        lines += [f"![架构图]({figure_rel})", ""]
    links = [f"[{source_label(paper)}]({url})", f"[PDF]({pdf})"]
    if github:
        links.append(f"[代码]({github})")
    lines += [" · ".join(links), ""]
    if why:
        lines += ["## 一句话结论", "", why, ""]
    card = paper_card(paper)
    if card["rubric"]:
        lines += ["## 评分细则", "", "| 分项 | 权重 | 分数 | 依据 |", "| --- | --- | --- | --- |"]
        lines += [f"| {r['label']} | {int(r['weight'] * 100)}% | {r['score']:g} | "
                  f"{r['reason'].replace('|', '/')} |" for r in card["rubric"]]
        lines.append("")
        lines += [f"> 🚩 {flag}（总分封顶 5 分）" for flag in card["red_flags"]]
        if card["red_flags"]:
            lines.append("")
    if card["problem"]:
        lines += ["## 要解决的问题", "", card["problem"], ""]
    if summary:
        lines += ["## 详细介绍", "", summary, ""]
    if highlights:
        lines += ["## 机制要点", ""] + [f"- {h}" for h in highlights] + [""]
    if evidence:
        lines += ["## 实验 / 数据", "", evidence, ""]
    if limitations:
        lines += ["## 局限", "", limitations, ""]
    if card["takeaway"]:
        lines += ["## 对读者的启发", "", card["takeaway"], ""]
    info: list[str] = []
    if authors:
        info.append(f"- **作者**：{', '.join(str(a) for a in authors)}")
    if cats:
        info.append(f"- **分类**：{' / '.join(str(c) for c in cats)}")
    if tags:
        info.append("- **标签**：" + " ".join(f"`{t}`" for t in tags))
    if info:
        lines += ["## 元信息", ""] + info + [""]
    lines += ["---", "", "> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)", ""]
    # 结构化卡片（静态站点等程序读取用；HTML 注释，Markdown 渲染时不可见）
    card_json = json.dumps({**card, "date": local_today}, ensure_ascii=False)
    lines.append(f"{CARD_MARKER}{card_json.replace('-->', '--&gt;')} -->")
    return "\n".join(lines) + "\n"


CARD_MARKER = "<!-- arxiv-digest:card "


def read_paper_card(text: str) -> dict | None:
    """读回归档页里嵌的结构化卡片；旧页面没有时返回 None。"""
    idx = text.rfind(CARD_MARKER)
    if idx < 0:
        return None
    end = text.find(" -->", idx)
    raw = text[idx + len(CARD_MARKER):end if end >= 0 else None]
    try:
        return json.loads(raw.replace("--&gt;", "-->"))
    except ValueError:
        return None


def papers_dir() -> Path:
    return core.ROOT / "papers"


def fetch_arxiv_figures(paper_id: str) -> list[dict]:
    """直接抓 arXiv HTML 抽取 figure（支持 img / object-SVG / 内联 SVG）。"""
    for url in (f"https://arxiv.org/html/{paper_id}",
                f"https://arxiv.org/html/{paper_id}v1"):
        try:
            raw = http_get(url, timeout=60, retries=2, ua="arxiv-daily-digest/1.0")
        except Exception:  # noqa: BLE001
            continue
        figures = extract_figures(raw.decode("utf-8", "ignore"))
        if figures:
            return figures
    return []


def _figure_bytes_for(fig: dict, cfg: dict) -> tuple[bytes, str] | None:
    """把候选 figure 转成可保存的 (bytes, ext)：支持内联/外链 SVG 与位图。"""
    conf = cfg.get("email") or {}
    if fig.get("kind") == "inline_svg" and fig.get("svg_markup"):
        data = str(fig["svg_markup"]).encode("utf-8")
        return (data, "svg") if 0 < len(data) <= 2_000_000 else None
    url = str(fig.get("url") or "")
    if not url:
        return None
    if url.lower().split("?")[0].endswith(".svg"):
        try:
            raw = http_get(url, timeout=60, retries=2, ua="arxiv-daily-digest/1.0")
        except Exception:  # noqa: BLE001
            return None
        head = raw[:2000].lstrip().lower()
        if not raw or len(raw) > 1_500_000:
            return None
        if b"<svg" not in head and not head.startswith(b"<?xml"):
            return None
        return raw, "svg"
    image = fetch_image(url, int(conf.get("max_image_bytes", 2_600_000)),
                        int(conf.get("min_figure_width", 260)),
                        int(conf.get("min_figure_height", 90)))
    if not image:
        return None
    data, ctype = shrink_image(image[0], image[1],
                               int(conf.get("max_figure_width", 1100)),
                               int(conf.get("jpeg_quality", 82)))
    return data, ("png" if ctype.endswith("png") else "jpg")


def paper_figure_url(cfg: dict, paper: dict) -> str | None:
    """给论文库选一张配图，返回 arXiv 上的图片地址（不下载、不提交进 git）。

    优先用邮件已内嵌那张图的原始地址；否则从 arXiv HTML 里按同样规则挑一张。
    内联 SVG 没有独立地址，跳过（归档页仍保留 arXiv 链接）。"""
    def usable(fig: dict) -> str | None:
        url = str(fig.get("url") or "")
        if fig.get("kind") == "inline_svg" or not re.match(r"^https://(www\.)?arxiv\.org/", url):
            return None
        return url

    inline = paper.get("figure") or {}
    url = usable(inline)
    if url:
        return url
    pid = str(paper.get("id") or "").strip()
    if not pid or paper.get("source") == "venue":  # 会议论文没有 arXiv HTML 可挑图
        return None
    figures = fetch_arxiv_figures(pid)
    for cand in choose_figures({"figures": figures}, 4):
        url = usable(cand)
        if url:
            return url
    relaxed = sorted(figures, key=lambda f: -((f.get("width") or 0) * (f.get("height") or 0)))
    for cand in relaxed:
        url = usable(cand)
        if url:
            return url
    return None


def archive_picks(cfg: dict, picks: list[dict], local_today: str) -> int:
    """把入选论文写成 papers/<id>.md（含机制/实验/局限），并尽量保存一张配图。"""
    root = papers_dir()
    root.mkdir(parents=True, exist_ok=True)
    written = 0
    for paper in picks:
        pid = str(paper.get("id") or "").strip()
        if not pid:
            continue
        try:
            figure_rel = paper_figure_url(cfg, paper)
        except Exception:  # noqa: BLE001
            figure_rel = None
        (root / f"{pid}.md").write_text(
            _paper_page_markdown(paper, local_today, figure_rel), encoding="utf-8")
        written += 1
    return written


def parse_paper_page(text: str) -> dict:
    """从归档页 papers/<id>.md 读回索引需要的字段（标题、日期、分数、主题、发表、一句话）。"""
    info: dict = {}
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if not info.get("title") and line.startswith("# "):
            info["title"] = line[2:].strip()
        elif line.startswith("> ") and "**日期**" in line and "date" not in info:
            for part in line[2:].split(" · "):
                m = re.match(r"\*\*(.+?)\*\*：(.*)", part.strip())
                if not m:
                    continue
                key, val = m.group(1), m.group(2).strip()
                if key == "日期":
                    info["date"] = val
                elif key == "分数":
                    sm = re.match(r"([\d.]+)", val)
                    info["score"] = sm.group(1) if sm else val
                elif key == "主题":
                    info["topic"] = val
                elif key == "发表":
                    info["venue"] = val
        elif line.strip() == "## 一句话结论":
            for nxt in lines[idx + 1:]:
                if nxt.strip():
                    if not nxt.startswith("#"):
                        info["why"] = nxt.strip()
                    break
    return info


def _index_cell(text: str, limit: int = 0) -> str:
    text = str(text or "").replace("|", "\\|").replace("\n", " ")
    return text[:limit - 1] + "…" if limit and len(text) > limit else text


def _rubric_cell(card: dict | None) -> str:
    """索引里的分项列：「机 8.5 · 契 9 · 实 8.5 · 新 8」；旧页面没有分项时为「—」。"""
    rows = (card or {}).get("rubric") or []
    if not rows:
        return "—"
    cell = " · ".join(f"{r['short'][0]} {float(r['score']):g}" for r in rows)
    return cell + (" · 🚩" if (card or {}).get("red_flags") else "")


def rebuild_papers_index(cfg: dict) -> int:
    """扫描 papers/*.md 归档页重建 papers/index.md（真正的历史全量索引）。

    结构：主题概览（每个主题的篇数、最高分论文）→ 按月归档（每月一张表，月内按日期、分数倒序，
    带分项分数）。从归档页本身读取，不依赖只保留 60 天的 state/digests.json。"""
    root = papers_dir()
    root.mkdir(parents=True, exist_ok=True)
    entries: list[tuple[str, str, dict, dict | None]] = []
    for page in root.glob("*.md"):
        if page.name == "index.md":
            continue
        try:
            text = page.read_text(encoding="utf-8")
        except OSError:
            continue
        info = parse_paper_page(text)
        if not info.get("title"):
            continue
        entries.append((str(info.get("date") or ""), page.stem, info, read_paper_card(text)))

    def _score(info: dict) -> float:
        try:
            return float(info.get("score") or 0)
        except ValueError:
            return 0.0

    entries.sort(key=lambda e: (e[0], _score(e[2]), e[1]), reverse=True)
    latest = entries[0][0] if entries else "-"
    lines = ["# 论文库 · AI Infra 精选", "",
             f"> 由 arxiv-digest 自动维护 · 共 **{len(entries)}** 篇 · 最近更新 {latest}", ""]

    by_topic: dict[str, list] = {}
    for entry in entries:
        by_topic.setdefault(str(entry[2].get("topic") or "其他"), []).append(entry)
    if by_topic:
        lines += ["## 主题概览", "", "| 主题 | 篇数 | 最近一篇 | 最高分 |", "|---|---|---|---|"]
        for topic, items in sorted(by_topic.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            best = max(items, key=lambda e: _score(e[2]))
            lines.append(f"| {_index_cell(topic)} | {len(items)} | {items[0][0] or '-'} | "
                         f"{best[2].get('score', '')} · [{_index_cell(best[2]['title'], 48)}]({best[1]}.md) |")
        lines.append("")

    months: dict[str, list] = {}
    for entry in entries:
        months.setdefault(entry[0][:7] or "未知日期", []).append(entry)
    for month, items in months.items():
        label = f"{month[:4]} 年 {int(month[5:7])} 月" if len(month) == 7 and month[4] == "-" else month
        lines += [f"## {label}（{len(items)} 篇）", "",
                  "| 日期 | 分数 | 分项 | 主题 | 论文 | 一句话 |", "|---|---|---|---|---|---|"]
        for day, pid, info, card in items:
            topic = _index_cell(info.get("topic"))
            venue = _index_cell(info.get("venue"))
            lines.append(
                f"| {day or '-'} | {info.get('score', '')} | {_rubric_cell(card)} | "
                f"{topic}{f' · {venue}' if venue else ''} | "
                f"[{_index_cell(info['title'])}]({(card or {}).get('url') or f'https://arxiv.org/abs/{pid}'})"
                f" · [详情]({pid}.md) | "
                f"{_index_cell(info.get('why'), 70)} |")
        lines.append("")
    _atomic_write_text(root / "index.md", "\n".join(lines).rstrip() + "\n")
    return len(entries)


def _digest_md_paper_blocks(md: str) -> list[list[str]]:
    """把每日日报 md 拆成每篇论文的原始行块（用于回填历史论文库）。"""
    blocks: list[list[str]] = []
    section = ""
    current: list[str] | None = None
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("## "):
            section = line[3:].strip()
            current = None
            if section.startswith("⭐"):
                current = []
                blocks.append(current)
            continue
        if line.startswith("### ") and section.startswith("📄"):
            current = []
            blocks.append(current)
            continue
        if current is not None:
            current.append(line)
    return blocks


def parse_digest_md_papers(md: str) -> dict[str, dict]:
    """从每日日报 md 中解析出每篇论文的详细字段，按 arXiv id 索引。"""
    out: dict[str, dict] = {}
    for lines in _digest_md_paper_blocks(md):
        fields: dict[str, str] = {}
        summary: list[str] = []
        mechanism: list[str] = []
        in_mechanism = False
        for raw in lines:
            s = raw.strip()
            if not s:
                continue
            if s.startswith("> "):
                summary.append(s[2:].strip())
                continue
            match = re.match(r"- \*\*(.+?)\*\*[：:]\s*(.*)$", s)
            if match:
                key, value = match.group(1).strip(), match.group(2).strip()
                if key == "机制要点":
                    in_mechanism = True
                    continue
                in_mechanism = False
                fields[key] = value
                continue
            if in_mechanism and s.startswith(("·", "•")):
                mechanism.append(s.lstrip("·• ").strip())
        pid = ""
        for key in ("链接", "PDF"):
            found = re.search(r"abs/(\d{4}\.\d{4,5})|pdf/(\d{4}\.\d{4,5})",
                              fields.get(key) or "")
            if found:
                pid = found.group(1) or found.group(2)
                break
        if not pid:
            continue
        out[pid] = {
            "why": fields.get("一句话", ""),
            "summary": " ".join(summary),
            "highlights": mechanism,
            "evidence": fields.get("实验/数据", ""),
            "limitations": fields.get("局限", ""),
            "authors": [a.strip() for a in fields.get("作者", "").split(",") if a.strip()],
            "categories": [c.strip() for c in fields.get("分类", "").split("/") if c.strip()],
            "tags": [t.strip("` ") for t in fields.get("标签", "").split("/") if t.strip()],
            "url": fields.get("链接", ""),
            "pdf": fields.get("PDF", ""),
            "github": fields.get("代码", ""),
            "venue": fields.get("发表", ""),
        }
    return out
