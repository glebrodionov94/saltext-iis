"""Manage Allow/Deny feature delegation at an AppHost scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_config as _config
from saltext.iis.utils import d_delegation as _resource

__virtualname__ = "iis_delegation"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(scope=None):
    """Return delegation policy for supported sections in section name order.

    Each row matches get. Omit scope for the server. No section content is read.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.list scope='{"site":"Default Web Site"}'
    """
    scope, location = _config.apphost(scope)
    return [_resource.project(row["section"], scope, row) for row in _resource.inventory(location)]


def get(section, scope=None):
    """Read effective settings.override_mode and raw meta.override_mode and meta.locked.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.get section=system.webServer/directoryBrowse
    """
    scope, location = _config.apphost(scope)
    return _resource.project(section, scope, _resource.read(_resource.target(section, location)))


def test(section, settings, scope=None):
    """Return whether effective policy matches, even if inherited.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.test section=system.webServer/directoryBrowse settings='{"override_mode":"Deny"}'
    """
    mode = _resource.requested(settings)
    current = get(section, scope)["settings"]["override_mode"]
    return mode is None or mode == current


def set_(section, settings, scope=None, test=False):
    """Return planned or verified delegation changes. Allow grants child control.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.set section=system.webServer/directoryBrowse settings='{"override_mode":"Deny"}' test=True
    """
    scope, location = _config.apphost(scope)
    changes = _resource.apply(section, _resource.requested(settings), location, test)["changes"]
    if changes:
        changes["identity"] = {"section": section, "scope": scope}
    return _backend.outcome(changes, test)
