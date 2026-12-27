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
$node = [pscustomobject]@{history=@{}; Recycling=@{PeriodicRestart=@{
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
        script = fixture + a_pool.UPSERT + checks
        encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True, timeout=20, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[:800])
