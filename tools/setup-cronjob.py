#!/usr/bin/env python3
"""用 cron-job.org 的 REST API 创建外部定时器：每天 08:30（北京时间）触发 GitHub Actions 日报。

为什么需要外部定时器：GitHub Actions 自带的 schedule 在免费/私有仓库可能延迟数小时，
cron-job.org（完全免费）到点直接调 GitHub workflow_dispatch，daily.yml 内部有 --only-if-missed
防重复：当天已成功跑过会自动跳过，不会重复推送。

准备工作（两件事）：
  1. GitHub 创建 fine-grained PAT：仅本仓库、权限 Actions: Read and write
     https://github.com/settings/personal-access-tokens/new
  2. cron-job.org 注册（免费）→ Settings → API Key
     https://console.cron-job.org

用法：
  # 只预览要创建的 job 配置（不联网，不含真实 token 值）
  python tools/setup-cronjob.py --dry-run --token github_pat_xxx

  # 真正创建（需要环境变量）
  CRONJOB_API_KEY=xxx GITHUB_DISPATCH_TOKEN=github_pat_xxx python tools/setup-cronjob.py

  # 查看已有 job / 删除
  CRONJOB_API_KEY=xxx python tools/setup-cronjob.py --list
  CRONJOB_API_KEY=xxx python tools/setup-cronjob.py --delete <jobId>
"""
import argparse
import json
import os
import sys
import urllib.request

DISPATCH_URL = ("https://api.github.com/repos/wianger/arxiv-digest/actions/"
                "workflows/daily.yml/dispatches")
JOBS_API = "https://api.cron-job.org/jobs"


def build_job(token: str) -> dict:
    """构造 cron-job.org 的 DetailedJob 请求体（每天 08:30 Asia/Shanghai）。"""
    return {
        "job": {
            "url": DISPATCH_URL,
            "enabled": True,
            "title": "arXiv digest daily (GitHub Actions)",
            "saveResponses": True,
            "requestTimeout": 30,
            "requestMethod": 1,  # 1 = POST
            "schedule": {
                "timezone": "Asia/Shanghai",
                "expiresAt": 0,
                "hours": [8],
                "minutes": [30],
                "mdays": [-1],
                "months": [-1],
                "wdays": [-1],
            },
            "extendedData": {
                "headers": {
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "Content-Type": "application/json",
                },
                "body": json.dumps({"ref": "main"}),
            },
            "notification": {
                "onFailure": True,
                "onFailureCount": 1,
                "onSuccess": True,
            },
        }
    }


def _request(method: str, path: str, api_key: str, payload: dict | None = None,
             timeout: int = 30) -> dict:
    url = JOBS_API.rstrip("/") + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "ignore")
    return json.loads(body) if body.strip() else {}


def main() -> int:
    parser = argparse.ArgumentParser(description="创建 cron-job.org 外部定时器")
    parser.add_argument("--dry-run", action="store_true", help="只打印配置，不联网")
    parser.add_argument("--token", default=os.environ.get("GITHUB_DISPATCH_TOKEN", ""),
                        help="GitHub fine-grained PAT（也可用环境变量 GITHUB_DISPATCH_TOKEN）")
    parser.add_argument("--list", action="store_true", help="列出已有 cron job")
    parser.add_argument("--delete", metavar="JOB_ID", help="删除指定 job")
    args = parser.parse_args()

    if args.list or args.delete:
        api_key = os.environ.get("CRONJOB_API_KEY", "")
        if not api_key:
            sys.exit("缺少环境变量 CRONJOB_API_KEY（cron-job.org Console → Settings）")
        if args.delete:
            _request("DELETE", f"/{args.delete}", api_key)
            print(f"已删除 job {args.delete}")
            return 0
        jobs = _request("GET", "", api_key).get("jobs") or []
        for job in jobs:
            print(f'  #{job.get("jobId")}  {job.get("title")}  '
                  f'enabled={job.get("enabled")}  next={job.get("nextExecution")}')
        return 0

    token = args.token
    if not token:
        sys.exit("缺少 GitHub PAT：--token 或环境变量 GITHUB_DISPATCH_TOKEN")
    payload = build_job(token)
    if args.dry_run:
        safe = json.loads(json.dumps(payload))
        safe["job"]["extendedData"]["headers"]["Authorization"] = "Bearer github_pat_***"
        print(json.dumps(safe, ensure_ascii=False, indent=2))
        return 0

    api_key = os.environ.get("CRONJOB_API_KEY", "")
    if not api_key:
        sys.exit("缺少环境变量 CRONJOB_API_KEY（cron-job.org Console → Settings）")
    result = _request("PUT", "", api_key, payload)
    job_id = result.get("jobId")
    print(f"✓ 已创建 cron job：jobId = {job_id}（每天 08:30 Asia/Shanghai）")
    print(f"  Console 查看：https://console.cron-job.org/jobs/{job_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
