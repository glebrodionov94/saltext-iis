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
        row = dict(name="Lab", physical_path=r"C:\www", server_auto_start=False,
                   bindings=[{"protocol": "http", "information": "127.0.0.1:18080:"}])
        self.run_ps.side_effect = [None, None, True, row, row]
        plan = api.set_("Lab", test=True, **opts)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(plan["changes"]["binding"]["new"], "127.0.0.1:18080:")
        self.assertEqual(api.set_("Lab", **opts), plan)
        script, payload = self.run_ps.call_args_list[2].args
        self.assertNotIn("Lab", script)
        self.assertIn("$sm.CommitChanges()", script)
        self.assertEqual(payload["values"]["binding"], "127.0.0.1:18080:")
        self.assertEqual(api.set_("Lab", **opts), {"changes": {}})
        self.assertEqual(self.run_ps.call_count, 5)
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
        stopped, started = dict(name="Lab", state="Stopped"), dict(name="Lab", state="Started")
        self.run_ps.side_effect = [stopped, stopped, True, started, started, started, True, started,
                                   started, True, stopped, stopped, stopped, True, None, None]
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
        self.run_ps.side_effect = [{"name": "Lab", "server_auto_start": True}, False]
        with self.assertRaises(CommandExecutionError):
            api.set_("Lab", server_auto_start=False)
        self.assertEqual(self.run_ps.call_count, 2)

    def test_no_device_namespace(self):
        for value in [r"\\.\pipe\lab", r"\\?\C:\www", r"C:\www\..\foo", r"C:\www\file:stream"]:
            with self.subTest(value=value), self.assertRaises(SaltInvocationError):
                api.set_("Lab", physical_path=value)
        self.run_ps.assert_not_called()
