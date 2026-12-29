# Aegyce Marketplace

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](README.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](README.zh-CN.md)

**Aegyce Marketplace** is the official **`.agt`** agent catalog, Pull Request certification and official CA co-signing intake repository, release checksum lock, and public trust-root/CRL registry for [Aegyce OS](https://github.com/Aegyce/Aegyce) ([aegyce.com](https://aegyce.com)). Merging a certified entry into `catalog.json` automatically syncs `https://aegyce.com/marketplace/catalog.json`. It also provides a practical, tool-agnostic guide for using `.agt` packages in other AI tools.

## Official `.agt` Agent Catalog (`1.0`)

The machine-readable catalog is maintained in [`catalog.json`](catalog.json) (`schema_version = "aegyce-marketplace/1"`), backed by the public publisher trust roots under [`trust/`](trust/) (`publishers.pem`, `revocations.pem`, `policy.json`).

| Agent ID | Display Name | Kind | Version | Python | Distribution | Summary |
| --- | --- | --- | --- | --- | --- | --- |
| `aesy` | Aesy | `general` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aesy/releases/tag/v1.0) (`aesy-1.0.agt`) | Built-in general-purpose agent for local single-host workflows, handling general analysis, Gongwen drafting, read-only system inspection, web research, workspace coding, and Python execution. |
| `aeco` | Aeco | `collaboration` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aeco/releases/tag/v1.0) (`aeco-1.0.agt`) | Built-in general-purpose agent on the local host for cross-system workflows, handling cross-host peer collaboration and task delegation. |
| `app-compat` | AppCompat | `domain` | `1.0` | `3.12` | [GitHub Release `cert-app-compat-v1.0-cca4e45a3868`](https://github.com/Aegyce/aegyce-marketplace/releases/tag/cert-app-compat-v1.0-cca4e45a3868) (`app-compat-1.0.agt`) | Diagnose missing libraries, interpreters, and runtime dependencies, and adapt applications to run cleanly on the current Aegyce OS system. |
| `codecraft` | CodeCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-codecraft/releases/tag/v1.0) (`codecraft-1.0.agt`) | Develop, test, and review software inside the assigned workspace, from repository mapping to targeted edits and verification. |
| `doccraft` | DocCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-doccraft/releases/tag/v1.0) (`doccraft-1.0.agt`) | Draft, structure, and audit technical documents, GB/T 9704—2012 official documents, and delivery reports in the workspace. |
| `sysops` | SysOps | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-sysops/releases/tag/v1.0) (`sysops-1.0.agt`) | Analyze system health telemetry, forecast capacity trends, diagnose faults, and apply bounded, checkpointed remediation. |

## Install & Verify

Install certified agents directly with the standalone [`agt`](https://github.com/Aegyce/agt) CLI (`1.0`):

```bash
agt search
agt install aesy
agt list
agt remove aesy
```

- **On Aegyce OS**: `agt install <agent_id>` links automatically to `aegyce agent install` (reusing system trust roots, CRL checks, and local administrator PAM confirmation when needed), and you can also manage installed agents in `/agents`.
- **On standalone Linux / macOS**: `agt install <agent_id>` fetches the signed release listed in `catalog.json`, verifies the SHA-256 digest and publisher signature chain against the built-in official root CA and CRL, and installs the verified package into your local directory.

### Offline Verification & Manual Unpack

For air-gapped verification or manual inspection, download the `.agt` archive and `.sha256` checksum from GitHub Releases (for example, [`Aegyce/agent-aesy` Releases](https://github.com/Aegyce/agent-aesy/releases)) and verify against [`trust/`](trust/):

```bash
sha256sum -c aesy-1.0.agt.sha256
agt verify --trust-dir trust/ aesy-1.0.agt
agt inspect aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-bundle
```

Official certified packages verify offline automatically against the built-in publisher root CA; unsigned or self-signed community packages are labeled **Uncertified** and require local administrator PAM confirmation in Aegyce OS.

## Submit an Agent for Official Certification

Developers do **not** need to generate certificates to apply for Official Certified listing:

1. Build and check your package locally with `agt init` and `agt pack`, then publish the immutable `.agt` archive and `.sha256` checksum on GitHub Releases.
2. Open a Pull Request to `Aegyce/aegyce-marketplace` modifying only `catalog.json` with your single agent entry.
3. Automated checks (`validate-catalog.yml` and the unprivileged `prepare` job of `certify-and-sign.yml`, running strictly from trusted `main`) act as **pre-screening only** and post a pinned review checklist on the PR—passing CI **never** automatically triggers signing or publishing. **Explicit human maintainer approval in the protected GitHub `official-signing` environment (`Review deployments -> Approve and deploy`) is always the mandatory final step**. Once approved, `.github/workflows/certify-and-sign.yml` verifies the PR head commit has not changed, uses the scoped Intermediate Co-Signing CA (`CA:TRUE,pathlen:0`) to issue an ephemeral Ed25519 leaf cert, runs `agt sign --chain` + offline trust-chain verification, publishes an immutable Release (`cert-<agent_id>-v<version>`), updates `catalog.json` (and `trust/policy.json` if new) on `main`, closes the PR, and invokes `sync-catalog.yml` to update `https://aegyce.com/marketplace/catalog.json` immediately (the top-level Root CA signing key always stays offline and can revoke the Intermediate CA via `trust/revocations.pem` anytime).

- **L1 · Official Certified**: Co-signed by the Aegyce official CA (or a verified partner certificate) and locked in `catalog.json`; verified offline automatically in Aegyce OS.
- **L2 · Community / Self-Signed**: Test locally or share freely; labeled **Uncertified** in Aegyce OS and requires local admin PAM confirmation (self-signed certs never grant Certified status).
- **L3 · Enterprise Private CA (Optional)**: Sign internal agents with an internal CA trusted only on your organization's hosts.

Read the complete [Agent Certification & Official Co-Signing Workflow](docs/certification-workflow.md) for submission steps, revocation (`trust/revocations.pem` & `trust/policy.json`), and optional local OpenSSL 3.x Ed25519 commands.

## Documentation & Cross-AI Usage

- [`agt` CLI & Library](https://github.com/Aegyce/agt): Standalone Rust tool (`1.0`) for installing, searching, listing, removing, creating, packing, signing, verifying, inspecting, and unpacking `.agt` packages.
- [Agent Certification & Official Co-Signing Workflow](docs/certification-workflow.md): Zero-certificate PR submission, three trust tiers, official CA co-signing, CRL revocation, and optional local/enterprise signing.
- [`.agt` Package Format & Verification](docs/agt-format.md): Reproducible ZIP archive layout, `META-INF/descriptor.pb`, manifest/signature verification, and Aegyce OS import flow.
- [Using `.agt` Packages with Other AI Tools](docs/using-agt-with-other-ai-tools.md): Practical guide for unpacking `.agt` bundles and reusing their rules, skills, knowledge, memory schema, MCP configs, and Python `3.12` tools outside Aegyce OS.

## License

Original materials are licensed under [CC BY-NC 4.0](LICENSE). Commercial use requires [separate written permission](COMMERCIAL-LICENSE.md).
