from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_module as api
from saltext.iis.states import iis_module as state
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

    def test_fastcgi_rejects_nonportable_options_before_provider(self):
        self.run_ps.return_value = dict(handler=None, endpoint_setup=False)
        for preview in (True, False):
            with self.subTest(preview=preview):
                with self.assertRaises(SaltInvocationError):
                    api.set_("Demo", settings=dict(path=r"C:\Tools\demo.exe", request_path="*.demo\u00b2",
                             verb="GET"), test=preview)
                self.run_ps.assert_not_called()

    def test_fastcgi_lifecycle(self):
        desired = dict(module="Demo", settings=dict(path=r"C:\Tools\demo.exe", request_path="*.demo",
                       verb=["POST", "GET"]), scope=dict(site="Site"))
        handler = dict(_inherited=False, name="Demo", path="*.demo", verb="GET,POST", modules="FastCgiModule",
                       script_processor=desired["settings"]["path"], type="", pre_condition="",
                       response_buffer_limit=4194304, allow_path_info=False,
                       require_access="Script", resource_type="Unspecified")
        missing = dict(handler=None, endpoint_setup=False)
        partial = dict(handler=handler, endpoint_setup=False)
        full = dict(handler=handler, endpoint_setup=True)
        self.run_ps.side_effect = [missing, missing, True, full, full, full, partial, True, full,
                                   full, full, True, missing, missing]
        preview = api.set_(**desired, test=True)
        self.assertEqual(preview["changes"]["relations"]["endpoint_setup"], {"old": False, "new": True})
        self.assertEqual(api.set_(**desired)["changes"], preview["changes"])
        self.assertEqual(api.set_(**desired)["changes"], {})
        self.assertTrue(api.test(**desired))
        self.assertEqual(list(api.set_(**desired)["changes"]["relations"]), ["endpoint_setup"])
        self.assertTrue(api.get("Demo", scope=dict(site="Site"))["relations"]["endpoint_setup"])
        removed = api.remove("Demo", scope=dict(site="Site"))["changes"]
        self.assertEqual(removed["identity"]["module"], "Demo")
        self.assertEqual(removed["exists"], {"old": True, "new": False})
        self.assertNotIn("relations", removed)
        self.assertNotIn("endpoint_setup", removed)
        self.assertFalse(api.remove("Demo", scope=dict(site="Site"))["changes"])
        writes = [c for c in self.run_ps.call_args_list if "CommitChanges" in c.args[0]]
        self.assertEqual(len(writes), 3)
        self.assertEqual(writes[1].args[1]["values"], {})
        self.assertTrue(writes[2].args[1]["remove"])
        for call in self.run_ps.call_args_list:
            self.assertEqual(call.args[1]["site"], "Site")
            self.assertNotIn(desired["settings"]["path"], call.args[0])

    def test_module_state(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_module.set": api.set_, "iis_module.remove": api.remove}, create=True
        ), patch.object(backend, "state", create=True) as adapter:
            settings = dict(path=r"C:\Tools\demo.exe", request_path="*.demo", verb=["GET"])
            state.present("Label", settings=settings, module="Demo")
            adapter.assert_called_with("Label", state.__opts__, api.set_, module="Demo", scope=None,
                                       settings=settings)
            state.absent("Label", module="Demo", scope=dict(site="Example"))
            adapter.assert_called_with("Label", state.__opts__, api.remove, module="Demo", scope=dict(site="Example"))

    def test_no_takeover(self):
        with self.assertRaises(SaltInvocationError):
            api.set_("Demo", settings=dict(path=r"C:\Tools\demo.exe", request_path="*.demo",
                                           verb=["GET"], module_type="Other"))
        self.run_ps.assert_not_called()
        self.run_ps.return_value = dict(handler={"modules": "Other"}, endpoint_setup=False)
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo")
        self.assertEqual(self.run_ps.call_count, 1)

    def test_module_rejects_handler_options_before_lookup(self):
        options = dict(path=r"C:\Tools\demo.exe", request_path="*.demo", verb="GET")
        self.run_ps.return_value = dict(handler=None, endpoint_setup=False)
        for extra in [dict(request_path="*.demo?password=canary"),
                      dict(path=r"C:\Tools\demo.exe --password=canary.exe")]:
            with self.assertRaises(SaltInvocationError) as error:
                api.set_(module="Demo", test=True, settings=dict(options, **extra))
            self.assertNotIn("canary", str(error.exception))
        self.run_ps.assert_not_called()
