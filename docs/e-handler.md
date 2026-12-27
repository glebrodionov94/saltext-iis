# Handler mappings

`iis_handler.get`, `test`, `set` and `remove` identify one case-sensitive IIS
`name` at server scope or at `site` in ApplicationHost.config. State `present`
and `absent` use `handler` or the Salt ID. New handlers need a `path` pattern
and `verb` (comma-separated or a list); omitted update fields are preserved.
New entries go before `StaticFile` if present; existing entries are not sorted.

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
argument-bearing processors are refused, including during inventory. Do not
supply credentials. No module installation, binary checks or locking changes.
Do not manage the same handler through `iis_module` and `iis_handler`.
