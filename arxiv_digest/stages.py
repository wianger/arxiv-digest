"""日报的打分、精读、会议论文、选片、配图各阶段，由 pipeline 依次调用"""
from __future__ import annotations

from datetime import date, timedelta

from .archive import recently_pushed
from .context import RunContext, Selection, Thresholds
from .core import log
from .delivery import notify
from .fulltext import (
    DEEP_FAIL_LABELS,
    cacheable_figures,
    choose_figures,
    deep_read_candidates,
    fetch_image,
    pdf_parser_available,
    select_deep_read_pool,
    selection_pool,
    shrink_image,
)
from .interests import pick_must_read
from .llm import budget_left
from .prompts import _paper_section
from .rubric import red_flag_labels
from .scoring import rank_candidates, score_with_llm
from .store import (
    load_doc,
    save_doc,
)
from .venues import mark_picked, norm_title, process_venues, slim_state

# ── 摘要打分 ───────────────────────────────────────────────────────────

def score_papers(ctx: RunContext, fresh: list[dict]) -> list[dict]:
    """摘要粗筛打分。返回拿到分数的论文；没拿到的（LLM 失败 / 时间预算用完）不标记已读，下次重评。"""
    scores: dict[str, dict] = {}
    for section in ("infra", "ai"):
        group = [p for p in fresh if _paper_section(p) == section]
        if group:
            scores.update(score_with_llm(group, ctx.cfg, section))
    ctx.timer.mark("score")
    scored = []
    for paper in fresh:
        pick = scores.get(paper["id"])
        if pick is None:
            paper["unscored"] = True
            continue
        paper["score"] = pick["score"]
        paper["score_source"] = "abstract"
        paper["pick_why"] = pick["why"]
        paper["pick_topic"] = pick.get("topic") or (paper.get("topics") or [""])[0]
        paper["pick_tags"] = pick.get("tags") or []
        scored.append(paper)
    return scored


def thresholds(ctx: RunContext) -> Thresholds:
    min_pick = float(ctx.settings.get("min_pick_score", 8.0))
    ai_min_pick = float((ctx.cfg.get("ai") or {}).get("min_pick_score", min_pick))
    ctx.stats["min_pick"] = min_pick
    ctx.stats["ai_min_pick"] = ai_min_pick
    return Thresholds(min_pick, ai_min_pick)


# ── 全文深读 ─────────────────────────────────────────────────────────

DEEP_POOL = {"infra": (12, 6), "ai": (8, 3)}  # 读全文：摘要分前几名，再加阈值附近最多几篇
BOUNDARY_BAND = 0.4


def deep_read_sections(ctx: RunContext, scored: list[dict], th: Thresholds) -> None:
    """AI Infra / AI 前沿各自独立选池、独立阈值、独立深读。"""
    cfg, args, stats = ctx.cfg, ctx.args, ctx.stats
    if not pdf_parser_available():
        log("[深读] 未安装 PDF 解析库：官方 HTML 取不到时无法用 PDF 回退"
            "（pip install pypdfium2）")
    deep_total = deep_ok = 0
    for section, threshold in (("infra", th.min_pick), ("ai", th.ai_min_pick)):
        group = [p for p in scored if _paper_section(p) == section]
        if not group:
            continue
        n, extra = DEEP_POOL[section]
        shortlist = select_deep_read_pool(group, n, threshold, BOUNDARY_BAND, extra)
        deep_total += len(shortlist)
        if shortlist:
            label = "AI 前沿" if section == "ai" else "AI Infra"
            log(f"[深读·{label}] 读全文 {len(shortlist)} 篇"
                f"（摘要前 {n} 名 + 阈值 {threshold}±{BOUNDARY_BAND} 边界复评）…")
            ok = deep_read_candidates(cfg, shortlist, section, today=ctx.local_today,
                                      save_cache=not args.dry_run, stats=stats,
                                      threshold=threshold)
            deep_ok += ok
            log(f"[深读·{label}] 完成 {ok}/{len(shortlist)} 篇，分数已换成全文分")
    stats["deep_read_total"] = deep_total
    stats["deep_read_ok"] = deep_ok
    if stats.get("deep_fail_reasons"):
        reasons = " · ".join(f"{DEEP_FAIL_LABELS.get(k, k)} {v}"
                             for k, v in stats["deep_fail_reasons"].items())
        log(f"[深读] 未完成：{reasons}")
    if stats.get("deep_cached"):
        log(f"[深读] 命中缓存 {stats['deep_cached']} 篇")
    if stats.get("deep_revoted"):
        log(f"[深读] 阈值附近 {stats['deep_revoted']} 篇多次打分取中位数")
    for item in stats.get("red_flags") or []:
        labels = " / ".join(red_flag_labels({"red_flags": item["flags"]}, item["section"]))
        log(f"[红旗] {item['id']} {item['title'][:60]}：{labels}"
            f"（{item.get('uncapped_score')} → 封顶 {item['score']}）")
    ctx.timer.mark("deep")


