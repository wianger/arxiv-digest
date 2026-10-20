#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
arXiv 每日精选 —— 抓取 → 去重 → LLM 打分 → 主推 1 篇 + 备选 N 篇 → 推送

只用 Python 标准库，无第三方依赖。
用法：
    python daily.py --dry-run          # 只抓取 + 打分 + 打印，不推送、不写状态
    python daily.py                    # 正式运行：推送并记录已读
    python daily.py --force            # 忽略"已读"记录，重新评估今天的候选
    python daily.py --no-hf            # 不请求 Hugging Face 热度信号
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import smtplib
import sys
import time
import tomllib
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path
from urllib import parse, request
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parent
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
ARXIV_API = "https://export.arxiv.org/api/query"
HF_DAILY_API = "https://huggingface.co/api/daily_papers"


# ────────────────────────────── 通用工具 ──────────────────────────────

def log(msg: str = "") -> None:
    print(msg, flush=True)


def fatal(msg: str) -> None:
    log(f"✗ {msg}")
    sys.exit(1)


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def load_dotenv() -> None:
    """读取脚本目录下的 .env（本地运行时用，已被 .gitignore 忽略）。"""
    path = ROOT / ".env"
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path: Path) -> dict:
    if not path.exists():
        fatal(f"找不到配置文件 {path}")
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    return _expand_env(cfg)


def _expand_env(obj):
    if isinstance(obj, str):
        return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), obj)
    if isinstance(obj, list):
        return [_expand_env(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _expand_env(v) for k, v in obj.items()}
    return obj


def http_get(url: str, timeout: int = 60, retries: int = 3, ua: str = "arxiv-daily-digest/1.0") -> bytes:
    last_err: Exception | None = None
    for i in range(retries):
        try:
            req = request.Request(url, headers={"User-Agent": ua, "Accept": "*/*"})
            with request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except HTTPError as e:
            if 400 <= e.code < 500:  # 参数错误，重试也没用
                raise
            last_err = e
            log(f"  ! 请求失败（{i + 1}/{retries}）：{e}")
            time.sleep(5 * (i + 1))
        except (URLError, TimeoutError, OSError) as e:
            last_err = e
            log(f"  ! 请求失败（{i + 1}/{retries}）：{e}")
            time.sleep(5 * (i + 1))
    raise RuntimeError(str(last_err))


def http_post_json(url: str, payload: dict, timeout: int = 30, headers: dict | None = None) -> bytes:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "arxiv-daily-digest/1.0"}
    hdrs.update(headers or {})
    req = request.Request(url, data=data, headers=hdrs, method="POST")
    with request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# ────────────────────────────── 抓取 arXiv ──────────────────────────────

def build_query(topic: dict, start: datetime, end: datetime) -> str:
    cats = topic.get("arxiv_categories") or []
    kws = topic.get("keywords") or []
    parts = []
    if cats:
        parts.append("(" + " OR ".join(f"cat:{c}" for c in cats) + ")")
    if kws:
        def clause(kw: str) -> str:
            return f'abs:"{kw}"' if re.search(r"\s", kw) else f"abs:{kw}"
        parts.append("(" + " OR ".join(clause(k) for k in kws) + ")")
    parts.append(f"submittedDate:[{start:%Y%m%d%H%M} TO {end:%Y%m%d%H%M}]")
    return " AND ".join(parts)


