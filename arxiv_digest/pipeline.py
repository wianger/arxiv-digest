"""每日主流程：准备 → 抓取 → 去重 → 打分 → 深读 → 选片 → 配图 → 渲染 → 推送 → 记录。

每个阶段一个函数，阶段之间通过 RunContext（整次运行共享的状态）和显式返回值传递数据。
命令行解析和各个子命令在 cli.py；这里只放日报 / 周报的主流程。
"""
from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime, timedelta

from . import core
from .archive import (
    BACKLOG_PAGE,
    archive_picks,
    load_pushed,
    papers_dir,
    rebuild_papers_index,
    record_pushed,
    save_digest_record,
)
from .backlog import write_backlog_page
from .context import Rendered, RunContext, Selection
from .core import StageTimer, fatal, local_date, log
from .delivery import deliver, notify
from .fetch import FETCH_COOLDOWN, fetch_code_links, fetch_topic
from .llm import USAGE, budget_left, llm_ready, set_run_budget, usage_summary
from .prompts import _paper_section
from .render import render_digest, render_email_html
from .signals import accepted_venue
from .stages import (
    attach_figures,
    choose_must_read,
    deep_read_sections,
    save_held,
    save_venue_state,
    score_papers,
    select_picks,
    thresholds,
    venue_section,
)
from .store import (
    StateCorruptError,
    already_ran_today,
    load_state,
    needs_recheck,
    prune_seen,
    save_state,
)
from .weekly import build_weekly_report

MAX_LOOKBACK_HOURS = 720


def compute_lookback_hours(last_run_iso: str | None, now: datetime) -> int:
    """抓取窗口：平时 96 小时（覆盖周末和索引延迟），漏跑更久时补足整段空档，最多 30 天。"""
    lookback = 96
    if last_run_iso:
        try:
            gap_hours = (now - datetime.fromisoformat(str(last_run_iso))).total_seconds() / 3600
            lookback = max(lookback, int(gap_hours) + 12)
        except (ValueError, TypeError):
            pass
    return min(MAX_LOOKBACK_HOURS, lookback)


# ── 准备：时间、预算、状态、补跑判断 ──────────────────────────────

def prepare_run(cfg: dict, args: argparse.Namespace) -> RunContext | int:
    """返回 RunContext；需要直接结束时返回退出码。"""

    now = datetime.now(UTC)
    local_today = local_date(now).isoformat()
    # 整次日报的时间预算：要明显小于 workflow 的 timeout-minutes（daily.yml 为 35），
    # 预算用完就跳过剩余 LLM 打分/深读，用已有结果照常出日报，而不是被 Actions 直接杀掉。
    # 13:30 的补跑用满 25 分钟也在北京 14:00（DeepSeek 工作日高峰价）之前结束
    set_run_budget(25)
    USAGE.reset()
    try:
        seen, meta = ({}, {}) if args.dry_run else load_state()
        load_pushed()  # 提前校验 pushed.json，损坏时在推送前就失败
    except StateCorruptError as e:
        log(f"[告警] {e}；为避免重复推送/全量重评，本次不运行，请手动修复后重跑")
        notify(cfg, f"{e}。本次已停止运行，请检查 state/ 目录。")
        return 1
    lookback_hours = compute_lookback_hours(meta.get("last_run"), now)
    start = now - timedelta(hours=lookback_hours)

    recheck_run = needs_recheck(meta, local_today)
    if args.only_if_missed and not args.dry_run:
        if already_ran_today(meta, local_today) and not recheck_run:
            log(f"[补跑] 今天（{local_today}）已经成功运行过，跳过")
            return 0
        if recheck_run:
            log("[重查] 今天已发过日报，但当时没有新论文或没抓全，再查一次…")
        else:
            log(f"[补跑] 今天（{local_today}）还没有成功运行，开始补跑")

    return RunContext(cfg=cfg, args=args, now=now,
                      local_today=local_today, seen=seen, meta=meta, start=start,
                      lookback_hours=lookback_hours, recheck_run=recheck_run)


