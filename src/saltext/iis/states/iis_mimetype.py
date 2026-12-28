"""Reconcile an IIS MIME mapping."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_mimetype"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, extension=None, scope=None, settings=None):
    """Map extension (defaults to name) to settings.mime_type; inherited changes fail.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-mimetype:
          iis_mimetype.present:
            - extension: .webp
            - settings:
                mime_type: image/webp
    """
    return _backend.state(
        name, __opts__, __salt__["iis_mimetype.set"],
        extension=name if extension is None else extension, scope=scope, settings=settings,
    )


def absent(name, extension=None, scope=None):
    """Remove a local mapping by extension (defaults to name); inherited removals fail.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-mimetype:
          iis_mimetype.absent:
            - extension: .webp
    """
    return _backend.state(
        name, __opts__, __salt__["iis_mimetype.remove"],
        extension=name if extension is None else extension, scope=scope,
    )
