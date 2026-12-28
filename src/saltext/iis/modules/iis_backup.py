"""Manage named IIS configuration backups and explicit server-wide restores."""

from salt.exceptions import CommandExecutionError as _Error, SaltInvocationError as _Invalid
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


def get(name):
    """
    Return the manual backup's name and created_utc, or None if absent.
    Names follow the create rules and match case-insensitively. This reads
    directory metadata only and does not verify that a backup can be restored.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_backup.get name=Demo-001
    """
    _resource.validate(name)
    return _resource.find(list_(), name)


def _lookup(name):
    data = _backend.run(_resource.TARGET + "@{items=$items; safe=$safe}", {"name": name})
    if not isinstance(data, dict) or data.get("safe") is not True:
        raise _Error("Incomplete IIS backup or backup path collision")
    return _resource.find(_resource.inventory(data), name)


_WRITE = _resource.TARGET + r"""
if (!$safe) { throw 'Unexpected backup directory' }
if ($p.create) {
    if ($found.Count -or (Test-Path -LiteralPath $path)) { throw 'Backup path in use' }
    $null = Backup-WebConfiguration -Name $p.name -WarningAction Stop
} else {
    if ($found.Count -ne 1 -or $found[0].created_utc -cne $p.expected) { throw 'Backup changed' }
    $null = Remove-WebConfigurationBackup -Name $p.name -Confirm:$false -WarningAction Stop
    if (Test-Path -LiteralPath $path) { throw 'Backup path still present' }
}
$true
"""


def _change(name, present, test):
    _backend.check_test(test)
    _resource.validate(name)
    with _backend.locked():
        row = _lookup(name)
        if bool(row) == present:
            return _backend.outcome({}, test)
        if row:
            name = row["name"]
            _resource.validate(name)
        if not test:
            payload = {"name": name, "create": present, "expected": row["created_utc"] if row else None}
            if _backend.run(_WRITE, payload) is not True:
                raise _Error("IIS backup operation not confirmed")
            if bool(_lookup(name)) != present:
                raise _Error("IIS backup verification failed")
        return _backend.outcome({"identity": {"name": name},
                                 "exists": {"old": not present, "new": present}}, test)


def create(name, test=False):
    """
    Create a named configuration backup. Return existence changes; never overwrite.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_backup.create name=Demo-001 test=True
    """
    return _change(name, True, test)


def remove(name, test=False):
    """
    Delete a named manual backup. Return existence changes, empty if absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_backup.remove name=Demo-001 test=True
    """
    return _change(name, False, test)


_RESTORE = _resource.RECHECK + r"""
Restore-WebConfiguration -Name $found[0].name -Confirm:$false -WarningAction Stop -ErrorAction Stop
$true
"""


def restore(name, confirm=False, test=False):
    """
    Restore a manual IIS configuration backup server-wide. Return action changes.
    Preview validates without restoring. Apply requires confirm=True and may
    interrupt all sites. Every confirmed invocation repeats the operation.

    CLI Example:

    .. code-block:: bash

        salt 'web01' iis_backup.restore name=Demo-001 test=True
    """
    _backend.check_test(test)
    _resource.validate(name)
    if type(confirm) is not bool or (not test and not confirm):
        raise _Invalid("confirm must be boolean and True for server-wide IIS restore")
    target = _resource.snapshot(_backend.run(_resource.PREFLIGHT, {"name": name}), name)
    if not test:
        with _backend.locked():
            if _backend.run(_RESTORE, target) is not True:
                raise _Error("IIS restore not confirmed; inspect server before retrying")
            if _backend.run(_resource.VERIFY, target) is not True:
                raise _Error("IIS restore verification failed; inspect server before retrying")
    return _backend.outcome({"identity": {"name": target["name"]}, "action": "restore"}, test)
