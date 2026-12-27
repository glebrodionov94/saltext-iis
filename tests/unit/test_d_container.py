from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_container as mod
from saltext.iis.states import iis_container as state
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

    def test_partial_update(self):
        old = {"queueLength": 1000, "processModel.loadUserProfile": False}
        new = dict(old, queueLength=1500)
        self.call.return_value = old
        args = ("Example", "AppPools")
        self.assertEqual(mod.get(*args, list(old)), old)
        delta = {"changes": {"queueLength": {"old": 1000, "new": 1500}}}
        self.assertEqual(mod.set_(*args, new, test=True), delta)
        self.assertEqual(mod.set_(*args, old), {"changes": {}})
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        self.call.side_effect = [old, True, new]
        self.assertEqual(mod.set_(*args, new), delta)
        self.assertEqual(self.call.call_args_list[-2].args[1]["changes"], delta["changes"])
        self.call.side_effect = [old, True, old]
        with self.assertRaises(CommandExecutionError):
            mod.set_(*args, new)

    def test_validation(self):
        for settings in [{"processModel.password": "secret"}, {"queueLength": True}, {},
                         {"managedPipelineMode": "bogus"}, {"autoStart": "1"}]:
            with self.assertRaises(SaltInvocationError):
                mod.set_("Example", "AppPools", settings)
        with self.assertRaises(SaltInvocationError):
            mod.get("Example", "Sites", ["bindings"])
        self.call.assert_not_called()
        self.call.return_value = {"autoStart": True, "password": "hidden"}
        with self.assertRaises(CommandExecutionError) as err:
            mod.get("Example", "AppPools", ["autoStart"])
        self.assertNotIn("hidden", str(err.exception))

    def test_missing_site(self):
        self.call.return_value = {"absent": True}
        self.assertIsNone(mod.get("Site", "Sites", ["serverAutoStart"]))
        with self.assertRaises(CommandExecutionError):
            mod.set_("Site", "Sites", {"serverAutoStart": True}, test=True)

    def test_state(self):
        with patch.object(state, "__opts__", {}, create=True), patch.object(
            state, "__salt__", {"iis_container.set": mod.set_}, create=True
        ):
            adapter = self.enter_patch("state")
            state.configured("label", "Site", "Sites", {"serverAutoStart": True})
            adapter.assert_called_with("label", {}, mod.set_, name="Site", container="Sites",
                                       settings={"serverAutoStart": True})
    def test_unconfirmed_absence(self):
        for response in [None, {}, {"absent": 1}]:
            self.call.return_value = response
            with self.assertRaises(CommandExecutionError):
                mod.get("Example", "Sites", ["serverAutoStart"])

    def test_numeric_schema_boundaries(self):
        for container, key, low, high in [
            ("Sites", "limits.maxBandwidth", 1024, 4294967295),
            ("Sites", "limits.maxConnections", 0, 4294967295),
            ("AppPools", "processModel.maxProcesses", 0, 2147483647),
            ("AppPools", "queueLength", 10, 65535),
        ]:
            with self.subTest(key=key):
                self.call.reset_mock()
                for invalid in [True, float(low), str(high), low - 1, high + 1]:
                    with self.assertRaises(SaltInvocationError):
                        mod.set_("Demo", container, {key: invalid}, test=True)
                self.call.assert_not_called()
                self.call.return_value = {key: low}
                self.assertEqual(mod.set_("Demo", container, {key: high}, test=True),
                                 {"changes": {key: {"old": low, "new": high}}})
                self.call.return_value = {key: high + 1}
                with self.assertRaises(CommandExecutionError):
                    mod.get("Demo", container, [key])

    def test_container_does_not_own_request_filtering(self):
        for container in ("Sites", "AppPools"):
            for key in ("requestLimits.maxUrl", "limits.maxQueryString", "sslFlags", "logFile.directory"):
                with self.assertRaises(SaltInvocationError):
                    mod.set_("Demo", container, {key: 1})
        self.call.assert_not_called()
