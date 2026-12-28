"""Safe structured configuration paths; no XPath, raw XML or credential fields."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract


# Restrict selection before accessing any IIS attributes, even for inventory.
FIELDS = {
    "system.webServer/directoryBrowse": {"enabled": bool},
    "system.webServer/defaultDocument": {"enabled": bool},
    "system.webServer/urlCompression": {"doStaticCompression": bool, "doDynamicCompression": bool, "dynamicCompressionBeforeCache": bool},
    "system.webServer/security/requestFiltering": {
        "allowDoubleEscaping": bool,
        "allowHighBitCharacters": bool,
        "requestLimits.maxAllowedContentLength": int,
        "requestLimits.maxUrl": int,
        "requestLimits.maxQueryString": int,
    },
    "system.webServer/security/authentication/anonymousAuthentication": {"enabled": bool},
    "system.webServer/security/authentication/basicAuthentication": {"enabled": bool},
    "system.webServer/security/authentication/windowsAuthentication": {"enabled": bool, "useKernelMode": bool},
    "system.webServer/httpProtocol": {"allowKeepAlive": bool},
    "system.webServer/httpErrors": {"allowAbsolutePathsWhenDelegated": bool},
}

SECTION = r"""
$cfg = $sm.GetApplicationHostConfiguration()
if ($null -ne $p.location) {
    $siteName = $p.location.Split('/')[0]
    $site = $sm.Sites[$siteName]
    if ($null -eq $site) { throw 'Site not found' }
    if ($p.location.Contains('/')) {
        $path = $p.location.Substring($siteName.Length)
        if ($null -eq $site.Applications[$path]) { throw 'Application not found' }
    }
}
function Resolve-Section([string]$section) {
    if ($null -eq $p.location) { return $cfg.GetSection($section) }
    return $cfg.GetSection($section, $p.location)
}
"""

_ATTRIBUTES = SECTION + r"""
function Resolve-Attribute($section, [string]$key) {
    $element = $section
    $parts = $key.Split('.')
    if ($parts.Length -eq 2) { $element = $section.GetChildElement($parts[0]) }
    $attr = $element.GetAttribute($parts[-1])
    if ($null -eq $attr -or $attr.IsProtected -or $attr.Schema.IsEncrypted) { throw 'Unsupported field' }
    if ($parts.Length -eq 2) {
        if ($attr.Schema.Type -ne 'uint') { throw 'Unexpected limit type' }
    } elseif ($attr.Value -isnot [bool]) { throw 'Unexpected flag type' }
    return $attr
}
"""

_READ = _ATTRIBUTES + r"""
$result = @{}
foreach ($group in $p.fields.PSObject.Properties) {
    $section = Resolve-Section $group.Name
    $values = @{}
    foreach ($key in $group.Value) {
        $attr = Resolve-Attribute $section $key
        $values[$key] = $attr.Value
    }
    $result[$group.Name] = $values
}
$result
"""

_WRITE = _ATTRIBUTES + r"""
foreach ($change in $p.changes) {
    $section = Resolve-Section $change.section
    $attr = Resolve-Attribute $section $change.key
    if ($section.IsLocked -or $attr.Value -ne $change.old) { throw 'Cannot change field' }
    if ($attr.Schema.Type -eq 'uint') { $attr.Value = [long][uint32]$change.new }
    else { $attr.Value = $change.new }
}
$sm.CommitChanges()
$true
"""


def location_path(location):
    if location is not None and (
        not isinstance(location, str)
        or any(not re.fullmatch(r"[\w-](?:[\w .-]*[\w-])?", part) for part in location.split("/"))
    ):
        raise SaltInvocationError("Use a site or site/application location, or omit for server scope")
    return location


def field(section, attribute):
    if (not isinstance(section, str) or not isinstance(attribute, str)
            or attribute not in FIELDS.get(section, {})):
        raise SaltInvocationError("Unsupported section or attribute")
    return section


def _valid(section, key, value):
    kind = FIELDS[section][key]
    return type(value) is kind and (kind is bool or 0 <= value < 2**32)


def validate(settings, write):
    if not isinstance(settings, dict) or not settings:
        raise SaltInvocationError("Expected a non-empty settings mapping" if write else "Expected a non-empty fields mapping")
    fields = {}
    for section, items in settings.items():
        if not isinstance(items, dict if write else list) or not items:
            raise SaltInvocationError("Expected non-empty attribute mapping for set or list for get")
        for key in items:
            field(section, key)
            if write and not _valid(section, key, items[key]):
                raise SaltInvocationError(f"settings.{section}.{key} requires a boolean flag or unsigned 32-bit request limit")
        if len(set(items)) != len(items):
            raise SaltInvocationError("Duplicate attributes")
        fields[section] = list(items)
    return fields


def read(fields, location):
    data = backend.run(_READ, {"fields": fields, "location": location_path(location)})
    if not isinstance(data, dict) or data.keys() != fields.keys() or any(
        not isinstance(data[k], dict) or data[k].keys() != set(keys)
        or any(not _valid(k, key, data[k][key]) for key in keys)
        for k, keys in fields.items()
    ):
        raise CommandExecutionError("Unexpected IIS configuration response")
    return data


def apply(settings, location, test):
    backend.check_test(test)
    fields = validate(settings, True)
    with backend.locked():
        current = read(fields, location)
        updates = []
        changes = {}
        for section, items in settings.items():
            for key, new in items.items():
                old = current[section][key]
                if old != new:
                    changes[f"{section}/{key}"] = {"old": old, "new": new}
                    updates.append({"section": section, "key": key, "old": old, "new": new})
        if changes and not test:
            if backend.run(_WRITE, {"changes": updates, "location": location}) is not True:
                raise CommandExecutionError("IIS configuration commit not confirmed")
            if read(fields, location) != settings:
                raise CommandExecutionError("IIS configuration verification failed")
        return {"changes": changes}


def apphost(scope):
    """Return the public scope and the guarded MWA location string."""
    scope = contract.scope(scope, application=True)
    location = scope.get("site")
    path = scope.get("application", "/")
    if path != "/":
        location += path
    return scope, location_path(location)


def batch_changes(scope, delta):
    if not delta:
        return {}
    changed = {}
    for path, pair in delta.items():
        section, attribute = path.rsplit("/", 1)
        changed.setdefault(section, {})[attribute] = pair
    return {"identity": {"scope": scope}, "settings": changed}