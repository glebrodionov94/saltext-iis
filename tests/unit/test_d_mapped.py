"""Native IIS MWA lifecycle on a synthetic, explicitly mapped file only."""

import os
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from salt.exceptions import CommandExecutionError

from saltext.iis.modules import iis_config, iis_config_collection, iis_container, iis_delegation
from saltext.iis.utils import backend

_CONFIG = r'''<configuration>
  <configSections>
    <sectionGroup name="system.applicationHost">
      <section name="sites" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
      <section name="applicationPools" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
    </sectionGroup>
    <sectionGroup name="system.webServer">
      <section name="directoryBrowse" overrideModeDefault="Allow" />
      <sectionGroup name="security">
        <section name="requestFiltering" overrideModeDefault="Allow" />
      </sectionGroup>
    </sectionGroup>
  </configSections>
  <system.applicationHost>
    <applicationPools><add name="Demo" queueLength="1000" /></applicationPools>
    <sites><site name="{site}" id="1">
      <application path="/" /><application path="/app" />
      <bindings><binding protocol="http" bindingInformation="127.0.0.1:18080:" /></bindings>
    </site></sites>
  </system.applicationHost>
  <system.webServer>
    <directoryBrowse enabled="false" />
    <security><requestFiltering><verbs><add verb="TRACE" allowed="false" /></verbs></requestFiltering></security>
  </system.webServer>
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

        self.scope = {"site": site, "application": "/app"}

    def check_change(self, func, **kwargs):
        snapshot = self.file.read_bytes()
        plan = func(**kwargs, test=True)
        self.assertIsNone(plan["result"])
        self.assertEqual(self.file.read_bytes(), snapshot)
        applied = func(**kwargs)
        self.assertIs(applied["result"], True)
        self.assertEqual(applied["changes"], plan["changes"])
        self.calls.reset_mock()
        self.assertEqual(func(**kwargs)["changes"], {})
        self.assertEqual(self.calls.call_count, 1)

    def test_application(self):
        section = "system.webServer/directoryBrowse"
        self.check_change(iis_config.set_, section=section, attribute="enabled", value=True, scope=self.scope)
        self.assertTrue(iis_config.test(section, "enabled", True, self.scope))
        self.assertFalse(iis_config.get(section, "enabled", {"site": self.scope["site"]})["value"])
        site = self.scope["site"]
        node = ET.parse(self.file).find(f"location[@path='{site}/app']/system.webServer/directoryBrowse")
        self.assertEqual(node.get("enabled"), "true")

    def test_inheritance_and_key(self):
        collection = iis_config_collection
        rows = collection.list_("verbs", self.scope)
        self.assertFalse(rows[0]["meta"]["local"])
        with self.assertRaises(CommandExecutionError):
            collection.remove("verbs", "TRACE", self.scope)
        self.check_change(collection.set_, collection="verbs", key="PUT", settings={"allowed": False},
                          scope=self.scope)
        self.assertTrue(collection.get("verbs", "PUT", self.scope)["meta"]["local"])
        self.check_change(collection.remove, collection="verbs", key="PUT", scope=self.scope)
        self.assertEqual(collection.list_("verbs", self.scope), rows)

    def test_container(self):
        self.check_change(iis_container.set_, container="AppPools", container_name="Demo",
                          settings={"queue_length": 1500, "process_model": {"max_processes": 2}})
        row = iis_container.get("AppPools", "Demo")
        self.assertEqual(row["settings"]["queue_length"], 1500)
        self.assertEqual(row["settings"]["process_model"]["max_processes"], 2)

    def test_policy(self):
        section = "system.webServer/directoryBrowse"
        self.check_change(iis_delegation.set_, section=section, settings={"override_mode": "Deny"},
                          scope=self.scope)
        self.assertTrue(iis_delegation.test(section, {"override_mode": "Deny"}, self.scope))
        self.assertTrue(iis_delegation.test(section, {"override_mode": "Allow"}))
