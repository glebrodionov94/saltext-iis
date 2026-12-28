"""Read local IIS server diagnostics and inventory."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import server as _server

__virtualname__ = "iis_server"


def __virtual__():
    return _backend.virtual(__virtualname__)


def version():
    """Return the installed IIS version as a major.minor string, not a file build.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_server.version
    """
    return _server.version()


def info():
    """Return IIS version, site_count and application_pool_count, including stopped objects.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_server.info
    """
    return _server.info()


def features():
    """List enabled IIS-* optional features as name dictionaries, sorted by name.

    Requires elevated access to local DISM. Does not use WinRM.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_server.features
    """
    return _server.features()


def inventory(include=None):
    """Return local IIS inventory. Omit include for the default sections.

    See docs/inventory.md for section selectors and result fields.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_server.inventory
    """
    from saltext.iis.utils.inventory import collect

    return collect(include)
