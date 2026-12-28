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
        change = {
            "identity": {"collection": "verbs", "key": "TRACE", "scope": {"configuration_scope": "apphost"}},
            "exists": {"old": False, "new": True},
            "settings": {"allowed": {"old": None, "new": False}},
        }
        self.assertEqual(mod.set_("verbs", "TRACE", {"allowed": False}, test=True), backend.outcome(change, True))
        self.assertEqual(mod.remove("verbs", "TRACE"), backend.outcome({}, False))
        self.call.return_value = self.row
        self.assertTrue(mod.test("verbs", "TRACE", {"allowed": False}))
        self.assertEqual(mod.set_("verbs", "TRACE", {"allowed": False}), backend.outcome({}, False))
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        self.call.side_effect = [{"absent": True}, True, self.row, self.row, True, {"absent": True}]
        self.assertEqual(mod.set_("verbs", "TRACE", {"allowed": False}), backend.outcome(change, False))
        self.assertEqual(mod.remove("verbs", "TRACE")["changes"]["exists"], {"old": True, "new": False})
        self.call.side_effect = [self.row, True, self.row]
        with self.assertRaises(CommandExecutionError):
            mod.set_("verbs", "TRACE", {"allowed": True})

    def test_refuse_inherited(self):
        self.call.return_value = dict(self.row, local=False)
        self.assertTrue(mod.test("verbs", "TRACE", {"allowed": False}, scope={"site": "Site"}))
        with self.assertRaises(CommandExecutionError):
            mod.remove("verbs", "TRACE", scope={"site": "Site"})
        with self.assertRaises(CommandExecutionError):
            mod.set_("verbs", "TRACE", {"allowed": True}, scope={"site": "Site"}, test=True)
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))

    def test_single_key_and_validation(self):
        for args in [("verbs", "TRACE", {"allowed": None}), ("verbs", "*", {"allowed": False}),
                     ("hiddenSegments", "x", {"allowed": False}),
                     ("customHeaders", "Authorization", {"allowed": True}), ("fileExtensions", "../x", {"allowed": True})]:
            with self.assertRaises(SaltInvocationError):
                mod.set_(*args)
        self.call.assert_not_called()
        self.call.return_value = {"absent": True}
        with self.assertRaises(SaltInvocationError):
            mod.set_("verbs", "TRACE", test=True)
        new = mod.set_("hiddenSegments", "appsettings.json", test=True)["changes"]
        self.assertEqual(new["identity"]["key"], "appsettings.json")
        self.assertEqual(new["exists"], {"old": False, "new": True})

    def test_states(self):
        with patch.object(state, "__opts__", {}, create=True), patch.object(state, "__salt__", {
            "iis_config_collection.set": mod.set_, "iis_config_collection.remove": mod.remove
        }, create=True):
            adapter = self.enter_patch("state")
            state.present("label", "verbs", "TRACE", {"allowed": False})
            adapter.assert_called_with("label", {}, mod.set_, collection="verbs", key="TRACE", settings={"allowed": False}, scope=None)
            state.absent("label", "verbs", "TRACE")
            adapter.assert_called_with("label", {}, mod.remove, collection="verbs", key="TRACE", scope=None)

    def test_unconfirmed_absence(self):
        for response in [None, {}, {"absent": 1}]:
            self.call.return_value = response
            with self.assertRaises(CommandExecutionError):
                mod.get("verbs", "TRACE")

    def test_header_size_limit(self):
        args = ("headerLimits", "X-Trace")
        row = {"key": "x-trace", "size_limit": 4096, "local": True}
        new = dict(row, size_limit=4294967295)
        self.call.return_value = row
        self.assertTrue(mod.test(*args, settings={"size_limit": 4096}))
        plan = mod.set_(*args, settings={"size_limit": 4294967295}, test=True)
        self.assertEqual(plan["changes"]["settings"], {"size_limit": {"old": 4096, "new": 4294967295}})
        self.assertEqual(plan["changes"]["identity"]["key"], row["key"])
        self.call.side_effect = [row, True, new, new, new, True, {"absent": True}]
        self.assertEqual(mod.set_(*args, settings={"size_limit": 4294967295})["changes"], plan["changes"])
        self.assertEqual(mod.set_(*args, settings={"size_limit": 4294967295}), backend.outcome({}, False))
        self.assertEqual(mod.remove(*args)["changes"]["exists"], {"old": True, "new": False})
        self.assertEqual(sum("CommitChanges" in a.args[0] for a in self.call.call_args_list), 2)

    def test_header_ownership(self):
        for collection, key, allowed, size in [
            ("verbs", "TRACE", True, 1), ("hiddenSegments", "abc", None, 1),
            ("headerLimits", "Cookie", False, 1), ("headerLimits", "X: 2", None, 1),
            ("headerLimits", "X", None, None), ("headerLimits", "X", None, True),
            ("headerLimits", "X", None, -1), ("headerLimits", "X", None, 2**32),
            ("headerLimits", "X", None, "4"), ("headerLimits", "X", None, 1.0),
        ]:
            with self.assertRaises(SaltInvocationError):
                values = {"size_limit": size}
                if allowed is not None:
                    values["allowed"] = allowed
                mod.set_(collection, key, settings=values)
        self.call.assert_not_called()
        args = ("headerLimits", "Cookie")
        row = {"key": "Cookie", "size_limit": 1, "local": False}
        self.call.return_value = row
        self.assertEqual(mod.set_(*args, settings={"size_limit": 1}), backend.outcome({}, False))
        with self.assertRaises(CommandExecutionError):
            mod.set_(*args, settings={"size_limit": 0})
        with self.assertRaises(CommandExecutionError):
            mod.remove(*args)
        for bad in [True, -1, 2**32, 1.0, "1", None]:
            self.call.return_value = dict(row, size_limit=bad)
            with self.assertRaises(CommandExecutionError):
                mod.get(*args)
        self.assertFalse(any("CommitChanges" in a.args[0] for a in self.call.call_args_list))

    def test_header_state_preview(self):
        self.call.return_value = {"absent": True}
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_config_collection.set": mod.set_}, create=True
        ):
            result = state.present("label", "headerLimits", "Cookie", scope={"site": "Site"}, settings={"size_limit": 0})
        self.assertIsNone(result["result"])
        self.assertEqual(result["changes"]["settings"]["size_limit"], {"old": None, "new": 0})
        self.assertEqual(self.call.call_count, 1)

    def test_masked_parent_is_not_a_free_key(self):
        self.call.return_value = {"absent": True, "shadowed": True}
        args = ("headerLimits", "Cookie")
        self.assertIsNone(mod.get(*args, scope={"site": "Site"}))
        self.assertEqual(mod.remove(*args, scope={"site": "Site"}), backend.outcome({}, False))
        for preview in (True, False):
            with self.assertRaises(CommandExecutionError):
                mod.set_(*args, scope={"site": "Site"}, settings={"size_limit": 4096}, test=preview)
        self.assertFalse(any("CommitChanges" in a.args[0] for a in self.call.call_args_list))
        for bad in [{"absent": True, "shadowed": 1}, {"absent": True, "other": True}]:
            self.call.return_value = bad
            with self.assertRaises(CommandExecutionError):
                mod.get(*args, scope={"site": "Site"})
