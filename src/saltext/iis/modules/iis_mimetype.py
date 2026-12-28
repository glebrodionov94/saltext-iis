"""Manage static content MIME mappings at server or site scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_mimetype as _resource

__virtualname__ = "iis_mimetype"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site=None):
    """Return effective MIME mapping dictionaries or [] for an empty collection.

    Omit site for server scope. A site includes inherited AppHost mappings.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.list
        salt '*' iis_mimetype.list site=Demo
    """
    return _resource.inventory(site)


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
    """Return planned or verified mapping changes; server keys are read-only at sites.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.set extension=.webp mime_type=image/webp test=True
    """
    return _resource.apply(_resource.target(extension, site), _resource.mapping(extension, mime_type), test)


def remove(extension, site=None, test=False):
    """Return planned or verified removal changes, inherited removals fail.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_mimetype.remove extension=.webp test=True
    """
    return _resource.apply(_resource.target(extension, site), None, test)
