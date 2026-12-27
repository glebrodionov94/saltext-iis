"""Safe structured configuration paths; no XPath, raw XML or credential fields."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend


# Restrict selection before accessing any IIS attributes, even for inventory.
FIELDS = {
    "system.webServer/directoryBrowse": ("enabled",),
    "system.webServer/defaultDocument": ("enabled",),
    "system.webServer/urlCompression": ("doStaticCompression", "doDynamicCompression", "dynamicCompressionBeforeCache"),
    "system.webServer/security/requestFiltering": ("allowDoubleEscaping", "allowHighBitCharacters"),
    "system.webServer/security/authentication/anonymousAuthentication": ("enabled",),
    "system.webServer/security/authentication/basicAuthentication": ("enabled",),
    "system.webServer/security/authentication/windowsAuthentication": ("enabled", "useKernelMode"),
    "system.webServer/httpProtocol": ("allowKeepAlive",),
    "system.webServer/httpErrors": ("allowAbsolutePathsWhenDelegated",),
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

_READ = SECTION + r"""
$result = @{}
foreach ($group in $p.fields.PSObject.Properties) {
    $section = Resolve-Section $group.Name
    $values = @{}
    foreach ($key in $group.Value) {
        $attr = $section.GetAttribute($key)
        if ($null -eq $attr -or $attr.IsProtected -or $attr.Schema.IsEncrypted) { throw 'Unsupported field' }
        $values[$key] = $attr.Value
    }
    $result[$group.Name] = $values
}
$result
"""

_WRITE = SECTION + r"""
foreach ($change in $p.changes) {
    $section = Resolve-Section $change.section
    $attr = $section.GetAttribute($change.key)
    if ($section.IsLocked -or $attr.IsProtected -or $attr.Schema.IsEncrypted -or
        $attr.Value -isnot [bool] -or $attr.Value -ne $change.old) { throw 'Cannot change field' }
    $attr.Value = $change.new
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
    if not isinstance(section, str) or attribute not in FIELDS.get(section, ()):
        raise SaltInvocationError("Unsupported section or attribute")
    return section


def validate(settings, write):
    if not isinstance(settings, dict) or not settings:
        raise SaltInvocationError("Expected a non-empty settings mapping")
    fields = {}
    for section, items in settings.items():
        if not isinstance(items, dict if write else list) or not items:
            raise SaltInvocationError("Expected non-empty attribute mapping for set or list for get")
        for key in items:
            field(section, key)
            if write and type(items[key]) is not bool:
                raise SaltInvocationError("Expected a boolean setting")
        if len(set(items)) != len(items):
            raise SaltInvocationError("Duplicate attributes")
        fields[section] = list(items)
    return fields


def read(fields, location):
    data = backend.run(_READ, {"fields": fields, "location": location_path(location)})
    if not isinstance(data, dict) or data.keys() != fields.keys() or any(
        not isinstance(data[k], dict) or data[k].keys() != set(keys)
        or any(type(v) is not bool for v in data[k].values()) for k, keys in fields.items()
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
