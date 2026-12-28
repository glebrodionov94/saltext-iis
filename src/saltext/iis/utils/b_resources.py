"""Validation and verified changes for IIS sites and their children."""

import ntpath
import re

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend, contract


def text(value, field):
    if (not isinstance(value, str) or not value or value != value.strip()
            or not value.isprintable()):
        raise SaltInvocationError(f"Invalid {field}")
    return value


def identifier(value):
    if re.search(r'[\\/:*?"<>|]', text(value, "IIS name")) or value in (".", ".."):
        raise SaltInvocationError("Invalid IIS name")
    return value


def directory(value):
    path = text(value, "physical directory").replace("/", "\\")
    if path.startswith(("\\\\.\\", "\\\\?\\")):
        raise SaltInvocationError("Device paths are not supported")
    if (not re.match(r"^(?:[a-zA-Z]:|%[A-Za-z0-9_()]+%|\\\\[^\\:]+\\[^\\:]+)\\", path + "\\")
            or not ntpath.isabs(path) and not re.match(r"^%[^%]+%\\", path)
            or re.search(r'[*?"<>|:]', path[2:]) or ".." in path.split("\\")):
        raise SaltInvocationError("Specify an absolute Windows directory")
    parts = path.split("\\")
    if path.startswith("\\\\"):
        if parts[3].lower() in ("pipe", "ipc$", "mailslot"):
            raise SaltInvocationError("UNC paths must refer to a file share")
        parts = parts[2:]
    else:
        parts = parts[1:]
    for part in parts:
        stem = part.partition(".")[0].rstrip(" ").upper()
        if (part.endswith((".", " ")) or "%" in part
                or re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", stem)):
            raise SaltInvocationError("Ambiguous or reserved Windows path segment")
    return _normalize_directory(path)


def _normalize_directory(path):
    # normpath treats an unexpanded drive variable as a relative segment.
    if re.fullmatch(r"%[A-Za-z0-9_()]+%[\\/]+", path):
        return path.rstrip("\\/") + "\\"
    return ntpath.normpath(path)


def boolean(value):
    if not isinstance(value, bool):
        raise SaltInvocationError("Expected a boolean")
    return value


def options(validators, values, prefix="settings"):
    try:
        fields = contract.settings(values, validators)
    except SaltInvocationError as exc:
        raise SaltInvocationError(str(exc).replace("settings", prefix)) from None
    result = {}
    for key, value in fields.items():
        try:
            result[key] = validators[key](value)
        except SaltInvocationError as exc:
            raise SaltInvocationError(f"{prefix}.{key}: {exc}") from None
    return result


def path(value, root=False):
    if virtual_path(value, root=root) != value:
        raise SaltInvocationError("Specify an absolute IIS path starting with /")
    return value


def child_key(row):
    key = {"site": row["site"], "path": row["name"]}
    if "application" in row:
        key["application"] = row["application"]
    return key


def child(row, fields, parent):
    if row is None:
        return None
    if (not isinstance(row.get("name"), str) or not row["name"].startswith("/")
            or row["name"] == "/" or any(not isinstance(row.get(k), str)
            or row[k].lower() != v.lower() for k, v in parent.items())):
        raise CommandExecutionError("Unexpected IIS child identity")
    values = {k: row[k] for k in fields if k in row}
    return dict(child_key(row), settings=values, meta={"view": "effective"})


def diff(before, values):
    old = before or {}
    changes = {}
    for key, new in values.items():
        previous = old.get(key)
        if previous is not None and type(previous) is not type(new):
            raise CommandExecutionError("Unexpected IIS setting type")
        if key in ("physical_path", "log_directory", "trace_log_directory") and previous:
            if ntpath.normcase(_normalize_directory(previous)) == ntpath.normcase(new):
                continue
        if previous != new:
            changes[key] = {"old": previous, "new": new}
    return changes


def apply(identity, desired, read, script, test):
    """Plan under the same lock as the write and verify from a new manager."""
    backend.check_test(test)
    with backend.locked():
        before = read(**identity)
        changes, _ = apply_locked(identity, desired, read, script, test, before)
        result = {}
        if changes:
            if identity:
                result["identity"] = child_key(identity)
            if before is None:
                result["exists"] = {"old": False, "new": True}
            result["settings"] = changes
        return backend.outcome(result, test)


def apply_locked(identity, desired, read, script, test, before, **guards):
    """Use an existing locked snapshot; return the verified row for follow-up actions."""
    after = before
    creating = before is None
    values = desired.copy()
    if creating:
        if "physical_path" not in values:
            field = "settings.root_application.physical_path" if "binding" in values else "settings.physical_path"
            raise SaltInvocationError(f"Creation requires {field}")
        if "binding" in values and not values["binding"]:
            raise SaltInvocationError("Creation requires initial_binding (HTTP)")
    else:
        values.pop("binding", None)
        if "site_id" in values and before.get("site_id") != values["site_id"]:
            raise SaltInvocationError("Cannot reassign an existing site_id")
    changes = diff(before, values)
    if changes and not test:
        payload = dict(identity, create=creating, **guards,
                       values={key: item["new"] for key, item in changes.items()})
        if backend.run(script, payload) is not True:
            raise CommandExecutionError("IIS did not acknowledge the configuration change")
        after = read(**identity)
        binding = values.pop("binding", None)
        if after is None or diff(after, values):
            raise CommandExecutionError("IIS configuration verification failed")
        if binding:
            from saltext.iis.utils import b_site, endpoint

            observed = b_site.relations(after.get("bindings"))["bindings"]
            if {"endpoint": endpoint.project("http", binding)} not in observed:
                raise CommandExecutionError("Initial HTTP binding verification failed")
    return changes, after


def protocols(value):
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, (list, tuple)) or not value:
        raise SaltInvocationError("Specify one or more protocols")
    result = [text(item, "protocol").lower() for item in value]
    if (len(set(result)) != len(result) or
            set(result) - {"http", "https", "net.tcp", "net.pipe", "net.msmq", "msmq.formatname"}):
        raise SaltInvocationError("Duplicate or unsupported protocol")
    return result


