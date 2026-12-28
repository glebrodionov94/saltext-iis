"""Manage IIS application settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_application"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(
    name, site, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None, application=None,
):
    """Ensure a non-root application. Preview drift in test mode; skip matches.
    Specify application to override the state ID.

    .. code-block:: yaml

        lab-content:
          iis_application.present:
            - site: Lab
            - application: /shop
            - physical_path: C:/Lab/content
    """
    return _backend.state(
        name, __opts__, __salt__["iis_application.set"],
        name=name if application is None else application, site=site,
        physical_path=physical_path,
        application_pool=application_pool,
        enabled_protocols=enabled_protocols,
        preload_enabled=preload_enabled,
        service_auto_start_enabled=service_auto_start_enabled,
        service_auto_start_provider=service_auto_start_provider,
    )


def absent(name, site, application=None):
    """Remove a non-root application; preview in test mode, no-op if absent.

    .. code-block:: yaml

        remove-lab-content:
          iis_application.absent:
            - site: Lab
            - application: /shop
    """
    return _backend.state(
        name, __opts__, __salt__["iis_application.remove"],
        name=name if application is None else application, site=site,
    )
