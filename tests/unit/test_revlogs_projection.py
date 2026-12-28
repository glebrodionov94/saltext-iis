"""Logging inventory must be safe to reuse as a patch against the same defaults."""

from itertools import product
from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import SaltInvocationError

from saltext.iis.modules import iis_logging as api
from saltext.iis.utils import backend


TRACE = dict(log_field_name="trace", source_type="RequestHeader", source_name="X-Trace")
DEFAULTS = dict(directory=r"%SystemDrive%\inetpub\logs\LogFiles", logFormat=2,
                logExtFileFlags=3, period=1, truncateSize=20971520, localTimeRollover=False,
                logTargetW3C=1, enabled=True, customFields=[])


@patch.object(backend, "locked")
@patch.object(backend, "run")
class ProjectionTests(TestCase):
    def round_trip(self, run, row):
        run.return_value = row
        output = api.get()
        settings = output["settings"]
        self.assertTrue(api.test(settings=settings))
        preview = api.set_(settings=settings, test=True)
        self.assertIs(preview["result"], True)
        self.assertEqual(preview["changes"], {})
        self.assertFalse(any("CommitChanges" in c.args[0] for c in run.call_args_list))
        run.reset_mock()
        return output

    def test_daily(self, run, lock):
        output = self.round_trip(run, DEFAULTS)
        self.assertEqual(output["meta"]["inactive"], {"log_truncate_size": 20971520, "log_custom_fields": []})

    def test_formats_and_rollover(self, run, lock):
        for fmt, period, target, fields in product(range(3), range(5), range(4), ([], [TRACE])):
            with self.subTest(fmt=fmt, period=period, target=target, fields=fields):
                row = dict(DEFAULTS, logFormat=fmt, period=period, logTargetW3C=target, customFields=fields)
                output = self.round_trip(run, row)
                settings = output["settings"]
                inactive = output["meta"]["inactive"]
                self.assertEqual(settings["log_period"], ("MaxSize", "Daily", "Weekly", "Monthly", "Hourly")[period])
                self.assertEqual(settings["log_format"], ("IIS", "NCSA", "W3C")[fmt])
                for key, value, active in (
                    ("log_truncate_size", row["truncateSize"], period == 0),
                    ("log_flags", ["Date", "Time"], fmt == 2),
                    ("log_target_w3c", ("", "File", "ETW", "File,ETW")[target], fmt == 2 and target != 0),
                    ("log_custom_fields", fields, fmt == 2 and bool(fields)),
                ):
                    self.assertEqual((settings if active else inactive)[key], value)
                    self.assertNotIn(key, inactive if active else settings)

    def test_read_only_values(self, run, lock):
        unsafe = dict(TRACE, source_name="Authorization")
        for row in (dict(DEFAULTS, logFormat=3), dict(DEFAULTS, logExtFileFlags=0),
                    dict(DEFAULTS, customFields=[unsafe]), dict(DEFAULTS, directory=r"\\server\logs"),
                    dict(DEFAULTS, period=0, truncateSize=0)):
            with self.subTest(row=row):
                output = self.round_trip(run, row)
                if row["logExtFileFlags"] == 0:
                    self.assertEqual(output["meta"]["inactive"]["log_flags"], [])
                else:
                    self.assertTrue(output["meta"]["read_only"])

    def test_no_implicit_clear(self, run, lock):
        run.return_value = dict(DEFAULTS, customFields=[TRACE])
        self.assertTrue(api.test())
        self.assertEqual(api.set_(test=True)["changes"], {})
        self.assertTrue(api.test(settings={}))
        self.assertEqual(api.set_(settings={})["changes"], {})
        run.reset_mock()
        for invalid in ({"log_custom_fields": []}, {"log_flags": []}, {"log_target_w3c": ""},
                        {"log_format": "Custom"}, {"log_format": "IIS", "log_custom_fields": [TRACE]},
                        {"log_period": "Daily", "log_truncate_size": 20971520}):
            with self.subTest(invalid=invalid), self.assertRaises(SaltInvocationError):
                api.set_(settings=invalid, test=True)
        run.assert_not_called()
