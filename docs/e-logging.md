# Server logging defaults

`iis_logging.get`, `test`, `set` and `configured` target only the local
`system.applicationHost/sites/siteDefaults/logFile`. The state ID is a label.
Per-site overrides, existing files, folders and ACLs are not changed. Expect
an IIS version with custom fields and ETW support (IIS 8.5 or later).

```yaml
standard-logging:
  iis_logging.configured:
    - settings:
        enabled: true
        log_path: '%SystemDrive%\inetpub\logs\LogFiles'
        log_format: W3C
        log_period: Daily
        log_local_time_rollover: false
        log_target_w3c: File
        log_custom_fields:
          - log_field_name: trace
            source_type: RequestHeader
            source_name: X-Trace
          - log_field_name: obsolete
            ensure: Absent
```

```bash
salt '*' iis_logging.get
salt '*' iis_logging.set settings='{"log_period":"Daily","enabled":true}' test=True
```

`get` returns `settings` and `meta.view: effective`. `test`, `set` and
`configured` take the same `settings` mapping; no scope or site is accepted.
Pass only `get()['settings']` back to `test` or `set`. Against unchanged
IIS defaults this matches and `set(test=True)` returns no changes. Omitting
`settings` or passing `{}` requests no fields: a successful read makes
`test` true and `set` a no-op. Neither resets defaults nor clears fields.

`meta.inactive` preserves the stored truncate size outside MaxSize, W3C
options outside W3C, and empty flags, targets or custom fields. For example,
Daily rollover with no custom fields can report `log_truncate_size: 20971520`
and `log_custom_fields: []` there, not in `settings`. Other native values
outside the write policy (such as Custom format or a UNC path) appear in
`meta.read_only` when present. A custom field list containing an unsupported
source is diagnostic as a whole. Never submit `meta` as settings. Explicit
empty lists for `log_flags` or `log_custom_fields` are invalid, not clears.

`test` checks only requested and implied values. `set` returns `result`,
`changes` and `comment`. Changed fields appear as old/new pairs in
`changes.settings`, with `changes.identity: {}` for the server singleton.
A pending preview has a null result; a no-op succeeds with empty changes.

Compared with WebAdministrationDsc IisLogging (6fe14c3a), `log_path` is
optional and limited to local drive or environment-rooted paths. `enabled`
is additional. `log_format` accepts IIS, NCSA or W3C. `log_flags` replaces the
entire flag set using a nonempty list of IIS W3C names. Flags, custom fields with
`ensure: Present` (the default) and `log_target_w3c` (`File`, `ETW`, `File,ETW`)
imply W3C. Removing custom fields alone (`ensure: Absent` for every entry)
preserves the current log format. `log_period` accepts
Hourly, Daily, Weekly, Monthly or MaxSize. `log_truncate_size` (integer, 1048576 to
4294967295 bytes) implies MaxSize. Contradictions fail instead of silently
overriding one option. Omitted settings are otherwise preserved.

Custom fields are patched by name, not purged. `ensure` defaults to Present.
For removal specify only `log_field_name` and `ensure: Absent`.
Source types: RequestHeader, ResponseHeader, ServerVariable. Use simple ASCII
names; common credential names, session IDs, QUERY_STRING and
UNENCODED_URL are rejected as new sources. This is not a complete filter. Only select sources and
standard flags appropriate to your privacy policy: the module cannot determine
which request values contain secrets. Log contents are never fetched.
