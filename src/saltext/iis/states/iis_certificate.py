"""Declare exact HTTP.sys certificate assignments."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_certificate"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "bind")


def present(name, site, thumbprint, store="My", ip_address="*", port=443, host_header=""):
    """
    Assign an installed certificate. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-certificate-present:
          iis_certificate.present:
            - site: Demo
            - thumbprint: "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
    """
    return _backend.state(name, __opts__, __salt__["iis_certificate.bind"],
                          site=site, thumbprint=thumbprint, store=store,
                          ip_address=ip_address, port=port, host_header=host_header)


def absent(name, site, thumbprint, store="My", ip_address="*", port=443, host_header=""):
    """
    Unbind only our assignment. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-certificate-absent:
          iis_certificate.absent:
            - site: Demo
            - thumbprint: "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
    """
    return _backend.state(name, __opts__, __salt__["iis_certificate.unbind"],
                          site=site, thumbprint=thumbprint, store=store,
                          ip_address=ip_address, port=port, host_header=host_header)
