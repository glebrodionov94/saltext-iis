# IIS server diagnostics

`iis_server` reads the local Windows server. These calls do not change IIS configuration or start or stop services.

```powershell
salt-call --local iis_server.version --out=yaml
salt-call --local iis_server.info --out=yaml
salt-call --local iis_server.features --out=yaml
salt-call --local iis_server.inventory --out=yaml
```

- `version()` returns the IIS major and minor version as a string, for example `"10.0"`. It reads `MajorVersion` and `MinorVersion` from `HKLM\SOFTWARE\Microsoft\InetStp`, not the Windows build number.
- `info()` returns `version`, `site_count` and `application_pool_count`. Counts include stopped objects. They do not measure traffic or health. This call does not enumerate Windows features.
- `features()` returns a sorted list of dictionaries such as `{"name": "IIS-CGI"}`. It uses local DISM (`Get-WindowsOptionalFeature -Online`) with elevated permissions, not WinRM. Only `IIS-*` features in the `Enabled` state qualify. Pending changes, `WAS-*` dependencies and third-party modules are outside this list. An empty list means no matching enabled features; a failed provider raises `CommandExecutionError`.
- `inventory(include=None)` returns the selected inventory sections. See [Inventory](inventory.md) for supported selectors, defaults and output fields.
