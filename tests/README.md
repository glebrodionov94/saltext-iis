# Test strategy

These directories are reserved for future tests. No suites are implemented yet.

| Directory | Evidence required |
| --- | --- |
| `unit/` | Validation, normalization, comparison, state returns and attempted writes with isolated fixtures. |
| `functional/` | Installed wheel discovery, public names, help and SLS rendering through Salt loaders. |
| `integration/` | Native behavior on an authorized disposable Windows IIS instance. |

For native tests, record an independent baseline. Preview must not write. Apply once, read back IIS and repeat unchanged. Require empty changes, zero writes and no unintended restarts on repeat. Introduce controlled drift and check that only the managed setting is corrected. Remove only test-owned objects. Never use live credentials or production configuration as fixtures.
