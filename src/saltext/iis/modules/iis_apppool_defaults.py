"""Manage server-wide IIS application pool defaults."""

from salt.exceptions import CommandExecutionError as _CommandExecutionError
from saltext.iis.utils import a_defaults as _defaults
from saltext.iis.utils import a_pool as _pool
from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_apppool_defaults"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get():
    """
    Return effective non-secret pool defaults under settings, with meta.view.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool_defaults.get
    """
    settings = _pool.nested(_backend.run(_defaults.READ, _pool.query(None)))
    return {"settings": settings, "meta": {"view": "effective"}}


def test(settings):
    """
    Return whether all requested defaults match. Supply a nonempty mapping.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool_defaults.test settings='{"managed_runtime_version":"v4.0"}'
    """
    wanted = _defaults.desired(settings)
    return not _pool.diff(get()["settings"], wanted)


def set_(settings, test=False):
    """
    Return confirmed default changes or a read-only plan with test=True.
    Omitted settings are preserved. Changes can affect all inheriting pools.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool_defaults.set settings='{"managed_runtime_version":"v4.0"}' test=True
    """
    _backend.check_test(test)
    wanted = _defaults.desired(settings)
    with _backend.locked():
        changes = _pool.diff(get()["settings"], wanted)
        if changes and not test:
            result = _backend.run(_defaults.WRITE, _pool.payload(None, changes, wanted))
            if not _pool.confirmed(result) or _pool.diff(get()["settings"], wanted):
                raise _CommandExecutionError("IIS pool defaults verification failed")
        return _backend.outcome(_pool.settings_changes(changes), test)
