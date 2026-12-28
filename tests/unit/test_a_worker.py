"""Worker inventory must not expose requests or command lines."""

import unittest
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_worker as worker
from saltext.iis.utils import backend


class WorkerTest(unittest.TestCase):
    @patch.object(backend, "run", create=True)
    def test_inventory(self, run):
        expected = {"pid": 101, "application_pool": "Web"}
        run.return_value = {"items": [dict(pid=101, apppool="Web", commandLine="hidden")]}
        self.assertEqual(worker.list_(), [expected])
        self.assertEqual(worker.list_(application_pool="web"), [expected])
        self.assertEqual(run.call_args.args[1], {"apppool": "web"})
        self.assertEqual(worker.get(pid=101), expected)
        self.assertIsNone(worker.get(pid=102))
        run.return_value = {"items": []}
        self.assertEqual(worker.list_("missing"), [])

    @patch.object(backend, "run", create=True)
    def test_fail_closed(self, run):
        for selector in ("", False, "*", "a/b"):
            with self.assertRaises(SaltInvocationError):
                worker.list_(selector)
        run.assert_not_called()
        for result in (None, {}, {"items": [{"pid": True, "apppool": "Web"}]},
                       {"items": [{"pid": 4, "apppool": "Other"}]}):
            run.return_value = result
            with self.assertRaises(CommandExecutionError):
                worker.list_("Web")

    @patch.object(backend, "run", create=True)
    def test_worker_process_identity_is_unique_and_bounded(self, run):
        first = {"pid": 101, "apppool": "Web"}
        second = {"pid": 102, "apppool": "Web"}
        run.return_value = {"items": [second, first]}
        self.assertEqual(worker.list_(), [{"pid": pid, "application_pool": "Web"}
                                          for pid in (101, 102)])
        for invalid in (dict(first, apppool="Other"), first, dict(first, pid=2**32),
                        dict(second, apppool=" ")):
            run.return_value = {"items": [first, invalid]}
            with self.assertRaises(CommandExecutionError):
                worker.list_()

    @patch.object(backend, "run", create=True)
    def test_selector_validation(self, run):
        for pid in (0, -1, True, 2**32, 1.0, "1234", None):
            with self.assertRaises(SaltInvocationError):
                worker.get(pid=pid)
        with self.assertRaises(TypeError):
            worker.list_(apppool="Web")
        run.assert_not_called()
