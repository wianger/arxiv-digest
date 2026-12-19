"""专题：临时跟踪 AI Infra / AI 前沿里的某个细分方向（例如 KV cache），达标的论文单独发一封邮件。

和日报完全分开：抓取窗口、已读、已推送、顺延和会议论文队列都记在 state/focus.json，
精读缓存在 state/focus_deep_cache.json（日报不碰这两个文件，两边可以同时运行）；不进周报、不归档 papers/、不写 digests.json / pushed.json。打分、深读、配图、渲染复用日报的各阶段，
只是提示词的兴趣画像后面多一段专题说明（RunContext.extra_interests）。
日报已经精读过的论文沿用日报的分项（只重评专题归属与方向契合，见 fulltext.focus_from_daily），
两边同一篇论文的机制 / 实验 / 新意分一致。
"""
from __future__ import annotations

import argparse
import copy
from datetime import UTC, date, datetime, timedelta

from .context import RunContext, Selection, Thresholds
from .core import StageTimer, fatal, local_date, log
from .delivery import deliver, notify
from .fetch import fetch_topic
from .fulltext import cacheable_figures, reusable_daily_ids, selection_pool
from .llm import USAGE, llm_ready, set_run_budget, usage_summary
from .pipeline import _mark_seen, add_paper_info, compute_lookback_hours, dedup, render_outputs
from .scoring import rank_candidates
from .stages import HOLD_DAYS, attach_figures, deep_read_sections, log_venue_stats, score_papers
from .store import StateCorruptError, load_doc, save_doc
from .venues import mark_picked, norm_title, process_venues, slim_state

MIN_SCORE = 8.0
MAX_PICKS = 3               # 每封最多几篇，超出的顺延到第二天重新排名
FIRST_LOOKBACK_HOURS = 720  # 专题第一次运行往回看 30 天
DEEP_BAND = 0.5             # 摘要分达到 MIN_SCORE - DEEP_BAND 的都读全文
DEEP_MAX = 30               # 每次最多读几篇；超出的不记已读、算没评完，下次接着读
KEEP_DAYS = 30              # 专题过期这么多天后清掉它的状态


def focus_interests(focus: dict) -> str:
    """追加到兴趣画像后面的专题说明。"""
    return (f"本次只为专题「{focus['name']}」挑论文。这个细分方向关注：{str(focus['interests']).strip()}\n"
            "不属于这个细分方向的论文（哪怕本身质量很高）一律 ≤5 分。")


def run_focus(cfg: dict, args: argparse.Namespace) -> int:
    """所有进行中的专题各跑一遍。返回进程退出码：有专题失败时为 1（Actions 里能看到）。"""
    now = datetime.now(UTC)
    today = local_date(now).isoformat()
    focuses = {str(f["name"]): f for f in cfg.get("focus") or []}
    cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_DAYS)).isoformat()
    try:
        doc = load_doc("focus")
    except StateCorruptError as e:  # 当成空状态的话会从头回溯 30 天、重复推送已经发过的论文
        log(f"[告警] {e}；专题本次不运行，请手动修复后重跑")
        notify(cfg, f"{e}。专题已停止运行，请检查 state/focus.json。")
        return 1
    # 配置里删掉的、过期超过 KEEP_DAYS 天的专题，状态一并清掉
    topics = {name: st for name, st in doc["topics"].items()
              if name in focuses and str(focuses[name]["until"]) >= cutoff}
    active = [f for f in focuses.values() if today <= str(f["until"])]
    if not active:
        log("[专题] 没有进行中的专题，跳过")
        if topics != doc["topics"] and not args.dry_run:
            save_doc("focus", {**doc, "topics": topics})
        return 0
    if not llm_ready(cfg):
        fatal("没有填 DEEPSEEK_API_KEY，无法给论文打分")
    set_run_budget(25)  # 和日报一样，要明显小于 focus.yml 的 timeout-minutes（35）
    USAGE.reset()
    failed = 0
    for focus in active:
        name = str(focus["name"])
        last_run = (topics.get(name) or {}).get("last_run")
        if last_run and local_date(datetime.fromisoformat(last_run)).isoformat() == today and not args.dry_run:
            log(f"[专题] {name}：今天已经完整跑过，跳过（避免重复推送）")
            continue
        state = run_one(cfg, args, focus, copy.deepcopy(topics.get(name) or {}), now, today)
        if state is None:
            failed += 1
        elif not args.dry_run:
            topics[name] = state
            save_doc("focus", {**doc, "topics": topics})  # 每个专题跑完就存，后面的超时被杀也不会重复推
    log(f"[LLM] {usage_summary()}")
    if args.dry_run:
        log("（dry-run：未推送、未写状态）")
    return 1 if failed else 0


