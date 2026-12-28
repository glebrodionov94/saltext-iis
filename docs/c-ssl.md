# Site SSL access policy

`iis_ssl` owns only `system.webServer/security/access` at the site location
in applicationHost.config, not endpoint `ssl_flags`, certificates, TLS protocol
versions, child applications or web.config. `get` reports the explicit section
or null, **not** effective settings. `test` compares a complete local flag set
without ordering or case sensitivity.

`salt '*' iis_ssl.list` returns one `{site, bindings}` record per explicit
site override. Inherited sites are omitted; `bindings: []` means an explicit
zero, not inheritance. No overrides returns `[]`.

```yaml
demo-require-client-cert:
  iis_ssl.present:
    - site: Demo
    - bindings: [Ssl, SslNegotiateCert, SslRequireCert]
```

```bash
salt '*' iis_ssl.set site=Demo bindings='[Ssl,Ssl128]' test=True
```

DSC SslSettings maps Name to `site`, Bindings to `bindings` and Ensure to the
state function. Require `Ssl` explicitly for nonempty lists and both `Ssl` and
`SslNegotiateCert` for `SslRequireCert`. An empty list (or `['']`) sets zero
and may relax inherited policy. Unlike DSC's empty-string reset, `remove` or
`absent` restores inheritance. Neither operation creates an HTTPS endpoint.
Confirm the resulting policy and client trust before changing access.
