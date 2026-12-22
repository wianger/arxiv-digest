"""config.toml 校验：类型不对 → 错误（启动即退出）；不认识的字段 → 警告（附最接近的字段名）。

没写的字段用代码里的默认值，所以这里只检查写了的字段。新增配置项时把它加进 SCHEMA。
"""
from __future__ import annotations

import difflib
from datetime import date

from .rubric import rubric_for
from .venues import KINDS as VENUE_KINDS

NUM = (int, float)

# 每个字段的取值类型；dict 表示子表
SCHEMA: dict = {
    "settings": {"min_pick_score": NUM, "max_daily_picks": int},
    "ai": {"min_pick_score": NUM, "max_daily_picks": int},
    "llm": {"model": str, "api_key": str},
    "venues": {"enabled": bool, "sources": list},
    "delivery": {
        "smtp": {"host": str, "port": int, "username": str, "password": str, "from": str, "to": list},
    },
    "topics": list,
    "focus": list,
}

TOPIC_SCHEMA = {"name": str, "section": str, "arxiv_categories": list, "keywords": list}
FOCUS_SCHEMA = {"name": str, "section": str, "until": (str, date),  # TOML 里不加引号的日期读出来是 date
                "keywords": list, "interests": str}
FOCUS_OPTIONAL = {"arxiv_categories": list,   # 额外的分类
                  "min_score": NUM,           # 达标线，默认 8.0
                  "ignore_flags": list}       # 这个专题不适用的红旗项
VENUE_SOURCE_SCHEMA = {"name": str, "kind": str, "slug": str, "label": str, "section": str, "filter": str}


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


def _check_focus(focus, errors: list[str], warnings: list[str]) -> None:
    """[[focus]] 专题：每项都必填。"""
    if focus is None:
        return
    if not isinstance(focus, list):
        errors.append("focus 应该写成 [[focus]] 列表")
        return
    names: set[str] = set()
    for i, item in enumerate(focus, 1):
        where = f"focus 第 {i} 个"
        if not isinstance(item, dict):
            errors.append(f"{where} 应该是一个表")
            continue
        _check_table(item, FOCUS_SCHEMA | FOCUS_OPTIONAL, f"focus[{i}]", errors, warnings)
        missing = [k for k in FOCUS_SCHEMA if not item.get(k)]
        if missing:
            errors.append(f"{where} 缺少 {' / '.join(missing)}")
        name = item.get("name")
        if name and name in names:
            errors.append(f"{where} 的 name「{name}」重复")
        names.add(str(name))
        if item.get("section") and item.get("section") not in ("infra", "ai"):
            errors.append(f"{where} 的 section 只能是 infra 或 ai，实际是 {item.get('section')!r}")
        flags = item.get("ignore_flags")
        known = {f["key"] for f in rubric_for(str(item.get("section")))["red_flags"]}
        if isinstance(flags, list) and (bad := [str(f) for f in flags if f not in known]):
            errors.append(f"{where} 的 ignore_flags 里没有这样的红旗项：{' / '.join(bad)}（可选：{' / '.join(sorted(known))}）")
        until = item.get("until")
        if until and isinstance(until, str):
            try:
                date.fromisoformat(until)
            except ValueError:
                errors.append(f"{where} 的 until 应该是 YYYY-MM-DD 格式的日期，实际是 {until!r}")


def validate_config(cfg: dict, focus: bool = False) -> tuple[list[str], list[str]]:
    """返回 (错误, 警告)。[[focus]] 的问题只在专题运行（focus=True）时算错误，日报照常运行。"""
    errors: list[str] = []
    warnings: list[str] = []
    _check_table({k: v for k, v in cfg.items() if k not in ("topics", "focus")}, SCHEMA, "", errors, warnings)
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
    focus_errors: list[str] = []
    _check_focus(cfg.get("focus"), focus_errors, warnings)
    if focus:
        errors += focus_errors
    else:
        warnings += [f"{e}（只影响专题，日报照常运行）" for e in focus_errors]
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
    return errors, warnings
