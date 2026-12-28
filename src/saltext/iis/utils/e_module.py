"""Reconcile a FastCGI handler and its argument-free server endpoint together."""

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, e_collection as collection, e_handler as handler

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
    $application = $endpoints.CreateElement('application')
    $application['fullPath'] = $processor
    [void]$endpoints.Add($application)
}
""" + handler.COMMIT

_KEYS = {"name": "name", "path": "script_processor", "request_path": "path",
         "verb": "verb", "module_type": "modules"}


def settings(name, path, request_path, verb, module_type):
    if module_type != "FastCgiModule":
        raise SaltInvocationError("Only FastCgiModule is supported")
    return dict(name=name, path=handler.processor(path),
                request_path=handler.option("path", request_path),
                verb=handler.verbs(verb).split(","), module_type=module_type)


def read(payload):
    result = backend.run(_READ, payload)
    if not (isinstance(result, dict) and "handler" in result
            and isinstance(result.get("endpoint_setup"), bool)):
        raise CommandExecutionError("Invalid IIS FastCGI response")
    row = handler.validate(result["handler"], payload)
    if row is not None and row["modules"] != "FastCgiModule":
        raise CommandExecutionError("Invalid or conflicting FastCGI handler")
    return result


def project(snapshot):
    row = snapshot["handler"]
    if row is None:
        return None
    result = {key: row[attr] for key, attr in _KEYS.items()}
    result["verb"] = [v.strip() for v in row["verb"].split(",")]
    result["endpoint_setup"] = snapshot["endpoint_setup"]
    return result


def inventory(site):
    payload = dict(handler.scope_payload(site), inventory=True)
    result = []
    for row in handler.inventory_rows(backend.run(_LIST, payload)):
        if "supported" in row:
            result.append(row)
            continue
        if type(row.get("endpoint_setup")) is not bool or row.get("modules") != "FastCgiModule":
            raise CommandExecutionError("Unexpected IIS FastCGI mapping")
        mapping = dict(row)
        found = mapping.pop("endpoint_setup")
        mapping = handler.validate(mapping, dict(payload, name=row["name"]))
        if "supported" in mapping:
            result.append(mapping)
        else:
            result.append(project(dict(handler=mapping, endpoint_setup=found)))
    return result


def plan(snapshot, desired):
    row = project(snapshot)
    if row:
        del row["endpoint_setup"]
    changes = collection.diff(row, desired, ("path", "request_path"))
    if desired:
        if row and sorted(map(str.upper, row["verb"])) == sorted(map(str.upper, desired["verb"])):
            changes.pop("verb", None)
        if not snapshot["endpoint_setup"]:
            changes["endpoint_setup"] = {"old": False, "new": True}
    return changes


def target(name, site, desired=None):
    return dict(handler.target(name, site), processor=desired and desired["path"])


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
        return handler.local_changes(snapshot["handler"], plan(snapshot, desired))

    return collection.reconcile(test, lambda: read(payload), checked_plan, write)
