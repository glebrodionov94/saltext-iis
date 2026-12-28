"""Allow-listed IIS pool configuration and Microsoft.Web.Administration projections."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError


_BOOL = """
autoStart enable32BitAppOnWin64 enableConfigurationOverride passAnonymousToken
cpu.smpAffinitized processModel.loadUserProfile processModel.manualGroupMembership
processModel.pingingEnabled processModel.setProfileEnvironment failure.orphanWorkerProcess
failure.rapidFailProtection recycling.disallowOverlappingRotation
recycling.disallowRotationOnConfigChange
""".split()
_UINT = (0, 4294967295)
_NUMBERS = {
    "queueLength": (10, 65535),
    "cpu.limit": (0, 100000),
    "cpu.smpProcessorAffinityMask": _UINT,
    "cpu.smpProcessorAffinityMask2": _UINT,
    "processModel.maxProcesses": (0, 2147483647),
    "failure.rapidFailProtectionMaxCrashes": (0, 2147483647),
    "recycling.periodicRestart.memory": _UINT,
    "recycling.periodicRestart.privateMemory": _UINT,
    "recycling.periodicRestart.requests": _UINT,
}
_SECONDS = (1, 4294967, 1)
_DURATIONS = {
    "cpu.resetInterval": (0, 1440, 60),
    "processModel.idleTimeout": (0, 43200, 60),
    "processModel.pingInterval": _SECONDS,
    "processModel.pingResponseTime": _SECONDS,
    "processModel.shutdownTimeLimit": _SECONDS,
    "processModel.startupTimeLimit": _SECONDS,
    "failure.rapidFailProtectionInterval": (1, 144000, 60),
    "recycling.periodicRestart.time": (0, 432000, 60),
}
_CHOICES = {
    "managedRuntimeVersion": ("", "v2.0", "v4.0"),
    "managedPipelineMode": ("Integrated", "Classic"),
    "startMode": ("OnDemand", "AlwaysRunning"),
    "cpu.action": ("NoAction", "KillW3wp", "Throttle", "ThrottleUnderLoad"),
    "processModel.identityType": (
        "ApplicationPoolIdentity", "LocalService", "LocalSystem", "NetworkService"
    ),
    "processModel.idleTimeoutAction": ("Terminate", "Suspend"),
    "processModel.logonType": ("LogonBatch", "LogonService"),
    "failure.loadBalancerCapabilities": ("HttpLevel", "TcpLevel"),
}
_FLAGS = {
    "processModel.logEventOnProcessModel": ("IdleTimeout",),
    "recycling.logEventOnRecycle": (
        "Time", "Requests", "Schedule", "Memory", "IsapiUnhealthy", "OnDemand",
        "ConfigChange", "PrivateMemory",
    ),
}
_SCHEDULE = "recycling.periodicRestart.schedule"
_PATHS = (*_BOOL, *_NUMBERS, *_DURATIONS, *_CHOICES, *_FLAGS, _SCHEDULE,
          "CLRConfigFile", "managedRuntimeLoader")

_PUBLIC = {
    "CLRConfigFile": "clr_config_file",
    "autoStart": "auto_start",
    "cpu.action": "cpu.action",
    "cpu.limit": "cpu.limit",
    "cpu.resetInterval": "cpu.reset_interval",
    "cpu.smpAffinitized": "cpu.smp_affinitized",
    "cpu.smpProcessorAffinityMask": "cpu.smp_processor_affinity_mask",
    "cpu.smpProcessorAffinityMask2": "cpu.smp_processor_affinity_mask_2",
    "enable32BitAppOnWin64": "enable_32bit_app_on_win64",
    "enableConfigurationOverride": "enable_configuration_override",
    "failure.loadBalancerCapabilities": "failure.load_balancer_capabilities",
    "failure.orphanWorkerProcess": "failure.orphan_worker_process",
    "failure.rapidFailProtection": "failure.rapid_fail_protection",
    "failure.rapidFailProtectionInterval": "failure.rapid_fail_protection_interval",
    "failure.rapidFailProtectionMaxCrashes": "failure.rapid_fail_protection_max_crashes",
    "managedPipelineMode": "managed_pipeline_mode",
    "managedRuntimeLoader": "managed_runtime_loader",
    "managedRuntimeVersion": "managed_runtime_version",
    "passAnonymousToken": "pass_anonymous_token",
    "processModel.identityType": "process_model.identity_type",
    "processModel.idleTimeout": "process_model.idle_timeout",
    "processModel.idleTimeoutAction": "process_model.idle_timeout_action",
    "processModel.loadUserProfile": "process_model.load_user_profile",
    "processModel.logEventOnProcessModel": "process_model.log_event_on_process_model",
    "processModel.logonType": "process_model.logon_type",
    "processModel.manualGroupMembership": "process_model.manual_group_membership",
    "processModel.maxProcesses": "process_model.max_processes",
    "processModel.pingInterval": "process_model.ping_interval",
    "processModel.pingResponseTime": "process_model.ping_response_time",
    "processModel.pingingEnabled": "process_model.pinging_enabled",
    "processModel.setProfileEnvironment": "process_model.set_profile_environment",
    "processModel.shutdownTimeLimit": "process_model.shutdown_time_limit",
    "processModel.startupTimeLimit": "process_model.startup_time_limit",
    "queueLength": "queue_length",
    "recycling.disallowOverlappingRotation": "recycling.disallow_overlapping_rotation",
    "recycling.disallowRotationOnConfigChange": "recycling.disallow_rotation_on_config_change",
    "recycling.logEventOnRecycle": "recycling.log_event_on_recycle",
    "recycling.periodicRestart.memory": "recycling.periodic_restart.memory",
    "recycling.periodicRestart.privateMemory": "recycling.periodic_restart.private_memory",
    "recycling.periodicRestart.requests": "recycling.periodic_restart.requests",
    "recycling.periodicRestart.schedule": "recycling.periodic_restart.schedule",
    "recycling.periodicRestart.time": "recycling.periodic_restart.time",
    "startMode": "start_mode",
}
_NATIVE = {public: native for native, public in _PUBLIC.items()}

def pool_name(name):
    """Reject unsafe and ambiguous selectors before contacting IIS."""
    if (not isinstance(name, str) or not name or name.strip() != name
            or len(name) > 64 or name.endswith(".")
            or re.search(r'[\\/:*?"<>|\x00-\x1f&=;,@\[\]+]', name)):
        raise SaltInvocationError("Invalid IIS application_pool selector")
    return name


READ_SETTINGS = r"""
function Read-PoolSettings($pool) {
    $settings = @{}
    foreach ($path in $p.paths) {
        $parts = $path.Split('.')
        $node = $pool
        for ($i=0; $i -lt $parts.Length-1; $i++) {
            $node = $node.GetChildElement($parts[$i])
        }
        $key = $parts[-1]
        if ($key -eq 'schedule') {
            $settings[$path] = @(foreach ($entry in $node.GetCollection('schedule')) {
                $entry.GetAttributeValue('value').ToString()
            })
            continue
        }
        # GetAttribute throws for fields introduced in a later IIS schema.
        if ($key -notin $node.Schema.AttributeSchemas.Name) { continue }
        $attr = $node.GetAttribute($key)
        $value = $attr.Value
        switch ($attr.Schema.Type) {
            'timeSpan' { $value = $value.ToString() }
            'enum' {
                $entry = $attr.Schema.GetEnumValues() | Where-Object { $_.Value -eq $value }
                if ($null -eq $entry) { throw 'Unsupported pool enum' }
                $value = $entry.Name
            }
            'flags' {
                $value = @(foreach ($flag in $attr.Schema.GetEnumValues()) {
                    if ($flag.Value -band $value) { $flag.Name }
                })
            }
        }
        $settings[$path] = $value
    }
    return $settings
}
"""

_REFERENCES = r"""
$links = @{}
$defaults = @{}
$defaults[$sm.ApplicationDefaults.ApplicationPoolName] = $true
foreach ($site in $sm.Sites) {
    $defaults[$site.ApplicationDefaults.ApplicationPoolName] = $true
    foreach ($app in $site.Applications) {
        $links[$app.ApplicationPoolName] += @(@{site=$site.Name; path=$app.Path})
    }
}
"""

# Read only literal pool attributes, not MWA effective values or merged collections.
_CONFIG_PATHS = (*_BOOL, *_NUMBERS, *_DURATIONS, *_CHOICES, *_FLAGS)
_READ_XML = r"""
$xml = [Xml.XmlDocument]::new()
$xml.XmlResolver = $null
$options = [Xml.XmlReaderSettings]::new()
$options.DtdProcessing = [Xml.DtdProcessing]::Prohibit
$reader = [Xml.XmlReader]::Create("$env:SystemRoot\System32\inetsrv\config\applicationHost.config", $options)
try { $xml.Load($reader) } finally { $reader.Dispose() }
"""

_LOCAL_XML = r"""
$pool = $sm.ApplicationPools[[string]$p.name]
if ($null -eq $pool) { return @{absent=$true} }
if ($sm.GetRedirectionConfiguration().GetSection('configurationRedirection')['enabled']) {
    throw 'Shared configuration is not supported'
}
""" + _READ_XML

_LITERAL = r"""
function Read-Literal($node, $path) {
    $parts = $path.Split('.')
    for ($i=0; $i -lt $parts.Length-1; $i++) {
        $node = $node.SelectSingleNode($parts[$i])
        if ($null -eq $node) { return $null }
    }
    if ($node.HasAttribute($parts[-1])) { return $node.GetAttribute($parts[-1]) }
    return $null
}
"""

EXPLICIT_ATTRIBUTES = _LITERAL + r"""
$sections = $xml.SelectNodes('/configuration/system.applicationHost/applicationPools')
if ($sections.Count -ne 1 -or $sections[0].HasAttribute('configSource')) {
    throw 'Cannot identify local pool configuration'
}
$entries = @($sections[0].SelectNodes('add') | Where-Object {
    [string]::Equals($_.GetAttribute('name'), $pool.Name, [StringComparison]::Ordinal)
})
if ($entries.Count -ne 1) { throw 'Cannot identify local pool' }
$explicit = @{}
foreach ($path in $p.paths) {
    $value = Read-Literal $entries[0] $path
    if ($null -ne $value) { $explicit[$path] = $value }
}
@{name=$pool.Name; explicit=$explicit}
"""


READ_CONFIG = _LOCAL_XML + EXPLICIT_ATTRIBUTES


# IsInheritedFromDefaultValue is false even for values supplied by
# applicationPoolDefaults. Index literal attributes once per inventory.
_ORIGINS = _LITERAL + r"""
$entries = @{}
if (-not $sm.GetRedirectionConfiguration().GetSection('configurationRedirection')['enabled']) {
""" + _READ_XML + r"""
    $sections = $xml.SelectNodes('/configuration/system.applicationHost/applicationPools')
    if ($sections.Count -eq 1 -and !$sections[0].HasAttribute('configSource')) {
        foreach ($entry in $sections[0].SelectNodes('add')) {
            $entries.Add($entry.GetAttribute('name'), $entry)
        }
    }
}
function Read-Origins($pool, $settings) {
    $origins = @{}
    $entry = $entries[$pool.Name]
    if ($null -eq $entry -or $entry.GetAttribute('name') -cne $pool.Name) { return $origins }
    foreach ($path in $settings.Keys) {
        if ($path -eq 'recycling.periodicRestart.schedule') { continue }
        if ($null -ne (Read-Literal $entry $path)) {
            $origins[$path] = 'local'
        } else {
            $origins[$path] = 'inherited'
        }
    }
    return $origins
}
"""

READ_POOLS = READ_SETTINGS + _REFERENCES + _ORIGINS + r"""
function Read-Pool($pool) {
    $apps = @()
    if ($links.ContainsKey($pool.Name)) { $apps = $links[$pool.Name] }
    $settings = Read-PoolSettings $pool
    return @{name=$pool.Name; state=$pool.State.ToString(); applications=$apps;
             is_application_default=$defaults.ContainsKey($pool.Name);
             settings=$settings; origins=(Read-Origins $pool $settings)}
}
if ($null -eq $p.name) {
    @{items=@(foreach ($pool in $sm.ApplicationPools) { Read-Pool $pool })}
} else {
    $pool = $sm.ApplicationPools[[string]$p.name]
    if ($null -ne $pool) { Read-Pool $pool } else { @{absent=$true} }
}
"""


def config_settings(row, name):
    """Decode literal XML values and omit leaves outside the writable subset."""
    if (not isinstance(row, dict) or not isinstance(row.get("name"), str)
            or row["name"].casefold() != name.casefold()
            or not isinstance(row.get("explicit"), dict)):
        raise CommandExecutionError("Unexpected IIS pool configuration")
    settings = {}
    for key, value in row["explicit"].items():
        if key not in _CONFIG_PATHS or not isinstance(value, str):
            raise CommandExecutionError("Unexpected IIS pool attribute")
        if key in _BOOL:
            value = {"true": True, "false": False}.get(value.lower())
        elif key in _NUMBERS and re.fullmatch(r"[0-9]{1,10}", value):
            value = int(value)
        try:
            settings[key] = _normalize(key, value)
        except SaltInvocationError:
            continue
    return nested(settings) if settings else {}


def nested(settings):
    """Project only known flat keys into a nested mapping."""
    if not isinstance(settings, dict) or not settings or settings.keys() - set(_PATHS):
        raise CommandExecutionError("Unexpected IIS pool settings")
    result = {}
    for key, value in settings.items():
        node = result
        *parts, leaf = _PUBLIC[key].split(".")
        for part in parts:
            node = node.setdefault(part, {})
        # Existing runtimes and durations may be outside the writable subset.
        if key in _NUMBERS:
            valid = type(value) is int
        elif key in _BOOL:
            valid = type(value) is bool
        elif key == _SCHEDULE or key in _FLAGS:
            valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
            if valid:
                try:
                    canonical = _normalize(key, value)
                except SaltInvocationError:
                    raise CommandExecutionError("Unexpected IIS pool collection") from None
                valid = sorted(value) == sorted(canonical)
                value = canonical
        else:
            valid = isinstance(value, str)
        if not valid:
            raise CommandExecutionError("Unexpected IIS pool attribute type")
        node[leaf] = value
    return result


def confirmed(result, marker="committed"):
    """Only a single explicit boolean marker is a positive provider response."""
    return isinstance(result, dict) and len(result) == 1 and result.get(marker) is True


def project(row, name=None):
    """Verify provider identity and keep only safe inventory fields."""
    if (not isinstance(row, dict) or not isinstance(row.get("name"), str)
            or (name is not None and row["name"].casefold() != name.casefold())
            or row.get("state") not in ("Starting", "Started", "Stopping", "Stopped", "Unknown")
            or type(row.get("is_application_default")) is not bool
            or not isinstance(row.get("applications"), list)):
        raise CommandExecutionError("Unexpected IIS pool inventory")
    apps = []
    for app in row["applications"]:
        if not isinstance(app, dict) or not all(isinstance(app.get(k), str) for k in ("site", "path")):
            raise CommandExecutionError("Unexpected IIS application reference")
        apps.append({"site": app["site"], "path": app["path"]})
    settings = nested(row.get("settings"))
    origins = row.get("origins", {})
    if (not isinstance(origins, dict) or origins.keys() - row["settings"].keys()
            or any(v not in ("local", "inherited", "unknown") for v in origins.values())):
        raise CommandExecutionError("Unexpected IIS pool attribute origins")
    return {
        "application_pool": row["name"], "runtime_state": row["state"],
        "relations": {"applications": apps, "is_application_default": row["is_application_default"]},
        "settings": settings,
        "meta": {"view": "effective", "origins": {
            _PUBLIC[key]: origins.get(key, "unknown") for key in row["settings"]
        }},
    }


def query(name, config_only=False):
    """Build a fixed projection; caller data never selects configuration paths."""
    if type(config_only) is not bool:
        raise SaltInvocationError("config_only must be a boolean")
    return {"name": name, "paths": list(_CONFIG_PATHS if config_only else _PATHS)}


def _duration(value, bounds):
    match = isinstance(value, str) and re.fullmatch(
        r"(?:(\d{1,3})\.)?([01][0-9]|2[0-3]):([0-5][0-9]):([0-5][0-9])", value, re.ASCII
    )
    if not match:
        raise SaltInvocationError("Pool times require [d.]HH:MM:SS")
    days, hours, minutes, seconds = map(int, match.groups("0"))
    total = ((days * 24 + hours) * 60 + minutes) * 60 + seconds
    low, high, scale = bounds
    if total % scale or not low <= total // scale <= high:
        raise SaltInvocationError("Invalid pool duration range or resolution")
    return (f"{days}." if days else "") + value[-8:]


def _normalize(key, value):
    if key == "CLRConfigFile" and isinstance(value, str):
        if value == "":
            return value
        if (re.fullmatch(r'[A-Za-z]:\\[^/:*?"<>|%\x00-\x1f]+\.config', value, re.I)
                and all(part and not part.endswith((".", " ")) for part in value[3:].split("\\"))):
            return value
    if (key == "managedRuntimeLoader" and isinstance(value, str)
            and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.[dD][lL][lL]", value)):
        return value
    if key in _BOOL and type(value) is bool:
        return value
    if key in _NUMBERS and type(value) is int:
        low, high = _NUMBERS[key]
        if low <= value <= high:
            return value
    if key in _CHOICES and value in _CHOICES[key]:
        return value
    if key in _DURATIONS:
        return _duration(value, _DURATIONS[key])
    if key in _FLAGS and isinstance(value, str):
        value = [token.strip() for token in value.split(",")] if value else []
    if key in _FLAGS and isinstance(value, list):
        ordered = [option for option in _FLAGS[key] if option in value]
        if len(ordered) == len(value):
            return ordered
    if key == _SCHEDULE:
        if isinstance(value, list):
            times = set()
            for item in value:
                if not isinstance(item, str) or not re.fullmatch(
                    r"(?:[01]?[0-9]|2[0-3]):[0-5][0-9](?::00)?", item
                ):
                    raise SaltInvocationError("Expected a whole-minute local recycle time")
                hour, minute, *_ = item.split(":")
                times.add(f"{hour.zfill(2)}:{minute}:00")
            return sorted(times)
    raise SaltInvocationError(f"Invalid IIS pool setting: {key}")


def desired(settings, runtime_state=None):
    """Validate the entire requested subset before even planning a change."""
    if runtime_state not in (None, "Started", "Stopped"):
        raise SaltInvocationError("runtime_state must be Started or Stopped")
    result = {}

    def walk(mapping, prefix):
        if not isinstance(mapping, dict) or (prefix and not mapping):
            raise SaltInvocationError(f"Expected a mapping at settings{prefix and '.' + prefix[:-1]}")
        for field, value in mapping.items():
            if not isinstance(field, str) or not field or "." in field:
                raise SaltInvocationError("Invalid IIS pool settings key")
            key = prefix + field
            if key in _NATIVE:
                native = _NATIVE[key]
                try:
                    result[native] = _normalize(native, value)
                except SaltInvocationError:
                    raise SaltInvocationError(f"Invalid settings.{key}") from None
            elif any(path.startswith(key + ".") for path in _NATIVE):
                walk(value, key + ".")
            else:
                raise SaltInvocationError(f"Unknown or sensitive settings.{key}")

    if settings is not None:
        walk(settings, "")
    return result


def diff(current, wanted):
    """Compare only managed leaves; missing fields are not evidence of drift."""
    changes = {}
    for key, new in wanted.items():
        old = current
        if current is not None:
            for field in _PUBLIC[key].split("."):
                if not isinstance(old, dict) or field not in old:
                    raise CommandExecutionError("IIS did not return the requested pool field")
                old = old[field]
        if type(old) is not type(new) or old != new:
            changes[key] = {"old": old, "new": new}
    return changes


def settings_changes(changes, origins=None):
    """Translate provider leaves without exposing the private commit payload."""
    if not changes:
        return {}
    result = {"settings": {}}
    for key, delta in changes.items():
        path = _PUBLIC[key]
        node = result["settings"]
        *parts, leaf = path.split(".")
        for part in parts:
            node = node.setdefault(part, {})
        node[leaf] = delta
        if origins is None:
            continue  # Server defaults have no parent pool.
        if key == _SCHEDULE:
            if delta["old"] is None or set(delta["old"]) - set(delta["new"]):
                result["inheritance"] = {path: "may_suppress_inherited_times"}
        elif origins.get(path) == "inherited":
            result.setdefault("origins", {})[path] = {"old": "inherited", "new": "local"}
    return result


WRITE_SETTINGS = READ_SETTINGS + r"""
function Write-PoolSettings($pool) {
    if (-not $p.create) {
        $now = Read-PoolSettings $pool
        foreach ($prop in $p.expected.PSObject.Properties) {
            $actual = @($now[$prop.Name] | Sort-Object) -join ','
            $before = @($prop.Value | Sort-Object) -join ','
            if (-not $now.ContainsKey($prop.Name) -or $actual -cne $before) {
                throw 'IIS pool settings changed during reconciliation'
            }
        }
    }
    foreach ($prop in $p.updates.PSObject.Properties) {
        $parts = $prop.Name.Split('.')
        $node = $pool
        for ($i=0; $i -lt $parts.Length-1; $i++) {
            $node = $node.GetChildElement($parts[$i])
        }
        $key = $parts[-1]
        $value = $prop.Value
        if ($key -eq 'schedule') {
            $schedule = $pool.Recycling.PeriodicRestart.Schedule
            # IIS schedule supports clear/add, but no remove element for inherited times.
            # Keep inheritance intact on a purely additive update.
            $existing = @()
            if (-not $p.create) { $existing = @($now[$prop.Name]) }
            if ($p.create -or @($existing | Where-Object { $_ -notin $value }).Count) {
                $schedule.Clear()
                $existing = @()
            }
            foreach ($time in $value) {
                if ($time -notin $existing) {
                    [void]$schedule.Add([TimeSpan]::Parse($time, [cultureinfo]::InvariantCulture))
                }
            }
            continue
        }
        $attr = $node.GetAttribute($key)
        switch ($attr.Schema.Type) {
            'timeSpan' { $value = [TimeSpan]::Parse($value, [cultureinfo]::InvariantCulture) }
            # MWA surfaces schema uint as System.Int64, including 0xffffffff.
            'uint' { $value = [long]$value }
            'enum' {
                $option = $attr.Schema.GetEnumValues() | Where-Object { $_.Name -ceq $value }
                if ($null -eq $option) { throw 'Unsupported pool enum' }
                $value = [int]$option.Value
            }
            'flags' {
                $bits = 0
                foreach ($token in $value) {
                    $flag = $attr.Schema.GetEnumValues() | Where-Object { $_.Name -ceq $token }
                    if ($null -eq $flag) { throw 'Unsupported pool flag' }
                    $bits = $bits -bor $flag.Value
                }
                $value = [int]$bits
            }
        }
        $node.SetAttributeValue($key, $value)
    }
    $sm.CommitChanges()
    @{committed=$true}
}
"""

UPSERT = WRITE_SETTINGS + r"""
$pool = $sm.ApplicationPools[[string]$p.name]
if ($p.create) {
    if ($null -ne $pool) { throw 'Pool already exists' }
    $pool = $sm.ApplicationPools.Add([string]$p.name)
} elseif ($null -eq $pool) { throw 'Pool no longer exists' }
Write-PoolSettings $pool
"""


def payload(name, changes, wanted, create=False):
    """Check every managed leaf at commit time, writing only actual drift."""
    expected = {} if create else dict(wanted)
    if not create:
        expected.update({key: change["old"] for key, change in changes.items()})
    return {
        "name": name,
        "create": create,
        "paths": list(expected),
        "expected": expected,
        "updates": {k: v["new"] for k, v in changes.items()},
    }


RUNTIME = r"""
$pool = $sm.ApplicationPools[[string]$p.name]
if ($null -eq $pool -or $pool.State.ToString() -ne $p.before) {
    throw 'Pool runtime changed during reconciliation'
}
switch ($p.action) {
    'Start'   { $status = $pool.Start() }
    'Stop'    { $status = $pool.Stop() }
    'Recycle' { $status = $pool.Recycle() }
    default   { throw 'Unsupported pool action' }
}
for ($i=0; $i -lt 40 -and $status.ToString() -in 'Starting','Stopping'; $i++) {
    Start-Sleep -Milliseconds 250
    $status = $pool.State
}
@{accepted=($status.ToString() -eq $p.target)}
"""


REMOVE = _REFERENCES + r"""
$pool = $sm.ApplicationPools[[string]$p.name]
if ($null -eq $pool) { throw 'Pool no longer exists' }
if ($defaults.ContainsKey($pool.Name) -or $links.ContainsKey($pool.Name)) {
    throw 'Pool is in use'
}
$sm.ApplicationPools.Remove($pool)
$sm.CommitChanges()
@{committed=$true}
"""