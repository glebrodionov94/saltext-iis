"""Manage FastCGI handlers without deleting shared server endpoints."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_module as _resource

__virtualname__ = "iis_module"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(scope=None):
    """Return FastCgiModule mappings in IIS order, or an empty list.

    Site results include inherited mappings. Supported rows include the
    argument-free endpoint status. Unsupported mappings return only the key
    and meta.supported=False, including rows with an empty processor path
    or duplicate verbs. Unreferenced endpoints are not listed.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.list scope='{"site":"Example"}'
    """
    return _resource.inventory(scope)


def get(module, scope=None):
    r"""Return FastCGI details or None; conflicting handler types raise.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.get module=Demo
    """
    payload = _resource.target(module, scope)
    return _resource.project(_resource.read(payload), payload["scope"])


def test(module, scope=None, settings=None):
    r"""Return whether the mapping and server endpoint both match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.test module=Demo settings='{"path":"C:\\Tools\\demo.exe","request_path":"*.demo","verb":["GET"]}'
    """
    desired = _resource.settings(module, settings)
    payload = _resource.target(module, scope, desired)
    return not _resource.plan(_resource.read(payload), desired)


def set_(module, scope=None, settings=None, test=False):
    r"""Return planned or verified changes. Path must not include arguments.

    Inherited handlers are read-only, including endpoint repairs. Creation
    needs settings.path, request_path and verb. Registering a missing
    endpoint always requires an explicit settings.path.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.set module=Demo settings='{"path":"C:\\Tools\\demo.exe","request_path":"*.demo","verb":["GET"]}' test=True
    """
    desired = _resource.settings(module, settings)
    payload = _resource.target(module, scope, desired)
    return _resource.apply(payload, desired, test)


def remove(module, scope=None, test=False):
    r"""Return handler removal changes only. Shared endpoints are retained.

    Removal of inherited mappings is refused.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_module.remove module=Demo test=True
    """
    return _resource.apply(_resource.target(module, scope), None, test)
