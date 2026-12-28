# Handler mappings

`iis_handler.get`, `test`, `set` and `remove` identify one case-sensitive IIS
`name` at server scope or at `site` in ApplicationHost.config. State `present`
and `absent` use `handler` or the Salt ID. New handlers need a `path` pattern
and `verb` (comma-separated or a list); omitted update fields are preserved.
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
    - path: '*.demo'
    - verb: [GET, HEAD]
    - modules: StaticFileModule
    - require_access: Read
    - resource_type: File
```

WebAdministrationDsc WebApplicationHandler (6fe14c3a) PhysicalHandlerPath
maps to `path`, not a physical executable. `type`, `modules`, `script_processor`,
`pre_condition`, `require_access`, `resource_type`, `allow_path_info` and
`response_buffer_limit` map to IIS attributes. Only local server and existing
site locations are supported, not DSC Path arrays, nested Location or web.config.
Processor paths must be drive-absolute or environment-rooted DLL/EXE paths;
argument-bearing processors are refused, including during inventory. Use simple
request patterns without queries, token lists for modules and preconditions,
and simple CLR types or assembly-qualified types with Version, Culture and
PublicKeyToken. Unsupported options fail without returning their values. Do not
supply credentials. No module installation, binary checks or locking changes.
Do not manage the same handler through `iis_module` and `iis_handler`.

Handler option strings such as request patterns and script processor paths must use ASCII and match the supported option syntax. This keeps validation consistent between Python and Windows PowerShell.
