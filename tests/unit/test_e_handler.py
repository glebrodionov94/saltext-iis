from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_handler as api
from saltext.iis.states import iis_handler as state
from saltext.iis.utils import backend


def check_test(value):
    if not isinstance(value, bool):
        raise SaltInvocationError("Expected bool")


class Tests(TestCase):
    def setUp(self):
        self.run_ps = self.enter_patch("run")
        self.enter_patch("locked")
        self.enter_patch("check_test").side_effect = check_test

    def enter_patch(self, attr):
        mock = patch.object(backend, attr, create=True)
        self.addCleanup(mock.stop)
        return mock.start()

    def test_handler_rejects_nonportable_options_before_provider(self):
        self.run_ps.return_value = None
        for preview in (True, False):
            with self.subTest(preview=preview):
                with self.assertRaises(SaltInvocationError):
                    api.set_("Demo", settings=dict(path="*.demo\u00b2", verb="GET"), test=preview)
                self.run_ps.assert_not_called()

    def test_handler_lifecycle(self):
        desired = dict(path="*.demo", verb="GET,POST", modules="StaticFileModule",
                       allow_path_info=False, response_buffer_limit=0)
        row = dict(desired, name="Demo", require_access="Read", resource_type="File", type="",
                   script_processor="", pre_condition="")
        self.run_ps.side_effect = [None, None, True, row, row, row, row, True, None, None]
        preview = api.set_(handler="Demo", settings=desired, test=True)
        self.assertEqual(preview["changes"]["settings"]["response_buffer_limit"]["new"], 0)
        self.assertEqual(api.set_(handler="Demo", settings=desired)["changes"], preview["changes"])
        self.assertEqual(api.set_(handler="Demo", settings=desired)["changes"], {})
        self.assertTrue(api.test("Demo", settings=dict(path="*.demo", verb=["GET", "POST"])))
        self.assertTrue(api.remove("Demo")["changes"])
        self.assertFalse(api.remove("Demo")["changes"])
        self.assertEqual(sum("CommitChanges" in c.args[0] for c in self.run_ps.call_args_list), 2)

    def test_handler_state(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_handler.set": api.set_, "iis_handler.remove": api.remove}, create=True
        ), patch.object(backend, "state", create=True) as adapter:
            state.present("Label", handler="Demo", settings=dict(path="*.demo", verb=["GET"]), scope=dict(site="Site"))
            args = adapter.call_args
            self.assertEqual(args.args, ("Label", state.__opts__, api.set_))
            self.assertEqual(args.kwargs["handler"], "Demo")
            self.assertEqual(args.kwargs["scope"]["site"], "Site")
            self.assertEqual(args.kwargs["settings"]["path"], "*.demo")
            state.absent("Demo")
            adapter.assert_called_with("Demo", state.__opts__, api.remove, handler="Demo", scope=None)

    def test_missing_handler_and_guards(self):
        for options in [dict(response_buffer_limit=True), dict(response_buffer_limit=-1),
                        dict(script_processor="cmd.exe /c"), dict(allow_path_info="False"),
                        dict(verb=["*", "GET"]), dict(require_access="Admin")]:
            with self.assertRaises(SaltInvocationError):
                api.set_("Demo", settings=options)
        self.run_ps.assert_not_called()
        self.run_ps.return_value = None
        self.assertFalse(api.test("Missing"))
        with self.assertRaises(SaltInvocationError):
            api.set_("Missing")
        self.run_ps.side_effect = [None, False]
        with self.assertRaises(CommandExecutionError):
            api.set_("Missing", settings=dict(path="*.demo", verb=["GET"], modules=["StaticFileModule"]))

    def test_partial_update_lost_after_commit(self):
        row = dict(name="Demo", path="*.demo", verb="GET", modules="StaticFileModule",
                   allow_path_info=False, response_buffer_limit=0, require_access="Read",
                   resource_type="File", type="", script_processor="", pre_condition="")
        self.run_ps.side_effect = [row, True, None]
        with self.assertRaises(CommandExecutionError):
            api.set_("Demo", settings={"verb": ["POST"]})
        self.assertEqual(self.run_ps.call_args_list[1].args[1]["values"], {"verb": "POST"})

    def test_invalid_provider_types(self):
        self.run_ps.return_value = dict(name="Demo", path="*.demo", verb="GET", modules="StaticFileModule",
                                        allow_path_info="False", response_buffer_limit=0, require_access="Read",
                                        resource_type="File", type="", script_processor="", pre_condition="")
        with self.assertRaises(CommandExecutionError):
            api.get("Demo")

    def test_handler_options_cannot_carry_arguments(self):
        base = dict(name="Demo", path="*.demo", verb="GET", modules="StaticFileModule",
                    allow_path_info=False, response_buffer_limit=0, require_access="Read",
                    resource_type="File", type="", script_processor="", pre_condition="")
        for field, value in [
            ("script_processor", r"C:\Tools\app.exe --password=canary.exe"),
            ("script_processor", r"C:\Tools\app.exe -secret canary.dll"),
            ("script_processor", r"C:\Tools\app.dll|--token canary"),
            ("path", "*.demo?token=canary"), ("type", "Example, App, Password=canary"),
            ("pre_condition", "token=canary"), ("modules", "App --token canary"),
            ("verb", "GET,token=canary"),
        ]:
            with self.subTest(field=field):
                self.run_ps.reset_mock()
                self.run_ps.return_value = dict(base, **{field: value})
                with self.assertRaises(SaltInvocationError) as invalid:
                    api.set_("Demo", test=True, settings={field: value})
                self.assertNotIn("canary", str(invalid.exception))
                self.run_ps.assert_not_called()
                for operation in (api.get, lambda n: api.remove(n, test=True)):
                    with self.assertRaises(CommandExecutionError) as invalid:
                        operation("Demo")
                    self.assertNotIn("canary", str(invalid.exception))
