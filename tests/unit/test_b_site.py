"""Offline contract tests for iis_site."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_site as api
from saltext.iis.states import iis_site as state
from saltext.iis.utils import backend


class Contract(unittest.TestCase):
    def setUp(self):
        def check(value):
            if not isinstance(value, bool):
                raise SaltInvocationError("test must be boolean")

        self.run_ps = self.enterContext(patch.object(backend, "run", create=True))
        self.enterContext(patch.object(backend, "locked", nullcontext, create=True))
        self.enterContext(patch.object(backend, "check_test", check, create=True))

    def test_create_loopback(self):
        binding = {"ip": "127.0.0.1", "port": 18080}
        opts = dict(physical_path=r"C:\www", binding=binding, server_auto_start=False)
        row = dict(name="Lab", site_id=1, physical_path=r"C:\www", server_auto_start=False,
                   bindings=[{"protocol": "http", "information": "127.0.0.1:18080:"}])
        self.run_ps.side_effect = [None, True, None, True, True, row, row]
        plan = api.set_("Lab", test=True, **opts)
        self.assertEqual(self.run_ps.call_count, 2)
        self.assertEqual(plan["changes"]["binding"]["new"], "127.0.0.1:18080:")
        self.assertEqual(api.set_("Lab", **opts), plan)
        script, payload = self.run_ps.call_args_list[4].args
        self.assertNotIn("Lab", script)
        self.assertIn("$sm.CommitChanges()", script)
        self.assertEqual(payload["values"]["binding"], "127.0.0.1:18080:")
        self.assertEqual(api.set_("Lab", **opts), {"changes": {}})
        self.assertEqual(self.run_ps.call_count, 7)
    def test_inventory_and_update(self):
        old = dict(name="Lab", site_id=9, application_pool="DefaultAppPool", enabled_protocols=["http"])
        wanted = dict(application_pool="LabPool", enabled_protocols=["http", "net.tcp"],
                      preload_enabled=False, service_auto_start_enabled=True,
                      service_auto_start_provider="Warmup")
        new = dict(old, **wanted)
        self.run_ps.side_effect = [{"items": [old]}, old, old, True, new, new, old, True, old]
        self.assertEqual(api.list_(), [old])
        self.assertFalse(api.test("Lab", **wanted))
        result = api.set_("Lab", **wanted)
        self.assertEqual(set(result["changes"]), set(wanted))
        self.assertTrue(api.test("Lab", **wanted))
        with self.assertRaises(CommandExecutionError):
            api.set_("Lab", **wanted)

    def test_reject_invalid(self):
        for opts in [dict(binding={"ip": "*", "port": True}), dict(binding={"ip":"bad", "port":80}),
                     dict(physical_path="relative"), dict(test="False"), dict(site_id=-2),
                     dict(enabled_protocols=["http", "HTTP"]), dict(server_auto_start=0)]:
            with self.subTest(opts=opts), self.assertRaises(SaltInvocationError):
                api.set_("Lab", **opts)
        self.run_ps.assert_not_called()
        self.run_ps.return_value = None
        with self.assertRaises(SaltInvocationError):
            api.set_("Lab", physical_path="C:/www")
        self.run_ps.return_value = {"name":"Lab", "site_id":7}
        with self.assertRaises(SaltInvocationError):
            api.set_("Lab", site_id=8)
    def test_explicit_lifecycle(self):
        stopped, started = dict(name="Lab", site_id=1, state="Stopped"), dict(name="Lab", site_id=1, state="Started")
        self.run_ps.side_effect = [stopped, stopped, True, started, started, started, True, started,
                                   started, True, stopped, stopped,
                                   dict(stopped, site_id=1, owner="snapshot", unsafe=False), True, None, None]
        plan = api.start("Lab", test=True)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(api.start("Lab"), plan)
        self.assertEqual(api.start("Lab"), {"changes": {}})
        self.assertTrue(api.restart("Lab")["changes"])
        self.assertEqual(api.stop("Lab")["changes"]["state"]["new"], "Stopped")
        with self.assertRaises(CommandExecutionError):
            api.restart("Lab")
        self.assertTrue(api.remove("Lab")["changes"])
        self.assertEqual(api.remove("Lab"), {"changes": {}})
        self.assertEqual(self.run_ps.call_count, 16)

    def test_site_states(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), \
                patch.object(state, "__salt__", {"iis_site.set": api.set_, "iis_site.remove": api.remove}, create=True), \
                patch.object(backend, "state", create=True) as adapter:
            self.assertIs(state.present("label", site="Lab", physical_path="C:/www"), adapter.return_value)
            self.assertEqual(adapter.call_args.args[0], "label")
            self.assertEqual(adapter.call_args.kwargs["name"], "Lab")
            state.absent("Lab")
            self.assertIs(adapter.call_args.args[2], api.remove)
    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows PowerShell required")
    def test_powershell_syntax(self):
        import subprocess
        from saltext.iis.utils import b_site, b_site_defaults, b_application, b_vdir

        parser = "try { [void][scriptblock]::Create([Console]::In.ReadToEnd()) } catch { exit 1 }"
        for spec in (b_site, b_site_defaults, b_application, b_vdir):
            with self.subTest(spec=spec.__name__):
                scripts = [getattr(spec, key, "") for key in ("LIST", "READ", "WRITE", "REMOVE", "ACTION")]
                subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", parser],
                               input="\n".join(scripts), text=True, check=True, capture_output=True)
    def test_bad_inventory_cannot_authorize_removal(self):
        for result in ({}, "not-a-row", [], False, {"name": "another"}):
            with self.subTest(result=result):
                self.run_ps.reset_mock()
                self.run_ps.return_value = result
                with self.assertRaises(CommandExecutionError):
                    api.remove("Lab")
                self.assertEqual(self.run_ps.call_count, 1)

    def test_refusal_is_not_replayed(self):
        self.run_ps.side_effect = [{"name": "Lab", "site_id": 1, "server_auto_start": True}, False]
        with self.assertRaises(CommandExecutionError):
            api.set_("Lab", server_auto_start=False)
        self.assertEqual(self.run_ps.call_count, 2)

    def test_no_device_namespace(self):
        for value in [r"\\.\pipe\lab", r"\\?\C:\www", r"C:\www\..\foo", r"C:\www\file:stream"]:
            with self.subTest(value=value), self.assertRaises(SaltInvocationError):
                api.set_("Lab", physical_path=value)
        self.run_ps.assert_not_called()

    def test_present_runtime(self):
        stopped = dict(name="Lab", state="Stopped", site_id=3, server_auto_start=False)
        started = dict(stopped, state="Started")
        self.run_ps.side_effect = [stopped, stopped, True, started, started, started, True, stopped]
        opts = {"test": True}
        with patch.object(state, "__opts__", opts, create=True), \
                patch.object(state, "__salt__", {"iis_site.set": api.set_}, create=True):
            plan = state.present("label", site="Lab", runtime_state="Started")
            self.assertIsNone(plan["result"])
            self.assertEqual(plan["changes"], {"runtime_state": {"old": "Stopped", "new": "Started"}})
            self.assertEqual(self.run_ps.call_count, 1)
            opts["test"] = False
            self.assertEqual(state.present("label", site="Lab", runtime_state="Started")["changes"], plan["changes"])
            self.assertEqual(state.present("label", site="Lab", runtime_state="Started")["changes"], {})
            self.assertTrue(state.present("label", site="Lab", runtime_state="Stopped")["result"])
        self.assertEqual([c.args[1]["action"] for c in self.run_ps.call_args_list
                          if "action" in c.args[1]], ["start", "stop"])

    def test_runtime_contract(self):
        for fn in (api.set_, api.test):
            with self.assertRaises(SaltInvocationError):
                fn("Lab", runtime_state="restart")
        self.run_ps.assert_not_called()
        self.run_ps.return_value = dict(name="Lab", state="Stopped", site_id=3)
        self.assertTrue(api.test("Lab", runtime_state="Stopped"))
        self.assertFalse(api.test("Lab", runtime_state="Started"))
        self.assertEqual(api.set_("Lab"), {"changes": {}})
        self.run_ps.return_value = dict(name="Lab", state="Starting", site_id=3)
        with self.assertRaises(CommandExecutionError):
            api.set_("Lab", runtime_state="Started", server_auto_start=False)
        self.assertEqual(self.run_ps.call_count, 4)

    def test_removal_requires_confirmed_ownership(self):
        safe = dict(name="Lab", site_id=7, owner="snapshot", unsafe=False)
        for row in (dict(safe, unsafe=True), dict(safe, owner=""), dict(safe, site_id=True),
                    {"name": "Lab"}, dict(safe, unsafe=None)):
            for preview in (True, False):
                self.run_ps.reset_mock()
                self.run_ps.return_value = row
                with self.subTest(row=row, preview=preview), self.assertRaises(CommandExecutionError):
                    api.remove("Lab", test=preview)
                self.assertEqual(self.run_ps.call_count, 1)
        self.run_ps.reset_mock()
        self.run_ps.side_effect = [safe, safe, True, None]
        plan = api.remove("Lab", test=True)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertNotIn(".Remove(", self.run_ps.call_args.args[0])
        self.assertEqual(api.remove("Lab"), plan)
        self.assertEqual(self.run_ps.call_args_list[2].args[1],
                         {"name": "Lab", "site_id": 7, "owner": "snapshot"})

    def test_creation_conflict_preview_and_apply(self):
        opts = dict(physical_path="C:/www", binding={"ip": "*", "port": 18080})
        for preview in (True, False):
            self.run_ps.reset_mock()
            self.run_ps.side_effect = [None, False]
            with self.assertRaises(CommandExecutionError):
                api.set_("Lab", test=preview, **opts)
            self.assertEqual(self.run_ps.call_count, 2)
            self.assertNotIn("CommitChanges", self.run_ps.call_args.args[0])
        self.run_ps.reset_mock()
        for ip in ("0.0.0.0", "::"):
            with self.assertRaises(SaltInvocationError):
                api.set_("Lab", physical_path="C:/www", binding={"ip": ip, "port": 80})
        self.run_ps.assert_not_called()

    def test_action_cannot_claim_replacement_site(self):
        stopped = dict(name="Lab", state="Stopped", site_id=3)
        other = dict(stopped, state="Started", site_id=4)
        self.run_ps.side_effect = [stopped, True, other]
        with self.assertRaises(CommandExecutionError):
            api.set_("Lab", runtime_state="Started")
        self.assertEqual(self.run_ps.call_args_list[1].args[1]["site_id"], 3)
        self.run_ps.reset_mock()
        self.run_ps.side_effect = [dict(stopped, server_auto_start=False), True,
                                   dict(other, server_auto_start=True)]
        with self.assertRaises(CommandExecutionError):
            api.set_("Lab", server_auto_start=True, runtime_state="Stopped")
        self.assertEqual(self.run_ps.call_count, 3)

    def test_ambiguous_windows_paths(self):
        self.run_ps.return_value = None
        for path in (r"C:\www\.. \private", r"C:\NUL.txt", r"C:\www.\private",
                     r"C:\aux\www", r"\\server\share\COM1", r"\\server\share\.. .\www",
                     r"C:\www\%TEMP%", r"\\server\share\folder \x", r"C:\www\.\x"):
            with self.subTest(path=path), self.assertRaises(SaltInvocationError):
                api.test("Lab", physical_path=path)
        self.run_ps.assert_not_called()

    @unittest.skipUnless(__import__("sys").platform == "win32", "Windows PowerShell required")
    def test_native_ownership_checks_on_in_memory_objects(self):
        import subprocess
        from saltext.iis.utils import b_site

        # No IIS assembly or provider is loaded. Hash table stands in for a
        # collection with both a named index and a single enumerable item.
        fixture = r"""
