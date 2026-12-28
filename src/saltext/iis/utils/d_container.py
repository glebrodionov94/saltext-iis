"""Typed, non-secret site and application-pool projections."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import a_pool, backend, contract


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
    if container == "AppPools":
        a_pool.pool_name(name)
    elif not isinstance(name, str) or not re.fullmatch(r"[\w-](?:[\w .-]*[\w-])?", name):
        raise SaltInvocationError("Invalid IIS container name")
    if not isinstance(container, str) or container not in _FIELDS:
        raise SaltInvocationError("Use Sites or AppPools")
    if not isinstance(settings, dict if write else list) or not settings:
        raise SaltInvocationError("Use a non-empty fields list for get or mapping for set")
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


_NAMES = {
    "Sites": {
        "server_auto_start": "serverAutoStart",
        "limits.max_connections": "limits.maxConnections",
        "limits.max_bandwidth": "limits.maxBandwidth",
    },
    "AppPools": {
        "auto_start": "autoStart",
        "enable_32bit_app_on_win64": "enable32BitAppOnWin64",
        "managed_pipeline_mode": "managedPipelineMode",
        "start_mode": "startMode",
        "managed_runtime_version": "managedRuntimeVersion",
        "queue_length": "queueLength",
        "process_model.max_processes": "processModel.maxProcesses",
        "process_model.load_user_profile": "processModel.loadUserProfile",
        "process_model.pinging_enabled": "processModel.pingingEnabled",
    },
}


def names(container):
    if not isinstance(container, str) or container not in _NAMES:
        raise SaltInvocationError("Use Sites or AppPools")
    return _NAMES[container]


def selection(container, container_name, fields):
    schema = names(container)
    if fields is None:
        fields = list(schema)
    if not isinstance(fields, list) or not all(isinstance(k, str) and k in schema for k in fields):
        raise SaltInvocationError("Expected a list of supported field paths")
    return select(container_name, container, [schema[k] for k in fields])


def requested(container, settings):
    fields = names(container)
    values = contract.settings(settings, (k.split(".")[0] for k in fields), required=True)
    flat = {}
    for key, value in values.items():
        if key in fields:
            flat[key] = value
        else:
            children = [k.split(".")[1] for k in fields if k.startswith(key + ".")]
            for leaf, item in contract.settings(value, children).items():
                flat[f"{key}.{leaf}"] = item
    for path, value in flat.items():
        if not _valid(_FIELDS[container][fields[path]], value):
            raise SaltInvocationError(f"Invalid settings.{path}")
    return {fields[path]: value for path, value in flat.items()}


def project(container, data):
    result = {}
    for path, key in names(container).items():
        if key in data:
            parent, _, leaf = path.rpartition(".")
            branch = result.setdefault(parent, {}) if parent else result
            branch[leaf] = data[key]
    return result


def exists(container, container_name):
    first = next(iter(names(container)))
    return read(selection(container, container_name, [first])) is not None


def update(container, container_name, settings, test):
    backend.check_test(test)
    values = requested(container, settings)
    if not values:
        if not exists(container, container_name):
            raise CommandExecutionError("IIS container not found")
        return {}
    delta = apply(container_name, container, values, test)["changes"]
    if not delta:
        return {}
    return {"identity": {"container": container, "container_name": container_name},
            "settings": project(container, delta)}