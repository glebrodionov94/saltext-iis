# Architecture proposal

The distribution name is `saltext-iis`. The Python namespace is `saltext.iis`. Salt names use a single dot, as in `iis_site.present`.

| Directory under `src/saltext/iis/` | Responsibility |
| --- | --- |
| `modules/` | Read IIS, validate requests, apply changes and verify the resulting configuration. |
| `states/` | Call execution functions through Salt, respect test mode and report sanitized changes. |
| `utils/` | Share comparisons, type normalization, validation and access to Windows. |

PowerShell with Microsoft.Web.Administration is a candidate backend. The choice remains open pending native tests. File names do not establish runtime dependencies.

## Ownership rules to validate

- A site owns its settings. A binding owns an endpoint. A certificate assignment links an HTTPS endpoint to a certificate, without deleting the certificate itself. SSL requirements are distinct from the endpoint flags.
- Distinguish an omitted value, an explicit reset to inheritance and a concrete value. Preserve unrelated collection members and ordering where order affects IIS behavior.
- Avoid targeting the same setting through generic configuration and a dedicated resource in one SLS.
- Keep runtime actions distinct from persistent settings. A restart is not a default reconciliation step.
- Leave role installation, file deployment, secret resolution and orchestration to Salt formulas.
