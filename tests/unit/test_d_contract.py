"""Breaking 0.7 contracts at the Salt boundary."""

from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import SaltInvocationError
from saltext.iis.modules import iis_config, iis_config_collection, iis_container
from saltext.iis.modules import iis_delegation, iis_isapi_cgi
from saltext.iis.utils import backend


SECTION = "system.webServer/directoryBrowse"
SCOPE = {"site": "Demo", "application": "/app"}
PATH = r"C:\Demo\app.dll"


@patch.object(backend, "run")
class Contract(TestCase):
    def test_scoped_value(self, run):
        run.return_value = {SECTION: {"enabled": False}}
        row = iis_config.get(SECTION, "enabled", scope=SCOPE)
        self.assertEqual(row, dict(section=SECTION, attribute="enabled", value=False,
                                   scope=dict(SCOPE, configuration_scope="apphost"),
                                   meta={"view": "effective"}))
        self.assertEqual(run.call_args.args[1]["location"], "Demo/app")

    def test_entry(self, run):
        run.return_value = {"key": "GET", "allowed": False, "local": False}
        self.assertEqual(iis_config_collection.get("verbs", "get")["settings"], {"allowed": False})

    def test_effective_policy(self, run):
        run.return_value = dict(override_mode="Inherit", effective="Allow", locked=True)
        self.assertEqual(iis_delegation.get(SECTION)["settings"], {"override_mode": "Allow"})

    def test_container(self, run):
        run.return_value = {"processModel.maxProcesses": 0}
        self.assertTrue(iis_container.test(container="AppPools", container_name="Demo",
                                           settings={"process_model": {"max_processes": 0}}))

    def test_restriction(self, run):
        run.return_value = [dict(path=PATH, allowed=False, description="", group_id="")]
        self.assertTrue(iis_isapi_cgi.test(PATH, settings={"allowed": False}))

    def test_invalid_scope(self, run):
        for scope in ({}, "Demo", {"site": "Demo/child"}, {"site": "Demo", "application": "/../x"},
                      {"configuration_scope": "web_config", **SCOPE}, {"application": "/app"}):
            with self.assertRaises(SaltInvocationError):
                iis_delegation.list_(scope=scope)
        run.assert_not_called()

    def test_null_and_unknown(self, run):
        for func, args, key in [(iis_isapi_cgi.test, (PATH,), "description"),
                                (iis_config_collection.test, ("verbs", "PUT"), "allowed"),
                                (iis_delegation.test, (SECTION,), "override_mode"),
                                (iis_container.test, ("Sites", "Demo"), "limits")]:
            for settings in ({key: None}, {"bogus": False}):
                with self.assertRaises(SaltInvocationError):
                    func(*args, settings=settings)
        run.assert_not_called()

    def test_removed_arguments(self, run):
        for func, args, old in (
            (iis_config.get, (SECTION, "enabled"), {"location": "Demo"}),
            (iis_config_collection.set_, ("verbs", "GET"), {"allowed": False}),
            (iis_delegation.set_, (SECTION,), {"override_mode": "Deny"}),
            (iis_container.get, (), {"name": "Demo", "container": "Sites"}),
            (iis_isapi_cgi.set_, (PATH,), {"description": "Demo"}),
        ):
            with self.assertRaises(TypeError):
                func(*args, **old)
        run.assert_not_called()

    def test_empty_settings(self, run):
        run.return_value = {"key": "GET", "allowed": False, "local": False}
        self.assertTrue(iis_config_collection.test("verbs", "GET", {}))
        self.assertEqual(iis_config_collection.set_("verbs", "GET", {}, test=True)["changes"], {})
        run.return_value = {"absent": True}
        self.assertFalse(iis_container.test("Sites", "Demo", {}))
        run.return_value = dict(override_mode="Inherit", effective="Allow", locked=True)
        self.assertEqual(iis_delegation.set_(SECTION, {}, test=True)["changes"], {})
        self.assertFalse(any("CommitChanges" in call.args[0] for call in run.call_args_list))

    def test_delegation_origins(self, run):
        run.return_value = dict(override_mode="Inherit", effective="Allow", locked=False)
        plan = iis_delegation.set_(SECTION, {"override_mode": "Deny"}, SCOPE, test=True)
        self.assertEqual(plan["changes"]["origins"]["override_mode"], {"old": "inherited", "new": "local"})
        run.assert_called_once()

    def test_leaf_errors(self, run):
        for func, args, key, value in (
            (iis_config_collection.test, ("verbs", "PUT"), "allowed", 1),
            (iis_config_collection.test, ("headerLimits", "Cookie"), "size_limit", True),
            (iis_delegation.test, (SECTION,), "override_mode", "Inherit"),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(SaltInvocationError, "settings[.]" + key):
                func(*args, settings={key: value})
        run.assert_not_called()
