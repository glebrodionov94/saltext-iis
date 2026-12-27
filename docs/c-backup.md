# Named IIS configuration backups

Execution only, as in the proposed API. `iis_backup.list` returns manual
backup names and directory creation times in UTC. Unlike win_iis, this omits
CFGHISTORY entries; WebAdministration can report localized strings for these.
Requires WebAdministration and the standard inetsrv backup directory.

```bash
salt '*' iis_backup.list
salt '*' iis_backup.create name=Demo-001 test=True
salt '*' iis_backup.remove name=Demo-001 test=True
```

Use a unique name per snapshot: 1–100 ASCII letters, digits, dot, underscore
or hyphen, starting with a letter or digit. No trailing dot, DOS device name,
wildcard or CFGHISTORY prefix. Existing names are no-ops, not refreshes.
Removal permanently deletes that named backup; keep the directory dedicated
to IIS. The provider rechecks the target at apply; filesystem collisions and
unexpected directory contents may block a previewed change. Verification
checks presence, not restorability. No restore, site file or key backup,
retention policy, automatic state, or IIS restart is implemented.
