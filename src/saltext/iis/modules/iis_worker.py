"""Read-only IIS worker inventory."""

from saltext.iis.utils import a_pool as _pool
from saltext.iis.utils import a_worker as _worker
from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_worker"
__func_alias__ = {"list_": "list"}


def __virtual__():
    return _backend.virtual(__virtualname__)


def list_(apppool=None):
    """
    Return a list of pid/apppool dictionaries, optionally for one exact pool.
    An idle or absent pool returns an empty list. No request data is read.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_worker.list apppool=Web
    """
    if apppool is not None:
        _pool.pool_name(apppool)
    return _worker.project(_backend.run(_worker.READ, {"apppool": apppool}), apppool)
