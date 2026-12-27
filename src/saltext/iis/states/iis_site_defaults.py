"""Manage IIS site defaults settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_site_defaults"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(
    name, log_format=None, log_directory=None, trace_log_directory=None,
    default_application_pool=None, allow_sub_dir_config=None,
):
    """Ensure server defaults. The ID is only a label. Preview in test mode;
    unchanged settings require no write.

    .. code-block:: yaml

        server-site-defaults:
          iis_site_defaults.configured:
            - log_format: W3C
            - log_directory: C:/logs
    """
    return _backend.state(
        name, __opts__, __salt__["iis_site_defaults.set"],
        log_format=log_format,
        log_directory=log_directory,
        trace_log_directory=trace_log_directory,
        default_application_pool=default_application_pool,
        allow_sub_dir_config=allow_sub_dir_config,
    )
