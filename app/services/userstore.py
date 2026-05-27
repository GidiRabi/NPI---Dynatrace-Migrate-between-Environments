"""users.json store: maps AD users / AD groups to roles (Admin / Operator / Viewer)."""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Iterable

from app import config

log = logging.getLogger("npi.userstore")

_LOCK = threading.Lock()
_USERS: list[dict] | None = None
_FILE: Path = config.DATA_DIR / "users.json"

ROLE_RANK = {"Admin": 3, "Operator": 2, "Viewer": 1}
VALID_ROLES = ("Admin", "Operator", "Viewer")


def _default_entries() -> list[dict]:
    now = datetime.utcnow().isoformat() + "Z"
    return [
        {
            "id": str(uuid.uuid4()),
            "type": "adGroup",
            "name": "DT-Migration-Admins",
            "display_name": "DT Migration Admins",
            "role": "Admin",
            "added_at": now,
        },
        {
            "id": str(uuid.uuid4()),
            "type": "adGroup",
            "name": "DT-Migration-Operators",
            "display_name": "DT Migration Operators",
            "role": "Operator",
            "added_at": now,
        },
    ]


def _load() -> list[dict]:
    if not _FILE.exists():
        log.info("users.json not found, creating with defaults at %s", _FILE)
        users = _default_entries()
        _save(users)
        return users
    try:
        with open(_FILE, "r", encoding="utf-8") as f:
            users = json.load(f)
        log.info("Loaded %d user/group entries from %s", len(users), _FILE)
        return users
    except Exception:
        log.exception("Failed to read users.json, resetting to defaults")
        users = _default_entries()
        _save(users)
        return users


def _save(users: list[dict]) -> None:
    config.ensure_dirs()
    tmp = _FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)
    tmp.replace(_FILE)


def _ensure_loaded() -> None:
    global _USERS
    if _USERS is None:
        _USERS = _load()


def reload() -> None:
    global _USERS
    log.info("Reloading users.json from disk")
    with _LOCK:
        _USERS = _load()


def get_all() -> list[dict]:
    with _LOCK:
        _ensure_loaded()
        return list(_USERS or [])


def add(entry_type: str, name: str, role: str) -> dict:
    if role not in VALID_ROLES:
        role = "Viewer"
    entry = {
        "id": str(uuid.uuid4()),
        "type": "adGroup" if entry_type.lower() == "adgroup" else "adUser",
        "name": name.strip(),
        "display_name": name.strip(),
        "role": role,
        "added_at": datetime.utcnow().isoformat() + "Z",
    }
    with _LOCK:
        _ensure_loaded()
        assert _USERS is not None
        _USERS.append(entry)
        _save(_USERS)
    log.info("Added %s '%s' with role %s (id=%s)", entry["type"], name, role, entry["id"])
    return entry


def remove(entry_id: str) -> bool:
    with _LOCK:
        _ensure_loaded()
        assert _USERS is not None
        before = len(_USERS)
        removed = [u for u in _USERS if u["id"] == entry_id]
        _USERS = [u for u in _USERS if u["id"] != entry_id]
        if len(_USERS) == before:
            log.warning("Remove failed: entry id=%s not found", entry_id)
            return False
        _save(_USERS)
    log.info("Removed entry id=%s (%s)", entry_id, removed[0]["name"] if removed else "?")
    return True


def update_role(entry_id: str, role: str) -> bool:
    if role not in VALID_ROLES:
        log.warning("update_role: invalid role '%s' for id=%s", role, entry_id)
        return False
    with _LOCK:
        _ensure_loaded()
        assert _USERS is not None
        for u in _USERS:
            if u["id"] == entry_id:
                old_role = u["role"]
                u["role"] = role
                _save(_USERS)
                log.info("Updated role for '%s' (id=%s): %s -> %s", u["name"], entry_id, old_role, role)
                return True
    log.warning("update_role: entry id=%s not found", entry_id)
    return False


def resolve_role(username: str, ad_groups: Iterable[str]) -> str:
    """Determine the role of an authenticated user based on the user store + super admin override."""
    super_admin = config.get("auth.super_admin_username", "") or ""
    if super_admin and username.lower() == super_admin.lower():
        log.info("Role resolved for '%s': Admin (super_admin override)", username)
        return "Admin"

    with _LOCK:
        _ensure_loaded()
        assert _USERS is not None
        # direct user entry wins
        for u in _USERS:
            if u["type"] == "adUser" and u["name"].lower() == username.lower():
                return u["role"]
        # group membership: highest role wins
        group_set = {g.lower() for g in ad_groups}
        candidates = [u for u in _USERS if u["type"] == "adGroup" and u["name"].lower() in group_set]
        if candidates:
            return max(candidates, key=lambda u: ROLE_RANK.get(u["role"], 0))["role"]
        return "Viewer"
