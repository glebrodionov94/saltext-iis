"""Manage server-level IIS ISAPI/CGI restrictions by processor path."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import isapi_cgi as _resource

__virtualname__ = "iis_isapi_cgi"
__func_alias__ = {"list_": "list", "set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_():
    """Return restriction dictionaries in IIS order, excluding global flags.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.list
    """
    return [_resource.project(row) for row in _resource.inventory()]


def get(path):
    r"""Return one restriction or None by case-insensitive absolute processor path.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.get path='C:\Demo\app.dll'
    """
    return _resource.project(_resource.read(path))


def test(path, settings=None):
    r"""Return whether the entry exists and all supplied fields match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.test path='C:\Demo\app.dll' settings='{"allowed":false}'
    """
    desired = _resource.requested(settings)
    row = _resource.read(path)
    return row is not None and all(row[k] == v for k, v in desired.items())


def set_(path, settings=None, test=False):
    r"""Return planned or verified changes. Creation requires explicit allowed.

    Omitted attributes are preserved. Empty strings clear text fields.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.set path='C:\Demo\app.dll' settings='{"allowed":false}' test=True
    """
    return _change(path, _resource.requested(settings), test)


def remove(path, test=False):
    r"""Return planned or verified removal changes. Unlisted policy then applies.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.remove path='C:\Demo\app.dll' test=True
    """
    return _change(path, None, test)


def allow(path, test=False):
    r"""Return planned or verified changes to allow an existing restriction only.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.allow path='C:\Demo\app.dll' test=True
    """
    return _change(path, {"allowed": True}, test, existing_only=True)


def deny(path, test=False):
    r"""Return planned or verified changes to deny an existing restriction only.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_isapi_cgi.deny path='C:\Demo\app.dll' test=True
    """
    return _change(path, {"allowed": False}, test, existing_only=True)


def _change(path, values, test, existing_only=False):
    delta = _resource.apply(path, values, test, existing_only=existing_only)["changes"]
    return _backend.outcome(_resource.changes(path, delta), test)
