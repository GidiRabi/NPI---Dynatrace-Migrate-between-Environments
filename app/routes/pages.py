"""HTML page routes. When AD is disabled, login screen is bypassed entirely."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import config
from app.services import auth as auth_service, dynatrace, userstore
from app.session import current_user, role_at_least

router = APIRouter()
templates = Jinja2Templates(directory=str(config.TEMPLATES_DIR))


def _ctx(request: Request, **extra) -> dict:
    user = current_user(request)
    return {
        "request": request,
        "user": user,
        "ad_enabled": config.is_ad_enabled(),
        "env_names": config.env_names(),
        "object_types": dynatrace.OBJECT_TYPES,
        "root_path": config.get("root_path", "") or "",
        **extra,
    }


def _require_user(request: Request) -> dict | RedirectResponse:
    user = current_user(request)
    if user is None:
        return RedirectResponse(url=_url(request, "/login"), status_code=303)
    return user


def _url(request: Request, path: str) -> str:
    # Public prefix (e.g. "/NPI") comes from config.json; not from the ASGI scope,
    # since IIS strips the prefix before forwarding to the backend.
    rp = (config.get("root_path", "") or "").rstrip("/")
    return f"{rp}{path}"


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    user_or_redirect = _require_user(request)
    if isinstance(user_or_redirect, RedirectResponse):
        return user_or_redirect
    return templates.TemplateResponse(request, "migration.html", _ctx(request))


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str | None = None):
    # AD off → no login. Just redirect to home.
    if not config.is_ad_enabled():
        return RedirectResponse(url=_url(request, "/"), status_code=303)
    if request.session.get("user"):
        return RedirectResponse(url=_url(request, "/"), status_code=303)
    return templates.TemplateResponse(request, "login.html", _ctx(request, error=error))


@router.post("/login")
def login_submit(request: Request, username: str = Form(...), password: str = Form(...)):
    if not config.is_ad_enabled():
        return RedirectResponse(url=_url(request, "/"), status_code=303)
    result = auth_service.authenticate(username, password)
    if not result.ok:
        # Re-render with error.
        return templates.TemplateResponse(
            request,
            "login.html",
            _ctx(request, error=result.error or "Login failed."),
            status_code=401,
        )
    request.session["user"] = {"username": result.username, "role": result.role}
    return RedirectResponse(url=_url(request, "/"), status_code=303)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url=_url(request, "/login"), status_code=303)


@router.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    user_or_redirect = _require_user(request)
    if isinstance(user_or_redirect, RedirectResponse):
        return user_or_redirect
    if not role_at_least(user_or_redirect, "Admin"):
        return templates.TemplateResponse(request, "forbidden.html", _ctx(request), status_code=403)
    return templates.TemplateResponse(request, "history.html", _ctx(request))


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    user_or_redirect = _require_user(request)
    if isinstance(user_or_redirect, RedirectResponse):
        return user_or_redirect
    if not role_at_least(user_or_redirect, "Admin"):
        return templates.TemplateResponse(request, "forbidden.html", _ctx(request), status_code=403)
    return templates.TemplateResponse(request, "settings.html", _ctx(request, users=userstore.get_all()))
