"""HTTP endpoint observations and ownership checks shared with certificate management."""

import ipaddress
import re

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend

# IIS binding flags, not HTTP.sys DefaultFlags or access-section sslFlags.
# Central Certificate Store (2) requires a different ownership model.
SNI = 1
SUPPORTED = SNI | 4 | 8 | 16 | 32 | 64

SNAPSHOT = r"""
$shared = $sm.GetRedirectionConfiguration().GetSection('configurationRedirection').GetAttributeValue('enabled')
$flagType = [Microsoft.Web.Administration.Binding].GetProperty('SslFlags').PropertyType
$supported = 0
foreach ($flag in [enum]::GetValues($flagType)) { $supported = $supported -bor [int]$flag }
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
$certs = @()
if ($p.tls) {
    $certs = @(foreach ($s in $sm.Sites) {
        foreach ($b in $s.Bindings) {
            if ($b.Protocol -ne 'https' -or ([int]$b.SslFlags -band 2)) { continue }
            $bytes = $b.CertificateHash
            if ($bytes.Length) {
                @{port=[int]$b.EndPoint.Port; store=[string]$b.CertificateStoreName;
                  thumbprint=[BitConverter]::ToString($bytes).Replace('-', '')}
            }
        }
    })
    Import-Module WebAdministration -WarningAction Stop
    $ssl = @(foreach ($r in Get-ChildItem IIS:\SslBindings -WarningAction Stop) {
        if (!$r.Port) { throw 'Unknown HTTP.sys registration' }
        @{port=[int]$r.Port; ip=[string]$r.IPAddress; host_name=[string]$r.Host;
          thumbprint=[string]$r.Thumbprint; store=[string]$r.Store;
          app_id=[string]$r.ApplicationId; default_flags=$r.DefaultFlags}
    })
}
# URL ACLs and registered prefixes can belong to non-IIS consumers. Keep
# netsh's localized text (including paths and account names) in this process.
$exclusive = $false
if ($p.target_port) {
    $netsh = Join-Path $env:SystemRoot 'System32\netsh.exe'
    $reserved = @(& $netsh http show urlacl)
    if ($LASTEXITCODE -ne 0 -or !$reserved.Count) { throw 'URL reservations unavailable' }
    $active = @(& $netsh http show servicestate view=session verbose=yes)
    if ($LASTEXITCODE -ne 0 -or !$active.Count) { throw 'URL registrations unavailable' }
    $pattern = 'https?://(?:\[[^\]]+\]|[^\s:/]+):([0-9]+)/\S*'
    $expected = 'https://' + $p.listener + ':' + $p.target_port + '/'
    $exclusive = $true
    $seen = 0
    foreach ($kind in 'reserved','active') {
        $lines = if ($kind -eq 'reserved') { $reserved } else { $active }
        foreach ($line in $lines) {
            if ($line -notmatch 'https?://') { continue }
            if ($line -notmatch $pattern) { throw 'Unrecognized URL registration' }
            if ([int]$Matches[1] -ne $p.target_port) { continue }
            if ($kind -eq 'reserved' -or $Matches[0] -ne $expected -or
                $sm.Sites[$p.site].State -ne 'Started' -or $seen) { $exclusive = $false }
            $seen++
        }
    }
}
"""


def site_name(site):
    if not isinstance(site, str) or not site or site.strip() != site or not site.isprintable():
        raise SaltInvocationError("A literal site name is required")
    return site


def observe(site, tls, *, read_only=False, **target):
    if site is not None:
        site_name(site)
    data = backend.run(
        SNAPSHOT + "@{items=$items; sites=$sites; ssl=$ssl; certs=$certs; exclusive=$exclusive; "
        "supported_flags=$supported; shared=$shared}", dict(target, tls=tls, site=site))
    groups = ("items", "sites", "ssl", "certs")
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in groups):
        raise CommandExecutionError("Incomplete IIS binding inventory")
    if not read_only and data.get("shared") is not False:
        raise CommandExecutionError("Local IIS configuration is required")
    if target and data.get("exclusive") is not True:
        raise CommandExecutionError("Cannot establish exclusive HTTP.sys use of the port")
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
    return [r for r in observe(site, False, read_only=True)["items"]
            if site is None or r["site"].lower() == site.lower()]

