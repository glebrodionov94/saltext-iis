"""IIS feature delegation; compare effective policy, not local storage."""

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, d_config


_SECTIONS = frozenset(d_config.FIELDS) | {
    "system.webServer/handlers",
    "system.webServer/modules",
    "system.webServer/staticContent",
    "system.webServer/security/access",
    "system.webServer/security/authorization",
    "system.webServer/security/authentication/digestAuthentication",
}
_MODES = ("Allow", "Deny")

_POLICY = d_config.SECTION + r"""
function Get-Policy($name) {
    $section = Resolve-Section $name
    @{
        override_mode = $section.OverrideMode.ToString()
        effective = $section.OverrideModeEffective.ToString()
        locked = $section.IsLocked
    }
}
"""

_READ = _POLICY + "Get-Policy $p.section"
_LIST = _POLICY + r"""
,@(foreach ($name in $p.sections) {
    $row = Get-Policy $name
    $row.section = $name
    $row
})
"""

_WRITE = d_config.SECTION + r"""
$section = Resolve-Section $p.section
if ($section.IsLocked -or $section.OverrideMode.ToString() -cne $p.current.override_mode -or
    $section.OverrideModeEffective.ToString() -cne $p.current.effective) {
    throw 'Section changed or locked'
}
$section.OverrideMode = [Microsoft.Web.Administration.OverrideMode]$p.mode
$sm.CommitChanges()
$true
"""


def mode(value):
    if value not in _MODES:
        raise SaltInvocationError("override_mode must be Allow or Deny")
    return value


def target(section, location):
    if not isinstance(section, str) or section not in _SECTIONS:
        raise SaltInvocationError("Unsupported IIS delegation section")
    return {"section": section, "location": d_config.location_path(location)}


def read(selection):
    return _validate_policy(backend.run(_READ, selection))


def inventory(location):
    sections = sorted(_SECTIONS)
    rows = backend.run(_LIST, {"sections": sections, "location": d_config.location_path(location)})
    if not isinstance(rows, list) or len(rows) != len(sections):
        raise CommandExecutionError("Unexpected IIS delegation response")
    for section, row in zip(sections, rows):
        _validate_policy(row, section)
    return rows


def _validate_policy(data, section=None):
    keys = {"override_mode", "effective", "locked"}
    if section is not None:
        keys.add("section")
    if (not isinstance(data, dict) or data.keys() != keys or data.get("section") != section
            or data["override_mode"] not in (*_MODES, "Inherit")
            or data["effective"] not in _MODES or type(data["locked"]) is not bool):
        raise CommandExecutionError("Unexpected IIS delegation response")
    return data


def apply(section, override_mode, location, test):
    backend.check_test(test)
    selection = target(section, location)
    new = mode(override_mode)
    with backend.locked():
        current = read(selection)
        old = current["effective"]
        if old == new:
            return {"changes": {}}
        if current["locked"]:
            raise CommandExecutionError("Cannot override a locked IIS section")
        if not test:
            payload = dict(selection, current=current, mode=new)
            if backend.run(_WRITE, payload) is not True:
                raise CommandExecutionError("Delegation commit not confirmed")
            after = read(selection)
            if after["effective"] != new or after["override_mode"] != new:
                raise CommandExecutionError("Delegation verification failed")
        return {"changes": {"effective": {"old": old, "new": new}}}