def lookup(script, identity):
    row = backend.run(script, identity)
    if row is None:
        return None
    if not isinstance(row, dict) or any(
            not isinstance(row.get(key), str) or row[key].lower() != expected.lower()
            for key, expected in identity.items()):
        raise CommandExecutionError("Unexpected IIS resource identity")
    return row


def inventory(script, payload):
    result = backend.run(script, payload)
    if not isinstance(result, dict) or not isinstance(result.get("items"), list) or not all(
            isinstance(row, dict) for row in result["items"]):
        raise CommandExecutionError("Invalid IIS inventory result")
    return result["items"]


def _provider(value):
    # IIS reports an unset provider as an empty string, also used to clear it.
    if isinstance(value, str) and value == "":
        return ""
    return identifier(value)


APP_FIELDS = {
    "physical_path": directory,
    "application_pool": identifier,
    "enabled_protocols": protocols,
    "preload_enabled": boolean,
    "service_auto_start_enabled": boolean,
    "service_auto_start_provider": _provider,
}

APP_READ = """
        application_pool = $app.ApplicationPoolName
        enabled_protocols = @(([string]$settings['enabledProtocols']).ToLowerInvariant() -split ',')
        preload_enabled = $settings['preloadEnabled']
        service_auto_start_enabled = $settings['serviceAutoStartEnabled']
        service_auto_start_provider = $settings['serviceAutoStartProvider']
        physical_path = $app.VirtualDirectories['/'].PhysicalPath
"""

APP_WRITE = """
if ($keys -contains 'physical_path') {
    $app.VirtualDirectories['/'].PhysicalPath = $v.physical_path
}
if ($keys -contains 'application_pool') {
    if ($null -eq $sm.ApplicationPools[$v.application_pool]) { throw 'Missing pool' }
    $app.ApplicationPoolName = $v.application_pool
}
if ($keys -contains 'enabled_protocols') { $settings['enabledProtocols'] = $v.enabled_protocols -join ',' }
if ($keys -contains 'preload_enabled') { $settings['preloadEnabled'] = $v.preload_enabled }
if ($keys -contains 'service_auto_start_enabled') {
    $settings['serviceAutoStartEnabled'] = $v.service_auto_start_enabled
}
if ($keys -contains 'service_auto_start_provider') {
    $settings['serviceAutoStartProvider'] = $v.service_auto_start_provider
}
"""


def remove(identity, read, script, test):
    backend.check_test(test)
    with backend.locked():
        if read(**identity) is None:
            return backend.outcome({}, test)
        if not test:
            if backend.run(script, identity) is not True or read(**identity) is not None:
                raise CommandExecutionError("IIS removal could not be verified")
        return backend.outcome({"identity": child_key(identity),
                                "exists": {"old": True, "new": False}}, test)


def virtual_path(value, root=False):
    """Normalize an application-relative IIS path, never a filesystem path."""
    if root and value == "/":
        return value
    path = text(value, "IIS path")
    if path.startswith("/"):
        path = path[1:]
    for part in path.split("/"):
        if re.search(r"[#%]", identifier(part)) or part.endswith("."):
            raise SaltInvocationError("Invalid IIS path segment")
    return "/" + path
