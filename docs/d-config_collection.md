# iis_config_collection

`list(collection, scope=None)` returns effective entries in IIS order, or `[]`.
Rows have the same fields as `get`: `collection`, `key`, `scope`, `settings`,
`meta.view: effective` and `meta.local` (conservative ownership check).
`settings` contains `allowed` or `size_limit`, or is empty for `hiddenSegments`. Masked entries are absent. An unsupported key or
ambiguous match fails the read rather than returning a partial inventory.

`get`, `test`, `set` and `remove` target one `add` element of
`system.webServer/security/requestFiltering` at [AppHost scope](d-config.md).
`collection` selects `verbs` (key = verb), `fileExtensions` (key includes dot),
`hiddenSegments` (key = segment), or `headerLimits` (key = HTTP header name,
not its contents). For `headerLimits`, creation requires
`settings.size_limit` in bytes (integer 0–4294967295); the IIS field is
`requestLimits/headerLimits` → `sizeLimit`. Header names must begin with an
ASCII letter or digit and contain only letters, digits, hyphens or underscores. Supply a boolean `settings.allowed` for verbs and
extensions only. ASCII keys are matched case-insensitively; existing spelling is
preserved. `get` returns `None` for absence. A parent match prevents deletion or
modification even when locally shadowed, since IIS can mark entries from the
same file as local. Matching inherited entries require no override. If an IIS
`clear` or `remove` masks a parent key, the effective entry is absent, but
`present` refuses to recreate it over the parent.

```yaml
limit-cookie-header:
  iis_config_collection.present:
    - scope: {site: Default Web Site}
    - collection: headerLimits
    - key: Cookie
    - settings: {size_limit: 8192}

hide-settings:
  iis_config_collection.present:
    - scope: {site: Default Web Site}
    - collection: hiddenSegments
    - key: appsettings.json
```

`test` and `set` take `collection, key, settings=None, scope=None`. Empty
settings check existence without changing values. Only `hiddenSegments`
can be created without settings. Do not pass null values. `remove` takes
`collection, key, scope=None`. Both mutators accept `test=True` and return
`result`, `changes`, `comment`. A changed preview returns null result and
shows `identity`, `exists` on creation/removal and changed `settings` leaves
as old/new pairs on creation or update. Removal reports only identity and existence. No-op changes are empty.

```bash
salt '*' iis_config_collection.set collection=verbs key=TRACE settings='{"allowed":false}' test=True
```

Unlike WebConfigPropertyCollection there is no arbitrary filter, item tag,
property name, key expression, generic header value or index. Use `absent` to
remove a single local entry, not to clear a collection. Preview security changes
before applying: removing a deny rule can broaden access.