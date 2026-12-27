"""Exercise the PowerShell writer on isolated objects; never load IIS."""

import base64
import os
import subprocess
import unittest

from saltext.iis.utils import a_pool


@unittest.skipUnless(os.name == "nt", "Windows PowerShell required")
class PoolProjectionTest(unittest.TestCase):
    def test_writer_uses_schema_types_and_preconditions(self):
        fixture = r"""
$ErrorActionPreference = 'Stop'
$sm = [pscustomobject]@{commits=0; ApplicationPools=@{}}
$sm | Add-Member ScriptMethod CommitChanges { $this.commits++ }
$node = [pscustomobject]@{Schema=@{AttributeSchemas=@(@{Name="limit"})}; history=@{}; Recycling=@{PeriodicRestart=@{
    Schedule=[Collections.ArrayList]@([timespan]'12:00:00')
}}}
$node | Add-Member ScriptMethod GetChildElement { return $this }
$node | Add-Member ScriptMethod GetAttribute {
    $type = @{limit='uint';action='enum';idleTimeout='timeSpan';logEventOnRecycle='flags'}[$args[0]]
    $schema = [pscustomobject]@{Type=$type}
    $schema | Add-Member ScriptMethod GetEnumValues {
        @(@{Name='Throttle';Value=2},@{Name='Memory';Value=8},@{Name='Time';Value=1})
    }
    return @{Schema=$schema;Value=0}
}
$node | Add-Member ScriptMethod SetAttributeValue { $this.history[$args[0]]=$args[1] }
$sm.ApplicationPools['Web']=$node
$p = ConvertFrom-Json '{"name":"Web","create":false,"paths":["cpu.limit"],"expected":{"cpu.limit":0},"updates":{"cpu.limit":500,"cpu.action":"Throttle","processModel.idleTimeout":"00:10:00","recycling.logEventOnRecycle":["Time","Memory"],"recycling.periodicRestart.schedule":["01:00:00"]}}'
"""
        checks = r"""
if ($sm.commits -ne 1 -or $node.history.limit -isnot [long] -or $node.history.limit -ne 500 -or
    $node.history.action -ne 2 -or $node.history.logEventOnRecycle -ne 9 -or
    $node.history.idleTimeout.TotalMinutes -ne 10 -or
    $node.Recycling.PeriodicRestart.Schedule.Count -ne 1 -or
    $node.Recycling.PeriodicRestart.Schedule[0].TotalHours -ne 1) { exit 2 }
$p.expected.'cpu.limit'=900
try { Write-PoolSettings $node; exit 3 } catch {
    if ($_.Exception.Message -notlike '*changed during reconciliation*') { exit 4 }
}
if ($sm.commits -ne 1) { exit 5 }
exit 0
"""
        self._execute(fixture + a_pool.UPSERT + checks)

    def test_defaults_block_removal_even_without_applications(self):
        fixture = r"""
$ErrorActionPreference = 'Stop'
$pool = [pscustomobject]@{Name='Web'}
$site = @{ApplicationDefaults=@{ApplicationPoolName='web'}; Applications=@()}
$sm = [pscustomobject]@{ApplicationPools=@{Web=$pool}; Sites=@($site);
    ApplicationDefaults=@{ApplicationPoolName='Other'}; commits=0}
$sm | Add-Member ScriptMethod CommitChanges { $this.commits++ }
$sm.ApplicationPools | Add-Member ScriptMethod Remove {
    if ($args[0] -ne $this.Web) { throw 'Wrong pool' }
    $this.Clear()
} -Force
$p = @{name='Web'}
function Try-Remove {
"""
        checks = r"""
}
foreach ($scope in 'site','global','app') {
    try { Try-Remove; exit 2 } catch {
        if ($_.Exception.Message -notlike '*in use*') { exit 3 }
    }
    if ($sm.commits -or !$sm.ApplicationPools.ContainsKey('Web')) { exit 4 }
    $site.ApplicationDefaults.ApplicationPoolName='Other'
    $sm.ApplicationDefaults.ApplicationPoolName='WEB'
    if ($scope -eq 'global') {
        $sm.ApplicationDefaults.ApplicationPoolName='Other'
        $site.Applications=@(@{ApplicationPoolName='Web'})
    }
}
$site.Applications=@()
$sm.ApplicationDefaults.ApplicationPoolName='Other'
Try-Remove
if ($sm.commits -ne 1 -or $sm.ApplicationPools.ContainsKey('Web')) {exit 5}
"""
        self._execute(fixture + a_pool.REMOVE + checks)

    def _execute(self, script):
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True, timeout=20, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[:800])

    def test_schedule_add_preserves_existing_entries_and_clear_is_explicit(self):
        fixture = r"""
$ErrorActionPreference='Stop'
$sm = [pscustomobject]@{commits=0}
$sm | Add-Member ScriptMethod CommitChanges { $this.commits++ }
$schedule = [pscustomobject]@{times=@('01:00:00'); clears=0}
$schedule | Add-Member ScriptMethod Clear { $this.times=@(); $this.clears++ }
$schedule | Add-Member ScriptMethod Add { $this.times += $args[0].ToString() }
$pool = [pscustomobject]@{Recycling=@{PeriodicRestart=@{Schedule=$schedule}}}
$pool | Add-Member ScriptMethod GetChildElement { $this }
$pool | Add-Member ScriptMethod GetCollection {
    foreach ($time in $this.Recycling.PeriodicRestart.Schedule.times) {
        $entry=[pscustomobject]@{time=[TimeSpan]$time}
        $entry | Add-Member ScriptMethod GetAttributeValue { $this.time }
        $entry
    }
}
$key='recycling.periodicRestart.schedule'
$p = ConvertFrom-Json '{"create":false,"paths":["recycling.periodicRestart.schedule"],"expected":{"recycling.periodicRestart.schedule":["01:00:00"]},"updates":{"recycling.periodicRestart.schedule":["00:00:00","01:00:00"]}}'
"""
        checks = r"""
Write-PoolSettings $pool
if ($schedule.clears -or ($schedule.times -join ',') -ne '01:00:00,00:00:00') { exit 2 }
try { Write-PoolSettings $pool; exit 3 } catch {
    if ($_.Exception.Message -notlike '*changed during reconciliation*') { exit 4 }
}
$p.expected.$key=$p.updates.$key
$p.updates.$key=@()
Write-PoolSettings $pool
if ($schedule.clears -ne 1 -or $schedule.times.Count -or $sm.commits -ne 2) { exit 5 }
"""
        self._execute(fixture + a_pool.WRITE_SETTINGS + checks)

    def test_optional_schema_fields_are_skipped_not_assumed_empty(self):
        fixture = r"""
$ErrorActionPreference='Stop'
$node=[pscustomobject]@{Schema=@{AttributeSchemas=@(@{Name='autoStart'})}}
$node | Add-Member ScriptMethod GetAttribute {
    if ($args[0] -ne 'autoStart') { throw 'not supported' }
    @{Value=$false;Schema=@{Type='bool'}}
}
$sm=[pscustomobject]@{commits=0}
$sm | Add-Member ScriptMethod CommitChanges { $this.commits++ }
$p=ConvertFrom-Json '{"create":false,"paths":["autoStart","CLRConfigFile"],"expected":{"CLRConfigFile":""},"updates":{}}'
"""
        checks = r"""
$result=Read-PoolSettings $node
if ($result.Count -ne 1 -or $false -ne $result.autoStart) { exit 2 }
try { Write-PoolSettings $node; exit 3 } catch {
    if ($_.Exception.Message -notlike '*changed during reconciliation*') { exit 4 }
}
if ($sm.commits) { exit 5 }
exit 0
"""
        self._execute(fixture + a_pool.WRITE_SETTINGS + checks)
