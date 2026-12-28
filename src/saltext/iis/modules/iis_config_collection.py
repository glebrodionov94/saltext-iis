"""Manage keyed request-filtering entries in AppHost."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_config as _config
from saltext.iis.utils import d_config_collection as _resource

__virtualname__ = "iis_config_collection"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(collection, scope=None):
    """Return effective request-filtering entries in IIS order, or an empty list.

    Use verbs, fileExtensions, hiddenSegments or headerLimits. Each row
    matches get, including the conservative meta.local ownership flag.
    Omit scope for the server.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.list collection=verbs scope='{"site":"Default Web Site"}'
    """
    scope, location = _config.apphost(scope)
    return [_resource.project(collection, scope, row) for row in _resource.inventory(collection, location)]


def get(collection, key, scope=None):
    """Return an effective entry with local ownership flag, or None.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.get collection=verbs key=TRACE
    """
    scope, location = _config.apphost(scope)
    row = _resource.read(_resource.selector(collection, key, location))
    return _resource.project(collection, scope, row)


def test(collection, key, settings=None, scope=None):
    """Return whether an effective entry matches, including inherited entries.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.test collection=verbs key=TRACE settings='{"allowed":false}'
    """
    _, location = _config.apphost(scope)
    target = _resource.selector(collection, key, location)
    new = _resource.requested(target, settings)
    return _resource.matches(_resource.read(target), new)


def set_(collection, key, settings=None, scope=None, test=False):
    """Plan or verify one local entry; use size_limit in bytes for headerLimits.

    Pass allowed only for verbs and fileExtensions. Omit both for hiddenSegments.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.set collection=headerLimits key=Cookie settings='{"size_limit":8192}' test=True
    """
    scope, location = _config.apphost(scope)
    target = _resource.selector(collection, key, location)
    delta = _resource.apply(target, _resource.requested(target, settings), test)["changes"]
    return _backend.outcome(_resource.changes(target, scope, delta), test)


def remove(collection, key, scope=None, test=False):
    """Plan or verify deletion of one local, unshadowed entry.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config_collection.remove collection=verbs key=TRACE test=True
    """
    scope, location = _config.apphost(scope)
    target = _resource.selector(collection, key, location)
    delta = _resource.apply(target, None, test)["changes"]
    return _backend.outcome(_resource.changes(target, scope, delta), test)
