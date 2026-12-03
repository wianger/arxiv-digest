"""命令行入口与每日主流程"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core
from .config_check import validate_config
from .core import load_config, load_dotenv, log
from .delivery import CHANNELS, print_chat_ids
from .pipeline import compute_lookback_hours, run_daily  # noqa: F401  (compute_lookback_hours 供外部引用)


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="arXiv 每日精选")
    parser.add_argument("--config", default=str(core.ROOT / "config.toml"), help="配置文件路径")
    parser.add_argument("--dry-run", action="store_true", help="只抓取和打分，不推送、不写状态")
    parser.add_argument("--force", action="store_true", help="忽略已读记录")
    parser.add_argument("--get-chat-id", action="store_true",
                        help="从 bot 的最近消息里查出 chat_id（首次配置 Telegram 用）")
    parser.add_argument("--only-if-missed", action="store_true",
                        help="补跑模式：只在本日定时任务尚未成功时运行")
    parser.add_argument("--weekly", action="store_true",
                        help="生成并发送本周周报（配合 --dry-run 可只预览）")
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
    errors, warnings = validate_config(cfg, set(CHANNELS))
    for warning in warnings:
        log(f"[配置] ⚠️ {warning}")
    if errors:
        log(f"[配置] {args.config} 有 {len(errors)} 处错误，请修正后再运行：")
        for error in errors:
            log(f"  ✗ {error}")
        return 2
    return run_daily(cfg, args)
