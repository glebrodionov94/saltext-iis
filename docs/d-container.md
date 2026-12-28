# iis_container

`get(container, container_name, fields=None)` returns `container`,
`container_name`, nested `settings` and `meta.view: effective`, or `None`
for an absent object. Omit the selection for all supported fields or pass a
non-empty list of leaf paths, such as `['process_model.max_processes']`.

`test` and `set` take `container, container_name, settings`. Supply **nested
mappings** for child fields, not dotted keys. Omitted fields are left alone;
`{}` checks existence. Unknown keys and null values are errors. `test` returns
false for a mismatch or missing object. `set` cannot create objects. It returns
`result`, `changes`, `comment`. A changed preview returns null result with
`identity` and nested `settings` old/new pairs. A match returns true with
empty changes. `name` in the state is only the Salt label.

```bash
salt '*' iis_container.get container=AppPools container_name=DefaultAppPool fields='["queue_length","process_model.max_processes"]'
salt '*' iis_container.set container=AppPools container_name=DefaultAppPool settings='{"process_model":{"max_processes":1}}' test=True
```

```yaml
pool-process-limit:
  iis_container.configured:
    - container: AppPools
    - container_name: DefaultAppPool
    - settings:
        process_model:
          max_processes: 1
```

Use exactly one owner for each property. Do not manage a setting here if
`iis_site` or `iis_apppool` already manages it. The allowed fields are:

* `Sites`: `server_auto_start`, `limits.max_connections` (0–4294967295),
  `limits.max_bandwidth` (1024–4294967295 bytes per second).
* `AppPools`: `auto_start`, `enable_32bit_app_on_win64`, `managed_pipeline_mode`
  (Integrated/Classic), `start_mode` (AlwaysRunning/OnDemand), `managed_runtime_version`
  (empty string, v2.0 or v4.0), `queue_length` (10–65535), `process_model.max_processes`
  (0–2147483647), `process_model.load_user_profile`, `process_model.pinging_enabled`.

Use native booleans and integers. Request filtering belongs to `iis_config`
and `iis_config_collection`, not site `limits`. No SslBindings, credentials,
unlisted properties or arbitrary paths. Effective matches are not explicitly
pinned. IIS may recycle applications even without an explicit restart.