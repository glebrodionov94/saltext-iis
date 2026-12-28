"""Manage application pool presence and explicit runtime policy."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_apppool"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, pool=None, settings=None, runtime_state=None):
    """
    Ensure the named pool exists and matches requested settings. Use pool to
    override the Salt ID. Test mode only previews drift; matches are no-ops.
    Omit schedule to preserve it, or pass an empty list to clear it.

    .. code-block:: yaml

        Configure web pool:
          iis_apppool.present:
            - pool: Web
            - runtime_state: Started
            - settings:
                processModel:
                  idleTimeout: '00:20:00'
                recycling:
                  periodicRestart:
                    schedule: ['01:30', '13:30']
    """
    return _backend.state(
        name, __opts__, __salt__["iis_apppool.set"],
        name=name if pool is None else pool, settings=settings, state=runtime_state,
    )


def absent(name, pool=None):
    """
    Ensure an unreferenced pool is absent. Test mode previews removal; an
    already absent pool is a no-op. Server and site application defaults
    block removal. Use pool to override the Salt ID.

    .. code-block:: yaml

        Remove web pool:
          iis_apppool.absent:
            - pool: Web
    """
    return _backend.state(
        name, __opts__, __salt__["iis_apppool.remove"], name=name if pool is None else pool,
    )