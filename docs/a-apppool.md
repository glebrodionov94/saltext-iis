# IIS application pools

`iis_apppool.list` returns dictionaries with `name`, `state`, `applications`
(site/path pairs), `is_application_default` (server or site default), and effective
`settings`. `get(name, config_only=False)` returns one such row
or `None`. `test(name, settings=None, state=None)` checks presence and only
the specified leaves. `set` creates when missing. `present` and `absent` use
the state ID as the pool name unless `pool` is given. Use exact IIS property
spelling in nested mappings; change keys are dotted paths. No inheritance reset.

```bash
salt '*' iis_apppool.get name=Web
salt '*' iis_apppool.get name=Web config_only=True
salt '*' iis_apppool.recycle name=Web test=True
salt '*' iis_apppool.set name=Web settings='{"cpu":{"limit":50000}}' test=True
salt '*' iis_apppool.stop name=Web test=True
```

```yaml
Web pool policy:
  iis_apppool.present:
    - pool: Web
    - runtime_state: Started
    - settings:
        autoStart: true
        managedRuntimeVersion: ''
        processModel:
          identityType: ApplicationPoolIdentity
          idleTimeout: '00:20:00'
        recycling:
          periodicRestart:
            time: '1.05:00:00'
            schedule: ['01:00:00', '13:00:00']
```

## Explicit pool settings

`get(name, config_only=True)` returns the nested mapping to pass directly as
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
are omitted. So are `CLRConfigFile` and `managedRuntimeLoader` (machine-specific
code or file references) and `schedule` (a merged collection whose inheritance
cannot be represented by a list). Use regular `get` for effective settings.

## Supported settings

* Root: `autoStart`, `enable32BitAppOnWin64`, `enableConfigurationOverride`,
  `passAnonymousToken`, `queueLength` (10–65535), `managedRuntimeVersion`
  (`''`, `v2.0`, `v4.0`), `managedPipelineMode` (Integrated/Classic),
  `startMode` (OnDemand/AlwaysRunning), `CLRConfigFile` (`''` or a drive-qualified
  Windows `.config` path such as `C:\Web\runtime.config`, no UNC or environment
  variables), `managedRuntimeLoader` (DLL basename such as `webengine4.dll`).
  Use trusted local files only. The module neither deploys nor verifies files.
* `cpu`: `action` (NoAction/KillW3wp/Throttle/ThrottleUnderLoad), `limit`
  (0–100000, thousandths of a percent), `resetInterval` (0–1440 minutes),
  `smpAffinitized`, `smpProcessorAffinityMask`, `smpProcessorAffinityMask2`.
* `processModel`: `identityType` (ApplicationPoolIdentity/LocalService/
  LocalSystem/NetworkService), `idleTimeout` (0–43200 minutes),
  `idleTimeoutAction` (Terminate/Suspend), `loadUserProfile`, `logonType`
  (LogonBatch/LogonService), `manualGroupMembership`, `maxProcesses`,
  `pingingEnabled`, `setProfileEnvironment`, `pingInterval`, `pingResponseTime`,
  `shutdownTimeLimit`, `startupTimeLimit` (last four: 1–4294967 seconds),
  `logEventOnProcessModel` (list: IdleTimeout or empty).
* `failure`: `loadBalancerCapabilities` (HttpLevel/TcpLevel), `orphanWorkerProcess`,
  `rapidFailProtection`, `rapidFailProtectionInterval` (1–144000 minutes),
  `rapidFailProtectionMaxCrashes`.
* `recycling`: `disallowOverlappingRotation`, `disallowRotationOnConfigChange`,
  `logEventOnRecycle` (list of Time, Requests, Schedule, Memory, IsapiUnhealthy,
  OnDemand, ConfigChange, PrivateMemory). Under `recycling.periodicRestart`:
  `memory` and `privateMemory` (KB), `requests`, `time` (0–432000 minutes),
  `schedule` (see below). Durations are quoted `[d.]HH:MM:SS`, with whole
  minutes for minute-based settings. Both logging flags accept a list or
  comma-separated names; `[]` or `''` disables logging for that field.

## Schedule and partial updates

Specify the complete set of local recycle times as quoted `H:MM`, `HH:MM` or
`HH:MM:00` list entries. The module ignores empty entries, collapses duplicate
times and returns sorted `HH:MM:00` values. `[]`, `['']` or `''` clears the
schedule. Omitting it leaves it unmanaged. For example, changing `time` alone
does not touch the schedule, and clearing the schedule does not disable `time`.
Adding times preserves existing entries. Removing times requires clearing and
rebuilding the effective schedule, which can suppress inherited default times.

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

`state` (execution) or `runtime_state` (SLS) is optional Started/Stopped, distinct from `autoStart`. Settings are
committed before runtime reconciliation; IIS itself may recycle or start a pool.
For a new pool that must not start, also set `autoStart: false`. A runtime
failure does not roll back configuration. `start` and `stop` are idempotent;
`recycle(name, test=False)` and its compatibility name `restart(name, test=False)`
request a recycle every time. Neither starts a stopped pool. Both fail for
missing, stopped or unstable pools even in preview. For a started pool,
`test=True` returns `{"changes": {"recycle": {"old": false, "new": true}}}`
without sending a request. Apply checks IIS acceptance and Started state,
not worker replacement. `remove` refuses application references and
server/site application defaults, even without any assigned applications. It
checks references again immediately before removal. Every
mutation accepts `test=True` and returns `changes` keyed by field with old/new.
Use exclusive administration: the extension lock cannot exclude external writers.
