"""Match IIS HTTPS bindings to HTTP.sys certificate registrations."""

import ipaddress
import re
import uuid

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import c_binding, contract

_NAMESPACE = uuid.UUID("ddb16146-33de-430c-aa08-1225bbbc16b2")
_STORES = {"my": "My", "webhosting": "WebHosting"}
# IIS binding bit -> HTTP_SERVICE_CONFIG_SSL_FLAG_* in Windows SDK http.h,
# netsh http add sslcert option. The two masks are NOT interchangeable.
_TLS = {
    4: (0x10, "disablehttp2"),
    8: (0x80, "disableocspstapling"),
    16: (0x20, "disablequic"),
    32: (0x40, "disabletls13"),
    64: (0x400, "disablelegacytls"),
}


def identity(row):
    # The marker prevents a Salt absent state adopting another application's
    # registration. It is not proof against concurrent administrators.
    key = repr((row["site"].lower(), c_binding.parts(row["binding"]), row["ssl_flags"]))
    return str(uuid.uuid5(_NAMESPACE, key))


def matches(row, reg):
    ip, port, host = c_binding.parts(row["binding"])
    if type(reg["port"]) is not int or not 1 <= reg["port"] <= 65535:
        raise CommandExecutionError("Malformed HTTP.sys port")
    if reg["port"] != port or row["ssl_flags"] & ~c_binding.SUPPORTED:
        return False
    if row["ssl_flags"] & c_binding.SNI:
        return bool(host) and reg["host_name"].lower() == host
    return (reg["host_name"] == "" and isinstance(reg["ip"], str)
            and str(ipaddress.ip_address(reg["ip"])) == ("0.0.0.0" if ip == "*" else ip))


def describe(row, reg):
    if not reg["store"] or not re.fullmatch(r"[a-fA-F0-9]{40}", reg["thumbprint"]):
        raise CommandExecutionError("Incomplete HTTP.sys registration")
    app_id = str(uuid.UUID(reg["app_id"]))
    return dict(row, thumbprint=reg["thumbprint"].upper(),
                store=_STORES.get(reg["store"].lower(), reg["store"]),
                managed=app_id == identity(row))


def _assignments(row, registrations):
    try:
        assignments = [describe(row, reg) for reg in registrations if matches(row, reg)]
        if len(assignments) > 1:
            raise CommandExecutionError("Ambiguous HTTP.sys registration")
        return assignments
    except (ValueError, KeyError, TypeError, AttributeError):
        raise CommandExecutionError("Malformed certificate inventory") from None


def inventory(site):
    data = c_binding.observe(site, True, read_only=True)
    return [project(assignment) for row in data["items"] if row["protocol"] == "https"
            and (site is None or site.lower() == row["site"].lower())
            for assignment in _assignments(row, data["ssl"])]


def lookup(selector):
    row, registrations = c_binding.lookup(selector, tls=True)
    if row is None:
        return None
    assignments = _assignments(row, registrations)
    return project(assignments[0]) if assignments else None


CHECK = r"""
$options = @($p.options)
if ($options.Count) {
    $netsh = Join-Path $env:SystemRoot 'System32\netsh.exe'
    $help = (& $netsh http add sslcert /?) -join "`n"
    if ($LASTEXITCODE -ne 0) { throw 'HTTP.sys capabilities unavailable' }
    foreach ($option in $options) {
        $optionName = $option.Split('=')[0]
        if ($help -notmatch ('\b' + $optionName + '\s*=')) { throw 'Unsupported HTTP.sys option' }
    }
}
$cert = Get-Item -LiteralPath ('Cert:\LocalMachine\' + $p.store + '\' + $p.thumbprint)
$valid = ($cert.HasPrivateKey -and $cert.Thumbprint -eq $p.thumbprint -and
          $cert.NotBefore -le [datetime]::Now -and $cert.NotAfter -gt [datetime]::Now)
"""


def project(row):
    return {**c_binding.identity(row),
            "settings": {"thumbprint": row["thumbprint"], "store": row["store"]},
            "meta": {"managed": row["managed"], "ssl_flags": row["ssl_flags"]}}


def certificate(settings):
    fields = contract.settings(settings, ("thumbprint", "store"), required=True)
    thumbprint = fields.get("thumbprint")
    store = fields.get("store", "My")
    if not isinstance(thumbprint, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", thumbprint):
        raise SaltInvocationError("settings.thumbprint requires 40 hexadecimal digits")
    if not isinstance(store, str) or store.lower() not in _STORES:
        raise SaltInvocationError("settings.store must be My or WebHosting")
    return {"thumbprint": thumbprint.upper(), "store": _STORES[store.lower()]}


def changes(row, cert, present):
    return {"identity": c_binding.identity(row), "exists": {"old": not present, "new": present},
            "settings": {key: {"old": None if present else value, "new": value if present else None}
                         for key, value in cert.items()}}


def inspect_endpoint(selector):
    address, number, name = c_binding.parts(selector["binding"])
    listener = f"[{address}]" if ":" in address else address
    target = {"target_port": number, "listener": name or listener}
    data = c_binding.observe(selector["site"], True, **target)
    row = c_binding.locate(data, selector)
    if not row:
        raise CommandExecutionError("A regular HTTPS or SNI binding is required")
    ip, port, host = c_binding.parts(row["binding"])
    c_binding.require_flags(data, row)
    policy = [option for bit, option in _TLS.items() if row["ssl_flags"] & bit]
    if row["ssl_flags"] & c_binding.SNI:
        key = f"hostnameport={host}:{port}"
    else:
        if ip == "*":
            ip = "0.0.0.0"
        elif ":" in ip:
            ip = f"[{ip}]"
        key = f"ipport={ip}:{port}"
    regs = c_binding.dedicated(data, row)
    current = None
    if regs:
        try:
            if len(regs) != 1 or not matches(row, regs[0]):
                raise CommandExecutionError("Shared or conflicting HTTP.sys registration")
            native = regs[0]["default_flags"]
            if type(native) is not int or native != sum(value for value, _ in policy):
                raise CommandExecutionError("HTTP.sys policy differs from IIS binding flags")
            current = describe(row, regs[0])
            if not current["managed"]:
                raise CommandExecutionError("Refusing a foreign HTTP.sys registration")
        except (ValueError, KeyError, TypeError, AttributeError):
            raise CommandExecutionError("Cannot establish HTTP.sys ownership") from None
    payload = {"site": row["site"], "key": key, "app_id": identity(row), "tls": True,
               "before": data, "options": [name + "=enable" for _, name in policy], **target}
    return row, current, payload
