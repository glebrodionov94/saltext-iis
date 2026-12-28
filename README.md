# saltext-iis

Salt execution modules and declarative states for Microsoft Internet Information Services on Windows. The extension runs on the IIS server. It uses Windows PowerShell and Microsoft.Web.Administration directly; neither DSC nor Salt's `win_iis` is called.

**Version 0.7 — breaking API.** Read the [migration guide](docs/migration-07.md) before upgrading. The [API index](docs/api.md) lists 103 execution functions and 31 states. Function availability does not imply full parameter compatibility with DSC or `win_iis`. Review the resource-specific limitations before deploying.

## Requirements

- A 64-bit Windows Salt environment on an IIS server. The development lab uses Windows Server 2019, IIS 10, Windows PowerShell 5.1 and Salt 3008.2.
- The local IIS management API and privileges to read or change the targeted objects. Install the WebAdministration PowerShell module for SSL binding inventory and backups. Certificate operations also use HTTP.sys and the local machine certificate store.
- Use the Python environment that runs Salt. Installing a wheel into a separate system Python does not register it with the minion. Test in an isolated configuration before any service deployment.

## Build and inspect

Build from a reviewed checkout using a Python build environment. Install the resulting wheel only in a disposable Salt test environment first. Salt must already be present.

```powershell
python -m pip wheel --no-deps . --wheel-dir dist
```

Once loaded, check discovery and inspect the target before writing:

```powershell
salt-call --local sys.list_functions 'iis_*'
salt-call --local sys.list_state_functions 'iis_*'
salt-call --local iis_apppool.list
salt-call --local sys.state_doc iis_apppool.present
```

`--local` changes file sourcing, not the Windows machine being managed. Use a private `-c` directory in labs. See the [verification guide](tests/README.md).

## Example: manage one pool setting

```yaml
web-pool-policy:
  iis_apppool.present:
    - application_pool: WebPool
    - settings:
        queue_length: 1500
```

For `web_pool.sls`, first run `salt-call --local state.apply web_pool test=True`. Inspect `changes` before applying without test mode. A changed state returns `result: null` during preview. A matching state returns `result: true` and empty `changes`. The execution equivalent is `salt-call --local iis_apppool.set application_pool=WebPool 'settings={queue_length: 1500}' test=True`. Execution `.test` compares a desired configuration; the `test=True` argument previews a mutating operation.

## ISAPI publications

[ISAPI/CGI restrictions](docs/isapi-cgi.md) are server-wide, keyed by executable path. [Handler mappings](docs/e-handler.md) select which application processes a request. Configuring a handler does not authorize or install the binary. See the [migration example](docs/isapi-migration.md) and [isolated lab guide](docs/isapi-lab.md).

## Operational boundaries

- Use one owner per setting. Do not mix generic property management with a specialized state for the same key. Site creation needs an explicit initial HTTP binding. Manage later endpoints, certificate associations and SSL access requirements separately.
- Omitted settings are not a request to reset inheritance. Review each resource's scope. Some IIS writes can cause IIS to recycle processes even without a manual restart.
- Do not pass credentials or private keys. Restrict Salt publishing rights: handlers, modules and configuration changes are privileged. Read [SECURITY.md](SECURITY.md).
- A preview is not a reservation. Serialize other administration separately. On failure inspect IIS before retrying; multiple writes and runtime actions are not transactional.

## Project guide

[Architecture](docs/architecture.md) · [Resource index](docs/api.md) · [Roadmap](docs/roadmap.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

Behavioral references: [WebAdministrationDsc](https://github.com/dsccommunity/WebAdministrationDsc/tree/6fe14c3a0bad8d9259c4ee66463d2148469c2d07), Salt [execution](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py) and [states](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py).

[Apache License, Version 2.0](LICENSE) · [NOTICE](NOTICE)