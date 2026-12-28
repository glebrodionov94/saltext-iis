"""Declare individual IIS endpoints."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_binding"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "create")


def present(name, site, endpoint, settings=None):
    """
    Ensure a binding exists. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-binding-present:
          iis_binding.present:
            - site: Demo
            - endpoint: {protocol: http, ip_address: '*', port: 8080, host_header: ''}
    """
    return _backend.state(name, __opts__, __salt__["iis_binding.create"],
                          site=site, endpoint=endpoint, settings=settings)


def absent(name, site, endpoint):
    """
    Remove an unassigned binding. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-binding-absent:
          iis_binding.absent:
            - site: Demo
            - endpoint: {protocol: http, ip_address: '*', port: 8080, host_header: ''}
    """
    return _backend.state(name, __opts__, __salt__["iis_binding.remove"],
                          site=site, endpoint=endpoint)
