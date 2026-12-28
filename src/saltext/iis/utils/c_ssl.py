"""Normalize IIS access sslFlags independently of TLS endpoint flags."""

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend, c_binding

_FLAGS = {"Ssl": 8, "SslNegotiateCert": 32, "SslRequireCert": 64, "Ssl128": 256}

READ = r"""
$site = $sm.Sites[$p.site]
if ($null -eq $site -or $site.Name -ne $p.site) { throw 'Site not found' }
$config = $sm.GetApplicationHostConfiguration()
$section = $config.GetSection('system.webServer/security/access', $site.Name)
if ($section.Attributes.Count -ne 1 -or $null -eq $section.Attributes['sslFlags']) {
    throw 'Unexpected access schema'
}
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
$local = $false
foreach ($node in $xml.SelectNodes('/configuration/location')) {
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


def encode(bindings):
    if not isinstance(bindings, (list, tuple)) or not all(isinstance(v, str) for v in bindings):
        raise SaltInvocationError("bindings must be a sequence of SSL access flags")
    names = {name.lower() for name in bindings}
    if names == {""}:
        return 0
    if names - {k.lower() for k in _FLAGS}:
        raise SaltInvocationError("Unknown SSL access flag")
    if names and "ssl" not in names:
        raise SaltInvocationError("Explicitly include Ssl when requesting SSL access flags")
    if "sslrequirecert" in names and "sslnegotiatecert" not in names:
        raise SaltInvocationError("SslRequireCert requires SslNegotiateCert")
    return sum(bit for k, bit in _FLAGS.items() if k.lower() in names)


def decode(value):
    return [k for k, bit in _FLAGS.items() if value & bit]


def read(site):
    c_binding.site_name(site)
    if "/" in site or "\\" in site or site in (".", ".."):
        raise SaltInvocationError("Only site-level access settings are supported")
    data = backend.run(READ + "@{value=$value; local=$local; locked=$locked}", {"site": site})
    if (not isinstance(data, dict) or type(data.get("value")) is not int
            or data["value"] & ~sum(_FLAGS.values()) or type(data.get("local")) is not bool
            or type(data.get("locked")) is not bool):
        raise CommandExecutionError("Unknown SSL access configuration")
    return data