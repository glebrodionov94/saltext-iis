"""Offline contract tests for iis_vdir."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_vdir as api
from saltext.iis.states import iis_vdir as state
from saltext.iis.utils import backend


class Contract(unittest.TestCase):
    def setUp(self):
        def check(value):
            if not isinstance(value, bool):
                raise SaltInvocationError("test must be boolean")

        self.run_ps = self.enterContext(patch.object(backend, "run", create=True))
        self.enterContext(patch.object(backend, "locked", nullcontext, create=True))
        self.enterContext(patch.object(backend, "check_test", check, create=True))

    def test_scoped_lifecycle(self):
        identity = dict(site="Lab", path="/assets/icons", application="/shop")
        values = dict(physical_path="C:/Lab/icons", allow_sub_dir_config=False)
        row = dict(identity, **values)
        row["name"] = row.pop("path")
        self.run_ps.side_effect = [None, None, True, row, row, row, {"items":[row]}, row, True, None, None]
        preview = api.set_(test=True, **identity, settings=values)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(self.run_ps.call_args.args[1]["name"], "/assets/icons")
        self.assertIsNone(preview["result"])
        self.assertEqual(preview["changes"]["identity"], identity)
        self.assertEqual(preview["changes"]["exists"], {"old": False, "new": True})
        self.assertEqual(set(preview["changes"]["settings"]), set(values))
        self.assertEqual(api.set_(**identity, settings=values)["changes"], preview["changes"])
        self.assertEqual(api.set_(**identity, settings=values), backend.outcome({}, False))
        self.assertTrue(api.test(**identity, settings=values))
        self.assertEqual(api.list_(site="Lab", application="/shop"), [dict(identity, settings=values, meta={"view": "effective"})])
        self.assertTrue(api.remove(**identity)["changes"])
        self.assertEqual(api.remove(**identity), backend.outcome({}, False))
        self.assertEqual(self.run_ps.call_count, 11)

    def test_variable_root_payload(self):
        identity = dict(site="Lab", path="/icons", application="/")
        for path in ("%SystemDrive%/", "%SystemDrive%\\"):
            with self.subTest(path=path):
                row = dict(identity, physical_path="%SYSTEMDRIVE%/")
                row["name"] = row.pop("path")
                self.run_ps.side_effect = [None, True, row, row]
                api.set_(**identity, settings={"physical_path": path})
                payload = self.run_ps.call_args_list[-2].args[1]
                self.assertEqual(payload["values"], {"physical_path": "%SystemDrive%\\"})
                self.assertEqual(api.set_(**identity, settings={"physical_path": path}), backend.outcome({}, False))

    def test_variable_root_drift(self):
        identity = dict(site="Lab", path="/icons", application="/")
        self.run_ps.return_value = dict(identity, physical_path="%SystemDrive%")
        self.run_ps.return_value["name"] = self.run_ps.return_value.pop("path")
        for path in ("%SystemDrive%/", "%SystemDrive%\\"):
            with self.subTest(path=path):
                preview = api.set_(**identity, settings={"physical_path": path}, test=True)
                self.assertEqual(preview["changes"]["settings"], {
                    "physical_path": {"old": "%SystemDrive%", "new": "%SystemDrive%\\"}
                })

    def test_guard_and_verify(self):
        for path in ["/", "../api", "//foo", "app/", "app//api", "a?b", ""]:
            with self.subTest(path=path), self.assertRaises(SaltInvocationError):
                api.remove(path=path, site="Lab", application="/")
        self.run_ps.assert_not_called()
        self.run_ps.side_effect = [dict(name="/icons", site="Lab", physical_path="C:/old", application="/"), True, None]
        with self.assertRaises(CommandExecutionError):
            api.set_(path="/icons", site="Lab", application="/", settings={"physical_path": "C:/new"})

    def test_states(self):
        funcs = {"iis_vdir.set": api.set_, "iis_vdir.remove": api.remove}
        with patch.object(state, "__opts__", {"test": True}, create=True), \
                patch.object(state, "__salt__", funcs, create=True), \
                patch.object(backend, "state", create=True) as adapter:
            state.present("label", site="Lab", path="/icons", application="/shop", settings={"physical_path": "C:/Lab/icons"})
            self.assertEqual(adapter.call_args.args[0], "label")
            self.assertEqual(adapter.call_args.kwargs["path"], "/icons")
            state.absent("/icons", site="Lab", application="/shop")
            self.assertIs(adapter.call_args.args[2], api.remove)

    def test_vdir_preserves_omitted_path_and_rejects_ipc(self):
        identity = dict(site="Lab", path="/images", application="/shop")
        old = dict(identity, physical_path=r"\\server\media\images", allow_sub_dir_config=True)
        old["name"] = old.pop("path")
        self.run_ps.side_effect = [old, old, True, dict(old, allow_sub_dir_config=False)]
        self.assertEqual(api.set_(**identity, settings={"physical_path": "//server/media/images"}), backend.outcome({}, False))
        api.set_(**identity, settings={"allow_sub_dir_config": False})
        self.assertEqual(self.run_ps.call_args_list[2].args[1]["values"], {"allow_sub_dir_config": False})
        self.run_ps.side_effect = None
        self.run_ps.return_value = None
        for path in (r"\\server\PIPE\name", r"\\server\IPC$", r"\\server\mailslot\name"):
            with self.subTest(path=path), self.assertRaises(SaltInvocationError):
                api.test(**identity, settings={"physical_path": path})
        self.assertEqual(self.run_ps.call_count, 4)

    def test_strict_settings_and_key(self):
        key = dict(site="Lab", path="/assets", application="/")
        for invalid in ({"physical_path": None}, {"unknown": True}, {"allow_sub_dir_config": 1}, []):
            for fn in (api.set_, api.test):
                with self.subTest(settings=invalid), self.assertRaises(SaltInvocationError):
                    fn(**key, settings=invalid)
        with self.assertRaises(SaltInvocationError):
            api.get(**dict(key, path="relative"))
        with self.assertRaises(TypeError):
            api.set_(**key, physical_path="C:/Lab")
        self.run_ps.assert_not_called()
        self.run_ps.return_value = None
        self.assertIsNone(api.get(**key))
        self.assertFalse(api.test(**key, settings={}))
        with self.assertRaises(SaltInvocationError):
            api.set_(**key, settings={})
