"""Opt-in native MWA checks against a disposable, synthetic ApplicationHost file."""

import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from salt.exceptions import CommandExecutionError

from saltext.iis.modules import iis_handler, iis_logging, iis_mimetype, iis_module
from saltext.iis.utils import backend


_CONFIG = r'''<configuration>
  <configSections>
    <sectionGroup name="system.applicationHost"><section name="sites" allowDefinition="AppHostOnly" overrideModeDefault="Deny" /></sectionGroup>
    <sectionGroup name="system.webServer">
      <section name="handlers" overrideModeDefault="Deny" />
      <section name="staticContent" overrideModeDefault="Allow" />
      <section name="fastCgi" overrideModeDefault="Deny" />
    </sectionGroup>
  </configSections>
  <system.applicationHost><sites><site name="{site}" id="1"><application path="/"><virtualDirectory path="/" physicalPath="%SystemDrive%\inetpub\wwwroot" /></application><bindings><binding protocol="http" bindingInformation="*:80:" /></bindings></site></sites></system.applicationHost>
  <system.webServer>
    <handlers>
      <add name="Parent" path="*.parent" verb="GET" modules="StaticFileModule" />
      <add name="StaticFile" path="*" verb="*" modules="StaticFileModule" />
    </handlers>
    <staticContent><mimeMap fileExtension=".parent" mimeType="text/plain" /></staticContent>
  </system.webServer>
  <location path="{site}"><system.webServer><handlers>
    <add name="Local" path="*.local" verb="GET" modules="StaticFileModule" />
  </handlers></system.webServer></location>
</configuration>'''

# Never run a resource script unless the explicitly mapped manager has the
# unique synthetic site. No live configuration files are copied or imported.
_MAPPED = r"""
$sm.Dispose()
$sm = [Microsoft.Web.Administration.ServerManager]::new([string]$p.fixture)
if ($sm.Sites.Count -ne 1 -or $sm.Sites[0].Name -cne $p.marker) { throw 'Not mapped' }
"""


@skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class MappedTests(TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.site = "SaltTest" + uuid.uuid4().hex
        self.file = Path(root.name) / "applicationHost.config"
        self.file.write_text(_CONFIG.format(site=self.site), encoding="utf-8")
        run = backend.run

        def isolated(script, payload):
            return run(_MAPPED + script, dict(payload, fixture=str(self.file), marker=self.site))

        provider = patch.object(backend, "run", side_effect=isolated)
        self.addCleanup(provider.stop)
        self.calls = provider.start()

    def assert_local(self, names):
        xml = ET.parse(self.file)
        local = xml.find("location/system.webServer/handlers")
        self.assertEqual([(node.tag, node.get("name")) for node in local],
                         [("add", name) for name in names])
        self.assertEqual([node.get("name") for node in xml.findall("system.webServer/handlers/add")],
                         ["Parent", "StaticFile"])

    def test_handler_order(self):
        options = dict(handler="Demo", scope=dict(site=self.site), settings=dict(path="*.demo", verb=["GET"], modules=["StaticFileModule"]))
        preview = iis_handler.set_(**options, test=True)
        self.assert_local(["Local"])
        self.assertEqual(iis_handler.set_(**options)["changes"], preview["changes"])
        self.assert_local(["Local", "Demo"])
        self.assertFalse(iis_handler.set_(**options)["changes"])
        self.assertTrue(iis_handler.set_("Demo", scope=dict(site=self.site), settings=dict(verb=["POST"]))["changes"])
        self.assert_local(["Local", "Demo"])
        self.assertTrue(iis_handler.remove("Demo", scope=dict(site=self.site))["changes"])
        self.assert_local(["Local"])

    def test_case_distinct_site_handler(self):
        tree = ET.parse(self.file)
        tree.find("location/system.webServer/handlers/add").set("name", "parent")
        tree.write(self.file, encoding="utf-8")
        self.assertEqual(iis_handler.get("parent", scope=dict(site=self.site))["settings"]["path"], "*.local")
        self.assertEqual(iis_handler.get("Parent", scope=dict(site=self.site))["settings"]["path"], "*.parent")
        preview = iis_handler.remove("parent", scope=dict(site=self.site), test=True)
        self.assertTrue(preview["changes"])
        self.assert_local(["parent"])
        self.assertEqual(iis_handler.remove("parent", scope=dict(site=self.site))["changes"], preview["changes"])
        self.assert_local([])
        options = dict(handler="parent", scope=dict(site=self.site), settings=dict(path="*.local", verb=["POST"], modules=["StaticFileModule"]))
        preview = iis_handler.set_(**options, test=True)
        self.assertEqual(iis_handler.set_(**options)["changes"], preview["changes"])
        self.assert_local(["parent"])
        self.assertEqual(iis_handler.get("Parent", scope=dict(site=self.site))["settings"]["verb"], ["GET"])

    def test_inherited_handler(self):
        data = self.file.read_bytes()
        self.assertEqual(iis_handler.get("Parent", scope=dict(site=self.site))["settings"]["verb"], ["GET"])
        self.assertFalse(iis_handler.test("Parent", scope=dict(site=self.site), settings=dict(verb=["POST"])))
        self.assertFalse(iis_handler.set_("Parent", scope=dict(site=self.site), settings=dict(verb=["GET"]))["changes"])
        for preview in (True, False):
            with self.assertRaises(CommandExecutionError):
                iis_handler.set_("Parent", scope=dict(site=self.site), settings=dict(verb=["POST"]), test=preview)
            with self.assertRaises(CommandExecutionError):
                iis_handler.remove("Parent", scope=dict(site=self.site), test=preview)
        self.assertEqual(self.file.read_bytes(), data)
        self.assertFalse(any("CommitChanges" in call.args[0] for call in self.calls.call_args_list))

    def test_handler_removed_at_site(self):
        content = self.file.read_text(encoding="utf-8").replace(
            '<add name="Local"', '<remove name="Parent" /><add name="Local"'
        )
        self.file.write_text(content, encoding="utf-8")
        self.assertIsNone(iis_handler.get("Parent", scope=dict(site=self.site)))
        self.assertFalse(iis_handler.remove("Parent", scope=dict(site=self.site))["changes"])
        with self.assertRaises(CommandExecutionError):
            iis_handler.set_("Parent", scope=dict(site=self.site), settings=dict(path="*.demo", verb=["GET"]), test=True)

    def test_first_site_handler(self):
        tree = ET.parse(self.file)
        root = tree.getroot()
        root.remove(root.find("location"))
        tree.write(self.file)
        iis_handler.set_("Demo", scope=dict(site=self.site), settings=dict(path="*.demo", verb=["GET"], modules=["StaticFileModule"]))
        self.assert_local(["Demo"])
        iis_handler.set_("Parent", settings=dict(verb=["POST"]))
        self.assertEqual(iis_handler.get("Parent", scope=dict(site=self.site))["settings"]["verb"], ["POST"])

    def test_mime_inheritance(self):
        data = self.file.read_bytes()
        self.assertTrue(iis_mimetype.test(".parent", settings={"mime_type": "text/plain"}, scope=dict(site=self.site)))
        self.assertFalse(iis_mimetype.set_(".PARENT", settings={"mime_type": "text/plain"}, scope=dict(site=self.site))["changes"])
        for preview in (True, False):
            with self.assertRaises(CommandExecutionError):
                iis_mimetype.set_(".parent", settings={"mime_type": "text/html"}, scope=dict(site=self.site), test=preview)
            with self.assertRaises(CommandExecutionError):
                iis_mimetype.remove(".parent", scope=dict(site=self.site), test=preview)
        self.assertEqual(self.file.read_bytes(), data)
        self.assertFalse(any("CommitChanges" in call.args[0] for call in self.calls.call_args_list))
        iis_mimetype.set_(".demo", settings={"mime_type": "text/plain"}, scope=dict(site=self.site))
        iis_mimetype.set_(".demo", settings={"mime_type": "text/html"}, scope=dict(site=self.site))
        local = ET.parse(self.file).find("location/system.webServer/staticContent")
        self.assertEqual([(node.tag, node.get("fileExtension")) for node in local],
                         [("mimeMap", ".demo")])
        iis_mimetype.remove(".demo", scope=dict(site=self.site))
        self.assertTrue(iis_mimetype.test(".parent", settings={"mime_type": "text/plain"}, scope=dict(site=self.site)))

    def test_module_inheritance(self):
        options = dict(module="Demo", settings=dict(path=r"C:\Program Files\Demo\processor.exe",
                       request_path="*.demo", verb=["GET", "POST"]))
        preview = iis_module.set_(scope=dict(site=self.site), test=True, **options)
        self.assertEqual(preview["changes"], iis_module.set_(scope=dict(site=self.site), **options)["changes"])
        self.assert_local(["Local", "Demo"])
        self.assertFalse(iis_module.set_(scope=dict(site=self.site), **options)["changes"])
        iis_module.remove("Demo", scope=dict(site=self.site))
        self.assert_local(["Local"])
        iis_module.set_(**options)
        data = self.file.read_bytes()
        self.assertTrue(iis_module.test(scope=dict(site=self.site), **options))
        self.assertFalse(iis_module.set_(scope=dict(site=self.site), **options)["changes"])
        for preview in (True, False):
            with self.assertRaises(CommandExecutionError):
                iis_module.remove("Demo", scope=dict(site=self.site), test=preview)
            with self.assertRaises(CommandExecutionError):
                iis_module.set_(scope=dict(site=self.site), test=preview,
                                module="Demo", settings=dict(options["settings"], path=r"C:\Tools\new.exe"))
        self.assertEqual(data, self.file.read_bytes())

    def test_logging_custom_fields(self):
        trace = dict(log_field_name="trace", source_type="RequestHeader", source_name="X-Trace")
        options = dict(log_custom_fields=[trace], log_flags=["Host", "Date"],
                       log_truncate_size=4294967295, log_target_w3c="File,ETW")
        preview = iis_logging.set_(test=True, settings=options)
        self.assertEqual(preview["changes"], iis_logging.set_(settings=options)["changes"])
        self.assertFalse(iis_logging.set_(settings=options)["changes"])
        self.assertTrue(iis_logging.test(settings=options))
        self.assertEqual(iis_logging.get()["settings"]["log_custom_fields"], [trace])
        iis_logging.set_(settings=dict(log_custom_fields=[dict(log_field_name="trace", ensure="Absent")]))
        self.assertEqual(iis_logging.get()["meta"]["inactive"]["log_custom_fields"], [])

    def test_handler_option_guard_at_provider(self):
        tree = ET.parse(self.file)
        handler = tree.find("location/system.webServer/handlers/add")
        handler.set("scriptProcessor", r"C:\Tools\demo.exe --password=canary.exe")
        tree.write(self.file)
        data = self.file.read_bytes()
        for call in (iis_handler.get, iis_handler.remove):
            with self.assertRaises(CommandExecutionError) as error:
                call("Local", scope=dict(site=self.site))
            self.assertNotIn("canary", str(error.exception))
        self.assertEqual(self.file.read_bytes(), data)
        self.assertFalse(any("CommitChanges" in call.args[0] for call in self.calls.call_args_list))
