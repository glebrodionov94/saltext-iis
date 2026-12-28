"""Declare an IIS handler mapping."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_handler"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, handler=None, scope=None, settings=None, clear_inherited=None):
    """Use handler or name; new entries require path and verb.

    Local additions precede inherited handlers. For an existing application
    select apphost or delegated web_config. Only clear_inherited=True hides
    all inherited mappings. Existing local handlers are preserved.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-handler:
          iis_handler.present:
            - handler: Demo
            - settings:
                path: '*.demo'
                verb: [GET]
                modules: [StaticFileModule]
    """
    return _backend.state(
        name, __opts__, __salt__["iis_handler.set"],
        handler=name if handler is None else handler, scope=scope,
        settings=settings, clear_inherited=clear_inherited,
    )


def absent(name, handler=None, scope=None):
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
        handler=name if handler is None else handler, scope=scope,
    )
