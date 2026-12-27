from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_config_collection as mod
from saltext.iis.states import iis_config_collection as state
from saltext.iis.utils import backend


class Resource(TestCase):
    def setUp(self):
        def check(value):
            if not isinstance(value, bool):
                raise SaltInvocationError("test must be boolean")

        self.call = self.enter_patch("run")
        self.enter_patch("locked")
        self.enter_patch("check_test").side_effect = check

    def enter_patch(self, name):
        p = patch.object(backend, name, create=True)
        self.addCleanup(p.stop)
        return p.start()

    row = {"key": "TRACE", "allowed": False, "local": True}

    def test_collection_lifecycle(self):
        self.call.return_value = {"absent": True}
        self.assertIsNone(mod.get("verbs", "TRACE"))
        change = {"changes": {"entry": {"old": None, "new": self.row}}}
        self.assertEqual(mod.set_("verbs", "TRACE", False, test=True), change)
        self.assertEqual(mod.remove("verbs", "TRACE"), {"changes": {}})
        self.call.return_value = self.row
        self.assertTrue(mod.test("verbs", "TRACE", False))
        self.assertEqual(mod.set_("verbs", "TRACE", False), {"changes": {}})
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        self.call.side_effect = [{"absent": True}, True, self.row, self.row, True, {"absent": True}]
        self.assertEqual(mod.set_("verbs", "TRACE", False), change)
        self.assertEqual(mod.remove("verbs", "TRACE")["changes"]["entry"]["old"], self.row)
        self.call.side_effect = [self.row, True, self.row]
        with self.assertRaises(CommandExecutionError):
            mod.set_("verbs", "TRACE", True)

    def test_refuse_inherited(self):
        self.call.return_value = dict(self.row, local=False)
        self.assertTrue(mod.test("verbs", "TRACE", False, location="Site"))
        with self.assertRaises(CommandExecutionError):
            mod.remove("verbs", "TRACE", location="Site")
        with self.assertRaises(CommandExecutionError):
            mod.set_("verbs", "TRACE", True, location="Site", test=True)
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))

    def test_single_key_and_validation(self):
        for args in [("verbs", "TRACE"), ("verbs", "*", False), ("hiddenSegments", "x", False),
                     ("customHeaders", "Authorization", True), ("fileExtensions", "../x", True)]:
            with self.assertRaises(SaltInvocationError):
                mod.set_(*args)
        self.call.assert_not_called()
        self.call.return_value = {"absent": True}
        new = mod.set_("hiddenSegments", "appsettings.json", test=True)["changes"]["entry"]["new"]
        self.assertEqual(new, {"key": "appsettings.json", "local": True})

    def test_states(self):
        with patch.object(state, "__opts__", {}, create=True), patch.object(state, "__salt__", {
            "iis_config_collection.set": mod.set_, "iis_config_collection.remove": mod.remove
        }, create=True):
            adapter = self.enter_patch("state")
            state.present("label", "verbs", "TRACE", False)
            adapter.assert_called_with("label", {}, mod.set_, collection="verbs", key="TRACE", allowed=False, location=None)
            state.absent("label", "verbs", "TRACE")
            adapter.assert_called_with("label", {}, mod.remove, collection="verbs", key="TRACE", location=None)
    def test_unconfirmed_absence(self):
        for response in [None, {}, {"absent": 1}]:
            self.call.return_value = response
            with self.assertRaises(CommandExecutionError):
                mod.get("verbs", "TRACE")
