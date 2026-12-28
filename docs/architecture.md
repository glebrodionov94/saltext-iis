# Architecture

The distribution name is `saltext-iis`. The Python namespace is `saltext.iis`. Salt names use a single dot, as in `iis_site.present`.

| Directory under `src/saltext/iis/` | Responsibility |
| --- | --- |
| `modules/` | Read IIS, validate requests, apply changes and verify the resulting configuration. |
| `states/` | Call execution functions through Salt, respect test mode and report sanitized changes. |
| `utils/` | Share comparisons, type normalization, validation and access to Windows. |

Each backend request launches Windows PowerShell without a profile, sends JSON on stdin, opens a local ServerManager and disposes it after use. Values are not interpolated into the command. A named Windows mutex coordinates participating writers. It cannot protect against IIS Manager, appcmd or another external client. A timeout does not establish that no write occurred.

## Ownership rules

- A site owns its settings. A binding owns an endpoint. A certificate assignment links an HTTPS endpoint to a certificate, without deleting the certificate itself. SSL requirements are distinct from the endpoint flags.
- Distinguish an omitted value, an explicit reset to inheritance and a concrete value. Preserve unrelated collection members and ordering where order affects IIS behavior.
- Avoid targeting the same setting through generic configuration and a dedicated resource in one SLS.
- Keep runtime actions distinct from persistent settings. A restart is not a default reconciliation step.
- Leave role installation, file deployment, secret resolution and orchestration to Salt formulas.