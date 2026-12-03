"""config.toml 校验：类型不对、取值不合法 → 错误（启动即退出）；不认识的字段 → 警告（附最接近的字段名）。

没写的字段用代码里的默认值，所以这里只检查写了的字段。新增配置项时把它加进 SCHEMA。
"""
from __future__ import annotations

import difflib

from .venues import KINDS as VENUE_KINDS

NUM = (int, float)

# 每个字段的取值类型；dict 表示子表；"*" 表示允许任意字段（如 topics 以外的自由子表）
SCHEMA: dict = {
    "settings": {
        "language": str, "utc_offset_hours": int, "lookback_hours": int,
        "weekend_lookback_hours": int, "max_results_per_topic": int,
        "max_pages_per_topic": int, "min_pick_score": NUM, "max_daily_picks": int,
        "fallback_to_best": bool, "run_budget_minutes": NUM, "seen_retention_days": int,
        "rss_include_replace": bool, "push_dedup_days": int, "hf_boost": bool,
        "topic_diversity_gap": NUM, "contact_email": str, "state_file": str,
        "output_dir": str, "interests_file": str, "calibration_target_per_day": NUM,
        "arxiv_timeout_seconds": NUM,
    },
    "ai": {
        "enabled": bool, "min_pick_score": NUM, "max_daily_picks": int,
        "deep_read_top_n": int, "boundary_band": NUM, "boundary_extra": int,
        "interests_file": str,
    },
    "llm": {
        "provider": str, "base_url": str, "model": str, "api_key": str, "batch_size": int,
        "abstract_chars": int, "timeout_seconds": NUM, "retries": int,
        "retry_backoff_seconds": NUM, "max_consecutive_batch_failures": int,
        "concurrency": int, "thinking": str, "reasoning_effort": str,
        "json_repair_attempts": int,
        "pricing": {"enabled": bool, "source": str, "holidays_source": str},
    },
    "deep_read": {
        "enabled": bool, "top_n": int, "boundary_band": NUM, "boundary_extra": int,
        "max_chars": int, "timeout_seconds": NUM, "concurrency": int,
        "fetch_interval_seconds": NUM, "cache": bool, "cache_days": int, "thinking": str,
        "reasoning_effort": str, "thinking_max_tokens": int, "jump_warn": NUM,
        "min_budget_seconds": NUM, "blind_authors": bool, "revote_runs": int,
        "revote_band": NUM, "revote_temperature": NUM,
    },
    "must_read": {
        "enabled": bool, "per_digest": int, "file": str, "auto_file": str,
        "refresh_mode": str, "refresh_batch": int, "refresh_daily_count": int,
    },
    "feedback": {
        "enabled": bool, "ack": bool, "update_interests": bool,
        "min_feedback_for_summary": int, "lookback_days": int, "repo": str,
        "weight_learning": bool, "min_feedback_for_weights": int,
        "max_topic_weight": NUM, "max_tag_weight": NUM, "auto_profile": bool,
        "auto_keywords_max_per_topic": int, "classify_notes": bool, "calibration_min_count": int,
    },
    "signals": {
        "venue_boost": bool, "s2_enabled": bool, "s2_timeout_seconds": NUM,
        "max_total_boost": NUM,
    },
    "weekly": {"enabled": bool, "lookback_days": int},
    "venues": {
        "enabled": bool, "recheck_days": int, "years_back": int, "max_score_per_day": int,
        "deep_read_top_n": int, "shortlist_band": NUM, "max_picks": int, "retry_days": int,
        "max_attempts": int, "done_retention_days": int, "fetch_interval_seconds": NUM,
        "min_budget_seconds": NUM, "sources": list, "queue_days": int,
        "title_lookups_per_day": int, "empty_day_factor": int,
    },
    "email": {
        "figures": bool, "max_figures": int, "max_image_bytes": int,
        "min_figure_width": int, "min_figure_height": int, "max_figure_width": int,
        "jpeg_quality": int,
    },
    "calibration": {
        "auto": bool, "window_days": int, "min_days": int, "target_per_day": NUM,
        "tolerance": NUM, "hysteresis": NUM, "max_step": NUM, "min_threshold": NUM,
        "max_threshold": NUM, "min_interval_days": int, "notify": bool,
        "feedback_max_bias": NUM,
    },
    "delivery": {
        "channels": list, "send_when_empty": bool,
        "telegram": {"bot_token": str, "chat_id": (str, int), "photo_cards": bool},
        "smtp": {"host": str, "port": int, "ssl": bool, "username": str, "password": str,
                 "from": str, "to": (list, str), "subject_prefix": str},
        "pushplus": {"token": str},
        "serverchan": {"sendkey": str},
        "feishu": {"webhook": str},
        "wecom": {"webhook": str},
        "dingtalk": {"webhook": str},
    },
    "topics": list,
}

TOPIC_SCHEMA = {"name": str, "section": str, "arxiv_categories": list, "keywords": list}
VENUE_SOURCE_SCHEMA = {"name": str, "kind": str, "slug": str, "label": str, "section": str,
                       "filter": str, "enabled": bool}


