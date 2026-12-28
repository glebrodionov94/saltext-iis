"""Declare exact HTTP.sys certificate assignments."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_certificate"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "bind")


def present(name, site, endpoint, settings):
    """
    Assign an installed certificate. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-certificate-present:
          iis_certificate.present:
            - site: Demo
            - endpoint: {protocol: https, ip_address: '*', port: 8443, host_header: demo.example.org}
            - settings:
                thumbprint: "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
                store: My
    """
    return _backend.state(name, __opts__, __salt__["iis_certificate.bind"],
                          site=site, endpoint=endpoint, settings=settings)


def absent(name, site, endpoint, settings):
    """
    Unbind only our assignment. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-certificate-absent:
          iis_certificate.absent:
            - site: Demo
            - endpoint: {protocol: https, ip_address: '*', port: 8443, host_header: demo.example.org}
            - settings:
                thumbprint: "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
                store: My
    """
    return _backend.state(name, __opts__, __salt__["iis_certificate.unbind"],
                          site=site, endpoint=endpoint, settings=settings)
