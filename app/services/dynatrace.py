"""Dynatrace API client. Ports the 10 migration types from the old .NET service to requests/Python.

Each pull strips source-only identifiers so the payload can be POSTed to the target environment.
"""
from __future__ import annotations

import logging
from typing import Any
from urllib.parse import quote

import requests

from app import config

log = logging.getLogger("npi.dynatrace")

OBJECT_TYPES = [
    "Dashboard",
    "ManagementZone",
    "AutoTag",
    "AlertingProfile",
    "Notification",
    "SyntheticMonitor",
    "Slo",
    "MetricEvent",
    "RequestAttribute",
    "MaintenanceWindow",
    "KeyRequest",
]


def _timeout() -> int:
    return int(config.get("dynatrace.request_timeout_seconds", 30) or 30)


def _env_or_raise(name: str) -> dict[str, Any]:
    env = config.env_config(name)
    if not env:
        raise ValueError(f"Unknown environment: '{name}'")
    if not env.get("env_id") or not env.get("api_token"):
        raise ValueError(f"Environment '{name}' is missing env_id or api_token in config.json")
    return env


def _base_url(env: dict[str, Any]) -> str:
    base = (config.get("dynatrace.base_url", "") or "").rstrip("/")
    if not base:
        raise RuntimeError("dynatrace.base_url is not configured in config.json.")
    return f"{base}/{env['env_id']}"


