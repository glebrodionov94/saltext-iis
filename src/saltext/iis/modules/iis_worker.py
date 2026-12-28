"""Read-only IIS worker inventory."""

from salt.exceptions import SaltInvocationError as _InvocationError
from saltext.iis.utils import a_pool as _pool
from saltext.iis.utils import a_worker as _worker
from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_worker"
__func_alias__ = {"list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(application_pool=None):
    """
    Return a list of pid/application_pool dictionaries, optionally for one exact pool.
    An idle or absent pool returns an empty list. No request data is read.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_worker.list application_pool=Web
    """
    if application_pool is not None:
        _pool.pool_name(application_pool)
    return _worker.project(_backend.run(_worker.READ, {"apppool": application_pool}), application_pool)


def get(pid):
    """
    Return the current worker's pid and application_pool, or None if absent.
    Supply a positive 32-bit unsigned integer. PIDs may be reused.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_worker.get pid=1234
    """
    if type(pid) is not int or not 0 < pid <= 0xFFFFFFFF:
        raise _InvocationError("pid must be a positive unsigned 32-bit integer")
    return next((row for row in list_() if row["pid"] == pid), None)
