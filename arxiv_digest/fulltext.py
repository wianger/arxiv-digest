"""全文深读：arXiv HTML / PDF 抽取、配图挑选、深读候选"""
from __future__ import annotations

import hashlib
import html as html_lib
import importlib.util
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html.parser import HTMLParser

from .core import RateLimiter, clean, http_get, log
from .llm import BudgetExceeded, budget_left, llm_json
from .prompts import _deep_prompt, _focus_fit_prompt, wrap_paper_data
from .rubric import RED_FLAG_CAP, _num, drop_red_flags, parse_rubric, rubric_for, weighted_score
from .store import load_doc, save_doc

_HTML_SKIP = {"script", "style", "nav", "header", "footer", "noscript", "svg", "math"}


_HTML_BREAK = {"p", "li", "div", "section", "br", "tr", "td", "blockquote", "pre", "figcaption"}


class _HTMLText(HTMLParser):
    """把 arXiv 的 LaTeXML HTML 正文抽成纯文本，保留标题层级、保留公式 alttext。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "math":
            alt = dict(attrs).get("alttext")
            if alt:
                self.parts.append(f" {alt} ")
            self.skip += 1
        elif tag in _HTML_SKIP:
            self.skip += 1
        elif tag in ("h1", "h2", "h3", "h4", "h5"):
            self.parts.append("\n\n## ")
        elif tag in _HTML_BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "math" or tag in _HTML_SKIP:
            if self.skip:
                self.skip -= 1
        elif tag in ("p", "li", "h1", "h2", "h3", "h4", "h5", "tr", "blockquote",
                     "pre", "figcaption"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def html_to_text(raw_html: str) -> str:
    parser = _HTMLText()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:  # noqa: BLE001
        pass
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n[ \t]*\n+", "\n\n", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def pdf_parser_available() -> bool:
    return importlib.util.find_spec("pypdfium2") is not None


_PDFIUM_LOCK = threading.Lock()  # PDFium 不是线程安全的，精读是多线程跑的


def _pdfium_text(raw: bytes) -> str:
    import pypdfium2

    parts: list[str] = []
    with _PDFIUM_LOCK:
        doc = pypdfium2.PdfDocument(raw)
        try:
            for page in doc:
                textpage = page.get_textpage()
                chunk = textpage.get_text_range()
                textpage.close()
                page.close()
                parts.append(chunk)
        finally:
            doc.close()
    return "\n".join(parts)


_LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}


def _join_line_breaks(text: str) -> str:
    """合并行尾断词。step-level 这类本来就带连字符的词，同一篇里别处也这么写时保留连字符。"""
    hyphenated = set(re.findall(r"[a-z]+-[a-z]+", text.lower()))

    def join(m: re.Match) -> str:
        left, right = m.groups()
        return f"{left}-{right}" if f"{left}-{right}".lower() in hyphenated else left + right
    return re.sub(r"([A-Za-z]*[a-z])(?:\ufffe|-\n)([a-z]+)", join, text)


def clean_pdf_text(text: str) -> str:
    """统一换行、合并行尾断词（PDFium 用 U+FFFE 标记）、展开连字。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _join_line_breaks(text).replace("\ufffe", "")
    for lig, plain in _LIGATURES.items():
        text = text.replace(lig, plain)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def fetch_pdf_text(paper_id: str, reasons: list[str] | None = None, url: str = "") -> str | None:
    """下载 PDF 抽正文（需要 pypdfium2）。
    url 为空时下载 arXiv 的 PDF；会议论文传入论文集里的 PDF 地址。
    失败原因追加到 reasons（如果传入）。"""
    note = reasons.append if reasons is not None else (lambda _msg: None)
    if not pdf_parser_available():
        note("PDF：未安装 PDF 解析库")
        return None
    try:
        raw = http_get(url or f"https://arxiv.org/pdf/{paper_id}", timeout=120, retries=2)
    except Exception as e:  # noqa: BLE001
        note(f"PDF：下载失败（{_short_error(e)}）")
        return None
    try:
        text = clean_pdf_text(_pdfium_text(raw))
    except Exception as e:  # noqa: BLE001
        note(f"PDF：解析失败（{_short_error(e)}）")
        return None
    text = drop_pdf_references(text)
    if len(text) < MIN_FULLTEXT_CHARS:
        note(f"PDF：正文太短（{len(text)} 字符，可能是扫描件）")
        return None
    return text


