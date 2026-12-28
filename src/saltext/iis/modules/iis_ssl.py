"""Site-level SSL and client certificate requirements, not certificate assignments."""

from salt.exceptions import CommandExecutionError as _Error
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import c_ssl as _resource

__virtualname__ = "iis_ssl"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_():
    """
    Return local SSL access overrides across sites, or [] if none exist.
    Inherited sites are omitted. An explicit zero has an empty bindings list.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.list
    """
    return _resource.inventory()


def get(site):
    """
    Return local access flags or None when inherited, not the effective policy.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.get site=Demo
    """
    return _resource.project(site, _resource.read(site))


def test(site, bindings):
    """
    Return whether a local override matches the complete flag set.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.test site=Demo bindings='[Ssl]'
    """
    wanted = _resource.encode(bindings)
    current = _resource.read(site)
    return current["local"] and current["value"] == wanted

_WRITE = _resource.READ + r"""
if ($locked -or $local -ne $p.local -or $value -ne $p.value) { throw 'Access policy changed or locked' }
if ($null -eq $p.desired) {
    $section.RevertToParent()
} else {
    $section.SetAttributeValue('sslFlags', [int]$p.desired)
}
$sm.CommitChanges()
$true
"""


def _change(site, desired, test):
    _backend.check_test(test)
    with _backend.locked():
        data = _resource.read(site)
        old = data["value"] if data["local"] else None
        if old == desired:
            return {"changes": {}}
        if data["locked"]:
            raise _Error("SSL access configuration is locked")
        if not test:
            if _backend.run(_WRITE, dict(data, site=site, desired=desired)) is not True:
                raise _Error("SSL access commit not confirmed")
            after = _resource.read(site)
            if (after["value"] if after["local"] else None) != desired:
                raise _Error("SSL access verification failed")
        return {"changes": {"bindings": {
            "old": None if old is None else _resource.decode(old),
            "new": None if desired is None else _resource.decode(desired),
        }}}


def set_(site, bindings, test=False):
    """
    Replace local SSL access requirements. Return flag changes or an empty diff.
    An empty list explicitly disables SSL requirements, overriding inheritance.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.set site=Demo bindings='[Ssl,SslNegotiateCert]' test=True
    """
    return _change(site, _resource.encode(bindings), test)


def remove(site, test=False):
    """
    Revert local access settings to inherited policy. Return changes or an empty diff.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.remove site=Demo test=True
    """
    return _change(site, None, test)
