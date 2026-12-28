# Native IIS handler and restriction lab

This opt-in test **writes live IIS configuration**. Use an authorized, disposable Windows VM with exclusive administration. A private Salt configuration isolates the loader, not IIS. No site, application, DLL, service or pool is created or started by this script. It does not send requests or execute a DLL.

## Prepare the fixtures separately

- Use a stopped site named `SaltIISProbe` with only two non-root applications, `/one` and `/two`. A suffix of ASCII letters, digits, `_` or `-` is allowed. Keep it stopped, disable automatic startup and use only isolated loopback bindings. Do not share content paths with any other site or application. Use local, separate physical directories for the site and both applications.
- Use local ApplicationHost configuration, IIS ISAPI support and existing permission to write `system.webServer/handlers` in both applications. Do not unlock a server-wide section for this test on a shared machine.
- Seed **each** application with its own disposable `web.config`. The local handlers collection must contain one or more `add` entries and no `clear` or `remove`. For example:

```xml
<configuration>
  <system.webServer>
    <handlers>
      <add name="LabKeep" path="*.keep" verb="GET" modules="StaticFileModule" />
    </handlers>
  </system.webServer>
</configuration>
```

- Use an absolute, private local lab directory (`$lab`) with `conf/minion`, `id: iis-wheel-test`, `file_client: local`, `minion_id_caching: false`, no external pillar or Winrepo remotes, and only `base` file and pillar roots. Keep those roots, `root_dir`, cache, PKI, socket, log, PID and extension modules under `$lab`. Do not reuse a service configuration. Use Salt's bundled Python (`$py`) and the installed wheel target (`$wheelTarget`), not `src`. First run the [installed loader checks](../tests/README.md).
- Record the baseline of both application files, ApplicationHost configuration, site state and protected services. Ensure no other writer is active.

## Run once per fresh fixture

From outside the checkout, set `$repo` to its absolute path. The positional argument is the private lab root, **not** the configuration file. Both `--site` and the literal `--allow` flag are required.

```powershell
$env:PYTHONPATH = $wheelTarget
$driver = Join-Path $repo 'tests/integration/isapi_lifecycle.py'
& $py $driver $lab --site SaltIISProbe --allow
if ($LASTEXITCODE -ne 0) { throw 'Inspect the lab before any further changes' }
```

For separately authorized **server-wide** ISAPI/CGI restriction testing, append `--restrictions` to that invocation instead of running twice. It tests only DENIED (`allowed=False`) entries, never an allow rule. The harness chooses nonexistent, distinct absolute DLL paths under `$lab\SaltIISProbe-<uuid>\one.dll` and `two.dll` automatically. The same run ID identifies the handler in both applications and the restriction descriptions.

Each `present` and `absent` uses installed Salt `state.single`: changing preview (`result: null`), apply (`true` with changes), unchanged preview and repeat (`true` with empty changes). The test compares bytes and write times on previews, repeats and non-target files. It checks the XML for one leading `clear`, the original local entries in order and the correct application-specific processor. Removal must leave `clear` and those original entries intact. Restriction checks read ApplicationHost XML independently.

**Cleanup:** a successful run removes only the run's handlers and optional restrictions. It deliberately leaves `clear` in both disposable files. Do not put these applications into service. On failure the test stops rather than retrying an uncertain write or restoring a whole configuration. Inspect the printed run ID, application paths, processor values and any DENIED entries before removing only confirmed leftovers. Compare protected resources with baseline, then discard the fixtures separately. Use freshly seeded files for another run.
