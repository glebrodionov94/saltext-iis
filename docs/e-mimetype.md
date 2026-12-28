# Static content mappings

`salt '*' iis_mimetype.list` returns effective server mappings as a list of
`{extension, scope, settings: {mime_type}, meta: {view: effective}}` records, or `[]` for an empty collection. Add
`scope='{"site":"Example"}'` for the effective AppHost site collection, including inherited
mappings. Duplicate or unsupported mappings fail the read rather than returning
a partial inventory.

`iis_mimetype.get`, `test`, `set` and `remove` use a dotted `extension` key;
`get` returns the same record as `list` or null. `set` and `test` take
`settings.mime_type` without parameters. Omit it to check existence; creation
requires a type. Extensions and types compare case-insensitively. The `present` and
`absent` states default `extension` to the state ID. A changed type replaces the
existing value. Removal targets the extension even if its type has changed.

```yaml
serve-webp:
  iis_mimetype.present:
    - extension: .webp
    - scope: {site: Example}
    - settings:
        mime_type: image/webp
```

Compared with WebAdministrationDsc IisMimeTypeMapping (6fe14c3a), `scope.site`
selects an existing site location in local ApplicationHost.config; omit for server
scope. Arbitrary ConfigurationPath, remote computers, web.config, application
paths, catch-all extensions and parameterized types are not supported. At a site, server extensions
are read-only even when overridden locally: a matching type is a no-op, but
changes, removals and shadow creation fail. No MIME sniffing or role install.
Salt win_iis (e25996f4) offers generic configuration rather than this resource.

Only `configuration_scope: apphost` is accepted (the default); `{}` is not a
valid scope. `set` and `remove` return `result`, `changes` and `comment`. Changes
include `identity` (extension and canonical scope) plus old/new pairs for
`settings.mime_type` and, on creation or removal, `exists`. A pending preview
has a null result; a no-op succeeds with empty changes.

```bash
salt '*' iis_mimetype.set extension=.webp scope='{"site":"Example"}' settings='{"mime_type":"image/webp"}' test=True
```
