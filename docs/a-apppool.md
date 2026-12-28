# IIS application pools

`iis_apppool.list` returns one dictionary per pool. `get(application_pool,
config_only=False)` returns one such dictionary or `None` when absent:

```yaml
application_pool: Web
runtime_state: Started
settings: {auto_start: true, queue_length: 1000}  # excerpt
relations:
  applications: [{site: Web, path: /}]
  is_application_default: false
meta:
  view: effective
  origins: {auto_start: local, queue_length: inherited}
```

`relations.is_application_default` covers both site and server defaults.
`meta.origins` uses dotted setting paths. `local` denotes a literal pool
attribute, `inherited` a value from defaults or the schema, and `unknown`
an unresolved origin (including the merged recycle schedule). Shared or
external configuration may prevent local attribution. Effective settings
are not a writable export.

`test(application_pool, settings=None, runtime_state=None)` checks presence
and only specified leaves. `set` accepts those same arguments plus `test=False`
and creates a missing pool. `present` and `absent` use the Salt ID unless
`application_pool` is given. Use nested snake_case keys, not dotted paths
or IIS attribute names. Unknown or null leaves are errors. An empty settings
mapping manages no attributes. There is no inheritance reset.

```bash
salt '*' iis_apppool.get application_pool=Web
salt '*' iis_apppool.get application_pool=Web config_only=True
salt '*' iis_apppool.recycle application_pool=Web test=True
salt '*' iis_apppool.set application_pool=Web settings='{"cpu":{"limit":50000}}' test=True
salt '*' iis_apppool.stop application_pool=Web test=True
```

```yaml
Web pool policy:
  iis_apppool.present:
    - application_pool: Web
    - runtime_state: Started
    - settings:
        auto_start: true
        managed_runtime_version: ''
        process_model:
          identity_type: ApplicationPoolIdentity
          idle_timeout: '00:20:00'
        recycling:
          periodic_restart:
            time: '1.05:00:00'
            schedule: ['01:00:00', '13:00:00']
```

## Explicit pool settings

`get(application_pool, config_only=True)` returns the nested mapping to pass directly as
`settings` to `set` or `test`, not an inventory row. An existing pool with no
exportable settings returns `{}`; a missing pool returns `None`. The flag must
be boolean. Review the mapping before applying it to another pool, especially
built-in process identities. A partial mapping does not clone a pool.

This mode reads attributes written on the pool's own `add` element and its
children in local `applicationHost.config`. Values explicitly equal to defaults
are included. Inherited values, runtime state and references are not. Shared
configuration, `configSource` and ambiguous local ownership fail rather than
fall back to effective values. Use exclusive administration during the read.

Only supported literal attributes that pass `set` validation are returned.
Unsupported encodings or ranges, SpecificUser, credentials and external commands
are omitted. So are `clr_config_file` and `managed_runtime_loader` (machine-specific
code or file references) and `schedule` (a merged collection whose inheritance
cannot be represented by a list). Use regular `get` for effective settings.

## Supported settings

* Root: `auto_start`, `enable_32bit_app_on_win64`, `enable_configuration_override`,
  `pass_anonymous_token`, `queue_length` (10–65535), `managed_runtime_version`
  (`''`, `v2.0`, `v4.0`), `managed_pipeline_mode` (Integrated/Classic),
  `start_mode` (OnDemand/AlwaysRunning), `clr_config_file` (`''` or a drive-qualified
  Windows `.config` path such as `C:\Web\runtime.config`, no UNC or environment
  variables), `managed_runtime_loader` (DLL basename such as `webengine4.dll`).
  Use trusted local files only. The module neither deploys nor verifies files.
* `cpu`: `action` (NoAction/KillW3wp/Throttle/ThrottleUnderLoad), `limit`
  (0–100000, thousandths of a percent), `reset_interval` (0–1440 minutes),
  `smp_affinitized`, `smp_processor_affinity_mask`, `smp_processor_affinity_mask_2`.
