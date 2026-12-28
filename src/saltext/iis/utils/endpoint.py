"""Canonical IIS HTTP(S) identities; HTTP.sys registration keys are separate."""

import ipaddress
import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

HTTP = ("http", "https")
_FIELDS = {"protocol", "ip_address", "port", "host_header"}
_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")


def protocol(value):
    """Normalize a native protocol token, including non-HTTP inventory rows."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]+", value):
        raise CommandExecutionError("Malformed IIS binding protocol")
    return value.lower()


def valid_host(host):
    # Validate before lowercasing: U+212A would otherwise become ASCII k.
    return isinstance(host, str) and len(host) <= 253 and (
        not host or all(_LABEL.fullmatch(label) for label in host.split(".")))


def _parts(ip, port, host, field):
    if type(port) is not int or not 1 <= port <= 65535:
        raise SaltInvocationError(f"{field}.port must be an integer from 1 to 65535")
    if not valid_host(host):
        raise SaltInvocationError(f"{field}.host_header requires an ASCII DNS name or an empty string")
    if ip != "*":
        if not isinstance(ip, str) or "%" in ip:
            raise SaltInvocationError(f"Invalid {field}.ip_address")
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            raise SaltInvocationError(f"Invalid {field}.ip_address") from None
        if address.is_unspecified:
            raise SaltInvocationError(f"Use * for an all-addresses {field}.ip_address")
        ip = str(address)
    return ip, port, host.lower()


def selector(value, field, allowed=HTTP):
    """Validate a complete public selector and format MWA binding information."""
    if not isinstance(value, dict) or value.keys() != _FIELDS:
        raise SaltInvocationError(f"{field} requires exactly protocol, ip_address, port and host_header")
    if value["protocol"] not in allowed:
        raise SaltInvocationError(f"Unsupported {field}.protocol")
    ip, port, host = _parts(value["ip_address"], value["port"], value["host_header"], field)
    address = f"[{ip}]" if ":" in ip else ip
    return f"{address}:{port}:{host}"


def parts(binding):
    """Parse native data without interpreting an unsupported identity as absence."""
    try:
        ip, port, host = binding.rsplit(":", 2)
        if ip.startswith("[") and ip.endswith("]") and ":" in ip:
            ip = ip[1:-1]
        if not re.fullmatch(r"[0-9]{1,5}", port):
            raise ValueError
        return _parts(ip, int(port), host, "endpoint")
    except (AttributeError, TypeError, ValueError, SaltInvocationError):
        raise CommandExecutionError("Malformed or unsupported IIS endpoint") from None


def project(scheme, binding):
    scheme = protocol(scheme)
    if scheme not in HTTP:
        raise CommandExecutionError("Unsupported IIS endpoint protocol")
    ip, port, host = parts(binding)
    return {"protocol": scheme, "ip_address": ip, "port": port, "host_header": host}


def key(endpoint):
    return (endpoint["protocol"], endpoint["ip_address"], endpoint["port"], endpoint["host_header"])
