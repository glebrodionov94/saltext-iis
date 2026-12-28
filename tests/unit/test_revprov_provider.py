"""Round-trip IIS provider names and explicit empty values at both scopes."""

import os
import unittest
import xml.etree.ElementTree as ET
from contextlib import nullcontext
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_application, iis_site
from saltext.iis.utils import backend


FIELD = "service_auto_start_provider"


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.run_ps = self.enterContext(patch.object(backend, "run"))
        self.enterContext(patch.object(backend, "locked", nullcontext))

    def test_round_trip_empty_provider(self):
        for api, key, row in (
            (iis_site, dict(site="Lab"), dict(name="Lab", site_id=1, state="Stopped", bindings=[])),
            (iis_application, dict(site="Lab", path="/shop"), dict(name="/shop", site="Lab")),
        ):
            with self.subTest(api=api.__name__):
                self.run_ps.return_value = {**row, FIELD: ""}
                settings = api.get(**key)["settings"]
                self.assertEqual(settings.get("application_defaults", settings)[FIELD], "")
                self.assertTrue(api.test(**key, settings=settings))
                self.assertEqual(api.set_(**key, settings=settings)["changes"], {})
                self.assertEqual(self.run_ps.call_count, 3)
                self.run_ps.reset_mock()

    def test_clear_requires_confirmed_empty_readback(self):
        row = dict(name="/shop", site="Lab")
        for observed in (row, {**row, FIELD: None}, {**row, FIELD: "Warmup"}):
            self.run_ps.side_effect = [{**row, FIELD: "Warmup"}, True, observed]
            with self.assertRaisesRegex(CommandExecutionError, "verification failed"):
                iis_application.set_("Lab", "/shop", settings={FIELD: ""})
            self.assertEqual(self.run_ps.call_args_list[-2].args[1]["values"], {FIELD: ""})

    def test_invalid_names_rejected_before_io(self):
        for value in (None, False, 0, [], " ", " Warmup", "Warmup\n", ".", "..", "bad/name", "*"):
            with self.subTest(value=value):
                with self.assertRaises(SaltInvocationError):
                    iis_application.set_("Lab", "/shop", settings={FIELD: value})
                with self.assertRaises(SaltInvocationError):
                    iis_site.set_("Lab", settings={"application_defaults": {FIELD: value}})
        with self.assertRaises(SaltInvocationError):
            iis_application.set_("Lab", "/shop", settings={"application_pool": ""})
        with self.assertRaises(SaltInvocationError):
            iis_site.get("")
        self.run_ps.assert_not_called()


@unittest.skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class MappedProviderTests(unittest.TestCase):
    def test_explicit_clear_at_each_scope(self):
        import test_b_mapped

        fixture = test_b_mapped.MappedTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        site = {"site": fixture.site}
        app = {**site, "path": "/shop"}
        fixture.reconcile(iis_site, site, {"application_defaults": {FIELD: "SiteWarmup"}})
        fixture.reconcile(iis_application, app, {
            "physical_path": "C:/Lab/Shop", "application_pool": "LabPool"})
        self.assertEqual(iis_application.get(**app)["settings"][FIELD], "SiteWarmup")
        fixture.reconcile(iis_application, app, {FIELD: ""})
        settings = iis_application.get(**app)["settings"]
        self.assertEqual(settings[FIELD], "")
        self.assertTrue(iis_application.test(**app, settings=settings))
        root = ET.parse(fixture.file).find("system.applicationHost/sites/site")
        self.assertEqual(root.find("application[@path='/shop']").get("serviceAutoStartProvider"), "")
        self.assertEqual(root.find("applicationDefaults").get("serviceAutoStartProvider"), "SiteWarmup")
        fixture.reconcile(iis_site, site, {"application_defaults": {FIELD: ""}})
        self.assertEqual(iis_site.get(**site)["settings"]["application_defaults"][FIELD], "")
        root = ET.parse(fixture.file).find("system.applicationHost/sites/site")
        self.assertEqual(root.find("applicationDefaults").get("serviceAutoStartProvider"), "")
