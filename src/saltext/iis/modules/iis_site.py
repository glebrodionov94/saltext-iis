"""Manage IIS site configuration with ServerManager."""

from salt import exceptions as _errors
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import b_resources as _resources
from saltext.iis.utils import b_site as _spec

__virtualname__ = "iis_site"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(site):
    """Return site settings and endpoints or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.get site=Lab
    """
    return _project(_read(site))


def _read(name):
    return _resources.lookup(_spec.READ, {"name": _resources.identifier(name)})


def _project(row):
    if row is None:
        return None
    if not isinstance(row.get("name"), str) or not row["name"] or not isinstance(row.get("state"), str):
        raise _errors.CommandExecutionError("Invalid IIS site observation")
    return {
        "site": row["name"], "site_id": _observed_id(row), "runtime_state": row["state"],
        "settings": _spec.grouped(row), "relations": _spec.relations(row.get("bindings")),
        "meta": {"view": "effective"},
    }


def _observed_id(row):
    value = row.get("site_id")
    if type(value) is not int or not 1 <= value <= 4294967295:
        raise _errors.CommandExecutionError("Cannot confirm site ID")
    return value


def _validate_runtime(runtime_state):
    if runtime_state not in (None, "Started", "Stopped"):
        raise _errors.SaltInvocationError("runtime_state must be Started or Stopped")


def set_(site, settings=None, site_id=None, initial_binding=None, runtime_state=None, test=False):
    """Return verified changes, or a plan with test=True. Creation requires
    settings.root_application.physical_path and initial_binding (HTTP).
    Existing endpoints stay unmanaged. Runtime follows configuration;
    a failed action does not roll back configuration.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.set site=Lab runtime_state=Started settings='{"root_application":{"physical_path":"C:/Lab"}}' initial_binding='{"protocol":"http","ip_address":"127.0.0.1","port":18080,"host_header":""}' test=True
    """
    desired = _spec.desired(settings, site_id, initial_binding)
    _backend.check_test(test)
    _validate_runtime(runtime_state)
    with _backend.locked():
        before = _read(site)
        if before is None and desired.get("physical_path") and desired["binding"]:
            if _backend.run(_spec.PREFLIGHT, {"name": site, "values": desired}) is not True:
                raise _errors.CommandExecutionError("Cannot confirm site ID or binding availability")
        expected_id = _observed_id(before) if before else None
        old = (before or {}).get("state")
        if runtime_state and before and old not in ("Started", "Stopped"):
            raise _errors.CommandExecutionError("Site is not in a stable state")
        flat, current = _resources.apply_locked(
            {"name": site}, desired, _read, _spec.WRITE, test, before,
            expected_id=expected_id,
        )
        if current is not None:
            actual_id = _observed_id(current)
            if expected_id and actual_id != expected_id:
                raise _errors.CommandExecutionError("IIS site changed during configuration")
        changes = _spec.changes(site, flat, before is None)
        if runtime_state:
            if not test:
                action = "start" if runtime_state == "Started" else "stop"
                try:
                    _perform(site, action, False, current)
                except _errors.CommandExecutionError:
                    if not changes:
                        raise
                    raise _backend.RuntimeFailure(changes) from None
            if old != runtime_state:
                changes["identity"] = {"site": site}
                changes["runtime_state"] = {"old": old, "new": runtime_state}
        return _backend.outcome(changes, test)


def list_():
    """Return a list of site dictionaries, including binding inventory.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.list
    """
    return [_project(row) for row in _resources.inventory(_spec.LIST, {})]


def test(site, settings=None, site_id=None, initial_binding=None, runtime_state=None):
    """Return whether the site exists with all requested settings. Binding is creation-only.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.test site=Lab runtime_state=Stopped settings='{"server_auto_start":false}'
    """
    desired = _spec.desired(settings, site_id, initial_binding)
    desired.pop("binding")
    _validate_runtime(runtime_state)
    if runtime_state:
        desired["state"] = runtime_state
    row = _read(site)
    return row is not None and not _resources.diff(row, desired)


def remove(site, test=False):
    """Return verified changes or preview removal including child configuration, not files.
    Unbind HTTPS certificates first. Ambiguous TLS ownership blocks removal.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.remove site=Lab test=True
    """
    _backend.check_test(test)
    with _backend.locked():
        row = _resources.lookup(_spec.OWNER, {"name": _resources.identifier(site)})
        if row is None:
            return _backend.outcome({}, test)
        site_id, owner = _observed_id(row), row.get("owner")
        if not isinstance(owner, str) or not owner or row.get("unsafe") is not False:
            raise _errors.CommandExecutionError("Cannot confirm safe site removal; check TLS ownership")
        if not test:
            payload = {"name": site, "site_id": site_id, "owner": owner}
            if _backend.run(_spec.REMOVE, payload) is not True or _read(site) is not None:
                raise _errors.CommandExecutionError("Site removal could not be verified")
        return _backend.outcome({"identity": {"site": site},
                                 "exists": {"old": True, "new": False}}, test)


def _action(name, action, test):
    _backend.check_test(test)
    with _backend.locked():
        current = _read(name)
        return _backend.outcome(_perform(name, action, test, current), test)


def _perform(name, action, test, current):
    before = (current or {}).get("state")
    if before not in ("Started", "Stopped"):
        raise _errors.CommandExecutionError("Site is absent or not in a stable state")
    target = "Stopped" if action == "stop" else "Started"
    if action == "restart":
        if before != "Started":
            raise _errors.CommandExecutionError("Restart requires a running site")
        changes = {"action": "restart"}
    elif before == target:
        return {}
    else:
        changes = {"runtime_state": {"old": before, "new": target}}
    if not test:
        site_id = _observed_id(current)
        payload = {"name": name, "before": before, "action": action, "site_id": site_id}
        if _backend.run(_spec.ACTION, payload) is not True:
            raise _errors.CommandExecutionError("IIS did not acknowledge the site action")
        after = _read(name)
        if not after or _observed_id(after) != site_id or after.get("state") != target:
            raise _errors.CommandExecutionError("Site action could not be verified")
    return dict(changes, identity={"site": name})


def start(site, test=False):
    """Start the site; return verified changes or preview with test=True.
    No action when already in the target state.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.start site=Lab test=True
    """
    return _action(site, "start", test)


def stop(site, test=False):
    """Stop the site; return verified changes or preview with test=True.
    No action when already in the target state.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.stop site=Lab test=True
    """
    return _action(site, "stop", test)


def restart(site, test=False):
    """Restart the site; return verified changes or preview with test=True.
    Requires a running site and interrupts traffic.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.restart site=Lab test=True
    """
    return _action(site, "restart", test)