"""Offline contract tests for iis_application."""

import unittest
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_application as api
from saltext.iis.states import iis_application as state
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
        identity = dict(site="Lab", path="/assets/icons")
        values = dict(physical_path="C:/Lab/icons", application_pool="LabPool", enabled_protocols=["http"], preload_enabled=True)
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
        self.assertEqual(api.list_(site="Lab"), [dict(identity, settings=values, meta={"view": "effective"})])
        self.assertTrue(api.remove(**identity)["changes"])
        self.assertEqual(api.remove(**identity), backend.outcome({}, False))
        self.assertEqual(self.run_ps.call_count, 11)

    def test_guard_and_verify(self):
        for path in ["/", "../api", "//foo", "app/", "app//api", "a?b", ""]:
            with self.subTest(path=path), self.assertRaises(SaltInvocationError):
                api.remove(path=path, site="Lab")
        self.run_ps.assert_not_called()
        self.run_ps.side_effect = [dict(name="/icons", site="Lab", physical_path="C:/old"), True, None]
        with self.assertRaises(CommandExecutionError):
            api.set_(path="/icons", site="Lab", settings={"physical_path": "C:/new"})

    def test_states(self):
        funcs = {"iis_application.set": api.set_, "iis_application.remove": api.remove}
        with patch.object(state, "__opts__", {"test": True}, create=True), \
                patch.object(state, "__salt__", funcs, create=True), \
                patch.object(backend, "state", create=True) as adapter:
            state.present("label", site="Lab", path="/icons", settings={"physical_path": "C:/Lab/icons"})
            self.assertEqual(adapter.call_args.args[0], "label")
            self.assertEqual(adapter.call_args.kwargs["path"], "/icons")
            state.absent("/icons", site="Lab")
            self.assertIs(adapter.call_args.args[2], api.remove)

    def test_application_partial_update_and_path_safety(self):
        identity = dict(site="Lab", path="/shop")
        old = dict(identity, physical_path=r"C:\Lab", application_pool="LabPool", preload_enabled=True)
        old["name"] = old.pop("path")
        self.run_ps.side_effect = [old, old, True, dict(old, preload_enabled=False)]
        self.assertEqual(api.set_(**identity), backend.outcome({}, False))
        changed = api.set_(**identity, settings={"preload_enabled": False})
        self.assertEqual(changed["changes"]["settings"], {"preload_enabled": {"old": True, "new": False}})
        self.assertEqual(self.run_ps.call_args_list[2].args[1]["values"], {"preload_enabled": False})
        self.run_ps.side_effect = None
        self.run_ps.return_value = None
        for name in ("/%2f", "/shop#part", "/shop\x7f", "/a\u0085b"):
            with self.subTest(name=name), self.assertRaises(SaltInvocationError):
                api.remove("Lab", name)
        self.assertEqual(self.run_ps.call_count, 4)

    def test_strict_settings_and_key(self):
        key = dict(site="Lab", path="/assets")
        for invalid in ({"physical_path": None}, {"unknown": True}, {"preload_enabled": 1}, []):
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
