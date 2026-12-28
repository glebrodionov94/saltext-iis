"""Reconciliation for individual AppHost collection entries."""

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend


SCOPE = """
$config = $sm.GetApplicationHostConfiguration()
if ($null -ne $p.site) {
    $site = $sm.Sites[[string]$p.site]
    if ($null -eq $site) { throw 'Site not found' }
    $section = $config.GetSection($p.section, $site.Name)
} else {
    $section = $config.GetSection($p.section)
}
$items = $section.GetCollection()
"""


def text(value, label):
    if not isinstance(value, str) or not value or value.strip() != value or not value.isprintable():
        raise SaltInvocationError(f"Invalid {label}")
    return value


def scope(site):
    if site is not None:
        text(site, "site")
        if site in (".", "..") or any(c in site for c in r'\/:*?"<>|'):
            raise SaltInvocationError("Expected a single site name")
    return site


def diff(before, desired, insensitive=()):
    old, new = before or {}, desired or {}
    changes = {}
    for key in old if desired is None else new:
        a, b = old.get(key), new.get(key)
        if key in insensitive and isinstance(a, str) and isinstance(b, str):
            if a.lower() == b.lower():
                continue
        if a != b:
            changes[key] = {"old": a, "new": b}
    return changes


def tokens(value):
    return [part.strip() for part in value.split(",")] if value else []


def mapping(identity, row, settings):
    """Expose only validated mapping attributes, never provider guard flags."""
    if row.get("supported") is False:
        return dict(identity, meta={"supported": False})
    local = identity["scope"]["configuration_scope"] == "web_config"
    return dict(identity, settings=settings, meta={"view": "local" if local else "effective",
                                                   "supported": True})


def _project(changes, identity):
    if not changes:
        return {}
    result = {"identity": identity}
    settings = dict(changes)
    for key in ("name", "extension"):
        if key in settings:
            entry = settings.pop(key)
            result["exists"] = {side: value is not None for side, value in entry.items()}
    if "clear_inherited" in settings:
        result["clear_inherited"] = settings.pop("clear_inherited")
    if "endpoint_setup" in settings:
        result["relations"] = {"endpoint_setup": settings.pop("endpoint_setup")}
    if "handler" in identity:
        for key in ("verb", "modules"):
            if key in settings:
                settings[key] = {side: tokens(value) if value is not None else None
                                 for side, value in settings[key].items()}
    if settings:
        result["settings"] = settings
    return result


def reconcile(test, read, plan, write, identity):
    backend.check_test(test)
    with backend.locked():
        before = read()
        changes = plan(before)
        if changes and not test:
            if write(before, changes) is not True:
                raise CommandExecutionError("IIS did not confirm the change")
            try:
                remaining = plan(read())
            except SaltInvocationError:
                raise CommandExecutionError("IIS resource changed during verification") from None
            if remaining:
                raise CommandExecutionError("IIS readback differs after commit")
        return backend.outcome(_project(changes, identity), test)
