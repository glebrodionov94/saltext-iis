# saltext-iis

An independent Salt extension for managing Microsoft Internet Information Services (IIS) on Windows.

**Status: design only.** This repository contains empty Python files and a proposed API. There are no callable Salt functions, installation instructions or supported Windows versions yet.

## Scope

The project aims to let operators inspect IIS from the Salt CLI and manage selected settings through SLS without taking ownership of the entire server. For example, changing a site's application pool should not replace its HTTPS bindings.

- **Hosting:** sites, application pools, defaults, applications and virtual directories.
- **HTTP and TLS:** bindings, certificate assignments and SSL requirements.
- **Configuration:** sections, collections, handlers, delegation, logging, MIME types and IIS modules.
- **Operations:** backups, worker process inventory and explicit lifecycle actions.

The [proposed API](docs/api.md) groups 105 functions into 19 execution modules and 17 state modules. This is a scope estimate, not a compatibility claim.

## Design references

[WebAdministrationDsc](https://github.com/dsccommunity/WebAdministrationDsc) is the primary reference for resource behavior. Salt's [win_iis execution module](https://github.com/saltstack/salt/blob/master/salt/modules/win_iis.py) and [states](https://github.com/saltstack/salt/blob/master/salt/states/win_iis.py) inform additional operations. The extension will implement its own logic rather than invoke these providers.

## Project guide

- [Architecture and resource boundaries](docs/architecture.md)
- [Roadmap](docs/roadmap.md) · [Test strategy](tests/README.md)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE).
