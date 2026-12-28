"""Manage siteDefaults/logFile settings, not site-specific overrides."""

from saltext.iis.utils import backend as _backend
from saltext.iis.utils import e_logging as _resource

__virtualname__ = "iis_logging"
__func_alias__ = {"set_": "set"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def get():
    """Return reusable server logging settings and diagnostic metadata.

    Pass only ``settings`` to test or set. Inactive and empty options are
    in ``meta.inactive``; unsupported values stay in ``meta.read_only``.
    Omitted or empty settings request no changes, never a reset.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_logging.get
    """
    return _resource.inventory(_resource.read())


def test(settings=None):
    """Return whether all requested logging defaults match.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_logging.test settings='{"log_period":"Daily"}'
    """
    desired = _resource.settings(settings)
    return not _resource.plan(_resource.read(), desired)


def set_(settings=None, test=False):
    """Return planned or verified changes. Truncate size implies MaxSize.

    Only select non-sensitive sources; name checks cannot detect secret values.

    Returns result, changes and comment. A pending preview has result None;
    a no-op succeeds with empty changes.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_logging.set settings='{"log_period":"Daily"}' test=True
    """
    desired = _resource.settings(settings)
    return _resource.apply(desired, test)
