# 智能体上架与官方认证流程

[![简体中文（当前）](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-8C2F39?style=flat-square)](certification-workflow.zh-CN.md) [![English (available)](https://img.shields.io/badge/English-555555?style=flat-square)](certification-workflow.md)

向**Aegyce能力市场**提交并上架`.agt`智能体全程**无需自备或管理证书**。开发者只需在本地用[`agt`](https://github.com/Aegyce/agt)打包校验、将`.agt`发布到GitHub Release，再前往[**开发者中心（`https://console.aegyce.com/submit`）**](https://console.aegyce.com/submit)提交Release链接即可。

## 四步上架流程

### 1. 本地打包与离线校验（零证书）

在Linux或macOS终端中使用独立的[`agt`](https://github.com/Aegyce/agt)命令行工具初始化、打包并核验归档：

```bash
agt init ./my-agent --name my-agent --namespace acme --python 3.12
agt pack ./my-agent --output my-agent-1.0.agt
agt inspect my-agent-1.0.agt
agt verify my-agent-1.0.agt
```

- `agt pack`会自动校验`agent.toml`（严格两位版本号`X.Y`、Python显式次版本与shebang规则、禁止符号链接与预编译二进制）、编译`META-INF/descriptor.pb`，并以恒定内存流式生成可复现的ZIP/ZIP64归档。
- 不带`--trust-dir`运行`agt verify`即可离线核验归档结构、逐文件`SHA-256`、`descriptor.pb`一致性与各项安全规则。
- `.agt`不设人为硬体积上限；若归档体积超过`0.5GiB`（`512MiB` / `536,870,912`字节），请准备好清晰的大体积原因说明（`large_package_reason`，可同步写入`agent.toml`）。

### 2. 计算`SHA-256`并发布不可变GitHub Release

```bash
sha256sum my-agent-1.0.agt > my-agent-1.0.agt.sha256
```

在智能体代码仓库创建与`agent.toml`两位版本号一致的GitHub Release（例如`v1.0`），同时上传`my-agent-1.0.agt`与`my-agent-1.0.agt.sha256`。发布至公开市场的原创非商业作品须随附完整`LICENSE`（**CC BY-NC 4.0**）及必要的`COMMERCIAL-LICENSE.md`。

### 3. 在开发者中心提交Release链接

登录[**开发者中心（`https://console.aegyce.com/submit`）**](https://console.aegyce.com/submit)并填写提交表单：

- **GitHub Release链接**：支持Release页面链接（`.../releases/tag/v1.0`）或直接`.agt`资产下载链接（`.../releases/download/v1.0/my-agent-1.0.agt`）。
- **简介与展示信息**：填写中文简介（必填），英文简介、展示名称与标签按需填写（留空项会自动从`agent.toml`提取）。
- **超大型安装包原因说明**：仅归档大于`0.5GiB`（`512MiB`）时必填。

提交后，平台会以恒定内存流式下载`.agt`归档，自动解析`agent_id`、两位版本号、发布者命名空间、Python次版本、精确字节大小与`SHA-256`摘要，并运行自动化安全预检。

### 4. 管理员审核、官方签发与上线

管理员核验预检结果、权限声明（`[permissions]`）、脚本、钩子、MCP配置与许可协议，批准后自动完成：

1. 受保护的官方签名环境在Aegyce官方CA体系下对核验通过的`.agt`归档签发数字签名（顶级根CA签名密钥始终严格离线保管）。
2. 签名后的发布信息锁入[`catalog.json`](../catalog.json)，并与[`trust/`](../trust/)公开信任文件同步上线至[`https://marketplace.aegyce.com/catalog.json`](https://marketplace.aegyce.com/catalog.json)。
3. 用户即可通过`agt install <agent_uid>`或在Aegyce OS终端使用`/agents`自动离线验签安装。

同一版本若重新打包，请按[`catalog.json`](../catalog.json)中记录的精确`release_tag`下载（可能带有签名归档SHA-256前12位十六进制后缀），并在安装前核对完整摘要与签名。

## 版本更新与下架管理

- **同开发者同仓库更新**：同一开发者从**同一源码仓库**提交新版本并审核通过后，系统自动复用原有智能体记录（此前已下架的智能体也可借此恢复上架）。
- **更换源码仓库**会生成新的`agent_uid`。包内`agent_id`可以保持不变，它对应目录中的`package_slug`。两个仓库可以发布同名包。
- **随时申请下架**：开发者可随时在[**开发者中心（`https://console.aegyce.com/submit`）**](https://console.aegyce.com/submit)「我发布的智能体」列表中发起下架申请；管理员确认后，智能体将从公开市场与`catalog.json`隐藏，同时保留历史记录。

## 离线验签与公开信任根

用户可随时对照[`trust/`](../trust/)目录完全离线核验官方认证`.agt`包：

```bash
sha256sum -c my-agent-1.0.agt.sha256
agt verify --trust-dir trust/ my-agent-1.0.agt
```

| 文件 | 作用 |
| --- | --- |
| `trust/publishers.pem` | Aegyce官方发布者顶级根CA的PEM格式X.509根证书（对应根密钥始终离线保管）。 |
| `trust/revocations.pem` | 覆盖离线根CA与活动中间CA的PEM格式X.509 v2证书吊销列表（CRL）。 |
| `trust/policy.json` | 官方认证发布者命名空间列表（`certified`）与已吊销公钥SHA-256摘要列表（`revoked_keys`）。 |

一旦发现异常安装包或签名凭据泄露，维护团队可立即通过`trust/revocations.pem`与`trust/policy.json`发布吊销记录。Aegyce OS与`agt verify --trust-dir`均会在离线校验阶段即时拒绝受影响的包。

## 本地签名测试与企业私有CA（可选）

未签名或开发者本地自签的`.agt`包同样可直接导入Aegyce OS进行测试——系统会明确标注为**未认证**，并须本机管理员密码确认后准入。自签证书不会在公共Aegyce OS主机上获得官方认证状态。

如需在本地联调`agt sign`/`agt verify`或为企业内网部署私有CA（基于OpenSSL 3.x Ed25519）：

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

- **本地调试**：切勿把`ca.key`、`publisher.key`放入Git仓库或`.agt`源码目录（`agt pack`会自动拦截包内密钥文件）。
- **企业私有CA**：仅将公开的`ca.pem`根证书导入企业内部受管Aegyce OS主机即可。

## 相关文档

- [返回Aegyce Marketplace首页](../README.zh-CN.md)
- [`.agt`封装格式与校验说明](agt-format.zh-CN.md)
- [在其他AI工具中使用`.agt`智能体包](using-agt-with-other-ai-tools.zh-CN.md)