CHOICES = {
    ("llm", "provider"): {"deepseek", "openai", "ollama", "none"},
    ("llm", "thinking"): {"enabled", "disabled"},
    ("deep_read", "thinking"): {"enabled", "disabled"},
    ("llm", "reasoning_effort"): {"low", "medium", "high", "max"},
    ("deep_read", "reasoning_effort"): {"low", "medium", "high", "max"},
    ("must_read", "refresh_mode"): {"exhausted", "daily", "off"},
}

_TYPE_NAMES = {int: "整数", float: "数字", bool: "true/false", str: "字符串", list: "列表",
               dict: "表"}


def _type_name(expected) -> str:
    if expected is NUM:
        return "数字"
    if isinstance(expected, tuple):
        return " 或 ".join(_TYPE_NAMES.get(t, t.__name__) for t in expected)
    return _TYPE_NAMES.get(expected, getattr(expected, "__name__", str(expected)))


def _type_ok(value, expected) -> bool:
    if isinstance(value, bool):  # bool 是 int 的子类，单独处理
        return expected is bool or (isinstance(expected, tuple) and bool in expected)
    if expected is bool:
        return False
    return isinstance(value, expected)


def _suggest(key: str, known) -> str:
    match = difflib.get_close_matches(key, list(known), n=1, cutoff=0.6)
    return f"，是不是想写 {match[0]}？" if match else ""


def _check_table(table: dict, schema: dict, path: str,
                 errors: list[str], warnings: list[str]) -> None:
    for key, value in table.items():
        where = f"{path}.{key}" if path else key
        if key not in schema:
            warnings.append(f"不认识的配置项 [{path or '顶层'}] {key}{_suggest(key, schema)}（会被忽略）")
            continue
        expected = schema[key]
        if isinstance(expected, dict):
            if not isinstance(value, dict):
                errors.append(f"{where} 应该是一个表（[{where}]），实际是 {type(value).__name__}")
            else:
                _check_table(value, expected, where, errors, warnings)
            continue
        if not _type_ok(value, expected):
            errors.append(f"{where} 应该是{_type_name(expected)}，实际是 {value!r}")
            continue
        section = path.split(".")[0] if path else ""
        choices = CHOICES.get((section, key))
        if choices and value not in choices:
            errors.append(f"{where} = {value!r} 不是可选值（{' / '.join(sorted(choices))}）")


def validate_config(cfg: dict, channels: set[str] | None = None) -> tuple[list[str], list[str]]:
    """返回 (错误, 警告)。channels 为支持的推送渠道名（用于检查 delivery.channels）。"""
    errors: list[str] = []
    warnings: list[str] = []
    _check_table({k: v for k, v in cfg.items() if k != "topics"}, SCHEMA, "", errors, warnings)
    topics = cfg.get("topics")
    if topics is not None:
        if not isinstance(topics, list):
            errors.append("topics 应该写成 [[topics]] 列表")
        else:
            names: set[str] = set()
            for i, topic in enumerate(topics, 1):
                where = f"topics 第 {i} 个"
                if not isinstance(topic, dict):
                    errors.append(f"{where} 应该是一个表")
                    continue
                _check_table(topic, TOPIC_SCHEMA, f"topics[{i}]", errors, warnings)
                name = topic.get("name")
                if not name:
                    errors.append(f"{where} 缺少 name")
                elif name in names:
                    errors.append(f"{where} 的 name「{name}」重复")
                names.add(str(name))
                if topic.get("section", "infra") not in ("infra", "ai"):
                    errors.append(f"{where} 的 section 只能是 infra 或 ai，实际是 {topic.get('section')!r}")
                if not (topic.get("arxiv_categories") or topic.get("keywords")):
                    warnings.append(f"{where}（{name}）没有 arxiv_categories 也没有 keywords")
    venues = cfg.get("venues")
    sources = venues.get("sources") if isinstance(venues, dict) else None
    if isinstance(sources, list):
        for i, source in enumerate(sources, 1):
            where = f"venues.sources 第 {i} 个"
            if not isinstance(source, dict):
                errors.append(f"{where} 应该是一个表（[[venues.sources]]）")
                continue
            _check_table(source, VENUE_SOURCE_SCHEMA, f"venues.sources[{i}]", errors, warnings)
            if source.get("kind") not in VENUE_KINDS:
                errors.append(f"{where} 的 kind 只能是 {' / '.join(VENUE_KINDS)}，"
                              f"实际是 {source.get('kind')!r}")
            if source.get("section", "infra") not in ("infra", "ai"):
                errors.append(f"{where} 的 section 只能是 infra 或 ai")
            if source.get("filter", "keywords") not in ("keywords", "none"):
                errors.append(f"{where} 的 filter 只能是 keywords 或 none")
    delivery = cfg.get("delivery")
    if channels is not None and isinstance(delivery, dict) and isinstance(delivery.get("channels"), list):
        for ch in delivery["channels"]:
            if ch not in channels:
                errors.append(f"delivery.channels 里的「{ch}」不是支持的渠道"
                              f"（{' / '.join(sorted(channels))}）{_suggest(str(ch), channels)}")
    for section in ("llm", "deep_read"):
        table = cfg.get(section)
        value = table.get("concurrency") if isinstance(table, dict) else None
        if isinstance(value, int) and not isinstance(value, bool) and value < 1:
            errors.append(f"{section}.concurrency 至少为 1")
    return errors, warnings
