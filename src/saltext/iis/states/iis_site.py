"""Manage IIS site settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_site"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(
    name, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None,
    site_id=None, server_auto_start=None, binding=None, site=None,
):
    """Ensure the site configuration, previewing drift in test mode and skipping matches.
    Specify site to override the state ID. Binding applies only on creation.

    .. code-block:: yaml

        local-demo:
          iis_site.present:
            - site: Lab
            - physical_path: C:/Lab
            - binding: {ip: 127.0.0.1, port: 18080}
            - server_auto_start: false
    """
    return _backend.state(
        name, __opts__, __salt__["iis_site.set"],
        name=name if site is None else site,
        physical_path=physical_path,
        application_pool=application_pool,
        enabled_protocols=enabled_protocols,
        preload_enabled=preload_enabled,
        service_auto_start_enabled=service_auto_start_enabled,
        service_auto_start_provider=service_auto_start_provider,
        site_id=site_id,
        server_auto_start=server_auto_start,
        binding=binding,
    )


def absent(name, site=None):
    """Remove a site and child configuration; preview in test mode, no-op if absent.

    .. code-block:: yaml

        remove-lab:
          iis_site.absent:
            - site: Lab
    """
    return _backend.state(
        name, __opts__, __salt__["iis_site.remove"], name=name if site is None else site,
    )
