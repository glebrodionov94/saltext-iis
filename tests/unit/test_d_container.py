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
        args = ("AppPools", "Example")
        current = {"queue_length": 1000, "process_model": {"load_user_profile": False}}
        desired = dict(current, queue_length=1500)
        self.assertEqual(mod.get(*args, ["queue_length", "process_model.load_user_profile"])["settings"], current)
        pair = {"old": 1000, "new": 1500}
        delta = {"identity": {"container": "AppPools", "container_name": "Example"},
                 "settings": {"queue_length": pair}}
        self.assertEqual(mod.set_(*args, desired, test=True), backend.outcome(delta, True))
        self.assertEqual(mod.set_(*args, current), backend.outcome({}, False))
        self.assertFalse(any("CommitChanges" in c.args[0] for c in self.call.call_args_list))
        self.call.side_effect = [old, True, new]
        self.assertEqual(mod.set_(*args, desired), backend.outcome(delta, False))
        self.assertEqual(self.call.call_args_list[-2].args[1]["changes"], {"queueLength": pair})
        self.call.side_effect = [old, True, old]
        with self.assertRaises(CommandExecutionError):
            mod.set_(*args, desired)

    def test_validation(self):
        for settings in [{"processModel.password": "secret"}, {"queue_length": True}, {"queueLength": 1000},
                         {"process_model": {"load_user_profile": None}}, {"process_model.max_processes": 1},
                         {"managed_pipeline_mode": "bogus"}, {"auto_start": "1"}]:
            with self.assertRaises(SaltInvocationError):
                mod.set_("AppPools", "Example", settings)
        with self.assertRaises(SaltInvocationError):
            mod.get("Sites", "Example", ["bindings"])
        self.call.assert_not_called()
        self.call.return_value = {"autoStart": True, "password": "hidden"}
        with self.assertRaises(CommandExecutionError) as err:
            mod.get("AppPools", "Example", ["auto_start"])
        self.assertNotIn("hidden", str(err.exception))

    def test_missing_site(self):
        self.call.return_value = {"absent": True}
        self.assertIsNone(mod.get("Sites", "Site", ["server_auto_start"]))
        with self.assertRaises(CommandExecutionError):
            mod.set_("Sites", "Site", {"server_auto_start": True}, test=True)

    def test_state(self):
        with patch.object(state, "__opts__", {}, create=True), patch.object(
            state, "__salt__", {"iis_container.set": mod.set_}, create=True
        ):
            adapter = self.enter_patch("state")
            state.configured("label", "Sites", "Site", {"server_auto_start": True})
            adapter.assert_called_with("label", {}, mod.set_, container_name="Site", container="Sites",
                                       settings={"server_auto_start": True})

    def test_unconfirmed_absence(self):
        for response in [None, {}, {"absent": 1}]:
            self.call.return_value = response
            with self.assertRaises(CommandExecutionError):
                mod.get("Sites", "Example", ["server_auto_start"])

    def test_numeric_schema_boundaries(self):
        for container, key, path, low, high in [
            ("Sites", "limits.maxBandwidth", "limits.max_bandwidth", 1024, 4294967295),
            ("Sites", "limits.maxConnections", "limits.max_connections", 0, 4294967295),
            ("AppPools", "processModel.maxProcesses", "process_model.max_processes", 0, 2147483647),
            ("AppPools", "queueLength", "queue_length", 10, 65535),
        ]:
            def nested(value):
                parent, _, name = path.rpartition(".")
                return {parent: {name: value}} if parent else {name: value}

            with self.subTest(key=key):
                self.call.reset_mock()
                for invalid in [True, float(low), str(high), low - 1, high + 1]:
                    with self.assertRaises(SaltInvocationError):
                        mod.set_(container, "Demo", nested(invalid), test=True)
                self.call.assert_not_called()
                self.call.return_value = {key: low}
                self.assertEqual(mod.set_(container, "Demo", nested(high), test=True)["changes"]["settings"],
                                 nested({"old": low, "new": high}))
                self.call.return_value = {key: high + 1}
                with self.assertRaises(CommandExecutionError):
                    mod.get(container, "Demo", [path])

    def test_container_does_not_own_request_filtering(self):
        for container in ("Sites", "AppPools"):
            for key in ("requestLimits.maxUrl", "limits.maxQueryString", "sslFlags", "logFile.directory"):
                with self.assertRaises(SaltInvocationError):
                    mod.set_(container, "Demo", {key: 1})
        self.call.assert_not_called()
