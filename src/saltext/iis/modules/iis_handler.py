"""Manage one case-sensitive IIS handler name at server or site scope."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_handler as _resource

__virtualname__ = "iis_handler"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get(name, site=None):
    """Return a handler dict or None. Processor arguments are unsupported.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.get name=Demo
    """
    return _resource.project(_resource.read(_resource.target(name, site)))


def test(
    name, path=None, verb=None, site=None, type=None, modules=None,
    script_processor=None, pre_condition=None, require_access=None,
    resource_type=None, allow_path_info=None, response_buffer_limit=None,
):
    """Return whether the named handler exists and supplied attributes match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.test name=Demo path='*.demo' verb=GET modules=StaticFileModule
    """
    desired = _resource.settings(
        name, path, verb, type, modules, script_processor, pre_condition,
        require_access, resource_type, allow_path_info, response_buffer_limit,
    )
    row = get(name, site)
    return row is not None and not _resource.plan(row, desired)


def set_(
    name, path=None, verb=None, site=None, type=None, modules=None,
    script_processor=None, pre_condition=None, require_access=None,
    resource_type=None, allow_path_info=None, response_buffer_limit=None, test=False,
):
    """Return planned or verified changes. Creation needs path and verb.

    Site additions precede inherited mappings. Server names are read-only at a site.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.set name=Demo path='*.demo' verb=GET modules=StaticFileModule test=True
    """
    desired = _resource.settings(
        name, path, verb, type, modules, script_processor, pre_condition,
        require_access, resource_type, allow_path_info, response_buffer_limit,
    )
    return _resource.apply(_resource.target(name, site), desired, test)


def remove(name, site=None, test=False):
    """Return planned or verified removal changes. Inherited names are read-only.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_handler.remove name=Demo test=True
    """
    return _resource.apply(_resource.target(name, site), None, test)
