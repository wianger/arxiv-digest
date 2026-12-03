"""Telegram 消息：概览 + 逐篇卡片"""
from __future__ import annotations

import html as html_lib
import re

from ..core import clean
from ..prompts import _paper_section
from ..rubric import red_flag_labels, rubric_bar_lines, rubric_rows
from .common import (
    SECTION_INFO,
    _date_label,
    _section_emoji,
    _section_groups,
    _section_name,
    authors_str,
    source_label,
)


def join_with_limit(lines: list[str], limit: int = 3900) -> str:
    """按行拼接，保证每行（含链接标签）完整，不破坏 Telegram HTML。"""
    note = "…（内容过长已截断，完整版见邮件）"
    reserve = len(note.encode("utf-8")) + 1
    out, total = [], 0
    for line in lines:
        size = len(line.encode("utf-8")) + 1
        if total + size > limit - reserve:
            out.append(note)
            break
        out.append(line)
        total += size
    return "\n".join(out)


def _tg_cap(text: str, limit: int) -> str:
    text = clean(str(text or ""))
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"


def _tg_hashtags(tags: list[str], limit: int = 4) -> str:
    out = []
    for tag in (tags or [])[:limit]:
        slug = re.sub(r"[^\w]+", "_", str(tag)).strip("_")
        if slug:
            out.append("#" + slug)
    return " ".join(out)


