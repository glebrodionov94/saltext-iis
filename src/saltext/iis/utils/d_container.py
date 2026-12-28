"""Typed, non-secret site and application-pool projections."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend


_FIELDS = {
    "Sites": {
        "serverAutoStart": bool,
        "limits.maxConnections": range(0, 2**32),
        "limits.maxBandwidth": range(1024, 2**32),
    },
    "AppPools": {
        "autoStart": bool,
        "enable32BitAppOnWin64": bool,
        "managedPipelineMode": ("Integrated", "Classic"),
        "startMode": ("AlwaysRunning", "OnDemand"),
        "managedRuntimeVersion": ("", "v2.0", "v4.0"),
        "queueLength": range(10, 65536),
        "processModel.maxProcesses": range(0, 2**31),
        "processModel.loadUserProfile": bool,
        "processModel.pingingEnabled": bool,
    },
}

_SELECT = r"""
if ($p.container -eq 'Sites') { $obj = $sm.Sites[$p.name] }
else { $obj = $sm.ApplicationPools[$p.name] }
"""

_READ = _SELECT + r"""
if ($null -ne $obj) {
    $result = @{}
    foreach ($field in $p.fields) {
        $value = $obj
        foreach ($part in $field.Split('.')) { $value = $value.$part }
        if ($value -is [enum]) { $value = $value.ToString() }
        $result[$field] = $value
    }
    $result
} else { @{absent=$true} }
"""

_WRITE = _SELECT + r"""
if ($null -eq $obj) { throw 'Container missing' }
foreach ($change in $p.changes.PSObject.Properties) {
    $parts = $change.Name.Split('.')
    $parent = $obj
    if ($parts.Length -eq 2) { $child = $parts[0]; $parent = $obj.$child }
    $key = $parts[-1]
    $value = $parent.$key
    if ($value -is [enum]) { $value = $value.ToString() }
    if ($null -eq $value -or $value -cne $change.Value.old) { throw 'Container changed' }
    $parent.$key = $change.Value.new
}
$sm.CommitChanges()
$true
"""


def _valid(kind, value):
    if kind is bool:
        return type(value) is bool
    if isinstance(kind, range):
        return type(value) is int and value in kind
    return isinstance(value, str) and value in kind


def select(name, container, settings, write=False):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-](?:[\w .-]*[\w-])?", name):
        raise SaltInvocationError("Invalid IIS container name")
    if not isinstance(container, str) or container not in _FIELDS:
        raise SaltInvocationError("Use Sites or AppPools")
    if not isinstance(settings, dict if write else list) or not settings:
        raise SaltInvocationError("Use a non-empty settings list for get or mapping for set")
    schema = _FIELDS[container]
    for key in settings:
        if not isinstance(key, str) or key not in schema:
            raise SaltInvocationError("Unsupported IIS container setting")
        if write and not _valid(schema[key], settings[key]):
            raise SaltInvocationError("Invalid IIS container setting value")
    if len(set(settings)) != len(settings):
        raise SaltInvocationError("Duplicate IIS container setting")
    return {"container": container, "name": name, "fields": list(settings)}


def read(target):
    data = backend.run(_READ, target)
    if isinstance(data, dict) and len(data) == 1 and data.get("absent") is True:
        return None
    schema = _FIELDS[target["container"]]
    if (not isinstance(data, dict) or data.keys() != set(target["fields"])
            or not all(_valid(schema[k], v) for k, v in data.items())):
        raise CommandExecutionError("Unexpected IIS container response")
    return data


def apply(name, container, settings, test):
    backend.check_test(test)
    target = select(name, container, settings, write=True)
    with backend.locked():
        current = read(target)
        if current is None:
            raise CommandExecutionError("IIS container not found")
        changes = {
            key: {"old": current[key], "new": value}
            for key, value in settings.items() if current[key] != value
        }
        if changes and not test:
            if backend.run(_WRITE, dict(target, changes=changes)) is not True:
                raise CommandExecutionError("Container commit not confirmed")
            if read(target) != settings:
                raise CommandExecutionError("Container verification failed")
        return {"changes": changes}