"""Manage FastCGI handlers without deleting shared server endpoints."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_module as _resource

__virtualname__ = "iis_module"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site=None):
    """Return FastCgiModule mappings in IIS order, or an empty list.

    Site results include inherited mappings. Supported rows include the
    argument-free endpoint status. Unsupported mappings return only name
    and supported=False. Unreferenced endpoints are not listed.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.list site=Example
    """
    return _resource.inventory(site)


def get(name, site=None):
    r"""Return FastCGI details or None; conflicting handler types raise.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.get name=Demo
    """
    return _resource.project(_resource.read(_resource.target(name, site)))


def test(name, path, request_path, verb, site=None, module_type="FastCgiModule"):
    r"""Return whether the mapping and server endpoint both match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.test name=Demo path='C:\Tools\demo.exe' request_path='*.demo' verb=GET
    """
    desired = _resource.settings(name, path, request_path, verb, module_type)
    payload = _resource.target(name, site, desired)
    return not _resource.plan(_resource.read(payload), desired)


def set_(name, path, request_path, verb, site=None, module_type="FastCgiModule", test=False):
    r"""Return planned or verified changes. Path must not include arguments.

    Inherited handlers are read-only, including endpoint repairs.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.set name=Demo path='C:\Tools\demo.exe' request_path='*.demo' verb=GET test=True
    """
    desired = _resource.settings(name, path, request_path, verb, module_type)
    payload = _resource.target(name, site, desired)
    return _resource.apply(payload, desired, test)


def remove(name, site=None, test=False):
    r"""Return handler removal changes only. Shared endpoints are retained.

    Removal of inherited mappings is refused.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.remove name=Demo test=True
    """
    return _resource.apply(_resource.target(name, site), None, test)
