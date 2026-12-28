# Changelog

## 0.7 — 2026-12-28

- Breaking resource contract: named selectors, snake_case settings, structured endpoints and configuration scopes. No legacy schema mode.
- Align execution and state changes, runtime state and inventory summaries. See [migration notes](docs/migration-07.md).

## 0.6 — 2026-12-28

- Add server version, information, installed IIS features and selective inventory.
- Add explicit pool recycling, guarded backup restore, binding reconciliation and configuration checks for bindings, certificate assignments and containers.

## 0.5 — 2026-12-28

- Add read-only `get` for bindings, certificate assignments, backups and workers.
- Add `list` for handlers, MIME types, FastCGI mappings, configuration collections, delegation and SSL requirements.

### 0.1.0.dev2

- Add server-level ISAPI/CGI restriction management and explicit application handler scopes, with opt-in inheritance control.
- Add isolated verification for two publications and document migration boundaries.

### 0.1.0.dev1

- Added the IIS execution and state API, Windows backend, resource guides and installed-wheel acceptance checks.