"""Request-filtering entries with explicit ownership checks at write time."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract, d_config


_KEYS = {
    "headerLimits": ("header", r"[A-Za-z0-9][A-Za-z0-9_-]*"),
    "verbs": ("verb", r"[A-Za-z][A-Za-z0-9_-]*"),
    "hiddenSegments": ("segment", r"[A-Za-z0-9_.-]+"),
    "fileExtensions": ("fileExtension", r"\.[A-Za-z0-9_-]+"),
}

_ENTRIES = d_config.SECTION + r"""
$sectionName = 'system.webServer/security/requestFiltering'
$section = Resolve-Section $sectionName
function Get-Entries($owner) {
    if ($p.collection -eq 'headerLimits') { $owner = $owner.GetChildElement('requestLimits') }
    return ,$owner.GetChildElement($p.collection).GetCollection()
}
$items = Get-Entries $section
function Get-EntryRow($entry, $shadowed) {
    $local = $entry.IsLocallyStored -and !$shadowed
    $row = @{key=$entry.GetAttributeValue($p.attribute); local=$local}
    if ($p.collection -eq 'headerLimits') { $row.size_limit = $entry.GetAttributeValue('sizeLimit') }
    elseif ($p.collection -ne 'hiddenSegments') { $row.allowed = $entry.GetAttributeValue('allowed') }
    return $row
}
"""

_LIST = _ENTRIES + r"""
$parents = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
if ($null -ne $p.location) {
    $scope = ''
    foreach ($part in $p.location.Split('/')) {
        $parent = $cfg.GetSection($sectionName, $scope)
        $others = Get-Entries $parent
        foreach ($other in $others) { [void]$parents.Add($other.GetAttributeValue($p.attribute)) }
        $scope = ($scope + '/' + $part).TrimStart('/')
    }
}
,@(foreach ($entry in $items) {
    $shadowed = $parents.Contains($entry.GetAttributeValue($p.attribute))
    Get-EntryRow $entry $shadowed
})
"""

_LOOKUP = _ENTRIES + r"""
function Find-Entry($entries) {
    foreach ($candidate in $entries) {
        if ([string]::Equals($candidate.GetAttributeValue($p.attribute), $p.key,
                             [StringComparison]::OrdinalIgnoreCase)) { $candidate }
    }
}
$found = @(Find-Entry $items)
if ($found.Count -gt 1) { throw 'Ambiguous request-filtering key' }
# A clear/remove marker may hide a parent key even when there is no effective row.
# AppHost can also mark parent entries in the same file as locally stored.
$shadowed = $false
if ($null -ne $p.location) {
    $scope = ''
    foreach ($part in $p.location.Split('/')) {
        $parent = $cfg.GetSection($sectionName, $scope)
        $others = Get-Entries $parent
        if (@(Find-Entry $others).Count -ne 0) { $shadowed = $true; break }
        $scope = ($scope + '/' + $part).TrimStart('/')
    }
}
$row = $null
if ($found.Count -eq 1) {
    $entry = $found[0]
    $row = Get-EntryRow $entry $shadowed
}
"""

_READ = _LOOKUP + "\nif ($null -ne $row) { $row } elseif ($shadowed) { @{absent=$true;shadowed=$true} } else { @{absent=$true} }"
_WRITE = _LOOKUP + r"""
function Set-EntryValue($item) {
    if ($p.collection -eq 'headerLimits') {
        $item.SetAttributeValue('sizeLimit', [long][uint32]$p.new.size_limit)
    } elseif ($p.collection -ne 'hiddenSegments') {
        $item.SetAttributeValue('allowed', $p.new.allowed)
    }
}
if ($section.IsLocked) { throw 'Locked section' }
if ($null -eq $row) {
    if ($shadowed -or $null -ne $p.old -or $null -eq $p.new) { throw 'Entry changed' }
    $entry = $items.CreateElement('add')
    $entry.SetAttributeValue($p.attribute, $p.key)
    Set-EntryValue $entry
    [void]$items.Add($entry)
} else {
    if (!$row.local -or $null -eq $p.old -or $row.key -cne $p.old.key -or
        ($p.collection -eq 'headerLimits' -and $row.size_limit -ne $p.old.size_limit) -or
        ($p.collection -in 'verbs','fileExtensions' -and $row.allowed -ne $p.old.allowed)) {
        throw 'Entry inherited or changed'
    }
    if ($null -eq $p.new) { [void]$items.Remove($entry) }
    else { Set-EntryValue $entry }
}
$sm.CommitChanges()
$true
"""


def _scope(collection, location):
    if not isinstance(collection, str) or collection not in _KEYS:
        raise SaltInvocationError("Use verbs, hiddenSegments, fileExtensions or headerLimits")
    return {"collection": collection, "attribute": _KEYS[collection][0],
            "location": d_config.location_path(location)}


def _valid_key(collection, key):
    return isinstance(key, str) and key not in (".", "..") and re.fullmatch(_KEYS[collection][1], key)


def selector(collection, key, location):
    scope = _scope(collection, location)
    if not _valid_key(collection, key):
        raise SaltInvocationError("Invalid request-filtering key")
    return dict(scope, key=key)


def _valid_size(value):
    return type(value) is int and 0 <= value < 2**32


def desired(target, allowed, size_limit):
    row = {"key": target["key"], "local": True}
    if target["collection"] == "headerLimits":
        if allowed is not None or not _valid_size(size_limit):
            raise SaltInvocationError("headerLimits requires only an unsigned 32-bit settings.size_limit")
        row["size_limit"] = size_limit
    elif size_limit is not None:
        raise SaltInvocationError("settings.size_limit is only valid for headerLimits")
    elif target["collection"] == "hiddenSegments":
        if allowed is not None:
            raise SaltInvocationError("hiddenSegments does not support settings.allowed")
    elif type(allowed) is bool:
        row["allowed"] = allowed
    else:
        raise SaltInvocationError("settings.allowed must be a boolean")
    return row


def read(target, for_set=False):
    row = backend.run(_READ, target)
    if isinstance(row, dict) and len(row) == 1 and row.get("absent") is True:
        return None
    if (isinstance(row, dict) and row.keys() == {"absent", "shadowed"}
            and row["absent"] is True and row["shadowed"] is True and target["location"] is not None):
        if for_set:
            raise CommandExecutionError("Cannot replace a masked parent entry")
        return None
    return _validate_row(target, row)


def inventory(collection, location):
    scope = _scope(collection, location)
    rows = backend.run(_LIST, scope)
    if not isinstance(rows, list):
        raise CommandExecutionError("Unexpected IIS collection response")
    seen = set()
    for row in rows:
        key = _validate_row(scope, row)["key"].lower()
        if key in seen:
            raise CommandExecutionError("Ambiguous request-filtering key")
        seen.add(key)
    return rows


def _validate_row(target, row):
    keys = {"key", "local"}
    if target["collection"] == "headerLimits":
        keys.add("size_limit")
    elif target["collection"] != "hiddenSegments":
        keys.add("allowed")
    if (not isinstance(row, dict) or row.keys() != keys
            or not _valid_key(target["collection"], row["key"])
            or ("key" in target and row["key"].lower() != target["key"].lower())
            or not _valid_size(row.get("size_limit", 0))
            or type(row["local"]) is not bool or type(row.get("allowed", False)) is not bool):
        raise CommandExecutionError("Unexpected IIS collection response")
    return row


def matches(old, new):
    if old is None or new is None:
        return old is new
    return all(old.get(k) == new[k] for k in ("allowed", "size_limit") if k in new)


def apply(target, new, test):
    backend.check_test(test)
    with backend.locked():
        old = read(target, for_set=new is not None)
        if matches(old, new):
            return {"changes": {}}
        if old is not None:
            if not old["local"]:
                raise CommandExecutionError("Cannot modify an inherited or shadowed entry")
            if new is not None:
                new = dict(new, key=old["key"])
        elif new is not None and target["collection"] != "hiddenSegments":
            required = "size_limit" if target["collection"] == "headerLimits" else "allowed"
            if required not in new:
                raise SaltInvocationError(f"Creation requires settings.{required}")
        delta = {"old": old, "new": new}
        if not test:
            if backend.run(_WRITE, {**target, **delta}) is not True:
                raise CommandExecutionError("Collection commit not confirmed")
            if read(target) != new:
                raise CommandExecutionError("Collection verification failed")
        return {"changes": {"entry": delta}}


def requested(target, settings):
    fields = contract.settings(settings, ("allowed", "size_limit"))
    if not fields:
        return {"key": target["key"], "local": True}
    return desired(target, fields.get("allowed"), fields.get("size_limit"))


def project(collection, scope, row):
    if row is None:
        return None
    return {
        "collection": collection, "scope": scope, "key": row["key"],
        "settings": {k: row[k] for k in ("allowed", "size_limit") if k in row},
        "meta": {"view": "effective", "local": row["local"]},
    }


def changes(target, scope, delta):
    if not delta:
        return {}
    old, new = delta["entry"]["old"], delta["entry"]["new"]
    result = {"identity": {"collection": target["collection"], "scope": scope,
                           "key": (old or new)["key"]}}
    if old is None or new is None:
        result["exists"] = {"old": old is not None, "new": new is not None}
    if new and target["collection"] != "hiddenSegments":
        result["settings"] = {
            key: {"old": (old or {}).get(key), "new": new[key]}
            for key in ("allowed", "size_limit") if key in new
        }
    return result
