"""Reconcile selected properties of an existing IIS container."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_container"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def configured(name, container, container_name, settings):
    """Use container_name as the target; name is only the Salt label.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-configured:
          iis_container.configured:
            - container_name: DefaultAppPool
            - container: AppPools
            - settings: {queue_length: 1000}
    """
    return _backend.state(
        name, __opts__, __salt__["iis_container.set"],
        container_name=container_name,
        container=container,
        settings=settings,
    )
