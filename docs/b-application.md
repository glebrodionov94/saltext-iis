# IIS applications

Use `iis_application.list site=Lab` for non-root applications. `get`, `test`,
`set` and `remove` take `site` and `path`, e.g. `/shop` or `/shop/api`.
The state ID supplies the path unless `path` is specified. The site
module owns `/`. Creation requires `settings.physical_path` and an existing site;
prepare directories, access rights and named application pools separately.
Removal includes the application's virtual directory configuration, not files.

```bash
salt '*' iis_application.set site=Lab path=/shop settings='{"physical_path":"C:/Lab/content"}' test=True
```

```yaml
lab-shop:
  iis_application.present:
    - site: Lab
    - path: /shop
    - settings:
        physical_path: C:/Lab/content
        application_pool: DefaultAppPool
        enabled_protocols: [http]
        preload_enabled: false
        service_auto_start_enabled: false
```

Unlike WebAdministrationDsc WebApplication, omitted pool and protocol settings
are preserved or inherited. `enabled_protocols` is an ordered unique list or
comma-separated string. Set `service_auto_start_provider` to an existing provider
name, or use `service_auto_start_provider: ""` to clear the effective name even
when the site supplies a default. IIS also returns `""` when no provider is set.
Omitting the field leaves it unmanaged. Clearing the name neither unregisters the
provider nor changes `service_auto_start_enabled`; set that flag to `false`
separately to disable auto-start. Whitespace-only names and `null` are invalid.

This module does not manage ApplicationType registration, authentication, SSL
flags or arbitrary win_iis settings. Configure SSL separately. Preview describes
drift without checking that the parent, provider or pool will be available at commit.

Paths must start with `/`; the child path cannot be `/` itself. A missing
parent gives an empty list; `get` returns `null` if the resource or parent is
absent. Otherwise `list` and `get` include the full key, `settings` and
`meta.view: effective`. Reads are not local-only exports. `test` checks
existence and only the supplied settings. On creation/removal `changes`
includes `identity` and `exists: {old: ..., new: ...}`.

`test` and `set` accept the same `settings` mapping. Omit unmanaged fields;
unknown keys and null values are rejected. A mutation returns `result`,
`changes` and `comment`. With `test=True`, drift yields `result: null` and
no write. Only changed leaves appear under `changes.settings` as `old`/`new`.
A no-op returns `result: true` and `changes: {}`.
