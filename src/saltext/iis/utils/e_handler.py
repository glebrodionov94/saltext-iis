"""AppHost handler mappings, including the shared FastCGI handler projection."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, e_collection as collection

_ATTRIBUTES = {
    "name": "name", "path": "path", "verb": "verb", "type": "type",
    "modules": "modules", "script_processor": "scriptProcessor",
    "pre_condition": "preCondition", "require_access": "requireAccess",
    "resource_type": "resourceType", "allow_path_info": "allowPathInfo",
    "response_buffer_limit": "responseBufferLimit",
}
_ENUMS = {
    "resource_type": ["File", "Directory", "Either", "Unspecified"],
    "require_access": ["None", "Read", "Write", "Script", "Execute"],
}

FIND = collection.SCOPE + """
$entry = $null
foreach ($item in $items) {
    if ([string]::Equals($item['name'], $p.name, [StringComparison]::Ordinal)) {
        if ($null -ne $entry) { throw 'Duplicate handler' }
        $entry = $item
    }
}
$row = $null
if ($null -ne $entry) {
    $row = @{}
    foreach ($attribute in $p.attributes.PSObject.Properties) {
        $key = $attribute.Name
        $value = $entry[$attribute.Value]
        if ($key -eq 'script_processor' -and $value -and
            $value -notmatch '^(?:[a-z]:|%[a-z0-9_]+%)\\\\[^|"<>?*]+\\.(exe|dll)$') {
            throw 'Cannot manage processor arguments'
        }
        if ($key -in @('resource_type','require_access')) {
            $value = $p.enums.$key[[int]$value]
        }
        $row[$key] = $value
    }
}
"""

UPDATE = """
if (($null -eq $row) -ne ($null -eq $p.before)) { throw 'Handler changed' }
if ($null -ne $row) {
    foreach ($key in $row.Keys) {
        if ($row[$key] -cne $p.before.$key) { throw 'Handler changed' }
    }
}
if ($p.remove) {
    $items.Remove($entry)
} else {
    $creating = $null -eq $entry
    if ($creating) { $entry = $items.CreateElement('add') }
    foreach ($field in $p.values.PSObject.Properties) {
        $key = $field.Name
        $value = $field.Value
        if ($key -in @('resource_type','require_access')) {
            $value = [array]::IndexOf($p.enums.$key, $value)
            if ($value -lt 0) { throw 'Invalid handler flag' }
        }
        if ($key -eq 'response_buffer_limit') { $value = [long]$value }
        $entry[$p.attributes.$key] = $value
    }
    if ($creating) {
        $index = $items.Count
        foreach ($candidate in $items) {
            if ($candidate['name'] -ceq 'StaticFile') {
                $index = $items.IndexOf($candidate)
                break
            }
        }
        [void]$items.AddAt($index, $entry)
    }
}
"""
COMMIT = """
$sm.CommitChanges()
$true
"""


def target(name, site):
    return dict(name=collection.text(name, "handler name"), site=collection.scope(site),
                section="system.webServer/handlers", attributes=_ATTRIBUTES, enums=_ENUMS)


def verbs(value):
    parts = value.split(",") if isinstance(value, str) else value
    if not isinstance(parts, (list, tuple)) or not parts:
        raise SaltInvocationError("Expected a list or comma-separated HTTP verbs")
    parts = [collection.text(v.strip() if isinstance(v, str) else v, "verb") for v in parts]
    if parts != ["*"] and any(not re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", v) for v in parts):
        raise SaltInvocationError("Invalid HTTP verb")
    if len(set(parts)) != len(parts):
        raise SaltInvocationError("Duplicate HTTP verb")
    return ",".join(parts)


def processor(value):
    if not re.fullmatch(r'(?i)(?:[a-z]:|%[a-z0-9_]+%)\\[^|"<>?*]+\.(exe|dll)', collection.text(value, "script_processor")):
        raise SaltInvocationError("Expected an absolute processor path without arguments")
    return value


def settings(name, path, verb, type_, modules, script_processor, pre_condition,
             require_access, resource_type, allow_path_info, response_buffer_limit):
    result = {"name": name}
    for key, value in zip(list(_ATTRIBUTES)[1:], (
        path, verb, type_, modules, script_processor, pre_condition, require_access,
        resource_type, allow_path_info, response_buffer_limit,
    )):
        if value is None:
            continue
        if key == "verb":
            value = verbs(value)
        elif key == "allow_path_info":
            if not isinstance(value, bool):
                raise SaltInvocationError("Expected boolean allow_path_info")
        elif key == "response_buffer_limit":
            if type(value) is not int or not 0 <= value <= 4294967295:
                raise SaltInvocationError("Expected unsigned 32-bit response_buffer_limit")
        elif key in _ENUMS:
            if value not in _ENUMS[key]:
                raise SaltInvocationError(f"Invalid {key}")
        elif key == "script_processor" and value != "":
            processor(value)
        elif value != "" or key not in ("type", "pre_condition", "script_processor"):
            collection.text(value, key)
        result[key] = value
    return result


def validate(row, payload):
    if row is not None and not (
        isinstance(row, dict) and row.keys() == _ATTRIBUTES.keys() and row["name"] == payload["name"]
        and isinstance(row["allow_path_info"], bool)
        and type(row["response_buffer_limit"]) is int
        and 0 <= row["response_buffer_limit"] <= 4294967295
        and all(row[k] in options for k, options in _ENUMS.items())
        and all(isinstance(row[k], str) for k in _ATTRIBUTES if k not in (
            "allow_path_info", "response_buffer_limit"
        ))
    ):
        raise CommandExecutionError("Unexpected IIS handler")
    return row


def read(payload):
    row = backend.run(FIND + "$row", payload)
    return validate(row, payload)


def plan(row, desired):
    if row is None and desired is not None and not {"path", "verb"} <= desired.keys():
        raise SaltInvocationError("New handlers require path and verb")
    return collection.diff(row, desired, ("script_processor",))


def apply(payload, desired, test):
    def write(before, changes):
        values = {k: v["new"] for k, v in changes.items()}
        return backend.run(FIND + UPDATE + COMMIT, dict(
            payload, before=before, values=values, remove=desired is None,
        ))

    return collection.reconcile(test, lambda: read(payload), lambda row: plan(row, desired), write)
