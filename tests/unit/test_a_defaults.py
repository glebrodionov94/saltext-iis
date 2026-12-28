"""Server-wide pool defaults use the same validated projection as pools."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_apppool_defaults as defaults
from saltext.iis.states import iis_apppool_defaults as state
from saltext.iis.utils import backend


class DefaultsTest(unittest.TestCase):
    def setUp(self):
        run = patch.object(backend, "run", create=True)
        self.run = run.start()
        self.addCleanup(run.stop)
        lock = patch.object(backend, "locked", nullcontext, create=True)
        lock.start()
        self.addCleanup(lock.stop)
        self.before = {"managedRuntimeVersion": "v4.0", "processModel.identityType": "LocalService"}
        self.after = dict(self.before, managedRuntimeVersion="")

    def test_singleton_and_comparison(self):
        self.run.return_value = self.before
        self.assertEqual(defaults.get(), {"settings": {
            "managed_runtime_version": "v4.0", "process_model": {"identity_type": "LocalService"}
        }, "meta": {"view": "effective"}})
        self.assertTrue(defaults.test({"process_model": {"identity_type": "LocalService"}}))
        self.assertFalse(defaults.test({"managed_runtime_version": ""}))
        with self.assertRaises(SaltInvocationError):
            defaults.test({})
        self.run.return_value = None
        with self.assertRaises(CommandExecutionError):
            defaults.get()

    def test_selective_write_and_preview(self):
        wanted = {"managed_runtime_version": ""}
        self.run.side_effect = [self.before, self.before, {"committed": True}, self.after, self.after]
        plan = defaults.set_(wanted, test=True)
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(plan["changes"], {"settings": {"managed_runtime_version": {"old": "v4.0", "new": ""}}})
        self.assertEqual(defaults.set_(wanted)["changes"], plan["changes"])
        self.assertEqual(self.run.call_args_list[2].args[1]["updates"], {"managedRuntimeVersion": ""})
        self.assertIn("ApplicationPoolDefaults", self.run.call_args_list[2].args[0])
        self.assertEqual(defaults.set_(wanted)["changes"], {})
        self.assertEqual(self.run.call_count, 5)

    def test_failed_write(self):
        with self.assertRaises(SaltInvocationError):
            defaults.set_({"process_model": {"password": "hidden"}})
        self.run.assert_not_called()
        self.run.side_effect = [self.before, {"committed": True}, self.before]
        with self.assertRaises(CommandExecutionError):
            defaults.set_({"managed_runtime_version": ""})

    def test_state(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_apppool_defaults.set": defaults.set_}, create=True
        ):
            self.run.side_effect = [self.before, self.after]
            wanted = {"managed_runtime_version": ""}
            self.assertIsNone(state.configured("defaults", wanted)["result"])
            self.assertTrue(state.configured("defaults", wanted)["result"])

    def test_default_schedule_update_preserves_omitted_fields(self):
        key = "recycling.periodicRestart.schedule"
        before = {key: ["01:00:00"], "managedRuntimeVersion": "", "autoStart": False}
        after = dict(before, **{key: []})
        self.run.side_effect = [before, before, {"committed": True}, after, after]
        desired = {"managed_runtime_version": "", "recycling": {"periodic_restart": {"schedule": []}}}
        plan = defaults.set_(desired, test=True)
        self.assertEqual(plan["changes"]["settings"]["recycling"]["periodic_restart"]["schedule"],
                         {"old": ["01:00:00"], "new": []})
        self.assertEqual(defaults.set_(desired)["changes"], plan["changes"])
        request = self.run.call_args_list[2].args[1]
        self.assertEqual(request["updates"], {key: []})
        self.assertEqual(request["expected"], {key: ["01:00:00"], "managedRuntimeVersion": ""})
        self.assertEqual(defaults.set_(desired)["changes"], {})
        self.assertEqual(self.run.call_count, 5)

    def test_default_numeric_acknowledgement_is_not_success(self):
        self.run.side_effect = [self.before, {"committed": 1}, self.after]
        with self.assertRaises(CommandExecutionError):
            defaults.set_({"managed_runtime_version": ""})
        self.assertEqual(self.run.call_count, 2)
