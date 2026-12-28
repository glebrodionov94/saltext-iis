# Handler mappings

`iis_handler.get`, `test`, `set` and `remove` identify one case-sensitive IIS
`handler` at server, site or application scope. ApplicationHost.config is the default. State `present`
and `absent` use `handler` or the Salt ID. `test`, `set` and `present` take a
`settings` mapping. Creation needs `settings.path` and `settings.verb`;
omitted update fields are preserved. `verb` and `modules` are ordered lists
of strings (CSV input is normalized).
At server scope a new entry goes before `StaticFile` if present, otherwise
last. Site handlers merge **before** inherited handlers. A new site handler
goes after existing local handlers but before the first server name or local
`StaticFile`, whichever comes first. Existing entries are not reordered.
Check wildcard overlap: local handlers can take precedence over server handlers.
Site reads include inherited entries; matching settings are a no-op. Updates,
removals and shadow creation against a server name are refused, including
ambiguous same-name overrides. Existing `<clear/>` directives are not repaired.

```yaml
serve-demo:
  iis_handler.present:
    - handler: Demo
    - settings:
        path: '*.demo'
        verb: [GET, HEAD]
        modules: [StaticFileModule]
        require_access: Read
        resource_type: File
```

WebAdministrationDsc WebApplicationHandler (6fe14c3a) PhysicalHandlerPath
maps to `path`, not a physical executable. `type`, `modules`, `script_processor`,
`pre_condition`, `require_access`, `resource_type`, `allow_path_info` and
`response_buffer_limit` map to IIS attributes. Use a single site and application, not DSC Path arrays or arbitrary locations.
Processor paths must be drive-absolute or environment-rooted DLL/EXE paths;
argument-bearing processors are refused, including during inventory. Use simple
request patterns without queries, token lists for modules and preconditions,
and simple CLR types or assembly-qualified types with Version, Culture and
PublicKeyToken. Unsupported options fail without returning their values. Do not
supply credentials. No module installation, binary checks or locking changes.
Do not manage the same handler through `iis_module` and `iis_handler`.

Handler option strings such as request patterns and script processor paths must use ASCII and match the supported option syntax. This keeps validation consistent between Python and Windows PowerShell.

## Inventory

`iis_handler.list(scope=None)`
returns mappings in IIS order, or `[]`. AppHost includes inherited mappings.
`web_config` lists only direct local `<add>` entries, not inherited mappings
or `<remove>` and `<clear>` directives. A missing file returns `[]`.
Supported rows have the same fields as `get`: `handler`, canonical `scope`,
`settings`, `meta.supported: true` and `meta.view` (`effective` for AppHost,
`local` for web.config). Pass the returned `settings` to `test` with the same
handler and scope. Missing entries return null from `get`. Unsupported options
such as empty modules, duplicate verbs or processor arguments yield only
`handler`, `scope` and `meta.supported: false` in the list. Direct lookups and
changes to these mappings fail. Invalid or ambiguous configuration still raises
an error.

```bash
salt '*' iis_handler.list scope='{"site":"Example","application":"/demo","configuration_scope":"web_config"}'
```

## Application handlers

All execution functions and both states accept `scope`. Omit it for server
AppHost. A supplied scope must be nonempty. `scope.configuration_scope`
defaults to `apphost`. For site scope supply `scope.site` only. To select an
application add `scope.application` with an existing absolute path such as
`/demo` or `/team/demo`.
`/` explicitly selects the root application. A missing application is an error,
not an instruction to create a location, virtual directory or site.

- `apphost` reads the effective AppHost collection at the application location,
  including inherited mappings. It writes only at that location. For `/` this
  is the site location. It does not inspect application `web.config` files.
- `web_config` requires an application and manages only the direct
  `configuration/system.webServer/handlers` in its root virtual directory's
  `web.config`. `get` returns `None` for a missing local entry, even if an
  inherited handler exists. A lone `<remove name="Parent"/>` means local
  absence: `test` returns false, `absent` is a no-op and creation is refused,
  even if AppHost no longer has that name. If the directive precedes a local
  `<add>` of the same name, only the addition is read, updated or deleted;
  the removal directive stays in place. Duplicate removals and a removal
  following a same-name addition are rejected.
  Creation can create the file and missing elements;
  removal leaves the file and other sections in place. The handlers section
  must be delegated in AppHost. No fallback to AppHost or automatic unlocking.

`present`, `set` and `test` also accept `clear_inherited=None`. **Only explicit
`true` at an application requests `<clear/>`.** This hides *every* inherited
handler there, including static file mappings, and may affect child applications.
Review the preview before applying. Existing local mappings retain their order
and attributes. A same-name inherited mapping requires a new local definition
with `path` and `verb` when clearing. `false` and omission preserve any existing
clear. `test` checks the directive when requested; `get` describes only
the selected mapping. `remove` and `absent` never undo a clear. Newly introducing
a clear in a collection with local `<remove>` directives is refused.

For example, after installing the ISAPI role service and separately allowing
the DLL, declare a dedicated application handler:

```yaml
demo-extension:
  iis_handler.present:
    - handler: 1C Web Extension Demo
    - scope: {site: Demo Site, application: /demo, configuration_scope: web_config}
    - clear_inherited: true
    - settings:
        path: '*'
        verb: ['*']
        modules: [IsapiModule]
        script_processor: 'C:\Program Files (x86)\1cv8\8.3.27.0000\bin\wsisapi.dll'
        resource_type: Unspecified
        require_access: 'None'
```

Replace the sample version and check the application's pool architecture and
handler precedence. To leave inheritance intact and manage an AppHost location:

```bash
salt '*' iis_handler.set handler=Demo scope='{"site":"Demo Site","application":"/demo"}' settings='{"path":"*.demo","verb":["GET"],"modules":["StaticFileModule"]}' test=True
```

`set` and `remove` return `result`, `changes` and `comment`. Nonempty changes
include `identity` (handler and scope), with old/new pairs under `settings`
for changed fields, `exists` for creation/removal and `clear_inherited` for
an explicit inheritance change. A pending preview has a null result;
a no-op succeeds with empty changes.

### File and inheritance boundaries

Use a trusted, dedicated local application directory and exclude concurrent
editors. Applications sharing the same directory share its file. The file
provider verifies each component by handle, refusing network or substituted
drives, device paths, reparse points and multiply linked files. It accepts
UTF-8 XML up to 4 MiB without DTDs, external handler `configSource`, or
location-wrapped handler sections. It does not load ancestor `web.config`
files or validate the complete effective IIS configuration. Check inherited
locks and name conflicts there separately. AppHost name collisions without a
clear are refused on `web_config` creation. Shared IIS configuration is not
supported for application operations.

A changed file is reserialized (formatting can change). Existing files are
updated through the validated handle, preserving ACLs, with best-effort
restoration on write errors. This is not a crash-atomic replacement; keep a
backup. Preview and converged operations do not write. The writer rechecks the
source and verifies the target mapping, clear and neighboring names after apply.
