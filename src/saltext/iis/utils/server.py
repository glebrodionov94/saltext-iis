"""Read-only local IIS server providers."""

from salt.exceptions import CommandExecutionError
from saltext.iis.utils import backend

_VERSION = r"""
$iis = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\InetStp' -Name MajorVersion,MinorVersion
$result = @{major=$iis.MajorVersion; minor=$iis.MinorVersion}
"""


def _version(row):
    if not isinstance(row, dict) or any(
        type(row.get(key)) is not int or row[key] < 0 for key in ("major", "minor")
    ):
        raise CommandExecutionError("Cannot determine IIS version")
    return f"{row['major']}.{row['minor']}"


def version():
    return _version(backend.run(_VERSION + "$result", {}))


def info():
    row = backend.run(_VERSION + """
$sites = $sm.Sites
$pools = $sm.ApplicationPools
if ($null -eq $sites -or $null -eq $pools) { throw 'Cannot determine IIS object counts' }
$result.site_count = $sites.Count
$result.application_pool_count = $pools.Count
$result
""", {})
    result = {"version": _version(row)}
    for key in ("site_count", "application_pool_count"):
        if type(row.get(key)) is not int or row[key] < 0:
            raise CommandExecutionError("Cannot determine IIS object counts")
        result[key] = row[key]
    return result


_FEATURES = r"""
$all = @(Dism\Get-WindowsOptionalFeature -Online -ErrorAction Stop)
if (!$all.Count) { throw 'No Windows feature data' }
@{enabled=@(foreach ($feature in $all) {
    if ($feature.FeatureName -like 'IIS-*' -and $feature.State -eq 'Enabled') {
        $feature.FeatureName
    }
})}
"""


def features():
    result = backend.run(_FEATURES, {})
    names = result.get("enabled") if isinstance(result, dict) else None
    if not isinstance(names, list) or not all(
        isinstance(name, str) and name.startswith("IIS-") for name in names
    ):
        raise CommandExecutionError("Cannot determine enabled IIS features")
    return [{"name": name} for name in sorted(names, key=str.casefold)]
