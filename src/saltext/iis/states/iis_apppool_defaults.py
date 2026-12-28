"""Server-wide application pool policy."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_apppool_defaults"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, settings):
    """
    Configure only supplied pool defaults. The Salt ID is descriptive only.
    Test mode previews drift, and matching defaults produce no changes.

    .. code-block:: yaml

        Default worker identity:
          iis_apppool_defaults.configured:
            - settings:
                process_model:
                  identity_type: ApplicationPoolIdentity
    """
    return _backend.state(name, __opts__, __salt__["iis_apppool_defaults.set"], settings=settings)
