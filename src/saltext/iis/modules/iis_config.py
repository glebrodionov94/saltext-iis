"""Manage allowlisted typed settings at AppHost server or site/application scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_config as _resource

__virtualname__ = "iis_config"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(section, attribute, location=None):
    """Return an effective attribute mapping, including inherited values.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.get section=system.webServer/directoryBrowse attribute=enabled
    """
    return get_many({_resource.field(section, attribute): [attribute]}, location)[section]


def test(section, attribute, value, location=None):
    """Return whether the effective typed value matches.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.test section=system.webServer/directoryBrowse attribute=enabled value=False
    """
    settings = {_resource.field(section, attribute): {attribute: value}}
    return _resource.read(_resource.validate(settings, True), location) == settings


def set_(section, attribute, value, location=None, test=False):
    """Return planned or verified changes; never clear inherited values.

    Use native booleans for flags and unsigned 32-bit integers (bytes) for
    requestLimits.maxAllowedContentLength, requestLimits.maxUrl and
    requestLimits.maxQueryString under system.webServer/security/requestFiltering.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.set section=system.webServer/security/requestFiltering attribute=requestLimits.maxUrl value=4096 test=True
    """
    return set_many({_resource.field(section, attribute): {attribute: value}}, location, test)


def get_many(settings, location=None):
    """Read a section-to-list selection into nested dictionaries.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.get_many settings='{"system.webServer/directoryBrowse":["enabled"]}'
    """
    return _resource.read(_resource.validate(settings, False), location)


def set_many(settings, location=None, test=False):
    """Return planned or verified changes for nested section mappings in one commit.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.set_many settings='{"system.webServer/directoryBrowse":{"enabled":false}}' test=True
    """
    return _resource.apply(settings, location, test)
