"""打分：LLM 批量打分、关键词兜底、排序"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
import re

from .core import clean, log
from .llm import BudgetExceeded, llm_chat
from .prompts import _system_prompt, wrap_paper_data


def parse_picks(content: str) -> dict[str, dict]:
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))
    picks = obj.get("picks") or obj.get("results") or obj.get("papers") or []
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


def score_heuristic(candidates: list[dict], cfg: dict) -> dict[str, dict]:
    """没有 LLM key 时的兜底打分：关键词命中 + 代码 + 社区热度。"""
    topic_keywords = {t.get("name", ""): [k.lower() for k in (t.get("keywords") or [])]
                      for t in cfg.get("topics") or []}
    out = {}
    for p in candidates:
        title = p["title"].lower()
        abstract = p["abstract"].lower()
        hits_title, hits_abs = [], []
        per_topic: dict[str, int] = {}
        for name in p.get("topics", []):
            for kw in topic_keywords.get(name, []):
                if kw in title:
                    hits_title.append(kw)
                    per_topic[name] = per_topic.get(name, 0) + 2
                elif kw in abstract:
                    hits_abs.append(kw)
                    per_topic[name] = per_topic.get(name, 0) + 1
        score = 3.0 + min(len(set(hits_title)) * 1.5, 3.0) + min(len(set(hits_abs)) * 0.5, 2.0)
        has_code = "github" in (p["comment"] + p["abstract"]).lower() or bool(p.get("github"))
        score += 0.8 if has_code else 0.0
        upvotes = int(p.get("hf_upvotes") or 0)
        score += min(upvotes, 10) * 0.15
        reason = []
        if hits_title:
            reason.append("标题命中 " + "、".join(dict.fromkeys(hits_title)))
        if hits_abs:
            reason.append("摘要命中 " + "、".join(list(dict.fromkeys(hits_abs))[:3]))
        if has_code:
            reason.append("有开源代码")
        if upvotes:
            reason.append(f"HF 社区 {upvotes} 赞")
        out[p["id"]] = {
            "score": round(min(score, 10.0), 2),
            "topic": (max(per_topic, key=per_topic.get) if per_topic
                      else (p.get("topics") or [""])[0]),
            "why": "；".join(reason) or "关键词相关",
            "tags": list(dict.fromkeys(hits_title + hits_abs))[:5],
        }
    return out


def score_with_llm(candidates: list[dict], cfg: dict,
                   section: str = "infra") -> dict[str, dict]:
    llm = cfg.get("llm") or {}
    batch_size = max(1, int(llm.get("batch_size", 40)))
    abstract_chars = int(llm.get("abstract_chars", 900))
    system = _system_prompt(cfg, section)

    results: dict[str, dict] = {}
    # 按 arXiv id 排序后再分批：同一批成员/顺序稳定，摘要分不会因抓取顺序波动
    ordered = sorted(candidates, key=lambda p: str(p["id"]))
    total = len(ordered)
    max_fail = max(1, int(llm.get("max_consecutive_batch_failures", 2)))
    workers = max(1, int(llm.get("concurrency", 4)))
    batches = [ordered[i:i + batch_size] for i in range(0, total, batch_size)]

    def score_batch(batch: list[dict]) -> dict[str, dict]:
        payload = [{
            "id": p["id"],
            "title": p["title"],
            "abstract": p["abstract"][:abstract_chars],
            "categories": p["categories"][:6],
            "comment": p["comment"][:200],
        } for p in batch]
        user_msg = ("请对下面论文逐篇打分。必须覆盖所有 id，只输出 JSON：\n"
                    + wrap_paper_data(json.dumps(payload, ensure_ascii=False)))
        content = llm_chat(cfg, [{"role": "system", "content": system},
                                 {"role": "user", "content": user_msg}])
        return parse_picks(content)

    # 每一波并行 workers 批；按批次顺序处理结果，熔断按顺序统计连续失败
    consecutive_failures = 0
    done = 0
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="score") as pool:
        for wave_start in range(0, len(batches), workers):
            if consecutive_failures >= max_fail:
                log(f"  ! LLM 连续 {consecutive_failures} 批失败，剩余 {total - done} 篇直接用关键词兜底分")
                break
            wave = batches[wave_start:wave_start + workers]
            futures = [pool.submit(score_batch, batch) for batch in wave]
            stop = False
            for batch, future in zip(wave, futures):
                log(f"  LLM 打分 {done + 1}-{done + len(batch)} / {total} …")
                try:
                    results.update(future.result())
                    consecutive_failures = 0
                except BudgetExceeded as e:
                    log(f"  ! {e}；剩余 {total - done} 篇用关键词兜底分")
                    stop = True
                    break
                except Exception as e:  # noqa: BLE001 本批失败降级为兜底分，不中断整条流水线
                    consecutive_failures += 1
                    log(f"  ! 本批 LLM 打分失败（降级为关键词兜底分）：{e}")
                done += len(batch)
            if stop:
                break
    return results


def rank_candidates(candidates: list[dict], cfg: dict, state_meta: dict) -> list[dict]:
    delivery = cfg.get("delivery") or {}
    gap = float(cfg.get("settings", {}).get("topic_diversity_gap", 0.8))
    for p in candidates:
        # 统一的社区/代码加权（LLM 打分和兜底分都适用）
        p["score"] = round(min(p["score"] + min(int(p.get("hf_upvotes") or 0), 10) * 0.1, 10.0), 2)
    ranked = sorted(candidates, key=lambda x: (x["score"], x.get("published", "")), reverse=True)

    # 主题多样性：避免连续两天主推同一个主题
    last_topic = state_meta.get("last_primary_topic")
    if ranked and last_topic:
        head = ranked[0]
        if head.get("pick_topic") == last_topic:
            for cand in ranked[1:]:
                if cand["score"] >= head["score"] - gap and cand.get("pick_topic") != last_topic:
                    log(f"  · 主题多样性：主推从「{head.get('pick_topic')}」换到「{cand.get('pick_topic')}」")
                    ranked.remove(cand)
                    ranked.insert(0, cand)
                    break
    return ranked
