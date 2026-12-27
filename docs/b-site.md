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
    - binding: {ip: 127.0.0.1, port: 18080}
```

```bash
salt '*' iis_site.set name=Lab physical_path=C:/Lab server_auto_start=False binding='{"ip":"127.0.0.1","port":18080}' test=True
salt '*' iis_site.start name=Lab test=True
```

Prepare directories, ACLs and any named pool separately. Creation requires one
explicit HTTP `binding` with `ip`, numeric `port`, optional DNS `host`; `*`
exposes all interfaces. No implicit wildcard or port. Existing bindings are not
checked or changed by `present`/`test`; manage endpoints and TLS with the binding
and certificate modules. An optional positive `site_id` is immutable after creation.
IIS can start newly created sites automatically unless `server_auto_start: false`.
`start`, `stop` and `restart` are explicit operations, not part of reconciliation.
Restart requires Started; failure after stop can leave the site down. Removal
also removes child configuration, not disk content. Preview is not a reservation;
IIS may reject changes for conflicts, missing dependencies or permissions.

Compared with WebAdministrationDsc WebSite and Salt win_iis: `application_pool`
targets the root application; `enabled_protocols` (ordered list or comma-separated
string), `preload_enabled`, `service_auto_start_enabled`, `service_auto_start_provider`
manage site application defaults, not child overrides. Register providers separately;
ApplicationType registration, DefaultPage, AuthenticationInfo, logging, runtime
State in present, and multi-binding reconciliation are outside this module.
Omission preserves values, not an inheritance reset. No automatic pool creation.
