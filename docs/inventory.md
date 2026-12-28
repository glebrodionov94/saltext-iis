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
| `sites` | `name`, `site_id`, `state`, `server_auto_start`, `application_pool` | Numeric IIS ID, runtime state, automatic startup flag and the pool of the `/` application, not the site default. The pool is null if there is no root application. |
| `apppools` | `name`, `state`, `auto_start` | Pool name, runtime state and automatic startup flag. |
| `applications` | `site`, `name`, `application_pool` | Site name, application path including `/`, and effective pool name. |
| `virtual_directories` | `site`, `application`, `name`, `physical_path` | Site name, application path, directory path relative to the application (including `/`), and normalized Windows path. |
| `bindings` | `site`, `protocol`, `binding` | Site name, lowercase protocol and IIS binding information, for example `*:80:`. Not limited to HTTP(S). |
| `workers` | `pid`, `apppool` | Numeric worker PID and owning pool name. Idle pools may have no worker. |
| `isapi_cgi` | `path`, `allowed` | Server restriction processor path and boolean permission, not an application handler mapping. |

Rows sort case-insensitively by the resource identity (parent keys first),
or numerically by PID. Match `virtual_directories.(site, application)` to
`applications.(site, name)`. To find the site document root, select the
row where both `application` and `name` are `/`. Join `application_pool`
and `workers.apppool` to `apppools.name` by name, ignoring case.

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
`%ProgramFiles%` and `%ProgramFiles(x86)%` are resolved. Binding information
accepts letters, digits, underscores and `.*:+[]%-`, not URLs with credentials
or query strings. To read unrelated sections, request just those names.
