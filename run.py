"""Production entry point. Serves the ASGI app via waitress on the configured host/port.

waitress is a pure-Python WSGI server, so we wrap the FastAPI ASGI app via asgiref's
WsgiToAsgi adapter (a2wsgi). For a simpler offline footprint we instead use uvicorn
when available, falling back to waitress + a2wsgi.
"""
from __future__ import annotations

import logging
import sys

from app import config
from app.main import app


def main() -> None:
    cfg = config.load()
    host = cfg.get("host", "127.0.0.1")
    port = int(cfg.get("port", 7180))

    # Prefer uvicorn (native ASGI). If uvicorn is not in the offline bundle,
    # fall back to waitress with a2wsgi shim.
    try:
        import uvicorn  # type: ignore
        logging.getLogger("npi").info("Serving via uvicorn on %s:%s", host, port)
        uvicorn.run(app, host=host, port=port, log_level="info", proxy_headers=True,
                    forwarded_allow_ips="*", access_log=False)
        return
    except ImportError:
        pass

    try:
        from waitress import serve  # type: ignore
        from a2wsgi import ASGIMiddleware  # type: ignore
        logging.getLogger("npi").info("Serving via waitress on %s:%s", host, port)
        serve(ASGIMiddleware(app), host=host, port=port, threads=8)
    except ImportError:
        print("ERROR: neither uvicorn nor (waitress + a2wsgi) is installed.", file=sys.stderr)
        print("       Run:  python -m pip install -r requirements.txt", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
