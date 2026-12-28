# iis_container

`get(name, container, settings)` selects a non-empty list of names. `set` takes
a mapping. Use `container_name` in the state so the Salt label stays independent.

`iis_container.test(name, container, settings)` accepts the same non-empty
mapping as `set`. It reads only the requested fields and returns `True` if
all match, `False` if any differ or the container is absent. Invalid fields
or values are errors.

```bash
salt '*' iis_container.test name=DefaultAppPool container=AppPools settings='{"queueLength":1000}'
```

```yaml
pool-queue:
  iis_container.configured:
    - container_name: DefaultAppPool
    - container: AppPools
    - settings: {queueLength: 1000}
```

Supported win_iis.container_setting subset (case-sensitive):

* `Sites`: `serverAutoStart`, `limits.maxConnections`, `limits.maxBandwidth`.
* `AppPools`: `autoStart`, `enable32BitAppOnWin64`, `managedPipelineMode`
  (Integrated/Classic), `startMode` (AlwaysRunning/OnDemand), `managedRuntimeVersion`
  (empty string, v2.0 or v4.0), `queueLength` (10–65535), `processModel.maxProcesses`,
  `processModel.loadUserProfile`, `processModel.pingingEnabled`.

Use native booleans and integers. Use 0–4294967295 for `limits.maxConnections`,
1024–4294967295 bytes per second for `limits.maxBandwidth` and 0–2147483647
for `processModel.maxProcesses`. Request filtering belongs to `iis_config`
and `iis_config_collection`, not site `limits`. No SslBindings, credentials, unlisted
properties, arbitrary paths or object creation. Existing defaults are compared
by effective value, not explicitly pinned. Prefer dedicated site/pool resources
when managing their lifecycle. Settings may trigger IIS recycling even though
this resource does not call restart.
