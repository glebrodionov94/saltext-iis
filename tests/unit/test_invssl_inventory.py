from unittest import TestCase
from unittest.mock import patch

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_mimetype, iis_ssl
from saltext.iis.utils import backend


@patch.object(backend, "run")
class Inventory(TestCase):
    def test_ssl_local_overrides(self, run):
        run.return_value = [
            dict(site="Inherited", local=False, value=8, locked=False),
            dict(site="Disabled", local=True, value=0, locked=False),
            dict(site="Secure", local=True, value=40, locked=True),
        ]
        self.assertEqual(iis_ssl.list_(), [
            {"site": "Disabled", "bindings": []},
            {"site": "Secure", "bindings": ["Ssl", "SslNegotiateCert"]},
        ])
        run.assert_called_once()
        script, payload = run.call_args.args
        self.assertNotIn("CommitChanges", script)
        self.assertEqual(payload, {})
        self.assertEqual(script.count("$xml.Load"), 1)

    def test_ssl_invalid_or_ambiguous(self, run):
        row = dict(site="Demo", value=8, local=True, locked=False)
        for bad in (dict(value=1), dict(site="DEMO"), dict(site="../Other"),
                    dict(local=1), dict(value=False), dict(extra="canary")):
            run.return_value = [row, dict(row, site="Other") | bad]
            with self.assertRaises(CommandExecutionError) as error:
                iis_ssl.list_()
            self.assertNotIn("canary", str(error.exception))

    def test_empty_and_aliases(self, run):
        for api in (iis_ssl, iis_mimetype):
            with self.subTest(api=api.__name__):
                run.return_value = []
                self.assertEqual(api.list_(), [])
                self.assertEqual(api.__func_alias__["list_"], "list")
                self.assertEqual(api.__func_alias__["set_"], "set")
                run.return_value = None
                with self.assertRaises(CommandExecutionError):
                    api.list_()

    def test_effective_mappings(self, run):
        rows = [dict(extension=".PDF", mime_type="application/pdf"),
                dict(extension=".tar.gz", mime_type="application/gzip")]
        for site in (None, "Example"):
            run.reset_mock()
            run.return_value = rows
            self.assertEqual(iis_mimetype.list_(site), rows)
            run.assert_called_once()
            script, payload = run.call_args.args
            self.assertEqual(payload, {"site": site, "section": "system.webServer/staticContent"})
            self.assertNotIn("CommitChanges", script)
            self.assertNotIn("Example", script)
            run.return_value = rows[0]
            self.assertEqual(iis_mimetype.get(".pdf", site), rows[0])

    def test_bad_scope(self, run):
        for site in (False, "", "Example/app", "*"):
            with self.assertRaises(SaltInvocationError):
                iis_mimetype.list_(site)
        run.assert_not_called()

    def test_invalid_or_duplicate_mappings(self, run):
        row = dict(extension=".PDF", mime_type="application/pdf")
        for bad in (dict(extension=".pdf"), dict(extension="*"), dict(extra="canary"),
                    dict(mime_type="text/plain; token=canary")):
            run.return_value = [row, dict(row, extension=".txt") | bad]
            with self.assertRaises(CommandExecutionError) as error:
                iis_mimetype.list_()
            self.assertNotIn("canary", str(error.exception))
