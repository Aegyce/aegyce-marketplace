# `.agt`封装格式与校验说明

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](agt-format.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](agt-format.md)

**`.agt`**（`format_version = "agt/1"`）是Aegyce定义的自包含、字节级可复现ZIP归档格式，用于将完整智能体（`schema_version = "aegyce-agent/1"`，严格两位版本号`X.Y`）与其完整性清单、编译态二进制描述文件及数字签名封装为单一文件。

## 确定性ZIP64目录结构

每个`.agt`归档仅允许相对路径（长度不超过255字节，禁止符号链接、硬链接、点文件与`..`路径穿越），文件权限统一为`0644`或`0755`。打包时业务文件按字典序排列在前，`META-INF/`元数据区按字典序紧随其后：

```text
<agent>-1.0.agt (ZIP 2.0 / >=4GiB自动升级ZIP64，确定性排序)
├── agent.toml                  # 主清单：标识、两位版本号、源坐标、规则、Python运行时与权限
├── README.md                   # 包内使用说明
├── LICENSE                     # 许可协议原文（官方原创包为CC BY-NC 4.0）
├── COMMERCIAL-LICENSE.md       # 可选商业授权说明
├── rules/
│   ├── AGENT.md                # 基础运行规则入口（[rules].entry）
│   └── conditional/*.md        # 按阶段、意图、Skill或路径条件加载的补充规则
├── skills/
│   └── <skill-id>/
│       ├── SKILL.md            # 带YAML frontmatter的Skill说明
│       ├── references/*        # 可选参考文档（md/yaml/json/txt/csv/tsv）
│       ├── scripts/*           # 可选Skill辅助脚本（.py/.sh）
│       └── assets/*            # 可选只读资源（svg/png/webp等）
├── tools/
│   └── <tool-id>/
│       ├── tool.toml           # 工具名称、描述、入参Schema、运行方式与权限声明
│       └── <entrypoint>        # 受控Python脚本或源码文件（.py/.sh/.c/.rs等）
├── knowledge/
│   ├── index.toml              # 知识库索引清单
│   └── *                       # 只读参考文档或SQLite离线知识库
├── memory/
│   ├── schema.toml             # 结构化记忆定义（aegyce-memory/1）
│   └── shared/<id>.toml        # 可选脱敏共享记忆条目
├── mcp/
│   ├── mcp.toml                # 可选MCP服务声明
│   └── servers/*               # 可选本地MCP辅助脚本
├── hooks/                      # 可选生命周期钩子（pre_task/post_tool/pre_finish）
├── scripts/                    # 共享辅助脚本与依赖清单
├── assets/
│   └── icon.svg                # 智能体图标与其他只读视觉资源
└── META-INF/                   # 完整性清单、编译索引与可选签名链
    ├── descriptor.pb           # 以ZIP Store无压缩存放的Protobuf编译索引
    ├── manifest.json           # 规范化JSON清单（tree_sha256、descriptor_sha256与逐文件哈希）
    ├── signature.cms           # 可选：针对manifest.json的分离式RFC 5652 CMS Ed25519签名
    ├── signer.der              # 可选：签名者叶子X.509 DER证书
    └── chain/01.der..08.der    # 可选：中间CA证书链（最多8级）
```

| 路径 | 职责说明 |
| --- | --- |
| `agent.toml` | 主描述清单（拒绝未知字段），声明`schema_version`、`agent_id`、两位`version`、`kind`（`general`、`collaboration`或`domain`）、`[source]`（`namespace`、`name`、`architecture = "aegyce-agent-v1"`）、`[routing]`、`[rules]`、`[runtime.python]`、`[permissions]`与可选`large_package_reason`。 |
| `rules/` | 基础运行规则（`rules/AGENT.md`）及按条件加载的补充规则（`rules/conditional/*.md`）。 |
| `skills/<skill>/` | 模块化Skill说明（带YAML frontmatter的`SKILL.md`）以及可选`references/`、`scripts/`与`assets/`。 |
| `tools/<tool>/` | 工具声明（`tool.toml`）及实现脚本（例如基于受控Python 3.12的脚本，接受命令行参数或标准输入JSON，输出结构化JSON）。 |
| `knowledge/` | 知识库索引（`knowledge/index.toml`）及内置只读文档或SQLite离线知识库。 |
| `memory/` | 结构化记忆模式（`memory/schema.toml`，`aegyce-memory/1`）及可选脱敏共享记忆（`memory/shared/*.toml`）。 |
| `mcp/`与`hooks/` | 可选的MCP服务端声明（`mcp/mcp.toml`）与Aegyce OS生命周期钩子（`pre_task`/`post_tool`/`pre_finish`）。 |
| `META-INF/descriptor.pb` | 由包内`.toml`配置确定性编译生成的Protobuf索引，采用ZIP Store无压缩存储，无需解压即可快速读取；校验时逐字节重编译比对。 |
| `META-INF/manifest.json` | 规范化JSON清单，记录`format_version`、`source`、`agent_source_id`、`version`、`tree_sha256`、`descriptor_sha256`及逐文件的SHA-256摘要、长度与权限位。 |
| `META-INF/signature.cms`、`signer.der`与`chain/*.der` | 可选的分离式RFC 5652 CMS Ed25519签名、签名者X.509 DER叶子证书及最多8级中间CA证书链。 |

