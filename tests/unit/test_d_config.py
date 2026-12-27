from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_config as mod
from saltext.iis.states import iis_config as state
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

    section = "system.webServer/directoryBrowse"

    def test_batch(self):
        before = {self.section: {"enabled": False}}
        after = {self.section: {"enabled": True}}
        self.call.return_value = before
        self.assertEqual(mod.get_many({self.section: ["enabled"]}), before)
        self.assertEqual(mod.get(self.section, "enabled"), before[self.section])
        self.assertTrue(mod.test(self.section, "enabled", False))
        change = {"changes": {self.section + "/enabled": {"old": False, "new": True}}}
        self.assertEqual(mod.set_many(after, test=True), change)
        self.assertEqual(mod.set_many(before), {"changes": {}})
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        self.call.side_effect = [before, True, after]
        self.assertEqual(mod.set_(self.section, "enabled", True), change)
        self.assertIn("CommitChanges", self.call.call_args_list[-2].args[0])
        self.call.side_effect = [before, True, before]
        with self.assertRaises(CommandExecutionError):
            mod.set_many(after)

    def test_reject_unsafe(self):
        for args in [(self.section, "password", True), (self.section, "enabled", 1),
                     ("appSettings", "value", "secret"), (self.section, "enabled", None)]:
            with self.assertRaises(SaltInvocationError):
                mod.set_(*args)
        for location in ["", "../site", "*", "site/../child", False]:
            with self.assertRaises(SaltInvocationError):
                mod.get(self.section, "enabled", location)
        self.call.assert_not_called()

    def test_state(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_config.set": mod.set_, "iis_config.set_many": mod.set_many}, create=True
        ):
            adapter = self.enter_patch("state")
            state.configured("label", self.section, "enabled", False)
            adapter.assert_called_once_with("label", state.__opts__, mod.set_, section=self.section,
                                            attribute="enabled", value=False, location=None)
            state.batch_configured("label", {}, "Demo")
            adapter.assert_called_with("label", state.__opts__, mod.set_many, settings={}, location="Demo")
