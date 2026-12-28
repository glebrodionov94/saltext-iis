# IIS endpoints

`iis_binding.list(site=None)` inventories HTTP(S) only. Each row has `site`,
`endpoint` and `settings.ssl_flags` (an integer, including unknown bits).
An unknown site filter is an error. For a single binding, provide `site`
and the complete `endpoint` mapping. All four fields are required:

* `protocol`: `http` or `https`.
* `ip_address`: `*` or an explicit IP address. Use bare IPv6, not brackets.
* `port`: integer from 1 to 65535. No default or string coercion.
* `host_header`: ASCII DNS name, or `''` for no host header.

Use lowercase protocols in selectors. Reads normalize native `HTTP`/`HTTPS`
and ASCII host names to lowercase and return compressed, unbracketed IPv6.
For example, IIS `[2001:0DB8::1]:8080:Web.Test` selects `2001:db8::1`,
port `8080`, host `web.test`. An equivalent spelling is not a move.

Only literal `*` denotes all addresses. Explicit `0.0.0.0` and `::` are
invalid selectors. If the IIS snapshot contains either unspecified address,
a scoped IP, wildcard DNS, a non-ASCII host or another unsupported HTTP(S)
identity, the operation fails. This includes reads, preview and removal:
unsupported does not mean absent. The snapshot spans sites, so check other
sites too. HTTP.sys uses separate registration keys; its `0.0.0.0` is not
an IIS selector. Non-HTTP protocols are outside the binding list.

The state ID is just a label. Omitted `settings.ssl_flags` preserves existing flags
and defaults to 0 on creation. An explicit integer replaces the entire mask.
Use 0 for IP:port, or include bit 1 for SNI (requires an ASCII DNS host,
not an IP literal). Other HTTPS bits disable HTTP/2 (4), OCSP stapling (8),
QUIC (16), TLS 1.3 over TCP (32) or legacy TLS (64). For example, 5 means
SNI with HTTP/2 disabled. Only use flags supported by the installed IIS
management API. These options can affect availability and TLS security;
they do not configure machine-wide protocol policy.

`iis_binding.get` returns the matching `list` row or `None` if the site or
endpoint is absent. `*` selects the all-addresses binding, not any IP.
Site and host comparisons ignore case. Ambiguous matches raise an error.

`iis_binding.test` returns `True` for an exact endpoint match. If supplied,
`settings.ssl_flags` must match the whole mask, including an explicit zero. A missing
site or endpoint returns `False`. `iis_binding.set` uses the same arguments
and safeguards as `create`. It adds a missing endpoint on an existing site
or updates the specified flags in place. It never moves another binding.
Mutations return `result`, `changes` and `comment`. `test=True` previews
changes (`result: null` if pending); a repeat succeeds with `changes: {}`.
`changes.identity` identifies the original endpoint on a move. Creation and
removal report `changes.exists`; an explicit mask change reports
`changes.settings.ssl_flags`. Each change has `old` and `new` values.

```bash
salt '*' iis_binding.test site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":"demo.example.org"}'
salt '*' iis_binding.set site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":"demo.example.org"}' test=True
salt '*' iis_binding.get site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":"demo.example.org"}'
```

```yaml
demo-web:
  iis_binding.present:
    - site: Demo
    - endpoint: {protocol: http, ip_address: '*', port: 8080, host_header: demo.example.org}
```

```bash
salt '*' iis_binding.modify site=Demo endpoint='{"protocol":"http","ip_address":"*","port":8080,"host_header":"demo.example.org"}' new_endpoint='{"protocol":"http","ip_address":"*","port":8081,"host_header":"demo.example.org"}' test=True
```

`modify` targets an existing source and requires a complete `new_endpoint`.
It reports a move as `changes.endpoint: {old: ..., new: ...}`. Moving it again
requires the new selector. No protocol switches or bulk pruning. HTTPS
changes require a dedicated port and no HTTP.sys certificate registration;
unbind first. The source port is rechecked on move and removal. Even absent
HTTPS endpoints require a clear port on removal: investigate shared or stale
registrations manually. Removing an endpoint can interrupt service. Removal
is configuration-only, not a way to delete a certificate. Do not edit IIS
concurrently. Shared IIS configuration is not supported for changes.

Compared with DSC WebSite.BindingInfo and win_iis, this does not manage
non-HTTP protocols, wildcard DNS, central certificate store (masks containing
bit 2), unknown flags or subject selection. Certificate assignment and access requirements belong
to iis_certificate and iis_ssl, respectively. Requires modern IIS and, for
all mutations, the WebAdministration provider. No service restart is issued.