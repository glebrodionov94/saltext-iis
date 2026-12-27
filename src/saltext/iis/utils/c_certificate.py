"""Match IIS HTTPS bindings to HTTP.sys certificate registrations."""

import re
import uuid

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import c_binding

_NAMESPACE = uuid.UUID("ddb16146-33de-430c-aa08-1225bbbc16b2")
_STORES = {"my": "My", "webhosting": "WebHosting"}


def identity(row):
    # The marker prevents a Salt absent state adopting another application's
    # registration. It is not proof against concurrent administrators.
    key = repr((row["site"].lower(), c_binding.parts(row["binding"]), row["ssl_flags"]))
    return str(uuid.uuid5(_NAMESPACE, key))


def matches(row, reg):
    ip, port, host = c_binding.parts(row["binding"])
    if reg["port"] != port:
        return False
    if row["ssl_flags"] == 1:
        return bool(host) and reg["host_name"].lower() == host
    return (row["ssl_flags"] == 0 and not reg["host_name"]
            and reg["ip"].lower() == ("0.0.0.0" if ip == "*" else ip))


def describe(row, reg):
    if not reg["store"] or not re.fullmatch(r"[a-fA-F0-9]{40}", reg["thumbprint"]):
        raise CommandExecutionError("Incomplete HTTP.sys registration")
    app_id = str(uuid.UUID(reg["app_id"]))
    return dict(row, thumbprint=reg["thumbprint"].upper(),
                store=_STORES.get(reg["store"].lower(), reg["store"]),
                managed=app_id == identity(row))


def inventory(site):
    data = c_binding.observe(site, True)
    try:
        return [describe(row, reg) for row in data["items"] if row["protocol"] == "https"
                and (site is None or site.lower() == row["site"].lower())
                for reg in data["ssl"] if matches(row, reg)]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise CommandExecutionError("Malformed certificate inventory") from None

CHECK = r"""
$cert = Get-Item -LiteralPath ('Cert:\LocalMachine\' + $p.store + '\' + $p.thumbprint)
$valid = ($cert.HasPrivateKey -and $cert.Thumbprint -eq $p.thumbprint -and
          $cert.NotBefore -le [datetime]::Now -and $cert.NotAfter -gt [datetime]::Now)
"""


def certificate(thumbprint, store):
    if not isinstance(thumbprint, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", thumbprint):
        raise SaltInvocationError("Expected a 40-digit hexadecimal certificate thumbprint")
    if not isinstance(store, str) or store.lower() not in _STORES:
        raise SaltInvocationError("Use My or WebHosting")
    return {"thumbprint": thumbprint.upper(), "store": _STORES[store.lower()]}


def inspect_endpoint(selector):
    data = c_binding.observe(selector["site"], True)
    row = c_binding.locate(data, selector)
    if not row or row["ssl_flags"] not in (0, 1):
        raise CommandExecutionError("A regular HTTPS or SNI binding is required")
    ip, port, host = c_binding.parts(row["binding"])
    if row["ssl_flags"]:
        if not host:
            raise CommandExecutionError("Missing SNI host")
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
            current = describe(row, regs[0])
            if not current["managed"]:
                raise CommandExecutionError("Refusing a foreign HTTP.sys registration")
        except (ValueError, KeyError, TypeError, AttributeError):
            raise CommandExecutionError("Cannot establish HTTP.sys ownership") from None
    payload = {"site": row["site"], "key": key, "app_id": identity(row), "tls": True, "before": data}
    return row, current, payload