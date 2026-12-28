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
    return {"settings": _read()}


def _read():
    row = _backend.run(_spec.READ, {})
    if not isinstance(row, dict):
        raise _errors.CommandExecutionError("IIS site defaults are unavailable")
    formats = {"W3c": "W3C", "Iis": "IIS", "Ncsa": "NCSA"}
    values = {k: row[k] for k in _spec.FIELDS if k in row}
    if not isinstance(values.get("log_format"), str):
        raise _errors.CommandExecutionError("IIS site defaults are incomplete")
    values["log_format"] = formats.get(values["log_format"], values["log_format"])
    return values


def test(settings=None):
    """Return whether all specified server defaults match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site_defaults.test settings='{"log_format":"W3C"}'
    """
    desired = _resources.options(_spec.FIELDS, settings)
    return not _resources.diff(_read(), desired)


def set_(settings=None, test=False):
    """Return verified changes to defaults, or preview without writing with test=True.
    Existing inheriting sites can be affected. Use W3C, IIS, NCSA or Custom.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_site_defaults.set settings='{"log_format":"W3C"}' test=True
    """
    desired = _resources.options(_spec.FIELDS, settings)
    return _resources.apply({}, desired, _read, _spec.WRITE, test)
