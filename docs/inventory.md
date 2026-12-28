# IIS server inventory

`iis_server.inventory(include=None)` returns a dictionary of summary lists.
It opens one local Microsoft.Web.Administration `ServerManager` in one
PowerShell request. It does not run other Salt functions, query each object
separately, commit configuration, or start a stopped pool. Runtime state and
worker PIDs can change while the collections are read; this is not a transaction.

```powershell
salt-call --local iis_server.inventory --out=yaml
salt-call --local iis_server.inventory include='[sites, applications, virtual_directories]' --out=yaml
salt-call --local iis_server.inventory include='[workers]' --out=yaml
```

Omit `include` for all seven sections. Otherwise supply a non-empty list of
unique, exact, lowercase keys from the table. A string, duplicate or unknown
key raises `SaltInvocationError` before IIS is contacted. Only selected keys
are returned, in table order. An empty collection is `[]`. Selecting children
still traverses their parents but does not add parent sections to the result.

| Section | Summary fields, in order | Meaning |
| --- | --- | --- |
| `sites` | `site`, `site_id`, `runtime_state`, `settings.server_auto_start`, `settings.root_application.application_pool` | Numeric IIS ID, runtime state, automatic startup flag and the pool of the `/` application, not the site default. The pool is null if there is no root application. |
| `apppools` | `application_pool`, `runtime_state`, `settings.auto_start` | Pool name, runtime state and automatic startup flag. |
| `applications` | `site`, `path`, `settings.application_pool` | Site name, application path including `/`, and effective pool name. |
| `virtual_directories` | `site`, `application`, `path`, `settings.physical_path` | Site name, application path, directory path relative to the application (including `/`), and normalized Windows path. |
| `bindings` | `site`, `endpoint` | HTTP(S): protocol, ip_address, port and host_header. Other protocols have `meta` with supported=false, protocol and information instead. |
| `workers` | `pid`, `application_pool` | Numeric worker PID and owning pool name. Idle pools may have no worker. |
| `isapi_cgi` | `path`, `settings.allowed` | Server restriction processor path and boolean permission, not an application handler mapping. |

HTTP(S) rows use the same [endpoint identity](c-binding.md) as site
relationships, binding and certificate reads. Protocol and ASCII host names
are lowercase; IPv6 addresses are compressed and unbracketed. Only literal
`*` is an all-addresses binding. An explicit `0.0.0.0` or `[::]` in IIS,
unsupported HTTP(S) host or duplicate endpoint on a site fails the selected
inventory. `meta.supported: false` is for non-HTTP protocols only; do not
use its `information` as an endpoint selector.

Rows sort case-insensitively by the resource identity (parent keys first),
or numerically by PID. Match `virtual_directories.(site, application)` to
`applications.(site, path)`. To find the site document root, select the
row where both `application` and `path` are `/`. Join `application_pool`
and `workers.application_pool` to `apppools.application_pool` by name, ignoring case.

## Limits and failure behavior

Only the listed fields are returned. This is not a backup. It excludes pool
and directory credentials, account names, process arguments, requests,
environment variables, certificate data, TLS settings, descriptions, group
IDs, handler arguments, arbitrary attributes and configuration file contents.
Resource names, paths and endpoints are visible; do not put secrets in them.

An inaccessible or malformed selected collection, ambiguous identity or
unsupported path or endpoint raises `CommandExecutionError` instead of
returning partial data. Directory paths use the same Windows path rules as
`iis_vdir`. ISAPI/CGI accepts local DLL/EXE paths under the same restrictions
as `iis_isapi_cgi`; only leading `%SystemRoot%`, `%windir%`, `%SystemDrive%`,
`%ProgramFiles%` and `%ProgramFiles(x86)%` are resolved. Non-HTTP binding information
accepts letters, digits, underscores and `.*:+[]%-`, not URLs with credentials
or query strings. To read unrelated sections, request just those names.