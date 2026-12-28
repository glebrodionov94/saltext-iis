# Server logging defaults

`iis_logging.get`, `test`, `set` and `configured` target only the local
`system.applicationHost/sites/siteDefaults/logFile`. The state ID is a label.
Per-site overrides, existing files, folders and ACLs are not changed. Expect
an IIS version with custom fields and ETW support (IIS 8.5 or later).

```yaml
standard-logging:
  iis_logging.configured:
    - enabled: true
    - log_path: '%SystemDrive%\inetpub\logs\LogFiles'
    - log_format: W3C
    - log_period: Daily
    - log_local_time_rollover: false
    - log_target_w3c: File
    - log_custom_fields:
        - log_field_name: trace
          source_type: RequestHeader
          source_name: X-Trace
        - log_field_name: obsolete
          ensure: Absent
```

Compared with WebAdministrationDsc IisLogging (6fe14c3a), `log_path` is
optional and limited to local drive or environment-rooted paths. `enabled`
is additional. `log_format` accepts IIS, NCSA or W3C. `log_flags` replaces the
entire flag set using a nonempty list of IIS W3C names. Flags, custom fields with
`ensure: Present` (the default) and `log_target_w3c` (`File`, `ETW`, `File,ETW`)
imply W3C. Removing custom fields alone (`ensure: Absent` for every entry)
preserves the current log format. `log_period` accepts
Hourly, Daily, Weekly, Monthly or MaxSize. `log_truncate_size` (1048576 to
4294967295 bytes) implies MaxSize. Contradictions fail instead of silently
overriding one option. Omitted settings are otherwise preserved.

Custom fields are patched by name, not purged. `ensure` defaults to Present.
Source types: RequestHeader, ResponseHeader, ServerVariable. Use simple ASCII
names; common credential names, session IDs, QUERY_STRING and
UNENCODED_URL are rejected as new sources. This is not a complete filter. Only select sources and
standard flags appropriate to your privacy policy: the module cannot determine
which request values contain secrets. Log contents are never fetched.
