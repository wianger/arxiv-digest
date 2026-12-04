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
    now: datetime
    local_today: str
    seen: dict
    meta: dict
    start: datetime
    lookback_hours: int
    recheck_run: bool
    stats: dict = field(default_factory=dict)
    timer: StageTimer | None = None
    incomplete: bool = False         # 有主题没抓到，或会议论文没处理完：当天后面的时间点补抓
    venue_state: dict | None = None  # 会议论文队列（state/venues.json），正式运行结束时保存

    @property
    def supplement_run(self) -> bool:
        """今天已经发过日报但没抓全，这次是来补的：有新入选的论文才再发一封。"""
        return self.recheck_run and bool(self.meta.get("incomplete"))

    def out_dir(self) -> Path:
        path = core.ROOT / ("output")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def min_pick(self) -> float:
        return float(self.settings.get("min_pick_score", 8.0))


@dataclass
class Thresholds:
    min_pick: float
    ai_min_pick: float


@dataclass
class Selection:
    picks: list[dict]
    overflow: list[dict] = field(default_factory=list)  # 达标但超出每日篇数，顺延到后面几天

    @property
    def primary(self) -> dict | None:
        return self.picks[0] if self.picks else None

    @property
    def rest(self) -> list[dict]:
        return self.picks[1:]


@dataclass
class Rendered:
    subject: str
    md: str
    email_html: str
    inline_images: list[dict] = field(default_factory=list)
