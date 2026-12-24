# Aegyce Marketplace 维护约定

本仓库是 Aegyce OS 的纯 `.agt` 官方能力包目录、Release 校验锁定索引与公开验签根仓库，并面向外部使用者提供 `.agt` 格式与跨 AI 工具使用指南。

- `catalog.json`（`schema_version = "aegyce-marketplace/1"`）登记官方支持的 `.agt` Agent 清单、两位版本号（`X.Y`）、受控 Python 次版本号、分发方式以及 `github-release` 条目的精确 SHA-256 校验值与发布坐标。
- `trust/` 仅存放公开验签材料（`publishers.pem` 根证书、`revocations.pem` 吊销列表与 `policy.json` 发布者策略），严禁提交任何私钥、令牌或凭据。
- 本仓库不镜像复制旧版第三方插件副本；Agent `.agt` 交付产物由各 Agent 仓库通过 GitHub Releases 发布，本仓库按 Release 锁定校验值与索引。
- `scripts/validate_catalog.py`、`scripts/certification_helper.py` 与 `tests/test_catalog.py`、`tests/test_certification_helper.py` 用于校验 `catalog.json` 结构、两位版本号、SHA-256、公开验签根、PR 单条目预检与代签合入逻辑、许可一致性、零私钥泄露、零符号链接及显式 Python 次版本号 shebang；提交前须执行 `python3.12 -m unittest discover -s tests -v` 与 `python3.12 scripts/validate_catalog.py`，并确保仓库内容不含第三方上游 Linux 发行版名称。
- README 与 `docs/` 默认使用英文，译文使用独立 `.zh-CN.md` 文件；标题下设置 Shields.io `flat-square` 语言徽章导航条（当前语言 `#8C2F39`，其余 `#555555`），仅链接已有版本，正文各自使用一种语言。
- `docs/` 只存放面向外部用户的使用说明、格式文档、跨工具复用指南与故障排查；不得包含任何内部开发过程、设计讨论、测试记录、发布凭据配置或维护流水账。
- 跨工具文档说明通用接入方式与安全边界，不列举具体第三方 AI 产品的安装或调用示例，不声称未经验证的通用兼容性。
- 本仓库原创内容统一采用 CC BY-NC 4.0；商业用途须另行取得版权所有者的书面授权。保留完整 `LICENSE`、`COMMERCIAL-LICENSE.md` 及 README 许可声明；第三方内容沿用各自原许可。