def extract_figures(raw_html: str, base_url: str = "https://arxiv.org/html/") -> list[dict]:
    """从 arXiv HTML 里抽 figure 图片（跳过表格图、过小的图标）。

    兼容两种 arXiv HTML 写法：老版用 <img src=...>，新版常用
    <object type="image/svg+xml" data="...svg">（矢量图）。
    """
    figures: list[dict] = []
    for block in re.findall(r"<figure[^>]*>.*?</figure>", raw_html, re.S):
        cap_match = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", block, re.S)
        caption = ""
        if cap_match:
            caption = clean(html_lib.unescape(re.sub(r"<[^>]+>", " ", cap_match.group(1))))
        if caption.lower().startswith(("table", "算法", "algorithm")):
            continue
        tag = ""
        src = ""
        img_match = re.search(r"<img[^>]*>", block)
        if img_match:
            tag = img_match.group(0)
            src_match = re.search(r'src="([^"]+)"', tag)
            if src_match:
                src = src_match.group(1).strip()
        if not src:
            obj_match = re.search(r"<object[^>]*>", block)
            if obj_match:
                tag = obj_match.group(0)
                data_match = re.search(r'data="([^"]+)"', tag)
                if data_match:
                    src = data_match.group(1).strip()
        if not src:  # 内联 <svg> 的图没有独立 URL，邮件和归档都用不了，跳过
            continue
        width = _int_attr(tag, "width")
        height = _int_attr(tag, "height")
        alt_match = re.search(r'alt="([^"]*)"', tag)
        alt = clean(html_lib.unescape(alt_match.group(1))) if alt_match else ""
        if src.startswith("//"):
            url = "https:" + src
        elif src.startswith("http"):
            url = src
        elif src.startswith("/"):
            url = "https://arxiv.org" + src
        else:
            url = base_url + src
        kind = "svg" if url.lower().split("?")[0].endswith(".svg") else "raster"
        figures.append({"url": url, "caption": caption, "width": width,
                        "height": height, "alt": alt, "kind": kind})
    return figures


def _int_attr(tag: str, name: str) -> int:
    match = re.search(rf'{name}="(\d+)"', tag)
    return int(match.group(1)) if match else 0


_FIGURE_HINTS = ("overview", "architecture", "framework", "pipeline", "system",
                 "design", "illustration", "teaser", "motivation", "workflow",
                 "approach", "structure", "overview of")


def figure_score(fig: dict) -> float:
    """给候选图打分：优先 overview/architecture 类、尺寸合理、带完整 caption。"""
    width = int(fig.get("width") or 0)
    height = int(fig.get("height") or 0)
    if width and width < 120:
        return -1.0
    if height and height < 80:
        return -1.0
    aspect = (width / height) if (width and height) else 2.0
    if width and height and not 0.4 <= aspect <= 3.5:
        return -1.0
    caption = str(fig.get("caption") or "").lower()
    alt = str(fig.get("alt") or "").lower()
    score = 0.0
    for hint in _FIGURE_HINTS:
        if hint in caption:
            score += 1.0
            break
    if len(caption) >= 60:
        score += 0.5
    if width and height and 1.0 <= aspect <= 2.6:
        score += 0.5
    if "uncaptioned" in alt:
        score -= 1.0
    return score


def image_dimensions(data: bytes) -> tuple[int, int] | None:
    """解析 PNG/JPEG/GIF/WEBP 头部拿真实像素尺寸，用于过滤小图。"""
    if data.startswith(b"\x89PNG") and len(data) >= 24:
        width = int.from_bytes(data[16:20], "big")
        height = int.from_bytes(data[20:24], "big")
        return width, height
    if data.startswith(b"GIF8") and len(data) >= 10:
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8X":
            return (1 + int.from_bytes(data[24:27], "little"),
                    1 + int.from_bytes(data[27:30], "little"))
        if chunk == b"VP8 ":
            return (int.from_bytes(data[26:28], "little") & 0x3FFF,
                    int.from_bytes(data[28:30], "little") & 0x3FFF)
    if data.startswith(b"\xff\xd8"):
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3):
                height = int.from_bytes(data[i + 5:i + 7], "big")
                width = int.from_bytes(data[i + 7:i + 9], "big")
                return width, height
            if marker == 0xD8 or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if i + 4 > len(data):
                break
            seg_len = int.from_bytes(data[i + 2:i + 4], "big")
            i += 2 + seg_len
    return None