def parse_feed(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw)
    papers = []
    for entry in root.findall(ATOM + "entry"):
        raw_id = clean(entry.findtext(ATOM + "id"))
        base_id = re.sub(r"v\d+$", "", raw_id.rstrip("/").rsplit("/", 1)[-1])
        if not base_id:
            continue
        links = entry.findall(ATOM + "link")
        pdf = ""
        for link in links:
            if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                pdf = link.get("href", "")
                break
        primary_el = entry.find(ARXIV + "primary_category")
        papers.append({
            "id": base_id,
            "title": clean(entry.findtext(ATOM + "title")),
            "abstract": clean(entry.findtext(ATOM + "summary")),
            "authors": [clean(a.findtext(ATOM + "name")) for a in entry.findall(ATOM + "author")],
            "published": entry.findtext(ATOM + "published") or "",
            "updated": entry.findtext(ATOM + "updated") or "",
            "primary_category": primary_el.get("term", "") if primary_el is not None else "",
            "categories": [c.get("term", "") for c in entry.findall(ATOM + "category")],
            "comment": clean(entry.findtext(ARXIV + "comment")),
            "journal_ref": clean(entry.findtext(ARXIV + "journal_ref")),
            "pdf": re.sub(r"v\d+$", "", pdf) if pdf else f"https://arxiv.org/pdf/{base_id}",
            "url": f"https://arxiv.org/abs/{base_id}",
        })
    return papers


def parse_dt(s: str) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def fetch_topic(topic: dict, start: datetime, end: datetime, settings: dict) -> list[dict]:
    query = build_query(topic, start, end)
    params = parse.urlencode({
        "search_query": query,
        "start": 0,
        "max_results": int(settings.get("max_results_per_topic", 200)),
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    })
    ua = f"arxiv-daily-digest/1.0 (contact: {settings.get('contact_email', 'you@example.com')})"
    raw = http_get(f"{ARXIV_API}?{params}", ua=ua)
    papers = parse_feed(raw)
    window = [p for p in papers if (dt := parse_dt(p["published"])) and start <= dt <= end]
    return window


def fetch_hf_daily(limit: int = 100) -> dict[str, dict]:
    """Hugging Face Daily Papers 的社区热度（upvotes / 代码仓库），失败则忽略。"""
    try:
        raw = http_get(f"{HF_DAILY_API}?limit={limit}", retries=2)
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        log(f"  ! HF Daily 不可用，跳过热度信号：{e}")
        return {}
    out: dict[str, dict] = {}
    for item in data if isinstance(data, list) else []:
        paper = item.get("paper") or {}
        pid = paper.get("id") or ""
        if not pid:
            continue
        out[re.sub(r"v\d+$", "", pid)] = {
            "upvotes": int(paper.get("upvotes") or 0),
            "github": paper.get("githubRepo") or "",
            "stars": int(paper.get("githubStars") or 0),
        }
    return out


# ────────────────────────────── 打分 ──────────────────────────────

SYSTEM_PROMPT = """你是一位资深 AI 系统研究员，为一位工程师选出「今天所有值得读的 arXiv 论文」并排序。

用户兴趣画像：
__INTERESTS__

评分维度（0-10 分）：
- 相关性 40%：与上面关注点的直接相关程度（只是"沾边"给 4 分以下）
- 潜在影响 30%：是否解决真实工程问题、结论能否指导系统设计、有没有可复现的系统级收益
- 新颖性 20%：相对已有工作的实质增量；纯换数据集/换模型/刷点降分
- 可信度 10%：实验是否充分（baseline、ablation、真实延迟/吞吐/硬件数据）；纯 benchmark 排名降分

额外规则：
- 系统/机制/工程洞察类 > 纯刷榜类
- 有开源代码、有真实指标 => 加分
- survey/综述一般 4 分以下（除非是该方向第一篇系统综述）
- 不要被标题里的 "novel framework" 迷惑，看摘要里到底做了什么

只输出 JSON，不要任何解释，格式：
{"picks":[{"id":"2610.01234","score":8.5,"topic":"Agent Infra","why":"一句话中文说明为什么值得读（<=60字，不要复述摘要）","tags":["agent","tool-use"]}]}"""


def llm_ready(cfg: dict) -> bool:
    llm = cfg.get("llm") or {}
    provider = (llm.get("provider") or "none").lower()
    if provider == "none":
        return False
    return provider == "ollama" or bool(llm.get("api_key"))


