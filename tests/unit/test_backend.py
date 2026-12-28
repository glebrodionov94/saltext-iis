import unittest
from unittest.mock import Mock

from salt.exceptions import SaltInvocationError
from saltext.iis.utils import backend as b


class BackendTests(unittest.TestCase):
    def test_preview_and_noop(self):
        for preview, changes, expected in [(True, {}, True), (True, {"x": 1}, None), (False, {"x": 1}, True)]:
            apply = Mock(return_value={"changes": changes})
            result = b.state("id", {"test": preview}, apply, name="resource")
            self.assertIs(result["result"], expected)
            self.assertEqual(result["changes"], changes)
            apply.assert_called_once_with(name="resource", test=preview)

    def test_reject_ambiguous_test(self):
        for invalid in [None, "false", 1, 0, []]:
            apply = Mock()
            self.assertFalse(b.state("x", {"test": invalid}, apply)["result"])
            apply.assert_not_called()
            with self.assertRaises(SaltInvocationError):
                b.check_test(invalid)

    def test_redact_and_reject_bad_response(self):
        for fn in [Mock(side_effect=RuntimeError("SECRET")), Mock(return_value={"result": False, "changes": {"x": "SECRET"}}), Mock(return_value={})]:
            result = b.state("x", {"test": False}, fn)
            self.assertIs(result["result"], False)
            self.assertNotIn("SECRET", str(result))
