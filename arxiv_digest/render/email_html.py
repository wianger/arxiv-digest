"""邮件 HTML：编辑排版风格的卡片流，支持深色模式"""
from __future__ import annotations

import html as html_lib
import re

from ..feedback import feedback_issue_url
from ..prompts import _paper_section
from ..rubric import red_flag_labels, rubric_rows
from .common import (
    SECTION_INFO,
    _date_label,
    _section_emoji,
    _section_groups,
    authors_str,
    source_label,
)

EMAIL_THEME = {
    "bg": "#f4f4f5", "card": "#ffffff", "line": "#e4e4e7", "ink": "#09090b",
    "body": "#3f3f46", "muted": "#71717a", "faint": "#a1a1aa", "soft": "#fafafa",
    "accent": "#4f46e5", "accent_soft": "#eef2ff", "accent_ink": "#3730a3",
}


_EMAIL_FONT = ("-apple-system,BlinkMacSystemFont,'Segoe UI Variable','Segoe UI',"
               "'Helvetica Neue','PingFang SC','Hiragino Sans GB','Microsoft YaHei',"
               "'Noto Sans CJK SC',sans-serif")


_EMAIL_MONO = "ui-monospace,'SF Mono','JetBrains Mono',Menlo,Consolas,monospace"


_EMAIL_DARK_CSS = """  @media (prefers-color-scheme: dark) {
    .dm-bg { background:#09090b !important; }
    .dm-card { background:#18181b !important; }
    .dm-border { border-color:#2e2e33 !important; }
    .dm-soft { background:#1f1f23 !important; }
    .dm-soft-accent { background:#1e1b4b !important; }
    .dm-ink { color:#fafafa !important; }
    .dm-body { color:#d4d4d8 !important; }
    .dm-muted { color:#a1a1aa !important; }
    .dm-accent-ink { color:#c7d2fe !important; }
    .dm-pill { background:#1e1b4b !important; color:#c7d2fe !important; }
    .dm-btn { background:#18181b !important; color:#fafafa !important; border-color:#3f3f46 !important; }
    .dm-btn-solid { background:#fafafa !important; color:#09090b !important; border-color:#fafafa !important; }
    .dm-dash { border-color:#3f3f46 !important; }
    .dm-rule { background:#2e2e33 !important; }
    .dm-bar { background:#818cf8 !important; }
    .dm-flag { color:#f87171 !important; }
  }"""