def llm_chat(cfg: dict, messages: list[dict]) -> str:
    llm = cfg.get("llm") or {}
    provider = (llm.get("provider") or "openai").lower()
    base_url = (llm.get("base_url") or ("http://localhost:11434/v1" if provider == "ollama"
                                        else "https://api.openai.com/v1")).rstrip("/")
    headers = {}
    if provider != "ollama":
        headers["Authorization"] = f"Bearer {llm.get('api_key', '')}"
    body = {
        "model": llm.get("model") or "deepseek-chat",
        "messages": messages,
        "temperature": 0,
        "max_tokens": 4096,
    }
    if provider in ("deepseek", "openai"):
        body["response_format"] = {"type": "json_object"}
    timeout = int(llm.get("timeout_seconds", 120))
    try:
        raw = http_post_json(f"{base_url}/chat/completions", body, timeout=timeout, headers=headers)
    except HTTPError as e:
        if body.pop("response_format", None) is None:
            raise
        log(f"  ! {e.code}，去掉 response_format 重试")
        raw = http_post_json(f"{base_url}/chat/completions", body, timeout=timeout, headers=headers)
    data = json.loads(raw.decode("utf-8"))
    return data["choices"][0]["message"]["content"]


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


def score_with_llm(candidates: list[dict], cfg: dict) -> dict[str, dict]:
    llm = cfg.get("llm") or {}
    batch_size = max(1, int(llm.get("batch_size", 40)))
    abstract_chars = int(llm.get("abstract_chars", 900))
    interests = ""
    interests_path = ROOT / (cfg.get("settings", {}).get("interests_file") or "interests.md")
    if interests_path.exists():
        interests = interests_path.read_text(encoding="utf-8")[:3000]
    system = SYSTEM_PROMPT.replace("__INTERESTS__", interests or "（未提供）")

    results: dict[str, dict] = {}
    total = len(candidates)
    for i in range(0, total, batch_size):
        batch = candidates[i:i + batch_size]
        payload = [{
            "id": p["id"],
            "title": p["title"],
            "abstract": p["abstract"][:abstract_chars],
            "categories": p["categories"][:6],
            "comment": p["comment"][:200],
        } for p in batch]
        user_msg = ("请对下面论文逐篇打分。必须覆盖所有 id，只输出 JSON：\n"
                    + json.dumps(payload, ensure_ascii=False))
        log(f"  LLM 打分 {i + 1}-{min(i + batch_size, total)} / {total} …")
        content = llm_chat(cfg, [{"role": "system", "content": system},
                                 {"role": "user", "content": user_msg}])
        try:
            results.update(parse_picks(content))
        except (ValueError, json.JSONDecodeError) as e:
            log(f"  ! 解析失败，本批判为兜底分：{e}")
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


# ────────────────────────────── 渲染 ──────────────────────────────

def authors_str(p: dict, limit: int = 3) -> str:
    names = p.get("authors") or []
    if not names:
        return "未知"
    if len(names) <= limit:
        return ", ".join(names)
    return ", ".join(names[:limit]) + " 等"


