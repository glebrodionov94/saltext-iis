from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend
from saltext.iis.modules import iis_certificate as api
from saltext.iis.states import iis_certificate as state


TLS = dict(site="Demo", protocol="https", binding="*:443:", ssl_flags=0)
HASH = "01" * 20
ENDPOINT = dict(protocol="https", ip_address="*", port=443, host_header="")
SNI = dict(ENDPOINT, host_header="web.test")
CERT = {"thumbprint": HASH}
REG = dict(port=443, ip="0.0.0.0", host_name="", thumbprint=HASH, store="MY",
           default_flags=0, app_id="4dc3e181-e14b-4a21-b022-59fc669b0914")


def snap(*ssl, endpoints=None):
    certs = [{k: r[k] for k in ("port", "thumbprint", "store")} for r in ssl]
    return {"items": [TLS] if endpoints is None else endpoints, "ssl": list(ssl),
            "certs": certs, "shared": False, "supported_flags": 63, "sites": ["Demo", "Other"], "exclusive": True}


class Certificate(TestCase):
    loader = {"iis_certificate.bind": object(), "iis_certificate.unbind": object()}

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

    def test_refuse_shared_http_sys_even_with_our_app_id(self):
        from saltext.iis.utils import c_certificate
        owned = dict(REG, app_id=c_certificate.identity(TLS))
        for inventory in (dict(snap(owned), exclusive=False), dict(snap(owned), exclusive=None)):
            self.run_ps.return_value = inventory
            with self.assertRaises(CommandExecutionError):
                api.unbind("Demo", ENDPOINT, CERT, test=True)
            with self.assertRaises(CommandExecutionError):
                api.unbind("Demo", ENDPOINT, CERT)
        self.assertEqual(self.run_ps.call_count, 4)
        self.assertTrue(all("before" not in call.args[1] for call in self.run_ps.call_args_list))

    def test_refuse_reserved_port_on_bind(self):
        self.run_ps.side_effect = [dict(snap(), exclusive=False), True]
        with self.assertRaises(CommandExecutionError):
            api.bind("Demo", ENDPOINT, CERT, test=True)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_refuse_divergent_mwa_registration(self):
        from saltext.iis.utils import c_certificate
        owned = dict(REG, app_id=c_certificate.identity(TLS))
        for inventory in (dict(snap(owned), certs=[]), dict(snap(), certs=snap(owned)["certs"]),
                          dict(snap(owned), certs=snap(dict(owned, thumbprint="F" * 40))["certs"])):
            self.run_ps.return_value = inventory
            with self.assertRaises(CommandExecutionError):
                api.unbind("Demo", ENDPOINT, CERT, test=True)
        self.assertEqual(self.run_ps.call_count, 3)

    def test_inventory_rejects_mixed_sni_ccs_duplicate(self):
        sni = dict(TLS, binding="*:443:web.test", ssl_flags=5)
        ccs = dict(TLS, binding="*:443:WEB.test", ssl_flags=3)
        for rows in ([sni, ccs], [ccs, sni]):
            self.run_ps.return_value = snap(dict(REG, host_name="web.test"), endpoints=rows)
            with self.assertRaisesRegex(CommandExecutionError, "Ambiguous IIS binding identity"):
                api.list_()
            with self.assertRaisesRegex(CommandExecutionError, "Ambiguous IIS binding identity"):
                api.get("Demo", SNI)

    def test_inventory_keys_use_sni_bit_not_complete_mask(self):
        sni = dict(TLS, binding="*:443:web.test", ssl_flags=5)
        ip = dict(TLS, binding="[::1]:443:", ssl_flags=16)
        ccs = dict(TLS, binding="*:443:ccs.test", ssl_flags=3)
        self.run_ps.return_value = snap(dict(REG, host_name="WEB.test"),
                                        dict(REG, host_name="ccs.test"),
                                        dict(REG, ip="0:0:0:0:0:0:0:1"), endpoints=[sni, ip, ccs])
        self.assertEqual([row["endpoint"] for row in api.list_()], [SNI, dict(ENDPOINT, ip_address="::1")])
        self.assertIsNone(api.get("Demo", dict(SNI, host_header="ccs.test")))

    def test_refuse_removal_after_native_tls_policy_changed(self):
        from saltext.iis.utils import c_certificate
        self.run_ps.return_value = snap(dict(REG, app_id=c_certificate.identity(TLS), default_flags=16))
        with self.assertRaises(CommandExecutionError):
            api.unbind("Demo", ENDPOINT, CERT, test=True)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_sni_extended_certificate_registration(self):
        from saltext.iis.utils import c_certificate
        row = dict(TLS, binding="*:443:web.test", ssl_flags=61)
        reg = dict(REG, host_name="web.test", default_flags=240, app_id=c_certificate.identity(row))
        empty = snap(endpoints=[row])
        full = snap(reg, endpoints=[row])
        self.run_ps.side_effect = [empty, True, empty, True, True, full, full, True, full, True, empty]
        plan = api.bind("Demo", SNI, CERT, test=True)
        self.assertEqual(api.bind("Demo", SNI, CERT)["changes"], plan["changes"])
        script, payload = self.run_ps.call_args_list[4].args
        self.assertEqual(payload["key"], "hostnameport=web.test:443")
        self.assertCountEqual(payload["options"], ["disablehttp2=enable", "disablequic=enable",
                                                   "disabletls13=enable", "disableocspstapling=enable"])
        self.assertIn("@options", script)
        self.assertEqual(api.bind("Demo", SNI, CERT), backend.outcome({}, False))
        self.assertTrue(api.unbind("Demo", SNI, CERT)["changes"])
        self.assertEqual(self.run_ps.call_count, 11)

    def test_shared_config_blocks_mutation(self):
        self.run_ps.side_effect = [dict(snap(), shared=True), True]
        with self.assertRaises(CommandExecutionError):
            api.bind("Demo", ENDPOINT, CERT, test=True)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_inventory(self):
        self.run_ps.side_effect = [snap(), snap(REG), snap(dict(REG, host_name="other.test"))]
        self.assertEqual(api.list_("Demo"), [])
        row, = api.list_()
        self.assertEqual(row["endpoint"], ENDPOINT)
        self.assertEqual(row["settings"]["thumbprint"], HASH)
        self.assertEqual(row["settings"]["store"], "My")
        self.assertFalse(row["meta"]["managed"])
        self.assertEqual(api.list_(), [])
    def test_bind(self):
        def writer(script, payload):
            if "before" in payload:
                self.assertIn("add sslcert", script)
                self.assertNotIn(HASH, script)
                self.assertEqual(payload["key"], "ipport=0.0.0.0:443")
                self.registration = dict(REG, app_id=payload["app_id"])
                return True
            if "thumbprint" in payload:
                return True
            return snap(self.registration) if self.registration else snap()
        self.registration = None
        self.run_ps.side_effect = writer
        preview = api.bind("Demo", ENDPOINT, CERT, test=True)
        self.assertIsNone(self.registration)
        self.assertIsNone(preview["result"])
        self.assertEqual(preview["changes"]["exists"], {"old": False, "new": True})
        self.assertEqual(preview["changes"]["settings"]["thumbprint"], {"old": None, "new": HASH})
        self.assertEqual(preview["changes"]["identity"], dict(site="Demo", endpoint=ENDPOINT))
        self.assertEqual(api.bind("Demo", ENDPOINT, CERT)["changes"], preview["changes"])
        self.assertEqual(api.bind("Demo", ENDPOINT, CERT), backend.outcome({}, False))
        self.assertEqual(sum("before" in c.args[1] for c in self.run_ps.call_args_list), 1)

    def test_block_foreign_shared_unverified(self):
        for snapshot in (snap(REG), snap(REG, REG), snap(endpoints=[]),
                         snap(endpoints=[TLS, dict(TLS, site="Other", binding="*:443:x.test")]),
                         snap(endpoints=[dict(TLS, ssl_flags=2)]), snap(dict(REG, host_name="x.test"))):
            self.run_ps.return_value = snapshot
            with self.assertRaises(CommandExecutionError):
                api.bind("Demo", ENDPOINT, CERT)
        self.assertEqual(self.run_ps.call_count, 6)

    def test_missing_private_key(self):
        self.run_ps.side_effect = [snap(), False]
        with self.assertRaises(CommandExecutionError):
            api.bind("Demo", ENDPOINT, CERT, test=True)

    def test_invalid_cert(self):
        for options in ({"thumbprint": "xy"}, {"thumbprint": "z" * 40}, {"store": "Root"}, {"test": 0}):
            with self.assertRaises(SaltInvocationError):
                values = dict(CERT, **options)
                preview = values.pop("test", False)
                api.bind("Demo", ENDPOINT, values, test=preview)
        self.run_ps.assert_not_called()
    def test_exact_sni_removal(self):
        from saltext.iis.utils import c_certificate
        row = dict(TLS, binding="*:443:web.test", ssl_flags=1)
        reg = dict(REG, host_name="web.test", app_id=c_certificate.identity(row))
        assigned = snap(reg, endpoints=[row])
        absent = snap(endpoints=[row])
        self.run_ps.side_effect = [assigned, assigned, assigned, True, absent, absent]
        with self.assertRaises(CommandExecutionError):
            api.unbind("Demo", SNI, {"thumbprint": "A" * 40})
        plan = api.unbind("Demo", SNI, CERT, test=True)
        self.assertTrue(plan["changes"])
        self.assertEqual(api.unbind("Demo", SNI, CERT)["changes"], plan["changes"])
        self.assertEqual(api.unbind("Demo", SNI, CERT), backend.outcome({}, False))
        script, payload = self.run_ps.call_args_list[3].args
        self.assertIn("delete sslcert", script)
        self.assertEqual(payload["key"], "hostnameport=web.test:443")
        self.assertEqual(self.run_ps.call_count, 6)

    def test_refuse_foreign_removal(self):
        self.run_ps.return_value = snap(REG)
        with self.assertRaises(CommandExecutionError):
            api.unbind("Demo", ENDPOINT, CERT)
        self.assertEqual(self.run_ps.call_count, 1)

    def test_cert_states(self):
        for func, action in ((state.present, "bind"), (state.absent, "unbind")):
            self.assertIs(func("label", site="Demo", endpoint=ENDPOINT, settings=CERT), self.state.return_value)
            self.assertEqual(self.state.call_args.args, ("label", state.__opts__, self.loader["iis_certificate." + action]))
            self.assertEqual(self.state.call_args.kwargs, dict(site="Demo", endpoint=ENDPOINT, settings=CERT))
    def test_incomplete_registration_rejected(self):
        for malformed in (dict(REG, thumbprint=""), dict(REG, app_id=""), dict(REG, store="")):
            self.run_ps.return_value = snap(malformed)
            with self.assertRaises(CommandExecutionError):
                api.list_("Demo")

    def test_failed_registration_is_not_replayed(self):
        self.run_ps.side_effect = [snap(), True, True, snap()]
        with self.assertRaises(CommandExecutionError):
            api.bind("Demo", ENDPOINT, CERT)
        self.assertEqual(self.run_ps.call_count, 4)

    def test_require_exact_unbind_and_https(self):
        for settings in ({}, None, {"store": "WebHosting"}, {"thumbprint": 123},
                         dict(CERT, store=None), dict(CERT, managed=True)):
            with self.assertRaises(SaltInvocationError):
                api.unbind("Demo", ENDPOINT, settings)
        for fn in (api.bind, api.unbind, api.test):
            with self.assertRaises(SaltInvocationError):
                fn("Demo", dict(ENDPOINT, protocol="http"), CERT)
        self.run_ps.assert_not_called()

    def test_wrong_store_refused_even_on_owned_registration(self):
        from saltext.iis.utils import c_certificate
        self.run_ps.return_value = snap(dict(REG, app_id=c_certificate.identity(TLS), store="WebHosting"))
        with self.assertRaises(CommandExecutionError):
            api.unbind("Demo", ENDPOINT, CERT)
        self.run_ps.assert_called_once()

    def test_missing_assignment_requires_explicit_certificate(self):
        self.run_ps.return_value = snap()
        self.assertFalse(api.test("Demo", ENDPOINT, CERT))
        self.run_ps.reset_mock()
        for fn in (api.test, api.bind):
            with self.assertRaises(SaltInvocationError):
                fn("Demo", ENDPOINT, {})
        self.run_ps.assert_not_called()