def run_one(cfg: dict, args: argparse.Namespace, focus: dict, st: dict,
            now: datetime, today: str) -> dict | None:
    """跑一个专题，返回更新后的状态；抓取失败或邮件没发出去时返回 None（不记录状态，明天重试）。"""
    name, section = str(focus["name"]), str(focus["section"])
    hours = compute_lookback_hours(st["last_run"], now) if st.get("last_run") else FIRST_LOOKBACK_HOURS
    if st.get("resume_from"):  # 上次没评完：从那次的起点接着抓（最多 30 天）
        since = (now - datetime.fromisoformat(st["resume_from"])).total_seconds() / 3600
        hours = min(FIRST_LOOKBACK_HOURS, max(hours, int(since) + 1))
    ctx = RunContext(cfg=cfg, args=args, now=now, local_today=today,
                     seen=st.setdefault("seen", {}), meta={}, start=now - timedelta(hours=hours),
                     lookback_hours=hours, recheck_run=False, timer=StageTimer(),
                     extra_interests=focus_interests(focus))
    ctx.stats = {"ai_min_pick": MIN_SCORE}
    log(f"══ arXiv 专题 · {name} · {today} ══")
    log(f"抓取窗口：{ctx.start:%Y-%m-%d %H:%M}Z → {now:%Y-%m-%d %H:%M}Z（{hours}h），已读记录 {len(ctx.seen)} 篇")

    # 分类用同一分区日报主题的并集，关键词用专题自己的
    cats = [c for t in cfg.get("topics") or [] if str(t.get("section") or "infra") == section
            for c in t.get("arxiv_categories") or []] + list(focus.get("arxiv_categories") or [])
    try:
        papers = fetch_topic({"name": name, "arxiv_categories": list(dict.fromkeys(cats)),
                              "keywords": focus["keywords"]}, ctx.start, now)
    except Exception as e:  # noqa: BLE001
        log(f"[专题] {name}：抓取失败（{e}），今天先跳过，不记录状态")
        return None
    log(f"[抓取] {name}：{len(papers)} 篇")
    ctx.timer.mark("fetch")
    ctx.stats["fetched"] = len(papers)
    candidates = {p["id"]: {**p, "section": section, "topics": [name]} for p in papers}
    add_paper_info(ctx, candidates)
    scored = score_papers(ctx, dedup(ctx, candidates))
    # 专题窄，名额不按日报的“摘要前几名”：摘要分够得上的都读全文。
    # 日报已经精读过的沿用日报的结果（只重评专题归属与契合度），不占名额
    eligible = sorted((p for p in scored if p["score"] >= MIN_SCORE - DEEP_BAND),
                      key=lambda p: (-p["score"], p["id"]))
    reuse = reusable_daily_ids(cfg, eligible, section)
    fresh = [p for p in eligible if p["id"] not in reuse]
    for paper in fresh[DEEP_MAX:]:
        paper["unscored"] = True
    quota = {p["id"] for p in fresh[:DEEP_MAX]}
    to_read = [p for p in eligible if p["id"] in reuse or p["id"] in quota]
    deep_read_sections(ctx, to_read, Thresholds(MIN_SCORE, MIN_SCORE),
                       pool={section: (len(to_read), 0)})

    pushed = st.setdefault("pushed", {})
    hold_cutoff = (date.fromisoformat(today) - timedelta(days=HOLD_DAYS)).isoformat()
    # 和日报一样：顺延最多 HOLD_DAYS 天；当天刚顺延的不算（同日重跑不会多推）；--force 重抓到的不重复
    scored_ids = {p["id"] for p in scored}
    held = [p for p in (st.get("held") or {}).values()
            if hold_cutoff <= p["held_on"] < today and p["id"] not in scored_ids]
    pushed_titles = {norm_title(v["title"]) for v in pushed.values()}
    ranked = selection_pool(rank_candidates(scored + held + focus_venues(ctx, focus, st, candidates)))
    qualified = [p for p in ranked
                 if p["score"] >= MIN_SCORE and p["id"] not in pushed and norm_title(p["title"]) not in pushed_titles]
    # 一天最多一封：今天已经发过（上次没评完、这次接着评），新达标的全部顺延，明天和新论文一起排名
    sent_today = any(v.get("date") == today for v in pushed.values())
    sel = (Selection(picks=[], overflow=qualified) if sent_today
           else Selection(picks=qualified[:MAX_PICKS], overflow=qualified[MAX_PICKS:]))

    if sent_today:
        log(f"[专题] {name}：今天已经发过邮件，新达标的 {len(qualified)} 篇顺延到明天")
    elif not sel.picks:
        log(f"[专题] {name}：没有达到 {MIN_SCORE} 分的论文，今天不发邮件")
    else:
        log(f"[选片] {name}：入选 {len(sel.picks)} 篇（阈值 {MIN_SCORE}） · 顺延 {len(sel.overflow)} 篇")
        attach_figures(sel.picks)
        out = render_outputs(ctx, sel, MIN_SCORE, [], title=f"arXiv 专题 · {name}")
        subject = f"arXiv 专题 · {name} · {today}"
        if args.dry_run:
            log("\n" + "─" * 70 + f"\n{subject}\n\n" + out.md + "\n" + "─" * 70)
        elif not deliver(cfg, subject, out.md, html_body=out.email_html, inline_images=out.inline_images):
            log(f"[告警] 专题「{name}」的邮件没发出去；不记录状态，明天重试")
            return None

    # 记录：和日报一样，达标但超出篇数的也记已读（不会被当新论文重新打分），带着全文分留在 held 里，
    # 之后几天和新论文一起排名，最多 HOLD_DAYS 天（会议论文留在会议队列里）
    st["seen"] = _mark_seen(ctx, candidates, sel.picks)
    for paper in sel.picks:
        st["seen"][paper["id"]] = today
        pushed[paper["id"]] = {"date": today, "title": paper["title"]}
    # 顺延队列：今天没参加排名的（当天刚顺延的）原样保留，再加上今天超出篇数的；推送了的、过期的去掉
    picked = {p["id"] for p in sel.picks}
    kept = {pid: p for pid, p in (st.get("held") or {}).items()
            if p["held_on"] == today and pid not in picked}
    st["held"] = {**kept, **{p["id"]: {**p, "figures": cacheable_figures(p.get("figures") or []),
                                       "held_on": p.get("held_on") or today}
                             for p in sel.overflow if p.get("source") != "venue"}}
    if "venues" in st:
        mark_picked(st["venues"], sel.picks, today)
        st["venues"] = slim_state(st["venues"])
    # 没评完（摘要打分失败、超出精读名额、精读时时间预算用完）：记下这次的起点，下次从那里接着抓，
    # 已经评过的有已读记录，不会重复花钱。精读时模型出错的只是不记已读、下次窗口里再试，不挡住窗口
    # （否则一篇模型总是处理不了的论文会让专题永远“没评完”）
    if any(p.get("unscored") for p in candidates.values()) or (ctx.stats.get("deep_fail_reasons") or {}).get("budget"):
        st.setdefault("resume_from", ctx.start.isoformat())
        log(f"[专题] {name}：今天没有评完，下次从 {st['resume_from'][:16]}Z 接着抓")
    else:
        st.pop("resume_from", None)
        st["last_run"] = now.isoformat()
    log(f"[耗时] {ctx.timer.summary()}")
    return st


