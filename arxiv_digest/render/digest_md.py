"""Markdown 存档日报，以及 Markdown → 纯文本 / 安全 HTML 的转换"""
from __future__ import annotations

import html as html_lib
import re

from ..prompts import _paper_section
from ..rubric import red_flag_labels, rubric_inline
from .common import (
    SECTION_INFO,
    _section_emoji,
    _section_groups,
    _section_name,
    authors_str,
)


def render_digest(primary: dict | None, rest: list[dict], stats: dict, cfg: dict,
                  local_today: str, low_score: bool = False,
                  min_pick: float = 7.0,
                  must_read: list[dict] | None = None) -> tuple[str, str]:
    must_read = must_read or []
    papers = ([primary] if primary else []) + rest
    picked = len(papers)
    groups = _section_groups(papers)
    both_sections = len(groups) > 1
    subject = f"arXiv digest · {local_today}"
    if picked:
        section_tag = ""
        if both_sections:
            section_tag = "（" + " · ".join(
                f"{SECTION_INFO[sec][0]} {len(items)}" for sec, items in groups) + "）"
        subject += f" · {picked} 篇{section_tag} · {primary['title'][:48]}"
    lines = [f"# arXiv digest · {local_today}", ""]
    if low_score:
        low_sections = stats.get("low_sections") or []
        if low_sections and len(groups) >= 1:
            names = " / ".join(SECTION_INFO[s][1] for s in low_sections)
            lines.append(f"> {names} 今日无达标论文（展示该方向最高分供参考）；"
                         f"其余方向见下方。")
        else:
            top = primary["score"] if primary else "-"
            lines.append(f"> 今天没有论文达到 {min_pick} 分（今日最高 {top} 分）；"
                         f"以下为最高分的一篇，仅供参考。")
        lines.append("")
    elif stats.get("empty_day"):
        lines.append("> 今天 arXiv 还没有新论文，以下是会议论文。" if papers else
                     "> 今天 arXiv 还没有新论文（公告可能延迟），先看今日领域必读。")
        lines.append("")
    elif picked:
        if both_sections:
            counts = " · ".join(f"{SECTION_INFO[sec][0]} {SECTION_INFO[sec][1]} {len(items)} 篇"
                                for sec, items in groups)
            lines.append(f"> 今日扫描 {stats.get('fresh', 0)} 篇新论文：{counts}"
                         f"（阈值 {min_pick} / {stats.get('ai_min_pick', min_pick)} 分）。")
        else:
            lines.append(f"> 今日扫描 {stats.get('fresh', 0)} 篇新论文，{picked} 篇达到 {min_pick} 分。"
                         + ("每篇都读完了全文。" if any(p.get("source") == "venue" for p in papers)
                            else "每篇都做了 arXiv HTML 全文深读。"))
        lines.append("")

    def full_block(p: dict, heading: str | None = None) -> list[str]:
        deep = p.get("deep") or {}
        block: list[str] = [heading, ""] if heading else []
        if deep.get("summary"):
            block.append(f"> {deep['summary']}")
            block.append("")
        if p.get("pick_why"):
            block.append(f"- **一句话**：{p['pick_why']}")
        inline = rubric_inline(deep, _paper_section(p))
        if inline:
            block.append(f"- **分项**：{inline}（加权 {deep.get('score')}）")
        for flag in red_flag_labels(deep, _paper_section(p)):
            block.append(f"- **🚩 红旗**：{flag}（总分封顶 5 分）")
        if deep.get("highlights"):
            block.append("- **机制要点**：")
            for item in deep["highlights"][:5]:
                block.append(f"  · {item}")
        if deep.get("evidence"):
            block.append(f"- **实验/数据**：{deep['evidence']}")
        if deep.get("limitations"):
            block.append(f"- **局限**：{deep['limitations']}")
        if deep.get("takeaway"):
            block.append(f"- **启发**：{deep['takeaway']}")
        if p.get("venue"):
            block.append(f"- **发表**：{p['venue']}")
        if p.get("signal_notes"):
            block.append(f"- **信号**：{' · '.join(p['signal_notes'])}")
        if p.get("figure"):
            block.append(f"- **配图**：{p['figure'].get('url') or ''}")
        block.append(f"- **主题**：{p.get('pick_topic') or (p.get('topics') or [''])[0]}")
        cats = " / ".join(p.get("categories", [])[:4]) or p.get("primary_category", "")
        if cats:
            block.append(f"- **分类**：{cats}")
        block.append(f"- **作者**：{authors_str(p)}")
        block.append(f"- **链接**：{p['url']}")
        block.append(f"- **PDF**：{p['pdf']}")
        comment_low = (p.get("comment") or "").lower()
        if p.get("github"):
            block.append(f"- **代码**：{p['github']}")
        elif any(k in comment_low for k in ("github", "project page", "code")):
            block.append("- **代码/项目页**：见备注")
        up = int(p.get("hf_upvotes") or 0)
        if up:
            block.append(f"- **社区热度**：Hugging Face Daily {up} 赞")
        if p.get("pick_tags"):
            block.append(f"- **标签**：{' / '.join(p['pick_tags'])}")
        if p.get("comment"):
            block.append(f"- **备注**：{p['comment'][:160]}")
        if not deep:
            block.append("- **说明**：该篇未取到 HTML 全文，介绍基于摘要")
        block.append("")
        return block

    if primary:
        head = "## ⭐ 今日首选"
        if both_sections:
            head += f" · {_section_emoji(primary)} {_section_name(primary)}"
        lines += full_block(primary, head)
    if rest:
        if both_sections:
            idx = 0
            for sec, items in _section_groups(rest):
                emoji, name = SECTION_INFO[sec]
                lines += [f"## {emoji} {name}精选（{len(items)} 篇）", ""]
                for paper in items:
                    idx += 1
                    lines += full_block(
                        paper, f"### {idx}. {paper['title']}（{paper['score']} 分 · {name}）")
        else:
            lines += [f"## 📄 值得读（{len(rest)} 篇）", ""]
            for idx, paper in enumerate(rest, 1):
                lines += full_block(paper, f"### {idx}. {paper['title']}（{paper['score']} 分）")
    if must_read:
        lines += ["## 🎓 领域必读", ""]
        kind_map = {"paper": "论文", "blog": "博客", "news": "新闻源", "tool": "工具"}
        for item in must_read:
            kind = kind_map.get(str(item.get("kind") or "paper"), "推荐")
            reading = item.get("reading") or ""
            meta = f"{kind}" + (f" · {reading}" if reading else "")
            lines.append(f"- **《{item['title']}》**（{meta}）：{item.get('why') or ''}")
            lines.append(f"  {item['url']}")
        lines.append("")
    lines.append("---")
    lines.append(f"> 抓取 {stats.get('fetched', 0)} 篇 · 去重 {stats.get('unique', 0)} 篇 · "
                 f"新论文 {stats.get('fresh', 0)} 篇 · 达标 {picked} 篇"
                 f"（阈值 {min_pick} 分" +
                 (f" / AI 前沿 {stats.get('ai_min_pick', min_pick)} 分" if both_sections else "") +
                 "）")
    lines.append(f"> 打分：{stats.get('scorer', '?')} · 全文深读 {stats.get('deep_read_ok', 0)} 篇 · "
                 f"已读记录 {stats.get('seen_total', 0)} 篇")
    return subject, "\n".join(lines)


