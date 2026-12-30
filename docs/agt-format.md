# `.agt` Package Format & Verification

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](agt-format.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](agt-format.zh-CN.md)

An **`.agt`** file (`format_version = "agt/1"`) is a self-contained, deterministic ZIP archive that packages a complete Aegyce agent (`schema_version = "aegyce-agent/1"`, two-part version `X.Y`) together with its integrity manifest, binary descriptor, and cryptographic signature.

## Archive Structure

Every `.agt` archive uses standard ZIP packaging with sorted, deterministic entries and relative paths only:

| Path | Role |
| --- | --- |
| `agent.toml` | Primary agent descriptor: `schema_version`, `agent_id`, two-part `version`, `kind` (`general`, `collaboration`, or `domain`), `[source]` (`namespace`, `name`, `architecture`), `[routing]`, `[rules]`, `[runtime.python]`, and `[permissions]`. |
| `rules/AGENT.md` & `rules/conditional/*.md` | Base operating rules and conditional rules bound to specific intents or skills. |
| `skills/<skill>/SKILL.md` | Modular skill instructions (Markdown with YAML frontmatter) and optional skill-local references or assets. |
| `tools/<tool>/tool.toml` | Tool definitions and implementation scripts (for example, managed Python `3.12` scripts accepting CLI arguments or JSON on stdin and returning JSON on stdout). |
| `knowledge/index.toml` & `knowledge/*` | Structured knowledge index and reference documents bundled with the agent. |
| `memory/schema.toml` | Structured memory field definitions (`aegyce-memory/1`). |
| `mcp/mcp.toml` & `mcp/*` | Optional Model Context Protocol server declarations and local helper scripts. |
| `hooks/*` | Optional lifecycle hooks executed inside Aegyce OS (`pre_task`, `pre_finish`, etc.). |
| `scripts/*` & `assets/*` | Shared helper modules and icons (`assets/icon.svg`). |
| `LICENSE` & `README.md` | Package license text (CC BY-NC 4.0 for official Aegyce agents) and package overview. |
| `META-INF/descriptor.pb` | Compiled binary descriptor stored uncompressed (ZIP Store) and bound to the signed manifest. |
| `META-INF/manifest.json` | Canonical JSON manifest listing `format_version`, `source`, `agent_source_id`, `version`, `tree_sha256`, `descriptor_sha256`, and per-file SHA-256 digests and modes. |
| `META-INF/signature.cms` & `META-INF/signer.der` | Detached RFC 5652 CMS Ed25519 signature over the canonical manifest and signer X.509 certificate. |

## Verification

Before installing or unpacking a downloaded `.agt` archive, verify its SHA-256 digest and inspect or validate its manifest and signature with the standalone [`agt`](https://github.com/Aegyce/agt) CLI (`1.0`) against the public trust roots in [`../trust/`](../trust/):

```bash
sha256sum -c aesy-1.0.agt.sha256
agt inspect aesy-1.0.agt
agt verify --trust-dir trust/ aesy-1.0.agt
```

- `sha256sum -c` checks the downloaded archive against the published `.sha256` file (or compare against the locked `sha256` field in [`../catalog.json`](../catalog.json)).
- `agt inspect` reads `META-INF/descriptor.pb` and `META-INF/manifest.json` directly without executing any package code.
- `agt verify --trust-dir trust/` verifies archive entry hashes, `META-INF/descriptor.pb` equivalence, the RFC 5652 CMS signature, the publisher CA certificate (`trust/publishers.pem`), the revocation list (`trust/revocations.pem`), and the certified publisher policy (`trust/policy.json`).

`.agt` archives do not enforce an artificial hard size ceiling (deterministic ZIP 2.0 automatically upgrades to ZIP64 when an entry or offset reaches `4 GiB`), while keeping path traversal, symlink, binary, secret, and ZIP-bomb expansion-ratio guards active. Any release archive exceeding `0.5 GiB` (`512 MiB` / `536,870,912` bytes) triggers a large-package risk disclosure in `agt inspect`/`verify`/`install` and requires a non-empty `large_package_reason` explanation in `catalog.json` (and may also declare `large_package_reason` in `agent.toml`).

For the full `.agt` specification and `init`/`pack`/`sign`/`verify`/`inspect`/`unpack` CLI reference, see [Aegyce/agt](https://github.com/Aegyce/agt).

## Installing in Aegyce OS

In Aegyce OS `1.0`, manage and import `.agt` archives from the terminal interface using `/agents`:

- **Certified official packages**: Verified automatically against the system publisher trust roots and installed into `/var/lib/aegyce/agents/`.
- **Uncertified packages**: Require explicit confirmation in the TUI and local administrator **PAM** re-authentication before admission.
- **Immutability**: Once admitted, a given `(source, version)` pair cannot be silently overwritten with different content; updates require a new version or explicit replacement policy.

## Related Guides

- [Back to Aegyce Marketplace](../README.md)
- [Agent Certification & Official Co-Signing Workflow](certification-workflow.md)
- [Using `.agt` Packages with Other AI Tools](using-agt-with-other-ai-tools.md)
