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

WRITE = """
$s = $sm.Sites[$p.name]
$v = $p.values
$keys = @($v.PSObject.Properties.Name)
if ($p.create) {
    if ($null -ne $s) { throw 'Site already exists' }
    foreach ($other in $sm.Sites) {
        foreach ($endpoint in $other.Bindings) {
            if ($endpoint.Protocol -eq 'http' -and $endpoint.BindingInformation -eq $v.binding) {
                throw 'Binding already in use'
            }
        }
    }
    $s = $sm.Sites.Add($p.name, 'http', $v.binding, $v.physical_path)
    if ($keys -contains 'site_id') { $s.Id = [long]$v.site_id }
} elseif ($null -eq $s) { throw 'Missing site' }
$app = $s.Applications['/']
$settings = $s.ApplicationDefaults
if ($keys -contains 'server_auto_start') { $s.ServerAutoStart = $v.server_auto_start }
""" + resources.APP_WRITE + """
$sm.CommitChanges()
$true
"""

REMOVE = """
$s = $sm.Sites[$p.name]
if ($null -eq $s) { throw 'Site disappeared' }
$sm.Sites.Remove($s)
$sm.CommitChanges()
$true
"""

ACTION = """
function Wait-State($name, $target) {
    for ($i = 0; $i -lt 40; $i++) {
        $reader = New-Object Microsoft.Web.Administration.ServerManager
        try {
            if ($reader.Sites[$name].State.ToString() -eq $target) { return }
        } finally { $reader.Dispose() }
        Start-Sleep -Milliseconds 250
    }
    throw 'Timed out waiting for site state'
}
$s = $sm.Sites[$p.name]
if ($s.State.ToString() -ne $p.before) { throw 'Site state changed' }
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