def retry_later(ctx: RunContext, reason: str) -> int:
    """这次没法出日报：不记录状态，留给后面的时间点。返回退出码。"""
    log(f"[告警] {reason}，不记录状态，留给后续时间点重试")
    if already_ran_today(ctx.meta, ctx.local_today):
        return 0  # 今天的日报已经发过，这次只是补抓，不用告警
    notify(ctx.cfg, f"{reason}，今天的日报还没生成，会自动重试；今天都没成功的话，明天补上。")
    return 1


# ── 周报 ─────────────────────────────────────────────────────────────────

def run_weekly(ctx: RunContext) -> int:
    report = build_weekly_report(ctx.cfg)
    if not report:
        log("[周报] 本周还没有每日数据，跳过")
        return 0
    subject, week_md, week_html = report
    if ctx.args.dry_run:
        log("\n" + week_md)
        return 0
    return 0 if deliver(ctx.cfg, subject, week_md, html_body=week_html) else 1


# ── 1) 抓取 + 2) 展示信息 + 3) 去重 ────────────────────────────────────────

FETCH_RETRY_MIN_BUDGET = 900  # 运行时间剩不到这么多秒就不等了，留给打分和精读，失败的下次再抓


def topic_start(ctx: RunContext, name: str) -> datetime:
    """这个主题从哪里开始抓：上次没抓到或没评完的，从它自己当时的起点接着抓（最多 30 天）。

    起点按主题分开记：共用一个的话，只要有一个主题总被限流，所有主题的窗口就越拉越长、更容易被限流。"""
    since = (ctx.meta.get("resume_topics") or {}).get(name)
    if not since:
        return ctx.start
    return min(ctx.start, max(datetime.fromisoformat(since), ctx.now - timedelta(hours=MAX_LOOKBACK_HOURS)))


def fetch_topics(ctx: RunContext, topics: list[dict]) -> dict[str, list[dict]]:
    """返回 {主题名: 论文}，没抓到的不在里面。超过一半失败就不再往下抓；冷却后把没抓到的再试一次。"""
    got: dict[str, list[dict]] = {}

    def attempt(todo: list[dict], max_errors: float) -> None:
        errors = 0
        for topic in todo:  # 请求间隔由 fetch.ARXIV_API_LIMITER 统一控制
            name = topic["name"]
            start = topic_start(ctx, name)
            try:
                got[name] = fetch_topic(topic, start, ctx.now)
            except Exception as e:  # noqa: BLE001
                log(f"[抓取] {name}：失败（{e}）")
                errors += 1
                if errors > max_errors:
                    return
                continue
            log(f"[抓取] {name}：{len(got[name])} 篇" + (f"（从 {start:%m-%d %H:%M}Z 接着抓）" if start < ctx.start else ""))

    attempt(topics, len(topics) / 2)
    missing = [t for t in topics if t["name"] not in got]
    if missing and budget_left() > FETCH_RETRY_MIN_BUDGET:
        log(f"[抓取] {len(missing)} 个主题没抓到，等 {FETCH_COOLDOWN}s 再试一次")
        time.sleep(FETCH_COOLDOWN)
        attempt(missing, 0)  # 还在限流就别再试了
    return got


def fetch_candidates(ctx: RunContext) -> dict[str, dict] | None:
    """按主题抓取并合并（同一篇出现在多个主题时合并主题列表）。超过一半主题失败时返回 None。"""
    cfg, stats = ctx.cfg, ctx.stats
    topics = cfg.get("topics") or []
    if not topics:
        fatal("config.toml 里没有 [[topics]]，请先配置跟踪主题")
    candidates: dict[str, dict] = {}
    got = fetch_topics(ctx, topics)
    ctx.failed_topics = [t["name"] for t in topics if t["name"] not in got]
    fetch_errors = len(ctx.failed_topics)
    for topic in topics:
        name = topic["name"]
        papers = got.get(name) or []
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
    if fetch_errors * 2 > len(topics):
        ctx.stats["fetch_errors"] = fetch_errors
        return None
    if fetch_errors:
        ctx.incomplete = True
        log(f"[抓取] {fetch_errors}/{len(topics)} 个主题抓取失败；其余主题正常，失败的晚点再抓")
    if stats["fetched"] == 0:
        # arXiv 周末/节假日不公告：这是正常情况，发一封「领域必读」日报而不是报错
        log("[抓取] 今天没有新论文（arXiv 周末/节假日不公告），发送「领域必读」日报")
    return candidates