def render_digest(primary: dict | None, rest: list[dict], stats: dict, cfg: dict,
                  local_today: str, low_score: bool = False,
                  min_pick: float = 7.0) -> tuple[str, str]:
    picked = (1 if primary else 0) + len(rest)
    if primary:
        subject = f"[arXiv 精选] {local_today} · {picked} 篇值得读 · {primary['title'][:50]}"
    else:
        subject = f"[arXiv 精选] {local_today} · 没有新论文"
    lines = [f"# arXiv 每日精选 · {local_today}", ""]
    if low_score:
        lines.append(f"> 今天没有论文达到 {min_pick} 分，下面这篇是相对最优，供参考。")
        lines.append("")
    elif picked > 1:
        lines.append(f"> 今日扫描 {stats.get('fresh', 0)} 篇新论文，{picked} 篇达到 {min_pick} 分，全部保留。")
        lines.append("")

    def full_block(p: dict) -> list[str]:
        block: list[str] = []
        if p.get("pick_why"):
            block.append(f"- **一句话**：{p['pick_why']}")
        block.append(f"- **主题**：{p.get('pick_topic') or (p.get('topics') or [''])[0]}")
        cats = " / ".join(p.get("categories", [])[:4]) or p.get("primary_category", "")
        if cats:
            block.append(f"- **分类**：{cats}")
        block.append(f"- **作者**：{authors_str(p)}")
        block.append(f"- **链接**：{p['url']}")
        block.append(f"- **PDF**：{p['pdf']}")
        comment_low = (p.get("comment") or "").lower()
        if p.get("github"):
            block.append(f"- **代码**：{p['github']}")
        elif any(k in comment_low for k in ("github", "project page", "code")):
            block.append("- **代码/项目页**：见备注")
        up = int(p.get("hf_upvotes") or 0)
        if up:
            block.append(f"- **社区热度**：Hugging Face Daily {up} 赞")
        if p.get("pick_tags"):
            block.append(f"- **标签**：{' / '.join(p['pick_tags'])}")
        if p.get("comment"):
            block.append(f"- **备注**：{p['comment'][:160]}")
        block.append("")
        return block

    def compact_block(p: dict, idx: int) -> list[str]:
        block = [f"### {idx}. {p['title']}（{p['score']} 分）", ""]
        if p.get("pick_why"):
            block.append(f"- **一句话**：{p['pick_why']}")
        line = f"- **链接**：{p['url']} · **PDF**：{p['pdf']}"
        if p.get("github"):
            line += f" · **代码**：{p['github']}"
        block.append(line)
        meta = " · ".join(x for x in [
            p.get("pick_topic") or (p.get("topics") or [""])[0],
            " / ".join((p.get("pick_tags") or [])[:3]),
        ] if x)
        if meta:
            block.append(f"- **主题/标签**：{meta}")
        up = int(p.get("hf_upvotes") or 0)
        if up:
            block.append(f"- **社区**：HF Daily {up} 赞")
        block.append("")
        return block

    if primary:
        lines += ["## ⭐ 今日首选", ""] + full_block(primary)
    if rest:
        lines += [f"## 📄 其余值得读（{len(rest)} 篇）", ""]
        for idx, p in enumerate(rest, 1):
            lines += compact_block(p, idx)
    lines.append("---")
    lines.append(f"> 抓取 {stats.get('fetched', 0)} 篇 · 去重 {stats.get('unique', 0)} 篇 · "
                 f"新论文 {stats.get('fresh', 0)} 篇 · 达标 {picked} 篇（阈值 {min_pick} 分）")
    lines.append(f"> 打分方式：{stats.get('scorer', '?')} · 已读去重记录 {stats.get('seen_total', 0)} 篇")
    return subject, "\n".join(lines)


def render_telegram(primary: dict | None, rest: list[dict], stats: dict,
                    local_today: str, min_pick: float) -> str:
    """TG 短版：手机上一眼看完，完整内容看邮件（避开 TG 单条 4096 字符上限）。"""
    lines = [f"📚 arXiv 精选 · {local_today}", ""]
    if primary:
        lines.append(f"⭐ 今日首选（{primary['score']} 分）")
        lines.append(primary["title"])
        lines.append(primary["url"])
        if primary.get("pick_why"):
            lines.append(f"💡 {primary['pick_why']}")
        if primary.get("pick_tags"):
            lines.append("🏷 " + " / ".join(primary["pick_tags"][:4]))
    if rest:
        lines += ["", f"📄 其余值得读（{len(rest)} 篇）"]
        for idx, paper in enumerate(rest[:12], 1):
            lines.append(f"{idx}. {paper['title']}（{paper['score']} 分）")
        if len(rest) > 12:
            lines.append(f"…另有 {len(rest) - 12} 篇，见邮件完整版")
    lines += ["",
              f"🔍 今日扫描 {stats.get('fresh', 0)} 篇 · 达标 {stats.get('picked', 0)} 篇"
              f"（阈值 {min_pick} 分）",
              "完整日报（作者 / PDF / 代码链接）已发邮件 📧"]
    return truncate_bytes("\n".join(lines), 3900)


