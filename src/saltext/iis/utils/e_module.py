"""Reconcile a FastCGI handler and its argument-free server endpoint together."""

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract, e_collection as collection, e_handler as handler

_LIST = handler.SITE_SCOPE + """
$paths = $null
$rows = @(foreach ($entry in $items) {
    if ($entry['modules'] -cne 'FastCgiModule') { continue }
""" + handler.PROJECT_ROW + """
    if (!$row.ContainsKey('supported')) {
        if ($null -eq $paths) {
            $paths = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
            foreach ($endpoint in $config.GetSection('system.webServer/fastCgi').GetCollection()) {
                if (!$endpoint['arguments']) { [void]$paths.Add($endpoint['fullPath']) }
            }
        }
        $row.endpoint_setup = [bool]$row.script_processor -and $paths.Contains($row.script_processor)
    }
    $row
})
@{rows=$rows}
"""
_LOOKUP = handler.FIND + """
if ($null -ne $row -and $row.modules -cne 'FastCgiModule') {
    throw 'Handler name belongs to another module'
}
$processor = $p.processor
if (!$processor -and $null -ne $row) { $processor = $row.script_processor }
$found = $false
if ($processor) {
    $endpoints = $config.GetSection('system.webServer/fastCgi').GetCollection()
    foreach ($endpoint in $endpoints) {
        if ($endpoint['fullPath'] -ieq $processor -and !$endpoint['arguments']) {
            $found = $true
            break
        }
    }
}
"""
_READ = _LOOKUP + """
@{handler=$row; endpoint_setup=$found}
"""
_WRITE = _LOOKUP + """
if ($found -ne $p.found) { throw 'Endpoint changed' }
""" + handler.UPDATE + """
if (!$p.remove -and !$found) {
    if (!$p.processor) { throw 'Refusing implicit FastCGI registration' }
    $application = $endpoints.CreateElement('application')
    $application['fullPath'] = $processor
    [void]$endpoints.Add($application)
}
""" + handler.COMMIT

_KEYS = {"name": "name", "path": "script_processor", "request_path": "path",
         "verb": "verb", "module_type": "modules"}


def settings(name, values):
    fields = contract.settings(values, _KEYS.keys() - {"name"})
    if fields.get("module_type", "FastCgiModule") != "FastCgiModule":
        raise SaltInvocationError("Only FastCgiModule is supported for settings.module_type")
    result = dict(name=name, module_type="FastCgiModule")
    if "path" in fields:
        result["path"] = handler.option("script_processor", fields["path"], "path")
    if "request_path" in fields:
        result["request_path"] = handler.option("path", fields["request_path"], "request_path")
    if "verb" in fields:
        result["verb"] = handler.verbs(fields["verb"]).split(",")
    return result


def read(payload):
    result = backend.run(_READ, payload)
    if not (isinstance(result, dict) and "handler" in result
            and isinstance(result.get("endpoint_setup"), bool)):
        raise CommandExecutionError("Invalid IIS FastCGI response")
    row = handler.validate(result["handler"], payload, fastcgi=True)
    if row is not None and row["modules"] != "FastCgiModule":
        raise CommandExecutionError("Invalid or conflicting FastCGI handler")
    return result


def _attributes(snapshot):
    row = snapshot["handler"]
    if row is None:
        return None
    result = {key: row[attr] for key, attr in _KEYS.items()}
    result["verb"] = collection.tokens(row["verb"])
    return result


def project(snapshot, scope):
    row = snapshot["handler"]
    if row is None:
        return None
    identity = {"module": row["name"], "scope": scope}
    if "supported" in row:
        return collection.mapping(identity, row, None)
    values = _attributes(snapshot)
    del values["name"]
    result = collection.mapping(identity, row, values)
    result["relations"] = {"endpoint_setup": snapshot["endpoint_setup"]}
    return result


def inventory(scope):
    payload = dict(handler.scope_payload(contract.scope(scope)), inventory=True)
    result = []
    for row in handler.inventory_rows(backend.run(_LIST, payload)):
        if "supported" in row:
            result.append(project(dict(handler=row), payload["scope"]))
            continue
        if type(row.get("endpoint_setup")) is not bool or row.get("modules") != "FastCgiModule":
            raise CommandExecutionError("Unexpected IIS FastCGI mapping")
        mapping = dict(row)
        found = mapping.pop("endpoint_setup")
        mapping = handler.validate(mapping, dict(payload, name=row["name"]), fastcgi=True)
        result.append(project(dict(handler=mapping, endpoint_setup=found), payload["scope"]))
    return result


def plan(snapshot, desired):
    row = _attributes(snapshot)
    changes = collection.diff(row, desired, ("path", "request_path"))
    if desired:
        if row and "verb" in desired and sorted(map(str.upper, row["verb"])) == sorted(map(str.upper, desired["verb"])):
            changes.pop("verb", None)
        if not snapshot["endpoint_setup"]:
            changes["endpoint_setup"] = {"old": False, "new": True}
    return changes


def target(name, scope, desired=None):
    return dict(handler.target(name, contract.scope(scope)), processor=desired and desired.get("path"))


def apply(payload, desired, test):
    payload = dict(payload, ensure_present=desired is not None)

    def write(before, changes):
        values = {}
        if desired:
            for key, attr in _KEYS.items():
                if key in changes:
                    values[attr] = ",".join(desired[key]) if key == "verb" else desired[key]
        return backend.run(_WRITE, dict(
            payload, values=values, before=before["handler"],
            remove=desired is None, found=before["endpoint_setup"],
        ))

    def checked_plan(snapshot):
        if desired is not None:
            row = snapshot["handler"]
            if row is None and not {"path", "request_path", "verb"} <= desired.keys():
                raise SaltInvocationError("New mappings require settings.path, settings.request_path and settings.verb")
            if "path" not in desired and not snapshot["endpoint_setup"]:
                raise SaltInvocationError("Missing settings.path for FastCGI endpoint")
        return handler.local_changes(snapshot["handler"], plan(snapshot, desired))

    identity = {"module": payload["name"], "scope": payload["scope"]}
    return collection.reconcile(test, lambda: read(payload), checked_plan, write, identity)
