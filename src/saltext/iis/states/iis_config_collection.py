"""Manage request-filtering collection entries."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_config_collection"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, collection, key, settings=None, scope=None):
    """Ensure an entry without replacing inherited rows.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-present:
          iis_config_collection.present:
            - collection: headerLimits
            - key: Cookie
            - settings: {size_limit: 8192}
    """
    return _backend.state(
        name, __opts__, __salt__["iis_config_collection.set"],
        collection=collection,
        key=key,
        settings=settings,
        scope=scope,
    )


def absent(name, collection, key, scope=None):
    """Remove one local entry; inherited entries cause failure.

    Test mode previews drift. Matching settings succeed without writes.

    .. code-block:: yaml

        example-absent:
          iis_config_collection.absent:
            - collection: verbs
            - key: TRACE
    """
    return _backend.state(
        name, __opts__, __salt__["iis_config_collection.remove"],
        collection=collection,
        key=key,
        scope=scope,
    )
