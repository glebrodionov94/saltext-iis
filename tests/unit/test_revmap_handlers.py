"""Round-trip and local suppression regressions on synthetic IIS configurations."""

import os
import xml.etree.ElementTree as ET
from unittest import TestCase, skipUnless
from unittest.mock import patch

import test_handler_scope
from test_invmap_inventory import ROW, SERVER
from salt.exceptions import CommandExecutionError

from saltext.iis.modules import iis_handler, iis_module
from saltext.iis.states import iis_handler as state
from saltext.iis.utils import backend


class ProjectionTests(TestCase):
    @patch.object(backend, "run")
    def test_unrepresentable_rows_are_summarized_and_direct_reads_fail(self, run):
        for api, key, invalid in (
            (iis_handler, "handler", [dict(modules=""), dict(path=""), dict(verb=""), dict(verb="GET, GET")]),
            (iis_module, "module", [dict(script_processor=""), dict(path=""), dict(verb="GET,GET")]),
        ):
            for fields in invalid:
                with self.subTest(api=key, fields=fields):
                    row = dict(ROW, **fields)
                    extra = dict(endpoint_setup=True) if api is iis_module else {}
                    run.return_value = dict(rows=[dict(row, **extra), dict(ROW, name="Good", **extra)])
                    bad, good = api.list_()
                    self.assertEqual(bad, {key: "Demo", "scope": SERVER, "meta": {"supported": False}})
                    run.return_value = dict(handler=row, **extra) if extra else row
                    with self.assertRaises(CommandExecutionError):
                        api.get("Demo")
                    valid = dict(ROW, name="Good")
                    run.return_value = dict(handler=valid, **extra) if extra else valid
                    self.assertEqual(api.get("Good"), good)
                    self.assertTrue(api.test("Good", scope=good["scope"], settings=good["settings"]))


@skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class MappedTests(TestCase):
    def setUp(self):
        test_handler_scope.ApplicationTests.setUp(self)
        self.scope = dict(self.target["scope"], configuration_scope="web_config")
        self.remove = '<remove name="Parent"/>'
        self.add = '<add name="Parent" path="*.override" verb="GET" modules="StaticFileModule"/>'

    def write_local(self, directives):
        xml = f"<configuration><system.webServer><handlers>{directives}</handlers></system.webServer></configuration>"
        self.web.write_text(xml, encoding="utf-8")
        return self.web.read_bytes()

    def test_remove_only_is_absent_and_protected(self):
        before = self.write_local(self.remove)
        self.assertEqual(iis_handler.list_(self.scope), [])
        self.assertIsNone(iis_handler.get("Parent", self.scope))
        self.assertFalse(iis_handler.test("Parent", self.scope))
        self.assertFalse(iis_handler.test("Parent", self.scope, clear_inherited=True))
        for preview in (True, False):
            with patch.object(state, "__opts__", {"test": preview}, create=True), patch.object(
                state, "__salt__", {"iis_handler.remove": iis_handler.remove}, create=True
            ):
                result = state.absent("Label", handler="Parent", scope=self.scope)
                self.assertIs(result["result"], True)
                self.assertEqual(result["changes"], {})
            for clear in (None, True):
                with self.assertRaises(CommandExecutionError):
                    iis_handler.set_("Parent", self.scope, self.fields, clear_inherited=clear, test=preview)
            self.assertEqual(self.web.read_bytes(), before)

    def test_remove_blocks_creation_even_without_apphost_collision(self):
        before = self.write_local('<remove name="Missing"/>')
        for preview in (True, False):
            with self.assertRaises(CommandExecutionError):
                iis_handler.set_("Missing", self.scope, self.fields, test=preview)
        self.assertEqual(self.web.read_bytes(), before)

    def test_override_edits_only_add(self):
        before = self.write_local(self.remove + self.add)
        row = iis_handler.get("Parent", self.scope)
        self.assertEqual(iis_handler.list_(self.scope), [row])
        self.assertTrue(iis_handler.test("Parent", self.scope, row["settings"]))
        options = dict(handler="Parent", scope=self.scope, settings={"verb": ["POST"]})
        with self.assertRaises(CommandExecutionError):
            iis_handler.set_(**options, clear_inherited=True)
        preview = iis_handler.set_(**options, test=True)
        self.assertEqual(before, self.web.read_bytes())
        self.assertEqual(preview["changes"], iis_handler.set_(**options)["changes"])
        self.assertTrue(iis_handler.test(**options))
        self.assertTrue(iis_handler.remove("Parent", self.scope)["changes"])
        self.assertFalse(iis_handler.remove("Parent", self.scope)["changes"])
        nodes = ET.parse(self.web).find("system.webServer/handlers")
        self.assertEqual([(n.tag, n.attrib) for n in nodes], [("remove", {"name": "Parent"})])

    def test_ambiguous_directives_fail_closed(self):
        for directives in (self.add + self.remove, self.remove * 2):
            before = self.write_local(directives)
            with self.assertRaises(CommandExecutionError):
                iis_handler.list_(self.scope)
            with self.assertRaises(CommandExecutionError):
                iis_handler.remove("Parent", self.scope)
            self.assertEqual(self.web.read_bytes(), before)

    def test_mapped_projections(self):
        tree = ET.parse(self.file)
        handlers = tree.find("system.webServer/handlers")
        ET.SubElement(handlers, "add", name="Empty", path="*", verb="GET", modules="")
        ET.SubElement(handlers, "add", name="Duplicate", path="*", verb="POST,POST",
                      modules="FastCgiModule", scriptProcessor=r"C:\Tools\demo.exe")
        ET.SubElement(handlers, "add", name="NoProcessor", path="*", verb="GET", modules="FastCgiModule")
        tree.write(self.file)
        for api, key, bad in ((iis_handler, "handler", {"Empty", "Duplicate"}),
                              (iis_module, "module", {"Duplicate", "NoProcessor"})):
            rows = api.list_()
            self.assertEqual({row[key] for row in rows if not row["meta"]["supported"]}, bad)
            for row in rows:
                if row[key] not in bad:
                    self.assertTrue(api.test(row[key], row["scope"], row["settings"]))

    def test_default_modules_on_creation(self):
        self.assertTrue(iis_handler.set_("Auto", settings={"path": "*.auto", "verb": "GET"})["changes"])
        row = iis_handler.get("Auto")
        self.assertTrue(iis_handler.test("Auto", settings=row["settings"]))
