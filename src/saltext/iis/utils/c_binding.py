"""HTTP endpoint observations and ownership checks shared with certificate management."""

import ipaddress
import re

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend

SNAPSHOT = r"""
$sites = @($sm.Sites | ForEach-Object { $_.Name })
$items = @(foreach ($s in $sm.Sites) {
    foreach ($b in $s.Bindings) {
        if ($b.Protocol -in 'http','https') {
            @{site=$s.Name; protocol=$b.Protocol; binding=$b.BindingInformation;
              ssl_flags=[int]$b.SslFlags}
        }
    }
})
$ssl = @()
if ($p.tls) {
    Import-Module WebAdministration -WarningAction Stop
    $ssl = @(foreach ($r in Get-ChildItem IIS:\SslBindings -WarningAction Stop) {
        if (!$r.Port) { throw 'Unknown HTTP.sys registration' }
        @{port=[int]$r.Port; ip=[string]$r.IPAddress; host_name=[string]$r.Host;
          thumbprint=[string]$r.Thumbprint; store=[string]$r.Store;
          app_id=[string]$r.ApplicationId}
    })
}
"""


def site_name(site):
    if not isinstance(site, str) or not site or site.strip() != site or not site.isprintable():
        raise SaltInvocationError("A literal site name is required")
    return site


def observe(site, tls):
    if site is not None:
        site_name(site)
    data = backend.run(SNAPSHOT + "@{items=$items; sites=$sites; ssl=$ssl}", {"tls": tls})
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in ("items", "sites", "ssl")):
        raise CommandExecutionError("Incomplete IIS binding inventory")
    try:
        names = [site_name(n).lower() for n in data["sites"]]
        for row in data["items"]:
            if (row["site"].lower() not in names or row["protocol"] not in ("http", "https")
                    or not isinstance(row["binding"], str) or type(row["ssl_flags"]) is not int):
                raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError, SaltInvocationError):
        raise CommandExecutionError("Invalid IIS binding inventory") from None
    if site is not None and names.count(site.lower()) != 1:
        raise CommandExecutionError("Expected exactly one IIS site")
    return data


def inventory(site):
    return [r for r in observe(site, False)["items"]
            if site is None or r["site"].lower() == site.lower()]

# Repeat the inventory in the process about to commit. Do not rely solely on
# the Salt mutex: foreign tools can also change IIS and HTTP.sys.
GUARD = SNAPSHOT + r"""
if ($sites -notcontains $p.site) { throw 'Site disappeared' }
foreach ($group in 'items','ssl') {
    $before = @($p.before.$group)
    $current = @(if ($group -eq 'items') { $items } else { $ssl })
    if ($before.Count -ne $current.Count) { throw 'Inventory changed' }
    for ($i=0; $i -lt $current.Count; $i++) {
        foreach ($key in $current[$i].Keys) {
            if ([string]$current[$i][$key] -cne [string]$before[$i].$key) {
                throw 'Inventory changed'
            }
        }
    }
}
"""


def endpoint(site, protocol, ip_address, port, host_header, ssl_flags=0):
    site_name(site)
    if protocol not in ("http", "https"):
        raise SaltInvocationError("protocol must be http or https")
    if port is None:
        port = 443 if protocol == "https" else 80
    if type(port) is not int or not 1 <= port <= 65535:
        raise SaltInvocationError("port must be an integer from 1 to 65535")
    if ip_address != "*":
        if not isinstance(ip_address, str) or "%" in ip_address:
            raise SaltInvocationError("Invalid IP address")
        try:
            addr = ipaddress.ip_address(ip_address)
        except ValueError:
            raise SaltInvocationError("Invalid IP address") from None
        if addr.is_unspecified:
            raise SaltInvocationError("Use * for an all-addresses binding")
        else:
            ip_address = f"[{addr}]" if addr.version == 6 else str(addr)
    if not isinstance(host_header, str) or len(host_header) > 253 or (host_header and not all(
            re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
            for label in host_header.split("."))):
        raise SaltInvocationError("Expected an ASCII DNS host header or an empty string")
    if type(ssl_flags) is not int or ssl_flags not in (0, 1) or (
            ssl_flags and (protocol != "https" or not host_header)):
        raise SaltInvocationError("Use 0, or 1 for HTTPS with an SNI host")
    return {"site": site, "protocol": protocol, "binding": f"{ip_address}:{port}:{host_header.lower()}",
            "ssl_flags": ssl_flags}


def parts(binding):
    ip, port, host = binding.rsplit(":", 2)
    if ip.startswith("[") and ip.endswith("]"):
        ip = ip[1:-1]
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise ValueError
    if ip != "*":
        addr = ipaddress.ip_address(ip)
        ip = str(addr)
    return ip, int(port), host.lower()


def locate(data, selector):
    try:
        matches = [r for r in data["items"] if r["protocol"] == selector["protocol"]
                   and parts(r["binding"]) == parts(selector["binding"])]
    except ValueError:
        raise CommandExecutionError("Malformed IIS endpoint") from None
    if len(matches) > 1 or (matches and matches[0]["site"].lower() != selector["site"].lower()):
        raise CommandExecutionError("Ambiguous endpoint or owned by another site")
    return matches[0] if matches else None


def dedicated(data, row, exclude=None):
    port = parts(row["binding"])[1]
    try:
        if any(other is not row and other is not exclude and parts(other["binding"])[1] == port for other in data["items"]):
            raise CommandExecutionError("HTTPS changes require a dedicated port")
        if any(type(s["port"]) is not int or not 1 <= s["port"] <= 65535 for s in data["ssl"]):
            raise ValueError
        return [s for s in data["ssl"] if s["port"] == port]
    except (ValueError, KeyError, TypeError):
        raise CommandExecutionError("Cannot establish port ownership") from None


def free(data, row, exclude=None):
    if row["protocol"] == "http":
        try:
            if any(type(r["port"]) is not int or r["port"] == parts(row["binding"])[1]
                   for r in data["ssl"]):
                raise CommandExecutionError("Port may be in use by HTTP.sys TLS")
            if any(r["protocol"] == "https" and parts(r["binding"])[1] == parts(row["binding"])[1]
                   for r in data["items"]):
                raise CommandExecutionError("Port already serves HTTPS")
        except (ValueError, KeyError, TypeError):
            raise CommandExecutionError("Malformed IIS endpoint") from None
    elif dedicated(data, row, exclude):
        raise CommandExecutionError("HTTP.sys registration exists; unbind separately first")


def selector(site, protocol, binding):
    if not isinstance(binding, str) or not re.fullmatch(
            r"(?:\*|[0-9.]+|\[[0-9a-fA-F.:]*:[0-9a-fA-F.:]*\]):[0-9]{1,5}:[^:]*", binding):
        raise SaltInvocationError("Expected IP:port:host binding information")
    try:
        return endpoint(site, protocol, *parts(binding))
    except (ValueError, AttributeError):
        raise SaltInvocationError("Expected IP:port:host binding information") from None