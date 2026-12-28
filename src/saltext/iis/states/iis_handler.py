"""Declare an IIS handler mapping."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_handler"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(
    name, path=None, verb=None, site=None, type=None, modules=None,
    script_processor=None, pre_condition=None, require_access=None,
    resource_type=None, allow_path_info=None, response_buffer_limit=None, handler=None,
    application=None, configuration_scope="apphost", clear_inherited=None,
):
    """Use handler or name; new entries require path and verb.

    Local additions precede inherited handlers. For an existing application
    select apphost or delegated web_config. Only clear_inherited=True hides
    all inherited mappings. Existing local handlers are preserved.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-handler:
          iis_handler.present:
            - handler: Demo
            - path: '*.demo'
            - verb: GET
            - modules: StaticFileModule
    """
    return _backend.state(
        name, __opts__, __salt__["iis_handler.set"],
        name=name if handler is None else handler, path=path, verb=verb, site=site,
        type=type, modules=modules, script_processor=script_processor,
        pre_condition=pre_condition, require_access=require_access,
        resource_type=resource_type, allow_path_info=allow_path_info,
        response_buffer_limit=response_buffer_limit, application=application,
        configuration_scope=configuration_scope, clear_inherited=clear_inherited,
    )


def absent(name, handler=None, site=None, application=None, configuration_scope="apphost"):
    """Remove a local handler (defaults to name); inherited removals fail.

    With site and application select apphost or web_config. Preserve any clear.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-handler:
          iis_handler.absent:
            - handler: Demo
    """
    return _backend.state(
        name, __opts__, __salt__["iis_handler.remove"],
        name=name if handler is None else handler, site=site,
        **({"application": application, "configuration_scope": configuration_scope}
           if application is not None or configuration_scope != "apphost" else {}),
    )
