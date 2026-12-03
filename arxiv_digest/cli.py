"""命令行入口与每日主流程"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core
from .config_check import validate_config
from .core import load_config, load_dotenv, log
from .delivery import CHANNELS, print_chat_ids
from .interests import (
    MUST_READ_AUTO_FILE,
    _write_auto_items,
    generate_must_read_items,
    load_must_read_items,
)
from .pipeline import compute_lookback_hours, run_daily  # noqa: F401  (compute_lookback_hours 供外部引用)


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="arXiv 每日精选")
    parser.add_argument("--config", default=str(core.ROOT / "config.toml"), help="配置文件路径")
    parser.add_argument("--dry-run", action="store_true", help="只抓取和打分，不推送、不写状态")
    parser.add_argument("--force", action="store_true", help="忽略已读记录")
    parser.add_argument("--no-hf", action="store_true", help="不查 Hugging Face 点赞数和代码仓库")
    parser.add_argument("--no-deep-read", action="store_true",
                        help="跳过度摘要分前 N 篇的全文深读（省时间/费用）")
    parser.add_argument("--no-venues", action="store_true", help="不处理会议论文集")
    parser.add_argument("--min-score", type=float, default=None,
                        help="临时覆盖达标分数线（例如 --min-score 6.0 多看几篇）")
    parser.add_argument("--get-chat-id", action="store_true",
                        help="从 bot 的最近消息里查出 chat_id（首次配置 Telegram 用）")
    parser.add_argument("--refresh-must-read", action="store_true",
                        help="立即用 LLM 生成一批新的领域必读条目并写回 must_read_auto.toml")
    parser.add_argument("--only-if-missed", action="store_true",
                        help="补跑模式：只在本日定时任务尚未成功时运行")
    parser.add_argument("--weekly", action="store_true",
                        help="生成并发送本周周报（配合 --dry-run 可只预览）")
    parser.add_argument("--channels", default=None,
                        help="临时覆盖推送渠道（如 --channels telegram），本地测试用")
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
    if args.channels:
        override = [c.strip() for c in str(args.channels).split(",") if c.strip()]
        cfg.setdefault("delivery", {})["channels"] = override
        log(f"[渠道] 临时覆盖为：{override}")
    errors, warnings = validate_config(cfg, set(CHANNELS))
    for warning in warnings:
        log(f"[配置] ⚠️ {warning}")
    if errors:
        log(f"[配置] {args.config} 有 {len(errors)} 处错误，请修正后再运行：")
        for error in errors:
            log(f"  ✗ {error}")
        return 2
    if args.refresh_must_read:
        conf = cfg.get("must_read") or {}
        count = max(1, int(conf.get("refresh_batch", 6)))
        added = generate_must_read_items(cfg, load_must_read_items(cfg), count)
        if not added:
            log("没有拿到有效的新条目（检查 LLM key / 网络）")
            return 1
        _write_auto_items(cfg, added)
        for item in added:
            log(f"  + {item.get('title')}")
            log(f"    {item.get('url')}")
        log(f"已写入 {conf.get('auto_file') or MUST_READ_AUTO_FILE}，共 {len(added)} 条")
        return 0
    return run_daily(cfg, args)
