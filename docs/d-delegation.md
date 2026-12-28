# iis_delegation

`list(location=None)` reads only the supported sections below, sorted by
section name. Each row includes `section` in addition to the three `get`
fields. A failed section read fails inventory instead of omitting policy.

`get` returns IIS `override_mode` (including Inherit), `effective` (Allow/Deny)
and `locked`. Like IisFeatureDelegation, `test` and `set` compare effective policy.
An inherited match is not pinned. No explicit Inherit reset or section clearing.
Supply `section` without an initial slash, and an optional [AppHost location](d-config.md)
instead of Filter and provider Path. Only sections in `d_config.FIELDS` plus
handlers, modules, staticContent, security/access, security/authorization and
security/authentication/digestAuthentication under system.webServer are supported.
No system.web/sessionState, raw paths or wildcard filters.

```yaml
browse-delegation:
  iis_delegation.configured:
    - location: Default Web Site
    - section: system.webServer/directoryBrowse
    - override_mode: Deny
```

Allow lets lower levels configure the section. Deny can invalidate existing
web.config files. Check dependent applications before changing policy. The
resource neither edits downstream files nor attempts to unlock a locked parent.
