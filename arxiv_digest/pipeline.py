"""每日主流程：准备 → 抓取 → 去重 → 打分 → 深读 → 信号 → 选片 → 配图 → 渲染 → 推送 → 记录。

每个阶段一个函数，阶段之间通过 RunContext（整次运行共享的状态）和显式返回值传递数据。
命令行解析和各个子命令在 cli.py；这里只放日报 / 周报的主流程。
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from . import core
from .archive import (
    archive_picks,
    load_pushed,
    rebuild_papers_index,
    recently_pushed,
    record_pushed,
    save_digest_record,
    save_red_flags,
)
from .calibration import auto_calibrate, save_score_history
from .core import StageTimer, fatal, log
from .delivery import deliver, notify_telegram
from .feedback import collect_feedback, compute_feedback_weights, feedback_weight_for
from .fetch import fetch_hf_daily, fetch_topic, fetch_topic_rss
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
from .llm import USAGE, budget_left, llm_ready, set_run_budget, usage_summary
from .pricing import refresh_pricing
from .prompts import _paper_section
from .render import render_digest, render_email_html, render_telegram
from .rubric import red_flag_labels
from .scoring import rank_candidates, score_heuristic, score_with_llm
from .signals import fetch_s2_signals, signal_boost
from .store import (
    StateCorruptError,
    already_ran_today,
    is_empty_day_recheck,
    load_doc,
    load_state,
    prune_seen,
    save_doc,
    save_state,
)
from .venues import process_venues, slim_state, venue_conf
from .weekly import build_weekly_report


def compute_lookback_hours(configured: int, weekday: int, last_run_iso: str | None,
                           now: datetime, weekend_hours: int = 96) -> int:
    """动态抓取窗口：周一覆盖周末（arXiv 周末不公告），漏跑时按间隔自动补足。"""
    lookback = max(1, int(configured))
    if weekday == 0:  # 周一：把周末积累的论文一起抓回来
        lookback = max(lookback, int(weekend_hours))
    if last_run_iso:
        try:
            last = datetime.fromisoformat(str(last_run_iso))
            gap_hours = (now - last).total_seconds() / 3600
            lookback = max(lookback, min(120, int(gap_hours) + 12))
        except (ValueError, TypeError):
            pass
    return min(120, lookback)


@dataclass
class RunContext:
    """整次运行共享的状态。"""
    cfg: dict
    args: argparse.Namespace
    settings: dict
    delivery: dict
    now: datetime
    local_today: str
    seen: dict
    meta: dict
    start: datetime
    lookback_hours: int
    recheck_run: bool
    stats: dict = field(default_factory=dict)
    timer: StageTimer | None = None
    venue_state: dict | None = None  # 会议论文队列（state/venues.json），正式运行结束时保存

    def out_dir(self) -> Path:
        path = core.ROOT / (self.settings.get("output_dir") or "output")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def min_pick(self) -> float:
        return float(self.args.min_score if self.args.min_score is not None
                     else self.settings.get("min_pick_score", 7.0))


@dataclass
class Thresholds:
    min_pick: float
    ai_conf: dict
    ai_enabled: bool
    ai_min_pick: float


@dataclass
class Selection:
    picks: list[dict]
    infra_picks: list[dict]
    ai_picks: list[dict]
    low_sections: list[str]
    venue_picks: list[dict] = field(default_factory=list)

    @property
    def primary(self) -> dict | None:
        return self.picks[0] if self.picks else None

    @property
    def rest(self) -> list[dict]:
        return self.picks[1:]

    @property
    def low_score(self) -> bool:
        return bool(self.low_sections)


@dataclass
class Rendered:
    subject: str
    md: str
    tg_messages: list
    email_html: str
    inline_images: list[dict] = field(default_factory=list)
    tg_paper_meta: list = field(default_factory=list)


# ── 准备：时间、预算、状态、补跑判断、自动校准 ──────────────────────────────

def prepare_run(cfg: dict, args: argparse.Namespace) -> RunContext | int:
    """返回 RunContext；需要直接结束时返回退出码。"""
    settings = cfg.get("settings") or {}
    delivery = cfg.get("delivery") or {}
    tz = timezone(timedelta(hours=int(settings.get("utc_offset_hours", 8))))

    now = datetime.now(UTC)
    local_today = now.astimezone(tz).date().isoformat()
    # 整次日报的时间预算：要明显小于 workflow 的 timeout-minutes（daily.yml 为 15），
    # 预算用完就跳过剩余 LLM 打分/深读，用已有结果照常出日报，而不是被 Actions 直接杀掉
    set_run_budget(float(settings.get("run_budget_minutes", 12)))
    USAGE.reset()
    if llm_ready(cfg):
        refresh_pricing(cfg, now.astimezone(tz).date())
    tg_token = ((cfg.get("delivery") or {}).get("telegram") or {}).get("bot_token")
    if not args.dry_run and not args.weekly and tg_token:
        # 先收集反馈：Telegram 只保留未拉取的消息 24 小时，日报的触发最可靠，每次都顺带拉一次
        try:
            got = collect_feedback(cfg, Path(args.config))
            if got:
                log(f"[反馈] 收到 {got} 条新反馈")
        except Exception as e:  # noqa: BLE001
            log(f"[反馈] 收集失败（不影响日报）：{e}")
    try:
        seen, meta = ({}, {}) if args.dry_run else load_state(cfg)
        load_pushed(cfg)  # 提前校验 pushed.json，损坏时在推送前就失败
    except StateCorruptError as e:
        log(f"[告警] {e}；为避免重复推送/全量重评，本次不运行，请手动修复后重跑")
        notify_telegram(cfg, f"⚠️ arXiv digest：{e}。本次已停止运行，请检查 state/ 目录。")
        return 1
    lookback_hours = compute_lookback_hours(
        int(settings.get("lookback_hours", 36)),
        now.astimezone(tz).weekday(),
        meta.get("last_run"),
        now,
        int(settings.get("weekend_lookback_hours", 96)),
    )
    start = now - timedelta(hours=lookback_hours)

    recheck_run = is_empty_day_recheck(meta, local_today)
    if args.only_if_missed and not args.dry_run:
        if already_ran_today(meta, local_today) and not recheck_run:
            log(f"[补跑] 今天（{local_today}）已经成功运行过，跳过")
            return 0
        if recheck_run:
            log("[重查] 今天已发过必读日报（当时无新论文），重查 arXiv 是否已更新…")
        else:
            log(f"[补跑] 今天（{local_today}）还没有成功运行，开始补跑")

    # 自动校准阈值（写回 config.toml，由工作流提交）
    if not args.dry_run:
        _auto_calibrate(cfg, settings, local_today, Path(args.config))
    return RunContext(cfg=cfg, args=args, settings=settings, delivery=delivery, now=now,
                      local_today=local_today, seen=seen, meta=meta, start=start,
                      lookback_hours=lookback_hours, recheck_run=recheck_run)


def _auto_calibrate(cfg: dict, settings: dict, local_today: str, config_path: Path) -> None:
    applied = auto_calibrate(cfg, local_today, config_path)
    if not applied:
        return
    settings["min_pick_score"] = applied["new"]
    log(f"[校准] 阈值自动调整 {applied['old']:.1f} → {applied['new']:.1f}"
        f"（近 {applied['days']} 天平均 {applied['mean']:.1f} 篇/天，"
        f"目标 {applied['target']:g}）")
    fb = applied.get("feedback") or {}
    if fb.get("applied"):
        log(f"[校准] 反馈偏置 {fb.get('bias'):+.2f}"
            f"（👍{fb.get('pos')} / 👎{fb.get('neg')}）")
    if (cfg.get("calibration") or {}).get("notify", True):
        notify_telegram(
            cfg,
            f"⚙️ 阈值自动校准：{applied['old']:.1f} → {applied['new']:.1f}"
            f"（近 {applied['days']} 天平均 {applied['mean']:.1f} 篇/天，"
            f"目标 {applied['target']:g}）")


# ── 周报 ─────────────────────────────────────────────────────────────────

def run_weekly(ctx: RunContext) -> int:
    report = build_weekly_report(ctx.cfg)
    if not report:
        log("[周报] 本周还没有每日数据，跳过")
        return 0
    subject, week_md, week_tg, week_html = report
    out_dir = ctx.out_dir()
    if not ctx.args.dry_run:
        (out_dir / f"weekly-{ctx.local_today}.md").write_text(week_md, encoding="utf-8")
    if ctx.args.dry_run:
        log("\n" + week_md)
        return 0
    deliver(ctx.cfg, subject, week_md, md_tg=week_tg, html_body=week_html)
    return 0


# ── 1) 抓取 + 2) 社区热度 + 3) 去重 ────────────────────────────────────────

def fetch_candidates(ctx: RunContext) -> dict[str, dict] | None:
    """按主题抓取并合并（同一篇出现在多个主题时合并主题列表）。全部主题失败时返回 None。"""
    cfg, settings, stats = ctx.cfg, ctx.settings, ctx.stats
    topics = cfg.get("topics") or []
    if not topics:
        fatal("config.toml 里没有 [[topics]]，请先配置跟踪主题")
    candidates: dict[str, dict] = {}
    fetch_errors = 0
    for idx, topic in enumerate(topics):  # 请求间隔由 fetch.ARXIV_API_LIMITER 统一控制
        name = topic.get("name") or f"topic{idx + 1}"
        try:
            papers = fetch_topic(topic, ctx.start, ctx.now, settings)
        except Exception as e:  # noqa: BLE001
            log(f"[抓取] {name}：API 失败（{e}），尝试 RSS 回退…")
            try:
                papers = fetch_topic_rss(topic, ctx.start, ctx.now,
                                         include_replace=bool(settings.get("rss_include_replace", False)))
            except Exception as e2:  # noqa: BLE001
                log(f"[抓取] {name}：RSS 回退也失败（{e2}）")
                fetch_errors += 1
                continue
            log(f"[抓取] {name}：RSS 回退得到 {len(papers)} 篇")
        else:
            log(f"[抓取] {name}：{len(papers)} 篇")
        stats["fetched"] += len(papers)
        section = "ai" if str(topic.get("section") or "infra") == "ai" else "infra"
        for paper in papers:
            if paper["id"] in candidates:
                candidates[paper["id"]]["topics"].append(name)
                if section == "infra":
                    candidates[paper["id"]]["section"] = "infra"
            else:
                paper["topics"] = [name]
                paper["section"] = section
                candidates[paper["id"]] = paper

    ctx.timer.mark("fetch")
    if fetch_errors >= len(topics):
        log("[告警] 所有主题均抓取失败（可能是 arXiv 限流/网络故障），今天不生成日报")
        notify_telegram(cfg, "⚠️ arXiv digest：今天所有主题抓取失败（可能是 arXiv 限流/网络故障），没有生成日报。")
        return None
    if fetch_errors:
        log(f"[抓取] {fetch_errors}/{len(topics)} 个主题抓取失败；其余主题正常")
    if stats["fetched"] == 0:
        # arXiv 周末/节假日不公告：这是正常情况，发一封「领域必读」日报而不是报错
        log("[抓取] 今天没有新论文（arXiv 周末/节假日不公告），发送「领域必读」日报")
    return candidates


def add_community_signals(ctx: RunContext, candidates: dict[str, dict]) -> None:
    if ctx.settings.get("hf_boost", True) and not ctx.args.no_hf:
        hf = fetch_hf_daily()
        log(f"[热度] Hugging Face Daily 覆盖 {len(hf)} 篇")
        for pid, paper in candidates.items():
            info = hf.get(pid)
            if info:
                paper["hf_upvotes"] = info["upvotes"]
                paper["github"] = paper.get("github") or info["github"]
        ctx.timer.mark("hf")
    ctx.stats["unique"] = len(candidates)


def dedup(ctx: RunContext, candidates: dict[str, dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """返回 (新论文, 其中 AI Infra, 其中 AI 前沿)。"""
    stats = ctx.stats
    fresh = [p for p in candidates.values() if ctx.args.force or p["id"] not in ctx.seen]
    stats["fresh"] = len(fresh)
    stats["seen_total"] = len(ctx.seen)
    fresh_infra = [p for p in fresh if _paper_section(p) == "infra"]
    fresh_ai = [p for p in fresh if _paper_section(p) == "ai"]
    stats["fresh_infra"] = len(fresh_infra)
    stats["fresh_ai"] = len(fresh_ai)
    log(f"[去重] 候选 {len(candidates)} 篇 → 新论文 {len(fresh)} 篇"
        f"（AI Infra {len(fresh_infra)} · AI 前沿 {len(fresh_ai)}）")
    return fresh, fresh_infra, fresh_ai


# ── 没有新论文：只推「领域必读」 ────────────────────────────────────────────

def run_empty_day(ctx: RunContext) -> int:
    cfg, meta, stats, local_today = ctx.cfg, ctx.meta, ctx.stats, ctx.local_today
    if already_ran_today(meta, local_today) and not meta.get("empty_day"):
        # 今天已经推过完整日报，再跑一次（本地 / 手动 dispatch 未加 --force）时所有候选都在 seen 里。
        # 不能进入空日分支：那会覆盖今天的日报记录并误发「今天没有新论文」
        log(f"今天（{local_today}）已推送过日报，没有新的论文，本次不推送、不改写记录")
        return 0
    if is_empty_day_recheck(meta, local_today):
        log("[重查] 今天已发过「无新论文」必读日报，arXiv 仍无新论文，本次不重复推送")
        # 不写状态：只更新 last_run 时间戳会产生一个无意义的提交（每天可能好几个）
        return 0
    log("今天没有新论文，发送「领域必读」日报。")
    th = thresholds(ctx)
    min_pick = th.min_pick
    # 没有新论文的日子正好消化会议论文的积压
    sel = Selection(picks=[], infra_picks=[], ai_picks=[], low_sections=[])
    add_venue_picks(ctx, sel, venue_section(ctx, llm_ready(cfg), th, {},
                                            factor=int(venue_conf(cfg)["empty_day_factor"])))
    attach_figures(cfg, sel.picks)
    must_read = pick_must_read(cfg, meta, local_today)
    if must_read:
        log(f"[必读] 今日领域必读：{must_read[0].get('title', '')[:70]}")
    stats["picked"] = len(sel.picks)
    stats["empty_day"] = True
    out = render_outputs(ctx, sel, min_pick, must_read)
    ctx.timer.mark("render")
    if ctx.args.dry_run:
        log("\n" + "─" * 70 + "\n" + out.md + "\n" + "─" * 70)
        for i, msg in enumerate(out.tg_messages, 1):
            log(f"\n【Telegram 消息 {i}/{len(out.tg_messages)}】\n{msg['text']}\n"
                + "─" * 70)
        log(f"[LLM] {usage_summary(cfg)}")
        log(f"[耗时] {ctx.timer.summary()}")
        log("（dry-run：未推送、未写状态）")
        return 0
    out_dir = ctx.out_dir()
    (out_dir / f"{local_today}.md").write_text(out.md, encoding="utf-8")
    log(f"[归档] {out_dir / (local_today + '.md')}")
    if sel.picks or (ctx.delivery.get("send_when_empty", True) and must_read):
        if not deliver(cfg, out.subject, out.md, md_tg=out.tg_messages, html_body=out.email_html,
                       tg_paper_meta=out.tg_paper_meta, inline_images=out.inline_images):
            notify_telegram(cfg, "⚠️ arXiv digest：今日「领域必读」日报推送失败。")
            return 1
    ctx.timer.mark("deliver")
    meta["last_run_local"] = local_today
    meta["last_run"] = ctx.now.isoformat()
    meta["empty_day"] = True
    save_state(cfg, ctx.seen, meta)
    save_venue_state(ctx)
    log(f"[LLM] {usage_summary(cfg)}")
    if sel.picks:
        record_pushed(cfg, sel.picks, local_today)
        archive_picks(cfg, sel.picks, local_today)
        rebuild_papers_index(cfg)
        save_red_flags(cfg, local_today, stats.get("red_flags") or [])
    ctx.timer.mark("archive")
    stats["timings"] = ctx.timer.snapshot()
    log(f"[耗时] {ctx.timer.summary()}")
    save_digest_record(cfg, local_today, sel.picks, stats, must_read)
    save_score_history(cfg, local_today, [], min_pick, [])
    return 0


# ── 4) 摘要打分 ───────────────────────────────────────────────────────────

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


# ── 4.5) 全文深读 ─────────────────────────────────────────────────────────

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


# ── 4.6) 多源信号 + 反馈权重 ───────────────────────────────────────────────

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


# ── 4.7) 会议论文 ─────────────────────────────────────────────────────────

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


# ── 5) 排序 + 选片 ────────────────────────────────────────────────────────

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


# ── 5.5) 配图 ─────────────────────────────────────────────────────────────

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


# ── 6) 渲染 + 落地 ────────────────────────────────────────────────────────

def render_outputs(ctx: RunContext, sel: Selection, min_pick: float,
                   must_read: list[dict]) -> Rendered:
    cfg, stats, local_today = ctx.cfg, ctx.stats, ctx.local_today
    primary, rest, low_score = sel.primary, sel.rest, sel.low_score
    subject, md = render_digest(primary, rest, stats, cfg, local_today,
                                low_score=low_score, min_pick=min_pick,
                                must_read=must_read)
    tg_messages = render_telegram(
        primary, rest, stats, local_today, min_pick, must_read=must_read,
        photo_cards=bool(((cfg.get("delivery") or {}).get("telegram") or {})
                         .get("photo_cards", True)), low_score=low_score)
    email_html = render_email_html(primary, rest, stats, cfg, local_today, min_pick,
                                   low_score=low_score, must_read=must_read)
    inline_images = [
        {"cid": p["figure"]["cid"], "data": p["figure"]["data"],
         "ctype": p["figure"]["ctype"]}
        for p in sel.picks if p.get("figure")
    ]
    tg_paper_meta = [None] + [
        {"id": p["id"], "title": p["title"], "topic": p.get("pick_topic") or "",
         "tags": p.get("pick_tags") or []}
        for p in (([primary] if primary else []) + rest)
    ]
    if primary:
        log("")
        log(f"今日首选：{primary['title']}（{primary['score']} 分）")
        log(f"  {primary['url']}")
        if low_score:
            log(f"入选 {len(sel.picks)} 篇（今日无达标论文，补推最高分；"
                f"阈值 {min_pick} 分；每篇都有全文深读）")
        else:
            log(f"达标 {len(sel.picks)} 篇（阈值 {min_pick} 分，不设上限；每篇都有全文深读）")
    if low_score:
        log(f"[说明] 今日最高分 {primary['score']}，未达 {min_pick} 分线；"
            f"推送这 1 篇并在日报里说明")
    return Rendered(subject, md, tg_messages, email_html, inline_images, tg_paper_meta)


def write_outputs(ctx: RunContext, sel: Selection, min_pick: float, must_read: list[dict],
                  out: Rendered) -> None:
    """正式运行：写当天 Markdown 存档和最近一封邮件的外链图版本。"""
    out_dir = ctx.out_dir()
    (out_dir / f"{ctx.local_today}.md").write_text(out.md, encoding="utf-8")
    last_html = render_email_html(sel.primary, sel.rest, ctx.stats, ctx.cfg, ctx.local_today,
                                  min_pick, low_score=sel.low_score, must_read=must_read,
                                  figure_mode="remote")
    (out_dir / "last-email.html").write_text(last_html, encoding="utf-8")
    log(f"[归档] {out_dir / (ctx.local_today + '.md')}")


def preview_dry_run(ctx: RunContext, sel: Selection, min_pick: float, must_read: list[dict],
                    out: Rendered) -> int:
    out_dir = ctx.out_dir()
    preview_html = render_email_html(sel.primary, sel.rest, ctx.stats, ctx.cfg, ctx.local_today,
                                     min_pick, low_score=sel.low_score,
                                     must_read=must_read, figure_mode="remote")
    preview = out_dir / "preview-email.html"
    preview.write_text(preview_html, encoding="utf-8")
    log(f"[预览] 邮件 HTML 已写入 {preview}")
    log("\n" + "─" * 70 + "\n" + out.md + "\n" + "─" * 70)
    for i, msg in enumerate(out.tg_messages, 1):
        body = msg.get("text") if isinstance(msg, dict) else str(msg)
        photo = msg.get("photo") if isinstance(msg, dict) else None
        flag = "（带图卡片）" if photo else ""
        log(f"\n【Telegram 消息 {i}/{len(out.tg_messages)}】{flag}\n{body}\n" + "─" * 70)
    ctx.timer.mark("render")
    log(f"[LLM] {usage_summary(ctx.cfg)}")
    log(f"[耗时] {ctx.timer.summary()}")
    log("（dry-run：未推送、未写状态）")
    return 0


# ── 7) 推送 + 8) 记录 ─────────────────────────────────────────────────────

def deliver_digest(ctx: RunContext, sel: Selection, out: Rendered) -> bool:
    ctx.timer.mark("render")
    if not sel.picks:
        log("今日没有达标论文，推送「领域必读」日报。")
    delivered = deliver(ctx.cfg, out.subject, out.md, md_tg=out.tg_messages,
                        html_body=out.email_html, tg_paper_meta=out.tg_paper_meta,
                        inline_images=out.inline_images)
    if not delivered:
        # 推送全部失败：不写 seen / last_run_local，让 10:30 / 12:30 的 --only-if-missed 能补发，
        # 也避免当天候选被标记为已读后永久丢失（与空日分支的处理保持一致）。
        log("[告警] 日报已生成，但所有推送渠道均失败；不记录状态，留给后续补跑")
        notify_telegram(
            ctx.cfg, "⚠️ arXiv digest：日报已生成，但所有推送渠道都失败了，请检查 Actions 日志。")
        return False
    ctx.timer.mark("deliver")
    if sel.picks:
        record_pushed(ctx.cfg, sel.picks, ctx.local_today)
    return True


def _mark_seen(ctx: RunContext, candidates: dict[str, dict], picks: list[dict]) -> dict:
    """所有候选记已读（没评完的除外，下次重试）。返回清理过期记录后的已读表。"""
    seen, local_today = ctx.seen, ctx.local_today
    retry_later = 0
    for paper in candidates.values():
        if (paper.get("score_fallback") or paper.get("deep_failed")) and paper not in picks:
            retry_later += 1
            continue
        seen[paper["id"]] = local_today
    if retry_later:
        log(f"[状态] {retry_later} 篇本次没能完成评分（LLM 失败或全文深读失败），"
            f"不标记已读，下次运行重试")
    return prune_seen(seen, int(ctx.settings.get("seen_retention_days", 120)), local_today)


def rerun_without_new_picks(ctx: RunContext, sel: Selection) -> bool:
    """今天已经推送过完整日报，这次重跑又没有新的达标论文（只有补推的最高分也算没有）。"""
    if not already_ran_today(ctx.meta, ctx.local_today) or ctx.meta.get("empty_day"):
        return False
    qualified = [p for p in sel.picks if _paper_section(p) not in sel.low_sections]
    return not qualified


def record_rerun_without_push(ctx: RunContext, candidates: dict[str, dict]) -> int:
    """当天重跑且没有新的达标论文：不推送、不改写当天的日报记录和存档，只记已读。"""
    log(f"今天（{ctx.local_today}）已推送过日报，这次重跑没有新的达标论文，不再推送")
    seen = _mark_seen(ctx, candidates, [])
    save_state(ctx.cfg, seen, ctx.meta)
    save_venue_state(ctx)
    save_red_flags(ctx.cfg, ctx.local_today, ctx.stats.get("red_flags") or [])
    log(f"[LLM] {usage_summary(ctx.cfg)}")
    log(f"[状态] 已记录 {len(seen)} 篇")
    return 0


def record_run(ctx: RunContext, candidates: dict[str, dict], fresh_infra: list[dict],
               sel: Selection, min_pick: float, must_read: list[dict]) -> None:
    """记录状态：所有候选都记已读（没评完的除外，下次重试），并归档论文库、写每日记录。"""
    cfg, local_today, meta = ctx.cfg, ctx.local_today, ctx.meta
    seen = _mark_seen(ctx, candidates, sel.picks)
    primary = sel.primary
    meta["last_primary_topic"] = primary.get("pick_topic") if primary else meta.get("last_primary_topic")
    meta["last_run"] = ctx.now.isoformat()
    meta["last_run_local"] = local_today
    meta["empty_day"] = False
    save_state(cfg, seen, meta)
    save_venue_state(ctx)
    log(f"[LLM] {usage_summary(cfg)}")
    try:
        archived = archive_picks(cfg, sel.picks, local_today)
        indexed = rebuild_papers_index(cfg)
        log(f"[论文库] 归档 {archived} 篇 · 索引共 {indexed} 篇（papers/）")
    except Exception as e:  # noqa: BLE001
        log(f"  ! 论文库归档失败：{e}")
    ctx.timer.mark("archive")
    ctx.stats["timings"] = ctx.timer.snapshot()
    log(f"[耗时] {ctx.timer.summary()}")
    save_digest_record(cfg, local_today, sel.picks, ctx.stats, must_read)
    save_score_history(cfg, local_today, fresh_infra, min_pick, sel.infra_picks)
    save_red_flags(cfg, local_today, ctx.stats.get("red_flags") or [])
    log(f"[状态] 已记录 {len(seen)} 篇")


# ── 串起来 ────────────────────────────────────────────────────────────────

def run_daily(cfg: dict, args: argparse.Namespace) -> int:
    """日报（--weekly 时为周报）主流程。返回进程退出码。"""
    ctx = prepare_run(cfg, args)
    if isinstance(ctx, int):
        return ctx
    if args.weekly:
        return run_weekly(ctx)

    log(f"══ arXiv digest · {ctx.local_today} ══")
    ctx.timer = StageTimer()
    log(f"抓取窗口：{ctx.start:%Y-%m-%d %H:%M}Z → {ctx.now:%Y-%m-%d %H:%M}Z"
        f"（{ctx.lookback_hours}h），已读记录 {len(ctx.seen)} 篇")
    ctx.stats = {"fetched": 0, "unique": 0, "fresh": 0, "scorer": "", "seen_total": 0,
                 "deep_read_total": 0, "deep_read_ok": 0,
                 "picked_infra": 0, "picked_ai": 0, "low_sections": []}

    candidates = fetch_candidates(ctx)
    if candidates is None:
        return 1
    add_community_signals(ctx, candidates)
    fresh, fresh_infra, fresh_ai = dedup(ctx, candidates)
    if not fresh:
        return run_empty_day(ctx)

    use_llm = score_papers(ctx, fresh, fresh_infra, fresh_ai)
    th = thresholds(ctx)
    deep_read_sections(ctx, use_llm, fresh_infra, fresh_ai if th.ai_enabled else [], th)
    apply_signals(ctx, fresh)
    sel = select_picks(ctx, fresh, th)
    add_venue_picks(ctx, sel, venue_section(ctx, use_llm, th, candidates))
    must_read = choose_must_read(ctx)
    attach_figures(cfg, sel.picks)
    ctx.timer.mark("select")
    if args.dump:
        dump_scores(args.dump, fresh)

    out = render_outputs(ctx, sel, th.min_pick, must_read)
    if args.dry_run:
        return preview_dry_run(ctx, sel, th.min_pick, must_read, out)
    if rerun_without_new_picks(ctx, sel):
        return record_rerun_without_push(ctx, candidates)
    write_outputs(ctx, sel, th.min_pick, must_read, out)
    if not deliver_digest(ctx, sel, out):
        return 1
    record_run(ctx, candidates, fresh_infra, sel, th.min_pick, must_read)
    return 0
