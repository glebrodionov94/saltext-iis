import unittest
from unittest.mock import Mock

from salt.exceptions import SaltInvocationError
from saltext.iis.utils import backend as b


class BackendTests(unittest.TestCase):
    def test_preview_and_noop(self):
        for preview, changes, expected in [(True, {}, True), (True, {"x": 1}, None), (False, {"x": 1}, True)]:
            apply = Mock(return_value=b.outcome(changes, preview))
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
    def test_contract(self):
        from saltext.iis.utils import contract as c
        self.assertEqual(c.scope(None), {"configuration_scope": "apphost"})
        for invalid in [{}, {"site": None}, {"application":"/"}, {"configuration_scope":"web_config"}, {"site":"a/b"}]:
            with self.assertRaises(SaltInvocationError):
                c.scope(invalid, application=True, web_config=True)
        self.assertEqual(c.settings({"x":False}, ["x"]), {"x":False})
        for value in [{"x": None}, {"y": True}, []]:
            with self.assertRaises(SaltInvocationError):
                c.settings(value, ["x"])
    def test_partial_site_failure(self):
        from saltext.iis.modules import iis_site
        from unittest.mock import patch
        old = dict(name="Lab", state="Stopped", site_id=1, server_auto_start=True)
        with patch.object(b, "locked"), patch.object(b, "run", side_effect=[
            old, True, dict(old, server_auto_start=False), False
        ]):
            result = b.state("id", {}, iis_site.set_, site="Lab", settings={"server_auto_start": False},
                             runtime_state="Started")
        self.assertIs(result["result"], False)
        self.assertEqual(result["changes"], {"identity": {"site": "Lab"},
                         "settings": {"server_auto_start": {"old": True, "new": False}}})
