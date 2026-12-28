"""Server-level IIS ISAPI/CGI restriction collection."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract, e_collection as collection

# A single local processor, never a command line or an environment expression.
_PATH = re.compile(
    r"[a-z]:\\(?!.*\.(?:dll|exe) )"
    r"(?:[\w+()~-][\w.+()~ -]*(?<![ .])\\)*"
    r"[\w+()~-][\w.+()~ -]*(?<![ .])\.(?:dll|exe)",
    re.ASCII | re.IGNORECASE,
)
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9]) *(?:\.|$)", re.I | re.ASCII)

_FIND = r"""
$section = $sm.GetApplicationHostConfiguration().GetSection('system.webServer/security/isapiCgiRestriction')
$items = $section.GetCollection()
$entry = $null
$rows = @(foreach ($item in $items) {
    $path = [string]$item['path']
    # MWA can expose literal IIS paths. Resolve only known system roots,
    # never interpolate arbitrary environment data into an inventory response.
    if ($path -match '^%(SystemRoot|windir|SystemDrive|ProgramFiles|ProgramFiles\(x86\))%(\\[^%]+)\z') {
        $path = [Environment]::GetEnvironmentVariable($Matches[1]) + $Matches[2]
    }
    if ($null -ne $p.path) {
        if (![string]::Equals($path, $p.path, [StringComparison]::OrdinalIgnoreCase)) { continue }
        if ($null -ne $entry) { throw 'Ambiguous restriction' }
        $entry = $item
    }
    @{
        path = $path
        allowed = $item['allowed']
        description = [string]$item['description']
        group_id = [string]$item['groupId']
    }
})
"""


def selector(path):
    if (not isinstance(path, str) or not _PATH.fullmatch(path)
            or any(_DEVICE.match(part) for part in path.split("\\")[1:])):
        raise SaltInvocationError("Expected an absolute local DLL or EXE path")
    return path


def settings(allowed, description, group_id):
    values = {}
    if allowed is not None:
        if type(allowed) is not bool:
            raise SaltInvocationError("settings.allowed must be a boolean")
        values["allowed"] = allowed
    for key, value in (("description", description), ("group_id", group_id)):
        if value is not None:
            values[key] = collection.text(value, f"settings.{key}") if value != "" else ""
    return values


def inventory(path=None):
    rows = backend.run(_FIND + "return ,$rows", {"path": path})
    if not isinstance(rows, list) or (path is not None and len(rows) > 1):
        raise CommandExecutionError("Unexpected IIS restriction collection")
    seen = set()
    for row in rows:
        if not (
            isinstance(row, dict) and row.keys() == {"path", "allowed", "description", "group_id"}
            and type(row["allowed"]) is bool
            and all(isinstance(row[k], str) for k in ("path", "description", "group_id"))
            and row["path"] and (path is None or row["path"].lower() == path.lower())
        ):
            raise CommandExecutionError("Unexpected IIS restriction")
        try:
            key = selector(row["path"]).lower()
        except SaltInvocationError:
            raise CommandExecutionError("Unsupported IIS restriction path") from None
        if key in seen:
            raise CommandExecutionError("Ambiguous IIS restriction path")
        seen.add(key)
    return rows


def read(path):
    rows = inventory(selector(path))
    return rows[0] if rows else None


_WRITE = """
if ($null -eq $p.before) {
    if ($null -ne $entry -or $p.remove) { throw 'Restriction changed' }
    $entry = $items.CreateElement('add')
    $entry['path'] = $p.path
} else {
    if ($null -eq $entry -or $rows[0].allowed -ne $p.before.allowed) { throw 'Restriction changed' }
    foreach ($key in 'path','description','group_id') {
        if (![string]::Equals($rows[0][$key], $p.before.$key, [StringComparison]::Ordinal)) {
            throw 'Restriction changed'
        }
    }
}
if ($p.remove) {
    [void]$items.Remove($entry)
} else {
    if ($null -ne $p.values.allowed) { $entry['allowed'] = $p.values.allowed }
    if ($null -ne $p.values.description) { $entry['description'] = $p.values.description }
    if ($null -ne $p.values.group_id) { $entry['groupId'] = $p.values.group_id }
    if ($null -eq $p.before) { [void]$items.Add($entry) }
}
$sm.CommitChanges()
return $true
"""


def apply(path, values, test, existing_only=False):
    backend.check_test(test)
    selector(path)
    with backend.locked():
        before = read(path)
        if existing_only and before is None:
            raise CommandExecutionError("IIS restriction does not exist")
        expected = None
        if values is not None:
            if before is None and "allowed" not in values:
                raise SaltInvocationError("New restrictions require explicit settings.allowed")
            expected = dict(before or {"path": path, "description": "", "group_id": ""}, **values)
        changes = collection.diff(before, expected)
        if changes and not test:
            payload = dict(path=path, before=before, values=values, remove=values is None)
            if backend.run(_FIND + _WRITE, payload) is not True:
                raise CommandExecutionError("IIS did not confirm the restriction change")
            if read(path) != expected:
                raise CommandExecutionError("IIS restriction readback differs after commit")
        return {"changes": changes}


def requested(values):
    fields = contract.settings(values, ("allowed", "description", "group_id"))
    return settings(fields.get("allowed"), fields.get("description"), fields.get("group_id"))


def project(row):
    if row is None:
        return None
    return {"path": row["path"], "settings": {k: row[k] for k in ("allowed", "description", "group_id")}}


def changes(path, delta):
    if not delta:
        return {}
    result = {"identity": {"path": path}}
    if "path" in delta:
        pair = delta["path"]
        result["identity"]["path"] = pair["old"] or pair["new"]
        result["exists"] = {"old": pair["old"] is not None, "new": pair["new"] is not None}
        if pair["new"] is None:
            return result
    result["settings"] = {k: change for k, change in delta.items() if k != "path"}
    return result
