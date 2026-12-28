# `iis_isapi_cgi` — ISAPI and CGI restrictions

Manage one processor in the server-level ApplicationHost section
`system.webServer/security/isapiCgiRestriction`. The path identifies the
entry across the entire server, not just one site. **Removal is not denial**:
the unlisted policy applies after removal. Neither `notListedIsapisAllowed`
nor `notListedCgisAllowed` is changed.

## States

`present(name, path, settings=None)` creates
or updates the entry. `absent(name, path)` removes just that entry. `name`
is a Salt label, never a selector. A pending Salt preview returns `result: null`;
convergence returns `result: true` and empty `changes` without a write.

Example for a trusted 1C Web Extension (substitute the installed path):

```yaml
1C Web Extension Demo:
  iis_isapi_cgi.present:
    - path: 'C:\Program Files (x86)\1cv8\8.3.25.1234\bin\wsisapi.dll'
    - settings:
        allowed: true
        description: '1C Web Extension Demo'
        group_id: '1C'
```

To retire a CGI registration after checking the server's unlisted policy:

```yaml
retire-demo-cgi:
  iis_isapi_cgi.absent:
    - path: 'C:\Demo\app.exe'
```

## Execution

| Function | Contract |
| --- | --- |
| `list()` | Entries shaped like `get`, in IIS order; `[]` for an empty collection. |
| `get(path)` | One dictionary with `path` and `settings` (`allowed`, `description`, `group_id`), or `None` if missing. |
| `test(path, settings=None)` | Boolean. False when missing; otherwise compares only supplied fields. |
| `set(path, settings=None, test=False)` | Create or update. Creation requires explicit boolean `allowed`, even for preview. |
| `allow(path, test=False)` / `deny(path, test=False)` | Set only `allowed` to true / false. Missing entry is an error, including in preview. |
| `remove(path, test=False)` | Remove if present. An absent entry is a no-op. |

Omit a field in `settings` to preserve its current value. Null fields are invalid. New text
fields default to `''`. An empty string clears a text field; otherwise use
printable strings without surrounding whitespace. Text comparisons are
case-sensitive. `group_id` maps to IIS `groupId`. Do not put secrets in these
fields: they appear in inventory and changes.

```bash
salt 'web01' iis_isapi_cgi.list
salt 'web01' iis_isapi_cgi.get path='C:\Demo\app.exe'
salt 'web01' iis_isapi_cgi.set path='C:\Demo\app.exe' settings='{"allowed":false}' test=True
salt 'web01' iis_isapi_cgi.deny path='C:\Demo\app.exe' test=True
```

Mutators return `result`, `changes`, `comment`. Pending previews return null
result. A no-op returns true with empty changes. Changes include `identity.path`,
`exists` on creation/removal, and changed `settings` leaves as old/new pairs. `test=True` previews without committing. Both `test` and
`allowed` require actual booleans when supplied (not integers or strings).
Writes use the local extension lock, check the selected row again before
commit and verify it after reopening IIS. Other editors do not share the
lock. A failed verification does not roll back a commit; inspect before retrying.

## Scope and limits

- Use an absolute drive-letter path with backslashes and a `.dll` or `.exe`
  suffix. Matching is exact apart from case. The conservative ASCII syntax
  permits letters, digits, `_`, `+`, `(`, `)`, `~`, `-`, internal dots and
  spaces. No UNC, device paths, traversal, variables in input, wildcards,
  arguments or filesystem alias resolution.
- Existing IIS entries prefixed with `%SystemRoot%`, `%windir%`, `%SystemDrive%`,
  `%ProgramFiles%` or `%ProgramFiles(x86)%` are compared and reported using
  the expanded root on the minion. Updates preserve the stored path. Duplicate
  matches fail. `list()` fails rather than returning an ambiguous inventory or
  unsupported processor strings; targeted reads select only the requested path.
- Requires the IIS management API, restriction schema and appropriate access.
  This manages configuration, not executable existence, trust, permissions,
  handler mappings, IIS feature installation or actual runtime access.
