"""状态文件读写：原子写入、损坏检测、已读记录"""
from __future__ import annotations

import copy
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import core
from .core import log


def _state_dir(cfg: dict) -> Path:
    state_file = (cfg.get("settings") or {}).get("state_file") or "state/seen.json"
    return core.ROOT / Path(state_file).parent


class StateCorruptError(RuntimeError):
    """关键状态文件损坏：宁可让本次运行失败（触发告警），也不能当成空状态继续。"""


def _read_json_file(path: Path, critical: bool) -> object | None:
    """读取 JSON；文件不存在返回 None。损坏时备份为 *.corrupt-<时间戳>，
    critical=True 抛 StateCorruptError，否则告警后返回 None。"""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
        backup = path.with_name(f"{path.name}.corrupt-{stamp}")
        try:
            backup.write_bytes(path.read_bytes())
        except OSError:
            pass
        msg = f"状态文件 {path.name} 损坏（{e}），已备份到 {backup.name}"
        if critical:
            raise StateCorruptError(msg) from e
        log(f"  ! {msg}，按空状态处理")
        return None
    except OSError as e:
        if critical:
            raise StateCorruptError(f"无法读取状态文件 {path.name}（{e}）") from e
        log(f"  ! 无法读取 {path.name}（{e}），按空状态处理")
        return None


def _atomic_write_text(path: Path, text: str) -> None:
    """先写同目录临时文件再 os.replace：被中途杀掉（超时/取消）也不会留下半个文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


# ── 状态文件 ─────────────────────────────────────────────────────────────

# 关键文件（已读、已推送）损坏时停止运行，而不是当成空状态继续（那样会重复推送）
CRITICAL = {"seen", "pushed"}
STATE_DOCS: dict[str, dict] = {
    "seen": {"papers": {}, "meta": {}},
    "pushed": {"papers": {}},
    "digests": {"days": {}},
    "held": {"papers": {}},
    "deep_cache": {"papers": {}},
    "red_flags": {"items": []},
    "venues": {"listings": {}, "pending": {}, "done": {}},
}


def state_path(cfg: dict, name: str) -> Path:
    if name == "seen":  # 已读记录的位置可在 settings.state_file 里改
        return core.ROOT / ((cfg.get("settings") or {}).get("state_file") or "state/seen.json")
    return _state_dir(cfg) / f"{name}.json"


def load_doc(cfg: dict, name: str) -> dict:
    data = _read_json_file(state_path(cfg, name), name in CRITICAL)
    if data is not None and not isinstance(data, dict):
        msg = f"状态文件 {name}.json 不是 JSON 对象"
        if name in CRITICAL:
            raise StateCorruptError(msg)
        log(f"  ! {msg}，按空状态处理")
        data = None
    return {**copy.deepcopy(STATE_DOCS[name]), **(data or {})}


def save_doc(cfg: dict, name: str, data: dict) -> None:
    _atomic_write_text(state_path(cfg, name), json.dumps(data, ensure_ascii=False, indent=2))


def load_state(cfg: dict) -> tuple[dict, dict]:
    data = load_doc(cfg, "seen")
    return data.get("papers") or {}, data.get("meta") or {}


def save_state(cfg: dict, papers: dict, meta: dict) -> None:
    save_doc(cfg, "seen", {"papers": papers, "meta": meta})


def prune_seen(seen: dict, retention_days: int, today: str) -> dict:
    cutoff = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=retention_days)).strftime("%Y-%m-%d")
    return {pid: day for pid, day in seen.items() if day >= cutoff}


def already_ran_today(meta: dict, local_today: str) -> bool:
    """补跑判断：今天的定时任务是否已经成功跑完。"""
    return str(meta.get("last_run_local") or "") == local_today


def is_empty_day_recheck(meta: dict, local_today: str) -> bool:
    """今天发过「无新论文」的必读日报：后续时间点应重查 arXiv，而不是直接跳过。"""
    return (str(meta.get("last_run_local") or "") == local_today
            and bool(meta.get("empty_day")))
