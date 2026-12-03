"""日报的打分、精读、会议论文、选片、配图各阶段，由 pipeline 依次调用"""
from __future__ import annotations

import json
from pathlib import Path

from .archive import (
    recently_pushed,
)
from .context import RunContext, Selection, Thresholds
from .core import log
from .feedback import compute_feedback_weights, feedback_weight_for
from .fulltext import (
    DEEP_FAIL_LABELS,
    choose_figures,
    deep_read_candidates,
    fetch_image,
    pdf_parser_available,
    select_deep_read_pool,
    selection_pool,
    shrink_image,
)
from .interests import pick_must_read
from .llm import budget_left, llm_ready
from .prompts import _paper_section
from .rubric import red_flag_labels
from .scoring import rank_candidates, score_heuristic, score_with_llm
from .signals import fetch_s2_signals, signal_boost
from .store import (
    load_doc,
    save_doc,
)
from .venues import process_venues, slim_state

# ── 摘要打分 ───────────────────────────────────────────────────────────

def score_papers(ctx: RunContext, fresh: list[dict], fresh_infra: list[dict],
                 fresh_ai: list[dict]) -> bool:
    """摘要粗筛打分（LLM 不可用或失败的论文用关键词兜底分）。返回 LLM 是否可用。"""
    cfg, stats = ctx.cfg, ctx.stats
    use_llm = llm_ready(cfg)
    stats["scorer"] = f"LLM({(cfg.get('llm') or {}).get('model', '?')})" if use_llm else "关键词启发式（未配置 LLM key）"
    log(f"[打分] 方式：{stats['scorer']}")
    scores: dict[str, dict] = {}
    if use_llm:
        if fresh_infra:
            scores.update(score_with_llm(fresh_infra, cfg, "infra"))
        if fresh_ai:
            scores.update(score_with_llm(fresh_ai, cfg, "ai"))
    heuristic = score_heuristic(fresh, cfg)
    ctx.timer.mark("score")
    for paper in fresh:
        pick = scores.get(paper["id"])
        if pick is None:
            pick = heuristic[paper["id"]]
            pick["why"] = f"（兜底分）{pick['why']}"
            # LLM 可用但这篇没拿到 LLM 分（批次失败/熔断/预算）：不写 seen，下次运行重评
            paper["score_fallback"] = use_llm
        paper["score"] = pick["score"]
        paper["score_source"] = "abstract"
        paper["pick_why"] = pick["why"]
        paper["pick_topic"] = pick.get("topic") or (paper.get("topics") or [""])[0]
        paper["pick_tags"] = pick.get("tags") or []
    return use_llm


def thresholds(ctx: RunContext) -> Thresholds:
    min_pick = ctx.min_pick()
    ai_conf = ctx.cfg.get("ai") or {}
    ai_enabled = bool(ai_conf.get("enabled", True))
    ai_min_pick = float(ai_conf.get("min_pick_score", min_pick))
    ctx.stats["min_pick"] = min_pick
    ctx.stats["ai_min_pick"] = ai_min_pick
    return Thresholds(min_pick, ai_conf, ai_enabled, ai_min_pick)


# ── 全文深读 ─────────────────────────────────────────────────────────

def deep_read_sections(ctx: RunContext, use_llm: bool, fresh_infra: list[dict],
                       fresh_ai: list[dict], th: Thresholds) -> None:
    """AI Infra / AI 前沿各自独立选池、独立阈值、独立深读。"""
    cfg, args, stats = ctx.cfg, ctx.args, ctx.stats
    deep_cfg = cfg.get("deep_read") or {}
    deep_enabled = bool(use_llm and deep_cfg.get("enabled", True) and not args.no_deep_read)
    if not deep_enabled:
        log("[深读] 未启用（无 LLM key / deep_read.enabled=false / --no-deep-read）："
            "必须读完全文才能入选，今天不会有论文入选，只推送「领域必读」")
    if deep_enabled:
        if not pdf_parser_available():
            log("[深读] 未安装 PDF 解析库：官方 HTML 和 ar5iv 都取不到时无法用 PDF 回退"
                "（pip install pypdfium2）")
        shortlist_n = max(1, int(deep_cfg.get("top_n", 12)))
        band = float(deep_cfg.get("boundary_band", 0.4))
        extra = max(0, int(deep_cfg.get("boundary_extra", 4)))
        deep_total = deep_ok = 0
        for section, group, threshold in (("infra", fresh_infra, th.min_pick),
                                          ("ai", fresh_ai, th.ai_min_pick)):
            if not group:
                continue
            if section == "ai":
                n = max(1, int(th.ai_conf.get("deep_read_top_n", 8)))
                b = float(th.ai_conf.get("boundary_band", band))
                e = max(0, int(th.ai_conf.get("boundary_extra", 3)))
            else:
                n, b, e = shortlist_n, band, extra
            shortlist = select_deep_read_pool(group, n, threshold, b, e)
            deep_total += len(shortlist)
            if shortlist:
                label = "AI 前沿" if section == "ai" else "AI Infra"
                log(f"[深读·{label}] 读全文 {len(shortlist)} 篇"
                    f"（摘要前 {n} 名 + 阈值 {threshold}±{b} 边界复评）…")
                ok = deep_read_candidates(cfg, shortlist, section, today=ctx.local_today,
                                          save_cache=not args.dry_run, stats=stats,
                                          threshold=threshold)
                deep_ok += ok
                log(f"[深读·{label}] 完成 {ok}/{len(shortlist)} 篇，分数已按全文校准")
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