def render_telegram(primary: dict | None, rest: list[dict], stats: dict,
                    local_today: str, min_pick: float,
                    must_read: list[dict] | None = None,
                    photo_cards: bool = True,
                    low_score: bool = False) -> list[dict]:
    """TG 消息组：1 条目录式概览 + 每篇一条卡片（有架构图时发带图卡片）。

    卡片结构：编号/板块/分数 → 标题 → 作者 → 一句话结论（引用块）→
    机制/实验/局限（可折叠引用块）→ 话题标签 → 链接。
    返回 [{"text": HTML, "photo": 图片URL或None}, ...]，便于 send_telegram 分类型发送。
    """
    must_read = must_read or []
    esc = html_lib.escape
    papers = ([primary] if primary else []) + rest
    groups = _section_groups(papers)
    both_sections = len(groups) > 1
    order = [p for _, items in groups for p in items] if both_sections else papers
    deep_ok = stats.get("deep_read_ok", 0)

    header = [f"<b>arXiv digest</b> · {esc(_date_label(local_today))}"]
    if low_score:
        low_sections = stats.get("low_sections") or []
        low_names = " / ".join(SECTION_INFO[s][1] for s in low_sections) if low_sections else ""
        header.append(f"{low_names or '今日'}无论文达标（展示最高分供参考）· 阈值 {min_pick} 分")
    elif stats.get("empty_day"):
        header.append(f"今日 arXiv 无新论文 · 阈值 {min_pick} 分")
    elif papers:
        header.append(f"今日 <b>{len(papers)}</b> 篇值得读 · 扫描 {stats.get('fresh', 0)} · "
                      f"深读 {deep_ok}")
    else:
        header.append(f"今日无论文达标 · 阈值 {min_pick} 分")

    def toc_line(p: dict) -> str:
        star = "⭐ " if (primary is not None and p is primary and not low_score) else ""
        return (f'<code>{p["score"]}</code> {star}<a href="{esc(p["url"], quote=True)}">'
                f'{esc(_tg_cap(p["title"], 64))}</a>')

    if papers:
        if both_sections:
            for sec, items in groups:
                emoji, name = SECTION_INFO[sec]
                header += ["", f"{emoji} <b>{name}</b> · {len(items)} 篇"]
                header += [toc_line(p) for p in items]
        else:
            header.append("")
            header += [toc_line(p) for p in order]
    if low_score and not both_sections and primary:
        header += ["", f"<i>今日没有论文达到 {min_pick} 分，以上是最高分的 1 篇"
                       f"（{primary['score']} 分），供参考</i>"]
    elif not papers and stats.get("empty_day"):
        header += ["", "<i>今天 arXiv 还没有新论文（公告可能延迟），先看今日领域必读</i>"]
    elif not papers:
        header += ["", "<i>今日没有达标的论文，先看今日领域必读</i>"]
    if must_read:
        item = must_read[0]
        header += ["", f'🎓 <b>今日必读</b> · <a href="{esc(item["url"], quote=True)}">'
                       f'{esc(_tg_cap(str(item.get("title") or ""), 60))}</a>']
    if papers:
        header += ["", "<i>逐篇卡片见下方 · 完整版（机制 / 实验 / 局限）见邮件</i>"]
    messages: list[dict] = [{"text": join_with_limit(header), "photo": None}]

    # 卡片顺序必须与 tg_paper_meta（首选 + 其余）一致，表情反馈按消息顺序对应论文
    total = len(papers)
    for idx, paper in enumerate(papers, 1):
        deep = paper.get("deep") or {}
        is_primary = primary is not None and paper is primary
        if low_score and is_primary:
            tag = "📌 <b>今日最高分</b>"
        elif is_primary:
            tag = "⭐ <b>今日首选</b>"
        else:
            tag = f"<b>{idx:02d}</b> / {total:02d}"
        if both_sections:
            tag += f" · {_section_emoji(paper)} {_section_name(paper)}"
        tag += f" · <code>{paper['score']}</code>"
        verdict = _tg_cap(paper.get("pick_why") or deep.get("verdict") or "", 120)
        highlights = [_tg_cap(h, 60) for h in (deep.get("highlights") or [])[:3]]
        evidence = _tg_cap(deep.get("evidence") or "", 110)
        limitations = _tg_cap(deep.get("limitations") or "", 80)
        takeaway = _tg_cap(deep.get("takeaway") or "", 80)
        section = _paper_section(paper)
        bars = rubric_bar_lines(deep, section)
        flags = red_flag_labels(deep, section)
        reasons = [f"{r['short']} {r['score']:g}  {esc(_tg_cap(r['reason'], 50))}"
                   for r in rubric_rows(deep, section) if r["reason"]]
        cats = " / ".join(paper.get("categories", [])[:2])
        byline = esc(_tg_cap(authors_str(paper, 2), 46)) + (f" · {esc(cats)}" if cats else "")
        title = esc(paper["title"])
        url = esc(paper["url"], quote=True)
        links = [f'<a href="{url}">{esc(source_label(paper))}</a>',
                 f'<a href="{esc(paper["pdf"], quote=True)}">PDF</a>']
        if paper.get("github"):
            links.append(f'<a href="{esc(paper["github"], quote=True)}">代码</a>')
        link_line = "🔗 " + " · ".join(links)
        venue_text = esc(str(paper.get("venue") or "").strip())
        hashtags = _tg_hashtags(paper.get("pick_tags") or [])

        head = [tag, f'<b><a href="{url}">{title}</a></b>', f"<i>{byline}</i>"]
        if venue_text:
            head.append(f"🎓 {venue_text}")
        quote = f"<blockquote>💡 {esc(verdict)}</blockquote>" if verdict else ""
        score_block = (f"<pre>{esc(chr(10).join(bars))}</pre>" if bars else "")
        if flags:
            score_block += "".join(f"\n🚩 {esc(_tg_cap(f, 40))}（封顶 5 分）" for f in flags)

        details: list[str] = []
        if highlights:
            details.append("<b>机制</b>")
            details += [f"{_CIRCLED[i]} {esc(h)}" for i, h in enumerate(highlights)]
        if evidence:
            details += (["", f"<b>实验</b>  {esc(evidence)}"] if details else [f"<b>实验</b>  {esc(evidence)}"])
        if limitations:
            details += ["", f"<b>局限</b>  {esc(limitations)}"] if details else [f"<b>局限</b>  {esc(limitations)}"]
        if takeaway:
            details += ["", f"<b>启发</b>  {esc(takeaway)}"] if details else [f"<b>启发</b>  {esc(takeaway)}"]
        if reasons:
            details += (["", "<b>评分依据</b>"] if details else ["<b>评分依据</b>"]) + reasons
        body = head + ([quote] if quote else []) + ([score_block] if score_block else [])
        if details:
            body.append("<blockquote expandable>" + "\n".join(details) + "</blockquote>")
        elif not deep:
            body.append("<i>未取到全文，介绍基于摘要</i>")
        if hashtags:
            body.append(hashtags)
        body.append(link_line)
        text = join_with_limit(body)

        photo = None
        figure = paper.get("figure") or {}
        if photo_cards and figure.get("url"):
            photo = str(figure["url"])
            caption = head + ([quote] if quote else []) + ([score_block] if score_block else []) + [
                link_line, "<i>完整机制 / 实验 / 局限见邮件</i>"]
            text = join_with_limit(caption, limit=1000)
        messages.append({"text": text, "photo": photo})
    return messages
