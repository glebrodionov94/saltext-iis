"""Manage IIS vdir settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_vdir"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, site, application, path=None, settings=None):
    """Ensure a non-root virtual directory. Preview drift in test mode; skip matches.
    Specify path to override the state ID.

    .. code-block:: yaml

        lab-content:
          iis_vdir.present:
            - site: Lab
            - application: /shop
            - path: /assets
            - settings: {physical_path: C:/Lab/content}
    """
    return _backend.state(
        name, __opts__, __salt__["iis_vdir.set"],
        path=name if path is None else path, site=site, application=application,
        settings=settings,
    )


def absent(name, site, application, path=None):
    """Remove a non-root virtual directory; preview in test mode, no-op if absent.

    .. code-block:: yaml

        remove-lab-content:
          iis_vdir.absent:
            - site: Lab
            - application: /shop
            - path: /assets
    """
    return _backend.state(
        name, __opts__, __salt__["iis_vdir.remove"],
        path=name if path is None else path, site=site, application=application,
    )
