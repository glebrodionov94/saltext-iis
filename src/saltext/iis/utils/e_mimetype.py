"""Validate file mappings and select one exact AppHost extension."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract, e_collection as collection

_FIND = collection.SCOPE + """
$entry = $null
foreach ($item in $items) {
    if ($item['fileExtension'] -ieq $p.extension) {
        if ($null -ne $entry) { throw 'Duplicate mapping' }
        $entry = $item
    }
}
# AppHost location entries and inherited entries may both be IsLocallyStored.
# Block collisions on drift and recheck unconditionally at the write boundary.
if ($p.mutating -and $null -ne $p.site) {
    foreach ($parent in $config.GetSection($p.section).GetCollection()) {
        if ($parent['fileExtension'] -ieq $p.extension) {
            $effective = if ($null -ne $entry) { $entry['mimeType'] } else { $null }
            if ($p.writing -or $effective -ine $p.mime_type) { throw 'Server mapping is read only' }
        }
    }
}
"""
_ROW = "@{extension=$entry['fileExtension']; mime_type=$entry['mimeType']}"
_READ = _FIND + """
if ($null -ne $entry) {
    """ + _ROW + """
} else { $null }
"""
_LIST = collection.SCOPE + """
,@(foreach ($entry in $items) {
    """ + _ROW + """
})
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


_EXTENSION = re.compile(r"\.[a-zA-Z0-9_+-]+(?:\.[a-zA-Z0-9_+-]+)*")


def _scope(scope):
    canonical = contract.scope(scope)
    return {"site": collection.scope(canonical.get("site")), "scope": canonical,
            "section": "system.webServer/staticContent"}


def target(extension, scope):
    if not _EXTENSION.fullmatch(collection.text(extension, "extension")):
        raise SaltInvocationError("Expected a dotted file extension")
    return dict(_scope(scope), extension=extension)


_TOKEN = r"[A-Za-z0-9][A-Za-z0-9!#$&^_.+-]{0,126}"
_MIME = re.compile(_TOKEN + "/" + _TOKEN)


def mapping(extension, settings):
    fields = contract.settings(settings, {"mime_type"})
    if not fields:
        return {"extension": extension}
    mime_type = fields["mime_type"]
    if not _MIME.fullmatch(collection.text(mime_type, "settings.mime_type")):
        raise SaltInvocationError("Expected a type and subtype in settings.mime_type")
    return {"extension": extension, "mime_type": mime_type}


def _validate(row):
    if not (
        isinstance(row, dict) and row.keys() == {"extension", "mime_type"}
        and isinstance(row["extension"], str) and _EXTENSION.fullmatch(row["extension"])
        and isinstance(row["mime_type"], str) and _MIME.fullmatch(row["mime_type"])
    ):
        raise CommandExecutionError("Invalid IIS mapping")
    return row["extension"].lower()


def read(payload):
    row = backend.run(_READ, payload)
    if row is not None and _validate(row) != payload["extension"].lower():
        raise CommandExecutionError("Unexpected IIS mapping")
    return row


def project(row, scope):
    if row is None:
        return None
    return {"extension": row["extension"], "scope": scope, "settings": {"mime_type": row["mime_type"]},
            "meta": {"view": "effective"}}


def inventory(scope):
    payload = _scope(scope)
    rows = backend.run(_LIST, payload)
    if not isinstance(rows, list):
        raise CommandExecutionError("Invalid IIS mapping inventory")
    seen = set()
    for row in rows:
        key = _validate(row)
        if key in seen:
            raise CommandExecutionError("Duplicate IIS mapping")
        seen.add(key)
    return [project(row, payload["scope"]) for row in rows]


def plan(row, desired):
    return collection.diff(row, desired, ("extension", "mime_type"))


def apply(payload, desired, test):
    def checked_plan(row):
        if row is None and desired is not None and "mime_type" not in desired:
            raise SaltInvocationError("New mappings require settings.mime_type")
        return plan(row, desired)

    payload = dict(payload, mutating=desired is None or "mime_type" in desired,
                   mime_type=desired and desired.get("mime_type"))
    return collection.reconcile(
        test, lambda: read(payload), checked_plan,
        lambda before, changes: backend.run(
            _WRITE, dict(payload, before=before, writing=True)
        ),
        identity={"extension": payload["extension"], "scope": payload["scope"]},
    )
