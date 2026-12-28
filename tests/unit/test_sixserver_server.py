"""Local IIS server diagnostics. Native checks require an authorized IIS host."""

import inspect
import os
import unittest
from unittest.mock import patch

from salt.exceptions import CommandExecutionError
from saltext.iis.modules import iis_server
from saltext.iis.utils import backend


class ServerTests(unittest.TestCase):
    def test_version(self):
        with patch.object(backend, "run", return_value={"major": 8, "minor": 5}):
            self.assertEqual(iis_server.version(), "8.5")

    def test_invalid_version(self):
        for result in (None, {}, {"major": True, "minor": 0}, {"major": 10, "minor": -1}):
            with patch.object(backend, "run", return_value=result):
                with self.assertRaises(CommandExecutionError):
                    iis_server.version()

    def test_info(self):
        data = {"major": 10, "minor": 0, "site_count": 0, "application_pool_count": 3, "extra": 1}
        with patch.object(backend, "run", return_value=data):
            self.assertEqual(iis_server.info(), {
                "version": "10.0", "site_count": 0, "application_pool_count": 3,
            })

    @unittest.skipUnless(os.name == "nt", "requires Windows PowerShell")
    def test_info_distinguishes_null_from_empty_collections(self):
        prefix = """
$ErrorActionPreference = 'Stop'
function Get-ItemProperty { @{MajorVersion=10; MinorVersion=0} }
$sm = [pscustomobject]@{Sites=@(); ApplicationPools=@()}
$sm | Add-Member ScriptMethod Dispose {}
try {
    try {
        $answer = & {
"""
        with patch.object(backend, "_PREFIX", prefix):
            self.assertEqual(iis_server.info(), {
                "version": "10.0", "site_count": 0, "application_pool_count": 0,
            })
        for collection in ("Sites", "ApplicationPools"):
            with self.subTest(collection=collection):
                with patch.object(backend, "_PREFIX", prefix + f"$sm.{collection} = $null\n"):
                    with self.assertRaises(CommandExecutionError):
                        iis_server.info()

    def test_missing_counts(self):
        with patch.object(backend, "run", return_value={"major": 10, "minor": 0}):
            with self.assertRaises(CommandExecutionError):
                iis_server.info()

    @unittest.skipUnless(os.getenv("SALTEXT_IIS_SERVER_NATIVE") == "1", "requires local IIS")
    def test_native_info(self):
        self.assertEqual(iis_server.__virtual__(), "iis_server")
        version = iis_server.version()
        self.assertRegex(version, r"^[0-9]+\.[0-9]+$")
        info = iis_server.info()
        self.assertEqual(info["version"], version)
        self.assertGreaterEqual(info["site_count"], 0)
        self.assertGreaterEqual(info["application_pool_count"], 0)
        print("IIS info:", info)

    def test_features(self):
        for names in ([], ["IIS-CGI"], ["IIS-HttpErrors", "IIS-CGI"]):
            with patch.object(backend, "run", return_value={"enabled": names}):
                self.assertEqual(iis_server.features(), [{"name": name} for name in sorted(names)])

    def test_invalid_features(self):
        for data in (None, {}, {"enabled": "IIS-CGI"}, {"enabled": ["Other"]}):
            with patch.object(backend, "run", return_value=data):
                with self.assertRaises(CommandExecutionError):
                    iis_server.features()

    @unittest.skipUnless(os.getenv("SALTEXT_IIS_SERVER_NATIVE") == "1", "requires local IIS")
    def test_native_features(self):
        rows = iis_server.features()
        self.assertIn({"name": "IIS-WebServer"}, rows)
        self.assertTrue(all(set(row) == {"name"} and row["name"].startswith("IIS-") for row in rows))
        print("Enabled IIS features:", len(rows))

    def test_inventory_signature(self):
        self.assertEqual(str(inspect.signature(iis_server.inventory)), "(include=None)")
