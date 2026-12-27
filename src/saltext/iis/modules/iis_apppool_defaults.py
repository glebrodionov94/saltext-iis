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
    Return a nested dictionary of non-secret application pool defaults.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool_defaults.get
    """
    return _pool.nested(_backend.run(_defaults.READ, _pool.query(None)))


def test(settings):
    """
    Return whether all requested defaults match. Supply a nonempty mapping.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool_defaults.test settings='{"managedRuntimeVersion":"v4.0"}'
    """
    wanted = _defaults.desired(settings)
    return not _pool.diff(get(), wanted)


def set_(settings, test=False):
    """
    Return confirmed default changes or a read-only plan with test=True.
    Omitted settings are preserved. Changes can affect all inheriting pools.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool_defaults.set settings='{"managedRuntimeVersion":"v4.0"}' test=True
    """
    _backend.check_test(test)
    wanted = _defaults.desired(settings)
    with _backend.locked():
        changes = _pool.diff(get(), wanted)
        if changes and not test:
            result = _backend.run(_defaults.WRITE, _pool.payload(None, changes, wanted))
            if not _pool.confirmed(result) or _pool.diff(get(), wanted):
                raise _CommandExecutionError("IIS pool defaults verification failed")
        return {"changes": changes}