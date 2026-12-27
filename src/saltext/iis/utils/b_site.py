"""IIS website configuration, independent of binding reconciliation."""

import ipaddress
import re

from salt.exceptions import SaltInvocationError
from saltext.iis.utils import b_resources as resources


def binding(value):
    if not isinstance(value, dict) or set(value) - {"ip", "port", "host"}:
        raise SaltInvocationError("binding accepts ip, port and optional host")
    ip, port, host = value.get("ip"), value.get("port"), value.get("host", "")
    if not isinstance(ip, str) or "%" in ip:
        raise SaltInvocationError("Invalid binding IP")
    if ip != "*":
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            raise SaltInvocationError("Invalid binding IP") from None
        if addr.is_unspecified:
            raise SaltInvocationError("Use * for an all-addresses binding")
        ip = str(addr) if addr.version == 4 else f"[{addr}]"
    if type(port) is not int or not 1 <= port <= 65535:
        raise SaltInvocationError("Invalid binding port")
    if (not isinstance(host, str) or len(host) > 253 or host and not all(
            re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
            for label in host.split("."))):
        raise SaltInvocationError("Invalid HTTP host name")
    return f"{ip}:{port}:{host.lower()}"


def _site_id(value):
    if type(value) is not int or not 1 <= value <= 4294967295:
        raise SaltInvocationError("Specify a positive 32-bit site ID")
    return value


FIELDS = dict(resources.APP_FIELDS, server_auto_start=resources.boolean, site_id=_site_id)

_PROJECT = """
function Read-Site($s) {
    $app = $s.Applications['/']
    $settings = $s.ApplicationDefaults
    @{
        name = $s.Name
        site_id = $s.Id
        state = $s.State.ToString()
        server_auto_start = $s.ServerAutoStart
        bindings = @(foreach ($b in $s.Bindings) {
            @{protocol=$b.Protocol; information=$b.BindingInformation}
        })
""" + resources.APP_READ + """
    }
}
"""
READ = _PROJECT + """
$s = $sm.Sites[$p.name]
if ($null -ne $s) { Read-Site $s } else { $null }
"""
LIST = _PROJECT + """
@{items=@(foreach ($s in $sm.Sites) { Read-Site $s })}
"""

_CHECK_CREATE = r"""
if ($null -ne $s) { throw 'Site already exists' }
if ($v.binding -notmatch '^(.+):(\d+):([^:]*)$') { throw 'Invalid binding' }
$ip = $Matches[1].Trim('[]')
$port = [int]$Matches[2]
$hostname = $Matches[3]
foreach ($other in $sm.Sites) {
    if ($other.Id -eq $v.site_id) { throw 'Duplicate site ID' }
    foreach ($endpoint in $other.Bindings) {
        if ($endpoint.Protocol -notin 'http','https') { continue }
        if (!$endpoint.EndPoint.Port) { throw 'Invalid endpoint' }
        if ($endpoint.EndPoint.Port -ne $port) { continue }
        $address = [string]$endpoint.EndPoint.Address
        if ($endpoint.Protocol -eq 'https' -or ($endpoint.Host -eq $hostname -and
                ($ip -eq '*' -or $address -in '0.0.0.0','::',$ip))) {
            throw 'Binding already in use'
        }
    }
}
Import-Module WebAdministration -WarningAction Stop
foreach ($reg in Get-ChildItem IIS:\SslBindings -WarningAction Stop) {
    if (!$reg.Port -or [int]$reg.Port -eq $port) { throw 'TLS port unavailable' }
}
"""
_SITE_VALUES = """
$s = $sm.Sites[$p.name]
$v = $p.values
$keys = @($v.PSObject.Properties.Name)
"""
PREFLIGHT = _SITE_VALUES + _CHECK_CREATE + "$true"
WRITE = _SITE_VALUES + """
if ($p.create) {
""" + _CHECK_CREATE + """
    $s = $sm.Sites.Add($p.name, 'http', $v.binding, $v.physical_path)
    if ($keys -contains 'site_id') { $s.Id = [long]$v.site_id }
} elseif ($null -eq $s -or $s.Id -ne $p.expected_id) { throw 'Site changed' }
$app = $s.Applications['/']
$settings = $s.ApplicationDefaults
if ($keys -contains 'server_auto_start') { $s.ServerAutoStart = $v.server_auto_start }
""" + resources.APP_WRITE + """
$sm.CommitChanges()
$true
"""

_OWNERSHIP = r"""
$s = $sm.Sites[$p.name]
if ($null -eq $s) { return $null }
$unsafe = $false
$ports = @()
$endpoints = @(foreach ($b in $s.Bindings) {
    if ($b.Protocol -eq 'https') {
        if ($b.CertificateHash.Length -gt 0 -or [int]$b.SslFlags -notin 0,1) { $unsafe = $true }
        if (!$b.EndPoint.Port) { throw 'Invalid HTTPS binding' }
        $ports += $b.EndPoint.Port
    }
    [ordered]@{protocol=$b.Protocol; information=$b.BindingInformation; flags=[int]$b.SslFlags}
})
if ($ports.Count) {
    Import-Module WebAdministration -WarningAction Stop
    foreach ($reg in Get-ChildItem IIS:\SslBindings -WarningAction Stop) {
        if (!$reg.Port -or $ports -contains [int]$reg.Port) { $unsafe = $true }
    }
    foreach ($port in $ports) {
        $owners = @(foreach ($site in $sm.Sites) {
            foreach ($binding in $site.Bindings) {
                if ($binding.Protocol -in 'https','http' -and $binding.EndPoint.Port -eq $port) {
                    $site.Name
                }
            }
        })
        if ($owners.Count -ne 1 -or $owners[0] -cne $s.Name) { $unsafe = $true }
    }
}
$children = @(foreach ($app in $s.Applications) {
    foreach ($dir in $app.VirtualDirectories) {
        [ordered]@{app=$app.Path; pool=$app.ApplicationPoolName; path=$dir.Path; root=$dir.PhysicalPath}
    }
})
$owner = ConvertTo-Json -Compress -Depth 6 -InputObject ([ordered]@{
    name=$s.Name; bindings=$endpoints; children=$children
})
"""
OWNER = _OWNERSHIP + """
@{name=$s.Name; site_id=$s.Id; owner=$owner; unsafe=$unsafe}
"""
REMOVE = _OWNERSHIP + """
if ($unsafe -or $s.Id -ne $p.site_id -or $owner -cne $p.owner) { throw 'Unsafe removal' }
$sm.Sites.Remove($s)
$sm.CommitChanges()
$true
"""

ACTION = """
function Wait-State($name, $target) {
    for ($i = 0; $i -lt 40; $i++) {
        $reader = New-Object Microsoft.Web.Administration.ServerManager
        try {
            if ($reader.Sites[$name].Id -ne $p.site_id) { throw 'Site changed' }
            if ($reader.Sites[$name].State.ToString() -eq $target) { return }
        } finally { $reader.Dispose() }
        Start-Sleep -Milliseconds 250
    }
    throw 'Timed out waiting for site state'
}
$s = $sm.Sites[$p.name]
if ($s.Id -ne $p.site_id -or $s.State.ToString() -ne $p.before) { throw 'Site state changed' }
if ($p.action -in 'stop','restart') {
    $null = $s.Stop()
    Wait-State $p.name 'Stopped'
}
if ($p.action -in 'start','restart') {
    $null = $s.Start()
    Wait-State $p.name 'Started'
}
$true
"""