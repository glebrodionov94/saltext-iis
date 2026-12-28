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


def reconcile(test, read, plan, write):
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
        return {"changes": changes}