# ── 会议论文 ─────────────────────────────────────────────────────────

def venue_section(ctx: RunContext, th: Thresholds, candidates: dict[str, dict], factor: int = 1) -> list[dict]:
    """会议论文集里 arXiv 流程没评过、全文分达标的论文（交给 select_picks 和 arXiv 论文一起排名），每天只处理一次。"""
    cfg, args = ctx.cfg, ctx.args
    conf = cfg.get("venues") or {}
    if not conf.get("enabled") or not conf.get("sources"):
        return []
    min_budget = 240
    if budget_left() < min_budget:
        log(f"[会议] 运行时间预算剩余不足 {min_budget}s，先跳过会议论文")
        ctx.incomplete = True
        return []
    state = load_doc(cfg, "venues")
    if state.get("last_run") == ctx.local_today and not args.dry_run:
        log("[会议] 今天已经处理过会议论文，跳过")
        return []
    try:
        picks, vstats = process_venues(
            cfg, state, ctx.local_today, {"infra": th.min_pick, "ai": th.ai_min_pick},
            save_cache=not args.dry_run,
            is_pushed=lambda pid: recently_pushed(cfg, pid, ctx.local_today),
            is_known=lambda pid: pid in ctx.seen or pid in candidates, factor=factor)
    except Exception as e:  # noqa: BLE001  会议论文是附加内容，失败不影响 arXiv 日报
        log(f"[会议] 处理失败（{e}），先跳过")
        ctx.incomplete = True
        return []
    if vstats.pop("incomplete", False):
        ctx.incomplete = True
    else:
        state["last_run"] = ctx.local_today
    ctx.venue_state = state
    warnings = vstats.pop("warnings", [])
    if warnings and not args.dry_run:
        notify(cfg, "会议论文来源可能失效：\n\n" + "\n".join(f"- {w}" for w in warnings))
    ctx.stats["venues"] = vstats
    log(f"[会议] 新增待处理 {vstats['new']} 篇 · 摘要打分 {vstats['scored']} 篇 · "
        f"已在 arXiv {vstats['on_arxiv']} 篇 · 读全文 {vstats['deep_ok']} 篇 · "
        f"达标 {vstats['qualified']} 篇 · 队列剩余 {vstats['pending']} 篇")
    log("[会议] 用时：" + " · ".join(f"{k} {v:.0f}s" for k, v in vstats["seconds"].items()))
    for paper in picks:
        paper["pick_topic"] = paper.get("pick_topic") or ""
    if ctx.timer:
        ctx.timer.mark("venues")
    return picks


def save_venue_state(ctx: RunContext, pushed: list[dict]) -> None:
    """pushed：这次真正推送出去的论文，其中的会议论文移出会议队列。"""
    if ctx.venue_state is not None:
        mark_picked(ctx.venue_state, pushed, ctx.local_today)
        save_doc(ctx.cfg, "venues", slim_state(ctx.venue_state))


# ── 排序 + 选片 ────────────────────────────────────────────────────────

HOLD_DAYS = 4  # 达标但超出每日篇数的论文，最多顺延几天


def load_held(ctx: RunContext) -> list[dict]:
    """前几天达标、但超出每日篇数没推的论文。当天刚留下的不算（同日重跑不会多推）。"""
    if ctx.args.dry_run:
        return []
    cutoff = (date.fromisoformat(ctx.local_today) - timedelta(days=HOLD_DAYS)).isoformat()
    held = load_doc(ctx.cfg, "held").get("papers") or {}
    return [p for p in held.values() if cutoff <= p["held_on"] < ctx.local_today]


