# IIS reference audit — 0.1.0.dev1

**Decision: development and isolated pilots only.** All names in the [extension inventory](api.md) load. This is not a drop-in replacement for DSC or `win_iis`. Do not automatically rewrite existing SLS files.

## Evidence and limits

- Reviewed tree [603242c](https://github.com/glebrodionov94/saltext-iis/tree/603242c44cd48cab44c444d029b5df338fc813ad). Only documentation changed after the [qualified wheel](qualification.md) was built.
- Compared the 14 WebAdministrationDsc MOF schemas including five embedded class declarations with the public contracts, validation and resource utilities. Checked implementation details where names are ambiguous, notably handler paths and application SSL scope. Each row is a declaration, not a feature or an independently executed test. Count repeated and nested fields in their own contexts, including keys, read-only properties and singleton markers.
- Parsed public Python function definitions from both pinned Salt files. Links below point to the exact upstream revisions. No head-of-branch compatibility claim. Targets are suggested migrations, **not** equivalents of every option, side effect or return structure.
- Rechecked the installed wheel hash, both Salt loaders (76 execution, 29 state), 171 unit/mapped checks and 3 transport tests on Windows. The broader live and mapped lifecycle evidence in [qualification](qualification.md) is from the original build run. No server-wide reconfiguration was required for this audit.

## Production blockers and migration priorities

1. **Site behavior:** site log overrides and custom fields cannot be replaced by global logging defaults. Default document ordering, application provider registration and application-level SSL are missing. Three authentication switches can be managed separately; Digest delegation does not enable Digest authentication.
2. **TLS and deletion:** use a dedicated port. Shared HTTPS, CCS and subject-based selection are not supported workflows. Unbind before deletion. A failure is not a rollback; verify both IIS and HTTP.sys. Extended flags depend on local capabilities.
3. **Ownership:** generic configuration is intentionally typed and restricted. No arbitrary XPath, full collection editing or general reset to inheritance. Treat explicit site and application scopes separately. Do not mix generic and resource-specific writers for one property.
4. **Intentional exclusions:** no credential writes, SpecificUser provisioning or crash action command lines. Keep secrets outside SLS output and logs. A future design must verify secret handling before broadening coverage. These exclusions should not be removed merely to increase counts.
5. **Deployment evidence:** repeat global-default changes and FastCGI processing on a dedicated host; verify the service account, upgrade, rollback and supported Windows/Salt matrix before stable release. The current wheel was exercised with a private loader path, not installed into the running service.

## DSC declaration inventory

`Mapped` means a corresponding field, state or implicit concept exists. `Limited` means a narrower scope, split resource, type restriction or changed behavior. `Gap` means there is no corresponding capability at the requested scope. None of these labels certifies identical defaults, allowed ranges or edge cases. Pool paths represent nested dictionaries, not literal dotted keyword arguments.

| Schema | Mapped | Limited | Gap | Total |
|---|---:|---:|---:|---:|
| [DSC_IisFeatureDelegation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisFeatureDelegation/DSC_IisFeatureDelegation.schema.mof) | 0 | 3 | 0 | 3 |
| [DSC_IisLogging](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisLogging/DSC_IisLogging.schema.mof) | 10 | 2 | 0 | 12 |
| [DSC_IisMimeTypeMapping](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisMimeTypeMapping/DSC_IisMimeTypeMapping.schema.mof) | 3 | 1 | 0 | 4 |
| [DSC_IisModule](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisModule/DSC_IisModule.schema.mof) | 3 | 5 | 0 | 8 |
| [DSC_SslSettings](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_SslSettings/DSC_SslSettings.schema.mof) | 0 | 3 | 0 | 3 |
| [DSC_WebAppPool](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebAppPool/DSC_WebAppPool.schema.mof) | 44 | 2 | 5 | 51 |
| [DSC_WebAppPoolDefaults](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebAppPoolDefaults/DSC_WebAppPoolDefaults.schema.mof) | 2 | 1 | 0 | 3 |
| [DSC_WebApplication](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebApplication/DSC_WebApplication.schema.mof) | 9 | 4 | 3 | 16 |
| [DSC_WebApplicationHandler](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebApplicationHandler/DSC_WebApplicationHandler.schema.mof) | 7 | 7 | 0 | 14 |
| [DSC_WebConfigProperty](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebConfigProperty/DSC_WebConfigProperty.schema.mof) | 0 | 5 | 0 | 5 |
| [DSC_WebConfigPropertyCollection](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebConfigPropertyCollection/DSC_WebConfigPropertyCollection.schema.mof) | 0 | 9 | 0 | 9 |
| [DSC_WebSite](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebSite/DSC_WebSite.schema.mof) | 11 | 13 | 16 | 40 |
| [DSC_WebSiteDefaults](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebSiteDefaults/DSC_WebSiteDefaults.schema.mof) | 6 | 0 | 0 | 6 |
| [DSC_WebVirtualDirectory](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebVirtualDirectory/DSC_WebVirtualDirectory.schema.mof) | 5 | 0 | 1 | 6 |
| **Total** | **100** | **55** | **25** | **180** |

### DSC_IisFeatureDelegation

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisFeatureDelegation/DSC_IisFeatureDelegation.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisFeatureDelegation/DSC_IisFeatureDelegation.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_IisFeatureDelegation` | `Path` | Limited | `iis_delegation` | location (AppHost only) |
| `DSC_IisFeatureDelegation` | `Filter` | Limited | `iis_delegation` | section allowlist |
| `DSC_IisFeatureDelegation` | `OverrideMode` | Limited | `iis_delegation` | Allow / Deny, effective only |

### DSC_IisLogging

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisLogging/DSC_IisLogging.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisLogging/DSC_IisLogging.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_IisLogging` | `LogPath` | Mapped | `iis_logging` | log_path |
| `DSC_IisLogging` | `LogFlags` | Limited | `iis_logging` | log_flags; supported fields only |
| `DSC_IisLogging` | `LogPeriod` | Mapped | `iis_logging` | log_period |
| `DSC_IisLogging` | `LogTruncateSize` | Mapped | `iis_logging` | log_truncate_size |
| `DSC_IisLogging` | `LoglocalTimeRollover` | Mapped | `iis_logging` | log_local_time_rollover |
| `DSC_IisLogging` | `LogFormat` | Mapped | `iis_logging` | log_format |
| `DSC_IisLogging` | `LogTargetW3C` | Mapped | `iis_logging` | log_target_w3c |
| `DSC_IisLogging` | `LogCustomFields` | Limited | `iis_logging` | log_custom_fields; supported fields only |
| `DSC_LogCustomField` | `LogFieldName` | Mapped | `iis_logging` | log_custom_fields[].log_field_name |
| `DSC_LogCustomField` | `SourceName` | Mapped | `iis_logging` | log_custom_fields[].source_name |
| `DSC_LogCustomField` | `SourceType` | Mapped | `iis_logging` | log_custom_fields[].source_type |
| `DSC_LogCustomField` | `Ensure` | Mapped | `iis_logging` | log_custom_fields[].ensure |

### DSC_IisMimeTypeMapping

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisMimeTypeMapping/DSC_IisMimeTypeMapping.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisMimeTypeMapping/DSC_IisMimeTypeMapping.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_IisMimeTypeMapping` | `ConfigurationPath` | Limited | `iis_mimetype` | server or site only |
| `DSC_IisMimeTypeMapping` | `Extension` | Mapped | `iis_mimetype` | extension |
| `DSC_IisMimeTypeMapping` | `MimeType` | Mapped | `iis_mimetype` | mime_type |
| `DSC_IisMimeTypeMapping` | `Ensure` | Mapped | `iis_mimetype` | present / absent |

### DSC_IisModule

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisModule/DSC_IisModule.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_IisModule/DSC_IisModule.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_IisModule` | `Path` | Limited | `iis_module` | path; FastCGI only, no arguments; absent retains endpoint |
| `DSC_IisModule` | `Name` | Mapped | `iis_module` | name |
| `DSC_IisModule` | `RequestPath` | Limited | `iis_module` | request_path; FastCGI only, no arguments; absent retains endpoint |
| `DSC_IisModule` | `Verb` | Limited | `iis_module` | verb; FastCGI only, no arguments; absent retains endpoint |
| `DSC_IisModule` | `SiteName` | Mapped | `iis_module` | site |
| `DSC_IisModule` | `Ensure` | Limited | `iis_module` | present / absent; FastCGI only, no arguments; absent retains endpoint |
| `DSC_IisModule` | `ModuleType` | Limited | `iis_module` | module_type; FastCGI only, no arguments; absent retains endpoint |
| `DSC_IisModule` | `EndPointSetup` | Mapped | `iis_module` | endpoint_setup (read only) |

### DSC_SslSettings

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_SslSettings/DSC_SslSettings.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_SslSettings/DSC_SslSettings.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_SslSettings` | `Name` | Limited | `iis_ssl` | site |
| `DSC_SslSettings` | `Bindings` | Limited | `iis_ssl` | bindings |
| `DSC_SslSettings` | `Ensure` | Limited | `iis_ssl` | present / absent restores inheritance |

### DSC_WebAppPool

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebAppPool/DSC_WebAppPool.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebAppPool/DSC_WebAppPool.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebAppPool` | `Name` | Mapped | `iis_apppool` | name |
| `DSC_WebAppPool` | `Ensure` | Mapped | `iis_apppool` | present / absent |
| `DSC_WebAppPool` | `State` | Mapped | `iis_apppool` | runtime_state |
| `DSC_WebAppPool` | `autoStart` | Mapped | `iis_apppool` | settings.autoStart |
| `DSC_WebAppPool` | `CLRConfigFile` | Mapped | `iis_apppool` | settings.CLRConfigFile |
| `DSC_WebAppPool` | `enable32BitAppOnWin64` | Mapped | `iis_apppool` | settings.enable32BitAppOnWin64 |
| `DSC_WebAppPool` | `enableConfigurationOverride` | Mapped | `iis_apppool` | settings.enableConfigurationOverride |
| `DSC_WebAppPool` | `managedPipelineMode` | Mapped | `iis_apppool` | settings.managedPipelineMode |
| `DSC_WebAppPool` | `managedRuntimeLoader` | Mapped | `iis_apppool` | settings.managedRuntimeLoader |
| `DSC_WebAppPool` | `managedRuntimeVersion` | Mapped | `iis_apppool` | settings.managedRuntimeVersion |
| `DSC_WebAppPool` | `passAnonymousToken` | Mapped | `iis_apppool` | settings.passAnonymousToken |
| `DSC_WebAppPool` | `startMode` | Mapped | `iis_apppool` | settings.startMode |
| `DSC_WebAppPool` | `queueLength` | Mapped | `iis_apppool` | settings.queueLength |
| `DSC_WebAppPool` | `cpuAction` | Mapped | `iis_apppool` | settings.cpu.action |
| `DSC_WebAppPool` | `cpuLimit` | Mapped | `iis_apppool` | settings.cpu.limit |
| `DSC_WebAppPool` | `cpuResetInterval` | Mapped | `iis_apppool` | settings.cpu.resetInterval |
| `DSC_WebAppPool` | `cpuSmpAffinitized` | Mapped | `iis_apppool` | settings.cpu.smpAffinitized |
| `DSC_WebAppPool` | `cpuSmpProcessorAffinityMask` | Mapped | `iis_apppool` | settings.cpu.smpProcessorAffinityMask |
| `DSC_WebAppPool` | `cpuSmpProcessorAffinityMask2` | Mapped | `iis_apppool` | settings.cpu.smpProcessorAffinityMask2 |
| `DSC_WebAppPool` | `identityType` | Limited | `iis_apppool` | settings.processModel.identityType (no SpecificUser writes) |
| `DSC_WebAppPool` | `Credential` | Gap | `iis_apppool` | excluded: credential or external command |
| `DSC_WebAppPool` | `idleTimeout` | Mapped | `iis_apppool` | settings.processModel.idleTimeout |
| `DSC_WebAppPool` | `idleTimeoutAction` | Mapped | `iis_apppool` | settings.processModel.idleTimeoutAction |
| `DSC_WebAppPool` | `loadUserProfile` | Mapped | `iis_apppool` | settings.processModel.loadUserProfile |
| `DSC_WebAppPool` | `logEventOnProcessModel` | Mapped | `iis_apppool` | settings.processModel.logEventOnProcessModel |
| `DSC_WebAppPool` | `logonType` | Mapped | `iis_apppool` | settings.processModel.logonType |
| `DSC_WebAppPool` | `manualGroupMembership` | Mapped | `iis_apppool` | settings.processModel.manualGroupMembership |
| `DSC_WebAppPool` | `maxProcesses` | Mapped | `iis_apppool` | settings.processModel.maxProcesses |
| `DSC_WebAppPool` | `pingingEnabled` | Mapped | `iis_apppool` | settings.processModel.pingingEnabled |
| `DSC_WebAppPool` | `pingInterval` | Mapped | `iis_apppool` | settings.processModel.pingInterval |
| `DSC_WebAppPool` | `pingResponseTime` | Mapped | `iis_apppool` | settings.processModel.pingResponseTime |
| `DSC_WebAppPool` | `setProfileEnvironment` | Mapped | `iis_apppool` | settings.processModel.setProfileEnvironment |
| `DSC_WebAppPool` | `shutdownTimeLimit` | Mapped | `iis_apppool` | settings.processModel.shutdownTimeLimit |
| `DSC_WebAppPool` | `startupTimeLimit` | Mapped | `iis_apppool` | settings.processModel.startupTimeLimit |
| `DSC_WebAppPool` | `orphanActionExe` | Gap | `iis_apppool` | excluded: credential or external command |
| `DSC_WebAppPool` | `orphanActionParams` | Gap | `iis_apppool` | excluded: credential or external command |
| `DSC_WebAppPool` | `orphanWorkerProcess` | Mapped | `iis_apppool` | settings.failure.orphanWorkerProcess |
| `DSC_WebAppPool` | `loadBalancerCapabilities` | Mapped | `iis_apppool` | settings.failure.loadBalancerCapabilities |
| `DSC_WebAppPool` | `rapidFailProtection` | Mapped | `iis_apppool` | settings.failure.rapidFailProtection |
| `DSC_WebAppPool` | `rapidFailProtectionInterval` | Mapped | `iis_apppool` | settings.failure.rapidFailProtectionInterval |
| `DSC_WebAppPool` | `rapidFailProtectionMaxCrashes` | Mapped | `iis_apppool` | settings.failure.rapidFailProtectionMaxCrashes |
| `DSC_WebAppPool` | `autoShutdownExe` | Gap | `iis_apppool` | excluded: credential or external command |
| `DSC_WebAppPool` | `autoShutdownParams` | Gap | `iis_apppool` | excluded: credential or external command |
| `DSC_WebAppPool` | `disallowOverlappingRotation` | Mapped | `iis_apppool` | settings.recycling.disallowOverlappingRotation |
| `DSC_WebAppPool` | `disallowRotationOnConfigChange` | Mapped | `iis_apppool` | settings.recycling.disallowRotationOnConfigChange |
| `DSC_WebAppPool` | `logEventOnRecycle` | Mapped | `iis_apppool` | settings.recycling.logEventOnRecycle |
| `DSC_WebAppPool` | `restartMemoryLimit` | Mapped | `iis_apppool` | settings.recycling.periodicRestart.memory |
| `DSC_WebAppPool` | `restartPrivateMemoryLimit` | Mapped | `iis_apppool` | settings.recycling.periodicRestart.privateMemory |
| `DSC_WebAppPool` | `restartRequestsLimit` | Mapped | `iis_apppool` | settings.recycling.periodicRestart.requests |
| `DSC_WebAppPool` | `restartTimeLimit` | Mapped | `iis_apppool` | settings.recycling.periodicRestart.time |
| `DSC_WebAppPool` | `restartSchedule` | Limited | `iis_apppool` | settings.recycling.periodicRestart.schedule (list, not DSC empty-string sentinel) |

### DSC_WebAppPoolDefaults

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebAppPoolDefaults/DSC_WebAppPoolDefaults.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebAppPoolDefaults/DSC_WebAppPoolDefaults.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebAppPoolDefaults` | `IsSingleInstance` | Mapped | `iis_apppool_defaults` | implicit singleton |
| `DSC_WebAppPoolDefaults` | `ManagedRuntimeVersion` | Mapped | `iis_apppool_defaults` | settings.managedRuntimeVersion |
| `DSC_WebAppPoolDefaults` | `IdentityType` | Limited | `iis_apppool_defaults` | settings.processModel.identityType (no SpecificUser writes) |

### DSC_WebApplication

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebApplication/DSC_WebApplication.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebApplication/DSC_WebApplication.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebApplication` | `Website` | Mapped | `iis_application` | site |
| `DSC_WebApplication` | `Name` | Mapped | `iis_application` | name |
| `DSC_WebApplication` | `WebAppPool` | Mapped | `iis_application` | application_pool |
| `DSC_WebApplication` | `PhysicalPath` | Mapped | `iis_application` | physical_path |
| `DSC_WebApplication` | `Ensure` | Mapped | `iis_application` | present / absent |
| `DSC_WebApplication` | `SslFlags` | Gap | `iis_application` | no application-scoped SSL access policy |
| `DSC_WebApplication` | `AuthenticationInfo` | Limited | `iis_application` | separate iis_config switches; see child rows |
| `DSC_WebApplication` | `PreloadEnabled` | Mapped | `iis_application` | preload_enabled |
| `DSC_WebApplication` | `ServiceAutoStartEnabled` | Mapped | `iis_application` | service_auto_start_enabled |
| `DSC_WebApplication` | `ServiceAutoStartProvider` | Mapped | `iis_application` | service_auto_start_provider |
| `DSC_WebApplication` | `ApplicationType` | Gap | `iis_application` | no provider registration |
| `DSC_WebApplication` | `EnabledProtocols` | Mapped | `iis_application` | enabled_protocols |
| `DSC_WebApplicationAuthenticationInformation` | `Anonymous` | Limited | `iis_config` | location + anonymousAuthentication.enabled |
| `DSC_WebApplicationAuthenticationInformation` | `Basic` | Limited | `iis_config` | location + basicAuthentication.enabled |
| `DSC_WebApplicationAuthenticationInformation` | `Digest` | Gap | `iis_config` | delegation is not enablement |
| `DSC_WebApplicationAuthenticationInformation` | `Windows` | Limited | `iis_config` | location + windowsAuthentication.enabled |

### DSC_WebApplicationHandler

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebApplicationHandler/DSC_WebApplicationHandler.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebApplicationHandler/DSC_WebApplicationHandler.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebApplicationHandler` | `Name` | Mapped | `iis_handler` | name |
| `DSC_WebApplicationHandler` | `Ensure` | Mapped | `iis_handler` | present / absent |
| `DSC_WebApplicationHandler` | `physicalHandlerPath` | Limited | `iis_handler` | path (request pattern) |
| `DSC_WebApplicationHandler` | `Verb` | Limited | `iis_handler` | verb; restricted syntax |
| `DSC_WebApplicationHandler` | `Path` | Limited | `iis_handler` | AppHost only, not the handler pattern |
| `DSC_WebApplicationHandler` | `Type` | Limited | `iis_handler` | type; restricted syntax |
| `DSC_WebApplicationHandler` | `Modules` | Limited | `iis_handler` | modules; restricted syntax |
| `DSC_WebApplicationHandler` | `ScriptProcessor` | Limited | `iis_handler` | script_processor; restricted syntax |
| `DSC_WebApplicationHandler` | `PreCondition` | Mapped | `iis_handler` | pre_condition |
| `DSC_WebApplicationHandler` | `RequireAccess` | Mapped | `iis_handler` | require_access |
| `DSC_WebApplicationHandler` | `ResourceType` | Mapped | `iis_handler` | resource_type |
| `DSC_WebApplicationHandler` | `AllowPathInfo` | Mapped | `iis_handler` | allow_path_info |
| `DSC_WebApplicationHandler` | `ResponseBufferLimit` | Mapped | `iis_handler` | response_buffer_limit |
| `DSC_WebApplicationHandler` | `Location` | Limited | `iis_handler` | site scope only |

### DSC_WebConfigProperty

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebConfigProperty/DSC_WebConfigProperty.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebConfigProperty/DSC_WebConfigProperty.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `Dsc_WebConfigProperty` | `WebsitePath` | Limited | `iis_config` | location, AppHost only |
| `Dsc_WebConfigProperty` | `Filter` | Limited | `iis_config` | allowlisted selection, no XPath |
| `Dsc_WebConfigProperty` | `PropertyName` | Limited | `iis_config` | attribute |
| `Dsc_WebConfigProperty` | `Ensure` | Limited | `iis_config` | value reset not implemented |
| `Dsc_WebConfigProperty` | `Value` | Limited | `iis_config` | typed bool or integer |

### DSC_WebConfigPropertyCollection

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebConfigPropertyCollection/DSC_WebConfigPropertyCollection.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebConfigPropertyCollection/DSC_WebConfigPropertyCollection.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebConfigPropertyCollection` | `WebsitePath` | Limited | `iis_config_collection` | location, AppHost only |
| `DSC_WebConfigPropertyCollection` | `Filter` | Limited | `iis_config_collection` | allowlisted selection, no XPath |
| `DSC_WebConfigPropertyCollection` | `CollectionName` | Limited | `iis_config_collection` | verbs, hiddenSegments, fileExtensions, headerLimits |
| `DSC_WebConfigPropertyCollection` | `ItemName` | Limited | `iis_config_collection` | fixed add element |
| `DSC_WebConfigPropertyCollection` | `ItemKeyName` | Limited | `iis_config_collection` | derived from collection |
| `DSC_WebConfigPropertyCollection` | `ItemKeyValue` | Limited | `iis_config_collection` | key |
| `DSC_WebConfigPropertyCollection` | `ItemPropertyName` | Limited | `iis_config_collection` | fixed by collection |
| `DSC_WebConfigPropertyCollection` | `ItemPropertyValue` | Limited | `iis_config_collection` | allowed or size_limit |
| `DSC_WebConfigPropertyCollection` | `Ensure` | Limited | `iis_config_collection` | present / absent for local entries |

### DSC_WebSite

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebSite/DSC_WebSite.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebSite/DSC_WebSite.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebSite` | `Ensure` | Mapped | `iis_site` | present / absent |
| `DSC_WebSite` | `Name` | Mapped | `iis_site` | name |
| `DSC_WebSite` | `SiteId` | Mapped | `iis_site` | site_id |
| `DSC_WebSite` | `PhysicalPath` | Mapped | `iis_site` | physical_path |
| `DSC_WebSite` | `State` | Mapped | `iis_site` | runtime_state |
| `DSC_WebSite` | `ApplicationPool` | Mapped | `iis_site` | application_pool |
| `DSC_WebSite` | `BindingInfo` | Limited | `iis_site` | initial HTTP binding; separate endpoint and certificate states |
| `DSC_WebSite` | `DefaultPage` | Gap | `iis_site` | defaultDocument.enabled is not the page list |
| `DSC_WebSite` | `EnabledProtocols` | Mapped | `iis_site` | enabled_protocols |
| `DSC_WebSite` | `ServerAutoStart` | Mapped | `iis_site` | server_auto_start |
| `DSC_WebSite` | `AuthenticationInfo` | Limited | `iis_site` | separate iis_config switches; see child rows |
| `DSC_WebSite` | `PreloadEnabled` | Mapped | `iis_site` | preload_enabled |
| `DSC_WebSite` | `ServiceAutoStartEnabled` | Mapped | `iis_site` | service_auto_start_enabled |
| `DSC_WebSite` | `ServiceAutoStartProvider` | Mapped | `iis_site` | service_auto_start_provider |
| `DSC_WebSite` | `ApplicationType` | Gap | `iis_site` | no provider registration |
| `DSC_WebSite` | `LogPath` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LogFlags` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LogPeriod` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LogTruncateSize` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LoglocalTimeRollover` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LogFormat` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LogTargetW3C` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebSite` | `LogCustomFields` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_WebBindingInformation` | `Protocol` | Limited | `iis_binding` | HTTP/HTTPS only |
| `DSC_WebBindingInformation` | `BindingInformation` | Limited | `iis_binding` | modify selector, otherwise split fields |
| `DSC_WebBindingInformation` | `IPAddress` | Limited | `iis_binding` | ip_address |
| `DSC_WebBindingInformation` | `Port` | Limited | `iis_binding` | port; dedicated for TLS |
| `DSC_WebBindingInformation` | `HostName` | Limited | `iis_binding` | host_header; ASCII DNS |
| `DSC_WebBindingInformation` | `CertificateThumbprint` | Limited | `iis_binding` | iis_certificate.thumbprint (dedicated port) |
| `DSC_WebBindingInformation` | `CertificateSubject` | Gap | `iis_binding` | no subject lookup |
| `DSC_WebBindingInformation` | `CertificateStoreName` | Limited | `iis_binding` | iis_certificate.store (My / WebHosting) |
| `DSC_WebBindingInformation` | `SslFlags` | Limited | `iis_binding` | ssl_flags; version dependent, no CCS |
| `DSC_WebAuthenticationInformation` | `Anonymous` | Limited | `iis_config` | location + anonymousAuthentication.enabled |
| `DSC_WebAuthenticationInformation` | `Basic` | Limited | `iis_config` | location + basicAuthentication.enabled |
| `DSC_WebAuthenticationInformation` | `Digest` | Gap | `iis_config` | delegation is not enablement |
| `DSC_WebAuthenticationInformation` | `Windows` | Limited | `iis_config` | location + windowsAuthentication.enabled |
| `DSC_LogCustomFieldInformation` | `LogFieldName` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_LogCustomFieldInformation` | `SourceType` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_LogCustomFieldInformation` | `SourceName` | Gap | `iis_site` | no site override; iis_logging manages defaults only |
| `DSC_LogCustomFieldInformation` | `Ensure` | Gap | `iis_site` | no site override; iis_logging manages defaults only |

### DSC_WebSiteDefaults

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebSiteDefaults/DSC_WebSiteDefaults.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebSiteDefaults/DSC_WebSiteDefaults.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebSiteDefaults` | `IsSingleInstance` | Mapped | `iis_site_defaults` | implicit singleton |
| `DSC_WebSiteDefaults` | `LogFormat` | Mapped | `iis_site_defaults` | log_format |
| `DSC_WebSiteDefaults` | `LogDirectory` | Mapped | `iis_site_defaults` | log_directory |
| `DSC_WebSiteDefaults` | `TraceLogDirectory` | Mapped | `iis_site_defaults` | trace_log_directory |
| `DSC_WebSiteDefaults` | `DefaultApplicationPool` | Mapped | `iis_site_defaults` | default_application_pool |
| `DSC_WebSiteDefaults` | `AllowSubDirConfig` | Mapped | `iis_site_defaults` | allow_sub_dir_config |

### DSC_WebVirtualDirectory

[MOF](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebVirtualDirectory/DSC_WebVirtualDirectory.schema.mof) · [Resource implementation](https://github.com/dsccommunity/WebAdministrationDsc/blob/6fe14c3a0bad8d9259c4ee66463d2148469c2d07/source/DSCResources/DSC_WebVirtualDirectory/DSC_WebVirtualDirectory.psm1)

| Class | DSC property | Status | Target family | Field or qualification |
|---|---|---|---|---|
| `DSC_WebVirtualDirectory` | `Website` | Mapped | `iis_vdir` | site |
| `DSC_WebVirtualDirectory` | `WebApplication` | Mapped | `iis_vdir` | application |
| `DSC_WebVirtualDirectory` | `Name` | Mapped | `iis_vdir` | name |
| `DSC_WebVirtualDirectory` | `PhysicalPath` | Mapped | `iis_vdir` | physical_path |
| `DSC_WebVirtualDirectory` | `Credential` | Gap | `iis_vdir` | no connect-as credentials |
| `DSC_WebVirtualDirectory` | `Ensure` | Mapped | `iis_vdir` | present / absent |

## Salt win_iis migration inventory

`_DEFAULT_APP` is `/`. For states, `name` can be a Salt label rather than a resource identity. Always check [the target guide](api.md) for selectors, required fields and defaults.

### Modules (36)

| win_iis signature | Closest target | Migration notes for family |
|---|---|---|
| [`list_sites()`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L204) | `iis_site.list` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`create_site(name, sourcepath, apppool='', hostheader='', ipaddress='*', port=80, protocol='http')`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L271) | `iis_site.set` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`modify_site(name, sourcepath=None, apppool=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L380) | `iis_site.set` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`remove_site(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L468) | `iis_site.remove` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`stop_site(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L507) | `iis_site.stop` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`start_site(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L532) | `iis_site.start` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`restart_site(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L557) | `iis_site.restart` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`list_bindings(site)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L578) | `iis_binding.list` | Separate host_header / ip_address / ssl_flags, dedicated TLS port. Modify takes an existing selector. |
| [`create_binding(site, hostheader='', ipaddress='*', port=80, protocol='http', sslflags=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L609) | `iis_binding.create` | Separate host_header / ip_address / ssl_flags, dedicated TLS port. Modify takes an existing selector. |
| [`modify_binding(site, binding, hostheader=None, ipaddress=None, port=None, sslflags=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L724) | `iis_binding.modify` | Separate host_header / ip_address / ssl_flags, dedicated TLS port. Modify takes an existing selector. |
| [`remove_binding(site, hostheader='', ipaddress='*', port=80)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L850) | `iis_binding.remove` | Separate host_header / ip_address / ssl_flags, dedicated TLS port. Modify takes an existing selector. |
| [`list_cert_bindings(site)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L909) | `iis_certificate.list` | name → thumbprint; flags belong to the endpoint. No shared-port mutation. |
| [`create_cert_binding(name, site, hostheader='', ipaddress='*', port=443, sslflags=0)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L945) | `iis_certificate.bind` | name → thumbprint; flags belong to the endpoint. No shared-port mutation. |
| [`remove_cert_binding(name, site, hostheader='', ipaddress='*', port=443)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1081) | `iis_certificate.unbind` | name → thumbprint; flags belong to the endpoint. No shared-port mutation. |
| [`list_apppools()`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1171) | `iis_apppool.list` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`create_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1236) | `iis_apppool.set` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`remove_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1280) | `iis_apppool.remove` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`stop_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1317) | `iis_apppool.stop` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`start_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1342) | `iis_apppool.start` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`restart_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1367) | `iis_apppool.restart` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`get_container_setting(name, container, settings)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1392) | `iis_container.get` | Only typed Sites and AppPools properties, no arbitrary provider path. |
| [`set_container_setting(name, container, settings)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1483) | `iis_container.set` | Only typed Sites and AppPools properties, no arbitrary provider path. |
| [`list_apps(site)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1602) | `iis_application.list` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`create_app(name, site, sourcepath, apppool=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1664) | `iis_application.set` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`remove_app(name, site)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1738) | `iis_application.remove` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`list_vdirs(site, app=_DEFAULT_APP)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1789) | `iis_vdir.list` | app → application, sourcepath → physical_path. Explicit parent application. |
| [`create_vdir(name, site, sourcepath, app=_DEFAULT_APP)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1838) | `iis_vdir.set` | app → application, sourcepath → physical_path. Explicit parent application. |
| [`remove_vdir(name, site, app=_DEFAULT_APP)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1912) | `iis_vdir.remove` | app → application, sourcepath → physical_path. Explicit parent application. |
| [`list_backups()`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L1969) | `iis_backup.list` | Manual backups only; excludes CFGHISTORY. Never overwrite. |
| [`create_backup(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2016) | `iis_backup.create` | Manual backups only; excludes CFGHISTORY. Never overwrite. |
| [`remove_backup(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2055) | `iis_backup.remove` | Manual backups only; excludes CFGHISTORY. Never overwrite. |
| [`list_worker_processes(apppool)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2091) | `iis_worker.list` | Structured inventory, optional pool filter. |
| [`get_webapp_settings(name, site, settings)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2130) | `iis_application.get` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`set_webapp_settings(name, site, settings)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2228) | `iis_application.set` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`get_webconfiguration_settings(name, settings)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2351) | `iis_config.get_many` | Typed section mapping instead of free-form filter/name/value lists. No XPath. |
| [`set_webconfiguration_settings(name, settings)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/modules/win_iis.py#L2452) | `iis_config.set_many` | Typed section mapping instead of free-form filter/name/value lists. No XPath. |

### States (15)

| win_iis signature | Closest target | Migration notes for family |
|---|---|---|
| [`deployed(name, sourcepath, apppool='', hostheader='', ipaddress='*', port=80, protocol='http')`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L33) | `iis_site.present` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`remove_site(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L101) | `iis_site.absent` | Explicit initial HTTP endpoint, separate TLS and binding states. Existing pool required when named. |
| [`create_binding(name, site, hostheader='', ipaddress='*', port=80, protocol='http', sslflags=0)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L133) | `iis_binding.present` | Separate host_header / ip_address / ssl_flags, dedicated TLS port. Modify takes an existing selector. |
| [`remove_binding(name, site, hostheader='', ipaddress='*', port=80)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L193) | `iis_binding.absent` | Separate host_header / ip_address / ssl_flags, dedicated TLS port. Modify takes an existing selector. |
| [`create_cert_binding(name, site, hostheader='', ipaddress='*', port=443, sslflags=0)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L241) | `iis_certificate.present` | name → thumbprint; flags belong to the endpoint. No shared-port mutation. |
| [`remove_cert_binding(name, site, hostheader='', ipaddress='*', port=443)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L309) | `iis_certificate.absent` | name → thumbprint; flags belong to the endpoint. No shared-port mutation. |
| [`create_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L370) | `iis_apppool.present` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`remove_apppool(name)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L408) | `iis_apppool.absent` | settings is a nested allowlist. Restart requests recycle, not worker replacement verification. |
| [`container_setting(name, container, settings=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L441) | `iis_container.configured` | Only typed Sites and AppPools properties, no arbitrary provider path. |
| [`create_app(name, site, sourcepath, apppool=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L567) | `iis_application.present` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`remove_app(name, site)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L620) | `iis_application.absent` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`create_vdir(name, site, sourcepath, app='/')`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L653) | `iis_vdir.present` | app → application, sourcepath → physical_path. Explicit parent application. |
| [`remove_vdir(name, site, app='/')`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L707) | `iis_vdir.absent` | app → application, sourcepath → physical_path. Explicit parent application. |
| [`set_app(name, site, settings=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L752) | `iis_application.present` | sourcepath → physical_path, apppool → application_pool. No userName/password. |
| [`webconfiguration_settings(name, settings=None)`](https://github.com/saltstack/salt/blob/e25996f4fcc9b9639e6f518d04921b687a4d336e/salt/states/win_iis.py#L845) | `iis_config.batch_configured` | Typed section mapping instead of free-form filter/name/value lists. No XPath. |
