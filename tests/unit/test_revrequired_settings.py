"""Required settings must fail before entering a writer lock or reading IIS."""

from unittest import TestCase, mock

from salt.exceptions import SaltInvocationError
from saltext.iis.modules import (
    iis_apppool_defaults, iis_certificate, iis_config, iis_container, iis_delegation, iis_ssl,
)
from saltext.iis.utils import backend, contract, d_container


ENDPOINT = dict(protocol="https", ip_address="*", port=443, host_header="")
SECTION = "system.webServer/directoryBrowse"


class RequiredSettings(TestCase):
    def assert_rejected(self, fn, args, settings):
        with self.subTest(module=fn.__module__, function=fn.__name__, settings=settings):
            with mock.patch.object(backend, "run", side_effect=AssertionError("IIS read")) as run, \
                    mock.patch.object(backend, "locked", side_effect=AssertionError("writer lock")) as lock:
                with self.assertRaises(SaltInvocationError):
                    if fn is iis_config.get_many:
                        fn(fields=settings)
                    else:
                        fn(*args, settings=settings)
                run.assert_not_called()
                lock.assert_not_called()

    def test_certificate_requires_thumbprint(self):
        for fn in (iis_certificate.test, iis_certificate.bind, iis_certificate.unbind):
            for settings in (None, {}, {"store": "My"}):
                self.assert_rejected(fn, ("Demo", ENDPOINT), settings)

    def test_null_is_not_an_existence_check(self):
        for module, args in ((iis_ssl, ("Demo",)), (iis_container, ("AppPools", "Demo")),
                             (iis_delegation, (SECTION,))):
            for fn in (module.test, module.set_):
                self.assert_rejected(fn, args, None)

    def test_defaults_and_batch_require_nonempty_mappings(self):
        for fn in (iis_apppool_defaults.test, iis_apppool_defaults.set_,
                   iis_config.get_many, iis_config.set_many):
            for settings in (None, {}):
                self.assert_rejected(fn, (), settings)

    def test_existence_checks_do_not_write(self):
        with mock.patch.object(backend, "locked"), mock.patch.object(backend, "run") as run:
            for module, args, row in (
                (iis_ssl, ("Demo",), dict(site="Demo", local=True, value=0, locked=False)),
                (iis_delegation, (SECTION,), dict(override_mode="Inherit", effective="Allow", locked=False)),
            ):
                run.return_value = row
                self.assertTrue(module.test(*args, {}))
                self.assertEqual(module.set_(*args, {})["changes"], {})
            self.assertEqual(run.call_count, 4)
        with mock.patch.object(d_container, "read", return_value={}) as read:
            self.assertTrue(iis_container.test("AppPools", "Demo", {}))
            self.assertEqual(iis_container.set_("AppPools", "Demo", {})["changes"], {})
            self.assertEqual(read.call_count, 2)

    def test_optional_settings_still_allow_none(self):
        self.assertEqual(contract.settings(None, ("ssl_flags",)), {})
