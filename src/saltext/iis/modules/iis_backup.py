"""Manage named IIS configuration backups without restoring or restarting IIS."""

from salt.exceptions import CommandExecutionError as _Error
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import c_backup as _resource

__virtualname__ = "iis_backup"
__func_alias__ = {"list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_():
    """
    Return backup name and UTC creation time dictionaries, never file contents.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_backup.list
    """
    return _resource.inventory(_backend.run(_resource.READ + "@{items=$items}", {}))

_WRITE = _resource.READ + r"""
$found = @($items | Where-Object { $_.name -eq $p.name })
$path = Join-Path $root $p.name
if ($p.create) {
    if ($found.Count -or (Test-Path -LiteralPath $path)) { throw 'Backup path in use' }
    $null = Backup-WebConfiguration -Name $p.name -WarningAction Stop
} else {
    if ($found.Count -ne 1 -or $found[0].created_utc -cne $p.expected) { throw 'Backup changed' }
    foreach ($child in Get-ChildItem -LiteralPath $path -Force) {
        if ($child.PSIsContainer -or ($child.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected backup contents'
        }
    }
    $null = Remove-WebConfigurationBackup -Name $p.name -Confirm:$false -WarningAction Stop
    if (Test-Path -LiteralPath $path) { throw 'Backup path still present' }
}
$true
"""


def _change(name, present, test):
    _backend.check_test(test)
    _resource.validate(name)
    with _backend.locked():
        row = _resource.find(list_(), name)
        if bool(row) == present:
            return {"changes": {}}
        if row:
            name = row["name"]
            _resource.validate(name)
        if not test:
            payload = {"name": name, "create": present, "expected": row["created_utc"] if row else None}
            if _backend.run(_WRITE, payload) is not True:
                raise _Error("IIS backup operation not confirmed")
            if bool(_resource.find(list_(), name)) != present:
                raise _Error("IIS backup verification failed")
        return {"changes": {"backup": {"old": None if present else name, "new": name if present else None}}}


def create(name, test=False):
    """
    Create a named configuration backup. Return name changes; never overwrite.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_backup.create name=Demo-001 test=True
    """
    return _change(name, True, test)


def remove(name, test=False):
    """
    Delete a named manual backup. Return name changes, empty if absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_backup.remove name=Demo-001 test=True
    """
    return _change(name, False, test)
