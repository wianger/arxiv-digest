"""渲染共用：作者、分区、日期标签"""
from __future__ import annotations

from datetime import date

from ..prompts import _paper_section, source_label


def authors_str(p: dict, limit: int = 3) -> str:
    names = p.get("authors") or []
    if not names:
        return "未知"
    if len(names) <= limit:
        return ", ".join(names)
    return ", ".join(names[:limit]) + " 等"


SECTION_INFO = {"infra": ("🧱", "AI Infra"), "ai": ("🧠", "AI 前沿")}
MUST_READ_KINDS = {"paper": "论文", "blog": "博客", "news": "新闻源", "tool": "工具"}  # 领域必读条目的类型


def _section_groups(papers: list[dict]) -> list[tuple[str, list[dict]]]:
    groups: dict[str, list[dict]] = {}
    for paper in papers:
        groups.setdefault(_paper_section(paper), []).append(paper)
    return [(sec, groups[sec]) for sec in SECTION_INFO if groups.get(sec)]


def _section_emoji(paper: dict) -> str:
    return SECTION_INFO[_paper_section(paper)][0]


def _section_name(paper: dict) -> str:
    return SECTION_INFO[_paper_section(paper)][1]



__all__ = ["SECTION_INFO", "authors_str", "source_label"]

_WEEKDAYS = "一二三四五六日"


def _date_label(local_today: str) -> str:
    try:
        d = date.fromisoformat(local_today)
    except ValueError:
        return local_today
    return f"{local_today} · 周{_WEEKDAYS[d.weekday()]}"
