"""Validate named IIS configuration backup metadata without reading backup contents."""

import re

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


def inventory(data):
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise CommandExecutionError("IIS backup inventory unavailable")
    seen = set()
    result = []
    for row in data["items"]:
        if (not isinstance(row, dict) or not isinstance(row.get("name"), str)
                or not row["name"] or row["name"].casefold() in seen
                or not isinstance(row.get("created_utc"), str) or not row["created_utc"]):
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
