from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_config_collection as collection
from saltext.iis.modules import iis_delegation as delegation
from saltext.iis.utils import backend, d_delegation


@patch.object(backend, "run")
class Inventory(TestCase):
    def test_collection(self, run):
        rows = [{"key": "TRACE", "local": False, "allowed": False},
                {"key": "PUT", "local": True, "allowed": True}]
        run.return_value = rows
        self.assertEqual(collection.list_("verbs", "Site/App"), rows)
        run.assert_called_once()
        script, payload = run.call_args.args
        self.assertNotIn("CommitChanges", script)
        self.assertEqual(payload, {"collection": "verbs", "attribute": "verb", "location": "Site/App"})
        for name, result in [("verbs", []), ("headerLimits", [{"key": "Cookie", "local": True, "size_limit": 0}]),
                             ("hiddenSegments", [{"key": "bin", "local": False}]),
                             ("fileExtensions", [{"key": ".ini", "local": True, "allowed": False}])]:
            run.return_value = result
            self.assertEqual(collection.list_(name), result)

    def test_collection_bad_response(self, run):
        row = {"key": "TRACE", "local": False, "allowed": False}
        for response in [None, row, [row, dict(row, key="trace")], [dict(row, key="*")],
                         [dict(row, allowed=1)], [dict(row, password="private")]]:
            run.return_value = response
            with self.assertRaises(CommandExecutionError) as error:
                collection.list_("verbs")
            self.assertNotIn("private", str(error.exception))

    def test_delegation(self, run):
        sections = sorted(d_delegation._SECTIONS)
        policy = {"override_mode": "Inherit", "effective": "Deny", "locked": True}
        rows = [dict(policy, section=name) for name in sections]
        run.return_value = rows
        self.assertEqual(delegation.list_("Site"), rows)
        run.assert_called_once()
        script, payload = run.call_args.args
        self.assertNotIn("CommitChanges", script)
        self.assertEqual(payload, {"sections": sections, "location": "Site"})
        run.return_value = policy
        self.assertEqual(delegation.get(sections[0], "Site"), policy)

    def test_delegation_bad_response(self, run):
        rows = [dict(section=name, override_mode="Inherit", effective="Allow", locked=False)
                for name in sorted(d_delegation._SECTIONS)]
        for change in [{"section": "system.webServer/sites"}, {"section": rows[1]["section"]},
                       {"locked": 0}, {"effective": "Inherit"}, {"password": "private"}]:
            run.return_value = [dict(rows[0], **change), *rows[1:]]
            with self.assertRaises(CommandExecutionError) as error:
                delegation.list_()
            self.assertNotIn("private", str(error.exception))

    def test_arguments_and_aliases(self, run):
        for mod in (collection, delegation):
            self.assertEqual(mod.__func_alias__["list_"], "list")
            self.assertEqual(mod.__func_alias__["set_"], "set")
        for func, args in [(collection.list_, ("customHeaders",)), (collection.list_, ("verbs", "../")),
                           (delegation.list_, ("*",))]:
            with self.assertRaises(SaltInvocationError):
                func(*args)
        run.assert_not_called()
