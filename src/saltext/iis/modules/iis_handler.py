"""Manage one case-sensitive IIS handler name at server, site or application scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_handler as _resource

__virtualname__ = "iis_handler"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(scope=None):
    """Return handler dicts in IIS order, or an empty list.

    AppHost includes inherited mappings. With site and application,
    web_config lists local additions only. Unsupported mappings return
    just the key and meta.supported=False, never processor arguments.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.list scope='{"site":"Example","application":"/demo","configuration_scope":"web_config"}'
    """
    return _resource.inventory(scope)


def get(handler, scope=None):
    """Return a handler dict or None. Processor arguments are unsupported.

    With site and application, apphost includes inherited AppHost entries;
    web_config reads only local additions. A remove directive without a
    replacement returns None. Empty modules and duplicate verbs raise.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.get handler=Demo
    """
    payload = _resource.target(handler, scope)
    return _resource.project(_resource.read(payload), payload["scope"])


def test(handler, scope=None, settings=None, clear_inherited=None):
    """Return whether the named handler exists and supplied attributes match.

    At application scope, clear_inherited=True also requires a local clear.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.test handler=Demo settings='{"path":"*.demo","verb":["GET"],"modules":["StaticFileModule"]}'
    """
    desired = _resource.settings(handler, settings)
    payload = _resource.target(handler, scope, clear_inherited)
    return _resource.matches(payload, desired)


def set_(handler, scope=None, settings=None, clear_inherited=None, test=False):
    """Return planned or verified changes. Creation needs path and verb.

    Site additions precede inherited mappings. Server names are read-only at a site.
    Specify site and application for apphost or a delegated web_config file.
    Only clear_inherited=True hides all inherited entries, preserving local ones.
    In web_config a local remove blocks creation, not edits to an existing
    replacement addition.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.set handler=Demo settings='{"path":"*.demo","verb":["GET"],"modules":["StaticFileModule"]}' test=True
    """
    desired = _resource.settings(handler, settings)
    payload = _resource.target(handler, scope, clear_inherited)
    return _resource.apply(payload, desired, test)


def remove(handler, scope=None, test=False):
    """Return planned or verified removal changes. Inherited names are read-only.

    With site and application select apphost or web_config. Preserve any clear.
    In web_config only the local addition is removed, never a remove directive.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.remove handler=Demo test=True
    """
    return _resource.apply(_resource.target(handler, scope), None, test)
