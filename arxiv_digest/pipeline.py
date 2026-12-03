"""每日主流程：准备 → 抓取 → 去重 → 打分 → 深读 → 信号 → 选片 → 配图 → 渲染 → 推送 → 记录。

每个阶段一个函数，阶段之间通过 RunContext（整次运行共享的状态）和显式返回值传递数据。
命令行解析和各个子命令在 cli.py；这里只放日报 / 周报的主流程。
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from .archive import (
    archive_picks,
    load_pushed,
    rebuild_papers_index,
    record_pushed,
    save_digest_record,
    save_red_flags,
)
from .calibration import auto_calibrate, save_score_history
from .context import Rendered, RunContext, Selection
from .core import StageTimer, fatal, log
from .delivery import deliver, notify_telegram
from .feedback import collect_feedback
from .fetch import fetch_hf_daily, fetch_topic, fetch_topic_rss
from .interests import pick_must_read
from .llm import USAGE, llm_ready, set_run_budget, usage_summary
from .pricing import refresh_pricing
from .prompts import _paper_section
from .render import render_digest, render_email_html, render_telegram
from .stages import (
    add_venue_picks,
    apply_signals,
    attach_figures,
    choose_must_read,
    deep_read_sections,
    save_venue_state,
    score_papers,
    select_picks,
    thresholds,
    venue_section,
)
from .store import (
    StateCorruptError,
    already_ran_today,
    is_empty_day_recheck,
    load_state,
    prune_seen,
    save_state,
)
from .venues import venue_conf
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
    md_path = out_dir / f"{ctx.local_today}.md"
    md = out.md
    if is_empty_day_recheck(ctx.meta, ctx.local_today) and md_path.exists():
        # 早些时候按「没有新 arXiv 论文」推过一份（可能有会议论文），接在后面，不覆盖
        md = f"{md.rstrip()}\n\n---\n\n{md_path.read_text(encoding='utf-8')}"
    md_path.write_text(md, encoding="utf-8")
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
