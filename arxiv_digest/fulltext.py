"""全文深读：arXiv HTML / PDF 抽取、配图挑选、深读候选"""
from __future__ import annotations

import html as html_lib
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

from .core import clean, http_get, log
from .llm import BudgetExceeded, budget_left, llm_json
from .prompts import _deep_prompt, wrap_paper_data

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


def fetch_pdf_text(paper_id: str, max_chars: int = 60000) -> str | None:
    """HTML 不可用时的回退：用 pypdf 抽 PDF 文本（可选依赖，纯 Python）。"""
    try:
        import io

        from pypdf import PdfReader
    except ImportError:
        return None
    try:
        raw = http_get(f"https://arxiv.org/pdf/{paper_id}", timeout=120, retries=2,
                       ua="arxiv-daily-digest/1.0")
    except Exception:  # noqa: BLE001
        return None
    try:
        reader = PdfReader(io.BytesIO(raw))
        parts: list[str] = []
        total = 0
        for page in reader.pages:
            try:
                chunk = page.extract_text() or ""
            except Exception:  # noqa: BLE001
                continue
            if chunk:
                parts.append(chunk)
                total += len(chunk)
                if total >= max_chars:
                    break
    except Exception:  # noqa: BLE001
        return None
    text = "\n".join(parts)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.split(r"\n\s*(?:References|REFERENCES)\s*\n", text, maxsplit=1)[0]
    if len(text) < 4000:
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
            url = "https://arxiv.org" + src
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


def fetch_fulltext(paper_id: str, timeout: int = 60) -> tuple[str, str, list[dict]] | None:
    """优先取 arXiv 官方 HTML 全文；HTML 不可用时用 pypdf 回退解析 PDF。"""
    for url in (f"https://arxiv.org/html/{paper_id}", f"https://arxiv.org/html/{paper_id}v1"):
        try:
            raw = http_get(url, timeout=timeout, retries=2, ua="arxiv-daily-digest/1.0")
        except Exception:  # noqa: BLE001
            continue
        html = raw.decode("utf-8", errors="ignore")
        figures = extract_figures(html)
        text = html_to_text(html)
        text = re.split(r"\n#+\s*(?:References|Bibliography|Acknowledg)", text, maxsplit=1,
                        flags=re.I)[0]
        if len(text) >= 4000:
            return text, "html", figures
    pdf_text = fetch_pdf_text(paper_id)
    return (pdf_text, "pdf", []) if pdf_text else None


def smart_excerpt(text: str, max_chars: int = 16000) -> str:
    """长文截取：前 72% 覆盖 intro/method，尾部 28% 覆盖结论/局限。"""
    if len(text) <= max_chars:
        return text
    head = int(max_chars * 0.72)
    tail = max_chars - head - 40
    return text[:head] + "\n\n[…中间省略…]\n\n" + text[-tail:]


def parse_deep(content: str) -> dict:
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型输出里找不到 JSON")
    obj = json.loads(match.group(0))
    try:
        score = max(0.0, min(10.0, float(obj.get("score", 0))))
    except (TypeError, ValueError):
        score = 0.0

    def as_list(value, limit: int = 4) -> list[str]:
        if isinstance(value, str):
            value = [value]
        return [clean(str(v)) for v in (value or []) if str(v).strip()][:limit]

    return {
        "score": round(score, 2),
        "summary": clean(str(obj.get("summary") or "")),
        "verdict": clean(str(obj.get("verdict") or "")),
        "highlights": as_list(obj.get("highlights")),
        "evidence": clean(str(obj.get("evidence") or "")),
        "limitations": clean(str(obj.get("limitations") or "")),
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


class RateLimiter:
    """多线程共享的最小间隔限速：保证相邻两次请求至少相隔 interval 秒。"""

    def __init__(self, interval: float) -> None:
        self.interval = max(0.0, float(interval))
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if self._next > now:
                time.sleep(self._next - now)
                now = time.monotonic()
            self._next = now + self.interval


def _deep_read_one(cfg: dict, paper: dict, system: str, deep_cfg: dict,
                   limiter: RateLimiter, stop: threading.Event) -> tuple[str, object]:
    """单篇深读（在线程池里跑）：取全文 → LLM 深读。异常原样抛给主线程处理。"""
    if stop.is_set():
        return "skipped", None
    if budget_left() < float(deep_cfg.get("min_budget_seconds", 90)):
        return "budget", None
    limiter.wait()  # 对 arXiv 友好：全文请求之间保持最小间隔
    fulltext = fetch_fulltext(paper["id"], timeout=int(deep_cfg.get("timeout_seconds", 60)))
    if not fulltext:
        return "no_fulltext", None
    text, source, figures = fulltext
    user_msg = wrap_paper_data(
        f"标题：{paper['title']}\n"
        f"分类：{', '.join(paper['categories'][:6])}\n"
        f"摘要：{paper['abstract'][:1200]}\n\n"
        f"全文节选：\n{smart_excerpt(text, int(deep_cfg.get('max_chars', 16000)))}"
    ) + "\n\n请按系统提示输出 JSON。"
    deep = llm_json(cfg, [{"role": "system", "content": system},
                          {"role": "user", "content": user_msg}], parse_deep,
                    **deep_llm_options(cfg))
    return "ok", (deep, source, figures)


DEEP_MAX_TOKENS = 900            # 非思考模式：精读 JSON 本身的输出上限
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
                         section: str = "infra") -> int:
    """对摘要分最高的前 N 篇读 arXiv 全文，二次评分并补全内容。返回成功篇数。

    deep_read.concurrency 路并行（默认 4）：全文请求经共享限速器保持间隔，
    LLM 调用并行。结果按候选顺序处理，日志与熔断判断与串行时一致。
    """
    deep_cfg = cfg.get("deep_read") or {}
    if not candidates:
        return 0
    system = _deep_prompt(cfg, section)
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
                                         deep_cfg, limiter, stop)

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
                give_up(candidates[idx - 1:])
                continue
            except Exception as e:  # noqa: BLE001
                log(f"    ! 深读失败：{e}")
                _mark_deep_failed(paper)
                consecutive_failures += 1
                if consecutive_failures >= 3:
                    log("  ! LLM 连续失败 3 次，停止剩余深读（保留摘要分）")
                    give_up(candidates[idx:])
                continue
            if status == "budget":
                log(f"  ! 运行时间预算不足，跳过剩余 {total - idx + 1} 篇深读（保留摘要分）")
                give_up(candidates[idx - 1:])
                continue
            if status == "no_fulltext":
                log("    ! 没有 HTML/PDF 全文，保留摘要分")
                _mark_deep_failed(paper)
                consecutive_failures = 0
                continue
            if status != "ok":
                _mark_deep_failed(paper)
                continue
            deep, source, figures = result
            paper["figures"] = figures
            if source == "pdf":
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
    return ok
