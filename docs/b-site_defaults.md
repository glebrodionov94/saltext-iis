# Site defaults

`iis_site_defaults.get`, `test`, `set` and `configured` address a singleton.
Like WebAdministrationDsc WebSiteDefaults, the fields are `log_format` (W3C,
IIS, NCSA, Custom), `log_directory`, `trace_log_directory`,
`default_application_pool` (existing pool), `allow_sub_dir_config` (boolean,
not a string). No IsSingleInstance argument. Omitted values remain untouched;
there is no inheritance reset or custom logger registration. Inheriting sites
may change behavior immediately. The state ID is a label, not a site selector.

```bash
salt '*' iis_site_defaults.set log_format=W3C test=True
```

```yaml
server-site-defaults:
  iis_site_defaults.configured:
    - log_format: W3C
    - log_directory: C:/logs
    - trace_log_directory: C:/trace
    - allow_sub_dir_config: true
    - default_application_pool: DefaultAppPool
```