def _headers(env: dict[str, Any]) -> dict[str, str]:
    return {
        "Authorization": f"Api-Token {env['api_token']}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _get(env: dict[str, Any], url: str) -> dict | list:
    r = requests.get(url, headers=_headers(env), timeout=_timeout(), verify=False)
    r.raise_for_status()
    return r.json()


def _post(env: dict[str, Any], url: str, payload: Any) -> dict | list:
    r = requests.post(url, headers=_headers(env), json=payload, timeout=_timeout(), verify=False)
    if not r.ok:
        raise requests.HTTPError(f"Dynatrace API error {r.status_code}: {r.text[:2000]}")
    if not r.text:
        return {}
    try:
        return r.json()
    except Exception:
        return {"raw": r.text}


def ping(env_name: str) -> bool:
    try:
        env = _env_or_raise(env_name)
        r = requests.get(
            f"{_base_url(env)}/api/v2/metrics?pageSize=1",
            headers=_headers(env),
            timeout=5,
            verify=False,
        )
        return r.ok
    except Exception:
        return False


# ─── Pull / Push dispatch ────────────────────────────────────────────────────


def pull(env_name: str, object_type: str, *, object_ids: list[str] | None = None,
         name_filter: str | None = None) -> list[dict]:
    env = _env_or_raise(env_name)
    fn = _PULLERS.get(object_type)
    if not fn:
        raise ValueError(f"Unsupported object type: {object_type}")
    return fn(env, object_ids=object_ids, name_filter=name_filter)


def push(env_name: str, object_type: str, item: dict) -> dict:
    """Returns: {source_id, name, target_id, success, error}"""
    env = _env_or_raise(env_name)
    fn = _PUSHERS.get(object_type)
    if not fn:
        return {"source_id": item.get("id"), "name": item.get("name", ""),
                "success": False, "error": f"Unsupported object type: {object_type}"}
    try:
        return fn(env, item)
    except Exception as ex:
        log.exception("push failed for %s/%s", object_type, item.get("id"))
        return {"source_id": item.get("id"), "name": item.get("name", ""),
                "success": False, "error": str(ex)}


# ─── Dashboards (config v1) ──────────────────────────────────────────────────


def _matches_name(name: str, name_filter: str | None) -> bool:
    if not name_filter:
        return True
    return name_filter.lower() in (name or "").lower()


def _pull_dashboards(env, *, object_ids=None, name_filter=None) -> list[dict]:
    listing = _get(env, f"{_base_url(env)}/api/config/v1/dashboards")
    stubs = listing.get("dashboards", []) if isinstance(listing, dict) else []
    out: list[dict] = []
    for stub in stubs:
        sid = stub.get("id")
        sname = stub.get("name", "") or ""
        if not sid:
            continue
        if object_ids and sid not in object_ids:
            continue
        if not _matches_name(sname, name_filter):
            continue
        try:
            detail = _get(env, f"{_base_url(env)}/api/config/v1/dashboards/{sid}")
            if isinstance(detail, dict):
                detail.pop("id", None)
                meta = detail.get("dashboardMetadata")
                if isinstance(meta, dict):
                    meta.pop("owner", None)
                resolved = (meta or {}).get("name") if isinstance(meta, dict) else None
                out.append({"id": sid, "name": resolved or sname, "raw": detail})
        except Exception as ex:
            log.warning("Failed to pull dashboard %s: %s", sid, ex)
    return out


def _push_dashboards(env, item: dict) -> dict:
    resp = _post(env, f"{_base_url(env)}/api/config/v1/dashboards", item["raw"])
    new_id = resp.get("id") if isinstance(resp, dict) else None
    return {"source_id": item.get("id"), "name": item.get("name", ""),
            "target_id": new_id, "success": True, "error": None}


# ─── Settings v2 (Mgmt Zones, Auto Tags) ─────────────────────────────────────


def _pull_settings(env, schema_id: str, *, name_filter=None, object_ids=None) -> list[dict]:
    items: list[dict] = []
    next_key: str | None = None
    pages = 0
    while True:
        pages += 1
        if pages > 200:
            log.warning("settings pull: page guard tripped for %s", schema_id)
            break
        url = f"{_base_url(env)}/api/v2/settings/objects?schemaIds={schema_id}&pageSize=50"
        if next_key:
            url += f"&nextPageKey={quote(next_key)}"
        page = _get(env, url)
        if not isinstance(page, dict):
            break
        for it in page.get("items", []):
            oid = it.get("objectId") or ""
            value = it.get("value") or {}
            name = value.get("name") or value.get("ruleName") or oid
            if object_ids and oid not in object_ids:
                continue
            if not _matches_name(name, name_filter):
                continue
            items.append({"id": oid, "name": name, "raw": value, "scope": it.get("scope", "environment")})
        next_key = page.get("nextPageKey")
        if not next_key:
            break
    return items


def _push_settings(env, schema_id: str, item: dict) -> dict:
    body = [{
        "schemaId": schema_id,
        "scope": item.get("scope", "environment"),
        "value": item["raw"],
    }]
    resp = _post(env, f"{_base_url(env)}/api/v2/settings/objects", body)
    new_id = None
    if isinstance(resp, list) and resp:
        new_id = resp[0].get("objectId")
    return {"source_id": item.get("id"), "name": item.get("name", ""),
            "target_id": new_id, "success": True, "error": None}


# ─── Config v1 generic (alerting, notifications, metric events, etc.) ────────


def _pull_v1(env, path: str, array_key: str, *, name_filter=None, object_ids=None) -> list[dict]:
    listing = _get(env, f"{_base_url(env)}/api/config/v1/{path}")
    if not isinstance(listing, dict):
        return []
    stubs = listing.get(array_key, []) or []
    out: list[dict] = []
    for stub in stubs:
        sid = stub.get("id")
        sname = stub.get("name", "") or ""
        if not sid:
            continue
        if object_ids and sid not in object_ids:
            continue
        if not _matches_name(sname, name_filter):
            continue
        try:
            detail = _get(env, f"{_base_url(env)}/api/config/v1/{path}/{sid}")
            if isinstance(detail, dict):
                detail.pop("id", None)
                detail_name = detail.get("name") or detail.get("displayName") or sname
                out.append({"id": sid, "name": detail_name, "raw": detail})
        except Exception as ex:
            log.warning("Failed to pull %s/%s: %s", path, sid, ex)
    return out


def _push_v1(env, path: str, item: dict) -> dict:
    resp = _post(env, f"{_base_url(env)}/api/config/v1/{path}", item["raw"])
    new_id = resp.get("id") if isinstance(resp, dict) else None
    return {"source_id": item.get("id"), "name": item.get("name", ""),
            "target_id": new_id, "success": True, "error": None}


# ─── Synthetic monitors ──────────────────────────────────────────────────────


def _pull_synthetic(env, *, name_filter=None, object_ids=None) -> list[dict]:
    listing = _get(env, f"{_base_url(env)}/api/config/v1/synthetic/monitors")
    if not isinstance(listing, dict):
        return []
    out: list[dict] = []
    for m in listing.get("monitors", []) or []:
        sid = m.get("entityId")
        sname = m.get("name", "") or ""
        if not sid:
            continue
        if object_ids and sid not in object_ids:
            continue
        if not _matches_name(sname, name_filter):
            continue
        try:
            detail = _get(env, f"{_base_url(env)}/api/config/v1/synthetic/monitors/{sid}")
            if isinstance(detail, dict):
                detail.pop("entityId", None)
                out.append({"id": sid, "name": sname, "raw": detail})
        except Exception as ex:
            log.warning("Failed to pull monitor %s: %s", sid, ex)
    return out


# ─── SLOs (v2) ───────────────────────────────────────────────────────────────


def _pull_slos(env, *, name_filter=None, object_ids=None) -> list[dict]:
    out: list[dict] = []
    next_key: str | None = None
    pages = 0
    while True:
        pages += 1
        if pages > 200:
            log.warning("SLO pull: page guard tripped")
            break
        url = f"{_base_url(env)}/api/v2/slo?enabledSlos=all&pageSize=50"
        if next_key:
            url += f"&nextPageKey={quote(next_key)}"
        listing = _get(env, url)
        if not isinstance(listing, dict):
            break
        for s in listing.get("slo", listing.get("slos", [])):
            sid = s.get("id")
            sname = s.get("name", "") or ""
            if not sid:
                continue
            if object_ids and sid not in object_ids:
                continue
            if not _matches_name(sname, name_filter):
                continue
            cleaned = dict(s)
            for k in ("id", "status", "error", "evaluatedPercentage"):
                cleaned.pop(k, None)
            out.append({"id": sid, "name": sname, "raw": cleaned})
        next_key = listing.get("nextPageKey")
        if not next_key:
            break
    return out


def _push_slo(env, item: dict) -> dict:
    resp = _post(env, f"{_base_url(env)}/api/v2/slo", item["raw"])
    new_id = resp.get("id") if isinstance(resp, dict) else None
    return {"source_id": item.get("id"), "name": item.get("name", ""),
            "target_id": new_id, "success": True, "error": None}


# ─── Registry ────────────────────────────────────────────────────────────────


_PULLERS = {
    "Dashboard":         _pull_dashboards,
    "ManagementZone":    lambda env, **kw: _pull_settings(env, "builtin:management-zones", **kw),
    "AutoTag":           lambda env, **kw: _pull_settings(env, "builtin:tags.auto-tagging", **kw),
    "AlertingProfile":   lambda env, **kw: _pull_v1(env, "alertingProfiles", "alertingProfiles", **kw),
    "Notification":      lambda env, **kw: _pull_v1(env, "notifications", "values", **kw),
    "SyntheticMonitor":  _pull_synthetic,
    "Slo":               _pull_slos,
    "MetricEvent":       lambda env, **kw: _pull_v1(env, "anomalyDetection/metricEvents", "values", **kw),
    "RequestAttribute":  lambda env, **kw: _pull_v1(env, "service/requestAttributes", "values", **kw),
    "MaintenanceWindow": lambda env, **kw: _pull_v1(env, "maintenanceWindows", "values", **kw),
    "KeyRequest":        lambda env, **kw: _pull_settings(env, "builtin:settings.subscriptions.service", **kw),
}

_PUSHERS = {
    "Dashboard":         _push_dashboards,
    "ManagementZone":    lambda env, item: _push_settings(env, "builtin:management-zones", item),
    "AutoTag":           lambda env, item: _push_settings(env, "builtin:tags.auto-tagging", item),
    "AlertingProfile":   lambda env, item: _push_v1(env, "alertingProfiles", item),
    "Notification":      lambda env, item: _push_v1(env, "notifications", item),
    "SyntheticMonitor":  lambda env, item: _push_v1(env, "synthetic/monitors", item),
    "Slo":               _push_slo,
    "MetricEvent":       lambda env, item: _push_v1(env, "anomalyDetection/metricEvents", item),
    "RequestAttribute":  lambda env, item: _push_v1(env, "service/requestAttributes", item),
    "MaintenanceWindow": lambda env, item: _push_v1(env, "maintenanceWindows", item),
    "KeyRequest":        lambda env, item: _push_settings(env, "builtin:settings.subscriptions.service", item),
}
