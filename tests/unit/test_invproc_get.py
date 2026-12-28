"""Read-only single-record IIS inventory contracts."""

from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_backup, iis_worker
from saltext.iis.utils import a_worker, backend, c_backup


BACKUP = {"name": "Demo-001", "created_utc": "2026-01-01T00:00:00.0000000Z"}
WORKER = {"pid": 101, "apppool": "Web"}


@patch.object(backend, "run")
class InventoryGet(TestCase):
    def test_backup_metadata(self, run):
        run.return_value = {"items": [dict(BACKUP, name="Other"), dict(BACKUP, contents="hidden")]}
        self.assertEqual(iis_backup.get(name="demo-001"), BACKUP)
        run.assert_called_once_with(c_backup.READ + "@{items=$items}", {})
        self.assertIsNone(iis_backup.get("Demo-002"))

    def test_worker_identity(self, run):
        run.return_value = {"items": [dict(WORKER, pid=42), dict(WORKER, commandLine="hidden")]}
        self.assertEqual(iis_worker.get(pid=101), {"pid": 101, "application_pool": "Web"})
        run.assert_called_once_with(a_worker.READ, {"apppool": None})
        self.assertIsNone(iis_worker.get(102))

    def test_invalid_selector_before_read(self, run):
        for name in (None, True, "", "..", "CFGHISTORY_1", "*", "a/b", "nul"):
            with self.assertRaises(SaltInvocationError):
                iis_backup.get(name)
        for pid in (None, True, 0, -1, 2**32, 1.0, "101"):
            with self.assertRaises(SaltInvocationError):
                iis_worker.get(pid)
        run.assert_not_called()

    def test_missing_versus_invalid_inventory(self, run):
        for get, key, duplicate in (
            (iis_backup.get, "Demo-001", [BACKUP, dict(BACKUP, name="demo-001")]),
            (iis_worker.get, 101, [WORKER, dict(WORKER, apppool="Other")]),
        ):
            run.return_value = {"items": []}
            self.assertIsNone(get(key))
            for result in (None, {"items": duplicate}, {"items": [{}]}):
                run.return_value = result
                with self.assertRaises(CommandExecutionError):
                    get(key)