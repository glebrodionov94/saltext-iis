"""Public mapping contracts: reject malformed data before provider access."""

from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import SaltInvocationError

from saltext.iis.modules import iis_handler, iis_logging, iis_mimetype, iis_module
from saltext.iis.utils import backend


class ContractTests(TestCase):
    @patch.object(backend, "run")
    def test_scope_and_settings(self, run):
        for api, key, field in ((iis_handler, "Demo", "path"), (iis_module, "Demo", "path"),
                                (iis_mimetype, ".txt", "mime_type")):
            with self.subTest(api=api.__name__):
                for invalid in ({}, {"unknown": True}, {"application": "/"}):
                    with self.assertRaises(SaltInvocationError):
                        api.get(key, scope=invalid)
                for invalid in ({field: None}, {"name": "x"}, {"unsupported": False}):
                    with self.assertRaises(SaltInvocationError):
                        api.test(key, settings=invalid)
        for api in (iis_module, iis_mimetype):
            with self.assertRaises(SaltInvocationError):
                api.list_(scope={"site": "Demo", "application": "/"})
        run.assert_not_called()

    @patch.object(backend, "run")
    def test_log_invalid(self, run):
        for invalid in ({"log_custom_fields": [{"log_field_name": "x", "ensure": "Absent",
                                                "source_type": None}]}, {"enabled": None},
                        {"log_truncate_size": "2097152"}, {"logFormat": "IIS"}):
            with self.assertRaises(SaltInvocationError):
                iis_logging.test(settings=invalid)
        run.assert_not_called()

    @patch.object(backend, "locked")
    @patch.object(backend, "run")
    def test_mime_existence_and_changes(self, run, lock):
        run.return_value = dict(extension=".txt", mime_type="text/plain")
        self.assertTrue(iis_mimetype.test(".txt", settings={}))
        self.assertTrue(iis_mimetype.set_(".txt", settings={}, test=True)["result"])
        preview = iis_mimetype.set_(".txt", settings={"mime_type": "text/html"}, test=True)
        self.assertIsNone(preview["result"])
        self.assertEqual(preview["changes"], {
            "identity": {"extension": ".txt", "scope": {"configuration_scope": "apphost"}},
            "settings": {"mime_type": {"old": "text/plain", "new": "text/html"}},
        })
        run.return_value = None
        self.assertFalse(iis_mimetype.test(".txt"))
        with self.assertRaises(SaltInvocationError):
            iis_mimetype.set_(".txt", test=True)

    @patch.object(backend, "locked")
    @patch.object(backend, "run")
    def test_require_explicit_path_before_registering_server_processor(self, run, lock):
        handler = dict(name="Demo", path="*.demo", verb="GET", modules="FastCgiModule",
                       allow_path_info=False, response_buffer_limit=0, require_access="Read",
                       resource_type="File", type="", script_processor=r"C:\Tools\demo.exe",
                       pre_condition="", _inherited=False)
        run.return_value = dict(handler=handler, endpoint_setup=False)
        scope = dict(site="Site")
        self.assertFalse(iis_module.test("Demo", scope=scope, settings={}))
        with self.assertRaisesRegex(SaltInvocationError, "settings.path"):
            iis_module.set_("Demo", scope=scope, settings={}, test=True)
        run.return_value = dict(handler=handler, endpoint_setup=True)
        self.assertTrue(iis_module.test("Demo", scope=scope, settings={}))
        plan = iis_module.set_("Demo", scope=scope, settings={"verb": ["POST"]}, test=True)
        self.assertEqual(plan["changes"]["settings"], {"verb": {"old": ["GET"], "new": ["POST"]}})
        run.return_value = dict(handler=None, endpoint_setup=False)
        self.assertFalse(iis_module.test("Demo"))
        with self.assertRaises(SaltInvocationError):
            iis_module.set_("Demo", test=True)
        self.assertFalse(any("CommitChanges" in c.args[0] for c in run.call_args_list))

    @patch.object(backend, "locked")
    @patch.object(backend, "run")
    def test_handler_order_roundtrip(self, run, lock):
        run.return_value = dict(name="Demo", path="*.demo", verb="GET, POST", modules="A, B",
                                allow_path_info=False, response_buffer_limit=0, require_access="Read",
                                resource_type="File", type="", script_processor="", pre_condition="")
        observed = iis_handler.get(handler="Demo")
        self.assertEqual(observed["settings"]["modules"], ["A", "B"])
        self.assertTrue(iis_handler.test("Demo", settings=observed["settings"]))
        options = dict(verb=["GET", "POST"], modules=["B", "A"])
        preview = iis_handler.set_("Demo", settings=options, test=True)
        self.assertEqual(preview["changes"]["settings"], {"modules": {"old": ["A", "B"], "new": ["B", "A"]}})
        self.assertEqual(options, dict(verb=["GET", "POST"], modules=["B", "A"]))
        run.return_value = None
        preview = iis_handler.set_("Demo", settings=dict(options, path="*"), test=True)
        self.assertEqual(preview["changes"]["exists"], {"old": False, "new": True})
        self.assertEqual(preview["changes"]["settings"]["verb"], {"old": None, "new": ["GET", "POST"]})

    @patch.object(backend, "run")
    def test_invalid_module_arrays_and_old_keys(self, run):
        for modules in ([1], ["A,B"], ["A", None], [], ["A", ""]):
            with self.assertRaises(SaltInvocationError):
                iis_handler.test("Demo", settings={"modules": modules})
        with self.assertRaises(TypeError):
            iis_handler.get(name="Demo")
        with self.assertRaises(TypeError):
            iis_mimetype.list_(site="Demo")
        with self.assertRaises(TypeError):
            iis_logging.test(enabled=False)
        with self.assertRaises(TypeError):
            iis_module.get(name="Demo")
        run.assert_not_called()
