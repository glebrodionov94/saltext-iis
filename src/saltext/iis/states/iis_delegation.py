"""Reconcile feature delegation at an AppHost scope."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_delegation"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, section, override_mode, location=None):
    """Manage effective delegation without pinning inherited matches.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-configured:
          iis_delegation.configured:
            - section: system.webServer/directoryBrowse
            - override_mode: Deny
            - location: Default Web Site
    """
    return _backend.state(
        name, __opts__, __salt__["iis_delegation.set"],
        section=section,
        override_mode=override_mode,
        location=location,
    )
