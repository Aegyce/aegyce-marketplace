# Aegyce Marketplace

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](README.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](README.md)

**Aegyce Marketplace** 是 [Aegyce OS](https://github.com/Aegyce/Aegyce)（[aegyce.com](https://aegyce.com)）的官方 **`.agt`** Agent 能力包目录、Release 校验锁定索引与发布者公开验签根仓库，同时提供在其他 AI 工具中直接使用 `.agt` 包的通用指南。

## 官方 `.agt` Agent 目录（`1.0`）

机器可读索引维护在 [`catalog.json`](catalog.json)（`schema_version = "aegyce-marketplace/1"`），公开验签根证书、吊销列表与发布者信任策略位于 [`trust/`](trust/)（`publishers.pem`、`revocations.pem`、`policy.json`）。

| Agent 标识 | 显示名称 | 类型 | 版本 | Python | 分发方式 | 职责简介 |
| --- | --- | --- | --- | --- | --- | --- |
| `aesy` | Aesy | `general` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aesy/releases/tag/v1.0)（`aesy-1.0.agt`） | 本机非跨系统场景下的内置通用 Agent，承接未匹配领域专家的本机日常分析、公文起草、只读系统核查、网页检索、工作区编程与 Python 执行等任务。 |
| `aeco` | Aeco | `collaboration` | `1.0` | `3.12` | 随 Aegyce OS `1.0` 内置交付 | 跨系统场景下在本机使用的内置通用 Agent，承接未匹配领域专家的跨主机对等协作与协议转交。 |
| `app-compat` | AppCompat | `domain` | `1.0` | `3.12` | 随 Aegyce OS `1.0` 内置交付 | 诊断应用程序在当前 Aegyce OS 运行所需的动态库、解释器与依赖条件，并生成可验证的运行环境适配方案。 |
| `codecraft` | CodeCraft | `domain` | `1.0` | `3.12` | 随 Aegyce OS `1.0` 内置交付 | 在受控工作区内承担代码仓库测绘、功能实现、测试调试与代码审查重构任务。 |
| `doccraft` | DocCraft | `domain` | `1.0` | `3.12` | 随 Aegyce OS `1.0` 内置交付 | 在工作区内起草、审校与整理技术文档、GB/T 9704—2012 公文及交付报告。 |
| `sysops` | SysOps | `domain` | `1.0` | `3.12` | 随 Aegyce OS `1.0` 内置交付 | 分析系统健康指标、预测容量趋势、定位运行故障，并执行有边界且带检查点的受控修复。 |

## 在 Aegyce OS 中验证与安装

1. 从对应 Agent 仓库的 GitHub Releases 下载已签名的 `.agt` 交付包及 `.sha256` 校验文件（例如 [`Aegyce/agent-aesy` Releases](https://github.com/Aegyce/agent-aesy/releases)）。
2. 使用独立的 [`agt`](https://github.com/Aegyce/agt) 命令行工具（`1.0`），对照本仓库 [`trust/`](trust/) 中的公开信任目录校验完整性与签名：

```bash
sha256sum -c aesy-1.0.agt.sha256
agt inspect aesy-1.0.agt
agt verify --trust-dir trust/ aesy-1.0.agt
```

3. 在 Aegyce OS 中通过 `/agents` 导入和管理 Agent。经官方发布者信任根签名的认证包自动完成验签准入；未认证能力包须经本机管理员 PAM 复验确认。

## 使用文档与跨工具复用

- [`agt` 命令行工具与库](https://github.com/Aegyce/agt)：独立纯 Rust 工具链（`1.0`），支持创建、打包、签名、验证、查看与安全解包 `.agt` 能力包。
- [`.agt` 能力包格式与验签说明](docs/agt-format.zh-CN.md)：确定性 ZIP 目录结构、`META-INF/descriptor.pb`、清单与签名校验，以及 Aegyce OS 导入流程。
- [在其他 AI 工具中使用 `.agt` 能力包](docs/using-agt-with-other-ai-tools.zh-CN.md)：解包 `.agt` 归档并在 Aegyce OS 之外复用其规则、Skill、知识库、记忆结构、MCP 配置与 Python `3.12` 工具的通用实践指南。

## 许可协议

本仓库原创内容采用 [CC BY-NC 4.0](LICENSE) 许可协议。商业用途须另行取得[书面授权](COMMERCIAL-LICENSE.md)。
