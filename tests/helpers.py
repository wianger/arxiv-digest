"""测试公共工具：仓库路径、论文样例、跨模块 patch。"""
from __future__ import annotations

import json
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arxiv_digest.rubric import RUBRICS  # noqa: E402

_DEFAULT = object()


def _find_original(name: str):
    """名字在 arxiv_digest 包里的原始对象（定义它的那个模块里的值）。"""
    for mod_name, module in sorted(sys.modules.items()):
        if mod_name.startswith("arxiv_digest") and module is not None and name in vars(module):
            return getattr(module, name)
    raise AttributeError(f"arxiv_digest 里没有 {name}")


@contextmanager
def patch_all(name, new=_DEFAULT, **kwargs):
    """在所有引用了 name 的模块里同时替换它（包内模块、测试模块、daily 入口）。

    同一个函数被多个模块各自 from-import，只 patch 定义处影响不到其他调用方。
    用法同 mock.patch.object(module, name, ...)；不传 new 时替换成 MagicMock(**kwargs)。
    """
    original = _find_original(name)
    replacement = mock.MagicMock(**kwargs) if new is _DEFAULT else new
    with ExitStack() as stack:
        for mod_name, module in list(sys.modules.items()):
            if module is None or not (mod_name.startswith(("arxiv_digest", "test_", "helpers"))
                                      or mod_name == "daily"):
                continue
            if vars(module).get(name, _DEFAULT) is original:
                stack.enter_context(mock.patch.object(module, name, replacement))
        yield replacement


def make_paper(**overrides):
    paper = {
        "id": "2610.12345",
        "title": "Sandboxing Long-Running Agents",
        "abstract": "We build a microVM sandbox.",
        "authors": ["A", "B", "C", "D"],
        "categories": ["cs.OS", "cs.AI"],
        "primary_category": "cs.OS",
        "comment": "OSDI 2026; code at github.com/x/y",
        "url": "https://arxiv.org/abs/2610.12345",
        "pdf": "https://arxiv.org/pdf/2610.12345",
        "github": "https://github.com/x/y",
        "score": 8.4,
        "pick_why": "可快照 microVM，启动 9ms",
        "pick_topic": "Agent Runtime / Sandbox",
        "pick_tags": ["sandbox", "microVM"],
        "deep": {
            "score": 8.4,
            "verdict": "可快照 microVM，启动 9ms",
            "highlights": ["CRIU 快照", "预热内存池"],
            "evidence": "9ms vs 120ms；64 并发 2.1x",
            "limitations": "仅 x86",
            "topic": "Agent Runtime / Sandbox",
        },
    }
    paper.update(overrides)
    return paper


def rubric_deep(section="infra", scores=None, flags=()):
    """按分项细则格式构造一段精读输出 JSON。"""
    keys = [i["key"] for i in RUBRICS[section]["items"]]
    scores = scores or ((9, 8, 7, 8, 6) if section == "ai" else (9, 8, 7, 6))
    return json.dumps({
        "rubric": {k: {"score": s, "reason": f"{k} 依据"} for k, s in zip(keys, scores, strict=True)},
        "red_flags": list(flags), "overall": 7.9, "problem": "p", "summary": "s",
        "verdict": "v", "highlights": ["h"], "evidence": "e", "limitations": "l",
        "takeaway": "t", "topic": "x"})
