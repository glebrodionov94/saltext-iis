# IIS virtual directories

`iis_vdir.list site=Lab application=/shop` returns non-root directories for
one application. `get`, `test`, `set` and `remove` take `site`, `application`
and `path`. Specify `application: /` for the root application. A path is relative to that application;
do not include the application prefix. State IDs supply the path unless `path`
is specified. The site or application module owns its root directory.

```bash
salt '*' iis_vdir.set site=Lab application=/shop path=/assets settings='{"physical_path":"C:/Lab/assets"}' test=True
```

```yaml
lab-assets:
  iis_vdir.present:
    - site: Lab
    - application: /shop
    - path: /assets
    - settings:
        physical_path: C:/Lab/assets
        allow_sub_dir_config: false
```

Creation requires the parent and `settings.physical_path`; preview does not provision
or check prerequisites. Paths can be nested. Removal only changes IIS metadata.
`allow_sub_dir_config` is an optional IIS boolean beyond WebAdministrationDsc
WebVirtualDirectory. DSC Credential is deliberately unsupported: no account or
password is read, returned or set. Existing credentials remain untouched;
review credentials and ACLs before pointing a mapping to another share.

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
