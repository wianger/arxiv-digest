"""打分：LLM 批量打分、排序"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor

from .core import clean, log
from .llm import BudgetExceeded, llm_json
from .prompts import _system_prompt, wrap_paper_data


def parse_picks(content: str) -> dict[str, dict]:
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))
    picks = obj.get("picks") or []
    out: dict[str, dict] = {}
    for item in picks if isinstance(picks, list) else []:
        pid = str(item.get("id") or "").strip()
        pid = re.sub(r"v\d+$", "", pid.rsplit("/", 1)[-1])
        if not pid:
            continue
        try:
            score = max(0.0, min(10.0, float(item.get("score", 0))))
        except (TypeError, ValueError):
            score = 0.0
        out[pid] = {
            "score": score,
            "topic": clean(str(item.get("topic") or "")),
            "why": clean(str(item.get("why") or "")),
            "tags": [clean(str(t)) for t in (item.get("tags") or []) if str(t).strip()][:5],
        }
    return out


SCORE_BATCH = 20    # 每批打分的论文数：每篇输出约 130 tokens，40 篇会超过 4096 的输出上限被截断
ABSTRACT_CHARS = 2500  # 基本等于完整摘要：实验结果往往写在末尾，不能截掉
SCORE_WORKERS = 8   # 同时打几批


def score_with_llm(candidates: list[dict], cfg: dict,
                   section: str = "infra", extra_interests: str = "") -> dict[str, dict]:
    system = _system_prompt(section, extra_interests)

    results: dict[str, dict] = {}
    # 按 arXiv id 排序后再分批：同一批成员/顺序稳定，摘要分不会因抓取顺序波动
    ordered = sorted(candidates, key=lambda p: str(p["id"]))
    total = len(ordered)
    workers = SCORE_WORKERS
    batches = [ordered[i:i + SCORE_BATCH] for i in range(0, total, SCORE_BATCH)]

    def score_batch(batch: list[dict]) -> dict[str, dict]:
        payload = [{
            "id": p["id"],
            "title": p["title"],
            "abstract": p["abstract"][:ABSTRACT_CHARS],
            "categories": p["categories"][:6],
            "comment": p["comment"][:200],
        } for p in batch]
        user_msg = ("请对下面论文逐篇打分。必须覆盖所有 id，只输出 JSON：\n"
                    + wrap_paper_data(json.dumps(payload, ensure_ascii=False)))
        return llm_json(cfg, [{"role": "system", "content": system},
                              {"role": "user", "content": user_msg}], parse_picks)

    # 每一波并行 workers 批；按批次顺序处理结果，熔断按顺序统计连续失败
    consecutive_failures = 0
    done = 0
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="score") as pool:
        for wave_start in range(0, len(batches), workers):
            if consecutive_failures >= 2:
                log(f"  ! LLM 连续 {consecutive_failures} 批失败，剩余 {total - done} 篇留到下次打分")
                break
            wave = batches[wave_start:wave_start + workers]
            futures = [pool.submit(score_batch, batch) for batch in wave]
            stop = False
            for batch, future in zip(wave, futures, strict=True):
                log(f"  LLM 打分 {done + 1}-{done + len(batch)} / {total} …")
                try:
                    results.update(future.result())
                    consecutive_failures = 0
                except BudgetExceeded as e:
                    log(f"  ! {e}；剩余 {total - done} 篇留到下次打分")
                    stop = True
                    break
                except Exception as e:  # noqa: BLE001 本批失败的留到下次打分，不中断整条流水线
                    consecutive_failures += 1
                    log(f"  ! 本批 LLM 打分失败（留到下次打分）：{e}")
                done += len(batch)
            if stop:
                break
    return results


def rank_candidates(candidates: list[dict]) -> list[dict]:
    return sorted(candidates, key=lambda x: (x["score"], x.get("published", "")), reverse=True)