def venue_section(ctx: RunContext, use_llm: bool, th: Thresholds,
                  candidates: dict[str, dict], factor: int = 1) -> list[dict]:
    """会议论文集里 arXiv 流程没评过的论文（日报单独一节「会议新论文」），每天只处理一次。"""
    cfg, args = ctx.cfg, ctx.args
    conf = cfg.get("venues") or {}
    if not conf.get("enabled") or not conf.get("sources") or args.no_venues:
        return []
    if not use_llm or args.no_deep_read or not (cfg.get("deep_read") or {}).get("enabled", True):
        log("[会议] 没有 LLM / 未启用全文深读，跳过会议论文")
        return []
    min_budget = float(conf.get("min_budget_seconds", 240))
    if budget_left() < min_budget:
        log(f"[会议] 运行时间预算剩余不足 {min_budget:.0f}s，今天跳过会议论文")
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
        log(f"[会议] 处理失败（{e}），今天跳过")
        return []
    state["last_run"] = ctx.local_today
    ctx.venue_state = slim_state(state)
    ctx.stats.setdefault("red_flags", []).extend(vstats.pop("red_flags", []))
    ctx.stats["venues"] = vstats
    log(f"[会议] 新增待处理 {vstats['new']} 篇 · 摘要打分 {vstats['scored']} 篇 · "
        f"已在 arXiv {vstats['on_arxiv']} 篇 · 读全文 {vstats['deep_ok']} 篇 · "
        f"入选 {vstats['picked']} 篇 · 队列剩余 {vstats['pending']} 篇")
    log("[会议] 用时：" + " · ".join(f"{k} {v:.0f}s" for k, v in vstats["seconds"].items()))
    for paper in picks:
        paper["pick_topic"] = paper.get("pick_topic") or ""
    if ctx.timer:
        ctx.timer.mark("venues")
    return picks


def save_venue_state(ctx: RunContext) -> None:
    if ctx.venue_state is not None:
        save_doc(ctx.cfg, "venues", ctx.venue_state)


# ── 多源信号 + 反馈权重 ───────────────────────────────────────────────

def apply_signals(ctx: RunContext, fresh: list[dict]) -> None:
    """会议 / 引用 / 反馈权重带来的可解释小幅加分。"""
    cfg = ctx.cfg
    sig_conf = cfg.get("signals") or {}
    if sig_conf.get("s2_enabled", True):
        s2_top = sorted(fresh, key=lambda p: p["score"], reverse=True)[:15]
        s2_updated = fetch_s2_signals(cfg, s2_top)
        log(f"[信号] Semantic Scholar 更新 {s2_updated} 篇")
    weights = compute_feedback_weights(cfg)
    if weights["topics"] or weights["tags"]:
        log(f"[权重] 主题 {weights['topics']} · 标签 {weights['tags']}")
    adjusted = 0
    for paper in fresh:
        boost, notes = signal_boost(cfg, paper)
        if boost:
            paper["score"] = round(min(10.0, paper["score"] + boost), 2)
            paper["signal_notes"] = notes
            adjusted += 1
        weight = feedback_weight_for(paper, weights)
        if weight:
            paper["score"] = round(min(10.0, max(0.0, paper["score"] + weight)), 2)
            paper.setdefault("signal_notes", []).append(f"反馈 {weight:+.2f}")
            adjusted += 1
    if adjusted:
        log(f"[信号] {adjusted} 篇按会议/引用/反馈权重做了小幅校准")
    ctx.timer.mark("signals")


# ── 排序 + 选片 ────────────────────────────────────────────────────────

