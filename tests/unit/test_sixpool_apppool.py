"""Application pool execution contracts; all runtime actions are mocked."""

import base64
import json
import os
import subprocess
import unittest
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_apppool as pools
from saltext.iis.utils import a_pool, backend


class RecycleTest(unittest.TestCase):
    def test_preview_requires_started_pool(self):
        for action in (pools.restart, pools.recycle):
            with patch.object(backend, "locked"), patch.object(backend, "run") as run, patch.object(
                pools, "get", return_value={"state": "Started"}
            ) as get:
                self.assertEqual(action("Web", True), {"changes": {"recycle": {"old": False, "new": True}}})
                for row in (None, {"state": "Stopped"}, {"state": "Starting"}, {"state": "Unknown"}):
                    get.return_value = row
                    with self.assertRaises(CommandExecutionError):
                        action("Web", test=True)
                with self.assertRaises(SaltInvocationError):
                    action("Web", test=1)
                run.assert_not_called()

    def test_apply_requires_acceptance_and_readback(self):
        started = {"state": "Started"}
        for action in (pools.restart, pools.recycle):
            with patch.object(backend, "locked") as locked, patch.object(
                backend, "run", return_value={"accepted": True}
            ) as run, patch.object(pools, "get", return_value=started) as get:
                self.assertEqual(action("Web"), {"changes": {"recycle": {"old": False, "new": True}}})
                locked.assert_called_once_with()
                run.assert_called_once_with(a_pool.RUNTIME, {
                    "name": "Web", "action": "Recycle", "before": "Started", "target": "Started",
                })
                self.assertEqual(get.call_count, 2)
                get.side_effect = [started, {"state": "Stopped"}, started]
                with self.assertRaises(CommandExecutionError):
                    action("Web")
                run.return_value = {"accepted": 1}
                with self.assertRaises(CommandExecutionError):
                    action("Web")


class ConfigTest(unittest.TestCase):
    def test_sparse_settings_are_direct_set_input(self):
        row = {"name": "Web", "explicit": {
            "autoStart": "false", "cpu.limit": "0", "managedRuntimeVersion": "",
            "recycling.logEventOnRecycle": "Time, Memory", "processModel.identityType": "SpecificUser",
            "processModel.idleTimeout": "00:00:01", "queueLength": "9",
        }}
        with patch.object(backend, "run", return_value=row) as run:
            settings = pools.get("web", config_only=True)
            self.assertEqual(settings, {
                "autoStart": False, "cpu": {"limit": 0}, "managedRuntimeVersion": "",
                "recycling": {"logEventOnRecycle": ["Time", "Memory"]},
            })
            self.assertEqual(a_pool.desired(settings)["cpu.limit"], 0)
            paths = run.call_args.args[1]["paths"]
            for key in ("processModel.password", "processModel.userName", "CLRConfigFile",
                        "managedRuntimeLoader", "recycling.periodicRestart.schedule"):
                self.assertNotIn(key, paths)
            run.return_value = {"name": "Web", "explicit": {}}
            self.assertEqual(pools.get("Web", True), {})
            run.return_value = {"absent": True}
            self.assertIsNone(pools.get("Web", True))

    def test_strict_flag_and_provider_shape(self):
        with patch.object(backend, "run") as run:
            for flag in (1, 0, None, "False"):
                with self.assertRaises(SaltInvocationError):
                    pools.get("Web", config_only=flag)
            run.assert_not_called()
            for bad in (None, {"name": "Web", "settings": {}}, {"name": "Other", "explicit": {}},
                        {"name": "Web", "explicit": {"processModel.password": "not-exportable"}}):
                run.return_value = bad
                with self.assertRaises(CommandExecutionError):
                    pools.get("Web", True)

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell required")
    def test_literal_attributes_only(self):
        fixture = r"""
$ErrorActionPreference = 'Stop'
$pool = @{Name='Web'}
$xml = [xml]@'
<configuration><system.applicationHost><applicationPools>
  <applicationPoolDefaults autoStart="true"><cpu limit="200" /></applicationPoolDefaults>
  <add name="Other" queueLength="1000" />
  <add name="Web" autoStart="true" managedRuntimeVersion="">
    <cpu action="Throttle" />
    <processModel identityType="SpecificUser" userName="ignored" />
    <recycling><periodicRestart requests="100" /></recycling>
  </add>
</applicationPools></system.applicationHost></configuration>
'@
$p = ConvertFrom-Json ([Console]::In.ReadToEnd())
$result = & {
"""
        projection = a_pool.EXPLICIT_ATTRIBUTES
        code = fixture + projection + "\n}\nConvertTo-Json -Compress -InputObject $result"
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
             base64.b64encode(code.encode("utf-16le")).decode("ascii")],
            input=json.dumps(a_pool.query("Web", True)).encode("ascii"), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=True, timeout=30,
        )
        self.assertEqual(json.loads(result.stdout)["explicit"], {
            "autoStart": "true", "managedRuntimeVersion": "", "cpu.action": "Throttle",
            "processModel.identityType": "SpecificUser", "recycling.periodicRestart.requests": "100",
        })