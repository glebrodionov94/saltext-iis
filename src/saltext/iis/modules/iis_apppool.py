"""Manage local IIS application pools without exposing account credentials."""

from salt.exceptions import CommandExecutionError as _CommandExecutionError
from saltext.iis.utils import a_pool as _pool
from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_apppool"
__func_alias__ = {"list_": "list", "set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(application_pool, config_only=False):
    """
    Return a pool with runtime state, application links, is_application_default
    and safe settings, or None when absent. With config_only=True return only
    explicit, replayable local attributes as a settings mapping for set. Omit
    inherited values, schedules, runtime files, credentials and unsupported values.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.get application_pool=Web
        salt '*' iis_apppool.get application_pool=Web config_only=True
    """
    request = _pool.query(_pool.pool_name(application_pool), config_only)
    if config_only:
        row = _backend.run(_pool.READ_CONFIG, request)
        return None if _pool.confirmed(row, "absent") else _pool.config_settings(row, application_pool)
    row = _backend.run(_pool.READ_POOLS, request)
    return None if _pool.confirmed(row, "absent") else _pool.project(row, application_pool)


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


def test(application_pool, settings=None, runtime_state=None):
    """
    Return whether a pool exists and matches the nested settings and optional runtime_state.
    Omitted properties are ignored. Credentials are unsupported.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.test application_pool=Web settings='{"cpu":{"limit":500}}'
    """
    wanted = _pool.desired(settings, runtime_state)
    row = get(application_pool)
    if row is None:
        return False
    changes = _pool.diff(row["settings"], wanted)
    return not changes and (runtime_state is None or runtime_state == row["runtime_state"])


def set_(application_pool, settings=None, runtime_state=None, test=False):
    """
    Create a pool or update specified nested settings and optional Started/Stopped runtime_state.
    Return confirmed changes or a read-only plan with test=True. Configuration
    changes can trigger IIS recycling. A runtime failure does not roll back settings.
    Omit unmanaged fields. Use recycling.periodic_restart.schedule as a list of
    quoted local times (whole minutes); an empty list clears the schedule.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.set application_pool=Web settings='{"cpu":{"limit":500}}' test=True
    """
    _backend.check_test(test)
    wanted = _pool.desired(settings, runtime_state)
    with _backend.locked():
        row = get(application_pool)
        create = row is None
        initial = None if create else row["runtime_state"]
        if not create and runtime_state is not None and initial not in ("Started", "Stopped"):
            raise _CommandExecutionError("Pool runtime is not stable")
        delta = _pool.diff(None if create else row["settings"], wanted)
        changes = _pool.settings_changes(delta, {} if create else row["meta"]["origins"])
        if create:
            changes["exists"] = {"old": False, "new": True}
        if not test and changes:
            request = _pool.payload(application_pool, delta, wanted, create)
            if not _pool.confirmed(_backend.run(_pool.UPSERT, request)):
                raise _CommandExecutionError("IIS did not confirm pool configuration")
            row = get(application_pool)
            if row is None or _pool.diff(row["settings"], wanted):
                raise _CommandExecutionError("IIS pool configuration verification failed")
            for path in changes.get("origins", {}):
                if row["meta"]["origins"].get(path) != "local":
                    raise _CommandExecutionError("IIS pool attribute origin verification failed")
        if runtime_state is not None:
            try:
                _runtime(application_pool, row, runtime_state, test, create=create)
            except _CommandExecutionError:
                if test or not changes:
                    raise
                changes["identity"] = {"application_pool": application_pool}
                raise _backend.RuntimeFailure(changes) from None
            if initial != runtime_state:
                changes["runtime_state"] = {"old": initial, "new": runtime_state}
        return _outcome(application_pool, changes, test)


def _runtime(application_pool, row, target, test, create=False, recycle=False):
    before = None if row is None else row["runtime_state"]
    if before not in ("Started", "Stopped") and not (create and test):
        raise _CommandExecutionError("Pool not found or runtime is not stable")
    if recycle:
        if before != "Started":
            raise _CommandExecutionError("Cannot recycle a stopped IIS pool")
        changes = {"action": "recycle"}
        action = "Recycle"
    else:
        if before == target and not create:
            return {}
        changes = {"runtime_state": {"old": None if create else before, "new": target}}
        action = "Start" if target == "Started" else "Stop"
    if not test and (recycle or before != target):
        result = _backend.run(_pool.RUNTIME, {
            "name": application_pool, "before": before, "target": target, "action": action,
        })
        if not _pool.confirmed(result, "accepted"):
            raise _CommandExecutionError("IIS did not confirm pool action")
        after = get(application_pool)
        if after is None or after["runtime_state"] != target:
            raise _CommandExecutionError("IIS pool runtime verification failed")
    return changes


def _action(application_pool, target, test, recycle=False):
    _backend.check_test(test)
    with _backend.locked():
        changes = _runtime(application_pool, get(application_pool), target, test, recycle=recycle)
        return _outcome(application_pool, changes, test)


def _outcome(application_pool, changes, test):
    if changes:
        changes["identity"] = {"application_pool": application_pool}
    return _backend.outcome(changes, test)


def start(application_pool, test=False):
    """
    Start an existing pool. An already started pool has no changes.
    Return confirmed changes, or a read-only plan with test=True.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.start application_pool=Web test=True
    """
    return _action(application_pool, "Started", test)


def stop(application_pool, test=False):
    """
    Stop an existing pool. An already stopped pool has no changes.
    Return confirmed changes, or a read-only plan with test=True.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.stop application_pool=Web test=True
    """
    return _action(application_pool, "Stopped", test)


def restart(application_pool, test=False):
    """
    Request a recycle of a started pool on every call; never start a stopped pool.
    Return confirmed changes, or a read-only plan with test=True.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.restart application_pool=Web test=True
    """
    return recycle(application_pool, test=test)


def recycle(application_pool, test=False):
    """
    Recycle a started pool on every call. Absent, stopped or unstable pools
    fail even in preview. Return planned changes with test=True, otherwise
    check IIS acceptance and Started state, not worker replacement.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.recycle application_pool=Web test=True
    """
    return _action(application_pool, "Started", test, recycle=True)


def remove(application_pool, test=False):
    """
    Remove an unreferenced pool. Return confirmed changes, an empty change map
    if absent, or a read-only plan with test=True. Refuse linked applications
    and server or site application defaults.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_apppool.remove application_pool=Web test=True
    """
    _backend.check_test(test)
    with _backend.locked():
        row = get(application_pool)
        if row is None:
            return _backend.outcome({}, test)
        if row["relations"]["applications"] or row["relations"]["is_application_default"]:
            raise _CommandExecutionError("IIS applications still reference the pool")
        if not test:
            result = _backend.run(_pool.REMOVE, {"name": application_pool})
            if not _pool.confirmed(result) or get(application_pool) is not None:
                raise _CommandExecutionError("IIS pool removal verification failed")
        return _outcome(application_pool, {"exists": {"old": True, "new": False}}, test)