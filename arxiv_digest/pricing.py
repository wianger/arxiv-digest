"""LLM 价格：运行时从服务商官方价格页动态查询，不在代码或配置里写死单价。

DeepSeek 价格页（[llm.pricing] source）给出每个模型「空闲 / 高峰」两档单价，并在脚注里写明
高峰时段（北京时间周一至周五若干时段，法定节假日除外）。这里：
  1. 解析价格表 → 每个模型、每个时段的 缓存命中输入 / 缓存未命中输入 / 输出 单价（元 / 百万 tokens）
  2. 解析脚注 → 高峰时段的星期和时间段、是否排除法定节假日
  3. 法定节假日从 holiday-cn（整理自国务院放假通知的公开数据，[llm.pricing] holidays_source）取当年日期
每天查询一次，结果缓存到 state/pricing.json；查询或解析失败时沿用上次成功的结果并告警，
从未成功过则只统计 token、不估算费用。
"""
from __future__ import annotations

import html as html_lib
import json
import re
from datetime import UTC, date, datetime, timedelta, timezone

from .core import http_get, log
from .store import load_doc, save_doc

DEFAULT_SOURCE = "https://api-docs.deepseek.com/zh-cn/quick_start/pricing"
DEFAULT_HOLIDAYS_SOURCE = "https://cdn.jsdelivr.net/gh/NateScarlet/holiday-cn@master/{year}.json"
_WEEKDAY_NAMES = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
_KIND_BY_LABEL = (("缓存命中", "cached_input"), ("缓存未命中", "input"), ("输出", "output"))
_PERIOD_BY_LABEL = (("空闲", "offpeak"), ("高峰", "peak"))

# 本次运行使用的价格表（run 开始时由 refresh_pricing 设置）；None 表示不估算费用
_ACTIVE: dict | None = None


def _cell_text(cell: str) -> str:
    cell = re.sub(r"<sup>.*?</sup>", "", cell, flags=re.S)
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", cell))).strip()


def _rows(table_html: str) -> list[list[tuple[str, int]]]:
    """表格 → 行列表，每格为 (文本, rowspan)。"""
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, flags=re.S):
        cells = []
        for attrs, body in re.findall(r"<t[dh]([^>]*)>(.*?)</t[dh]>", row, flags=re.S):
            m = re.search(r'rowspan="?(\d+)', attrs)
            cells.append((_cell_text(body), int(m.group(1)) if m else 1))
        rows.append(cells)
    return rows


