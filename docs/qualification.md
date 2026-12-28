# Windows qualification — 0.1.0.dev1

Development candidate only. Source commit `6b6729f57cfb4ddcc0573bd9bd3a3ba7285f42ee`. Documentation-only follow-ups do not alter this wheel.

- File: `saltext_iis-0.1.0.dev1-py3-none-any.whl`
- SHA-256: `e90abc562e1e217153c4500df6a404d14a2132720a1cc3ca112fc36485a23083`
- One Windows Server 2019 Standard lab, IIS 10, Windows PowerShell 5.1, Salt 3008.2, Python 3.14.6. Private wheel installation with pre-existing dependencies and isolated local minion configuration, not a minion service deployment.

## Observed results

- Installed wheel: 76 execution functions and 29 states found in two fresh loaders. No `iis_*` entries without the private installation path. 171 tests with mapped IIS enabled plus 3 read-only transport tests passed without skips.
- Private `salt-call` SLS: pool creation and removal, preview, apply, readback, unchanged preview and repeat. Repeated states returned empty changes; the test compared configuration bytes and modification time on previews and repeats.
- 24 distinct state functions on live disposable objects via Salt `state.single`: application pool, site, application, virtual directory, binding, certificate, SSL, MIME type, handler, configuration, configuration collection, container and delegation. Checked schedule persistence, request limits, local handler insertion without copying inherited handlers, HTTPS and SNI registration, certificate removal, site and pool lifecycle and named backup cleanup. A loopback TLS 1.2 handshake returned the expected ephemeral certificate. SNI registration was tested separately.
- 5 state functions used a private mapped IIS configuration: application pool defaults, site defaults, logging defaults and FastCGI handler presence and absence. The test redirected the ServerManager constructor and checked the mapped site identity. This verifies configuration writes, not live FastCGI processing or server-wide runtime effects.
- The final live ApplicationHost.config SHA-256 matched the baseline. The original site and pool counts and the observed service PIDs were unchanged. The test certificate and its private key were removed.

## Not qualified

No claim of complete per-parameter DSC or win_iis parity, other Windows/Salt versions, persistent minion upgrade or rollback, or production workload behavior. No live server-wide defaults or FastCGI endpoint deployment. Review resource restrictions in the [index](api.md), especially shared HTTP.sys ports, credentials, inheritance, supported configuration keys and explicit runtime actions. The broader lab exercises above are manual qualification evidence; the repository contains the unit, mapped, transport, loader and isolated pool SLS checks, not a fully automated reproduction of every scenario.
