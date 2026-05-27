"""JSON API used by the UI. Same RBAC as before:
  preview / object-types / environments / system status  → any user
  execute                                                → Operator or Admin
  history / users / reload-users / config-info           → Admin only
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app import config
from app.services import dynatrace, migration, userstore
from app.session import current_user, role_at_least

log = logging.getLogger("npi.api")
router = APIRouter(prefix="/api")


def _require(request: Request, role: str) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    if not role_at_least(user, role):
        raise HTTPException(status_code=403, detail=f"Role {role} required.")
    return user


# ─── Meta ────────────────────────────────────────────────────────────────────


@router.get("/auth/me")
def me(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return user


@router.get("/migration/environments")
def environments(request: Request):
    _require(request, "Viewer")
    return config.env_names()


@router.get("/migration/object-types")
def object_types(request: Request):
    _require(request, "Viewer")
    return dynatrace.OBJECT_TYPES


@router.get("/system/status")
def system_status(request: Request):
    _require(request, "Viewer")
    envs = config.env_names()
    with ThreadPoolExecutor(max_workers=max(1, len(envs) or 1)) as pool:
        results = list(pool.map(dynatrace.ping, envs))
    return {
        "ad_enabled": config.is_ad_enabled(),
        "environments": [{"name": n, "reachable": r} for n, r in zip(envs, results)],
        "version": "2.0.0-py",
    }


# ─── Migration ───────────────────────────────────────────────────────────────


class MigrationRequest(BaseModel):
    source_environment: str = Field(alias="sourceEnvironment")
    target_environment: str | None = Field(default=None, alias="targetEnvironment")
    object_type: str = Field(alias="objectType")
    object_ids: list[str] | None = Field(default=None, alias="objectIds")
    name_filter: str | None = Field(default=None, alias="nameFilter")

    model_config = {"populate_by_name": True}

    @field_validator('object_type')
    @classmethod
    def validate_object_type(cls, v):
        if v not in dynatrace.OBJECT_TYPES:
            raise ValueError(f"Invalid object type: {v}. Must be one of: {', '.join(dynatrace.OBJECT_TYPES)}")
        return v

    @field_validator('source_environment', 'target_environment')
    @classmethod
    def validate_environment(cls, v):
        if v is not None and v not in config.env_names():
            raise ValueError(f"Unknown environment: {v}")
        return v


@router.post("/migration/preview")
def preview(request: Request, body: MigrationRequest):
    _require(request, "Viewer")
    if body.target_environment and body.source_environment.lower() == body.target_environment.lower():
        raise HTTPException(status_code=400, detail="Source and target environments must differ.")
    try:
        return migration.preview(
            body.source_environment,
            body.object_type,
            object_ids=body.object_ids,
            name_filter=body.name_filter,
            target=body.target_environment,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        raise HTTPException(status_code=502, detail=str(ex))


@router.post("/migration/execute")
def execute(request: Request, body: MigrationRequest):
    user = _require(request, "Operator")
    if not body.target_environment:
        raise HTTPException(status_code=400, detail="targetEnvironment is required.")
    try:
        return migration.execute(
            body.source_environment,
            body.target_environment,
            body.object_type,
            object_ids=body.object_ids,
            name_filter=body.name_filter,
            initiated_by=user.get("username", "unknown"),
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        raise HTTPException(status_code=502, detail=str(ex))


@router.get("/migration/history")
def history(request: Request, page: int = 1, page_size: int = 25):
    _require(request, "Admin")
    return migration.history(page=page, page_size=page_size)


# ─── User store (admin) ──────────────────────────────────────────────────────


class AddUserBody(BaseModel):
    type: str
    name: str
    role: str


class UpdateRoleBody(BaseModel):
    role: str


@router.get("/users")
def users_list(request: Request):
    _require(request, "Admin")
    return userstore.get_all()


@router.post("/users")
def users_add(request: Request, body: AddUserBody):
    _require(request, "Admin")
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="Name is required.")
    if body.role not in userstore.VALID_ROLES:
        raise HTTPException(status_code=400, detail="Role must be Admin, Operator, or Viewer.")
    return userstore.add(body.type, body.name, body.role)


@router.patch("/users/{user_id}/role")
def users_update_role(request: Request, user_id: str, body: UpdateRoleBody):
    _require(request, "Admin")
    if not userstore.update_role(user_id, body.role):
        raise HTTPException(status_code=404, detail="User not found or invalid role.")
    return {"ok": True}


@router.delete("/users/{user_id}")
def users_remove(request: Request, user_id: str):
    _require(request, "Admin")
    if not userstore.remove(user_id):
        raise HTTPException(status_code=404, detail="User not found.")
    return {"ok": True}


# ─── Admin ───────────────────────────────────────────────────────────────────


@router.get("/admin/health")
def health():
    return {"status": "healthy"}


@router.post("/admin/reload-config")
def reload_config(request: Request):
    _require(request, "Admin")
    config.reload()
    userstore.reload()
    return {"ok": True, "ad_enabled": config.is_ad_enabled(), "envs": config.env_names()}


@router.get("/admin/config-info")
def config_info(request: Request):
    _require(request, "Admin")
    envs = config.get("dynatrace.environments", {}) or {}
    return {
        "ad_enabled": config.is_ad_enabled(),
        "dynatrace_base_url": config.get("dynatrace.base_url", ""),
        "environments": [
            {
                "name": k,
                "env_id": v.get("env_id"),
                "token_present": bool(v.get("api_token")) and "PASTE_" not in (v.get("api_token") or ""),
            }
            for k, v in envs.items()
        ],
    }
