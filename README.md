# Aegyce Marketplace

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](README.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](README.zh-CN.md)

**Aegyce Marketplace** is the official **`.agt`** agent catalog, release checksum lock, and public trust-root/CRL registry for [Aegyce OS](https://github.com/Aegyce/Aegyce) ([aegyce.com](https://aegyce.com)), powering [`https://marketplace.aegyce.com/catalog.json`](https://marketplace.aegyce.com/catalog.json). It also provides practical guides for `.agt` packaging, publishing through Developer Center, and reusing `.agt` packages in other AI tools.

## Official `.agt` Agent Catalog (`1.0`)

The machine-readable catalog is maintained in [`catalog.json`](catalog.json) (`schema_version = "aegyce-marketplace/1"`), backed by the public publisher trust roots under [`trust/`](trust/) (`publishers.pem`, `revocations.pem`, `policy.json`).

| Package slug | Repository UID | Display Name | Kind | Version | Python | Distribution | Summary |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `aesy` | `e217771542f685d3` | Aesy | `general` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aesy/releases/tag/v1.0) (`aesy-1.0.agt`) | Built-in general-purpose agent for local single-host workflows, handling general analysis, Gongwen drafting, read-only system inspection, web research, workspace coding, and Python execution. |
| `aeco` | `ba40d857ed03fd47` | Aeco | `collaboration` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aeco/releases/tag/v1.0) (`aeco-1.0.agt`) | Built-in general-purpose agent on the local host for cross-system workflows, handling cross-host peer collaboration and task delegation. |
| `app-compat` | `8dc971602a8a81da` | AppCompat | `domain` | `1.0` | `3.12` | [GitHub Release `cert-app-compat-v1.0-cca4e45a3868`](https://github.com/Aegyce/aegyce-marketplace/releases/tag/cert-app-compat-v1.0-cca4e45a3868) (`app-compat-1.0.agt`) | Diagnose missing libraries, interpreters, and runtime dependencies, and adapt applications to run cleanly on the current Aegyce OS system. |
| `codecraft` | `7c3067675264786c` | CodeCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-codecraft/releases/tag/v1.0) (`codecraft-1.0.agt`) | Develop, test, and review software inside the assigned workspace, from repository mapping to targeted edits and verification. |
| `doccraft` | `7f0e2af337b16b5d` | DocCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-doccraft/releases/tag/v1.0) (`doccraft-1.0.agt`) | Draft, structure, and verify technical documents, GB/T 9704—2012 official documents, and delivery reports in the workspace. |
| `sysops` | `3ae8fd38695dca8f` | SysOps | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-sysops/releases/tag/v1.0) (`sysops-1.0.agt`) | Analyze system health telemetry, forecast capacity trends, diagnose faults, and apply bounded, checkpointed remediation. |

## Install & Verify

Install certified agents directly with the standalone [`agt`](https://github.com/Aegyce/agt) CLI:

Check the source repository and UID with `agt search`. Different repositories can publish packages with the same name. This example uses Aesy. The last command removes only a standalone installation.

```bash
agt search
agt install e217771542f685d3
agt list
agt remove e217771542f685d3 --target local
```

- **On Aegyce OS**: `agt install <agent_uid>` links automatically to `aegyce agent install` (reusing system trust roots, CRL checks, and local administrator confirmation when needed), and you can also manage installed agents in `/agents`.
- **On standalone Linux / macOS**: `agt install <agent_uid>` fetches the signed release listed in `catalog.json`, verifies the SHA-256 digest and publisher signature chain against the built-in official root CA and CRL, and installs the verified package into your local directory.

### Offline Verification & Manual Unpack

For offline verification or manual inspection, download the `.agt` archive and `.sha256` checksum from GitHub Releases (for example, [`Aegyce/agent-aesy` Releases](https://github.com/Aegyce/agent-aesy/releases)) and verify against [`trust/`](trust/):

```bash
sha256sum -c aesy-1.0.agt.sha256
agt verify --trust-dir trust/ aesy-1.0.agt
agt inspect aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-bundle
```

Official certified packages verify offline automatically against the built-in publisher root CA; unsigned or locally self-signed packages are labeled **Uncertified** and require local administrator confirmation in Aegyce OS.

## Publish an Agent to Aegyce Marketplace

Developers do **not** need to manage certificates to publish an agent:

1. Build and verify your package locally with `agt init`, `agt pack`, and `agt verify`, then attach the immutable `.agt` archive and `.sha256` checksum to a GitHub Release.
2. Submit the GitHub Release URL at [**Aegyce Developer Center (`https://console.aegyce.com/submit`)**](https://console.aegyce.com/submit) along with a concise summary (and `large_package_reason` if the archive exceeds `0.5 GiB`).
3. After automated prechecks and maintainer review, the official signing environment signs your package and publishes it live to `https://marketplace.aegyce.com/catalog.json`. Same-developer, same-repository updates reuse your existing listing, and you can request delisting anytime in Developer Center.

Read the complete [Publishing & Official Certification Workflow](docs/certification-workflow.md) for submission steps, revocation (`trust/revocations.pem` & `trust/policy.json`), and optional local/enterprise signing commands.

## Documentation & Cross-AI Usage

- [`agt` CLI & Library](https://github.com/Aegyce/agt): Standalone Rust tool for installing, searching, listing, removing, creating, packing, signing, verifying, inspecting, and unpacking `.agt` packages.
- [Publishing & Official Certification Workflow](docs/certification-workflow.md): Zero-certificate Developer Center submission, official signing, updates & delisting, CRL revocation, and optional local/enterprise signing.
- [`.agt` Package Format & Verification](docs/agt-format.md): Deterministic ZIP64 archive layout, `agent.toml`, `META-INF/` integrity model, unbounded size with `>0.5 GiB` disclosure, and Aegyce OS import flow.
- [Using `.agt` Packages with Other AI Tools](docs/using-agt-with-other-ai-tools.md): Practical guide for unpacking `.agt` bundles and reusing their rules, skills, knowledge, memory schema, MCP configs, and Python `3.12` tools outside Aegyce OS.

## License

Original materials are licensed under [CC BY-NC 4.0](LICENSE). Commercial use requires [separate written permission](COMMERCIAL-LICENSE.md).
