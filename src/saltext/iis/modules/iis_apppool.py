"""Manage local IIS application pools without exposing account credentials."""

from salt.exceptions import CommandExecutionError as _CommandExecutionError
from saltext.iis.utils import a_pool as _pool
from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_apppool"
__func_alias__ = {"list_": "list", "set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(name, config_only=False):
    """
    Return a pool with runtime state, application links, is_application_default
    and safe settings, or None when absent. With config_only=True return only
    explicit, replayable local attributes as a settings mapping for set. Omit
    inherited values, schedules, runtime files, credentials and unsupported values.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.get name=Web
        salt '*' iis_apppool.get name=Web config_only=True
    """
    request = _pool.query(_pool.pool_name(name), config_only)
    if config_only:
        row = _backend.run(_pool.READ_CONFIG, request)
        return None if _pool.confirmed(row, "absent") else _pool.config_settings(row, name)
    row = _backend.run(_pool.READ_POOLS, request)
    return None if _pool.confirmed(row, "absent") else _pool.project(row, name)


def list_():
    """
    Return all pools as a list of inventory dictionaries, without credentials.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.list
    """
    result = _backend.run(_pool.READ_POOLS, _pool.query(None))
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise _CommandExecutionError("Unexpected IIS pool list")
    return [_pool.project(row) for row in result["items"]]


def test(name, settings=None, state=None):
    """
    Return whether a pool exists and matches the nested settings and optional state.
    Omitted properties are ignored. Credentials are unsupported.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.test name=Web settings='{"cpu":{"limit":500}}'
    """
    wanted = _pool.desired(settings, state)
    row = get(name)
    if row is None:
        return False
    changes = _pool.diff(row["settings"], wanted)
    return not changes and (state is None or state == row["state"])


def set_(name, settings=None, state=None, test=False):
    """
    Create a pool or update specified nested settings and optional Started/Stopped state.
    Return confirmed changes or a read-only plan with test=True. Configuration
    changes can trigger IIS recycling. A runtime failure does not roll back settings.
    Omit unmanaged fields. Use recycling.periodicRestart.schedule as a list of
    quoted local times (whole minutes); an empty list clears the schedule.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.set name=Web settings='{"cpu":{"limit":500}}' test=True
    """
    _backend.check_test(test)
    wanted = _pool.desired(settings, state)
    with _backend.locked():
        row = get(name)
        create = row is None
        if not create and state is not None and row["state"] not in ("Started", "Stopped"):
            raise _CommandExecutionError("Pool runtime is not stable")
        changes = _pool.diff(None if create else row["settings"], wanted)
        if not test and (create or changes):
            result = _backend.run(_pool.UPSERT, _pool.payload(name, changes, wanted, create))
            if not _pool.confirmed(result):
                raise _CommandExecutionError("IIS did not confirm pool configuration")
            row = get(name)
            if row is None or _pool.diff(row["settings"], wanted):
                raise _CommandExecutionError("IIS pool configuration verification failed")
        if create:
            changes["name"] = {"old": None, "new": name}
        if state is not None:
            changes.update(_runtime(name, row, state, test, create=create))
        return {"changes": changes}


def _runtime(name, row, target, test, create=False, recycle=False):
    before = None if row is None else row["state"]
    if before not in ("Started", "Stopped") and not (create and test):
        raise _CommandExecutionError("Pool not found or runtime is not stable")
    if recycle:
        if before != "Started":
            raise _CommandExecutionError("Cannot recycle a stopped IIS pool")
        changes = {"recycle": {"old": False, "new": True}}
        action = "Recycle"
    else:
        if before == target and not create:
            return {}
        changes = {"state": {"old": None if create else before, "new": target}}
        action = "Start" if target == "Started" else "Stop"
    if not test and (recycle or before != target):
        result = _backend.run(_pool.RUNTIME, {
            "name": name, "before": before, "target": target, "action": action,
        })
        if not _pool.confirmed(result, "accepted"):
            raise _CommandExecutionError("IIS did not confirm pool action")
        after = get(name)
        if after is None or after["state"] != target:
            raise _CommandExecutionError("IIS pool runtime verification failed")
    return changes


def _action(name, target, test, recycle=False):
    _backend.check_test(test)
    with _backend.locked():
        return {"changes": _runtime(name, get(name), target, test, recycle=recycle)}


def start(name, test=False):
    """
    Start an existing pool. An already started pool has no changes.
    Return confirmed changes, or a read-only plan with test=True.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.start name=Web test=True
    """
    return _action(name, "Started", test)


def stop(name, test=False):
    """
    Stop an existing pool. An already stopped pool has no changes.
    Return confirmed changes, or a read-only plan with test=True.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.stop name=Web test=True
    """
    return _action(name, "Stopped", test)


def restart(name, test=False):
    """
    Request a recycle of a started pool on every call; never start a stopped pool.
    Return confirmed changes, or a read-only plan with test=True.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.restart name=Web test=True
    """
    return recycle(name, test=test)


def recycle(name, test=False):
    """
    Recycle a started pool on every call. Absent, stopped or unstable pools
    fail even in preview. Return planned changes with test=True, otherwise
    check IIS acceptance and Started state, not worker replacement.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.recycle name=Web test=True
    """
    return _action(name, "Started", test, recycle=True)


def remove(name, test=False):
    """
    Remove an unreferenced pool. Return confirmed changes, an empty change map
    if absent, or a read-only plan with test=True. Refuse linked applications
    and server or site application defaults.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.remove name=Web test=True
    """
    _backend.check_test(test)
    with _backend.locked():
        row = get(name)
        if row is None:
            return {"changes": {}}
        if row["applications"] or row["is_application_default"]:
            raise _CommandExecutionError("IIS applications still reference the pool")
        if not test:
            result = _backend.run(_pool.REMOVE, {"name": name})
            if not _pool.confirmed(result) or get(name) is not None:
                raise _CommandExecutionError("IIS pool removal verification failed")
        return {"changes": {"name": {"old": row["name"], "new": None}}}
