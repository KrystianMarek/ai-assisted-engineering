# Threat Model — {{PROJECT_NAME}}

## System Boundary

`{{PROJECT_NAME}}` processes structured inputs via its CLI/library interface and emits deterministic outputs. It does not require ambient cloud or production credentials during local development, testing, or CI verification.

## Trust Zones & Threats (STRIDE)

| Threat | Surface | Mitigation | Verification Gate |
|---|---|---|---|
| **Tampering / Supply Chain** | Third-party dependencies and lockfile drift | Committed lockfile verified by hash + CycloneDX SBOM bound to built artifact | `dependency_vulnerability_policy`, `license_sbom_provenance`, `reproducible_build_artifact_identity` |
| **Information Disclosure** | Hardcoded API keys, tokens, or secrets in configs/logs | Static secret scanning across source/configs + stdout/stderr redaction before Evidence Envelope persistence | `secret_scanning`, `config_tests` |
| **Elevation of Privilege** | Ambient production credentials in agent/CI environment | Explicit environment scrub check + non-root ephemeral container CI (`--cap-drop=ALL`, `no-new-privileges`) | `agent_identity_least_privilege`, `hostile_code_isolation` |
| **Repudiation / Vacuous Gates** | Silent test skips or empty suites passing CI | Empty-suite fail-closed trap + isolated seeded-defect falsification probe (`PASS -> FAIL -> PASS`) | `gate_falsification`, `auditing` |

## Residual Risk & Review Cadence

Update this threat model whenever `{{PROJECT_NAME}}` adds external network endpoints, persistent storage, authentication boundaries, or privileged execution paths.
