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
                    "settings": {"cpu.limit": 500, "autoStart": True,
                                 "processModel.identityType": "SpecificUser",
                                 "recycling.periodicRestart.schedule": ["12:00:00", "01:00:00"]}}

    def test_inventory(self):
        self.run.side_effect = [self.row, {"items": [self.row]}, None]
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
        self.run.return_value = None
        self.assertFalse(pool.test("Web"))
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
        self.run.side_effect = [None, {"committed": True}, after]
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
        self.run.side_effect = [stopped, None]
        with self.assertRaises(CommandExecutionError):
            pool.restart("Web")
        with self.assertRaises(CommandExecutionError):
            pool.start("Web")

    def test_creation_state_and_failed_runtime(self):
        self.run.side_effect = [None]
        self.assertEqual(pool.set_("Web", state="Stopped", test=True)["changes"]["state"],
                         {"old": None, "new": "Stopped"})
        self.run.side_effect = [self.row, {"accepted": True}, self.row]
        with self.assertRaises(CommandExecutionError):
            pool.stop("Web")
    def test_removal_guards_and_verification(self):
        busy = dict(self.row, applications=[{"site": "Web", "path": "/"}])
        self.run.side_effect = [busy, None, self.row, self.row, {"committed": True}, None]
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
            self.run.side_effect = [None, self.row, None]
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
