# Certificate assignments

`iis_certificate.list` joins supported HTTPS bindings with exact registrations
reported by `IIS:\SslBindings`. This is not an inventory of the certificate
store. With SNI bit 1 set, the key is host:port across addresses; without
it the key is IP:port (`*` maps to 0.0.0.0). The provider must report SNI
host and application ID. Central-store flags, unknown bits and fallback
registrations are not exact matches. `meta.managed` reports a matching application
ID only, not a guarantee of safe removal.

`iis_certificate.get` takes `site` and the complete [endpoint](c-binding.md)
with `protocol: https`, `ip_address`, `port` and `host_header`. It returns the same metadata as `list`, or `None` if the site,
endpoint or exact registration is absent. Ambiguous matches raise an error.

Each row has `site`, `endpoint`, `settings` (`thumbprint` and `store`) and
`meta` (`managed` and the observed IIS `ssl_flags`). Only `settings` describes
the desired assignment. `list(site=...)` requires an existing site.

`iis_certificate.test` checks the exact endpoint, 40-digit hexadecimal
`settings.thumbprint` and `settings.store` (`My` by default, or `WebHosting`). The comparison
ignores case. A missing or different assignment returns `False`. A match
does not imply ownership, certificate validity or permission to unbind.
`test`, `bind` and `unbind` require `settings.thumbprint`. Both `null` and
`{}` are invalid. Use `get` to check whether an assignment exists. On an
existing assignment `bind` still requires ownership and a valid certificate.
`unbind` checks the store too. Use `test=True` for a plan. `bind` and `unbind` return
`result`, `changes`, `comment`; changes include `identity`, `exists` and
`settings` with `old`/`new` values. No change yields `changes: {}`.

```bash
salt '*' iis_certificate.test site=Demo endpoint='{"protocol":"https","ip_address":"*","port":8443,"host_header":"demo.example.org"}' settings='{"thumbprint":"ABCDEF0123456789ABCDEF0123456789ABCDEF01","store":"My"}'
salt '*' iis_certificate.get site=Demo endpoint='{"protocol":"https","ip_address":"*","port":8443,"host_header":"demo.example.org"}'
```

```yaml
demo-sni:
  iis_binding.present:
    - site: Demo
    - endpoint: {protocol: https, ip_address: '*', port: 8443, host_header: demo.example.org}
    - settings: {ssl_flags: 1}

demo-tls:
  iis_certificate.present:
    - site: Demo
    - endpoint: {protocol: https, ip_address: '*', port: 8443, host_header: demo.example.org}
    - require:
      - iis_binding: demo-sni
    - settings:
        thumbprint: "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
        store: My
```

```bash
salt '*' iis_certificate.list site=Demo
```

First provision the certificate and the HTTPS endpoint separately. Use only a
port reserved exclusively for this site and not shared with non-IIS consumers.
Ownership checks reject other HTTP(S) bindings or registrations on that port,
including independent SNI hosts. A URL reservation on the port (including a
Windows service reservation on 443), unexpected active HTTP.sys URL prefix,
shared IIS configuration, or disagreement between IIS and HTTP.sys also
blocks management. An active URL must be a single matching HTTPS root on a
started site. Sites with application-specific prefixes can therefore be
refused. Do not remove another service's reservations to bypass these checks.
A preview needs the binding already in place; it does not simulate creation
by a prior state.

`bind` translates the optional [binding flags](c-binding.md) to native
HTTP.sys options, checks netsh support and verifies the returned policy.
Policy differences block removal, even with our application ID. Change flags
only after unbinding. `bind` checks dates and private key presence,
not chain trust, key ACL, EKU or DNS suitability. It adds without overwriting,
using a deterministic endpoint-specific application ID. No adoption of
IIS Manager, win_iis or other registrations. `absent` needs the same endpoint,
store and thumbprint; run **before** removing the binding or renaming the site.
Rotation requires explicit unbind/bind with a service gap. The lock and fresh
checks do not make HTTP.sys deletion atomic against external administrators.
Avoid concurrent configuration changes. If readback fails, inspect both
IIS and `netsh http show sslcert` before retrying; no blind cleanup or
rollback is attempted. Neither state installs or deletes keys.

Compared to WebSite.BindingInfo and win_iis: no certificate subject lookup,
central certificate store, flags override or shared-port mutation. Requires
WebAdministration, netsh HTTP and LocalMachine My or WebHosting. No native
mutation acceptance is implied by unit fixtures or read-only inventory tests.