def add_paper_info(ctx: RunContext, candidates: dict[str, dict]) -> None:
    """补充卡片上展示的信息：录用会议和代码仓库。不影响分数。"""
    for paper in candidates.values():
        venue = accepted_venue(str(paper.get("comment") or ""))
        if venue:
            paper["venue"] = venue
    links = fetch_code_links()
    for pid, paper in candidates.items():
        if links.get(pid):
            paper["github"] = links[pid]
    ctx.timer.mark("hf")
    ctx.stats["unique"] = len(candidates)


def dedup(ctx: RunContext, candidates: dict[str, dict]) -> list[dict]:
    """返回没读过的新论文。"""
    stats = ctx.stats
    fresh = [p for p in candidates.values() if ctx.args.force or p["id"] not in ctx.seen]
    stats["fresh"] = len(fresh)
    stats["seen_total"] = len(ctx.seen)
    infra = sum(1 for p in fresh if _paper_section(p) == "infra")
    log(f"[去重] 候选 {len(candidates)} 篇 → 新论文 {len(fresh)} 篇"
        f"（AI Infra {infra} · AI 前沿 {len(fresh) - infra}）")
    return fresh


# ── 没有新论文：只推「领域必读」 ────────────────────────────────────────────

def run_empty_day(ctx: RunContext) -> int:
    if already_ran_today(ctx.meta, ctx.local_today):
        # 今天已经推过日报（完整日报或「领域必读」日报），arXiv 仍没有新论文：不重复推送，
        # 也不写状态（只更新 last_run 会产生无意义的提交，还可能覆盖今天的日报记录）
        log(f"今天（{ctx.local_today}）已推送过日报，没有新的论文，本次不推送、不改写记录")
        return 0
    log("今天没有新论文，发送「领域必读」日报。")
    th = thresholds(ctx)
    # 没有新论文的日子正好消化会议论文的积压
    sel = select_picks(ctx, venue_section(ctx, th, {}, factor=3), th)  # 加上前几天顺延下来的
    must_read = choose_must_read(ctx)
    attach_figures(sel.picks)
    ctx.stats["empty_day"] = True
    out = render_outputs(ctx, sel, th.min_pick, must_read)
    if ctx.args.dry_run:
        return preview_dry_run(ctx, sel, th.min_pick, must_read, out)
    if (sel.picks or must_read) and not deliver_digest(ctx, sel, out):
        return 1
    record_run(ctx, {}, sel, must_read, empty_day=True)
    return 0


# ── 6) 渲染 + 落地 ────────────────────────────────────────────────────────

def render_outputs(ctx: RunContext, sel: Selection, min_pick: float,
                   must_read: list[dict], title: str = "arXiv digest") -> Rendered:
    stats, local_today = ctx.stats, ctx.local_today
    primary, rest = sel.primary, sel.rest
    subject, md = render_digest(primary, rest, stats, local_today,
                                min_pick=min_pick,
                                must_read=must_read, title=title)
    email_html = render_email_html(primary, rest, stats, local_today, min_pick,
                                   must_read=must_read, title=title)
    inline_images = [
        {"cid": p["figure"]["cid"], "data": p["figure"]["data"],
         "ctype": p["figure"]["ctype"]}
        for p in sel.picks if p.get("figure")
    ]
    if primary:
        log("")
        log(f"今日首选：{primary['title']}（{primary['score']} 分）")
        log(f"  {primary['url']}")
        log(f"入选 {len(sel.picks)} 篇（阈值 {min_pick} 分；每篇都读完了全文）")
    return Rendered(subject, md, email_html, inline_images)


def preview_dry_run(ctx: RunContext, sel: Selection, min_pick: float, must_read: list[dict],
                    out: Rendered) -> int:
    out_dir = core.ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    preview_html = render_email_html(sel.primary, sel.rest, ctx.stats, ctx.local_today,
                                     min_pick, must_read=must_read, figure_mode="remote")
    preview = out_dir / "preview-email.html"
    preview.write_text(preview_html, encoding="utf-8")
    log(f"[预览] 邮件 HTML 已写入 {preview}")
    log("\n" + "─" * 70 + "\n" + out.md + "\n" + "─" * 70)
    ctx.timer.mark("render")
    log(f"[LLM] {usage_summary()}")
    log(f"[耗时] {ctx.timer.summary()}")
    log("（dry-run：未推送、未写状态）")
    return 0


