"""专题：配置校验、是否进行中、抓取窗口、选片篇数与顺延、已读记录、提示词"""
from __future__ import annotations

import argparse
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from arxiv_digest.compare import load_anchors
from arxiv_digest.config_check import validate_config
from arxiv_digest.core import local_date
from arxiv_digest.focus import focus_interests, run_focus
from arxiv_digest.fulltext import deep_cache_key
from arxiv_digest.prompts import _deep_prompt, _system_prompt
from arxiv_digest.rubric import drop_red_flags
from helpers import make_paper, patch_all

TODAY = local_date().isoformat()


def _day(offset: int) -> str:
    return (local_date() + timedelta(days=offset)).isoformat()


FOCUS = {"name": "KV Cache", "section": "infra", "until": _day(30),
         "keywords": ["KV cache", "prefix caching"], "interests": "KV cache 的分页、压缩和卸载"}
CFG = {"llm": {"api_key": "k"},
       "topics": [{"name": "Serving", "arxiv_categories": ["cs.DC", "cs.LG"], "keywords": ["serving"]},
                  {"name": "Systems", "arxiv_categories": ["cs.OS", "cs.DC"], "keywords": ["os"]},
                  {"name": "AI", "section": "ai", "arxiv_categories": ["cs.CL"], "keywords": ["llm"]}],
       "focus": [FOCUS]}


def _args(**kw) -> argparse.Namespace:
    return argparse.Namespace(**{"dry_run": False, "force": False, **kw})


class FocusConfigTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_config(CFG), ([], []))

    def test_errors(self):
        bad = [{"name": "A", "section": "systems", "until": "2027-13-01", "keywords": ["x"], "interests": "i"},
               {"name": "A", "section": "infra", "until": "2027-01-31", "keywords": [], "interests": "i"},
               {"name": "B", "section": "infra", "until": "2027-01-31", "keywords": ["x"], "interests": "i",
                "keyword": ["typo"]}]
        errors, warnings = validate_config({"focus": bad}, focus=True)
        text = "\n".join(errors)
        self.assertIn("section 只能是 infra 或 ai", text)
        self.assertIn("until 应该是 YYYY-MM-DD", text)
        self.assertIn("缺少 keywords", text)
        self.assertIn("name「A」重复", text)
        self.assertTrue(any("keyword" in w for w in warnings))
        self.assertIn("缺少 name / section / until / keywords / interests", "\n".join(validate_config({"focus": [{}]}, focus=True)[0]))
        self.assertTrue(validate_config({"focus": {"name": "x"}}, focus=True)[0])

    def test_optional_score_and_flags(self):
        ok = {"focus": [{**FOCUS, "section": "ai", "min_score": 7.5, "ignore_flags": ["dataset_only"]}]}
        self.assertEqual(validate_config(ok, focus=True), ([], []))
        bad = {"focus": [{**FOCUS, "min_score": "7.5", "ignore_flags": ["dataset_only"]}]}  # infra 没有这个红旗项
        text = "\n".join(validate_config(bad, focus=True)[0])
        self.assertIn("min_score 应该是数字", text)
        self.assertIn("没有这样的红旗项：dataset_only", text)

    def test_daily_only_warns_and_unquoted_date_ok(self):
        import datetime as dt
        bad = {"focus": [{"name": "A", "section": "systems", "until": dt.date(2027, 7, 31),
                          "keywords": ["x"], "interests": "i"}]}
        errors, warnings = validate_config(bad)                       # 日报：只警告
        self.assertEqual(errors, [])
        self.assertTrue(any("section 只能是" in w and "日报照常运行" in w for w in warnings))
        ok = {"focus": [{**bad["focus"][0], "section": "infra"}]}
        self.assertEqual(validate_config(ok, focus=True), ([], []))  # until 不加引号也可以


