from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_mimetype as api
from saltext.iis.states import iis_mimetype as state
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

    def test_mapping_lifecycle(self):
        row = {"extension": ".webp", "mime_type": "image/webp"}
        self.run_ps.side_effect = [None, None, True, row, row, row, row, True, None, None]
        plan = api.set_(".webp", settings={"mime_type": "image/webp"}, scope=dict(site="Example"), test=True)
        self.assertEqual(self.run_ps.call_count, 1)
        self.assertEqual(plan["changes"]["settings"]["mime_type"], {"old": None, "new": "image/webp"})
        self.assertEqual(api.set_(".webp", settings={"mime_type": "image/webp"}, scope=dict(site="Example"))["changes"], plan["changes"])
        self.assertEqual(api.set_(".webp", settings={"mime_type": "image/webp"}, scope=dict(site="Example"))["changes"], {})
        self.assertTrue(api.test(".WEBP", settings={"mime_type": "image/WEBP"}, scope=dict(site="Example")))
        self.assertTrue(api.remove(".webp", scope=dict(site="Example"))["changes"])
        self.assertEqual(api.remove(".webp", scope=dict(site="Example"))["changes"], {})
        self.assertEqual(sum("CommitChanges" in c.args[0] for c in self.run_ps.call_args_list), 2)
        for call in self.run_ps.call_args_list:
            self.assertEqual(call.args[1]["site"], "Example")
            self.assertNotIn("Example", call.args[0])

    def test_bad_values_and_failed_readback(self):
        for args in [("pdf", "a/b"), (".pdf", "bad"), (".txt", None), (".*", "a/b")]:
            with self.assertRaises(SaltInvocationError):
                api.set_(args[0], settings={"mime_type": args[1]})
        with self.assertRaises(SaltInvocationError):
            api.remove(".pdf", scope=dict(site="../Other"))
        with self.assertRaises(SaltInvocationError):
            api.remove(".pdf", test="False")
        self.run_ps.assert_not_called()
        row = {"extension": ".txt", "mime_type": "text/plain"}
        self.run_ps.side_effect = [row, True, row]
        with self.assertRaises(CommandExecutionError):
            api.set_(".txt", settings={"mime_type": "text/html"})

    def test_state_identity(self):
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_mimetype.set": api.set_, "iis_mimetype.remove": api.remove}, create=True
        ), patch.object(backend, "state", create=True) as adapter:
            state.present("Label", settings={"mime_type": "text/plain"}, extension=".txt", scope=dict(site="Demo"))
            adapter.assert_called_once_with("Label", state.__opts__, api.set_, extension=".txt",
                                            settings={"mime_type": "text/plain"}, scope=dict(site="Demo"))
            state.absent(".txt")
            adapter.assert_called_with(".txt", state.__opts__, api.remove, extension=".txt", scope=None)

    def test_validate_before_lookup(self):
        with self.assertRaises(SaltInvocationError):
            api.test(".txt", settings={"mime_type": "bad"})
        self.run_ps.assert_not_called()

    def test_refuse_unexpected_mapping_on_read_and_remove(self):
        for extra in ({"mime_type": "text/plain; token=canary"}, {"unknown": "canary"}):
            self.run_ps.return_value = {"extension": ".txt", "mime_type": "text/plain", **extra}
            for call in (api.get, lambda ext: api.remove(ext, test=True)):
                with self.assertRaises(CommandExecutionError) as error:
                    call(".txt")
                self.assertNotIn("canary", str(error.exception))