$ErrorActionPreference = 'Stop'
function Import-Module {}
$script:registrations = @()
function Get-ChildItem { $script:registrations }
$b = @{Protocol='https'; EndPoint=@{Port=4443}; BindingInformation='*:4443:'; SslFlags=0}
$dir = @{Path='/'; PhysicalPath='C:/Lab'}
$lab = @{Name='Lab'; Id=2; Bindings=@($b); Applications=@(@{Path='/'; VirtualDirectories=@($dir)})}
$sm = @{Sites=@{Lab=$lab; Name='Lab'; Bindings=@($b)}}
$p = @{name='Lab'; site_id=2}
function Read-Owner { OWNER_SCRIPT }
function Check-Owner { GUARD_SCRIPT }
function Assert-Blocked {
    try { Check-Owner } catch { if ($_.Exception.Message -eq 'Unsafe removal') { return }; throw }
    throw 'Unsafe removal was accepted'
}
$p.owner = (Read-Owner).owner
Check-Owner
$b.CertificateHash = [byte[]](1,2)
Assert-Blocked
$b.CertificateHash = $null
$script:registrations = @(@{Port=4443})
Assert-Blocked
$script:registrations = @()
$lab.Id = 3
Assert-Blocked
$lab.Id = 2
$dir.PhysicalPath = 'C:/replacement'
Assert-Blocked
$dir.PhysicalPath = 'C:/Lab'
Check-Owner
"""
        guard = b_site.REMOVE.split("$sm.Sites.Remove", 1)[0]
        code = fixture.replace("OWNER_SCRIPT", b_site.OWNER).replace("GUARD_SCRIPT", guard)
        runner = "try { & ([scriptblock]::Create([Console]::In.ReadToEnd())) } catch { Write-Output $_; exit 1 }"
        proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", runner],
                              input=code, text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_creation_runtime_uses_verified_state_and_no_restart(self):
        opts = dict(physical_path="C:/Lab", runtime_state="Started",
                    binding={"ip": "127.0.0.1", "port": 18080})
        row = dict(name="Lab", physical_path=r"C:\Lab", state="Stopped", site_id=7,
                   bindings=[{"protocol": "http", "information": "127.0.0.1:18080:"}])
        started = dict(row, state="Started")
        self.run_ps.side_effect = [None, True, None, True, True, row, True, started, started]
        preview = api.set_("Lab", test=True, **opts)
        self.assertEqual(preview["changes"]["runtime_state"], {"old": None, "new": "Started"})
        self.assertEqual(api.set_("Lab", **opts), preview)
        self.assertEqual(api.set_("Lab", **opts), {"changes": {}})
        self.assertEqual(self.run_ps.call_count, 9)
        self.assertEqual(set(self.run_ps.call_args_list[4].args[1]["values"]), {"physical_path", "binding"})
        self.assertEqual(self.run_ps.call_args_list[6].args[1]["action"], "start")
        self.run_ps.reset_mock()
        self.run_ps.side_effect = [None, True, True, started]
        self.assertEqual(api.set_("Lab", **opts), preview)
        self.assertEqual(self.run_ps.call_count, 4)
