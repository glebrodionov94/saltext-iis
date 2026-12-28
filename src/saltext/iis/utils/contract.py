"""Shared checks for structured resource arguments. Providers validate values."""

from salt.exceptions import SaltInvocationError


def settings(settings, fields, *, required=False):
    """Require a mapping when requested; an explicit empty mapping is still valid."""
    if settings is None and not required:
        return {}
    if not isinstance(settings, dict):
        raise SaltInvocationError("settings must be a mapping")
    allowed = set(fields)
    for key, value in settings.items():
        if key not in allowed:
            raise SaltInvocationError("Unknown settings field")
        if value is None:
            raise SaltInvocationError(f"settings.{key} cannot be null")
    return dict(settings)


def scope(scope, *, application=False, web_config=False):
    """Normalize configuration scope without silently broadening a selector."""
    if scope is None:
        return {"configuration_scope": "apphost"}
    if not isinstance(scope, dict) or not scope or set(scope) - {"site", "application", "configuration_scope"}:
        raise SaltInvocationError("Invalid IIS scope")
    kind = scope.get("configuration_scope", "apphost")
    if kind != "apphost" and not (kind == "web_config" and web_config and "application" in scope):
        raise SaltInvocationError("Unsupported scope.configuration_scope")
    if "site" in scope:
        site = scope["site"]
        if (not isinstance(site, str) or not site or site.strip() != site or not site.isprintable()
                or "/" in site or chr(92) in site or site in (".", "..")):
            raise SaltInvocationError("Invalid scope.site")
    if "application" in scope:
        path = scope["application"]
        if (not application or "site" not in scope or not isinstance(path, str)
                or not path.startswith("/") or not path.isprintable() or chr(92) in path
                or (path != "/" and any(part in ("", ".", "..") for part in path[1:].split("/")))):
            raise SaltInvocationError("Invalid scope.application")
    return {**scope, "configuration_scope": kind}