# ── 7) 推送 + 8) 记录 ─────────────────────────────────────────────────────

def deliver_digest(ctx: RunContext, sel: Selection, out: Rendered) -> bool:
    ctx.timer.mark("render")
    if not sel.picks:
        log("今日没有达标论文，推送「领域必读」日报。")
    delivered = deliver(ctx.cfg, out.subject, out.md,
                        html_body=out.email_html, inline_images=out.inline_images)
    if not delivered:
        # 邮件没发出去：不写 seen / last_run_local，让后面几个时间点的 --only-if-missed 能补发，
        # 也避免当天候选被标记为已读后永久丢失（与空日分支的处理保持一致）。
        log("[告警] 日报已生成，但邮件没发出去；不记录状态，留给后续补跑")
        return False
    ctx.timer.mark("deliver")
    if sel.picks:
        record_pushed(sel.picks, ctx.local_today)
    return True


def _mark_seen(ctx: RunContext, candidates: dict[str, dict], picks: list[dict]) -> dict:
    """所有候选记已读（没评完的除外，下次重试）。返回清理过期记录后的已读表。"""
    seen, local_today = ctx.seen, ctx.local_today
    retry_later = 0
    for paper in candidates.values():
        if (paper.get("unscored") or paper.get("deep_failed")) and paper not in picks:
            retry_later += 1
            continue
        seen[paper["id"]] = local_today
    if retry_later:
        log(f"[状态] {retry_later} 篇本次没能完成评分（LLM 失败或全文深读失败），"
            f"不标记已读，下次运行重试")
    return prune_seen(seen, 365, local_today)


def _update_resume(ctx: RunContext, candidates: dict[str, dict]) -> None:
    """没抓到的主题、大量没评完（打分成批失败或时间预算用完）时论文所在的主题：记下各自窗口的起点，
    下次从那里接着抓；抓到并评完的主题就清掉。"""
    # 零星几篇没打上分的靠平时 96 小时的窗口重试就够，不为它们拉长窗口
    unfinished = (sum(bool(p.get("unscored")) for p in candidates.values()) > 50
                  or (ctx.stats.get("deep_fail_reasons") or {}).get("budget"))
    behind = set(ctx.failed_topics)
    if unfinished:
        behind |= {t for p in candidates.values() if p.get("unscored") or p.get("deep_failed")
                   for t in p.get("topics") or []}
    resume = {name: topic_start(ctx, name).isoformat() for name in sorted(behind)}
    ctx.meta.pop("resume_topics", None)
    if resume:
        ctx.meta["resume_topics"] = resume


def rerun_without_new_picks(ctx: RunContext, sel: Selection) -> bool:
    """今天已经推送过日报，这次重跑又没有新的达标论文。"""
    return (already_ran_today(ctx.meta, ctx.local_today) and not sel.picks
            and (ctx.supplement_run or not ctx.meta.get("empty_day")))


def record_rerun_without_push(ctx: RunContext, candidates: dict[str, dict], sel: Selection) -> int:
    """当天重跑且没有新的达标论文：不推送、不改写当天的日报记录，只记已读。"""
    log(f"今天（{ctx.local_today}）已推送过日报，这次重跑没有新的达标论文，不再推送")
    seen = _mark_seen(ctx, candidates, [])
    ctx.meta["incomplete"] = ctx.incomplete
    _update_resume(ctx, candidates)
    save_state(seen, ctx.meta)
    save_venue_state(ctx, [], sel.overflow)
    save_held(ctx, sel.overflow)
    log(f"[LLM] {usage_summary()}")
    log(f"[状态] 已记录 {len(seen)} 篇")
    return 0