# Repeat the inventory in the process about to commit. Do not rely solely on
# the Salt mutex: foreign tools can also change IIS and HTTP.sys.
GUARD = SNAPSHOT + r"""
if ($shared -ne $false) { throw 'Local IIS configuration required' }
if ($p.before.supported_flags -ne $supported) { throw 'IIS capabilities changed' }
if ($p.target_port -and !$exclusive) { throw 'Shared HTTP.sys port' }
if ($sites -notcontains $p.site) { throw 'Site disappeared' }
foreach ($group in 'items','ssl','certs') {
    $before = @($p.before.$group)
    $current = @(if ($group -eq 'items') { $items } elseif ($group -eq 'ssl') { $ssl } else { $certs })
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
    if type(ssl_flags) is not int or ssl_flags & ~SUPPORTED or (ssl_flags and protocol != "https"):
        raise SaltInvocationError("Unsupported HTTPS binding flags")
    if ssl_flags & SNI and not sni_host(host_header):
        raise SaltInvocationError("SNI requires a DNS host name")
    return {"site": site, "protocol": protocol, "binding": f"{ip_address}:{port}:{host_header.lower()}",
            "ssl_flags": ssl_flags}


def sni_host(host):
    return bool(host) and not re.fullmatch(r"[0-9.]+", host)


def require_flags(data, row):
    flags = row["ssl_flags"]
    available = data.get("supported_flags")
    if (type(available) is not int or available < 0 or flags & ~(available & SUPPORTED)
            or (flags and row["protocol"] != "https")):
        raise CommandExecutionError("Unsupported HTTPS binding flags on this server")
    if flags & SNI and not sni_host(row["binding"].rsplit(":", 1)[1]):
        raise CommandExecutionError("SNI requires a DNS host name")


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


def lookup(selector, *, tls):
    # Unlike mutation checks, a read must not claim endpoints on other sites.
    data = observe(None, tls, read_only=True)
    site = selector["site"].lower()
    if sum(name.lower() == site for name in data["sites"]) > 1:
        raise CommandExecutionError("Ambiguous IIS site")
    scoped = [row for row in data["items"] if row["site"].lower() == site]
    row = locate({"items": scoped}, selector)
    if row is not None:
        row = {key: row[key] for key in ("site", "protocol", "binding", "ssl_flags")}
    return row, data["ssl"]


def dedicated(data, row, exclude=None):
    port = parts(row["binding"])[1]
    try:
        if any(other is not row and other is not exclude and parts(other["binding"])[1] == port for other in data["items"]):
            raise CommandExecutionError("HTTPS changes require a dedicated port")
        for group in (data["ssl"], data["certs"]):
            if any(type(s["port"]) is not int or not 1 <= s["port"] <= 65535 for s in group):
                raise ValueError
        regs = [s for s in data["ssl"] if s["port"] == port]
        certs = [s for s in data["certs"] if s["port"] == port]
        if regs or certs:
            if (len(regs) != 1 or len(certs) != 1 or any(
                    certs[0][key].lower() != regs[0][key].lower() for key in ("thumbprint", "store"))):
                raise CommandExecutionError("Inconsistent IIS and HTTP.sys certificate inventory")
        return regs
    except (AttributeError, ValueError, KeyError, TypeError):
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
            r"(?:\*|[0-9.]+|\[[0-9a-fA-F.:]*:[0-9a-fA-F.:]*\]):[0-9]{1,5}:[a-zA-Z0-9.-]*", binding):
        raise SaltInvocationError("Expected IP:port:host binding information")
    try:
        return endpoint(site, protocol, *parts(binding))
    except (ValueError, AttributeError):
        raise SaltInvocationError("Expected IP:port:host binding information") from None
