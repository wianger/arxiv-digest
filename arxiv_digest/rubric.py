"""精读打分细则：分项定义、分档锚点、红旗项、代码加权总分，以及论文卡片。

精读时模型按分项打分并给出依据，总分由这里按权重计算；命中任一红旗项总分封顶。
提示词里的细则文字也由这里生成，保证权重 / 锚点只有一份来源。
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .core import clean

RED_FLAG_CAP = 5.0

RUBRICS: dict[str, dict] = {
    "infra": {
        "items": [
            {"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.40,
             "ask": "核心机制是什么、是否真的解决了底层问题、能否迁移到读者自己的系统",
             "anchors": ["9-10：提出新的、具体且可迁移的底层机制，并讲清为什么有效",
                         "7-8：机制具体，但增量有限或适用面较窄",
                         "5-6：主要是已有机制的组合或调参",
                         "≤4：看不出可辨识的系统机制"]},
            {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25,
             "ask": "是否属于 AI Infra 栈（LLM serving、分布式训练、编译/kernel、GPU/加速器、"
                    "agent runtime/沙箱、存储/网络），是否贴合读者画像",
             "anchors": ["9-10：正中读者画像的核心方向",
                         "7-8：属于 AI Infra 栈，但不在读者核心兴趣上",
                         "5-6：部分相关",
                         "≤4：只是沾边"]},
            {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.20,
             "ask": "有无真实系统测量、合理 baseline、消融；数据是否支持结论",
             "anchors": ["9-10：真实硬件 / 真实系统测量，强 baseline，有消融",
                         "7-8：有真实测量，但 baseline 或消融不全",
                         "5-6：只有仿真或小规模实验",
                         "≤4：没有可信实验，或数据撑不起结论"],
             "note": "编译器 / 运行时基础设施类工作（IR、抽象层、工具链、内存管理抽象）若提出了"
                     "被广泛采用的机制或抽象，本项按设计论证与采用情况评，不唯实验规模"},
            {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15,
             "ask": "相对已有工作的实质增量",
             "anchors": ["9-10：新问题或新的方法范式",
                         "7-8：相对最近工作有明确的实质增量",
                         "5-6：增量较小",
                         "≤4：基本是已有工作的复现或拼装"]},
        ],
        "red_flags": [
            {"key": "orchestration", "label": "上层编排 / prompt 工程 / 多智能体对话协议 / 纯 agent 榜单"},
            {"key": "no_mechanism", "label": "只说提出了新框架，正文里没有具体机制"},
            {"key": "off_stack", "label": "与底层系统无关的纯应用、纯对齐或纯训练技巧"},
        ],
    },
    "ai": {
        "items": [
            {"key": "insight", "label": "核心洞察", "short": "洞察", "weight": 0.40,
             "ask": "核心贡献是什么、是否有真正新的理解或机制、能否迁移",
             "anchors": ["9-10：提出重要的新理解或新机制，可迁移到其他问题",
                         "7-8：有清楚的洞察，但适用面有限",
                         "5-6：主要是已有方法的组合或调参",
                         "≤4：没有可辨识的洞察"]},
            {"key": "importance", "label": "重要性", "short": "重要", "weight": 0.25,
             "ask": "对 AI 领域的潜在影响：新能力、新范式、重要的负面结果、开启新方向",
             "anchors": ["9-10：可能改变该方向的做法",
                         "7-8：对一个活跃子方向有明确价值",
                         "5-6：跟风式改进",
                         "≤4：影响很小"]},
            {"key": "experiments", "label": "实验与证据", "short": "证据", "weight": 0.20,
             "ask": "baseline 是否强且公平、消融是否充分、可否复现、数据是否支持结论",
             "anchors": ["9-10：强 baseline、充分消融、可复现",
                         "7-8：证据基本充分，但有缺口",
                         "5-6：设置偏弱或讨巧",
                         "≤4：证据撑不起结论"]},
            {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15,
             "ask": "相对已有工作的实质增量",
             "anchors": ["9-10：新问题或新的方法范式",
                         "7-8：相对最近工作有明确的实质增量",
                         "5-6：增量较小",
                         "≤4：基本是已有工作的复现或拼装"]},
        ],
        "red_flags": [
            {"key": "prompt_trick", "label": "prompt 小技巧 / 角色扮演 / 无实质增量的多智能体对话拼接"},
            {"key": "leaderboard", "label": "纯排行榜刷分或纯应用 demo"},
            {"key": "no_mechanism", "label": "只说提出了新框架，正文里没有具体机制"},
            {"key": "dataset_only", "label": "纯数据集 / 工具介绍，没有新的洞察"},
        ],
    },
}


def rubric_for(section: str) -> dict:
    return RUBRICS["ai" if section == "ai" else "infra"]


def rubric_prompt_block(section: str) -> str:
    """提示词里的「分项打分」说明：分项、权重、分档锚点、红旗项。"""
    spec = rubric_for(section)
    lines = ["按以下分项分别打分（0-10，可给小数），每项给一句依据，依据要引用正文里的具体内容"
             "（机制名、实验设置、数字）。总分由程序按权重计算，你不需要自己加权：", ""]
    for item in spec["items"]:
        lines.append(f"- {item['key']}（{item['label']}，权重 {int(item['weight'] * 100)}%）："
                     f"{item['ask']}")
        lines += [f"    {a}" for a in item["anchors"]]
        if item.get("note"):
            lines.append(f"    注意：{item['note']}")
    lines += ["", f"红旗项（命中任意一项，总分封顶 {RED_FLAG_CAP:g} 分；没有就输出空列表）："]
    lines += [f"- {flag['key']}：{flag['label']}" for flag in spec["red_flags"]]
    return "\n".join(lines)


def rubric_json_example(section: str) -> str:
    items = ", ".join(f'"{i["key"]}": {{"score": 8, "reason": "一句依据（<=50字）"}}'
                      for i in rubric_for(section)["items"])
    return '"rubric": {' + items + '}, "red_flags": [], "overall": 8.2'


def _num(value) -> float | None:
    try:
        return max(0.0, min(10.0, float(value)))
    except (TypeError, ValueError):
        return None


def parse_rubric(obj: dict, section: str) -> tuple[dict, list[str]] | None:
    """从模型输出里取分项分和红旗项；分项缺失或不是数字时返回 None。"""
    raw = obj.get("rubric")
    if not isinstance(raw, dict):
        return None
    spec = rubric_for(section)
    out: dict = {}
    for item in spec["items"]:
        entry = raw.get(item["key"])
        if isinstance(entry, dict):
            score, reason = _num(entry.get("score")), clean(str(entry.get("reason") or ""))
        else:
            score, reason = _num(entry), ""
        if score is None:
            return None
        out[item["key"]] = {"score": round(score, 2), "reason": reason[:120]}
    known = {f["key"] for f in spec["red_flags"]}
    flags = obj.get("red_flags") or []
    if isinstance(flags, str):
        flags = [flags]
    red = [str(f).strip() for f in flags if str(f).strip() in known]
    return out, list(dict.fromkeys(red))


def weighted_score(rubric: dict, red_flags: list[str], section: str) -> float:
    """分项加权总分，保留两位小数（四舍五入）。

    用 Decimal 计算：浮点 sum() 在 Python 3.12 起改为补偿求和，同样的分项在不同 Python
    版本上可能差 0.01（例如 8.575 → 8.58 / 8.57），阈值附近会影响是否入选。"""
    total = sum((Decimal(str(item["weight"])) * Decimal(str(rubric[item["key"]]["score"]))
                 for item in rubric_for(section)["items"]), Decimal(0))
    if red_flags:
        total = min(total, Decimal(str(RED_FLAG_CAP)))
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def uncapped_score(rubric: dict, section: str) -> float:
    """不考虑红旗封顶的加权分（红旗校验时对照用）。"""
    return weighted_score(rubric, [], section)


def rubric_rows(deep: dict | None, section: str) -> list[dict]:
    """渲染用：[{key, label, short, weight, score, reason}]；没有分项时返回空列表。"""
    rubric = (deep or {}).get("rubric") or {}
    if not rubric:
        return []
    rows = []
    for item in rubric_for(section)["items"]:
        entry = rubric.get(item["key"])
        if not entry:
            return []
        rows.append({"key": item["key"], "label": item["label"], "short": item["short"],
                     "weight": item["weight"], "score": float(entry["score"]),
                     "reason": entry.get("reason") or ""})
    return rows


def red_flag_labels(deep: dict | None, section: str) -> list[str]:
    names = {f["key"]: f["label"] for f in rubric_for(section)["red_flags"]}
    return [names.get(k, k) for k in ((deep or {}).get("red_flags") or [])]


def text_bar(score: float, width: int = 10) -> str:
    filled = max(0, min(width, int(round(score / 10 * width))))
    return "█" * filled + "░" * (width - filled)


def rubric_bar_lines(deep: dict | None, section: str) -> list[str]:
    """纯文本条形（TG <code> 块 / 日志用）：「机制 ████████░░ 8.5」。"""
    return [f"{r['short']} {text_bar(r['score'])} {r['score']:g}"
            for r in rubric_rows(deep, section)]


def rubric_inline(deep: dict | None, section: str) -> str:
    """一行摘要（Markdown 日报用）：「机制 8.5 · 契合 7 · 实验 6 · 新意 8」。"""
    return " · ".join(f"{r['short']} {r['score']:g}" for r in rubric_rows(deep, section))


def paper_card(paper: dict) -> dict:
    """论文卡片：日报、周报、论文库和以后的静态站点共用的结构化结果。"""
    deep = paper.get("deep") or {}
    section = "ai" if str(paper.get("section") or "infra") == "ai" else "infra"
    pid = str(paper.get("id") or "")
    return {
        "id": pid,
        "title": paper.get("title") or "",
        "url": paper.get("url") or f"https://arxiv.org/abs/{pid}",
        "pdf": paper.get("pdf") or f"https://arxiv.org/pdf/{pid}",
        "code": paper.get("github") or "",
        "venue": paper.get("venue") or "",
        "section": section,
        "topic": paper.get("pick_topic") or deep.get("topic") or paper.get("topic") or "",
        "tags": paper.get("pick_tags") or paper.get("tags") or [],
        "score": paper.get("score"),
        "score_source": paper.get("score_source") or ("deep" if deep else "abstract"),
        "model_score": deep.get("model_score"),
        "rubric": rubric_rows(deep, section),
        "red_flags": red_flag_labels(deep, section),
        "verdict": paper.get("pick_why") or deep.get("verdict") or paper.get("why") or "",
        "problem": deep.get("problem") or "",
        "summary": deep.get("summary") or paper.get("summary") or "",
        "method": deep.get("highlights") or paper.get("highlights") or [],
        "results": deep.get("evidence") or paper.get("evidence") or "",
        "limitations": deep.get("limitations") or paper.get("limitations") or "",
        "takeaway": deep.get("takeaway") or "",
    }
