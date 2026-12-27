# IIS application pool defaults

`iis_apppool_defaults.get` returns a settings mapping for the server singleton.
`test(settings)` and `set(settings, test=False)` require a nonempty subset of
[pool settings](a-apppool.md). The state ID is a label, not a pool selector.
Changes can affect all inheriting pools, including existing pools; there is no
explicit restart, per-pool override reset, or credential management.

```bash
salt '*' iis_apppool_defaults.get
salt '*' iis_apppool_defaults.set settings='{"managedRuntimeVersion":"v4.0"}' test=True
```

```yaml
Server pool policy:
  iis_apppool_defaults.configured:
    - settings:
        managedRuntimeVersion: v4.0
        processModel:
          identityType: ApplicationPoolIdentity
```

Compared with WebAdministrationDsc WebAppPoolDefaults at
`6fe14c3a0bad8d9259c4ee66463d2148469c2d07`, `IsSingleInstance=Yes` is implicit;
`ManagedRuntimeVersion` and `IdentityType` map to the fields above. An explicit
empty runtime string requests no managed code, not omission. Additional safe
pool fields use the same schema as named pools. No `state` or `name` setting.

For example, `recycling: {periodicRestart: {schedule: ['01:30', '13:30']}}`
sets the default local recycle times without changing the interval. Use `[]`
to clear the schedule; omit it to leave it untouched. Matching requested
fields are checked again before writing any other default.
