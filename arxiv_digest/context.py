"""一次运行（日报或一个专题）共享的数据结构"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime

from .core import StageTimer


@dataclass
class RunContext:
    """整次运行共享的状态。"""
    cfg: dict
    args: argparse.Namespace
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
    failed_topics: list[str] = field(default_factory=list)  # 这次没抓到的主题，下次从各自的起点接着抓
    venue_state: dict | None = None  # 会议论文队列（state/venues.json），正式运行结束时保存
    extra_interests: str = ""        # 专题：追加到兴趣画像后的说明（见 focus.py），日报为空

    @property
    def supplement_run(self) -> bool:
        """今天已经发过日报但没抓全，这次是来补的：有新入选的论文才再发一封。"""
        return self.recheck_run and bool(self.meta.get("incomplete"))


@dataclass
class Thresholds:
    min_pick: float
    ai_min_pick: float


@dataclass
class Selection:
    picks: list[dict]
    overflow: list[dict] = field(default_factory=list)  # 达标但没推上，进备选池（见 backlog.py）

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
