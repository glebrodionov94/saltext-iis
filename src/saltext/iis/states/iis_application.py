"""Manage IIS application settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_application"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, site, path=None, settings=None):
    """Ensure a non-root application. Preview drift in test mode; skip matches.
    Specify path to override the state ID.

    .. code-block:: yaml

        lab-content:
          iis_application.present:
            - site: Lab
            - path: /shop
            - settings: {physical_path: C:/Lab/content}
    """
    return _backend.state(
        name, __opts__, __salt__["iis_application.set"],
        path=name if path is None else path, site=site,
        settings=settings,
    )


def absent(name, site, path=None):
    """Remove a non-root application; preview in test mode, no-op if absent.

    .. code-block:: yaml

        remove-lab-content:
          iis_application.absent:
            - site: Lab
            - path: /shop
    """
    return _backend.state(
        name, __opts__, __salt__["iis_application.remove"],
        path=name if path is None else path, site=site,
    )
