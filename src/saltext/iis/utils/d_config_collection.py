"""Request-filtering entries with explicit ownership checks at write time."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, d_config


_KEYS = {
    "verbs": ("verb", r"[A-Za-z][A-Za-z0-9_-]*"),
    "hiddenSegments": ("segment", r"[A-Za-z0-9_.-]+"),
    "fileExtensions": ("fileExtension", r"\.[A-Za-z0-9_-]+"),
}

_LOOKUP = d_config.SECTION + r"""
$sectionName = 'system.webServer/security/requestFiltering'
$section = Resolve-Section $sectionName
$items = $section.GetChildElement($p.collection).GetCollection()
function Find-Entry($entries) {
    foreach ($candidate in $entries) {
        if ([string]::Equals($candidate.GetAttributeValue($p.attribute), $p.key,
                             [StringComparison]::OrdinalIgnoreCase)) { $candidate }
    }
}
$found = @(Find-Entry $items)
if ($found.Count -gt 1) { throw 'Ambiguous request-filtering key' }
$row = $null
if ($found.Count -eq 1) {
    $entry = $found[0]
    $local = $entry.IsLocallyStored
    # AppHost can mark a parent entry as locally stored in the same file.
    if ($null -ne $p.location) {
        $parts = $p.location.Split('/')
        $scope = ''
        foreach ($part in $parts) {
            $parent = $cfg.GetSection($sectionName, $scope)
            $others = $parent.GetChildElement($p.collection).GetCollection()
            if (@(Find-Entry $others).Count -ne 0) { $local = $false }
            $scope = ($scope + '/' + $part).TrimStart('/')
        }
    }
    $row = @{key=$entry.GetAttributeValue($p.attribute); local=$local}
    if ($p.collection -ne 'hiddenSegments') { $row.allowed = $entry.GetAttributeValue('allowed') }
}
"""

_READ = _LOOKUP + "\nif ($null -ne $row) { $row } else { @{absent=$true} }"
_WRITE = _LOOKUP + r"""
if ($section.IsLocked) { throw 'Locked section' }
if ($null -eq $row) {
    if ($null -ne $p.old -or $null -eq $p.new) { throw 'Entry changed' }
    $entry = $items.CreateElement('add')
    $entry.SetAttributeValue($p.attribute, $p.key)
    if ($p.collection -ne 'hiddenSegments') { $entry.SetAttributeValue('allowed', $p.new.allowed) }
    [void]$items.Add($entry)
} else {
    if (!$row.local -or $null -eq $p.old -or $row.key -cne $p.old.key -or
        ($p.collection -ne 'hiddenSegments' -and $row.allowed -ne $p.old.allowed)) {
        throw 'Entry inherited or changed'
    }
    if ($null -eq $p.new) { [void]$items.Remove($entry) }
    else { $entry.SetAttributeValue('allowed', $p.new.allowed) }
}
$sm.CommitChanges()
$true
"""


def selector(collection, key, location):
    if not isinstance(collection, str) or collection not in _KEYS:
        raise SaltInvocationError("Use verbs, hiddenSegments or fileExtensions")
    attr, pattern = _KEYS[collection]
    if not isinstance(key, str) or not re.fullmatch(pattern, key) or key in (".", ".."):
        raise SaltInvocationError("Invalid request-filtering key")
    return {"collection": collection, "key": key, "attribute": attr,
            "location": d_config.location_path(location)}


def desired(target, allowed):
    row = {"key": target["key"], "local": True}
    if target["collection"] == "hiddenSegments":
        if allowed is not None:
            raise SaltInvocationError("hiddenSegments takes only a key")
    elif type(allowed) is bool:
        row["allowed"] = allowed
    else:
        raise SaltInvocationError("Supply a boolean allowed flag")
    return row


def read(target):
    row = backend.run(_READ, target)
    if isinstance(row, dict) and len(row) == 1 and row.get("absent") is True:
        return None
    keys = {"key", "local"}
    if target["collection"] != "hiddenSegments":
        keys.add("allowed")
    if (not isinstance(row, dict) or row.keys() != keys or not isinstance(row["key"], str)
            or not row["key"].isascii() or row["key"].lower() != target["key"].lower()
            or type(row["local"]) is not bool or type(row.get("allowed", False)) is not bool):
        raise CommandExecutionError("Unexpected IIS collection response")
    return row


def matches(old, new):
    if old is None or new is None:
        return old is new
    return old.get("allowed") == new.get("allowed")


def apply(target, new, test):
    backend.check_test(test)
    with backend.locked():
        old = read(target)
        if matches(old, new):
            return {"changes": {}}
        if old is not None:
            if not old["local"]:
                raise CommandExecutionError("Cannot modify an inherited or shadowed entry")
            if new is not None:
                new = dict(new, key=old["key"])
        delta = {"old": old, "new": new}
        if not test:
            if backend.run(_WRITE, {**target, **delta}) is not True:
                raise CommandExecutionError("Collection commit not confirmed")
            if read(target) != new:
                raise CommandExecutionError("Collection verification failed")
        return {"changes": {"entry": delta}}