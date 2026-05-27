"""FastAPI entry point. Mounted by waitress (via run.py)."""
from __future__ import annotations

import logging
import logging.handlers
import os
import urllib3

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import config
from app.routes import api as api_routes, pages as page_routes

# In an offline corporate environment, Dynatrace Managed often has a self-signed cert
# served behind the bank's internal CA. The SSL warning is informational; suppress it.
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def _setup_logging() -> None:
    config.ensure_dirs()
    log_path = config.LOG_DIR / "app.log"
    handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        root.addHandler(handler)
    # Also echo to console.
    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.handlers.RotatingFileHandler)
               for h in root.handlers):
        root.addHandler(logging.StreamHandler())


def create_app() -> FastAPI:
    _setup_logging()
    cfg = config.load()
    # The public URL prefix (e.g. "/NPI") is added to links in templates only.
    # IIS strips it before forwarding, so routes themselves live at bare paths.
    root_path = (cfg.get("root_path", "") or "").rstrip("/")

    app = FastAPI(
        title="NPI — Dynatrace Config Migration",
        version="2.0.0-py",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    session_secret = (cfg.get("auth") or {}).get("session_secret") or "dev-secret-change-me"
    session_hours = int((cfg.get("auth") or {}).get("session_hours", 8))
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_secret,
        session_cookie="npi_session",
        max_age=session_hours * 3600,
        same_site="lax",
        https_only=False,  # IIS terminates TLS; the request to FastAPI is plain HTTP.
    )

    app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")
    app.include_router(page_routes.router)
    app.include_router(api_routes.router)

    # Also serve the configured public prefix directly. This keeps local testing at
    # http://127.0.0.1:7180 working when templates emit /NPI/... URLs, and it also
    # tolerates proxies that preserve the prefix instead of stripping it.
    if root_path:
        app.mount(f"{root_path}/static", StaticFiles(directory=str(config.STATIC_DIR)), name="prefixed_static")
        app.include_router(page_routes.router, prefix=root_path)
        app.include_router(api_routes.router, prefix=root_path)

    @app.on_event("startup")
    def _startup_banner() -> None:
        logging.getLogger("npi").info(
            "NPI started: host=%s port=%s root_path=%s ad_enabled=%s envs=%s",
            cfg.get("host"), cfg.get("port"), root_path,
            config.is_ad_enabled(), config.env_names(),
        )

    return app


app = create_app()
