"""备选池：达标但还没推上的论文。

不按天数过期：每天都和新论文重新比较（见 compare.py），直到推出去；连续 RETIRE_DAYS 天排在后半区的退出比较，
记进 retired。两部分都写进 papers/backlog.md（备选清单），周报里再列出最好的几篇，好论文不会无声消失。
日报的备选池在 state/held.json，专题的在 state/focus.json 里各专题的 held / retired。
"""
from __future__ import annotations

from .fulltext import cacheable_figures
from .store import _atomic_write_text, load_doc
from .venues import norm_title

RETIRE_DAYS = 10
RETIRED_MAX = 300  # 退出比较的最多记多少篇（留最近的）


def merge_held(held: dict, retired: dict, overflow: list[dict], today: str, gone) -> tuple[dict, dict]:
    """把今天没推上的并进备选池。gone(id) 为真的（已经推送）去掉。返回新的 (held, retired)。"""
    held = dict(held)
    for paper in overflow:
        slim = {k: v for k, v in paper.items() if k not in ("abstract", "figure")}  # 之后用不到摘要，省体积
        held[paper["id"]] = {**slim, "figures": cacheable_figures(paper.get("figures") or [], 3),
                             "held_on": paper.get("held_on") or today}
    held = {pid: p for pid, p in held.items() if not gone(pid)}
    out = {pid: p for pid, p in held.items() if int(p.get("low_days") or 0) >= RETIRE_DAYS}
    retired = {pid: r for pid, r in retired.items() if not gone(pid)}
    for pid, p in out.items():
        retired[pid] = {**_row(p), "retired_on": today}
    keep = sorted(retired.items(), key=lambda kv: kv[1]["retired_on"], reverse=True)[:RETIRED_MAX]
    return {pid: p for pid, p in held.items() if pid not in out}, dict(keep)


def unique_titles(papers: list[dict]) -> list[dict]:
    """同一篇论文的会议版和 arXiv 版只留排在前面的。"""
    return list({norm_title(p["title"]): p for p in reversed(papers)}.values())[::-1]


def _row(paper: dict) -> dict:
    return {"id": paper["id"], "title": paper["title"], "url": paper.get("url") or f"https://arxiv.org/abs/{paper['id']}",
            "score": paper.get("score"), "venue": paper.get("venue") or "", "held_on": paper.get("held_on") or "",
            "topic": paper.get("pick_topic") or "", "verdict": (paper.get("deep") or {}).get("verdict") or ""}


def backlog_groups() -> list[tuple[str, list[dict], list[dict]]]:
    """[(板块名, 还在比较的（按最近一次名次）, 已退出的)]，日报两个板块在前，专题在后。"""
    def rows(papers) -> list[dict]:
        ordered = sorted(papers, key=lambda p: (p.get("standing", 1), -float(p.get("score") or 0), p["id"]))
        return [_row(p) for p in ordered]
    doc = load_doc("held")
    groups = []
    for name, section in (("AI Infra", "infra"), ("AI 前沿", "ai")):
        def mine(p: dict, section: str = section) -> bool:
            return ("ai" if p.get("section") == "ai" else "infra") == section
        groups.append((name, rows(p for p in doc["papers"].values() if mine(p)),
                       [r for r in doc["retired"].values() if mine(r)]))
    for name, st in load_doc("focus")["topics"].items():
        groups.append((f"专题 · {name}", rows((st.get("held") or {}).values()), list((st.get("retired") or {}).values())))
    return [g for g in groups if g[1] or g[2]]


def best_backlog(limit: int = 10) -> list[dict]:
    """周报用：各板块轮流取名次最好的，去掉重复。"""
    lists = [active for _, active, _ in backlog_groups()]
    mixed = [group[i] for i in range(max(map(len, lists), default=0)) for group in lists if i < len(group)]
    return unique_titles(mixed)[:limit]


def write_backlog_page(path) -> int:
    def table(rows: list[dict]) -> list[str]:
        def cell(text) -> str:
            return str(text or "").replace("|", "\\|").replace("\n", " ")
        return ["| 分数 | 论文 | 一句话 | 达标日期 |", "|---|---|---|---|"] + [
            f"| {r['score']} | [{cell(r['title'])}]({r['url']}){' · ' + cell(r['venue']) if r['venue'] else ''} | "
            f"{cell(r['verdict'])} | {r['held_on']} |" for r in rows]
    groups = backlog_groups()
    total = sum(len(active) for _, active, _ in groups)
    lines = ["# 备选清单", "",
             f"> 全文分达标、但还没推上的论文，共 **{total}** 篇，每天和新论文一起重新比较；各板块按最近一次比较的名次排列。", ""]
    for name, active, retired in groups:
        if active:
            lines += [f"## {name}（{len(active)} 篇）", "", *table(active), ""]
        if retired:
            lines += [f"<details><summary>{name}：连续 {RETIRE_DAYS} 天排在后半区、已退出比较的 {len(retired)} 篇</summary>", "",
                      *table(retired), "", "</details>", ""]
    _atomic_write_text(path, "\n".join(lines).rstrip() + "\n")
    return total
