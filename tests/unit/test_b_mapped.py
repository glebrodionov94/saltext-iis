"""Opt-in IIS configuration checks on a synthetic, explicitly mapped file."""

import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from saltext.iis.modules import iis_application, iis_site, iis_site_defaults, iis_vdir
from saltext.iis.utils import backend, b_site


_CONFIG = r"""<configuration>
  <configSections>
    <sectionGroup name="system.applicationHost">
      <section name="sites" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
      <section name="applicationPools" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
    </sectionGroup>
  </configSections>
  <system.applicationHost>
    <applicationPools><add name="LabPool" /></applicationPools>
    <sites>
      <site name="{site}" id="75" serverAutoStart="false">
        <application path="/"><virtualDirectory path="/" physicalPath="C:\Lab" /></application>
        <bindings><binding protocol="http" bindingInformation="[::1]:18080:" /></bindings>
      </site>
    </sites>
  </system.applicationHost>
</configuration>"""

_MAPPED = """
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
        constructor = "$sm = New-Object Microsoft.Web.Administration.ServerManager"
        self.assertEqual(backend._PREFIX.count(constructor), 1)
        run = backend.run

        def isolated(script, payload):
            self.assertNotIn(script, (b_site.ACTION, b_site.PREFLIGHT, b_site.REMOVE))
            if script == b_site.WRITE:
                self.assertIs(payload["create"], False)
            # Runtime belongs to WAS, not the mapped file. Never query it here.
            script = script.replace("$s.State.ToString()", "'Stopped'")
            return run(script, dict(payload, fixture=str(self.file), marker=self.site))

        self.enterContext(patch.object(backend, "_PREFIX", backend._PREFIX.replace(constructor, _MAPPED)))
        self.calls = self.enterContext(patch.object(backend, "run", side_effect=isolated))

    def reconcile(self, api, key, settings):
        before = self.file.read_bytes()
        preview = api.set_(**key, settings=settings, test=True)
        self.assertIsNone(preview["result"])
        self.assertEqual(before, self.file.read_bytes())
        applied = api.set_(**key, settings=settings)
        self.assertIs(applied["result"], True)
        self.assertEqual(applied["changes"], preview["changes"])
        self.calls.reset_mock()
        self.assertEqual(api.set_(**key, settings=settings)["changes"], {})
        self.assertEqual(self.calls.call_count, 1)

    def test_site_defaults_and_root(self):
        self.reconcile(iis_site_defaults, {}, {"default_application_pool": "LabPool"})
        settings = {"root_application": {"physical_path": "C:/Lab/New"},
                    "application_defaults": {"preload_enabled": True}}
        self.reconcile(iis_site, {"site": self.site}, settings)
        row = iis_site.get(site=self.site)
        self.assertEqual(iis_site.list_(), [row])
        self.assertEqual(row["relations"]["bindings"], [{"endpoint": {
            "protocol": "http", "ip_address": "::1", "port": 18080, "host_header": ""}}])
        site = ET.parse(self.file).find("system.applicationHost/sites/site")
        self.assertEqual(site.find("applicationDefaults").get("preloadEnabled"), "true")
        self.assertIsNone(site.find("application").get("applicationPool"))
        self.assertEqual(site.find("application/virtualDirectory").get("physicalPath"), r"C:\Lab\New")

    def test_child_lifecycle(self):
        app = {"site": self.site, "path": "/shop"}
        directory = {"site": self.site, "application": "/shop", "path": "/assets"}
        self.reconcile(iis_application, app, {"physical_path": "C:/Lab/Shop", "application_pool": "LabPool",
                                             "enabled_protocols": ["http", "net.tcp"]})
        self.reconcile(iis_vdir, directory, {"physical_path": "C:/Lab/Assets", "allow_sub_dir_config": False})
        for api, key in ((iis_vdir, directory), (iis_application, app)):
            parent = {k: v for k, v in key.items() if k != "path"}
            self.assertEqual(api.list_(**parent), [api.get(**key)])
            self.assertEqual(api.remove(**key)["changes"], {
                "identity": key, "exists": {"old": True, "new": False}})
            self.assertIsNone(api.get(**key))
            self.assertEqual(api.list_(**parent), [])
