"""周报"""
from __future__ import annotations

import html as html_lib
import json
import re
from datetime import UTC, datetime, timedelta, timezone

from .core import STAGE_LABELS, log
from .feedback import load_feedback, suggest_topic_keywords
from .fulltext import DEEP_FAIL_LABELS, FULLTEXT_SOURCE_LABELS
from .llm import llm_chat, llm_ready
from .render import (
    _EMAIL_DARK_CSS,
    _EMAIL_FONT,
    _EMAIL_MONO,
    EMAIL_THEME,
    SECTION_INFO,
    _inline_html,
    _tg_cap,
    join_with_limit,
)
from .rubric import red_flag_labels, rubric_for
from .store import load_doc, save_doc


def paper_url(item: dict) -> str:
    """每日记录里的论文链接：会议论文记了论文集地址，arXiv 论文按 id 拼。"""
    return str(item.get("url") or f"https://arxiv.org/abs/{item.get('id')}")


def _weekly_blocks(md: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """把周报 Markdown 拆成 [(小标题, [(类型, 文本)...]), ...]。"""
    sections: list[tuple[str, list[tuple[str, str]]]] = []
    title, blocks = "", []
    for raw in md.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            if title or blocks:
                sections.append((title, blocks))
            title, blocks = line[3:].strip(), []
        elif line.startswith("# ") or not line:
            continue
        elif line.startswith(">"):
            blocks.append(("quote", line.lstrip("> ").strip()))
        elif line.startswith("- "):
            blocks.append(("item", line[2:].strip()))
        else:
            blocks.append(("para", line))
    if title or blocks:
        sections.append((title, blocks))
    return sections


_WEEKLY_PICK_RE = re.compile(r"^\*\*(.+)\*\*（(\d+(?:\.\d+)?) 分(?: · (.+))?）$")


def render_weekly_html(subject: str, md: str, data: dict) -> str:
    """周报 HTML：与日报同一套视觉（中性灰阶 + 强调色卡片、暗色模式、手机单列）。"""
    esc = html_lib.escape
    t = EMAIL_THEME
    data = data or {}
    pos = len(data.get("feedback_positive") or [])
    neg = len(data.get("feedback_negative") or [])

    def label(text: str) -> str:
        return (f'<div class="dm-muted" style="font-size:12px;font-weight:700;letter-spacing:.04em;'
                f'color:{t["muted"]};margin:0 0 10px">{esc(text)}</div>')

    def pick_row(m: re.Match, first: bool) -> str:
        title, score, topic = m.group(1), m.group(2), m.group(3) or ""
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
    for title, blocks in _weekly_blocks(md):
        if not title:  # 开头的「本周运行 N 天…」与数字卡片重复，不再单列
            continue
        parts: list[str] = []
        rows: list[str] = []
        for kind, text in blocks:
            m = _WEEKLY_PICK_RE.match(text) if kind == "item" else None
            if m:
                rows.append(pick_row(m, not rows))
                continue
            if rows:
                parts.append(f'<table role="presentation" width="100%" cellpadding="0" '
                             f'cellspacing="0">{"".join(rows)}</table>')
                rows = []
            content = _inline_html(text)
            if kind == "item":
                parts.append(
                    f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                    f'<td valign="top" class="dm-accent-ink" style="width:16px;padding:4px 0;'
                    f'color:{t["accent"]};font-size:14px;line-height:1.75">•</td>'
                    f'<td class="dm-body w-body" style="padding:4px 0;font-size:14px;line-height:1.75;'
                    f'color:{t["body"]}">{content}</td></tr></table>')
            elif kind == "quote":
                parts.append(
                    f'<div class="dm-soft-accent dm-ink" style="margin:6px 0;padding:12px 14px;'
                    f'border-radius:12px;background:{t["accent_soft"]};font-size:14px;'
                    f'line-height:1.7;color:{t["ink"]}">{content}</div>')
            else:
                parts.append(f'<div class="dm-body w-body" style="margin:6px 0;font-size:14px;'
                             f'line-height:1.75;color:{t["body"]}">{content}</div>')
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
        return (f'<td class="dm-soft dm-border" width="33%" style="padding:12px 14px;border-radius:12px;'
                f'background:{t["soft"]};border:1px solid {t["line"]}">'
                f'<div class="dm-ink" style="font-family:{_EMAIL_MONO};font-size:20px;font-weight:600;'
                f'line-height:1.2;color:{t["ink"]}">{esc(str(value))}</div>'
                f'<div class="dm-muted" style="font-size:11.5px;color:{t["muted"]};margin-top:2px">{name}</div></td>')

    gap = '<td width="8" style="width:8px;font-size:0">&nbsp;</td>'
    stats_row = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
                 f'style="margin:20px 0 0"><tr>{stat(data.get("picked", 0), "入选论文")}{gap}'
                 f'{stat(data.get("days", 0), "运行天数")}{gap}{stat(f"{pos}/{neg}", "👍 / 👎 反馈")}'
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
    由 <b>arxiv-digest</b> 自动生成 · 每周日 10:00 投递 · 数据来自最近一周的入选论文与反馈
  </td></tr>
</table></td></tr></table></body></html>"""


def weekly_llm_usage(records: list) -> dict:
    """汇总一周每日记录里的 LLM 用量（stats.llm）。"""
    keys = ("calls", "errors", "prompt_tokens", "cached_tokens", "completion_tokens")
    total: dict = {k: 0 for k in keys}
    cost, currency = None, ""
    for _, rec in records:
        usage = (rec.get("stats") or {}).get("llm") or {}
        for k in keys:
            total[k] += int(usage.get(k) or 0)
        if usage.get("cost") is not None:
            cost = (cost or 0.0) + float(usage["cost"])
            currency = usage.get("currency") or currency
    total["cost"] = round(cost, 4) if cost is not None else None
    total["currency"] = currency
    return total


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
        group = [p for p in picks if (p.get("section") or "infra") == section and p.get("rubric")]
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


def weekly_red_flags(cfg: dict, start: str, end: str) -> list[dict]:
    """本周命中红旗的论文（按日期）。"""
    items = load_doc(cfg, "red_flags").get("items") or []
    return sorted((i for i in items if start <= str(i.get("date") or "") <= end),
                  key=lambda i: (str(i.get("date")), str(i.get("id"))))


def weekly_run_health(records: list) -> dict:
    """汇总一周的运行耗时（stats.timings）和精读情况（全文来源、缓存命中、未完成原因）。"""
    totals, stage_sum, stage_days = [], {}, {}
    sources: dict[str, int] = {}
    fails: dict[str, int] = {}
    cached = 0
    for _, rec in records:
        st = rec.get("stats") or {}
        timings = st.get("timings") or {}
        if timings.get("total"):
            totals.append(float(timings["total"]))
            for k, v in (timings.get("stages") or {}).items():
                stage_sum[k] = stage_sum.get(k, 0.0) + float(v)
                stage_days[k] = stage_days.get(k, 0) + 1
        for k, v in (st.get("deep_sources") or {}).items():
            sources[k] = sources.get(k, 0) + int(v)
        for k, v in (st.get("deep_fail_reasons") or {}).items():
            fails[k] = fails.get(k, 0) + int(v)
        cached += int(st.get("deep_cached") or 0)
    stage_avg = {k: round(stage_sum[k] / stage_days[k], 1) for k in stage_sum}
    slowest = max(stage_avg.items(), key=lambda kv: kv[1]) if stage_avg else None
    return {"runs": len(totals),
            "avg_seconds": round(sum(totals) / len(totals), 1) if totals else None,
            "max_seconds": max(totals) if totals else None,
            "stage_avg": stage_avg, "slowest": list(slowest) if slowest else None,
            "deep_sources": sources, "deep_cached": cached, "deep_fail_reasons": fails,
            "venues": weekly_venues(records)}


def weekly_venues(records: list) -> dict:
    """会议论文一周的处理量；队列剩余取最后一天的值。"""
    days = [v for _, rec in sorted(records, key=lambda r: r[0])
            if (v := (rec.get("stats") or {}).get("venues"))]
    if not days:
        return {}
    out = {k: sum(int(d.get(k) or 0) for d in days) for k in ("scored", "deep_ok", "picked")}
    return {**out, "pending": int(days[-1].get("pending") or 0)}


def weekly_self_check(cfg: dict, records: list, picks: list[dict],
                      pos: list, neg: list,
                      threshold_changes: list) -> dict:
    """周报自检：评分松紧、主题分布、反馈闭环是否在工作。"""
    fallback_days = sum(1 for _, rec in records
                        if (rec.get("stats") or {}).get("low_score"))
    scores = [p.get("score") for p in picks if p.get("score")]
    by_topic: dict[str, int] = {}
    for paper in picks:
        key = paper.get("topic") or "其他"
        by_topic[key] = by_topic.get(key, 0) + 1
    total = sum(by_topic.values())
    dominant_topic, dominant_count = ("", 0)
    if by_topic:
        dominant_topic, dominant_count = max(by_topic.items(), key=lambda kv: kv[1])
    feedback_total = len(pos) + len(neg)
    flags: list[str] = []
    if fallback_days >= 3:
        flags.append(f"{fallback_days} 天无达标论文 → 阈值可能偏严")
    if feedback_total == 0:
        flags.append("本周 0 条反馈 → 反馈学习/权重未生效")
    if total >= 5 and dominant_count / total >= 0.6:
        flags.append(f"主题偏科：{dominant_topic} 占 {dominant_count}/{total}")
    health = weekly_run_health(records)
    budget = float((cfg.get("settings") or {}).get("run_budget_minutes", 12)) * 60
    if health["max_seconds"] and budget > 0 and health["max_seconds"] >= 0.8 * budget:
        flags.append(f"最长一次运行 {health['max_seconds']:.0f}s，接近时间预算 {budget:.0f}s"
                     " → 考虑减少精读篇数或提高并发")
    no_text = health["deep_fail_reasons"].get("no_fulltext", 0)
    read = sum(health["deep_sources"].values())
    if no_text >= 3 and no_text >= 0.15 * (read + no_text):
        flags.append(f"{no_text} 篇取不到全文（共尝试 {read + no_text} 篇）→ 检查网络或安装 pypdfium2")
    return {
        "fallback_days": fallback_days,
        "avg_score": round(sum(scores) / len(scores), 2) if scores else None,
        "top_score": max(scores) if scores else None,
        "picks": len(picks),
        "days": len(records),
        "feedback_total": feedback_total,
        "dominant_topic": dominant_topic,
        "dominant_share": round(dominant_count / total, 2) if total else 0,
        "threshold": float((cfg.get("settings") or {}).get("min_pick_score") or 0),
        "threshold_changes": [[d, v, pv] for d, v, pv in threshold_changes],
        "run": health,
        "flags": flags,
    }


def build_weekly_report(cfg: dict) -> tuple[str, str, list[str], str] | None:
    tz = timezone(timedelta(hours=int((cfg.get("settings") or {}).get("utc_offset_hours", 8))))
    today = datetime.now(UTC).astimezone(tz).date()
    days_back = max(1, int((cfg.get("weekly") or {}).get("lookback_days", 7))) - 1
    start = (today - timedelta(days=days_back)).isoformat()
    end = today.isoformat()
    data = load_doc(cfg, "digests")
    days = sorted(k for k in (data.get("days") or {}) if start <= k <= end)
    if not days:
        return None
    records = [(d, data["days"][d]) for d in days]
    picks = [t for _, rec in records for t in (rec.get("titles") or [])]
    prev_start = (today - timedelta(days=days_back * 2 + 1)).isoformat()
    prev_end = (today - timedelta(days=days_back + 1)).isoformat()
    prev_picks = [t for d, rec in sorted((data.get("days") or {}).items())
                  if prev_start <= d <= prev_end for t in (rec.get("titles") or [])]
    wow = week_over_week(picks, prev_picks)
    rubric_avg = rubric_averages(picks)
    feedback = [i for i in (load_feedback(cfg).get("items") or [])
                if start <= str(i.get("date") or "") <= end]
    pos = [i for i in feedback if i.get("action") == "positive"]
    neg = [i for i in feedback if i.get("action") == "negative"]
    must = [m for _, rec in records for m in (rec.get("must_read") or [])]
    summary = {
        "range": f"{start} ~ {end}",
        "days": len(records),
        "picked": len(picks),
        "by_topic": {},
        "picks": [{"title": p["title"], "score": p.get("score"), "topic": p.get("topic", "")}
                  for p in sorted(picks, key=lambda x: x.get("score") or 0, reverse=True)[:10]],
        "feedback_positive": [i.get("title") for i in pos][:8],
        "feedback_negative": [i.get("title") for i in neg][:8],
        "must_read": must[:7],
    }
    for paper in picks:
        key = paper.get("topic") or "其他"
        summary["by_topic"][key] = summary["by_topic"].get(key, 0) + 1

    top_pick = max(picks, key=lambda p: p.get("score") or 0) if picks else None
    history = load_doc(cfg, "score_history")
    history_days = history.get("days") or {}
    thresholds = [(day, float(history_days[day]["min_pick"])) for day in days
                  if day in history_days and history_days[day].get("min_pick") is not None]
    threshold_changes = []
    for idx, (day, value) in enumerate(thresholds):
        prev = thresholds[idx - 1][1] if idx else None
        if prev is None or abs(value - prev) >= 0.05:
            threshold_changes.append((day, value, prev))
    feedback_by_topic: dict[str, list[int]] = {}
    for item in feedback:
        key = str(item.get("topic") or "其他")
        entry = feedback_by_topic.setdefault(key, [0, 0])
        entry[0 if item.get("action") == "positive" else 1] += 1
    summary.update({
        "top": {"title": top_pick.get("title"), "score": top_pick.get("score"),
                "topic": top_pick.get("topic", "")} if top_pick else None,
        "threshold_changes": [[day, value, prev] for day, value, prev in threshold_changes],
        "feedback_by_topic": feedback_by_topic,
        "keyword_hints": suggest_topic_keywords(cfg),
        "week_over_week": wow,
        "rubric_averages": {s: dict(v["items"]) for s, v in rubric_avg.items()},
    })
    self_check = weekly_self_check(cfg, records, picks, pos, neg, threshold_changes)
    summary["self_check"] = self_check

    narrative: dict = {"trends": [], "highlights": [], "watch": [], "audit": []}
    if llm_ready(cfg):
        prompt = ("你在写 AI infra 方向的 arXiv 周报，并做一次评分机制自检。基于本周数据输出 JSON。"
                  "数据里 week_over_week 是和上周的对比（各主题篇数变化），rubric_averages 是入选论文的分项均分，"
                  "写趋势时请结合这两项（哪些方向在升温 / 降温、本周论文强在哪弱在哪）：\n"
                  '{"trends":["本周值得关注的 2-3 个方向/趋势（每条 <=50 字，要具体）"],'
                  '"highlights":["本周最值得回看的 1-3 篇（标题 + 一句理由）"],'
                  '"watch":["下周值得留意的 1-2 个点"],'
                  '"audit":["评分机制自检 2-3 条：阈值偏严/偏松、主题是否失衡、反馈闭环是否有效，'
                  '各给一句具体建议"]}\n\n'
                  f"数据：\n{json.dumps(summary, ensure_ascii=False)}")
        try:
            content = llm_chat(cfg, [{"role": "user", "content": prompt}], max_tokens=1100)
            match = re.search(r"\{.*\}", content, re.S)
            if match:
                parsed = json.loads(match.group(0))
                for key in ("trends", "highlights", "watch", "audit"):
                    if isinstance(parsed.get(key), list):
                        narrative[key] = [str(x) for x in parsed[key]][:5]
        except Exception as e:  # noqa: BLE001
            log(f"  ! 周报 LLM 总结失败：{e}")
    if not narrative["audit"]:
        narrative["audit"] = list(self_check.get("flags") or [])[:3]

    subject = f"arXiv digest 周报 · {start} ~ {end}"
    lines = [f"# arXiv digest 周报 · {start} ~ {end}", "",
             f"> 本周运行 {len(records)} 天 · 入选 {len(picks)} 篇 · "
             f"反馈 👍{len(pos)} / 👎{len(neg)}", ""]
    if narrative["trends"]:
        lines += ["## 🔭 本周方向", ""] + [f"- {t}" for t in narrative["trends"]] + [""]
    if narrative["highlights"]:
        lines += ["## 📌 值得回看", ""] + [f"- {h}" for h in narrative["highlights"]] + [""]
    if wow["prev_picked"] or wow["picked"]:
        lines += ["## 📈 和上周对比", ""]
        line = f"- 入选 {wow['picked']} 篇（上周 {wow['prev_picked']} 篇，{_signed(wow['picked'] - wow['prev_picked'])}）"
        if wow["avg"] is not None and wow["prev_avg"] is not None:
            line += (f" · 平均 {wow['avg']} 分（上周 {wow['prev_avg']}，"
                     f"{_signed(wow['avg'] - wow['prev_avg'], 2)}）")
        lines.append(line)
        for row in wow["topics"][:8]:
            diff = row["now"] - row["prev"]
            trend = "↑" if diff > 0 else ("↓" if diff < 0 else "·")
            lines.append(f"- {trend} {row['topic']}：{row['now']} 篇（上周 {row['prev']}，{_signed(diff)}）")
        lines.append("")
    if rubric_avg:
        lines += ["## 🧮 本周入选的分项均分", ""]
        for section, info in rubric_avg.items():
            emoji, name = SECTION_INFO[section]
            parts = " · ".join(f"{short} {val:g}" for short, val in info["items"])
            lines.append(f"- {emoji} {name}（{info['n']} 篇）：{parts}")
        lines.append("")
    if top_pick:
        top_title = (f"[{top_pick['title']}]({paper_url(top_pick)})"
                     if top_pick.get("id") else top_pick["title"])
        lines += ["## 🏆 本周最值得读", "",
                  f"- **{top_title}**（{top_pick.get('score')} 分 · "
                  f"{top_pick.get('topic') or ''}）", ""]
    if picks:
        lines += ["## 📄 本周入选论文", ""]
        for paper in sorted(picks, key=lambda x: x.get("score") or 0, reverse=True)[:12]:
            score = paper.get("score")
            topic = paper.get("topic") or ""
            meta = f"（{score} 分" + (f" · {topic}" if topic else "") + "）" if score else (
                f"（{topic}）" if topic else "")
            title = (f"[{paper['title']}]({paper_url(paper)})"
                     if paper.get("id") else paper["title"])
            lines.append(f"- **{title}**{meta}")
        lines.append("")
    if pos or neg:
        lines += ["## 🔁 反馈", ""]
        if pos:
            lines.append("- 👍 " + "; ".join(str(i.get("title") or "") for i in pos[:6]))
        if neg:
            lines.append("- 👎 " + "; ".join(str(i.get("title") or "") for i in neg[:6]))
        lines.append("")
    if feedback_by_topic:
        lines += ["## 📊 反馈分布", ""]
        for topic, (pos_n, neg_n) in sorted(feedback_by_topic.items()):
            lines.append(f"- {topic}: 👍{pos_n} / 👎{neg_n}")
        lines.append("")
    if threshold_changes:
        lines += ["## 🎚 阈值变化", ""]
        for day, value, prev in threshold_changes:
            change = "首次" if prev is None else f"{prev:.1f} → {value:.1f}"
            lines.append(f"- {day}: {change}")
        lines.append("")
    red = weekly_red_flags(cfg, start, end)
    if red:
        lines += ["## 🚩 本周红旗（命中后总分封顶 5 分，请核对判得准不准）", ""]
        for item in red:
            flags = " / ".join(red_flag_labels({"red_flags": item.get("flags")},
                                               str(item.get("section") or "infra")))
            lines.append(f"- {item.get('date')} [{item.get('title')}]({paper_url(item)})"
                         f"：{flags}（{item.get('uncapped_score')} → {item.get('score')}）")
        lines += ["", "> 判错了就在 TG 回复该论文 /good，或在 interests.md 里补充说明，后续打分会参考。", ""]
    hints = summary.get("keyword_hints") or {}
    if hints:
        lines += ["## 🔧 关键词建议（来自点赞反馈，可手动加进 config.toml）", ""]
        for topic, words in hints.items():
            lines.append(f"- {topic}: {' / '.join(words[:6])}")
        lines.append("")
    lines += ["## 🩺 自检与建议", ""]
    lines.append(f"- 入选 {self_check['picks']} 篇 · 平均 {self_check['avg_score']} 分 · "
                 f"最高 {self_check['top_score']} · 无达标 {self_check['fallback_days']} 天 · "
                 f"当前阈值 {self_check['threshold']:.1f}")
    llm_week = weekly_llm_usage(records)
    if llm_week["calls"]:
        cost = (f" · 估算费用 {llm_week['cost']:.2f} {llm_week['currency']}".rstrip()
                if llm_week.get("cost") is not None else "")
        lines.append(f"- LLM：调用 {llm_week['calls']} 次 · 输入 {llm_week['prompt_tokens']:,} tokens"
                     f"（缓存命中 {llm_week['cached_tokens']:,}）· 输出 {llm_week['completion_tokens']:,}"
                     f"{cost}")
    run = self_check.get("run") or {}
    if run.get("runs"):
        slow = run.get("slowest")
        slow_txt = (f"（最慢：{STAGE_LABELS.get(slow[0], slow[0])} 平均 {slow[1]:.0f}s）"
                    if slow else "")
        lines.append(f"- 运行：平均耗时 {run['avg_seconds']:.0f}s · 最长 {run['max_seconds']:.0f}s"
                     f"{slow_txt}")
    if run.get("deep_sources") or run.get("deep_fail_reasons"):
        src = " / ".join(f"{FULLTEXT_SOURCE_LABELS.get(k, k)} {v}"
                         for k, v in run["deep_sources"].items())
        extra = f" · 缓存命中 {run['deep_cached']}" if run.get("deep_cached") else ""
        fails = " / ".join(f"{DEEP_FAIL_LABELS.get(k, k)} {v}"
                           for k, v in run["deep_fail_reasons"].items())
        lines.append(f"- 精读：全文来源 {src or '无'}{extra}"
                     + (f" · 未完成 {fails}" if fails else ""))
    venues = run.get("venues") or {}
    if venues:
        lines.append(f"- 会议论文：摘要打分 {venues['scored']} 篇 · 读全文 {venues['deep_ok']} 篇 · "
                     f"入选 {venues['picked']} 篇 · 队列剩余 {venues['pending']} 篇")
    if self_check.get("flags"):
        lines += [f"- ⚠️ {flag}" for flag in self_check["flags"]]
    if narrative["audit"]:
        lines += [f"- {item}" for item in narrative["audit"]]
    lines.append("")
    if must:
        lines += ["## 🎓 本周必读轮播", ""] + [f"- {m}" for m in must[:7]] + [""]
    if narrative["watch"]:
        lines += ["## 👀 下周留意", ""] + [f"- {w}" for w in narrative["watch"]] + [""]
    md = "\n".join(lines)

    esc = html_lib.escape
    tg = [f"<b>arXiv digest 周报</b> · {start} ~ {end}",
          f"本周 <b>{len(picks)}</b> 篇入选 · 运行 {len(records)} 天 · 👍{len(pos)} / 👎{len(neg)}"]
    if wow["prev_picked"]:
        rising = [r for r in wow["topics"] if r["now"] > r["prev"]][:2]
        compare = f"较上周 {_signed(wow['picked'] - wow['prev_picked'])} 篇"
        if rising:
            compare += " · 升温：" + "、".join(esc(r["topic"]) for r in rising)
        tg.append(compare)
    if narrative["trends"]:
        tg += ["", "🔭 <b>本周方向</b>"] + [f"• {esc(t)}" for t in narrative["trends"][:3]]
    if picks:
        tg += ["", "🏆 <b>本周最高分</b>"]
        for paper in sorted(picks, key=lambda x: x.get("score") or 0, reverse=True)[:5]:
            title = esc(_tg_cap(str(paper.get("title") or ""), 64))
            link = (f'<a href="{esc(paper_url(paper), quote=True)}">{title}</a>'
                    if paper.get("id") else title)
            tg.append(f"<code>{paper.get('score')}</code> {link}")
    folded: list[str] = []
    if narrative["highlights"]:
        folded += ["<b>值得回看</b>"] + [f"• {esc(h)}" for h in narrative["highlights"][:3]]
    check: list[str] = []
    if threshold_changes:
        last_day, last_value, last_prev = threshold_changes[-1]
        if last_prev is not None:
            check.append(f"🎚 阈值 {last_prev:.1f} → {last_value:.1f}")
    check += [f"⚠️ {esc(flag)}" for flag in (self_check.get("flags") or [])[:2]]
    if red:
        check.append(f"🚩 红旗 {len(red)} 篇（详见邮件，请核对）")
    if check:
        folded += ([""] if folded else []) + ["<b>自检</b>"] + check
    if folded:
        tg.append("<blockquote expandable>" + "\n".join(folded) + "</blockquote>")
    tg += ["", "<i>完整周报见邮件</i>"]
    try:
        hist = load_doc(cfg, "self_check")
        weeks = list(hist.get("weeks") or [])
        weeks.append({"week_end": end, **self_check, "audit": narrative["audit"]})
        hist["weeks"] = weeks[-26:]
        save_doc(cfg, "self_check", hist)
    except Exception as e:  # noqa: BLE001
        log(f"  ! 自检记录保存失败：{e}")
    return subject, md, [join_with_limit(tg)], render_weekly_html(subject, md, summary)
