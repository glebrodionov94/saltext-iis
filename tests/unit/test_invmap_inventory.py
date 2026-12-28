"""Read-only handler and FastCGI inventory."""

from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.modules import iis_handler, iis_module
from saltext.iis.utils import backend, handler_scope


ROW = dict(name="Demo", path="*.demo", verb="GET, POST", modules="FastCgiModule",
           allow_path_info=False, response_buffer_limit=0, require_access="Read",
           resource_type="File", type="", script_processor=r"C:\Tools\demo.exe", pre_condition="")
SUMMARY = {"name": "Other", "supported": False}


SERVER = {"configuration_scope": "apphost"}


def expected(row, scope):
    fields = dict(row, verb=[v.strip() for v in row["verb"].split(",")], modules=row["modules"].split(","))
    view = "local" if scope["configuration_scope"] == "web_config" else "effective"
    return [dict(handler=fields.pop("name"), settings=fields, scope=scope, meta=dict(view=view, supported=True)),
            dict(handler="Other", scope=scope, meta=dict(supported=False))]


class InventoryTests(TestCase):
    @patch.object(backend, "run")
    def test_handler_bulk(self, run):
        run.return_value = {"rows": [dict(ROW, _inherited=True), SUMMARY]}
        scope = dict(site="Site", application="/app")
        self.assertEqual(iis_handler.list_(scope), expected(ROW, dict(scope, **SERVER)))
        run.assert_called_once()
        script, payload = run.call_args.args
        self.assertNotIn("CommitChanges", script)
        self.assertEqual(payload["application"], "/app")
        for api in (iis_handler, iis_module):
            self.assertEqual(api.__func_alias__, {"set_": "set", "list_": "list"})
            run.return_value = {"rows": []}
            self.assertEqual(api.list_(), [])

    @patch.object(backend, "run")
    def test_fastcgi_bulk(self, run):
        run.return_value = {"rows": [dict(ROW, endpoint_setup=True), SUMMARY]}
        settings = dict(path=ROW["script_processor"], request_path="*.demo", verb=["GET", "POST"],
                        module_type="FastCgiModule")
        self.assertEqual(iis_module.list_(), [
            dict(module="Demo", settings=settings, scope=SERVER, meta=dict(view="effective", supported=True),
                 relations=dict(endpoint_setup=True)),
            dict(module="Other", scope=SERVER, meta=dict(supported=False)),
        ])
        run.assert_called_once()
        script = run.call_args.args[0]
        self.assertIn("FastCgiModule", script)
        self.assertNotIn("CommitChanges", script)

    @patch.object(backend, "run")
    def test_unsupported_options_do_not_hide_neighbors_or_expose_arguments(self, run):
        standard = dict(ROW, name="StaticFile", path="*", verb="*", script_processor="",
                        modules="StaticFileModule,DefaultDocumentModule,DirectoryListingModule")
        other = dict(ROW, name="Other", script_processor=r"C:\Tools\demo.exe|secret")
        run.return_value = {"rows": [standard, other]}
        self.assertEqual(iis_handler.list_(), expected(standard, SERVER))
        run.return_value = {"rows": [dict(other, endpoint_setup=False)]}
        self.assertEqual(iis_module.list_(), [dict(module="Other", scope=SERVER, meta=dict(supported=False))])
        run.return_value = other
        with self.assertRaises(CommandExecutionError):
            iis_handler.get("Other")

    @patch.object(backend, "run")
    def test_bad_rows(self, run):
        for rows in ([ROW, ROW], [dict(SUMMARY, arguments="secret")], [{}], None):
            run.return_value = {"rows": rows}
            with self.assertRaises(CommandExecutionError) as error:
                iis_handler.list_()
            self.assertNotIn("secret", str(error.exception))
        run.return_value = {"rows": [dict(ROW, modules="StaticFileModule", endpoint_setup=False)]}
        with self.assertRaises(CommandExecutionError):
            iis_module.list_()

    @patch.object(backend, "run")
    def test_invalid_scope(self, run):
        with self.assertRaises(SaltInvocationError):
            iis_handler.list_(scope=dict(site="Demo", configuration_scope="web_config"))
        with self.assertRaises(SaltInvocationError):
            iis_module.list_(scope=dict(site="Site/app"))
        run.assert_not_called()

    @patch.object(handler_scope, "_path", return_value="web.config")
    @patch.object(backend, "run")
    def test_local_only(self, run, path):
        run.return_value = dict(root="root", defaults=ROW, collision=False)
        xml = b"""<configuration><system.webServer><handlers><remove name="Parent"/>
        <add name="Demo" path="*.demo" verb="GET, POST"/>
        <add name="Other" path="*" verb="*" scriptProcessor="C:\\demo.exe|secret"/>
        </handlers></system.webServer></configuration>"""
        with patch.object(handler_scope, "_file", return_value=nullcontext((xml, None))) as opened:
            scope = dict(site="Site", application="/", configuration_scope="web_config")
            self.assertEqual(iis_handler.list_(scope), expected(ROW, scope))
            opened.assert_called_once_with("web.config", False)
        run.assert_called_once()
        with patch.object(handler_scope, "_file", return_value=nullcontext((None, None))):
            self.assertEqual(iis_handler.list_(scope), [])
