#!/usr/bin/env python3
"""对比精读时开 / 关 DeepSeek 思考模式：同一批回归集论文、同一份全文，分别打分，
比较与基线的偏差、语义锚点（floor）、重复打分的波动，以及 token、费用和耗时。

用法：
  python tools/compare_thinking.py                 # 回归集全部论文，每种模式各打 1 次
  python tools/compare_thinking.py --repeat 2      # 每种模式各打 2 次，看分数波动
  python tools/compare_thinking.py --limit 10      # 只用前 10 篇
  python tools/compare_thinking.py --effort max    # 思考强度（默认沿用配置，DeepSeek 默认 high）
  python tools/compare_thinking.py --out result.json

不写任何状态文件；结果打印到终端，--out 时另存 JSON。
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arxiv_digest import core  # noqa: E402
from arxiv_digest.core import load_config, load_dotenv, local_date  # noqa: E402
from arxiv_digest.fulltext import fetch_fulltext  # noqa: E402
from arxiv_digest.llm import USAGE, llm_ready, set_run_budget  # noqa: E402
from arxiv_digest.pricing import active_pricing, refresh_pricing  # noqa: E402
from arxiv_digest.regression import _golden_paper_score, load_golden_set  # noqa: E402

MODES = ("disabled", "enabled")
LABELS = {"disabled": "关闭思考", "enabled": "开启思考"}


def _usage_delta(before: dict, after: dict) -> dict:
    keys = ("calls", "errors", "prompt_tokens", "cached_tokens",
            "completion_tokens", "reasoning_tokens")
    out = {k: after.get(k, 0) - before.get(k, 0) for k in keys}
    if "cost" in after:
        out["cost"] = after["cost"] - before.get("cost", 0.0)
    return out


def _add(total: dict, delta: dict) -> None:
    for k, v in delta.items():
        total[k] = total.get(k, 0) + v


def summarize(rows: list[dict], mode: str) -> dict:
    """单个模式的汇总：与基线的平均 / 最大偏差、floor 违例、重复打分的极差。"""
    diffs, spreads, violations, failed = [], [], [], 0
    for row in rows:
        scores = [s for s in row["scores"][mode] if s is not None]
        failed += len(row["scores"][mode]) - len(scores)
        if not scores:
            continue
        mean = sum(scores) / len(scores)
        if row.get("baseline") is not None:
            diffs.append(abs(mean - float(row["baseline"])))
        if len(scores) > 1:
            spreads.append(max(scores) - min(scores))
        if row.get("floor") is not None and mean < float(row["floor"]):
            violations.append(row["id"])
    return {
        "scored": sum(1 for r in rows if any(s is not None for s in r["scores"][mode])),
        "failed_calls": failed,
        "mean_abs_diff": round(sum(diffs) / len(diffs), 2) if diffs else None,
        "max_abs_diff": round(max(diffs), 2) if diffs else None,
        "mean_spread": round(sum(spreads) / len(spreads), 2) if spreads else None,
        "floor_violations": violations,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="对比精读开 / 关思考模式")
    parser.add_argument("--repeat", type=int, default=1, help="每种模式重复打分次数")
    parser.add_argument("--limit", type=int, default=0, help="只用回归集前 N 篇")
    parser.add_argument("--effort", default=None, help="思考强度 low | high | max")
    parser.add_argument("--out", default=None, help="结果另存为 JSON")
    args = parser.parse_args()

    load_dotenv()
    cfg = load_config(Path(core.ROOT / "config.toml"))
    if not llm_ready(cfg):
        print("LLM 未配置（provider / api_key），无法对比")
        return 1
    if (cfg.get("llm") or {}).get("provider") != "deepseek":
        print("思考模式开关目前只对 DeepSeek 生效")
        return 1
    if args.effort:
        cfg.setdefault("deep_read", {})["reasoning_effort"] = args.effort
    set_run_budget(None)
    refresh_pricing(cfg, local_date(cfg))

    items = load_golden_set().get("items") or []
    if args.limit > 0:
        items = items[:args.limit]
    if not items:
        print("golden_set.json 为空")
        return 1

    repeat = max(1, args.repeat)
    rows: list[dict] = []
    usage = {m: {} for m in MODES}
    seconds = dict.fromkeys(MODES, 0.0)
    for idx, item in enumerate(items, 1):
        pid = item.get("id")
        if idx > 1:
            time.sleep(1.2)  # 对 arXiv 友好
        fulltext = fetch_fulltext(str(pid), timeout=60)
        row = {"id": pid, "title": item.get("title"), "baseline": item.get("baseline"),
               "floor": item.get("floor"), "scores": {m: [] for m in MODES}}
        if not fulltext:
            print(f"  {idx}/{len(items)} {pid} 取不到全文，跳过")
            rows.append(row)
            continue
        for mode in MODES:
            for _ in range(repeat):
                before = USAGE.snapshot(cfg)
                start = time.monotonic()
                try:
                    score = _golden_paper_score(cfg, item, fulltext=fulltext,
                                                      thinking=mode)
                except Exception as e:  # noqa: BLE001
                    print(f"  ! {pid} {LABELS[mode]} 失败：{e}")
                    score = None
                seconds[mode] += time.monotonic() - start
                _add(usage[mode], _usage_delta(before, USAGE.snapshot(cfg)))
                row["scores"][mode].append(score)
        rows.append(row)
        print(f"  {idx}/{len(items)} {pid} 基线={row['baseline']} "
              f"关={row['scores']['disabled']} 开={row['scores']['enabled']}")

    active = active_pricing()
    currency = active["currency"] if active else ""
    result = {"date": local_date(cfg).isoformat(), "items": len(items),
              "repeat": repeat, "model": (cfg.get("llm") or {}).get("model"),
              "effort": (cfg.get("deep_read") or {}).get("reasoning_effort"),
              "modes": {}, "rows": rows}
    print(f"\n回归集 {len(items)} 篇，每种模式各打 {repeat} 次")
    for mode in MODES:
        s = summarize(rows, mode)
        u = usage[mode]
        calls = max(1, u.get("calls", 0))
        s.update({"usage": u, "seconds": round(seconds[mode], 1),
                  "seconds_per_call": round(seconds[mode] / calls, 1)})
        result["modes"][mode] = s
        cost = f"{u['cost']:.4f} {currency}" if "cost" in u else "未知（没查到价格）"
        print(f"\n[{LABELS[mode]}]")
        print(f"  成功打分 {s['scored']} 篇，失败调用 {s['failed_calls']} 次")
        print(f"  与基线偏差：平均 {s['mean_abs_diff']}，最大 {s['max_abs_diff']}")
        if s["mean_spread"] is not None:
            print(f"  重复打分极差（平均）：{s['mean_spread']}")
        print(f"  低于 floor：{len(s['floor_violations'])} 篇 {s['floor_violations'] or ''}")
        print(f"  token：输入 {u.get('prompt_tokens', 0):,}，输出 {u.get('completion_tokens', 0):,}"
              f"（其中思考 {u.get('reasoning_tokens', 0):,}）")
        print(f"  费用 {cost}，耗时 {s['seconds']}s（每次 {s['seconds_per_call']}s）")
    paired = [(sum(r["scores"]["enabled"]) / len(r["scores"]["enabled"]),
               sum(r["scores"]["disabled"]) / len(r["scores"]["disabled"]))
              for r in rows
              if r["scores"]["enabled"] and r["scores"]["disabled"]
              and None not in r["scores"]["enabled"] + r["scores"]["disabled"]]
    if paired:
        shift = sum(a - b for a, b in paired) / len(paired)
        result["mean_shift_enabled_minus_disabled"] = round(shift, 2)
        print(f"\n开启思考后平均分变化：{shift:+.2f}（{len(paired)} 篇配对）")
    if args.out:
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
        print(f"结果已写入 {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
