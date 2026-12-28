"""Native IIS MWA lifecycle on a synthetic, explicitly mapped file only."""

import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from salt.exceptions import CommandExecutionError

from saltext.iis.modules import iis_isapi_cgi as api
from saltext.iis.utils import backend

_CONFIG = r'''<configuration>
  <configSections>
    <sectionGroup name="system.applicationHost">
      <section name="sites" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
    </sectionGroup>
    <sectionGroup name="system.webServer"><sectionGroup name="security">
      <section name="isapiCgiRestriction" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
    </sectionGroup></sectionGroup>
  </configSections>
  <system.applicationHost><sites><site name="{site}" id="1" /></sites></system.applicationHost>
  <system.webServer><security>
    <isapiCgiRestriction notListedIsapisAllowed="true" notListedCgisAllowed="false">
      <add path="C:\Demo\other.exe" allowed="true" />
    </isapiCgiRestriction>
  </security></system.webServer>
</configuration>'''

_MAPPED = """
$sm = [Microsoft.Web.Administration.ServerManager]::new([string]$p.fixture)
if ($sm.Sites.Count -ne 1 -or $sm.Sites[0].Name -cne $p.marker) { throw 'Not mapped' }
"""


@skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class MappedTests(TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        site = "SaltTest" + uuid.uuid4().hex
        self.file = Path(root.name) / "applicationHost.config"
        self.file.write_text(_CONFIG.format(site=site), encoding="utf-8")
        constructor = "$sm = New-Object Microsoft.Web.Administration.ServerManager"
        self.assertEqual(backend._PREFIX.count(constructor), 1)
        run = backend.run

        def isolated(script, payload):
            return run(script, dict(payload, fixture=str(self.file), marker=site))

        for context in (patch.object(backend, "_PREFIX", backend._PREFIX.replace(constructor, _MAPPED)),
                        patch.object(backend, "run", side_effect=isolated)):
            self.addCleanup(context.stop)
            self.calls = context.start()

    def entries(self):
        node = ET.parse(self.file).find("system.webServer/security/isapiCgiRestriction")
        self.assertEqual(node.attrib, {"notListedIsapisAllowed": "true", "notListedCgisAllowed": "false"})
        self.assertEqual(node[0].attrib, {"path": r"C:\Demo\other.exe", "allowed": "true"})
        return list(node)

    def test_lifecycle(self):
        path = r"C:\Program Files (x86)\1cv8\bin\wsisapi.dll"
        other = dict(path=r"C:\Demo\other.exe", settings=dict(allowed=True, description="", group_id=""))
        self.assertEqual(api.list_(), [other])
        before = self.file.read_bytes()
        plan = api.set_(path, settings={"allowed": False}, test=True)
        self.assertTrue(plan["changes"])
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(api.set_(path, settings={"allowed": False})["changes"], plan["changes"])
        self.assertEqual(self.entries()[1].get("path"), path)
        self.calls.reset_mock()
        self.assertEqual(api.set_(path.upper(), settings={"allowed": False}), backend.outcome({}, False))
        self.assertEqual(self.calls.call_count, 1)
        label = "1С 'Demo' & $env:TEMP"
        api.set_(path.lower(), settings=dict(description=label, group_id="001"))
        api.allow(path.upper())
        self.assertEqual(self.entries()[1].attrib, dict(path=path, description=label, groupId="001", allowed="true"))
        api.deny(path)
        api.set_(path, settings=dict(group_id="", description=""))
        self.assertTrue(api.test(path, settings=dict(allowed=False, description="", group_id="")))
        self.assertEqual(len(api.list_()), 2)
        self.assertTrue(api.remove(path.upper())["changes"])
        self.assertEqual(len(self.entries()), 1)
        self.assertEqual(api.remove(path), backend.outcome({}, False))

    def test_expanded_processor(self):
        xml = ET.parse(self.file)
        item = xml.find("system.webServer/security/isapiCgiRestriction/add")
        item.set("path", r"%SystemRoot%\Demo\other.exe")
        xml.write(self.file, encoding="utf-8")
        path = os.environ["SystemRoot"] + r"\Demo\other.exe"
        self.assertTrue(api.test(path, settings={"allowed": True}))
        api.deny(path)
        self.assertEqual(ET.parse(self.file).find("system.webServer/security/isapiCgiRestriction/add").get("path"),
                         r"%SystemRoot%\Demo\other.exe")

    def test_empty_collection_and_missing_actions(self):
        path = r"C:\Demo\other.exe"
        api.remove(path)
        snapshot = self.file.read_bytes()
        self.assertEqual(api.list_(), [])
        for action in (api.allow, api.deny):
            with self.assertRaises(CommandExecutionError):
                action(path)
        self.assertEqual(self.file.read_bytes(), snapshot)
        api.set_(path, settings=dict(allowed=True, group_id="001"))
        self.assertEqual(api.get(path.lower()), dict(path=path, settings=dict(allowed=True, description="", group_id="001")))

    def test_concurrent_edit_refused(self):
        path = r"C:\Demo\other.exe"
        isolated = self.calls.side_effect

        def concurrent(script, payload):
            if "before" in payload:
                xml = ET.parse(self.file)
                item = xml.find("system.webServer/security/isapiCgiRestriction/add")
                item.set("description", "External")
                xml.write(self.file, encoding="utf-8")
            return isolated(script, payload)

        self.calls.side_effect = concurrent
        with self.assertRaises(CommandExecutionError):
            api.deny(path)
        self.assertTrue(api.test(path, settings=dict(allowed=True, description="External")))
