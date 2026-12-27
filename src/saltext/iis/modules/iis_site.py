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


def set_(
    name, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None,
    site_id=None, server_auto_start=None, binding=None, test=False,
):
    """Return verified changes, or a plan with test=True. Creation requires
    physical_path and an explicit HTTP binding; existing endpoints stay unmanaged.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.set name=Lab physical_path=C:/Lab binding='{"ip":"127.0.0.1","port":18080}' test=True
    """
    desired = _resources.options(_spec.FIELDS, locals())
    desired["binding"] = _spec.binding(binding) if binding is not None else None
    return _resources.apply({"name": name}, desired, get, _spec.WRITE, test)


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
    site_id=None, server_auto_start=None, binding=None,
):
    """Return whether the site exists with all requested settings. Binding is creation-only.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.test name=Lab server_auto_start=False
    """
    desired = _resources.options(_spec.FIELDS, locals())
    if binding is not None:
        _spec.binding(binding)
    row = get(name)
    return row is not None and not _resources.diff(row, desired)


def remove(name, test=False):
    """Return verified changes or preview removal including child configuration, not files.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site.remove name=Lab test=True
    """
    return _resources.remove({"name": name}, get, _spec.REMOVE, test)


def _action(name, action, test):
    _backend.check_test(test)
    with _backend.locked():
        current = get(name)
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
            payload = {"name": name, "before": before, "action": action}
            if (_backend.run(_spec.ACTION, payload) is not True
                    or (get(name) or {}).get("state") != target):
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
