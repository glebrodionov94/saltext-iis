# IIS virtual directories

`iis_vdir.list site=Lab application=/shop` returns non-root directories for
one application. `get`, `test`, `set` and `remove` take `site`, `name` and an
optional `application` (default `/`). A path is relative to that application;
do not include the application prefix. State IDs supply the path unless `vdir`
is specified. The site or application module owns its root directory.

```bash
salt '*' iis_vdir.set site=Lab application=/shop name=/assets physical_path=C:/Lab/assets test=True
```

```yaml
lab-assets:
  iis_vdir.present:
    - site: Lab
    - application: /shop
    - vdir: /assets
    - physical_path: C:/Lab/assets
    - allow_sub_dir_config: false
```

Creation requires the parent and `physical_path`; preview does not provision
or check prerequisites. Paths can be nested. Removal only changes IIS metadata.
`allow_sub_dir_config` is an optional IIS boolean beyond WebAdministrationDsc
WebVirtualDirectory. DSC Credential is deliberately unsupported: no account or
password is read, returned or set. Existing credentials remain untouched;
review credentials and ACLs before pointing a mapping to another share.
