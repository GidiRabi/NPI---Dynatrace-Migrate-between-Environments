"""Tiny wrapper around Starlette's signed-cookie SessionMiddleware.

When AD is disabled, current_user() returns the auto-admin payload.
When AD is enabled, the session must contain {username, role}.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import Request

from app import config
from app.services import auth as auth_service

log = logging.getLogger("npi.session")


def current_user(request: Request) -> Optional[dict]:
    if not config.is_ad_enabled():
        return auth_service.auto_admin_user()
    user = request.session.get("user")
    if not user or "username" not in user or "role" not in user:
        log.debug("No valid session for request %s", request.url.path)
        return None
    return user


def role_at_least(user: Optional[dict], required: str) -> bool:
    ranks = {"Viewer": 1, "Operator": 2, "Admin": 3}
    if not user:
        return False
    return ranks.get(user.get("role", "Viewer"), 0) >= ranks.get(required, 1)
