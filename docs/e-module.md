# FastCGI registrations

As in WebAdministrationDsc IisModule (6fe14c3a), this is a FastCGI handler and
server endpoint, **not** a globalModules DLL installer. `get` and `remove` use
`module` (case-sensitive) and optional `scope`. Omit scope for the server or
use `scope: {site: Example}` for an existing site. Only `configuration_scope:
apphost` is supported; an empty scope, application or web.config is invalid.
The state ID defaults the `module` handler name. A conflicting non-FastCGI
handler is not adopted or removed.

`test` and `set` take `settings`. Creation requires executable `path`,
`request_path` and `verb` (list of strings, or CSV). `module_type` can only be
`FastCgiModule`. A partial update preserves omitted fields. Verbs compare
without order or case. A missing server endpoint makes `test` false;
`set` requires explicit `settings.path` to register it, even on repair.

`iis_module.list(scope=None)` returns only `FastCgiModule` mappings, in handler
order, including inherited mappings at site scope. It returns `[]` if none
match. Supported rows have the same fields as `get`: `module`, canonical
`scope`, `settings` (including an array of verbs), `meta.view: effective`,
`meta.supported: true` and `relations.endpoint_setup` for the argument-free
server endpoint. `get` returns null for an absent handler. Unsupported
mappings (including duplicate verbs, an empty processor path or processor
arguments) return only the key, scope and `meta.supported: false` in lists;
direct lookups and changes fail. Pass a supported row's `settings` to `test`
with its module and scope; a missing endpoint still makes the test false. Other module types
and unreferenced endpoints are not listed.

```bash
salt '*' iis_module.list scope='{"site":"Example"}'
salt '*' iis_module.set module=Demo scope='{"site":"Example"}' settings='{"path":"C:\\Tools\\demo.exe","request_path":"*.demo","verb":["GET","POST"]}' test=True
```

```yaml
demo-fastcgi:
  iis_module.present:
    - module: Demo
    - scope: {site: Example}
    - settings:
        path: 'C:\Tools\demo.exe'
        request_path: '*.demo'
        verb: [GET, POST]
```

The handler lives in local ApplicationHost.config at server or site scope.
Site additions follow the same ordering and option restrictions as `iis_handler`:
local entries precede inherited ones, and request patterns cannot contain queries.
Server names are read-only at sites, including endpoint repairs and same-name
overrides. The argument-free endpoint is always server-wide. `relations.endpoint_setup` reports
its presence. Changing paths or applying `absent` never deletes an endpoint;
review unused endpoints separately. No arguments, nested locations, environment
settings, feature installation or binary validation. Install CGI support and
secure the processor before applying. Do not manage this handler twice.

Handler option strings such as request patterns and script processor paths must use ASCII and match the supported option syntax. This keeps validation consistent between Python and Windows PowerShell.

`set` and `remove` return `result`, `changes` and `comment`. Nonempty changes
include `identity` (module and scope). Changes to fields, existence and endpoint
registration are old/new pairs under `settings`, `exists` and
`relations.endpoint_setup` respectively. A pending preview has a null result;
a no-op succeeds with empty changes.
