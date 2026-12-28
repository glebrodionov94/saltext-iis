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


def test(name, container, settings):
    """Return True if all settings in the non-empty mapping match.
    Ignore unspecified fields. A missing site or application pool returns False.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.test name=DefaultAppPool container=AppPools settings='{"queueLength":1000}'
    """
    target = _resource.select(name, container, settings, write=True)
    return _resource.read(target) == settings


def set_(name, container, settings, test=False):
    """Return planned or verified changes; no explicit pool restart.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.set name=DefaultAppPool container=AppPools settings='{"queueLength":1000}' test=True
    """
    return _resource.apply(name, container, settings, test)