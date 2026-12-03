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


SECTION_INFO = {"infra": ("🧱", "AI Infra"), "ai": ("🧠", "AI 前沿"),
                "venue": ("📚", "会议新论文")}


def display_group(paper: dict) -> str:
    """日报里的分节：会议论文单独一节；打分细则仍按 _paper_section（infra / ai）。"""
    return "venue" if paper.get("source") == "venue" else _paper_section(paper)


def _section_groups(papers: list[dict]) -> list[tuple[str, list[dict]]]:
    order = ["infra", "ai", "venue"]
    groups: dict[str, list[dict]] = {}
    for paper in papers:
        groups.setdefault(display_group(paper), []).append(paper)
    return [(sec, groups[sec]) for sec in order if groups.get(sec)]


def _section_emoji(paper: dict) -> str:
    return SECTION_INFO[display_group(paper)][0]


def _section_name(paper: dict) -> str:
    return SECTION_INFO[display_group(paper)][1]



__all__ = ["SECTION_INFO", "authors_str", "display_group", "source_label"]

_WEEKDAYS = "一二三四五六日"


def _date_label(local_today: str) -> str:
    try:
        d = date.fromisoformat(local_today)
    except ValueError:
        return local_today
    return f"{local_today} · 周{_WEEKDAYS[d.weekday()]}"
