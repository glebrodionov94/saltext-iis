# Named IIS configuration backups

Execution only, as in the proposed API. `iis_backup.list` returns manual
backup names and directory creation times in UTC. Unlike win_iis, this omits
CFGHISTORY entries; WebAdministration can report localized strings for these.
`iis_backup.get` matches a manual name case-insensitively using the naming
rules below. It returns the same `{name, created_utc}` record or `None` if
absent. Neither read checks backup contents.
Requires WebAdministration and the standard inetsrv backup directory.

```bash
salt '*' iis_backup.list
salt '*' iis_backup.get name=Demo-001
salt '*' iis_backup.create name=Demo-001 test=True
salt '*' iis_backup.remove name=Demo-001 test=True
```

Use a unique name per snapshot: 1–100 ASCII letters, digits, dot, underscore
or hyphen, starting with a letter or digit. No trailing dot, DOS device name,
wildcard or CFGHISTORY prefix. Existing names are no-ops, not refreshes.
Removal permanently deletes that named backup; keep the directory dedicated
to IIS. Ordinary extra files can be deleted with it. Preview, apply and
readback check the target path for collisions. For create and remove, existing backups require a
nonempty `applicationHost.config`, no child directories and no reparse
points. Metadata checks do not prove restorability. No restore, site file or key backup,
retention policy, automatic state, or IIS restart is implemented.
