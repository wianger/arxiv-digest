"""会议录用信号（arXiv comment 字段）"""
from __future__ import annotations

import re

VENUE_ALIASES = {
    "OSDI": ("osdi",), "SOSP": ("sosp",), "ASPLOS": ("asplos",),
    "MLSys": ("mlsys",), "NSDI": ("nsdi",), "EuroSys": ("eurosys",),
    "FAST": ("fast",),
    "ATC": ("usenix atc", "acm sigops atc", "sigops atc", "sigos atc", "atc"),
    "PLDI": ("pldi",), "CGO": ("cgo",),
    "ISCA": ("isca",), "MICRO": ("micro",), "HPCA": ("hpca",),
    "ICML": ("icml",), "NeurIPS": ("neurips", "nips"), "ICLR": ("iclr",),
    "ACL": ("acl",), "EMNLP": ("emnlp",), "CVPR": ("cvpr",),
    "ICCV": ("iccv",), "ECCV": ("eccv",),
}


_VENUE_CONTEXT = (r"(?:accepted|conditionally accepted|published|appear|appears|"
                  r"presented|to be presented|camera[- ]ready)")


def venue_signal(comment: str, cfg: dict) -> tuple[float, str]:
    """comment 里出现顶会名（如 accepted at OSDI 2026）时给一点加分。

    返回 (加分, 展示标签)，标签带年份，如 "ATC 2026"。
    只在「accepted/published/appear/presented + 会议名」或「会议名 + 年份」这类上下文中生效，
    避免把 "fast kernels"、"micro..." 之类的普通词误判为 FAST/MICRO。
    """
    conf = cfg.get("signals") or {}
    if not conf.get("venue_boost", True):
        return 0.0, ""
    text = str(comment or "")
    if not text:
        return 0.0, ""
    for venue, aliases in VENUE_ALIASES.items():
        for alias in aliases:
            matched = False
            if re.search(rf"{_VENUE_CONTEXT}\b[^.]{{0,30}}?\b{re.escape(alias)}\b",
                         text, re.I):
                matched = True
            elif re.search(rf"\b{re.escape(alias)}\b\s*['’]?\s*20\d{{2}}", text, re.I):
                matched = True
            if not matched:
                continue
            year = re.search(rf"\b{re.escape(alias)}\b[^.]{{0,24}}?(20\d{{2}})",
                             text, re.I)
            base = venue
            if venue == "ATC":
                # USENIX ATC 从 2026 年起转由 ACM SIGOPS 主办，按 comment 里的主办方区分
                low = text.lower()
                if "sigops" in low or "sigos" in low or "acm" in low:
                    base = "ACM SIGOPS ATC"
                elif "usenix" in low:
                    base = "USENIX ATC"
            label = f"{base} {year.group(1)}" if year else base
            return 0.3, label
    return 0.0, ""


def signal_boost(cfg: dict, paper: dict) -> tuple[float, list[str]]:
    conf = cfg.get("signals") or {}
    max_total = float(conf.get("max_total_boost", 0.6))
    notes: list[str] = []
    boost = 0.0
    vb, venue = venue_signal(str(paper.get("comment") or ""), cfg)
    if vb:
        boost += vb
        paper["venue"] = venue
        notes.append(f"顶会 {venue}")
    return round(min(boost, max_total), 2), notes
