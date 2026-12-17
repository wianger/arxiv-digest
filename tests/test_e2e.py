"""端到端快照：用假的 arXiv / LLM / 推送把主流程的十几种场景完整跑一遍，
把日志、推送内容和生成的文件与 tests/fixtures/e2e_snapshot.json 逐项比较。

改了主流程、渲染或状态格式之后这个测试会失败——这是预期的：确认变化符合预期后，用
    ARXIV_DIGEST_UPDATE_SNAPSHOT=1 python -m unittest discover -s tests -p test_e2e.py
重新生成快照，并在提交里一起提交 e2e_snapshot.json（diff 里能看到具体变了什么）。
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import shutil
import tempfile
import time
import unittest
import urllib.request
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from arxiv_digest import venues
from arxiv_digest.cli import main
from arxiv_digest.core import StageTimer
from helpers import ROOT, patch_all

FIXTURES = ROOT / "tests" / "fixtures"
SNAPSHOT = FIXTURES / "e2e_snapshot.json"
# 固定的「现在」：北京时间 2026-12-03（周四）08:00
FROZEN_NOW = datetime(2026, 12, 3, 0, 0, tzinfo=UTC)

TOPICS = ["LLM Serving & Inference", "Training & Distributed Systems", "AI Compiler & Kernels",
          "Agent Runtime & Sandbox", "LLM, Agents & Reasoning", "ML Models & Methods"]


class FrozenDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FROZEN_NOW if tz is None else FROZEN_NOW.astimezone(tz)


def _h(text: str) -> int:
    return int(hashlib.md5(text.encode("utf-8")).hexdigest()[:8], 16)


def _paper(i: int, topic: str) -> dict:
    pid = f"2612.{10000 + i:05d}"
    return {"id": pid, "title": f"Paper {i} on {topic}",
            "abstract": f"We study {topic} problem {i}. " * 5,
            "authors": [f"Author{i}", "B", "C", "D"], "categories": ["cs.DC", "cs.LG"],
            "primary_category": "cs.DC", "comment": "code at github.com/x/y" if i % 3 == 0 else "",
            "url": f"https://arxiv.org/abs/{pid}", "pdf": f"https://arxiv.org/pdf/{pid}",
            "published": "2026-12-02T00:00:00Z", "updated": "2026-12-02T00:00:00Z", "github": ""}


def fake_fetch_topic(topic, start, end):
    name = topic.get("name") or "x"
    idx = TOPICS.index(name) if name in TOPICS else 9
    papers = [_paper(idx * 10 + k, name) for k in range(4)]
    if idx == 2:  # 同一篇出现在两个主题里：应合并
        papers.append(_paper(1, TOPICS[0]))
    return papers


def fetch_empty(topic, start, end):
    return []


def fetch_limited(topic, start, end):
    """arXiv 限流：AI 前沿的主题抓不到。"""
    if topic.get("section") == "ai":
        raise OSError("HTTP Error 429")
    return fake_fetch_topic(topic, start, end)


def fetch_fail(topic, start, end):
    raise OSError("arXiv down")


def fake_llm(cfg, messages, max_tokens=4096, json_mode=True, **kwargs):
    """按提示词类型返回确定性的输出（分数由论文 id / 标题哈希决定）。"""
    system = messages[0]["content"] if messages[0]["role"] == "system" else ""
    user = messages[-1]["content"]
    if '"picks"' in system:
        ids = re.findall(r'"id": "([^"]+)"', user)
        return json.dumps({"picks": [
            {"id": i, "score": round(5 + (_h(i) % 50) / 10, 1), "topic": "LLM Serving & Inference",
             "why": f"why {i}", "tags": ["kv-cache", f"t{_h(i) % 3}"]} for i in ids]})
    if "rubric" in system:
        title = re.search(r"标题：(.*)", user).group(1)
        keys = re.findall(r"^- (\w+)（", system, re.M)
        base = 6.5 + (_h(title) % 35) / 10
        return json.dumps({
            "rubric": {k: {"score": min(10, round(base + (_h(title + k) % 10 - 5) / 10, 1)),
                           "reason": f"{k} 依据"} for k in keys},
            "red_flags": ["no_mechanism"] if _h(title) % 7 == 0 else [],
            "overall": base, "problem": f"p {title}", "summary": f"s {title}",
            "verdict": f"v {title}", "highlights": ["h1", "h2"], "evidence": "e",
            "limitations": "l", "takeaway": "t", "topic": "LLM Serving & Inference"})
    return json.dumps({"trends": ["t"], "highlights": ["h"], "watch": ["w"], "audit": ["a"],
                       "items": []})


def fake_fulltext(pid, timeout=60, reasons=None):
    if pid.endswith("3"):  # 部分论文取不到全文：不入选、不记已读
        if reasons is not None:
            reasons.append("arXiv HTML：HTTP 404")
        return None
    return ("full text " * 600, "html",
            [{"url": f"https://arxiv.org/html/{pid}/x1.png", "caption": "Figure 1: overview architecture",
              "width": 800, "height": 400, "alt": "", "kind": "raster"}])


# 会议论文：OSDI'26 的论文列表。p0 摘要分太低、p1 入选、p2 在 arXiv 上有同名论文（没被评过，照常读）、
# p3 PDF 还没放出、p4 全文分不够
VENUE_TITLES = ["KV Cache Tiering for LLM Serving", "Disaggregated Prefill Serving on CXL",
                "Prefix Caching at Datacenter Scale", "LLM Inference on Phones", "A File System for Tape"]
USENIX_PAGE = "".join(
    f'<h2><a href="/conference/osdi26/presentation/p{i}">{t}</a></h2>'
    f'<div class="field field-name-field-paper-people-text"><div><p>Author{i}, <em>U</em></p></div></div>'
    f'<div class="field field-name-field-paper-description-long"><p>{t}: we build a system. </p></div>'
    for i, t in enumerate(VENUE_TITLES))


def fake_http_get(url, **kw):
    if url.endswith("/osdi26/technical-sessions"):
        return USENIX_PAGE.encode()
    if "export.arxiv.org" in url:  # 按标题查 arXiv：只有 p2 有同名论文
        entry = ("<entry><id>http://arxiv.org/abs/2611.99999v1</id>"
                 "<title>Prefix Caching at Datacenter Scale</title><summary>s</summary></entry>"
                 if "prefix" in url.lower() else "")
        return f'<feed xmlns="http://www.w3.org/2005/Atom">{entry}</feed>'.encode()
    raise OSError(f"HTTP Error 404: Not Found（{url}）")


def http_get_limited(url, **kw):
    if "export.arxiv.org" in url:
        raise OSError("HTTP Error 429")
    return fake_http_get(url, **kw)


def fake_pdf_text(pid, reasons=None, url=""):
    if pid.endswith("p3"):  # PDF 还没放出
        if reasons is not None:
            reasons.append("PDF：下载失败（HTTP 404）")
        return None
    return "venue full text " * 600


# 场景：(名字, 命令行参数, 抓取函数, 推送是否成功)；参数为 None 表示清空 state/
SCENARIOS = [
    ("dry_run", ["--dry-run"], fake_fetch_topic, True),
    ("deliver_fails", [], fake_fetch_topic, False),
    ("first_run", [], fake_fetch_topic, True),
    ("same_day_rerun", [], fake_fetch_topic, True),
    ("force", ["--force"], fake_fetch_topic, True),
    ("weekly_dry", ["--weekly", "--dry-run"], fake_fetch_topic, True),
    ("only_if_missed", ["--only-if-missed"], fake_fetch_topic, True),
    ("reset", None, None, True),
    ("empty_dry", ["--dry-run"], fetch_empty, True),
    ("empty_day", [], fetch_empty, True),
    ("empty_recheck", [], fetch_empty, True),
    ("reset", None, None, True),
    ("all_fetch_fail", [], fetch_fail, True),
    ("partial", [], fetch_limited, True),
    ("partial_still_failing", ["--only-if-missed"], fetch_fail, True),
    ("partial_retry", ["--only-if-missed"], fake_fetch_topic, True),
    ("partial_done", ["--only-if-missed"], fetch_fail, True),
]


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _normalize(text: str, tmp: Path) -> str:
    text = text.replace(str(tmp).replace("\\", "\\\\"), "<TMP>")  # JSON 转义后的 Windows 路径
    text = text.replace(str(tmp), "<TMP>").replace(tmp.as_posix(), "<TMP>")
    if os.sep == "\\":  # Windows：<TMP> 之后的路径分隔符统一成 /（JSON 里是 \\\\）
        text = re.sub(r"<TMP>((?:\\\\[\w.\-]+)+)",
                      lambda m: "<TMP>" + m.group(1).replace("\\\\", "/"), text)
    text = re.sub(r"\d+\.\d+s|\b\d+s\b", "Ns", text)          # 耗时
    return re.sub(r"（最慢：[^）]*）", "（最慢：X）", text)


def _collect_files(tmp: Path) -> dict:
    out = {}
    for path in sorted(tmp.rglob("*")):
        if not path.is_file() or path.suffix not in (".md", ".json", ".html", ".toml"):
            continue
        rel = path.relative_to(tmp).as_posix()
        if rel in ("config.toml", "interests_ai_infra.md", "interests_ai.md", "must_read.toml"):
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            data = json.loads(text)
            for rec in (data.get("days") or {}).values() if isinstance(data.get("days"), dict) else []:
                if isinstance(rec, dict):
                    (rec.get("stats") or {}).pop("timings", None)
            for week in data.get("weeks") or []:
                (week.get("run") or {}).clear()
            text = json.dumps(data, ensure_ascii=False, sort_keys=True)
        # 大文件只记哈希，快照保持小巧；Markdown 日报和状态文件保留全文便于看 diff
        keep = rel.startswith("state/") or (rel.startswith("output/") and rel.endswith(".md"))
        out[rel] = _normalize(text, tmp) if keep else _digest(_normalize(text, tmp))
    return out


def run_scenarios() -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="arxiv-digest-e2e-"))
    try:
        for name in ("config.toml", "interests_ai_infra.md", "interests_ai.md", "must_read.toml"):
            shutil.copy(FIXTURES / "e2e" / name, tmp / name)
        (tmp / "state").mkdir()
        snap: dict = {}
        for scenario, argv, fetcher, deliver_ok in SCENARIOS:
            if argv is None:
                shutil.rmtree(tmp / "state")
                (tmp / "state").mkdir()
                continue
            delivered: list = []
            notes: list = []
            logs: list = []

            def fake_deliver(cfg, subject, md, ok=deliver_ok, sink=delivered, **kw):
                sink.append({
                    "subject": subject, "md": md,
                    "html": _digest(kw.get("html_body") or ""),
                    "inline_images": len(kw.get("inline_images") or []),
                })
                return ok

            with ExitStack() as stack:
                for name, new in [
                    ("ROOT", tmp), ("datetime", FrozenDatetime),
                    ("fetch_topic", fetcher),
                    ("fetch_code_links", lambda: {"2612.10001": "https://github.com/x/y"}),
                    ("llm_chat", fake_llm), ("fetch_fulltext", fake_fulltext),
                    ("SCORE_WORKERS", 1), ("DEEP_WORKERS", 1),
                    ("http_get", http_get_limited if fetcher is fetch_limited else fake_http_get), ("fetch_pdf_text", fake_pdf_text),
                    ("fetch_image", lambda *a, **k: None),
                    ("fetch_arxiv_figures", lambda pid: []),
                    # 阶段耗时用假时钟（每次读数 +1s）：不依赖机器快慢，周报的运行耗时一行稳定出现
                    ("StageTimer", lambda timer=StageTimer: timer(clock=itertools.count().__next__)),
                    ("pdf_parser_available", lambda: True),
                    ("deliver", fake_deliver),
                    ("notify", lambda cfg, text, sink=notes: sink.append(text)),
                    ("log", lambda msg="", sink=logs: sink.append(str(msg))),
                ]:
                    stack.enter_context(patch_all(name, new))
                stack.enter_context(mock.patch.object(time, "sleep", lambda s: None))
                stack.enter_context(mock.patch.dict(
                    venues.DEFAULTS, {"deep_read_top_n": 4, "fetch_interval_seconds": 0}))
                # 兜底：任何漏网的真实网络请求直接报错，测试结果不随网络状况变化
                stack.enter_context(mock.patch.object(
                    urllib.request, "urlopen", side_effect=RuntimeError("e2e 测试不允许访问网络")))
                # 不连真实的邮箱：即使开发机环境变量里有凭据也清空
                stack.enter_context(mock.patch.dict(os.environ, {
                    "DEEPSEEK_API_KEY": "sk-test", "SMTP_PASSWORD": ""}))
                rc = main(["--config", str(tmp / "config.toml")] + argv)
            snap[scenario] = json.loads(_normalize(json.dumps({
                "rc": rc, "logs": logs, "delivered": delivered, "notes": notes,
                "files": _collect_files(tmp)}, ensure_ascii=False), tmp))
        return snap
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _first_difference(expected, actual, path="") -> str:
    if type(expected) is not type(actual):
        return f"{path}: 类型 {type(expected).__name__} → {type(actual).__name__}"
    if isinstance(expected, dict):
        for key in sorted(set(expected) | set(actual)):
            if key not in actual:
                return f"{path}/{key}: 缺失"
            if key not in expected:
                return f"{path}/{key}: 新增"
            if expected[key] != actual[key]:
                return _first_difference(expected[key], actual[key], f"{path}/{key}")
    if isinstance(expected, list):
        for i, (a, b) in enumerate(zip(expected, actual, strict=False)):
            if a != b:
                return _first_difference(a, b, f"{path}[{i}]")
        return f"{path}: 长度 {len(expected)} → {len(actual)}"
    return f"{path}:\n  期望 {str(expected)[:300]!r}\n  实际 {str(actual)[:300]!r}"


class EndToEndSnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = run_scenarios()  # 两个测试共用同一次运行结果

    def test_pipeline_matches_snapshot(self):
        actual = self.snap
        if os.environ.get("ARXIV_DIGEST_UPDATE_SNAPSHOT"):
            SNAPSHOT.write_text(json.dumps(actual, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                encoding="utf-8")
            self.skipTest(f"已重新生成 {SNAPSHOT.name}")
        self.assertTrue(SNAPSHOT.exists(), "缺少快照，先用 ARXIV_DIGEST_UPDATE_SNAPSHOT=1 生成")
        expected = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        if expected != actual:
            self.fail("主流程输出与快照不一致（确认是预期变化后用 ARXIV_DIGEST_UPDATE_SNAPSHOT=1 "
                      "重新生成）：\n" + _first_difference(expected, actual))

    def test_scenarios_behave(self):
        """快照之外，直接断言几条关键行为，避免快照被不小心整体更新后失去保护。"""
        snap = self.snap
        self.assertEqual(snap["dry_run"]["delivered"], [])
        self.assertNotIn("state/seen.json", snap["dry_run"]["files"])
        self.assertEqual(len(snap["first_run"]["delivered"]), 1)
        self.assertNotIn("state/seen.json", snap["deliver_fails"]["files"])  # 推送失败不记状态
        # 同日重跑：上次没评完的论文重新评估，但没有新的达标论文 → 不推送、不改写当天记录
        self.assertEqual(snap["same_day_rerun"]["delivered"], [])
        # 当天强制重跑、没有新论文不推送：领域必读轮播不能被消耗
        seen_meta = [json.loads(snap[s]["files"]["state/seen.json"])["meta"]["must_read_seen"]
                     for s in ("same_day_rerun", "force")]
        self.assertEqual((snap["force"]["delivered"], seen_meta[1]), ([], seen_meta[0]))
        self.assertEqual(snap["same_day_rerun"]["files"]["state/digests.json"],
                         snap["first_run"]["files"]["state/digests.json"])
        self.assertEqual(snap["deliver_fails"]["rc"], 1)
        self.assertEqual(snap["all_fetch_fail"]["rc"], 1)
        self.assertTrue(snap["all_fetch_fail"]["notes"])              # 全部抓取失败要告警
        # 限流时先发抓到的部分；后面的时间点补抓，有新入选的再发一封，抓全以后就跳过
        sections = [{t["section"] + ("/会议" if t.get("source") else "") for t in json.loads(
            snap[s]["files"]["state/digests.json"])["days"]["2026-12-03"]["titles"]} for s in ("partial", "partial_retry")]
        self.assertEqual(sections, [{"infra"}, {"infra", "ai", "infra/会议"}])
        self.assertEqual([len(snap[s]["delivered"]) for s in (
            "partial", "partial_still_failing", "partial_retry", "partial_done")], [1, 0, 1, 0])
        self.assertEqual(snap["partial_still_failing"]["notes"], [])
        self.assertIn("已经成功运行过", "".join(snap["partial_done"]["logs"]))
        self.assertEqual(len(snap["empty_day"]["delivered"]), 1)      # 无新论文：推「领域必读」
        self.assertEqual(snap["empty_recheck"]["delivered"], [])      # 空日重查不重复推送
        seen = json.loads(snap["first_run"]["files"]["state/seen.json"])["papers"]
        self.assertNotIn("2612.10003", seen)                         # 取不到全文：不记已读
        md = snap["first_run"]["delivered"][0]["md"]
        self.assertIn("分项", md)


if __name__ == "__main__":
    unittest.main()