def shrink_image(data: bytes, ctype: str, max_width: int = 1100,
                 quality: int = 82) -> tuple[bytes, str]:
    """用 Pillow 把大图缩到 max_width 宽并重新编码为 JPEG；Pillow 缺失/失败则原样返回。"""
    try:
        from io import BytesIO

        from PIL import Image
    except ImportError:
        return data, ctype
    try:
        image = Image.open(BytesIO(data))
        if image.mode in ("RGBA", "LA", "P"):
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        else:
            image = image.convert("RGB")
        if image.width > max_width:
            height = max(1, int(image.height * max_width / image.width))
            image = image.resize((max_width, height), Image.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        resized = buffer.getvalue()
        if resized and len(resized) < len(data):
            return resized, "image/jpeg"
    except Exception:  # noqa: BLE001
        return data, ctype
    return data, ctype


def fetch_image(url: str, max_bytes: int = 2_600_000,
                min_width: int = 260, min_height: int = 90) -> tuple[bytes, str] | None:
    """下载配图并校验格式/真实尺寸（避免把图标、小图塞进邮件）。"""
    try:
        raw = http_get(url, timeout=60, retries=2)
    except Exception:  # noqa: BLE001
        return None
    if not raw or len(raw) > max_bytes:
        return None
    if raw.startswith(b"\x89PNG"):
        ctype = "image/png"
    elif raw.startswith(b"\xff\xd8"):
        ctype = "image/jpeg"
    elif raw.startswith(b"GIF8"):
        ctype = "image/gif"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        ctype = "image/webp"
    else:
        return None
    dims = image_dimensions(raw)
    if dims:
        width, height = dims
        if width < min_width or height < min_height:
            return None
    return raw, ctype


def choose_figures(paper: dict, limit: int = 3) -> list[dict]:
    """按打分返回前几张候选图（下载失败时可依次尝试下一张）。"""
    candidates = [f for f in (paper.get("figures") or []) if figure_score(f) > 0]
    candidates.sort(key=figure_score, reverse=True)
    return candidates[:limit]


MIN_FULLTEXT_CHARS = 4000
DEEP_FAIL_LABELS = {"no_fulltext": "取不到全文", "llm": "模型调用失败", "budget": "时间预算不足"}


def _short_error(e: Exception) -> str:
    code = getattr(e, "code", None)
    if isinstance(code, int):
        return f"HTTP {code}"
    return type(e).__name__


def drop_references(text: str) -> str:
    """去掉参考文献、致谢和页脚（HTML 抽取结果，标题以 ## 开头），正文和附录都保留。"""
    sections = re.split(r"\n(?=##)", text)
    skip = re.compile(r"##\s*(?:[\dIVX]+\.?\s+)?(?:References|Bibliography|Acknowledge?ments?\b.*)?\s*(?:\n|$)", re.I)
    return "\n".join(sec for sec in sections if not skip.match(sec))


def drop_pdf_references(text: str) -> str:
    """PDF 文本没有标题标记：去掉从 References 到附录开头的部分；没有附录就去到末尾。"""
    parts = re.split(r"\n\s*(?:References|REFERENCES)\s*\n", text, maxsplit=1)
    if len(parts) < 2:
        return text
    appendix = re.search(r"\n\s*(?:(?:Appendix|APPENDIX|Appendices|Supplementary Material)\b|A\.?[ ]+[A-Z][\w ,&-]{3,60}\n)",
                         parts[1])
    return parts[0] + (parts[1][appendix.start():] if appendix else "")


def _html_fulltext(raw: bytes) -> tuple[str, list[dict]]:
    html = raw.decode("utf-8", errors="ignore")
    return drop_references(html_to_text(html)), extract_figures(html)


def fetch_fulltext(paper_id: str, timeout: int = 60,
                   reasons: list[str] | None = None) -> tuple[str, str, list[dict]] | None:
    """先取 arXiv 官方 HTML，取不到再解析 PDF。返回 (正文, 来源, 配图)，来源为 html / pdf。
    都失败时返回 None，各来源的失败原因追加到 reasons（如果传入）。"""
    note = reasons.append if reasons is not None else (lambda _msg: None)
    try:
        raw = http_get(f"https://arxiv.org/html/{paper_id}", timeout=timeout, retries=2)
        text, figures = _html_fulltext(raw)
        if len(text) >= MIN_FULLTEXT_CHARS:
            return text, "html", figures
        note(f"arXiv HTML：正文太短（{len(text)} 字符）")
    except Exception as e:  # noqa: BLE001
        note(f"arXiv HTML：{_short_error(e)}")
    pdf_text = fetch_pdf_text(paper_id, reasons=reasons)
    return (pdf_text, "pdf", []) if pdf_text else None


_ABSTRACT_LINE = re.compile(r"^(?:#+\s*)?(?:\d+\.?\s*)?abstract[.:：]?\s*$", re.I | re.M)
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_FRONT_MATTER_LINE = re.compile(
    r"^(?:affiliation:|corresponding author|equal contribution|\*?\s*equal contribution|"
    r"work done (?:at|while)|project page|code:|thanks:).*$", re.I | re.M)


def load_fulltext(paper: dict, reasons: list[str]) -> tuple[str, str, list[dict]] | None:
    if paper.get("source") == "venue" and not paper.get("arxiv_id"):  # 会议论文：直接读论文集里的 PDF
        text = fetch_pdf_text(paper["id"], reasons=reasons, url=paper["pdf"])
        return (text, "pdf", []) if text else None
    return fetch_fulltext(paper.get("arxiv_id") or paper["id"], reasons=reasons)


def blind_front_matter(text: str, title: str = "") -> str:
    """隐去作者信息（打分时减少名气偏见）：去掉摘要之前的作者、机构、致谢脚注，
    以及正文里的邮箱。找不到「Abstract」标题时只删机构 / 通讯作者行和邮箱。"""
    match = _ABSTRACT_LINE.search(text[:6000])
    if match:
        head = f"## {title}\n" if title else ""
        text = head + text[match.start():]
    else:
        text = _FRONT_MATTER_LINE.sub("", text)
    return _EMAIL.sub("[email]", text)


def parse_deep(content: str, section: str = "infra") -> dict:
    """解析精读输出。总分 = 分项按权重加权（命中红旗项封顶），见 rubric.py；
    分项不完整时报错，由调用方要求模型重写。"""
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))

    parsed = parse_rubric(obj, section)
    if not parsed:
        raise ValueError("分项分（rubric）不完整")
    rubric, red_flags = parsed
    score = weighted_score(rubric, red_flags, section)

    def as_list(value, limit: int = 4) -> list[str]:
        if isinstance(value, str):
            value = [value]
        return [clean(str(v)) for v in (value or []) if str(v).strip()][:limit]

    return {
        "score": round(score, 2),
        "uncapped_score": weighted_score(rubric, [], section) if red_flags else None,
        "rubric": rubric,
        "red_flags": red_flags,
        "problem": clean(str(obj.get("problem") or "")),
        "summary": clean(str(obj.get("summary") or "")),
        "verdict": clean(str(obj.get("verdict") or "")),
        "highlights": as_list(obj.get("highlights")),
        "evidence": clean(str(obj.get("evidence") or "")),
        "limitations": clean(str(obj.get("limitations") or "")),
        "takeaway": clean(str(obj.get("takeaway") or "")),
        "topic": clean(str(obj.get("topic") or "")),
    }


