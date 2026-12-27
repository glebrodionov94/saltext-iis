"""Validate file mappings and select one exact AppHost extension."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, e_collection as collection

_FIND = collection.SCOPE + """
$entry = $null
foreach ($item in $items) {
    if ($item['fileExtension'] -ieq $p.extension) {
        if ($null -ne $entry) { throw 'Duplicate mapping' }
        $entry = $item
    }
}
"""
_READ = _FIND + """
if ($null -ne $entry) {
    @{extension=$entry['fileExtension']; mime_type=$entry['mimeType']}
} else { $null }
"""
_WRITE = _FIND + """
if (($null -eq $entry) -ne ($null -eq $p.before)) { throw 'Mapping changed' }
if ($null -ne $entry -and $entry['mimeType'] -cne $p.before.mime_type) {
    throw 'Mapping changed'
}
if ($null -eq $p.mime_type) {
    $items.Remove($entry)
} elseif ($null -eq $entry) {
    $entry = $items.CreateElement('mimeMap')
    $entry['fileExtension'] = $p.extension
    $entry['mimeType'] = $p.mime_type
    [void]$items.Add($entry)
} else {
    $entry['mimeType'] = $p.mime_type
}
$sm.CommitChanges()
$true
"""


def target(extension, site):
    if not re.fullmatch(r"\.[a-zA-Z0-9_+-]+(?:\.[a-zA-Z0-9_+-]+)*", collection.text(extension, "extension")):
        raise SaltInvocationError("Expected a dotted file extension")
    return {"extension": extension, "site": collection.scope(site), "section": "system.webServer/staticContent"}


def mapping(extension, mime_type):
    token = r"[A-Za-z0-9][A-Za-z0-9!#$&^_.+-]{0,126}"
    if not re.fullmatch(token + "/" + token, collection.text(mime_type, "mime_type")):
        raise SaltInvocationError("Expected a MIME type and subtype")
    return {"extension": extension, "mime_type": mime_type}


def read(payload):
    row = backend.run(_READ, payload)
    if row is not None and not (
        isinstance(row, dict) and isinstance(row.get("extension"), str)
        and row["extension"].lower() == payload["extension"].lower()
        and isinstance(row.get("mime_type"), str) and row["mime_type"]
    ):
        raise CommandExecutionError("Invalid IIS mapping")
    return row


def plan(row, desired):
    return collection.diff(row, desired, ("extension", "mime_type"))


def apply(payload, desired, test):
    return collection.reconcile(
        test, lambda: read(payload), lambda row: plan(row, desired),
        lambda before, changes: backend.run(
            _WRITE, dict(payload, before=before, mime_type=desired and desired["mime_type"])
        ),
    )
