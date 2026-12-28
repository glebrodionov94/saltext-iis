"""Server-wide pool defaults: a singleton, not a named pool."""

from salt.exceptions import SaltInvocationError
from saltext.iis.utils import a_pool

READ = a_pool.READ_SETTINGS + "\nRead-PoolSettings $sm.ApplicationPoolDefaults\n"
WRITE = a_pool.WRITE_SETTINGS + "\nWrite-PoolSettings $sm.ApplicationPoolDefaults\n"


def desired(settings):
    """Require at least one explicitly managed default."""
    wanted = a_pool.desired(settings)
    if not wanted:
        raise SaltInvocationError("At least one pool default is required")
    return wanted