def md_to_plain(md: str) -> str:
    out = []
    for line in md.splitlines():
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1  \2", line)
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        s = re.sub(r"^#{1,4}\s*", "", s)
        out.append(s)
    return "\n".join(out)


def _inline_html(s: str) -> str:
    s = html_lib.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def md_to_html(md: str) -> str:
    body = []
    for line in md.splitlines():
        s = line.rstrip()
        if not s:
            body.append("<br>")
        elif s.startswith("### "):
            body.append(f"<h4>{_inline_html(s[4:])}</h4>")
        elif s.startswith("## "):
            body.append(f"<h3>{_inline_html(s[3:])}</h3>")
        elif s.startswith("# "):
            body.append(f"<h2>{_inline_html(s[2:])}</h2>")
        elif s.startswith("- "):
            body.append(f"<p style='margin:2px 0'>• {_inline_html(s[2:])}</p>")
        elif s.startswith("> "):
            body.append(f"<p style='color:#666;margin:2px 0'>{_inline_html(s[2:])}</p>")
        elif s == "---":
            body.append("<hr>")
        else:
            body.append(f"<p style='margin:4px 0'>{_inline_html(s)}</p>")
    inner = "\n".join(body)
    return ("<div style='font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;"
            "font-size:14px;line-height:1.65;max-width:780px;color:#1a1a1a'>" + inner + "</div>")


# ────────────────────────────── 推送渠道 ──────────────────────────────

def _need(conf: dict, *keys: str) -> None:
    missing = [k for k in keys if not conf.get(k)]
    if missing:
        raise ValueError(f"缺少配置项：{', '.join(missing)}")


def truncate_bytes(text: str, limit: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    return raw[: limit - 30].decode("utf-8", errors="ignore") + "\n…（内容过长已截断）"


def send_feishu(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "webhook")
    body = f"**{subject}**\n\n{md_to_plain(md)}"
    http_post_json(conf["webhook"], {"msg_type": "text", "content": {"text": truncate_bytes(body, 28000)}})
    return True, "ok"


def send_wecom(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "webhook")
    content = truncate_bytes(f"## {subject}\n\n{md}", 3900)
    resp = json.loads(http_post_json(conf["webhook"], {"msgtype": "markdown", "markdown": {"content": content}}))
    if resp.get("errcode", 0) != 0:
        raise RuntimeError(f"企业微信返回错误：{resp}")
    return True, "ok"


def send_dingtalk(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "webhook")
    url = conf["webhook"]
    content = truncate_bytes(f"### {subject}\n\n{md}", 18000)
    resp = json.loads(http_post_json(url, {"msgtype": "markdown",
                                           "markdown": {"title": subject, "text": content}}))
    if resp.get("errcode", 0) != 0:
        raise RuntimeError(f"钉钉返回错误：{resp}")
    return True, "ok"


def send_telegram(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "bot_token", "chat_id")
    text = truncate_bytes(md_to_plain(md), 4000)
    url = f"https://api.telegram.org/bot{conf['bot_token']}/sendMessage"
    resp = json.loads(http_post_json(url, {"chat_id": conf["chat_id"], "text": text,
                                           "disable_web_page_preview": True}, timeout=30))
    if not resp.get("ok"):
        raise RuntimeError(f"Telegram 返回错误：{resp}")
    return True, "ok"


def send_smtp(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "host", "username", "password")
    host = conf["host"]
    port = int(conf.get("port", 465))
    user = conf["username"]
    sender = conf.get("from") or user
    recipients = conf.get("to") or [user]
    if isinstance(recipients, str):
        recipients = [recipients]

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"{conf.get('subject_prefix', '')}{subject}"
    msg["From"] = formataddr(("arXiv 精选", sender))
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(md_to_plain(md), "plain", "utf-8"))
    msg.attach(MIMEText(md_to_html(md), "html", "utf-8"))

    if conf.get("ssl", True):
        with smtplib.SMTP_SSL(host, port, timeout=30) as srv:
            srv.login(user, conf["password"])
            srv.sendmail(sender, recipients, msg.as_string())
    else:
        with smtplib.SMTP(host, port, timeout=30) as srv:
            srv.starttls()
            srv.login(user, conf["password"])
            srv.sendmail(sender, recipients, msg.as_string())
    return True, "ok"


