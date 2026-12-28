from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_binding, iis_certificate
from saltext.iis.utils import backend


HTTP = dict(site="Demo", protocol="http", binding="*:80:", ssl_flags=0)
TLS = dict(site="Demo", protocol="https", binding="*:443:", ssl_flags=0)
REG = dict(port=443, ip="0.0.0.0", host_name="", thumbprint="ab" * 20, store="MY",
           app_id="4dc3e181-e14b-4a21-b022-59fc669b0914", private_key="hidden")


class EndpointReads(TestCase):
    def setUp(self):
        patcher = mock.patch.object(backend, "run")
        self.run_ps = patcher.start()
        self.addCleanup(patcher.stop)
        self.data = dict(items=[HTTP, TLS], sites=["Demo", "Other"], ssl=[REG],
                         certs=[], shared=True)
        self.run_ps.return_value = self.data

    def test_default_endpoints_and_public_metadata(self):
        for api, expected in ((iis_binding, HTTP), (iis_certificate, dict(
                TLS, thumbprint="AB" * 20, store="My", managed=False))):
            self.run_ps.reset_mock()
            self.assertEqual(api.get("demo"), expected)
            self.run_ps.assert_called_once()
            self.assertNotIn("CommitChanges", self.run_ps.call_args.args[0])
            self.assertIn(expected, api.list_("Demo"))
        self.assertEqual(iis_binding.get("Demo", "https"), TLS)

    def test_ipv6_sni_selector_preserves_list_spelling(self):
        row = dict(TLS, binding="[2001:db8::1]:8443:Web.Test", ssl_flags=1)
        self.data["items"].append(row)
        self.data["ssl"].append(dict(REG, host_name="web.test", port=8443))
        args = ("2001:0db8::1", 8443, "WEB.test")
        self.assertEqual(iis_binding.get("Demo", "https", *args), row)
        self.assertEqual(iis_certificate.get("Demo", *args), iis_certificate.list_()[1])
        self.assertIsNone(iis_certificate.get("Demo", port=8443, host_header="web.test"))

    def test_absence_is_site_scoped(self):
        for api in (iis_binding, iis_certificate):
            self.assertIsNone(api.get("Other"))
            self.assertIsNone(api.get("Missing"))
            self.assertIsNone(api.get("Demo", port=8080))
        self.data["ssl"] = []
        self.assertIsNone(iis_certificate.get("Demo"))

    def test_ambiguous_endpoint_or_registration(self):
        self.data["ssl"].append(REG)
        with self.assertRaises(CommandExecutionError):
            iis_certificate.get("Demo")
        self.data["ssl"] = []
        self.data["items"].extend([HTTP, TLS])
        for api in (iis_binding, iis_certificate):
            with self.assertRaises(CommandExecutionError):
                api.get("Demo")

    def test_invalid_before_read(self):
        for api in (iis_binding, iis_certificate):
            for kwargs in (dict(port=True), dict(ip_address="bad"), dict(host_header="a:b")):
                with self.assertRaises(SaltInvocationError):
                    api.get("Demo", **kwargs)
            with self.assertRaises(SaltInvocationError):
                api.get(None)
        with self.assertRaises(SaltInvocationError):
            iis_binding.get("Demo", "ftp")
        self.run_ps.assert_not_called()