def render_email_html(primary: dict | None, rest: list[dict], stats: dict, cfg: dict,
                      local_today: str, min_pick: float, low_score: bool = False,
                      must_read: list[dict] | None = None,
                      figure_mode: str = "cid") -> str:
    """邮件 HTML：编辑排版风格的卡片流。

    结构：抬头（日期 + 标题 + 三项数字）→ 今日速览目录 → 每篇一张卡片
    （一句话结论 → 配图 → 摘要 → 机制要点 → 实验/局限 → 标签 → 操作）→ 领域必读 → 页脚。
    只用表格布局 + 内联样式，兼容 Gmail / Outlook / Apple Mail；支持暗色模式与手机单列。
    """
    must_read = must_read or []
    esc = html_lib.escape
    t = EMAIL_THEME
    papers = ([primary] if primary else []) + rest
    picked = len(papers)
    groups = _section_groups(papers)
    both_sections = len(groups) > 1
    order: list[dict] = [p for _, items in groups for p in items] if both_sections else papers
    number = {id(p): i for i, p in enumerate(order, 1)}

    def anchor(p: dict) -> str:
        return "p-" + re.sub(r"[^A-Za-z0-9]", "-", str(p.get("id") or number[id(p)]))

    def label(text: str, color: str = t["muted"], cls: str = "dm-muted") -> str:
        return (f'<div class="{cls}" style="font-size:11px;font-weight:600;letter-spacing:.08em;'
                f'text-transform:uppercase;color:{color};margin:0 0 6px">{esc(text)}</div>')

    def score_pill(score, strong: bool = False) -> str:
        bg, fg, cls = ((t["accent"], "#ffffff", "") if strong
                       else (t["accent_soft"], t["accent_ink"], "dm-pill"))
        return (f'<span class="{cls}" style="display:inline-block;padding:3px 9px;border-radius:999px;'
                f'background:{bg};color:{fg};font-family:{_EMAIL_MONO};font-size:12px;'
                f'font-weight:600;line-height:1.4;white-space:nowrap">{esc(str(score))}</span>')

    def button(text: str, url: str, solid: bool = False) -> str:
        if solid:
            style, cls = f"background:{t['ink']};color:#ffffff;border:1px solid {t['ink']}", "dm-btn-solid"
        else:
            style, cls = f"background:{t['card']};color:{t['ink']};border:1px solid {t['line']}", "dm-btn"
        return (f'<a class="{cls}" href="{esc(url, quote=True)}" style="display:inline-block;'
                f'margin:0 6px 8px 0;padding:8px 14px;border-radius:10px;{style};'
                f'font-size:13px;font-weight:600;line-height:1.3;text-decoration:none">{esc(text)}</a>')

    def feedback(paper: dict) -> str:
        good = feedback_issue_url(cfg, paper, "good")
        bad = feedback_issue_url(cfg, paper, "bad")
        if not good:
            return ""
        style = (f"display:inline-block;margin:0 0 8px 6px;padding:7px 10px;border-radius:10px;"
                 f"color:{t['muted']};font-size:12px;line-height:1.3;text-decoration:none;"
                 f"border:1px dashed {t['line']}")
        return (f'<a class="dm-muted dm-dash" href="{esc(good, quote=True)}" style="{style}">👍 值得读</a>'
                f'<a class="dm-muted dm-dash" href="{esc(bad, quote=True)}" style="{style}">👎 不相关</a>')

    def rubric_table(rows: list[dict], flags: list[str], total) -> str:
        """分项条形：标签 · 进度条 · 分数，下一行是依据；命中红旗项时标出封顶。"""
        body = ""
        for r in rows:
            pct = max(0, min(100, int(round(r["score"] * 10))))
            reason = (f'<tr><td></td><td colspan="2" class="dm-muted" style="padding:0 0 8px;'
                      f'font-size:12px;line-height:1.6;color:{t["muted"]}">{esc(r["reason"])}</td></tr>'
                      if r["reason"] else "")
            body += (
                f'<tr><td class="dm-body" style="width:64px;padding:4px 0;font-size:12.5px;'
                f'color:{t["body"]};white-space:nowrap">{esc(r["label"])}</td>'
                f'<td style="padding:4px 10px 4px 0"><div class="dm-rule" style="height:6px;'
                f'border-radius:3px;background:{t["line"]}"><div class="dm-bar" style="width:{pct}%;height:6px;'
                f'border-radius:3px;background:{t["accent"]}"></div></div></td>'
                f'<td class="dm-ink" align="right" style="width:34px;padding:4px 0;'
                f'font-family:{_EMAIL_MONO};font-size:12.5px;font-weight:600;color:{t["ink"]}">'
                f'{r["score"]:g}</td></tr>{reason}')
        flag_html = "".join(
            f'<div class="dm-flag" style="margin:8px 0 0;font-size:12.5px;line-height:1.6;color:#b91c1c">'
            f'🚩 {esc(f)}（总分封顶 5 分）</div>' for f in flags)
        weights = " / ".join(f"{r['short']} {int(r['weight'] * 100)}%" for r in rows)
        title = f"评分细则 · 加权 {total}" if total is not None else "评分细则"
        return (f'<div style="margin:16px 0 0">{label(title)}'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
                f'{body}</table>{flag_html}'
                f'<div class="dm-muted" style="margin:6px 0 0;font-size:11px;color:{t["faint"]}">'
                f'权重：{esc(weights)}</div></div>')

    def paper_card(paper: dict) -> str:
        deep = paper.get("deep") or {}
        is_primary = primary is not None and paper is primary
        n = number[id(paper)]
        topic = paper.get("pick_topic") or (paper.get("topics") or [""])[0]
        kicker = [f'<span style="font-family:{_EMAIL_MONO}">{n:02d}</span>']
        if topic:
            kicker.append(esc(topic))
        badge = ""
        if is_primary:
            text = "今日最高分" if low_score else "⭐ 今日首选"
            badge = (f'<span style="display:inline-block;margin:0 0 0 8px;padding:2px 8px;'
                     f'border-radius:999px;background:{t["accent"]};color:#ffffff;font-size:11px;'
                     f'font-weight:600;line-height:1.5;vertical-align:1px">{text}</span>')
        cats = " / ".join(paper.get("categories", [])[:3])
        meta = [esc(authors_str(paper, 3))]
        if cats:
            meta.append(f'<span style="font-family:{_EMAIL_MONO};font-size:11.5px">{esc(cats)}</span>')
        venue = str(paper.get("venue") or "").strip()
        if venue:
            meta.append(f"🎓 {esc(venue)}")
        stars = int(paper.get("hf_upvotes") or 0)
        if stars:
            meta.append(f"🔥 HF {stars}")

        parts: list[str] = []
        verdict = paper.get("pick_why") or deep.get("verdict")
        if verdict:
            parts.append(
                f'<div class="dm-soft-accent" style="margin:16px 0 0;padding:14px 16px;'
                f'border-radius:12px;background:{t["accent_soft"]}">'
                f'{label("一句话", t["accent_ink"], "dm-accent-ink")}'
                f'<div class="dm-ink email-verdict" style="font-size:15px;line-height:1.65;'
                f'font-weight:500;color:{t["ink"]}">{esc(verdict)}</div></div>')
        rows = rubric_rows(deep, _paper_section(paper))
        if rows:
            parts.append(rubric_table(rows, red_flag_labels(deep, _paper_section(paper)),
                                      deep.get("score")))
        fig = paper.get("figure") or {}
        if fig:
            src = f"cid:{fig['cid']}" if figure_mode == "cid" and fig.get("cid") else str(fig.get("url") or "")
            if src:
                cap = str(fig.get("caption") or "")[:180]
                cap_html = (f'<div class="dm-muted" style="font-size:11.5px;line-height:1.6;'
                            f'color:{t["muted"]};margin:8px 2px 0">{esc(cap)}</div>' if cap else "")
                parts.append(
                    f'<div style="margin:16px 0 0"><img src="{esc(src, quote=True)}" '
                    f'alt="{esc(cap or "figure", quote=True)}" width="100%" '
                    f'style="display:block;width:100%;height:auto;border-radius:12px;'
                    f'border:1px solid {t["line"]};background:#ffffff">{cap_html}</div>')
        if deep.get("summary"):
            parts.append(f'<div class="dm-body email-body" style="margin:16px 0 0;font-size:14.5px;'
                         f'line-height:1.8;color:{t["body"]}">{esc(deep["summary"])}</div>')
        if deep.get("highlights"):
            rows = "".join(
                f'<tr><td valign="top" class="dm-accent-ink" style="width:26px;padding:5px 0;'
                f'font-family:{_EMAIL_MONO};font-size:12px;line-height:1.75;color:{t["accent"]};'
                f'font-weight:600">{i:02d}</td><td class="dm-body email-body" style="padding:5px 0;'
                f'font-size:14px;line-height:1.75;color:{t["body"]}">{esc(h)}</td></tr>'
                for i, h in enumerate(deep["highlights"][:5], 1))
            parts.append(f'<div style="margin:18px 0 0">{label("机制要点")}'
                         f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
                         f'{rows}</table></div>')
        facts = []
        if deep.get("evidence"):
            facts.append(("实验 / 数据", deep["evidence"]))
        if deep.get("limitations"):
            facts.append(("局限", deep["limitations"]))
        if deep.get("takeaway"):
            facts.append(("对你的启发", deep["takeaway"]))
        if facts:
            cells = "".join(
                f'<div style="{"margin-top:12px;padding-top:12px;border-top:1px solid " + t["line"] if i else ""}"'
                f' class="dm-border">{label(name)}<div class="dm-body" style="font-size:13.5px;'
                f'line-height:1.75;color:{t["body"]}">{esc(text)}</div></div>'
                for i, (name, text) in enumerate(facts))
            parts.append(f'<div class="dm-soft dm-border" style="margin:18px 0 0;padding:14px 16px;'
                         f'border-radius:12px;background:{t["soft"]};border:1px solid {t["line"]}">'
                         f'{cells}</div>')
        tags = paper.get("pick_tags") or []
        if tags:
            chips = "".join(
                f'<span class="dm-muted dm-border" style="display:inline-block;margin:0 6px 6px 0;'
                f'padding:3px 8px;border-radius:6px;border:1px solid {t["line"]};color:{t["muted"]};'
                f'font-family:{_EMAIL_MONO};font-size:11.5px;line-height:1.5">#{esc(tag)}</span>'
                for tag in tags[:6])
            parts.append(f'<div style="margin:16px 0 0">{chips}</div>')
        actions = button(f"{source_label(paper)} ↗", paper["url"], solid=True) + button("PDF", paper["pdf"])
        if paper.get("github"):
            actions += button("代码", paper["github"])
        actions += feedback(paper)
        if not deep:
            parts.append(f'<div class="dm-muted" style="margin:12px 0 0;font-size:12px;'
                         f'color:{t["muted"]}">该篇未取到 HTML 全文，介绍基于摘要</div>')
        top_border = (f"border-top:3px solid {t['accent']};" if is_primary else "")
        return f"""
  <tr><td class="email-pad" style="padding:0 24px 16px">
    <a name="{anchor(paper)}" id="{anchor(paper)}"></a>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="dm-card dm-border"
           style="background:{t['card']};border:1px solid {t['line']};{top_border}border-radius:16px">
    <tr><td class="email-card" style="padding:22px 22px 14px">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
        <td class="dm-muted" style="font-size:12px;line-height:1.5;color:{t['muted']}">{' · '.join(kicker)}{badge}</td>
        <td align="right" valign="top" style="width:60px">{score_pill(paper['score'], is_primary)}</td>
      </tr></table>
      <h2 class="email-title" style="margin:10px 0 6px;font-size:{'21' if is_primary else '19'}px;line-height:1.4;
          font-weight:700;letter-spacing:-.01em;color:{t['ink']}">
        <a class="dm-ink" href="{esc(paper['url'], quote=True)}" style="color:{t['ink']};text-decoration:none">{esc(paper['title'])}</a>
      </h2>
      <div class="dm-muted" style="font-size:12.5px;line-height:1.6;color:{t['muted']}">{' · '.join(meta)}</div>
      {''.join(parts)}
      <div style="margin:18px 0 0">{actions}</div>
    </td></tr></table>
  </td></tr>"""

    def section_head(sec: str, count: int) -> str:
        emoji, name = SECTION_INFO[sec]
        bar = (f'<td width="100%" style="padding-left:12px"><div class="dm-rule" style="height:1px;'
               f'background:{t["line"]};line-height:1px;font-size:1px">&nbsp;</div></td>')
        return (f'<tr><td class="email-pad" style="padding:12px 24px 14px">'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                f'<td class="dm-ink" width="1%" style="white-space:nowrap;font-size:13px;font-weight:700;'
                f'letter-spacing:.02em;color:{t["ink"]}">{emoji} {esc(name)}精选 '
                f'<span class="dm-muted" style="font-weight:500;color:{t["muted"]}">· {count} 篇</span></td>'
                f'{bar}</tr></table></td></tr>')

    # ── 抬头文案
    fresh = stats.get("fresh", 0)
    if low_score and both_sections:
        low_names = " / ".join(SECTION_INFO[s][1] for s in (stats.get("low_sections") or []))
        headline = f"{low_names or '部分板块'} 无论文达标"
        subline = "该方向展示最高分供参考，其余方向照常入选"
        preheader = f"{low_names or '部分板块'} 无达标论文"
    elif low_score:
        top = primary["score"] if primary else "-"
        headline = "今日无达标论文"
        subline = f"以下是最高分的一篇（{top} 分，未达 {min_pick} 分线），仅供参考"
        preheader = f"今日最高 {top} 分（未达 {min_pick} 分线）"
    elif stats.get("empty_day"):
        headline = "今日 arXiv 没有新论文"
        subline = f"以下是 {picked} 篇会议论文" if picked else "公告可能延迟，先看今天的领域必读"
        preheader = headline
    elif picked:
        headline = f"今日 {picked} 篇值得读"
        if both_sections:
            subline = " · ".join(f"{SECTION_INFO[sec][0]} {SECTION_INFO[sec][1]} {len(items)} 篇"
                                 for sec, items in groups)
            subline += f"（阈值 {min_pick} / {stats.get('ai_min_pick', min_pick)} 分）"
        else:
            whole = ("全文" if any(p.get("source") == "venue" for p in order)
                     else "arXiv 全文")
            subline = f"均达到 {min_pick} 分，每篇都读完了{whole}"
        preheader = f"{picked} 篇达标"
    else:
        headline = "今日无达标论文"
        subline = "先看今天的领域必读"
        preheader = headline

    def stat(value, name: str) -> str:
        return (f'<td class="dm-soft dm-border email-stat" width="32%" style="padding:12px 14px;border-radius:12px;'
                f'background:{t["soft"]};border:1px solid {t["line"]}">'
                f'<div class="dm-ink email-stat-num" style="font-family:{_EMAIL_MONO};font-size:20px;font-weight:600;'
                f'line-height:1.2;color:{t["ink"]}">{esc(str(value))}</div>'
                f'<div class="dm-muted" style="font-size:11.5px;color:{t["muted"]};margin-top:2px">{name}</div></td>')

    gap = '<td width="8" style="width:8px;font-size:0">&nbsp;</td>'
    stats_row = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                 f'style="margin:20px 0 0;table-layout:fixed"><tr>{stat(fresh, "新论文扫描")}{gap}'
                 f'{stat(stats.get("deep_read_ok", 0), "全文深读")}{gap}{stat(picked, "入选")}</tr></table>')

    # ── 今日速览目录
    toc = ""
    if picked > 1:
        rows = ""
        for p in order:
            emoji = f"{_section_emoji(p)} " if both_sections else ""
            rows += (f'<tr><td valign="top" style="width:44px;padding:7px 0">{score_pill(p["score"])}</td>'
                     f'<td class="dm-border" style="padding:7px 0 7px 4px;border-bottom:1px solid {t["line"]}">'
                     f'<a class="dm-ink" href="#{anchor(p)}" style="color:{t["ink"]};text-decoration:none;'
                     f'font-size:14px;line-height:1.5;font-weight:500">{emoji}{esc(p["title"])}</a></td></tr>')
        toc = (f'<tr><td class="email-pad" style="padding:0 24px 20px">{label("今日速览")}'
               f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>'
               f'</td></tr>')

    if both_sections:
        cards = "".join(section_head(sec, len(items)) + "".join(paper_card(p) for p in items)
                        for sec, items in groups)
    else:
        cards = "".join(paper_card(p) for p in papers)

    must_html = ""
    if must_read:
        kind_map = {"paper": "论文", "blog": "博客", "news": "新闻源", "tool": "工具"}
        rows = ""
        for i, item in enumerate(must_read):
            kind = kind_map.get(str(item.get("kind") or "paper"), "推荐")
            reading = item.get("reading") or ""
            meta = kind + (f" · {reading}" if reading else "")
            sep = f"margin-top:14px;padding-top:14px;border-top:1px solid {t['line']};" if i else ""
            rows += (f'<div class="dm-border" style="{sep}">'
                     f'<a class="dm-ink" href="{esc(item["url"], quote=True)}" style="color:{t["ink"]};'
                     f'text-decoration:none;font-size:15px;font-weight:600;line-height:1.5">{esc(item["title"])} ↗</a>'
                     f'<div class="dm-muted" style="font-size:12px;color:{t["muted"]};margin:3px 0 6px">{esc(meta)}</div>'
                     f'<div class="dm-body" style="font-size:13.5px;line-height:1.75;color:{t["body"]}">'
                     f'{esc(item.get("why") or "")}</div></div>')
        must_html = f"""
  <tr><td class="email-pad" style="padding:4px 24px 16px">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="dm-card dm-border"
           style="background:{t['card']};border:1px solid {t['line']};border-radius:16px">
    <tr><td class="email-card" style="padding:20px 22px">{label("🎓 领域必读")}{rows}</td></tr></table>
  </td></tr>"""

    scan_line = (f"抓取 {stats.get('fetched', 0)} · 去重 {stats.get('unique', 0)} · "
                 f"新论文 {fresh} · 入选 {picked}") if stats.get("fetched") else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="x-apple-disable-message-reformatting">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>arXiv digest · {local_today}</title>