def send_pushplus(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "token")
    resp = json.loads(http_post_json("https://www.pushplus.plus/send", {
        "token": conf["token"], "title": subject, "content": md, "template": "markdown"}))
    if resp.get("code") != 200:
        raise RuntimeError(f"PushPlus 返回错误：{resp}")
    return True, "ok"


def send_serverchan(conf: dict, subject: str, md: str) -> tuple[bool, str]:
    _need(conf, "sendkey")
    resp = json.loads(http_post_json(f"https://sctapi.ftqq.com/{conf['sendkey']}.send",
                                     {"title": subject, "desp": md}))
    if resp.get("code") != 0:
        raise RuntimeError(f"Server 酱返回错误：{resp}")
    return True, "ok"


CHANNELS = {
    "feishu": send_feishu,
    "wecom": send_wecom,
    "dingtalk": send_dingtalk,
    "telegram": send_telegram,
    "smtp": send_smtp,
    "pushplus": send_pushplus,
    "serverchan": send_serverchan,
}


def print_chat_ids(cfg: dict) -> None:
    """从 getUpdates 里找出给 bot 发过消息的 chat_id，方便首次配置。"""
    conf = (cfg.get("delivery") or {}).get("telegram") or {}
    token = conf.get("bot_token")
    if not token:
        fatal("未配置 TELEGRAM_BOT_TOKEN（.env 或环境变量）")
    try:
        raw = http_get(f"https://api.telegram.org/bot{token}/getUpdates", retries=2)
        data = json.loads(raw.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        fatal(f"调用 Telegram getUpdates 失败：{e}")
    if not data.get("ok"):
        fatal(f"Telegram 返回错误：{data}")
    chats: dict[int, str] = {}
    for upd in data.get("result") or []:
        msg = upd.get("message") or upd.get("channel_post") or upd.get("edited_message") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            desc = (chat.get("username") or chat.get("title")
                    or chat.get("first_name") or chat.get("type") or "")
            chats[chat["id"]] = f"{chat.get('type')} · {desc}"
    if not chats:
        log("没有收到任何消息。请先在 Telegram 里给 bot 发一条消息（点「开始 / Start」），然后再运行一次：")
        log("  python daily.py --get-chat-id")
        return
    for cid, desc in chats.items():
        log(f"chat_id = {cid}   （{desc}）")
        log(f"  → 写进 .env：TELEGRAM_CHAT_ID={cid}")


def deliver(cfg: dict, subject: str, md: str, md_tg: str | None = None) -> bool:
    delivery = cfg.get("delivery") or {}
    channels = delivery.get("channels") or []
    if not channels:
        log("  ! delivery.channels 为空，未推送")
        return False
    ok_any = False
    for name in channels:
        fn = CHANNELS.get(name)
        if fn is None:
            log(f"  ! 未知渠道 {name}（可选：{', '.join(CHANNELS)}）")
            continue
        try:
            # Telegram 发短版提醒，邮件等渠道发完整日报
            body = md_tg if (name == "telegram" and md_tg) else md
            ok, detail = fn(delivery.get(name) or {}, subject, body)
            log(f"  ✓ 已推送到 {name}（{detail}）")
            ok_any = ok_any or ok
        except Exception as e:  # noqa: BLE001
            log(f"  ✗ 推送到 {name} 失败：{e}")
    return ok_any


# ────────────────────────────── 状态 ──────────────────────────────

def load_state(cfg: dict) -> tuple[dict, dict]:
    path = ROOT / (cfg.get("settings", {}).get("state_file") or "state/seen.json")
    if not path.exists():
        return {}, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}, {}
    return data.get("papers") or {}, data.get("meta") or {}


