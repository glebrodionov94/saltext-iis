"""Manage IIS vdir settings."""

from saltext.iis.utils import backend as _backend

__virtualname__ = "iis_vdir"


def __virtual__():
    return _backend.state_virtual(__virtualname__, __salt__, "set")


def present(
    name, site, application="/", physical_path=None, allow_sub_dir_config=None, vdir=None,
):
    """Ensure a non-root virtual directory. Preview drift in test mode; skip matches.
    Specify vdir to override the state ID.

    .. code-block:: yaml

        lab-content:
          iis_vdir.present:
            - site: Lab
            - application: /shop
            - vdir: /assets
            - physical_path: C:/Lab/content
    """
    return _backend.state(
        name, __opts__, __salt__["iis_vdir.set"],
        name=name if vdir is None else vdir, site=site, application=application,
        physical_path=physical_path,
        allow_sub_dir_config=allow_sub_dir_config,
    )


def absent(name, site, application="/", vdir=None):
    """Remove a non-root virtual directory; preview in test mode, no-op if absent.

    .. code-block:: yaml

        remove-lab-content:
          iis_vdir.absent:
            - site: Lab
            - application: /shop
            - vdir: /assets
    """
    return _backend.state(
        name, __opts__, __salt__["iis_vdir.remove"],
        name=name if vdir is None else vdir, site=site, application=application,
    )