def select_deep_read_pool(candidates: list[dict], top_n: int, min_pick: float,
                          boundary_band: float, boundary_extra: int) -> list[dict]:
    """挑选要读全文的论文：摘要分前 top_n 名 + 阈值附近的边界候选。

    边界候选（|摘要分 - 阈值| <= boundary_band，最多 boundary_extra 篇）也读全文，
    保证"是否达标"尽量由全文深读分决定，而不是被摘要粗分的抖动切换。
    """
    ordered = sorted(candidates, key=lambda p: (-float(p.get("score") or 0), str(p["id"])))
    chosen = ordered[:max(1, int(top_n))]
    chosen_ids = {p["id"] for p in chosen}
    extras: list[dict] = []
    if boundary_extra > 0 and boundary_band > 0:
        for paper in ordered:
            if paper["id"] in chosen_ids:
                continue
            score = float(paper.get("score") or 0)
            if abs(score - min_pick) <= boundary_band + 1e-9:
                extras.append(paper)
                if len(extras) >= int(boundary_extra):
                    break
    return chosen + extras


def _mark_deep_failed(paper: dict) -> None:
    """进了深读名单但没读成（无全文 / LLM 失败 / 预算不足）。

    规则：必须读完全文才能评分入选，所以这类论文当天不入选；同时不写 seen，
    下次运行（仍在 lookback 窗口内）会重新尝试深读，而不是被永久丢弃。"""
    if paper.get("deep"):
        return
    paper["deep"] = None
    paper["deep_failed"] = True


