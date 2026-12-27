# IIS application pools

`iis_apppool.list` returns dictionaries with `name`, `state`, `applications`
(site/path pairs), and effective `settings`. `get(name)` returns one such row
or `None`. `test(name, settings=None, state=None)` checks presence and only
the specified leaves. `set` creates when missing. `present` and `absent` use
the state ID as the pool name unless `pool` is given. Use exact IIS property
spelling in nested mappings; change keys are dotted paths. No inheritance reset.

```bash
salt '*' iis_apppool.get name=Web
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

## Supported settings

* Root: `autoStart`, `enable32BitAppOnWin64`, `enableConfigurationOverride`,
  `passAnonymousToken`, `queueLength` (10–65535), `managedRuntimeVersion`
  (`''`, `v2.0`, `v4.0`), `managedPipelineMode` (Integrated/Classic),
  `startMode` (OnDemand/AlwaysRunning).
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
  `schedule` (unique local times, whole minutes, `[]` clears). Durations are
  quoted `[d.]HH:MM:SS`, with whole minutes for minute-based settings.

## Boundaries

Reference: WebAdministrationDsc `6fe14c3a0bad8d9259c4ee66463d2148469c2d07`
(WebAppPool) and Salt `e25996f4fcc9b9639e6f518d04921b687a4d336e` (win_iis).
No `Credential`, user/password or writes of SpecificUser (inventory reports
only the identity type); no CLRConfigFile, managedRuntimeLoader, orphanActionExe,
orphanActionParams, autoShutdownExe or autoShutdownParams. Do not pass secrets.
Use modern IIS with the listed schema fields. The module does not manage
arbitrary IIS attributes, service installation or WAS startup.

`state` (execution) or `runtime_state` (SLS) is optional Started/Stopped, distinct from `autoStart`. Settings are
committed before runtime reconciliation; IIS itself may recycle or start a pool.
For a new pool that must not start, also set `autoStart: false`. A runtime
failure does not roll back configuration. `start` and `stop` are idempotent;
`restart` requests a recycle every time and checks IIS acceptance and Started
state, not worker replacement. `remove` refuses application references. Every
mutation accepts `test=True` and returns `changes` keyed by field with old/new.
Use exclusive administration: the extension lock cannot exclude external writers.