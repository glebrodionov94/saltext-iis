# IIS resource index

Development API: 83 execution functions and 31 state functions. Follow a resource link for parameters, examples and limitations.

| Module | Execution functions | State functions |
| --- | --- | --- |
| [`iis_apppool`](a-apppool.md) | `get`, `test`, `set`, `remove`, `list`, `start`, `stop`, `restart` | `present`, `absent` |
| [`iis_apppool_defaults`](a-apppool-defaults.md) | `get`, `test`, `set` | `configured` |
| [`iis_site`](b-site.md) | `get`, `test`, `set`, `remove`, `list`, `start`, `stop`, `restart` | `present`, `absent` |
| [`iis_site_defaults`](b-site_defaults.md) | `get`, `test`, `set` | `configured` |
| [`iis_application`](b-application.md) | `get`, `test`, `set`, `remove`, `list` | `present`, `absent` |
| [`iis_vdir`](b-vdir.md) | `get`, `test`, `set`, `remove`, `list` | `present`, `absent` |
| [`iis_config`](d-config.md) | `get`, `test`, `set`, `get_many`, `set_many` | `configured`, `batch_configured` |
| [`iis_config_collection`](d-config_collection.md) | `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_isapi_cgi`](isapi-cgi.md) | `list`, `get`, `test`, `set`, `remove`, `allow`, `deny` | `present`, `absent` |
| [`iis_handler`](e-handler.md) | `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_delegation`](d-delegation.md) | `get`, `test`, `set` | `configured` |
| [`iis_logging`](e-logging.md) | `get`, `test`, `set` | `configured` |
| [`iis_mimetype`](e-mimetype.md) | `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_module`](e-module.md) | `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_ssl`](c-ssl.md) | `get`, `test`, `set`, `remove` | `present`, `absent` |
| [`iis_binding`](c-binding.md) | `list`, `create`, `modify`, `remove` | `present`, `absent` |
| [`iis_certificate`](c-certificate.md) | `list`, `bind`, `unbind` | `present`, `absent` |
| [`iis_backup`](c-backup.md) | `list`, `create`, `remove` | — |
| [`iis_worker`](a-worker.md) | `list` | — |
| [`iis_container`](d-container.md) | `get`, `set` | `configured` |

[Windows qualification and limitations](qualification.md)

[DSC parameter audit and Salt migration table](reference-audit.md)
