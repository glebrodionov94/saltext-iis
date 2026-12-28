"""Manage one case-sensitive IIS handler name at server, site or application scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_handler as _resource

__virtualname__ = "iis_handler"
__func_alias__ = {"set_": "set", "list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(site=None, application=None, configuration_scope="apphost"):
    """Return handler dicts in IIS order, or an empty list.

    AppHost includes inherited mappings. With site and application,
    web_config lists local additions only. Unsupported mappings return
    just name and supported=False, never processor arguments.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.list site=Example application=/demo configuration_scope=web_config
    """
    return _resource.inventory(site, application, configuration_scope)


def get(name, site=None, application=None, configuration_scope="apphost"):
    """Return a handler dict or None. Processor arguments are unsupported.

    With site and application, apphost includes inherited AppHost entries;
    web_config reads only the application's local file.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.get name=Demo
    """
    payload = _resource.target(name, site, application, configuration_scope)
    return _resource.project(_resource.read(payload))


def test(
    name, path=None, verb=None, site=None, type=None, modules=None,
    script_processor=None, pre_condition=None, require_access=None,
    resource_type=None, allow_path_info=None, response_buffer_limit=None,
    application=None, configuration_scope="apphost", clear_inherited=None,
):
    """Return whether the named handler exists and supplied attributes match.

    At application scope, clear_inherited=True also requires a local clear.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.test name=Demo path='*.demo' verb=GET modules=StaticFileModule
    """
    desired = _resource.settings(
        name, path, verb, type, modules, script_processor, pre_condition,
        require_access, resource_type, allow_path_info, response_buffer_limit,
    )
    return _resource.matches(
        _resource.target(name, site, application, configuration_scope, clear_inherited), desired,
    )


def set_(
    name, path=None, verb=None, site=None, type=None, modules=None,
    script_processor=None, pre_condition=None, require_access=None,
    resource_type=None, allow_path_info=None, response_buffer_limit=None, test=False,
    application=None, configuration_scope="apphost", clear_inherited=None,
):
    """Return planned or verified changes. Creation needs path and verb.

    Site additions precede inherited mappings. Server names are read-only at a site.
    Specify site and application for apphost or a delegated web_config file.
    Only clear_inherited=True hides all inherited entries, preserving local ones.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.set name=Demo path='*.demo' verb=GET modules=StaticFileModule test=True
    """
    desired = _resource.settings(
        name, path, verb, type, modules, script_processor, pre_condition,
        require_access, resource_type, allow_path_info, response_buffer_limit,
    )
    payload = _resource.target(name, site, application, configuration_scope, clear_inherited)
    return _resource.apply(payload, desired, test)


def remove(name, site=None, test=False, application=None, configuration_scope="apphost"):
    """Return planned or verified removal changes. Inherited names are read-only.

    With site and application select apphost or web_config. Preserve any clear.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.remove name=Demo test=True
    """
    return _resource.apply(_resource.target(name, site, application, configuration_scope), None, test)
