# Site SSL access policy

`iis_ssl` owns only `system.webServer/security/access` at the site location
in applicationHost.config, not endpoint `ssl_flags`, certificates, TLS protocol
versions, child applications or web.config. `get` reports the explicit section
or null when inherited or the site is missing, **not** effective settings. `test` compares a complete local flag set
without ordering or case sensitivity.

`salt '*' iis_ssl.list` returns one `{site, settings, meta}` record per explicit
site override. Inherited sites are omitted; `settings: {access_flags: []}` means an explicit
zero, not inheritance. No overrides returns `[]`. `meta.view` is `local`.
`test` and `set` require a settings mapping, not `null`. `settings: {}`
checks for a local override without creating or changing one. `set` and `remove` return `result`, `changes`, `comment`. A pending
preview has `result: null`; a no-op succeeds with `changes: {}`. Changed
flags appear at `changes.settings.access_flags`. Creating or removing an
override also reports `changes.exists` and `changes.origins.access_flags`
with `old` and `new` values, even if effective values are identical.

```yaml
demo-require-client-cert:
  iis_ssl.present:
    - site: Demo
    - settings:
        access_flags: [Ssl, SslNegotiateCert, SslRequireCert]
```

```bash
salt '*' iis_ssl.set site=Demo settings='{"access_flags":["Ssl","Ssl128"]}' test=True
```

DSC SslSettings maps Name to `site`, Bindings to `settings.access_flags` and Ensure to the
state function. Require `Ssl` explicitly for nonempty lists and both `Ssl` and
`SslNegotiateCert` for `SslRequireCert`. Only an empty list sets zero
and may relax inherited policy. Unlike DSC's empty-string reset, `remove` or
`absent` restores inheritance. Neither operation creates an HTTPS endpoint.
Confirm the resulting policy and client trust before changing access.