def select_picks(ctx: RunContext, fresh: list[dict], th: Thresholds) -> Selection:
    """AI Infra / AI 前沿各自独立阈值、独立上限、独立 fallback。"""
    cfg, settings, stats = ctx.cfg, ctx.settings, ctx.stats
    topics = cfg.get("topics") or []
    topic_names = {t.get("name") or f"topic{i + 1}" for i, t in enumerate(topics)}
    for paper in fresh:
        if paper.get("pick_topic") not in topic_names:
            paper["pick_topic"] = (paper.get("topics") or [""])[0]

    def pick_section(section: str, threshold: float,
                     max_n: int) -> tuple[list[dict], bool]:
        group = [p for p in fresh if _paper_section(p) == section]
        if not group:
            return [], False
        ranked_group = rank_candidates(group, cfg, ctx.meta)
        pooled_group = selection_pool(ranked_group)
        eligible_group = [p for p in pooled_group
                          if not recently_pushed(cfg, p["id"], ctx.local_today)]
        skipped_group = len(pooled_group) - len(eligible_group)
        if skipped_group:
            label = "AI 前沿" if section == "ai" else "AI Infra"
            log(f"[去重·{label}] 跳过 {skipped_group} 篇最近推送过的论文")
        chosen = [p for p in eligible_group if p["score"] >= threshold]
        if max_n > 0:
            chosen = chosen[:max_n]
        low_flag = False
        if not chosen and eligible_group and settings.get("fallback_to_best", True):
            chosen = eligible_group[:1]
            low_flag = True
        return chosen, low_flag

    infra_picks, infra_low = pick_section(
        "infra", th.min_pick, int(settings.get("max_daily_picks", 0) or 0))
    ai_picks: list[dict] = []
    ai_low = False
    if th.ai_enabled:
        ai_picks, ai_low = pick_section(
            "ai", th.ai_min_pick, int(th.ai_conf.get("max_daily_picks", 3) or 0))
    sel = Selection(picks=infra_picks + ai_picks, infra_picks=infra_picks, ai_picks=ai_picks,
                    low_sections=[s for s, flag in (("infra", infra_low), ("ai", ai_low)) if flag])
    stats["picked"] = len(sel.picks)
    stats["picked_infra"] = len(infra_picks)
    stats["picked_ai"] = len(ai_picks)
    stats["low_sections"] = sel.low_sections
    stats["low_score"] = sel.low_score
    stats["deep_only"] = any(p.get("deep") for p in sel.picks)
    if sel.picks:
        log(f"[选片] AI Infra {len(infra_picks)} 篇（阈值 {th.min_pick}） · "
            f"AI 前沿 {len(ai_picks)} 篇（阈值 {th.ai_min_pick}）")
    return sel


def add_venue_picks(ctx: RunContext, sel: Selection, venue_picks: list[dict]) -> None:
    """会议论文排在 arXiv 论文之后（渲染时单独成节），共用推送去重和归档。"""
    if not venue_picks:
        return
    sel.venue_picks = venue_picks
    sel.picks = sel.picks + venue_picks
    ctx.stats["picked"] = len(sel.picks)
    ctx.stats["picked_venue"] = len(venue_picks)


def choose_must_read(ctx: RunContext) -> list[dict]:
    must_read = [] if ctx.recheck_run else pick_must_read(ctx.cfg, ctx.meta, ctx.local_today)
    if must_read:
        log(f"[必读] 今日领域必读：{must_read[0].get('title', '')[:70]}")
    return must_read


# ── 配图 ─────────────────────────────────────────────────────────────

def attach_figures(cfg: dict, picks: list[dict]) -> None:
    """给入选论文挑一张架构/概览图（邮件内嵌）。"""
    fig_conf = cfg.get("email") or {}
    if not (fig_conf.get("figures", True) and picks):
        return
    attached = 0
    max_figs = int(fig_conf.get("max_figures", 2))
    min_w = int(fig_conf.get("min_figure_width", 260))
    min_h = int(fig_conf.get("min_figure_height", 90))
    for paper in picks:
        if attached >= max_figs:
            break
        for fig in choose_figures(paper, 3):
            if not str(fig.get("url") or ""):
                continue  # 内联 SVG（无独立 URL），邮件不内嵌
            if str(fig.get("url") or "").lower().split("?")[0].endswith(".svg"):
                continue  # 邮件内嵌需要位图，SVG 跳过（论文库里会单独存）
            image = fetch_image(fig["url"],
                                int(fig_conf.get("max_image_bytes", 2_600_000)),
                                min_w, min_h)
            if not image:
                continue
            data, ctype = image
            data, ctype = shrink_image(
                data, ctype, int(fig_conf.get("max_figure_width", 1100)),
                int(fig_conf.get("jpeg_quality", 82)))
            paper["figure"] = {**fig, "data": data, "ctype": ctype,
                               "cid": f"fig-{paper['id']}@arxiv-digest"}
            attached += 1
            break
    if attached:
        total_kb = sum(len(p["figure"]["data"]) for p in picks
                       if p.get("figure")) // 1024
        log(f"[配图] 为 {attached} 篇论文选了架构/概览图（共 {total_kb}KB）")


def dump_scores(path: str, fresh: list[dict]) -> None:
    """--dump：把全部候选的评分写成 JSON，方便调试。"""
    dump_path = Path(path)
    dump_path.parent.mkdir(parents=True, exist_ok=True)
    dump_path.write_text(json.dumps([{
        "id": p["id"], "title": p["title"], "score": p["score"],
        "topic": p.get("pick_topic"), "why": p.get("pick_why"),
        "deep": p.get("deep"), "published": p.get("published"), "url": p["url"],
    } for p in sorted(fresh, key=lambda x: x["score"], reverse=True)],
        ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[debug] 候选评分已写入 {dump_path}")
