"""Declare server-wide IIS ISAPI/CGI restriction entries."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_isapi_cgi"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, path, settings=None):
    r"""Ensure a restriction exists. Creation requires an explicit boolean allowed.

    Omitted attributes are preserved. No writes on convergence or preview;
    pending preview returns result None.

    .. code-block:: yaml

        demo-restriction:
          iis_isapi_cgi.present:
            - path: 'C:\Demo\app.dll'
            - settings: {allowed: false}
    """
    return _backend.state(
        name, __opts__, __salt__["iis_isapi_cgi.set"], path=path,
        settings=settings,
    )


def absent(name, path):
    r"""Remove a restriction, leaving global unlisted policy unchanged.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        demo-restriction:
          iis_isapi_cgi.absent:
            - path: 'C:\Demo\app.dll'
    """
    return _backend.state(name, __opts__, __salt__["iis_isapi_cgi.remove"], path=path)
