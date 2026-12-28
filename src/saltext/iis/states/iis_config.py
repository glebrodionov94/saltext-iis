"""Reconcile AppHost settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_config"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, section, attribute, value, location=None):
    """Manage one effective flag or request limit in bytes.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-configured:
          iis_config.configured:
            - section: system.webServer/directoryBrowse
            - attribute: enabled
            - value: false
    """
    return _backend.state(
        name, __opts__, __salt__["iis_config.set"],
        section=section,
        attribute=attribute,
        value=value,
        location=location,
    )


def batch_configured(name, settings, location=None):
    """Manage effective flags and unsigned 32-bit request limits.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-batch-configured:
          iis_config.batch_configured:
            - settings:
                system.webServer/security/requestFiltering:
                  allowDoubleEscaping: false
                  requestLimits.maxQueryString: 2048
    """
    return _backend.state(
        name, __opts__, __salt__["iis_config.set_many"],
        settings=settings,
        location=location,
    )
