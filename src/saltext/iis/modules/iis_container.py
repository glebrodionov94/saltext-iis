"""Manage selected properties on existing IIS containers."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_container as _resource

__virtualname__ = "iis_container"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(name, container, settings):
    """Read a list of supported fields as a mapping or None if absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.get name=DefaultAppPool container=AppPools settings='["queueLength"]'
    """
    return _resource.read(_resource.select(name, container, settings))


def set_(name, container, settings, test=False):
    """Return planned or verified changes; no explicit pool restart.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.set name=DefaultAppPool container=AppPools settings='{"queueLength":1000}' test=True
    """
    return _resource.apply(name, container, settings, test)