"""Reconcile AppHost settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_config"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, section, attribute, value, location=None):
    """Manage one effective boolean.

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
    """Manage a group of effective booleans.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-batch-configured:
          iis_config.batch_configured:
            - settings: {system.webServer/directoryBrowse: {enabled: false}}
    """
    return _backend.state(
        name, __opts__, __salt__["iis_config.set_many"],
        settings=settings,
        location=location,
    )