class FocusPromptTest(unittest.TestCase):
    def test_focus_paragraph_only_when_given(self):
        extra = focus_interests(FOCUS)
        for build in (_system_prompt, _deep_prompt):
            default = build("infra")
            focused = build("infra", extra)
            self.assertNotIn("专题", default)
            self.assertEqual(default, build("infra", ""))
            self.assertIn("本次只为专题「KV Cache」挑论文", focused)
            self.assertIn("KV cache 的分页、压缩和卸载", focused)
            self.assertIn("≤5 分", focused)
            # 兴趣画像原文还在，专题说明接在后面
            self.assertEqual(focused.replace("\n\n" + extra, ""), default)
        paper = make_paper()
        self.assertNotEqual(deep_cache_key({}, paper, _deep_prompt("infra")),
                            deep_cache_key({}, paper, _deep_prompt("infra", extra)))


class FocusAnchorsTest(unittest.TestCase):
    def test_topic_with_its_own_anchors(self):
        own = load_anchors("ai", "Coding Benchmark")
        self.assertEqual(list(own), ["Coding Benchmark"])
        self.assertEqual(len(own["Coding Benchmark"]["papers"]), 8)
        self.assertEqual(load_anchors("infra", "KV Cache"), load_anchors("infra"))   # 没有专属的用板块的
        self.assertGreater(len(load_anchors("infra")), 1)


class DropRedFlagsTest(unittest.TestCase):
    DEEP = {"score": 5.0, "uncapped_score": 8.0, "red_flags": ["dataset_only"],
            "rubric": {k: {"score": 8.0} for k in ("insight", "importance", "experiments", "fit", "novelty")}}

    def test_only_ignored_flags_are_lifted(self):
        out = drop_red_flags(self.DEEP, ["dataset_only"], "ai")
        self.assertEqual((out["score"], out["uncapped_score"], out["red_flags"]), (8.0, None, []))
        self.assertEqual(self.DEEP["score"], 5.0)                       # 缓存里的原始结果不动
        self.assertIs(drop_red_flags(self.DEEP, [], "ai"), self.DEEP)   # 日报：不去
        both = {**self.DEEP, "red_flags": ["dataset_only", "leaderboard"]}
        self.assertEqual(drop_red_flags(both, ["dataset_only"], "ai")["score"], 5.0)   # 还有别的红旗
        off = {**self.DEEP, "in_focus": False}
        self.assertEqual(drop_red_flags(off, ["dataset_only"], "ai")["score"], 5.0)    # 不属于专题的仍封顶


