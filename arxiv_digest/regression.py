"""评分回归：金标准集检测模型 / 提示词漂移"""
from __future__ import annotations

import hashlib
import time

from . import core
from .core import local_date, log
from .delivery import notify_telegram
from .fulltext import deep_excerpt, deep_llm_options, fetch_fulltext, parse_deep
from .interests import load_interests
from .llm import llm_json
from .prompts import _deep_prompt, wrap_paper_data
from .store import _load_json, _save_json, load_doc, save_doc

GOLDEN_FILE = "golden_set.json"


def load_golden_set() -> dict:
    return _load_json(core.ROOT / GOLDEN_FILE, {
        "version": 1, "tolerance": 0.8, "mean_tolerance": 0.6,
        "max_tolerance": 1.2, "items": []})


def _prompt_hash(cfg: dict) -> str:
    # 含两个分区的完整精读提示词（分项细则 / 锚点 / 兴趣画像 / 反馈），任何一处变化都算漂移来源
    raw = (_deep_prompt(cfg, "infra") + "\n" + _deep_prompt(cfg, "ai") + "\n"
           + load_interests(cfg))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _golden_paper_score(cfg: dict, item: dict, fulltext: tuple | None = None,
                        thinking: str | None = None) -> float | None:
    """回归集单篇精读分。fulltext 可由调用方预先取好（对比脚本对同一全文跑两种模式）。"""
    pid = str(item.get("id") or "").strip()
    if not pid:
        return None
    if fulltext is None:
        fulltext = fetch_fulltext(pid, timeout=60)
    if not fulltext:
        return None
    text, _source, _figures = fulltext
    system = _deep_prompt(cfg, str(item.get("section") or "infra"))
    user_msg = wrap_paper_data(
        f"标题：{item.get('title', '')}\n"
        f"分类：{item.get('topic', '')}\n"
        f"摘要：（回归集仅用全文评估）\n\n"
        f"全文节选：\n{deep_excerpt(text, str(item.get('title') or ''), cfg.get('deep_read') or {})}"
    ) + "\n\n请按系统提示输出 JSON。"
    return llm_json(cfg, [{"role": "system", "content": system},
                          {"role": "user", "content": user_msg}],
                    lambda content: parse_deep(content, str(item.get("section") or "infra")),
                    **deep_llm_options(cfg, thinking))["score"]


def regression_drift(rows: list[dict], mean_tolerance: float = 0.6,
                     max_tolerance: float = 1.2) -> tuple[bool, float, float]:
    diffs = [abs(float(r["diff"])) for r in rows if r.get("diff") is not None]
    if not diffs:
        return False, 0.0, 0.0
    mean_diff = sum(diffs) / len(diffs)
    max_diff = max(diffs)
    return (mean_diff > mean_tolerance or max_diff > max_tolerance,
            round(mean_diff, 2), round(max_diff, 2))


def regression_violations(rows: list[dict]) -> list[dict]:
    """语义锚点：分数低于硬下限（floor）的条目。"""
    return [row for row in rows
            if row.get("floor") is not None and row.get("score") is not None
            and float(row["score"]) < float(row["floor"])]


def run_regression(cfg: dict, update_baseline: bool = False) -> int:
    """用固定金标准集重跑深读评分，检测提示词/模型是否发生漂移。"""
    data = load_golden_set()
    items = data.get("items") or []
    if not items:
        log("[回归] golden_set.json 为空，先运行 tools/build_golden_set.py")
        return 1
    p_hash = _prompt_hash(cfg)
    rows: list[dict] = []
    scored = 0
    for idx, item in enumerate(items, 1):
        score = None
        try:
            score = _golden_paper_score(cfg, item)
        except Exception as e:  # noqa: BLE001
            log(f"  ! {item.get('id')} 评分失败：{e}")
        baseline = item.get("baseline")
        diff = (round(score - float(baseline), 2)
                if (score is not None and baseline is not None) else None)
        if score is not None:
            scored += 1
        rows.append({"id": item.get("id"), "title": item.get("title"),
                     "baseline": baseline, "score": score, "diff": diff,
                     "floor": item.get("floor"),
                     "section": item.get("section") or "infra"})
        log(f"  回归 {idx}/{len(items)}  {item.get('id')}  "
            f"baseline={baseline} now={score} diff={diff}")
        if idx < len(items):
            time.sleep(1.2)
    drifted, mean_diff, max_diff = regression_drift(
        rows, float(data.get("mean_tolerance", 0.6)),
        float(data.get("max_tolerance", 1.2)))
    violations = regression_violations(rows)
    if violations:
        drifted = True
    result = {
        "date": local_date(cfg).isoformat(),
        "prompt_hash": p_hash, "items": len(items), "scored": scored,
        "mean_abs_diff": mean_diff, "max_abs_diff": max_diff,
        "drifted": drifted, "rows": rows,
        "violations": [{"id": v["id"], "floor": v["floor"], "score": v["score"]}
                       for v in violations],
    }
    hist = load_doc(cfg, "regression")
    runs = list(hist.get("runs") or [])
    runs.append(result)
    hist["runs"] = runs[-24:]
    save_doc(cfg, "regression", hist)

    if update_baseline:
        by_id = {str(it.get("id")): it for it in items}
        for row in rows:
            if row["score"] is not None and row["id"] in by_id:
                by_id[str(row["id"])]["baseline"] = row["score"]
        data["items"] = items
        data["prompt_hash"] = p_hash
        data["updated_at"] = result["date"]
        _save_json(core.ROOT / GOLDEN_FILE, data)
        log(f"[回归] 基线已更新（{scored}/{len(items)} 篇有效，prompt {p_hash}）")
        return 0

    log(f"[回归] 平均偏差 {mean_diff} · 最大偏差 {max_diff} · "
        f"{scored}/{len(items)} 篇有效 · prompt {p_hash} · "
        f"{'⚠ 检测到漂移' if drifted else '正常'}")
    if violations:
        log("[回归] 语义锚点失守：" + "；".join(
            f"{v['id']} 分数 {v['score']} < 下限 {v['floor']}" for v in violations))
    if drifted:
        notify_telegram(
            cfg, f"⚠️ 评分回归漂移：平均偏差 {mean_diff} / 最大 {max_diff}"
                 f"（{scored}/{len(items)} 篇，prompt {p_hash}）" +
                 (f"；锚点失守 {len(violations)} 篇" if violations else "") +
                 "，建议检查 prompt/模型变化")
        return 1
    return 0