def record_run(ctx: RunContext, candidates: dict[str, dict], sel: Selection,
               must_read: list[dict], empty_day: bool = False) -> None:
    """记录状态：所有候选都记已读（没评完的除外，下次重试），并归档论文库、写每日记录。"""
    local_today, meta = ctx.local_today, ctx.meta
    seen = _mark_seen(ctx, candidates, sel.picks)
    meta["last_run"] = ctx.now.isoformat()
    meta["last_run_local"] = local_today
    meta["empty_day"] = empty_day
    meta["incomplete"] = ctx.incomplete
    _update_resume(ctx, candidates)
    save_state(seen, meta)
    save_venue_state(ctx, sel.picks, sel.overflow)
    save_held(ctx, sel.overflow)
    log(f"[LLM] {usage_summary()}")
    try:
        archived = archive_picks(sel.picks, local_today)
        indexed = rebuild_papers_index()
        waiting = write_backlog_page(papers_dir() / BACKLOG_PAGE)
        log(f"[论文库] 归档 {archived} 篇 · 索引共 {indexed} 篇 · 备选清单 {waiting} 篇（papers/）")
    except Exception as e:  # noqa: BLE001
        log(f"  ! 论文库归档失败：{e}")
    ctx.timer.mark("archive")
    log(f"[耗时] {ctx.timer.summary()}")
    save_digest_record(local_today, sel.picks, must_read)
    log(f"[状态] 已记录 {len(seen)} 篇")


# ── 串起来 ────────────────────────────────────────────────────────────────

def run_daily(cfg: dict, args: argparse.Namespace) -> int:
    """日报（--weekly 时为周报）主流程。返回进程退出码。"""
    ctx = prepare_run(cfg, args)
    if isinstance(ctx, int):
        return ctx
    if args.weekly:
        return run_weekly(ctx)

    if not llm_ready(cfg):
        fatal("没有填 DEEPSEEK_API_KEY，无法给论文打分")
    log(f"══ arXiv digest · {ctx.local_today} ══")
    ctx.timer = StageTimer()
    log(f"抓取窗口：{ctx.start:%Y-%m-%d %H:%M}Z → {ctx.now:%Y-%m-%d %H:%M}Z"
        f"（{ctx.lookback_hours}h），已读记录 {len(ctx.seen)} 篇")
    ctx.stats = {"fetched": 0, "unique": 0, "fresh": 0, "seen_total": 0,
                 "deep_read_total": 0, "deep_read_ok": 0}

    candidates = fetch_candidates(ctx)
    if candidates is None:
        return retry_later(ctx, f"{ctx.stats['fetch_errors']} 个主题没抓到（可能是 arXiv 限流）")
    add_paper_info(ctx, candidates)
    fresh = dedup(ctx, candidates)
    if not fresh and not ctx.supplement_run:
        return run_empty_day(ctx)

    scored = score_papers(ctx, fresh)
    if fresh and not scored:
        return retry_later(ctx, "DeepSeek 打分全部失败")
    th = thresholds(ctx)
    deep_read_sections(ctx, scored, th)
    # 正常的日子要读 20 篇左右；只剩几篇前几天读不到的（比如周日）不算故障，照常出日报
    if (ctx.stats["deep_read_total"] >= 10 and not ctx.stats["deep_read_ok"]
            and not already_ran_today(ctx.meta, ctx.local_today)):
        return retry_later(ctx, "所有论文都没读成全文")
    if not ctx.stats["deep_read_ok"] and not args.force and not ctx.supplement_run:
        # 只有几篇，而且都读不到全文（多半是前几天剩下的）：当作没有新论文，后面的时间点会再查
        return run_empty_day(ctx)
    sel = select_picks(ctx, scored + venue_section(ctx, th, candidates), th)
    # 要在选领域必读之前判断：不推送的重跑不能消耗必读轮播
    if not args.dry_run and rerun_without_new_picks(ctx, sel):
        return record_rerun_without_push(ctx, candidates, sel)
    must_read = choose_must_read(ctx)
    attach_figures(sel.picks)
    ctx.timer.mark("select")

    out = render_outputs(ctx, sel, th.min_pick, must_read)
    if args.dry_run:
        return preview_dry_run(ctx, sel, th.min_pick, must_read, out)
    if not sel.picks and not must_read:
        log("没有达标论文，也没有领域必读，本次不推送")
    elif not deliver_digest(ctx, sel, out):
        return 1
    record_run(ctx, candidates, sel, must_read)
    return 0
