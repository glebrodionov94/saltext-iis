from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_delegation as mod
from saltext.iis.states import iis_delegation as state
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
    inherited = {"override_mode": "Inherit", "effective": "Allow", "locked": False}

    def test_inheritance(self):
        self.call.return_value = self.inherited
        self.assertEqual(mod.get(self.section), self.inherited)
        self.assertTrue(mod.test(self.section, "Allow"))
        self.assertEqual(mod.set_(self.section, "Allow"), {"changes": {}})
        plan = {"changes": {"effective": {"old": "Allow", "new": "Deny"}}}
        self.assertEqual(mod.set_(self.section, "Deny", test=True), plan)
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        after = dict(self.inherited, effective="Deny", override_mode="Deny")
        self.call.side_effect = [self.inherited, True, after]
        self.assertEqual(mod.set_(self.section, "Deny"), plan)
        self.call.side_effect = [self.inherited, True, self.inherited]
        with self.assertRaises(CommandExecutionError):
            mod.set_(self.section, "Deny")

    def test_fail_closed(self):
        for args in [(self.section, "Inherit"), ("system.webServer/*", "Deny"),
                     ("system.webServer/sites", "Allow"), (self.section, True)]:
            with self.assertRaises(SaltInvocationError):
                mod.set_(*args)
        self.call.assert_not_called()
        for row in [None, dict(self.inherited, effective="Inherit"), dict(self.inherited, locked=True)]:
            self.call.return_value = row
            with self.assertRaises(CommandExecutionError):
                mod.set_(self.section, "Deny", location="Site")
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))

    def test_state(self):
        with patch.object(state, "__opts__", {}, create=True), patch.object(
            state, "__salt__", {"iis_delegation.set": mod.set_}, create=True
        ):
            adapter = self.enter_patch("state")
            state.configured("label", self.section, "Deny", "Site")
            adapter.assert_called_with("label", {}, mod.set_, section=self.section,
                                       override_mode="Deny", location="Site")
