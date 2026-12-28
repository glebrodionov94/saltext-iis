# IIS application pool defaults

`iis_apppool_defaults.get` returns `{settings: {...}, meta: {view: effective}}` for the server singleton.
`test(settings)` and `set(settings, test=False)` require a nonempty subset of
[pool settings](a-apppool.md). The state ID is a label, not a pool selector.
Changes can affect all inheriting pools, including existing pools; there is no
explicit restart, per-pool override reset, or credential management.

```bash
salt '*' iis_apppool_defaults.get
salt '*' iis_apppool_defaults.set settings='{"managed_runtime_version":"v4.0"}' test=True
```

```yaml
Server pool policy:
  iis_apppool_defaults.configured:
    - settings:
        managed_runtime_version: v4.0
        process_model:
          identity_type: ApplicationPoolIdentity
```

Compared with WebAdministrationDsc WebAppPoolDefaults at
`6fe14c3a0bad8d9259c4ee66463d2148469c2d07`, `IsSingleInstance=Yes` is implicit;
`ManagedRuntimeVersion` and `IdentityType` map to the fields above. An explicit
empty runtime string requests no managed code, not omission. Additional safe
pool fields use the same schema as named pools. No `runtime_state` or `application_pool` setting.

For example, `recycling: {periodic_restart: {schedule: ['01:30', '13:30']}}`
sets the default local recycle times without changing the interval. Use `[]`
to clear the schedule; omit it to leave it untouched. Matching requested
fields are checked again before writing any other default.

`set` returns `result`, `changes` and `comment`. Changed leaves appear in
`changes.settings` as `{old, new}` pairs. The singleton has no selector.
An unchanged preview returns `result: true` and `changes: {}`. A changing
preview returns `result: null` and does not commit anything. Unknown paths,
null leaves, credentials and legacy IIS attribute names are rejected.
