"""Manage application pool presence and explicit runtime policy."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_apppool"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, application_pool=None, settings=None, runtime_state=None):
    """
    Ensure the named pool exists and matches requested settings. Use application_pool to
    override the Salt ID. Test mode only previews drift; matches are no-ops.
    Omit schedule to preserve it, or pass an empty list to clear it.

    .. code-block:: yaml

        Configure web pool:
          iis_apppool.present:
            - application_pool: Web
            - runtime_state: Started
            - settings:
                process_model:
                  idle_timeout: '00:20:00'
                recycling:
                  periodic_restart:
                    schedule: ['01:30', '13:30']
    """
    return _backend.state(
        name, __opts__, __salt__["iis_apppool.set"],
        application_pool=name if application_pool is None else application_pool,
        settings=settings, runtime_state=runtime_state,
    )


def absent(name, application_pool=None):
    """
    Ensure an unreferenced pool is absent. Test mode previews removal; an
    already absent pool is a no-op. Server and site application defaults
    block removal. Use application_pool to override the Salt ID.

    .. code-block:: yaml

        Remove web pool:
          iis_apppool.absent:
            - application_pool: Web
    """
    return _backend.state(
        name, __opts__, __salt__["iis_apppool.remove"],
        application_pool=name if application_pool is None else application_pool,
    )