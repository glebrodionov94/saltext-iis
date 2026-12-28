"""Manage IIS site configuration with ServerManager."""

from salt import exceptions as _errors
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import b_resources as _resources
from saltext.iis.utils import b_site as _spec

__virtualname__ = "iis_site"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(name):
    """Return site settings and endpoints or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.get name=Lab
    """
    return _resources.lookup(_spec.READ, {"name": _resources.identifier(name)})


def _observed_id(row):
    value = row.get("site_id")
    if type(value) is not int or not 1 <= value <= 4294967295:
        raise _errors.CommandExecutionError("Cannot confirm site ID")
    return value


def _validate_runtime(runtime_state):
    if runtime_state not in (None, "Started", "Stopped"):
        raise _errors.SaltInvocationError("runtime_state must be Started or Stopped")


def set_(
    name, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None,
    site_id=None, server_auto_start=None, binding=None, test=False, runtime_state=None,
):
    """Return verified changes, or a plan with test=True. Creation requires
    physical_path and an explicit HTTP binding; existing endpoints stay unmanaged.
    runtime_state (Started or Stopped) is optional and independent of server_auto_start.
    Runtime changes follow configuration; a failed action does not roll back configuration.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.set name=Lab runtime_state=Started physical_path=C:/Lab binding='{"ip":"127.0.0.1","port":18080}' test=True
    """
    desired = _resources.options(_spec.FIELDS, locals())
    desired["binding"] = _spec.binding(binding) if binding is not None else None
    _backend.check_test(test)
    _validate_runtime(runtime_state)
    with _backend.locked():
        before = get(name)
        if before is None and desired.get("physical_path") and desired["binding"]:
            if _backend.run(_spec.PREFLIGHT, {"name": name, "values": desired}) is not True:
                raise _errors.CommandExecutionError("Cannot confirm site ID or binding availability")
        expected_id = _observed_id(before) if before else None
        old = (before or {}).get("state")
        if runtime_state and before and old not in ("Started", "Stopped"):
            raise _errors.CommandExecutionError("Site is not in a stable state")
        changes, current = _resources.apply_locked(
            {"name": name}, desired, get, _spec.WRITE, test, before,
            expected_id=expected_id,
        )
        if expected_id and _observed_id(current) != expected_id:
            raise _errors.CommandExecutionError("IIS site changed during configuration")
        if runtime_state:
            if not test:
                action = "start" if runtime_state == "Started" else "stop"
                _perform(name, action, False, current)
            if old != runtime_state:
                changes["runtime_state"] = {"old": old, "new": runtime_state}
        return {"changes": changes}


def list_():
    """Return a list of site dictionaries, including binding inventory.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.list
    """
    return _resources.inventory(_spec.LIST, {})


def test(
    name, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None,
    site_id=None, server_auto_start=None, binding=None, runtime_state=None,
):
    """Return whether the site exists with all requested settings. Binding is creation-only.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.test name=Lab runtime_state=Stopped server_auto_start=False
    """
    desired = _resources.options(_spec.FIELDS, locals())
    _validate_runtime(runtime_state)
    if runtime_state:
        desired["state"] = runtime_state
    if binding is not None:
        _spec.binding(binding)
    row = get(name)
    return row is not None and not _resources.diff(row, desired)


def remove(name, test=False):
    """Return verified changes or preview removal including child configuration, not files.
    Unbind HTTPS certificates first. Ambiguous TLS ownership blocks removal.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.remove name=Lab test=True
    """
    _backend.check_test(test)
    with _backend.locked():
        row = _resources.lookup(_spec.OWNER, {"name": _resources.identifier(name)})
        if row is None:
            return {"changes": {}}
        site_id, owner = _observed_id(row), row.get("owner")
        if not isinstance(owner, str) or not owner or row.get("unsafe") is not False:
            raise _errors.CommandExecutionError("Cannot confirm safe site removal; check TLS ownership")
        if not test:
            payload = {"name": name, "site_id": site_id, "owner": owner}
            if _backend.run(_spec.REMOVE, payload) is not True or get(name) is not None:
                raise _errors.CommandExecutionError("Site removal could not be verified")
        return {"changes": {"present": {"old": True, "new": False}}}


def _action(name, action, test):
    _backend.check_test(test)
    with _backend.locked():
        current = get(name)
        return _perform(name, action, test, current)


def _perform(name, action, test, current):
    before = (current or {}).get("state")
    if before not in ("Started", "Stopped"):
        raise _errors.CommandExecutionError("Site is absent or not in a stable state")
    target = "Stopped" if action == "stop" else "Started"
    if action == "restart":
        if before != "Started":
            raise _errors.CommandExecutionError("Restart requires a running site")
        changes = {"restarted": {"old": False, "new": True}}
    elif before == target:
        return {"changes": {}}
    else:
        changes = {"state": {"old": before, "new": target}}
    if not test:
        site_id = _observed_id(current)
        payload = {"name": name, "before": before, "action": action, "site_id": site_id}
        if _backend.run(_spec.ACTION, payload) is not True:
            raise _errors.CommandExecutionError("IIS did not acknowledge the site action")
        after = get(name)
        if not after or _observed_id(after) != site_id or after.get("state") != target:
            raise _errors.CommandExecutionError("Site action could not be verified")
    return {"changes": changes}


def start(name, test=False):
    """Start the site; return verified changes or preview with test=True.
    No action when already in the target state.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.start name=Lab test=True
    """
    return _action(name, "start", test)


def stop(name, test=False):
    """Stop the site; return verified changes or preview with test=True.
    No action when already in the target state.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.stop name=Lab test=True
    """
    return _action(name, "stop", test)


def restart(name, test=False):
    """Restart the site; return verified changes or preview with test=True.
    Requires a running site and interrupts traffic.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.restart name=Lab test=True
    """
    return _action(name, "restart", test)