def focus_venues(ctx: RunContext, focus: dict, st: dict, candidates: dict[str, dict]) -> list[dict]:
    """会议论文：专题自己的队列（第一次运行抓全部论文集，之后每 recheck_days 天重抓），按专题关键词初筛。"""
    conf = ctx.cfg.get("venues") or {}
    if not conf.get("enabled") or not conf.get("sources"):
        return []
    section, today = str(focus["section"]), ctx.local_today
    # 只换掉主题和来源的分区 / 初筛方式，process_venues 就按专题关键词初筛、按专题分区打分
    vcfg = {**ctx.cfg,
            "topics": [{"name": focus["name"], "section": section, "keywords": focus["keywords"]}],
            "venues": {**conf, "sources": [{**s, "section": section, "filter": "keywords"}
                                           for s in conf["sources"]]}}
    vstate = copy.deepcopy(st.get("venues") or {})
    pushed = st.get("pushed") or {}
    try:
        picks, vstats = process_venues(
            vcfg, vstate, today, {section: MIN_SCORE}, save_cache=not ctx.args.dry_run,
            is_pushed=lambda pid: pid in pushed,
            is_known=lambda pid: pid in ctx.seen or pid in candidates,
            extra_interests=ctx.extra_interests)
    except Exception as e:  # noqa: BLE001  会议论文是附加内容，失败不影响 arXiv 部分
        log(f"[会议] 处理失败（{e}），先跳过")
        return []
    st["venues"] = vstate
    for warning in vstats.pop("warnings", []):
        log(f"[会议] ⚠️ {warning}")
    log_venue_stats(vstats)
    for paper in picks:
        paper["pick_topic"] = paper.get("pick_topic") or str(focus["name"])
    ctx.timer.mark("venues")
    return picks
