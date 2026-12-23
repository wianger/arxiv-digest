"""横向比较：名次合并、不值得推的、失败回退；没评完时的接续窗口"""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from arxiv_digest.backlog import best_backlog, merge_held, write_backlog_page
from arxiv_digest.compare import compare_papers, parse_comparison
from arxiv_digest.context import Thresholds
from arxiv_digest.pipeline import _update_resume, prepare_run, topic_start
from arxiv_digest.scoring import score_with_llm
from arxiv_digest.stages import select_picks
from arxiv_digest.store import save_doc
from helpers import make_paper, patch_all

CFG = {"llm": {"api_key": "k"}}


def setUpModule():
    """默认取不到全文（不做终审），也没有标杆，绝不联网；测这两步的用例自己再换。"""
    patcher = patch_all("load_fulltext", return_value=None)
    anchors = patch_all("load_anchors", return_value={})
    for p in (patcher, anchors):
        p.__enter__()
        unittest.addModuleCleanup(p.__exit__, None, None, None)


def _papers(n=5):
    return [make_paper(id=f"p{i}", title=f"Paper {i}", section="infra", score=9 - i / 10) for i in range(n)]


def _reply(best, weak=(), seen=None):
    """假模型：best 排最前，其余按收到的顺序（模拟位置偏差）。"""
    def chat(cfg, messages, **kw):
        user = messages[-1]["content"]
        notes = json.loads(re.search(r"<paper>\n(.*)\n</paper>", user, re.S).group(1))
        if seen is not None:
            seen.append(notes)
        label = {"p" + n["title"].split()[-1]: n["id"] for n in notes}
        return json.dumps({"ranking": [label[i] for i in best] + [v for k, v in label.items() if k not in best],
                           "not_worth": [label[i] for i in weak]})
    return chat


def _reply_present(best):
    """同 _reply，但 best 里不在这一组的跳过（分组初赛用）。"""
    def chat(cfg, messages, **kw):
        user = messages[-1]["content"]
        return _reply([b for b in best if f'"Paper {b[1:]}"' in user])(cfg, messages)
    return chat


class CompareTest(unittest.TestCase):
    def test_direct_comparison_beats_score_order(self):
        seen: list = []
        with patch_all("llm_chat", _reply(["p4", "p2"], seen=seen)):
            ranked, weak = compare_papers(CFG, _papers(), "infra")
        self.assertEqual([p["id"] for p in ranked][:2], ["p4", "p2"])
        self.assertEqual((len(ranked), weak), (5, []))
        self.assertEqual(len({tuple(n["title"] for n in notes) for notes in seen}), 3)   # 三轮顺序不同
        self.assertFalse({"score", "venue", "comment"} & set(seen[0][0]))               # 不看原来的分数和会议名气

    def test_not_worth_needs_majority_and_is_not_pushed(self):
        ctx = SimpleNamespace(cfg={**CFG, "topics": []}, local_today="2026-12-22", args=SimpleNamespace(dry_run=True))
        with patch_all("llm_chat", _reply([], weak=["p0", "p1", "p2"])):
            sel = select_picks(ctx, _papers(4), Thresholds(8.0, 8.0))
        self.assertEqual([p["id"] for p in sel.picks], ["p3"])                         # 宁缺毋滥，不凑满 3 篇
        self.assertEqual({p["id"] for p in sel.overflow}, {"p0", "p1", "p2"})
        calls = iter([["p0"], [], []])
        with patch_all("llm_chat", lambda *a, **k: _reply([], weak=next(calls))(*a, **k)):
            self.assertEqual(compare_papers(CFG, _papers(), "infra")[1], [])           # 只有一轮这么说，不算

    def test_falls_back_to_score_order(self):
        papers = _papers()
        with patch_all("llm_chat", side_effect=RuntimeError("down")):
            self.assertEqual(compare_papers(CFG, papers, "infra"), (papers, []))
        with patch_all("llm_chat") as chat:
            self.assertEqual(compare_papers({}, papers, "infra"), (papers, []))
        chat.assert_not_called()

    def test_ranking_may_miss_a_few_but_not_many(self):
        ids = {f"P{i}" for i in range(10)}
        nine = sorted(ids)[:9]
        self.assertEqual(parse_comparison(json.dumps({"ranking": nine + ["P0", "bogus"]}), ids)[0], nine)
        with self.assertRaises(ValueError):
            parse_comparison(json.dumps({"ranking": nine[:7]}), ids)


