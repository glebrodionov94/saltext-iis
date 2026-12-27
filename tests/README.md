# Test strategy

Run these commands from outside the source tree against an isolated wheel installation. Use Salt's bundled Python and an absolute lab configuration path. The private config uses `id: iis-wheel-test`, `file_client: local`, no winrepo remotes, and paths under `LAB` for root, caches, PKI, logs, socket, extension_modules, files and pillar. Do not reuse a service config.

The mapped MWA tests require IIS. Set `SALTEXT_IIS_MAPPED=1` for the test process on Windows; otherwise these cases are skipped. They use a temporary configuration, not the live one.

```powershell
$env:SALTEXT_IIS_MAPPED = "1"
& $py -m unittest discover -s "$repo/tests/unit"
& $py "$repo/tests/functional/check_loaders.py" "$lab/conf/minion" $site "$repo/docs/api.md"
& $py -m unittest discover -s "$repo/tests/integration" -p test_transport.py
```

Check the exit code after each command. `$site` is the installed wheel target in the process-only `PYTHONPATH`. The transport probe opens IIS read-only. The following **writes IIS**; run only on a disposable authorized host. It creates a unique pool, renders an SLS and exercises preview, apply and repeat for creation and removal. If it stops early, inspect the printed pool ID and private SLS before any cleanup.

```powershell
& $py "$repo/tests/integration/sls_lifecycle.py" $lab $saltCall --allow-disposable-pool
```

| Directory | Evidence required |
| --- | --- |
| `unit/` | Validation, normalization, comparison, state returns and attempted writes with isolated fixtures. |
| `functional/` | Installed wheel discovery, public names, help and SLS rendering through Salt loaders. |
| `integration/` | Native behavior on an authorized disposable Windows IIS instance. |

For native tests, record an independent baseline. Preview must not write. Apply once, read back IIS and repeat unchanged. Require empty changes, zero writes and no unintended restarts on repeat. Introduce controlled drift and check that only the managed setting is corrected. Remove only test-owned objects. Never use live credentials or production configuration as fixtures.