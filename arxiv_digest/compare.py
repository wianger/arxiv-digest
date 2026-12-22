"""横向比较：达标论文放在一起排名次，决定当天推哪几篇。

绝对分在 8 分以上很挤（多篇同分，重复打分的波动比名次之间的差距还大），只按分数取前几名基本是随机的。
这里让模型同时看所有达标论文的精读笔记，直接比较；换几种排列顺序各比一次，取平均名次，抵消位置偏差。
多数轮次都认为不值得推的，当天不推（宁缺毋滥）。

1. 初赛：超过 COMPARE_MAX 篇时分组，每组比一轮，取各组前几名，保证备选池里的论文每天都真的参加比较；
2. 决赛：COMPARE_ROUNDS 轮，按精读笔记比；
3. 标杆线：决赛前 ANCHOR_POOL 名和公认的好论文（anchors.json）混在一起、隐去标题再比，对标杆的胜率
   不到线的当天不推。只和同方向的标杆比，每个方向单独定线（各方向标杆的强弱不同，统一一条线会偏心）。相对名次总有第一，这一步才回答「够不够好」；
4. 终审：过线的前 FINAL_READ 名重读全文、放在一起挑毛病，定最后的顺序。
"""
from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .core import log
from .fulltext import blind_front_matter, load_fulltext
from .llm import budget_left, llm_json, llm_ready
from .prompts import _compare_prompt, _final_prompt, wrap_paper_data

COMPARE_MAX = 40       # 一次最多放在一起比多少篇，超过就先分组初赛
COMPARE_ROUNDS = 3
ANCHOR_POOL = 12       # 决赛前几名参加标杆线
ANCHOR_ROUNDS = 4      # 标杆线比几轮；有论文离线不到 ANCHOR_MARGIN 的，那一组加赛同样多轮
ANCHOR_MARGIN = 0.15
FINAL_READ = 6         # 过线的前几名重读全文
FINAL_CHARS = 60000    # 终审时每篇最多给多少字符（正文基本都在里面，截掉的是附录）
FINAL_MIN_BUDGET = 240  # 运行时间剩不到这么多秒就不做终审
MIN_FIELD = 12         # 至少这么多篇一起比，才记「排在后半区」
MIN_COVERAGE = 0.8  # 一轮至少要排出这么多比例的论文才算数


def _note(paper: dict, label: str) -> dict:
    """给模型看的精读笔记。不给分数，免得它照抄原来的排序；不给会议名，免得它只看名气。"""
    deep = paper.get("deep") or {}
    return {
        "id": label, "title": paper["title"],
        **{k: deep.get(k) or "" for k in ("problem", "summary", "highlights", "evidence", "limitations")},
        "assessment": {k: v.get("reason") or "" for k, v in (deep.get("rubric") or {}).items()},
    }


def parse_comparison(content: str, ids: set[str]) -> tuple[list[str], set[str]]:
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))
    ranking = [i for i in dict.fromkeys(str(i) for i in obj.get("ranking") or []) if i in ids]
    if len(ranking) < len(ids) * MIN_COVERAGE:  # 论文多时偶尔漏一两篇，不必整轮作废
        raise ValueError(f"ranking 必须包含每篇论文的 id 各一次（{len(ids)} 篇里只有 {len(ranking)} 篇）")
    return ranking, {str(i) for i in obj.get("not_worth") or []} & ids


def _orders(papers: list[dict]) -> list[list[dict]]:
    """几种固定的排列：正序、倒序、按 id 哈希打乱（重跑结果一致）。"""
    shuffled = sorted(papers, key=lambda p: hashlib.sha256(p["id"].encode()).hexdigest())
    return [papers, papers[::-1], shuffled][:COMPARE_ROUNDS]


def _one_round(cfg: dict, order: list[dict], system: str, note=_note) -> tuple[list[str], set[str]]:
    labels = {f"P{i}": p["id"] for i, p in enumerate(order, 1)}  # 短编号：长 id 容易抄错
    notes = json.dumps([note(p, label) for label, p in zip(labels, order, strict=True)], ensure_ascii=False)
    ranking, weak = llm_json(cfg, [{"role": "system", "content": system},
                                   {"role": "user", "content": wrap_paper_data(notes) + "\n\n请按系统提示输出 JSON。"}],
                             lambda content: parse_comparison(content, set(labels)))
    return [labels[i] for i in ranking], {labels[i] for i in weak}


def _run_rounds(jobs: list) -> list:
    """并行跑几轮比较，失败的那轮为 None（比较失败时退回原来的顺序，不影响出日报）。"""
    results = []
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="compare") as executor:
        for future in [executor.submit(_one_round, *job) for job in jobs]:
            try:
                results.append(future.result())
            except Exception as e:  # noqa: BLE001
                log(f"  ! 横向比较有一轮失败：{e}")
                results.append(None)
    return results


