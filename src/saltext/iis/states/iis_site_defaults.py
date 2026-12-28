"""Manage IIS site defaults settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_site_defaults"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, settings=None):
    """Ensure server defaults. The ID is only a label. Preview in test mode;
    unchanged settings require no write.

    .. code-block:: yaml

        server-site-defaults:
          iis_site_defaults.configured:
            - settings:
                log_format: W3C
                log_directory: C:/logs
    """
    return _backend.state(
        name, __opts__, __salt__["iis_site_defaults.set"],
        settings=settings,
    )
