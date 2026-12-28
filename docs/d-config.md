# iis_config

Use `configured` for one attribute or `batch_configured` for a section → attribute → typed value mapping. `get_many` instead takes section → list of attribute names.

```yaml
browse-policy:
  iis_config.batch_configured:
    - scope: {site: Default Web Site, application: /demo}
    - settings:
        system.webServer/directoryBrowse: {enabled: false}
        system.webServer/httpProtocol: {allowKeepAlive: true}
        system.webServer/security/requestFiltering:
          requestLimits.maxAllowedContentLength: 30000000
          requestLimits.maxUrl: 4096
          requestLimits.maxQueryString: 2048
```

`get(section, attribute, scope=None)` returns `section`, `attribute`, `scope`,
`value` and `meta.view: effective`. `test` and `set` take `value` after
`attribute`. `get_many(fields, scope=None)` returns `scope`, `settings`
and `meta.view: effective`. `set_many` takes the nested values, not the
read selector. Use non-empty mappings and exact IIS names in batches.

```bash
salt '*' iis_config.get_many fields='{"system.webServer/directoryBrowse":["enabled"]}' scope='{"site":"Demo"}'
salt '*' iis_config.set section=system.webServer/directoryBrowse attribute=enabled value=False scope='{"site":"Demo"}' test=True
```

`set` and `set_many` return `result`, `changes` and `comment`. Changed plans
have `result: null` with `test=True`. A verified apply or no-op returns true.
Changes include `identity` and `value: {old, new}` for one attribute, or
`settings[section][attribute]: {old, new}` for a batch. A no-op has `{}` changes.

## AppHost scope

For config, collection and delegation, omit `scope` for ApplicationHost.config
root, or use `{configuration_scope: apphost}`. For an existing site use
`{site: Demo}`; add `application: /demo` to select an application. `/` maps
to the same AppHost location as the site. Returned scope always includes
`configuration_scope: apphost`. Empty scopes, unknown keys, `web_config`
and application paths without sites are invalid. Sites and path components
must be simple names. Spaces, dots, word characters and hyphens are supported, with no leading/trailing space or dot. Scope means **AppHost location**, not the site's physical web.config. Child web.config settings may differ. Effective matches including inherited values are left alone; a changed value writes at the selected scope and may affect children. Never use overlapping owners for one field. Preview reports drift, not write permission. Back up first; commits are not rolled back on verification failure. IIS itself may recycle affected applications.

Compared to WebConfigProperty and win_iis.webconfiguration_settings, section and attribute replace Filter/PropertyName. The three request limits above are byte counts (integer 0–4294967295, not quoted numbers or booleans). A zero limit is not a request to clear the setting. Use the exact dotted attribute name under the requestFiltering section; the child is not a delegation section. All other fields in `utils/d_config.py` `FIELDS` require native booleans: directory browsing, default document, compression, request filtering, authentication, HTTP protocol and errors. No arbitrary paths, XPath, provider expressions, collection indexes, credentials, strings or Absent/clear operation. Never pass secrets in Salt arguments. One validated batch uses one commit followed by a fresh read of all requested fields.