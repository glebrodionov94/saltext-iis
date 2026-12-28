"""Reconcile an IIS MIME mapping."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_mimetype"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(name, mime_type, extension=None, site=None):
    """Map extension (defaults to name) to mime_type; inherited changes fail.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-mimetype:
          iis_mimetype.present:
            - extension: .webp
            - mime_type: image/webp
    """
    return _backend.state(
        name, __opts__, __salt__["iis_mimetype.set"],
        extension=name if extension is None else extension, mime_type=mime_type, site=site,
    )


def absent(name, extension=None, site=None):
    """Remove a local mapping by extension (defaults to name); inherited removals fail.

    No writes on convergence or preview; pending preview returns result None.

    .. code-block:: yaml

        example-mimetype:
          iis_mimetype.absent:
            - extension: .webp
    """
    return _backend.state(
        name, __opts__, __salt__["iis_mimetype.remove"],
        extension=name if extension is None else extension, site=site,
    )
