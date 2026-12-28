"""IIS website configuration, independent of binding reconciliation."""

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import contract, endpoint
from saltext.iis.utils import b_resources as resources


def binding(value):
    return endpoint.selector(value, "initial_binding", ("http",))


def _site_id(value):
    if type(value) is not int or not 1 <= value <= 4294967295:
        raise SaltInvocationError("Specify a positive 32-bit site_id")
    return value


ROOT = {k: resources.APP_FIELDS[k] for k in ("application_pool", "physical_path")}
DEFAULTS = {k: v for k, v in resources.APP_FIELDS.items() if k not in ROOT}
GROUPS = {"root_application": ROOT, "application_defaults": DEFAULTS}


def desired(settings, site_id, initial_binding):
    declared = contract.settings(settings, (*GROUPS, "server_auto_start"))
    values = {}
    for key, fields in GROUPS.items():
        values.update(resources.options(fields, declared.pop(key, None), f"settings.{key}"))
    values.update(resources.options({"server_auto_start": resources.boolean}, declared))
    if site_id is not None:
        values["site_id"] = _site_id(site_id)
    values["binding"] = binding(initial_binding) if initial_binding is not None else None
    return values


def grouped(row):
    result = {}
    for key, fields in GROUPS.items():
        values = {k: row[k] for k in fields if k in row}
        if values:
            result[key] = values
    if "server_auto_start" in row:
        result["server_auto_start"] = row["server_auto_start"]
    return result


def relations(rows):
    if not isinstance(rows, list):
        raise CommandExecutionError("Missing IIS site bindings")
    bindings = []
    seen = set()
    for item in rows:
        if not isinstance(item, dict):
            raise CommandExecutionError("Invalid IIS site binding")
        protocol = endpoint.protocol(item.get("protocol"))
        if protocol in endpoint.HTTP:
            value = endpoint.project(protocol, item.get("information"))
            key = endpoint.key(value)
            if key in seen:
                raise CommandExecutionError("Ambiguous IIS site endpoint")
            seen.add(key)
            bindings.append({"endpoint": value})
    return {"bindings": bindings}


def changes(site, flat, creating):
    if not flat:
        return {}
    result = {"identity": {"site": site}}
    if creating:
        result["exists"] = {"old": False, "new": True}
        result["initial_binding"] = {"old": None, "new": endpoint.project("http", flat["binding"]["new"])}
        if "site_id" in flat:
            result["site_id"] = flat["site_id"]
    result["settings"] = grouped(flat)
    return result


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
        # EndPoint.Address alone loses the distinction between * and an
        # explicit unspecified address. Check the original IIS declaration.
        $wildcard = $endpoint.BindingInformation.StartsWith('*:', [StringComparison]::Ordinal)
        if (!$address -or (!$wildcard -and $address -in '0.0.0.0','::') -or
            $endpoint.BindingInformation -cmatch '[^\x20-\x7e]') { throw 'Unsupported IIS endpoint' }
        if ($endpoint.Protocol -eq 'https' -or ($endpoint.Host -eq $hostname -and
                ($ip -eq '*' -or $wildcard -or $address -eq $ip))) {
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
if ($unsafe -or $s.Id -ne $p.site_id -or
    ![string]::Equals($owner, $p.owner, [StringComparison]::Ordinal)) { throw 'Unsafe removal' }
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