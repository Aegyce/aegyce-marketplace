# Aegyce Marketplace维护约定

本仓库是Aegyce OS的纯`.agt`官方智能体目录、Release校验锁定索引与公开验签根仓库，并面向外部使用者提供`.agt`格式与跨AI工具使用指南。

- `catalog.json`（`schema_version = "aegyce-marketplace/1"`）登记官方支持的`.agt`智能体清单、两位版本号（`X.Y`）、内置Python次版本号、分发方式以及`github-release`条目的精确SHA-256校验值与发布坐标。
- `trust/`仅存放公开验签材料（`publishers.pem`根证书、`revocations.pem`吊销列表与`policy.json`发布者策略），严禁提交任何私钥、令牌或凭据。
- 目录条目按源码仓库的`agent_uid`定位。官方代签归档可由市场仓库发布，`source_repository`保留原始仓库，`repository`记录发布仓库。不得用可重名的`package_slug`替代UID或覆盖同名仓库。
- 发布前校验签名归档的发布者命名空间、来源ID和包标识。拒绝候选包时保持目录及认证名单不变。线上目录按UID排序后比较，忽略动态生成的`icon_url`，3个公开信任文件逐字节比较。
- `scripts/validate_catalog.py`、`scripts/certification_helper.py`与`tests/test_catalog.py`、`tests/test_certification_helper.py`用于校验`catalog.json`结构、两位版本号、SHA-256、公开验签根、PR单条目预检与代签合入逻辑、许可一致性、零私钥泄露、零符号链接及显式Python次版本号shebang；提交前须执行`python3.12 -m unittest discover -s tests -v`与`python3.12 scripts/validate_catalog.py`，并确保仓库内容不含第三方上游Linux发行版名称。
- README与`docs/`默认使用英文，译文使用独立`.zh-CN.md`文件；标题下设置Shields.io `flat-square`语言徽章导航条（当前语言`#8C2F39`，其余`#555555`），仅链接已有版本，正文各自使用一种语言。
- `docs/`只存放面向外部用户的使用说明、格式文档、跨工具复用指南与故障排查；不得包含任何内部开发过程、设计讨论、测试记录、发布凭据配置或维护流水账。
- 跨工具文档说明通用接入方式与安全边界，不列举具体第三方AI产品的安装或调用示例，不声称未经验证的通用兼容性。
- 本仓库原创内容统一采用CC BY-NC 4.0；商业用途须另行取得版权所有者的书面授权。保留完整`LICENSE`、`COMMERCIAL-LICENSE.md`及README许可声明；第三方内容沿用各自原许可。
