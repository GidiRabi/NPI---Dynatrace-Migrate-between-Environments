"""Preview / Execute orchestration. Appends to data/history.jsonl on every executed job."""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime
from typing import Any

from app import config
from app.services import dynatrace

log = logging.getLogger("npi.migration")

_HISTORY_LOCK = threading.Lock()


def _history_path():
    config.ensure_dirs()
    return config.DATA_DIR / "history.jsonl"


def preview(source: str, object_type: str, *, object_ids=None, name_filter=None, target: str | None = None) -> dict:
    if target and source.lower() == target.lower():
        raise ValueError("Source and target environments must differ.")
    log.info("Preview: type=%s source=%s filter=%s ids=%s",
             object_type, source, name_filter, len(object_ids) if object_ids else "all")
    items = dynatrace.pull(source, object_type, object_ids=object_ids, name_filter=name_filter)
    log.info("Preview result: %d item(s) found", len(items))
    return {
        "object_type": object_type,
        "source_env": source,
        "count": len(items),
        "items": [{"id": i["id"], "name": i["name"]} for i in items],
    }


def execute(source: str, target: str, object_type: str, *,
            object_ids=None, name_filter=None, initiated_by: str = "unknown") -> dict:
    if source.lower() == target.lower():
        raise ValueError("Source and target environments must differ.")

    job_id = str(uuid.uuid4())
    started_at = datetime.utcnow().isoformat() + "Z"
    log.info("Execute started: job=%s type=%s route=%s→%s by=%s ids=%s",
             job_id[:8], object_type, source, target, initiated_by,
             len(object_ids) if object_ids else "all")
    items = dynatrace.pull(source, object_type, object_ids=object_ids, name_filter=name_filter)
    log.info("Job %s: pulled %d item(s) from %s", job_id[:8], len(items), source)
    results: list[dict] = []
    migrated = 0
    failed = 0
    for it in items:
        r = dynatrace.push(target, object_type, it)
        results.append(r)
        if r.get("success"):
            migrated += 1
        else:
            failed += 1
            log.warning("Job %s: push failed for '%s' (%s): %s",
                        job_id[:8], it.get("name"), it.get("id"), r.get("error"))

    completed_at = datetime.utcnow().isoformat() + "Z"
    success = failed == 0
    log.info("Job %s completed: migrated=%d failed=%d success=%s", job_id[:8], migrated, failed, success)

    job = {
        "job_id": job_id,
        "initiated_by": initiated_by,
        "object_type": object_type,
        "source_env": source,
        "target_env": target,
        "started_at": started_at,
        "completed_at": completed_at,
        "success": success,
        "items_migrated": migrated,
        "items_failed": failed,
        "error_summary": "; ".join(f"{r['name']}: {r.get('error')}" for r in results if not r.get("success"))[:2000],
        "items": results,
    }
    _append_history(job)
    return job


def _append_history(job: dict) -> None:
    path = _history_path()
    line = json.dumps({
        # keep the on-disk record small; drop the per-item payload
        k: v for k, v in job.items() if k != "items"
    })
    with _HISTORY_LOCK:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def history(page: int = 1, page_size: int = 25) -> dict:
    path = _history_path()
    if not path.exists():
        return {"total": 0, "page": page, "page_size": page_size, "items": []}
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()
    parsed = []
    for ln in lines:
        try:
            parsed.append(json.loads(ln))
        except Exception:
            continue
    # newest first
    parsed.reverse()
    total = len(parsed)
    page = max(1, page)
    page_size = max(1, min(100, page_size))
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": parsed[start:end],
    }
