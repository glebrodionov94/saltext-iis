"""Declare local IIS SSL access policy."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_ssl"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, site, bindings):
    """
    Replace local policy. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-ssl-present:
          iis_ssl.present:
            - site: Demo
            - bindings: [Ssl, SslNegotiateCert, SslRequireCert]
    """
    return _backend.state(name, __opts__, __salt__["iis_ssl.set"],
                          site=site, bindings=bindings)


def absent(name, site):
    """
    Restore inheritance. Preview reports pending changes; no-op returns success.

    .. code-block:: yaml

        demo-ssl-absent:
          iis_ssl.absent:
            - site: Demo
    """
    return _backend.state(name, __opts__, __salt__["iis_ssl.remove"],
                          site=site)
