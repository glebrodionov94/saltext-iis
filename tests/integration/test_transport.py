"""Read-only probe for an explicitly selected IIS lab."""

import unittest
from salt.exceptions import CommandExecutionError
from saltext.iis.utils import backend as b


class Transport(unittest.TestCase):
    def test_virtual(self):
        self.assertEqual(b.virtual("iis_site"), "iis_site")
        self.assertEqual(b.state_virtual("iis_site", {"iis_site.set": True}, "set"), "iis_site")
        self.assertFalse(b.state_virtual("iis_site", {}, "set")[0])

    def test_data_not_code(self):
        marker = "Привет `\" $(throw) ' ; \n"
        with b.locked(), b.locked():
            value = b.run("@{text=$p.text; count=$sm.Sites.Count; rows=@(1)}", {"text": marker})
        self.assertEqual(value["text"], marker)
        self.assertGreaterEqual(value["count"], 0)
        self.assertEqual(value["rows"], [1])
        self.assertIsNone(b.run("$null", {}))
        self.assertIsNone(b.run("$nothing = 42", {}))
        self.assertEqual(b.run("Write-Output -NoEnumerate @(1)", {}), [1])

    def test_failure_redaction(self):
        with self.assertRaises(CommandExecutionError) as err:
            b.run("throw $p.text", {"text": "SECRET"})
        self.assertNotIn("SECRET", str(err.exception))