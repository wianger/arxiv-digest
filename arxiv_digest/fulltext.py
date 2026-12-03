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
from .prompts import _deep_prompt, wrap_paper_data
from .rubric import parse_rubric, uncapped_score, weighted_score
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
    return any(importlib.util.find_spec(name) for name in ("pypdfium2", "pypdf"))


_PDFIUM_LOCK = threading.Lock()  # PDFium 不是线程安全的，精读是多线程跑的


def _pdfium_text(raw: bytes, max_chars: int) -> str:
    import pypdfium2

    parts: list[str] = []
    total = 0
    with _PDFIUM_LOCK:
        doc = pypdfium2.PdfDocument(raw)
        try:
            for page in doc:
                textpage = page.get_textpage()
                chunk = textpage.get_text_range()
                textpage.close()
                page.close()
                parts.append(chunk)
                total += len(chunk)
                if total >= max_chars:
                    break
        finally:
            doc.close()
    return "\n".join(parts)


def _pypdf_text(raw: bytes, max_chars: int) -> str:
    import io

    from pypdf import PdfReader

    parts: list[str] = []
    total = 0
    for page in PdfReader(io.BytesIO(raw)).pages:
        try:
            chunk = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            continue
        parts.append(chunk)
        total += len(chunk)
        if total >= max_chars:
            break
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
    """统一换行、合并行尾断词（PDFium 用 U+FFFE 标记，pypdf 保留「-」加换行）、展开连字。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _join_line_breaks(text).replace("\ufffe", "")
    for lig, plain in _LIGATURES.items():
        text = text.replace(lig, plain)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def fetch_pdf_text(paper_id: str, max_chars: int = 60000,
                   reasons: list[str] | None = None, url: str = "") -> str | None:
    """下载 PDF 抽正文：优先 pypdfium2，没装或解析失败时用 pypdf（都是可选依赖）。
    url 为空时下载 arXiv 的 PDF；会议论文传入论文集里的 PDF 地址。
    失败原因追加到 reasons（如果传入）。"""
    note = reasons.append if reasons is not None else (lambda _msg: None)
    if not pdf_parser_available():
        note("PDF：未安装 PDF 解析库")
        return None
    try:
        raw = http_get(url or f"https://arxiv.org/pdf/{paper_id}", timeout=120, retries=2,
                       ua="arxiv-daily-digest/1.0")
    except Exception as e:  # noqa: BLE001
        note(f"PDF：下载失败（{_short_error(e)}）")
        return None
    text, error = "", ""
    for extract in (_pdfium_text, _pypdf_text):
        try:
            text = clean_pdf_text(extract(raw, max_chars))
        except ImportError:
            continue
        except Exception as e:  # noqa: BLE001
            error = _short_error(e)
            continue
        if len(text) >= MIN_FULLTEXT_CHARS:
            break
    if not text:
        note(f"PDF：解析失败（{error or '没有文字'}）")
        return None
    text = re.split(r"\n\s*(?:References|REFERENCES)\s*\n", text, maxsplit=1)[0]
    if len(text) < MIN_FULLTEXT_CHARS:
        note(f"PDF：正文太短（{len(text)} 字符，可能是扫描件）")
        return None
    return text


def extract_figures(raw_html: str, base_url: str = "https://arxiv.org/html/",
                    host: str = "https://arxiv.org") -> list[dict]:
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
        svg_markup = ""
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
        if not src:
            # 部分论文的图是内联 <svg>（LaTeX 直接生成的矢量图），没有独立图片 URL
            svg_match = re.search(r"<svg[^>]*>.*?</svg>", block, re.S)
            if svg_match:
                svg_markup = svg_match.group(0)
                tag = re.search(r"<svg[^>]*>", svg_markup).group(0)
                width = _num_attr(tag, "width")
                height = _num_attr(tag, "height")
                viewbox = re.search(r'viewBox="([^"]+)"', tag)
                if viewbox and (not width or not height):
                    parts = re.split(r"[ ,]+", viewbox.group(1).strip())
                    if len(parts) == 4:
                        width = width or int(float(parts[2]))
                        height = height or int(float(parts[3]))
                alt_match = re.search(r'alt="([^"]*)"', tag)
                alt = clean(html_lib.unescape(alt_match.group(1))) if alt_match else ""
                figures.append({"url": "", "caption": caption, "width": width,
                                "height": height, "alt": alt, "kind": "inline_svg",
                                "svg_markup": svg_markup})
                continue
        if not src:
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
            url = host + src
        else:
            url = base_url + src
        kind = "svg" if url.lower().split("?")[0].endswith(".svg") else "raster"
        figures.append({"url": url, "caption": caption, "width": width,
                        "height": height, "alt": alt, "kind": kind})
    return figures


def _num_attr(tag: str, name: str) -> int:
    match = re.search(rf'{name}="([0-9.]+)"', tag)
    return int(float(match.group(1))) if match else 0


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
                min_width: int = 400, min_height: int = 100) -> tuple[bytes, str] | None:
    """下载配图并校验格式/真实尺寸（避免把图标、小图塞进邮件）。"""
    try:
        raw = http_get(url, timeout=60, retries=2, ua="arxiv-daily-digest/1.0")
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


def choose_figure(paper: dict) -> dict | None:
    """从深读时抓到的候选图里挑一张最像"系统架构/概览图"的。"""
    candidates = choose_figures(paper, 1)
    return candidates[0] if candidates else None


def choose_figures(paper: dict, limit: int = 3) -> list[dict]:
    """按打分返回前几张候选图（下载失败时可依次尝试下一张）。"""
    candidates = [f for f in (paper.get("figures") or []) if figure_score(f) > 0]
    candidates.sort(key=figure_score, reverse=True)
    return candidates[:limit]


MIN_FULLTEXT_CHARS = 4000
FULLTEXT_SOURCE_LABELS = {"html": "arXiv HTML", "ar5iv": "ar5iv", "pdf": "PDF"}
DEEP_FAIL_LABELS = {"no_fulltext": "取不到全文", "llm": "模型调用失败", "budget": "时间预算不足"}
AR5IV_HOST = "https://ar5iv.labs.arxiv.org"


def _short_error(e: Exception) -> str:
    code = getattr(e, "code", None)
    if isinstance(code, int):
        return f"HTTP {code}"
    return type(e).__name__


def _html_fulltext(raw: bytes, host: str) -> tuple[str, list[dict]]:
    html = raw.decode("utf-8", errors="ignore")
    figures = extract_figures(html, host=host)
    text = html_to_text(html)
    text = re.split(r"\n#+\s*(?:References|Bibliography|Acknowledg)", text, maxsplit=1,
                    flags=re.I)[0]
    return text, figures


def fetch_fulltext(paper_id: str, timeout: int = 60,
                   reasons: list[str] | None = None) -> tuple[str, str, list[dict]] | None:
    """依次尝试：arXiv 官方 HTML → ar5iv（arXiv Labs 的 HTML 转换，官方 HTML 缺失的
    新旧论文常能取到）→ 解析 PDF。返回 (正文, 来源, 配图)，来源为 html / ar5iv / pdf。
    都失败时返回 None，各来源的失败原因追加到 reasons（如果传入）。"""
    note = reasons.append if reasons is not None else (lambda _msg: None)
    sources = [("html", f"https://arxiv.org/html/{paper_id}", "https://arxiv.org"),
               ("html", f"https://arxiv.org/html/{paper_id}v1", "https://arxiv.org"),
               ("ar5iv", f"{AR5IV_HOST}/html/{paper_id}", AR5IV_HOST)]
    for source, url, host in sources:
        try:
            raw = http_get(url, timeout=timeout, retries=2, ua="arxiv-daily-digest/1.0")
        except Exception as e:  # noqa: BLE001
            if not url.endswith("v1"):  # v1 只是同一来源的补充地址，原因不重复记
                note(f"{'arXiv HTML' if source == 'html' else 'ar5iv'}：{_short_error(e)}")
            continue
        text, figures = _html_fulltext(raw, host)
        if len(text) >= MIN_FULLTEXT_CHARS:
            return text, source, figures
        if not url.endswith("v1"):
            note(f"{'arXiv HTML' if source == 'html' else 'ar5iv'}：正文太短（{len(text)} 字符）")
    pdf_text = fetch_pdf_text(paper_id, reasons=reasons)
    return (pdf_text, "pdf", []) if pdf_text else None


_ABSTRACT_LINE = re.compile(r"^(?:#+\s*)?(?:\d+\.?\s*)?abstract[.:：]?\s*$", re.I | re.M)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_FRONT_MATTER_LINE = re.compile(
    r"^(?:affiliation:|corresponding author|equal contribution|\*?\s*equal contribution|"
    r"work done (?:at|while)|project page|code:|thanks:).*$", re.I | re.M)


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


def deep_excerpt(text: str, title: str, deep_cfg: dict) -> str:
    """送进模型的全文节选：（可选）隐去作者 → 头尾截取。精读和回归集共用。"""
    if deep_cfg.get("blind_authors", True):
        text = blind_front_matter(text, title)
    return smart_excerpt(text, int(deep_cfg.get("max_chars", 16000)))


def smart_excerpt(text: str, max_chars: int = 16000) -> str:
    """长文截取：前 72% 覆盖 intro/method，尾部 28% 覆盖结论/局限。"""
    if len(text) <= max_chars:
        return text
    head = int(max_chars * 0.72)
    tail = max_chars - head - 40
    return text[:head] + "\n\n[…中间省略…]\n\n" + text[-tail:]


def parse_deep(content: str, section: str = "infra") -> dict:
    """解析精读输出。总分 = 分项按权重加权（命中红旗项封顶），见 rubric.py；
    模型没给出完整分项时退回它给的整体分（score / overall），并标记 rubric 为空。"""
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))

    def num(value) -> float | None:
        try:
            return max(0.0, min(10.0, float(value)))
        except (TypeError, ValueError):
            return None

    model_score = num(obj.get("overall"))
    if model_score is None:
        model_score = num(obj.get("score"))
    parsed = parse_rubric(obj, section)
    if parsed:
        rubric, red_flags = parsed
        score = weighted_score(rubric, red_flags, section)
    elif model_score is not None:
        rubric, red_flags, score = {}, [], model_score
    else:
        raise ValueError("缺少分项分（rubric）")

    def as_list(value, limit: int = 4) -> list[str]:
        if isinstance(value, str):
            value = [value]
        return [clean(str(v)) for v in (value or []) if str(v).strip()][:limit]

    return {
        "score": round(score, 2),
        "uncapped_score": uncapped_score(rubric, section) if red_flags else None,
        "model_score": round(model_score, 2) if model_score is not None else None,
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


def _deep_read_one(cfg: dict, paper: dict, system: str, deep_cfg: dict,
                   limiter: RateLimiter, stop: threading.Event,
                   cache: dict | None = None, cache_key: str = "",
                   section: str = "infra", threshold: float | None = None) -> tuple[str, object]:
    """单篇深读（在线程池里跑）：命中缓存直接返回 → 否则取全文 → LLM 深读。
    返回 (状态, 结果)：ok / cached → (deep, 来源, 配图)；no_fulltext → 失败原因列表。
    异常原样抛给主线程处理。cache 在这里只读，写入由主线程统一做。"""
    if stop.is_set():
        return "skipped", None
    hit = (cache or {}).get(paper["id"])
    if hit and hit.get("key") == cache_key and hit.get("deep"):
        return "cached", (hit["deep"], hit.get("source") or "html", hit.get("figures") or [])
    if budget_left() < float(deep_cfg.get("min_budget_seconds", 90)):
        return "budget", None
    limiter.wait()  # 对 arXiv 友好：全文请求之间保持最小间隔
    reasons: list[str] = []
    if paper.get("source") == "venue" and not paper.get("arxiv_id"):  # 会议论文：直接读论文集里的 PDF
        text = fetch_pdf_text(paper["id"], reasons=reasons, url=paper["pdf"])
        fulltext = (text, "pdf", []) if text else None
    else:
        fulltext = fetch_fulltext(paper.get("arxiv_id") or paper["id"], timeout=int(deep_cfg.get("timeout_seconds", 60)),
                                  reasons=reasons)
    if not fulltext:
        return "no_fulltext", reasons
    text, source, figures = fulltext
    user_msg = wrap_paper_data(
        f"标题：{paper['title']}\n"
        f"分类：{', '.join(paper['categories'][:6])}\n"
        f"摘要：{paper['abstract'][:1200]}\n\n"
        f"全文节选：\n{deep_excerpt(text, paper['title'], deep_cfg)}"
    ) + "\n\n请按系统提示输出 JSON。"
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user_msg}]
    options = deep_llm_options(cfg)
    deep = llm_json(cfg, messages, lambda content: parse_deep(content, section), **options)
    deep = _revote_if_boundary(cfg, deep_cfg, deep, messages, section, threshold, options)
    return "ok", (deep, source, figures)


def _revote_if_boundary(cfg: dict, deep_cfg: dict, deep: dict, messages: list[dict],
                        section: str, threshold: float | None, options: dict) -> dict:
    """阈值附近多次打分：精读分离阈值不超过 revote_band 时，再用较高温度打 revote_runs-1 次，
    取总分为中位数的那一次（保留它的评语，分项和文字保持一致）。

    温度 0 时同一输入的输出几乎固定，重复打分没有信息量，所以额外的几次用 revote_temperature。"""
    runs = int(deep_cfg.get("revote_runs", 3))
    band = float(deep_cfg.get("revote_band", 0.3))
    if threshold is None or runs < 2 or abs(float(deep["score"]) - threshold) > band:
        return deep
    votes = [deep]
    temperature = float(deep_cfg.get("revote_temperature", 0.7))
    for _ in range(runs - 1):
        try:
            votes.append(llm_json(cfg, messages, lambda content: parse_deep(content, section),
                                  temperature=temperature, **options))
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


# ── 精读缓存 ─────────────────────────────────────────────────────────────
# 同一篇论文在同样的提示词 / 模型 / 思考模式 / 节选长度下只精读一次：重跑（推送失败后补跑、
# --force、超时重跑）时直接复用，省钱也让结果一致。缓存的都是读完全文后得到的结果。

def deep_cache_key(cfg: dict, paper: dict, system: str) -> str:
    deep_cfg = cfg.get("deep_read") or {}
    opts = deep_llm_options(cfg)
    parts = [system, str((cfg.get("llm") or {}).get("model") or ""), opts["thinking"],
             str(opts.get("reasoning_effort") or ""), str(deep_cfg.get("max_chars", 16000)),
             f"blind={bool(deep_cfg.get('blind_authors', True))}",
             str(paper.get("updated") or ""), paper.get("title") or "",
             (paper.get("abstract") or "")[:1200]]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


def _cacheable_figures(figures: list[dict], limit: int = 6) -> list[dict]:
    """缓存里只留挑图要用的字段，内联 SVG 的整段标记不存（太大）。"""
    keep = ("url", "caption", "width", "height", "alt", "kind")
    return [{k: f.get(k) for k in keep} for f in (figures or []) if f.get("url")][:limit]


def prune_deep_cache(papers: dict, today: str, days: int) -> dict:
    if days <= 0:
        return {}
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    return {pid: v for pid, v in papers.items() if str(v.get("date") or "") >= cutoff}


DEEP_MAX_TOKENS = 1400           # 非思考模式：精读 JSON 本身的输出上限（含分项依据）
DEEP_THINKING_MAX_TOKENS = 8192  # 思考模式：max_tokens 也要容纳思维链，否则 JSON 会被截断


def deep_llm_options(cfg: dict, thinking: str | None = None) -> dict:
    """精读（含回归集）调用 LLM 的参数：[deep_read] thinking 未设置时沿用 [llm] thinking。
    thinking 参数可强制指定（对比脚本用）。"""
    deep_cfg = cfg.get("deep_read") or {}
    llm = cfg.get("llm") or {}
    mode = str(thinking or deep_cfg.get("thinking") or llm.get("thinking") or "disabled")
    if mode == "enabled":
        return {"thinking": mode,
                "reasoning_effort": deep_cfg.get("reasoning_effort") or llm.get("reasoning_effort"),
                "max_tokens": int(deep_cfg.get("thinking_max_tokens", DEEP_THINKING_MAX_TOKENS))}
    return {"thinking": mode, "reasoning_effort": None, "max_tokens": DEEP_MAX_TOKENS}


def deep_read_candidates(cfg: dict, candidates: list[dict],
                         section: str = "infra", today: str = "",
                         save_cache: bool = True, stats: dict | None = None,
                         threshold: float | None = None) -> int:
    """对摘要分最高的前 N 篇读 arXiv 全文，二次评分并补全内容。返回成功篇数（含缓存命中）。

    deep_read.concurrency 路并行（默认 4）：全文请求经共享限速器保持间隔，
    LLM 调用并行。结果按候选顺序处理，日志与熔断判断与串行时一致。
    today 非空且 deep_read.cache 开启时使用精读缓存；save_cache=False（dry-run）只读不写。
    stats 传入时累计 deep_sources（全文来源计数）、deep_cached、deep_fail_reasons、red_flags。
    threshold 是该分区的入选阈值，用于边界复评（见 _revote_if_boundary）。
    """
    deep_cfg = cfg.get("deep_read") or {}
    if not candidates:
        return 0
    system = _deep_prompt(cfg, section)
    use_cache = bool(today) and bool(deep_cfg.get("cache", True))
    cache_doc = load_doc(cfg, "deep_cache") if use_cache else {"papers": {}}
    cache: dict = dict(cache_doc.get("papers") or {})
    keys = {p["id"]: deep_cache_key(cfg, p, system) for p in candidates} if use_cache else {}
    cache_dirty = False
    stats = stats if stats is not None else {}
    sources = stats.setdefault("deep_sources", {})
    fail_reasons = stats.setdefault("deep_fail_reasons", {})

    def count_fail(kind: str, n: int = 1) -> None:
        fail_reasons[kind] = fail_reasons.get(kind, 0) + n
    workers = max(1, int(deep_cfg.get("concurrency", 4)))
    limiter = RateLimiter(float(deep_cfg.get("fetch_interval_seconds", 1.2)))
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
                                         deep_cfg, limiter, stop, cache,
                                         keys.get(candidates[i]["id"], ""), section,
                                         threshold)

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
            if status not in ("ok", "cached"):
                _mark_deep_failed(paper)
                continue
            deep, source, figures = result
            paper["figures"] = figures
            sources[source] = sources.get(source, 0) + 1
            if status == "cached":
                log(f"    · 命中精读缓存（{deep['score']} 分），不重复调用模型")
                stats["deep_cached"] = stats.get("deep_cached", 0) + 1
            elif use_cache:
                cache[paper["id"]] = {"key": keys[paper["id"]], "date": today,
                                      "deep": deep, "source": source,
                                      "figures": _cacheable_figures(figures)}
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
            if status == "cached":
                pass
            elif source == "ar5iv":
                log("    · arXiv 官方 HTML 缺失，已用 ar5iv 全文")
            elif source == "pdf" and paper.get("source") != "venue":  # 会议论文本来就读 PDF
                log("    · HTML 缺失，已用 PDF 抽取回退")
            consecutive_failures = 0
            jump = deep["score"] - float(paper.get("score") or 0)
            if jump >= float(deep_cfg.get("jump_warn", 2.0)):
                # 全文分以深读为准，不截断；但大幅上调值得留意（可能是标题党被纠正，也可能是正文里的提示注入）
                log(f"    ! 深读分比摘要分高 {jump:.1f}（{paper.get('score')} → {deep['score']}），请留意")
                paper["deep_jump"] = round(jump, 2)
            paper["deep"] = deep
            paper["score"] = deep["score"]
            paper["score_source"] = "deep"
            if deep["verdict"]:
                paper["pick_why"] = deep["verdict"]
            if deep["topic"]:
                paper["pick_topic"] = deep["topic"]
            ok += 1
    if use_cache and save_cache and cache_dirty:
        cache_doc["papers"] = prune_deep_cache(cache, today,
                                               int(deep_cfg.get("cache_days", 14)))
        save_doc(cfg, "deep_cache", cache_doc)
    return ok
