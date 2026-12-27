# Proposed API

Draft only. None of these functions are implemented. The inventory covers 76 execution functions and 29 state functions. Names, arguments and behavior are subject to review.

| Module | Execution functions | State functions |
| --- | --- | --- |
| `iis_apppool` | `get`, `test`, `set`, `remove`, `list`, `start`, `stop`, `restart` | `present`, `absent` |
| `iis_apppool_defaults` | `get`, `test`, `set` | `configured` |
| `iis_site` | `get`, `test`, `set`, `remove`, `list`, `start`, `stop`, `restart` | `present`, `absent` |
| `iis_site_defaults` | `get`, `test`, `set` | `configured` |
| `iis_application` | `get`, `test`, `set`, `remove`, `list` | `present`, `absent` |
| `iis_vdir` | `get`, `test`, `set`, `remove`, `list` | `present`, `absent` |
| `iis_config` | `get`, `test`, `set`, `get_many`, `set_many` | `configured`, `batch_configured` |
| `iis_config_collection` | `get`, `test`, `set`, `remove` | `present`, `absent` |
| `iis_handler` | `get`, `test`, `set`, `remove` | `present`, `absent` |
| `iis_delegation` | `get`, `test`, `set` | `configured` |
| `iis_logging` | `get`, `test`, `set` | `configured` |
| `iis_mimetype` | `get`, `test`, `set`, `remove` | `present`, `absent` |
| `iis_module` | `get`, `test`, `set`, `remove` | `present`, `absent` |
| `iis_ssl` | `get`, `test`, `set`, `remove` | `present`, `absent` |
| `iis_binding` | `list`, `create`, `modify`, `remove` | `present`, `absent` |
| `iis_certificate` | `list`, `bind`, `unbind` | `present`, `absent` |
| `iis_backup` | `list`, `create`, `remove` | — |
| `iis_worker` | `list` | — |
| `iis_container` | `get`, `set` | `configured` |
