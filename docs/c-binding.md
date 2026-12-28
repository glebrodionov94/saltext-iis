# IIS endpoints

`iis_binding.list` inventories HTTP(S) only. Identity is `site`, `protocol`
(`http` or `https`), `ip_address` (`*` or an explicit address), numeric `port`
(default 80/443) and ASCII DNS `host_header` (default empty). Use bare IPv6
in `ip_address`, bracketed IPv6 in the `binding` selector for `modify`.
The state ID is just a label. Omitted `ssl_flags` preserves existing flags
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
`ssl_flags` must match the whole mask, including an explicit zero. A missing
site or endpoint returns `False`. `iis_binding.set` uses the same arguments
and safeguards as `create`. It adds a missing endpoint on an existing site
or updates the specified flags in place. It never moves another binding.
Use `test=True` to preview changes; a repeat returns `{"changes": {}}`.

```bash
salt '*' iis_binding.test site=Demo port=8080 host_header=demo.example.org
salt '*' iis_binding.set site=Demo port=8080 host_header=demo.example.org test=True
salt '*' iis_binding.get site=Demo port=8080 host_header=demo.example.org
```

```yaml
demo-web:
  iis_binding.present:
    - site: Demo
    - port: 8080
    - host_header: demo.example.org
```

```bash
salt '*' iis_binding.modify site=Demo binding='*:8080:demo.example.org' port=8081 test=True
```

`modify` targets an existing source, not a rename state. Moving it again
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