def selection_pool(ranked: list[dict]) -> list[dict]:
    """选片候选池：只有全文深读成功的论文（必须读完全文才能评分入选，没有例外）。"""
    return [p for p in ranked if p.get("deep")]


def _deep_read_one(cfg: dict, paper: dict, system: str,
                   limiter: RateLimiter, stop: threading.Event,
                   cache: dict | None = None, cache_key: str = "",
                   section: str = "infra", threshold: float | None = None,
                   slot: str = "", daily: dict | None = None,
                   extra_interests: str = "") -> tuple[str, object]:
    """单篇深读（在线程池里跑）：命中缓存直接返回 → 日报读过（daily，专题用）就沿用 →
    否则取全文 → LLM 深读。
    返回 (状态, 结果)：ok / cached / reused → (deep, 来源, 配图)；no_fulltext → 失败原因列表。
    异常原样抛给主线程处理。cache 在这里只读，写入由主线程统一做。"""
    if stop.is_set():
        return "skipped", None
    hit = (cache or {}).get(slot or paper["id"])
    if hit and hit.get("key") == cache_key and hit.get("deep"):
        return "cached", (hit["deep"], hit.get("source") or "html", hit.get("figures") or [])
    if daily:
        if budget_left() < 30:
            return "budget", None
        deep = focus_from_daily(cfg, paper, daily["deep"], section, extra_interests)
        return "reused", (deep, daily.get("source") or "html", daily.get("figures") or [])
    if budget_left() < 90:
        return "budget", None
    limiter.wait()  # 对 arXiv 友好：全文请求之间保持最小间隔
    reasons: list[str] = []
    fulltext = load_fulltext(paper, reasons)
    if not fulltext:
        return "no_fulltext", reasons
    text, source, figures = fulltext
    text = blind_front_matter(text, paper["title"])
    user_msg = wrap_paper_data(
        f"标题：{paper['title']}\n"
        f"分类：{', '.join(paper['categories'][:6])}\n"
        f"摘要：{paper['abstract'][:1200]}\n\n"
        f"全文：\n{text}"
    ) + "\n\n请按系统提示输出 JSON。"
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user_msg}]
    deep = llm_json(cfg, messages, lambda content: parse_deep(content, section),
                    max_tokens=DEEP_MAX_TOKENS)
    deep = _revote_if_boundary(cfg, deep, messages, section, threshold)
    return "ok", (deep, source, figures)


def _revote_if_boundary(cfg: dict, deep: dict, messages: list[dict],
                        section: str, threshold: float | None) -> dict:
    """阈值附近多次打分：精读分离阈值不超过 0.3 时，再用较高温度打 2 次，
    取总分为中位数的那一次（保留它的评语，分项和文字保持一致）。

    温度 0 时同一输入的输出几乎固定，重复打分没有信息量，所以额外的两次用 0.7。"""
    if threshold is None or abs(float(deep["score"]) - threshold) > 0.3:
        return deep
    votes = [deep]
    for _ in range(2):
        try:
            votes.append(llm_json(cfg, messages, lambda content: parse_deep(content, section),
                                  temperature=0.7, max_tokens=DEEP_MAX_TOKENS))
        except BudgetExceeded:
            break
        except Exception as e:  # noqa: BLE001  复评失败不影响第一次的结果
            log(f"    ! 阈值附近的追加打分失败：{e}")
    if len(votes) < 2:
        return deep
    ordered = sorted(votes, key=lambda d: float(d["score"]))
    chosen = dict(ordered[(len(ordered) - 1) // 2])
    chosen["votes"] = [float(d["score"]) for d in votes]
    return chosen


# ── 专题沿用日报的精读 ───────────────────────────────────────────────
# 除「方向契合」外的分项不随读者兴趣变：专题遇到日报已经精读过的论文，
# 沿用日报的分项和评语，只判断是否属于专题、重评「方向契合」，两边的分数就一致，
# 也省一次读全文。日报的精读缓存在这里只读。

def daily_deep_hit(cfg: dict, paper: dict, section: str, daily_cache: dict) -> dict | None:
    """日报精读缓存里这篇论文的结果；提示词、模型或论文版本变了（缓存键不同）时为 None。"""
    hit = daily_cache.get(paper["id"])
    if hit and hit.get("deep") and hit.get("key") == deep_cache_key(cfg, paper, _deep_prompt(section)):
        return hit
    return None


def reusable_daily_ids(cfg: dict, papers: list[dict], section: str) -> set[str]:
    """日报已经精读过、专题可以沿用的论文（不占专题的精读名额）。"""
    daily_cache = load_doc("deep_cache")["papers"]
    return {p["id"] for p in papers if daily_deep_hit(cfg, p, section, daily_cache)}


def parse_focus_fit(content: str, section: str) -> dict:
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))
    if not isinstance(obj.get("in_focus"), bool):
        raise ValueError("缺少 in_focus")
    out: dict = {"in_focus": obj["in_focus"], "reason": clean(str(obj.get("reason") or ""))[:120]}
    if any(i["key"] == "fit" for i in rubric_for(section)["items"]):
        entry = obj.get("fit")
        score = _num(entry.get("score") if isinstance(entry, dict) else entry)
        if score is None:
            raise ValueError("缺少 fit 分")
        reason = clean(str(entry.get("reason") or "")) if isinstance(entry, dict) else ""
        out["fit"] = {"score": round(score, 2), "reason": reason[:120]}
    return out


