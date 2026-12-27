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
        identity = dict(site="Lab", name="assets/icons")
        values = dict(physical_path="C:/Lab/icons", application_pool="LabPool", enabled_protocols=["http"], preload_enabled=True)
        row = dict(identity, **values)
        row["name"] = "/assets/icons"
        self.run_ps.side_effect = [None, None, True, row, row, row, {"items":[row]}, row, True, None, None]
        preview = api.set_(test=True, **identity, **values)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(self.run_ps.call_args.args[1]["name"], "/assets/icons")
        self.assertEqual(set(preview["changes"]), set(values))
        self.assertEqual(api.set_(**identity, **values), preview)
        self.assertEqual(api.set_(**identity, **values), {"changes": {}})
        self.assertTrue(api.test(**identity, **values))
        self.assertEqual(api.list_(site="Lab"), [row])
        self.assertTrue(api.remove(**identity)["changes"])
        self.assertEqual(api.remove(**identity), {"changes": {}})
        self.assertEqual(self.run_ps.call_count, 11)

    def test_guard_and_verify(self):
        for path in ["/", "../api", "//foo", "app/", "app//api", "a?b", ""]:
            with self.subTest(path=path), self.assertRaises(SaltInvocationError):
                api.remove(name=path, site="Lab")
        self.run_ps.assert_not_called()
        self.run_ps.side_effect = [dict(name="/icons", site="Lab", physical_path="C:/old"), True, None]
        with self.assertRaises(CommandExecutionError):
            api.set_(name="icons", site="Lab", physical_path="C:/new")

    def test_states(self):
        funcs = {"iis_application.set": api.set_, "iis_application.remove": api.remove}
        with patch.object(state, "__opts__", {"test": True}, create=True), \
                patch.object(state, "__salt__", funcs, create=True), \
                patch.object(backend, "state", create=True) as adapter:
            state.present("label", site="Lab", application="icons", physical_path="C:/Lab/icons")
            self.assertEqual(adapter.call_args.args[0], "label")
            self.assertEqual(adapter.call_args.kwargs["name"], "icons")
            state.absent("icons", site="Lab")
            self.assertIs(adapter.call_args.args[2], api.remove)

    def test_application_partial_update_and_path_safety(self):
        identity = dict(site="Lab", name="/shop")
        old = dict(identity, physical_path=r"C:\Lab", application_pool="LabPool", preload_enabled=True)
        self.run_ps.side_effect = [old, old, True, dict(old, preload_enabled=False)]
        self.assertEqual(api.set_(**identity), {"changes": {}})
        changed = api.set_(**identity, preload_enabled=False)
        self.assertEqual(changed["changes"], {"preload_enabled": {"old": True, "new": False}})
        self.assertEqual(self.run_ps.call_args_list[2].args[1]["values"], {"preload_enabled": False})
        self.run_ps.side_effect = None
        self.run_ps.return_value = None
        for name in ("/%2f", "/shop#part", "/shop\x7f", "/a\u0085b"):
            with self.subTest(name=name), self.assertRaises(SaltInvocationError):
                api.remove(name, "Lab")
        self.assertEqual(self.run_ps.call_count, 4)
