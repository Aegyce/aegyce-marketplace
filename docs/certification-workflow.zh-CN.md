# 智能体认证与官方代签流程

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](certification-workflow.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](certification-workflow.md)

**`Aegyce/aegyce-marketplace`**是Aegyce `.agt`智能体包的唯一认证提交受理、安全校验、摘要锁定与公开信任根仓库。开发者申请官方认证时**无需提前自备或管理X.509证书**。

## 三级信任体系

Aegyce OS与独立命令行工具[`agt`](https://github.com/Aegyce/agt)（`1.0`）在离线环境下按三个信任级别校验`.agt`智能体包：

| 信任级别 | 签名与分发方式 | 在Aegyce OS中的准入表现 |
| --- | --- | --- |
| **L1 · 官方认证（Certified）** | 开发者无需自备证书，使用`agt pack`生成可复现的`.agt`文件与`SHA-256`摘要后向`Aegyce/aegyce-marketplace`提交仅改动`catalog.json`单条目的Pull Request；自动化检查在受信任`main`上下文运行并仅作前置预检（在PR留言绑定`head`提交摘要的审核清单），**最后一步始终须由维护者在GitHub `official-signing`受保护环境中明确点击Approve and deploy完成人工审批**（CI通过绝不自动触发签名或发布）。审批通过后，`.github/workflows/certify-and-sign.yml`先核验PR仍处于打开状态且提交未被篡改，再使用受限**中间代签CA（`CA:TRUE,pathlen:0`）**签发**一次性Ed25519叶子证书**（绑定`SAN URI: urn:aegyce:publisher:<namespace>`）执行`agt sign --chain`并离线校验完整信任链，发布不可变Release（`cert-<agent_id>-v<version>`），自动更新`catalog.json`（及新命名空间时的`trust/policy.json`）并推送至`main`、留言关闭原PR，随即通过`workflow_call`同步[官网目录](https://marketplace.aegyce.com/catalog.json)及公开验签文件（顶级根CA签名密钥始终离线保管）。经核验的长期认证伙伴也可在人工审批后，凭本地生成的`publisher.csr`获签限定命名空间的证书，伙伴签名密钥始终留在自家主机。 | 离线对照内置官方根证书（`trust/publishers.pem`）、吊销列表（`trust/revocations.pem`）与策略（`trust/policy.json`）完成数字签名校验，自动标注为**官方认证（Certified）**并准入。 |
| **L2 · 社区与开发者自签包（未认证）** | 未签名或开发者自建证书签名的`.agt`包，可用于本地调试和社区自由分享。**自签证书不会获得官方认证标识。** | 导入时明确标注为**未认证（Uncertified）**，须本机管理员密码确认后才可安装。 |
| **L3 · 企业私有CA（可选）** | 企业使用内部CA为私有智能体签名。 | 仅在企业自家主机手动导入该内部根证书后生效，不影响公共市场认证状态。 |

## 零证书门槛提交流程（推荐）

按以下五个步骤打包并申请官方认证上架，全程无需自建证书：

### 1. 本地初始化、打包与完整性校验

在Linux或macOS终端中使用独立的[`agt`](https://github.com/Aegyce/agt) 1.0命令行工具：

```bash
agt init ./my-agent --name my-agent --namespace acme --python 3.12
agt pack ./my-agent --output my-agent-1.0.agt
agt inspect my-agent-1.0.agt
agt verify my-agent-1.0.agt
```

- `agt pack`会检查`agent.toml`（两位`X.Y`版本号、显式Python次版本号）、编译二进制索引`META-INF/descriptor.pb`、运行安全规则检查，并输出可复现的`.agt`文件。
- 不带`--trust-dir`运行`agt verify`可离线检查文件完整性、逐文件`SHA-256`、`descriptor.pb`一致性与各项安全规则。

### 2. 计算`SHA-256`并发布不可变GitHub Release

```bash
sha256sum my-agent-1.0.agt > my-agent-1.0.agt.sha256
```

在智能体源码仓库发布与`agent.toml`两位版本号一致的GitHub Release（例如`v1.0`），同时上传`my-agent-1.0.agt`与`my-agent-1.0.agt.sha256`。请确认仓库根目录及包内随附完整`LICENSE`（符合Aegyce市场要求的非商业原创包采用CC BY-NC 4.0）以及必要的`COMMERCIAL-LICENSE.md`。

### 3. 向`Aegyce/aegyce-marketplace`提交Pull Request

Fork `Aegyce/aegyce-marketplace`并提交**仅修改[`catalog.json`](../catalog.json)单条智能体记录**的Pull Request，包含以下字段：

- `agent_id`、`display_name`、`kind`（`general`、`collaboration`或`domain`）、两位版本号`version`（`"1.0"`）、`format_version`（`"agt/1"`）、`publisher_namespace`（支持新命名空间，`system`为保留名）、`python_version`（如`"3.12"`）、中英双语`summary`（`en`与`zh-CN`）、`license`（`"CC-BY-NC-4.0"`）以及`distribution: "github-release"`；
- 源码仓库地址`repository`、发布标签`release_tag`（`v1.0`）、资产文件名`asset_name`（`my-agent-1.0.agt`）及该`.agt`文件的`sha256`摘要；
- 可选`size_bytes`（非负整数）与`large_package_reason`（非空原因说明；当`size_bytes > 536,870,912`即大于`0.5 GiB`时**必填**，用于审核与安装风险提示）。

推送分支前可在本地运行目录校验脚本（若`publisher_namespace`尚未列入`trust/policy.json`，附加`--allow-pending-namespace`）：

```bash
python3.12 scripts/validate_catalog.py --allow-pending-namespace
```

### 4. 自动安全预检与一键人工审批

> **不可绕过的最终关卡**：自动化CI检查（`validate-catalog.yml`与`certify-and-sign.yml`中无签名权限的`prepare`作业）**仅用于前置预检**，CI通过**绝不会自动触发**官方CA代签或上架发布。每条认证Pull Request均会停在GitHub受保护环境**`official-signing`**，须由维护者在审核后明确点击**Review deployments -> Approve and deploy**。

1. **目录与仓库预检（`validate-catalog.yml`）**：运行单元测试与`scripts/validate_catalog.py --allow-pending-namespace`，校验`catalog.json`结构、唯一`agent_id`、`vX.Y`标签匹配、64位小写十六进制`sha256`、信任根完整性、零符号链接与零敏感凭据泄露。
2. **受信任上下文归档预检（`certify-and-sign.yml` -> `prepare`）**：全程在受信任的`main`代码上下文运行（不检出Fork PR代码，且无权读取签名密钥），校验PR仅改`catalog.json`且仅新增或更新1条记录，下载提交的`.agt`并核验`SHA-256`，调用固定摘要的`agt 1.0`运行`agt verify`与`agt inspect`，比对包内元数据与PR条目完全一致后，在PR留言绑定`head`提交摘要的审核清单与Actions直达链接。
3. **最终人工审批**：维护者对照留言清单与PR变更，人工复核`[permissions]`权限声明、脚本、钩子、MCP配置与许可协议，确认无误后在Actions页面点击**Review deployments -> `official-signing` -> Approve and deploy**。审批间隙若PR有新推送，先前预检自动失效，须重新复核。

### 5. `official-signing`官方CA代签、推送主分支、关闭PR与同步官网

仅在维护者完成人工复核并点击**Approve and deploy**后，`certify-and-sign`作业才会继续执行：

1. **防篡改门禁与复核**：在触碰任何签名密钥之前，先经GitHub API复核PR仍为打开、非草稿状态且当前`head`提交与预检锁定的提交完全一致，否则立即留言中止；随后重新下载`.agt`、逐字节复核`expected_sha256`，并再次执行固定摘要`agt 1.0`校验与元数据比对。
2. **中间代签CA与一次性叶子证书**：利用仅存于`official-signing`环境密钥中的受限**中间代签CA（`CA:TRUE,pathlen:0`）**（顶级**官方根CA签名密钥始终离线保管**），为本次代签临时生成一次性Ed25519叶子密钥与证书（含`SAN URI: urn:aegyce:publisher:<source_namespace>`、`digitalSignature`与`codeSigning`扩展）。
3. **带链代签、即刻销毁与离线验链**：运行`agt sign --cert leaf.pem --key leaf.key --chain intermediate.pem`完成代签，随即删除临时密钥目录；将代签条目写入`catalog.json`（若为新命名空间同步追加至`trust/policy.json`），立即运行`agt verify --trust-dir ./trust`离线校验完整信任链（`叶子证书 -> 中间代签CA -> trust/publishers.pem`、`trust/revocations.pem`及`certified_namespace = true`），并复跑严格模式`scripts/validate_catalog.py`与全部单元测试。
4. **发布不可变Release、推送主分支、关闭PR并立即同步官网**：将签名后的`.agt`与`.sha256`发布至不可变GitHub Release（`cert-<agent_id>-v<version>`），自动提交并推送`catalog.json`（及有变更时的`trust/policy.json`）至`main`，在原PR留言附Release链接、代签后`SHA-256`与主分支提交链接后自动关闭该PR，随即通过`workflow_call`直接调用`.github/workflows/sync-catalog.yml`同步[官网目录](https://marketplace.aegyce.com/catalog.json)及同一提交中的`trust/publishers.pem`、`trust/revocations.pem`和`trust/policy.json`，并逐字节核对4个下载文件（同时保留`workflow_dispatch`供维护者手动兜底）。

同一版本重新打包时，请按[目录](../catalog.json)中的`release_tag`下载。标签末尾可能带有连字符和签名归档SHA-256的前12位小写十六进制字符。安装前请核对完整摘要和签名。

用户随后可使用本仓库[`trust/`](../trust/)目录离线校验已认证的`.agt`文件：

```bash
sha256sum -c my-agent-1.0.agt.sha256
agt verify --trust-dir trust/ my-agent-1.0.agt
```

## 公开信任根与应急吊销

[`trust/`](../trust/)目录公开提供离线数字签名校验所需的全部信任文件：

| 文件 | 作用 |
| --- | --- |
| `trust/publishers.pem` | Aegyce官方发布者顶级根CA的PEM格式X.509根证书（对应根密钥始终离线保管）。 |
| `trust/revocations.pem` | 覆盖离线根CA与活动中间代签CA的PEM格式X.509 v2证书吊销列表（CRL）。 |
| `trust/policy.json` | 官方认证发布者命名空间列表（`certified`）与已吊销公钥的SPKI SHA-256摘要列表（`revoked_keys`）。 |

一旦发现异常智能体包、合作方密钥或中间代签CA泄露，维护团队可立即通过离线根CA更新`trust/revocations.pem`（CRL）并在`trust/policy.json`（`revoked_keys`）发布吊销记录，无需更换顶级根证书。Aegyce OS与`agt verify --trust-dir`均会在离线校验阶段强制生效并拒绝加载受影响的包。

## 可选进阶：本地签名联调或企业私有CA

> **重要提示**：下方生成的自签证书**仅用于本地`agt sign`/`agt verify`联调测试或企业内网私有信任，不能获得官方认证标识**。申请公共市场官方认证时请直接走上方零证书提交流程，无需自签。

如需在本地联调签名或为企业内部CA生成OpenSSL 3.x Ed25519证书：

```bash
# 1. 生成本地或企业内部Ed25519根CA（请妥善离线保管ca.key）
openssl genpkey -algorithm ED25519 -out ca.key
openssl req -x509 -new -key ca.key -out ca.pem -days 3650 \
  -subj "/CN=acme-publisher-ca" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2. 生成发布者Ed25519签名密钥与证书签发请求（CSR）
openssl genpkey -algorithm ED25519 -out publisher.key
openssl req -new -key publisher.key -out publisher.csr -subj "/CN=acme-publisher"

# 3. 签发带codeSigning扩展与命名空间SAN URI的签名证书
cat > publisher.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
subjectAltName=URI:urn:aegyce:publisher:acme
EOF
openssl x509 -req -in publisher.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
  -out publisher.pem -days 365 -extfile publisher.ext

# 4. 准备本地信任目录并完成签名与离线校验
mkdir -p trust && cp ca.pem trust/publishers.pem
agt sign my-agent-1.0.agt --cert publisher.pem --key publisher.key
agt verify --trust-dir ./trust my-agent-1.0.agt
```

- **本地调试**：请勿把`ca.key`、`publisher.key`放入任何Git仓库或`.agt`源码目录（`agt pack`会自动拦截包内密钥文件）。
- **企业私有CA**：仅将公开的`ca.pem`根证书手动导入企业自家主机即可建立内网信任。
- **长期认证伙伴（CSR签发）**：经核验的长期合作方在本地生成`publisher.key`与`publisher.csr`，密钥始终留在自家主机，仅向官方提交`publisher.csr`申请由官方CA签发绑定`urn:aegyce:publisher:<namespace>`的命名空间证书。

## 相关文档

- [返回Aegyce Marketplace首页](../README.zh-CN.md)
- [`.agt`智能体包格式与校验说明](agt-format.zh-CN.md)
- [在其他AI工具中使用`.agt`智能体包](using-agt-with-other-ai-tools.zh-CN.md)
