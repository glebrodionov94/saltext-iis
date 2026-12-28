# IIS sites

`iis_site.get site=Lab` returns `site`, `site_id`, `runtime_state`, `settings`,
`meta.view: effective` and `relations.bindings`, or `null` for a missing site.
`list` returns the same objects for all sites. Each HTTP(S) relationship is
`{endpoint: {protocol: http, ip_address: '::1', port: 18080, host_header: ''}}`.
Non-HTTP protocols are not part of this address view. There is no inferred
`initial_binding` on reads. Effective settings can include inherited values;
they are not a local configuration export.

Site relationships use the same [endpoint identity](c-binding.md) as
`iis_binding.get`: native protocol and ASCII host case are normalized and
IPv6 is compressed without brackets. Only a literal `*` means all addresses.
Explicit `0.0.0.0` or `[::]` in IIS, other unsupported HTTP(S) identities
and duplicate endpoints on one site fail the read instead of returning a
selector for a different binding.

`test` and `set` accept the same desired data; `set` also accepts `test=True`
for preview. `test` returns false for a missing site or a mismatch. An empty
`settings` checks existence without managing configuration. Unknown fields and
null settings values are rejected. `site` defaults to the state ID in `present`
and `absent`. Use an explicit site when the ID is only a label.

```yaml
local-demo:
  iis_site.present:
    - site: Lab
    - settings:
        root_application:
          physical_path: C:/Lab
          application_pool: LabPool
        application_defaults:
          preload_enabled: true
        server_auto_start: false
    - runtime_state: Stopped
    - initial_binding: {protocol: http, ip_address: 127.0.0.1, port: 18080, host_header: ''}
```

```bash
salt '*' iis_site.set site=Lab runtime_state=Stopped settings='{"root_application":{"physical_path":"C:/Lab"},"server_auto_start":false}' initial_binding='{"protocol":"http","ip_address":"127.0.0.1","port":18080,"host_header":""}' test=True
salt '*' iis_site.start site=Lab test=True
```

Prepare directories, ACLs and any named pool separately. Creation requires
`settings.root_application.physical_path` and one `initial_binding` with all
four fields: `protocol: http`, `ip_address` (unbracketed IPv6 on input),
integer `port` (1–65535), `host_header` (ASCII DNS name or `''`). `*`
exposes all interfaces. Use `*` rather than an unspecified IP. Creation checks
for duplicate IDs, overlapping HTTP addresses with the same host and port,
and HTTPS or HTTP.sys TLS registrations on the port in preview and before
commit. A native unspecified address or non-ASCII binding on that port
blocks creation, even with a different host name. WebAdministration is
required for TLS inventory. Existing bindings are not
checked or changed by `present`/`test`; manage endpoints and TLS with the binding
and certificate modules. An optional positive `site_id` is immutable after creation.

`runtime_state` on `present`, `set` and `test` corresponds to DSC State. It
accepts `Started` or `Stopped`. Omission leaves runtime unmanaged. Configuration
is applied and read back first; only a mismatched stable state triggers an action.
This is not atomic: an action failure does not roll back configuration. For new
sites, use `settings.server_auto_start: false` to prevent IIS starting the site before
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

Compared with WebAdministrationDsc WebSite and Salt win_iis: `settings.root_application`
contains `application_pool` and `physical_path`. In `settings.application_defaults`, `enabled_protocols` (ordered list or comma-separated
string), `preload_enabled`, `service_auto_start_enabled`, `service_auto_start_provider`
manage defaults, not child overrides. Register providers separately;
ApplicationType registration, DefaultPage, AuthenticationInfo, logging,
and multi-binding reconciliation are outside this module.
Omission preserves values, not an inheritance reset. No automatic pool creation.

Mutations return `result`, `changes` and `comment`. Non-empty plans include
`identity.site`, with `exists` on creation/removal, nested `settings` leaves
and `runtime_state` as applicable. Each change has `old` and `new`; restart
uses `action: restart`. Preview returns `result: null` only for planned work.
No-op calls return `result: true` and `changes: {}`. A failure during runtime
reconciliation after verified configuration raises a Salt execution error with
confirmed configuration changes in its `info`; no rollback or retry is implied.

Set `settings.application_defaults.service_auto_start_provider` to `""` to clear the provider. Omit the field to leave it untouched. This does not allow an empty application pool name.