class FinalReviewTest(unittest.TestCase):
    def _final(self, prelim, final, weak=()):
        """笔记阶段把 prelim 排前面，读全文后把 final 排前面。"""
        def chat(cfg, messages, **kw):
            full = "flaws" in messages[0]["content"]
            return _reply(final if full else prelim, weak if full else ())(cfg, messages)
        return chat

    def test_full_text_decides_the_top(self):
        with patch_all("llm_chat", self._final(["p7", "p6"], ["p3", "p7"], weak=["p6"])), \
                patch_all("load_fulltext", return_value=("full text " * 20000, "html", [])) as load:
            ranked, weak = compare_papers(CFG, _papers(9), "infra")
        self.assertEqual([p["id"] for p in ranked][:2], ["p3", "p7"])
        self.assertEqual([p["id"] for p in weak], ["p6"])               # 核对全文后站不住的不推
        self.assertEqual(load.call_count, 6)                             # 只重读前 6 名
        self.assertEqual(len(ranked) + len(weak), 9)

    def test_papers_without_full_text_keep_their_place(self):
        def load(paper, reasons):
            return None if paper["id"] == "p0" else ("t" * 9000, "html", [])
        with patch_all("llm_chat", self._final(["p0", "p1", "p2"], ["p4"])), patch_all("load_fulltext", load):
            ranked, _ = compare_papers(CFG, _papers(5), "infra")
        self.assertEqual([p["id"] for p in ranked][:2], ["p0", "p4"])

    def test_short_of_time_keeps_the_note_based_order(self):
        with patch_all("llm_chat", self._final(["p4"], ["p0"])), patch_all("budget_left", return_value=100), \
                patch_all("load_fulltext") as load:
            self.assertEqual(compare_papers(CFG, _papers(), "infra")[0][0]["id"], "p4")
        load.assert_not_called()

    def test_large_backlog_is_compared_in_groups(self):
        papers = _papers(100)
        with patch_all("llm_chat", _reply_present(["p99"])):              # 分数最低的也有机会冒出来
            ranked, weak = compare_papers(CFG, papers, "infra")
        self.assertEqual(ranked[0]["id"], "p99")
        self.assertEqual(sorted(p["id"] for p in ranked + weak), sorted(p["id"] for p in papers))  # 一篇不丢、不重复


class AnchorGateTest(unittest.TestCase):
    """假模型按 summary 里的实力值排（大的在前）；每个方向 4 篇标杆，实力 0-3。"""
    ANCHORS = {t: {"bar": bar, "papers": [make_paper(id=f"{t}{i}", deep={"summary": f"anchor-{t} {i}"})
                                          for i in range(4)]} for t, bar in (("Serving", 0.5), ("Sandbox", 0.8))}

    def _run(self, papers, noise=lambda n: 0, **patches):
        self.calls = []

        def chat(cfg, messages, **kw):
            notes = json.loads(re.search(r"<paper>\n(.*)\n</paper>", messages[-1]["content"], re.S).group(1))
            kinds = {n["summary"].split()[0] for n in notes if n["summary"].startswith("anchor")}
            shift = 0
            if kinds:
                self.assertTrue(all("title" not in n for n in notes))        # 隐去标题
                self.assertEqual(len(kinds), 1)                                # 只和同方向的标杆比
                self.calls.append(kinds)
                shift = noise(len(self.calls))
            return json.dumps({"ranking": [n["id"] for n in sorted(notes, key=lambda n: -(
                float(n["summary"].split()[-1]) + (0 if n["summary"].startswith("anchor") else shift)))]})
        with patch_all("llm_chat", chat), patch_all("load_anchors", return_value=self.ANCHORS):
            return compare_papers(CFG, papers, "infra")

    @staticmethod
    def _papers(*specs):
        return [make_paper(id=f"p{i}", title=f"Paper {i}", section="infra", score=9 - i / 10, pick_topic=topic,
                           deep={"summary": f"paper {s}"}) for i, (topic, s) in enumerate(specs)]

    def test_each_topic_has_its_own_bar(self):
        ranked, weak = self._run(self._papers(("Serving", 2.5), ("Sandbox", 2.6), ("Serving", 0.5), ("Sandbox", 9)))
        self.assertEqual({p["id"] for p in ranked}, {"p0", "p3"})            # 同样赢 3/4：Serving 过线，Sandbox 不过
        self.assertEqual({p["id"]: p["anchor_rate"] for p in weak}, {"p1": 0.75, "p2": 0.25})

    def test_close_calls_get_extra_rounds(self):
        self._run(self._papers(("Serving", 9)))
        self.assertEqual(len(self.calls), 4)                                   # 离线远：不加赛
        # 前 4 轮发挥失常（胜率 50% 压线），加赛后按全部 8 轮算
        ranked, _ = self._run(self._papers(("Serving", 1.5)), noise=lambda n: 2 if n > 4 else 0)
        self.assertEqual(len(self.calls), 8)
        self.assertEqual(ranked[0]["anchor_rate"], 0.75)

    def test_unknown_topic_and_failed_rounds(self):
        ranked, _ = self._run(self._papers(("KV Cache", 9)))
        self.assertEqual(len(ranked), 1)                                       # 认不出方向的归第一组，不报错

        def chat(cfg, messages, **kw):
            if '"title"' not in messages[-1]["content"]:
                raise RuntimeError("down")
            return _reply([])(cfg, messages)
        with patch_all("llm_chat", chat), patch_all("load_anchors", return_value=self.ANCHORS):
            self.assertEqual(len(compare_papers(CFG, _papers(3), "infra")[0]), 3)   # 没比成就放行

    def test_papers_outside_the_gate_are_not_used_to_fill_up(self):
        with patch_all("ANCHOR_POOL", 2):
            ranked, weak = self._run(self._papers(*[("Serving", s) for s in (9, 0.5, 0.4, 0.3)]))
        self.assertEqual([p["id"] for p in ranked], ["p0"])
        self.assertEqual({p["id"] for p in weak}, {"p1", "p2", "p3"})

    def test_shipped_anchors_match_the_configured_topics(self):
        import tomllib

        from arxiv_digest import compare
        from helpers import ROOT
        data = json.loads(Path(compare.__file__).with_name("anchors.json").read_text(encoding="utf-8"))
        topics = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))["topics"]
        for section, size in (("infra", 4), ("ai", 8)):
            self.assertEqual(set(data[section]), {t["name"] for t in topics if t.get("section", "infra") == section})
            for group in data[section].values():
                self.assertEqual(len(group["papers"]), size)
                self.assertTrue(0 < group["bar"] < 1)
                self.assertTrue(all(a["deep"]["summary"] and a["deep"]["rubric"] for a in group["papers"]))