* `process_model`: `identity_type` (ApplicationPoolIdentity/LocalService/
  LocalSystem/NetworkService), `idle_timeout` (0–43200 minutes),
  `idle_timeout_action` (Terminate/Suspend), `load_user_profile`, `logon_type`
  (LogonBatch/LogonService), `manual_group_membership`, `max_processes`,
  `pinging_enabled`, `set_profile_environment`, `ping_interval`, `ping_response_time`,
  `shutdown_time_limit`, `startup_time_limit` (last four: 1–4294967 seconds),
  `log_event_on_process_model` (list: IdleTimeout or empty).
* `failure`: `load_balancer_capabilities` (HttpLevel/TcpLevel), `orphan_worker_process`,
  `rapid_fail_protection`, `rapid_fail_protection_interval` (1–144000 minutes),
  `rapid_fail_protection_max_crashes`.
* `recycling`: `disallow_overlapping_rotation`, `disallow_rotation_on_config_change`,
  `log_event_on_recycle` (list of Time, Requests, Schedule, Memory, IsapiUnhealthy,
  OnDemand, ConfigChange, PrivateMemory). Under `recycling.periodic_restart`:
  `memory` and `private_memory` (KB), `requests`, `time` (0–432000 minutes),
  `schedule` (see below). Durations are quoted `[d.]HH:MM:SS`, with whole
  minutes for minute-based settings. Both logging flags accept a list or
  comma-separated names; `[]` or `''` disables logging for that field.

## Schedule and partial updates

Specify the complete set of local recycle times as quoted `H:MM`, `HH:MM` or
`HH:MM:00` list entries. The module collapses duplicate times and returns sorted
`HH:MM:00` values. Only `[]` clears the schedule. Empty strings, including
empty entries in a list, are invalid. Omitting it leaves it unmanaged. For example, changing `time` alone
does not touch the schedule, and clearing the schedule does not disable `time`.
Adding times preserves existing entries. Removing times requires clearing and
rebuilding the effective schedule, which can suppress inherited default times.
A rebuild or a schedule supplied at creation is flagged in preview and apply
under `changes.inheritance` with the dotted schedule path and the value
`may_suppress_inherited_times`.

On updates the writer checks all requested leaves against the original snapshot,
changes only differing leaves and verifies the requested subset. Missing schema
attributes are omitted from inventory, not treated as empty or zero. Requesting
an unavailable field on an existing pool fails. A creation preview cannot
prove schema support; IIS validates actual creation before commit.

## Boundaries

Reference: WebAdministrationDsc `6fe14c3a0bad8d9259c4ee66463d2148469c2d07`
(WebAppPool) and Salt `e25996f4fcc9b9639e6f518d04921b687a4d336e` (win_iis).
No `Credential`, user/password or writes of SpecificUser (inventory reports
only the identity type); no orphanActionExe, orphanActionParams, autoShutdownExe
or autoShutdownParams (external commands and arguments). Do not pass secrets.
Use modern IIS with the listed schema fields. The module does not manage
arbitrary IIS attributes, service installation or WAS startup.

`runtime_state` is optional Started/Stopped, distinct from `auto_start`. Settings are
committed before runtime reconciliation; IIS itself may recycle or start a pool.
For a new pool that must not start, also set `auto_start: false`. A runtime
failure does not roll back configuration. `start` and `stop` are idempotent;
`recycle(application_pool, test=False)` and `restart(application_pool, test=False)`
request a recycle every time. Neither starts a stopped pool. Both fail for
missing, stopped or unstable pools even in preview. For a started pool,
`test=True` reports `changes: {identity: {application_pool: Web}, action: recycle}`
without sending a request. Apply checks IIS acceptance and Started state,
not worker replacement. `remove` refuses application references and
server/site application defaults, even without any assigned applications. It
checks references again immediately before removal. Every
mutation accepts `test=True` and returns `result`, `changes` and `comment`.
A changing preview has `result: null`. A successful apply or unchanged preview
has `result: true`. No drift means `changes: {}`. Otherwise `changes.identity`
identifies the pool, `exists` tracks creation/removal and `runtime_state` tracks
lifecycle changes. `changes.settings` mirrors the nested input, with `{old, new}`
at changed leaves. `changes.origins` records known inherited-to-local transitions
by dotted path. If runtime reconciliation fails after configuration verification,
execution raises an error with the confirmed configuration changes in its info.
The state reports those changes with `result: false`; no retry is attempted.
Use exclusive administration: the extension lock cannot exclude external writers.
