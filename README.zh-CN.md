# Aegyce Marketplace

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](README.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](README.md)

**Aegyce Marketplace** 是 [Aegyce OS](https://github.com/Aegyce/Aegyce)（[aegyce.com](https://aegyce.com)）的官方 **`.agt`** 智能体目录、认证 Pull Request 受理与官方 CA 代签入口、Release 摘要锁定索引及公开信任根/吊销列表仓库。认证条目合入 `catalog.json` 后会自动同步至 `https://aegyce.com/marketplace/catalog.json`。本仓库同时提供在其他 AI 工具中复用 `.agt` 包的通用指南。

## 官方 `.agt` 智能体目录（`1.0`）

机器可读目录维护在 [`catalog.json`](catalog.json)（`schema_version = "aegyce-marketplace/1"`），公开根证书、吊销列表与发布者信任策略位于 [`trust/`](trust/)（`publishers.pem`、`revocations.pem`、`policy.json`）。

| Agent 标识 | 显示名称 | 类型 | 版本 | Python | 分发方式 | 职责简介 |
| --- | --- | --- | --- | --- | --- | --- |
| `aesy` | Aesy | `general` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aesy/releases/tag/v1.0)（`aesy-1.0.agt`） | 本机非跨系统场景下的内置通用 Agent，处理本机日常分析、公文起草、只读系统检查、网页检索、工作区编程与 Python 脚本等任务。 |
| `aeco` | Aeco | `collaboration` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aeco/releases/tag/v1.0)（`aeco-1.0.agt`） | 跨系统场景下在本机使用的内置通用 Agent，负责跨主机对等协作与任务委派。 |
| `app-compat` | AppCompat | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-app-compat/releases/tag/v1.0)（`app-compat-1.0.agt`） | 诊断应用程序在当前 Aegyce OS 运行所需的动态库、解释器与依赖条件，并生成可验证的运行环境适配方案。 |
| `codecraft` | CodeCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-codecraft/releases/tag/v1.0)（`codecraft-1.0.agt`） | 在独立工作区内完成代码仓库梳理、功能开发、测试调试与代码审查重构任务。 |
| `doccraft` | DocCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-doccraft/releases/tag/v1.0)（`doccraft-1.0.agt`） | 在工作区内起草、审校与整理技术文档、GB/T 9704—2012 公文及交付报告。 |
| `sysops` | SysOps | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-sysops/releases/tag/v1.0)（`sysops-1.0.agt`） | 分析系统健康指标、预测容量趋势、定位运行故障，并执行有边界且支持版本回滚的检查点修复。 |

## 安装与校验

使用独立的 [`agt`](https://github.com/Aegyce/agt) 命令行工具（`1.0`）可直接检索、安装与管理官方认证智能体：

```bash
agt search
agt install aesy
agt list
agt remove aesy
```

- **在 Aegyce OS 中**：`agt install <agent_id>` 会自动联动 `aegyce agent install`（复用系统内置信任根、吊销列表及必要时的本机管理员 PAM 复验确认），也可在终端通过 `/agents` 统一管理。
- **在独立 Linux / macOS 中**：`agt install <agent_id>` 从 `catalog.json` 获取对应 Release，对照内置官方根证书与吊销列表校验 SHA-256 摘要和数字签名后，将已验证的智能体安装至本机目录。

### 离线校验与手动解包

如需在离线环境核验或手动审查，可从对应 Agent 仓库的 GitHub Releases 下载已签名的 `.agt` 包与 `.sha256` 校验文件（例如 [`Aegyce/agent-aesy` Releases](https://github.com/Aegyce/agent-aesy/releases)），对照 [`trust/`](trust/) 公开信任目录执行校验与解包：

```bash
sha256sum -c aesy-1.0.agt.sha256
agt verify --trust-dir trust/ aesy-1.0.agt
agt inspect aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-bundle
```

官方认证包会离线对照内置官方根证书自动完成校验；社区或自签包会明确标注为未认证，在 Aegyce OS 中须本机管理员通过 PAM 复验确认后才可导入。

## 提交智能体申请官方认证

开发者申请官方认证上架时**无需自备证书**：

1. 使用 `agt init` 与 `agt pack` 在本地打包并检查完整性，随后在源码仓库发布包含不可变 `.agt` 文件与 `.sha256` 校验文件的 GitHub Release。
2. 向 `Aegyce/aegyce-marketplace` 提交仅修改 `catalog.json` 单条记录的 Pull Request。
3. 自动化检查（`validate-catalog.yml` 与基于受信任 `main` 运行的无密钥 `prepare` 作业）**仅作前置预检**并在 PR 留言锁定 `head` 提交的审核清单，CI 通过**绝不会自动触发**官方签名或发布。**最后一步始终须由维护者在 GitHub `official-signing` 受保护环境中点击 Review deployments -> Approve and deploy 完成人工审批**；审批通过后自动复核 PR 提交未被篡改、由受限中间代签 CA（`CA:TRUE,pathlen:0`）签发一次性 Ed25519 叶子证书执行 `agt sign --chain` 与离线信任链校验、发布不可变 Release（`cert-<agent_id>-v<version>`）、推送 `catalog.json`（及新命名空间时的 `trust/policy.json`）至 `main`、留言关闭原 PR 并立即通过 `sync-catalog.yml` 同步至官网（顶级根 CA 签名密钥始终离线保管，可随时通过 `trust/revocations.pem` 吊销中间 CA）。

- **L1 · 官方认证（Certified）**：经 Aegyce 官方 CA 代签（或认证伙伴证书签名）并锁入 `catalog.json`，Aegyce OS 离线自动校验通过。
- **L2 · 社区与自签包（未认证）**：可用于本地调试与社区分享，Aegyce OS 导入时标注为未认证，须本机管理员确认（自签证书不会获得官方认证标识）。
- **L3 · 企业私有 CA（可选）**：企业可用内部 CA 为私有智能体签名，并仅在自家主机手动导入企业根证书。

完整步骤、应急吊销机制（`trust/revocations.pem` 与 `trust/policy.json`）以及可选本地 OpenSSL 3.x Ed25519 命令见[智能体认证与官方代签流程](docs/certification-workflow.zh-CN.md)。

## 使用文档与跨工具复用

- [`agt` 命令行工具与库](https://github.com/Aegyce/agt)：独立纯 Rust 工具链（`1.0`），支持安装、检索、列举、移除、初始化、打包、签名、校验、查看与解包 `.agt` 文件。
- [智能体认证与官方代签流程](docs/certification-workflow.zh-CN.md)：零证书提交 PR、三级信任体系、官方 CA 代签、吊销列表机制以及可选本地/企业私有 CA 签名命令。
- [`.agt` 智能体包格式与校验说明](docs/agt-format.zh-CN.md)：可复现 ZIP 目录结构、`META-INF/descriptor.pb`、清单与数字签名校验，以及 Aegyce OS 导入流程。
- [在其他 AI 工具中使用 `.agt` 智能体包](docs/using-agt-with-other-ai-tools.zh-CN.md)：解包 `.agt` 归档并在 Aegyce OS 之外复用规则、Skill、知识库、记忆结构、MCP 配置与 Python `3.12` 工具的通用实践指南。

## 许可协议

本仓库原创内容采用 [CC BY-NC 4.0](LICENSE) 许可协议。商业用途须另行取得[书面授权](COMMERCIAL-LICENSE.md)。
