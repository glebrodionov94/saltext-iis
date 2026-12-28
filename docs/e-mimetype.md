# Static content mappings

`salt '*' iis_mimetype.list` returns effective server mappings as a list of
`{extension, mime_type}` records, or `[]` for an empty collection. Add
`site=Example` for the effective AppHost site collection, including inherited
mappings. Duplicate or unsupported mappings fail the read rather than returning
a partial inventory.

`iis_mimetype.get`, `test`, `set` and `remove` use a dotted `extension` key;
`set` and `test` take a bare `mime_type` without parameters. The `present` and
`absent` states default `extension` to the state ID. A changed type replaces the
existing value. Removal targets the extension even if its type has changed.

```yaml
serve-webp:
  iis_mimetype.present:
    - extension: .webp
    - mime_type: image/webp
    - site: Example
```

Compared with WebAdministrationDsc IisMimeTypeMapping (6fe14c3a), `site`
selects an existing site location in local ApplicationHost.config; omit for server
scope. Arbitrary ConfigurationPath, remote computers, web.config, application
paths, catch-all extensions and parameterized types are not supported. At a site, server extensions
are read-only even when overridden locally: a matching type is a no-op, but
changes, removals and shadow creation fail. No MIME sniffing or role install.
Salt win_iis (e25996f4) offers generic configuration rather than this resource.
