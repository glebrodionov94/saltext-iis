"""Validate manual IIS backups and prepare private restore checks."""

import re
from datetime import datetime

from salt.exceptions import CommandExecutionError, SaltInvocationError

READ = r"""
Import-Module WebAdministration -WarningAction Stop
$root = Join-Path $env:SystemRoot 'System32\inetsrv\backup'
if (Test-Path -LiteralPath $root) {
    if ((Get-Item -LiteralPath $root -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Backup root is a reparse point'
    }
}
$items = @(foreach ($bk in Get-WebConfigurationBackup -WarningAction Stop) {
    $name = [string]$bk.Name
    if ($name -like 'CFGHISTORY*') { continue }
    if (!$name -or $name -in '.', '..' -or $name -match '[\\/:]') { throw 'Invalid backup name' }
    $dir = Get-Item -LiteralPath (Join-Path $root $name) -Force
    if (!$dir.PSIsContainer -or ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Unexpected backup directory'
    }
    @{name=$name; created_utc=$dir.CreationTimeUtc.ToString('o')}
})
"""


TARGET = READ + r"""
$found = @($items | Where-Object { $_.name -eq $p.name })
$path = Join-Path $root $p.name
$safe = $false
if (!$found.Count) {
    $safe = !(Test-Path -LiteralPath $path)
} elseif ($found.Count -eq 1) {
    foreach ($child in Get-ChildItem -LiteralPath $path -Force) {
        if ($child.PSIsContainer -or ($child.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw 'Unexpected backup contents'
        }
        if ($child.Name -eq 'applicationHost.config' -and $child.Length -gt 0) { $safe = $true }
    }
}
"""


def _utc(value):
    # Keep .NET's seventh fractional digit for the provider's stale-row check.
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,7})?Z", value):
        return False
    try:
        datetime.fromisoformat(value[:19])
    except ValueError:
        return False
    return True


def inventory(data):
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise CommandExecutionError("IIS backup inventory unavailable")
    seen = set()
    result = []
    for row in data["items"]:
        if (not isinstance(row, dict) or not isinstance(row.get("name"), str)
                or not row["name"] or row["name"].casefold() in seen
                or not _utc(row.get("created_utc"))):
            raise CommandExecutionError("Invalid or ambiguous backup inventory")
        seen.add(row["name"].casefold())
        result.append({"name": row["name"], "created_utc": row["created_utc"]})
    return result


def validate(name):
    if (not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}", name)
            or name.endswith(".") or name.upper().startswith("CFGHISTORY")
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", name.partition(".")[0].upper())):
        raise SaltInvocationError("Use a safe, non-reserved manual IIS backup name")


def find(rows, name):
    return next((row for row in rows if row["name"].lower() == name.lower()), None)


# Validate the local tree before querying the provider. Only a standard,
# administrator-controlled manual snapshot is eligible for server-wide restore.
_LOCAL = r"""
function Assert-LocalItem($file, [bool]$directory) {
    $entry = Get-Item -LiteralPath $file -Force
    if ($entry.PSIsContainer -ne $directory -or
        ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        (!$directory -and $entry.LinkType)) { throw 'Unsafe IIS path' }
    $acl = Get-Acl -LiteralPath $file
    $owner = $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    if ($owner -notin @('S-1-5-18','S-1-5-32-544',
        'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464')) {
        throw 'Unexpected owner'
    }
}
$base = Join-Path $env:SystemRoot 'System32\inetsrv'
$live = Join-Path $base 'config'
$root = Join-Path $base 'backup'
if ($env:SystemRoot -notmatch '^[A-Za-z]:\\') { throw 'Nonlocal Windows path' }
foreach ($folder in $env:SystemRoot,(Join-Path $env:SystemRoot 'System32'),$base,$live,$root,(Join-Path $root $p.name)) {
    Assert-LocalItem $folder $true
}
$files = @('applicationHost.config','administration.config','redirection.config')
foreach ($file in $files) { Assert-LocalItem (Join-Path $live $file) $false }
$shared = $sm.GetRedirectionConfiguration().GetSection('configurationRedirection').GetAttributeValue('enabled')
if ($shared -isnot [bool] -or $shared) { throw 'Local configuration required' }
"""

