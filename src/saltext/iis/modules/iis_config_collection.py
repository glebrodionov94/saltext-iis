"""Manage keyed request-filtering entries in AppHost."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_config_collection as _resource

__virtualname__ = "iis_config_collection"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(collection, location=None):
    """Return effective request-filtering entries in IIS order, or an empty list.

    Use verbs, fileExtensions, hiddenSegments or headerLimits. Each row
    matches get, including the conservative local ownership flag. Omit
    location for server scope.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.list collection=verbs location='Default Web Site'
    """
    return _resource.inventory(collection, location)


def get(collection, key, location=None):
    """Return an effective entry with local ownership flag, or None.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.get collection=verbs key=TRACE
    """
    return _resource.read(_resource.selector(collection, key, location))


def test(collection, key, allowed=None, location=None, size_limit=None):
    """Return whether an effective entry matches, including inherited entries.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.test collection=verbs key=TRACE allowed=False
    """
    target = _resource.selector(collection, key, location)
    new = _resource.desired(target, allowed, size_limit)
    return _resource.matches(_resource.read(target), new)


def set_(collection, key, allowed=None, location=None, test=False, size_limit=None):
    """Plan or verify one local entry; use size_limit in bytes for headerLimits.

    Pass allowed only for verbs and fileExtensions. Omit both for hiddenSegments.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.set collection=headerLimits key=Cookie size_limit=8192 test=True
    """
    target = _resource.selector(collection, key, location)
    return _resource.apply(target, _resource.desired(target, allowed, size_limit), test)


def remove(collection, key, location=None, test=False):
    """Plan or verify deletion of one local, unshadowed entry.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.remove collection=verbs key=TRACE test=True
    """
    target = _resource.selector(collection, key, location)
    return _resource.apply(target, None, test)
