# IIS endpoints

`iis_binding.list` inventories HTTP(S) only. Identity is `site`, `protocol`
(`http` or `https`), `ip_address` (`*` or an explicit address), numeric `port`
(default 80/443) and ASCII DNS `host_header` (default empty). Use bare IPv6
in `ip_address`, bracketed IPv6 in the `binding` selector for `modify`.
The state ID is just a label. Explicit `ssl_flags` reconciles 0 or 1 (SNI,
requires a host); omission preserves flags and defaults to 0 at creation.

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
unbind first. Removing an endpoint can interrupt service. Configuration-only
removal does not remove a certificate. Do not edit IIS concurrently.

Compared with DSC WebSite.BindingInfo and win_iis, this does not manage
non-HTTP protocols, wildcard DNS, central certificate store, extended flags,
or subject selection. Certificate assignment and access requirements belong
to iis_certificate and iis_ssl, respectively. Requires modern IIS and, for
all mutations, the WebAdministration provider. No service restart is issued.
