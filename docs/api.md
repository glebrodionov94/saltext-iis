# IIS resource index

API 0.7: 103 execution functions and 31 state functions. Follow a resource link for parameters, examples and limitations.

| Module | Execution functions | State functions |
| --- | --- | --- |
| [`iis_server`](server.md) | `version`, `info`, `features`, `inventory` | — |
| [`iis_apppool`](a-apppool.md) | `get`, `test`, `set`, `remove`, `list`, `start`, `stop`, `restart`, `recycle` | `present`, `absent` |
| [`iis_apppool_defaults`](a-apppool-defaults.md) | `get`, `test`, `set` | `configured` |
| [`iis_site`](b-site.md) | `get`, `test`, `set`, `remove`, `list`, `start`, `stop`, `restart` | `present`, `absent` |
| [`iis_site_defaults`](b-site_defaults.md) | `get`, `test`, `set` | `configured` |
| [`iis_application`](b-application.md) | `get`, `test`, `set`, `remove`, `list` | `present`, `absent` |
| [`iis_vdir`](b-vdir.md) | `get`, `test`, `set`, `remove`, `list` | `present`, `absent` |
| [`iis_config`](d-config.md) | `get`, `test`, `set`, `get_many`, `set_many` | `configured`, `batch_configured` |
| [`iis_config_collection`](d-config_collection.md) | `list`, `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_isapi_cgi`](isapi-cgi.md) | `list`, `get`, `test`, `set`, `remove`, `allow`, `deny` | `present`, `absent` |
| [`iis_handler`](e-handler.md) | `list`, `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_delegation`](d-delegation.md) | `list`, `get`, `test`, `set` | `configured` |
| [`iis_logging`](e-logging.md) | `get`, `test`, `set` | `configured` |
| [`iis_mimetype`](e-mimetype.md) | `list`, `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_module`](e-module.md) | `list`, `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_ssl`](c-ssl.md) | `list`, `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_binding`](c-binding.md) | `get`, `list`, `create`, `modify`, `remove`, `test`, `set` | `present`, `absent` |
| [`iis_certificate`](c-certificate.md) | `get`, `list`, `bind`, `unbind`, `test` | `present`, `absent` |
| [`iis_backup`](c-backup.md) | `get`, `list`, `create`, `remove`, `restore` | — |
| [`iis_worker`](a-worker.md) | `get`, `list` | — |
| [`iis_container`](d-container.md) | `get`, `set`, `test` | `configured` |

[Windows qualification and limitations](qualification.md)

[Historical DSC parameter audit and Salt migration table](reference-audit.md)