<style>
  body {{ margin:0; padding:0; }}
  a {{ text-decoration:none; }}
  @media only screen and (max-width:600px) {{
    .email-wrap {{ width:100% !important; }}
    .email-outer {{ padding:0 !important; }}
    .email-pad {{ padding-left:12px !important; padding-right:12px !important; }}
    .email-card {{ padding:18px 16px 10px !important; }}
    .email-header {{ padding:28px 16px 20px !important; }}
    .email-headline {{ font-size:26px !important; }}
    .email-title {{ font-size:18px !important; }}
    .email-body {{ font-size:15px !important; }}
    .email-stat {{ padding:10px 10px !important; }}
    .email-stat-num {{ font-size:18px !important; }}
  }}
{_EMAIL_DARK_CSS}
</style></head>
<body class="dm-bg" style="margin:0;padding:0;background:{t['bg']};-webkit-text-size-adjust:100%">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">
{esc(primary['title'] if primary else '今日无新论文')} · 扫描 {fresh} 篇 · {esc(preheader)}
</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="dm-bg" style="background:{t['bg']}">
<tr><td align="center" class="email-outer" style="padding:24px 10px">
<table role="presentation" width="640" cellpadding="0" cellspacing="0" class="email-wrap"
       style="width:640px;max-width:100%;font-family:{_EMAIL_FONT}">
  <tr><td class="email-header email-pad" style="padding:28px 24px 24px">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
      <td class="dm-ink" style="font-size:13px;font-weight:700;letter-spacing:-.01em;color:{t['ink']}">
        <span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:{t['accent']};margin-right:7px;vertical-align:1px"></span>arXiv digest</td>
      <td align="right" class="dm-muted" style="font-family:{_EMAIL_MONO};font-size:12px;color:{t['muted']}">{esc(_date_label(local_today))}</td>
    </tr></table>
    <div class="dm-ink email-headline" style="margin:22px 0 0;font-size:30px;line-height:1.25;font-weight:700;
         letter-spacing:-.02em;color:{t['ink']}">{esc(headline)}</div>
    <div class="dm-body" style="margin:8px 0 0;font-size:14px;line-height:1.7;color:{t['body']}">{esc(subline)}</div>
    {stats_row}
  </td></tr>
  {toc}
  {cards}
  {must_html}
  <tr><td class="email-pad dm-muted" style="padding:8px 24px 32px;font-size:11.5px;line-height:1.8;color:{t['faint']}">
    {esc(scan_line)}{'<br>' if scan_line else ''}
    由 <b>arxiv-digest</b> 自动生成 · 摘要初筛 + arXiv 全文深读 + 领域必读轮播<br>
    调整标准：<code>interests.md</code>（兴趣画像）· <code>must_read.toml</code>（必读清单）· <code>config.toml</code>（分数线 / 主题）
  </td></tr>
</table>
</td></tr></table>
</body></html>"""
