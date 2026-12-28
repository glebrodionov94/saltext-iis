from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend
from saltext.iis.modules import iis_ssl as api
from saltext.iis.states import iis_ssl as state


LOCAL = dict(site="Demo", value=104, local=True, locked=False)
INHERITED = dict(site="Demo", value=104, local=False, locked=False)
FLAGS = ["Ssl", "SslNegotiateCert", "SslRequireCert"]
SETTINGS = {"access_flags": FLAGS}


class Access(TestCase):
    loader = {"iis_ssl.set": object(), "iis_ssl.remove": object()}

    def setUp(self):
        def validate(value):
            if type(value) is not bool:
                raise SaltInvocationError("test")
        for attr in ("locked", "run", "state", "check_test"):
            patcher = mock.patch.object(backend, attr, create=True)
            setattr(self, "run_ps" if attr == "run" else attr, patcher.start())
            self.addCleanup(patcher.stop)
        self.check_test.side_effect = validate
        for key, value in (("__opts__", {"test": True}), ("__salt__", self.loader)):
            patcher = mock.patch.object(state, key, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_explicit_vs_inherited(self):
        self.run_ps.side_effect = [LOCAL, LOCAL, INHERITED, INHERITED]
        self.assertEqual(api.get("Demo"), {"site": "Demo", "settings": SETTINGS, "meta": {"view": "local"}})
        self.assertTrue(api.test("Demo", {"access_flags": list(reversed(FLAGS))}))
        self.assertIsNone(api.get("Demo"))
        self.assertFalse(api.test("Demo", SETTINGS))

    def test_validate(self):
        for flags in (None, "Ssl", ["SslRequireCert"], ["Ssl128"], ["Ssl", ""], ["bogus"], [True], [""], ("Ssl",)):
            with self.assertRaises(SaltInvocationError):
                api.test("Demo", {"access_flags": flags})
        self.run_ps.assert_not_called()
    def test_set_and_revert(self):
        self.run_ps.side_effect = [INHERITED, INHERITED, True, LOCAL, LOCAL, LOCAL, True, INHERITED, INHERITED]
        preview = api.set_("Demo", SETTINGS, test=True)
        self.assertIsNone(preview["result"])
        self.assertEqual(preview["changes"]["identity"], {"site": "Demo"})
        self.assertEqual(preview["changes"]["exists"], {"old": False, "new": True})
        self.assertEqual(preview["changes"]["origins"]["access_flags"], {"old": "inherited", "new": "local"})
        self.assertEqual(preview["changes"]["settings"]["access_flags"], {"old": None, "new": FLAGS})
        self.assertEqual(api.set_("Demo", SETTINGS)["changes"], preview["changes"])
        self.assertEqual(api.set_("Demo", SETTINGS), backend.outcome({}, False))
        self.assertEqual(api.remove("Demo")["changes"]["settings"]["access_flags"], {"old": FLAGS, "new": None})
        self.assertEqual(api.remove("Demo"), backend.outcome({}, False))
        self.assertEqual(self.run_ps.call_count, 9)

    def test_explicit_none(self):
        self.run_ps.return_value = LOCAL
        self.assertEqual(api.set_("Demo", {"access_flags": []}, test=True)["changes"]["settings"]["access_flags"]["new"], [])
        self.assertEqual(self.run_ps.call_count, 1)

    def test_locked_or_unconfirmed(self):
        self.run_ps.side_effect = [dict(LOCAL, locked=True), LOCAL, True, LOCAL]
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo", test=True)
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo")
        self.assertEqual(self.run_ps.call_count, 4)

    def test_ssl_states(self):
        for func, action, kwargs in ((state.present, "set", {"settings": SETTINGS}), (state.absent, "remove", {})):
            self.assertIs(func("label", site="Demo", **kwargs), self.state.return_value)
            self.assertEqual(self.state.call_args.args, ("label", state.__opts__, self.loader["iis_ssl." + action]))
            self.assertEqual(self.state.call_args.kwargs, dict(site="Demo", **kwargs))

    def test_empty_settings_do_not_clear_policy(self):
        self.run_ps.side_effect = [LOCAL, LOCAL, INHERITED, INHERITED]
        self.assertTrue(api.test("Demo", {}))
        self.assertEqual(api.set_("Demo", {}), backend.outcome({}, False))
        self.assertFalse(api.test("Demo", {}))
        with self.assertRaises(SaltInvocationError):
            api.set_("Demo", {})
        self.assertEqual(self.run_ps.call_count, 4)

    def test_explicit_zero_distinct_from_inheritance(self):
        local = dict(LOCAL, value=0)
        self.run_ps.return_value = [dict(local, site="Demo"), dict(INHERITED, site="Other")]
        self.assertEqual(api.list_(), [{"site": "Demo", "settings": {"access_flags": []},
                                       "meta": {"view": "local"}}])
        self.run_ps.return_value = local
        self.assertTrue(api.test("Demo", {"access_flags": []}))
        self.assertEqual(api.remove("Demo", test=True)["changes"]["origins"]["access_flags"],
                         {"old": "local", "new": "inherited"})

    def test_missing_site_read_does_not_authorize_mutation(self):
        self.run_ps.return_value = {"missing": True}
        self.assertIsNone(api.get("Demo"))
        self.assertFalse(api.test("Demo", SETTINGS))
        with self.assertRaises(CommandExecutionError):
            api.set_("Demo", SETTINGS)
        self.assertEqual(self.run_ps.call_count, 3)

    def test_unknown_settings_rejected(self):
        for fields in ({"bindings": FLAGS}, {"ssl_flags": 0}, [], FLAGS):
            with self.assertRaises(SaltInvocationError):
                api.set_("Demo", fields)
        self.run_ps.assert_not_called()

    def test_provider_site_casing_is_preserved(self):
        self.run_ps.return_value = dict(LOCAL, site="Demo")
        self.assertEqual(api.get("demo")["site"], "Demo")
        self.run_ps.return_value = dict(LOCAL, site="Other")
        with self.assertRaises(CommandExecutionError):
            api.get("demo")
