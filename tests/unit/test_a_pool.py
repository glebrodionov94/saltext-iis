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
        self.assertEqual(row["settings"]["recycling"]["periodic_restart"]["schedule"],
                         ["01:00:00", "12:00:00"])
        self.assertEqual(pool.list_(), [row])
        self.assertIsNone(pool.get("missing"))
        self.assertNotIn("password", str(self.run.call_args_list).lower())

    def test_compare_nested_and_validate(self):
        self.run.return_value = self.row
        for bad in ({"cpu": {"limit": True}}, {"queue_length": 9}, {"auto_start": 1},
                    {"process_model": {"password": "hidden"}},
                    {"process_model": {"identity_type": "SpecificUser"}},
                    {"recycling": {"periodic_restart": {"schedule": ["24:00:00"]}}},
                    {"cpu": {"reset_interval": "00:00:59"}},
                    {"process_model": {"ping_interval": "00:00:00"}},
                    {"recycling": {"log_event_on_recycle": ["bogus"]}},
                    {"managed_runtime_version": None}):
            with self.assertRaises(SaltInvocationError) as caught:
                pool.test("Web", settings=bad)
            self.assertNotIn("hidden", str(caught.exception))
        self.run.assert_not_called()
        settings = {"cpu": {"limit": 500}, "recycling": {"periodic_restart": {
            "schedule": ["12:00:00", "01:00:00"]}}}
        self.assertTrue(pool.test("Web", settings=settings, runtime_state="Started"))
        self.assertFalse(pool.test("Web", settings={"auto_start": False}))
        self.assertFalse(pool.test("Web", runtime_state="Stopped"))
        self.run.return_value = {"absent": True}
        self.assertFalse(pool.test("Web"))

    def test_runtime_drift_does_not_hide_missing_setting(self):
        self.run.return_value = self.row
        with self.assertRaisesRegex(CommandExecutionError, "requested pool field"):
            pool.test("Web", settings={"queue_length": 1271}, runtime_state="Stopped")

    def test_explicit_missing(self):
        self.run.return_value = {"absent": True}
        self.assertIsNone(pool.get("missing"))
        self.run.return_value = {}
        with self.assertRaises(CommandExecutionError):
            pool.get("missing")

    def test_upsert_and_repeat(self):
        wanted = {"cpu": {"limit": 800}, "auto_start": True}
        after = dict(self.row, settings={"cpu.limit": 800, "autoStart": True})
        self.run.side_effect = [self.row, self.row, {"committed": True}, after, after]
        expected = {"identity": {"application_pool": "Web"},
                    "settings": {"cpu": {"limit": {"old": 500, "new": 800}}}}
        self.assertEqual(pool.set_("Web", wanted, test=True)["changes"], expected)
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(pool.set_("Web", wanted)["changes"], expected)
        self.assertEqual(self.run.call_args_list[2].args[1]["updates"], {"cpu.limit": 800})
        self.assertEqual(pool.set_("Web", wanted)["changes"], {})
        self.assertEqual(self.run.call_count, 5)
        self.run.side_effect = [{"absent": True}, {"committed": True}, after]
        self.assertEqual(pool.set_("Web", wanted)["changes"]["exists"],
                         {"old": False, "new": True})

    def test_no_false_success(self):
        with self.assertRaises(SaltInvocationError):
            pool.set_("Web", test="False")
        self.run.assert_not_called()
        self.run.side_effect = [self.row, {"committed": True}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.set_("Web", {"auto_start": False})
        self.run.side_effect = [self.row, None]
        with self.assertRaises(CommandExecutionError):
            pool.set_("Web", {"auto_start": False})

    def test_explicit_lifecycle(self):
        stopped = dict(self.row, state="Stopped")
        self.run.side_effect = [self.row, self.row, stopped, {"accepted": True}, self.row]
        self.assertEqual(pool.start("Web")["changes"], {})
        self.assertEqual(pool.stop("Web", test=True)["changes"]["runtime_state"]["new"], "Stopped")
        self.assertEqual(pool.start("Web")["changes"]["runtime_state"]["old"], "Stopped")
        self.assertEqual(self.run.call_args_list[3].args[1]["action"], "Start")
        self.run.side_effect = [self.row, {"accepted": True}, stopped]
        self.assertTrue(pool.set_("Web", runtime_state="Stopped")["changes"])
        self.run.side_effect = [self.row, {"accepted": True}, self.row]
        self.assertEqual(pool.restart("Web")["changes"]["action"], "recycle")
        self.run.side_effect = [stopped, {"absent": True}]
        with self.assertRaises(CommandExecutionError):
            pool.restart("Web")
        with self.assertRaises(CommandExecutionError):
            pool.start("Web")

    def test_creation_state_and_failed_runtime(self):
        self.run.side_effect = [{"absent": True}]
        self.assertEqual(pool.set_("Web", runtime_state="Stopped", test=True)["changes"]["runtime_state"],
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
        self.assertEqual(pool.remove("Web")["changes"], {})
        plan = pool.remove("Web", test=True)
        self.assertEqual(plan["changes"], {"identity": {"application_pool": "Web"},
                                           "exists": {"old": True, "new": False}})
        self.assertEqual(pool.remove("Web")["changes"], plan["changes"])
        self.run.side_effect = [self.row, {"committed": True}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.remove("Web")

    def test_state_ids(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_apppool.set": pool.set_, "iis_apppool.remove": pool.remove},
            create=True
        ):
            self.run.side_effect = [{"absent": True}, self.row, {"absent": True}]
            planned = state.present("create web", application_pool="Web", settings={"auto_start": True})
            self.assertIsNone(planned["result"])
            self.assertEqual(planned["name"], "create web")
            self.assertEqual(planned["changes"]["identity"]["application_pool"], "Web")
            self.assertTrue(state.present("Web")["result"])
            self.assertTrue(state.absent("delete web", application_pool="Web")["result"])
            self.assertFalse(state.absent("delete web", application_pool="")["result"])

    def test_sls_runtime_selector_is_not_reserved(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_apppool.set": pool.set_}, create=True
        ):
            self.run.return_value = self.row
            result = state.present("Web", runtime_state="Stopped")
            self.assertIsNone(result["result"])
            self.assertEqual(result["changes"]["runtime_state"]["new"], "Stopped")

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
            pool.set_("Web", {"cpu": {"limit": 800}}, runtime_state="Started")
        self.run.assert_called_once()

    def test_schedule_normalizes_local_times_without_mutating_input(self):
        self.run.return_value = self.row
        schedule = ["12:00", "1:00:00", "01:00"]
        settings = {"recycling": {"periodic_restart": {"schedule": schedule}}}
        self.assertEqual(pool.set_("Web", settings)["changes"], {})
        self.assertEqual(schedule, ["12:00", "1:00:00", "01:00"])
        self.run.assert_called_once()
        settings["recycling"]["periodic_restart"]["schedule"] = []
        changes = pool.set_("Web", settings, test=True)["changes"]
        self.assertEqual(changes["settings"]["recycling"]["periodic_restart"]["schedule"],
                         {"old": ["01:00:00", "12:00:00"], "new": []})
        self.assertEqual(changes["inheritance"], {
            "recycling.periodic_restart.schedule": "may_suppress_inherited_times"})
        self.run.reset_mock()
        for bad in ("", [""], ["00:00:01"], ["1.00:00:00"], [" "], [False], None, "12:00"):
            settings["recycling"]["periodic_restart"]["schedule"] = bad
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
        wanted = {"auto_start": True, "cpu": {"limit": 0}}
        after = dict(self.row, settings={"autoStart": True, "cpu.limit": 0})
        self.run.side_effect = [self.row, {"committed": True}, after]
        pool.set_("Web", wanted)
        payload = self.run.call_args_list[1].args[1]
        self.assertEqual(payload["updates"], {"cpu.limit": 0})
        self.assertEqual(payload["expected"], {"autoStart": True, "cpu.limit": 500})
        self.assertEqual(set(payload["paths"]), set(payload["expected"]))

    def test_runtime_files_partial_update(self):
        wanted = {"clr_config_file": r"C:\Web App\runtime.config", "managed_runtime_loader": "webengine4.dll"}
        before = dict(self.row, settings={"CLRConfigFile": "", "managedRuntimeLoader": "webengine4.dll"})
        after = dict(self.row, settings={"CLRConfigFile": wanted["clr_config_file"],
                                         "managedRuntimeLoader": "webengine4.dll"})
        self.run.side_effect = [before, before, {"committed": True}, after, after]
        plan = pool.set_("Web", wanted, test=True)
        self.assertEqual(plan["changes"]["settings"], {"clr_config_file": {"old": "", "new": wanted["clr_config_file"]}})
        self.assertEqual(pool.set_("Web", wanted)["changes"], plan["changes"])
        self.assertEqual(self.run.call_args_list[2].args[1]["updates"],
                         {"CLRConfigFile": wanted["clr_config_file"]})
        self.assertTrue(pool.test("Web", wanted))
        self.run.reset_mock()
        for bad in ({"clr_config_file": r"\\server\app.config"}, {"clr_config_file": "app.config"},
                    {"clr_config_file": r"C:\..\app.config"}, {"clr_config_file": r"C:\a:b.config"},
                    {"managed_runtime_loader": "x.dll /args"}, {"managed_runtime_loader": "..\\a.dll"},
                    {"managed_runtime_loader": None}, {"managed_runtime_loader": ""}):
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
                desired = {"recycling": {"log_event_on_recycle": flags},
                           "process_model": {"log_event_on_process_model": "IdleTimeout"}}
                result = state.present("Web", settings=desired)
                self.assertIs(result["result"], True)
                self.assertEqual(result["changes"], {})
        self.assertEqual(self.run.call_count, 2)
        plan = pool.set_("Web", {"recycling": {"log_event_on_recycle": ""}}, test=True)
        self.assertEqual(plan["changes"]["settings"]["recycling"]["log_event_on_recycle"],
                         {"old": ["Time", "Memory"], "new": []})
        self.run.reset_mock()
        for flags in ("Time,,Memory", "Time,Time", ["Memory", "Memory"], " "):
            with self.assertRaises(SaltInvocationError):
                pool.set_("Web", {"recycling": {"log_event_on_recycle": flags}})
        self.run.assert_not_called()

    def test_invalid_provider_collections_cannot_authorize_replacement(self):
        for field, values in (("recycling.periodicRestart.schedule", ["25:00:00"]),
                              ("recycling.periodicRestart.schedule", ["01:00:00"] * 2),
                              ("recycling.logEventOnRecycle", ["Other"])):
            self.run.return_value = dict(self.row, settings={field: values})
            with self.assertRaises(CommandExecutionError):
                pool.get("Web")

    def test_contract(self):
        self.run.return_value = dict(self.row, origins={"autoStart": "inherited"})
        row = pool.get(application_pool="Web")
        self.assertEqual(row["application_pool"], "Web")
        self.assertEqual(row["runtime_state"], "Started")
        self.assertEqual(row["relations"], {"applications": [], "is_application_default": False})
        self.assertEqual(row["meta"]["view"], "effective")
        self.assertEqual(row["meta"]["origins"]["auto_start"], "inherited")
        self.assertEqual(row["meta"]["origins"]["cpu.limit"], "unknown")
        result = pool.set_(application_pool="Web", settings={"auto_start": False},
                           runtime_state="Stopped", test=True)
        self.assertIsNone(result["result"])
        self.assertEqual(result["changes"], {
            "identity": {"application_pool": "Web"},
            "settings": {"auto_start": {"old": True, "new": False}},
            "origins": {"auto_start": {"old": "inherited", "new": "local"}},
            "runtime_state": {"old": "Started", "new": "Stopped"},
        })

    def test_no_old_arguments(self):
        with self.assertRaises(TypeError):
            pool.get(name="Web")
        with self.assertRaises(TypeError):
            pool.set_("Web", state="Stopped")
        with self.assertRaises(TypeError):
            state.present("label", pool="Web")
        for bad in ({"queueLength": 100}, {"process_model": {"idleTimeout": "00:10:00"}},
                    {"auto_start": None}, {"runtime_state": "Stopped"}):
            with self.assertRaises(SaltInvocationError):
                pool.set_("Web", settings=bad)
        self.run.assert_not_called()

    def test_partial_runtime_failure_reports_verified_configuration_only(self):
        after = dict(self.row, settings={"autoStart": False})
        self.run.side_effect = [self.row, {"committed": True}, after, {"accepted": False}]
        expected = {"identity": {"application_pool": "Web"},
                    "settings": {"auto_start": {"old": True, "new": False}}}
        with self.assertRaises(CommandExecutionError) as error:
            pool.set_("Web", {"auto_start": False}, runtime_state="Stopped")
        self.assertEqual(error.exception.info["changes"], expected)
        self.run.side_effect = [self.row, {"committed": True}, after, CommandExecutionError("hidden")]
        with patch.object(state, "__opts__", {"test": False}, create=True), patch.object(
            state, "__salt__", {"iis_apppool.set": pool.set_}, create=True
        ):
            result = state.present("label", application_pool="Web", settings={"auto_start": False},
                                   runtime_state="Stopped")
        self.assertIs(result["result"], False)
        self.assertEqual(result["changes"], expected)
        self.assertIn("runtime", result["comment"])
        self.assertNotIn("hidden", str(result))
        self.assertEqual(self.run.call_count, 8)

    def test_runtime_converged_by_configuration_still_reports_drift(self):
        after = dict(self.row, settings={"autoStart": False}, state="Stopped")
        self.run.side_effect = [self.row, self.row, {"committed": True}, after]
        kwargs = dict(application_pool="Web", settings={"auto_start": False}, runtime_state="Stopped")
        preview = pool.set_(**kwargs, test=True)
        applied = pool.set_(**kwargs)
        self.assertEqual(applied["changes"], preview["changes"])
        self.assertEqual(self.run.call_count, 4)

    def test_invalid_origins_and_readback_are_not_success(self):
        self.run.return_value = dict(self.row, origins={"autoStart": "missing"})
        with self.assertRaises(CommandExecutionError):
            pool.get("Web")
        self.run.side_effect = [dict(self.row, origins={"autoStart": "inherited"}),
                                {"committed": True}, dict(self.row, settings={"autoStart": False})]
        with self.assertRaisesRegex(CommandExecutionError, "origin"):
            pool.set_("Web", {"auto_start": False})
