"""One-shot IIS restore: no live restore cmdlet is invoked by these tests."""

import base64
import os
import subprocess
import tempfile
from unittest import TestCase, mock, skipUnless

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.modules import iis_backup as api
from saltext.iis.utils import backend, c_backup


class Restore(TestCase):
    def setUp(self):
        for attr in ("run", "locked"):
            patcher = mock.patch.object(backend, attr)
            setattr(self, "provider" if attr == "run" else attr, patcher.start())
            self.addCleanup(patcher.stop)

    def test_explicit_consent_before_provider(self):
        with self.assertRaises(SaltInvocationError):
            api.restore("Demo-001")
        for value in (1, 0, "True", None, [], {}):
            with self.assertRaises(SaltInvocationError):
                api.restore("Demo-001", confirm=value, test=True)
            with self.assertRaises(SaltInvocationError):
                api.restore("Demo-001", confirm=True, test=value)
        for name in (None, "../bad", "x*", "nul.txt", "CFGHISTORY_1", "a:b", "foo."):
            with self.assertRaises(SaltInvocationError):
                api.restore(name, confirm=True)
        self.provider.assert_not_called()
        self.locked.assert_not_called()

    def test_preview_never_includes_restore_or_secrets(self):
        self.provider.return_value = {"name": "Demo-001", "token": "A" * 64}
        for confirm in (False, True):
            self.assertEqual(api.restore("demo-001", confirm=confirm, test=True),
                             backend.outcome({"identity": {"name": "Demo-001"}, "action": "restore"}, True))
            script, payload = self.provider.call_args.args
            self.assertNotIn("Restore-WebConfiguration", script)
            self.assertEqual(payload, {"name": "demo-001"})
        self.assertEqual(self.provider.call_count, 2)

    def test_reject_invalid_preflight(self):
        for data in (None, {}, True, {"name": "Demo-001"},
                     {"name": "wrong", "token": "A" * 64},
                     {"name": "Demo-001", "token": "secret"},
                     {"name": "Demo-001", "token": "A" * 64, "safe": False}):
            self.provider.return_value = data
            with self.assertRaises(CommandExecutionError) as caught:
                api.restore("Demo-001", confirm=True)
            self.assertNotIn("secret", str(caught.exception))
            self.provider.assert_called_once()
            self.provider.reset_mock()


class Apply(TestCase):
    def test_confirmed_action_once_under_lock_and_verified(self):
        target = {"name": "Demo-001", "token": "B" * 64}
        with mock.patch.object(backend, "run", side_effect=[target, True, True]) as provider, \
                mock.patch.object(backend, "locked") as locked:
            events = mock.Mock()
            events.attach_mock(locked.return_value.__enter__, "enter")
            events.attach_mock(locked.return_value.__exit__, "exit")
            events.attach_mock(provider, "provider")
            result = api.restore("demo-001", confirm=True)
            self.assertEqual(result, backend.outcome({"identity": {"name": "Demo-001"}, "action": "restore"}, False))
            self.assertEqual([call[0] for call in events.mock_calls],
                             ["provider", "enter", "provider", "provider", "exit"])
            _, write, verify = provider.call_args_list
            self.assertEqual(write.args[1], target)
            self.assertEqual(verify.args[1], target)
            self.assertEqual(write.args[0].count("Restore-WebConfiguration"), 1)
            self.assertNotIn("Restore-WebConfiguration", verify.args[0])

    def test_no_retry_or_optimistic_success(self):
        target = {"name": "Demo-001", "token": "B" * 64}
        for failure in (False, None, 1, {"secret": "value"}, CommandExecutionError("provider failed")):
            for outputs in ([target, failure], [target, True, failure]):
                with mock.patch.object(backend, "run", side_effect=outputs) as provider, \
                        mock.patch.object(backend, "locked"):
                    with self.assertRaises(CommandExecutionError) as caught:
                        api.restore("demo-001", confirm=True)
                    self.assertNotIn("secret", str(caught.exception))
                    self.assertEqual(provider.call_count, len(outputs))


