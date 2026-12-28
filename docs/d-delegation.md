# iis_delegation

`list(scope=None)` reads only the supported sections below, sorted by
section name. Rows have the same shape as `get(section, scope=None)`. A failed section read fails inventory instead of omitting policy.

`get` returns `section`, `scope` and `settings.override_mode` (effective
Allow/Deny). `meta.view` is `effective`; `meta.override_mode` is the IIS
OverrideMode (including Inherit), and `meta.locked` reports the lock.
Neither metadata nor null settings values are writable. Like IisFeatureDelegation, `test` and `set` compare effective policy.
An inherited match is not pinned. No explicit Inherit reset or section clearing.
Supply `section` without an initial slash, and an optional [AppHost scope](d-config.md)
instead of Filter and provider Path. Only sections in `d_config.FIELDS` plus
handlers, modules, staticContent, security/access, security/authorization and
security/authentication/digestAuthentication under system.webServer are supported.
No system.web/sessionState, raw paths or wildcard filters.

```yaml
browse-delegation:
  iis_delegation.configured:
    - scope: {site: Default Web Site}
    - section: system.webServer/directoryBrowse
    - settings: {override_mode: Deny}
```

Allow lets lower levels configure the section. Deny can invalidate existing
web.config files. Check dependent applications before changing policy. The
resource neither edits downstream files nor attempts to unlock a locked parent.


`test` and `set` take `section, settings, scope=None`. `settings` must be a
mapping, not `null`. `{}` checks the policy without changing it. `set` returns `result`, `changes`, `comment`; a changed
preview has a null result. Changes include `identity`, old/new values under
`settings.override_mode`, and `origins.override_mode` when replacing an
inherited child policy. A match returns true with empty changes.

```bash
salt '*' iis_delegation.set section=system.webServer/directoryBrowse settings='{"override_mode":"Deny"}' scope='{"site":"Demo"}' test=True
```
