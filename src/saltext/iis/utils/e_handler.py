"""AppHost handler mappings, including the shared FastCGI handler projection."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract, e_collection as collection, handler_scope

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

# Restrict options to ASCII in both engines: Python and .NET disagree on Unicode \w.
_TOKENS = r"[\w.+-]+(?: *, *[\w.+-]+)*"
_OPTIONS = {
    "path": r"[\w.*+~/\-]+",
    "verb": r"\*|[A-Za-z][A-Za-z0-9_-]*(?: *, *[A-Za-z][A-Za-z0-9_-]*)*",
    "modules": _TOKENS,
    "pre_condition": _TOKENS,
    "type": (r"[\w.+`-]+(?: *, *[\w.-]+(?: [\w.-]+)*"
             r"(?: *, *(?:Version=[0-9.]+|Culture=[\w-]+|PublicKeyToken=(?:[0-9a-f]{16}|null)))*)?"),
    "script_processor": (r"(?:[a-z]:|%[a-z0-9_]+%)\\(?!.*\.(?:exe|dll) )"
                         r"(?:[\w.+()~-]+(?: [\w.+()~-]+)*\\)*[\w.+()~-]+(?: [\w.+()~-]+)*\.(?:exe|dll)"),
}

SITE_SCOPE = collection.SCOPE + """
# IsLocallyStored is true even for AppHost entries inherited from the
# server into a location in the same file. Treat any root collision as
# inherited, including a possible explicit site override.
$parentNames = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
if ($null -ne $p.site) {
    if ($section.Schema.CollectionSchema.IsMergeAppend -ne $false) { throw 'Unexpected handler order' }
    foreach ($parent in $config.GetSection($p.section).GetCollection()) {
        [void]$parentNames.Add($parent['name'])
    }
}
"""
# Inventory discards the entire row before it can cross the PowerShell
# boundary if any option (notably scriptProcessor arguments) is unsupported.
PROJECT_ROW = """
    $row = @{}
    if ($null -ne $p.site) { $row._inherited = $parentNames.Contains($entry['name']) }
    foreach ($attribute in $p.attributes.PSObject.Properties) {
        $key = $attribute.Name
        $value = $entry[$attribute.Value]
        if ($p.inventory -and $null -eq $value) {
            $row = @{name=$entry['name']; supported=$false}
            break
        }
        $pattern = $p.options.$key
        if ($pattern -and $value -and ($value -cmatch '[^\\x00-\\x7f]' -or
            $value -notmatch ('^(?:' + $pattern + ')\\z'))) {
            if (!$p.inventory) { throw 'Unsupported handler option' }
            $row = @{name=$entry['name']; supported=$false}
            break
        }
        if ($key -in @('resource_type','require_access')) {
            $value = $p.enums.$key[[int]$value]
            if ($p.inventory -and $null -eq $value) {
                $row = @{name=$entry['name']; supported=$false}
                break
            }
        }
        $row[$key] = $value
    }
