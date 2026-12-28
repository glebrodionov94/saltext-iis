"""Application pool provider boundary and state tests."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_apppool as pool
from saltext.iis.states import iis_apppool as state
from saltext.iis.utils import backend


class PoolTest(unittest.TestCase):
    def setUp(self):
        run = patch.object(backend, "run", create=True)
        self.run = run.start()
        self.addCleanup(run.stop)
        lock = patch.object(backend, "locked", nullcontext, create=True)
        lock.start()
        self.addCleanup(lock.stop)
        self.row = {"name": "Web", "state": "Started", "applications": [],
                    "is_application_default": False,
                    "settings": {"cpu.limit": 500, "autoStart": True,
                                 "processModel.identityType": "SpecificUser",
                                 "recycling.periodicRestart.schedule": ["12:00:00", "01:00:00"]}}

    def test_inventory(self):
        self.run.side_effect = [self.row, {"items": [self.row]}, {"absent": True}]
        row = pool.get("web")
        self.assertEqual(row["settings"]["cpu"], {"limit": 500})
        self.assertEqual(row["settings"]["recycling"]["periodicRestart"]["schedule"],
                         ["01:00:00", "12:00:00"])
        self.assertEqual(pool.list_(), [row])
        self.assertIsNone(pool.get("missing"))
        self.assertNotIn("password", str(self.run.call_args_list).lower())
    def test_compare_nested_and_validate(self):
        self.run.return_value = self.row
        for bad in ({"cpu": {"limit": True}}, {"queueLength": 9}, {"autoStart": 1},
                    {"processModel": {"password": "hidden"}},
                    {"processModel": {"identityType": "SpecificUser"}},
                    {"recycling": {"periodicRestart": {"schedule": ["24:00:00"]}}},
                    {"cpu": {"resetInterval": "00:00:59"}},
                    {"processModel": {"pingInterval": "00:00:00"}},
                    {"recycling": {"logEventOnRecycle": ["bogus"]}},
                    {"managedRuntimeVersion": None}):
            with self.assertRaises(SaltInvocationError) as caught:
                pool.test("Web", settings=bad)
            self.assertNotIn("hidden", str(caught.exception))
        self.run.assert_not_called()
        settings = {"cpu": {"limit": 500}, "recycling": {"periodicRestart": {
            "schedule": ["12:00:00", "01:00:00"]}}}
        self.assertTrue(pool.test("Web", settings=settings, state="Started"))
        self.assertFalse(pool.test("Web", settings={"autoStart": False}))
        self.assertFalse(pool.test("Web", state="Stopped"))
        self.run.return_value = {"absent": True}
        self.assertFalse(pool.test("Web"))

    def test_runtime_drift_does_not_hide_missing_setting(self):
        self.run.return_value = self.row
        with self.assertRaisesRegex(CommandExecutionError, "requested pool field"):
            pool.test("Web", settings={"queueLength": 1271}, state="Stopped")

    def test_explicit_missing(self):
        self.run.return_value = {"absent": True}
        self.assertIsNone(pool.get("missing"))
        self.run.return_value = {}
        with self.assertRaises(CommandExecutionError):
            pool.get("missing")
    def test_upsert_and_repeat(self):
        wanted = {"cpu": {"limit": 800}, "autoStart": True}
        after = dict(self.row, settings={"cpu.limit": 800, "autoStart": True})
        self.run.side_effect = [self.row, self.row, {"committed": True}, after, after]
        expected = {"changes": {"cpu.limit": {"old": 500, "new": 800}}}
        self.assertEqual(pool.set_("Web", wanted, test=True), expected)
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(pool.set_("Web", wanted), expected)
        self.assertEqual(self.run.call_args_list[2].args[1]["updates"], {"cpu.limit": 800})
        self.assertEqual(pool.set_("Web", wanted), {"changes": {}})
        self.assertEqual(self.run.call_count, 5)
        self.run.side_effect = [{"absent": True}, {"committed": True}, after]
        self.assertEqual(pool.set_("Web", wanted)["changes"]["name"],
                         {"old": None, "new": "Web"})

    def test_no_false_success(self):
        with self.assertRaises(SaltInvocationError):
            pool.set_("Web", test="False")
        self.run.assert_not_called()
        self.run.side_effect = [self.row, {"committed": True}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.set_("Web", {"autoStart": False})
        self.run.side_effect = [self.row, None]
        with self.assertRaises(CommandExecutionError):
            pool.set_("Web", {"autoStart": False})
    def test_explicit_lifecycle(self):
        stopped = dict(self.row, state="Stopped")
        self.run.side_effect = [self.row, self.row, stopped, {"accepted": True}, self.row]
        self.assertEqual(pool.start("Web"), {"changes": {}})
        self.assertEqual(pool.stop("Web", test=True)["changes"]["state"]["new"], "Stopped")
        self.assertEqual(pool.start("Web")["changes"]["state"]["old"], "Stopped")
        self.assertEqual(self.run.call_args_list[3].args[1]["action"], "Start")
        self.run.side_effect = [self.row, {"accepted": True}, stopped]
        self.assertTrue(pool.set_("Web", state="Stopped")["changes"])
        self.run.side_effect = [self.row, {"accepted": True}, self.row]
        self.assertTrue(pool.restart("Web")["changes"]["recycle"]["new"])
        self.run.side_effect = [stopped, {"absent": True}]
        with self.assertRaises(CommandExecutionError):
            pool.restart("Web")
        with self.assertRaises(CommandExecutionError):
            pool.start("Web")

    def test_creation_state_and_failed_runtime(self):
        self.run.side_effect = [{"absent": True}]
        self.assertEqual(pool.set_("Web", state="Stopped", test=True)["changes"]["state"],
                         {"old": None, "new": "Stopped"})
        self.run.side_effect = [self.row, {"accepted": True}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.stop("Web")
    def test_removal_guards_and_verification(self):
        busy = dict(self.row, applications=[{"site": "Web", "path": "/"}])
        self.run.side_effect = [busy, {"absent": True}, self.row, self.row,
                                {"committed": True}, {"absent": True}]
        with self.assertRaises(CommandExecutionError):
            pool.remove("Web")
        self.assertEqual(pool.remove("Web"), {"changes": {}})
        plan = pool.remove("Web", test=True)
        self.assertEqual(plan, {"changes": {"name": {"old": "Web", "new": None}}})
        self.assertEqual(pool.remove("Web"), plan)
        self.run.side_effect = [self.row, {"committed": True}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.remove("Web")

    def test_state_ids(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_apppool.set": pool.set_, "iis_apppool.remove": pool.remove},
            create=True
        ):
            self.run.side_effect = [{"absent": True}, self.row, {"absent": True}]
            planned = state.present("create web", pool="Web", settings={"autoStart": True})
            self.assertIsNone(planned["result"])
            self.assertEqual(planned["name"], "create web")
            self.assertEqual(planned["changes"]["name"]["new"], "Web")
            self.assertTrue(state.present("Web")["result"])
            self.assertTrue(state.absent("delete web", pool="Web")["result"])
            self.assertFalse(state.absent("delete web", pool="")["result"])
    def test_sls_runtime_selector_is_not_reserved(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_apppool.set": pool.set_}, create=True
        ):
            self.run.return_value = self.row
            result = state.present("Web", runtime_state="Stopped")
            self.assertIsNone(result["result"])
            self.assertEqual(result["changes"]["state"]["new"], "Stopped")
    def test_invalid_provider_fields_and_unstable_pool(self):
        for fields in ({"cpu.limit": True}, {"autoStart": "false"},
                       {"recycling.periodicRestart.schedule": None},
                       {"processModel.identityType": {"password": "hidden"}}):
            self.run.return_value = dict(self.row, settings=fields)
            with self.assertRaises(CommandExecutionError) as caught:
                pool.get("Web")
            self.assertNotIn("hidden", str(caught.exception))
        self.run.reset_mock()
        self.run.return_value = dict(self.row, state="Stopping")
        with self.assertRaises(CommandExecutionError):
            pool.set_("Web", {"cpu": {"limit": 800}}, state="Started")
        self.run.assert_called_once()

    def test_schedule_normalizes_local_times_without_mutating_input(self):
        self.run.return_value = self.row
        schedule = ["12:00", "1:00:00", "01:00", ""]
        settings = {"recycling": {"periodicRestart": {"schedule": schedule}}}
        self.assertEqual(pool.set_("Web", settings), {"changes": {}})
        self.assertEqual(schedule, ["12:00", "1:00:00", "01:00", ""])
        self.run.assert_called_once()
        for clear in ([], [""], ""):
            settings["recycling"]["periodicRestart"]["schedule"] = clear
            self.assertEqual(pool.set_("Web", settings, test=True)["changes"], {
                "recycling.periodicRestart.schedule": {"old": ["01:00:00", "12:00:00"], "new": []}
            })
        self.run.reset_mock()
        for bad in (["00:00:01"], ["1.00:00:00"], [" "], [False], None, "12:00"):
            settings["recycling"]["periodicRestart"]["schedule"] = bad
            with self.assertRaises(SaltInvocationError):
                pool.set_("Web", settings)
        self.run.assert_not_called()

    def test_removal_requires_confirmed_unreferenced_pool(self):
        for preview in (True, False):
            for marker in (True, None, 0):
                self.run.reset_mock()
                self.run.return_value = dict(self.row, is_application_default=marker)
                with self.assertRaises(CommandExecutionError):
                    pool.remove("Web", test=preview)
                self.run.assert_called_once()

    def test_partial_update_guards_unchanged_managed_leaves_only(self):
        wanted = {"autoStart": True, "cpu": {"limit": 0}}
        after = dict(self.row, settings={"autoStart": True, "cpu.limit": 0})
        self.run.side_effect = [self.row, {"committed": True}, after]
        pool.set_("Web", wanted)
        payload = self.run.call_args_list[1].args[1]
        self.assertEqual(payload["updates"], {"cpu.limit": 0})
        self.assertEqual(payload["expected"], {"autoStart": True, "cpu.limit": 500})
        self.assertEqual(set(payload["paths"]), set(payload["expected"]))

    def test_runtime_files_partial_update(self):
        wanted = {"CLRConfigFile": r"C:\Web App\runtime.config", "managedRuntimeLoader": "webengine4.dll"}
        before = dict(self.row, settings={"CLRConfigFile": "", "managedRuntimeLoader": "webengine4.dll"})
        after = dict(self.row, settings=wanted)
        self.run.side_effect = [before, before, {"committed": True}, after, after]
        plan = pool.set_("Web", wanted, test=True)
        self.assertEqual(plan["changes"], {"CLRConfigFile": {"old": "", "new": wanted["CLRConfigFile"]}})
        self.assertEqual(pool.set_("Web", wanted), plan)
        self.assertEqual(self.run.call_args_list[2].args[1]["updates"],
                         {"CLRConfigFile": wanted["CLRConfigFile"]})
        self.assertTrue(pool.test("Web", wanted))
        self.run.reset_mock()
        for bad in ({"CLRConfigFile": r"\\server\app.config"}, {"CLRConfigFile": "app.config"},
                    {"CLRConfigFile": r"C:\..\app.config"}, {"CLRConfigFile": r"C:\a:b.config"},
                    {"managedRuntimeLoader": "x.dll /args"}, {"managedRuntimeLoader": "..\\a.dll"},
                    {"managedRuntimeLoader": None}, {"managedRuntimeLoader": ""}):
            with self.assertRaises(SaltInvocationError):
                pool.set_("Web", bad)
        self.run.assert_not_called()

    def test_ambiguous_absence_and_numeric_acknowledgements_fail_closed(self):
        for missing in (None, {"absent": 1}, {"absent": True, "name": "Other"}):
            self.run.reset_mock()
            self.run.return_value = missing
            with self.assertRaises(CommandExecutionError):
                pool.set_("Web", test=True)
            self.run.assert_called_once()
            self.run.side_effect = [self.row, {"committed": True}, missing]
            with self.assertRaises(CommandExecutionError):
                pool.remove("Web")
            self.run.side_effect = None
        self.run.side_effect = [self.row, {"committed": 1}, {"absent": True}]
        with self.assertRaises(CommandExecutionError):
            pool.remove("Web")
        self.run.side_effect = [self.row, {"accepted": 1}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.restart("Web")

    def test_flag_membership_uses_dsc_csv_or_list(self):
        self.run.return_value = dict(self.row, settings={
            "recycling.logEventOnRecycle": ["Memory", "Time"],
            "processModel.logEventOnProcessModel": ["IdleTimeout"],
        })
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_apppool.set": pool.set_}, create=True
        ):
            for flags in ("Memory, Time", ["Time", "Memory"]):
                desired = {"recycling": {"logEventOnRecycle": flags},
                           "processModel": {"logEventOnProcessModel": "IdleTimeout"}}
                result = state.present("Web", settings=desired)
                self.assertIs(result["result"], True)
                self.assertEqual(result["changes"], {})
        self.assertEqual(self.run.call_count, 2)
        plan = pool.set_("Web", {"recycling": {"logEventOnRecycle": ""}}, test=True)
        self.assertEqual(plan["changes"]["recycling.logEventOnRecycle"],
                         {"old": ["Time", "Memory"], "new": []})
        self.run.reset_mock()
        for flags in ("Time,,Memory", "Time,Time", ["Memory", "Memory"], " "):
            with self.assertRaises(SaltInvocationError):
                pool.set_("Web", {"recycling": {"logEventOnRecycle": flags}})
        self.run.assert_not_called()

    def test_invalid_provider_collections_cannot_authorize_replacement(self):
        for field, values in (("recycling.periodicRestart.schedule", ["25:00:00"]),
                              ("recycling.periodicRestart.schedule", ["01:00:00"] * 2),
                              ("recycling.logEventOnRecycle", ["Other"])):
            self.run.return_value = dict(self.row, settings={field: values})
            with self.assertRaises(CommandExecutionError):
                pool.get("Web")
