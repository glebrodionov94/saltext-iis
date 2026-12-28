"""ApplicationHost handler ownership on a synthetic mapped IIS configuration."""

import os
import xml.etree.ElementTree as ET
from unittest import TestCase, skipUnless

import test_handler_scope
from salt.exceptions import CommandExecutionError

from saltext.iis.modules import iis_handler as api


@skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class HandlerOwnershipTests(TestCase):
    def setUp(self):
        test_handler_scope.ApplicationTests.setUp(self)
        tree = ET.parse(self.file)
        handlers = tree.find(f"location[@path='{self.site}/demo']/system.webServer/handlers")
        ET.SubElement(handlers, "remove", name="Parent")
        tree.write(self.file)
        self.suppressed = dict(self.target, handler="Parent")

    def test_present_cannot_shadow_local_remove(self):
        before = self.file.read_bytes()
        self.assertEqual(api.get("Parent", scope=dict(site=self.site))["settings"]["path"], "*.parent")
        self.assertIsNone(api.get(**self.suppressed))
        for preview in (True, False):
            with self.subTest(preview=preview):
                with self.assertRaises(CommandExecutionError):
                    api.set_(**self.suppressed, settings=self.fields, test=preview)
                self.assertEqual(self.file.read_bytes(), before)

    def test_absent_and_unrelated_changes_preserve_remove(self):
        before = self.file.read_bytes()
        self.assertFalse(api.remove(**self.suppressed)["changes"])
        self.assertEqual(self.file.read_bytes(), before)
        self.assertTrue(api.set_(**self.target, settings=self.fields)["changes"])
        self.assertTrue(api.remove(**self.target)["changes"])
        self.assertIsNone(api.get(**self.suppressed))
        self.assertCountEqual(
            test_handler_scope.ApplicationTests.entries(self), [("add", "Keep"), ("remove", "Parent")]
        )
