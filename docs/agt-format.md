# `.agt` Package Format & Verification

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](agt-format.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](agt-format.zh-CN.md)

An **`.agt`** file (`format_version = "agt/1"`) is a self-contained, byte-reproducible ZIP archive that packages a complete Aegyce agent (`schema_version = "aegyce-agent/1"`, strict two-part version `X.Y`) together with its integrity manifest, compiled binary descriptor, and optional cryptographic signature.

## Deterministic ZIP64 Archive Layout

Every `.agt` file uses standard ZIP packaging with relative paths only (max `255` bytes, no symlinks, hardlinks, dot-files, or `..` traversal) and POSIX modes normalized to `0644` or `0755`. Payload entries appear first in strict lexicographical order, followed by `META-INF/*` entries in lexicographical order:

```text
<agent>-1.0.agt (ZIP 2.0 / automatic ZIP64 >= 4 GiB, deterministic order)
├── agent.toml                  # Primary manifest: identity, version, source, rules, Python & permissions
├── README.md                   # Package overview and usage guide
├── LICENSE                     # Full license text (CC BY-NC 4.0 for official Aegyce agents)
├── COMMERCIAL-LICENSE.md       # Optional commercial licensing terms
├── rules/
│   ├── AGENT.md                # Base operating instructions ([rules].entry)
│   └── conditional/*.md        # Conditional rules bound to stage, intent, skill, or path_glob
├── skills/
│   └── <skill-id>/
│       ├── SKILL.md            # Modular skill instructions (Markdown with YAML frontmatter)
│       ├── references/*        # Optional reference docs (md/yaml/json/txt/csv/tsv)
│       ├── scripts/*           # Optional helper scripts (.py/.sh)
│       └── assets/*            # Optional read-only assets (svg/png/webp, etc.)
├── tools/
│   └── <tool-id>/
│       ├── tool.toml           # Tool metadata, input_schema, runtime, and permissions
│       └── <entrypoint>        # Managed Python script or supported source (.py/.sh/.c/.rs, etc.)
├── knowledge/
│   ├── index.toml              # Structured knowledge index
│   └── *                       # Read-only reference docs or offline SQLite knowledge DBs
├── memory/
│   ├── schema.toml             # Structured memory schema (aegyce-memory/1)
│   └── shared/<id>.toml        # Optional sanitized shared memory entries
├── mcp/
│   ├── mcp.toml                # Optional MCP server declarations
│   └── servers/*               # Optional local MCP helper scripts
├── hooks/                      # Optional lifecycle hooks (pre_task / post_tool / pre_finish)
├── scripts/                    # Shared helper modules and requirements files
├── assets/
│   └── icon.svg                # Agent icon and read-only visual assets
└── META-INF/                   # Integrity manifest, compiled index, and optional signature chain
    ├── descriptor.pb           # Compiled Protobuf descriptor stored uncompressed (ZIP Store)
    ├── manifest.json           # Canonical JSON manifest (tree_sha256, descriptor_sha256, per-file hashes)
    ├── signature.cms           # Optional detached RFC 5652 CMS Ed25519 signature over manifest.json
    ├── signer.der              # Optional signer leaf X.509 DER certificate
    └── chain/01.der..08.der    # Optional intermediate CA chain (up to 8 certificates)
```

| Path | Role |
| --- | --- |
| `agent.toml` | Primary descriptor (rejects unknown fields): `schema_version`, `agent_id`, two-part `version`, `kind` (`general`, `collaboration`, or `domain`), `[source]` (`namespace`, `name`, `architecture = "aegyce-agent-v1"`), `[routing]`, `[rules]`, `[runtime.python]`, `[permissions]`, and optional `large_package_reason`. |
| `rules/` | Base rules (`rules/AGENT.md`) and conditional rules (`rules/conditional/*.md`). |
| `skills/<skill>/` | Modular skill instructions (`SKILL.md` with YAML frontmatter) plus optional `references/`, `scripts/`, and `assets/`. |
| `tools/<tool>/` | Tool definitions (`tool.toml`) and implementation scripts (for example, managed Python `3.12` scripts accepting CLI flags or JSON on stdin and returning JSON on stdout). |
| `knowledge/` | Knowledge index (`knowledge/index.toml`) and bundled read-only documents or offline SQLite databases. |
| `memory/` | Structured memory schema (`memory/schema.toml`, `aegyce-memory/1`) and optional sanitized shared entries (`memory/shared/*.toml`). |
| `mcp/` & `hooks/` | Optional Model Context Protocol server declarations (`mcp/mcp.toml`) and Aegyce OS lifecycle hooks (`pre_task`, `post_tool`, `pre_finish`). |
| `META-INF/descriptor.pb` | Deterministically compiled Protobuf binary index stored uncompressed (ZIP Store) so tools inspect metadata instantly without unpacking or executing code; verified byte-for-byte against the `.toml` sources. |
| `META-INF/manifest.json` | Canonical JSON inventory listing `format_version`, `source`, `agent_source_id`, `version`, `tree_sha256`, `descriptor_sha256`, and per-file SHA-256 digests, sizes, and POSIX modes. |
| `META-INF/signature.cms`, `signer.der` & `chain/*.der` | Optional detached RFC 5652 CMS Ed25519 signature over canonical `manifest.json`, signer X.509 DER certificate, and up to `8` intermediate CA certificates. |

