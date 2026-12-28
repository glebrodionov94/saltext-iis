from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_logging as api
from saltext.iis.states import iis_logging as state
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

    def test_log_defaults(self):
        start = dict(directory=r"%SystemDrive%\logs", logFormat=1, logExtFileFlags=1,
                     period=1, truncateSize=1048576, localTimeRollover=True,
                     logTargetW3C=1, enabled=True, customFields=[])
        end = dict(start, directory=r"D:\logs", logFormat=2, logExtFileFlags=3,
                   period=0, truncateSize=2097152, localTimeRollover=False, logTargetW3C=3)
        desired = dict(log_path=r"D:\logs", log_flags=["Time", "Date"], log_target_w3c="File,ETW",
                       log_truncate_size=2097152, log_local_time_rollover=False)
        self.run_ps.side_effect = [start, start, True, end, end, end, end]
        preview = api.set_(settings=desired, test=True)
        self.assertEqual(preview["changes"]["settings"]["log_period"], {"old": "Daily", "new": "MaxSize"})
        self.assertEqual(preview["changes"]["settings"]["log_format"], {"old": "NCSA", "new": "W3C"})
        self.assertEqual(api.set_(settings=desired)["changes"], preview["changes"])
        self.assertEqual(api.set_(settings=desired)["changes"], {})
        self.assertTrue(api.test(settings=desired))
        self.assertEqual(api.get()["settings"]["log_flags"], ["Date", "Time"])
        writes = [c for c in self.run_ps.call_args_list if "CommitChanges" in c.args[0]]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0].args[1]["values"], {k: v for k, v in end.items() if v != start[k]})

    def test_patch_custom_fields(self):
        keep = dict(log_field_name="trace", source_type="RequestHeader", source_name="X-Trace")
        add = dict(log_field_name="route", source_type="ResponseHeader", source_name="X-Route")
        drop = dict(log_field_name="old", source_type="ServerVariable", source_name="HOST")
        start = dict(directory=r"D:\logs", logFormat=2, logExtFileFlags=1, period=1,
                     truncateSize=1048576, localTimeRollover=False, logTargetW3C=1, enabled=True,
                     customFields=[keep, drop])
        end = dict(start, customFields=[keep, add])
        self.run_ps.side_effect = [start, True, end, end, end, True, end]
        desired = [add, dict(log_field_name="old", ensure="Absent")]
        changes = api.set_(settings=dict(log_custom_fields=desired))["changes"]
        self.assertEqual(changes["settings"]["log_custom_fields"]["new"], [keep, add])
        self.assertTrue(api.test(settings=dict(log_custom_fields=desired)))
        self.assertNotIn("ensure", add)
        with self.assertRaises(CommandExecutionError):
            api.set_(settings=dict(log_custom_fields=[dict(add, source_name="X-Other")]))

    def test_validation(self):
        for options in [dict(log_period="Daily", log_truncate_size=1048576),
                        dict(log_flags=["Date"], log_format="IIS"), dict(log_flags=["Unknown"]),
                        dict(enabled=1), dict(log_truncate_size=123), dict(log_path="relative"),
                        dict(log_custom_fields=[{"log_field_name": "x"}]),
                        dict(log_custom_fields=[{"log_field_name": "x", "source_name": "Authorization",
                                                 "source_type": "RequestHeader"}])]:
            with self.assertRaises(SaltInvocationError):
                api.set_(settings=options)
        self.run_ps.assert_not_called()

    def test_configured_state(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_logging.set": api.set_}, create=True
        ), patch.object(backend, "state", create=True) as adapter:
            state.configured("Label", settings=dict(log_period="Weekly"))
            args = adapter.call_args
            self.assertEqual(args.args, ("Label", state.__opts__, api.set_))
            self.assertNotIn("name", args.kwargs)
            self.assertEqual(args.kwargs["settings"]["log_period"], "Weekly")

    def test_absence_does_not_change_log_format(self):
        self.run_ps.return_value = dict(directory=r"D:\logs", logFormat=1, logExtFileFlags=1, period=1,
                                        truncateSize=1048576, localTimeRollover=False, logTargetW3C=1,
                                        enabled=True, customFields=[])
        self.assertEqual(api.set_(settings=dict(log_custom_fields=[dict(log_field_name="old", ensure="Absent")]),
                                  test=True)["changes"], {})

    def test_logging_reject_sensitive_aliases(self):
        for name in ("X-API.Key", "HTTP_X_SESSION_ID", "X-Auth", "QUERY_STRING", "UNENCODED_URL",
                     "X-Client-Credential", "X-Access-Key", "X-Passwd", "HTTP_X_CSRF_TOKEN"):
            with self.subTest(name=name), self.assertRaises(SaltInvocationError):
                api.set_(settings=dict(log_custom_fields=[dict(log_field_name="trace", source_type="ServerVariable",
                                                               source_name=name)]), test=True)
        self.run_ps.assert_not_called()
