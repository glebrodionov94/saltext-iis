"""Declare individual IIS endpoints."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_binding"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "create")


def present(name, site, protocol="http", ip_address="*", port=None, host_header="", ssl_flags=None):
    """
    Ensure a binding exists. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-binding-present:
          iis_binding.present:
            - site: Demo
            - port: 8080
    """
    return _backend.state(name, __opts__, __salt__["iis_binding.create"],
                          site=site, protocol=protocol, ip_address=ip_address, port=port,
                          host_header=host_header, ssl_flags=ssl_flags)


def absent(name, site, protocol="http", ip_address="*", port=None, host_header=""):
    """
    Remove an unassigned binding. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-binding-absent:
          iis_binding.absent:
            - site: Demo
            - port: 8080
    """
    return _backend.state(name, __opts__, __salt__["iis_binding.remove"],
                          site=site, protocol=protocol, ip_address=ip_address, port=port,
                          host_header=host_header)
