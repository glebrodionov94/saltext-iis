"""Configure server logging defaults."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_logging"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(
    name, log_path=None, log_format=None, log_flags=None, log_period=None,
    log_truncate_size=None, log_local_time_rollover=None, log_target_w3c=None,
    enabled=None, log_custom_fields=None,
):
    """Set logging defaults. Name is a Salt label only.

    Review flags and custom sources for sensitive request data.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-logging:
          iis_logging.configured:
            - log_format: W3C
            - log_period: Daily
    """
    return _backend.state(
        name, __opts__, __salt__["iis_logging.set"],
        log_path=log_path, log_format=log_format, log_flags=log_flags,
        log_period=log_period, log_truncate_size=log_truncate_size,
        log_local_time_rollover=log_local_time_rollover, log_target_w3c=log_target_w3c,
        enabled=enabled, log_custom_fields=log_custom_fields,
    )
