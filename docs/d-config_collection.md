# iis_config_collection

`get`, `test`, `set` and `remove` target one `add` element of
`system.webServer/security/requestFiltering` at [AppHost scope](d-config.md).
`collection` selects `verbs` (key = verb), `fileExtensions` (key includes dot),
or `hiddenSegments` (key = segment). Supply a boolean `allowed` for verbs and
extensions only. ASCII keys are matched case-insensitively; existing spelling is
preserved. `get` returns `None` for absence. A parent match prevents deletion or
modification even when locally shadowed, since IIS can mark entries from the
same file as local. Matching inherited entries require no override.

```yaml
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