## Two-Part Versioning & Python Shebang Rules

- **Strict two-part version (`X.Y`)**: `version` in `agent.toml` must use two-part syntax (such as `1.0`, with optional `-prerelease`/`+build` suffixes). Three-part versions such as `1.0.0` are rejected outright with no fallback.
- **Managed Python minor & shebang policy**: Aegyce OS `1.0` provides managed Python `3.11`, `3.12` (recommended default), `3.13`, and `3.14` declared in `[runtime.python].version`. Every `.py` script inside an `.agt` archive must either **omit `#!`** (invoked with `-I` by the managed interpreter) or start with an explicit minor-version shebang matching `[runtime.python].version` (for example, `#!/usr/bin/env python3.12`). Bare `#!/usr/bin/env python` or `#!/usr/bin/env python3` shebangs are rejected at pack and verify time.

## Unbounded Size, `>0.5 GiB` Disclosure & Safety Guards

- **No artificial size cap (automatic ZIP64)**: Archives under `4 GiB` emit canonical ZIP 2.0 byte-for-byte; once any entry or archive offset reaches `4 GiB`, `agt` automatically writes canonical ZIP64 headers and EOCD records. Entry count is capped at `2048`.
- **Large-package risk disclosure (`>0.5 GiB`)**: Any `.agt` archive strictly exceeding `0.5 GiB` (`512 MiB` / `536,870,912` bytes) triggers an explicit size and risk disclosure in `agt inspect`/`verify`/`install` and on Aegyce Marketplace, and requires a clean non-empty `large_package_reason` explanation in `catalog.json` (and may also declare `large_package_reason` in `agent.toml`).
- **Abnormal expansion protection (100× limit)**: Blocks entries larger than `1 MiB` whose unpacked size expands more than `100×` (`uncompressed > compressed * 100`), preventing disk or memory exhaustion during extraction.
- **Constant-RAM streaming & content guards**: Packing, verification, signing, and unpacking stream data in `64 KiB` chunks without buffering entire archives in RAM, while blocking symlinks, local runtime or dependency directories (`venv`, `site-packages`, `__pycache__`, `node_modules`, `session`, `sessions`, `private`, `user-memory`), prebuilt native binaries (ELF/PE/Mach-O, `.so`/`.dll`/`.dylib`/`.pyc`), and embedded signing key material.

## Offline Verification & Inspection

Verify the SHA-256 digest and inspect or validate the archive with the standalone [`agt`](https://github.com/Aegyce/agt) CLI against the public trust roots in [`../trust/`](../trust/):

```bash
sha256sum -c aesy-1.0.agt.sha256
agt inspect aesy-1.0.agt
agt verify --trust-dir trust/ aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-bundle --verify-trust-dir trust/
```

- `sha256sum -c` checks the downloaded archive against its published `.sha256` file (or compare against `sha256` in [`../catalog.json`](../catalog.json)).
- `agt inspect` reads `META-INF/descriptor.pb` and `META-INF/manifest.json` directly without unpacking or running any package code.
- `agt verify --trust-dir trust/` checks per-file SHA-256 digests, byte-for-byte `descriptor.pb` equivalence, the RFC 5652 CMS signature, the official root CA (`trust/publishers.pem`), revocations (`trust/revocations.pem`), and publisher policy (`trust/policy.json`) in constant RAM.

For the full CLI reference (`init`, `pack`, `sign`, `verify`, `inspect`, `unpack`, `search`, `install`, `list`, `remove`, `repo`), see [Aegyce/agt](https://github.com/Aegyce/agt).

## Installing in Aegyce OS

In Aegyce OS `1.0`, manage and import `.agt` archives from the terminal using `/agents`:

- **Official certified packages**: Automatically verified offline against the system publisher trust roots, CRLs, and policy before admission into `/var/lib/aegyce/agents/`.
- **Uncertified or local test packages**: Clearly marked **Uncertified** and require explicit TUI confirmation plus local administrator password verification before import.
- **Enterprise internal roots (optional)**: Organizations may import an internal root CA on their own managed hosts without affecting public Marketplace verification.
- **Immutability**: Once admitted, a given `(source, version)` pair cannot be silently overwritten with different content; updates require a new version or explicit replacement policy.

## Related Guides

- [Back to Aegyce Marketplace](../README.md)
- [Publishing & Official Certification Workflow](certification-workflow.md)
- [Using `.agt` Packages with Other AI Tools](using-agt-with-other-ai-tools.md)
