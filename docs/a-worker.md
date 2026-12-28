# Worker snapshot

```bash
salt '*' iis_worker.list
salt '*' iis_worker.list application_pool=Web
salt '*' iis_worker.get pid=1234
```

`iis_worker.get` takes a positive unsigned 32-bit integer PID and returns
the matching `{pid, application_pool}` record or `None` if absent. PIDs can be reused.

`iis_worker.list` returns a list of `{pid, application_pool}` records ordered by numeric process ID.
The optional `application_pool` filter uses exact, case-insensitive names. Idle and
absent pools both yield `[]`; use `iis_apppool.get` to check existence.
Duplicate PIDs, malformed process identities and out-of-scope responses fail
rather than implying an idle pool. No command lines, requests, credentials,
or process control. Workers can
change after enumeration; no declarative state is provided.

Compared with `win_iis.list_worker_processes` at
`e25996f4fcc9b9639e6f518d04921b687a4d336e`, the selector is optional and
the result is a list rather than a PID-keyed dictionary.
