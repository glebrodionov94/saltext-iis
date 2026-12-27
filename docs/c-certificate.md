# Certificate assignments

`iis_certificate.list` joins supported HTTPS bindings with exact registrations
reported by `IIS:\SslBindings`. This is not an inventory of the certificate
store. Flags 0 use IP:port (`*` maps to 0.0.0.0); flags 1 use host:port
(SNI, even across addresses). The provider must report SNI host and app ID.
Unsupported flags and fallback registrations are not exact matches.

```yaml
demo-tls:
  iis_certificate.present:
    - site: Demo
    - port: 8443
    - thumbprint: "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
    - store: My
```

```bash
salt '*' iis_certificate.list site=Demo
```

First provision the certificate and the HTTPS endpoint separately. Use only a
port reserved exclusively for this site and not shared with non-IIS consumers.
Ownership checks reject other HTTP(S) bindings or registrations on that port,
including independent SNI hosts. `bind` checks dates and private key presence,
not chain trust, key ACL, EKU or DNS suitability. It adds without overwriting,
using a deterministic endpoint-specific application ID. No adoption of
IIS Manager, win_iis or other registrations. `absent` needs the same endpoint,
store and thumbprint; run **before** removing the binding or renaming the site.
Rotation requires explicit unbind/bind with a service gap. The lock and fresh
checks do not make HTTP.sys deletion atomic against external administrators.
Avoid concurrent configuration changes. Neither state installs or deletes keys.

Compared to WebSite.BindingInfo and win_iis: no certificate subject lookup,
central certificate store, flags override or shared-port mutation. Requires
WebAdministration, netsh HTTP and LocalMachine My or WebHosting. No native
mutation acceptance is implied by unit fixtures or read-only inventory tests.
