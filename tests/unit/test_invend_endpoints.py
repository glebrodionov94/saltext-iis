from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_binding, iis_certificate
from saltext.iis.utils import backend


HTTP = dict(site="Demo", protocol="http", binding="*:80:", ssl_flags=0)
TLS = dict(site="Demo", protocol="https", binding="*:443:", ssl_flags=0)
REG = dict(port=443, ip="0.0.0.0", host_name="", thumbprint="ab" * 20, store="MY",
           app_id="4dc3e181-e14b-4a21-b022-59fc669b0914", private_key="hidden")


WEB = dict(protocol="http", ip_address="*", port=80, host_header="")
SECURE = dict(protocol="https", ip_address="*", port=443, host_header="")


class EndpointReads(TestCase):
    def setUp(self):
        patcher = mock.patch.object(backend, "run")
        self.run_ps = patcher.start()
        self.addCleanup(patcher.stop)
        self.data = dict(items=[HTTP, TLS], sites=["Demo", "Other"], ssl=[REG],
                         certs=[], shared=True)
        self.run_ps.return_value = self.data

    def test_full_endpoints_and_public_metadata(self):
        for api, expected in ((iis_binding, dict(site="Demo", endpoint=WEB, settings={"ssl_flags": 0})),
                              (iis_certificate, dict(site="Demo", endpoint=SECURE,
                               settings={"thumbprint": "AB" * 20, "store": "My"},
                               meta={"managed": False, "ssl_flags": 0}))):
            self.run_ps.reset_mock()
            self.assertEqual(api.get("demo", expected["endpoint"]), expected)
            self.run_ps.assert_called_once()
            self.assertNotIn("CommitChanges", self.run_ps.call_args.args[0])
            self.assertIn(expected, api.list_("Demo"))
        self.assertEqual(iis_binding.get("Demo", SECURE),
                         dict(site="Demo", endpoint=SECURE, settings={"ssl_flags": 0}))

    def test_ipv6_sni_selector_matches_canonical_list(self):
        row = dict(TLS, binding="[2001:db8::1]:8443:Web.Test", ssl_flags=1)
        self.data["items"].append(row)
        self.data["ssl"].append(dict(REG, host_name="web.test", port=8443))
        endpoint = dict(SECURE, ip_address="2001:0db8::1", port=8443, host_header="WEB.test")
        expected = dict(endpoint, ip_address="2001:db8::1", host_header="web.test")
        self.assertEqual(iis_binding.get("Demo", endpoint),
                         dict(site="Demo", endpoint=expected, settings={"ssl_flags": 1}))
        self.assertEqual(iis_certificate.get("Demo", endpoint), iis_certificate.list_()[1])
        self.assertIsNone(iis_certificate.get("Demo", dict(endpoint, ip_address="*")))

    def test_absence_is_site_scoped(self):
        for api, endpoint in ((iis_binding, WEB), (iis_certificate, SECURE)):
            self.assertIsNone(api.get("Other", endpoint))
            self.assertIsNone(api.get("Missing", endpoint))
            self.assertIsNone(api.get("Demo", dict(endpoint, port=8080)))
        self.data["ssl"] = []
        self.assertIsNone(iis_certificate.get("Demo", SECURE))

    def test_ambiguous_endpoint_or_registration(self):
        self.data["ssl"].append(REG)
        with self.assertRaises(CommandExecutionError):
            iis_certificate.get("Demo", SECURE)
        self.data["ssl"] = []
        self.data["items"].extend([HTTP, TLS])
        for api, endpoint in ((iis_binding, WEB), (iis_certificate, SECURE)):
            with self.assertRaises(CommandExecutionError):
                api.get("Demo", endpoint)

    def test_invalid_before_read(self):
        for api in (iis_binding, iis_certificate):
            for kwargs in (dict(port=True), dict(ip_address="bad"), dict(host_header="a:b"),
                           dict(port=None), dict(protocol="ftp"), dict(extra=0)):
                with self.assertRaises(SaltInvocationError):
                    api.get("Demo", dict(SECURE, **kwargs))
            for key in SECURE:
                with self.assertRaises(SaltInvocationError):
                    api.get("Demo", {k: v for k, v in SECURE.items() if k != key})
            with self.assertRaises(SaltInvocationError):
                api.get(None, SECURE)
            with self.assertRaises(TypeError):
                api.get("Demo", port=443)
        self.run_ps.assert_not_called()

    def test_inventory_projection_without_flags(self):
        from saltext.iis.utils import c_binding
        row = dict(site="Demo", protocol="https", binding="[::1]:443:WEB.test")
        self.assertEqual(c_binding.project(row), {
            "site": "Demo", "endpoint": dict(SECURE, ip_address="::1", host_header="web.test")})
        for binding in ("not-an-endpoint", "*:65536:", "*:443:private\ntext", "*:443:<xml/>"):
            with self.assertRaises(CommandExecutionError):
                c_binding.project(dict(row, binding=binding))
        self.run_ps.assert_not_called()

    def test_malformed_registration_is_not_absence(self):
        for port in (None, "443", 0, False):
            self.data["ssl"] = [dict(REG, port=port)]
            with self.assertRaises(CommandExecutionError):
                iis_certificate.get("Demo", SECURE)
        self.data["ssl"] = [REG, REG]
        with self.assertRaises(CommandExecutionError):
            iis_certificate.list_()

    def test_preview_through_state_adapter_keeps_label_and_endpoint(self):
        from saltext.iis.states import iis_binding as state
        self.data.update(shared=False, supported_flags=63, ssl=[])
        args = dict(site="Demo", endpoint=dict(WEB, port=8080), settings={"ssl_flags": 0})
        with mock.patch.object(backend, "locked"), \
                mock.patch.object(state, "__opts__", {"test": True}, create=True), \
                mock.patch.object(state, "__salt__", {"iis_binding.create": iis_binding.create}, create=True):
            expected = iis_binding.set_(**args, test=True)
            self.assertIsNone(expected["result"])
            self.assertEqual(state.present("label", **args), dict(expected, name="label"))
            self.assertTrue(state.present("label", "Demo", WEB)["result"])
            rejected = state.present("label", "Demo", WEB, {"ssl_flags": None})
            self.assertIs(rejected["result"], False)
        self.assertEqual(self.run_ps.call_count, 3)
        self.assertTrue(all("CommitChanges" not in call.args[0] for call in self.run_ps.call_args_list))