def save_state(cfg: dict, papers: dict, meta: dict) -> None:
    settings = cfg.get("settings") or {}
    path = ROOT / (settings.get("state_file") or "state/seen.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "papers": papers, "meta": meta},
                               ensure_ascii=False, indent=2), encoding="utf-8")


def prune_seen(seen: dict, retention_days: int, today: str) -> dict:
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=retention_days)).strftime("%Y-%m-%d")
    return {pid: day for pid, day in seen.items() if day >= cutoff}


# ────────────────────────────── 主流程 ──────────────────────────────

def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="arXiv 每日精选")
    parser.add_argument("--config", default=str(ROOT / "config.toml"), help="配置文件路径")
    parser.add_argument("--dry-run", action="store_true", help="只抓取和打分，不推送、不写状态")
    parser.add_argument("--force", action="store_true", help="忽略已读记录")
    parser.add_argument("--no-hf", action="store_true", help="不使用 Hugging Face 热度信号")
    parser.add_argument("--min-score", type=float, default=None,
                        help="临时覆盖达标分数线（例如 --min-score 6.0 多看几篇）")
    parser.add_argument("--get-chat-id", action="store_true",
                        help="从 bot 的最近消息里查出 chat_id（首次配置 Telegram 用）")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    except (AttributeError, OSError):
        pass

    args = parse_args(argv)
    load_dotenv()
    cfg = load_config(Path(args.config))
    if args.get_chat_id:
        print_chat_ids(cfg)
        return 0
    settings = cfg.get("settings") or {}
    delivery = cfg.get("delivery") or {}
    tz = timezone(timedelta(hours=int(settings.get("utc_offset_hours", 8))))

    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=int(settings.get("lookback_hours", 36)))
    local_today = now.astimezone(tz).date().isoformat()
    seen, meta = ({}, {}) if args.dry_run else load_state(cfg)

    log(f"══ arXiv 每日精选 · {local_today} ══")
    log(f"抓取窗口：{start:%Y-%m-%d %H:%M}Z → {now:%Y-%m-%d %H:%M}Z，已读记录 {len(seen)} 篇")

    # 1) 抓取
    topics = cfg.get("topics") or []
    if not topics:
        fatal("config.toml 里没有 [[topics]]，请先配置跟踪主题")
    stats = {"fetched": 0, "unique": 0, "fresh": 0, "scorer": "", "seen_total": 0}
    candidates: dict[str, dict] = {}
    for idx, topic in enumerate(topics):
        if idx:
            time.sleep(3.5)  # arXiv 礼貌间隔
        name = topic.get("name") or f"topic{idx + 1}"
        try:
            papers = fetch_topic(topic, start, now, settings)
        except Exception as e:  # noqa: BLE001
            log(f"[抓取] {name}：失败（{e}）")
            continue
        stats["fetched"] += len(papers)
        log(f"[抓取] {name}：{len(papers)} 篇")
        for paper in papers:
            if paper["id"] in candidates:
                candidates[paper["id"]]["topics"].append(name)
            else:
                paper["topics"] = [name]
                candidates[paper["id"]] = paper

    # 2) 社区热度
    if settings.get("hf_boost", True) and not args.no_hf:
        hf = fetch_hf_daily()
        log(f"[热度] Hugging Face Daily 覆盖 {len(hf)} 篇")
        for pid, paper in candidates.items():
            info = hf.get(pid)
            if info:
                paper["hf_upvotes"] = info["upvotes"]
                paper["github"] = paper.get("github") or info["github"]
    stats["unique"] = len(candidates)

    # 3) 去重
    fresh = [p for p in candidates.values() if args.force or p["id"] not in seen]
    stats["fresh"] = len(fresh)
    stats["seen_total"] = len(seen)
    log(f"[去重] 候选 {len(candidates)} 篇 → 新论文 {len(fresh)} 篇")

    if not fresh:
        log("今天没有新论文，结束。")
        if delivery.get("send_when_empty") and not args.dry_run:
            subject, md = render_digest(None, [], stats, cfg, local_today)
            deliver(cfg, subject, md)
        return 0

    # 4) 打分
    use_llm = llm_ready(cfg)
    stats["scorer"] = f"LLM({(cfg.get('llm') or {}).get('model', '?')})" if use_llm else "关键词启发式（未配置 LLM key）"
    log(f"[打分] 方式：{stats['scorer']}")
    scores = score_with_llm(fresh, cfg) if use_llm else {}
    heuristic = score_heuristic(fresh, cfg)
    for paper in fresh:
        pick = scores.get(paper["id"])
        if pick is None:
            pick = heuristic[paper["id"]]
            pick["why"] = f"（兜底分）{pick['why']}"
        paper["score"] = pick["score"]
        paper["pick_why"] = pick["why"]
        paper["pick_topic"] = pick.get("topic") or (paper.get("topics") or [""])[0]
        paper["pick_tags"] = pick.get("tags") or []

    # 5) 排序 + 选片：达到分数线的一律保留，不设数量上限
    ranked = rank_candidates(fresh, cfg, meta)
    min_pick = float(args.min_score if args.min_score is not None
                     else settings.get("min_pick_score", 7.0))
    max_daily = int(settings.get("max_daily_picks", 0) or 0)
    picks = [p for p in ranked if p["score"] >= min_pick]
    if max_daily > 0:
        picks = picks[:max_daily]
    low_score = False
    if not picks and ranked and settings.get("fallback_to_best", True):
        picks = ranked[:1]
        low_score = True
    primary = picks[0] if picks else None
    rest = picks[1:]
    stats["picked"] = len(picks)
    stats["min_pick"] = min_pick

    # 6) 渲染 + 落地
    subject, md = render_digest(primary, rest, stats, cfg, local_today,
                                low_score=low_score, min_pick=min_pick)
    tg_text = render_telegram(primary, rest, stats, local_today, min_pick) if primary else None
    if primary:
        log("")
        log(f"今日首选：{primary['title']}（{primary['score']} 分）")
        log(f"  {primary['url']}")
        log(f"达标 {len(picks)} 篇（阈值 {min_pick} 分，不设上限）")
    if low_score:
        log(f"! 今天没有论文达到 {min_pick} 分，推送相对最优的一篇")

    if not args.dry_run:
        out_dir = ROOT / (settings.get("output_dir") or "output")
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{local_today}.md").write_text(md, encoding="utf-8")
        log(f"[归档] {out_dir / (local_today + '.md')}")

    # 7) 推送
    if args.dry_run:
        log("\n" + "─" * 70 + "\n" + md + "\n" + "─" * 70)
        if tg_text:
            log("\n【Telegram 短版】\n" + tg_text + "\n" + "─" * 70)
        log("（dry-run：未推送、未写状态）")
        return 0
    if not picks:
        log("没有达标的论文，跳过推送。")
    else:
        deliver(cfg, subject, md, md_tg=tg_text)

    # 8) 记录状态：所有候选都记，避免明天重复评分
    for paper in candidates.values():
        seen[paper["id"]] = local_today
    seen = prune_seen(seen, int(settings.get("seen_retention_days", 120)), local_today)
    meta["last_primary_topic"] = primary.get("pick_topic") if primary else meta.get("last_primary_topic")
    meta["last_run"] = now.isoformat()
    save_state(cfg, seen, meta)
    log(f"[状态] 已记录 {len(seen)} 篇")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
