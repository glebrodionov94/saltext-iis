"""Exercise real Windows file handles without accessing IIS."""

import os
import tempfile
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from salt.exceptions import CommandExecutionError

from saltext.iis.utils import handler_scope


@skipUnless(os.name == "nt", "Windows file handles required")
class HandlerRecoveryTests(TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "web.config"
        info = dict(root=root.name, defaults={}, collision=False)
        run = patch.object(handler_scope.backend, "run", return_value=info)
        run.start()
        self.addCleanup(run.stop)
        self.values = dict(name="Demo", path="*", verb="GET")
        self.payload = dict(name="Demo", clear_inherited=False, ensure_present=True,
                            attributes={key: key for key in self.values})

    def _fail_save(self, failure):
        before = handler_scope.web_config(self.payload)
        operation = "fsync" if failure == "flush" else "write"
        original = getattr(os, operation)
        injected = False

        def fail_once(fd, *args):
            nonlocal injected
            if injected:
                return original(fd, *args)
            injected = True
            if failure == "short":
                return original(fd, args[0][:7])
            raise OSError("injected failure")

        with patch.object(os, operation, fail_once), self.assertRaisesRegex(
            CommandExecutionError, "Cannot safely manage IIS application web.config"
        ):
            handler_scope.web_config(self.payload, before, self.values)
        self.assertTrue(injected)

    def test_failed_write_removes_new_file(self):
        self._fail_save("write")
        self.assertFalse(self.path.exists())

    def test_short_write_removes_new_file(self):
        self._fail_save("short")
        self.assertFalse(self.path.exists())

    def test_failed_flush_removes_new_file(self):
        self._fail_save("flush")
        self.assertFalse(self.path.exists())

    def test_create_collision_keeps_other_file(self):
        self.path.write_bytes(b"other writer")
        with self.assertRaises(FileExistsError), handler_scope._pinned(
            self.path, write=True, create=True
        ):
            self.fail("CREATE_NEW opened an existing file")
        self.assertEqual(self.path.read_bytes(), b"other writer")

    def test_existing_file_restored(self):
        data = b"<configuration><!--keep--></configuration>\r\n"
        self.path.write_bytes(data)
        for failure in ("write", "short", "flush"):
            with self.subTest(failure=failure):
                self._fail_save(failure)
                self.assertEqual(self.path.read_bytes(), data)