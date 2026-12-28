"""Site-level SSL and client certificate requirements, not certificate assignments."""

from salt.exceptions import CommandExecutionError as _Error, SaltInvocationError as _Invalid
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import c_ssl as _resource

__virtualname__ = "iis_ssl"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_():
    """
    Return local SSL access overrides across sites, or [] if none exist.
    Inherited sites are omitted. An explicit zero has an empty settings.access_flags list.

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
    return _resource.project(_resource.read(site, allow_missing=True))


def test(site, settings):
    """
    Return whether a local override matches the complete flag set.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.test site=Demo settings='{"access_flags":["Ssl"]}'
    """
    wanted = _resource.encode(settings)
    current = _resource.read(site, allow_missing=True)
    return current is not None and current["local"] and (wanted is None or current["value"] == wanted)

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


def _change(site, desired, test, *, remove=False):
    _backend.check_test(test)
    with _backend.locked():
        data = _resource.read(site)
        site = data["site"]
        old = data["value"] if data["local"] else None
        if desired is None and not remove:
            if old is None:
                raise _Invalid("settings.access_flags is required to create a local SSL policy")
            desired = old
        if old == desired:
            return _backend.outcome({}, test)
        if data["locked"]:
            raise _Error("SSL access configuration is locked")
        if not test:
            if _backend.run(_WRITE, dict(data, desired=desired)) is not True:
                raise _Error("SSL access commit not confirmed")
            after = _resource.read(site)
            if (after["value"] if after["local"] else None) != desired:
                raise _Error("SSL access verification failed")
        return _backend.outcome(_resource.changes(site, old, desired), test)


def set_(site, settings, test=False):
    """
    Replace local SSL access requirements. Return flag changes or an empty diff.
    An empty list explicitly disables SSL requirements, overriding inheritance.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.set site=Demo settings='{"access_flags":["Ssl","SslNegotiateCert"]}' test=True
    """
    return _change(site, _resource.encode(settings), test)


def remove(site, test=False):
    """
    Revert local access settings to inherited policy. Return changes or an empty diff.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_ssl.remove site=Demo test=True
    """
    return _change(site, None, test, remove=True)
