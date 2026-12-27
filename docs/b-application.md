# IIS applications

Use `iis_application.list site=Lab` for non-root applications. `get`, `test`,
`set` and `remove` take `site` and `name`, e.g. `/shop` or `shop/api`.
The state ID supplies the path unless `application` is specified. The site
module owns `/`. Creation requires `physical_path` and an existing site;
prepare directories, access rights and named application pools separately.
Removal includes the application's virtual directory configuration, not files.

```bash
salt '*' iis_application.set site=Lab name=/shop physical_path=C:/Lab/content test=True
```

```yaml
lab-shop:
  iis_application.present:
    - site: Lab
    - application: /shop
    - physical_path: C:/Lab/content
    - application_pool: DefaultAppPool
    - enabled_protocols: [http]
    - preload_enabled: false
    - service_auto_start_enabled: false
```

Unlike WebAdministrationDsc WebApplication, omitted pool and protocol settings
are preserved or inherited. `enabled_protocols` is an ordered unique list or
comma-separated string. `service_auto_start_provider` names an existing registration;
no ApplicationType registration, authentication, SSL flags or arbitrary win_iis
settings here. Configure SSL separately. Preview describes drift without checking
that the parent, provider or pool will be available at commit.