"""
_ROW = """
$entry = $null
foreach ($item in $items) {
    # With explicit clear, plan a new local entry, not an inherited edit.
    if ($p.clear_inherited -and $parentNames.Contains($item['name'])) { continue }
    if ([string]::Equals($item['name'], $p.name, [StringComparison]::Ordinal)) {
        if ($null -ne $entry) { throw 'Duplicate handler' }
        $entry = $item
    }
}
if (!$p.clear_inherited -and $p.ensure_present -and $null -eq $entry -and $parentNames.Contains($p.name)) {
    throw 'Refusing to shadow suppressed handler'
}
$row = $null
if ($null -ne $entry) {
""" + PROJECT_ROW + """
}
"""

FIND = SITE_SCOPE + _ROW
_APP_FIND = handler_scope.APPHOST + _ROW

_LIST = """
$rows = @(foreach ($entry in $items) {
""" + PROJECT_ROW + """
    $row
})
@{rows=$rows}
"""

UPDATE = """
if ($parentNames.Contains($p.name)) { throw 'Refusing inherited handler change' }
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
            # Site handlers merge before the parent block. Inserting in the
            # middle of that block makes MWA emit clear + copies of every mapping.
            if ($parentNames.Contains($candidate['name']) -or $candidate['name'] -ceq 'StaticFile') {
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


def target(name, scope, clear_inherited=None):
    return dict(scope_payload(scope, clear_inherited), name=collection.text(name, "handler"))


def scope_payload(scope, clear_inherited=None):
    canonical = handler_scope.scope(scope, clear_inherited)
    return dict(site=collection.scope(canonical.get("site")), scope=canonical,
                application=canonical.get("application"), configuration_scope=canonical["configuration_scope"],
                clear_inherited=clear_inherited is True, section="system.webServer/handlers",
                attributes=_ATTRIBUTES, enums=_ENUMS, options=_OPTIONS)


def verbs(value):
    if isinstance(value, list) and any(isinstance(v, str) and "," in v for v in value):
        raise SaltInvocationError("Invalid settings.verb")
    parts = value.split(",") if isinstance(value, str) else value
    if not isinstance(parts, (list, tuple)) or not parts:
        raise SaltInvocationError("Expected a list or comma-separated HTTP verbs in settings.verb")
    parts = [collection.text(v.strip() if isinstance(v, str) else v, "settings.verb") for v in parts]
    if parts != ["*"] and any(not re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", v) for v in parts):
        raise SaltInvocationError("Invalid settings.verb")
    if len(set(parts)) != len(parts):
        raise SaltInvocationError("Duplicate settings.verb")
    return ",".join(parts)


def option(key, value, field=None):
    label = f"settings.{field or key}"
    if not re.fullmatch(_OPTIONS[key], collection.text(value, label), re.ASCII | re.IGNORECASE):
        raise SaltInvocationError(f"Unsupported {label}")
    return value


def settings(name, values):
    result = {"name": name}
    for key, value in contract.settings(values, _ATTRIBUTES.keys() - {"name"}).items():
        if key == "verb":
            value = verbs(value)
        elif key == "modules":
            if isinstance(value, list):
                if not value or any(not isinstance(item, str) or "," in item for item in value):
                    raise SaltInvocationError("Invalid settings.modules")
                value = ",".join(value)
            value = ",".join(collection.tokens(option(key, value)))
        elif key == "allow_path_info":
            if not isinstance(value, bool):
                raise SaltInvocationError("Expected boolean settings.allow_path_info")
        elif key == "response_buffer_limit":
            if type(value) is not int or not 0 <= value <= 4294967295:
                raise SaltInvocationError("Expected unsigned 32-bit settings.response_buffer_limit")
        elif key in _ENUMS:
            if value not in _ENUMS[key]:
                raise SaltInvocationError(f"Invalid settings.{key}")
        elif value != "" or key not in ("type", "pre_condition", "script_processor"):
            option(key, value)
        result[key] = value
    return result


def validate(row, payload, *, fastcgi=False):
    fields = set(_ATTRIBUTES)
    if payload["site"] is not None:
        fields.add("_inherited")
    if row is not None and not (
        isinstance(row, dict) and row.keys() == fields and row["name"] == payload["name"]
        and isinstance(row.get("_inherited", False), bool)
        and isinstance(row["allow_path_info"], bool)
        and type(row["response_buffer_limit"]) is int
        and 0 <= row["response_buffer_limit"] <= 4294967295
        and all(isinstance(row[k], str) for k in _ATTRIBUTES if k not in (
            "allow_path_info", "response_buffer_limit"
        ))
    ):
        raise CommandExecutionError("Unexpected IIS handler")
    if row is None:
        return None
    try:
        # Enforce the input contract too: a regex alone misses empty lists
        # and duplicate verbs. Check raw verb syntax before trimming tokens.
        collection.text(row["name"], "handler")
        option("verb", row["verb"])
        settings(row["name"], {k: row[k] for k in _ATTRIBUTES if k != "name"})
        if fastcgi and not row["script_processor"]:
            raise SaltInvocationError("Missing FastCGI processor")
    except SaltInvocationError:
        if payload.get("inventory"):
            return {"name": row["name"], "supported": False}
        raise CommandExecutionError("Unsupported IIS handler option") from None
    return row


def read(payload):
    return observe(payload)["row"]


def _attributes(row):
    return None if row is None else {key: row[key] for key in _ATTRIBUTES}


def project(row, scope):
    if row is None:
        return None
    identity = {"handler": row["name"], "scope": scope}
    if "supported" in row:
        return collection.mapping(identity, row, None)
    values = _attributes(row)
    del values["name"]
    for key in ("verb", "modules"):
        values[key] = collection.tokens(values[key])
    return collection.mapping(identity, row, values)


def inventory_rows(snapshot):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("rows"), list):
        raise CommandExecutionError("Unexpected IIS handler inventory")
    seen = set()
    for row in snapshot["rows"]:
        name = row.get("name") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name or not name.isprintable() or name in seen:
            raise CommandExecutionError("Invalid or duplicate IIS handler name")
        seen.add(name)
        if "supported" in row and (row.keys() != {"name", "supported"} or row["supported"] is not False):
            raise CommandExecutionError("Unexpected IIS handler summary")
        yield row


def inventory(scope):
    payload = dict(scope_payload(scope), name=None, inventory=True)
    if payload["configuration_scope"] == "web_config":
        snapshot = handler_scope.web_inventory(payload)
    else:
        script = handler_scope.APPHOST if payload["application"] else SITE_SCOPE
        snapshot = backend.run(script + _LIST, payload)
    result = []
    for row in inventory_rows(snapshot):
        if "supported" not in row:
            row = validate(row, dict(payload, name=row["name"]))
        result.append(project(row, payload["scope"]))
    return result


def local_changes(row, changes):
    if changes and row and row.get("_inherited"):
        raise CommandExecutionError("Cannot change an inherited or shadowed IIS handler")
    return changes


def plan(row, desired):
    if row is None and desired is not None and not {"path", "verb"} <= desired.keys():
        raise SaltInvocationError("New handlers require settings.path and settings.verb")
    changes = collection.diff(_attributes(row), desired, ("script_processor",))
    if row and desired:
        for key in ("verb", "modules"):
            if key in changes and collection.tokens(row[key]) == collection.tokens(desired[key]):
                del changes[key]
    return changes


def observe(payload):
    if not payload.get("application"):
        row = backend.run(FIND + "$row", payload)
        return {"row": validate(row, payload), "cleared": False}
    if payload["configuration_scope"] == "web_config":
        snapshot = handler_scope.web_config(payload)
    else:
        snapshot = backend.run(_APP_FIND + "@{row=$row;cleared=$cleared;neighbors=$neighbors}", payload)
    if not (isinstance(snapshot, dict) and "row" in snapshot and type(snapshot.get("cleared")) is bool
            and isinstance(snapshot.get("neighbors"), list)
            and all(isinstance(name, str) for name in snapshot["neighbors"])):
        raise CommandExecutionError("Unexpected IIS handler snapshot")
    validate(snapshot["row"], payload)
    return snapshot


def _changes(payload, snapshot, desired):
    changes = plan(snapshot["row"], desired)
    if payload.get("clear_inherited") and not snapshot["cleared"]:
        changes["clear_inherited"] = {"old": False, "new": True}
    return changes


def matches(payload, desired):
    snapshot = observe(payload)
    return snapshot["row"] is not None and not _changes(payload, snapshot, desired)


def apply(payload, desired, test):
    payload = dict(payload, ensure_present=desired is not None)
    expected = {}

    def write(before, changes):
        if payload.get("application"):
            expected.update(neighbors=before["neighbors"], cleared=before["cleared"] or payload["clear_inherited"])
        values = {k: v["new"] for k, v in changes.items() if k in _ATTRIBUTES}
        if payload.get("configuration_scope") == "web_config":
            expected.update(root=before["root"], removals=before["removals"])
            return handler_scope.web_config(payload, before, None if desired is None else values)
        script = _APP_FIND + handler_scope.CLEAR if payload.get("application") else FIND
        return backend.run(script + UPDATE + COMMIT, dict(
            payload, before=before["row"], cleared=before["cleared"], neighbors=before.get("neighbors"),
            values=values, remove=desired is None,
        ))

    def checked_plan(snapshot):
        if any(snapshot[key] != value for key, value in expected.items()):
            raise CommandExecutionError("IIS changed handler inheritance or unrelated local handlers")
        return local_changes(snapshot["row"], _changes(payload, snapshot, desired))

    identity = {"handler": payload["name"], "scope": payload["scope"]}
    return collection.reconcile(test, lambda: observe(payload), checked_plan, write, identity)
