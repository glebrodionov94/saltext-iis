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
        self.assertEqual(mod.get_many({self.section: ["enabled"]})["settings"], before)
        self.assertEqual(mod.get(self.section, "enabled")["value"], False)
        self.assertTrue(mod.test(self.section, "enabled", False))
        scope = {"configuration_scope": "apphost"}
        pair = {"old": False, "new": True}
        change = {"identity": {"scope": scope, "section": self.section, "attribute": "enabled"},
                  "value": pair}
        batch = {"identity": {"scope": scope}, "settings": {self.section: {"enabled": pair}}}
        self.assertEqual(mod.set_many(after, test=True), backend.outcome(batch, True))
        self.assertEqual(mod.set_many(before), backend.outcome({}, False))
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        self.call.side_effect = [before, True, after]
        self.assertEqual(mod.set_(self.section, "enabled", True), backend.outcome(change, False))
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
                                            attribute="enabled", value=False, scope=None)
            state.batch_configured("label", {}, {"site": "Demo"})
            adapter.assert_called_with("label", state.__opts__, mod.set_many, settings={}, scope={"site": "Demo"})

    filtering = "system.webServer/security/requestFiltering"

    def test_request_limits_batch(self):
        limits = {"requestLimits.maxAllowedContentLength": 30000000,
                  "requestLimits.maxUrl": 4096, "requestLimits.maxQueryString": 2048,
                  "allowDoubleEscaping": False}
        before = {self.filtering: limits}
        after = {self.filtering: {**limits, "requestLimits.maxAllowedContentLength": 4294967295,
                                  "requestLimits.maxQueryString": 0}}
        self.call.return_value = before
        plan = mod.set_many(after, scope={"site": "Site", "application": "/app"}, test=True)
        self.assertEqual(plan["changes"]["settings"][self.filtering], {
            "requestLimits.maxAllowedContentLength": {"old": 30000000, "new": 4294967295},
            "requestLimits.maxQueryString": {"old": 2048, "new": 0},
        })
        self.call.side_effect = [before, True, after, after]
        self.assertEqual(mod.set_many(after, scope={"site": "Site", "application": "/app"})["changes"], plan["changes"])
        self.assertEqual(mod.set_many(after, scope={"site": "Site", "application": "/app"}), backend.outcome({}, False))
        writes = [a.args[1] for a in self.call.call_args_list if "CommitChanges" in a.args[0]]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0]["location"], "Site/app")
        self.assertEqual(len(writes[0]["changes"]), 2)

    def test_limit_types_and_ownership(self):
        key = "requestLimits.maxUrl"
        for bad in [True, False, -1, 2**32, 1.0, "1", None]:
            with self.assertRaises(SaltInvocationError):
                mod.set_many({self.section: {"enabled": True}, self.filtering: {key: bad}})
        for section, attr in [(self.section, key), (self.filtering, "requestLimits.headerLimits"),
                              (self.filtering + "/requestLimits", "maxUrl"),
                              ("system.webServer/security/access", "sslFlags"),
                              (self.filtering, "verbs.allowed"), (self.filtering, [])]:
            with self.assertRaises(SaltInvocationError):
                mod.get(section, attr)
        self.call.assert_not_called()
        for bad in [True, -1, 2**32, 1.0, "1", None]:
            self.call.return_value = {self.filtering: {key: bad}}
            with self.assertRaises(CommandExecutionError):
                mod.test(self.filtering, key, 1)
        self.call.side_effect = [{self.filtering: {key: 0}}, True, {self.filtering: {key: True}}]
        with self.assertRaises(CommandExecutionError):
            mod.set_(self.filtering, key, 1)
