# `.agt` 智能体包格式与校验说明

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](agt-format.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](agt-format.md)

**`.agt`**（`format_version = "agt/1"`）是 Aegyce 定义的自包含、可复现 ZIP 归档格式，用于将完整的 Agent 智能体（`schema_version = "aegyce-agent/1"`，两位版本号 `X.Y`）与其完整性清单、二进制描述文件及数字签名打包为单一文件。

## 归档目录结构

每个 `.agt` 文件均为标准 ZIP 归档，仅包含相对路径并按固定顺序构建：

| 路径 | 职责说明 |
| --- | --- |
| `agent.toml` | 核心描述清单，声明 `schema_version`、`agent_id`、两位 `version`、`kind`（`general`、`collaboration` 或 `domain`）、`[source]`（`namespace`、`name`、`architecture`）、`[routing]`、`[rules]`、`[runtime.python]` 与 `[permissions]`。 |
| `rules/AGENT.md` 与 `rules/conditional/*.md` | Agent 基础运行规则及绑定特定意图或 Skill 的条件规则。 |
| `skills/<skill>/SKILL.md` | 模块化 Skill 说明（带 YAML frontmatter 的 Markdown）以及可选参考资料与资源文件。 |
| `tools/<tool>/tool.toml` | 工具声明及实现脚本（例如基于受控 Python `3.12` 的脚本，接受命令行参数或标准输入 JSON，输出结构化 JSON）。 |
| `knowledge/index.toml` 与 `knowledge/*` | 内置知识库索引及参考文档。 |
| `memory/schema.toml` | 结构化记忆字段定义（`aegyce-memory/1`）。 |
| `mcp/mcp.toml` 与 `mcp/*` | 可选的 MCP 服务端声明与本地脚本。 |
| `hooks/*` | 可选的生命周期钩子脚本（在 Aegyce OS 运行时内执行）。 |
| `scripts/*` 与 `assets/*` | 公共辅助模块与图标资源（`assets/icon.svg`）。 |
| `LICENSE` 与 `README.md` | 许可协议文本（Aegyce 官方 Agent 为 CC BY-NC 4.0）与包内说明。 |
| `META-INF/descriptor.pb` | 以 ZIP Store 无压缩方式存放的编译态二进制描述文件，其摘要计入签名校验范围。 |
| `META-INF/manifest.json` | 规范化 JSON 清单，记录 `format_version`、`source`、`agent_source_id`、`version`、`tree_sha256`、`descriptor_sha256` 及逐文件的 SHA-256 摘要与权限位。 |
| `META-INF/signature.cms` 与 `META-INF/signer.der` | 针对规范化清单的分离式 RFC 5652 CMS Ed25519 签名与签名者 X.509 证书。 |

## 校验与数字签名

在安装或解包下载的 `.agt` 文件前，先核验 SHA-256 摘要，并使用独立的 [`agt`](https://github.com/Aegyce/agt) 命令行工具（`1.0`）对照 [`../trust/`](../trust/) 中的公开信任目录检查清单与数字签名：

```bash
sha256sum -c aesy-1.0.agt.sha256
agt inspect aesy-1.0.agt
agt verify --trust-dir trust/ aesy-1.0.agt
```

- `sha256sum -c` 用于对照发布的 `.sha256` 文件校验完整性（也可直接与 [`../catalog.json`](../catalog.json) 中锁定的 `sha256` 字段比对）。
- `agt inspect` 直接读取 `META-INF/descriptor.pb` 与 `META-INF/manifest.json`，不执行包内任何脚本。
- `agt verify --trust-dir trust/` 校验归档内全部文件哈希、`META-INF/descriptor.pb` 一致性、RFC 5652 CMS 签名、官方发布者根证书（`trust/publishers.pem`）、吊销列表（`trust/revocations.pem`）以及发布者信任策略（`trust/policy.json`）。

完整 `.agt` 格式规范以及 `init`/`pack`/`sign`/`verify`/`inspect`/`unpack` 命令参考见 [Aegyce/agt](https://github.com/Aegyce/agt)。

## 在 Aegyce OS 中安装

在 Aegyce OS `1.0` 中，通过终端命令 `/agents` 导入与管理 `.agt` 能力包：

- **官方认证包（L1）**：自动对照系统内置官方根证书、吊销列表与策略完成离线校验后，准入安装至 `/var/lib/aegyce/agents/`。
- **未认证包（L2）**：社区自签或未签名包须在 TUI 弹窗确认并完成本机管理员 **PAM** 复验后方可导入；自签证书不会获得官方认证标识。
- **企业私有 CA（L3）**：仅在手动导入该企业根证书的主机生效。
- **同源不可变**：同一 `(source, version)` 准入后不允许静默替换不同内容，升级须发布新版本。

## 相关文档

- [返回 Aegyce Marketplace 首页](../README.zh-CN.md)
- [智能体认证与官方代签流程](certification-workflow.zh-CN.md)
- [在其他 AI 工具中使用 `.agt` 智能体包](using-agt-with-other-ai-tools.zh-CN.md)
