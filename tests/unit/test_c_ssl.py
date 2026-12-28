from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend
from saltext.iis.modules import iis_ssl as api
from saltext.iis.states import iis_ssl as state


LOCAL = dict(value=104, local=True, locked=False)
INHERITED = dict(value=104, local=False, locked=False)
FLAGS = ["Ssl", "SslNegotiateCert", "SslRequireCert"]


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
        self.assertEqual(api.get("Demo"), {"site": "Demo", "bindings": FLAGS})
        self.assertTrue(api.test("Demo", list(reversed(FLAGS))))
        self.assertIsNone(api.get("Demo"))
        self.assertFalse(api.test("Demo", FLAGS))

    def test_validate(self):
        for flags in (None, "Ssl", ["SslRequireCert"], ["Ssl128"], ["Ssl", ""], ["bogus"], [True]):
            with self.assertRaises(SaltInvocationError):
                api.test("Demo", flags)
        self.run_ps.assert_not_called()
    def test_set_and_revert(self):
        self.run_ps.side_effect = [INHERITED, INHERITED, True, LOCAL, LOCAL, LOCAL, True, INHERITED, INHERITED]
        preview = api.set_("Demo", FLAGS, test=True)
        self.assertEqual(preview["changes"]["bindings"], {"old": None, "new": FLAGS})
        self.assertEqual(api.set_("Demo", FLAGS), preview)
        self.assertEqual(api.set_("Demo", FLAGS), {"changes": {}})
        self.assertEqual(api.remove("Demo")["changes"]["bindings"], {"old": FLAGS, "new": None})
        self.assertEqual(api.remove("Demo"), {"changes": {}})
        self.assertEqual(self.run_ps.call_count, 9)

    def test_explicit_none(self):
        self.run_ps.return_value = LOCAL
        self.assertEqual(api.set_("Demo", [], test=True)["changes"]["bindings"]["new"], [])
        self.assertEqual(self.run_ps.call_count, 1)

    def test_locked_or_unconfirmed(self):
        self.run_ps.side_effect = [dict(LOCAL, locked=True), LOCAL, True, LOCAL]
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo", test=True)
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo")
        self.assertEqual(self.run_ps.call_count, 4)

    def test_ssl_states(self):
        for func, action, kwargs in ((state.present, "set", {"bindings": FLAGS}), (state.absent, "remove", {})):
            self.assertIs(func("label", site="Demo", **kwargs), self.state.return_value)
            self.assertEqual(self.state.call_args.args, ("label", state.__opts__, self.loader["iis_ssl." + action]))
            self.assertEqual(self.state.call_args.kwargs, dict(site="Demo", **kwargs))
