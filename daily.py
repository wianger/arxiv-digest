#!/usr/bin/env python3
"""arXiv 每日精选 —— 抓取 → 去重 → LLM 打分 → 全文深读 → 选片 → 推送

用法：
    python daily.py --dry-run          # 只抓取 + 打分 + 打印，不推送、不写状态
    python daily.py                    # 正式运行：推送并记录已读
    python daily.py --force            # 忽略"已读"记录，重新评估今天的候选
    python daily.py --weekly           # 生成并发送周报
    python daily.py --focus            # 跑进行中的专题（config.toml 的 [[focus]]），单独发邮件
    python daily.py --help             # 全部参数

实现位于 arxiv_digest/ 包（也可以用 python -m arxiv_digest 运行）。
"""
from arxiv_digest.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
