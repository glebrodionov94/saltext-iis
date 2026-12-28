"""Normalize IIS access sslFlags independently of TLS endpoint flags."""

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend, c_binding, contract

_FLAGS = {"Ssl": 8, "SslNegotiateCert": 32, "SslRequireCert": 64, "Ssl128": 256}

_CONFIG = r"""
$config = $sm.GetApplicationHostConfiguration()
# MWA reports IsLocallyStored=False even for an explicit AppHost location.
# Read the exact attribute, never infer ownership from effective policy.
if ($sm.GetRedirectionConfiguration().GetSection('configurationRedirection').GetAttributeValue('enabled')) {
    throw 'Shared configuration is not supported'
}
$xml = New-Object System.Xml.XmlDocument
$xml.XmlResolver = $null
$options = New-Object System.Xml.XmlReaderSettings
$options.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
$reader = [System.Xml.XmlReader]::Create("$env:SystemRoot\System32\inetsrv\config\applicationHost.config", $options)
try { $xml.Load($reader) } finally { $reader.Dispose() }
$locations = $xml.SelectNodes('/configuration/location')
"""
_POLICY = r"""
$section = $config.GetSection('system.webServer/security/access', $site.Name)
if ($section.Attributes.Count -ne 1 -or $null -eq $section.Attributes['sslFlags']) {
    throw 'Unexpected access schema'
}
$local = $false
foreach ($node in $locations) {
    if ($node.GetAttribute('path') -eq $site.Name) {
        $access = $node.SelectSingleNode('system.webServer/security/access')
        if ($null -ne $access) {
            if ($access.HasAttribute('configSource')) { throw 'External access policy' }
            $local = $local -or $access.HasAttribute('sslFlags')
        }
    }
}
$value = [int]$section.GetAttributeValue('sslFlags')
$locked = $section.IsLocked -or $section.Attributes['sslFlags'].IsLocked
"""


READ = r"""
$site = $sm.Sites[$p.site]
if ($null -eq $site -and $p.allow_missing) { return @{missing=$true} }
if ($null -eq $site -or $site.Name -ne $p.site) { throw 'Site not found' }
""" + _CONFIG + _POLICY
_LIST = _CONFIG + r"""
,@(foreach ($site in $sm.Sites) {
""" + _POLICY + r"""
    @{site=$site.Name; value=$value; local=$local; locked=$locked}
})
"""


def encode(settings):
    fields = contract.settings(settings, ("access_flags",), required=True)
    if not fields:
        return None
    bindings = fields["access_flags"]
    if not isinstance(bindings, list) or not all(isinstance(v, str) for v in bindings):
        raise SaltInvocationError("settings.access_flags must be a list of SSL access flags")
    names = {name.lower() for name in bindings}
    if names - {k.lower() for k in _FLAGS}:
        raise SaltInvocationError("Unknown settings.access_flags entry")
    if names and "ssl" not in names:
        raise SaltInvocationError("Explicitly include Ssl in settings.access_flags")
    if "sslrequirecert" in names and "sslnegotiatecert" not in names:
        raise SaltInvocationError("settings.access_flags: SslRequireCert requires SslNegotiateCert")
    return sum(bit for k, bit in _FLAGS.items() if k.lower() in names)


def decode(value):
    return [k for k, bit in _FLAGS.items() if value & bit]


def _site(site):
    c_binding.site_name(site)
    if "/" in site or "\\" in site or site in (".", ".."):
        raise SaltInvocationError("Only site-level access settings are supported")


def _validate(data):
    if (not isinstance(data, dict) or type(data.get("value")) is not int
            or data["value"] & ~sum(_FLAGS.values()) or type(data.get("local")) is not bool
            or type(data.get("locked")) is not bool):
        raise CommandExecutionError("Unknown SSL access configuration")
    return data


def read(site, *, allow_missing=False):
    _site(site)
    data = backend.run(READ + "@{site=$site.Name; value=$value; local=$local; locked=$locked}",
                       {"site": site, "allow_missing": allow_missing})
    if allow_missing and isinstance(data, dict) and data.keys() == {"missing"} and data["missing"] is True:
        return None
    _validate(data)
    if not isinstance(data.get("site"), str) or data["site"].casefold() != site.casefold():
        raise CommandExecutionError("Unexpected IIS site in access policy")
    return data


def project(current):
    if current and current["local"]:
        return {"site": current["site"], "settings": {"access_flags": decode(current["value"])},
                "meta": {"view": "local"}}
    return None


def inventory():
    rows = backend.run(_LIST, {})
    if not isinstance(rows, list):
        raise CommandExecutionError("Invalid IIS access inventory")
    seen = set()
    result = []
    for row in rows:
        _validate(row)
        if row.keys() != {"site", "value", "local", "locked"}:
            raise CommandExecutionError("Invalid IIS access row")
        site = row["site"]
        try:
            _site(site)
        except SaltInvocationError:
            raise CommandExecutionError("Invalid IIS site name") from None
        key = site.casefold()
        if key in seen:
            raise CommandExecutionError("Duplicate IIS site")
        seen.add(key)
        policy = project(row)
        if policy is not None:
            result.append(policy)
    return result


def changes(site, old, new):
    delta = {"identity": {"site": site}, "settings": {"access_flags": {
        "old": None if old is None else decode(old),
        "new": None if new is None else decode(new),
    }}}
    if old is None or new is None:
        delta["exists"] = {"old": old is not None, "new": new is not None}
        delta["origins"] = {"access_flags": {"old": "local" if old is not None else "inherited",
                                             "new": "local" if new is not None else "inherited"}}
    return delta
