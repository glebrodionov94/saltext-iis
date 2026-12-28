"""Configure server logging defaults."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_logging"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, settings=None):
    """Set logging defaults. Name is a Salt label only.

    Review flags and custom sources for sensitive request data.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-logging:
          iis_logging.configured:
            - settings:
                log_format: W3C
                log_period: Daily
    """
    return _backend.state(
        name, __opts__, __salt__["iis_logging.set"],
        settings=settings,
    )
