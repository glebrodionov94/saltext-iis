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
    return _resources.inventory(_spec.LIST, {"site": _resources.identifier(site)})


def get(name, site):
    """Return a non-root application dictionary or None when absent.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.get site=Lab name=/shop
    """
    return _resources.lookup(_spec.READ, _spec.identity(name, site))


def test(
    name, site, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None,
):
    """Return whether the non-root application exists and matches requested settings.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.test site=Lab name=/shop physical_path=C:/Lab/content
    """
    desired = _resources.options(_spec.FIELDS, locals())
    row = get(name, site)
    return row is not None and not _resources.diff(row, desired)


def set_(
    name, site, physical_path=None, application_pool=None, enabled_protocols=None,
    preload_enabled=None, service_auto_start_enabled=None, service_auto_start_provider=None, test=False,
):
    """Return verified changes, or a plan with test=True. Creation requires an
    existing parent and physical_path. No directories or pools are provisioned.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.set site=Lab name=/shop physical_path=C:/Lab/content test=True
    """
    desired = _resources.options(_spec.FIELDS, locals())
    return _resources.apply(_spec.identity(name, site), desired, get, _spec.WRITE, test)


def remove(name, site, test=False):
    """Return verified changes or preview removal of non-root configuration, not files.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_application.remove site=Lab name=/shop test=True
    """
    return _resources.remove(_spec.identity(name, site), get, _spec.REMOVE, test)
