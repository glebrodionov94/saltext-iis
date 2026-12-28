"""Manage allowlisted typed settings at AppHost server or site/application scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import d_config as _resource

__virtualname__ = "iis_config"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(section, attribute, scope=None):
    """Return the scope, section, attribute and effective value, including inherited values.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.get section=system.webServer/directoryBrowse attribute=enabled
    """
    result = get_many({_resource.field(section, attribute): [attribute]}, scope)
    return {"scope": result["scope"], "section": section, "attribute": attribute,
            "value": result["settings"][section][attribute], "meta": result["meta"]}


def test(section, attribute, value, scope=None):
    """Return whether the effective typed value matches.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.test section=system.webServer/directoryBrowse attribute=enabled value=False
    """
    settings = {_resource.field(section, attribute): {attribute: value}}
    _, location = _resource.apphost(scope)
    return _resource.read(_resource.validate(settings, True), location) == settings


def set_(section, attribute, value, scope=None, test=False):
    """Return planned or verified changes; never clear inherited values.

    Use native booleans for flags and unsigned 32-bit integers (bytes) for
    requestLimits.maxAllowedContentLength, requestLimits.maxUrl and
    requestLimits.maxQueryString under system.webServer/security/requestFiltering.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.set section=system.webServer/security/requestFiltering attribute=requestLimits.maxUrl value=4096 test=True
    """
    scope, location = _resource.apphost(scope)
    settings = {_resource.field(section, attribute): {attribute: value}}
    delta = _resource.apply(settings, location, test)["changes"]
    changes = {}
    if delta:
        changes = {"identity": {"scope": scope, "section": section, "attribute": attribute},
                   "value": delta[f"{section}/{attribute}"]}
    return _backend.outcome(changes, test)


def get_many(fields, scope=None):
    """Read a section-to-list selection into nested dictionaries.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.get_many fields='{"system.webServer/directoryBrowse":["enabled"]}'
    """
    scope, location = _resource.apphost(scope)
    values = _resource.read(_resource.validate(fields, False), location)
    return {"scope": scope, "settings": values, "meta": {"view": "effective"}}


def set_many(settings, scope=None, test=False):
    """Return planned or verified changes for nested section mappings in one commit.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_config.set_many settings='{"system.webServer/directoryBrowse":{"enabled":false}}' test=True
    """
    scope, location = _resource.apphost(scope)
    delta = _resource.apply(settings, location, test)["changes"]
    return _backend.outcome(_resource.batch_changes(scope, delta), test)