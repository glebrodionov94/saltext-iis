"""Manage keyed request-filtering entries in AppHost."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_config_collection as _resource

__virtualname__ = "iis_config_collection"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(collection, key, location=None):
    """Return an effective entry with local ownership flag, or None.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.get collection=verbs key=TRACE
    """
    return _resource.read(_resource.selector(collection, key, location))


def test(collection, key, allowed=None, location=None):
    """Return whether an effective entry matches, including inherited entries.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.test collection=verbs key=TRACE allowed=False
    """
    target = _resource.selector(collection, key, location)
    new = _resource.desired(target, allowed)
    return _resource.matches(_resource.read(target), new)


def set_(collection, key, allowed=None, location=None, test=False):
    """Plan or verify one local entry; omit allowed for hiddenSegments.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.set collection=verbs key=TRACE allowed=False test=True
    """
    target = _resource.selector(collection, key, location)
    return _resource.apply(target, _resource.desired(target, allowed), test)


def remove(collection, key, location=None, test=False):
    """Plan or verify deletion of one local, unshadowed entry.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.remove collection=verbs key=TRACE test=True
    """
    target = _resource.selector(collection, key, location)
    return _resource.apply(target, None, test)
