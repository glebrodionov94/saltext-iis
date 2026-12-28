"""One IIS endpoint identity across site, binding, certificate and server reads."""

import os
import subprocess
import tempfile
import uuid
from pathlib import Path
from unittest import TestCase, mock, skipUnless

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_binding, iis_certificate, iis_site
from saltext.iis.utils import backend, b_site, c_binding, inventory


WEB = dict(protocol="http", ip_address="*", port=80, host_header="k.test")


def native(protocol, information):
    return dict(site="Demo", protocol=protocol, binding=information, ssl_flags=0)


def snapshot(*rows):
    return dict(items=list(rows), sites=["Demo"], ssl=[], certs=[], shared=False, supported_flags=1)


class EndpointIdentity(TestCase):
    def setUp(self):
        for name in ("run", "locked"):
            patcher = mock.patch.object(backend, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    def site(self, *rows):
        self.run.return_value = dict(name="Demo", site_id=1, state="Started", bindings=[
            dict(protocol=row["protocol"], information=row["binding"]) for row in rows])
        return iis_site.get("Demo")["relations"]["bindings"]

    def server(self, *rows):
        self.run.return_value = {"bindings": list(rows)}
        return inventory.collect(["bindings"])["bindings"]

    def test_explicit_any_is_never_an_absent_or_removable_star(self):
        for ip in ("0.0.0.0", "[::]", "[0:0:0:0:0:0:0:0]", "[*]"):
            self.run.return_value = snapshot(native("http", ip + ":80:k.test"))
            with self.subTest(ip=ip), self.assertRaises(CommandExecutionError):
                iis_binding.remove("Demo", WEB)
        self.assertTrue(all("CommitChanges" not in call.args[0] for call in self.run.call_args_list))

    def test_unsupported_http_identity_is_not_projected_or_folded(self):
        for info in ("0.0.0.0:80:k.test", "[::]:80:k.test", "*:80:\u212a.test",
                     "[127.0.0.1]:80:", "[fe80::1%1]:80:", "*:80:*.example"):
            row = native("https", info)
            for read in (self.site, self.server):
                with self.subTest(info=info, read=read.__name__), self.assertRaises(CommandExecutionError):
                    read(row)
            self.run.return_value = snapshot(row)
            for api in (iis_binding, iis_certificate):
                with self.subTest(info=info, api=api.__name__), self.assertRaises(CommandExecutionError):
                    api.list_()

    def test_native_case_and_ipv6_round_trip(self):
        for scheme in ("http", "https"):
            row = native(scheme.upper(), "[2001:0DB8::1]:80:K.TEST")
            ep = dict(WEB, protocol=scheme, ip_address="2001:db8::1")
            self.assertEqual(self.site(row), [{"endpoint": ep}])
            self.assertEqual(self.server(row), [{"site": "Demo", "endpoint": ep}])
            data = snapshot(row)
            self.run.return_value = data
            self.assertEqual(iis_binding.get("Demo", ep)["endpoint"], ep)
            self.assertEqual(iis_binding.modify("Demo", ep, ep)["changes"], {})
            if scheme == "https":
                data["ssl"] = [dict(port=80, ip="2001:db8::1", host_name="", store="My",
                                    thumbprint="AB" * 20, app_id="0" * 32)]
                self.assertEqual(iis_certificate.list_()[0]["endpoint"], ep)
                self.assertEqual(iis_certificate.get("Demo", ep)["endpoint"], ep)
            else:
                self.assertEqual(b_site.binding(ep), "[2001:db8::1]:80:k.test")

    def test_duplicate_canonical_identities_fail(self):
        rows = [native("http", "[::1]:80:K.test"), native("http", "[0:0::1]:80:k.test")]
        for read in (self.site, self.server):
            with self.assertRaises(CommandExecutionError):
                read(*rows)
        self.run.return_value = snapshot(*rows)
        with self.assertRaises(CommandExecutionError):
            iis_binding.list_()

    def test_selector_validation_before_observation(self):
        for fields in (dict(ip_address="::"), dict(ip_address="0.0.0.0"),
                       dict(ip_address="[::1]"), dict(host_header="\u212a.test"), dict(port=True)):
            with self.assertRaises(SaltInvocationError):
                b_site.binding(dict(WEB, **fields))
            for api, scheme in ((iis_binding, "http"), (iis_certificate, "https")):
                with self.assertRaises(SaltInvocationError):
                    api.get("Demo", dict(WEB, protocol=scheme, **fields))
        self.run.assert_not_called()

    def test_non_http_is_only_server_metadata(self):
        row = native("NET.TCP", "808:*")
        self.assertEqual(self.site(row), [])
        self.assertEqual(self.server(row), [{"site": "Demo", "meta": {
            "supported": False, "protocol": "net.tcp", "information": "808:*"}}])

    def test_sni_registration_cannot_alias_ascii_host(self):
        data = snapshot(dict(native("https", "*:80:k.test"), ssl_flags=1))
        data["ssl"] = [dict(port=80, ip="", host_name="\u212a.test", store="My",
                            thumbprint="AB" * 20, app_id="0" * 32)]
        self.run.return_value = data
        with self.assertRaises(CommandExecutionError):
            iis_certificate.get("Demo", dict(WEB, protocol="https"))

    def test_changed_native_address_does_not_verify_removal(self):
        self.run.side_effect = [snapshot(native("http", "*:80:k.test")), True,
                                snapshot(native("http", "0.0.0.0:80:k.test"))]
        with self.assertRaises(CommandExecutionError):
            iis_binding.remove("Demo", WEB)
        self.assertEqual(self.run.call_count, 3)


@skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
class MappedEndpoint(TestCase):
    def test_native_snapshot_and_read_only_guard(self):
        marker = "Endpoint" + uuid.uuid4().hex
        root = self.enterContext(tempfile.TemporaryDirectory())
        config = Path(root) / "applicationHost.config"
        config.write_text(f"""<configuration>
          <configSections><sectionGroup name="system.applicationHost">
            <section name="sites" allowDefinition="AppHostOnly" overrideModeDefault="Deny" />
          </sectionGroup></configSections>
          <system.applicationHost><sites><site name="{marker}" id="75" serverAutoStart="false">
            <bindings>
              <binding protocol="HTTP" bindingInformation="[2001:0DB8::1]:80:K.test" />
              <binding protocol="net.tcp" bindingInformation="808:*" />
            </bindings>
          </site></sites></system.applicationHost></configuration>""", encoding="utf-8")
        constructor = "$sm = New-Object Microsoft.Web.Administration.ServerManager"
        self.assertEqual(backend._PREFIX.count(constructor), 1)
        mapped = """
$sm = [Microsoft.Web.Administration.ServerManager]::new([string]$p.fixture)
if ($sm.Sites.Count -ne 1 -or $sm.Sites[0].Name -cne $p.marker) { throw 'Not mapped' }
"""
        run = backend.run

        def isolated(script, payload):
            self.assertNotIn("CommitChanges", script)
            self.assertFalse(payload.get("tls"))
            return run(script, dict(payload, fixture=str(config), marker=marker))

        self.enterContext(mock.patch.object(backend, "_PREFIX", backend._PREFIX.replace(constructor, mapped)))
        self.enterContext(mock.patch.object(backend, "run", side_effect=isolated))
        ep = dict(WEB, ip_address="2001:db8::1")
        self.assertEqual(iis_binding.list_(), [dict(site=marker, endpoint=ep, settings={"ssl_flags": 0})])
        self.assertEqual(inventory.collect(["bindings"])["bindings"], [
            dict(site=marker, endpoint=ep), dict(site=marker, meta=dict(
                supported=False, protocol="net.tcp", information="808:*"))])
        data = c_binding.observe(marker, False, read_only=True)
        payload = dict(before=data, site=marker, tls=False)
        self.assertIs(backend.run(c_binding.GUARD + "$true", payload), True)
        raw = data["items"][0]["binding"]
        for changed in (raw.lower(), raw.replace("K", "\u212a"), raw + "\u00ad"):
            data["items"][0]["binding"] = changed
            with self.subTest(changed=changed), self.assertRaises(CommandExecutionError):
                backend.run(c_binding.GUARD + "$true", payload)


@skipUnless(os.name == "nt", "requires Windows PowerShell")
class SiteEndpointGuards(TestCase):
    def run_guard(self, body):
        fixture = r"""
$ErrorActionPreference = 'Stop'
function Import-Module {}
function Get-ChildItem {}
$b = @{Protocol='HTTP'; BindingInformation='*:80:K.test'; Host='K.test'; SslFlags=0;
       EndPoint=@{Port=80; Address='0.0.0.0'}}
$lab = @{Name='Lab'; Id=2; Bindings=@($b); Applications=@()}
$sm = @{Sites=@{Lab=$lab; Name='Lab'; Id=2; Bindings=@($b)}}
"""
        self.assertNotIn("CommitChanges", body)
        runner = "try { & ([scriptblock]::Create([Console]::In.ReadToEnd())) } catch { Write-Output $_; exit 1 }"
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", runner],
                                input=fixture + body, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_create_distinguishes_native_star_from_unspecified(self):
        self.run_guard(r"""
$p = @{name='New'; values=[pscustomobject]@{binding='*:80:other.test'}}
function Check { CHECK_SCRIPT }
Check
foreach ($ip in '0.0.0.0', '[::]') {
    $b.BindingInformation = $ip + ':80:K.test'
    $b.EndPoint.Address = $ip.Trim('[]')
    try { Check } catch { if ($_.Exception.Message -eq 'Unsupported IIS endpoint') { continue }; throw }
    throw 'Unsafe endpoint accepted'
}
""".replace("CHECK_SCRIPT", b_site.PREFLIGHT))

    def test_changed_endpoint_blocks_site_removal(self):
        guard = b_site.REMOVE.split("$sm.Sites.Remove", 1)[0]
        self.run_guard(r"""
$p = @{name='Lab'; site_id=2}
function Read-Owner { OWNER_SCRIPT }
function Check { GUARD_SCRIPT }
$p.owner = (Read-Owner).owner
Check
$b.BindingInformation = '*:80:' + [char]0x212a + '.test'
try { Check } catch { if ($_.Exception.Message -eq 'Unsafe removal') { return }; throw }
throw 'Changed endpoint accepted'
""".replace("OWNER_SCRIPT", b_site.OWNER).replace("GUARD_SCRIPT", guard))


@skipUnless(os.environ.get("SALTEXT_IIS_INVENTORY_NATIVE") == "1", "requires read-only IIS access")
class NativeEndpointReads(TestCase):
    def test_scoped_resources_join_server_inventory(self):
        rows = inventory.collect(["bindings"])["bindings"]
        public = [row for row in rows if "endpoint" in row]
        relations = [dict(site=site["site"], endpoint=relation["endpoint"])
                     for site in iis_site.list_() for relation in site["relations"]["bindings"]]
        bindings = iis_binding.list_()
        assignments = iis_certificate.list_()
        self.assertEqual(len(relations), len(public))
        self.assertEqual(len(bindings), len(public))
        for row in public:
            self.assertTrue(row in relations)
            self.assertTrue(any(item["site"] == row["site"] and item["endpoint"] == row["endpoint"]
                                for item in bindings))
        for assignment in assignments:
            self.assertTrue(dict(site=assignment["site"], endpoint=assignment["endpoint"]) in public)
        print({"HTTP(S) endpoints": len(public), "assignments": len(assignments)})
