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
_PATHS = (*_BOOL, *_NUMBERS, *_DURATIONS, *_CHOICES, *_FLAGS, _SCHEDULE)


def pool_name(name):
    """Reject unsafe and ambiguous selectors before contacting IIS."""
    if (not isinstance(name, str) or not name or name.strip() != name
            or len(name) > 64 or name.endswith(".")
            or re.search(r'[\\/:*?"<>|\x00-\x1f&=;,@\[\]+]', name)):
        raise SaltInvocationError("Invalid IIS application pool name")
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

READ_POOLS = READ_SETTINGS + r"""
$links = @{}
foreach ($site in $sm.Sites) {
    foreach ($app in $site.Applications) {
        $links[$app.ApplicationPoolName] += @(@{site=$site.Name; path=$app.Path})
    }
}
function Read-Pool($pool) {
    $apps = @()
    if ($links.ContainsKey($pool.Name)) { $apps = $links[$pool.Name] }
    return @{name=$pool.Name; state=$pool.State.ToString(); applications=$apps;
             settings=(Read-PoolSettings $pool)}
}
if ($null -eq $p.name) {
    @{items=@(foreach ($pool in $sm.ApplicationPools) { Read-Pool $pool })}
} else {
    $pool = $sm.ApplicationPools[[string]$p.name]
    if ($null -ne $pool) { Read-Pool $pool } else { @{absent=$true} }
}
"""


def nested(settings):
    """Project only known flat keys into a nested mapping."""
    if not isinstance(settings, dict) or not settings or settings.keys() - set(_PATHS):
        raise CommandExecutionError("Unexpected IIS pool settings")
    result = {}
    for key, value in settings.items():
        node = result
        *parts, leaf = key.split(".")
        for part in parts:
            node = node.setdefault(part, {})
        # Existing runtimes and durations may be outside the writable subset.
        if key in _NUMBERS:
            valid = type(value) is int
        elif key in _BOOL:
            valid = type(value) is bool
        elif key == _SCHEDULE or key in _FLAGS:
            valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
        else:
            valid = isinstance(value, str)
        if not valid:
            raise CommandExecutionError("Unexpected IIS pool attribute type")
        node[leaf] = sorted(value) if key == _SCHEDULE else value
    return result


def project(row, name=None):
    """Verify provider identity and keep only safe inventory fields."""
    if (not isinstance(row, dict) or not isinstance(row.get("name"), str)
            or (name is not None and row["name"].casefold() != name.casefold())
            or row.get("state") not in ("Starting", "Started", "Stopping", "Stopped", "Unknown")
            or not isinstance(row.get("applications"), list)):
        raise CommandExecutionError("Unexpected IIS pool inventory")
    apps = []
    for app in row["applications"]:
        if not isinstance(app, dict) or not all(isinstance(app.get(k), str) for k in ("site", "path")):
            raise CommandExecutionError("Unexpected IIS application reference")
        apps.append({"site": app["site"], "path": app["path"]})
    return {"name": row["name"], "state": row["state"], "applications": apps,
            "settings": nested(row.get("settings"))}


def query(name):
    """Build a fixed projection; caller data never selects configuration paths."""
    return {"name": name, "paths": list(_PATHS)}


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
    if key in _FLAGS and isinstance(value, list):
        ordered = [option for option in _FLAGS[key] if option in value]
        if len(ordered) == len(value):
            return ordered
    if key == _SCHEDULE and isinstance(value, list):
        times = [_duration(item, (0, 1439, 60)) for item in value]
        if len(times) == len(set(times)):
            return sorted(times)
    raise SaltInvocationError(f"Invalid IIS pool setting: {key}")


def desired(settings, state=None):
    """Validate the entire requested subset before even planning a change."""
    if state not in (None, "Started", "Stopped"):
        raise SaltInvocationError("Pool state must be Started or Stopped")
    result = {}

    def walk(mapping, prefix):
        if not isinstance(mapping, dict) or (prefix and not mapping):
            raise SaltInvocationError("Expected nested IIS pool settings mapping")
        for field, value in mapping.items():
            if not isinstance(field, str) or not field or "." in field:
                raise SaltInvocationError("Invalid IIS pool settings key")
            key = prefix + field
            if key in _PATHS:
                result[key] = _normalize(key, value)
            elif any(path.startswith(key + ".") for path in _PATHS):
                walk(value, key + ".")
            else:
                raise SaltInvocationError("Unknown or sensitive IIS pool setting")

    if settings is not None:
        walk(settings, "")
    return result


def diff(current, wanted):
    """Compare only managed leaves; missing fields are not evidence of drift."""
    changes = {}
    for key, new in wanted.items():
        old = current
        if current is not None:
            for field in key.split("."):
                if not isinstance(old, dict) or field not in old:
                    raise CommandExecutionError("IIS did not return the requested pool field")
                old = old[field]
        if type(old) is not type(new) or old != new:
            changes[key] = {"old": old, "new": new}
    return changes


WRITE_SETTINGS = READ_SETTINGS + r"""
function Write-PoolSettings($pool) {
    if (-not $p.create) {
        $now = Read-PoolSettings $pool
        foreach ($prop in $p.expected.PSObject.Properties) {
            $actual = @($now[$prop.Name] | Sort-Object) -join ','
            $before = @($prop.Value | Sort-Object) -join ','
            if ($actual -cne $before) { throw 'IIS pool settings changed during reconciliation' }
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
            $schedule.Clear()
            foreach ($time in $value) {
                [void]$schedule.Add([TimeSpan]::Parse($time, [cultureinfo]::InvariantCulture))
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


def payload(name, changes, create=False):
    """Send only the changed settings and their optimistic preconditions."""
    return {
        "name": name,
        "create": create,
        "paths": list(changes),
        "expected": {k: v["old"] for k, v in changes.items()},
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


REMOVE = r"""
$pool = $sm.ApplicationPools[[string]$p.name]
if ($null -eq $pool) { throw 'Pool no longer exists' }
foreach ($site in $sm.Sites) {
    foreach ($app in $site.Applications) {
        if ($app.ApplicationPoolName -eq $pool.Name) { throw 'Pool is in use' }
    }
}
$sm.ApplicationPools.Remove($pool)
$sm.CommitChanges()
@{committed=$true}
"""