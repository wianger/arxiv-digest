#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""arXiv 每日精选 —— 抓取 → 去重 → LLM 打分 → 主推 1 篇 + 备选 N 篇 → 推送

只用 Python 标准库，无第三方依赖。
用法：
    python daily.py --dry-run          # 只抓取 + 打分 + 打印，不推送、不写状态
    python daily.py                    # 正式运行：推送并记录已读
    python daily.py --force            # 忽略"已读"记录，重新评估今天的候选
    python daily.py --no-hf            # 不请求 Hugging Face 热度信号

实现位于 arxiv_digest/ 包；本文件保留为命令行入口，并重新导出全部名字，
便于 tools/ 脚本和测试沿用 daily.xxx 的写法。
"""
# ruff: noqa: F401

from arxiv_digest import core
from arxiv_digest import store
from arxiv_digest import fetch
from arxiv_digest import llm
from arxiv_digest import interests
from arxiv_digest import prompts
from arxiv_digest import feedback
from arxiv_digest import signals
from arxiv_digest import calibration
from arxiv_digest import archive
from arxiv_digest import weekly
from arxiv_digest import regression
from arxiv_digest import fulltext
from arxiv_digest import scoring
from arxiv_digest import render
from arxiv_digest import delivery
from arxiv_digest import cli
from arxiv_digest.core import (  # noqa: E402
    ARXIV,
    ARXIV_API,
    ATOM,
    DELIVERY_RETRIES,
    HF_DAILY_API,
    KEYWORDS_AUTO_FILE,
    ROOT,
    _UTC_OFFSET_HOURS,
    _expand_env,
    _merge_extra_keywords,
    clean,
    fatal,
    http_get,
    http_json,
    http_post_json,
    load_config,
    load_dotenv,
    local_date,
    log,
)
from arxiv_digest.store import (  # noqa: E402
    STATE_DOCS,
    StateDoc,
    load_doc,
    save_doc,
    state_path,
    StateCorruptError,
    _atomic_write_text,
    _load_json,
    _read_json_file,
    _save_json,
    _state_dir,
    already_ran_today,
    is_empty_day_recheck,
    load_state,
    prune_seen,
    save_state,
)
from arxiv_digest.fetch import (  # noqa: E402
    _keyword_match,
    build_query,
    fetch_hf_daily,
    fetch_topic,
    fetch_topic_rss,
    parse_dt,
    parse_feed,
    parse_rss_date,
)
from arxiv_digest.llm import (  # noqa: E402
    LLMUsage,
    USAGE,
    _LLM_BUSY_HTTP,
    _retry_wait,
    estimate_cost,
    llm_json,
    usage_summary,
    BudgetExceeded,
    _LLM_FATAL_HTTP,
    _RUN_DEADLINE,
    _llm_once,
    budget_left,
    llm_chat,
    llm_ready,
    set_run_budget,
)
from arxiv_digest.interests import (  # noqa: E402
    MUST_READ_AUTO_FILE,
    MUST_READ_PROMPT,
    _TITLE_STOPWORDS,
    _interests_for,
    _is_topic_duplicate,
    _must_read_conf,
    _must_read_paths,
    _refresh_must_read,
    _title_tokens,
    _url_alive,
    _write_auto_items,
    generate_must_read_items,
    load_interests,
    load_interests_ai,
    load_must_read_items,
    pick_must_read,
)
from arxiv_digest.prompts import (  # noqa: E402
    DEEP_READ_PROMPT,
    DEEP_READ_PROMPT_AI,
    PAPER_DATA_GUARD,
    SYSTEM_PROMPT,
    SYSTEM_PROMPT_AI,
    _deep_prompt,
    _fill_prompt,
    _paper_section,
    _system_prompt,
    wrap_paper_data,
)
from arxiv_digest.feedback import (  # noqa: E402
    FB_COMMANDS,
    FB_NEGATIVE,
    FB_POSITIVE,
    FEEDBACK_ISSUE_TRUSTED,
    INTERESTS_AUTO_BEGIN,
    INTERESTS_AUTO_END,
    ISSUE_ACTIONS,
    _emoji_polarity,
    _is_allowed_chat,
    _replace_auto_block,
    _retract_reaction,
    _write_keywords_auto,
    apply_keyword_suggestions,
    build_profile_suggestions,
    collect_feedback,
    collect_issue_feedback,
    compute_feedback_weights,
    feedback_issue_url,
    feedback_prompt_block,
    feedback_weight_for,
    load_feedback,
    merge_keyword_hints,
    parse_feedback_issue,
    parse_feedback_message,
    reaction_changes,
    save_tg_messages,
    suggest_topic_keywords,
    update_interests_from_feedback,
)
from arxiv_digest.signals import (  # noqa: E402
    VENUE_ALIASES,
    _VENUE_CONTEXT,
    fetch_s2_signals,
    load_s2_cache,
    signal_boost,
    venue_signal,
)
from arxiv_digest.calibration import (  # noqa: E402
    _calibration_target,
    _write_min_pick_score,
    auto_calibrate,
    choose_new_threshold,
    compute_calibration,
    feedback_threshold_bias,
    mean_pick_count,
    print_calibration,
    recommend_threshold,
    save_score_history,
)
from arxiv_digest.archive import (  # noqa: E402
    _digest_md_paper_blocks,
    _figure_bytes_for,
    _paper_page_markdown,
    archive_picks,
    fetch_arxiv_figures,
    load_pushed,
    paper_figure_url,
    papers_dir,
    parse_digest_md_papers,
    parse_paper_page,
    rebuild_papers_index,
    recently_pushed,
    record_pushed,
    save_digest_record,
)
from arxiv_digest.weekly import (  # noqa: E402
    weekly_llm_usage,
    _WEEKLY_PICK_RE,
    _weekly_blocks,
    build_weekly_report,
    render_weekly_html,
    weekly_self_check,
)
from arxiv_digest.regression import (  # noqa: E402
    GOLDEN_FILE,
    _golden_paper_score,
    _prompt_hash,
    load_golden_set,
    regression_drift,
    regression_violations,
    run_regression,
)
from arxiv_digest.fulltext import (  # noqa: E402
    RateLimiter,
    _deep_read_one,
    _FIGURE_HINTS,
    _HTMLText,
    _HTML_BREAK,
    _HTML_SKIP,
    _int_attr,
    _mark_deep_failed,
    _num_attr,
    choose_figure,
    choose_figures,
    deep_read_candidates,
    extract_figures,
    fetch_fulltext,
    fetch_image,
    fetch_pdf_text,
    figure_score,
    html_to_text,
    image_dimensions,
    parse_deep,
    select_deep_read_pool,
    selection_pool,
    shrink_image,
    smart_excerpt,
)
from arxiv_digest.scoring import (  # noqa: E402
    parse_picks,
    rank_candidates,
    score_heuristic,
    score_with_llm,
)
from arxiv_digest.render import (  # noqa: E402
    EMAIL_THEME,
    LINK_ALLOWED_HOSTS,
    SECTION_INFO,
    _CIRCLED,
    _EMAIL_DARK_CSS,
    _EMAIL_FONT,
    _EMAIL_MONO,
    _WEEKDAYS,
    _date_label,
    _inline_html,
    _safe_link_url,
    _section_emoji,
    _section_groups,
    _section_name,
    _tg_cap,
    _tg_hashtags,
    authors_str,
    join_with_limit,
    md_to_html,
    md_to_plain,
    render_digest,
    render_email_html,
    render_telegram,
)
from arxiv_digest.delivery import (  # noqa: E402
    CHANNELS,
    _need,
    _with_retry,
    deliver,
    notify_telegram,
    print_chat_ids,
    send_dingtalk,
    send_feishu,
    send_pushplus,
    send_serverchan,
    send_smtp,
    send_telegram,
    send_wecom,
    truncate_bytes,
)
from arxiv_digest.cli import (  # noqa: E402
    compute_lookback_hours,
    main,
    parse_args,
)


if __name__ == "__main__":
    raise SystemExit(main())
