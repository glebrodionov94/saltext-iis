"""Manage individual IIS HTTP and HTTPS endpoints, independently of certificates."""

from salt.exceptions import CommandExecutionError as _Error, SaltInvocationError as _Invalid
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import c_binding as _resource

__virtualname__ = "iis_binding"
__func_alias__ = {"list_": "list", "set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site=None):
    """
    Return HTTP(S) binding dictionaries for one site or all sites.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.list site=Demo
    """
    return _resource.inventory(site)


def get(site, endpoint):
    """
    Return one binding as shown by ``list``, or None if the site or binding
    is absent. Specify all four endpoint fields. The IP
    address ``*`` selects only the all-addresses binding. Ambiguity is an error.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.get site=Demo endpoint='{"protocol":"https","ip_address":"*","port":8443,"host_header":"demo.example.org"}'
    """
    selector = _resource.endpoint(site, endpoint)
    row, _ = _resource.lookup(selector, tls=False)
    return _resource.project(row) if row else None


def test(site, endpoint, settings=None):
    """
    Return True if this exact endpoint exists and any supplied SSL mask matches.
    Omit settings.ssl_flags to ignore the mask. Missing sites and endpoints return False.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.test site=Demo endpoint='{"protocol":"https","ip_address":"*","port":8443,"host_header":"demo.example.org"}' settings='{"ssl_flags":1}'
    """
    selector = _resource.endpoint(site, endpoint, settings)
    row, _ = _resource.lookup(selector, tls=False)
    return row is not None and (not settings or row["ssl_flags"] == selector["ssl_flags"])


_WRITE = _resource.GUARD + r"""
$bindings = $sm.Sites[$p.site].Bindings
if ($null -ne $p.old) {
    $found = @($bindings | Where-Object {
        [string]::Equals($_.Protocol, $p.old.protocol, [StringComparison]::OrdinalIgnoreCase) -and
        [string]::Equals($_.BindingInformation, $p.old.binding, [StringComparison]::Ordinal)
    })
    if ($found.Count -ne 1) { throw 'Expected a unique binding' }
    $row = $found[0]
    if ($null -eq $p.new) { $bindings.Remove($row, $true) }
    else { $row.BindingInformation = $p.new.binding }
} else {
    $row = $bindings.Add($p.new.binding, $p.new.protocol)
}
if ($null -ne $p.new -and $p.new.protocol -eq 'https') { $row.SslFlags = [int]$p.new.ssl_flags }
$sm.CommitChanges()
$true
"""


def _change(data, old, new, test, *, flags=False):
    if old == new:
        return _backend.outcome({}, test)
    if old:
        _resource.require_flags(data, old)
        _resource.free(data, old)
    if new:
        _resource.require_flags(data, new)
        destination = _resource.locate(data, new)
        if destination and destination is not old:
            raise _Error("Destination binding already exists")
        _resource.free(data, new, old)
    site = (old or new)["site"]
    if not test:
        payload = {"before": data, "tls": True, "site": site, "old": old, "new": new}
        if _backend.run(_WRITE, payload) is not True:
            raise _Error("IIS binding commit not confirmed")
        after = _resource.observe(site, True)
        actual = _resource.locate(after, new) if new else None
        if new and (not actual or actual["ssl_flags"] != new["ssl_flags"]):
            raise _Error("IIS binding verification failed")
        previous = _resource.locate(after, old) if old else None
        if previous and previous is not actual:
            raise _Error("Previous binding still present")
        if old and old["protocol"] == "https":
            _resource.free(after, old, actual)
        if actual:
            _resource.free(after, actual)
    return _backend.outcome(_resource.changes(old, new, flags=flags), test)


def create(site, endpoint, settings=None, test=False):
    """
    Ensure an endpoint exists. Return binding changes, empty on repeat.
    Omitted settings.ssl_flags defaults to zero on creation and preserves existing flags.
    HTTPS changes require a dedicated port without a certificate. Bit 1 is SNI;
    bits 4/8/16/32/64 disable HTTP/2, OCSP stapling, QUIC, TLS 1.3 over TCP
    or legacy TLS respectively, subject to installed IIS support.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.create site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":""}' test=True
    """
    _backend.check_test(test)
    row = _resource.endpoint(site, endpoint, settings)
    flags = bool(settings)
    with _backend.locked():
        data = _resource.observe(site, True)
        old = _resource.locate(data, row)
        if old:
            row = dict(old, ssl_flags=row["ssl_flags"]) if flags else old
        return _change(data, old, row, test, flags=flags)


def set_(site, endpoint, settings=None, test=False):
    """
    Ensure the exact endpoint as in ``create``. Return planned or verified
    changes, empty on repeat. Omitted settings.ssl_flags preserves existing flags.
    Use ``modify`` to move a binding; this operation never selects a source.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.set site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":""}' test=True
    """
    return create(site, endpoint, settings, test)


def modify(site, endpoint, new_endpoint, settings=None, test=False):
    """
    Move to a complete new_endpoint with the same protocol; return the diff.
    Omitted settings preserve flags. A moved source no longer exists on repeat.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.modify site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":""}' new_endpoint='{"protocol":"http","ip_address":"*","port":8081,"host_header":""}' test=True
    """
    _backend.check_test(test)
    source = _resource.endpoint(site, endpoint)
    row = _resource.endpoint(site, new_endpoint, settings, field="new_endpoint")
    if source["protocol"] != row["protocol"]:
        raise _Invalid("new_endpoint.protocol must match endpoint.protocol")
    with _backend.locked():
        data = _resource.observe(site, True)
        old = _resource.locate(data, source)
        if not old:
            raise _Error("Source binding not found")
        row["site"] = old["site"]
        if not settings:
            row["ssl_flags"] = old["ssl_flags"]
        if _resource.endpoint_key(row) == _resource.endpoint_key(old):
            row = dict(old, ssl_flags=row["ssl_flags"])
        return _change(data, old, row, test)


def remove(site, endpoint, test=False):
    """
    Remove only an unassigned endpoint. Return changes or an empty diff if absent.
    Even absent HTTPS endpoints require a clear port to rule out stale registrations.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_binding.remove site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":""}' test=True
    """
    _backend.check_test(test)
    row = _resource.endpoint(site, endpoint)
    with _backend.locked():
        data = _resource.observe(site, True)
        old = _resource.locate(data, row)
        if old is None and row["protocol"] == "https":
            _resource.free(data, row)
        return _change(data, old, None, test)