def md_to_plain(md: str) -> str:
    out = []
    for line in md.splitlines():
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1  \2", line)
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        s = re.sub(r"^#{1,4}\s*", "", s)
        out.append(s)
    return "\n".join(out)


# 周报/归档 markdown 里只为这些站点生成可点击链接：标题、LLM 生成的趋势文字都可能
# 夹带 [text](url)，不加限制就能在邮件里塞进钓鱼链接
LINK_ALLOWED_HOSTS = ("arxiv.org", "github.com", "huggingface.co", "semanticscholar.org",
                      "openreview.net", "doi.org", "dl.acm.org", "usenix.org",
                      "proceedings.mlsys.org", "proceedings.neurips.cc", "proceedings.mlr.press")


def _safe_link_url(url: str) -> bool:
    m = re.match(r"^https?://([^/:?#]+)", url.strip(), re.I)
    if not m:
        return False
    host = m.group(1).lower()
    return any(host == h or host.endswith("." + h) for h in LINK_ALLOWED_HOSTS)


def _inline_html(s: str) -> str:
    s = html_lib.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)

    def link(m: re.Match) -> str:
        text, url = m.group(1), m.group(2)
        if _safe_link_url(html_lib.unescape(url)):
            return f'<a href="{url}">{text}</a>'
        return text

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, s)
    return s


def md_to_html(md: str) -> str:
    body = []
    for line in md.splitlines():
        s = line.rstrip()
        if not s:
            body.append("<br>")
        elif s.startswith("### "):
            body.append(f"<h4>{_inline_html(s[4:])}</h4>")
        elif s.startswith("## "):
            body.append(f"<h3>{_inline_html(s[3:])}</h3>")
        elif s.startswith("# "):
            body.append(f"<h2>{_inline_html(s[2:])}</h2>")
        elif s.startswith("- "):
            body.append(f"<p style='margin:2px 0'>• {_inline_html(s[2:])}</p>")
        elif s.startswith("> "):
            body.append(f"<p style='color:#666;margin:2px 0'>{_inline_html(s[2:])}</p>")
        elif s == "---":
            body.append("<hr>")
        else:
            body.append(f"<p style='margin:4px 0'>{_inline_html(s)}</p>")
    inner = "\n".join(body)
    return ("<div style='font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;"
            "font-size:14px;line-height:1.65;max-width:780px;color:#1a1a1a'>" + inner + "</div>")


# 邮件配色：中性灰阶 + 单一强调色；暗色模式由 @media (prefers-color-scheme: dark) 覆盖