def _price(text: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*元", text)
    return float(m.group(1)) if m else None


def parse_deepseek_pricing(page: str) -> dict:
    """解析 DeepSeek 价格页 HTML。返回
    {"currency": "CNY", "models": {name: {"peak": {...}, "offpeak": {...}}},
     "schedule": {"utc_offset_hours": 8, "weekdays": [...], "windows": [[start, end], ...],
                  "exclude_holidays": bool}}；解析不出必要信息时抛 ValueError。"""
    table = next((t for t in re.findall(r"<table.*?</table>", page, flags=re.S)
                  if "价格" in t and "高峰" in t), None)
    if not table:
        raise ValueError("价格页里找不到含「高峰」价格的表格")
    rows = _rows(table)
    header = next((r for r in rows if r and r[0][0] == "模型"), None)
    if not header:
        raise ValueError("价格表缺少「模型」表头行")
    models = [text for text, _ in header[1:] if text]
    if not models:
        raise ValueError("价格表没有模型名")
    prices: dict[str, dict] = {m: {"peak": {}, "offpeak": {}} for m in models}
    kind = None
    for row in rows:
        texts = [t for t, _ in row]
        for label, key in _KIND_BY_LABEL:
            if any(label in t for t in texts[:3]):
                kind = key
                break
        period = next((p for label, p in _PERIOD_BY_LABEL
                       if any(t.startswith(label) for t in texts[:4])), None)
        if not kind or not period:
            continue
        values = [_price(t) for t in texts[-len(models):]]
        if any(v is None for v in values):
            continue
        for model, value in zip(models, values, strict=True):
            prices[model][period][kind] = value
    for model, by_period in prices.items():
        for period in ("peak", "offpeak"):
            missing = {"input", "cached_input", "output"} - set(by_period[period])
            if missing:
                raise ValueError(f"{model} 的{period}价格缺少 {sorted(missing)}")

    text = _cell_text(page)
    time_range = r"(\d{1,2}:\d{2})\s*[-–~至]\s*(\d{1,2}:\d{2})"
    note = next((s for s in re.split(r"\(\d\)", text)
                 if "高峰时段" in s and re.search(time_range, s)), "")
    windows = [[a.zfill(5), b.zfill(5)] for a, b in re.findall(time_range, note)]
    if not windows:
        raise ValueError("价格页脚注里找不到高峰时段")
    m = re.search(r"周([一二三四五六日天])\s*至\s*周([一二三四五六日天])", note)
    weekdays = (list(range(_WEEKDAY_NAMES[m.group(1)], _WEEKDAY_NAMES[m.group(2)] + 1))
                if m else [1, 2, 3, 4, 5])
    if "北京时间" not in note:
        raise ValueError("价格页脚注没有说明高峰时段的时区")
    offset = 8
    return {"currency": "CNY", "models": prices,
            "schedule": {"utc_offset_hours": offset, "weekdays": weekdays, "windows": windows,
                         "exclude_holidays": "节假日" in note}}


def parse_holiday_cn(data: dict) -> list[str]:
    """holiday-cn 年度 JSON → 当年法定放假日期（isOffDay=true；调休上班日不算）。"""
    return sorted(str(d["date"]) for d in (data.get("days") or [])
                  if d.get("isOffDay") and d.get("date"))


def _conf(cfg: dict) -> dict:
    return (cfg.get("llm") or {}).get("pricing") or {}


def refresh_pricing(cfg: dict, today: date, fetch=http_get) -> dict | None:
    """确定本次运行用的价格表（每天最多联网查询一次），并设为当前生效。返回价格表或 None。"""
    global _ACTIVE
    _ACTIVE = None
    conf = _conf(cfg)
    if not conf.get("enabled", True) or (cfg.get("llm") or {}).get("provider") != "deepseek":
        return None
    cache = load_doc(cfg, "pricing")
    table = cache.get("table") or None
    if cache.get("fetched_on") != today.isoformat() or not table:
        try:
            page = fetch(conf.get("source") or DEFAULT_SOURCE, timeout=30, retries=2).decode("utf-8")
            table = parse_deepseek_pricing(page)
            cache.update({"table": table, "fetched_on": today.isoformat(),
                          "source": conf.get("source") or DEFAULT_SOURCE})
            log(f"[价格] 已从官方价格页更新：{', '.join(table['models'])}")
        except Exception as e:  # noqa: BLE001
            if table:
                log(f"  ! 价格页查询失败（{e}），沿用 {cache.get('fetched_on')} 的价格")
            else:
                log(f"  ! 价格页查询失败（{e}），本次只统计 token、不估算费用")
    year = str(today.year)
    holidays = cache.setdefault("holidays", {})
    if table and table["schedule"].get("exclude_holidays") and year not in holidays:
        src = (conf.get("holidays_source") or DEFAULT_HOLIDAYS_SOURCE).format(year=year)
        try:
            holidays[year] = parse_holiday_cn(json.loads(fetch(src, timeout=30, retries=2)))
            log(f"[价格] {year} 年法定节假日 {len(holidays[year])} 天")
        except Exception as e:  # noqa: BLE001
            log(f"  ! 节假日数据查询失败（{e}），节假日暂按高峰时段估算（费用偏高）")
    save_doc(cfg, "pricing", cache)
    if not table:
        return None
    model = str((cfg.get("llm") or {}).get("model") or "")
    if model not in table["models"]:
        log(f"  ! 价格页没有模型 {model}（有：{', '.join(table['models'])}），本次不估算费用")
        return None
    _ACTIVE = {"model": model, "currency": table["currency"],
               "prices": table["models"][model], "schedule": table["schedule"],
               "holidays": sorted(set(holidays.get(year, [])) | set(holidays.get(str(today.year - 1), [])))}
    return _ACTIVE


def set_active_pricing(active: dict | None) -> None:
    global _ACTIVE
    _ACTIVE = active


def active_pricing() -> dict | None:
    return _ACTIVE


def pricing_period(now: datetime | None = None, active: dict | None = None) -> str:
    """当前时刻属于高峰（peak）还是空闲（offpeak）时段；没有价格表时记为 peak。"""
    active = active if active is not None else _ACTIVE
    if not active:
        return "peak"
    sched = active["schedule"]
    tz = timezone(timedelta(hours=float(sched.get("utc_offset_hours", 8))))
    local = (now or datetime.now(UTC)).astimezone(tz)
    if local.isoweekday() not in set(sched.get("weekdays") or []):
        return "offpeak"
    if sched.get("exclude_holidays") and local.date().isoformat() in set(active.get("holidays") or []):
        return "offpeak"
    minute = local.hour * 60 + local.minute
    for start, end in sched.get("windows") or []:
        sh, sm = (int(x) for x in start.split(":"))
        eh, em = (int(x) for x in end.split(":"))
        if sh * 60 + sm <= minute < eh * 60 + em:
            return "peak"
    return "offpeak"


def estimate_cost(usage: dict, active: dict | None = None) -> float | None:
    """按价格表分时段估算费用（元）；没有价格表时返回 None。"""
    active = active if active is not None else _ACTIVE
    if not active:
        return None
    total = 0.0
    for period, u in (usage.get("by_period") or {}).items():
        price = active["prices"].get(period) or active["prices"]["peak"]
        cached = int(u.get("cached_tokens") or 0)
        uncached = max(0, int(u.get("prompt_tokens") or 0) - cached)
        total += (uncached * price["input"] + cached * price["cached_input"]
                  + int(u.get("completion_tokens") or 0) * price["output"]) / 1_000_000
    return round(total, 4)
