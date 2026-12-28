"""Manage Allow/Deny feature delegation at an AppHost scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_delegation as _resource

__virtualname__ = "iis_delegation"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(location=None):
    """Return delegation policy for supported sections in section name order.

    Each row adds section to the fields returned by get. Omit location
    for server scope. This does not read section content.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.list location='Default Web Site'
    """
    return _resource.inventory(location)


def get(section, location=None):
    """Read override_mode, effective mode and locked flag.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.get section=system.webServer/directoryBrowse
    """
    return _resource.read(_resource.target(section, location))


def test(section, override_mode, location=None):
    """Return whether effective policy matches, even if inherited.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.test section=system.webServer/directoryBrowse override_mode=Deny
    """
    return _resource.mode(override_mode) == get(section, location)["effective"]


def set_(section, override_mode, location=None, test=False):
    """Return planned or verified delegation changes. Allow grants child control.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_delegation.set section=system.webServer/directoryBrowse override_mode=Deny test=True
    """
    return _resource.apply(section, override_mode, location, test)
