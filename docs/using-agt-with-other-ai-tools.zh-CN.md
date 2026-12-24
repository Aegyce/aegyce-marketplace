# 在其他 AI 工具中使用 `.agt` 能力包

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](using-agt-with-other-ai-tools.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](using-agt-with-other-ai-tools.md)

由于 **`.agt`** 本质上是包含纯文本 TOML、Markdown 与 Python 脚本的自包含标准 ZIP 归档，使用者不仅可以在 Aegyce OS 中直接导入运行，也可以在 Aegyce OS 之外将其解包，把其中的规则、Skill、知识文档、记忆结构、MCP 配置与工具复用到其他 AI 工具中。具体接入方式取决于目标 AI 工具所支持的格式与接口。

## 1. 使用 `agt` 一键安装（推荐）

使用独立的 [`agt`](https://github.com/Aegyce/agt) `1.0` 命令行工具，可直接检索、安装、列举与移除官方认证 `.agt` 智能体，无需手动下载解压：

```bash
agt search
agt install aesy
agt list
agt remove aesy
```

- **独立 Linux / macOS**：`agt install <agent_id>` 会按官方目录校验 SHA-256 摘要，并对照内置官方根证书与吊销列表验证数字签名，通过后安装至本机目录供其他 AI 工具直接复用。
- **Aegyce OS**：`agt install <agent_id>` 自动联动 `aegyce agent install`，复用系统信任根与本机管理员确认机制。

## 2. 离线校验与手动解包

如需在离线环境手动操作，请先对照随 Release 发布的 `.sha256` 文件（以及 [`../catalog.json`](../catalog.json) 中锁定的校验值）与 [`../trust/`](../trust/) 公开信任目录核验完整性与签名，再解包至独立目录：

```bash
sha256sum -c aesy-1.0.agt.sha256
agt verify --trust-dir trust/ aesy-1.0.agt
agt inspect aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-1.0
```

若本机未安装 `agt`，在确认 `.sha256` 校验通过后也可按标准 ZIP 解压：

```bash
unzip aesy-1.0.agt -d ./aesy-1.0
```

解包后先查看根目录的 `agent.toml`，确认该 Agent 声明的 Skill 列表、规则入口、知识库索引、记忆结构、所需 Python 次版本号（`[runtime.python]`）以及权限需求（`[permissions]`）。

## 3. 将 `.agt` 内容接入其他 AI 工具

| `.agt` 目录或文件 | 在 Aegyce OS 之外的复用方式 |
| --- | --- |
| `rules/AGENT.md` | 作为该 Agent 的系统指令或项目级规则加载。 |
| `rules/conditional/*.md` | 当任务命中 `agent.toml` 中 `[[rules.conditional]]` 声明的意图或 Skill 时按条件加载。 |
| `skills/<name>/SKILL.md` | 将各 Skill 目录（包含带 YAML frontmatter 的 `SKILL.md` 及同级 `references/`、`assets/`）注册到支持 Markdown Skill 的 AI 工具中。 |
| `knowledge/` | 将 `knowledge/index.toml` 索引的文档作为参考上下文或检索知识源接入。 |
| `memory/schema.toml` | 如宿主工具支持结构化记忆或会话摘要，可按 `aegyce-memory/1` 定义的字段映射使用。 |
| `mcp/mcp.toml` | 如包内包含该文件，可按其中声明的服务命令与参数转为宿主工具的 MCP 客户端配置，并核对路径与 Python 次版本号。 |
| `tools/<tool>/tool.toml` | 每个工具声明了 `name`、`description`、`input_schema` 与脚本路径（如 `tools/py-exec/run.py`）。使用 `agent.toml` 指定的 Python 次版本（Aegyce `1.0` 官方 Agent 为 `python3.12`）运行，支持命令行参数或标准输入 JSON，输出结构化 JSON。 |

## 4. Python 运行环境与工具调用示例

Aegyce `1.0` 官方 `.agt` 能力包统一面向 **Python `3.12`**（显式指定次版本号，不依赖裸 `python` 或 `python3`）。请先核对 `agent.toml` 中的 `[runtime.python]`，再使用 `python3.12` 调用包内工具：

```bash
python3.12 ./aesy-1.0/tools/sys-inspect/inspect.py --section overview
```

也可按 `tool.toml` 中定义的 `input_schema` 通过标准输入传入 JSON：

```bash
printf '{"section":"overview"}\n' | python3.12 ./aesy-1.0/tools/sys-inspect/inspect.py
```

将工具接入外部 AI 运行环境前，请核对 `tools/<tool>/tool.toml` 与 `rules/AGENT.md` 中的目录边界（例如 `/workspace`）及超时限制，使其与当前运行环境一致。

## 5. 在 Aegyce OS 之外的安全边界

在 Aegyce OS 之外解包复用 `.agt` 内容时，不会自动获得 Aegyce OS 原生的系统级防护能力：

- **Aegyce OS 原生强制机制**：`.agt` 签名准入与管理员 PAM 复验、`hooks/` 生命周期拦截、Linux Namespace/`pivot_root`/`cgroup v2` 工作区沙箱、**SELinux Enforcing** 以及外发大模型前的本地数据保护（`⟪AEG-REF:...⟫` 脱敏映射）均由 Aegyce OS 运行时原生落实。
- **外部宿主工具责任**：在其他 AI 工具中复用 `.agt` 时，请使用宿主工具自身的文件访问限制、命令审批、网络隔离与敏感数据过滤机制，并在运行前审查脚本内容。

## 6. 许可协议

Aegyce 官方原创 `.agt` 能力包采用 [CC BY-NC 4.0](../LICENSE) 许可协议；商业用途须另行取得[书面授权](../COMMERCIAL-LICENSE.md)。在非商业场景下分发或改编时，请保留包内完整的 `LICENSE` 文件。

## 相关文档

- [返回 Aegyce Marketplace 首页](../README.zh-CN.md)
- [智能体认证与官方代签流程](certification-workflow.zh-CN.md)
- [`.agt` 智能体包格式与校验说明](agt-format.zh-CN.md)
