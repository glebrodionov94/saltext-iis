"""Selection arguments and cross-resource identifier consistency."""

import inspect
import unittest
from unittest.mock import patch

from salt.exceptions import SaltInvocationError
from saltext.iis.modules import iis_container, iis_config
from saltext.iis.utils import backend


class Selection(unittest.TestCase):
    @patch.object(backend, "run", return_value={"queueLength": 1000})
    def test_dotnet_roundtrip(self, run):
        for name in (".NET v2.0", ".NET v4.5 Classic"):
            row = iis_container.get("AppPools", name, ["queue_length"])
            self.assertEqual(row["container_name"], name)
            self.assertTrue(iis_container.test("AppPools", name, row["settings"]))
            plan = iis_container.set_("AppPools", name, row["settings"], test=True)
            self.assertEqual(plan["changes"], {})
        self.assertEqual(run.call_count, 6)

    @patch.object(backend, "run")
    def test_bad_selectors(self, run):
        for name in (".", "..", "../Web", "Web/Api", "*", " Web", "Web.", None):
            with self.assertRaises(SaltInvocationError):
                iis_container.get("AppPools", name)
        run.assert_not_called()

    @patch.object(backend, "run")
    def test_fields(self, run):
        for fn in (iis_container.get, iis_config.get_many):
            self.assertNotIn("settings", inspect.signature(fn).parameters)
        run.return_value = {"queueLength": 1000}
        self.assertEqual(iis_container.get("AppPools", "Lab", fields=["queue_length"])["settings"],
                         {"queue_length": 1000})
        section = "system.webServer/directoryBrowse"
        run.return_value = {section: {"enabled": False}}
        self.assertEqual(iis_config.get_many(fields={section: ["enabled"]})["settings"], run.return_value)
        self.assertEqual(run.call_count, 2)

    @patch.object(backend, "run", return_value=True)
    def test_created_binding_readback_normalizes_native_form(self, run):
        from saltext.iis.utils import b_resources
        desired = {"physical_path": r"C:\Lab", "binding": "[::1]:8080:demo.test"}
        after = {"physical_path": r"C:\Lab", "bindings": [
            {"protocol": "HTTP", "information": "[0:0:0:0:0:0:0:1]:8080:DEMO.TEST"}]}
        b_resources.apply_locked({}, desired, lambda: after, "", False, None)
        run.assert_called_once()
