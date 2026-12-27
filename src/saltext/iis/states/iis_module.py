"""Declare a FastCGI handler and endpoint."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_module"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, path, request_path, verb, site=None, module_type="FastCgiModule", module=None):
    r"""Use module or name as the FastCGI handler identity.

    Local additions precede inherited mappings. Changes to inherited names fail.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-module:
          iis_module.present:
            - module: Demo
            - path: 'C:\Tools\demo.exe'
            - request_path: '*.demo'
            - verb: [GET, POST]
    """
    return _backend.state(
        name, __opts__, __salt__["iis_module.set"],
        name=name if module is None else module, path=path, request_path=request_path,
        verb=verb, site=site, module_type=module_type,
    )


def absent(name, module=None, site=None):
    """Remove only the local handler; inherited removals fail. Endpoints are retained.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-module:
          iis_module.absent:
            - module: Demo
    """
    return _backend.state(
        name, __opts__, __salt__["iis_module.remove"],
        name=name if module is None else module, site=site,
    )
