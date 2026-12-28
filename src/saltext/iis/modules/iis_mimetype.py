"""Manage static content MIME mappings at server or site scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_mimetype as _resource

__virtualname__ = "iis_mimetype"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(scope=None):
    """Return effective MIME mapping dictionaries or [] for an empty collection.

    Omit scope for the server. A site includes inherited AppHost mappings.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.list
        salt '*' iis_mimetype.list scope='{"site":"Demo"}'
    """
    return _resource.inventory(scope)


def get(extension, scope=None):
    """Return the effective mapping dict or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.get extension=.webp
    """
    payload = _resource.target(extension, scope)
    return _resource.project(_resource.read(payload), payload["scope"])


def test(extension, scope=None, settings=None):
    """Return whether the effective mapping matches, ignoring case.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.test extension=.webp settings='{"mime_type":"image/webp"}'
    """
    desired = _resource.mapping(extension, settings)
    payload = _resource.target(extension, scope)
    return not _resource.plan(_resource.read(payload), desired)


def set_(extension, scope=None, settings=None, test=False):
    """Return planned or verified mapping changes; server keys are read-only at sites.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.set extension=.webp settings='{"mime_type":"image/webp"}' test=True
    """
    desired = _resource.mapping(extension, settings)
    payload = _resource.target(extension, scope)
    return _resource.apply(payload, desired, test)


def remove(extension, scope=None, test=False):
    """Return planned or verified removal changes, inherited removals fail.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.remove extension=.webp test=True
    """
    return _resource.apply(_resource.target(extension, scope), None, test)
