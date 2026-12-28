"""Offline contract tests for iis_site_defaults."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_site_defaults as api
from saltext.iis.states import iis_site_defaults as state
from saltext.iis.utils import backend


class Contract(unittest.TestCase):
    def setUp(self):
        def check(value):
            if not isinstance(value, bool):
                raise SaltInvocationError("test must be boolean")

        self.run_ps = self.enterContext(patch.object(backend, "run", create=True))
        self.enterContext(patch.object(backend, "locked", nullcontext, create=True))
        self.enterContext(patch.object(backend, "check_test", check, create=True))

    def test_defaults(self):
        old = {"log_format":"IIS", "allow_sub_dir_config":True}
        wanted = dict(log_format="W3C", allow_sub_dir_config=False, default_application_pool="LabPool",
                      log_directory=r"C:\logs", trace_log_directory=r"C:\trace")
        self.run_ps.side_effect = [old, old, True, wanted, wanted, wanted, old, True, old]
        preview = api.set_(test=True, settings=wanted)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(set(preview["changes"]["settings"]), set(wanted))
        self.assertEqual(api.set_(settings=wanted)["changes"], preview["changes"])
        self.assertTrue(api.test(settings=wanted))
        self.assertEqual(api.set_(settings=wanted), backend.outcome({}, False))
        with self.assertRaises(CommandExecutionError):
            api.set_(settings=wanted)
        with self.assertRaises(SaltInvocationError):
            api.set_(settings={"log_format": "xml"})
        self.assertEqual(self.run_ps.call_count, 9)

    def test_singleton_state(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), \
                patch.object(state, "__salt__", {"iis_site_defaults.set": api.set_}, create=True), \
                patch.object(backend, "state", create=True) as adapter:
            state.configured("label", settings={"log_format": "W3C"})
            self.assertNotIn("name", adapter.call_args.kwargs)
            self.assertEqual(adapter.call_args.kwargs["settings"]["log_format"], "W3C")
    def test_native_enum_casing(self):
        for native, canonical in [("W3c", "W3C"), ("Iis", "IIS"), ("Ncsa", "NCSA"), ("Custom", "Custom")]:
            with self.subTest(native=native):
                self.run_ps.return_value = {"log_format": native}
                self.assertEqual(api.get()["settings"]["log_format"], canonical)
                self.assertTrue(api.test(settings={"log_format": canonical}))

    def test_only_changed_values_and_windows_paths(self):
        old = dict(log_format="W3c", log_directory=r"C:\Logs", allow_sub_dir_config=True,
                   trace_log_directory=r"%SystemDrive%\Trace", default_application_pool="DefaultAppPool")
        self.run_ps.side_effect = [old, old, True, dict(old, allow_sub_dir_config=False)]
        self.assertEqual(api.set_(), backend.outcome({}, False))
        changed = api.set_(settings=dict(log_directory="c:/logs/", trace_log_directory="%systemdrive%/trace",
                           allow_sub_dir_config=False))
        self.assertEqual(set(changed["changes"]["settings"]), {"allow_sub_dir_config"})
        self.assertEqual(self.run_ps.call_args_list[2].args[1]["values"], {"allow_sub_dir_config": False})
