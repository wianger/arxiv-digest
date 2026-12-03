"""一次日报运行共享的数据结构"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import core
from .core import StageTimer


@dataclass
class RunContext:
    """整次运行共享的状态。"""
    cfg: dict
    args: argparse.Namespace
    settings: dict
    delivery: dict
    now: datetime
    local_today: str
    seen: dict
    meta: dict
    start: datetime
    lookback_hours: int
    recheck_run: bool
    stats: dict = field(default_factory=dict)
    timer: StageTimer | None = None
    venue_state: dict | None = None  # 会议论文队列（state/venues.json），正式运行结束时保存

    def out_dir(self) -> Path:
        path = core.ROOT / (self.settings.get("output_dir") or "output")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def min_pick(self) -> float:
        return float(self.args.min_score if self.args.min_score is not None
                     else self.settings.get("min_pick_score", 7.0))


@dataclass
class Thresholds:
    min_pick: float
    ai_conf: dict
    ai_enabled: bool
    ai_min_pick: float


@dataclass
class Selection:
    picks: list[dict]
    infra_picks: list[dict]
    ai_picks: list[dict]
    low_sections: list[str]
    venue_picks: list[dict] = field(default_factory=list)

    @property
    def primary(self) -> dict | None:
        return self.picks[0] if self.picks else None

    @property
    def rest(self) -> list[dict]:
        return self.picks[1:]

    @property
    def low_score(self) -> bool:
        return bool(self.low_sections)


@dataclass
class Rendered:
    subject: str
    md: str
    tg_messages: list
    email_html: str
    inline_images: list[dict] = field(default_factory=list)
    tg_paper_meta: list = field(default_factory=list)
