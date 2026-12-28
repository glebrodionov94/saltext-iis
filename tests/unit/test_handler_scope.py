"""Application handler scope checks; no native operation without a mapped manager."""

import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from test_e_mapped import _CONFIG, _MAPPED

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_handler as api
from saltext.iis.states import iis_handler as state
from saltext.iis.utils import backend


class ScopeTests(TestCase):
    @patch.object(backend, "run")
    def test_require_explicit_scope(self, run):
        for options in (
            dict(application="/demo"), dict(site="Demo", configuration_scope="web_config"),
            dict(site="Demo", clear_inherited=True), dict(configuration_scope="web.config"),
            dict(site="Demo", application="/demo", clear_inherited=1),
            dict(site="Demo", application="/demo", clear_inherited="true"),
            dict(site="Demo", application="/demo", test=1),
            *(dict(site="Demo", application=value) for value in (
                "", "demo", "//host/share", "/a/../b", "/a/", "/a%20b", "/a:b", "/a\\b"
            )),
        ):
            with self.subTest(options=options), self.assertRaises(SaltInvocationError):
                api.set_("Name", settings={"path": "*", "verb": ["*"]},
                         clear_inherited=options.pop("clear_inherited", None),
                         test=options.pop("test", False), scope=options)
        run.assert_not_called()

    def test_state_scope(self):
        options = dict(site="Demo", application="/app", configuration_scope="web_config")
        with patch.object(state, "__opts__", {"test": True}, create=True), patch.object(
            state, "__salt__", {"iis_handler.set": api.set_, "iis_handler.remove": api.remove}, create=True
        ), patch.object(backend, "state") as adapter:
            state.present("Label", handler="Name", clear_inherited=True, scope=options)
            self.assertIs(adapter.call_args.kwargs["clear_inherited"], True)
            for k, v in options.items():
                self.assertEqual(adapter.call_args.kwargs["scope"][k], v)
            state.absent("Label", handler="Name", scope=options)
            adapter.assert_called_with("Label", state.__opts__, api.remove, handler="Name", scope=options)

    @patch.object(backend, "locked")
    @patch.object(backend, "run")
    def test_detect_lost_neighbors_and_clear(self, run, lock):
        target = dict(scope=dict(site="Site", application="/app"), handler="Demo")
        row = dict(name="Demo", path="*.demo", verb="GET", modules="StaticFileModule",
                   allow_path_info=False, response_buffer_limit=0, require_access="Read",
                   resource_type="File", type="", script_processor="", pre_condition="", _inherited=False)
        before = dict(row=row, cleared=True, neighbors=["Keep"])
        for after in (dict(row=None, cleared=True, neighbors=[]),
                      dict(row=None, cleared=False, neighbors=["Keep"])):
            run.side_effect = [before, True, after]
            with self.assertRaises(CommandExecutionError):
                api.remove(**target)


@skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class ApplicationTests(TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.directory = Path(root.name)
        self.web = self.directory / "web.config"
        self.file = self.directory / "applicationHost.config"
        self.site = "SaltTest" + uuid.uuid4().hex
        tree = ET.fromstring(_CONFIG.format(site=self.site))
        site_root = self.directory / "site-root"
        site_root.mkdir()
        tree.find(".//application[@path='/']/virtualDirectory").set("physicalPath", str(site_root))
        tree.find("configSections/sectionGroup/section[@name='handlers']").set("overrideModeDefault", "Allow")
        app = ET.SubElement(tree.find("system.applicationHost/sites/site"), "application", path="/demo")
        ET.SubElement(app, "virtualDirectory", path="/", physicalPath=str(self.directory))
        location = ET.SubElement(tree, "location", path=self.site + "/demo")
        self.local = '<handlers><add name="Keep" path="*.keep" verb="GET" modules="StaticFileModule" preCondition="bitness64" /></handlers>'
        ET.SubElement(location, "system.webServer").append(ET.fromstring(self.local))
        ET.ElementTree(tree).write(self.file)
        self.target = dict(scope=dict(site=self.site, application="/demo"), handler="Demo")
        self.fields = dict(path="*", verb="*", modules="IsapiModule",
                           script_processor=r"C:\Program Files (x86)\Demo\wsisapi.dll", resource_type="Unspecified")
        run = backend.run

        def isolated(script, payload):
            script = script.replace('$env:SystemRoot\\System32\\inetsrv\\config\\applicationHost.config', '$($p.fixture)')
            return run(_MAPPED + script, dict(payload, fixture=str(self.file), marker=self.site))

        provider = patch.object(backend, "run", side_effect=isolated)
        self.addCleanup(provider.stop)
        provider.start()

    def test_existing_application_required(self):
        for path in ("/other", "/demo/child"):
            with self.assertRaises(CommandExecutionError):
                api.get("Demo", scope=dict(site=self.site, application=path))

    def test_apphost(self):
        before = self.file.read_bytes()
        options = dict(self.target, settings=self.fields)
        self.assertIsNotNone(api.get("Local", scope=dict(site=self.site, application="/demo")))
        with self.assertRaises(CommandExecutionError):
            api.remove("Local", scope=dict(site=self.site, application="/demo"))
        preview = api.set_(**options, test=True)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(api.set_(**options)["changes"], preview["changes"])
        self.assertEqual(self.entries(), [("add", "Keep"), ("add", "Demo")])
        self.assertFalse(api.test(**options, clear_inherited=True))
        self.assertEqual(api.set_(**options, clear_inherited=True)["changes"],
                         {"identity": dict(self.target, scope=dict(self.target["scope"], configuration_scope="apphost")),
                          "clear_inherited": {"old": False, "new": True}})
        self.assertTrue(api.test(**options, clear_inherited=True))
        self.assertFalse(api.set_(**options, clear_inherited=True)["changes"])
        self.assertIsNone(api.get("Local", scope=dict(site=self.site, application="/demo")))
        self.assertTrue(api.remove(**self.target)["changes"])
        self.assertEqual(self.entries(), [("clear", None), ("add", "Keep")])
        self.assertEqual(api.get("Keep", scope=dict(site=self.site, application="/demo"))["settings"]["pre_condition"], "bitness64")
        self.assertIsNotNone(api.get("Local", scope=dict(site=self.site)))
        self.assertFalse(self.web.exists())

    def entries(self):
        node = ET.parse(self.file).findall("location/system.webServer/handlers")[-1]
        return [(e.tag, e.get("name")) for e in node]


    def test_web_config(self):
        data = self.file.read_bytes()
        original = ('<configuration><!--keep--><appSettings><add key="x" value="test" /></appSettings>'
                    '<system.webServer>' + self.local + '</system.webServer></configuration>')
        self.web.write_text(original, encoding="utf-8")
        target = dict(self.target, scope=dict(self.target["scope"], configuration_scope="web_config"))
        options = dict(target, settings=self.fields, clear_inherited=True)
        preview = api.set_(**options, test=True)
        self.assertIn("clear_inherited", preview["changes"])
        self.assertEqual(self.web.read_text(encoding="utf-8"), original)
        self.assertEqual(api.set_(**options)["changes"], preview["changes"])
        self.assertTrue(api.test(**options))
        stamp = self.web.stat().st_mtime_ns
        self.assertFalse(api.set_(**options)["changes"])
        self.assertEqual(self.web.stat().st_mtime_ns, stamp)
        self.assertTrue(api.set_(**target, settings={"verb": ["POST"]}, clear_inherited=False)["changes"])
        self.assertEqual(api.get(**target)["settings"]["script_processor"], self.fields["script_processor"])
        self.assertTrue(api.remove(**target)["changes"])
        self.assertFalse(api.remove(**target)["changes"])
        root = ET.parse(self.web)
        self.assertEqual(root.find("appSettings/add").get("value"), "test")
        self.assertIn("<!--keep-->", self.web.read_text(encoding="utf-8"))
        handlers = root.find("system.webServer/handlers")
        self.assertEqual([el.tag for el in handlers], ["clear", "add"])
        self.assertEqual(handlers[1].attrib, ET.fromstring(self.local)[0].attrib)
        self.assertEqual(self.file.read_bytes(), data)

    def test_missing_web_config(self):
        target = dict(self.target, scope=dict(self.target["scope"], configuration_scope="web_config"))
        self.assertFalse(api.remove(**target)["changes"])
        self.assertFalse(self.web.exists())
        api.set_(**target, settings=self.fields)
        handlers = ET.parse(self.web).find("system.webServer/handlers")
        self.assertEqual([el.tag for el in handlers], ["add"])
        self.assertIsNone(api.get("Keep", scope=dict(site=self.site, application="/demo", configuration_scope="web_config")))

    def test_unsafe_web_config(self):
        target = dict(self.target, scope=dict(self.target["scope"], configuration_scope="web_config"))
        for original in (
            '<!DOCTYPE configuration SYSTEM "file:///dummy"><configuration/>',
            '<configuration><system.webServer><handlers configSource="other.xml"/></system.webServer></configuration>',
            '<configuration><system.webServer/><system.webServer/></configuration>',
            '<configuration>canary',
        ):
            self.web.write_text(original, encoding="utf-8")
            with self.assertRaises(CommandExecutionError) as error:
                api.set_(**target, settings=self.fields)
            self.assertNotIn("canary", str(error.exception))
            self.assertEqual(self.web.read_text(encoding="utf-8"), original)
        self.web.write_text("<configuration/>", encoding="utf-8")
        os.link(self.web, self.directory / "hardlink")
        with self.assertRaises(CommandExecutionError):
            api.set_(**target, settings=self.fields)
        self.assertEqual(self.web.read_text(encoding="utf-8"), "<configuration/>")

    def test_unsafe_root(self):
        import _winapi

        real = self.directory / "real"
        real.mkdir()
        link = self.directory / "link"
        _winapi.CreateJunction(str(real), str(link))
        for path in (str(link), r"\\invalid.invalid\share", str(real) + r"\..", r"\\?\C:\invalid"):
            tree = ET.parse(self.file)
            tree.find(".//application[@path='/demo']/virtualDirectory").set("physicalPath", path)
            tree.write(self.file)
            with self.assertRaises(CommandExecutionError):
                api.set_(handler="Demo", settings=self.fields,
                         scope=dict(self.target["scope"], configuration_scope="web_config"))
        self.assertFalse((real / "web.config").exists())

    def test_create_and_clear_empty_location(self):
        tree = ET.parse(self.file)
        tree.getroot().remove(tree.findall("location")[-1])
        tree.write(self.file)
        options = dict(self.target, settings=dict(self.fields, require_access="None"), clear_inherited=True)
        self.assertTrue(api.set_(**options)["changes"])
        self.assertEqual(self.entries(), [("clear", None), ("add", "Demo")])
        self.assertTrue(api.remove(**self.target)["changes"])
        self.assertEqual(self.entries(), [("clear", None)])

    def test_change_and_clear_with_local_neighbors(self):
        options = dict(scope=self.target["scope"], handler="Keep", settings={"verb": ["POST"]}, clear_inherited=True)
        tree = ET.parse(self.file)
        node = tree.findall("location/system.webServer/handlers")[-1]
        ET.SubElement(node, "add", name="Other", path="*.other", verb="GET", modules="StaticFileModule",
                      allowPathInfo="true", resourceType="File", responseBufferLimit="0")
        tree.write(self.file)
        self.assertTrue(api.set_(**options)["changes"])
        self.assertTrue(api.test(**options))
        self.assertEqual(self.entries(), [("clear", None), ("add", "Keep"), ("add", "Other")])
        other = api.get("Other", scope=dict(site=self.site, application="/demo"))
        self.assertIs(other["settings"]["allow_path_info"], True)
        self.assertEqual(other["settings"]["response_buffer_limit"], 0)
        self.assertEqual(other["settings"]["resource_type"], "File")

    def test_locked_web_config(self):
        tree = ET.parse(self.file)
        tree.find("configSections/sectionGroup/section[@name='handlers']").set("overrideModeDefault", "Deny")
        tree.write(self.file)
        data = self.file.read_bytes()
        for preview in (True, False):
            with self.assertRaises(CommandExecutionError):
                api.set_(handler="Demo", settings=self.fields,
                         scope=dict(self.target["scope"], configuration_scope="web_config"), test=preview)
        self.assertFalse(self.web.exists())
        self.assertEqual(self.file.read_bytes(), data)

    def test_web_config_recheck(self):
        from saltext.iis.utils import handler_scope

        real = handler_scope.web_config
        competing = '<configuration><!--changed--></configuration>'

        def race(payload, before=None, values=None):
            if before is not None:
                self.web.write_text(competing, encoding="utf-8")
            return real(payload, before, values)

        with patch.object(handler_scope, "web_config", side_effect=race), self.assertRaises(CommandExecutionError):
            api.set_(handler="Demo", settings=self.fields,
                         scope=dict(self.target["scope"], configuration_scope="web_config"))
        self.assertEqual(self.web.read_text(encoding="utf-8"), competing)

    def test_ambiguous_web_config_handler_location(self):
        source = '<configuration><location path="."><system.webServer>' + self.local + '</system.webServer></location></configuration>'
        self.web.write_text(source, encoding="utf-8")
        with self.assertRaises(CommandExecutionError):
            api.set_(handler="Demo", settings=self.fields,
                         scope=dict(self.target["scope"], configuration_scope="web_config"))
        self.assertEqual(self.web.read_text(encoding="utf-8"), source)

    def test_explicit_clear_replaces_inherited_name_locally(self):
        options = dict(scope=self.target["scope"], handler="Parent", clear_inherited=True, settings=self.fields)
        before = self.file.read_bytes()
        self.assertFalse(api.test(**options))
        preview = api.set_(**options, test=True)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(preview["changes"], api.set_(**options)["changes"])
        self.assertTrue(api.test(**options))
        self.assertEqual(api.get("Parent", scope=dict(site=self.site))["settings"]["path"], "*.parent")
        self.assertEqual(self.entries(), [("clear", None), ("add", "Keep"), ("add", "Parent")])

    def test_explicit_root_application(self):
        target = dict(self.target, scope=dict(self.target["scope"], application="/"))
        api.set_(**target, settings=self.fields)
        self.assertEqual(api.get("Demo", scope=dict(site=self.site))["settings"]["path"], "*")
        self.assertEqual(self.entries(), [("add", "Keep")])

    def test_state_application_local_file(self):
        target = dict(name="state label", handler="1C Web Extension Demo",
                      scope=dict(self.target["scope"], configuration_scope="web_config"))
        desired = dict(target, settings=dict(self.fields, require_access="None"), clear_inherited=True)
        opts = {"test": True}
        functions = {"iis_handler.set": api.set_, "iis_handler.remove": api.remove}
        with patch.object(state, "__opts__", opts, create=True), patch.object(
            state, "__salt__", functions, create=True
        ):
            preview = state.present(**desired)
            self.assertIsNone(preview["result"])
            self.assertFalse(self.web.exists())
            opts["test"] = False
            applied = state.present(**desired)
            self.assertIs(applied["result"], True)
            self.assertEqual(preview["changes"], applied["changes"])
            self.assertFalse(state.present(**desired)["changes"])
            handlers = ET.parse(self.web).find("system.webServer/handlers")
            self.assertEqual([x.tag for x in handlers], ["clear", "add"])
            self.assertEqual(handlers[1].get("name"), target["handler"])
            self.assertEqual(handlers[1].get("requireAccess"), "None")
            self.assertTrue(state.absent(**target)["changes"])
            self.assertFalse(state.absent(**target)["changes"])
            self.assertEqual([node.tag for node in ET.parse(self.web).find("system.webServer/handlers")], ["clear"])
