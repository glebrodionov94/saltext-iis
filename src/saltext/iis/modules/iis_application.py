"""Manage IIS application configuration with ServerManager."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import b_resources as _resources
from saltext.iis.utils import b_application as _spec

__virtualname__ = "iis_application"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site):
    """Return non-root application dictionaries under the specified parent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.list site=Lab
    """
    parent = {"site": _resources.identifier(site)}
    return [_resources.child(row, _spec.FIELDS, parent)
            for row in _resources.inventory(_spec.LIST, parent)]


def _read(site, name):
    return _resources.lookup(_spec.READ, dict(site=site, name=name))


def get(site, path):
    """Return a non-root application dictionary or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.get site=Lab path=/shop
    """
    identity = _spec.identity(path, site)
    return _resources.child(_read(**identity), _spec.FIELDS, identity)


def test(site, path, settings=None):
    """Return whether the non-root application exists and matches requested settings.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.test site=Lab path=/shop settings='{"physical_path":"C:/Lab/content"}'
    """
    desired = _resources.options(_spec.FIELDS, settings)
    row = _read(**_spec.identity(path, site))
    return row is not None and not _resources.diff(row, desired)


def set_(site, path, settings=None, test=False):
    """Return verified changes, or a plan with test=True. Creation requires an
    existing parent and physical_path. No directories or pools are provisioned.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.set site=Lab path=/shop settings='{"physical_path":"C:/Lab/content"}' test=True
    """
    desired = _resources.options(_spec.FIELDS, settings)
    return _resources.apply(_spec.identity(path, site), desired, _read, _spec.WRITE, test)


def remove(site, path, test=False):
    """Return verified changes or preview removal of non-root configuration, not files.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.remove site=Lab path=/shop test=True
    """
    return _resources.remove(_spec.identity(path, site), _read, _spec.REMOVE, test)
