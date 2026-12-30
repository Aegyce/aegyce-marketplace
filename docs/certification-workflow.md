# Publishing & Official Certification Workflow

[![English (current)](https://img.shields.io/badge/English-8C2F39?style=flat-square)](certification-workflow.md) [![简体中文 (available)](https://img.shields.io/badge/%E7%AE%80%E4%BD%93%E4%B8%AD%E6%96%87-555555?style=flat-square)](certification-workflow.zh-CN.md)

Publishing an `.agt` agent to **Aegyce Marketplace** requires **zero certificate management** on your part. Build and verify your package locally with [`agt`](https://github.com/Aegyce/agt), publish an immutable GitHub Release, and submit the Release URL through [**Aegyce Developer Center (`https://console.aegyce.com/submit`)**](https://console.aegyce.com/submit).

## Publishing Flow (4 Steps)

### 1. Build & Verify Locally (No Certificate Required)

Use the standalone [`agt`](https://github.com/Aegyce/agt) CLI on Linux or macOS to scaffold, pack, and verify your `.agt` bundle:

```bash
agt init ./my-agent --name my-agent --namespace acme --python 3.12
agt pack ./my-agent --output my-agent-1.0.agt
agt inspect my-agent-1.0.agt
agt verify my-agent-1.0.agt
```

- `agt pack` checks `agent.toml` (strict two-part `X.Y` version, explicit Python minor version and shebang policy, no symlinks or prebuilt binaries), compiles `META-INF/descriptor.pb`, and writes a deterministic ZIP/ZIP64 archive in constant RAM.
- `agt verify` (without `--trust-dir`) validates archive structure, per-file SHA-256 digests, `descriptor.pb` equivalence, and all security guards offline.
- `.agt` imposes no artificial hard size limit; however, if your archive exceeds `0.5 GiB` (`512 MiB` / `536,870,912` bytes), prepare a clear explanation of the large assets (`large_package_reason`, which can also be declared in `agent.toml`).

### 2. Compute `SHA-256` & Publish an Immutable GitHub Release

```bash
sha256sum my-agent-1.0.agt > my-agent-1.0.agt.sha256
```

Publish a GitHub Release on your agent repository matching your two-part version (for example, `v1.0`) and attach both `my-agent-1.0.agt` and `my-agent-1.0.agt.sha256`. Original non-commercial agents published to Aegyce Marketplace include `LICENSE` (**CC BY-NC 4.0**) and `COMMERCIAL-LICENSE.md` where applicable.

### 3. Submit the Release Link in Developer Center

Sign in at [**Developer Center (`https://console.aegyce.com/submit`)**](https://console.aegyce.com/submit) and submit:

- **GitHub Release URL**: Either the Release page URL (`.../releases/tag/v1.0`) or the direct `.agt` asset URL (`.../releases/download/v1.0/my-agent-1.0.agt`).
- **Summary & display info**: A concise description (plus optional English summary, display name, and tags; missing optional fields are read automatically from `agent.toml`).
- **Large Package Reason**: Required only when the archive exceeds `0.5 GiB` (`512 MiB`).

After submission, the platform streams your `.agt` archive in constant RAM, extracts `agent_id`, two-part version, publisher namespace, Python minor version, exact byte size, and `SHA-256`, and runs automated security prechecks.

### 4. Maintainer Review, Official Signing & Live Publication

Maintainers review the precheck report, declared `[permissions]`, scripts, hooks, MCP configuration, and license compliance. Once approved:

1. The protected official signing environment signs the verified `.agt` archive under the Aegyce official CA hierarchy (the top-level Root CA signing key remains strictly offline).
2. The signed release is locked into [`catalog.json`](../catalog.json) and synced live to [`https://marketplace.aegyce.com/catalog.json`](https://marketplace.aegyce.com/catalog.json) alongside the public trust files under [`trust/`](../trust/).
3. Users can immediately install the agent with `agt install <agent_uid>` or `/agents` in Aegyce OS, with automatic offline signature verification.

For a rebuild of the same version, always follow the exact `release_tag` recorded in [`catalog.json`](../catalog.json) (which may include a `-<12-hex>` suffix derived from the signed archive SHA-256) and verify the full digest and signature before installing.

## Updates & Delisting

- **Same-developer, same-repository updates**: Submitting a new release from the **same developer account and same source repository** automatically reuses the existing agent listing upon approval (and can restore a previously delisted agent).
- **Changing the source repository** creates a new `agent_uid`. The package can keep its internal `agent_id`, which is the catalog’s `package_slug`. Different repositories can publish packages with the same name.
- **Request delisting anytime**: Developers can open *My Published Agents* in [**Developer Center (`https://console.aegyce.com/submit`)**](https://console.aegyce.com/submit) to submit a delist request at any time. Once approved by an administrator, the agent is hidden from the public marketplace and `catalog.json` while preserving its historical record.

## Offline Verification & Public Trust Roots

Users can verify any certified `.agt` package completely offline against [`trust/`](../trust/):

```bash
sha256sum -c my-agent-1.0.agt.sha256
agt verify --trust-dir trust/ my-agent-1.0.agt
```

| File | Purpose |
| --- | --- |
| `trust/publishers.pem` | Public PEM X.509 root certificates of the Aegyce official publisher CA (whose signing key remains strictly offline). |
| `trust/revocations.pem` | PEM X.509 v2 Certificate Revocation Lists (CRLs) covering the offline Root CA and active Intermediate CA. |
| `trust/policy.json` | Certified publisher namespaces (`certified`) and revoked public-key SHA-256 digests (`revoked_keys`). |

If a certified package or signing credential is ever compromised, maintainers immediately revoke it via `trust/revocations.pem` and `trust/policy.json`. Both Aegyce OS and `agt verify --trust-dir` enforce revocations offline and immediately refuse affected archives.

## Local Testing & Enterprise Private CA (Optional)

Unsigned or locally self-signed `.agt` archives can still be tested directly in Aegyce OS—they are labeled **Uncertified** and require explicit local administrator password confirmation on import. Self-signed certificates never grant Official Certified status on public Aegyce OS hosts.

If you want to test `agt sign`/`agt verify` locally or run an internal Enterprise Private CA with OpenSSL 3.x Ed25519:

```bash
# 1. Create a local/internal Ed25519 root CA (keep ca.key strictly offline)
openssl genpkey -algorithm ED25519 -out ca.key
openssl req -x509 -new -key ca.key -out ca.pem -days 3650 \
  -subj "/CN=acme-publisher-ca" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"

# 2. Create a publisher Ed25519 signing key and CSR
openssl genpkey -algorithm ED25519 -out publisher.key
openssl req -new -key publisher.key -out publisher.csr -subj "/CN=acme-publisher"

# 3. Issue a code-signing certificate bound to your namespace SAN URI
cat > publisher.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=critical,codeSigning
subjectAltName=URI:urn:aegyce:publisher:acme
EOF
openssl x509 -req -in publisher.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
  -out publisher.pem -days 365 -extfile publisher.ext

# 4. Prepare a local trust directory and sign/verify your package
mkdir -p trust && cp ca.pem trust/publishers.pem
agt sign my-agent-1.0.agt --cert publisher.pem --key publisher.key
agt verify --trust-dir ./trust my-agent-1.0.agt
```

- **Local testing**: Keep `ca.key` and `publisher.key` outside any Git repository or `.agt` source tree (`agt pack` rejects any embedded key files).
- **Enterprise Private CA**: Import only the public `ca.pem` root certificate on your organization's managed Aegyce OS hosts.

## Related Guides

- [Back to Aegyce Marketplace](../README.md)
- [`.agt` Package Format & Verification](agt-format.md)
- [Using `.agt` Packages with Other AI Tools](using-agt-with-other-ai-tools.md)
