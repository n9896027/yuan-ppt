# Security Policy & Threat Boundaries

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.0.x` | Yes |
| `< 1.0.0` | No |

## Architecture & Risk Surface

`yuan-ppt` is a pure source-only, MIT-licensed Agent Skill package with progressive Markdown guides (`skills/yuan-ppt/references/`) and local CLI scripts (`Python 3.9+` + zero-npm `Node.js 18+`).

### 1. Protected Assets
- Local credentials, API keys, `.env` files, PEM private keys, and active user browser profiles;
- Factual and numerical integrity across `deck-ir.json`, `02-ledger.json`, native `.pptx`, interactive `.html`, and vector `.pdf`;
- Existing enterprise `.pptx/.potx` masters and downstream viewers opening exported deliverables.

### 2. Deterministic Guardrails
- **Credential Fail-Closed Preflight**: `validate_ir.py` and `prose_gate.py` scan all input JSON, Markdown, and CSV sources for secret patterns (PEM keys, `sk-*`, GitHub tokens, AWS keys, Slack/Bearer secrets) and abort with exit code `2` reporting only path and line number—never echoing secret values.
- **Untrusted Input & XSS/SVG Isolation**: External briefs, tables, and user comments are treated strictly as data. `compile_html.py` escapes every visible field with `html.escape(..., quote=True)` and sanitizes embedded SVGs against `<script>`, `<foreignObject>`, `<iframe>`, `javascript:`, and inline `on*=` event handlers.
- **SSRF-Safe Live URL Verification**: Optional bibliography liveness checks (`--check-urls`) resolve DNS and block loopback, RFC1918 private networks, link-local / cloud metadata IPs (`169.254.169.254`), and unsafe redirects.
- **Zero Telemetry & Isolated Browser QA**: Zero hidden network calls, zero update beacons, zero persistent background daemons. `build_pdf_and_qa.mjs` drives local Chromium via `--remote-debugging-pipe` (`fd 3/4`, zero open TCP ports) with an ephemeral `--user-data-dir` deleted in `finally`.
- **Template Preservation Safety**: `template_bridge.py` never overwrites the source `.pptx/.potx` in place and validates OOXML structure against `--original` baselines.

## Reporting a Vulnerability

Report security defects (HTML/SVG injection, SSRF bypass, OOXML corruption, or secret handling regressions) privately via GitHub Security Advisories without attaching live credentials.
