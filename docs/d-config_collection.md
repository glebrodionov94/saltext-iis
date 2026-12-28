# iis_config_collection

`list(collection, location=None)` returns effective entries in IIS order, or `[]`.
Rows have the same fields as `get`: `key`, `local` and, where applicable,
`allowed` or `size_limit`. Masked entries are absent. An unsupported key or
ambiguous match fails the read rather than returning a partial inventory.

`get`, `test`, `set` and `remove` target one `add` element of
`system.webServer/security/requestFiltering` at [AppHost scope](d-config.md).
`collection` selects `verbs` (key = verb), `fileExtensions` (key includes dot),
`hiddenSegments` (key = segment), or `headerLimits` (key = HTTP header name,
not its contents). For `headerLimits`, `present`, `test` and `set` require
`size_limit` in bytes (integer 0–4294967295); the IIS field is
`requestLimits/headerLimits` → `sizeLimit`. Header names must begin with an
ASCII letter or digit and contain only letters, digits, hyphens or underscores. Supply a boolean `allowed` for verbs and
extensions only. ASCII keys are matched case-insensitively; existing spelling is
preserved. `get` returns `None` for absence. A parent match prevents deletion or
modification even when locally shadowed, since IIS can mark entries from the
same file as local. Matching inherited entries require no override. If an IIS
`clear` or `remove` masks a parent key, the effective entry is absent, but
`present` refuses to recreate it over the parent.

```yaml
limit-cookie-header:
  iis_config_collection.present:
    - location: Default Web Site
    - collection: headerLimits
    - key: Cookie
    - size_limit: 8192

hide-settings:
  iis_config_collection.present:
    - location: Default Web Site
    - collection: hiddenSegments
    - key: appsettings.json
```

Unlike WebConfigPropertyCollection there is no arbitrary filter, item tag,
property name, key expression, generic header value or index. Use `absent` to
remove a single local entry, not to clear a collection. Preview security changes
before applying: removing a deny rule can broaden access.