class FocusRunTest(unittest.TestCase):
    """假的 arXiv / LLM / 推送：深读分由 DEEP 表决定，不在表里的读不到全文。"""
    ABSTRACT = 8.5
    BUDGET_OUT: tuple = ()
    LLM_FAIL: tuple = ()
    OFF_TOPIC: tuple = ()
    fetcher = None
    DEEP = {"2612.00001": 9.5, "2612.00002": 9.0, "2612.00003": 8.8, "2612.00004": 8.6, "2612.00005": 6.0}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "state").mkdir()
        self.extra_seen: list[str] = []

    def tearDown(self):
        self.tmp.cleanup()

    def write_state(self, st: dict) -> None:
        (self.root / "state" / "focus.json").write_text(json.dumps({"topics": {"KV Cache": st}}), encoding="utf-8")

    def state(self) -> dict:
        path = self.root / "state" / "focus.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def run_focus(self, papers, cfg=CFG, delivered=True, **args):
        def fake_score(group, cfg, section="infra", extra_interests=""):
            self.extra_seen.append(extra_interests)
            return {p["id"]: {"score": self.ABSTRACT, "why": "w", "topic": "KV", "tags": []} for p in group}

        def fake_deep(cfg, group, section="infra", extra_interests="", **kw):
            self.extra_seen.append(extra_interests)
            ok = 0
            for p in group:
                if p["id"] in self.LLM_FAIL:
                    p["deep"], p["deep_failed"] = None, True
                    kw["stats"].setdefault("deep_fail_reasons", {})["llm"] = 1
                    continue
                if p["id"] in self.BUDGET_OUT:
                    p["deep"], p["deep_failed"] = None, True
                    kw["stats"].setdefault("deep_fail_reasons", {})["budget"] = 1
                    continue
                if p["id"] not in self.DEEP:
                    p["deep"], p["deep_failed"] = None, True
                    continue
                p["deep"] = {"score": self.DEEP[p["id"]], "verdict": "v", "topic": "KV"}
                p["score"], p["score_source"] = self.DEEP[p["id"]], "deep"
                ok += 1
            return ok

        with patch_all("ROOT", self.root), \
                patch_all("fetch_topic", side_effect=self.fetcher or (lambda *a: [dict(p) for p in papers])) as fetch, \
                patch_all("fetch_code_links", return_value={}), \
                patch_all("score_with_llm", fake_score), \
                patch_all("deep_read_candidates", fake_deep), \
                patch_all("check_in_focus", lambda cfg, p, *a: p["id"] not in self.OFF_TOPIC), \
                patch_all("compare_papers", lambda cfg, ranked, *a: (ranked, [])), \
                patch_all("log"), \
                patch_all("deliver", return_value=delivered) as deliver:
            rc = run_focus(cfg, _args(**args))
        return rc, fetch, deliver

    @staticmethod
    def papers(*ids):
        return [{**make_paper(id=f"2612.0000{i}", title=f"KV Paper {i}", url=f"https://arxiv.org/abs/2612.0000{i}"),
                 "deep": None} for i in ids]  # 刚抓到的论文还没有全文分

    def test_inactive_after_until(self):
        old = {"name": "Old", "section": "infra", "until": _day(-1), "keywords": ["x"], "interests": "i"}
        gone = {**old, "name": "Gone", "until": _day(-31)}
        (self.root / "state" / "focus.json").write_text(json.dumps({"topics": {
            "Old": {"seen": {}}, "Gone": {"seen": {}}, "Removed": {"seen": {}}}}), encoding="utf-8")
        rc, fetch, deliver = self.run_focus(self.papers(1), cfg={**CFG, "focus": [old, gone]})
        self.assertEqual(rc, 0)
        fetch.assert_not_called()
        deliver.assert_not_called()
        # 过期 30 天以内的状态先留着；过期更久的、配置里删掉的清掉
        self.assertEqual(list(self.state()["topics"]), ["Old"])

    def test_windows(self):
        _, fetch, _ = self.run_focus([])
        topic, start, end = fetch.call_args.args
        self.assertEqual(end - start, timedelta(hours=720))  # 第一次往回看 30 天
        self.assertEqual(topic["keywords"], FOCUS["keywords"])
        self.assertEqual(topic["arxiv_categories"], ["cs.DC", "cs.LG", "cs.OS"])  # 同分区主题分类的并集
        st = self.state()["topics"]["KV Cache"]
        st["last_run"] = (datetime.now(UTC) - timedelta(hours=24)).isoformat()
        (self.root / "state" / "focus.json").write_text(json.dumps({"topics": {"KV Cache": st}}), encoding="utf-8")
        _, fetch, _ = self.run_focus([])
        _, start, end = fetch.call_args.args
        self.assertEqual(end - start, timedelta(hours=96))  # 之后和日报一样

    def test_unfinished_run_keeps_window(self):
        self.BUDGET_OUT = ("2612.00002",)                     # 精读时时间预算用完
        self.run_focus(self.papers(1, 2))
        st = self.state()["topics"]["KV Cache"]
        self.assertNotIn("last_run", st)                       # 首日没评完：不算完成
        self.assertNotIn("2612.00002", st["seen"])
        self.BUDGET_OUT = ()
        _, fetch, _ = self.run_focus(self.papers(2))
        _, start, end = fetch.call_args.args
        self.assertEqual(end - start, timedelta(hours=720))    # 第二天仍从 30 天前抓
        self.assertIn("last_run", self.state()["topics"]["KV Cache"])

    def test_reads_all_eligible_up_to_cap(self):
        with patch_all("DEEP_MAX", 2):
            self.run_focus(self.papers(1, 2, 3))
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(set(st["seen"]), {"2612.00001", "2612.00002"})  # 第 3 篇超出名额：没读，下次接着读
        self.assertNotIn("last_run", st)
        self.ABSTRACT = 7.0                                                # 摘要分低于 7.5 的不读全文
        self.run_focus(self.papers(3))
        self.assertIn("2612.00003", self.state()["topics"]["KV Cache"]["seen"])
        self.assertNotIn("2612.00003", self.state()["topics"]["KV Cache"]["pushed"])

    def test_papers_read_by_the_daily_do_not_use_the_cap(self):
        with patch_all("DEEP_MAX", 1), patch_all("reusable_daily_ids", return_value={"2612.00001"}):
            self.run_focus(self.papers(1, 2, 3))
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(set(st["seen"]), {"2612.00001", "2612.00002"})  # 日报读过的不占名额，第 3 篇下次读

    def test_corrupt_state_stops_and_alerts(self):
        (self.root / "state" / "focus.json").write_text("{broken", encoding="utf-8")
        with patch_all("notify") as notify:
            rc, fetch, deliver = self.run_focus(self.papers(1))
        self.assertEqual(rc, 1)
        notify.assert_called_once()
        fetch.assert_not_called()
        self.assertEqual((self.root / "state" / "focus.json").read_text(encoding="utf-8"), "{broken")

    def test_runs_once_per_day(self):
        self.run_focus(self.papers(1, 2, 3, 4))                 # 第 4 篇顺延
        rc, fetch, deliver = self.run_focus(self.papers(5))      # 当天再手动跑一次
        self.assertEqual(rc, 0)
        fetch.assert_not_called()
        deliver.assert_not_called()

    def test_llm_error_does_not_block_window_and_resume_point(self):
        self.LLM_FAIL = ("2612.00002",)                       # 模型每次都处理不了这篇
        self.run_focus(self.papers(1, 2))
        st = self.state()["topics"]["KV Cache"]
        self.assertIn("last_run", st)                          # 不挡住窗口推进
        self.assertNotIn("2612.00002", st["seen"])             # 只是不记已读，下次窗口里再试
        self.LLM_FAIL = ()
        # 没评完时记下起点；之后哪怕隔了很久，也从那个起点接着抓
        st = {"seen": {}, "resume_from": (datetime.now(UTC) - timedelta(hours=200)).isoformat(),
              "last_run": (datetime.now(UTC) - timedelta(hours=230)).isoformat()}
        self.write_state(st)
        _, fetch, _ = self.run_focus([])
        _, start, end = fetch.call_args.args
        self.assertGreaterEqual(end - start, timedelta(hours=200))
        self.assertNotIn("resume_from", self.state()["topics"]["KV Cache"])

    def test_held_papers_keep_competing_until_pushed(self):
        paper = {**self.papers(9)[0], "score": 8.9, "deep": {"score": 8.9}, "pick_topic": "KV"}
        st = {"seen": {}, "held": {"2612.00009": {**paper, "held_on": _day(-40)}},
              "last_run": (datetime.now(UTC) - timedelta(hours=24)).isoformat()}
        self.write_state(st)
        _, _, deliver = self.run_focus([])
        self.assertIn("abs/2612.00009", deliver.call_args.args[2])  # 不按天数过期
        self.assertEqual(self.state()["topics"]["KV Cache"]["held"], {})

    def test_off_topic_papers_are_neither_pushed_nor_held(self):
        self.OFF_TOPIC = ("2612.00001", "2612.00004")
        _, _, deliver = self.run_focus(self.papers(1, 2, 3, 4))
        md = deliver.call_args.args[2]
        self.assertNotIn("abs/2612.00001", md)                       # 分数最高但跑题
        self.assertIn("abs/2612.00002", md)
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(st["held"], {})
        self.assertIn("2612.00001", st["seen"])                      # 不会再被当新论文评一遍

    def test_exit_code_when_one_topic_fails(self):
        other = {**FOCUS, "name": "Other"}
        (self.root / "state" / "focus.json").write_text(json.dumps({"topics": {"KV Cache": {
            "last_run": datetime.now(UTC).isoformat()}}}), encoding="utf-8")   # 今天已跑过、会被跳过
        rc, _, _ = self.run_focus(self.papers(1), cfg={**CFG, "focus": [FOCUS, other]}, delivered=False)
        self.assertEqual(rc, 1)                                                # 另一个专题邮件没发出去

    def test_rate_limited_topic_is_retried_after_the_others(self):
        other = {**FOCUS, "name": "Other"}
        cfg = {**CFG, "focus": [FOCUS, other]}
        for broken, rc_want in ((1, 0), (9, 1)):                               # 一时限流 / 一直限流
            calls = []

            def fetch(topic, start, end, calls=calls, broken=broken):
                calls.append(topic["name"])
                if topic["name"] == "KV Cache" and calls.count("KV Cache") <= broken:
                    raise OSError("429")
                return [dict(p) for p in self.papers(1)]
            (self.root / "state" / "focus.json").unlink(missing_ok=True)
            self.fetcher = fetch
            with patch_all("FETCH_COOLDOWN", 0), patch_all("notify") as notify:
                rc, _, deliver = self.run_focus([], cfg=cfg)
            self.assertEqual((rc, calls), (rc_want, ["KV Cache", "Other", "KV Cache"]))
            self.assertEqual(deliver.call_count, 2 - rc_want)
            self.assertEqual(notify.call_count, rc_want)                       # 没抓到要说一声
            self.assertEqual("KV Cache" in self.state()["topics"], not rc_want)

    def test_picks_capped_overflow_held_and_seen(self):
        rc, _, deliver = self.run_focus(self.papers(1, 2, 3, 4, 5, 6))
        self.assertEqual(rc, 0)
        deliver.assert_called_once()
        subject, md = deliver.call_args.args[1:3]
        self.assertEqual(subject, f"arXiv 专题 · KV Cache · {TODAY}")
        self.assertIn("# arXiv 专题 · KV Cache", md)
        self.assertIn("arXiv 专题 · KV Cache", deliver.call_args.kwargs["html_body"])
        for i in (1, 2, 3):
            self.assertIn(f"abs/2612.0000{i}", md)
        self.assertNotIn("abs/2612.00004", md)
        self.assertTrue(all("本次只为专题「KV Cache」" in e for e in self.extra_seen))
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(set(st["pushed"]), {"2612.00001", "2612.00002", "2612.00003"})
        # 入选、没达标、超出篇数顺延的都记已读；没读到全文的下次重试
        self.assertEqual(set(st["seen"]), {"2612.00001", "2612.00002", "2612.00003", "2612.00004", "2612.00005"})
        self.assertEqual(list(st["held"]), ["2612.00004"])

        # 当天再跑（比如上午没评完）：当天刚顺延的不拿出来发
        del st["last_run"]
        self.write_state(st)
        _, _, deliver = self.run_focus([])
        deliver.assert_not_called()

        # 第二天：顺延的论文（窗口里又抓到也不会重新打分）和新论文一起排名
        st = self.state()["topics"]["KV Cache"]
        st["last_run"] = (datetime.now(UTC) - timedelta(hours=24)).isoformat()
        st["held"]["2612.00004"]["held_on"] = _day(-1)
        st["pushed"] = {k: {**v, "date": _day(-1)} for k, v in st["pushed"].items()}
        self.write_state(st)
        self.DEEP = {**self.DEEP, "2612.00007": 8.2}
        _, _, deliver = self.run_focus(self.papers(4, 7))
        md = deliver.call_args.args[2]
        self.assertIn("abs/2612.00004", md)
        self.assertIn("abs/2612.00007", md)
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(st["held"], {})
        self.assertEqual(len(st["pushed"]), 5)

    def test_one_email_per_day_when_resuming(self):
        with patch_all("DEEP_MAX", 2):                        # 上午没评完：先发评完的
            self.run_focus(self.papers(1, 2, 3))
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(set(st["pushed"]), {"2612.00001", "2612.00002"})
        self.assertNotIn("last_run", st)
        _, _, deliver = self.run_focus(self.papers(3))        # 当天接着评：评完了但不再发信
        deliver.assert_not_called()
        st = self.state()["topics"]["KV Cache"]
        self.assertIn("last_run", st)
        self.assertEqual(st["held"]["2612.00003"]["held_on"], TODAY)  # 留到明天
        self.assertNotIn("2612.00003", st["pushed"])

    def test_already_pushed_not_again(self):
        (self.root / "state" / "focus.json").write_text(json.dumps({"topics": {"KV Cache": {
            "pushed": {"2611.99999": {"date": _day(-3), "title": "KV Paper 1"}}}}}), encoding="utf-8")
        (self.root / "state" / "pushed.json").write_text(json.dumps({"papers": {"2612.00002": _day(-1)}}),
                                                          encoding="utf-8")
        _, _, deliver = self.run_focus(self.papers(1, 2, 3))
        md = deliver.call_args.args[2]
        self.assertNotIn("abs/2612.00001", md)  # 专题推过同名论文
        self.assertIn("abs/2612.00002", md)     # 日报推过的照样可以进专题（两边互不影响）
        self.assertIn("abs/2612.00003", md)

    def test_venues_use_focus_keywords_and_own_queue(self):
        from arxiv_digest.venues import prefilter, section_keywords
        cfg = {**CFG, "venues": {"enabled": True, "sources": [
            {"name": "MLSys", "kind": "mlsys", "filter": "none"}, {"name": "ICML", "kind": "pmlr", "section": "ai"}]}}
        calls = []

        def fake_process(vcfg, state, today, thresholds, **kw):
            calls.append((vcfg, kw["extra_interests"]))
            state["pending"] = {"mlsys26-x": {"id": "mlsys26-x"}}
            paper = make_paper(id="mlsys26-x", title="KV Venue", url="https://mlsys.org/x", source="venue")
            return [paper], {"new": 1, "scored": 1, "on_arxiv": 0, "deep_ok": 1, "qualified": 1, "pending": 1}

        with patch_all("process_venues", fake_process):
            _, _, deliver = self.run_focus([], cfg=cfg)
        vcfg, extra = calls[0]
        self.assertIn("本次只为专题「KV Cache」", extra)
        self.assertEqual(section_keywords(vcfg, "infra"), FOCUS["keywords"])
        items = [{"title": "Prefix caching for LLMs"}, {"title": "A Compiler"}]
        for source in vcfg["venues"]["sources"]:  # 全部来源都按专题关键词初筛、算专题的分区
            self.assertEqual(source["section"], "infra")
            self.assertEqual(len(prefilter(items, source, FOCUS["keywords"])), 1)
        self.assertIn("https://mlsys.org/x", deliver.call_args.args[2])
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(st["venues"]["done"]["mlsys26-x"]["outcome"], "picked")  # 推送后移出专题的会议队列
        self.assertFalse((self.root / "state" / "venues.json").exists())

    def test_topic_can_set_its_own_bar(self):
        self.ABSTRACT, self.DEEP = 7.2, {"2612.00001": 7.6, "2612.00002": 7.4}
        _, _, deliver = self.run_focus(self.papers(1, 2))
        deliver.assert_not_called()                                      # 默认 8.0：摘要分不够，不读全文
        (self.root / "state" / "focus.json").unlink()
        _, _, deliver = self.run_focus(self.papers(1, 2), cfg={**CFG, "focus": [{**FOCUS, "min_score": 7.5}]})
        md = deliver.call_args.args[2]
        self.assertIn("abs/2612.00001", md)
        self.assertNotIn("abs/2612.00002", md)

    def test_no_email_when_nothing_qualifies(self):
        rc, _, deliver = self.run_focus(self.papers(5, 6))
        self.assertEqual(rc, 0)
        deliver.assert_not_called()
        st = self.state()["topics"]["KV Cache"]
        self.assertEqual(list(st["seen"]), ["2612.00005"])
        self.assertEqual(st["pushed"], {})

    def test_dry_run_and_failed_delivery_write_nothing(self):
        _, _, deliver = self.run_focus(self.papers(1), dry_run=True)
        deliver.assert_not_called()
        self.assertEqual(self.state(), {})
        rc, _, deliver = self.run_focus(self.papers(1), delivered=False)
        deliver.assert_called_once()
        self.assertEqual(rc, 1)
        self.assertEqual(self.state(), {})
        self.assertFalse((self.root / "state" / "pushed.json").exists())  # 不碰日报的状态


if __name__ == "__main__":
    unittest.main()
