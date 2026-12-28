"""Bulk inventory contract and opt-in read-only IIS check."""

import os
import unittest
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import backend, inventory


class InventoryTest(unittest.TestCase):
    @patch.object(backend, "run")
    def test_selected_workers(self, run):
        run.return_value = {"workers": [{"pid": 12, "apppool": "Web", "request": "hidden"},
                                        {"pid": 7, "apppool": "Api"}]}
        self.assertEqual(inventory.collect(["workers"]), {
            "workers": [{"pid": 7, "application_pool": "Api"}, {"pid": 12, "application_pool": "Web"}]})
        run.assert_called_once()
        self.assertEqual(run.call_args.args[1], {"include": ["workers"]})
    @patch.object(backend, "run")
    def test_one_snapshot(self, run):
        expected = {
            "sites": [{"name": "Main", "site_id": 1, "state": "Started",
                       "server_auto_start": True, "application_pool": "Root"}],
            "apppools": [{"name": "Root", "state": "Started", "auto_start": True}],
            "applications": [
                {"site": "Main", "name": "/", "application_pool": "Root"},
                {"site": "Main", "name": "/Api", "application_pool": "Other"}],
            "virtual_directories": [
                {"site": "Main", "application": "/Api", "name": "/", "physical_path": r"C:\Api"}],
            "bindings": [{"site": "Main", "protocol": "http", "binding": "*:80:"}],
            "workers": [],
            "isapi_cgi": [{"path": r"C:\test.dll", "allowed": False}],
        }
        run.return_value = {key: [dict(row, password="hidden") for row in reversed(rows)]
                            for key, rows in expected.items()}
        run.return_value["bindings"][0]["protocol"] = "HTTP"
        result = inventory.collect()
        self.assertEqual(result, {
            "sites": [{"site": "Main", "site_id": 1, "runtime_state": "Started",
                       "settings": {"server_auto_start": True, "root_application": {"application_pool": "Root"}}}],
            "apppools": [{"application_pool": "Root", "runtime_state": "Started", "settings": {"auto_start": True}}],
            "applications": [{"site": "Main", "path": path, "settings": {"application_pool": pool}}
                             for path, pool in [("/", "Root"), ("/Api", "Other")]],
            "virtual_directories": [{"site": "Main", "application": "/Api", "path": "/",
                                     "settings": {"physical_path": r"C:\Api"}}],
            "bindings": [{"site": "Main", "endpoint": {"protocol": "http", "ip_address": "*",
                                                       "port": 80, "host_header": ""}}],
            "workers": [],
            "isapi_cgi": [{"path": r"C:\test.dll", "settings": {"allowed": False}}],
        })
        self.assertEqual(list(result), list(expected))
        run.assert_called_once()
        self.assertEqual(run.call_args.args[1], {"include": list(expected)})

    @patch.object(backend, "run")
    def test_invalid_selection_before_io(self, run):
        for include in ([], "sites", ("sites",), {}, False, [None], [[]], ["sites", "sites"],
                        ["sites", "invalid"], ["Sites"], ["sites "]):
            with self.assertRaises(SaltInvocationError):
                inventory.collect(include)
        run.assert_not_called()
    @unittest.skipUnless(os.environ.get("SALTEXT_IIS_INVENTORY_NATIVE") == "1", "requires local IIS")
    def test_native_snapshot(self):
        with patch.object(backend, "run", wraps=backend.run) as run:
            data = inventory.collect()
            run.assert_called_once()
        print({key: len(rows) for key, rows in data.items()})
        roots = {app["site"]: app["settings"]["application_pool"] for app in data["applications"]
                 if app["path"] == "/"}
        for site in data["sites"]:
            self.assertEqual(site["settings"]["root_application"]["application_pool"], roots.get(site["site"]))
        apps = {(app["site"], app["path"]) for app in data["applications"]}
        for directory in data["virtual_directories"]:
            self.assertIn((directory["site"], directory["application"]), apps)
        subset = inventory.collect(["bindings", "applications"])
        self.assertEqual(list(subset), ["applications", "bindings"])
        for key in subset:
            self.assertEqual(subset[key], data[key])
    @patch.object(backend, "run")
    def test_incomplete_or_unsafe_result(self, run):
        site = {"name": "Main", "site_id": 1, "state": "Started",
                "server_auto_start": True, "application_pool": None}
        run.return_value = {"sites": [site]}
        self.assertIsNone(inventory.collect(["sites"])["sites"][0]["settings"]["root_application"]["application_pool"])
        cases = [None, {}, {"sites": {}}, {"sites": [None]}, {"sites": [{}]},
                 {"sites": [dict(site, site_id=True)]}, {"sites": [dict(site, server_auto_start=1)]},
                 {"sites": [dict(site, application_pool={"secret": "hidden"})]},
                 {"sites": [site, site]}, {"sites": [dict(site, state="")]},
                 {"sites": [dict(site, site_id=0)]}]
        for bad in cases:
            run.return_value = bad
            with self.assertRaises(CommandExecutionError) as caught:
                inventory.collect(["sites"])
            self.assertNotIn("hidden", str(caught.exception))

    @patch.object(backend, "run")
    def test_reject_command_or_credentials(self, run):
        for key, row in (
            ("bindings", {"site": "Main", "protocol": "custom", "binding": "user:hidden@host"}),
            ("bindings", {"site": "Main", "protocol": "custom", "binding": "host?token=hidden"}),
            ("isapi_cgi", {"path": r"C:\app.exe --arg hidden", "allowed": True}),
            ("virtual_directories", {"site": "Main", "application": "/", "name": "/",
                                     "physical_path": "https://host/hidden"}),
        ):
            run.return_value = {key: [row]}
            with self.assertRaises(CommandExecutionError) as caught:
                inventory.collect([key])
            self.assertNotIn("hidden", str(caught.exception))

    @unittest.skipUnless(os.environ.get("SALTEXT_IIS_INVENTORY_NATIVE") == "1", "requires local IIS")
    def test_native_missing_collection_is_not_empty(self):
        # Simulate unavailable runtime data without touching WAS or IIS configuration.
        def missing_workers(script, payload):
            return real_run("$sm = @{WorkerProcesses=$null}\n" + script, payload)

        real_run = backend.run
        with patch.object(backend, "run", side_effect=missing_workers):
            with self.assertRaises(CommandExecutionError):
                inventory.collect(["workers"])