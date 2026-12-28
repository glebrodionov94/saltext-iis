"""Manage IIS site settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_site"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, site=None, settings=None, site_id=None, initial_binding=None, runtime_state=None):
    """Ensure the site configuration, previewing drift in test mode and skipping matches.
    Specify site to override the state ID. Binding applies only on creation.
    Optional runtime_state (Started or Stopped) never triggers a restart. Omit it
    to leave current state unmanaged; server_auto_start controls startup policy.

    .. code-block:: yaml

        local-demo:
          iis_site.present:
            - site: Lab
            - settings:
                root_application: {physical_path: C:/Lab}
                server_auto_start: false
            - initial_binding: {protocol: http, ip_address: 127.0.0.1, port: 18080, host_header: ''}
            - runtime_state: Stopped
    """
    return _backend.state(
        name, __opts__, __salt__["iis_site.set"],
        site=name if site is None else site,
        settings=settings,
        site_id=site_id,
        initial_binding=initial_binding,
        runtime_state=runtime_state,
    )


def absent(name, site=None):
    """Remove a site and child configuration; preview in test mode, no-op if absent.
    Unbind certificates before removal. Shared HTTPS ports are refused.

    .. code-block:: yaml

        remove-lab:
          iis_site.absent:
            - site: Lab
    """
    return _backend.state(
        name, __opts__, __salt__["iis_site.remove"], site=name if site is None else site,
    )
