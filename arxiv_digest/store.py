"""状态文件读写：原子写入、损坏检测、已读记录"""
from __future__ import annotations

import copy
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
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


def _load_json(path: Path, default: dict, critical: bool = False) -> dict:
    data = _read_json_file(path, critical)
    return data if isinstance(data, dict) else dict(default)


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


def _save_json(path: Path, data: dict) -> None:
    _atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


# ── 状态文档注册表 ──────────────────────────────────────────────────────
# 所有 state/*.json 都在这里登记：文件名、默认内容、是否关键、当前格式版本、迁移函数。
# 读写一律经 load_doc / save_doc：
#   - 文件不存在 / 不是对象：返回默认内容
#   - 旧版本：依次执行迁移函数升级到当前版本
#   - 比代码更新的版本（例如回滚了代码）：报错停止，避免用旧格式覆盖新数据
#   - 缺少的顶层键用默认值补齐；保存时写入当前版本号
# 关键文件（seen / pushed）损坏时抛 StateCorruptError，让本次运行失败并告警，
# 而不是当成空状态继续（那样会重复推送）。


@dataclass(frozen=True)
class StateDoc:
    filename: str
    default: dict
    critical: bool = False
    version: int = 1
    # migrations[i] 把版本 i+1 的数据升级到 i+2
    migrations: tuple[Callable[[dict], dict], ...] = field(default_factory=tuple)


STATE_DOCS: dict[str, StateDoc] = {
    "seen": StateDoc("seen.json", {"papers": {}, "meta": {}}, critical=True),
    "pushed": StateDoc("pushed.json", {"papers": {}}, critical=True),
    "feedback": StateDoc("feedback.json", {"items": [], "last_summary_count": 0}),
    "tg_messages": StateDoc("tg_messages.json", {"messages": {}, "offset": 0}),
    "digests": StateDoc("digests.json", {"days": {}}),
    "score_history": StateDoc("score_history.json", {"days": {}}),
    "calibration": StateDoc("calibration.json", {}),
    "self_check": StateDoc("self_check.json", {"weeks": []}),
    "regression": StateDoc("regression.json", {"runs": []}),
    "s2_cache": StateDoc("s2_cache.json", {"papers": {}}),
    "profile_suggestions": StateDoc("profile_suggestions.json", {}),
    "pricing": StateDoc("pricing.json", {"table": None, "fetched_on": "", "holidays": {}}),
    "deep_cache": StateDoc("deep_cache.json", {"papers": {}}),
    "red_flags": StateDoc("red_flags.json", {"items": []}),
    "venues": StateDoc("venues.json", {"listings": {}, "pending": {}, "done": {}}),
}


def state_path(cfg: dict, name: str) -> Path:
    if name == "seen":  # 已读记录的位置可在 settings.state_file 里改
        return core.ROOT / ((cfg.get("settings") or {}).get("state_file") or "state/seen.json")
    return _state_dir(cfg) / STATE_DOCS[name].filename


def _upgrade(doc: StateDoc, data: dict, path: Path) -> dict:
    try:
        version = int(data.get("version") or 1)
    except (TypeError, ValueError):
        version = 1
    if version > doc.version:
        raise StateCorruptError(
            f"状态文件 {path.name} 是版本 {version}，当前代码只认识到版本 {doc.version}"
            f"（可能回滚了代码）；为避免覆盖新数据，本次运行停止")
    while version < doc.version:
        data = doc.migrations[version - 1](data)
        version += 1
        log(f"  · 状态文件 {path.name} 已升级到版本 {version}")
    for key, value in doc.default.items():
        if key not in data:
            data[key] = copy.deepcopy(value)
    data["version"] = doc.version
    return data


def load_doc(cfg: dict, name: str) -> dict:
    doc = STATE_DOCS[name]
    path = state_path(cfg, name)
    data = _read_json_file(path, doc.critical)
    if not isinstance(data, dict):
        if data is not None:
            msg = f"状态文件 {path.name} 不是 JSON 对象"
            if doc.critical:
                raise StateCorruptError(msg)
            log(f"  ! {msg}，按空状态处理")
        data = {}
    return _upgrade(doc, data, path)


def save_doc(cfg: dict, name: str, data: dict) -> None:
    doc = STATE_DOCS[name]
    out = dict(data)
    out["version"] = doc.version
    _save_json(state_path(cfg, name), out)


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