_SNAPSHOT = _LOCAL + TARGET + r"""
if (!$safe -or $found.Count -ne 1 -or $found[0].name -cnotmatch '^[A-Za-z0-9_.-]+$' -or
    ![string]::Equals($found[0].name, $p.name, [StringComparison]::OrdinalIgnoreCase) -or
    @(Get-ChildItem -LiteralPath $root -Force -Directory | Where-Object { $_.Name -ceq $found[0].name }).Count -ne 1) { throw 'Unknown backup' }
if (@(Get-ChildItem -LiteralPath $path -Force).Count -ne $files.Count) { throw 'Unexpected files' }
$settings = [Xml.XmlReaderSettings]::new()
$settings.DtdProcessing = [Xml.DtdProcessing]::Prohibit
$settings.XmlResolver = $null
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $manifest = $found[0].name + ':' + $found[0].created_utc
    $hashes = @{}
    foreach ($file in $files) {
        $source = Join-Path $path $file
        Assert-LocalItem $source $false
        $stream = [IO.File]::OpenRead($source)
        try {
            $hashes[$file] = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '')
            $manifest += ':' + $hashes[$file]
            $stream.Position = 0
            $reader = [Xml.XmlReader]::Create($stream, $settings)
            try {
                $doc = [Xml.XmlDocument]::new()
                $doc.XmlResolver = $null
                $doc.Load($reader)
            } finally { $reader.Dispose() }
        } finally { $stream.Dispose() }
        if (!$doc.SelectSingleNode('/configuration') -or $doc.SelectSingleNode('//*[@configSource]')) {
            throw 'Invalid configuration'
        }
        if ($file -eq 'redirection.config') {
            $redirect = $doc.SelectSingleNode('/configuration/configurationRedirection')
            $unexpected = @($doc.SelectNodes('/configuration/*') | Where-Object {
                $_.Name -cnotin 'configSections','configProtectedData','configurationRedirection'
            })
            $unsafe = @($redirect.Attributes | Where-Object {
                $_.Name -cnotin 'enabled','path','userName','password','enableUncPolling','pollingPeriod' -or
                    ($_.Name -ceq 'enabled' -and $_.Value -ne 'false')
            })
            if ($doc.SelectNodes('/configuration/configurationRedirection').Count -ne 1 -or
                $unexpected.Count -or $unsafe.Count -or $redirect.SelectSingleNode('*')) {
                throw 'Invalid backup redirection'
            }
        } elseif (!$doc.SelectSingleNode('/configuration/configSections')) {
            throw 'Missing section declarations'
        }
        if ($file -eq 'applicationHost.config') {
            foreach ($section in 'sites','applicationPools') {
                if ($doc.SelectNodes("/configuration/system.applicationHost/$section").Count -ne 1) {
                    throw 'Missing or duplicate section'
                }
            }
            $mapped = [Microsoft.Web.Administration.ServerManager]::new([string]$source)
            try {
                if ($null -eq $mapped.Sites -or $null -eq $mapped.ApplicationPools -or
                    $mapped.Sites.Count -ne $doc.SelectNodes('/configuration/system.applicationHost/sites/site').Count -or
                    $mapped.ApplicationPools.Count -ne $doc.SelectNodes('/configuration/system.applicationHost/applicationPools/add').Count) {
                    throw 'Invalid application host snapshot'
                }
            } finally { $mapped.Dispose() }
        }
    }
    $token = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($manifest))).Replace('-', '')
} finally { $sha.Dispose() }
"""

PREFLIGHT = _SNAPSHOT + "@{name=$found[0].name; token=$token}"


RECHECK = _SNAPSHOT + r"""
if ($found[0].name -cne $p.name -or $token -cne $p.token) { throw 'Backup changed' }
"""

VERIFY = RECHECK + r"""
foreach ($file in $files) {
    $hash = Get-FileHash -LiteralPath (Join-Path $live $file) -Algorithm SHA256
    if ($hash.Hash -cne $hashes[$file]) { throw 'Configuration differs from snapshot' }
}
if ($null -eq $sm.Sites -or $null -eq $sm.ApplicationPools) { throw 'Cannot read restored configuration' }
$true
"""


def snapshot(data, name):
    if (not isinstance(data, dict) or set(data) != {"name", "token"}
            or not isinstance(data["name"], str) or not data["name"].isascii()
            or data["name"].lower() != name.lower()
            or not isinstance(data["token"], str) or not re.fullmatch("[A-F0-9]{64}", data["token"])):
        raise CommandExecutionError("Cannot validate IIS restore snapshot")
    return data