def _ask_focus(cfg: dict, paper: dict, daily: dict, section: str, extra_interests: str) -> dict:
    user_msg = wrap_paper_data(
        f"标题：{paper['title']}\n"
        f"摘要：{(paper.get('abstract') or '')[:1200]}\n\n"
        f"精读笔记：{daily.get('problem') or ''} {daily.get('summary') or ''}\n"
        f"要点：{'；'.join(daily.get('highlights') or [])}"
    ) + "\n\n请按系统提示输出 JSON。"
    messages = [{"role": "system", "content": _focus_fit_prompt(section, extra_interests)},
                {"role": "user", "content": user_msg}]
    return llm_json(cfg, messages, lambda content: parse_focus_fit(content, section), max_tokens=400)


def check_in_focus(cfg: dict, paper: dict, section: str, extra_interests: str) -> bool:
    """专题推送前的切题检查：只看精读笔记，判断论文是不是真的属于这个细分方向。"""
    return bool(_ask_focus(cfg, paper, paper.get("deep") or {}, section, extra_interests)["in_focus"])


def focus_from_daily(cfg: dict, paper: dict, daily: dict, section: str, extra_interests: str) -> dict:
    """用日报的精读结果给专题打分：只调一次模型（不读全文）判断是否属于专题、重评方向契合；
    其他分项、红旗项和评语照搬，总分按同样的权重算。不属于专题的封顶 5 分。"""
    check = _ask_focus(cfg, paper, daily, section, extra_interests)
    rubric = {k: dict(v) for k, v in daily["rubric"].items()}
    if "fit" in check:
        rubric["fit"] = check["fit"]
    flags = list(daily.get("red_flags") or [])
    uncapped = weighted_score(rubric, [], section)
    score = weighted_score(rubric, flags, section)
    if not check["in_focus"]:
        score = min(score, RED_FLAG_CAP)
    deep = {k: v for k, v in daily.items() if k not in ("votes", "model_score")}
    deep.update(score=score, uncapped_score=uncapped if score < uncapped else None,
                rubric=rubric, red_flags=flags, from_daily=True, in_focus=check["in_focus"])
    if not check["in_focus"]:
        deep["verdict"] = f"不属于本专题：{check['reason']}"
    return deep


# ── 精读缓存 ─────────────────────────────────────────────────────────────
# 同一篇论文在同样的提示词 / 模型下只精读一次：重跑（推送失败后补跑、
# --force、超时重跑）时直接复用，省钱也让结果一致。缓存的都是读完全文后得到的结果。

