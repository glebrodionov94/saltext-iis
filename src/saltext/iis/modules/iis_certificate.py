"""Assign installed machine certificates to dedicated IIS HTTPS endpoints."""

from salt.exceptions import CommandExecutionError as _Error
from saltext.iis.utils import c_binding as _binding
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import c_certificate as _resource

__virtualname__ = "iis_certificate"
__func_alias__ = {"list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site=None):
    """
    Return exact IIS to HTTP.sys matches, not private keys or certificate files.
    The managed marker denotes this extension's application ID, not exclusivity.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_certificate.list site=Demo
    """
    return _resource.inventory(site)


def get(site, ip_address="*", port=443, host_header=""):
    """
    Return the exact HTTPS certificate assignment as shown by ``list``, or
    None if the site, binding or matching registration is absent. Ambiguous
    matches raise an error. This does not read private keys or validate trust.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_certificate.get site=Demo port=8443 host_header=demo.example.org
    """
    selector = _binding.endpoint(site, "https", ip_address, port, host_header)
    return _resource.lookup(selector)


def test(site, thumbprint, store="My", ip_address="*", port=443, host_header=""):
    """
    Return True only for an exact HTTPS assignment with this thumbprint and
    store. Missing assignments return False. This does not check ownership,
    certificate validity or private keys.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_certificate.test site=Demo port=8443 thumbprint=ABCDEF0123456789ABCDEF0123456789ABCDEF01
    """
    cert = _resource.certificate(thumbprint, store)
    current = get(site, ip_address, port, host_header)
    return current is not None and all(current[key] == value for key, value in cert.items())


_ADD = _binding.GUARD + _resource.CHECK + r"""
if (!$valid) { throw 'Certificate unavailable or invalid' }
$netsh = Join-Path $env:SystemRoot 'System32\netsh.exe'
$key = $p.key
$hash = 'certhash=' + $p.thumbprint
$app = 'appid={' + $p.app_id + '}'
$store = 'certstorename=' + $p.store
$null = & $netsh http add sslcert $key $hash $app $store @options
if ($LASTEXITCODE -ne 0) { throw 'HTTP.sys refused the registration' }
$true
"""


def bind(site, thumbprint, store="My", ip_address="*", port=443, host_header="", test=False):
    """
    Register an installed LocalMachine certificate; return certificate changes.
    Requires an existing HTTPS binding on a dedicated, unreserved port.
    Uses the binding flags; never replaces a registration.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_certificate.bind site=Demo port=8443 thumbprint=ABCDEF0123456789ABCDEF0123456789ABCDEF01 test=True
    """
    _backend.check_test(test)
    cert = _resource.certificate(thumbprint, store)
    selector = _binding.endpoint(site, "https", ip_address, port, host_header)
    with _backend.locked():
        row, current, payload = _resource.inspect_endpoint(selector)
        wanted = dict(row, **cert, managed=True)
        if current and current != wanted:
            raise _Error("Unbind the previous certificate explicitly before rotation")
        if _backend.run(_resource.CHECK + "$valid", dict(cert, options=payload["options"])) is not True:
            raise _Error("Expected a currently valid machine certificate with a private key")
        if current:
            return {"changes": {}}
        if not test:
            if _backend.run(_ADD, dict(payload, **cert)) is not True:
                raise _Error("HTTP.sys did not confirm registration")
            if _resource.inspect_endpoint(selector)[1] != wanted:
                raise _Error("HTTP.sys registration verification failed")
        return {"changes": {"certificate": {"old": None, "new": wanted}}}

_DELETE = _binding.GUARD + r"""
$netsh = Join-Path $env:SystemRoot 'System32\netsh.exe'
$key = $p.key
# Check the exact native key too, without relying on localized field names.
$info = (& $netsh http show sslcert $key) -join "`n"
if ($LASTEXITCODE -ne 0 -or $info -notmatch [regex]::Escape($p.app_id) -or
    $info -notmatch [regex]::Escape($p.thumbprint)) { throw 'Registration changed' }
$null = & $netsh http delete sslcert $key
if ($LASTEXITCODE -ne 0) { throw 'HTTP.sys refused removal' }
$true
"""


def unbind(site, thumbprint, store="My", ip_address="*", port=443, host_header="", test=False):
    """
    Remove only an exact extension-owned assignment and return its changes.
    Keeps the HTTPS binding and certificate. Missing assignments are no-ops.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_certificate.unbind site=Demo port=8443 thumbprint=ABCDEF0123456789ABCDEF0123456789ABCDEF01 test=True
    """
    _backend.check_test(test)
    cert = _resource.certificate(thumbprint, store)
    selector = _binding.endpoint(site, "https", ip_address, port, host_header)
    with _backend.locked():
        row, current, payload = _resource.inspect_endpoint(selector)
        if not current:
            return {"changes": {}}
        if current != dict(row, **cert, managed=True):
            raise _Error("Certificate or store mismatch; refusing removal")
        if not test:
            if _backend.run(_DELETE, dict(payload, **cert)) is not True:
                raise _Error("HTTP.sys did not confirm removal")
            after, registration, _ = _resource.inspect_endpoint(selector)
            if after != row or registration:
                raise _Error("HTTP.sys removal verification failed")
        return {"changes": {"certificate": {"old": current, "new": None}}}
