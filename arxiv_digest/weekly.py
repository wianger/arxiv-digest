"""周报"""
from __future__ import annotations

import html as html_lib
import json
import re
from datetime import UTC, datetime, timedelta

from .backlog import best_backlog
from .core import local_date, log
from .llm import llm_chat, llm_ready
from .render import (
    _EMAIL_DARK_CSS,
    _EMAIL_FONT,
    _EMAIL_MONO,
    EMAIL_THEME,
    SECTION_INFO,
    _inline_html,
)
from .rubric import rubric_for
from .store import load_doc


def paper_url(item: dict) -> str:
    """每日记录里的论文链接：会议论文记了论文集地址，arXiv 论文按 id 拼。"""
    return str(item.get("url") or f"https://arxiv.org/abs/{item.get('id')}")


# 周报的各节：[(小标题, [条目, ...])]。条目是一行文字（Markdown 行内格式），
# 或入选论文 {"title": Markdown 标题（可带链接）, "score": 分数, "topic": 主题}
Sections = list[tuple[str, list]]


def _pick_md(item: dict) -> str:
    topic = f" · {item['topic']}" if item["topic"] else ""
    return f"**{item['title']}**（{item['score']} 分{topic}）"


def weekly_markdown(header: list[str], sections: Sections) -> str:
    lines = list(header)
    for title, items in sections:
        lines += [f"## {title}", ""]
        lines += [f"- {_pick_md(i) if isinstance(i, dict) else i}" for i in items]
        lines.append("")
    return "\n".join(lines)


def render_weekly_html(subject: str, sections: Sections, data: dict) -> str:
    """周报 HTML：与日报同一套视觉（中性灰阶 + 强调色卡片、暗色模式、手机单列）。"""
    esc = html_lib.escape
    t = EMAIL_THEME
    data = data or {}

    def label(text: str) -> str:
        return (f'<div class="dm-muted" style="font-size:12px;font-weight:700;letter-spacing:.04em;'
                f'color:{t["muted"]};margin:0 0 10px">{esc(text)}</div>')

    def pick_row(item: dict, first: bool) -> str:
        title, score, topic = item["title"], str(item["score"]), item["topic"]
        link_style = f'<a class="dm-ink" style="color:{t["ink"]}" '
        title_html = _inline_html(title).replace("<a ", link_style)
        sep = "" if first else f"border-top:1px solid {t['line']};"
        return (f'<tr><td valign="top" class="dm-border" style="width:48px;padding:9px 0;{sep}">'
                f'<span class="dm-pill" style="display:inline-block;padding:3px 9px;border-radius:999px;'
                f'background:{t["accent_soft"]};color:{t["accent_ink"]};font-family:{_EMAIL_MONO};'
                f'font-size:12px;font-weight:600;line-height:1.4">{esc(score)}</span></td>'
                f'<td class="dm-border" style="padding:9px 0 9px 6px;{sep}">'
                f'<div class="dm-ink" style="font-size:14px;line-height:1.55;font-weight:600;'
                f'color:{t["ink"]}">{title_html}</div>'
                + (f'<div class="dm-muted" style="font-size:12px;color:{t["muted"]};margin-top:2px">'
                   f'{esc(topic)}</div>' if topic else "")
                + '</td></tr>')

    cards: list[str] = []
    for title, items in sections:
        parts: list[str] = []
        rows: list[str] = []
        for item in items:
            if isinstance(item, dict):
                rows.append(pick_row(item, not rows))
                continue
            if rows:
                parts.append(f'<table role="presentation" width="100%" cellpadding="0" '
                             f'cellspacing="0">{"".join(rows)}</table>')
                rows = []
            parts.append(
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td valign="top" class="dm-accent-ink" style="width:16px;padding:4px 0;'
                f'color:{t["accent"]};font-size:14px;line-height:1.75">•</td>'
                f'<td class="dm-body w-body" style="padding:4px 0;font-size:14px;line-height:1.75;'
                f'color:{t["body"]}">{_inline_html(item)}</td></tr></table>')
        if rows:
            parts.append(f'<table role="presentation" width="100%" cellpadding="0" '
                         f'cellspacing="0">{"".join(rows)}</table>')
        cards.append(f"""
  <tr><td class="w-pad" style="padding:0 24px 14px">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="dm-card dm-border"
           style="background:{t['card']};border:1px solid {t['line']};border-radius:16px">
    <tr><td class="w-card" style="padding:18px 22px">{label(title)}{''.join(parts)}</td></tr></table>
  </td></tr>""")

    def stat(value, name: str) -> str:
        return (f'<td class="dm-soft dm-border" width="50%" style="padding:12px 14px;border-radius:12px;'
                f'background:{t["soft"]};border:1px solid {t["line"]}">'
                f'<div class="dm-ink" style="font-family:{_EMAIL_MONO};font-size:20px;font-weight:600;'
                f'line-height:1.2;color:{t["ink"]}">{esc(str(value))}</div>'
                f'<div class="dm-muted" style="font-size:11.5px;color:{t["muted"]};margin-top:2px">{name}</div></td>')

    gap = '<td width="8" style="width:8px;font-size:0">&nbsp;</td>'
    stats_row = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                 f'style="margin:20px 0 0"><tr>{stat(data.get("picked", 0), "入选论文")}{gap}'
                 f'{stat(data.get("days", 0), "运行天数")}'
                 f'</tr></table>')
    picked = data.get("picked", 0)
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="x-apple-disable-message-reformatting">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>{esc(subject)}</title>
<style>
  body {{ margin:0; padding:0; }}
  a {{ text-decoration:none; }}
  @media only screen and (max-width:600px) {{
    .w-wrap {{ width:100% !important; }}
    .w-outer {{ padding:0 !important; }}
    .w-pad {{ padding-left:12px !important; padding-right:12px !important; }}
    .w-card {{ padding:16px !important; }}
    .w-title {{ font-size:26px !important; }}
    .w-body {{ font-size:15px !important; }}
  }}
{_EMAIL_DARK_CSS}
</style></head>
<body class="dm-bg" style="margin:0;padding:0;background:{t['bg']};-webkit-text-size-adjust:100%">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">
{esc(subject)} · 运行 {data.get('days', 0)} 天 · 入选 {picked} 篇
</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="dm-bg" style="background:{t['bg']}">
<tr><td align="center" class="w-outer" style="padding:24px 10px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" class="w-wrap"
       style="width:600px;max-width:100%;font-family:{_EMAIL_FONT}">
  <tr><td class="w-pad" style="padding:28px 24px 24px">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
      <td class="dm-ink" style="font-size:13px;font-weight:700;letter-spacing:-.01em;color:{t['ink']}">
        <span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:{t['accent']};margin-right:7px;vertical-align:1px"></span>arXiv digest
        <span class="dm-muted" style="font-weight:500;color:{t['muted']};letter-spacing:.08em;font-size:11px;margin-left:4px">WEEKLY DIGEST</span></td>
    </tr></table>
    <div class="dm-ink w-title" style="margin:22px 0 0;font-size:30px;line-height:1.25;font-weight:700;
         letter-spacing:-.02em;color:{t['ink']}">本周 {picked} 篇入选</div>
    <div class="dm-muted" style="margin:8px 0 0;font-family:{_EMAIL_MONO};font-size:13px;color:{t['muted']}">{esc(str(data.get('range') or ''))}</div>
    {stats_row}
  </td></tr>
  {''.join(cards)}
  <tr><td class="w-pad dm-muted" style="padding:8px 24px 32px;font-size:11.5px;line-height:1.8;color:{t['faint']}">
    由 <b>arxiv-digest</b> 自动生成 · 每周日 14:30 投递 · 数据来自最近一周的入选论文
  </td></tr>
