"""HTTP endpoint observations and ownership checks shared with certificate management."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend, contract, endpoint as address
from saltext.iis.utils.endpoint import parts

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
            @{site=$s.Name; protocol=$b.Protocol.ToLowerInvariant(); native_protocol=$b.Protocol;
              binding=$b.BindingInformation;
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
            if ($kind -eq 'reserved' -or
                ![string]::Equals($Matches[0], $expected, [StringComparison]::OrdinalIgnoreCase) -or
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
        items = []
        seen = set()
        for row in data["items"]:
            owner = row["site"].lower()
            if owner not in names or type(row["ssl_flags"]) is not int:
                raise ValueError
            value = address.project(row["protocol"], row["binding"])
            # Unsupported masks (including CCS) exclude assignments, not identities.
            key = (owner, *address.key(value))
            if key in seen:
                raise CommandExecutionError("Ambiguous IIS binding identity")
            seen.add(key)
            # Keep raw binding information and native_protocol for the commit guard.
            items.append(dict(row, protocol=value["protocol"]))
        for registration in data["ssl"]:
            if not address.valid_host(registration.get("host_name", "")):
                raise CommandExecutionError("Unsupported HTTP.sys host name")
    except (AttributeError, KeyError, TypeError, ValueError, SaltInvocationError):
        raise CommandExecutionError("Invalid IIS binding inventory") from None
    if site is not None and names.count(site.lower()) != 1:
        raise CommandExecutionError("Expected exactly one IIS site")
    return dict(data, items=items)


def inventory(site):
    return [project(r) for r in observe(site, False, read_only=True)["items"]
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
            # Even -cne uses linguistic comparison (e.g. Kelvin sign = K).
            if (![string]::Equals([string]$current[$i][$key], [string]$before[$i].$key,
                                  [StringComparison]::Ordinal)) {
                throw 'Inventory changed'
            }
        }
    }
}
"""


def endpoint(site, endpoint, settings=None, *, field="endpoint", https=False):
    """Validate the complete public selector and build a private MWA row."""
    site_name(site)
    binding = address.selector(endpoint, field, ("https",) if https else address.HTTP)
    protocol = endpoint["protocol"]
    host_header = endpoint["host_header"]
    ssl_flags = contract.settings(settings, ("ssl_flags",)).get("ssl_flags", 0)
    if type(ssl_flags) is not int or ssl_flags & ~SUPPORTED or (ssl_flags and protocol != "https"):
        raise SaltInvocationError("Unsupported settings.ssl_flags")
    if ssl_flags & SNI and not sni_host(host_header):
        raise SaltInvocationError(f"SNI requires a DNS name in {field}.host_header")
    return {"site": site, "protocol": protocol, "binding": binding,
            "ssl_flags": ssl_flags}


def sni_host(host):
    return bool(host) and not re.fullmatch(r"[0-9.]+", host)


def require_flags(data, row):
    flags = row["ssl_flags"]
    available = data.get("supported_flags")
    if (type(available) is not int or available < 0 or flags & ~(available & SUPPORTED)
            or (flags and row["protocol"] != "https")):
        raise CommandExecutionError("Unsupported HTTPS binding flags on this server")
    if flags & SNI and not sni_host(parts(row["binding"])[2]):
        raise CommandExecutionError("SNI requires a DNS host name")


def endpoint_key(row):
    return address.key(address.project(row["protocol"], row["binding"]))


def locate(data, selector):
    key = endpoint_key(selector)
    matches = [row for row in data["items"] if endpoint_key(row) == key]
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


def identity(row):
    return {"site": row["site"], "endpoint": address.project(row["protocol"], row["binding"])}


def project(row):
    result = identity(row)
    if "ssl_flags" in row:
        result["settings"] = {"ssl_flags": row["ssl_flags"]}
    return result


def changes(old, new, *, flags=False):
    delta = {"identity": identity(old or new)}
    if not old or not new:
        delta["exists"] = {"old": bool(old), "new": bool(new)}
    elif endpoint_key(old) != endpoint_key(new):
        delta["endpoint"] = {"old": delta["identity"]["endpoint"], "new": identity(new)["endpoint"]}
    if new and (old and old["ssl_flags"] != new["ssl_flags"] or not old and flags):
        delta["settings"] = {"ssl_flags": {"old": old["ssl_flags"] if old else None,
                                           "new": new["ssl_flags"]}}
    return delta