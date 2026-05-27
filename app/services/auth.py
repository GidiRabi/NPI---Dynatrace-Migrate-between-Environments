"""Authentication: local admin password, optional AD (ldap3) bind.

When config.auth.ad_enabled is False, the app auto-logs you in as the local admin
(role Admin) without showing the login page. Users see the system immediately.
"""
from __future__ import annotations

import hmac
import logging
from typing import NamedTuple

from app import config
from app.services import userstore

log = logging.getLogger("npi.auth")


class AuthResult(NamedTuple):
    ok: bool
    username: str = ""
    role: str = "Viewer"
    error: str = ""


def _safe_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def _local_admin(username: str, password: str) -> AuthResult | None:
    cfg_user = config.get("auth.local_admin_username", "") or ""
    cfg_pass = config.get("auth.local_admin_password", "") or ""
    if cfg_user and username.lower() == cfg_user.lower() and _safe_eq(password, cfg_pass):
        log.info("Local admin login successful: %s", cfg_user)
        return AuthResult(ok=True, username=cfg_user, role="Admin")
    return None


def _ad_authenticate(username: str, password: str) -> AuthResult | None:
    """Bind to AD as the user; on success, look up their group memberships and resolve role."""
    try:
        from ldap3 import Connection, Server, ALL, SUBTREE, Tls  # type: ignore
        import ssl
    except Exception as ex:
        return AuthResult(ok=False, error=f"ldap3 not installed: {ex}")

    ad = config.get("auth.ad", {}) or {}
    domain = ad.get("domain", "")
    server_host = ad.get("ldap_server", "")
    server_port = int(ad.get("ldap_port", 636))
    use_ssl = bool(ad.get("use_ssl", True))
    base_dn = ad.get("base_dn", "")

    if not server_host or not domain or not base_dn:
        log.error("AD settings incomplete: domain=%s server=%s base_dn=%s", domain, server_host, base_dn)
        return AuthResult(ok=False, error="AD settings incomplete in config.json.")

    user_principal = f"{domain}\\{username}"
    log.info("AD authentication attempt: %s against %s:%s", user_principal, server_host, server_port)

    tls = None
    if use_ssl:
        tls = Tls(validate=ssl.CERT_NONE)

    server = Server(server_host, port=server_port, use_ssl=use_ssl, tls=tls, get_info=ALL)
    try:
        conn = Connection(server, user=user_principal, password=password, auto_bind=True)
    except Exception as ex:
        log.warning("AD bind failed for %s: %s", username, ex)
        return AuthResult(ok=False, error=f"AD bind failed: {ex}")

    groups: list[str] = []
    try:
        conn.search(
            search_base=base_dn,
            search_filter=f"(sAMAccountName={username})",
            search_scope=SUBTREE,
            attributes=["memberOf", "displayName"],
        )
        if conn.entries:
            entry = conn.entries[0]
            member_of = entry.memberOf.values if hasattr(entry, "memberOf") else []
            for dn in member_of:
                # CN=GroupName,OU=...
                first = dn.split(",", 1)[0]
                if first.upper().startswith("CN="):
                    groups.append(first[3:])
    except Exception:
        pass
    finally:
        try:
            conn.unbind()
        except Exception:
            pass

    role = userstore.resolve_role(username, groups)
    log.info("AD login successful: %s role=%s groups=%s", username, role, groups)
    return AuthResult(ok=True, username=username, role=role)


def authenticate(username: str, password: str) -> AuthResult:
    if not username or not password:
        log.warning("Login attempt with empty username or password")
        return AuthResult(ok=False, error="Username and password are required.")

    local = _local_admin(username, password)
    if local is not None:
        return local

    if not config.is_ad_enabled():
        log.warning("Login failed for '%s': AD disabled and not local admin", username)
        return AuthResult(ok=False, error="Active Directory authentication is disabled. Use the local admin account.")

    result = _ad_authenticate(username, password) or AuthResult(ok=False, error="Invalid credentials.")
    if not result.ok:
        log.warning("Login failed for '%s': %s", username, result.error)
    return result


def auto_admin_user() -> dict:
    """The 'session' used when AD is disabled — full admin, no login required."""
    return {
        "username": config.get("auth.local_admin_username", "local_admin"),
        "role": "Admin",
        "auto": True,
    }
