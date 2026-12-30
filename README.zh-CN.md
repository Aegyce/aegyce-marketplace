# Aegyce Marketplace

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](README.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](README.md)

**Aegyce Marketplace**是[Aegyce OS](https://github.com/Aegyce/Aegyce)（[aegyce.com](https://aegyce.com)）的官方**`.agt`**智能体目录、Release摘要锁定索引及公开信任根/吊销列表仓库，为[`https://marketplace.aegyce.com/catalog.json`](https://marketplace.aegyce.com/catalog.json)提供数据支持，同时提供`.agt`封装格式、开发者中心上架及跨AI工具复用指南。

## 官方`.agt`智能体目录（`1.0`）

机器可读目录维护在[`catalog.json`](catalog.json)（`schema_version = "aegyce-marketplace/1"`），公开根证书、吊销列表与发布者信任策略位于[`trust/`](trust/)（`publishers.pem`、`revocations.pem`、`policy.json`）。

| 包名 | 仓库UID | 显示名称 | 类型 | 版本 | Python | 分发方式 | 职责简介 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `aesy` | `e217771542f685d3` | Aesy | `general` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aesy/releases/tag/v1.0)（`aesy-1.0.agt`） | 本机非跨系统场景下的内置通用智能体，处理日常分析、公文起草、只读系统检查、网页检索、工作区编程与Python执行等任务。 |
| `aeco` | `ba40d857ed03fd47` | Aeco | `collaboration` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-aeco/releases/tag/v1.0)（`aeco-1.0.agt`） | 跨系统场景下的本机内置通用智能体，负责跨主机协作与任务委派。 |
| `app-compat` | `8dc971602a8a81da` | AppCompat | `domain` | `1.0` | `3.12` | [GitHub Release `cert-app-compat-v1.0-cca4e45a3868`](https://github.com/Aegyce/aegyce-marketplace/releases/tag/cert-app-compat-v1.0-cca4e45a3868)（`app-compat-1.0.agt`） | 诊断应用程序在当前Aegyce OS运行所需的动态库、解释器与依赖条件，并生成可验证的运行环境适配方案。 |
| `codecraft` | `7c3067675264786c` | CodeCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-codecraft/releases/tag/v1.0)（`codecraft-1.0.agt`） | 在隔离工作区内完成代码仓库分析、功能开发、测试调试与代码复核。 |
| `doccraft` | `7f0e2af337b16b5d` | DocCraft | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-doccraft/releases/tag/v1.0)（`doccraft-1.0.agt`） | 在工作区内起草、核校与整理技术文档、GB/T 9704—2012公文及交付报告。 |
| `sysops` | `3ae8fd38695dca8f` | SysOps | `domain` | `1.0` | `3.12` | [GitHub Release `v1.0`](https://github.com/Aegyce/agent-sysops/releases/tag/v1.0)（`sysops-1.0.agt`） | 分析系统健康指标、预测容量趋势、排查故障，并按权限边界执行可回滚修复。 |

## 安装与校验

使用独立的[`agt`](https://github.com/Aegyce/agt)命令行工具可直接检索、安装与管理官方认证智能体：

先用`agt search`核对源码仓库与UID。不同仓库可以发布同名包。下面以Aesy为例，最后一行仅用于移除独立安装的副本。

```bash
agt search
agt install e217771542f685d3
agt list
agt remove e217771542f685d3 --target local
```

- **在Aegyce OS中**：`agt install <agent_uid>`会自动联动`aegyce agent install`（复用系统内置信任根、吊销列表及必要时的本机管理员密码确认），也可在终端通过`/agents`统一管理。
- **在独立Linux/macOS中**：`agt install <agent_uid>`从`catalog.json`获取对应Release，对照内置官方根证书与吊销列表校验SHA-256摘要和数字签名后，将已验证的智能体安装至本机目录。

### 离线校验与手动解包

如需在离线环境核验或手动检查，可从对应智能体仓库的GitHub Releases下载已签名的`.agt`包与`.sha256`校验文件（例如[`Aegyce/agent-aesy` Releases](https://github.com/Aegyce/agent-aesy/releases)），对照[`trust/`](trust/)公开信任目录执行校验与解包：

```bash
sha256sum -c aesy-1.0.agt.sha256
agt verify --trust-dir trust/ aesy-1.0.agt
agt inspect aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-bundle
```

官方认证包会离线对照内置官方根证书自动完成校验；未签名或本地自签包会明确标注为未认证，在Aegyce OS中须本机管理员密码确认后才可导入。

## 向Aegyce市场提交上架

开发者提交智能体上架**无需自备证书**：

1. 使用`agt init`、`agt pack`与`agt verify`在本地打包并完成完整性校验，随后在源码仓库发布包含不可变`.agt`文件与`.sha256`校验文件的GitHub Release。
2. 前往[**开发者中心（`https://console.aegyce.com/submit`）**](https://console.aegyce.com/submit)粘贴GitHub Release链接并填写简明介绍（归档大于`0.5GiB`时须填写大体积说明）。
3. 经自动预检与管理员审核通过后，官方签名环境签发并同步至`https://marketplace.aegyce.com/catalog.json`。同开发者同仓库更新自动复用原有记录，并可随时在开发者中心申请下架。

完整步骤、应急吊销机制（`trust/revocations.pem`与`trust/policy.json`）以及可选本地/企业私有CA签名命令见[智能体上架与官方认证流程](docs/certification-workflow.zh-CN.md)。

## 使用文档与跨工具复用

- [`agt`命令行工具与库](https://github.com/Aegyce/agt)：独立纯Rust工具链，支持安装、检索、列举、移除、初始化、打包、签名、校验、查看与解包`.agt`文件。
- [智能体上架与官方认证流程](docs/certification-workflow.zh-CN.md)：零证书开发者中心提交、官方签发、版本更新与下架管理、吊销列表机制以及可选本地/企业私有CA签名命令。
- [`.agt`封装格式与校验说明](docs/agt-format.zh-CN.md)：确定性ZIP64目录结构、`agent.toml`、`META-INF/`校验模型、无硬上限体积与超`0.5GiB`披露，以及Aegyce OS导入流程。
- [在其他AI工具中使用`.agt`智能体包](docs/using-agt-with-other-ai-tools.zh-CN.md)：解包`.agt`归档并在Aegyce OS之外复用规则、Skill、知识库、记忆结构、MCP配置与Python 3.12工具的通用实践指南。

## 许可协议

本仓库原创内容采用[CC BY-NC 4.0](LICENSE)许可协议。商业用途须另行取得[书面授权](COMMERCIAL-LICENSE.md)。
