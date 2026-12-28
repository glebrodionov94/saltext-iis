from unittest import TestCase, mock

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend
from saltext.iis.modules import iis_backup as api


ROW = {"name": "Demo-001", "created_utc": "2025-01-01T00:00:00.0000000Z"}
EMPTY = {"items": [], "safe": True}
FULL = {"items": [ROW], "safe": True}


class Backup(TestCase):

    def setUp(self):
        def validate(value):
            if type(value) is not bool:
                raise SaltInvocationError("test")
        for attr in ("locked", "run", "state", "check_test"):
            patcher = mock.patch.object(backend, attr, create=True)
            setattr(self, "run_ps" if attr == "run" else attr, patcher.start())
            self.addCleanup(patcher.stop)
        self.check_test.side_effect = validate

    def test_incomplete_or_colliding_backup_is_not_safe(self):
        for snapshot in (dict(FULL, safe=False), dict(EMPTY, safe=False)):
            self.run_ps.return_value = snapshot
            for operation in (api.create, api.remove):
                with self.assertRaises(CommandExecutionError):
                    operation("Demo-001", test=True)
        self.assertEqual(self.run_ps.call_count, 4)

    def test_confirmed_create_requires_valid_directory(self):
        self.run_ps.side_effect = [EMPTY, True, dict(FULL, safe=False)]
        with self.assertRaises(CommandExecutionError):
            api.create("Demo-001")
        self.assertEqual(self.run_ps.call_count, 3)

    def test_inventory(self):
        self.run_ps.side_effect = [EMPTY, FULL, None, {"items": [{}]}, {"items": [ROW, ROW]}]
        self.assertEqual(api.list_(), [])
        self.assertEqual(api.list_(), [ROW])
        for _ in range(3):
            with self.assertRaises(CommandExecutionError):
                api.list_()
    def test_create_remove_repeat(self):
        self.run_ps.side_effect = [EMPTY, EMPTY, True, FULL, FULL, FULL, True, EMPTY, EMPTY]
        preview = api.create("Demo-001", test=True)
        self.assertIsNone(preview["result"])
        self.assertEqual(preview["changes"], {"identity": {"name": "Demo-001"},
                                               "exists": {"old": False, "new": True}})
        self.assertEqual(api.create("Demo-001"), backend.outcome(preview["changes"], False))
        self.assertEqual(api.create("demo-001"), backend.outcome({}, False))
        self.assertEqual(api.remove("demo-001")["changes"], {
            "identity": {"name": "Demo-001"}, "exists": {"old": True, "new": False}})
        self.assertEqual(api.remove("demo-001"), backend.outcome({}, False))
        self.assertEqual(self.run_ps.call_count, 9)

    def test_invalid_names(self):
        for name in (None, "", "..", "../bad", "x*", "x.", "A[1]", "COM1.txt", "nul", "CFGHISTORY_1", "a:b"):
            with self.assertRaises(SaltInvocationError):
                api.remove(name)
        self.run_ps.assert_not_called()

    def test_failed_or_stale(self):
        self.run_ps.side_effect = [EMPTY, False, FULL, True, FULL]
        with self.assertRaises(CommandExecutionError):
            api.create("Demo-001")
        with self.assertRaises(CommandExecutionError):
            api.remove("Demo-001")
        self.assertEqual(self.run_ps.call_count, 5)

    def test_require_utc_metadata(self):
        for timestamp in (True, "yesterday", "2025-02-31T12:00:00Z", "2025-01-01T12:00:00"):
            self.run_ps.return_value = {"items": [dict(ROW, created_utc=timestamp)]}
            with self.assertRaises(CommandExecutionError):
                api.get("Demo-001")
