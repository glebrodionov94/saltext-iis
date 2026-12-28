"""Opt-in IIS read/preview contract checks on a standard Windows lab."""

import json
import os
import unittest

from saltext.iis.modules import (
    iis_apppool, iis_binding, iis_config, iis_container, iis_logging,
    iis_server, iis_site,
)


@unittest.skipUnless(os.environ.get("SALTEXT_IIS_INVENTORY_NATIVE") == "1", "requires local IIS")
class NativeContract(unittest.TestCase):
    def unchanged(self, module, **key):
        row = module.get(**key)
        self.assertIsInstance(row, dict)
        json.dumps(row, allow_nan=False)
        desired = dict(key, settings=row["settings"])
        self.assertIs(module.test(**desired), True)
        preview = module.set_(**desired, test=True)
        self.assertIs(preview["result"], True)
        self.assertEqual(preview["changes"], {})
        return row

    def test_sites_and_endpoints(self):
        snapshot = iis_server.inventory(include=["sites", "bindings"])
        for item in snapshot["sites"]:
            site = item["site"]
            row = self.unchanged(iis_site, site=site)
            self.assertEqual(row["site_id"], item["site_id"])
            for relation in row["relations"]["bindings"]:
                if "endpoint" not in relation:
                    continue
                key = {"site": site, "endpoint": relation["endpoint"]}
                self.assertIn(key, snapshot["bindings"])
                self.assertEqual(iis_binding.get(**key)["endpoint"], key["endpoint"])
                self.assertIs(iis_binding.test(**key), True)

    def test_pool_selectors(self):
        for row in iis_server.inventory(include=["apppools"])["apppools"]:
            name = row["application_pool"]
            pool = iis_apppool.get(application_pool=name)
            selected = iis_container.get(container="AppPools", container_name=name, fields=["queue_length"])
            self.assertEqual(selected["settings"]["queue_length"], pool["settings"]["queue_length"])
            self.unchanged(iis_container, container="AppPools", container_name=name)

    def test_logging(self):
        self.unchanged(iis_logging)

    def test_config_selection(self):
        section = "system.webServer/directoryBrowse"
        batch = iis_config.get_many(fields={section: ["enabled"]})
        self.assertIs(batch["settings"][section]["enabled"], iis_config.get(section, "enabled")["value"])
