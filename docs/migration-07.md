# Upgrading from 0.6 to 0.7

0.7 replaces the resource contract. There is no schema switch. Update SLS, Pillar consumers, CLI arguments and result parsers together. Do not mix the two versions in one target group. Test against a private minion configuration before rollout; `--local` does not isolate IIS.

## Resource arguments

Keep the Salt state ID as a label. Pass the object selector explicitly. Put writable configuration in `settings`, not in a dump of `get`. Omit properties you are not managing. False, zero and an empty string have their own meanings; do not use null as a reset. Use `runtime_state` for a running/stopped requirement, not `state` or an auto-start flag.

```yaml
pool-policy:
  iis_apppool.present:
    - application_pool: ERP
    - settings:
        queue_length: 1500
        managed_runtime_version: ''
        process_model:
          idle_timeout: '00:20:00'
```

```powershell
salt-call --local iis_apppool.get application_pool=ERP --out=yaml
salt-call --local iis_apppool.set application_pool=ERP 'settings={queue_length: 1500}' test=True --out=yaml
```

The `settings` block replaces IIS-style pool keys such as `queueLength` and `processModel.idleTimeout` with `queue_length` and `process_model.idle_timeout`. The native section and attribute selectors of `iis_config` are an intentional exception. A pool schedule is a list of clock times, not an interval or a Salt job. Omit it to preserve the schedule. Do not infer the schedule from a sparse export.

| Resource | Migration |
| --- | --- |
| Site | Use `site`, not execution `name`. Separate `settings.root_application` from `settings.application_defaults`. `initial_binding` bootstraps a new site; manage continued presence with `iis_binding`. |
| Applications and directories | Use `site` and `path`; for a directory specify the parent `application`. `physical_path` is a setting, not the URL path. |
| Bindings and certificates | Use `site` and a complete `endpoint` with `protocol`, `ip_address`, integer `port`, and `host_header` (empty string for none). Do not split an IIS string on colons. |
| SSL access | `settings.access_flags` is a policy, not the numeric flags of a binding or an assignment of a certificate. An empty override differs from inheritance. |
| Section configuration and mappings | Use `scope` for location, for example `{site: ERP, application: /demo, configuration_scope: apphost}` where supported. A site's AppHost location is not its physical web.config. |
| Workers | Use `pid` for lookup and `application_pool` for pool membership. |

## Selecting fields

Use `fields` for read selections, not `settings`. `iis_container.get` accepts a list of public leaf paths; `iis_config.get_many` takes a section-to-attribute-list mapping. Both return values under `settings`. `include` selects inventory sections.

## Reading results

`get` addresses one object; `list` returns a collection. Absence is not a provider failure. Compare only the fields you own. Where present, `relations` and `meta` describe observations, not settings. A sparse pool export (`config_only=True`) contains only the exportable explicit settings, not a backup. Never replay a whole inventory row into a writer. See [inventory](inventory.md) for root objects and summary keys.

Execution mutations return `result`, `changes` and `comment`. States also return the Salt `name`. Preview with pending changes has a null result; an unchanged target has a true result and empty changes. A comparison (`.test`) returns a boolean. Invalid inputs and provider failures raise Salt errors in execution and fail the state; never parse the human-readable comment as an API or blindly retry an uncertain write. Review [each resource](api.md) for its ownership and operator safeguards.