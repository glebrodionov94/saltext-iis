# iis_container

`get(name, container, settings)` selects a non-empty list of names. `set` takes
a mapping. Use `container_name` in the state so the Salt label stays independent.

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

Use native booleans and integers. Limits and process counts accept unsigned
32-bit values subject to IIS validation. No SslBindings, credentials, unlisted
properties, arbitrary paths or object creation. Existing defaults are compared
by effective value, not explicitly pinned. Prefer dedicated site/pool resources
when managing their lifecycle. Settings may trigger IIS recycling even though
this resource does not call restart.
