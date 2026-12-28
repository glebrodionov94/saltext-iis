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
        args = ("demo", dict(protocol="https", ip_address="*", port=443, host_header="WEB.test"))
        self.assertIs(iis_binding.test(*args), True)
        self.assertIs(iis_binding.test(*args, {"ssl_flags": 1}), True)
        self.assertIs(iis_binding.test(*args, {"ssl_flags": 0}), False)
        self.assertIs(iis_binding.test("Other", args[1]), False)
        self.assertIs(iis_binding.test("Demo", dict(args[1], ip_address="127.0.0.1")), False)
        self.assertIs(iis_binding.test("Missing", args[1]), False)
        self.locked_mock.assert_not_called()
        with self.assertRaises(SaltInvocationError):
            iis_binding.test(*args, {"ssl_flags": True})
        self.run_mock.return_value = snapshot(TLS, TLS)
        with self.assertRaises(CommandExecutionError):
            iis_binding.test(*args)

    def test_binding_set_adds_without_relocating(self):
        self.assertEqual(iis_binding.__func_alias__["set_"], "set")
        other = dict(site="Demo", protocol="http", binding="*:80:", ssl_flags=0)
        wanted = dict(other, binding="*:8080:")
        ep = dict(protocol="http", ip_address="*", port=8080, host_header="")
        delta = {"identity": {"site": "Demo", "endpoint": ep}, "exists": {"old": False, "new": True}}
        before, after = snapshot(other), snapshot(other, wanted)
        self.run_mock.side_effect = [before, before, True, after, after]
        self.assertEqual(iis_binding.set_("Demo", ep, test=True), backend.outcome(delta, True))
        self.assertEqual(self.run_mock.call_count, 1)
        self.assertEqual(iis_binding.set_("Demo", ep), backend.outcome(delta, False))
        self.assertEqual(iis_binding.set_("Demo", ep), backend.outcome({}, False))
        self.assertEqual(self.run_mock.call_count, 5)
        self.assertIsNone(self.run_mock.call_args_list[2].args[1]["old"])
        self.locked_mock.return_value.__enter__.assert_called()

    def test_binding_set_preserves_mask_and_verifies_explicit_change(self):
        args = ("Demo", dict(protocol="https", ip_address="*", port=443, host_header="web.test"))
        with self.assertRaises(SaltInvocationError):
            iis_binding.set_(*args, test=1)
        self.run_mock.assert_not_called()
        before = snapshot(TLS)
        self.run_mock.side_effect = [before, before, True, before]
        self.assertEqual(iis_binding.set_(*args), backend.outcome({}, False))
        with self.assertRaisesRegex(CommandExecutionError, "verification"):
            iis_binding.set_(*args, {"ssl_flags": 5})

    def test_certificate_compares_assignment_not_ownership(self):
        digest = "ab" * 20
        reg = dict(port=443, host_name="web.test", thumbprint=digest.upper(),
                   store="WEBHOSTING", app_id="00000000-0000-0000-0000-000000000000")
        self.run_mock.return_value = snapshot(TLS, ssl=[reg])
        endpoint = dict(protocol="https", ip_address="*", port=443, host_header="WEB.test")
        self.assertIs(iis_certificate.test("demo", endpoint, dict(thumbprint=digest, store="webhosting")), True)
        self.assertIs(iis_certificate.test("demo", endpoint, dict(thumbprint=digest)), False)
        self.assertIs(iis_certificate.test("demo", endpoint, dict(thumbprint="00" * 20, store="WebHosting")), False)
        self.assertIs(iis_certificate.test("Demo", dict(endpoint, host_header=""), dict(thumbprint=digest, store="WebHosting")), False)
        self.run_mock.return_value = snapshot(TLS)
        self.assertIs(iis_certificate.test("demo", endpoint, dict(thumbprint=digest)), False)
        self.locked_mock.assert_not_called()
        for args in (("bad", "My"), (digest, "Root")):
            with self.assertRaises(SaltInvocationError):
                iis_certificate.test("Demo", endpoint, dict(thumbprint=args[0], store=args[1]))
        self.run_mock.return_value = snapshot(TLS, ssl=[reg, reg])
        with self.assertRaises(CommandExecutionError):
            iis_certificate.test("demo", endpoint, dict(thumbprint=digest))

    def test_container_projects_requested_settings(self):
        args = ("AppPools", "Demo")
        for invalid in ({"queueLength": 1}, ["queue_length"], {"auto_start": 1}, {"unknown": True}):
            with self.assertRaises(SaltInvocationError):
                iis_container.test(*args, invalid)
        self.run_mock.assert_not_called()
        settings = {"queue_length": 1000, "auto_start": False}
        native = {"queueLength": 1000, "autoStart": False}
        self.run_mock.side_effect = [dict(native), dict(native, autoStart=True),
                                     {"absent": True}, {"queueLength": 1000}]
        self.assertIs(iis_container.test(*args, settings), True)
        self.assertEqual(self.run_mock.call_args.args[1]["fields"], list(native))
        self.assertIs(iis_container.test(*args, settings), False)
        self.assertIs(iis_container.test(*args, settings), False)
        with self.assertRaises(CommandExecutionError):
            iis_container.test(*args, settings)
        self.locked_mock.assert_not_called()