## 两位版本号与Python Shebang规则

- **严格两位版本号（`X.Y`）**：`agent.toml`中的`version`必须采用两位格式（例如`1.0`，可附`-prerelease`或`+build`后缀），三位版本号（如`1.0.0`）会被直接拒绝且不提供兼容回退。
- **受控Python次版本与Shebang约束**：Aegyce OS 1.0内置受控Python `3.11`、`3.12`（默认主力版本）、`3.13`与`3.14`，通过`[runtime.python].version`声明。包内所有`.py`脚本要么**省略`#!`**（由受控解释器以`-I`参数拉起），要么显式声明与`[runtime.python].version`一致的次版本shebang（例如`#!/usr/bin/env python3.12`）；裸写`#!/usr/bin/env python`或`#!/usr/bin/env python3`会在打包与校验阶段被拦截。

## 无硬上限体积、超`0.5GiB`披露与安全护栏

- **不设人为体积上限（自动ZIP64）**：归档小于`4GiB`时输出严格规范的ZIP 2.0；任意条目或偏移量达到`4GiB`时自动切换为标准ZIP64扩展记录。归档总条目数上限为`2048`个。
- **超`0.5GiB`风险披露**：凡归档体积严格超过`0.5GiB`（`512MiB` / `536,870,912`字节），`agt inspect`/`verify`/`install`与Aegyce市场均会显式提示超大型安装包风险与实际体积，且须在`catalog.json`中提供清晰非空的`large_package_reason`说明（亦可在`agent.toml`中声明）。
- **解压体积异常膨胀拦截（100倍上限）**：单文件超过`1MiB`时，拦截解压后体积膨胀超过`100`倍（`uncompressed > compressed * 100`）的异常条目，防止解包撑爆磁盘与内存。
- **恒定内存流式处理与内容护栏**：打包、校验、签名与解包均按`64KiB`分块流式执行，不把大归档整包载入内存；同时拒绝符号链接、本地运行或依赖残留目录（`venv`、`site-packages`、`__pycache__`、`node_modules`、`session`/`sessions`、`private`、`user-memory`）、预编译原生二进制（ELF/PE/Mach-O、`.so`/`.dll`/`.dylib`/`.pyc`）及内嵌签名密钥材料。

## 离线查看与校验

在安装或解包下载的`.agt`文件前，先核验SHA-256摘要，并使用独立的[`agt`](https://github.com/Aegyce/agt)命令行工具对照[`../trust/`](../trust/)中的公开信任目录执行查看、验签或安全解包：

```bash
sha256sum -c aesy-1.0.agt.sha256
agt inspect aesy-1.0.agt
agt verify --trust-dir trust/ aesy-1.0.agt
agt unpack aesy-1.0.agt --output ./aesy-bundle --verify-trust-dir trust/
```

- `sha256sum -c`用于对照发布的`.sha256`文件校验完整性（也可直接与[`../catalog.json`](../catalog.json)中锁定的`sha256`比对）。
- `agt inspect`直接读取`META-INF/descriptor.pb`与`META-INF/manifest.json`，不解压也不执行任何包内代码。
- `agt verify --trust-dir trust/`以恒定内存校验逐文件SHA-256、`descriptor.pb`一致性、RFC 5652 CMS签名、官方根证书（`trust/publishers.pem`）、吊销列表（`trust/revocations.pem`）与发布者策略（`trust/policy.json`）。

完整命令参考（`init`、`pack`、`sign`、`verify`、`inspect`、`unpack`、`search`、`install`、`list`、`remove`、`repo`）见[Aegyce/agt](https://github.com/Aegyce/agt)。

## 在Aegyce OS中安装

在Aegyce OS 1.0中，通过终端命令`/agents`导入与管理`.agt`智能体包：

- **官方认证包**：自动对照系统内置官方根证书、吊销列表与策略完成离线验签后，准入安装至`/var/lib/aegyce/agents/`。
- **未认证或本地测试包**：明确标注为**未认证**，须在终端确认并完成本机管理员密码验证后方可导入。
- **企业内部根证书（可选）**：企业可在内部受管主机手动导入私有根证书，不影响公共市场校验规则。
- **同源不可变**：同一`(source, version)`准入后不允许静默替换不同内容，升级须发布新版本。

## 相关文档

- [返回Aegyce Marketplace首页](../README.zh-CN.md)
- [智能体上架与官方认证流程](certification-workflow.zh-CN.md)
- [在其他AI工具中使用`.agt`智能体包](using-agt-with-other-ai-tools.zh-CN.md)
