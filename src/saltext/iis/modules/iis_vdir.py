"""Manage IIS vdir configuration with ServerManager."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import b_resources as _resources
from saltext.iis.utils import b_vdir as _spec

__virtualname__ = "iis_vdir"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site, application="/"):
    """Return non-root virtual directory dictionaries under the specified parent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.list site=Lab application=/shop
    """
    return _resources.inventory(_spec.LIST, _spec.parent(site, application))


def get(name, site, application="/"):
    """Return a non-root virtual directory dictionary or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.get site=Lab application=/shop name=/assets
    """
    return _resources.lookup(_spec.READ, _spec.identity(name, site, application))


def test(
    name, site, application="/", physical_path=None, allow_sub_dir_config=None,
):
    """Return whether the non-root virtual directory exists and matches requested settings.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.test site=Lab application=/shop name=/assets physical_path=C:/Lab/content
    """
    desired = _resources.options(_spec.FIELDS, locals())
    row = get(name, site, application)
    return row is not None and not _resources.diff(row, desired)


def set_(
    name, site, application="/", physical_path=None, allow_sub_dir_config=None, test=False,
):
    """Return verified changes, or a plan with test=True. Creation requires an
    existing parent and physical_path. No directories or pools are provisioned.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.set site=Lab application=/shop name=/assets physical_path=C:/Lab/content test=True
    """
    desired = _resources.options(_spec.FIELDS, locals())
    return _resources.apply(_spec.identity(name, site, application), desired, get, _spec.WRITE, test)


def remove(name, site, application="/", test=False):
    """Return verified changes or preview removal of non-root configuration, not files.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_vdir.remove site=Lab application=/shop name=/assets test=True
    """
    return _resources.remove(_spec.identity(name, site, application), get, _spec.REMOVE, test)
