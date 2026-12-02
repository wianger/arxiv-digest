"""分数线自动校准"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

from .core import log
from .feedback import load_feedback
from .store import _atomic_write_text, _load_json, _save_json, _state_dir


def save_score_history(cfg: dict, local_today: str, fresh: list[dict],
                       min_pick: float, picks: list[dict]) -> None:
    """记录每天深读后的分数分布，用于回溯不同阈值的每日篇数。"""
    path = _state_dir(cfg) / "score_history.json"
    data = _load_json(path, {"version": 1, "days": {}})
    days = data.get("days") or {}
    deep_scores = sorted((round(float(p["score"]), 2) for p in fresh if p.get("deep")),
                         reverse=True)
    days[local_today] = {"deep_scores": deep_scores, "picked": len(picks),
                         "min_pick": min_pick}
    cutoff = (datetime.strptime(local_today, "%Y-%m-%d")
              - timedelta(days=90)).strftime("%Y-%m-%d")
    data["days"] = {k: v for k, v in days.items() if k >= cutoff}
    _save_json(path, data)


def compute_calibration(history: dict, thresholds: list[float]) -> list[dict]:
    days = sorted((history or {}).get("days") or {})
    if not days:
        return []
    rows = []
    for threshold in thresholds:
        counts = [sum(1 for score in (history["days"][day].get("deep_scores") or [])
                      if float(score) >= threshold) for day in days]
        rows.append({"threshold": threshold, "counts": counts,
                     "mean": round(sum(counts) / len(counts), 2) if counts else 0.0})
    return rows


def print_calibration(cfg: dict) -> None:
    data = _load_json(_state_dir(cfg) / "score_history.json", {"version": 1, "days": {}})
    days = sorted(data.get("days") or {})
    if not days:
        log("还没有分数历史：至少成功跑一天日报后才有数据")
        return
    rows = compute_calibration(data, [7.0, 7.3, 7.5, 7.8, 8.0, 8.2, 8.5])
    log(f"[校准] 基于 {len(days)} 天数据（{days[0]} ~ {days[-1]}）")
    log(f"  {'阈值':>6}  {'篇/天':>6}  各天")
    for row in rows:
        log(f"  {row['threshold']:>6.1f}  {row['mean']:>6.2f}  {row['counts']}")
    target = _calibration_target(cfg)
    best = min(rows, key=lambda r: (abs(r["mean"] - target), -r["threshold"]))
    current = (cfg.get("settings") or {}).get("min_pick_score", 7.5)
    log(f"  目标 {target:g} 篇/天 → 建议 min_pick_score = {best['threshold']:.1f}"
        f"（当前 {current}）")
    if len(days) < 7:
        log("  ! 数据不足 7 天，结论仅供参考；建议跑满一周再定稿")


def _calibration_target(cfg: dict) -> float:
    conf = cfg.get("calibration") or {}
    settings = cfg.get("settings") or {}
    return float(conf.get("target_per_day") or settings.get("calibration_target_per_day", 2))


def mean_pick_count(history: dict, threshold: float) -> float:
    days = [d for d in sorted((history or {}).get("days") or {})
            if history["days"][d].get("deep_scores")]
    if not days:
        return 0.0
    counts = [sum(1 for s in history["days"][d]["deep_scores"] if float(s) >= threshold)
              for d in days]
    return round(sum(counts) / len(counts), 2)


def recommend_threshold(history: dict, target: float,
                        low: float = 6.5, high: float = 8.8) -> dict | None:
    """在阈值网格上找平均篇数最接近目标的点（同分时取更严格的那个）。"""
    days = [d for d in sorted((history or {}).get("days") or {})
            if history["days"][d].get("deep_scores")]
    if not days:
        return None
    best: dict | None = None
    steps = int(round((high - low) / 0.1))
    for i in range(steps + 1):
        threshold = round(low + i * 0.1, 1)
        counts = [sum(1 for s in history["days"][d]["deep_scores"] if float(s) >= threshold)
                  for d in days]
        mean = round(sum(counts) / len(counts), 2)
        score = abs(mean - target)
        if (best is None or score < best["score"] - 1e-9
                or (abs(score - best["score"]) < 1e-9 and threshold > best["threshold"])):
            best = {"threshold": threshold, "mean": mean, "days": len(days), "score": score}
    return best


def choose_new_threshold(current: float, current_mean: float, best: dict,
                         target: float, cfg: dict) -> float | None:
    """带容差/滞后/步长/边界限制的阈值调整决策（纯函数，便于测试）。"""
    conf = cfg.get("calibration") or {}
    tolerance = float(conf.get("tolerance", 0.8))
    hysteresis = float(conf.get("hysteresis", 0.3))
    max_step = float(conf.get("max_step", 0.3))
    low = float(conf.get("min_threshold", 6.5))
    high = float(conf.get("max_threshold", 8.8))
    if best is None:
        return None
    if abs(current_mean - target) <= tolerance:
        return None  # 当前已经够接近目标，不动
    improvement = abs(current_mean - target) - best["score"]
    if improvement <= hysteresis:
        return None  # 调整收益太小，避免来回抖动
    step = max(-max_step, min(max_step, best["threshold"] - current))
    new = round(current + step, 1)
    new = max(low, min(high, new))
    if abs(new - current) < 0.05:
        return None
    return new


def _write_min_pick_score(path: Path, value: float) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    # 只改 [settings] 表里的分数线：[ai] 段也有同名的独立阈值，不能一起被改掉
    header = re.search(r"(?m)^\[settings\][ \t]*(?:#.*)?$", text)
    if not header:
        return False
    nxt = re.search(r"(?m)^\[", text[header.end():])
    end = header.end() + nxt.start() if nxt else len(text)
    section, count = re.subn(r"(?m)^min_pick_score\s*=\s*[\d.]+",
                             f"min_pick_score = {value:.1f}", text[header.end():end], count=1)
    if count == 0:
        return False
    new_text = text[:header.end()] + section + text[end:]
    _atomic_write_text(path, new_text)
    return True


def feedback_threshold_bias(cfg: dict, local_today: str,
                            max_bias: float | None = None) -> tuple[float, dict]:
    """反馈 → 阈值偏置：最近好评多则略降门槛，差评多则略升门槛（最多 ±0.2）。"""
    conf = cfg.get("feedback") or {}
    if not conf.get("enabled", True):
        return 0.0, {"pos": 0, "neg": 0, "applied": False, "bias": 0.0}
    items = load_feedback(cfg).get("items") or []
    cutoff = (datetime.strptime(local_today, "%Y-%m-%d")
              - timedelta(days=int(conf.get("lookback_days", 30)))).strftime("%Y-%m-%d")
    recent = [i for i in items
              if str(i.get("date") or "") >= cutoff
              and i.get("action") in ("positive", "negative")]
    pos = sum(1 for i in recent if i.get("action") == "positive")
    neg = len(recent) - pos
    stats = {"pos": pos, "neg": neg, "applied": False, "bias": 0.0}
    min_fb = int(conf.get("min_feedback_for_weights", 3))
    if pos + neg < min_fb:
        return 0.0, stats
    limit = float(max_bias if max_bias is not None
                  else (cfg.get("calibration") or {}).get("feedback_max_bias", 0.2))
    ratio = (pos - neg) / (pos + neg)
    bias = round(max(-limit, min(limit, -ratio * limit)), 2)
    stats.update({"applied": True, "bias": bias})
    return bias, stats


def auto_calibrate(cfg: dict, local_today: str, config_path: Path,
                   force: bool = False) -> dict | None:
    """按最近窗口的分数分布自动微调 min_pick_score（写回 config.toml）。"""
    conf = cfg.get("calibration") or {}
    if not conf.get("auto", True) and not force:
        return None
    history = _load_json(_state_dir(cfg) / "score_history.json", {"version": 1, "days": {}})
    state = _load_json(_state_dir(cfg) / "calibration.json", {"version": 1})
    interval = int(conf.get("min_interval_days", 3))
    last = str(state.get("last_calibrated") or "")
    if not force and last:
        try:
            last_date = datetime.strptime(last, "%Y-%m-%d").date()
            today = datetime.strptime(local_today, "%Y-%m-%d").date()
            if (today - last_date).days < interval:
                return None
        except ValueError:
            pass
    all_days = [d for d in sorted((history.get("days") or {}))
                if history["days"][d].get("deep_scores")]
    window_days = int(conf.get("window_days", 14))
    days = all_days[-window_days:]
    min_days = int(conf.get("min_days", 7))
    if len(days) < min_days and not force:
        log(f"[校准] 历史仅 {len(days)} 天（需 {min_days} 天），暂不自动调整")
        return None
    if not days:
        return None
    window = {"days": {d: history["days"][d] for d in days}}
    target = _calibration_target(cfg)
    best = recommend_threshold(window, target,
                               float(conf.get("min_threshold", 6.5)),
                               float(conf.get("max_threshold", 8.8)))
    settings = cfg.get("settings") or {}
    current = float(settings.get("min_pick_score", 7.5))
    current_mean = mean_pick_count(window, current)
    new = choose_new_threshold(current, current_mean, best, target, cfg)
    fb_bias, fb_stats = feedback_threshold_bias(cfg, local_today)
    min_th = float(conf.get("min_threshold", 6.5))
    max_th = float(conf.get("max_threshold", 8.8))
    if new is None and fb_stats.get("applied") and fb_bias:
        candidate = round(max(min_th, min(max_th, current + fb_bias)), 1)
        if abs(candidate - current) >= 0.05:
            new = candidate
            log(f"[校准] 分数分布无法更优，按反馈偏置调整：{current:.1f} → {new:.1f}"
                f"（👍{fb_stats['pos']} / 👎{fb_stats['neg']}）")
    elif new is not None and fb_stats.get("applied") and fb_bias:
        new = round(max(min_th, min(max_th, new + fb_bias)), 1)
        log(f"[校准] 在分数分布建议上叠加反馈偏置 {fb_bias:+.2f}"
            f"（👍{fb_stats['pos']} / 👎{fb_stats['neg']}）")
    if new is None or abs(new - current) < 0.05:
        return None
    if not _write_min_pick_score(config_path, new):
        log("  ! 无法写入 config.toml，跳过自动校准")
        return None
    state.update({"last_calibrated": local_today, "threshold": new,
                  "previous": current, "current_mean": current_mean,
                  "recommended": (best or {}).get("threshold"),
                  "feedback": fb_stats})
    _save_json(_state_dir(cfg) / "calibration.json", state)
    return {"old": current, "new": new, "mean": current_mean, "target": target,
            "days": len(days), "recommended": (best or {}).get("threshold"),
            "feedback": fb_stats}
