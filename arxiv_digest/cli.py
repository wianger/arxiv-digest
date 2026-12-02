"""命令行入口与每日主流程"""
from __future__ import annotations

import argparse
import json
import sys
import time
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
)
from .calibration import auto_calibrate, print_calibration, save_score_history
from .core import KEYWORDS_AUTO_FILE, StageTimer, fatal, load_config, load_dotenv, log
from .delivery import deliver, notify_telegram, print_chat_ids
from .feedback import (
    collect_feedback,
    compute_feedback_weights,
    feedback_weight_for,
    suggest_topic_keywords,
    update_interests_from_feedback,
)
from .fetch import fetch_hf_daily, fetch_topic, fetch_topic_rss
from .fulltext import (
    DEEP_FAIL_LABELS,
    choose_figures,
    deep_read_candidates,
    fetch_image,
    pypdf_available,
    select_deep_read_pool,
    selection_pool,
    shrink_image,
)
from .interests import (
    MUST_READ_AUTO_FILE,
    _write_auto_items,
    generate_must_read_items,
    load_must_read_items,
    pick_must_read,
)
from .llm import USAGE, llm_ready, set_run_budget, usage_summary
from .pricing import refresh_pricing
from .prompts import _paper_section
from .regression import run_regression
from .render import render_digest, render_email_html, render_telegram
from .scoring import rank_candidates, score_heuristic, score_with_llm
from .signals import fetch_s2_signals, signal_boost
from .store import (
    StateCorruptError,
    already_ran_today,
    is_empty_day_recheck,
    load_state,
    prune_seen,
    save_state,
)
from .weekly import build_weekly_report


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="arXiv 每日精选")
    parser.add_argument("--config", default=str(core.ROOT / "config.toml"), help="配置文件路径")
    parser.add_argument("--dry-run", action="store_true", help="只抓取和打分，不推送、不写状态")
    parser.add_argument("--force", action="store_true", help="忽略已读记录")
    parser.add_argument("--no-hf", action="store_true", help="不使用 Hugging Face 热度信号")
    parser.add_argument("--no-deep-read", action="store_true",
                        help="跳过度摘要分前 N 篇的全文深读（省时间/费用）")
    parser.add_argument("--min-score", type=float, default=None,
                        help="临时覆盖达标分数线（例如 --min-score 6.0 多看几篇）")
    parser.add_argument("--get-chat-id", action="store_true",
                        help="从 bot 的最近消息里查出 chat_id（首次配置 Telegram 用）")
    parser.add_argument("--dump", default=None,
                        help="把所有候选的分数/深读结论导出为 JSON（调评分用）")
    parser.add_argument("--refresh-must-read", action="store_true",
                        help="立即用 LLM 生成一批新的领域必读条目并写回 must_read_auto.toml")
    parser.add_argument("--collect-feedback", action="store_true",
                        help="拉取 Telegram 反馈（点赞/差评/回复）并写入 state/feedback.json")
    parser.add_argument("--refresh-interests", action="store_true",
                        help="根据已有反馈立即重写 interests.md 的自动反馈区块")
    parser.add_argument("--only-if-missed", action="store_true",
                        help="补跑模式：只在本日定时任务尚未成功时运行")
    parser.add_argument("--weekly", action="store_true",
                        help="生成并发送本周周报（配合 --dry-run 可只预览）")
    parser.add_argument("--calibrate", action="store_true",
                        help="根据历史分数分布，输出不同阈值的每日篇数与建议分数线")
    parser.add_argument("--channels", default=None,
                        help="临时覆盖推送渠道（如 --channels telegram），本地测试用")
    parser.add_argument("--suggest-keywords", action="store_true",
                        help="根据点赞反馈建议可补充的 topic 关键词（不回写配置）")
    parser.add_argument("--apply-calibration", action="store_true",
                        help="立即执行一次自动校准（忽略 min_days / 间隔限制）")
    parser.add_argument("--regression", action="store_true",
                        help="运行金标准回归（检测评分 prompt/模型漂移）")
    parser.add_argument("--update-baseline", action="store_true",
                        help="回归后把当前分数写回 golden_set.json 作为新基线")
    return parser.parse_args(argv)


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


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except (AttributeError, OSError):
        pass

    args = parse_args(argv)
    load_dotenv()
    cfg = load_config(Path(args.config))
    if args.get_chat_id:
        print_chat_ids(cfg)
        return 0
    if args.channels:
        override = [c.strip() for c in str(args.channels).split(",") if c.strip()]
        cfg.setdefault("delivery", {})["channels"] = override
        log(f"[渠道] 临时覆盖为：{override}")
    if args.regression:
        return run_regression(cfg, update_baseline=args.update_baseline)
    if args.refresh_must_read:
        conf = cfg.get("must_read") or {}
        count = max(1, int(conf.get("refresh_batch", 6)))
        added = generate_must_read_items(cfg, load_must_read_items(cfg), count)
        if not added:
            log("没有拿到有效的新条目（检查 LLM key / 网络）")
            return 1
        _write_auto_items(cfg, added)
        for item in added:
            log(f"  + {item.get('title')}")
            log(f"    {item.get('url')}")
        log(f"已写入 {conf.get('auto_file') or MUST_READ_AUTO_FILE}，共 {len(added)} 条")
        return 0
    if args.collect_feedback:
        n = collect_feedback(cfg, Path(args.config))
        if Path(core.ROOT / KEYWORDS_AUTO_FILE).exists():
            log(f"[反馈] 本次新增 {n} 条；关键词自动补充已更新 {KEYWORDS_AUTO_FILE}")
        else:
            log(f"[反馈] 本次新增 {n} 条")
        return 0
    if args.refresh_interests:
        ok = update_interests_from_feedback(cfg, force=True)
        log("✓ interests.md 已更新" if ok else "没有可用反馈或更新失败")
        return 0
    if args.calibrate:
        print_calibration(cfg)
        return 0
    if args.suggest_keywords:
        hints = suggest_topic_keywords(cfg)
        if not hints:
            log("反馈还不够（需要几条点赞反馈）才能给出关键词建议")
        for topic, words in hints.items():
            log(f"[关键词建议] {topic}: {' / '.join(words)}")
        return 0
    if args.apply_calibration:
        tz = timezone(timedelta(hours=int((cfg.get("settings") or {}).get("utc_offset_hours", 8))))
        today_local = datetime.now(UTC).astimezone(tz).date().isoformat()
        applied = auto_calibrate(cfg, today_local, Path(args.config), force=True)
        if applied:
            log(f"[校准] 已应用：{applied['old']:.1f} → {applied['new']:.1f}"
                f"（当前平均 {applied['mean']:.1f} 篇/天，目标 {applied['target']:g}）")
            cfg.setdefault("settings", {})["min_pick_score"] = applied["new"]
        else:
            log("[校准] 没有满足条件的调整")
        return 0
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
        applied = auto_calibrate(cfg, local_today, Path(args.config))
        if applied:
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

    if args.weekly:
        report = build_weekly_report(cfg)
        if not report:
            log("[周报] 本周还没有每日数据，跳过")
            return 0
        subject, week_md, week_tg, week_html = report
        out_dir = core.ROOT / (settings.get("output_dir") or "output")
        out_dir.mkdir(parents=True, exist_ok=True)
        if not args.dry_run:
            (out_dir / f"weekly-{local_today}.md").write_text(week_md, encoding="utf-8")
        if args.dry_run:
            log("\n" + week_md)
            return 0
        deliver(cfg, subject, week_md, md_tg=week_tg, html_body=week_html)
        return 0

    log(f"══ arXiv digest · {local_today} ══")
    timer = StageTimer()
    log(f"抓取窗口：{start:%Y-%m-%d %H:%M}Z → {now:%Y-%m-%d %H:%M}Z"
        f"（{lookback_hours}h），已读记录 {len(seen)} 篇")

    # 1) 抓取
    topics = cfg.get("topics") or []
    if not topics:
        fatal("config.toml 里没有 [[topics]]，请先配置跟踪主题")
    stats = {"fetched": 0, "unique": 0, "fresh": 0, "scorer": "", "seen_total": 0,
             "deep_read_total": 0, "deep_read_ok": 0,
             "picked_infra": 0, "picked_ai": 0, "low_sections": []}
    candidates: dict[str, dict] = {}
    fetch_errors = 0
    for idx, topic in enumerate(topics):
        if idx:
            time.sleep(3.5)  # arXiv 礼貌间隔
        name = topic.get("name") or f"topic{idx + 1}"
        try:
            papers = fetch_topic(topic, start, now, settings)
        except Exception as e:  # noqa: BLE001
            log(f"[抓取] {name}：API 失败（{e}），尝试 RSS 回退…")
            try:
                papers = fetch_topic_rss(topic, start, now,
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

    timer.mark("fetch")
    if fetch_errors >= len(topics):
        log("[告警] 所有主题均抓取失败（可能是 arXiv 限流/网络故障），今天不生成日报")
        notify_telegram(cfg, "⚠️ arXiv digest：今天所有主题抓取失败（可能是 arXiv 限流/网络故障），没有生成日报。")
        return 1
    if fetch_errors:
        log(f"[抓取] {fetch_errors}/{len(topics)} 个主题抓取失败；其余主题正常")
    if stats["fetched"] == 0:
        # arXiv 周末/节假日不公告：这是正常情况，发一封「领域必读」日报而不是报错
        log("[抓取] 今天没有新论文（arXiv 周末/节假日不公告），发送「领域必读」日报")

    # 2) 社区热度
    if settings.get("hf_boost", True) and not args.no_hf:
        hf = fetch_hf_daily()
        log(f"[热度] Hugging Face Daily 覆盖 {len(hf)} 篇")
        for pid, paper in candidates.items():
            info = hf.get(pid)
            if info:
                paper["hf_upvotes"] = info["upvotes"]
                paper["github"] = paper.get("github") or info["github"]
        timer.mark("hf")
    stats["unique"] = len(candidates)

    # 3) 去重
    fresh = [p for p in candidates.values() if args.force or p["id"] not in seen]
    stats["fresh"] = len(fresh)
    stats["seen_total"] = len(seen)
    fresh_infra = [p for p in fresh if _paper_section(p) == "infra"]
    fresh_ai = [p for p in fresh if _paper_section(p) == "ai"]
    stats["fresh_infra"] = len(fresh_infra)
    stats["fresh_ai"] = len(fresh_ai)
    log(f"[去重] 候选 {len(candidates)} 篇 → 新论文 {len(fresh)} 篇"
        f"（AI Infra {len(fresh_infra)} · AI 前沿 {len(fresh_ai)}）")

    if not fresh:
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
        min_pick = float(args.min_score if args.min_score is not None
                         else settings.get("min_pick_score", 7.0))
        must_read = pick_must_read(cfg, meta, local_today)
        if must_read:
            log(f"[必读] 今日领域必读：{must_read[0].get('title', '')[:70]}")
        stats["picked"] = 0
        stats["min_pick"] = min_pick
        stats["empty_day"] = True
        subject, md = render_digest(None, [], stats, cfg, local_today,
                                    min_pick=min_pick, must_read=must_read)
        tg_messages = render_telegram(None, [], stats, local_today, min_pick,
                                      must_read=must_read)
        email_html = render_email_html(None, [], stats, cfg, local_today,
                                       min_pick, must_read=must_read)
        timer.mark("render")
        if args.dry_run:
            log("\n" + "─" * 70 + "\n" + md + "\n" + "─" * 70)
            for i, msg in enumerate(tg_messages, 1):
                log(f"\n【Telegram 消息 {i}/{len(tg_messages)}】\n{msg['text']}\n"
                    + "─" * 70)
            log(f"[LLM] {usage_summary(cfg)}")
            log(f"[耗时] {timer.summary()}")
            log("（dry-run：未推送、未写状态）")
            return 0
        out_dir = core.ROOT / (settings.get("output_dir") or "output")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{local_today}.md").write_text(md, encoding="utf-8")
        log(f"[归档] {out_dir / (local_today + '.md')}")
        if delivery.get("send_when_empty", True) and must_read:
            if not deliver(cfg, subject, md, md_tg=tg_messages, html_body=email_html):
                notify_telegram(cfg, "⚠️ arXiv digest：今日「领域必读」日报推送失败。")
                return 1
        timer.mark("deliver")
        meta["last_run_local"] = local_today
        meta["last_run"] = now.isoformat()
        meta["empty_day"] = True
        save_state(cfg, seen, meta)
        log(f"[LLM] {usage_summary(cfg)}")
        timer.mark("archive")
        stats["timings"] = timer.snapshot()
        log(f"[耗时] {timer.summary()}")
        save_digest_record(cfg, local_today, [], stats, must_read)
        save_score_history(cfg, local_today, [], min_pick, [])
        return 0

    # 4) 打分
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
    timer.mark("score")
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

    # 4.5) 全文深读：AI Infra / AI 前沿各自独立选池、独立阈值、独立深读
    min_pick = float(args.min_score if args.min_score is not None
                     else settings.get("min_pick_score", 7.0))
    ai_conf = cfg.get("ai") or {}
    ai_enabled = bool(ai_conf.get("enabled", True))
    ai_min_pick = float(ai_conf.get("min_pick_score", min_pick))
    if not ai_enabled:
        fresh_ai = []
    stats["min_pick"] = min_pick
    stats["ai_min_pick"] = ai_min_pick
    deep_cfg = cfg.get("deep_read") or {}
    deep_enabled = bool(use_llm and deep_cfg.get("enabled", True) and not args.no_deep_read)
    if not deep_enabled:
        log("[深读] 未启用（无 LLM key / deep_read.enabled=false / --no-deep-read）："
            "必须读完全文才能入选，今天不会有论文入选，只推送「领域必读」")
    if deep_enabled:
        if not pypdf_available():
            log("[深读] 未安装 pypdf：官方 HTML 和 ar5iv 都取不到时无法用 PDF 回退"
                "（pip install pypdf）")
        shortlist_n = max(1, int(deep_cfg.get("top_n", 12)))
        band = float(deep_cfg.get("boundary_band", 0.4))
        extra = max(0, int(deep_cfg.get("boundary_extra", 4)))
        deep_total = deep_ok = 0
        for section, group, threshold in (("infra", fresh_infra, min_pick),
                                          ("ai", fresh_ai, ai_min_pick)):
            if not group:
                continue
            if section == "ai":
                n = max(1, int(ai_conf.get("deep_read_top_n", 8)))
                b = float(ai_conf.get("boundary_band", band))
                e = max(0, int(ai_conf.get("boundary_extra", 3)))
            else:
                n, b, e = shortlist_n, band, extra
            shortlist = select_deep_read_pool(group, n, threshold, b, e)
            deep_total += len(shortlist)
            if shortlist:
                label = "AI 前沿" if section == "ai" else "AI Infra"
                log(f"[深读·{label}] 读全文 {len(shortlist)} 篇"
                    f"（摘要前 {n} 名 + 阈值 {threshold}±{b} 边界复评）…")
                ok = deep_read_candidates(cfg, shortlist, section, today=local_today,
                                          save_cache=not args.dry_run, stats=stats)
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
    timer.mark("deep")

    # 4.6) 多源信号 + 反馈权重（可解释的小幅加分）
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
    timer.mark("signals")

    # 5) 排序 + 选片：AI Infra / AI 前沿各自独立阈值、独立上限、独立 fallback
    topic_names = {t.get("name") or f"topic{i + 1}" for i, t in enumerate(topics)}
    for paper in fresh:
        if paper.get("pick_topic") not in topic_names:
            paper["pick_topic"] = (paper.get("topics") or [""])[0]

    def pick_section(section: str, threshold: float,
                     max_n: int) -> tuple[list[dict], bool]:
        group = [p for p in fresh if _paper_section(p) == section]
        if not group:
            return [], False
        ranked_group = rank_candidates(group, cfg, meta)
        pooled_group = selection_pool(ranked_group)
        eligible_group = [p for p in pooled_group
                          if not recently_pushed(cfg, p["id"], local_today)]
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
        "infra", min_pick, int(settings.get("max_daily_picks", 0) or 0))
    ai_picks: list[dict] = []
    ai_low = False
    if ai_enabled:
        ai_picks, ai_low = pick_section(
            "ai", ai_min_pick, int(ai_conf.get("max_daily_picks", 3) or 0))
    picks = infra_picks + ai_picks
    primary = picks[0] if picks else None
    rest = picks[1:]
    low_sections = [s for s, flag in (("infra", infra_low), ("ai", ai_low)) if flag]
    low_score = bool(low_sections)
    stats["picked"] = len(picks)
    stats["picked_infra"] = len(infra_picks)
    stats["picked_ai"] = len(ai_picks)
    stats["low_sections"] = low_sections
    stats["low_score"] = low_score
    stats["deep_only"] = any(p.get("deep") for p in picks)
    if picks:
        log(f"[选片] AI Infra {len(infra_picks)} 篇（阈值 {min_pick}） · "
            f"AI 前沿 {len(ai_picks)} 篇（阈值 {ai_min_pick}）")
    must_read = [] if recheck_run else pick_must_read(cfg, meta, local_today)
    if must_read:
        log(f"[必读] 今日领域必读：{must_read[0].get('title', '')[:70]}")

    # 5.5) 给入选论文挑一张架构/概览图（邮件内嵌）
    fig_conf = cfg.get("email") or {}
    if fig_conf.get("figures", True) and picks:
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

    timer.mark("select")
    if args.dump:
        dump_path = Path(args.dump)
        dump_path.parent.mkdir(parents=True, exist_ok=True)
        dump_path.write_text(json.dumps([{
            "id": p["id"], "title": p["title"], "score": p["score"],
            "topic": p.get("pick_topic"), "why": p.get("pick_why"),
            "deep": p.get("deep"), "published": p.get("published"), "url": p["url"],
        } for p in sorted(fresh, key=lambda x: x["score"], reverse=True)],
            ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"[debug] 候选评分已写入 {dump_path}")

    # 6) 渲染 + 落地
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
        for p in picks if p.get("figure")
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
            log(f"入选 {len(picks)} 篇（今日无达标论文，补推最高分；"
                f"阈值 {min_pick} 分；每篇都有全文深读）")
        else:
            log(f"达标 {len(picks)} 篇（阈值 {min_pick} 分，不设上限；每篇都有全文深读）")
    if low_score:
        log(f"[说明] 今日最高分 {primary['score']}，未达 {min_pick} 分线；"
            f"推送这 1 篇并在日报里说明")

    if not args.dry_run:
        out_dir = core.ROOT / (settings.get("output_dir") or "output")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{local_today}.md").write_text(md, encoding="utf-8")
        last_html = render_email_html(primary, rest, stats, cfg, local_today, min_pick,
                                      low_score=low_score, must_read=must_read,
                                      figure_mode="remote")
        (out_dir / "last-email.html").write_text(last_html, encoding="utf-8")
        log(f"[归档] {out_dir / (local_today + '.md')}")

    # 7) 推送
    if args.dry_run:
        out_dir = core.ROOT / (settings.get("output_dir") or "output")
        out_dir.mkdir(parents=True, exist_ok=True)
        preview_html = render_email_html(primary, rest, stats, cfg, local_today,
                                         min_pick, low_score=low_score,
                                         must_read=must_read, figure_mode="remote")
        preview = out_dir / "preview-email.html"
        preview.write_text(preview_html, encoding="utf-8")
        log(f"[预览] 邮件 HTML 已写入 {preview}")
        log("\n" + "─" * 70 + "\n" + md + "\n" + "─" * 70)
        for i, msg in enumerate(tg_messages, 1):
            body = msg.get("text") if isinstance(msg, dict) else str(msg)
            photo = msg.get("photo") if isinstance(msg, dict) else None
            flag = "（带图卡片）" if photo else ""
            log(f"\n【Telegram 消息 {i}/{len(tg_messages)}】{flag}\n{body}\n" + "─" * 70)
        timer.mark("render")
        log(f"[LLM] {usage_summary(cfg)}")
        log(f"[耗时] {timer.summary()}")
        log("（dry-run：未推送、未写状态）")
        return 0
    timer.mark("render")
    if not picks:
        log("今日没有达标论文，推送「领域必读」日报。")
    delivered = deliver(cfg, subject, md, md_tg=tg_messages, html_body=email_html,
                        tg_paper_meta=tg_paper_meta, inline_images=inline_images)
    if not delivered:
        # 推送全部失败：不写 seen / last_run_local，让 10:30 / 12:30 的 --only-if-missed 能补发，
        # 也避免当天候选被标记为已读后永久丢失（与空日分支的处理保持一致）。
        log("[告警] 日报已生成，但所有推送渠道均失败；不记录状态，留给后续补跑")
        notify_telegram(
            cfg, "⚠️ arXiv digest：日报已生成，但所有推送渠道都失败了，请检查 Actions 日志。")
        return 1
    timer.mark("deliver")
    if picks:
        record_pushed(cfg, picks, local_today)

    # 8) 记录状态：所有候选都记，避免明天重复评分
    retry_later = 0
    for paper in candidates.values():
        if (paper.get("score_fallback") or paper.get("deep_failed")) and paper not in picks:
            retry_later += 1
            continue
        seen[paper["id"]] = local_today
    if retry_later:
        log(f"[状态] {retry_later} 篇本次没能完成评分（LLM 失败或全文深读失败），"
            f"不标记已读，下次运行重试")
    seen = prune_seen(seen, int(settings.get("seen_retention_days", 120)), local_today)
    meta["last_primary_topic"] = primary.get("pick_topic") if primary else meta.get("last_primary_topic")
    meta["last_run"] = now.isoformat()
    meta["last_run_local"] = local_today
    meta["empty_day"] = False
    save_state(cfg, seen, meta)
    log(f"[LLM] {usage_summary(cfg)}")
    if not args.dry_run:
        try:
            archived = archive_picks(cfg, picks, local_today)
            indexed = rebuild_papers_index(cfg)
            log(f"[论文库] 归档 {archived} 篇 · 索引共 {indexed} 篇（papers/）")
        except Exception as e:  # noqa: BLE001
            log(f"  ! 论文库归档失败：{e}")
    timer.mark("archive")
    stats["timings"] = timer.snapshot()
    log(f"[耗时] {timer.summary()}")
    save_digest_record(cfg, local_today, picks, stats, must_read)
    save_score_history(cfg, local_today, fresh_infra, min_pick, infra_picks)
    log(f"[状态] 已记录 {len(seen)} 篇")
    return 0
