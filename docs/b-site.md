# IIS sites

`iis_site.get name=Lab` returns the root path, application pool, site ID,
server auto-start, runtime state, application defaults and endpoint summaries.
`list` inventories all sites. `test` checks existence and supplied settings.
The state ID defaults to the site name; `site` overrides it.

```yaml
local-demo:
  iis_site.present:
    - site: Lab
    - physical_path: C:/Lab
    - server_auto_start: false
    - runtime_state: Stopped
    - binding: {ip: 127.0.0.1, port: 18080}
```

```bash
salt '*' iis_site.set name=Lab runtime_state=Stopped physical_path=C:/Lab server_auto_start=False binding='{"ip":"127.0.0.1","port":18080}' test=True
salt '*' iis_site.start name=Lab test=True
```

Prepare directories, ACLs and any named pool separately. Creation requires one
explicit HTTP `binding` with `ip`, numeric `port`, optional DNS `host`; `*`
exposes all interfaces. Use `*` rather than an unspecified IP. Creation checks
for duplicate IDs, overlapping HTTP addresses with the same host and port,
and HTTPS or HTTP.sys TLS registrations on the port in preview and before
commit. WebAdministration is required for TLS inventory. Existing bindings are not
checked or changed by `present`/`test`; manage endpoints and TLS with the binding
and certificate modules. An optional positive `site_id` is immutable after creation.

`runtime_state` on `present`, `set` and `test` corresponds to DSC State. It
accepts `Started` or `Stopped`. Omission leaves runtime unmanaged. Configuration
is applied and read back first; only a mismatched stable state triggers an action.
This is not atomic: an action failure does not roll back configuration. For new
sites, use `server_auto_start: false` to prevent IIS starting the site before
runtime reconciliation. `start`, `stop` and `restart` remain explicit operations.
Restart requires Started; failure after stop can leave the site down.

Removal deletes child configuration, not disk content. Unbind certificates first.
Removal refuses shared HTTPS ports, unsupported SSL flags or TLS registrations
on an HTTPS port. The write rechecks site ID, binding inventory, application
and virtual directory mappings and certificate safety. Preview is not a reservation;
external IIS editors do not participate in the Salt lock.

For sites, applications, virtual directories and log directories, use an absolute
Windows path, a trusted UNC file share or a leading environment variable such as
`%SystemDrive%/inetpub`. Device names, IPC paths, dot segments, trailing spaces
or dots and embedded variables are rejected. Validation is lexical; verify the
expanded path, junctions, credentials and ACLs separately.

Compared with WebAdministrationDsc WebSite and Salt win_iis: `application_pool`
targets the root application; `enabled_protocols` (ordered list or comma-separated
string), `preload_enabled`, `service_auto_start_enabled`, `service_auto_start_provider`
manage site application defaults, not child overrides. Register providers separately;
ApplicationType registration, DefaultPage, AuthenticationInfo, logging,
and multi-binding reconciliation are outside this module.
Omission preserves values, not an inheritance reset. No automatic pool creation.