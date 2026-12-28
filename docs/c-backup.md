# Named IIS configuration backups

Execution only. `iis_backup.list` returns manual
backup names and ISO 8601 directory creation times in UTC. Unlike win_iis, this omits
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

Mutations return `result`, `changes`, `comment`. Preview with pending changes
returns `result: null`; a no-op succeeds with `changes: {}`. Creation and
removal report `changes.identity.name` and `changes.exists` (`old`/`new`).

Use a unique name per snapshot: 1–100 ASCII letters, digits, dot, underscore
or hyphen, starting with a letter or digit. No trailing dot, DOS device name,
wildcard or CFGHISTORY prefix. Existing names are no-ops, not refreshes.
Removal permanently deletes that named backup; keep the directory dedicated
to IIS. Ordinary extra files can be deleted with it. Preview, apply and
readback check the target path for collisions. For create and remove, existing backups require a
nonempty `applicationHost.config`, no child directories and no reparse
points. Metadata checks do not prove restorability. The module does not back
up site files or keys, manage retention, or provide an automatic state.

## One-shot, server-wide restore

`iis_backup.restore(name, confirm=False, test=False)` replaces IIS server
configuration, not one site. It can discard changes across all sites and pools,
revert security settings and interrupt traffic. Use a single host, a maintenance
window and a separate, verified recovery copy. Stop other configuration writers
and check the snapshot's provenance and compatibility with this machine first.

```bash
salt 'web01' iis_backup.restore name=Demo-001 test=True
```

Preview performs checks only, even with `confirm=True`. To apply, replace
`test=True` with `confirm=True` after review. Both flags require actual booleans.
Without explicit confirmation an apply is rejected. Each confirmed call invokes
`Restore-WebConfiguration` once, even if the files already match. Do not put
this in a recurring highstate. Preview and verified apply both report
`changes: {identity: {name: Demo-001}, action: restore}`. The scope is
always the entire server.

* Only a unique manual WebAdministration backup under the standard local
  `inetsrv\backup` directory is eligible. Restore requires **exactly**
  `applicationHost.config`, `administration.config` and `redirection.config`,
  with corresponding local destination files. Missing files, extra files
  (including legacy metabase files), subdirectories, reparse points, linked
  files and unexpected owners are rejected. The checked paths must belong to
  SYSTEM, built-in Administrators or TrustedInstaller. Owner checks do not
  authenticate a backup or audit permissions; restrict write access yourself.
* Shared configuration is unsupported, including a snapshot that would enable
  it. The preflight checks XML structure, rejects DTDs and `configSource`,
  and reads sites and pools through a mapped IIS management API. It does not
  validate every section, installed module, machine key, certificate or site.
* Apply checks the snapshot again under the local extension writer lock,
  comparing the name, creation time and file digests from **that call**. A
  separate preview neither reserves nor pins a snapshot. The lock cannot
  exclude external administrators or prevent every filesystem race.
* A fresh read checks local configuration, snapshot identity, all three file
  digests against the destination, and access to sites and pools. Neither file
  contents nor digests are returned. This is not a service health check.
  There is no automatic rollback, retry or explicit service management.
  After an error or timeout, changes may already be partial or complete:
  inspect IIS and test the affected sites before deciding how to recover.
