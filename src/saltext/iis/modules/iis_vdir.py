"""Manage IIS vdir configuration with ServerManager."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import b_resources as _resources
from saltext.iis.utils import b_vdir as _spec

__virtualname__ = "iis_vdir"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site, application):
    """Return non-root virtual directory dictionaries under the specified parent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.list site=Lab application=/shop
    """
    parent = _spec.parent(site, application)
    return [_resources.child(row, _spec.FIELDS, parent)
            for row in _resources.inventory(_spec.LIST, parent)]


def _read(site, name, application):
    return _resources.lookup(_spec.READ, dict(site=site, name=name, application=application))


def get(site, application, path):
    """Return a non-root virtual directory dictionary or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.get site=Lab application=/shop path=/assets
    """
    identity = _spec.identity(path, site, application)
    return _resources.child(_read(**identity), _spec.FIELDS, identity)


def test(site, application, path, settings=None):
    """Return whether the non-root virtual directory exists and matches requested settings.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.test site=Lab application=/shop path=/assets settings='{"physical_path":"C:/Lab/content"}'
    """
    desired = _resources.options(_spec.FIELDS, settings)
    row = _read(**_spec.identity(path, site, application))
    return row is not None and not _resources.diff(row, desired)


def set_(site, application, path, settings=None, test=False):
    """Return verified changes, or a plan with test=True. Creation requires an
    existing parent and physical_path. No directories or pools are provisioned.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.set site=Lab application=/shop path=/assets settings='{"physical_path":"C:/Lab/content"}' test=True
    """
    desired = _resources.options(_spec.FIELDS, settings)
    return _resources.apply(_spec.identity(path, site, application), desired, _read, _spec.WRITE, test)


def remove(site, application, path, test=False):
    """Return verified changes or preview removal of non-root configuration, not files.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.remove site=Lab application=/shop path=/assets test=True
    """
    return _resources.remove(_spec.identity(path, site, application), _read, _spec.REMOVE, test)
