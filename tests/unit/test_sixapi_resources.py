from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_binding, iis_certificate, iis_container
from saltext.iis.utils import backend


TLS = dict(site="Demo", protocol="https", binding="*:443:web.test", ssl_flags=1)


def snapshot(*rows, ssl=None):
    return dict(items=list(rows), sites=["Demo", "Other"], ssl=ssl or [], certs=[],
                shared=False, supported_flags=63)


class ResourceTests(TestCase):
    def setUp(self):
        for name in ("run", "locked"):
            mock = patch.object(backend, name)
            setattr(self, name + "_mock", mock.start())
            self.addCleanup(mock.stop)

    def test_binding_matches_exact_endpoint_and_optional_mask(self):
        self.run_mock.return_value = snapshot(TLS)
        args = ("demo", "https", "*", 443, "WEB.test")
        self.assertIs(iis_binding.test(*args), True)
        self.assertIs(iis_binding.test(*args, 1), True)
        self.assertIs(iis_binding.test(*args, 0), False)
        self.assertIs(iis_binding.test("Other", "https", host_header="web.test"), False)
        self.assertIs(iis_binding.test("Demo", "https", "127.0.0.1", 443, "web.test"), False)
        self.assertIs(iis_binding.test("Missing"), False)
        self.locked_mock.assert_not_called()
        with self.assertRaises(SaltInvocationError):
            iis_binding.test(*args, True)
        self.run_mock.return_value = snapshot(TLS, TLS)
        with self.assertRaises(CommandExecutionError):
            iis_binding.test(*args)

    def test_binding_set_adds_without_relocating(self):
        self.assertEqual(iis_binding.__func_alias__["set_"], "set")
        other = dict(site="Demo", protocol="http", binding="*:80:", ssl_flags=0)
        wanted = dict(other, binding="*:8080:")
        delta = {"changes": {"binding": {"old": None, "new": wanted}}}
        before, after = snapshot(other), snapshot(other, wanted)
        self.run_mock.side_effect = [before, before, True, after, after]
        self.assertEqual(iis_binding.set_("Demo", port=8080, test=True), delta)
        self.assertEqual(self.run_mock.call_count, 1)
        self.assertEqual(iis_binding.set_("Demo", port=8080), delta)
        self.assertEqual(iis_binding.set_("Demo", port=8080), {"changes": {}})
        self.assertEqual(self.run_mock.call_count, 5)
        self.assertIsNone(self.run_mock.call_args_list[2].args[1]["old"])
        self.locked_mock.return_value.__enter__.assert_called()

    def test_binding_set_preserves_mask_and_verifies_explicit_change(self):
        args = ("Demo", "https", "*", 443, "web.test")
        with self.assertRaises(SaltInvocationError):
            iis_binding.set_(*args, test=1)
        self.run_mock.assert_not_called()
        before = snapshot(TLS)
        self.run_mock.side_effect = [before, before, True, before]
        self.assertEqual(iis_binding.set_(*args), {"changes": {}})
        with self.assertRaisesRegex(CommandExecutionError, "verification"):
            iis_binding.set_(*args, 5)

    def test_certificate_compares_assignment_not_ownership(self):
        digest = "ab" * 20
        reg = dict(port=443, host_name="web.test", thumbprint=digest.upper(),
                   store="WEBHOSTING", app_id="00000000-0000-0000-0000-000000000000")
        self.run_mock.return_value = snapshot(TLS, ssl=[reg])
        endpoint = dict(site="demo", host_header="WEB.test")
        self.assertIs(iis_certificate.test(**endpoint, thumbprint=digest, store="webhosting"), True)
        self.assertIs(iis_certificate.test(**endpoint, thumbprint=digest), False)
        self.assertIs(iis_certificate.test(**endpoint, thumbprint="00" * 20, store="WebHosting"), False)
        self.assertIs(iis_certificate.test("Demo", digest, "WebHosting"), False)
        self.run_mock.return_value = snapshot(TLS)
        self.assertIs(iis_certificate.test(**endpoint, thumbprint=digest), False)
        self.locked_mock.assert_not_called()
        for args in (("bad", "My"), (digest, "Root")):
            with self.assertRaises(SaltInvocationError):
                iis_certificate.test("Demo", *args)
        self.run_mock.return_value = snapshot(TLS, ssl=[reg, reg])
        with self.assertRaises(CommandExecutionError):
            iis_certificate.test(**endpoint, thumbprint=digest)

    def test_container_projects_requested_settings(self):
        args = ("Demo", "AppPools")
        for invalid in ({}, ["queueLength"], {"autoStart": 1}, {"unknown": True}):
            with self.assertRaises(SaltInvocationError):
                iis_container.test(*args, invalid)
        self.run_mock.assert_not_called()
        settings = {"queueLength": 1000, "autoStart": False}
        self.run_mock.side_effect = [dict(settings), dict(settings, autoStart=True),
                                     {"absent": True}, {"queueLength": 1000}]
        self.assertIs(iis_container.test(*args, settings), True)
        self.assertEqual(self.run_mock.call_args.args[1]["fields"], list(settings))
        self.assertIs(iis_container.test(*args, settings), False)
        self.assertIs(iis_container.test(*args, settings), False)
        with self.assertRaises(CommandExecutionError):
            iis_container.test(*args, settings)
        self.locked_mock.assert_not_called()
