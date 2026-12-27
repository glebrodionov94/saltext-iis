"""Manage static content MIME mappings at server or site scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_mimetype as _resource

__virtualname__ = "iis_mimetype"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(extension, site=None):
    """Return the effective mapping dict or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.get extension=.webp
    """
    return _resource.read(_resource.target(extension, site))


def test(extension, mime_type, site=None):
    """Return whether the effective mapping matches, ignoring case.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.test extension=.webp mime_type=image/webp
    """
    desired = _resource.mapping(extension, mime_type)
    return not _resource.plan(get(extension, site), desired)


def set_(extension, mime_type, site=None, test=False):
    """Return planned or verified mapping changes; omit site for server scope.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.set extension=.webp mime_type=image/webp test=True
    """
    return _resource.apply(_resource.target(extension, site), _resource.mapping(extension, mime_type), test)


def remove(extension, site=None, test=False):
    """Return planned or verified removal changes, regardless of current MIME type.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.remove extension=.webp test=True
    """
    return _resource.apply(_resource.target(extension, site), None, test)
