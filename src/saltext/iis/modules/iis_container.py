"""Manage selected properties on existing IIS containers."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_container as _resource

__virtualname__ = "iis_container"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(container, container_name, fields=None):
    """Read all or selected effective fields as nested settings, or None if absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.get container=AppPools container_name=DefaultAppPool fields='["queue_length"]'
    """
    row = _resource.read(_resource.selection(container, container_name, fields))
    if row is None:
        return None
    return {"container": container, "container_name": container_name,
            "settings": _resource.project(container, row), "meta": {"view": "effective"}}


def test(container, container_name, settings):
    """Return True if all settings in the mapping match.
    Ignore unspecified fields. A missing site or application pool returns False.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.test container=AppPools container_name=DefaultAppPool settings='{"queue_length":1000}'
    """
    values = _resource.requested(container, settings)
    if not values:
        return _resource.exists(container, container_name)
    target = _resource.select(container_name, container, values, write=True)
    return _resource.read(target) == values


def set_(container, container_name, settings, test=False):
    """Return planned or verified changes; no explicit pool restart.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_container.set container=AppPools container_name=DefaultAppPool settings='{"queue_length":1000}' test=True
    """
    return _backend.outcome(_resource.update(container, container_name, settings, test), test)