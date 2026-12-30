# Using `.agt` Packages with Other AI Tools

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](using-agt-with-other-ai-tools.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](using-agt-with-other-ai-tools.zh-CN.md)

Because an **`.agt`** archive is a standard, self-contained ZIP/ZIP64 package with plain-text TOML, Markdown, and Python files, you can also unpack and reuse its rules, skills, knowledge documents, memory schemas, MCP configurations, and tools inside other AI tools outside Aegyce OS. Exact integration steps depend on the formats and interfaces supported by your host AI tool.

## 1. Install Directly with `agt` (Recommended)

With the standalone [`agt`](https://github.com/Aegyce/agt) CLI, you can search, install, list, and remove certified `.agt` agents directly without manual downloads:

Check the source repository and UID with `agt search`. Different repositories can publish packages with the same name. This example uses Aesy. The last command removes only a standalone installation.

```bash
agt search
agt install e217771542f685d3
agt list
agt remove e217771542f685d3 --target local
```

- **Standalone Linux / macOS**: `agt install <agent_uid>` verifies the catalog SHA-256 digest and cryptographic signature against the built-in official root CA and CRL, then installs the verified bundle into your local directory for direct reuse.
- **Aegyce OS**: `agt install <agent_uid>` links automatically to `aegyce agent install`, reusing system trust roots and local administrator confirmation when required.

## 2. Offline Verification & Manual Unpack

For offline or manual workflows, verify the downloaded `.agt` archive against the published checksum (and against [`../catalog.json`](../catalog.json)) and [`../trust/`](../trust/), then unpack it into a clean directory:

```bash
sha256sum -c aesy-1.0.agt.sha256
agt verify --trust-dir trust/ aesy-1.0.agt
agt inspect aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-1.0 --verify-trust-dir trust/
```

If `agt` is not installed, you can also extract the standard ZIP archive after verifying `.sha256`:

```bash
unzip aesy-1.0.agt -d ./aesy-1.0
```

Inspect `agent.toml` first to see the declared skills, rules, knowledge index, memory schema, required Python minor version (`[runtime.python]`), and requested capabilities (`[permissions]`).

## 3. Map `.agt` Contents to Your AI Tool

| `.agt` Path | How to Reuse Outside Aegyce OS |
| --- | --- |
| `rules/AGENT.md` | Load as the agent's system or project instructions. |
| `rules/conditional/*.md` | Attach conditionally when the corresponding `stage`, `intent`, `skill`, or `path_glob` declared under `[[rules.conditional]]` in `agent.toml` is active. |
| `skills/<name>/SKILL.md` | Register each skill directory (`SKILL.md` with YAML frontmatter plus sibling `references/`, `scripts/`, or `assets/` if present) with any AI tool that supports Markdown skill files. |
| `knowledge/` | Provide documents listed in `knowledge/index.toml` as reference context or retrieval sources. |
| `memory/schema.toml` | Map the structured summary fields (`aegyce-memory/1`) to your host tool's session-summary or memory format if supported. |
| `mcp/mcp.toml` | When present, translate the declared MCP server command and arguments into your host tool's MCP client configuration (verifying paths and Python minor version). |
| `tools/<tool>/tool.toml` | Each tool declares its `name`, `description`, `input_schema`, and entrypoint script. Run scripts with the Python minor version declared in `agent.toml` (`python3.12` for official Aegyce `1.0` agents), passing CLI flags or a JSON object on stdin and reading structured JSON from stdout. |

## 4. Python Runtime & Tool Invocation Example

Official Aegyce `1.0` `.agt` packages target **Python `3.12`** (explicit minor version, never bare `python` or `python3`). Check `[runtime.python]` in `agent.toml`, and invoke bundled tools with `python3.12`:

```bash
python3.12 ./aesy-1.0/tools/sys-inspect/inspect.py --section overview
```

Or pass structured JSON on standard input as defined in `tool.toml`:

```bash
printf '{"section":"overview"}\n' | python3.12 ./aesy-1.0/tools/sys-inspect/inspect.py
```

Review `tools/<tool>/tool.toml` and `rules/AGENT.md` before wiring a tool into an external agent runtime so path boundaries (such as `/workspace`) and timeout limits match your environment.

## 5. Security Boundaries Outside Aegyce OS

Running unpacked `.agt` assets outside Aegyce OS does **not** automatically replicate Aegyce OS's native runtime defenses:

- **Native Aegyce OS controls**: Cryptographic `.agt` admission and administrator confirmation, lifecycle `hooks/` enforcement, Linux namespace/`pivot_root`/`cgroup v2` workspace sandboxing, **SELinux Enforcing**, and local data protection (`⟪AEG-REF:...⟫` mapping before outbound model calls) are provided by Aegyce OS itself.
- **Host responsibility**: When using `.agt` files in another AI tool, enforce filesystem scoping, command approval, network isolation, and sensitive-data filtering using your host tool's own security mechanisms, and inspect scripts before running them.

## 6. Licensing

Original Aegyce `.agt` packages are licensed under [CC BY-NC 4.0](../LICENSE). Commercial use requires [separate written permission](../COMMERCIAL-LICENSE.md). Retain the bundled `LICENSE` file when redistributing or adapting non-commercial derivatives.

## Related Guides

- [Back to Aegyce Marketplace](../README.md)
- [Publishing & Official Certification Workflow](certification-workflow.md)
- [`.agt` Package Format & Verification](agt-format.md)