@skipUnless(os.name == "nt", "Windows PowerShell required")
class NativeFixture(TestCase):
    """Use a private tree, a fake WebAdministration module and fake MWA."""

    def exercise(self, script, cases, mapped=False):
        with tempfile.TemporaryDirectory() as root:
            # Never dispatch a native write, even on a failed mock or absent module.
            self.assertTrue(script.startswith(c_backup._SNAPSHOT))
            script = (c_backup._SNAPSHOT + "\nif ($script:observe) { return $token }\n"
                      + script[len(c_backup._SNAPSHOT):])
            script = script.replace("Restore-WebConfiguration", "Invoke-FixtureRestore")
            self.assertNotIn("restore-webconfiguration", script.lower())
            script = script.replace("Import-Module WebAdministration -WarningAction Stop", "")
            script = script.replace("Get-WebConfigurationBackup", "Get-FixtureBackup")

            if not mapped:
                script = script.replace("[Microsoft.Web.Administration.ServerManager]::new([string]$source)",
                                        "$sm")
            setup = r"""
$ErrorActionPreference = 'Stop'
$fixtureRoot = [Console]::In.ReadLine()
if (!$fixtureRoot -or !(Test-Path -LiteralPath $fixtureRoot -PathType Container)) { throw 'No fixture' }
$base = Join-Path $fixtureRoot 'System32\inetsrv'
$live = Join-Path $base config
$src = Join-Path $base 'backup\Demo-001'
$null = New-Item -ItemType Directory -Force $live,$src
$p = @{name='demo-001'}
$script:shared = $false
$script:owner = 'S-1-5-18'
$script:items = @(@{Name='Demo-001'})
function Get-FixtureBackup { $script:items }
function Get-Acl {
    $obj = [pscustomobject]@{}
    $obj | Add-Member ScriptMethod GetOwner { @{Value=$script:owner} }
    $obj
}
$sm = [pscustomobject]@{Sites=@(); ApplicationPools=@()}
$sm | Add-Member ScriptMethod Dispose {}
$sm | Add-Member ScriptMethod GetRedirectionConfiguration { $this }
$sm | Add-Member ScriptMethod GetSection { $this }
$sm | Add-Member ScriptMethod GetAttributeValue { $script:shared }
function Reset-Files {
    foreach ($folder in $src,$live) {
        Set-Content -LiteralPath "$folder\applicationHost.config" -Value '<configuration><configSections/><system.applicationHost><sites/><applicationPools/></system.applicationHost></configuration>'
        Set-Content -LiteralPath "$folder\administration.config" -Value '<configuration><configSections/></configuration>'
        Set-Content -LiteralPath "$folder\redirection.config" -Value '<configuration><configurationRedirection enabled="false"/></configuration>'
    }
}
Reset-Files
function Check {
"""
            source = (setup + script + "\n}\n" + cases).replace("$env:SystemRoot", "$fixtureRoot")
            if mapped:
                source = r'Add-Type -Path "$env:SystemRoot\System32\inetsrv\Microsoft.Web.Administration.dll"' + "\n" + source
            encoded = base64.b64encode(source.encode("utf-16le")).decode()
            self.assertLess(len(encoded), 32500)
            result = subprocess.run([str(backend._PS), "-NoProfile", "-NonInteractive",
                                     "-EncodedCommand", encoded], input=(root + "\n").encode(),
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr[:1300])
            self.assertEqual(result.stdout.strip(), b"ok")

    def test_native_preflight(self):
        self.exercise(c_backup.PREFLIGHT, r"""
$answer = Check
if ($answer.name -cne 'Demo-001' -or $answer.token -notmatch '^[A-F0-9]{64}$') { throw 'metadata' }
Set-Content "$src\redirection.config" '<configuration><configSections/><configProtectedData/><configurationRedirection /></configuration>'
$null = Check
function Deny {
    try { $null = Check } catch { return }
    throw 'unsafe snapshot accepted'
}
$script:owner = 'S-1-5-99'; Deny; $script:owner = 'S-1-5-18'
$script:shared = $true; Deny; $script:shared = $null; Deny; $script:shared = $false
$saved = $script:items; $script:items = @(); Deny; $script:items = $saved + $saved; Deny; $script:items = $saved
foreach ($xml in '<configuration/>','<bad>','<!DOCTYPE x><configuration/>','<configuration><system.applicationHost configSource="secret"/></configuration>') {
    Set-Content "$src\applicationHost.config" $xml; Deny
}
Reset-Files
Set-Content "$src\redirection.config" '<configuration><configurationRedirection enabled="true"/></configuration>'; Deny
Reset-Files
Set-Content "$src\redirection.config" '<configuration><configurationRedirection Enabled="true"/></configuration>'; Deny
Reset-Files
Set-Content "$src\redirection.config" '<configuration><configurationRedirection configProtectionProvider="fake"><EncryptedData/></configurationRedirection></configuration>'; Deny
Reset-Files
$sm.Sites = $null; Deny; $sm.Sites = @()
Set-Content "$src\other" 'secret'; Deny; Remove-Item "$src\other"
$null = New-Item -ItemType HardLink -Path "$base\link" -Target "$src\applicationHost.config"
Deny; Remove-Item "$base\link"; $null = Check
$null = New-Item -ItemType Junction -Path "$src\junction" -Target $live
Deny
'ok'
""")

    def test_native_recheck_precedes_single_mock_write(self):
        self.exercise(api._RESTORE, r"""
$p.name = 'Demo-001'
$script:count = 0
function Invoke-FixtureRestore {
    [CmdletBinding(SupportsShouldProcess)] param([string]$Name)
    if ($Name -cne 'Demo-001') { throw 'wrong target' }
    $script:count++
}
$script:observe = $true; $p.token = Check; $script:observe = $false
Add-Content "$src\applicationHost.config" ' '
try { $null = Check; throw 'unexpected acceptance' } catch { if ($_.Exception.Message -eq 'unexpected acceptance') { throw } }
if ($script:count) { throw 'changed snapshot restored' }
Reset-Files
if ((Check) -ne $true -or $script:count -ne 1) { throw 'not restored exactly once' }
'ok'
""")

    def test_native_readback_all_files(self):
        self.exercise(c_backup.VERIFY, r"""
$p.name = 'Demo-001'
$script:observe = $true; $p.token = Check; $script:observe = $false
if ((Check) -ne $true) { throw 'failed readback' }
foreach ($file in 'applicationHost.config','administration.config','redirection.config') {
    Add-Content "$live\$file" ' '
    $failed = $false
    try { $null = Check } catch { $failed = $true }
    if (!$failed) { throw 'mismatch ignored' }
    Reset-Files
}
'ok'
""")

    @skipUnless(os.environ.get("SALTEXT_IIS_MAPPED") == "1", "requires opt-in and IIS MWA")
    def test_isolated_apphost_schema(self):
        self.exercise(c_backup.PREFLIGHT, r"""
$xml = '<configuration><configSections><sectionGroup name="system.applicationHost"><section name="applicationPools"/><section name="sites"/></sectionGroup></configSections><system.applicationHost><sites/><applicationPools><add name="SyntheticFixture"/></applicationPools></system.applicationHost></configuration>'
Set-Content "$src\applicationHost.config" $xml
$null = Check
Set-Content "$src\applicationHost.config" ($xml.Replace('name="SyntheticFixture"', 'bogus="invalid"'))
$rejected = $false
try { $null = Check } catch { $rejected = $true }
if (!$rejected) { throw 'bad mapped config accepted' }
'ok'
""", mapped=True)
    def test_native_parse_only(self):
        parser = r"""
$errors = $null
$tokens = $null
$null = [Management.Automation.Language.Parser]::ParseInput([Console]::In.ReadToEnd(), [ref]$tokens, [ref]$errors)
if ($errors.Count) { exit 1 }
"""
        for script in (c_backup.PREFLIGHT, api._RESTORE, c_backup.VERIFY):
            source = backend._PREFIX + script + backend._SUFFIX
            self.assertLess(len(base64.b64encode(source.encode("utf-16le"))), 32500)
            result = subprocess.run([str(backend._PS), "-NoProfile", "-NonInteractive", "-Command", parser],
                                    input=source.encode(), capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0)