class BacklogTest(unittest.TestCase):
    def test_retires_only_after_ten_low_days_and_stays_listed(self):
        held: dict = {}
        retired: dict = {}
        paper = {**make_paper(id="a", title="A"), "low_days": 9}
        held, retired = merge_held(held, retired, [paper], "2026-12-22", lambda pid: False)
        self.assertEqual((list(held), retired), (["a"], {}))
        self.assertNotIn("abstract", held["a"])
        held, retired = merge_held(held, retired, [{**held["a"], "low_days": 10}], "2026-12-23", lambda pid: False)
        self.assertEqual((held, list(retired)), ({}, ["a"]))
        with tempfile.TemporaryDirectory() as tmp, patch_all("ROOT", Path(tmp)):
            save_doc("held", {"papers": {"b": {**make_paper(id="b", title="B | b"), "held_on": "2026-12-20"}},
                              "retired": retired})
            self.assertEqual(write_backlog_page(Path(tmp) / "backlog.md"), 1)
            page = (Path(tmp) / "backlog.md").read_text(encoding="utf-8")
            self.assertEqual([p["id"] for p in best_backlog()], ["b"])
        self.assertIn("[B \\| b](", page)
        self.assertIn("已退出比较的 1 篇", page)

    def test_low_days_count_and_reset(self):
        papers = _papers(12)
        papers[0]["low_days"] = papers[11]["low_days"] = 3
        with patch_all("llm_chat", _reply(["p0"])):
            compare_papers(CFG, papers, "infra")
        self.assertEqual(papers[0]["low_days"], 0)
        self.assertEqual(sum(p["low_days"] > 0 for p in papers), 6)


class FullAbstractTest(unittest.TestCase):
    def test_results_at_the_end_of_the_abstract_are_scored(self):
        paper = make_paper(abstract="x" * 1500 + " 2.3x faster on H100")
        with patch_all("llm_chat", return_value='{"picks":[{"id":"2610.12345","score":8}]}') as chat:
            score_with_llm([paper], {})
        self.assertIn("2.3x faster on H100", chat.call_args.args[1][1]["content"])


class ResumeTest(unittest.TestCase):
    def test_unfinished_window_is_resumed_then_cleared(self):
        now = datetime.now(UTC)
        start = now - timedelta(days=10)
        ctx = SimpleNamespace(meta={}, stats={}, start=start, now=now, failed_topics=[])
        _update_resume(ctx, {str(i): {"unscored": True, "topics": ["A"]} for i in range(5)})
        self.assertEqual(ctx.meta, {})                                                 # 零星几篇不拉长窗口
        _update_resume(ctx, {**{str(i): {"unscored": True, "topics": ["A"]} for i in range(60)}, "x": {"topics": ["B"]}})
        self.assertEqual(ctx.meta["resume_topics"], {"A": start.isoformat()})          # 只记没评完的主题
        meta = {**ctx.meta, "last_run": now.isoformat()}
        with patch_all("load_state", return_value=({}, meta)), patch_all("load_pushed"):
            run = prepare_run({}, SimpleNamespace(dry_run=False, only_if_missed=False))
        self.assertEqual(topic_start(run, "A"), start)
        self.assertEqual(topic_start(run, "B"), run.start)                             # 其他主题照常 96 小时
        self.assertGreater(run.start, start)
        run.failed_topics = ["A", "B"]                                                  # 又没抓到：A 的起点不变
        _update_resume(run, {})
        self.assertEqual(run.meta["resume_topics"], {"A": start.isoformat(), "B": run.start.isoformat()})
        run.failed_topics = []
        _update_resume(run, {"1": {"topics": ["A"]}})
        self.assertNotIn("resume_topics", run.meta)


if __name__ == "__main__":
    unittest.main()
