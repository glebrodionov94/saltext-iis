from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend
from saltext.iis.modules import iis_binding as api
from saltext.iis.states import iis_binding as state


def snap(*rows, ssl=None):
    return {"items": list(rows), "ssl": ssl or [], "certs": [], "shared": False,
            "supported_flags": 63, "sites": ["Demo", "Other"]}


HTTP = dict(site="Demo", protocol="http", binding="*:80:", ssl_flags=0)
TLS = dict(site="Demo", protocol="https", binding="*:443:web.test", ssl_flags=1)


WEB = dict(protocol="http", ip_address="*", port=80, host_header="")
SECURE = dict(protocol="https", ip_address="*", port=443, host_header="web.test")


class Binding(TestCase):
    loader = {"iis_binding.create": object(), "iis_binding.remove": object()}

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

    def test_modify_rejects_kelvin_sign_before_backend(self):
        self.run_ps.return_value = snap(dict(HTTP, binding="*:8080:k.test"))
        with self.assertRaises(SaltInvocationError):
            api.modify("Demo", dict(WEB, port=8080, host_header="\u212a.test"), dict(WEB, port=8081), test=True)
        self.run_ps.assert_not_called()

    def test_stale_registration_after_remove_or_move(self):
        stale = snap(ssl=[{"port": 443}])
        moved = snap(dict(TLS, binding="*:8443:web.test"), ssl=stale["ssl"])
        self.run_ps.side_effect = [snap(TLS), True, stale, snap(TLS), True, moved]
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo", SECURE)
        with self.assertRaises(CommandExecutionError):
            api.modify("Demo", SECURE, dict(SECURE, port=8443))
        self.assertEqual(self.run_ps.call_count, 6)

    def test_absent_https_does_not_hide_orphan(self):
        self.run_ps.return_value = snap(ssl=[{"port": 443}])
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo", SECURE)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_https_feature_mask(self):
        options = dict(endpoint=dict(SECURE, host_header="Web.test"), settings={"ssl_flags": 53})
        wanted = dict(TLS, ssl_flags=53)
        self.run_ps.side_effect = [snap(), snap(), True, snap(wanted), snap(wanted), snap(wanted)]
        plan = api.create("Demo", test=True, **options)
        self.assertEqual(plan["changes"]["settings"]["ssl_flags"], {"old": None, "new": 53})
        self.assertIsNone(plan["result"])
        self.assertEqual(api.create("Demo", **options)["changes"], plan["changes"])
        self.assertEqual(api.create("Demo", **options), backend.outcome({}, False))
        with self.assertRaises(CommandExecutionError):
            api.modify("Demo", SECURE, dict(SECURE, host_header=""), test=True)
        self.assertEqual(self.run_ps.call_count, 6)

    def test_https_flags_require_installed_enum(self):
        self.run_ps.return_value = snap()
        with self.assertRaises(CommandExecutionError):
            api.create("Demo", SECURE, {"ssl_flags": 64}, test=True)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_invalid_https_mask(self):
        for flags, host in ((3, "a.test"), (5, ""), (1, "127.0.0.1"), (True, "a.test"),
                            (128, ""), (-1, "a.test")):
            with self.assertRaises(SaltInvocationError):
                api.create("Demo", dict(SECURE, host_header=host), {"ssl_flags": flags})
        self.run_ps.assert_not_called()

    def test_shared_config_blocks_mutation(self):
        self.run_ps.return_value = dict(snap(), shared=True)
        with self.assertRaises(CommandExecutionError):
            api.create("Demo", WEB, test=True)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_inventory(self):
        self.run_ps.return_value = snap(HTTP, TLS)
        self.assertEqual(api.list_("demo"), [
            dict(site="Demo", endpoint=WEB, settings={"ssl_flags": 0}),
            dict(site="Demo", endpoint=SECURE, settings={"ssl_flags": 1})])
        with self.assertRaises(CommandExecutionError):
            api.list_("unknown")
    def test_create(self):
        self.run_ps.side_effect = [snap(), snap(), True, snap(HTTP), snap(HTTP)]
        diff = {"exists": {"old": False, "new": True}, "identity": {"site": "Demo", "endpoint": WEB}}
        self.assertEqual(api.create("Demo", WEB, test=True), backend.outcome(diff, True))
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(api.create("Demo", WEB), backend.outcome(diff, False))
        self.assertEqual(api.create("Demo", WEB), backend.outcome({}, False))
        self.assertEqual(self.run_ps.call_count, 5)

    def test_reject_bad_endpoints(self):
        for options in ({"site": None}, {"port": True}, {"port": 65536}, {"protocol": "ftp"},
                        {"host_header": "x:80"}, {"ip_address": "localhost"}, {"ssl_flags": 1},
                        {"protocol": "https", "ssl_flags": 1}, {"protocol": "https", "ssl_flags": 2},
                        {"test": "false"}):
            with self.subTest(options=options), self.assertRaises(SaltInvocationError):
                fields = dict(options)
                site = fields.pop("site", "Demo")
                preview = fields.pop("test", False)
                flags = fields.pop("ssl_flags", 0)
                api.create(site, dict(WEB, **fields), {"ssl_flags": flags}, test=preview)
        self.run_ps.assert_not_called()

    def test_https_create_guards(self):
        for snapshot in (snap(dict(TLS, site="Other")), snap(ssl=[{"port": 443}]), snap(TLS, TLS)):
            self.run_ps.return_value = snapshot
            with self.assertRaises(CommandExecutionError):
                api.create("Demo", dict(SECURE, host_header="Web.Test"), {"ssl_flags": 1})
        self.assertEqual(self.run_ps.call_count, 3)

    def test_failed_verification(self):
        self.run_ps.side_effect = [snap(), True, snap()]
        with self.assertRaises(CommandExecutionError):
            api.create("Demo", WEB)
        self.assertEqual(self.run_ps.call_count, 3)
    def test_move_remove(self):
        moved = dict(HTTP, binding="[::1]:8080:a.test")
        self.run_ps.side_effect = [snap(HTTP), True, snap(moved), snap(moved), True, snap(), snap()]
        new = dict(WEB, port=8080, ip_address="::1", host_header="a.test")
        result = api.modify("Demo", WEB, dict(new, host_header="A.test"))
        self.assertEqual(result["changes"]["endpoint"], {"old": WEB, "new": new})
        for changed in (True, False):
            result = api.remove("Demo", new)
            self.assertEqual(bool(result["changes"]), changed)
        self.assertEqual(self.run_ps.call_count, 7)

    def test_flag_drift(self):
        self.run_ps.return_value = snap(TLS)
        kwargs = dict(endpoint=dict(SECURE, host_header="Web.test"), test=True)
        self.assertEqual(api.create("Demo", **kwargs), backend.outcome({}, False))
        self.assertEqual(api.create("Demo", settings={"ssl_flags": 0}, **kwargs)["changes"]["settings"]["ssl_flags"]["new"], 0)
        self.assertEqual(self.run_ps.call_count, 2)

    def test_unbind_first(self):
        self.run_ps.return_value = snap(TLS, ssl=[{"port": 443}])
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo", SECURE)
        with self.assertRaises(CommandExecutionError):
            api.modify("Demo", SECURE, dict(SECURE, port=444))
        self.assertEqual(self.run_ps.call_count, 2)

    def test_binding_state(self):
        for func, action in ((state.present, "create"), (state.absent, "remove")):
            self.assertIs(func("label", site="Demo", endpoint=dict(WEB, port=81)), self.state.return_value)
            self.assertEqual(self.state.call_args.args, ("label", state.__opts__, self.loader["iis_binding." + action]))
            self.assertEqual(self.state.call_args.kwargs["endpoint"]["port"], 81)
            self.assertNotIn("test", self.state.call_args.kwargs)
    def test_explicit_unspecified_does_not_target_wildcard(self):
        with self.assertRaises(SaltInvocationError):
            api.remove("Demo", dict(WEB, ip_address="::"))
        self.run_ps.assert_not_called()

    def test_http_does_not_take_over_https(self):
        self.run_ps.return_value = snap(TLS)
        with self.assertRaises(CommandExecutionError):
            api.create("Demo", dict(WEB, port=443), test=True)
    def test_http_does_not_take_over_external_tls(self):
        self.run_ps.return_value = snap(ssl=[{"port": 8172}])
        with self.assertRaises(CommandExecutionError):
            api.create("Demo", dict(WEB, port=8172), test=True)
        self.assertTrue(self.run_ps.call_args.args[1]["tls"])

    def test_malformed_modify_source(self):
        for selector in ("[*]:80:", "*:0:", "*:8080", "::1:80:", b"*:80:"):
            with self.assertRaises(SaltInvocationError):
                api.modify("Demo", selector, dict(WEB, port=81))
        self.run_ps.assert_not_called()

    def test_strict_settings_and_move(self):
        for settings in ({"ssl_flags": None}, {"sslFlags": 1}, {"ssl_flags": False}, []):
            with self.assertRaises(SaltInvocationError):
                api.set_("Demo", SECURE, settings)
        for target in (SECURE, {}, dict(WEB, port=None), dict(WEB, extra=1)):
            with self.assertRaises(SaltInvocationError):
                api.modify("Demo", WEB, target)
        self.run_ps.assert_not_called()

    def test_unknown_mask_is_readable_not_writable(self):
        self.run_ps.return_value = snap(dict(TLS, ssl_flags=128))
        self.assertEqual(api.get("Demo", SECURE)["settings"], {"ssl_flags": 128})
        with self.assertRaises(CommandExecutionError):
            api.set_("Demo", SECURE, {"ssl_flags": 0})
        self.assertEqual(self.run_ps.call_count, 2)