def save_held(ctx: RunContext, overflow: list[dict]) -> None:
    """记下今天超出篇数的论文；已推送和过期的清掉。要在 record_pushed 之后调用。"""
    cutoff = (date.fromisoformat(ctx.local_today) - timedelta(days=HOLD_DAYS)).isoformat()
    doc = load_doc(ctx.cfg, "held")
    papers = dict(doc.get("papers") or {})
    for paper in overflow:
        if paper.get("source") == "venue":
            continue  # 会议论文留在会议队列里（见 venues.mark_picked），不进顺延
        papers.setdefault(paper["id"], {**paper, "figures": cacheable_figures(paper.get("figures") or []),
                                        "held_on": ctx.local_today})
    kept = {pid: p for pid, p in papers.items()
            if p["held_on"] > cutoff and not recently_pushed(ctx.cfg, pid, ctx.local_today)}
    if kept != (doc.get("papers") or {}):
        save_doc(ctx.cfg, "held", {**doc, "papers": kept})


def select_picks(ctx: RunContext, scored: list[dict], th: Thresholds) -> Selection:
    """AI Infra / AI 前沿各自按全文分取达标的前几篇，超出的顺延（见 save_held）。"""
    cfg, settings = ctx.cfg, ctx.settings
    topics = cfg.get("topics") or []
    topic_names = {t.get("name") or f"topic{i + 1}" for i, t in enumerate(topics)}
    for paper in scored:
        if paper.get("pick_topic") not in topic_names:
            paper["pick_topic"] = (paper.get("topics") or [""])[0]
    ids = {p["id"] for p in scored}
    held = [p for p in load_held(ctx) if p["id"] not in ids]
    days = {} if ctx.args.dry_run else load_doc(cfg, "digests").get("days") or {}
    today = days.get(ctx.local_today) or {}
    # 会议论文推过以后又挂到 arXiv：编号不同，按标题认出来
    pushed_titles = {norm_title(t["title"]) for day in days.values() for t in day.get("titles") or []}
    overflow: list[dict] = []

    def pick_section(section: str, threshold: float, max_n: int) -> list[dict]:
        ranked = rank_candidates([p for p in scored + held if _paper_section(p) == section])
        chosen = [p for p in selection_pool(ranked)
                  if p["score"] >= threshold and not recently_pushed(cfg, p["id"], ctx.local_today)
                  and norm_title(p["title"]) not in pushed_titles]
        if max_n <= 0:
            return chosen
        # 同一天推过的（先推了空日日报，后来 arXiv 又更新）也算在当天篇数里
        pushed = sum(1 for t in today.get("titles") or [] if (t.get("section") or "infra") == section)
        room = max(0, max_n - pushed)
        overflow.extend(chosen[room:])
        return chosen[:room]

    infra_picks = pick_section("infra", th.min_pick, int(settings.get("max_daily_picks", 3)))
    ai_picks = (pick_section("ai", th.ai_min_pick, int((cfg.get("ai") or {}).get("max_daily_picks", 3))))
    sel = Selection(picks=infra_picks + ai_picks, overflow=overflow)
    if sel.picks or overflow:
        log(f"[选片] AI Infra {len(infra_picks)} 篇（阈值 {th.min_pick}） · "
            f"AI 前沿 {len(ai_picks)} 篇（阈值 {th.ai_min_pick}） · 顺延 {len(overflow)} 篇")
    return sel


def choose_must_read(ctx: RunContext) -> list[dict]:
    must_read = [] if ctx.recheck_run else pick_must_read(ctx.cfg, ctx.meta)
    if must_read:
        log(f"[必读] 今日领域必读：{must_read[0].get('title', '')[:70]}")
    return must_read


# ── 配图 ─────────────────────────────────────────────────────────────

def attach_figures(picks: list[dict]) -> None:
    """给入选论文挑一张架构/概览图（邮件内嵌）。"""
    attached = 0
    for paper in picks:
        if attached >= 2:
            break
        for fig in choose_figures(paper, 3):
            if not str(fig.get("url") or ""):
                continue  # 内联 SVG（无独立 URL），邮件不内嵌
            if str(fig.get("url") or "").lower().split("?")[0].endswith(".svg"):
                continue  # 邮件内嵌需要位图，SVG 跳过（论文库里会单独存）
            image = fetch_image(fig["url"])
            if not image:
                continue
            data, ctype = image
            data, ctype = shrink_image(data, ctype)
            paper["figure"] = {**fig, "data": data, "ctype": ctype,
                               "cid": f"fig-{paper['id']}@arxiv-digest"}
            attached += 1
            break
    if attached:
        total_kb = sum(len(p["figure"]["data"]) for p in picks
                       if p.get("figure")) // 1024
        log(f"[配图] 为 {attached} 篇论文选了架构/概览图（共 {total_kb}KB）")