def deep_cache_key(cfg: dict, paper: dict, system: str) -> str:
    parts = [system, str((cfg.get("llm") or {}).get("model") or ""), "with-appendix",
             str(paper.get("updated") or ""), paper.get("title") or "",
             (paper.get("abstract") or "")[:1200]]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def cached_deep_ids(cfg: dict, papers: list[dict], section: str, extra_interests: str = "") -> set[str]:
    """已经有精读缓存、再读不花钱的论文（缓存位和 deep_read_candidates 的一致）。"""
    system = _deep_prompt(section, extra_interests)
    cache = load_doc("focus_deep_cache" if extra_interests else "deep_cache")["papers"]
    suffix = _cache_suffix(extra_interests)
    return {p["id"] for p in papers
            if (hit := cache.get(p["id"] + suffix)) and hit.get("deep") and hit.get("key") == deep_cache_key(cfg, p, system)}


def _cache_suffix(extra_interests: str) -> str:
    """两个专题读同一篇论文时各占一个缓存位，互不覆盖（否则每天都要重新精读）。"""
    return "@" + hashlib.sha256(extra_interests.encode()).hexdigest()[:8] if extra_interests else ""


def cacheable_figures(figures: list[dict], limit: int = 6) -> list[dict]:
    """缓存里只留挑图要用的字段。"""
    keep = ("url", "caption", "width", "height", "alt", "kind")
    return [{k: f.get(k) for k in keep} for f in (figures or []) if f.get("url")][:limit]


def prune_deep_cache(papers: dict, today: str, days: int) -> dict:
    if days <= 0:
        return {}
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    return {pid: v for pid, v in papers.items() if str(v.get("date") or "") >= cutoff}


DEEP_WORKERS = 4           # 同时读几篇全文
DEEP_FETCH_INTERVAL = 1.2  # 两次全文请求至少隔几秒
DEEP_MAX_TOKENS = 1400  # 精读 JSON 的输出上限（含分项依据）


