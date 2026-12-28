"""Exercise the PowerShell writer on isolated objects; no live writes."""

import base64
import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch
import unittest

from saltext.iis.modules import iis_apppool as pools
from saltext.iis.modules import iis_apppool_defaults as defaults
from saltext.iis.utils import a_defaults, a_pool, backend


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


@unittest.skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class MappedPools(unittest.TestCase):
    def test_explicit_and_inherited_values(self):
        config = """<configuration>
  <configSections>
    <sectionGroup name="system.applicationHost">
      <section name="applicationPools" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
      <section name="sites" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
    </sectionGroup>
  </configSections>
  <system.applicationHost>
    <applicationPools>
      <add name="{marker}" autoStart="true"><cpu limit="0" /></add>
      <applicationPoolDefaults autoStart="true" queueLength="1300"><cpu limit="0" /></applicationPoolDefaults>
    </applicationPools>
    <sites />
  </system.applicationHost>
</configuration>"""
        marker = "SaltPool" + uuid.uuid4().hex
        mapped = r"""
$sm.Dispose()
$sm = [Microsoft.Web.Administration.ServerManager]::new([string]$p.fixture)
if ($sm.ApplicationPools.Count -ne 1 -or $sm.ApplicationPools[0].Name -cne $p.marker) {
    throw 'Not mapped'
}
"""
        run = backend.run

        def isolated(script, payload):
            self.assertIn(script, (a_pool.READ_CONFIG, a_pool.READ_POOLS, a_pool.UPSERT,
                                   a_defaults.READ, a_defaults.WRITE))
            script = script.replace(
                r'"$env:SystemRoot\System32\inetsrv\config\applicationHost.config"',
                '[string]$p.fixture',
            ).replace('$pool.State.ToString()', "'Stopped'")
            return run(mapped + script, dict(payload, fixture=str(path), marker=marker))

        with tempfile.TemporaryDirectory() as folder, patch.object(backend, "run", isolated):
            path = Path(folder) / "applicationHost.config"
            path.write_text(config.format(marker=marker), encoding="utf-8")
            initial = path.read_bytes()
            row = pools.get(application_pool=marker)
            self.assertEqual(row["settings"]["queue_length"], 1300)
            self.assertEqual(row["meta"]["origins"]["queue_length"], "inherited")
            self.assertEqual(row["meta"]["origins"]["auto_start"], "local")
            settings = pools.get(marker, config_only=True)
            self.assertEqual(settings, {"auto_start": True, "cpu": {"limit": 0}})
            self.assertEqual(pools.set_(marker, settings, test=True)["changes"], {})
            wanted = {"queue_length": 1500}
            preview = pools.set_(marker, wanted, test=True)
            self.assertIsNone(preview["result"])
            self.assertEqual(initial, path.read_bytes())
            self.assertEqual(pools.set_(marker, wanted)["changes"], preview["changes"])
            self.assertEqual(pools.get(marker, config_only=True)["queue_length"], 1500)
            self.assertEqual(pools.set_(marker, wanted)["changes"], {})

            # Changing server defaults must preserve the local queue override.
            policy = {"queue_length": 1600, "recycling": {"periodic_restart": {
                "schedule": ["01:00:00"],
            }}}
            plan = defaults.set_(policy, test=True)
            self.assertEqual(defaults.set_(policy)["changes"], plan["changes"])
            self.assertTrue(defaults.test(policy))
            self.assertEqual(defaults.set_(policy)["changes"], {})
            self.assertTrue(pools.test(marker, wanted))
            schedule = {"recycling": {"periodic_restart": {"schedule": ["01:00:00"]}}}
            self.assertTrue(pools.test(marker, schedule))
            schedule["recycling"]["periodic_restart"]["schedule"] = []
            plan = pools.set_(marker, schedule, test=True)
            self.assertIn("inheritance", plan["changes"])
            self.assertEqual(pools.set_(marker, schedule)["changes"], plan["changes"])
            self.assertEqual(pools.set_(marker, schedule)["changes"], {})
            self.assertTrue(defaults.test(policy))
            self.assertNotIn("recycling", pools.get(marker, config_only=True))