def _merge(papers: list[dict], rounds: list) -> tuple[list[dict], set[str], dict[str, float]]:
    """几轮名次取平均。某一轮漏掉的论文只按其他轮次算；每轮都漏掉的排最后。名次相同时保持原来的先后。"""
    places = {p["id"]: [r.index(p["id"]) for r, _ in rounds if p["id"] in r] for p in papers}
    place = {pid: sum(x) / len(x) if x else len(papers) for pid, x in places.items()}
    weak = {pid for pid in places if sum(pid in w for _, w in rounds) * 2 > len(rounds)}
    return sorted(papers, key=lambda p: place[p["id"]]), weak, place


def _preliminary(cfg: dict, ranked: list[dict], system: str) -> tuple[list[dict], list[dict]]:
    """分组初赛：返回 (进决赛的, 落选的)。按分数蛇形分组，各组实力接近。"""
    if len(ranked) <= COMPARE_MAX:
        return ranked, []
    n = -(-len(ranked) // COMPARE_MAX)
    groups = [ranked[i::n] for i in range(n)]
    quota = COMPARE_MAX // n
    finalists, out = [], []
    for group, result in zip(groups, _run_rounds([(cfg, _orders(g)[-1], system) for g in groups]), strict=True):
        ordered = _merge(group, [result])[0] if result else group
        finalists += ordered[:quota]
        out += [(i, p) for i, p in enumerate(ordered[quota:])]
    log(f"[比较] {len(ranked)} 篇分 {n} 组初赛，各取前 {quota} 名")
    return finalists, [p for _, p in sorted(out, key=lambda x: x[0])]


def load_anchors(section: str, focus: str = "") -> dict[str, dict]:
    """focus 是专题名：有专属标杆的专题只用自己的那一组，没有的用所属板块的。
    {方向: {"bar": 胜率线, "papers": 标杆的精读笔记（用和日报同样的流程读出来的）}}。

    bar 是 2026-12-22 用 91 篇真实论文按方向校准的：取高分论文和低分论文的胜率之间的位置。
    换标杆、改比较提示词或换模型后要重新校准。专属标杆的线是人定的（胜率和全文分对不上，没法校准）。"""
    data = json.loads(Path(__file__).with_name("anchors.json").read_text(encoding="utf-8"))
    own = (data.get("focus") or {}).get(focus)
    return {focus: own} if own else data.get(section) or {}


def _anchor_topic(paper: dict, topics: list[str]) -> str:
    """论文归到哪个方向；认不出来的归第一个。"""
    for name in (paper.get("pick_topic"), (paper.get("deep") or {}).get("topic"), *(paper.get("topics") or [])):
        for topic in topics:
            if topic in str(name or ""):
                return topic
    return topics[0]


def _blind_note(paper: dict, label: str) -> dict:
    """标杆太有名，看到标题就会被认出来。"""
    return {k: v for k, v in _note(paper, label).items() if k != "title"}


def _anchor_gate(cfg: dict, papers: list[dict], section: str, extra_interests: str = "",
                 focus: str = "") -> tuple[list[dict], list[dict]]:
    """返回 (过线的, 没过线的)，各自保持原来的顺序。标杆按整个板块选时，提示词不带专题说明。
    没有标杆或比较失败的那一组全部放行。"""
    anchors = load_anchors(section, focus)
    if not papers or not anchors:
        return papers, []
    groups: dict[str, list[dict]] = {}
    for paper in papers:
        groups.setdefault(_anchor_topic(paper, list(anchors)), []).append(paper)
    system = _compare_prompt(section, extra_interests if focus in anchors else "")
    wins: dict[str, list[float]] = {p["id"]: [] for p in papers}
    rivals = {t: [a for a in anchors[t]["papers"] if a["id"] not in wins] for t in groups}

    def rate(paper: dict) -> float | None:
        got = wins[paper["id"]]
        return sum(got) / len(got) if len(got) >= 2 else None

    def play(topics: list[str], start: int) -> None:
        jobs = [(t, sorted(groups[t] + rivals[t], key=lambda p: hashlib.sha256(f"{i}{p['id']}".encode()).hexdigest()))
                for t in topics for i in range(start, start + ANCHOR_ROUNDS)]
        results = _run_rounds([(cfg, order, system, _blind_note) for _, order in jobs])
        for (topic, _), result in zip(jobs, results, strict=True):
            ranking = result[0] if result else []
            present = [a["id"] for a in rivals[topic] if a["id"] in ranking]
            for paper in groups[topic]:
                if present and paper["id"] in ranking:
                    mine = ranking.index(paper["id"])
                    wins[paper["id"]].append(sum(mine < ranking.index(a) for a in present) / len(present))

    play(list(groups), 0)
    close = [t for t, group in groups.items()
             if any((r := rate(p)) is not None and abs(r - anchors[t]["bar"]) < ANCHOR_MARGIN for p in group)]
    if close:
        play(close, ANCHOR_ROUNDS)
    failed = []
    log("[标杆] 和同方向的标杆比较，胜率过线才推：")
    for topic, group in groups.items():
        for paper in group:
            r, bar = rate(paper), anchors[topic]["bar"]
            if r is None:
                log(f"  · 没比成，放行 · {paper['title'][:70]}")
                continue
            paper["anchor_rate"] = round(r, 2)
            if r < bar:
                failed.append(paper["id"])
            log(f"  · 胜率 {r:.0%}（线 {bar:.0%}）{'✗' if r < bar else '✓'} · {topic} · {paper['title'][:70]}")
    return [p for p in papers if p["id"] not in failed], [p for p in papers if p["id"] in failed]


def _final_review(cfg: dict, top: list[dict], section: str, extra_interests: str) -> tuple[list[dict], set[str]]:
    """前几名重读全文再定顺序。取不到全文的保持决赛的名次；时间不够或模型出错时保持决赛的顺序。"""
    if len(top) < 2 or budget_left() < FINAL_MIN_BUDGET:
        return top, set()
    texts: dict[str, str] = {}
    for paper in top:
        if budget_left() < FINAL_MIN_BUDGET:
            log("[终审] 时间不够，保持决赛的顺序")
            return top, set()
        try:
            got = load_fulltext(paper, [])
        except Exception as e:  # noqa: BLE001
            log(f"  ! 终审取全文失败 {paper['id']}：{e}")
            got = None
        if got:
            texts[paper["id"]] = blind_front_matter(got[0], paper["title"])[:FINAL_CHARS]
    read = [p for p in top if p["id"] in texts]
    if len(read) < 2:
        log("[终审] 取不到全文，保持决赛的顺序")
        return top, set()

    def note(paper: dict, label: str) -> dict:
        return {"id": label, "title": paper["title"], "fulltext": texts[paper["id"]]}
    system = _final_prompt(section, extra_interests)
    rounds = [r for r in _run_rounds([(cfg, order, system, note) for order in (read, read[::-1])]) if r]
    if len(rounds) < 2:
        log("[终审] 有效轮次不足，保持决赛的顺序")
        return top, set()
    ordered, weak, place = _merge(read, rounds)
    log(f"[终审] 前 {len(top)} 名重读全文（取到 {len(texts)} 篇）后的顺序：")
    queue = iter(ordered)  # 只在读到全文的论文之间换位置，没读到的留在原位
    ordered = [next(queue) if p["id"] in texts else p for p in top]
    for paper in ordered:
        if paper["id"] not in texts:
            log(f"  · 没取到全文，保持原位 · {paper['title'][:70]}")
            continue
        log(f"  · 平均名次 {place[paper['id']] + 1:.1f} · {paper['title'][:70]}"
            + ("（不值得推）" if paper["id"] in weak else ""))
    return ordered, weak


def compare_papers(cfg: dict, ranked: list[dict], section: str,
                   extra_interests: str = "", focus: str = "") -> tuple[list[dict], list[dict]]:
    """ranked：达标论文，按分数从高到低。返回 (今天可以推的，按名次排好, 今天不推的)。
    比较不成（没配置模型、时间不够、输出不对）时原样返回。

    同时在论文上记 standing（0 最好、1 最差）和 low_days（连续几天排在后半区），备选池用（见 backlog.py）。"""
    if not ranked or not llm_ready(cfg):
        return ranked, []
    system = _compare_prompt(section, extra_interests)
    pool, tail = _preliminary(cfg, ranked, system)
    rounds = [r for r in _run_rounds([(cfg, order, system) for order in _orders(pool)]) if r]
    if len(rounds) < 2:
        log("[比较] 有效轮次不足，按全文分排序")
        return ranked, []
    ordered, weak_ids, place = _merge(pool, rounds)
    log(f"[比较] {len(pool)} 篇达标论文比较 {len(rounds)} 轮，{len(weak_ids)} 篇今天不值得推；前几名：")
    for paper in ordered[:5]:
        log(f"  · 平均名次 {place[paper['id']] + 1:.1f} · {paper['score']} 分 · {paper['title'][:70]}")
    good = [p for p in ordered if p["id"] not in weak_ids]
    passed, failed = _anchor_gate(cfg, good[:ANCHOR_POOL], section, extra_interests, focus)
    # 没参加标杆线的（名次更靠后）当天也不推，留在备选池里
    rest = failed + good[ANCHOR_POOL:]
    top, final_weak = _final_review(cfg, passed[:FINAL_READ], section, extra_interests)
    good = [p for p in top if p["id"] not in final_weak] + passed[FINAL_READ:]
    weak = [p for p in top if p["id"] in final_weak] + rest + [p for p in ordered if p["id"] in weak_ids] + tail
    total = len(good) + len(weak)
    for i, paper in enumerate(good + weak):
        paper["standing"] = round(i / total, 3)
        # 只有几篇的时候，排在后半区说明不了什么
        paper["low_days"] = int(paper.get("low_days") or 0) + 1 if total >= MIN_FIELD and i * 2 >= total else 0
    return good, weak