</table></td></tr></table></body></html>"""


def week_over_week(picks: list[dict], prev_picks: list[dict]) -> dict:
    """本周与上周对比：入选数、平均分、各主题篇数（按本周篇数排序，含上周有、本周没有的主题）。"""
    def avg(items: list[dict]) -> float | None:
        scores = [float(p["score"]) for p in items if p.get("score") is not None]
        return round(sum(scores) / len(scores), 2) if scores else None

    def by_topic(items: list[dict]) -> dict[str, int]:
        out: dict[str, int] = {}
        for p in items:
            key = p.get("topic") or "其他"
            out[key] = out.get(key, 0) + 1
        return out

    now, before = by_topic(picks), by_topic(prev_picks)
    topics = sorted(set(now) | set(before), key=lambda k: (-now.get(k, 0), -before.get(k, 0), k))
    return {"picked": len(picks), "prev_picked": len(prev_picks),
            "avg": avg(picks), "prev_avg": avg(prev_picks),
            "topics": [{"topic": k, "now": now.get(k, 0), "prev": before.get(k, 0)} for k in topics]}


def rubric_averages(picks: list[dict]) -> dict[str, dict]:
    """本周入选论文的分项均分，按分区：{section: {"n": 篇数, "items": [(短名, 均分)]}}。"""
    out: dict[str, dict] = {}
    for section in ("infra", "ai"):
        group = [p for p in picks if p["section"] == section]
        if not group:
            continue
        items = []
        for item in rubric_for(section)["items"]:
            vals = [float(p["rubric"][item["key"]]) for p in group
                    if p["rubric"].get(item["key"]) is not None]
            if vals:
                items.append((item["short"], round(sum(vals) / len(vals), 1)))
        out[section] = {"n": len(group), "items": items}
    return out


def _signed(value: float, digits: int = 0) -> str:
    return f"{value:+.{digits}f}" if digits else f"{value:+d}"


def build_weekly_report(cfg: dict) -> tuple[str, str, str] | None:
    today = local_date(datetime.now(UTC))
    days_back = 6
    start = (today - timedelta(days=days_back)).isoformat()
    end = today.isoformat()
    data = load_doc("digests")
    days = sorted(k for k in data["days"] if start <= k <= end)
    if not days:
        return None
    records = [(d, data["days"][d]) for d in days]
    picks = [t for _, rec in records for t in (rec.get("titles") or [])]
    prev_start = (today - timedelta(days=days_back * 2 + 1)).isoformat()
    prev_end = (today - timedelta(days=days_back + 1)).isoformat()
    prev_picks = [t for d, rec in sorted(data["days"].items())
                  if prev_start <= d <= prev_end for t in (rec.get("titles") or [])]
    wow = week_over_week(picks, prev_picks)
    rubric_avg = rubric_averages(picks)
    must = [m for _, rec in records for m in (rec.get("must_read") or [])]
    summary = {
        "range": f"{start} ~ {end}",
        "days": len(records),
        "picked": len(picks),
        "picks": [{"title": p["title"], "score": p.get("score"), "topic": p.get("topic", "")}
                  for p in sorted(picks, key=lambda x: x.get("score") or 0, reverse=True)[:10]],
        "must_read": must[:7],
        "week_over_week": wow,
        "rubric_averages": {s: dict(v["items"]) for s, v in rubric_avg.items()},
    }

    narrative: dict = {"trends": [], "highlights": [], "watch": []}
    if llm_ready(cfg):
        prompt = ("你在写 AI infra 方向的 arXiv 周报。基于本周数据输出 JSON。"
                  "数据里 week_over_week 是和上周的对比（各主题篇数变化），rubric_averages 是入选论文的分项均分，"
                  "写趋势时请结合这两项（哪些方向在升温 / 降温、本周论文强在哪弱在哪）：\n"
                  '{"trends":["本周值得关注的 2-3 个方向/趋势（每条 <=50 字，要具体）"],'
                  '"highlights":["本周最值得回看的 1-3 篇（标题 + 一句理由）"],'
                  '"watch":["下周值得留意的 1-2 个点"]}\n\n'
                  f"数据：\n{json.dumps(summary, ensure_ascii=False)}")
        try:
            content = llm_chat(cfg, [{"role": "user", "content": prompt}], max_tokens=1100)
            match = re.search(r"\{.*\}", content, re.S)
            if match:
                parsed = json.loads(match.group(0))
                for key in ("trends", "highlights", "watch"):
                    if isinstance(parsed.get(key), list):
                        narrative[key] = [str(x) for x in parsed[key]][:5]
        except Exception as e:  # noqa: BLE001
            log(f"  ! 周报 LLM 总结失败：{e}")

    subject = f"arXiv digest 周报 · {start} ~ {end}"
    header = [f"# arXiv digest 周报 · {start} ~ {end}", "",
              f"> 本周运行 {len(records)} 天 · 入选 {len(picks)} 篇", ""]
    sections: Sections = []
    if narrative["trends"]:
        sections.append(("🔭 本周方向", narrative["trends"]))
    if narrative["highlights"]:
        sections.append(("📌 值得回看", narrative["highlights"]))
    if wow["prev_picked"] or wow["picked"]:
        line = f"入选 {wow['picked']} 篇（上周 {wow['prev_picked']} 篇，{_signed(wow['picked'] - wow['prev_picked'])}）"
        if wow["avg"] is not None and wow["prev_avg"] is not None:
            line += (f" · 平均 {wow['avg']} 分（上周 {wow['prev_avg']}，"
                     f"{_signed(wow['avg'] - wow['prev_avg'], 2)}）")
        rows = [line]
        for row in wow["topics"][:8]:
            diff = row["now"] - row["prev"]
            trend = "↑" if diff > 0 else ("↓" if diff < 0 else "·")
            rows.append(f"{trend} {row['topic']}：{row['now']} 篇（上周 {row['prev']}，{_signed(diff)}）")
        sections.append(("📈 和上周对比", rows))
    if rubric_avg:
        sections.append(("🧮 本周入选的分项均分", [
            f"{SECTION_INFO[section][0]} {SECTION_INFO[section][1]}（{info['n']} 篇）："
            + " · ".join(f"{short} {val:g}" for short, val in info["items"])
            for section, info in rubric_avg.items()]))
    if picks:
        rows = []
        for paper in sorted(picks, key=lambda x: x.get("score") or 0, reverse=True)[:12]:
            title = (f"[{paper['title']}]({paper_url(paper)})"
                     if paper.get("id") else paper["title"])
            topic = paper.get("topic") or ""
            if paper.get("score"):
                rows.append({"title": title, "score": paper["score"], "topic": topic})
            else:
                rows.append(f"**{title}**" + (f"（{topic}）" if topic else ""))
        sections.append(("📄 本周入选论文", rows))
    waiting = best_backlog()
    if waiting:
        sections.append(("🗂 没推上的高质量论文", [
            {"title": f"[{p['title']}]({p['url']})", "score": p["score"], "topic": p["topic"]} for p in waiting]))
    if must:
        sections.append(("🎓 本周必读轮播", must[:7]))
    if narrative["watch"]:
        sections.append(("👀 下周留意", narrative["watch"]))
    md = weekly_markdown(header, sections)

    return subject, md, render_weekly_html(subject, sections, summary)
