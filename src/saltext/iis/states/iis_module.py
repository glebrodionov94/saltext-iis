"""Declare a FastCGI handler and endpoint."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_module"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, module=None, scope=None, settings=None):
    r"""Use module or name as the FastCGI handler identity.

    Local additions precede inherited mappings. Changes to inherited names fail.
    New mappings require path, request_path and verb in settings. Repairs of
    missing server endpoints require an explicit settings.path.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-module:
          iis_module.present:
            - module: Demo
            - settings:
                path: 'C:\Tools\demo.exe'
                request_path: '*.demo'
                verb: [GET, POST]
    """
    return _backend.state(
        name, __opts__, __salt__["iis_module.set"],
        module=name if module is None else module, scope=scope, settings=settings,
    )


def absent(name, module=None, scope=None):
    """Remove only the local handler; inherited removals fail. Endpoints are retained.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-module:
          iis_module.absent:
            - module: Demo
    """
    return _backend.state(
        name, __opts__, __salt__["iis_module.remove"],
        module=name if module is None else module, scope=scope,
    )
