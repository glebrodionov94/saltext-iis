# Replacing ISAPI provisioning scripts

Two independent resources replace two different IIS operations. `iis_handler.present` maps `Name`, `RequestPath`, `Verb`, `Modules`, `Executable`, `ResourceType`, `RequireAccess` to `handler`, `path`, `verb`, `modules`, `script_processor`, `resource_type`, `require_access`. The mapping fields go under `settings` except `handler`. Without `scope.site` it targets the server. **Never install a global wildcard for an individual publication.** `iis_isapi_cgi.present` maps `Location`, `Allowed`, `Description` to `path`, `settings.allowed`, `settings.description`. Supply a real YAML boolean. Use Salt test mode instead of `cmd.script` and `-Test`.

## Existing application example

This grants server-wide permission for a trusted installed processor. Review its provenance and filesystem ACLs first. Replace the sample path, site and application. The selected application and its physical directory must already exist for a useful preview. Install IIS ISAPI support separately. Match pool bitness to the DLL; x86 requires a 32-bit worker on x64. Keep publication metadata such as `default.vrd` under separate management.

```yaml
processor-installed:
  file.exists:
    - name: 'C:\Program Files (x86)\1cv8\8.5.1.1423\bin\wsisapi.dll'

processor-policy:
  iis_isapi_cgi.present:
    - path: 'C:\Program Files (x86)\1cv8\8.5.1.1423\bin\wsisapi.dll'
    - settings:
        allowed: true
        description: '8.5.1.1423'
    - require:
      - file: processor-installed

demo-publication:
  iis_handler.present:
    - handler: '1C Web Extension Demo'
    - scope:
        site: 'Demo Site'
        application: '/demo'
        configuration_scope: web_config
    - clear_inherited: true
    - settings:
        path: '*'
        verb: ['*']
        modules: [IsapiModule]
        script_processor: 'C:\Program Files (x86)\1cv8\8.5.1.1423\bin\wsisapi.dll'
        resource_type: Unspecified
        require_access: 'None'
    - require:
      - iis_isapi_cgi: processor-policy
```

Manage each executable restriction once per server, not once per publication. Avoid simultaneous `file.managed` ownership of this `web.config`. Back up the file first. The [handler](e-handler.md) resource preserves other local handlers, unlike replacing the entire template. Review ordering. A clear suppresses inherited handlers and remains after `absent`. Removing a mapping does not revoke the [server restriction](isapi-cgi.md); check other consumers and the unlisted policy before changing it. Never silently unlock sections when delegation prevents a write.