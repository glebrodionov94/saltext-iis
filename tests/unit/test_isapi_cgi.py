from unittest import TestCase
from unittest.mock import Mock, patch

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_isapi_cgi as api
from saltext.iis.utils import backend

PATH = r"C:\Program Files (x86)\1cv8\bin\wsisapi.dll"
ROW = dict(path=PATH, allowed=False, description="Demo", group_id="001")


class RestrictionTests(TestCase):
    def setUp(self):
        for attr in ("run", "locked"):
            context = patch.object(backend, attr)
            self.addCleanup(context.stop)
            setattr(self, attr, context.start())

    def test_inventory_and_selection(self):
        self.run.return_value = [ROW]
        row = dict(path=PATH, settings=dict(allowed=False, description="Demo", group_id="001"))
        self.assertEqual(api.list_(), [row])
        self.assertEqual(api.get(PATH.upper()), row)
        self.assertTrue(api.test(PATH, row["settings"]))
        self.assertFalse(api.test(PATH, settings={"description": "demo"}))
        self.run.return_value = []
        self.assertIsNone(api.get(PATH))
        self.assertFalse(api.test(PATH))

    def test_invalid_selector(self):
        for path in (None, 42, "foo.dll", r"C:foo.dll", r"C:\*.exe", r"C:\foo.exe -x",
                     r"C:\foo.dll|args.exe", r"C:\foo.exe -x.exe", r"C:\..\foo.dll",
                     r"C:\bin\.dll", r"C:\foo.txt", PATH + "\n", r"C:\foo.dll:bar.dll"):
            with self.subTest(path=path), self.assertRaises(SaltInvocationError):
                api.get(path)
        self.run.assert_not_called()

    def test_invalid_response(self):
        for rows in ([ROW, dict(ROW, path=PATH.upper())], [dict(ROW, allowed=0)],
                     [dict(ROW, path=r"C:\wrong.exe")], [dict(ROW, group_id=None)], None, {}):
            self.run.return_value = rows
            with self.assertRaises(CommandExecutionError):
                api.get(PATH)

    def test_strict_arguments(self):
        for fn in (api.set_, api.remove, api.allow, api.deny):
            with self.assertRaises(SaltInvocationError):
                fn(PATH, test=0)
        for kwargs in (dict(allowed=1), dict(description=[]), dict(group_id="x\ny")):
            with self.assertRaises(SaltInvocationError):
                api.set_(PATH, settings=kwargs)
        self.run.assert_not_called()

    def test_missing_guards(self):
        self.run.return_value = []
        for preview in (True, False):
            with self.assertRaises(SaltInvocationError):
                api.set_(PATH, settings={"description": "Demo"}, test=preview)
            for fn in (api.allow, api.deny):
                with self.assertRaises(CommandExecutionError):
                    fn(PATH, test=preview)
            self.assertEqual(api.remove(PATH, test=preview), backend.outcome({}, False))
        self.assertEqual(self.run.call_count, 8)

    def test_preview_repeat_and_verification(self):
        self.run.return_value = [ROW]
        expected = {"identity": {"path": PATH.upper()}, "settings": {"allowed": {"old": False, "new": True}}}
        self.assertEqual(api.allow(PATH.upper(), test=True), backend.outcome(expected, True))
        self.assertEqual(api.deny(PATH), backend.outcome({}, False))
        self.assertEqual(api.set_(PATH.lower(), settings={"description": "Demo"}), backend.outcome({}, False))
        self.assertEqual(self.run.call_count, 3)
        self.run.side_effect = [[ROW], True, [dict(ROW, allowed=True)]]
        self.assertEqual(api.allow(PATH.upper()), backend.outcome(expected, False))
        self.assertEqual(self.run.call_args_list[-2].args[1]["before"], ROW)
        self.assertEqual(self.locked.call_count, 4)

    def test_failed_or_incomplete_write(self):
        for result in (1, False, None):
            self.run.side_effect = [[ROW], result]
            with self.assertRaises(CommandExecutionError):
                api.remove(PATH)
        for after in ([ROW], [], [dict(ROW, allowed=True, group_id="")]):
            self.run.side_effect = [[ROW], True, after]
            with self.assertRaises(CommandExecutionError):
                api.allow(PATH)

    def test_inventory_rejects_ambiguous_or_unsafe_paths(self):
        for rows in ([ROW, dict(ROW, path=PATH.lower())], [dict(ROW, path=PATH + " -SECRET")]):
            self.run.return_value = rows
            with self.assertRaises(CommandExecutionError) as error:
                api.list_()
            self.assertNotIn("SECRET", str(error.exception))


class StateTests(TestCase):
    def setUp(self):
        from saltext.iis.states import iis_isapi_cgi as state

        self.state = state
        self.opts = {"test": True}
        self.set = Mock(return_value=backend.outcome({"settings": {"allowed": {"old": False, "new": True}}}, True))
        self.remove = Mock(return_value=backend.outcome({}, False))
        functions = {"iis_isapi_cgi.set": self.set, "iis_isapi_cgi.remove": self.remove}
        for name, value in (("__opts__", self.opts), ("__salt__", functions)):
            context = patch.object(state, name, value, create=True)
            self.addCleanup(context.stop)
            context.start()

    def test_state_contract(self):
        self.assertEqual(self.state.__virtual__(), "iis_isapi_cgi")
        ret = self.state.present("label", PATH, dict(allowed=True, description="Demo", group_id="001"))
        self.assertIsNone(ret["result"])
        self.assertEqual(ret["name"], "label")
        self.set.assert_called_once_with(path=PATH, settings=dict(allowed=True, description="Demo", group_id="001"), test=True)
        self.opts["test"] = False
        self.assertIs(self.state.absent("label", PATH)["result"], True)
        self.remove.assert_called_once_with(path=PATH, test=False)
        self.remove.side_effect = CommandExecutionError("SECRET")
        ret = self.state.absent("label", PATH)
        self.assertIs(ret["result"], False)
        self.assertNotIn("SECRET", str(ret))
