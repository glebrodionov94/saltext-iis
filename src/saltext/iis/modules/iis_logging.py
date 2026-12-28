"""Manage siteDefaults/logFile settings, not site-specific overrides."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_logging as _resource

__virtualname__ = "iis_logging"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get():
    """Return the server site logging defaults as a dict.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_logging.get
    """
    return _resource.read()


def test(
    log_path=None, log_format=None, log_flags=None, log_period=None,
    log_truncate_size=None, log_local_time_rollover=None, log_target_w3c=None,
    enabled=None, log_custom_fields=None,
):
    """Return whether all requested logging defaults match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_logging.test log_period=Daily
    """
    desired = _resource.settings(
        log_path, log_format, log_flags, log_period, log_truncate_size,
        log_local_time_rollover, log_target_w3c, enabled, log_custom_fields,
    )
    return not _resource.plan(get(), desired)


def set_(
    log_path=None, log_format=None, log_flags=None, log_period=None,
    log_truncate_size=None, log_local_time_rollover=None, log_target_w3c=None,
    enabled=None, log_custom_fields=None, test=False,
):
    """Return planned or verified changes. Truncate size implies MaxSize.

    Only select non-sensitive sources; name checks cannot detect secret values.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_logging.set log_period=Daily test=True
    """
    desired = _resource.settings(
        log_path, log_format, log_flags, log_period, log_truncate_size,
        log_local_time_rollover, log_target_w3c, enabled, log_custom_fields,
    )
    return _resource.apply(desired, test)
