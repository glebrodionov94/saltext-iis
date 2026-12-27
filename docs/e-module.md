# FastCGI registrations

As in WebAdministrationDsc IisModule (6fe14c3a), this is a FastCGI handler and
server endpoint, **not** a globalModules DLL installer. `get` and `remove` use
`name` and optionally `site`. `test` and `set` also require executable `path`,
`request_path` and `verb`. The `module_type` is always `FastCgiModule`.
The state ID defaults the `module` handler name. Verbs compare without order
or case. A conflicting non-FastCGI handler is not adopted or removed.

```yaml
demo-fastcgi:
  iis_module.present:
    - module: Demo
    - path: 'C:\Tools\demo.exe'
    - request_path: '*.demo'
    - verb: [GET, POST]
    - site: Example
```

The handler lives in local ApplicationHost.config at server or site scope.
Site additions follow the same ordering and option restrictions as `iis_handler`:
local entries precede inherited ones, and request patterns cannot contain queries.
Server names are read-only at sites, including endpoint repairs and same-name
overrides. The argument-free endpoint is always server-wide. `endpoint_setup` reports
its presence. Changing paths or applying `absent` never deletes an endpoint;
review unused endpoints separately. No arguments, nested locations, environment
settings, feature installation or binary validation. Install CGI support and
secure the processor before applying. Do not manage this handler twice.

Handler option strings such as request patterns and script processor paths must use ASCII and match the supported option syntax. This keeps validation consistent between Python and Windows PowerShell.
