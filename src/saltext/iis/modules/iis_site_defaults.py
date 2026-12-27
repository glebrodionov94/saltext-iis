"""Manage IIS site defaults configuration with ServerManager."""

from salt import exceptions as _errors
from saltext.iis.utils import backend as _backend
from saltext.iis.utils import b_resources as _resources
from saltext.iis.utils import b_site_defaults as _spec

__virtualname__ = "iis_site_defaults"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get():
    """Return the server-wide site, application and virtual directory defaults.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site_defaults.get
    """
    row = _backend.run(_spec.READ, {})
    if not isinstance(row, dict):
        raise _errors.CommandExecutionError("IIS site defaults are unavailable")
    formats = {"W3c": "W3C", "Iis": "IIS", "Ncsa": "NCSA"}
    return dict(row, log_format=formats.get(row.get("log_format"), row.get("log_format")))


def test(
    log_format=None, log_directory=None, trace_log_directory=None,
    default_application_pool=None, allow_sub_dir_config=None,
):
    """Return whether all specified server defaults match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site_defaults.test log_format=W3C
    """
    desired = _resources.options(_spec.FIELDS, locals())
    return not _resources.diff(get(), desired)


def set_(
    log_format=None, log_directory=None, trace_log_directory=None,
    default_application_pool=None, allow_sub_dir_config=None, test=False,
):
    """Return verified changes to defaults, or preview without writing with test=True.
    Existing inheriting sites can be affected. Use W3C, IIS, NCSA or Custom.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site_defaults.set log_format=W3C test=True
    """
    desired = _resources.options(_spec.FIELDS, locals())
    return _resources.apply({}, desired, get, _spec.WRITE, test)