def deep_read_candidates(cfg: dict, candidates: list[dict],
                         section: str = "infra", today: str = "",
                         save_cache: bool = True, stats: dict | None = None,
                         threshold: float | None = None, extra_interests: str = "") -> int:
    """对摘要分最高的前 N 篇读 arXiv 全文，二次评分并补全内容。返回成功篇数（含缓存命中）。

    DEEP_WORKERS 路并行：全文请求经共享限速器保持间隔，
    LLM 调用并行。结果按候选顺序处理，日志与熔断判断与串行时一致。
    today 非空时使用精读缓存；save_cache=False（dry-run）只读不写。
    stats 传入时累计 deep_cached、deep_fail_reasons、red_flags。
    threshold 是该分区的入选阈值，用于边界复评（见 _revote_if_boundary）。
    extra_interests 追加到兴趣画像后（专题用）；提示词不同，缓存键也就和日报的不同。
    """
    if not candidates:
        return 0
    system = _deep_prompt(section, extra_interests)
    use_cache = bool(today)
    cache_name = "focus_deep_cache" if extra_interests else "deep_cache"
    cache_doc = load_doc(cache_name) if use_cache else {"papers": {}}
    cache: dict = dict(cache_doc["papers"])
    keys = {p["id"]: deep_cache_key(cfg, p, system) for p in candidates} if use_cache else {}
    daily: dict[str, dict] = {}
    if extra_interests and use_cache:  # 专题：日报已经精读过的沿用（见 focus_from_daily）
        daily_cache = load_doc("deep_cache")["papers"]
        daily = {p["id"]: h for p in candidates if (h := daily_deep_hit(cfg, p, section, daily_cache))}
    suffix = _cache_suffix(extra_interests)
    cache_dirty = False
    stats = stats if stats is not None else {}
    fail_reasons = stats.setdefault("deep_fail_reasons", {})

    def count_fail(kind: str, n: int = 1) -> None:
        fail_reasons[kind] = fail_reasons.get(kind, 0) + n
    workers = DEEP_WORKERS
    limiter = RateLimiter(DEEP_FETCH_INTERVAL)
    stop = threading.Event()
    ok = 0
    consecutive_failures = 0
    total = len(candidates)

    def give_up(rest: list[dict]) -> None:
        stop.set()
        for paper in rest:
            _mark_deep_failed(paper)

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="deep") as pool:
        # 滑动窗口：最多只领先当前处理位置 workers 篇提交，熔断/预算停止时
        # 白跑的请求不超过 workers-1 篇（一次性全部提交的话，失败很快时会全部跑完）
        futures: dict[int, object] = {}

        def submit(i: int) -> None:
            if i < total and not stop.is_set():
                futures[i] = pool.submit(_deep_read_one, cfg, candidates[i], system,
                                         limiter, stop, cache,
                                         keys.get(candidates[i]["id"], ""), section,
                                         threshold, candidates[i]["id"] + suffix,
                                         daily.get(candidates[i]["id"]), extra_interests)

        for i in range(workers):
            submit(i)
        for idx, paper in enumerate(candidates, 1):
            future = futures.pop(idx - 1, None)
            if stop.is_set() or future is None:
                if future is not None:
                    future.cancel()
                continue
            submit(idx - 1 + workers)
            log(f"  深读 {idx}/{total} · {paper['id']} …")
            try:
                status, result = future.result()
            except BudgetExceeded as e:
                log(f"    ! {e}；停止剩余深读（保留摘要分）")
                count_fail("budget", total - idx + 1)
                give_up(candidates[idx - 1:])
                continue
            except Exception as e:  # noqa: BLE001
                log(f"    ! 深读失败：{e}")
                count_fail("llm")
                _mark_deep_failed(paper)
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    log("  ! LLM 连续失败 3 次，停止剩余深读（保留摘要分）")
                    give_up(candidates[idx:])
                continue
            if status == "budget":
                log(f"  ! 运行时间预算不足，跳过剩余 {total - idx + 1} 篇深读（保留摘要分）")
                count_fail("budget", total - idx + 1)
                give_up(candidates[idx - 1:])
                continue
            if status == "no_fulltext":
                why = "；".join(result or []) or "原因未知"
                log(f"    ! 取不到全文（{why}），保留摘要分，下次运行重试")
                paper["deep_fail_reason"] = why
                count_fail("no_fulltext")
                _mark_deep_failed(paper)
                consecutive_failures = 0
                continue
            raw, source, figures = result  # 只剩 ok / cached（skipped 只在 stop 之后出现，上面已跳过）
            deep = drop_red_flags(raw, cfg.get("ignore_flags") or [], section)  # 缓存里存原始结果
            paper["figures"] = figures
            if status == "cached":
                log(f"    · 命中精读缓存（{deep['score']} 分），不重复调用模型")
                stats["deep_cached"] = stats.get("deep_cached", 0) + 1
            elif status == "reused":
                fit = (deep["rubric"].get("fit") or {}).get("score")
                log("    · 日报已精读：沿用分项，只判断专题归属"
                    + (f"、重评契合度（{fit:g}）" if fit is not None else "")
                    + f" → {deep['score']} 分" + ("" if deep.get("in_focus") else "（不属于本专题，封顶）"))
                stats["deep_reused"] = stats.get("deep_reused", 0) + 1
            if status != "cached" and use_cache:
                cache[paper["id"] + suffix] = {"key": keys[paper["id"]], "date": today,
                                      "deep": raw, "source": source,
                                      "figures": cacheable_figures(figures)}
                cache_dirty = True
            if deep.get("votes") and status != "cached":
                votes = " / ".join(f"{v:g}" for v in deep["votes"])
                log(f"    · 阈值附近，共打分 {len(deep['votes'])} 次：{votes} → 取中位数 {deep['score']:g}")
                stats["deep_revoted"] = stats.get("deep_revoted", 0) + 1
            if deep.get("red_flags"):
                stats.setdefault("red_flags", []).append({
                    "id": paper["id"], "title": paper.get("title") or "", "section": section,
                    "flags": list(deep["red_flags"]), "score": deep["score"],
                    "uncapped_score": deep.get("uncapped_score")})
            if status == "ok" and source == "pdf" and paper.get("source") != "venue":  # 会议论文本来就读 PDF
                log("    · HTML 缺失，已用 PDF 抽取回退")
            consecutive_failures = 0
            jump = deep["score"] - float(paper.get("score") or 0)
            if jump >= 2:
                # 全文分以深读为准，不截断；但大幅上调值得留意（可能是标题党被纠正，也可能是正文里的提示注入）
                log(f"    ! 深读分比摘要分高 {jump:.1f}（{paper.get('score')} → {deep['score']}），请留意")
            paper["deep"] = deep
            paper["score"] = deep["score"]
            paper["score_source"] = "deep"
            if deep["verdict"]:
                paper["pick_why"] = deep["verdict"]
            if deep["topic"]:
                paper["pick_topic"] = deep["topic"]
            ok += 1
    if use_cache and save_cache and cache_dirty:
        cache_doc["papers"] = prune_deep_cache(cache, today, 14)
        save_doc(cache_name, cache_doc)
    return ok
